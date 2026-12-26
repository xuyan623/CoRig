"""Beta 10 R10: workspace-aware project copy with declared dependencies and isolation."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch
try:
    import tomllib
except ImportError:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sdk"))
from evidence import workspace
import authoring

out = workspace()
checks = []
report = {}


def tree_state(folder):
    folder = Path(folder)
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def assert_preserved(snapshot, root):
    """Existing source files must keep their bytes even when tests add fixtures beside them."""
    current = tree_state(root)
    for relative, digest in snapshot.items():
        assert current.get(relative) == digest, relative


def make_junction(link, target):
    link = Path(link)
    target = Path(target)
    try:
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
        return True
    except Exception:
        try:
            os.symlink(target, link, target_is_directory=True)
            return True
        except OSError:
            return False


def expect_raises(error_type, call, *terms):
    try:
        call()
    except error_type as error:
        text = str(error)
        for term in terms:
            assert term in text, (term, text)
        return text
    raise AssertionError(f"Expected {error_type.__name__} containing {terms!r}")


def stage(source, workspace_root=None):
    return authoring.stage_project_copy(source, workspace_root=workspace_root)


def copy_temp_count():
    return len(list(Path(tempfile.gettempdir()).glob("corig-verify-*")))


def clean_temp(temp):
    temp = Path(temp)
    assert temp.name.startswith("corig-verify-") and temp.parent == Path(tempfile.gettempdir()).resolve(), temp
    shutil.rmtree(temp)
    assert not temp.exists()


def write_project(project, paths=(), assets=(), lock=False):
    project.mkdir(parents=True)
    main = ('from pathlib import Path\n'
            'import json\n'
            'import shared_probe\n'
            'from host_probe import HOST_VALUE\n'
            'from corig import App, ui\n'
            '\n'
            'app = App("WorkspaceCopyProbe", theme_switch=False)\n'
            'value = ui.value("Value", name="value", value="")\n'
            'check = ui.button("Check", name="check")\n'
            '@check.on_click\n'
            'def run():\n'
            '    root = Path(__file__).resolve().parents[2]\n'
            '    data = root / "Shared" / "Lib" / "data.txt"\n'
            '    style = root / "HostShared" / "web" / "base.css"\n'
            '    value.set_state(shared_probe.combine(data.read_text("utf8"), HOST_VALUE, style.is_file()))\n'
            '    Path(__file__).with_name("written.txt").write_text("done", "utf8")\n'
            'app.show(ui.column(value, check))\n'
            'app.exercise("check", ("click", "check"), ("state", "value.value", "温度:host:yes"), ("file", "written.txt", "done"))\n'
            'app.run()\n')
    (project / "main.py").write_text(main, "utf8")
    toml = ['[app]', 'name = "WorkspaceCopyProbe"', 'entry = "main.py"', 'theme_switch = false']
    if paths:
        toml += ['[python]', 'paths = ' + json.dumps(list(paths), ensure_ascii=False)]
        if assets:
            toml += ['assets = ' + json.dumps(list(assets), ensure_ascii=False)]
    (project / "corig.toml").write_text("\n".join(toml) + "\n", "utf8")
    if lock:
        (project / "corig.lock").write_text("locked = true\n", "utf8")


def make_complex_workspace(base):
    ws = base / "workspace"
    project = ws / "apps" / "lab"
    write_project(project, paths=("../../Shared/Lib", "../../HostShared"), assets=("web",))
    lib = ws / "Shared" / "Lib"
    lib.mkdir(parents=True)
    (lib / "shared_probe.py").write_text('def combine(data, host, style):\n    return f"{data}:{host}:{\'yes\' if style else \'no\'}"\n', "utf8")
    (lib / "data.txt").write_text("温度", "utf8")
    cache = lib / "__pycache__"; cache.mkdir(); (cache / "junk.pyc").write_bytes(b"cache")
    host = ws / "HostShared"
    host.mkdir()
    (host / "__init__.py").write_text("", "utf8")
    (host / "host_probe.py").write_text('HOST_VALUE = "host"\n', "utf8")
    (host / "web").mkdir(); (host / "web" / "base.css").write_text("body{}", "utf8")
    cache = host / "__pycache__"; cache.mkdir(); (cache / "junk.pyc").write_bytes(b"cache")
    weird = ws / "Shared" / "Other"; weird.mkdir(parents=True); (weird / "unrelated.txt").write_text("keep-out", "utf8")
    unrelated = ws / "Unrelated"; unrelated.mkdir(); (unrelated / "big.bin").write_bytes(b"x" * 100000)
    (ws / "README-outside.md").write_text("unrelated", "utf8")
    return ws, project, lib, host


def simple_standalone_lightweight():
    folder = out / "simple"
    write_project(folder)
    (folder / "corig.toml").write_text('[app]\nname = "Simple"\nentry = "main.py"\n', "utf8")
    # A standalone project without [python].paths does not need a workspace root.
    (folder / "main.py").write_text('from pathlib import Path\nfrom corig import App, ui\napp = App("Simple", theme_switch=False)\nv = ui.value("V", name="v", value="ok")\napp.show(ui.column(v))\napp.exercise("ok", ("state", "v.value", "ok"), ("file", "note.txt", "x"))\napp.run()\n', "utf8")
    (folder / "extra.txt").write_text("payload", "utf8")
    before = tree_state(folder)
    temp, copied = stage(folder)
    try:
        assert temp.name.startswith("corig-verify-")
        assert copied == temp / "project" / "main.py" and copied.is_file()
        assert (temp / "project" / "extra.txt").read_text("utf8") == "payload"
    finally:
        clean_temp(temp)
    assert tree_state(folder) == before
    report["simple"] = {"copied": "project/main.py", "workspace_root_required": False}
    checks.append("simple_standalone_lightweight")


def complex_workspace_copy_and_deps():
    base = out / "complex"
    ws, project, lib, host = make_complex_workspace(base)
    before = tree_state(ws)
    temps = copy_temp_count()
    message = expect_raises(ValueError, lambda: stage(project), "../../Shared/Lib", "../../HostShared", "--workspace-root")
    assert copy_temp_count() == temps, "Failed dependency detection created a temporary copy"
    assert tree_state(ws) == before
    temp, copied = stage(project / "main.py", workspace_root=ws)
    try:
        copy_root = temp / "project"
        assert copied == copy_root / "apps" / "lab" / "main.py"
        assert copied.read_text("utf8") == (project / "main.py").read_text("utf8")
        assert (copy_root / "Shared" / "Lib" / "shared_probe.py").is_file()
        assert (copy_root / "Shared" / "Lib" / "data.txt").read_text("utf8") == "温度"
        assert (copy_root / "HostShared" / "web" / "base.css").read_text("utf8") == "body{}"
        assert not (copy_root / "Shared" / "Other").exists()
        assert not (copy_root / "Unrelated").exists()
        assert not (copy_root / "README-outside.md").exists()
        assert not list(copy_root.rglob("__pycache__"))
        config = tomllib.loads((copy_root / "apps" / "lab" / "corig.toml").read_text("utf8"))
        resolved = [(copied.parent / entry).resolve() for entry in config["python"]["paths"]]
        assert resolved == [copy_root / "Shared" / "Lib", copy_root / "HostShared"]
        assert all(path.is_dir() and path.is_relative_to(copy_root) for path in resolved)
    finally:
        clean_temp(temp)
    assert tree_state(ws) == before
    # Relative source and workspace-root paths resolve against the caller's cwd.
    previous = os.getcwd()
    try:
        os.chdir(base)
        temp, relative_copied = stage(Path("workspace") / "apps" / "lab", Path("workspace"))
        try:
            assert relative_copied == temp / "project" / "apps" / "lab" / "main.py"
            assert (temp / "project" / "HostShared" / "host_probe.py").is_file()
        finally:
            clean_temp(temp)
    finally:
        os.chdir(previous)
    report["complex"] = {"declared": ["../../Shared/Lib", "../../HostShared"],
                         "copied_layout": ["apps/lab", "Shared/Lib", "HostShared"],
                         "unrelated_excluded": True, "without_root_error": message}
    checks.append("complex_workspace_copy_and_deps")


def dependency_diagnostics_and_bounds():
    base = out / "diagnostics"
    ws = base / "ws"
    project = ws / "apps" / "bad"
    write_project(project, paths=("../../MissingLib",))
    temps = copy_temp_count()
    # Missing inside an explicit workspace is still a missing declared dependency, not a silent skip.
    snapshot = tree_state(ws)
    msg = expect_raises(ValueError, lambda: stage(project, ws), "Missing declared dependencies", "../../MissingLib", "restore them")
    assert "Dependencies outside workspace root" not in msg
    assert tree_state(ws) == snapshot
    # Existing dependency outside a too-narrow workspace is reported with the fix.
    lib = ws / "OutsideLib"; lib.mkdir(parents=True); (lib / "mod.py").write_text("X=1\n", "utf8")
    (project / "corig.toml").write_text('[app]\nname = "Bad"\nentry = "main.py"\n[python]\npaths = ["../../OutsideLib"]\n', "utf8")
    narrow = ws / "apps"
    snapshot = tree_state(ws)
    msg = expect_raises(ValueError, lambda: stage(project, narrow), "Dependencies outside workspace root", "../../OutsideLib", "--workspace-root")
    assert tree_state(ws) == snapshot
    assert copy_temp_count() == temps
    # A dependency cannot be the workspace root or an ancestor project directory.
    (project / "corig.toml").write_text('[app]\nname = "Bad"\nentry = "main.py"\n[python]\npaths = ["../.."]\n', "utf8")
    snapshot = tree_state(ws)
    expect_raises(ValueError, lambda: stage(project, ws), "dedicated directory", "../..", "not the project")
    expect_raises(ValueError, lambda: stage(project), "dedicated directory", "not the project")
    assert tree_state(ws) == snapshot
    # Absolute entries are rejected before any copy; a regular file is not a module directory.
    (project / "corig.toml").write_text('[app]\nname = "Bad"\nentry = "main.py"\n[python]\npaths = [' + json.dumps(str(lib)) + ']\n', "utf8")
    snapshot = tree_state(ws)
    expect_raises(ValueError, lambda: stage(project, ws), "relative python.paths", str(lib))
    notdir = ws / "notdir.txt"; notdir.write_text("x", "utf8")
    (project / "corig.toml").write_text('[app]\nname = "Bad"\nentry = "main.py"\n[python]\npaths = ["../../notdir.txt"]\n', "utf8")
    snapshot = tree_state(ws)
    expect_raises(ValueError, lambda: stage(project, ws), "not a directory", "../../notdir.txt")
    (project / "corig.toml").write_text('[app]\nname = "Bad"\nentry = "main.py"\n[python]\npaths = "../../OutsideLib"\n', "utf8")
    snapshot = tree_state(ws)
    expect_raises(ValueError, lambda: stage(project, ws), "Expected python.paths as a list")
    # Project must be inside the explicit workspace root.
    other = base / "other"; other.mkdir()
    (project / "corig.toml").write_text('[app]\nname = "Bad"\nentry = "main.py"\n', "utf8")
    snapshot = tree_state(ws)
    expect_raises(ValueError, lambda: stage(project, other), "Project directory must be inside the workspace root")
    assert copy_temp_count() == temps and tree_state(ws) == snapshot
    report["diagnostics"] = {"missing": "Missing declared dependencies", "outside": "Dependencies outside workspace root"}
    checks.append("dependency_diagnostics_and_bounds")


def workspace_root_and_link_guards():
    base = out / "guards"
    ws, project, lib, host = make_complex_workspace(base)
    before = tree_state(ws)
    temps = copy_temp_count()
    missing = base / "missing-root"
    expect_raises(FileNotFoundError, lambda: stage(project, missing), "Workspace root not found")
    notdir = base / "workspace.txt"; notdir.write_text("x", "utf8")
    expect_raises(ValueError, lambda: stage(project, notdir), "Workspace root must be a directory")
    drive = Path(Path.cwd().anchor)
    expect_raises(ValueError, lambda: stage(project, drive), "dedicated workspace folder")
    expect_raises(ValueError, lambda: stage(project, Path.home()), "dedicated workspace folder")
    link_root = base / "linked-root"
    if make_junction(link_root, ws):
        expect_raises(ValueError, lambda: stage(project, link_root), "Linked workspace root path")
    # Project routed through a junction inside the workspace.
    alias = ws / "alias_project"
    if make_junction(alias, project):
        expect_raises(ValueError, lambda: stage(alias, ws), "Linked project path")
    # Project tree itself contains a junction to outside; the outside data stays untouched.
    outside = base / "outside"; outside.mkdir(); (outside / "secret.txt").write_text("keep", "utf8")
    linked_project = base / "linked-project"; write_project(linked_project)
    link_dir = linked_project / "linked"
    if make_junction(link_dir, outside):
        expect_raises(ValueError, lambda: stage(linked_project), "Linked project path")
        assert (outside / "secret.txt").read_text("utf8") == "keep"
    # A declared dependency replaced by a junction to outside is rejected before copying.
    outside_host = base / "outside-host"; outside_host.mkdir(); (outside_host / "host_probe.py").write_text("HOST_VALUE=\'x\'\n", "utf8")
    host_link = ws / "LinkedHost"
    if make_junction(host_link, outside_host):
        link_proj = ws / "apps" / "linkproj"; write_project(link_proj, paths=("../../LinkedHost",))
        expect_raises(ValueError, lambda: stage(link_proj, ws), "Linked dependency path", "symlinks or junctions")
        assert (outside_host / "host_probe.py").read_text("utf8") == "HOST_VALUE=\'x\'\n"
    # Junction nested inside an otherwise valid dependency directory.
    nested_outside = base / "nested-outside"; nested_outside.mkdir(); (nested_outside / "keep.txt").write_text("keep", "utf8")
    nested_proj = ws / "apps" / "nestedproj"; write_project(nested_proj, paths=("../../NestedShared",))
    nested_root = ws / "NestedShared"; nested_root.mkdir(); (nested_root / "mod.py").write_text("X=1\n", "utf8")
    if make_junction(nested_root / "escape", nested_outside):
        expect_raises(ValueError, lambda: stage(nested_proj, ws), "Linked dependency path")
        assert (nested_outside / "keep.txt").read_text("utf8") == "keep"
    # Output must stay outside the project and the explicit workspace root.
    for target, term in ((project / "review", "outside the original project"),
                         (ws / "sibling-review", "workspace root"),
                         (ws / "Shared" / "Lib" / "review", "workspace root")):
        expect_raises(authoring._UnsafeCopyOutput, lambda target=target: authoring.stage_project_copy(project, target, workspace_root=ws), term)
        assert not target.exists()
    child = base / "outside-output"
    temp, copied = authoring.stage_project_copy(project, child, workspace_root=ws)
    try:
        assert not child.exists() and copied.is_file()
    finally:
        clean_temp(temp)
    assert copy_temp_count() == temps
    assert_preserved(before, ws)
    report["guards"] = {"workspace_root": "explicit dedicated directory", "links": "rejected by route/tree inspection",
                        "output": "must be outside project and workspace root"}
    checks.append("workspace_root_and_link_guards")


def internal_and_bundled_dependencies():
    base = out / "internal"
    project = base / "apps" / "local"
    write_project(project, paths=("src/lib", "src/lib/nested"), assets=("web",))
    (project / "src" / "lib" / "nested").mkdir(parents=True)
    (project / "src" / "lib" / "mod.py").write_text("X=1\n", "utf8")
    (project / "src" / "lib" / "web").mkdir(); (project / "src" / "lib" / "web" / "a.css").write_text("x{}", "utf8")
    before = tree_state(project)
    for root in (None, base):
        temp, copied = stage(project, root)
        try:
            assert (temp / "project" / "apps" / "local" / "src" / "lib" / "mod.py").is_file() if root else (temp / "project" / "src" / "lib" / "mod.py").is_file()
        finally:
            clean_temp(temp)
    bundled = base / "bundle"
    write_project(bundled, paths=("../../unavailable_after_bundle",), lock=True)
    (bundled / "_corig_python").mkdir(); (bundled / "_corig_python" / "shared.py").write_text("Y=1\n", "utf8")
    temp, copied = stage(bundled)
    try:
        assert (temp / "project" / "_corig_python" / "shared.py").is_file()
    finally:
        clean_temp(temp)
    assert tree_state(project) == before
    checks.append("internal_and_bundled_dependencies")


def cleanup_retries_transient_lock():
    folder = out / "cleanup-retry"
    (folder / "project" / "app").mkdir(parents=True)
    (folder / "project" / "app" / "main.py").write_text("x=1\n", "utf8")
    real_rmtree = shutil.rmtree
    calls = []
    def flaky(path, *args, **kwargs):
        calls.append(Path(path))
        if len(calls) <= 2:
            raise PermissionError(32, "in use by a stopping worker", str(path))
        return real_rmtree(path)
    with patch.object(authoring.shutil, "rmtree", flaky):
        assert authoring._remove_copy_temp(folder, attempts=5, delay=0) is True
    assert not folder.exists() and len(calls) == 3

    locked = out / "cleanup-still-locked"
    locked.mkdir()
    with patch.object(authoring.shutil, "rmtree", side_effect=PermissionError("still held")):
        assert authoring._remove_copy_temp(locked, attempts=2, delay=0) is False
    assert locked.exists()
    shutil.rmtree(locked)
    checks.append("cleanup_retries_transient_lock")


def cli_workspace_roundtrip(exe, env):
    def cli(*args, failed=False):
        result = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env, capture_output=True, timeout=180)
        assert bool(result.returncode) == failed, (args, result.returncode, result.stderr.decode("utf8", "replace")[-1500:], result.stdout.decode("utf8", "replace")[:1000])
        return json.loads(result.stdout.decode("utf8"))
    base = out / "cli"
    ws, project, lib, host = make_complex_workspace(base)
    before = tree_state(ws)
    proof = cli("verify", project, "--copy", "--workspace-root", ws, "--exercise", "check", "--output", out / "cli-proof")
    assert proof["ok"] and proof["verdict"] == "passed" and proof["failed"] == 0, proof
    assert proof["reports"][0]["layers"]["data"] == "asserted"
    assert [step["action"] for step in proof["reports"][0]["steps"]] == ["click", "state", "file"]
    assert tree_state(ws) == before and not (project / "written.txt").exists()
    assert (out / "cli-proof").is_dir()
    (out / "cli-proof-summary.json").write_text(json.dumps({"ok": proof["ok"], "verdict": proof["verdict"],
        "failed": proof["failed"], "steps": proof["reports"][0]["steps"], "layers": proof["reports"][0]["layers"]},
        ensure_ascii=False, indent=2), "utf8")
    report["cli_success"] = {"verdict": proof["verdict"], "steps": proof["reports"][0]["steps"],
                             "original_unchanged": True, "evidence": "cli-proof-summary.json"}
    # Missing workspace root fails before copying and names each external dependency and the remedy.
    missing_out = out / "cli-missing-proof"
    absent = cli("verify", project, "--copy", "--exercise", "check", "--output", missing_out, failed=True)
    assert not absent["ok"] and absent["verdict"] == "failed", absent
    failure_text = " ".join(str(item.get("error", "")) for item in absent["failures"]) + " " + str(absent["reports"][0].get("examples"))
    for term in ("../../Shared/Lib", "../../HostShared", "--workspace-root"):
        assert term in failure_text, (term, failure_text)
    assert tree_state(ws) == before
    # A workspace root that does not contain declared dependencies reports them as outside scope.
    narrow = cli("verify", project, "--copy", "--workspace-root", ws / "apps", "--exercise", "check", "--output", out / "cli-narrow", failed=True)
    narrow_text = " ".join(str(item.get("error", "")) for item in narrow["failures"]) + " " + str(narrow["reports"][0].get("examples"))
    for term in ("Dependencies outside workspace root", "../../Shared/Lib", "--workspace-root"):
        assert term in narrow_text, (term, narrow_text)
    # Outputs inside the workspace are rejected before creating any directory.
    inside = ws / "evidence-inside"
    rejected = cli("verify", project, "--copy", "--workspace-root", ws, "--exercise", "check", "--output", inside, failed=True)
    rejected_text = json.dumps(rejected, ensure_ascii=False)
    assert "keep --output outside the original project" in rejected_text and not inside.exists(), rejected_text
    assert tree_state(ws) == before
    # Without --copy the option is rejected explicitly.
    invalid = subprocess.run([str(exe), "verify", str(project), "--workspace-root", str(ws)], cwd=out, env=env, capture_output=True, timeout=60)
    assert invalid.returncode != 0
    assert b"Use --workspace-root only with --copy" in invalid.stdout + invalid.stderr, (invalid.stdout, invalid.stderr)
    # A simple project still needs only --copy.
    simple = out / "cli-simple" / "app"
    write_project(simple)
    (simple / "corig.toml").write_text('[app]\nname = "SimpleCli"\nentry = "main.py"\n', "utf8")
    (simple / "main.py").write_text('''from pathlib import Path
from corig import App, ui

app = App("SimpleCli", theme_switch=False)
value = ui.value("Value", name="value", value="ok")
check = ui.button("Check", name="check")


@check.on_click
def run():
    Path(__file__).with_name("written.txt").write_text("done", "utf8")


app.show(ui.column(value, check))
app.exercise("check", ("state", "value.value", "ok"), ("click", "check"), ("file", "written.txt", "done"))
app.run()
''', "utf8")
    simple_before = tree_state(simple)
    simple_proof = cli("verify", simple, "--copy", "--exercise", "check", "--output", out / "cli-simple-proof")
    assert simple_proof["ok"] and simple_proof["verdict"] == "passed", simple_proof
    assert tree_state(simple) == simple_before
    report["cli_guards"] = {"missing_names_deps": True, "narrow_names_outside": True, "inside_output_rejected": True,
                            "option_requires_copy": True, "simple_copy": True}
    checks.append("cli_workspace_roundtrip")


def cli_h7_vr_cleanup(exe):
    baseline = ROOT / "build" / "beta10" / "sources" / "H7" / "corig_host_beta9"
    project = baseline / "SlaveArm" / "tools" / "vr_simulation"
    if not (project / "main.py").is_file() or not (baseline / "HostShared" / "h7ui.py").is_file():
        report["real_h7_vr_cleanup"] = {"skipped": True, "reason": "restored H7 baseline not present"}
        return
    rows = []
    for index in (1, 2):
        runtime = out / f"h7-vr-runtime-{index}"
        for name in ("data", "local", "user", "roaming", "temp"):
            (runtime / name).mkdir(parents=True)
        env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
        env.update(CORIG_SCOPE=f"r10-h7-vr-{index}", CORIG_DATA=str(runtime / "data"),
                   LOCALAPPDATA=str(runtime / "local"), USERPROFILE=str(runtime / "user"),
                   APPDATA=str(runtime / "roaming"), TEMP=str(runtime / "temp"),
                   TMP=str(runtime / "temp"), TMPDIR=str(runtime / "temp"), PYTHONDONTWRITEBYTECODE="1")
        output = out / f"h7-vr-proof-{index}"
        proc = subprocess.run([str(exe), "verify", str(project), "--copy", "--workspace-root", str(baseline),
                               "--candidate", "--exercise", "vr_controls", "--size", "1440x900", "--output", str(output)],
                              cwd=out, env=env, capture_output=True, timeout=150)
        assert proc.returncode == 0, (proc.returncode, proc.stderr.decode("utf8", "replace")[-1500:], proc.stdout.decode("utf8", "replace")[:800])
        payload = json.loads(proc.stdout.decode("utf8"))
        assert payload["ok"] and payload["verdict"] == "passed" and payload["failed"] == 0, payload
        leftovers = sorted(p.relative_to(runtime).as_posix() for p in runtime.rglob("corig-verify-*"))
        assert not leftovers, leftovers
        rows.append({"run": index, "verdict": payload["verdict"], "failed": payload["failed"], "leftovers": leftovers})
    report["real_h7_vr_cleanup"] = {"skipped": False, "runs": rows}
    checks.append("cli_h7_vr_cleanup")


def real_h7_structure_readonly():
    baseline = ROOT / "build" / "beta10" / "sources" / "H7" / "corig_host_beta9"
    project = baseline / "MasterArm" / "tools" / "master_debug"
    required = [project / "main.py", project / "corig.toml", baseline / "Shared" / "Protocol" / "ArmUsb" / "arm_usb_codec.py",
                baseline / "HostShared" / "h7ui.py"]
    if not baseline.is_dir() or not all(path.is_file() for path in required):
        report["real_h7"] = {"skipped": True, "reason": "restored H7 baseline not present", "baseline": str(baseline)}
        return
    watched = {
        "project": project,
        "arm_usb": baseline / "Shared" / "Protocol" / "ArmUsb",
        "host_shared": baseline / "HostShared",
    }
    before = {key: tree_state(path) for key, path in watched.items()}
    temp, copied = stage(project, baseline)
    try:
        copy_root = temp / "project"
        assert copied == copy_root / "MasterArm" / "tools" / "master_debug" / "main.py"
        config = tomllib.loads((copied.parent / "corig.toml").read_text("utf8"))
        declared = config["python"]["paths"]
        assert declared == ["../../../Shared/Protocol/ArmUsb", "../../../HostShared"], declared
        resolved = [(copied.parent / entry).resolve() for entry in declared]
        assert resolved == [copy_root / "Shared" / "Protocol" / "ArmUsb", copy_root / "HostShared"]
        assert all(path.is_dir() and path.is_relative_to(copy_root) for path in resolved)
        assert (copy_root / "Shared" / "Protocol" / "ArmUsb" / "arm_usb_codec.py").is_file()
        assert (copy_root / "Shared" / "Protocol" / "ArmUsb" / "arm_usb_messages.c").is_file()
        assert (copy_root / "Shared" / "Protocol" / "ArmUsb" / "arm_usb_messages.h").is_file()
        assert (copy_root / "HostShared" / "web" / "base.css").is_file()
        native = copied.parent / "native.py"
        codec_dir = native.resolve().parents[3] / "Shared" / "Protocol" / "ArmUsb"
        assert codec_dir == copy_root / "Shared" / "Protocol" / "ArmUsb" and codec_dir.is_dir()
        assert not (copy_root / "SlaveArm").exists() and not (copy_root / "docs").exists()
        assert not (copy_root / "Unrelated").exists()
        assert not list(copy_root.rglob("__pycache__"))
        # Import the copied codec and HostShared module without touching the baseline.
        probe = subprocess.run([sys.executable, "-B", "-c", "import importlib.util,sys\nfrom pathlib import Path\nroot=Path(sys.argv[1])\nspec=importlib.util.spec_from_file_location('arm_usb_codec', root/'Shared/Protocol/ArmUsb/arm_usb_codec.py')\nmodule=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)\nsys.path.insert(0,str(root/'HostShared'))\nimport h7ui\nprint('IMPORT_OK')", str(copy_root)], capture_output=True, text=True, timeout=30)
        assert probe.returncode == 0 and "IMPORT_OK" in probe.stdout, (probe.stdout, probe.stderr)
    finally:
        clean_temp(temp)
    after = {key: tree_state(path) for key, path in watched.items()}
    assert after == before, "Read-only H7 baseline changed during workspace copy validation"
    report["real_h7"] = {"skipped": False, "baseline": str(baseline), "project": "MasterArm/tools/master_debug",
                         "declared_paths": declared, "copied_entry": "project/MasterArm/tools/master_debug/main.py",
                         "watched_files": {key: len(value) for key, value in before.items()},
                         "source_unchanged": True, "imports_checked": ["arm_usb_codec", "h7ui"]}
    checks.append("real_h7_structure_readonly")


simple_standalone_lightweight()
complex_workspace_copy_and_deps()
dependency_diagnostics_and_bounds()
workspace_root_and_link_guards()
internal_and_bundled_dependencies()
cleanup_retries_transient_lock()
if len(sys.argv) > 1:
    kit = Path(sys.argv[1]).resolve(strict=True)
    exe = kit if kit.is_file() else kit / "corig.exe"
    env = dict(os.environ, LOCALAPPDATA=str(out / "profile"), USERPROFILE=str(out / "user"),
               CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name, PYTHONDONTWRITEBYTECODE="1")
    (out / "profile").mkdir(exist_ok=True); (out / "user").mkdir(exist_ok=True)
    cli_workspace_roundtrip(exe, env)
    cli_h7_vr_cleanup(exe)
else:
    report["cli"] = {"skipped": True, "reason": "pass kit path to run CLI integration"}
real_h7_structure_readonly()
report.update(ok=True, checks=checks)
(out / "beta10_rework_copy.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf8")
print("Beta 10 R10 workspace copy dependencies, bounds, isolation and real H7 structure passed.")
