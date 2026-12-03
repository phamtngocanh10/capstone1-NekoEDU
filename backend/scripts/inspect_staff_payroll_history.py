"""Read only the payroll history and its date range; never print credentials."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from app import create_app
from app.extensions import db

with create_app().app_context():
    if db.session.execute(text('SELECT DB_NAME()')).scalar_one()!='NEKO_EDU':
        raise RuntimeError('Unexpected database')
    rows=[dict(r) for r in db.session.execute(text('''SELECT p.id,sp.staff_code,p.payroll_month,
        p.status,p.calculation_basis,p.session_count,p.rate_per_session,p.teaching_hours,p.hourly_rate,
        p.bonus,p.deduction,p.total_amount,
        (SELECT COUNT(*) FROM finance_transactions f WHERE f.payroll_id=p.id) AS recorded_disbursements
        FROM staff_payrolls p JOIN staff_profiles sp ON sp.id=p.staff_id ORDER BY p.payroll_month,sp.staff_code''')).mappings()]
    print(json.dumps({'saved_payroll_count':len(rows),'payrolls':rows},default=str,ensure_ascii=True))
