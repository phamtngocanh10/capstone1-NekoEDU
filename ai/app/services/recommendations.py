"""Rule-based enrollment recommendations.

Every recommendation is derived from explicit rules, carries the numbers that
triggered it (``evidence``) and the period it covers. A rule that lacks enough
data is reported as ``skipped`` with a reason instead of producing a weak claim.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timezone

import pandas as pd

from app.services.analytics import (
    AnalyticsInputError,
    AnalysisPeriod,
    RESOLVED_STATUSES,
    prepare_admission_frame,
    resolve_period,
)


RULE_SOURCE_PRIORITY = "source_priority"
RULE_LEVEL_DEMAND = "level_demand_growth"
RULE_FORECAST_CHANGE = "forecast_change"
ALL_RULES = (RULE_SOURCE_PRIORITY, RULE_LEVEL_DEMAND, RULE_FORECAST_CHANGE)

TYPE_SOURCE_PRIORITY = "SOURCE_PRIORITY"
TYPE_LEVEL_DEMAND_UP = "LEVEL_DEMAND_UP"
TYPE_FORECAST_INCREASE = "FORECAST_INCREASE"
TYPE_FORECAST_DECREASE = "FORECAST_DECREASE"

_TYPE_ORDER = {
    TYPE_FORECAST_DECREASE: 0,
    TYPE_FORECAST_INCREASE: 1,
    TYPE_LEVEL_DEMAND_UP: 2,
    TYPE_SOURCE_PRIORITY: 3,
}
_WILSON_Z = 1.96  # 95% confidence


class RecommendationInputError(AnalyticsInputError):
    """Raised when recommendation parameters are invalid."""


@dataclass(frozen=True)
class RecommendationThresholds:
    # Source rule
    source_min_resolved: int = 10
    other_sources_min_resolved: int = 10
    source_min_lift: float = 0.05
    # Level rule
    level_window_months: int = 3
    level_min_previous_leads: int = 3
    level_min_recent_leads: int = 5
    level_min_growth_rate: float = 0.25
    level_min_absolute_increase: int = 3
    # Forecast rule
    forecast_reference_months: int = 3
    forecast_min_relative_change: float = 0.30
    forecast_min_absolute_change: float = 2.0
    forecast_min_history_months: int = 6
    forecast_max_staleness_months: int = 3


DEFAULT_THRESHOLDS = RecommendationThresholds()


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def wilson_lower_bound(successes: int, total: int, z: float = _WILSON_Z) -> float:
    """Lower bound of the Wilson score interval for a proportion."""
    if total <= 0:
        return 0.0
    if not 0 <= successes <= total:
        raise ValueError("successes must be between 0 and total")
    p = successes / total
    denominator = 1 + z**2 / total
    centre = p + z**2 / (2 * total)
    margin = z * math.sqrt(p * (1 - p) / total + z**2 / (4 * total**2))
    return max(0.0, (centre - margin) / denominator)


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%".replace(".0%", "%")


def _current_month(as_of: date | None) -> pd.Period:
    reference = as_of or datetime.now(timezone.utc).date()
    return pd.Period(reference, freq="M")


def _rule_result(
    rule: str, status: str, reason: str | None, produced: int = 0
) -> dict:
    return {"rule": rule, "status": status, "reason": reason, "recommendations": produced}


def _skipped(rule: str, reason: str) -> tuple[list[dict], dict]:
    return [], _rule_result(rule, "skipped", reason)


def _evaluated(rule: str, items: list[dict]) -> tuple[list[dict], dict]:
    return items, _rule_result(rule, "evaluated", None, len(items))


# --------------------------------------------------------------------------- #
# Rule 1: sources worth prioritising
# --------------------------------------------------------------------------- #
def source_priority_rule(
    cohort: pd.DataFrame,
    period: AnalysisPeriod,
    thresholds: RecommendationThresholds = DEFAULT_THRESHOLDS,
) -> tuple[list[dict], dict]:
    """Recommend sources converting clearly better than all other sources.

    A source qualifies when it has enough resolved leads, its conversion lift over
    the other sources is at least ``source_min_lift`` and the lower bound of its
    95% Wilson interval still exceeds the other sources' rate.
    """
    resolved = cohort.loc[cohort["status"].isin(RESOLVED_STATUSES)].copy()
    resolved["source"] = resolved["source"].where(resolved["source"].notna(), "UNKNOWN")
    resolved["source"] = resolved["source"].astype(str)
    known = resolved.loc[resolved["source"] != "UNKNOWN"]
    if known.empty:
        return _skipped(RULE_SOURCE_PRIORITY, "No resolved leads with a known source")

    total_resolved = len(resolved)
    total_enrolled = int(resolved["status"].eq("ENROLLED").sum())
    items: list[dict] = []
    eligible_sources = 0
    for source, group in known.groupby("source"):
        source_resolved = len(group)
        if source_resolved < thresholds.source_min_resolved:
            continue
        others_resolved = total_resolved - source_resolved
        if others_resolved < thresholds.other_sources_min_resolved:
            continue
        eligible_sources += 1
        enrolled = int(group["status"].eq("ENROLLED").sum())
        others_enrolled = total_enrolled - enrolled
        rate = enrolled / source_resolved
        others_rate = others_enrolled / others_resolved
        lift = rate - others_rate
        lower = wilson_lower_bound(enrolled, source_resolved)
        if lift < thresholds.source_min_lift or lower <= others_rate:
            continue
        items.append(
            {
                "id": f"{RULE_SOURCE_PRIORITY}:{source}",
                "rule": RULE_SOURCE_PRIORITY,
                "type": TYPE_SOURCE_PRIORITY,
                "severity": "info",
                "title": f"Ưu tiên nguồn {source}",
                "message": (
                    f"Nguồn {source} chuyển đổi {_pct(rate)} "
                    f"({enrolled}/{source_resolved} lead đã có kết quả), cao hơn "
                    f"{_pct(others_rate)} của các nguồn còn lại "
                    f"({others_enrolled}/{others_resolved})."
                ),
                "period": period.as_dict(),
                "evidence": {
                    "source": source,
                    "resolved_leads": source_resolved,
                    "enrolled": enrolled,
                    "conversion_rate": round(rate, 4),
                    "conversion_rate_lower_95": round(lower, 4),
                    "other_sources_resolved": others_resolved,
                    "other_sources_enrolled": others_enrolled,
                    "other_sources_conversion_rate": round(others_rate, 4),
                    "lift": round(lift, 4),
                },
                "_score": lift,
            }
        )
    if eligible_sources == 0:
        return _skipped(
            RULE_SOURCE_PRIORITY,
            f"No source has at least {thresholds.source_min_resolved} resolved leads "
            f"with {thresholds.other_sources_min_resolved} resolved in other sources",
        )
    return _evaluated(RULE_SOURCE_PRIORITY, items)


# --------------------------------------------------------------------------- #
# Rule 2: levels with rising demand
# --------------------------------------------------------------------------- #
def level_demand_rule(
    data: pd.DataFrame,
    levels: pd.DataFrame,
    period: AnalysisPeriod,
    as_of: date | None = None,
    thresholds: RecommendationThresholds = DEFAULT_THRESHOLDS,
) -> tuple[list[dict], dict]:
    """Compare new leads per level in the latest window with the previous one.

    The window ends at the period end but never includes the still-running
    calendar month, which would otherwise look like a drop (or a spike).
    """
    window = thresholds.level_window_months
    if data.empty:
        return _skipped(RULE_LEVEL_DEMAND, "No lead data available")
    window_end = min(period.end, _current_month(as_of) - 1)
    recent_start = window_end - (window - 1)
    previous_end = recent_start - 1
    previous_start = previous_end - (window - 1)
    first_month = data["created_month"].min()
    if previous_start < first_month:
        return _skipped(
            RULE_LEVEL_DEMAND,
            f"Need {2 * window} full months of lead history ending {window_end}; "
            f"data starts {first_month}",
        )

    names = (
        levels.set_index("id")["name"].to_dict()
        if {"id", "name"}.issubset(levels.columns)
        else {}
    )
    in_range = data.loc[
        data["created_month"].between(previous_start, window_end)
        & data["interested_level_id"].notna()
    ]
    recent = in_range.loc[in_range["created_month"] >= recent_start]
    previous = in_range.loc[in_range["created_month"] <= previous_end]
    recent_counts = recent.groupby("interested_level_id").size()
    previous_counts = previous.groupby("interested_level_id").size()
    total_recent, total_previous = len(recent), len(previous)

    items: list[dict] = []
    for level_id in sorted(set(recent_counts.index) | set(previous_counts.index)):
        recent_n = int(recent_counts.get(level_id, 0))
        previous_n = int(previous_counts.get(level_id, 0))
        increase = recent_n - previous_n
        if previous_n < thresholds.level_min_previous_leads:
            continue
        if recent_n < thresholds.level_min_recent_leads:
            continue
        growth = increase / previous_n
        if growth < thresholds.level_min_growth_rate:
            continue
        if increase < thresholds.level_min_absolute_increase:
            continue
        level_key = int(level_id)
        level_name = names.get(level_key, "UNKNOWN")
        total_growth = (
            (total_recent - total_previous) / total_previous if total_previous else None
        )
        items.append(
            {
                "id": f"{RULE_LEVEL_DEMAND}:{level_key}",
                "rule": RULE_LEVEL_DEMAND,
                "type": TYPE_LEVEL_DEMAND_UP,
                "severity": "info",
                "title": f"Nhu cầu level {level_name} đang tăng",
                "message": (
                    f"Level {level_name} có {recent_n} lead mới trong {window} tháng "
                    f"{recent_start} đến {window_end}, tăng {_pct(growth)} so với "
                    f"{previous_n} lead của {window} tháng {previous_start} đến "
                    f"{previous_end}. Cân nhắc chuẩn bị lớp và giáo viên cho level này."
                ),
                "period": {"from": str(previous_start), "to": str(window_end)},
                "evidence": {
                    "level_id": level_key,
                    "level_name": level_name,
                    "window_months": window,
                    "recent_period": {"from": str(recent_start), "to": str(window_end)},
                    "previous_period": {
                        "from": str(previous_start),
                        "to": str(previous_end),
                    },
                    "recent_leads": recent_n,
                    "previous_leads": previous_n,
                    "increase": increase,
                    "growth_rate": round(growth, 4),
                    "all_levels_growth_rate": (
                        round(total_growth, 4) if total_growth is not None else None
                    ),
                },
                "_score": growth,
            }
        )
    return _evaluated(RULE_LEVEL_DEMAND, items)


# --------------------------------------------------------------------------- #
# Rule 3: notable forecast change
# --------------------------------------------------------------------------- #
def forecast_change_rule(
    forecast: dict | None,
    as_of: date | None = None,
    thresholds: RecommendationThresholds = DEFAULT_THRESHOLDS,
) -> tuple[list[dict], dict]:
    """Flag a next-month forecast far from recent actual enrollments.

    ``forecast`` needs ``month``, ``predicted_enrollments``, ``strategy``,
    ``mae`` and ``history`` (list of ``{"month", "enrollment_count"}``). The gap
    must exceed both a relative threshold and the model's own MAE, so changes
    within normal forecast error never raise an alert.
    """
    if not forecast:
        return _skipped(RULE_FORECAST_CHANGE, "No trained forecast artifact is available")
    history = forecast.get("history") or []
    if len(history) < thresholds.forecast_min_history_months:
        return _skipped(
            RULE_FORECAST_CHANGE,
            f"Forecast history has {len(history)} months; "
            f"{thresholds.forecast_min_history_months} required",
        )
    last_month = pd.Period(history[-1]["month"], freq="M")
    staleness = (_current_month(as_of) - last_month).n
    if staleness > thresholds.forecast_max_staleness_months:
        return _skipped(
            RULE_FORECAST_CHANGE,
            f"Forecast history ends {last_month}, {staleness} months before "
            f"{_current_month(as_of)}; retrain before relying on it",
        )

    predicted = float(forecast["predicted_enrollments"])
    mae = float(forecast.get("mae") or 0.0)
    count = thresholds.forecast_reference_months
    recent = [float(item["enrollment_count"]) for item in history[-count:]]
    reference = sum(recent) / len(recent)
    change = predicted - reference
    relative = change / reference if reference > 0 else None
    min_absolute = max(thresholds.forecast_min_absolute_change, mae)

    if abs(change) < min_absolute:
        return _evaluated(RULE_FORECAST_CHANGE, [])
    if relative is not None and abs(relative) < thresholds.forecast_min_relative_change:
        return _evaluated(RULE_FORECAST_CHANGE, [])

    increase = change > 0
    kind = TYPE_FORECAST_INCREASE if increase else TYPE_FORECAST_DECREASE
    direction = "tăng" if increase else "giảm"
    relative_text = f" ({direction} {_pct(abs(relative))})" if relative is not None else ""
    item = {
        "id": f"{RULE_FORECAST_CHANGE}:{forecast['month']}",
        "rule": RULE_FORECAST_CHANGE,
        "type": kind,
        "severity": "warning",
        "title": f"Dự báo ghi danh {direction} đáng kể",
        "message": (
            f"Dự báo tháng {forecast['month']} là {predicted:.1f} học viên, "
            f"{direction} {abs(change):.1f} so với trung bình {count} tháng gần nhất "
            f"({reference:.1f}){relative_text}. "
            + (
                "Cân nhắc chuẩn bị thêm năng lực tiếp nhận và lớp học."
                if increase
                else "Cân nhắc tăng cường hoạt động tuyển sinh và theo dõi các lead đang mở."
            )
        ),
        "period": {"from": str(last_month), "to": str(forecast["month"])},
        "evidence": {
            "forecast_month": forecast["month"],
            "predicted_enrollments": round(predicted, 4),
            "strategy": forecast.get("strategy"),
            "reference_months": count,
            "reference_values": [int(value) for value in recent],
            "reference_mean": round(reference, 4),
            "change": round(change, 4),
            "relative_change": round(relative, 4) if relative is not None else None,
            "model_mae": round(mae, 4),
            "history_last_month": str(last_month),
        },
        "_score": abs(change),
    }
    return _evaluated(RULE_FORECAST_CHANGE, [item])


def forecast_context_from_artifact(artifact: dict | None) -> dict | None:
    """Build the forecast input of the recommendation rules from the artifact."""
    if not artifact:
        return None
    from training.model_selection import predict_next_from_artifact

    prediction = predict_next_from_artifact(artifact)
    metrics = (artifact.get("metadata") or {}).get("production_metrics") or {}
    history = [
        {"month": str(row["month"]), "enrollment_count": int(row["enrollment_count"])}
        for row in artifact.get("monthly_history", [])
    ]
    return {
        "month": prediction["month"],
        "predicted_enrollments": prediction["predicted_enrollments"],
        "strategy": prediction["strategy"],
        "mae": metrics.get("mae"),
        "history": history,
    }


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def build_recommendations(
    frame: pd.DataFrame,
    levels: pd.DataFrame,
    forecast: dict | None,
    from_month: str | None = None,
    to_month: str | None = None,
    months: int | None = 12,
    max_items: int = 20,
    as_of: date | None = None,
    thresholds: RecommendationThresholds = DEFAULT_THRESHOLDS,
) -> dict:
    if not 1 <= max_items <= 100:
        raise RecommendationInputError("max_items must be between 1 and 100")
    if not 1 <= thresholds.level_window_months <= 12:
        raise RecommendationInputError("level_window_months must be between 1 and 12")

    data = prepare_admission_frame(frame)
    period = resolve_period(data, from_month, to_month, months)
    cohort = data.loc[data["created_month"].between(period.start, period.end)]

    collected: list[dict] = []
    rules: list[dict] = []
    for items, status in (
        source_priority_rule(cohort, period, thresholds),
        level_demand_rule(data, levels, period, as_of, thresholds),
        forecast_change_rule(forecast, as_of, thresholds),
    ):
        collected.extend(items)
        rules.append(status)

    collected.sort(
        key=lambda item: (
            0 if item["severity"] == "warning" else 1,
            _TYPE_ORDER[item["type"]],
            -item["_score"],
            item["id"],
        )
    )
    total_found = len(collected)
    selected = [
        {key: value for key, value in item.items() if not key.startswith("_")}
        for item in collected[:max_items]
    ]
    limitations = [
        "Gợi ý chỉ hỗ trợ quyết định của Manager, không tự động thực hiện hành động.",
        "Conversion rate chỉ tính các lead đã có kết quả (ENROLLED hoặc LOST).",
        "Dữ liệu ít hoặc dao động mạnh có thể làm gợi ý thay đổi giữa các kỳ.",
    ]
    skipped = [rule for rule in rules if rule["status"] == "skipped"]
    if skipped:
        limitations.append(
            f"{len(skipped)}/{len(rules)} quy tắc bị bỏ qua do thiếu dữ liệu; "
            "xem trường rules để biết lý do."
        )
    return {
        "period": period.as_dict(),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_found": total_found,
        "recommendations": selected,
        "rules": rules,
        "limitations": limitations,
    }
