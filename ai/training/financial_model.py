# filepath: training/financial_model.py
"""Chronological Walk-Forward Training & No Free Lunch Model Selection for AI03 - Financial Forecasting.

Fixes:
1. Replaced shuffled/non-temporal KFold + in-sample MAE with strict chronological
   out-of-sample Walk-Forward evaluation (zero in-sample leakage).
2. Added StandardScaler Pipeline to Ridge & ElasticNet so revenue/student scales do not distort L1/L2 penalties.
3. Fixed KeyError('window') when Baseline_Last_Month wins No Free Lunch fallback.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import ElasticNet, Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from training.financial_features import build_time_features


DEFAULT_DATA_PATH = Path("data/processed/financial_data.csv")
DEFAULT_MODEL_DIR = Path("models")


class BaselineRollingModel:
    """Baseline predictor using rolling window mean or 1-month lag."""

    def __init__(self, window: int = 3):
        self.window = window

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        if self.window > 1 and f"rolling_{self.window}_revenue" in X.columns:
            return X[f"rolling_{self.window}_revenue"].to_numpy()
        return X["lag_1_revenue"].to_numpy()


def _walk_forward_oos_predictions(
    X: pd.DataFrame,
    y: pd.Series,
    factory,
    min_train: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate strictly out-of-sample walk-forward predictions from index min_train..len(X)-1."""
    preds: list[float] = []
    actuals: list[float] = []
    for idx in range(min_train, len(X)):
        est = factory()
        est.fit(X.iloc[:idx], y.iloc[:idx])
        pred = max(0.0, float(est.predict(X.iloc[[idx]])[0]))
        preds.append(pred)
        actuals.append(float(y.iloc[idx]))
    return np.array(actuals, dtype=float), np.array(preds, dtype=float)


def run_financial_model_selection(
    data_path: Path = DEFAULT_DATA_PATH,
    model_dir: Path = DEFAULT_MODEL_DIR,
) -> dict[str, Any]:
    """Execute strictly out-of-sample chronological model selection and apply 'No Free Lunch' rule."""
    model_dir.mkdir(parents=True, exist_ok=True)
    if not data_path.exists():
        raise FileNotFoundError(f"Financial dataset not found at {data_path}")

    df = pd.read_csv(data_path)
    X, y, feature_names = build_time_features(df)

    # Determine walk-forward evaluation window (supports both 10-row unit test fixtures and 48-month data)
    min_train = max(3, len(X) // 2)
    eval_X = X.iloc[min_train:]
    eval_y = y.iloc[min_train:].to_numpy(dtype=float)

    candidate_results: list[dict[str, Any]] = []

    # 1. Candidate 1: Baseline Rolling 3-month (evaluated on exact same out-of-sample window)
    b3_pred = eval_X["rolling_3_revenue"].to_numpy(dtype=float)
    b3_mae = float(mean_absolute_error(eval_y, b3_pred))
    b3_rmse = float(root_mean_squared_error(eval_y, b3_pred))
    candidate_results.append({
        "model_name": "Baseline_Rolling_3_Month",
        "type": "baseline",
        "mae_vnd": round(b3_mae, 0),
        "rmse_vnd": round(b3_rmse, 0),
        "relative_error_pct": round((b3_mae / max(1.0, float(eval_y.mean()))) * 100, 2),
        "best_params": {"window": 3},
    })

    # 2. Candidate 2: Baseline Last Month (evaluated on exact same out-of-sample window)
    b_last_pred = eval_X["lag_1_revenue"].to_numpy(dtype=float)
    b_last_mae = float(mean_absolute_error(eval_y, b_last_pred))
    b_last_rmse = float(root_mean_squared_error(eval_y, b_last_pred))
    candidate_results.append({
        "model_name": "Baseline_Last_Month",
        "type": "baseline",
        "mae_vnd": round(b_last_mae, 0),
        "rmse_vnd": round(b_last_rmse, 0),
        "relative_error_pct": round((b_last_mae / max(1.0, float(eval_y.mean()))) * 100, 2),
        "best_params": {"strategy": "last_month", "window": 1},
    })

    n_splits = min(3, max(2, len(X) - 2))
    tscv = TimeSeriesSplit(n_splits=n_splits)

    # 3. Candidate 3: Ridge Regression with TimeSeriesSplit + Walk-Forward OOS MAE
    ridge_grid = GridSearchCV(
        estimator=Pipeline([("scaler", StandardScaler()), ("model", Ridge())]),
        param_grid={"model__alpha": [0.1, 1.0, 10.0, 100.0]},
        scoring="neg_mean_absolute_error",
        cv=tscv,
        n_jobs=1,
        refit=True,
    )
    ridge_grid.fit(X.iloc[:min_train] if min_train >= 5 else X, y.iloc[:min_train] if min_train >= 5 else y)
    best_ridge_alpha = float(ridge_grid.best_params_["model__alpha"])
    _, ridge_oos_pred = _walk_forward_oos_predictions(
        X, y, lambda: Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=best_ridge_alpha))]), min_train
    )
    ridge_mae = float(mean_absolute_error(eval_y, ridge_oos_pred))
    ridge_rmse = float(root_mean_squared_error(eval_y, ridge_oos_pred))
    ridge_final = Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=best_ridge_alpha))]).fit(X, y)
    candidate_results.append({
        "model_name": "Ridge_Regression",
        "type": "ml",
        "mae_vnd": round(ridge_mae, 0),
        "rmse_vnd": round(ridge_rmse, 0),
        "relative_error_pct": round((ridge_mae / max(1.0, float(eval_y.mean()))) * 100, 2),
        "best_params": {"alpha": best_ridge_alpha},
    })

    # 4. Candidate 4: ElasticNet Regression with TimeSeriesSplit + Walk-Forward OOS MAE
    elastic_grid = GridSearchCV(
        estimator=Pipeline([("scaler", StandardScaler()), ("model", ElasticNet(max_iter=5000, random_state=42))]),
        param_grid={
            "model__alpha": [0.1, 1.0, 10.0],
            "model__l1_ratio": [0.2, 0.5, 0.8],
        },
        scoring="neg_mean_absolute_error",
        cv=tscv,
        n_jobs=1,
        refit=True,
    )
    elastic_grid.fit(X.iloc[:min_train] if min_train >= 5 else X, y.iloc[:min_train] if min_train >= 5 else y)
    best_en_alpha = float(elastic_grid.best_params_["model__alpha"])
    best_en_l1 = float(elastic_grid.best_params_["model__l1_ratio"])
    _, elastic_oos_pred = _walk_forward_oos_predictions(
        X,
        y,
        lambda: Pipeline([("scaler", StandardScaler()), ("model", ElasticNet(alpha=best_en_alpha, l1_ratio=best_en_l1, max_iter=5000, random_state=42))]),
        min_train,
    )
    elastic_mae = float(mean_absolute_error(eval_y, elastic_oos_pred))
    elastic_rmse = float(root_mean_squared_error(eval_y, elastic_oos_pred))
    elastic_final = Pipeline([
        ("scaler", StandardScaler()),
        ("model", ElasticNet(alpha=best_en_alpha, l1_ratio=best_en_l1, max_iter=5000, random_state=42)),
    ]).fit(X, y)
    candidate_results.append({
        "model_name": "ElasticNet_Regression",
        "type": "ml",
        "mae_vnd": round(elastic_mae, 0),
        "rmse_vnd": round(elastic_rmse, 0),
        "relative_error_pct": round((elastic_mae / max(1.0, float(eval_y.mean()))) * 100, 2),
        "best_params": {"alpha": best_en_alpha, "l1_ratio": best_en_l1},
    })

    candidate_results = sorted(candidate_results, key=lambda x: x["mae_vnd"])
    best_baseline = min([c for c in candidate_results if c["type"] == "baseline"], key=lambda x: x["mae_vnd"])
    best_candidate = candidate_results[0]

    if best_candidate["type"] == "ml" and best_candidate["mae_vnd"] < best_baseline["mae_vnd"]:
        selected_model_name = best_candidate["model_name"]
        selected_estimator: Any = ridge_final if selected_model_name == "Ridge_Regression" else elastic_final
        selection_reason = (
            f"Mô hình ML ({selected_model_name}) đánh bại Baseline ngoài mẫu (Walk-Forward) với MAE "
            f"{best_candidate['mae_vnd']:,} VNĐ < {best_baseline['mae_vnd']:,} VNĐ."
        )
    else:
        selected_model_name = best_baseline["model_name"]
        window_size = int(best_baseline["best_params"].get("window", 1))
        selected_estimator = BaselineRollingModel(window=window_size)
        selection_reason = (
            f"Theo nguyên tắc No Free Lunch: Chọn {selected_model_name} làm mô hình an toàn ngoài mẫu."
        )

    model_path = model_dir / "financial_forecast.pkl"
    selection_report_path = model_dir / "financial_model_selection_results.json"
    meta_path = model_dir / "financial_model_metadata.json"

    artifact = {
        "artifact_version": "2.0.0",
        "service": "NEKO Edu AI03 - Financial",
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "selected_model_name": selected_model_name,
        "forecast_model": selected_estimator,
        "feature_names": feature_names,
        "metrics": best_candidate,
        "no_free_lunch_applied": best_candidate["type"] == "baseline",
        "selection_reason": selection_reason,
        "all_candidates_evaluated": candidate_results,
    }
    joblib.dump(artifact, model_path)

    with open(selection_report_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "selected_model": selected_model_name,
                "selection_reason": selection_reason,
                "trained_at_utc": artifact["trained_at_utc"],
                "candidates": candidate_results,
            },
            f,
            indent=2,
            ensure_ascii=False,
        )

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "service": "AI03",
                "artifact_version": "2.0.0",
                "artifact_file": str(model_path.name),
                "selected_model": selected_model_name,
                "status": "ready",
                "metrics": best_candidate,
            },
            f,
            indent=2,
            ensure_ascii=False,
        )

    return artifact


if __name__ == "__main__":
    run_financial_model_selection()
