from flask import jsonify, send_file
from flask_smorest import Blueprint

from app.middlewares.auth import auth_required
from app.models import RoleCode
from app.services.payment_account_service import payment_account, qr_image_path

router = Blueprint('payment_account', __name__, description='Thông tin nhận chuyển khoản học phí')


@router.route('/student-portal/payment-account', methods=['GET'])
@auth_required(RoleCode.STUDENT_PARENT, RoleCode.MANAGER)
def account():
    response = jsonify(payment_account())
    response.headers['Cache-Control'] = 'private, no-store'
    return response


@router.route('/student-portal/payment-account/qr', methods=['GET'])
@auth_required(RoleCode.STUDENT_PARENT, RoleCode.MANAGER)
def qr():
    response = send_file(qr_image_path(), mimetype='image/jpeg', download_name='NEKO-EDU-chuyen-khoan.jpg')
    response.headers['Cache-Control'] = 'private, no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response
