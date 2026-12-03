"""Read-only tuition policy specification, separate from effective SQL policies.

This module never creates policies, updates invoices, or performs payments. The
preview is arithmetic for reviewing the draft, not the production billing engine.
"""

import json
from pathlib import Path


DRAFT_PATH = Path(__file__).resolve().parents[2] / "config" / "tuition_policy.draft.json"
_POST_DISCOUNT_UNIT = "POST_SIBLING_DISCOUNT_DIVIDED_BY_8"


def _require(condition: bool, field: str) -> None:
    if not condition:
        raise ValueError(f"Invalid or unsafe tuition draft configuration: {field}")


def validate_draft_policy(policy: dict) -> None:
    """Fail closed if a file edit makes this unconfirmed draft look active."""
    _require(isinstance(policy, dict), "policy")
    _require(policy.get("status") == "DRAFT", "status")
    _require(policy.get("implementation_status") == "DRAFT_SPECIFICATION_ONLY", "implementation_status")
    _require("effective_from" in policy and policy["effective_from"] is None, "effective_from")
    _require(policy.get("automatic_application") is False, "automatic_application")
    _require(policy.get("protect_existing_imported_records") is True, "protect_existing_imported_records")
    _require(policy.get("source") == {
        "type": "USER_CONFIRMED_RULES", "confirmed_on": "2026-11-30"
    }, "source")
    _require(policy.get("cycle") == {
        "sessions_per_cycle": 8,
        "sessions_per_week": 2,
        "session_duration_minutes": 90,
        "base_amount": 1000000,
        "currency": "VND",
        "basis": "ACTUAL_CLASS_SCHEDULE",
    }, "cycle")
    _require(policy.get("sibling_discount") == {
        "percent": 10,
        "eligibility": "BIOLOGICAL_SIBLINGS_CONCURRENTLY_ENROLLED",
        "termination": "NEXT_CYCLE_AFTER_SIBLING_WITHDRAWAL",
    }, "sibling_discount")
    _require(policy.get("student_absence") == {
        "no_reduction_allowance": 4,
        "eligible_statuses": ["EXCUSED_ABSENCE", "UNEXCUSED_ABSENCE"],
        "credit_sessions": "ONLY_ABSENCES_EXCEEDING_ALLOWANCE",
        "unit_basis": _POST_DISCOUNT_UNIT,
        "unpaid_handling": "ADJUST_CURRENT_CYCLE",
        "paid_handling": "CREDIT_NEXT_CYCLE",
        "withdrawal_refund": False,
    }, "student_absence")
    _require(policy.get("center_cancellation") == {
        "counts_as_student_absence": False,
        "unit_basis": _POST_DISCOUNT_UNIT,
        "unpaid_handling": "ADJUST_CURRENT_CYCLE",
        "paid_options": ["REFUND", "CREDIT_NEXT_CYCLE"],
        "decision_role": "MANAGER",
        "retain_session_history": True,
    }, "center_cancellation")
    blockers = policy.get("activation_blockers")
    _require(isinstance(blockers, list) and len(blockers) >= 4, "activation_blockers")
    _require(all(isinstance(item, dict) and item.get("code") and item.get("message") for item in blockers), "activation_blockers")
    _require({item["code"] for item in blockers} >= {
        "EFFECTIVE_DATE_UNCONFIRMED",
        "ABSENCE_ENGINE_REQUIRES_UPDATE",
        "POST_DISCOUNT_UNIT_REQUIRES_UPDATE",
        "PAID_CANCELLATION_CHOICE_REQUIRES_UPDATE",
    }, "activation_blockers")


def get_draft_policy(path: Path | None = None) -> dict:
    """Load a fresh JSON object; no mutable global cache and no database access."""
    policy = json.loads((path or DRAFT_PATH).read_text(encoding="utf-8"))
    validate_draft_policy(policy)
    return policy


def preview_draft_amounts(
    *,
    absence_count: int,
    cancelled_session_count: int = 0,
    sibling_eligible: bool = False,
    invoice_paid: bool = False,
    paid_cancellation_decision: str | None = None,
) -> dict:
    """Review one draft cycle without reading or changing any financial record.

    A cancelled session and an absence cannot refer to the same session. This
    preview does not perform withdrawal settlement. Pending cancellation amounts
    are not silently credited or refunded.
    """
    policy = get_draft_policy()
    sessions = policy["cycle"]["sessions_per_cycle"]
    for name, value in (("absence_count", absence_count), ("cancelled_session_count", cancelled_session_count)):
        _require(type(value) is int and 0 <= value <= sessions, name)
    _require(absence_count + cancelled_session_count <= sessions, "disjoint_session_counts")
    for name, value in (("sibling_eligible", sibling_eligible), ("invoice_paid", invoice_paid)):
        _require(type(value) is bool, name)
    _require(paid_cancellation_decision in (None, "REFUND", "CREDIT_NEXT_CYCLE"), "paid_cancellation_decision")
    _require(paid_cancellation_decision is None or (invoice_paid and cancelled_session_count > 0), "paid_cancellation_decision")

    base = policy["cycle"]["base_amount"]
    sibling_discount = base * policy["sibling_discount"]["percent"] // 100 if sibling_eligible else 0
    after_discount = base - sibling_discount
    unit_amount = after_discount // sessions
    eligible_absences = max(0, absence_count - policy["student_absence"]["no_reduction_allowance"])
    absence_reduction = eligible_absences * unit_amount
    cancellation_reduction = cancelled_session_count * unit_amount
    current_reduction = 0 if invoice_paid else absence_reduction + cancellation_reduction
    next_cycle_credit = absence_reduction if invoice_paid else 0
    refund_amount = 0
    pending_manager_decision_amount = 0
    if invoice_paid and cancellation_reduction:
        if paid_cancellation_decision == "REFUND":
            refund_amount = cancellation_reduction
        elif paid_cancellation_decision == "CREDIT_NEXT_CYCLE":
            next_cycle_credit += cancellation_reduction
        else:
            pending_manager_decision_amount = cancellation_reduction

    return {
        "status": "PREVIEW_ONLY",
        "automatic_application": False,
        "base_amount": base,
        "sibling_discount_amount": sibling_discount,
        "post_discount_amount": after_discount,
        "per_session_amount": unit_amount,
        "absence_reduction_amount": absence_reduction,
        "cancellation_reduction_amount": cancellation_reduction,
        "current_cycle_reduction_amount": current_reduction,
        "current_cycle_amount": after_discount - current_reduction,
        "next_cycle_credit_amount": next_cycle_credit,
        "refund_amount": refund_amount,
        "pending_manager_decision_amount": pending_manager_decision_amount,
        "withdrawal_refund_amount": 0,
    }
