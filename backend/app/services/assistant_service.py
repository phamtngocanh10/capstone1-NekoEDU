"""SQL contracts for the Teaching Assistant screens and persisted grade drafts."""
from datetime import datetime

from app.common.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from app.extensions import db
from app.models import AuditAction
from app.services import lecturer_service as shared
from app.services.lecturer_service import TZ, SKILLS, ident, one, rows, run, short, parse_date, parse_dt

PERMISSIONS = (("attendance", "can_attend"), ("roster", "can_view_roster"), ("documents", "can_upload_documents"))


def staff(actor):
    record = one("SELECT id FROM staff_profiles WHERE user_id=:actor AND position='TEACHING_ASSISTANT' AND status='ACTIVE'", actor=actor.id)
    if not record:
        raise ForbiddenError("Tài khoản chưa có hồ sơ trợ giảng đang hoạt động")
    return record["id"]


def assignment(actor, class_id, permission=None, *, lock=False, formal=False):
    cid = ident(class_id)
    sid = staff(actor)
    cls_status = one("SELECT status FROM classes WHERE id=:cid", cid=cid)
    if not cls_status or cls_status["status"] == "CANCELLED":
        raise ForbiddenError("Lớp học đã bị hủy hoặc không tồn tại")
    hint = "WITH(UPDLOCK,HOLDLOCK)" if lock else ""
    record = one(f"SELECT * FROM class_assistant_assignments {hint} WHERE class_id=:cid AND assistant_id=:sid", cid=cid, sid=sid)
    if record:
        if record["revoked_at"] is not None:
            raise ForbiddenError("Phân công trợ giảng đã bị thu hồi")
        permissions = [key for key, column in PERMISSIONS if record[column]]
    else:
        legacy = one("""SELECT c.id,c.assistant_id FROM classes c WHERE c.id=:cid AND
            (c.assistant_id=:sid OR EXISTS(SELECT 1 FROM class_sessions s WHERE s.class_id=c.id AND s.assistant_id=:sid))""", cid=cid, sid=sid)
        if formal or not legacy:
            raise ForbiddenError("Không được phân công trợ giảng cho lớp")
        permissions = ["attendance", "roster"] if legacy["assistant_id"] == sid else ["attendance"]
    if permission and permission not in permissions:
        raise ForbiddenError("Chưa được cấp quyền thực hiện thao tác này cho lớp")
    return {"id": record["id"] if record else None, "class_id": cid, "assistant_id": sid, "permissions": permissions}


def class_list(actor):
    sid = staff(actor)
    result = []
    for c in rows("""SELECT c.*,co.name AS course_name,g.code AS group_code,r.name AS room,u.full_name AS teacher,
        (SELECT COUNT(*) FROM class_enrollments ce WHERE ce.class_id=c.id AND ce.status='ACTIVE') AS size
        FROM classes c JOIN courses co ON co.id=c.course_id LEFT JOIN course_groups g ON g.id=co.group_id
        JOIN rooms r ON r.id=c.default_room_id JOIN staff_profiles sp ON sp.id=c.lecturer_id JOIN users u ON u.id=sp.user_id
        LEFT JOIN class_assistant_assignments ca ON ca.class_id=c.id AND ca.assistant_id=:sid
        WHERE c.status<>'CANCELLED' AND ((ca.id IS NOT NULL AND ca.revoked_at IS NULL) OR (ca.id IS NULL AND
          (c.assistant_id=:sid OR EXISTS(SELECT 1 FROM class_sessions s WHERE s.class_id=c.id AND s.assistant_id=:sid))))
        ORDER BY c.name""", sid=sid):
        a = assignment(actor, c["id"])
        schedule = rows("SELECT day_of_week,start_time,end_time FROM class_schedules WHERE class_id=:cid ORDER BY day_of_week,start_time", cid=c["id"])
        result.append({"id": str(c["id"]), "assignmentId": str(a["id"]) if a["id"] else None,
            "name": c["name"], "code": c["class_code"], "course": c["course_name"], "courseId": (c["group_code"] or "").lower(),
            "teacher": c["teacher"], "lecturerId": str(c["lecturer_id"]), "room": c["room"], "size": c["size"], "cap": c["max_students"],
            "days": [s["day_of_week"]-1 for s in schedule],
            "time": f"{schedule[0]['start_time']:%H:%M}-{schedule[0]['end_time']:%H:%M}" if schedule else "",
            "status": "open" if c["status"] == "ONGOING" else "soon" if c["status"] == "PLANNED" else "ended", "permissions": a["permissions"]})
    return result


def roster_rows(class_id, on_date=None):
    condition = "ce.enrolled_date<=:day AND (ce.left_date IS NULL OR ce.left_date>=:day)" if on_date else "ce.status='ACTIVE'"
    return rows(f"""SELECT s.id,s.student_code,s.full_name,s.date_of_birth,g.phone,
        (SELECT COUNT(*) FROM attendances a JOIN class_sessions cs ON cs.id=a.session_id WHERE cs.class_id=ce.class_id AND a.student_id=s.id) AS total,
        (SELECT COUNT(*) FROM attendances a JOIN class_sessions cs ON cs.id=a.session_id WHERE cs.class_id=ce.class_id AND a.student_id=s.id AND a.status='PRESENT') AS present
        FROM class_enrollments ce JOIN students s ON s.id=ce.student_id JOIN guardians g ON g.id=s.guardian_id
        WHERE ce.class_id=:cid AND {condition} ORDER BY s.student_code,s.id""", cid=class_id, day=on_date)


def students(actor, class_id):
    a = assignment(actor, class_id, "roster")
    return [{"id": str(s["id"]), "code": s["student_code"], "name": s["full_name"], "birth": short(s["date_of_birth"]),
        "phone": s["phone"] or "", "rate": round(s["present"]*100/s["total"], 1) if s["total"] else 0} for s in roster_rows(a["class_id"])]


def sessions(actor, start, end=None):
    start = parse_date(start)
    end = parse_date(end) if end else start
    if end < start or (end-start).days > 62:
        raise AppError("Khoảng lịch không hợp lệ (tối đa 62 ngày)", 422)
    classes = {c["id"]: c for c in class_list(actor)}
    sid = staff(actor)
    result = []
    for s in rows("""SELECT s.*,c.name,g.code AS group_code,r.name AS room,u.full_name AS teacher,
        (SELECT COUNT(*) FROM class_enrollments ce WHERE ce.class_id=s.class_id AND ce.enrolled_date<=s.session_date AND (ce.left_date IS NULL OR ce.left_date>=s.session_date)) AS students,
        (SELECT COUNT(*) FROM attendances a WHERE a.session_id=s.id) AS marked,
        (SELECT COUNT(*) FROM attendances a WHERE a.session_id=s.id AND a.status='PRESENT') AS present
        FROM class_sessions s JOIN classes c ON c.id=s.class_id JOIN courses co ON co.id=c.course_id
        LEFT JOIN course_groups g ON g.id=co.group_id JOIN rooms r ON r.id=s.room_id
        JOIN staff_profiles sp ON sp.id=s.lecturer_id JOIN users u ON u.id=sp.user_id
        LEFT JOIN class_assistant_assignments ca ON ca.class_id=c.id AND ca.assistant_id=:sid
        WHERE c.status<>'CANCELLED' AND s.session_date BETWEEN :start AND :end AND
          ((ca.id IS NOT NULL AND ca.revoked_at IS NULL) OR (ca.id IS NULL AND (c.assistant_id=:sid OR s.assistant_id=:sid)))
        ORDER BY s.session_date,s.start_time,s.id""", sid=sid, start=start, end=end):
        c = classes.get(str(s["class_id"]))
        if c:
            result.append({"id": str(s["id"]), "classId": c["id"], "name": s["name"], "courseId": (s["group_code"] or "").lower(),
                "iso": short(s["session_date"]), "time": f"{s['start_time']:%H:%M}-{s['end_time']:%H:%M}", "startTime": f"{s['start_time']:%H:%M}",
                "endTime": f"{s['end_time']:%H:%M}", "room": s["room"], "teacher": s["teacher"], "students": s["students"], "permissions": c["permissions"],
                "sessionStatus": s["status"], "status": "cancelled" if s["status"] == "CANCELLED" else "attended" if s["students"] and s["marked"] == s["students"] else "upcoming",
                "att": f"{s['present']}/{s['students']}"})
    return result


def session_context(actor, session_id, *, lock=False):
    session_id = ident(session_id)
    s = one("SELECT * FROM class_sessions WHERE id=:id", id=session_id)
    if not s:
        raise NotFoundError("Không tìm thấy buổi hỗ trợ")
    a = assignment(actor, s["class_id"], "attendance", lock=lock)
    # A substitute assigned to one session cannot access other sessions of that class.
    if a["id"] is None and s["assistant_id"] != a["assistant_id"]:
        c = one("SELECT assistant_id FROM classes WHERE id=:id", id=s["class_id"])
        if c["assistant_id"] != a["assistant_id"]:
            raise ForbiddenError("Không được phân công cho buổi hỗ trợ này")
    if lock:
        s = one("SELECT * FROM class_sessions WITH(UPDLOCK,HOLDLOCK) WHERE id=:id", id=session_id)
    return s


def attendance(actor, session_id):
    s = session_context(actor, session_id)
    saved = {r["student_id"]: r for r in rows("SELECT * FROM attendances WHERE session_id=:id", id=s["id"])}
    result = []
    for student in roster_rows(s["class_id"], s["session_date"]):
        r = saved.get(student["id"])
        if r:
            ui_status, clean_note = shared._map_attendance_status(r["status"], r["note"])
        else:
            ui_status, clean_note = "", ""
        result.append({
            "studentId": str(student["id"]),
            "name": student["full_name"],
            "code": student["student_code"],
            "status": ui_status,
            "note": clean_note,
        })
    editable = s["status"] != "CANCELLED" and datetime.now(TZ).replace(tzinfo=None) >= datetime.combine(s["session_date"], s["start_time"])
    if s["status"] == "COMPLETED" and any(int(r["studentId"]) not in saved for r in result):
        editable = False
    return {"sessionId": str(s["id"]), "classId": str(s["class_id"]), "date": short(s["session_date"]), "status": s["status"],
        "editable": editable, "savedAt": max((short(r["recorded_at"]) for r in saved.values()), default=None), "rows": result}


def save_attendance(actor, session_id, body):
    s = session_context(actor, session_id, lock=True)
    eligible = {str(r["id"]) for r in roster_rows(s["class_id"], s["session_date"])}
    shared.persist_attendance(actor, s, body, eligible)
    db.session.commit()
    return attendance(actor, session_id)


def attendance_session(actor, session_id=None, class_id=None, day=None):
    if class_id:
        assignment(actor, class_id, "attendance")
    s = session_context(actor, session_id) if session_id else None
    if s and class_id and s["class_id"] != ident(class_id):
        raise AppError("Buổi hỗ trợ không thuộc lớp đã chọn", 422)
    items = sessions(actor, short(s["session_date"]) if s else day)
    selected = next((item for item in items if (item["id"] == str(session_id) if s else
        (not class_id or item["classId"] == str(class_id)) and "attendance" in item["permissions"] and item["status"] != "cancelled")), None)
    return {"sessions": items, "selectedSession": selected, "attendance": attendance(actor, selected["id"]) if selected else None}


def grant_context(actor, grant_id, *, edit=False):
    grant_id = ident(grant_id)
    g = one("SELECT class_id FROM assistant_grading_grants WHERE id=:id", id=grant_id)
    if not g:
        raise NotFoundError("Không tìm thấy quyền nhập điểm")
    a = assignment(actor, g["class_id"], lock=edit, formal=True)
    hint = "WITH(UPDLOCK,HOLDLOCK)" if edit else ""
    g = one(f"""SELECT g.*,a.title,a.test_date,a.status AS assessment_status,w.review_state,c.name AS class_name,u.full_name AS teacher
        FROM assistant_grading_grants g {hint} JOIN assessments a ON a.id=g.assessment_id
        JOIN assessment_workflows w ON w.assessment_id=a.id JOIN classes c ON c.id=g.class_id
        JOIN staff_profiles sp ON sp.id=c.lecturer_id JOIN users u ON u.id=sp.user_id
        WHERE g.id=:id AND g.assignment_id=:aid""", id=grant_id, aid=a["id"])
    if not g:
        raise ForbiddenError("Quyền nhập điểm không thuộc trợ giảng này")
    pending = one("SELECT id FROM assistant_grade_submissions WHERE grant_id=:id AND status='PENDING'", id=grant_id)
    now = datetime.now(TZ)
    state = "revoked" if g["revoked_at"] else "published" if g["assessment_status"] == "PUBLISHED" or g["review_state"] == "CONFIRMED" else "scheduled" if now < g["opens_at"] else "expired" if now > g["closes_at"] else "open"
    if edit and (state != "open" or pending):
        raise ForbiddenError("Quyền nhập điểm chưa mở, đã đóng hoặc bảng điểm đang chờ duyệt")
    return g, {"id": str(g["id"]), "classId": str(g["class_id"]), "className": g["class_name"], "assessmentId": str(g["assessment_id"]),
        "title": g["title"], "teacher": g["teacher"], "opensAt": short(g["opens_at"]), "closesAt": short(g["closes_at"]),
        "state": state, "pending": bool(pending), "submissionId": str(pending["id"]) if pending else None}


def draft_header(grant_id, *, lock=False):
    # Keep version and rows from the same snapshot until this request finishes.
    hint = "WITH(UPDLOCK,HOLDLOCK)" if lock else "WITH(HOLDLOCK)"
    return one(f"SELECT * FROM assistant_grade_drafts {hint} WHERE grant_id=:id", id=grant_id)


def check_version(draft, body):
    version = bytes(draft["version"]).hex() if draft else None
    if "version" not in body or body["version"] != version:
        raise ConflictError("Bản nháp đã thay đổi ở cửa sổ khác. Hãy tải lại trước khi tiếp tục.")


def grade_draft(actor, grant_id):
    g, summary = grant_context(actor, grant_id)
    draft = draft_header(g["id"])
    saved = {r["student_id"]: r for r in rows("SELECT * FROM assistant_grade_draft_rows WHERE grant_id=:id", id=g["id"])}
    return {**summary, "grantId": summary["id"], "editable": summary["state"] == "open" and not summary["pending"],
        "version": bytes(draft["version"]).hex() if draft else None, "updatedAt": short(draft["updated_at"]) if draft else None,
        "rows": [{"studentId": str(s["id"]), "name": s["full_name"], "code": s["student_code"],
            "scores": [float(saved[s["id"]][key]) if s["id"] in saved and saved[s["id"]][key] is not None else "" for key in SKILLS],
            "note": (saved[s["id"]]["note"] or "") if s["id"] in saved else ""} for s in roster_rows(g["class_id"], g["test_date"])]}


def validated_rows(g, body, *, complete=False):
    eligible = {str(r["id"]) for r in roster_rows(g["class_id"], g["test_date"])}
    if complete and not eligible:
        raise AppError("Kỳ kiểm tra chưa có học viên để gửi điểm", 422)
    values = shared.validate_scores(body.get("rows"), eligible, complete, score_max=g.get("score_max") or 10)
    if len(values) != len(eligible):
        raise AppError("Danh sách điểm cần có đầy đủ học viên của kỳ kiểm tra", 422)
    return values


def save_draft(actor, grant_id, body):
    g, _ = grant_context(actor, grant_id, edit=True)
    draft = draft_header(g["id"], lock=True)
    check_version(draft, body)
    validated = validated_rows(g, body)
    if draft:
        run("UPDATE assistant_grade_drafts SET updated_by=:actor,updated_at=SYSDATETIMEOFFSET() WHERE grant_id=:id", actor=actor.id, id=g["id"])
    else:
        run("""INSERT INTO assistant_grade_drafts(grant_id,assignment_id,class_id,assessment_id,updated_by)
            VALUES(:id,:assignment,:cid,:assessment,:actor)""", id=g["id"], assignment=g["assignment_id"], cid=g["class_id"], assessment=g["assessment_id"], actor=actor.id)
    run("DELETE FROM assistant_grade_draft_rows WHERE grant_id=:id", id=g["id"])
    for sid, scores, note in validated:
        run("""INSERT INTO assistant_grade_draft_rows(grant_id,student_id,class_id,listening_score,reading_score,speaking_score,writing_score,note)
            VALUES(:id,:sid,:cid,:listening_score,:reading_score,:speaking_score,:writing_score,:note)""",
            id=g["id"], sid=sid, cid=g["class_id"], note=note, **dict(zip(SKILLS, scores)))
    shared.audit(actor, "assistant_grade_drafts", g["id"], {"rows": len(validated)})
    result = grade_draft(actor, grant_id)
    db.session.commit()
    return result


def submit_grades(actor, grant_id, body):
    g, _ = grant_context(actor, grant_id, edit=True)
    draft = draft_header(g["id"], lock=True)
    check_version(draft, body)
    if not draft:
        raise AppError("Cần lưu bản nháp trước khi gửi duyệt", 422)
    stored = rows("SELECT * FROM assistant_grade_draft_rows WHERE grant_id=:id ORDER BY student_id", id=g["id"])
    stored_body = {"rows": [{"studentId": str(r["student_id"]), "scores": [r[k] for k in SKILLS], "note": r["note"] or ""} for r in stored]}
    validated = validated_rows(g, stored_body, complete=True)
    if "rows" in body and sorted(validated_rows(g, body, complete=True)) != sorted(validated):
        raise ConflictError("Điểm gửi duyệt khác bản nháp đã lưu. Hãy lưu và tải lại trước khi gửi.")
    submission_id = run("""INSERT INTO assistant_grade_submissions(grant_id,assignment_id,class_id,assessment_id,submitted_by) OUTPUT INSERTED.id
        VALUES(:grant,:assignment,:cid,:assessment,:actor)""", grant=g["id"], assignment=g["assignment_id"], cid=g["class_id"], assessment=g["assessment_id"], actor=actor.id).scalar_one()
    for sid, scores, note in validated:
        run("""INSERT INTO assistant_grade_submission_rows(submission_id,student_id,class_id,assessment_id,listening_score,reading_score,speaking_score,writing_score,note)
            VALUES(:id,:sid,:cid,:assessment,:listening_score,:reading_score,:speaking_score,:writing_score,:note)""",
            id=submission_id, sid=sid, cid=g["class_id"], assessment=g["assessment_id"], note=note, **dict(zip(SKILLS, scores)))
    # Invalidate pre-submission tabs, including after a later return for correction.
    run("UPDATE assistant_grade_drafts SET updated_by=:actor,updated_at=SYSDATETIMEOFFSET() WHERE grant_id=:id", actor=actor.id, id=g["id"])
    shared.audit(actor, "assistant_grade_submissions", submission_id, {"grant_id": g["id"], "rows": len(validated)}, AuditAction.CREATE)
    db.session.commit()
    return {"id": str(submission_id), "status": "PENDING"}


def create_request(actor, body):
    a = assignment(actor, body.get("classId"), lock=True, formal=True)
    target = one("""SELECT a.id,p.opens_at,p.closes_at FROM assessments a
        JOIN assessment_workflows w ON w.assessment_id=a.id JOIN assessment_grading_periods p ON p.id=w.period_id
        WHERE a.id=:id AND a.class_id=:cid AND a.status='DRAFT' AND w.review_state<>'CONFIRMED'""", id=ident(body.get("assessmentId")), cid=a["class_id"])
    if not target:
        raise AppError("Kỳ điểm không thuộc lớp hoặc đã đóng", 422)
    start, end = parse_dt(body.get("from")), parse_dt(body.get("to"))
    if start >= end or end <= datetime.now(TZ) or start < target["opens_at"] or end > target["closes_at"]:
        raise AppError("Thời gian yêu cầu phải nằm trong kỳ nhập điểm và còn hiệu lực", 422)
    note = str(body.get("note") or "").strip()
    if not 1 <= len(note) <= 500:
        raise AppError("Lý do cần từ 1 đến 500 ký tự", 422)
    if one("SELECT id FROM assistant_grading_requests WHERE assignment_id=:aid AND assessment_id=:id AND status='PENDING'", aid=a["id"], id=target["id"]):
        raise ConflictError("Đã có yêu cầu cho kỳ điểm này đang chờ duyệt")
    request_id = run("""INSERT INTO assistant_grading_requests(assignment_id,class_id,assessment_id,requested_by,request_note,requested_from,requested_to)
        OUTPUT INSERTED.id VALUES(:aid,:cid,:assessment,:actor,:note,:start,:end)""", aid=a["id"], cid=a["class_id"], assessment=target["id"], actor=actor.id, note=note, start=start, end=end).scalar_one()
    shared.audit(actor, "assistant_grading_requests", request_id, {"class_id": a["class_id"], "assessment_id": target["id"]}, AuditAction.CREATE)
    db.session.commit()
    return {"id": str(request_id), "status": "PENDING"}


def workspace(actor):
    sid = staff(actor)
    classes = class_list(actor)
    accessible = {c["id"] for c in classes}
    periods = [{"classId": str(p["class_id"]), "assessmentId": str(p["id"]), "title": p["title"], "status": p["status"],
        "opensAt": short(p["opens_at"]), "closesAt": short(p["closes_at"])} for p in rows("""SELECT a.*,p.opens_at,p.closes_at
        FROM assessments a LEFT JOIN assessment_workflows w ON w.assessment_id=a.id LEFT JOIN assessment_grading_periods p ON p.id=w.period_id
        WHERE (w.review_state IS NULL OR w.review_state<>'CONFIRMED') ORDER BY a.id DESC""") if str(p["class_id"]) in accessible]
    grants = [grant_context(actor, g["id"])[1] for g in rows("""SELECT g.id,g.class_id FROM assistant_grading_grants g
        JOIN class_assistant_assignments ca ON ca.id=g.assignment_id WHERE ca.assistant_id=:sid AND ca.revoked_at IS NULL ORDER BY g.id DESC""", sid=sid) if str(g["class_id"]) in accessible]
    requests, submissions = [], []
    for table, output in (("assistant_grading_requests", requests), ("assistant_grade_submissions", submissions)):
        for r in rows(f"""SELECT x.*,a.title,c.name AS class_name,u.full_name AS teacher FROM {table} x
            JOIN class_assistant_assignments ca ON ca.id=x.assignment_id JOIN assessments a ON a.id=x.assessment_id
            JOIN classes c ON c.id=x.class_id JOIN staff_profiles sp ON sp.id=c.lecturer_id JOIN users u ON u.id=sp.user_id
            WHERE ca.assistant_id=:sid ORDER BY x.id DESC""", sid=sid):
            item = {"id": str(r["id"]), "classId": str(r["class_id"]), "className": r["class_name"], "assessmentId": str(r["assessment_id"]),
                "title": r["title"], "teacher": r["teacher"], "status": r["status"], "reviewedAt": short(r["reviewed_at"]),
                "reviewNote": (r["review_note"] or "") if output is requests else (r["return_reason"] or "")}
            if output is requests:
                item.update(createdAt=short(r["requested_at"]), note=r["request_note"] or "", **{"from": short(r["requested_from"]), "to": short(r["requested_to"])})
            else:
                count = one("SELECT COUNT(*) AS n FROM assistant_grade_submission_rows WHERE submission_id=:id", id=r["id"])["n"]
                item.update(createdAt=short(r["submitted_at"]), grantId=str(r["grant_id"]), studentCount=count)
            output.append(item)
    return {"staffId": str(sid), "classes": classes, "periods": periods, "grants": grants, "requests": requests, "submissions": submissions}
