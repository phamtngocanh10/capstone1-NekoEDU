"""Preprocessing script for AI01 Tuition data with Extended Feature Engineering."""
from __future__ import annotations

import re
import sys
from pathlib import Path
import pandas as pd


def extract_absent_count(reason_text: str | None) -> int:
    """Extract number of absent sessions from reason string."""
    if not reason_text or pd.isna(reason_text):
        return 0
    text = str(reason_text)
    # Check pattern like 'Nghỉ 5/8 buổi' or 'Nghỉ 4/8 buổi'
    match = re.search(r"Nghỉ\s+(\d+)/8", text)
    if match:
        return int(match.group(1))
    return 0


def map_level_group(level_str: str | None) -> str:
    """Map class/level to Kindy, Kid, or Teen group."""
    if not level_str or pd.isna(level_str):
        return "UNKNOWN"
    s = str(level_str).upper()
    if "KINDY" in s:
        return "Kindy"
    if "KID" in s:
        return "Kid"
    if "TEEN" in s:
        return "Teen"
    return "Kid"  # default mid group


def process_tuition() -> pd.DataFrame:
    project_root = Path(__file__).resolve().parent.parent
    excel_file = project_root / "data" / "NEKO_Edu_387HS_DayDu_6Sheet.xlsx"
    out_dir = project_root / "data" / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not excel_file.exists():
        raise FileNotFoundError(f"File not found: {excel_file}")

    # Read sheet TheoDoiHocPhi
    df_raw = pd.read_excel(excel_file, sheet_name="TheoDoiHocPhi", header=2)

    rename_map = {
        "Mã học sinh": "student_id",
        "Họ và tên": "full_name",
        "Tên tiếng Anh": "english_name",
        "Lớp học": "class_name",
        "Có anh chị em cùng học": "has_sibling",
        "Học phí gốc / chu kỳ": "base_fee_original",
        "Tỷ lệ giảm giá": "discount_rate",
        "Học phí cơ sở / chu kỳ": "base_fee_cycle",
        "Tháng 7 - Phải nộp": "t7_receivable",
        "Tháng 7 - Trạng thái": "t7_status",
        "Tháng 8 - Phải nộp": "t8_receivable",
        "Tháng 8 - Trạng thái": "t8_status",
        "Giảm trừ T9 (Vắng >4b / Hủy buổi)": "t9_deduction_amount",
        "Lý do giảm trừ T9": "t9_deduction_reason",
        "Tháng 9 - Phải nộp": "t9_receivable",
        "Tháng 9 - Trạng thái": "t9_status",
    }
    df = df_raw.rename(columns=rename_map)
    df["has_sibling_num"] = (df["has_sibling"] == "Có").astype(int)

    # Đọc thêm sheet DanhSachHocSinh để lấy Thời gian vào học và Level
    try:
        df_students = pd.read_excel(excel_file, sheet_name="DanhSachHocSinh", header=1)
        df_students = df_students.rename(columns={
            "Mã học sinh": "student_id",
            "Level": "student_level",
            "Thời gian vào học": "enrollment_date",
            "Ngày sinh": "dob",
        })
        keep_cols = ["student_id", "student_level", "enrollment_date", "dob"]
        df = df.merge(df_students[keep_cols], on="student_id", how="left")
    except Exception as exc:
        print(f"Warning: Could not merge DanhSachHocSinh ({exc}). Using fallbacks.")
        df["student_level"] = df["class_name"]
        df["enrollment_date"] = None
        df["dob"] = None

    status_map = {
        "Đã nộp": "PAID",
        "Quá hạn (>4 buổi)": "OVERDUE",
        "Chờ xác minh": "PENDING",
    }
    df["t7_status_norm"] = df["t7_status"].map(status_map).fillna("PENDING")
    df["t8_status_norm"] = df["t8_status"].map(status_map).fillna("PENDING")
    df["t9_status_norm"] = df["t9_status"].map(status_map).fillna("PENDING")

    # Encode ordinal debt status (0=PAID, 1=PENDING, 2=OVERDUE)
    ordinal_map = {"PAID": 0, "PENDING": 1, "OVERDUE": 2}
    df["t7_status_code"] = df["t7_status_norm"].map(ordinal_map)
    df["t8_status_code"] = df["t8_status_norm"].map(ordinal_map)

    # 1. Mở rộng đặc trưng 1: Tỷ lệ buổi vắng lũy kế (đồng bộ cả nhóm vắng nhẹ 1-3 buổi từ hồ sơ chuyên cần)
    att_absent_lookup: dict[str, int] = {}
    drop_csv_path = out_dir / "dropout_data.csv"
    if drop_csv_path.exists():
        df_d_cur = pd.read_csv(drop_csv_path)
        df_d_cur = df_d_cur[df_d_cur["record_status"] == "CURRENT_ACTIVE"]
        for _, dr in df_d_cur.iterrows():
            sid_d = str(dr["student_id"]).strip()
            att_r = float(dr.get("attendance_rate_recent", 1.0))
            att_absent_lookup[sid_d] = max(0, min(3, int(round((1.0 - att_r) * 8.0))))

    def _resolve_absences(r: pd.Series) -> int:
        explicit = extract_absent_count(r["t9_deduction_reason"])
        if explicit >= 4:
            return explicit
        return att_absent_lookup.get(str(r["student_id"]).strip(), 0)

    df["absent_sessions_prev"] = df.apply(_resolve_absences, axis=1)
    df["absent_rate_prev"] = df["absent_sessions_prev"] / 8.0

    # 2. Mở rộng đặc trưng 2: Thời điểm đăng ký (enrollment month & days active theo kỳ mới nhất động)
    df["enrollment_date"] = pd.to_datetime(df["enrollment_date"], errors="coerce")
    reference_date: pd.Timestamp | None = None
    fin_csv_path = out_dir / "financial_data.csv"
    if fin_csv_path.exists():
        try:
            df_f_ref = pd.read_csv(fin_csv_path, usecols=["period_str"])
            vp = df_f_ref["period_str"].dropna().astype(str)
            vp = vp[vp.str.match(r"^\d{4}-\d{2}$")]
            if not vp.empty:
                reference_date = pd.Timestamp(f"{vp.max()}-01")
        except Exception:
            reference_date = None
    if reference_date is None:
        valid_enr = df["enrollment_date"].dropna()
        if not valid_enr.empty:
            mx_dt = valid_enr.max()
            reference_date = pd.Timestamp(year=mx_dt.year, month=mx_dt.month, day=1)
        else:
            now_dt = pd.Timestamp.now()
            reference_date = pd.Timestamp(year=now_dt.year, month=now_dt.month, day=1)
    df["days_since_enrollment"] = (
        (reference_date - df["enrollment_date"]).dt.days.fillna(90).clip(lower=0)
    )
    df["enrollment_month"] = df["enrollment_date"].dt.month.fillna(6).astype(int)

    # 3. Mở rộng đặc trưng 3: Nhóm độ tuổi / Level (Kindy, Kid, Teen)
    df["level_group"] = df["student_level"].apply(map_level_group)
    level_code_map = {"Kindy": 0, "Kid": 1, "Teen": 2, "UNKNOWN": 1}
    df["level_group_code"] = df["level_group"].map(level_code_map).fillna(1).astype(int)

    # Feature: has deduction in T9
    df["has_t9_deduction"] = (df["t9_deduction_amount"].fillna(0) > 0).astype(int)

    # Target variable: Is overdue in T9
    df["is_overdue_t9"] = (df["t9_status_norm"] == "OVERDUE").astype(int)

    csv_path = out_dir / "tuition_data.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    print(f"Successfully processed {len(df)} rows into {csv_path}")
    print(f"Target distribution (Overdue T9): {df['is_overdue_t9'].value_counts().to_dict()}")
    print("New features added: absent_rate_prev, days_since_enrollment, enrollment_month, level_group_code")
    return df


if __name__ == "__main__":
    try:
        process_tuition()
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
