"""Read-only trace of the three invoices shown in the reported HS001 UI issue."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from app import create_app
from app.extensions import db
from run_recipient_workflow_tests import fingerprints
sys.stdout.reconfigure(encoding='utf-8')


def main():
    app = create_app()
    with app.app_context():
        assert db.session.execute(text('SELECT DB_NAME()')).scalar_one() == 'NEKO_EDU'
        before = fingerprints(db.engine)
        records = db.session.execute(text('''SELECT i.invoice_code,i.billing_month,i.base_amount,
            i.discount_amount,i.policy_discount_snapshot,i.manual_adjustment_snapshot,
            i.final_amount,i.paid_amount,i.final_amount-i.paid_amount AS remaining,i.due_date
            FROM tuition_invoices i JOIN students s ON s.id=i.student_id
            WHERE s.student_code=:code ORDER BY i.due_date,i.id'''), {'code': 'HS001'}).mappings().all()
        source = db.session.execute(text("""SELECT record_json FROM app_source_records
            WHERE sheet_name=N'HoaDon_HocPhi' AND record_json LIKE :pattern ORDER BY row_number"""),
            {'pattern': '%HS001%'}).scalars().all()
        print(json.dumps({'invoices': [dict(row) for row in records],
                          'original_invoice_rows': [json.loads(row) for row in source]}, ensure_ascii=False, default=str))
        assert fingerprints(db.engine) == before
        print('Actual business data unchanged: True')


if __name__ == '__main__':
    main()
