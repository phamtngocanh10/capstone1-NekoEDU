"""Student/Parent workspace. All personal records are scoped by current SQL links."""
import base64
import binascii
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from io import BytesIO

from flask import send_file
from sqlalchemy import text

from app.common.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from app.extensions import db
from app.models import RoleCode
from app.services.authorization_service import require_student_access
from app.services.grade_customer_text import clean_grade_comment, clean_grade_title
from app.services.customer_text import course_description, session_note
from app.services.operations_service import _audit, _code, _file, _json, _one, _rows, _scalar, _transaction

LOCAL_TZ = timezone(timedelta(hours=7))
SCOPE = """s.id IN (SELECT owned.id FROM students owned WHERE owned.user_id=:actor
    UNION SELECT sul.student_id FROM student_user_links sul WHERE sul.user_id=:actor AND sul.can_view=1)"""
METHODS = {'chuyenKhoan': 'BANK_TRANSFER', 'tienMat': 'CASH'}
METHOD_NAMES = {'BANK_TRANSFER': 'chuyenKhoan', 'CASH': 'tienMat', 'MOMO': 'viDienTu', 'VNPAY': 'viDienTu'}


def _today():
    return datetime.now(LOCAL_TZ).date()


def _id(value):
    return str(value) if value is not None else None


def _student(student_id, actor):
    require_student_access(actor, student_id)
    return _one('SELECT id,status,current_level_id FROM students WHERE id=:id', {'id': student_id})


def _method(value):
    if value not in METHODS:
        raise AppError('Chọn chuyển khoản hoặc thanh toán tiền mặt tại quầy.')
    return METHODS[value]


MAX_PAYMENT_PROOF_BYTES = 10 * 1024 * 1024


def _validated_payment_proof(proof):
    """Validate decoded bytes before persisting any transfer request or file (image or PDF up to 10 MB)."""
    if not proof:
        raise AppError('Vui lòng tải chứng từ chuyển khoản (ảnh hoặc PDF) trước khi gửi yêu cầu.')
    try:
        encoded = proof['content']
        if len(encoded) > 4 * ((MAX_PAYMENT_PROOF_BYTES + 2) // 3):
            raise AppError('Tệp chứng từ không được vượt quá 10 MB.')
        content = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError, TypeError, KeyError) as exc:
        raise AppError('Nội dung tệp chứng từ không hợp lệ.') from exc
    if not 1 <= len(content) <= MAX_PAYMENT_PROOF_BYTES:
        raise AppError('Tệp chứng từ phải có nội dung và không vượt quá 10 MB.')
    detected = None
    if (len(content) >= 45 and content.startswith(b'\x89PNG\r\n\x1a\n')
            and content[8:16] == b'\x00\x00\x00\rIHDR'
            and content.endswith(b'\x00\x00\x00\x00IEND\xaeB`\x82')):
        detected = 'image/png'
    elif len(content) >= 12 and content.startswith(b'\xff\xd8\xff') and content.endswith(b'\xff\xd9'):
        detected = 'image/jpeg'
    elif (len(content) >= 20 and content.startswith(b'RIFF') and content[8:12] == b'WEBP'
            and content[12:16] in (b'VP8 ', b'VP8L', b'VP8X')
            and int.from_bytes(content[4:8], 'little') == len(content) - 8):
        detected = 'image/webp'
    elif len(content) >= 8 and content.startswith(b'%PDF-'):
        detected = 'application/pdf'
    if detected is None or proof.get('mime') != detected:
        raise AppError('Chỉ nhận tệp ảnh JPG, PNG, WebP hoặc tài liệu PDF đúng định dạng (tối đa 10 MB).')
    # Never retain paths, control characters or misleading HTML in download names.
    name = str(proof.get('name', '')).replace('\\', '/').rsplit('/', 1)[-1].strip()
    if not name or len(name) > 255 or any(ord(char) < 32 or char in '<>' for char in name):
        raise AppError('Tên tệp chứng từ không hợp lệ.')
    return {'name': name, 'mime': detected, 'content': encoded}, hashlib.sha256(content).hexdigest()


def _proof_metadata(row, *, manager=False):
    if not row.get('proof_file_id'):
        return None
    prefix = '/manager/student-portal' if manager else '/student-portal'
    return {'id': row['proof_file_id'], 'name': row['proof_name'], 'mime': row['proof_mime'],
            'size': row['proof_size'], 'downloadPath': f"{prefix}/payment-requests/{row['id']}/proof/download"}


def _payment_proof_row(request_id, actor):
    row = _one('''SELECT p.id,p.requested_by,p.proof_file_id,i.student_id,
        f.filename AS proof_name,f.mime_type AS proof_mime,f.byte_size AS proof_size,f.content
        FROM portal_payment_requests p JOIN tuition_invoices i ON i.id=p.invoice_id
        LEFT JOIN stored_files f ON f.id=p.proof_file_id WHERE p.id=:id''', {'id':request_id})
    if row is None or not row['proof_file_id']:
        raise NotFoundError('Yêu cầu này chưa có ảnh chuyển khoản.')
    if actor.role.code != RoleCode.MANAGER:
        if actor.role.code != RoleCode.STUDENT_PARENT or row['requested_by'] != actor.id:
            raise NotFoundError('Không tìm thấy ảnh chuyển khoản của tài khoản.')
        _student(row['student_id'], actor)
    return row


def payment_proof(request_id, *, actor):
    return _proof_metadata(_payment_proof_row(request_id, actor), manager=actor.role.code == RoleCode.MANAGER)


def download_payment_proof(request_id, *, actor):
    row = _payment_proof_row(request_id, actor)
    response = send_file(BytesIO(bytes(row['content'])), mimetype=row['proof_mime'],
                         as_attachment=True, download_name=row['proof_name'], max_age=0)
    response.headers['Cache-Control'] = 'private, no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


def _notification(notification_id, actor):
    row = _one('SELECT * FROM notifications WHERE id=:id AND recipient_user_id=:actor',
               {'id': notification_id, 'actor': actor.id})
    if row is None:
        raise NotFoundError('Không tìm thấy thông báo của tài khoản.')
    if row['related_invoice_id'] is not None:
        invoice = _one('SELECT student_id FROM tuition_invoices WHERE id=:id', {'id': row['related_invoice_id']})
        _student(invoice['student_id'], actor)
    if row['announcement_id'] is not None:
        audience=_one('SELECT audience_type FROM announcements WHERE id=:id',{'id':row['announcement_id']})
        if audience and audience['audience_type'] in ('CLASSES','STUDENTS'):
            if not _one(f'''SELECT TOP 1 s.id FROM announcement_students targets JOIN students s ON s.id=targets.student_id
                WHERE targets.announcement_id=:id AND {SCOPE}''',{'id':row['announcement_id'],'actor':actor.id}):
                raise NotFoundError('Thông báo không thuộc hồ sơ hiện được liên kết.')
    return row


def bootstrap(*, actor):
    from app.services.payment_account_service import payment_account
    params = {'actor': actor.id}
    students = _rows(f'''SELECT s.id,s.student_code,s.full_name,s.date_of_birth,s.gender
        FROM students s WHERE {SCOPE} ORDER BY s.student_code''', params)
    courses = _rows('''WITH linked_students AS (
        SELECT id FROM students WHERE user_id=:actor
        UNION SELECT student_id FROM student_user_links WHERE user_id=:actor AND can_view=1
        ), relevant_classes AS (
        SELECT e.class_id FROM class_enrollments e JOIN linked_students s ON s.id=e.student_id
        UNION SELECT i.class_id FROM tuition_invoices i JOIN linked_students s ON s.id=i.student_id
        ), enrollment_counts AS (
        SELECT class_id,COUNT(*) AS size FROM class_enrollments WHERE status='ACTIVE' GROUP BY class_id
        ), session_counts AS (
        SELECT class_id,COUNT(*) AS session_count FROM class_sessions WHERE status<>'CANCELLED' GROUP BY class_id
        ) SELECT c.*,co.description,co.monthly_fee,co.status AS course_status,
        co.level_id,g.name AS group_name,u.full_name AS lecturer,r.name AS room,
        COALESCE(ec.size,0) AS size,COALESCE(sc.session_count,0) AS session_count
        FROM classes c JOIN courses co ON co.id=c.course_id LEFT JOIN course_groups g ON g.id=co.group_id
        JOIN staff_profiles sp ON sp.id=c.lecturer_id JOIN users u ON u.id=sp.user_id
        JOIN rooms r ON r.id=c.default_room_id
        LEFT JOIN enrollment_counts ec ON ec.class_id=c.id LEFT JOIN session_counts sc ON sc.class_id=c.id
        WHERE (c.status IN ('PLANNED','ONGOING') AND co.status='ACTIVE' AND c.end_date>=:today)
        OR c.id IN (SELECT class_id FROM relevant_classes)
        ORDER BY c.start_date,c.id''', {**params, 'today': _today()})
    schedules = _rows('SELECT class_id,day_of_week,start_time,end_time FROM class_schedules ORDER BY day_of_week,start_time')
    course_data = []
    for c in courses:
        times = [r for r in schedules if r['class_id'] == c['id']]
        weeks = max(1, ((c['end_date']-c['start_date']).days+6)//7)
        course_data.append({'ma': _id(c['id']), 'ten': c['name'], 'moTa': course_description(c['description']),
            'giangVien': c['lecturer'], 'phong': c['room'], 'thuHoc': sorted({r['day_of_week'] for r in times}),
            'gioBatDau': str(times[0]['start_time'])[:5] if times else '',
            'gioKetThuc': str(times[0]['end_time'])[:5] if times else '',
            'hocPhi': c['monthly_fee'], 'soBuoi': c['session_count'],
            'tuanHienTai': min(weeks,max(0,(_today()-c['start_date']).days//7+1)),
            'tongSoTuan': weeks,'siSo': c['size'],'sucChua': c['max_students'],
            'ngayKhaiGiang': c['start_date'],'nhom': c['group_name'] or '', 'mucTieu': '',
            'chuongTrinh': json.loads(c['curriculum_json'] or '[]'),'trangThai': c['status']})
    enrollments = _rows(f'''SELECT e.* FROM class_enrollments e JOIN students s ON s.id=e.student_id
        WHERE {SCOPE} ORDER BY e.id DESC''', params)
    registrations = _rows(f'''SELECT p.* FROM portal_course_registrations p JOIN students s ON s.id=p.student_id
        WHERE {SCOPE} AND p.status='PENDING' ORDER BY p.id DESC''', params)
    lessons = _rows(f'''SELECT se.*,e.student_id,r.name AS room,u.full_name AS lecturer
        FROM class_sessions se JOIN class_enrollments e ON e.class_id=se.class_id
        JOIN students s ON s.id=e.student_id JOIN rooms r ON r.id=se.room_id
        JOIN staff_profiles sp ON sp.id=se.lecturer_id JOIN users u ON u.id=sp.user_id
        WHERE {SCOPE} AND se.session_date>=e.enrolled_date
        AND (e.left_date IS NULL OR se.session_date<=e.left_date) ORDER BY se.session_date,se.start_time''', params)
    attendance = _rows(f'''SELECT a.*,se.class_id,se.session_date FROM attendances a
        JOIN students s ON s.id=a.student_id JOIN class_sessions se ON se.id=a.session_id
        WHERE {SCOPE} ORDER BY se.session_date''', params)
    documents = _rows(f'''SELECT DISTINCT d.id,d.display_name,d.file_extension,d.created_at,dc.class_id,f.byte_size
        FROM teaching_documents d JOIN teaching_document_classes dc ON dc.document_id=d.id
        JOIN stored_files f ON f.id=d.file_id JOIN class_enrollments e ON e.class_id=dc.class_id
        JOIN students s ON s.id=e.student_id WHERE d.deleted_at IS NULL AND {SCOPE}''', params)
    results = _rows(f'''SELECT ar.*,a.title,a.test_date,a.class_id,a.score_max,sk.listening_score,sk.reading_score,
        sk.speaking_score,sk.writing_score,
        (SELECT COUNT(*)+1 FROM assessment_results x WHERE x.assessment_id=a.id AND x.score>ar.score) AS rank_no,
        (SELECT COUNT(*) FROM assessment_results x WHERE x.assessment_id=a.id) AS result_count,
        (SELECT AVG(CAST(x.listening_score AS float)) FROM assessment_skill_results x WHERE x.assessment_id=a.id) AS avg_listening,
        (SELECT AVG(CAST(x.reading_score AS float)) FROM assessment_skill_results x WHERE x.assessment_id=a.id) AS avg_reading,
        (SELECT AVG(CAST(x.speaking_score AS float)) FROM assessment_skill_results x WHERE x.assessment_id=a.id) AS avg_speaking,
        (SELECT AVG(CAST(x.writing_score AS float)) FROM assessment_skill_results x WHERE x.assessment_id=a.id) AS avg_writing
        FROM assessment_results ar JOIN assessments a ON a.id=ar.assessment_id
        JOIN students s ON s.id=ar.student_id LEFT JOIN assessment_skill_results sk
          ON sk.assessment_id=a.id AND sk.student_id=s.id
        WHERE {SCOPE} AND a.status='PUBLISHED' ORDER BY a.test_date DESC,a.id DESC''', params)
    comments=_rows(f'''SELECT sc.* FROM student_comments sc JOIN students s ON s.id=sc.student_id
        WHERE {SCOPE} ORDER BY sc.created_at DESC,sc.id DESC''',params)
    invoices = _rows(f'''SELECT i.*,
        (SELECT MAX(p.paid_at) FROM payments p WHERE p.invoice_id=i.id) AS paid_at,
        (SELECT TOP 1 p.method FROM payments p WHERE p.invoice_id=i.id ORDER BY p.paid_at DESC,p.id DESC) AS method,
        (SELECT TOP 1 p.payment_code FROM payments p WHERE p.invoice_id=i.id ORDER BY p.paid_at DESC,p.id DESC) AS payment_code,
        (SELECT COUNT(*) FROM payments p WHERE p.invoice_id=i.id) AS payment_count,
        (SELECT TOP 1 p.id FROM portal_payment_requests p WHERE p.invoice_id=i.id AND p.status='PENDING') AS pending_request
        FROM tuition_invoices i JOIN students s ON s.id=i.student_id
        WHERE {SCOPE} AND i.status<>'CANCELLED' ORDER BY i.billing_month DESC,i.id DESC''', params)
    notifications = _rows('''SELECT n.*,a.priority,a.audience_type,u.full_name AS sender
        FROM notifications n LEFT JOIN announcements a ON a.id=n.announcement_id LEFT JOIN users u ON u.id=n.created_by
        WHERE n.recipient_user_id=:actor ORDER BY n.created_at DESC,n.id DESC''', params)
    allowed_invoices = {i['id']: i['student_id'] for i in invoices}
    notifications = [n for n in notifications if n['related_invoice_id'] is None or n['related_invoice_id'] in allowed_invoices]
    attachments = _rows('''SELECT aa.announcement_id,f.id,f.filename,f.byte_size,f.mime_type FROM announcement_attachments aa
        JOIN stored_files f ON f.id=aa.file_id WHERE EXISTS(SELECT 1 FROM notifications n
        WHERE n.announcement_id=aa.announcement_id AND n.recipient_user_id=:actor)''', params)
    targets=_rows(f'''SELECT target.announcement_id,target.student_id FROM announcement_students target
        JOIN students s ON s.id=target.student_id WHERE {SCOPE}''',params)
    target_ids={}
    for target in targets:
        target_ids.setdefault(target['announcement_id'],[]).append(_id(target['student_id']))
    notifications=[n for n in notifications if n['audience_type'] not in ('CLASSES','STUDENTS') or target_ids.get(n['announcement_id'])]
    replies = _rows(f'''SELECT p.* FROM portal_notification_replies p JOIN students s ON s.id=p.student_id
        JOIN notifications n ON n.id=p.notification_id WHERE {SCOPE} AND n.recipient_user_id=:actor
        AND p.author_user_id=:actor ORDER BY p.id DESC''', params)
    reviews = _rows(f'''SELECT p.* FROM portal_course_reviews p JOIN students s ON s.id=p.student_id
        WHERE {SCOPE} ORDER BY p.id DESC''', params)
    avatar = ''
    if (actor.avatar_storage_key or '').isdigit():
        stored = _one('SELECT mime_type,content FROM stored_files WHERE id=:id AND uploaded_by=:actor',
                      {'id': int(actor.avatar_storage_key),'actor': actor.id})
        if stored:
            avatar = 'data:'+stored['mime_type']+';base64,'+base64.b64encode(bytes(stored['content'])).decode()
    data = _json({'phienBan': 2, 'paymentAccount': payment_account(), 'maHocVien': _id(students[0]['id']) if students else None,
        'taiKhoan': {'ma': _id(actor.id),'ten': actor.full_name,'email': actor.email or '',
            'dienThoai': actor.phone or '', 'diaChi': actor.address or '', 'anhDaiDien': avatar},
        'hocVien': [{'ma': _id(s['id']),'maSo': s['student_code'],'ten': s['full_name'],
            'ngaySinh': s['date_of_birth'],'gioiTinh': {'MALE':'Nam','FEMALE':'Nữ'}.get(s['gender'],'Khác')} for s in students],
        'khoaHoc': course_data,
        'ghiDanh': [{'ma': _id(e['id']),'maHocVien': _id(e['student_id']),'maKhoa': _id(e['class_id']),
            'ngayDangKy': e['enrolled_date'],'phuongThuc': '',
            'trangThai': {'ACTIVE':'dangHoc','COMPLETED':'hoanThanh'}.get(e['status'],'ngungHoc')} for e in enrollments]
            + [{'ma': 'request-'+str(p['id']),'maHocVien': _id(p['student_id']),'maKhoa': _id(p['class_id']),
                'ngayDangKy': p['created_at'],'phuongThuc': METHOD_NAMES[p['payment_method']],
                'trangThai': 'choXacNhan'} for p in registrations],
        'lichHoc': [{'ma': str(l['id'])+'-'+str(l['student_id']),'maHocVien': _id(l['student_id']),
            'maKhoa': _id(l['class_id']),'ngay': l['session_date'],'batDau': str(l['start_time'])[:5],
            'ketThuc': str(l['end_time'])[:5],'phong': l['room'],'giangVien': l['lecturer'],'noiDung': session_note(l['note']),
            'trangThai': {'COMPLETED':'daHoc','CANCELLED':'daHuy'}.get(l['status'],'sapHoc')} for l in lessons],
        'diemDanh': [{'ma': _id(a['id']),'maHocVien': _id(a['student_id']),'maKhoa': _id(a['class_id']),
            'ngay': a['session_date'],
            'trangThai': (
                'diTre'
                if a['status'] == 'PRESENT' and (a.get('note') or '').startswith('[Đi trễ] ')
                else {'PRESENT':'coMat','LATE':'diTre','ABSENT':'vangKhongPhep',
                      'UNEXCUSED_ABSENCE':'vangKhongPhep','EXCUSED':'vangCoPhep','EXCUSED_ABSENCE':'vangCoPhep'}.get(a['status'], 'vangKhongPhep')
            )} for a in attendance],
        'taiLieu': [{'ma': str(d['id'])+'-'+str(d['class_id']),'documentId': d['id'],'maKhoa': _id(d['class_id']),
            'ten': d['display_name'],'loai': d['file_extension'].upper(),'dungLuong': f"{d['byte_size']/1024:.1f} KB",
            'ngayDang': d['created_at'],'noiDung': '', 'downloadPath': f"/student-portal/documents/{d['id']}/download"} for d in documents],
        'ketQua': [{'ma': _id(r['id']),'maHocVien': _id(r['student_id']),'maKhoa': _id(r['class_id']),
            'tieuDe': clean_grade_title(r['title']),'ngay': r['test_date'],'diemTong': r['score'],'thangDiem': r['score_max'],
            'nhanXet': clean_grade_comment(r['comment']), 'maTaiLieu': None,'hang': r['rank_no'],'siSo': r['result_count'],
            'kyNang': [{'ten': name,'diem': r[key+'_score'],'trungBinhLop': r['avg_'+key]}
                for key,name in [('listening','Listening'),('reading','Reading'),('speaking','Speaking'),('writing','Writing')]
                if r[key+'_score'] is not None],
            'goiY': [comment['content'] for comment in comments
                if comment['student_id']==r['student_id'] and comment['class_id']==r['class_id']][:3]} for r in results],
        'hoaDon': [{'ma': _id(i['id']),'maHocVien': _id(i['student_id']),'maKhoa': _id(i['class_id']),
            'tieuDe': i['invoice_code'],'kyHocPhi': i['billing_month'].isoformat()[:7],
            'soTien': i['final_amount'],'soTienGoc': i['base_amount'],'soTienGiamTru': i['discount_amount'],
            'soTienDaThanhToan': i['paid_amount'],
            'conLai': i['final_amount']-i['paid_amount'],'hanThanhToan': i['due_date'],
            'trangThai': 'daThanhToan' if i['paid_amount']>=i['final_amount'] else 'chuaThanhToan',
            'ngayThanhToan': i['paid_at'].date() if i['paid_at'] else '',
            'phuongThuc': METHOD_NAMES.get(i['method'],''),'maGiaoDich': i['payment_code'] or '',
            'soDotDaDong': int(i['payment_count'] or 0),
            'yeuCauThanhToan': _id(i['pending_request'])} for i in invoices],
        'thongBao': [{'ma': _id(n['id']),'maHocVien': _id(allowed_invoices.get(n['related_invoice_id'])),
            'maHocVienDuocNhan': target_ids.get(n['announcement_id']) if n['audience_type'] in ('CLASSES','STUDENTS') else None,
            'tieuDe': n['title'],'noiDung': n['content'],'tomTat': n['content'][:160],
            'loai': {'TUITION':'hocPhi','SCHEDULE':'lichHoc','ASSESSMENT':'ketQua'}.get(n['notification_type'],'chung'),
            'quanTrong': n['priority']=='IMPORTANT','daDoc': bool(n['is_read']), 'ngayGui': n['created_at'],
            'nguoiGui': n['sender'] or 'NEKO EDU','doiTuong': 'Tài khoản của bạn',
            'tepDinhKem': [{'ma': _id(f['id']),'ten': f['filename'],'loai': f['filename'].split('.')[-1].upper(),
                'dungLuong': f"{f['byte_size']/1024:.1f} KB",'noiDung': '',
                'downloadPath': f"/student-portal/notification-files/{f['id']}/download"}
                for f in attachments if f['announcement_id']==n['announcement_id']]} for n in notifications],
        'phanHoiThongBao': [{'ma': _id(p['id']),'maThongBao': _id(p['notification_id']),'maHocVien': _id(p['student_id']),
            'noiDung': p['content'],'ngayGui': p['created_at'],'trangThai': 'daGui'} for p in replies],
        'danhGia': [{'ma': _id(r['id']),'maHocVien': _id(r['student_id']),'maKhoa': _id(r['class_id']),
            'chatLuongGiangDay': r['teaching_quality'],'coSoVatChat': r['facilities'],
            'hoTroTrungTam': r['center_support'],'nhanXet': r['comment'],'ngayGui': r['created_at']} for r in reviews],
        'donNghiBaoLuu': [{'ma': _id(q['id']),'maDon': q['request_code'],'maHocVien': _id(q['student_id']),
            'loaiDon': q['request_type'],'tuNgay': q['from_date'],'denNgay': q['to_date'],'lyDo': q['reason'],
            'trangThai': q['status'],'phanHoiQuanLy': q['review_note'] or '','ngayGui': q['created_at']}
            for q in _rows(f'''SELECT q.* FROM student_requests q JOIN students s ON s.id=q.student_id
                WHERE {SCOPE} ORDER BY q.id DESC''', params)],
        'khieuNaiGopY': [{'ma': _id(f['id']),
            'phanLoai': f['title'].split('·', 1)[1].split(']', 1)[0].strip() if '·' in f['title'] and ']' in f['title'] else 'Khác',
            'tieuDe': f['title'].split(']', 1)[1].strip() if ']' in f['title'] else f['title'],
            'noiDung': f['content'],'trangThai': 'RESOLVED' if f['is_read'] else 'PENDING','ngayGui': f['created_at']}
            for f in _rows('''SELECT MIN(id) AS id,title,content,MAX(CAST(is_read AS int)) AS is_read,MIN(created_at) AS created_at
                FROM notifications WHERE created_by=:actor AND notification_type='REQUEST'
                AND title LIKE N'[[]Phản hồi · %' GROUP BY title,content ORDER BY MIN(id) DESC''', params)]})
    denied = {r['code'] for r in _rows('''SELECT pr.code FROM role_permissions rp
        JOIN permission_resources pr ON pr.id=rp.resource_id WHERE rp.role_id=:role
        AND rp.action_code='VIEW' AND rp.effect='DENY' ''', {'role':actor.role_id})}
    for resource,collections in {'GRADES':['ketQua'],'ATTENDANCE':['diemDanh'],
        'SCHEDULES':['lichHoc'],'LEARNING_MATERIALS':['taiLieu'],'STUDENT_COMMENTS':['danhGia'],
        'CENTER_ADMINISTRATION':['hoaDon']}.items():
        if resource in denied:
            for collection in collections:
                data[collection]=[]
    if 'STUDENT_COMMENTS' in denied:
        for result in data['ketQua']:
            result['goiY']=[]
    return data


def _class_for_registration(class_id):
    row = _one('''SELECT c.*,co.status AS course_status FROM classes c WITH(UPDLOCK,HOLDLOCK)
        JOIN courses co ON co.id=c.course_id WHERE c.id=:id''', {'id': class_id})
    if row is None:
        raise NotFoundError('Không tìm thấy lớp học.')
    if row['status'] not in ('PLANNED','ONGOING') or row['course_status']!='ACTIVE' or row['end_date']<_today():
        raise ConflictError('Lớp học đã ngừng nhận đăng ký.')
    size = _scalar("SELECT COUNT(*) FROM class_enrollments WHERE class_id=:id AND status='ACTIVE'", {'id': class_id})
    if size>=row['max_students']:
        raise ConflictError('Lớp học đã đủ sĩ số.')
    return row


@_transaction
def register(payload, *, actor, ip_address):
    student = _student(payload['maHocVien'], actor)
    method = _method(payload['phuongThuc'])
    _class_for_registration(payload['maKhoa'])
    if student['status'] not in ('ACTIVE','STUDYING'):
        raise ConflictError('Hồ sơ học viên hiện không ở trạng thái đang học.')
    existing = _one('SELECT id FROM class_enrollments WHERE student_id=:sid AND class_id=:cid',
                    {'sid': student['id'],'cid': payload['maKhoa']})
    if existing:
        raise ConflictError('Học viên đã có ghi danh tại lớp này. Vui lòng liên hệ trung tâm nếu cần học lại.')
    previous = _one("SELECT id,payment_method FROM portal_course_registrations WHERE student_id=:sid AND class_id=:cid AND status='PENDING'",
                    {'sid': student['id'],'cid': payload['maKhoa']})
    if previous:
        if previous['payment_method']!=method:
            raise ConflictError('Đăng ký đang chờ xác nhận với phương thức khác.')
        return {'id': previous['id'],'status': 'PENDING'}
    record_id = _scalar('''INSERT INTO portal_course_registrations(student_id,class_id,requested_by,payment_method)
        OUTPUT INSERTED.id VALUES(:sid,:cid,:actor,:method)''',
        {'sid': student['id'],'cid': payload['maKhoa'],'actor': actor.id,'method': method})
    _audit('portal_course_registrations',record_id,{'student_id': student['id'],'class_id': payload['maKhoa']},actor,ip_address)
    return {'id': record_id,'status': 'PENDING'}


@_transaction
def review(payload, *, actor, ip_address):
    _student(payload['maHocVien'], actor)
    if not _one("SELECT id FROM class_enrollments WHERE class_id=:cid AND student_id=:sid AND status IN ('ACTIVE','COMPLETED')",
                {'sid': payload['maHocVien'],'cid': payload['maKhoa']}):
        raise ForbiddenError('Chỉ đánh giá lớp đã hoặc đang theo học.')
    record_id = _scalar('''INSERT INTO portal_course_reviews(student_id,class_id,author_user_id,teaching_quality,facilities,center_support,comment)
        OUTPUT INSERTED.id VALUES(:sid,:cid,:actor,:teaching,:facilities,:support,:comment)''',
        {'sid': payload['maHocVien'],'cid': payload['maKhoa'],'actor': actor.id,'teaching': payload['chatLuongGiangDay'],
         'facilities': payload['coSoVatChat'],'support': payload['hoTroTrungTam'],'comment': payload['nhanXet'].strip()})
    _audit('portal_course_reviews',record_id,{'student_id': payload['maHocVien']},actor,ip_address)
    return {'id': record_id}


@_transaction
def payment_request(invoice_id,payload,*,actor,ip_address):
    invoice = _one('SELECT * FROM tuition_invoices WITH(UPDLOCK,HOLDLOCK) WHERE id=:id',{'id': invoice_id})
    if invoice is None:
        raise NotFoundError('Không tìm thấy hóa đơn.')
    _student(invoice['student_id'],actor)
    if payload.get('maHocVien') and payload['maHocVien']!=invoice['student_id']:
        raise ForbiddenError('Hóa đơn không thuộc học viên đang xem.')
    method = _method(payload['phuongThuc'])
    previous = _one('SELECT * FROM portal_payment_requests WHERE request_key=:key',{'key': payload['requestKey']})
    if previous:
        if (previous['requested_by']!=actor.id or previous['invoice_id']!=invoice_id or previous['method']!=method
                or previous['reference'] != payload.get('reference','').strip()):
            raise ConflictError('Mã yêu cầu đã được dùng với nội dung khác.')
        # Keep already accepted legacy requests replayable. A retry cannot replace
        # evidence or create another stored file/payment.
        if payload.get('proof'):
            _, digest = _validated_payment_proof(payload['proof'])
            if previous['proof_file_id']:
                original = _one('SELECT sha256 FROM stored_files WHERE id=:id', {'id':previous['proof_file_id']})
                if original['sha256'] != digest:
                    raise ConflictError('Ảnh chuyển khoản khác với yêu cầu đã gửi.')
        return {'id': previous['id'],'status': previous['status']}
    if invoice['status']=='CANCELLED' or invoice['final_amount']<=invoice['paid_amount']:
        raise ConflictError('Hóa đơn đã được thanh toán hoặc đã hủy.')
    pending = _one("SELECT id FROM portal_payment_requests WHERE invoice_id=:id AND status='PENDING'",{'id':invoice_id})
    if pending:
        raise ConflictError('Hóa đơn đã có yêu cầu đang chờ trung tâm xác nhận.')
    proof_id = None
    if method == 'BANK_TRANSFER':
        proof, _ = _validated_payment_proof(payload.get('proof'))
        proof_id = _file(proof, actor)
    elif payload.get('proof'):
        raise AppError('Thanh toán tiền mặt không cần tải ảnh chuyển khoản.')
    record_id = _scalar('''INSERT INTO portal_payment_requests(invoice_id,requested_by,method,amount,reference,request_key,proof_file_id)
        OUTPUT INSERTED.id VALUES(:invoice,:actor,:method,:amount,:reference,:key,:proof)''',
        {'invoice': invoice_id,'actor':actor.id,'method':method,'amount':invoice['final_amount']-invoice['paid_amount'],
         'reference':payload.get('reference','').strip(),'key':payload['requestKey'],'proof':proof_id})
    _audit('portal_payment_requests',record_id,{'invoice_id':invoice_id,'status':'PENDING','proof_file_id':proof_id},actor,ip_address)
    return {'id':record_id,'status':'PENDING','proof':payment_proof(record_id,actor=actor) if proof_id else None}


@_transaction
def read_notification(notification_id,is_read,*,actor,ip_address):
    _notification(notification_id,actor)
    db.session.execute(text('UPDATE notifications SET is_read=:read,read_at=CASE WHEN :read=1 THEN SYSDATETIMEOFFSET() ELSE NULL END WHERE id=:id'),
                       {'read':is_read,'id':notification_id})
    return {'id':notification_id,'isRead':is_read}


@_transaction
def read_all(*,actor,ip_address):
    # A notification is an account-level delivery; no other recipient is affected.
    db.session.execute(text('UPDATE notifications SET is_read=1,read_at=SYSDATETIMEOFFSET() WHERE recipient_user_id=:actor AND is_read=0'),{'actor':actor.id})
    return {'status':'OK'}


@_transaction
def reply(notification_id,payload,*,actor,ip_address):
    notification=_notification(notification_id,actor)
    _student(payload['maHocVien'],actor)
    if notification['related_invoice_id'] is not None:
        invoice=_one('SELECT student_id FROM tuition_invoices WHERE id=:id',{'id':notification['related_invoice_id']})
        if invoice['student_id']!=payload['maHocVien']:
            raise ForbiddenError('Thông báo không thuộc học viên đang xem.')
    if notification['announcement_id'] is not None:
        audience=_one('SELECT audience_type FROM announcements WHERE id=:id',{'id':notification['announcement_id']})
        if audience['audience_type'] in ('CLASSES','STUDENTS') and not _one(
                'SELECT student_id FROM announcement_students WHERE announcement_id=:id AND student_id=:sid',
                {'id':notification['announcement_id'],'sid':payload['maHocVien']}):
            raise ForbiddenError('Thông báo không gửi cho học viên đang xem.')
    record_id = _scalar('''INSERT INTO portal_notification_replies(notification_id,student_id,author_user_id,content)
        OUTPUT INSERTED.id VALUES(:nid,:sid,:actor,:content)''',
        {'nid':notification_id,'sid':payload['maHocVien'],'actor':actor.id,'content':payload['noiDung'].strip()})
    if notification['announcement_id'] is not None:
        # Keep the existing Manager announcement detail/reply stream in sync.
        db.session.execute(text('''INSERT INTO announcement_replies(announcement_id,author_user_id,content)
            VALUES(:aid,:actor,:content)'''),{'aid':notification['announcement_id'],'actor':actor.id,'content':payload['noiDung'].strip()})
    _audit('portal_notification_replies',record_id,{'notification_id':notification_id},actor,ip_address)
    return {'id':record_id}


@_transaction
def profile(payload,*,actor,ip_address):
    if len(payload['ten'].strip())<2:
        raise AppError('Họ tên cần ít nhất hai ký tự sau khi bỏ khoảng trắng.')
    actor.updated_at=datetime.now(timezone.utc)
    actor.full_name=payload['ten'].strip()
    actor.email=payload['email'].strip()
    actor.phone=payload['dienThoai'].strip()
    actor.address=payload['diaChi'].strip() or None
    avatar=payload.get('anhDaiDien','')
    if avatar:
        try:
            prefix,encoded=avatar.split(';base64,',1)
            mime=prefix.removeprefix('data:')
            content=base64.b64decode(encoded,validate=True)
        except (ValueError,binascii.Error) as exc:
            raise AppError('Ảnh đại diện không hợp lệ.') from exc
        valid=(mime=='image/png' and content.startswith(b'\x89PNG\r\n\x1a\n')) or (mime=='image/jpeg' and content.startswith(b'\xff\xd8\xff')) or (mime=='image/webp' and content.startswith(b'RIFF') and content[8:12]==b'WEBP')
        if not valid or len(content)>1024*1024:
            raise AppError('Chỉ chấp nhận PNG/JPEG/WebP tối đa 1 MB.')
        old=_one('SELECT content FROM stored_files WHERE id=:id AND uploaded_by=:actor',
                 {'id':int(actor.avatar_storage_key),'actor':actor.id}) if (actor.avatar_storage_key or '').isdigit() else None
        if not old or bytes(old['content'])!=content:
            actor.avatar_storage_key=str(_file({'name':'avatar','mime':mime,'content':encoded},actor))
    else:
        actor.avatar_storage_key=None
    _audit('users',actor.id,{'profile_updated':True},actor,ip_address,update=True)
    return {'status':'OK'}


def download_document(document_id,*,actor):
    row=_one(f'''SELECT TOP 1 f.filename,f.mime_type,f.content FROM teaching_documents d
        JOIN stored_files f ON f.id=d.file_id JOIN teaching_document_classes dc ON dc.document_id=d.id
        JOIN class_enrollments e ON e.class_id=dc.class_id JOIN students s ON s.id=e.student_id
        WHERE d.id=:id AND d.deleted_at IS NULL AND {SCOPE}''',{'id':document_id,'actor':actor.id})
    if row is None:
        raise NotFoundError('Không tìm thấy tài liệu được chia sẻ cho học viên.')
    return send_file(BytesIO(bytes(row['content'])),mimetype=row['mime_type'],as_attachment=True,download_name=row['filename'])


def download_notification_file(file_id,*,actor):
    row=_one('''SELECT TOP 1 n.id AS notification_id,f.filename,f.mime_type,f.content FROM stored_files f
        JOIN announcement_attachments aa ON aa.file_id=f.id JOIN notifications n ON n.announcement_id=aa.announcement_id
        WHERE f.id=:id AND n.recipient_user_id=:actor''',{'id':file_id,'actor':actor.id})
    if row is None:
        raise NotFoundError('Không tìm thấy tệp của thông báo.')
    _notification(row['notification_id'],actor)
    return send_file(BytesIO(bytes(row['content'])),mimetype=row['mime_type'],as_attachment=True,download_name=row['filename'])


def manager_inbox(*,actor):
    registrations=_rows('''SELECT p.*,s.full_name AS student,c.name AS class_name,u.full_name AS author
        FROM portal_course_registrations p JOIN students s ON s.id=p.student_id
        JOIN classes c ON c.id=p.class_id JOIN users u ON u.id=p.requested_by ORDER BY p.id DESC''')
    payments=_rows('''SELECT p.*,s.full_name AS student,i.invoice_code,u.full_name AS author,
        f.filename AS proof_name,f.mime_type AS proof_mime,f.byte_size AS proof_size
        FROM portal_payment_requests p JOIN tuition_invoices i ON i.id=p.invoice_id
        JOIN students s ON s.id=i.student_id JOIN users u ON u.id=p.requested_by
        LEFT JOIN stored_files f ON f.id=p.proof_file_id ORDER BY p.id DESC''')
    feedback=_rows('''SELECT p.*,s.full_name AS student,n.title,u.full_name AS author
        FROM portal_notification_replies p JOIN students s ON s.id=p.student_id
        JOIN notifications n ON n.id=p.notification_id JOIN users u ON u.id=p.author_user_id ORDER BY p.id DESC''')
    standalone_feedback=_rows('''SELECT n.id,n.title,n.content,n.is_read,n.created_at,n.created_by,u.full_name AS author
        FROM notifications n LEFT JOIN users u ON u.id=n.created_by
        WHERE n.recipient_user_id=:actor AND n.notification_type='REQUEST' AND n.title LIKE N'[[]Phản hồi · %'
        ORDER BY n.id DESC''', {'actor': actor.id})
    reviews=_rows('''SELECT p.*,s.full_name AS student,c.name AS class_name,u.full_name AS author
        FROM portal_course_reviews p JOIN students s ON s.id=p.student_id
        JOIN classes c ON c.id=p.class_id JOIN users u ON u.id=p.author_user_id ORDER BY p.id DESC''')
    leaves=_rows('''SELECT p.*,s.full_name AS student,s.student_code,u.full_name AS author FROM student_requests p
        JOIN students s ON s.id=p.student_id JOIN users u ON u.id=p.submitted_by ORDER BY p.id DESC''')
    items=[]
    for kind,rows in [('registration',registrations),('payment',payments),('feedback',feedback),('review',reviews),('leave',leaves)]:
        for row in rows:
            title={'registration':'Đăng ký lớp: '+row.get('class_name',''),
                   'payment':'Xác nhận học phí: '+row.get('invoice_code',''),
                   'feedback':row.get('title','Phản hồi thông báo'),
                   'review':'Đánh giá lớp: '+row.get('class_name',''),
                   'leave':('Đơn bảo lưu' if row.get('request_type')=='HOLD' else 'Đơn xin nghỉ học') + f" ({row.get('request_code','')})"}.get(kind)
            details=row.get('comment',row.get('content',row.get('reason','')))
            if kind=='payment':
                method_name = {'BANK_TRANSFER':'Chuyển khoản','CASH':'Tiền mặt'}.get(row['method'],row['method'])
                details=f"{int(row['amount']):,} đ · {method_name}" + (f" · {row['reference']}" if row['reference'] else '')
            if kind=='review':
                details=f"{row['teaching_quality']}/5 giảng dạy · {row['facilities']}/5 cơ sở · {row['center_support']}/5 hỗ trợ. {details}"
            if kind=='leave':
                details=f"Từ {row['from_date']} đến {row['to_date']} · Lý do: {details}"
            items.append({'type':kind,'id':row['id'],'title':title,'student':row['student'],'author':row['author'],
                'details':details,'createdAt':row['created_at'],'status':row.get('status','RECEIVED'),
                'requestType':row.get('request_type') if kind=='leave' else None,
                'category':'Phản hồi thông báo' if kind=='feedback' else None,
                'feedbackKind':'reply' if kind=='feedback' else None,
                'proof': _proof_metadata(row, manager=True) if kind=='payment' else None,
                'reviewNote':row.get('review_note') or '',
                'canReview':kind in ('registration','payment','leave') and row.get('status')=='PENDING'})
    for sf in standalone_feedback:
        cat = sf['title'].split('·', 1)[1].split(']', 1)[0].strip() if '·' in sf['title'] and ']' in sf['title'] else 'Khác'
        subj = sf['title'].split(']', 1)[1].strip() if ']' in sf['title'] else sf['title']
        items.append({
            'type': 'feedback', 'id': sf['id'], 'title': f"[{cat}] {subj}",
            'student': sf['author'] or 'Học viên / Phụ huynh', 'author': sf['author'] or 'Học viên / Phụ huynh',
            'details': sf['content'], 'createdAt': sf['created_at'],
            'status': 'RESOLVED' if sf['is_read'] else 'PENDING',
            'category': cat, 'feedbackKind': 'standalone', 'proof': None, 'reviewNote': '',
            'canReview': not bool(sf['is_read']),
        })
    return _json({'items':sorted(items,key=lambda x:x['createdAt'],reverse=True)})


def _decision(table,request_id,payload):
    # Table is chosen by the service, never interpolated from user input.
    row=_one(f'SELECT * FROM {table} WITH(UPDLOCK,HOLDLOCK) WHERE id=:id',{'id':request_id})
    if row is None:
        raise NotFoundError('Không tìm thấy yêu cầu.')
    status='APPROVED' if payload['approve'] else 'REJECTED'
    if row['status']!='PENDING' and row['status']!=status:
        raise ConflictError('Yêu cầu đã được xử lý với quyết định khác.')
    return row,status


def _decision_notice(requester,student_id,title,content,actor):
    # In-app delivery is persisted; this does not claim an external email was sent.
    db.session.execute(text('''INSERT INTO notifications(recipient_user_id,notification_type,title,content,created_by)
        VALUES(:recipient,'REQUEST',:title,:content,:actor)'''),
        {'recipient':requester,'title':title,'content':content,'actor':actor.id})


@_transaction
def decide_registration(request_id,payload,*,actor,ip_address):
    from app.services.management_service import _enroll
    initial=_one('SELECT class_id FROM portal_course_registrations WHERE id=:id',{'id':request_id})
    if initial is None:
        raise NotFoundError('Không tìm thấy yêu cầu.')
    # Match registration creation's lock order: class, then request.
    _one('SELECT id FROM classes WITH(UPDLOCK,HOLDLOCK) WHERE id=:id',{'id':initial['class_id']})
    row,status=_decision('portal_course_registrations',request_id,payload)
    if row['status']!='PENDING':
        return {'id':request_id,'status':row['status']}
    if payload['approve']:
        _class_for_registration(row['class_id'])
        _enroll(row['class_id'],row['student_id'],_today())
    db.session.execute(text('''UPDATE portal_course_registrations SET status=:status,reviewed_by=:actor,
        reviewed_at=SYSDATETIMEOFFSET(),review_note=:note WHERE id=:id'''),
        {'status':status,'actor':actor.id,'note':payload['note'].strip(),'id':request_id})
    _audit('portal_course_registrations',request_id,{'status':status},actor,ip_address,update=True)
    _decision_notice(row['requested_by'],row['student_id'],'Kết quả đăng ký lớp',
        ('Đăng ký đã được xác nhận.' if payload['approve'] else 'Đăng ký chưa được chấp thuận.')+' '+payload['note'],actor)
    return {'id':request_id,'status':status}


@_transaction
def decide_payment(request_id,payload,*,actor,ip_address):
    from app.services.operations_service import _collect_payment
    initial=_one('SELECT invoice_id FROM portal_payment_requests WHERE id=:id',{'id':request_id})
    if initial is None:
        raise NotFoundError('Không tìm thấy yêu cầu.')
    invoice=_one('SELECT * FROM tuition_invoices WITH(UPDLOCK,HOLDLOCK) WHERE id=:id',{'id':initial['invoice_id']})
    row,status=_decision('portal_payment_requests',request_id,payload)
    if row['status']!='PENDING':
        return {'id':request_id,'status':row['status'],'payment_id':row['payment_id']}
    payment_id=None
    if payload['approve']:
        if invoice['status']=='CANCELLED' or invoice['final_amount']-invoice['paid_amount']!=row['amount']:
            raise ConflictError('Công nợ đã thay đổi. Hãy từ chối yêu cầu này để học viên gửi lại.')
        result=_collect_payment({'invoice':invoice['invoice_code'],'amount':int(row['amount']),
            'method':row['method'],'date':_today(),'note':f"Portal request {request_id}",
            'request_id':f"portal-payment-{request_id}",'files':[]},actor=actor,ip_address=ip_address)
        payment_id=result['payment_id']
        if row['proof_file_id']:
            # Retain the exact original evidence (same stored_files row) on the
            # financial transaction inside this approval transaction.
            txn = _one('SELECT id FROM finance_transactions WHERE payment_id=:id', {'id':payment_id})
            db.session.execute(text('''INSERT INTO finance_transaction_attachments(transaction_id,file_id)
                SELECT :txn,:file WHERE NOT EXISTS(SELECT 1 FROM finance_transaction_attachments
                    WHERE transaction_id=:txn AND file_id=:file)'''),
                {'txn':txn['id'],'file':row['proof_file_id']})
    db.session.execute(text('''UPDATE portal_payment_requests SET status=:status,payment_id=:payment,
        reviewed_by=:actor,reviewed_at=SYSDATETIMEOFFSET(),review_note=:note WHERE id=:id'''),
        {'status':status,'payment':payment_id,'actor':actor.id,'note':payload['note'].strip(),'id':request_id})
    _audit('portal_payment_requests',request_id,{'status':status,'payment_id':payment_id},actor,ip_address,update=True)
    _decision_notice(row['requested_by'],invoice['student_id'],'Kết quả xác nhận học phí',
        ('Trung tâm đã xác nhận khoản thu.' if payload['approve'] else 'Yêu cầu chưa được xác nhận.')+' '+payload['note'],actor)
    return {'id':request_id,'status':status,'payment_id':payment_id}


@_transaction
def create_leave_request(payload,*,actor,ip_address):
    student = _student(payload['maHocVien'], actor)
    if payload['denNgay'] < payload['tuNgay']:
        raise AppError('Ngày kết thúc phải lớn hơn hoặc bằng ngày bắt đầu.')
    pending = _one("SELECT id FROM student_requests WHERE student_id=:sid AND status='PENDING'", {'sid': student['id']})
    if pending:
        raise ConflictError('Học viên đã có đơn xin nghỉ/bảo lưu đang chờ trung tâm xét duyệt.')
    req_code = _code('REQ')
    record_id = _scalar('''INSERT INTO student_requests(request_code,student_id,request_type,from_date,to_date,reason,status,submitted_by)
        OUTPUT INSERTED.id VALUES(:code,:sid,:rtype,:fdate,:tdate,:reason,'PENDING',:actor)''', {
        'code': req_code, 'sid': student['id'], 'rtype': payload['loaiDon'],
        'fdate': payload['tuNgay'], 'tdate': payload['denNgay'], 'reason': payload['lyDo'].strip(), 'actor': actor.id,
    })
    s_info = _one('SELECT full_name,student_code FROM students WHERE id=:id', {'id': student['id']})
    label = 'Đơn bảo lưu' if payload['loaiDon'] == 'HOLD' else 'Đơn xin nghỉ học'
    managers = _rows("SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id WHERE r.code='MANAGER' AND u.status='ACTIVE'")
    for m in managers:
        db.session.execute(text('''INSERT INTO notifications(recipient_user_id,notification_type,title,content,created_by)
            VALUES(:uid,'REQUEST',:title,:content,:actor)'''), {
            'uid': m['id'], 'title': f"{label} mới — {s_info['full_name']} ({s_info['student_code']})",
            'content': f"Từ {payload['tuNgay']} đến {payload['denNgay']}. Lý do: {payload['lyDo'].strip()}", 'actor': actor.id,
        })
    _audit('student_requests', record_id, {'student_id': student['id'], 'request_type': payload['loaiDon']}, actor, ip_address)
    return _json({'id': record_id, 'requestCode': req_code, 'status': 'PENDING'})


@_transaction
def create_feedback(payload,*,actor,ip_address):
    student = _student(payload['maHocVien'], actor)
    s_info = _one('SELECT full_name,student_code FROM students WHERE id=:id', {'id': student['id']})
    title = f"[Phản hồi · {payload['phanLoai']}] {payload['tieuDe'].strip()}"
    content = f"Học viên {s_info['full_name']} ({s_info['student_code']}): {payload['noiDung'].strip()}"
    managers = _rows("SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id WHERE r.code='MANAGER' AND u.status='ACTIVE'")
    first_id = None
    for m in managers:
        nid = _scalar('''INSERT INTO notifications(recipient_user_id,notification_type,title,content,created_by)
            OUTPUT INSERTED.id VALUES(:uid,'REQUEST',:title,:content,:actor)''', {
            'uid': m['id'], 'title': title[:200], 'content': content[:2000], 'actor': actor.id,
        })
        if first_id is None:
            first_id = nid
    _audit('notifications', first_id or 0, {'student_id': student['id'], 'category': payload['phanLoai']}, actor, ip_address)
    return _json({'id': first_id, 'status': 'PENDING'})


@_transaction
def resolve_feedback(feedback_id,payload,*,actor,ip_address):
    row = _one("SELECT * FROM notifications WITH(UPDLOCK,HOLDLOCK) WHERE id=:id AND recipient_user_id=:actor AND notification_type='REQUEST'",
               {'id': feedback_id, 'actor': actor.id})
    if row is None:
        raise NotFoundError('Không tìm thấy phản hồi/khiếu nại.')
    db.session.execute(text('''UPDATE notifications SET is_read=1,read_at=SYSDATETIMEOFFSET()
        WHERE notification_type='REQUEST' AND title=:title AND content=:content AND is_read=0'''),
        {'title': row['title'], 'content': row['content']})
    note = (payload.get('note') or '').strip()
    if row.get('created_by'):
        _decision_notice(row['created_by'], None, 'Trung tâm đã tiếp nhận & xử lý góp ý/khiếu nại',
            f"Về mục {row['title']}: " + (note or 'Trung tâm đã ghi nhận và xử lý yêu cầu của gia đình.'), actor)
    _audit('notifications', feedback_id, {'status': 'RESOLVED', 'note': note}, actor, ip_address, update=True)
    return {'id': feedback_id, 'status': 'RESOLVED'}


@_transaction
def decide_leave(request_id,payload,*,actor,ip_address):
    row,status=_decision('student_requests',request_id,payload)
    if row['status']!='PENDING':
        return {'id':request_id,'status':row['status']}
    if len(payload['note'])>500:
        raise AppError('Ghi chú đơn nghỉ/bảo lưu tối đa 500 ký tự.')
    db.session.execute(text('''UPDATE student_requests SET status=:status,reviewed_by=:actor,
        reviewed_at=SYSDATETIMEOFFSET(),review_note=:note WHERE id=:id'''),
        {'status':status,'actor':actor.id,'note':payload['note'].strip(),'id':request_id})
    if payload['approve']:
        new_student_status = 'ON_HOLD' if row['request_type'] == 'HOLD' else 'DROPPED'
        db.session.execute(text('''UPDATE students SET status=:st,updated_at=SYSDATETIMEOFFSET() WHERE id=:sid'''),
            {'st': new_student_status, 'sid': row['student_id']})
        if row['request_type'] == 'LEAVE':
            db.session.execute(text('''UPDATE class_enrollments
                SET status='DROPPED',left_date=CASE WHEN enrolled_date>:fdate THEN enrolled_date ELSE :fdate END
                WHERE student_id=:sid AND status='ACTIVE' '''),
                {'sid': row['student_id'], 'fdate': row['from_date']})
        _audit('students', row['student_id'], {'status': new_student_status, 'leave_request_id': request_id}, actor, ip_address, update=True)
    _audit('student_requests',request_id,{'status':status},actor,ip_address,update=True)
    _decision_notice(row['submitted_by'],row['student_id'],'Kết quả xử lý đơn nghỉ/bảo lưu',
        ('Đơn đã được duyệt và trạng thái học của học viên đã được cập nhật.' if payload['approve'] else 'Đơn chưa được chấp thuận.')+' '+payload['note'],actor)
    return {'id':request_id,'status':status}


def templates():
    return {'items':[{'id':r['id'],'title':r['title'],'content':r['content'],'messageType':r['message_type']}
        for r in _rows('SELECT * FROM announcement_templates WHERE is_active=1 ORDER BY id')]}


@_transaction
def save_template(payload,*,actor,ip_address,template_id=None):
    values={'title':payload['title'].strip(),'content':payload['content'].strip(),
        'type':payload['messageType'],'actor':actor.id,'id':template_id}
    if template_id is None:
        values['code']=_code('TPL')
        template_id=_scalar('''INSERT INTO announcement_templates(code,title,content,message_type,created_by)
            OUTPUT INSERTED.id VALUES(:code,:title,:content,:type,:actor)''',values)
    else:
        if not _one('SELECT id FROM announcement_templates WHERE id=:id AND is_active=1',{'id':template_id}):
            raise NotFoundError('Không tìm thấy mẫu thông báo.')
        db.session.execute(text('UPDATE announcement_templates SET title=:title,content=:content,message_type=:type WHERE id=:id'),values)
    _audit('announcement_templates',template_id,{'title':values['title']},actor,ip_address)
    return {'id':template_id}


@_transaction
def deactivate_template(template_id,*,actor,ip_address):
    if not _one('SELECT id FROM announcement_templates WHERE id=:id AND is_active=1',{'id':template_id}):
        raise NotFoundError('Không tìm thấy mẫu thông báo.')
    db.session.execute(text('UPDATE announcement_templates SET is_active=0 WHERE id=:id'),{'id':template_id})
    _audit('announcement_templates',template_id,{'is_active':False},actor,ip_address,update=True)
    return {'status':'OK'}


def curriculum(class_id):
    row=_one('SELECT curriculum_json FROM classes WHERE id=:id',{'id':class_id})
    if row is None:
        raise NotFoundError('Không tìm thấy lớp học.')
    return {'units':json.loads(row['curriculum_json'] or '[]')}


@_transaction
def save_curriculum(class_id,payload,*,actor,ip_address):
    curriculum(class_id)
    labels=[unit['donVi'].strip().casefold() for unit in payload['units']]
    if len(labels)!=len(set(labels)):
        raise AppError('Tên các đơn vị bài học không được trùng nhau.')
    units=[{'donVi':unit['donVi'].strip(),'ten':unit['ten'].strip(),'trangThai':unit['trangThai']} for unit in payload['units']]
    db.session.execute(text('UPDATE classes SET curriculum_json=:content WHERE id=:id'),
        {'id':class_id,'content':json.dumps(units,ensure_ascii=False)})
    _audit('classes',class_id,{'curriculum':units},actor,ip_address,update=True)
    return {'units':units}
