"""Plan (default) or explicitly provision one existing source Lecturer for handoff.

Never creates users, changes roles/assignments, prints credentials, or sends mail.
Sensitive rollback and credential files are private and Git-ignored.
"""
import argparse
import csv
from datetime import date, datetime, timezone
import io
import json
import os
from pathlib import Path
import secrets
import string
import subprocess
import sys

BACKEND = Path(__file__).resolve().parents[1]
PRIVATE_ROOT = BACKEND / '.local-backups' / 'handoff-20261130'
ALLOWED_USERNAME = 'gvvn01'
SOURCE_SHA256 = 'e88542c3806bf774f5e43870344a786274d1632242840f7a9f85a636b05ecf42'
sys.path.insert(0, str(BACKEND))

from sqlalchemy import text
from app import create_app
from app.common.security import verify_password
from app.extensions import db
from app.models import User
from app.services import management_service, user_service
from app.services.data_context import actual_import


def json_default(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError('Unsupported snapshot value')


def account_snapshot(user):
    return {column.key: getattr(user, column.key) for column in User.__table__.columns}


def protected_state(exclude_user_id=None):
    """Only compare in memory; this includes credential hashes and is never printed."""
    users = db.session.query(User).order_by(User.id).all()
    return {
        'other_accounts': [account_snapshot(u) for u in users if u.id != exclude_user_id],
        'class_assignments': [tuple(r) for r in db.session.execute(text(
            'SELECT id,lecturer_id,assistant_id FROM classes ORDER BY id'))],
        'session_assignments': [tuple(r) for r in db.session.execute(text(
            'SELECT id,class_id,lecturer_id,assistant_id FROM class_sessions ORDER BY id'))],
        'staff': [tuple(r) for r in db.session.execute(text(
            'SELECT id,user_id,staff_code,position,status FROM staff_profiles ORDER BY id'))],
    }


def select_target():
    if db.session.execute(text('SELECT DB_NAME()')).scalar_one() != 'NEKO_EDU':
        raise RuntimeError('Unexpected database; nothing changed')
    imported = actual_import()
    if (not imported or imported['source_file'] != 'Nekoedudulieu.xlsx'
            or imported['source_sha256'] != SOURCE_SHA256
            or imported['data_as_of'].isoformat() != '2026-09-30'):
        raise RuntimeError('Unexpected actual-data import; nothing changed')
    source_codes = set()
    for row in db.session.execute(text("""SELECT record_json FROM app_source_records
            WHERE import_id=:id AND sheet_name=N'DanhSachNhanVien'"""), {'id': imported['id']}):
        record = json.loads(row[0])
        source_codes.update(v for v in record.values() if isinstance(v, str) and v.startswith(('GVVN', 'GVNN')))
    rows = db.session.execute(text("""SELECT u.id,u.username,u.status,sp.id AS staff_id,sp.staff_code,
        sp.status AS staff_status,(SELECT COUNT(*) FROM classes c WHERE c.lecturer_id=sp.id) AS assigned_classes
        FROM users u JOIN roles r ON r.id=u.role_id JOIN staff_profiles sp ON sp.user_id=u.id
        WHERE r.code='LECTURER' AND sp.position='LECTURER' AND u.deleted_at IS NULL
        ORDER BY CASE WHEN u.status='ACTIVE' THEN 0 ELSE 1 END,assigned_classes DESC,u.id""")).mappings().all()
    if not rows:
        raise RuntimeError('No existing Lecturer account; nothing changed')
    active = [r for r in rows if r['status'] == 'ACTIVE']
    selected = active[0] if active else next((r for r in rows
        if r['staff_status'] == 'ACTIVE' and r['staff_code'] in source_codes), None)
    if not selected:
        raise RuntimeError('No eligible source Lecturer; nothing changed')
    plan = {
        'mode': 'dry_run', 'database': 'NEKO_EDU', 'source_file': imported['source_file'],
        'data_as_of': imported['data_as_of'].isoformat(), 'user_id': selected['id'],
        'username': selected['username'], 'staff_code': selected['staff_code'],
        'current_status': selected['status'], 'assigned_classes': selected['assigned_classes'],
        'already_active': bool(active), 'preserve_existing_active_lecturer': bool(active),
        'new_users': 0, 'role_changes': 0, 'assignment_changes': 0, 'emails_sent': 0,
        'actions': [] if active else ['private_account_backup', 'random_password_reset', 'activate_existing_lecturer'],
        'private_directory_parent': str(PRIVATE_ROOT),
    }
    if not active and selected['username'] != ALLOWED_USERNAME:
        raise RuntimeError('Candidate differs from the reviewed gvvn01 scope; nothing changed')
    if not active and selected['status'] != 'LOCKED':
        raise RuntimeError('Candidate is not the expected locked account; nothing changed')
    return plan


def private_directory(user_id):
    ignored_root = (BACKEND / '.local-backups').resolve()
    if not PRIVATE_ROOT.resolve().is_relative_to(ignored_root):
        raise RuntimeError('Private backup path leaves the ignored directory')
    name = 'lecturer-' + str(user_id) + '-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    directory = PRIVATE_ROOT / name
    directory.mkdir(parents=True, exist_ok=False)
    if os.name == 'nt':
        result = subprocess.run(['whoami.exe', '/user', '/fo', 'csv', '/nh'],
                                capture_output=True, text=True, check=True)
        identity = next(csv.reader(io.StringIO(result.stdout.strip())))
        sid = identity[1]
        if not sid.startswith('S-1-') or any(c not in string.digits + 'S-' for c in sid):
            raise RuntimeError('Cannot validate the current Windows account SID')
        # This is a newly created directory: remove inherited access before writing secrets.
        subprocess.run(['icacls.exe', str(directory), '/inheritance:r', '/grant:r',
                        '*' + sid + ':(OI)(CI)F'], capture_output=True, check=True)
    else:
        directory.chmod(0o700)
    return directory


def write_private(path, value):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, default=json_default)
        handle.write('\n')


def strong_password():
    characters = list(secrets.token_urlsafe(24) + secrets.choice(string.ascii_lowercase)
                      + secrets.choice(string.ascii_uppercase) + secrets.choice(string.digits) + '!')
    secrets.SystemRandom().shuffle(characters)
    return ''.join(characters)


def apply_plan(plan, expected_username):
    if plan['already_active']:
        return {**plan, 'mode': 'preserved_existing_active', 'changed': False}
    if expected_username != ALLOWED_USERNAME or expected_username != plan['username']:
        raise RuntimeError('--apply requires --expected-username gvvn01; nothing changed')
    actor_id = db.session.execute(text("""SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
        WHERE u.username='mg01' AND r.code='MANAGER' AND u.status='ACTIVE' AND u.deleted_at IS NULL""")).scalar_one()
    actor = db.session.get(User, actor_id)
    user = db.session.get(User, plan['user_id'])
    if user.id == actor.id or user.role.code != 'LECTURER' or user.status != 'LOCKED':
        raise RuntimeError('Account state changed after planning; nothing changed')
    original = account_snapshot(user)
    state_before = protected_state(exclude_user_id=user.id)
    audit_before = db.session.execute(text('SELECT COUNT(*) FROM audit_logs WHERE entity_name=\'users\' AND entity_id=:id'),
                                      {'id': user.id}).scalar_one()
    directory = private_directory(user.id)
    backup = directory / 'account_original.json'
    credentials = directory / 'lecturer_credentials.json'
    write_private(backup, {'purpose': 'Restore reference for this one account only; never import as business data',
                          'created_at': datetime.now(timezone.utc), 'account': original})
    password = strong_password()
    credential_record = {'purpose': 'Local handoff only; exclude from Git, source archives and reports',
                         'username': user.username, 'password': password, 'role': 'LECTURER',
                         'user_id': user.id, 'phase': 'prepared_not_yet_applied',
                         'created_at': datetime.now(timezone.utc).isoformat()}
    write_private(credentials, credential_record)
    try:
        # Reuse the audited state transition body without its intermediate commit.
        # reset_password commits both existing audit records in one transaction.
        management_service.account_state.__wrapped__(user.id, 'ACTIVE', actor, payload=None)
        user_service.reset_password(user.id, password, actor=actor, ip_address=None)
    except Exception:
        db.session.rollback()
        raise
    db.session.expire_all()
    current = db.session.get(User, user.id)
    if (current.username != original['username'] or current.role_id != original['role_id']
            or current.status != 'ACTIVE' or not verify_password(password, current.password_hash)):
        raise RuntimeError('Post-apply account verification failed; use the private backup for review')
    if protected_state(exclude_user_id=current.id) != state_before:
        raise RuntimeError('Protected account or assignment state changed; review before handoff')
    audit_after = db.session.execute(text('SELECT COUNT(*) FROM audit_logs WHERE entity_name=\'users\' AND entity_id=:id'),
                                     {'id': current.id}).scalar_one()
    if audit_after - audit_before != 2:
        raise RuntimeError('Expected two service audit records; review before handoff')
    credential_record['phase'] = 'applied_verified'
    credentials.write_text(json.dumps(credential_record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return {**plan, 'mode': 'applied', 'changed': True, 'status': current.status,
            'password_verified': True, 'audit_records_added': 2, 'protected_state_unchanged': True,
            'backup_file': str(backup), 'credentials_file': str(credentials)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Change only the reviewed existing Lecturer account')
    parser.add_argument('--expected-username', help='Required scope guard for --apply: gvvn01')
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        try:
            plan = select_target()
            result = apply_plan(plan, args.expected_username) if args.apply else plan
            print(json.dumps(result, ensure_ascii=True))
            db.session.rollback()
            return 0
        except Exception as exc:
            db.session.rollback()
            # Never print exception parameters: SQL errors may embed credential hashes.
            print(json.dumps({'ok': False, 'error_type': type(exc).__name__,
                              'message': 'Stopped; no credentials printed. If apply began, changes may have committed. Review the private backup before retrying.'}))
            return 1


if __name__ == '__main__':
    raise SystemExit(main())
