"""Round 4 History persistence safety: append, atomic replace, recovery and isolation."""
import csv
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from evidence import workspace

out = workspace()
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
           USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))
(out / "user").mkdir()
(out / "profile").mkdir()
for key in ("CORIG_PREVIEW", "CORIG_DEMO", "CORIG_REPLAY", "CORIG_EXERCISE",
            "CORIG_HIDDEN", "CORIG_APP_ID", "CORIG_SECRET", "CORIG_PROFILE"):
    os.environ.pop(key, None)
os.environ.update(env)
sdk = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
if sdk.is_file():
    sdk = sdk.parent
sdk_path = sdk / "sdk" if (sdk / "sdk").is_dir() else sdk
sys.path.insert(0, str(sdk_path))

import corig.replay as replay_module
from corig.replay import History
from corig.resources.recorder import RecordGroup, Recorder
from corig.series import Series
from corig.streams import Samples, SampleStream


def expect_raises(error_type, call, text=""):
    try:
        call()
    except error_type as error:
        if text:
            assert text in str(error), (text, str(error))
        return error
    raise AssertionError(f"Expected {error_type.__name__} containing {text!r}")


def values(selection):
    return [(row["channel"], row["time"], row["value"], row["unit"]) for row in selection.rows()]


def raw_append(path, data):
    """Attempt a non-cooperating append; return False when the OS rejects the writer."""
    try:
        with path.open("ab") as raw:
            raw.write(data)
            raw.flush()
    except PermissionError:
        return False
    return True


checks = []


def continuous_and_restart():
    folder = out / "history-basic"
    history = History(folder)
    assert history.recordings() == []
    history.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    first = (folder / "trace.csv").read_bytes()
    history.append("trace.csv", 1.0, {"V": None})
    history.append("trace.csv", 2.0, {"V": 2.5})
    raw = (folder / "trace.csv").read_bytes()
    assert raw.startswith(first), "Append rewrote existing rows"
    reopened = History(folder)
    assert reopened.recordings() == ["trace.csv"]
    selection = reopened.load("trace.csv")
    assert values(selection) == [("V", 0.0, 1.0, "V"), ("V", 1.0, None, "V"), ("V", 2.0, 2.5, "V")]
    assert reopened.state()["count"] == 3 and reopened.state()["current"]["time"] == 0.0
    reopened.append("trace.csv", 3.0, {"V": 4.0})
    assert [row["time"] for row in History(folder).load("trace.csv").rows()] == [0.0, 1.0, 2.0, 3.0]
    history.append("multi.csv", 10, {"T": 20, "P": 1}, units={"T": "°C", "P": "bar"})
    history.append("multi.csv", 11, {"T": 21})
    multi = History(folder).load("multi.csv").rows()
    assert len(multi) == 3
    assert {(row["channel"], row["time"], row["value"], row["unit"]) for row in multi} == {
        ("T", 10.0, 20.0, "°C"), ("P", 10.0, 1.0, "bar"), ("T", 11.0, 21.0, "°C")}
    # Existing 007-style History CSV written by Series.export stays compatible and is not rewritten.
    legacy = Series({"temp": "°C"})
    for i in range(4):
        legacy.append(float(i), temp=20.0 + i)
    legacy.export(folder / "temperatures.csv")
    before = (folder / "temperatures.csv").read_bytes()
    old = History(folder)
    old.append("temperatures.csv", 4.0, {"temp": 24.0}, units={"temp": "°C"})
    after = (folder / "temperatures.csv").read_bytes()
    assert after.startswith(before) and after != before
    rows = History(folder).load("temperatures.csv").rows()
    assert len(rows) == 5 and rows[-1]["time"] == 4.0 and rows[-1]["value"] == 24.0
    # A header-only History CSV can receive its first sample with an explicit schema.
    (folder / "empty-valid.csv").write_bytes(b"channel,time,value,unit\r\n")
    old.append("empty-valid.csv", 0.5, {"speed": 12.0}, units={"speed": "rpm"})
    assert values(History(folder).load("empty-valid.csv")) == [("speed", 0.5, 12.0, "rpm")]
    checks.append("continuous_and_restart")


def protection():
    folder = out / "history-protect"
    history = History(folder)
    history.append("valid.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    target = folder / "valid.csv"
    before = target.read_bytes()
    record = folder / "rec.csv"
    record.write_bytes(b"frame,received_ns,ch1\r\n1,0,1.0\r\n")
    record_before = record.read_bytes()
    expect_raises(ValueError, lambda: history.append("rec.csv", 1.0, {"ch1": 2.0}, units={"ch1": ""}), "header")
    assert record.read_bytes() == record_before
    junk = folder / "junk.csv"
    junk.write_bytes(b"unrelated user file\n")
    junk_before = junk.read_bytes()
    expect_raises(ValueError, lambda: history.append("junk.csv", 1.0, {"V": 2.0}, units={"V": "V"}))
    assert junk.read_bytes() == junk_before
    empty = folder / "empty.csv"
    empty.write_bytes(b"")
    expect_raises(ValueError, lambda: history.append("empty.csv", 0.0, {"V": 1.0}, units={"V": "V"}))
    assert empty.read_bytes() == b""
    for call in (
        lambda: history.append("valid.csv", 1.0, {"V": 2.0}, units={"V": "mV"}),
        lambda: history.append("valid.csv", 1.0, {"other": 2.0}),
        lambda: history.append("valid.csv", 0.0, {"V": 2.0}),
        lambda: history.append("valid.csv", -1.0, {"V": 2.0}),
        lambda: history.append("valid.csv", 1.0, {"V": float("nan")}),
        lambda: history.append("valid.csv", 1.0, {"V": float("inf")}),
        lambda: history.append("valid.csv", float("inf"), {"V": 2.0}),
        lambda: history.append("valid.csv", 1.0, {"V": "2.0"}),
        lambda: history.append("valid.csv", 1.0, {"V": True}),
        lambda: history.append("valid.csv", True, {"V": 2.0}),
        lambda: history.append("valid.csv", "2.0", {"V": 2.0}),
        lambda: history.append("valid.csv", 1.0, {}),
    ):
        expect_raises(ValueError, call)
        assert target.read_bytes() == before
    expect_raises(ValueError, lambda: history.append("new.csv", 0.0, {"V": 1.0}))
    expect_raises(ValueError, lambda: history.append("new.csv", 0.0, {"V": 1.0}, units={"T": "°C"}))
    assert not (folder / "new.csv").exists()
    for bad in ("../escape.csv", "sub/file.csv", "file.txt", "", ".", "..", "a\\b.csv", "a\0b.csv"):
        expect_raises(ValueError, lambda bad=bad: history.append(bad, 0.0, {"V": 1.0}, units={"V": "V"}))
    assert not (out / "escape.csv").exists() and not (folder / "file.txt").exists()
    directory = folder / "folder.csv"
    directory.mkdir()
    expect_raises(ValueError, lambda: history.append("folder.csv", 0.0, {"V": 1.0}, units={"V": "V"}))
    assert directory.is_dir()
    link = folder / "link.csv"
    try:
        link.symlink_to(target)
    except OSError:
        pass
    else:
        expect_raises(ValueError, lambda: history.append("link.csv", 1.0, {"V": 2.0}))
        assert target.read_bytes() == before
    checks.append("protection")


def failure_recovery():
    folder = out / "history-fail"
    history = History(folder)
    history.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    history.append("trace.csv", 1.0, {"V": 2.0})
    target = folder / "trace.csv"
    before = target.read_bytes()
    original_write = os.write
    calls = []
    def partial_then_fail(fd, data):
        calls.append(1)
        if len(calls) == 1:
            return original_write(fd, bytes(data)[:7])
        raise OSError("disk full")
    with patch("corig.replay.os.write", partial_then_fail):
        expect_raises(OSError, lambda: history.append("trace.csv", 2.0, {"V": 3.0}))
    assert target.read_bytes() == before, "Failed append left partial or altered bytes"
    with patch("corig.replay.os.fsync", side_effect=OSError("disk full")):
        expect_raises(OSError, lambda: history.append("trace.csv", 2.0, {"V": 3.0}))
    assert target.read_bytes() == before, "Failed fsync did not roll back append"
    history.append("trace.csv", 2.0, {"V": 3.0})
    assert len(History(folder).load("trace.csv").rows()) == 3
    new_calls = []
    def fail_new(fd, data):
        new_calls.append(1)
        if len(new_calls) == 1:
            return original_write(fd, bytes(data)[:10])
        raise OSError("disk full")
    with patch("corig.replay.os.write", fail_new):
        expect_raises(OSError, lambda: history.append("failed.csv", 0.0, {"V": 1.0}, units={"V": "V"}))
    assert not (folder / "failed.csv").exists(), "Failed new recording left a file"
    history.append("failed.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    assert len(History(folder).load("failed.csv").rows()) == 1
    # Unterminated complete row is preserved; unterminated incomplete fragments are ignored and trimmed.
    tails = folder / "tails.csv"
    history.append("tails.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    good = tails.read_bytes()
    tails.write_bytes(good + b"V,1.0,2.0,V")
    assert len(History(folder).load("tails.csv").rows()) == 2
    History(folder).append("tails.csv", 2.0, {"V": 3.0})
    assert [row["time"] for row in History(folder).load("tails.csv").rows()] == [0.0, 1.0, 2.0]
    assert tails.read_bytes().startswith(good)
    tails.write_bytes(good + b"V,1.5,")
    assert len(History(folder).load("tails.csv").rows()) == 1
    History(folder).append("tails.csv", 1.0, {"V": 2.0})
    assert b"V,1.5," not in tails.read_bytes()
    assert [row["time"] for row in History(folder).load("tails.csv").rows()] == [0.0, 1.0]
    tails.write_bytes(good + "V,1.0,2.0,°".encode("utf8"))
    assert len(History(folder).load("tails.csv").rows()) == 1
    History(folder).append("tails.csv", 1.0, {"V": 2.0})
    assert "°".encode("utf8") not in tails.read_bytes()
    # Terminated corruption at the tail or middle is rejected without modifying the file.
    corrupt = good + b"V,1.0,2.0\r\n"
    tails.write_bytes(corrupt)
    expect_raises(ValueError, lambda: History(folder).load("tails.csv"))
    expect_raises(ValueError, lambda: History(folder).append("tails.csv", 2.0, {"V": 3.0}))
    assert tails.read_bytes() == corrupt
    middle = good + b"broken,row\r\nV,3.0,4.0,V\r\n"
    tails.write_bytes(middle)
    expect_raises(ValueError, lambda: History(folder).load("tails.csv"))
    expect_raises(ValueError, lambda: History(folder).append("tails.csv", 4.0, {"V": 5.0}))
    assert tails.read_bytes() == middle
    stale = folder / ".stale.csv.tmp"
    stale.write_bytes(b"partial hidden temp")
    history.append("stale-check.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    assert ".stale.csv.tmp" not in history.recordings()
    assert values(History(folder).load("stale-check.csv")) == [("V", 0.0, 1.0, "V")]
    checks.append("failure_recovery")


def replacement_and_export_failure():
    folder = out / "history-replace"
    series = Series({"V": "V"})
    series.append(0.0, V=1.5)
    series.append(1.0, V=2.5)
    target = folder / "export.csv"
    folder.mkdir()
    target.write_bytes(b"old-user-bytes")
    expect_raises(FileExistsError, lambda: series.export(target))
    assert target.read_bytes() == b"old-user-bytes"
    selection = series.selection(["V"], start=0.0, end=2.0)
    expect_raises(FileExistsError, lambda: selection.export(target))
    assert target.read_bytes() == b"old-user-bytes"
    expect_raises(ValueError, lambda: series.export(target, replace=1))
    series.export(target, replace=True)
    with target.open(encoding="utf8", newline="") as stream:
        rows = list(csv.reader(stream))
    assert rows == [["channel", "time", "value", "unit"], ["V", "0.0", "1.5", "V"], ["V", "1.0", "2.5", "V"]], rows
    selection = series.selection(["V"], start=1.0, end=2.0)
    selection.export(target, replace=True)
    with target.open(encoding="utf8", newline="") as stream:
        rows = list(csv.reader(stream))
    assert rows == [["channel", "time", "value", "unit"], ["V", "1.0", "2.5", "V"]], rows
    assert values(History(folder).load("export.csv")) == [("V", 1.0, 2.5, "V")]
    directory = folder / "directory.csv"
    directory.mkdir()
    expect_raises(ValueError, lambda: series.export(directory, replace=True))
    assert directory.is_dir()
    real = folder / "real.csv"
    real.write_bytes(b"real-bytes")
    link = folder / "link.csv"
    try:
        link.symlink_to(real)
    except OSError:
        pass
    else:
        expect_raises(ValueError, lambda: series.export(link, replace=True))
        assert real.read_bytes() == b"real-bytes"
    # Failed replace operations keep the old destination and clean temporary files.
    target.write_bytes(b"old-target")
    with patch("corig.series.os.replace", side_effect=OSError("locked")):
        expect_raises(OSError, lambda: series.export(target, replace=True))
    assert target.read_bytes() == b"old-target"
    assert not [p for p in folder.iterdir() if p.suffix == ".tmp"]
    target.write_bytes(b"old-target")
    with patch("corig.series.os.fsync", side_effect=OSError("disk full")):
        expect_raises(OSError, lambda: series.export(target, replace=True))
    assert target.read_bytes() == b"old-target"
    assert not [p for p in folder.iterdir() if p.suffix == ".tmp"]
    class BrokenWriter:
        def __init__(self, stream): pass
        def writerow(self, row): pass
        def writerows(self, rows): raise OSError("disk full")
    fresh = folder / "fresh.csv"
    with patch("corig.series.csv.writer", lambda stream: BrokenWriter(stream)):
        expect_raises(OSError, lambda: series.export(fresh))
    assert not fresh.exists(), "Failed new export left a partial file"
    failed_replace = folder / "fresh-replace.csv"
    with patch("corig.series.os.fsync", side_effect=OSError("disk full")):
        expect_raises(OSError, lambda: series.export(failed_replace, replace=True))
    assert not failed_replace.exists() and not [p for p in folder.iterdir() if p.suffix == ".tmp"]
    exclusive = folder / "exclusive.csv"
    seen = []
    real_writer = csv.writer
    def hooked_writer(stream):
        seen.append(raw_append(exclusive, b"external\r\n"))
        return real_writer(stream)
    with patch("corig.series.csv.writer", hooked_writer):
        series.export(exclusive)
    if os.name == "nt":
        assert seen == [False], "New export must deny concurrent raw writers"
    with exclusive.open(encoding="utf8", newline="") as stream:
        assert list(csv.reader(stream)) == [
            ["channel", "time", "value", "unit"], ["V", "0.0", "1.5", "V"], ["V", "1.0", "2.5", "V"]]
    checks.append("replacement_and_export_failure")


def capacity_isolation():
    folder = out / "history-capacity"
    bounded = Series({"temp": "°C"}, capacity=4)
    history = History(folder)
    for index in range(10):
        bounded.append(float(index), temp=float(index))
        history.append("all.csv", float(index), {"temp": float(index)}, units={"temp": "°C"})
    assert len(bounded.samples("temp")) == 4
    assert [value for _, value in bounded.samples("temp")] == [6.0, 7.0, 8.0, 9.0]
    before = (folder / "all.csv").read_bytes()
    bounded.clear()
    bounded.rotate("old")
    assert bounded.samples("temp") == [] and len(bounded.samples("temp", segment="old")) == 0
    assert (folder / "all.csv").read_bytes() == before
    rows = History(folder).load("all.csv").rows()
    assert len(rows) == 10 and [row["value"] for row in rows] == [float(i) for i in range(10)]
    checks.append("capacity_isolation")


def recorder_guard():
    stream = SampleStream(1)
    recorder = Recorder(stream)
    try:
        existing = out / "existing-recorder.csv"
        existing.write_bytes(b"keep-existing")
        expect_raises(FileExistsError, lambda: recorder.start(str(existing)))
        assert existing.read_bytes() == b"keep-existing" and not recorder.state()["recording"]
        class BrokenWriter:
            def __init__(self, stream): pass
            def writerow(self, row): raise OSError("disk full")
        failed = out / "failed-recorder.csv"
        with patch("corig.resources.recorder.csv.writer", lambda stream: BrokenWriter(stream)):
            expect_raises(OSError, lambda: recorder.start(str(failed)))
        assert not failed.exists() and not recorder.state()["recording"]
        good = out / "good-recorder.csv"
        recorder.start(str(good))
        if os.name == "nt":
            assert raw_append(good, b"external\r\n") is False
        stream.publish(Samples(1, 1_000_000_000, ((1.5,),)))
        recorder.stop()
        with good.open(encoding="utf8", newline="") as handle:
            rows = list(csv.reader(handle))
        assert rows[0] == ["frame", "received_ns", "ch1"] and len(rows) == 2 and rows[1][2] == "1.5", rows
        assert recorder.state()["written"] == 1 and recorder.state()["pending"] == 0
        assert not recorder.state()["recording"]
    finally:
        recorder.close()
    checks.append("recorder_guard")


def record_group_guard():
    existing = out / "existing-group"
    existing.mkdir()
    (existing / "keep.txt").write_text("keep", encoding="utf8")
    fast, slow = SampleStream(1), SampleStream(1)
    group = RecordGroup(fast=fast, slow=slow)
    try:
        expect_raises(FileExistsError, lambda: group.start(str(existing)))
        assert (existing / "keep.txt").read_text("utf8") == "keep"
        assert sorted(p.name for p in existing.iterdir()) == ["keep.txt"]
        assert not any(r.state()["recording"] for r in group.channels.values())
        folder = out / "group-failed"
        def fail(path):
            raise OSError("injected")
        with patch.object(group.channels["slow"], "start", side_effect=fail):
            expect_raises(OSError, lambda: group.start(str(folder)), "injected")
        assert not folder.exists(), "Failed RecordGroup.start left its new folder"
        assert not any(r.state()["recording"] for r in group.channels.values())
        assert group.history == [] and all(r.state()["written"] == 0 for r in group.channels.values())
        folder2 = out / "group-failed-header"
        def fail_after_header(path):
            Path(path).write_bytes(b"frame,received_ns,ch1\r\n")
            raise OSError("injected header")
        with patch.object(group.channels["slow"], "start", side_effect=fail_after_header):
            expect_raises(OSError, lambda: group.start(str(folder2)), "injected header")
        assert not folder2.exists(), "Failed RecordGroup.start left header-only residue"
        assert group.history == []
        folder3 = out / "group-kept"
        def fail_after_data(path):
            fast.publish(Samples(1, 1_000_000_000, ((4.5,),)))
            raise OSError("injected after data")
        with patch.object(group.channels["slow"], "start", side_effect=fail_after_data):
            expect_raises(OSError, lambda: group.start(str(folder3)), "injected after data")
        assert folder3.is_dir() and (folder3 / "fast.csv").is_file()
        assert not (folder3 / "slow.csv").exists()
        with (folder3 / "fast.csv").open(encoding="utf8", newline="") as handle:
            rows = list(csv.reader(handle))
        assert rows[0] == ["frame", "received_ns", "ch1"] and len(rows) == 2 and rows[1][2] == "4.5", rows
        assert len(group.history) == 1 and group.history[0]["fast"]["written"] == 1, group.history
        assert all(not r.state()["recording"] for r in group.channels.values())
    finally:
        group.close()
    active_folder = out / "group-active"
    active = RecordGroup(a=SampleStream(1), b=SampleStream(1))
    try:
        active.start(str(active_folder))
        if os.name == "nt":
            assert raw_append(active_folder / "a.csv", b"external\r\n") is False
            assert raw_append(active_folder / "b.csv", b"external\r\n") is False
    finally:
        active.close()
    assert b"external" not in (active_folder / "a.csv").read_bytes()
    assert b"external" not in (active_folder / "b.csv").read_bytes()
    checks.append("record_group_guard")


def cross_process_append():
    folder = out / "history-processes"
    history = History(folder)
    history.append("concurrent.csv", -1.0, {"A": 0.0, "B": 0.0}, units={"A": "V", "B": "V"})
    script = (
        "import sys, time\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from corig.replay import History\n"
        "history = History(sys.argv[2])\n"
        "for index in range(12):\n"
        "    history.append('concurrent.csv', float(index), {sys.argv[3]: float(index)})\n"
        "    time.sleep(0.002)\n"
    )
    processes = [subprocess.Popen([sys.executable, "-B", "-c", script, str(sdk_path), str(folder), channel],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                 for channel in ("A", "B")]
    for process in processes:
        stdout, stderr = process.communicate(timeout=30)
        assert process.returncode == 0, (process.returncode, stdout[-500:], stderr[-1000:])
    rows = History(folder).load("concurrent.csv").rows()
    assert len(rows) == 26, len(rows)
    assert len({(row["channel"], row["time"]) for row in rows}) == 26
    assert [row["time"] for row in rows if row["channel"] == "A"] == [-1.0] + [float(i) for i in range(12)]
    assert [row["time"] for row in rows if row["channel"] == "B"] == [-1.0] + [float(i) for i in range(12)]
    checks.append("cross_process_append")


def r6_before_write_external():
    folder = out / "r6-before"
    history = History(folder)
    history.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path = folder / "trace.csv"
    base = path.read_bytes()
    external = b"V,1.0,2.5,V\r\n"
    real_open = replay_module._open_recording
    armed = []
    def hooked_open(file, *, create=False):
        if not armed and not create and os.path.abspath(os.fspath(file)) == os.path.abspath(str(path)):
            armed.append(True)
            assert raw_append(path, external), "External append before our open should succeed"
        return real_open(file, create=create)
    with patch.object(replay_module, "_open_recording", hooked_open):
        expect_raises(ValueError, lambda: history.append("trace.csv", 1.0, {"V": 3.0}), "changed")
    assert armed and path.read_bytes() == base + external
    assert values(History(folder).load("trace.csv")) == [("V", 0.0, 1.0, "V"), ("V", 1.0, 2.5, "V")]
    checks.append("r6_before_write_external")


def r6_during_write_external():
    folder = out / "r6-during"
    history = History(folder)
    history.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path = folder / "trace.csv"
    base = path.read_bytes()
    external = b"V,1.0,2.5,V\r\n"
    real_write = os.write
    events = []
    def hooked_write(fd, data):
        if not events:
            events.append(raw_append(path, external))
        return real_write(fd, bytes(data))
    with patch("corig.replay.os.write", hooked_write):
        history.append("trace.csv", 1.0, {"V": 3.0})
    assert events == [False], "OS share mode must reject a new raw writer during append"
    assert path.read_bytes() == base + b"V,1.0,3.0,V\r\n"
    assert values(History(folder).load("trace.csv")) == [("V", 0.0, 1.0, "V"), ("V", 1.0, 3.0, "V")]

    folder2 = out / "r6-after"
    history2 = History(folder2)
    history2.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path2 = folder2 / "trace.csv"
    base2 = path2.read_bytes()
    external_after = b"V,2.0,7.5,V\r\n"
    real_fsync = os.fsync
    events2 = []
    def hooked_fsync(fd):
        if not events2:
            events2.append(raw_append(path2, external_after))
        return real_fsync(fd)
    with patch("corig.replay.os.fsync", hooked_fsync):
        history2.append("trace.csv", 1.0, {"V": 3.0})
    assert events2 == [False]
    assert path2.read_bytes() == base2 + b"V,1.0,3.0,V\r\n"
    assert external_after not in path2.read_bytes()

    # Replacement/deletion is blocked while our exclusive-share handle is open.
    folder3 = out / "r6-replace-during"
    history3 = History(folder3)
    history3.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path3 = folder3 / "trace.csv"
    base3 = path3.read_bytes()
    temp3 = folder3 / "replacement.tmp"
    temp3.write_bytes(base3 + b"V,1.0,2.5,V\r\n")
    replace_events = []
    def hooked_write3(fd, data):
        if not replace_events:
            try:
                os.replace(temp3, path3)
            except PermissionError:
                replace_events.append(False)
            else:
                replace_events.append(True)
        return real_write(fd, bytes(data))
    with patch("corig.replay.os.write", hooked_write3):
        history3.append("trace.csv", 1.0, {"V": 3.0})
    assert replace_events == [False] and temp3.is_file()
    assert path3.read_bytes() == base3 + b"V,1.0,3.0,V\r\n"
    checks.append("r6_during_write_external")


def r6_ftruncate_window():
    # Tail recovery: a raw writer attempting an append immediately before ftruncate is rejected.
    folder = out / "r6-ftruncate-tail"
    history = History(folder)
    history.append("tail.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path = folder / "tail.csv"
    good = path.read_bytes()
    path.write_bytes(good + b"V,1.5,")
    external = b"V,1.0,2.5,V\r\n"
    real_ftruncate = os.ftruncate
    events = []
    def hooked_ftruncate(fd, length):
        if not events:
            events.append(raw_append(path, external))
        return real_ftruncate(fd, length)
    error = None
    with patch("corig.replay.os.ftruncate", hooked_ftruncate):
        try:
            history.append("tail.csv", 1.0, {"V": 3.0})
        except Exception as exc:
            error = exc
    assert error is None, error
    assert events == [False], "OS share mode must deny raw append before tail ftruncate"
    assert path.read_bytes() == good + b"V,1.0,3.0,V\r\n" and external not in path.read_bytes()
    assert values(History(folder).load("tail.csv")) == [("V", 0.0, 1.0, "V"), ("V", 1.0, 3.0, "V")]

    # Rollback: a raw writer attempting an append before rollback ftruncate is rejected; bytes stay intact.
    folder2 = out / "r6-ftruncate-rollback"
    history2 = History(folder2)
    history2.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path2 = folder2 / "trace.csv"
    base2 = path2.read_bytes()
    real_write = os.write
    writes = []
    events2 = []
    def hooked_write(fd, data):
        writes.append(True)
        if len(writes) == 1:
            return real_write(fd, bytes(data)[:7])
        raise OSError("disk full")
    def hooked_ftruncate2(fd, length):
        if not events2:
            events2.append(raw_append(path2, external))
        return real_ftruncate(fd, length)
    with patch("corig.replay.os.write", hooked_write), patch("corig.replay.os.ftruncate", hooked_ftruncate2):
        failure = expect_raises(OSError, lambda: history2.append("trace.csv", 2.0, {"V": 4.0}), "disk full")
    assert events2 == [False] and "rollback fsync failed" not in str(failure)
    assert path2.read_bytes() == base2 and external not in path2.read_bytes()
    assert values(History(folder2).load("trace.csv")) == [("V", 0.0, 1.0, "V")]

    # A writer that already holds the recording open blocks our exclusive open before any modification.
    folder3 = out / "r6-held-writer"
    history3 = History(folder3)
    history3.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path3 = folder3 / "trace.csv"
    base3 = path3.read_bytes()
    held = path3.open("ab")
    try:
        blocked = expect_raises(PermissionError, lambda: history3.append("trace.csv", 1.0, {"V": 3.0}), "busy")
        assert "writer" in str(blocked).lower()
        assert path3.read_bytes() == base3
        held.write(b"V,1.0,2.5,V\r\n")
        held.flush()
        os.fsync(held.fileno())
    finally:
        held.close()
    assert path3.read_bytes() == base3 + b"V,1.0,2.5,V\r\n"
    assert values(History(folder3).load("trace.csv")) == [("V", 0.0, 1.0, "V"), ("V", 1.0, 2.5, "V")]
    History(folder3).append("trace.csv", 2.0, {"V": 4.0})
    assert len(History(folder3).load("trace.csv").rows()) == 3
    checks.append("r6_ftruncate_window")


def r6_same_size_replacement():
    folder = out / "r6-replace"
    history = History(folder)
    history.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path = folder / "trace.csv"
    old = path.read_bytes()
    old_st = path.stat()
    replacement = b"channel,time,value,unit\r\nW,0.0,9.9,A\r\n"
    assert len(replacement) == len(old)
    temp = folder / "replacement.tmp"
    temp.write_bytes(replacement)
    os.utime(temp, ns=(old_st.st_atime_ns, old_st.st_mtime_ns))
    real_open = replay_module._open_recording
    injected = []
    def hooked_open(file, *, create=False):
        if (not injected and not create and os.path.abspath(os.fspath(file)) == os.path.abspath(str(path))):
            injected.append(True)
            os.replace(temp, path)
        return real_open(file, create=create)
    with patch.object(replay_module, "_open_recording", hooked_open):
        expect_raises(ValueError, lambda: history.append("trace.csv", 1.0, {"V": 2.0}), "changed")
    assert injected and path.read_bytes() == replacement
    assert values(History(folder).load("trace.csv")) == [("W", 0.0, 9.9, "A")]

    folder2 = out / "r6-replace-read"
    initial = History(folder2)
    initial.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path2 = folder2 / "trace.csv"
    old2 = path2.read_bytes()
    old2_st = path2.stat()
    replacement2 = b"channel,time,value,unit\r\nW,0.0,9.9,A\r\n"
    assert len(replacement2) == len(old2)
    temp2 = folder2 / "replacement.tmp"
    temp2.write_bytes(replacement2)
    os.utime(temp2, ns=(old2_st.st_atime_ns, old2_st.st_mtime_ns))
    real_read = Path.read_bytes
    injected2 = []
    def hooked_read(self):
        data = real_read(self)
        if (not injected2 and os.path.abspath(os.fspath(self)) == os.path.abspath(str(path2))):
            injected2.append(True)
            os.replace(temp2, path2)
        return data
    fresh = History(folder2)
    with patch.object(Path, "read_bytes", hooked_read):
        expect_raises(ValueError, lambda: fresh.append("trace.csv", 1.0, {"V": 2.0}), "changed")
    assert injected2 and path2.read_bytes() == replacement2
    assert values(History(folder2).load("trace.csv")) == [("W", 0.0, 9.9, "A")]
    checks.append("r6_same_size_replacement")


def r6_temp_lock_and_concurrency():
    folder = out / "r6-temp-lock"
    folder.mkdir()
    target = folder / "trace.csv"
    ready = [out / f"r6-temp-lock-ready-{index}" for index in range(2)]
    go = out / "r6-temp-lock-go"
    lock_script = (
        "import json,os,sys,time\n"
        "sys.path.insert(0,sys.argv[1])\n"
        "open(sys.argv[4],\"w\").close()\n"
        "while not os.path.exists(sys.argv[3]): time.sleep(0.005)\n"
        "from corig.replay import _locked_recording\n"
        "with _locked_recording(sys.argv[2], timeout=3.0):\n"
        "    print(json.dumps({\"enter\":time.time()}),flush=True)\n"
        "    time.sleep(0.4)\n"
        "    print(json.dumps({\"leave\":time.time()}),flush=True)\n"
    )
    processes = []
    for index in range(2):
        tempdir = out / f"r6-temp-lock-{index}"
        tempdir.mkdir()
        child_env = dict(env)
        child_env.update(TEMP=str(tempdir), TMP=str(tempdir), TMPDIR=str(tempdir), PYTHONIOENCODING="utf8")
        processes.append(subprocess.Popen(
            [sys.executable, "-B", "-c", lock_script, str(sdk_path), str(target), str(go), str(ready[index])],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=child_env))
    for _ in range(300):
        if all(path.exists() for path in ready):
            break
        __import__("time").sleep(0.01)
    assert all(path.exists() for path in ready), "Lock probe children did not start"
    go.write_text("go", "utf8")
    intervals = []
    for process in processes:
        stdout, stderr = process.communicate(timeout=15)
        assert process.returncode == 0, (process.returncode, stdout[-500:], stderr[-1000:])
        lines = stdout.strip().splitlines()
        assert len(lines) == 2, (stdout, stderr)
        import json
        intervals.append((json.loads(lines[0])["enter"], json.loads(lines[1])["leave"]))
    overlap = min(intervals[0][1], intervals[1][1]) - max(intervals[0][0], intervals[1][0])
    assert overlap <= 0.03, f"Different TEMP processes overlapped by {overlap:.3f}s"

    folder2 = out / "r6-temp-append"
    history = History(folder2)
    history.append("temp.csv", -1.0, {"A": 0.0, "B": 0.0}, units={"A": "V", "B": "V"})
    append_script = (
        "import sys,time\n"
        "sys.path.insert(0,sys.argv[1])\n"
        "from corig.replay import History\n"
        "history=History(sys.argv[2])\n"
        "for index in range(10):\n"
        "    value=float(index)+(0.5 if sys.argv[3]==\"A\" else 0.25)\n"
        "    history.append(\"temp.csv\", float(index), {sys.argv[3]: value})\n"
        "    time.sleep(0.002)\n"
    )
    workers = []
    for index, channel in enumerate(("A", "B")):
        tempdir = out / f"r6-temp-append-{index}"
        tempdir.mkdir()
        child_env = dict(env)
        child_env.update(TEMP=str(tempdir), TMP=str(tempdir), TMPDIR=str(tempdir), PYTHONIOENCODING="utf8")
        workers.append(subprocess.Popen(
            [sys.executable, "-B", "-c", append_script, str(sdk_path), str(folder2), channel],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=child_env))
    for process in workers:
        stdout, stderr = process.communicate(timeout=30)
        assert process.returncode == 0, (process.returncode, stdout[-500:], stderr[-1000:])
    rows = History(folder2).load("temp.csv").rows()
    assert len(rows) == 22 and len({(row["channel"], row["time"]) for row in rows}) == 22
    expected = {("A", -1.0): 0.0, ("B", -1.0): 0.0}
    for index in range(10):
        expected[("A", float(index))] = float(index) + 0.5
        expected[("B", float(index))] = float(index) + 0.25
    assert {(row["channel"], row["time"]): row["value"] for row in rows} == expected
    restarted = History(folder2)
    restarted.append("temp.csv", 10.0, {"A": 10.5})
    rows = History(folder2).load("temp.csv").rows()
    assert len(rows) == 23 and [row["value"] for row in rows if row["channel"] == "A" and row["time"] == 10.0] == [10.5]
    checks.append("r6_temp_lock_and_concurrency")


def r6_partial_write_external():
    folder = out / "r6-partial"
    history = History(folder)
    history.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path = folder / "trace.csv"
    base = path.read_bytes()
    external = b"V,1.0,2.5,V\r\n"
    real_write = os.write
    target = []
    calls = []
    events = []
    def hooked_write(fd, data):
        if not target:
            target.append(fd)
        if fd == target[0]:
            if not calls:
                events.append(raw_append(path, external))
            calls.append(True)
            if len(calls) == 1:
                return real_write(fd, bytes(data)[:7])
            raise OSError("disk full")
        return real_write(fd, bytes(data))
    with patch("corig.replay.os.write", hooked_write):
        expect_raises(OSError, lambda: history.append("trace.csv", 2.0, {"V": 4.0}), "disk full")
    assert events == [False] and path.read_bytes() == base
    assert values(History(folder).load("trace.csv")) == [("V", 0.0, 1.0, "V")]
    history.append("trace.csv", 2.0, {"V": 4.0})
    assert len(History(folder).load("trace.csv").rows()) == 2
    checks.append("r6_partial_write_external")


def r6_fsync_external():
    folder = out / "r6-fsync-deny"
    history = History(folder)
    history.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path = folder / "trace.csv"
    base = path.read_bytes()
    external = b"V,1.0,2.5,V\r\n"
    real_fsync = os.fsync
    calls = []
    events = []
    def failing_fsync(fd):
        calls.append(True)
        if len(calls) == 1:
            events.append(raw_append(path, external))
            raise OSError("disk full")
        return real_fsync(fd)
    with patch("corig.replay.os.fsync", failing_fsync):
        expect_raises(OSError, lambda: history.append("trace.csv", 1.0, {"V": 3.0}), "disk full")
    assert events == [False] and path.read_bytes() == base
    assert values(History(folder).load("trace.csv")) == [("V", 0.0, 1.0, "V")]

    # Rollback fsync failure is reported, not silently treated as a durable rollback.
    folder2 = out / "r6-fsync-rollback"
    history2 = History(folder2)
    history2.append("trace.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path2 = folder2 / "trace.csv"
    base2 = path2.read_bytes()
    calls2 = []
    def flaky_fsync(fd):
        calls2.append(True)
        if len(calls2) == 1:
            raise OSError("disk full")
        if len(calls2) == 2:
            raise OSError("rollback flush failed")
        return real_fsync(fd)
    with patch("corig.replay.os.fsync", flaky_fsync):
        failure = expect_raises(OSError, lambda: history2.append("trace.csv", 1.0, {"V": 3.0}), "rollback fsync failed")
    assert "disk full" in str(failure) and "rollback flush failed" in str(failure)
    assert path2.read_bytes() == base2
    history2.append("trace.csv", 1.0, {"V": 3.0})
    assert len(History(folder2).load("trace.csv").rows()) == 2
    checks.append("r6_fsync_external")


def r6_tail_recovery_failure():
    folder = out / "r6-tail"
    history = History(folder)
    history.append("tail.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    path = folder / "tail.csv"
    good = path.read_bytes()
    path.write_bytes(good + b"V,1.5,")
    real_write = os.write
    calls = []
    def fail_partial(fd, data):
        calls.append(True)
        if len(calls) == 1:
            return real_write(fd, bytes(data)[:7])
        raise OSError("disk full")
    with patch("corig.replay.os.write", fail_partial):
        expect_raises(OSError, lambda: History(folder).append("tail.csv", 1.0, {"V": 2.0}), "disk full")
    assert path.read_bytes() == good
    assert values(History(folder).load("tail.csv")) == [("V", 0.0, 1.0, "V")]
    path.write_bytes(good + b"V,1.5,")
    with patch("corig.replay.os.fsync", side_effect=OSError("disk full")):
        failure = expect_raises(OSError, lambda: History(folder).append("tail.csv", 1.0, {"V": 2.0}), "rollback fsync failed")
    assert "disk full" in str(failure) and path.read_bytes() == good
    # Pre-open external completion is detected before trimming and preserved byte-for-byte.
    path.write_bytes(good + b"V,1.5,")
    external = b"V,1.0,2.5,V\r\nV,2.0,3.5,V\r\n"
    real_open = replay_module._open_recording
    armed = []
    temp = folder / "external.tmp"
    def hooked_open(file, *, create=False):
        if (not armed and not create and os.path.abspath(os.fspath(file)) == os.path.abspath(str(path))):
            armed.append(True)
            temp.write_bytes(good + external)
            os.replace(temp, path)
        return real_open(file, create=create)
    with patch.object(replay_module, "_open_recording", hooked_open):
        expect_raises(ValueError, lambda: History(folder).append("tail.csv", 3.0, {"V": 4.5}), "changed")
    assert armed and path.read_bytes() == good + external
    assert values(History(folder).load("tail.csv")) == [
        ("V", 0.0, 1.0, "V"), ("V", 1.0, 2.5, "V"), ("V", 2.0, 3.5, "V")]
    # Tail recovery + partial write failure: external writer is denied and our partial bytes are removed.
    path.write_bytes(good + b"V,1.5,")
    real_write = os.write
    events = []
    calls = []
    def hooked_write(fd, data):
        if not calls:
            events.append(raw_append(path, b"V,1.0,2.5,V\r\n"))
        calls.append(True)
        if len(calls) == 1:
            return real_write(fd, bytes(data)[:7])
        raise OSError("disk full")
    with patch("corig.replay.os.write", hooked_write):
        expect_raises(OSError, lambda: History(folder).append("tail.csv", 2.0, {"V": 3.0}), "disk full")
    assert events == [False] and path.read_bytes() == good
    assert values(History(folder).load("tail.csv")) == [("V", 0.0, 1.0, "V")]
    checks.append("r6_tail_recovery_failure")


def r6_new_file_exclusive():
    folder = out / "r6-new"
    history = History(folder)
    path = folder / "new.csv"
    real_write_all = replay_module._write_all
    events = []
    def hooked_write_all(fd, payload):
        events.append(raw_append(path, b"external\r\n"))
        return real_write_all(fd, payload)
    with patch.object(replay_module, "_write_all", hooked_write_all):
        history.append("new.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    assert events == [False]
    assert path.read_bytes() == b"channel,time,value,unit\r\nV,0.0,1.0,V\r\n"
    assert values(History(folder).load("new.csv")) == [("V", 0.0, 1.0, "V")]
    checks.append("r6_new_file_exclusive")


def r6_existing_integrity():
    folder = out / "r6-integrity"
    history = History(folder)
    history.append("mixed.csv", 0.0, {"T": 20.0, "P": 1.0}, units={"T": "°C", "P": "bar"})
    history.append("mixed.csv", 1.0, {"T": None})
    history.append("mixed.csv", 2.0, {"P": 2.5})
    path = folder / "mixed.csv"
    base = path.read_bytes()
    base_rows = [("T", 0.0, 20.0, "°C"), ("P", 0.0, 1.0, "bar"),
                 ("T", 1.0, None, "°C"), ("P", 2.0, 2.5, "bar")]
    assert values(History(folder).load("mixed.csv")) == base_rows
    for call in (
        lambda: history.append("mixed.csv", 1.0, {"T": 21.0}),
        lambda: history.append("mixed.csv", 3.0, {"T": 21.0}, units={"T": "K"}),
        lambda: history.append("mixed.csv", 3.0, {"missing": 1.0}),
        lambda: history.append("mixed.csv", 3.0, {"T": float("nan")}),
    ):
        expect_raises(ValueError, call)
        assert path.read_bytes() == base
    history.append("mixed.csv", 3.0, {"T": 24.0, "P": 3.5})
    appended = path.read_bytes()
    assert appended.startswith(base) and appended != base
    assert values(History(folder).load("mixed.csv")) == base_rows + [("T", 3.0, 24.0, "°C"), ("P", 3.0, 3.5, "bar")]
    restarted = History(folder)
    restarted.append("mixed.csv", 4.0, {"T": 25.0})
    assert values(History(folder).load("mixed.csv")) == base_rows + [
        ("T", 3.0, 24.0, "°C"), ("P", 3.0, 3.5, "bar"), ("T", 4.0, 25.0, "°C")]
    checks.append("r6_existing_integrity")


continuous_and_restart()
protection()
failure_recovery()
replacement_and_export_failure()
capacity_isolation()
recorder_guard()
record_group_guard()
cross_process_append()
r6_before_write_external()
r6_during_write_external()
r6_ftruncate_window()
r6_same_size_replacement()
r6_temp_lock_and_concurrency()
r6_partial_write_external()
r6_fsync_external()
r6_tail_recovery_failure()
r6_new_file_exclusive()
r6_existing_integrity()
(out / "r4history.json").write_text(__import__("json").dumps({"ok": True, "checks": checks}), "utf8")
print("History append, atomic replace, failure recovery and capacity isolation passed.")
