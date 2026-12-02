from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str
    model_loaded: bool


class DatabaseHealthResponse(BaseModel):
    status: str
    connected: bool
    read_only: bool
    database: str | None = None
    login: str | None = None
    permissions: dict[str, bool] | None = None
    error: str | None = None


class DataQualityResponse(BaseModel):
    status: str
    generated_at_utc: str
    total_rows: int = Field(ge=0)
    valid_rows: int = Field(ge=0)
    invalid_rows: int = Field(ge=0)
    issue_counts: dict[str, int]
    invalid_samples: list[dict[str, Any]]


class PeriodResponse(BaseModel):
    from_: str = Field(alias="from")
    to: str

    model_config = {"populate_by_name": True}


class OverviewResponse(BaseModel):
    status: str
    period: PeriodResponse
    total_leads: int = Field(ge=0)
    resolved_leads: int = Field(ge=0)
    unresolved_leads: int = Field(ge=0)
    enrolled: int = Field(ge=0)
    lost: int = Field(ge=0)
    conversion_rate: float | None = Field(default=None, ge=0, le=1)


class TrendItem(BaseModel):
    month: str
    lead_count: int = Field(ge=0)
    resolved_count: int = Field(ge=0)
    cohort_enrolled_count: int = Field(ge=0)
    enrollment_count: int = Field(ge=0)
    conversion_rate: float | None = Field(default=None, ge=0, le=1)
    enrollment_change: int | None


class TrendsResponse(BaseModel):
    status: str
    period: PeriodResponse
    data: list[TrendItem]


class SourceItem(BaseModel):
    source: str
    lead_count: int = Field(ge=0)
    resolved_count: int = Field(ge=0)
    enrolled: int = Field(ge=0)
    lost: int = Field(ge=0)
    conversion_rate: float | None = Field(default=None, ge=0, le=1)


class SourcesResponse(BaseModel):
    status: str
    period: PeriodResponse
    data: list[SourceItem]


class LevelItem(BaseModel):
    level_id: int | None
    level_name: str
    lead_count: int = Field(ge=0)
    resolved_count: int = Field(ge=0)
    enrolled: int = Field(ge=0)
    lost: int = Field(ge=0)
    conversion_rate: float | None = Field(default=None, ge=0, le=1)


class LevelsResponse(BaseModel):
    status: str
    period: PeriodResponse
    data: list[LevelItem]



class RecommendationItem(BaseModel):
    id: str
    rule: str
    type: str
    severity: str
    title: str
    message: str
    period: PeriodResponse
    evidence: dict[str, Any]


class RuleStatus(BaseModel):
    rule: str
    status: str
    reason: str | None = None
    recommendations: int = Field(ge=0)


class RecommendationsResponse(BaseModel):
    status: str
    period: PeriodResponse
    generated_at_utc: str
    total_found: int = Field(ge=0)
    recommendations: list[RecommendationItem]
    rules: list[RuleStatus]
    limitations: list[str]


class ForecastModelInfo(BaseModel):
    name: str
    type: str
    selected_ml_candidate: str | None = None
    ml_beats_best_baseline: bool | None = None
    trained_at_utc: str
    training_period: dict[str, Any]
    test_period: dict[str, Any] | None = None
    test_metrics: dict[str, float | None] | None = None


class ForecastInterval(BaseModel):
    available: bool
    level: float
    method: str
    based_on_months: int = Field(ge=0)
    reason: str | None = None


class ForecastPoint(BaseModel):
    month: str
    horizon_step: int = Field(ge=1)
    predicted_enrollments: float = Field(ge=0)
    predicted_enrollments_rounded: int = Field(ge=0)
    lower_bound: float | None = Field(default=None, ge=0)
    upper_bound: float | None = Field(default=None, ge=0)


class ForecastWarning(BaseModel):
    code: str
    message: str


class ForecastResponse(BaseModel):
    status: str
    generated_at_utc: str
    horizon: int = Field(ge=1)
    model: ForecastModelInfo
    model_used: str | None = None
    wape: float | None = None
    is_reference_only: bool = True
    interval: ForecastInterval
    forecasts: list[ForecastPoint]
    warnings: list[ForecastWarning]
    limitations: list[str]
