"""Preprocessing script for AI03 Financial data with ARPU & Cost Ratios."""
from __future__ import annotations

import sys
from pathlib import Path
import pandas as pd


def process_finance() -> pd.DataFrame:
    project_root = Path(__file__).resolve().parent.parent
    excel_file = project_root / "data" / "NEKO_Edu_387HS_DayDu_6Sheet.xlsx"
    out_dir = project_root / "data" / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not excel_file.exists():
        raise FileNotFoundError(f"File not found: {excel_file}")

    df_raw = pd.read_excel(excel_file, sheet_name="BangThuChi_09_2025_09_2026", header=2)

    rename_map = {
        "Tháng/Năm": "period_str",
        "Số HS đang học": "student_count",
        "Học phí phải thu (VNĐ)": "expected_revenue",
        "Thực thu học phí (VNĐ)": "actual_revenue",
        "Công nợ / Chờ xác minh (VNĐ)": "debt_amount",
        "Thuê mặt bằng (VNĐ)": "cost_rent",
        "Dọn vệ sinh (VNĐ)": "cost_cleaning",
        "Lương cơ bản GV VN (VNĐ)": "cost_salary_vn_base",
        "Thưởng HĐ GV VN (VNĐ)": "cost_bonus_vn",
        "Số giờ GV NN": "hours_native_teacher",
        "Lương GV Nước ngoài (VNĐ)": "cost_salary_native",
        "Số giờ TA": "hours_ta",
        "Lương Trợ giảng TA (VNĐ)": "cost_salary_ta",
        "Điện, Nước, Internet (VNĐ)": "cost_utilities",
        "Đồ văn phòng & In ấn (VNĐ)": "cost_office_supplies",
        "Bảo trì & Sửa chữa (VNĐ)": "cost_maintenance",
        "Marketing & Sự kiện (VNĐ)": "cost_marketing",
        "Tổng chi phí (VNĐ)": "total_expenses",
        "Chênh lệch Thu - Chi (VNĐ)": "net_income",
        "Tỷ lệ Chi/Thu (%)": "expense_revenue_ratio_pct",
        "Trạng thái AI Cảnh báo": "ai_warning_status",
    }
    df = df_raw.rename(columns=rename_map)

    # Lọc bỏ hoàn toàn các dòng chứa "Tổng cộng", "Total", "Sum", "Trung bình" (case-insensitive)
    exclude_pattern = r"(?i)(?:tổng cộng|total|sum|trung bình)"
    df = df.dropna(subset=["period_str"]).copy()
    df = df[~df["period_str"].astype(str).str.contains(exclude_pattern, regex=True)].copy()

    # Chỉ giữ các dòng có định dạng tháng MM/YYYY
    df = df[df["period_str"].astype(str).str.contains(r"\d{1,2}/\d{4}", regex=True)].copy()

    # Chuẩn hóa định dạng thời gian sang YYYY-MM và sắp xếp tăng dần
    def normalize_period(val: str) -> str:
        parts = str(val).strip().split("/")
        if len(parts) == 2:
            return f"{parts[1]}-{parts[0].zfill(2)}"
        return str(val).strip()

    df["period_str"] = df["period_str"].apply(normalize_period)
    df = df.sort_values(by="period_str").reset_index(drop=True)

    # Nối tiếp tự động các tháng tương lai (VD: 2026-10+) đã được nạp vào SQL Server dbo.financial_ledger
    # từ các file Excel năm học mới để không bao giờ bị ghi đè quay về 60 tháng khi retrain liên tục.
    try:
        if str(project_root) not in sys.path:
            sys.path.insert(0, str(project_root))
        from app.database import fetch_financial_ledger

        df_sql = fetch_financial_ledger()
        if df_sql is not None and not df_sql.empty and "period_month" in df_sql.columns:
            existing_periods = set(df["period_str"].astype(str))
            extra_sql = df_sql[~df_sql["period_month"].astype(str).isin(existing_periods)].copy()
            if not extra_sql.empty:
                extra_rows = pd.DataFrame({
                    "period_str": extra_sql["period_month"].astype(str),
                    "student_count": pd.to_numeric(extra_sql["student_count"], errors="coerce").fillna(0).astype(float),
                    "expected_revenue": pd.to_numeric(extra_sql["expected_revenue"], errors="coerce").fillna(0.0).astype(float),
                    "actual_revenue": pd.to_numeric(extra_sql["total_revenue"], errors="coerce").fillna(0.0).astype(float),
                    "debt_amount": pd.to_numeric(extra_sql["debt_amount"], errors="coerce").fillna(0.0).astype(float),
                    "cost_rent": pd.to_numeric(extra_sql.get("facility_cost", 0.0), errors="coerce").fillna(0.0) * 0.75,
                    "cost_cleaning": pd.to_numeric(extra_sql.get("facility_cost", 0.0), errors="coerce").fillna(0.0) * 0.08,
                    "cost_salary_vn_base": pd.to_numeric(extra_sql.get("staff_cost", 0.0), errors="coerce").fillna(0.0) * 0.55,
                    "cost_marketing": pd.to_numeric(extra_sql.get("marketing_cost", 0.0), errors="coerce").fillna(0.0).astype(float),
                    "total_expenses": pd.to_numeric(extra_sql["total_expense"], errors="coerce").fillna(0.0).astype(float),
                    "net_income": (
                        pd.to_numeric(extra_sql["total_revenue"], errors="coerce").fillna(0.0)
                        - pd.to_numeric(extra_sql["total_expense"], errors="coerce").fillna(0.0)
                    ).astype(float),
                })
                df = pd.concat([df, extra_rows], ignore_index=True).sort_values(by="period_str").reset_index(drop=True)
                print(f"➕ [SQL Sync] Đã nối tiếp +{len(extra_rows)} tháng mới từ dbo.financial_ledger (Tổng: {len(df)} tháng).")
    except Exception:
        pass

    # Fixed costs: Rent + Cleaning + Base salary VN teachers
    df["fixed_costs"] = (
        df["cost_rent"].fillna(0)
        + df["cost_cleaning"].fillna(0)
        + df["cost_salary_vn_base"].fillna(0)
    )

    # Variable costs: Total expenses minus Fixed costs
    df["variable_costs"] = df["total_expenses"].fillna(0) - df["fixed_costs"]

    # 1. Feature Engineering: ARPU (Doanh thu bình quân trên mỗi học sinh)
    # ARPU = actual_revenue / student_count (safe division)
    df["ARPU"] = df.apply(
        lambda r: (r["actual_revenue"] / r["student_count"])
        if r["student_count"] > 0
        else 0.0,
        axis=1,
    )

    # 2. Feature Engineering: Tỷ trọng chi phí cố định & Tỷ trọng chi phí biến đổi
    df["fixed_cost_ratio"] = df.apply(
        lambda r: (r["fixed_costs"] / r["total_expenses"])
        if r["total_expenses"] > 0
        else 0.0,
        axis=1,
    )
    df["variable_cost_ratio"] = df.apply(
        lambda r: (r["variable_costs"] / r["total_expenses"])
        if r["total_expenses"] > 0
        else 0.0,
        axis=1,
    )

    # Ratio calculation (safe against zero revenue)
    df["expense_ratio"] = df.apply(
        lambda r: (r["total_expenses"] / r["actual_revenue"])
        if r["actual_revenue"] > 0
        else None,
        axis=1,
    )

    # Risk level classification
    def get_risk_level(ratio: float | None) -> str:
        if ratio is None:
            return "UNKNOWN"
        if ratio >= 0.80:
            return "RED"
        if ratio >= 0.70:
            return "YELLOW"
        return "GREEN"

    df["risk_level"] = df["expense_ratio"].apply(get_risk_level)

    enr_csv = out_dir / "enrollment_monthly.csv"
    if enr_csv.exists():
        try:
            enr_df = pd.read_csv(enr_csv)
            enr_map = dict(zip(enr_df["month"].astype(str), enr_df["enrollment_count"].astype(int)))
            df["new_enrollments"] = df["period_str"].map(enr_map).fillna(0).astype(int)
        except Exception:
            pass

    csv_path = out_dir / "financial_data.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    print(f"Successfully processed {len(df)} financial months into {csv_path}")
    print(f"Risk levels count: {df['risk_level'].value_counts().to_dict()}")
    print("New features added: ARPU, fixed_cost_ratio, variable_cost_ratio")
    print(df[["period_str", "student_count", "actual_revenue", "ARPU", "fixed_cost_ratio", "variable_cost_ratio"]].head(3))
    return df


if __name__ == "__main__":
    try:
        process_finance()
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
