"""Center supplied payment instructions: correct details, original QR, authenticated reads."""
import hashlib

from app.services.payment_account_service import payment_account, qr_image_path

P = '/api/v1/student-portal/payment-account'


def test_payment_account_and_qr_require_login_and_allowed_role(client, users, auth_header):
    for path in (P, P + '/qr'):
        assert client.get(path).status_code == 401
        for role in ('lecturer', 'assistant'):
            assert client.get(path, headers=auth_header(users[role])).status_code == 403
    expected = {'bankName': 'Techcombank', 'accountNumber': '2413012005',
                'accountHolder': 'PHAM THI NGOC ANH', 'qrImagePath': '/student-portal/payment-account/qr'}
    assert payment_account() == expected
    supplied_bytes = qr_image_path().read_bytes()
    assert hashlib.sha256(supplied_bytes).hexdigest() == 'd8a7c12e7b57a4d47bb2bb95495cdbfd9fd4fba62396804797d09579859a0cf0'
    for role in ('manager', 'student'):
        details = client.get(P, headers=auth_header(users[role]))
        assert details.status_code == 200 and details.get_json() == expected
        qr = client.get(P + '/qr', headers=auth_header(users[role]))
        assert qr.status_code == 200 and qr.data == supplied_bytes
        assert qr.mimetype == 'image/jpeg'
        assert qr.headers['Cache-Control'] == 'private, no-store'
        assert qr.headers['X-Content-Type-Options'] == 'nosniff'
        assert '1796037121855' not in qr.headers.get('Content-Disposition', '')
