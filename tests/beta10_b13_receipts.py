"""Beta 10 final P0-1 query projections, receipt counts and CLI transport checks.

Run: python -B tests/beta10_b13_receipts.py [ISOLATED_KIT]
Optional CORIG_P01_EVIDENCE=DIR saves raw outputs and matrix summaries.
Only disposable copies and per-test temporary homes are used. No installation,
release, Git write, real hardware, Lab AI run or external model request occurs.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
_DEFAULT = ROOT / "build/verification/b10-final-rework/evidence/P0-1/kit"
_argv = sys.argv[1:]
KIT = Path(_argv.pop(0)).resolve() if _argv and not _argv[0].startswith("-") else Path(os.environ.get("CORIG_TEST_KIT", _DEFAULT)).resolve()
sys.argv[1:] = _argv
EXE = KIT / "corig.exe"
OUT = Path(os.environ["CORIG_P01_EVIDENCE"]).resolve() if os.environ.get("CORIG_P01_EVIDENCE") else None
if OUT is not None:
    OUT.mkdir(parents=True, exist_ok=True)


def clean_env(home, extra=None):
    env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
    for name, sub in (("LOCALAPPDATA", "local"), ("APPDATA", "roaming"), ("TEMP", "temp"), ("TMP", "temp")):
        folder = Path(home) / "env" / sub
        folder.mkdir(parents=True, exist_ok=True)
        env[name] = str(folder)
    env["PYTHONUTF8"] = "1"
    if extra:
        env.update(extra)
    return env


def invoke(args, *, env, cwd, input=None, timeout=120):
    return subprocess.run([str(EXE), *map(str, args)], input=input, capture_output=True, env=env, cwd=cwd, timeout=timeout)


def decode(proc):
    return json.loads(proc.stdout.decode("utf8"))


def save(name, proc, meta=None):
    if OUT is None:
        return
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(proc.stdout)
    Path(str(path) + ".stderr").write_bytes(proc.stderr)
    if meta is not None:
        Path(str(path) + ".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf8")


def assert_page(test, page, expected_rows, *, summary=False):
    test.assertEqual(set(page), {"total", "start", "returned", "remaining", "items"})
    test.assertEqual(page["total"], len(expected_rows))
    test.assertEqual(page["start"], 0)
    test.assertEqual(page["returned"], len(page["items"]))
    test.assertEqual(page["remaining"], len(expected_rows) - len(page["items"]))
    if summary:
        return
    test.assertEqual(page["items"], expected_rows[:len(page["items"])])


class QueryProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="corig-p01-query-", ignore_cleanup_errors=True)
        cls.home = Path(cls.tmp.name)
        cls.env = clean_env(cls.home, {"CORIG_DATA": str(cls.home / "corig-data")})
        cls.project = cls.home / "minimal-loopback"
        shutil.copytree(ROOT / "tests/fixtures/minimal-loopback", cls.project)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_cli(self, *args, env=None, input=None, timeout=120):
        return invoke(args, env=env or self.env, cwd=self.home, input=input, timeout=timeout)

    def ok(self, *args):
        p = self.run_cli(*args)
        self.assertEqual(p.returncode, 0, p.stderr[:600])
        self.assertEqual(p.stderr, b"")
        return p, decode(p)

    def test_describe_targets_multi_unknown_and_paging(self):
        names = ("ui.plot", "ui.select", "ui.plot", "no-such-contract")
        p, page = self.ok("describe", *names, "--targets", "--summary-only", "--slice", "1", "2")
        save("queries/describe-slice.json", p)
        self.assertEqual((page["total"], page["start"], page["returned"], page["remaining"]), (3, 1, 2, 0))
        self.assertEqual(len(page["items"]), 2)
        self.assertEqual(page["items"][0]["name"], "select")
        self.assertEqual(page["items"][1]["name"], "no-such-contract")
        self.assertEqual(page["items"][1]["error"], "unknown")
        self.assertIsInstance(page["items"][1]["suggestions"], list)
        p, first = self.ok("describe", "ui.plot", "--targets", "--summary-only")
        save("queries/describe-plot-targets.json", p)
        row = first["items"][0]
        self.assertEqual((first["total"], first["start"], first["returned"], first["remaining"]), (1, 0, 1, 0))
        self.assertEqual(row["name"], "plot")
        for key in ("signature", "events", "targets", "omitted_fields"):
            self.assertIn(key, row)
        self.assertIsInstance(row["targets"], dict)
        self.assertIn("single plot", row["targets"])
        self.assertTrue(row["targets_truncated"])
        self.assertTrue(any("omit --summary-only for full" in value for value in row["targets"].values()))
        self.assertIn("help", row["omitted_fields"])
        self.assertIn("limitations", row["omitted_fields"])
        self.assertNotIn("help", row)
        self.assertNotIn("limitations", row)
        p, beyond = self.ok("describe", "ui.plot", "--summary-only", "--slice", "10", "5")
        self.assertEqual((beyond["total"], beyond["start"], beyond["returned"], beyond["remaining"], beyond["items"]), (1, 10, 0, 0, []))

    def test_capabilities_find_examples_catalog_shapes(self):
        _, caps = self.ok("capabilities")
        p, projected = self.ok("capabilities", "--summary-only", "--slice", "1", "2")
        save("queries/capabilities-summary.json", p)
        self.assertEqual(projected["version"], caps["version"])
        self.assertEqual(projected["modes"], caps["modes"])
        self.assertIsInstance(projected["modes"], dict)
        for key in ("ui", "runtime", "review"):
            page = projected[key]
            self.assertEqual(page["start"], 1)
            self.assertEqual(page["returned"], len(page["items"]))
            self.assertEqual(page["total"], len(caps[key]))
            self.assertEqual(page["items"], caps[key][1:3])
            self.assertEqual(page["remaining"], max(0, page["total"] - 1 - page["returned"]))
        _, default_summary = self.ok("capabilities", "--summary-only")
        self.assertEqual(default_summary["modes"], caps["modes"])
        self.assertEqual((default_summary["ui"]["start"], default_summary["ui"]["returned"]), (0, min(20, len(caps["ui"]))))
        for command, base in ((("find", "plot"), None), (("examples",), None)):
            _, full = self.ok(*command)
            p, page = self.ok(*command, "--summary-only", "--slice", "0", "2")
            save("queries/" + command[0] + "-summary.json", p)
            for key, values in full.items():
                if isinstance(values, list):
                    self.assertEqual(page[key]["items"], values[:2])
                    self.assertEqual((page[key]["total"], page[key]["start"], page[key]["returned"]), (len(values), 0, min(2, len(values))))
                    self.assertEqual(page[key]["remaining"], max(0, len(values) - page[key]["returned"]))
        _, catalog = self.ok("ui", "catalog")
        p, tail = self.ok("ui", "catalog", "--summary-only", "--slice", "90", "20")
        save("queries/ui-catalog-tail.json", p)
        self.assertEqual((tail["total"], tail["start"], tail["returned"], tail["remaining"]), (len(catalog), 90, max(0, len(catalog) - 90), 0))
        self.assertEqual(tail["items"], catalog[90:])
        p, all_rows = self.ok("ui", "catalog", "--slice", "0", "100000")
        self.assertEqual((all_rows["returned"], all_rows["remaining"], all_rows["items"]), (len(catalog), 0, catalog))

    def test_inspect_profile_check_diagnose_special_projection(self):
        _, full_inspect = self.ok("inspect", "ui.plot")
        p, compact = self.ok("inspect", "ui.plot", "--summary-only")
        save("queries/inspect-static-summary.json", p)
        self.assertEqual(compact["name"], full_inspect["name"])
        self.assertEqual(compact["signature"], full_inspect["signature"])
        self.assertEqual(compact["events"], full_inspect["events"])
        self.assertIn("omitted_fields", compact)
        for key in ("help", "limitations"):
            self.assertNotIn(key, compact)
        _, resolved = self.ok("profile", "resolve", "quick")
        for extra in (("--summary-only",), ("--summary-only", "--slice", "0", "2")):
            p, same = self.ok("profile", "resolve", "quick", *extra)
            self.assertEqual(same, resolved)
            self.assertIsInstance(same["locales"], list)
        _, profiles = self.ok("profile", "list")
        p, listed = self.ok("profile", "list", "--summary-only", "--slice", "0", "1")
        save("queries/profile-list-summary.json", p)
        self.assertEqual(listed["default"], profiles["default"])
        self.assertEqual(listed["profiles"]["items"], profiles["profiles"][:1])
        self.assertEqual(listed["profiles"]["total"], len(profiles["profiles"]))
        self.assertEqual(listed["profiles"]["start"], 0)
        self.assertEqual(listed["profiles"]["returned"], min(1, len(profiles["profiles"])))
        for command in (("check", str(self.project)), ("diagnose", str(self.project))):
            full_proc, full = self.ok(*command)
            p, compact = self.ok(*command, "--summary-only", "--slice", "0", "2")
            save("queries/" + command[0] + "-summary.json", p)
            for key, value in full.items():
                if isinstance(value, list):
                    self.assertEqual(compact[key]["total"], len(value))
                    self.assertEqual(compact[key]["start"], 0)
                    self.assertEqual(compact[key]["items"], value[:2])
                    self.assertEqual(compact[key]["returned"], len(compact[key]["items"]))
                    self.assertEqual(compact[key]["remaining"], max(0, len(value) - len(compact[key]["items"])))
                else:
                    self.assertEqual(compact[key], value)

    def test_invalid_projection_inputs_are_structured(self):
        cases = [
            (("describe", "ui.plot", "--slice", "-1", "1"), 1, "invalid_slice", "describe"),
            (("capabilities", "--slice", "0", "0"), 1, "invalid_slice", "capabilities"),
            (("find", "plot", "--slice", "0", "-1"), 1, "invalid_slice", "find"),
            (("examples", "--slice", "x", "2"), 2, "UsageError", "examples"),
            (("ui", "catalog", "--slice", "0"), 2, "UsageError", "ui"),
        ]
        for args, expected_rc, code, operation in cases:
            with self.subTest(args=args):
                p = self.run_cli(*args)
                save("queries/invalid-" + "-".join(args[1:]).replace("/", "_") + ".json", p)
                self.assertEqual(p.returncode, expected_rc, (p.stdout, p.stderr))
                self.assertEqual(p.stdout, b"")
                error = json.loads(p.stderr.decode("utf8"))
                self.assertEqual(error["code"], code)
                self.assertEqual(error["operation"], operation)
                self.assertTrue(error["error"])
                if code == "invalid_slice":
                    self.assertEqual(error["option"], "--slice")
                    expected=[0, 0] if args[0] == "capabilities" else ([-1, 1] if args[3] == "-1" else [0, -1])
                    self.assertEqual(error["object"], expected)
                    self.assertIn("START >= 0", error["allowed"])
                    self.assertIn("COUNT > 0", error["allowed"])
                    self.assertIn("--slice 0 20", error["correction"])
        p = self.run_cli("ui", "review", self.project, "--summary-only")
        self.assertEqual(p.returncode, 1)
        self.assertEqual(p.stdout, b"")
        error = json.loads(p.stderr.decode("utf8"))
        self.assertEqual((error["code"], error["object"]), ("projection_unavailable", "review"))
        self.assertIn("corig ui tree", error["allowed"])
        p = self.run_cli("describe", "ui.plot", "--slice", "0", "9999")
        page = json.loads(p.stdout)
        self.assertEqual((page["returned"], page["remaining"], page["start"]), (page["total"], 0, 0))


class LiveProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="corig-p01-live-", ignore_cleanup_errors=True)
        cls.home = Path(cls.tmp.name)
        cls.env = clean_env(cls.home)
        cls.app_file = cls.home / "fixture_controls.py"
        cls.app_file.write_text('from corig import App, ui' + chr(10) +
            'app=App("B13 receipts",theme_switch=False,window=ui.window(width=1020,height=640))' + chr(10) +
            'gain=ui.number("Gain",name="gain",value=2.0,min=0,max=10)' + chr(10) +
            'mode=ui.select("Mode",{"auto":"Auto","step":"Step"},name="mode")' + chr(10) +
            'note=ui.text("备注",name="note",value="正常")' + chr(10) +
            'start=ui.button("Start",name="start")' + chr(10) +
            'app.show(ui.column(gain,mode,note,start))' + chr(10) + 'app.run()' + chr(10), "utf8")
        launched = invoke(("run", str(cls.app_file), "--hidden"), env=cls.env, cwd=cls.home, timeout=40)
        assert launched.returncode == 0, (launched.stdout, launched.stderr)
        cls.app = json.loads(launched.stdout)["app"]

    @classmethod
    def tearDownClass(cls):
        try:
            invoke(("stop", "--app", cls.app), env=cls.env, cwd=cls.home, timeout=20)
        finally:
            cls.tmp.cleanup()

    def run_cli(self, *args, env=None, timeout=60):
        return invoke(args, env=env or self.env, cwd=self.home, timeout=timeout)

    def query(self, *args):
        p = self.run_cli(*args)
        self.assertEqual(p.returncode, 0, p.stderr[:800])
        self.assertEqual(p.stderr, b"")
        return p, decode(p)

    def test_tree_summary_keeps_nested_state_and_pages(self):
        _, full = self.query("ui", "tree", "--app", self.app)
        p, part = self.query("ui", "tree", "--app", self.app, "--summary-only", "--slice", "0", "1")
        save("live/tree-summary-slice.json", p)
        for key in ("panels", "locale", "theme", "language", "pixel_ratio", "layoutVersion", "revision"):
            self.assertEqual(part[key], full[key])
        self.assertEqual(part["size"], full["size"])
        self.assertIsInstance(part["size"], list)
        readability = part["measurements"]
        self.assertIsInstance(readability, dict)
        self.assertEqual(readability["version"], full["measurements"]["version"])
        self.assertIn("items_detail", readability)
        self.assertEqual(len(readability["items"]), len(full["measurements"]["items"]))
        self.assertNotIn("usability", full)
        self.assertNotIn("advice", full)
        for compact, original in zip(readability["items"], full["measurements"]["items"]):
            for key in ("id", "component", "region", "code", "reason_code", "recoverable"):
                self.assertEqual(compact[key], original[key])
            self.assertNotIn("effective", compact)
            self.assertIn("effective", compact["omitted_fields"])
        controls = part["controls"]
        self.assertEqual((controls["total"], controls["start"], controls["returned"], controls["remaining"]), (len(full["controls"]), 0, 1, len(full["controls"]) - 1))
        first = controls["items"][0]
        for key in ("id", "kind", "label", "visible", "mounted", "offscreen", "rect", "locked", "covered", "reason", "value",
                    "visibility", "expected_visible", "business_state", "operable", "operability", "coverage"):
            self.assertEqual(first[key], full["controls"][0][key])
        self.assertNotIn("computed_style", first)
        self.assertIn("computed_style", first["omitted_fields"])
        for key in ("warnings", "unverified", "unverified_reasons", "not_active", "inactive_tabs", "active_tabs", "tabs", "issues", "composites"):
            self.assertEqual(part[key]["total"], len(full[key]))
            self.assertEqual(part[key]["items"], full[key][:1])
        self.assertEqual(part["controls"]["total"], len(full["controls"]))
        self.assertEqual(part["controls"]["items"][0]["id"], full["controls"][0]["id"])
        p, default_summary = self.query("ui", "tree", "--app", self.app, "--summary-only")
        self.assertEqual(default_summary["controls"]["returned"], min(20, len(full["controls"])))
        self.assertEqual(default_summary["controls"]["remaining"], max(0, len(full["controls"]) - 20))
        _, raw_slice = self.query("ui", "tree", "--app", self.app, "--slice", "1", "2")
        self.assertEqual(raw_slice["controls"]["items"], full["controls"][1:3])
        self.assertEqual(raw_slice["measurements"], full["measurements"])
        self.assertEqual(raw_slice["size"], full["size"])

    def test_live_inspect_and_check_preserve_maps_and_errors(self):
        _, full = self.query("inspect", "--app", self.app)
        p, compact = self.query("inspect", "--app", self.app, "--summary-only", "--slice", "0", "1")
        save("live/inspect-summary.json", p)
        self.assertLess(len(p.stdout), 2048)
        for key in ("app", "title", "pid", "host", "view", "hwnd", "visible", "minimized", "shows", "activations", "language", "mode", "elapsed_ms", "value"):
            self.assertEqual(compact[key], full[key])
        for key in ("appearance", "render", "display_errors", "observation", "resources"):
            self.assertEqual(compact[key], full[key])
            self.assertIsInstance(compact[key], dict)
        self.assertEqual(compact["actions"]["items"], full["actions"][:1])
        self.assertEqual(compact["actions"]["total"], len(full["actions"]))
        self.assertEqual(compact["actions"]["remaining"], len(full["actions"]) - 1)
        self.assertEqual(compact["windows"]["items"], full["windows"][:1])
        self.assertEqual(set(compact["interfaces"]), set(full["interfaces"]))
        for name, interface in compact["interfaces"].items():
            original = full["interfaces"][name]
            self.assertEqual(interface["signature"], original["signature"])
            self.assertNotIn("description", interface)
            self.assertEqual(interface["description_chars"], len(original["description"]))
        p, summary_all = self.query("inspect", "--app", self.app, "--summary-only")
        self.assertLess(len(p.stdout), 2048)
        self.assertEqual(summary_all["actions"]["returned"], len(full["actions"]))
        self.assertEqual(summary_all["display_errors"], full["display_errors"])
        _, raw = self.query("inspect", "--app", self.app, "--slice", "0", "2")
        self.assertEqual(raw["actions"]["items"], full["actions"][:2])
        self.assertEqual(raw["interfaces"], full["interfaces"])
        p, checked = self.query("ui", "check", "--app", self.app, "--summary-only", "--slice", "0", "1")
        save("live/ui-check-summary.json", p)
        self.assertTrue(checked["ok"])
        self.assertEqual(checked["panel_states"], {})
        self.assertEqual(set(checked["measurements"]), {"version", "items", "items_detail"})
        self.assertNotIn("usability", checked)
        self.assertNotIn("advice", checked)
        self.assertEqual(checked["issues"]["total"], 0)
        for key in ("warnings", "unverified", "unverified_reasons", "not_active", "inactive_tabs"):
            self.assertEqual(set(checked[key]), {"total", "start", "returned", "remaining", "items"})

    def test_projection_rejected_before_live_action(self):
        before = self.query("ui", "tree", "--app", self.app)[1]
        p = self.run_cli("ui", "click", "start", "--app", self.app, "--summary-only")
        self.assertEqual(p.returncode, 1)
        self.assertEqual(p.stdout, b"")
        error = json.loads(p.stderr.decode("utf8"))
        self.assertEqual((error["code"], error["object"]), ("projection_unavailable", "click"))
        after = self.query("ui", "tree", "--app", self.app)[1]
        self.assertEqual(after["revision"], before["revision"])
        self.assertEqual(after["controls"], before["controls"])

    def test_native_python_cli_and_persistent_session_agree(self):
        python_env = dict(self.env, CORIG_PYTHON_CLI="1")
        for args in (("ui", "tree", "--app", self.app), ("inspect", "--app", self.app),
                     ("ui", "tree", "--app", self.app, "--summary-only", "--slice", "0", "1"),
                     ("inspect", "--app", self.app, "--summary-only", "--slice", "0", "2"),
                     ("ui", "check", "--app", self.app, "--summary-only")):
            with self.subTest(args=args):
                native = self.run_cli(*args)
                python = self.run_cli(*args, env=python_env)
                self.assertEqual((native.returncode, python.returncode), (0, 0), (native.stderr[:300], python.stderr[:300]))
                self.assertEqual(native.stderr, b"")
                self.assertEqual(python.stderr, b"")
                self.assertEqual(json.loads(native.stdout), json.loads(python.stdout))
        for args in (("describe", "ui.plot", "--targets", "--summary-only", "--slice", "0", "1"),
                     ("capabilities", "--summary-only", "--slice", "0", "2"),
                     ("find", "plot", "--summary-only", "--slice", "0", "1"),
                     ("examples", "--summary-only", "--slice", "0", "1"),
                     ("ui", "catalog", "--summary-only", "--slice", "0", "2")):
            with self.subTest(discovery=args):
                native = self.run_cli(*args)
                python = self.run_cli(*args, env=python_env)
                self.assertEqual((native.returncode, python.returncode), (0, 0), (native.stderr[:300], python.stderr[:300]))
                self.assertEqual(json.loads(native.stdout), json.loads(python.stdout))
        for route, env in (("native", self.env), ("python", python_env)):
            p = self.run_cli("ui", "tree", "--bogus-option", env=env)
            self.assertEqual(p.returncode, 2, (route, p.stdout, p.stderr))
            self.assertEqual(p.stdout, b"")
            error = json.loads(p.stderr.decode("utf8"))
            self.assertEqual((error["code"], error["operation"]), ("UsageError", "ui"))
            self.assertIn("--bogus-option", error["error"])
            p = self.run_cli("describe", env=env)
            self.assertEqual(p.returncode, 2)
            self.assertEqual(json.loads(p.stderr.decode("utf8"))["code"], "UsageError")
        _, full = self.query("ui", "tree", "--app", self.app)
        commands = [{"id": "tree1", "op": "ui.tree"}, {"id": "inspect", "op": "inspect"},
                    {"id": "set", "op": "ui.set", "target": "note", "value": "持久会话"},
                    {"id": "tree2", "op": "ui.tree"}]
        for route, env in (("native", self.env), ("python", python_env)):
            if route == "python":
                restore = self.query("ui", "set", "note", "正常", "--app", self.app)
                self.assertEqual(restore[0].returncode, 0)
            current = self.query("ui", "tree", "--app", self.app)[1]
            payload = "".join(json.dumps(command, ensure_ascii=False) + "\n" for command in commands).encode("utf8")
            p = invoke(("session", "--app", self.app), env=env, cwd=self.home, input=payload, timeout=30)
            self.assertEqual(p.returncode, 0, (route, p.stderr[:600]))
            self.assertEqual(p.stderr, b"")
            save(f"live/session-{route}.jsonl", p)
            lines = [json.loads(line) for line in p.stdout.decode("utf8").splitlines()]
            self.assertEqual([line["id"] for line in lines], ["tree1", "inspect", "set", "tree2"])
            self.assertEqual(lines[0]["result"], current)
            self.assertEqual(lines[1]["result"]["app"], self.app)
            self.assertIs(lines[2]["result"]["ok"], True)
            self.assertGreater(lines[2]["result"]["revision"], current["revision"])
            changed = {row["id"]: row for row in lines[3]["result"]["controls"]}
            self.assertEqual(changed["note"]["value"], "持久会话")
            self.assertGreater(lines[3]["result"]["revision"], current["revision"])
        self.query("ui", "set", "note", "正常", "--app", self.app)
        _, restored = self.query("ui", "tree", "--app", self.app, "--summary-only", "--slice", "0", "10")
        self.assertEqual({row["id"]: row for row in restored["controls"]["items"]}["note"]["value"], "正常")


class StepsMatrixTests(unittest.TestCase):
    COUNTS = (0, 1, 8, 9, 24, 25, 100)
    MODES = (("default", []), ("summary-only", ["--summary-only"]), ("issues", ["--issues"]), ("details", ["--details"]))

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="corig-p01-matrix-", ignore_cleanup_errors=True)
        cls.home = Path(cls.tmp.name)
        cls.env = clean_env(cls.home)
        cls.apps = {}
        cls.apps["passed"] = cls.home / "passed.py"
        cls.apps["passed"].write_text('from corig import App, ui' + chr(10) +
            'app=App("P01 passed",theme_switch=False,window=ui.window(width=960,height=540))' + chr(10) +
            'note=ui.text("Note",name="note",value="normal")' + chr(10) + 'app.show(note)' + chr(10) + 'app.run()' + chr(10), "utf8")
        cls.apps["partial"] = cls.home / "partial.py"
        cls.apps["partial"].write_text('from corig import App, ui' + chr(10) +
            'app=App("P01 partial",theme_switch=False,window=ui.window(width=960,height=540))' + chr(10) +
            'note=ui.text("Note",name="note",value="normal")' + chr(10) +
            'hidden=ui.custom(name="hidden_panel",visible=False,height=80,html=\'<button data-corig-id="h">Hidden</button>\')' + chr(10) +
            'app.show(ui.column(note,hidden))' + chr(10) + 'app.run()' + chr(10), "utf8")
        cls.apps["failed"] = cls.apps["passed"]
        cls.rows = []

    @classmethod
    def tearDownClass(cls):
        if OUT is not None:
            (OUT / "matrix").mkdir(parents=True, exist_ok=True)
            (OUT / "matrix-summary.json").write_text(json.dumps(cls.rows, ensure_ascii=False, indent=2), "utf8")
        cls.tmp.cleanup()

    def steps_for(self, state, count):
        if state != "failed":
            if count == 0:
                return None, 0
            return [["state", "note.value", "normal"]] * count, count
        sent = count + 1
        rows = [["state", "note.value", "normal"]] * count
        rows.append(["value", "note.value", "intentionally-wrong"])
        return rows, sent

    def verify(self, state, count, mode, flags, *, evidence=None, label="first"):
        rows, sent = self.steps_for(state, count)
        args = ["verify", str(self.apps[state]), *flags]
        if evidence is not None:
            args += ["--evidence", str(evidence)]
        else:
            args += ["--size", "960x540"]
        payload = None
        if rows is not None and evidence is None:
            args += ["--steps", "-"]
            payload = json.dumps(rows, ensure_ascii=False).encode("utf8")
        p = invoke(args, env=self.env, cwd=self.home, input=payload, timeout=180)
        tag = f"{state}-{count:03}-{mode}-{label}"
        save(f"matrix/{tag}.json", p)
        try:
            doc = decode(p)
        except Exception as error:
            self.fail(f"{tag}: invalid JSON ({error}): stdout={p.stdout[:300]!r} stderr={p.stderr[:500]!r}")
        return p, doc, sent

    def assert_invariants(self, doc, state, count):
        self.assertEqual(doc["verdict"], state)
        self.assertRegex(doc["source_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(doc["complete"], state == "passed")
        self.assertEqual(doc["failed"], 1 if state == "failed" else 0)
        self.assertEqual(doc["state_trusted"], True)
        self.assertEqual(doc["execution_ok"], True)
        self.assertEqual(doc["steps_count"], count)
        self.assertEqual(doc["coverage"], {"passed": "complete", "partial": "partial", "failed": "partial"}[state])
        self.assertEqual(doc["unverified_count"], 0 if state == "passed" else 1)
        self.assertEqual(doc["not_covered_count"], 0)
        self.assertEqual(doc["issue_count"], 0)
        self.assertEqual(doc["failed"], len(doc.get("failures", [])))
        # Advisory unverified reasons are real coverage gaps, not noise to
        # suppress: a hidden custom panel is partial coverage; a failed
        # assertion is an unverified interaction.
        self.assertEqual(doc["unverified"], {"passed": [], "partial": ["hidden_panel"], "failed": ["interaction"]}[state])
        # A failed exercise step aborts before rendering: capture facts are
        # absent, not invented as False/0. Rendered successes and partial
        # reviews must publish both fields.
        if state in ("passed", "partial"):
            self.assertIsInstance(doc["capture_stable"], bool)
            self.assertIsInstance(doc["capture_retries"], int)
        else:
            self.assertNotIn("capture_stable", doc)
            self.assertNotIn("capture_retries", doc)
        self.assertIsInstance(doc["coverage_layers"], dict)

    def check_child(self, child, state, count, mode, manifest_child):
        steps = manifest_child.get("steps") or []
        self.assertEqual(len(steps), count)
        self.assertEqual(child["steps_count"], count)
        self.assertEqual(child["steps_count"], len(steps))
        self.assertEqual(child["verdict"], state)
        if mode == "summary-only":
            self.assertNotIn("steps", child)
        elif count == 0:
            # A pre-render interaction failure may carry its measured empty
            # list; a rendered zero-step review omits the empty list. Both
            # must still publish steps_count=0.
            self.assertIn(child.get("steps"), (None, []))
        elif mode == "details" or len(steps) < 8:
            self.assertEqual(child["steps"], steps)
        else:
            self.assertEqual(child["steps"], steps[:3])
            self.assertIn("--details", child["steps_detail"])
        for key in ("asserted", "unverified", "layers"):
            self.assertIn(key, child)
        full_asserted = manifest_child.get("asserted") or []
        self.assertEqual(len(full_asserted), count)
        if len(full_asserted) >= 8:
            self.assertEqual(child["asserted_count"], count)
            expected_asserted = full_asserted if mode == "details" else full_asserted[:3]
            self.assertEqual(child["asserted"], expected_asserted)
        else:
            self.assertEqual(child["asserted"], full_asserted)
            self.assertNotIn("asserted_count", child)
        if state in ("passed", "partial"):
            self.assertIs(child["capture_stable"], True)
            self.assertEqual(child["capture_retries"], 0)
        self.assertIsInstance(child["layers"], dict)
        if "source_sha256" in child:
            self.assertEqual(child["source_sha256"], manifest_child["source_sha256"])

    def test_matrix_all_counts_states_modes_fresh_and_evidence_recheck(self):
        oversized = []
        for state in ("passed", "partial", "failed"):
            for count in self.COUNTS:
                expected_rc = 1 if state == "failed" else 0
                first_docs = {}
                for mode, flags in self.MODES:
                    with self.subTest(state=state, count=count, mode=mode, phase="first"):
                        p, doc, sent = self.verify(state, count, mode, flags)
                        self.assertEqual(p.returncode, expected_rc, p.stderr[:400])
                        self.assertEqual(p.stderr, b"")
                        self.assert_invariants(doc, state, count)
                        evidence = doc.get("evidence")
                        self.assertTrue(evidence and Path(evidence).is_dir(), doc.get("failures"))
                        manifest = json.loads((Path(evidence) / "manifest.json").read_text("utf8"))
                        manifest_rows = manifest if isinstance(manifest, list) else manifest.get("reports", [manifest])
                        self.assertEqual(len(manifest_rows), 1)
                        manifest_child = manifest_rows[0]
                        self.assertEqual(len(manifest_child.get("steps") or []), count)
                        self.assertIn("layers", manifest_child)
                        self.assertEqual(doc["source_sha256"], manifest_child["source_sha256"])
                        if state == "passed" and mode in ("summary-only", "issues"):
                            self.assertEqual(doc.get("reports"), [])
                        else:
                            self.assertEqual(len(doc["reports"]), 1, (state, count, mode))
                            self.check_child(doc["reports"][0], state, count, mode, manifest_child)
                        self.assertEqual(doc.get("executed"), 1)
                        self.assertEqual(doc.get("reused"), False)
                        self.assertEqual(doc["report_mode"], "issues" if mode in ("summary-only", "issues") else "full")
                        size = len(p.stdout)
                        if mode != "details":
                            limit = {"passed": 2048, "partial": 4096, "failed": 8192}[state]
                            if size > limit:
                                oversized.append((state, count, mode, size, limit))
                        first_docs[mode] = (doc, evidence, manifest_child)
                        self.rows.append({"state": state, "count": count, "sent": sent, "mode": mode, "phase": "first",
                                          "returncode": p.returncode, "bytes": size, "steps_count": doc.get("steps_count"),
                                          "reports": len(doc.get("reports", [])), "evidence": evidence})
                    with self.subTest(state=state, count=count, mode=mode, phase="evidence"):
                        p, doc, _ = self.verify(state, count, mode, flags, evidence=first_docs[mode][1], label="evidence")
                        self.assertEqual(p.returncode, expected_rc, p.stderr[:400])
                        self.assertEqual(p.stderr, b"")
                        self.assert_invariants(doc, state, count)
                        self.assertEqual(doc.get("executed"), 0)
                        self.assertIs(doc.get("reused"), True)
                        self.assertEqual(doc.get("evidence"), first_docs[mode][1])
                        self.assertEqual(doc["source_sha256"], first_docs[mode][2]["source_sha256"])
                        if state == "passed" and mode in ("summary-only", "issues"):
                            self.assertEqual(doc.get("reports"), [])
                        else:
                            self.assertEqual(len(doc["reports"]), 1)
                            self.check_child(doc["reports"][0], state, count, mode, first_docs[mode][2])
                        recheck_size = len(p.stdout)
                        self.rows.append({"state": state, "count": count, "sent": self.steps_for(state, count)[1],
                                          "mode": mode, "phase": "evidence", "returncode": p.returncode, "bytes": len(p.stdout),
                                          "steps_count": doc.get("steps_count"), "reports": len(doc.get("reports", [])), "executed": 0})
                        if mode != "details":
                            limit = {"passed": 2048, "partial": 4096, "failed": 8192}[state]
                            if recheck_size > limit:
                                oversized.append((state, count, mode + ":evidence", recheck_size, limit))
                first_doc, evidence, manifest_child = first_docs["default"]
                comparison = ("source_sha256", "verdict", "complete", "coverage", "failed", "issue_count", "unverified",
                              "unverified_count", "not_covered_count", "not_covered", "state_trusted", "execution_ok",
                              "steps_count", "reviewed", "report_mode")
                for mode, flags in self.MODES[1:]:
                    with self.subTest(state=state, count=count, mode=mode, phase="same-evidence-cross-mode"):
                        p, doc, _ = self.verify(state, count, mode, flags, evidence=evidence, label="cross-"+mode)
                        self.assertEqual(p.returncode, expected_rc)
                        self.assertEqual(doc.get("executed"), 0)
                        for key in comparison:
                            if key == "report_mode":
                                continue
                            self.assertEqual(doc.get(key), first_doc.get(key), (state, count, mode, key))
                        if doc.get("reports") and first_doc.get("reports"):
                            self.assertEqual(doc["reports"][0]["layers"], first_doc["reports"][0]["layers"])
                self.rows.append({"state": state, "count": count, "mode": "cross-mode", "phase": "evidence"})
        self.assertEqual(oversized, [])

    def test_complementary_receipt_guards(self):
        rows, _ = self.steps_for("passed", 1)
        p = invoke(["verify", str(self.apps["passed"]), "--size", "960x540", "--summary-only", "--details", "--steps", "-"],
                   env=self.env, cwd=self.home, input=json.dumps(rows).encode("utf8"), timeout=180)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(p.stdout, b"")
        error = json.loads(p.stderr.decode("utf8"))
        self.assertIn("--summary-only or --details", error["error"])
        self.assertEqual((error["operation"], error["option"]), ("verify", "--summary-only"))
        save("matrix/guard-summary-details.json", p)
        p, doc, _ = self.verify("failed", 2, "default", ["--failure-page", "2"])
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("failures", doc)
        page = doc["failure_page"]
        self.assertEqual((page["number"], page["limit"]), (2, 10))
        self.assertEqual(page["total"], doc["failed"])
        self.assertEqual(page["entries"], [])

    def test_default_failure_page_is_hidden_only_as_an_explicit_page(self):
        # The synthetic fixture has one failure: no implicit page, and an out-of-range page keeps totals.
        p, doc, _ = self.verify("failed", 9, "default", ["--failure-page", "9"])
        self.assertEqual(p.returncode, 1)
        page = doc["failure_page"]
        self.assertEqual((page["number"], page["limit"], page["entries"]), (9, 10, []))
        self.assertEqual(page["total"], doc["failed"])


REAL_PROJECTS = Path(os.environ.get("CORIG_P01_PROJECTS", ROOT / "build/verification/b10-final-rework/evidence/P0-1/projects"))


def _diagnostic_rows(rows, fields=("code", "id", "region")):
    """Normalize public list[dict] diagnostics without changing their shape."""
    facts = [tuple(item.get(field) for field in fields)
             for item in (rows or []) if isinstance(item, dict)]
    return sorted(facts, key=lambda row: tuple("" if value is None else value for value in row))


@unittest.skipUnless(REAL_PROJECTS.is_dir(), "requires the copied authorized Hy/Muse projects")
class RealProjectReceiptTests(unittest.TestCase):
    """Exercise the real four Hy and four Muse copies without touching originals."""

    NAMES = ("hy1", "hy2", "hy3", "hy4", "muse2", "muse3", "muse5", "muse6")
    MODES = (("default", []), ("summary-only", ["--summary-only"]), ("issues", ["--issues"]))
    COMPARE = ("source_sha256", "verdict", "complete", "coverage", "failed", "issue_count", "unverified",
               "unverified_count", "not_covered", "not_covered_count", "state_trusted", "execution_ok",
               "failed_reports", "failed_pages", "failed_stages", "errors_count", "issue_types",
               "affected_pages", "affected_controls", "steps_count", "reviewed", "coverage_layers",
               "project_completion", "capture_stable", "capture_retries")

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="corig-p01-real-", ignore_cleanup_errors=True)
        cls.home = Path(cls.tmp.name)
        cls.env = clean_env(cls.home)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def invoke_project(self, name, *flags, evidence=None):
        args = ["verify", str(REAL_PROJECTS / name)]
        if evidence is not None:
            args += ["--evidence", evidence]
        args += list(flags)
        p = invoke(args, env=self.env, cwd=self.home, timeout=240)
        self.assertEqual(p.stderr, b"")
        doc = decode(p)
        self.assertRegex(doc["source_sha256"], r"^[0-9a-f]{64}$")
        expected = 1 if doc["verdict"] == "failed" else 0
        self.assertEqual(p.returncode, expected)
        label = "-".join((name, *(flag.strip("-") for flag in flags))) or name + "-default"
        save("real-tests/" + label + ".json", p)
        return p, doc

    def assert_receipt_size(self, name, mode, size, verdict):
        limit = {"passed": 2048, "partial": 4096, "failed": 8192}[verdict]
        self.assertLessEqual(size, limit, (name, mode, verdict, size, limit))

    def test_real_project_receipts_sizes_modes_and_diagnostics(self):
        for name in self.NAMES:
            with self.subTest(project=name):
                p, default = self.invoke_project(name)
                verdict = default["verdict"]
                self.assertIn(verdict, ("passed", "partial", "failed"))
                if name in ("hy1", "hy2", "hy3", "muse2", "muse5", "muse6"):
                    self.assertIn(verdict, ("passed", "partial"), default.get("failures"))
                self.assert_receipt_size(name, "default", len(p.stdout), verdict)
                self.assertEqual(default["executed"], 1)
                evidence = default["evidence"]
                manifest = json.loads((Path(evidence) / "manifest.json").read_text("utf8"))
                full_rows = manifest if isinstance(manifest, list) else manifest.get("reports", [manifest])
                self.assertEqual(len(full_rows), len(default["reports"]))
                for projected, full in zip(default["reports"], full_rows):
                    for field in ("asserted", "unverified", "capture_stable", "capture_retries", "layers"):
                        self.assertEqual(projected[field], full[field], (name, field))
                    self.assertNotIn("advice", projected)
                    self.assertNotIn("advice", full)
                    for field in ("warnings",):
                        if full.get(field):
                            self.assertIsInstance(projected.get(field), list, (name, field))
                        self.assertEqual(_diagnostic_rows(projected.get(field)),
                                         _diagnostic_rows(full.get(field)), (name, field))
                first_mode = {}
                for mode, flags in self.MODES:
                    with self.subTest(project=name, mode=mode, phase="evidence"):
                        mproc, mode_doc = self.invoke_project(name, *flags, evidence=evidence)
                        self.assertEqual(mode_doc["executed"], 0)
                        self.assertIs(mode_doc["reused"], True)
                        self.assertEqual(mode_doc["evidence"], evidence)
                        self.assert_receipt_size(name, mode, len(mproc.stdout), verdict)
                        if mode == "default":
                            first_mode = mode_doc
                            self.assertEqual(mode_doc["source_sha256"], full_rows[0]["source_sha256"])
                        else:
                            for key in self.COMPARE:
                                self.assertEqual(mode_doc.get(key), first_mode.get(key), (name, mode, key))
                            if verdict == "passed":
                                self.assertEqual(mode_doc["reports"], [])
                with self.subTest(project=name, mode="details", phase="evidence"):
                    dproc, detailed = self.invoke_project(name, "--details", evidence=evidence)
                    self.assertEqual(detailed["executed"], 0)
                    for key in self.COMPARE:
                        self.assertEqual(detailed.get(key), first_mode.get(key), (name, "details", key))
                    self.assertEqual(detailed["reports"][0]["warnings"], full_rows[0].get("warnings"))
                    self.assertNotIn("advice", detailed["reports"][0])
                    self.assertEqual(detailed["reports"][0].get("measurements"), full_rows[0].get("measurements"))
                if name == "hy3":
                    self.assertTrue(default["not_covered"] and default["not_covered_count"] > 0)
                if name == "muse6":
                    # Preferred shortfalls are objective measurements only; they must not
                    # reappear as warnings, while the detailed row keeps the measured facts.
                    measured = detailed["reports"][0]["measurements"]["items"]
                    preferred = [item for item in measured if item.get("reason_code") == "below_preferred"]
                    self.assertGreater(len(preferred), 0)
                    self.assertTrue(all(item.get("code", "").endswith("_below_preferred") for item in preferred))
                    codes = {item["code"] for item in preferred}
                    self.assertIn("workspace_center_below_preferred", codes)
                    self.assertIn("table_area_below_preferred", codes)
                    self.assertTrue(any(code.startswith("plot_area_below_preferred") for code in codes))
                    self.assertFalse(full_rows[0].get("warnings"))
                    self.assertFalse(default["reports"][0].get("warnings"))
                    self.assertFalse(full_rows[0].get("issues"))




class RegisteredCallerTests(unittest.TestCase):
    """--registered returns its complete caller structure; exercise/impact keep proof fields."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="corig-p01-registered-", ignore_cleanup_errors=True)
        cls.home = Path(cls.tmp.name)
        cls.env = clean_env(cls.home)
        cls.declared = cls.home / "declared.py"
        cls.declared.write_text(
            "from corig import App, ui" + chr(10) + "app = App(\"Declared\")" + chr(10) +
            "item = ui.button(\"Reset\", name=\"reset\")" + chr(10) + "app.show(item)" + chr(10) +
            "app.exercise(\"press\", (\"click\", \"reset\"), (\"state\", \"reset.value\", 1))" + chr(10) +
            "app.run()" + chr(10), "utf8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def query(self, *args):
        p = invoke(args, env=self.env, cwd=self.home, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr[:800])
        self.assertEqual(p.stderr, b"")
        return p, decode(p)

    def test_registered_structure_and_exercise_impact_caller_fields(self):
        p, listed = self.query("verify", self.declared, "--registered")
        save("caller/registered-default.json", p)
        report = listed["reports"][0]
        self.assertEqual(report["layers"]["business"], "uncovered")
        registered = report["registered"]
        self.assertIsInstance(registered, dict)
        self.assertIn("press", registered["exercises"])
        self.assertIn("scenarios", registered)
        manifest = json.loads((Path(listed["evidence"]) / "manifest.json").read_text("utf8"))
        manifest_rows = manifest if isinstance(manifest, list) else manifest.get("reports", [manifest])
        self.assertEqual(registered, manifest_rows[0]["registered"])
        p, detailed = self.query("verify", self.declared, "--registered", "--details")
        self.assertEqual(detailed["reports"][0]["registered"], registered)

        p, parsed = self.query("verify", self.declared, "--declarations")
        self.assertIs(parsed["rendered"], False)
        self.assertIn("press", parsed["declarations"]["exercises"])

        p, running = self.query("verify", self.declared, "--exercise", "press")
        save("caller/exercise.json", p)
        ran = running["reports"][0]
        self.assertEqual(ran["layers"]["business"], "asserted")
        self.assertEqual(ran["asserted"], [2])
        self.assertEqual(ran["exercise"], "press")

        p, impact = self.query("verify", self.declared, "--evidence", "latest", "--impact")
        save("caller/impact.json", p)
        self.assertEqual(impact["executed"], 0)
        self.assertIs(impact["reused"], True)
        self.assertEqual(impact["reports"][0]["layers"]["business"], "asserted")
        self.assertEqual(impact["reports"][0]["asserted"], [2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
