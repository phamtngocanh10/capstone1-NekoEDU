"""Manager-reviewed weekly foreign-teacher segments within existing lessons."""
from datetime import datetime, time, timedelta, timezone
from uuid import uuid4

from sqlalchemy import text
from app.common.errors import AppError, ConflictError, NotFoundError
from app.extensions import db
from app.services.operations_service import _audit, _json, _one, _rows, _scalar, _transaction

LOCAL=timezone(timedelta(hours=7))


def today():
    return datetime.now(LOCAL).date()


def _lock():
    result=_scalar('''DECLARE @r INT; EXEC @r=sys.sp_getapplock
        @Resource='NEKO_EDU_foreign_teaching',@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=15000;
        SELECT @r;''')
    if result<0:
        raise ConflictError('Lịch giáo viên nước ngoài đang được cập nhật. Vui lòng thử lại.')


def _clock(value):
    return value.strftime('%H:%M')


def _minutes(value):
    return value.hour*60+value.minute


def _time(value):
    if not 0<=value<1440:
        raise AppError('Khung giảng dạy phải nằm trong cùng ngày.')
    return time(value//60,value%60)


def _teachers():
    return _rows('''SELECT sp.id,sp.staff_code,u.full_name FROM staff_profiles sp JOIN users u ON u.id=sp.user_id
        WHERE sp.position='LECTURER' AND sp.staff_code LIKE 'GVNN%' AND sp.status='ACTIVE'
            AND u.status='ACTIVE' AND u.deleted_at IS NULL ORDER BY sp.staff_code''')


def _schedules():
    return _rows('''SELECT s.*,c.name AS class_name,c.start_date,c.end_date FROM class_schedules s
        JOIN classes c ON c.id=s.class_id WHERE c.status IN ('PLANNED','ONGOING') ORDER BY c.id,s.day_of_week,s.start_time''')


def _required_classes(schedules, effective):
    return {s['class_id'] for s in schedules if s['start_date'] <= effective <= s['end_date']}


def _assignment_view(rule, effective, reference):
    starts = max(effective, rule['start_date'])
    state = ('ended' if rule['class_status'] not in ('PLANNED', 'ONGOING') or rule['end_date'] < reference
             else 'upcoming' if starts > reference else 'current')
    return {'id':rule['id'],'classId':rule['class_id'],'className':rule['class_name'],
        'scheduleId':rule['schedule_id'],'staffId':rule['staff_id'],'teacherName':rule['teacher_name'],
        'dayOfWeek':rule['day_of_week'],'startTime':_clock(rule['start_time']),
        'endTime':_clock(rule['end_time']),'classStartDate':rule['start_date'],
        'teachingFrom':starts,'teachingUntil':rule['end_date'],'timing':state}


def catalog(*,actor):
    teachers=_teachers()
    schedules=_schedules()
    plans=[]
    for p in _rows('SELECT TOP 12 * FROM foreign_teaching_plans ORDER BY id DESC'):
        assignments=_rows('''SELECT r.*,c.name AS class_name,c.start_date,c.end_date,c.status AS class_status,
            u.full_name AS teacher_name,s.day_of_week
            FROM foreign_teaching_rules r JOIN classes c ON c.id=r.class_id JOIN class_schedules s ON s.id=r.schedule_id
            JOIN staff_profiles sp ON sp.id=r.staff_id JOIN users u ON u.id=sp.user_id
            WHERE r.plan_id=:id AND (:plan_status<>'DRAFT' OR c.status<>'CANCELLED') ORDER BY s.day_of_week,r.start_time,c.name''',{'id':p['id'],'plan_status':p['status']})
        reference=max(today(),p['effective_from'])
        views=[_assignment_view(r,p['effective_from'],reference) for r in assignments]
        assigned={r['class_id'] for r in assignments}
        required=_required_classes(schedules,reference)
        classes={s['class_id']:s for s in schedules}
        plans.append({'id':p['id'],'code':p['plan_code'],'effectiveFrom':p['effective_from'],'status':p['status'],
            'loadAsOf':reference,'assignments':views,
            'missingClasses':[{'id':cid,'name':classes[cid]['class_name']} for cid in sorted(required-assigned)],
            'upcomingClasses':[{'id':cid,'name':s['class_name'],'startDate':s['start_date']}
                for cid,s in classes.items() if s['start_date']>reference and cid not in assigned],
            'teacherLoads':[{'staffId':t['id'],'name':t['full_name'],
                'classCount':sum(r['staffId']==t['id'] and r['timing']=='current' for r in views),
                'weeklyMinutes':30*sum(r['staffId']==t['id'] and r['timing']=='current' for r in views),
                'upcomingClassCount':sum(r['staffId']==t['id'] and r['timing']=='upcoming' for r in views)} for t in teachers]})
    return _json({'today':today(),'teachers':[{'id':t['id'],'staffCode':t['staff_code'],'name':t['full_name']} for t in teachers],
        'classes':list({r['class_id']:{'id':r['class_id'],'name':r['class_name']} for r in schedules}.values()),
        'classSchedules':[{'id':r['id'],'classId':r['class_id'],'className':r['class_name'],'dayOfWeek':r['day_of_week'],
            'startTime':_clock(r['start_time']),'endTime':_clock(r['end_time'])} for r in schedules], 'plans':plans})


def _plan(ident):
    p=_one('SELECT * FROM foreign_teaching_plans WITH(UPDLOCK,HOLDLOCK) WHERE id=:id',{'id':ident})
    if p is None:
        raise NotFoundError('Không tìm thấy phương án phân công.')
    if p['status']!='DRAFT':
        raise ConflictError('Chỉ sửa phương án chưa kích hoạt. Hãy tạo phương án mới để thay đổi lịch đang áp dụng.')
    return p


def _occurrences(schedules,effective):
    sessions=_rows('''SELECT id,class_id,session_date,start_time,end_time,lecturer_id,assistant_id
        FROM class_sessions WHERE session_date>=:date AND status='SCHEDULED' ORDER BY session_date,start_time''',{'date':effective})
    occurrences={s['id']:[q for q in sessions if q['class_id']==s['class_id']
        and s['start_date']<=q['session_date']<=s['end_date']
        and q['session_date'].isoweekday()==s['day_of_week'] and q['start_time']==s['start_time']
        and q['end_time']==s['end_time']] for s in schedules}
    return sessions,occurrences


def _overlap(a,b):
    return a[0]==b[0] and a[1]<b[2] and a[2]>b[1]


def _expanded(rules,effective,*,validate=True):
    schedules={s['id']:s for s in _schedules() if s['end_date']>=effective}
    teachers={t['id'] for t in _teachers()}
    all_sessions,occurrences=_occurrences(list(schedules.values()),effective)
    expected=_required_classes(schedules.values(),effective)
    assigned={r['class_id'] for r in rules}
    if len(assigned)!=len(rules):
        raise ConflictError('Mỗi lớp chỉ được có một khung giáo viên nước ngoài 30 phút mỗi tuần.')
    if validate and expected-assigned:
        names={s['class_id']:s['class_name'] for s in schedules.values()}
        missing=', '.join(names[cid] for cid in sorted(expected-assigned))
        raise ConflictError(f'Chưa thể áp dụng: thiếu phân công cho lớp đã khai giảng: {missing}. Hãy lập phương án mới cho ngày áp dụng đã chọn.')
    generated=[]
    occupied={staff:[] for staff in teachers}
    for r in rules:
        s=schedules.get(r['schedule_id'])
        if (s is None or s['class_id']!=r['class_id'] or r['staff_id'] not in teachers
                or r['start_time']<s['start_time'] or r['end_time']>s['end_time']
                or _minutes(r['end_time'])-_minutes(r['start_time'])!=30):
            raise ConflictError('Khung giáo viên nước ngoài phải nằm trong lịch học của lớp và kéo dài đúng 30 phút.')
        if not occurrences[s['id']]:
            raise ConflictError('Lớp chưa có buổi học phù hợp từ ngày hiệu lực. Cần kiểm tra lịch trước khi phân công.')
        for q in occurrences[s['id']]:
            now=datetime.now(LOCAL)
            if q['session_date']==now.date() and r['start_time']<now.time().replace(tzinfo=None):
                continue
            slot=(q['session_date'],r['start_time'],r['end_time'])
            if any(_overlap(slot,o) for o in occupied[r['staff_id']]):
                raise ConflictError('Giáo viên nước ngoài bị trùng lịch giữa các lớp.')
            if any(r['staff_id'] in (other['lecturer_id'],other['assistant_id']) and
                   _overlap(slot,(other['session_date'],other['start_time'],other['end_time'])) for other in all_sessions):
                raise ConflictError('Khung 30 phút trùng với lịch giảng dạy đã phân công cho giáo viên.')
            occupied[r['staff_id']].append(slot)
            generated.append({'assignment':r.get('id'),'session':q['id'],'staff':r['staff_id'],
                'start':r['start_time'],'finish':r['end_time']})
    return generated


def _balanced(effective):
    teachers=_teachers()
    if len(teachers)!=3:
        raise ConflictError('Cần đúng ba giáo viên nước ngoài đang hoạt động để chia lịch tự động.')
    schedules=[s for s in _schedules() if s['start_date']<=effective<=s['end_date']]
    all_sessions,occurrences=_occurrences(schedules,effective)
    classes=sorted({s['class_id'] for s in schedules})
    if not classes:
        raise ConflictError('Chưa có lớp đang hoạt động để phân công.')
    candidates={cid:[] for cid in classes}
    for s in schedules:
        if not occurrences[s['id']]:
            continue
        for start in range(_minutes(s['start_time']),_minutes(s['end_time'])-29,30):
            for teacher in teachers:
                slot={'class_id':s['class_id'],'schedule_id':s['id'],'staff_id':teacher['id'],
                    'start_time':_time(start),'end_time':_time(start+30),'day':s['day_of_week']}
                if not any(teacher['id'] in (q['lecturer_id'],q['assistant_id']) and
                    any(_overlap((p['session_date'],slot['start_time'],slot['end_time']),
                        (q['session_date'],q['start_time'],q['end_time'])) for p in occurrences[s['id']]) for q in all_sessions):
                    candidates[s['class_id']].append(slot)
    classes.sort(key=lambda cid:(len(candidates[cid]),cid))
    max_load=(len(classes)+2)//3
    min_load=len(classes)//3
    loads={t['id']:0 for t in teachers}
    picked=[]
    attempts=0
    def solve(index):
        nonlocal attempts
        attempts+=1
        if attempts>200000:
            return False
        if index==len(classes):
            return min(loads.values())>=min_load
        def score(r):
            prior=[p for p in picked if p['staff_id']==r['staff_id'] and p['day']==r['day']]
            gap=min((min(abs(_minutes(p['end_time'])-_minutes(r['start_time'])),abs(_minutes(r['end_time'])-_minutes(p['start_time']))) for p in prior),default=180)
            return loads[r['staff_id']],gap,r['day'],r['start_time'],r['staff_id']
        for r in sorted(candidates[classes[index]],key=score):
            if loads[r['staff_id']]>=max_load:
                continue
            if any(p['staff_id']==r['staff_id'] and p['day']==r['day'] and p['start_time']<r['end_time'] and p['end_time']>r['start_time'] for p in picked):
                continue
            picked.append(r);loads[r['staff_id']]+=1
            if solve(index+1):
                return True
            loads[r['staff_id']]-=1;picked.pop()
        return False
    if not solve(0):
        raise ConflictError('Chưa tìm được phương án chia đều không trùng giờ. Cần kiểm tra lại lịch lớp hoặc phân công thủ công.')
    _expanded(picked,effective)
    return picked


@_transaction
def create(payload,*,actor,ip_address):
    _lock()
    effective=payload['effectiveFrom']
    if effective<today():
        raise AppError('Phương án mới không được bắt đầu trước ngày hiện tại.')
    rules=_balanced(effective)
    plan_id=_scalar('''INSERT INTO foreign_teaching_plans(plan_code,effective_from,created_by)
        OUTPUT INSERTED.id VALUES(:code,:date,:actor)''',{'code':'NN'+uuid4().hex[:20].upper(),'date':effective,'actor':actor.id})
    for r in rules:
        db.session.execute(text('''INSERT INTO foreign_teaching_rules(plan_id,class_id,schedule_id,staff_id,start_time,end_time)
            VALUES(:plan,:class_id,:schedule_id,:staff_id,:start_time,:end_time)'''),{'plan':plan_id,**{k:v for k,v in r.items() if k!='day'}})
    _audit('foreign_teaching_plans',plan_id,{'status':'DRAFT','effectiveFrom':effective,'classes':len(rules)},actor,ip_address)
    return catalog(actor=actor)


@_transaction
def update_rule(plan_id,rule_id,payload,*,actor,ip_address):
    _lock();p=_plan(plan_id)
    rules=[dict(r) for r in _rows('''SELECT r.* FROM foreign_teaching_rules r
        JOIN classes c ON c.id=r.class_id WHERE r.plan_id=:id AND c.status<>'CANCELLED' ''',{'id':plan_id})]
    rule=next((r for r in rules if r['id']==rule_id),None)
    if rule is None:
        raise NotFoundError('Không tìm thấy phân công trong phương án.')
    try:
        start=datetime.strptime(payload['startTime'],'%H:%M').time()
    except (ValueError,TypeError) as exc:
        raise AppError('Giờ bắt đầu không hợp lệ.') from exc
    rule.update(staff_id=payload['staffId'],schedule_id=payload['scheduleId'],start_time=start,end_time=_time(_minutes(start)+30))
    # Editing a draft does not activate it. Newly opened classes must not block
    # unrelated edits; complete coverage is checked when the Manager activates.
    _expanded(rules,p['effective_from'],validate=False)
    db.session.execute(text('''UPDATE foreign_teaching_rules SET staff_id=:staff_id,schedule_id=:schedule_id,
        start_time=:start_time,end_time=:end_time WHERE id=:id'''),rule)
    _audit('foreign_teaching_rules',rule_id,rule,actor,ip_address,update=True)
    return catalog(actor=actor)


@_transaction
def activate(plan_id,payload,*,actor,ip_address):
    from app.services.recurring_schedule_service import lock_recurring_schedules
    lock_recurring_schedules();_lock();p=_plan(plan_id)
    effective=payload['effectiveFrom']
    if effective<today():
        raise AppError('Ngày hiệu lực không được trước ngày hiện tại; lịch sử đã học được giữ nguyên.')
    rules=_rows('''SELECT r.* FROM foreign_teaching_rules r
        JOIN classes c ON c.id=r.class_id WHERE r.plan_id=:id AND c.status<>'CANCELLED' ''',{'id':plan_id})
    generated=_expanded(rules,effective)
    confirmed=_scalar('''SELECT COUNT(*) FROM foreign_session_segments f JOIN class_sessions q ON q.id=f.session_id
        JOIN staff_work_logs w ON w.session_id=f.session_id AND w.staff_id=f.staff_id
        WHERE f.status='PLANNED' AND q.session_date>=:date''',{'date':effective})
    if confirmed:
        raise ConflictError('Có buổi đã duyệt công trong khoảng thay đổi. Cần chọn ngày hiệu lực sau các buổi đã đối soát.')
    db.session.execute(text('''UPDATE f SET status='CANCELLED' FROM foreign_session_segments f
        JOIN class_sessions q ON q.id=f.session_id WHERE f.status='PLANNED' AND q.session_date>=:date'''),{'date':effective})
    db.session.execute(text("UPDATE foreign_teaching_plans SET status='SUPERSEDED' WHERE status='ACTIVE'"))
    db.session.execute(text('''UPDATE foreign_teaching_plans SET status='ACTIVE',effective_from=:date,
        approved_by=:actor,approved_at=SYSDATETIMEOFFSET() WHERE id=:id'''),{'date':effective,'actor':actor.id,'id':plan_id})
    for segment in generated:
        db.session.execute(text('''INSERT INTO foreign_session_segments(assignment_id,session_id,staff_id,start_time,end_time)
            VALUES(:assignment,:session,:staff,:start,:finish)'''),segment)
    _audit('foreign_teaching_plans',plan_id,{'status':'ACTIVE','effectiveFrom':effective,'segments':len(generated)},actor,ip_address,update=True)
    return catalog(actor=actor)


def sync_active_segments(*, commit=False):
    """Reconcile future slots after the caller takes the recurring-schedule lock.

    Existing approvals and started slots are immutable here. A changed weekday
    or an incompatible weekly time requires a new Manager-reviewed plan.
    """
    _lock()
    now = datetime.now(LOCAL)
    current_day, current_time = now.date(), now.time().replace(tzinfo=None)
    result = {'created': 0, 'restored': 0, 'cancelled': 0, 'preserved': 0, 'warnings': []}
    rules = _rows('''SELECT r.*,p.status AS plan_status,p.effective_from,
        s.class_id AS schedule_class_id,s.day_of_week,s.start_time AS schedule_start,s.end_time AS schedule_end,
        c.status AS class_status,c.start_date,c.end_date
        FROM foreign_teaching_rules r JOIN foreign_teaching_plans p ON p.id=r.plan_id
        JOIN class_schedules s ON s.id=r.schedule_id JOIN classes c ON c.id=r.class_id
        WHERE p.status IN ('ACTIVE','SUPERSEDED')''')
    segments = _rows('''SELECT f.*,q.class_id,q.session_date,q.start_time AS parent_start,
        q.end_time AS parent_end,q.status AS parent_status,
        CASE WHEN EXISTS(SELECT 1 FROM staff_work_logs w WHERE w.session_id=f.session_id)
            THEN 1 ELSE 0 END AS reviewed
        FROM foreign_session_segments f WITH(UPDLOCK,HOLDLOCK)
        JOIN class_sessions q ON q.id=f.session_id''')
    sessions = _rows('''SELECT q.*,CASE WHEN EXISTS(SELECT 1 FROM staff_work_logs w WHERE w.session_id=q.id)
        THEN 1 ELSE 0 END AS reviewed FROM class_sessions q WITH(UPDLOCK,HOLDLOCK)
        WHERE q.session_date>=:today AND q.status<>'CANCELLED' ''', {'today': current_day})
    teachers = {t['id'] for t in _teachers()}
    by_rule = {r['id']: r for r in rules}
    invalid_rules = set()
    for rule in rules:
        prior_days = {f['session_date'].isoweekday() for f in segments if f['assignment_id']==rule['id']}
        if (rule['class_status'] not in ('PLANNED','ONGOING') or rule['staff_id'] not in teachers
                or rule['schedule_class_id']!=rule['class_id']
                or rule['start_time']<rule['schedule_start'] or rule['end_time']>rule['schedule_end']
                or _minutes(rule['end_time'])-_minutes(rule['start_time'])!=30
                or prior_days and prior_days != {rule['day_of_week']}):
            invalid_rules.add(rule['id'])
            if rule['plan_status']=='ACTIVE':
                result['warnings'].append({'ruleId':rule['id'],'classId':rule['class_id'],
                    'reason':'Lịch lớp hoặc giáo viên đã thay đổi; cần quản lý kiểm tra phương án 30 phút.'})

    def future(day, start):
        return day>current_day or day==current_day and start>current_time

    def matches(rule, row):
        return (rule is not None and rule['id'] not in invalid_rules
            and row['class_id']==rule['class_id'] and row['session_date']>=rule['effective_from']
            and rule['start_date']<=row['session_date']<=rule['end_date']
            and row['session_date'].isoweekday()==rule['day_of_week']
            and row['start_time']==rule['schedule_start'] and row['end_time']==rule['schedule_end'])

    # Cancel only untouched future slots. Superseded plans can still own valid
    # meetings before the replacement plan's effective date.
    for segment in segments:
        if segment['status']!='PLANNED':
            continue
        if not future(segment['session_date'],segment['start_time']) or segment['reviewed']:
            result['preserved'] += 1
            continue
        parent = {**segment,'start_time':segment['parent_start'],'end_time':segment['parent_end']}
        rule = by_rule.get(segment['assignment_id'])
        if (segment['parent_status']!='SCHEDULED' or not matches(rule,parent)
                or segment['staff_id']!=rule['staff_id'] or segment['start_time']!=rule['start_time']
                or segment['end_time']!=rule['end_time']):
            db.session.execute(text("UPDATE foreign_session_segments SET status='CANCELLED' WHERE id=:id"),
                {'id':segment['id']})
            segment['status']='CANCELLED'
            result['cancelled'] += 1

    occupied = [(f['staff_id'],f['session_id'],f['session_date'],f['start_time'],f['end_time'])
        for f in segments if f['status']=='PLANNED' and f['parent_status']!='CANCELLED']
    for index, (staff,sid,day,start,finish) in enumerate(occupied):
        if not future(day,start):
            continue
        slot = (day,start,finish)
        if (any(staff in (q['lecturer_id'],q['assistant_id'])
                and _overlap(slot,(q['session_date'],q['start_time'],q['end_time'])) for q in sessions)
                or any((other_sid==sid or other_staff==staff and _overlap(slot,(other_day,other_start,other_finish)))
                    for other_staff,other_sid,other_day,other_start,other_finish in occupied[index+1:])):
            raise ConflictError('Lịch lớp mới trùng phân công giáo viên nước ngoài. Cần quản lý kiểm tra lại phương án.')
    segment_keys = {(f['assignment_id'],f['session_id']):f for f in segments}
    for rule in rules:
        if rule['plan_status']!='ACTIVE' or rule['id'] in invalid_rules:
            continue
        for session in sessions:
            if (session['status']!='SCHEDULED' or not matches(rule,session)
                    or not future(session['session_date'],rule['start_time'])):
                continue
            previous = segment_keys.get((rule['id'],session['id']))
            if previous and previous['status']=='PLANNED':
                continue
            if session['reviewed']:
                result['preserved'] += 1
                result['warnings'].append({'ruleId':rule['id'],'sessionId':session['id'],
                    'reason':'Buổi đã có bảng công; không tự thêm phân công giáo viên nước ngoài.'})
                continue
            slot = (session['session_date'],rule['start_time'],rule['end_time'])
            native_conflict = any(rule['staff_id'] in (q['lecturer_id'],q['assistant_id'])
                and _overlap(slot,(q['session_date'],q['start_time'],q['end_time'])) for q in sessions)
            foreign_conflict = any((sid==session['id'] or staff==rule['staff_id']
                and _overlap(slot,(day,start,finish))) for staff,sid,day,start,finish in occupied)
            if native_conflict or foreign_conflict:
                raise ConflictError('Lịch mới trùng phân công giáo viên nước ngoài. Cần quản lý kiểm tra lại phương án.')
            if previous:
                db.session.execute(text("UPDATE foreign_session_segments SET status='PLANNED' WHERE id=:id"),
                    {'id':previous['id']})
                previous['status']='PLANNED'
                result['restored'] += 1
            else:
                db.session.execute(text('''INSERT INTO foreign_session_segments
                    (assignment_id,session_id,staff_id,start_time,end_time)
                    VALUES(:assignment,:session,:staff,:start,:finish)'''),
                    {'assignment':rule['id'],'session':session['id'],'staff':rule['staff_id'],
                        'start':rule['start_time'],'finish':rule['end_time']})
                result['created'] += 1
            occupied.append((rule['staff_id'],session['id'],session['session_date'],rule['start_time'],rule['end_time']))
    if commit:
        db.session.commit()
    else:
        db.session.flush()
    return result
