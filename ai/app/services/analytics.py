from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd


MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
RESOLVED_STATUSES = {"ENROLLED", "LOST"}


class AnalyticsInputError(ValueError):
    """Raised when an analytics period or input frame is invalid."""


@dataclass(frozen=True)
class AnalysisPeriod:
    start: pd.Period
    end: pd.Period

    def as_dict(self) -> dict[str, str]:
        return {"from": str(self.start), "to": str(self.end)}


def _parse_month(value: str | None, field_name: str) -> pd.Period | None:
    if value is None:
        return None
    if not MONTH_PATTERN.fullmatch(value):
        raise AnalyticsInputError(f"{field_name} must use YYYY-MM format")
    return pd.Period(value, freq="M")


def prepare_admission_frame(frame: pd.DataFrame) -> pd.DataFrame:
    required = {
        "id",
        "source",
        "interested_level_id",
        "status",
        "created_at",
        "converted_at",
    }
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise AnalyticsInputError(f"Missing columns: {', '.join(missing)}")

    data = frame.copy()
    data["created_at"] = pd.to_datetime(data["created_at"], errors="coerce", utc=True)
    data["converted_at"] = pd.to_datetime(data["converted_at"], errors="coerce", utc=True)
    data = data.loc[data["created_at"].notna()].copy()
    data["created_month"] = data["created_at"].dt.tz_convert(None).dt.to_period("M")
    data["converted_month"] = (
        data["converted_at"].dt.tz_convert(None).dt.to_period("M")
    )
    return data


def resolve_period(
    frame: pd.DataFrame,
    from_month: str | None = None,
    to_month: str | None = None,
    months: int | None = 12,
) -> AnalysisPeriod:
    start = _parse_month(from_month, "from")
    end = _parse_month(to_month, "to")
    if months is not None and not 1 <= months <= 120:
        raise AnalyticsInputError("months must be between 1 and 120")
    if frame.empty:
        if start is None or end is None:
            raise AnalyticsInputError("from and to are required when no data is available")
    else:
        available_start = frame["created_month"].min()
        available_end = max(
            frame["created_month"].max(),
            frame["converted_month"].dropna().max()
            if frame["converted_month"].notna().any()
            else frame["created_month"].max(),
        )
        if end is None:
            end = available_end
        if start is None:
            start = end - ((months or len(pd.period_range(available_start, end))) - 1)
            start = max(start, available_start)
    assert start is not None and end is not None
    if start > end:
        raise AnalyticsInputError("from must not be after to")
    return AnalysisPeriod(start=start, end=end)


def _cohort(frame: pd.DataFrame, period: AnalysisPeriod) -> pd.DataFrame:
    return frame.loc[frame["created_month"].between(period.start, period.end)].copy()


def _safe_rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def enrollment_overview(
    frame: pd.DataFrame,
    from_month: str | None = None,
    to_month: str | None = None,
    months: int | None = 12,
) -> dict:
    data = prepare_admission_frame(frame)
    period = resolve_period(data, from_month, to_month, months)
    cohort = _cohort(data, period)
    enrolled = int(cohort["status"].eq("ENROLLED").sum())
    lost = int(cohort["status"].eq("LOST").sum())
    resolved = enrolled + lost
    return {
        "period": period.as_dict(),
        "total_leads": int(len(cohort)),
        "resolved_leads": resolved,
        "unresolved_leads": int(len(cohort) - resolved),
        "enrolled": enrolled,
        "lost": lost,
        "conversion_rate": _safe_rate(enrolled, resolved),
    }


def enrollment_trends(
    frame: pd.DataFrame,
    from_month: str | None = None,
    to_month: str | None = None,
    months: int | None = 12,
) -> dict:
    data = prepare_admission_frame(frame)
    period = resolve_period(data, from_month, to_month, months)
    index = pd.period_range(period.start, period.end, freq="M")
    cohort = _cohort(data, period)

    leads = cohort.groupby("created_month").size().reindex(index, fill_value=0)
    resolved = (
        cohort.loc[cohort["status"].isin(RESOLVED_STATUSES)]
        .groupby("created_month")
        .size()
        .reindex(index, fill_value=0)
    )
    cohort_enrolled = (
        cohort.loc[cohort["status"].eq("ENROLLED")]
        .groupby("created_month")
        .size()
        .reindex(index, fill_value=0)
    )
    actual_enrollments = (
        data.loc[
            data["status"].eq("ENROLLED")
            & data["converted_month"].between(period.start, period.end)
        ]
        .groupby("converted_month")
        .size()
        .reindex(index, fill_value=0)
    )

    rows = []
    previous_enrollments: int | None = None
    for month in index:
        enrollment_count = int(actual_enrollments.loc[month])
        change = (
            enrollment_count - previous_enrollments
            if previous_enrollments is not None
            else None
        )
        rows.append(
            {
                "month": str(month),
                "lead_count": int(leads.loc[month]),
                "resolved_count": int(resolved.loc[month]),
                "cohort_enrolled_count": int(cohort_enrolled.loc[month]),
                "enrollment_count": enrollment_count,
                "conversion_rate": _safe_rate(
                    int(cohort_enrolled.loc[month]), int(resolved.loc[month])
                ),
                "enrollment_change": change,
            }
        )
        previous_enrollments = enrollment_count
    return {"period": period.as_dict(), "data": rows}


def enrollment_by_source(
    frame: pd.DataFrame,
    from_month: str | None = None,
    to_month: str | None = None,
    months: int | None = 12,
) -> dict:
    data = prepare_admission_frame(frame)
    period = resolve_period(data, from_month, to_month, months)
    cohort = _cohort(data, period)
    rows = []
    for source, group in cohort.groupby("source", dropna=False):
        enrolled = int(group["status"].eq("ENROLLED").sum())
        lost = int(group["status"].eq("LOST").sum())
        resolved = enrolled + lost
        rows.append(
            {
                "source": str(source) if pd.notna(source) else "UNKNOWN",
                "lead_count": int(len(group)),
                "resolved_count": resolved,
                "enrolled": enrolled,
                "lost": lost,
                "conversion_rate": _safe_rate(enrolled, resolved),
            }
        )
    rows.sort(key=lambda row: (-row["lead_count"], row["source"]))
    return {"period": period.as_dict(), "data": rows}


def enrollment_by_level(
    frame: pd.DataFrame,
    levels: pd.DataFrame,
    from_month: str | None = None,
    to_month: str | None = None,
    months: int | None = 12,
) -> dict:
    data = prepare_admission_frame(frame)
    period = resolve_period(data, from_month, to_month, months)
    cohort = _cohort(data, period)
    level_names = (
        levels.set_index("id")["name"].to_dict()
        if {"id", "name"}.issubset(levels.columns)
        else {}
    )
    rows = []
    for level_id, group in cohort.groupby("interested_level_id", dropna=False):
        enrolled = int(group["status"].eq("ENROLLED").sum())
        lost = int(group["status"].eq("LOST").sum())
        resolved = enrolled + lost
        normalized_id = int(level_id) if pd.notna(level_id) else None
        rows.append(
            {
                "level_id": normalized_id,
                "level_name": level_names.get(normalized_id, "UNKNOWN"),
                "lead_count": int(len(group)),
                "resolved_count": resolved,
                "enrolled": enrolled,
                "lost": lost,
                "conversion_rate": _safe_rate(enrolled, resolved),
            }
        )
    rows.sort(key=lambda row: (-row["lead_count"], row["level_id"] or 0))
    return {"period": period.as_dict(), "data": rows}

