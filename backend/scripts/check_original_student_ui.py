"""Verify the restored frontend with one existing Student/Parent's live, scoped data.

No account/password changes, test notices, or business writes. Tokens and source
records remain in memory; the Node render subprocess receives data on stdin.
"""
import json
import hashlib
from pathlib import Path
import subprocess
import sys
from urllib.request import Request, urlopen

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from flask_jwt_extended import create_access_token
from sqlalchemy import text
from app import create_app
from app.extensions import db
from app.models import User
from app.services.customer_text import course_description, session_note
from run_recipient_workflow_tests import fingerprints


def main():
    app = create_app()
    with app.app_context():
        before = fingerprints(db.engine)
        account = db.session.execute(text("""SELECT TOP 1 u.id FROM users u JOIN roles r ON r.id=u.role_id
            WHERE r.code='STUDENT_PARENT' AND u.status='ACTIVE' AND u.deleted_at IS NULL
            AND (EXISTS(SELECT 1 FROM students s WHERE s.user_id=u.id)
                 OR EXISTS(SELECT 1 FROM student_user_links l WHERE l.user_id=u.id AND l.can_view=1))
            ORDER BY u.id""")).scalar_one_or_none()
        if account is None:
            raise SystemExit('No existing linked Student/Parent account available for a live render check; no account was created.')
        user = db.session.get(User, account)
        token = create_access_token(identity=user, additional_claims={'ver': user.auth_version})
        expected_ids = {str(s) for s in db.session.execute(text("""SELECT id FROM students WHERE user_id=:actor
            UNION SELECT student_id FROM student_user_links WHERE user_id=:actor AND can_view=1"""), {'actor': account}).scalars()}
        db.session.rollback()
        request = Request('http://127.0.0.1:8000/api/v1/student-portal/bootstrap', headers={'Authorization': 'Bearer ' + token})
        with urlopen(request, timeout=30) as response:
            assert response.status == 200
            data = json.load(response)
        assert {s['ma'] for s in data['hocVien']} == expected_ids
        assert all(i['maHocVien'] in expected_ids for i in data['hoaDon'])
        assert all(r['maHocVien'] in expected_ids for r in data['ketQua'])
        assert all(c['moTa'] == course_description(c['moTa']) for c in data['khoaHoc'])
        assert all(s['noiDung'] == session_note(s['noiDung']) for s in data['lichHoc'])
        invoice_rows = db.session.execute(text('''SELECT id,base_amount,discount_amount,final_amount,paid_amount
            FROM tuition_invoices WHERE status<>'CANCELLED' ''')).mappings().all()
        actual_invoices = {str(row['id']):row for row in invoice_rows}
        for invoice in data['hoaDon']:
            original = actual_invoices[invoice['ma']]
            assert [invoice[key] for key in ('soTienGoc','soTienGiamTru','soTien','soTienDaThanhToan','conLai')] == [
                int(original['base_amount']),int(original['discount_amount']),int(original['final_amount']),
                int(original['paid_amount']),int(original['final_amount']-original['paid_amount'])]
        assert data['paymentAccount'] == {'bankName': 'Techcombank', 'accountNumber': '2413012005',
                                         'accountHolder': 'PHAM THI NGOC ANH', 'qrImagePath': '/student-portal/payment-account/qr'}
        assert all('nhập Excel, không có người ghi gốc' not in r['nhanXet'] for r in data['ketQua'])
        assert all('(mô phỏng)' not in r['tieuDe'].lower() for r in data['ketQua'])
        qr_request = Request('http://127.0.0.1:8000/api/v1/student-portal/payment-account/qr',
                             headers={'Authorization': 'Bearer ' + token})
        with urlopen(qr_request, timeout=30) as response:
            assert response.status == 200 and response.headers.get_content_type() == 'image/jpeg'
            assert hashlib.sha256(response.read()).hexdigest() == 'd8a7c12e7b57a4d47bb2bb95495cdbfd9fd4fba62396804797d09579859a0cf0'
        result = subprocess.run(['node', 'scripts/check_original_student_ui.mjs'], cwd=BACKEND.parent / 'frontend',
                                input=json.dumps(data, ensure_ascii=False), encoding='utf-8', check=False)
        assert fingerprints(db.engine) == before
        print('Live Student/Parent role and record scope verified; actual business tables unchanged.')
        return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
