# filepath: training/financial_features.py
"""Feature extraction and time series lag builder for AI03 - Cashflow & Revenue Forecasting.

CRITICAL: All features must strictly use data from previous cycles (<= t-1) or deterministic calendar
attributes of period t to eliminate data leakage.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MONTH_COLUMN = "period_month"
TARGET_COLUMN = "actual_revenue"

VIETNAM_TET_MONTHS = frozenset(
    {
        "2020-01", "2021-02", "2022-02", "2023-01", "2024-02",
        "2025-01", "2026-02", "2027-02", "2028-01", "2029-02", "2030-02",
    }
)

# Backward-compatible 7-feature core list (works on short >=4 month fixtures in unit tests)
FINANCIAL_FEATURES = [
    "lag_1_revenue",
    "lag_2_revenue",
    "rolling_3_revenue",
    "lag_1_expense",
    "rolling_3_expense",
    "lag_1_student_count",
    "lag_1_arpu",
]

# Full 14-feature seasonal + operational lagged feature set for 48-month multi-year training
FEATURE_COLUMNS = (
    "lag_1_revenue",
    "lag_2_revenue",
    "lag_3_revenue",
    "lag_12_revenue",
    "rolling_3_revenue",
    "rolling_6_revenue",
    "lag_1_expense",
    "rolling_3_expense",
    "lag_1_student_count",
    "lag_1_arpu",
    "month_sin",
    "month_cos",
    "is_tet_month",
    "is_summer_peak",
    "tet_shifted_lag_12_revenue",
    "is_post_tet_month",
)


def normalize_financial_table(monthly: pd.DataFrame) -> pd.DataFrame:
    """Validate, filter summary rows, and chronologically sort monthly financial data."""
    if monthly is None or monthly.empty:
        raise ValueError("Financial dataset must not be empty")

    df = monthly.copy()
    period_col = (
        "period_month"
        if "period_month" in df.columns
        else ("period_str" if "period_str" in df.columns else df.columns[0])
    )
    df = df[
        ~df[period_col]
        .astype(str)
        .str.contains(r"(?i)(?:tổng cộng|total|sum|trung bình)", regex=True)
    ].copy()

    def _norm_period(val: str) -> str:
        s = str(val).strip()
        if "/" in s:
            parts = s.split("/", 1)
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                return f"{int(parts[1]):04d}-{int(parts[0]):02d}"
        return s

    df[MONTH_COLUMN] = df[period_col].apply(_norm_period)
    df["period_idx"] = pd.PeriodIndex(df[MONTH_COLUMN], freq="M")
    df = df.sort_values("period_idx").drop(columns=["period_idx"]).reset_index(drop=True)

    if "actual_revenue" not in df.columns and "total_revenue" in df.columns:
        df["actual_revenue"] = pd.to_numeric(df["total_revenue"], errors="coerce")
    else:
        df["actual_revenue"] = pd.to_numeric(df["actual_revenue"], errors="coerce")

    if "total_expenses" not in df.columns and "total_expense" in df.columns:
        df["total_expenses"] = pd.to_numeric(df["total_expense"], errors="coerce").fillna(0.0)
    elif "total_expenses" in df.columns:
        df["total_expenses"] = pd.to_numeric(df["total_expenses"], errors="coerce").fillna(0.0)
    else:
        df["total_expenses"] = 0.0

    if "student_count" in df.columns:
        df["student_count"] = pd.to_numeric(df["student_count"], errors="coerce").fillna(0.0)
    else:
        df["student_count"] = (df["actual_revenue"] / 950_000.0).round()

    if "debt_amount" in df.columns:
        df["debt_amount"] = pd.to_numeric(df["debt_amount"], errors="coerce").fillna(0.0)
    else:
        df["debt_amount"] = 0.0

    if "marketing_cost" not in df.columns and "cost_marketing" in df.columns:
        df["marketing_cost"] = pd.to_numeric(df["cost_marketing"], errors="coerce").fillna(0.0)
    elif "marketing_cost" in df.columns:
        df["marketing_cost"] = pd.to_numeric(df["marketing_cost"], errors="coerce").fillna(0.0)
    else:
        df["marketing_cost"] = 0.0

    return df


def create_financial_features(monthly: pd.DataFrame) -> pd.DataFrame:
    """Create strictly lagged (<= t-1) + deterministic calendar features for AI03."""
    data = normalize_financial_table(monthly)
    revenue = data["actual_revenue"].astype(float)
    expenses = data["total_expenses"].astype(float)
    students = data["student_count"].astype(float)
    periods = pd.PeriodIndex(data[MONTH_COLUMN], freq="M")

    data["lag_1_revenue"] = revenue.shift(1)
    data["lag_2_revenue"] = revenue.shift(2)
    data["lag_3_revenue"] = revenue.shift(3)
    data["lag_12_revenue"] = revenue.shift(12)
    data["rolling_3_revenue"] = revenue.shift(1).rolling(3, min_periods=3).mean()
    data["rolling_6_revenue"] = revenue.shift(1).rolling(6, min_periods=6).mean()

    data["lag_1_expense"] = expenses.shift(1)
    data["rolling_3_expense"] = expenses.shift(1).rolling(3, min_periods=3).mean()

    data["lag_1_student_count"] = students.shift(1)
    data["lag_1_arpu"] = data["lag_1_revenue"] / data["lag_1_student_count"].replace(0, 1)

    data["month_sin"] = np.sin(2 * np.pi * periods.month / 12.0)
    data["month_cos"] = np.cos(2 * np.pi * periods.month / 12.0)
    data["is_tet_month"] = data[MONTH_COLUMN].isin(VIETNAM_TET_MONTHS).astype(float)
    data["is_summer_peak"] = periods.month.isin([6, 7, 8]).astype(float)

    # Khử nhiễu lệch pha Tết Âm - Dương lịch trên biến trễ doanh thu 12 tháng (chỉ dùng <= t-11)
    prev_m_strs = (periods - 1).astype(str)
    data["is_post_tet_month"] = pd.Index(prev_m_strs).isin(VIETNAM_TET_MONTHS).astype(float)
    rev_lag11 = revenue.shift(11)
    rev_lag12 = data["lag_12_revenue"]
    rev_lag13 = revenue.shift(13)
    was_fin_lag12_tet = np.asarray(pd.Index((periods - 12).astype(str)).isin(VIETNAM_TET_MONTHS), dtype=bool)
    is_fin_cur_tet = data["is_tet_month"].to_numpy(dtype=float) > 0.5
    tet_adj_rev12 = np.where(
        is_fin_cur_tet & (~was_fin_lag12_tet),
        np.where(rev_lag13.notna(), rev_lag13, rev_lag12 * 0.84),
        np.where((~is_fin_cur_tet) & was_fin_lag12_tet, rev_lag11, rev_lag12),
    )
    data["tet_shifted_lag_12_revenue"] = pd.Series(tet_adj_rev12, index=data.index, dtype=float)

    # Operational Driver features (strictly <= t-1 + calendar session factor)
    expected_rev = revenue + data["debt_amount"].astype(float)
    collect_rate = (revenue / expected_rev.replace(0, np.nan)).fillna(0.94)
    fee_per_hs = expected_rev / students.replace(0, 1)
    student_growth = students.diff(1)

    data["avg_growth_3m_lag"] = student_growth.shift(1).rolling(3, min_periods=1).mean().fillna(0.0)
    data["lag_1_fee_per_hs"] = fee_per_hs.shift(1)
    data["roll_3_collect_rate"] = collect_rate.shift(1).rolling(3, min_periods=1).mean().fillna(0.94)

    cal_factor = np.where(
        data["is_tet_month"] > 0.5,
        0.84,
        np.where(periods.month.isin([6, 7]), 1.08, np.where(periods.month == 12, 0.94, 1.0)),
    )
    data["calendar_session_factor"] = cal_factor
    data["driver_pred"] = (
        (data["lag_1_student_count"] + data["avg_growth_3m_lag"])
        * data["lag_1_fee_per_hs"]
        * data["roll_3_collect_rate"]
        * data["calendar_session_factor"]
    )
    data["fee_per_hs_actual"] = fee_per_hs
    data["collect_rate_actual"] = collect_rate
    return data


def build_time_features(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, list[str]]:
    """Build out-of-sample 7-feature time series lag table (backward compatible with unit tests)."""
    feat_df = create_financial_features(df)
    features = list(FINANCIAL_FEATURES)
    clean_df = feat_df.dropna(subset=features).copy()
    X = clean_df[features].astype(float)
    y = clean_df[TARGET_COLUMN].astype(float)
    return X, y, features
