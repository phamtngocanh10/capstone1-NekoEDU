"""Formalize only actual classes.assistant_id assignments, with their existing rights.

No teacher/class/session allocations, passwords, grading grants or finance change.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

BACKEND=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BACKEND))
from sqlalchemy import text
from app import create_app
from app.extensions import db
from app.models import AuditAction, AuditLog
from app.services import lecturer_service
from activate_actual_staff import inventory
from package_handoff import protect_directory, sql_backup
from run_recipient_workflow_tests import fingerprints


def plan():
    staff=inventory()
    links=[dict(r) for r in db.session.execute(text("""SELECT c.id AS class_id,c.name AS class_name,
        c.assistant_id,sp.staff_code,u.username FROM classes c
        JOIN staff_profiles sp ON sp.id=c.assistant_id JOIN users u ON u.id=sp.user_id
        WHERE c.assistant_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM class_assistant_assignments ca
          WHERE ca.class_id=c.id AND ca.assistant_id=c.assistant_id) ORDER BY c.id""")).mappings()]
    if any(r['account_status']!='ACTIVE' for r in staff):
        raise RuntimeError('Activate actual staff accounts first')
    return {'mode':'dry_run','active_lecturers':sum(r['position']=='LECTURER' for r in staff),
        'active_assistants':sum(r['position']=='TEACHING_ASSISTANT' for r in staff),
        'links_to_add':links,'permissions':['attendance','roster'],'allocation_changes':0,
        'password_changes':0,'grading_grant_changes':0}


def apply(review):
    if not review['links_to_add']:
        return {**review,'mode':'already_linked','created':0}
    before=fingerprints(db.engine)
    accounts=[tuple(r) for r in db.session.execute(text('SELECT id,status,password_hash,auth_version FROM users ORDER BY id'))]
    existing=[tuple(r) for r in db.session.execute(text('SELECT * FROM class_assistant_assignments ORDER BY id'))]
    actor=db.session.execute(text("""SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
        WHERE u.username='mg01' AND r.code='MANAGER' AND u.status='ACTIVE' AND u.deleted_at IS NULL""")).scalar_one()
    db.session.rollback()
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output=BACKEND/'.local-backups'/('actual-assistant-links-'+stamp)
    output.mkdir(exist_ok=False)
    protect_directory(output)
    backup=sql_backup(output,stamp)
    created=[]
    try:
        if plan()!=review:
            raise RuntimeError('Plan changed after backup')
        for row in review['links_to_add']:
            ident=lecturer_service.run("""INSERT INTO class_assistant_assignments
                (class_id,assistant_id,can_attend,can_view_roster,can_upload_documents,assigned_by)
                OUTPUT INSERTED.id VALUES(:cid,:sid,1,1,0,:actor)""",cid=row['class_id'],sid=row['assistant_id'],actor=actor).scalar_one()
            created.append(ident)
            db.session.add(AuditLog(actor_user_id=actor,action=AuditAction.CREATE,
                entity_name='class_assistant_assignments',entity_id=ident,new_data={
                    'class_id':row['class_id'],'assistant_id':row['assistant_id'],
                    'permissions':['attendance','roster'],'mode':'LINK_EXISTING_ACTUAL_ASSIGNMENT'}))
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    remaining=plan()['links_to_add']
    after_accounts=[tuple(r) for r in db.session.execute(text('SELECT id,status,password_hash,auth_version FROM users ORDER BY id'))]
    after_existing=[tuple(r) for r in db.session.execute(text('SELECT * FROM class_assistant_assignments ORDER BY id')) if r[0] not in created]
    result={**review,'mode':'applied','created':len(created),'all_actual_classes_linked':not remaining,
        'business_data_unchanged':fingerprints(db.engine)==before,
        'accounts_unchanged':accounts==after_accounts,'prior_assignments_unchanged':existing==after_existing,
        'backup_verified':backup['restore_verifyonly_checksum'],'verification_file':str(output/'verification.json')}
    (output/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    if not all(result[k] for k in ('all_actual_classes_linked','business_data_unchanged','accounts_unchanged','prior_assignments_unchanged')):
        raise RuntimeError('Post-apply verification failed; inspect the private backup')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    with create_app().app_context():
        review=plan()
        print(json.dumps(apply(review) if args.apply else review,ensure_ascii=True))


if __name__=='__main__':
    main()
