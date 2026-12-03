"""Continue actual registered weekly plans, preserving original and financial data."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BACKEND))
from sqlalchemy import text
from app import create_app
from app.extensions import db
from app.services.recurring_schedule_service import sync_recurring_sessions
from package_handoff import protect_directory, sql_backup
from run_recipient_workflow_tests import fingerprints

sys.stdout.reconfigure(encoding='utf-8')


def original_sessions(last_id):
    chunks = db.session.execute(text('''SELECT * FROM class_sessions WHERE id<=:last_id
        ORDER BY id FOR JSON PATH,INCLUDE_NULL_VALUES'''),{'last_id':last_id}).scalars()
    return hashlib.sha256(''.join(chunks).encode('utf-8')).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    with create_app().app_context():
        identity=db.session.execute(text("SELECT DB_NAME(),CAST(SERVERPROPERTY('InstanceName') AS nvarchar(100))")).one()
        assert tuple(identity)==('NEKO_EDU','SQLEXPRESS'),'Unexpected application database'
        last_id=db.session.execute(text('SELECT COALESCE(MAX(id),0) FROM class_sessions')).scalar_one()
        original=original_sessions(last_id)
        before=fingerprints(db.engine)
        plan=sync_recurring_sessions(dry_run=True)
        db.session.rollback()
        print(json.dumps({'apply':args.apply,'plan':plan},ensure_ascii=False),flush=True)
        if not args.apply or not plan['created'] and not plan['rules_changed']:
            return
        if plan['conflicts']:
            raise SystemExit('Resolve schedule conflicts before applying; no plans changed.')
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        output=BACKEND/'.local-backups'/('recurring-schedules-'+stamp)
        output.mkdir(exist_ok=False)
        protect_directory(output)
        backup=sql_backup(output,stamp)
        assert backup.get('restore_verifyonly_checksum'),'Backup verification failed'
        print('Verified COPY_ONLY backup; generating planned sessions.',flush=True)
        result=sync_recurring_sessions(commit=False)
        if result['conflicts']:
            db.session.rollback()
            raise SystemExit('A schedule conflict appeared; generated plans rolled back.')
        assert original_sessions(last_id)==original,'Original sessions changed; rolling back'
        assert db.session.execute(text("SELECT COUNT(*) FROM class_sessions WHERE id>:id AND status<>'SCHEDULED'"),{'id':last_id}).scalar_one()==0
        db.session.commit()
        after=fingerprints(db.engine)
        unchanged=all(before[t]==after[t] for t in before if t!='class_sessions')
        assert unchanged and original_sessions(last_id)==original
        repeat=sync_recurring_sessions()
        assert repeat['created']==repeat['cancelled']==0 and not repeat['conflicts']
        report={'result':result,'repeat_created':repeat['created'],'original_sessions_unchanged':True,
            'other_business_tables_unchanged':unchanged,'backup':backup}
        (output/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({k:v for k,v in report.items() if k!='backup'},ensure_ascii=False))


if __name__=='__main__':
    main()
