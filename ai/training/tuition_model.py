# filepath: training/tuition_model.py
"""Training pipeline, GridSearchCV, and artifact builder for AI01 - Late-Payment Risk Predictor."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from training.tuition_features import prepare_features

try:
    from imblearn.over_sampling import SMOTE
    HAS_SMOTE = True
except ImportError:
    HAS_SMOTE = False


DEFAULT_DATA_PATH = Path("data/processed/tuition_data.csv")
DEFAULT_MODEL_DIR = Path("models")


def run_model_selection(
    data_path: Path = DEFAULT_DATA_PATH,
    model_dir: Path = DEFAULT_MODEL_DIR,
) -> dict[str, Any]:
    """Execute multi-model Grid Search, select strictly on CV score (no test leakage), and save artifacts."""
    model_dir.mkdir(parents=True, exist_ok=True)
    if not data_path.exists():
        raise FileNotFoundError(f"Dataset not found at {data_path}")

    df = pd.read_csv(data_path)
    X, y, feature_names = prepare_features(df)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    if HAS_SMOTE and y_train.sum() >= 4:
        k_neighbors = min(3, int(y_train.sum()) - 1)
        smote = SMOTE(random_state=42, k_neighbors=k_neighbors)
        X_train_resampled, y_train_resampled = smote.fit_resample(X_train, y_train)
    else:
        X_train_resampled, y_train_resampled = X_train, y_train

    cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=42)

    candidates: dict[str, dict[str, Any]] = {
        "Logistic_Regression": {
            "estimator": Pipeline([
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(solver="lbfgs", max_iter=1000, random_state=42)),
            ]),
            "params": {
                "clf__C": [0.1, 1.0, 10.0],
                "clf__class_weight": ["balanced"],
            },
        },
        "Random_Forest": {
            "estimator": RandomForestClassifier(random_state=42),
            "params": {
                "n_estimators": [50, 100],
                "max_depth": [3, 5],
                "class_weight": ["balanced"],
            },
        },
        "Gradient_Boosting": {
            "estimator": GradientBoostingClassifier(random_state=42),
            "params": {
                "n_estimators": [50, 100],
                "max_depth": [2, 3],
                "learning_rate": [0.05, 0.1],
            },
        },
    }

    results: list[dict[str, Any]] = []
    best_cv_score = -1.0
    best_model_name = ""
    best_estimator: Any = None
    best_test_metrics: dict[str, Any] = {}

    for name, config in candidates.items():
        grid = GridSearchCV(
            estimator=config["estimator"],
            param_grid=config["params"],
            scoring="f1",
            cv=cv,
            n_jobs=1,
            refit=True,
        )
        grid.fit(X_train_resampled, y_train_resampled)

        fitted_model = grid.best_estimator_
        y_pred = fitted_model.predict(X_test)
        y_proba = (
            fitted_model.predict_proba(X_test)[:, 1]
            if hasattr(fitted_model, "predict_proba")
            else y_pred
        )

        cv_f1 = float(grid.best_score_)
        test_f1 = float(f1_score(y_test, y_pred, zero_division=0))
        test_precision = float(precision_score(y_test, y_pred, zero_division=0))
        test_recall = float(recall_score(y_test, y_pred, zero_division=0))
        test_acc = float(accuracy_score(y_test, y_pred))
        test_pr_auc = (
            float(average_precision_score(y_test, y_proba))
            if len(np.unique(y_test)) > 1
            else 0.0
        )
        test_roc_auc = (
            float(roc_auc_score(y_test, y_proba))
            if len(np.unique(y_test)) > 1
            else None
        )

        model_summary = {
            "model_name": name,
            "best_params": grid.best_params_,
            "cv_best_f1": round(cv_f1, 4),
            "test_f1": round(test_f1, 4),
            "test_pr_auc": round(test_pr_auc, 4),
            "test_precision": round(test_precision, 4),
            "test_recall": round(test_recall, 4),
            "test_accuracy": round(test_acc, 4),
            "test_roc_auc": round(test_roc_auc, 4) if test_roc_auc else None,
        }
        results.append(model_summary)

        # Select strictly by cross-validation score on training folds (never test set!)
        if cv_f1 > best_cv_score:
            best_cv_score = cv_f1
            best_model_name = name
            best_estimator = fitted_model
            best_test_metrics = model_summary

    model_path = model_dir / "tuition_risk_model.pkl"
    selection_report_path = model_dir / "tuition_model_selection_results.json"
    meta_path = model_dir / "tuition_model_metadata.json"

    artifact = {
        "artifact_version": "2.0.0",
        "service": "NEKO Edu AI01 - Tuition",
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "selected_model_name": best_model_name,
        "classifier": best_estimator,
        "feature_names": feature_names,
        "metrics": best_test_metrics,
        "all_candidates_evaluated": results,
    }
    joblib.dump(artifact, model_path)

    with open(selection_report_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "selected_model": best_model_name,
                "trained_at_utc": artifact["trained_at_utc"],
                "candidates": results,
            },
            f,
            indent=2,
            ensure_ascii=False,
        )

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "service": "AI01",
                "artifact_version": "2.0.0",
                "artifact_file": str(model_path.name),
                "selected_model": best_model_name,
                "status": "ready",
                "metrics": best_test_metrics,
            },
            f,
            indent=2,
            ensure_ascii=False,
        )

    return artifact


if __name__ == "__main__":
    run_model_selection()
