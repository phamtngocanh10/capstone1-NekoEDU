"""Additive, repeatable synthetic portal data. Never modifies existing business rows."""
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

from sqlalchemy import select, text
from flask import current_app

from app.common.errors import ConflictError
from app.common.security import hash_password
from app.extensions import db
from app.models import Role, RoleCode, User
from app.services.operations_service import _dispatch_announcement, _one, _params, _scalar


def _document():
    buffer=BytesIO()
    with ZipFile(buffer,'w',ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml','''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>''')
        archive.writestr('_rels/.rels','''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>''')
        paragraphs=['NEKO EDU — Tài liệu lớp Demo Portal','Dữ liệu minh họa có nhãn DEMO, không phải kết quả học tập thực tế.',
            'Unit 1: Introduce yourself. Say your name, age and favourite activity.',
            'Vocabulary: family, classroom, friend, teacher, practice.',
            'Writing: Write five sentences about your family. Speaking: Read your sentences aloud.']
        body=''.join('<w:p><w:r><w:t>'+escape(p)+'</w:t></w:r></w:p>' for p in paragraphs)
        archive.writestr('word/document.xml','<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+body+'<w:sectPr/></w:body></w:document>')
    return buffer.getvalue()


def seed_portal(*, password, today=None, audio_path=None):
    """Caller verifies database identity; all inserts commit or roll back together."""
    if not current_app.testing:
        raise ConflictError('Đã tắt dữ liệu mẫu. Hệ thống chỉ dùng dữ liệu thực do trung tâm cung cấp.')
    today=today or datetime.now(timezone(timedelta(hours=7))).date()
    now=datetime.now(timezone.utc)
    created={}

    def ensure(table,key,values):
        existing=_one(f'SELECT id FROM {table} WHERE {key}=:key',{'key':values[key]})
        if existing:
            return existing['id']
        names=','.join('['+key+']' for key in values)
        bindings=','.join(':'+key for key in values)
        record_id=_scalar(f'INSERT INTO {table}({names}) OUTPUT INSERTED.id VALUES({bindings})',_params(values))
        created[table]=created.get(table,0)+1
        return record_id

    def link(table,values):
        keys={'student_user_links':('user_id','student_id'),
              'tuition_invoice_items':('invoice_id','line_no'),
              'assessment_workflows':('assessment_id',),
              'assessment_skill_results':('assessment_id','student_id'),
              'teaching_document_classes':('document_id','class_id'),
              'announcement_students':('announcement_id','student_id'),
              'attendances':('session_id','student_id')}.get(table,tuple(values))
        conditions=' AND '.join('['+key+']=:'+key for key in keys)
        if _one(f'SELECT TOP 1 1 AS found FROM {table} WHERE {conditions}',values):
            return
        names=','.join('['+key+']' for key in values)
        bindings=','.join(':'+key for key in values)
        db.session.execute(text(f'INSERT INTO {table}({names}) VALUES({bindings})'),_params(values))
        created[table]=created.get(table,0)+1

    try:
        manager=db.session.scalar(select(User).join(Role).where(Role.code==RoleCode.MANAGER,User.status=='ACTIVE').order_by(User.id))
        teacher=_one("SELECT TOP 1 sp.id,sp.user_id FROM staff_profiles sp JOIN users u ON u.id=sp.user_id WHERE sp.position='LECTURER' AND sp.status='ACTIVE' AND u.status='ACTIVE' ORDER BY sp.id")
        assistant=_one("SELECT TOP 1 sp.id FROM staff_profiles sp JOIN users u ON u.id=sp.user_id WHERE sp.position='TEACHING_ASSISTANT' AND sp.status='ACTIVE' AND u.status='ACTIVE' ORDER BY sp.id")
        level=_one("SELECT id FROM levels WHERE code='KID_1'")
        group=_one("SELECT id FROM course_groups WHERE code='KID'")
        role=db.session.scalar(select(Role).where(Role.code==RoleCode.STUDENT_PARENT))
        if not all((manager,teacher,level,group,role)):
            raise ConflictError('Cần tài khoản Manager/Giảng viên và danh mục KID_1 trước khi thêm dữ liệu portal.')
        accounts={}
        for username,name in [('ph01','Phụ huynh Demo Portal'),('hv01','Học viên Demo Portal 1')]:
            email=username+'.portal-demo@neko.edu.vn'
            user=db.session.scalar(select(User).where(User.username==username))
            if user is not None:
                if user.role_id!=role.id or user.email!=email:
                    raise ConflictError(f'Tên tài khoản {username} đã được sử dụng; không thay đổi tài khoản có sẵn.')
            else:
                user=User(username=username,email=email,password_hash=hash_password(password),full_name=name,
                    phone='0900000140' if username=='ph01' else '0900000141',role=role,address='Hồ sơ minh họa DEMO PORTAL')
                db.session.add(user);db.session.flush()
                created['users']=created.get('users',0)+1
            accounts[username]=user
        previous_guardian=_one('SELECT full_name FROM guardians WHERE phone=:phone',{'phone':'0900000140'})
        if previous_guardian and previous_guardian['full_name']!='Phụ huynh Demo Portal':
            raise ConflictError('Số liên hệ demo đã được sử dụng; không gắn vào hồ sơ có sẵn.')
        guardian=ensure('guardians','phone',{'phone':'0900000140','full_name':'Phụ huynh Demo Portal',
            'email':'ph01.portal-demo@neko.edu.vn','relationship':'GUARDIAN'})
        course=ensure('courses','course_code',{'course_code':'DEMO-PORTAL','level_id':level['id'],
            'name':'Tiếng Anh Kid — DEMO PORTAL','description':'[DEMO PORTAL] Khóa minh họa để kiểm tra đầy đủ quy trình đồ án.',
            'sessions_per_week':2,'session_minutes':90,'monthly_fee':1000000,'status':'ACTIVE','group_id':group['id'],'curriculum_level':1})
        room=ensure('rooms','code',{'code':'DEMO-P','name':'Phòng Demo Portal','capacity':20,'status':'AVAILABLE'})
        classes=[]
        for index,offset in [(1,-28),(2,10)]:
            cid=ensure('classes','class_code',{'class_code':f'DEMO-PORTAL-{index}',
                'name':f'Demo Portal {index}','course_id':course,'lecturer_id':teacher['id'],
                'assistant_id':assistant['id'] if assistant else None,'default_room_id':room,'max_students':20,
                'start_date':today+timedelta(days=offset),'end_date':today+timedelta(days=90+offset),
                'status':'ONGOING' if index==1 else 'PLANNED'})
            classes.append(cid)
            for day in (2,4):
                # A dedicated room and different times avoid disturbing existing schedules.
                start,end=('18:00','19:30') if index==1 else ('15:00','16:30')
                if not _one('SELECT id FROM class_schedules WHERE class_id=:cid AND day_of_week=:day',{'cid':cid,'day':day}):
                    db.session.execute(text('INSERT INTO class_schedules(class_id,day_of_week,start_time,end_time,room_id) VALUES(:cid,:day,:start,:end,:room)'),
                        {'cid':cid,'day':day,'start':start,'end':end,'room':room})
                    created['class_schedules']=created.get('class_schedules',0)+1
        for index,cid in enumerate(classes):
            configured=_one('SELECT curriculum_json FROM classes WHERE id=:id',{'id':cid})
            if configured['curriculum_json'] is None:
                units=[{'donVi':f'Unit {number}','ten':title,
                    'trangThai':'hoanThanh' if index==0 and number==1 else 'dangHoc' if index==0 and number==2 else 'sapToi'}
                    for number,title in enumerate(['[DEMO] Greetings and introductions','[DEMO] My family and friends','[DEMO] Daily activities','[DEMO] Practice and revision'],1)]
                db.session.execute(text('UPDATE classes SET curriculum_json=:units WHERE id=:id'),
                    {'id':cid,'units':json.dumps(units,ensure_ascii=False)})
                created['class_curricula']=created.get('class_curricula',0)+1
        # Keep relative seed dates anchored to the first persisted demo class.
        # Running the seeder on a later day must not append a second moving schedule.
        today=_one('SELECT start_date FROM classes WHERE id=:id',{'id':classes[0]})['start_date']+timedelta(days=28)
        students=[]
        for index in (1,2):
            sid=ensure('students','student_code',{'student_code':f'DEMO-HV0{index}','full_name':f'Học viên Demo Portal {index}',
                'date_of_birth':date(2018,index,10),'guardian_id':guardian,'user_id':accounts['hv01'].id if index==1 else None,
                'current_level_id':level['id'],'enrolled_at':today-timedelta(days=28),'status':'ACTIVE'})
            students.append(sid)
            link('student_user_links',{'user_id':accounts['ph01'].id,'student_id':sid,'relationship':'GUARDIAN','can_view':True})
            if index==1:
                link('student_user_links',{'user_id':accounts['hv01'].id,'student_id':sid,'relationship':'SELF','can_view':True})
            if not _one('SELECT id FROM class_enrollments WHERE class_id=:cid AND student_id=:sid',{'cid':classes[0],'sid':sid}):
                ensure('class_enrollments','student_id',{'class_id':classes[0],'student_id':sid,'enrolled_date':today-timedelta(days=28),'status':'ACTIVE'})
            invoice=ensure('tuition_invoices','invoice_code',{'invoice_code':f'DEMO-P-HV0{index}','student_id':sid,'class_id':classes[0],
                'billing_month':today.replace(day=1),'base_amount':1000000,'discount_amount':0,'final_amount':1000000,'paid_amount':0,
                'due_date':today+timedelta(days=10),'status':'UNPAID','generated_by':'MANUAL'})
            link('tuition_invoice_items',{'invoice_id':invoice,'line_no':1,'item_type':'TUITION','description':'[DEMO PORTAL] Học phí minh họa','amount':1000000})
        for offset in (-14,-7,-2,1,5,8):
            day=today+timedelta(days=offset)
            lesson=_one('SELECT id FROM class_sessions WHERE class_id=:cid AND session_date=:day',{'cid':classes[0],'day':day})
            if lesson:
                continue
            session_id=_scalar('''INSERT INTO class_sessions(class_id,session_date,start_time,end_time,room_id,lecturer_id,assistant_id,status,note)
                OUTPUT INSERTED.id VALUES(:cid,:day,'18:00','19:30',:room,:teacher,:assistant,:status,:note)''',
                {'cid':classes[0],'day':day,'room':room,'teacher':teacher['id'],'assistant':assistant['id'] if assistant else None,
                 'status':'COMPLETED' if offset<0 else 'SCHEDULED','note':'[DEMO PORTAL] Buổi học minh họa'})
            created['class_sessions']=created.get('class_sessions',0)+1
            if offset<0:
                for sid in students:
                    link('attendances',{'session_id':session_id,'student_id':sid,'status':'PRESENT',
                        'recorded_by':teacher['user_id'],'recorded_at':now,'note':'[DEMO PORTAL]'})
        for sid in students:
            content='[DEMO PORTAL] Luyện giới thiệu bản thân mỗi ngày và ôn từ vựng theo chủ đề gia đình.'
            if not _one('SELECT id FROM student_comments WHERE student_id=:sid AND class_id=:cid AND content=:content',{'sid':sid,'cid':classes[0],'content':content}):
                _scalar('''INSERT INTO student_comments(class_id,student_id,author_user_id,content)
                    OUTPUT INSERTED.id VALUES(:cid,:sid,:actor,:content)''',
                    {'cid':classes[0],'sid':sid,'actor':teacher['user_id'],'content':content})
                created['student_comments']=created.get('student_comments',0)+1
        title='[DEMO PORTAL] Bài kiểm tra kỹ năng'
        assessment=ensure('assessments','title',{'title':title,'class_id':classes[0],'level_id':level['id'],'assessment_type':'MONTHLY',
            'test_date':today-timedelta(days=2),'score_min':0,'score_max':10,'status':'PUBLISHED','created_by':manager.id,
            'published_by':manager.id,'published_at':now})
        link('assessment_workflows',{'assessment_id':assessment,'class_id':classes[0],'course_id':course,
            'display_label':'[DEMO PORTAL]','review_state':'CONFIRMED','confirmed_by':manager.id,'confirmed_at':now})
        for index,sid in enumerate(students):
            if not _one('SELECT id FROM assessment_results WHERE assessment_id=:aid AND student_id=:sid',{'aid':assessment,'sid':sid}):
                _scalar('''INSERT INTO assessment_results(assessment_id,student_id,score,comment,recorded_by)
                    OUTPUT INSERTED.id VALUES(:aid,:sid,:score,:comment,:actor)''',
                    {'aid':assessment,'sid':sid,'score':6.5+index*.5,'comment':'[DEMO PORTAL] Kết quả minh họa phục vụ kiểm tra đồ án.','actor':teacher['user_id']})
                created['assessment_results']=created.get('assessment_results',0)+1
                link('assessment_skill_results',{'assessment_id':assessment,'student_id':sid,'class_id':classes[0],
                    'listening_score':6.5+index*.5,'reading_score':6.5+index*.5,'speaking_score':6.5+index*.5,
                    'writing_score':6.5+index*.5,'note':'[DEMO PORTAL]','recorded_by':teacher['user_id']})
        files=[('demo-portal-study-guide.docx','application/vnd.openxmlformats-officedocument.wordprocessingml.document',_document())]
        if audio_path and audio_path.is_file():
            files.append(('demo-portal-listening.mp3','audio/mpeg',audio_path.read_bytes()))
        for filename,mime,content in files:
            file_id=ensure('stored_files','filename',{'filename':filename,'mime_type':mime,'byte_size':len(content),
                'content':content,'sha256':hashlib.sha256(content).hexdigest(),'uploaded_by':teacher['user_id']})
            document=ensure('teaching_documents','file_id',{'file_id':file_id,'display_name':filename,
                'file_extension':filename.rsplit('.',1)[1],'uploaded_by':teacher['user_id']})
            link('teaching_document_classes',{'document_id':document,'class_id':classes[0],'shared_by':teacher['user_id']})
        template=ensure('announcement_templates','code',{'code':'DEMO-PORTAL-WELCOME','title':'[DEMO PORTAL] Chào mừng',
            'content':'Chào mừng đến lớp minh họa của đồ án. Kiểm tra lịch, tài liệu, điểm và học phí trong tài khoản.',
            'message_type':'SYSTEM','created_by':manager.id})
        announcement_title='[DEMO PORTAL] Thông tin lớp học'
        if not _one('SELECT id FROM announcements WHERE title=:title',{'title':announcement_title}):
            announcement=ensure('announcements','title',{'title':announcement_title,'template_id':template,
                'content':'Đây là dữ liệu DEMO PORTAL phục vụ đồ án. Tài liệu và kết quả được lưu tại trung tâm; mọi khoản thanh toán cần Manager đối soát.',
                'message_type':'SYSTEM','priority':'NORMAL','audience_type':'STUDENTS','status':'DRAFT','created_by':manager.id})
            for sid in students:
                link('announcement_students',{'announcement_id':announcement,'student_id':sid})
            _dispatch_announcement(announcement,manager)
            created['notifications']=2
        db.session.commit()
        return {'created':created,'accounts':['ph01','hv01'],'students':students,'classes':classes,'synthetic_unpaid_total':2000000}
    except Exception:
        db.session.rollback()
        raise
