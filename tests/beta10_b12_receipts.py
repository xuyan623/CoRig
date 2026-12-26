"""Independent offline fixtures for B6 receipts and B3 machine evidence transport.

Run: python -B tests/beta10_b12_receipts.py
No OpenCode or model request is started. Only temporary files below
build/verification/beta10-b12-r0/lab-evidence/ are written by the suite.
"""
from __future__ import annotations

from collections import Counter
from contextlib import closing
import copy
from hashlib import sha256
import json
import sqlite3
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "tests" / "lab"
SDK = ROOT / "sdk"
for location in (str(LAB), str(SDK)):
    if location not in sys.path:
        sys.path.insert(0, location)
import metrics  # noqa: E402
from verification import evidence, result as verification_result, store  # noqa: E402

DIGEST = "a" * 64
OTHER_DIGEST = "b" * 64
CONTEXT = "c" * 64
HISTORICAL_DIGEST = "8778ba042dc0f38e3b3416211cc9ab3dcda594362f8dddb006339a3233f2c6ab"
# Verbatim actual message 81 receipt from the authorized frozen 008 export.
# This legacy --issues receipt predates report_mode/starter but carries the
# full closed proof. It is real historical evidence, not a synthetic pass.
HISTORICAL_008 = {
    "ok": True, "verdict": "passed",
    "source_sha256": HISTORICAL_DIGEST, "reviewed": 1, "failed": 0,
    "failures": [], "unverified": [], "unverified_reasons": [], "not_covered": [],
    "reused": False, "reports": [], "coverage": "complete", "complete": True,
    "execution_ok": True, "errors": [], "errors_count": 0, "state_trusted": True,
    "failed_reports": 0, "failed_pages": 0, "failed_stages": 0, "issue_count": 0,
    "issue_types": {}, "affected_pages": 0, "affected_controls": 0,
    "unverified_count": 0, "not_covered_count": 0, "next_step": None,
    "capture_stable": True, "capture_retries": 0, "executed": 1, "reused_reports": 0,
}
ACTUAL_RECEIPTS = ROOT / "tests/fixtures/verify-receipts.json"


SCRATCH = ROOT / "build/verification/beta10-b12-r0/lab-evidence"
SCRATCH.mkdir(parents=True, exist_ok=True)


def options(**extra):
    values = dict(issues=False, evidence=None)
    values.update(extra)
    return type("Options", (), values)()


def report(verdict="passed", **changes):
    row = {
        "verdict": verdict, "stage": "ui", "source_sha256": DIGEST,
        "context_sha256": CONTEXT, "changed": False, "errors": [],
        "unverified": [], "unverified_reasons": [], "not_covered": [],
        "examples": [], "errors_count": 0, "state_trusted": True,
    }
    if verdict == "passed":
        row.update(warnings=[], issues=[], issue_count=0)
    row.update(changes)
    return row


def summarized_receipt(rows, digest=DIGEST, **extra):
    return verification_result.summarize(copy.deepcopy(rows), digest, options(**extra))


def lab(receipt):
    return metrics.receipt(json.dumps(receipt, ensure_ascii=False))


def check(**changes):
    value = {
        "id": "main_chart", "component": "plot", "region": "plot_area",
        "grade": "normal", "code": "plot_area_normal", "reason_code": "measured_ok",
        "reason": "The plot has usable space.", "suggestion": "",
        "recoverable": None, "blocking": False,
        "size": {"width": 640, "height": 360},
        "effective": {"width": 632, "height": 350},
        "required": {"min_width": 80, "min_height": 50, "preferred_width": 320,
                     "preferred_height": 180, "source": "declared"},
    }
    value.update(changes)
    return value


def usability(checks):
    counts = {grade: 0 for grade in ("unusable", "quality_risk", "uncovered", "normal")}
    for item in checks:
        counts[item["grade"]] += 1
    return {"version": 1, "summary": {**counts, "total": len(checks)}, "checks": checks}


def measurement(**changes):
    """One objective Beta 11 measurement item: no grade/suggestion/blocking."""
    value = {
        "id": "main_chart", "component": "plot", "region": "plot_area",
        "code": "plot_area_normal", "reason_code": "measured_ok",
        "reason": "The plot has usable space.", "recoverable": None,
        "size": {"width": 640, "height": 360},
        "effective": {"width": 632, "height": 350},
        "required": {"min_width": 80, "min_height": 50, "preferred_width": 320,
                     "preferred_height": 180, "source": "declared"},
    }
    value.update(changes)
    return value


def measurements(items):
    return {"version": 1, "items": items}


class ReceiptContractTests(unittest.TestCase):
    """Full and condensed SDK receipts share one closed proof under Lab parsing."""

    def test_reject_contradictory_children(self):
        self.assertEqual(lab(summarized_receipt([report(starter=None)]))["verify"], "passed")
        for key, value in (("failed", 1), ("ok", False), ("source_sha256", "0"*64),
                           ("state_trusted", False), ("unverified", ["missing"]),
                           ("errors_count", 1), ("coverage", "partial"), ("complete", False)):
            with self.subTest(field=key):
                data = summarized_receipt([report(), report()])
                data["reports"][1][key] = value
                self.assertIsNone(lab(data)["verify"])

    def test_top_level_receipts_only(self):
        nested = dict(HISTORICAL_008, reports=[HISTORICAL_008])
        output = json.dumps(nested)
        self.assertEqual(metrics.top_level_receipts(output), [nested])
        self.assertEqual(metrics.top_level_receipts(output + "\r\nExit code: 1"), [nested])
        self.assertEqual(metrics.top_level_receipts(output + "\n" + output), [nested, nested])
        self.assertEqual(metrics.top_level_receipts(output[:-1]), [])

    def test_compound_shell_cannot_double_count_one_proof(self):
        state = {"input": {"command": "corig verify a; corig verify b"}, "metadata": {"exit": 0}}
        proof = json.dumps(HISTORICAL_008)
        for text, expected in ((proof, [None, None]), (proof+"\n"+proof, ["passed","passed"])):
            trace = {}
            metrics.count_shell(state, text, Counter(), True, trace=trace)
            self.assertEqual([event["kind"] for event in trace["verifies"]], expected)

    def test_full_multi_page_complete_and_digest(self):
        receipt = summarized_receipt([report(), report()])
        self.assertEqual((receipt["verdict"], receipt["reviewed"], len(receipt["reports"])), ("passed", 2, 2))
        self.assertEqual((receipt["report_mode"], receipt["complete"], receipt["coverage"]), ("full", True, "complete"))
        self.assertTrue(receipt["execution_ok"] and receipt["state_trusted"] and not receipt["starter"])
        parsed = lab(receipt)
        self.assertEqual((parsed["verify"], parsed["digest"], parsed["failed"]), ("passed", DIGEST, False))

    def test_issues_mode_omits_only_passing_pages(self):
        receipt = summarized_receipt([report(), report(), report()], issues=True)
        self.assertEqual(receipt["report_mode"], "issues")
        self.assertEqual(receipt["reviewed"], 3)
        self.assertEqual(receipt["reports"], [])
        self.assertTrue(receipt["complete"] and receipt["verdict"] == "passed")
        self.assertEqual(lab(receipt)["verify"], "passed")
        # A full receipt with an empty report list is inconsistent, never compact.
        forged = dict(receipt, report_mode="full")
        self.assertIsNone(lab(forged)["verify"])

    def test_issues_mode_keeps_nonpassing_rows_and_partial_is_not_complete(self):
        uncovered = dict(panel="main_chart", reason="uncovered", detail="offscreen",
                         code="plot_area_uncovered", component="plot", region="plot_area")
        rows = [report(), report("partial", unverified=["main_chart"], unverified_reasons=[uncovered])]
        receipt = summarized_receipt(rows, issues=True)
        self.assertEqual(receipt["verdict"], "partial")
        self.assertEqual(receipt["reviewed"], 2)
        self.assertEqual(len(receipt["reports"]), 1)
        self.assertEqual(receipt["reports"][0]["verdict"], "partial")
        self.assertFalse(receipt["complete"])
        self.assertEqual((receipt["coverage"], receipt["next_step"] is not None), ("partial", True))
        parsed = lab(receipt)
        self.assertEqual((parsed["verify"], parsed["failed"]), ("partial", False))
        # A compact partial receipt may have no non-passing row when the gap is
        # outside reports, but it still must explain why coverage is partial.
        self.assertEqual(lab(dict(receipt, reports=[]))["verify"], "partial")
        bare = dict(receipt, reports=[], unverified=[], unverified_reasons=[], not_covered=[],
                    unverified_count=0, not_covered_count=0, next_step=None)
        self.assertIsNone(lab(bare)["verify"], "unexplained partial")
        for key, proof in (("unverified", ["main_chart"]), ("unverified_reasons", [uncovered]),
                           ("not_covered", [{"kind": "panel", "id": "main_chart", "reason": "uncovered"}]),
                           ("next_step", "Inspect coverage")):
            explained = dict(bare, **{key: proof})
            if key == "unverified": explained["unverified_count"] = 1
            if key == "not_covered": explained["not_covered_count"] = 1
            self.assertEqual(lab(explained)["verify"], "partial", f"partial proof via {key}")

    def test_failed_stage_and_failed_with_gaps_stay_failed(self):
        stage = summarized_receipt([report("failed", stage="startup", examples=[{"error": "renderer failed"}])])
        self.assertEqual(stage["verdict"], "failed")
        self.assertFalse(stage["ok"] or stage["complete"] or stage["execution_ok"])
        self.assertTrue(stage["failed_stages"] == 1 and stage["failed_reports"] == 1)
        self.assertIsNone(lab(stage)["verify"])
        self.assertTrue(lab(stage)["failed"])
        page = dict(page="main", file="001.png", issue_types={"key_offscreen": 2},
                    error="key_offscreen", summary="key_offscreen", controls=["a"], evidence={})
        bad = report("failed", page_failures=[page], unverified=["main_chart"],
                     unverified_reasons=[dict(panel="main_chart", reason="covered", detail="hidden")],
                     not_covered=[dict(kind="panel", id="main_chart", reason="offscreen")])
        receipt = summarized_receipt([bad])
        self.assertEqual((receipt["verdict"], receipt["ok"]), ("failed", False))
        self.assertGreaterEqual(receipt["failed"], 1)
        self.assertFalse(receipt["complete"])
        self.assertIsNone(lab(receipt)["verify"])
        # Explicitly failed partial receipts with contradictory ok=True are not partial either.
        self.assertIsNone(lab(dict(receipt, verdict="partial", complete=False, coverage="partial"))["verify"])

    def test_starter_scaffold_never_completes(self):
        receipt = summarized_receipt([report(starter=True)])
        self.assertEqual((receipt["verdict"], receipt["complete"], receipt["coverage"], receipt["starter"]),
                         ("partial", False, "partial", True))
        parsed = lab(receipt)
        self.assertEqual((parsed["starter"], parsed["verify"], parsed["runnable"]), (True, None, False))

    def test_explicit_report_modes_and_legacy_missing_proof(self):
        full = summarized_receipt([report()])
        issues = summarized_receipt([report()], issues=True)
        # Current receipts must carry every proof field; partial current sets fail.
        for key in metrics.RECEIPT_REQUIRED + metrics.RECEIPT_EXTENDED + ("report_mode", "starter"):
            for source in (full, issues):
                damaged = copy.deepcopy(source)
                damaged.pop(key)
                self.assertIsNone(lab(damaged)["verify"], f"missing {key}")
        self.assertEqual(lab(dict(full, report_mode="weird"))["verify"], None)
        self.assertEqual(lab(dict(issues, reports=[report()]))["verify"], None)
        self.assertEqual(lab(dict(full, starter=True))["verify"], None)
        # Old complete receipts remain usable, including a compact passed one.
        self.assertEqual(lab(HISTORICAL_008)["verify"], "passed")
        # Removing any legacy closure field makes it incomplete, never inferred.
        for key in ("coverage", "complete", "reviewed", "source_sha256", "failed", "failures",
                    "unverified", "state_trusted", "execution_ok", "issue_count", "next_step", "ok", "verdict"):
            damaged = copy.deepcopy(HISTORICAL_008)
            damaged.pop(key)
            self.assertIsNone(lab(damaged)["verify"], f"legacy missing {key}")
        for key, value in (("coverage", "partial"), ("complete", False), ("reviewed", 0),
                           ("source_sha256", "A" * 64), ("failed", 1), ("failures", [{"kind": "stage"}]),
                           ("unverified", ["main_chart"]), ("state_trusted", False),
                           ("execution_ok", False), ("issue_count", 1), ("verdict", "failed"), ("ok", False)):
            self.assertIsNone(lab(dict(HISTORICAL_008, **{key: value}))["verify"], key)
        # Mixed old/new field groups are treated as current and cannot omit the rest.
        self.assertIsNone(lab(dict(HISTORICAL_008, starter=False))["verify"])
        self.assertIsNone(lab(dict(HISTORICAL_008, report_mode="issues"))["verify"])

    def test_actual_frozen_008_receipts_are_read_only_and_classify(self):
        before = sha256(ACTUAL_RECEIPTS.read_bytes()).hexdigest()
        records = json.loads(ACTUAL_RECEIPTS.read_bytes())
        self.assertEqual(len(records), 3)
        results = [(row["message"], row["receipt"]["verdict"], lab(row["receipt"])) for row in records]
        passed = [parsed for message, _, parsed in results if message == 81]
        self.assertEqual(len(passed), 1)
        self.assertEqual((passed[0]["verify"], passed[0]["digest"]), ("passed", HISTORICAL_DIGEST))
        for message, verdict, parsed in results[:2]:
            self.assertEqual(verdict, "failed")
            self.assertIsNone(parsed["verify"])
            self.assertTrue(parsed["failed"])
        self.assertEqual(sha256(ACTUAL_RECEIPTS.read_bytes()).hexdigest(), before)

    def test_truncated_output_is_unverified(self):
        complete = json.dumps(HISTORICAL_008)
        for broken in (complete[:-1], complete[:len(complete) // 2], complete + "\n[truncated]",
                       "", "not json", "[]", "null", '{"ok":true}'):
            parsed = metrics.receipt(broken)
            self.assertIsNone(parsed["verify"], broken[:30])
            self.assertFalse(parsed["failed"])
            self.assertFalse(parsed["runnable"])
        counters = Counter()
        trace = {"task_id": "001-meter", "verifies": []}
        metrics.count_shell(dict(input={"command": "corig verify ."}, metadata={"exit": 0}),
                            complete[:-1], counters, edited=True, duration_ms=8, trace=trace)
        self.assertEqual(counters["verify_run"], 1)
        self.assertEqual(counters["verify_complete"], 0)
        self.assertEqual(trace["verifies"][0]["digest"], None)
        self.assertEqual(trace["verifies"][0]["kind"], None)

    def test_measure_counts_historical_compact_once_and_never_truncated_or_failed(self):
        failed = json.loads(ACTUAL_RECEIPTS.read_bytes())[0]["receipt"]
        with TemporaryDirectory(prefix="measure-", dir=SCRATCH) as holder:
            db = Path(holder) / "sessions.sqlite"
            with closing(sqlite3.connect(db)) as con:
                con.execute("CREATE TABLE session_message(session_id TEXT, type TEXT, data TEXT)")
                con.execute("CREATE TABLE session_part(session_id TEXT, type TEXT, data TEXT, time_created INTEGER, time_updated INTEGER)")
                def tool(name, state, created, updated, kind="tool"):
                    con.execute("INSERT INTO session_part VALUES (?,?,?,?,?)",
                                ("ses_008", kind, json.dumps(dict(name=name, state=state), ensure_ascii=False), created, updated))
                tool("write", dict(status="completed", input=dict(filePath="D:/Lab/lab-x/001-meter/main.py"), content=[]), 1_001_000, 1_001_500)
                tool("shell", dict(status="completed", input=dict(command="corig verify ."), metadata=dict(exit=0),
                                   content=[dict(text=json.dumps(HISTORICAL_008, ensure_ascii=False))]), 1_002_000, 1_004_000)
                tool("shell", dict(status="completed", input=dict(command="corig verify ."), metadata=dict(exit=1),
                                   content=[dict(text=json.dumps(failed, ensure_ascii=False))]), 1_004_100, 1_004_600)
                tool("shell", dict(status="completed", input=dict(command="corig verify ."), metadata=dict(exit=0),
                                   content=[dict(text=json.dumps(HISTORICAL_008, ensure_ascii=False)[:137])]), 1_004_700, 1_004_900)
                con.execute("INSERT INTO session_part VALUES (?,?,?,?,?)",
                            ("ses_008", "text", json.dumps(dict(text="使用反馈：离线统计"), ensure_ascii=False), 1_005_000, 1_005_000))
                con.commit()
                measured = metrics.measure(con, dict(id="001-meter", session="ses_008", status="exited", launched=True, start=1000.0, end=1010.0), 60)
        self.assertEqual((measured["verify_run"], measured["verify_complete"], measured["verify_partial"]), (3, 1, 0))
        self.assertEqual(measured["last_complete_verify_seconds"], 4.0)
        self.assertEqual(measured["last_valid_verify_seconds"], 4.0)
        self.assertEqual(measured["feedback"], "present")
        self.assertEqual(measured["project_acceptance"], "not_assessed")

    def test_startup_success_without_business_verification(self):
        preview = {"ok": True, "app": "0123456789abcdef", "title": "Preview", "pid": 42}
        parsed = metrics.receipt(json.dumps(preview))
        self.assertEqual((parsed["runnable"], parsed["verify"], parsed["app"]), (True, None, "0123456789abcdef"))
        rendered = {"ok": True, "verdict": "passed", "pages": 1, "issues": [], "warnings": []}
        parsed = metrics.receipt(json.dumps(rendered))
        self.assertEqual((parsed["runnable"], parsed["verify"], parsed["pages"]), (True, None, True))
        # A successful start is runnable, not a verification report.
        counters = Counter()
        trace = {"task_id": "001-meter", "verifies": []}
        self.assertTrue(metrics.count_shell(dict(input={"command": "corig run main.py"}, metadata={"exit": 0}),
                                            json.dumps(preview), counters, edited=True, duration_ms=4, trace=trace))
        self.assertEqual((counters["verify_run"], counters["verify_complete"], counters["verify_partial"]), (1, 0, 0))
        self.assertEqual(trace["verifies"], [])


class HistoricalEvidenceTests(unittest.TestCase):
    """Beta 10 evidence under a different review context: read-only integrity."""

    def _folder(self, root, context):
        folder = root / "evidence"
        (folder / "0").mkdir(parents=True)
        (folder / "0" / "report.json").write_text("[]", "utf8")
        (folder / "0" / "index.html").write_text("<html></html>", "utf8")
        (folder / "0" / "000.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 32)
        row = report(pages=1, files=["000.png"], context_sha256=context,
                     usability=usability([check()]))
        row["files_sha256"] = evidence.evidence_hash(folder / "0", 1)
        (folder / "manifest.json").write_text(json.dumps([row]), "utf8")
        return folder

    def _inspect(self, folder, root, destination=None, impact=False, digest=None):
        import authoring
        entry = root / "main.py"
        entry.write_text("x = 1\n", "utf8")
        o = type("O", (), {"evidence": folder, "impact": impact, "details": True, "issues": False})()
        return authoring.inspect_evidence(o, entry, digest or DIGEST, evidence.review_context(), root, destination)

    def test_historical_evidence_verified_but_never_reused_or_exported(self):
        old_context = "e" * 64
        self.assertNotEqual(old_context, evidence.review_context())
        with TemporaryDirectory(prefix="historical-", dir=SCRATCH) as temp:
            root = Path(temp)
            folder = self._folder(root, old_context)
            manifest_before = (folder / "manifest.json").read_bytes()
            # Strict loaders stay strict: old context is not a current pass.
            with self.assertRaises(ValueError):
                evidence.load_evidence(folder, DIGEST, evidence.review_context())
            with self.assertRaises(ValueError):
                evidence.reusable_cases(folder, DIGEST, evidence.review_context())
            info = evidence.historical_evidence(folder, evidence.review_context())
            self.assertEqual((info["integrity"], info["context_match"], info["rows"]), ("verified", False, 1))
            destination = root / "exported"
            result = self._inspect(folder, root, destination)
            self.assertEqual((result["ok"], result["verdict"]), (False, "failed"), result)
            self.assertTrue(result["historical"] and not result["applicable"] and not result["context_match"])
            self.assertEqual(result["integrity"], "verified")
            self.assertEqual((result["executed"], result["reused"], result["reused_reports"], result["reports"]), (0, False, 0, []))
            self.assertFalse(destination.exists(), "historical evidence must not be exported")
            self.assertEqual((folder / "manifest.json").read_bytes(), manifest_before)

    def test_current_context_source_mismatch_points_at_read_folder(self):
        # Context matches and files verify, but the source snapshot differs:
        # keep the strict failure (not historical), never point at an
        # export directory that was not created.
        with TemporaryDirectory(prefix="historical-samectx-", dir=SCRATCH) as temp:
            root = Path(temp)
            folder = self._folder(root, evidence.review_context())
            destination = root / "exported"
            result = self._inspect(folder, root, destination, digest="d" * 64)
            self.assertEqual((result["verdict"], result["ok"]), ("failed", False), result)
            self.assertEqual(result["evidence"], str(folder))
            self.assertFalse(destination.exists(), "failed inspection must not create the destination")
            self.assertEqual((result["historical"], result["applicable"], result["context_match"]), (False, False, True))
            self.assertEqual(result["integrity"], "verified")
            self.assertEqual((result["executed"], result["reused"], result["reused_reports"]), (0, False, 0))
            # Strict failures keep summarize's own failure row (stage evidence);
            # only the historical-mismatch branch clears reports.
            self.assertEqual(len(result["reports"]), 1)
            self.assertEqual(result["reports"][0]["stage"], "evidence")
            self.assertEqual(result["reports"][0]["verdict"], "failed")
            self.assertIn("different source snapshot", result["error"])

    def test_historical_impact_never_applies_current_invalidation(self):
        with TemporaryDirectory(prefix="historical-impact-", dir=SCRATCH) as temp:
            root = Path(temp)
            folder = self._folder(root, "f" * 64)
            manifest_before = (folder / "manifest.json").read_bytes()
            result = self._inspect(folder, root, impact=True)
            self.assertTrue(result["historical"] and result["integrity"] == "verified", result)
            self.assertEqual(result["reports"], [])
            self.assertEqual((folder / "manifest.json").read_bytes(), manifest_before)

    def test_mixed_contexts_are_wholly_historical(self):
        with TemporaryDirectory(prefix="historical-mixed-", dir=SCRATCH) as temp:
            root = Path(temp)
            folder = self._folder(root, "e" * 64)
            rows = json.loads((folder / "manifest.json").read_text("utf8"))
            (folder / "1").mkdir()
            for name in ("report.json", "index.html", "000.png"):
                (folder / "1" / name).write_bytes((folder / "0" / name).read_bytes())
            current_row = report(pages=1, files=["000.png"], context_sha256=evidence.review_context(),
                                 usability=usability([check()]))
            current_row["files_sha256"] = evidence.evidence_hash(folder / "1", 1)
            (folder / "manifest.json").write_text(json.dumps([*rows, current_row]), "utf8")
            result = self._inspect(folder, root)
            self.assertTrue(result["historical"] and not result["context_match"], result)
            self.assertEqual(result["reports"], [])

    def test_tampered_historical_evidence_fails_invalid_not_verified(self):
        for name in ("000.png", "report.json"):
            with TemporaryDirectory(prefix="historical-tamper-", dir=SCRATCH) as temp:
                root = Path(temp)
                folder = self._folder(root, "e" * 64)
                target = folder / "0" / name
                data = bytearray(target.read_bytes()); data[-1] ^= 1; target.write_bytes(bytes(data))
                with self.assertRaises(ValueError):
                    evidence.historical_evidence(folder, evidence.review_context())
                result = self._inspect(folder, root)
                self.assertEqual((result["verdict"], result["integrity"], result["historical"]), ("failed", "invalid", False), result)
                self.assertEqual(result["reports"], [])


class CacheAndReuseTests(unittest.TestCase):
    def test_evidence_roundtrip_reuse_issues_and_stale_source(self):
        risk = measurement(code="plot_area_quality_risk", reason_code="below_preferred",
                           reason="Plot is narrower than preferred.", recoverable=False)
        measured = measurement()
        diagnostic = {"main_chart": {"panel": "main_chart", "state": "ready", "since": 1, "mounted": True,
                                     "frame_loaded": True, "budget_ms": 250, "pending": [], "events": [], "requests": []}}
        row = report(pages=None, warnings=[dict(code=risk["code"], id=risk["id"], measurement=True)],
                     measurements=measurements([measured, risk]), panel_diagnostics=diagnostic, output="old")
        row.pop("pages", None)
        with TemporaryDirectory(prefix="cache-", dir=SCRATCH) as temp:
            root = Path(temp) / "snapshots"
            key = "k" * 64
            folder = store.reserve(root, key)
            store.publish(root, folder, [copy.deepcopy(row)])
            hit = store.reusable(root, key, DIGEST, CONTEXT)
            self.assertIsNotNone(hit)
            reused_folder, rows = hit
            self.assertEqual(reused_folder, folder)
            cached, original = rows[0], json.loads(json.dumps(row))
            self.assertEqual(cached["measurements"], original["measurements"])
            self.assertEqual(cached["panel_diagnostics"], original["panel_diagnostics"])
            # A cache hit with a below-preferred warning measurement is valid passed evidence, not failed.
            receipt = summarized_receipt(rows, evidence=str(folder))
            self.assertTrue(receipt["reused"] and receipt["verdict"] == "passed" and receipt["complete"])
            self.assertEqual((receipt["issue_count"], receipt["failed"]), (0, 0))
            self.assertEqual(lab(receipt)["verify"], "passed")
            compact = summarized_receipt([copy.deepcopy(original)], evidence=str(folder), issues=True)
            self.assertTrue(compact["reused"])
            self.assertEqual(compact["reports"], [])
            self.assertEqual(lab(compact)["verify"], "passed")
            self.assertEqual(compact["measurements"]["items"], [measured, risk])
            self.assertEqual(compact["measurements"]["sources"][0]["count"], 2)
            self.assertNotIn("usability", compact)
            self.assertNotIn("advice", compact)
            self.assertEqual(compact["panel_diagnostics"], diagnostic)
            # A changed source snapshot invalidates the old cache; it is never reused.
            self.assertIsNone(store.reusable(root, key, OTHER_DIGEST, CONTEXT))
            self.assertIsNone(store.reusable(root, key, DIGEST, "d" * 64))
            # Export copies only declared evidence and keeps machine fields intact.
            destination = Path(temp) / "export"
            exported_rows = [copy.deepcopy(original)]
            store.export(folder, destination, exported_rows)
            exported = json.loads((destination / "manifest.json").read_text("utf8"))[0]
            self.assertEqual(exported["measurements"], original["measurements"])
            self.assertEqual(exported["panel_diagnostics"], original["panel_diagnostics"])
            # Explicit --evidence is not a fresh verification execution.
            self.assertFalse(metrics.successful_command("verify", " --evidence " + str(destination),
                                                        {"exit": 0}, lab(receipt)))
            self.assertFalse(metrics.proper_op("verify", " --evidence " + str(destination)))


class MachineEvidenceTests(unittest.TestCase):
    def rendered(self, **changes):
        row = {
            "size": [1280, 720], "theme": "dark", "language": "en-US", "locale": "en",
            "pixel_ratio": 1, "tabs": [], "tab_labels": [], "active_tabs": [], "inactive_tabs": [],
            "not_active": [], "issues": [], "warnings": [], "unverified": [],
            "unverified_reasons": [], "not_covered": [], "capture": None, "scenario": None,
            "exercise": None, "page": {"id": "main"}, "business_path": ["main"],
        }
        row.update(changes)
        return row

    def test_ui_review_render_aggregates_measurements_and_diagnostics(self):
        yes = measurement(id="plot.one", component="plot", region="plot_area",
                          code="plot_area_unusable", reason_code="below_min",
                          reason="Plot is too small.", recoverable=False)
        risk = measurement(id="table.two", component="table", region="data_area",
                           code="table_area_quality_risk", reason_code="below_preferred",
                           reason="Table is narrow.", recoverable=False)
        first = measurements([yes, risk])
        second = measurements([measurement(id="plot.three")])
        diag1 = {"plot.one": {"panel": "plot.one", "state": "ready", "events": []}}
        diag2 = {"table.two": {"panel": "table.two", "state": "collapsed", "events": []}}
        ui = verification_result.render_result([
            self.rendered(issues=[{"code": yes["code"], "id": yes["id"], "measurement": True}],
                          warnings=[dict(risk, measurement=True)], measurements=first, panel_diagnostics=diag1),
            self.rendered(measurements=second, panel_diagnostics=diag2),
        ], [], None)
        self.assertEqual((ui["verdict"], ui["failed"], ui["issue_count"]), ("failed", 1, 1))
        self.assertEqual(ui["measurements"]["items"], first["items"] + second["items"])
        self.assertEqual([item["report"] for item in ui["measurements"]["sources"]], [0, 1])
        self.assertEqual([item["count"] for item in ui["measurements"]["sources"]], [2, 1])
        self.assertEqual(ui["panel_diagnostics"], {**diag1, **diag2})
        self.assertEqual(ui["warnings"][0]["code"], "table_area_quality_risk")
        self.assertTrue(ui["warnings"][0]["measurement"])
        for key in ("usability", "advice"):
            self.assertNotIn(key, ui)
        for item in ui["measurements"]["items"]:
            for forbidden in ("grade", "suggestion", "blocking"):
                self.assertNotIn(forbidden, item)

    def test_warning_and_unverified_measurements_do_not_become_failure(self):
        risk = measurement(code="plot_area_quality_risk", reason_code="below_preferred",
                           reason="Plot narrower than preferred.", recoverable=False)
        ui = verification_result.render_result([
            self.rendered(warnings=[dict(risk, measurement=True)], measurements=measurements([risk, measurement()]))
        ], [], None)
        self.assertEqual((ui["verdict"], ui["ok"], ui["failed"]), ("passed", True, 0))
        receipt = summarized_receipt([report(warnings=[dict(risk, measurement=True)], measurements=measurements([risk, measurement()]))])
        self.assertEqual((receipt["verdict"], receipt["complete"]), ("passed", True))
        self.assertEqual(lab(receipt)["verify"], "passed")
        uncovered = dict(panel="main_chart", reason="uncovered", detail="Not visible.",
                         code="plot_area_uncovered", component="plot", region="plot_area")
        rendered = verification_result.render_result([
            self.rendered(unverified=["main_chart"], unverified_reasons=[uncovered],
                          measurements=measurements([measurement(id="main_chart", code="plot_area_uncovered",
                                                                 reason_code="obscured", reason="Not visible.",
                                                                 recoverable=True)]))
        ], [], None)
        self.assertEqual((rendered["verdict"], rendered["ok"]), ("partial", True))
        self.assertEqual(rendered["unverified_reasons"], [uncovered])
        for key in ("code", "component", "region"):
            self.assertEqual(rendered["unverified_reasons"][0][key], uncovered[key])
        # Full summarize already retained extensions; issues mode must not drop top-level evidence.
        partial = report("partial", unverified=["main_chart"], unverified_reasons=[uncovered],
                         measurements=measurements([measurement(id="main_chart", code="plot_area_uncovered",
                                                                reason_code="obscured", reason="Not visible.",
                                                                recoverable=True)]),
                         panel_diagnostics={"main_chart": {"panel": "main_chart", "state": "hidden"}})
        compact = summarized_receipt([report(), partial], issues=True)
        self.assertEqual(compact["unverified_reasons"], [uncovered])
        self.assertEqual(compact["measurements"]["items"][-1]["code"], "plot_area_uncovered")
        self.assertNotIn("grade", compact["measurements"]["items"][-1])
        self.assertEqual(compact["panel_diagnostics"]["main_chart"]["state"], "hidden")
        self.assertEqual(lab(compact)["verify"], "partial")

    def test_evidence_validation_accepts_extensions_and_rejects_corruption(self):
        risk = check(grade="quality_risk", code="plot_area_quality_risk", reason_code="below_preferred",
                     reason="Plot narrower than preferred.", suggestion="Widen plot.", recoverable=False)
        value = usability([check(), risk])
        row = report(usability=copy.deepcopy(value), panel_diagnostics={"main_chart": {"panel": "main_chart"}})
        row.pop("stage", None)
        row.pop("changed", None)
        validated = evidence.validate_row(Path("."), 0, copy.deepcopy(row), CONTEXT)
        self.assertEqual(validated["usability"], value)
        self.assertEqual(validated["panel_diagnostics"]["main_chart"]["panel"], "main_chart")
        # Actual renderer emits content/default sizing sources as well as the declared four.
        for source in ("declared", "derived", "explicit", "unknown", "content", "default"):
            variant = copy.deepcopy(row)
            variant["usability"]["checks"][0]["required"]["source"] = source
            evidence.validate_row(Path("."), 0, variant, CONTEXT)
        # Legacy reason objects remain valid; documented new fields survive; unknown ones fail closed.
        legacy = copy.deepcopy(row)
        legacy.update(unverified=["main_chart"], unverified_reasons=[dict(panel="main_chart", reason="covered", detail="hidden")])
        evidence.validate_row(Path("."), 0, legacy, CONTEXT)
        extended = copy.deepcopy(legacy)
        extended["unverified_reasons"][0].update(code="plot_area_uncovered", component="plot", region="plot_area")
        evidence.validate_row(Path("."), 0, extended, CONTEXT)
        for change in (dict(extra="unexpected"), dict(panel=""), dict(code="")):
            bad = copy.deepcopy(extended)
            bad["unverified_reasons"][0].update(change)
            with self.assertRaises(ValueError):
                evidence.validate_row(Path("."), 0, bad, CONTEXT)
        for mutate in (
            lambda item: item["summary"].update(total=9),
            lambda item: item["summary"].update(normal=2),
            lambda item: item["checks"][0]["size"].update(width=-1),
            lambda item: item["checks"][0].update(blocking=True),
            lambda item: item["checks"][0].update(grade="ok"),
            lambda item: item["checks"][0].pop("required"),
            lambda item: item.update(version=2),
        ):
            bad = copy.deepcopy(value)
            mutate(bad)
            with self.assertRaises(ValueError):
                evidence.validate_row(Path("."), 0, dict(row, usability=bad), CONTEXT)
        with self.assertRaises(ValueError):
            evidence.validate_row(Path("."), 0, dict(row, panel_diagnostics=[]), CONTEXT)
        # Beta 11 objective measurements: same geometry checks, grades refused.
        mrow = report(measurements=measurements([measurement(), measurement(id="table.two", code="table_area_quality_risk", reason_code="below_preferred", recoverable=False)]))
        mrow.pop("stage", None); mrow.pop("changed", None)
        self.assertEqual(evidence.validate_row(Path("."), 0, copy.deepcopy(mrow), CONTEXT)["measurements"], mrow["measurements"])
        objective_reason = copy.deepcopy(mrow)
        objective_reason.update(unverified=["main_chart"], unverified_reasons=[dict(panel="main_chart", reason="below_min", detail="too small", code="plot_area_unusable", reason_code="below_min")])
        evidence.validate_row(Path("."), 0, objective_reason, CONTEXT)
        for mutate in (
            lambda item: item.update(version=2),
            lambda item: item["items"][0].update(grade="normal"),
            lambda item: item["items"][0].update(suggestion="Widen."),
            lambda item: item["items"][0].update(blocking=False),
            lambda item: item["items"][0].update(extra=1),
            lambda item: item["items"][0].update(code=""),
            lambda item: item["items"][0].update(region=""),
            lambda item: item["items"][0].update(recoverable=1),
            lambda item: item["items"][0].update(recoverable="yes"),
            lambda item: item["items"][0]["size"].update(width=-1),
            lambda item: item["items"][0]["size"].update(depth=1),
            lambda item: item["items"][0]["size"].pop("height"),
            lambda item: item["items"][0]["effective"].pop("width"),
            lambda item: item["items"][0]["effective"].update(height="40"),
            lambda item: item["items"][0]["required"].update(max_width=1),
            lambda item: item["items"][0]["required"].update(source="guessed"),
            lambda item: item["items"][0].pop("required"),
            lambda item: item.update(summary={}),
            lambda item: item.update(sources="x"),
            lambda item: item.update(sources=[1]),
            lambda item: item.update(sources=[{"report": 0, "count": -1}]),
            lambda item: item.update(sources=[{"report": "0", "count": 1}]),
            lambda item: item.update(sources=[{"report": True, "count": 1}]),
        ):
            bad = copy.deepcopy(mrow["measurements"])
            mutate(bad)
            with self.assertRaises(ValueError):
                evidence.validate_row(Path("."), 0, dict(mrow, measurements=bad), CONTEXT)
        # Renderer effective extensions per surface stay valid (width/height only are pinned).
        for effective in (
            {"width": 90, "height": 40, "width_source": "content", "height_source": "default"},
            {"width": 90, "height": 40, "content_width": 80, "content_height": 30, "padding_x": 5,
             "padding_y": 4, "inset": 2, "char_width": 7, "font_px": 13},
            {"width": 90, "height": 40, "data_height": 30, "header_height": 10, "row_height": 20,
             "rows": 3, "visible_rows": 2},
            {"width": 90, "height": 40, "lines": 5, "visible_lines": 4, "line_height": 12.5},
            {"width": 90, "height": 40, "canvas_width": 90, "canvas_height": 40,
             "overlay_width": 0, "overlay_height": 0},
            {"width": 90, "height": 40, "x": 3, "y": 4, "obscured_by": "toolbar"},
            {"width": 90, "height": 40, "x": 3, "y": 4, "svg_width": 80, "svg_height": 30, "groups": 2},
        ):
            variant = copy.deepcopy(mrow)
            variant["measurements"]["items"] = [measurement(effective=effective, detail={"groups": ["a"], "canvas_surface": True})]
            evidence.validate_row(Path("."), 0, variant, CONTEXT)
        evidence.validate_measurements({"version": 1, "items": [], "sources": [{"report": 0, "page": "main", "scenario": None, "exercise": None, "count": 0}]})
        # Legacy Beta 10 usability rows stay read-only valid and unchanged.
        self.assertEqual(evidence.validate_row(Path("."), 0, copy.deepcopy(row), CONTEXT)["usability"], value)

    def test_aggregation_fails_closed_on_inconsistent_evidence(self):
        good = measurements([measurement()])
        row = report(measurements=good)
        aggregated = verification_result.aggregate_measurements([row])
        self.assertEqual(len(aggregated["items"]), 1)
        self.assertEqual(aggregated["sources"][0]["count"], 1)
        bad = copy.deepcopy(good); bad["version"] = 2
        with self.assertRaises(ValueError):
            verification_result.aggregate_measurements([report(measurements=bad)])
        with self.assertRaises(ValueError):
            verification_result.aggregate_measurements([report(measurements={"version": 1, "items": "x"})])
        with self.assertRaises(ValueError):
            verification_result.aggregate_measurements([report(measurements={"version": 1, "items": [1]})])
        # A renderer regression must not smuggle legacy graded fields through aggregation.
        for pollution in (dict(grade="normal"), dict(suggestion="Widen."), dict(blocking=False), dict(extra=1)):
            polluted = measurement(**pollution)
            with self.assertRaises(ValueError):
                verification_result.aggregate_measurements([report(measurements=measurements([polluted]))])
        incomplete = measurement(); incomplete.pop("required")
        with self.assertRaises(ValueError):
            verification_result.aggregate_measurements([report(measurements=measurements([incomplete]))])
        with self.assertRaises(ValueError):
            verification_result.aggregate_panel_diagnostics([report(panel_diagnostics=[])])

    def test_compact_receipt_keeps_measurements_out_of_top_level(self):
        # Real CLI default and --summary-only both run with details=False:
        # the compact receipt must not embed full measurement geometry at
        # the top level; --details (and the manifest) retain it.
        row = report(measurements=measurements([measurement()]))
        for extra in (dict(details=False), dict(details=False, issues=True)):
            compact = summarized_receipt([copy.deepcopy(row)], **extra)
            self.assertNotIn("measurements", compact)
            self.assertNotIn("business_complete", compact["coverage_layers"])
        summary_only_rows = summarized_receipt([copy.deepcopy(row)], details=False)
        self.assertIn("measurements", summary_only_rows["reports"][0])
        detailed = summarized_receipt([copy.deepcopy(row)])
        self.assertEqual(len(detailed["measurements"]["items"]), 1)

    def test_absent_fields_are_not_invented(self):
        clean = summarized_receipt([report()])
        for key in ("usability", "advice", "measurements", "panel_diagnostics"):
            self.assertNotIn(key, clean)
        self.assertNotIn("business_complete", clean["coverage_layers"])
        rendered = verification_result.render_result([self.rendered()], [], None)
        for key in ("usability", "advice", "measurements", "panel_diagnostics"):
            self.assertNotIn(key, rendered)
        self.assertNotIn("business_complete", rendered["coverage_layers"])
        self.assertNotIn("code", rendered["unverified_reasons"][0]) if rendered["unverified_reasons"] else None


class CommandTargetTests(unittest.TestCase):
    """Option values must never masquerade as business entries in Lab counts."""

    def test_valued_verify_and_run_options_are_not_targets(self):
        cases = [
            ("--pages list . --issues", "001-meter", ".", "."),
            ("--pages all main.py", "001-meter", "main.py", "."),
            ("--pages=all main.py", "001-meter", "main.py", "."),
            ("--pages list --pages main .", "001-meter", ".", "."),
            ("--workspace-root deps .", "001-meter", ".", "."),
            ("--workspace-root=deps meter/main.py --copy", "001-meter", "meter/main.py", "meter"),
            ("--steps probes/x.json main.py", "001-meter", "main.py", "."),
            ("--steps probes/x.json .", "001-meter", ".", "."),
            ("--steps - main.py", "001-meter", "main.py", "."),
            ("--steps=- main.py", "001-meter", "main.py", "."),
            ("--steps -- main.py", "001-meter", "main.py", "."),
            ("--pages all ./meter/main.py --issues", "001-meter", "meter/main.py", "meter"),
            (r"--pages all D:\Lab\lab-x\001-meter\main.py", "001-meter", "main.py", "."),
            ('"--pages" "list" "."', "001-meter", ".", "."),
            ('"--receipt" "receipts/r 1.json" "meter/main.py"', "001-meter", "meter/main.py", "meter"),
            ("--hidden --demo --full --offline-key demo --receipt out.json meter/main.py", "001-meter", "meter/main.py", "meter"),
            ("--pages list main.py --issues --all-pages --fresh --reuse", "001-meter", "main.py", "."),
            ("--exercise case --scenario demo --evidence old --replay in.json --output out --size 960x540 --sizes 1010x623 main.py", "001-meter", "main.py", "."),
            ("-- run-dash.py", "001-meter", "run-dash.py", "run-dash.py"),
        ]
        for args, task, raw, target in cases:
            with self.subTest(args=args):
                self.assertEqual(metrics.command_path(args, task), raw)
                self.assertEqual(metrics.effective_verify_target(args, task), target)
        # Real invalid targets remain rejected rather than rescued by option skipping.
        for args in ("--pages list tests/verify_helper.py", "--steps probes/x.json ../other/main.py",
                     "--workspace-root deps --pages list", "--pages=all --issues"):
            with self.subTest(invalid=args):
                self.assertIsNone(metrics.effective_verify_target(args, "001-meter"))
        # Every declared value-taking option of verify and run is accounted for.
        self.assertEqual(metrics.VERIFY_VALUE_OPTIONS, {
            "--workspace-root", "--exercise", "--steps", "--offline-key", "--evidence",
            "--scenario", "--replay", "--output", "--size", "--sizes", "--pages", "--failure-page"})
        self.assertEqual(metrics.RUN_VALUE_OPTIONS, {"--offline-key", "--receipt"})

    def test_measure_counts_positional_target_with_options_before_and_after(self):
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE session_part(session_id TEXT,type TEXT,data TEXT,time_created INT,time_updated INT)")
        con.execute("CREATE TABLE session_message(session_id TEXT,type TEXT,data TEXT)")
        session = "target-options"
        base = 1_000_000
        passed = json.dumps(dict(HISTORICAL_008, reports=[], report_mode=None))
        # Use the current shape so this fixture exercises option parsing, not legacy proof.
        passed = summarized_receipt([report()], digest=DIGEST, issues=True)
        passed_text = json.dumps(passed)
        preview_text = json.dumps({"ok": True, "app": "0123456789abcdef", "title": "Preview", "pid": 42})
        commands = [
            ("corig verify --pages list . --issues", passed_text),
            ("corig verify --steps probes/x.json main.py --demo --issues", passed_text),
            ("corig verify --copy --workspace-root deps . --issues", passed_text),
            ("corig verify --steps=- --pages=all main.py --issues", passed_text),
            ("corig verify main.py --issues", passed_text),
            ("corig run --hidden --receipt tmp/r.json --offline-key demo meter/main.py", preview_text),
        ]
        for index, (command, output) in enumerate(commands):
            created = base + (index + 1) * 1000
            part = {"name": "shell", "state": {"status": "completed", "input": {"command": command},
                                              "metadata": {"exit": 0}, "content": [{"text": output}]}}
            con.execute("INSERT INTO session_part VALUES (?,?,?,?,?)",
                        (session, "tool", json.dumps(part), created, created + 400))
        result = metrics.measure(con, dict(id="001-meter", session=session, status="exited",
                                          launched=True, start=1000.0, end=1040.0, sources={"meter": "code"}), 60)
        self.assertEqual(result["verify_run"], 6)
        self.assertEqual(result["verify_complete"], 5)
        self.assertEqual(result["verify_partial"], 0)
        # All five verifications prove the one business target ".", never list/deps/probes.
        self.assertEqual(result["different_business_verify"], 1)
        self.assertEqual(result["changed_verify_options"], 4)
        self.assertEqual(result["first_run_seconds"], None)
        self.assertIsNotNone(result["last_complete_verify_seconds"])
        # Sanity-check that the first three old-parser failures really produced closed receipts.
        for index in range(5):
            command = commands[index][0]
            args = command.split("verify ", 1)[1]
            self.assertEqual(metrics.effective_verify_target(args, "001-meter"), ".")
        self.assertEqual(metrics.effective_verify_target("--steps probes/x.json main.py"), ".")
        self.assertEqual(metrics.effective_verify_target("--pages list . --issues"), ".")
        self.assertEqual(metrics.effective_verify_target("--workspace-root deps ."), ".")


if __name__ == "__main__":
    unittest.main(verbosity=2)
