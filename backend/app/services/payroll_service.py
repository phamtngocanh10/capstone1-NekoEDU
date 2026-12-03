"""Individual confirmed work, monthly salary snapshots and actual disbursement.

A completed class is a planning fact, never proof that both assigned people
worked. Reads derive pending shifts without inserting attendance or payroll.
"""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import re

from sqlalchemy import text

from app.common.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from app.extensions import db
from app.services.operations_service import _audit, _json, _ledger_insert, _one, _rows, _scalar, _transaction
from app.services import payroll_policy_service as salary_policy

LOCAL = timezone(timedelta(hours=7))
FINAL = ('APPROVED', 'PAID')
WORKED = ('PRESENT', 'LATE', 'SUBSTITUTE')


def _now():
    return datetime.now(LOCAL)


def _month(value):
    value = value or _now().strftime('%Y-%m')
    if not re.fullmatch(r'\d{4}-\d{2}', value):
        raise AppError('Kỳ lương phải có dạng YYYY-MM')
    try:
        period = datetime.strptime(value, '%Y-%m').date()
    except ValueError as exc:
        raise AppError('Kỳ lương không hợp lệ') from exc
    if period.year < 2000 or period.year > 2100:
        raise AppError('Kỳ lương phải nằm trong khoảng năm 2000 đến 2100')
    return period


def _lock(month, staff_id):
    result = _scalar('''DECLARE @result int;
        EXEC @result=sp_getapplock @Resource=:key,@LockMode='Exclusive',
            @LockOwner='Transaction',@LockTimeout=10000;
        SELECT @result;''', {'key': f'payroll:{month:%Y-%m}:{staff_id}'})
    if result < 0:
        raise ConflictError('Bảng công đang được cập nhật. Vui lòng thử lại.')


STAFF_SQL = '''SELECT s.id,s.staff_code,s.position,s.hourly_rate AS profile_rate,u.full_name,
    p.id AS payroll_id,p.status,p.calculation_basis,p.teaching_hours,p.hourly_rate AS saved_rate,
    p.payable_minutes,p.session_count AS saved_session_count,p.bonus AS saved_bonus,p.deduction AS saved_deduction,
    p.total_amount,p.adjustment_reason AS saved_reason,p.approved_at,p.paid_at,p.payment_method,p.payment_reference,
    p.pay_model,p.base_salary AS saved_base_salary,p.extra_minutes AS saved_extra_minutes,p.salary_policy_snapshot_json,
    st.staff_id AS settings_staff_id,st.hourly_rate AS setting_rate,st.bonus AS setting_bonus,
    st.deduction AS setting_deduction,st.adjustment_reason AS setting_reason,st.salary_policy_json AS monthly_salary_policy_json,
    sp.staff_id AS policy_staff_id,sp.base_salary AS policy_base_salary,sp.included_class_count AS policy_included_classes,
    sp.extra_hourly_rate AS policy_extra_rate,sp.extra_rate_confirmed AS policy_extra_rate_confirmed,
    sp.default_from_start AS policy_default_from_start,sp.effective_from AS policy_effective_from
    FROM staff_profiles s JOIN users u ON u.id=s.user_id
    LEFT JOIN staff_payrolls p ON p.staff_id=s.id AND p.payroll_month=:month
    LEFT JOIN staff_payroll_settings st ON st.staff_id=s.id AND st.payroll_month=:month
    LEFT JOIN staff_salary_policies sp ON sp.staff_id=s.id
    WHERE s.position IN ('LECTURER','TEACHING_ASSISTANT')'''

RELEVANT_STAFF = ''' AND (s.status='ACTIVE' OR p.id IS NOT NULL OR st.staff_id IS NOT NULL
    OR EXISTS(SELECT 1 FROM class_sessions assigned WHERE assigned.session_date>=:month
        AND assigned.session_date<DATEADD(month,1,:month) AND (assigned.lecturer_id=s.id OR assigned.assistant_id=s.id))
    OR EXISTS(SELECT 1 FROM staff_work_logs worked JOIN class_sessions past ON past.id=worked.session_id
        WHERE worked.staff_id=s.id AND past.session_date>=:month AND past.session_date<DATEADD(month,1,:month))
    OR EXISTS(SELECT 1 FROM foreign_session_segments segment JOIN class_sessions foreign_session ON foreign_session.id=segment.session_id
        WHERE segment.staff_id=s.id AND segment.status='PLANNED' AND foreign_session.session_date>=:month
            AND foreign_session.session_date<DATEADD(month,1,:month)))'''


def _staff(month, staff_id):
    row = _one(STAFF_SQL+' AND s.id=:staff', {'month': month, 'staff': staff_id})
    if row is None:
        raise NotFoundError('Không tìm thấy giảng viên hoặc trợ giảng')
    return dict(row)


def _sessions(month, staff_id):
    return _rows('''SELECT q.id,q.session_date,COALESCE(f.start_time,q.start_time) AS start_time,
        COALESCE(f.end_time,q.end_time) AS end_time,q.status AS session_status,
        q.lecturer_id,q.assistant_id,q.class_id,c.name AS class_name,
        CASE WHEN q.lecturer_id=:staff OR q.assistant_id=:staff OR f.id IS NOT NULL THEN 1 ELSE 0 END AS is_assigned,
        f.id AS foreign_segment_id,
        w.id AS work_id,w.work_status,w.actual_start,w.actual_end,w.actual_minutes,w.reason,w.approved_at,
        u.full_name AS approver_name
        FROM class_sessions q JOIN classes c ON c.id=q.class_id
        LEFT JOIN foreign_session_segments f ON f.session_id=q.id AND f.staff_id=:staff AND f.status='PLANNED'
        LEFT JOIN staff_work_logs w ON w.session_id=q.id AND w.staff_id=:staff
        LEFT JOIN users u ON u.id=w.approved_by
        WHERE q.session_date>=:month AND q.session_date<DATEADD(month,1,:month)
            AND (q.lecturer_id=:staff OR q.assistant_id=:staff OR f.id IS NOT NULL OR w.id IS NOT NULL)
        ORDER BY q.session_date,q.start_time,q.id''', {'month': month, 'staff': staff_id})


def _ended(row, now):
    # Explicit completion also supports finishing/approving the current shift.
    return (row['session_date'] < now.date() or
        (row['session_date'] == now.date() and
            (row['end_time'] <= now.time().replace(tzinfo=None) or row['session_status'] == 'COMPLETED')))


def _clock(value):
    return value.strftime('%H:%M') if value is not None else None


def _minutes(start, end):
    return (end.hour*60+end.minute)-(start.hour*60+start.minute)


def _shape_session(row, staff_id, now, locked=False):
    assigned = bool(row.get('is_assigned', staff_id in (row['lecturer_id'], row['assistant_id'])))
    ended = _ended(row, now)
    return {'id': row['id'], 'date': row['session_date'], 'classId': row['class_id'],
        'className': row['class_name'], 'plannedStart': _clock(row['start_time']),
        'plannedEnd': _clock(row['end_time']), 'plannedMinutes': _minutes(row['start_time'], row['end_time']),
        'sessionStatus': row['session_status'], 'isAssigned': assigned, 'workStatus': row['work_status'],
        'actualStart': _clock(row['actual_start']), 'actualEnd': _clock(row['actual_end']),
        'actualMinutes': int(row['actual_minutes']) if row['actual_minutes'] is not None else None,
        'reason': row['reason'] or '', 'approvedAt': row['approved_at'], 'approverName': row['approver_name'],
        'needsConfirmation': assigned and ended and row['session_status'] != 'CANCELLED' and row['work_id'] is None,
        'canConfirm': ended and not locked, 'foreignSegment': bool(row.get('foreign_segment_id'))}


def _summary_row(staff, sessions, now, period):
    locked = staff['status'] in FINAL
    legacy = staff['calculation_basis'] == 'SESSION'
    minutes = sum(int(r['actual_minutes'] or 0) for r in sessions)
    planned = sum(_minutes(r['start_time'], r['end_time']) for r in sessions
        if r.get('is_assigned') and r['session_status'] != 'CANCELLED')
    pending = sum(bool(r.get('is_assigned')) and _ended(r, now)
        and r['session_status'] != 'CANCELLED' and r['work_id'] is None for r in sessions)
    future = sum(bool(r.get('is_assigned')) and not _ended(r, now)
        and r['session_status'] != 'CANCELLED' for r in sessions)
    # A final or imported per-session payroll is an immutable existing snapshot.
    rate = (staff['saved_rate'] if locked or legacy else staff['setting_rate'] if staff['settings_staff_id'] is not None
        else staff['saved_rate'] if staff['payroll_id'] is not None else staff['profile_rate'])
    bonus = (staff['saved_bonus'] if locked or legacy else staff['setting_bonus'] if staff['settings_staff_id'] is not None
        else staff['saved_bonus']) or 0
    deduction = (staff['saved_deduction'] if locked or legacy else staff['setting_deduction'] if staff['settings_staff_id'] is not None
        else staff['saved_deduction']) or 0
    reason = (staff['saved_reason'] if locked or legacy else staff['setting_reason'] if staff['settings_staff_id'] is not None
        else staff['saved_reason']) or ''
    exact = Decimal(minutes)*Decimal(rate)/Decimal(60) if rate is not None else None
    pay = staff['total_amount'] if locked or legacy else (exact+Decimal(bonus)-Decimal(deduction)).quantize(Decimal(1), rounding=ROUND_HALF_UP) if exact is not None else None
    hours = staff['teaching_hours'] if locked or legacy else (Decimal(minutes)/60).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    approved_minutes = staff['payable_minutes'] if locked or legacy else minutes
    item = {'id': staff['id'], 'staffCode': staff['staff_code'], 'name': staff['full_name'],
        'role': 'assistant' if staff['position'] == 'TEACHING_ASSISTANT' else 'lecturer',
        'status': staff['status'] or 'DRAFT', 'basis': staff['calculation_basis'] or 'HOUR',
        'plannedHours': (Decimal(planned)/60).quantize(Decimal('.01'), rounding=ROUND_HALF_UP),
        'monthHours': hours, 'approvedMinutes': approved_minutes, 'pendingCount': pending, 'futureCount': future,
        'sessionCount': staff['saved_session_count'] if locked or legacy else sum(bool(r['actual_minutes']) for r in sessions),
        'rate': rate, 'pay': pay, 'bonus': bonus, 'deduction': deduction, 'locked': locked, 'legacy': legacy,
        'adjustmentReason': reason, 'payrollId': staff['payroll_id'], 'paymentMethod': staff['payment_method'],
        'paymentReference': staff['payment_reference'], 'paidAt': staff['paid_at'],
        'canApprove': not locked and not legacy and not pending and not future and rate is not None
            and pay is not None and pay >= 0 and any(r['work_id'] is not None for r in sessions),
        'canPay': staff['status'] == 'APPROVED' and staff['total_amount'] > 0 and not legacy}
    return salary_policy.apply(staff, sessions, item, period)[0]


def summary(month=None, *, actor):
    period, now = _month(month), _now()
    rows = _rows(STAFF_SQL+RELEVANT_STAFF+' ORDER BY u.full_name,s.id', {'month': period})
    items = [_summary_row(row, _sessions(period, row['id']), now, period) for row in rows]
    relevant = [r for r in items if r['plannedHours'] or r['payrollId'] or r['approvedMinutes']]
    return _json({'month': period.strftime('%Y-%m'), 'today': now.date(), 'items': items,
        'totalPay': sum(r['pay'] or 0 for r in items), 'pendingCount': sum(r['pendingCount'] for r in items),
        'closed': bool(relevant) and all(r['locked'] for r in relevant)})


def detail(month, staff_id, *, actor, substitutes=True):
    period, now = _month(month), _now()
    staff = _staff(period, staff_id)
    sessions = _sessions(period, staff_id)
    payroll = _summary_row(staff, sessions, now, period)
    assigned_classes = salary_policy.apply(staff, sessions, payroll, period)[1]
    choices = []
    if substitutes and not payroll['locked'] and not payroll['legacy']:
        candidates = _rows('''SELECT q.id,q.session_date,q.start_time,q.end_time,q.status AS session_status,
            q.lecturer_id,q.assistant_id,q.class_id,c.name AS class_name,
            CAST(NULL AS BIGINT) AS work_id,CAST(NULL AS NVARCHAR(12)) AS work_status,
            CAST(NULL AS TIME) AS actual_start,CAST(NULL AS TIME) AS actual_end,
            CAST(NULL AS SMALLINT) AS actual_minutes,CAST(NULL AS NVARCHAR(500)) AS reason,
            CAST(NULL AS DATETIMEOFFSET) AS approved_at,CAST(NULL AS NVARCHAR(150)) AS approver_name
            FROM class_sessions q JOIN classes c ON c.id=q.class_id
            WHERE q.session_date>=:month AND q.session_date<DATEADD(month,1,:month)
                AND q.lecturer_id<>:staff AND (q.assistant_id IS NULL OR q.assistant_id<>:staff)
                AND q.status<>'CANCELLED'
                AND NOT EXISTS(SELECT 1 FROM staff_work_logs w WHERE w.session_id=q.id AND w.staff_id=:staff)
                AND NOT EXISTS(SELECT 1 FROM foreign_session_segments own_segment
                    WHERE own_segment.session_id=q.id AND own_segment.staff_id=:staff AND own_segment.status='PLANNED')
            ORDER BY q.session_date,q.start_time,q.id''', {'month': period, 'staff': staff_id})
        choices = [_shape_session(r, staff_id, now) for r in candidates if _ended(r, now)]
    return _json({'month': period.strftime('%Y-%m'), 'today': now.date(),
        'staff': {'id': staff_id, 'staffCode': staff['staff_code'], 'name': staff['full_name'], 'role': payroll['role']},
        'payroll': payroll, 'sessions': [_shape_session(r, staff_id, now, payroll['locked'] or payroll['legacy']) for r in sessions],
        'substituteSessions': choices, 'assignedClasses': assigned_classes})


def personal(month=None, *, actor):
    staff = _one('SELECT id FROM staff_profiles WHERE user_id=:user', {'user': actor.id})
    if not staff:
        raise ForbiddenError('Tài khoản chưa có hồ sơ nhân sự')
    result = detail(month, staff['id'], actor=actor, substitutes=False)
    for row in result['sessions']:
        row['canConfirm'] = False
    return result


def _editable(staff):
    if staff['status'] in FINAL:
        raise ConflictError('Bảng lương đã chốt. Không thể thay đổi bảng công hoặc số tiền của kỳ này.')
    if staff['calculation_basis'] == 'SESSION':
        raise ConflictError('Kỳ này đã có bảng lương theo buổi. Cần đối soát riêng trước khi chuyển cách tính.')


@_transaction
def save_settings(month, staff_id, payload, *, actor, ip_address):
    period = _month(month)
    _lock(period, staff_id)
    staff = _staff(period, staff_id)
    _editable(staff)
    reason = payload['reason'].strip()
    policy = salary_policy.snapshot(staff)
    policy_json = staff['monthly_salary_policy_json']
    if payload.get('salaryPolicy') is not None:
        if policy is None:
            raise AppError('Nhân sự này áp dụng lương theo giờ; chưa có quy định lương cơ bản để điều chỉnh.')
        policy_json = json.dumps(salary_policy.normalize(payload['salaryPolicy']), ensure_ascii=False)
    if (payload['bonus'] or payload['deduction'] or (policy is None and payload['rate'] != staff['profile_rate'])) and not reason:
        raise AppError('Vui lòng ghi lý do áp dụng mức lương hoặc khoản điều chỉnh của kỳ này.')
    params = {'staff': staff_id, 'month': period, 'rate': payload['rate'], 'bonus': payload['bonus'],
        'deduction': payload['deduction'], 'reason': reason, 'actor': actor.id, 'policy':policy_json}
    db.session.execute(text('''UPDATE staff_payroll_settings SET hourly_rate=:rate,bonus=:bonus,
        deduction=:deduction,adjustment_reason=:reason,salary_policy_json=:policy,updated_by=:actor,updated_at=SYSDATETIMEOFFSET()
        WHERE staff_id=:staff AND payroll_month=:month;
        IF @@ROWCOUNT=0 INSERT INTO staff_payroll_settings
        (staff_id,payroll_month,hourly_rate,bonus,deduction,adjustment_reason,salary_policy_json,updated_by)
        VALUES(:staff,:month,:rate,:bonus,:deduction,:reason,:policy,:actor);'''), params)
    _audit('staff_payroll_settings', staff_id, params, actor, ip_address, update=staff['settings_staff_id'] is not None)
    return detail(month, staff_id, actor=actor)


def _parse_clock(value):
    try:
        parsed = datetime.strptime(value, '%H:%M').time()
    except (ValueError, TypeError) as exc:
        raise AppError('Giờ thực tế phải có dạng HH:MM hợp lệ.') from exc
    return parsed


@_transaction
def save_work(month, staff_id, session_id, payload, *, actor, ip_address):
    period, now = _month(month), _now()
    _lock(period, staff_id)
    staff = _staff(period, staff_id)
    _editable(staff)
    session = _one('''SELECT id,session_date,start_time,end_time,status AS session_status,lecturer_id,assistant_id
        FROM class_sessions WITH(UPDLOCK,HOLDLOCK) WHERE id=:id''', {'id': session_id})
    if session is None or session['session_date'].replace(day=1) != period:
        raise NotFoundError('Không tìm thấy buổi học trong kỳ được chọn.')
    segment = _one('''SELECT id,start_time,end_time FROM foreign_session_segments WITH(UPDLOCK,HOLDLOCK)
        WHERE session_id=:session AND staff_id=:staff AND status='PLANNED' ''',{'session':session_id,'staff':staff_id})
    if segment:
        session = {**dict(session),'start_time':segment['start_time'],'end_time':segment['end_time']}
    if not _ended(session, now):
        raise ConflictError('Chỉ xác nhận công khi buổi học đã kết thúc.')
    assigned = staff_id in (session['lecturer_id'], session['assistant_id']) or segment is not None
    status, reason = payload['status'], payload['reason'].strip()
    if not assigned and status != 'SUBSTITUTE':
        raise AppError('Nhân sự không được phân công buổi này. Chọn dạy thay và ghi rõ lý do nếu thực tế có làm việc.')
    if assigned and status == 'SUBSTITUTE':
        raise AppError('Nhân sự đã được phân công buổi này; hãy chọn trạng thái đi làm phù hợp.')
    if status != 'PRESENT' and not reason:
        raise AppError('Vui lòng ghi lý do đi trễ, nghỉ, dạy thay hoặc hủy buổi.')
    if session['session_status'] == 'CANCELLED' and status != 'CANCELLED':
        raise ConflictError('Buổi học đã hủy chỉ được ghi nhận hủy công, không tính giờ làm việc.')
    start = end = None
    minutes = 0
    if status in WORKED:
        start, end = _parse_clock(payload['actualStart']), _parse_clock(payload['actualEnd'])
        minutes = _minutes(start, end)
        if minutes <= 0:
            raise AppError('Giờ kết thúc thực tế phải sau giờ bắt đầu trong cùng ngày.')
        if status == 'PRESENT' and (start != session['start_time'] or end != session['end_time']) and not reason:
            raise AppError('Giờ thực tế khác lịch dự kiến; vui lòng ghi lý do điều chỉnh.')
        conflict = _one('''SELECT TOP 1 w.id FROM staff_work_logs w JOIN class_sessions q ON q.id=w.session_id
            WHERE w.staff_id=:staff AND q.session_date=:date AND q.id<>:session AND w.actual_minutes>0
                AND w.actual_start<:finish AND w.actual_end>:start''',
            {'staff': staff_id, 'date': session['session_date'], 'session': session_id, 'start': start, 'finish': end})
        if conflict:
            raise ConflictError('Khoảng giờ này trùng với buổi làm việc khác đã xác nhận của nhân sự.')
        replacement_conflict = _one('''SELECT TOP 1 w.id FROM staff_work_logs w
            JOIN staff_profiles other_staff ON other_staff.id=w.staff_id
            LEFT JOIN foreign_session_segments other_segment ON other_segment.session_id=w.session_id
                AND other_segment.staff_id=w.staff_id AND other_segment.status='PLANNED'
            WHERE w.session_id=:session AND w.staff_id<>:staff AND other_staff.position=:position
                AND ((:foreign=1 AND other_segment.id IS NOT NULL) OR (:foreign=0 AND other_segment.id IS NULL))
                AND w.actual_minutes>0 AND w.actual_start<:finish AND w.actual_end>:start''',
            {'session': session_id, 'staff': staff_id, 'position': staff['position'], 'start': start, 'finish': end,
                'foreign':1 if segment else 0})
        if replacement_conflict:
            raise ConflictError('Buổi này đã xác nhận người cùng vai trò làm việc trong khoảng giờ đã chọn. Cần đối soát giờ dạy thay.')
    elif payload['actualStart'] is not None or payload['actualEnd'] is not None:
        raise AppError('Buổi nghỉ hoặc hủy không được ghi giờ làm việc.')
    previous = _one('SELECT id FROM staff_work_logs WHERE staff_id=:staff AND session_id=:session',
        {'staff': staff_id, 'session': session_id})
    params = {'staff': staff_id, 'session': session_id, 'status': status, 'start': start, 'finish': end,
        'minutes': minutes, 'reason': reason, 'actor': actor.id}
    if previous:
        work_id = previous['id']
        params['id'] = work_id
        db.session.execute(text('''UPDATE staff_work_logs SET work_status=:status,actual_start=:start,actual_end=:finish,
            actual_minutes=:minutes,reason=:reason,approved_by=:actor,approved_at=SYSDATETIMEOFFSET() WHERE id=:id'''), params)
    else:
        work_id = _scalar('''INSERT INTO staff_work_logs(staff_id,session_id,work_status,actual_start,actual_end,
            actual_minutes,reason,approved_by) OUTPUT INSERTED.id
            VALUES(:staff,:session,:status,:start,:finish,:minutes,:reason,:actor)''', params)
    _audit('staff_work_logs', work_id, params, actor, ip_address, update=bool(previous))
    return detail(month, staff_id, actor=actor)


def _approve(period, staff_id, *, actor, ip_address):
    _lock(period, staff_id)
    staff = _staff(period, staff_id)
    if staff['status'] in FINAL:
        return False
    _editable(staff)
    sessions = _sessions(period, staff_id)
    item = _summary_row(staff, sessions, _now(), period)
    if period > _now().date().replace(day=1) or item['futureCount']:
        raise ConflictError(f"{staff['full_name']} còn lịch làm việc chưa kết thúc trong kỳ này.")
    if item['pendingCount']:
        raise ConflictError(f"{staff['full_name']} còn {item['pendingCount']} buổi chưa xác nhận công.")
    if not any(r['work_id'] is not None for r in sessions):
        raise ConflictError(f"{staff['full_name']} chưa có bảng công được xác nhận trong kỳ này.")
    if item.get('policyIssues'):
        raise ConflictError(' '.join(item['policyIssues']))
    if item['rate'] is None and item['payModel'] == 'HOUR':
        raise ConflictError(f"Chưa cấu hình mức lương giờ cho {staff['full_name']}.")
    if item['pay'] < 0:
        raise ConflictError('Tổng lương sau điều chỉnh không được âm.')
    if (item['bonus'] or item['deduction']) and not item['adjustmentReason'].strip():
        raise ConflictError('Cần ghi lý do cho khoản thưởng hoặc khấu trừ trước khi chốt lương.')
    params = {'staff': staff_id, 'month': period, 'sessions': item['sessionCount'],
        'minutes': item['approvedMinutes'], 'hours': item['monthHours'], 'rate': item['rate'] if item['rate'] is not None else 0,
        'bonus': item['bonus'], 'deduction': item['deduction'], 'reason': item['adjustmentReason'],
        'total': item['pay'], 'actor': actor.id,'model':item['payModel'],
        'base':item['baseSalary'] if item['payModel']=='BASE_PLUS_EXTRA' else None,
        'extra':item['extraMinutes'] if item['payModel']=='BASE_PLUS_EXTRA' else None,
        'policy':json.dumps(salary_policy.snapshot(staff),ensure_ascii=False) if item['payModel']=='BASE_PLUS_EXTRA' else None}
    if staff['payroll_id']:
        payroll_id = staff['payroll_id']
        params['id'] = payroll_id
        db.session.execute(text('''UPDATE staff_payrolls SET session_count=:sessions,rate_per_session=0,
            teaching_hours=:hours,payable_minutes=:minutes,hourly_rate=:rate,bonus=:bonus,deduction=:deduction,
            total_amount=:total,adjustment_reason=:reason,status='APPROVED',calculation_basis='HOUR',
            pay_model=:model,base_salary=:base,extra_minutes=:extra,salary_policy_snapshot_json=:policy,
            approved_by=:actor,approved_at=SYSDATETIMEOFFSET() WHERE id=:id AND status='DRAFT' '''), params)
    else:
        payroll_id = _scalar('''INSERT INTO staff_payrolls(staff_id,payroll_month,session_count,rate_per_session,
            teaching_hours,payable_minutes,hourly_rate,bonus,deduction,total_amount,adjustment_reason,status,
            calculation_basis,approved_by,approved_at,pay_model,base_salary,extra_minutes,salary_policy_snapshot_json) OUTPUT INSERTED.id
            VALUES(:staff,:month,:sessions,0,:hours,:minutes,:rate,:bonus,:deduction,:total,:reason,
                'APPROVED','HOUR',:actor,SYSDATETIMEOFFSET(),:model,:base,:extra,:policy)''', params)
    _audit('staff_payrolls', payroll_id, params, actor, ip_address, update=bool(staff['payroll_id']))
    return True


@_transaction
def approve(month, staff_id, *, actor, ip_address):
    _approve(_month(month), staff_id, actor=actor, ip_address=ip_address)
    return detail(month, staff_id, actor=actor)


@_transaction
def close_month(month, *, actor, ip_address):
    period = _month(month)
    staff_rows = _rows(STAFF_SQL+RELEVANT_STAFF+' ORDER BY s.id', {'month': period})
    count = 0
    for row in staff_rows:
        sessions = _sessions(period, row['id'])
        if not sessions and row['payroll_id'] is None:
            continue
        # A canceled-only month with no work has nothing to pay or freeze.
        if not row['payroll_id'] and not any(r['session_status'] != 'CANCELLED' or r['work_id'] is not None for r in sessions):
            continue
        count += int(_approve(period, row['id'], actor=actor, ip_address=ip_address))
    return {'month': month, 'approved': count}


@_transaction
def pay(month, staff_id, payload, *, actor, ip_address):
    period = _month(month)
    _lock(period, staff_id)
    staff = _staff(period, staff_id)
    if staff['calculation_basis'] == 'SESSION':
        raise ConflictError('Bảng lương theo buổi cần đối soát riêng, không được tự chuyển sang lương giờ.')
    if payload['date'] > _now().date():
        raise AppError('Ngày chi lương không được ở tương lai.')
    if payload['date'] < period:
        raise AppError('Ngày chi lương không được trước kỳ lương.')
    reference = payload['reference'].strip()
    if payload['method'] == 'BANK_TRANSFER' and not reference:
        raise AppError('Vui lòng nhập mã giao dịch chuyển khoản để đối soát khoản chi.')
    code = 'PL'+hashlib.sha256(payload['request_id'].encode()).hexdigest()[:16].upper()
    previous = _one('SELECT id,payroll_id,txn_date,amount FROM finance_transactions WHERE txn_code=:code', {'code': code})
    if previous:
        if (previous['payroll_id'] != staff['payroll_id'] or previous['txn_date'] != payload['date']
            or staff['payment_method'] != payload['method'] or (staff['payment_reference'] or '') != reference):
            raise ConflictError('Yêu cầu chi lương này đã được dùng với dữ liệu khác.')
        return detail(month, staff_id, actor=actor)
    if staff['status'] != 'APPROVED':
        raise ConflictError('Chỉ ghi nhận chi tiền cho bảng lương đã chốt và chưa chi.')
    if staff['total_amount'] <= 0:
        raise ConflictError('Bảng lương không có số tiền cần chi.')
    # Two staff may receive their first disbursement concurrently. Serialize
    # reference-category creation independently from their own payroll locks.
    _lock(date(2000,1,1), 0)
    category = _one("SELECT id,txn_type FROM finance_categories WHERE code='PAYROLL'")
    if category and category['txn_type'] != 'EXPENSE':
        raise ConflictError('Danh mục PAYROLL phải là khoản chi. Vui lòng kiểm tra cấu hình thu chi.')
    if category is None:
        category_id = _scalar('''INSERT INTO finance_categories(code,name,txn_type)
            OUTPUT INSERTED.id VALUES('PAYROLL',N'Chi lương nhân sự','EXPENSE')''')
    else:
        category_id = category['id']
    txn_id = _ledger_insert(category_id, staff['total_amount'], payload['date'],
        f"Chi lương {period:%m/%Y} · {staff['full_name']}", actor, payroll_id=staff['payroll_id'], txn_code=code)
    paid_at = datetime.combine(payload['date'], time(12), tzinfo=LOCAL)
    db.session.execute(text('''UPDATE staff_payrolls SET status='PAID',paid_at=:paid,paid_by=:actor,
        payment_method=:method,payment_reference=:reference WHERE id=:id AND status='APPROVED' '''),
        {'id': staff['payroll_id'], 'paid': paid_at.isoformat(), 'actor': actor.id,
         'method': payload['method'], 'reference': reference})
    _audit('staff_payrolls', staff['payroll_id'], {'status': 'PAID', 'transactionId': txn_id,
        'date': payload['date'], 'method': payload['method'], 'reference': reference}, actor, ip_address, update=True)
    return detail(month, staff_id, actor=actor)
