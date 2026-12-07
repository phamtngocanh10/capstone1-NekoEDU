from collections import deque
from contextlib import asynccontextmanager
import hashlib
import logging
import math
import threading
import time
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.database import (
    DatabaseConfigurationError,
    check_database,
    fetch_admission_leads,
    fetch_levels,
)
from app.security import (
    ApiKeyConfigurationError,
    configure_logging,
    configured_api_keys,
    key_matches,
    require_api_key,
)
from app.schemas import (
    DatabaseHealthResponse,
    DataQualityResponse,
    ForecastResponse,
    HealthResponse,
    LevelsResponse,
    OverviewResponse,
    RecommendationsResponse,
    SourcesResponse,
    TrendsResponse,
)
from app.services.analytics import (
    AnalyticsInputError,
    enrollment_by_level,
    enrollment_by_source,
    enrollment_overview,
    enrollment_trends,
)
from app.services.model_service import (
    ForecastInputError,
    MAX_HORIZON,
    ModelService,
    ModelUnavailableError,
)
from app.services.recommendations import (
    build_recommendations,
    forecast_context_from_artifact,
)
from app.services.monitoring_service import (
    log_prediction,
    record_request_telemetry,
)
from training.validation import build_data_quality_report, write_data_quality_report
from app.api.ai_router import router as ai_router


settings = get_settings()
MonthQuery = Annotated[str | None, Query(alias="from", pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
ToMonthQuery = Annotated[str | None, Query(alias="to", pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
MonthsQuery = Annotated[int, Query(ge=1, le=120)]
HorizonQuery = Annotated[
    int,
    Query(ge=1, le=MAX_HORIZON, description=f"Months ahead, 1 to {MAX_HORIZON}"),
]
MaxItemsQuery = Annotated[int, Query(ge=1, le=100)]
logger = logging.getLogger(__name__)
_MODEL_SERVICE_LOCK = threading.Lock()
_MODEL_SERVICE_CHECK_TS: float = 0.0
_MODEL_SERVICE_CHECK_INTERVAL_SEC: float = 2.0


def _load_model_service() -> ModelService:
    return ModelService.load(
        settings.model_path,
        settings.model_metadata_path,
        settings.model_training_report_path,
    )


def _current_enrollment_mtime() -> int | None:
    try:
        return settings.model_path.stat().st_mtime_ns if settings.model_path.exists() else None
    except OSError:
        return None


def _model_service() -> ModelService:
    global _MODEL_SERVICE_CHECK_TS
    service = getattr(app.state, "model_service", None)
    if service is None:
        return ModelService.unavailable()

    # Chỉ tự động nạp nóng nếu app.state.model_service không bị unit test monkeypatch
    loaded_ref = getattr(app.state, "_loaded_model_service", None)
    if loaded_ref is not None and service is loaded_ref:
        now = time.monotonic()
        if (now - _MODEL_SERVICE_CHECK_TS) >= _MODEL_SERVICE_CHECK_INTERVAL_SEC:
            with _MODEL_SERVICE_LOCK:
                if (time.monotonic() - _MODEL_SERVICE_CHECK_TS) >= _MODEL_SERVICE_CHECK_INTERVAL_SEC:
                    _MODEL_SERVICE_CHECK_TS = time.monotonic()
                    cur_mtime = _current_enrollment_mtime()
                    prev_mtime = getattr(app.state, "_model_mtime_ns", None)
                    if cur_mtime is not None and cur_mtime != prev_mtime:
                        reloaded = _load_model_service()
                        app.state.model_service = reloaded
                        app.state._loaded_model_service = reloaded
                        app.state._model_mtime_ns = cur_mtime
                        logger.info("[AI02] Hot-reloaded updated enrollment model from %s", settings.model_path)
                        return reloaded
    return service


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings.log_level)
    try:
        configured_api_keys()
    except ApiKeyConfigurationError as exc:
        if settings.is_production:
            # Never run an unauthenticated service in production.
            raise RuntimeError(f"Refusing to start: {exc}") from exc
        logger.error("%s; protected endpoints will answer 503 until it is set", exc)
    loaded = _load_model_service()
    app.state.model_service = loaded
    app.state._loaded_model_service = loaded
    app.state._model_mtime_ns = _current_enrollment_mtime()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "Standalone enrollment analytics and forecasting service. "
        "Every endpoint except GET /api/v1/health requires the X-API-Key header."
    ),
    lifespan=lifespan,
    dependencies=[Depends(require_api_key)],
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
)

if settings.cors_origins_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["X-API-Key", "Content-Type"],
    )


_RATE_LIMIT_WINDOW_SEC: float = 60.0
_RATE_LIMIT_LOCK = threading.Lock()
_RATE_LIMIT_BUCKETS: dict[tuple[str, str], deque[float]] = {}


def reset_rate_limiter() -> None:
    """Clear in-memory sliding-window rate-limit buckets (used by automated tests)."""
    with _RATE_LIMIT_LOCK:
        _RATE_LIMIT_BUCKETS.clear()


def _resolve_client_identity(request: Request, cur_settings) -> tuple[str, str]:
    client_ip = request.client.host if request.client else "unknown"
    if cur_settings.trust_proxy_headers:
        xff = request.headers.get("X-Forwarded-For", "").strip()
        if xff:
            client_ip = xff.split(",")[0].strip() or client_ip
    raw_key = request.headers.get("X-API-Key", "").strip()
    key_fp = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:12] if raw_key else "anon"
    return client_ip, key_fp


@app.middleware("http")
async def operational_and_security_middleware(request: Request, call_next):
    t0 = time.perf_counter()
    cur_settings = get_settings()
    override_limit = getattr(app.state, "rate_limit_per_minute", None)
    limit = int(override_limit if override_limit is not None else cur_settings.rate_limit_per_minute)
    remaining = max(0, limit)

    # Exempt public liveness check and authenticated internal Flask backend calls from rate limiting
    is_trusted_internal = False
    if request.headers.get("X-Internal-Caller") == "neko-backend":
        host = request.client.host if request.client else ""
        supplied_key = request.headers.get("X-API-Key", "").strip()
        if host in ("127.0.0.1", "::1", "localhost") and supplied_key:
            try:
                is_trusted_internal = key_matches(supplied_key, configured_api_keys())
            except ApiKeyConfigurationError:
                is_trusted_internal = False

    if limit > 0 and request.url.path != "/api/v1/health" and not is_trusted_internal:
        now_mono = time.monotonic()
        ident = _resolve_client_identity(request, cur_settings)
        with _RATE_LIMIT_LOCK:
            bucket = _RATE_LIMIT_BUCKETS.setdefault(ident, deque())
            cutoff = now_mono - _RATE_LIMIT_WINDOW_SEC
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(math.ceil(_RATE_LIMIT_WINDOW_SEC - (now_mono - bucket[0]))))
                latency_ms = (time.perf_counter() - t0) * 1000.0
                record_request_telemetry(429, latency_ms)
                headers_429 = {
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "X-Process-Time-Ms": f"{latency_ms:.2f}",
                    "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff",
                    "X-Frame-Options": "DENY",
                    "Referrer-Policy": "no-referrer",
                }
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please retry later."},
                    headers=headers_429,
                )
            bucket.append(now_mono)
            remaining = max(0, limit - len(bucket))

    response = await call_next(request)
    latency_ms = (time.perf_counter() - t0) * 1000.0
    record_request_telemetry(response.status_code, latency_ms)

    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers["X-Process-Time-Ms"] = f"{latency_ms:.2f}"
    if limit > 0:
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)

    fwd_proto = request.headers.get("X-Forwarded-Proto", "").lower() if cur_settings.trust_proxy_headers else ""
    if request.url.scheme == "https" or fwd_proto == "https" or cur_settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError):
    # The log is redacted; the client never sees driver messages or credentials.
    logger.error("Database error on %s: %s: %s", request.url.path, type(exc).__name__, exc)
    return JSONResponse(status_code=503, content={"detail": "Database is unavailable"})


@app.exception_handler(DatabaseConfigurationError)
async def database_configuration_handler(request: Request, exc: DatabaseConfigurationError):
    logger.error("Database is not configured (%s)", request.url.path)
    return JSONResponse(status_code=503, content={"detail": "Database is not configured"})


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get(
    "/api/v1/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary='Liveness check',
    description='Public. Reports the process state and whether the forecast model is loaded. Does not query the database.',
)
def health() -> dict:
    return {
        "status": "healthy",
        "service": settings.app_name,
        "environment": settings.app_env,
        "model_loaded": _model_service().loaded,
    }


@app.get(
    "/api/v1/health/database",
    summary='Database connectivity and permissions',
    description='Checks the SQL Server connection and that the AI account has SELECT only.',
    response_model=DatabaseHealthResponse,
    tags=["Health"],
)
def database_health() -> dict:
    result = check_database()
    status = "healthy" if result.get("connected") and result.get("read_only") else "unhealthy"
    return {"status": status, **result}


@app.get(
    "/api/v1/data-quality",
    summary='Data quality report',
    description='Validates admission_leads and returns issue counts. Returns no personal data.',
    response_model=DataQualityResponse,
    tags=["Data quality"],
)
def data_quality() -> dict:
    _require_read_only_database()
    report = build_data_quality_report(fetch_admission_leads())
    try:
        write_data_quality_report(report, settings.data_quality_report_path)
    except OSError:
        # A read-only container filesystem must not break the response.
        logger.warning("Could not write the data quality report file")
    return {"status": "success", **report}


def _require_read_only_database() -> None:
    database = check_database()
    if not database.get("connected"):
        raise HTTPException(status_code=503, detail="Database is unavailable")
    if not database.get("read_only"):
        raise HTTPException(status_code=503, detail="AI database account is not read-only")


def _analytics_response(builder, loaders, *args) -> dict:
    """Check the read-only guard first, then load data lazily and build the result.

    ``loaders`` are callables, so nothing is read from the database before the
    account has been verified as read-only.
    """
    _require_read_only_database()
    try:
        data = [load() for load in loaders]
        return {"status": "success", **builder(*data, *args)}
    except AnalyticsInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get(
    "/api/v1/enrollment/overview",
    summary='Enrollment KPIs',
    description='Totals and conversion rate for leads created in the period. Conversion = ENROLLED / (ENROLLED + LOST).',
    response_model=OverviewResponse,
    tags=["Enrollment analytics"],
)
def overview(
    from_month: MonthQuery = None,
    to_month: ToMonthQuery = None,
    months: MonthsQuery = 12,
) -> dict:
    return _analytics_response(
        enrollment_overview,
        (fetch_admission_leads,),
        from_month,
        to_month,
        months,
    )


@app.get(
    "/api/v1/enrollment/trends",
    summary='Monthly enrollment trend',
    description='Leads by creation month and enrollments by conversion month.',
    response_model=TrendsResponse,
    tags=["Enrollment analytics"],
)
def trends(
    from_month: MonthQuery = None,
    to_month: ToMonthQuery = None,
    months: MonthsQuery = 12,
) -> dict:
    return _analytics_response(
        enrollment_trends,
        (fetch_admission_leads,),
        from_month,
        to_month,
        months,
    )


@app.get(
    "/api/v1/enrollment/sources",
    summary='Conversion by source',
    description='Lead counts and conversion rate per acquisition source.',
    response_model=SourcesResponse,
    tags=["Enrollment analytics"],
)
def sources(
    from_month: MonthQuery = None,
    to_month: ToMonthQuery = None,
    months: MonthsQuery = 12,
) -> dict:
    return _analytics_response(
        enrollment_by_source,
        (fetch_admission_leads,),
        from_month,
        to_month,
        months,
    )


@app.get(
    "/api/v1/enrollment/levels",
    summary='Demand and conversion by level',
    description='Lead counts and conversion rate per interested level, with level names.',
    response_model=LevelsResponse,
    tags=["Enrollment analytics"],
)
def levels(
    from_month: MonthQuery = None,
    to_month: ToMonthQuery = None,
    months: MonthsQuery = 12,
) -> dict:
    return _analytics_response(
        enrollment_by_level,
        (fetch_admission_leads, fetch_levels),
        from_month,
        to_month,
        months,
    )



@app.get(
    "/api/v1/enrollment/recommendations",
    summary='Evidence-based recommendations',
    description='Rule-based suggestions (source priority, rising level demand, notable forecast change). Each carries its evidence and period; skipped rules are listed with the reason.',
    response_model=RecommendationsResponse,
    tags=["Enrollment analytics"],
)
def recommendations(
    from_month: MonthQuery = None,
    to_month: ToMonthQuery = None,
    months: MonthsQuery = 12,
    max_items: MaxItemsQuery = 20,
) -> dict:
    service = _model_service()
    try:
        forecast = forecast_context_from_artifact(service.artifact if service.loaded else None)
    except Exception:  # noqa: BLE001 - a broken artifact only disables its rule
        logger.exception("Could not build forecast context")
        forecast = None
    return _analytics_response(
        build_recommendations,
        (fetch_admission_leads, fetch_levels),
        forecast,
        from_month,
        to_month,
        months,
        max_items,
    )


@app.get(
    "/api/v1/enrollment/forecast",
    summary='Enrollment forecast',
    description='Forecast of enrollments for the next 1-3 months with an empirical prediction interval, model metadata and limitations.',
    response_model=ForecastResponse,
    tags=["Enrollment forecast"],
    responses={503: {"description": "Forecast model is missing or invalid"}},
)
def forecast(horizon: HorizonQuery = 1) -> dict:
    try:
        res = _model_service().forecast(horizon)
        f_list = res.get("forecasts") or []
        if f_list:
            f0 = f_list[0]
            m_info = res.get("model") or {}
            log_prediction(
                service_code="AI02_ENROLLMENT",
                endpoint="/api/v1/enrollment/forecast",
                target_period=str(f0.get("month", "2026-10")),
                entity_id="CENTER",
                prediction_type="FORECAST",
                predicted_value=float(f0.get("predicted_enrollments", 0.0)),
                model_name=str(m_info.get("strategy", "ml:ridge_alpha_1_0")),
                model_version=str(m_info.get("artifact_version", "1")),
            )
        return {"status": "success", **res}
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ForecastInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# Include AI01 & AI03 router
app.include_router(ai_router)
