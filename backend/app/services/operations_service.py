"""SQL-backed Manager operations. Invoice headers and existing cycle policy remain authoritative."""
import base64
import binascii
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from functools import wraps
import hashlib
from io import BytesIO
import json
from uuid import uuid4

from flask import has_request_context, request, send_file
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.common.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from app.extensions import db
from app.models import AuditAction, AuditLog, RoleCode
from app.services.data_context import report_as_of, source_status


def _params(values):
    # pyodbc can discard tzinfo when binding datetime objects to text SQL. ISO strings
    # retain the supplied offset when SQL Server converts to DATETIMEOFFSET.
    return {key: value.isoformat() if isinstance(value, datetime) else value for key, value in (values or {}).items()}


def _rows(sql, params=None):
    return [dict(r) for r in db.session.execute(text(sql), _params(params)).mappings().all()]


def _one(sql, params=None):
    return db.session.execute(text(sql), _params(params)).mappings().one_or_none()


def _scalar(sql, params=None):
    return db.session.execute(text(sql), _params(params)).scalar_one()


def _json(value):
    if isinstance(value, dict):
        return {k: _json(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json(v) for v in value]
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def _fmt(value):
    return value.strftime("%d/%m/%Y") if value else "—"


def _code(prefix):
    return prefix + uuid4().hex[:16].upper()


def _audit(entity, entity_id, data, actor, ip_address, *, update=False):
    db.session.add(AuditLog(actor_user_id=actor.id,
        action=AuditAction.UPDATE if update else AuditAction.CREATE,
        entity_name=entity, entity_id=entity_id, new_data=_json(data), ip_address=ip_address))


def _transaction(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        try:
            result = fn(*args, **kwargs)
            db.session.commit()
            return _json(result)
        except IntegrityError as exc:
            db.session.rollback()
            raise ConflictError("Dữ liệu đã thay đổi hoặc không đáp ứng ràng buộc. Vui lòng tải lại và kiểm tra dữ liệu.") from exc
        except Exception:
            db.session.rollback()
            raise
    return wrapped


def _file(file, actor):
    try:
        content = base64.b64decode(file["content"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AppError("Nội dung tệp không hợp lệ") from exc
    if not 1 <= len(content) <= 20 * 1024 * 1024:
        raise AppError("Tệp phải từ 1 byte đến 20 MB")
    return _scalar("""INSERT INTO stored_files (filename,mime_type,byte_size,content,sha256,uploaded_by)
        OUTPUT INSERTED.id VALUES (:name,:mime,:size,:content,:hash,:actor)""",
        {"name": file["name"], "mime": file.get("mime") or "application/octet-stream",
         "size": len(content), "content": content, "hash": hashlib.sha256(content).hexdigest(), "actor": actor.id})


def download_file(file_id, *, actor):
    row = _one("SELECT filename,mime_type,content FROM stored_files WHERE id=:id", {"id": file_id})
    if row is None:
        raise NotFoundError("Không tìm thấy tệp")
    return send_file(BytesIO(bytes(row["content"])), mimetype=row["mime_type"],
        as_attachment=True, download_name=row["filename"])


def tuition(*, actor):
    rows = _rows("""SELECT i.id AS invoice_id,s.id AS student_id,s.student_code,s.full_name,c.name AS class_name,
        i.invoice_code,i.final_amount,i.paid_amount,i.due_date,i.status,i.tuition_cycle_id,
        (SELECT COALESCE(SUM(p.amount),0) FROM payments p WHERE p.invoice_id=i.id
            AND p.reconciliation_status='PENDING') AS pending_amount
        FROM tuition_invoices i JOIN students s ON s.id=i.student_id JOIN classes c ON c.id=i.class_id
        WHERE i.status<>'CANCELLED' ORDER BY i.due_date DESC,i.id DESC""")
    today = report_as_of()
    items = [{"id": r["student_code"], "backendId": r["student_id"], "invoiceId": r["invoice_id"],
        "invoiceCode": r["invoice_code"], "name": r["full_name"], "className": r["class_name"],
        "fee": int(r["final_amount"]), "paid": int(r["paid_amount"]), "due": _fmt(r["due_date"]),
        "pendingAmount": int(r['pending_amount']),
        "status": "pending" if r['pending_amount'] else "paid" if r["status"] == "PAID" or r["final_amount"] == r["paid_amount"] else
            "overdue" if r["due_date"] < today else "soon"} for r in rows]
    stats = _one("""SELECT COALESCE(SUM(final_amount-paid_amount),0) AS debt,
        COUNT(DISTINCT CASE WHEN final_amount>paid_amount THEN student_id END) AS debt_count,
        COUNT(DISTINCT CASE WHEN final_amount>paid_amount AND due_date BETWEEN :as_of
            AND DATEADD(day,7,:as_of) THEN student_id END) AS soon_count,
        SUM(CASE WHEN status='PAID' THEN 1 ELSE 0 END) AS settled,COUNT(*) AS invoice_count
        FROM tuition_invoices WHERE status<>'CANCELLED'""", {'as_of': today})
    collected = _scalar("""SELECT COALESCE(SUM(amount),0) FROM payments
        WHERE paid_at>=:month AND paid_at<DATEADD(day,1,:as_of)""", {'month': today.replace(day=1), 'as_of': today})
    return _json({"items": items, "total": len(items), "stats": {**dict(stats), "collected": collected},
                  'dataSource': source_status(), 'dataAsOf': today})


def tuition_risks(*, actor):
    rows = _rows("""SELECT a.id,a.student_id,s.student_code,s.full_name,a.detail,a.status,a.review_note,
        COALESCE(b.outstanding_amount,0) AS debt,
        (SELECT TOP 1 c.name FROM class_enrollments e JOIN classes c ON c.id=e.class_id
          WHERE e.student_id=s.id ORDER BY CASE WHEN e.status='ACTIVE' THEN 0 ELSE 1 END,e.id DESC) AS class_name
        FROM ai_alerts a JOIN students s ON s.id=a.student_id
        LEFT JOIN v_student_tuition_balance b ON b.student_id=s.id
        WHERE a.alert_type IN ('DEBT_RISK','TUITION_DATA_ANOMALY')
          AND a.source<>'SEED'
          AND a.status IN ('NEW','ACKNOWLEDGED')
          AND (a.alert_type<>'DEBT_RISK' OR COALESCE(b.outstanding_amount,0)>0)
        ORDER BY a.id DESC""")
    base_items = []
    for r in rows:
        rnote = r.get("review_note") or ""
        is_recheck = rnote.startswith("[RECHECK]")
        base_items.append({
            "id": r["id"], "studentId": r["student_id"], "code": r["student_code"],
            "name": r["full_name"], "className": r["class_name"] or "—", "debt": r["debt"],
            "reason": r["detail"], "reminded": r["status"] == "ACKNOWLEDGED",
            "reviewState": "recheck" if is_recheck else ("accepted" if r["status"] == "ACKNOWLEDGED" else "open"),
            "reviewNote": rnote.replace("[RECHECK]", "").strip(),
        })
    from app.services import ai_bridge_service
    return _json(ai_bridge_service.enrich_tuition_risks(base_items))


def payment_history(student_id, *, actor):
    student = _one("SELECT id,student_code,full_name,enrolled_at FROM students WHERE student_code=:code", {"code": student_id})
    if student is None:
        raise NotFoundError("Không tìm thấy học viên")
    invoices = _rows("""SELECT i.*,c.name AS class_name,
        (SELECT COALESCE(SUM(p.amount),0) FROM payments p WHERE p.invoice_id=i.id AND p.reconciliation_status='PENDING') AS pending_amount,
        (SELECT MAX(p.paid_at) FROM payments p WHERE p.invoice_id=i.id) AS last_paid_at,
        (SELECT TOP 1 p.method FROM payments p WHERE p.invoice_id=i.id ORDER BY p.paid_at DESC,p.id DESC) AS last_method,
        tc.cycle_number FROM tuition_invoices i JOIN classes c ON c.id=i.class_id
        LEFT JOIN tuition_cycles tc ON tc.id=i.tuition_cycle_id
        WHERE i.student_id=:id AND i.status<>'CANCELLED' ORDER BY i.due_date DESC,i.id DESC""", {"id": student["id"]})
    payments = _rows("""SELECT p.id,p.payment_code,p.invoice_id,p.amount,p.method,p.paid_at,p.note,p.reconciliation_status AS reconciliationStatus,r.receipt_no
        FROM payments p JOIN tuition_invoices i ON i.id=p.invoice_id LEFT JOIN receipts r ON r.payment_id=p.id
        WHERE i.student_id=:id ORDER BY p.paid_at DESC,p.id DESC""", {"id": student["id"]})
    methods = {"CASH": "Tiền mặt", "BANK_TRANSFER": "Chuyển khoản", "MOMO": "MoMo", "VNPAY": "VNPAY"}
    items = [{"id": r["invoice_code"], "backendId": r["id"], "item":
        f"Học phí chu kỳ {r['cycle_number']} · 8 buổi" if r["tuition_cycle_id"] else f"Học phí · {r['class_name']}",
        "amount": r["final_amount"], "paid": r["paid_amount"], "balance": r["final_amount"]-r["paid_amount"],
        'pendingAmount': r['pending_amount'], 'billingMonth': _json(r['billing_month']),
        'className': r['class_name'], 'invoiceCode': r['invoice_code'],
        "due": _fmt(r["due_date"]), "paidAt": _fmt(r["last_paid_at"]), "method": methods.get(r["last_method"], "—"),
        "status": "pending" if r['pending_amount'] else "paid" if r["paid_amount"] == r["final_amount"] else "overdue" if r["due_date"] < report_as_of() else "upcoming"}
        for r in invoices]
    return _json({"items": items, "payments": payments, 'dataSource': source_status(), 'dataAsOf': report_as_of(), "student": {
        "id": student["student_code"], "backendId": student["id"], "name": student["full_name"],
        "joined": _fmt(student["enrolled_at"]), "className": invoices[0]["class_name"] if invoices else "—"}})


def _category(name, txn_type):
    category = _one(
        """SELECT TOP 1 id FROM finance_categories
           WHERE (name=:name OR code=:name OR CONVERT(nvarchar(30),id)=:name) AND txn_type=:type
           ORDER BY CASE WHEN code IN ('TUITION','PAYROLL') THEN 0 ELSE 1 END, id""",
        {"name": name, "type": txn_type},
    )
    if category is None:
        raise AppError("Danh mục thu/chi không hợp lệ với loại khoản đã chọn")
    return category["id"]


def _ensure_tuition_category():
    """Get or auto-create the canonical INCOME category (TUITION) inside the active transaction."""
    category = _one("SELECT TOP 1 id, txn_type FROM finance_categories WITH (UPDLOCK, HOLDLOCK) WHERE code='TUITION'")
    if category is not None:
        if category["txn_type"] != "INCOME":
            raise ConflictError("Danh mục TUITION phải là khoản thu. Vui lòng kiểm tra cấu hình thu chi.")
        return category["id"]
    existing = _one(
        """SELECT TOP 1 id, code FROM finance_categories WITH (UPDLOCK, HOLDLOCK)
           WHERE txn_type='INCOME' AND name=N'Thu học phí' ORDER BY id"""
    )
    if existing is not None:
        if str(existing["code"] or "").upper().startswith("SRC"):
            db.session.execute(text("UPDATE finance_categories SET code='TUITION' WHERE id=:id"), {"id": existing["id"]})
        return existing["id"]
    return _scalar(
        """INSERT INTO finance_categories(code, name, txn_type)
           OUTPUT INSERTED.id VALUES('TUITION', N'Thu học phí', 'INCOME')"""
    )


def _ledger_insert(category_id, amount, txn_date, description, actor, *, payment_id=None, payroll_id=None, txn_code=None):
    return _scalar("""INSERT INTO finance_transactions
        (txn_code,category_id,amount,txn_date,description,payment_id,payroll_id,created_by)
        OUTPUT INSERTED.id VALUES (:code,:category,:amount,:date,:description,:payment,:payroll,:actor)""",
        {"code": txn_code or _code("TX"), "category": category_id, "amount": amount, "date": txn_date,
         "description": description, "payment": payment_id, "payroll": payroll_id, "actor": actor.id})


def _collect_payment(payload, *, actor, ip_address):
    invoice = _one("""SELECT id,student_id,invoice_code,status,final_amount,paid_amount
        FROM tuition_invoices WITH (UPDLOCK,HOLDLOCK) WHERE invoice_code=:code""", {"code": payload["invoice"]})
    if invoice is None:
        raise NotFoundError("Không tìm thấy hóa đơn")
    payment_code = "PT" + hashlib.sha256(payload["request_id"].encode()).hexdigest()[:16].upper() if payload.get("request_id") else _code("PT")
    previous = _one("""SELECT p.id,p.invoice_id,p.amount,p.method,p.paid_at,p.note,r.receipt_no FROM payments p
        JOIN receipts r ON r.payment_id=p.id WHERE p.payment_code=:code""", {"code": payment_code})
    if previous:
        if (previous["invoice_id"] != invoice["id"] or int(previous["amount"]) != payload["amount"] or previous["method"] != payload["method"]
                or previous["paid_at"].date() != payload["date"] or (previous["note"] or "") != payload["note"]):
            raise ConflictError("Yêu cầu thanh toán này đã được dùng với dữ liệu khác")
        return {"payment_id": previous["id"], "receipt_no": previous["receipt_no"], "paid_amount": int(invoice["paid_amount"]),
            "balance": int(invoice["final_amount"]-invoice["paid_amount"])}
    if invoice["status"] == "CANCELLED":
        raise ConflictError("Không thể thanh toán hóa đơn đã hủy")
    balance = int(invoice["final_amount"] - invoice["paid_amount"])
    if not 0 < payload["amount"] <= balance:
        raise ConflictError("Số tiền phải lớn hơn 0 và không vượt quá công nợ hóa đơn")
    paid_at = datetime.combine(payload["date"], time(12), tzinfo=timezone(timedelta(hours=7)))
    payment_id = _scalar("""INSERT INTO payments (payment_code,invoice_id,amount,method,paid_at,received_by,note)
        OUTPUT INSERTED.id VALUES (:code,:invoice,:amount,:method,:paid,:actor,:note)""",
        {"code": payment_code, "invoice": invoice["id"], "amount": payload["amount"], "method": payload["method"],
         "paid": paid_at, "actor": actor.id, "note": payload["note"]})
    total = int(invoice["paid_amount"]) + payload["amount"]
    db.session.execute(text("UPDATE tuition_invoices SET paid_amount=:total,status=:status WHERE id=:id"),
        {"total": total, "status": "PAID" if total == int(invoice["final_amount"]) else "PARTIAL", "id": invoice["id"]})
    receipt_no = _code("BL")
    db.session.execute(text("""INSERT INTO receipts(receipt_no,payment_id,issued_at,issued_by)
        VALUES(:code,:payment,SYSDATETIMEOFFSET(),:actor)"""), {"code": receipt_no, "payment": payment_id, "actor": actor.id})
    category_id = _ensure_tuition_category()
    txn_id = _ledger_insert(category_id, payload["amount"], payload["date"],
        f"Thu học phí {invoice['invoice_code']}", actor, payment_id=payment_id)
    for file in payload["files"]:
        file_id = _file(file, actor)
        db.session.execute(text("INSERT INTO finance_transaction_attachments(transaction_id,file_id) VALUES(:txn,:file)"),
            {"txn": txn_id, "file": file_id})
    _audit("payments", payment_id, {"invoice_id": invoice["id"], "amount": payload["amount"],
        "receipt_no": receipt_no, "finance_transaction_id": txn_id}, actor, ip_address)
    _audit("tuition_invoices", invoice["id"], {"paid_amount": total}, actor, ip_address, update=True)
    remaining_student_debt = _scalar(
        """SELECT COALESCE(SUM(final_amount - paid_amount), 0)
           FROM tuition_invoices WHERE student_id=:sid AND status<>'CANCELLED'""",
        {"sid": invoice["student_id"]},
    )
    if int(remaining_student_debt or 0) <= 0:
        db.session.execute(
            text("""UPDATE ai_alerts
                    SET status='RESOLVED', reviewed_by=:actor, reviewed_at=SYSDATETIMEOFFSET(),
                        review_note=COALESCE(review_note, N'Đã tự động đóng sau khi học viên tất toán đủ công nợ')
                    WHERE student_id=:sid AND alert_type='DEBT_RISK' AND status IN ('NEW','ACKNOWLEDGED')"""),
            {"sid": invoice["student_id"], "actor": actor.id},
        )
    return {"payment_id": payment_id, "receipt_no": receipt_no, "paid_amount": total,
        "balance": int(invoice["final_amount"]) - total}


@_transaction
def collect_payment(payload, *, actor, ip_address):
    return _collect_payment(payload, actor=actor, ip_address=ip_address)


def _payroll(month):
    return _rows("""SELECT s.id,u.full_name,s.position,s.hourly_rate,
        COALESCE(h.teaching_hours,0) AS teaching_hours,COALESCE(h.session_count,0) AS session_count,
        p.id AS payroll_id,p.calculation_basis,p.total_amount,p.status,p.bonus,p.deduction,p.teaching_hours AS saved_hours,
        p.hourly_rate AS saved_rate FROM staff_profiles s JOIN users u ON u.id=s.user_id
        LEFT JOIN v_staff_teaching_hours h ON h.staff_id=s.id AND h.payroll_month=:month
        LEFT JOIN staff_payrolls p ON p.staff_id=s.id AND p.payroll_month=:month
        WHERE s.position IN ('LECTURER','TEACHING_ASSISTANT') AND (s.status='ACTIVE' OR p.id IS NOT NULL)
        ORDER BY u.full_name,s.id""", {"month": month})


def _vnd_fmt(amount):
    return f"{int(round(amount or 0)):,}đ".replace(",", ".")


def _cashflow_alert(income_vnd, expense_vnd, period_label):
    inc = int(round(income_vnd or 0))
    exp = int(round(expense_vnd or 0))
    net = inc - exp
    deficit = max(0, exp - inc)
    ratio_pct = round((exp / inc) * 100.0, 1) if inc > 0 else (100.0 if exp > 0 else 0.0)
    if exp > inc:
        return {
            "level": "RED",
            "code": "OVER_BUDGET",
            "title": "Cảnh báo: Chi thực tế đã vượt quá Thu thực tế",
            "message": (
                f"Kỳ {period_label} ghi nhận tổng chi {_vnd_fmt(exp)} vượt tổng thu {_vnd_fmt(inc)} "
                f"— số tiền bội chi {_vnd_fmt(deficit)} (tỷ lệ Chi/Thu {ratio_pct}%)."
            ),
            "incomeVnd": inc,
            "expenseVnd": exp,
            "netVnd": net,
            "deficitVnd": deficit,
            "ratioPct": ratio_pct,
            "periodLabel": period_label,
        }
    if ratio_pct >= 80.0:
        return {
            "level": "YELLOW",
            "code": "NEAR_LIMIT",
            "title": "Cảnh báo: Chi phí đang tiệm cận ngưỡng thu",
            "message": (
                f"Kỳ {period_label} có tỷ lệ Chi/Thu thực tế đạt {ratio_pct}% "
                f"({_vnd_fmt(exp)} / {_vnd_fmt(inc)}), phần dư còn lại {_vnd_fmt(net)}."
            ),
            "incomeVnd": inc,
            "expenseVnd": exp,
            "netVnd": net,
            "deficitVnd": 0,
            "ratioPct": ratio_pct,
            "periodLabel": period_label,
        }
    return {
        "level": "GREEN",
        "code": "SAFE",
        "title": "Thu – Chi kỳ đang xem nằm trong ngưỡng an toàn",
        "message": (
            f"Kỳ {period_label} có tỷ lệ Chi/Thu thực tế đạt {ratio_pct}% "
            f"(dưới ngưỡng 80%), chênh lệch dương {_vnd_fmt(net)}."
        ),
        "incomeVnd": inc,
        "expenseVnd": exp,
        "netVnd": net,
        "deficitVnd": 0,
        "ratioPct": ratio_pct,
        "periodLabel": period_label,
    }


def ledger(*, actor):
    month_param = (request.args.get("month") or "").strip() if has_request_context() else ""
    if month_param and len(month_param) == 7 and month_param[4] == "-":
        try:
            month = date(int(month_param[:4]), int(month_param[5:7]), 1)
        except ValueError:
            month = report_as_of().replace(day=1)
    else:
        month = report_as_of().replace(day=1)
    entries = _rows("""SELECT TOP 100 t.id,t.txn_date,t.description,t.amount,c.txn_type,
        (SELECT COUNT(*) FROM finance_transaction_attachments a WHERE a.transaction_id=t.id) AS attachment_count
        FROM finance_transactions t JOIN finance_categories c ON c.id=t.category_id ORDER BY t.txn_date DESC,t.id DESC""")
    totals = _one("""SELECT COALESCE(SUM(CASE WHEN c.txn_type='INCOME' THEN t.amount ELSE 0 END),0) AS income,
        COALESCE(SUM(CASE WHEN c.txn_type='EXPENSE' THEN t.amount ELSE 0 END),0) AS expense
        FROM finance_transactions t JOIN finance_categories c ON c.id=t.category_id
        WHERE t.txn_date>=:month AND t.txn_date<DATEADD(month,1,:month)""", {"month": month})
    from app.services.payroll_service import summary as payroll_summary
    payroll_result = payroll_summary(month.strftime('%Y-%m'), actor=actor)
    payroll = payroll_result['items']
    cashflow_alert = _cashflow_alert(totals["income"], totals["expense"], month.strftime("%m/%Y"))
    return _json({"items": [{"id": r["id"], "date": r["txn_date"].strftime("%d/%m"), "title": r["description"],
        "amount": r["amount"]*(1 if r["txn_type"] == "INCOME" else -1), "attachments": r["attachment_count"]} for r in entries],
        "totals": {"income": totals["income"]/Decimal(1000000), "expense": totals["expense"]/Decimal(1000000)},
        "totalsVnd": {"income": int(totals["income"] or 0), "expense": int(totals["expense"] or 0)},
        "cashflowAlert": cashflow_alert,
        "payroll": payroll, "month": month.strftime("%Y-%m"), 'dataSource': source_status(), 'dataAsOf': report_as_of(),
        "categories": _rows("SELECT id,name,txn_type FROM finance_categories ORDER BY name"),
        "closed": payroll_result['closed']} )


@_transaction
def add_ledger(payload, *, actor, ip_address):
    category = _category(payload["category"], "INCOME" if payload["type"] == "income" else "EXPENSE")
    description = payload["note"].strip() or payload["category"]
    code = "TX" + hashlib.sha256(payload["request_id"].encode()).hexdigest()[:16].upper() if payload.get("request_id") else _code("TX")
    previous = _one("SELECT id,category_id,amount,txn_date,description FROM finance_transactions WITH(UPDLOCK,HOLDLOCK) WHERE txn_code=:code", {"code": code})
    if previous:
        if previous["category_id"] != category or int(previous["amount"]) != payload["amount"] or previous["txn_date"] != payload["date"] or previous["description"] != description:
            raise ConflictError("Yêu cầu thu/chi này đã được dùng với dữ liệu khác")
        return {"id": previous["id"]}
    txn_id = _ledger_insert(category, payload["amount"], payload["date"], description, actor, txn_code=code)
    for file in payload["files"]:
        file_id = _file(file, actor)
        db.session.execute(text("INSERT INTO finance_transaction_attachments(transaction_id,file_id) VALUES(:txn,:file)"),
            {"txn": txn_id, "file": file_id})
    txn_month = payload["date"].replace(day=1)
    m_totals = _one("""SELECT COALESCE(SUM(CASE WHEN c.txn_type='INCOME' THEN t.amount ELSE 0 END),0) AS income,
        COALESCE(SUM(CASE WHEN c.txn_type='EXPENSE' THEN t.amount ELSE 0 END),0) AS expense
        FROM finance_transactions t JOIN finance_categories c ON c.id=t.category_id
        WHERE t.txn_date>=:month AND t.txn_date<DATEADD(month,1,:month)""", {"month": txn_month})
    alert = _cashflow_alert(m_totals["income"], m_totals["expense"], txn_month.strftime("%m/%Y"))
    if payload["type"] == "expense" and alert["level"] == "RED":
        managers = _rows("""SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
            WHERE r.code='MANAGER' AND u.status='ACTIVE'""")
        recipient_ids = {int(m["id"]) for m in managers} | {int(actor.id)}
        for uid in recipient_ids:
            db.session.execute(
                text("""INSERT INTO notifications(recipient_user_id,notification_type,title,content,created_by)
                    VALUES(:uid,'GENERAL',:title,:content,:actor)"""),
                {"uid": uid, "title": alert["title"], "content": alert["message"], "actor": actor.id},
            )
    _audit("finance_transactions", txn_id, {k: v for k, v in payload.items() if k != "files"}, actor, ip_address)
    return {"id": txn_id, "cashflowAlert": alert}


@_transaction
def close_payroll(month, *, actor, ip_address):
    # Retain the published route while applying the same individual-confirmation
    # rules as the detailed payroll workspace. Completion alone cannot pay staff.
    from app.services.payroll_service import close_month
    return close_month.__wrapped__(month, actor=actor, ip_address=ip_address)


def _announcement(row):
    pending = int(row.get("pending_count") or 0)
    status = row["status"].lower()
    audience = {"ALL_STUDENTS": "Tất cả học viên", "ALL_USERS": "Tất cả tài khoản",
        "CLASSES": "Các lớp được chọn", "STUDENTS": "Học viên được chọn"}[row["audience_type"]]
    return {"id": str(row["id"]), "title": row["title"], "content": row["content"], "messageType": row["message_type"],
        "status": status, "read": float(row["read_percent"] or 0) if row["status"] in ("SENT", "SENDING") else None,
        "audience": audience, "meta": f"{audience} · {_fmt(row['scheduled_at'] or row['sent_at'] or row['created_at'])}",
        "sender": row["sender"], "important": row["priority"] == "IMPORTANT", "pending": pending,
        "total": int(row["recipient_count"]), "readCount": int(row["read_count"] or 0),
        "scheduledAt": _json(row["scheduled_at"]), "sentAt": _json(row["sent_at"])}


_ANNOUNCEMENT_QUERY = """SELECT a.*,u.full_name AS sender,v.recipient_count,v.read_count,v.read_percent,
    (SELECT COUNT(*) FROM notification_deliveries d JOIN notifications n ON n.id=d.notification_id
        WHERE n.announcement_id=a.id AND d.status='PENDING') AS pending_count
    FROM announcements a JOIN users u ON u.id=a.created_by
    JOIN v_announcement_read_summary v ON v.announcement_id=a.id"""


def announcements(*, actor):
    rows = _rows(_ANNOUNCEMENT_QUERY + " ORDER BY a.is_pinned DESC,a.created_at DESC,a.id DESC")
    sent = [r for r in rows if r["sent_at"] and r["sent_at"].year == date.today().year and r["sent_at"].month == date.today().month]
    total = sum(int(r["recipient_count"]) for r in rows)
    read = sum(int(r["read_count"] or 0) for r in rows)
    return {"items": [_announcement(r) for r in rows], "stats": {"sentThisMonth": len(sent),
        "readPercent": round(100*read/total, 1) if total else 0}}


def announcement_options(*, actor):
    from app.services.recipient_accounts_service import coverage
    return _json({"templates": [{"id": str(r["id"]), "title": r["title"], "content": r["content"],
        "letter": r["title"][:1], "desc": r["message_type"], "messageType": r["message_type"]} for r in _rows(
        "SELECT id,title,content,message_type FROM announcement_templates WHERE is_active=1 ORDER BY id")],
        "classes": _rows("""SELECT c.id,c.name,COUNT(e.id) AS n FROM classes c LEFT JOIN class_enrollments e
            ON e.class_id=c.id AND e.status='ACTIVE' WHERE c.status IN ('PLANNED','ONGOING')
            GROUP BY c.id,c.name ORDER BY c.name"""),
        "studentCount": _scalar("SELECT COUNT(*) FROM students WHERE status='ACTIVE'"),
        "recipientCoverage": coverage(actor=actor),
        "channelAvailability": {"inApp": True, "email": False, "push": False}})


def announcement_detail(announcement_id, *, actor):
    row = _one(_ANNOUNCEMENT_QUERY + " WHERE a.id=:id", {"id": announcement_id})
    if row is None:
        raise NotFoundError("Không tìm thấy thông báo")
    recipients = _rows("""SELECT n.id,u.full_name AS name,n.is_read AS [read],n.read_at,
        COALESCE((SELECT TOP 1 c.name FROM class_enrollments e JOIN classes c ON c.id=e.class_id
          JOIN students s ON s.id=e.student_id WHERE s.user_id=u.id
          OR EXISTS (SELECT 1 FROM student_user_links l WHERE l.student_id=s.id AND l.user_id=u.id)
          ORDER BY CASE WHEN e.status='ACTIVE' THEN 0 ELSE 1 END,e.id DESC),N'—') AS className
        FROM notifications n JOIN users u ON u.id=n.recipient_user_id
        WHERE n.announcement_id=:id ORDER BY u.full_name,n.id""", {"id": announcement_id})
    files = _rows("""SELECT f.id,f.filename AS name,f.byte_size AS size FROM announcement_attachments a
        JOIN stored_files f ON f.id=a.file_id WHERE a.announcement_id=:id ORDER BY a.display_order""", {"id": announcement_id})
    replies = _rows("""SELECT r.id,u.full_name AS name,r.content AS text,r.created_at FROM announcement_replies r
        JOIN users u ON u.id=r.author_user_id WHERE r.announcement_id=:id ORDER BY r.created_at,r.id""", {"id": announcement_id})
    return _json({"item": _announcement(dict(row)), "recipients": [{**r, "at": _fmt(r["read_at"])} for r in recipients],
        "recipientCoverage": _announcement_recipient_coverage(announcement_id, row['audience_type']),
        "files": files, "replies": [{**r, "at": _fmt(r["created_at"])} for r in replies]})


def _resolve_announcement_students(payload):
    ids = set()
    if payload["audience_type"] == "CLASSES":
        for class_id in set(payload["class_ids"]):
            if not _one("SELECT id FROM classes WHERE id=:id AND status<>'CANCELLED'", {"id": class_id}):
                raise AppError("Lớp nhận thông báo không hợp lệ")
            ids.update(r["student_id"] for r in _rows("SELECT student_id FROM class_enrollments WHERE class_id=:id AND status='ACTIVE'", {"id": class_id}))
    elif payload["audience_type"] == "STUDENTS":
        for value in payload["students"]:
            rows = _rows("SELECT id FROM students WHERE student_code=:value OR full_name=:value", {"value": value.strip()})
            if len(rows) != 1:
                raise AppError(f"Không xác định duy nhất học viên '{value}'. Vui lòng dùng mã học viên.")
            ids.add(rows[0]["id"])
    return ids


def _announcement_recipient_coverage(announcement_id, audience_type):
    if audience_type == 'ALL_USERS':
        return None  # The explicit audience is existing active accounts, not all students.
    from app.services.recipient_accounts_service import coverage
    if audience_type == 'ALL_STUDENTS':
        return coverage()
    student_ids = {
        r["student_id"] for r in _rows("SELECT student_id FROM announcement_students WHERE announcement_id=:id", {"id": announcement_id})}
    return coverage(sorted(student_ids))


def _recipients(announcement_id):
    row = _one("SELECT audience_type FROM announcements WHERE id=:id", {"id": announcement_id})
    if row["audience_type"] == "ALL_USERS":
        return [r["id"] for r in _rows("SELECT id FROM users WHERE status='ACTIVE' AND deleted_at IS NULL")]
    plan = _announcement_recipient_coverage(announcement_id, row['audience_type'])
    if plan['onboardingRequired']:
        missing = sum(s['status'] != 'READY' for s in plan['students'])
        raise ConflictError(f'Còn {missing} học viên chưa có tài khoản nhận thông báo hoạt động. Hãy cấp hoặc kiểm tra tài khoản trước khi gửi; chưa gửi cho bất kỳ ai.',
                            errors={'recipientCoverage': plan})
    return sorted({user for s in plan['students'] for user in s['recipientIds']})


def _dispatch_announcement(announcement_id, actor):
    row = _one("SELECT * FROM announcements WITH(UPDLOCK,HOLDLOCK) WHERE id=:id", {"id": announcement_id})
    if row is None:
        raise NotFoundError("Không tìm thấy thông báo")
    if row["status"] in ("SENT", "SENDING"):
        return
    if row["status"] == "CANCELLED":
        raise ConflictError("Thông báo đã hủy")
    if row["scheduled_at"] and row["scheduled_at"] > datetime.now(timezone.utc):
        raise ConflictError("Thông báo chưa đến thời điểm gửi đã lên lịch")
    if not row["title"].strip() or not row["content"].strip():
        raise AppError("Cần tiêu đề và nội dung trước khi gửi")
    if row['send_email'] or row['send_push']:
        raise ConflictError('Hiện hệ thống chỉ hỗ trợ thông báo trong ứng dụng. Hãy tắt Email và Push trước khi gửi; chưa có dịch vụ vận chuyển các kênh này.')
    recipients = _recipients(announcement_id)
    if not recipients:
        raise ConflictError("Đối tượng nhận chưa có tài khoản đang hoạt động được liên kết")
    for recipient in recipients:
        notification = _one("SELECT id FROM notifications WHERE announcement_id=:id AND recipient_user_id=:user", {"id": announcement_id, "user": recipient})
        if notification:
            continue
        notification_id = _scalar("""INSERT INTO notifications(recipient_user_id,notification_type,title,content,created_by,announcement_id)
            OUTPUT INSERTED.id VALUES(:user,:type,:title,:content,:actor,:announcement)""", {
                "user": recipient, "type": row["message_type"] if row["message_type"] in ("TUITION", "SCHEDULE") else "GENERAL",
                "title": row["title"], "content": row["content"], "actor": actor.id, "announcement": announcement_id})
        # IN_APP is delivered by the committed notifications row. External channels remain queued.
        db.session.execute(text("""INSERT INTO notification_deliveries(notification_id,channel,status,attempt_count,delivered_at)
            VALUES(:id,'IN_APP','SENT',1,SYSDATETIMEOFFSET())"""), {"id": notification_id})
        for enabled, channel in ((row["send_email"], "EMAIL"), (row["send_push"], "PUSH")):
            if enabled:
                db.session.execute(text("INSERT INTO notification_deliveries(notification_id,channel,status) VALUES(:id,:channel,'PENDING')"""),
                    {"id": notification_id, "channel": channel})
    db.session.execute(text("""UPDATE announcements SET status=:status,sent_at=SYSDATETIMEOFFSET(),updated_at=SYSDATETIMEOFFSET()
        WHERE id=:id"""), {"id": announcement_id, "status": "SENDING" if row["send_email"] or row["send_push"] else "SENT"})


def _save_announcement(payload, *, actor, ip_address, announcement_id=None):
    if not payload["title"].strip():
        raise AppError("Tiêu đề không được để trống")
    if payload["status"] != "DRAFT" and not payload["content"].strip():
        raise AppError("Nội dung thông báo không được để trống")
    if payload['status'] != 'DRAFT' and (payload['send_email'] or payload['send_push']):
        raise ConflictError('Hiện hệ thống chỉ hỗ trợ thông báo trong ứng dụng. Hãy tắt Email và Push trước khi gửi hoặc hẹn giờ.')
    scheduled = payload["scheduled_at"]
    if scheduled and scheduled.tzinfo is None:
        raise AppError("Thời điểm hẹn giờ phải bao gồm múi giờ")
    if payload["status"] == "SCHEDULED" and (not scheduled or scheduled <= datetime.now(timezone.utc)):
        raise AppError("Thời điểm hẹn giờ phải ở tương lai")
    ids = _resolve_announcement_students(payload)
    if payload["status"] != "DRAFT" and payload["audience_type"] in ("CLASSES", "STUDENTS") and not ids:
        raise AppError("Cần chọn người nhận thông báo")
    params = {
            "template": payload["template_id"], "title": payload["title"].strip(), "content": payload["content"],
            "type": payload["message_type"], "priority": payload["priority"], "audience": payload["audience_type"],
            "status": "SCHEDULED" if payload["status"] == "SCHEDULED" else "DRAFT", "scheduled": scheduled,
            "pin": payload["is_pinned"], "mail": payload["send_email"], "push": payload["send_push"], "actor": actor.id}
    editing = announcement_id is not None
    if editing:
        previous = _one("SELECT status FROM announcements WITH(UPDLOCK,HOLDLOCK) WHERE id=:id", {"id": announcement_id})
        if previous is None:
            raise NotFoundError("Không tìm thấy bản nháp")
        if previous["status"] != "DRAFT":
            raise ConflictError("Chỉ có thể chỉnh sửa thông báo đang là bản nháp")
        params["id"] = announcement_id
        db.session.execute(text("""UPDATE announcements SET template_id=:template,title=:title,content=:content,
            message_type=:type,priority=:priority,audience_type=:audience,status=:status,scheduled_at=:scheduled,
            is_pinned=:pin,send_email=:mail,send_push=:push,updated_at=SYSDATETIMEOFFSET() WHERE id=:id"""), _params(params))
        for table in ("announcement_classes", "announcement_students", "announcement_attachments"):
            db.session.execute(text(f"DELETE FROM {table} WHERE announcement_id=:id"), {"id": announcement_id})
    else:
        announcement_id = _scalar("""INSERT INTO announcements(template_id,title,content,message_type,priority,audience_type,status,
            scheduled_at,is_pinned,send_email,send_push,created_by) OUTPUT INSERTED.id
            VALUES(:template,:title,:content,:type,:priority,:audience,:status,:scheduled,:pin,:mail,:push,:actor)""", params)
    for class_id in set(payload["class_ids"]) if payload["audience_type"] == "CLASSES" else ():
        db.session.execute(text("INSERT INTO announcement_classes(announcement_id,class_id) VALUES(:id,:class)"), {"id": announcement_id, "class": class_id})
    for student_id in ids:
        db.session.execute(text("INSERT INTO announcement_students(announcement_id,student_id) VALUES(:id,:student)"), {"id": announcement_id, "student": student_id})
    for index, file in enumerate(payload["files"], start=1):
        file_id = _file(file, actor)
        db.session.execute(text("INSERT INTO announcement_attachments(announcement_id,file_id,display_order) VALUES(:id,:file,:position)"),
            {"id": announcement_id, "file": file_id, "position": index})
    if payload["status"] == "SENT":
        _dispatch_announcement(announcement_id, actor)
    _audit("announcements", announcement_id, {k: v for k, v in payload.items() if k != "files"}, actor, ip_address, update=editing)
    return announcement_detail(announcement_id, actor=actor)


@_transaction
def create_announcement(payload, *, actor, ip_address):
    return _save_announcement(payload, actor=actor, ip_address=ip_address)


@_transaction
def update_announcement(announcement_id, payload, *, actor, ip_address):
    return _save_announcement(payload, actor=actor, ip_address=ip_address, announcement_id=announcement_id)


@_transaction
def send_announcement(announcement_id, *, actor, ip_address):
    _dispatch_announcement(announcement_id, actor)
    _audit("announcements", announcement_id, {"action": "dispatch"}, actor, ip_address, update=True)
    return announcement_detail(announcement_id, actor=actor)


@_transaction
def remind_announcement(announcement_id, *, actor, ip_address):
    row = _one("SELECT status FROM announcements WHERE id=:id", {"id": announcement_id})
    if row is None:
        raise NotFoundError("Không tìm thấy thông báo")
    if row["status"] not in ("SENDING", "SENT"):
        raise ConflictError("Chỉ có thể nhắc thông báo đã phát hành")
    count = _scalar("SELECT COUNT(*) FROM notifications WHERE announcement_id=:id AND is_read=0", {"id": announcement_id})
    db.session.execute(text("UPDATE notifications SET created_at=SYSDATETIMEOFFSET() WHERE announcement_id=:id AND is_read=0"), {"id": announcement_id})
    # Only retry failed external deliveries. Pending queues are retained without pretending to send.
    db.session.execute(text("""UPDATE d SET status='PENDING',next_attempt_at=SYSDATETIMEOFFSET() FROM notification_deliveries d
        JOIN notifications n ON n.id=d.notification_id WHERE n.announcement_id=:id AND n.is_read=0 AND d.status='FAILED'"""), {"id": announcement_id})
    _audit("announcements", announcement_id, {"action": "remind_unread", "count": count}, actor, ip_address, update=True)
    return {"reminded": count, "external_delivery": "PENDING"}


@_transaction
def reply_announcement(announcement_id, payload, *, actor, ip_address):
    if not payload["content"].strip():
        raise AppError("Phản hồi không được để trống")
    if actor.role.code != RoleCode.MANAGER and not _one("SELECT id FROM notifications WHERE announcement_id=:id AND recipient_user_id=:user", {"id": announcement_id, "user": actor.id}):
        raise ForbiddenError("Bạn không thuộc đối tượng nhận thông báo")
    if not _one("SELECT id FROM announcements WHERE id=:id", {"id": announcement_id}):
        raise NotFoundError("Không tìm thấy thông báo")
    reply_id = _scalar("""INSERT INTO announcement_replies(announcement_id,author_user_id,content)
        OUTPUT INSERTED.id VALUES(:id,:user,:content)""", {"id": announcement_id, "user": actor.id, "content": payload["content"].strip()})
    _audit("announcement_replies", reply_id, {"announcement_id": announcement_id}, actor, ip_address)
    return {"id": reply_id}


def notifications(*, actor):
    rows = _rows("SELECT id,title,content,is_read,created_at,announcement_id,notification_type FROM notifications WHERE recipient_user_id=:user ORDER BY created_at DESC,id DESC", {"user": actor.id})
    return _json({"items": [{"id": str(r["id"]), "title": r["title"], "text": r["content"], "read": bool(r["is_read"]),
        "time": _fmt(r["created_at"]), "announcementId": r["announcement_id"], "type": r["notification_type"]} for r in rows],
        "unread": sum(not r["is_read"] for r in rows)})


@_transaction
def read_notifications(*, actor, ip_address):
    result = db.session.execute(text("""UPDATE notifications SET is_read=1,read_at=SYSDATETIMEOFFSET()
        WHERE recipient_user_id=:user AND is_read=0"""), {"user": actor.id})
    return {"updated": result.rowcount}


def dashboard(*, actor):
    as_of = report_as_of()
    schedule_today = date.today()
    students = _scalar("SELECT COUNT(*) FROM students WHERE status='ACTIVE'")
    today_classes = _rows("""SELECT s.id,c.name,u.full_name AS teacher,r.name AS room,s.start_time,s.end_time,c.max_students,
        (SELECT COUNT(*) FROM class_enrollments e WHERE e.class_id=c.id AND e.status='ACTIVE') AS size,
        CASE WHEN EXISTS(SELECT 1 FROM attendances a WHERE a.session_id=s.id) THEN 1 ELSE 0 END AS done
        FROM class_sessions s JOIN classes c ON c.id=s.class_id JOIN staff_profiles p ON p.id=s.lecturer_id
        JOIN users u ON u.id=p.user_id JOIN rooms r ON r.id=s.room_id
        WHERE s.session_date=:as_of AND s.status<>'CANCELLED' ORDER BY s.start_time,c.name""", {'as_of': schedule_today})
    overdue = _one("""SELECT COALESCE(SUM(final_amount-paid_amount),0) AS amount,COUNT(DISTINCT student_id) AS students
        FROM tuition_invoices WHERE status NOT IN ('PAID','CANCELLED') AND due_date<:as_of""", {'as_of': as_of})
    requests = _rows("""SELECT CONCAT('leave-',q.id) AS id,s.full_name AS name,
        CASE WHEN q.request_type='LEAVE' THEN N'Xin nghỉ' ELSE N'Bảo lưu' END AS status
        FROM student_requests q JOIN students s ON s.id=q.student_id WHERE q.status='PENDING'
        UNION ALL SELECT CONCAT('registration-',q.id),s.full_name,N'Đăng ký lớp'
        FROM portal_course_registrations q JOIN students s ON s.id=q.student_id WHERE q.status='PENDING'
        UNION ALL SELECT CONCAT('payment-',q.id),s.full_name,N'Xác nhận học phí'
        FROM portal_payment_requests q JOIN tuition_invoices i ON i.id=q.invoice_id
        JOIN students s ON s.id=i.student_id WHERE q.status='PENDING'""")
    recent = _rows("SELECT TOP 8 id,title AS text,created_at FROM notifications WHERE recipient_user_id=:user ORDER BY created_at DESC,id DESC", {"user": actor.id})
    if not recent:
        recent = _rows("SELECT TOP 8 id,title AS text,COALESCE(sent_at,created_at) AS created_at FROM announcements WHERE status='SENT' ORDER BY COALESCE(sent_at,created_at) DESC,id DESC")
    alert_summary = _one("""SELECT COUNT(DISTINCT a.student_id) AS alert_count, COALESCE(SUM(b.outstanding_amount),0) AS total_debt
        FROM ai_alerts a JOIN v_student_tuition_balance b ON b.student_id=a.student_id
        WHERE a.source<>'SEED' AND a.status='NEW' AND a.alert_type='DEBT_RISK' AND COALESCE(b.outstanding_amount,0)>0""")
    top_alert = _one("""SELECT TOP 1 a.title, a.detail, s.student_code, s.full_name
        FROM ai_alerts a JOIN students s ON s.id=a.student_id
        JOIN v_student_tuition_balance b ON b.student_id=a.student_id
        WHERE a.source<>'SEED' AND a.status='NEW' AND a.alert_type='DEBT_RISK' AND COALESCE(b.outstanding_amount,0)>0
        ORDER BY b.outstanding_amount DESC, a.created_at DESC, a.id DESC""")
    alert = None
    if alert_summary and int(alert_summary["alert_count"] or 0) > 0:
        cnt = int(alert_summary["alert_count"])
        total_debt = int(alert_summary["total_debt"] or overdue["amount"] or 0)
        sample_txt = f" · Ví dụ: {top_alert['full_name']} ({top_alert['student_code']})" if top_alert and top_alert.get("full_name") else ""
        alert = {
            "title": f"{cnt} học viên có cảnh báo học phí quá hạn cần rà soát",
            "detail": f"Tổng công nợ liên quan {total_debt:,.0f} VND{sample_txt}. Nhấn Xem chi tiết để đối soát và nhắc học phí trong ứng dụng.",
        }
    return _json({"students": students, 'dataSource': source_status(), 'dataAsOf': report_as_of(), "classes": [{"id": r["id"], "name": r["name"], "teacher": r["teacher"],
        "room": r["room"], "time": f"{r['start_time'].strftime('%H:%M')}–{r['end_time'].strftime('%H:%M')}",
        "size": f"{r['size']}/{r['max_students']}", "done": bool(r["done"])} for r in today_classes],
        "overdue": overdue["amount"], "overdueStudents": overdue["students"],
        "requests": requests,
        "recent": [{"id": r["id"], "icon": "chat", "text": r["text"], "time": _fmt(r["created_at"])} for r in recent],
        "alert": alert})


def proposals(*, actor):
    rows = _rows("""SELECT a.id,a.title,a.detail,a.confidence_percent,a.status,a.source,a.recommendation_json,a.review_note,
        s.student_code,s.full_name AS student_name,
        (SELECT TOP 1 c.name FROM class_enrollments e JOIN classes c ON c.id=e.class_id
          WHERE e.student_id=s.id ORDER BY CASE WHEN e.status='ACTIVE' THEN 0 ELSE 1 END,e.id DESC) AS class_name
        FROM ai_alerts a
        LEFT JOIN students s ON s.id=a.student_id
        WHERE a.source<>'SEED' AND a.status IN ('NEW','ACKNOWLEDGED') AND a.alert_type IN ('ENROLLMENT_RECOMMENDATION','REENROLLMENT_RISK','DROPOUT_RISK')
        ORDER BY a.created_at DESC,a.id DESC""")
    items = []
    for r in rows:
        title = r["title"]
        if r.get("student_name"):
            cls_part = f" · {r['class_name']}" if r.get("class_name") else ""
            code_part = f"{r['student_code']}{cls_part}" if r.get("student_code") else cls_part.lstrip(" · ")
            prefix = f"{r['student_name']} ({code_part})" if code_part else r["student_name"]
            title = f"{prefix} — {title}"
        rnote = r.get("review_note") or ""
        is_recheck = rnote.startswith("[RECHECK]")
        items.append({
            "id": str(r["id"]),
            "title": title,
            "why": r["detail"],
            "conf": r["confidence_percent"],
            "source": r["source"],
            "studentCode": r.get("student_code"),
            "studentName": r.get("student_name"),
            "className": r.get("class_name"),
            "state": "recheck" if is_recheck else ("accepted" if r["status"] == "ACKNOWLEDGED" else "open"),
            "reviewNote": rnote.replace("[RECHECK]", "").strip(),
        })
    return _json({"items": items})


@_transaction
def review_alert(alert_id, payload, *, actor, ip_address):
    row = _one("SELECT id,status FROM ai_alerts WITH(UPDLOCK,HOLDLOCK) WHERE id=:id", {"id": alert_id})
    if row is None:
        raise NotFoundError("Không tìm thấy đề xuất")
    decision = payload["decision"]
    note_raw = (payload.get("note") or "").strip()
    if decision == "recheck":
        status = "NEW"
        stored_note = f"[RECHECK] {note_raw or 'Yêu cầu kiểm tra lại dữ liệu trước khi phê duyệt'}"
        resp_status = "RECHECK"
    else:
        status = {"accepted": "ACKNOWLEDGED", "skip": "DISMISSED", "resolved": "RESOLVED"}[decision]
        stored_note = note_raw
        resp_status = status
    if row["status"] not in ("NEW", "ACKNOWLEDGED") and row["status"] != status:
        raise ConflictError("Đề xuất đã được xử lý")
    db.session.execute(text("""UPDATE ai_alerts SET status=:status,reviewed_by=:actor,reviewed_at=SYSDATETIMEOFFSET(),review_note=:note
        WHERE id=:id"""), {"id": alert_id, "status": status, "actor": actor.id, "note": stored_note[:500]})
    _audit("ai_alerts", alert_id, {"decision": decision, "status": status, "note": stored_note}, actor, ip_address, update=True)
    return {"id": alert_id, "status": resp_status, "reviewNote": note_raw}


@_transaction
def remind_tuition(alert_id, *, actor, ip_address):
    row = _one("""SELECT a.id,a.student_id,a.title,a.detail,s.student_code,s.full_name
        FROM ai_alerts a WITH(UPDLOCK,HOLDLOCK) JOIN students s ON s.id=a.student_id
        WHERE a.id=:id AND a.alert_type='DEBT_RISK'""", {"id": alert_id})
    if row is None:
        raise NotFoundError("Không tìm thấy cảnh báo học phí")
    from app.services.recipient_accounts_service import coverage
    plan = coverage([row['student_id']])
    recipients = plan['students'][0]['recipientIds']
    if not recipients:
        raise ConflictError('Học viên chưa có tài khoản nhận thông báo hoạt động. Hãy cấp hoặc kiểm tra tài khoản trước khi nhắc học phí.',
                            errors={'recipientCoverage': plan})
    content = f"{row['full_name']} ({row['student_code']}): {row['detail']}"
    created = 0
    for recipient in recipients:
        existing = _one("""SELECT TOP 1 id FROM notifications WITH(UPDLOCK,HOLDLOCK)
            WHERE recipient_user_id=:user AND notification_type='TUITION' AND title=:title AND content=:content AND is_read=0
            ORDER BY id DESC""", {'user': recipient, 'title': row['title'], 'content': content})
        if existing:
            notification_id = existing['id']
        else:
            notification_id = _scalar("""INSERT INTO notifications(recipient_user_id,notification_type,title,content,created_by)
                OUTPUT INSERTED.id VALUES(:user,'TUITION',:title,:content,:actor)""",
                {'user': recipient, 'title': row['title'], 'content': content, 'actor': actor.id})
            created += 1
        if not _one("SELECT id FROM notification_deliveries WHERE notification_id=:id AND channel='IN_APP'", {'id': notification_id}):
            db.session.execute(text("""INSERT INTO notification_deliveries(notification_id,channel,status,attempt_count,delivered_at)
                VALUES(:id,'IN_APP','SENT',1,SYSDATETIMEOFFSET())"""), {'id': notification_id})
    db.session.execute(text("UPDATE ai_alerts SET status='ACKNOWLEDGED',reviewed_by=:actor,reviewed_at=SYSDATETIMEOFFSET() WHERE id=:id"),
        {"id": alert_id, "actor": actor.id})
    _audit("ai_alerts", alert_id, {"action": "tuition_reminder", "recipient_count": len(recipients)}, actor, ip_address, update=True)
    return {"recipient_count": len(recipients), "created_count": created,
            "already_unread_count": len(recipients)-created, "channel": "IN_APP", "delivery_status": "SENT"}


@_transaction
def preview_announcement(announcement_id, *, actor, ip_address):
    row = _one("SELECT title,content,message_type FROM announcements WHERE id=:id", {"id": announcement_id})
    if row is None:
        raise NotFoundError("Không tìm thấy thông báo")
    notification_id = _scalar("""INSERT INTO notifications(recipient_user_id,notification_type,title,content,created_by)
        OUTPUT INSERTED.id VALUES(:user,'GENERAL',:title,:content,:user)""", {"user": actor.id,
            "title": ("[Xem thử] " + row["title"])[:200], "content": row["content"]})
    _audit("notifications", notification_id, {"preview_announcement_id": announcement_id}, actor, ip_address)
    return {"id": notification_id, "channel": "IN_APP"}


def process_due_announcements(*, limit=100):
    """One worker batch. Persist in-app delivery; leave external channels PENDING.

    Each announcement commits independently. A failed audience does not prevent other
    due announcements from being delivered; errors remain visible in the worker result.
    """
    from app.models import User

    if not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise AppError("Giới hạn xử lý phải từ 1 đến 1000")
    ids = [r["id"] for r in _rows("""SELECT TOP (:limit) id FROM announcements
        WHERE status='SCHEDULED' AND scheduled_at<=SYSDATETIMEOFFSET() ORDER BY scheduled_at,id""", {"limit": limit})]
    delivered = []
    failures = []
    for announcement_id in ids:
        try:
            row = _one("SELECT created_by FROM announcements WITH(UPDLOCK,HOLDLOCK) WHERE id=:id", {"id": announcement_id})
            actor = db.session.get(User, row["created_by"])
            if actor is None:
                raise ConflictError("Không tìm thấy người tạo thông báo")
            _dispatch_announcement(announcement_id, actor)
            _audit("announcements", announcement_id, {"action": "scheduled_dispatch"}, actor, None, update=True)
            db.session.commit()
            delivered.append(announcement_id)
        except Exception as error:
            db.session.rollback()
            failures.append({"id": announcement_id, "message": str(error) if isinstance(error, AppError) else "Không thể ghi giao dịch thông báo"})
    return {"delivered": delivered, "failed": failures}


def _forecast_points(scope, metric=None):
    run = _one("""SELECT TOP 1 id,model_name,model_version,source,completed_at FROM ai_forecast_runs
        WHERE source<>'SEED' AND scope=:scope AND status='COMPLETED' ORDER BY completed_at DESC,id DESC""", {"scope": scope})
    if run is None:
        return None, []
    rows = _rows("""SELECT p.*,COALESCE(c.name,g.name) AS dimension,s.full_name AS student_name,s.student_code
        FROM ai_forecast_points p LEFT JOIN courses c ON c.id=p.course_id LEFT JOIN course_groups g ON g.id=p.course_group_id
        LEFT JOIN students s ON s.id=p.student_id WHERE p.run_id=:id ORDER BY p.period_start,p.id""", {"id": run["id"]})
    return dict(run), [r for r in rows if metric is None or r["metric_code"] == metric]


def _retention_counts():
    # Completed enrollment with a later enrollment is the recorded re-enrollment evidence.
    return _one("""SELECT COUNT(*) AS completed,
        COALESCE(SUM(CASE WHEN EXISTS_LATER=1 THEN 1 ELSE 0 END),0) AS reenrolled
        FROM (SELECT student_id,MAX(EXISTS_LATER) AS EXISTS_LATER FROM
            (SELECT e.student_id,CASE WHEN EXISTS(SELECT 1 FROM class_enrollments n WHERE n.student_id=e.student_id
                AND n.id<>e.id AND n.enrolled_date>COALESCE(e.left_date,e.enrolled_date)) THEN 1 ELSE 0 END AS EXISTS_LATER
            FROM class_enrollments e WHERE e.status='COMPLETED') completed_enrollments GROUP BY student_id) q""")


def retention(*, actor):
    counts = dict(_retention_counts())
    run, points = _forecast_points("COURSE", "REENROLLMENT_PROBABILITY")
    items = []
    for p in points:
        if p["student_id"] is None:
            continue
        cls = _one("""SELECT TOP 1 c.name FROM class_enrollments e JOIN classes c ON c.id=e.class_id
            WHERE e.student_id=:id ORDER BY CASE WHEN e.status='ACTIVE' THEN 0 ELSE 1 END,e.id DESC""", {"id": p["student_id"]})
        basis = json.loads(p["basis_json"]) if p["basis_json"] else {}
        items.append({"id": p["student_code"], "name": p["student_name"], "cls": cls["name"] if cls else "—",
            "gpa": basis.get("gpa", "—"), "rate": basis.get("attendance", "—"), "prob": p["predicted_value"],
            "reasons": basis.get("reasons") if isinstance(basis.get("reasons"), list) else [],
            "tip": basis.get("recommendation", "—")})
    items.sort(key=lambda r: (float(r["prob"]) if r.get("prob") is not None else 999.0, r.get("name") or ""))
    return _json({"items": items, "counts": counts, "run": run})


def dropout(*, actor):
    count = _scalar("SELECT COUNT(*) FROM students WHERE status='DROPPED'")
    students = _scalar("SELECT COUNT(*) FROM students")
    risk = _rows("""SELECT a.id,s.student_code,s.full_name AS name,a.detail AS why,a.severity,a.status FROM ai_alerts a
        JOIN students s ON s.id=a.student_id WHERE a.alert_type='DROPOUT_RISK' AND a.source<>'SEED' AND a.status IN ('NEW','ACKNOWLEDGED')
        ORDER BY a.created_at DESC,a.id DESC""")
    return _json({"count": count, "students": students, "rate": round(100*count/students, 1) if students else 0,
        "items": [{**r, "level": "Cao" if r["severity"] == "HIGH" else "Trung bình"} for r in risk],
        "resolved": _scalar("SELECT COUNT(*) FROM ai_alerts WHERE source<>'SEED' AND alert_type='DROPOUT_RISK' AND status='RESOLVED'")})


def forecast(scope, *, actor):
    scope = {"khoa": "COURSE", "thang": "MONTH", "nam": "YEAR"}.get(scope, scope.upper())
    if scope == "OVERVIEW":
        return _admissions_data(actor)
    if scope not in ("COURSE", "MONTH", "YEAR"):
        raise AppError("Phạm vi dự báo không hợp lệ")
    run, points = _forecast_points(scope)
    return _json({"run": run, "items": points, "total": len(points)})


def _admissions_data(actor):
    from app.services import ai_service

    retention_data = retention(actor=actor)
    dropout_data = dropout(actor=actor)
    completed = int(retention_data["counts"]["completed"])
    reenrolled = int(retention_data["counts"]["reenrolled"])
    retention_rate = round(100*reenrolled/completed, 1) if completed else None
    leads = _one("SELECT COUNT(*) AS total,COALESCE(SUM(CASE WHEN status='ENROLLED' THEN 1 ELSE 0 END),0) AS enrolled FROM admission_leads")
    capacity = _one("""SELECT COALESCE(SUM(max_students),0) AS capacity,
        (SELECT COUNT(*) FROM class_enrollments e JOIN classes x ON x.id=e.class_id WHERE e.status='ACTIVE' AND x.status='ONGOING') AS occupied
        FROM classes WHERE status='ONGOING'""")
    colors = ["var(--success-fill)", "var(--warning-fill)", "var(--primary)"]
    data = {key: [] for key in ("REENROLL", "DROPOUT_TREND", "OVERVIEW_KPIS", "FORECASTS", "PROPOSALS",
        "COURSE_FORECAST", "BASIS", "NEXT_COURSE_ACTIONS", "MONTHS", "BY_COURSE_T10", "WEEKS", "YEAR",
        "QUARTERS", "STRATEGY", "AT_RISK_ENROLL", "REASONS", "DROPOUT_BY_COURSE", "DROPOUT_RISK")}
    data["OVERVIEW_KPIS"] = [
        {"label": "Tỉ lệ tái đăng ký", "value": f"{retention_rate}%" if retention_rate is not None else "—", "accent": colors[0]},
        {"label": "Tỉ lệ nghỉ học", "value": f"{dropout_data['rate']}%", "accent": "var(--danger)"},
        {"label": "Tỉ lệ chuyển đổi", "value": f"{round(100*leads['enrolled']/leads['total'],1)}%" if leads["total"] else "—", "accent": colors[2]},
        {"label": "Tỉ lệ lấp đầy lớp", "value": f"{round(100*capacity['occupied']/capacity['capacity'],1)}%" if capacity["capacity"] else "—", "accent": colors[1]},
    ]
    data["PROPOSALS"] = proposals(actor=actor)["items"]
    data["AT_RISK_ENROLL"] = retention_data["items"]
    data["DROPOUT_RISK"] = dropout_data["items"]
    data["summary"] = {"completed": completed, "reenrolled": reenrolled, "unregistered": completed-reenrolled,
        "retentionRate": retention_rate, "dropoutCount": dropout_data["count"], "dropoutRate": dropout_data["rate"],
        "dropoutRisk": len(dropout_data["items"]), "resolved": dropout_data["resolved"]}
    context = ai_service.admissions_context()
    data["DATA_STATUS"] = {**context["status"], "completed_enrollments": completed}
    data["ENROLLMENT_HISTORY"] = [
        {"label": row["month"][5:7] + '/' + row["month"][:4], "value": row["value"], "color": colors[2]}
        for row in context["history"]]
    # Descriptive evidence per originating course, using dated completed enrollments.
    by_course = _rows("""SELECT c.name,COUNT(*) AS completed,SUM(q.reenrolled) AS reenrolled
        FROM (SELECT student_id,course_id,MAX(reenrolled) AS reenrolled FROM
            (SELECT e.student_id,cl.course_id,
                CASE WHEN EXISTS(SELECT 1 FROM class_enrollments n
                    WHERE n.student_id=e.student_id AND n.id<>e.id AND n.enrolled_date>e.left_date)
                    THEN 1 ELSE 0 END AS reenrolled
                FROM class_enrollments e JOIN classes cl ON cl.id=e.class_id
                WHERE e.status='COMPLETED' AND e.left_date IS NOT NULL) observed
            GROUP BY student_id,course_id) q
        JOIN courses c ON c.id=q.course_id GROUP BY c.id,c.name ORDER BY c.name""")
    data["REENROLL"] = [{"label": row["name"], "value": round(100*row["reenrolled"]/row["completed"], 1),
                        "color": colors[0]} for row in by_course]
    published = []
    seen_basis = set()
    RAW_OPERATIONAL_KEYS = {
        "expense", "horizon", "input_last_month", "is_scenario", "lower", "method",
        "period", "profit", "revenue", "upper", "gpa", "attendance", "reasons",
        "recommendation", "attendance_recent", "value",
    }
    for scope, tab, caption in (("COURSE", "khoa", "Khóa tiếp theo"), ("MONTH", "thang", "Tháng tiếp theo"), ("YEAR", "nam", "Năm tiếp theo")):
        run, points = _forecast_points(scope)
        enroll = [p for p in points if p["metric_code"] == "ENROLLMENT_COUNT"]
        if run and enroll:
            published.append(scope)
            confidence = [float(p["confidence_percent"]) for p in enroll if p["confidence_percent"] is not None]
            data["FORECASTS"].append({"tab": tab, "caption": caption, "value": f"{sum(p['predicted_value'] for p in enroll):g} học viên",
                "delta": "", "ai": run["model_name"], "conf": round(sum(confidence)/len(confidence)) if confidence else None, "accent": colors[0]})
        if scope == "COURSE":
            data["COURSE_FORECAST"] = [{"name": p["dimension"] or "—", "now": "—", "rate": "—", "fresh": "—", "pred": p["predicted_value"],
                "classes": "—", "trust": "Chưa xác thực" if p["confidence_percent"] is None else
                    "Cao" if p["confidence_percent"] >= 80 else "Trung bình"} for p in enroll]
            if run and run.get("input_summary_json"):
                try:
                    run_summary = json.loads(run["input_summary_json"])
                    if isinstance(run_summary, dict):
                        for k, v in run_summary.items():
                            ks = str(k)
                            if ks not in RAW_OPERATIONAL_KEYS and ks not in seen_basis and not isinstance(v, (dict, list)):
                                seen_basis.add(ks)
                                data["BASIS"].append({"t": ks, "d": str(v)})
                except ValueError:
                    pass
        key = "MONTHS" if scope == "MONTH" else "YEAR" if scope == "YEAR" else None
        if key:
            data[key] = [{"label": _fmt(p["period_start"]), "value": p["predicted_value"], "color": colors[2]} for p in enroll]
        for point in enroll:
            if point.get("student_id") is not None or not point["basis_json"]:
                continue
            basis = json.loads(point["basis_json"])
            if isinstance(basis, dict):
                for k, v in basis.items():
                    ks = str(k)
                    if ks not in RAW_OPERATIONAL_KEYS and ks not in seen_basis and not isinstance(v, (dict, list)):
                        seen_basis.add(ks)
                        data["BASIS"].append({"t": ks, "d": str(v)})
    data["DATA_STATUS"]["published_scopes"] = published
    from app.services import ai_bridge_service
    data = ai_bridge_service.enrich_admissions_overview(data)
    return _json(data)


def _add_months(base_date, months):
    total = (base_date.year * 12 + (base_date.month - 1)) + months
    return date(total // 12, (total % 12) + 1, 1)


def _parse_report_period(period_type, period, default_as_of):
    ptype = "quarter" if str(period_type or "").lower() == "quarter" else "month"
    raw = str(period or "").strip().upper()
    if ptype == "quarter":
        if len(raw) == 7 and raw[4:6] == "-Q" and raw[6] in "1234" and raw[:4].isdigit():
            yr, q = int(raw[:4]), int(raw[6])
        else:
            yr, q = default_as_of.year, ((default_as_of.month - 1) // 3) + 1
        start = date(yr, (q - 1) * 3 + 1, 1)
        end_excl = _add_months(start, 3)
        return "quarter", f"{yr}-Q{q}", f"Quý {q}/{yr}", start, end_excl
    if len(raw) == 7 and raw[4] == "-" and raw[:4].isdigit() and raw[5:7].isdigit() and 1 <= int(raw[5:7]) <= 12:
        yr, mo = int(raw[:4]), int(raw[5:7])
    else:
        yr, mo = default_as_of.year, default_as_of.month
    start = date(yr, mo, 1)
    end_excl = _add_months(start, 1)
    return "month", f"{yr:04d}-{mo:02d}", f"Tháng {mo:02d}/{yr:04d}", start, end_excl


def reports_summary(*, actor):
    """Unified executive report board data across 4 pillars, filterable by month or quarter."""
    as_of = report_as_of() or date.today()
    req_type = request.args.get("period_type") if has_request_context() else "month"
    req_period = request.args.get("period") if has_request_context() else None
    ptype, pkey, plabel, start_date, end_excl = _parse_report_period(req_type, req_period, as_of)

    # Available months & quarters from operational ledger + payments
    ym_rows = _rows("""
        SELECT DISTINCT ym FROM (
            SELECT CONVERT(varchar(7), txn_date, 120) AS ym FROM finance_transactions
            UNION
            SELECT CONVERT(varchar(7), paid_at, 120) AS ym FROM payments
        ) u WHERE ym IS NOT NULL ORDER BY ym DESC
    """)
    avail_months = [r["ym"] for r in ym_rows if len(str(r.get("ym") or "")) == 7]
    if as_of.strftime("%Y-%m") not in avail_months:
        avail_months.insert(0, as_of.strftime("%Y-%m"))
    avail_quarters = []
    for ym in avail_months:
        q_code = f"{ym[:4]}-Q{((int(ym[5:7]) - 1) // 3) + 1}"
        if q_code not in avail_quarters:
            avail_quarters.append(q_code)

    # 1. Academic & Attendance
    active_students = int(_scalar("SELECT COUNT(*) FROM students WHERE status='ACTIVE'") or 0)
    att = _one("""
        SELECT COUNT(*) AS total_records,
            SUM(CASE WHEN a.status='PRESENT' THEN 1 ELSE 0 END) AS present_cnt,
            SUM(CASE WHEN a.status='EXCUSED_ABSENCE' THEN 1 ELSE 0 END) AS excused_cnt,
            SUM(CASE WHEN a.status='UNEXCUSED_ABSENCE' THEN 1 ELSE 0 END) AS unexcused_cnt,
            COUNT(DISTINCT a.session_id) AS session_cnt
        FROM attendances a
        JOIN class_sessions cs ON cs.id=a.session_id
        WHERE cs.session_date>=:start AND cs.session_date<:end_excl
    """, {"start": start_date, "end_excl": end_excl}) or {}
    att_total = int(att.get("total_records") or 0)
    att_present = int(att.get("present_cnt") or 0)
    att_excused = int(att.get("excused_cnt") or 0)
    att_unexcused = int(att.get("unexcused_cnt") or 0)
    att_rate_pct = round((att_present / att_total) * 100.0, 1) if att_total > 0 else None

    group_rows = _rows("""
        SELECT g.code, g.name,
            COUNT(DISTINCT c.id) AS class_count,
            COALESCE(SUM(c.max_students), 0) AS capacity,
            COALESCE(SUM(enr.active_cnt), 0) AS student_count
        FROM course_groups g
        LEFT JOIN courses co ON co.group_id=g.id
        LEFT JOIN classes c ON c.course_id=co.id AND c.status IN ('PLANNED', 'ONGOING')
        OUTER APPLY (
            SELECT COUNT(*) AS active_cnt FROM class_enrollments ce
            JOIN students s ON s.id=ce.student_id
            WHERE ce.class_id=c.id AND ce.status='ACTIVE' AND s.status='ACTIVE'
        ) enr
        GROUP BY g.id, g.code, g.name, g.sort_order
        ORDER BY g.sort_order, g.id
    """)
    class_dist = []
    total_classes = 0
    total_capacity = 0
    for g in group_rows:
        cc = int(g["class_count"] or 0)
        sc = int(g["student_count"] or 0)
        cap = int(g["capacity"] or 0)
        total_classes += cc
        total_capacity += cap
        class_dist.append({
            "groupCode": g["code"],
            "groupName": g["name"],
            "classCount": cc,
            "studentCount": sc,
            "capacity": cap,
            "fillRatePct": round((sc / cap) * 100.0, 1) if cap > 0 else 0.0,
        })
    overall_fill_pct = round((active_students / total_capacity) * 100.0, 1) if total_capacity > 0 else 0.0

    # 2. Tuition & Receivables
    pay_period = _one("""
        SELECT
            COALESCE(SUM(CASE WHEN reconciliation_status='VERIFIED' THEN amount ELSE 0 END), 0) AS verified_vnd,
            COALESCE(SUM(CASE WHEN reconciliation_status='PENDING' THEN amount ELSE 0 END), 0) AS pending_vnd,
            COALESCE(SUM(amount), 0) AS total_vnd,
            COUNT(*) AS payment_count
        FROM payments
        WHERE paid_at>=:start AND paid_at<:end_excl
    """, {"start": start_date, "end_excl": end_excl}) or {}
    inv_snap = _one("""
        SELECT
            COALESCE(SUM(final_amount - paid_amount), 0) AS unpaid_debt,
            COUNT(DISTINCT CASE WHEN final_amount > paid_amount THEN student_id END) AS unpaid_students,
            COALESCE(SUM(CASE WHEN status NOT IN ('PAID','CANCELLED') AND due_date < :as_of THEN final_amount - paid_amount ELSE 0 END), 0) AS overdue_debt,
            COUNT(DISTINCT CASE WHEN status NOT IN ('PAID','CANCELLED') AND final_amount > paid_amount AND due_date < :as_of THEN student_id END) AS overdue_students,
            SUM(CASE WHEN status='PAID' THEN 1 ELSE 0 END) AS settled_invoices,
            COUNT(*) AS total_invoices
        FROM tuition_invoices WHERE status<>'CANCELLED'
    """, {"as_of": as_of}) or {}
    risk_rows = _rows("""
        SELECT a.id, s.student_code, s.full_name, a.detail, a.severity,
            COALESCE(b.outstanding_amount, 0) AS debt,
            (SELECT TOP 1 c.name FROM class_enrollments e JOIN classes c ON c.id=e.class_id
              WHERE e.student_id=s.id ORDER BY CASE WHEN e.status='ACTIVE' THEN 0 ELSE 1 END, e.id DESC) AS class_name
        FROM ai_alerts a
        JOIN students s ON s.id=a.student_id
        LEFT JOIN v_student_tuition_balance b ON b.student_id=s.id
        WHERE a.alert_type IN ('DEBT_RISK','TUITION_DATA_ANOMALY')
          AND a.source<>'SEED'
          AND a.status IN ('NEW','ACKNOWLEDGED')
          AND (a.alert_type<>'DEBT_RISK' OR COALESCE(b.outstanding_amount,0)>0)
        ORDER BY COALESCE(b.outstanding_amount,0) DESC, a.id DESC
    """)
    risk_preview = [
        {
            "code": r["student_code"],
            "name": r["full_name"],
            "className": r["class_name"] or "—",
            "debt": int(r["debt"] or 0),
            "overdueProbabilityPct": None,
            "riskLevel": (str(r.get("severity") or "").upper() or ("HIGH" if int(r["debt"] or 0) >= 1_000_000 else "MEDIUM")),
            "reason": r.get("detail") or "Đang quá hạn thanh toán học phí",
        }
        for r in risk_rows[:15]
    ]

    # 3. Finance Income & Expense
    fin_totals = _one("""
        SELECT
            COALESCE(SUM(CASE WHEN c.txn_type='INCOME' THEN t.amount ELSE 0 END), 0) AS income_vnd,
            COALESCE(SUM(CASE WHEN c.txn_type='EXPENSE' THEN t.amount ELSE 0 END), 0) AS expense_vnd,
            COUNT(*) AS txn_count
        FROM finance_transactions t
        JOIN finance_categories c ON c.id=t.category_id
        WHERE t.txn_date>=:start AND t.txn_date<:end_excl
    """, {"start": start_date, "end_excl": end_excl}) or {}
    inc_vnd = int(fin_totals.get("income_vnd") or 0)
    exp_vnd = int(fin_totals.get("expense_vnd") or 0)
    alert = _cashflow_alert(inc_vnd, exp_vnd, plabel)

    cat_rows = _rows("""
        SELECT c.name AS category, COALESCE(SUM(t.amount), 0) AS amount_vnd
        FROM finance_transactions t
        JOIN finance_categories c ON c.id=t.category_id
        WHERE c.txn_type='EXPENSE' AND t.txn_date>=:start AND t.txn_date<:end_excl
        GROUP BY c.name
        ORDER BY amount_vnd DESC
    """, {"start": start_date, "end_excl": end_excl})
    expense_breakdown = [
        {
            "category": r["category"],
            "amountVnd": int(r["amount_vnd"] or 0),
            "sharePct": round((int(r["amount_vnd"] or 0) / exp_vnd) * 100.0, 1) if exp_vnd > 0 else 0.0,
        }
        for r in cat_rows
    ]

    series_rows = _rows("""
        SELECT CONVERT(varchar(7), t.txn_date, 120) AS ym,
            COALESCE(SUM(CASE WHEN c.txn_type='INCOME' THEN t.amount ELSE 0 END), 0) AS income_vnd,
            COALESCE(SUM(CASE WHEN c.txn_type='EXPENSE' THEN t.amount ELSE 0 END), 0) AS expense_vnd
        FROM finance_transactions t
        JOIN finance_categories c ON c.id=t.category_id
        GROUP BY CONVERT(varchar(7), t.txn_date, 120)
        ORDER BY ym ASC
    """)
    monthly_series = []
    for r in series_rows:
        m_inc = int(r["income_vnd"] or 0)
        m_exp = int(r["expense_vnd"] or 0)
        monthly_series.append({
            "month": r["ym"],
            "incomeVnd": m_inc,
            "expenseVnd": m_exp,
            "netVnd": m_inc - m_exp,
            "ratioPct": round((m_exp / m_inc) * 100.0, 1) if m_inc > 0 else (100.0 if m_exp > 0 else 0.0),
        })

    # 4. Admissions & Retention (lightweight parallel AI snapshot + SQL fallback — avoids full 387-student scan)
    leads_snap = _one("SELECT COUNT(*) AS total, COALESCE(SUM(CASE WHEN status='ENROLLED' THEN 1 ELSE 0 END), 0) AS enrolled FROM admission_leads") or {}
    fallback_conv = (
        f"{round(100.0 * int(leads_snap['enrolled']) / int(leads_snap['total']), 1)}%"
        if int(leads_snap.get("total") or 0) > 0 else "—"
    )
    drop_base = dropout(actor=actor)
    from app.services import ai_bridge_service
    try:
        adm_snap = ai_bridge_service.get_reports_admissions_snapshot(
            existing_dropout_alerts=drop_base.get("items") or [],
            fallback_conversion_text=fallback_conv,
            fallback_retention_rate=None,
            fallback_dropout_rate=drop_base.get("rate"),
        )
    except Exception:
        adm_snap = {
            "conversionRateText": fallback_conv,
            "retentionRatePct": None,
            "dropoutRatePct": drop_base.get("rate"),
            "dropoutRiskCount": len(drop_base.get("items") or []),
            "forecastNextMonthNew": 0,
            "forecast3MonthsNew": 0,
            "forecastNextCourseTotal": 0,
            "forecastYearNew": 0,
            "sources": [],
            "dropoutRiskSample": [
                {"name": d.get("name"), "probPct": None, "level": d.get("level"), "why": d.get("why")}
                for d in (drop_base.get("items") or [])[:10]
            ],
        }

    return _json({
        "periodType": ptype,
        "period": pkey,
        "periodLabel": plabel,
        "startDate": start_date.isoformat(),
        "endDate": (end_excl - timedelta(days=1)).isoformat(),
        "availablePeriods": {"months": avail_months, "quarters": avail_quarters},
        "dataSource": source_status(),
        "dataAsOf": as_of,
        "academic": {
            "activeStudents": active_students,
            "totalClasses": total_classes,
            "totalCapacity": total_capacity,
            "fillRatePct": overall_fill_pct,
            "attendanceRatePct": att_rate_pct,
            "totalAttendanceRecords": att_total,
            "presentCount": att_present,
            "excusedCount": att_excused,
            "unexcusedCount": att_unexcused,
            "sessionCount": int(att.get("session_cnt") or 0),
            "classDistribution": class_dist,
        },
        "tuition": {
            "verifiedCollectedVnd": int(pay_period.get("verified_vnd") or 0),
            "pendingVerificationVnd": int(pay_period.get("pending_vnd") or 0),
            "totalCollectedVnd": int(pay_period.get("total_vnd") or 0),
            "paymentCount": int(pay_period.get("payment_count") or 0),
            "totalUnpaidDebtVnd": int(inv_snap.get("unpaid_debt") or 0),
            "unpaidStudents": int(inv_snap.get("unpaid_students") or 0),
            "overdueDebtVnd": int(inv_snap.get("overdue_debt") or 0),
            "overdueStudents": int(inv_snap.get("overdue_students") or 0),
            "settledInvoices": int(inv_snap.get("settled_invoices") or 0),
            "totalInvoices": int(inv_snap.get("total_invoices") or 0),
            "riskCount": len(risk_rows),
            "riskStudents": risk_preview,
        },
        "finance": {
            "incomeVnd": inc_vnd,
            "expenseVnd": exp_vnd,
            "netVnd": inc_vnd - exp_vnd,
            "expenseRatioPct": alert["ratioPct"],
            "transactionCount": int(fin_totals.get("txn_count") or 0),
            "cashflowAlert": alert,
            "expenseBreakdown": expense_breakdown,
            "monthlySeries": monthly_series,
        },
        "admissions": adm_snap,
    })
