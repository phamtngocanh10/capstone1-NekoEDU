"""Foreign thirty-minute support is a read scope, never primary class ownership.

Uses conftest's verified disposable test database. No production mutations.
"""
from sqlalchemy import text

from app.extensions import db
from app.models import StaffProfile
from test_integration_lecturer import workflow, insert, scores

PREFIX = '/api/v1'


def foreign_plan(app, users, flow, *, active=False):
    with app.app_context():
        foreign = db.session.query(StaffProfile).filter_by(user_id=flow['outsider']).one().id
        schedule = db.session.execute(text('SELECT TOP 1 id FROM class_schedules WHERE class_id=:id'), {'id': flow['class_id']}).scalar_one()
        plan = insert('foreign_teaching_plans', dict(plan_code='TEST-FOREIGN-SCOPE', effective_from=flow['now'].date(),
            status='ACTIVE' if active else 'DRAFT', created_by=users['manager']))
        rule = insert('foreign_teaching_rules', dict(plan_id=plan, class_id=flow['class_id'], schedule_id=schedule,
            staff_id=foreign, start_time='17:30', end_time='18:00'))
        if active:
            insert('foreign_session_segments', dict(assignment_id=rule, session_id=flow['future'], staff_id=foreign,
                start_time='17:30', end_time='18:00', status='PLANNED'))
        db.session.commit()
    return {'staff': foreign, 'plan': plan, 'rule': rule}


def test_foreign_draft_does_not_assign_classes_or_read_roster(app, client, users, auth_header, workflow):
    foreign_plan(app, users, workflow)
    headers = auth_header(workflow['outsider'])
    assert client.get(f'{PREFIX}/lecturer/classes', headers=headers).json == []
    assert client.get(f"{PREFIX}/lecturer/classes/{workflow['class_id']}/students", headers=headers).status_code == 403
    assert client.get(f"{PREFIX}/lecturer/sessions/{workflow['future']}", headers=headers).status_code == 403


def test_foreign_calendar_and_class_are_thirty_minutes_primary_remains_ninety(app, client, users, auth_header, workflow):
    foreign_plan(app, users, workflow, active=True)
    foreign = auth_header(workflow['outsider'])
    primary = auth_header(users['lecturer'])
    classes = client.get(f'{PREFIX}/lecturer/classes', headers=foreign)
    assert classes.status_code == 200, classes.json
    assert len(classes.json) == 1 and classes.json[0]['id'] == str(workflow['class_id'])
    assert classes.json[0]['foreignSupport'] is True
    assert classes.json[0]['canEdit'] is False and classes.json[0]['canTakeAttendance'] is False
    assert classes.json[0]['time'] == '17:30-18:00'
    session = client.get(f"{PREFIX}/lecturer/sessions/{workflow['future']}", headers=foreign)
    assert session.status_code == 200, session.json
    assert session.json['id'] == str(workflow['future']) and session.json['time'] == '17:30-18:00'
    assert session.json['primaryTime'] == '17:00-18:30' and session.json['foreignSupport'] is True
    assert session.json['canTakeAttendance'] is False
    roster = client.get(f"{PREFIX}/lecturer/classes/{workflow['class_id']}/students", headers=foreign)
    assert roster.status_code == 200 and {r['id'] for r in roster.json} == set(map(str, workflow['students']))
    primary_session = client.get(f"{PREFIX}/lecturer/sessions/{workflow['future']}", headers=primary)
    assert primary_session.status_code == 200 and primary_session.json['time'] == '17:00-18:30'
    assert primary_session.json['foreignSupport'] is False
    with app.app_context():
        row = db.session.execute(text('SELECT start_time,end_time FROM class_sessions WHERE id=:id'), {'id': workflow['future']}).one()
        assert row.start_time.strftime('%H:%M') == '17:00' and row.end_time.strftime('%H:%M') == '18:30'


def test_foreign_support_cannot_write_primary_attendance_grades_comments(app, client, users, auth_header, workflow):
    foreign_plan(app, users, workflow, active=True)
    headers = auth_header(workflow['outsider'])
    cid, sid = workflow['class_id'], workflow['future']
    assert client.get(f'{PREFIX}/lecturer/sessions/{sid}/attendance', headers=headers).status_code == 403
    assert client.put(f'{PREFIX}/lecturer/sessions/{sid}/attendance', headers=headers, json={'records': []}).status_code == 403
    assert client.get(f'{PREFIX}/lecturer/classes/{cid}/grades', headers=headers).status_code == 200
    assert client.put(f'{PREFIX}/lecturer/classes/{cid}/grades', headers=headers,
        json={'test': 'Foreign scope test', 'status': 'draft', 'rows': scores(workflow)}).status_code == 403
    assert client.get(f'{PREFIX}/lecturer/classes/{cid}/comments', headers=headers).status_code == 200
    assert client.post(f'{PREFIX}/lecturer/comments', headers=headers,
        json={'classId': str(cid), 'studentId': str(workflow['students'][0]), 'text': 'Not authorized'}).status_code == 403


def test_cancelled_foreign_segment_revokes_only_foreign_read_scope(app, client, users, auth_header, workflow):
    foreign_plan(app, users, workflow, active=True)
    with app.app_context():
        db.session.execute(text("UPDATE foreign_session_segments SET status='CANCELLED' WHERE session_id=:id"), {'id': workflow['future']})
        db.session.commit()
    headers = auth_header(workflow['outsider'])
    assert client.get(f'{PREFIX}/lecturer/classes', headers=headers).json == []
    assert client.get(f"{PREFIX}/lecturer/sessions/{workflow['future']}", headers=headers).status_code == 403
    primary = client.get(f"{PREFIX}/lecturer/sessions/{workflow['future']}", headers=auth_header(users['lecturer']))
    assert primary.status_code == 200 and primary.json['time'] == '17:00-18:30'
