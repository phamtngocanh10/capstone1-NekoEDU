"""Maintain planned meetings from class weekly rules without inventing outcomes.

Generation ownership and effective rule snapshots live in the existing audit log.
Only untouched future meetings owned by this service may follow a changed rule.
Manually changed, cancelled, completed, attended, billed or staff-reviewed meetings are preserved.
Reads of calendars never write to the database.
"""
from datetime import date, datetime, timedelta
import json
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.common.errors import ConflictError
from app.extensions import db
from app.models import AuditAction, AuditLog
from app.services.data_context import actual_import

TZ = ZoneInfo('Asia/Ho_Chi_Minh')
RULE_ENTITY = 'recurring_schedule_rules'
SESSION_ENTITY = 'recurring_class_sessions'


def lock_recurring_schedules():
    result = db.session.execute(text('''DECLARE @result int;
        EXEC @result=sys.sp_getapplock @Resource=N'NEKO_EDU_recurring_schedules',
            @LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=15000;
        SELECT @result;''')).scalar_one()
    if result < 0:
        raise ConflictError('Lịch định kỳ đang được cập nhật. Vui lòng thử lại.')


def _json(value):
    return value.isoformat() if hasattr(value, 'isoformat') else value


def _snapshot(rule):
    return {key:_json(rule[key]) for key in ('class_id','day_of_week','start_time','end_time',
        'room_id','lecturer_id','assistant_id','start_date','end_date')}


def _session_snapshot(session):
    return {key:_json(session[key]) for key in ('class_id','session_date','start_time','end_time',
        'room_id','lecturer_id','assistant_id')}


def _audit(entity, entity_id, value, actor=None, action=AuditAction.CREATE):
    db.session.add(AuditLog(actor_user_id=actor.id if actor else None,action=action,
        entity_name=entity,entity_id=entity_id,new_data=value))


def sync_recurring_sessions(*, actor=None, as_of=None, class_id=None, commit=True, dry_run=False):
    """Fill rules through each class end date; all inserted rows stay SCHEDULED.

    On the first run, the supplied snapshot's close date is the earliest safe
    continuation boundary. Without an import we begin today. Thereafter each
    rule retains its own effective date, so a rule change never rewrites history.
    """
    today = as_of or datetime.now(TZ).date()
    if not dry_run:
        lock_recurring_schedules()
    imported = actual_import()
    initial_start = imported['data_as_of'] + timedelta(days=1) if imported else today
    classes = db.session.execute(text('''SELECT c.*,r.status AS room_status
        FROM classes c JOIN rooms r ON r.id=c.default_room_id
        WHERE (:cid IS NULL OR c.id=:cid) ORDER BY c.id'''),{'cid':class_id}).mappings().all()
    rules = db.session.execute(text('''SELECT s.*,c.lecturer_id,c.assistant_id,c.start_date,c.end_date,
        c.status AS class_status,r.status AS room_status FROM class_schedules s
        JOIN classes c ON c.id=s.class_id JOIN rooms r ON r.id=s.room_id
        WHERE (:cid IS NULL OR c.id=:cid) ORDER BY c.id,s.id'''),{'cid':class_id}).mappings().all()
    metadata = db.session.execute(text('''SELECT entity_name,entity_id,new_data FROM audit_logs
        WHERE entity_name IN (:rules,:sessions) ORDER BY id'''),
        {'rules':RULE_ENTITY,'sessions':SESSION_ENTITY}).mappings().all()
    rule_state, origins = {}, {}
    for row in metadata:
        value = json.loads(row['new_data']) if isinstance(row['new_data'],str) else row['new_data']
        if row['entity_name'] == RULE_ENTITY:
            rule_state[row['entity_id']] = value
        else:
            origins[row['entity_id']] = value
    existing = [dict(r) for r in db.session.execute(text('''SELECT s.*,
        CASE WHEN EXISTS(SELECT 1 FROM attendances a WHERE a.session_id=s.id) THEN 1 ELSE 0 END AS marked,
        CASE WHEN EXISTS(SELECT 1 FROM tuition_cycle_sessions b WHERE b.session_id=s.id) THEN 1 ELSE 0 END AS billed,
        CASE WHEN EXISTS(SELECT 1 FROM staff_work_logs w WHERE w.session_id=s.id) THEN 1 ELSE 0 END AS staff_reviewed
        FROM class_sessions s WHERE (:cid IS NULL OR s.class_id=:cid) ORDER BY s.class_id,s.session_date,s.start_time'''),
        {'cid':class_id}).mappings()]
    current = {r['id']:r for r in rules if r['class_status'] in ('PLANNED','ONGOING')}
    result = {'created':0,'restored':0,'cancelled':0,'preserved':0,'rules_changed':0,'conflicts':[]}
    effective = {}
    changed = set()
    changed_fields = {}
    for rid,rule in current.items():
        snapshot = _snapshot(rule)
        previous = rule_state.get(rid)
        if previous is None:
            starts = max(rule['start_date'],initial_start)
        elif previous['rule'] != snapshot:
            starts = max(rule['start_date'],today)
            changed.add(rid)
            changed_fields[rid] = {k for k in snapshot if snapshot[k] != previous['rule'].get(k)}
        else:
            starts = date.fromisoformat(previous['effective_from'])
        effective[rid] = starts
        if previous is None or previous['rule'] != snapshot:
            result['rules_changed'] += 1
            if not dry_run:
                _audit(RULE_ENTITY,rid,{'rule':snapshot,'effective_from':starts.isoformat()},actor,
                    AuditAction.UPDATE if previous else AuditAction.CREATE)
    # Keep cancellations and individually changed meetings as occurrence tombstones.
    existing_ids = {s['id'] for s in existing}
    owned_occurrences = {(o['rule_id'],o['date']) for sid,o in origins.items() if sid in existing_ids}
    for session in existing:
        origin = origins.get(session['id'])
        if not origin:
            continue
        rule = current.get(origin['rule_id'])
        if rule is not None and origin['rule_id'] not in changed:
            continue
        if rule is not None and changed_fields.get(origin['rule_id'],set()) <= {'lecturer_id','assistant_id'}:
            # Staff assignment already updates dated meetings from its explicit
            # effective date. The class header alone must not move that date.
            continue
        if (session['session_date'] < today or session['status'] != 'SCHEDULED'
                or session['marked'] or session['billed'] or session['staff_reviewed'] or session['note']
                or _session_snapshot(session) != origin['session']):
            result['preserved'] += 1
            continue
        # A room/staff-only edit can update the same stable meeting ID. A weekday
        # change cancels old occurrences and creates meetings on the new weekday.
        if rule is not None and (session['session_date'].isoweekday()==rule['day_of_week']
                and rule['start_date'] <= session['session_date'] <= rule['end_date']):
            desired = {**session,**{k:rule[k] for k in ('start_time','end_time','room_id','lecturer_id','assistant_id')}}
            if not dry_run:
                from app.services.session_service import _ensure_no_session_conflicts
                _ensure_no_session_conflicts(session['class_id'],desired,exclude_session_id=session['id'])
                db.session.execute(text('''UPDATE class_sessions SET start_time=:start_time,end_time=:end_time,
                    room_id=:room_id,lecturer_id=:lecturer_id,assistant_id=:assistant_id WHERE id=:id'''),desired)
                _audit(SESSION_ENTITY,session['id'],{**origin,'session':_session_snapshot(desired)},actor,AuditAction.UPDATE)
            session.update(desired)
        else:
            result['cancelled'] += 1
            if not dry_run:
                db.session.execute(text("UPDATE class_sessions SET status='CANCELLED',note=N'Lịch định kỳ đã thay đổi' WHERE id=:id"),{'id':session['id']})
                _audit('class_sessions',session['id'],{'status':'CANCELLED','reason':'Lịch định kỳ đã thay đổi'},actor,AuditAction.UPDATE)
                _audit(SESSION_ENTITY,session['id'],{**origin,'superseded':True},actor,AuditAction.UPDATE)
            origins[session['id']]={**origin,'superseded':True}
            session['status']='CANCELLED'
    # A changed weekday makes new dates valid; prior owned dates remain suppressed.
    keys = {(s['class_id'],s['session_date'],s['start_time']) for s in existing}
    by_key = {(s['class_id'],s['session_date'],s['start_time']):s for s in existing}
    occupied_days = {(s['class_id'],s['session_date']) for s in existing if s['id'] not in origins}
    # Adopt untouched regular meetings created by the existing class-create UI.
    # Imported outcomes and explicit one-off edits are never adopted.
    for session in existing:
        if (session['id'] in origins or session['session_date'] < today or session['status'] != 'SCHEDULED'
                or session['marked'] or session['billed'] or session['staff_reviewed'] or session['note']):
            continue
        rule = next((r for r in current.values() if r['class_id']==session['class_id']
                     and r['day_of_week']==session['session_date'].isoweekday()
                     and all(r[k]==session[k] for k in ('start_time','end_time','room_id','lecturer_id','assistant_id'))),None)
        if rule is not None and not dry_run:
            _audit(SESSION_ENTITY,session['id'],{'rule_id':rule['id'],'date':session['session_date'].isoformat(),
                'session':_session_snapshot(session)},actor)
    from app.services.session_service import _ensure_no_session_conflicts
    for rid,rule in current.items():
        if rule['room_status'] != 'AVAILABLE':
            result['conflicts'].append({'class_id':rule['class_id'],'rule_id':rid,'reason':'Phòng không khả dụng'})
            continue
        day = effective[rid]
        day += timedelta(days=(rule['day_of_week']-day.isoweekday()) % 7)
        while day <= rule['end_date']:
            key = (rule['class_id'],day,rule['start_time'])
            prior = by_key.get(key)
            if (prior and day >= today and prior['status']=='CANCELLED' and not prior['billed'] and not prior['marked'] and not prior['staff_reviewed']
                    and origins.get(prior['id'],{}).get('superseded')):
                # Returning to an earlier weekly slot may reuse its stable ID.
                # Only cancellations made by this reconciler are eligible.
                desired={**prior,**{k:rule[k] for k in ('start_time','end_time','room_id','lecturer_id','assistant_id')}}
                _ensure_no_session_conflicts(rule['class_id'],desired,exclude_session_id=prior['id'])
                result['restored'] += 1
                if not dry_run:
                    db.session.execute(text('''UPDATE class_sessions SET status='SCHEDULED',note=NULL,
                        room_id=:room_id,lecturer_id=:lecturer_id,assistant_id=:assistant_id,end_time=:end_time WHERE id=:id'''),desired)
                    _audit(SESSION_ENTITY,prior['id'],{'rule_id':rid,'date':day.isoformat(),'session':_session_snapshot(desired)},actor,AuditAction.UPDATE)
                    _audit('class_sessions',prior['id'],{'status':'SCHEDULED','reason':'Khôi phục lịch định kỳ'},actor,AuditAction.UPDATE)
                prior['status']='SCHEDULED'
            if key not in keys and (rid,day.isoformat()) not in owned_occurrences and (rule['class_id'],day) not in occupied_days:
                value = {key:rule[key] for key in ('class_id','start_time','end_time','room_id','lecturer_id','assistant_id')}
                value['session_date'] = day
                try:
                    _ensure_no_session_conflicts(rule['class_id'],value)
                except ConflictError as error:
                    result['conflicts'].append({'class_id':rule['class_id'],'date':day.isoformat(),'reason':error.message})
                    day += timedelta(days=7)
                    continue
                result['created'] += 1
                if not dry_run:
                    sid = db.session.execute(text('''SET NOCOUNT ON; DECLARE @ids TABLE(id BIGINT);
                        INSERT INTO class_sessions(class_id,session_date,start_time,end_time,room_id,lecturer_id,assistant_id,status)
                        OUTPUT INSERTED.id INTO @ids VALUES(:class_id,:session_date,:start_time,:end_time,:room_id,:lecturer_id,:assistant_id,'SCHEDULED');
                        SET NOCOUNT OFF; SELECT id FROM @ids;'''),value).scalar_one()
                    _audit(SESSION_ENTITY,sid,{'rule_id':rid,'date':day.isoformat(),'session':_session_snapshot(value)},actor)
                keys.add(key)
            day += timedelta(days=7)
    if not dry_run:
        from app.services.foreign_teaching_service import sync_active_segments
        result['foreign_teaching'] = sync_active_segments(commit=False)
        if commit:
            db.session.commit()
        else:
            db.session.flush()
    return result
