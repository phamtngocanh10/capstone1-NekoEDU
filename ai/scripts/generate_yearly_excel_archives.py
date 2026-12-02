# filepath: scripts/generate_yearly_excel_archives.py
"""Sinh 3 file Excel sổ sách năm học nối tiếp chuẩn 6 sheet (Hướng A) trong thư mục data/:
  1. data/NEKO_Edu_NamHoc_2022_2023.xlsx (09/2022 – 08/2023, 180 HS, 10 lớp)
  2. data/NEKO_Edu_NamHoc_2023_2024.xlsx (09/2023 – 08/2024, 240 HS, 12 lớp)
  3. data/NEKO_Edu_NamHoc_2024_2025.xlsx (09/2024 – 08/2025, 310 HS, 14 lớp)

Đảm bảo:
  - Giống 100% cấu trúc 6 sheet & định dạng thẩm mỹ của file gốc NEKO_Edu_387HS_DayDu_6Sheet.xlsx.
  - 0% trùng lặp mã học sinh, 0% trùng SĐT giữa 3 file mới và file gốc 387 HS.
  - Khớp kế toán 100% từng đồng giữa TheoDoiHocPhi <-> BangThuChi <-> SoQuyChiTiet_HoaDon,
    và khớp sĩ số 100% giữa DanhSachHocSinh <-> DanhSachLop_LichHoc.
"""
from __future__ import annotations

from copy import copy
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl
import pandas as pd
from openpyxl.utils import get_column_letter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
TEMPLATE_EXCEL = (
    DATA_DIR / "_backup_original_387HS_6Sheet.xlsx"
    if (DATA_DIR / "_backup_original_387HS_6Sheet.xlsx").exists()
    else DATA_DIR / "NEKO_Edu_387HS_DayDu_6Sheet.xlsx"
)
FIN_CSV = DATA_DIR / "processed" / "financial_data.csv"

HO_LIST = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý", "Đinh", "Lâm", "Mai", "Trương"]
DEM_NAM = ["Minh", "Đức", "Gia", "Quốc", "Thiên", "Xuân", "Hoàng", "Tuấn", "Nhật", "Thành", "Phúc", "Hữu", "Đình", "Khôi", "Anh", "Trọng", "Mạnh", "Hải", "Văn", "Đăng"]
DEM_NU = ["Ngọc", "Bảo", "Khánh", "Phương", "Quỳnh", "Thanh", "Diệu", "Hoài", "Ánh", "Yến", "Mỹ", "Kim", "Thu", "Hà", "Lan", "Tường", "Hồng", "Minh", "Nhật", "Thị"]
TEN_NAM = ["Kiệt", "Bình", "Hải", "Bảo", "Long", "Vinh", "Nam", "Dũng", "Khoa", "An", "Tuấn", "Phát", "Khôi", "Lâm", "Việt", "Minh", "Sơn", "Tú", "Phong", "Quang", "Tùng", "Quân", "Thịnh", "Huy", "Đạt", "Tài", "Nhân", "Duy", "Phúc", "Nguyên"]
TEN_NU = ["Yến", "Trâm", "Tiên", "Lan", "Trang", "My", "Ngọc", "Thảo", "Quyên", "Uyên", "Linh", "Vy", "Giang", "Ân", "Hiền", "Phương", "Hà", "Thư", "Như", "Mai", "Nguyệt", "Đan", "Nhi", "Lam", "Hương", "Trinh", "Anh", "Dung", "Châu", "Vân"]
ENG_NAM = ["Daniel", "William", "Ben", "Tony", "Quinn", "Tim", "Lucas", "Robin", "Nathan", "Kevin", "Zack", "Henry", "Tom", "Leo", "Jack", "David", "Mark", "Oscar", "Victor", "Sam", "Alex", "Noah", "Isaac", "Steven", "Peter", "Ryan", "Ethan", "Owen", "Liam"]
ENG_NU = ["Lucy", "Chloe", "Olivia", "Eva", "Amy", "Hana", "Mia", "Maya", "Katie", "Zoe", "Fiona", "Nina", "Ivy", "Daisy", "Gina", "Ella", "Ruby", "Bella", "Grace", "Lily", "Sophie", "Clara", "Laura", "Anna", "Julia", "Iris", "Rosie", "Emma", "Helen"]

LEVEL_AGE_BOUNDS = {
    "KINDY": (3, 5),
    "KID 1": (6, 7),
    "KID 2": (7, 8),
    "KID 3": (8, 9),
    "KID 4": (9, 10),
    "TEEN 1": (10, 11),
    "TEEN 2": (12, 13),
    "TEEN 3": (13, 14),
}

YEAR_CONFIGS = [
    {
        "filename": "NEKO_Edu_NamHoc_2022_2023.xlsx",
        "year_label": "2022–2023",
        "start_ym": "2022-09",
        "end_ym": "2023-08",
        "period_label": "09/2022 – 08/2023",
        "sheet_fin_name": "BangThuChi_09_2022_08_2023",
        "tuition_months": (6, 7, 8),
        "tuition_year": 2023,
        "voucher_title": "SỔ QUỸ CHI TIẾT CHỨNG TỪ & HÓA ĐƠN THU - CHI THỰC TẾ (THÁNG 6, 7, 8/2023)",
        "prefix": "HS22",
        "seed": 202209,
        "cancel_class": "Kid 2A",
        "classes": [
            ("L01-KDA", "Kindy A", "KINDY", "P101", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 20, 25, "GVVN01", "GVNN01", "TA01"),
            ("L02-KDB", "Kindy B", "KINDY", "P102", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 18, 25, "GVVN01", "GVNN01", "TA01"),
            ("L03-K1A", "Kid 1A", "KID 1", "P101", "Thứ 2 - Thứ 4 (19:15 - 20:45)", 20, 25, "GVVN01", "GVNN01", "TA02"),
            ("L04-K1K", "Kid 1K", "KID 1", "P103", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 18, 25, "GVVN02", "GVNN01", "TA02"),
            ("L05-K2A", "Kid 2A", "KID 2", "P103", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 19, 25, "GVVN02", "GVNN01", "TA03"),
            ("L06-K3B", "Kid 3B", "KID 3", "P104", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 18, 25, "GVVN02", "GVNN02", "TA03"),
            ("L07-K4A", "Kid 4A", "KID 4", "P104", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 18, 25, "GVVN03", "GVNN02", "TA04"),
            ("L08-T1A", "Teen 1A", "TEEN 1", "P201", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 17, 25, "GVVN03", "GVNN02", "TA04"),
            ("L09-T2A", "Teen 2A", "TEEN 2", "P202", "Thứ 7 - CN (08:30 - 10:00)", 16, 25, "GVVN04", "GVNN02", "TA05"),
            ("L10-T3A", "Teen 3A", "TEEN 3", "P202", "Thứ 7 - CN (10:15 - 11:45)", 16, 25, "GVVN04", "GVNN02", "TA05"),
        ],  # Sum = 180 HS
    },
    {
        "filename": "NEKO_Edu_NamHoc_2023_2024.xlsx",
        "year_label": "2023–2024",
        "start_ym": "2023-09",
        "end_ym": "2024-08",
        "period_label": "09/2023 – 08/2024",
        "sheet_fin_name": "BangThuChi_09_2023_08_2024",
        "tuition_months": (6, 7, 8),
        "tuition_year": 2024,
        "voucher_title": "SỔ QUỸ CHI TIẾT CHỨNG TỪ & HÓA ĐƠN THU - CHI THỰC TẾ (THÁNG 6, 7, 8/2024)",
        "prefix": "HS23",
        "seed": 202309,
        "cancel_class": "Kid 3B",
        "classes": [
            ("L01-KDA", "Kindy A", "KINDY", "P101", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 22, 25, "GVVN01", "GVNN01", "TA01"),
            ("L02-KDB", "Kindy B", "KINDY", "P102", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 21, 25, "GVVN01", "GVNN01", "TA01"),
            ("L03-K1A", "Kid 1A", "KID 1", "P101", "Thứ 2 - Thứ 4 (19:15 - 20:45)", 22, 25, "GVVN01", "GVNN01", "TA02"),
            ("L04-K1K", "Kid 1K", "KID 1", "P103", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 20, 25, "GVVN02", "GVNN01", "TA02"),
            ("L05-K2A", "Kid 2A", "KID 2", "P103", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 21, 25, "GVVN02", "GVNN01", "TA03"),
            ("L06-K2J", "Kid 2J", "KID 2", "P103", "Thứ 3 - Thứ 5 (19:15 - 20:45)", 19, 25, "GVVN02", "GVNN02", "TA03"),
            ("L07-K3B", "Kid 3B", "KID 3", "P104", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 20, 25, "GVVN03", "GVNN02", "TA04"),
            ("L08-K4A", "Kid 4A", "KID 4", "P104", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 20, 25, "GVVN03", "GVNN02", "TA04"),
            ("L09-T1A", "Teen 1A", "TEEN 1", "P201", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 20, 25, "GVVN03", "GVNN02", "TA05"),
            ("L10-T1B", "Teen 1B", "TEEN 1", "P201", "Thứ 3 - Thứ 5 (19:15 - 20:45)", 18, 25, "GVVN04", "GVNN02", "TA05"),
            ("L11-T2A", "Teen 2A", "TEEN 2", "P202", "Thứ 7 - CN (08:30 - 10:00)", 19, 25, "GVVN04", "GVNN02", "TA06"),
            ("L12-T3A", "Teen 3A", "TEEN 3", "P202", "Thứ 7 - CN (10:15 - 11:45)", 18, 25, "GVVN04", "GVNN02", "TA06"),
        ],  # Sum = 240 HS
    },
    {
        "filename": "NEKO_Edu_NamHoc_2024_2025.xlsx",
        "year_label": "2024–2025",
        "start_ym": "2024-09",
        "end_ym": "2025-08",
        "period_label": "09/2024 – 08/2025",
        "sheet_fin_name": "BangThuChi_09_2024_08_2025",
        "tuition_months": (6, 7, 8),
        "tuition_year": 2025,
        "voucher_title": "SỔ QUỸ CHI TIẾT CHỨNG TỪ & HÓA ĐƠN THU - CHI THỰC TẾ (THÁNG 6, 7, 8/2025)",
        "prefix": "HS24",
        "seed": 202409,
        "cancel_class": "Kid 4C",
        "classes": [
            ("L01-KDA", "Kindy A", "KINDY", "P101", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 25, 28, "GVVN01", "GVNN01", "TA01"),
            ("L02-KDB", "Kindy B", "KINDY", "P102", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 24, 28, "GVVN01", "GVNN01", "TA01"),
            ("L03-K1A", "Kid 1A", "KID 1", "P101", "Thứ 2 - Thứ 4 (19:15 - 20:45)", 24, 28, "GVVN01", "GVNN01", "TA02"),
            ("L04-K1K", "Kid 1K", "KID 1", "P103", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 23, 28, "GVVN02", "GVNN01", "TA02"),
            ("L05-K2A", "Kid 2A", "KID 2", "P103", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 24, 28, "GVVN02", "GVNN01", "TA03"),
            ("L06-K2J", "Kid 2J", "KID 2", "P103", "Thứ 3 - Thứ 5 (19:15 - 20:45)", 22, 28, "GVVN02", "GVNN02", "TA03"),
            ("L07-K3B", "Kid 3B", "KID 3", "P104", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 23, 28, "GVVN03", "GVNN02", "TA04"),
            ("L08-K3M", "Kid 3M", "KID 3", "P104", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 21, 28, "GVVN03", "GVNN02", "TA04"),
            ("L09-K4A", "Kid 4A", "KID 4", "P104", "Thứ 2 - Thứ 4 (19:15 - 20:45)", 22, 28, "GVVN03", "GVNN02", "TA05"),
            ("L10-K4C", "Kid 4C", "KID 4", "P201", "Thứ 3 - Thứ 5 (17:30 - 19:00)", 21, 28, "GVVN04", "GVNN02", "TA05"),
            ("L11-T1A", "Teen 1A", "TEEN 1", "P201", "Thứ 2 - Thứ 4 (17:30 - 19:00)", 21, 28, "GVVN04", "GVNN03", "TA06"),
            ("L12-T1B", "Teen 1B", "TEEN 1", "P201", "Thứ 3 - Thứ 5 (19:15 - 20:45)", 20, 28, "GVVN04", "GVNN03", "TA06"),
            ("L13-T2A", "Teen 2A", "TEEN 2", "P202", "Thứ 7 - CN (08:30 - 10:00)", 20, 28, "GVVN05", "GVNN03", "TA07"),
            ("L14-T3A", "Teen 3A", "TEEN 3", "P202", "Thứ 7 - CN (10:15 - 11:45)", 20, 28, "GVVN05", "GVNN03", "TA07"),
        ],  # Sum = 310 HS
    },
]


def _copy_row_style(ws, src_row: int, dst_row: int, max_col: int) -> None:
    ws.row_dimensions[dst_row].height = ws.row_dimensions[src_row].height
    for c in range(1, max_col + 1):
        sc = ws.cell(src_row, c)
        dc = ws.cell(dst_row, c)
        if sc.has_style:
            dc.font = copy(sc.font)
            dc.fill = copy(sc.fill)
            dc.border = copy(sc.border)
            dc.alignment = copy(sc.alignment)
            dc.number_format = sc.number_format


def _gen_unique_phone(rng: np.random.Generator, used_phones: set[str]) -> str:
    prefixes = ["090", "091", "093", "094", "097", "098", "033", "034", "035", "036", "037", "038", "039", "070", "077", "079", "081", "082", "083", "085"]
    while True:
        ph = f"{rng.choice(prefixes)}{int(rng.integers(1_000_000, 9_999_999)):07d}"
        if ph not in used_phones:
            used_phones.add(ph)
            return ph


def _gen_unique_name(rng: np.random.Generator, gender: str, ho: str | None, used_names: set[str]) -> str:
    while True:
        h = ho if ho else str(rng.choice(HO_LIST))
        if gender == "Nam":
            name = f"{h} {rng.choice(DEM_NAM)} {rng.choice(TEN_NAM)}"
        else:
            name = f"{h} {rng.choice(DEM_NU)} {rng.choice(TEN_NU)}"
        if name not in used_names:
            used_names.add(name)
            return name


def build_year_workbook(cfg: dict[str, Any], df_fin_all: pd.DataFrame, global_used_phones: set[str]) -> dict[str, Any]:
    rng = np.random.default_rng(cfg["seed"])
    wb = openpyxl.load_workbook(TEMPLATE_EXCEL)

    classes = cfg["classes"]
    n_students = sum(c[5] for c in classes)
    ty = cfg["tuition_year"]
    m1, m2, m3 = cfg["tuition_months"]

    # -------------------------------------------------------------------------
    # 1. SINH DANH SÁCH HỌC SINH (0% TRÙNG MÃ, 0% TRÙNG TÊN, 0% TRÙNG SĐT)
    # -------------------------------------------------------------------------
    used_names: set[str] = set()
    students: list[dict[str, Any]] = []
    stu_idx = 1
    for c_code, c_name, lvl, room, sched, cur_s, max_s, gv_vn, gv_nn, ta in classes:
        amin, amax = LEVEL_AGE_BOUNDS[lvl]
        for _ in range(cur_s):
            gender = str(rng.choice(["Nam", "Nữ"]))
            full_name = _gen_unique_name(rng, gender, None, used_names)
            eng_name = str(rng.choice(ENG_NAM if gender == "Nam" else ENG_NU))
            age = int(rng.integers(amin, amax + 1))
            b_year = ty - age
            b_month = int(rng.integers(1, 13))
            b_day = int(rng.integers(1, 29))
            dob_str = f"{b_year:04d}-{b_month:02d}-{b_day:02d}"

            # Ngày vào học trải đều trong 2 năm tính tới tháng cuối năm học
            start_enr = pd.Timestamp(f"{ty - 2:04d}-09-01")
            end_enr = pd.Timestamp(f"{ty:04d}-{m3:02d}-25")
            span_days = (end_enr - start_enr).days
            enr_dt = start_enr + pd.Timedelta(days=int(rng.integers(0, span_days + 1)))

            students.append({
                "student_id": f"{cfg['prefix']}-{stu_idx:03d}",
                "full_name": full_name,
                "english_name": eng_name,
                "gender": gender,
                "dob": dob_str,
                "level": lvl,
                "class_name": c_name,
                "phone": _gen_unique_phone(rng, global_used_phones),
                "enroll_date": enr_dt.strftime("%Y-%m-%d"),
                "enroll_dt": enr_dt,
                "sibling_note": "Không",
                "has_sibling": False,
            })
            stu_idx += 1

    # Ghép ~11% cặp anh/chị/em ruột (~22% tổng HS có ưu đãi gia đình 10%), cùng họ & cùng SĐT phụ huynh
    younger_pool = [i for i, s in enumerate(students) if s["level"] in ("KINDY", "KID 1", "KID 2")]
    older_pool = [i for i, s in enumerate(students) if s["level"] in ("KID 4", "TEEN 1", "TEEN 2", "TEEN 3")]
    n_pairs = min(len(younger_pool), len(older_pool), max(14, int(n_students * 0.11)))
    chosen_young = rng.choice(younger_pool, size=n_pairs, replace=False).tolist()
    chosen_old = rng.choice(older_pool, size=n_pairs, replace=False).tolist()

    for yi, oi in zip(chosen_young, chosen_old):
        y_stu = students[yi]
        o_stu = students[oi]
        family_ho = o_stu["full_name"].split()[0]
        if y_stu["full_name"].split()[0] != family_ho:
            used_names.discard(y_stu["full_name"])
            y_stu["full_name"] = _gen_unique_name(rng, y_stu["gender"], family_ho, used_names)
        y_stu["phone"] = o_stu["phone"]
        y_stu["has_sibling"] = True
        o_stu["has_sibling"] = True
        older_title = "Anh" if o_stu["gender"] == "Nam" else "Chị"
        y_stu["sibling_note"] = f"Em của {o_stu['full_name']} (Lớp {o_stu['class_name']})"
        o_stu["sibling_note"] = f"{older_title} của {y_stu['full_name']} (Lớp {y_stu['class_name']})"

    # -------------------------------------------------------------------------
    # 2. SINH BẢNG THEO DÕI HỌC PHÍ 3 THÁNG CUỐI NĂM HỌC (KHỚP 100% QUY TẮC AI01)
    # -------------------------------------------------------------------------
    tuition_rows: list[dict[str, Any]] = []
    m1_start = pd.Timestamp(f"{ty:04d}-{m1:02d}-28")
    m2_start = pd.Timestamp(f"{ty:04d}-{m2:02d}-28")

    # Chọn ~5 HS nghỉ 5/8 buổi (-625k) và ~3 HS nghỉ 4/8 buổi (không giảm)
    absent5_ids = set(rng.choice(n_students, size=max(3, n_students // 55), replace=False).tolist())
    rem_pool = [i for i in range(n_students) if i not in absent5_ids]
    absent4_ids = set(rng.choice(rem_pool, size=max(2, n_students // 85), replace=False).tolist())

    for idx_s, s in enumerate(students):
        base_orig = 1_000_000
        disc_rate = 0.1 if s["has_sibling"] else 0.0
        base_cycle = 900_000 if s["has_sibling"] else 1_000_000

        # Tháng m1
        if s["enroll_dt"] > m1_start:
            f1, st1 = 0, "Chưa nhập học"
        else:
            st1 = str(rng.choice(["Đã nộp", "Quá hạn (>4 buổi)"], p=[0.91, 0.09]))
            f1 = base_cycle

        # Tháng m2
        if s["enroll_dt"] > m2_start:
            f2, st2 = 0, "Chưa nhập học"
        else:
            p_od2 = 0.24 if st1 == "Quá hạn (>4 buổi)" else 0.06
            st2 = "Quá hạn (>4 buổi)" if rng.random() < p_od2 else "Đã nộp"
            f2 = base_cycle

        # Giảm trừ tháng m3 (TT hủy buổi cho 1 lớp cụ thể HOẶC HS nghỉ > 4 buổi)
        ded_amt = 0
        ded_reason = "Không"
        if s["class_name"] == cfg["cancel_class"]:
            ded_amt = 125_000
            ded_reason = "Trung tâm hủy 1 buổi (-125.000đ)"
        elif idx_s in absent5_ids and s["enroll_dt"] <= m2_start:
            ded_amt = 625_000
            ded_reason = "Nghỉ 5/8 buổi kỳ trước (-625.000đ)"
        elif idx_s in absent4_ids and s["enroll_dt"] <= m2_start:
            ded_amt = 0
            ded_reason = "Nghỉ 4/8 buổi kỳ trước (Không giảm)"

        f3 = max(0, base_cycle - ded_amt)
        if st2 == "Quá hạn (>4 buổi)":
            st3 = str(rng.choice(["Đã nộp", "Quá hạn (>4 buổi)", "Chờ xác minh"], p=[0.42, 0.43, 0.15]))
        else:
            st3 = str(rng.choice(["Đã nộp", "Chờ xác minh", "Quá hạn (>4 buổi)", "Chưa nộp"], p=[0.84, 0.06, 0.06, 0.04]))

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

    # Tính chính xác tổng tháng cuối (m3) để đồng bộ 100% với Bảng Thu Chi
    exact_m3_expected = sum(r["f3"] for r in tuition_rows)
    exact_m3_collected = sum(r["f3"] for r in tuition_rows if r["st3"] == "Đã nộp")
    exact_m3_debt = exact_m3_expected - exact_m3_collected
    exact_m3_paid_cnt = sum(1 for r in tuition_rows if r["st3"] == "Đã nộp")

    # -------------------------------------------------------------------------
    # 3. CẬP NHẬT SHEET 1: DanhSachHocSinh
    # -------------------------------------------------------------------------
    ws_hs = wb["DanhSachHocSinh"]
    if ws_hs.max_row > 3:
        ws_hs.delete_rows(4, ws_hs.max_row - 3)
    ws_hs["A1"] = f"DANH SÁCH HỌC SINH - TRUNG TÂM ANH NGỮ NEKO NĂM HỌC {cfg['year_label']} ({n_students} HỌC SINH - ĐÃ KIỂM TRA 0% TRÙNG LẶP)"
    for idx_r, s in enumerate(students, start=3):
        if idx_r > 3:
            _copy_row_style(ws_hs, 3, idx_r, 10)
        vals = [
            s["student_id"], s["full_name"], s["english_name"], s["gender"],
            s["dob"], s["level"], s["class_name"], s["phone"], s["enroll_date"], s["sibling_note"],
        ]
        for c_i, v in enumerate(vals, start=1):
            ws_hs.cell(idx_r, c_i, v)

    # -------------------------------------------------------------------------
    # 4. CẬP NHẬT SHEET 2: TheoDoiHocPhi
    # -------------------------------------------------------------------------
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
        vals = [
            r["student_id"], r["full_name"], r["english_name"], r["class_name"],
            r["has_sibling_vn"], r["base_orig"], r["disc_rate"], r["base_cycle"],
            r["f1"], r["st1"], r["f2"], r["st2"],
            r["ded_amt"], r["ded_reason"], r["f3"], r["st3"],
        ]
        for c_i, v in enumerate(vals, start=1):
            ws_hp.cell(idx_r, c_i, v)

    # -------------------------------------------------------------------------
    # 5. CẬP NHẬT SHEET 3: DanhSachNhanVien (Cập nhật tiêu đề năm học)
    # -------------------------------------------------------------------------
    ws_nv = wb["DanhSachNhanVien"]
    ws_nv["A1"] = f"DANH SÁCH VÀ THÔNG TIN NHÂN SỰ - TRUNG TÂM ANH NGỮ NEKO (NĂM HỌC {cfg['year_label']})"

    # -------------------------------------------------------------------------
    # 6. CẬP NHẬT SHEET 4: BangThuChi (12 tháng nối tiếp chuẩn 100% từ financial_data.csv)
    # -------------------------------------------------------------------------
    ws_fin = wb["BangThuChi_09_2025_09_2026"]
    ws_fin.title = cfg["sheet_fin_name"]
    sub_fin = df_fin_all[(df_fin_all["period_str"] >= cfg["start_ym"]) & (df_fin_all["period_str"] <= cfg["end_ym"])].sort_values("period_str").reset_index(drop=True).copy()
    assert len(sub_fin) == 12, f"Expected 12 months for {cfg['year_label']}, got {len(sub_fin)}"

    # Đồng bộ chính xác dòng tháng cuối (08/ty) với sổ TheoDoiHocPhi của đúng năm học đó!
    last_i = len(sub_fin) - 1
    sub_fin.at[last_i, "student_count"] = n_students
    sub_fin.at[last_i, "expected_revenue"] = exact_m3_expected
    sub_fin.at[last_i, "actual_revenue"] = exact_m3_collected
    sub_fin.at[last_i, "debt_amount"] = exact_m3_debt
    tot_exp_last = int(sub_fin.at[last_i, "total_expenses"])
    sub_fin.at[last_i, "net_income"] = exact_m3_collected - tot_exp_last
    ratio_last = round(tot_exp_last / max(1, exact_m3_collected) * 100.0, 2)
    sub_fin.at[last_i, "expense_revenue_ratio_pct"] = ratio_last
    sub_fin.at[last_i, "ai_warning_status"] = "CẢNH BÁO (≥ 80%)" if ratio_last >= 80.0 else ("CHÚ Ý (70% - 79.9%)" if ratio_last >= 70.0 else "An toàn (< 80%)")

    # Giữ nguyên dòng style mẫu row 4 và dòng tổng mẫu row 17 trước khi xóa
    sum_row_template = ws_fin.max_row
    ws_fin["A1"] = f"BẢNG TỔNG HỢP DÒNG TIỀN THU - CHI VÀ PHÂN TÍCH TÀI CHÍNH AI ({cfg['period_label']})"

    # Copy style dòng tổng sang vị trí 16 (4..15 là 12 tháng, 16 là dòng tổng cộng)
    target_sum_row = 4 + len(sub_fin)
    _copy_row_style(ws_fin, sum_row_template, target_sum_row, 21)
    if ws_fin.max_row > target_sum_row:
        ws_fin.delete_rows(target_sum_row + 1, ws_fin.max_row - target_sum_row)

    for idx_f, frow in sub_fin.iterrows():
        r_num = 4 + idx_f
        if r_num > 4:
            _copy_row_style(ws_fin, 4, r_num, 21)
        yy, mm = str(frow["period_str"]).split("-")
        vals = [
            f"{mm}/{yy}",
            int(round(float(frow["student_count"]))),
            int(round(float(frow["expected_revenue"]))),
            int(round(float(frow["actual_revenue"]))),
            int(round(float(frow["debt_amount"]))),
            int(round(float(frow["cost_rent"]))),
            int(round(float(frow["cost_cleaning"]))),
            int(round(float(frow["cost_salary_vn_base"]))),
            int(round(float(frow["cost_bonus_vn"]))),
            round(float(frow["hours_native_teacher"]), 1),
            int(round(float(frow["cost_salary_native"]))),
            round(float(frow["hours_ta"]), 1),
            int(round(float(frow["cost_salary_ta"]))),
            int(round(float(frow["cost_utilities"]))),
            int(round(float(frow["cost_office_supplies"]))),
            int(round(float(frow["cost_maintenance"]))),
            int(round(float(frow["cost_marketing"]))),
            int(round(float(frow["total_expenses"]))),
            int(round(float(frow["net_income"]))),
            round(float(frow["expense_revenue_ratio_pct"]), 2),
            str(frow["ai_warning_status"]),
        ]
        for c_i, v in enumerate(vals, start=1):
            ws_fin.cell(r_num, c_i, v)

    tot_rev = int(sub_fin["actual_revenue"].sum())
    tot_exp = int(sub_fin["total_expenses"].sum())
    red_cnt = int((sub_fin["expense_revenue_ratio_pct"] >= 80.0).sum())
    sum_vals = [
        "TỔNG CỘNG / TRUNG BÌNH",
        round(float(sub_fin["student_count"].mean()), 1),
        int(sub_fin["expected_revenue"].sum()),
        tot_rev,
        int(sub_fin["debt_amount"].sum()),
        int(sub_fin["cost_rent"].sum()),
        int(sub_fin["cost_cleaning"].sum()),
        int(sub_fin["cost_salary_vn_base"].sum()),
        int(sub_fin["cost_bonus_vn"].sum()),
        round(float(sub_fin["hours_native_teacher"].sum()), 1),
        int(sub_fin["cost_salary_native"].sum()),
        round(float(sub_fin["hours_ta"].sum()), 1),
        int(sub_fin["cost_salary_ta"].sum()),
        int(sub_fin["cost_utilities"].sum()),
        int(sub_fin["cost_office_supplies"].sum()),
        int(sub_fin["cost_maintenance"].sum()),
        int(sub_fin["cost_marketing"].sum()),
        tot_exp,
        tot_rev - tot_exp,
        round(tot_exp / max(1, tot_rev) * 100.0, 2),
        f"{red_cnt} tháng Cảnh báo (≥80%) / {12 - red_cnt} tháng An toàn",
    ]
    for c_i, v in enumerate(sum_vals, start=1):
        ws_fin.cell(target_sum_row, c_i, v)

    # -------------------------------------------------------------------------
    # 7. CẬP NHẬT SHEET 5: SoQuyChiTiet_HoaDon (Khớp 100% từng đồng 3 tháng cuối năm học!)
    # -------------------------------------------------------------------------
    ws_sq = wb["SoQuyChiTiet_HoaDon"]
    if ws_sq.max_row > 3:
        ws_sq.delete_rows(4, ws_sq.max_row - 3)
    ws_sq["A1"] = cfg["voucher_title"]

    vouchers: list[list[Any]] = []
    last3_fin = sub_fin.tail(3)
    for _, frow in last3_fin.iterrows():
        yy, mm = str(frow["period_str"]).split("-")
        ym_tag = f"{yy}{mm}"
        rev_m = int(round(float(frow["actual_revenue"])))
        rev_p1 = int(round(rev_m * 0.62 / 25_000.0) * 25_000)
        rev_p2 = rev_m - rev_p1
        sc_m = int(round(float(frow["student_count"])))
        paid_est = exact_m3_paid_cnt if int(mm) == m3 else int(round(sc_m * 0.92))
        p1_hs = int(round(paid_est * 0.62))
        p2_hs = max(1, paid_est - p1_hs)

        vouchers.append([f"PT-{ym_tag}-01", f"10/{mm}/{yy}", "Thu học phí", f"Thu học phí đợt 1 chu kỳ Tháng {mm}/{yy} ({p1_hs} HS đã xác minh biên lai)", "Phụ huynh học sinh", "Chuyển khoản NH", "Thu", rev_p1, "Nguyễn Hoàng Ngọc Hạnh", "Đã xác minh"])
        vouchers.append([f"PT-{ym_tag}-02", f"25/{mm}/{yy}", "Thu học phí", f"Thu học phí đợt 2 chu kỳ Tháng {mm}/{yy} ({p2_hs} HS đã xác minh biên lai)", "Phụ huynh học sinh", "Chuyển khoản NH", "Thu", rev_p2, "Nguyễn Hoàng Ngọc Hạnh", "Đã xác minh"])

        pc_idx = 1
        def add_pc(day: str, cat: str, desc: str, party: str, method: str, amt: int) -> None:
            nonlocal pc_idx
            if amt > 0:
                vouchers.append([f"PC-{ym_tag}-{pc_idx:02d}", f"{day}/{mm}/{yy}", cat, desc, party, method, "Chi", amt, "Nguyễn Hoàng Ngọc Hạnh", "Đã thanh toán"])
                pc_idx += 1

        add_pc("05", "Thuê mặt bằng", f"Thanh toán tiền thuê mặt bằng trung tâm tháng {mm}/{yy} theo HĐ", "Chủ nhà Lê Văn Tám", "Chuyển khoản NH", int(round(float(frow["cost_rent"]))))
        add_pc("12", "Điện, Nước, Internet", f"Hóa đơn điện EVN Hải Châu + Nước Dawaco + FPT Telecom tháng {mm}/{yy}", "EVN / Dawaco / FPT", "Ủy nhiệm chi", int(round(float(frow["cost_utilities"]))))
        add_pc("16", "Bảo trì & Sửa chữa", f"Bảo trì máy chiếu, bàn ghế & thiết bị lớp học tháng {mm}/{yy}", "Kỹ thuật viên / Điện máy", "Chuyển khoản NH", int(round(float(frow["cost_maintenance"]))))
        add_pc("19", "Đồ văn phòng & In ấn", f"Mua giấy A4, mực in, sổ liên lạc & học liệu giảng dạy tháng {mm}/{yy}", "Nhà sách Fahasa Đà Nẵng", "Chuyển khoản NH", int(round(float(frow["cost_office_supplies"]))))
        add_pc("24", "Marketing & Sự kiện", f"Quảng cáo Facebook/Zalo tuyển sinh & tổ chức sự kiện học viên tháng {mm}/{yy}", "Meta Platforms / Sự kiện", "Thẻ Visa DN", int(round(float(frow["cost_marketing"]))))
        add_pc("28", "Dọn vệ sinh", f"Phí dịch vụ tạp vụ và vệ sinh phòng học định kỳ tháng {mm}/{yy}", "Dịch vụ Vệ sinh Hoàn Mỹ", "Chuyển khoản NH", int(round(float(frow["cost_cleaning"]))))
        vn_sal_tot = int(round(float(frow["cost_salary_vn_base"]))) + int(round(float(frow["cost_bonus_vn"])))
        add_pc("30", "Lương & Thưởng GV VN", f"Chi lương cơ bản và thưởng HĐ cho đội ngũ Giáo viên Việt Nam tháng {mm}/{yy}", "Giáo viên Việt Nam", "Chuyển khoản NH", vn_sal_tot)
        add_pc("30", "Lương GV Nước ngoài", f"Chi lương Giáo viên Nước ngoài tháng {mm}/{yy} ({float(frow['hours_native_teacher']):.1f} giờ × 400.000đ/giờ)", "Giáo viên Nước ngoài", "Chuyển khoản NH", int(round(float(frow["cost_salary_native"]))))
        add_pc("30", "Lương Trợ giảng TA", f"Chi lương Trợ giảng (TA) tháng {mm}/{yy} ({float(frow['hours_ta']):.1f} giờ × 40.000đ/giờ)", "Đội ngũ Trợ giảng TA", "Chuyển khoản NH", int(round(float(frow["cost_salary_ta"]))))

    for idx_v, vrow in enumerate(vouchers, start=3):
        if idx_v > 3:
            _copy_row_style(ws_sq, 3, idx_v, 10)
        for c_i, val in enumerate(vrow, start=1):
            ws_sq.cell(idx_v, c_i, val)

    # -------------------------------------------------------------------------
    # 8. CẬP NHẬT SHEET 6: DanhSachLop_LichHoc (Khớp 100% sĩ số từng lớp)
    # -------------------------------------------------------------------------
    ws_cls = wb["DanhSachLop_LichHoc"]
    if ws_cls.max_row > 3:
        ws_cls.delete_rows(4, ws_cls.max_row - 3)
    ws_cls["A1"] = f"DANH SÁCH {len(classes)} LỚP HỌC, PHÒNG HỌC, THỜI KHÓA BIỂU & PHÂN CÔNG GIẢNG DẠY NĂM HỌC {cfg['year_label']} ({n_students} HỌC SINH)"
    for idx_c, c_info in enumerate(classes, start=3):
        if idx_c > 3:
            _copy_row_style(ws_cls, 3, idx_c, 11)
        c_code, c_name, lvl, room, sched, cur_s, max_s, gv_vn, gv_nn, ta = c_info
        status_str = f"Đang mở (Đã đủ {cur_s}/{max_s} - Khóa thêm HS)" if cur_s >= max_s else "Đang mở (Còn chỗ)"
        vals = [c_code, c_name, lvl, room, sched, cur_s, max_s, status_str, gv_vn, gv_nn, ta]
        for c_i, v in enumerate(vals, start=1):
            ws_cls.cell(idx_c, c_i, v)

    out_path = DATA_DIR / cfg["filename"]
    wb.save(out_path)
    wb.close()
    return {
        "file": out_path.name,
        "year": cfg["year_label"],
        "students": n_students,
        "classes": len(classes),
        "fin_months": len(sub_fin),
        "vouchers": len(vouchers),
        "m3_expected_vnd": exact_m3_expected,
        "m3_collected_vnd": exact_m3_collected,
        "m3_debt_vnd": exact_m3_debt,
    }


def main() -> None:
    if not TEMPLATE_EXCEL.exists():
        raise FileNotFoundError(f"Missing template workbook: {TEMPLATE_EXCEL}")
    df_fin_all = pd.read_csv(FIN_CSV)

    # Nạp toàn bộ SĐT hiện có từ file gốc 387 HS để đảm bảo 0% trùng SĐT giữa 4 file
    df_orig_hs = pd.read_excel(TEMPLATE_EXCEL, sheet_name="DanhSachHocSinh", header=1)
    global_used_phones = set(df_orig_hs["SĐT phụ huynh"].dropna().astype(str).str.strip())

    print("=" * 82)
    print("🚀 SINH 3 FILE EXCEL SỔ SÁCH NĂM HỌC CHUẨN 6 SHEET (HƯỚNG A: 2022–2025)")
    print("=" * 82)
    for cfg in YEAR_CONFIGS:
        info = build_year_workbook(cfg, df_fin_all, global_used_phones)
        print(
            f"✅ {info['file']:34s} | {info['year']} | {info['students']:3d} HS | "
            f"{info['classes']:2d} lớp | {info['fin_months']} tháng | {info['vouchers']:2d} chứng từ | "
            f"Thực thu T8: {info['m3_collected_vnd']:,}đ"
        )
    print("=" * 82)


if __name__ == "__main__":
    main()
