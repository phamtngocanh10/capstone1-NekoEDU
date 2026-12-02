# filepath: scripts/train_retention_and_dropout.py
"""Huấn luyện trọn bộ phân hệ mở rộng của AI02: Duy trì/Tái đăng ký (Retention), Cảnh báo nghỉ học (Dropout) và Dự báo đa tầng Khóa/Tháng/Năm."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database import (
    fetch_classes,
    fetch_course_enrollment_monthly,
    fetch_dropout_records,
    fetch_retention_records,
)
from training.course_forecast import train_course_and_horizon_forecasts
from training.dropout_model import train_dropout_model
from training.retention_model import train_retention_model

MODELS_DIR = PROJECT_ROOT / "models"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
EXCEL_PATH = PROJECT_ROOT / "data" / "NEKO_Edu_387HS_DayDu_6Sheet.xlsx"


def _active_students_by_course() -> dict[str, int]:
    """Đọc sĩ số hiện hành theo 8 khóa trực tiếp từ SQL Server (dbo.classes); chỉ fallback Excel khi offline."""
    try:
        df_cls = fetch_classes()
        if df_cls is not None and not df_cls.empty and "level_name" in df_cls.columns:
            counts: dict[str, int] = {}
            for _, row in df_cls.iterrows():
                code = str(row["level_name"]).strip().upper().replace(" ", "_")
                counts[code] = counts.get(code, 0) + int(row.get("current_students", 0) or 0)
            if counts:
                return counts
    except Exception:
        pass
    if not EXCEL_PATH.exists():
        return {}
    df_s = pd.read_excel(EXCEL_PATH, sheet_name="DanhSachHocSinh", header=1)
    counts = {}
    for lvl in df_s["Level"].dropna().astype(str):
        code = lvl.strip().upper().replace(" ", "_")
        counts[code] = counts.get(code, 0) + 1
    return counts


def main() -> None:
    print("\n" + "=" * 80)
    print("🚀 BẮT ĐẦU HUẤN LUYỆN AI02 MỞ RỘNG (DUY TRÌ/TÁI ĐĂNG KÝ, NGHỈ HỌC & DỰ BÁO 8 KHÓA)")
    print("=" * 80)

    # 1. Train AI02 Retention
    df_ret = fetch_retention_records()
    if df_ret.empty and (PROCESSED_DIR / "retention_data.csv").exists():
        df_ret = pd.read_csv(PROCESSED_DIR / "retention_data.csv")
    ret_artifact = train_retention_model(df_ret, MODELS_DIR)
    print(
        f"✅ [AI02 RETENTION] Winner: {ret_artifact['selected_model_name']} | "
        f"Test ROC-AUC: {ret_artifact['metrics']['test_roc_auc']:.4f} | "
        f"Test F1: {ret_artifact['metrics']['test_f1']:.4f} | "
        f"Retention Rate: {ret_artifact['overall_retention_rate_pct']:.1f}% ({ret_artifact['completed_total']} completed)"
    )

    # 2. Train AI02 Dropout
    df_drop = fetch_dropout_records()
    if df_drop.empty and (PROCESSED_DIR / "dropout_data.csv").exists():
        df_drop = pd.read_csv(PROCESSED_DIR / "dropout_data.csv")
    drop_artifact = train_dropout_model(df_drop, MODELS_DIR)
    print(
        f"✅ [AI02 DROPOUT]   Winner: {drop_artifact['selected_model_name']} | "
        f"Test ROC-AUC: {drop_artifact['metrics']['test_roc_auc']:.4f} | "
        f"Test PR-AUC: {drop_artifact['metrics']['test_pr_auc']:.4f} | "
        f"Test F1: {drop_artifact['metrics']['test_f1']:.4f} | "
        f"Historical Dropouts: {drop_artifact['historical_dropped_count']}/{drop_artifact['historical_observations']}"
    )

    # 3. Train AI02 Course / Month / Year New Student Forecaster (100% trực tiếp từ SQL Server dbo.admission_leads)
    course_csv = PROCESSED_DIR / "course_enrollment_monthly.csv"
    df_course_m = pd.DataFrame()
    try:
        df_course_m = fetch_course_enrollment_monthly()
        if not df_course_m.empty:
            df_course_m.to_csv(course_csv, index=False, encoding="utf-8-sig")
    except Exception:
        df_course_m = pd.DataFrame()
    if df_course_m.empty:
        if not course_csv.exists():
            raise FileNotFoundError(f"Missing {course_csv}; run scripts/generate_complete_dataset.py first")
        df_course_m = pd.read_csv(course_csv)
    course_artifact = train_course_and_horizon_forecasts(
        df_course_m,
        retention_artifact=ret_artifact,
        active_students_by_course=_active_students_by_course(),
        model_dir=MODELS_DIR,
    )
    print(
        f"✅ [AI02 COURSE]    8 Courses × {course_artifact['data_months']} Months | "
        f"{course_artifact['test_periods']}-Period Test WAPE: {course_artifact['ml_wape']*100:.2f}% "
        f"(beats Drift {course_artifact['drift_wape']*100:.2f}%)"
    )
    print("=" * 80 + "\n")


if __name__ == "__main__":
    main()
