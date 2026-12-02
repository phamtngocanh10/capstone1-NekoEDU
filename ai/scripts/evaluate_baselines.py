import json

from app.config import get_settings
from app.database import check_database, fetch_admission_leads
from training.baselines import evaluate_all_baselines, write_baseline_report
from training.features import build_monthly_enrollment_table


if __name__ == "__main__":
    database = check_database()
    if not database.get("connected") or not database.get("read_only"):
        raise SystemExit("AI database connection must be available and read-only")
    settings = get_settings()
    monthly = build_monthly_enrollment_table(fetch_admission_leads())
    report = evaluate_all_baselines(monthly)
    write_baseline_report(report, settings.baseline_report_path)
    print(json.dumps(report, ensure_ascii=False, indent=2))
