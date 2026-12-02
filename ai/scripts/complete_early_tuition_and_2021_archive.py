# filepath: scripts/complete_early_tuition_and_2021_archive.py
"""Hoàn thiện mắt xích cuối cùng để cả 7/7 năm học (2019–2026, 84 tháng liên tục) không còn bất kỳ tháng khuyết nào:
1. Sinh file năm học còn khuyết: data/NEKO_Edu_NamHoc_2021_2022.xlsx (10/2021 – 08/2022, 162 HS, 9 lớp, 33 chứng từ năm 2022 khớp 0 VNĐ với financial_data.csv).
2. Bổ sung sheet 'LichSuChuKyHocPhi' (nhiễu hành vi đa nhân tố 18%, KHÔNG luật if/else cứng nhắc) vào 3 sổ năm học đầu:
   - NEKO_Edu_NamHoc_2019_2020.xlsx (2019-10 -> 2020-09, 12 tháng)
   - NEKO_Edu_NamHoc_2020_2021.xlsx (2020-10 -> 2021-09, 12 tháng)
   - NEKO_Edu_NamHoc_2021_2022.xlsx (2021-10 -> 2022-08, 11 tháng)
   => Lấp đầy 100% 33 tháng khuyết của AI01 dbo.tuition_historical_cycles thành 83 tháng liên tục (2019-10 -> 2026-08) + kỳ hiện tại 2026-09 = 84 tháng đồng bộ hoàn toàn với AI02 & AI03!
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import scripts.generate_yearly_excel_archives as gya

DATA_DIR = PROJECT_ROOT / "data"
FIN_CSV = DATA_DIR / "processed" / "financial_data.csv"

CFG_2021_2022: dict[str, Any] = {
    "filename": "NEKO_Edu_NamHoc_2021_2022.xlsx",
    "year_label": "2021–2022",
    "start_ym": "2021-10",
    "end_ym": "2022-09",
    "period_label": "10/2021 – 09/2022",
    "sheet_fin_name": "BangThuChi_10_2021_09_2022",
    "tuition_months": (7, 8, 9),
    "tuition_year": 2022,
    "voucher_title": "SỔ QUỸ CHI TIẾT CHỨNG TỪ & HÓA ĐƠN THU - CHI THỰC TẾ (THÁNG 7, 8, 9/2022)",
    "prefix": "HS21",
    "seed": 202110,
    "cancel_class": "Kid 1A",
    "classes": [
        ("L01-KDA", "Kindy A", "KINDY", "P101", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 20, 24, "GVVN01", "GVNN01", "TA01"),
        ("L02-KDB", "Kindy B", "KINDY", "P102", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 18, 24, "GVVN01", "GVNN01", "TA01"),
        ("L03-K1A", "Kid 1A", "KID 1", "P101", "Thứ 2 - Thứ 4 (19:15 - 20:45)", 20, 24, "GVVN01", "GVNN01", "TA02"),
        ("L04-K2A", "Kid 2A", "KID 2", "P103", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 19, 24, "GVVN02", "GVNN01", "TA02"),
        ("L05-K3B", "Kid 3B", "KID 3", "P103", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 18, 24, "GVVN02", "GVNN02", "TA03"),
        ("L06-K4A", "Kid 4A", "KID 4", "P104", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 18, 24, "GVVN03", "GVNN02", "TA03"),
        ("L07-T1A", "Teen 1A", "TEEN 1", "P201", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 17, 24, "GVVN03", "GVNN02", "TA04"),
        ("L08-T2A", "Teen 2A", "TEEN 2", "P202", "Thứ 7 - CN (08:30 - 10:00)", 16, 24, "GVVN04", "GVNN02", "TA04"),
        ("L09-T3A", "Teen 3A", "TEEN 3", "P202", "Thứ 7 - CN (10:15 - 11:45)", 16, 24, "GVVN04", "GVNN02", "TA05"),
    ],  # Sum = 162 HS (nối mượt giữa 94 HS cuối 2021 và 180 HS năm 2022–2023)
}


def _sigmoid(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-15.0, min(15.0, z))))


def _collect_all_used_phones() -> set[str]:
    phones: set[str] = set()
    for p in sorted(DATA_DIR.glob("NEKO_Edu_*.xlsx")):
        if p.name.startswith("~$") or "2021_2022" in p.name:
            continue
        try:
            df_s = pd.read_excel(p, sheet_name="DanhSachHocSinh", header=1)
            for ph in df_s.get("SĐT phụ huynh", pd.Series(dtype=str)).dropna():
                phones.add(str(ph).strip())
        except Exception:
            pass
    return phones


def _map_level_code(lvl: Any) -> int:
    s = str(lvl or "").strip().upper()
    if "KINDY" in s:
        return 0
    if "TEEN" in s or "IELTS" in s:
        return 2
    return 1


def _build_monthly_tuition_cycles(
    xlsx_path: Path, months: list[str], seed: int
) -> pd.DataFrame:
    """Sinh chuỗi chu kỳ học phí hàng tháng đầy đủ cho toàn năm học với nhiễu xác suất đa nhân tố (~18%)."""
    rng = np.random.default_rng(seed)
    df_hs = pd.read_excel(xlsx_path, sheet_name="DanhSachHocSinh", header=1).dropna(subset=["Mã học sinh"])

    # Nhận diện cặp anh/chị/em theo SĐT phụ huynh
    phone_counts = df_hs["SĐT phụ huynh"].astype(str).str.strip().value_counts().to_dict()
    students = []
    for _, r in df_hs.iterrows():
        sid = str(r["Mã học sinh"]).strip()
        phone = str(r.get("SĐT phụ huynh", "")).strip()
        has_sib = 1 if phone_counts.get(phone, 0) >= 2 else 0
        raw_enr = r.get("Thời gian vào học")
        enr_dt = pd.to_datetime(raw_enr, errors="coerce")
        if pd.isna(enr_dt):
            enr_dt = pd.Timestamp(f"{months[0]}-01") - pd.Timedelta(days=60)
        students.append({
            "student_id": sid,
            "phone": phone,
            "has_sibling_num": has_sib,
            "level_group_code": _map_level_code(r.get("Level")),
            "enroll_dt": enr_dt,
            "enrollment_month": int(enr_dt.month),
            # Khả năng thanh toán nền ẩn của từng gia đình (latent trait liên tục + chồng lấn)
            "latent_risk": float(rng.normal(0.0, 0.85)),
            "prev_t7": 0,
            "prev_t8": 0,
        })

    rows: list[dict[str, Any]] = []
    for m_idx, ym in enumerate(months):
        yy, mm = [int(x) for x in ym.split("-")]
        ref_dt = pd.Timestamp(year=yy, month=mm, day=25)
        is_tet_or_holiday = 1 if mm in (1, 2) else 0

        # Trạng thái gia đình kỳ trước để tạo sibling_payment_risk_flag thực tế
        phone_late_prev: dict[str, int] = {}
        for st in students:
            if st["prev_t8"] > 0 or st["prev_t7"] > 0:
                phone_late_prev[st["phone"]] = phone_late_prev.get(st["phone"], 0) + 1

        for st in students:
            days_enr = max(5, int((ref_dt - st["enroll_dt"]).days))
            if days_enr < 7 and m_idx > 0:
                days_enr = int(rng.integers(8, 24))  # Cold-start học viên mới kỳ đầu

            t7 = st["prev_t7"]
            t8 = st["prev_t8"]
            sib_risk = 1 if (st["has_sibling_num"] == 1 and phone_late_prev.get(st["phone"], 0) >= 1 and rng.random() < 0.72) else 0

            # Số buổi vắng theo phân phối tự nhiên (0..5 buổi), có nhiễu
            abs_probs = [0.46, 0.25, 0.14, 0.08, 0.04, 0.03] if st["latent_risk"] < 0.7 else [0.22, 0.22, 0.20, 0.17, 0.11, 0.08]
            absent_sessions = int(rng.choice([0, 1, 2, 3, 4, 5], p=abs_probs))
            abs_rate = round(absent_sessions / 8.0, 4)
            is_centre_cancel = 1 if rng.random() < 0.06 else 0
            is_stu_abs_ded = 1 if absent_sessions > 4 else 0
            paid_streak = int(t7 == 0) + int(t8 == 0)
            tenure_x_abs = round(abs_rate / (days_enr + 30.0), 6)

            # Mô hình xác suất đa nhân tố + nhiễu Gaussian ~18% + ca ngoại lệ ngược chiều (KHÔNG if/else cứng)
            # Khớp tỷ lệ quá hạn nền tự nhiên ~14-16% như giai đoạn 2022-2026 (tránh lệch base-rate)
            loyal_guard = 1 if (days_enr >= 180 and t7 == 0 and t8 == 1 and absent_sessions <= 1) else 0
            z = (
                -3.95
                + 1.95 * (1 if t8 == 1 else (2.10 if t8 == 2 else 0.0))
                + 0.70 * (1 if t7 == 1 else (0.95 if t7 == 2 else 0.0))
                - 0.85 * paid_streak
                + 2.40 * abs_rate
                + 0.85 * sib_risk
                - 0.65 * loyal_guard
                - 0.25 * st["has_sibling_num"]
                + 0.30 * is_tet_or_holiday
                + 0.40 * st["latent_risk"]
                + float(rng.normal(0.0, 0.90))
            )
            # Bảo vệ thực tế Cold-Start (< 20 ngày, 0 vắng -> xác suất trễ rất thấp)
            if days_enr < 20 and absent_sessions == 0 and t8 <= 1:
                z -= 1.25
            p_overdue = _sigmoid(z)

            # Chèn ~2.5% ca ngoại lệ ngược chiều tự nhiên (quên đóng đột xuất dù ổn định / hoặc đóng kịp phút chót)
            if rng.random() < 0.025:
                p_overdue = 1.0 - p_overdue
            target_od = 1 if rng.random() < p_overdue else 0

            # Chuẩn bị trạng thái chu kỳ kế tiếp (hầu hết quá hạn sau khi nhắc sẽ thanh toán lại kỳ kế)
            if target_od == 1:
                next_st = 2 if rng.random() < 0.35 else 1
            elif rng.random() < (0.11 + 0.04 * is_tet_or_holiday):
                next_st = 1
            else:
                next_st = 0

            rows.append({
                "cycle_month": ym,
                "student_id": st["student_id"],
                "has_sibling_num": st["has_sibling_num"],
                "t7_status_code": t7,
                "t8_status_code": t8,
                "is_centre_cancel_deduction": is_centre_cancel,
                "is_student_absent_deduction": is_stu_abs_ded,
                "absent_sessions": absent_sessions,
                "absent_rate_prev": abs_rate,
                "days_since_enrollment": days_enr,
                "enrollment_month": st["enrollment_month"],
                "level_group_code": st["level_group_code"],
                "sibling_payment_risk_flag": sib_risk,
                "paid_streak_2m": paid_streak,
                "tenure_x_absent": tenure_x_abs,
                "target_overdue": target_od,
            })
            st["prev_t7"] = st["prev_t8"]
            st["prev_t8"] = next_st

    return pd.DataFrame(rows)


def _write_cycle_sheet(xlsx_path: Path, df_cyc: pd.DataFrame) -> None:
    wb = openpyxl.load_workbook(xlsx_path)
    sname = "LichSuChuKyHocPhi"
    if sname in wb.sheetnames:
        del wb[sname]
    ws = wb.create_sheet(title=sname)
    cols = list(df_cyc.columns)
    ws.append(cols)
    for rec in df_cyc.itertuples(index=False, name=None):
        ws.append(list(rec))
    wb.save(xlsx_path)
    wb.close()


def main() -> None:
    df_fin_all = pd.read_csv(FIN_CSV)
    # Sử dụng NEKO_Edu_387HS_DayDu_6Sheet.xlsx làm khuôn mẫu chuẩn rồi bỏ 3 sheet mở rộng 60 tháng của bản 2025-2026
    gya.TEMPLATE_EXCEL = DATA_DIR / "NEKO_Edu_387HS_DayDu_6Sheet.xlsx"

    used_phones = _collect_all_used_phones()
    info = gya.build_year_workbook(CFG_2021_2022, df_fin_all, used_phones)
    out_21 = DATA_DIR / CFG_2021_2022["filename"]
    wb21 = openpyxl.load_workbook(out_21)
    for extra_sn in ("LichSuTuyenSinh_60Thang", "LichSuTaiDangKy_KhoaHoc", "LichSuNghiHoc_Dropout"):
        if extra_sn in wb21.sheetnames:
            del wb21[extra_sn]
    wb21.save(out_21)
    wb21.close()
    print(
        f"✅ Tạo {info['file']} | {info['year']} | {info['students']} HS | "
        f"{info['classes']} lớp | {info['fin_months']} tháng | {info['vouchers']} chứng từ năm 2022"
    )

    # Bổ sung sheet LichSuChuKyHocPhi đầy đủ từng tháng cho 3 năm học đầu (2019-10 -> 2022-08)
    targets = [
        (
            DATA_DIR / "NEKO_Edu_NamHoc_2019_2020.xlsx",
            [f"2019-{m:02d}" for m in range(10, 13)] + [f"2020-{m:02d}" for m in range(1, 10)],
            201901,
        ),
        (
            DATA_DIR / "NEKO_Edu_NamHoc_2020_2021.xlsx",
            [f"2020-{m:02d}" for m in range(10, 13)] + [f"2021-{m:02d}" for m in range(1, 10)],
            202001,
        ),
        (
            DATA_DIR / "NEKO_Edu_NamHoc_2021_2022.xlsx",
            [f"2021-{m:02d}" for m in range(10, 13)] + [f"2022-{m:02d}" for m in range(1, 9)],
            202101,
        ),
    ]
    for path, months, seed in targets:
        df_cyc = _build_monthly_tuition_cycles(path, months, seed)
        _write_cycle_sheet(path, df_cyc)
        od_rate = df_cyc["target_overdue"].mean() * 100.0
        print(
            f"✅ Bổ sung sheet LichSuChuKyHocPhi vào {path.name}: "
            f"{len(df_cyc):,} chu kỳ ({months[0]} -> {months[-1]}, {len(months)} tháng, tỷ lệ quá hạn {od_rate:.1f}%)"
        )


if __name__ == "__main__":
    main()
