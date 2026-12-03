from flask import request
from flask_jwt_extended import current_user
from flask_smorest import Blueprint

from app.middlewares.auth import auth_required
from app.models import RoleCode
from app.schemas.payroll_schema import PayrollMonthSchema, PayrollSettingsSchema, StaffWorkSchema, PayrollPaymentSchema
from app.services import payroll_service as service

router = Blueprint('payroll', __name__, description='Bảng công và đối soát lương giảng viên, trợ giảng')


@router.route('/manager/payroll', methods=['GET'])
@auth_required(RoleCode.MANAGER)
@router.arguments(PayrollMonthSchema, location='query')
def summary(query):
    return service.summary(query['month'], actor=current_user)


@router.route('/manager/payroll/<string:month>/staff/<int:staff_id>', methods=['GET'])
@auth_required(RoleCode.MANAGER)
def detail(month, staff_id):
    return service.detail(month, staff_id, actor=current_user)


@router.route('/manager/payroll/<string:month>/staff/<int:staff_id>', methods=['PUT'])
@auth_required(RoleCode.MANAGER)
@router.arguments(PayrollSettingsSchema)
def settings(payload, month, staff_id):
    return service.save_settings(month, staff_id, payload, actor=current_user, ip_address=request.remote_addr)


@router.route('/manager/payroll/<string:month>/staff/<int:staff_id>/sessions/<int:session_id>', methods=['PUT'])
@auth_required(RoleCode.MANAGER)
@router.arguments(StaffWorkSchema)
def save_work(payload, month, staff_id, session_id):
    return service.save_work(month, staff_id, session_id, payload, actor=current_user, ip_address=request.remote_addr)


@router.route('/manager/payroll/<string:month>/staff/<int:staff_id>/approve', methods=['POST'])
@auth_required(RoleCode.MANAGER)
def approve(month, staff_id):
    return service.approve(month, staff_id, actor=current_user, ip_address=request.remote_addr)


@router.route('/manager/payroll/<string:month>/staff/<int:staff_id>/pay', methods=['POST'])
@auth_required(RoleCode.MANAGER)
@router.arguments(PayrollPaymentSchema)
def pay(payload, month, staff_id):
    return service.pay(month, staff_id, payload, actor=current_user, ip_address=request.remote_addr)


@router.route('/staff/payroll', methods=['GET'])
@auth_required(RoleCode.LECTURER, RoleCode.TEACHING_ASSISTANT)
@router.arguments(PayrollMonthSchema, location='query')
def personal(query):
    return service.personal(query['month'], actor=current_user)
