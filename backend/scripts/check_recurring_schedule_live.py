"""Read-only checks of recurring calendars with existing role-scoped accounts."""
from datetime import date
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from flask_jwt_extended import create_access_token
from sqlalchemy import text
from app import create_app
from app.extensions import db
from app.models import User
from run_recipient_workflow_tests import fingerprints


def request(path,token):
    with urlopen(Request('http://127.0.0.1:8000/api/v1'+path,headers={'Authorization':'Bearer '+token}),timeout=30) as response:
        assert response.status==200
        return json.load(response)


with create_app().app_context():
    before=fingerprints(db.engine)
    tokens={}
    for role in ('MANAGER','LECTURER','STUDENT_PARENT'):
        uid=db.session.execute(text('''SELECT TOP 1 u.id FROM users u JOIN roles r ON r.id=u.role_id
            WHERE r.code=:role AND u.status='ACTIVE' AND u.deleted_at IS NULL ORDER BY u.id'''),{'role':role}).scalar_one()
        user=db.session.get(User,uid)
        tokens[role]=create_access_token(identity=user,additional_claims={'ver':user.auth_version})
    rules={str(r.id):r for r in db.session.execute(text('''SELECT s.id,s.class_id,s.session_date,s.start_time,s.end_time,s.status
        FROM class_sessions s WHERE EXISTS(SELECT 1 FROM audit_logs a WHERE a.entity_name='recurring_class_sessions' AND a.entity_id=s.id)'''))}
    db.session.rollback()
    summary=[]
    for month,end in (('2026-12-01','2026-12-31'),('2027-01-01','2027-01-31')):
        manager=request('/manager/schedule?start='+month+'&end='+end,tokens['MANAGER'])['items']
        lecturer=request('/lecturer/sessions?date='+month+'&end='+end,tokens['LECTURER'])
        assert manager and lecturer
        manager_ids={s['id'] for s in manager}
        assert all(s['id'] in manager_ids for s in lecturer)
        for session in manager:
            original=rules[session['id']]
            assert session['iso']==original.session_date.isoformat()
            assert session['time']==f'{original.start_time:%H:%M}-{original.end_time:%H:%M}'
            assert session['status']=='upcoming' and original.status=='SCHEDULED'
        summary.append({'month':month[:7],'manager_sessions':len(manager),'lecturer_sessions':len(lecturer)})
    student=request('/student-portal/bootstrap',tokens['STUDENT_PARENT'])
    assert {'2026-12','2027-01'} <= {s['ngay'][:7] for s in student['lichHoc'] if s['trangThai']=='sapHoc'}
    assert all(s['trangThai']=='sapHoc' for s in student['lichHoc'] if s['ma'].split('-')[0] in rules)
    assert any(s['ngay']>=date.today().isoformat() and s['trangThai']=='sapHoc' for s in student['lichHoc'])
    assert fingerprints(db.engine)==before
    print(json.dumps({'calendar_checks':summary,'student_next_month_and_year':True,
        'generated_sessions_still_planned':len(rules),'business_data_unchanged_by_reads':True}))
