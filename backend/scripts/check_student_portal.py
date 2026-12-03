"""HTTP smoke checks and read-only legacy totals after the portal integration.

Only login changes authentication audit/last-login metadata. No business mutation
endpoints are called. Requires the local demo running on ports 8000 and 5173.
"""
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

BACKEND=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BACKEND))

from sqlalchemy import text
from app import create_app
from app.extensions import db

BASE='http://127.0.0.1:8000/api/v1'


def http(path,*,token=None,payload=None):
    headers={'Content-Type':'application/json'}
    if token:
        headers['Authorization']='Bearer '+token
    request=Request(BASE+path,data=json.dumps(payload).encode() if payload is not None else None,headers=headers)
    with urlopen(request,timeout=20) as response:
        return response.status,response.read(),response.headers.get('Content-Type','')


def run():
    report={'accounts':{},'files':[]}
    routes={'mg01':['/manager/catalog','/manager/dashboard','/manager/student-portal/inbox','/manager/announcements/options'],
        'gv01':['/lecturer/classes','/lecturer/documents'], 'tg01':['/assistant/workspace'],
        'ph01':['/student-portal/bootstrap'],'hv01':['/student-portal/bootstrap']}
    for username,paths in routes.items():
        password=os.getenv('NEKO_PORTAL_DEMO_PASSWORD','Neko@2026') if username in ('ph01','hv01') else 'Neko@2026'
        status,raw,_=http('/auth/login',payload={'username':username,'password':password})
        assert status==200
        token=json.loads(raw)['access_token']
        checked=[]
        for path in paths:
            status,raw,mime=http(path,token=token)
            assert status==200 and 'json' in mime
            data=json.loads(raw)
            checked.append({'path':path,'status':status})
            if path=='/student-portal/bootstrap':
                assert len(data['hocVien'])==(2 if username=='ph01' else 1)
                assert data['ketQua'] and data['diemDanh'] and data['lichHoc'] and data['hoaDon']
                assert all(result['goiY'] for result in data['ketQua'])
                enrolled={item['maKhoa'] for item in data['ghiDanh'] if item['trangThai']=='dangHoc'}
                assert all(course['chuongTrinh'] for course in data['khoaHoc'] if course['ma'] in enrolled)
                if username=='ph01':
                    for file in data['taiLieu']:
                        file_status,content,file_mime=http(file['downloadPath'],token=token)
                        assert file_status==200 and content
                        if file['loai']=='DOCX':
                            with ZipFile(BytesIO(content)) as archive:
                                assert archive.testzip() is None and 'word/document.xml' in archive.namelist()
                        elif file['loai']=='MP3':
                            assert content[:3]==b'ID3' or content[0]==255
                        report['files'].append({'type':file['loai'],'bytes':len(content),'mime':file_mime,'status':file_status})
                    report['parent_counts']={key:len(data[key]) for key in ('hocVien','khoaHoc','ghiDanh','lichHoc','diemDanh','ketQua','taiLieu','hoaDon','thongBao')}
        report['accounts'][username]=checked
    app=create_app('development')
    with app.app_context():
        assert db.session.execute(text('SELECT DB_NAME()')).scalar_one()=='NEKO_EDU'
        row=db.session.execute(text("SELECT COUNT(*) AS n,SUM(base_amount) AS base,SUM(final_amount) AS final,SUM(paid_amount) AS paid FROM tuition_invoices WHERE invoice_code NOT LIKE 'DEMO-P-HV0%' ")).one()
        assert tuple(map(int,row))==(488,488000000,478000000,417800000)
        for table,column,count,total in [('payments','amount',427,417800000),('finance_transactions','amount',469,727286000),('staff_payrolls','total_amount',39,152380000)]:
            actual=db.session.execute(text(f'SELECT COUNT(*),SUM({column}) FROM {table}')).one()
            assert tuple(map(int,actual))==(count,total)
        report['legacy_financial_data']='unchanged'
        report['revision']=db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
    target=BACKEND/'.local-backups/student-portal-live-check.json'
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':
    try:
        run()
    except HTTPError as exc:
        print(f'FAIL: HTTP {exc.code}; no credentials printed.',file=sys.stderr)
        raise SystemExit(1)
    except Exception as exc:
        print('FAIL: '+type(exc).__name__+'; details omitted.',file=sys.stderr)
        raise SystemExit(1)
