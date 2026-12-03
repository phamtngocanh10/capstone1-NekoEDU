"""Read-only inventory of class bounds, weekly rules, and stored session coverage."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from app import create_app
from app.extensions import db
from run_recipient_workflow_tests import fingerprints

sys.stdout.reconfigure(encoding='utf-8')
with create_app().app_context():
    assert db.session.execute(text('SELECT DB_NAME()')).scalar_one() == 'NEKO_EDU'
    before = fingerprints(db.engine)
    classes = db.session.execute(text('''SELECT c.id,c.name,c.start_date,c.end_date,c.status,
        (SELECT MIN(s.session_date) FROM class_sessions s WHERE s.class_id=c.id) first_stored,
        (SELECT MAX(s.session_date) FROM class_sessions s WHERE s.class_id=c.id) last_stored,
        (SELECT COUNT(*) FROM class_sessions s WHERE s.class_id=c.id) stored,
        (SELECT COUNT(*) FROM class_schedules s WHERE s.class_id=c.id) weekly_rules
        FROM classes c ORDER BY c.id''')).mappings().all()
    schedules = db.session.execute(text('''SELECT class_id,day_of_week,start_time,end_time
        FROM class_schedules ORDER BY class_id,day_of_week,start_time''')).mappings().all()
    print(json.dumps({'classes':[dict(r) for r in classes], 'weekly_rules':[dict(r) for r in schedules]}, ensure_ascii=False, default=str))
    assert fingerprints(db.engine) == before
    print('Actual business tables unchanged: True')
