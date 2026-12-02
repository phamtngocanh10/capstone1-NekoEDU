"""Forecast model service.

Loads the trained artifact once at start-up, validates it, and answers forecast
requests without touching the database or retraining. Loading never raises: a
missing or broken artifact leaves the service in an ``unavailable`` state so the
rest of the API keeps working.
"""

from __future__ import annotations

import json
import logging
import math
from datetime import date, datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from training.baselines import BASELINE_STRATEGIES, baseline_prediction
from training.features import normalize_monthly_table
from training.model_selection import TARGET_COLUMN, feature_row_from_values


logger = logging.getLogger(__name__)

MAX_HORIZON = 3
INTERVAL_LEVEL = 0.8
MIN_RESIDUALS_FOR_INTERVAL = 8
STALE_AFTER_MONTHS = 3
INTERVAL_METHOD = "empirical_abs_error_quantile"

STATUS_LOADED = "loaded"
STATUS_MISSING = "missing"
STATUS_INVALID = "invalid"


class ModelUnavailableError(RuntimeError):
    """Raised when a forecast is requested but no valid model is loaded."""

    def __init__(self, status: str) -> None:
        super().__init__(f"Forecast model is not available ({status})")
        self.status = status


class ForecastInputError(ValueError):
    """Raised when forecast parameters are invalid."""


def _read_json(path: Path | None) -> dict | None:
    if path is None or not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning("Could not read JSON file %s", path.name)
        return None
    return payload if isinstance(payload, dict) else None


def _round_half_up(value: float) -> int:
    return int(math.floor(value + 0.5))


def _validate_metadata(metadata: object) -> dict:
    if not isinstance(metadata, dict):
        raise ValueError("Artifact metadata is missing")
    if not isinstance(metadata.get("trained_at_utc"), str):
        raise ValueError("Artifact metadata has no trained_at_utc")
    period = metadata.get("data_period")
    if not isinstance(period, dict) or not {"from", "to", "months"} <= set(period):
        raise ValueError("Artifact metadata has no data_period")
    return metadata


def _validate_artifact(artifact: object) -> tuple[str, pd.DataFrame]:
    """Return (strategy, normalized history) or raise ValueError."""
    if not isinstance(artifact, dict):
        raise ValueError("Artifact is not a dictionary")
    strategy = artifact.get("production_strategy")
    if not isinstance(strategy, str):
        raise ValueError("Artifact does not define a production strategy")
    if strategy.startswith("baseline:"):
        if strategy.split(":", 1)[1] not in BASELINE_STRATEGIES:
            raise ValueError(f"Unknown baseline strategy: {strategy}")
    elif strategy.startswith("ml:"):
        if artifact.get("estimator") is None:
            raise ValueError("ML artifact does not contain a fitted estimator")
    else:
        raise ValueError(f"Unknown production strategy: {strategy}")
    history = artifact.get("monthly_history")
    if not history:
        raise ValueError("Artifact has no monthly history")
    return strategy, normalize_monthly_table(pd.DataFrame(history))


def _project(artifact: dict, strategy: str, history: pd.DataFrame, horizon: int) -> list[dict]:
    """Recursive multi-step forecast; each step is clipped at zero."""
    values = [float(v) for v in history[TARGET_COLUMN]]
    has_leads = "lead_count" in history.columns
    has_open_pipe = "open_pipeline_end" in history.columns
    has_conv_cols = (
        "cohort_enrolled_count" in history.columns and "resolved_count" in history.columns
    )
    lead_vals = [float(v) for v in history["lead_count"]] if has_leads else None
    open_pipe_vals = (
        [float(v) for v in history["open_pipeline_end"]] if has_open_pipe else None
    )
    ce_vals = (
        [float(v) for v in history["cohort_enrolled_count"]] if has_conv_cols else None
    )
    res_vals = [float(v) for v in history["resolved_count"]] if has_conv_cols else None

    last_period = pd.Period(history.iloc[-1]["month"], freq="M")
    rows = []
    for step in range(1, horizon + 1):
        series = pd.Series(values, dtype=float)
        period = last_period + step
        if strategy.startswith("baseline:"):
            raw = baseline_prediction(series, strategy.split(":", 1)[1])
        else:
            row_df = feature_row_from_values(
                series,
                period,
                lead_series=pd.Series(lead_vals, dtype=float) if lead_vals is not None else None,
                open_pipeline_series=(
                    pd.Series(open_pipe_vals, dtype=float)
                    if open_pipe_vals is not None
                    else None
                ),
                cohort_enrolled_series=(
                    pd.Series(ce_vals, dtype=float) if ce_vals is not None else None
                ),
                resolved_series=(
                    pd.Series(res_vals, dtype=float) if res_vals is not None else None
                ),
            )
            raw = float(artifact["estimator"].predict(row_df)[0])
        if not math.isfinite(raw):
            raise ValueError("Model produced a non-finite prediction")
        prediction = max(0.0, float(raw))
        values.append(prediction)
        if lead_vals is not None:
            if len(lead_vals) >= 12 and np.mean(lead_vals[-12:]) > 0:
                seasonal_lead = float(lead_vals[-12]) / float(np.mean(lead_vals[-12:]))
                seasonal_lead = max(0.55, min(1.45, seasonal_lead))
                lead_vals.append(float(np.mean(lead_vals[-12:])) * seasonal_lead)
            else:
                lead_vals.append(float(np.mean(lead_vals[-3:])))
        if open_pipe_vals is not None:
            if len(open_pipe_vals) >= 12 and np.mean(open_pipe_vals[-12:]) > 0:
                seasonal_pipe = max(0.60, min(1.40, float(open_pipe_vals[-12]) / float(np.mean(open_pipe_vals[-12:]))))
                open_pipe_vals.append(float(np.mean(open_pipe_vals[-12:])) * seasonal_pipe)
            else:
                open_pipe_vals.append(float(np.mean(open_pipe_vals[-3:])))
        if ce_vals is not None and res_vals is not None:
            ce_vals.append(float(np.mean(ce_vals[-3:])))
            res_vals.append(float(np.mean(res_vals[-3:])))
        rows.append({"step": step, "month": str(period), "prediction": prediction})
    return rows


def _interval_from_report(report: dict | None, metadata: dict, strategy: str) -> dict:
    """Empirical interval half-width from the untouched test-period errors."""
    unavailable = {
        "available": False,
        "level": INTERVAL_LEVEL,
        "method": INTERVAL_METHOD,
        "based_on_months": 0,
        "half_width": None,
    }
    if not report:
        return {**unavailable, "reason": "Training report is not available"}
    if report.get("data_fingerprint_sha256") != metadata.get("data_fingerprint_sha256"):
        return {**unavailable, "reason": "Training report does not match the artifact"}
    if report.get("production_strategy") != strategy:
        return {**unavailable, "reason": "Training report does not match the artifact"}
    comparison = report.get("test_comparison") or {}
    if strategy.startswith("ml:"):
        points = (comparison.get("selected_ml_candidate") or {}).get("predictions")
    else:
        results = comparison.get("baseline_results") or {}
        points = (results.get(strategy.split(":", 1)[1]) or {}).get("predictions")
    errors = []
    for point in points or []:
        try:
            error = abs(float(point["actual"]) - float(point["predicted"]))
        except (KeyError, TypeError, ValueError):
            continue
        if math.isfinite(error):
            errors.append(error)
    if len(errors) < MIN_RESIDUALS_FOR_INTERVAL:
        return {
            **unavailable,
            "based_on_months": len(errors),
            "reason": (
                f"Only {len(errors)} test months available; "
                f"{MIN_RESIDUALS_FOR_INTERVAL} required"
            ),
        }
    half_width = float(np.quantile(np.array(errors), INTERVAL_LEVEL))
    return {
        "available": True,
        "level": INTERVAL_LEVEL,
        "method": INTERVAL_METHOD,
        "based_on_months": len(errors),
        "half_width": round(half_width, 4),
        "reason": None,
    }


class ModelService:
    def __init__(
        self,
        status: str = STATUS_MISSING,
        error: str | None = None,
        artifact: dict | None = None,
        metadata: dict | None = None,
        history: pd.DataFrame | None = None,
        interval: dict | None = None,
    ) -> None:
        self.status = status
        self.error = error
        self.artifact = artifact
        self.metadata = metadata or {}
        self._history = history
        self.interval = interval

    # -- construction ------------------------------------------------------- #
    @classmethod
    def unavailable(cls, status: str = STATUS_MISSING, error: str | None = None):
        return cls(status=status, error=error)

    @classmethod
    def from_artifact(
        cls,
        artifact: object,
        fallback_metadata: dict | None = None,
        report: dict | None = None,
    ) -> "ModelService":
        """Validate an in-memory artifact; never raises."""
        try:
            strategy, history = _validate_artifact(artifact)
            embedded = artifact.get("metadata") if isinstance(artifact, dict) else None
            metadata = _validate_metadata(embedded or fallback_metadata)
            _project(artifact, strategy, history, 1)  # smoke test
        except Exception as exc:  # noqa: BLE001 - any defect makes the model unusable
            logger.error("Forecast artifact rejected: %s", exc)
            return cls.unavailable(STATUS_INVALID, str(exc))
        return cls(
            status=STATUS_LOADED,
            artifact=artifact,
            metadata=metadata,
            history=history,
            interval=_interval_from_report(report, metadata, strategy),
        )

    @classmethod
    def load(
        cls,
        model_path: Path,
        metadata_path: Path | None = None,
        report_path: Path | None = None,
    ) -> "ModelService":
        """Read the artifact from disk; never raises."""
        if not model_path.exists():
            logger.warning("Forecast artifact file not found")
            return cls.unavailable(STATUS_MISSING, "Artifact file not found")
        try:
            artifact = joblib.load(model_path)
        except Exception:  # noqa: BLE001 - corrupt or incompatible pickle
            logger.exception("Could not load forecast artifact")
            return cls.unavailable(STATUS_INVALID, "Artifact could not be loaded")
        return cls.from_artifact(
            artifact, _read_json(metadata_path), _read_json(report_path)
        )

    # -- state ------------------------------------------------------------- #
    @property
    def loaded(self) -> bool:
        return self.status == STATUS_LOADED

    @property
    def strategy(self) -> str | None:
        return self.artifact.get("production_strategy") if self.artifact else None

    # -- forecasting -------------------------------------------------------- #
    def forecast(self, horizon: int = 1, as_of: date | None = None) -> dict:
        if not self.loaded or self._history is None or self.artifact is None:
            raise ModelUnavailableError(self.status)
        if isinstance(horizon, bool) or not isinstance(horizon, int):
            raise ForecastInputError("horizon must be an integer")
        if not 1 <= horizon <= MAX_HORIZON:
            raise ForecastInputError(f"horizon must be between 1 and {MAX_HORIZON}")

        strategy = self.strategy
        assert strategy is not None
        try:
            steps = _project(self.artifact, strategy, self._history, horizon)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Forecast computation failed")
            raise ModelUnavailableError(STATUS_INVALID) from exc

        interval = self.interval or {}
        forecasts = []
        for step in steps:
            prediction = step["prediction"]
            lower = upper = None
            if interval.get("available"):
                half = interval["half_width"] * math.sqrt(step["step"])
                lower = round(max(0.0, prediction - half), 4)
                upper = round(prediction + half, 4)
            forecasts.append(
                {
                    "month": step["month"],
                    "horizon_step": step["step"],
                    "predicted_enrollments": round(prediction, 4),
                    "predicted_enrollments_rounded": _round_half_up(prediction),
                    "lower_bound": lower,
                    "upper_bound": upper,
                }
            )

        last_month = pd.Period(self._history.iloc[-1]["month"], freq="M")
        reference = as_of or datetime.now(timezone.utc).date()
        staleness = (pd.Period(reference, freq="M") - last_month).n
        warnings = []
        if staleness > STALE_AFTER_MONTHS:
            warnings.append(
                {
                    "code": "DATA_STALE",
                    "message": (
                        f"Model data ends {last_month}, {staleness} months before "
                        f"{pd.Period(reference, freq='M')}; retrain the model."
                    ),
                }
            )
        if not interval.get("available"):
            warnings.append(
                {
                    "code": "INTERVAL_UNAVAILABLE",
                    "message": interval.get("reason") or "Prediction interval unavailable",
                }
            )

        test_metrics = self.metadata.get("production_metrics") or {}
        wape_val = test_metrics.get("wape")
        return {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "horizon": horizon,
            "model": self.model_info(),
            "model_used": strategy,
            "wape": wape_val,
            "is_reference_only": True,
            "interval": {
                key: interval.get(key)
                for key in ("available", "level", "method", "based_on_months", "reason")
            },
            "forecasts": forecasts,
            "warnings": warnings,
            "limitations": self.limitations(horizon),
        }

    def model_info(self) -> dict:
        metadata = self.metadata
        strategy = self.strategy
        assert strategy is not None
        return {
            "name": strategy,
            "type": strategy.split(":", 1)[0],
            "selected_ml_candidate": metadata.get("selected_ml_candidate"),
            "ml_beats_best_baseline": metadata.get("ml_beats_best_baseline"),
            "trained_at_utc": metadata["trained_at_utc"],
            "training_period": metadata["data_period"],
            "test_period": (metadata.get("split") or {}).get("test_period"),
            "test_metrics": metadata.get("production_metrics"),
        }

    def limitations(self, horizon: int) -> list[str]:
        items = [
            "Dự báo chỉ hỗ trợ quyết định của Manager, không phải cam kết số lượng.",
            "Sai số thực tế phụ thuộc biến động tuyển sinh từng mùa; xem test_metrics (MAE, RMSE, WAPE).",
            "Mô hình sử dụng lịch sử ghi danh, phễu lead mở và mùa vụ học vụ chuẩn, không tự biết "
            "chiến dịch quảng cáo đột xuất hay thay đổi học phí bất thường bên ngoài.",
        ]
        if self.strategy and self.strategy.startswith("baseline:"):
            items.append(
                "Mô hình ML chưa vượt baseline trên tập kiểm tra cuối, nên dùng "
                f"baseline {self.strategy.split(':', 1)[1]}."
                if self.metadata.get("ml_beats_best_baseline") is False
                else "Dự báo dùng quy tắc baseline."
            )
        if horizon > 1:
            items.append(
                "Dự báo nhiều tháng được suy ra tuần tự từ dự báo trước nên độ không "
                "chắc chắn tăng theo horizon; khoảng dự báo được nới theo căn bậc hai "
                "của số tháng."
            )
        items.append(
            "Khoảng dự báo là kinh nghiệm từ sai số thực tế của kỳ kiểm tra, không "
            "phải bảo đảm thống kê."
        )
        return items
