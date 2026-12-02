from __future__ import annotations

import numpy as np
import pandas as pd

from app.services.analytics import AnalyticsInputError, prepare_admission_frame

# Tháng rơi vào Tết Nguyên Đán tại Việt Nam (2020 - 2030)
VIETNAM_TET_MONTHS = frozenset(
    {
        "2020-01",
        "2021-02",
        "2022-02",
        "2023-01",
        "2024-02",
        "2025-01",
        "2026-02",
        "2027-02",
        "2028-01",
        "2029-02",
        "2030-02",
    }
)


def build_monthly_enrollment_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Build a continuous monthly table from raw admission leads.

    Lead/cohort columns use ``created_at``. Actual enrollments use
    ``converted_at`` because that is when enrollment happened.
    """
    data = prepare_admission_frame(frame)
    if data.empty:
        raise AnalyticsInputError("Cannot build monthly data from an empty dataset")

    converted = data["converted_month"].dropna()
    start = min(
        data["created_month"].min(),
        converted.min() if not converted.empty else data["created_month"].min(),
    )
    end = max(
        data["created_month"].max(),
        converted.max() if not converted.empty else data["created_month"].max(),
    )
    index = pd.period_range(start, end, freq="M")

    lead_count = data.groupby("created_month").size().reindex(index, fill_value=0)
    resolved = (
        data.loc[data["status"].isin(["ENROLLED", "LOST"])]
        .groupby("created_month")
        .size()
        .reindex(index, fill_value=0)
    )
    cohort_enrolled = (
        data.loc[data["status"].eq("ENROLLED")]
        .groupby("created_month")
        .size()
        .reindex(index, fill_value=0)
    )
    enrollment_count = (
        data.loc[data["status"].eq("ENROLLED") & data["converted_month"].notna()]
        .groupby("converted_month")
        .size()
        .reindex(index, fill_value=0)
    )
    # Số lead chưa chốt còn mở tại thời điểm cuối mỗi tháng m
    open_pipeline_end = np.array(
        [
            int(
                (
                    (data["created_month"] <= m)
                    & (
                        ~data["status"].isin(["ENROLLED", "LOST"])
                        | (
                            data["status"].eq("ENROLLED")
                            & data["converted_month"].notna()
                            & (data["converted_month"] > m)
                        )
                    )
                ).sum()
            )
            for m in index
        ],
        dtype=int,
    )

    conversion_rate = cohort_enrolled.div(resolved.replace(0, np.nan))
    return pd.DataFrame(
        {
            "month": index.astype(str),
            "lead_count": lead_count.to_numpy(dtype=int),
            "resolved_count": resolved.to_numpy(dtype=int),
            "cohort_enrolled_count": cohort_enrolled.to_numpy(dtype=int),
            "enrollment_count": enrollment_count.to_numpy(dtype=int),
            "open_pipeline_end": open_pipeline_end,
            "conversion_rate": conversion_rate.round(4).to_numpy(),
        }
    )


def normalize_monthly_table(monthly: pd.DataFrame) -> pd.DataFrame:
    required = {"month", "enrollment_count"}
    missing = sorted(required.difference(monthly.columns))
    if missing:
        raise ValueError(f"Missing monthly columns: {', '.join(missing)}")
    if monthly.empty:
        raise ValueError("Monthly dataset is empty")

    data = monthly.copy()
    try:
        data["month_period"] = pd.PeriodIndex(data["month"], freq="M")
    except (TypeError, ValueError) as exc:
        raise ValueError("month must contain valid YYYY-MM values") from exc
    if data["month_period"].duplicated().any():
        raise ValueError("month values must be unique")

    data["enrollment_count"] = pd.to_numeric(
        data["enrollment_count"], errors="coerce"
    )
    if data["enrollment_count"].isna().any():
        raise ValueError("enrollment_count must be numeric")
    if (data["enrollment_count"] < 0).any():
        raise ValueError("enrollment_count must not be negative")

    data = data.sort_values("month_period").set_index("month_period")
    full_index = pd.period_range(data.index.min(), data.index.max(), freq="M")
    data = data.reindex(full_index)
    data["month"] = data.index.astype(str)
    data["enrollment_count"] = data["enrollment_count"].fillna(0).astype(int)
    for column in (
        "lead_count",
        "resolved_count",
        "cohort_enrolled_count",
        "open_pipeline_end",
    ):
        if column in data:
            data[column] = pd.to_numeric(data[column], errors="coerce").fillna(0).astype(int)
    if "conversion_rate" in data:
        data["conversion_rate"] = pd.to_numeric(data["conversion_rate"], errors="coerce")
    return data.reset_index(drop=True)


def create_forecast_features(monthly: pd.DataFrame) -> pd.DataFrame:
    """Create forecast features using only values available before each month."""
    data = normalize_monthly_table(monthly)
    target = data["enrollment_count"].astype(float)
    periods = pd.PeriodIndex(data["month"], freq="M")

    data["lag_1"] = target.shift(1)
    data["lag_2"] = target.shift(2)
    data["lag_3"] = target.shift(3)
    data["rolling_mean_3"] = target.shift(1).rolling(3, min_periods=3).mean()
    data["rolling_mean_6"] = target.shift(1).rolling(6, min_periods=6).mean()
    data["lag_12"] = target.shift(12)
    data["month_sin"] = np.sin(2 * np.pi * periods.month / 12)
    data["month_cos"] = np.cos(2 * np.pi * periods.month / 12)

    # Biến dẫn dắt từ phễu tư vấn (chỉ dùng dữ liệu <= t-1, không rò rỉ tương lai)
    if "lead_count" in data:
        leads = data["lead_count"].astype(float)
        data["lead_count_lag_1"] = leads.shift(1)
        data["lead_rolling_3"] = leads.shift(1).rolling(3, min_periods=3).mean()
    else:
        data["lead_count_lag_1"] = 0.0
        data["lead_rolling_3"] = 0.0

    if "open_pipeline_end" in data:
        data["open_pipeline_leads"] = data["open_pipeline_end"].astype(float).shift(1)
    else:
        data["open_pipeline_leads"] = 0.0

    if "cohort_enrolled_count" in data and "resolved_count" in data:
        roll_ce_3 = data["cohort_enrolled_count"].astype(float).shift(1).rolling(3, min_periods=1).sum()
        roll_res_3 = data["resolved_count"].astype(float).shift(1).rolling(3, min_periods=1).sum()
        data["trailing_conversion_rate_3m"] = (roll_ce_3 / roll_res_3.replace(0, np.nan)).fillna(0.5)
    else:
        data["trailing_conversion_rate_3m"] = 0.5

    # Đặc trưng mùa vụ giáo dục Việt Nam (xác định trước theo lịch tháng dự báo)
    data["is_summer_intake"] = periods.month.isin([5, 6, 7]).astype(float)
    data["is_back_to_school"] = periods.month.isin([8, 9, 10]).astype(float)
    data["is_tet_month"] = data["month"].isin(VIETNAM_TET_MONTHS).astype(float)
    data["is_year_end_dip"] = periods.month.isin([12, 1]).astype(float)

    # Khử nhiễu lệch pha Tết Âm - Dương lịch trên biến trễ cùng kỳ (chỉ dùng <= t-11, tuyệt đối không rò rỉ)
    prev_month_strs = (periods - 1).astype(str)
    data["is_post_tet_rebound"] = pd.Index(prev_month_strs).isin(VIETNAM_TET_MONTHS).astype(float)

    lag_11 = target.shift(11)
    lag_12 = data["lag_12"]
    lag_13 = target.shift(13)
    lag12_month_strs = (periods - 12).astype(str)
    was_lag12_tet = np.asarray(pd.Index(lag12_month_strs).isin(VIETNAM_TET_MONTHS), dtype=bool)
    is_cur_tet = data["is_tet_month"].to_numpy(dtype=float) > 0.5

    tet_adj_lag12 = lag_12.copy()
    # Tháng hiện tại là Tết nhưng t-12 không phải Tết -> lấy tháng Tết năm trước (t-13)
    mask_cur_tet_only = is_cur_tet & (~was_lag12_tet)
    tet_adj_lag12 = np.where(mask_cur_tet_only, np.where(lag_13.notna(), lag_13, lag_12 * 0.55), tet_adj_lag12)
    # Tháng hiện tại không phải Tết nhưng t-12 là Tết -> lấy tháng bình thường liền sau Tết năm trước (t-11)
    mask_lag12_tet_only = (~is_cur_tet) & was_lag12_tet
    tet_adj_lag12 = np.where(mask_lag12_tet_only, lag_11, tet_adj_lag12)
    data["tet_shifted_lag_12"] = pd.Series(tet_adj_lag12, index=data.index, dtype=float)

    # Tương tác phi tuyến phễu mở x tỷ lệ chuyển đổi x hệ số lịch Tết
    tet_pipe_mult = np.where(is_cur_tet, 0.50, 1.0)
    data["expected_pipeline_yield"] = (
        data["open_pipeline_leads"] * data["trailing_conversion_rate_3m"] * tet_pipe_mult
    )
    return data


def build_training_dataset(
    frame: pd.DataFrame, minimum_history_months: int = 12
) -> pd.DataFrame:
    if minimum_history_months < 1:
        raise ValueError("minimum_history_months must be positive")
    features = create_forecast_features(build_monthly_enrollment_table(frame))
    if len(features) <= minimum_history_months:
        raise ValueError(
            f"At least {minimum_history_months + 1} months are required for training"
        )
    return features.iloc[minimum_history_months:].reset_index(drop=True)

