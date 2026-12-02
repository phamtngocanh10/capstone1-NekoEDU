# filepath: scripts/train_forecast.py
import json
import sys
from pathlib import Path

import joblib

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import get_settings
from app.database import check_database, fetch_admission_leads
from training.features import build_monthly_enrollment_table
from training.model_selection import (
    candidate_registry,
    predict_next_from_artifact,
    train_and_promote,
)


if __name__ == "__main__":
    database = check_database()
    if not database.get("connected") or not database.get("read_only"):
        raise SystemExit("AI database connection must be available and read-only")

    settings = get_settings()
    monthly = build_monthly_enrollment_table(fetch_admission_leads())
    n_months = len(monthly)
    val_start = max(24, n_months - 24) if n_months >= 48 else 24
    t_start = max(val_start + 6, n_months - 12) if n_months >= 48 else 33
    report = train_and_promote(
        monthly=monthly,
        model_path=settings.model_path,
        metadata_path=settings.model_metadata_path,
        report_path=settings.model_training_report_path,
        validation_start=val_start,
        test_start=t_start,
        candidates=candidate_registry(include_ensembles=True),
    )
    if report["promotion"]["promoted"]:
        artifact = joblib.load(settings.model_path)
        if artifact["production_strategy"] != report["production_strategy"]:
            raise RuntimeError("Saved artifact failed the post-write verification")
        next_forecast = predict_next_from_artifact(artifact)
        if next_forecast["predicted_enrollments"] < 0:
            raise RuntimeError("Saved artifact produced a negative forecast")
    else:
        next_forecast = predict_next_from_artifact(joblib.load(settings.model_path))
    summary = {
        "selected_ml_candidate": report["selected_ml_candidate"],
        "production_strategy": report["production_strategy"],
        "production_metrics": report["production_metrics"],
        "ml_beats_best_baseline": report["ml_beats_best_baseline"],
        "promotion": report["promotion"],
        "next_forecast_smoke_test": next_forecast,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
