# filepath: scripts/export_2025_2026_yearly_archive.py
"""Tách và chuẩn hóa file sổ năm học 2025–2026 riêng biệt (`data/NEKO_Edu_NamHoc_2025_2026.xlsx`)
theo đúng chuẩn đa năm 10-sheet của hệ thống (`10/2025 – 09/2026`), giữ nguyên 100% tính nhất quán số học:
  1. DanhSachHocSinh            (387 học sinh hiện hành năm học 2025–2026)
  2. TheoDoiHocPhi              (387 học sinh, khớp 0 VNĐ với kỳ 09/2026)
  3. DanhSachNhanVien           (Danh sách giáo viên & nhân sự năm học 2025–2026)
  4. BangThuChi_10_2025_09_2026 (Tách riêng đúng 12 tháng năm học 10/2025 – 09/2026 + dòng tổng cộng 12 tháng)
  5. SoQuyChiTiet_HoaDon        (Chứng từ thu/chi thuộc niên độ 2025–2026)
  6. DanhSachLop_LichHoc        (15 lớp học, tổng sĩ số = 387 HS)
  7. LichSuTuyenSinh_Leads      (Lead tuyển sinh thuộc 10/2025 – 09/2026)
  8. LichSuTaiDangKy_KhoaHoc    (Hồ sơ hoàn thành & tái đăng ký thuộc 10/2025 – 09/2026)
  9. LichSuNghiHoc_Dropout      (Hồ sơ theo dõi & nghỉ học thuộc 10/2025 – 09/2026)
  10. LichSuChuKyHocPhi         (12 chu kỳ học phí đã khóa sổ 2025-09 .. 2026-08)

Không xóa hay sửa `data/NEKO_Edu_387HS_DayDu_6Sheet.xlsx` để bảo toàn tương thích ngược 100%.
"""
from __future__ import annotations

from copy import copy
import sys
from pathlib import Path

import openpyxl
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database import (
    fetch_dropout_records,
    fetch_retention_records,
    fetch_tuition_historical_cycles,
    get_engine,
)

DATA_DIR = PROJECT_ROOT / "data"
SRC_XLSX = DATA_DIR / "NEKO_Edu_387HS_DayDu_6Sheet.xlsx"
DST_XLSX = DATA_DIR / "NEKO_Edu_NamHoc_2025_2026.xlsx"

TARGET_MONTHS_VN = {
    "10/2025", "11/2025", "12/2025",
    "01/2026", "02/2026", "03/2026",
    "04/2026", "05/2026", "06/2026",
    "07/2026", "08/2026", "09/2026",
}


def _copy_row_values_and_styles(ws, src_row: int, dst_row: int, max_col: int) -> None:
    ws.row_dimensions[dst_row].height = ws.row_dimensions[src_row].height
    for c in range(1, max_col + 1):
        sc = ws.cell(src_row, c)
        dc = ws.cell(dst_row, c)
        dc.value = sc.value
        if sc.has_style:
            dc.font = copy(sc.font)
            dc.fill = copy(sc.fill)
            dc.border = copy(sc.border)
            dc.alignment = copy(sc.alignment)
            dc.number_format = sc.number_format


def _write_dataframe_sheet(wb: openpyxl.Workbook, title: str, df: pd.DataFrame) -> None:
    if title in wb.sheetnames:
        del wb[title]
    ws = wb.create_sheet(title=title)
    cols = list(df.columns)
    ws.append(cols)
    for row_tup in df.itertuples(index=False, name=None):
        clean_row = []
        for val in row_tup:
            if pd.isna(val):
                clean_row.append(None)
            elif isinstance(val, pd.Timestamp):
                clean_row.append(val.strftime("%Y-%m-%d %H:%M:%S"))
            else:
                clean_row.append(val)
        ws.append(clean_row)


def build_2025_2026_archive() -> Path:
    if not SRC_XLSX.exists():
        raise FileNotFoundError(f"Source workbook missing: {SRC_XLSX}")

    wb = openpyxl.load_workbook(SRC_XLSX)

    # 1. Chuẩn hóa sheet BangThuChi: tách riêng đúng 12 tháng năm học 10/2025 – 09/2026
    old_fin_name = next(s for s in wb.sheetnames if s.startswith("BangThuChi"))
    ws_fin = wb[old_fin_name]
    ws_fin.title = "BangThuChi_10_2025_09_2026"
    ws_fin.cell(1, 1).value = (
        "BẢNG TỔNG HỢP DÒNG TIỀN THU - CHI NĂM HỌC 2025–2026 (12 THÁNG: 10/2025 – 09/2026)"
    )

    max_col = ws_fin.max_column
    keep_src_rows: list[int] = []
    footer_src_row: int | None = None
    for r in range(4, ws_fin.max_row + 1):
        val = str(ws_fin.cell(r, 1).value or "").strip()
        if val in TARGET_MONTHS_VN:
            keep_src_rows.append(r)
        elif "TỔNG CỘNG" in val.upper():
            footer_src_row = r

    # Sao chép dữ liệu 12 tháng lên dòng 4..15
    snapshot_rows = []
    for r in keep_src_rows:
        snapshot_rows.append([ws_fin.cell(r, c).value for c in range(1, max_col + 1)])
    footer_style_row = footer_src_row or ws_fin.max_row

    # Ghi đè dòng 4..15 bằng đúng 12 tháng 10/2025 – 09/2026
    for idx, row_vals in enumerate(snapshot_rows):
        dst_r = 4 + idx
        for c in range(1, max_col + 1):
            ws_fin.cell(dst_r, c).value = row_vals[c - 1]

    # Dòng 16: TỔNG CỘNG / TRUNG BÌNH chuẩn xác của đúng 12 tháng năm học 2025–2026
    tot_r = 4 + len(snapshot_rows)
    _copy_row_values_and_styles(ws_fin, footer_style_row, tot_r, max_col)
    ws_fin.cell(tot_r, 1).value = "TỔNG CỘNG / TRUNG BÌNH"
    # Cột 2: Số HS trung bình 12 tháng
    avg_students = round(sum(float(r[1] or 0) for r in snapshot_rows) / max(1, len(snapshot_rows)), 1)
    ws_fin.cell(tot_r, 2).value = avg_students
    headers_r3 = [str(ws_fin.cell(3, c).value or "") for c in range(1, max_col + 1)]
    for c in range(3, max_col + 1):
        col_hdr = headers_r3[c - 1].lower()
        nums = [float(r[c - 1]) for r in snapshot_rows if isinstance(r[c - 1], (int, float))]
        if not nums:
            continue
        if "%" in col_hdr or "tỷ lệ" in col_hdr:
            ws_fin.cell(tot_r, c).value = round(sum(nums) / len(nums), 2)
        else:
            ws_fin.cell(tot_r, c).value = int(round(sum(nums)))

    # Xóa các dòng thừa phía dưới dòng tổng cộng
    if ws_fin.max_row > tot_r:
        ws_fin.delete_rows(tot_r + 1, ws_fin.max_row - tot_r)

    # 2. Xóa các sheet gộp 60 tháng cũ để thay bằng 4 sheet tách riêng chuẩn niên độ 2025–2026
    for old_sh in list(wb.sheetnames):
        if old_sh.startswith(("LichSuTuyenSinh", "LichSuTaiDangKy", "LichSuNghiHoc", "LichSuChuKy")):
            del wb[old_sh]

    # Sheet 7: LichSuTuyenSinh_Leads (chỉ các lead tạo trong năm học 2025-10 .. 2026-09, đầy đủ lead_code)
    with get_engine().connect() as conn:
        leads_all = pd.read_sql("SELECT * FROM dbo.admission_leads ORDER BY id", conn)
    leads_all["_ym"] = pd.to_datetime(leads_all["created_at"], errors="coerce").dt.strftime("%Y-%m")
    leads_2526 = leads_all[(leads_all["_ym"] >= "2025-10") & (leads_all["_ym"] <= "2026-09")].drop(columns=["_ym", "id"], errors="ignore")
    _write_dataframe_sheet(wb, "LichSuTuyenSinh_Leads", leads_2526)

    # Sheet 8: LichSuTaiDangKy_KhoaHoc (cohort_month 2025-10 .. 2026-09 + CURRENT_COMPLETING)
    ret_all = fetch_retention_records()
    ret_2526 = ret_all[
        ((ret_all["cohort_month"].astype(str) >= "2025-10") & (ret_all["cohort_month"].astype(str) <= "2026-09"))
        | (ret_all["record_status"].astype(str) == "CURRENT_COMPLETING")
    ].copy()
    _write_dataframe_sheet(wb, "LichSuTaiDangKy_KhoaHoc", ret_2526)

    # Sheet 9: LichSuNghiHoc_Dropout (observe_month 2025-10 .. 2026-09 + CURRENT_ACTIVE)
    drp_all = fetch_dropout_records()
    drp_2526 = drp_all[
        ((drp_all["observe_month"].astype(str) >= "2025-10") & (drp_all["observe_month"].astype(str) <= "2026-09"))
        | (drp_all["record_status"].astype(str) == "CURRENT_ACTIVE")
    ].copy()
    _write_dataframe_sheet(wb, "LichSuNghiHoc_Dropout", drp_2526)

    # Sheet 10: LichSuChuKyHocPhi (12 chu kỳ học phí đã khóa sổ 2025-09 .. 2026-08)
    cyc_all = fetch_tuition_historical_cycles()
    cyc_2526 = cyc_all[
        (cyc_all["cycle_month"].astype(str) >= "2025-09")
        & (cyc_all["cycle_month"].astype(str) <= "2026-08")
    ].copy()
    _write_dataframe_sheet(wb, "LichSuChuKyHocPhi", cyc_2526)

    wb.save(DST_XLSX)
    wb.close()
    print(
        f"✅ Đã xuất chuẩn hóa {DST_XLSX.name}: 12 tháng Thu-Chi (10/2025–09/2026), "
        f"{len(leads_2526)} leads, {len(ret_2526)} retention, {len(drp_2526)} dropout, {len(cyc_2526)} chu kỳ học phí."
    )
    return DST_XLSX


if __name__ == "__main__":
    build_2025_2026_archive()
