# filepath: app/services/tuition_analytics.py
"""Tuition analytics and summary aggregation for AI01."""
from __future__ import annotations

from typing import Any
import pandas as pd
from app.services.tuition_engine import TuitionInputError, compute_collection_rate


def _is_overdue(status_str: Any) -> bool:
    if not status_str or pd.isna(status_str):
        return False
    s = str(status_str).lower()
    return "quá hạn" in s or "overdue" in s


def _is_pending(status_str: Any) -> bool:
    if not status_str or pd.isna(status_str):
        return False
    s = str(status_str).lower()
    return "chờ xác minh" in s or "pending" in s


def _is_paid(status_str: Any) -> bool:
    if not status_str or pd.isna(status_str):
        return False
    s = str(status_str).lower()
    return "đã nộp" in s or "paid" in s


def tuition_overview(df: pd.DataFrame) -> dict[str, Any]:
    """Generate high-level tuition overview metrics."""
    if df.empty:
        raise TuitionInputError("DataFrame must not be empty")

    required = ["month7_fee", "month8_fee", "month9_fee", "month7_status", "month8_status", "month9_status"]
    for col in required:
        if col not in df.columns:
            raise TuitionInputError(f"Missing required column: {col}")

    total_students = len(df)
    has_sib_col = "has_sibling" if "has_sibling" in df.columns else "has_sibling_num"
    sibling_count = int(df[has_sib_col].astype(bool).sum()) if has_sib_col in df.columns else 0

    total_billed = int(df["month7_fee"].sum() + df["month8_fee"].sum() + df["month9_fee"].sum())

    overdue_mask = (
        df["month7_status"].apply(_is_overdue)
        | df["month8_status"].apply(_is_overdue)
        | df["month9_status"].apply(_is_overdue)
    )
    total_overdue_students = int(overdue_mask.sum())

    pending_mask = (
        df["month7_status"].apply(_is_pending)
        | df["month8_status"].apply(_is_pending)
        | df["month9_status"].apply(_is_pending)
    )
    total_pending_students = int(pending_mask.sum())

    monthly_stats = []
    total_paid_all = 0
    total_billed_all = 0

    for idx, (m_code, fee_col, st_col) in enumerate([
        ("T7", "month7_fee", "month7_status"),
        ("T8", "month8_fee", "month8_status"),
        ("T9", "month9_fee", "month9_status"),
    ]):
        billed = int(df[fee_col].sum())
        paid_c = int(df[st_col].apply(_is_paid).sum())
        od_c = int(df[st_col].apply(_is_overdue).sum())
        pend_c = int(df[st_col].apply(_is_pending).sum())
        paid_amount = int(df[df[st_col].apply(_is_paid)][fee_col].sum())
        
        rate = round(paid_amount / billed, 4) if billed > 0 else (1.0 if paid_c == total_students else 0.0)
        total_paid_all += paid_amount
        total_billed_all += billed

        monthly_stats.append({
            "month": m_code,
            "total_billed": billed,
            "paid_count": paid_c,
            "overdue_count": od_c,
            "pending_count": pend_c,
            "collection_rate": rate,
        })

    overall_rate = round(total_paid_all / total_billed_all, 4) if total_billed_all > 0 else 1.0

    return {
        "total_students": total_students,
        "students_with_sibling_discount": sibling_count,
        "total_billed_all_months": total_billed,
        "total_overdue_students": total_overdue_students,
        "total_pending_students": total_pending_students,
        "overall_collection_rate": overall_rate,
        "monthly_stats": monthly_stats,
    }


def tuition_by_class(df: pd.DataFrame) -> dict[str, Any]:
    """Aggregate tuition status breakdown by class."""
    if df.empty or "class_name" not in df.columns:
        raise TuitionInputError("DataFrame must not be empty and contain class_name")

    has_sib_col = "has_sibling" if "has_sibling" in df.columns else "has_sibling_num"
    results = []

    for class_name, group in df.groupby("class_name"):
        billed = int(group["month7_fee"].sum() + group["month8_fee"].sum() + group["month9_fee"].sum())
        paid_amount = 0
        for fee_col, st_col in [("month7_fee", "month7_status"), ("month8_fee", "month8_status"), ("month9_fee", "month9_status")]:
            paid_amount += int(group[group[st_col].apply(_is_paid)][fee_col].sum())
        
        c_rate = round(paid_amount / billed, 4) if billed > 0 else 1.0
        sib_c = int(group[has_sib_col].astype(bool).sum()) if has_sib_col in group.columns else 0

        t7_od = int(group["month7_status"].apply(_is_overdue).sum())
        t8_od = int(group["month8_status"].apply(_is_overdue).sum())
        t9_od = int(group["month9_status"].apply(_is_overdue).sum())

        results.append({
            "class_name": str(class_name),
            "student_count": len(group),
            "total_billed": billed,
            "T7_overdue": t7_od,
            "T8_overdue": t8_od,
            "T9_overdue": t9_od,
            "sibling_discount_count": sib_c,
            "collection_rate": c_rate,
        })

    results.sort(key=lambda x: x["total_billed"], reverse=True)
    return {
        "total_classes": len(results),
        "data": results,
    }


def debt_breakdown(df: pd.DataFrame) -> dict[str, Any]:
    """Aggregate overdue debt alerts and monthly overdue breakdown."""
    if df.empty:
        raise TuitionInputError("DataFrame must not be empty")

    overdue_alerts = []
    total_overdue_amt = 0

    monthly_od = {
        "T7": 0,
        "T8": 0,
        "T9": 0,
    }

    for _, row in df.iterrows():
        sid = str(row.get("student_id", ""))
        name = str(row.get("full_name", ""))
        cname = str(row.get("class_name", ""))
        
        student_od_months = []
        for m_code, fee_col, st_col in [
            ("T7", "month7_fee", "month7_status"),
            ("T8", "month8_fee", "month8_status"),
            ("T9", "month9_fee", "month9_status"),
        ]:
            if _is_overdue(row.get(st_col)):
                amt = int(row.get(fee_col, 0))
                student_od_months.append({"month": m_code, "overdue_amount": amt})
                monthly_od[m_code] += amt
                total_overdue_amt += amt

        if student_od_months:
            overdue_alerts.append({
                "student_id": sid,
                "full_name": name,
                "class_name": cname,
                "overdue_months": student_od_months,
            })

    pending_mask = (
        df["month7_status"].apply(_is_pending)
        | df["month8_status"].apply(_is_pending)
        | df["month9_status"].apply(_is_pending)
    )

    return {
        "overdue_count": len(overdue_alerts),
        "pending_count": int(pending_mask.sum()),
        "total_overdue_amount": total_overdue_amt,
        "monthly_overdue": [
            {"month": m, "overdue_amount": amt}
            for m, amt in monthly_od.items()
        ],
        "overdue_alerts": overdue_alerts,
    }


def monthly_collection_trend(df: pd.DataFrame) -> dict[str, Any]:
    """Track month-over-month collection and billing trend."""
    if df.empty:
        raise TuitionInputError("DataFrame must not be empty")

    data = []
    prev_billed: int | None = None

    for m_code, fee_col, st_col in [
        ("T7", "month7_fee", "month7_status"),
        ("T8", "month8_fee", "month8_status"),
        ("T9", "month9_fee", "month9_status"),
    ]:
        billed = int(df[fee_col].sum())
        paid_c = int(df[st_col].apply(_is_paid).sum())
        od_c = int(df[st_col].apply(_is_overdue).sum())
        pend_c = int(df[st_col].apply(_is_pending).sum())
        paid_amt = int(df[df[st_col].apply(_is_paid)][fee_col].sum())
        od_amt = int(df[df[st_col].apply(_is_overdue)][fee_col].sum())
        rate = round(paid_amt / billed, 4) if billed > 0 else (1.0 if paid_c == len(df) else 0.0)

        billed_change = (billed - prev_billed) if prev_billed is not None else None
        prev_billed = billed

        data.append({
            "month": m_code,
            "total_billed": billed,
            "paid_count": paid_c,
            "overdue_count": od_c,
            "pending_count": pend_c,
            "collection_rate": rate,
            "overdue_amount": od_amt,
            "billed_change": billed_change,
        })

    return {
        "months": ["T7", "T8", "T9"],
        "data": data,
    }
