"""Measure real, read-only portal latency and CORS without printing private data."""
import json
from pathlib import Path
import sys
from time import perf_counter
from urllib.request import Request,urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from flask_jwt_extended import create_access_token
from sqlalchemy import event,text
from app import create_app
from app.extensions import db
from app.models import User

with create_app().app_context():
    uid=db.session.execute(text("""SELECT TOP 1 u.id FROM users u JOIN roles r ON r.id=u.role_id
        WHERE r.code='STUDENT_PARENT' AND u.status='ACTIVE' AND u.deleted_at IS NULL ORDER BY u.id""")).scalar_one()
    user=db.session.get(User,uid)
    token=create_access_token(identity=user,additional_claims={'ver':user.auth_version})
    db.session.rollback()
    timings=[]
    def before(conn,cursor,statement,parameters,context,executemany):
        context._profile_start=perf_counter()
    def after(conn,cursor,statement,parameters,context,executemany):
        timings.append({'seconds':round(perf_counter()-context._profile_start,4),
                        'query':' '.join(statement.split())[:125]})
    event.listen(db.engine,'before_cursor_execute',before)
    event.listen(db.engine,'after_cursor_execute',after)
    started=perf_counter()
    from app.services.student_portal_service import bootstrap
    user=db.session.get(User,uid)
    result=bootstrap(actor=user)
    print(json.dumps({'direct_seconds':round(perf_counter()-started,3),
        'slowest_queries':sorted(timings,key=lambda x:x['seconds'],reverse=True)[:8]}),flush=True)
    db.session.rollback()
    request=Request('http://127.0.0.1:8000/api/v1/student-portal/bootstrap',headers={
        'Authorization':'Bearer '+token,'Origin':'http://127.0.0.1:5173'})
    for attempt in range(3):
        start=perf_counter()
        with urlopen(request,timeout=20) as response:
            data=json.load(response)
            print(json.dumps({'attempt':attempt+1,'status':response.status,'seconds':round(perf_counter()-start,3),
                'cors':response.headers.get('Access-Control-Allow-Origin'),
                'students':len(data['hocVien']),'sessions':len(data['lichHoc'])}),flush=True)
