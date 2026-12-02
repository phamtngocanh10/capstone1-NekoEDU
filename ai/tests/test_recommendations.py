from datetime import date

import pandas as pd
import pytest

from app.services.analytics import (
    AnalysisPeriod,
    AnalyticsInputError,
    prepare_admission_frame,
)
from app.services.recommendations import (
    DEFAULT_THRESHOLDS,
    RULE_FORECAST_CHANGE,
    RULE_LEVEL_DEMAND,
    RULE_SOURCE_PRIORITY,
    RecommendationInputError,
    RecommendationThresholds,
    build_recommendations,
    forecast_change_rule,
    forecast_context_from_artifact,
    level_demand_rule,
    source_priority_rule,
    wilson_lower_bound,
)


# --------------------------------------------------------------------------- #
# Builders
# --------------------------------------------------------------------------- #
class Ids:
    value = 0

    @classmethod
    def next(cls) -> int:
        cls.value += 1
        return cls.value


def leads(source="FACEBOOK", level=1, status="NEW", month="2026-01", n=1) -> list[dict]:
    rows = []
    for _ in range(n):
        rows.append(
            {
                "id": Ids.next(),
                "source": source,
                "interested_level_id": level,
                "placement_score": None,
                "status": status,
                "consultant_user_id": 1,
                "child_dob": "2016-01-01",
                "created_at": f"{month}-15T09:00:00+07:00",
                "converted_at": f"{month}-20" if status == "ENROLLED" else None,
            }
        )
    return rows


def frame(*groups: list[dict]) -> pd.DataFrame:
    rows = [row for group in groups for row in group]
    return pd.DataFrame(
        rows,
        columns=[
            "id", "source", "interested_level_id", "placement_score", "status",
            "consultant_user_id", "child_dob", "created_at", "converted_at",
        ],
    )


def resolved(source: str, enrolled: int, lost: int, month="2026-01", level=1):
    return leads(source, level, "ENROLLED", month, enrolled) + leads(
        source, level, "LOST", month, lost
    )


LEVELS = pd.DataFrame([{"id": 1, "name": "KINDY"}, {"id": 2, "name": "KID 1"}])
PERIOD = AnalysisPeriod(pd.Period("2026-01", "M"), pd.Period("2026-06", "M"))


def cohort_of(*groups) -> pd.DataFrame:
    return prepare_admission_frame(frame(*groups))


def history(values: list[int], start="2025-01") -> list[dict]:
    months = pd.period_range(start, periods=len(values), freq="M").astype(str)
    return [{"month": m, "enrollment_count": v} for m, v in zip(months, values)]


def forecast_input(
    values, predicted, mae=1.0, month=None, strategy="baseline:rolling_6_month",
    start=None,
):
    # By default the history ends 2026-06, one month before AS_OF.
    default_start = str(pd.Period("2026-06", "M") - (len(values) - 1))
    hist = history(values, start or default_start)
    return {
        "month": month or str(pd.Period(hist[-1]["month"], "M") + 1),
        "predicted_enrollments": predicted,
        "strategy": strategy,
        "mae": mae,
        "history": hist,
    }


AS_OF = date(2026, 7, 10)


# --------------------------------------------------------------------------- #
# Wilson interval
# --------------------------------------------------------------------------- #
def test_wilson_known_values() -> None:
    assert wilson_lower_bound(0, 0) == 0.0
    assert wilson_lower_bound(10, 10) == pytest.approx(0.7225, abs=1e-3)
    assert wilson_lower_bound(5, 10) == pytest.approx(0.2366, abs=1e-3)
    assert wilson_lower_bound(0, 10) == 0.0


def test_wilson_grows_with_sample_size_and_stays_below_rate() -> None:
    small, large = wilson_lower_bound(8, 10), wilson_lower_bound(80, 100)
    assert small < large < 0.8
    assert 0.0 <= wilson_lower_bound(3, 7) <= 3 / 7


@pytest.mark.parametrize(("successes", "total"), [(-1, 5), (6, 5)])
def test_wilson_rejects_impossible_counts(successes, total) -> None:
    with pytest.raises(ValueError):
        wilson_lower_bound(successes, total)


# --------------------------------------------------------------------------- #
# Rule 1: source priority
# --------------------------------------------------------------------------- #
def test_source_rule_recommends_clearly_better_source_with_evidence() -> None:
    cohort = cohort_of(resolved("REFERRAL", 18, 2), resolved("FACEBOOK", 6, 14))
    items, status = source_priority_rule(cohort, PERIOD)
    assert status == {
        "rule": RULE_SOURCE_PRIORITY, "status": "evaluated",
        "reason": None, "recommendations": 1,
    }
    item = items[0]
    assert item["id"] == "source_priority:REFERRAL"
    assert item["type"] == "SOURCE_PRIORITY"
    assert item["period"] == {"from": "2026-01", "to": "2026-06"}
    evidence = item["evidence"]
    assert evidence["resolved_leads"] == 20
    assert evidence["enrolled"] == 18
    assert evidence["conversion_rate"] == 0.9
    assert evidence["other_sources_resolved"] == 20
    assert evidence["other_sources_enrolled"] == 6
    assert evidence["other_sources_conversion_rate"] == 0.3
    assert evidence["lift"] == 0.6
    assert evidence["conversion_rate_lower_95"] > evidence["other_sources_conversion_rate"]
    assert "REFERRAL" in item["message"] and "18/20" in item["message"]


def test_source_rule_ignores_sources_below_minimum_resolved() -> None:
    cohort = cohort_of(
        resolved("REFERRAL", 9, 0), resolved("FACEBOOK", 5, 15), resolved("ZALO", 5, 15)
    )
    items, status = source_priority_rule(cohort, PERIOD)
    assert items == []  # REFERRAL has only 9 resolved leads
    assert status["status"] == "evaluated"  # FACEBOOK/ZALO are eligible, just not better


def test_source_rule_requires_minimum_at_exact_boundary() -> None:
    cohort = cohort_of(resolved("REFERRAL", 10, 0), resolved("FACEBOOK", 5, 15))
    items, _ = source_priority_rule(cohort, PERIOD)
    assert [i["evidence"]["source"] for i in items] == ["REFERRAL"]


def test_source_rule_rejects_small_lift() -> None:
    cohort = cohort_of(resolved("REFERRAL", 12, 8), resolved("FACEBOOK", 11, 9))
    items, status = source_priority_rule(cohort, PERIOD)
    assert items == [] and status["status"] == "evaluated"


def test_source_rule_rejects_lift_not_statistically_clear() -> None:
    # 7/10 vs 12/30: lift 0.30 but the Wilson lower bound (~0.40) is not above 0.40.
    cohort = cohort_of(resolved("REFERRAL", 7, 3), resolved("FACEBOOK", 12, 18))
    items, _ = source_priority_rule(cohort, PERIOD)
    assert items == []


def test_source_rule_requires_enough_resolved_in_other_sources() -> None:
    cohort = cohort_of(resolved("REFERRAL", 20, 0), resolved("FACEBOOK", 2, 3))
    items, status = source_priority_rule(cohort, PERIOD)
    assert items == []
    assert status["status"] == "skipped"
    assert "resolved" in status["reason"]


def test_source_rule_does_not_count_unresolved_leads() -> None:
    cohort = cohort_of(
        resolved("REFERRAL", 18, 2),
        resolved("FACEBOOK", 6, 14),
        leads("FACEBOOK", 1, "NEW", "2026-02", 100),
        leads("ZALO", 1, "TESTED", "2026-02", 100),
    )
    items, _ = source_priority_rule(cohort, PERIOD)
    assert items[0]["evidence"]["other_sources_resolved"] == 20


def test_source_rule_excludes_unknown_source_from_recommendations() -> None:
    cohort = cohort_of(
        resolved(None, 20, 0),
        resolved("FACEBOOK", 5, 15),
        resolved("ZALO", 5, 15),
    )
    items, _ = source_priority_rule(cohort, PERIOD)
    assert all(i["evidence"]["source"] != "UNKNOWN" for i in items)
    assert items == []


def test_source_rule_unknown_sources_still_count_as_other_sources() -> None:
    cohort = cohort_of(resolved("REFERRAL", 18, 2), resolved(None, 5, 15))
    items, _ = source_priority_rule(cohort, PERIOD)
    assert items[0]["evidence"]["other_sources_resolved"] == 20


def test_source_rule_skipped_without_resolved_leads() -> None:
    items, status = source_priority_rule(
        cohort_of(leads("FACEBOOK", 1, "NEW", "2026-01", 30)), PERIOD
    )
    assert items == [] and status["status"] == "skipped"


def test_source_rule_skipped_on_empty_cohort() -> None:
    empty = prepare_admission_frame(frame())
    items, status = source_priority_rule(empty, PERIOD)
    assert items == [] and status["status"] == "skipped"


def test_source_rule_returns_every_qualifying_source() -> None:
    cohort = cohort_of(
        resolved("REFERRAL", 19, 1),
        resolved("WEBSITE", 17, 3),
        resolved("FACEBOOK", 4, 36),
    )
    items, status = source_priority_rule(cohort, PERIOD)
    assert {i["evidence"]["source"] for i in items} == {"REFERRAL", "WEBSITE"}
    assert status["recommendations"] == 2


def test_source_rule_respects_custom_thresholds() -> None:
    cohort = cohort_of(resolved("REFERRAL", 5, 0), resolved("FACEBOOK", 1, 4))
    assert source_priority_rule(cohort, PERIOD)[1]["status"] == "skipped"
    relaxed = RecommendationThresholds(source_min_resolved=5, other_sources_min_resolved=5)
    items, _ = source_priority_rule(cohort, PERIOD, relaxed)
    assert [i["evidence"]["source"] for i in items] == ["REFERRAL"]


# --------------------------------------------------------------------------- #
# Rule 2: level demand
# --------------------------------------------------------------------------- #
def level_period(end="2026-06"):
    return AnalysisPeriod(pd.Period("2026-01", "M"), pd.Period(end, "M"))


def windows(prev: int, recent: int, level=1):
    """Leads for previous window 2026-01..03 and recent window 2026-04..06."""
    prev_months = ["2026-01", "2026-02", "2026-03"]
    recent_months = ["2026-04", "2026-05", "2026-06"]
    rows = []
    for index in range(prev):
        rows += leads("FACEBOOK", level, "NEW", prev_months[index % 3])
    for index in range(recent):
        rows += leads("FACEBOOK", level, "NEW", recent_months[index % 3])
    return rows


def run_level(rows, as_of=AS_OF, period=None, thresholds=DEFAULT_THRESHOLDS, levels=LEVELS):
    data = prepare_admission_frame(frame(rows))
    return level_demand_rule(data, levels, period or level_period(), as_of, thresholds)


def test_level_rule_flags_growth_with_windows_and_evidence() -> None:
    items, status = run_level(windows(6, 12))
    assert status["status"] == "evaluated" and status["recommendations"] == 1
    item = items[0]
    assert item["id"] == "level_demand_growth:1"
    assert item["period"] == {"from": "2026-01", "to": "2026-06"}
    evidence = item["evidence"]
    assert evidence["level_name"] == "KINDY"
    assert evidence["recent_period"] == {"from": "2026-04", "to": "2026-06"}
    assert evidence["previous_period"] == {"from": "2026-01", "to": "2026-03"}
    assert (evidence["previous_leads"], evidence["recent_leads"]) == (6, 12)
    assert evidence["increase"] == 6
    assert evidence["growth_rate"] == 1.0
    assert evidence["all_levels_growth_rate"] == 1.0
    assert "KINDY" in item["title"]


def test_level_rule_ignores_decline_and_flat_demand() -> None:
    assert run_level(windows(12, 6))[0] == []
    assert run_level(windows(8, 8))[0] == []


@pytest.mark.parametrize(
    ("prev", "recent", "expected"),
    [
        (2, 9, 0),   # previous window below the 3-lead minimum
        (10, 4, 0),  # recent below minimum
        (20, 24, 0),  # growth 20% < 25%
        (20, 25, 1),  # growth exactly 25%, +5
        (3, 6, 1),   # minimums met exactly: growth 100%, +3
        (4, 6, 0),   # +2 is below the absolute minimum
        (3, 5, 0),   # +2 is below the absolute minimum
        (4, 7, 1),   # +3 and 75%
    ],
)
def test_level_rule_threshold_boundaries(prev, recent, expected) -> None:
    items, _ = run_level(windows(prev, recent))
    assert len(items) == expected


def test_level_rule_handles_multiple_levels_independently() -> None:
    rows = windows(6, 12, level=1) + windows(10, 10, level=2)
    items, _ = run_level(rows)
    assert [i["evidence"]["level_id"] for i in items] == [1]
    assert items[0]["evidence"]["all_levels_growth_rate"] == pytest.approx(0.375)


def test_level_rule_skipped_when_history_too_short() -> None:
    rows = leads("FACEBOOK", 1, "NEW", "2026-04", 10) + leads("FACEBOOK", 1, "NEW", "2026-05", 10)
    items, status = run_level(rows)
    assert items == [] and status["status"] == "skipped"
    assert "6 full months" in status["reason"]


def test_level_rule_skipped_when_previous_window_starts_before_data() -> None:
    # Data starts 2026-02, previous window would start 2026-01.
    rows = [r for r in windows(6, 12) if not r["created_at"].startswith("2026-01")]
    items, status = run_level(rows)
    assert items == [] and status["status"] == "skipped"


def test_level_rule_excludes_the_running_month() -> None:
    # Lots of leads in 2026-06 but today is inside 2026-06: the window moves to 05.
    rows = windows(6, 12)
    items_full, _ = run_level(rows, as_of=date(2026, 7, 1))
    assert items_full[0]["evidence"]["recent_period"]["to"] == "2026-06"
    items_partial, status = run_level(rows, as_of=date(2026, 6, 10))
    # window now 2026-03..05 vs 2025-12..02 -> history starts 2026-01: skipped
    assert items_partial == [] and status["status"] == "skipped"


def test_level_rule_running_month_shift_uses_complete_months() -> None:
    rows = leads("FACEBOOK", 1, "NEW", "2026-01", 3) + leads("FACEBOOK", 1, "NEW", "2026-02", 3)
    rows += leads("FACEBOOK", 1, "NEW", "2026-03", 3) + leads("FACEBOOK", 1, "NEW", "2026-04", 6)
    rows += leads("FACEBOOK", 1, "NEW", "2026-05", 6) + leads("FACEBOOK", 1, "NEW", "2026-06", 1)
    # 2026-06 is partial (1 lead) and must not drag the window down.
    items, _ = run_level(rows, as_of=date(2026, 6, 20), period=level_period("2026-06"))
    assert items == []  # shifted window starts 2025-12 < data start -> skipped
    rows = leads("FACEBOOK", 1, "NEW", "2025-12", 3) + rows
    items, status = run_level(rows, as_of=date(2026, 6, 20), period=level_period("2026-06"))
    assert status["status"] == "evaluated"
    assert items[0]["evidence"]["recent_period"] == {"from": "2026-03", "to": "2026-05"}


def test_level_rule_uses_period_end_when_earlier_than_as_of() -> None:
    rows = windows(6, 12)
    items, _ = run_level(rows, period=level_period("2026-06"), as_of=date(2027, 1, 1))
    assert items[0]["evidence"]["recent_period"]["to"] == "2026-06"


def test_level_rule_ignores_leads_without_level() -> None:
    rows = windows(6, 12, level=None)
    items, status = run_level(rows)
    assert items == [] and status["status"] == "evaluated"


def test_level_rule_unknown_level_name_is_reported() -> None:
    items, _ = run_level(windows(6, 12, level=99))
    assert items[0]["evidence"]["level_name"] == "UNKNOWN"


def test_level_rule_works_without_levels_table_columns() -> None:
    items, _ = run_level(windows(6, 12), levels=pd.DataFrame())
    assert items[0]["evidence"]["level_name"] == "UNKNOWN"


def test_level_rule_skipped_on_empty_data() -> None:
    items, status = run_level([])
    assert items == [] and status["status"] == "skipped"


def test_level_rule_supports_custom_window() -> None:
    rows = leads("FACEBOOK", 1, "NEW", "2026-05", 3) + leads("FACEBOOK", 1, "NEW", "2026-06", 8)
    thresholds = RecommendationThresholds(level_window_months=1)
    items, _ = run_level(rows, thresholds=thresholds)
    assert items[0]["evidence"]["growth_rate"] == pytest.approx(1.6667, abs=1e-4)


def test_level_rule_counts_all_statuses_as_demand() -> None:
    rows = leads("FACEBOOK", 1, "LOST", "2026-02", 6) + leads("FACEBOOK", 1, "ENROLLED", "2026-05", 6)
    rows += leads("FACEBOOK", 1, "NEW", "2026-06", 6) + leads("FACEBOOK", 1, "NEW", "2026-01")
    items, _ = run_level(rows)
    assert items[0]["evidence"]["recent_leads"] == 12


# --------------------------------------------------------------------------- #
# Rule 3: forecast change
# --------------------------------------------------------------------------- #
BASE = [10] * 12  # ends 2026-06


def test_forecast_rule_flags_large_increase() -> None:
    items, status = forecast_change_rule(forecast_input(BASE, 16.0), AS_OF)
    assert status["status"] == "evaluated" and status["recommendations"] == 1
    item = items[0]
    assert item["type"] == "FORECAST_INCREASE" and item["severity"] == "warning"
    assert item["id"] == "forecast_change:2026-07"
    evidence = item["evidence"]
    assert evidence["reference_values"] == [10, 10, 10]
    assert evidence["reference_mean"] == 10.0
    assert evidence["change"] == 6.0
    assert evidence["relative_change"] == 0.6
    assert evidence["model_mae"] == 1.0
    assert item["period"] == {"from": "2026-06", "to": "2026-07"}
    assert "tăng" in item["message"] and "2026-07" in item["message"]


def test_forecast_rule_flags_large_decrease() -> None:
    items, _ = forecast_change_rule(forecast_input(BASE, 4.0), AS_OF)
    assert items[0]["type"] == "FORECAST_DECREASE"
    assert items[0]["evidence"]["change"] == -6.0
    assert "giảm" in items[0]["title"]


def test_forecast_rule_ignores_small_relative_change() -> None:
    values = [100] * 12
    items, status = forecast_change_rule(forecast_input(values, 120.0, mae=1.0), AS_OF)
    assert items == [] and status["status"] == "evaluated"  # +20% < 30%


def test_forecast_rule_ignores_change_below_absolute_floor() -> None:
    values = [2] * 12
    items, _ = forecast_change_rule(forecast_input(values, 3.5, mae=0.5), AS_OF)
    assert items == []  # +75% but only 1.5 students


def test_forecast_rule_ignores_change_within_model_error() -> None:
    items, _ = forecast_change_rule(forecast_input(BASE, 14.5, mae=5.0), AS_OF)
    assert items == []  # +45%, +4.5 but MAE 5.0
    items, _ = forecast_change_rule(forecast_input(BASE, 15.1, mae=5.0), AS_OF)
    assert len(items) == 1


def test_forecast_rule_boundaries_are_inclusive() -> None:
    items, _ = forecast_change_rule(forecast_input([10] * 12, 13.0, mae=1.0), AS_OF)
    assert len(items) == 1  # exactly +30% and +3
    items, _ = forecast_change_rule(forecast_input([10] * 12, 12.9, mae=1.0), AS_OF)
    assert items == []


def test_forecast_rule_from_zero_reference_uses_absolute_change() -> None:
    items, _ = forecast_change_rule(forecast_input([0] * 12, 3.0), AS_OF)
    assert items[0]["evidence"]["relative_change"] is None
    assert "tăng" in items[0]["message"]
    items, _ = forecast_change_rule(forecast_input([0] * 12, 1.0), AS_OF)
    assert items == []


def test_forecast_rule_reference_uses_last_three_months_only() -> None:
    values = [50] * 9 + [10, 10, 10]
    items, _ = forecast_change_rule(forecast_input(values, 20.0), AS_OF)
    assert items[0]["evidence"]["reference_mean"] == 10.0


def test_forecast_rule_skipped_without_artifact() -> None:
    for missing in (None, {}):
        items, status = forecast_change_rule(missing, AS_OF)
        assert items == [] and status["status"] == "skipped"
        assert "artifact" in status["reason"]


def test_forecast_rule_skipped_with_short_history() -> None:
    items, status = forecast_change_rule(forecast_input([10] * 5, 30.0), AS_OF)
    assert items == [] and status["status"] == "skipped"
    assert "5 months" in status["reason"]


def test_forecast_rule_skipped_when_artifact_is_stale() -> None:
    # history ends 2026-06; as_of 2026-10 -> 4 months > 3 allowed.
    items, status = forecast_change_rule(forecast_input(BASE, 30.0), date(2026, 10, 1))
    assert items == [] and status["status"] == "skipped"
    assert "retrain" in status["reason"]
    items, _ = forecast_change_rule(forecast_input(BASE, 30.0), date(2026, 9, 30))
    assert len(items) == 1  # exactly 3 months old is acceptable


def test_forecast_rule_handles_missing_mae() -> None:
    item = forecast_input(BASE, 16.0)
    item["mae"] = None
    items, _ = forecast_change_rule(item, AS_OF)
    assert items[0]["evidence"]["model_mae"] == 0.0


# --------------------------------------------------------------------------- #
# Artifact -> forecast context
# --------------------------------------------------------------------------- #
def test_context_from_missing_artifact_is_none() -> None:
    assert forecast_context_from_artifact(None) is None
    assert forecast_context_from_artifact({}) is None


def test_context_from_baseline_artifact() -> None:
    hist = history([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
    artifact = {
        "production_strategy": "baseline:rolling_6_month",
        "monthly_history": [
            {"month": h["month"], "enrollment_count": h["enrollment_count"]} for h in hist
        ],
        "estimator": None,
        "metadata": {"production_metrics": {"mae": 1.9861}},
    }
    context = forecast_context_from_artifact(artifact)
    assert context["month"] == "2026-01"
    assert context["predicted_enrollments"] == 9.5
    assert context["mae"] == 1.9861
    assert context["strategy"] == "baseline:rolling_6_month"
    assert len(context["history"]) == 12


def test_context_without_metadata_has_no_mae() -> None:
    artifact = {
        "production_strategy": "baseline:last_month",
        "monthly_history": history([3] * 12),
    }
    assert forecast_context_from_artifact(artifact)["mae"] is None


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def rich_frame() -> pd.DataFrame:
    return frame(
        resolved("REFERRAL", 18, 2, "2026-02", level=2),
        resolved("FACEBOOK", 6, 14, "2026-03", level=2),
        windows(6, 12),
    )


def test_build_recommendations_combines_rules_and_orders_by_severity() -> None:
    forecast = forecast_input(BASE, 16.0)
    result = build_recommendations(
        rich_frame(), LEVELS, forecast, "2026-01", "2026-06", as_of=AS_OF
    )
    types = [item["type"] for item in result["recommendations"]]
    assert types[0] == "FORECAST_INCREASE"
    assert set(types) == {"FORECAST_INCREASE", "LEVEL_DEMAND_UP", "SOURCE_PRIORITY"}
    assert result["total_found"] == 3
    assert result["period"] == {"from": "2026-01", "to": "2026-06"}
    assert [r["rule"] for r in result["rules"]] == [
        RULE_SOURCE_PRIORITY, RULE_LEVEL_DEMAND, RULE_FORECAST_CHANGE
    ]
    assert all(r["status"] == "evaluated" for r in result["rules"])
    assert result["generated_at_utc"].endswith("+00:00")


def test_every_recommendation_has_evidence_and_period() -> None:
    result = build_recommendations(
        rich_frame(), LEVELS, forecast_input(BASE, 16.0), "2026-01", "2026-06", as_of=AS_OF
    )
    for item in result["recommendations"]:
        assert item["evidence"]
        assert set(item["period"]) == {"from", "to"}
        assert item["message"] and item["title"]
        assert not any(key.startswith("_") for key in item)


def test_decrease_is_ranked_before_increase_and_info() -> None:
    result = build_recommendations(
        rich_frame(), LEVELS, forecast_input(BASE, 3.0), "2026-01", "2026-06", as_of=AS_OF
    )
    assert result["recommendations"][0]["type"] == "FORECAST_DECREASE"


def test_max_items_truncates_but_reports_total() -> None:
    result = build_recommendations(
        rich_frame(), LEVELS, forecast_input(BASE, 16.0), "2026-01", "2026-06",
        max_items=2, as_of=AS_OF,
    )
    assert len(result["recommendations"]) == 2
    assert result["total_found"] == 3


@pytest.mark.parametrize("bad", [0, -1, 101])
def test_invalid_max_items_is_rejected(bad) -> None:
    with pytest.raises(RecommendationInputError):
        build_recommendations(rich_frame(), LEVELS, None, max_items=bad)


def test_recommendation_input_error_is_an_analytics_error() -> None:
    assert issubclass(RecommendationInputError, AnalyticsInputError)


def test_invalid_period_errors_propagate() -> None:
    with pytest.raises(AnalyticsInputError, match="must not be after"):
        build_recommendations(rich_frame(), LEVELS, None, "2026-06", "2026-01")
    with pytest.raises(AnalyticsInputError, match="YYYY-MM"):
        build_recommendations(rich_frame(), LEVELS, None, "2026-6", None)
    with pytest.raises(AnalyticsInputError, match="months"):
        build_recommendations(rich_frame(), LEVELS, None, months=0)


def test_missing_forecast_skips_only_forecast_rule() -> None:
    result = build_recommendations(
        rich_frame(), LEVELS, None, "2026-01", "2026-06", as_of=AS_OF
    )
    by_rule = {r["rule"]: r for r in result["rules"]}
    assert by_rule[RULE_FORECAST_CHANGE]["status"] == "skipped"
    assert by_rule[RULE_SOURCE_PRIORITY]["status"] == "evaluated"
    assert result["total_found"] == 2
    assert any("bị bỏ qua" in text for text in result["limitations"])


def test_insufficient_data_returns_no_recommendation_not_an_error() -> None:
    small = frame(leads("FACEBOOK", 1, "ENROLLED", "2026-01", 2), leads("ZALO", 1, "LOST", "2026-02", 1))
    result = build_recommendations(small, LEVELS, None, "2026-01", "2026-02", as_of=AS_OF)
    assert result["recommendations"] == [] and result["total_found"] == 0
    assert all(r["status"] == "skipped" and r["reason"] for r in result["rules"])


def test_empty_frame_with_explicit_period() -> None:
    result = build_recommendations(frame(), LEVELS, None, "2026-01", "2026-06", as_of=AS_OF)
    assert result["recommendations"] == []
    assert all(r["status"] == "skipped" for r in result["rules"])


def test_empty_frame_without_period_is_rejected() -> None:
    with pytest.raises(AnalyticsInputError):
        build_recommendations(frame(), LEVELS, None)


def test_source_rule_only_uses_leads_created_in_period() -> None:
    result = build_recommendations(
        rich_frame(), LEVELS, None, "2026-01", "2026-01", as_of=AS_OF
    )
    by_rule = {r["rule"]: r for r in result["rules"]}
    assert by_rule[RULE_SOURCE_PRIORITY]["status"] == "skipped"


def test_output_is_deterministic_apart_from_timestamp() -> None:
    args = (rich_frame(), LEVELS, forecast_input(BASE, 16.0), "2026-01", "2026-06")
    first = build_recommendations(*args, as_of=AS_OF)
    second = build_recommendations(*args, as_of=AS_OF)
    first.pop("generated_at_utc"), second.pop("generated_at_utc")
    assert first == second


def test_input_frame_is_not_mutated() -> None:
    data = rich_frame()
    snapshot = data.copy(deep=True)
    build_recommendations(data, LEVELS, forecast_input(BASE, 16.0), "2026-01", "2026-06", as_of=AS_OF)
    pd.testing.assert_frame_equal(data, snapshot)


def test_output_contains_no_personal_fields() -> None:
    result = build_recommendations(
        rich_frame(), LEVELS, forecast_input(BASE, 16.0), "2026-01", "2026-06", as_of=AS_OF
    )
    text = str(result)
    for forbidden in ("child_dob", "consultant_user_id", "placement_score", "phone", "email"):
        assert forbidden not in text


def test_default_thresholds_are_internally_consistent() -> None:
    t = DEFAULT_THRESHOLDS
    assert t.level_min_recent_leads >= t.level_min_previous_leads
    assert 0 < t.forecast_min_relative_change < 1
    assert t.forecast_reference_months <= t.forecast_min_history_months


@pytest.mark.parametrize("window", [0, 13])
def test_invalid_level_window_threshold_is_rejected(window) -> None:
    with pytest.raises(RecommendationInputError, match="level_window_months"):
        build_recommendations(
            rich_frame(), LEVELS, None, "2026-01", "2026-06",
            thresholds=RecommendationThresholds(level_window_months=window),
        )
