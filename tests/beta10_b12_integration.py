"""Independent cross-module checks for Beta 10 B1-B12 rework.

Run with: python -B tests/beta10_b12_integration.py
Redacted top-level session receipts are versioned fixtures. No historical workspace is required.
"""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB_TOOLS = ROOT / "tests" / "lab"
if str(LAB_TOOLS) not in sys.path:
    sys.path.insert(0, str(LAB_TOOLS))
import metrics  # noqa: E402

REAL_RECEIPTS = ROOT / "tests/fixtures/verify-receipts.json"
DIGEST = "8778ba042dc0f38e3b3416211cc9ab3dcda594362f8dddb006339a3233f2c6ab"


def real_008_receipt_rows() -> list[dict]:
    """Read only the redacted top-level receipts retained by the session export."""
    rows = json.loads(REAL_RECEIPTS.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not all(isinstance(row, dict) and isinstance(row.get("receipt"), dict) for row in rows):
        raise AssertionError("authorized receipt evidence must be a list of {receipt: object} records")
    return rows


def actual_condensed_008() -> dict:
    """The redacted passed --demo --issues receipt from baseline, never a typed fixture."""
    passed = [row for row in real_008_receipt_rows()
              if row.get("message") == 81 and row["receipt"].get("verdict") == "passed"]
    if len(passed) != 1:
        raise AssertionError(f"expected the single real passed baseline receipt, got {len(passed)}")
    return copy.deepcopy(passed[0]["receipt"])


def synthetic_condensed_008() -> dict:
    """Mutation seed documenting the semantic shape; not an evidence fixture."""
    return {
        "ok": True,
        "verdict": "passed",
        "reviewed": 1,
        "reports": [],
        "coverage": "complete",
        "complete": True,
        "source_sha256": DIGEST,
        "failed": 0,
        "failures": [],
        "unverified": [],
        "unverified_reasons": [],
        "not_covered": [],
        "state_trusted": True,
        "execution_ok": True,
        "issue_count": 0,
        "issue_types": {},
        "next_step": None,
        "errors": [],
    }


def classify(fields: dict) -> dict:
    # The Lab counter consumes this JSON-text boundary. Real receipts and
    # synthetic negative mutations both cross it without shortcuts.
    return metrics.receipt(json.dumps(fields, ensure_ascii=False))


class ReceiptIntegrationTests(unittest.TestCase):
    def test_real_baseline_evidence_shape_is_bound_not_handwritten(self):
        rows = real_008_receipt_rows()
        self.assertEqual([row["message"] for row in rows], [70, 75, 81])
        actual = actual_condensed_008()
        self.assertEqual(actual["source_sha256"], DIGEST)
        self.assertEqual(actual["reports"], [])
        self.assertEqual(actual["reviewed"], 1)
        self.assertEqual(actual["issue_count"], 0)
        self.assertEqual(actual["errors_count"], 0)
        self.assertIn("capture_stable", actual)
        # Nested report objects are not separate shell invocations.
        for item in rows:
            output = json.dumps(item["receipt"])
            self.assertEqual(metrics.top_level_receipts(output), [item["receipt"]])

    def test_actual_008_condensed_shape_is_complete_verification(self):
        actual = actual_condensed_008()
        result = classify(actual)
        self.assertEqual(result["verify"], "passed", result)
        self.assertEqual(result["digest"], actual["source_sha256"])
        self.assertTrue(result["pages"], "the passed compact receipt proves reviewed pages")
        self.assertFalse(result["failed"])
        self.assertFalse(result["starter"])

    def test_real_failed_attempts_are_never_counted_as_verified(self):
        failed = [row for row in real_008_receipt_rows() if row["receipt"].get("verdict") != "passed"]
        self.assertEqual([row["message"] for row in failed], [70, 75])
        for row in failed:
            with self.subTest(message=row["message"], stage=row["receipt"].get("stage")):
                receipt = row["receipt"]
                self.assertEqual(receipt["verdict"], "failed")
                result = classify(receipt)
                self.assertIsNone(result["verify"], result)
                self.assertTrue(result["failed"], result)

    def test_condensed_partial_is_not_counted_complete(self):
        r = synthetic_condensed_008()
        r.update(verdict="partial", ok=True, coverage="partial", complete=False,
                 unverified=["main_chart"], unverified_reasons=[{"panel": "main_chart", "reason": "obscured"}])
        result = classify(r)
        self.assertEqual(result["verify"], "partial", result)

    def test_missing_condensed_proof_fields_stay_unverified(self):
        essential = ("coverage", "complete", "reviewed", "source_sha256", "failed", "failures",
                     "unverified", "state_trusted", "execution_ok", "issue_count")
        for key in essential:
            with self.subTest(missing=key):
                r = synthetic_condensed_008()
                del r[key]
                self.assertIsNone(classify(r)["verify"], f"missing {key} must not be accepted")

    def test_inconsistent_or_untrusted_states_do_not_pass(self):
        cases = {
            "partial_coverage": {"coverage": "partial"},
            "complete_false": {"complete": False},
            "contradictory_coverage": {"coverage": "partial", "complete": True},
            "execution_false": {"execution_ok": False},
            "untrusted": {"state_trusted": False},
            "unverified_item": {"unverified": ["main_chart"]},
            "unverified_reason": {"unverified_reasons": [{"panel": "main_chart", "reason": "hidden"}]},
            "not_covered": {"not_covered": [{"kind": "page", "id": "history"}]},
            "failure_flag": {"failed": 1},
            "failure_list": {"failures": [{"kind": "stage", "stage": "startup", "error": "boom"}]},
            "failure_errors": {"errors": [{"phase": "inspect", "detail": "boom"}], "errors_count": 1},
            "issue_count": {"issue_count": 1, "issue_types": {"key_offscreen": 1}},
            "bad_reviewed_zero": {"reviewed": 0},
            "bad_reviewed_bool": {"reviewed": True},
            "bad_reviewed_text": {"reviewed": "1"},
            "ok_false": {"ok": False},
            "verdict_failed": {"verdict": "failed"},
            "verdict_unknown": {"verdict": "complete"},
            "digest_null": {"source_sha256": None},
            "digest_short": {"source_sha256": DIGEST[:63]},
            "digest_nonhex": {"source_sha256": "z" * 64},
        }
        for name, patch in cases.items():
            with self.subTest(case=name):
                r = synthetic_condensed_008()
                r.update(patch)
                self.assertIsNone(classify(r)["verify"], f"{name} must not count as completed verification")

    def test_wrong_container_types_do_not_forge_success(self):
        cases = {
            "reports_object": {"reports": {"count": 0}},
            "reports_null": {"reports": None},
            "reports_string": {"reports": "none"},
            "failures_null": {"failures": None},
            "unverified_null": {"unverified": None},
            "reviewed_float": {"reviewed": 1.0},
            "reviewed_negative": {"reviewed": -1},
            "digest_upper_only": {"source_sha256": "A" * 64},
        }
        for name, patch in cases.items():
            with self.subTest(case=name):
                r = synthetic_condensed_008()
                r.update(patch)
                self.assertIsNone(classify(r)["verify"], f"{name} must not count as completed verification")

    def test_legacy_condensed_without_proof_fields_is_not_retroactively_passed(self):
        legacy = {"ok": True, "verdict": "passed", "reviewed": 1, "reports": [], "coverage": "complete"}
        result = classify(legacy)
        self.assertIsNone(result["verify"], "old sparse receipt lacks positive proof fields")
        self.assertTrue(result["failed"] is False)

    def test_receipt_parser_is_pure_and_does_not_mutate_input(self):
        for name, source in (("real", actual_condensed_008()), ("synthetic", synthetic_condensed_008())):
            with self.subTest(source=name):
                frozen = copy.deepcopy(source)
                before = json.dumps(source, sort_keys=True, ensure_ascii=False)
                classify(source)
                self.assertEqual(source, frozen)
                self.assertEqual(json.dumps(source, sort_keys=True, ensure_ascii=False), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
