"""SQL coverage for monthly base pay and manager-selected extra classes.

The shared fixtures require a separately named disposable SQL Server database.
"""
import json

import pytest
from sqlalchemy import text

from app.extensions import db
from test_integration_operations import operations_scope, scalar
from test_integration_payroll import (
    MONTH, approve, confirm, path, payment, payroll_scope, settings, work,
)


def policy(**changes):
    return {
        'baseSalary': 6000000, 'includedClassCount': 4, 'extraRate': 90000,
        'extraRateConfirmed': True, 'defaultFromStart': True,
        'effectiveFrom': None, 'extraClassIds': [], **changes,
    }


@pytest.fixture
def salary_scope(app, payroll_scope):
    scope = payroll_scope
    with app.app_context():
        db.session.execute(text('''INSERT INTO staff_salary_policies
            (staff_id,base_salary,included_class_count,extra_hourly_rate,
                extra_rate_confirmed,default_from_start)
            VALUES(:id,6000000,4,90000,1,1)'''), {'id': scope['lecturer']})
        db.session.commit()
    return scope


def add_classes(app, scope, count):
    """Create distinct assigned classes on separate days, without inferred work."""
    created = []
    with app.app_context():
        for index in range(count):
            cls = scalar('''INSERT INTO classes
                (class_code,name,course_id,lecturer_id,assistant_id,default_room_id,
                    max_students,start_date,end_date,status)
                OUTPUT INSERTED.id
                SELECT :code,:name,course_id,lecturer_id,assistant_id,default_room_id,
                    max_students,start_date,end_date,status FROM classes WHERE id=:source''',
                {'code': f'POLICY-{index}', 'name': f'Policy class {index}', 'source': scope['class']})
            session = scalar('''INSERT INTO class_sessions
                (class_id,session_date,start_time,end_time,room_id,lecturer_id,assistant_id,status)
                OUTPUT INSERTED.id SELECT :class,:day,'18:00','19:30',default_room_id,
                    lecturer_id,assistant_id,'COMPLETED' FROM classes WHERE id=:class''',
                {'class': cls, 'day': f'2026-09-{16 + index:02d}'})
            created.append({'class': cls, 'session': session})
        db.session.commit()
    return created


def confirm_classes(client, scope, created, **last_changes):
    confirm(client, scope)
    for index, row in enumerate(created):
        confirm(client, {**scope, 'session': row['session']},
            **(last_changes if index == len(created) - 1 else {}))


def test_base_salary_applies_to_historic_month_without_absence_proration(app, client, salary_scope):
    scope = salary_scope
    created = add_classes(app, scope, 3)
    # A month well before current payroll time still uses the policy confirmed
    # from the beginning, without inventing a recent effective date.
    with app.app_context():
        db.session.execute(text("UPDATE class_sessions SET session_date=DATEADD(month,-8,session_date)"))
        db.session.commit()
    historic_scope = {**scope}
    url = path(scope).replace(MONTH, '2026-01')
    initial = client.get(url, headers=scope['headers']).get_json()['payroll']
    assert initial['payModel'] == 'BASE_PLUS_EXTRA' and initial['pay'] == 6000000
    assert initial['defaultFromStart'] and initial['policyConfirmed']
    assert initial['approvedMinutes'] == 0 and not initial['canApprove']
    for session in [scope['session'], *(row['session'] for row in created)]:
        response = client.put(url + f'/sessions/{session}', headers=historic_scope['headers'],
            json=work(status='ABSENT', actualStart=None, actualEnd=None,
                reason='Manager confirmed absence; base salary is not prorated'))
        assert response.status_code == 200, response.get_json()
    response = client.post(url + '/approve', headers=scope['headers'])
    assert response.status_code == 200, response.get_json()
    result = response.get_json()['payroll']
    assert result['pay'] == 6000000 and result['approvedMinutes'] == 0
    assert result['extraMinutes'] == 0 and result['canPay']
    with app.app_context():
        assert scalar('SELECT base_salary FROM staff_payrolls') == 6000000
        assert scalar('SELECT total_amount FROM staff_payrolls') == 6000000
        assert scalar('SELECT payable_minutes FROM staff_payrolls') == 0
        assert scalar('SELECT COUNT(*) FROM staff_work_logs WHERE staff_id=:id',
            {'id': scope['assistant']}) == 0
        assert scalar('SELECT COUNT(*) FROM finance_transactions') == 0


@pytest.mark.parametrize('start,extra_minutes,expected', [
    ('18:00', 90, 6135000),
    ('18:05', 85, 6127500),
    ('19:29', 1, 6001500),
])
def test_explicit_fifth_class_uses_exact_confirmed_minutes(
        app, client, salary_scope, start, extra_minutes, expected):
    scope = salary_scope
    created = add_classes(app, scope, 4)
    confirm_classes(client, scope, created, actualStart=start,
        reason='Manager confirmed actual extra-class teaching time')
    before = client.get(path(scope), headers=scope['headers']).get_json()['payroll']
    assert not before['policyConfirmed'] and not before['canApprove']
    assert client.post(path(scope, suffix='/approve'), headers=scope['headers']).status_code == 409
    extra_class = created[-1]['class']
    configured = settings(client, scope, salaryPolicy=policy(extraClassIds=[extra_class]))
    row = configured['payroll']
    assert len(configured['assignedClasses']) == 5
    assert row['extraClassIds'] == [extra_class] and row['extraMinutes'] == extra_minutes
    assert row['baseMinutes'] == 360 and row['approvedMinutes'] == 360 + extra_minutes
    assert row['pay'] == expected and row['canApprove']
    result = approve(client, scope)['payroll']
    assert result['pay'] == expected and result['extraMinutes'] == extra_minutes
    with app.app_context():
        saved = db.session.execute(text('''SELECT pay_model,base_salary,extra_minutes,
            payable_minutes,total_amount,salary_policy_snapshot_json
            FROM staff_payrolls WHERE staff_id=:id'''), {'id': scope['lecturer']}).mappings().one()
        assert saved['pay_model'] == 'BASE_PLUS_EXTRA'
        assert saved['base_salary'] == 6000000 and saved['total_amount'] == expected
        assert saved['extra_minutes'] == extra_minutes and saved['payable_minutes'] == 360 + extra_minutes
        assert json.loads(saved['salary_policy_snapshot_json'])['extraClassIds'] == [extra_class]


def test_approved_policy_and_payment_freeze_base_rate_and_selected_class(app, client, salary_scope):
    scope = salary_scope
    created = add_classes(app, scope, 4)
    confirm_classes(client, scope, created)
    # The manager may select any of the assigned classes as the excess class;
    # class order or assignment creation order must not make this choice.
    selected = scope['class']
    settings(client, scope, salaryPolicy=policy(extraClassIds=[selected]))
    approve(client, scope)
    with app.app_context():
        db.session.execute(text('''UPDATE staff_salary_policies
            SET base_salary=7000000,extra_hourly_rate=200000,included_class_count=2
            WHERE staff_id=:id'''), {'id': scope['lecturer']})
        db.session.execute(text('UPDATE staff_profiles SET hourly_rate=999999 WHERE id=:id'),
            {'id': scope['lecturer']})
        db.session.execute(text('''UPDATE staff_payroll_settings SET salary_policy_json=:policy
            WHERE staff_id=:id'''), {'id': scope['lecturer'], 'policy': json.dumps(policy(
                baseSalary=8000000, extraRate=400000, extraClassIds=[created[-1]['class']]))})
        db.session.commit()
    frozen = client.get(path(scope), headers=scope['headers']).get_json()['payroll']
    assert frozen['baseSalary'] == 6000000 and frozen['extraRate'] == 90000
    assert frozen['extraClassIds'] == [selected] and frozen['extraMinutes'] == 90
    assert frozen['pay'] == 6135000 and frozen['policyConfirmed'] and frozen['locked']
    assert client.put(path(scope), headers=scope['headers'], json={
        'rate': 90000, 'salaryPolicy': policy()}).status_code == 409
    for _ in range(2):
        response = client.post(path(scope, suffix='/pay'), headers=scope['headers'], json=payment())
        assert response.status_code == 200, response.get_json()
        assert response.get_json()['payroll']['pay'] == 6135000
        assert response.get_json()['payroll']['status'] == 'PAID'
    with app.app_context():
        assert scalar('SELECT COUNT(*) FROM finance_transactions WHERE payroll_id IS NOT NULL') == 1
        assert scalar('SELECT amount FROM finance_transactions WHERE payroll_id IS NOT NULL') == 6135000


@pytest.mark.parametrize('changes', [
    {'extraClassIds': []},
    {'extraClassIds': [999999]},
    {'extraRate': None},
    {'extraRateConfirmed': False},
    {'defaultFromStart': False, 'effectiveFrom': None},
    {'defaultFromStart': False, 'effectiveFrom': '2026-09-02'},
])
def test_unconfirmed_or_mismatched_policy_blocks_approval_atomically(app, client, salary_scope, changes):
    scope = salary_scope
    created = add_classes(app, scope, 4)
    confirm_classes(client, scope, created)
    configured = policy(extraClassIds=[created[-1]['class']])
    configured.update(changes)
    result = settings(client, scope, salaryPolicy=configured)['payroll']
    assert result['policyIssues'] and not result['policyConfirmed'] and not result['canApprove']
    response = client.post(path(scope, suffix='/approve'), headers=scope['headers'])
    assert response.status_code == 409, response.get_json()
    with app.app_context():
        assert scalar('SELECT COUNT(*) FROM staff_payrolls') == 0
        assert scalar('SELECT COUNT(*) FROM finance_transactions') == 0


@pytest.mark.parametrize('changes,expected', [
    ({'baseSalary': -1}, 422),
    ({'includedClassCount': -1}, 422),
    ({'extraRate': -1}, 422),
    ({'effectiveFrom': 'invalid-date'}, 422),
    ({'extraClassIds': [1, 1]}, 400),
])
def test_policy_input_validation_does_not_save_settings(app, client, salary_scope, changes, expected):
    scope = salary_scope
    response = client.put(path(scope), headers=scope['headers'], json={
        'rate': 90000, 'salaryPolicy': policy(**changes)})
    assert response.status_code == expected, response.get_json()
    with app.app_context():
        assert scalar('SELECT COUNT(*) FROM staff_payroll_settings') == 0
        assert scalar('SELECT COUNT(*) FROM staff_payrolls') == 0
