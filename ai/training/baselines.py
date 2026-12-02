from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from training.features import normalize_monthly_table


BASELINE_STRATEGIES = (
    "last_month",
    "drift",
    "rolling_3_month",
    "rolling_6_month",
    "wma_3_month",
    "wma_6_month",
    "seasonal_naive",
)


def baseline_prediction(history: pd.Series, strategy: str) -> float:
    if strategy not in BASELINE_STRATEGIES:
        raise ValueError(f"Unknown baseline strategy: {strategy}")
    if history.empty:
        raise ValueError("History must not be empty")
    if strategy == "last_month":
        return float(history.iloc[-1])
    if strategy == "drift":
        if len(history) < 2:
            raise ValueError("drift requires at least 2 months")
        return float(history.iloc[-1]) + (float(history.iloc[-1]) - float(history.iloc[0])) / float(len(history) - 1)
    if strategy == "rolling_3_month":
        if len(history) < 3:
            raise ValueError("rolling_3_month requires at least 3 months")
        return float(history.iloc[-3:].mean())
    if strategy == "rolling_6_month":
        if len(history) < 6:
            raise ValueError("rolling_6_month requires at least 6 months")
        return float(history.iloc[-6:].mean())
    if strategy == "wma_3_month":
        if len(history) < 3:
            raise ValueError("wma_3_month requires at least 3 months")
        weights = np.array([1, 2, 3], dtype=float)
        return float(np.dot(weights, history.iloc[-3:].astype(float)) / weights.sum())
    if strategy == "wma_6_month":
        if len(history) < 6:
            raise ValueError("wma_6_month requires at least 6 months")
        weights = np.array([1, 2, 3, 4, 5, 6], dtype=float)
        return float(np.dot(weights, history.iloc[-6:].astype(float)) / weights.sum())
    if len(history) < 12:
        raise ValueError("seasonal_naive requires at least 12 months")
    return float(history.iloc[-12])


def calculate_metrics(actual: np.ndarray, predicted: np.ndarray) -> dict:
    if len(actual) == 0 or len(actual) != len(predicted):
        raise ValueError("actual and predicted must have the same non-zero length")
    errors = actual.astype(float) - predicted.astype(float)
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(np.square(errors))))
    actual_total = float(np.sum(np.abs(actual)))
    wape = float(np.sum(np.abs(errors)) / actual_total) if actual_total else None
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "wape": round(wape, 4) if wape is not None else None,
    }


def walk_forward_evaluate(
    monthly: pd.DataFrame,
    strategy: str,
    minimum_train_months: int = 12,
) -> dict:
    data = normalize_monthly_table(monthly)
    if minimum_train_months < 1:
        raise ValueError("minimum_train_months must be positive")
    required_history = {
        "last_month": 1,
        "drift": 2,
        "rolling_3_month": 3,
        "rolling_6_month": 6,
        "wma_3_month": 3,
        "wma_6_month": 6,
        "seasonal_naive": 12,
    }.get(strategy)
    if required_history is None:
        raise ValueError(f"Unknown baseline strategy: {strategy}")
    start = max(minimum_train_months, required_history)
    if len(data) <= start:
        raise ValueError(f"At least {start + 1} months are required for evaluation")

    target = data["enrollment_count"].astype(float)
    predictions: list[float] = []
    actuals: list[float] = []
    points: list[dict] = []
    for index in range(start, len(data)):
        prediction = max(0.0, baseline_prediction(target.iloc[:index], strategy))
        actual = float(target.iloc[index])
        predictions.append(prediction)
        actuals.append(actual)
        points.append(
            {
                "month": str(data.iloc[index]["month"]),
                "actual": int(actual),
                "predicted": round(prediction, 4),
                "absolute_error": round(abs(actual - prediction), 4),
            }
        )
    return {
        "strategy": strategy,
        "minimum_train_months": start,
        "test_months": len(points),
        "metrics": calculate_metrics(np.array(actuals), np.array(predictions)),
        "predictions": points,
    }


def evaluate_all_baselines(
    monthly: pd.DataFrame, minimum_train_months: int = 12
) -> dict:
    normalized = normalize_monthly_table(monthly)
    results = {
        strategy: walk_forward_evaluate(
            normalized, strategy, minimum_train_months=minimum_train_months
        )
        for strategy in BASELINE_STRATEGIES
    }
    selected = min(
        results,
        key=lambda name: (
            results[name]["metrics"]["wape"]
            if results[name]["metrics"].get("wape") is not None
            else 999.0,
            results[name]["metrics"]["mae"],
            BASELINE_STRATEGIES.index(name),
        ),
    )
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_period": {
            "from": str(normalized.iloc[0]["month"]),
            "to": str(normalized.iloc[-1]["month"]),
            "months": int(len(normalized)),
        },
        "selection_metric": "wape",
        "selected_strategy": selected,
        "results": results,
    }


def write_baseline_report(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

