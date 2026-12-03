"""Read-only startup check. Never applies migrations or changes data."""
from pathlib import Path
import sys

BACKEND=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BACKEND))
from sqlalchemy import inspect,text
from app import create_app
from app.extensions import db


def main():
    with create_app().app_context():
        revision=db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        required={'staff_work_logs','staff_payroll_settings','staff_salary_policies',
            'foreign_teaching_plans','foreign_teaching_rules','foreign_session_segments'}
        if revision!='0021' or not required.issubset(set(inspect(db.engine).get_table_names())):
            print(f'[Demo] Cau truc CSDL dang o phien ban {revision}; ma nguon can 0021.')
            print('[Demo] Can cap nhat CSDL mot lan co sao luu truoc khi khoi dong.')
            print(r'[Demo] Lenh cap nhat: .\.venv\Scripts\python.exe .\scripts\apply_staff_timesheet_migration.py --apply')
            return 2
        print('[Demo] Cau truc CSDL phu hop (0021).')
    return 0


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except Exception:
        print('[Demo] Khong kiem tra duoc CSDL. Kiem tra dich vu SQL Server va cau hinh DATABASE_URL.')
        raise SystemExit(1)
