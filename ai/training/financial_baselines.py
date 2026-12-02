# filepath: training/financial_baselines.py
"""Baseline forecasting strategies for NEKO Edu AI03 financial forecasting.

Includes explicit 'drift' (linear trend extrapolation) and 'seasonal_naive' (12-month YoY)
alongside moving-average baselines so ML/Hybrid candidates are rigorously benchmarked
against simple trend extrapolation across 48 months (12 validation + 12 test periods).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from training.financial_features import MONTH_COLUMN, TARGET_COLUMN, normalize_financial_table


FINANCIAL_BASELINE_STRATEGIES = (
    "last_month",
    "drift",
    "rolling_3",
    "rolling_6",
    "wma_3",
    "seasonal_naive",
)

MINIMUM_HISTORY: dict[str, int] = {
    "last_month": 1,
    "drift": 2,
    "rolling_3": 3,
    "rolling_6": 6,
    "wma_3": 3,
    "seasonal_naive": 12,
}


def financial_baseline_prediction(history: pd.Series, strategy: str, step: int = 1) -> float:
    """Return a point forecast using *history* and the named *strategy*."""
    if strategy not in FINANCIAL_BASELINE_STRATEGIES:
        raise ValueError(f"Unknown financial baseline strategy: {strategy!r}")
    if history.empty:
        raise ValueError("History must not be empty")
    min_len = MINIMUM_HISTORY[strategy]
    if len(history) < min_len:
        raise ValueError(
            f"{strategy} requires at least {min_len} history months; got {len(history)}"
        )
    if strategy == "last_month":
        return float(history.iloc[-1])
    if strategy == "drift":
        slope = (float(history.iloc[-1]) - float(history.iloc[0])) / float(len(history) - 1)
        return float(history.iloc[-1]) + slope * float(step)
    if strategy == "rolling_3":
        return float(history.iloc[-3:].mean())
    if strategy == "rolling_6":
        return float(history.iloc[-6:].mean())
    if strategy == "wma_3":
        weights = np.array([1.0, 2.0, 3.0])
        return float(np.dot(weights, history.iloc[-3:].to_numpy(dtype=float)) / weights.sum())
    # seasonal_naive
    return float(history.iloc[-12])


def calculate_financial_metrics(actual: np.ndarray, predicted: np.ndarray) -> dict:
    """Compute MAE, RMSE, and WAPE."""
    if len(actual) == 0 or len(actual) != len(predicted):
        raise ValueError("actual and predicted must have the same non-zero length")
    errors = actual.astype(float) - predicted.astype(float)
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(np.square(errors))))
    actual_total = float(np.sum(np.abs(actual)))
    wape = float(np.sum(np.abs(errors)) / actual_total) if actual_total else None
    return {
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "wape": round(wape, 4) if wape is not None else None,
    }


def walk_forward_financial_evaluate(
    monthly: pd.DataFrame,
    strategy: str,
    minimum_train_months: int | None = None,
    end_index: int | None = None,
) -> dict:
    """Expanding-window walk-forward evaluation for a single baseline strategy."""
    data = normalize_financial_table(monthly)
    if strategy not in FINANCIAL_BASELINE_STRATEGIES:
        raise ValueError(f"Unknown financial baseline strategy: {strategy!r}")

    req_min = MINIMUM_HISTORY[strategy]
    start = req_min if minimum_train_months is None else max(req_min, minimum_train_months)
    end = len(data) if end_index is None else min(end_index, len(data))
    if end <= start:
        raise ValueError(
            f"At least {start + 1} months are required for {strategy} evaluation (got {end})"
        )

    target = data[TARGET_COLUMN].astype(float)
    predictions: list[float] = []
    actuals: list[float] = []
    points: list[dict] = []

    for index in range(start, end):
        prediction = max(0.0, financial_baseline_prediction(target.iloc[:index], strategy))
        actual = float(target.iloc[index])
        predictions.append(prediction)
        actuals.append(actual)
        points.append(
            {
                "month": str(data.iloc[index][MONTH_COLUMN]),
                "actual": round(actual, 2),
                "predicted": round(prediction, 2),
                "absolute_error": round(abs(actual - prediction), 2),
            }
        )

    return {
        "strategy": strategy,
        "minimum_train_months": start,
        "test_months": len(points),
        "metrics": calculate_financial_metrics(np.array(actuals), np.array(predictions)),
        "predictions": points,
    }


def evaluate_all_financial_baselines(
    monthly: pd.DataFrame, minimum_train_months: int = 12
) -> dict:
    """Evaluate all financial baseline strategies (including Drift & Seasonal Naive) by WAPE/MAE."""
    normalized = normalize_financial_table(monthly)
    results = {
        strategy: walk_forward_financial_evaluate(
            normalized, strategy, minimum_train_months=minimum_train_months
        )
        for strategy in FINANCIAL_BASELINE_STRATEGIES
    }
    selected = min(
        results,
        key=lambda name: (
            results[name]["metrics"]["wape"]
            if results[name]["metrics"].get("wape") is not None
            else 999.0,
            results[name]["metrics"]["mae"],
        ),
    )

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_period": {
            "from": str(normalized.iloc[0][MONTH_COLUMN]),
            "to": str(normalized.iloc[-1][MONTH_COLUMN]),
            "months": int(len(normalized)),
        },
        "selection_metric": "wape",
        "selected_strategy": selected,
        "results": results,
    }


def write_financial_baseline_report(report: dict, path: Path) -> None:
    """Write baseline report JSON to *path*, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
