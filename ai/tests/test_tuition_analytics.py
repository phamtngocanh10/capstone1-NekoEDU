"""Tests for app.services.tuition_analytics (AI01).

Covers:
- tuition_overview: totals, sibling count, overdue/pending aggregation
- tuition_by_class: per-class grouping and sorting
- debt_breakdown: alert list, overdue amounts, pending count
- monthly_collection_trend: MoM billed change, collection rate
"""

from __future__ import annotations

import pandas as pd
import pytest

from app.services.tuition_analytics import (
    debt_breakdown,
    monthly_collection_trend,
    tuition_by_class,
    tuition_overview,
)
from app.services.tuition_engine import TuitionInputError


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

def _make_row(
    student_id: str = "HS001",
    full_name: str = "Student",
    class_name: str = "Kindy A",
    has_sibling: bool = False,
    base_fee_cycle: int = 1_000_000,
    month7_fee: int = 1_000_000,
    month7_status: str = "Đã nộp",
    month8_fee: int = 1_000_000,
    month8_status: str = "Đã nộp",
    month9_deduction: int = 0,
    month9_fee: int = 1_000_000,
    month9_status: str = "Đã nộp",
) -> dict:
    return {
        "student_id": student_id,
        "full_name": full_name,
        "class_name": class_name,
        "has_sibling": has_sibling,
        "base_fee_cycle": base_fee_cycle,
        "month7_fee": month7_fee,
        "month7_status": month7_status,
        "month8_fee": month8_fee,
        "month8_status": month8_status,
        "month9_deduction": month9_deduction,
        "month9_fee": month9_fee,
        "month9_status": month9_status,
    }


@pytest.fixture()
def five_student_frame() -> pd.DataFrame:
    rows = [
        _make_row("HS001", "Alice", "Kindy A", False, 1_000_000,
                  1_000_000, "Đã nộp", 1_000_000, "Đã nộp", 0, 1_000_000, "Đã nộp"),
        _make_row("HS002", "Bob", "Kid 1A", True, 900_000,
                  900_000, "Đã nộp", 900_000, "Quá hạn (>4 buổi)", 0, 900_000, "Đã nộp"),
        _make_row("HS003", "Charlie", "Kid 1A", False, 1_000_000,
                  875_000, "Quá hạn (>4 buổi)", 1_000_000, "Quá hạn (>4 buổi)",
                  625_000, 375_000, "Chờ xác minh"),
        _make_row("HS004", "Diana", "Teen 1A", False, 1_000_000,
                  0, "Chưa nhập học", 0, "Chưa nhập học", 0, 0, "Chưa nhập học"),
        _make_row("HS005", "Eve", "Teen 1A", True, 900_000,
                  900_000, "Đã nộp", 900_000, "Đã nộp", 125_000, 775_000, "Quá hạn (>4 buổi)"),
    ]
    return pd.DataFrame(rows)


@pytest.fixture()
def all_paid_frame() -> pd.DataFrame:
    rows = [
        _make_row(f"HS{i:03d}", f"Student {i}", "Kindy A")
        for i in range(1, 6)
    ]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# tuition_overview
# ---------------------------------------------------------------------------

class TestTuitionOverview:
    def test_total_students_count(self, five_student_frame: pd.DataFrame) -> None:
        result = tuition_overview(five_student_frame)
        assert result["total_students"] == 5

    def test_sibling_discount_count(self, five_student_frame: pd.DataFrame) -> None:
        result = tuition_overview(five_student_frame)
        assert result["students_with_sibling_discount"] == 2  # HS002, HS005

    def test_total_billed_all_months(self, five_student_frame: pd.DataFrame) -> None:
        result = tuition_overview(five_student_frame)
        expected = (
            five_student_frame["month7_fee"].sum()
            + five_student_frame["month8_fee"].sum()
            + five_student_frame["month9_fee"].sum()
        )
        assert result["total_billed_all_months"] == int(expected)

    def test_overdue_students_count(self, five_student_frame: pd.DataFrame) -> None:
        # HS002(T8), HS003(T7,T8), HS005(T9) → 3 unique students with ≥1 overdue
        result = tuition_overview(five_student_frame)
        assert result["total_overdue_students"] == 3

    def test_pending_students_count(self, five_student_frame: pd.DataFrame) -> None:
        # Only HS003 T9 is pending
        result = tuition_overview(five_student_frame)
        assert result["total_pending_students"] == 1

    def test_monthly_stats_has_three_entries(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = tuition_overview(five_student_frame)
        assert len(result["monthly_stats"]) == 3

    def test_monthly_stats_months_in_order(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = tuition_overview(five_student_frame)
        months = [s["month"] for s in result["monthly_stats"]]
        assert months == ["T7", "T8", "T9"]

    def test_all_paid_gives_collection_rate_one(
        self, all_paid_frame: pd.DataFrame
    ) -> None:
        result = tuition_overview(all_paid_frame)
        assert result["overall_collection_rate"] == 1.0

    def test_missing_column_raises_error(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        broken = five_student_frame.drop(columns=["month7_fee"])
        with pytest.raises(TuitionInputError):
            tuition_overview(broken)


# ---------------------------------------------------------------------------
# tuition_by_class
# ---------------------------------------------------------------------------

class TestTuitionByClass:
    def test_returns_correct_class_count(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = tuition_by_class(five_student_frame)
        # Kindy A, Kid 1A, Teen 1A
        assert result["total_classes"] == 3

    def test_class_student_counts(self, five_student_frame: pd.DataFrame) -> None:
        result = tuition_by_class(five_student_frame)
        by_class = {r["class_name"]: r for r in result["data"]}
        assert by_class["Kid 1A"]["student_count"] == 2
        assert by_class["Kindy A"]["student_count"] == 1

    def test_per_class_month_overdue(self, five_student_frame: pd.DataFrame) -> None:
        result = tuition_by_class(five_student_frame)
        by_class = {r["class_name"]: r for r in result["data"]}
        # Kid 1A: HS002 T8 overdue + HS003 T7, T8 overdue
        assert by_class["Kid 1A"]["T7_overdue"] == 1
        assert by_class["Kid 1A"]["T8_overdue"] == 2

    def test_sorted_by_total_billed_desc(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = tuition_by_class(five_student_frame)
        totals = [r["total_billed"] for r in result["data"]]
        assert totals == sorted(totals, reverse=True)

    def test_sibling_discount_count_per_class(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = tuition_by_class(five_student_frame)
        by_class = {r["class_name"]: r for r in result["data"]}
        assert by_class["Kid 1A"]["sibling_discount_count"] == 1  # HS002


# ---------------------------------------------------------------------------
# debt_breakdown
# ---------------------------------------------------------------------------

class TestDebtBreakdown:
    def test_overdue_alert_count(self, five_student_frame: pd.DataFrame) -> None:
        result = debt_breakdown(five_student_frame)
        # HS002, HS003, HS005 are overdue in at least one month
        assert result["overdue_count"] == 3

    def test_pending_count(self, five_student_frame: pd.DataFrame) -> None:
        result = debt_breakdown(five_student_frame)
        assert result["pending_count"] == 1  # HS003 T9

    def test_total_overdue_amount_positive(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = debt_breakdown(five_student_frame)
        assert result["total_overdue_amount"] > 0

    def test_monthly_overdue_has_three_entries(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = debt_breakdown(five_student_frame)
        assert len(result["monthly_overdue"]) == 3

    def test_monthly_overdue_amounts_non_negative(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = debt_breakdown(five_student_frame)
        for entry in result["monthly_overdue"]:
            assert entry["overdue_amount"] >= 0

    def test_no_overdue_returns_empty_alerts(
        self, all_paid_frame: pd.DataFrame
    ) -> None:
        result = debt_breakdown(all_paid_frame)
        assert result["overdue_alerts"] == []
        assert result["overdue_count"] == 0

    def test_overdue_alert_contains_month_info(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = debt_breakdown(five_student_frame)
        alerts_by_id = {a["student_id"]: a for a in result["overdue_alerts"]}
        hs003 = alerts_by_id["HS003"]
        months = [m["month"] for m in hs003["overdue_months"]]
        assert "T7" in months
        assert "T8" in months


# ---------------------------------------------------------------------------
# monthly_collection_trend
# ---------------------------------------------------------------------------

class TestMonthlyCollectionTrend:
    def test_returns_three_month_entries(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = monthly_collection_trend(five_student_frame)
        assert len(result["data"]) == 3

    def test_months_list_correct(self, five_student_frame: pd.DataFrame) -> None:
        result = monthly_collection_trend(five_student_frame)
        assert result["months"] == ["T7", "T8", "T9"]

    def test_first_month_billed_change_is_none(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = monthly_collection_trend(five_student_frame)
        assert result["data"][0]["billed_change"] is None

    def test_subsequent_months_have_billed_change(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = monthly_collection_trend(five_student_frame)
        for entry in result["data"][1:]:
            assert entry["billed_change"] is not None

    def test_collection_rate_in_range(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = monthly_collection_trend(five_student_frame)
        for entry in result["data"]:
            rate = entry["collection_rate"]
            if rate is not None:
                assert 0.0 <= rate <= 1.0

    def test_all_expected_keys_present(
        self, five_student_frame: pd.DataFrame
    ) -> None:
        result = monthly_collection_trend(five_student_frame)
        expected_keys = {
            "month", "total_billed", "paid_count", "overdue_count",
            "pending_count", "collection_rate", "overdue_amount",
            "billed_change",
        }
        for entry in result["data"]:
            assert expected_keys.issubset(set(entry.keys()))

    def test_billed_change_is_difference(
        self, all_paid_frame: pd.DataFrame
    ) -> None:
        result = monthly_collection_trend(all_paid_frame)
        t7 = result["data"][0]["total_billed"]
        t8 = result["data"][1]["total_billed"]
        assert result["data"][1]["billed_change"] == t8 - t7
