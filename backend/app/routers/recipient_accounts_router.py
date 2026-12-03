from flask import jsonify, request
from flask_jwt_extended import current_user
from flask_smorest import Blueprint
from app.middlewares.auth import auth_required
from app.models import RoleCode
from app.services import recipient_accounts_service as service

router = Blueprint('recipient_accounts', __name__, description='Manager cấp tài khoản và kiểm tra người nhận trong ứng dụng')


@router.route('/manager/recipient-accounts', methods=['GET'])
@auth_required(RoleCode.MANAGER)
def coverage():
    response = jsonify(service.coverage(actor=current_user))
    response.headers['Cache-Control'] = 'no-store'
    return response


@router.route('/manager/recipient-accounts/provision', methods=['POST'])
@auth_required(RoleCode.MANAGER)
def provision():
    response = jsonify(service.provision(request.get_json(silent=True), actor=current_user, ip_address=request.remote_addr))
    response.headers['Cache-Control'] = 'no-store'
    return response
