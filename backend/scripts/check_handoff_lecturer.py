"""Verify one provisioned Lecturer's credentials and read/deny scopes without business writes.

Default requests use a scoped test token and SELECT-only internal API checks.
--live sends GETs to localhost. --login explicitly verifies the real login API;
that normal login updates last_login_at and adds a LOGIN audit record only.
Never prints a password, hash, token, response body or student information.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from flask_jwt_extended import create_access_token
from sqlalchemy import event, text
from app import create_app
from app.common.security import verify_password
from app.extensions import db
from app.models import User
from prepare_handoff_account import PRIVATE_ROOT, protected_state

BUSINESS_TABLES = ('students', 'guardians', 'classes', 'class_enrollments', 'class_sessions',
                   'attendances', 'assessments', 'assessment_results', 'assessment_workflows',
                   'tuition_invoices', 'tuition_invoice_items', 'payments', 'finance_transactions',
                   'center_monthly_actuals', 'staff_profiles')


def business_fingerprints():
    result = {}
    for table in BUSINESS_TABLES:
        # Aggregate only in memory. No source records or hashes are printed.
        order = {'center_monthly_actuals': 'import_id,month',
                 'assessment_workflows': 'assessment_id'}.get(table, 'id')
        rows = db.session.execute(text(f'SELECT * FROM [{table}] ORDER BY '
                                       + order
                                       + ' FOR JSON PATH,INCLUDE_NULL_VALUES')).scalars().all()
        result[table] = hashlib.sha256(''.join(rows).encode('utf-8')).hexdigest()
    return result


@contextmanager
def select_only():
    engine = db.engine

    def guard(conn, cursor, statement, parameters, context, executemany):
        if not statement.lstrip().upper().startswith('SELECT'):
            raise RuntimeError('Read-only GET probe blocked a SQL write')
    event.listen(engine, 'before_cursor_execute', guard)
    try:
        yield
    finally:
        event.remove(engine, 'before_cursor_execute', guard)
        db.session.rollback()


def request_json(app, path, *, headers=None, payload=None, live=False):
    if live:
        body = json.dumps(payload).encode('utf-8') if payload is not None else None
        request = Request('http://127.0.0.1:8000/api/v1' + path, data=body,
                          headers={**(headers or {}), **({'Content-Type': 'application/json'} if body else {})},
                          method='POST' if payload is not None else 'GET')
        try:
            with urlopen(request, timeout=30) as response:
                return response.status, json.load(response)
        except HTTPError as exc:
            return exc.code, None
    client = app.test_client()
    response = (client.post if payload is not None else client.get)(
        '/api/v1' + path, headers=headers or {}, **({'json': payload} if payload is not None else {}))
    return response.status_code, response.get_json(silent=True)


def run(credentials_path, *, live=False, login=False):
    path = credentials_path.resolve()
    if not path.is_relative_to(PRIVATE_ROOT.resolve()) or path.name != 'lecturer_credentials.json':
        raise RuntimeError('Credentials must be the private file produced by prepare_handoff_account.py')
    credentials = json.loads(path.read_text(encoding='utf-8'))
    if credentials.get('phase') != 'applied_verified' or credentials.get('username') != 'gvvn01':
        raise RuntimeError('This account has not completed the reviewed provisioning step')
    app = create_app()
    with app.app_context():
        if db.session.execute(text('SELECT DB_NAME()')).scalar_one() != 'NEKO_EDU':
            raise RuntimeError('Unexpected database')
        user = db.session.get(User, int(credentials['user_id']))
        if (not user or user.username != credentials['username'] or user.status != 'ACTIVE'
                or user.role.code != 'LECTURER' or user.deleted_at is not None):
            raise RuntimeError('Account status or role is not the expected Lecturer')
        if not verify_password(credentials['password'], user.password_hash):
            raise RuntimeError('Saved credentials do not match the provisioned account')
        staff_id = db.session.execute(text("SELECT id FROM staff_profiles WHERE user_id=:id AND position='LECTURER' AND status='ACTIVE'"),
                                     {'id': user.id}).scalar_one()
        expected_ids = {str(row[0]) for row in db.session.execute(text("""SELECT c.id FROM classes c WHERE
            c.lecturer_id=:staff OR c.assistant_id=:staff OR EXISTS(SELECT 1 FROM class_sessions s
            WHERE s.class_id=c.id AND (s.lecturer_id=:staff OR s.assistant_id=:staff))"""), {'staff': staff_id})}
        own_ids = [str(row[0]) for row in db.session.execute(text('SELECT id FROM classes WHERE lecturer_id=:staff ORDER BY id'),
                                                           {'staff': staff_id})]
        if not own_ids:
            raise RuntimeError('The provisioned Lecturer has no assigned classes')
        own_session = db.session.execute(text("""SELECT TOP 1 s.id,s.session_date FROM class_sessions s
            WHERE s.lecturer_id=:staff ORDER BY s.session_date DESC,s.id DESC"""), {'staff': staff_id}).first()
        foreign_class = db.session.execute(text("""SELECT TOP 1 c.id FROM classes c WHERE
            c.lecturer_id<>:staff AND (c.assistant_id IS NULL OR c.assistant_id<>:staff)
            AND NOT EXISTS(SELECT 1 FROM class_sessions s WHERE s.class_id=c.id
              AND (s.lecturer_id=:staff OR s.assistant_id=:staff)) ORDER BY c.id"""), {'staff': staff_id}).scalar_one_or_none()
        state_before = protected_state(exclude_user_id=user.id)
        business_before = business_fingerprints()
        user_id = user.id
        auth_version = user.auth_version
        db.session.rollback()
        if login:
            status, response = request_json(app, '/auth/login', payload={
                'username': credentials['username'], 'password': credentials['password']}, live=live)
            if status != 200 or not isinstance(response, dict) or not response.get('access_token'):
                raise RuntimeError('Actual login API verification failed')
            token = response['access_token']
        else:
            user = db.session.get(User, user_id)
            token = create_access_token(identity=user, additional_claims={'ver': auth_version})
        headers = {'Authorization': 'Bearer ' + token}
        checks = []

        def check(path, expected=200):
            with select_only():
                status, body = request_json(app, path, headers=headers, live=live)
            if status != expected:
                raise RuntimeError('API scope verification failed: ' + path)
            checks.append({'path': path, 'status': status, 'expected': expected})
            return body

        me = check('/auth/me')
        if me['username'] != credentials['username']:
            raise RuntimeError('Current user differs from the provisioned account')
        classes = check('/lecturer/classes')
        if {str(item['id']) for item in classes} != expected_ids:
            raise RuntimeError('Lecturer classes differ from the existing SQL assignments')
        for class_id in own_ids:
            check('/lecturer/classes/' + class_id + '/students')
            check('/lecturer/classes/' + class_id + '/comments')
        if own_session:
            check('/lecturer/sessions?date=' + own_session.session_date.isoformat())
            check('/lecturer/sessions/' + str(own_session.id) + '/attendance')
        check('/lecturer/documents')
        check('/lecturer/assistants')
        for manager_path in ('/manager/accounts', '/manager/ledger', '/manager/catalog', '/manager/ai/status'):
            check(manager_path, 403)
        if foreign_class:
            check('/lecturer/classes/' + str(foreign_class) + '/students', 403)
        db.session.expire_all()
        if protected_state(exclude_user_id=user_id) != state_before or business_fingerprints() != business_before:
            raise RuntimeError('Protected account or business state changed during verification')
        db.session.rollback()
        return {'ok': True, 'username': credentials['username'], 'role': 'LECTURER',
                'password_verified': True, 'live': live, 'actual_login_verified': login,
                'token_mode': 'real_login' if login else 'scoped_read_test_token',
                'authentication_write_scope': 'last_login_at_and_LOGIN_audit_only' if login else 'none',
                'assigned_classes': len(own_ids), 'checks': checks, 'passed': len(checks),
                'business_state_unchanged': True, 'other_accounts_and_assignments_unchanged': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--credentials', type=Path, required=True)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--login', action='store_true', help='Explicitly verify login API; permits its normal auth audit/last-login update')
    args = parser.parse_args()
    try:
        result = run(args.credentials, live=args.live, login=args.login)
        destination = args.credentials.resolve().parent / 'lecturer_check.json'
        destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({**result, 'report_file': str(destination)}, ensure_ascii=True))
        return 0
    except Exception as exc:
        print(json.dumps({'ok': False, 'error_type': type(exc).__name__,
                          'message': 'Account verification stopped; credentials and response bodies were not printed.'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
