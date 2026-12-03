r"""Isolated draft-policy checks: no pytest fixtures or database writes.

Run: .\.venv\Scripts\python.exe -B .\scripts\check_tuition_draft.py
"""

from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.tuition_schema import TuitionPolicyDraftSchema
from app.services.tuition_policy_draft_service import (
    get_draft_policy,
    preview_draft_amounts,
    validate_draft_policy,
)


class DraftPolicyTests(unittest.TestCase):
    def test_contract_keeps_policy_unconfirmed_and_imported_records_protected(self):
        policy = get_draft_policy()
        body = TuitionPolicyDraftSchema().dump(policy)
        self.assertEqual(body, policy)
        self.assertEqual(body["status"], "DRAFT")
        self.assertIsNone(body["effective_from"])
        self.assertIs(body["automatic_application"], False)
        self.assertIs(body["protect_existing_imported_records"], True)
        self.assertIs(body["student_absence"]["withdrawal_refund"], False)

    def test_draft_cannot_become_active_by_accidental_config_edit(self):
        for key, value in (
            ("status", "ACTIVE"),
            ("effective_from", "2026-11-30"),
            ("automatic_application", True),
            ("protect_existing_imported_records", False),
            ("implementation_status", "IMPLEMENTED"),
            ("activation_blockers", []),
        ):
            with self.subTest(key=key):
                altered = get_draft_policy()
                altered[key] = value
                with self.assertRaises(ValueError):
                    validate_draft_policy(altered)

    def test_unknown_absence_or_cancellation_rule_fails_closed(self):
        policy = get_draft_policy()
        alterations = (
            ("student_absence", "credit_sessions", "ALL_ABSENCES_IF_OVER_THRESHOLD"),
            ("student_absence", "eligible_statuses", ["EXCUSED_ABSENCE"]),
            ("student_absence", "unit_basis", "BASE_AMOUNT_DIVIDED_BY_8"),
            ("center_cancellation", "counts_as_student_absence", True),
            ("center_cancellation", "paid_options", ["CREDIT_NEXT_CYCLE"]),
            ("center_cancellation", "retain_session_history", False),
        )
        for group, key, value in alterations:
            with self.subTest(group=group, key=key):
                changed = deepcopy(policy)
                changed[group][key] = value
                with self.assertRaises(ValueError):
                    validate_draft_policy(changed)

    def test_loader_reads_file_fresh_and_returns_independent_objects(self):
        first = get_draft_policy()
        first["status"] = "ACTIVE"
        self.assertEqual(get_draft_policy()["status"], "DRAFT")
        with tempfile.TemporaryDirectory() as folder:
            draft = Path(folder) / "policy.json"
            draft.write_text(json.dumps(first), encoding="utf-8")
            with self.assertRaises(ValueError):
                get_draft_policy(draft)

    def test_first_four_absences_never_reduce_tuition(self):
        for siblings in (False, True):
            for count in range(5):
                with self.subTest(siblings=siblings, absences=count):
                    preview = preview_draft_amounts(absence_count=count, sibling_eligible=siblings)
                    self.assertEqual(preview["absence_reduction_amount"], 0)

    def test_only_absences_from_fifth_receive_credit(self):
        for count, expected in ((5, 125000), (6, 250000), (8, 500000)):
            with self.subTest(absences=count):
                preview = preview_draft_amounts(absence_count=count)
                self.assertEqual(preview["absence_reduction_amount"], expected)
                self.assertEqual(preview["current_cycle_amount"], 1000000 - expected)

    def test_sibling_absence_uses_discounted_source_cycle_amount(self):
        preview = preview_draft_amounts(absence_count=5, sibling_eligible=True)
        self.assertEqual(preview["sibling_discount_amount"], 100000)
        self.assertEqual(preview["per_session_amount"], 112500)
        self.assertEqual(preview["absence_reduction_amount"], 112500)
        self.assertEqual(preview["current_cycle_amount"], 787500)

    def test_paid_absence_keeps_current_invoice_and_credits_next_cycle(self):
        preview = preview_draft_amounts(absence_count=5, sibling_eligible=True, invoice_paid=True)
        self.assertEqual(preview["current_cycle_reduction_amount"], 0)
        self.assertEqual(preview["current_cycle_amount"], 900000)
        self.assertEqual(preview["next_cycle_credit_amount"], 112500)
        self.assertEqual(preview["refund_amount"], 0)

    def test_centre_cancellation_does_not_consume_absence_allowance(self):
        preview = preview_draft_amounts(absence_count=4, cancelled_session_count=1, sibling_eligible=True)
        self.assertEqual(preview["absence_reduction_amount"], 0)
        self.assertEqual(preview["cancellation_reduction_amount"], 112500)
        self.assertEqual(preview["current_cycle_amount"], 787500)

    def test_paid_cancellation_requires_manager_decision(self):
        preview = preview_draft_amounts(absence_count=0, cancelled_session_count=1, invoice_paid=True)
        self.assertEqual(preview["current_cycle_amount"], 1000000)
        self.assertEqual(preview["pending_manager_decision_amount"], 125000)
        self.assertEqual(preview["next_cycle_credit_amount"], 0)
        self.assertEqual(preview["refund_amount"], 0)

    def test_paid_cancellation_can_be_refund_without_crediting_again(self):
        preview = preview_draft_amounts(
            absence_count=0, cancelled_session_count=1, sibling_eligible=True,
            invoice_paid=True, paid_cancellation_decision="REFUND",
        )
        self.assertEqual(preview["refund_amount"], 112500)
        self.assertEqual(preview["next_cycle_credit_amount"], 0)
        self.assertEqual(preview["pending_manager_decision_amount"], 0)

    def test_paid_cancellation_can_be_credit_without_refunding_again(self):
        preview = preview_draft_amounts(
            absence_count=5, cancelled_session_count=1, sibling_eligible=True,
            invoice_paid=True, paid_cancellation_decision="CREDIT_NEXT_CYCLE",
        )
        self.assertEqual(preview["next_cycle_credit_amount"], 225000)
        self.assertEqual(preview["refund_amount"], 0)

    def test_invalid_counts_and_decisions_are_rejected(self):
        for options in (
            {"absence_count": -1}, {"absence_count": 9},
            {"absence_count": True}, {"absence_count": 5.0},
            {"absence_count": 5, "cancelled_session_count": 4},
            {"absence_count": 0, "sibling_eligible": 1},
            {"absence_count": 0, "cancelled_session_count": 1, "paid_cancellation_decision": "REFUND"},
            {"absence_count": 0, "invoice_paid": True, "paid_cancellation_decision": "REFUND"},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                preview_draft_amounts(**options)


if __name__ == "__main__":
    unittest.main(verbosity=2)
