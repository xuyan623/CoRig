"""Verify retained checkpoint evidence integrity, export, reuse and legacy reports."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from evidence import workspace

kit = Path(sys.argv[1]).resolve(strict=True)
exe = kit if kit.is_file() else kit / "corig.exe"
sdk = (kit.parent if kit.is_file() else kit) / "sdk"
if not sdk.is_dir():
    sdk = Path(__file__).resolve().parents[1] / "sdk"
out = workspace()
os.environ.update(CORIG_SCOPE=out.name, CORIG_DATA=str(out / "data"))
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_SCOPE=out.name, CORIG_DATA=str(out / "data"),
           USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))


def cli(*args, failed=False):
    """Run the candidate executable and return its JSON receipt."""
    process = subprocess.run([str(exe), *(str(arg) for arg in args)], cwd=out, env=env,
                             capture_output=True, timeout=120)
    payload = json.loads(process.stdout) if process.stdout.strip() else None
    if failed:
        assert process.returncode and payload is not None, (
            args, process.returncode, process.stderr.decode("utf8", "replace")[-800:], process.stdout[:400])
        return payload
    assert process.returncode == 0, (
        args, process.returncode, process.stderr.decode("utf8", "replace")[-1200:],
        process.stdout.decode("utf8", "replace")[:800])
    return payload


def assert_evidence_rejected(payload, message):
    """Require a failed evidence inspection without accepting the supplied evidence."""
    assert payload.get("ok") is False and payload.get("verdict") == "failed", payload
    row = payload["reports"][0]
    assert row.get("stage") == "evidence", row
    assert message in str(row.get("examples")), row


def edit_manifest(folder, change):
    """Apply one manifest rewrite to a copied evidence folder."""
    path = folder / "manifest.json"
    rows = json.loads(path.read_text("utf8"))
    change(rows)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), "utf8")


project = out / "project"
project.mkdir()
entry = project / "main.py"
entry.write_text('''from corig import App, ui

app = App("Evidence", theme_switch=False)
edit = ui.switch("Edit", name="edit")
gain = ui.number("Gain", name="gain", visible=lambda: edit.value)
gate = ui.value("State", name="gate", value="ready")
app.show(ui.section("Output", edit, gain, gate, appearance="outlined"))
app.exercise("pass",
    ("checkpoint", "before-edit"),
    ("hidden", "gain"),
    ("set", "edit", "true"),
    ("visible", "gain"),
    ("checkpoint", "after-edit"),
    ("visible", "gain"),
)
app.exercise("fail",
    ("checkpoint", "before-fail"),
    ("checkpoint", "second-fail"),
    ("style", "gate", "color", "rgb(1, 2, 3)"),
)
app.exercise("bad_start",
    ("style", "gate", "color", "rgb(1, 2, 3)"),
)
app.run()
''', "utf8")

# Successful checkpoints remain report pages, validate, export and reject tampering.
passed = cli("verify", entry, "--exercise", "pass", "--size", "960x540",
             "--output", out / "pass-proof")
assert passed["ok"] and passed["verdict"] == "passed" and passed["executed"] == 1, passed
report = passed["reports"][0]
assert report["pages"] == 3 and report["checkpoints"] == [
    {"label": "before-edit", "file": "001.png"},
    {"label": "after-edit", "file": "002.png"},
], report
pass_proof = out / "pass-proof"
for name in ("000.png", "001.png", "002.png"):
    assert (pass_proof / "0" / name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), name
gallery = json.loads((pass_proof / "0" / "report.json").read_text("utf8"))
assert len(gallery) == 3 and [row.get("kind") for row in gallery[1:]] == ["checkpoint", "checkpoint"], gallery
manifest = json.loads((pass_proof / "manifest.json").read_text("utf8"))
assert manifest[0]["files_sha256"] == report["files_sha256"]
recheck = cli("verify", entry, "--evidence", pass_proof)
assert recheck["ok"] and recheck["verdict"] == "passed", recheck
assert recheck["reports"][0]["checkpoints"] == report["checkpoints"]
pass_export = out / "pass-export"
exported = cli("verify", entry, "--evidence", pass_proof, "--output", pass_export)
assert exported["ok"] and exported["verdict"] == "passed", exported
assert exported["reports"][0]["output"] == str((pass_export / "0").resolve())
for name in ("000.png", "001.png", "002.png"):
    assert (pass_export / "0" / name).read_bytes() == (pass_proof / "0" / name).read_bytes()
pass_tampered = out / "pass-tampered"
shutil.copytree(pass_export, pass_tampered)
(pass_tampered / "0" / "001.png").write_bytes(b"changed")
assert_evidence_rejected(cli("verify", entry, "--evidence", pass_tampered, failed=True),
                         "Evidence files changed")
pass_unsafe = out / "pass-unsafe"
shutil.copytree(pass_export, pass_unsafe)
(pass_unsafe / "leak.png").write_bytes(b"LEAK")
edit_manifest(pass_unsafe, lambda rows: rows[0]["checkpoints"][0].update(file="../leak.png"))
assert_evidence_rejected(cli("verify", entry, "--evidence", pass_unsafe, failed=True),
                         "Unsafe evidence path")
pass_metadata_tampers = (
    ("label", lambda rows: rows[0]["checkpoints"][0].update(label="forged")),
    ("order", lambda rows: rows[0]["checkpoints"].reverse()),
    ("page", lambda rows: rows[0]["checkpoints"][0].update(file="000.png")),
    ("cleared", lambda rows: rows[0].update(checkpoints=[])),
    ("deleted", lambda rows: rows[0].pop("checkpoints")),
    ("extra", lambda rows: rows[0]["checkpoints"].append({"label": "extra", "file": "002.png"})),
)
for name, mutate in pass_metadata_tampers:
    folder = out / f"pass-metadata-{name}"
    shutil.copytree(pass_export, folder)
    edit_manifest(folder, mutate)
    assert_evidence_rejected(cli("verify", entry, "--evidence", folder, failed=True),
                             "Evidence files changed")

# Failure checkpoint images receive controlled storage, integrity, export and rejection.
failed = cli("verify", entry, "--exercise", "fail", "--size", "960x540",
             "--output", out / "fail-proof", failed=True)
assert failed["ok"] is False and failed["verdict"] == "failed", failed
report = failed["reports"][0]
expected_fail = [{"label": "before-fail", "file": "checkpoints/001.png"},
                 {"label": "second-fail", "file": "checkpoints/002.png"}]
assert report["stage"] == "visual" and report["pages"] == 0, report
assert report["checkpoints"] == expected_fail, report["checkpoints"]
fail_proof = out / "fail-proof"
assert report["output"] == str((fail_proof / "0").resolve()), report["output"]
assert report.get("files_sha256"), report
manifest = json.loads((fail_proof / "manifest.json").read_text("utf8"))
assert manifest[0]["checkpoints"] == expected_fail
assert manifest[0]["files_sha256"] == report["files_sha256"]
for name in ("001.png", "002.png"):
    assert (fail_proof / "0" / "checkpoints" / name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
assert not (fail_proof / "0" / "report.json").exists()
checked = cli("verify", entry, "--evidence", fail_proof, failed=True)
assert checked["ok"] is False and checked["verdict"] == "failed", checked
row = checked["reports"][0]
assert row["stage"] == "visual" and row["checkpoints"] == expected_fail, row
assert row["files_sha256"] == manifest[0]["files_sha256"], row
assert checked["reused"] and checked["reused_reports"] == 1 and checked["executed"] == 0, checked
assert "Evidence files changed" not in json.dumps(checked)
fail_tampered = out / "fail-tampered"
shutil.copytree(fail_proof, fail_tampered)
(fail_tampered / "0" / "checkpoints" / "002.png").write_bytes(b"changed")
assert_evidence_rejected(cli("verify", entry, "--evidence", fail_tampered, failed=True),
                         "Evidence files changed")
assert_evidence_rejected(cli("verify", entry, "--evidence", fail_tampered, "--impact", failed=True),
                         "Evidence files changed")
fail_missing = out / "fail-missing"
shutil.copytree(fail_proof, fail_missing)
(fail_missing / "0" / "checkpoints" / "001.png").unlink()
assert_evidence_rejected(cli("verify", entry, "--evidence", fail_missing, failed=True),
                         "Evidence files changed")
unsafe_paths = ("../secret.png", "..\\secret.png",
                str((fail_proof / "0" / "checkpoints" / "001.png").resolve()),
                "checkpoints/./001.png", "")
for offset, unsafe in enumerate(unsafe_paths):
    folder = out / f"fail-unsafe-{offset}"
    shutil.copytree(fail_proof, folder)
    (folder / "secret.png").write_bytes(b"SECRET")
    edit_manifest(folder, lambda rows, unsafe=unsafe: rows[0]["checkpoints"][0].update(file=unsafe))
    assert_evidence_rejected(cli("verify", entry, "--evidence", folder, failed=True),
                             "Unsafe evidence path")
    export_target = out / f"fail-unsafe-export-{offset}"
    assert_evidence_rejected(cli("verify", entry, "--evidence", folder, "--output", export_target,
                                 failed=True), "Unsafe evidence path")
    assert not export_target.exists()
fail_malformed = out / "fail-malformed"
shutil.copytree(fail_proof, fail_malformed)
edit_manifest(fail_malformed, lambda rows: rows[0].update(checkpoints="checkpoints/001.png"))
assert_evidence_rejected(cli("verify", entry, "--evidence", fail_malformed, failed=True),
                         "Invalid checkpoint evidence")

# Old reports without checkpoint fields keep validating, exporting and reusing.
legacy_fail = cli("verify", entry, "--exercise", "bad_start", "--size", "960x540",
                  "--output", out / "legacy-fail", failed=True)
row = legacy_fail["reports"][0]
assert row["stage"] == "visual" and row["pages"] == 0, row
assert "checkpoints" not in row and "files_sha256" not in row, row
legacy_fail_proof = out / "legacy-fail"
legacy_checked = cli("verify", entry, "--evidence", legacy_fail_proof, failed=True)
assert legacy_checked["reports"][0]["stage"] == "visual", legacy_checked
legacy_fail_export = out / "legacy-fail-export"
legacy_exported = cli("verify", entry, "--evidence", legacy_fail_proof,
                      "--output", legacy_fail_export, failed=True)
assert legacy_exported["reports"][0]["stage"] == "visual", legacy_exported
assert (legacy_fail_export / "manifest.json").is_file()
assert not (legacy_fail_export / "0").exists()
legacy_again = cli("verify", entry, "--evidence", legacy_fail_export, failed=True)
assert legacy_again["reports"][0]["stage"] == "visual", legacy_again

legacy = out / "legacy"
legacy.mkdir()
legacy_entry = legacy / "main.py"
legacy_entry.write_text('''from corig import App, ui
app = App("Legacy", theme_switch=False)
app.show(ui.value("Power", name="power", value="42"))
app.run()
''', "utf8")
first = cli("verify", legacy_entry, "--size", "960x540", "--reuse")
assert first["ok"] and first["verdict"] == "passed" and first["executed"] == 1, first
row = first["reports"][0]
assert row["pages"] == 1 and "checkpoints" not in row and row.get("files_sha256"), row
legacy_snapshot = Path(first["evidence"])
assert (legacy_snapshot / "0" / "000.png").is_file()
again = cli("verify", legacy_entry, "--size", "960x540", "--reuse")
assert again["ok"] and again["verdict"] == "passed" and again["reused"], again
assert again["executed"] == 0 and Path(again["evidence"]) == legacy_snapshot, again
assert again["reports"][0]["files_sha256"] == row["files_sha256"]
legacy_export = out / "legacy-export"
exported = cli("verify", legacy_entry, "--evidence", legacy_snapshot, "--output", legacy_export)
assert exported["ok"] and exported["verdict"] == "passed", exported
assert (legacy_export / "0" / "000.png").read_bytes() == (legacy_snapshot / "0" / "000.png").read_bytes()
assert exported["reports"][0]["output"] == str((legacy_export / "0").resolve())
legacy_recheck = cli("verify", legacy_entry, "--evidence", legacy_export)
assert legacy_recheck["ok"] and legacy_recheck["verdict"] == "passed", legacy_recheck

# Reuse keeps passing checkpoint pages, reruns failures and seals their new images.
pass_reuse = cli("verify", entry, "--exercise", "pass", "--size", "960x540", "--reuse")
assert pass_reuse["ok"] and pass_reuse["verdict"] == "passed" and pass_reuse["executed"] == 1, pass_reuse
pass_snapshot = Path(pass_reuse["evidence"])
assert (pass_snapshot / "0" / "002.png").is_file()
pass_again = cli("verify", entry, "--exercise", "pass", "--size", "960x540", "--reuse")
assert pass_again["ok"] and pass_again["verdict"] == "passed" and pass_again["reused"], pass_again
assert pass_again["executed"] == 0 and Path(pass_again["evidence"]) == pass_snapshot, pass_again
assert pass_again["reports"][0]["checkpoints"] == [
    {"label": "before-edit", "file": "001.png"},
    {"label": "after-edit", "file": "002.png"},
], pass_again

checks = ("verify", entry, "--exercise", "pass", "--exercise", "fail",
          "--size", "960x540", "--reuse")
first_batch = cli(*checks, failed=True)
assert first_batch["ok"] is False and first_batch["verdict"] == "failed", first_batch
assert first_batch["executed"] == 2 and first_batch["reused_reports"] == 0, first_batch
assert first_batch["reused"] is False, first_batch
batch_a = Path(first_batch["evidence"])
rows_a = first_batch["reports"]
assert [item["verdict"] for item in rows_a] == ["passed", "failed"], rows_a
assert rows_a[0]["checkpoints"][0]["file"] == "001.png"
assert rows_a[1]["checkpoints"][0]["file"] == "checkpoints/001.png"
assert (batch_a / "0" / "001.png").is_file() and (batch_a / "0" / "002.png").is_file()
assert (batch_a / "1" / "checkpoints" / "001.png").is_file()
assert (batch_a / "1" / "checkpoints" / "002.png").is_file()
manifest_a = json.loads((batch_a / "manifest.json").read_text("utf8"))
assert all(item.get("files_sha256") for item in manifest_a), manifest_a

second_batch = cli(*checks, failed=True)
assert second_batch["ok"] is False and second_batch["verdict"] == "failed", second_batch
assert second_batch["executed"] == 1 and second_batch["reused"] is True, second_batch
assert second_batch["reused_reports"] == 1, second_batch
batch_b = Path(second_batch["evidence"])
assert batch_b != batch_a, (batch_a, batch_b)
rows_b = second_batch["reports"]
assert [item["verdict"] for item in rows_b] == ["passed", "failed"], rows_b
assert [item["exercise"] for item in rows_b] == ["pass", "fail"], rows_b
manifest_b = json.loads((batch_b / "manifest.json").read_text("utf8"))
assert manifest_b[0]["output"] == str((batch_b / "0").resolve()), manifest_b[0]["output"]
assert manifest_b[1]["output"] == str((batch_b / "1").resolve()), manifest_b[1]["output"]
assert manifest_b[0]["files_sha256"] == manifest_a[0]["files_sha256"]
assert manifest_b[1].get("files_sha256"), manifest_b[1]
for name in ("000.png", "001.png", "002.png"):
    assert (batch_b / "0" / name).read_bytes() == (batch_a / "0" / name).read_bytes()
for name in ("001.png", "002.png"):
    assert (batch_b / "1" / "checkpoints" / name).is_file()
check_b = cli("verify", entry, "--evidence", batch_b, failed=True)
assert [item["verdict"] for item in check_b["reports"]] == ["passed", "failed"], check_b
assert "Evidence files changed" not in json.dumps(check_b)

batch_export = out / "batch-export"
exported = cli("verify", entry, "--evidence", batch_b, "--output", batch_export, failed=True)
assert [item["verdict"] for item in exported["reports"]] == ["passed", "failed"], exported
assert exported["reports"][0]["output"] == str((batch_export / "0").resolve())
assert exported["reports"][1]["output"] == str((batch_export / "1").resolve())
assert exported["reports"][1]["checkpoints"] == expected_fail
for name in ("000.png", "001.png", "002.png"):
    assert (batch_export / "0" / name).read_bytes() == (batch_b / "0" / name).read_bytes()
for name in ("001.png", "002.png"):
    assert (batch_export / "1" / "checkpoints" / name).read_bytes() == (
        batch_b / "1" / "checkpoints" / name).read_bytes()
assert not (batch_export / "1" / "report.json").exists()
check_export = cli("verify", entry, "--evidence", batch_export, failed=True)
assert [item["verdict"] for item in check_export["reports"]] == ["passed", "failed"], check_export
assert "Evidence files changed" not in json.dumps(check_export)
for name, relative in (("carried", Path("0") / "001.png"),
                       ("failed", Path("1") / "checkpoints" / "001.png")):
    folder = out / f"batch-tampered-{name}"
    shutil.copytree(batch_b, folder)
    (folder / relative).write_bytes(b"changed")
    assert_evidence_rejected(cli("verify", entry, "--evidence", folder, failed=True),
                             "Evidence files changed")

# Store boundaries remain safe for direct publication, carry and export calls.
sys.path.insert(0, str(sdk))
from verification import store
from verification.evidence import load_evidence

store_root = out / "store-root"
source = store.reserve(store_root, "scope")
failed_row = dict(ok=False, stage="visual", steps=[], verdict="failed", coverage="partial", pages=0,
                  failed=1, examples=[dict(error="failure")], unverified=["visual"],
                  context_sha256="ctx", source_sha256="digest",
                  checkpoints=[dict(label="one", file="checkpoints/001.png"),
                               dict(label="two", file="checkpoints/002.png")],
                  output=str((source / "0").resolve()))
(source / "0" / "checkpoints").mkdir(parents=True)
(source / "0" / "checkpoints" / "001.png").write_bytes(b"png-one")
(source / "0" / "checkpoints" / "002.png").write_bytes(b"png-two")
store.publish(store_root, source, [failed_row])
assert len(failed_row["files_sha256"]) == 64, failed_row
loaded = load_evidence(source, "digest", "ctx")
assert loaded[0]["files_sha256"] == failed_row["files_sha256"]
assert loaded[0]["checkpoints"] == failed_row["checkpoints"]
target = store.reserve(store_root, None)
carried = copy.deepcopy(failed_row)
store.carry(store_root, source, target, 0, carried)
assert carried["output"] == str((target / "0").resolve())
assert (target / "0" / "checkpoints" / "001.png").read_bytes() == b"png-one"
assert (target / "0" / "checkpoints" / "002.png").read_bytes() == b"png-two"
assert carried["files_sha256"] == failed_row["files_sha256"]
store.publish(store_root, target, [carried])
assert load_evidence(target, "digest", "ctx")[0]["checkpoints"] == failed_row["checkpoints"]
unit_export = out / "unit-export"
store.export(source, unit_export, [copy.deepcopy(failed_row)])
exported_row = json.loads((unit_export / "manifest.json").read_text("utf8"))[0]
assert exported_row["output"] == str((unit_export / "0").resolve())
assert (unit_export / "0" / "checkpoints" / "001.png").read_bytes() == b"png-one"
assert load_evidence(unit_export, "digest", "ctx")[0]["files_sha256"] == failed_row["files_sha256"]
(source / "escape.png").write_bytes(b"SECRET")
unsafe = copy.deepcopy(failed_row)
unsafe["checkpoints"][0]["file"] = "../escape.png"
victim = out / "unit-victim"
try:
    store.export(source, victim, [unsafe])
except ValueError as error:
    assert "Unsafe evidence path" in str(error), error
else:
    raise AssertionError("Unsafe checkpoint path exported")
assert not victim.exists()
unsafe_target = store.reserve(store_root, None)
try:
    store.carry(store_root, source, unsafe_target, 0, copy.deepcopy(unsafe))
except ValueError as error:
    assert "Unsafe evidence path" in str(error), error
else:
    raise AssertionError("Unsafe checkpoint path carried")
assert not (unsafe_target / "0").exists()
unsafe_source = store.reserve(store_root, None)
try:
    store.publish(store_root, unsafe_source, [copy.deepcopy(unsafe)])
except ValueError as error:
    assert "Unsafe evidence path" in str(error), error
else:
    raise AssertionError("Unsafe checkpoint path published")
assert not (unsafe_source / "manifest.json").exists()

binding_root = out / "binding-root"
valid_binding = store.reserve(binding_root, None)
(valid_binding / "0").mkdir()
(valid_binding / "0" / "report.json").write_text(json.dumps([
    {"file": "000.png", "requested_size": "960x540"},
    {"file": "001.png", "kind": "checkpoint", "label": "first"},
    {"file": "002.png", "kind": "checkpoint", "label": "second"},
]), "utf8")
(valid_binding / "0" / "index.html").write_text("<html></html>", "utf8")
for number, payload in enumerate((b"page", b"first-shot", b"second-shot")):
    (valid_binding / "0" / f"{number:03d}.png").write_bytes(payload)
valid_binding_row = dict(ok=True, verdict="passed", pages=3,
                         checkpoints=[{"label": "first", "file": "001.png"},
                                      {"label": "second", "file": "002.png"}])
store.publish(binding_root, valid_binding, [valid_binding_row])
assert (valid_binding / "manifest.json").is_file()
binding_tampers = (
    ("label", lambda row: row["checkpoints"][0].update(label="after")),
    ("order", lambda row: row["checkpoints"].reverse()),
    ("file", lambda row: row["checkpoints"][0].update(file="000.png")),
    ("cleared", lambda row: row.update(checkpoints=[])),
    ("deleted", lambda row: row.pop("checkpoints")),
)
for name, mutate in binding_tampers:
    bad_binding = store.reserve(binding_root, None)
    shutil.copytree(valid_binding / "0", bad_binding / "0")
    bad_binding_row = copy.deepcopy(valid_binding_row)
    mutate(bad_binding_row)
    try:
        store.publish(binding_root, bad_binding, [bad_binding_row])
    except ValueError as error:
        assert "Evidence files changed" in str(error), error
    else:
        raise AssertionError(f"Tampered checkpoint binding published: {name}")
    assert not (bad_binding / "manifest.json").exists(), name

print("Checkpoint evidence success, failure, path safety, export, reuse and legacy reports passed")
