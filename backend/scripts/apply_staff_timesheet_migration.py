"""Upgrade schema0018..0020 to0021 with a verified native backup and unchanged data.

Never infers attendance, salary rates, historical payroll or disbursements.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys

BACKEND=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BACKEND))
from flask_migrate import upgrade
from sqlalchemy import inspect,text
from app import create_app
from app.extensions import db
from package_handoff import protect_directory,sql_backup
from run_recipient_workflow_tests import fingerprints


def protected_tables(columns):
    result={}
    for table,names in columns.items():
        fields=','.join('['+n+']' for n in names)
        records=db.session.execute(text(f'SELECT {fields} FROM [{table}] ORDER BY id FOR JSON PATH,INCLUDE_NULL_VALUES')).scalars()
        result[table]=hashlib.sha256(''.join(records).encode('utf-8')).hexdigest()
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    with create_app().app_context():
        identity=tuple(db.session.execute(text("SELECT DB_NAME(),CAST(SERVERPROPERTY('InstanceName') AS nvarchar(100))")).one())
        if identity!=('NEKO_EDU','SQLEXPRESS'):
            raise RuntimeError('Unexpected database identity')
        revision=db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        if revision not in ('0018','0019','0020','0021'):
            raise RuntimeError('Unexpected schema revision')
        required=('staff_work_logs','staff_payroll_settings','staff_salary_policies',
                  'foreign_teaching_plans','foreign_teaching_rules','foreign_session_segments')
        plan={'database':identity[0],'from_revision':revision,'to_revision':'0021','apply':args.apply,
            'existing_attendance_finance_rates_rewritten':False}
        if revision=='0021':
            actual=set(inspect(db.engine).get_table_names())
            if not set(required).issubset(actual):
                raise RuntimeError('Schema revision0021 has missing tables; stop and review the database')
        if not args.apply or revision=='0021':
            print(json.dumps(plan))
            return
        before=fingerprints(db.engine)
        inspector=inspect(db.engine)
        columns={table:[c['name'] for c in inspector.get_columns(table)] for table in
            ('users','staff_profiles','staff_payrolls','class_assistant_assignments','class_schedules')}
        protected=protected_tables(columns)
        db.session.rollback()
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        output=BACKEND/'.local-backups'/('staff-timesheet-migration-'+stamp)
        output.mkdir(exist_ok=False)
        protect_directory(output)
        backup=sql_backup(output,stamp)
        if not backup['restore_verifyonly_checksum']:
            raise RuntimeError('Backup not verified')
        upgrade(directory=str(BACKEND/'migrations'),revision='0021')
        db.session.remove()
        current=db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        empty=all(db.session.execute(text(f'SELECT COUNT(*) FROM {table}')).scalar_one()==0
                  for table in required)
        result={**plan,'revision':current,'new_tables_empty':empty,
            'actual_business_unchanged':fingerprints(db.engine)==before,
            'accounts_assignments_rates_payrolls_unchanged':protected_tables(columns)==protected,
            'backup_verified':True,'verification_file':str(output/'verification.json')}
        (output/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        if current!='0021' or not all(result[k] for k in ('new_tables_empty','actual_business_unchanged','accounts_assignments_rates_payrolls_unchanged')):
            raise RuntimeError('Migration verification failed; inspect private backup')
        print(json.dumps(result))


if __name__=='__main__':
    main()
