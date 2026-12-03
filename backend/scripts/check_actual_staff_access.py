"""Read-only verification of every real staff account, assignment and payroll scope.

Uses scoped test tokens, not passwords. Never prints tokens or student records.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BACKEND=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BACKEND))
from flask_jwt_extended import create_access_token
from sqlalchemy import event,text
from app import create_app
from app.extensions import db
from app.models import User
from activate_actual_staff import inventory,assignment_state
from run_recipient_workflow_tests import fingerprints
from package_handoff import protect_directory


@contextmanager
def read_only():
    engine=db.engine
    def guard(conn,cursor,statement,parameters,context,executemany):
        if not statement.lstrip().upper().startswith(('SELECT','WITH')):
            raise RuntimeError('Read probe attempted a SQL write')
    event.listen(engine,'before_cursor_execute',guard)
    try:
        yield
    finally:
        event.remove(engine,'before_cursor_execute',guard)
        db.session.rollback()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--ui-payload',action='store_true',help='Save first actual TA read payload privately for UI verification.')
    args=parser.parse_args()
    app=create_app()
    with app.app_context():
        staff=inventory()
        before=fingerprints(db.engine)
        assignments=assignment_state()
        accounts=[tuple(r) for r in db.session.execute(text('SELECT id,status,password_hash,auth_version FROM users ORDER BY id'))]
        client=app.test_client()
        results=[]
        checks=0
        ui_payload=None
        for row in staff:
            if row['account_status']!='ACTIVE':
                raise RuntimeError('Inactive actual staff account')
            user=db.session.get(User,row['user_id'])
            token=create_access_token(identity=user,additional_claims={'ver':user.auth_version})
            headers={'Authorization':'Bearer '+token}
            expected={str(r[0]) for r in db.session.execute(text("""SELECT c.id FROM classes c WHERE
                c.lecturer_id=:sid OR c.assistant_id=:sid OR EXISTS(SELECT 1 FROM class_sessions cs
                    WHERE cs.class_id=c.id AND (cs.lecturer_id=:sid OR cs.assistant_id=:sid))"""),{'sid':row['staff_id']})}
            def get(path,expected_status=200):
                nonlocal checks
                with read_only():
                    if args.live:
                        try:
                            with urlopen(Request('http://127.0.0.1:8000/api/v1'+path,headers=headers),timeout=30) as response:
                                status=response.status
                                body=json.load(response)
                        except HTTPError as error:
                            status=error.code
                            body=None
                    else:
                        response=client.get('/api/v1'+path,headers=headers)
                        status=response.status_code
                        body=response.get_json(silent=True)
                checks+=1
                if status!=expected_status:
                    raise RuntimeError(f"{row['username']}: {path} returned {status}, expected {expected_status}")
                return body
            get('/auth/me')
            if row['position']=='LECTURER':
                classes=get('/lecturer/classes')
                prefix='/lecturer'
            else:
                workspace=get('/assistant/workspace')
                classes=workspace['classes']
                prefix='/assistant'
            if {str(c['id']) for c in classes}!=expected:
                raise RuntimeError(row['username']+': API class list differs from actual assignments')
            for cid in expected:
                students=get(prefix+'/classes/'+cid+'/students')
            calendar_counts=[]
            for start,end in (('2026-12-01','2026-12-31'),('2027-01-01','2027-01-31')):
                sessions=get(prefix+'/sessions?date='+start+'&end='+end)
                if any(str(s['classId']) not in expected for s in sessions):
                    raise RuntimeError('Calendar contains an unassigned class')
                calendar_counts.append(len(sessions))
            own=get('/staff/payroll?month=2026-12')
            if args.ui_payload and prefix=='/assistant' and ui_payload is None:
                ui_payload={'workspace':workspace,'sessions':get('/assistant/sessions?date=2026-12-01&end=2026-12-31'),
                    'students':students if expected else [],'payroll':own}
            get('/manager/payroll?month=2026-12',403)
            get('/manager/payroll/2026-12/staff/'+str(row['staff_id']),403)
            get('/manager/accounts',403)
            foreign=db.session.execute(text('SELECT TOP 1 id FROM classes WHERE id NOT IN (SELECT class_id FROM class_sessions WHERE lecturer_id=:sid OR assistant_id=:sid) AND lecturer_id<>:sid AND (assistant_id IS NULL OR assistant_id<>:sid) ORDER BY id'),{'sid':row['staff_id']}).scalar_one_or_none()
            if foreign:
                get(prefix+'/classes/'+str(foreign)+'/students',403)
            results.append({'username':row['username'],'role':row['role_code'],'active':True,
                'classes':len(expected),'december_sessions':calendar_counts[0],
                'january_sessions':calendar_counts[1],'personal_payroll_available':isinstance(own,dict)})
        manager_id=db.session.execute(text("""SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
            WHERE u.username='mg01' AND r.code='MANAGER' AND u.status='ACTIVE' AND u.deleted_at IS NULL""")).scalar_one()
        manager=db.session.get(User,manager_id)
        headers={'Authorization':'Bearer '+create_access_token(identity=manager,additional_claims={'ver':manager.auth_version})}
        manager_checks=[]
        for month in ('2026-09','2026-12'):
            payroll=get('/manager/payroll?month='+month)
            native=[item for item in payroll['items'] if item['staffCode'].startswith('GVVN')]
            if len(native)!=5 or any(item['payModel']!='BASE_PLUS_EXTRA' or item['baseSalary']!=6000000
                    or item['extraRate']!=90000 or not item['defaultFromStart'] for item in native):
                raise RuntimeError('Confirmed center salary policy is missing on the running API')
            manager_checks.append({'month':month,'native_salary_policy_verified':True})
        foreign_plan=get('/manager/foreign-teaching')
        draft=next((p for p in foreign_plan['plans'] if p['status']=='DRAFT'),None)
        if draft is None or len(draft['assignments'])!=15 or any(t['classCount']!=5 or t['weeklyMinutes']!=150 for t in draft['teacherLoads']):
            raise RuntimeError('Reviewed foreign draft does not cover all real classes evenly')
        get('/manager/ledger')
        after_accounts=[tuple(r) for r in db.session.execute(text('SELECT id,status,password_hash,auth_version FROM users ORDER BY id'))]
        if fingerprints(db.engine)!=before or assignment_state()!=assignments or after_accounts!=accounts:
            raise RuntimeError('Actual business/account/assignment data changed during probes')
        payload_path=None
        if ui_payload is not None:
            output=BACKEND/'.local-backups'/('assistant-ui-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
            output.mkdir(exist_ok=False)
            protect_directory(output)
            payload_path=output/'payload.json'
            payload_path.write_text(json.dumps(ui_payload,ensure_ascii=False,default=str),encoding='utf-8')
        print(json.dumps({'ok':True,'live':args.live,'accounts':results,'api_checks':checks,
            'business_accounts_assignments_unchanged':True,'passwords_reset':0,
            'manager_payroll_checks':manager_checks,'foreign_draft_id':draft['id'],
            'ui_payload':str(payload_path) if payload_path else None},ensure_ascii=True))


if __name__=='__main__':
    main()
