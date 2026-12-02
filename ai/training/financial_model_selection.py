# filepath: training/financial_model_selection.py
"""ML & Hybrid model selection for NEKO Edu AI03 financial forecasting (48-Month Multi-Year).

Upgrades:
- Full 48-month series (24 initial train months + 12 validation months + 12 test months).
- 12 out-of-sample test periods (eliminating the 3-test-period small-sample limitation).
- Explicit head-to-head benchmark against Drift (linear trend extrapolation), Seasonal Naive,
  Last Month, Rolling 3/6, and WMA-3.
- Candidates: Ridge, ElasticNet, HuberRegressor, RandomForest, GradientBoosting, and
  Hybrid Driver + Regularized Seasonal ML.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
from sklearn.base import RegressorMixin
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
    StackingRegressor,
    VotingRegressor,
)
from sklearn.linear_model import ElasticNet, HuberRegressor, PoissonRegressor, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from training.financial_baselines import (
    FINANCIAL_BASELINE_STRATEGIES,
    calculate_financial_metrics,
    walk_forward_financial_evaluate,
)
from training.financial_features import (
    FEATURE_COLUMNS,
    MONTH_COLUMN,
    TARGET_COLUMN,
    create_financial_features,
    normalize_financial_table,
)


RANDOM_STATE = 42


@dataclass(frozen=True)
class FinancialCandidate:
    """Descriptor for one ML candidate model."""

    name: str
    family: str
    parameters: dict
    factory: Callable[[], RegressorMixin]


def financial_candidate_registry() -> list[FinancialCandidate]:
    """Return all ML candidate models for the 48-month financial forecasting task."""
    candidates: list[FinancialCandidate] = []

    for alpha in (0.5, 1.0, 5.0, 10.0, 50.0):
        candidates.append(
            FinancialCandidate(
                name=f"ridge_alpha_{str(alpha).replace('.', '_')}",
                family="ridge",
                parameters={"alpha": alpha},
                factory=lambda alpha=alpha: Pipeline(
                    [("scale", StandardScaler()), ("model", Ridge(alpha=alpha))]
                ),
            )
        )

    for alpha, l1 in ((0.5, 0.3), (1.0, 0.5), (5.0, 0.5), (10.0, 0.7)):
        candidates.append(
            FinancialCandidate(
                name=f"elasticnet_a_{str(alpha).replace('.', '_')}_l1_{str(l1).replace('.', '_')}",
                family="elasticnet",
                parameters={"alpha": alpha, "l1_ratio": l1},
                factory=lambda alpha=alpha, l1=l1: Pipeline(
                    [
                        ("scale", StandardScaler()),
                        ("model", ElasticNet(alpha=alpha, l1_ratio=l1, max_iter=5000, random_state=RANDOM_STATE)),
                    ]
                ),
            )
        )

    for alpha in (0.1, 1.0, 10.0):
        candidates.append(
            FinancialCandidate(
                name=f"huber_alpha_{str(alpha).replace('.', '_')}",
                family="huber",
                parameters={"alpha": alpha, "epsilon": 1.35},
                factory=lambda alpha=alpha: Pipeline(
                    [("scale", StandardScaler()), ("model", HuberRegressor(alpha=alpha, max_iter=2000))]
                ),
            )
        )

    for max_depth in (2, 3, 4):
        candidates.append(
            FinancialCandidate(
                name=f"random_forest_depth_{max_depth}",
                family="random_forest",
                parameters={"n_estimators": 200, "max_depth": max_depth, "min_samples_leaf": 3},
                factory=lambda max_depth=max_depth: RandomForestRegressor(
                    n_estimators=200,
                    max_depth=max_depth,
                    min_samples_leaf=3,
                    random_state=RANDOM_STATE,
                    n_jobs=1,
                ),
            )
        )

    for lr, depth in ((0.05, 2), (0.08, 2), (0.1, 3)):
        candidates.append(
            FinancialCandidate(
                name=f"gradient_boosting_lr_{str(lr).replace('.', '_')}_depth_{depth}",
                family="gradient_boosting",
                parameters={"n_estimators": 150, "learning_rate": lr, "max_depth": depth, "min_samples_leaf": 3, "subsample": 0.85},
                factory=lambda lr=lr, depth=depth: GradientBoostingRegressor(
                    n_estimators=150,
                    learning_rate=lr,
                    max_depth=depth,
                    min_samples_leaf=3,
                    subsample=0.85,
                    n_iter_no_change=15,
                    validation_fraction=0.15,
                    loss="huber",
                    random_state=RANDOM_STATE,
                ),
            )
        )

    for alpha in (1.0, 10.0):
        candidates.append(
            FinancialCandidate(
                name=f"poisson_alpha_{str(alpha).replace('.', '_')}",
                family="poisson",
                parameters={"alpha": alpha},
                factory=lambda alpha=alpha: Pipeline(
                    [("scale", StandardScaler()), ("model", PoissonRegressor(alpha=alpha, max_iter=2000))]
                ),
            )
        )

    for lr, depth in ((0.05, 2), (0.08, 3)):
        candidates.append(
            FinancialCandidate(
                name=f"hist_gb_lr_{str(lr).replace('.', '_')}_depth_{depth}",
                family="hist_gradient_boosting",
                parameters={"learning_rate": lr, "max_depth": depth, "min_samples_leaf": 4, "l2_regularization": 1.0},
                factory=lambda lr=lr, depth=depth: HistGradientBoostingRegressor(
                    learning_rate=lr,
                    max_depth=depth,
                    min_samples_leaf=4,
                    l2_regularization=1.0,
                    early_stopping=True,
                    max_iter=150,
                    random_state=RANDOM_STATE,
                ),
            )
        )

    for w_r, w_p, w_h in ((3, 1, 1), (4, 1, 1), (2, 2, 1)):
        candidates.append(
            FinancialCandidate(
                name=f"voting_ridge_poisson_histgb_{w_r}_{w_p}_{w_h}",
                family="voting_ensemble",
                parameters={"weights": [w_r, w_p, w_h]},
                factory=lambda w_r=w_r, w_p=w_p, w_h=w_h: VotingRegressor(
                    estimators=[
                        ("ridge", Pipeline([("scale", StandardScaler()), ("model", Ridge(alpha=0.5))])),
                        ("poisson", Pipeline([("scale", StandardScaler()), ("model", PoissonRegressor(alpha=1.0, max_iter=2000))])),
                        ("histgb", HistGradientBoostingRegressor(learning_rate=0.05, max_depth=2, min_samples_leaf=4, l2_regularization=1.0, early_stopping=True, max_iter=120, random_state=RANDOM_STATE)),
                    ],
                    weights=[w_r, w_p, w_h],
                ),
            )
        )

    candidates.append(
        FinancialCandidate(
            name="stacking_ridge_poisson_histgb",
            family="stacking_ensemble",
            parameters={"final_alpha": 1.0},
            factory=lambda: StackingRegressor(
                estimators=[
                    ("ridge", Pipeline([("scale", StandardScaler()), ("model", Ridge(alpha=0.5))])),
                    ("poisson", Pipeline([("scale", StandardScaler()), ("model", PoissonRegressor(alpha=1.0, max_iter=2000))])),
                    ("histgb", HistGradientBoostingRegressor(learning_rate=0.05, max_depth=2, min_samples_leaf=4, l2_regularization=1.0, early_stopping=True, max_iter=120, random_state=RANDOM_STATE)),
                ],
                final_estimator=Ridge(alpha=1.0),
                cv=3,
            ),
        )
    )

    return candidates


def walk_forward_ml_evaluate(
    monthly: pd.DataFrame,
    candidate: FinancialCandidate,
    start_index: int,
    end_index: int | None = None,
    blend_driver_weight: float = 0.0,
) -> dict:
    """Walk-forward evaluation of one ML (or Hybrid ML + Driver) candidate."""
    data = normalize_financial_table(monthly)
    features = create_financial_features(data)
    end = len(features) if end_index is None else min(end_index, len(features))

    min_start = 13 if len(features) >= 24 else 6
    feat_cols = list(FEATURE_COLUMNS) if len(features) >= 24 else [
        c for c in FEATURE_COLUMNS if c != "lag_12_revenue"
    ]
    if not (min_start <= start_index < end <= len(features)):
        raise ValueError(
            f"Invalid walk-forward window: start={start_index}, end={end}, total={len(features)}"
        )

    predictions: list[float] = []
    actuals: list[float] = []
    points: list[dict] = []

    for index in range(start_index, end):
        train = features.iloc[:index].dropna(subset=feat_cols)
        if train.empty:
            raise ValueError("No complete feature rows available for training")
        test_row = features.iloc[[index]]
        if test_row[feat_cols].isna().any(axis=None):
            continue

        estimator = candidate.factory()
        estimator.fit(train[feat_cols], train[TARGET_COLUMN])
        ml_pred = max(0.0, float(estimator.predict(test_row[feat_cols])[0]))
        if blend_driver_weight > 0.0 and "driver_pred" in test_row.columns and pd.notna(test_row["driver_pred"].iloc[0]):
            drv_pred = max(0.0, float(test_row["driver_pred"].iloc[0]))
            prediction = (1.0 - blend_driver_weight) * ml_pred + blend_driver_weight * drv_pred
        else:
            prediction = ml_pred

        actual = float(test_row[TARGET_COLUMN].iloc[0])
        predictions.append(prediction)
        actuals.append(actual)
        points.append(
            {
                "month": str(test_row[MONTH_COLUMN].iloc[0]),
                "actual": round(actual, 2),
                "predicted": round(prediction, 2),
                "absolute_error": round(abs(actual - prediction), 2),
            }
        )

    if not predictions:
        raise ValueError("No valid evaluation points produced")

    return {
        "candidate": candidate.name if blend_driver_weight <= 0 else f"hybrid_{candidate.name}",
        "family": candidate.family if blend_driver_weight <= 0 else f"hybrid_{candidate.family}",
        "parameters": {**candidate.parameters, "driver_weight": blend_driver_weight},
        "test_months": len(points),
        "metrics": calculate_financial_metrics(np.array(actuals), np.array(predictions)),
        "predictions": points,
    }


def select_financial_candidate(
    monthly: pd.DataFrame,
    start_index: int = 24,
    end_index: int | None = 36,
    candidates: list[FinancialCandidate] | None = None,
) -> tuple[FinancialCandidate, float, dict[str, dict]]:
    """Select the ML / Hybrid candidate with the lowest validation WAPE (then MAE)."""
    registry = financial_candidate_registry() if candidates is None else candidates
    if not registry:
        raise ValueError("At least one candidate is required")

    actual_end = end_index if (end_index is not None and end_index <= len(monthly)) else len(monthly)
    actual_start = start_index if start_index < actual_end else max(6, actual_end // 2)

    results: dict[str, dict] = {}
    meta_map: dict[str, tuple[FinancialCandidate, float]] = {}

    for c in registry:
        pure_res = walk_forward_ml_evaluate(monthly, c, actual_start, actual_end, blend_driver_weight=0.0)
        results[c.name] = pure_res
        meta_map[c.name] = (c, 0.0)

        hyb_name = f"hybrid_{c.name}"
        hyb_res = walk_forward_ml_evaluate(monthly, c, actual_start, actual_end, blend_driver_weight=0.35)
        results[hyb_name] = hyb_res
        meta_map[hyb_name] = (c, 0.35)

    best_key = min(
        results,
        key=lambda name: (
            results[name]["metrics"]["wape"] if results[name]["metrics"].get("wape") is not None else 999.0,
            results[name]["metrics"]["mae"],
            results[name]["metrics"]["rmse"],
            name,
        ),
    )
    best_cand, best_drv_w = meta_map[best_key]
    return best_cand, best_drv_w, results


def compare_ml_vs_baselines(
    monthly: pd.DataFrame,
    best_candidate: FinancialCandidate,
    test_start_index: int = 36,
    blend_driver_weight: float = 0.35,
) -> dict:
    """Compare best validation candidate against ALL baselines (including Drift) on the 12-month test set."""
    ml_result = walk_forward_ml_evaluate(
        monthly,
        best_candidate,
        test_start_index,
        len(monthly),
        blend_driver_weight=blend_driver_weight,
    )
    pure_ml_result = walk_forward_ml_evaluate(
        monthly,
        best_candidate,
        test_start_index,
        len(monthly),
        blend_driver_weight=0.0,
    )
    baseline_results = {
        s: walk_forward_financial_evaluate(monthly, s, minimum_train_months=test_start_index)
        for s in FINANCIAL_BASELINE_STRATEGIES
    }

    cand_label = f"ml:{ml_result['candidate']}"
    options: dict[str, dict] = {
        cand_label: ml_result["metrics"],
        f"ml:{pure_ml_result['candidate']}": pure_ml_result["metrics"],
    }
    for name, res in baseline_results.items():
        options[f"baseline:{name}"] = res["metrics"]

    winner = min(
        options,
        key=lambda n: (
            options[n]["wape"] if options[n].get("wape") is not None else 999.0,
            options[n]["mae"],
            options[n]["rmse"],
            n,
        ),
    )
    drift_wape = baseline_results["drift"]["metrics"]["wape"]
    winner_wape = options[winner]["wape"]

    return {
        "selected_ml_candidate": ml_result if options[cand_label]["wape"] <= pure_ml_result["metrics"]["wape"] else pure_ml_result,
        "pure_ml_candidate": pure_ml_result,
        "baseline_results": baseline_results,
        "production_winner": winner,
        "production_metrics": options[winner],
        "ml_beats_best_baseline": winner.startswith("ml:"),
        "ml_beats_drift": bool(winner_wape is not None and drift_wape is not None and winner_wape < drift_wape),
        "drift_metrics": baseline_results["drift"]["metrics"],
    }


def fit_financial_estimator(
    monthly: pd.DataFrame, candidate: FinancialCandidate
) -> tuple[RegressorMixin, list[str]]:
    """Train *candidate* on all available complete-feature rows."""
    features = create_financial_features(normalize_financial_table(monthly))
    feat_cols = list(FEATURE_COLUMNS) if len(features) >= 24 else [
        c for c in FEATURE_COLUMNS if c != "lag_12_revenue"
    ]
    train = features.dropna(subset=feat_cols)
    if train.empty:
        raise ValueError("No complete feature rows for final training")
    estimator = candidate.factory()
    estimator.fit(train[feat_cols], train[TARGET_COLUMN])
    return estimator, feat_cols


def atomic_json_dump_financial(payload: dict, path: Path) -> None:
    """Write *payload* to *path* atomically as JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
