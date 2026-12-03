"""Reset exactly ta01/gvnn01 after explicit owner authorization.

Existing users, roles, classes and finance are preserved. Secrets are written only
to an owner-protected Git-ignored directory; routine output contains no passwords.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import secrets
import sys

BACKEND=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BACKEND))
from sqlalchemy import text
from app import create_app
from app.common.security import hash_password,verify_password
from app.extensions import db
from app.models import AuditAction,AuditLog,User
from activate_actual_staff import inventory,assignment_state
from check_handoff_lecturer import request_json
from package_handoff import protect_directory
from prepare_handoff_account import account_snapshot,write_private
from run_recipient_workflow_tests import fingerprints

TARGETS={'ta01':('TA01','TEACHING_ASSISTANT'),'gvnn01':('GVNN01','LECTURER')}


def password():
    alphabet='ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'
    while True:
        value=''.join(secrets.choice(alphabet) for _ in range(16))+'!'
        if any(c.islower() for c in value) and any(c.isupper() for c in value) and any(c.isdigit() for c in value):
            return value


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    app=create_app()
    with app.app_context():
        staff=inventory()
        selected=[r for r in staff if r['username'] in TARGETS]
        if {r['username'] for r in selected}!=set(TARGETS):
            raise RuntimeError('The two authorized accounts were not found')
        for row in selected:
            if (row['staff_code'],row['role_code'])!=TARGETS[row['username']] or row['account_status']!='ACTIVE':
                raise RuntimeError('Authorized account identity or status differs; nothing changed')
        if not args.apply:
            print(json.dumps({'mode':'dry_run','usernames':sorted(TARGETS),'password_resets':2,'role_or_class_changes':0}))
            return
        users=db.session.query(User).order_by(User.id).all()
        original={u.id:account_snapshot(u) for u in users}
        target_ids={r['user_id'] for r in selected}
        business=fingerprints(db.engine)
        assignments=assignment_state()
        health_status,_=request_json(app,'/health',live=True)
        if health_status!=200:
            raise RuntimeError('Live API is not available; nothing changed')
        output=BACKEND/'.local-backups'/('requested-staff-passwords-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
        output.mkdir(exist_ok=False)
        protect_directory(output)
        write_private(output/'original-accounts.json',[original[i] for i in sorted(target_ids)])
        credentials=[{'user_id':r['user_id'],'username':r['username'],'name':r['full_name'],
            'role':r['role_code'],'password':password()} for r in selected]
        record={'state':'prepared','accounts':credentials}
        write_private(output/'credentials.json',record)
        try:
            for entry in credentials:
                user=db.session.get(User,entry['user_id'])
                if account_snapshot(user)!=original[user.id]:
                    raise RuntimeError('Account changed after review')
                if verify_password(entry['password'],user.password_hash):
                    raise RuntimeError('Generated password matches the current password; nothing changed')
                user.password_hash=hash_password(entry['password'])
                user.auth_version+=1
                user.updated_at=datetime.now(timezone.utc)
                db.session.add(AuditLog(actor_user_id=None,action=AuditAction.UPDATE,
                    entity_name='users',entity_id=user.id,
                    old_data={'password_changed':False},
                    new_data={'password_changed':True,'mode':'LOCAL_AUTHORIZED_RESET','authorization':'OWNER_REQUEST_TA01_GVNN01'}))
            db.session.flush()
            if any(account_snapshot(u)!=original[u.id] for u in db.session.query(User).all() if u.id not in target_ids):
                raise RuntimeError('An unrelated account changed; rolling back')
            if assignment_state()!=assignments:
                raise RuntimeError('An unrelated assignment changed; rolling back')
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        record['state']='applied_pending_login_verification'
        (output/'credentials.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        for entry in credentials:
            db.session.expire_all()
            user=db.session.get(User,entry['user_id'])
            if (not verify_password(entry['password'],user.password_hash)
                    or user.auth_version!=original[user.id]['auth_version']+1
                    or user.status!='ACTIVE' or user.role.code!=entry['role']):
                raise RuntimeError('Post-reset credential verification failed; inspect private backup')
            status,body=request_json(app,'/auth/login',payload={'username':entry['username'],
                'password':entry['password']},live=True)
            if status!=200 or not body.get('access_token') or body['user']['username']!=entry['username']:
                raise RuntimeError('Reset completed but live login could not be verified; inspect private credential file')
            me_status,_=request_json(app,'/auth/me',headers={'Authorization':'Bearer '+body['access_token']},live=True)
            if me_status!=200:
                raise RuntimeError('Login token verification failed')
            entry['live_login_verified']=True
        db.session.expire_all()
        other_accounts_unchanged=all(account_snapshot(u)==original[u.id] for u in db.session.query(User).all() if u.id not in target_ids)
        if not other_accounts_unchanged or fingerprints(db.engine)!=business or assignment_state()!=assignments:
            raise RuntimeError('Unexpected unrelated state change; inspect private backup')
        record['state']='applied_verified'
        (output/'credentials.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        result={'ok':True,'passwords_reset':sorted(TARGETS),'live_login_verified':True,
            'other_accounts_and_business_unchanged':True,'credentials_file':str(output/'credentials.json')}
        write_private(output/'verification.json',result)
        print(json.dumps(result))


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'ok':False,'error_type':type(exc).__name__,
            'message':'Stopped; no secret printed. If reset began, inspect the latest private requested-staff-passwords folder before retrying.'}))
        raise SystemExit(1)
