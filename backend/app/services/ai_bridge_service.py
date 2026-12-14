"""Live SQL <-> FastAPI AI (AI01, AI02, AI03, Monitoring) integration bridge.

Extracts live operational features from ``neko_edu_real`` (with safe cold-start
defaults for newly enrolled students), calls FastAPI AI via ``AiClient`` with
batching + 60s TTL caching, and degrades gracefully to SQL/rule fallbacks if
the AI microservice on port 8001 is offline.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
import hashlib
import json
import math
from typing import Any

from sqlalchemy import text

from app.extensions import db
from app.services.ai_client import get_ai_client, invalidate_ai_cache
from app.services.data_context import report_as_of

COLD_START_GPA = 6.8          # Thang 0.0 - 9.0 cho học viên mới chưa có bài kiểm tra
COLD_START_ATTENDANCE = 0.92  # 92% chuyên cần mặc định cho học viên mới nhập học


def _rows(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    return [dict(r) for r in db.session.execute(text(sql), params or {}).mappings().all()]


def _one(sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    row = db.session.execute(text(sql), params or {}).mappings().first()
    return dict(row) if row is not None else None


def _level_group(level_code: str | None) -> str:
    raw = str(level_code or "").upper()
    if "KINDY" in raw:
        return "Kindy"
    if "TEEN" in raw:
        return "Teen"
    return "Kid"


def _invoice_cycle_status(inv: dict[str, Any] | None, ref_date: date) -> str:
    if not inv:
        return "PAID"  # Cold-start: chưa phát sinh hóa đơn kỳ trước -> không phạt rủi ro oan
    final_amt = float(inv.get("final_amount") or 0)
    paid_amt = float(inv.get("paid_amount") or 0)
    st = str(inv.get("status") or "").upper()
    if st == "PAID" or paid_amt >= final_amt:
        return "PAID"
    due = inv.get("due_date")
    if isinstance(due, datetime):
        due = due.date()
    if due and due < ref_date:
        return "OVERDUE"
    return "PENDING"


def load_live_student_features(student_codes: list[str] | None = None) -> dict[str, dict[str, Any]]:
    """Bulk-extract live features from SQL Server for AI01 & AI02 scoring (zero N+1 queries)."""
    ref_date = report_as_of() or date.today()

    # 1. Student base + level + active class/course + sibling count via shared guardian_id
    where_clause = ""
    params: dict[str, Any] = {}
    if student_codes:
        clean_codes = [str(c).strip() for c in student_codes if str(c).strip()]
        if not clean_codes:
            return {}
        placeholders = ", ".join(f":c{i}" for i in range(len(clean_codes)))
        params.update({f"c{i}": code for i, code in enumerate(clean_codes)})
        where_clause = f"WHERE s.student_code IN ({placeholders})"

    students = _rows(
        f"""
        SELECT
            s.id AS student_db_id,
            s.student_code,
            s.full_name,
            s.enrolled_at,
            s.status AS student_status,
            l.code AS level_code,
            (SELECT COUNT(*) FROM dbo.students s2
             WHERE s2.guardian_id = s.guardian_id AND s2.status = 'ACTIVE') AS active_children_count,
            cls_info.class_name,
            cls_info.course_name,
            cls_info.course_level_code
        FROM dbo.students s
        JOIN dbo.levels l ON l.id = s.current_level_id
        OUTER APPLY (
            SELECT TOP 1 c.name AS class_name, co.name AS course_name, lv.code AS course_level_code
            FROM dbo.class_enrollments e
            JOIN dbo.classes c ON c.id = e.class_id
            JOIN dbo.courses co ON co.id = c.course_id
            JOIN dbo.levels lv ON lv.id = co.level_id
            WHERE e.student_id = s.id
            ORDER BY CASE WHEN e.status = 'ACTIVE' THEN 0 ELSE 1 END, e.id DESC
        ) cls_info
        {where_clause}
        """,
        params,
    )
    if not students:
        return {}

    id_to_code = {int(s["student_db_id"]): str(s["student_code"]) for s in students}
    student_ids = list(id_to_code.keys())

    # 2. Bulk attendance stats (overall + last 8 sessions)
    att_rows = _rows(
        """
        SELECT a.student_id, a.status, cs.session_date
        FROM dbo.attendances a
        JOIN dbo.class_sessions cs ON cs.id = a.session_id
        ORDER BY a.student_id, cs.session_date DESC, a.id DESC
        """
    )
    att_by_student: dict[int, list[str]] = {}
    for r in att_rows:
        sid = int(r["student_id"])
        if sid in id_to_code:
            att_by_student.setdefault(sid, []).append(str(r["status"] or "").upper())

    # 3. Bulk GPA normalized to 0.0 - 9.0 scale
    gpa_rows = _rows(
        """
        SELECT r.student_id,
               AVG(CAST(r.score AS float) * 9.0 / NULLIF(CAST(a.score_max AS float), 0)) AS norm_gpa
        FROM dbo.assessment_results r
        JOIN dbo.assessments a ON a.id = r.assessment_id
        WHERE a.status = 'PUBLISHED' AND r.score IS NOT NULL
        GROUP BY r.student_id
        """
    )
    gpa_by_student = {
        int(r["student_id"]): round(max(0.0, min(9.0, float(r["norm_gpa"]))), 2)
        for r in gpa_rows
        if r.get("norm_gpa") is not None
    }

    # 4. Bulk invoices ordered newest-first per student
    inv_rows = _rows(
        """
        SELECT student_id, final_amount, paid_amount, discount_amount,
               policy_discount_snapshot, absence_credit_snapshot,
               cancellation_credit_snapshot, manual_adjustment_snapshot,
               due_date, status
        FROM dbo.tuition_invoices
        WHERE status <> 'CANCELLED'
        ORDER BY student_id, due_date DESC, id DESC
        """
    )
    inv_by_student: dict[int, list[dict[str, Any]]] = {}
    for r in inv_rows:
        sid = int(r["student_id"])
        if sid in id_to_code:
            inv_by_student.setdefault(sid, []).append(r)

    features: dict[str, dict[str, Any]] = {}
    for s in students:
        sid = int(s["student_db_id"])
        code = str(s["student_code"])
        enrolled_at = s.get("enrolled_at")
        if isinstance(enrolled_at, datetime):
            enrolled_at = enrolled_at.date()
        days_enrolled = max(0, (ref_date - enrolled_at).days) if enrolled_at else 90
        enroll_month = int(enrolled_at.month) if enrolled_at else 9
        is_cold_start = sid not in att_by_student and sid not in inv_by_student

        att_list = att_by_student.get(sid, [])
        recent_8 = att_list[:8]
        absent_prev = sum(1 for st in recent_8 if "ABSENCE" in st or st == "ABSENT")
        absent_prev = max(0, min(8, absent_prev))
        if att_list:
            present_cnt = sum(1 for st in att_list if st == "PRESENT")
            att_rate = round(present_cnt / len(att_list), 4)
        else:
            att_rate = COLD_START_ATTENDANCE

        consec_abs = 0
        for st in recent_8:
            if "ABSENCE" in st or st == "ABSENT":
                consec_abs += 1
            else:
                break

        invs = inv_by_student.get(sid, [])
        latest_inv = invs[0] if len(invs) >= 1 else None
        prev_inv = invs[1] if len(invs) >= 2 else None
        status_2 = _invoice_cycle_status(latest_inv, ref_date)
        status_1 = _invoice_cycle_status(prev_inv, ref_date)
        overdue_cycles = sum(1 for iv in invs if _invoice_cycle_status(iv, ref_date) == "OVERDUE")
        has_deduction = False
        if latest_inv:
            ded_sum = sum(
                float(latest_inv.get(col) or 0)
                for col in (
                    "discount_amount",
                    "policy_discount_snapshot",
                    "absence_credit_snapshot",
                    "cancellation_credit_snapshot",
                )
            )
            has_deduction = ded_sum > 0

        lvl_grp = _level_group(s.get("course_level_code") or s.get("level_code"))
        has_sibling = int(s.get("active_children_count") or 0) > 1
        gpa_val = gpa_by_student.get(sid, COLD_START_GPA)

        features[code] = {
            "student_db_id": sid,
            "student_id": code,
            "student_name": s["full_name"],
            "class_name": s.get("class_name") or "Chưa xếp lớp",
            "course_name": s.get("course_name") or "Chưa xếp khóa",
            "level_group": lvl_grp,
            "has_sibling": has_sibling,
            "absent_sessions_prev": absent_prev,
            "days_since_enrollment": days_enrolled,
            "enrollment_month": enroll_month,
            "prev_cycle_status_1": status_1,
            "prev_cycle_status_2": status_2,
            "has_deduction": has_deduction,
            "attendance_rate": att_rate,
            "attendance_record_count": len(att_list),
            "consecutive_absences": min(8, consec_abs),
            "gpa_score": gpa_val,
            "has_published_score": sid in gpa_by_student,
            "tuition_overdue_cycles": min(10, overdue_cycles),
            "has_invoice_history": bool(invs),
            "tenure_months": max(1, min(120, max(1, days_enrolled // 30))),
            "is_cold_start": is_cold_start,
        }
    return features


def _tuition_request_payload(feat: dict[str, Any]) -> dict[str, Any]:
    return {
        "student_id": feat["student_id"],
        "has_sibling": bool(feat["has_sibling"]),
        "absent_sessions_prev": int(feat["absent_sessions_prev"]),
        "days_since_enrollment": int(feat["days_since_enrollment"]),
        "enrollment_month": int(feat["enrollment_month"]),
        "level_group": feat["level_group"],
        "prev_cycle_status_1": feat["prev_cycle_status_1"],
        "prev_cycle_status_2": feat["prev_cycle_status_2"],
        "has_deduction": bool(feat["has_deduction"]),
    }


def _fallback_tuition_risk(feat: dict[str, Any]) -> dict[str, Any]:
    """Deterministic fallback when FastAPI AI (8001) is unavailable."""
    is_od = feat["prev_cycle_status_2"] == "OVERDUE" or feat["absent_sessions_prev"] >= 4
    prob = 1.0 if is_od else (0.45 if feat["prev_cycle_status_1"] == "OVERDUE" else 0.12)
    reasons = []
    if feat["prev_cycle_status_2"] == "OVERDUE":
        reasons.append("Kỳ gần nhất đang có công nợ quá hạn thực tế")
    if feat["absent_sessions_prev"] > 0:
        reasons.append(f"Vắng {feat['absent_sessions_prev']}/8 buổi gần nhất")
    if not reasons:
        reasons.append("Chế độ đánh giá dự phòng theo quy tắc nội bộ")
    return {
        "overdue_probability": prob,
        "risk_level": "HIGH" if prob >= 0.7 else ("MEDIUM" if prob >= 0.35 else "LOW"),
        "shap_reasons": reasons,
        "recommended_interventions": [],
        "model_version": "fallback-rules",
    }


def enrich_tuition_risks(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Attach AI01 overdue probability %, SHAP reasons, and What-If interventions to /manager/tuition/risks."""
    if not items:
        return {"items": [], "aiAvailable": get_ai_client().configured, "aiModel": "AI01 Stacking Ensemble"}

    codes = [str(item.get("code") or "") for item in items if item.get("code")]
    feats_by_code = load_live_student_features(codes)

    batch_payload_items = []
    ordered_codes = []
    for code in codes:
        f = feats_by_code.get(code)
        if f:
            batch_payload_items.append(_tuition_request_payload(f))
            ordered_codes.append(code)

    ai_by_code: dict[str, dict[str, Any]] = {}
    ai_available = False
    ai_reason = None
    client = get_ai_client()
    if batch_payload_items and client.configured:
        sig = hashlib.sha256(json.dumps(batch_payload_items, sort_keys=True).encode("utf-8")).hexdigest()[:16]
        ok, resp, _ = client.post(
            "/tuition/predict-risk/batch",
            {"items": batch_payload_items},
            use_cache=True,
            cache_key=f"POST:tuition_batch:{sig}",
            ttl=60,
        )
        if ok and isinstance(resp.get("results"), list):
            ai_available = True
            for r in resp["results"]:
                sid = str(r.get("student_id") or "")
                if sid:
                    ai_by_code[sid] = r
        else:
            ai_reason = resp.get("reason")

    enriched = []
    for item in items:
        code = str(item.get("code") or "")
        feat = feats_by_code.get(code)
        pred = ai_by_code.get(code)
        if pred is None and feat is not None:
            pred = _fallback_tuition_risk(feat)
        prob_pct = round(float((pred or {}).get("overdue_probability", 1.0)) * 100.0, 1)
        risk_lvl = str((pred or {}).get("risk_level") or "HIGH")
        shap_list = list((pred or {}).get("shap_reasons") or [])
        interventions = list((pred or {}).get("recommended_interventions") or [])
        enriched.append({
            **item,
            "overdueProbabilityPct": prob_pct,
            "riskLevel": risk_lvl,
            "shapReasons": shap_list,
            "interventions": interventions,
            "liveFeatures": _tuition_request_payload(feat) if feat else None,
            "isColdStart": bool(feat.get("is_cold_start")) if feat else False,
        })
    return {
        "items": enriched,
        "aiAvailable": ai_available,
        "aiFallbackReason": ai_reason,
        "aiModel": "Stacking_Ensemble_GB_XGB_RF + SHAP" if ai_available else "Quy tắc dự phòng SQL",
    }


def simulate_student_whatif(payload: dict[str, Any]) -> dict[str, Any]:
    """Interactive AI01 What-If simulator for a student (supports live overrides & cold-start defaults)."""
    student_code = str(payload.get("student_id") or payload.get("studentCode") or "HS_SIM").strip() or "HS_SIM"
    feats = load_live_student_features([student_code]).get(student_code, {
        "student_id": student_code,
        "has_sibling": False,
        "absent_sessions_prev": 0,
        "days_since_enrollment": 60,
        "enrollment_month": 9,
        "level_group": "Kid",
        "prev_cycle_status_1": "PAID",
        "prev_cycle_status_2": "PENDING",
        "has_deduction": False,
        "is_cold_start": True,
    })
    req_body = {
        "student_id": student_code,
        "has_sibling": bool(payload.get("has_sibling", feats["has_sibling"])),
        "absent_sessions_prev": max(0, min(8, int(payload.get("absent_sessions_prev", feats["absent_sessions_prev"])))),
        "days_since_enrollment": max(0, int(payload.get("days_since_enrollment", feats["days_since_enrollment"]))),
        "enrollment_month": max(1, min(12, int(payload.get("enrollment_month", feats["enrollment_month"])))),
        "level_group": payload.get("level_group") if payload.get("level_group") in ("Kindy", "Kid", "Teen") else feats["level_group"],
        "prev_cycle_status_1": payload.get("prev_cycle_status_1") if payload.get("prev_cycle_status_1") in ("PAID", "PENDING", "OVERDUE") else feats["prev_cycle_status_1"],
        "prev_cycle_status_2": payload.get("prev_cycle_status_2") if payload.get("prev_cycle_status_2") in ("PAID", "PENDING", "OVERDUE") else feats["prev_cycle_status_2"],
        "has_deduction": bool(payload.get("has_deduction", feats["has_deduction"])),
    }
    client = get_ai_client()
    ok, data, _ = client.post("/tuition/predict-risk", req_body, use_cache=False)
    if ok:
        return {
            "available": True,
            "input": req_body,
            "overdueProbabilityPct": round(float(data.get("overdue_probability", 0.0)) * 100.0, 1),
            "riskLevel": data.get("risk_level", "LOW"),
            "recommendedAction": data.get("recommended_action", ""),
            "shapReasons": data.get("shap_reasons") or [],
            "interventions": data.get("recommended_interventions") or [],
            "modelVersion": data.get("model_version", ""),
        }
    fb = _fallback_tuition_risk(req_body)
    return {
        "available": False,
        "fallbackReason": data.get("reason"),
        "input": req_body,
        "overdueProbabilityPct": round(float(fb["overdue_probability"]) * 100.0, 1),
        "riskLevel": fb["risk_level"],
        "recommendedAction": "Chế độ dự phòng quy tắc nội bộ do dịch vụ AI 8001 đang tạm dừng.",
        "shapReasons": fb["shap_reasons"],
        "interventions": [],
        "modelVersion": fb["model_version"],
    }


def calculate_eight_session_tuition(payload: dict[str, Any]) -> dict[str, Any]:
    """AI01 8-session tuition calculator with deterministic local fallback."""
    level_group = payload.get("level_group") if payload.get("level_group") in ("Kindy", "Kid", "Teen") else "Kid"
    req_body = {
        "level_group": level_group,
        "has_sibling": bool(payload.get("has_sibling", False)),
        "absent_sessions_prev": max(0, min(8, int(payload.get("absent_sessions_prev") or 0))),
        "centre_cancelled_sessions": max(0, min(8, int(payload.get("centre_cancelled_sessions") or 0))),
        "additional_deduction": max(0, int(payload.get("additional_deduction") or 0)),
        "prior_carry_over_vnd": max(0, int(payload.get("prior_carry_over_vnd") or 0)),
        "deduction_reference_id": (str(payload.get("deduction_reference_id")).strip() or None) if payload.get("deduction_reference_id") else None,
        "applied_deduction_ids": [str(x).strip() for x in (payload.get("applied_deduction_ids") or []) if str(x).strip()],
    }
    client = get_ai_client()
    ok, data, _ = client.post("/tuition/calculate", req_body, use_cache=False)
    if ok:
        return {"available": True, **data}

    # Exact offline fallback matching AI01 specification
    base_map = {"Kindy": 900_000, "Kid": 1_000_000, "Teen": 1_200_000}
    base_fee = base_map[level_group]
    sib_disc = int(round(base_fee * 0.10)) if req_body["has_sibling"] else 0
    cycle_base = base_fee - sib_disc
    ref_id = req_body["deduction_reference_id"]
    dup = bool(ref_id and ref_id in req_body["applied_deduction_ids"])
    absent_prev = req_body["absent_sessions_prev"]
    if dup:
        absent_ded = 0
        absent_reason = f"Đã chặn áp dụng trùng mã giảm trừ {ref_id}."
    elif absent_prev > 4:
        per_session = int(round(cycle_base / 8))
        absent_ded = per_session * absent_prev
        absent_reason = f"Nghỉ {absent_prev} buổi (>4 buổi): giảm trừ theo đơn giá sau ưu đãi."
    else:
        absent_ded = 0
        absent_reason = f"Nghỉ {absent_prev} buổi (<= 4 buổi đầu): không giảm trừ học phí."
    cancel_ded = 0 if dup else req_body["centre_cancelled_sessions"] * 125_000
    add_ded = 0 if dup else req_body["additional_deduction"]
    prior_carry = req_body["prior_carry_over_vnd"]
    total_ded = absent_ded + cancel_ded + add_ded + prior_carry
    final_payable = max(0, cycle_base - total_ded)
    next_carry = max(0, total_ded - cycle_base)
    return {
        "available": False,
        "fallbackReason": data.get("reason"),
        "status": "fallback",
        "level_group": level_group,
        "base_fee_vnd": base_fee,
        "sibling_discount_vnd": sib_disc,
        "cycle_base_fee_vnd": cycle_base,
        "absent_deduction_vnd": absent_ded,
        "absent_deduction_reason": absent_reason,
        "centre_cancelled_deduction_vnd": cancel_ded,
        "additional_deduction_vnd": add_ded,
        "prior_carry_over_applied_vnd": min(cycle_base, prior_carry),
        "total_deductions_vnd": total_ded,
        "final_payable_vnd": final_payable,
        "next_cycle_carry_over_vnd": next_carry,
        "double_count_prevented": dup,
        "carry_over_note": f"Chuyển {next_carry:,}đ sang chu kỳ tiếp theo." if next_carry > 0 else "Không phát sinh số dư chuyển kỳ.",
    }


def enrich_admissions_overview(data: dict[str, Any]) -> dict[str, Any]:
    """Populate all 7 Tuyển sinh sub-tabs (/khoa, /thang, /nam, /tai-dang-ky, /nghi-hoc) from AI02."""
    client = get_ai_client()
    _calls = {
        "cf": ("/courses/forecast", None),
        "enr": ("/enrollment/forecast", {"horizon": 3}),
        "enr_ov": ("/enrollment/overview", {"months": 12}),
        "src": ("/enrollment/sources", {"months": 12}),
        "lvl": ("/enrollment/levels", {"months": 12}),
        "rec": ("/enrollment/recommendations", {"months": 12}),
        "ret": ("/retention/overview", None),
        "drop": ("/dropout/overview", None),
        "diag": ("/ai/diagnostics", None),
        "fin": ("/financial/forecast", {"horizon": 3}),
    }
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {
            key: pool.submit(client.get, path, params=params, ttl=60)
            for key, (path, params) in _calls.items()
        }
        res = {key: fut.result() for key, fut in futs.items()}
    from app.services.ai_admissions_cache import last_good
    saved_at = {}
    from app.services.ai_admissions_cache import valid
    live_forecasts = all(res[key][0] and valid(key, res[key][1]) for key in ('cf', 'ret', 'enr'))
    for key in ('cf', 'ret', 'enr'):
        res[key], timestamp = last_good(key, res[key], base_url=client.base_url,
            data_as_of=data.get('DATA_STATUS', {}).get('data_as_of'))
        if timestamp:
            saved_at[key] = timestamp
    ok_cf, cf_data, _ = res["cf"]
    ok_enr, enr_fc, _ = res["enr"]
    ok_enr_ov, enr_ov, _ = res["enr_ov"]
    ok_src, src_data, _ = res["src"]
    ok_lvl, lvl_data, _ = res["lvl"]
    ok_rec, rec_data, _ = res["rec"]
    ok_ret, ret_data, _ = res["ret"]
    ok_drop, drop_data, _ = res["drop"]
    ok_diag, diag_data, _ = res["diag"]
    ok_fin, fin_fc, _ = res["fin"]

    if not any((ok_cf, ok_ret, ok_drop)):
        data.setdefault("DATA_STATUS", {})["ai_service_available"] = False
        data["DATA_STATUS"]["ai_fallback_reason"] = cf_data.get("reason") or "Dịch vụ dự báo tuyển sinh đang tạm ngắt."
        return data

    source_name_vi = {
        "REFERRAL": "Phụ huynh / HV giới thiệu",
        "SCHOOL_EVENT": "Sự kiện tại trường học",
        "WALK_IN": "Đến trực tiếp trung tâm",
        "WEBSITE": "Đăng ký qua Website",
        "ZALO": "Tư vấn qua Zalo",
        "FACEBOOK": "Quảng cáo Facebook",
        "TIKTOK": "Kênh TikTok",
        "GOOGLE": "Tìm kiếm Google",
    }
    if ok_src and isinstance(src_data.get("data"), list):
        src_items = []
        for s in src_data["data"]:
            raw_code = str(s.get("source") or "").upper()
            conv = round(float(s.get("conversion_rate") or 0) * 100.0, 1)
            enrolled_n = int(s.get("enrolled") or 0)
            leads_n = int(s.get("lead_count") or 0)
            src_items.append({
                "code": raw_code,
                "label": source_name_vi.get(raw_code, raw_code.title()),
                "value": conv,
                "enrolled": enrolled_n,
                "leadCount": leads_n,
                "color": "var(--success-fill)" if conv >= 55 else ("#1a6fc9" if conv >= 48 else "var(--warning-fill)"),
            })
        src_items.sort(key=lambda x: (-x["value"], -x["enrolled"]))
        data["SOURCES_CONVERSION"] = src_items

    if ok_lvl and isinstance(lvl_data.get("data"), list):
        lvl_items = []
        for lv in lvl_data["data"]:
            lvl_name = str(lv.get("level_name") or "Khóa học")
            enrolled_n = int(lv.get("enrolled") or 0)
            leads_n = int(lv.get("lead_count") or 0)
            conv = round(float(lv.get("conversion_rate") or 0) * 100.0, 1)
            lvl_items.append({
                "label": f"{lvl_name} ({conv}% chuyển đổi)",
                "levelName": lvl_name,
                "value": enrolled_n,
                "leadCount": leads_n,
                "conversionRatePct": conv,
                "color": "#1a6fc9",
            })
        lvl_items.sort(key=lambda x: -x["value"])
        data["LEVELS_DEMAND"] = lvl_items

    colors = ["var(--success-fill)", "var(--warning-fill)", "var(--primary)"]
    donut_palette = ["#dc2626", "#d97706", "#2563eb", "#0d9488", "#7c3aed"]

    # Live course mapping & live headcounts from neko_edu_real
    sql_courses = _rows(
        """
        SELECT l.code AS level_code, c.name AS course_name,
               (SELECT COUNT(*) FROM dbo.class_enrollments e
                JOIN dbo.classes cl ON cl.id = e.class_id
                WHERE cl.course_id = c.id AND e.status = 'ACTIVE') AS active_count
        FROM dbo.courses c
        JOIN dbo.levels l ON l.id = c.level_id
        ORDER BY l.sort_order, c.id
        """
    )
    course_by_code = {str(r["level_code"]).upper(): r for r in sql_courses}
    live_students = load_live_student_features()

    # 1) Multi-scope Course / Month / Year forecasts
    if ok_cf:
        c_items = cf_data.get("course_forecasts") or []
        course_rows = []
        by_course_month = []
        total_pred_course = 0
        total_reenroll = 0
        total_new_course = 0
        total_rec_classes = 0
        confs = []
        next_actions = []

        for item in c_items:
            ccode = str(item.get("course_code") or "").upper()
            sql_c = course_by_code.get(ccode)
            cname = sql_c["course_name"] if sql_c else item.get("course_name", ccode)
            now_cnt = int(sql_c["active_count"]) if sql_c else int(item.get("current_students") or 0)
            ret_pct = float(item.get("retention_rate_pct") or 0)
            exp_reenroll = int(item.get("expected_reenroll_students") or round(now_cnt * ret_pct / 100.0))
            new_next_m = int(item.get("predicted_new_students_next_month") or 0)
            new_next_c = int(item.get("predicted_new_students_next_course") or 0)
            pred_tot = int(item.get("predicted_total_students_next_course") or (exp_reenroll + new_next_c))
            rec_cls = int(item.get("recommended_classes") or max(1, math.ceil(pred_tot / 25)))
            conf = float(item.get("confidence_pct") or 85.0)
            confs.append(conf)

            total_pred_course += pred_tot
            total_reenroll += exp_reenroll
            total_new_course += new_next_c
            total_rec_classes += rec_cls

            course_rows.append({
                "name": cname,
                "now": now_cnt,
                "rate": f"{ret_pct:.1f}%",
                "reenroll": exp_reenroll,
                "fresh": new_next_c,
                "pred": pred_tot,
                "classes": f"{rec_cls} lớp",
                "classesCount": rec_cls,
                "trust": item.get("trust_label") or ("Cao" if conf >= 80 else "Trung bình"),
            })
            by_course_month.append({
                "label": cname.replace("English ", ""),
                "value": new_next_m,
                "color": colors[2],
            })
            if new_next_c >= 12 or rec_cls >= 2:
                next_actions.append({
                    "title": f"{cname}: chuẩn bị {rec_cls} lớp cho khóa tới ({pred_tot} HV dự kiến)",
                    "why": f"Sĩ số hiện tại {now_cnt} HV · Dự báo {exp_reenroll} HV tái đăng ký ({ret_pct:.1f}%) + {new_next_c} HV mới.",
                    "conf": round(conf),
                    "label": "Quản lý lớp",
                    "to": "/khoahoc",
                })

        data["COURSE_FORECAST"] = course_rows
        data["COURSE_SUMMARY"] = {
            "predictedTotal": total_pred_course,
            "expectedReenroll": total_reenroll,
            "predictedNew": total_new_course,
            "recommendedClasses": total_rec_classes,
            "wape3mPct": cf_data.get("course_wape_3m_blocks_pct"),
            "mlWapePct": cf_data.get("ml_wape_pct"),
        }
        data["BY_COURSE_T10"] = by_course_month
        data["NEXT_COURSE_ACTIONS"] = next_actions[:5]

        # Weekly & Monthly plan
        weeks = cf_data.get("next_month_weekly_plan") or []
        data["WEEKS"] = [
            {
                "w": w.get("week", ""),
                "lead": int(w.get("predicted_leads") or 0),
                "enroll": int(w.get("predicted_enrollments") or 0),
                "act": w.get("recommended_action", ""),
            }
            for w in weeks
        ]
        year_12m = cf_data.get("year_12m_forecast") or []
        if ok_enr and (enr_fc.get("forecasts") or []):
            m_list = enr_fc["forecasts"]
            data["MONTHS"] = [
                {
                    "label": f"{str(m['month'])[5:7]}/{str(m['month'])[:4]}",
                    "value": round(float(m.get("predicted_enrollments") or 0)),
                    "color": colors[2],
                }
                for m in m_list
            ]
        else:
            data["MONTHS"] = [
                {
                    "label": f"{str(m['month'])[5:7]}/{str(m['month'])[:4]}",
                    "value": int(m.get("predicted_new_students") or 0),
                    "color": colors[2],
                }
                for m in year_12m[:3]
            ]

        next_m_enroll = data["MONTHS"][0]["value"] if data["MONTHS"] else 0
        total_w_leads = sum(r["lead"] for r in data["WEEKS"])
        conv_pct = float((enr_ov.get("conversion_rate") or 0.54) * 100.0) if ok_enr_ov else 54.0
        data["MONTH_SUMMARY"] = {
            "nextMonthEnroll": next_m_enroll,
            "nextMonthLabel": data["MONTHS"][0]["label"] if data["MONTHS"] else "kỳ tới",
            "threeMonthSum": sum(r["value"] for r in data["MONTHS"]),
            "predictedLeads": total_w_leads or max(next_m_enroll, round(next_m_enroll / max(0.25, conv_pct / 100.0))),
            "conversionRatePct": round(conv_pct, 1),
        }

        # Year & Quarters
        data["YEAR"] = [
            {
                "label": f"{str(m['month'])[5:7]}/{str(m['month'])[:4]}",
                "value": int(m.get("predicted_new_students") or 0),
                "color": colors[2],
            }
            for m in year_12m
        ]
        quarters = cf_data.get("quarters_plan") or []
        data["QUARTERS"] = [
            {
                "q": q.get("quarter", ""),
                "hv": int(q.get("predicted_new_students") or 0),
                "cls": f"{int(q.get('recommended_classes') or 0)} lớp",
                "gv": f"{int(q.get('recommended_teachers') or 0)} GV",
            }
            for q in quarters
        ]
        total_year_new = sum(r["value"] for r in data["YEAR"])
        wape_gain = round(float(cf_data.get("drift_wape_pct") or 0) - float(cf_data.get("ml_wape_pct") or 0), 2)
        annual_proj_rev = None
        if ok_fin and fin_fc.get("predicted_revenue_vnd"):
            h_list = fin_fc.get("horizon_forecasts") or []
            avg_m_rev = (
                sum(float(x.get("predicted_revenue_vnd") or 0) for x in h_list) / len(h_list)
                if h_list else float(fin_fc["predicted_revenue_vnd"])
            )
            annual_proj_rev = round(avg_m_rev * 12)
        data["YEAR_SUMMARY"] = {
            "totalNewStudents": total_year_new,
            "wapeGainVsDriftPct": wape_gain,
            "mlWapePct": cf_data.get("ml_wape_pct"),
            "projectedAnnualRevenueVnd": annual_proj_rev,
            "totalClassesRecommended": sum(int(q.get("recommended_classes") or 0) for q in quarters),
        }

        # Top 3 Forecast Overview cards
        avg_conf = round(sum(confs) / len(confs)) if confs else 86
        data["FORECASTS"] = [
            {
                "tab": "khoa",
                "caption": "Khóa tiếp theo",
                "value": f"{total_pred_course} học viên",
                "delta": f"{total_reenroll} tái ĐK + {total_new_course} HV mới",
                "ai": f"Hierarchical Top-Down ({cf_data.get('reconciliation_method') or '8 khóa khớp tổng'})",
                "conf": avg_conf,
                "accent": "#1a6fc9",
            },
            {
                "tab": "thang",
                "caption": f"Tháng kế tiếp ({data['MONTH_SUMMARY']['nextMonthLabel']})",
                "value": f"{next_m_enroll} HV mới",
                "delta": f"3 tháng tới: {data['MONTH_SUMMARY']['threeMonthSum']} HV mới",
                "ai": str(((enr_fc.get("model") or {}).get("name")) if ok_enr else "ml:ridge_alpha_1_0"),
                "conf": 89,
                "accent": colors[0],
            },
            {
                "tab": "nam",
                "caption": "12 tháng tiếp theo",
                "value": f"{total_year_new} HV mới",
                "delta": f"WAPE 3M khóa: {cf_data.get('course_wape_3m_blocks_pct', cf_data.get('ml_wape_pct'))}%",
                "ai": "AI02 Multi-Horizon Seasonal + Hierarchical",
                "conf": 85,
                "accent": colors[1],
            },
        ]

    # 2) Clean Model Basis from /ai/diagnostics + Strategic Recommendations
    if ok_diag and isinstance(diag_data.get("basis_items"), list):
        data["BASIS"] = [
            {"t": str(b.get("aspect", "")), "d": str(b.get("evidence", ""))}
            for b in diag_data["basis_items"]
            if b.get("aspect")
        ]
    if ok_rec and isinstance(rec_data.get("recommendations"), list):
        strat = []
        for rec in rec_data["recommendations"]:
            strat.append({
                "title": rec.get("title", "Khuyến nghị tuyển sinh"),
                "why": rec.get("message", ""),
                "conf": 88,
                "label": "Xem học viên",
                "to": "/hocvien",
            })
        if ok_cf:
            strat.append({
                "title": "Điều phối mở lớp theo mùa vụ Tuyển sinh Hè & Tựu trường (tháng 6–9)",
                "why": f"Chuỗi {cf_data.get('data_months', 84)} tháng cho thấy đỉnh ghi danh rơi vào T6–T9; cần chuẩn bị phòng học & phân công giảng viên trước 4 tuần.",
                "conf": 86,
                "label": "Xếp lịch & GV",
                "to": "/lichphancong",
            })
        data["STRATEGY"] = strat

    # 3) Student Retention & Re-enrollment (AI02) — mapped to LIVE neko_edu_real students!
    if ok_ret:
        by_c = ret_data.get("by_course") or []
        data["REENROLL"] = [
            {
                "label": (course_by_code.get(str(c.get("course_code", "")).upper()) or {}).get("course_name", c.get("course_name", "")).replace("English ", ""),
                "value": round(float(c.get("retention_rate_pct") or 0), 1),
                "color": colors[0],
            }
            for c in by_c
        ]
        ranked_raw = ret_data.get("completing_students_ranked") or []
        mapped_ranked = []
        for item in ranked_raw:
            scode = str(item.get("student_id") or "").strip()
            live = live_students.get(scode)
            mapped_ranked.append({
                "id": scode,
                "name": live["student_name"] if live else item.get("student_name", scode),
                "cls": live["class_name"] if live else item.get("class_name", "—"),
                "gpa": live["gpa_score"] if live else item.get("gpa_score", "—"),
                "rate": f"{round((live['attendance_rate'] * 100.0) if live else float(item.get('attendance_rate_pct') or 0), 1)}%",
                "prob": round(float(item.get("reenrollment_probability_pct") or 0), 1),
                "priority": item.get("priority_level", "MEDIUM"),
                "reasons": list(item.get("reasons") or []),
                "tip": item.get("recommended_action", "—"),
            })
        mapped_ranked.sort(key=lambda r: (float(r["prob"]), r["name"]))
        data["AT_RISK_ENROLL"] = mapped_ranked

        overall_ret = round(float(ret_data.get("overall_retention_rate_pct") or 0), 1)
        data.setdefault("summary", {}).update({
            "retentionRate": overall_ret,
            "completed": int(ret_data.get("completed_students") or 0),
            "reenrolled": int(ret_data.get("reenrolled_students") or 0),
            "unregistered": int(ret_data.get("unregistered_students") or 0),
            "completingAtRiskCount": len(mapped_ranked),
        })
        data.setdefault("DATA_STATUS", {})["retention_target_percent"] = float(ret_data.get("target_retention_rate_pct") or 70.0)

    # 4) Student Dropout Early-Warning (AI02) — merged with LIVE neko_edu_real alerts & student names!
    if ok_drop:
        trend_6m = drop_data.get("recent_6m_trend") or []
        data["DROPOUT_TREND"] = [
            {
                "label": f"{str(t['month'])[5:7]}/{str(t['month'])[2:4]}",
                "value": round(float(t.get("dropout_rate_pct") or 0), 1),
            }
            for t in trend_6m
        ]
        reasons_raw = drop_data.get("dropout_reasons") or []
        data["REASONS"] = [
            {
                "label": r.get("reason_label", ""),
                "value": round(float(r.get("share_pct") or 0), 1),
                "count": int(r.get("count") or 0),
                "color": donut_palette[idx % len(donut_palette)],
            }
            for idx, r in enumerate(reasons_raw)
        ]
        by_c_drop = drop_data.get("dropout_by_course") or []
        data["DROPOUT_BY_COURSE"] = [
            {
                "label": (course_by_code.get(str(c.get("course_code", "")).upper()) or {}).get("course_name", c.get("course_name", "")).replace("English ", ""),
                "value": round(float(c.get("dropout_rate_pct") or 0), 1),
                "color": "var(--danger)",
            }
            for c in by_c_drop
        ]

        # Enrich existing SQL DROPOUT_RISK alerts with AI02 ML probability & add high-risk ML detections
        existing_alerts = list(data.get("DROPOUT_RISK") or [])
        ml_by_code = {
            str(s.get("student_id") or "").strip(): s
            for s in (drop_data.get("at_risk_students") or [])
        }
        seen_codes = set()
        merged_dropout = []
        for row in existing_alerts:
            scode = str(row.get("student_code") or "").strip()
            seen_codes.add(scode)
            live = live_students.get(scode)
            ml_hit = ml_by_code.get(scode)
            cls_txt = f" · {live['class_name']}" if live and live.get("class_name") else ""
            prob_pct = round(float(ml_hit["dropout_probability_pct"]), 1) if ml_hit else None
            merged_dropout.append({
                **row,
                "name": f"{row['name']} ({scode}{cls_txt})" if scode else row["name"],
                "probPct": prob_pct,
                "recommendedAction": ml_hit.get("recommended_action") if ml_hit else "GVCN & Giáo vụ liên hệ phụ huynh hỗ trợ lịch học bù / nhắc học phí.",
            })
        for scode, ml_hit in ml_by_code.items():
            if scode in seen_codes:
                continue
            live = live_students.get(scode)
            sname = live["student_name"] if live else ml_hit.get("student_name", scode)
            cls_name = live["class_name"] if live else ml_hit.get("class_name", "")
            prob_pct = round(float(ml_hit.get("dropout_probability_pct") or 0), 1)
            merged_dropout.append({
                "id": f"ml-{scode}",
                "student_code": scode,
                "name": f"{sname} ({scode} · {cls_name})" if cls_name else f"{sname} ({scode})",
                "why": f"Nguy cơ ước tính {prob_pct}% · {ml_hit.get('why', '')}",
                "probPct": prob_pct,
                "recommendedAction": ml_hit.get("recommended_action", ""),
                "level": "Cao" if ml_hit.get("risk_level") == "HIGH" or prob_pct >= 75 else "Trung bình",
                "isMlOnly": True,
            })
        data["DROPOUT_RISK"] = merged_dropout
        hist_drop_rate = round(float(drop_data.get("historical_dropout_rate_pct") or 0), 1)
        data.setdefault("summary", {}).update({
            "dropoutRate": hist_drop_rate,
            "dropoutCount": int(drop_data.get("historical_dropped_count") or 0),
            "dropoutRisk": len(merged_dropout),
        })

    # Update top 4 Overview KPIs with live + AI02 numbers
    conv_kpi = (
        f"{round(float(enr_ov['conversion_rate']) * 100.0, 1)}%"
        if ok_enr_ov and enr_ov.get("conversion_rate") is not None
        else next((k["value"] for k in data.get("OVERVIEW_KPIS", []) if k["label"] == "Tỉ lệ chuyển đổi"), "—")
    )
    occ_kpi = next((k["value"] for k in data.get("OVERVIEW_KPIS", []) if k["label"] == "Tỉ lệ lấp đầy lớp"), "—")
    ret_kpi = f"{data['summary']['retentionRate']}%" if data.get("summary", {}).get("retentionRate") is not None else "—"
    drop_kpi = f"{data['summary']['dropoutRate']}%" if data.get("summary", {}).get("dropoutRate") is not None else "—"
    data["OVERVIEW_KPIS"] = [
        {"label": "Tỉ lệ tái đăng ký", "value": ret_kpi, "accent": colors[0]},
        {"label": "Tỉ lệ nghỉ học lịch sử", "value": drop_kpi, "accent": "var(--danger)"},
        {"label": "Tỉ lệ chuyển đổi khách tư vấn", "value": conv_kpi, "accent": "#1a6fc9"},
        {"label": "Tỉ lệ lấp đầy lớp hiện tại", "value": occ_kpi, "accent": colors[1]},
    ]
    data.setdefault("DATA_STATUS", {}).update({
        "ai_service_available": live_forecasts and not saved_at,
        "ai_using_saved_forecast": bool(saved_at),
        "ai_saved_forecast_at": saved_at,
        "real_data_only": False,
        "published_scopes": ["COURSE", "MONTH", "YEAR"],
    })
    return data


def get_reports_admissions_snapshot(
    *,
    existing_dropout_alerts: list[dict[str, Any]],
    fallback_conversion_text: str,
    fallback_retention_rate: float | None,
    fallback_dropout_rate: float | None,
) -> dict[str, Any]:
    """Fast admissions & retention summary for /baocao without scanning all students' attendance."""
    source_name_vi = {
        "REFERRAL": "Phụ huynh / HV giới thiệu",
        "SCHOOL_EVENT": "Sự kiện tại trường học",
        "WALK_IN": "Đến trực tiếp trung tâm",
        "WEBSITE": "Đăng ký qua Website",
        "ZALO": "Tư vấn qua Zalo",
        "FACEBOOK": "Quảng cáo Facebook",
        "TIKTOK": "Kênh TikTok",
        "GOOGLE": "Tìm kiếm Google",
    }
    client = get_ai_client()
    ok_cf = ok_enr = ok_enr_ov = ok_src = ok_ret = ok_drop = False
    cf_data = enr_fc = enr_ov = src_data = ret_data = drop_data = {}

    if client.configured:
        calls = {
            "cf": ("/courses/forecast", None),
            "enr": ("/enrollment/forecast", {"horizon": 3}),
            "enr_ov": ("/enrollment/overview", {"months": 12}),
            "src": ("/enrollment/sources", {"months": 12}),
            "ret": ("/retention/overview", None),
            "drop": ("/dropout/overview", None),
        }
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = {
                key: pool.submit(client.get, path, params=params, ttl=60)
                for key, (path, params) in calls.items()
            }
            res = {key: fut.result() for key, fut in futs.items()}
        ok_cf, cf_data, _ = res["cf"]
        ok_enr, enr_fc, _ = res["enr"]
        ok_enr_ov, enr_ov, _ = res["enr_ov"]
        ok_src, src_data, _ = res["src"]
        ok_ret, ret_data, _ = res["ret"]
        ok_drop, drop_data, _ = res["drop"]

    # Conversion rate & channel sources
    conv_text = (
        f"{round(float(enr_ov['conversion_rate']) * 100.0, 1)}%"
        if ok_enr_ov and enr_ov.get("conversion_rate") is not None
        else fallback_conversion_text
    )
    sources_rows: list[dict[str, Any]] = []
    if ok_src and isinstance(src_data.get("data"), list):
        for s in src_data["data"]:
            raw_code = str(s.get("source") or "").upper()
            conv = round(float(s.get("conversion_rate") or 0) * 100.0, 1)
            enrolled_n = int(s.get("enrolled") or 0)
            leads_n = int(s.get("lead_count") or 0)
            sources_rows.append({
                "code": raw_code,
                "label": source_name_vi.get(raw_code, raw_code.title()),
                "value": conv,
                "enrolled": enrolled_n,
                "leadCount": leads_n,
                "color": "var(--success-fill)" if conv >= 55 else ("#1a6fc9" if conv >= 48 else "var(--warning-fill)"),
            })
        sources_rows.sort(key=lambda x: (-x["value"], -x["enrolled"]))
    else:
        sql_src = _rows(
            """
            SELECT source,
                   COUNT(*) AS lead_count,
                   SUM(CASE WHEN status='ENROLLED' THEN 1 ELSE 0 END) AS enrolled
            FROM dbo.admission_leads
            GROUP BY source
            """
        )
        for s in sql_src:
            raw_code = str(s.get("source") or "").upper()
            leads_n = int(s.get("lead_count") or 0)
            enrolled_n = int(s.get("enrolled") or 0)
            conv = round((enrolled_n / leads_n) * 100.0, 1) if leads_n > 0 else 0.0
            sources_rows.append({
                "code": raw_code,
                "label": source_name_vi.get(raw_code, raw_code.title()),
                "value": conv,
                "enrolled": enrolled_n,
                "leadCount": leads_n,
            })
        sources_rows.sort(key=lambda x: (-x["value"], -x["enrolled"]))

    # Multi-horizon enrollment counts
    year_12m = (cf_data.get("year_12m_forecast") or []) if ok_cf else []
    if ok_enr and (enr_fc.get("forecasts") or []):
        months_vals = [round(float(m.get("predicted_enrollments") or 0)) for m in enr_fc["forecasts"]]
    else:
        months_vals = [int(m.get("predicted_new_students") or 0) for m in year_12m[:3]]
    forecast_next_month = int(months_vals[0]) if months_vals else 0
    forecast_3m = int(sum(months_vals))
    forecast_year = int(sum(int(m.get("predicted_new_students") or 0) for m in year_12m))
    forecast_next_course = 0
    if ok_cf:
        for item in (cf_data.get("course_forecasts") or []):
            pred_tot = item.get("predicted_total_students_next_course")
            if pred_tot is None:
                pred_tot = int(item.get("expected_reenroll_students") or 0) + int(item.get("predicted_new_students_next_course") or 0)
            forecast_next_course += int(pred_tot or 0)

    # Retention & Dropout metrics
    retention_pct = (
        round(float(ret_data.get("overall_retention_rate_pct") or 0), 1)
        if ok_ret
        else fallback_retention_rate
    )
    dropout_pct = (
        round(float(drop_data.get("historical_dropout_rate_pct") or 0), 1)
        if ok_drop
        else fallback_dropout_rate
    )

    # Merge SQL dropout alerts with AI at-risk sample (lookup class names ONLY for top sample codes)
    ml_list = (drop_data.get("at_risk_students") or []) if ok_drop else []
    ml_by_code = {str(s.get("student_id") or "").strip(): s for s in ml_list if s.get("student_id")}
    seen_codes: set[str] = set()
    merged: list[dict[str, Any]] = []
    for row in existing_dropout_alerts:
        scode = str(row.get("student_code") or "").strip()
        seen_codes.add(scode)
        ml_hit = ml_by_code.get(scode)
        prob_pct = round(float(ml_hit["dropout_probability_pct"]), 1) if ml_hit else None
        merged.append({
            "student_code": scode,
            "raw_name": row.get("name") or scode,
            "probPct": prob_pct,
            "level": row.get("level") or "Trung bình",
            "why": row.get("why") or "",
        })
    for scode, ml_hit in ml_by_code.items():
        if scode in seen_codes:
            continue
        prob_pct = round(float(ml_hit.get("dropout_probability_pct") or 0), 1)
        merged.append({
            "student_code": scode,
            "raw_name": ml_hit.get("student_name") or scode,
            "probPct": prob_pct,
            "level": "Cao" if ml_hit.get("risk_level") == "HIGH" or prob_pct >= 75 else "Trung bình",
            "why": f"Nguy cơ ước tính {prob_pct}% · {ml_hit.get('why', '')}",
        })

    sample_slice = merged[:10]
    sample_codes = [m["student_code"] for m in sample_slice if m["student_code"]]
    name_map: dict[str, tuple[str, str]] = {}
    if sample_codes:
        ph = ", ".join(f":sc{i}" for i in range(len(sample_codes)))
        rows_sc = _rows(
            f"""
            SELECT s.student_code, s.full_name,
                   (SELECT TOP 1 c.name FROM dbo.class_enrollments e
                    JOIN dbo.classes c ON c.id = e.class_id
                    WHERE e.student_id = s.id
                    ORDER BY CASE WHEN e.status = 'ACTIVE' THEN 0 ELSE 1 END, e.id DESC) AS class_name
            FROM dbo.students s
            WHERE s.student_code IN ({ph})
            """,
            {f"sc{i}": c for i, c in enumerate(sample_codes)},
        )
        name_map = {str(r["student_code"]): (str(r["full_name"]), str(r.get("class_name") or "")) for r in rows_sc}

    dropout_sample = []
    for item in sample_slice:
        scode = item["student_code"]
        full_name, cls_name = name_map.get(scode, (item["raw_name"], ""))
        display = f"{full_name} ({scode} · {cls_name})" if (scode and cls_name) else (f"{full_name} ({scode})" if scode else full_name)
        dropout_sample.append({
            "name": display,
            "probPct": item["probPct"],
            "level": item["level"],
            "why": item["why"],
        })

    return {
        "conversionRateText": conv_text,
        "retentionRatePct": retention_pct,
        "dropoutRatePct": dropout_pct,
        "dropoutRiskCount": len(merged),
        "forecastNextMonthNew": forecast_next_month,
        "forecast3MonthsNew": forecast_3m,
        "forecastNextCourseTotal": forecast_next_course,
        "forecastYearNew": forecast_year,
        "sources": sources_rows,
        "dropoutRiskSample": dropout_sample,
    }


def get_financial_ai_overview(horizon: int = 3) -> dict[str, Any]:
    """AI03 3-tier cashflow monitoring + risk-adjusted revenue forecast linked with AI01 & AI02."""
    horizon = max(1, min(3, int(horizon or 3)))
    client = get_ai_client()

    # Live operational SQL figures from neko_edu_real for side-by-side transparency
    as_of = report_as_of() or date.today()
    month_start = as_of.replace(day=1)
    sql_fin = _one(
        """
        SELECT
            (SELECT COALESCE(SUM(p.amount), 0) FROM dbo.payments p
             WHERE p.reconciliation_status = 'VERIFIED'
               AND p.paid_at >= :month_start
               AND p.paid_at < DATEADD(day, 1, :as_of)) AS verified_collected,
            (SELECT COALESCE(SUM(p.amount), 0) FROM dbo.payments p WHERE p.reconciliation_status = 'PENDING') AS pending_verification,
            (SELECT COALESCE(SUM(final_amount - paid_amount), 0) FROM dbo.tuition_invoices
             WHERE status NOT IN ('PAID', 'CANCELLED') AND due_date < :as_of) AS overdue_debt
        """,
        {"as_of": as_of, "month_start": month_start},
    ) or {}

    ok_sum, summary, _ = client.get("/financial/summary", ttl=60)
    ok_warn, warnings, _ = client.get("/financial/risk-warnings", ttl=60)
    ok_fc, forecast, _ = client.get("/financial/forecast", params={"horizon": horizon}, ttl=60)
    ok_tr, trends, _ = client.get("/financial/trends", ttl=60)

    if ok_fc and ok_sum:
        raw_warnings = warnings.get("warnings") if ok_warn else []
        fin_reviews = {
            r["recommendation_code"]: r
            for r in _rows(
                """
                SELECT recommendation_code, status, review_note, reviewed_at
                FROM dbo.ai_alerts
                WHERE alert_type = 'FINANCE_RISK' AND recommendation_code IS NOT NULL
                ORDER BY id DESC
                """
            )
            if r.get("recommendation_code")
        }
        enriched_warnings = []
        for w in raw_warnings:
            code = str(w.get("alert_id") or "")
            rev = fin_reviews.get(code)
            rnote = (rev.get("review_note") or "") if rev else ""
            is_recheck = rnote.startswith("[RECHECK]")
            rstate = "recheck" if is_recheck else (
                "accepted" if rev and rev.get("status") in ("ACKNOWLEDGED", "RESOLVED")
                else ("dismissed" if rev and rev.get("status") == "DISMISSED" else "open")
            )
            enriched_warnings.append({
                **w,
                "reviewState": rstate,
                "reviewNote": rnote.replace("[RECHECK]", "").strip(),
            })
        return {
            "available": True,
            "summary": summary,
            "forecast": forecast,
            "warnings": enriched_warnings,
            "trends": trends.get("trends") if ok_tr else [],
            "sqlReconciliation": {
                "asOf": as_of.isoformat(),
                "verifiedCollectedVnd": int(sql_fin.get("verified_collected") or 0),
                "pendingVerificationVnd": int(sql_fin.get("pending_verification") or 0),
                "overdueDebtVnd": int(sql_fin.get("overdue_debt") or 0),
            },
        }

    # Graceful SQL fallback from center_monthly_actuals when port 8001 is down
    actual_6m = _rows("SELECT TOP 6 month, students, revenue, expenses FROM dbo.center_monthly_actuals ORDER BY month DESC")
    latest_actual = actual_6m[0] if actual_6m else None
    fb_trends = [
        {
            "month": r["month"].strftime("%Y-%m") if hasattr(r.get("month"), "strftime") else str(r.get("month") or "")[:7],
            "revenue_vnd": int(float(r.get("revenue") or 0)),
            "expenses_vnd": int(float(r.get("expenses") or 0)),
            "net_income_vnd": int(float(r.get("revenue") or 0) - float(r.get("expenses") or 0)),
            "expense_ratio_pct": round((float(r.get("expenses") or 0) / float(r.get("revenue") or 1)) * 100.0, 2) if float(r.get("revenue") or 0) > 0 else 0.0,
            "student_count": int(r.get("students") or 0),
        }
        for r in reversed(actual_6m)
    ]
    rev = float((latest_actual or {}).get("revenue") or 0)
    exp = float((latest_actual or {}).get("expenses") or 0)
    ratio = round((exp / rev) * 100.0, 2) if rev > 0 else 0.0
    tier = "RED" if ratio >= 80 else ("YELLOW" if ratio >= 70 else "GREEN")
    tier_label = "CẢNH BÁO ĐỎ (>= 80%)" if tier == "RED" else ("CHÚ Ý VÀNG (70% - 79.9%)" if tier == "YELLOW" else "AN TOÀN XANH (< 70%)")
    return {
        "available": False,
        "fallbackReason": forecast.get("reason") or summary.get("reason") or "Dịch vụ dự báo tài chính đang tạm ngắt.",
        "summary": {
            "period": str((latest_actual or {}).get("month") or as_of)[:7],
            "verified_revenue_vnd": int(rev),
            "pending_verification_revenue_vnd": int(sql_fin.get("pending_verification") or 0),
            "overdue_debt_vnd": int(sql_fin.get("overdue_debt") or 0),
            "total_expenses_vnd": int(exp),
            "net_income_vnd": int(rev - exp),
            "expense_to_revenue_ratio_pct": ratio,
            "financial_health_score": round(max(0.0, 100.0 - ratio), 1),
            "financial_status": tier_label,
        },
        "forecast": {
            "forecast_month": "Dự phòng SQL",
            "predicted_revenue_vnd": rev,
            "predicted_expenses_vnd": exp,
            "predicted_net_income_vnd": rev - exp,
            "predicted_expense_ratio_pct": ratio,
            "risk_adjusted_revenue_vnd": max(0.0, rev - float(sql_fin.get("overdue_debt") or 0) * 0.15),
            "risk_assessment": {
                "level": tier,
                "label": tier_label,
                "ratio": round(ratio / 100.0, 4),
                "is_alert": tier != "GREEN",
                "action_required": "Đang hiển thị số liệu dự phòng từ sổ thu chi do dịch vụ dự báo tài chính tạm ngắt.",
            },
            "model_name": "SQL Fallback",
            "horizon_forecasts": [],
            "cross_module_drivers": {},
        },
        "warnings": [],
        "trends": fb_trends,
        "sqlReconciliation": {
            "asOf": as_of.isoformat(),
            "verifiedCollectedVnd": int(sql_fin.get("verified_collected") or 0),
            "pendingVerificationVnd": int(sql_fin.get("pending_verification") or 0),
            "overdueDebtVnd": int(sql_fin.get("overdue_debt") or 0),
        },
    }


def review_financial_warning(payload: dict[str, Any], *, actor, ip_address: str | None = None) -> dict[str, Any]:
    """Persist Manager approval / recheck decision on an AI03 financial warning in dbo.ai_alerts."""
    alert_code = str(payload.get("alert_id") or "").strip()[:80]
    decision = str(payload.get("decision") or "").strip().lower()
    note_raw = str(payload.get("note") or "").strip()[:480]
    title = str(payload.get("title") or f"Cảnh báo tài chính {alert_code}").strip()[:200]
    detail = str(payload.get("detail") or title).strip()[:1000]
    sev_in = str(payload.get("severity") or "MEDIUM").upper()
    severity = "HIGH" if sev_in in ("CRITICAL", "HIGH") else ("LOW" if sev_in == "LOW" else "MEDIUM")
    if not alert_code or decision not in ("accepted", "resolved", "recheck", "skip"):
        from app.common.errors import AppError
        raise AppError("Thiếu mã cảnh báo hoặc quyết định duyệt không hợp lệ.", 422)

    if decision == "recheck":
        db_status = "NEW"
        stored_note = f"[RECHECK] {note_raw or 'Yêu cầu kế toán kiểm tra lại số liệu cảnh báo'}"
        resp_state = "recheck"
    elif decision in ("accepted", "resolved"):
        db_status = "ACKNOWLEDGED" if decision == "accepted" else "RESOLVED"
        stored_note = note_raw or "Quản lý đã phê duyệt ghi nhận xử lý cảnh báo"
        resp_state = "accepted"
    else:
        db_status = "DISMISSED"
        stored_note = note_raw or "Đã bỏ qua cảnh báo"
        resp_state = "dismissed"

    existing = _one(
        "SELECT TOP 1 id FROM dbo.ai_alerts WHERE alert_type='FINANCE_RISK' AND recommendation_code=:code ORDER BY id DESC",
        {"code": alert_code},
    )
    if existing:
        db.session.execute(
            text("""UPDATE dbo.ai_alerts SET status=:status, reviewed_by=:actor, reviewed_at=SYSDATETIMEOFFSET(), review_note=:note
                WHERE id=:id"""),
            {"status": db_status, "actor": actor.id, "note": stored_note[:500], "id": existing["id"]},
        )
        aid = int(existing["id"])
    else:
        aid = int(
            db.session.execute(
                text("""INSERT INTO dbo.ai_alerts(alert_type,severity,title,detail,status,source,reviewed_by,reviewed_at,recommendation_code,review_note)
                    OUTPUT INSERTED.id VALUES('FINANCE_RISK',:sev,:title,:detail,:status,'AI_ENGINE',:actor,SYSDATETIMEOFFSET(),:code,:note)"""),
                {"sev": severity, "title": title, "detail": detail, "status": db_status,
                 "actor": actor.id, "code": alert_code, "note": stored_note[:500]},
            ).scalar_one()
        )
    from app.services.operations_service import _audit
    _audit("ai_alerts", aid, {"alert_code": alert_code, "decision": decision, "note": stored_note}, actor, ip_address, update=bool(existing))
    db.session.commit()
    invalidate_ai_cache()
    return {"id": aid, "alertId": alert_code, "reviewState": resp_state, "reviewNote": note_raw}


def get_ai_governance_dashboard() -> dict[str, Any]:
    """Unified Diagnostics (6 models) + Data Quality (9 rules) + Post-Deployment Drift Monitoring."""
    client = get_ai_client()
    ok_h, health, _ = client.get("/health", use_cache=False, include_auth=False)
    if not ok_h or not client.configured:
        return {
            "available": False,
            "reason": health.get("reason") if not ok_h else "Chưa cấu hình AI_API_KEY trong backend/.env.",
            "health": health if ok_h else {"status": "offline"},
            "databaseHealth": None,
            "diagnostics": None,
            "monitoring": None,
            "dataQuality": None,
        }

    ok_db, db_h, _ = client.get("/health/database", ttl=30)
    ok_diag, diag, _ = client.get("/ai/diagnostics", ttl=30)
    ok_mon, mon, _ = client.get("/ai/monitoring", use_cache=False)
    ok_dq, dq, _ = client.get("/data-quality", ttl=60)

    return {
        "available": True,
        "health": health,
        "databaseHealth": db_h if ok_db else {"status": "unhealthy", "error": db_h.get("reason")},
        "diagnostics": diag if ok_diag else None,
        "monitoring": mon if ok_mon else None,
        "dataQuality": dq if ok_dq else None,
    }


def trigger_reconcile_actuals(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Trigger POST /api/v1/ai/reconcile-actuals against canonical ground-truth tables.

    Only forwards manual_actuals when explicitly supplied by caller (or when
    include_sql_actuals=True is explicitly requested), avoiding cross-ledger
    mismatch between operational center_monthly_actuals and financial_ledger.
    """
    payload = dict(payload or {})
    manual_actuals = list(payload.get("manual_actuals") or [])

    if not manual_actuals and payload.get("include_sql_actuals") is True:
        actual_rows = _rows("SELECT month, revenue FROM dbo.center_monthly_actuals ORDER BY month DESC")
        for r in actual_rows[:6]:
            m_val = r.get("month")
            m_str = m_val.strftime("%Y-%m") if hasattr(m_val, "strftime") else str(m_val)[:7]
            if len(m_str) == 7 and r.get("revenue") is not None:
                manual_actuals.append({
                    "service_code": "AI03_FINANCIAL",
                    "target_period": m_str,
                    "entity_id": "CENTER",
                    "actual_value": float(r["revenue"]),
                })

    req_body: dict[str, Any] = {"manual_actuals": manual_actuals}
    if payload.get("target_period"):
        req_body["target_period"] = payload["target_period"]
    if payload.get("service_code"):
        req_body["service_code"] = payload["service_code"]

    client = get_ai_client()
    ok, data, _ = client.post("/ai/reconcile-actuals", req_body, use_cache=False)
    invalidate_ai_cache()
    if ok:
        return {"available": True, **data}
    return {
        "available": False,
        "reason": data.get("reason") or "Không thể thực hiện đối soát do dịch vụ AI đang tạm dừng.",
    }


def get_student_ai_evaluation(student_identifier: str) -> dict[str, Any]:
    """Evaluate retention and dropout once the student has recorded attendance."""
    ident = str(student_identifier or "").strip()
    if not ident:
        return {"available": False, "found": False, "reason": "Thiếu mã học viên."}

    row = _one(
        """
        SELECT TOP 1 id, student_code
        FROM dbo.students
        WHERE student_code = :ident OR TRY_CONVERT(int, :ident) = id
        """,
        {"ident": ident},
    )
    if not row:
        return {"available": False, "found": False, "reason": "Không tìm thấy hồ sơ học viên."}

    scode = str(row["student_code"])
    sid = int(row["id"])
    feat_map = load_live_student_features([scode])
    feat = feat_map.get(scode)
    if not feat:
        return {"available": False, "found": False, "reason": "Chưa đủ dữ liệu hồ sơ học viên."}
    if not feat["attendance_record_count"]:
        return {
            "available": False,
            "found": True,
            "insufficientAttendance": True,
        }

    extra = _one(
        """
        SELECT
            (SELECT COUNT(*) FROM dbo.class_enrollments e WHERE e.student_id = :sid AND e.status = 'COMPLETED') AS completed_courses,
            (SELECT COUNT(*) FROM dbo.attendances a WHERE a.student_id = :sid AND a.status LIKE '%EXCUSED%') AS excused_count
        """,
        {"sid": sid},
    ) or {}

    att_hist = _rows(
        """
        SELECT TOP 12 a.status
        FROM dbo.attendances a
        JOIN dbo.class_sessions cs ON cs.id = a.session_id
        WHERE a.student_id = :sid
        ORDER BY cs.session_date DESC, a.id DESC
        """,
        {"sid": sid},
    )
    att_delta = 0.0
    if len(att_hist) >= 6:
        rec_4 = [1.0 if str(x["status"] or "").upper() == "PRESENT" else 0.0 for x in att_hist[:4]]
        prev_rest = [1.0 if str(x["status"] or "").upper() == "PRESENT" else 0.0 for x in att_hist[4:]]
        att_delta = round((sum(rec_4) / len(rec_4)) - (sum(prev_rest) / len(prev_rest)), 4)

    ret_req = {
        "student_id": scode,
        "attendance_rate": float(feat["attendance_rate"]),
        "gpa_score": float(feat["gpa_score"]),
        "score_delta": 0.0,
        "tuition_late_count": int(feat["tuition_overdue_cycles"]),
        "has_sibling": bool(feat["has_sibling"]),
        "prior_courses_completed": min(20, int(extra.get("completed_courses") or 0)),
        "tenure_months": int(feat["tenure_months"]),
        "parent_engagement_score": 0.8 if int(feat["tuition_overdue_cycles"]) == 0 else 0.6,
        "level_group": feat["level_group"],
        "homework_rate": max(0.5, min(0.98, float(feat["attendance_rate"]))),
        "parent_satisfaction": 0.82 if float(feat["attendance_rate"]) >= 0.85 else 0.68,
        "teacher_changed": False,
        "early_bird_offered": False,
    }
    drop_req = {
        "student_id": scode,
        "attendance_rate_recent": float(feat["attendance_rate"]),
        "attendance_delta": max(-1.0, min(1.0, att_delta)),
        "consecutive_absences": int(feat["consecutive_absences"]),
        "tuition_overdue_cycles": int(feat["tuition_overdue_cycles"]),
        "gpa_recent": float(feat["gpa_score"]),
        "gpa_delta": 0.0,
        "leave_requests_count": min(10, int(extra.get("excused_count") or 0)),
        "has_sibling": bool(feat["has_sibling"]),
        "tenure_months": int(feat["tenure_months"]),
        "level_group": feat["level_group"],
    }

    client = get_ai_client()
    ok_ret, ret_res, _ = client.post("/retention/predict", ret_req, use_cache=False)
    ok_drop, drop_res, _ = client.post("/dropout/predict", drop_req, use_cache=False)

    live_signals = {
        "studentCode": scode,
        "className": feat["class_name"],
        "courseName": feat["course_name"],
        "levelGroup": feat["level_group"],
        "attendanceRatePct": round(float(feat["attendance_rate"]) * 100.0, 1),
        "consecutiveAbsences": int(feat["consecutive_absences"]),
        "gpaScore9": float(feat["gpa_score"]) if feat["has_published_score"] else None,
        "overdueCycles": int(feat["tuition_overdue_cycles"]),
        "latestInvoiceStatus": feat["prev_cycle_status_2"] if feat["has_invoice_history"] else None,
        "hasSibling": bool(feat["has_sibling"]),
        "tenureMonths": int(feat["tenure_months"]),
        "isColdStart": bool(feat["is_cold_start"]),
    }

    if ok_ret and ok_drop:
        return {
            "available": True,
            "found": True,
            "isColdStart": bool(feat["is_cold_start"]),
            "liveSignals": live_signals,
            "retention": {
                "probabilityPct": round(float(ret_res.get("reenrollment_probability_pct") or 0), 1),
                "willReenroll": bool(ret_res.get("will_reenroll_predicted")),
                "priorityLevel": ret_res.get("priority_level", "MEDIUM"),
                "reasons": list(ret_res.get("reasons") or []),
                "recommendedAction": ret_res.get("recommended_action", ""),
                "modelVersion": ret_res.get("model_version", ""),
            },
            "dropout": {
                "probabilityPct": round(float(drop_res.get("dropout_probability_pct") or 0), 1),
                "isRisk": bool(drop_res.get("is_dropout_risk")),
                "riskLevel": drop_res.get("risk_level", "LOW"),
                "reasons": list(drop_res.get("reasons") or []),
                "recommendedAction": drop_res.get("recommended_action", ""),
                "interventions": list(drop_res.get("recommended_interventions") or []),
                "modelVersion": drop_res.get("model_version", ""),
            },
        }

    # Safe deterministic rule fallback when port 8001 is temporarily offline
    att_pct = live_signals["attendanceRatePct"]
    od_cnt = live_signals["overdueCycles"]
    consec = live_signals["consecutiveAbsences"]
    drop_prob = min(95.0, round(max(8.0, (100.0 - att_pct) * 0.8 + consec * 12.0 + od_cnt * 18.0), 1))
    ret_prob = max(15.0, min(95.0, round(100.0 - drop_prob * 0.75, 1)))
    drop_lvl = "HIGH" if drop_prob >= 60 else ("MEDIUM" if drop_prob >= 30 else "LOW")
    ret_prio = "HIGH" if ret_prob < 55 else ("MEDIUM" if ret_prob < 75 else "LOW")

    fb_drop_reasons = []
    if consec >= 2:
        fb_drop_reasons.append(f"Vắng {consec} buổi học liên tiếp gần đây")
    if att_pct < 80:
        fb_drop_reasons.append(f"Tỷ lệ chuyên cần hiện tại ({att_pct}%) thấp hơn mức khuyến nghị 80%")
    if od_cnt > 0:
        fb_drop_reasons.append(f"Đang có {od_cnt} chu kỳ học phí quá hạn chưa tất toán")

    return {
        "available": False,
        "found": True,
        "isColdStart": bool(feat["is_cold_start"]),
        "fallbackReason": (ret_res if not ok_ret else drop_res).get("reason") or "Đang đánh giá nhanh theo quy tắc vận hành nội bộ.",
        "liveSignals": live_signals,
        "retention": {
            "probabilityPct": ret_prob,
            "willReenroll": ret_prob >= 60.0,
            "priorityLevel": ret_prio,
            "reasons": [
                f"Chuyên cần ghi nhận {att_pct}%",
                "Đang dùng quy tắc nội bộ khi dịch vụ dự báo tạm dừng",
            ],
            "recommendedAction": (
                "Trao đổi sớm lộ trình lớp kế tiếp và ưu đãi giữ chỗ với phụ huynh trước khi kết thúc khóa 2 tuần."
                if ret_prob < 70 else "Duy trì cập nhật kết quả học tập định kỳ để giữ mức độ gắn bó của phụ huynh."
            ),
            "modelVersion": "rule-fallback",
        },
        "dropout": {
            "probabilityPct": drop_prob,
            "isRisk": drop_lvl != "LOW",
            "riskLevel": drop_lvl,
            "reasons": fb_drop_reasons,
            "recommendedAction": (
                "Giáo viên chủ nhiệm và giáo vụ liên hệ phụ huynh trong tuần này để hỗ trợ lịch học bù hoặc tháo gỡ vướng mắc học phí."
                if drop_lvl != "LOW" else "Tiếp tục theo dõi chuyên cần hàng tuần theo quy trình chuẩn của lớp."
            ),
            "interventions": [],
            "modelVersion": "rule-fallback",
        },
    }
