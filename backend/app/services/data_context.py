"""Authoritative provenance for the user's imported, dated operational snapshot."""
from datetime import date
import json

from sqlalchemy import text
from app.extensions import db


def actual_import():
    if not db.session.execute(text("SELECT OBJECT_ID(N'dbo.app_data_imports', N'U')")).scalar():
        return None
    row = db.session.execute(text("""SELECT TOP 1 id,source_file,source_sha256,data_as_of,metadata_json
        FROM app_data_imports WHERE status='APPLIED' ORDER BY id DESC""")).mappings().first()
    if row is None:
        return None
    result = dict(row)
    result['metadata'] = json.loads(result.pop('metadata_json'))
    return result


def source_status():
    imported = actual_import()
    if imported is None:
        return {'real_data_only': True, 'source': 'NOT_IMPORTED',
                'source_label': 'Chưa nhập dữ liệu thực', 'source_file': None, 'data_as_of': None}
    return {'real_data_only': True, 'source': 'USER_WORKBOOK',
            'source_label': 'Dữ liệu trung tâm cung cấp', 'source_file': imported['source_file'],
            'data_as_of': imported['data_as_of'].isoformat(), 'source_sha256': imported['source_sha256'],
            'import_id': imported['id']}


def report_as_of():
    imported = actual_import()
    return min(date.today(), imported['data_as_of']) if imported else date.today()


def monthly_actuals(imported=None):
    imported = imported or actual_import()
    if imported is None:
        return []
    return [dict(row) for row in db.session.execute(text("""SELECT month,students,revenue,expenses,
        revenue-expenses AS profit FROM center_monthly_actuals
        WHERE import_id=:id AND month<=:cutoff ORDER BY month"""),
        {'id': imported['id'], 'cutoff': imported['data_as_of']}).mappings()]
