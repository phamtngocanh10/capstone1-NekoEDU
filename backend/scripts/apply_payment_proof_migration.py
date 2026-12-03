"""Plan or apply only migration0018 after a verified SQL COPY_ONLY backup.

Never restores/resets the database or changes existing invoices and payments.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from flask_migrate import upgrade
from sqlalchemy import text
from app import create_app
from app.extensions import db
from package_handoff import protect_directory, sql_backup
from run_recipient_workflow_tests import fingerprints


def request_state():
    rows = db.session.execute(text('''SELECT id,invoice_id,requested_by,method,amount,reference,
        status,request_key,payment_id,created_at,reviewed_by,reviewed_at,review_note
        FROM portal_payment_requests ORDER BY id FOR JSON PATH,INCLUDE_NULL_VALUES''')).scalars()
    return hashlib.sha256(''.join(rows).encode('utf-8')).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        identity = db.session.execute(text("SELECT DB_NAME(),CAST(SERVERPROPERTY('InstanceName') AS nvarchar(100))")).one()
        if tuple(identity) != ('NEKO_EDU', 'SQLEXPRESS'):
            raise SystemExit('Unexpected database/instance; nothing changed.')
        revision = db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        if revision not in ('0017', '0018'):
            raise SystemExit('Unexpected schema revision; nothing changed.')
        exists = db.session.execute(text("SELECT COUNT(*) FROM sys.columns WHERE object_id=OBJECT_ID('dbo.portal_payment_requests') AND name='proof_file_id'")).scalar_one()
        before = fingerprints(db.engine)
        requests_before = request_state()
        db.session.rollback()
        plan = {'database': identity[0], 'from_revision': revision, 'to_revision': '0018',
                'change': 'nullable proof_file_id foreign key only', 'apply': args.apply,
                'existing_business_data_will_be_rewritten': False}
        if not args.apply or revision == '0018':
            if revision == '0018' and not exists:
                raise SystemExit('Schema0018 is inconsistent; investigate before changing anything.')
            print(json.dumps(plan))
            return
        if exists:
            raise SystemExit('Unexpected pre-existing proof column; nothing changed.')
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        output = BACKEND / '.local-backups' / ('payment-proof-migration-' + stamp)
        output.mkdir(exist_ok=False)
        protect_directory(output)
        backup = sql_backup(output, stamp)
        if not backup.get('restore_verifyonly_checksum'):
            raise SystemExit('Backup was not verified; migration not applied.')
        upgrade(directory=str(BACKEND / 'migrations'), revision='0018')
        db.session.remove()
        current = db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        columns = db.session.execute(text("SELECT is_nullable FROM sys.columns WHERE object_id=OBJECT_ID('dbo.portal_payment_requests') AND name='proof_file_id'")).scalars().all()
        links = db.session.execute(text("""SELECT COUNT(*) FROM sys.foreign_key_columns fc
            JOIN sys.columns c ON c.object_id=fc.parent_object_id AND c.column_id=fc.parent_column_id
            WHERE fc.parent_object_id=OBJECT_ID('dbo.portal_payment_requests') AND c.name='proof_file_id'
            AND fc.referenced_object_id=OBJECT_ID('dbo.stored_files')""")).scalar_one()
        unchanged = fingerprints(db.engine) == before
        requests_unchanged = request_state() == requests_before
        result = {**plan, 'revision': current, 'nullable_column': columns == [True],
                  'proof_file_foreign_key': links == 1, 'actual_business_data_unchanged': unchanged,
                  'existing_payment_requests_unchanged': requests_unchanged,
                  'backup': backup}
        (output / 'migration-verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        if current != '0018' or columns != [True] or links != 1 or not unchanged or not requests_unchanged:
            raise SystemExit('Post-migration verification failed; see private migration report.')
        print(json.dumps(result))


if __name__ == '__main__':
    main()
