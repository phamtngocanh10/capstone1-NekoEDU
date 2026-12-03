"""Replace business/demo records with a verified, provider-attested workbook.

Default is a read-only plan. Apply requires the exact source SHA and a SQL Server
COPY_ONLY backup which is verified again before any mutation. All replacement
and reconciliation happen in one transaction; no FK/check is disabled. A full
typed logical snapshot and the byte-identical source are retained locally too.
"""
from __future__ import annotations

import argparse
import base64
from collections import defaultdict
from datetime import date, datetime, time, timezone, timedelta
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil
import sys

import bcrypt
from dotenv import dotenv_values
import openpyxl
from sqlalchemy import create_engine, inspect, text

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND / "scripts"))
from prepare_database import execute_autocommit, identity, require_identity

SOURCE_SHA = "e88542c3806bf774f5e43870344a786274d1632242840f7a9f85a636b05ecf42"
AS_OF = date(2026, 9, 30)
TZ = timezone(timedelta(hours=7))
HEADERS = {
    "DanhSachHocSinh": 2, "TheoDoiHocPhi": 3,
    "BangThuChi_09_2025_09_2026": 3, "SoQuyChiTiet_HoaDon": 2,
    "DanhSachLop_LichHoc": 2, "GhiDanh_ChiTiet": 1,
    "HoaDon_HocPhi": 1, "ThanhToan": 1, "BuoiHoc_Lich": 1,
    "DiemDanh": 1, "KetQua_KiemTra": 1, "ThuChi_ChuanHoa": 1,
    "LichSu_TrangThai": 1,
}
PRESERVE = {"roles", "levels", "permission_resources", "role_permissions",
            "alembic_version", "sysdiagrams", "revoked_tokens", "audit_logs"}
EXPECTED = {"students": 387, "class_enrollments": 387, "classes": 15,
            "course_groups": 3, "courses": 8,
            "tuition_invoices": 1101, "payments": 1188, "class_sessions": 360,
            "attendances": 3561, "assessment_results": 1548,
            "finance_transactions": 32, "center_monthly_actuals": 13,
            "staff_profiles": 17, "users": 17}


class ImportErrorSafe(RuntimeError):
    pass


def emit(event, **fields):
    print(json.dumps({"event": event, **fields}, ensure_ascii=False, default=str), flush=True)


def iso(value):
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def encoded(value):
    """Typed, reversible representation for the private logical backup."""
    if isinstance(value, bytes):
        return {"__type": "bytes", "value": base64.b64encode(value).decode()}
    if isinstance(value, Decimal):
        return {"__type": "Decimal", "value": str(value)}
    if isinstance(value, (datetime, date, time)):
        return {"__type": type(value).__name__, "value": value.isoformat()}
    return value


def day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%m/%Y"):
        try:
            return datetime.strptime(str(value), pattern).date()
        except ValueError:
            pass
    raise ImportErrorSafe("Invalid or missing source date.")


def stamp(value):
    # Text binding keeps the explicit offset with pyodbc's DATETIMEOFFSET target.
    return datetime.combine(day(value), time.min, TZ).isoformat()


def clock(value):
    return value if isinstance(value, time) else time.fromisoformat(str(value))


def phone(value):
    value = str(int(value)) if isinstance(value, (int, float)) else str(value).strip()
    if re.fullmatch(r"[1-9][0-9]{8}", value):
        value = "0" + value  # restore the leading zero lost by an Excel numeric cell
    if not re.fullmatch(r"0[0-9]{9}", value):
        raise ImportErrorSafe("Invalid phone in source; no placeholder will be generated.")
    return value


def level(value):
    return str(value).strip().upper().replace(" ", "_")


def gender(value):
    mapping = {"Nam": "MALE", "Nữ": "FEMALE", "Khác": "OTHER"}
    if value not in mapping:
        raise ImportErrorSafe("Unrecognized source gender; no value will be assumed.")
    return mapping[value]


def schedule_parts(value):
    days = [int(v)-1 for v in re.findall(r"Thứ (\d)", value)]
    if re.search(r"\bCN\b|Chủ nhật", value, re.IGNORECASE):
        days.append(7)
    hours = re.findall(r"\d{2}:\d{2}", value)
    if len(days) != 2 or len(hours) != 2:
        raise ImportErrorSafe("Unrecognized source class schedule.")
    start, end = map(clock, hours)
    minutes = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    if minutes <= 0:
        raise ImportErrorSafe("Invalid source class duration.")
    return days, start, end, minutes


def source_course_grouping(tables):
    """Group actual level labels without inventing ages, levels or courses."""
    groups, assignments = [], {}
    for r in tables["GhiDanh_ChiTiet"]:
        match = re.fullmatch(r"(KINDY|KID|TEEN)(?:_(\d+))?", level(r[4]))
        if match is None:
            raise ImportErrorSafe("Source level cannot be grouped by the existing catalog taxonomy.")
        prefix, number = match.groups()
        curriculum_level = int(number) if number else None
        if prefix not in groups:
            groups.append(prefix)
        assignment = (prefix, curriculum_level)
        if r[3] in assignments and assignments[r[3]] != assignment:
            raise ImportErrorSafe("Source course has inconsistent curriculum grouping.")
        assignments[r[3]] = assignment
    return groups, assignments


def assign_source_course_groups(c, tables):
    groups, assignments = source_course_grouping(tables)
    existing = code_map(c, "course_groups", "code")
    if set(existing)-set(groups):
        raise ImportErrorSafe("Unexpected catalog groups; refusing to overwrite unrelated groups.")
    for order, code in enumerate(groups, 1):
        if code not in existing:
            existing[code] = insert_id(c, "course_groups", {"code": code, "name": code,
                "description": "Nhóm các cấp độ cùng tiền tố trong dữ liệu trung tâm cung cấp.",
                "sort_order": order, "status": "ACTIVE"})
    live_courses = code_map(c, "courses", "course_code")
    if set(live_courses) != set(assignments):
        raise ImportErrorSafe("Live course keys differ from the attested source.")
    for code, (group, number) in assignments.items():
        c.execute(text("UPDATE courses SET group_id=:group_id,curriculum_level=:number WHERE course_code=:code"),
                  {"group_id": existing[group], "number": number, "code": code})
    return {"groups": groups, "course_assignments": {
        code: {"group": group, "curriculum_level": number} for code, (group, number) in assignments.items()}}


def load_source(path):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
    tables, source_records = {}, []
    for sheet in workbook:
        rows = list(sheet.values)
        header_row = HEADERS.get(sheet.title)
        headers = rows[header_row - 1] if header_row else None
        data = []
        staff_headers = None
        for number, values in enumerate(rows, 1):
            if not any(v is not None for v in values):
                continue
            if sheet.title == "DanhSachNhanVien":
                if values[0] == "Mã NV":
                    staff_headers = values
                selected_headers = staff_headers
            else:
                selected_headers = headers if header_row and number > header_row else None
            record = {str(h) if h is not None else f"Column_{n+1}": iso(v)
                      for n, (h, v) in enumerate(zip(selected_headers or (), values))}
            record["__cells"] = [iso(v) for v in values]
            source_records.append({"sheet_name": sheet.title, "row_number": number,
                                   "record_json": json.dumps(record, ensure_ascii=False)})
            if header_row and number > header_row and values[0] is not None:
                # The finance total is a summary, not a 14th observed month.
                if sheet.title.startswith("BangThuChi") and not re.fullmatch(r"\d{2}/\d{4}", str(values[0])):
                    continue
                data.append(tuple(values))
        if header_row:
            tables[sheet.title] = data
        elif sheet.title == "DanhSachNhanVien":
            tables[sheet.title] = [tuple(v) for v in rows
                                   if v[0] and re.fullmatch(r"(?:MGR|GVVN|GVNN|TA)\d+", str(v[0]))]
    workbook.close()
    required = set(HEADERS) | {"DanhSachNhanVien"}
    if required - tables.keys():
        raise ImportErrorSafe("Required worksheet missing.")
    return digest, tables, source_records


def validate(tables):
    keys = {"DanhSachHocSinh": 387, "GhiDanh_ChiTiet": 387,
            "HoaDon_HocPhi": 1101, "ThanhToan": 1188,
            "DanhSachLop_LichHoc": 15, "BuoiHoc_Lich": 360,
            "DiemDanh": 3561, "KetQua_KiemTra": 1548,
            "ThuChi_ChuanHoa": 32, "BangThuChi_09_2025_09_2026": 13,
            "DanhSachNhanVien": 17}
    for name, count in keys.items():
        if len(tables[name]) != count:
            raise ImportErrorSafe(f"Unexpected source row count in {name}.")
        ids = [r[0] for r in tables[name]]
        if len(ids) != len(set(ids)):
            raise ImportErrorSafe(f"Duplicate source key in {name}.")
    students = {r[0] for r in tables["DanhSachHocSinh"]}
    classes = {r[0] for r in tables["DanhSachLop_LichHoc"]}
    invoices = {r[0]: r for r in tables["HoaDon_HocPhi"]}
    sessions = {r[0]: r for r in tables["BuoiHoc_Lich"]}
    amounts = defaultdict(int)
    for r in tables["ThanhToan"]:
        if r[1] not in invoices or invoices[r[1]][1] != r[9] or day(r[3]) > AS_OF:
            raise ImportErrorSafe("Invalid source payment relationship/date.")
        if r[5] != "Thu học phí" or int(r[4]) <= 0:
            raise ImportErrorSafe("Unsupported payment/refund type; no silent conversion.")
        if r[6] not in {"Đã đối soát (mô phỏng)", "Chờ xác minh", "Đã đối soát"}:
            raise ImportErrorSafe("Unknown payment reconciliation state.")
        amounts[r[1]] += int(r[4])
    for r in invoices.values():
        if r[1] not in students or r[2] not in classes or int(r[6])-int(r[7])-int(r[8]) != int(r[10]):
            raise ImportErrorSafe("Invoice identity or monetary equation failed.")
        if amounts[r[0]] > int(r[10]) or day(r[5]) < day(r[4]):
            raise ImportErrorSafe("Invoice overpayment or invalid dates.")
    seen = set()
    for r in tables["DiemDanh"]:
        key = (r[1], r[2])
        if r[1] not in sessions or r[2] not in students or key in seen:
            raise ImportErrorSafe("Attendance identity mismatch or duplicate.")
        if sessions[r[1]][1] != r[3] or day(sessions[r[1]][3]) != day(r[4]):
            raise ImportErrorSafe("Attendance class/date mismatch.")
        seen.add(key)
    ledger = defaultdict(lambda: [0, 0])
    for r in tables["ThuChi_ChuanHoa"]:
        d = day(r[1]); ledger[d.replace(day=1)][0 if r[2] == "Thu" else 1] += int(r[4])
    for r in tables["BangThuChi_09_2025_09_2026"]:
        d = day(r[0])
        if d in ledger and ledger[d] != [int(r[3]), int(r[17])]:
            raise ImportErrorSafe("Ledger and monthly source do not reconcile.")
    for r in tables["DanhSachHocSinh"]:
        phone(r[7])
        gender(r[3])
        if day(r[8]) <= day(r[4]):
            raise ImportErrorSafe("Invalid student enrollment date.")
    fees = defaultdict(set)
    for r in invoices.values():
        fees[r[2]].add(int(r[6]))
    for r in tables["DanhSachLop_LichHoc"]:
        schedule_parts(r[4])
        if len(fees[r[0]]) != 1:
            raise ImportErrorSafe("Class has no single source base fee; manual mapping required.")
    return {"sheet_counts": {k: len(v) for k, v in tables.items()},
            "payment_total": sum(amounts.values()),
            "pending_reconciliation_count": sum(r[6] == "Chờ xác minh" for r in tables["ThanhToan"]),
            "ledger_matches_observed_months": len(ledger),
            "no_completion_or_dropout_invented": True}


def quote(name):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name):
        raise ImportErrorSafe("Unexpected SQL identifier.")
    return "[" + name + "]"


def insert_many(c, table, rows):
    if not rows:
        return
    columns = list(rows[0])
    if any(set(r) != set(columns) for r in rows):
        raise ImportErrorSafe("Inconsistent insert columns.")
    statement = text(f"INSERT INTO dbo.{quote(table)} ({','.join(map(quote, columns))}) "
                     f"VALUES ({','.join(':'+v for v in columns)})")
    for offset in range(0, len(rows), 200):
        c.execute(statement, rows[offset:offset+200])


def insert_id(c, table, values):
    columns = list(values)
    return c.execute(text(f"INSERT INTO dbo.{quote(table)} ({','.join(map(quote,columns))}) "
                          f"OUTPUT INSERTED.id VALUES ({','.join(':'+v for v in columns)})"), values).scalar_one()


def code_map(c, table, column):
    return dict(c.execute(text(f"SELECT {quote(column)},id FROM dbo.{quote(table)}")).all())


def table_counts(c, names):
    return {name: int(c.execute(text(f"SELECT COUNT_BIG(*) FROM dbo.{quote(name)}")).scalar_one())
            for name in names}


def logical_backup(c, names, folder):
    payload = {}
    for name in sorted(names):
        payload[name] = [{key: encoded(value) for key, value in r.items()}
                         for r in c.execute(text(f"SELECT * FROM dbo.{quote(name)}")).mappings()]
    raw = json.dumps({"format": "neko-typed-snapshot-v1", "identity": identity(c),
                      "tables": payload}, ensure_ascii=False).encode("utf8")
    target = folder / "before-import.snapshot.json.gz"
    target.write_bytes(gzip.compress(raw))
    restored = json.loads(gzip.decompress(target.read_bytes()))
    if {k: len(v) for k, v in restored["tables"].items()} != table_counts(c, names):
        raise ImportErrorSafe("Logical backup verification failed.")
    return {"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "rows": {k: len(v) for k, v in payload.items()}}


def clear_business(c, inspector, names, manager):
    pending = set(names) - PRESERVE - {"users", "staff_profiles"}
    dependencies = {n: {fk["referred_table"] for fk in inspector.get_foreign_keys(n, schema="dbo")
                        if fk["referred_table"] != n} for n in pending}
    order = []
    while pending:
        leaves = sorted(n for n in pending if not any(n in dependencies[child] for child in pending))
        if not leaves:
            raise ImportErrorSafe("Unexpected FK cycle; no constraints will be disabled.")
        for name in leaves:
            c.execute(text(f"DELETE FROM dbo.{quote(name)}"))
            order.append(name); pending.remove(name)
    c.execute(text("DELETE FROM staff_profiles WHERE user_id <> :manager"), {"manager": manager})
    # Explicitly retain audit events while removing references to discarded demo
    # principals. The original actor IDs remain in the verified private backup.
    c.execute(text("UPDATE audit_logs SET actor_user_id=NULL WHERE actor_user_id<>:manager"), {"manager": manager})
    c.execute(text("DELETE FROM revoked_tokens WHERE user_id<>:manager"), {"manager": manager})
    c.execute(text("UPDATE role_permissions SET updated_by=NULL WHERE updated_by<>:manager"), {"manager": manager})
    c.execute(text("UPDATE users SET deleted_by=NULL,locked_by=NULL WHERE id<>:manager OR "
                   "deleted_by<>:manager OR locked_by<>:manager"), {"manager": manager})
    c.execute(text("DELETE FROM users WHERE id<>:manager"), {"manager": manager})
    return order


def apply_records(c, tables, source_records, digest, metadata, manager):
    import_id = insert_id(c, "app_data_imports", {"source_file": "Nekoedudulieu.xlsx",
        "source_sha256": digest, "data_as_of": AS_OF, "status": "APPLIED",
        "metadata_json": json.dumps(metadata, ensure_ascii=False)})
    insert_many(c, "app_source_records", [{"import_id": import_id, **r} for r in source_records])
    insert_many(c, "center_monthly_actuals", [{"import_id": import_id, "month": day(r[0]),
        "students": int(r[1]), "revenue": int(r[3]), "expenses": int(r[17])}
        for r in tables["BangThuChi_09_2025_09_2026"]])
    levels = code_map(c, "levels", "code")
    roles = code_map(c, "roles", "code")
    staff, staff_users = {}, {}
    for r in tables["DanhSachNhanVien"]:
        code = r[0]
        position = "MANAGER" if code.startswith("MGR") else "TEACHING_ASSISTANT" if code.startswith("TA") else "LECTURER"
        if code.startswith("MGR"):
            profile = {"full_name": r[1], "phone": phone(r[6]), "email": r[7],
                       "date_of_birth": day(r[4]), "gender": gender(r[3]), "address": r[8]}
            c.execute(text("UPDATE users SET full_name=:full_name,phone=:phone,email=:email,"
                           "date_of_birth=:date_of_birth,gender=:gender,address=:address,"
                           "avatar_storage_key=NULL WHERE id=:id"), {**profile, "id": manager})
            user_id = manager; hire = None; hourly = None
        else:
            if code.startswith("GVVN"):
                profile = {"full_name": r[1], "phone": phone(r[6]), "email": r[8],
                           "date_of_birth": day(r[4]), "gender": gender(r[3]), "address": r[5]}
                hire = day(r[7]); hourly = None
            elif code.startswith("GVNN"):
                profile = {"full_name": r[1], "phone": phone(r[3]), "email": r[6],
                           "date_of_birth": None, "gender": gender(r[2]), "address": r[5]}
                hire = None; hourly = int(r[8])
            else:
                profile = {"full_name": r[1], "phone": phone(r[4]), "email": r[5],
                           "date_of_birth": day(r[3]), "gender": gender(r[2]), "address": None}
                hire = None; hourly = int(r[7])
            user_id = insert_id(c, "users", {"username": code.lower(), **profile,
                "password_hash": bcrypt.hashpw(secrets.token_bytes(32), bcrypt.gensalt(rounds=10)).decode(),
                "role_id": roles[position], "status": "LOCKED",
                "lock_reason": "Hồ sơ nhập từ Excel; chưa cấp tài khoản đăng nhập"})
        staff_users[code] = user_id
        staff_values = {"user_id": user_id, "staff_code": code, "position": position,
                        "hire_date": hire, "hourly_rate": hourly, "status": "ACTIVE"}
        if code.startswith("MGR"):
            current = c.execute(text("SELECT id FROM staff_profiles WHERE user_id=:id"), {"id": manager}).scalar_one_or_none()
            if current:
                c.execute(text("UPDATE staff_profiles SET staff_code=:staff_code,position=:position,"
                               "hire_date=NULL,hourly_rate=NULL,specialization=NULL,certificate=NULL,"
                               "contract_type=NULL,rate_per_session=0,status='ACTIVE' WHERE id=:id"),
                          {"staff_code": code, "position": position, "id": current})
                staff[code] = current
            else:
                staff[code] = insert_id(c, "staff_profiles", staff_values)
        else:
            staff[code] = insert_id(c, "staff_profiles", staff_values)
    # No guardian names, room capacities or unprovided staff dates are fabricated.
    guardians = {}
    for r in tables["DanhSachHocSinh"]:
        p = phone(r[7])
        if p not in guardians:
            guardians[p] = insert_id(c, "guardians", {"full_name": None, "phone": p, "relationship": "GUARDIAN"})
    insert_many(c, "students", [{"student_code": r[0], "full_name": r[1], "english_name": r[2],
        "gender": gender(r[3]), "date_of_birth": day(r[4]),
        "guardian_id": guardians[phone(r[7])], "current_level_id": levels[level(r[5])],
        "enrolled_at": day(r[8]), "status": "ACTIVE", "note": None}
        for r in tables["DanhSachHocSinh"]])
    students = code_map(c, "students", "student_code")
    source_class_rows = {r[0]: r for r in tables["DanhSachLop_LichHoc"]}
    source_base_fees = defaultdict(set)
    for r in tables["HoaDon_HocPhi"]:
        source_base_fees[r[2]].add(int(r[6]))
    course_rows = {}
    for r in tables["GhiDanh_ChiTiet"]:
        if r[3] in course_rows and course_rows[r[3]]["level_id"] != levels[level(r[4])]:
            raise ImportErrorSafe("Course maps to inconsistent source level.")
        weekdays, _, _, minutes = schedule_parts(source_class_rows[r[2]][4])
        base_fee = next(iter(source_base_fees[r[2]]))
        values = {"course_code": r[3], "level_id": levels[level(r[4])], "name": r[4],
            "sessions_per_week": len(weekdays), "session_minutes": minutes, "monthly_fee": base_fee,
            "description": "Học phí gốc theo chu kỳ của HoaDon_HocPhi; lịch lấy từ DanhSachLop_LichHoc.", "status": "ACTIVE"}
        if r[3] in course_rows and values != course_rows[r[3]]:
            raise ImportErrorSafe("Source classes sharing a course have different fee/schedule definitions.")
        course_rows[r[3]] = values
    insert_many(c, "courses", list(course_rows.values()))
    assign_source_course_groups(c, tables)
    courses = code_map(c, "courses", "course_code")
    room_codes = sorted({r[3] for r in tables["DanhSachLop_LichHoc"]})
    insert_many(c, "rooms", [{"code": n, "name": n, "capacity": None, "status": "AVAILABLE"} for n in room_codes])
    rooms = code_map(c, "rooms", "code")
    enrollments_by_class = defaultdict(list)
    for r in tables["GhiDanh_ChiTiet"]:
        enrollments_by_class[r[2]].append(r)
    class_details = {}
    for r in tables["DanhSachLop_LichHoc"]:
        registrations = enrollments_by_class[r[0]]
        start = min(day(v[6]) for v in registrations)
        end = max(day(v[7]) for v in registrations)
        # Both are source planning boundaries; end is never used as completion.
        class_details[r[0]] = {"class_code": r[0], "name": r[1],
            "course_id": courses[registrations[0][3]], "lecturer_id": staff[r[8]],
            "assistant_id": staff[r[10]], "default_room_id": rooms[r[3]],
            "max_students": int(r[6]), "start_date": start, "end_date": end, "status": "ONGOING"}
    insert_many(c, "classes", list(class_details.values()))
    classes = code_map(c, "classes", "class_code")
    schedules = []
    for r in tables["DanhSachLop_LichHoc"]:
        days, start, end, _ = schedule_parts(r[4])
        for d in days:
            schedules.append({"class_id": classes[r[0]], "day_of_week": d,
                              "start_time": start, "end_time": end, "room_id": rooms[r[3]]})
    insert_many(c, "class_schedules", schedules)
    insert_many(c, "class_enrollments", [{"class_id": classes[r[2]], "student_id": students[r[1]],
        "enrolled_date": day(r[5]), "left_date": None, "status": "ACTIVE"}
        for r in tables["GhiDanh_ChiTiet"]])
    session_rows, session_keys = [], {}
    for r in tables["BuoiHoc_Lich"]:
        detail = class_details[r[1]]
        value = {"class_id": classes[r[1]], "session_date": day(r[3]), "start_time": clock(r[4]),
                 "end_time": clock(r[5]), "room_id": detail["default_room_id"],
                 "lecturer_id": staff[r[9]], "assistant_id": detail["assistant_id"],
                 "status": "CANCELLED" if r[7] == "Trung tâm hủy" else "COMPLETED",
                 "note": f"Nguồn {r[0]}" + (f"; {r[8]}" if r[8] else "")}
        key = (value["class_id"], value["session_date"], value["start_time"])
        if key in session_keys.values():
            raise ImportErrorSafe("Duplicate source session tuple.")
        session_keys[r[0]] = key; session_rows.append(value)
    insert_many(c, "class_sessions", session_rows)
    session_ids = {(r[1], r[2], r[3]): r[0] for r in c.execute(text("SELECT id,class_id,session_date,start_time FROM class_sessions"))}
    attend_status = {"Có mặt": "PRESENT", "Đi trễ": "PRESENT", "Vắng có phép": "EXCUSED_ABSENCE", "Vắng không phép": "UNEXCUSED_ABSENCE"}
    insert_many(c, "attendances", [{"session_id": session_ids[session_keys[r[1]]], "student_id": students[r[2]],
        "status": attend_status[r[5]], "recorded_by": manager, "recorded_at": datetime.now(TZ).isoformat(),
        "note": f"Trạng thái nguồn: {r[5]}; nhập Excel {r[0]}; không có thời điểm/người ghi gốc"}
        for r in tables["DiemDanh"]])
    totals = defaultdict(int)
    for r in tables["ThanhToan"]:
        totals[r[1]] += int(r[4])
    insert_many(c, "tuition_invoices", [{"invoice_code": r[0], "student_id": students[r[1]], "class_id": classes[r[2]],
        "billing_month": day(r[3]), "base_amount": int(r[6]), "discount_amount": int(r[7])+int(r[8]),
        "final_amount": int(r[10]), "paid_amount": totals[r[0]], "due_date": day(r[5]),
        "status": "PAID" if totals[r[0]] == int(r[10]) and int(r[10]) > 0 else "PARTIAL" if totals[r[0]] else "UNPAID",
        "generated_by": "IMPORT", "created_at": stamp(r[4]), "policy_discount_snapshot": int(r[7]),
        "manual_adjustment_snapshot": int(r[8])}
        for r in tables["HoaDon_HocPhi"]])
    invoices = code_map(c, "tuition_invoices", "invoice_code")
    insert_many(c, "tuition_invoice_items", [{"invoice_id": invoices[r[0]], "line_no": 1, "item_type": "TUITION",
        "description": f"Học phí chu kỳ 8 buổi {r[3]}; số tiền sau giảm trừ theo nguồn", "amount": int(r[10])}
        for r in tables["HoaDon_HocPhi"]])
    insert_many(c, "payments", [{"payment_code": r[0], "invoice_id": invoices[r[1]], "amount": int(r[4]),
        "method": "CASH" if r[7] == "Tiền mặt" else "BANK_TRANSFER", "paid_at": stamp(r[3]),
        "received_by": None, "transaction_ref": None, "note": r[10],
        "reconciliation_status": "PENDING" if r[6] == "Chờ xác minh" else "VERIFIED"}
        for r in tables["ThanhToan"]])
    categories = {}
    for r in tables["ThuChi_ChuanHoa"]:
        key = (r[2], r[3])
        if key not in categories:
            categories[key] = insert_id(c, "finance_categories", {"code": f"SRC{len(categories)+1:03}", "name": r[3],
                "txn_type": "INCOME" if r[2] == "Thu" else "EXPENSE"})
    insert_many(c, "finance_transactions", [{"txn_code": r[0], "category_id": categories[(r[2], r[3])],
        "amount": int(r[4]), "txn_date": day(r[1]), "description": r[8], "created_by": None}
        for r in tables["ThuChi_ChuanHoa"]])
    groups = defaultdict(list)
    for r in tables["KetQua_KiemTra"]:
        groups[(r[2], day(r[3]), day(r[4]), r[5], r[6], int(r[8]))].append(r)
    for (class_code, tested, published, exam, skill, maximum), results in groups.items():
        detail = class_details[class_code]
        assessment_id = insert_id(c, "assessments", {"class_id": classes[class_code],
            "level_id": levels[level(next(r[2] for r in tables["DanhSachLop_LichHoc"] if r[0] == class_code))],
            "assessment_type": "MONTHLY", "title": f"{exam} — {skill}", "test_date": tested,
            "score_min": 0, "score_max": maximum, "status": "PUBLISHED", "created_by": manager,
            "published_by": manager, "published_at": stamp(published)})
        insert_many(c, "assessment_workflows", [{"assessment_id": assessment_id, "class_id": classes[class_code],
            "course_id": detail["course_id"], "display_label": f"{exam} — {skill}", "review_state": "CONFIRMED",
            "confirmed_by": manager, "confirmed_at": datetime.now(TZ).isoformat()}])
        insert_many(c, "assessment_results", [{"assessment_id": assessment_id, "student_id": students[r[1]],
            "score": Decimal(str(r[7])), "comment": f"{r[9]}; nguồn {r[0]}; nhập Excel, không có người ghi gốc",
            "recorded_by": manager, "recorded_at": datetime.now(TZ).isoformat()} for r in results])
    return import_id


def reconcile(c, names, tables, metadata, manager):
    actual = table_counts(c, names)
    mismatches = {k: {"expected": n, "actual": actual.get(k)} for k, n in EXPECTED.items() if actual.get(k) != n}
    populated = {"users", "staff_profiles", "guardians", "courses", "rooms", "classes", "class_schedules",
        "students", "class_enrollments", "class_sessions", "attendances", "tuition_invoices", "tuition_invoice_items",
        "payments", "finance_categories", "finance_transactions", "assessments", "assessment_results", "assessment_workflows",
        "app_data_imports", "app_source_records", "center_monthly_actuals", "course_groups"} | PRESERVE
    unexpected = {k: n for k, n in actual.items() if n and k not in populated}
    paid = int(c.execute(text("SELECT COALESCE(SUM(amount),0) FROM payments")).scalar_one())
    invoice_paid = int(c.execute(text("SELECT COALESCE(SUM(paid_amount),0) FROM tuition_invoices")).scalar_one())
    pending = c.execute(text("SELECT COUNT(*) FROM payments WHERE reconciliation_status='PENDING'")).scalar_one()
    untrusted = c.execute(text("SELECT (SELECT COUNT(*) FROM sys.foreign_keys WHERE is_disabled=1 OR is_not_trusted=1) + "
                              "(SELECT COUNT(*) FROM sys.check_constraints WHERE is_disabled=1 OR is_not_trusted=1)")).scalar_one()
    if mismatches or unexpected or paid != metadata["payment_total"] or paid != invoice_paid or pending != 25 or untrusted:
        raise ImportErrorSafe("Post-import reconciliation failed: " + json.dumps({"counts": mismatches, "unexpected": unexpected,
            "payment_totals_match": paid == metadata["payment_total"] == invoice_paid,
            "pending": pending, "untrusted_constraints": untrusted}))
    return {"rows": actual, "payments_received": paid, "invoice_paid": invoice_paid,
            "pending_reconciliation": pending, "untrusted_constraints": untrusted,
            "no_seed_business_tables_populated": True, "manager_user_id_preserved": manager}


def main():
    sys.stdout.reconfigure(encoding="utf8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(r"C:\Users\ACER\Downloads\Nekoedudulieu.xlsx"))
    parser.add_argument("--expected-sha256", default=SOURCE_SHA)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--sql-backup", help="Verified COPY_ONLY .bak path accessible to the SQL Server service")
    args = parser.parse_args()
    digest, tables, records = load_source(args.source)
    if digest != args.expected_sha256:
        raise ImportErrorSafe("Workbook SHA does not match the explicitly expected source.")
    metadata = validate(tables)
    metadata.update({"provider_attestation": "User confirmed actual center data; simulation annotations were entered in error",
        "data_as_of": AS_OF.isoformat(), "source_sha256": digest,
        "payment_observation_complete_through": AS_OF.isoformat(), "source_records": len(records),
        "derived_planning_fields": "Class start=min source enrollment start; end=max expected source end, not completion",
        "absent_fields_left_null": ["guardian full name", "room capacity", "staff hire date when absent"],
        "import_attribution": "Manager is technical import actor, not asserted original recorder/publisher",
        "payments": "Received funds include pending reconciliation; reconciliation status preserved separately",
        "finance": "Only 32 source ledger transactions; monthly aggregates separately stored, never double-counted with payments",
        "raw_source_annotations_preserved": True, "serving_models_published": False})
    metadata["course_grouping"] = "Derived from source level prefixes; curriculum number only when an actual suffix exists"
    config = dotenv_values(BACKEND / ".env")
    engine = create_engine(config["DATABASE_URL"], hide_parameters=True, pool_pre_ping=True, fast_executemany=False)
    with engine.connect() as c:
        actual_identity = identity(c); require_identity(actual_identity, "NEKO_EDU")
        inspector = inspect(c); names = inspector.get_table_names(schema="dbo")
        before_counts = table_counts(c, names)
        manager = c.execute(text("SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id "
                                "WHERE u.username='mg01' AND r.code='MANAGER' AND u.status='ACTIVE'")).scalar_one()
        emit("source_validated", **metadata)
        emit("replacement_plan", database=actual_identity["database"], expected_rows=EXPECTED,
             before_rows=before_counts, preserved_tables=sorted(PRESERVE), preserved_login="mg01",
             apply_requested=args.apply)
    if not args.apply:
        return 0
    if not args.sql_backup:
        raise ImportErrorSafe("Apply requires a verified SQL Server backup path.")
    execute_autocommit(engine, "RESTORE VERIFYONLY FROM DISK = ? WITH CHECKSUM", (args.sql_backup,))
    folder = BACKEND / ".local-backups" / "real-data-import" / datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    folder.mkdir(parents=True, exist_ok=False)
    archived = folder / args.source.name
    shutil.copy2(args.source, archived)
    if hashlib.sha256(archived.read_bytes()).hexdigest() != digest:
        raise ImportErrorSafe("Archived source verification failed.")
    with engine.begin() as c:
        inspector = inspect(c)
        require_identity(identity(c), "NEKO_EDU", actual_identity["server"])
        if c.execute(text("SELECT version_num FROM alembic_version")).scalar_one() != "0017":
            raise ImportErrorSafe("Apply requires reviewed migration 0017.")
        lock = c.execute(text("DECLARE @r int; EXEC @r=sp_getapplock @Resource='NekoEDUActualWorkbookImport', "
                              "@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=5000; SELECT @r;")).scalar_one()
        if lock < 0:
            raise ImportErrorSafe("Could not acquire import lock.")
        # Lock all mutable tables so a snapshot and replacement cannot race UI writes.
        for name in sorted(set(names)-PRESERVE):
            c.execute(text(f"SELECT TOP(1) 1 FROM dbo.{quote(name)} WITH (TABLOCKX,HOLDLOCK)"))
        backup = logical_backup(c, names, folder)
        emit("logical_backup_verified", path=backup["path"], sha256=backup["sha256"])
        order = clear_business(c, inspector, names, manager)
        import_id = apply_records(c, tables, records, digest, metadata, manager)
        result = reconcile(c, names, tables, metadata, manager)
        manifest = {"status": "APPLIED", "import_id": import_id, "source_file": args.source.name,
                    "source_sha256": digest, "data_as_of": AS_OF.isoformat(), "sql_backup": args.sql_backup,
                    "logical_backup": backup, "source_archive": str(archived), "metadata": metadata,
                    "verification": result, "delete_order": order}
        # Persist private manifest before commit; a final commit receipt distinguishes it.
        (folder / "manifest.pending.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf8")
    (folder / "manifest.pending.json").replace(folder / "manifest.json")
    emit("actual_workbook_import_committed", import_id=import_id, manifest=str(folder / "manifest.json"), **result)
    engine.dispose()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ImportErrorSafe as error:
        emit("import_stopped", reason=str(error), database_changes="none_or_transaction_rolled_back")
        raise SystemExit(2)
