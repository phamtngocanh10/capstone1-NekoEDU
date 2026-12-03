"""Manager-only, explicit publication of locally trained portable AI outputs."""
from flask import jsonify, request
from flask_jwt_extended import current_user
from flask_smorest import Blueprint
from app.common.errors import AppError
from app.middlewares.auth import auth_required
from app.models import RoleCode
from app.routers.lecturer_router import transactional
from app.services import ai_service

router = Blueprint('manager_ai', __name__, description='Mô hình AI và kịch bản có nguồn dữ liệu rõ ràng')


@router.route('/status', methods=['GET'])
@auth_required(RoleCode.MANAGER)
def status():
    return jsonify(ai_service.status())


@router.route('/preview', methods=['GET'])
@auth_required(RoleCode.MANAGER)
def preview():
    return jsonify(ai_service.preview(request.args.get('as_of')))


@router.route('/refresh', methods=['POST'])
@auth_required(RoleCode.MANAGER)
@transactional
def refresh():
    value = request.get_json(silent=True)
    if value is None:
        value = {}
    if not isinstance(value, dict) or set(value) - {'as_of'}:
        raise AppError('Chỉ chấp nhận ngày as_of; dữ liệu dự báo phải do máy chủ tính.', 422)
    return jsonify(ai_service.refresh(actor=current_user, as_of=value.get('as_of'), ip_address=request.remote_addr))
