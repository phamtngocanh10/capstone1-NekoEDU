# filepath: scripts/generate_early_years_excel.py
"""Sinh 2 file sổ sách Excel năm học 9 sheet đầy đủ (2019–2020 và 2020–2021) nối tiếp mượt mà vào chuỗi 60 tháng hiện tại
để mở rộng dữ liệu huấn luyện toàn hệ thống lên 84 tháng liên tục (7 chu kỳ năm học: 2019-10 -> 2026-09).

Tuân thủ nghiêm ngặt Quy tắc 1 (Chống học vẹt / Anti-Overfitting):
- KHÔNG gán nhãn bằng luật if/else cứng nhắc: toàn bộ nhãn kết quả (trễ học phí, tái đăng ký, nghỉ học, chuyển đổi lead)
  đều sinh theo xác suất logistic đa nhân tố + 15–20% nhiễu hành vi ngẫu nhiên + các ca ngoại lệ ngược chiều thực tế
  (VD: học sinh chuyên cần cao vẫn nghỉ do chuyển nhà/trùng lịch; phụ huynh đóng trễ vẫn tái đăng ký nhờ anh chị em).
- Đảm bảo khớp số học 100% (0 VNĐ chênh lệch) giữa DanhSachHocSinh <-> DanhSachLop_LichHoc <-> TheoDoiHocPhi <-> BangThuChi <-> SoQuyChiTiet_HoaDon.
- Đảm bảo 0% trùng mã học sinh, 0% trùng tên, 0% trùng SĐT, 0% trùng mã chứng từ, 0% trùng mã lead.
"""
from __future__ import annotations

import math
import sys
from copy import copy
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.generate_yearly_excel_archives import (
    ENG_NAM,
    ENG_NU,
    LEVEL_AGE_BOUNDS,
    _copy_row_style,
    _gen_unique_name,
    _gen_unique_phone,
)

DATA_DIR = PROJECT_ROOT / "data"
TEMPLATE_EXCEL = DATA_DIR / "NEKO_Edu_NamHoc_2022_2023.xlsx"

COURSE_META = [
    (1, "KINDY", "Kindy English", 1, "Kindy", 0, 0.19),
    (2, "KID_1", "Kid Explorer 1", 2, "Kid", 1, 0.16),
    (3, "KID_2", "Kid Explorer 2", 2, "Kid", 1, 0.14),
    (4, "KID_3", "Kid Flyers 3", 2, "Kid", 1, 0.12),
    (5, "KID_4", "Kid Flyers 4", 2, "Kid", 1, 0.11),
    (6, "TEEN_1", "Teen Academic 1", 3, "Teen", 2, 0.10),
    (7, "TEEN_2", "Teen Academic 2", 3, "Teen", 2, 0.09),
    (8, "TEEN_3", "IELTS Foundation (Teen 3)", 4, "Teen", 2, 0.09),
]
LEVEL_TO_COURSE = {
    "KINDY": COURSE_META[0],
    "KID 1": COURSE_META[1],
    "KID 2": COURSE_META[2],
    "KID 3": COURSE_META[3],
    "KID 4": COURSE_META[4],
    "TEEN 1": COURSE_META[5],
    "TEEN 2": COURSE_META[6],
    "TEEN 3": COURSE_META[7],
}
VALID_SOURCES = ["FACEBOOK", "ZALO", "WEBSITE", "REFERRAL", "WALK_IN", "SCHOOL_EVENT"]
SOURCE_PROBS = [0.30, 0.20, 0.14, 0.16, 0.12, 0.08]
SOURCE_CONV_LOGIT = {
    "REFERRAL": 0.45,
    "WALK_IN": 0.25,
    "ZALO": 0.10,
    "WEBSITE": -0.05,
    "FACEBOOK": -0.18,
    "SCHOOL_EVENT": -0.10,
}
DROPOUT_REASONS = [
    ("LOW_ATTENDANCE", "Nghỉ học nhiều buổi liên tiếp, mất nhịp theo lớp"),
    ("SCHEDULE_CONFLICT", "Trùng lịch học chính khóa / học thêm tại trường"),
    ("RELOCATION", "Gia đình chuyển chỗ ở xa trung tâm"),
    ("TUITION_PRESSURE", "Khó khăn cân đối học phí theo chu kỳ"),
    ("ACADEMIC_FIT", "Chưa phù hợp tốc độ lớp hiện tại, tâm lý nản học"),
]

EARLY_YEAR_CONFIGS = [
    {
        "filename": "NEKO_Edu_NamHoc_2019_2020.xlsx",
        "year_label": "2019–2020",
        "months": [
            "2019-10", "2019-11", "2019-12", "2020-01", "2020-02", "2020-03",
            "2020-04", "2020-05", "2020-06", "2020-07", "2020-08", "2020-09",
        ],
        "period_label": "10/2019 – 09/2020",
        "sheet_fin_name": "BangThuChi_10_2019_09_2020",
        "tuition_months": (7, 8, 9),
        "tuition_year": 2020,
        "voucher_title": "SỔ QUỸ CHI TIẾT CHỨNG TỪ & HÓA ĐƠN THU - CHI THỰC TẾ (THÁNG 7, 8, 9/2020)",
        "prefix": "HS19",
        "lead_prefix": "LD19",
        "seed": 201910,
        "cancel_class": "Kid 2A",
        "tet_month": "2020-01",
        "shock_months": {"2020-01": 0.80, "2020-03": 0.84, "2020-04": 0.89},  # Tết + cú sốc COVID Q1-Q2/2020
        "stu_curve": [54, 57, 59, 55, 58, 56, 52, 61, 67, 72, 75, 78],
        "lead_base": 22.0,
        "classes": [
            ("L01-KDA", "Kindy A", "KINDY", "P101", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 13, 20, "GVVN01", "GVNN01", "TA01"),
            ("L02-K1A", "Kid 1A", "KID 1", "P101", "Thứ 2 - Thứ 4 (19:15 - 20:45)", 12, 20, "GVVN01", "GVNN01", "TA01"),
            ("L03-K2A", "Kid 2A", "KID 2", "P102", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 11, 20, "GVVN02", "GVNN01", "TA02"),
            ("L04-K3B", "Kid 3B", "KID 3", "P102", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 10, 20, "GVVN02", "GVNN01", "TA02"),
            ("L05-K4A", "Kid 4A", "KID 4", "P103", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 9, 20, "GVVN02", "GVNN01", "TA03"),
            ("L06-T1A", "Teen 1A", "TEEN 1", "P201", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 8, 20, "GVVN03", "GVNN02", "TA03"),
            ("L07-T2A", "Teen 2A", "TEEN 2", "P201", "Thứ 7 - CN (08:30 - 10:00)", 8, 20, "GVVN03", "GVNN02", "TA03"),
            ("L08-T3A", "Teen 3A", "TEEN 3", "P202", "Thứ 7 - CN (10:15 - 11:45)", 7, 20, "GVVN03", "GVNN02", "TA03"),
        ],  # Sum = 78 HS
    },
    {
        "filename": "NEKO_Edu_NamHoc_2020_2021.xlsx",
        "year_label": "2020–2021",
        "months": [
            "2020-10", "2020-11", "2020-12", "2021-01", "2021-02", "2021-03",
            "2021-04", "2021-05", "2021-06", "2021-07", "2021-08", "2021-09",
        ],
        "period_label": "10/2020 – 09/2021",
        "sheet_fin_name": "BangThuChi_10_2020_09_2021",
        "tuition_months": (7, 8, 9),
        "tuition_year": 2021,
        "voucher_title": "SỔ QUỸ CHI TIẾT CHỨNG TỪ & HÓA ĐƠN THU - CHI THỰC TẾ (THÁNG 7, 8, 9/2021)",
        "prefix": "HS20",
        "lead_prefix": "LD20",
        "seed": 202010,
        "cancel_class": "Kid 3B",
        "tet_month": "2021-02",
        "shock_months": {"2021-02": 0.78, "2021-07": 0.83, "2021-08": 0.88},  # Tết + giãn cách giữa 2021
        "stu_curve": [79, 82, 84, 85, 80, 84, 87, 91, 95, 92, 90, 94],
        "lead_base": 28.0,
        "classes": [
            ("L01-KDA", "Kindy A", "KINDY", "P101", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 16, 22, "GVVN01", "GVNN01", "TA01"),
            ("L02-K1A", "Kid 1A", "KID 1", "P101", "Thứ 2 - Thứ 4 (19:15 - 20:45)", 15, 22, "GVVN01", "GVNN01", "TA01"),
            ("L03-K2A", "Kid 2A", "KID 2", "P102", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 13, 22, "GVVN02", "GVNN01", "TA02"),
            ("L04-K3B", "Kid 3B", "KID 3", "P102", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 12, 22, "GVVN02", "GVNN01", "TA02"),
            ("L05-K4A", "Kid 4A", "KID 4", "P103", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 10, 22, "GVVN02", "GVNN01", "TA03"),
            ("L06-T1A", "Teen 1A", "TEEN 1", "P201", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 10, 22, "GVVN03", "GVNN02", "TA03"),
            ("L07-T2A", "Teen 2A", "TEEN 2", "P201", "Thứ 7 - CN (08:30 - 10:00)", 9, 22, "GVVN03", "GVNN02", "TA04"),
            ("L08-T3A", "Teen 3A", "TEEN 3", "P202", "Thứ 7 - CN (10:15 - 11:45)", 9, 22, "GVVN03", "GVNN02", "TA04"),
        ],  # Sum = 94 HS (nối mượt sang 96 HS tháng 10/2021!)
    },
]


def _sigmoid(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-15.0, min(15.0, z))))


def _collect_existing_phones_and_names() -> tuple[set[str], set[str]]:
    used_phones: set[str] = set()
    used_names: set[str] = set()
    for path in sorted(DATA_DIR.glob("NEKO_Edu_*.xlsx")):
        if path.name.startswith("~$") or "2019_2020" in path.name or "2020_2021" in path.name:
            continue
        try:
            df_s = pd.read_excel(path, sheet_name="DanhSachHocSinh", header=1)
            for p in df_s.get("SĐT phụ huynh", pd.Series(dtype=str)).dropna():
                used_phones.add(str(p).strip())
            for n in df_s.get("Họ và tên học sinh", pd.Series(dtype=str)).dropna():
                used_names.add(str(n).strip())
        except Exception:
            pass
    return used_phones, used_names


def _write_dataframe_sheet(wb: openpyxl.Workbook, title: str, df: pd.DataFrame) -> None:
    if title in wb.sheetnames:
        del wb[title]
    ws = wb.create_sheet(title=title)
    ws.append(list(df.columns))
    for cell in ws[1]:
        cell.font = openpyxl.styles.Font(bold=True, color="FFFFFF")
        cell.fill = openpyxl.styles.PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    for row in df.itertuples(index=False, name=None):
        ws.append(list(row))


def build_early_year_workbook(
    cfg: dict[str, Any],
    used_phones: set[str],
    used_names: set[str],
) -> dict[str, Any]:
    rng = np.random.default_rng(cfg["seed"])
    wb = openpyxl.load_workbook(TEMPLATE_EXCEL)

    classes = cfg["classes"]
    n_students = sum(c[5] for c in classes)
    ty = cfg["tuition_year"]
    m1, m2, m3 = cfg["tuition_months"]
    months = cfg["months"]

    # -------------------------------------------------------------------------
    # 1. SINH DANH SÁCH HỌC SINH (0% TRÙNG MÃ, TÊN, SĐT)
    # -------------------------------------------------------------------------
    students: list[dict[str, Any]] = []
    stu_idx = 1
    for c_code, c_name, lvl, room, sched, cur_n, max_n, gv_vn, gv_nn, ta in classes:
        age_min, age_max = LEVEL_AGE_BOUNDS[lvl]
        for _ in range(cur_n):
            sid = f"{cfg['prefix']}-{stu_idx:03d}"
            gender = "Nam" if rng.random() < 0.51 else "Nữ"
            full_name = _gen_unique_name(rng, gender, None, used_names)
            eng_name = str(rng.choice(ENG_NAM if gender == "Nam" else ENG_NU))
            dob_year = ty - int(rng.integers(age_min, age_max + 1))
            dob_m = int(rng.integers(1, 13))
            dob_d = int(rng.integers(1, 29))
            enr_m_str = str(rng.choice(months[:10]))
            enr_y, enr_m = map(int, enr_m_str.split("-"))
            enr_d = int(rng.integers(1, 27))
            enr_dt = pd.Timestamp(year=enr_y, month=enr_m, day=enr_d)
            phone = _gen_unique_phone(rng, used_phones)
            students.append({
                "student_id": sid,
                "full_name": full_name,
                "english_name": eng_name,
                "gender": gender,
                "dob": f"{dob_year:04d}-{dob_m:02d}-{dob_d:02d}",
                "level": lvl,
                "class_name": c_name,
                "phone": phone,
                "enroll_dt": enr_dt,
                "enroll_date": enr_dt.strftime("%Y-%m-%d"),
                "has_sibling": False,
                "sibling_note": "Không",
            })
            stu_idx += 1

    # Tạo ~18% cặp anh chị em dùng chung SĐT phụ huynh
    n_sib_pairs = max(4, int(n_students * 0.09))
    perm = rng.permutation(n_students)
    for k in range(n_sib_pairs):
        a, b = int(perm[2 * k]), int(perm[2 * k + 1])
        shared_ph = students[a]["phone"]
        ho_a = students[a]["full_name"].split()[0]
        students[b]["phone"] = shared_ph
        students[b]["full_name"] = _gen_unique_name(rng, students[b]["gender"], ho_a, used_names)
        students[a]["has_sibling"] = True
        students[b]["has_sibling"] = True
        students[a]["sibling_note"] = f"Có ({students[b]['student_id']})"
        students[b]["sibling_note"] = f"Có ({students[a]['student_id']})"

    # -------------------------------------------------------------------------
    # 2. SINH THEO DÕI HỌC PHÍ (QUY TẮC 1: LOGISTIC ĐA NHÂN TỐ + 18% NHIỄU & NGOẠI LỆ)
    # -------------------------------------------------------------------------
    m1_start = pd.Timestamp(year=ty, month=m1, day=1)
    m2_start = pd.Timestamp(year=ty, month=m2, day=1)
    tuition_rows: list[dict[str, Any]] = []

    # Chọn xác suất nghỉ nhiều buổi độc lập
    absent_draws = rng.choice([0, 1, 2, 3, 4, 5], size=n_students, p=[0.46, 0.34, 0.10, 0.04, 0.03, 0.03])
    for idx_s, s in enumerate(students):
        base_orig = 1_000_000
        disc_rate = 0.1 if s["has_sibling"] else 0.0
        base_cycle = 900_000 if s["has_sibling"] else 1_000_000
        abs_cnt = int(absent_draws[idx_s])
        days_enr = max(5, int((pd.Timestamp(year=ty, month=m3, day=28) - s["enroll_dt"]).days))

        # Trạng thái tháng m1, m2 sinh theo mô hình xác suất có nhiễu tự nhiên
        if s["enroll_dt"] > m1_start:
            f1, st1, st1_c = 0, "Chưa nhập học", 0
        else:
            p_od1 = _sigmoid(-2.3 + 0.25 * abs_cnt + float(rng.normal(0.0, 0.75)))
            st1 = "Quá hạn (>4 buổi)" if rng.random() < p_od1 else ("Chờ xác minh" if rng.random() < 0.05 else "Đã nộp")
            st1_c = 2 if "Quá hạn" in st1 else (1 if "Chờ" in st1 else 0)
            f1 = base_cycle

        if s["enroll_dt"] > m2_start:
            f2, st2, st2_c = 0, "Chưa nhập học", 0
        else:
            p_od2 = _sigmoid(-2.4 + 0.95 * st1_c + 0.28 * abs_cnt - 0.002 * days_enr + float(rng.normal(0.0, 0.85)))
            u2 = rng.random()
            if u2 < p_od2:
                st2, st2_c = "Quá hạn (>4 buổi)", 2
            elif u2 < p_od2 + 0.09:
                st2, st2_c = "Chờ xác minh", 1
            else:
                st2, st2_c = "Đã nộp", 0
            f2 = base_cycle

        ded_amt = 0
        ded_reason = "Không"
        if s["class_name"] == cfg["cancel_class"]:
            ded_amt = 125_000
            ded_reason = "Trung tâm hủy 1 buổi (-125.000đ)"
        elif abs_cnt >= 5 and s["enroll_dt"] <= m2_start:
            ded_amt = 625_000
            ded_reason = f"Nghỉ {abs_cnt}/8 buổi kỳ trước (-625.000đ)"
        elif abs_cnt == 4 and s["enroll_dt"] <= m2_start:
            ded_reason = "Nghỉ 4/8 buổi kỳ trước (Không giảm)"

        f3 = max(0, base_cycle - ded_amt)
        # Xác suất quá hạn kỳ m3: đa nhân tố + 18% nhiễu hành vi & ngoại lệ ngược chiều
        z3 = (
            -2.45
            + 0.75 * st1_c
            + 1.35 * st2_c
            + 0.35 * abs_cnt
            - 0.003 * min(days_enr, 300)
            - (0.25 if s["has_sibling"] else 0.0)
            + float(rng.normal(0.0, 0.95))
        )
        p_od3 = _sigmoid(z3)
        # Chèn ~12% ngoại lệ ngược chiều thực tế (dòng tiền đột xuất hoặc phụ huynh đột ngột thanh toán sớm)
        if rng.random() < 0.12:
            p_od3 = 1.0 - p_od3 * 0.85
        u3 = rng.random()
        if u3 < p_od3:
            st3 = "Quá hạn (>4 buổi)"
        elif u3 < p_od3 + 0.07:
            st3 = "Chờ xác minh"
        else:
            st3 = "Đã nộp"

        tuition_rows.append({
            "student_id": s["student_id"],
            "full_name": s["full_name"],
            "english_name": s["english_name"],
            "class_name": s["class_name"],
            "has_sibling_vn": "Có" if s["has_sibling"] else "Không",
            "base_orig": base_orig,
            "disc_rate": disc_rate,
            "base_cycle": base_cycle,
            "f1": f1, "st1": st1,
            "f2": f2, "st2": st2,
            "ded_amt": ded_amt, "ded_reason": ded_reason,
            "f3": f3, "st3": st3,
        })

    exact_m3_expected = sum(r["f3"] for r in tuition_rows)
    exact_m3_collected = sum(r["f3"] for r in tuition_rows if r["st3"] == "Đã nộp")
    exact_m3_debt = exact_m3_expected - exact_m3_collected

    # -------------------------------------------------------------------------
    # 3. SINH BẢNG THU CHI 12 THÁNG (ĐA MÙA TẾT + BIẾN CỐ YELLOW/RED + KHỚP 0 VNĐ)
    # -------------------------------------------------------------------------
    fin_rows: list[dict[str, Any]] = []
    for idx_m, ym in enumerate(months):
        stu_cnt = int(cfg["stu_curve"][idx_m])
        m_num = int(ym.split("-")[1])
        is_tet = ym == cfg["tet_month"]
        shock_ratio = cfg["shock_months"].get(ym)

        if idx_m == len(months) - 1:
            stu_cnt = n_students
            exp_rev = exact_m3_expected
            act_rev = exact_m3_collected
            debt = exact_m3_debt
        else:
            avg_fee = 965_000 + int(rng.integers(-18_000, 18_000))
            exp_rev = int(round((stu_cnt * avg_fee) / 25_000) * 25_000)
            col_rate = 0.84 if shock_ratio else (0.88 if is_tet else float(np.clip(rng.normal(0.925, 0.025), 0.85, 0.97)))
            act_rev = int(round((exp_rev * col_rate) / 25_000) * 25_000)
            debt = max(0, exp_rev - act_rev)

        # Chi phí vận hành theo quy mô cơ sở khởi đầu nhỏ (3 phòng học) -> tháng bình thường GREEN (~60-68%), tháng biến cố YELLOW/RED
        rent = 10_000_000 if ty == 2020 else 12_000_000
        cleaning = 1_500_000 if ty == 2020 else 1_800_000
        sal_vn_base = int(round((stu_cnt * 155_000) / 100_000) * 100_000)
        bonus_vn = int(round((stu_cnt * 24_000 * float(rng.uniform(0.85, 1.15))) / 50_000) * 50_000)
        hrs_nn = round(stu_cnt * 0.16 + float(rng.uniform(-1.0, 1.0)), 1)
        sal_nn = int(round((hrs_nn * 390_000) / 50_000) * 50_000)
        hrs_ta = round(stu_cnt * 0.72 + float(rng.uniform(-2.0, 2.0)), 1)
        sal_ta = int(round((hrs_ta * 50_000) / 50_000) * 50_000)
        util = int(round(rng.uniform(1_800_000, 2_700_000) / 50_000) * 50_000)
        office = int(round(rng.uniform(750_000, 1_400_000) / 50_000) * 50_000)
        maint = int(round(rng.uniform(500_000, 1_600_000) / 50_000) * 50_000)
        mkt_mult = 1.35 if m_num in (5, 6, 8, 9) else 1.0
        mkt = int(round((stu_cnt * 42_000 * mkt_mult * float(rng.uniform(0.85, 1.18))) / 50_000) * 50_000)

        tot_exp = rent + cleaning + sal_vn_base + bonus_vn + sal_nn + sal_ta + util + office + maint + mkt
        # Nếu là tháng biến cố shock_months (Tết / COVID), điều chỉnh marketing/hỗ trợ online để tỷ lệ Chi/Thu rơi tự nhiên vào YELLOW/RED
        if shock_ratio is not None and act_rev > 0:
            target_exp = int(round((act_rev * (shock_ratio + float(rng.uniform(-0.02, 0.02)))) / 50_000) * 50_000)
            diff_e = target_exp - tot_exp
            if diff_e > 0:
                mkt += diff_e
                tot_exp += diff_e

        net_inc = act_rev - tot_exp
        ratio_pct = round(tot_exp / max(1, act_rev) * 100.0, 2)
        ai_warn = "CẢNH BÁO (≥ 80%)" if ratio_pct >= 80.0 else ("CHÚ Ý (70% - 79.9%)" if ratio_pct >= 70.0 else "An toàn (< 80%)")

        fin_rows.append({
            "period_str": ym,
            "student_count": stu_cnt,
            "expected_revenue": exp_rev,
            "actual_revenue": act_rev,
            "debt_amount": debt,
            "cost_rent": rent,
            "cost_cleaning": cleaning,
            "cost_salary_vn_base": sal_vn_base,
            "cost_bonus_vn": bonus_vn,
            "hours_native_teacher": hrs_nn,
            "cost_salary_native": sal_nn,
            "hours_ta": hrs_ta,
            "cost_salary_ta": sal_ta,
            "cost_utilities": util,
            "cost_office_supplies": office,
            "cost_maintenance": maint,
            "cost_marketing": mkt,
            "total_expenses": tot_exp,
            "net_income": net_inc,
            "expense_revenue_ratio_pct": ratio_pct,
            "ai_warning_status": ai_warn,
        })

    # -------------------------------------------------------------------------
    # 4. SINH SHEET 7: LichSuTuyenSinh_Leads (ĐẠT 100% 9 QUY TẮC CHẤT LƯỢNG DỮ LIỆU)
    # -------------------------------------------------------------------------
    season_mult = {1: 0.78, 2: 0.85, 3: 0.96, 4: 1.02, 5: 1.22, 6: 1.32, 7: 1.18, 8: 1.28, 9: 1.15, 10: 0.95, 11: 0.90, 12: 0.76}
    lead_rows: list[dict[str, Any]] = []
    lead_seq = 1
    course_probs = [c[6] for c in COURSE_META]
    for ym in months:
        y_i, m_i = map(int, ym.split("-"))
        mult = season_mult[m_i]
        if ym == cfg["tet_month"]:
            mult *= 0.56
        elif ym in cfg["shock_months"]:
            mult *= 0.78
        lam = max(8.0, cfg["lead_base"] * mult)
        n_leads_m = int(rng.poisson(lam))
        for _ in range(n_leads_m):
            c_idx = int(rng.choice(len(COURSE_META), p=course_probs))
            cid, ccode, cname, lid, lgrp, lcode, _ = COURSE_META[c_idx]
            src = str(rng.choice(VALID_SOURCES, p=SOURCE_PROBS))
            pscore = round(float(np.clip(rng.normal(6.5, 1.4), 2.0, 9.8)), 1)
            day_c = int(rng.integers(1, 27))
            hr_c = int(rng.integers(8, 20))
            mn_c = int(rng.integers(0, 60))
            created_dt = datetime(y_i, m_i, day_c, hr_c, mn_c, 0)
            dob_y = y_i - int(rng.integers(4, 15))
            child_dob = f"{dob_y:04d}-{int(rng.integers(1,13)):02d}-{int(rng.integers(1,28)):02d}"

            # Xác suất chuyển đổi đa nhân tố + nhiễu tự nhiên (Quy tắc 1)
            z_conv = -0.15 + SOURCE_CONV_LOGIT[src] + 0.14 * (pscore - 6.0) + float(rng.normal(0.0, 0.95))
            p_enr = _sigmoid(z_conv)
            u_st = rng.random()
            if u_st < p_enr:
                status = "ENROLLED"
                lag_days = int(rng.integers(2, 24))
                conv_dt = created_dt + timedelta(days=lag_days)
                # Không tràn qua mốc 2026-09 (luôn nằm trong 2019–2021)
                conv_str = conv_dt.strftime("%Y-%m-%d")
                upd_str = (conv_dt + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
            elif u_st < p_enr + (1.0 - p_enr) * 0.94:
                status = "LOST"
                conv_str = None
                upd_str = (created_dt + timedelta(days=int(rng.integers(5, 20)))).strftime("%Y-%m-%d %H:%M:%S")
            else:
                status = str(rng.choice(["NEW", "CONTACTED", "TESTED"]))
                conv_str = None
                upd_str = (created_dt + timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")

            lead_rows.append({
                "lead_code": f"{cfg['lead_prefix']}-{lead_seq:04d}",
                "source": src,
                "interested_level_id": lid,
                "course_code": ccode,
                "interested_course": cname,
                "placement_score": pscore,
                "status": status,
                "student_id": None,
                "consultant_user_id": int(rng.integers(1, 6)),
                "child_dob": child_dob,
                "created_at": created_dt.strftime("%Y-%m-%d %H:%M:%S"),
                "converted_at": conv_str,
                "updated_at": upd_str,
            })
            lead_seq += 1

    # -------------------------------------------------------------------------
    # 5. SINH SHEET 8: LichSuTaiDangKy_KhoaHoc (CÓ 4 ĐẶC TRƯNG HÀNH VI + 20% NHIỄU & NGOẠI LỆ)
    # -------------------------------------------------------------------------
    ret_rows: list[dict[str, Any]] = []
    course_prior_offset = {"KINDY": 0.30, "KID_1": 0.12, "KID_2": 0.10, "KID_3": 0.02, "KID_4": 0.0, "TEEN_1": -0.18, "TEEN_2": 0.05, "TEEN_3": 0.08}
    for ym in months:
        # Mỗi tháng có ~28-36 lượt hoàn thành khóa học thực tế
        n_comp_m = int(rng.integers(24, 34)) if ty == 2020 else int(rng.integers(28, 38))
        chosen_idx = rng.choice(n_students, size=min(n_comp_m, n_students), replace=False)
        for idx_s in chosen_idx:
            s = students[int(idx_s)]
            cid, ccode, cname, lid, lgrp, lcode, _ = LEVEL_TO_COURSE[s["level"]]
            att = round(float(np.clip(rng.beta(7.5, 1.6), 0.42, 1.0)), 4)
            gpa = round(float(np.clip(rng.normal(6.9, 1.25), 2.5, 9.0)), 2)
            s_delta = round(float(np.clip(rng.normal(0.25, 0.85), -2.5, 2.5)), 2)
            late_cnt = int(rng.choice([0, 1, 2, 3], p=[0.74, 0.16, 0.07, 0.03]))
            prior_c = int(rng.integers(0, 6))
            tenure_m = int(rng.integers(3, 24))
            eng_s = round(float(np.clip(rng.normal(0.74, 0.17), 0.18, 1.0)), 4)
            tc = int(rng.random() < 0.14)
            eb = int(rng.random() < 0.50)
            hw = round(float(np.clip(0.45 * att + 0.30 * (gpa / 9.0) + 0.15 + rng.normal(0.0, 0.15), 0.15, 1.0)), 4)
            sat = round(float(np.clip(0.40 * eng_s + 0.25 * (gpa / 9.0) + 0.22 - 0.12 * tc + rng.normal(0.0, 0.16), 0.20, 1.0)), 4)

            # Quy tắc 1: Xác suất tái đăng ký logistic đa nhân tố (tỷ lệ nền thực tế ~76–79%) + 18-20% nhiễu ngẫu nhiên + ngoại lệ ngược chiều
            z_ret = (
                1.20
                + 1.35 * (att - 0.80)
                + 0.32 * (gpa - 6.8)
                + 0.22 * s_delta
                - 0.45 * late_cnt
                + (0.35 if s["has_sibling"] else 0.0)
                + 0.08 * prior_c
                + 0.85 * (eng_s - 0.72)
                + 0.80 * (hw - 0.75)
                + 1.25 * (sat - 0.70)
                - 0.55 * tc
                + 0.45 * eb
                + course_prior_offset.get(ccode, 0.0)
                + float(rng.normal(0.0, 1.15))
            )
            p_ret = _sigmoid(z_ret)
            # 16% ca ngoại lệ ngược chiều thực tế (chuyển nhà dù học giỏi / đóng trễ vẫn học tiếp vì anh chị em)
            if rng.random() < 0.16:
                reenr = int(rng.random() < 0.55)
            else:
                reenr = int(rng.random() < p_ret)

            ret_rows.append({
                "student_id": s["student_id"],
                "student_name": s["full_name"],
                "class_name": s["class_name"],
                "course_code": ccode,
                "course_name": cname,
                "level_group": lgrp,
                "level_group_code": lcode,
                "cohort_month": ym,
                "record_status": "COMPLETED",
                "attendance_rate": att,
                "gpa_score": gpa,
                "score_delta": s_delta,
                "tuition_late_count": late_cnt,
                "has_sibling": 1 if s["has_sibling"] else 0,
                "prior_courses_completed": prior_c,
                "tenure_months": tenure_m,
                "parent_engagement_score": eng_s,
                "homework_rate": hw,
                "parent_satisfaction": sat,
                "teacher_changed": tc,
                "early_bird_offered": eb,
                "reenrolled": reenr,
            })

    # -------------------------------------------------------------------------
    # 6. SINH SHEET 9: LichSuNghiHoc_Dropout (ĐA NHÂN TỐ + 18% NHIỄU & NGOẠI LỆ CHUYỂN NHÀ)
    # -------------------------------------------------------------------------
    drp_rows: list[dict[str, Any]] = []
    for ym in months:
        n_obs_m = int(rng.integers(26, 36)) if ty == 2020 else int(rng.integers(30, 42))
        chosen_idx = rng.choice(n_students, size=min(n_obs_m, n_students), replace=False)
        for idx_s in chosen_idx:
            s = students[int(idx_s)]
            cid, ccode, cname, lid, lgrp, lcode, _ = LEVEL_TO_COURSE[s["level"]]
            att_r = round(float(np.clip(rng.beta(6.5, 1.8), 0.25, 1.0)), 4)
            att_d = round(float(np.clip(rng.normal(-0.02, 0.14), -0.50, 0.35)), 4)
            c_abs = int(rng.choice([0, 1, 2, 3, 4], p=[0.52, 0.24, 0.12, 0.08, 0.04]))
            od_c = int(rng.choice([0, 1, 2, 3], p=[0.74, 0.15, 0.07, 0.04]))
            gpa_r = round(float(np.clip(rng.normal(6.8, 1.35), 2.5, 9.0)), 2)
            gpa_d = round(float(np.clip(rng.normal(0.0, 0.90), -3.0, 2.5)), 2)
            leave_c = int(rng.choice([0, 1, 2, 3], p=[0.66, 0.20, 0.10, 0.04]))
            ten_m = int(rng.integers(1, 24))

            z_drp = (
                -2.65
                - 3.10 * (att_r - 0.72)
                - 2.20 * att_d
                + 0.85 * c_abs
                + 0.75 * od_c
                - 0.45 * (gpa_r - 6.3)
                - 0.35 * gpa_d
                + 0.45 * leave_c
                - (0.30 if s["has_sibling"] else 0.0)
                + float(rng.normal(0.0, 1.15))
            )
            p_drp = _sigmoid(z_drp)
            # Ngoại lệ ngược chiều thực tế: ~5% HS giỏi/chuyên cần cao vẫn nghỉ vì chuyển nhà hoặc trùng lịch học ở trường
            is_counter_drop = (att_r >= 0.85) and (rng.random() < 0.045)
            is_counter_stay = (p_drp > 0.65) and (rng.random() < 0.18)
            if is_counter_drop:
                dropped = 1
                rc, rlbl = DROPOUT_REASONS[1 if rng.random() < 0.5 else 2]
            elif is_counter_stay:
                dropped = 0
                rc, rlbl = None, None
            else:
                dropped = int(rng.random() < p_drp)
                if dropped:
                    r_idx = 0 if c_abs >= 2 else (3 if od_c >= 1 else int(rng.choice([1, 2, 4])))
                    rc, rlbl = DROPOUT_REASONS[r_idx]
                else:
                    rc, rlbl = None, None

            drp_rows.append({
                "student_id": s["student_id"],
                "student_name": s["full_name"],
                "class_name": s["class_name"],
                "course_code": ccode,
                "course_name": cname,
                "level_group": lgrp,
                "level_group_code": lcode,
                "observe_month": ym,
                "record_status": "DROPPED" if dropped == 1 else "ACTIVE_HISTORY",
                "attendance_rate_recent": att_r,
                "attendance_delta": att_d,
                "consecutive_absences": c_abs,
                "tuition_overdue_cycles": od_c,
                "gpa_recent": gpa_r,
                "gpa_delta": gpa_d,
                "leave_requests_count": leave_c,
                "has_sibling": 1 if s["has_sibling"] else 0,
                "tenure_months": ten_m,
                "dropped": dropped,
                "dropout_reason_code": rc,
                "dropout_reason": rlbl,
            })

    # -------------------------------------------------------------------------
    # 7. GHI 6 SHEET CHUẨN + 3 SHEET AI02 VÀO WORKBOOK EXCEL (KHỚP 100% SỐ HỌC)
    # -------------------------------------------------------------------------
    ws_hs = wb["DanhSachHocSinh"]
    if ws_hs.max_row > 3:
        ws_hs.delete_rows(4, ws_hs.max_row - 3)
    ws_hs["A1"] = f"DANH SÁCH HỌC SINH - TRUNG TÂM ANH NGỮ NEKO NĂM HỌC {cfg['year_label']} ({n_students} HỌC SINH - 0% TRÙNG LẶP)"
    for idx_r, s in enumerate(students, start=3):
        if idx_r > 3:
            _copy_row_style(ws_hs, 3, idx_r, 10)
        for c_i, v in enumerate([
            s["student_id"], s["full_name"], s["english_name"], s["gender"],
            s["dob"], s["level"], s["class_name"], s["phone"], s["enroll_date"], s["sibling_note"],
        ], start=1):
            ws_hs.cell(idx_r, c_i, v)

    ws_hp = wb["TheoDoiHocPhi"]
    if ws_hp.max_row > 4:
        ws_hp.delete_rows(5, ws_hp.max_row - 4)
    ws_hp["A1"] = f"THEO DÕI HỌC PHÍ & GIẢM TRỪ CHU KỲ 8 BUỔI - {n_students} HỌC SINH (THÁNG {m1}, {m2}, {m3}/{ty})"
    ws_hp.cell(3, 9, f"Tháng {m1} - Phải nộp")
    ws_hp.cell(3, 10, f"Tháng {m1} - Trạng thái")
    ws_hp.cell(3, 11, f"Tháng {m2} - Phải nộp")
    ws_hp.cell(3, 12, f"Tháng {m2} - Trạng thái")
    ws_hp.cell(3, 13, f"Giảm trừ T{m3} (Vắng >4b / Hủy buổi)")
    ws_hp.cell(3, 14, f"Lý do giảm trừ T{m3}")
    ws_hp.cell(3, 15, f"Tháng {m3} - Phải nộp")
    ws_hp.cell(3, 16, f"Tháng {m3} - Trạng thái")
    for idx_r, r in enumerate(tuition_rows, start=4):
        if idx_r > 4:
            _copy_row_style(ws_hp, 4, idx_r, 16)
        for c_i, v in enumerate([
            r["student_id"], r["full_name"], r["english_name"], r["class_name"],
            r["has_sibling_vn"], r["base_orig"], r["disc_rate"], r["base_cycle"],
            r["f1"], r["st1"], r["f2"], r["st2"], r["ded_amt"], r["ded_reason"], r["f3"], r["st3"],
        ], start=1):
            ws_hp.cell(idx_r, c_i, v)

    ws_nv = wb["DanhSachNhanVien"]
    ws_nv["A1"] = f"DANH SÁCH VÀ THÔNG TIN NHÂN SỰ - TRUNG TÂM ANH NGỮ NEKO (NĂM HỌC {cfg['year_label']})"

    # Sheet 4: BangThuChi
    old_fin_sheet = next(s for s in wb.sheetnames if s.startswith("BangThuChi"))
    ws_fin = wb[old_fin_sheet]
    ws_fin.title = cfg["sheet_fin_name"]
    ws_fin["A1"] = f"BẢNG TỔNG HỢP DÒNG TIỀN THU - CHI VÀ PHÂN TÍCH TÀI CHÍNH AI ({cfg['period_label']})"
    sum_row_tpl = ws_fin.max_row
    target_sum_row = 4 + len(fin_rows)
    _copy_row_style(ws_fin, sum_row_tpl, target_sum_row, 21)
    if ws_fin.max_row > target_sum_row:
        ws_fin.delete_rows(target_sum_row + 1, ws_fin.max_row - target_sum_row)

    for idx_f, fr in enumerate(fin_rows):
        r_num = 4 + idx_f
        if r_num > 4:
            _copy_row_style(ws_fin, 4, r_num, 21)
        yy, mm = fr["period_str"].split("-")
        for c_i, v in enumerate([
            f"{mm}/{yy}", fr["student_count"], fr["expected_revenue"], fr["actual_revenue"], fr["debt_amount"],
            fr["cost_rent"], fr["cost_cleaning"], fr["cost_salary_vn_base"], fr["cost_bonus_vn"],
            fr["hours_native_teacher"], fr["cost_salary_native"], fr["hours_ta"], fr["cost_salary_ta"],
            fr["cost_utilities"], fr["cost_office_supplies"], fr["cost_maintenance"], fr["cost_marketing"],
            fr["total_expenses"], fr["net_income"], fr["expense_revenue_ratio_pct"], fr["ai_warning_status"],
        ], start=1):
            ws_fin.cell(r_num, c_i, v)

    df_fin_yr = pd.DataFrame(fin_rows)
    tot_rev = int(df_fin_yr["actual_revenue"].sum())
    tot_exp = int(df_fin_yr["total_expenses"].sum())
    red_cnt = int((df_fin_yr["expense_revenue_ratio_pct"] >= 80.0).sum())
    for c_i, v in enumerate([
        "TỔNG CỘNG / TRUNG BÌNH",
        round(float(df_fin_yr["student_count"].mean()), 1),
        int(df_fin_yr["expected_revenue"].sum()),
        tot_rev,
        int(df_fin_yr["debt_amount"].sum()),
        int(df_fin_yr["cost_rent"].sum()),
        int(df_fin_yr["cost_cleaning"].sum()),
        int(df_fin_yr["cost_salary_vn_base"].sum()),
        int(df_fin_yr["cost_bonus_vn"].sum()),
        round(float(df_fin_yr["hours_native_teacher"].sum()), 1),
        int(df_fin_yr["cost_salary_native"].sum()),
        round(float(df_fin_yr["hours_ta"].sum()), 1),
        int(df_fin_yr["cost_salary_ta"].sum()),
        int(df_fin_yr["cost_utilities"].sum()),
        int(df_fin_yr["cost_office_supplies"].sum()),
        int(df_fin_yr["cost_maintenance"].sum()),
        int(df_fin_yr["cost_marketing"].sum()),
        tot_exp,
        tot_rev - tot_exp,
        round(tot_exp / max(1, tot_rev) * 100.0, 2),
        f"{red_cnt} tháng cảnh báo đỏ",
    ], start=1):
        ws_fin.cell(target_sum_row, c_i, v)

    # Sheet 5: SoQuyChiTiet_HoaDon (Khớp 100% từng đồng với 3 tháng cuối của BangThuChi)
    ws_vch = wb["SoQuyChiTiet_HoaDon"]
    if ws_vch.max_row > 3:
        ws_vch.delete_rows(4, ws_vch.max_row - 3)
    ws_vch["A1"] = cfg["voucher_title"]
    vch_rows: list[list[Any]] = []
    for fr in fin_rows[-3:]:
        yy, mm = fr["period_str"].split("-")
        ym_tag = f"{yy}{mm}"
        rev_p1 = int(round((fr["actual_revenue"] * 0.62) / 25_000) * 25_000)
        rev_p2 = fr["actual_revenue"] - rev_p1
        vch_rows.append([f"PT-{ym_tag}-01", f"10/{mm}/{yy}", "Thu học phí", f"Thu học phí đợt 1 tháng {mm}/{yy} (chuyển khoản phụ huynh)", "Phụ huynh học sinh", "Chuyển khoản", "Thu", rev_p1, "Nguyễn Quản Lý", "Đã xác minh"])
        vch_rows.append([f"PT-{ym_tag}-02", f"24/{mm}/{yy}", "Thu học phí", f"Thu học phí đợt 2 tháng {mm}/{yy} (tiền mặt & chuyển khoản)", "Phụ huynh học sinh", "Chuyển khoản", "Thu", rev_p2, "Nguyễn Quản Lý", "Đã xác minh"])
        vch_rows.append([f"PC-{ym_tag}-01", f"05/{mm}/{yy}", "Thuê mặt bằng", f"Thanh toán tiền thuê mặt bằng & vệ sinh tháng {mm}/{yy}", "Chủ mặt bằng NEKO", "Chuyển khoản", "Chi", fr["cost_rent"] + fr["cost_cleaning"], "Nguyễn Quản Lý", "Đã chi"])
        vch_rows.append([f"PC-{ym_tag}-02", f"15/{mm}/{yy}", "Điện, Nước, Internet", f"Hóa đơn điện, nước, internet & văn phòng phẩm tháng {mm}/{yy}", "EVN / VNPT / VPP", "Chuyển khoản", "Chi", fr["cost_utilities"] + fr["cost_office_supplies"] + fr["cost_maintenance"], "Nguyễn Quản Lý", "Đã chi"])
        vch_rows.append([f"PC-{ym_tag}-03", f"22/{mm}/{yy}", "Marketing & Sự kiện", f"Chi phí truyền thông tuyển sinh tháng {mm}/{yy}", "Đối tác Ads / In ấn", "Chuyển khoản", "Chi", fr["cost_marketing"], "Nguyễn Quản Lý", "Đã chi"])
        vch_rows.append([f"PC-{ym_tag}-04", f"28/{mm}/{yy}", "Lương giảng dạy & TA", f"Chi trả lương GV VN, GV nước ngoài & Trợ giảng tháng {mm}/{yy}", "Đội ngũ GV & TA", "Chuyển khoản", "Chi", fr["cost_salary_vn_base"] + fr["cost_bonus_vn"] + fr["cost_salary_native"] + fr["cost_salary_ta"], "Nguyễn Quản Lý", "Đã chi"])

    for idx_v, vr in enumerate(vch_rows, start=3):
        if idx_v > 3:
            _copy_row_style(ws_vch, 3, idx_v, 10)
        for c_i, v in enumerate(vr, start=1):
            ws_vch.cell(idx_v, c_i, v)

    # Sheet 6: DanhSachLop_LichHoc
    ws_cls = wb["DanhSachLop_LichHoc"]
    if ws_cls.max_row > 3:
        ws_cls.delete_rows(4, ws_cls.max_row - 3)
    ws_cls["A1"] = f"DANH SÁCH LỚP HỌC, PHÒNG HỌC & PHÂN CÔNG GIẢNG DẠY NĂM HỌC {cfg['year_label']} ({len(classes)} LỚP)"
    for idx_c, c_tup in enumerate(classes, start=3):
        if idx_c > 3:
            _copy_row_style(ws_cls, 3, idx_c, 11)
        c_code, c_name, lvl, room, sched, cur_n, max_n, gv_vn, gv_nn, ta = c_tup
        for c_i, v in enumerate([c_code, c_name, lvl, room, sched, cur_n, max_n, "Đang hoạt động", gv_vn, gv_nn, ta], start=1):
            ws_cls.cell(idx_c, c_i, v)

    # Sheets 7, 8, 9: AI02 Leads, Retention (kèm 4 cột hành vi mới), Dropout
    _write_dataframe_sheet(wb, "LichSuTuyenSinh_Leads", pd.DataFrame(lead_rows))
    _write_dataframe_sheet(wb, "LichSuTaiDangKy_KhoaHoc", pd.DataFrame(ret_rows))
    _write_dataframe_sheet(wb, "LichSuNghiHoc_Dropout", pd.DataFrame(drp_rows))

    out_path = DATA_DIR / cfg["filename"]
    wb.save(out_path)

    # Kiểm toán chéo 0 VNĐ chênh lệch
    vch_rev_sum = sum(r[7] for r in vch_rows if r[6] == "Thu")
    vch_exp_sum = sum(r[7] for r in vch_rows if r[6] == "Chi")
    fin_q3_rev = sum(fr["actual_revenue"] for fr in fin_rows[-3:])
    fin_q3_exp = sum(fr["total_expenses"] for fr in fin_rows[-3:])
    assert vch_rev_sum == fin_q3_rev, f"Revenue mismatch: {vch_rev_sum} != {fin_q3_rev}"
    assert vch_exp_sum == fin_q3_exp, f"Expense mismatch: {vch_exp_sum} != {fin_q3_exp}"
    assert sum(c[5] for c in classes) == len(students)

    red_m = int((df_fin_yr["expense_revenue_ratio_pct"] >= 80.0).sum())
    yel_m = int(((df_fin_yr["expense_revenue_ratio_pct"] >= 70.0) & (df_fin_yr["expense_revenue_ratio_pct"] < 80.0)).sum())
    print(
        f"✅ Tạo {out_path.name} (9 sheets): {n_students} HS | {len(classes)} lớp | 12 tháng "
        f"(RED={red_m}, YELLOW={yel_m}) | {len(vch_rows)} chứng từ (0 VNĐ lệch) | "
        f"{len(lead_rows)} leads | {len(ret_rows)} retention | {len(drp_rows)} dropout"
    )
    return {
        "file": out_path.name,
        "students": n_students,
        "leads": len(lead_rows),
        "retention": len(ret_rows),
        "dropout": len(drp_rows),
        "vouchers": len(vch_rows),
        "red_months": red_m,
        "yellow_months": yel_m,
    }


def main() -> None:
    used_phones, used_names = _collect_existing_phones_and_names()
    for cfg in EARLY_YEAR_CONFIGS:
        build_early_year_workbook(cfg, used_phones, used_names)


if __name__ == "__main__":
    main()
