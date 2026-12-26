"""Beta 11 B11-07/08 module-level regression: offline dispatch, capture pages,
probe error accounting, --evidence latest, and the measurements receipt cutover.

Runnable from source without a kit or WebView:
    python -B tests/beta11_authoring.py
The fake hidden-instance transport returns canned observations; no device,
network or user data is touched.
"""
import base64
import copy
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sdk"))

import authoring
from verification import exercise, traversal
from wire import CliError

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=")

BASE = dict(revision=1, size=[960, 540], theme=None, language=None, locale="zh-CN",
            pixel_ratio=1.0, app="fake", pid=1, hwnd=2, layout_version=1,
            tabs=[dict(id="0.0", label="A", active=True), dict(id="0.1", label="B", active=False)],
            controls=[dict(id="detail_btn", visible=True), dict(id="back_btn", visible=True),
                      dict(id="b1", visible=True)],
            issues=[], warnings=[], unverified=[], unverified_reasons=[], not_active=[],
            inactive_tabs=[], active_tabs=["0.0"], panel_states={}, capture=None, png=PNG_1X1)


def ns(**kw):
    base = dict(op="ui", action="check", target="Proj", value=None, app=None,
                packaged=False, pages=None, all_pages=False, traverse_all=False,
                size=None, sizes=None, full=False, responsive=False, quick=False,
                changed=False, matrix=None, output=None, scenario=None, exercise=None,
                replay=None, hidden=False, include_hidden=False, steps_sha256=None,
                page_declarations_sha256=None, evidence=None, impact=False,
                summary_only=False, details=False, issues=False, failure_page=None,
                appearances=())
    base.update(kw)
    return SimpleNamespace(**base)


def fake_request(fail_tab=None, report_mod=None, fail_messages=None):
    state = {"calls": 0}
    def request(app, **kw):
        op = kw.get("op")
        act = kw.get("action")
        if op == "observe":
            report = copy.deepcopy(BASE)
            if report_mod:
                report_mod(report)
            return report
        if op == "ui" and act == "__navigation":
            return dict(groups=[], drivers=[])
        if op == "ui" and act == "select" and fail_tab and kw.get("target") == fail_tab:
            if fail_messages:
                message = fail_messages[min(state["calls"], len(fail_messages) - 1)]
                state["calls"] += 1
                raise RuntimeError(message)
            raise RuntimeError("boom enter")
        if op == "review_window":
            return dict(window=dict(width=960, height=540, min_width=None, min_height=None),
                        breakpoints=[], actions=[])
        return {}
    return request


def review_o(tokens, **kw):
    kw.setdefault("size", "960x540")
    return ns(action="review", target=None, pages=tokens, page_request=tokens,
              page_declarations=[], **kw)


class DispatchTest(unittest.TestCase):
    """Offline ui check shares the verb with live ui check; --app decides."""

    def reject(self, o):
        authoring._reject_ui_verb(o, lambda *a, **k: {})

    def test_offline_check_without_app_is_allowed(self):
        self.reject(ns(action="check", target="Proj"))

    def test_live_check_with_app_is_allowed(self):
        self.reject(ns(action="check", target="Proj", app="i1"))

    def test_live_only_verb_still_needs_instance(self):
        with self.assertRaises(CliError) as caught:
            self.reject(ns(action="tree", target="Proj"))
        self.assertEqual(caught.exception.code, "requires_running_instance")
        self.assertIn("corig ui review Proj --quick", caught.exception.correction)

    def test_offline_check_without_target_needs_project_path(self):
        with self.assertRaises(CliError) as caught:
            self.reject(ns(action="check", target=None))
        self.assertEqual(caught.exception.code, "missing_project_path")
        self.assertEqual(caught.exception.correction, "corig ui check PROJECT_PATH")

    def test_offline_verbs_with_app_still_rejected(self):
        for verb in ("review", "capture"):
            with self.assertRaises(CliError) as caught:
                self.reject(ns(action=verb, target="Proj", app="i1"))
            self.assertEqual(caught.exception.code, "offline_action_with_instance")

    def test_packaged_offline_check_is_unavailable_not_live(self):
        with self.assertRaises(CliError) as caught:
            self.reject(ns(action="check", target="Proj", packaged=True))
        self.assertEqual(caught.exception.code, "offline_cli_unavailable")


class CapturePagesTest(unittest.TestCase):
    """ui capture/review must load declared pages and honor --all-pages."""

    def test_ui_all_pages_flag_normalizes(self):
        o = ns(action="capture", all_pages=True)
        traversal.validate_options(o, ui=True)
        self.assertEqual(o.pages, ["all"])
        self.assertEqual(o.page_request, "all")
        traversal.validate_options(o, ui=True)  # idempotent on re-entry
        self.assertEqual(o.page_request, "all")

    def test_pages_and_all_pages_conflict(self):
        o = ns(action="capture", pages=["main"], all_pages=True)
        with self.assertRaises(ValueError):
            traversal.validate_options(o, ui=True)

    def test_capture_named_declared_page_is_captured(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = root / "Proj"
            project.mkdir()
            (project / "main.py").write_text("value = 1\n", "utf8")
            (project / "corig.toml").write_text(
                "[verification.pages.Detail]\n"
                "steps = [[\"click\", \"detail_btn\"]]\n"
                "restore = [[\"click\", \"back_btn\"]]\n", "utf8")
            output = root / "cap"
            o = ns(action="capture", target=str(project), pages=["view:Detail"],
                   output=output)
            start = lambda exe, proj, hidden, flag: dict(app="fake")
            result = authoring.preview_ui(o, "exe", start, fake_request())
            visited = [row.get("id") for row in result.get("visited_pages", [])]
            self.assertIn("view:Detail", visited, result)
            self.assertTrue(list(output.glob("*.png")), "capture must write the page image")


class VerifyJobShapeTest(unittest.TestCase):
    """Real verify path: configured verify options -> synthetic exercise job
    -> authoring.execute/preview_ui -> traversal.validate_options.**
    Regression for the all_pages name collision: the synthetic job must not
    carry the CLI --all-pages meaning, or verify --pages all fails startup
    and legacy verify is silently converted to page traversal.
    """

    def _project(self, td):
        project = Path(td) / "Proj"
        project.mkdir()
        entry = project / "main.py"
        entry.write_text("value = 1\n", "utf8")
        (project / "corig.toml").write_text(
            "[verification.pages.Detail]\n"
            "steps = [[\"click\", \"detail_btn\"]]\n"
            "restore = [[\"click\", \"back_btn\"]]\n", "utf8")
        return entry

    def _run_verify(self, entry, **shape):
        o = ns(op="verify", action="review", target=str(entry),
               policy="essential", registered=False, demo=False, **shape)
        traversal.configure_review(o, entry)  # what configured_scope does first
        reports = exercise.verify_scenarios(
            o, entry, "d" * 64, "c", dict(starter=None), "exe",
            lambda exe, proj, hidden, flag: dict(app="fake"),
            fake_request(), authoring.execute)
        self.assertEqual(len(reports), 1, reports)
        return reports[0]

    def _visited(self, report):
        return {row.get("id") for row in report.get("visited_pages", [])}

    def test_verify_pages_all_through_synthetic_job(self):
        with tempfile.TemporaryDirectory() as td:
            report = self._run_verify(self._project(td), pages=["all"])
            self.assertEqual(report.get("errors_count"), 0, report)
            self.assertTrue({"main", "tab:0.1"} <= self._visited(report), report)

    def test_verify_all_pages_flag_through_synthetic_job(self):
        with tempfile.TemporaryDirectory() as td:
            report = self._run_verify(self._project(td), traverse_all=True)
            self.assertEqual(report.get("errors_count"), 0, report)
            self.assertIn("tab:0.1", self._visited(report), report)

    def test_verify_named_tab_through_synthetic_job(self):
        with tempfile.TemporaryDirectory() as td:
            report = self._run_verify(self._project(td), pages=["tab:0.1"])
            self.assertEqual(report.get("errors_count"), 0, report)
            self.assertEqual(self._visited(report), {"tab:0.1"}, report)

    def test_verify_named_declared_page_through_synthetic_job(self):
        with tempfile.TemporaryDirectory() as td:
            report = self._run_verify(self._project(td), pages=["view:Detail"])
            self.assertEqual(report.get("errors_count"), 0, report)
            self.assertEqual(self._visited(report), {"view:Detail"}, report)

    def test_verify_legacy_without_pages_keeps_tab_walk(self):
        with tempfile.TemporaryDirectory() as td:
            report = self._run_verify(self._project(td))
            self.assertGreaterEqual(report.get("pages", 0), 2, report)
            self.assertNotIn("visited_pages", report, report)

    def test_verify_pages_list_configure_shape(self):
        # verify list is served upstream by _list_pages; configuring the CLI
        # shape must resolve the selector without raising.
        with tempfile.TemporaryDirectory() as td:
            entry = self._project(td)
            o = ns(op="verify", target=str(entry), pages=["list"])
            traversal.configure_review(o, entry)
            self.assertEqual(o.page_request, "list")

class ProbeAccountingTest(unittest.TestCase):
    """Listing-probe errors count once, and only inside the named selection."""

    def test_selected_page_error_counted_once(self):
        out = traversal.review_pages(review_o(["tab:0.1"]), "fake",
                                     fake_request(fail_tab="0.1"))
        self.assertEqual(out["errors_count"], 1, out.get("errors"))
        pages = [row.get("page") for row in out.get("failures", [])]
        self.assertEqual(pages.count("tab:0.1"), 1, out.get("failures"))
        self.assertTrue(out["state_trusted"])

    def test_unselected_probe_error_not_attributed(self):
        out = traversal.review_pages(review_o(["main"]), "fake",
                                     fake_request(fail_tab="0.1"))
        self.assertEqual(out["errors_count"], 0, out.get("errors"))
        self.assertFalse([row for row in out.get("failures", [])
                           if row.get("page") == "tab:0.1"], out.get("failures"))

    def test_same_failure_with_different_detail_merges_once(self):
        # Probe and formal pass word the same enter failure differently; the
        # dedup key has no detail, so it still counts once and keeps both texts.
        request = fake_request(fail_tab="0.1",
                               fail_messages=["boom first wording", "boom second wording"])
        out = traversal.review_pages(review_o(["tab:0.1"]), "fake", request)
        self.assertEqual(out["errors_count"], 1, out.get("errors"))
        detail = out["errors"][0].get("detail", "")
        self.assertIn("boom first wording", detail)
        self.assertIn("boom second wording", detail)
        pages = [row.get("page") for row in out.get("failures", [])]
        self.assertEqual(pages.count("tab:0.1"), 1, out.get("failures"))

    def _walker_with_errors(self, entries, inherited):
        # Real shape: probe-inherited entries lead error_log, formal follow.
        walker = traversal._Walker(review_o(["tab:0.1"]), "fake", fake_request(), [],
                                   selected=["tab:0.1"])
        walker.error_log = entries
        walker._inherited_error_count = inherited
        return walker

    @staticmethod
    def _entry(page_id, phase, detail, untrusted=False, size="960x540"):
        return dict(id=page_id, page=page_id, phase=phase, detail=detail,
                    scope=dict(size=size, theme=None, language=None, page=page_id),
                    untrusted=untrusted)

    def test_merge_ors_untrusted_in_both_orders_without_new_fields(self):
        # Probe entries first (tab untrusted probe-side False, mode True),
        # then the formal re-encounters (tab True, mode False): OR both ways.
        walker = self._walker_with_errors([
            self._entry("tab:0.1", "enter", "first detail", untrusted=False),
            self._entry("mode:x", "exit", "alpha", untrusted=True),
            self._entry("tab:0.1", "enter", "second detail", untrusted=True),
            self._entry("mode:x", "exit", "beta", untrusted=False),
        ], inherited=2)
        out = walker.summary()
        self.assertEqual(out["errors_count"], 2, out.get("errors"))
        by_id = {row["id"]: row for row in out["errors"]}
        self.assertTrue(by_id["tab:0.1"]["untrusted"], by_id)
        self.assertIn("first detail", by_id["tab:0.1"]["detail"])
        self.assertIn("second detail", by_id["tab:0.1"]["detail"])
        self.assertTrue(by_id["mode:x"]["untrusted"], by_id)
        self.assertIn("alpha", by_id["mode:x"]["detail"])
        self.assertIn("beta", by_id["mode:x"]["detail"])
        for row in by_id.values():
            self.assertEqual(set(row), {"id", "page", "phase", "detail", "scope", "untrusted"})

    def test_two_formal_same_phase_errors_are_both_kept(self):
        # Same-origin (formal) errors never merge, even with different details:
        # both count and both appear in failures.
        walker = self._walker_with_errors([
            self._entry("tab:0.1", "enter", "formal detail one"),
            self._entry("tab:0.1", "enter", "formal detail two"),
        ], inherited=0)
        out = walker.summary()
        self.assertEqual(out["errors_count"], 2, out.get("errors"))
        self.assertEqual([row["detail"] for row in out["errors"]],
                         ["formal detail one", "formal detail two"])
        pages = [row.get("page") for row in out.get("failures", [])]
        self.assertEqual(pages.count("tab:0.1"), 2, out.get("failures"))

    def test_two_probe_same_phase_errors_are_both_kept(self):
        walker = self._walker_with_errors([
            self._entry("tab:0.1", "enter", "probe detail one"),
            self._entry("tab:0.1", "enter", "probe detail two"),
        ], inherited=2)
        out = walker.summary()
        self.assertEqual(out["errors_count"], 2, out.get("errors"))
        self.assertEqual([row["detail"] for row in out["errors"]],
                         ["probe detail one", "probe detail two"])

    def test_one_probe_pairs_with_only_one_formal(self):
        # probe1 + formal2 on the same key: first formal merges into the probe,
        # the second formal is an independent failure and stays separate.
        walker = self._walker_with_errors([
            self._entry("tab:0.1", "enter", "probe wording"),
            self._entry("tab:0.1", "enter", "formal wording one"),
            self._entry("tab:0.1", "enter", "formal wording two"),
        ], inherited=1)
        out = walker.summary()
        self.assertEqual(out["errors_count"], 2, out.get("errors"))
        merged, independent = out["errors"]
        self.assertIn("probe wording", merged["detail"])
        self.assertIn("formal wording one", merged["detail"])
        self.assertEqual(independent["detail"], "formal wording two")

    def test_two_probe_two_formal_pair_one_to_one(self):
        walker = self._walker_with_errors([
            self._entry("tab:0.1", "enter", "probe one"),
            self._entry("tab:0.1", "enter", "probe two"),
            self._entry("tab:0.1", "enter", "formal one"),
            self._entry("tab:0.1", "enter", "formal two"),
        ], inherited=2)
        out = walker.summary()
        self.assertEqual(out["errors_count"], 2, out.get("errors"))

    def test_same_error_in_distinct_scopes_stays_distinct(self):
        o = review_o(["tab:0.1"], sizes="960x540,1010x623", size=None)
        out = traversal.review_pages(o, "fake", fake_request(fail_tab="0.1"))
        self.assertEqual(out["errors_count"], 2, out.get("errors"))

    def test_restoration_failure_still_stops_and_marks_untrusted(self):
        def corrupt(report):
            report["issues"] = [dict(code="scroll_probe_restore_failed", id="b1")]
        out = traversal.review_pages(review_o(["main"]), "fake",
                                     fake_request(report_mod=corrupt))
        self.assertFalse(out["state_trusted"], out)
        self.assertTrue(any(row.get("phase") == "restore" for row in out.get("errors", [])), out)


class EvidenceLatestTest(unittest.TestCase):
    """--evidence latest with no retained snapshot is a failed receipt."""

    def test_latest_without_snapshot(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            o = ns(op="verify", evidence=Path("latest"))
            result = authoring.inspect_evidence(o, root / "main.py", "d" * 64, "c", root, None)
            self.assertEqual(result["verdict"], "failed", result)
            self.assertFalse(result["ok"])
            self.assertEqual(result["evidence"], "latest")
            self.assertEqual(result["executed"], 0)
            leftovers = [p for p in root.iterdir() if p.name != ".lock"]
            self.assertEqual(leftovers, [], "evidence inspection must not write snapshots")

    def test_latest_without_snapshot_with_output_keeps_latest_evidence(self):
        # With --output the failed receipt must not point at the never-created
        # export directory, and inspection must not create it.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "store"
            root.mkdir()
            destination = Path(td) / "exported"
            o = ns(op="verify", evidence=Path("latest"))
            result = authoring.inspect_evidence(o, root / "main.py", "d" * 64, "c", root, destination)
            self.assertEqual(result["verdict"], "failed", result)
            self.assertEqual(result["evidence"], "latest")
            self.assertNotEqual(result["evidence"], str(destination))
            self.assertEqual(result["executed"], 0)
            self.assertEqual(result["reused_reports"], 0)
            self.assertFalse(destination.exists(), "no export directory may be created")

    def test_latest_with_corrupt_snapshot(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = root / ("v-" + "a" * 32)
            folder.mkdir()
            (folder / ".managed").touch()
            (folder / "manifest.json").write_text("not json", "utf8")
            o = ns(op="verify", evidence=Path("latest"))
            result = authoring.inspect_evidence(o, root / "main.py", "d" * 64, "c", root, None)
            self.assertEqual(result["verdict"], "failed", result)
            self.assertEqual(result["evidence"], str(folder))
            self.assertTrue((folder / "manifest.json").is_file(), "snapshot must survive")


class ReceiptContractTest(unittest.TestCase):
    """Measurements replace usability/advice on the authoring/traversal side."""

    def test_live_check_receipt_has_measurements_without_advice(self):
        report = dict(issues=[], warnings=[dict(code="w")], advice=[dict(code="a")],
                      usability=dict(grade="x"),
                      measurements=dict(version=1, items=[dict(code="m")]),
                      panel_diagnostics=dict(panels=1), unverified=[],
                      unverified_reasons=[], not_active=[], inactive_tabs=[],
                      panel_states={})
        o = ns(action="check", app="i1", target=None)
        out = authoring.preview_ui(o, "exe", lambda *a: dict(app="i1"),
                                 lambda app, **kw: report)
        self.assertTrue(out["ok"], out)
        self.assertNotIn("advice", out)
        self.assertNotIn("usability", out)
        self.assertEqual(out["measurements"], report["measurements"])
        self.assertEqual(out["panel_diagnostics"], report["panel_diagnostics"])

    def test_traversal_record_carries_measurements_only(self):
        o = review_o(["main"])
        walker = traversal._Walker(o, "fake", fake_request(), [], selected=["main"])
        walker.size = "960x540"
        report = copy.deepcopy(BASE)
        report.update(advice=[dict(code="a")], usability=dict(grade="x"),
                    measurements=dict(version=1, items=[]),
                    panel_diagnostics=dict(panels=2))
        walker._record(report, dict(id="main", kind="root", label="main",
                                    via="builtin", parent=None), [])
        record = walker.results[0]
        self.assertNotIn("advice", record)
        self.assertNotIn("usability", record)
        self.assertEqual(record["measurements"], report["measurements"])
        self.assertEqual(record["panel_diagnostics"], report["panel_diagnostics"])

    def test_compact_reports_drop_advice_keep_warnings(self):
        row = dict(ok=True, verdict="passed", warnings=[dict(code="w", extra=1)],
                   advice=[dict(code="a")], usability=dict(grade="x"),
                   measurements=dict(version=1, items=[dict(code="m")]))
        authoring.compact_diagnostics(row)
        authoring._compact_success_report(row)
        self.assertNotIn("advice", row)
        self.assertNotIn("usability", row)
        self.assertNotIn("measurements", row)
        self.assertIn("warnings", row)
        self.assertNotIn("advice", authoring._COMPACT_REPORT_FIELDS)

    def test_project_receipt_strips_measurements_at_root_and_rows(self):
        # Default/--issues/--summary-only receipts go through
        # _project_verify_receipt: neither the root nor reports[] may carry
        # per-control measurements (kept only in --details and the manifest).
        geometry = dict(version=1, items=[dict(code="m", rect=[0, 0, 640, 360])])
        result = dict(verdict="failed", measurements=copy.deepcopy(geometry),
                      panel_diagnostics=dict(x=1),
                      reports=[dict(ok=False, verdict="failed",
                                    measurements=copy.deepcopy(geometry),
                                    advice=[dict(code="a")],
                                    warnings=[dict(code="w", extra=1)]),
                               dict(ok=True, verdict="passed",
                                    measurements=copy.deepcopy(geometry))])
        out = authoring._project_verify_receipt(result, short=False, issues=False)
        self.assertNotIn("measurements", out)
        self.assertNotIn("panel_diagnostics", out)
        for row in out["reports"]:
            self.assertNotIn("measurements", row)
            self.assertNotIn("advice", row)
        self.assertEqual(out["reports"][0]["warnings"], [dict(code="w")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
