"""Round 5 verification reliability: relative assertions, structured witness reasons, hardware coverage and isolated copies."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sdk"))

from runtime_ops import interaction
from verification import evidence as evidence_mod
from verification import result as result_mod


class FakeApp:
    def __init__(self):
        self.advanced = []

    def advance(self, ms):
        self.advanced.append(ms)


def make_state():
    return {
        "count": {"value": 0},
        "text": {"value": "idle"},
        "other": {"value": "same"},
        "flag": {"value": True},
        "blob": {"value": "x" * 5000},
        "rows": [{"key": i, "value": "y" * 80} for i in range(80)],
    }


def make_dispatch(state):
    def dispatch(cmd, **kwargs):
        if cmd.get("op") == "ui" and cmd.get("action") == "click" and cmd.get("target") == "add":
            state["count"]["value"] += 2
            state["text"]["value"] = "changed"
            state["flag"]["value"] = False
        return {"ok": True}
    return dispatch


def run_steps(app, state, name, steps):
    pending = list(enumerate(steps, 1))
    dispatch = make_dispatch(state)
    receipts = []
    while pending:
        receipt = interaction._run_exercise_step(name, True, pending, dispatch, app, lambda: state, {})
        if receipt.get("done"):
            break
        receipts.append(receipt)
    return receipts


def failure(app, state, name, steps):
    try:
        run_steps(app, state, name, steps)
    except Exception as error:
        return str(error)
    raise AssertionError(("expected exercise failure", name, steps))


def pure_checks():
    previous = os.environ.get("CORIG_HIDDEN")
    os.environ["CORIG_HIDDEN"] = "1"
    try:
        app, state = FakeApp(), make_state()
        receipts = run_steps(app, state, "relative", [
            ("remember", "count.value", "count0"),
            ("remember", "text.value", "text0"),
            ("remember", "other.value", "other0"),
            ("click", "add"),
            ("delta", "count.value", "count0", 2),
            ("same", "other.value", "other0"),
            ("changed", "text.value", "text0"),
            ("state", "count.value", 2),
            ("advance", 5),
        ])
        assert [row["action"] for row in receipts] == [
            "remember", "remember", "remember", "click", "delta", "same", "changed", "state", "advance"
        ], receipts
        assert app.advanced == [5], app.advanced

        app, state = FakeApp(), make_state()
        assert "Unknown state path" in failure(app, state, "x", [("remember", "missing.value", "x")])
        assert "nonempty string alias" in failure(app, state, "x", [("remember", "count.value", "")])
        assert "nonempty string alias" in failure(app, state, "x", [("remember", "count.value", 7)])
        assert "finite number" in failure(app, state, "x", [
            ("remember", "count.value", "n"), ("delta", "count.value", "n", True)
        ])
        assert "finite number" in failure(app, state, "x", [
            ("remember", "count.value", "n"), ("delta", "count.value", "n", "2")
        ])
        assert "not bool" in failure(app, state, "x", [
            ("remember", "flag.value", "f"), ("delta", "flag.value", "f", 1)
        ])
        for bad_number in (float("nan"), float("inf"), float("-inf")):
            assert "finite number" in failure(app, state, "x", [
                ("remember", "count.value", "n"), ("delta", "count.value", "n", bad_number)
            ])
        float_state = {"ratio": {"value": 0.1}}
        float_app = FakeApp()
        run_steps(float_app, float_state, "float", [("remember", "ratio.value", "r")])
        float_state["ratio"]["value"] = 0.3
        run_steps(float_app, float_state, "float", [("delta", "ratio.value", "r", 0.2)])
        float_state["ratio"]["value"] = 0.300001
        assert "delta from alias" in failure(float_app, float_state, "float", [("delta", "ratio.value", "r", 0.2)])
        assert "finite number" in failure(app, state, "x", [
            ("remember", "text.value", "t"), ("delta", "text.value", "t", 1)
        ])
        assert "Unknown alias" in failure(app, state, "x", [("delta", "count.value", "missing", 1)])
        assert "Unknown state path" in failure(app, state, "x", [
            ("remember", "count.value", "n"), ("delta", "missing.value", "n", 1)
        ])
        assert "delta from alias" in failure(app, state, "x", [
            ("remember", "count.value", "n"), ("delta", "count.value", "n", 1)
        ])
        assert "nonempty string alias" in failure(app, state, "x", [("same", "text.value", None)])
        assert "same <state> <alias>" in failure(app, state, "x", [("same", "text.value")])
        assert "expected change" in failure(app, state, "x", [
            ("remember", "other.value", "o"), ("changed", "other.value", "o")
        ])
        message = failure(app, state, "small", [("state", "text.value", "wrong")])
        assert "text.value expected 'wrong', got 'idle'" in message, message
        big = failure(app, state, "big", [("state", "blob.value", "short")])
        assert "chars truncated" in big and "read full state at 'blob.value'" in big, big
        assert len(big) < 1200 and "x" * 1000 not in big, len(big)
        rows = failure(app, state, "rows", [("state", "rows", [])])
        assert "chars truncated" in rows and "read full state at 'rows'" in rows, rows[:500]
        delta_big = failure(app, state, "blob", [
            ("remember", "blob.value", "b"), ("delta", "blob.value", "b", 1)
        ])
        assert "value truncated" in delta_big and len(delta_big) < 1200, len(delta_big)
        # Baselines are scoped to the current exercise name.
        os.environ["CORIG_HIDDEN"] = "1"
        run_steps(app, state, "scope_a", [("remember", "count.value", "n")])
        assert "Unknown alias" in failure(app, state, "scope_b", [("delta", "count.value", "n", 0)])

        complete = {
            "verdict": "passed", "pages": 2, "output": "proof",
            "steps": [
                {"step": 1, "action": "remember", "target": "count.value"},
                {"step": 2, "action": "click", "target": "go"},
                {"step": 3, "action": "delta", "target": "count.value"},
                {"step": 4, "action": "same", "target": "other.value"},
                {"step": 5, "action": "changed", "target": "text.value"},
                {"step": 6, "action": "file", "target": "out.txt"},
            ],
        }
        layers = result_mod.coverage(complete)
        assert layers == {
            "static": "verified", "business": "asserted", "interaction": "executed",
            "layout": "inspected", "visual": "captured", "data": "asserted",
            "delivery": "not_applicable", "hardware": "uncovered",
        }, layers
        assert complete["asserted"] == [3, 4, 5, 6], complete["asserted"]
        remember_only = {"verdict": "passed", "pages": 1, "output": "proof",
                         "steps": [{"step": 1, "action": "remember", "target": "count.value"}]}
        layers = result_mod.coverage(remember_only)
        assert layers["business"] == "uncovered" and layers["interaction"] == "uncovered", layers
        assert layers["hardware"] == "uncovered" and layers["delivery"] == "not_applicable", layers
        failed = {"verdict": "failed", "stage": "render", "pages": 0, "steps": []}
        layers = result_mod.coverage(failed)
        assert layers["visual"] == "failed" and layers["hardware"] == "uncovered", layers
        assert evidence_mod.LAYERS[-1] == "hardware", evidence_mod.LAYERS

        reasons = [{"panel": "chart", "reason": "offscreen_or_scrolled", "detail": "no visible area"}]
        results = [
            {"size": [800, 600], "issues": [], "warnings": [],
             "unverified": ["chart"], "unverified_reasons": reasons},
            {"size": [960, 540], "issues": [], "warnings": [],
             "unverified": ["chart"], "unverified_reasons": reasons},
        ]
        summary = result_mod.render_result(results, [], None)
        assert summary["verdict"] == "partial" and summary["unverified"] == ["chart"], summary
        assert summary["unverified_reasons"] == reasons, summary
        assert "advice" not in summary and "usability" not in summary, summary

        good = dict(context_sha256="ctx", verdict="passed", pages=0, steps=[],
                    unverified=["chart"], unverified_reasons=reasons)
        assert evidence_mod.validate_row(Path("."), 0, good, "ctx") is good
        legacy = dict(context_sha256="ctx", verdict="passed", pages=0, steps=[])
        assert evidence_mod.validate_row(Path("."), 0, legacy, "ctx") is legacy
        for bad in (
            [{"panel": "chart", "reason": "offscreen_or_scrolled"}],
            [{"panel": "other", "reason": "offscreen_or_scrolled", "detail": "x"}],
            [{"panel": "chart", "reason": "", "detail": "x"}],
        ):
            row = dict(good, unverified_reasons=bad)
            try:
                evidence_mod.validate_row(Path("."), 0, row, "ctx")
            except ValueError:
                pass
            else:
                raise AssertionError(("invalid reasons accepted", bad))
    finally:
        if previous is None:
            os.environ.pop("CORIG_HIDDEN", None)
        else:
            os.environ["CORIG_HIDDEN"] = previous


pure_checks()
if len(sys.argv) < 2:
    print("Round 5 pure Python verification checks passed")
    raise SystemExit(0)

from evidence import workspace  # noqa: E402

out = workspace()
kit = Path(sys.argv[1]).resolve(strict=True)
exe = kit if kit.is_file() else kit / "corig.exe"
base_env = dict(os.environ, LOCALAPPDATA=str(out / "profile"), USERPROFILE=str(out / "user"),
                CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name)


def cli(*args, failed=False, env=None):
    result = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env or base_env,
                            capture_output=True, timeout=180)
    assert bool(result.returncode) == failed, (
        args, result.returncode, result.stderr.decode("utf8", "replace")[-1600:],
        result.stdout.decode("utf8", "replace")[:800])
    return json.loads(result.stdout)


def project(name, source):
    folder = out / name
    folder.mkdir()
    (folder / "main.py").write_text(source, "utf8")
    return folder


# Relative assertions, explicit reuse only, strict failures and bounded error text.
relative = project("relative", '''from pathlib import Path
from corig import App, ui

app = App("Relative", theme_switch=False)
count = ui.number("Count", name="count", value=0, min=0, max=100)
text = ui.value("Text", name="text", value="idle")
other = ui.value("Other", name="other", value="same")
go = ui.button("Go", name="go")


class Big:
    def state(self):
        return {"value": "x" * 4000}


app.add("big", Big())


@go.on_click
def run():
    count.set_state(2)
    text.set_state("changed")
    Path(__file__).with_name("out.txt").write_text("done", "utf8")


app.show(ui.column(count, text, other, go))
app.exercise("relative",
    ("remember", "count.value", "count0"),
    ("remember", "text.value", "text0"),
    ("remember", "other.value", "other0"),
    ("click", "go"),
    ("delta", "count.value", "count0", 2),
    ("same", "other.value", "other0"),
    ("changed", "text.value", "text0"),
    ("state", "count.value", 2),
    ("file", "out.txt", "done"))
app.exercise("bad_bool", ("remember", "count.value", "n"), ("delta", "count.value", "n", True))
app.exercise("bad_alias", ("delta", "count.value", "missing", 1))
app.exercise("bad_path", ("remember", "missing.value", "n"))
app.exercise("big_error", ("remember", "big.value", "b"), ("state", "big.value", "short"))
app.exercise("small_error", ("state", "text.value", "wrong"))
app.run()
''')
proof = cli("verify", relative / "main.py", "--exercise", "relative", "--output", out / "relative-proof")
assert proof["ok"] and proof["verdict"] == "passed", proof
row = proof["reports"][0]
assert row["steps"] and [step["action"] for step in row["steps"]] == [
    "remember", "remember", "remember", "click", "delta", "same", "changed", "state", "file"
], row["steps"]
assert row["layers"]["business"] == "asserted" and row["layers"]["interaction"] == "executed", row["layers"]
assert row["layers"]["data"] == "asserted" and row["layers"]["hardware"] == "uncovered", row["layers"]
assert row["asserted"] == [5, 6, 7, 8, 9], row["asserted"]
rerun = cli("verify", relative / "main.py", "--exercise", "relative", "--output", out / "relative-proof2")
assert rerun["executed"] == 1 and not rerun["reused"], rerun
reused_first = cli("verify", relative / "main.py", "--exercise", "relative", "--reuse", "--output", out / "relative-reuse1")
reused_second = cli("verify", relative / "main.py", "--exercise", "relative", "--reuse", "--output", out / "relative-reuse2")
assert reused_first["executed"] == 1 and reused_second["reused"] and reused_second["executed"] == 0, (reused_first, reused_second)

for name, expected in (
    ("bad_bool", "finite number"),
    ("bad_alias", "Unknown alias"),
    ("bad_path", "Unknown state path"),
    ("big_error", "chars truncated"),
    ("small_error", "text.value expected 'wrong', got 'idle'"),
):
    result = cli("verify", relative / "main.py", "--exercise", name, "--output", out / ("fail-" + name), failed=True)
    bad = result["reports"][0]
    assert not result["ok"] and result["verdict"] == "failed" and bad["stage"] == "business", (name, bad)
    assert bad["layers"]["business"] == "failed" and bad["layers"]["hardware"] == "uncovered", (name, bad["layers"])
    message = bad["examples"][0]["error"]
    assert expected in message, (name, message)
    if name == "big_error":
        assert "read full state" in message and len(message) < 1200 and "x" * 1000 not in message, message
    if name == "small_error":
        assert len(message) < 500, message

# Structured witness reasons and visible-intersection probing.
witness = project("witness", '''from corig import App, ui

app = App("Witness", theme_switch=False)
partial = ui.custom(name="partial", height=220, html='<button data-corig-id="ok">OK</button>')
veiled = ui.custom(name="veiled", height=70, html='<button data-corig-id="ghost" style="display:none">G</button><button data-corig-id="veil" style="visibility:hidden">V</button>')
empty = ui.custom(name="empty", height=50, html="<output>No controls</output>")
offscreen = ui.custom(name="offscreen", height=160, html='<button data-corig-id="ok">OK</button>')
hidden_panel = ui.custom(name="hidden_panel", height=60, visible=False, html='<button data-corig-id="ok">OK</button>')
collapsed = ui.custom(name="collapsed", height=60, html='<button data-corig-id="ok">OK</button>')
app.show(ui.column(
    ui.scroll(partial, height=100),
    veiled,
    empty,
    ui.box(ui.spacer(80), offscreen, height=40, overflow="hidden"),
    hidden_panel,
    ui.drawer("More", collapsed, navigation="more"),
    gap=4))
app.run()
''')
review = cli("verify", witness / "main.py", "--size", "900x600", "--output", out / "witness-proof")
assert review["ok"] and review["verdict"] == "partial", review
page = review["reports"][0]
assert all(not record["issues"] for record in json.loads((out / "witness-proof/0/report.json").read_text("utf8"))), page
assert "partial" not in page["unverified"], page["unverified"]
reasons = {item["panel"]: item for item in page["unverified_reasons"]}
assert set(reasons) == {"veiled", "empty", "offscreen", "hidden_panel", "collapsed"}, reasons
assert reasons["veiled"]["reason"] == "hidden", reasons["veiled"]
assert reasons["empty"]["reason"] == "not_operable", reasons["empty"]
assert reasons["offscreen"]["reason"] == "offscreen_or_scrolled", reasons["offscreen"]
assert reasons["hidden_panel"]["reason"] == "hidden" and "condition" in reasons["hidden_panel"]["detail"], reasons["hidden_panel"]
assert reasons["collapsed"]["reason"] == "hidden" and "collapsed" in reasons["collapsed"]["detail"], reasons["collapsed"]
assert all(set(item) == {"panel", "reason", "detail"} and item["detail"] for item in page["unverified_reasons"]), page["unverified_reasons"]
assert {"veiled", "empty", "offscreen", "hidden_panel", "collapsed"} <= set(page["unverified"]), page["unverified"]
assert {(item["panel"], item["reason"]) for item in page["unverified_reasons"]} == {
    ("veiled", "hidden"), ("empty", "not_operable"), ("offscreen", "offscreen_or_scrolled"),
    ("hidden_panel", "hidden"), ("collapsed", "hidden")
}, page["unverified_reasons"]
assert all(item["reason"] != "panel_error" for item in page["unverified_reasons"]), page["unverified_reasons"]


# Multi-point occlusion: partial/full stack covers are obscured/partial; a normal panel stays verified.
occluded = project("occluded", '''from corig import App, ui

app = App("Occluded", theme_switch=False)
def panel(name):
    return ui.custom(name=name, height=180, html='<button data-corig-id="ok">OK</button>')
app.show(ui.column(
    ui.stack(panel("partial_cover"), ui.box(ui.text_label("Overlay"), height=60, width=200, background="surface")),
    ui.stack(panel("full_cover"), ui.box(ui.text_label("Full overlay"), height=180, background="surface")),
    panel("normal_panel"),
    gap=12))
app.run()
''')
occlusion = cli("verify", occluded / "main.py", "--size", "900x720", "--output", out / "occluded-proof")
assert occlusion["ok"] and occlusion["verdict"] == "partial", occlusion
occlusion_page = occlusion["reports"][0]
assert all(not record["issues"] for record in json.loads((out / "occluded-proof/0/report.json").read_text("utf8"))), occlusion_page
covered = {item["panel"]: item for item in occlusion_page["unverified_reasons"]}
assert set(covered) == {"partial_cover", "full_cover"}, covered
assert covered["partial_cover"]["reason"] == "obscured" and "partially obscured" in covered["partial_cover"]["detail"], covered["partial_cover"]
assert covered["full_cover"]["reason"] == "obscured" and "fully obscured" in covered["full_cover"]["detail"], covered["full_cover"]
assert "normal_panel" not in occlusion_page["unverified"], occlusion_page["unverified"]

broken = project("broken", '''from corig import App, ui
app = App("Broken", theme_switch=False)
app.show(ui.custom(name="broken", height=80, html="<output data-corig-id='x'>Live</output><script>throw Error('alarm')</script>"))
app.run()
''')
failed = cli("verify", broken / "main.py", "--size", "600x300", "--output", out / "broken-proof", failed=True)
assert not failed["ok"] and failed["verdict"] == "failed", failed
bad_page = failed["reports"][0]
assert any(issue["code"] == "panel_error" and issue["id"] == "broken" for example in bad_page["examples"] for issue in example.get("issues", [])), bad_page["examples"]
assert any(reason["panel"] == "broken" and reason["reason"] == "panel_error" for reason in bad_page["unverified_reasons"]), bad_page["unverified_reasons"]

# Chart resize stress: no ResizeObserver loop error and no false chart witness failure.
plot = project("plot", '''from corig import App, ui
app = App("Resize", theme_switch=False, window=ui.window(width=1440, height=900, min_width=820, min_height=480))
history = app.series(["a", "b"])
for i in range(100):
    history.append(i, a=float(i), b=float(100 - i))
app.show(history.view(name="chart", height=660))
app.run()
''')
resized = cli("verify", plot / "main.py", "--responsive", "--fresh", "--output", out / "plot-proof")
assert resized["ok"], resized
plot_report = resized["reports"][0]
assert "chart" not in plot_report["unverified"], plot_report["unverified_reasons"]
report_files = sorted((out / "plot-proof").glob("*/report.json"))
assert report_files, "missing plot report pages"
for report_file in report_files:
    for record in json.loads(report_file.read_text("utf8")):
        assert not any(issue["code"] == "panel_error" for issue in record["issues"]), (report_file, record)
        assert "chart" not in record["unverified"], (report_file, record["unverified_reasons"])
instance = cli("run", plot / "main.py", "--hidden")["app"]
try:
    for size in ("1440x900", "820x480", "1120x540", "1280x720", "960x540", "1440x900"):
        tree = cli("ui", "tree", "--app", instance, "--size", size)
        assert not any(issue["code"] == "panel_error" for issue in tree["issues"]), (size, tree["issues"])
        assert "chart" not in tree["unverified"], (size, tree["unverified_reasons"])
finally:
    cli("stop", "--app", instance)

# Temporary exercise on an isolated copy uses the existing engine; origin bytes stay untouched.
origin = project("origin", '''from pathlib import Path
from corig import App, ui

app = App("Copy", theme_switch=False)
count = ui.number("Count", name="count", value=0, max=100)
inc = ui.button("Inc", name="inc")


@inc.on_click
def run():
    count.set_state(count.value + 1)
    Path(__file__).with_name("note.txt").write_text("tmp", "utf8")


app.show(ui.column(count, inc))
app.run()
''')
def tree_hash(folder):
    return {path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(folder.rglob("*")) if path.is_file()}
before = tree_hash(origin)
copy = out / "work-copy"
shutil.copytree(origin, copy)
copy_entry = copy / "main.py"
copy_source = copy_entry.read_text("utf8").replace("app.run()", '''app.exercise("temporary",
    ("remember", "count.value", "count0"),
    ("click", "inc"),
    ("delta", "count.value", "count0", 1),
    ("file", "note.txt", "tmp"))
app.run()''')
copy_entry.write_text(copy_source, "utf8")
assert tree_hash(origin) == before
copy_env = dict(base_env, CORIG_DATA=str(out / "copy-data"), CORIG_SCOPE="r5-copy-" + out.name)
copied = cli("verify", copy_entry, "--exercise", "temporary", "--output", out / "copy-proof", env=copy_env)
assert copied["ok"] and copied["verdict"] == "passed", copied
assert copied["reports"][0]["layers"]["data"] == "asserted", copied["reports"][0]["layers"]
assert [step["action"] for step in copied["reports"][0]["steps"]] == ["remember", "click", "delta", "file"], copied["reports"][0]["steps"]
assert (copy / "note.txt").read_text("utf8") == "tmp"
assert not (origin / "note.txt").exists()
assert tree_hash(origin) == before, "origin changed during isolated copy verification"
assert (out / "copy-data").is_dir(), "isolated CORIG_DATA was not used"


# Public --copy: source tree stays untouched, directory data is preserved, temp copies are removed.
copy_origin = project("copy-optin", '''from pathlib import Path
from corig import App, ui

app = App("CopyOptIn", theme_switch=False)
count = ui.number("Count", name="count", value=0, max=10)
inc = ui.button("Inc", name="inc")


@inc.on_click
def run():
    count.set_state(count.value + 1)
    Path(__file__).with_name("note.txt").write_text("tmp", "utf8")


app.show(ui.column(count, inc))
app.exercise("write", ("click", "inc"), ("state", "count.value", 1), ("file", "note.txt", "tmp"))
app.run()
''')
before_copy = tree_hash(copy_origin)
copy_before = {p.name for p in Path(tempfile.gettempdir()).glob("corig-verify-*")}
copy_proof = cli("verify", copy_origin / "main.py", "--copy", "--exercise", "write", "--output", out / "copy-optin-proof")
assert copy_proof["ok"] and copy_proof["verdict"] == "passed", copy_proof
assert copy_proof["reports"][0]["layers"]["data"] == "asserted", copy_proof["reports"][0]["layers"]
assert tree_hash(copy_origin) == before_copy and not (copy_origin / "note.txt").exists()
copy_after = {p.name for p in Path(tempfile.gettempdir()).glob("corig-verify-*")}
assert copy_after <= copy_before, (copy_before, copy_after)

dir_origin = out / "copy-dir"
dir_origin.mkdir()
(dir_origin / "extra.txt").write_text("payload", "utf8")
(dir_origin / "main.py").write_text('''from pathlib import Path
from corig import App, ui

app = App("CopyDir", theme_switch=False)
value = ui.value("Value", name="value", value="")
read = ui.button("Read", name="read")


@read.on_click
def run():
    value.set_state(Path(__file__).with_name("extra.txt").read_text("utf8"))
    Path(__file__).with_name("written.txt").write_text("done", "utf8")


app.show(ui.column(value, read))
app.exercise("read", ("click", "read"), ("state", "value.value", "payload"), ("file", "written.txt", "done"))
app.run()
''', "utf8")
before_dir = tree_hash(dir_origin)
dir_proof = cli("verify", dir_origin, "--copy", "--exercise", "read", "--output", out / "copy-dir-proof")
assert dir_proof["ok"] and dir_proof["verdict"] == "passed", dir_proof
assert tree_hash(dir_origin) == before_dir and not (dir_origin / "written.txt").exists()

unsafe = cli("verify", copy_origin / "main.py", "--copy", "--exercise", "write", "--output", copy_origin / "review", failed=True)
assert not unsafe["ok"] and unsafe["verdict"] == "failed", unsafe
assert "keep --output outside the original project" in str(unsafe["reports"][0]["examples"]), unsafe["reports"][0]
assert not (copy_origin / "review").exists() and tree_hash(copy_origin) == before_copy

link_origin = project("copy-link", 'from pathlib import Path\nfrom corig import App, ui\napp=App("Link")\napp.show(ui.value("Ready", value="yes"))\napp.run()\n')
before_link = tree_hash(link_origin)
outside = out / "copy-link-outside"
outside.mkdir()
(outside / "secret.txt").write_text("keep", "utf8")
link = link_origin / "linked"
linked = False
try:
    import _winapi
    _winapi.CreateJunction(str(outside), str(link))
    linked = True
except Exception:
    try:
        os.symlink(outside, link, target_is_directory=True)
        linked = True
    except OSError:
        linked = False
if linked:
    rejected = cli("verify", link_origin / "main.py", "--copy", "--output", out / "copy-link-proof", failed=True)
    assert not rejected["ok"] and rejected["verdict"] == "failed", rejected
    assert "Linked project path" in str(rejected["reports"][0]["examples"]), rejected["reports"][0]
    assert tree_hash(outside) == {"secret.txt": hashlib.sha256(b"keep").hexdigest()}
    assert link.is_junction() or link.is_symlink()
    assert hashlib.sha256((link_origin / "main.py").read_bytes()).hexdigest() == before_link["main.py"]
assert {p.name for p in Path(tempfile.gettempdir()).glob("corig-verify-*")} <= copy_before

print("Round 5 relative assertions, structured unverified reasons, hardware coverage, resize reliability and isolated copy verification passed")
