import pandas as pd
import pytest

from training.features import (
    build_monthly_enrollment_table,
    build_training_dataset,
    create_forecast_features,
    normalize_monthly_table,
)


def test_monthly_table_uses_converted_month_for_enrollments(admission_frame) -> None:
    monthly = build_monthly_enrollment_table(admission_frame).set_index("month")
    assert monthly.loc["2026-01", "lead_count"] == 2
    assert monthly.loc["2026-01", "enrollment_count"] == 0
    assert monthly.loc["2026-02", "enrollment_count"] == 1
    assert monthly.loc["2026-03", "enrollment_count"] == 1


def test_normalize_monthly_table_fills_missing_months_with_zero() -> None:
    monthly = pd.DataFrame(
        {"month": ["2026-01", "2026-03"], "enrollment_count": [2, 4]}
    )
    result = normalize_monthly_table(monthly)
    assert result["month"].tolist() == ["2026-01", "2026-02", "2026-03"]
    assert result["enrollment_count"].tolist() == [2, 0, 4]


def test_lag_and_rolling_features_use_only_previous_months() -> None:
    monthly = pd.DataFrame(
        {
            "month": pd.period_range("2025-01", periods=13, freq="M").astype(str),
            "enrollment_count": list(range(1, 14)),
        }
    )
    features = create_forecast_features(monthly)
    row = features.loc[features["month"].eq("2026-01")].iloc[0]
    assert row["lag_1"] == 12
    assert row["lag_2"] == 11
    assert row["lag_3"] == 10
    assert row["rolling_mean_3"] == 11
    assert row["rolling_mean_6"] == 9.5
    assert row["lag_12"] == 1


def test_future_target_change_does_not_change_earlier_features() -> None:
    monthly = pd.DataFrame(
        {
            "month": pd.period_range("2025-01", periods=15, freq="M").astype(str),
            "enrollment_count": list(range(15)),
        }
    )
    original = create_forecast_features(monthly)
    changed = monthly.copy()
    changed.loc[14, "enrollment_count"] = 999
    rebuilt = create_forecast_features(changed)
    feature_columns = [
        "lag_1",
        "lag_2",
        "lag_3",
        "rolling_mean_3",
        "rolling_mean_6",
        "lag_12",
        "month_sin",
        "month_cos",
    ]
    pd.testing.assert_frame_equal(
        original.loc[:14, feature_columns], rebuilt.loc[:14, feature_columns]
    )


@pytest.mark.parametrize(
    ("monthly", "message"),
    [
        (pd.DataFrame(columns=["month", "enrollment_count"]), "empty"),
        (
            pd.DataFrame(
                {"month": ["2026-01", "2026-01"], "enrollment_count": [1, 2]}
            ),
            "unique",
        ),
        (
            pd.DataFrame({"month": ["bad"], "enrollment_count": [1]}),
            "YYYY-MM",
        ),
        (
            pd.DataFrame({"month": ["2026-01"], "enrollment_count": [-1]}),
            "negative",
        ),
    ],
)
def test_invalid_monthly_data_is_rejected(monthly, message) -> None:
    with pytest.raises(ValueError, match=message):
        normalize_monthly_table(monthly)


def test_training_dataset_requires_sufficient_history(admission_frame) -> None:
    with pytest.raises(ValueError, match="months are required"):
        build_training_dataset(admission_frame, minimum_history_months=12)


def test_monthly_builder_rejects_empty_admission_data() -> None:
    empty = pd.DataFrame(
        columns=[
            "id",
            "source",
            "interested_level_id",
            "status",
            "created_at",
            "converted_at",
        ]
    )
    with pytest.raises(ValueError, match="empty"):
        build_monthly_enrollment_table(empty)


def test_normalize_rejects_missing_and_non_numeric_targets() -> None:
    with pytest.raises(ValueError, match="Missing monthly columns"):
        normalize_monthly_table(pd.DataFrame({"month": ["2026-01"]}))
    with pytest.raises(ValueError, match="numeric"):
        normalize_monthly_table(
            pd.DataFrame({"month": ["2026-01"], "enrollment_count": ["many"]})
        )


def test_training_dataset_rejects_invalid_minimum_history(admission_frame) -> None:
    with pytest.raises(ValueError, match="positive"):
        build_training_dataset(admission_frame, minimum_history_months=0)


def test_training_dataset_succeeds_with_enough_history() -> None:
    rows = []
    for index, month in enumerate(pd.period_range("2025-01", periods=14, freq="M"), 1):
        rows.append(
            {
                "id": index,
                "source": "FACEBOOK",
                "interested_level_id": 1,
                "status": "ENROLLED",
                "created_at": month.start_time,
                "converted_at": month.start_time,
            }
        )
    result = build_training_dataset(pd.DataFrame(rows), minimum_history_months=12)
    assert len(result) == 2
    assert result.iloc[0]["lag_12"] == 1

