"""Beta 10 rework R5 independent negative regression via formal CLI and real rendering."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_BASE = ROOT / "build/verification/beta10-rework/h2"


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", nargs="?", default=str(ROOT / "dist/CoRig"),
                        help="Toolkit directory or corig.exe path")
    parser.add_argument("--label", default=time.strftime("run-%Y%m%d-%H%M%S"),
                        help="New evidence subdirectory name under build/verification/beta10-rework/h2")
    parser.add_argument("--only", default="", help="Comma separated section names")
    return parser.parse_args()


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class Result:
    def __init__(self, case, returncode, data, stderr_data, stdout_text, stderr_text, seconds):
        self.case = case
        self.rc = returncode
        self.data = data
        self.stderr_data = stderr_data
        self.stdout_text = stdout_text
        self.stderr_text = stderr_text
        self.seconds = seconds

    def summary(self):
        d = self.data if isinstance(self.data, dict) else {}
        keys = ("ok", "verdict", "failed", "errors_count", "state_trusted", "execution_ok",
                "coverage", "complete", "unverified_count", "not_covered_count", "executed",
                "reused", "reused_reports")
        out = {key: d.get(key) for key in keys if key in d}
        for key in ("unverified", "visited_pages", "unvisited_pages", "not_covered"):
            if key in d:
                value = d.get(key) or []
                if key in ("visited_pages", "unvisited_pages", "not_covered"):
                    out[key] = [item.get("id", item) if isinstance(item, dict) else item for item in value]
                else:
                    out[key] = value
        if "errors" in d:
            out["errors"] = len(d.get("errors") or [])
        if self.data is None and self.stderr_text.strip():
            out["stderr"] = self.stderr_text.strip()[:300]
        return out


class Runner:
    def __init__(self, kit_arg, label):
        self.kit = Path(kit_arg).resolve(strict=True)
        self.exe = self.kit if self.kit.is_file() else self.kit / "corig.exe"
        if not self.exe.is_file():
            raise SystemExit(f"Missing corig.exe: {self.exe}")
        self.web = (self.kit.parent if self.kit.is_file() else self.kit) / "web"
        if not (self.web / "controls.html").is_file():
            raise SystemExit(f"Missing controls.html beside kit: {self.web}")
        self.label = label
        self.evidence = EVIDENCE_BASE / label
        if self.evidence.exists():
            raise SystemExit(f"Evidence directory already exists: {self.evidence}")
        self.evidence.mkdir(parents=True)
        (self.evidence / "receipts").mkdir()
        (self.evidence / "outputs").mkdir()
        self.work = ROOT / "build/tmp" / ("h2-rework-" + label + "-" + str(os.getpid()))
        if self.work.exists():
            shutil.rmtree(self.work)
        for name in ("projects", "profile", "user", "data"):
            (self.work / name).mkdir(parents=True)
        env = dict(os.environ)
        for key in list(env):
            if key.upper().startswith("CORIG_"):
                env.pop(key, None)
        env.update(LOCALAPPDATA=str(self.work / "profile"), USERPROFILE=str(self.work / "user"),
                   CORIG_DATA=str(self.work / "data"), CORIG_SCOPE="h2-" + label,
                   PYTHONDONTWRITEBYTECODE="1")
        self.env = env
        self.log_stream = (self.evidence / "run.log").open("w", encoding="utf8")
        self.results = {}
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
        text = '[app]\nname = "' + name + '"\nentry = "main.py"\n' + config
        (folder / "corig.toml").write_text(text, "utf8")
        if css is not None or inject:
            html = (self.web / "controls.html").read_text("utf8")
            if "</html>" not in html:
                raise AssertionError("controls.html has no closing tag")
            extra = ("<style>" + css + "</style>" if css is not None else "") + inject
            (folder / "controls.html").write_text(html.replace("</html>", extra + "</html>"), "utf8")
        return folder

    def proof(self, name):
        folder = self.evidence / "outputs" / name
        if folder.exists():
            raise AssertionError(f"Proof path already exists: {folder}")
        return folder

    def cli(self, case, *args, timeout=360):
        command = [str(self.exe), *[str(arg) for arg in args]]
        started = time.monotonic()
        proc = subprocess.run(command, cwd=self.work, env=self.env, capture_output=True,
                              timeout=timeout)
        seconds = round(time.monotonic() - started, 3)
        stdout_text = proc.stdout.decode("utf8", "replace")
        stderr_text = proc.stderr.decode("utf8", "replace")
        data = None
        stderr_data = None
        try:
            if stdout_text.strip():
                data = json.loads(stdout_text)
        except ValueError:
            data = None
        try:
            if stderr_text.strip():
                stderr_data = json.loads(stderr_text)
        except ValueError:
            stderr_data = None
        receipt = dict(case=case, command=command, cwd=str(self.work), returncode=proc.returncode,
                       seconds=seconds, stdout=stdout_text, stderr=stderr_text)
        (self.evidence / "receipts" / (case + ".json")).write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2), "utf8")
        result = Result(case, proc.returncode, data, stderr_data, stdout_text, stderr_text, seconds)
        self.results[case] = result
        self.log("[" + case + "] rc=" + str(result.rc) + " " + json.dumps(result.summary(), ensure_ascii=False)[:1400])
        if stderr_text.strip():
            self.log("[" + case + "] stderr=" + " ".join(stderr_text.strip().split())[:600])
        return result

    def write_summary(self, extra=None):
        kit_dir = self.kit if self.kit.is_dir() else self.kit.parent
        version_path = kit_dir / "VERSION"
        payload = dict(kit=str(self.kit), exe_sha256=sha256_file(self.exe),
                       version=version_path.read_text("utf8").strip() if version_path.is_file() else None,
                       script_sha256=sha256_file(Path(__file__)), label=self.label,
                       evidence=str(self.evidence), results={
                           name: dict(returncode=res.rc, seconds=res.seconds, summary=res.summary())
                           for name, res in self.results.items()
                       }, section_state=self.section_state)
        if extra:
            payload.update(extra)
        (self.evidence / "observations.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), "utf8")


def require(res, condition, message):
    if not condition:
        detail = json.dumps(res.summary(), ensure_ascii=False) if isinstance(res, Result) else ""
        raise AssertionError(message + ("; observed=" + detail if detail else ""))


def require_summary(res, verdict=None, ok=None, execution_ok=None, state_trusted=None,
                    coverage=None, complete=None, errors_count=None, failed_min=None):
    require(res, res.rc in (0, 1), "CLI must return a JSON verification report")
    d = res.data
    require(res, isinstance(d, dict), "verify must return a JSON object")
    keys = ("ok", "verdict", "failed", "failures", "errors", "errors_count", "state_trusted",
            "execution_ok", "coverage", "complete", "unverified_count", "not_covered_count",
            "next_step", "failed", "reports", "visited_pages", "unvisited_pages", "not_covered")
    for key in keys:
        require(res, key in d, "missing summary field " + key)
    require(res, isinstance(d["errors"], list), "summary errors must be a list")
    require(res, type(d["errors_count"]) is int and d["errors_count"] == len(d["errors"]),
            "errors_count must equal len(errors)")
    require(res, type(d["failed"]) is int and d["failed"] >= 0, "failed must be an int")
    require(res, isinstance(d["failures"], list), "failures must be a list")
    require(res, type(d["state_trusted"]) is bool, "state_trusted must be bool")
    require(res, type(d["execution_ok"]) is bool, "execution_ok must be bool")
    require(res, d["coverage"] in ("complete", "partial"), "coverage must be complete|partial")
    require(res, type(d["complete"]) is bool, "complete must be bool")
    require(res, d["complete"] == (d["verdict"] == "passed"),
            "complete must be true only when verdict is passed")
    require(res, d["coverage"] == ("complete" if d["complete"] else "partial"),
            "coverage must match complete")
    require(res, type(d["unverified_count"]) is int and d["unverified_count"] == len(d.get("unverified") or []),
            "unverified_count must equal len(unverified)")
    require(res, type(d["not_covered_count"]) is int and d["not_covered_count"] == len(d.get("not_covered") or []),
            "not_covered_count must equal len(not_covered)")
    require(res, isinstance(d["visited_pages"], list) and isinstance(d["unvisited_pages"], list),
            "visited_pages/unvisited_pages must be lists")
    if d["verdict"] == "passed":
        require(res, d["next_step"] is None, "next_step must be null when passed")
    else:
        require(res, isinstance(d["next_step"], str) and d["next_step"].strip(),
                "next_step must describe the next action when not passed")
    if verdict is not None:
        require(res, d["verdict"] == verdict, "expected verdict " + verdict)
    if ok is not None:
        require(res, d["ok"] is ok, "expected ok=" + str(ok))
        expected_rc = 1 if d["verdict"] == "failed" else 0
        require(res, res.rc == expected_rc, "exit code must be 1 for failed, 0 otherwise")
    if execution_ok is not None:
        require(res, d["execution_ok"] is execution_ok, "expected execution_ok=" + str(execution_ok))
    if state_trusted is not None:
        require(res, d["state_trusted"] is state_trusted, "expected state_trusted=" + str(state_trusted))
    if coverage is not None:
        require(res, d["coverage"] == coverage, "expected coverage " + coverage)
    if complete is not None:
        require(res, d["complete"] is complete, "expected complete=" + str(complete))
    if errors_count is not None:
        require(res, d["errors_count"] == errors_count, "expected errors_count=" + str(errors_count))
    if failed_min is not None:
        require(res, d["failed"] >= failed_min, "expected failed>=" + str(failed_min))
    require(res, d["failed"] >= d["errors_count"], "failed must count structured errors")
    if d["verdict"] == "failed":
        require(res, len(d["failures"]) >= 1, "failed verdict must include failure details")
    if d["verdict"] == "passed":
        require(res, d["failed"] == 0 and d["errors_count"] == 0, "passed cannot contain failed/errors")


def check_error_entry(res, entry):
    require(res, isinstance(entry, dict), "error entry must be a dict")
    for key in ("id", "page", "phase", "detail", "scope", "untrusted"):
        require(res, key in entry, "error entry missing " + key)
    require(res, isinstance(entry["phase"], str) and entry["phase"] in ("enter", "exit", "restore", "inspect"),
            "invalid error phase")
    require(res, isinstance(entry["detail"], str) and entry["detail"].strip(), "error detail must be nonempty")
    require(res, isinstance(entry["scope"], dict), "error scope must be dict")
    for key in ("size", "theme", "language", "page"):
        require(res, key in entry["scope"], "error scope missing " + key)
    require(res, type(entry["untrusted"]) is bool, "error untrusted must be bool")
    return entry


def find_error(res, phase, hint):
    for entry in res.data.get("errors") or []:
        if not isinstance(entry, dict) or entry.get("phase") != phase:
            continue
        check_error_entry(res, entry)
        values = []
        for key in ("id", "page"):
            value = entry.get(key)
            if isinstance(value, dict):
                values.extend(str(item) for item in value.values())
            else:
                values.append(str(value))
        if any(hint in value for value in values):
            return entry
    return None


def check_manifest(res, proof):
    proof = Path(proof)
    require(res, (proof / "manifest.json").is_file(), "missing manifest.json")
    manifest = json.loads((proof / "manifest.json").read_text("utf8"))
    rows = res.data.get("reports") or []
    require(res, len(manifest) == len(rows), "manifest rows must match report rows")
    for index, (saved, reported) in enumerate(zip(manifest, rows)):
        require(res, isinstance(saved, dict) and "errors" in saved, "manifest row missing errors")
        require(res, isinstance(saved["errors"], list), "manifest errors must be a list")
        require(res, saved.get("errors_count") == len(saved["errors"]),
                "manifest errors_count mismatch at row " + str(index))
        require(res, "state_trusted" in saved and type(saved["state_trusted"]) is bool,
                "manifest missing state_trusted")
        require(res, saved.get("errors") == reported.get("errors"),
                "manifest errors differ from reported row " + str(index))
        require(res, saved.get("state_trusted") == reported.get("state_trusted"),
                "manifest state_trusted differs from reported row " + str(index))
    return manifest


def gallery(proof, index=0):
    path = Path(proof) / str(index) / "report.json"
    if not path.is_file():
        raise AssertionError("Missing gallery report: " + str(path))
    return json.loads(path.read_text("utf8"))


def page_ids(items):
    return {item.get("id") for item in items or [] if isinstance(item, dict)}


def panel_state(rows, panel):
    return [row.get("panel_states", {}).get(panel, {}) for row in rows]


def row_by_size(rows, size):
    matches = [row for row in rows if tuple(row.get("size") or ()) == tuple(size)]
    if len(matches) != 1:
        raise AssertionError(f"Expected one row for {size}, got {len(matches)}")
    return matches[0]


def reason_pairs(items):
    return {(item.get("panel") or item.get("id"), item.get("reason"))
            for item in items or [] if isinstance(item, dict)}


# Fixtures -----------------------------------------------------------------

CHART_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5Chart", theme_switch=False, window=ui.window(width=1200, height=760))
history = app.series(["a", "b"])
for i in range(120):
    history.append(i, a=float(i % 7), b=float(i % 5))
chart = history.view(name="chart", height=300)
cover = ui.box(ui.text_label("Narrow cover"), height=300, background="surface")
app.show(ui.column(ui.stack(chart, cover), gap=8))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
CHART_CSS = "@media (min-width:1100px){ main .layout.stack > .layout.box{display:none !important;} }"

APPEARANCE_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5Appearance", theme_switch=False, window=ui.window(width=1200, height=720))
status = ui.custom(name="status_panel", height=180, visible=True, html='<button data-corig-id="ok">OK</button>')
cover = ui.box(ui.text_label("Theme cover"), height=180, background="surface")
app.show(ui.column(ui.stack(status, cover), gap=8))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
APPEARANCE_CSS = ("main .layout.stack > .layout.box{display:none;}"
                  "html[data-theme=light] main .layout.stack > .layout.box,"
                  "html[lang=en-US] main .layout.stack > .layout.box{display:flex;}")

APPEARANCE_PAGE_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5AppearancePage", theme_switch=False, window=ui.window(width=1200, height=720))
always = ui.custom(name="always_panel", height=90, html='<button data-corig-id="a">A</button>')
light_a = ui.custom(name="light_a_panel", height=90, html='<button data-corig-id="la">LA</button>')
light_b = ui.custom(name="light_b_panel", height=90, html='<button data-corig-id="lb">LB</button>')
tabs = ui.tabs({"Light A": light_a, "Light B": light_b}, navigation="light")
app.show(ui.column(always, tabs, gap=8))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
APPEARANCE_PAGE_CSS = ("main .layout.tabs{display:none;}"
                       "html[data-theme=light] main .layout.tabs,"
                       "html[lang=en-US] main .layout.tabs{display:flex;}")

SCENARIO_SOURCE = """from corig import App, ui
app = App("R5Scenario", theme_switch=False, window=ui.window(width=1000, height=700))
covered = {"value": False}
@app.scenario("clear")
def clear():
    covered["value"] = False
@app.scenario("covered")
def blocked():
    covered["value"] = True
status = ui.custom(name="status_panel", height=180, visible=True, html='<button data-corig-id="ok">OK</button>')
cover = ui.box(ui.text_label("Scenario cover"), height=180, background="surface", visible=lambda: covered["value"])
app.show(ui.column(ui.stack(status, cover), gap=8))
app.run()
"""

RESTORE_FAIL_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5RestoreFail", theme_switch=False)
opened = {"value": False}
def open_report():
    opened["value"] = True
def fail_close():
    with Path(__file__).with_name("restore-calls.txt").open("a", encoding="utf8") as stream:
        stream.write("call\\n")
    raise RuntimeError("restore boom")
open_button = ui.button("Open report", name="open_report")
open_button.on_click(open_report)
close_button = ui.button("Close report", name="close_report")
close_button.on_click(fail_close)
report = ui.custom(name="report_panel", height=100, visible=lambda: opened["value"], html='<button data-corig-id="ok">OK</button>')
other = ui.custom(name="other_panel", height=100, visible=True, html='<button data-corig-id="ok2">OK</button>')
app.show(ui.column(open_button, close_button, report, other, gap=6))
app.run()
"""
RESTORE_FAIL_CONFIG = """[verification.pages.report]
steps = [["click", "open_report"]]
restore = [["click", "close_report"]]
"""

MIXED_FAIL_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5MixedFail", theme_switch=False)
opened = {"value": False}
def open_report():
    opened["value"] = True
def fail_close():
    with Path(__file__).with_name("mixed-restore-calls.txt").open("a", encoding="utf8") as stream:
        stream.write("call\\n")
    raise RuntimeError("mixed restore boom")
open_button = ui.button("Open report", name="open_report")
open_button.on_click(open_report)
close_button = ui.button("Close report", name="close_report")
close_button.on_click(fail_close)
broken = ui.custom(name="broken_panel", height=80, visible=True, html='<button data-corig-id="b">B</button>')
report = ui.custom(name="report_panel", height=100, visible=lambda: opened["value"], html='<button data-corig-id="r">R</button>')
other = ui.custom(name="other_panel", height=90, visible=True, html='<button data-corig-id="o">O</button>')
app.show(ui.column(open_button, close_button, broken, report, other, gap=6))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
MIXED_FAIL_CSS = '[data-name="broken_panel"]{display:none !important;}'

ENTER_FAIL_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5EnterFail", theme_switch=False)
state = {"after": False, "fail": 0}
def fail_enter():
    state["fail"] += 1
    raise RuntimeError("enter boom")
def open_after():
    state["after"] = True
def restore_side():
    Path(__file__).with_name("enter-side.txt").write_text("clicked", encoding="utf8")
fail_button = ui.button("Fail enter", name="fail_enter")
fail_button.on_click(fail_enter)
side_button = ui.button("Restore side", name="side_restore")
side_button.on_click(restore_side)
after_button = ui.button("Open after", name="open_after")
after_button.on_click(open_after)
main_panel = ui.custom(name="main_panel", height=90, visible=True, html='<button data-corig-id="m">M</button>')
after_panel = ui.custom(name="after_panel", height=90, visible=lambda: state["after"], html='<button data-corig-id="a">A</button>')
app.show(ui.column(fail_button, side_button, after_button, main_panel, after_panel, gap=6))
app.run()
"""
ENTER_FAIL_CONFIG = """[verification.pages.broken]
steps = [["click", "fail_enter"]]
restore = [["click", "side_restore"]]
[verification.pages.after]
steps = [["click", "open_after"]]
"""

DECLARED_ABSENT_SOURCE = """from corig import App, ui
app = App("R5DeclaredAbsent", theme_switch=False)
normal = ui.custom(name="normal_panel", height=100, visible=True, html='<button data-corig-id="ok">OK</button>')
app.show(ui.column(normal, gap=6))
app.run()
"""
DECLARED_ABSENT_CONFIG = """[verification.pages.absent]
steps = [["click", "not_there"]]
"""

EXIT_FAIL_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5ExitFail", theme_switch=False)
a_panel = ui.custom(name="a_panel", height=100, visible=True, html='<button data-corig-id="a">A</button>')
b_panel = ui.custom(name="b_panel", height=100, visible=True, html='<button data-corig-id="b">B</button>')
app.show(ui.column(ui.tabs({"A": a_panel, "B": b_panel}, navigation="tabs"), gap=6))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
EXIT_FAIL_INJECT = """<script>
(function(){
  const original = HTMLButtonElement.prototype.click;
  HTMLButtonElement.prototype.click = function(){
    if (this.dataset && this.dataset.navigation === "tabs.0") {
      throw new Error("exit boom");
    }
    return original.call(this);
  };
})();
</script>"""

UNAVAILABLE_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5Unavailable", theme_switch=False)
driver = ui.segmented("Mode", {"plain": "Plain", "risky": "Risky"}, name="driver", value="plain")
def changed(value):
    Path(__file__).with_name("risky-changed.txt").write_text(str(value), encoding="utf8")
driver.on_change(changed)
plain = ui.custom(name="plain_page", height=90, visible=True, html='<button data-corig-id="p">P</button>')
risky = ui.custom(name="risky_page", height=90, visible=True, html='<button data-corig-id="r">R</button>')
normal = ui.custom(name="normal_panel", height=90, visible=True, html='<button data-corig-id="n">N</button>')
app.show(ui.column(driver, normal, ui.modes({"plain": plain, "risky": risky}, current=lambda: driver.value), gap=6))
app.run()
"""

POLICY_HIDDEN_SOURCE = """from corig import App, ui
app = App("R5PolicyHidden", theme_switch=False)
policy = ui.custom(name="policy_panel", height=90, visible=False, html='<button data-corig-id="ok">OK</button>')
collapsed = ui.custom(name="collapsed_panel", height=90, visible=True, html='<button data-corig-id="ok2">OK</button>')
normal = ui.custom(name="normal_panel", height=90, visible=True, html='<button data-corig-id="ok3">OK</button>')
app.show(ui.column(policy, ui.drawer("More", collapsed, navigation="more"), normal, gap=8))
app.run()
"""

UNEXPECTED_HIDDEN_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5UnexpectedHidden", theme_switch=False)
broken = ui.custom(name="broken_panel", height=90, visible=True, html='<button data-corig-id="ok">OK</button>')
normal = ui.custom(name="normal_panel", height=90, visible=True, html='<button data-corig-id="ok2">OK</button>')
app.show(ui.column(broken, normal, gap=8))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
UNEXPECTED_HIDDEN_CSS = '[data-name="broken_panel"]{display:none !important;}'

WIDE_TABS_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5WideTabs", theme_switch=False, window=ui.window(width=1200, height=720))
always = ui.custom(name="always_panel", height=90, visible=True, html='<button data-corig-id="a">A</button>')
wide_a = ui.custom(name="wide_a_panel", height=90, html='<button data-corig-id="wa">WA</button>')
wide_b = ui.custom(name="wide_b_panel", height=90, html='<button data-corig-id="wb">WB</button>')
home = ui.tabs({"Home": always}, navigation="home")
extra = ui.tabs({"Wide A": wide_a, "Wide B": wide_b}, navigation="wide")
app.show(ui.column(home, extra, gap=8))
app.page = Path(__file__).with_name("controls.html")
app.run()
"""
WIDE_TABS_CSS = "@media (max-width:1000px){ main .layout.column > .layout.tabs:nth-child(2){display:none !important;} }"

SHARED_COVER_SOURCE = """from corig import App, ui
app = App("R5SharedCover", theme_switch=False)
shared = ui.custom(name="shared_panel", height=120, visible=True, html='<button data-corig-id="s">S</button>')
aux = ui.custom(name="aux_panel", height=120, visible=True, html='<button data-corig-id="a">A</button>')
cover = ui.box(ui.text_label("Shared cover"), height=120, background="surface")
pages = {"Main": ui.column(ui.stack(shared, cover), gap=6), "Aux": ui.column(aux, gap=6)}
app.show(ui.column(ui.tabs(pages, navigation="tabs"), gap=6))
app.run()
"""

SHARED_CLEAR_SOURCE = """from corig import App, ui
app = App("R5SharedClear", theme_switch=False)
shared = ui.custom(name="shared_panel", height=120, visible=True, html='<button data-corig-id="s">S</button>')
aux = ui.custom(name="mode_aux_panel", height=120, visible=True, html='<button data-corig-id="a">A</button>')
mode = ui.segmented("Mode", {"main": "Main", "aux": "Aux"}, name="mode", value="main")
app.show(ui.column(mode, ui.modes({"main": shared, "aux": aux}, current=lambda: mode.value), gap=6))
app.run()
"""

UNSELECTED_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5Unselected", theme_switch=False)
def enter_side():
    Path(__file__).with_name("enter-side.txt").write_text("clicked", encoding="utf8")
def restore_side():
    Path(__file__).with_name("restore-side.txt").write_text("restored", encoding="utf8")
def business():
    Path(__file__).with_name("business-clicked.txt").write_text("clicked", encoding="utf8")
def fail_side():
    Path(__file__).with_name("fail-enter.txt").write_text("failed", encoding="utf8")
    raise RuntimeError("unselected fail")
enter_button = ui.button("Side enter", name="side_enter")
enter_button.on_click(enter_side)
restore_button = ui.button("Side restore", name="side_restore")
restore_button.on_click(restore_side)
fail_button = ui.button("Side fail", name="side_fail")
fail_button.on_click(fail_side)
business_button = ui.button("Business", name="business_side")
business_button.on_click(business)
main_panel = ui.custom(name="main_panel", height=100, visible=True, html='<button data-corig-id="m">M</button>')
app.show(ui.column(enter_button, restore_button, fail_button, business_button, main_panel, gap=6))
app.run()
"""
UNSELECTED_CONFIG = """[verification.pages.side]
steps = [["click", "side_enter"]]
restore = [["click", "side_restore"]]
[verification.pages.boom]
steps = [["click", "side_fail"]]
restore = [["click", "side_restore"]]
"""

NESTED_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5NestedDiscovery", theme_switch=False, window=ui.window(width=1100, height=700))
opened = {"value": False}
def open_workspace():
    Path(__file__).with_name("workspace-open.txt").write_text("opened", encoding="utf8")
    opened["value"] = True
def close_workspace():
    Path(__file__).with_name("workspace-close.txt").write_text("closed", encoding="utf8")
    opened["value"] = False
open_button = ui.button("Open workspace", name="open_workspace")
open_button.on_click(open_workspace)
close_button = ui.button("Close workspace", name="close_workspace")
close_button.on_click(close_workspace)
main_panel = ui.custom(name="main_panel", height=90, visible=True, html='<button data-corig-id="m">M</button>')
inner_a = ui.custom(name="inner_a_panel", height=100, html='<button data-corig-id="ia">IA</button>')
inner_b = ui.custom(name="inner_b_panel", height=100, html='<button data-corig-id="ib">IB</button>')
inner_tabs = ui.tabs({"Inner A": inner_a, "Inner B": inner_b}, navigation="inner")
workspace_area = ui.box(ui.column(inner_tabs), visible=lambda: opened["value"])
app.show(ui.column(open_button, close_button, main_panel, workspace_area, gap=6))
app.run()
"""
NESTED_CONFIG = """[verification.pages.workspace]
steps = [["click", "open_workspace"]]
restore = [["click", "close_workspace"]]
"""

STABLE_SOURCE = """from pathlib import Path
from corig import App, ui
app = App("R5Stable", theme_switch=False, window=ui.window(width=900, height=620))
opened = {"value": False}
def open_report():
    opened["value"] = True
def close_report():
    opened["value"] = False
def business():
    Path(__file__).with_name("business-clicked.txt").write_text("clicked", encoding="utf8")
open_button = ui.button("Open report", name="open_report")
open_button.on_click(open_report)
close_button = ui.button("Close report", name="close_report")
close_button.on_click(close_report)
business_button = ui.button("Apply", name="business")
business_button.on_click(business)
main_panel = ui.custom(name="main_panel", height=100, visible=True, html='<button data-corig-id="go">Go</button>')
a_panel = ui.custom(name="a_panel", height=90, visible=True, html='<button data-corig-id="a">A</button>')
b_panel = ui.custom(name="b_panel", height=90, visible=True, html='<button data-corig-id="b">B</button>')
notes_panel = ui.custom(name="notes_panel", height=90, visible=True, html='<button data-corig-id="n">N</button>')
report_panel = ui.custom(name="report_panel", height=90, visible=lambda: opened["value"], html='<button data-corig-id="r">R</button>')
pages = {"A": ui.column(a_panel, gap=6), "B": ui.column(b_panel, gap=6)}
notes = ui.drawer("Notes", notes_panel, navigation="notes")
app.show(ui.column(open_button, close_button, business_button, main_panel,
                   ui.tabs(pages, navigation="tabs"), notes, report_panel, gap=6))
app.run()
"""
STABLE_CONFIG = """[verification.pages.report]
steps = [["click", "open_report"]]
restore = [["click", "close_report"]]
"""
STABLE_DETERMINISTIC_CONFIG = "[verification]\ndeterministic = true\n" + STABLE_CONFIG


# Sections -----------------------------------------------------------------

SECTIONS = []


def section(name):
    def wrapper(function):
        SECTIONS.append((name, function))
        return function
    return wrapper


@section("r2_chart_profiles")
def r2_chart_profiles(r):
    folder = r.project("chart", CHART_SOURCE, css=CHART_CSS)
    proof1 = r.proof("chart-narrow-wide")
    first = r.cli("chart_narrow_wide", "verify", folder / "main.py", "--pages", "all",
                  "--sizes", "960x540,1280x540", "--fresh", "--output", proof1)
    require_summary(first, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(first, "chart" in (first.data.get("unverified") or []), "chart must remain unverified")
    require(first, ("chart", "obscured") in reason_pairs(first.data.get("unverified_reasons")),
            "960 chart obscured reason must survive summary")
    require(first, not any(item.get("id") == "chart" for item in first.data.get("not_covered") or []),
            "obscured panel is not a page coverage gap")
    rows = gallery(proof1)
    narrow = row_by_size(rows, (960, 540))
    wide = row_by_size(rows, (1280, 540))
    require(first, narrow["panel_states"]["chart"]["coverage"] == "unverified",
            "960 raw row must be unverified")
    require(first, ("chart", "obscured") in reason_pairs(narrow.get("unverified_reasons")),
            "960 raw row must carry obscured")
    require(first, wide["panel_states"]["chart"]["coverage"] == "probed",
            "1280 raw row must be probed")
    require(first, "chart" not in (wide.get("unverified") or []), "1280 chart is covered")
    check_manifest(first, proof1)

    proof2 = r.proof("chart-wide-narrow")
    reverse = r.cli("chart_wide_narrow", "verify", folder / "main.py", "--pages", "all",
                    "--sizes", "1280x540,960x540", "--fresh", "--output", proof2)
    require_summary(reverse, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(reverse, ("chart", "obscured") in reason_pairs(reverse.data.get("unverified_reasons")),
            "reverse order must preserve chart obscured")
    rows2 = gallery(proof2)
    for size, coverage, expected_unverified in (((960, 540), "unverified", True), ((1280, 540), "probed", False)):
        row = row_by_size(rows2, size)
        require(reverse, row["panel_states"]["chart"]["coverage"] == coverage,
                f"{size} raw coverage must be {coverage} in reverse order")
        require(reverse, ("chart" in (row.get("unverified") or [])) is expected_unverified,
                f"{size} raw unverified mismatch in reverse order")
    require(reverse, ("chart", "obscured") in reason_pairs(row_by_size(rows2, (960, 540)).get("unverified_reasons")),
            "960 raw obscured missing in reverse order")
    check_manifest(reverse, proof2)

    proof3 = r.proof("chart-narrow-only")
    narrow_only = r.cli("chart_narrow_only", "verify", folder / "main.py", "--pages", "all",
                        "--size", "960x540", "--fresh", "--output", proof3)
    require_summary(narrow_only, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(narrow_only, ("chart", "obscured") in reason_pairs(narrow_only.data.get("unverified_reasons")),
            "narrow-only verify must report chart obscured")
    rows3 = gallery(proof3)
    require(narrow_only, len(rows3) == 1 and rows3[0]["size"] == [960, 540], "one narrow row expected")
    require(narrow_only, rows3[0]["panel_states"]["chart"]["coverage"] == "unverified", "narrow raw row unverified")

    proof4 = r.proof("chart-wide-only")
    wide_only = r.cli("chart_wide_only", "verify", folder / "main.py", "--pages", "all",
                      "--size", "1280x540", "--fresh", "--output", proof4)
    require_summary(wide_only, verdict="passed", ok=True, execution_ok=True, state_trusted=True,
                    coverage="complete", complete=True, errors_count=0)
    require(wide_only, wide_only.data.get("unverified") == [] and wide_only.data.get("not_covered") == [],
            "wide-only clear chart must have no unverified/not_covered")
    rows4 = gallery(proof4)
    require(wide_only, rows4[0]["panel_states"]["chart"]["coverage"] == "probed", "wide-only chart probed")


@section("restore_and_enter_errors")
def restore_and_enter_errors(r):
    folder = r.project("restore", RESTORE_FAIL_SOURCE, config=RESTORE_FAIL_CONFIG)
    proof = r.proof("restore-fail")
    res = r.cli("restore_callback_error", "verify", folder / "main.py", "--pages", "all",
                "--size", "900x700", "--fresh", "--output", proof)
    require_summary(res, verdict="failed", ok=False, execution_ok=False, state_trusted=False,
                    coverage="partial", complete=False, failed_min=1)
    entry = find_error(res, "restore", "report")
    require(res, entry is not None, "restore error entry for view:report missing")
    require(res, entry.get("untrusted") is True, "restore failure error must be untrusted")
    require(res, res.data.get("errors_count") == 1, "restore failure should record one structured error")
    require(res, isinstance(res.data.get("next_step"), str) and res.data["next_step"].strip(),
            "failed restore must give next_step")
    require(res, (folder / "restore-calls.txt").is_file(), "restore callback evidence file missing")
    require(res, (folder / "restore-calls.txt").read_text("utf8").count("call") == 1,
            "restore must run once without automatic retry")
    manifest = check_manifest(res, proof)
    saved_error = find_error(type("M", (), {"data": {"errors": manifest[0]["errors"]}})(), "restore", "report")
    require(res, saved_error is not None, "manifest must retain restore error")
    require(res, manifest[0].get("state_trusted") is False, "manifest must retain untrusted state")
    rows = gallery(proof)
    require(res, any(row.get("page", {}).get("id") == "view:report" for row in rows),
            "successful observation before restore failure must be preserved")
    restored_evidence = r.cli("restore_evidence", "verify", folder / "main.py", "--evidence", proof)
    require_summary(restored_evidence, verdict="failed", ok=False, execution_ok=False, state_trusted=False,
                    coverage="partial", complete=False, failed_min=1)
    restored_entry = find_error(restored_evidence, "restore", "report")
    require(restored_evidence, restored_entry is not None and restored_entry.get("untrusted") is True,
            "evidence must preserve restore error and untrusted state")
    require(restored_evidence, restored_evidence.data.get("executed") == 0,
            "evidence inspection must not execute the project")

    missing_project = r.project("restore-missing", RESTORE_FAIL_SOURCE,
                                config=RESTORE_FAIL_CONFIG.replace("close_report", "missing_close"))
    missing_proof = r.proof("restore-missing")
    missing = r.cli("restore_missing_target", "verify", missing_project / "main.py", "--pages", "all",
                    "--size", "900x700", "--fresh", "--output", missing_proof)
    require_summary(missing, verdict="failed", ok=False, execution_ok=False, state_trusted=False,
                    coverage="partial", complete=False, failed_min=1)
    require(missing, find_error(missing, "restore", "report") is not None,
            "missing restore target must be a structured restore error")
    require(missing, find_error(missing, "restore", "report").get("untrusted") is True,
            "missing restore target must be untrusted")

    enter_folder = r.project("enter-fail", ENTER_FAIL_SOURCE, config=ENTER_FAIL_CONFIG)
    enter_proof = r.proof("enter-fail")
    enter = r.cli("enter_callback_error", "verify", enter_folder / "main.py", "--pages", "all",
                  "--size", "900x700", "--fresh", "--output", enter_proof)
    require_summary(enter, verdict="failed", ok=False, execution_ok=False, state_trusted=False,
                    coverage="partial", complete=False, failed_min=1)
    entry = find_error(enter, "enter", "broken")
    require(enter, entry is not None, "enter error entry for view:broken missing")
    require(enter, entry.get("untrusted") is True, "enter failure must mark state untrusted")
    require(enter, not (enter_folder / "enter-side.txt").exists(),
            "restore/undo must not execute after enter failure")
    require(enter, "view:after" not in page_ids(enter.data.get("visited_pages")),
            "traversal must stop after untrusted enter failure")
    require(enter, any(item.get("id") == "view:after" and item.get("reason") == "not_visited"
                       and "traversal stopped" in item.get("detail", "")
                       for item in enter.data.get("unvisited_pages") or []),
            "stopped subsequent page must be reported not_visited with stop detail")
    check_manifest(enter, enter_proof)

    absent_folder = r.project("declared-absent", DECLARED_ABSENT_SOURCE, config=DECLARED_ABSENT_CONFIG)
    absent_proof = r.proof("declared-absent")
    absent = r.cli("declared_target_absent", "verify", absent_folder / "main.py", "--pages", "all",
                   "--size", "900x700", "--fresh", "--output", absent_proof)
    require_summary(absent, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(absent, any(item.get("id") == "view:absent" and item.get("reason") == "not_present_in_profile"
                        for item in absent.data.get("unvisited_pages") or []),
            "declared page with absent target must be not_present_in_profile")
    require(absent, ("view:absent", "not_present_in_profile") in reason_pairs(absent.data.get("not_covered")),
            "not_present_in_profile must enter not_covered")

    exit_folder = r.project("exit-fail", EXIT_FAIL_SOURCE, inject=EXIT_FAIL_INJECT)
    exit_proof = r.proof("exit-fail")
    exit_res = r.cli("builtin_exit_error", "verify", exit_folder / "main.py", "--pages", "all",
                     "--size", "900x700", "--fresh", "--output", exit_proof)
    require_summary(exit_res, verdict="failed", ok=False, execution_ok=False, state_trusted=False,
                    coverage="partial", complete=False, failed_min=1)
    exit_entry = find_error(exit_res, "exit", "tab:")
    require(exit_res, exit_entry is not None, "built-in tab undo failure must record phase=exit error")
    require(exit_res, exit_entry.get("untrusted") is True, "exit failure must mark state untrusted")
    require(exit_res, any(row.get("page", {}).get("id", "").startswith("tab:")
                          for row in gallery(exit_proof)),
            "successful page observation before exit failure must be preserved")
    check_manifest(exit_res, exit_proof)


@section("mixed_layout_restore_failure")
def mixed_layout_restore_failure(r):
    folder = r.project("mixed-fail", MIXED_FAIL_SOURCE, config=RESTORE_FAIL_CONFIG,
                       css=MIXED_FAIL_CSS)
    proof = r.proof("mixed-fail")
    res = r.cli("mixed_layout_restore", "verify", folder / "main.py", "--pages", "all",
                "--size", "900x700", "--fresh", "--output", proof)
    require_summary(res, verdict="failed", ok=False, execution_ok=False, state_trusted=False,
                    coverage="partial", complete=False, errors_count=1, failed_min=3)
    require(res, res.data["failed"] == len(res.data["failures"]),
            "mixed failure failed count must equal failures length")
    failures_text = [json.dumps(item, ensure_ascii=False) for item in res.data["failures"]]
    layout_failures = [text for text in failures_text
                       if "visibility_mismatch" in text and "broken_panel" in text]
    restore_failures = [text for text in failures_text if "restore" in text.lower()]
    require(res, len(layout_failures) >= 2,
            "mixed failures must retain visibility_mismatch rows for both captured rows")
    require(res, len(restore_failures) == 1 and "view:report" in restore_failures[0],
            "mixed failures must retain one restore error for view:report")
    require(res, len(res.data["failures"]) == len(layout_failures) + len(restore_failures),
            "failures must contain layout and restore problems only")
    entry = find_error(res, "restore", "report")
    require(res, entry is not None and entry.get("untrusted") is True,
            "mixed failure must keep structured untrusted restore error")
    require(res, res.data["errors_count"] == 1 and res.data["state_trusted"] is False
            and res.data["execution_ok"] is False,
            "mixed errors_count/state_trusted/execution_ok must agree")
    rows = gallery(proof)
    require(res, len(rows) == 2, "mixed run must preserve both captured rows")
    require(res, {row.get("page", {}).get("id") for row in rows} == {"main", "view:report"},
            "mixed rows must preserve main and report observations")
    require(res, all(any(issue.get("code") == "visibility_mismatch"
                         and issue.get("id") == "broken_panel"
                         for issue in row.get("issues", [])) for row in rows),
            "both mixed rows must retain visibility_mismatch broken_panel")
    require(res, (folder / "mixed-restore-calls.txt").is_file()
            and (folder / "mixed-restore-calls.txt").read_text("utf8").count("call") == 1,
            "mixed restore callback must run once")
    manifest = check_manifest(res, proof)
    saved = manifest[0].get("errors") or []
    require(res, len(manifest) == 1 and len(saved) == 1
            and saved[0].get("id") == "view:report" and saved[0].get("phase") == "restore"
            and "mixed restore boom" in saved[0].get("detail", "")
            and saved[0].get("untrusted") is True
            and manifest[0].get("errors_count") == 1
            and manifest[0].get("state_trusted") is False,
            "mixed manifest must retain structured restore error and untrusted state")
    require(res, manifest[0].get("verdict") == "failed" and manifest[0].get("failed") == 3,
            "mixed manifest must retain failed verdict and combined failed count")


@section("hidden_and_unavailable")
def hidden_and_unavailable(r):
    hidden_folder = r.project("policy-hidden", POLICY_HIDDEN_SOURCE)
    hidden_proof = r.proof("policy-hidden")
    hidden = r.cli("policy_hidden_all_pages", "verify", hidden_folder / "main.py", "--pages", "all",
                   "--size", "900x700", "--fresh", "--output", hidden_proof)
    require_summary(hidden, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(hidden, hidden.data.get("failed") == 0, "policy hidden is not a failure")
    require(hidden, ("policy_panel", "hidden") in reason_pairs(hidden.data.get("unverified_reasons")),
            "policy hidden panel reason missing")
    require(hidden, ("collapsed_panel", "hidden") not in reason_pairs(hidden.data.get("unverified_reasons")),
            "collapsed panel covered by visiting drawer in same profile must not stay unverified")
    rows = gallery(hidden_proof)
    main_row = next(row for row in rows if row["page"]["id"] == "main")
    require(hidden, main_row["issues"] == [], "hidden policy/collapse must not be a layout issue")
    require(hidden, main_row["panel_states"]["policy_panel"]["visibility"] == "policy_hidden",
            "policy panel visibility kind changed")
    require(hidden, "visitor" not in str(main_row["panel_states"]), "unexpected page state")

    legacy_proof = r.proof("policy-hidden-legacy")
    legacy = r.cli("policy_hidden_legacy", "verify", hidden_folder / "main.py",
                   "--size", "900x700", "--fresh", "--output", legacy_proof)
    require(legacy, legacy.rc == 0 and legacy.data.get("verdict") == "partial", "legacy verify must stay partial")
    require(legacy, len(legacy.data.get("unverified_reasons") or []) >= 2, "legacy hidden reasons lost")

    unexpected_folder = r.project("unexpected-hidden", UNEXPECTED_HIDDEN_SOURCE, css=UNEXPECTED_HIDDEN_CSS)
    unexpected_proof = r.proof("unexpected-hidden")
    unexpected = r.cli("unexpected_hidden", "verify", unexpected_folder / "main.py", "--pages", "all",
                       "--size", "900x700", "--fresh", "--output", unexpected_proof)
    require_summary(unexpected, verdict="failed", ok=False, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0, failed_min=1)
    require(unexpected, any("visibility_mismatch" in str(item.get("error", "")) and "broken_panel" in str(item.get("error", ""))
                            for item in unexpected.data.get("failures") or []),
            "unexpected hidden must fail with visibility_mismatch")
    require(unexpected, ("broken_panel", "hidden") in reason_pairs(unexpected.data.get("unverified_reasons")),
            "unexpected hidden panel reason missing")
    urows = gallery(unexpected_proof)
    require(unexpected, any(issue.get("code") == "visibility_mismatch" and issue.get("id") == "broken_panel"
                            for row in urows for issue in row.get("issues", [])),
            "raw issues must contain visibility_mismatch broken_panel")
    require(unexpected, all(row["panel_states"].get("normal_panel", {}).get("coverage") == "probed"
                            for row in urows if "normal_panel" in row.get("panel_states", {})),
            "normal panel must still be probed after sibling mismatch")
    check_manifest(unexpected, unexpected_proof)

    mode_folder = r.project("unavailable", UNAVAILABLE_SOURCE)
    listed = r.cli("unavailable_list", "verify", mode_folder / "main.py", "--pages", "list",
                   "--size", "900x700")
    require(listed, listed.rc == 0 and listed.data.get("ok") is True and listed.data.get("listed") is True,
            "list must succeed")
    mode_rows = [row for row in listed.data.get("pages") or [] if row.get("id", "").startswith("mode:")]
    require(listed, len(mode_rows) >= 1 and all(row.get("available") is False for row in mode_rows),
            "non-pure mode pages must be unavailable")
    mode_id = mode_rows[0]["id"]
    require(listed, "no_pure_mode_control" in (mode_rows[0].get("reason") or ""), "unavailable reason missing")

    mode_proof = r.proof("unavailable-all")
    mode_all = r.cli("unavailable_all", "verify", mode_folder / "main.py", "--pages", "all",
                     "--size", "900x700", "--fresh", "--output", mode_proof)
    require_summary(mode_all, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(mode_all, any(item.get("reason") == "unavailable" and item.get("id") == mode_id
                          for item in mode_all.data.get("unvisited_pages") or []),
            "unavailable page must be listed unvisited/unavailable")
    require(mode_all, (mode_id, "unavailable") in reason_pairs(mode_all.data.get("not_covered")),
            "unavailable page must enter not_covered without failure")
    require(mode_all, not (mode_folder / "risky-changed.txt").exists(),
            "unavailable risky mode must not be switched")
    main_rows = gallery(mode_proof)
    require(mode_all, any(row["page"]["id"] == "main" and row["panel_states"].get("normal_panel", {}).get("coverage") == "probed"
                          for row in main_rows), "subsequent normal panel must still be probed")

    selected_proof = r.proof("unavailable-selected")
    selected = r.cli("unavailable_selected", "verify", mode_folder / "main.py", "--pages", mode_id,
                     "--size", "900x700", "--fresh", "--output", selected_proof)
    require_summary(selected, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(selected, (mode_id, "unavailable") in reason_pairs(selected.data.get("not_covered")),
            "selected unavailable page must stay not_covered/unavailable")
    require(selected, selected.data.get("failed") == 0, "unavailable selection must not fail")


@section("appearance_and_scenario")
def appearance_and_scenario(r):
    folder = r.project("appearance", APPEARANCE_SOURCE, css=APPEARANCE_CSS)
    proof = r.proof("appearance-full")
    res = r.cli("appearance_full_matrix", "verify", folder / "main.py", "--pages", "all",
                "--full", "--fresh", "--output", proof, timeout=420)
    require_summary(res, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(res, ("status_panel", "obscured") in reason_pairs(res.data.get("unverified_reasons")),
            "obscured appearance profile must survive summary")
    rows = gallery(proof)
    require(res, len(rows) == 20, "full matrix must render 20 profile rows")
    probed = [row for row in rows if row["panel_states"].get("status_panel", {}).get("coverage") == "probed"]
    obscured = [row for row in rows if ("status_panel", "obscured") in reason_pairs(row.get("unverified_reasons"))]
    require(res, probed and obscured, "both probed and obscured appearance profiles must exist")
    require(res, any(row.get("theme") == "dark" and row.get("language") == "zh-CN" for row in probed),
            "dark zh-CN profile must probe status_panel")
    require(res, any(row.get("theme") == "light" or row.get("language") == "en-US" for row in obscured),
            "light/en-US profile must record obscured status_panel")
    check_manifest(res, proof)

    scenario_folder = r.project("scenario", SCENARIO_SOURCE)
    scenario_proof = r.proof("scenario-pair")
    scenario = r.cli("scenario_pair", "verify", scenario_folder / "main.py", "--pages", "all",
                     "--scenario", "clear", "--scenario", "covered", "--size", "900x700",
                     "--fresh", "--output", scenario_proof)
    require_summary(scenario, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(scenario, len(scenario.data.get("reports") or []) == 2, "two scenario reports expected")
    require(scenario, [row.get("scenario") for row in scenario.data.get("reports") or []] == ["clear", "covered"],
            "scenario order/names changed")
    require(scenario, ("status_panel", "obscured") in reason_pairs(scenario.data.get("unverified_reasons")),
            "obscured scenario reason must survive summary")
    clear_rows = gallery(scenario_proof, 0)
    covered_rows = gallery(scenario_proof, 1)
    require(scenario, clear_rows and clear_rows[0]["panel_states"]["status_panel"]["coverage"] == "probed",
            "clear scenario raw row must be probed")
    require(scenario, covered_rows and ("status_panel", "obscured") in reason_pairs(covered_rows[0].get("unverified_reasons")),
            "covered scenario raw row must be obscured")
    check_manifest(scenario, scenario_proof)

    profile_folder = r.project("appearance-page", APPEARANCE_PAGE_SOURCE, css=APPEARANCE_PAGE_CSS)
    profile_list = r.cli("appearance_profile_list", "verify", profile_folder / "main.py", "--pages", "list",
                         "--full")
    require(profile_list, profile_list.rc == 0 and profile_list.data.get("ok") is True
            and profile_list.data.get("listed") is True, "list --full must succeed")
    light_rows = [row for row in profile_list.data.get("pages") or [] if row.get("label") == "Light B"]
    require(profile_list, len(light_rows) == 1, "profile-only page must be enumerated over all appearance profiles")
    light_id = light_rows[0]["id"]
    profile_proof = r.proof("appearance-profile-page")
    profile_page = r.cli("appearance_profile_select", "verify", profile_folder / "main.py",
                         "--pages", "Light B", "--full", "--fresh", "--output", profile_proof, timeout=420)
    require_summary(profile_page, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(profile_page, page_ids(profile_page.data.get("visited_pages")) == {light_id},
            "profile-only page must be visited across visible appearance profiles")
    require(profile_page, any(item.get("id") == light_id and item.get("reason") == "not_present_in_profile"
                              and "theme=dark" in str(item.get("detail", ""))
                              and "language=zh-CN" in str(item.get("detail", ""))
                              for item in profile_page.data.get("not_covered") or []),
            "dark zh-CN profiles must report not_present_in_profile gap")
    profile_rows = gallery(profile_proof)
    require(profile_page, len(profile_rows) == 15, "appearance-visible profiles must capture selected page")
    require(profile_page, all(row.get("page", {}).get("id") == light_id
                              and row.get("panel_states", {}).get("light_b_panel", {}).get("coverage") == "probed"
                              for row in profile_rows),
            "each captured profile row must probe the profile-only page panel")
    include_any = any(row.get("theme") == "dark" and row.get("language") == "en-US" for row in profile_rows)
    include_light = any(row.get("theme") == "light" for row in profile_rows)
    require(profile_page, include_any and include_light,
            "captured rows must cover both light and en-US profile conditions")
    check_manifest(profile_page, profile_proof)


@section("same_name_cross_scope")
def same_name_cross_scope(r):
    cover_folder = r.project("shared-cover", SHARED_COVER_SOURCE)
    clear_folder = r.project("shared-clear", SHARED_CLEAR_SOURCE)
    cover_proof = r.proof("shared-cover")
    cover = r.cli("shared_cover_pages", "verify", cover_folder / "main.py", "--pages", "all",
                  "--size", "900x700", "--fresh", "--output", cover_proof)
    require_summary(cover, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(cover, ("shared_panel", "obscured") in reason_pairs(cover.data.get("unverified_reasons")),
            "shared_panel obscured lost on covered page")
    require(cover, len(cover.data.get("visited_pages") or []) == 2, "both tab pages must be visited")

    clear_proof = r.proof("shared-clear")
    clear = r.cli("shared_clear_modes", "verify", clear_folder / "main.py", "--pages", "all",
                  "--size", "900x700", "--fresh", "--output", clear_proof)
    require_summary(clear, verdict="passed", ok=True, execution_ok=True, state_trusted=True,
                    coverage="complete", complete=True, errors_count=0)
    require(clear, any(row.get("kind") == "mode" for row in clear.data.get("visited_pages") or []),
            "same-name panel project must visit mode pages")
    check_manifest(clear, clear_proof)

    app_one = r.cli("shared_instance_cover_start", "run", cover_folder / "main.py", "--hidden")
    require(app_one, app_one.rc == 0 and isinstance(app_one.data, dict) and app_one.data.get("app"),
            "covered instance failed to start")
    app_two = r.cli("shared_instance_clear_start", "run", clear_folder / "main.py", "--hidden")
    require(app_two, app_two.rc == 0 and isinstance(app_two.data, dict) and app_two.data.get("app"),
            "clear instance failed to start")
    try:
        check_one = r.cli("shared_instance_cover_check", "ui", "check", "--app", app_one.data["app"],
                          "--size", "900x700")
        check_two = r.cli("shared_instance_clear_check", "ui", "check", "--app", app_two.data["app"],
                          "--size", "900x700")
        require(check_one, check_one.rc == 0 and check_one.data.get("ok") is True,
                "covered instance check CLI failed")
        require(check_one, ("shared_panel", "obscured") in reason_pairs(check_one.data.get("unverified_reasons")),
                "covered instance must report shared_panel obscured")
        require(check_two, check_two.rc == 0 and check_two.data.get("ok") is True,
                "clear instance check CLI failed")
        require(check_two, check_two.data.get("unverified") == [] and
                check_two.data.get("unverified_reasons") == [], "clear instance must be fully probed")
    finally:
        for state in (app_one, app_two):
            if state.data and state.data.get("app"):
                r.cli("shared_instance_stop_" + state.data["app"][:8], "stop", "--app", state.data["app"])


@section("size_specific_pages")
def size_specific_pages(r):
    folder = r.project("wide-tabs", WIDE_TABS_SOURCE, css=WIDE_TABS_CSS)
    listed_narrow = r.cli("wide_tabs_list_narrow", "verify", folder / "main.py", "--pages", "list",
                          "--size", "960x540")
    require(listed_narrow, listed_narrow.rc == 0 and listed_narrow.data.get("listed") is True,
            "narrow list failed")
    require(listed_narrow, all(row.get("label") != "Wide B" for row in listed_narrow.data.get("pages") or []),
            "Wide B must not be present at narrow size")
    listed_wide = r.cli("wide_tabs_list_wide", "verify", folder / "main.py", "--pages", "list",
                        "--size", "1280x720")
    require(listed_wide, listed_wide.rc == 0 and listed_wide.data.get("listed") is True, "wide list failed")
    wide_rows = [row for row in listed_wide.data.get("pages") or [] if row.get("label") == "Wide B"]
    require(listed_wide, len(wide_rows) == 1, "Wide B must be listed at wide size")
    wide_id = wide_rows[0]["id"]

    listed_union = r.cli("wide_tabs_list_union", "verify", folder / "main.py", "--pages", "list",
                         "--sizes", "960x540,1280x720")
    require(listed_union, listed_union.rc == 0 and listed_union.data.get("ok") is True
            and listed_union.data.get("listed") is True, "list across --sizes must succeed")
    require(listed_union, wide_id in {row.get("id") for row in listed_union.data.get("pages") or []},
            "list across profiles must include only-wide page")

    for label, sizes in (("wide_page_narrow_wide", "960x540,1280x720"),
                         ("wide_page_wide_narrow", "1280x720,960x540")):
        proof = r.proof(label)
        selected = r.cli(label, "verify", folder / "main.py", "--pages", "Wide B",
                         "--sizes", sizes, "--fresh", "--output", proof)
        require_summary(selected, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                        coverage="partial", complete=False, errors_count=0)
        require(selected, page_ids(selected.data.get("visited_pages")) == {wide_id},
                "selected wide-only page must be visited")
        require(selected, any(item.get("id") == wide_id and item.get("reason") == "not_present_in_profile"
                              for item in selected.data.get("not_covered") or []),
                "missing narrow profile must be not_present_in_profile in not_covered")
        require(selected, any(item.get("id") == wide_id and item.get("reason") == "not_present_in_profile"
                              and "960x540" in str(item.get("detail", ""))
                              for item in selected.data.get("unvisited_pages") or []),
                "unvisited_pages must name the narrow profile and reason")
        rows = gallery(proof)
        require(selected, len(rows) == 1 and rows[0]["size"] == [1280, 720], "only wide profile captures selected page")
        require(selected, rows[0]["panel_states"]["wide_b_panel"]["coverage"] == "probed",
                "wide-only page panel must be probed")
        check_manifest(selected, proof)

    all_proof = r.proof("wide-tabs-all")
    all_res = r.cli("wide_tabs_all_sizes", "verify", folder / "main.py", "--pages", "all",
                    "--sizes", "960x540,1280x720", "--fresh", "--output", all_proof)
    require_summary(all_res, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(all_res, wide_id in page_ids(all_res.data.get("visited_pages")),
            "all-pages across sizes must visit wide-only page")
    require(all_res, any(item.get("id") == wide_id and item.get("reason") == "not_present_in_profile"
                         for item in all_res.data.get("not_covered") or []),
            "all-pages across sizes must report cross-size not_present_in_profile gap")
    require(all_res, ("wide_a_panel", "hidden") in reason_pairs(all_res.data.get("unverified_reasons")),
            "narrow profile hidden panel must survive summary")
    require(all_res, all_res.data.get("failed") == 0, "cross-size absent page is not a failure")
    check_manifest(all_res, all_proof)

    wide_only_proof = r.proof("wide-tabs-wide-only")
    wide_only = r.cli("wide_tabs_wide_only", "verify", folder / "main.py", "--pages", "all",
                      "--size", "1280x720", "--fresh", "--output", wide_only_proof)
    require_summary(wide_only, verdict="passed", ok=True, execution_ok=True, state_trusted=True,
                    coverage="complete", complete=True, errors_count=0)
    require(wide_only, wide_id in page_ids(wide_only.data.get("visited_pages")),
            "wide-only run must visit Wide B")
    require(wide_only, wide_only.data.get("not_covered") == [], "wide-only run has no page gap")


@section("declared_nested_discovery")
def declared_nested_discovery(r):
    folder = r.project("nested", NESTED_SOURCE, config=NESTED_CONFIG)
    listed = r.cli("nested_list", "verify", folder / "main.py", "--pages", "list",
                   "--size", "1100x700")
    require(listed, listed.rc == 0 and listed.data.get("ok") is True
            and listed.data.get("listed") is True and listed.data.get("errors_count") == 0,
            "nested list must succeed")
    rows = listed.data.get("pages") or []
    workspace_rows = [row for row in rows if row.get("id") == "view:workspace"]
    require(listed, len(workspace_rows) == 1, "declared parent page must be listed")
    require(listed, workspace_rows[0].get("nested_discovery") == "on_visit",
            "declared list row must mark nested_discovery=on_visit")
    require(listed, all(row.get("nested_discovery") != "on_visit" for row in rows
                        if row.get("id") != "view:workspace"),
            "non-declared list rows must not claim nested on-visit discovery")
    require(listed, all(row.get("label") != "Inner B" for row in rows),
            "nested page inside closed declared route must not be pre-listed")
    require(listed, not (folder / "workspace-open.txt").exists(),
            "list must not enter declared parent route")

    unknown = r.cli("nested_unknown_label", "verify", folder / "main.py", "--pages", "Inner B",
                    "--size", "1100x700")
    require(unknown, unknown.rc != 0, "unknown nested label must fail")
    text = (unknown.stdout_text + "\n" + unknown.stderr_text).lower()
    require(unknown, "inner b" in text and "workspace" in text and "--pages all" in text,
            "unknown nested label error must name label and parent and suggest --pages all")
    require(unknown, ("nested" in text or "dynamic" in text or "declared" in text)
            and "parent" in text,
            "unknown nested label error must explain parent/nested route guidance")
    require(unknown, unknown.data is None or (unknown.data.get("ok") is False
                                              and unknown.data.get("verdict") == "failed"),
            "unknown nested label must not report success")
    require(unknown, not (folder / "workspace-open.txt").exists(),
            "failed nested label resolution must not execute declared parent route")

    parent_proof = r.proof("nested-parent")
    parent = r.cli("nested_select_parent", "verify", folder / "main.py", "--pages", "workspace",
                   "--size", "1100x700", "--fresh", "--output", parent_proof)
    require_summary(parent, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    parent_pages = {item.get("id"): item for item in parent.data.get("visited_pages") or []}
    require(parent, "view:workspace" in parent_pages, "declared parent must be visited")
    nested_visited = [item for item in (parent.data.get("visited_pages") or [])
                      if item.get("id", "").startswith("tab:") and item.get("parent") == "view:workspace"]
    require(parent, len(nested_visited) == 1, "selected parent must discover and visit nested tab page")
    nested_id = nested_visited[0]["id"]
    parent_rows = gallery(parent_proof)
    nested_rows = [row for row in parent_rows if row.get("page", {}).get("id") == nested_id]
    require(parent, len(nested_rows) == 1
            and nested_rows[0]["page"].get("parent") == "view:workspace"
            and nested_rows[0]["page"].get("label") == "Inner B"
            and nested_rows[0]["panel_states"].get("inner_b_panel", {}).get("coverage") == "probed",
            "nested page capture must probe inner_b_panel")
    require(parent, (folder / "workspace-open.txt").exists()
            and (folder / "workspace-open.txt").read_text("utf8") == "opened",
            "selected parent must execute enter once")
    require(parent, "view:workspace" in page_ids(parent.data.get("visited_pages"))
            and all(item.get("reason") == "not_selected" for item in parent.data.get("unvisited_pages") or []),
            "selected parent leaves main not_selected")
    require(parent, "inner_b_panel" not in (parent.data.get("unverified") or []),
            "nested probed panel must not remain unverified")
    check_manifest(parent, parent_proof)

    all_proof = r.proof("nested-all")
    all_res = r.cli("nested_all", "verify", folder / "main.py", "--pages", "all",
                    "--size", "1100x700", "--fresh", "--output", all_proof)
    require_summary(all_res, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(all_res, {item.get("id") for item in all_res.data.get("visited_pages") or []}
            == {"main", "view:workspace", nested_id},
            "--pages all must visit root, declared parent and nested page")
    all_rows = gallery(all_proof)
    require(all_res, any(row.get("page", {}).get("id") == nested_id
                         and row["panel_states"].get("inner_b_panel", {}).get("coverage") == "probed"
                         for row in all_rows),
            "--pages all must capture nested page panel")
    # Only the declared view exposed the inner workspace. It cannot certify the hidden root.
    require(all_res, all_res.data["unverified"] == ["inner_a_panel"]
            and reason_pairs(all_res.data["not_covered"]) == {("inner_b_panel", "inactive_tab")},
            "preserve root gaps independently of the nested page probes")
    check_manifest(all_res, all_proof)


@section("reuse_evidence")
def reuse_evidence(r):
    # Mixed views retain hidden controls on other pages, so only re-read their evidence.
    mixed = r.project("reuse-mixed", STABLE_SOURCE, config=STABLE_DETERMINISTIC_CONFIG)
    for flag in ("--fresh", "--reuse"):
        proof = r.proof("reuse-mixed-" + flag[2:])
        run = r.cli("mixed_" + flag[2:], "verify", mixed / "main.py", "--pages", "all",
                    "--sizes", "900x620,1000x650", flag, "--output", proof)
        require(run, run.data["verdict"] == "partial" and not run.data["reused"]
                and set(run.data["unverified"]) == {"report_panel", "notes_panel"},
                "partial multi-view evidence must not become a cache hit")
        read = r.cli("read_" + flag[2:], "verify", mixed / "main.py", "--evidence", proof)
        require(read, read.data["verdict"] == "partial" and read.data["not_covered"] == run.data["not_covered"],
                "declared view gaps must survive evidence replay")

    # Exercise the successful cache path separately with a fully traversable mode switch.
    folder = r.project("reuse-stable", SHARED_CLEAR_SOURCE, config="[verification]\ndeterministic = true\n")
    proof_fresh = r.proof("reuse-fresh")
    fresh = r.cli("reuse_fresh", "verify", folder / "main.py", "--pages", "all",
                  "--sizes", "900x620,1000x650", "--fresh", "--output", proof_fresh)
    require_summary(fresh, verdict="passed", ok=True, execution_ok=True, state_trusted=True,
                    coverage="complete", complete=True, errors_count=0)
    require(fresh, fresh.data.get("executed") == 1 and fresh.data.get("reused") is False,
            "fresh run must execute")
    fresh_ids = page_ids(fresh.data.get("visited_pages"))
    require(fresh, fresh_ids and fresh.data.get("unvisited_pages") == [] and fresh.data.get("not_covered") == [],
            "fresh traversal must cover all pages")

    proof_hit = r.proof("reuse-hit")
    hit = r.cli("reuse_hit", "verify", folder / "main.py", "--pages", "all",
                "--sizes", "900x620,1000x650", "--reuse", "--output", proof_hit)
    require_summary(hit, verdict="passed", ok=True, execution_ok=True, state_trusted=True,
                    coverage="complete", complete=True, errors_count=0)
    require(hit, hit.data.get("executed") == 0 and hit.data.get("reused") is True
            and hit.data.get("reused_reports", 0) >= 1, "second --reuse run must use cache")
    require(hit, page_ids(hit.data.get("visited_pages")) == fresh_ids,
            "reuse must retain page scope")
    check_manifest(hit, proof_hit)

    evidence = r.cli("reuse_evidence", "verify", folder / "main.py", "--evidence", proof_hit)
    require_summary(evidence, verdict="passed", ok=True, execution_ok=True, state_trusted=True,
                    coverage="complete", complete=True, errors_count=0)
    require(evidence, page_ids(evidence.data.get("visited_pages")) == fresh_ids,
            "evidence inspection must retain visited pages")
    require(evidence, evidence.data.get("reused") is True, "evidence inspection must report reused")

    evidence_issues = r.cli("reuse_evidence_issues", "verify", folder / "main.py", "--evidence", proof_hit, "--issues")
    require(evidence_issues, evidence_issues.rc == 0 and evidence_issues.data.get("ok") is True
            and evidence_issues.data.get("reports") == [], "passed evidence --issues must stay empty")
    require(evidence_issues, page_ids(evidence_issues.data.get("visited_pages")) == fresh_ids,
            "--issues must retain visited pages")

    proof_fresh2 = r.proof("reuse-fresh-again")
    fresh2 = r.cli("reuse_fresh_again", "verify", folder / "main.py", "--pages", "all",
                   "--sizes", "900x620,1000x650", "--fresh", "--output", proof_fresh2)
    require_summary(fresh2, verdict="passed", ok=True, execution_ok=True, state_trusted=True,
                    coverage="complete", complete=True, errors_count=0)
    require(fresh2, fresh2.data.get("executed") == 1 and fresh2.data.get("reused") is False,
            "--fresh must execute despite cache")
    require(fresh2, page_ids(fresh2.data.get("visited_pages")) == fresh_ids,
            "fresh rerun visited pages differ from reused result")

    partial_folder = r.project("reuse-partial", POLICY_HIDDEN_SOURCE,
                               config="[verification]\ndeterministic = true\n")
    partial1_proof = r.proof("reuse-partial-1")
    partial1 = r.cli("reuse_partial_1", "verify", partial_folder / "main.py", "--pages", "all",
                     "--size", "900x700", "--reuse", "--output", partial1_proof)
    require_summary(partial1, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    partial2_proof = r.proof("reuse-partial-2")
    partial2 = r.cli("reuse_partial_2", "verify", partial_folder / "main.py", "--pages", "all",
                     "--size", "900x700", "--reuse", "--output", partial2_proof)
    require_summary(partial2, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(partial1, partial1.data.get("unverified") == partial2.data.get("unverified"),
            "partial result must stay identical across reuse/rerun")
    require(partial1, reason_pairs(partial1.data.get("unverified_reasons")) ==
            reason_pairs(partial2.data.get("unverified_reasons")),
            "partial reasons must stay identical across reuse/rerun")
    partial_evidence = r.cli("reuse_partial_evidence", "verify", partial_folder / "main.py",
                             "--evidence", partial2_proof)
    require_summary(partial_evidence, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(partial_evidence, partial_evidence.data.get("unverified") == partial1.data.get("unverified"),
            "partial evidence must keep unverified")


@section("selection_modes")
def selection_modes(r):
    folder = r.project("select", STABLE_SOURCE, config=STABLE_CONFIG)
    listed = r.cli("select_list", "verify", folder / "main.py", "--pages", "list", "--size", "900x620")
    require(listed, listed.rc == 0 and listed.data.get("ok") is True and listed.data.get("listed") is True,
            "page list failed")
    pages = listed.data.get("pages") or []
    require(listed, listed.data.get("count") == len(pages), "list count mismatch")
    ids = {row.get("id") for row in pages}
    require(listed, {"main", "drawer:notes", "view:report"} <= ids, "list misses main/drawer/declared page")
    b_row = next((row for row in pages if row.get("label") == "B"), None)
    require(listed, b_row is not None, "list misses tab B")
    b_id = b_row["id"]

    single_proof = r.proof("select-single-B")
    single = r.cli("select_single_B", "verify", folder / "main.py", "--pages", "B",
                   "--size", "900x620", "--fresh", "--output", single_proof)
    require_summary(single, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(single, page_ids(single.data.get("visited_pages")) == {b_id}, "single page must visit only B")
    require(single, single.data["reports"][0]["pages"] == 1, "single page capture count mismatch")
    require(single, all(item.get("reason") == "not_selected" for item in single.data.get("unvisited_pages") or []),
            "other pages must be unselected, not failed")
    require(single, not (folder / "business-clicked.txt").exists(), "business button must not be clicked")

    report_proof = r.proof("select-declared-report")
    declared = r.cli("select_declared_report", "verify", folder / "main.py", "--pages", "view:report",
                     "--size", "900x620", "--fresh", "--output", report_proof)
    require_summary(declared, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(declared, page_ids(declared.data.get("visited_pages")) == {"view:report"},
            "declared page selection must visit only report")
    require(declared, not (folder / "business-clicked.txt").exists(), "declared navigation must not click business")

    multi_proof = r.proof("select-multi-B-report")
    multi = r.cli("select_multi", "verify", folder / "main.py", "--pages", "B,view:report",
                  "--size", "900x620", "--fresh", "--output", multi_proof)
    require_summary(multi, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(multi, page_ids(multi.data.get("visited_pages")) == {b_id, "view:report"},
            "multi selection visited mismatch")
    require(multi, multi.data["reports"][0]["pages"] == 2, "multi selection pages count mismatch")
    require(multi, not (folder / "business-clicked.txt").exists(), "multi selection must not click business")

    all_proof = r.proof("select-all")
    all_res = r.cli("select_all", "verify", folder / "main.py", "--pages", "all",
                    "--size", "900x620", "--fresh", "--output", all_proof)
    require_summary(all_res, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    expected = {"main", b_id, "drawer:notes", "view:report"}
    require(all_res, page_ids(all_res.data.get("visited_pages")) == expected,
            "all-pages visited set mismatch")
    require(all_res, all_res.data["unvisited_pages"] == []
            and set(all_res.data["unverified"]) == {"notes_panel", "report_panel"}
            and reason_pairs(all_res.data["not_covered"]) == {("b_panel","inactive_tab"), (b_id[4:],"inactive_tab")}
            and all("view:report" in gap["detail"] for gap in all_res.data["not_covered"]),
            "main tab B must not satisfy tab B inside the report view")
    require(all_res, not (folder / "business-clicked.txt").exists(), "all-pages must not click business")
    check_manifest(all_res, all_proof)

    alias_proof = r.proof("select-all-alias")
    alias = r.cli("select_all_alias", "verify", folder / "main.py", "--all-pages",
                  "--size", "900x620", "--fresh", "--output", alias_proof)
    require_summary(alias, verdict="partial", ok=True, execution_ok=True, state_trusted=True,
                    coverage="partial", complete=False, errors_count=0)
    require(alias, alias.data["not_covered"] == all_res.data["not_covered"], "alias must preserve gaps")
    require(alias, page_ids(alias.data.get("visited_pages")) == expected, "--all-pages alias visited mismatch")

    for case, args, fragment in (
        ("select_unknown", ("--pages", "does-not-exist"), "Unknown verification page"),
        ("select_mix_all", ("--pages", "all,B"), "all alone"),
        ("select_conflict", ("--all-pages", "--pages", "B"), "Choose --pages or --all-pages"),
    ):
        result = r.cli(case, "verify", folder / "main.py", *args, "--size", "900x620")
        require(result, result.rc != 0, case + " must fail")
        combined = (result.stdout_text + "\n" + result.stderr_text).lower()
        require(result, fragment.lower() in combined, case + " error must mention " + fragment)
        require(result, result.data is None or (result.data.get("ok") is False
                                                and result.data.get("verdict") == "failed"),
                case + " must not report success")

    unselected = r.project("unselected", UNSELECTED_SOURCE, config=UNSELECTED_CONFIG)
    side_files = ("enter-side.txt", "restore-side.txt", "fail-enter.txt", "business-clicked.txt")
    unselected_list = r.cli("unselected_list", "verify", unselected / "main.py", "--pages", "list",
                            "--size", "900x700")
    require(unselected_list, unselected_list.rc == 0 and unselected_list.data.get("ok") is True
            and unselected_list.data.get("listed") is True
            and unselected_list.data.get("errors_count") == 0,
            "list on declared side-effect project must succeed without errors")
    require(unselected_list, not any((unselected / name).exists() for name in side_files),
            "list must not execute declared or business callbacks")

    unselected_proof = r.proof("unselected-main")
    unselected_main = r.cli("unselected_main", "verify", unselected / "main.py", "--pages", "main",
                            "--size", "900x700", "--fresh", "--output", unselected_proof)
    require_summary(unselected_main, verdict="partial", ok=True, execution_ok=True,
                    state_trusted=True, coverage="partial", complete=False, errors_count=0)
    require(unselected_main, page_ids(unselected_main.data.get("visited_pages")) == {"main"},
            "explicit main selection must visit only main")
    require(unselected_main, unselected_main.data.get("failed") == 0
            and unselected_main.data.get("errors") == [],
            "unselected declared failures must not leak into main selection")
    require(unselected_main, all(item.get("reason") == "not_selected"
                                 for item in unselected_main.data.get("unvisited_pages") or []),
            "unselected declared pages must be not_selected")
    require(unselected_main, ("view:side", "not_selected") in reason_pairs(unselected_main.data.get("not_covered"))
            and ("view:boom", "not_selected") in reason_pairs(unselected_main.data.get("not_covered")),
            "unselected declared pages must enter not_covered/not_selected")
    main_rows = gallery(unselected_proof)
    require(unselected_main, len(main_rows) == 1
            and main_rows[0].get("page", {}).get("id") == "main"
            and main_rows[0].get("panel_states", {}).get("main_panel", {}).get("coverage") == "probed",
            "explicit main selection must only capture main")
    require(unselected_main, not any((unselected / name).exists() for name in side_files),
            "explicit main selection must not execute unselected enter/restore/business callbacks")
    check_manifest(unselected_main, unselected_proof)


def main():
    args = parse_args()
    runner = Runner(args.kit, args.label)
    only = {part.strip() for part in args.only.split(",") if part.strip()}
    expected = len([s for s in SECTIONS if not only or s[0] in only])
    failures = []
    runner.log("kit=" + str(runner.kit) + " exe_sha256=" + sha256_file(runner.exe) + " label=" + args.label)
    try:
        for name, function in SECTIONS:
            if only and name not in only:
                continue
            runner.log("=== section " + name + " ===")
            try:
                function(runner)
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
            runner.log("FAILED sections=" + ",".join(item["section"] for item in failures))
        else:
            runner.log("ALL R5 SECTIONS PASSED")
    finally:
        runner.write_summary(dict(failures=failures,
                                  passed=not failures and len(runner.section_state) == expected,
                                  complete=not failures))
        runner.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
