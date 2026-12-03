"""Manager-confirmed student logins and complete in-app recipient coverage.

Creates authentication/link records only. Never invents guardian names/contact
information, resets an existing password, or sends a notification/email.
"""
import secrets

from sqlalchemy import select, text
from app.common.errors import AppError, ConflictError, ForbiddenError
from app.common.security import hash_password
from app.extensions import db
from app.models import Role, RoleCode, User
from app.services.operations_service import _audit, _json, _one, _rows, _transaction


def _ids(values, *, required=False):
    if values is None and not required:
        return None
    if values == [] and not required:
        return []
    if values == [] and not required:
        return []
    if (not isinstance(values, list) or not values or (required and len(values) > 500)
            or any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in values)):
        raise AppError('Cần chọn từ 1 đến 500 mã học viên hợp lệ.', 422)
    return sorted(set(values))


def coverage(student_ids=None, *, actor=None):
    if actor is not None and actor.role.code != RoleCode.MANAGER:
        raise ForbiddenError('Chỉ Manager được xem và cấp tài khoản người nhận.')
    selected = _ids(student_ids)
    students = _rows('SELECT id,student_code,full_name,status,user_id FROM students ORDER BY student_code')
    if selected is not None:
        students = [s for s in students if s['id'] in selected]
        if {s['id'] for s in students} != set(selected):
            raise AppError('Có học viên được chọn không còn tồn tại.', 422)
    else:
        students = [s for s in students if s['status'] == 'ACTIVE']
    linked = _rows("""SELECT s.id AS student_id,u.id AS user_id,u.status,u.deleted_at,r.code AS role_code,1 AS can_view
        FROM students s JOIN users u ON u.id=s.user_id JOIN roles r ON r.id=u.role_id
        UNION ALL SELECT l.student_id,u.id,u.status,u.deleted_at,r.code,l.can_view FROM student_user_links l
        JOIN users u ON u.id=l.user_id JOIN roles r ON r.id=u.role_id""")
    by_student = {}
    for row in linked:
        by_student.setdefault(row['student_id'], []).append(row)
    usernames = {r['username'].casefold(): r['id'] for r in _rows('SELECT id,username FROM users')}
    class_ids = {}
    for row in _rows("SELECT student_id,class_id FROM class_enrollments WHERE status='ACTIVE'"):
        class_ids.setdefault(row['student_id'], set()).add(row['class_id'])
    items = []
    all_recipients = set()
    for student in students:
        links = by_student.get(student['id'], [])
        active = {r['user_id'] for r in links if r['status'] == 'ACTIVE' and r['deleted_at'] is None
                  and r['role_code'] == 'STUDENT_PARENT' and r['can_view']}
        username = student['student_code'].lower()
        status = ('READY' if active else 'BLOCKED' if links or student['status'] != 'ACTIVE'
                  else 'USERNAME_CONFLICT' if username in usernames else 'MISSING_ACCOUNT')
        all_recipients.update(active)
        items.append({'studentId': student['id'], 'studentCode': student['student_code'],
                      'name': student['full_name'], 'username': username, 'status': status,
                      'recipientCount': len(active), 'recipientIds': sorted(active),
                      'classIds': sorted(class_ids.get(student['id'], set())),
                      'canProvision': status == 'MISSING_ACCOUNT'})
    return {'students': items, 'summary': {'students': len(items),
        'ready': sum(s['status'] == 'READY' for s in items),
        'missing': sum(s['status'] == 'MISSING_ACCOUNT' for s in items),
        'blocked': sum(s['status'] in ('BLOCKED', 'USERNAME_CONFLICT') for s in items),
        'recipients': len(all_recipients)}, 'channel': 'IN_APP',
        'onboardingRequired': any(s['status'] != 'READY' for s in items),
        'missingStudents': [s for s in items if s['status'] != 'READY'],
        'identityPolicy': 'Tài khoản theo mã và tên học viên đã lưu; không suy đoán danh tính phụ huynh hoặc thông tin liên hệ.'}


@_transaction
def provision(payload, *, actor, ip_address=None):
    if actor.role.code != RoleCode.MANAGER:
        raise ForbiddenError('Chỉ Manager được cấp tài khoản người nhận.')
    if (not isinstance(payload, dict) or set(payload) - {'student_ids', 'confirm'}
            or payload.get('confirm') is not True):
        raise AppError('Manager cần xác nhận rõ việc cấp tài khoản cho các học viên được chọn.', 422)
    selected = _ids(payload.get('student_ids'), required=True)
    plan = coverage(selected, actor=actor)
    if plan['summary']['blocked']:
        raise ConflictError('Có tài khoản đã liên kết nhưng bị khóa/thu hồi hoặc trùng tên đăng nhập; cần kiểm tra riêng, không tự đặt lại mật khẩu.',
                            errors={'recipientCoverage': plan})
    role = db.session.scalar(select(Role).where(Role.code == RoleCode.STUDENT_PARENT))
    if role is None:
        raise ConflictError('Chưa có vai trò Học viên / Phụ huynh trong hệ thống.')
    credentials = []
    for student in plan['students']:
        if student['status'] == 'READY':
            continue
        # Range lock and unique username constraint prevent concurrent provisioning.
        if _one('SELECT id FROM users WITH(UPDLOCK,HOLDLOCK) WHERE username=:name', {'name': student['username']}):
            raise ConflictError('Tên đăng nhập vừa được sử dụng; tải lại danh sách người nhận.')
        password = 'Neko!' + secrets.token_urlsafe(24)
        user = User(username=student['username'], full_name=student['name'], email=None, phone=None,
                    password_hash=hash_password(password), role=role, status='ACTIVE')
        db.session.add(user)
        db.session.flush()
        link_id = db.session.execute(text("""INSERT INTO student_user_links
            (user_id,student_id,relationship,can_view,created_by) OUTPUT INSERTED.id
            VALUES(:user,:student,'SELF',1,:actor)"""),
            {'user': user.id, 'student': student['studentId'], 'actor': actor.id}).scalar_one()
        _audit('users', user.id, {'action': 'MANAGER_CONFIRMED_STUDENT_ONBOARDING',
            'username': user.username, 'role': 'STUDENT_PARENT', 'student_id': student['studentId'],
            'contact_information_invented': False}, actor, ip_address)
        _audit('student_user_links', link_id, {'user_id': user.id, 'student_id': student['studentId'],
            'relationship': 'SELF', 'can_view': True}, actor, ip_address)
        credentials.append({'studentId': student['studentId'], 'studentCode': student['studentCode'],
                            'username': user.username, 'password': password})
    return {'created': len(credentials), 'existing': plan['summary']['ready'], 'credentials': credentials,
            'coverage': coverage(selected, actor=actor), 'emailsSent': 0, 'notificationsSent': 0,
            'message': 'Đã cấp tài khoản và liên kết. Mật khẩu chỉ hiển thị trong kết quả này; hãy lưu riêng để bàn giao trực tiếp.'}
