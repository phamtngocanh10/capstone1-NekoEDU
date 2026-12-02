import json

from app.config import get_settings
from app.database import check_database, fetch_admission_leads
from training.validation import build_data_quality_report, write_data_quality_report


if __name__ == "__main__":
    database = check_database()
    if not database.get("connected") or not database.get("read_only"):
        raise SystemExit("AI database connection must be available and read-only")
    settings = get_settings()
    report = build_data_quality_report(fetch_admission_leads())
    write_data_quality_report(report, settings.data_quality_report_path)
    print(json.dumps(report, ensure_ascii=False, indent=2))

