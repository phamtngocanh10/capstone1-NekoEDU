"""Apply confirmed center salary defaults and prepare a reviewable foreign draft.

No attendance, paid salary, session allocation, tuition, or credentials are inferred.
Foreign classes stay unassigned until a Manager explicitly activates the draft.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys

BACKEND=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BACKEND))
from sqlalchemy import text
from app import create_app
from app.extensions import db
from app.models import AuditAction,AuditLog,User
from app.services import foreign_teaching_service
from activate_actual_staff import inventory
from package_handoff import protect_directory,sql_backup
from run_recipient_workflow_tests import fingerprints


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    with create_app().app_context():
        staff=inventory()
        targets=[r for r in staff if r['position']=='LECTURER' and r['staff_code'].startswith('GVVN')]
        if len(targets)!=5:
            raise RuntimeError('Actual Vietnamese teacher inventory differs; review before applying')
        actor_id=db.session.execute(text("""SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
            WHERE u.username='mg01' AND r.code='MANAGER' AND u.status='ACTIVE' AND u.deleted_at IS NULL""")).scalar_one()
        missing=[]
        for target in targets:
            current=db.session.execute(text('SELECT * FROM staff_salary_policies WHERE staff_id=:id'),{'id':target['staff_id']}).mappings().one_or_none()
            if current is None:
                missing.append(target)
            elif (int(current['base_salary']),current['included_class_count'],int(current['extra_hourly_rate']),
                  bool(current['extra_rate_confirmed']),bool(current['default_from_start']),current['effective_from'])!=(6000000,4,90000,True,True,None):
                raise RuntimeError('An existing salary policy differs; do not overwrite Manager configuration')
        draft=db.session.execute(text("SELECT TOP 1 id FROM foreign_teaching_plans WHERE status='DRAFT' ORDER BY id DESC")).scalar_one_or_none()
        plan={'policies_to_configure':[r['staff_code'] for r in missing],'base_salary':6000000,
            'included_classes':4,'extra_hourly_rate':90000,'confirmed_from_center_beginning':True,
            'foreign_draft_needed':draft is None,'foreign_effective_date_proposal':str(foreign_teaching_service.today()),
            'activate_foreign_plan':False,'apply':args.apply}
        if not args.apply:
            print(json.dumps(plan))
            return
        if not missing and draft is not None:
            print(json.dumps({**plan,'already_configured':True,'draft_plan_id':draft}))
            return
        before=fingerprints(db.engine)
        db.session.rollback()
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        output=BACKEND/'.local-backups'/('actual-staff-policy-'+stamp)
        output.mkdir(exist_ok=False)
        protect_directory(output)
        backup=sql_backup(output,stamp)
        for target in missing:
            db.session.execute(text('''INSERT INTO staff_salary_policies
                (staff_id,base_salary,included_class_count,extra_hourly_rate,extra_rate_confirmed,default_from_start,updated_by)
                VALUES(:staff,6000000,4,90000,1,1,:actor)'''),{'staff':target['staff_id'],'actor':actor_id})
            db.session.add(AuditLog(actor_user_id=actor_id,action=AuditAction.CREATE,
                entity_name='staff_salary_policies',entity_id=target['staff_id'],
                new_data={'baseSalary':6000000,'includedClassCount':4,'extraRate':90000,
                    'extraRateConfirmed':True,'defaultFromStart':True,'confirmation':'CENTER_OWNER_INSTRUCTION'}))
        db.session.commit()
        actor=db.session.get(User,actor_id)
        if draft is None:
            data=foreign_teaching_service.create({'effectiveFrom':foreign_teaching_service.today()},actor=actor,ip_address=None)
            draft=next(p['id'] for p in data['plans'] if p['status']=='DRAFT')
        data=foreign_teaching_service.catalog(actor=actor)
        chosen=next(p for p in data['plans'] if p['id']==draft)
        unchanged=fingerprints(db.engine)==before
        result={**plan,'configured_policies':len(missing),'draft_plan_id':draft,
            'foreign_loads':chosen['teacherLoads'],'foreign_status':chosen['status'],
            'actual_business_data_unchanged':unchanged,'backup_verified':backup['restore_verifyonly_checksum']}
        (output/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        if not unchanged or chosen['status']!='DRAFT':
            raise RuntimeError('Unexpected actual data change; inspect the private backup')
        print(json.dumps(result,ensure_ascii=True))


if __name__=='__main__':
    main()
