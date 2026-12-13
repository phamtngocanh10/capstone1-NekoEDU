"""Meaningful SQL payroll workflow checks; conftest requires a disposable DB."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone, timedelta
from threading import Barrier

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.extensions import db
from app.models import StaffPosition
from app.services import payroll_service
from test_integration_operations import operations_scope, scalar

API = '/api/v1'
MONTH = '2026-09'


@pytest.fixture
def payroll_scope(app, operations_scope, monkeypatch, users, auth_header):
    monkeypatch.setattr(payroll_service, '_now', lambda: datetime(2026,10,1,12,tzinfo=timezone(timedelta(hours=7))))
    with app.app_context():
        db.session.execute(text("UPDATE class_sessions SET session_date='2026-09-15'"))
        db.session.commit()
    return {**operations_scope, 'headers': auth_header(users['manager']),
        'lecturer': operations_scope['staff'][users['lecturer']], 'assistant': operations_scope['staff'][users['assistant']]}


def path(scope, role='lecturer', suffix=''):
    return API+f"/manager/payroll/{MONTH}/staff/{scope[role]}"+suffix


def work(**changes):
    return {'status':'PRESENT','actualStart':'18:00','actualEnd':'19:30','reason':'',**changes}


def confirm(client, scope, role='lecturer', **changes):
    response = client.put(path(scope,role,f"/sessions/{scope['session']}"),headers=scope['headers'],json=work(**changes))
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def settings(client, scope, **changes):
    response = client.put(path(scope),headers=scope['headers'],json={
        'rate':300000,'bonus':0,'deduction':0,'reason':'',**changes})
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def approve(client, scope):
    response = client.post(path(scope,suffix='/approve'),headers=scope['headers'])
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def payment(**changes):
    return {'request_id':'payroll-test-request-001','date':'2026-10-01','method':'BANK_TRANSFER','reference':'BANK-001',**changes}


def test_reads_never_infer_staff_work_from_completed_class(app,client,payroll_scope):
    scope=payroll_scope
    summary=client.get(API+f'/manager/payroll?month={MONTH}',headers=scope['headers']).get_json()
    assert summary['month']==MONTH and summary['pendingCount']==2
    for row in summary['items']:
        assert row['monthHours']==0 and row['pay']==0 and row['pendingCount']==1
    detail=client.get(path(scope),headers=scope['headers']).get_json()
    assert len(detail['sessions'])==2
    assert detail['sessions'][0]['needsConfirmation'] is True
    assert detail['sessions'][1]['sessionStatus']=='CANCELLED'
    assert detail['sessions'][1]['needsConfirmation'] is False
    with app.app_context():
        assert scalar('SELECT COUNT(*) FROM staff_work_logs')==0
        assert scalar('SELECT COUNT(*) FROM staff_payrolls')==0


def test_teacher_confirmation_does_not_confirm_ta_and_month_close_is_atomic(app,client,payroll_scope):
    scope=payroll_scope
    confirm(client,scope)
    ta=client.get(path(scope,'assistant'),headers=scope['headers']).get_json()
    assert ta['payroll']['pendingCount']==1 and ta['payroll']['monthHours']==0
    assert client.post(API+f'/manager/payroll/{MONTH}/close',headers=scope['headers']).status_code==409
    with app.app_context():
        assert scalar('SELECT COUNT(*) FROM staff_payrolls')==0
    confirm(client,scope,'assistant',status='ABSENT',actualStart=None,actualEnd=None,reason='Personal leave')
    result=client.post(API+f'/manager/payroll/{MONTH}/close',headers=scope['headers'])
    assert result.status_code==200 and result.get_json()['approved']==2
    assert client.post(API+f'/manager/payroll/{MONTH}/close',headers=scope['headers']).get_json()['approved']==0
    with app.app_context():
        assert scalar("SELECT total_amount FROM staff_payrolls WHERE staff_id=:id",{'id':scope['assistant']})==0
        assert scalar('SELECT COUNT(*) FROM finance_transactions')==0


def test_late_minutes_rate_and_adjustments_snapshot_with_exact_pay(app,client,payroll_scope):
    scope=payroll_scope
    confirmed=confirm(client,scope,status='LATE',actualStart='18:05',reason='Arrived five minutes late')
    assert confirmed['payroll']['approvedMinutes']==85 and confirmed['payroll']['monthHours']==1.42
    detail=settings(client,scope,rate=100001,bonus=10000,deduction=3000,reason='September agreed hourly rate and adjustments')
    assert detail['payroll']['pay']==148668
    final=approve(client,scope)
    assert final['payroll']['status']=='APPROVED' and final['payroll']['pay']==148668
    with app.app_context():
        db.session.execute(text('UPDATE staff_profiles SET hourly_rate=900000 WHERE id=:id'),{'id':scope['lecturer']})
        db.session.commit()
        row=db.session.execute(text('SELECT * FROM staff_payrolls WHERE staff_id=:id'),{'id':scope['lecturer']}).mappings().one()
        assert row['payable_minutes']==85 and float(row['teaching_hours'])==1.42 and row['hourly_rate']==100001
    after=client.get(path(scope),headers=scope['headers']).get_json()['payroll']
    assert after['rate']==100001 and after['pay']==148668


def test_final_payroll_locks_work_and_adjustments(app,client,payroll_scope):
    scope=payroll_scope
    confirm(client,scope)
    approve(client,scope)
    assert client.put(path(scope,suffix=f"/sessions/{scope['session']}"),headers=scope['headers'],json=work()).status_code==409
    assert client.put(path(scope),headers=scope['headers'],json={'rate':400000}).status_code==409
    assert approve(client,scope)['payroll']['pay']==450000
    with app.app_context():
        assert scalar('SELECT COUNT(*) FROM staff_payrolls')==1


def test_payment_is_explicit_idempotent_and_posts_ledger_once(app,client,payroll_scope):
    scope=payroll_scope
    assert client.post(path(scope,suffix='/pay'),headers=scope['headers'],json=payment()).status_code==409
    confirm(client,scope)
    approve(client,scope)
    for _ in range(2):
        response=client.post(path(scope,suffix='/pay'),headers=scope['headers'],json=payment())
        assert response.status_code==200, response.get_json()
        assert response.get_json()['payroll']['status']=='PAID'
    assert client.post(path(scope,suffix='/pay'),headers=scope['headers'],json=payment(reference='BANK-OTHER')).status_code==409
    assert client.post(path(scope,suffix='/pay'),headers=scope['headers'],json=payment(request_id='payroll-different-key-001')).status_code==409
    with app.app_context():
        assert scalar('SELECT COUNT(*) FROM finance_transactions WHERE payroll_id IS NOT NULL')==1
        assert scalar('SELECT amount FROM finance_transactions WHERE payroll_id IS NOT NULL')==450000
        assert scalar('SELECT paid_by FROM staff_payrolls') is not None


def test_concurrent_pay_retries_create_one_disbursement(app,payroll_scope):
    scope=payroll_scope
    with app.test_client() as client:
        confirm(client,scope)
        approve(client,scope)
    barrier=Barrier(2)
    def submit(_):
        with app.test_client() as client:
            barrier.wait(timeout=15)
            return client.post(path(scope,suffix='/pay'),headers=scope['headers'],json=payment()).status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        results=list(executor.map(submit,range(2)))
    assert results==[200,200]
    with app.app_context():
        assert scalar('SELECT COUNT(*) FROM finance_transactions')==1


@pytest.mark.parametrize('changes,expected',[
    ({'status':'LATE','reason':''},400),
    ({'actualStart':'25:00'},400),
    ({'actualStart':'18:15','actualEnd':'18:00','reason':'Wrong times'},400),
    ({'status':'ABSENT','actualStart':None,'actualEnd':None,'reason':''},400),
    ({'status':'ABSENT','reason':'Absent but has hours'},400),
    ({'status':'UNKNOWN'},422),
    ({'actualStart':'18:30','reason':''},400),
])
def test_work_validation_keeps_atomicity(app,client,payroll_scope,changes,expected):
    scope=payroll_scope
    response=client.put(path(scope,suffix=f"/sessions/{scope['session']}"),headers=scope['headers'],json=work(**changes))
    assert response.status_code==expected, response.get_json()
    with app.app_context():
        assert scalar('SELECT COUNT(*) FROM staff_work_logs')==0
        assert scalar("SELECT COUNT(*) FROM audit_logs WHERE entity_name='staff_work_logs'")==0


def test_missing_rates_stay_missing_and_block_approval(app,client,payroll_scope):
    scope=payroll_scope
    with app.app_context():
        db.session.execute(text('UPDATE staff_profiles SET hourly_rate=NULL WHERE id=:id'),{'id':scope['lecturer']})
        db.session.commit()
    confirm(client,scope)
    row=client.get(path(scope),headers=scope['headers']).get_json()['payroll']
    assert row['rate'] is None and row['pay'] is None and not row['canApprove']
    assert client.post(path(scope,suffix='/approve'),headers=scope['headers']).status_code==409
    settings(client,scope,rate=300000,reason='Confirmed September staff rate')
    assert approve(client,scope)['payroll']['pay']==450000
    with app.app_context():
        assert scalar('SELECT hourly_rate FROM staff_profiles WHERE id=:id',{'id':scope['lecturer']}) is None


def test_future_shift_cannot_be_confirmed_or_payroll_closed(app,client,payroll_scope):
    scope=payroll_scope
    with app.app_context():
        db.session.execute(text("UPDATE class_sessions SET session_date='2026-10-15',status='SCHEDULED' WHERE id=:id"),{'id':scope['session']})
        db.session.commit()
    url=API+f"/manager/payroll/2026-10/staff/{scope['lecturer']}"
    future=client.get(url,headers=scope['headers']).get_json()
    assert future['payroll']['futureCount']==1 and future['payroll']['pendingCount']==0
    assert client.put(url+f"/sessions/{scope['session']}",headers=scope['headers'],json=work()).status_code==409
    assert client.post(url+'/approve',headers=scope['headers']).status_code==409


def test_cancelled_shifts_pay_zero_and_absence_reason_is_saved(app,client,payroll_scope):
    scope=payroll_scope
    with app.app_context():
        cancelled=scalar("SELECT id FROM class_sessions WHERE status='CANCELLED'")
    response=client.put(path(scope,suffix=f'/sessions/{cancelled}'),headers=scope['headers'],json=work())
    assert response.status_code==409
    response=client.put(path(scope,suffix=f'/sessions/{cancelled}'),headers=scope['headers'],
        json=work(status='CANCELLED',actualStart=None,actualEnd=None,reason='Center canceled this lesson'))
    assert response.status_code==200
    confirm(client,scope,status='ABSENT',actualStart=None,actualEnd=None,reason='Leave recorded by manager')
    final=approve(client,scope)['payroll']
    assert final['pay']==0 and final['approvedMinutes']==0 and not final['canPay']
    assert client.post(path(scope,suffix='/pay'),headers=scope['headers'],json=payment()).status_code==409


def test_substitution_requires_explanation_and_does_not_replace_original_person(app,client,payroll_scope,create_staff):
    scope=payroll_scope
    uid=create_staff('cover01',StaffPosition.LECTURER,'COVER01')
    with app.app_context():
        substitute=scalar('SELECT id FROM staff_profiles WHERE user_id=:id',{'id':uid})
        db.session.execute(text('UPDATE staff_profiles SET hourly_rate=250000 WHERE id=:id'),{'id':substitute})
        db.session.commit()
    other=path(scope).rsplit('/',1)[0]+f'/{substitute}'
    assert client.put(other+f"/sessions/{scope['session']}",headers=scope['headers'],json=work()).status_code==400
    result=client.put(other+f"/sessions/{scope['session']}",headers=scope['headers'],
        json=work(status='SUBSTITUTE',reason='Covered sick colleague'))
    assert result.status_code==200, result.get_json()
    assert result.get_json()['payroll']['pay']==375000
    assert client.put(path(scope,suffix=f"/sessions/{scope['session']}"),headers=scope['headers'],json=work()).status_code==409
    confirm(client,scope,status='ABSENT',actualStart=None,actualEnd=None,reason='Sick; colleague taught this session')
    with app.app_context():
        assert scalar('SELECT lecturer_id FROM class_sessions WHERE id=:id',{'id':scope['session']})==scope['lecturer']
        assert scalar('SELECT COUNT(*) FROM staff_work_logs')==2


def test_overlapping_work_cannot_be_paid_twice(app,client,payroll_scope):
    scope=payroll_scope
    with app.app_context():
        other=scalar('''INSERT INTO class_sessions(class_id,session_date,start_time,end_time,lecturer_id,status,room_id)
            OUTPUT INSERTED.id VALUES(:class,'2026-09-15','19:00','20:30',:staff,'COMPLETED',
                (SELECT default_room_id FROM classes WHERE id=:class))''',
            {'class':scope['class'],'staff':scope['lecturer']})
        db.session.commit()
    confirm(client,scope)
    response=client.put(path(scope,suffix=f'/sessions/{other}'),headers=scope['headers'],json=work(actualStart='19:00',actualEnd='20:30'))
    assert response.status_code==409


@pytest.mark.parametrize('role',['lecturer','assistant'])
def test_personal_payroll_only_own_staff_and_no_write(app,client,payroll_scope,users,auth_header,role):
    scope=payroll_scope
    confirm(client,scope)
    confirm(client,scope,'assistant',status='ABSENT',actualStart=None,actualEnd=None,reason='Personal leave')
    with app.app_context():
        db.session.execute(text("""
            INSERT INTO role_permissions (role_id, resource_id, action_code, effect)
            SELECT u.role_id, pr.id, 'VIEW', 'DENY'
            FROM users u CROSS JOIN permission_resources pr
            WHERE u.id=:user_id AND pr.code='CENTER_ADMINISTRATION'
        """), {'user_id': users[role]})
        db.session.commit()
    result=client.get(API+f'/staff/payroll?month={MONTH}',headers=auth_header(users[role]))
    assert result.status_code==200
    data=result.get_json()
    assert data['staff']['id']==scope[role]
    assert data['payroll']['monthHours']==(1.5 if role=='lecturer' else 0)
    assert all(not session['canConfirm'] for session in data['sessions'])
    assert data['substituteSessions']==[]
    other_role='assistant' if role=='lecturer' else 'lecturer'
    assert client.get(path(scope,other_role),headers=auth_header(users[role])).status_code==403
    assert client.put(path(scope,suffix=f"/sessions/{scope['session']}"),headers=auth_header(users[role]),json=work()).status_code==403


@pytest.mark.parametrize('role',['student','manager'])
def test_personal_salary_route_rejects_other_roles(client,payroll_scope,users,auth_header,role):
    assert client.get(API+f'/staff/payroll?month={MONTH}',headers=auth_header(users[role])).status_code==403


@pytest.mark.parametrize('month',['2026-13','no-month','2026-9','1999-01','2101-01'])
def test_month_validation(client,payroll_scope,month):
    assert client.get(API+f'/manager/payroll?month={month}',headers=payroll_scope['headers']).status_code in (400,422)


def test_legacy_session_payroll_is_preserved(app,client,payroll_scope):
    scope=payroll_scope
    with app.app_context():
        db.session.execute(text('''INSERT INTO staff_payrolls(staff_id,payroll_month,session_count,rate_per_session,
            total_amount,status) VALUES(:id,'2026-09-01',8,250000,2000000,'APPROVED')'''),{'id':scope['lecturer']})
        db.session.commit()
    row=client.get(path(scope),headers=scope['headers']).get_json()['payroll']
    assert row['legacy'] and row['locked'] and row['pay']==2000000 and not row['canPay']
    assert client.put(path(scope,suffix=f"/sessions/{scope['session']}"),headers=scope['headers'],json=work()).status_code==409
    assert client.post(path(scope,suffix='/pay'),headers=scope['headers'],json=payment()).status_code==409
    with app.app_context():
        assert scalar('SELECT total_amount FROM staff_payrolls')==2000000
        assert scalar('SELECT calculation_basis FROM staff_payrolls')=='SESSION'


@pytest.mark.parametrize('change',["start_time='17:00'","session_date='2026-09-16'","status='CANCELLED'","assistant_id=NULL"])
def test_reviewed_shift_provenance_cannot_be_rewritten(app,client,payroll_scope,change):
    scope=payroll_scope
    confirm(client,scope)
    with app.app_context():
        with pytest.raises(DBAPIError):
            db.session.execute(text(f'UPDATE class_sessions SET {change} WHERE id=:id'),{'id':scope['session']})
            db.session.commit()
        db.session.rollback()
        assert scalar('SELECT actual_minutes FROM staff_work_logs')==90
