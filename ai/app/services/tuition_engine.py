"""Pure-python business logic and calculation engine for AI01 - Tuition."""
from __future__ import annotations

import math
from typing import Any
import pandas as pd


STANDARD_CYCLE_SESSIONS = 8
STANDARD_FEE_PER_CYCLE = 1_000_000
PRICE_PER_SESSION = 125_000
SIBLING_DISCOUNT_RATE = 0.10


class TuitionEngineError(ValueError):
    """Raised when tuition parameters are invalid."""


class TuitionInputError(TuitionEngineError):
    """Raised when tuition inputs are invalid."""


def calculate_fee(
    base_fee: int = STANDARD_FEE_PER_CYCLE,
    has_sibling: bool = False,
    absent_sessions_prev: int = 0,
    centre_cancelled_sessions: int = 0,
    additional_deduction: int = 0,
    prior_carry_over_vnd: int = 0,
    deduction_reference_id: str | None = None,
    applied_deduction_ids: list[str] | set[str] | None = None,
) -> dict[str, Any]:
    """Calculate payable tuition for a student for an 8-session cycle according to NEKO Edu rules.
    
    Rules:
    1. Base fee = 1,000,000 VND / 8 sessions (125,000 VND/session).
    2. Sibling discount = 10% on original fee -> base = 900,000 VND.
    3. If absent > 4 sessions in previous cycle -> deduct ALL absent sessions (N * 125,000).
       If absent <= 4 sessions -> no absent deduction.
    4. Centre cancelled sessions in current cycle -> deduct 125,000 per session.
    5. Carry-over credit: excess deduction above cycle_base_fee transfers to next cycle
       (`next_cycle_carry_over_vnd`), and `deduction_reference_id` prevents double-counting
       if already present in `applied_deduction_ids`.
    6. Payable fee cannot be negative (min 0 VND).
    """
    if base_fee < 0:
        raise TuitionEngineError("Base fee cannot be negative")
    if absent_sessions_prev < 0 or absent_sessions_prev > STANDARD_CYCLE_SESSIONS:
        raise TuitionEngineError(f"Absent sessions must be between 0 and {STANDARD_CYCLE_SESSIONS}")
    if centre_cancelled_sessions < 0 or centre_cancelled_sessions > STANDARD_CYCLE_SESSIONS:
        raise TuitionEngineError(f"Cancelled sessions must be between 0 and {STANDARD_CYCLE_SESSIONS}")
    if additional_deduction < 0 or prior_carry_over_vnd < 0:
        raise TuitionEngineError("Deduction and carry-over credit cannot be negative")

    # Sibling discount
    discount_rate = SIBLING_DISCOUNT_RATE if has_sibling else 0.0
    discount_amount = int(base_fee * discount_rate)
    cycle_base_fee = base_fee - discount_amount

    # Anti-double-counting check for carried-over deduction credit
    applied_set = {str(x).strip() for x in (applied_deduction_ids or []) if str(x).strip()}
    ref_clean = str(deduction_reference_id).strip() if deduction_reference_id else None
    double_count_prevented = bool(ref_clean and ref_clean in applied_set)

    if double_count_prevented:
        effective_prior_carry_over = 0
        absent_deduction = 0
        absent_deduction_reason = f"Bỏ qua đợt giảm trừ {ref_clean} (đã áp dụng ở kỳ trước – chống tính trùng)"
    else:
        effective_prior_carry_over = int(prior_carry_over_vnd)
        # Absent deduction (rule: only if absent > 4 sessions, deduct all absent sessions)
        if absent_sessions_prev > 4:
            absent_deduction = absent_sessions_prev * PRICE_PER_SESSION
            absent_deduction_reason = f"Vắng {absent_sessions_prev}/{STANDARD_CYCLE_SESSIONS} buổi kỳ trước (-{absent_deduction:,}đ)"
        else:
            absent_deduction = 0
            absent_deduction_reason = "Không giảm trừ vắng (nghỉ <= 4 buổi)"

    # Centre cancellation deduction
    cancellation_deduction = centre_cancelled_sessions * PRICE_PER_SESSION

    total_deductions = (
        absent_deduction
        + cancellation_deduction
        + additional_deduction
        + effective_prior_carry_over
    )
    raw_balance = cycle_base_fee - total_deductions
    final_payable = max(0, raw_balance)
    next_cycle_carry_over_vnd = max(0, -raw_balance)

    if double_count_prevented:
        carry_over_note = f"Đã chặn tính trùng mã giảm trừ '{ref_clean}' (đã sử dụng trước đó)."
    elif next_cycle_carry_over_vnd > 0:
        carry_over_note = (
            f"Khoản giảm trừ dư {next_cycle_carry_over_vnd:,}đ được chuyển sang chu kỳ tiếp theo "
            "(kèm khóa mã tham chiếu để không tính trùng)."
        )
    elif effective_prior_carry_over > 0:
        carry_over_note = f"Đã khấu trừ {effective_prior_carry_over:,}đ số dư giảm trừ chuyển từ chu kỳ trước."
    else:
        carry_over_note = "Không có khoản giảm trừ dư chuyển kỳ sau."

    return {
        "original_fee": base_fee,
        "has_sibling": has_sibling,
        "discount_rate": discount_rate,
        "discount_amount": discount_amount,
        "cycle_base_fee": cycle_base_fee,
        "absent_sessions_prev": absent_sessions_prev,
        "absent_deduction": absent_deduction,
        "absent_deduction_reason": absent_deduction_reason,
        "centre_cancelled_sessions": centre_cancelled_sessions,
        "cancellation_deduction": cancellation_deduction,
        "additional_deduction": additional_deduction,
        "prior_carry_over_applied_vnd": effective_prior_carry_over,
        "total_deductions": total_deductions,
        "final_payable": final_payable,
        "next_cycle_carry_over_vnd": next_cycle_carry_over_vnd,
        "double_count_prevented": double_count_prevented,
        "carry_over_note": carry_over_note,
    }


def classify_debt_status(status_str: str | None) -> str:
    """Normalize raw Vietnamese debt status to standard status code.
    
    Status codes:
    - PAID: Đã nộp
    - OVERDUE: Quá hạn (>4 buổi)
    - PENDING: Chờ xác minh
    """
    if not status_str or not isinstance(status_str, str):
        return "PENDING"
    
    s = status_str.strip().lower()
    if "đã nộp" in s or "da nop" in s or "paid" in s:
        return "PAID"
    if "quá hạn" in s or "qua han" in s or "overdue" in s:
        return "OVERDUE"
    return "PENDING"


def get_debt_alerts(df: pd.DataFrame, status_column: str = "t9_status_norm") -> list[dict[str, Any]]:
    """Filter records that have an OVERDUE debt status."""
    if df.empty or status_column not in df.columns:
        return []
    
    overdue_mask = df[status_column].str.upper() == "OVERDUE"
    overdue_df = df[overdue_mask]
    
    alerts = []
    for _, row in overdue_df.iterrows():
        alerts.append({
            "student_id": row.get("student_id", ""),
            "full_name": row.get("full_name", ""),
            "class_name": row.get("class_name", ""),
            "status": "OVERDUE",
            "receivable_amount": int(row.get("t9_receivable", row.get("base_fee_cycle", 1000000))),
            "reason": "Chưa thanh toán sau 4 buổi đầu tiên của chu kỳ 8 buổi",
            "action_recommended": "Manager liên hệ trực tiếp phụ huynh để hỗ trợ gia hạn hoặc thu học phí",
        })
    return alerts


def compute_collection_rate(df: pd.DataFrame, status_column: str = "t9_status_norm") -> float:
    """Calculate collection rate: PAID / Total (safe against empty df)."""
    if df.empty or status_column not in df.columns:
        return 0.0
    total = len(df)
    paid_count = (df[status_column].str.upper() == "PAID").sum()
    return round(float(paid_count / total), 4)
