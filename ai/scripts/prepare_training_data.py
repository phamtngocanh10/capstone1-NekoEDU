from app.config import get_settings
from app.database import check_database, fetch_admission_leads
from training.features import build_monthly_enrollment_table, create_forecast_features


if __name__ == "__main__":
    database = check_database()
    if not database.get("connected") or not database.get("read_only"):
        raise SystemExit("AI database connection must be available and read-only")

    settings = get_settings()
    settings.processed_data_dir.mkdir(parents=True, exist_ok=True)
    monthly = build_monthly_enrollment_table(fetch_admission_leads())
    features = create_forecast_features(monthly)
    monthly_path = settings.processed_data_dir / "enrollment_monthly.csv"
    features_path = settings.processed_data_dir / "enrollment_features.csv"
    monthly.to_csv(monthly_path, index=False)
    features.to_csv(features_path, index=False)
    print(f"Wrote {len(monthly)} monthly rows to {monthly_path}")
    print(f"Wrote {len(features)} feature rows to {features_path}")

