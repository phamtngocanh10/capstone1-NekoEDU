"""Train auditable models without pandas, pickle, synthetic labels, or SQL writes.

Usage: python -m neko_ai.train --source-dir PATH --output-dir models
Optional --operational-dir PATH evaluates real SQL aggregate series separately.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (average_precision_score, brier_score_loss, confusion_matrix,
                             f1_score, precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from .runtime import VERSION, baseline_predict, clean_history, lag_features, linear_predict, next_month, predict_classifier

SEED = 20261119
TUITION_FEATURES = ["t7_status_code", "t8_status_code", "has_sibling_num",
                    "days_since_enrollment", "level_group_code"]
UNAVAILABLE_SOURCE_FEATURES = ["discount_rate", "base_fee_cycle", "t7_receivable", "t8_receivable"]


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def provenance(path, rows):
    return {"file": Path(path).name, "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
            "rows": len(rows), "provenance_status": "provided_by_team_not_independently_verified"}


def as_float(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else np.nan
    except (ValueError, TypeError):
        return np.nan


def classification_metrics(y, probabilities, threshold):
    predictions = (np.asarray(probabilities) >= threshold).astype(int)
    return {"n": len(y), "positives": int(sum(y)), "threshold": float(threshold),
            "precision": float(precision_score(y, predictions, zero_division=0)),
            "recall": float(recall_score(y, predictions, zero_division=0)),
            "f1": float(f1_score(y, predictions, zero_division=0)),
            "average_precision": float(average_precision_score(y, probabilities)),
            "roc_auc": float(roc_auc_score(y, probabilities)) if len(set(y)) == 2 else None,
            "brier": float(brier_score_loss(y, probabilities)),
            "confusion_matrix_labels_0_1": confusion_matrix(y, predictions, labels=[0, 1]).tolist()}


def threshold_on_validation(y, probabilities):
    # Fixed small grid. Validation alone decides; the test does not tune this value.
    return max([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9],
               key=lambda value: (f1_score(y, probabilities >= value, zero_division=0), value))


def export_linear(estimator, scaler, medians=None, features=None, kind="ridge"):
    coefficient = np.asarray(estimator.coef_).reshape(-1)
    intercept = float(np.asarray(estimator.intercept_).reshape(-1)[0])
    return {"type": kind, "features": features or [],
            "medians": list(map(float, medians)) if medians is not None else [0.] * len(coefficient),
            "means": scaler.mean_.tolist(), "scales": scaler.scale_.tolist(),
            "coefficients": coefficient.tolist(), "intercept": intercept}


def export_forest(estimator, medians):
    trees = []
    for fitted in estimator.estimators_:
        tree = fitted.tree_
        probabilities = []
        for counts in tree.value[:, 0, :]:
            total = float(np.sum(counts))
            probabilities.append(float(counts[1] / total) if total else 0.)
        trees.append({"left": tree.children_left.tolist(), "right": tree.children_right.tolist(),
                      "feature": tree.feature.tolist(), "threshold": tree.threshold.tolist(),
                      "probability": probabilities})
    return {"type": "random_forest", "features": TUITION_FEATURES,
            "medians": list(map(float, medians)), "trees": trees}


def train_tuition(path):
    rows = read_csv(path)
    if not rows or any(row.get("is_overdue_t9") not in {"0", "1"} for row in rows):
        raise ValueError("Tuition requires explicit binary observed is_overdue_t9 labels")
    missing_columns = [name for name in TUITION_FEATURES + ["student_id"] if name not in rows[0]]
    if missing_columns:
        raise ValueError(f"Tuition feature contract missing columns: {missing_columns}")
    student_ids = [row.get("student_id") for row in rows]
    if any(not value for value in student_ids) or len(student_ids) != len(set(student_ids)):
        raise ValueError("Single-cohort tuition data must contain unique student IDs")
    # Reject disagreement with the raw target, rather than training guessed fallback labels.
    if any(row.get("t9_status_norm") and (int(row["is_overdue_t9"]) != int(row["t9_status_norm"] == "OVERDUE")) for row in rows):
        raise ValueError("Observed overdue labels disagree with recorded September status")
    X = np.asarray([[as_float(row.get(feature)) for feature in TUITION_FEATURES] for row in rows])
    y = np.asarray([int(row["is_overdue_t9"]) for row in rows])
    indices = np.arange(len(rows))
    train_val, test = train_test_split(indices, test_size=.2, stratify=y, random_state=SEED)
    train, validation = train_test_split(train_val, test_size=.25, stratify=y[train_val], random_state=SEED)
    coverage = {feature: {"observed_train": int(np.isfinite(X[train, i]).sum()),
                          "missing_train": int((~np.isfinite(X[train, i])).sum())}
                for i, feature in enumerate(TUITION_FEATURES)}
    if any(item["observed_train"] == 0 for item in coverage.values()):
        raise ValueError("Every declared tuition feature needs observed training values")
    imputer = SimpleImputer(strategy="median", keep_empty_features=True).fit(X[train])
    X_imputed = imputer.transform(X)
    scaler = StandardScaler().fit(X_imputed[train])
    X_scaled = scaler.transform(X_imputed)
    candidates = {}
    fitted_models = {}
    for regularization in [.1, 1., 10.]:
        name = f"logistic_C{regularization:g}"
        estimator = LogisticRegression(C=regularization, class_weight="balanced", max_iter=2000, random_state=SEED)
        estimator.fit(X_scaled[train], y[train])
        fitted_models[name] = (estimator, "logistic")
    for depth in [2, 4]:
        name = f"random_forest_depth{depth}"
        estimator = RandomForestClassifier(n_estimators=150, max_depth=depth, min_samples_leaf=10,
                                           class_weight="balanced", random_state=SEED, n_jobs=1)
        estimator.fit(X_imputed[train], y[train])
        fitted_models[name] = (estimator, "random_forest")
    for name, (estimator, kind) in fitted_models.items():
        input_values = X_scaled if kind == "logistic" else X_imputed
        probabilities = estimator.predict_proba(input_values[validation])[:, 1]
        threshold = threshold_on_validation(y[validation], probabilities)
        candidates[name] = {"validation": classification_metrics(y[validation], probabilities, threshold),
                            "threshold": threshold}
    selected = max(candidates, key=lambda name: (candidates[name]["validation"]["average_precision"],
                                                candidates[name]["validation"]["f1"]))
    estimator, kind = fitted_models[selected]
    input_values = X_scaled if kind == "logistic" else X_imputed
    probabilities = estimator.predict_proba(input_values[test])[:, 1]
    test_metrics = classification_metrics(y[test], probabilities, candidates[selected]["threshold"])
    dummy_probability = np.full(len(test), float(y[train].mean()))
    dummy = classification_metrics(y[test], dummy_probability, .5)
    prior = np.asarray([1. if X[index, 1] == 2 else 0. for index in test])
    previous_status = classification_metrics(y[test], prior, .5)
    portable = (export_linear(estimator, scaler, imputer.statistics_, TUITION_FEATURES, "logistic")
                if kind == "logistic" else export_forest(estimator, imputer.statistics_))
    portable_values = np.asarray([predict_classifier(portable, rows[index]) for index in test])
    parity_error = float(np.max(np.abs(portable_values - probabilities)))
    if parity_error > 1e-10:
        raise AssertionError(f"Portable classifier parity error: {parity_error}")
    limitations = ["Only one labelled September 2026 cohort; this random student split is not temporal validation.",
                   f"{int(y.sum())} observed positives overall are insufficient for a dependable production risk model.",
                   "Source spreadsheet provenance has not been independently audited.",
                   "Source feature timestamps have not been independently verified against the prediction cutoff.",
                   "Attendance inferred from September deductions and all target-period fields are excluded.",
                   "Experimental ML probability is not approved for automatic collections or denial of service."]
    gates = []
    if test_metrics["positives"] < 20:
        gates.append("fewer_than_20_held_out_positive_cases")
    if test_metrics["average_precision"] <= max(dummy["average_precision"], previous_status["average_precision"]):
        gates.append("does_not_beat_both_average_precision_baselines")
    if test_metrics["precision"] < .5 or test_metrics["recall"] < .5:
        gates.append("precision_or_recall_below_exploratory_0_5_gate")
    gates.append("no_future_cohort_validation")
    report = {"task": "predict September OVERDUE from July/August history", "source": provenance(path, rows),
              "features": TUITION_FEATURES, "excluded": ["all t9 fields", "absent_* inferred from t9 deduction", "names and IDs"],
              "feature_contract": {"version": "2.1", "training_coverage": coverage,
                                   "removed_unavailable_source_features": UNAVAILABLE_SOURCE_FEATURES,
                                   "policy": "No absent column is replaced with an invented constant-zero feature."},
              "split": {"method": "fixed stratified students, 60/20/20", "random_seed": SEED,
                        **{label: {"rows": len(index), "positives": int(y[index].sum()),
                                   "row_indices_sha256": hashlib.sha256(','.join(map(str, sorted(index))).encode()).hexdigest()}
                           for label, index in [("train", train), ("validation", validation), ("test", test)]}},
              "selection": "validation average precision, then validation F1; test never selects family/threshold",
              "selected_candidate": selected, "candidates": candidates, "test": test_metrics,
              "test_baselines": {"prior_prevalence_dummy": dummy, "previous_status_overdue": previous_status},
              "portable_max_absolute_error": parity_error, "serving_mode": "rules",
              "deployment_gate_failures": gates, "limitations": limitations,
              "artifact_fit_scope": "training subset only; no test refit"}
    return {"method": selected, "model": portable, "threshold": candidates[selected]["threshold"],
            "serving_mode": "rules", "limitations": limitations, "report": report}, report


def regression_metrics(actual, predicted):
    actual, predicted = np.asarray(actual), np.asarray(predicted)
    errors = np.abs(actual - predicted)
    denominator = float(np.sum(np.abs(actual)))
    return {"n": len(actual), "mae": float(np.mean(errors)),
            "rmse": float(np.sqrt(np.mean((actual - predicted) ** 2))),
            "wape": float(np.sum(errors) / denominator) if denominator else None,
            "bias": float(np.mean(predicted - actual))}


def fit_regression(history, candidate):
    values = [row["value"] for row in history]
    method = candidate.split(":")[0]
    if method not in {"ridge", "linear_trend"}:
        return None
    alpha = float(candidate.split(":")[1])
    if method == "linear_trend":
        X = np.asarray([[index] for index in range(len(values))], dtype=float)
        target = np.asarray(values)
    else:
        X = np.asarray([lag_features(values[:index], history[index]["month"]) for index in range(4, len(values))])
        target = np.asarray(values[4:])
    if len(target) < 2:
        raise ValueError("Insufficient observations to fit lag regression")
    scaler = StandardScaler().fit(X)
    fitted = Ridge(alpha=alpha).fit(scaler.transform(X), target)
    portable = export_linear(fitted, scaler)
    reference = fitted.predict(scaler.transform(X))
    parity_error = max(abs(linear_predict(portable, item) - truth) for item, truth in zip(X, reference))
    if parity_error > max(1e-7, max(abs(target)) * 1e-12):
        raise AssertionError("Portable regression parity mismatch")
    return portable


def forecast_candidate(history, candidate, horizon):
    values = [row["value"] for row in history]
    method = candidate.split(":")[0]
    model = fit_regression(history, candidate)
    result = []
    for step in range(1, horizon + 1):
        month = next_month(history[-1]["month"], step)
        if method == "ridge":
            prediction = linear_predict(model, lag_features(values, month))
        elif method == "linear_trend":
            prediction = linear_predict(model, [len(values)])
        else:
            prediction = baseline_predict(method, values)
        prediction = max(0., prediction)
        result.append(prediction)
        values.append(prediction)
    return result


def backtest(history, candidate, start, end):
    scores = {}
    points = []
    for horizon in [1, 3]:
        actual, predicted = [], []
        for origin in range(start, end - horizon + 1):
            prediction = forecast_candidate(history[:origin], candidate, horizon)[-1]
            target = history[origin + horizon - 1]
            actual.append(target["value"])
            predicted.append(prediction)
            points.append({"origin_month": history[origin - 1]["month"], "month": target["month"],
                           "horizon": horizon, "actual": target["value"], "predicted": prediction})
        if actual:
            scores[str(horizon)] = regression_metrics(actual, predicted)
    return {"horizons": scores, "points": points,
            "selection_score_mean_horizon_mae": float(np.mean([row["mae"] for row in scores.values()]))}


def train_series(history, name, source, series_source):
    history = clean_history(history)
    if len(history) < 12:
        raise ValueError(f"{name}: at least 12 completed contiguous months required for train/validation/test")
    n_test = max(3, min(9, len(history) // 5))
    n_validation = max(3, min(9, len(history) // 5))
    train_end = len(history) - n_test - n_validation
    validation_end = len(history) - n_test
    candidates = ["last", "mean_3", "mean_6", "drift", "linear_trend:0.1", "linear_trend:10", "linear_trend:100"]
    if train_end >= 6:
        candidates += ["ridge:0.1", "ridge:10", "ridge:100"]
    if train_end >= 12:
        candidates.append("seasonal_12")
    validation_results = {candidate: backtest(history, candidate, train_end, validation_end) for candidate in candidates}
    selected = min(candidates, key=lambda candidate: validation_results[candidate]["selection_score_mean_horizon_mae"])
    best_baseline = min([key for key in candidates if ":" not in key],
                        key=lambda key: validation_results[key]["selection_score_mean_horizon_mae"])
    test_results = backtest(history, selected, validation_end, len(history))
    baseline_test = backtest(history, best_baseline, validation_end, len(history))
    # Final fit occurs AFTER the selection and test estimates above are frozen.
    final_model = fit_regression(history, selected)
    method = selected.split(":")[0]
    residuals = [abs(row["actual"] - row["predicted"]) for row in validation_results[selected]["points"] if row["horizon"] == 1]
    limitations = ["Short monthly series; test estimates have substantial uncertainty.",
                   "Models use only lagged outcomes and calendar/trend features known before the forecast.",
                   "Horizons beyond three months are scenarios, not validated annual forecasts."]
    if len(history) < 24:
        limitations.append("Fewer than two annual cycles; seasonality cannot be validated.")
    if series_source == 'provided_workbook' and source.get('user_confirmed_actual_data'):
        limitations.append('Actual center data confirmed by the provider; not assumed equivalent to unrelated SQL history.')
    elif series_source != "operational_sql":
        limitations.append("Team-provided spreadsheet provenance is unverified; not assumed equivalent to current SQL history.")
    report = {"task": name, "source": source, "series_source": series_source,
              "observations": len(history), "first_month": history[0]["month"], "last_month": history[-1]["month"],
              "split": {"train": [history[0]["month"], history[train_end - 1]["month"]],
                        "validation": [history[train_end]["month"], history[validation_end - 1]["month"]],
                        "test": [history[validation_end]["month"], history[-1]["month"]]},
              "selection": "expanding-origin validation mean MAE over horizons 1 and 3; test excluded from selection",
              "evaluation": "At each origin fit only observations before origin; earlier test outcomes may be used at later origins, never future outcomes.",
              "selected_candidate": selected, "validation_candidates": validation_results,
              "test": test_results, "validation_selected_baseline": best_baseline, "baseline_test": baseline_test,
              "final_refit": "all observed months, performed after held-out backtests; model hyperparameters unchanged",
              "limitations": limitations}
    artifact = {"method": method, "candidate": selected, "model": final_model,
                "series_source": series_source, "validated_horizons": [1, 3],
                "training_first_month": history[0]["month"], "training_last_month": history[-1]["month"],
                "training_last_value": history[-1]["value"], "training_observations": len(history),
                "validation_absolute_error_q80": float(np.quantile(residuals, .8)),
                "limitations": limitations, "report": report}
    return artifact, report


def legacy_main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--operational-dir", type=Path)
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    tuition_path = args.source_dir / "tuition_data.csv"
    tuition, tuition_report = train_tuition(tuition_path)
    models, reports = {"tuition": tuition}, {"tuition": tuition_report}
    enrollment_path = args.source_dir / "enrollment_monthly.csv"
    enrollment_rows = read_csv(enrollment_path)
    financial_path = args.source_dir / "financial_data.csv"
    financial_rows = read_csv(financial_path)
    histories = {"enrollment": [{"month": row["month"], "value": float(row["enrollment_count"])} for row in enrollment_rows]}
    sources = {"enrollment": provenance(enrollment_path, enrollment_rows)}
    for kind, column in [("revenue", "actual_revenue"), ("expenses", "total_expenses")]:
        valid = [row for row in financial_rows if len(row.get("period_str", "")) == 7 and row["period_str"][2] == "/"]
        histories[kind] = [{"month": f"{row['period_str'][3:]}-{row['period_str'][:2]}", "value": float(row[column])} for row in valid]
        sources[kind] = {**provenance(financial_path, financial_rows), "monthly_rows": len(valid),
                         "excluded_non_month_rows": len(financial_rows) - len(valid), "target_column": column}
    for kind, history in histories.items():
        artifact, report = train_series(history, kind, sources[kind], "team_archive")
        models[kind], reports[kind] = artifact, report
    operational = {}
    if args.operational_dir:
        for filename, columns in [("enrollment_monthly.csv", {"enrollment": "count"}),
                                  ("finance_monthly.csv", {"revenue": "revenue", "expenses": "expenses"})]:
            path = args.operational_dir / filename
            if not path.exists():
                operational[filename] = {"status": "not_present"}
                continue
            rows = read_csv(path)
            for kind, column in columns.items():
                try:
                    history = [{"month": row["month"], "value": float(row[column])} for row in rows]
                    artifact, report = train_series(history, kind, provenance(path, rows), "operational_sql")
                    models[kind] = artifact
                    reports[f"operational_{kind}"] = report
                    operational[kind] = {"status": "trained_separately_on_sql_history", "observations": len(history)}
                except (ValueError, KeyError) as error:
                    operational[kind] = {"status": "not_trained", "reason": str(error)}
    created = datetime.now(timezone.utc).isoformat()
    bundle = {"version": VERSION, "created_at": created,
              "provenance": {"archive_status": "team-provided, not independently verified", "operational": operational},
              "limitations": ["No generated or synthetic labels are added.", "Risk ML is experimental and rule decisions are explicit.",
                              "No model for dropout/reenrollment is trained without observed mature outcome labels."],
              "models": models}
    summary = {"version": VERSION, "created_at": created, "random_seed": SEED,
               "environment": {"python": platform.python_version(), "numpy": np.__version__, "sklearn": sklearn.__version__},
               "reports": reports, "operational": operational}
    for filename, payload in [("bundle.json", bundle), ("training_report.json", summary)]:
        destination = args.output_dir / filename
        destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"output_dir": str(args.output_dir), "tuition": {"selected": tuition_report["selected_candidate"],
                       "test": tuition_report["test"], "serving_mode": "rules"},
                      "forecasts": {name: {"selected": item["selected_candidate"], "test": item["test"]["horizons"]}
                                    for name, item in reports.items() if name != "tuition"},
                      "operational": operational}, ensure_ascii=False, indent=2))
    return 0


def main(argv=None):
    raise SystemExit('Legacy archive training is disabled. Run scripts/train.ps1 to train only the confirmed actual workbook.')


if __name__ == "__main__":
    raise SystemExit(main())
