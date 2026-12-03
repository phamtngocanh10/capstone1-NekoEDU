"""Read-only live checks for recipient coverage and billing-month print data.

Creates scoped tokens in memory; never provisions accounts or sends reminders.
"""
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flask_jwt_extended import create_access_token
from sqlalchemy import text
from app import create_app
from app.extensions import db
from app.models import User
from run_recipient_workflow_tests import fingerprints


def request(path, token=None):
    try:
        headers = {'Authorization': 'Bearer ' + token} if token else {}
        with urlopen(Request('http://127.0.0.1:8000/api/v1' + path, headers=headers), timeout=30) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, None


def main():
    app = create_app()
    with app.app_context():
        before = fingerprints(db.engine)
        tokens = {}
        for role in ('MANAGER', 'LECTURER'):
            user_id = db.session.execute(text("SELECT TOP 1 u.id FROM users u JOIN roles r ON r.id=u.role_id WHERE r.code=:role AND u.status='ACTIVE' AND u.deleted_at IS NULL ORDER BY u.id"), {'role': role}).scalar_one()
            user = db.session.get(User, user_id)
            tokens[role] = create_access_token(identity=user, additional_claims={'ver': user.auth_version})
        student_code = db.session.execute(text("SELECT TOP 1 s.student_code FROM students s JOIN tuition_invoices i ON i.student_id=s.id JOIN payments p ON p.invoice_id=i.id WHERE i.status<>'CANCELLED' ORDER BY s.id")).scalar_one()
        expected = db.session.execute(text("SELECT COUNT(*) FROM students WHERE status='ACTIVE'")).scalar_one()
        db.session.rollback()
        endpoint = '/manager/recipient-accounts'
        assert request(endpoint)[0] == 401
        assert request(endpoint, tokens['LECTURER'])[0] == 403
        status, coverage = request(endpoint, tokens['MANAGER'])
        assert status == 200 and coverage['summary']['students'] == expected
        assert len(coverage['students']) == expected
        assert all(s['classIds'] is not None and isinstance(s['recipientCount'], int) for s in coverage['students'])
        status, options = request('/manager/announcements/options', tokens['MANAGER'])
        assert status == 200 and options['recipientCoverage']['summary'] == coverage['summary']
        assert options['channelAvailability'] == {'inApp': True, 'email': False, 'push': False}
        status, history = request('/manager/students/' + student_code + '/payments', tokens['MANAGER'])
        assert status == 200, f'Payment history HTTP status {status}'
        assert history['items'] and history['payments'], 'Selected paid student must expose invoices and payments'
        assert all(i['billingMonth'] and i['invoiceCode'] and i['className'] for i in history['items'])
        assert all(str(p['invoice_id']) in {str(i['backendId']) for i in history['items']} for p in history['payments'])
        status, inbox = request('/manager/student-portal/inbox', tokens['MANAGER'])
        assert status == 200 and isinstance(inbox['items'], list)
        assert all('proof' in item for item in inbox['items'] if item['type'] == 'payment')
        assert fingerprints(db.engine) == before
        print(json.dumps({'coverage': coverage['summary'], 'manager': 200, 'lecturer': 403, 'anonymous': 401,
                          'billing_month_fields': True, 'in_app_only': True, 'payment_review_inbox': True,
                          'business_data_unchanged': True}))


if __name__ == '__main__':
    main()
