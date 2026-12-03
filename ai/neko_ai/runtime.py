"""Portable JSON inference. This module deliberately has no ML dependencies."""
from __future__ import annotations

import calendar
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

VERSION = "neko-ai-2.1.0"


def number(value, default=0.0):
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (ValueError, TypeError):
        return default


def next_month(month, step=1):
    year, month_number = map(int, str(month).split("-"))
    absolute = year * 12 + month_number - 1 + step
    return f"{absolute // 12:04d}-{absolute % 12 + 1:02d}"


def clean_history(history):
    """Reject duplicate/gapped periods rather than silently invent observations."""
    result = []
    seen = set()
    for row in history:
        month = str(row["month"])
        try:
            year, month_number = map(int, month.split("-"))
            calendar.monthrange(year, month_number)
        except (ValueError, TypeError):
            raise ValueError(f"Invalid monthly period: {month!r}") from None
        month = f"{year:04d}-{month_number:02d}"
        if month in seen:
            raise ValueError(f"Duplicate monthly period: {month}")
        raw = row.get("value")
        value = number(raw, None)
        if value is None or value < 0:
            raise ValueError("Monthly observations must be finite and non-negative")
        seen.add(month)
        result.append({"month": month, "value": value})
    result.sort(key=lambda item: item["month"])
    for previous, current in zip(result, result[1:]):
        if next_month(previous["month"]) != current["month"]:
            raise ValueError("Monthly history contains a gap; aggregate explicit zero months upstream")
    return result


def history_sha256(history):
    """Fingerprint the exact observations, independently of JSON formatting."""
    payload = [[row['month'], float(row['value'])] for row in clean_history(history)]
    return hashlib.sha256(json.dumps(payload, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def lag_features(values, month):
    if len(values) < 4:
        raise ValueError("At least four past months are required for lag features")
    month_number = int(month[5:7])
    return [values[-1], values[-2], values[-3], mean(values[-3:]),
            values[-1] - values[-2], math.sin(2 * math.pi * month_number / 12),
            math.cos(2 * math.pi * month_number / 12), len(values)]


def linear_predict(model, values):
    prepared = []
    for index, value in enumerate(values):
        fallback = model.get("medians", [0] * len(values))[index]
        prepared.append(number(value, fallback))
    normalized = [(v - m) / s for v, m, s in zip(prepared, model["means"], model["scales"])]
    result = model["intercept"] + sum(v * w for v, w in zip(normalized, model["coefficients"]))
    if model["type"] == "logistic":
        return 1 / (1 + math.exp(-max(-700, min(700, result))))
    return result


def predict_classifier(model, record):
    values = [number(record.get(name), model["medians"][i])
              for i, name in enumerate(model["features"])]
    if model["type"] == "logistic":
        return linear_predict(model, values)
    if model["type"] == "random_forest":
        predictions = []
        for tree in model["trees"]:
            node = 0
            while tree["left"][node] != -1:
                feature = tree["feature"][node]
                node = tree["left"][node] if values[feature] <= tree["threshold"][node] else tree["right"][node]
            predictions.append(tree["probability"][node])
        return mean(predictions)
    raise ValueError("Unsupported classifier artifact")


def baseline_predict(method, values):
    if not values:
        raise ValueError("At least one observed month is required")
    if method == "last":
        return values[-1]
    if method.startswith("mean_"):
        return mean(values[-int(method.split("_")[1]):])
    if method == "seasonal_12":
        return values[-12] if len(values) >= 12 else mean(values)
    if method == "drift":
        # Capped linear extrapolation prevents implausible explosive recursion.
        change = (values[-1] - values[max(0, len(values) - 6)]) / max(1, min(5, len(values) - 1))
        return max(0.0, values[-1] + max(-values[-1] * 0.25, min(values[-1] * 0.25, change)))
    raise ValueError(f"Unsupported baseline: {method}")


@dataclass
class ModelBundle:
    data: dict

    def describe(self):
        return {key: self.data.get(key) for key in ("version", "created_at", "provenance", "limitations", "models")}

    def predict_tuition(self, record):
        return score_tuition(self, record)

    def forecast_enrollment(self, history, horizon=3, course_id=None):
        return forecast_series(self, "enrollment", history, horizon,
                               "center" if course_id is None else f"course:{course_id}")

    def forecast_revenue(self, history, horizon=3):
        return forecast_series(self, "revenue", history, horizon)


def load_bundle(path):
    path = Path(path)
    if path.is_dir():
        path = path / "bundle.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != VERSION or not isinstance(data.get("models"), dict):
        raise ValueError("Unsupported or malformed model bundle")
    return ModelBundle(data)


def load_active_bundle(ai_root):
    """Load serving artifacts only after validating the active actual-source manifest."""
    root = Path(ai_root)
    manifest = json.loads((root / 'data/actual/manifest.json').read_text(encoding='utf-8'))
    if (manifest.get('source_type') != 'provided_workbook'
            or manifest.get('user_confirmed_actual_data') is not True
            or manifest.get('legacy_fallback_allowed') is not False):
        raise ValueError('Active actual-source manifest is missing or invalid')
    for relative, key in [('models/bundle.json', 'bundle_sha256'),
                          ('data/actual/finance_monthly.json', 'finance_monthly_sha256')]:
        if hashlib.sha256((root / relative).read_bytes()).hexdigest() != manifest.get(key):
            raise ValueError(f'Active artifact checksum mismatch: {relative}')
    bundle = load_bundle(root / 'models')
    provenance = bundle.data.get('provenance', {})
    if (provenance.get('source_type') != 'provided_workbook'
            or not manifest.get('source_sha256')
            or provenance.get('source_sha256') != manifest['source_sha256']
            or provenance.get('observation_end') != manifest.get('observation_end')):
        raise ValueError('Active bundle source does not match the actual-source manifest')
    return bundle


def forecast_series(bundle, kind, history, horizon=3, scope="center", source_sha256=None):
    """Recursive forecast from past observations only; never consumes target-month features."""
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= 12:
        raise ValueError("horizon must be an integer between 1 and 12")
    history = clean_history(history)
    if not history:
        return {"points": [], "method": "unavailable", "model_version": VERSION,
                "validated_horizons": [], "is_scenario": True,
                "limitations": ["No completed historical months are available."]}
    configured = bundle.data["models"].get(kind)
    if configured is None:
        return {"points": [], "method": "unavailable", "model_version": VERSION,
                "validated_horizons": [], "is_scenario": True,
                "limitations": [f"No approved model is available for {kind} from the active actual dataset."]}
    provenance = bundle.data.get('provenance', {})
    actual_source = provenance.get('source_type') == 'provided_workbook'
    if not actual_source:
        return {"points": [], "method": "unavailable", "model_version": VERSION,
                "validated_horizons": [], "is_scenario": True,
                "limitations": ["Legacy/archive models are retired; only the confirmed actual workbook may serve forecasts."]}
    if actual_source:
        expected_hash = provenance.get('source_sha256')
        matches = (scope == 'center' and bool(expected_hash) and source_sha256 == expected_hash
                   and configured.get('series_history_sha256') == history_sha256(history))
        if not matches:
            return {"points": [], "method": "unavailable", "model_version": VERSION,
                    "validated_horizons": [], "is_scenario": True,
                    "limitations": ["The requested source/history does not match the verified active workbook; no archive fallback is permitted."]}
    values = [row["value"] for row in history]
    last_month = history[-1]["month"]
    limitations = list(configured.get("limitations", []))
    method = configured["method"]
    # A center model is never represented as a model trained on an individual course.
    if len(values) < 4 and method == "ridge":
        method = "mean_3"
        limitations.append("Too few past months for the fitted lag model; using a historical mean.")
    points = []
    for step in range(1, horizon + 1):
        month = next_month(last_month, step)
        if method == "ridge":
            value = linear_predict(configured["model"], lag_features(values, month))
        elif method == "linear_trend":
            value = linear_predict(configured["model"], [len(values)])
        else:
            value = baseline_predict(method, values)
        value = max(0.0, value)
        points.append({"month": month, "value": round(value, 4),
                       "lower": None, "upper": None})
        values.append(value)
    scenario = horizon > 3
    if horizon > 3:
        limitations.append("Months beyond horizon 3 are recursive scenarios without held-out annual validation.")
    limitations.append("No calibrated uncertainty interval is available; lower/upper bounds are omitted.")
    return {"points": points, "method": method, "model_version": VERSION,
            "validated_horizons": configured.get("validated_horizons", []),
            "is_scenario": scenario, "limitations": limitations}


def score_tuition(bundle, record):
    """Return honest rule decisions plus a separately labelled experimental ML score."""
    model = bundle.data["models"].get("tuition", {})
    reasons = []
    balance = max(0.0, number(record.get("outstanding", record.get("balance"))))
    overdue_days = max(0.0, number(record.get("overdue_days")))
    overdue_count = max(0.0, number(record.get("overdue_invoice_count")))
    previous = number(record.get("t8_status_code"), -1)
    previous_two = number(record.get("t7_status_code"), -1)
    if balance > 0 and overdue_days >= 30:
        risk = "HIGH"
        reasons.append("Unpaid balance is at least 30 days past the recorded due date.")
    elif balance > 0 and (overdue_days > 0 or overdue_count > 0):
        risk = "MEDIUM"
        reasons.append("An unpaid invoice is past its recorded due date.")
    elif previous == 2 and previous_two == 2:
        risk = "HIGH"
        reasons.append("Both preceding completed payment periods were overdue.")
    elif previous == 2:
        risk = "MEDIUM"
        reasons.append("The preceding completed payment period was overdue.")
    else:
        risk = "LOW"
        reasons.append("No late-payment rule was triggered by the available records.")
    has_prior_status = all(record.get(key) is not None for key in ("t7_status_code", "t8_status_code"))
    probability = None
    # Serving may only score a classifier whose live input contract was explicitly mapped.
    # The workbook experiment failed its deployment gates and must never be median-filled
    # with the older t7/t8 payload and presented as a live ML probability.
    if (has_prior_status and model.get("model")
            and model.get("live_feature_contract") == 'sql_tuition_v2'
            and model.get('serving_mode') == 'ml'):
        probability = round(predict_classifier(model["model"], record), 6)
    return {"probability": probability, "action_risk": risk, "serving_mode": "rules",
            "reasons": reasons, "model_version": VERSION, "validated": False,
            "experimental_ml": probability is not None,
            "limitations": model.get("limitations", []) + [
                "Rule alert levels are not probabilities of future nonpayment; no automatic financial action is performed."]}
