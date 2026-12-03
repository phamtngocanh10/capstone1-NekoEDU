"""Manager review of balanced foreign support, using only conftest's test DB."""
from collections import Counter
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.extensions import db
from app.models import StaffPosition, StaffProfile
from test_integration_lecturer import insert, workflow

PREFIX = '/api/v1'
PLANS = f'{PREFIX}/manager/foreign-teaching/plans'


@pytest.fixture
def planning(app, users, create_staff, workflow):
    """Parallel lessons exercise the planner's three-teacher capacity limit."""
    teacher_users = [create_staff(f'foreign_plan_{i}', StaffPosition.LECTURER, f'GVNN{i:02d}')
                     for i in range(1, 4)]
    effective = workflow['now'].date()
    # Always use a complete future Monday/Thursday week, even on a Monday.
    monday = effective + timedelta(days=7 - effective.weekday())
    with app.app_context():
        teachers = [db.session.query(StaffProfile).filter_by(user_id=uid).one().id
                    for uid in teacher_users]
        native = db.session.execute(text('SELECT * FROM classes WHERE id=:id'),
                                    {'id': workflow['class_id']}).mappings().one()
        classes = [workflow['class_id']]
        for index in range(2, 16):
            classes.append(insert('classes', dict(
                class_code=f'FPLAN-{index:02d}', name=f'Foreign planner class {index:02d}',
                course_id=workflow['course'], lecturer_id=native['lecturer_id'],
                assistant_id=native['assistant_id'], default_room_id=native['default_room_id'],
                max_students=20, start_date=native['start_date'], end_date=native['end_date'],
                status='ONGOING')))
        # Public rule edits require positive schedule IDs; the shared reset can
        # otherwise make the first identity zero.
        db.session.execute(text('DELETE FROM class_schedules WHERE class_id=:id'),
                           {'id': workflow['class_id']})
        db.session.execute(text("DBCC CHECKIDENT ('dbo.class_schedules', RESEED, 20) WITH NO_INFOMSGS"))
        schedules = {}
        future = {}
        for cid in classes:
            schedules[cid] = []
            for weekday in (1, 4):
                schedules[cid].append(insert('class_schedules', dict(
                    class_id=cid, day_of_week=weekday, start_time='17:00', end_time='18:30',
                    room_id=native['default_room_id'])))
            for offset in (0, 3, 7, 10):
                values = dict(class_id=cid, session_date=monday + timedelta(days=offset),
                              start_time='17:00', end_time='18:30', room_id=native['default_room_id'],
                              lecturer_id=native['lecturer_id'], assistant_id=native['assistant_id'],
                              status='SCHEDULED')
                if cid == workflow['class_id'] and offset == 0:
                    db.session.execute(text('UPDATE class_sessions SET session_date=:date WHERE id=:id'),
                                       {'date': values['session_date'], 'id': workflow['future']})
                    sid = workflow['future']
                else:
                    sid = insert('class_sessions', values)
                future[(cid, offset)] = sid
        db.session.execute(text('UPDATE class_sessions SET session_date=:date WHERE id=:id'),
                           {'date': monday - timedelta(days=14), 'id': workflow['past']})
        insert('tuition_invoices', dict(
            invoice_code='FPLAN-INVOICE', student_id=workflow['students'][0],
            class_id=workflow['class_id'], billing_month=effective.replace(day=1),
            base_amount=1000000, discount_amount=100000, final_amount=900000,
            paid_amount=0, due_date=effective + timedelta(days=15), status='UNPAID'))
        db.session.commit()
    return dict(workflow, classes=classes, schedules=schedules, teacher_users=teacher_users,
                teachers=teachers, effective=effective, monday=monday, future_sessions=future)


def create_plan(client, users, auth_header, planning):
    response = client.post(PLANS, headers=auth_header(users['manager']),
                           json={'effectiveFrom': planning['effective'].isoformat()})
    assert response.status_code == 201, response.get_json()
    return response.get_json()['plans'][0]


def activate(client, users, auth_header, plan, effective):
    return client.post(f"{PLANS}/{plan['id']}/activate", headers=auth_header(users['manager']),
                       json={'effectiveFrom': effective.isoformat()})


def primary_snapshot(app):
    with app.app_context():
        return {table: db.session.execute(text(f'SELECT * FROM {table} ORDER BY id')).all()
                for table in ('classes', 'class_schedules', 'class_sessions', 'tuition_invoices')}


def minutes(clock):
    hour, minute = map(int, clock.split(':'))
    return hour * 60 + minute


def test_plan_creates_fifteen_balanced_draft_rules_without_foreign_access(
        app, client, users, auth_header, planning):
    before = primary_snapshot(app)
    plan = create_plan(client, users, auth_header, planning)
    assert plan['status'] == 'DRAFT'
    assert plan['effectiveFrom'] == planning['effective'].isoformat()
    assert Counter(rule['staffId'] for rule in plan['assignments']) == dict.fromkeys(planning['teachers'], 5)
    assert Counter(rule['classId'] for rule in plan['assignments']) == dict.fromkeys(planning['classes'], 1)
    assert all(load['classCount'] == 5 and load['weeklyMinutes'] == 150 for load in plan['teacherLoads'])
    for rule in plan['assignments']:
        assert rule['scheduleId'] in planning['schedules'][rule['classId']]
        assert 17 * 60 <= minutes(rule['startTime']) < minutes(rule['endTime']) <= 18 * 60 + 30
        assert minutes(rule['endTime']) - minutes(rule['startTime']) == 30
    for uid in planning['teacher_users']:
        headers = auth_header(uid)
        assert client.get(f'{PREFIX}/lecturer/classes', headers=headers).get_json() == []
        assert client.get(f"{PREFIX}/lecturer/classes/{planning['class_id']}/students", headers=headers).status_code == 403
        assert client.get(f"{PREFIX}/lecturer/sessions/{planning['future']}", headers=headers).status_code == 403
    with app.app_context():
        assert db.session.execute(text('SELECT COUNT(*) FROM foreign_session_segments')).scalar_one() == 0
    assert primary_snapshot(app) == before


def test_activation_requires_manager_date_and_preserves_primary_lessons_and_invoice(
        app, client, users, auth_header, planning):
    plan = create_plan(client, users, auth_header, planning)
    before = primary_snapshot(app)
    url = f"{PLANS}/{plan['id']}/activate"
    manager = auth_header(users['manager'])
    assert client.post(url, headers=manager, json={}).status_code == 422
    assert client.post(url, headers=manager, json={
        'effectiveFrom': (planning['effective'] - timedelta(days=1)).isoformat()}).status_code == 400
    assert client.post(url, headers=auth_header(users['lecturer']), json={
        'effectiveFrom': planning['effective'].isoformat()}).status_code == 403
    with app.app_context():
        assert db.session.execute(text('SELECT status FROM foreign_teaching_plans WHERE id=:id'),
                                  {'id': plan['id']}).scalar_one() == 'DRAFT'
        assert db.session.execute(text('SELECT COUNT(*) FROM foreign_session_segments')).scalar_one() == 0
    active = activate(client, users, auth_header, plan, planning['effective'])
    assert active.status_code == 200, active.get_json()
    assert active.get_json()['plans'][0]['status'] == 'ACTIVE'
    with app.app_context():
        row = db.session.execute(text('SELECT approved_by,approved_at FROM foreign_teaching_plans WHERE id=:id'),
                                 {'id': plan['id']}).one()
        assert row.approved_by == users['manager'] and row.approved_at is not None
        segments = db.session.execute(text('''SELECT f.*,q.session_date,q.class_id,q.start_time AS primary_start,
            q.end_time AS primary_end,s.day_of_week FROM foreign_session_segments f
            JOIN class_sessions q ON q.id=f.session_id JOIN foreign_teaching_rules r ON r.id=f.assignment_id
            JOIN class_schedules s ON s.id=r.schedule_id WHERE f.status='PLANNED'
            ORDER BY f.staff_id,q.session_date,f.start_time''')).mappings().all()
        assert len(segments) == 30  # One of two weekly lessons, across two weeks.
        assert Counter(s['class_id'] for s in segments) == dict.fromkeys(planning['classes'], 2)
        for segment in segments:
            assert segment['session_date'].isoweekday() == segment['day_of_week']
            assert segment['primary_start'] <= segment['start_time'] < segment['end_time'] <= segment['primary_end']
            assert segment['end_time'].hour * 60 + segment['end_time'].minute - (
                segment['start_time'].hour * 60 + segment['start_time'].minute) == 30
        assert all(a['staff_id'] != b['staff_id'] or a['session_date'] != b['session_date']
                   or a['end_time'] <= b['start_time'] or b['end_time'] <= a['start_time']
                   for index, a in enumerate(segments) for b in segments[index + 1:])
        sample = dict(segments[0])
        uid = planning['teacher_users'][planning['teachers'].index(sample['staff_id'])]
    foreign = client.get(f"{PREFIX}/lecturer/sessions/{sample['session_id']}", headers=auth_header(uid))
    assert foreign.status_code == 200 and foreign.get_json()['foreignSupport'] is True
    assert foreign.get_json()['primaryTime'] == '17:00-18:30'
    assert minutes(foreign.get_json()['time'].split('-')[1]) - minutes(foreign.get_json()['time'].split('-')[0]) == 30
    primary = client.get(f"{PREFIX}/lecturer/sessions/{sample['session_id']}", headers=auth_header(users['lecturer']))
    assert primary.status_code == 200 and primary.get_json()['time'] == '17:00-18:30'
    assert primary_snapshot(app) == before


def test_draft_edit_selects_other_weekly_lesson_and_active_plan_is_immutable(
        app, client, users, auth_header, planning):
    plan = create_plan(client, users, auth_header, planning)
    rule = plan['assignments'][0]
    alternative = next(sid for sid in planning['schedules'][rule['classId']] if sid != rule['scheduleId'])
    body = {'staffId': rule['staffId'], 'scheduleId': alternative, 'startTime': '18:00'}
    url = f"{PLANS}/{plan['id']}/rules/{rule['id']}"
    edited = client.put(url, headers=auth_header(users['manager']), json=body)
    assert edited.status_code == 200, edited.get_json()
    changed = next(r for r in edited.get_json()['plans'][0]['assignments'] if r['id'] == rule['id'])
    assert changed['scheduleId'] == alternative and changed['startTime'] == '18:00' and changed['endTime'] == '18:30'
    with app.app_context():
        assert db.session.execute(text('SELECT COUNT(*) FROM foreign_session_segments')).scalar_one() == 0
    assert activate(client, users, auth_header, plan, planning['effective']).status_code == 200
    assert client.put(url, headers=auth_header(users['manager']), json=body).status_code == 409
    with app.app_context():
        weekdays = db.session.execute(text('''SELECT q.session_date FROM foreign_session_segments f
            JOIN class_sessions q ON q.id=f.session_id WHERE f.assignment_id=:id'''), {'id': rule['id']}).scalars().all()
        weekday = db.session.execute(text('SELECT day_of_week FROM class_schedules WHERE id=:id'),
                                     {'id': alternative}).scalar_one()
        assert len(weekdays) == 2 and all(day.isoweekday() == weekday for day in weekdays)


def test_draft_edit_rejects_overlap_and_outside_lesson_without_partial_change(
        client, users, auth_header, planning):
    plan = create_plan(client, users, auth_header, planning)
    rules = plan['assignments']
    target, other = next((a, b) for a in rules for b in rules
                         if a['id'] != b['id'] and a['dayOfWeek'] == b['dayOfWeek']
                         and a['staffId'] != b['staffId'] and a['startTime'] == b['startTime'])
    url = f"{PLANS}/{plan['id']}/rules/{target['id']}"
    manager = auth_header(users['manager'])
    base = {'staffId': target['staffId'], 'scheduleId': target['scheduleId']}
    assert client.put(url, headers=manager, json={**base, 'startTime': '18:15'}).status_code == 409
    assert client.put(url, headers=manager, json={**base, 'staffId': other['staffId'],
                                               'startTime': other['startTime']}).status_code == 409
    current = client.get(f'{PREFIX}/manager/foreign-teaching', headers=manager)
    assert current.status_code == 200 and current.get_json()['plans'][0]['assignments'] == rules


def test_create_rejects_history_or_missing_third_teacher_without_persisting_plan(
        app, client, users, auth_header, planning):
    manager = auth_header(users['manager'])
    assert client.post(PLANS, headers=manager, json={
        'effectiveFrom': (planning['effective'] - timedelta(days=1)).isoformat()}).status_code == 400
    with app.app_context():
        db.session.execute(text("UPDATE users SET status='INACTIVE' WHERE id=:id"),
                           {'id': planning['teacher_users'][2]})
        db.session.commit()
    assert client.post(PLANS, headers=manager, json={
        'effectiveFrom': planning['effective'].isoformat()}).status_code == 409
    with app.app_context():
        assert db.session.execute(text('SELECT COUNT(*) FROM foreign_teaching_plans')).scalar_one() == 0
        assert db.session.execute(text('SELECT COUNT(*) FROM foreign_teaching_rules')).scalar_one() == 0


def test_active_foreign_slots_continue_idempotently_and_cancel_changed_parent(
        app,client,users,auth_header,planning):
    from app.services.foreign_teaching_service import sync_active_segments
    from app.services.recurring_schedule_service import lock_recurring_schedules
    plan=create_plan(client,users,auth_header,planning)
    assert activate(client,users,auth_header,plan,planning['effective']).status_code==200
    before=primary_snapshot(app)
    with app.app_context():
        segment=db.session.execute(text("SELECT TOP 1 * FROM foreign_session_segments ORDER BY id")).mappings().one()
        sid=segment['session_id']
        db.session.execute(text('DELETE FROM foreign_session_segments WHERE id=:id'),{'id':segment['id']})
        db.session.commit()
        lock_recurring_schedules()
        result=sync_active_segments(commit=True)
        assert result['created']==1 and result['cancelled']==0
        lock_recurring_schedules()
        repeated=sync_active_segments(commit=True)
        assert repeated['created']==repeated['restored']==repeated['cancelled']==0
        assert db.session.execute(text("SELECT COUNT(*) FROM foreign_session_segments WHERE status='PLANNED'")).scalar_one()==30
    assert primary_snapshot(app)==before
    with app.app_context():
        db.session.execute(text("UPDATE class_sessions SET start_time='19:00',end_time='20:30' WHERE id=:id"),{'id':sid})
        db.session.commit()
        lock_recurring_schedules()
        changed=sync_active_segments(commit=True)
        assert changed['cancelled']==1
        assert db.session.execute(text("SELECT status FROM foreign_session_segments WHERE session_id=:sid"),{'sid':sid}).scalar_one()=='CANCELLED'


def test_active_foreign_slots_continue_idempotently_and_cancel_changed_parent(
        app,client,users,auth_header,planning):
    from app.services.foreign_teaching_service import sync_active_segments
    from app.services.recurring_schedule_service import lock_recurring_schedules
    plan=create_plan(client,users,auth_header,planning)
    assert activate(client,users,auth_header,plan,planning['effective']).status_code==200
    before=primary_snapshot(app)
    with app.app_context():
        segment=db.session.execute(text("SELECT TOP 1 * FROM foreign_session_segments ORDER BY id")).mappings().one()
        sid=segment['session_id']
        db.session.execute(text('DELETE FROM foreign_session_segments WHERE id=:id'),{'id':segment['id']})
        db.session.commit()
        lock_recurring_schedules()
        result=sync_active_segments(commit=True)
        assert result['created']==1 and result['cancelled']==0
        lock_recurring_schedules()
        repeated=sync_active_segments(commit=True)
        assert repeated['created']==repeated['restored']==repeated['cancelled']==0
        assert db.session.execute(text("SELECT COUNT(*) FROM foreign_session_segments WHERE status='PLANNED'")).scalar_one()==30
    assert primary_snapshot(app)==before
    with app.app_context():
        db.session.execute(text("UPDATE class_sessions SET start_time='19:00',end_time='20:30' WHERE id=:id"),{'id':sid})
        db.session.commit()
        lock_recurring_schedules()
        changed=sync_active_segments(commit=True)
        assert changed['cancelled']==1
        assert db.session.execute(text("SELECT status FROM foreign_session_segments WHERE session_id=:sid"),{'sid':sid}).scalar_one()=='CANCELLED'


def test_later_activation_replaces_only_future_segments(
        app, client, users, auth_header, planning):
    first = create_plan(client, users, auth_header, planning)
    assert activate(client, users, auth_header, first, planning['effective']).status_code == 200
    cutoff = planning['monday'] + timedelta(days=7)
    with app.app_context():
        earlier = db.session.execute(text('''SELECT f.* FROM foreign_session_segments f
            JOIN class_sessions q ON q.id=f.session_id WHERE q.session_date<:date ORDER BY f.id'''),
                                     {'date': cutoff}).all()
        assert len(earlier) == 15
    before = primary_snapshot(app)
    second = create_plan(client, users, auth_header, planning)
    response = activate(client, users, auth_header, second, cutoff)
    assert response.status_code == 200, response.get_json()
    assert response.get_json()['plans'][0]['effectiveFrom'] == cutoff.isoformat()
    assert [p['status'] for p in response.get_json()['plans'][:2]] == ['ACTIVE', 'SUPERSEDED']
    with app.app_context():
        assert db.session.execute(text('''SELECT f.* FROM foreign_session_segments f
            JOIN class_sessions q ON q.id=f.session_id WHERE q.session_date<:date ORDER BY f.id'''),
                                  {'date': cutoff}).all() == earlier
        counts = dict(db.session.execute(text('''SELECT f.status,COUNT(*) FROM foreign_session_segments f
            JOIN class_sessions q ON q.id=f.session_id WHERE q.session_date>=:date GROUP BY f.status'''),
                                         {'date': cutoff}).all())
        assert counts == {'CANCELLED': 15, 'PLANNED': 15}
        assert db.session.execute(text('SELECT COUNT(*) FROM foreign_session_segments WHERE session_id=:id'),
                                  {'id': planning['past']}).scalar_one() == 0
    assert primary_snapshot(app) == before
