"""Monthly salary policy math with explicit excess classes and dated approval.

The base salary is never prorated or penalized from absence automatically.
This module is activated by migration 0021 and payroll_service integration.
"""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import json

from app.common.errors import AppError


def _decode(value):
    return json.loads(value) if value else None


def _config(staff):
    if staff['status'] in ('APPROVED','PAID') and staff.get('salary_policy_snapshot_json'):
        return _decode(staff['salary_policy_snapshot_json'])
    if staff.get('monthly_salary_policy_json'):
        return _decode(staff['monthly_salary_policy_json'])
    if staff.get('policy_staff_id') is None:
        return None
    return {'baseSalary': int(staff['policy_base_salary']),
        'includedClassCount': int(staff['policy_included_classes']),
        'extraRate': int(staff['policy_extra_rate']) if staff['policy_extra_rate'] is not None else None,
        'extraRateConfirmed': bool(staff['policy_extra_rate_confirmed']),
        'defaultFromStart': bool(staff['policy_default_from_start']),
        'effectiveFrom': staff['policy_effective_from'].isoformat() if staff['policy_effective_from'] else None,
        'extraClassIds': []}


def normalize(payload):
    value = dict(payload)
    effective = value.get('effectiveFrom')
    value['effectiveFrom'] = effective.isoformat() if isinstance(effective,date) else effective
    ids = value.get('extraClassIds') or []
    if len(ids) != len(set(ids)):
        raise AppError('Một lớp chỉ được chọn một lần trong danh sách tính ngoài giờ.')
    value['extraClassIds'] = sorted(ids)
    return value


def apply(staff, sessions, item, period):
    """Add policy and reconciliation context without altering any work records."""
    config = _config(staff)
    locked = item['locked']
    final_model = staff.get('pay_model') or 'HOUR'
    if config is None or (locked and final_model != 'BASE_PLUS_EXTRA') or item['legacy']:
        item.update({'payModel':'HOUR','baseSalary':None,'includedClassCount':None,
            'extraRate':None,'extraRateConfirmed':False,'effectiveFrom':None,'defaultFromStart':False,'policyConfirmed':True,
            'extraClassIds':[],'extraMinutes':0,'baseMinutes':item['approvedMinutes'],'policyIssues':[]})
        return item, []
    classes = {}
    for row in sessions:
        if not row.get('is_assigned', staff['id'] in (row['lecturer_id'],row['assistant_id'])):
            continue
        cls = classes.setdefault(row['class_id'], {'id':row['class_id'],'name':row['class_name'],
            'plannedMinutes':0,'approvedMinutes':0})
        if row['session_status'] != 'CANCELLED':
            cls['plannedMinutes'] += ((row['end_time'].hour*60+row['end_time'].minute)
                -(row['start_time'].hour*60+row['start_time'].minute))
        cls['approvedMinutes'] += int(row['actual_minutes'] or 0)
    assigned = sorted(classes.values(),key=lambda row:(row['name'],row['id']))
    extra_ids = config.get('extraClassIds') or []
    extra_required = max(0,len(classes)-int(config['includedClassCount']))
    issues = []
    if len(extra_ids) != extra_required or any(class_id not in classes for class_id in extra_ids):
        issues.append(f'Cần chọn đúng {extra_required} lớp tính ngoài giờ trong các lớp được phân công của kỳ này.')
    effective = date.fromisoformat(config['effectiveFrom']) if config.get('effectiveFrom') else None
    if effective is None and not config.get('defaultFromStart'):
        issues.append('Chưa xác nhận ngày bắt đầu áp dụng quy định lương.')
    elif effective is not None and effective > period and not config.get('defaultFromStart'):
        issues.append('Quy định lương chưa có hiệu lực từ đầu kỳ được chọn; cần đối soát kỳ này riêng.')
    if extra_required and (config.get('extraRate') is None or not config.get('extraRateConfirmed')):
        issues.append('Mức lương ngoài giờ chưa được quản lý xác nhận.')
    extra_minutes = sum(int(row['actual_minutes'] or 0) for row in sessions if row['class_id'] in extra_ids)
    base_minutes = sum(int(row['actual_minutes'] or 0) for row in sessions)-extra_minutes
    extra_rate = config.get('extraRate')
    extra_pay = Decimal(extra_minutes)*Decimal(extra_rate)/60 if extra_rate is not None else Decimal(0)
    total = (Decimal(config['baseSalary'])+extra_pay+Decimal(item['bonus'])-Decimal(item['deduction'])).quantize(Decimal(1),rounding=ROUND_HALF_UP)
    if locked:
        # Immutable payroll data is authoritative, including the chosen classes.
        total = staff['total_amount']
        extra_minutes = staff['saved_extra_minutes']
        base_minutes = (staff['payable_minutes']-extra_minutes) if staff['payable_minutes'] is not None else None
        issues = []
    item.update({'payModel':'BASE_PLUS_EXTRA','baseSalary':config['baseSalary'],
        'includedClassCount':config['includedClassCount'],'extraRate':extra_rate,
        'extraRateConfirmed':bool(config.get('extraRateConfirmed')),'effectiveFrom':config.get('effectiveFrom'),
        'defaultFromStart':bool(config.get('defaultFromStart')),
        'policyConfirmed':not issues,'extraClassIds':extra_ids,'extraMinutes':extra_minutes,
        'baseMinutes':base_minutes,'policyIssues':issues,'pay':total,'rate':extra_rate,
        'canApprove':not locked and not issues and not item['pendingCount'] and not item['futureCount']
            and total>=0 and any(row['work_id'] is not None for row in sessions),
        'canPay':locked and staff['status']=='APPROVED' and total>0})
    return item, assigned


def snapshot(staff):
    return _config(staff)
