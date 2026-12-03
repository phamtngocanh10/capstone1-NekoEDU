"""Read-only smoke check of the admissions page contract against the local DB."""
import argparse
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from flask_jwt_extended import create_access_token
from sqlalchemy import event, text
from app import create_app
from app.extensions import db
from app.models import User


def run(*, check_live=False):
    app = create_app()
    with app.app_context():
        def only_select(conn, cursor, statement, parameters, context, executemany):
            if not statement.lstrip().upper().startswith("SELECT "):
                raise AssertionError("Admissions smoke check only permits SELECT")

        event.listen(db.engine, 'before_cursor_execute', only_select)
        try:
            user_id = db.session.execute(text("SELECT id FROM users WHERE username='mg01'")).scalar_one()
            user = db.session.get(User, user_id)
            token = create_access_token(identity=user, additional_claims={'ver': user.auth_version})
            response = app.test_client().get('/api/v1/manager/admissions/forecast/overview',
                headers={'Authorization': 'Bearer ' + token})
            assert response.status_code == 200, response.get_json()
            data = response.get_json()
            actual = db.session.execute(text("""SELECT COUNT(*) FROM class_enrollments e
                JOIN students s ON s.id=e.student_id JOIN classes c ON c.id=e.class_id
                WHERE e.enrolled_date<DATEFROMPARTS(YEAR(GETDATE()),MONTH(GETDATE()),1)
                AND s.student_code NOT LIKE 'DEMO-%' AND c.class_code NOT LIKE 'DEMO-%'""")).scalar_one()
            assert sum(item['value'] for item in data['ENROLLMENT_HISTORY']) == actual
            assert len(data['ENROLLMENT_HISTORY']) == data['DATA_STATUS']['enrollment_months']
            assert data['DATA_STATUS']['forecast_reason']
            assert data['DATA_STATUS']['retention_reason']
            assert data['DATA_STATUS']['dropout_history_reason']
            if not data['summary']['completed']:
                assert data['summary']['retentionRate'] is None
                assert data['REENROLL'] == []
            # No data is published or fabricated by a GET.
            if not data['DATA_STATUS']['published_scopes']:
                assert not data['FORECASTS'] and not data['MONTHS'] and not data['YEAR']
            unauthorized = app.test_client().get('/api/v1/manager/admissions/forecast/overview')
            assert unauthorized.status_code == 401
            report = {'status': response.status_code, 'unauthenticated_status': unauthorized.status_code,
                      'data_status': data['DATA_STATUS'], 'enrollment_history': data['ENROLLMENT_HISTORY'],
                      'recorded_enrollment_events': actual, 'summary': data['summary'],
                      'database_writes': 0}
            if check_live:
                request = Request('http://127.0.0.1:8000/api/v1/manager/admissions/forecast/overview',
                                  headers={'Authorization': 'Bearer ' + token})
                with urlopen(request, timeout=20) as live_response:
                    live_data = json.load(live_response)
                    assert live_data['ENROLLMENT_HISTORY'] == data['ENROLLMENT_HISTORY']
                    assert live_data['DATA_STATUS'] == data['DATA_STATUS']
                    report['live_http_status'] = live_response.status
        finally:
            db.session.rollback()
            event.remove(db.engine, 'before_cursor_execute', only_select)
    destination = BACKEND / '.local-backups' / 'admissions-display-check.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Also verify the running demo HTTP server')
    run(check_live=parser.parse_args().live)
