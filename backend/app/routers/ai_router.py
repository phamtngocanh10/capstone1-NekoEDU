"""Manager-only, explicit publication of locally trained portable AI outputs."""
from flask import jsonify, request
from flask_jwt_extended import current_user
from flask_smorest import Blueprint
from app.common.errors import AppError
from app.middlewares.auth import auth_required
from app.models import RoleCode
from app.routers.lecturer_router import transactional
from app.services import ai_bridge_service, ai_service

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


@router.route('/tuition/calculate', methods=['POST'])
@auth_required(RoleCode.MANAGER)
def calculate_tuition():
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        raise AppError('Dữ liệu đầu vào phải là đối tượng JSON.', 422)
    return jsonify(ai_bridge_service.calculate_eight_session_tuition(payload))


@router.route('/tuition/what-if', methods=['POST'])
@auth_required(RoleCode.MANAGER)
def simulate_tuition_whatif():
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        raise AppError('Dữ liệu mô phỏng What-If phải là đối tượng JSON.', 422)
    return jsonify(ai_bridge_service.simulate_student_whatif(payload))


@router.route('/financial', methods=['GET'])
@auth_required(RoleCode.MANAGER)
def financial_ai():
    horizon = request.args.get('horizon', default=3, type=int)
    return jsonify(ai_bridge_service.get_financial_ai_overview(horizon=horizon))


@router.route('/financial-warnings/review', methods=['POST'])
@auth_required(RoleCode.MANAGER)
@transactional
def review_financial_warning():
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        raise AppError('Dữ liệu duyệt cảnh báo phải là đối tượng JSON.', 422)
    return jsonify(ai_bridge_service.review_financial_warning(payload, actor=current_user, ip_address=request.remote_addr))


@router.route('/governance', methods=['GET'])
@auth_required(RoleCode.MANAGER)
def governance():
    return jsonify(ai_bridge_service.get_ai_governance_dashboard())


@router.route('/reconcile-actuals', methods=['POST'])
@auth_required(RoleCode.MANAGER)
def reconcile_actuals():
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        raise AppError('Dữ liệu đối soát phải là đối tượng JSON.', 422)
    return jsonify(ai_bridge_service.trigger_reconcile_actuals(payload))


@router.route('/students/<string:student_id>/evaluation', methods=['GET'])
@auth_required(RoleCode.MANAGER)
def student_ai_evaluation(student_id: str):
    return jsonify(ai_bridge_service.get_student_ai_evaluation(student_id))
