"""Verify safe existing-folder initialization, shortcut runtime validation and capture diagnostics."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from evidence import workspace

kit = Path(sys.argv[1]).resolve(strict=True)
if kit.is_file():
    kit = kit.parent
exe = kit / "corig.exe"
out = workspace()
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
           USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "local"))
for name in ("user", "local"):
    (out / name).mkdir()
PYTHON = {"CORIG_PYTHON_CLI": "1"}
shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"


def run_cli(*args, env_extra=None):
    return subprocess.run([str(exe), *map(str, args)], cwd=out, env=dict(env, **(env_extra or {})),
                          capture_output=True, timeout=120)


def cli(*args):
    result = run_cli(*args)
    assert result.returncode == 0, (args, result.returncode, result.stderr.decode("utf8", "replace")[-1000:])
    return json.loads(result.stdout)


def failed(*args, env_extra=None):
    result = run_cli(*args, env_extra=env_extra)
    assert result.returncode and not result.stdout.strip(), (
        args, result.returncode, result.stdout[:300], result.stderr[-500:])
    body = json.loads(result.stderr.decode("utf8"))
    assert set(body) == {"error", "operation", "option", "code", "hint"}, body
    return result.returncode, body


def stop(app_id):
    try:
        cli("stop", "--app", app_id)
    except Exception:
        pass


def make_junction(link, target):
    created = subprocess.run(
        [str(shell), "-NoProfile", "-NonInteractive", "-Command",
         "$ErrorActionPreference='Stop';New-Item -ItemType Junction -Path $env:RIG_LINK -Target $env:RIG_TARGET | Out-Null"],
        cwd=out, env=dict(env, RIG_LINK=str(link), RIG_TARGET=str(target)),
        capture_output=True, timeout=30)
    assert created.returncode == 0 and os.path.lexists(link), created.stderr.decode("utf8", "replace")


# Existing folders stay protected unless initialization is explicit and conflict-free.
existing = out / "existing"
existing.mkdir()
(existing / "notes.txt").write_text("keep me", "utf8")
(existing / "data").mkdir()
(existing / "data" / "sample.bin").write_bytes(b"keep-data")
status, body = failed("new", existing, "--minimal")
assert status == 1 and body["operation"] == "new" and "Project path exists" in body["error"], body
assert sorted(p.name for p in existing.iterdir()) == ["data", "notes.txt"], list(existing.iterdir())
created = cli("new", existing, "--minimal", "--init-existing")
assert (existing / "main.py").is_file() and (existing / "notes.txt").read_text("utf8") == "keep me"
assert (existing / "data" / "sample.bin").read_bytes() == b"keep-data"
assert Path(created["entry"]) == (existing / "main.py").resolve()
assert Path(created["launcher"]).is_file() and Path(created["launcher"]).parent == existing.resolve()
assert cli("check", existing)["ok"]

before = {p.relative_to(existing).as_posix(): p.read_bytes() for p in existing.rglob("*") if p.is_file()}
status, body = failed("new", existing, "--minimal")
assert "Project path exists" in body["error"]
status, body = failed("new", existing, "--minimal", "--init-existing")
assert status == 1 and "main.py" in body["error"], body
assert before == {p.relative_to(existing).as_posix(): p.read_bytes() for p in existing.rglob("*") if p.is_file()}

readme = out / "readme-existing"
readme.mkdir()
(readme / "README.md").write_text("mine", "utf8")
status, body = failed("new", readme, "--minimal", "--profile", "tool", "--init-existing")
assert status == 1 and "README.md" in body["error"], body
assert (readme / "README.md").read_text("utf8") == "mine"
assert sorted(p.name for p in readme.iterdir()) == ["README.md"]

link_dir = out / "link-existing"
link_dir.mkdir()
existing_link = link_dir / (link_dir.name + ".lnk")
existing_link.write_bytes(b"keep-link")
status, body = failed("new", link_dir, "--minimal", "--init-existing", "--set", "shortcut=true")
assert status == 1 and ".lnk" in body["error"] and existing_link.read_bytes() == b"keep-link", body
assert sorted(p.name for p in link_dir.iterdir()) == [existing_link.name]

not_folder = out / "not-a-folder"
not_folder.write_text("file", "utf8")
status, body = failed("new", not_folder, "--minimal", "--init-existing")
assert status == 1 and not_folder.read_text("utf8") == "file" and "directory" in body["error"], body

# Reparse points are rejected for existing folders and intermediate project paths (Python 3.11).
outside = out / "outside-project"
outside.mkdir()
(outside / "keep.txt").write_text("keep", "utf8")
linked = out / "linked-project"
make_junction(linked, outside)
try:
    status, body = failed("new", linked, "--minimal", "--set", "shortcut=false", "--init-existing")
    assert status == 1 and "ordinary directory" in body["error"].lower(), body
    assert (outside / "keep.txt").read_text("utf8") == "keep"
    assert sorted(p.name for p in outside.iterdir()) == ["keep.txt"]
finally:
    if os.path.lexists(linked):
        os.rmdir(linked)
assert outside.is_dir()

icon_source = out / "marker.svg"
icon_source.write_text("<svg/>", "utf8")
parent_cases = [
    ("icons", ["--minimal", "--profile", "tool", "--set", "shortcut=false", "--set", f"icon={icon_source}"]),
    ("locales", ["--minimal", "--set", "shortcut=false", "--set", 'locales=["zh-CN"]']),
    ("tests", ["--minimal", "--set", "shortcut=false", "--set", "test_files=true"]),
]
for parent, extra in parent_cases:
    folder = out / ("linked-" + parent)
    folder.mkdir()
    (folder / "keep.txt").write_text("keep", "utf8")
    target = out / ("outside-" + parent)
    target.mkdir()
    (target / "keep.txt").write_text("keep", "utf8")
    make_junction(folder / parent, target)
    try:
        status, body = failed("new", folder, *extra, "--init-existing")
        assert status == 1 and parent in body["error"].lower(), body
        assert sorted(p.name for p in folder.iterdir()) == sorted(["keep.txt", parent])
        assert sorted(p.name for p in target.iterdir()) == ["keep.txt"]
        assert (target / "keep.txt").read_text("utf8") == "keep"
    finally:
        if os.path.lexists(folder / parent):
            os.rmdir(folder / parent)

# Shortcut creation validates the target entry runtime through the same public selection as run.
app = out / "Capture Project"
made = cli("new", app, "--minimal", "--profile", "tool", "--set", "shortcut=false")
assert made["launcher"] is None and (app / "corig.toml").is_file()
link = out / "Capture Shortcut.lnk"
info = cli("shortcut", app, "--output", link)
assert Path(info["shortcut"]) == link.absolute() and link.is_file()
assert Path(info["target"]) == app.resolve()

read_link = (
    "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);"
    "$w=New-Object -ComObject WScript.Shell;$l=$w.CreateShortcut($env:RIG_LINK);"
    "@{target=$l.TargetPath;arguments=$l.Arguments;workdir=$l.WorkingDirectory;"
    "icon=$l.IconLocation;window=$l.WindowStyle}|ConvertTo-Json -Compress"
)
result = subprocess.run([str(shell), "-NoProfile", "-STA", "-NonInteractive", "-Command", read_link],
                        cwd=out, env=dict(env, RIG_LINK=str(link)), capture_output=True, timeout=30)
assert result.returncode == 0, result.stderr.decode("utf8", "replace")
props = json.loads(result.stdout.decode("utf-8-sig"))
assert os.path.samefile(props["target"], exe), props
assert props["arguments"] == subprocess.list2cmdline(["run", str(app.resolve())]), props
assert os.path.samefile(props["workdir"], app), props
icon_path, _, icon_index = props["icon"].rpartition(",")
assert icon_index == "0" and Path(icon_path).is_file() and Path(icon_path).suffix.lower() == ".ico", props
assert not Path(icon_path).resolve().is_relative_to((out / "data" / "cache").resolve()), props

# Checking an existing .lnk is read-only, verifies actual properties and rejects edited copies.
def edit_link(path, prop, value):
    script = (
        "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);"
        "$w=New-Object -ComObject WScript.Shell;$l=$w.CreateShortcut($env:RIG_LINK);"
        f"$l.{prop}=$env:RIG_VALUE;$l.Save()"
    )
    changed = subprocess.run([str(shell), "-NoProfile", "-STA", "-NonInteractive", "-Command", script],
                             cwd=out, env=dict(env, RIG_LINK=str(path), RIG_VALUE=str(value)),
                             capture_output=True, timeout=30)
    assert changed.returncode == 0, changed.stderr.decode("utf8", "replace")


def link_copy(name, prop=None, value=None):
    copy = out / (name + ".lnk")
    shutil.copyfile(link, copy)
    if prop:
        edit_link(copy, prop, value)
    return copy


def check_fails(path, fragment):
    before = path.read_bytes() if path.is_file() else None
    status, body = failed("shortcut", app, "--check", "--output", path)
    assert status == 1 and body["operation"] == "shortcut" and fragment in body["error"].lower(), body
    if before is not None:
        assert path.read_bytes() == before
    return body


project_snapshot = {p.relative_to(app).as_posix(): p.read_bytes() for p in app.rglob("*") if p.is_file()}
link_bytes, link_mtime = link.read_bytes(), link.stat().st_mtime_ns
checked = cli("shortcut", app, "--check", "--output", link)
assert checked["ok"] is True and Path(checked["shortcut"]) == link.absolute(), checked
assert os.path.samefile(checked["target"], exe), checked
assert os.path.samefile(checked["entry"], app / "main.py"), checked
assert os.path.samefile(checked["working_directory"], app), checked
assert checked["arguments"] == props["arguments"], checked
assert os.path.samefile(checked["runtime"], exe), checked
assert checked["icon_index"] == 0 and checked["icon_extracted"] is True, checked
assert os.path.samefile(checked["icon"], icon_path), checked
assert link.read_bytes() == link_bytes and link.stat().st_mtime_ns == link_mtime
assert project_snapshot == {p.relative_to(app).as_posix(): p.read_bytes() for p in app.rglob("*") if p.is_file()}
alternate = cli("shortcut", app / "main.py", "--check", "--output", link)
assert alternate["ok"] and os.path.samefile(alternate["entry"], app / "main.py")
assert link.read_bytes() == link_bytes

# The persistent shortcut icon is not a cleanable cache file.
cli("storage", "clean")
assert Path(icon_path).is_file()
assert cli("shortcut", app, "--check", "--output", link)["ok"]
assert link.read_bytes() == link_bytes

check_fails(link_copy("bad-target", "TargetPath", shell), "target mismatch")
check_fails(link_copy("missing-target", "TargetPath", out / "missing-target.exe"), "target not found")
check_fails(link_copy("bad-arguments", "Arguments", f'run "{app / "main.py"}" --extra'),
            "arguments mismatch")
check_fails(link_copy("missing-argument", "Arguments", f'run "{out / "missing-entry.py"}"'),
            "argument target not found")
check_fails(link_copy("bad-workdir", "WorkingDirectory", out), "working directory mismatch")
check_fails(link_copy("missing-icon", "IconLocation", f"{out / 'missing.ico'},0"), "icon not found")
check_fails(link_copy("other-icon", "IconLocation", f"{exe},0"), "icon mismatch")
check_fails(link_copy("bad-icon-index", "IconLocation", f"{icon_path},999"), "cannot be extracted")
check_fails(out / "missing-check.lnk", "shortcut not found")
assert not (out / "missing-check.lnk").exists()
status, body = failed("shortcut", app, "--check", "--output", out / "not-a-link.txt")
assert status == 1 and ".lnk" in body["error"], body
assert not (out / "not-a-link.txt").exists()

stale = out / "Stale Project"
cli("new", stale, "--minimal", "--profile", "tool", "--set", "shortcut=false")
stale_link = out / "Stale Shortcut.lnk"
cli("shortcut", stale, "--output", stale_link)
stale_manifest = stale / "corig.toml"
original_manifest = stale_manifest.read_text("utf8")
stale_manifest.write_text(re.sub(r"(?m)^runtime = .*$", 'runtime = "1.0.0-beta.1"', original_manifest), "utf8")
before_stale = stale_link.read_bytes()
status, body = failed("shortcut", stale, "--check", "--output", stale_link)
assert status == 1 and body["operation"] == "shortcut" and "1.0.0-beta.1" in body["error"], body
assert stale_link.read_bytes() == before_stale
stale_manifest.write_text(original_manifest, "utf8")
assert cli("shortcut", stale, "--check", "--output", stale_link)["ok"]

instance = cli("run", app, "--hidden")["app"]
try:
    assert cli("status", "--app", instance)["title"] == app.name
finally:
    stop(instance)

result = subprocess.run(
    [str(shell), "-NoProfile", "-NonInteractive", "-Command", "Start-Process -FilePath $env:RIG_LINK"],
    cwd=out, env=dict(env, RIG_LINK=str(link)), capture_output=True, timeout=30)
assert result.returncode == 0, result.stderr.decode("utf8", "replace")
deadline = time.monotonic() + 25
active = []
while time.monotonic() < deadline:
    active = cli("list")
    if active:
        break
    time.sleep(0.2)
try:
    assert len(active) == 1 and active[0]["title"] == app.name, active
finally:
    for row in active:
        stop(row["app"])
assert not cli("list")

before_link = link.read_bytes()
status, body = failed("shortcut", app, "--output", link)
assert status == 1 and body["operation"] == "shortcut" and "new .lnk" in body["error"], body
assert link.read_bytes() == before_link
bad_suffix = out / "shortcut.txt"
status, body = failed("shortcut", app, "--output", bad_suffix)
assert status == 1 and ".lnk" in body["error"] and not bad_suffix.exists(), body
missing_link = out / "missing.lnk"
status, body = failed("shortcut", out / "missing-project", "--output", missing_link)
assert status == 1 and body["code"] == "FileNotFoundError" and not missing_link.exists(), body

pinned = out / "pinned"
pinned.mkdir()
(pinned / "main.py").write_text(
    'from corig import App, ui\napp = App("Pinned")\n'
    'app.show(ui.value("Status", value="Ready"))\napp.run()\n', "utf8")
(pinned / "corig.toml").write_text(
    '[app]\nname = "Pinned"\n\n[corig]\nruntime = "1.0.0-beta.1"\n', "utf8")
pinned_link = out / "pinned.lnk"
status, body = failed("shortcut", pinned, "--output", pinned_link)
assert status == 1 and body["operation"] == "shortcut" and "1.0.0-beta.1" in body["error"], body
assert not pinned_link.exists()
loose = out / "loose.py"
loose.write_text('# corig-runtime: invalid\nfrom corig import App, ui\napp = App("Loose")\napp.run()\n', "utf8")
loose_link = out / "loose.lnk"
status, body = failed("shortcut", loose, "--output", loose_link)
assert status == 1 and "Invalid release version" in body["error"] and not loose_link.exists(), body

# Capture conflicts are rejected before creating outputs and match the native fast path.
instance = cli("run", app, "--hidden")["app"]
try:
    def conflict(args, option, fragment, absent=()):
        native = failed(*args)
        python = failed(*args, env_extra=PYTHON)
        assert native == python, (native, python)
        code, body = native
        assert code == 1 and body["operation"] == args[0] and body["option"] == option, body
        assert body["code"] == "ValueError" and body["hint"] == "corig " + args[0] + " --help", body
        assert fragment in body["error"], body
        for path in absent:
            assert not Path(path).exists(), path
        return body

    conflict(("capture", "--app", instance, "--output-dir", out / "c1", "--overwrite"),
             "--overwrite", "--output-dir", (out / "c1",))
    conflict(("capture", "--app", instance, "--output", out / "c2.png", "--output-dir", out / "c2"),
             "--output-dir", "--output", (out / "c2", out / "c2.png"))
    conflict(("observe", "--app", instance, "--overwrite"), "--overwrite", "--output")
    conflict(("observe", "--app", instance, "--output-dir", out / "c3", "--overwrite"),
             "--overwrite", "--output-dir", (out / "c3",))
    conflict(("capture", "--app", instance, "--output", out / "c4.png", "--mode", "region"),
             "--target", "--target", (out / "c4.png",))
    conflict(("capture", "--app", instance, "--output", out / "c5.png", "--mode", "full", "--target", "status"),
             "--target", "--mode region", (out / "c5.png",))
    conflict(("capture", "--app", instance, "--output", out / "c6.png", "--mode", "after"),
             "--after", "--after", (out / "c6.png",))
    conflict(("capture", "--app", instance, "--output", out / "c7.png", "--digest", "abc"),
             "--digest", "--digest", (out / "c7.png",))
    conflict(("capture", "--app", instance, "--output", out / "c8.png", "--summary"),
             "--summary", "--summary", (out / "c8.png",))
    conflict(("capture", "--app", instance, "--output-dir", out / "c9", "--mode", "after"),
             "--after", "--after", (out / "c9",))
    conflict(("capture", "--app", instance, "--output", out / "c10.png", "--width", "9000"),
             "", "Invalid width", (out / "c10.png",))
    native = failed("capture", "--app", instance, "--output", out / "c11.png", "--mode", "bogus")
    python = failed("capture", "--app", instance, "--output", out / "c11.png", "--mode", "bogus", env_extra=PYTHON)
    assert native == python and native[0] == 2, (native, python)
    assert native[1]["code"] == "UsageError" and native[1]["option"] == "--mode", native
    assert not (out / "c11.png").exists()

    occupied = out / "occupied"
    occupied.write_text("keep", "utf8")
    native = failed("capture", "--app", instance, "--output-dir", occupied)
    python = failed("capture", "--app", instance, "--output-dir", occupied, env_extra=PYTHON)
    assert native == python and native[0] == 1, (native, python)
    assert native[1]["code"] == "exists" and "not a folder" in native[1]["error"], native
    assert occupied.read_text("utf8") == "keep"

    proof = out / "proof.png"
    shot = cli("capture", "--app", instance, "--output", proof)
    assert proof.read_bytes().startswith(b"\x89PNG") and Path(shot["path"]) == proof.resolve()
    nested = out / "nested" / "deeper" / "shot.png"
    cli("capture", "--app", instance, "--output", nested)
    assert nested.read_bytes().startswith(b"\x89PNG")

    existing_image = out / "existing.png"
    existing_image.write_bytes(b"keep")
    native = failed("capture", "--app", instance, "--output", existing_image)
    python = failed("capture", "--app", instance, "--output", existing_image, env_extra=PYTHON)
    for code, body in (native, python):
        assert code == 1 and body["code"] == "exists" and body["operation"] == "capture", body
        assert body["option"] == "" and body["hint"] == "Choose a new file or --overwrite", body
        assert "already exists" in body["error"], body
    assert native[1] == python[1], (native, python)
    assert existing_image.read_bytes() == b"keep"

    existing_dir = out / "existing-dir"
    existing_dir.mkdir()
    native = failed("capture", "--app", instance, "--output", existing_dir)
    python = failed("capture", "--app", instance, "--output", existing_dir, env_extra=PYTHON)
    assert native[0] == python[0] == 1 and native[1]["code"] == python[1]["code"] == "exists", (native, python)
    assert native[1]["hint"] == "Choose a new file or --overwrite"

    blocker = out / "blocker"
    blocker.write_text("file", "utf8")
    native = failed("capture", "--app", instance, "--output", blocker / "shot.png")
    python = failed("capture", "--app", instance, "--output", blocker / "shot.png", env_extra=PYTHON)
    for code, body in (native, python):
        assert code == 1 and body["code"] == "exists" and body["operation"] == "capture", body
        assert body["hint"] == "Choose a new file or --overwrite", body
    assert native[1] == python[1], (native, python)
    assert blocker.read_text("utf8") == "file"

    existing_observe = out / "existing-observe.png"
    existing_observe.write_bytes(b"keep")
    native = failed("observe", "--app", instance, "--output", existing_observe)
    python = failed("observe", "--app", instance, "--output", existing_observe, env_extra=PYTHON)
    assert native == python and native[0] == 1 and native[1]["code"] == "exists", (native, python)
    assert existing_observe.read_bytes() == b"keep"

    cli("capture", "--app", instance, "--output", existing_image, "--overwrite")
    assert existing_image.read_bytes().startswith(b"\x89PNG")
    shots = out / "shots"
    cli("capture", "--app", instance, "--output-dir", shots, "--size", "960x540")
    cli("capture", "--app", instance, "--output-dir", shots)
    assert (shots / "capture-0001.png").read_bytes().startswith(b"\x89PNG")
    assert (shots / "capture-0002.png").read_bytes().startswith(b"\x89PNG")
    observed = cli("observe", "--app", instance, "--summary")
    assert "controls" not in observed and "tabs" not in observed and observed["count"] >= 1, observed
    observed_image = out / "observed.png"
    observed_result = cli("observe", "--app", instance, "--output", observed_image)
    assert observed_image.read_bytes().startswith(b"\x89PNG")
    assert Path(observed_result["path"]) == observed_image.resolve()
finally:
    stop(instance)

print("Existing-folder initialization, shortcut checking/runtime validation and capture diagnostics passed.")
