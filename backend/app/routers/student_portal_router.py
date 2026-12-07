"""Validated API contracts for the Student/Parent screens and Manager inbox."""
from flask import jsonify, request
from flask_jwt_extended import current_user
from flask_smorest import Blueprint
from marshmallow import EXCLUDE, Schema, fields, validate

from app.middlewares.auth import auth_required
from app.models import RoleCode
from app.services import student_portal_service as service

router = Blueprint('student_portal', __name__, description='Học viên / Phụ huynh: dữ liệu SQL theo tài khoản')
manager_router = Blueprint('student_portal_manager', __name__, description='Tiếp nhận và duyệt yêu cầu học viên')
NONBLANK = validate.Regexp(r'\S', error='Nội dung không được để trống.')


class RegistrationSchema(Schema):
    maHocVien = fields.Integer(required=True, validate=validate.Range(min=1))
    maKhoa = fields.Integer(required=True, validate=validate.Range(min=1))
    phuongThuc = fields.String(required=True, validate=validate.OneOf(['chuyenKhoan','tienMat']))


class ReviewSchema(Schema):
    maHocVien = fields.Integer(required=True, validate=validate.Range(min=1))
    maKhoa = fields.Integer(required=True, validate=validate.Range(min=1))
    chatLuongGiangDay = fields.Integer(required=True, strict=True, validate=validate.Range(min=1,max=5))
    coSoVatChat = fields.Integer(required=True, strict=True, validate=validate.Range(min=1,max=5))
    hoTroTrungTam = fields.Integer(required=True, strict=True, validate=validate.Range(min=1,max=5))
    nhanXet = fields.String(required=True, validate=[validate.Length(max=1000),NONBLANK])


class PaymentProofSchema(Schema):
    name = fields.String(required=True, validate=[validate.Length(min=1, max=255), NONBLANK])
    mime = fields.String(required=True, validate=validate.OneOf(['image/png', 'image/jpeg', 'image/webp', 'application/pdf']))
    content = fields.String(required=True, validate=validate.Length(min=1, max=13981016))


class LeaveRequestSchema(Schema):
    maHocVien = fields.Integer(required=True, validate=validate.Range(min=1))
    loaiDon = fields.String(required=True, validate=validate.OneOf(['LEAVE', 'HOLD']))
    tuNgay = fields.Date(required=True)
    denNgay = fields.Date(required=True)
    lyDo = fields.String(required=True, validate=[validate.Length(min=3, max=500), NONBLANK])


class FeedbackCreateSchema(Schema):
    maHocVien = fields.Integer(required=True, validate=validate.Range(min=1))
    phanLoai = fields.String(required=True, validate=validate.OneOf(['Lớp học', 'Giảng viên', 'Học phí', 'Cơ sở vật chất', 'Dịch vụ', 'Khác']))
    tieuDe = fields.String(required=True, validate=[validate.Length(min=2, max=150), NONBLANK])
    noiDung = fields.String(required=True, validate=[validate.Length(min=5, max=2000), NONBLANK])


class PaymentRequestSchema(Schema):
    maHocVien = fields.Integer(validate=validate.Range(min=1))
    phuongThuc = fields.String(required=True, validate=validate.OneOf(['chuyenKhoan','tienMat']))
    requestKey = fields.String(required=True, validate=validate.Regexp(r'^[A-Za-z0-9_-]{8,64}$'))
    reference = fields.String(load_default='', validate=validate.Length(max=150))
    proof = fields.Nested(PaymentProofSchema, allow_none=True, load_default=None)


class ReadSchema(Schema):
    isRead = fields.Boolean(required=True)


class PortalReplySchema(Schema):
    maHocVien = fields.Integer(required=True, validate=validate.Range(min=1))
    noiDung = fields.String(required=True, validate=[validate.Length(max=2000),NONBLANK])


class ProfileSchema(Schema):
    class Meta:
        unknown = EXCLUDE  # Form includes its display-only account ID.
    ten = fields.String(required=True, validate=[validate.Length(min=2,max=100),NONBLANK])
    email = fields.Email(required=True, validate=validate.Length(max=150))
    dienThoai = fields.String(required=True, validate=validate.Regexp(r'^0\d{9}$'))
    diaChi = fields.String(load_default='', validate=validate.Length(max=255))
    anhDaiDien = fields.String(load_default='', validate=validate.Length(max=1500000))


class DecisionSchema(Schema):
    approve = fields.Boolean(required=True)
    note = fields.String(load_default='',validate=validate.Length(max=1000))


@router.route('/bootstrap',methods=['GET'])
@auth_required(RoleCode.STUDENT_PARENT)
def bootstrap():
    return jsonify(service.bootstrap(actor=current_user))


@router.route('/registrations',methods=['POST'])
@auth_required(RoleCode.STUDENT_PARENT)
@router.arguments(RegistrationSchema)
def register(payload):
    return jsonify(service.register(payload,actor=current_user,ip_address=request.remote_addr)),201


@router.route('/reviews',methods=['POST'])
@auth_required(RoleCode.STUDENT_PARENT)
@router.arguments(ReviewSchema)
def review(payload):
    return jsonify(service.review(payload,actor=current_user,ip_address=request.remote_addr)),201


@router.route('/leave-requests',methods=['POST'])
@auth_required(RoleCode.STUDENT_PARENT)
@router.arguments(LeaveRequestSchema)
def create_leave_request(payload):
    return jsonify(service.create_leave_request(payload,actor=current_user,ip_address=request.remote_addr)),201


@router.route('/feedback',methods=['POST'])
@auth_required(RoleCode.STUDENT_PARENT)
@router.arguments(FeedbackCreateSchema)
def create_feedback(payload):
    return jsonify(service.create_feedback(payload,actor=current_user,ip_address=request.remote_addr)),201


@router.route('/invoices/<int:invoice_id>/payment-requests',methods=['POST'])
@auth_required(RoleCode.STUDENT_PARENT)
@router.arguments(PaymentRequestSchema)
def payment_request(payload,invoice_id):
    return jsonify(service.payment_request(invoice_id,payload,actor=current_user,ip_address=request.remote_addr)),201


@router.route('/payment-requests/<int:request_id>/proof', methods=['GET'])
@auth_required(RoleCode.STUDENT_PARENT)
def payment_proof(request_id):
    response = jsonify(service.payment_proof(request_id, actor=current_user))
    response.headers['Cache-Control'] = 'private, no-store'
    return response


@router.route('/payment-requests/<int:request_id>/proof/download', methods=['GET'])
@auth_required(RoleCode.STUDENT_PARENT)
def download_payment_proof(request_id):
    return service.download_payment_proof(request_id, actor=current_user)


@router.route('/notifications/<int:notification_id>/read',methods=['PATCH'])
@auth_required(RoleCode.STUDENT_PARENT)
@router.arguments(ReadSchema)
def read_notification(payload,notification_id):
    return jsonify(service.read_notification(notification_id,payload['isRead'],actor=current_user,ip_address=request.remote_addr))


@router.route('/notifications/read-all',methods=['POST'])
@auth_required(RoleCode.STUDENT_PARENT)
def read_all():
    return jsonify(service.read_all(actor=current_user,ip_address=request.remote_addr))


@router.route('/notifications/<int:notification_id>/replies',methods=['POST'])
@auth_required(RoleCode.STUDENT_PARENT)
@router.arguments(PortalReplySchema)
def reply(payload,notification_id):
    return jsonify(service.reply(notification_id,payload,actor=current_user,ip_address=request.remote_addr)),201


@router.route('/profile',methods=['PUT'])
@auth_required(RoleCode.STUDENT_PARENT)
@router.arguments(ProfileSchema)
def profile(payload):
    return jsonify(service.profile(payload,actor=current_user,ip_address=request.remote_addr))


@router.route('/documents/<int:document_id>/download',methods=['GET'])
@auth_required(RoleCode.STUDENT_PARENT)
def download_document(document_id):
    return service.download_document(document_id,actor=current_user)


@router.route('/notification-files/<int:file_id>/download',methods=['GET'])
@auth_required(RoleCode.STUDENT_PARENT)
def download_notification_file(file_id):
    return service.download_notification_file(file_id,actor=current_user)


@manager_router.route('/inbox',methods=['GET'])
@auth_required(RoleCode.MANAGER)
def inbox():
    return jsonify(service.manager_inbox(actor=current_user))


@manager_router.route('/registrations/<int:request_id>/review',methods=['POST'])
@auth_required(RoleCode.MANAGER)
@manager_router.arguments(DecisionSchema)
def decide_registration(payload,request_id):
    return jsonify(service.decide_registration(request_id,payload,actor=current_user,ip_address=request.remote_addr))


@manager_router.route('/payment-requests/<int:request_id>/review',methods=['POST'])
@auth_required(RoleCode.MANAGER)
@manager_router.arguments(DecisionSchema)
def decide_payment(payload,request_id):
    return jsonify(service.decide_payment(request_id,payload,actor=current_user,ip_address=request.remote_addr))


@manager_router.route('/payment-requests/<int:request_id>/proof', methods=['GET'])
@auth_required(RoleCode.MANAGER)
def manager_payment_proof(request_id):
    response = jsonify(service.payment_proof(request_id, actor=current_user))
    response.headers['Cache-Control'] = 'private, no-store'
    return response


@manager_router.route('/payment-requests/<int:request_id>/proof/download', methods=['GET'])
@auth_required(RoleCode.MANAGER)
def manager_download_payment_proof(request_id):
    return service.download_payment_proof(request_id, actor=current_user)


@manager_router.route('/leave-requests/<int:request_id>/review',methods=['POST'])
@auth_required(RoleCode.MANAGER)
@manager_router.arguments(DecisionSchema)
def decide_leave(payload,request_id):
    return jsonify(service.decide_leave(request_id,payload,actor=current_user,ip_address=request.remote_addr))


@manager_router.route('/feedback/<int:feedback_id>/resolve',methods=['POST'])
@auth_required(RoleCode.MANAGER)
@manager_router.arguments(DecisionSchema)
def resolve_feedback(payload,feedback_id):
    return jsonify(service.resolve_feedback(feedback_id,payload,actor=current_user,ip_address=request.remote_addr))


class PortalTemplateSchema(Schema):
    title = fields.String(required=True,validate=[validate.Length(max=200),NONBLANK])
    content = fields.String(required=True,validate=[validate.Length(max=2000),NONBLANK])
    messageType = fields.String(required=True,validate=validate.OneOf(['SCHEDULE','TUITION','ASSESSMENT','EVENT','SYSTEM']))


@manager_router.route('/templates',methods=['GET'])
@auth_required(RoleCode.MANAGER)
def templates():
    return jsonify(service.templates())


@manager_router.route('/templates',methods=['POST'])
@auth_required(RoleCode.MANAGER)
@manager_router.arguments(PortalTemplateSchema)
def create_template(payload):
    return jsonify(service.save_template(payload,actor=current_user,ip_address=request.remote_addr)),201


@manager_router.route('/templates/<int:template_id>',methods=['DELETE'])
@auth_required(RoleCode.MANAGER)
def delete_template(template_id):
    return jsonify(service.deactivate_template(template_id,actor=current_user,ip_address=request.remote_addr))


@manager_router.route('/templates/<int:template_id>',methods=['PUT'])
@auth_required(RoleCode.MANAGER)
@manager_router.arguments(PortalTemplateSchema)
def update_template(payload,template_id):
    return jsonify(service.save_template(payload,template_id=template_id,actor=current_user,ip_address=request.remote_addr))


class PortalCurriculumUnitSchema(Schema):
    donVi=fields.String(required=True,validate=[validate.Length(max=50),NONBLANK])
    ten=fields.String(required=True,validate=[validate.Length(max=255),NONBLANK])
    trangThai=fields.String(required=True,validate=validate.OneOf(['sapToi','dangHoc','hoanThanh']))


class PortalCurriculumSchema(Schema):
    units=fields.List(fields.Nested(PortalCurriculumUnitSchema),required=True,validate=validate.Length(max=50))


@manager_router.route('/classes/<int:class_id>/curriculum',methods=['GET'])
@auth_required(RoleCode.MANAGER)
def get_curriculum(class_id):
    return jsonify(service.curriculum(class_id))


@manager_router.route('/classes/<int:class_id>/curriculum',methods=['PUT'])
@auth_required(RoleCode.MANAGER)
@manager_router.arguments(PortalCurriculumSchema)
def put_curriculum(payload,class_id):
    return jsonify(service.save_curriculum(class_id,payload,actor=current_user,ip_address=request.remote_addr))
