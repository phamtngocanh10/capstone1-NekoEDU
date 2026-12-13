# filepath: scripts/etl_seed_database.py
"""Script ETL (Extract, Transform, Load) khởi tạo schema & nạp toàn bộ dữ liệu 84 tháng (7 năm học) cho AI01–AI03 vào SQL Server."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd
import pyodbc
from sqlalchemy import create_engine, text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

EXCEL_PATH = PROJECT_ROOT / "data" / "NEKO_Edu_387HS_DayDu_6Sheet.xlsx"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
SQL_SCHEMA_PATH = PROJECT_ROOT / "scripts" / "sql" / "create_all_ai_tables.sql"

ADMIN_CONNECTION_STRING = "mssql+pyodbc://@localhost/neko_edu_ai?driver=ODBC+Driver+17+for+SQL+Server&Trusted_Connection=yes"
ADMIN_FALLBACK_STRING = "mssql+pyodbc://@localhost/neko_edu_ai?driver=ODBC+Driver+18+for+SQL+Server&Trusted_Connection=yes&TrustServerCertificate=yes"


def get_admin_engine():
    """Khởi tạo engine kết nối SQL Server với quyền Admin qua Windows Authentication."""
    try:
        engine = create_engine(ADMIN_CONNECTION_STRING, fast_executemany=True)
        with engine.connect():
            return engine
    except Exception as exc:
        print(f"⚠️  ODBC Driver 17 không thành công ({exc}). Đang chuyển sang ODBC Driver 18...")
        engine = create_engine(ADMIN_FALLBACK_STRING, fast_executemany=True)
        with engine.connect():
            return engine


def apply_sql_schema() -> None:
    """Thực thi file create_all_ai_tables.sql để khởi tạo bảng và phân quyền neko_ai_reader."""
    if not SQL_SCHEMA_PATH.exists():
        return
    sql_text = SQL_SCHEMA_PATH.read_text(encoding="utf-8")
    batches = re.split(r"^\s*GO\s*$", sql_text, flags=re.MULTILINE | re.IGNORECASE)
    conn_str = (
        "DRIVER={ODBC Driver 17 for SQL Server};"
        "SERVER=localhost;DATABASE=neko_edu_ai;Trusted_Connection=yes;TrustServerCertificate=yes;"
    )
    with pyodbc.connect(conn_str, autocommit=True) as conn:
        cur = conn.cursor()
        for batch in batches:
            stmt = batch.strip()
            if stmt:
                cur.execute(stmt)
                while cur.nextset():
                    pass
    print("✅ Đã khởi tạo toàn bộ 9 bảng AI01–AI03 và áp dụng phân quyền chỉ-đọc cho [neko_ai_reader].")


def extract_absent_sessions(reason_str: str | None) -> int:
    if not reason_str or pd.isna(reason_str):
        return 0
    match = re.search(r"Nghỉ\s+(\d+)/8", str(reason_str))
    return int(match.group(1)) if match else 0


def normalize_status(status_str: str | None) -> str:
    if not status_str or pd.isna(status_str):
        return "PENDING"
    s = str(status_str).strip().lower()
    if "đã nộp" in s or "da nop" in s or "paid" in s:
        return "PAID"
    if "quá hạn" in s or "qua han" in s or "overdue" in s:
        return "OVERDUE"
    return "PENDING"


def format_period_month(period_val: str) -> str:
    parts = str(period_val).strip().split("/")
    if len(parts) == 2:
        month, year = parts[0].zfill(2), parts[1]
        return f"{year}-{month}"
    return str(period_val).strip()


def parse_vn_date_series(series: pd.Series) -> pd.Series:
    """Parse cột ngày tháng chuẩn Việt Nam DD/MM/YYYY (tránh đảo ngày/tháng kiểu Mỹ hoặc ra NULL)."""
    raw_str = series.astype(str).str.strip()
    parsed = pd.to_datetime(raw_str, format="%d/%m/%Y", errors="coerce")
    missing = parsed.isna()
    if missing.any():
        parsed.loc[missing] = pd.to_datetime(series.loc[missing], dayfirst=True, errors="coerce")
    return parsed.dt.date


def main() -> None:
    try:
        print("\n" + "=" * 80)
        print("🚀 BẮT ĐẦU QUY TRÌNH ETL SEED TOÀN BỘ DỮ LIỆU ĐA NĂM (84 THÁNG / 7 NĂM HỌC) VÀO SQL SERVER")
        print("=" * 80)

        # Đảm bảo bộ dữ liệu 60 tháng đã được sinh sẵn
        if not (PROCESSED_DIR / "admission_leads_full.csv").exists():
            from scripts.generate_complete_dataset import generate_all
            generate_all()

        apply_sql_schema()
        engine = get_admin_engine()

        with engine.begin() as conn:
            conn.execute(text("DELETE FROM dbo.tuition_records;"))
            conn.execute(text("DELETE FROM dbo.financial_ledger;"))
            conn.execute(text("DELETE FROM dbo.admission_leads;"))
            conn.execute(text("DELETE FROM dbo.tuition_historical_cycles;"))
            conn.execute(text("DELETE FROM dbo.student_retention_records;"))
            conn.execute(text("DELETE FROM dbo.student_dropout_records;"))
            conn.execute(text("DELETE FROM dbo.classes;"))
            conn.execute(text("DELETE FROM dbo.cashbook_vouchers;"))

        # 1. AI01 Current Cycle: dbo.tuition_records (387 học sinh hiện tại, đồng bộ điểm danh 1-3 buổi từ hồ sơ chuyên cần)
        df_tuition_raw = pd.read_excel(EXCEL_PATH, sheet_name="TheoDoiHocPhi", header=2)
        att_absent_lookup: dict[str, int] = {}
        drop_csv_path = PROCESSED_DIR / "dropout_data.csv"
        if drop_csv_path.exists():
            df_d_cur = pd.read_csv(drop_csv_path)
            df_d_cur = df_d_cur[df_d_cur["record_status"] == "CURRENT_ACTIVE"]
            for _, dr in df_d_cur.iterrows():
                sid_d = str(dr["student_id"]).strip()
                att_r = float(dr.get("attendance_rate_recent", 1.0))
                # Chỉ ước lượng nhóm vắng nhẹ 0..3 buổi (không vượt ngưỡng giảm trừ >=4 buổi để bảo toàn đối soát kế toán 100%)
                att_absent_lookup[sid_d] = max(0, min(3, int(round((1.0 - att_r) * 8.0))))

        def resolve_current_absences(row: pd.Series) -> int:
            explicit = extract_absent_sessions(row["Lý do giảm trừ T9"])
            if explicit >= 4:
                return explicit
            sid_r = str(row["Mã học sinh"]).strip()
            return att_absent_lookup.get(sid_r, 0)

        df_tuition_clean = pd.DataFrame({
            "student_id": df_tuition_raw["Mã học sinh"].astype(str).str.strip(),
            "total_sessions": 8,
            "absent_sessions": df_tuition_raw.apply(resolve_current_absences, axis=1),
            "prev_status_1": df_tuition_raw["Tháng 7 - Trạng thái"].apply(normalize_status),
            "prev_status_2": df_tuition_raw["Tháng 8 - Trạng thái"].apply(normalize_status),
            "has_deduction": (df_tuition_raw["Giảm trừ T9 (Vắng >4b / Hủy buổi)"].fillna(0) > 0).astype(int),
        })
        df_tuition_clean.to_sql("tuition_records", con=engine, schema="dbo", if_exists="append", index=False)

        # 2. AI01 Historical Multi-Cycle: dbo.tuition_historical_cycles
        df_th = pd.read_csv(PROCESSED_DIR / "tuition_history_data.csv")
        df_th_db = df_th.drop(columns=["id"], errors="ignore")
        df_th_db.to_sql("tuition_historical_cycles", con=engine, schema="dbo", if_exists="append", index=False, chunksize=500)

        # 3. AI02 Admission Leads (60 months): dbo.admission_leads
        df_leads = pd.read_csv(PROCESSED_DIR / "admission_leads_full.csv")
        df_leads_db = df_leads.drop(columns=["id"], errors="ignore").copy()
        for dt_col in ("converted_at", "created_at", "updated_at"):
            df_leads_db[dt_col] = pd.to_datetime(df_leads_db[dt_col], errors="coerce").dt.tz_localize(None)
        df_leads_db.to_sql("admission_leads", con=engine, schema="dbo", if_exists="append", index=False, chunksize=500)

        # 4. AI03 Financial Ledger (60 months): dbo.financial_ledger
        df_fin = pd.read_csv(PROCESSED_DIR / "financial_data.csv")
        df_fin_clean = pd.DataFrame({
            "period_month": df_fin["period_str"].astype(str),
            "student_count": df_fin["student_count"].astype(int),
            "new_enrollments": df_fin["new_enrollments"].astype(int) if "new_enrollments" in df_fin.columns else 0,
            "expected_revenue": df_fin["expected_revenue"].astype(float),
            "total_revenue": df_fin["actual_revenue"].astype(float),
            "total_expense": df_fin["total_expenses"].astype(float),
            "marketing_cost": df_fin["cost_marketing"].astype(float),
            "facility_cost": (
                df_fin["cost_rent"].fillna(0)
                + df_fin["cost_cleaning"].fillna(0)
                + df_fin["cost_utilities"].fillna(0)
                + df_fin["cost_maintenance"].fillna(0)
            ).astype(float),
            "staff_cost": (
                df_fin["cost_salary_vn_base"].fillna(0)
                + df_fin["cost_bonus_vn"].fillna(0)
                + df_fin["cost_salary_native"].fillna(0)
                + df_fin["cost_salary_ta"].fillna(0)
            ).astype(float),
            "debt_amount": df_fin["debt_amount"].astype(float),
        })
        df_fin_clean.to_sql("financial_ledger", con=engine, schema="dbo", if_exists="append", index=False)

        # 5. AI02 Student Retention & Re-enrollment: dbo.student_retention_records
        df_ret = pd.read_csv(PROCESSED_DIR / "retention_data.csv")
        df_ret_db = df_ret.drop(columns=["record_id"], errors="ignore")
        df_ret_db.to_sql("student_retention_records", con=engine, schema="dbo", if_exists="append", index=False, chunksize=500)

        # 6. AI02 Student Dropout & Early Warning: dbo.student_dropout_records
        df_drop = pd.read_csv(PROCESSED_DIR / "dropout_data.csv")
        df_drop_db = df_drop.drop(columns=["record_id"], errors="ignore")
        df_drop_db.to_sql("student_dropout_records", con=engine, schema="dbo", if_exists="append", index=False, chunksize=500)

        # 7. AI02 Classes & Capacity: dbo.classes (15 lớp học thật từ DanhSachLop_LichHoc)
        df_cls_raw = pd.read_excel(EXCEL_PATH, sheet_name="DanhSachLop_LichHoc", header=1)
        df_cls_raw = df_cls_raw.dropna(subset=["Mã lớp"]).copy()
        cur_stu = pd.to_numeric(df_cls_raw["Sĩ số hiện tại"], errors="coerce").fillna(0).astype(int)
        max_stu = pd.to_numeric(df_cls_raw["Sĩ số tối đa"], errors="coerce").fillna(25).replace(0, 25).astype(int)
        df_cls_db = pd.DataFrame({
            "class_code": df_cls_raw["Mã lớp"].astype(str).str.strip(),
            "class_name": df_cls_raw["Tên lớp"].astype(str).str.strip(),
            "level_name": df_cls_raw["Cấp độ (Level)"].astype(str).str.strip(),
            "room_name": df_cls_raw["Phòng học"].astype(str).str.strip(),
            "schedule_info": df_cls_raw["Lịch học định kỳ (2 buổi/tuần • 90 phút/buổi)"].astype(str).str.strip(),
            "current_students": cur_stu,
            "max_students": max_stu,
            "occupancy_rate_pct": (cur_stu / max_stu * 100.0).round(2),
            "class_status": df_cls_raw["Trạng thái lớp"].astype(str).str.strip(),
            "vn_teacher_code": df_cls_raw["Mã GV Việt Nam"].astype(str).str.strip(),
            "native_teacher_code": df_cls_raw["Mã GV Nước ngoài (30p/tuần)"].astype(str).str.strip(),
            "ta_code": df_cls_raw["Mã Trợ giảng (TA)"].astype(str).str.strip(),
        })
        df_cls_db.to_sql("classes", con=engine, schema="dbo", if_exists="append", index=False)

        # 8. AI03 Cashbook Vouchers & Receipts: dbo.cashbook_vouchers (chứng từ Q3/2026 từ SoQuyChiTiet_HoaDon)
        df_vch_raw = pd.read_excel(EXCEL_PATH, sheet_name="SoQuyChiTiet_HoaDon", header=1)
        df_vch_raw = df_vch_raw.dropna(subset=["Mã chứng từ"]).copy()
        df_vch_db = pd.DataFrame({
            "voucher_code": df_vch_raw["Mã chứng từ"].astype(str).str.strip(),
            "record_date": parse_vn_date_series(df_vch_raw["Ngày ghi nhận"]),
            "category": df_vch_raw["Hạng mục thu/chi"].astype(str).str.strip(),
            "description": df_vch_raw["Nội dung diễn giải chi tiết (Hóa đơn / Chứng từ thực tế)"].astype(str).str.strip(),
            "counterparty": df_vch_raw["Đối tượng nộp / nhận"].astype(str).str.strip(),
            "payment_method": df_vch_raw["Hình thức thanh toán"].astype(str).str.strip(),
            "transaction_type": df_vch_raw["Loại giao dịch"].astype(str).str.strip(),
            "amount_vnd": pd.to_numeric(df_vch_raw["Số tiền (VNĐ)"], errors="coerce").fillna(0.0).astype(float),
            "approved_by": df_vch_raw["Người duyệt (Manager)"].astype(str).str.strip(),
            "voucher_status": df_vch_raw["Trạng thái"].astype(str).str.strip(),
        })
        df_vch_db.to_sql("cashbook_vouchers", con=engine, schema="dbo", if_exists="append", index=False)

        # 9. Tự động nạp gộp toàn bộ sổ sách đa năm Excel (2019–2025) để khôi phục đủ 197 chứng từ & 84 tháng trên DB mới
        from scripts.ingest_yearly_excels import main as ingest_yearly_main
        ingest_yearly_main()

        n_months_seeded = len(df_fin_clean)
        print("\n" + "=" * 80)
        print(f"🎉 HOÀN TẤT SEED TOÀN BỘ DỮ LIỆU {n_months_seeded} THÁNG VÀO DATABASE neko_edu_ai!")
        print(f"  • dbo.admission_leads           : {len(df_leads_db):,} bản ghi ({n_months_seeded} tháng).")
        print(f"  • dbo.financial_ledger          : {len(df_fin_clean):,} kỳ kế toán ({n_months_seeded} tháng).")
        print(f"  • dbo.tuition_records           : {len(df_tuition_clean):,} học sinh hiện hành.")
        print(f"  • dbo.tuition_historical_cycles : {len(df_th_db):,} chu kỳ học phí lịch sử.")
        print(f"  • dbo.student_retention_records : {len(df_ret_db):,} hồ sơ hoàn thành khóa & tái đăng ký.")
        print(f"  • dbo.student_dropout_records   : {len(df_drop_db):,} hồ sơ theo dõi & kết quả nghỉ học.")
        print(f"  • dbo.classes                   : {len(df_cls_db):,} lớp học & sức chứa phòng học.")
        print(f"  • dbo.cashbook_vouchers         : {len(df_vch_db):,} chứng từ sổ quỹ & hóa đơn chi tiết.")
        print("=" * 80 + "\n")

    except Exception as exc:
        print(f"\n❌ LỖI TRONG QUÁ TRÌNH THỰC THI ETL: {exc}")
        raise


if __name__ == "__main__":
    main()
