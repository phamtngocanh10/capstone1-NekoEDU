"""Receiving account supplied by the center; never contains payment status logic."""
import json
from pathlib import Path

from app.common.errors import AppError

BACKEND = Path(__file__).resolve().parents[2]
CONFIG = BACKEND / 'config' / 'center_payment_account.json'


def _configuration():
    data = json.loads(CONFIG.read_text(encoding='utf-8'))
    if (not isinstance(data.get('bankName'), str) or not data['bankName'].strip()
            or not isinstance(data.get('accountHolder'), str) or not data['accountHolder'].strip()
            or not isinstance(data.get('accountNumber'), str) or not data['accountNumber'].isdigit()):
        raise AppError('Thông tin nhận chuyển khoản chưa được cấu hình đầy đủ.', 503)
    return data


def payment_account():
    data = _configuration()
    return {key: data[key] for key in ('bankName', 'accountNumber', 'accountHolder')} | {
        'qrImagePath': '/student-portal/payment-account/qr',
    }


def qr_image_path():
    data = _configuration()
    path = (BACKEND / data['qrImage']).resolve()
    if not path.is_relative_to((BACKEND / 'assets' / 'payment').resolve()) or not path.is_file():
        raise AppError('Mã QR chuyển khoản chưa được cập nhật.', 503)
    return path
