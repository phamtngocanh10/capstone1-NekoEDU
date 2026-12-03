"""Verify actual-only SQL/API data without printing source PII or access tokens."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from flask_jwt_extended import create_access_token
from sqlalchemy import text
from app import create_app
from app.extensions import db
from app.models import User
from app.services import ai_service
from app.services.data_context import actual_import


def run(live=False,publish=False):
    app=create_app()
    with app.app_context():
        assert db.session.execute(text('SELECT DB_NAME()')).scalar_one()=='NEKO_EDU'
        imported=actual_import()
        assert imported and imported['source_file']=='Nekoedudulieu.xlsx'
        assert imported['data_as_of'].isoformat()=='2026-09-30'
        expected={'students':387,'classes':15,'class_enrollments':387,'tuition_invoices':1101,
                  'payments':1188,'attendances':3561,'class_sessions':360,'assessment_results':1548,
                  'finance_transactions':32,'center_monthly_actuals':13,'staff_profiles':17}
        counts={t:db.session.execute(text(f'SELECT COUNT_BIG(*) FROM [{t}]')).scalar_one() for t in expected}
        total_sessions=counts['class_sessions']
        counts['class_sessions']=db.session.execute(text('SELECT COUNT_BIG(*) FROM class_sessions WHERE session_date<=:cutoff'),{'cutoff':imported['data_as_of']}).scalar_one()
        assert counts==expected,counts
        planned_sessions=db.session.execute(text("SELECT COUNT_BIG(*) FROM class_sessions WHERE session_date>:cutoff AND status='SCHEDULED'"),{'cutoff':imported['data_as_of']}).scalar_one()
        for table,column in [('students','student_code'),('classes','class_code'),('users','username')]:
            assert db.session.execute(text(f"SELECT COUNT(*) FROM [{table}] WHERE [{column}] LIKE 'DEMO-%'")).scalar_one()==0
        for table in ('ai_alerts','ai_forecast_runs'):
            assert db.session.execute(text(f"SELECT COUNT(*) FROM [{table}] WHERE source='SEED'")).scalar_one()==0
        assert db.session.execute(text('SELECT COUNT(*) FROM admission_leads')).scalar_one()==0
        assert db.session.execute(text("SELECT COUNT(*) FROM payments WHERE reconciliation_status='PENDING'")).scalar_one()==25
        assert db.session.execute(text('SELECT SUM(amount) FROM payments')).scalar_one()==db.session.execute(text('SELECT SUM(paid_amount) FROM tuition_invoices')).scalar_one()
        user=db.session.get(User,db.session.execute(text("SELECT id FROM users WHERE username='mg01'")).scalar_one())
        headers={'Authorization':'Bearer '+create_access_token(identity=user,additional_claims={'ver':user.auth_version})}
        preview=ai_service.preview()
        assert preview['as_of']=='2026-09-30' and preview['source']=='USER_WORKBOOK'
        assert len(preview['history']['finance'])==13
        assert len(preview['history']['active_students'])==13
        assert preview['history']['active_students'][-1]=={'month':'2026-09','value':387.0}
        assert preview['forecasts']['enrollment']==[] and preview['forecasts']['course']==[]
        assert len(preview['forecasts']['active_students'])==3
        assert preview['forecasts']['active_students'][0]['period']=='2026-10-01'
        assert preview['forecasts']['active_students'][0]['value']==418.8
        assert all(p['input_last_month']=='2026-09' and p['lower'] is None and p['upper'] is None
                   for p in preview['forecasts']['active_students'])
        assert preview['input_summary']['source_sha256']==imported['source_sha256']
        assert preview['model']['provenance']['observation_end']==preview['as_of']
        assert len(preview['forecasts']['finance'])==3
        assert preview['forecasts']['finance'][0]['period']=='2026-10-01'
        assert preview['forecasts']['finance'][0]['revenue']==331315000
        assert all(p['lower'] is None and p['upper'] is None for p in preview['forecasts']['finance'])
        assert all(a['source']=='RULE' for a in preview['alerts'])
        assert all(d['serving_mode']=='rules' and not d['validated'] for d in preview['rules']['tuition_diagnostics'])
        publication=ai_service.refresh(actor=user,ip_address=None) if publish else None
        client=app.test_client()
        checked={}
        for path in ['/auth/me','/manager/tuition','/manager/ledger','/manager/dashboard',
                     '/manager/admissions/forecast/overview','/manager/ai/status','/manager/ai/preview']:
            response=client.get('/api/v1'+path,headers=headers)
            assert response.status_code==200,(path,response.status_code,response.get_json())
            data=response.get_json()
            if path.endswith('/tuition'):
                pending=[p for p in data['items'] if p['status']=='pending']
                assert len(pending)==25
                assert all(p['pendingAmount']>0 and p['fee']==p['paid'] for p in pending)
            if path.endswith('/overview'):
                assert data['DATA_STATUS']['source']=='USER_WORKBOOK'
                assert data['DATA_STATUS']['data_as_of']=='2026-09-30'
                assert data['REENROLL']==data['DROPOUT_TREND']==[] and not data['FORECASTS']
                assert all(p.get('source')!='SEED' for p in data['PROPOSALS'])
            if path.endswith('/ai/preview'):
                assert data['history']['active_students']==preview['history']['active_students']
                assert data['forecasts']['active_students']==preview['forecasts']['active_students']
            if live:
                db.session.rollback()  # Release in-process reader/cache locks before live HTTP in another SQL connection.
                with urlopen(Request('http://127.0.0.1:8000/api/v1'+path,headers=headers),timeout=30) as r:
                    live_data=json.load(r)
                    assert r.status==200
                    if path.endswith('/overview'):
                        assert live_data['DATA_STATUS']==data['DATA_STATUS']
                    if path.endswith('/ai/preview'):
                        assert live_data['as_of']=='2026-09-30'
                        assert live_data['forecasts']['active_students']==data['forecasts']['active_students']
                        assert live_data['input_summary']['source_sha256']==imported['source_sha256']
            checked[path]=200
        class_rows=db.session.execute(text('SELECT id,class_code FROM classes ORDER BY id')).all()
        source=json.loads((Path(__file__).resolve().parents[2]/'ai/runs/workbook-20261126-e88542c3/normalized_source.json').read_text(encoding='utf-8'))
        expected_scores=Counter((r['Mã học viên'],r['Kỹ năng'],float(r['Điểm đạt']),float(r['Điểm tối đa']),str(r['Ngày công bố'])[:10]) for r in source['scores'])
        actual_scores=Counter()
        for class_id,_ in class_rows:
            path=f'/manager/grades/classes/{class_id}'
            response=client.get('/api/v1'+path,headers=headers)
            assert response.status_code==200,(path,response.status_code)
            original=response.get_json()['source_results']
            assert original['read_only'] and original['source_file']==imported['source_file']
            actual_scores.update((r['student_code'],r['skill'],r['score'],r['score_max'],r['published_at']) for r in original['items'])
            db.session.rollback()  # Release the legacy assessment reader's UPDLOCK before probing live HTTP.
            if live:
                with urlopen(Request('http://127.0.0.1:8000/api/v1'+path,headers=headers),timeout=30) as r:
                    assert json.load(r)['source_results']==original
        assert actual_scores==expected_scores
        courses=client.get('/api/v1/manager/courses',headers=headers).get_json()
        assert len(courses)==3 and sum(c['classes'] for c in courses)==15 and sum(c['students'] for c in courses)==387
        windows=client.get('/api/v1/manager/grades/windows',headers=headers).get_json()
        assert len(windows)==3 and sum(g['sourceScoreCount'] for g in windows)==1548
        result={'source_file':imported['source_file'],'source_sha256':imported['source_sha256'],
                'data_as_of':preview['as_of'],'counts':counts,'calendar_total_sessions':total_sessions,
                'calendar_planned_after_snapshot':planned_sessions,'api_checks':checked,'live':live,
                'forecast_months':[p['period'] for p in preview['forecasts']['finance']],
                'active_student_forecast_points':len(preview['forecasts']['active_students']),
                'rule_alert_count':len(preview['alerts']),'pending_reconciliation':25,'publication':publication,
                'source_grades_checked':sum(actual_scores.values()),'course_groups_checked':len(courses),
                'no_seed_records':True,'retention_dropout_not_fabricated':True}
        (Path(__file__).resolve().parents[1]/'.local-backups/actual-data-check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=True))
        db.session.rollback()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--publish-ai',action='store_true',help='Store derived forecasts/rules from verified actual data')
    args=parser.parse_args()
    run(args.live,args.publish_ai)
