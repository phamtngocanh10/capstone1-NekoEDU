"""Read-only AI inputs, portable inference and atomic, reviewable AI output publication.

This module never changes invoices, payments, grades or student/enrollment status.
Experimental classifier scores are not presented as calibrated probabilities.
"""
from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys

from app.common.errors import AppError
from app.services.operations_service import _audit, _json, _one, _rows, _scalar, _transaction
from app.services.data_context import actual_import, monthly_actuals, report_as_of, source_status


def _month(value):
    if isinstance(value, str):
        return date.fromisoformat(value[:7] + '-01')
    return value.replace(day=1)


def _add_months(value, count):
    value = _month(value)
    number = value.year * 12 + value.month - 1 + count
    return date(number // 12, number % 12 + 1, 1)


def _number(value):
    return float(value or 0)


def _dump(value):
    return json.dumps(_json(value), ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _runtime():
    default_root = Path(__file__).resolve().parents[3] / 'ai'
    root = Path(os.getenv('NEKO_AI_DIR', str(default_root))).resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        module = importlib.import_module('neko_ai.runtime')
        bundle = module.load_active_bundle(root)
    except (OSError, ValueError, ImportError, KeyError) as exc:
        raise AppError('Chưa có bộ mô hình AI hợp lệ. Hãy huấn luyện hoặc kiểm tra NEKO_AI_DIR.', 503) from exc
    return module, bundle


def _monthly(rows, key):
    """Only actual recorded periods; missing months are not manufactured as zeros."""
    result = []
    for row in rows:
        result.append({'month': _month(row['month']).strftime('%Y-%m'), 'value': _number(row[key])})
    return result


def export_snapshot(as_of=None):
    """Business-event-date snapshot. All queries are SELECTs, with no PII exported."""
    imported = actual_import()
    as_of = as_of or report_as_of()
    if isinstance(as_of, str):
        try:
            as_of = date.fromisoformat(as_of)
        except ValueError as exc:
            raise AppError('Ngày chốt dữ liệu không hợp lệ.', 422) from exc
    if as_of > date.today():
        raise AppError('Không được dùng ngày chốt trong tương lai.', 422)
    if imported and as_of > imported['data_as_of']:
        raise AppError('File hiện tại chỉ đầy đủ đến ngày chốt ' + imported['data_as_of'].strftime('%d/%m/%Y') + '.', 422)
    cutoff = _month(as_of)
    if imported and as_of.day == monthrange(as_of.year, as_of.month)[1]:
        cutoff = _add_months(cutoff, 1)
    params = {'as_of': as_of, 'cutoff': cutoff, 'next_day': as_of + timedelta(days=1)}
    enroll = _rows("""SELECT DATEFROMPARTS(YEAR(e.enrolled_date),MONTH(e.enrolled_date),1) AS month,
        COUNT_BIG(*) AS count FROM class_enrollments e JOIN students s ON s.id=e.student_id
        JOIN classes c ON c.id=e.class_id WHERE e.enrolled_date<:cutoff
        AND s.student_code NOT LIKE 'DEMO-%' AND c.class_code NOT LIKE 'DEMO-%'
        GROUP BY YEAR(e.enrolled_date),MONTH(e.enrolled_date) ORDER BY month""", params)
    finance = _rows("""SELECT DATEFROMPARTS(YEAR(t.txn_date),MONTH(t.txn_date),1) AS month,
        SUM(CASE WHEN c.txn_type='INCOME' THEN t.amount ELSE 0 END) AS revenue,
        SUM(CASE WHEN c.txn_type='EXPENSE' THEN t.amount ELSE 0 END) AS expenses
        FROM finance_transactions t JOIN finance_categories c ON c.id=t.category_id
        WHERE t.txn_date<:cutoff GROUP BY YEAR(t.txn_date),MONTH(t.txn_date) ORDER BY month""", params)
    if imported:
        finance = [r for r in monthly_actuals(imported) if r['month'] < cutoff]
    courses = _rows("""SELECT c.id,c.group_id,c.name,
        COALESCE(SUM(CASE WHEN x.status IN ('PLANNED','ONGOING') AND x.end_date>=:as_of
        THEN x.max_students ELSE 0 END),0) AS capacity,
        (SELECT COUNT(*) FROM class_enrollments e JOIN classes cl ON cl.id=e.class_id
          WHERE cl.course_id=c.id AND e.enrolled_date>=DATEADD(month,-6,:cutoff)
          AND e.enrolled_date<:cutoff AND cl.class_code NOT LIKE 'DEMO-%') AS recent_enrollments
        FROM courses c LEFT JOIN classes x ON x.course_id=c.id
        WHERE c.course_code NOT LIKE 'DEMO-%' GROUP BY c.id,c.group_id,c.name""", params)
    # Payment balances are reconstructed at as_of, not from today's paid_amount.
    students = _rows("""SELECT s.id AS student_id,s.student_code,s.enrolled_at,s.current_level_id,
        COALESCE(d.outstanding,0) AS outstanding,COALESCE(d.overdue_invoice_count,0) AS overdue_invoice_count,
        COALESCE(d.overdue_days,0) AS overdue_days,
        (SELECT COUNT(*) FROM students z WHERE z.guardian_id=s.guardian_id AND z.id<>s.id
          AND z.enrolled_at<=:as_of AND z.student_code NOT LIKE 'DEMO-%') AS has_sibling_num,
        a.attended,a.sessions,a.absent,
        g.score_percent
        FROM students s
        OUTER APPLY (SELECT SUM(CASE WHEN i.final_amount>COALESCE(p.paid,0) THEN i.final_amount-COALESCE(p.paid,0) ELSE 0 END) AS outstanding,
          SUM(CASE WHEN i.due_date<:as_of AND i.final_amount>COALESCE(p.paid,0) THEN 1 ELSE 0 END) AS overdue_invoice_count,
          MAX(CASE WHEN i.final_amount>COALESCE(p.paid,0) AND i.due_date<:as_of THEN DATEDIFF(day,i.due_date,:as_of) ELSE 0 END) AS overdue_days
          FROM tuition_invoices i OUTER APPLY (SELECT SUM(amount) AS paid FROM payments
            WHERE invoice_id=i.id AND paid_at<:next_day) p
          WHERE i.student_id=s.id AND i.status<>'CANCELLED' AND i.billing_month<=:as_of) d
        OUTER APPLY (SELECT COUNT(*) AS sessions,
          SUM(CASE WHEN a.status IN ('PRESENT','LATE') THEN 1 ELSE 0 END) AS attended,
          SUM(CASE WHEN a.status IN ('ABSENT','UNEXCUSED_ABSENCE') THEN 1 ELSE 0 END) AS absent
          FROM attendances a JOIN class_sessions x ON x.id=a.session_id
          WHERE a.student_id=s.id AND x.session_date BETWEEN DATEADD(day,-60,:as_of) AND :as_of
          AND x.status='COMPLETED') a
        OUTER APPLY (SELECT AVG(CONVERT(float,r.score)/NULLIF(t.score_max,0)*100) AS score_percent
          FROM assessment_results r JOIN assessments t ON t.id=r.assessment_id
          JOIN assessment_workflows w ON w.assessment_id=t.id
          WHERE r.student_id=s.id AND t.test_date BETWEEN DATEADD(day,-90,:as_of) AND :as_of
          AND t.status='PUBLISHED') g
        WHERE s.enrolled_at<=:as_of AND s.student_code NOT LIKE 'DEMO-%'
        AND EXISTS(SELECT 1 FROM class_enrollments e WHERE e.student_id=s.id
          AND e.enrolled_date<=:as_of AND (e.left_date IS NULL OR e.left_date>=:as_of))""", params)
    for student in students:
        student['attendance_percent'] = (round(100 * _number(student['attended']) / student['sessions'], 2)
                                            if student['sessions'] else None)
        student['days_since_enrollment'] = (as_of - student['enrolled_at']).days
        # Imported source statuses and levels do not have a verified cross-system code mapping.
        student.update(t7_status_code=None, t8_status_code=None, level_group_code=None,
                       discount_rate=None, base_fee_cycle=None, t7_receivable=None, t8_receivable=None)
        del student['enrolled_at']
    last_enroll = enroll[-1]['month'] if enroll else None
    last_finance = finance[-1]['month'] if finance else None
    summary = {'database': _scalar('SELECT DB_NAME()'), 'completed_month_cutoff': cutoff,
        'enrollment_observed_months': len(enroll), 'finance_observed_months': len(finance),
        'enrollment_last_month': last_enroll, 'finance_last_month': last_finance,
        'active_students': len(students), 'excluded_demo_codes': True,
        'enrollment_definition': 'class registration events; one student can register for multiple classes',
        'finance_definition': 'booked income/expense transactions, excluding the current incomplete month',
        'missing_month_policy': 'unobserved months remain absent, never imputed as zero',
        'snapshot_policy': 'business event dates; late imports and current cancelled statuses are not a historical audit log'}
    summary.update(source_status())
    summary['registration_history_complete'] = False if imported else None
    if imported:
        summary['finance_definition'] = 'monthly actual totals supplied in the workbook; not duplicated as ledger transactions'
        summary['enrollment_definition'] = 'registration rows present in the supplied active roster; not a complete historical admissions series'
    return _json({'as_of': as_of, 'source': summary['source'], 'input_summary': summary,
        'enrollment_monthly': enroll, 'finance_monthly': finance, 'courses': courses, 'students': students})


def export_tuition_history(as_of=None):
    """Matured due+14 labels, features frozen at billing-month start.

    Unknown imported status/level mappings stay null. This is an export for future
    validation, not an assertion that reconstructed events form clean training data.
    """
    as_of = as_of or report_as_of()
    return _json(_rows("""SELECT i.id AS invoice_id,i.student_id,i.billing_month AS feature_as_of,
        DATEADD(day,14,i.due_date) AS label_as_of,
        CASE WHEN i.final_amount>COALESCE(outcome.paid,0) THEN 1 ELSE 0 END AS late_payment,
        i.base_amount AS base_fee_cycle,
        CONVERT(float,i.discount_amount)/NULLIF(i.base_amount,0) AS discount_rate,
        DATEDIFF(day,s.enrolled_at,i.billing_month) AS days_since_enrollment,
        (SELECT COUNT(*) FROM students z WHERE z.guardian_id=s.guardian_id AND z.id<>s.id
            AND z.enrolled_at<i.billing_month AND z.student_code NOT LIKE 'DEMO-%') AS has_sibling_num,
        NULL AS t7_status_code,NULL AS t8_status_code,NULL AS level_group_code,
        (SELECT SUM(x.final_amount-COALESCE(p.paid,0)) FROM tuition_invoices x
           OUTER APPLY(SELECT SUM(amount) AS paid FROM payments WHERE invoice_id=x.id AND paid_at<i.billing_month) p
           WHERE x.student_id=i.student_id AND x.billing_month=DATEADD(month,-2,i.billing_month)
             AND x.status<>'CANCELLED') AS t7_receivable,
        (SELECT SUM(x.final_amount-COALESCE(p.paid,0)) FROM tuition_invoices x
           OUTER APPLY(SELECT SUM(amount) AS paid FROM payments WHERE invoice_id=x.id AND paid_at<i.billing_month) p
           WHERE x.student_id=i.student_id AND x.billing_month=DATEADD(month,-1,i.billing_month)
             AND x.status<>'CANCELLED') AS t8_receivable
        FROM tuition_invoices i JOIN students s ON s.id=i.student_id
        OUTER APPLY(SELECT SUM(amount) AS paid FROM payments
          WHERE invoice_id=i.id AND paid_at<DATEADD(day,15,CONVERT(datetime2,i.due_date))) outcome
        WHERE i.status<>'CANCELLED' AND i.base_amount>0 AND s.enrolled_at<=i.billing_month
          AND DATEADD(day,14,i.due_date)<:as_of AND s.student_code NOT LIKE 'DEMO-%'
        ORDER BY i.billing_month,i.id""", {'as_of': as_of}))


def _normalize_models(description):
    raw = description.get('models', []) if isinstance(description, dict) else []
    if isinstance(raw, dict):
        raw = [{'id': key, **(value if isinstance(value, dict) else {'method': value})} for key, value in raw.items()]
    return raw if isinstance(raw, list) else []


def admissions_context():
    """Explain availability using recorded history; never manufacture forecasts."""
    snapshot = export_snapshot()
    history = _monthly(snapshot['enrollment_monthly'], 'count')
    available, version = False, None
    try:
        _, bundle = _runtime()
        available, version = True, bundle.data.get('version')
    except AppError:
        pass
    contiguous = all(_add_months(_month(left['month']), 1) == _month(right['month'])
                     for left, right in zip(history, history[1:]))
    if not available:
        reason = 'Chưa nạp được mô hình dự báo. Vui lòng kiểm tra bộ mô hình của trung tâm.'
    elif len(history) < 6:
        reason = f'Hiện có {len(history)} tháng ghi danh đã ghi nhận; cần ít nhất 6 tháng liên tục để lập dự báo tham khảo.'
    elif not contiguous:
        reason = 'Lịch sử ghi danh còn thiếu tháng; cần bổ sung dữ liệu trước khi lập dự báo.'
    else:
        reason = 'Chưa có kết quả dự báo được công bố cho dữ liệu hiện tại.'
    provenance = source_status()
    if provenance['source'] == 'USER_WORKBOOK':
        reason = 'File hiện tại là danh sách ghi danh của học sinh đang học, chưa có toàn bộ lịch sử tuyển sinh để dự báo khóa, tháng hoặc năm tiếp theo.'
    return {'history': history, 'status': {
        **provenance, 'model_available': available, 'model_version': version,
        'enrollment_months': len(history), 'required_forecast_months': 6,
        'last_enrollment_month': history[-1]['month'] if history else None,
        'forecast_reason': reason,
        'dropout_history_reason': 'Chưa có lịch sử thay đổi trạng thái nghỉ học theo tháng; tỷ lệ hiện tại không đủ để dựng xu hướng 6 tháng.',
        'retention_reason': 'Chưa có lượt hoàn thành khóa có ngày kết thúc để tính tỷ lệ tái đăng ký theo khóa.',
    }}


def status():
    snapshot = export_snapshot()
    result = {'available': False, 'generated_at': datetime.now(timezone.utc).isoformat(),
        'data_source': snapshot['source'], 'database_as_of': snapshot['input_summary'], 'models': [],
        'limitations': ['Dự báo chỉ hỗ trợ quyết định; không tự thay đổi học phí hay trạng thái học viên.',
                        'Chưa có nhãn lịch sử đủ tin cậy để công bố xác suất nghỉ học hoặc tái đăng ký.']}
    try:
        _, bundle = _runtime()
        description = bundle.describe()
        result.update(available=True, models=_normalize_models(description), model=description)
    except AppError as exc:
        result['limitations'].append(str(exc))
    return result


def _rule_alerts(students, bundle, runtime):
    alerts = []
    diagnostics = []
    for student in students:
        score = runtime.score_tuition(bundle, student)
        diagnostics.append({'student_id': student['student_id'], 'serving_mode': score.get('serving_mode', 'rules'),
                            'validated': bool(score.get('validated', False)), 'action_risk': score.get('action_risk')})
        debt = _number(student['outstanding'])
        days = student['overdue_days']
        if debt > 0 and days > 0:
            alerts.append({'alert_type': 'DEBT_RISK', 'source': 'RULE', 'student_id': student['student_id'],
                'severity': 'HIGH' if days >= 30 else 'MEDIUM', 'title': 'Học phí quá hạn cần kiểm tra',
                'detail': f'Quy tắc: còn nợ {debt:,.0f} VND, quá hạn lâu nhất {days} ngày. Xác nhận với gia đình trước khi xử lý.',
                'recommendation_code': 'VERIFY_OUTSTANDING',
                'basis': {'outstanding': debt, 'overdue_days': days, 'method': 'RULE', 'probability': None}})
        attendance = student['attendance_percent']
        reasons = []
        if student['sessions'] >= 4 and attendance is not None and attendance < 70:
            reasons.append(f'đi học {attendance:g}% trong {student["sessions"]} buổi đã ghi nhận')
        if student['score_percent'] is not None and student['score_percent'] < 50:
            reasons.append('điểm bài kiểm tra công bố dưới 50% thang điểm')
        if days >= 30 and debt > 0:
            reasons.append(f'học phí quá hạn {days} ngày')
        if reasons:
            alerts.append({'alert_type': 'DROPOUT_RISK', 'source': 'RULE', 'student_id': student['student_id'],
                'severity': 'HIGH' if len(reasons) >= 2 else 'MEDIUM', 'title': 'Tín hiệu cần hỗ trợ học viên',
                'detail': 'Quy tắc hỗ trợ: ' + '; '.join(reasons) + '. Đây là chỉ báo kiểm tra, không phải xác suất nghỉ học.',
                'recommendation_code': 'STUDENT_SUPPORT_REVIEW',
                'basis': {'attendance': attendance, 'score_percent': student['score_percent'], 'outstanding': debt,
                          'overdue_days': days, 'method': 'RULE', 'probability': None}})
    return alerts, diagnostics


def preview(as_of=None):
    runtime, bundle = _runtime()
    snapshot = export_snapshot(as_of)
    description = bundle.describe()
    forecasts = {'enrollment': [], 'active_students': [], 'finance': [], 'course': []}
    limitations = []
    enrollment = _monthly(snapshot['enrollment_monthly'], 'count')
    revenue = _monthly(snapshot['finance_monthly'], 'revenue')
    expenses = _monthly(snapshot['finance_monthly'], 'expenses')
    # The workbook's monthly headcount is a separate observed series. Unknown
    # headcounts stay absent; neither admissions rows nor zero-fill replace them.
    active_students = _monthly([row for row in snapshot['finance_monthly']
                               if row.get('students') is not None], 'students')
    for kind, history in (('enrollment', enrollment), ('active_students', active_students),
                          ('revenue', revenue), ('expenses', expenses)):
        if kind == 'enrollment' and not snapshot['input_summary'].get('registration_history_complete'):
            limitations.append('Tuyển sinh: chưa có toàn bộ lịch sử ghi danh, không suy ra từ danh sách học sinh đang học.')
            continue
        if kind == 'active_students' and len(active_students) != len(snapshot['finance_monthly']):
            limitations.append('Quy mô học viên: còn thiếu số học viên theo tháng trong nguồn thực tế; chưa tạo dự báo, không thay dữ liệu thiếu bằng 0.')
            continue
        if len(history) < 6:
            limitations.append(f'{kind}: chưa đủ 6 tháng đã ghi nhận, chưa tạo dự báo.')
            continue
        result = runtime.forecast_series(bundle, kind=kind, history=history, horizon=3, scope='center',
            source_sha256=snapshot['input_summary'].get('source_sha256'))
        anchor = _month(history[-1]['month'])
        for index, point in enumerate(result.get('points', [])):
            period = _month(point['month'])
            if period <= anchor:
                raise AppError('Mô hình trả kỳ dự báo không nằm sau kỳ dữ liệu cuối.', 503)
            item = {'period': period.isoformat(), 'value': round(max(0, _number(point['value'])), 2),
                'lower': point.get('lower'), 'upper': point.get('upper'), 'method': result.get('method'),
                'is_scenario': index >= 3 or bool(result.get('is_scenario')), 'horizon': index + 1,
                'input_last_month': history[-1]['month']}
            if kind in ('enrollment', 'active_students'):
                forecasts[kind].append(item)
            else:
                matched = next((x for x in forecasts['finance'] if x['period'] == item['period']), None)
                if matched is None:
                    matched = {'period': item['period'], 'method': {}, 'is_scenario': item['is_scenario'],
                               'horizon': index + 1, 'input_last_month': history[-1]['month']}
                    forecasts['finance'].append(matched)
                key = 'revenue' if kind == 'revenue' else 'expense'
                matched[key] = item['value']
                matched['method'][key] = item['method']
                if kind == 'revenue':
                    matched['lower'], matched['upper'] = item.get('lower'), item.get('upper')
        limitations.extend(result.get('limitations', []))
    for item in forecasts['finance']:
        item['profit'] = (round(item['revenue'] - item['expense'], 2)
                          if 'revenue' in item and 'expense' in item else None)
    # Course distribution is explicitly an allocation scenario, never a separately trained model.
    total_weight = sum(c['recent_enrollments'] for c in snapshot['courses'])
    if total_weight and forecasts['enrollment']:
        center = forecasts['enrollment'][0]
        for course in snapshot['courses']:
            if course['recent_enrollments']:
                forecasts['course'].append({'period': center['period'], 'course_id': course['id'],
                    'course_group_id': course['group_id'], 'name': course['name'],
                    'value': round(center['value'] * course['recent_enrollments'] / total_weight, 2),
                    'method': 'ALLOCATION_RULE', 'is_scenario': True,
                    'basis': 'Phân bổ dự báo trung tâm theo tỷ trọng lượt ghi danh 6 tháng đã hoàn tất; không phải mô hình riêng theo khóa.'})
    alerts, diagnostics = _rule_alerts(snapshot['students'], bundle, runtime)
    limitations.extend(['Chỉ dự phóng ba tháng sau kỳ dữ liệu cuối; chưa công bố dự báo cả năm.',
        'Quy mô học viên đang học là số học viên theo tháng, không phải số tuyển sinh mới.',
        'Các kỳ dự báo bắt đầu sau tháng có dữ liệu cuối; dữ liệu cũ không được đổi nhãn thành tháng hiện tại.',
        'Chưa xác thực ánh xạ mã học phí bộ train sang SQL; cảnh báo học phí phục vụ bằng quy tắc, không công bố xác suất ML.',
        'Khoảng lower/upper tài chính là khoảng doanh thu, không phải lợi nhuận.'])
    payload = {'as_of': snapshot['as_of'], 'source': snapshot['source'], 'model': description,
        'history': {'enrollment': enrollment, 'active_students': active_students,
                    'finance': snapshot['finance_monthly']},
        'forecasts': forecasts, 'alerts': alerts, 'rules': {'retention': 'NOT_TRAINED', 'dropout': 'RULE',
        'tuition': 'RULE', 'tuition_diagnostics': diagnostics}, 'input_summary': snapshot['input_summary'],
        'limitations': list(dict.fromkeys(limitations))}
    payload['fingerprint'] = hashlib.sha256(_dump(payload).encode('utf-8')).hexdigest()
    return _json(payload)


@_transaction
def refresh(*, actor, as_of=None, ip_address=None):
    result = preview(as_of)
    fingerprint = result['fingerprint']
    # SQL application lock serializes the three-run batch and duplicate submissions.
    lock = _scalar("""DECLARE @r INT; EXEC @r=sp_getapplock @Resource='NEKO_AI_REFRESH',
        @LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=10000; SELECT @r""")
    if lock < 0:
        raise AppError('Có tác vụ AI khác đang chạy. Vui lòng thử lại.', 409)
    existing = _rows("""SELECT id,scope FROM ai_forecast_runs WHERE status='COMPLETED'
        AND JSON_VALUE(parameters_json,'$.fingerprint')=:fingerprint ORDER BY id""", {'fingerprint': fingerprint})
    if len(existing) == 1 and existing[0]['scope'] == 'MONTH':
        return {'reused': True, 'run_ids': [r['id'] for r in existing], 'fingerprint': fingerprint,
                'forecast_points': 0, 'alerts_created': 0}
    if existing:
        raise AppError('Đã có một phần kết quả trùng dấu vân tay; cần kiểm tra trước khi ghi lại.', 409)
    runs = {}
    points = 0
    model_name = str(result['model'].get('name', 'NEKO dữ liệu thực · Ngoại suy xu hướng'))[:100]
    version = str(result['model'].get('version', result['model'].get('model_version', 'portable-v1')))[:50]
    for scope in ('MONTH',):
        runs[scope] = _scalar("""INSERT INTO ai_forecast_runs(model_name,model_version,source,scope,status,
            parameters_json,input_summary_json,created_by,completed_at)
            OUTPUT INSERTED.id VALUES(:name,:version,:source,:scope,'COMPLETED',:parameters,:summary,:actor,SYSDATETIMEOFFSET())""",
            {'name': model_name, 'version': version, 'source': 'RULE' if scope == 'COURSE' else 'AI_ENGINE',
             'scope': scope, 'parameters': _dump({'fingerprint': fingerprint, 'as_of': result['as_of'],
                'scenario': scope in ('YEAR', 'COURSE'), 'limitations': result['limitations']}),
             'summary': _dump(result['input_summary']), 'actor': actor.id})
    def point(scope, metric, item, value, *, lower=None, upper=None, basis=None):
        nonlocal points
        start = _month(item['period'])
        end = date(start.year, start.month, monthrange(start.year, start.month)[1])
        _scalar("""INSERT INTO ai_forecast_points(run_id,metric_code,period_start,period_end,course_id,
            course_group_id,predicted_value,lower_bound,upper_bound,basis_json)
            OUTPUT INSERTED.id VALUES(:run,:metric,:start,:end,:course,:group,:value,:lower,:upper,:basis)""",
            {'run': runs[scope], 'metric': metric, 'start': start, 'end': end,
             'course': item.get('course_id'), 'group': item.get('course_group_id'), 'value': value,
             'lower': lower, 'upper': upper, 'basis': _dump(basis or item)})
        points += 1
    for scope, horizon in (('MONTH', 3),):
        for item in result['forecasts']['enrollment'][:horizon]:
            point(scope, 'ENROLLMENT_COUNT', item, item['value'], lower=item['lower'], upper=item['upper'])
        for item in result['forecasts']['finance'][:horizon]:
            if 'revenue' in item:
                point(scope, 'REVENUE_AMOUNT', item, item['revenue'], lower=item.get('lower'), upper=item.get('upper'))
            if 'expense' in item:
                point(scope, 'EXPENSE_AMOUNT', item, item['expense'])
    for item in result['forecasts']['course']:
        point('COURSE', 'ENROLLMENT_COUNT', item, item['value'])
    created = 0
    for alert in result['alerts']:
        # Do not overwrite manager-reviewed state or notes. One unresolved signal per student/type.
        duplicate = _one("""SELECT TOP 1 id FROM ai_alerts WITH(UPDLOCK,HOLDLOCK)
            WHERE student_id=:student AND alert_type=:type AND source=:source
              AND (status IN ('NEW','ACKNOWLEDGED') OR JSON_VALUE(recommendation_json,'$.fingerprint')=:fingerprint)""",
            {'student': alert['student_id'], 'type': alert['alert_type'], 'source': alert['source'], 'fingerprint': fingerprint})
        if duplicate:
            continue
        _scalar("""INSERT INTO ai_alerts(alert_type,severity,student_id,title,detail,source,
            recommendation_code,recommendation_json) OUTPUT INSERTED.id
            VALUES(:type,:severity,:student,:title,:detail,:source,:code,:basis)""",
            {'type': alert['alert_type'], 'severity': alert['severity'], 'student': alert['student_id'],
             'title': alert['title'], 'detail': alert['detail'], 'source': alert['source'],
             'code': alert['recommendation_code'], 'basis': _dump({**alert['basis'], 'fingerprint': fingerprint,
                 'as_of': result['as_of'], 'run_id': runs['MONTH']})})
        created += 1
    _audit('ai_forecast_runs', runs['MONTH'], {'run_ids': list(runs.values()), 'fingerprint': fingerprint,
           'points': points, 'alerts': created}, actor, ip_address)
    return {'reused': False, 'run_ids': list(runs.values()), 'fingerprint': fingerprint,
            'forecast_points': points, 'alerts_created': created, 'as_of': result['as_of']}
