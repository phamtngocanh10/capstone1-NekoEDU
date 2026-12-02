# filepath: scripts/ingest_yearly_excels.py
"""Nạp gộp tự động & chống trùng lặp (Idempotent Ingestion) toàn bộ file Excel năm học
(data/NEKO_Edu_NamHoc_*.xlsx) vào SQL Server trên ĐẦY ĐỦ CẢ 7 BẢNG VẬN HÀNH (AI01 + AI02 + AI03):
  1. dbo.tuition_historical_cycles (AI01 - chống trùng theo student_id + cycle_month)
  2. dbo.cashbook_vouchers         (AI03 - chống trùng theo voucher_code, chuẩn ngày DD/MM/YYYY)
  3. dbo.financial_ledger          (AI03 - nối tiếp tháng mới period_month từ BangThuChi_*)
  4. dbo.classes                   (AI02 - bổ sung lớp mới theo class_code & class_name)
  5. dbo.admission_leads           (AI02 - nạp lead tuyển sinh mới theo lead_code từ LichSuTuyenSinh*)
  6. dbo.student_retention_records (AI02 - nạp lịch sử tái đăng ký kèm 4 đặc trưng hành vi theo student_id + cohort_month)
  7. dbo.student_dropout_records   (AI02 - nạp lịch sử nghỉ học theo student_id + observe_month)

Đồng bộ ngược toàn bộ CSV trong data/processed/ từ SQL Server sau khi nạp.
Chạy bao nhiêu lần cũng đảm bảo 0% trùng lặp bản ghi.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd
from sqlalchemy import text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database import fetch_course_enrollment_monthly
from scripts.etl_seed_database import get_admin_engine, parse_vn_date_series

DATA_DIR = PROJECT_ROOT / "data"
PROCESSED_DIR = DATA_DIR / "processed"


def _status_to_code(val: Any) -> int:
    s = str(val or "").strip().lower()
    if "quá hạn" in s or "overdue" in s:
        return 2
    if "chờ" in s or "chưa nộp" in s or "pending" in s:
        return 1
    return 0


def _map_level_code(lvl: Any) -> int:
    s = str(lvl or "").strip().upper()
    if "KINDY" in s:
        return 0
    if "TEEN" in s or "IELTS" in s:
        return 2
    return 1


def _extract_absences(reason: Any) -> int:
    m = re.search(r"Nghỉ\s+(\d+)/8", str(reason or ""))
    return int(m.group(1)) if m else 0


def _normalize_period_month(val: Any) -> str:
    s = str(val or "").strip()
    parts = s.split("/")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return f"{parts[1]}-{parts[0].zfill(2)}"
    return s


def _parse_archive_workbook(
    xlsx_path: Path,
) -> dict[str, pd.DataFrame]:
    """Đọc 1 file sổ sách năm học (6 sheet hoặc 9 sheet mở rộng) và trích xuất tối đa 7 bảng chuẩn hóa."""
    wb = openpyxl.load_workbook(xlsx_path, read_only=True)
    sheet_names = list(wb.sheetnames)
    wb.close()

    df_hs = pd.read_excel(xlsx_path, sheet_name="DanhSachHocSinh", header=1)
    df_hp = pd.read_excel(xlsx_path, sheet_name="TheoDoiHocPhi", header=2)
    df_vch = pd.read_excel(xlsx_path, sheet_name="SoQuyChiTiet_HoaDon", header=1).dropna(subset=["Mã chứng từ"])

    yr_match = re.search(r"(\d{4})_(\d{4})", xlsx_path.name)
    end_year = int(yr_match.group(2)) if yr_match else 2025

    status_cols = [c for c in df_hp.columns if "Trạng thái" in str(c)]
    reason_cols = [c for c in df_hp.columns if "Lý do giảm trừ" in str(c)]
    c_st1, c_st2, c_st3 = status_cols[0], status_cols[1], status_cols[2]
    c_reason = reason_cols[0]

    m3_match = re.search(r"Tháng\s+(\d+)", str(c_st3))
    end_month = int(m3_match.group(1)) if m3_match else 8
    cycle_month = f"{end_year:04d}-{end_month:02d}"
    ref_date = pd.Timestamp(f"{end_year:04d}-{end_month:02d}-28")

    stu_lookup: dict[str, dict[str, Any]] = {}
    phone_to_sids: dict[str, list[str]] = {}
    enroll_by_month: dict[str, int] = {}
    for _, r in df_hs.iterrows():
        sid = str(r["Mã học sinh"]).strip()
        phone = str(r.get("SĐT phụ huynh", "")).strip()
        if phone and phone.lower() != "nan":
            phone_to_sids.setdefault(phone, []).append(sid)
        raw_enr = r.get("Thời gian vào học")
        if isinstance(raw_enr, str) and re.match(r"^\d{4}-\d{2}-\d{2}", raw_enr.strip()):
            enr_dt = pd.to_datetime(raw_enr, format="ISO8601", errors="coerce")
        else:
            enr_dt = pd.to_datetime(raw_enr, errors="coerce")
        if pd.notna(enr_dt):
            ym = f"{enr_dt.year:04d}-{enr_dt.month:02d}"
            enroll_by_month[ym] = enroll_by_month.get(ym, 0) + 1
        stu_lookup[sid] = {
            "level_code": _map_level_code(r.get("Level")),
            "enroll_dt": enr_dt,
            "phone": phone,
        }

    hp_not_paid: dict[str, bool] = {}
    for _, r in df_hp.iterrows():
        sid = str(r["Mã học sinh"]).strip()
        hp_not_paid[sid] = (_status_to_code(r[c_st1]) > 0) or (_status_to_code(r[c_st2]) > 0)

    # Chỉ nạp chu kỳ đã khóa sổ (không chứa trạng thái Đang chờ xác minh của kỳ hiện hành) vào bảng lịch sử huấn luyện AI01
    has_open_pending = any(_status_to_code(v) == 1 for v in df_hp[c_st3].tolist())
    hist_rows: list[dict[str, Any]] = []
    for _, r in (df_hp.iloc[0:0] if has_open_pending else df_hp).iterrows():
        sid = str(r["Mã học sinh"]).strip()
        sm = stu_lookup.get(sid, {})
        has_sib = 1 if str(r.get("Có anh chị em cùng học", "")).strip() == "Có" else 0
        t7_code = _status_to_code(r[c_st1])
        t8_code = _status_to_code(r[c_st2])
        target_od = 1 if _status_to_code(r[c_st3]) == 2 else 0

        reason_txt = str(r.get(c_reason, "")).strip().lower()
        is_centre_cancel = 1 if "trung tâm hủy" in reason_txt else 0
        abs_prev = _extract_absences(r.get(c_reason, ""))
        is_stu_abs_ded = 1 if abs_prev > 4 else 0
        abs_rate = round(abs_prev / 8.0, 4)

        enr_dt = sm.get("enroll_dt")
        if pd.notna(enr_dt):
            days_enr = max(3, int((ref_date - enr_dt).days))
            enr_m = int(enr_dt.month)
        else:
            days_enr = 120
            enr_m = end_month

        phone = sm.get("phone", "")
        sib_risk = 0
        if phone and phone in phone_to_sids:
            for other_sid in phone_to_sids[phone]:
                if other_sid != sid and hp_not_paid.get(other_sid, False):
                    sib_risk = 1
                    break

        paid_streak = int(t7_code == 0) + int(t8_code == 0)
        tenure_x_abs = round(abs_rate / (days_enr + 30.0), 6)

        hist_rows.append({
            "cycle_month": cycle_month,
            "student_id": sid,
            "has_sibling_num": has_sib,
            "t7_status_code": t7_code,
            "t8_status_code": t8_code,
            "is_centre_cancel_deduction": is_centre_cancel,
            "is_student_absent_deduction": is_stu_abs_ded,
            "absent_sessions": abs_prev,
            "absent_rate_prev": abs_rate,
            "days_since_enrollment": days_enr,
            "enrollment_month": enr_m,
            "level_group_code": int(sm.get("level_code", 1)),
            "sibling_payment_risk_flag": sib_risk,
            "paid_streak_2m": paid_streak,
            "tenure_x_absent": tenure_x_abs,
            "target_overdue": target_od,
        })

    vch_df = pd.DataFrame({
        "voucher_code": df_vch["Mã chứng từ"].astype(str).str.strip(),
        "record_date": parse_vn_date_series(df_vch["Ngày ghi nhận"]),
        "category": df_vch["Hạng mục thu/chi"].astype(str).str.strip(),
        "description": df_vch["Nội dung diễn giải chi tiết (Hóa đơn / Chứng từ thực tế)"].astype(str).str.strip(),
        "counterparty": df_vch["Đối tượng nộp / nhận"].astype(str).str.strip(),
        "payment_method": df_vch["Hình thức thanh toán"].astype(str).str.strip(),
        "transaction_type": df_vch["Loại giao dịch"].astype(str).str.strip(),
        "amount_vnd": pd.to_numeric(df_vch["Số tiền (VNĐ)"], errors="coerce").fillna(0.0).astype(float),
        "approved_by": df_vch["Người duyệt (Manager)"].astype(str).str.strip(),
        "voucher_status": df_vch["Trạng thái"].astype(str).str.strip(),
    })

    # Sheet 4: BangThuChi_* -> dbo.financial_ledger
    fin_df = pd.DataFrame()
    fin_sheets = [s for s in sheet_names if s.startswith("BangThuChi")]
    if fin_sheets:
        raw_fin = pd.read_excel(xlsx_path, sheet_name=fin_sheets[0], header=2)
        if "Tháng/Năm" in raw_fin.columns:
            raw_fin = raw_fin.dropna(subset=["Tháng/Năm"]).copy()
            raw_fin = raw_fin[raw_fin["Tháng/Năm"].astype(str).str.contains(r"\d{1,2}/\d{4}", regex=True)].copy()
            if not raw_fin.empty:
                periods = raw_fin["Tháng/Năm"].apply(_normalize_period_month)
                fin_df = pd.DataFrame({
                    "period_month": periods.astype(str),
                    "student_count": pd.to_numeric(raw_fin["Số HS đang học"], errors="coerce").fillna(0).astype(int),
                    "new_enrollments": [int(enroll_by_month.get(p, 0)) for p in periods],
                    "expected_revenue": pd.to_numeric(raw_fin["Học phí phải thu (VNĐ)"], errors="coerce").fillna(0.0).astype(float),
                    "total_revenue": pd.to_numeric(raw_fin["Thực thu học phí (VNĐ)"], errors="coerce").fillna(0.0).astype(float),
                    "total_expense": pd.to_numeric(raw_fin["Tổng chi phí (VNĐ)"], errors="coerce").fillna(0.0).astype(float),
                    "marketing_cost": pd.to_numeric(raw_fin["Marketing & Sự kiện (VNĐ)"], errors="coerce").fillna(0.0).astype(float),
                    "facility_cost": (
                        pd.to_numeric(raw_fin["Thuê mặt bằng (VNĐ)"], errors="coerce").fillna(0.0)
                        + pd.to_numeric(raw_fin["Dọn vệ sinh (VNĐ)"], errors="coerce").fillna(0.0)
                        + pd.to_numeric(raw_fin["Điện, Nước, Internet (VNĐ)"], errors="coerce").fillna(0.0)
                        + pd.to_numeric(raw_fin["Bảo trì & Sửa chữa (VNĐ)"], errors="coerce").fillna(0.0)
                    ).astype(float),
                    "staff_cost": (
                        pd.to_numeric(raw_fin["Lương cơ bản GV VN (VNĐ)"], errors="coerce").fillna(0.0)
                        + pd.to_numeric(raw_fin["Thưởng HĐ GV VN (VNĐ)"], errors="coerce").fillna(0.0)
                        + pd.to_numeric(raw_fin["Lương GV Nước ngoài (VNĐ)"], errors="coerce").fillna(0.0)
                        + pd.to_numeric(raw_fin["Lương Trợ giảng TA (VNĐ)"], errors="coerce").fillna(0.0)
                    ).astype(float),
                    "debt_amount": pd.to_numeric(raw_fin["Công nợ / Chờ xác minh (VNĐ)"], errors="coerce").fillna(0.0).astype(float),
                })

    # Sheet 6: DanhSachLop_LichHoc -> dbo.classes
    cls_df = pd.DataFrame()
    if "DanhSachLop_LichHoc" in sheet_names:
        raw_cls = pd.read_excel(xlsx_path, sheet_name="DanhSachLop_LichHoc", header=1).dropna(subset=["Mã lớp"]).copy()
        if not raw_cls.empty:
            cur_stu = pd.to_numeric(raw_cls["Sĩ số hiện tại"], errors="coerce").fillna(0).astype(int)
            max_stu = pd.to_numeric(raw_cls["Sĩ số tối đa"], errors="coerce").fillna(25).replace(0, 25).astype(int)
            cls_df = pd.DataFrame({
                "class_code": raw_cls["Mã lớp"].astype(str).str.strip(),
                "class_name": raw_cls["Tên lớp"].astype(str).str.strip(),
                "level_name": raw_cls["Cấp độ (Level)"].astype(str).str.strip(),
                "room_name": raw_cls["Phòng học"].astype(str).str.strip(),
                "schedule_info": raw_cls["Lịch học định kỳ (2 buổi/tuần • 90 phút/buổi)"].astype(str).str.strip(),
                "current_students": cur_stu,
                "max_students": max_stu,
                "occupancy_rate_pct": (cur_stu / max_stu * 100.0).round(2),
                "class_status": raw_cls["Trạng thái lớp"].astype(str).str.strip(),
                "vn_teacher_code": raw_cls["Mã GV Việt Nam"].astype(str).str.strip(),
                "native_teacher_code": raw_cls["Mã GV Nước ngoài (30p/tuần)"].astype(str).str.strip(),
                "ta_code": raw_cls["Mã Trợ giảng (TA)"].astype(str).str.strip(),
            })

    # Sheet 7 (Mở rộng AI02): LichSuTuyenSinh_Leads -> dbo.admission_leads
    leads_df = pd.DataFrame()
    lead_sheets = [s for s in sheet_names if s.startswith("LichSuTuyenSinh")]
    if lead_sheets:
        raw_leads = pd.read_excel(xlsx_path, sheet_name=lead_sheets[0], header=0)
        if "lead_code" in raw_leads.columns and "source" in raw_leads.columns:
            keep_lead_cols = [
                "lead_code", "child_full_name", "full_name", "phone_number", "email",
                "child_dob", "guardian_name", "guardian_phone", "source",
                "interested_level_id", "course_code", "interested_course",
                "placement_score", "status", "student_id", "consultant_user_id",
                "converted_at", "note", "created_at", "updated_at",
            ]
            avail = [c for c in keep_lead_cols if c in raw_leads.columns]
            leads_df = raw_leads[avail].dropna(subset=["lead_code", "created_at"]).copy()
            for dt_col in ("converted_at", "created_at", "updated_at"):
                if dt_col in leads_df.columns:
                    leads_df[dt_col] = pd.to_datetime(leads_df[dt_col], errors="coerce").dt.tz_localize(None)
            if "child_dob" in leads_df.columns:
                leads_df["child_dob"] = pd.to_datetime(leads_df["child_dob"], errors="coerce").dt.date

    # Sheet 8 (Mở rộng AI02): LichSuTaiDangKy_KhoaHoc -> dbo.student_retention_records
    ret_df = pd.DataFrame()
    ret_sheets = [s for s in sheet_names if s.startswith("LichSuTaiDangKy")]
    if ret_sheets:
        raw_ret = pd.read_excel(xlsx_path, sheet_name=ret_sheets[0], header=0)
        if "student_id" in raw_ret.columns and "cohort_month" in raw_ret.columns:
            keep_ret_cols = [
                "student_id", "student_name", "class_name", "course_code", "course_name",
                "level_group", "level_group_code", "cohort_month", "record_status",
                "attendance_rate", "gpa_score", "score_delta", "tuition_late_count",
                "has_sibling", "prior_courses_completed", "tenure_months",
                "parent_engagement_score", "homework_rate", "parent_satisfaction",
                "teacher_changed", "early_bird_offered", "reenrolled",
            ]
            avail_r = [c for c in keep_ret_cols if c in raw_ret.columns]
            ret_df = raw_ret[avail_r].dropna(subset=["student_id", "cohort_month"]).copy()

    # Sheet 9 (Mở rộng AI02): LichSuNghiHoc_Dropout -> dbo.student_dropout_records
    drp_df = pd.DataFrame()
    drp_sheets = [s for s in sheet_names if s.startswith("LichSuNghiHoc")]
    if drp_sheets:
        raw_drp = pd.read_excel(xlsx_path, sheet_name=drp_sheets[0], header=0)
        if "student_id" in raw_drp.columns and "observe_month" in raw_drp.columns:
            keep_drp_cols = [
                "student_id", "student_name", "class_name", "course_code", "course_name",
                "level_group", "level_group_code", "observe_month", "record_status",
                "attendance_rate_recent", "attendance_delta", "consecutive_absences",
                "tuition_overdue_cycles", "gpa_recent", "gpa_delta",
                "leave_requests_count", "has_sibling", "tenure_months",
                "dropped", "dropout_reason_code", "dropout_reason",
            ]
            avail_d = [c for c in keep_drp_cols if c in raw_drp.columns]
            drp_df = raw_drp[avail_d].dropna(subset=["student_id", "observe_month"]).copy()

    # Nếu có sheet LichSuTuyenSinh_Leads, đồng bộ chính xác new_enrollments theo tháng cho BangThuChi
    if not fin_df.empty and not leads_df.empty and "converted_at" in leads_df.columns:
        enr_m_counts = (
            leads_df[leads_df["status"].astype(str).str.upper() == "ENROLLED"]["converted_at"]
            .dropna()
            .dt.to_period("M")
            .astype(str)
            .value_counts()
            .to_dict()
        )
        fin_df["new_enrollments"] = [int(enr_m_counts.get(p, cur)) for p, cur in zip(fin_df["period_month"], fin_df["new_enrollments"])]

    # Sheet 10 (Mở rộng AI01): LichSuChuKyHocPhi -> dbo.tuition_historical_cycles (lịch sử chu kỳ đầy đủ từng tháng)
    hist_df = pd.DataFrame(hist_rows)
    cycle_sheets = [s for s in sheet_names if s.startswith("LichSuChuKyHocPhi")]
    if cycle_sheets:
        raw_cyc = pd.read_excel(xlsx_path, sheet_name=cycle_sheets[0], header=0)
        req_cyc_cols = [
            "cycle_month", "student_id", "has_sibling_num", "t7_status_code", "t8_status_code",
            "is_centre_cancel_deduction", "is_student_absent_deduction", "absent_sessions",
            "absent_rate_prev", "days_since_enrollment", "enrollment_month", "level_group_code",
            "sibling_payment_risk_flag", "paid_streak_2m", "tenure_x_absent", "target_overdue",
        ]
        if all(c in raw_cyc.columns for c in req_cyc_cols):
            extra_cyc = raw_cyc[req_cyc_cols].dropna(subset=["cycle_month", "student_id"]).copy()
            extra_cyc["cycle_month"] = extra_cyc["cycle_month"].astype(str).str.strip()
            extra_cyc["student_id"] = extra_cyc["student_id"].astype(str).str.strip()
            hist_df = pd.concat([hist_df, extra_cyc], ignore_index=True)
            hist_df = hist_df.drop_duplicates(subset=["student_id", "cycle_month"], keep="first").reset_index(drop=True)

    return {
        "hist": hist_df,
        "vch": vch_df,
        "fin": fin_df,
        "cls": cls_df,
        "leads": leads_df,
        "ret": ret_df,
        "drp": drp_df,
    }


def ingest_all_yearly_excels() -> dict[str, int]:
    archive_files = sorted(
        p for p in DATA_DIR.glob("NEKO_Edu_NamHoc_*.xlsx") if not p.name.startswith("~$")
    )
    if not archive_files:
        print("ℹ️  Không tìm thấy file archive NEKO_Edu_NamHoc_*.xlsx mới trong data/.")
        return {
            "files": 0,
            "tuition_inserted": 0,
            "vouchers_inserted": 0,
            "financial_inserted": 0,
            "classes_inserted": 0,
            "leads_inserted": 0,
            "retention_inserted": 0,
            "dropout_inserted": 0,
        }

    buckets: dict[str, list[pd.DataFrame]] = {k: [] for k in ("hist", "vch", "fin", "cls", "leads", "ret", "drp")}
    for fpath in archive_files:
        parsed = _parse_archive_workbook(fpath)
        for k, df_part in parsed.items():
            if not df_part.empty:
                buckets[k].append(df_part)
        print(
            f"  📄 Đọc {fpath.name}: {len(parsed['hist'])} học phí | {len(parsed['vch'])} chứng từ | "
            f"{len(parsed['fin'])} tháng thu-chi | {len(parsed['leads'])} leads | "
            f"{len(parsed['ret'])} retention | {len(parsed['drp'])} dropout"
        )

    def _concat_dedup(key: str, subset: list[str]) -> pd.DataFrame:
        if not buckets[key]:
            return pd.DataFrame()
        return pd.concat(buckets[key], ignore_index=True).drop_duplicates(subset=subset)

    new_hist = _concat_dedup("hist", ["student_id", "cycle_month"])
    new_vch = _concat_dedup("vch", ["voucher_code"])
    new_fin = _concat_dedup("fin", ["period_month"])
    new_cls = _concat_dedup("cls", ["class_name"])
    if not new_cls.empty:
        new_cls = new_cls.drop_duplicates(subset=["class_code"])
    new_leads = _concat_dedup("leads", ["lead_code"])
    new_ret = _concat_dedup("ret", ["student_id", "cohort_month"])
    new_drp = _concat_dedup("drp", ["student_id", "observe_month"])

    engine = get_admin_engine()
    with engine.connect() as conn:
        ex_hist_df = pd.read_sql(text("SELECT student_id, cycle_month FROM dbo.tuition_historical_cycles"), conn)
        ex_vch_df = pd.read_sql(text("SELECT voucher_code FROM dbo.cashbook_vouchers"), conn)
        ex_fin_df = pd.read_sql(text("SELECT period_month FROM dbo.financial_ledger"), conn)
        ex_cls_df = pd.read_sql(text("SELECT class_code, class_name FROM dbo.classes"), conn)
        ex_leads_df = pd.read_sql(text("SELECT lead_code FROM dbo.admission_leads WHERE lead_code IS NOT NULL"), conn)
        ex_ret_df = pd.read_sql(text("SELECT student_id, cohort_month FROM dbo.student_retention_records"), conn)
        ex_drp_df = pd.read_sql(text("SELECT student_id, observe_month FROM dbo.student_dropout_records"), conn)

    ex_hist_keys = set(zip(ex_hist_df["student_id"].astype(str), ex_hist_df["cycle_month"].astype(str)))
    ex_vch_keys = set(ex_vch_df["voucher_code"].astype(str))
    ex_fin_keys = set(ex_fin_df["period_month"].astype(str))
    ex_cls_codes = set(ex_cls_df["class_code"].astype(str))
    ex_cls_names = set(ex_cls_df["class_name"].astype(str).str.strip().str.lower())
    ex_lead_codes = set(ex_leads_df["lead_code"].astype(str))
    ex_ret_keys = set(zip(ex_ret_df["student_id"].astype(str), ex_ret_df["cohort_month"].astype(str)))
    ex_drp_keys = set(zip(ex_drp_df["student_id"].astype(str), ex_drp_df["observe_month"].astype(str)))

    ins_hist = (
        new_hist.loc[[(str(s), str(m)) not in ex_hist_keys for s, m in zip(new_hist["student_id"], new_hist["cycle_month"])]].copy()
        if not new_hist.empty
        else pd.DataFrame()
    )
    ins_vch = (
        new_vch.loc[[str(v) not in ex_vch_keys for v in new_vch["voucher_code"]]].copy()
        if not new_vch.empty
        else pd.DataFrame()
    )
    ins_fin = (
        new_fin.loc[[str(p) not in ex_fin_keys for p in new_fin["period_month"]]].copy()
        if not new_fin.empty
        else pd.DataFrame()
    )
    ins_cls = (
        new_cls.loc[
            [(str(c) not in ex_cls_codes) and (str(n).strip().lower() not in ex_cls_names) for c, n in zip(new_cls["class_code"], new_cls["class_name"])]
        ].copy()
        if not new_cls.empty
        else pd.DataFrame()
    )
    ins_leads = (
        new_leads.loc[[str(lc) not in ex_lead_codes for lc in new_leads["lead_code"]]].copy()
        if not new_leads.empty
        else pd.DataFrame()
    )
    ins_ret = (
        new_ret.loc[[(str(s), str(m)) not in ex_ret_keys for s, m in zip(new_ret["student_id"], new_ret["cohort_month"])]].copy()
        if not new_ret.empty
        else pd.DataFrame()
    )
    ins_drp = (
        new_drp.loc[[(str(s), str(m)) not in ex_drp_keys for s, m in zip(new_drp["student_id"], new_drp["observe_month"])]].copy()
        if not new_drp.empty
        else pd.DataFrame()
    )

    if not ins_hist.empty:
        ins_hist.to_sql("tuition_historical_cycles", con=engine, schema="dbo", if_exists="append", index=False, chunksize=500)
    if not ins_vch.empty:
        ins_vch.to_sql("cashbook_vouchers", con=engine, schema="dbo", if_exists="append", index=False, chunksize=500)
    if not ins_fin.empty:
        ins_fin.to_sql("financial_ledger", con=engine, schema="dbo", if_exists="append", index=False)
    if not ins_cls.empty:
        ins_cls.to_sql("classes", con=engine, schema="dbo", if_exists="append", index=False)
    if not ins_leads.empty:
        ins_leads.to_sql("admission_leads", con=engine, schema="dbo", if_exists="append", index=False, chunksize=500)
    if not ins_ret.empty:
        ins_ret.to_sql("student_retention_records", con=engine, schema="dbo", if_exists="append", index=False, chunksize=500)
    if not ins_drp.empty:
        ins_drp.to_sql("student_dropout_records", con=engine, schema="dbo", if_exists="append", index=False, chunksize=500)

    # Đồng bộ ngược toàn bộ CSV từ SQL Server để Notebook & các script luôn khớp 100%
    with engine.connect() as conn:
        full_th = pd.read_sql(text("SELECT * FROM dbo.tuition_historical_cycles ORDER BY cycle_month, id"), conn)
        full_leads = pd.read_sql(text("SELECT * FROM dbo.admission_leads ORDER BY created_at, id"), conn)
        full_ret = pd.read_sql(text("SELECT * FROM dbo.student_retention_records ORDER BY cohort_month, id"), conn)
        full_drp = pd.read_sql(text("SELECT * FROM dbo.student_dropout_records ORDER BY observe_month, id"), conn)
        tot_vch = conn.execute(text("SELECT COUNT(*) FROM dbo.cashbook_vouchers")).scalar()
        tot_fin = conn.execute(text("SELECT COUNT(*) FROM dbo.financial_ledger")).scalar()
        tot_cls = conn.execute(text("SELECT COUNT(*) FROM dbo.classes")).scalar()

    full_th.to_csv(PROCESSED_DIR / "tuition_history_data.csv", index=False, encoding="utf-8-sig")
    full_leads.to_csv(PROCESSED_DIR / "admission_leads_full.csv", index=False, encoding="utf-8-sig")
    full_ret.to_csv(PROCESSED_DIR / "retention_data.csv", index=False, encoding="utf-8-sig")
    full_drp.to_csv(PROCESSED_DIR / "dropout_data.csv", index=False, encoding="utf-8-sig")
    try:
        full_crs = fetch_course_enrollment_monthly()
        if not full_crs.empty:
            full_crs.to_csv(PROCESSED_DIR / "course_enrollment_monthly.csv", index=False, encoding="utf-8-sig")
    except Exception:
        pass

    print(
        f"✅ [MULTI-YEAR EXCEL INGESTION] Quét {len(archive_files)} file | "
        f"+{len(ins_hist)} AI01 ({len(full_th):,}) | +{len(ins_leads)} Leads ({len(full_leads):,}) | "
        f"+{len(ins_ret)} Retention ({len(full_ret):,}) | +{len(ins_drp)} Dropout ({len(full_drp):,}) | "
        f"+{len(ins_fin)} Tháng TC ({tot_fin:,}) | +{len(ins_vch)} Chứng từ ({tot_vch:,}) | +{len(ins_cls)} Lớp ({tot_cls:,})."
    )
    return {
        "files": len(archive_files),
        "tuition_inserted": int(len(ins_hist)),
        "tuition_total": int(len(full_th)),
        "leads_inserted": int(len(ins_leads)),
        "leads_total": int(len(full_leads)),
        "retention_inserted": int(len(ins_ret)),
        "retention_total": int(len(full_ret)),
        "dropout_inserted": int(len(ins_drp)),
        "dropout_total": int(len(full_drp)),
        "financial_inserted": int(len(ins_fin)),
        "financial_total": int(tot_fin),
        "vouchers_inserted": int(len(ins_vch)),
        "vouchers_total": int(tot_vch),
        "classes_inserted": int(len(ins_cls)),
        "classes_total": int(tot_cls),
    }


if __name__ == "__main__":
    ingest_all_yearly_excels()
