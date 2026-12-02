import pandas as pd
import pytest

from app.services.analytics import (
    AnalyticsInputError,
    enrollment_by_level,
    enrollment_by_source,
    enrollment_overview,
    enrollment_trends,
    prepare_admission_frame,
    resolve_period,
)


def test_overview_excludes_unresolved_from_denominator(admission_frame) -> None:
    result = enrollment_overview(admission_frame, "2026-01", "2026-03")
    assert result["total_leads"] == 5
    assert result["resolved_leads"] == 3
    assert result["unresolved_leads"] == 2
    assert result["enrolled"] == 2
    assert result["lost"] == 1
    assert result["conversion_rate"] == 0.6667


def test_overview_filters_by_created_month(admission_frame) -> None:
    result = enrollment_overview(admission_frame, "2026-02", "2026-02")
    assert result["total_leads"] == 1
    assert result["lost"] == 1
    assert result["conversion_rate"] == 0.0


def test_overview_returns_none_rate_without_resolved_leads(admission_frame) -> None:
    result = enrollment_overview(admission_frame, "2026-03", "2026-03")
    unresolved_only = admission_frame.loc[admission_frame["id"].eq(5)]
    result = enrollment_overview(unresolved_only, "2026-03", "2026-03")
    assert result["resolved_leads"] == 0
    assert result["conversion_rate"] is None


def test_trends_distinguish_created_cohort_and_actual_conversion_month(
    admission_frame,
) -> None:
    result = enrollment_trends(admission_frame, "2026-01", "2026-03")
    january, february, march = result["data"]
    assert january == {
        "month": "2026-01",
        "lead_count": 2,
        "resolved_count": 1,
        "cohort_enrolled_count": 1,
        "enrollment_count": 0,
        "conversion_rate": 1.0,
        "enrollment_change": None,
    }
    assert february["lead_count"] == 1
    assert february["cohort_enrolled_count"] == 0
    assert february["enrollment_count"] == 1
    assert february["enrollment_change"] == 1
    assert march["enrollment_change"] == 0


def test_trends_fill_months_without_data(admission_frame) -> None:
    sparse = admission_frame.loc[admission_frame["id"].isin([1, 4])]
    result = enrollment_trends(sparse, "2026-01", "2026-03")
    assert [row["month"] for row in result["data"]] == [
        "2026-01",
        "2026-02",
        "2026-03",
    ]
    assert result["data"][1]["lead_count"] == 0


def test_source_analysis_handles_unresolved_group(admission_frame) -> None:
    result = enrollment_by_source(admission_frame, "2026-01", "2026-03")
    by_source = {row["source"]: row for row in result["data"]}
    assert by_source["REFERRAL"]["conversion_rate"] == 1.0
    assert by_source["FACEBOOK"]["conversion_rate"] == 0.0
    assert by_source["ZALO"]["conversion_rate"] is None


def test_level_analysis_adds_level_names(admission_frame, levels_frame) -> None:
    result = enrollment_by_level(
        admission_frame, levels_frame, "2026-01", "2026-03"
    )
    by_id = {row["level_id"]: row for row in result["data"]}
    assert by_id[2]["level_name"] == "KID 1"
    assert by_id[2]["enrolled"] == 2


@pytest.mark.parametrize("value", ["2026", "2026-13", "26-01", "2026-1"])
def test_invalid_month_format_is_rejected(admission_frame, value) -> None:
    with pytest.raises(AnalyticsInputError, match="YYYY-MM"):
        enrollment_overview(admission_frame, value, "2026-03")


def test_reversed_period_is_rejected(admission_frame) -> None:
    with pytest.raises(AnalyticsInputError, match="must not be after"):
        enrollment_overview(admission_frame, "2026-03", "2026-01")


def test_default_period_uses_requested_number_of_months(admission_frame) -> None:
    prepared = prepare_admission_frame(admission_frame)
    period = resolve_period(prepared, months=2)
    assert str(period.start) == "2026-02"
    assert str(period.end) == "2026-03"


def test_empty_data_requires_explicit_period() -> None:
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
    with pytest.raises(AnalyticsInputError, match="required"):
        enrollment_overview(empty)
    result = enrollment_overview(empty, "2026-01", "2026-02")
    assert result["total_leads"] == 0
    assert result["conversion_rate"] is None


def test_missing_required_analytics_column_is_rejected(admission_frame) -> None:
    with pytest.raises(AnalyticsInputError, match="Missing columns"):
        prepare_admission_frame(admission_frame.drop(columns=["source"]))


@pytest.mark.parametrize("months", [0, 121])
def test_invalid_month_window_is_rejected(admission_frame, months) -> None:
    prepared = prepare_admission_frame(admission_frame)
    with pytest.raises(AnalyticsInputError, match="between 1 and 120"):
        resolve_period(prepared, months=months)

