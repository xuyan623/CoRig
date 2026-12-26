"""R7C HY-004: independent deterministic verification of corig Series/Selection capacity semantics.

Usage: python tests/beta10_closeout_hy004.py [sdk_root] [out_dir]
  sdk_root   directory containing corig/ (default: <repo>/sdk). A parent containing sdk/corig/ also works.
  out_dir    evidence dir for result.json and temporary CSV exports
             (default: <repo>/build/verification/b10-closeout/r7-hy004).

API facts under test (sdk/corig/series.py, sdk/corig/monitoring.py):
- Series(channels, capacity=N): capacity is retained raw rows PER CHANNEL (see ctor comment).
  No sequence-number API exists; a sample index is inferred here from the integer-ms timestamp / 10.
  Series is clock-agnostic: stamps are opaque finite floats; we feed integer millisecond stamps
  (0, 10, 20, ...) for 100 Hz spacing. No wall-clock waiting is involved.
- _History.bounds: window is inclusive at both ends (bisect_left start, bisect_right end).
- Series.samples(key, pixels=...) returns a display envelope; without pixels it returns raw rows.
  Series.stats(key, pixels=...) computes over the sampled rows (different path), while stats/export
  without pixels are exact raw. HistoryChart reports sampling analysis=raw regardless of display.
- HistoryChart.pause() freezes only that placement. Standalone placements analyse/export their
  frozen rows. Linked placements delegate stats/export to the shared Selection, i.e. live rows
  inside the shared bounds even while their displayed observation is frozen (documented in
  _analysis_context). Acquisition (Series.append) is never paused by a view.
- CSV format is the long table channel,time,value,unit. Series.export groups rows by channel;
  Selection.rows() returns the same raw rows sorted by time.

Oracles are closed-form and independent of retained rows (except for the arithmetically derived
retained index range): VAL(ch0,i)=ch0*1000000 + i*0.5, T(i)=i*10 (ms stamps). The sequence is
strictly increasing with step 0.5, so min=VAL(lo), max=VAL(hi), mean=ch0*1000000+(lo+hi)/4.
Tolerances: count/min/max exact; mean abs tol = max(1e-6, |expected|*1e-12); CSV values exact
after float() round-trip of the written repr; full-export sum tol 1e-3 abs (fsum vs Fraction).
"""
import csv
import hashlib
import json
import math
import sys
import tempfile
import traceback
from fractions import Fraction
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def resolve_sdk(arg):
    """Return the directory containing corig/series.py for a sdk root or its parent."""
    p = Path(arg).resolve() if arg else REPO / "sdk"
    if (p / "corig" / "series.py").is_file():
        return p
    if (p / "sdk" / "corig" / "series.py").is_file():
        return p / "sdk"
    raise FileNotFoundError(f"corig/series.py not found under sdk root {p}")


def resolve_out(arg):
    """Evidence directory, created inside the authorised build/verification tree by default."""
    p = Path(arg).resolve() if arg else REPO / "build" / "verification" / "b10-closeout" / "r7-hy004"
    p.mkdir(parents=True, exist_ok=True)
    return p


SDK = resolve_sdk(sys.argv[1] if len(sys.argv) > 1 else None)
OUT = resolve_out(sys.argv[2] if len(sys.argv) > 2 else None)
sys.path.insert(0, str(SDK))

from corig.monitoring import HistoryStats  # noqa: E402
from corig.series import Series  # noqa: E402

NAMES = [f"ch{i}" for i in range(1, 7)]
CAPACITY = 180000
TOTAL = 190000
STEP_MS = 10


def stamp(i):
    """Integer-millisecond stamp for sample index i (100 Hz spacing)."""
    return float(i * STEP_MS)


def val(ch0, i):
    """Deterministic value: channel-index*1000000 + i*0.5 (pure arithmetic, exact .5 steps)."""
    return ch0 * 1000000.0 + i * 0.5


def oracle_stats(ch0, lo, hi):
    """Closed-form count/min/max/mean for inclusive sample indices lo..hi (lo<=hi)."""
    return dict(count=hi - lo + 1, minimum=val(ch0, lo), maximum=val(ch0, hi),
                mean=float(Fraction(ch0 * 1000000) + Fraction(lo + hi, 4)))


def oracle_sum(ch0, lo, hi):
    """Exact Fraction sum of VAL(ch0, lo..hi); sum of indices lo..hi is n*(lo+hi)/2, always integral."""
    n = hi - lo + 1
    return Fraction(n * ch0 * 1000000) + Fraction(n * (lo + hi) // 2, 2)


class Recorder:
    """Per-section pass/fail counters; a failed check never aborts later sections."""

    def __init__(self):
        self.sections = {}
        self.failures = []
        self.metrics = {}
        self.current = None

    def check(self, cond, label):
        """Record one logical assertion."""
        box = self.sections[self.current]
        if cond:
            box["pass"] += 1
        else:
            box["fail"] += 1
            if len(self.failures) < 200:
                self.failures.append(f"{self.current}: {label}")
        return bool(cond)

    def run(self, name, fn, ctx):
        """Run one section, converting exceptions into a recorded failure."""
        self.current = name
        self.sections[name] = {"pass": 0, "fail": 0}
        try:
            fn(self, ctx)
        except Exception:
            self.sections[name]["fail"] += 1
            if len(self.failures) < 200:
                self.failures.append(f"{name}: EXCEPTION\n{traceback.format_exc()[-1500:]}")
        box = self.sections[name]
        npass = box["pass"]
        nfail = box["fail"]
        print(f"SECTION {name} pass={npass} fail={nfail}", flush=True)
        self.current = None


def same_stats(rec, got, expected, label):
    """Compare one stats dict against the oracle: count/min/max exact, mean within stated tol."""
    rec.check(got.get("count") == expected["count"], f"{label} count got={got!r} exp={expected!r}")
    if not expected["count"]:
        rec.check(set(got) == {"count"}, f"{label} empty shape got={got!r}")
        return
    gmin = got.get("minimum")
    gmax = got.get("maximum")
    gmean = got.get("mean", float("inf"))
    rec.check(gmin == expected["minimum"], f"{label} min got={gmin!r} exp={expected!r}")
    rec.check(gmax == expected["maximum"], f"{label} max got={gmax!r} exp={expected!r}")
    tol = max(1e-6, abs(expected["mean"]) * 1e-12)
    rec.check(abs(gmean - expected["mean"]) <= tol, f"{label} mean got={gmean!r} exp={expected!r} tol={tol:g}")


def half_last_digit(x):
    """Half of the last displayed digit of format(x, .6g): 6 significant figures, lossy on parse."""
    return 0.5 * 10 ** (math.floor(math.log10(abs(x))) - 5) if x else 5e-7


def feed(series, lo, hi, names):
    """Append deterministic samples with indices lo..hi-1 for the given channel names."""
    for i in range(lo, hi):
        series.append(i * STEP_MS, **{name: val(idx, i) for idx, name in enumerate(names)})


def sec_capacity(rec, ctx):
    """6 channels at 100 Hz, 190000 appends into capacity=180000: retention slides, oldest evicted."""
    series = Series({name: "V" for name in NAMES}, capacity=CAPACITY)
    ctx["big"] = series
    feed(series, 0, TOTAL, NAMES)
    first_idx = TOTAL - CAPACITY
    ctx["first_idx"] = first_idx
    rec.metrics["total_appended_per_channel"] = TOTAL
    rec.metrics["capacity"] = CAPACITY
    rec.metrics["expected_first_index"] = first_idx
    for ch0, name in enumerate(NAMES):
        rows = series.rows[name]
        rec.check(len(rows) == CAPACITY, f"{name} retained len={len(rows)} exp={CAPACITY}")
        rec.check(rows[0] == (stamp(first_idx), val(ch0, first_idx)), f"{name} first={rows[0]!r}")
        rec.check(rows[-1] == (stamp(TOTAL - 1), val(ch0, TOTAL - 1)), f"{name} last={rows[-1]!r}")
    for ch0, name in enumerate(NAMES):
        samples = series.samples(name)
        ok = True
        for j, (t, v) in enumerate(samples):
            i = first_idx + j
            if t != stamp(i) or v != val(ch0, i):
                rec.check(False, f"{name} retained[{j}] got=({t!r},{v!r}) exp idx={i}")
                ok = False
                break
            rec.check(True, "")
        if ok:
            rec.check(len(samples) == CAPACITY, f"{name} raw samples count")


def sec_raw_vs_display(rec, ctx):
    """Raw samples/stats/export are full resolution; pixels= sampling is a display envelope only."""
    series = ctx["big"]
    first_idx = ctx["first_idx"]
    for ch0, name in enumerate(NAMES):
        raw = series.samples(name)
        rec.check(len(raw) == CAPACITY, f"{name} raw len={len(raw)}")
        disp = series.samples(name, pixels=200)
        rec.metrics[f"display_points_{name}_p200"] = len(disp)
        rec.check(0 < len(disp) < len(raw), f"{name} display len={len(disp)} raw={len(raw)}")
        ok = True
        for t, v in disp:
            if t != int(t) or int(t) % STEP_MS != 0 or v != val(ch0, int(t) // STEP_MS):
                rec.check(False, f"{name} display point ({t!r},{v!r}) not an oracle raw point")
                ok = False
                break
        if ok:
            rec.check(True, f"{name} all display points are exact raw points")
        sampled_stats = series.stats(name, pixels=200)
        rec.check(sampled_stats["count"] == len(disp), f"{name} stats(pixels) count differs from display len")
        rec.check(sampled_stats["count"] != CAPACITY, f"{name} stats(pixels) must differ from raw count")
        same_stats(rec, series.stats(name), oracle_stats(ch0, first_idx, TOTAL - 1), f"{name} raw full stats")
    view = series.view(name="bigchart", pixels=100)
    ctx["big_view"] = view
    frame = view.device.read()
    fsampling = frame["sampling"]
    rec.check(fsampling["analysis"] == "raw", f"chart sampling={fsampling!r}")
    rec.check(fsampling["display"] == "envelope", f"chart display mode={fsampling!r}")
    rec.check(fsampling["pixels"] == 100, f"chart pixels={fsampling!r}")
    for name in NAMES:
        shown = len(frame["channels"][name])
        rec.check(0 < shown <= CAPACITY, f"chart {name} shown={shown}")
    with tempfile.TemporaryDirectory(dir=str(OUT)) as td:
        path = Path(td) / "sampled.csv"
        series.export(path, keys=["ch1"], pixels=200)
        with path.open(encoding="utf8", newline="") as fh:
            rows = list(csv.reader(fh))
        rec.check(rows[0] == ["channel", "time", "value", "unit"], f"sampled header={rows[0]!r}")
        rec.check(len(rows) - 1 == rec.metrics["display_points_ch1_p200"], "sampled export rows != display points")
        rec.check(len(rows) - 1 < CAPACITY, "sampled export must be smaller than raw retention")


def sec_interval_stats(rec, ctx):
    """Fixed-interval stats (Series + Selection + chart) vs closed-form oracle, all channels."""
    series = ctx["big"]
    first_idx = ctx["first_idx"]
    last_idx = TOTAL - 1
    intervals = [
        ("full-retained", stamp(first_idx), stamp(last_idx), first_idx, last_idx),
        ("aligned-interior", stamp(50000), stamp(50123), 50000, 50123),
        ("both-on-sample", stamp(60000), stamp(60000), 60000, 60000),
        ("start-between", stamp(70000) + 5, stamp(70009) + 5, 70001, 70009),
        ("end-between", stamp(80000) - 5, stamp(80009) - 5, 80000, 80008),
        ("before-retention-clamped", stamp(0), stamp(first_idx + 9), first_idx, first_idx + 9),
        ("beyond-last", stamp(TOTAL + 100), stamp(TOTAL + 200), None, None),
        ("between-samples-empty", stamp(90000) + 5, stamp(90000) + 5, None, None),
    ]
    for label, start, end, lo, hi in intervals:
        for ch0, name in enumerate(NAMES):
            expected = dict(count=0) if lo is None else oracle_stats(ch0, lo, hi)
            same_stats(rec, series.stats(name, start=start, end=end), expected, f"{label} Series.stats {name}")
        sel = series.selection(NAMES, start=start, end=end)
        got_all = sel.stats()
        rec.check(list(got_all) == NAMES, f"{label} Selection.stats keys={list(got_all)}")
        for ch0, name in enumerate(NAMES):
            expected = dict(count=0) if lo is None else oracle_stats(ch0, lo, hi)
            same_stats(rec, got_all[name], expected, f"{label} Selection.stats {name}")
    view = series.view(name="statschart", pixels=100)
    view.device.zoom(stamp(50000), stamp(50123))
    chart_stats = view.device.stats()
    for ch0, name in enumerate(NAMES):
        same_stats(rec, chart_stats[name], oracle_stats(ch0, 50000, 50123), f"chart zoom stats {name}")
    rec.metrics["interval_cases"] = len(intervals)


def verify_csv(rec, path, expected_rows, label):
    """Stream-verify a long-table CSV against a generated oracle row sequence."""
    digest = hashlib.sha256()
    count = 0
    with path.open(encoding="utf8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader, None)
        rec.check(header == ["channel", "time", "value", "unit"], f"{label} header={header!r}")
        expected_iter = iter(expected_rows)
        for row in reader:
            exp = next(expected_iter, None)
            if exp is None:
                rec.check(False, f"{label} unexpected extra row {row!r}")
                break
            count += 1
            ok = (row[0] == exp[0] and float(row[1]) == exp[1] and float(row[2]) == exp[2] and row[3] == exp[3])
            if not ok:
                rec.check(False, f"{label} row {count} got={row!r} exp={exp!r}")
                break
            rec.check(True, "")
        else:
            rec.check(next(expected_iter, None) is None, f"{label} saw {count} rows, expected more")
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    rec.metrics[f"{label}_sha256"] = digest.hexdigest()
    rec.metrics[f"{label}_data_rows"] = count
    return digest.hexdigest()


def sec_csv_export(rec, ctx):
    """CSV: row counts, monotonic times, per-row oracle values, inclusive bounds, retained-only full export."""
    series = ctx["big"]
    first_idx = ctx["first_idx"]
    with tempfile.TemporaryDirectory(dir=str(OUT)) as td:
        td = Path(td)
        sel = series.selection(NAMES, start=stamp(50000), end=stamp(50009))
        path = td / "interval.csv"
        sel.export(path)
        expected = [(name, stamp(i), val(ch0, i), "V") for ch0, name in enumerate(NAMES) for i in range(50000, 50010)]
        rec.check(len(expected) == 60, "oracle interval row count self-check")
        verify_csv(rec, path, expected, "interval_csv")
        rows = sel.rows()
        rec.check(len(rows) == 60, f"Selection.rows len={len(rows)}")
        mono = all(rows[k]["time"] <= rows[k + 1]["time"] for k in range(len(rows) - 1))
        rec.check(mono, "Selection.rows time monotonic")
        exp_first = dict(channel="ch1", time=stamp(50000), value=val(0, 50000), unit="V")
        rec.check(rows[0] == exp_first, f"Selection.rows first={rows[0]!r}")
        last_time = rows[-1]["time"]
        rec.check(last_time == stamp(50009), f"Selection.rows last time={last_time!r}")
        sel2 = series.selection(["ch2"], start=stamp(50000) + 5, end=stamp(50009) + 5)
        path2 = td / "between.csv"
        sel2.export(path2)
        expected2 = [("ch2", stamp(i), val(1, i), "V") for i in range(50001, 50010)]
        verify_csv(rec, path2, expected2, "between_csv")
        sel3 = series.selection(["ch6"], start=stamp(60000), end=stamp(60000))
        path3 = td / "single.csv"
        sel3.export(path3)
        verify_csv(rec, path3, [("ch6", stamp(60000), val(5, 60000), "V")], "single_csv")
        sel4 = series.selection(NAMES, start=stamp(TOTAL + 10), end=stamp(TOTAL + 99))
        path4 = td / "empty.csv"
        sel4.export(path4)
        verify_csv(rec, path4, [], "empty_csv")
        sel_full = series.selection(NAMES)
        path5 = td / "full.csv"
        sel_full.export(path5)
        expected_full = ((name, stamp(i), val(ch0, i), "V") for ch0, name in enumerate(NAMES)
                         for i in range(first_idx, TOTAL))
        verify_csv(rec, path5, expected_full, "full_csv")
        full_rows = rec.metrics["full_csv_data_rows"]
        rec.check(full_rows == CAPACITY * len(NAMES), f"full rows={full_rows} exp={CAPACITY * len(NAMES)}")
        sums = {name: [] for name in NAMES}
        last_times = {name: None for name in NAMES}
        monotonic_ok = True
        with path5.open(encoding="utf8", newline="") as fh:
            reader = csv.reader(fh)
            next(reader)
            for channel, t_text, v_text, _unit in reader:
                t = float(t_text)
                if last_times[channel] is not None and t <= last_times[channel]:
                    monotonic_ok = False
                last_times[channel] = t
                sums[channel].append(float(v_text))
        rec.check(monotonic_ok, "full csv per-channel times strictly increasing")
        for ch0, name in enumerate(NAMES):
            exp_sum = float(oracle_sum(ch0, first_idx, TOTAL - 1))
            got_sum = math.fsum(sums[name])
            rec.check(abs(got_sum - exp_sum) <= 1e-3, f"full csv sum {name} got={got_sum!r} exp={exp_sum!r} tol=1e-3")
            rec.check(last_times[name] == stamp(TOTAL - 1), f"full csv last time {name}")


def sec_standalone_pause(rec, ctx):
    """Standalone view pause freezes its observation/stats/export; Series acquisition continues."""
    names3 = NAMES[:3]
    small = Series({name: "V" for name in names3}, capacity=500)
    ctx["small"] = small
    ctx["names3"] = names3
    feed(small, 0, 200, names3)
    view = small.view(name="solo", pixels=20)
    device = view.device
    device.pause(True)
    rec.check(device.paused is True, "standalone paused flag")
    frozen = device.read()
    frozen_window = list(frozen["window"])
    for ch0, name in enumerate(names3):
        same_stats(rec, device.stats()[name], oracle_stats(ch0, 0, 199), f"solo frozen stats {name}")
    feed(small, 200, 250, names3)
    rec.check(len(small.rows["ch1"]) == 250, "acquisition continued while view paused")
    after = device.read()
    after_window = after["window"]
    rec.check(after_window == frozen_window, f"frozen window changed window={after_window!r} was={frozen_window!r}")
    rec.check(after["paused"] is True, "still paused after appends")
    for ch0, name in enumerate(names3):
        shown = after["channels"][name]
        last_shown = shown[-1][0] if shown else None
        rec.check(last_shown == stamp(199), f"solo frozen last shown {name}={last_shown!r}")
        same_stats(rec, device.stats()[name], oracle_stats(ch0, 0, 199), f"solo frozen stats after append {name}")
    with tempfile.TemporaryDirectory(dir=str(OUT)) as td:
        path = Path(td) / "paused_solo.csv"
        device.export(path)
        expected = [(name, stamp(i), val(ch0, i), "V") for ch0, name in enumerate(names3) for i in range(200)]
        verify_csv(rec, path, expected, "paused_solo_csv")
    device.resume()
    rec.check(device.paused is False, "resumed flag cleared")
    resumed = device.read()
    last_seen = resumed["channels"]["ch1"][-1][0]
    rec.check(last_seen == stamp(249), f"resumed last seen={last_seen!r}")
    for ch0, name in enumerate(names3):
        rows = small.samples(name)
        contiguous = all(t == stamp(i) and v == val(ch0, i) for i, (t, v) in enumerate(rows))
        rec.check(contiguous and len(rows) == 250, f"{name} no loss or gap across pause-resume len={len(rows)}")
    device.zoom(stamp(10), stamp(20))
    zoom_window = device.read()["window"]
    rec.check(zoom_window == [stamp(10), stamp(20)], f"zoom window={zoom_window!r}")
    for ch0, name in enumerate(names3):
        same_stats(rec, device.stats()[name], oracle_stats(ch0, 10, 20), f"solo zoom stats {name}")
    status = device.follow()
    rec.check(status["following"] is True, f"follow status={status!r}")
    feed(small, 250, 260, names3)
    follow_last = device.read()["channels"]["ch1"][-1][0]
    rec.check(follow_last == stamp(259), "follow sees appended samples")
    for ch0, name in enumerate(names3):
        same_stats(rec, device.stats()[name], oracle_stats(ch0, 0, 259), f"solo follow stats {name}")
    device.follow(100.0)
    tail_window = device.read()["window"]
    exp_tail_window = [stamp(259) - 100.0, stamp(259)]
    rec.check(tail_window == exp_tail_window, f"tail window={tail_window!r} exp={exp_tail_window!r}")
    same_stats(rec, device.stats()["ch1"], oracle_stats(0, 249, 259), "solo tail stats ch1")
    device.follow()


def sec_shared_selection(rec, ctx):
    """Linked views share one Selection; a paused linked display still tracks live Selection stats/export."""
    small = ctx["small"]
    names3 = ctx["names3"]
    sel = small.selection(["ch1", "ch2"], start=stamp(0), end=stamp(300))
    view_a = small.view(name="linkedA", selection=sel, pixels=20)
    view_b = small.view(name="linkedB", selection=sel, pixels=20)
    dev_a, dev_b = view_a.device, view_b.device
    rec.check(dev_a.selection is sel and dev_b.selection is sel, "both views linked to the same Selection object")
    rec.check(dev_a.visible_keys() == ["ch1", "ch2"], f"linked visible={dev_a.visible_keys()!r}")
    dev_a.pause(True)
    frozen_a_window = list(dev_a.read()["window"])
    feed(small, 260, 270, names3)
    a_window_after = dev_a.read()["window"]
    rec.check(a_window_after == frozen_a_window, "linked A display window frozen")
    a_last_shown = dev_a.read()["channels"]["ch1"][-1][0]
    rec.check(a_last_shown <= stamp(259), f"linked A frozen last={a_last_shown!r}")
    b_last = dev_b.read()["channels"]["ch1"][-1][0]
    rec.check(b_last == stamp(269), "linked B (not paused) sees new samples")
    for ch0, name in ((0, "ch1"), (1, "ch2")):
        same_stats(rec, dev_a.stats()[name], oracle_stats(ch0, 0, 269), f"linked paused A stats follow Selection {name}")
        same_stats(rec, sel.stats()[name], oracle_stats(ch0, 0, 269), f"Selection.stats {name}")
    with tempfile.TemporaryDirectory(dir=str(OUT)) as td:
        path = Path(td) / "linked_paused.csv"
        dev_a.export(path)
        expected = [(name, stamp(i), val(ch0, i), "V") for ch0, name in ((0, "ch1"), (1, "ch2")) for i in range(270)]
        verify_csv(rec, path, expected, "linked_paused_csv")
    dev_a.configure(visible=["ch2"])
    rec.check(sel.keys == ("ch2",), "shared keys after A configure")
    rec.check(dev_b.visible_keys() == ["ch2"], "B visible after A configure")
    rec.check(list(sel.stats()) == ["ch2"], "Selection.stats keys after configure")
    sel.zoom(stamp(10), stamp(12))
    b_window = dev_b.read()["window"]
    rec.check(b_window == [stamp(10), stamp(12)], f"B window after sel zoom={b_window!r}")
    a_window_still = dev_a.read()["window"]
    rec.check(a_window_still == frozen_a_window, "A display still frozen after Selection zoom")
    same_stats(rec, dev_a.stats()["ch2"], oracle_stats(1, 10, 12), "paused A stats after Selection zoom")
    dev_a.resume()
    a_window_resumed = dev_a.read()["window"]
    rec.check(a_window_resumed == [stamp(10), stamp(12)], f"A window after resume={a_window_resumed!r}")
    sel.zoom(None, None)
    same_stats(rec, sel.stats()["ch2"], oracle_stats(1, 0, 269), "Selection cleared zoom stats ch2")
    view_s1 = small.view(name="indep1", pixels=20)
    view_s2 = small.view(name="indep2", pixels=20)
    view_s1.device.zoom(stamp(0), stamp(5))
    s1_window = view_s1.device.read()["window"]
    rec.check(s1_window == [stamp(0), stamp(5)], "s1 zoomed window")
    s2_last0 = view_s2.device.read()["channels"]["ch1"][-1][0]
    rec.check(s2_last0 == stamp(269), "s2 unaffected by s1 zoom")
    view_s1.device.pause(True)
    frozen_s1_ch1 = view_s1.device.stats()["ch1"]
    feed(small, 270, 271, names3)
    s2_last1 = view_s2.device.read()["channels"]["ch1"][-1][0]
    rec.check(s2_last1 == stamp(270), "s2 sees append while s1 paused")
    same_stats(rec, view_s1.device.stats()["ch1"], frozen_s1_ch1, "s1 frozen stats stable vs captured")
    same_stats(rec, view_s1.device.stats()["ch1"], oracle_stats(0, 0, 5), "s1 frozen zoom stats vs oracle")
    before_keys, before_bounds = sel.keys, sel.bounds
    invalid_calls = [lambda: sel.channels(["nope"]), lambda: sel.channels([]), lambda: sel.zoom(stamp(20), stamp(10))]
    invalid_labels = ["unknown channel", "empty channels", "reversed zoom"]
    for label, call in zip(invalid_labels, invalid_calls):
        raised = False
        try:
            call()
        except ValueError:
            raised = True
        rec.check(raised, f"Selection {label} raises ValueError")
    rec.check((sel.keys, sel.bounds) == (before_keys, before_bounds), "Selection unchanged after invalid calls")


def sec_monitoring_history_stats(rec, ctx):
    """monitoring.HistoryStats renders chart.stats() rows (count/min/max/mean, .6g default formatting)."""
    small = ctx["small"]
    view = small.view(name="monchart", pixels=50)
    view.device.zoom(stamp(100), stamp(109))
    rows = HistoryStats(view.device).state()["rows"]
    row_keys = [r["key"] for r in rows]
    rec.check(row_keys == ctx["names3"], f"HistoryStats keys={row_keys!r}")
    for ch0, row in enumerate(rows):
        exp = oracle_stats(ch0, 100, 109)
        key = row["key"]
        rec.check(row["count"] == exp["count"], f"HistoryStats {key} count")
        formatted_ok = (row["minimum"] == format(exp["minimum"], ".6g")
                        and row["maximum"] == format(exp["maximum"], ".6g")
                        and row["mean"] == format(exp["mean"], ".6g"))
        rec.check(formatted_ok, f"HistoryStats {key} .6g text row={row!r} exp={exp!r}")
        parsed_ok = all(abs(float(row[field]) - exp[field]) <= half_last_digit(exp[field]) + 1e-12
                        for field in ("minimum", "maximum", "mean"))
        rec.check(parsed_ok, f"HistoryStats {key} parsed .6g within half-digit row={row!r} exp={exp!r}")


def sec_big_pause_append(rec, ctx):
    """Pause the big standalone chart, keep appending: indices/times stay contiguous, retention slides."""
    series = ctx["big"]
    device = ctx["big_view"].device
    device.pause(True)
    frozen_last = device.read()["channels"]["ch1"][-1][0]
    rec.check(frozen_last == stamp(TOTAL - 1), f"big frozen last={frozen_last!r}")
    feed(series, TOTAL, TOTAL + 10, NAMES)
    rec.check(device.paused is True, "big chart still paused")
    still_last = device.read()["channels"]["ch1"][-1][0]
    rec.check(still_last == frozen_last, "big chart display still frozen")
    device.resume()
    first_idx = TOTAL + 10 - CAPACITY
    for ch0, name in enumerate(NAMES):
        rows = series.rows[name]
        rec.check(len(rows) == CAPACITY, f"{name} len after pause-append={len(rows)}")
        rec.check(rows[0] == (stamp(first_idx), val(ch0, first_idx)), f"{name} first after slide={rows[0]!r}")
        rec.check(rows[-1] == (stamp(TOTAL + 9), val(ch0, TOTAL + 9)), f"{name} last after append={rows[-1]!r}")
        tail_ok = all(rows[-10 + k] == (stamp(TOTAL + k), val(ch0, TOTAL + k)) for k in range(10))
        rec.check(tail_ok, f"{name} appended tail contiguous, none lost")
        same_stats(rec, series.stats(name), oracle_stats(ch0, first_idx, TOTAL + 9), f"{name} stats after slide")
    rec.metrics["big_total_appended_per_channel_final"] = TOTAL + 10


UNCOVERED = [
    "No sequence-number API: sample index is inferred from integer-ms timestamps (stamp/10); Series stores (time,value) only.",
    "No sample-rate enforcement or capacity-as-time-span: capacity is a per-channel row count; 100 Hz is the feeding pattern only.",
    "Linked paused views intentionally delegate stats/export to the live shared Selection (covered as actual semantics, not frozen).",
    "FFT/spectrum, SVG/PNG export, segments/reference layers, unit conversion via stats(unit=), clear/rotate/trim: not covered (out of this task list).",
    "Concurrency of append vs read, and multi-threaded pause/resume races: not covered.",
    "Wide-format CSV: API writes long-table channel,time,value,unit only; Series.export groups by channel, Selection.rows() sorts by time.",
]


def main():
    """Run all sections in order and write result.json into the evidence directory."""
    rec = Recorder()
    ctx = {}
    for name, fn in (("capacity_retention_190k", sec_capacity),
                     ("raw_vs_display_sampling", sec_raw_vs_display),
                     ("fixed_interval_stats_oracle", sec_interval_stats),
                     ("csv_export_boundaries_full", sec_csv_export),
                     ("standalone_pause_freeze", sec_standalone_pause),
                     ("shared_selection_linkage", sec_shared_selection),
                     ("monitoring_history_stats", sec_monitoring_history_stats),
                     ("big_pause_append_continuity", sec_big_pause_append)):
        rec.run(name, fn, ctx)
    total_pass = sum(s["pass"] for s in rec.sections.values())
    total_fail = sum(s["fail"] for s in rec.sections.values())
    summary = dict(sdk_root=str(SDK), out_dir=str(OUT), channels=len(NAMES), capacity=CAPACITY,
                   total_appended=TOTAL, stamp_step_ms=STEP_MS,
                   value_formula="VAL(ch0,i)=ch0*1000000+i*0.5, T(i)=i*10 (integer ms stamps)",
                   tolerances=dict(count="exact", minimum="exact", maximum="exact",
                                   mean="abs <= max(1e-6, |expected|*1e-12)", csv_value="exact float round-trip",
                                   full_csv_sum="abs <= 1e-3 (math.fsum vs Fraction)",
                                   history_stats_mean="exact .6g text equality vs format(oracle); parsed float within half of last .6g digit"),
                   sections=rec.sections, metrics=rec.metrics, failures=rec.failures,
                   uncovered=UNCOVERED, total_pass=total_pass, total_fail=total_fail,
                   ok=total_fail == 0)
    (OUT / "result.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8")
    shown_metrics = {k: v for k, v in rec.metrics.items() if "sha256" not in k}
    print(json.dumps(dict(ok=summary["ok"], total_pass=total_pass, total_fail=total_fail,
                         sections=rec.sections, metrics=shown_metrics), ensure_ascii=False))
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
