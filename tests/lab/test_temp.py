"""Offline B11 tests for per-task scratch isolation and bounded cleanup.

Run: python -B tests/lab/test_temp.py
All temporary trees live below build/tmp/.
No model request, device access or global OpenCode configuration is used.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import candidate  # noqa: E402
import permissions  # noqa: E402
import retire  # noqa: E402
import run  # noqa: E402
import tempctl  # noqa: E402

EVIDENCE_TMP = ROOT / "build/tmp"
EVIDENCE_TMP.mkdir(parents=True, exist_ok=True)


def make_junction(link, target):
    import _winapi
    _winapi.CreateJunction(str(target), str(link))


def make_workspace(root, name="001-meter"):
    workspace = root / name
    workspace.mkdir(parents=True)
    return workspace, tempctl.prepare_task_temp(workspace)


class ScratchSpaceTests(unittest.TestCase):
    def setUp(self):
        self._holder = TemporaryDirectory(prefix="b11-tests-", dir=EVIDENCE_TMP)
        self.root = Path(self._holder.name)

    def tearDown(self):
        # Junctions created by a failed assertion are unlinked before ordinary cleanup.
        for path in list(self.root.rglob("*")):
            try:
                if path.is_junction():
                    os.rmdir(path)
            except OSError:
                pass
        self._holder.cleanup()

    def test_isolation_publishes_environment_helper_and_dedicated_directory(self):
        workspace, temp = make_workspace(self.root)
        env = dict(os.environ)
        place = candidate.isolate(workspace, env)
        self.assertEqual(place, workspace.parent / ".runtime" / workspace.name)
        self.assertEqual(Path(env["CORIG_LAB_TEMP"]), temp)
        self.assertEqual(temp, workspace.resolve() / ".lab" / "tmp")
        self.assertTrue(temp.is_dir())
        self.assertEqual((workspace / ".lab/tools/tempctl.py").read_bytes(), (HERE / "tempctl.py").read_bytes())
        # Running isolate again is idempotent and does not clear user scratch.
        (temp / "keep.txt").write_text("x", "utf8")
        candidate.isolate(workspace, env)
        self.assertEqual((temp / "keep.txt").read_text("utf8"), "x")

    def test_clean_removes_only_scratch_and_preserves_project_exports_evidence(self):
        workspace, temp = make_workspace(self.root)
        preserved = {
            workspace / "main.py": b"print(42)",
            workspace / "data.csv": b"raw,business\n1,2\n",
            workspace / "exports/chart.png": b"business export",
            workspace / "screenshots/required.png": b"required evidence",
            workspace / "notes.md": b"business record",
            workspace / ".opencode/data/cache/verification/hash/v-1/manifest.json": b'{"verdict":"passed"}',
            workspace / ".opencode/session.json": b"session evidence",
            workspace / "AGENTS.md": b"instructions",
            workspace / ".lab/tools/tempctl.py": (HERE / "tempctl.py").read_bytes(),
        }
        for path, content in preserved.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        (temp / "probe.py").write_text("print(1)", "utf8")
        nested = temp / "drafts/deep"
        nested.mkdir(parents=True)
        (nested / "draft.txt").write_bytes(b"scratch")
        result = tempctl.clean_task_temp(workspace)
        self.assertEqual(result["temp"], str(temp))
        self.assertIn("probe.py", result["removed"])
        self.assertIn("drafts/deep/draft.txt", result["removed"])
        self.assertFalse((temp / "probe.py").exists())
        self.assertFalse((temp / "drafts").exists())
        self.assertTrue(temp.is_dir())
        for path, content in preserved.items():
            self.assertTrue(path.is_file(), path)
            self.assertEqual(path.read_bytes(), content, path)
        # Idempotent empty cleanup.
        self.assertEqual(tempctl.clean_task_temp(workspace)["removed"], [])

    def test_clean_one_named_relative_entry(self):
        workspace, temp = make_workspace(self.root)
        (temp / "keep.txt").write_text("keep", "utf8")
        old = temp / "old/sub"
        old.mkdir(parents=True)
        (old / "a.txt").write_text("old", "utf8")
        result = tempctl.clean_task_temp(workspace, "old/sub/a.txt")
        self.assertEqual(result["removed"], ["old/sub/a.txt"])
        self.assertTrue(old.is_dir())
        self.assertEqual(tempctl.clean_task_temp(workspace, "old")["removed"], ["old", "old/sub"])
        self.assertFalse((temp / "old").exists())
        self.assertTrue((temp / "keep.txt").exists())
        missing = tempctl.clean_task_temp(workspace, "absent/item")
        self.assertTrue(missing["missing"])
        self.assertFalse((workspace / "main.py").exists())

    def test_traversal_absolute_drive_and_stream_paths_are_refused(self):
        workspace, temp = make_workspace(self.root)
        outside = self.root / "outside.txt"
        outside.write_text("protected", "utf8")
        scratch = temp / "nested/keep.txt"
        scratch.parent.mkdir()
        scratch.write_text("temporary", "utf8")
        bad = ["", ".", "..", "../outside.txt", "..\\outside.txt", "nested/../../outside.txt",
               "nested\\..\\..\\outside.txt", "/outside.txt", "\\outside.txt", str(outside),
               str(outside).replace("\\", "/"), "C:outside.txt", "C:/outside.txt",
               "\\\\server\\share\\outside.txt", "//server/share/outside.txt",
               "nested//keep.txt", "nested/./keep.txt", "nested:stream", "bad\0name"]
        for target in bad:
            with self.subTest(target=target):
                with self.assertRaises(tempctl.UnsafeMaterial):
                    tempctl.clean_task_temp(workspace, target)
        self.assertEqual(outside.read_text("utf8"), "protected")
        self.assertEqual(scratch.read_text("utf8"), "temporary")

    def test_junction_inside_scratch_rejects_whole_cleanup(self):
        workspace, temp = make_workspace(self.root)
        outside = self.root / "outside"
        outside.mkdir()
        sentinel = outside / "keep.txt"
        sentinel.write_text("original", "utf8")
        scratch = temp / "draft.txt"
        scratch.write_text("temporary", "utf8")
        link = temp / "escape"
        make_junction(link, outside)
        with self.assertRaises(tempctl.UnsafeMaterial):
            tempctl.clean_task_temp(workspace)
        self.assertEqual(sentinel.read_text("utf8"), "original")
        self.assertTrue(scratch.exists(), "preflight must fail before deleting any target")
        self.assertTrue(os.path.lexists(link))
        # A nested junction inside a directory is also detected before deletion.
        nested = temp / "nested"
        nested.mkdir()
        (nested / "inner.txt").write_text("temporary", "utf8")
        inner = nested / "escape"
        make_junction(inner, outside)
        with self.assertRaises(tempctl.UnsafeMaterial):
            tempctl.clean_task_temp(workspace)
        self.assertEqual(sentinel.read_text("utf8"), "original")
        self.assertTrue((nested / "inner.txt").exists())
        self.assertTrue(os.path.lexists(inner))

    def test_file_symlink_inside_scratch_rejected_when_supported(self):
        workspace, temp = make_workspace(self.root)
        outside = self.root / "secret.txt"
        outside.write_text("original", "utf8")
        link = temp / "link.txt"
        try:
            os.symlink(outside, link)
        except OSError as error:
            self.skipTest(f"Windows symlink creation is unavailable to this account: {error}")
        with self.assertRaises(tempctl.UnsafeMaterial):
            tempctl.clean_task_temp(workspace)
        self.assertEqual(outside.read_text("utf8"), "original")
        self.assertTrue(os.path.lexists(link))

    def test_scratch_directory_itself_as_junction_is_refused(self):
        workspace = self.root / "002-minimal"
        workspace.mkdir()
        (workspace / ".lab/tools").mkdir(parents=True)
        (workspace / ".lab/tools/tempctl.py").write_bytes((HERE / "tempctl.py").read_bytes())
        outside = self.root / "outside-dir"
        outside.mkdir()
        sentinel = outside / "keep.txt"
        sentinel.write_text("original", "utf8")
        make_junction(workspace / ".lab/tmp", outside)
        with self.assertRaises(tempctl.UnsafeMaterial):
            tempctl.clean_task_temp(workspace)
        with self.assertRaises(tempctl.UnsafeMaterial):
            tempctl.inventory_task_temp(workspace)
        self.assertEqual(sentinel.read_text("utf8"), "original")

    def test_installed_cli_is_bound_to_owning_task_not_cwd_or_foreign_target(self):
        first, temp1 = make_workspace(self.root, "001-meter")
        second, temp2 = make_workspace(self.root, "002-minimal")
        helper = first / ".lab/tools/tempctl.py"
        (temp1 / "one.txt").write_text("one", "utf8")
        (temp2 / "two.txt").write_text("two", "utf8")
        def invoke(args, cwd=first):
            proc = subprocess.run([sys.executable, "-B", str(helper), *args], cwd=str(cwd),
                                  capture_output=True, text=True, encoding="utf8", timeout=20)
            return proc.returncode, json.loads(proc.stdout)
        code, status = invoke(["status"])
        self.assertEqual((code, status["ok"], status["temp"]), (0, True, str(temp1)))
        self.assertEqual([item["path"] for item in status["entries"]], ["one.txt"])
        # Lying about --workspace or changing cwd cannot point cleanup at task 2.
        code, refused = invoke(["--workspace", str(second), "clean"], cwd=second)
        self.assertEqual((code, refused["ok"], "own workspace" in refused["error"]), (2, False, True))
        self.assertTrue((temp2 / "two.txt").exists())
        code, cleaned = invoke(["clean"], cwd=second)
        self.assertEqual((code, cleaned["ok"], cleaned["removed"]), (0, True, ["one.txt"]))
        self.assertFalse((temp1 / "one.txt").exists())
        self.assertEqual((temp2 / "two.txt").read_text("utf8"), "two")
        code, listed = invoke(["list"])
        self.assertEqual((code, listed["entries"]), (0, []))
        # Unsafe link reports JSON failure and keeps outside file untouched.
        outside = self.root / "outside"
        outside.mkdir()
        sentinel = outside / "keep.txt"
        sentinel.write_text("safe", "utf8")
        make_junction(temp1 / "escape", outside)
        code, refused = invoke(["clean"])
        self.assertEqual((code, refused["ok"]), (2, False))
        self.assertEqual(sentinel.read_text("utf8"), "safe")
        self.assertTrue(os.path.lexists(temp1 / "escape"))

    def test_cache_cleanup_is_scoped_locked_and_repeatable(self):
        batch = self.root / "lab-20261201-120000"
        batch.mkdir()
        (batch/".lock").touch()
        task = {"id":"001-test", "status":"exited"}
        run.save(batch, dict(tasks=[task]))
        runtime = batch/".runtime"/task["id"]
        removable = ["data/cache/browser/EBWebView/cache.bin", "tmp/.bun-123-abc.dll",
                     "cache/opencode/bin/ripgrep/version/rg.exe"]
        retained = ["data/cache/verification/a/manifest.json", "data/export.csv", "tmp/other.dll",
                    "events.jsonl", "cache/opencode/bin/ripgrep/version/other.exe"]
        for relative in removable + retained:
            path = runtime/relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"payload")
        self.assertEqual(retire.clean_cache(batch)["files"], 2)
        (runtime/"data/cache/browser/.corig-cache").write_bytes(b"CoRig")
        self.assertEqual(retire.clean_cache(batch)["bytes"], 21)
        with (batch/".lock").open("r+b") as lock:
            self.assertTrue(run.acquire(lock))
            with self.assertRaisesRegex(ValueError, "locked"):retire.clean_cache(batch, True)
        (batch/".keep").touch()
        with self.assertRaisesRegex(ValueError, "Protected"):retire.clean_cache(batch, True)
        (batch/".keep").unlink()
        run.save(batch, dict(tasks=[dict(task,status="queued")]))
        with self.assertRaisesRegex(ValueError, "Unfinished"):retire.clean_cache(batch, True)
        run.save(batch, dict(tasks=[task]))
        target = self.root/"outside"
        target.mkdir()
        link = runtime/"tmp/foreign"
        make_junction(link,target)
        with self.assertRaises(tempctl.UnsafeMaterial):retire.clean_cache(batch, True)
        os.rmdir(link)
        self.assertTrue(all((runtime/p).is_file() for p in removable))
        self.assertEqual(retire.clean_cache(batch, True)["files"], 3)
        self.assertTrue(all(not (runtime/p).exists() for p in removable))
        self.assertTrue(all((runtime/p).read_bytes()==b"payload" for p in retained))
        self.assertEqual(retire.clean_cache(batch, True)["files"], 0)

    def test_retire_excludes_only_designated_scratch_from_archive(self):
        archive = self.root / "archive"
        old = archive / "lab-20260101-000000"
        new = archive / "lab-20260102-000000"
        for batch in (old, new):
            task = batch / "001-test"
            task.mkdir(parents=True)
            (batch / ".lock").touch()
            run.save(batch, dict(tasks=[dict(id="001-test", status="exited")]))
            (task / "main.py").write_text("print(42)", "utf8")
        task = old / "001-test"
        (task / ".lab/tmp/drafts").mkdir(parents=True)
        (task / ".lab/tmp/drafts/scratch.py").write_text("scratch", "utf8")
        (task / ".lab/tools").mkdir(parents=True)
        (task / ".lab/tools/tempctl.py").write_bytes((HERE / "tempctl.py").read_bytes())
        (task / "exports").mkdir()
        (task / "exports/chart.png").write_bytes(b"png")
        result = retire.retire(old, True)
        self.assertTrue(result["retired"])
        with ZipFile(old / "sources.zip") as saved:
            names = set(saved.namelist())
            self.assertIn("001-test/main.py", names)
            self.assertIn("001-test/exports/chart.png", names)
            self.assertIn("001-test/.lab/tools/tempctl.py", names)
            self.assertFalse(any(".lab/tmp" in name for name in names), names)


class PolicyAndNeutralityTests(unittest.TestCase):
    def test_permissions_protect_helper_allow_scratch_and_deny_shell_deletion(self):
        with TemporaryDirectory(prefix="b11-policy-", dir=EVIDENCE_TMP) as holder:
            workspace = Path(holder) / "001-meter"
            workspace.mkdir()
            tempctl.prepare_task_temp(workspace)
            policy = permissions.rules(folder=workspace)
            absolute = workspace.resolve().as_posix()
            expected_allow = {"action": "edit", "resource": absolute + "/.lab/tmp/*", "effect": "allow"}
            self.assertIn(expected_allow, policy)
            self.assertIn(dict(action="edit", resource=absolute + "/.lab/tools/*", effect="deny"), policy)
            self.assertIn(dict(action="edit", resource=".lab/tools/*", effect="deny"), policy)
            self.assertLess(policy.index(expected_allow),
                            policy.index(dict(action="edit", resource=absolute + "/.lab/tools/*", effect="deny")))
            for command in ("powershell*", "pwsh*", "Remove-Item*", "*;*", "*&*", "*|*", "*>*", "*`*", "*$(*"):
                self.assertIn(dict(action="shell", resource=command, effect="deny"), policy)
            for command in ("python .lab/tools/tempctl.py clean", "python .lab/tools/tempctl.py status"):
                self.assertIn(dict(action="shell", resource=command, effect="allow"), policy)
            # All deny hardening follows every grant; the effective OpenCode check is in test_lab.py.
            last_allow = max(index for index, row in enumerate(policy) if row["effect"] == "allow")
            first_hardening = policy.index(dict(action="shell", resource="powershell*", effect="deny"))
            self.assertLess(last_allow, first_hardening)
            self.assertTrue(all(row["effect"] == "deny" for row in policy[first_hardening:]))
            self.assertFalse(any(row["action"] == "shell" and row["effect"] == "allow"
                                 and row["resource"].split()[0] in ("powershell", "pwsh", "cmd", "git", "del", "rm")
                                 for row in policy))

    def test_agents_template_stays_neutral_work_environment_only(self):
        template = (HERE / "AGENTS.template.md").read_text("utf8")
        headings = [line for line in template.splitlines() if line.startswith("#")]
        self.assertEqual(headings, ["# 工作环境", "# 使用反馈"])
        for phrase in ("CORIG_LAB_TEMP", ".lab/tmp", "python .lab/tools/tempctl.py clean",
                       "实际执行和验证只使用离线样本或模拟设备", "使用指定的 CoRig"):
            self.assertIn(phrase, template)
        forbidden = ("界面", "布局", "设计建议", "实现建议", "评分", "验收标准", "验证步骤", "验证方法",
                     "响应式", "宽窄", "优先复用", "美观", "视觉", "先读", "策略", "测试", "检查", "截图")
        self.assertEqual([word for word in forbidden if word in template], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
