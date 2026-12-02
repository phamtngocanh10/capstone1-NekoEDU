from __future__ import annotations

import hashlib
import json
import platform
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import RegressorMixin
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
    StackingRegressor,
    VotingRegressor,
)
from sklearn.linear_model import PoissonRegressor, Ridge, TweedieRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from training.baselines import (
    BASELINE_STRATEGIES,
    baseline_prediction,
    calculate_metrics,
    walk_forward_evaluate,
)
from training.features import (
    VIETNAM_TET_MONTHS,
    create_forecast_features,
    normalize_monthly_table,
)


FEATURE_COLUMNS = (
    "lag_1",
    "lag_2",
    "lag_3",
    "rolling_mean_3",
    "rolling_mean_6",
    "lag_12",
    "month_sin",
    "month_cos",
    "lead_count_lag_1",
    "lead_rolling_3",
    "open_pipeline_leads",
    "trailing_conversion_rate_3m",
    "is_summer_intake",
    "is_back_to_school",
    "is_tet_month",
    "is_year_end_dip",
    "tet_shifted_lag_12",
)
TARGET_COLUMN = "enrollment_count"
RANDOM_STATE = 42


@dataclass(frozen=True)
class Candidate:
    name: str
    family: str
    parameters: dict
    factory: Callable[[], RegressorMixin]


def candidate_registry(include_ensembles: bool = False) -> list[Candidate]:
    candidates: list[Candidate] = []
    for alpha in (0.1, 1.0, 10.0, 100.0):
        candidates.append(
            Candidate(
                name=f"ridge_alpha_{str(alpha).replace('.', '_')}",
                family="ridge",
                parameters={"alpha": alpha},
                factory=lambda alpha=alpha: Pipeline(
                    [
                        ("scale", StandardScaler()),
                        ("model", Ridge(alpha=alpha)),
                    ]
                ),
            )
        )
    for alpha in (0.1, 1.0, 10.0):
        candidates.append(
            Candidate(
                name=f"poisson_alpha_{str(alpha).replace('.', '_')}",
                family="poisson",
                parameters={"alpha": alpha},
                factory=lambda alpha=alpha: Pipeline(
                    [
                        ("scale", StandardScaler()),
                        (
                            "model",
                            PoissonRegressor(alpha=alpha, max_iter=2000),
                        ),
                    ]
                ),
            )
        )
    for power in (1.5, 1.8):
        for alpha in (1.0, 5.0, 10.0):
            candidates.append(
                Candidate(
                    name=(
                        f"tweedie_power_{str(power).replace('.', '_')}"
                        f"_alpha_{str(alpha).replace('.', '_')}"
                    ),
                    family="tweedie",
                    parameters={"power": power, "alpha": alpha},
                    factory=lambda power=power, alpha=alpha: Pipeline(
                        [
                            ("scale", StandardScaler()),
                            (
                                "model",
                                TweedieRegressor(
                                    power=power, alpha=alpha, max_iter=2000
                                ),
                            ),
                        ]
                    ),
                )
            )
    for max_depth in (2, 3, 5):
        depth_name = str(max_depth)
        candidates.append(
            Candidate(
                name=f"random_forest_depth_{depth_name}",
                family="random_forest",
                parameters={
                    "n_estimators": 300,
                    "max_depth": max_depth,
                    "min_samples_leaf": 3,
                },
                factory=lambda max_depth=max_depth: RandomForestRegressor(
                    n_estimators=300,
                    max_depth=max_depth,
                    min_samples_leaf=3,
                    random_state=RANDOM_STATE,
                    n_jobs=1,
                ),
            )
        )
    for learning_rate, max_depth in ((0.03, 1), (0.05, 2), (0.1, 1), (0.1, 2)):
        candidates.append(
            Candidate(
                name=(
                    f"gradient_boosting_lr_{str(learning_rate).replace('.', '_')}"
                    f"_depth_{max_depth}"
                ),
                family="gradient_boosting",
                parameters={
                    "n_estimators": 150,
                    "learning_rate": learning_rate,
                    "max_depth": max_depth,
                    "min_samples_leaf": 3,
                    "subsample": 0.85,
                    "loss": "huber",
                },
                factory=lambda learning_rate=learning_rate, max_depth=max_depth: (
                    GradientBoostingRegressor(
                        n_estimators=150,
                        learning_rate=learning_rate,
                        max_depth=max_depth,
                        min_samples_leaf=3,
                        subsample=0.85,
                        n_iter_no_change=15,
                        validation_fraction=0.15,
                        loss="huber",
                        random_state=RANDOM_STATE,
                    )
                ),
            )
        )
    if include_ensembles:
        for lr, depth in ((0.05, 2), (0.08, 3)):
            candidates.append(
                Candidate(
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
        for w_p, w_h, w_r in ((2, 1, 1), (2, 1, 2), (3, 1, 1)):
            candidates.append(
                Candidate(
                    name=f"voting_poisson_histgb_ridge_{w_p}_{w_h}_{w_r}",
                    family="voting_ensemble",
                    parameters={"weights": [w_p, w_h, w_r]},
                    factory=lambda w_p=w_p, w_h=w_h, w_r=w_r: VotingRegressor(
                        estimators=[
                            ("poisson", Pipeline([("s", StandardScaler()), ("m", PoissonRegressor(alpha=1.0, max_iter=2000))])),
                            ("histgb", HistGradientBoostingRegressor(learning_rate=0.05, max_depth=2, min_samples_leaf=4, l2_regularization=1.0, early_stopping=True, max_iter=120, random_state=RANDOM_STATE)),
                            ("ridge", Pipeline([("s", StandardScaler()), ("m", Ridge(alpha=10.0))])),
                        ],
                        weights=[w_p, w_h, w_r],
                    ),
                )
            )
        candidates.append(
            Candidate(
                name="stacking_poisson_histgb_ridge",
                family="stacking_ensemble",
                parameters={"final_alpha": 5.0},
                factory=lambda: StackingRegressor(
                    estimators=[
                        ("poisson", Pipeline([("s", StandardScaler()), ("m", PoissonRegressor(alpha=1.0, max_iter=2000))])),
                        ("histgb", HistGradientBoostingRegressor(learning_rate=0.05, max_depth=2, min_samples_leaf=4, l2_regularization=1.0, early_stopping=True, max_iter=120, random_state=RANDOM_STATE)),
                        ("ridge", Pipeline([("s", StandardScaler()), ("m", Ridge(alpha=10.0))])),
                    ],
                    final_estimator=Ridge(alpha=5.0),
                    cv=3,
                ),
            )
        )
    return candidates


def validate_split_points(
    total_months: int, validation_start: int, test_start: int
) -> None:
    if validation_start < 13:
        raise ValueError("validation_start must leave at least 13 history months")
    if not validation_start < test_start < total_months:
        raise ValueError(
            "Split points must satisfy validation_start < test_start < total_months"
        )


def walk_forward_model_evaluate(
    monthly: pd.DataFrame,
    candidate: Candidate,
    start_index: int,
    end_index: int | None = None,
) -> dict:
    normalized = normalize_monthly_table(monthly)
    features = create_forecast_features(normalized)
    end = len(features) if end_index is None else end_index
    if not 13 <= start_index < end <= len(features):
        raise ValueError("Invalid walk-forward evaluation window")

    predictions: list[float] = []
    actuals: list[float] = []
    points: list[dict] = []
    for index in range(start_index, end):
        train = features.iloc[:index].dropna(subset=list(FEATURE_COLUMNS))
        if train.empty:
            raise ValueError("No complete feature rows are available for training")
        test = features.iloc[[index]]
        if test[list(FEATURE_COLUMNS)].isna().any(axis=None):
            raise ValueError("Evaluation row contains incomplete features")

        estimator = candidate.factory()
        estimator.fit(train[list(FEATURE_COLUMNS)], train[TARGET_COLUMN])
        raw_prediction = float(estimator.predict(test[list(FEATURE_COLUMNS)])[0])
        prediction = max(0.0, raw_prediction)
        actual = float(test[TARGET_COLUMN].iloc[0])
        predictions.append(prediction)
        actuals.append(actual)
        points.append(
            {
                "month": str(test["month"].iloc[0]),
                "actual": int(actual),
                "predicted": round(prediction, 4),
                "absolute_error": round(abs(actual - prediction), 4),
            }
        )

    return {
        "candidate": candidate.name,
        "family": candidate.family,
        "parameters": candidate.parameters,
        "test_months": len(points),
        "metrics": calculate_metrics(np.array(actuals), np.array(predictions)),
        "predictions": points,
    }


def select_candidate_on_validation(
    monthly: pd.DataFrame,
    validation_start: int,
    test_start: int,
    candidates: list[Candidate] | None = None,
) -> tuple[Candidate, dict[str, dict]]:
    registry = candidate_registry() if candidates is None else candidates
    if not registry:
        raise ValueError("At least one candidate is required")
    results = {
        candidate.name: walk_forward_model_evaluate(
            monthly, candidate, validation_start, test_start
        )
        for candidate in registry
    }
    selected_name = min(
        results,
        key=lambda name: (
            results[name]["metrics"]["wape"]
            if results[name]["metrics"].get("wape") is not None
            else 999.0,
            results[name]["metrics"]["mae"],
            results[name]["metrics"]["rmse"],
            name,
        ),
    )
    selected = next(item for item in registry if item.name == selected_name)
    return selected, results


def compare_on_test(
    monthly: pd.DataFrame, selected: Candidate, test_start: int
) -> dict:
    selected_result = walk_forward_model_evaluate(
        monthly, selected, test_start, len(monthly)
    )
    baseline_results = {
        strategy: walk_forward_evaluate(
            monthly, strategy, minimum_train_months=test_start
        )
        for strategy in BASELINE_STRATEGIES
    }
    options = {
        f"ml:{selected.name}": selected_result["metrics"],
        **{
            f"baseline:{name}": result["metrics"]
            for name, result in baseline_results.items()
        },
    }
    production = min(
        options,
        key=lambda name: (
            options[name]["wape"] if options[name].get("wape") is not None else 999.0,
            options[name]["mae"],
            options[name]["rmse"],
            name,
        ),
    )
    return {
        "selected_ml_candidate": selected_result,
        "baseline_results": baseline_results,
        "production_winner": production,
        "production_metrics": options[production],
        "ml_beats_best_baseline": production.startswith("ml:"),
    }


def fit_final_estimator(monthly: pd.DataFrame, candidate: Candidate) -> RegressorMixin:
    features = create_forecast_features(monthly)
    train = features.dropna(subset=list(FEATURE_COLUMNS))
    if train.empty:
        raise ValueError("No complete rows are available for final training")
    estimator = candidate.factory()
    estimator.fit(train[list(FEATURE_COLUMNS)], train[TARGET_COLUMN])
    return estimator


def feature_row_from_values(
    target: pd.Series,
    next_period: pd.Period,
    lead_series: pd.Series | None = None,
    open_pipeline_series: pd.Series | None = None,
    cohort_enrolled_series: pd.Series | None = None,
    resolved_series: pd.Series | None = None,
) -> pd.DataFrame:
    """Feature row for ``next_period`` from the (possibly fractional) history."""
    target = target.astype(float).reset_index(drop=True)
    if len(target) < 12:
        raise ValueError("At least 12 months are required for the next forecast")

    if lead_series is not None and len(lead_series) >= 3:
        leads = lead_series.astype(float).reset_index(drop=True)
        lead_lag_1 = float(leads.iloc[-1])
        lead_roll_3 = float(leads.iloc[-3:].mean())
    else:
        lead_lag_1 = 0.0
        lead_roll_3 = 0.0

    if open_pipeline_series is not None and len(open_pipeline_series) >= 1:
        open_pipe = float(open_pipeline_series.astype(float).iloc[-1])
    else:
        open_pipe = 0.0

    if (
        cohort_enrolled_series is not None
        and resolved_series is not None
        and len(cohort_enrolled_series) >= 1
        and len(resolved_series) >= 1
    ):
        ce_sum = float(cohort_enrolled_series.astype(float).iloc[-3:].sum())
        res_sum = float(resolved_series.astype(float).iloc[-3:].sum())
        trailing_conv = ce_sum / res_sum if res_sum > 0 else 0.5
    else:
        trailing_conv = 0.5

    next_month_str = str(next_period)
    m = int(next_period.month)
    is_cur_tet = next_month_str in VIETNAM_TET_MONTHS
    was_lag12_tet = str(next_period - 12) in VIETNAM_TET_MONTHS
    is_post_tet = str(next_period - 1) in VIETNAM_TET_MONTHS

    raw_lag_12 = float(target.iloc[-12])
    if is_cur_tet and not was_lag12_tet:
        tet_adj_12 = float(target.iloc[-13]) if len(target) >= 13 else raw_lag_12 * 0.55
    elif (not is_cur_tet) and was_lag12_tet:
        tet_adj_12 = float(target.iloc[-11])
    else:
        tet_adj_12 = raw_lag_12

    exp_yield = open_pipe * trailing_conv * (0.50 if is_cur_tet else 1.0)

    return pd.DataFrame(
        [
            {
                "lag_1": float(target.iloc[-1]),
                "lag_2": float(target.iloc[-2]),
                "lag_3": float(target.iloc[-3]),
                "rolling_mean_3": float(target.iloc[-3:].mean()),
                "rolling_mean_6": float(target.iloc[-6:].mean()),
                "lag_12": raw_lag_12,
                "month_sin": float(np.sin(2 * np.pi * m / 12)),
                "month_cos": float(np.cos(2 * np.pi * m / 12)),
                "lead_count_lag_1": lead_lag_1,
                "lead_rolling_3": lead_roll_3,
                "open_pipeline_leads": open_pipe,
                "trailing_conversion_rate_3m": trailing_conv,
                "is_summer_intake": float(m in (5, 6, 7)),
                "is_back_to_school": float(m in (8, 9, 10)),
                "is_tet_month": float(is_cur_tet),
                "is_year_end_dip": float(m in (12, 1)),
                "tet_shifted_lag_12": tet_adj_12,
            }
        ],
        columns=FEATURE_COLUMNS,
    )


def next_feature_row(monthly: pd.DataFrame) -> pd.DataFrame:
    normalized = normalize_monthly_table(monthly)
    next_period = pd.Period(normalized.iloc[-1]["month"], freq="M") + 1
    return feature_row_from_values(
        normalized[TARGET_COLUMN],
        next_period,
        lead_series=normalized["lead_count"] if "lead_count" in normalized else None,
        open_pipeline_series=(
            normalized["open_pipeline_end"]
            if "open_pipeline_end" in normalized
            else None
        ),
        cohort_enrolled_series=(
            normalized["cohort_enrolled_count"]
            if "cohort_enrolled_count" in normalized
            else None
        ),
        resolved_series=(
            normalized["resolved_count"] if "resolved_count" in normalized else None
        ),
    )


def predict_next_from_artifact(artifact: dict) -> dict:
    strategy = artifact.get("production_strategy")
    history = pd.DataFrame(artifact.get("monthly_history", []))
    normalized = normalize_monthly_table(history)
    next_month = str(pd.Period(normalized.iloc[-1]["month"], freq="M") + 1)
    if not isinstance(strategy, str):
        raise ValueError("Artifact does not define a production strategy")
    if strategy.startswith("baseline:"):
        baseline_name = strategy.split(":", 1)[1]
        prediction = baseline_prediction(
            normalized[TARGET_COLUMN].astype(float), baseline_name
        )
    elif strategy.startswith("ml:"):
        estimator = artifact.get("estimator")
        if estimator is None:
            raise ValueError("ML artifact does not contain a fitted estimator")
        prediction = float(estimator.predict(next_feature_row(normalized))[0])
    else:
        raise ValueError(f"Unknown production strategy: {strategy}")
    prediction = max(0.0, float(prediction))
    return {
        "month": next_month,
        "predicted_enrollments": round(prediction, 4),
        "strategy": strategy,
    }


def monthly_fingerprint(monthly: pd.DataFrame) -> str:
    normalized = normalize_monthly_table(monthly)
    content = normalized.to_csv(index=False, lineterminator="\n").encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def should_promote(new_metadata: dict, existing_metadata: dict | None) -> bool:
    if existing_metadata is None:
        return True
    new_wape = new_metadata["production_metrics"].get("wape")
    old_wape = existing_metadata.get("production_metrics", {}).get("wape")
    if new_wape is not None and old_wape is not None:
        return new_wape <= old_wape
    new_mae = new_metadata["production_metrics"]["mae"]
    old_mae = existing_metadata.get("production_metrics", {}).get("mae")
    if old_mae is None:
        return True
    return new_mae <= old_mae


def existing_mae_on_current_window(
    existing_metadata: dict | None,
    monthly: pd.DataFrame,
    report: dict,
    test_start: int,
) -> float | None:
    """MAE of the stored production strategy on the *current* test window.

    The stored MAE was measured on an older test window, so it is not comparable
    with a new MAE once more months exist. Re-evaluating the old strategy on the
    same months removes that bias. Returns None when it cannot be re-evaluated.
    """
    if not existing_metadata:
        return None
    strategy = existing_metadata.get("production_strategy")
    if not isinstance(strategy, str):
        return None
    comparison = report.get("test_comparison")
    if not comparison:
        return None
    if strategy.startswith("baseline:"):
        result = comparison["baseline_results"].get(strategy.split(":", 1)[1])
        return None if result is None else float(result["metrics"]["mae"])
    if strategy.startswith("ml:"):
        name = strategy.split(":", 1)[1]
        current = comparison["selected_ml_candidate"]
        if current["candidate"] == name:
            return float(current["metrics"]["mae"])
        candidate = next((c for c in candidate_registry(include_ensembles=True) if c.name == name), None)
        if candidate is None:
            return None
        result = walk_forward_model_evaluate(
            monthly, candidate, test_start, len(monthly)
        )
        return float(result["metrics"]["mae"])
    return None


def atomic_joblib_dump(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    joblib.dump(payload, temporary)
    temporary.replace(path)


def atomic_json_dump(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def load_json_if_exists(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def train_and_select(
    monthly: pd.DataFrame,
    validation_start: int = 24,
    test_start: int = 33,
    candidates: list[Candidate] | None = None,
) -> tuple[dict, dict, RegressorMixin | None]:
    normalized = normalize_monthly_table(monthly)
    validate_split_points(len(normalized), validation_start, test_start)
    selected, validation_results = select_candidate_on_validation(
        normalized, validation_start, test_start, candidates=candidates
    )
    comparison = compare_on_test(normalized, selected, test_start)
    winner = comparison["production_winner"]

    # Đo sai số trên tập Train (trước Test) để tính Generalization Gap (Test WAPE - Train WAPE)
    feat_all = create_forecast_features(normalized)
    pre_test_train = feat_all.iloc[:test_start].dropna(subset=list(FEATURE_COLUMNS))
    pre_est = selected.factory()
    pre_est.fit(pre_test_train[list(FEATURE_COLUMNS)], pre_test_train[TARGET_COLUMN])
    tr_preds = np.maximum(0.0, pre_est.predict(pre_test_train[list(FEATURE_COLUMNS)]))
    train_metrics = calculate_metrics(pre_test_train[TARGET_COLUMN].to_numpy(dtype=float), tr_preds)
    val_metrics = validation_results[selected.name]["metrics"]
    test_ml_metrics = comparison["selected_ml_candidate"]["metrics"]
    train_w = float(train_metrics.get("wape") or 0.0)
    test_w = float(test_ml_metrics.get("wape") or 0.0)
    gen_gap_wape = round(test_w - train_w, 4)

    # Anti-Overfitting check: chỉ từ chối ML trên chuỗi thực tế (>= 60 tháng) nếu Gap > 0.05
    overfit_ml = (len(normalized) >= 60) and winner.startswith("ml:") and (gen_gap_wape > 0.05)
    if overfit_ml:
        best_base = min(
            comparison["baseline_results"],
            key=lambda b: (
                comparison["baseline_results"][b]["metrics"].get("wape") or 999.0,
                comparison["baseline_results"][b]["metrics"]["mae"],
            ),
        )
        winner = f"baseline:{best_base}"
        comparison["production_winner"] = winner
        comparison["production_metrics"] = comparison["baseline_results"][best_base]["metrics"]
        comparison["ml_beats_best_baseline"] = False

    selected_ml_estimator = fit_final_estimator(normalized, selected)
    estimator = selected_ml_estimator if winner.startswith("ml:") else None
    trained_at = datetime.now(timezone.utc).isoformat()

    metadata = {
        "artifact_version": 1,
        "trained_at_utc": trained_at,
        "data_period": {
            "from": str(normalized.iloc[0]["month"]),
            "to": str(normalized.iloc[-1]["month"]),
            "months": int(len(normalized)),
        },
        "data_fingerprint_sha256": monthly_fingerprint(normalized),
        "split": {
            "initial_train_months": validation_start,
            "validation_months": test_start - validation_start,
            "test_months": len(normalized) - test_start,
            "validation_period": {
                "from": str(normalized.iloc[validation_start]["month"]),
                "to": str(normalized.iloc[test_start - 1]["month"]),
            },
            "test_period": {
                "from": str(normalized.iloc[test_start]["month"]),
                "to": str(normalized.iloc[-1]["month"]),
            },
        },
        "selected_ml_candidate": selected.name,
        "selected_ml_family": selected.family,
        "selected_ml_parameters": selected.parameters,
        "production_strategy": winner,
        "production_metrics": comparison["production_metrics"],
        "train_metrics": train_metrics,
        "validation_metrics": val_metrics,
        "generalization_gap_wape": gen_gap_wape,
        "anti_overfitting_passed": not overfit_ml,
        "ml_beats_best_baseline": comparison["ml_beats_best_baseline"],
        "feature_columns": list(FEATURE_COLUMNS),
        "target_column": TARGET_COLUMN,
        "runtime": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__,
        },
    }
    report = {
        **metadata,
        "selection_policy": (
            "Hyperparameters are selected on validation MAE. The selected ML model "
            "is compared with all baselines on a separate chronological test period."
        ),
        "validation_results": validation_results,
        "test_comparison": comparison,
    }
    artifact = {
        "artifact_version": 1,
        "metadata": metadata,
        "estimator": estimator,
        "selected_ml_estimator": selected_ml_estimator,
        "production_strategy": winner,
        "selected_ml_candidate": selected.name,
        "feature_columns": list(FEATURE_COLUMNS),
        "monthly_history": normalized.to_dict(orient="records"),
    }
    return metadata, report, artifact


def train_and_promote(
    monthly: pd.DataFrame,
    model_path: Path,
    metadata_path: Path,
    report_path: Path,
    validation_start: int = 24,
    test_start: int = 33,
    candidates: list[Candidate] | None = None,
) -> dict:
    metadata, report, artifact = train_and_select(
        monthly,
        validation_start=validation_start,
        test_start=test_start,
        candidates=candidates,
    )
    existing = load_json_if_exists(metadata_path)
    comparable_mae = existing_mae_on_current_window(
        existing, normalize_monthly_table(monthly), report, test_start
    )
    if comparable_mae is not None:
        reference = {"production_metrics": {"mae": comparable_mae}}
        basis = "existing strategy re-evaluated on the current test window"
    else:
        reference = existing
        basis = "stored MAE (existing strategy could not be re-evaluated)"
    promoted = should_promote(metadata, reference)
    report["promotion"] = {
        "promoted": promoted,
        "comparison_basis": basis,
        "existing_mae_on_current_window": comparable_mae,
        "reason": (
            "No existing artifact or new MAE is not worse."
            if promoted
            else "Existing artifact has a lower production MAE."
        ),
    }
    if promoted or not report_path.exists():
        atomic_json_dump(report, report_path)
    if promoted:
        atomic_joblib_dump(artifact, model_path)
        atomic_json_dump(metadata, metadata_path)
    return report

