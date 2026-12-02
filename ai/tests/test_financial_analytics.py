"""Tests for app/services/financial_analytics.py — AI03 analytics layer.

All tests use synthetic fixtures so they run without the Excel file.
"""
from __future__ import annotations

import pytest
import pandas as pd

from app.services.financial_analytics import (
    cost_breakdown,
    debt_summary,
    financial_overview,
    monthly_trend,
    revenue_vs_expense_trend,
)
from app.services.financial_engine import FinancialInputError


# ---------------------------------------------------------------------------
# Shared synthetic fixture (13 months mirrors real data shape)
# ---------------------------------------------------------------------------


@pytest.fixture()
def synthetic_df() -> pd.DataFrame:
    """Synthetic 4-month DataFrame with realistic NEKO Edu values."""
    return pd.DataFrame(
        {
            "thang_nam": ["09/2025", "10/2025", "11/2025", "12/2025"],
            "so_hs_dang_hoc": [108, 118, 128, 142],
            "hoc_phi_phai_thu": [104_375_000, 114_525_000, 123_925_000, 137_475_000],
            "thuc_thu_hoc_phi": [100_575_000, 109_825_000, 119_025_000, 130_675_000],
            "cong_no_cho_xac_minh": [3_800_000, 4_700_000, 4_900_000, 6_800_000],
            "thue_mat_bang": [20_000_000] * 4,
            "don_ve_sinh": [3_200_000] * 4,
            "luong_co_ban_gv_vn": [39_000_000] * 4,
            "thuong_hd_gv_vn": [1_500_000, 1_500_000, 1_700_000, 1_900_000],
            "so_gio_gv_nn": [28.5, 29.5, 30.0, 30.5],
            "luong_gv_nuoc_ngoai": [11_400_000, 11_800_000, 12_000_000, 12_200_000],
            "so_gio_ta": [171.5, 174.5, 178.0, 181.5],
            "luong_tro_giang_ta": [6_860_000, 6_980_000, 7_120_000, 7_260_000],
            "dien_nuoc_internet": [3_842_650, 3_518_420, 3_276_840, 3_194_280],
            "do_van_phong_in_an": [3_145_200, 2_876_500, 3_084_300, 2_912_400],
            "bao_tri_sua_chua": [1_145_500, 0, 865_000, 0],
            "marketing_su_kien": [4_582_400, 2_134_680, 2_486_250, 2_845_850],
            "tong_chi_phi": [94_675_750, 91_009_600, 92_732_390, 92_512_530],
            "chenh_lech_thu_chi": [5_899_250, 18_815_400, 26_292_610, 38_162_470],
            "ty_le_chi_thu_pct": [94.13, 82.87, 77.91, 70.80],
            "trang_thai_ai": ["CẢNH BÁO (≥ 80%)"] * 2 + ["Chú ý (70–79%)"] * 2,
        }
    )


@pytest.fixture()
def empty_df() -> pd.DataFrame:
    return pd.DataFrame()


# ---------------------------------------------------------------------------
# financial_overview
# ---------------------------------------------------------------------------


class TestFinancialOverview:
    def test_returns_dict(self, synthetic_df: pd.DataFrame) -> None:
        result = financial_overview(synthetic_df)
        assert isinstance(result, dict)

    def test_months_key(self, synthetic_df: pd.DataFrame) -> None:
        result = financial_overview(synthetic_df)
        assert result["months"] == 4

    def test_total_revenue(self, synthetic_df: pd.DataFrame) -> None:
        result = financial_overview(synthetic_df)
        expected = sum([100_575_000, 109_825_000, 119_025_000, 130_675_000])
        assert result["total_revenue_vnd"] == expected

    def test_total_expense(self, synthetic_df: pd.DataFrame) -> None:
        result = financial_overview(synthetic_df)
        expected = sum([94_675_750, 91_009_600, 92_732_390, 92_512_530])
        assert result["total_expense_vnd"] == expected

    def test_surplus_sign(self, synthetic_df: pd.DataFrame) -> None:
        result = financial_overview(synthetic_df)
        assert result["total_surplus_vnd"] > 0  # Revenue > Expense in fixture

    def test_data_period_keys(self, synthetic_df: pd.DataFrame) -> None:
        result = financial_overview(synthetic_df)
        assert "from" in result["data_period"]
        assert "to" in result["data_period"]

    def test_avg_risk_ratio_pct_is_float(self, synthetic_df: pd.DataFrame) -> None:
        result = financial_overview(synthetic_df)
        assert isinstance(result["avg_risk_ratio_pct"], float)

    def test_red_plus_yellow_plus_green_equals_months(self, synthetic_df: pd.DataFrame) -> None:
        result = financial_overview(synthetic_df)
        total = result["red_months"] + result["yellow_months"] + result["green_months"]
        assert total == result["months"]

    def test_avg_students(self, synthetic_df: pd.DataFrame) -> None:
        result = financial_overview(synthetic_df)
        expected = (108 + 118 + 128 + 142) / 4
        assert result["avg_students"] == pytest.approx(expected, rel=0.001)

    def test_empty_df_raises(self, empty_df: pd.DataFrame) -> None:
        with pytest.raises(FinancialInputError):
            financial_overview(empty_df)


# ---------------------------------------------------------------------------
# monthly_trend
# ---------------------------------------------------------------------------


class TestMonthlyTrend:
    def test_returns_dict_with_data_key(self, synthetic_df: pd.DataFrame) -> None:
        result = monthly_trend(synthetic_df)
        assert "data" in result

    def test_data_length_equals_months(self, synthetic_df: pd.DataFrame) -> None:
        result = monthly_trend(synthetic_df)
        assert len(result["data"]) == 4

    def test_first_row_month(self, synthetic_df: pd.DataFrame) -> None:
        result = monthly_trend(synthetic_df)
        assert result["data"][0]["month"] == "09/2025"

    def test_row_has_required_keys(self, synthetic_df: pd.DataFrame) -> None:
        result = monthly_trend(synthetic_df)
        required = {
            "month", "students", "revenue_vnd", "expense_vnd",
            "surplus_vnd", "risk_ratio", "risk_label",
        }
        for row in result["data"]:
            assert required.issubset(set(row.keys()))

    def test_first_month_ratio_change_is_none(self, synthetic_df: pd.DataFrame) -> None:
        result = monthly_trend(synthetic_df)
        assert result["data"][0]["risk_ratio_change"] is None

    def test_subsequent_months_have_ratio_change(self, synthetic_df: pd.DataFrame) -> None:
        result = monthly_trend(synthetic_df)
        assert result["data"][1]["risk_ratio_change"] is not None

    def test_surplus_values(self, synthetic_df: pd.DataFrame) -> None:
        result = monthly_trend(synthetic_df)
        row = result["data"][0]
        expected = row["revenue_vnd"] - row["expense_vnd"]
        assert row["surplus_vnd"] == pytest.approx(expected)

    def test_empty_raises(self, empty_df: pd.DataFrame) -> None:
        with pytest.raises(FinancialInputError):
            monthly_trend(empty_df)


# ---------------------------------------------------------------------------
# cost_breakdown
# ---------------------------------------------------------------------------


class TestCostBreakdown:
    def test_returns_dict(self, synthetic_df: pd.DataFrame) -> None:
        result = cost_breakdown(synthetic_df)
        assert isinstance(result, dict)

    def test_has_required_top_level_keys(self, synthetic_df: pd.DataFrame) -> None:
        result = cost_breakdown(synthetic_df)
        assert "total_fixed_costs_vnd" in result
        assert "total_variable_costs_vnd" in result
        assert "categories" in result

    def test_categories_is_list(self, synthetic_df: pd.DataFrame) -> None:
        result = cost_breakdown(synthetic_df)
        assert isinstance(result["categories"], list)

    def test_category_has_type_field(self, synthetic_df: pd.DataFrame) -> None:
        result = cost_breakdown(synthetic_df)
        for cat in result["categories"]:
            assert cat["type"] in {"fixed", "variable"}

    def test_fixed_pct_plus_variable_pct_approx_100(self, synthetic_df: pd.DataFrame) -> None:
        result = cost_breakdown(synthetic_df)
        if result["fixed_pct"] is not None and result["variable_pct"] is not None:
            assert result["fixed_pct"] + result["variable_pct"] == pytest.approx(100.0, abs=0.1)

    def test_fixed_costs_correct_value(self, synthetic_df: pd.DataFrame) -> None:
        result = cost_breakdown(synthetic_df)
        # 4 months × (20M + 3.2M + 39M) = 4 × 62.2M
        expected_fixed = 4 * (20_000_000 + 3_200_000 + 39_000_000)
        assert result["total_fixed_costs_vnd"] == pytest.approx(expected_fixed)

    def test_categories_sorted_by_total_desc(self, synthetic_df: pd.DataFrame) -> None:
        result = cost_breakdown(synthetic_df)
        totals = [c["total_vnd"] for c in result["categories"]]
        assert totals == sorted(totals, reverse=True)

    def test_empty_raises(self, empty_df: pd.DataFrame) -> None:
        with pytest.raises(FinancialInputError):
            cost_breakdown(empty_df)


# ---------------------------------------------------------------------------
# revenue_vs_expense_trend
# ---------------------------------------------------------------------------


class TestRevenueVsExpenseTrend:
    def test_returns_dict(self, synthetic_df: pd.DataFrame) -> None:
        result = revenue_vs_expense_trend(synthetic_df)
        assert isinstance(result, dict)

    def test_data_length(self, synthetic_df: pd.DataFrame) -> None:
        result = revenue_vs_expense_trend(synthetic_df)
        assert len(result["data"]) == 4

    def test_direction_surplus(self, synthetic_df: pd.DataFrame) -> None:
        result = revenue_vs_expense_trend(synthetic_df)
        # All rows in fixture have revenue > expense → surplus
        for row in result["data"]:
            assert row["direction"] == "surplus"

    def test_direction_deficit(self) -> None:
        df = pd.DataFrame(
            {
                "thang_nam": ["01/2026"],
                "hoc_phi_phai_thu": [100_000_000],
                "thuc_thu_hoc_phi": [80_000_000],
                "tong_chi_phi": [90_000_000],  # expense > revenue → deficit
                "cong_no_cho_xac_minh": [0],
            }
        )
        result = revenue_vs_expense_trend(df)
        assert result["data"][0]["direction"] == "deficit"

    def test_row_keys(self, synthetic_df: pd.DataFrame) -> None:
        result = revenue_vs_expense_trend(synthetic_df)
        for row in result["data"]:
            assert "month" in row
            assert "actual_revenue_vnd" in row
            assert "total_expense_vnd" in row
            assert "surplus_vnd" in row
            assert "direction" in row

    def test_empty_raises(self, empty_df: pd.DataFrame) -> None:
        with pytest.raises(FinancialInputError):
            revenue_vs_expense_trend(empty_df)


# ---------------------------------------------------------------------------
# debt_summary
# ---------------------------------------------------------------------------


class TestDebtSummary:
    def test_returns_dict(self, synthetic_df: pd.DataFrame) -> None:
        result = debt_summary(synthetic_df)
        assert isinstance(result, dict)

    def test_total_debt(self, synthetic_df: pd.DataFrame) -> None:
        result = debt_summary(synthetic_df)
        expected = 3_800_000 + 4_700_000 + 4_900_000 + 6_800_000
        assert result["total_debt_vnd"] == expected

    def test_max_debt_month_is_correct(self, synthetic_df: pd.DataFrame) -> None:
        result = debt_summary(synthetic_df)
        # Dec has highest debt (6,800,000)
        assert result["max_debt_month"] == "12/2025"
        assert result["max_debt_vnd"] == 6_800_000

    def test_months_list_length(self, synthetic_df: pd.DataFrame) -> None:
        result = debt_summary(synthetic_df)
        assert len(result["months"]) == 4

    def test_avg_debt(self, synthetic_df: pd.DataFrame) -> None:
        result = debt_summary(synthetic_df)
        expected = (3_800_000 + 4_700_000 + 4_900_000 + 6_800_000) / 4
        assert result["avg_debt_per_month_vnd"] == pytest.approx(expected)

    def test_empty_raises(self, empty_df: pd.DataFrame) -> None:
        with pytest.raises(FinancialInputError):
            debt_summary(empty_df)

    def test_missing_debt_column_raises(self) -> None:
        df = pd.DataFrame({"thang_nam": ["01/2026"], "thuc_thu_hoc_phi": [100_000]})
        with pytest.raises(FinancialInputError):
            debt_summary(df)
