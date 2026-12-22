"""Round 6 temporary interaction steps: verify --steps without app.exercise declarations."""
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
from runtime_ops import interaction as worker_interaction

KIT = Path(sys.argv[1]).resolve(strict=True)
EXE = KIT if KIT.is_file() else KIT / "corig.exe"
EVIDENCE = ROOT / "build" / "verification" / "r6-steps"
(RUN_ROOT := ROOT / "build" / "tmp").mkdir(parents=True, exist_ok=True)
RUN = Path(tempfile.mkdtemp(prefix="r6-steps-", dir=RUN_ROOT))
PROOFS = RUN / "evidence"
PROOFS.mkdir()
BASE_ENV = dict(os.environ, LOCALAPPDATA=str(RUN / "profile"), USERPROFILE=str(RUN / "user"),
                CORIG_DATA=str(RUN / "data"), CORIG_SCOPE=RUN.name, PYTHONDONTWRITEBYTECODE="1")
(RUN / "profile").mkdir()
(RUN / "user").mkdir()
RECORDS = []


def run_cli(*args, env=None, input_text=None, timeout=180):
    return subprocess.run([str(EXE), *map(str, args)], cwd=RUN, env=env or BASE_ENV,
                          input=input_text.encode("utf8") if isinstance(input_text, str) else input_text,
                          capture_output=True, timeout=timeout)


def cli(*args, failed=False, env=None, input_text=None):
    result = run_cli(*args, env=env, input_text=input_text)
    assert bool(result.returncode) == failed, (
        args, result.returncode, result.stderr.decode("utf8", "replace")[-1600:],
        result.stdout.decode("utf8", "replace")[:1000])
    return json.loads(result.stdout.decode("utf8", "replace"))


def project(name, source, extra=None):
    folder = RUN / name
    folder.mkdir()
    (folder / "main.py").write_text(source, "utf8")
    for key, value in (extra or {}).items():
        (folder / key).write_text(value, "utf8")
    return folder


def write_steps(name, steps):
    path = RUN / f"{name}.json"
    path.write_text(json.dumps(steps, ensure_ascii=False), "utf8")
    return path


def steps_digest(steps):
    canonical = json.dumps(steps, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf8")).hexdigest()


def tree_hash(folder):
    return {path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(folder.rglob("*")) if path.is_file()}


def record(name, result):
    row = result["reports"][0] if result.get("reports") else {}
    entry = dict(case=name, ok=result.get("ok"), verdict=result.get("verdict"),
                 stage=row.get("stage"), steps=len(row.get("steps", []) or []),
                 asserted=row.get("asserted"), steps_sha256=row.get("steps_sha256"))
    RECORDS.append(entry)
    return row


plain_source = '''from pathlib import Path
from corig import App, ui

app = App("PlainSteps", theme_switch=False)
voltage = ui.number("Voltage", name="voltage", value=0, min=0, max=24)
start = ui.button("Start", name="start")
stop = ui.button("Stop", name="stop")
running = ui.value("Running", name="running", value=False)
current = ui.value("Current", name="current", value=0)
count = ui.number("Count", name="count", value=0, min=0, max=99)
note = ui.value("Note", name="note", value="idle")
constant = ui.value("Constant", name="constant", value="keep")


@start.on_click
def go():
    running.set_state(voltage.value >= 10)
    current.set_state(1 if voltage.value >= 10 else 0)
    count.set_state(count.value + 1)
    note.set_state("started")
    Path(__file__).with_name("output.txt").write_text(f"{int(voltage.value)},running", "utf8")


@stop.on_click
def halt():
    running.set_state(False)
    current.set_state(0)
    note.set_state("stopped")


@app.scenario("armed")
def armed():
    voltage.set_state(12)
    note.set_state("armed")


app.show(ui.column(voltage, start, stop, running, current, count, note, constant))
app.run()
'''
plain = project("plain", plain_source)
assert "app.exercise(" not in plain_source

steps_ok = [
    ["state", "count.value", 0],
    ["remember", "count.value", "c0"],
    ["remember", "note.value", "n0"],
    ["remember", "constant.value", "k0"],
    ["set", "voltage", "12"],
    ["click", "start"],
    ["same", "constant.value", "k0"],
    ["delta", "count.value", "c0", 1],
    ["changed", "note.value", "n0"],
    ["state", "note.value", "started"],
    ["state", "running.value", True],
    ["state", "current.value", 1],
    ["checkpoint", "running"],
    ["file", "output.txt", "12,running"],
    ["click", "stop"],
    ["state", "running.value", False],
    ["state", "current.value", 0],
]
steps_file = write_steps("plain-ok", steps_ok)
proof_plain = PROOFS / "plain-proof"
res = cli("verify", plain, "--steps", steps_file, "--output", proof_plain)
row = record("plain-ok", res)
assert res["ok"] and res["verdict"] == "passed", res
assert row["exercise"] is None and row["steps_sha256"] == steps_digest(steps_ok), row
assert row["layers"] == {
    "static": "verified", "business": "asserted", "interaction": "executed",
    "layout": "inspected", "visual": "captured", "data": "asserted",
    "delivery": "not_applicable", "hardware": "uncovered",
}, row["layers"]
assert row["asserted"] == [1, 7, 8, 9, 10, 11, 12, 14, 16, 17], row["asserted"]
assert [s["action"] for s in row["steps"]] == [s[0] for s in steps_ok], row["steps"]
assert (plain / "output.txt").read_text("utf8") == "12,running"
assert row["checkpoints"] == [{"label": "running", "file": "001.png"}], row["checkpoints"]
assert row["pages"] == 2 and (proof_plain / "0/001.png").is_file(), row
gallery = json.loads((proof_plain / "0/report.json").read_text("utf8"))
assert len(gallery) == 2 and gallery[1]["kind"] == "checkpoint" and gallery[1]["label"] == "running", gallery
checkpoint_step = next(s for s in row["steps"] if s["action"] == "checkpoint")
assert checkpoint_step["file"] == "001.png", checkpoint_step
manifest = json.loads((proof_plain / "manifest.json").read_text("utf8"))
assert manifest[0]["steps_sha256"] == steps_digest(steps_ok), manifest[0]
# Stored evidence validates through the public evidence path.
checked = cli("verify", plain, "--evidence", proof_plain, "--issues")
assert checked["ok"] and not checked["reports"], checked

# --registered remains informational and shows app declarations, not temporary steps.
registered = cli("verify", plain, "--steps", steps_file, "--registered", "--output", PROOFS / "plain-registered")
reg_row = record("plain-registered", registered)
assert registered["ok"] and registered["verdict"] == "passed", registered
assert reg_row["registered"]["scenarios"] == ["armed"] and reg_row["registered"]["exercises"] == {}, reg_row["registered"]

# Non-disk structured input via stdin.
stdin_steps = [["state", "constant.value", "keep"], ["remember", "count.value", "c0"], ["click", "start"], ["delta", "count.value", "c0", 1]]
stdin_text = json.dumps(stdin_steps)
stdin_res = cli("verify", plain, "--steps", "-", "--output", PROOFS / "plain-stdin", input_text=stdin_text)
stdin_row = record("plain-stdin", stdin_res)
assert stdin_res["ok"] and stdin_res["verdict"] == "passed", stdin_res
assert stdin_row["steps_sha256"] == steps_digest(stdin_steps), stdin_row

# --scenario setup runs before temporary steps.
scenario_steps = [["state", "note.value", "armed"], ["click", "start"], ["state", "running.value", True], ["state", "current.value", 1]]
scenario_res = cli("verify", plain, "--scenario", "armed", "--steps", write_steps("armed-steps", scenario_steps), "--output", PROOFS / "plain-scenario")
scenario_row = record("plain-scenario", scenario_res)
assert scenario_res["ok"] and scenario_res["verdict"] == "passed", scenario_res
assert scenario_row["steps_sha256"] == steps_digest(scenario_steps), scenario_row

# --demo uses demo services and advances their clock from the temporary sequence.
demo = project("demo", '''from corig import App, ui

class Clock:
    def __init__(self):
        self.t = 0
    def advance(self, ms):
        self.t += ms
    def state(self):
        return {"t": self.t}

app = App("DemoSteps", theme_switch=False)
app.service("clock", demo=Clock)
app.show(ui.value("Tick", name="clock_t", value=lambda: app._services["clock"].obj.t))
app.run()
''')
demo_steps = [["state", "clock.t", 0], ["advance", 250], ["state", "clock.t", 250]]
demo_before = tree_hash(demo)
demo_res = cli("verify", demo, "--copy", "--demo", "--steps", write_steps("demo-steps", demo_steps), "--output", PROOFS / "demo-proof")
demo_row = record("demo-copy", demo_res)
assert demo_res["ok"] and demo_res["verdict"] == "passed", demo_res
assert demo_row["scope"]["demo"] is True and demo_row["steps_sha256"] == steps_digest(demo_steps), demo_row
assert tree_hash(demo) == demo_before

# --copy keeps existing files original and removes both project and step temp directories.
mutable = project("mutable", '''from pathlib import Path
from corig import App, ui
app = App("MutableSteps", theme_switch=False)
value = ui.value("Value", name="value", value="original")
start = ui.button("Start", name="start")

@start.on_click
def go():
    value.set_state("changed")
    Path(__file__).with_name("existing.txt").write_text("overwritten", "utf8")
    Path(__file__).with_name("created.txt").write_text("new", "utf8")

app.show(ui.column(start, value))
app.run()
''', extra={"existing.txt": "original\n"})
mutable_before = tree_hash(mutable)
copy_before = {p.name for p in Path(tempfile.gettempdir()).glob("corig-verify-*")}
step_before = {p.name for p in Path(tempfile.gettempdir()).glob("corig-steps-*")}
copy_steps = [["click", "start"], ["state", "value.value", "changed"], ["file", "created.txt", "new"], ["file", "existing.txt", "overwritten"]]
copy_res = cli("verify", mutable / "main.py", "--copy", "--steps", write_steps("copy-steps", copy_steps), "--output", PROOFS / "copy-proof")
copy_row = record("copy", copy_res)
assert copy_res["ok"] and copy_res["verdict"] == "passed", copy_res
assert copy_row["steps_sha256"] == steps_digest(copy_steps), copy_row
assert tree_hash(mutable) == mutable_before and not (mutable / "created.txt").exists()
assert {p.name for p in Path(tempfile.gettempdir()).glob("corig-verify-*")} <= copy_before
assert {p.name for p in Path(tempfile.gettempdir()).glob("corig-steps-*")} <= step_before

# Default remains in-place (trusted callbacks may write the original).
inplace = project("inplace", (mutable / "main.py").read_text("utf8"), extra={"existing.txt": "original\n"})
inplace_res = cli("verify", inplace, "--steps", write_steps("inplace-steps", copy_steps), "--output", PROOFS / "inplace-proof")
inplace_row = record("in-place", inplace_res)
assert inplace_res["ok"] and inplace_res["verdict"] == "passed", inplace_res
assert (inplace / "existing.txt").read_text("utf8") == "overwritten" and (inplace / "created.txt").read_text("utf8") == "new"

# Different interaction content must not reuse a previous success; identical canonical input does.
reuse = project("reuse", '''from corig import App, ui
app = App("ReuseSteps", theme_switch=False)
count = ui.number("Count", name="count", value=0, min=0, max=99)
inc = ui.button("Inc", name="inc")

@inc.on_click
def add():
    count.set_state(count.value + 1)

app.show(ui.column(count, inc))
app.run()
''')
reuse_a = [["remember", "count.value", "c0"], ["click", "inc"], ["delta", "count.value", "c0", 1], ["state", "count.value", 1]]
reuse_b = [["click", "inc"], ["click", "inc"], ["state", "count.value", 2]]
file_a = write_steps("reuse-a", reuse_a)
file_a_reformatted = RUN / "reuse-a-reformatted.json"
file_a_reformatted.write_text(json.dumps(reuse_a, indent=4), "utf8")
file_b = write_steps("reuse-b", reuse_b)
first_a = cli("verify", reuse, "--reuse", "--steps", file_a, "--output", PROOFS / "reuse-a1")
row_a1 = record("reuse-a-first", first_a)
assert first_a["ok"] and first_a["verdict"] == "passed" and first_a["executed"] == 1 and not first_a["reused"], first_a
assert row_a1["steps_sha256"] == steps_digest(reuse_a), row_a1
second_a = cli("verify", reuse, "--reuse", "--steps", file_a, "--output", PROOFS / "reuse-a2")
row_a2 = record("reuse-a-same", second_a)
assert second_a["reused"] and second_a["executed"] == 0 and second_a["verdict"] == "passed", second_a
assert row_a2["steps_sha256"] == steps_digest(reuse_a), row_a2
reformatted = cli("verify", reuse, "--reuse", "--steps", file_a_reformatted, "--output", PROOFS / "reuse-a3")
row_a3 = record("reuse-a-reformatted", reformatted)
assert reformatted["reused"] and reformatted["executed"] == 0, reformatted
assert row_a3["steps_sha256"] == steps_digest(reuse_a), row_a3
result_b = cli("verify", reuse, "--reuse", "--steps", file_b, "--output", PROOFS / "reuse-b")
row_b = record("reuse-b-different", result_b)
assert result_b["ok"] and result_b["verdict"] == "passed" and result_b["executed"] == 1 and not result_b["reused"], result_b
assert row_b["steps_sha256"] == steps_digest(reuse_b) and row_b["steps_sha256"] != row_a1["steps_sha256"], row_b
assert [s["action"] for s in row_b["steps"]] == ["click", "click", "state"], row_b["steps"]

# Existing declared exercises and ordinary verification semantics remain unchanged.
declared = project("declared", '''from corig import App, ui
app = App("DeclaredSteps", theme_switch=False)
count = ui.number("Count", name="count", value=0, min=0, max=99)
inc = ui.button("Inc", name="inc")

@inc.on_click
def add():
    count.set_state(count.value + 1)

app.show(ui.column(count, inc))
app.exercise("declared", ("click", "inc"), ("state", "count.value", 1))
app.run()
''')
declared_res = cli("verify", declared, "--exercise", "declared", "--output", PROOFS / "declared-proof")
declared_row = record("declared-exercise", declared_res)
assert declared_res["ok"] and declared_res["verdict"] == "passed", declared_res
assert declared_row.get("steps_sha256") is None and [s["action"] for s in declared_row["steps"]] == ["click", "state"], declared_row
declared_temp = cli("verify", declared, "--steps", write_steps("declared-temp", [["click", "inc"], ["state", "count.value", 1]]), "--output", PROOFS / "declared-temp-proof")
declared_temp_row = record("declared-temp", declared_temp)
assert declared_temp["ok"] and declared_temp["verdict"] == "passed" and declared_temp_row["steps_sha256"], declared_temp

# Format, action, target and assertion failures give machine-readable step diagnostics.
error_cases = [
    ("bad-json", '[["click", "start"', None, "Invalid JSON", None),
    ("bad-number", '[["state", "count.value", 1e999]]', None, "step 1: non-finite number", None),
    ("bad-nan", '[["state", "count.value", NaN]]', None, "non-finite JSON number NaN at line 1 column 27", None),
    ("bad-infinity", '[\n  ["state", "count.value", Infinity]\n]', None, "non-finite JSON number Infinity at line 2 column 28", None),
    ("bad-shape", json.dumps([["click"]]), None, "step 1: expected [action, target, ...]", None),
    ("bad-action", json.dumps([["click", "start"], ["teleport", "x"]]), None, "step 2: unknown action 'teleport'", None),
    ("bad-target", json.dumps([["click", "missing"]]), ["interaction"], "Exercise step 1: click missing", "interaction"),
    ("bad-assert", json.dumps([["state", "count.value", 99]]), ["business"], "count.value expected 99, got 0", "business"),
]
for name, text, _unused, expected, expected_layer in error_cases:
    path = RUN / f"{name}.json"
    path.write_text(text, "utf8")
    result = cli("verify", plain, "--steps", path, "--output", PROOFS / ("err-" + name), failed=True)
    error_row = record("error-" + name, result)
    assert not result["ok"] and result["verdict"] == "failed", (name, result)
    message = error_row["examples"][0]["error"]
    assert expected in message, (name, message)
    if expected_layer:
        assert error_row["stage"] == expected_layer and error_row["layers"][expected_layer] == "failed", (name, error_row)
    if name == "bad-json":
        assert "line 1" in message and error_row["layers"]["interaction"] == "failed", error_row

# An explicitly empty --steps value is invalid input, not an omitted option; it must never start the app.
empty_guard = project("empty-guard", '''from pathlib import Path
from corig import App, ui
Path(__file__).with_name("booted.txt").write_text("booted", "utf8")
app = App("EmptyGuard", theme_switch=False)
app.show(ui.button("Go", name="go"))
app.run()
''')
empty_result = cli("verify", empty_guard, "--steps", "", "--output", PROOFS / "err-empty-steps", failed=True)
empty_row = record("error-empty-steps", empty_result)
assert not empty_result["ok"] and empty_result["verdict"] == "failed", empty_result
assert "Invalid --steps path" in empty_row["examples"][0]["error"], empty_row
assert empty_row["stage"] == "interaction" and empty_row["layers"]["interaction"] == "failed", empty_row
assert not (empty_guard / "booted.txt").exists(), "empty --steps must not start the app"
assert {"source_sha256", "context_sha256", "scope", "scenario", "exercise", "steps", "layers", "unverified_reasons", "asserted"} <= set(empty_row), empty_row
assert empty_row["source_sha256"] and empty_row["context_sha256"] and empty_row["scope"]["policy"], empty_row

for args, expected in (
    (("verify", declared, "--exercise", "declared", "--steps", write_steps("conflict", [["state", "count.value", 0]])), "Choose --exercise or --steps, not both"),
    (("verify", declared, "--exercise", "declared", "--steps", ""), "Choose --exercise or --steps, not both"),
    (("verify", plain, "--steps", steps_file, "--declarations"), "Use --declarations alone"),
    (("verify", empty_guard, "--steps", "", "--declarations"), "Use --declarations alone"),
    (("verify", plain, "--steps", steps_file, "--evidence", "latest"), "Use --steps only when executing a project verification"),
    (("verify", empty_guard, "--steps", "", "--evidence", "latest"), "Use --steps only when executing a project verification"),
):
    conflict = run_cli(*args)
    combined = conflict.stderr.decode("utf8", "replace") + conflict.stdout.decode("utf8", "replace")
    assert conflict.returncode != 0 and expected in combined, (args, conflict.returncode, combined)
assert not (empty_guard / "booted.txt").exists(), "invalid --steps options must not start the app"

# The worker re-reads staged steps and must reject summary/content tampering before executing.
guard_steps = [["state", "constant.value", "keep"]]
guard_file = RUN / "digest-guard.json"
guard_file.write_text(json.dumps(guard_steps), "utf8")
class GuardApp:
    pass
saved_env = {key: os.environ.get(key) for key in (worker_interaction.TEMPORARY_STEPS_ENV, worker_interaction.TEMPORARY_STEPS_DIGEST_ENV)}
try:
    os.environ[worker_interaction.TEMPORARY_STEPS_ENV] = str(guard_file)
    os.environ[worker_interaction.TEMPORARY_STEPS_DIGEST_ENV] = steps_digest(guard_steps)
    assert worker_interaction._load_temporary_steps(GuardApp()) == guard_steps
    guard_file.write_text(json.dumps([["state", "constant.value", "changed"]]), "utf8")
    try:
        worker_interaction._load_temporary_steps(GuardApp())
    except ValueError as error:
        assert "digest mismatch" in str(error), error
    else:
        raise AssertionError("tampered temporary steps were accepted")
finally:
    for key, value in saved_env.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
assert {"remember", "delta", "same", "changed", "wait_value", "style", "checkpoint", "file", "drag"} <= worker_interaction.STEP_ACTIONS

summary = dict(candidate=str(KIT), candidate_sha256=hashlib.sha256(EXE.read_bytes()).hexdigest(),
               records=RECORDS, passed=True)
EVIDENCE.mkdir(parents=True, exist_ok=True)
latest = EVIDENCE / "latest"
if latest.exists():
    assert latest.resolve().is_relative_to(EVIDENCE.resolve())
    shutil.rmtree(latest)
shutil.copytree(PROOFS, latest)
(latest / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), "utf8")
shutil.rmtree(RUN, ignore_errors=True)
print("Round 6 temporary --steps: no declarations, actions, relative assertions, checkpoints, files, copy isolation, reuse separation and error diagnostics passed")

