"""Independent F1/F2 negative verification for the Beta 10 final rework candidate."""
from pathlib import Path
import argparse
import copy
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
import types
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_BASE = ROOT / "build/verification/beta10-final-rework/h2"


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kit", nargs="?", default=str(ROOT / "dist/CoRig"),
                   help="Toolkit directory (or corig.exe) to verify")
    p.add_argument("--label", default=time.strftime("run-%Y%m%d-%H%M%S"))
    p.add_argument("--only", default="")
    return p.parse_args()


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class Result:
    def __init__(self, case, rc, data, stdout="", stderr=""):
        self.case = case
        self.rc = rc
        self.data = data
        self.stdout = stdout
        self.stderr = stderr

    def summary(self):
        d = self.data if isinstance(self.data, dict) else {}
        keys = ("ok", "verdict", "failed", "failed_reports", "failed_pages", "failed_stages",
                "errors_count", "issue_count", "issue_types", "affected_pages",
                "affected_controls", "executed", "reused", "reused_reports")
        out = {k: d.get(k) for k in keys if k in d}
        for key in ("unverified", "unverified_reasons", "not_covered", "visited_pages"):
            if key in d:
                out[key] = d.get(key)
        if "failures" in d and isinstance(d["failures"], list):
            out["failures_count"] = len(d["failures"])
        if self.data is None and self.stderr.strip():
            out["stderr"] = self.stderr.strip()[:400]
        return out


class Runner:
    def __init__(self, kit_arg, label):
        self.kit = Path(kit_arg).resolve(strict=True)
        self.exe = self.kit if self.kit.is_file() else self.kit / "corig.exe"
        self.kit_dir = self.kit.parent if self.kit.is_file() else self.kit
        self.web = self.kit_dir / "web"
        if not self.exe.is_file():
            raise SystemExit("Missing corig.exe: " + str(self.exe))
        self.label = label
        self.evidence = EVIDENCE_BASE / label
        if self.evidence.exists():
            raise SystemExit("Evidence directory already exists: " + str(self.evidence))
        self.evidence.mkdir(parents=True)
        (self.evidence / "receipts").mkdir()
        (self.evidence / "outputs").mkdir()
        self.work = ROOT / "build/tmp" / ("h2-finalneg-" + label + "-" + str(os.getpid()))
        if self.work.exists():
            shutil.rmtree(self.work)
        for name in ("projects", "profile", "user", "data"):
            (self.work / name).mkdir(parents=True)
        env = dict(os.environ)
        for key in list(env):
            if key.upper().startswith("CORIG_"):
                env.pop(key, None)
        env.update(LOCALAPPDATA=str(self.work / "profile"), USERPROFILE=str(self.work / "user"),
                   CORIG_DATA=str(self.work / "data"), CORIG_SCOPE="h2fn-" + label,
                   PYTHONDONTWRITEBYTECODE="1")
        self.env = env
        self.log_stream = (self.evidence / "run.log").open("w", encoding="utf8")
        self.cases = {}
        self.section_state = []

    def close(self):
        self.log_stream.close()
        if os.environ.get("H2_KEEP_WORK") != "1":
            shutil.rmtree(self.work, ignore_errors=True)

    def log(self, text):
        print(text, flush=True)
        self.log_stream.write(text + "\n")
        self.log_stream.flush()

    def project(self, name, source, config="", css=None, inject=""):
        folder = self.work / "projects" / name
        folder.mkdir(parents=True)
        (folder / "main.py").write_text(source, "utf8")
        (folder / "corig.toml").write_text(
            '[app]\nname = "' + name + '"\nentry = "main.py"\n' + config, "utf8")
        if css is not None or inject:
            html = (self.web / "controls.html").read_text("utf8")
            if "</html>" not in html:
                raise AssertionError("controls.html lacks closing tag")
            extra = ("<style>" + css + "</style>" if css is not None else "") + inject
            (folder / "controls.html").write_text(
                html.replace("</html>", extra + "</html>"), "utf8")
        return folder

    def proof(self, name):
        path = self.evidence / "outputs" / name
        if path.exists():
            raise AssertionError("Proof path exists: " + str(path))
        return path

    def cli(self, case, *args, timeout=360):
        command = [str(self.exe), *[str(a) for a in args]]
        started = time.monotonic()
        proc = subprocess.run(command, cwd=self.work, env=self.env, capture_output=True, timeout=timeout)
        seconds = round(time.monotonic() - started, 3)
        out = proc.stdout.decode("utf8", "replace")
        err = proc.stderr.decode("utf8", "replace")
        data = None
        try:
            if out.strip():
                data = json.loads(out)
        except ValueError:
            data = None
        receipt = dict(case=case, command=command, cwd=str(self.work), returncode=proc.returncode,
                       seconds=seconds, stdout=out, stderr=err)
        (self.evidence / "receipts" / (case + ".json")).write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2), "utf8")
        res = Result(case, proc.returncode, data, out, err)
        self.cases[case] = dict(returncode=proc.returncode, seconds=seconds, summary=res.summary())
        self.log("[" + case + "] rc=" + str(proc.returncode) + " " +
                 json.dumps(res.summary(), ensure_ascii=False)[:1600])
        if err.strip():
            self.log("[" + case + "] stderr=" + " ".join(err.strip().split())[:600])
        return res

    def write_summary(self, extra=None):
        payload = dict(kit=str(self.kit), exe_sha256=sha256_file(self.exe),
                       version=(self.kit_dir / "VERSION").read_text("utf8").strip()
                       if (self.kit_dir / "VERSION").is_file() else None,
                       script_sha256=sha256_file(Path(__file__)), label=self.label,
                       evidence=str(self.evidence), cases=self.cases,
                       section_state=self.section_state)
        if extra:
            payload.update(extra)
        (self.evidence / "observations.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), "utf8")


def require(res, condition, message):
    if not condition:
        seen = json.dumps(res.summary(), ensure_ascii=False) if isinstance(res, Result) else ""
        raise AssertionError(message + ("; observed=" + seen if seen else ""))


def gallery(proof, index=0):
    return json.loads((Path(proof) / str(index) / "report.json").read_text("utf8"))


def reasons(items):
    return {(x.get("panel"), x.get("reason")) for x in items or [] if isinstance(x, dict)}


def pure_result(case, data):
    return Result(case, 0 if isinstance(data, dict) and data.get("verdict") != "failed" else 1, data)


def check_verdict(res, *, verdict=None, ok=None, failed=None, failed_min=None):
    require(res, isinstance(res.data, dict), "CLI must return JSON object")
    if res.rc not in (0, 1):
        raise AssertionError("unexpected CLI exit " + str(res.rc) + ": " + res.stderr[-500:])
    d = res.data
    for key in ("ok", "verdict", "failed", "failures", "unverified", "unverified_reasons", "not_covered"):
        require(res, key in d, "missing summary key " + key)
    expected_rc = 1 if d.get("verdict") == "failed" else 0
    require(res, res.rc == expected_rc, "exit code must be 1 iff failed, 0 otherwise")
    if verdict is not None:
        require(res, d["verdict"] == verdict, "expected verdict " + verdict)
    if ok is not None:
        require(res, d["ok"] is ok, "expected ok=" + str(ok))
    if failed is not None:
        require(res, d["failed"] == failed, "expected failed=" + str(failed))
    if failed_min is not None:
        require(res, d["failed"] >= failed_min, "expected failed>=" + str(failed_min))
    if d.get("verdict") == "passed":
        require(res, d["failed"] == 0, "passed cannot contain failed units")
    return d


F2_KEYS = ("failed", "failed_reports", "failed_pages", "errors_count", "failed_stages",
           "issue_count", "issue_types", "affected_pages", "affected_controls")


def check_row_f2(row, where):
    for key in ("failed", "failed_pages", "errors_count", "failed_stages", "issue_count",
                "issue_types", "failed_reports"):
        if key not in row:
            raise AssertionError(where + " missing row F2 field " + key)
    for key in ("failed", "failed_pages", "errors_count", "failed_stages", "issue_count",
                "failed_reports"):
        if type(row[key]) is not int or row[key] < 0:
            raise AssertionError(where + " invalid row field " + key + "=" + repr(row[key]))
    if row["failed"] != row["failed_pages"] + row["errors_count"] + row["failed_stages"]:
        raise AssertionError(where + " failed != failed_pages+errors_count+failed_stages: " +
                             json.dumps({k: row.get(k) for k in ("failed", "failed_pages", "errors_count", "failed_stages", "issue_count", "verdict")}))


def check_summary_f2(res):
    d = res.data if isinstance(res.data, dict) else {}
    for key in ("failures", "state_trusted", "execution_ok"):
        require(res, key in d, "summary missing " + key)
    for key in F2_KEYS:
        require(res, key in d, "summary missing F2 field " + key)
    require(res, isinstance(d["failures"], list), "failures must be list")
    require(res, d["failed"] == len(d["failures"]), "failed must equal len(failures)")
    require(res, d["failed"] == d["failed_pages"] + d["errors_count"] + d["failed_stages"],
            "failed must equal failed_pages+errors_count+failed_stages")
    for key in ("failed_reports", "failed_pages", "errors_count", "failed_stages",
                "issue_count", "affected_pages", "affected_controls"):
        require(res, type(d[key]) is int and d[key] >= 0, key + " must be nonnegative int")
    require(res, isinstance(d["issue_types"], dict), "issue_types must be dict")
    for code, count in d["issue_types"].items():
        require(res, isinstance(code, str) and type(count) is int and count >= 0,
                "issue_types must map code to int")
    require(res, sum(d["issue_types"].values()) == d["issue_count"],
            "sum(issue_types) must equal issue_count")


def check_failure_page(res, item, index):
    require(res, isinstance(item, dict), "failure #%d must be dict" % index)
    require(res, item.get("kind") == "page", "failure #%d kind must be page" % index)
    for key in ("scenario", "exercise", "stage", "page", "file", "issue_count",
                "issue_types", "controls", "error", "summary", "evidence"):
        require(res, key in item, "failure page entry missing " + key)
    require(res, type(item["issue_count"]) is int and item["issue_count"] > 0,
            "failure page issue_count must be positive")
    require(res, isinstance(item["issue_types"], dict) and sum(item["issue_types"].values()) == item["issue_count"],
            "failure page issue_types must sum to issue_count")
    require(res, isinstance(item["controls"], list), "failure page controls must be list")
    require(res, isinstance(item["evidence"], dict), "failure page evidence must be dict")
    for key in ("file", "page", "business_path"):
        require(res, key in item["evidence"], "failure page evidence missing " + key)
    require(res, isinstance(item["error"], str) and item["error"].strip(), "failure page error missing")
    require(res, isinstance(item["summary"], str) and item["summary"].strip(), "failure page summary missing")


def check_failure_error(res, item, index):
    require(res, isinstance(item, dict) and item.get("kind") == "error",
            "failure #%d must be structured error entry" % index)
    for key in ("scenario", "exercise", "stage", "page", "id", "phase", "error", "summary", "detail"):
        require(res, key in item, "failure error entry missing " + key)
    require(res, item.get("phase") in ("enter", "exit", "restore", "inspect"), "invalid failure error phase")
    require(res, isinstance(item["error"], str) and item["error"].strip(), "failure error text missing")
    require(res, isinstance(item["summary"], str) and item["summary"].strip(), "failure error summary missing")


def check_failure_stage(res, item, index):
    require(res, isinstance(item, dict) and item.get("kind") == "stage",
            "failure #%d must be stage entry" % index)
    for key in ("scenario", "exercise", "stage", "error", "summary"):
        require(res, key in item, "failure stage entry missing " + key)
    require(res, isinstance(item["error"], str) and item["error"].strip(), "failure stage error missing")


# Fixtures -----------------------------------------------------------------

DECLARED_COVER_SOURCE = """from corig import App, ui
app = App("FinalF1DeclaredCover", theme_switch=False, window=ui.window(width=900, height=620))
state = {"cover": False}
chart = ui.custom(name="chart", height=120, visible=True, html='<button data-corig-id="ok">OK</button>')
cover = ui.box(ui.text_label("Cover"), height=120, background="surface", visible=lambda: state["cover"])
def show_cover(): state["cover"] = True
def hide_cover(): state["cover"] = False
show_button = ui.button("Show cover", name="show_cover"); show_button.on_click(show_cover)
hide_button = ui.button("Hide cover", name="hide_cover"); hide_button.on_click(hide_cover)
app.show(ui.column(ui.stack(chart, cover), show_button, hide_button, gap=8))
app.run()
"""
COVER_AB_CONFIG = """[verification.pages.a]
steps = [["click", "show_cover"]]
[verification.pages.b]
steps = [["click", "hide_cover"]]
"""
COVER_BA_CONFIG = """[verification.pages.b]
steps = [["click", "hide_cover"]]
[verification.pages.a]
steps = [["click", "show_cover"]]
"""

DECLARED_HIDDEN_SOURCE = """from corig import App, ui
app = App("FinalF1DeclaredHidden", theme_switch=False, window=ui.window(width=900, height=620))
state = {"shown": True}
chart = ui.custom(name="chart", height=120, visible=lambda: state["shown"], html='<button data-corig-id="ok">OK</button>')
def hide_chart(): state["shown"] = False
def show_chart(): state["shown"] = True
hide_button = ui.button("Hide chart", name="hide_chart"); hide_button.on_click(hide_chart)
show_button = ui.button("Show chart", name="show_chart"); show_button.on_click(show_chart)
app.show(ui.column(chart, hide_button, show_button, gap=8))
app.run()
"""
HIDDEN_AB_CONFIG = """[verification.pages.a]
steps = [["click", "hide_chart"]]
[verification.pages.b]
steps = [["click", "show_chart"]]
"""
HIDDEN_BA_CONFIG = """[verification.pages.b]
steps = [["click", "show_chart"]]
[verification.pages.a]
steps = [["click", "hide_chart"]]
"""

DRAWER_SOURCE = """from corig import App, ui
app = App("FinalF1Drawer", theme_switch=False, window=ui.window(width=900, height=620))
chart = ui.custom(name="chart", height=120, visible=True, html='<button data-corig-id="ok">OK</button>')
normal = ui.custom(name="normal_panel", height=100, visible=True, html='<button data-corig-id="norm">N</button>')
notes = ui.drawer("Notes", chart, navigation="notes")
app.show(ui.column(normal, notes, gap=8))
app.run()
"""

TABS_NORMAL_SOURCE = """from corig import App, ui
app = App("FinalF1TabsNormal", theme_switch=False, window=ui.window(width=900, height=620))
a = ui.custom(name="a_panel", height=120, visible=True, html='<button data-corig-id="a">A</button>')
b = ui.custom(name="b_panel", height=120, visible=True, html='<button data-corig-id="b">B</button>')
app.show(ui.column(ui.tabs({"A": a, "B": b}, navigation="tabs"), gap=8))
app.run()
"""

TABS_GAP_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("FinalF1TabsGap", theme_switch=False, window=ui.window(width=900, height=620))
a = ui.custom(name="a_panel", height=60, visible=True, html='<button data-corig-id="a">A</button>')
b = ui.custom(name="b_panel", height=60, visible=True, html='<button data-corig-id="b">B</button>')
chart = ui.custom(name="chart", height=120, visible=True, html='<button data-corig-id="ok">OK</button>')
cover = ui.box(ui.text_label("Tab cover"), height=120, background="surface")
app.show(ui.column(ui.stack(chart, cover), ui.tabs({"A": a, "B": b}, navigation="tabs"), gap=8))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
TABS_GAP_CSS = ('body:has(.layout.tabs .tabbar > button:nth-child(2)[aria-selected="true"]) '
                'main .layout.column > .layout.stack > .layout.box{display:none !important;}')

MODE_SOURCE = """from corig import App, ui
app = App("FinalF1Mode", theme_switch=False, window=ui.window(width=900, height=620))
driver = ui.segmented("Mode", {"blocked": "Blocked", "plain": "Plain"}, name="mode", value="plain")
chart = ui.custom(name="chart", height=120, visible=True, html='<button data-corig-id="ok">OK</button>')
cover = ui.box(ui.text_label("Mode cover"), height=120, background="surface", visible=lambda: driver.value == "blocked")
mode_pages = {"blocked": ui.text_label("Blocked mode view"), "plain": ui.text_label("Plain mode view")}
modes = ui.modes(mode_pages, current=lambda: driver.value)
app.show(ui.column(driver, ui.stack(chart, cover), modes, gap=8))
app.run()
"""

MODE_HIDDEN_SOURCE = """from corig import App, ui
app = App("FinalF1ModeHidden", theme_switch=False, window=ui.window(width=900, height=620))
driver = ui.segmented("Mode", {"blocked": "Blocked", "plain": "Plain"}, name="mode", value="plain")
chart = ui.custom(name="chart", height=120, visible=lambda: driver.value == "plain", html='<button data-corig-id="ok">OK</button>')
mode_pages = {"blocked": ui.text_label("Blocked mode view"), "plain": ui.text_label("Plain mode view")}
modes = ui.modes(mode_pages, current=lambda: driver.value)
app.show(ui.column(driver, chart, modes, gap=8))
app.run()
"""

SIZE_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("FinalF1Size", theme_switch=False, window=ui.window(width=1280, height=720))
chart = ui.custom(name="chart", height=180, visible=True, html='<button data-corig-id="ok">OK</button>')
cover = ui.box(ui.text_label("Size cover"), height=180, background="surface")
app.show(ui.column(ui.stack(chart, cover), gap=8))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
SIZE_CSS = "@media (min-width:1100px){ main .layout.stack > .layout.box{display:none !important;} }"

APPEARANCE_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("FinalF1Appearance", theme_switch=False, window=ui.window(width=1200, height=720))
chart = ui.custom(name="chart", height=180, visible=True, html='<button data-corig-id="ok">OK</button>')
cover = ui.box(ui.text_label("Appearance cover"), height=180, background="surface")
app.show(ui.column(ui.stack(chart, cover), gap=8))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
APPEARANCE_CSS = ("main .layout.stack > .layout.box{display:none;}"
                  "html[data-theme=light] main .layout.stack > .layout.box,"
                  "html[lang=en-US] main .layout.stack > .layout.box{display:flex;}")

SCENARIO_SOURCE = """from corig import App, ui
app = App("FinalF1Scenario", theme_switch=False, window=ui.window(width=900, height=620))
state = {"cover": False}
@app.scenario("blocked")
def blocked(): state["cover"] = True
@app.scenario("clear")
def clear(): state["cover"] = False
@app.scenario("unrelated")
def unrelated(): state["cover"] = False
chart = ui.custom(name="chart", height=120, visible=True, html='<button data-corig-id="ok">OK</button>')
cover = ui.box(ui.text_label("Scenario cover"), height=120, background="surface", visible=lambda: state["cover"])
app.show(ui.column(ui.stack(chart, cover), gap=8))
app.run()
"""

INSTANCE_COVER_SOURCE = """from corig import App, ui
app = App("FinalF1InstanceCover", theme_switch=False, window=ui.window(width=900, height=620))
chart = ui.custom(name="chart", height=120, visible=True, html='<button data-corig-id="ok">OK</button>')
cover = ui.box(ui.text_label("Static cover"), height=120, background="surface")
app.show(ui.column(ui.stack(chart, cover), gap=8))
app.run()
"""
INSTANCE_CLEAR_SOURCE = """from corig import App, ui
app = App("FinalF1InstanceClear", theme_switch=False, window=ui.window(width=900, height=620))
chart = ui.custom(name="chart", height=120, visible=True, html='<button data-corig-id="ok">OK</button>')
app.show(ui.column(chart, gap=8))
app.run()
"""

BOOT_FAIL_SOURCE = """raise RuntimeError("startup boom")
"""

FOUR_TABS_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("FinalF2FourTabs", theme_switch=False, window=ui.window(width=900, height=620))
def panel(name, label):
    return ui.custom(name=name, height=100, visible=True, html='<button data-corig-id="' + label + '">' + label + '</button>')
pages = {
    "A": panel("broken_a", "A"),
    "B": panel("broken_b", "B"),
    "C": panel("broken_c", "C"),
    "D": panel("broken_d", "D"),
}
app.show(ui.column(ui.tabs(pages, navigation="tabs"), gap=8))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
FOUR_TABS_CSS = '[data-name^="broken_"]{display:none !important;}'

MIXED_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("FinalF2Mixed", theme_switch=False, window=ui.window(width=900, height=620))
opened = {"value": False}
def open_report(): opened["value"] = True
def fail_close():
    with Path(__file__).with_name("restore-calls.txt").open("a", encoding="utf8") as stream:
        stream.write("call\\n")
    raise RuntimeError("mixed restore boom")
open_button = ui.button("Open report", name="open_report"); open_button.on_click(open_report)
close_button = ui.button("Close report", name="close_report"); close_button.on_click(fail_close)
broken = ui.custom(name="broken_panel", height=80, visible=True, html='<button data-corig-id="b">B</button>')
report = ui.custom(name="report_panel", height=100, visible=lambda: opened["value"], html='<button data-corig-id="r">R</button>')
other = ui.custom(name="other_panel", height=90, visible=True, html='<button data-corig-id="o">O</button>')
app.show(ui.column(open_button, close_button, broken, report, other, gap=6))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
MIXED_CSS = '[data-name="broken_panel"]{display:none !important;}'
MIXED_CONFIG = """[verification.pages.report]
steps = [["click", "open_report"]]
restore = [["click", "close_report"]]
"""


# Sections -----------------------------------------------------------------

SECTIONS = []


def section(name):
    def wrap(fn):
        SECTIONS.append((name, fn))
        return fn
    return wrap


def run_declared_cover(r, label, config):
    folder = r.project("declared-cover-" + label, DECLARED_COVER_SOURCE, config=config)
    proof = r.proof("declared-cover-" + label)
    res = r.cli("declared_cover_" + label, "verify", folder / "main.py", "--pages", "all",
                "--size", "900x620", "--fresh", "--output", proof)
    d = check_verdict(res, verdict="partial", ok=True, failed=0)
    require(res, ("chart", "obscured") in reasons(d.get("unverified_reasons")),
            "view:a obscured chart must survive summary in order " + label)
    require(res, "chart" in (d.get("unverified") or []), "chart must remain unverified")
    rows = gallery(proof)
    by_id = {row["page"]["id"]: row for row in rows}
    expected_order = ["main", "view:a", "view:b"] if label == "ab" else ["main", "view:b", "view:a"]
    require(res, list(by_id) == expected_order, "raw gallery page order must follow declared config " + label)
    require(res, by_id["main"]["panel_states"]["chart"]["coverage"] == "probed", "main chart must be probed")
    require(res, by_id["view:a"]["panel_states"]["chart"]["coverage"] == "unverified"
            and ("chart", "obscured") in reasons(by_id["view:a"].get("unverified_reasons")),
            "view:a raw row must be chart obscured")
    require(res, by_id["view:b"]["panel_states"]["chart"]["coverage"] == "probed",
            "view:b chart must be probed")
    return res


@section("f1_declared_obscured_order")
def f1_declared_obscured_order(r):
    ab = run_declared_cover(r, "ab", COVER_AB_CONFIG)
    ba = run_declared_cover(r, "ba", COVER_BA_CONFIG)
    require(ab, len(ab.data.get("failures") or []) == 0, "obscured unverified must not be a layout failure")
    require(ba, len(ba.data.get("failures") or []) == 0, "obscured unverified must not be a layout failure")


@section("f1_declared_structural_hidden_order")
def f1_declared_structural_hidden_order(r):
    for label, config in (("ab", HIDDEN_AB_CONFIG), ("ba", HIDDEN_BA_CONFIG)):
        folder = r.project("declared-hidden-" + label, DECLARED_HIDDEN_SOURCE, config=config)
        proof = r.proof("declared-hidden-" + label)
        res = r.cli("declared_hidden_" + label, "verify", folder / "main.py", "--pages", "all",
                    "--size", "900x620", "--fresh", "--output", proof)
        d = check_verdict(res, verdict="partial", ok=True, failed=0)
        require(res, ("chart", "hidden") in reasons(d.get("unverified_reasons")),
                "structural hidden chart on view:a must not be filled by view:b")
        rows = gallery(proof)
        by_id = {row["page"]["id"]: row for row in rows}
        require(res, by_id["main"]["panel_states"]["chart"]["coverage"] == "probed",
                "main chart must be probed")
        require(res, by_id["view:a"]["panel_states"]["chart"]["coverage"] != "probed"
                and ("chart", "hidden") in reasons(by_id["view:a"].get("unverified_reasons")),
                "view:a chart must stay unverified/not_covered with hidden reason")
        require(res, by_id["view:b"]["panel_states"]["chart"]["coverage"] == "probed",
                "view:b chart must be probed")


@section("f1_same_page_drawer_reveal")
def f1_same_page_drawer_reveal(r):
    folder = r.project("drawer", DRAWER_SOURCE)
    proof = r.proof("drawer")
    res = r.cli("same_page_drawer", "verify", folder / "main.py", "--pages", "all",
                "--size", "900x620", "--fresh", "--output", proof)
    d = check_verdict(res, verdict="passed", ok=True, failed=0)
    require(res, d.get("unverified") == [] and d.get("unverified_reasons") == [],
            "same-page drawer reveal must fill chart hidden on main row")
    rows = gallery(proof)
    by_id = {row["page"]["id"]: row for row in rows}
    require(res, set(by_id) == {"main", "drawer:notes"}, "drawer traversal pages mismatch")
    require(res, ("chart", "hidden") in reasons(by_id["main"].get("unverified_reasons")),
            "raw main observation must retain hidden chart before fill")
    require(res, by_id["drawer:notes"]["panel_states"]["chart"]["coverage"] == "probed",
            "drawer reveal must probe chart")
    require(res, all(not row.get("issues") for row in rows), "drawer fixture must not have layout issues")


@section("f1_tabs_boundary")
def f1_tabs_boundary(r):
    folder = r.project("tabs-normal", TABS_NORMAL_SOURCE)
    proof = r.proof("tabs-all")
    res = r.cli("tabs_all", "verify", folder / "main.py", "--pages", "all",
                "--size", "900x620", "--fresh", "--output", proof)
    d = check_verdict(res, verdict="passed", ok=True, failed=0)
    require(res, d.get("unverified") == [] and d.get("not_covered") == [],
            "normal tabs all-pages must clear visited inactive tab coverage")
    rows = gallery(proof)
    require(res, len(rows) == 2, "tabs all-pages must capture main and tab B")
    main = next(row for row in rows if row["page"]["id"] == "main")
    tab = next(row for row in rows if row["page"]["id"].startswith("tab:"))
    require(res, "b_panel" not in (main.get("unverified") or []),
            "inactive tab panel must be not_active/inactive_tab on raw main row")
    require(res, any(item.get("panel") == "b_panel" and item.get("tab") for item in main.get("not_active") or []),
            "raw main row must list b_panel in not_active")
    require(res, tab["panel_states"]["b_panel"]["coverage"] == "probed", "tab B panel must be probed")

    partial_proof = r.proof("tabs-main-only")
    partial = r.cli("tabs_main_only", "verify", folder / "main.py", "--pages", "main",
                   "--size", "900x620", "--fresh", "--output", partial_proof)
    pd = check_verdict(partial, verdict="partial", ok=True, failed=0)
    require(partial, any(item.get("reason") == "inactive_tab" for item in pd.get("not_covered") or []),
            "unvisited inactive tab must remain not_covered/inactive_tab")

    gap_folder = r.project("tabs-gap", TABS_GAP_SOURCE, css=TABS_GAP_CSS)
    gap_proof = r.proof("tabs-gap")
    gap = r.cli("tabs_real_gap", "verify", gap_folder / "main.py", "--pages", "all",
                "--size", "900x620", "--fresh", "--output", gap_proof)
    gd = check_verdict(gap, verdict="partial", ok=True, failed=0)
    require(gap, ("chart", "obscured") in reasons(gd.get("unverified_reasons")),
            "real obscured chart must survive tab B probe")
    grow = gallery(gap_proof)
    by_id = {row["page"]["id"]: row for row in grow}
    require(gap, by_id["main"]["panel_states"]["chart"]["coverage"] == "unverified",
            "tab A/main chart must stay obscured")
    require(gap, any(row["page"]["id"].startswith("tab:") and
                     row["panel_states"]["chart"]["coverage"] == "probed" for row in grow),
            "tab B chart must be probed")


@section("f1_mode_boundary")
def f1_mode_boundary(r):
    folder = r.project("mode", MODE_SOURCE)
    proof = r.proof("mode")
    res = r.cli("mode_real_gap", "verify", folder / "main.py", "--pages", "all",
                "--size", "900x620", "--fresh", "--output", proof)
    d = check_verdict(res, verdict="partial", ok=True, failed=0)
    require(res, ("chart", "obscured") in reasons(d.get("unverified_reasons")),
            "blocked mode chart obscured must not be filled by later plain mode probe")
    rows = gallery(proof)
    blocked = [row for row in rows if row["page"]["id"].endswith("/blocked")]
    plain = [row for row in rows if row["page"]["id"].endswith("/plain")]
    require(res, len(blocked) == 1 and blocked[0]["panel_states"]["chart"]["coverage"] == "unverified",
            "blocked mode page must retain unverified chart")
    require(res, len(plain) == 1 and plain[0]["panel_states"]["chart"]["coverage"] == "probed",
            "plain mode page must probe chart")
    require(res, any(("chart", "obscured") in reasons(row.get("unverified_reasons")) for row in blocked),
            "raw blocked mode row must retain obscured reason")

    hidden_folder = r.project("mode-hidden", MODE_HIDDEN_SOURCE)
    hidden_proof = r.proof("mode-hidden")
    hidden = r.cli("mode_structural_hidden", "verify", hidden_folder / "main.py", "--pages", "all",
                   "--size", "900x620", "--fresh", "--output", hidden_proof)
    hd = check_verdict(hidden, verdict="partial", ok=True, failed=0)
    require(hidden, ("chart", "hidden") in reasons(hd.get("unverified_reasons")),
            "structurally hidden chart on blocked mode must not be filled by later plain mode probe")
    hrows = gallery(hidden_proof)
    blocked_rows = [row for row in hrows if row["page"]["id"].endswith("/blocked")]
    plain_rows = [row for row in hrows if row["page"]["id"].endswith("/plain")]
    require(hidden, len(blocked_rows) == 1
            and blocked_rows[0]["panel_states"]["chart"]["coverage"] != "probed"
            and ("chart", "hidden") in reasons(blocked_rows[0].get("unverified_reasons")),
            "blocked mode structural hidden row must stay unverified/not_covered")
    require(hidden, len(plain_rows) == 1
            and plain_rows[0]["panel_states"]["chart"]["coverage"] == "probed",
            "plain mode chart must stay probed")


@section("f1_appearance_size")
def f1_appearance_size(r):
    folder = r.project("size", SIZE_SOURCE, css=SIZE_CSS)
    proof = r.proof("size")
    res = r.cli("size_scope", "verify", folder / "main.py", "--pages", "all",
                "--sizes", "900x620,1280x720", "--fresh", "--output", proof)
    d = check_verdict(res, verdict="partial", ok=True, failed=0)
    require(res, ("chart", "obscured") in reasons(d.get("unverified_reasons")),
            "narrow obscured chart must not be filled by wide probed chart")
    rows = gallery(proof)
    narrow = next(row for row in rows if row["size"] == [900, 620])
    wide = next(row for row in rows if row["size"] == [1280, 720])
    require(res, narrow["panel_states"]["chart"]["coverage"] == "unverified"
            and ("chart", "obscured") in reasons(narrow.get("unverified_reasons")),
            "narrow raw row must be unverified obscured")
    require(res, wide["panel_states"]["chart"]["coverage"] == "probed",
            "wide raw row must be probed")


@section("f1_appearance_theme_language")
def f1_appearance_theme_language(r):
    folder = r.project("appearance", APPEARANCE_SOURCE, css=APPEARANCE_CSS)
    proof = r.proof("appearance")
    res = r.cli("appearance_scope", "verify", folder / "main.py", "--pages", "all",
                "--full", "--fresh", "--output", proof, timeout=420)
    d = check_verdict(res, verdict="partial", ok=True, failed=0)
    require(res, ("chart", "obscured") in reasons(d.get("unverified_reasons")),
            "light/en-US obscured chart must not be filled by dark zh-CN probe")
    rows = gallery(proof)
    require(res, len(rows) == 20, "full appearance matrix must capture 20 rows")
    probed = [row for row in rows if row["panel_states"]["chart"]["coverage"] == "probed"]
    obscured = [row for row in rows if ("chart", "obscured") in reasons(row.get("unverified_reasons"))]
    require(res, probed and obscured, "appearance matrix must contain both probed and obscured rows")
    require(res, any(row.get("theme") == "dark" and row.get("language") == "zh-CN" for row in probed),
            "dark zh-CN row must be probed")
    require(res, any(row.get("theme") == "light" or row.get("language") == "en-US" for row in obscured),
            "light/en-US row must be obscured")


@section("f1_scenarios")
def f1_scenarios(r):
    folder = r.project("scenario", SCENARIO_SOURCE)
    proof = r.proof("scenario")
    res = r.cli("scenario_scope", "verify", folder / "main.py", "--pages", "all",
                "--scenario", "blocked", "--scenario", "clear", "--scenario", "unrelated",
                "--size", "900x620", "--fresh", "--output", proof)
    d = check_verdict(res, verdict="partial", ok=True, failed=0)
    require(res, ("chart", "obscured") in reasons(d.get("unverified_reasons")),
            "blocked scenario obscured must not be filled by later clear/unrelated scenario")
    reports = d.get("reports") or []
    require(res, len(reports) == 3, "three scenario reports expected")
    require(res, [row.get("scenario") for row in reports] == ["blocked", "clear", "unrelated"],
            "scenario order/names mismatch")
    require(res, reports[0]["verdict"] == "partial" and reports[1]["verdict"] == "passed"
            and reports[2]["verdict"] == "passed", "scenario verdicts must remain distinct")
    blocked_rows = gallery(proof, 0)
    clear_rows = gallery(proof, 1)
    unrelated_rows = gallery(proof, 2)
    require(res, ("chart", "obscured") in reasons(blocked_rows[0].get("unverified_reasons")),
            "blocked scenario raw row must be obscured")
    require(res, clear_rows[0]["panel_states"]["chart"]["coverage"] == "probed",
            "clear scenario raw row must be probed")
    require(res, unrelated_rows[0]["panel_states"]["chart"]["coverage"] == "probed",
            "unrelated scenario raw row must be probed")


@section("f1_instances_same_name")
def f1_instances_same_name(r):
    cover_folder = r.project("instance-cover", INSTANCE_COVER_SOURCE)
    clear_folder = r.project("instance-clear", INSTANCE_CLEAR_SOURCE)
    cover_proof = r.proof("instance-cover")
    clear_proof = r.proof("instance-clear")
    covered = r.cli("instance_cover", "verify", cover_folder / "main.py", "--pages", "all",
                    "--size", "900x620", "--fresh", "--output", cover_proof)
    clear = r.cli("instance_clear", "verify", clear_folder / "main.py", "--pages", "all",
                  "--size", "900x620", "--fresh", "--output", clear_proof)
    cd = check_verdict(covered, verdict="partial", ok=True, failed=0)
    ld = check_verdict(clear, verdict="passed", ok=True, failed=0)
    require(covered, ("chart", "obscured") in reasons(cd.get("unverified_reasons")),
            "covered instance must keep chart obscured")
    require(clear, ld.get("unverified") == [], "clear instance must not inherit covered instance gap")
    require(covered, gallery(cover_proof)[0]["panel_states"]["chart"]["coverage"] == "unverified",
            "covered instance raw chart state changed")
    require(clear, gallery(clear_proof)[0]["panel_states"]["chart"]["coverage"] == "probed",
            "clear instance raw chart state changed")


def load_result_module(r):
    # Import through the real verification package so result.py uses its
    # normal package-relative sibling import. Putting kit/sdk first also
    # keeps this checkout's own tests/evidence.py from shadowing anything.
    sdk = r.kit_dir / "sdk"
    if not (sdk / "verification" / "result.py").is_file():
        raise AssertionError("Missing result.py in kit: " + str(sdk / "verification" / "result.py"))
    sys.path.insert(0, str(sdk))
    return importlib.import_module("verification.result")


def issue(code, control):
    return dict(code=code, id=control, at=[0, 0, 0, 0])


def page_row(index, issues, *, page_id=None, file_name=None, scenario=None, business_path=None):
    pid = page_id or ("page_" + str(index))
    row = dict(requested_size="900x620", revision=1, size=[900, 620], theme="dark",
               language="zh-CN", locale="zh-CN", resolved_theme=None, resolved_language=None,
               pixel_ratio=1.0, tabs=[], tab_labels=[], layout_version=1,
               issues=issues, measurements={"version": 1, "items": []}, warnings=[], unverified=[], unverified_reasons=[],
               not_active=[], inactive_tabs=[], active_tabs=[], panel_states={}, capture=None,
               page=dict(id=pid, kind="tab", label=pid, via="builtin", parent="main"),
               file=file_name or ("%03d.png" % index))
    if scenario is not None:
        row["scenario"] = scenario
    if business_path is not None:
        row["business_path"] = business_path
    return row


def pure_summary(rt, row):
    return rt.summarize([row], "digest", types.SimpleNamespace(evidence=None, issues=False))


def log_pure(r, label, row, summary):
    r.log("[" + label + "] row=" + json.dumps({k: row.get(k) for k in ("verdict", "failed", "failed_pages", "errors_count", "failed_stages", "issue_count", "issue_types", "failed_reports", "examples")}, ensure_ascii=False, default=str)[:2000])
    r.log("[" + label + "] summary=" + json.dumps({k: summary.get(k) for k in ("verdict", "failed", "failed_reports", "failed_pages", "errors_count", "failed_stages", "issue_count", "issue_types", "affected_pages", "affected_controls")}, ensure_ascii=False, default=str)[:2000])


@section("f2_pure_four_pages_examples")
def f2_pure_four_pages_examples(r):
    rt = load_result_module(r)
    rows = [page_row(i, [issue("action_offscreen", "ctrl_" + str(i))],
                     page_id="tab:" + str(i), business_path="main/tab:" + str(i)) for i in range(4)]
    rendered = rt.render_result(rows, list(rows), None)
    summary = pure_summary(rt, rendered)
    log_pure(r, "pure_four_pages", rendered, summary)
    res_row = pure_result("pure_four_pages_row", rendered)
    check_row_f2(row=rendered, where="4-page rendered")
    require(res_row, rendered.get("verdict") == "failed" and rendered.get("ok") is False,
            "4-page report must be failed")
    require(res_row, rendered.get("failed") == 4 and rendered.get("failed_pages") == 4
            and rendered.get("errors_count") == 0 and rendered.get("failed_stages") == 0,
            "4-page row failed/failed_pages/errors/stages mismatch")
    require(res_row, rendered.get("issue_count") == 4
            and rendered.get("issue_types") == {"action_offscreen": 4},
            "4-page row issue_count/types mismatch")
    require(res_row, rendered.get("failed_reports") == 1, "4-page row failed_reports must be 1")
    require(res_row, isinstance(rendered.get("examples"), list) and len(rendered["examples"]) == 3,
            "examples must remain capped at 3 preview rows")
    res = pure_result("pure_four_pages_summary", summary)
    check_summary_f2(res)
    require(res, summary.get("failed") == 4 and len(summary.get("failures") or []) == 4,
            "4 failed pages must summarize failed=4 and four failures (not first example only)")
    require(res, summary.get("failed_pages") == 4 and summary.get("errors_count") == 0
            and summary.get("failed_stages") == 0, "4-page summary failed parts mismatch")
    require(res, summary.get("failed_reports") == 1, "4-page summary failed_reports must be 1")
    require(res, summary.get("issue_count") == 4
            and summary.get("issue_types") == {"action_offscreen": 4},
            "4-page summary issue_count/types mismatch")
    require(res, summary.get("affected_pages") == 4 and summary.get("affected_controls") == 4,
            "4-page summary affected_pages/controls mismatch")
    failures = summary.get("failures") or []
    for i, item in enumerate(failures):
        check_failure_page(res, item, i)
        require(res, item.get("issue_count") == 1
                and item.get("issue_types") == {"action_offscreen": 1},
                "4-page failure entry issue counts mismatch")
        require(res, set(item.get("controls") or []) == {"ctrl_" + str(i)},
                "4-page failure entry controls mismatch")
    require(res, sorted(str(item.get("file")) for item in failures) ==
            ["000.png", "001.png", "002.png", "003.png"],
            "failures must include all four pages including beyond examples preview")


@section("f2_pure_five_pages_cap")
def f2_pure_five_pages_cap(r):
    rt = load_result_module(r)
    rows = [page_row(i, [issue("action_offscreen", "ctrl_" + str(i))],
                     page_id="tab:" + str(i), business_path="main/tab:" + str(i)) for i in range(5)]
    rendered = rt.render_result(rows, list(rows), None)
    summary = pure_summary(rt, rendered)
    log_pure(r, "pure_five_pages", rendered, summary)
    res_row = pure_result("pure_five_pages_row", rendered)
    check_row_f2(row=rendered, where="5-page rendered")
    require(res_row, rendered.get("failed") == 5 and rendered.get("failed_pages") == 5
            and rendered.get("issue_count") == 5 and rendered.get("failed_reports") == 1,
            "5-page report counts mismatch")
    require(res_row, len(rendered.get("examples") or []) == 3,
            "examples preview must stay capped at 3 for 5 pages")
    res = pure_result("pure_five_pages_summary", summary)
    check_summary_f2(res)
    require(res, summary.get("failed") == 5 and len(summary.get("failures") or []) == 5,
            "examples cap must not truncate top-level failed/failures; expected 5")
    require(res, summary.get("failed_pages") == 5 and summary.get("issue_count") == 5
            and summary.get("affected_pages") == 5 and summary.get("affected_controls") == 5,
            "5-page summary totals mismatch")
    files = {str(item.get("file")) for item in summary.get("failures") or []}
    require(res, files == {"000.png", "001.png", "002.png", "003.png", "004.png"},
            "all five failed pages must appear in failures")


@section("f2_pure_dedup_affected")
def f2_pure_dedup_affected(r):
    rt = load_result_module(r)
    row_a = page_row(0, [issue("action_offscreen", "ctrl_x"), issue("action_offscreen", "ctrl_x"),
                         issue("action_offscreen", "ctrl_y")], page_id="tab:A", file_name="010.png",
                     business_path="main/tab:A")
    row_b = page_row(1, [issue("not_operable", "ctrl_x")], page_id="tab:B", file_name="011.png",
                     business_path="main/tab:B")
    rendered = rt.render_result([row_a, row_b], [row_a, row_b], None)
    summary = pure_summary(rt, rendered)
    log_pure(r, "pure_dedup", rendered, summary)
    res_row = pure_result("pure_dedup_row", rendered)
    check_row_f2(row=rendered, where="dedup rendered")
    require(res_row, rendered.get("failed") == 2 and rendered.get("failed_pages") == 2
            and rendered.get("issue_count") == 4 and rendered.get("issue_types") ==
            {"action_offscreen": 3, "not_operable": 1}, "dedup row issue counts mismatch")
    res = pure_result("pure_dedup_summary", summary)
    check_summary_f2(res)
    require(res, summary.get("failed") == 2 and len(summary.get("failures") or []) == 2,
            "two failed pages must produce two failure entries")
    require(res, summary.get("issue_count") == 4 and summary.get("issue_types") ==
            {"action_offscreen": 3, "not_operable": 1}, "dedup summary issue counts mismatch")
    require(res, summary.get("affected_pages") == 2 and summary.get("affected_controls") == 3,
            "affected_controls must dedup duplicate same-page/same-control while splitting cross-page same-name controls")
    failures = summary.get("failures") or []
    by_file = {str(item.get("file")): item for item in failures}
    require(res, set(by_file) == {"010.png", "011.png"}, "dedup failure files mismatch")
    a = by_file["010.png"]; b = by_file["011.png"]
    require(res, a.get("issue_count") == 3 and a.get("issue_types") == {"action_offscreen": 3}
            and set(a.get("controls") or []) == {"ctrl_x", "ctrl_y"}, "page A failure detail mismatch")
    require(res, b.get("issue_count") == 1 and b.get("issue_types") == {"not_operable": 1}
            and set(b.get("controls") or []) == {"ctrl_x"}, "page B failure detail mismatch")


@section("f2_pure_stage_failure")
def f2_pure_stage_failure(r):
    rt = load_result_module(r)
    row = rt.failed_report("startup", "stage boom", [])
    summary = pure_summary(rt, row)
    log_pure(r, "pure_stage", row, summary)
    res_row = pure_result("pure_stage_row", row)
    check_row_f2(row=row, where="stage rendered")
    require(res_row, row.get("failed") == 1 and row.get("failed_pages") == 0
            and row.get("errors_count") == 0 and row.get("failed_stages") == 1
            and row.get("failed_reports") == 1 and row.get("issue_count") == 0,
            "stage failure row must keep failed=1/failed_pages=0/failed_stages=1")
    res = pure_result("pure_stage_summary", summary)
    check_summary_f2(res)
    require(res, summary.get("failed") == 1 and len(summary.get("failures") or []) == 1
            and summary.get("failed_pages") == 0 and summary.get("errors_count") == 0
            and summary.get("failed_stages") == 1 and summary.get("failed_reports") == 1,
            "stage failure summary identity mismatch")
    require(res, summary.get("issue_count") == 0 and summary.get("issue_types") == {}
            and summary.get("affected_pages") == 0 and summary.get("affected_controls") == 0,
            "stage failure summary issue/affected counts must be zero")
    check_failure_stage(res, (summary.get("failures") or [])[0], 0)


@section("f2_pure_mixed_errors")
def f2_pure_mixed_errors(r):
    rt = load_result_module(r)
    pids = ["main", "view:a", "view:b", "view:report"]
    rows = [page_row(i, [issue("visibility_mismatch", "ctrl_" + str(i))],
                     page_id=pids[i], business_path="main/" + pids[i]) for i in range(4)]
    base = rt.render_result(rows, list(rows), None)
    mixed = copy.deepcopy(base)
    error = dict(id="view:report", page="view:report", phase="restore",
                 detail="mixed restore boom",
                 scope=dict(size="900x620", theme=None, language=None, page="view:report"),
                 untrusted=True)
    mixed.update(verdict="failed", ok=False, errors=[error], errors_count=1,
                 failed_pages=base.get("failed_pages", 4), failed_stages=0,
                 issue_count=base.get("issue_count", 4),
                 failed=(base.get("failed_pages", 4) + 1), failed_reports=1)
    summary = pure_summary(rt, mixed)
    log_pure(r, "pure_mixed", mixed, summary)
    res_row = pure_result("pure_mixed_row", mixed)
    check_row_f2(row=mixed, where="mixed rendered")
    require(res_row, mixed.get("failed") == 5 and mixed.get("failed_pages") == 4
            and mixed.get("errors_count") == 1 and mixed.get("failed_stages") == 0,
            "mixed row failed must combine four layout pages and one restore error")
    res = pure_result("pure_mixed_summary", summary)
    check_summary_f2(res)
    require(res, summary.get("failed") == 5 and len(summary.get("failures") or []) == 5
            and summary.get("failed_pages") == 4 and summary.get("errors_count") == 1
            and summary.get("failed_stages") == 0 and summary.get("failed_reports") == 1,
            "mixed summary must count layout and structured error together")
    require(res, summary.get("issue_count") == 4
            and summary.get("issue_types") == {"visibility_mismatch": 4},
            "mixed summary issue totals mismatch")
    require(res, summary.get("affected_pages") == 4 and summary.get("affected_controls") == 4,
            "mixed summary affected counts mismatch")
    failures = summary.get("failures") or []
    kinds = Counter(item.get("kind") for item in failures if isinstance(item, dict))
    require(res, kinds == {"page": 4, "error": 1}, "mixed failures must have 4 page + 1 error entries")
    page_items = [item for item in failures if item.get("kind") == "page"]
    error_items = [item for item in failures if item.get("kind") == "error"]
    for i, item in enumerate(page_items):
        check_failure_page(res, item, i)
        require(res, item.get("issue_count") == 1, "mixed page failure issue_count must be 1")
    require(res, error_items and error_items[0].get("phase") == "restore"
            and str(error_items[0].get("page") or error_items[0].get("id")) == "view:report"
            and "restore" in str(error_items[0].get("error", "")) + " " + str(error_items[0].get("summary", ""))
            or "mixed restore boom" in json.dumps(error_items[0] if error_items else {}, ensure_ascii=False),
            "mixed structured restore error entry missing")
    check_failure_error(res, error_items[0], 4)


@section("f2_pure_reports_determinism")
def f2_pure_reports_determinism(r):
    rt = load_result_module(r)
    rows1 = [page_row(i, [issue("action_offscreen", "ctrl_" + str(i))],
                      page_id="tab:" + str(i), file_name="%03d.png" % i,
                      business_path="main/tab:" + str(i)) for i in range(4)]
    report1 = rt.render_result(rows1, list(rows1), None)
    report1["scenario"] = "blocked"
    rows2 = [page_row(0, [issue("action_offscreen", "ctrl_z")], page_id="tab:Z",
                      file_name="100.png", business_path="main/tab:Z")]
    report2 = rt.render_result(rows2, list(rows2), None)
    report2["scenario"] = "other"
    first = rt.summarize(copy.deepcopy([report1, report2]), "digest", types.SimpleNamespace(evidence=None, issues=False))
    second = rt.summarize(copy.deepcopy([report1, report2]), "digest", types.SimpleNamespace(evidence=None, issues=False))
    r.log("[pure_reports] first=" + json.dumps({k: first.get(k) for k in F2_KEYS + ("verdict",)}, ensure_ascii=False)[:2000])
    res = pure_result("pure_reports_summary", first)
    check_summary_f2(res)
    require(res, first.get("failed") == 5 and len(first.get("failures") or []) == 5
            and first.get("failed_reports") == 2 and first.get("failed_pages") == 5
            and first.get("issue_count") == 5 and first.get("affected_pages") == 5
            and first.get("affected_controls") == 5, "two failed reports aggregation mismatch")
    require(res, [item.get("scenario") for item in (first.get("failures") or [])[:4]] == ["blocked"] * 4
            and (first.get("failures") or [])[4].get("scenario") == "other",
            "failures must preserve scenario attribution")
    stats1 = {k: first.get(k) for k in F2_KEYS + ("failures",)}
    stats2 = {k: second.get(k) for k in F2_KEYS + ("failures",)}
    require(res, json.dumps(stats1, sort_keys=True, ensure_ascii=False, default=str) ==
            json.dumps(stats2, sort_keys=True, ensure_ascii=False, default=str),
            "summarize must be deterministic across repeated calls")


def raw_f2_stats(rows):
    failed = [row for row in rows if row.get("issues")]
    issue_count = sum(len(row.get("issues") or []) for row in failed)
    types = Counter(item.get("code") for row in failed for item in row.get("issues") or [])
    page_keys = set()
    control_keys = set()
    for row in failed:
        page = row.get("page") or {}
        key = (row.get("scenario"), row.get("exercise"), row.get("requested_size"),
               tuple(row.get("size") or ()), row.get("pixel_ratio"), row.get("theme"),
               row.get("language"), row.get("locale"), page.get("id"),
               tuple(row.get("business_path") or ()), row.get("file"))
        page_keys.add(key)
        for item in row.get("issues") or []:
            control_keys.add((key, item.get("id")))
    return dict(failed_pages=len(failed), issue_count=issue_count,
                issue_types=dict(sorted(types.items())),
                affected_pages=len(page_keys), affected_controls=len(control_keys),
                failed_rows=failed)


def f2_stats_view(d):
    return {k: d.get(k) for k in F2_KEYS}


@section("f2_cli_stage_failure")
def f2_cli_stage_failure(r):
    folder = r.project("boot-fail", BOOT_FAIL_SOURCE)
    proof = r.proof("f2-stage")
    res = r.cli("f2_cli_stage_failure", "verify", folder / "main.py", "--pages", "all",
                "--size", "900x620", "--fresh", "--output", proof)
    d = check_verdict(res, verdict="failed", ok=False)
    check_summary_f2(res)
    require(res, d["failed"] == 1 and d["failed_pages"] == 0 and d["errors_count"] == 0
            and d["failed_stages"] == 1 and d["failed_reports"] == 1,
            "stage failure summary must keep failed=1/failed_pages=0/failed_stages=1")
    require(res, d["issue_count"] == 0 and d["issue_types"] == {}
            and d["affected_pages"] == 0 and d["affected_controls"] == 0,
            "stage failure issue/affected counters must be zero")
    require(res, len(d["failures"]) == 1, "stage failure must have one failure entry")
    check_failure_stage(res, d["failures"][0], 0)
    require(res, d["failures"][0].get("stage") == "startup"
            and "startup boom" in str(d["failures"][0].get("error", "")) + str(d["failures"][0].get("summary", "")),
            "stage failure entry must identify startup error")
    reports = d.get("reports") or []
    require(res, len(reports) == 1, "stage failure must expose one failed report row")
    row = reports[0]
    try:
        check_row_f2(row, "stage failure report row")
    except AssertionError as error:
        raise AssertionError(str(error))
    require(res, row.get("failed") == 1 and row.get("failed_pages") == 0
            and row.get("errors_count") == 0 and row.get("failed_stages") == 1
            and row.get("failed_reports") == 1 and row.get("issue_count") == 0
            and row.get("issue_types") == {}, "stage failure row F2 fields mismatch")
    require(res, row.get("verdict") == "failed" and row.get("pages") == 0,
            "stage failure row must stay failed with zero pages")


@section("f2_cli_four_pages_reuse")
def f2_cli_four_pages_reuse(r):
    folder = r.project("four-tabs", FOUR_TABS_SOURCE, css=FOUR_TABS_CSS)
    proof1 = r.proof("f2-cli-1")
    first = r.cli("f2_cli_four_fresh", "verify", folder / "main.py", "--pages", "all",
                  "--size", "900x620", "--fresh", "--output", proof1, timeout=360)
    d1 = check_verdict(first, verdict="failed", ok=False)
    check_summary_f2(first)
    raw1 = raw_f2_stats(gallery(proof1))
    require(first, d1["failed_reports"] == 1 and d1["errors_count"] == 0
            and d1["failed_stages"] == 0, "CLI four-page top counts mismatch")
    require(first, d1["failed"] == d1["failed_pages"] == raw1["failed_pages"],
            "CLI four-page failed/failed_pages must equal raw failed rows")
    require(first, d1["issue_count"] == raw1["issue_count"]
            and d1["issue_types"] == raw1["issue_types"],
            "CLI four-page issue_count/issue_types must equal raw gallery")
    require(first, d1["affected_pages"] == raw1["affected_pages"]
            and d1["affected_controls"] == raw1["affected_controls"],
            "CLI four-page affected_pages/affected_controls must equal raw gallery")
    require(first, d1["failed"] == len(d1["failures"]) == 4,
            "CLI four-page failures must not be truncated by examples")
    for index, item in enumerate(d1["failures"]):
        check_failure_page(first, item, index)
    reports = d1.get("reports") or []
    require(first, len(reports) == 1, "four-page verify must expose one failed report row")
    report = reports[0]
    try:
        check_row_f2(report, "CLI four-page report row")
    except AssertionError as error:
        raise AssertionError(str(error))
    require(first, report.get("failed") == 4 and report.get("failed_pages") == 4
            and report.get("issue_count") == raw1["issue_count"]
            and report.get("errors_count") == 0 and report.get("failed_stages") == 0
            and report.get("failed_reports") == 1, "CLI four-page report row counts mismatch")
    require(first, len(report.get("examples") or []) == 3,
            "CLI report examples preview must stay capped at 3")

    proof2 = r.proof("f2-cli-2")
    second = r.cli("f2_cli_four_fresh2", "verify", folder / "main.py", "--pages", "all",
                   "--size", "900x620", "--fresh", "--output", proof2, timeout=360)
    d2 = check_verdict(second, verdict="failed", ok=False)
    check_summary_f2(second)
    require(second, f2_stats_view(d1) == f2_stats_view(d2)
            and d1["failures"] == d2["failures"],
            "fresh rerun must keep identical F2 statistics/failures")

    proof3 = r.proof("f2-cli-reuse")
    reused = r.cli("f2_cli_four_reuse", "verify", folder / "main.py", "--pages", "all",
                   "--size", "900x620", "--reuse", "--output", proof3, timeout=360)
    d3 = check_verdict(reused, verdict="failed", ok=False)
    check_summary_f2(reused)
    require(reused, f2_stats_view(d1) == f2_stats_view(d3)
            and d1["failures"] == d3["failures"],
            "reuse rerun of failed verification must keep identical F2 statistics")

    evidence = r.cli("f2_cli_four_evidence", "verify", folder / "main.py", "--evidence", proof1)
    d_ev = check_verdict(evidence, verdict="failed", ok=False)
    check_summary_f2(evidence)
    require(evidence, f2_stats_view(d1) == f2_stats_view(d_ev)
            and d1["failures"] == d_ev["failures"],
            "evidence inspection must keep identical F2 statistics")


@section("f2_cli_mixed_errors")
def f2_cli_mixed_errors(r):
    folder = r.project("mixed", MIXED_SOURCE, config=MIXED_CONFIG, css=MIXED_CSS)
    proof = r.proof("f2-mixed")
    res = r.cli("f2_cli_mixed", "verify", folder / "main.py", "--pages", "all",
                "--size", "900x620", "--fresh", "--output", proof)
    d = check_verdict(res, verdict="failed", ok=False)
    check_summary_f2(res)
    raw = raw_f2_stats(gallery(proof))
    require(res, d["errors_count"] == 1 and d["failed_stages"] == 0
            and d["failed_reports"] == 1, "mixed CLI top meta mismatch")
    require(res, d["failed"] == d["failed_pages"] + 1 == len(d["failures"]) == 3
            and d["failed_pages"] == raw["failed_pages"] == 2,
            "mixed CLI failed must be 2 failed pages + 1 restore error = 3")
    require(res, d["issue_count"] == raw["issue_count"]
            and d["issue_types"] == raw["issue_types"],
            "mixed CLI issue_count/types must match raw gallery")
    require(res, d["affected_pages"] == raw["affected_pages"]
            and d["affected_controls"] == raw["affected_controls"],
            "mixed CLI affected_pages/controls must match raw gallery")
    kinds = Counter(item.get("kind") for item in d["failures"] if isinstance(item, dict))
    require(res, kinds == {"page": 2, "error": 1}, "mixed CLI failures kinds mismatch")
    errors = [item for item in d["failures"] if item.get("kind") == "error"]
    require(res, errors and errors[0].get("phase") == "restore"
            and str(errors[0].get("page") or errors[0].get("id")) == "view:report",
            "mixed CLI structured restore error entry missing")
    check_failure_error(res, errors[0], 2)
    check_failure_page(res, next(item for item in d["failures"] if item.get("kind") == "page"), 0)
    manifest = json.loads((proof / "manifest.json").read_text("utf8"))
    row = manifest[0]
    require(res, row.get("failed") == d["failed"] and row.get("failed_pages") == d["failed_pages"]
            and row.get("errors_count") == d["errors_count"]
            and row.get("issue_count") == d["issue_count"]
            and row.get("failed_reports") == d["failed_reports"]
            and row.get("errors_count") == len(row.get("errors") or []),
            "mixed manifest row must retain F2 counts/errors")


def main():
    args = parse_args()
    runner = Runner(args.kit, args.label)
    only = {part.strip() for part in args.only.split(",") if part.strip()}
    expected = len([s for s in SECTIONS if not only or s[0] in only])
    failures = []
    runner.log("kit=" + str(runner.kit) + " exe_sha256=" + sha256_file(runner.exe) + " label=" + args.label)
    try:
        for name, fn in SECTIONS:
            if only and name not in only:
                continue
            runner.log("=== section " + name + " ===")
            try:
                fn(runner)
            except Exception as error:
                text = traceback.format_exc()
                failures.append(dict(section=name, error=str(error), trace=text))
                runner.section_state.append(dict(section=name, passed=False, error=str(error)))
                runner.log("FAIL " + name + ": " + str(error))
                runner.log(text)
            else:
                runner.section_state.append(dict(section=name, passed=True))
                runner.log("PASS " + name)
            runner.write_summary(dict(failures=failures,
                                      passed=not failures and len(runner.section_state) == expected,
                                      complete=not failures))
        if failures:
            runner.log("FAILED sections=" + ",".join(f["section"] for f in failures))
        else:
            runner.log("ALL F1/F2 SECTIONS PASSED")
    finally:
        runner.write_summary(dict(failures=failures,
                                  passed=not failures and len(runner.section_state) == expected,
                                  complete=not failures))
        runner.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
