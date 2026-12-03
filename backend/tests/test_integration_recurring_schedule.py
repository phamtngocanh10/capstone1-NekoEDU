"""Recurring plans across months, real calendar IDs, and immutable outcomes."""
from datetime import date, timedelta

from sqlalchemy import text

from app.extensions import db
from app.services import recurring_schedule_service as recurring
from test_integration_lecturer import workflow, insert


def sql(app, statement, params=None):
    with app.app_context():
        return db.session.execute(text(statement),params or {}).scalar_one()


def prepare(app, f):
    with app.app_context():
        db.session.execute(text("UPDATE classes SET start_date='2026-01-01',end_date='2027-01-31' WHERE id=:id"),{'id':f['class_id']})
        db.session.commit()


def run_sync(app, f, **kwargs):
    with app.app_context():
        return recurring.sync_recurring_sessions(class_id=f['class_id'],as_of=date(2026,11,30),**kwargs)


def test_recurs_across_month_and_year_without_changing_finances_or_marking_attendance(app,workflow):
    f=workflow; prepare(app,f)
    with app.app_context():
        before=[tuple(r) for r in db.session.execute(text('SELECT id,session_date,status,note FROM class_sessions ORDER BY id'))]
    first=run_sync(app,f)
    assert first['created']>0 and first['conflicts']==[]
    with app.app_context():
        rows=db.session.execute(text("SELECT id,session_date,status FROM class_sessions WHERE id NOT IN (:past,:future) ORDER BY session_date"),f).all()
        calendar_months=db.session.execute(text("""SELECT DISTINCT FORMAT(session_date,'yyyy-MM') FROM class_sessions
            WHERE class_id=:cid AND session_date BETWEEN '2026-11-30' AND '2027-01-31'"""),{'cid':f['class_id']}).scalars().all()
        assert set(calendar_months)=={'2026-11','2026-12','2027-01'}
        assert all(r.session_date.isoweekday()==1 and r.status=='SCHEDULED' for r in rows)
        assert all(date(2026,11,30)<=r.session_date<=date(2027,1,31) for r in rows)
        assert [tuple(r) for r in db.session.execute(text('SELECT id,session_date,status,note FROM class_sessions WHERE id IN (:past,:future) ORDER BY id'),f)]==before
        ids={r.id for r in rows}
    assert run_sync(app,f)['created']==0
    assert sql(app,'SELECT COUNT(*) FROM attendances')==0
    assert sql(app,'SELECT COUNT(*) FROM tuition_invoices')==0
    assert sql(app,'SELECT COUNT(*) FROM payments')==0
    assert sql(app,'SELECT COUNT(*) FROM class_sessions WHERE id NOT IN (:past,:future)',f)==len(ids)


def test_import_cutoff_continues_from_next_day_and_dry_run_is_read_only(app,workflow,monkeypatch):
    f=workflow; prepare(app,f)
    monkeypatch.setattr(recurring,'actual_import',lambda:{'data_as_of':date(2026,9,30)})
    original=sql(app,'SELECT COUNT(*) FROM class_sessions')
    plan=run_sync(app,f,dry_run=True)
    assert plan['created']>0
    assert sql(app,'SELECT COUNT(*) FROM class_sessions')==original
    assert sql(app,"SELECT COUNT(*) FROM audit_logs WHERE entity_name LIKE 'recurring_%'")==0
    assert run_sync(app,f)['created']==plan['created']
    assert sql(app,"SELECT COUNT(*) FROM class_sessions WHERE session_date<'2026-10-01'")==0
    assert sql(app,"SELECT COUNT(*) FROM class_sessions WHERE session_date>='2026-10-01' AND session_date<'2026-11-01'")>0


def test_same_generated_session_is_visible_to_manager_lecturer_and_student_and_cancel_stays_cancelled(app,client,users,auth_header,workflow):
    f=workflow; prepare(app,f); run_sync(app,f)
    with app.app_context():
        row=db.session.execute(text("SELECT TOP 1 id,session_date FROM class_sessions WHERE class_id=:id AND session_date>'2026-12-01' ORDER BY session_date"),{'id':f['class_id']}).one()
    day=row.session_date.isoformat(); sid=str(row.id)
    lecturer=client.get('/api/v1/lecturer/sessions?date='+day,headers=auth_header(users['lecturer']))
    assert lecturer.status_code==200 and any(s['id']==sid for s in lecturer.json)
    manager=client.get('/api/v1/manager/schedule?weekStart='+day,headers=auth_header(users['manager']))
    assert manager.status_code==200 and any(s['id']==sid for s in manager.json['items'])
    student=client.get('/api/v1/student-portal/bootstrap',headers=auth_header(users['student']))
    assert student.status_code==200 and any(s['ma']==sid+'-'+str(f['students'][0]) and s['trangThai']=='sapHoc' for s in student.json['lichHoc'])
    # A real ID supports the existing cancellation action; generation cannot undo it.
    from app.models import User
    from app.services.session_service import cancel_session
    with app.app_context():
        cancel_session(row.id,'Trung tâm nghỉ lễ',actor=db.session.get(User,users['manager']),ip_address=None)
    assert run_sync(app,f)['created']==0
    assert sql(app,'SELECT status FROM class_sessions WHERE id=:id',{'id':row.id})=='CANCELLED'
    assert sql(app,'SELECT COUNT(*) FROM class_sessions WHERE class_id=:id AND session_date=:day',{'id':f['class_id'],'day':row.session_date})==1


def test_rule_time_change_updates_only_untouched_future_plans(app,users,workflow):
    f=workflow; prepare(app,f); run_sync(app,f)
    with app.app_context():
        future=db.session.execute(text("SELECT id FROM class_sessions WHERE session_date>'2026-12-01' ORDER BY session_date")).scalars().all()
        db.session.execute(text("UPDATE class_sessions SET note=N'Ôn bài riêng',start_time='16:00',end_time='17:30' WHERE id=:id"),{'id':future[0]})
        db.session.execute(text("UPDATE class_sessions SET status='CANCELLED',note=N'Nghỉ lễ' WHERE id=:id"),{'id':future[1]})
        rid=db.session.execute(text('SELECT id FROM class_schedules WHERE class_id=:cid'),{'cid':f['class_id']}).scalar_one()
        db.session.commit()
    from app.models import User
    from app.services.schedule_service import update_class_schedule
    from datetime import time
    with app.app_context():
        update_class_schedule(rid,{'start_time':time(18),'end_time':time(19,30)},actor=db.session.get(User,users['manager']),ip_address=None)
    assert sql(app,'SELECT start_time FROM class_sessions WHERE id=:id',{'id':future[0]}).hour==16
    assert sql(app,'SELECT status FROM class_sessions WHERE id=:id',{'id':future[1]})=='CANCELLED'
    assert sql(app,'SELECT start_time FROM class_sessions WHERE id=:id',{'id':future[2]}).hour==18
    assert run_sync(app,f)['created']==0
    assert sql(app,'SELECT COUNT(*) FROM attendances')==0


def test_weekday_change_preserves_history_and_class_end_and_stopping_class_stops_plans(app,users,workflow):
    f=workflow; prepare(app,f); run_sync(app,f)
    with app.app_context():
        rid=db.session.execute(text('SELECT id FROM class_schedules WHERE class_id=:cid'),{'cid':f['class_id']}).scalar_one()
    from app.models import User
    from app.services.schedule_service import update_class_schedule
    with app.app_context():
        update_class_schedule(rid,{'day_of_week':3},actor=db.session.get(User,users['manager']),ip_address=None)
    assert sql(app,"SELECT COUNT(*) FROM class_sessions WHERE session_date>'2026-12-01' AND status='SCHEDULED' AND DATEPART(weekday,session_date)=4")>0
    assert sql(app,"SELECT COUNT(*) FROM class_sessions WHERE session_date>'2027-01-31'")==0
    assert sql(app,'SELECT status FROM class_sessions WHERE id=:id',{'id':f['past']})=='SCHEDULED'
    assert run_sync(app,f)['created']==0
    with app.app_context():
        update_class_schedule(rid,{'day_of_week':1},actor=db.session.get(User,users['manager']),ip_address=None)
    assert sql(app,"SELECT COUNT(*) FROM class_sessions WHERE session_date>'2026-12-01' AND status='SCHEDULED' AND DATEPART(weekday,session_date)=2")>0
    assert run_sync(app,f)['created']==0
    with app.app_context():
        db.session.execute(text("UPDATE classes SET status='COMPLETED' WHERE id=:id"),{'id':f['class_id']})
        db.session.commit()
    stopped=run_sync(app,f)
    assert stopped['created']==0
    assert sql(app,"SELECT COUNT(*) FROM class_sessions WHERE session_date>'2026-12-01' AND status='SCHEDULED'")==0


def test_dated_staff_assignment_is_not_applied_before_its_effective_date(app,users,workflow):
    f=workflow; prepare(app,f); run_sync(app,f)
    from app.models import User
    from app.services.management_service import assign_lecturer
    with app.app_context():
        original=db.session.execute(text('SELECT lecturer_id FROM classes WHERE id=:id'),{'id':f['class_id']}).scalar_one()
        replacement=db.session.execute(text('SELECT id FROM staff_profiles WHERE user_id=:id'),{'id':f['outsider']}).scalar_one()
        assign_lecturer(replacement,{'role':'lecturer','cls':'Workflow class','days':['T2'],'slot':'17:00-18:30',
            'start':date(2026,12,14)},db.session.get(User,users['manager']))
    run_sync(app,f)
    assert sql(app,"SELECT lecturer_id FROM class_sessions WHERE class_id=:id AND session_date='2026-12-07'",{'id':f['class_id']})==original
    assert sql(app,"SELECT lecturer_id FROM class_sessions WHERE class_id=:id AND session_date='2026-12-21'",{'id':f['class_id']})==replacement


def test_confirmed_staff_work_preserves_occurrence_during_weekly_rule_change(app,users,workflow):
    f=workflow; prepare(app,f); run_sync(app,f)
    with app.app_context():
        row=db.session.execute(text("""SELECT id,lecturer_id FROM class_sessions
            WHERE class_id=:cid AND session_date='2026-11-30'"""),{'cid':f['class_id']}).one()
        db.session.execute(text("""INSERT INTO staff_work_logs(staff_id,session_id,work_status,
            actual_start,actual_end,actual_minutes,reason,approved_by)
            VALUES(:staff,:session,'PRESENT','17:00','18:30',90,N'',:actor)"""),
            {'staff':row.lecturer_id,'session':row.id,'actor':users['manager']})
        db.session.execute(text("""UPDATE class_schedules SET start_time='18:00',end_time='19:30'
            WHERE class_id=:cid"""),{'cid':f['class_id']})
        db.session.commit()
    result=run_sync(app,f)
    assert result['preserved']>=1
    assert sql(app,'SELECT start_time FROM class_sessions WHERE id=:id',{'id':row.id}).hour==17
    assert sql(app,"SELECT start_time FROM class_sessions WHERE class_id=:cid AND session_date='2026-12-07'",{'cid':f['class_id']}).hour==18
