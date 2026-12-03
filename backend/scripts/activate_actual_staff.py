"""Inspect or activate only existing real teacher/TA accounts, preserving assignments.

Passwords are generated only for locked/inactive accounts, never printed, and saved
in a private Git-ignored directory. Existing active credentials are preserved.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from sqlalchemy import text
from app import create_app
from app.common.security import hash_password, verify_password
from app.extensions import db
from app.models import AuditAction, AuditLog, User
from app.services.data_context import actual_import
from package_handoff import protect_directory, sql_backup
from prepare_handoff_account import account_snapshot, strong_password, write_private, SOURCE_SHA256
from run_recipient_workflow_tests import fingerprints


def digest_query(sql):
    return hashlib.sha256(''.join(db.session.execute(text(sql)).scalars()).encode('utf-8')).hexdigest()


def assignment_state():
    return {table: digest_query(f'SELECT * FROM {table} ORDER BY id FOR JSON PATH,INCLUDE_NULL_VALUES')
            for table in ('class_assistant_assignments', 'class_schedules', 'staff_profiles')}


def inventory():
    if tuple(db.session.execute(text("SELECT DB_NAME(),CAST(SERVERPROPERTY('InstanceName') AS nvarchar(100))")).one()) != ('NEKO_EDU', 'SQLEXPRESS'):
        raise RuntimeError('Unexpected database identity')
    imported = actual_import()
    if not imported or imported['source_sha256'] != SOURCE_SHA256:
        raise RuntimeError('Actual source import does not match')
    source_codes = set()
    for record in db.session.execute(text("SELECT record_json FROM app_source_records WHERE import_id=:id AND sheet_name=N'DanhSachNhanVien'"), {'id': imported['id']}):
        source_codes.update(v for v in json.loads(record[0]).values() if isinstance(v, str))
    records = [dict(r) for r in db.session.execute(text("""SELECT sp.id AS staff_id,sp.user_id,sp.staff_code,sp.position,
        sp.status AS staff_status,sp.hourly_rate,sp.rate_per_session,u.username,u.full_name,u.status AS account_status,
        u.deleted_at,r.code AS role_code,
        (SELECT COUNT(*) FROM classes c WHERE c.lecturer_id=sp.id OR c.assistant_id=sp.id) AS assigned_classes,
        (SELECT COUNT(*) FROM class_sessions cs WHERE cs.lecturer_id=sp.id OR cs.assistant_id=sp.id) AS assigned_sessions,
        (SELECT COUNT(*) FROM class_assistant_assignments ca WHERE ca.assistant_id=sp.id AND ca.revoked_at IS NULL) AS assistant_links
        FROM staff_profiles sp JOIN users u ON u.id=sp.user_id JOIN roles r ON r.id=u.role_id
        WHERE sp.position IN ('LECTURER','TEACHING_ASSISTANT') ORDER BY sp.id""")).mappings()]
    for row in records:
        if row['staff_code'] not in source_codes or row['position'] != row['role_code'] or row['deleted_at']:
            raise RuntimeError('Staff source, role or deletion mismatch; inspect before activation')
        if row['staff_status'] != 'ACTIVE':
            raise RuntimeError('Inactive employment profile requires separate review')
        row.pop('deleted_at')
    return records


def apply(records):
    targets = [r for r in records if r['account_status'] != 'ACTIVE']
    if not targets:
        return {'activated': 0, 'preserved_active': len(records), 'assignment_changes': 0}
    users = db.session.query(User).order_by(User.id).all()
    target_ids = {r['user_id'] for r in targets}
    original = {u.id: account_snapshot(u) for u in users}
    business_before = fingerprints(db.engine)
    assignments_before = assignment_state()
    actor_id = db.session.execute(text("""SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
        WHERE u.username='mg01' AND r.code='MANAGER' AND u.status='ACTIVE' AND u.deleted_at IS NULL""")).scalar_one()
    db.session.rollback()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output = BACKEND / '.local-backups' / ('actual-staff-activation-' + stamp)
    output.mkdir(exist_ok=False)
    protect_directory(output)
    backup = sql_backup(output, stamp)
    write_private(output / 'accounts-original.json', [original[i] for i in sorted(target_ids)])
    credentials = [{**{key: r[key] for key in ('staff_code','username','full_name','role_code','assigned_classes')},
                    'password': strong_password(), 'user_id': r['user_id']} for r in targets]
    write_private(output / 'staff-credentials.json', {'state': 'prepared', 'accounts': credentials,
        'preserved_existing_active': [r['username'] for r in records if r['account_status']=='ACTIVE']})
    try:
        for credential in credentials:
            user = db.session.get(User, credential['user_id'])
            if account_snapshot(user) != original[user.id] or user.status == 'ACTIVE':
                raise RuntimeError('Account changed since review')
            user.status = 'ACTIVE'
            user.password_hash = hash_password(credential['password'])
            user.auth_version += 1
            user.lock_reason = user.locked_at = user.locked_by = user.locked_until = None
            user.updated_at = datetime.now(timezone.utc)
            db.session.add(AuditLog(actor_user_id=actor_id, action=AuditAction.UPDATE,
                entity_name='users',entity_id=user.id,
                old_data={'status':original[user.id]['status']},
                new_data={'status':'ACTIVE','password_changed':True,'mode':'ACTIVATE_ACTUAL_STAFF'}))
        db.session.flush()
        for credential in credentials:
            user = db.session.get(User, credential['user_id'])
            if user.status != 'ACTIVE' or not verify_password(credential['password'], user.password_hash):
                raise RuntimeError('Account activation verification failed')
        if any(account_snapshot(u) != original[u.id] for u in db.session.query(User).all() if u.id not in target_ids):
            raise RuntimeError('An unrelated account changed')
        if assignment_state() != assignments_before:
            raise RuntimeError('Assignments changed; rolling back')
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    after = inventory()
    result = {'activated':len(targets),'preserved_active':len(records)-len(targets),
        'all_actual_staff_active':all(r['account_status']=='ACTIVE' for r in after),
        'actual_business_data_unchanged': fingerprints(db.engine)==business_before,
        'assignments_unchanged':assignment_state()==assignments_before,
        'assignment_changes':0,'credentials_file':str(output/'staff-credentials.json'),
        'backup_verified':backup['restore_verifyonly_checksum']}
    (output/'staff-credentials.json').write_text(json.dumps({'state':'applied_verified','accounts':credentials,
        'preserved_existing_active':[r['username'] for r in records if r['account_status']=='ACTIVE']},
        ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (output/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    if not all(result[k] for k in ('all_actual_staff_active','actual_business_data_unchanged','assignments_unchanged')):
        raise RuntimeError('Post-commit verification failed; inspect private backup')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    with create_app().app_context():
        records=inventory()
        print(json.dumps(apply(records) if args.apply else {'mode':'dry_run','staff':records},ensure_ascii=True,default=str))


if __name__=='__main__':
    main()
