"""Add labelled demo portal records without resetting the existing SQL database."""
import argparse
import json
import os
from pathlib import Path
import sys

BACKEND=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BACKEND))

from sqlalchemy import text
from app import create_app
from app.extensions import db
from app.services.student_portal_seed import seed_portal


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-database',required=True)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    app=create_app('development')
    with app.app_context():
        actual=db.session.execute(text('SELECT DB_NAME()')).scalar_one()
        revision=db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        if actual!=args.expected_database or not (actual=='NEKO_EDU' or actual.lower().endswith('_test')) or revision!='0015':
            raise RuntimeError('Unexpected database or schema; no data written.')
        if not args.apply:
            print(json.dumps({'database':actual,'revision':revision,'mode':'read-only','apply_required':True}))
            return
        password=os.getenv('NEKO_PORTAL_DEMO_PASSWORD','Neko@2026')
        if len(password)<8:
            raise RuntimeError('Demo password must contain at least 8 characters.')
        audio=Path('D:/NekoEDU-FE/frontend/public/student-parent/audio-practice.mp3')
        result=seed_portal(password=password,audio_path=audio)
        print(json.dumps({'database':actual,**result},ensure_ascii=False))


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        # Driver exceptions may expose connection details. Print only the safe type.
        print('FAIL: '+type(exc).__name__+'; no partial seed committed.',file=sys.stderr)
        raise SystemExit(1)
