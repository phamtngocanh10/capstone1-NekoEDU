"""Real SQL portal contracts; conftest permits only an explicit disposable *_test DB."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.extensions import db
from app.models import RoleCode
from test_integration_lecturer import workflow, insert

P='/api/v1/student-portal'
M='/api/v1/manager/student-portal'
# A complete 1x1 PNG (IHDR, IDAT and IEND), never a header-only imitation.
PNG_PROOF = {'name':'chuyen-khoan.png','mime':'image/png','content':
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+nm8sAAAAASUVORK5CYII='}


@pytest.fixture
def portal(app,client,users,auth_header,workflow):
    f=workflow
    with app.app_context():
        row=db.session.execute(text('SELECT * FROM classes WHERE id=:id'),{'id':f['class_id']}).mappings().one()
        available=insert('classes',dict(class_code='PORTAL-AVAILABLE',name='Portal available class',course_id=f['course'],
            lecturer_id=row['lecturer_id'],default_room_id=row['default_room_id'],max_students=3,
            start_date=(f['now']+timedelta(days=7)).date(),end_date=(f['now']+timedelta(days=90)).date(),status='PLANNED'))
        invoice=insert('tuition_invoices',dict(invoice_code='PORTAL-INV',student_id=f['students'][0],class_id=f['class_id'],
            billing_month=f['now'].date().replace(day=1),base_amount=1000000,discount_amount=0,final_amount=1000000,
            paid_amount=0,due_date=(f['now']+timedelta(days=7)).date(),status='UNPAID',generated_by='MANUAL'))
        db.session.execute(text("INSERT INTO finance_categories(code,name,txn_type) VALUES('TUITION','Tuition','INCOME')"))
        notification=insert('notifications',dict(recipient_user_id=users['student'],notification_type='GENERAL',title='Portal notice',content='Real SQL content',created_by=users['manager']))
        file=insert('stored_files',dict(filename='portal.pdf',mime_type='application/pdf',byte_size=9,content=b'%PDF-test',sha256='a'*64,uploaded_by=users['lecturer']))
        document=insert('teaching_documents',dict(file_id=file,display_name='portal.pdf',file_extension='pdf',uploaded_by=users['lecturer']))
        db.session.execute(text('INSERT INTO teaching_document_classes(document_id,class_id,shared_by) VALUES(:doc,:cid,:actor)'),
            {'doc':document,'cid':f['class_id'],'actor':users['lecturer']})
        db.session.commit()
    return {**f,'invoice':invoice,'available':available,'notification':notification,'document':document,
        'student':f['students'][0],'student_headers':auth_header(users['student']),'manager_headers':auth_header(users['manager'])}


def bootstrap(client,f):
    response=client.get(P+'/bootstrap',headers=f['student_headers'])
    assert response.status_code==200,response.json
    return response.json


def sql(app,query,params=None):
    with app.app_context():
        return db.session.execute(text(query),params or {}).scalar_one()


def request_payment(client,f,key=None,**extra):
    return client.post(f"{P}/invoices/{f['invoice']}/payment-requests",headers=f['student_headers'],json={
        'phuongThuc':'chuyenKhoan','requestKey':key or uuid4().hex,'proof':PNG_PROOF,**extra})


def test_portal_requires_jwt_and_student_parent_role(client,users,auth_header):
    assert client.get(P+'/bootstrap').status_code==401
    for role in ('manager','lecturer','assistant'):
        assert client.get(P+'/bootstrap',headers=auth_header(users[role])).status_code==403


def test_bootstrap_reads_only_linked_sql_data_and_actual_files(app,client,portal):
    f=portal
    data=bootstrap(client,f)
    assert [s['ma'] for s in data['hocVien']]==[str(f['student'])]
    assert {x['maHocVien'] for key in ('ghiDanh','lichHoc','hoaDon') for x in data[key]}=={str(f['student'])}
    assert data['hoaDon'][0]['conLai']==1000000
    assert data['thongBao'][0]['noiDung']=='Real SQL content'
    assert data['ketQua']==[]
    downloaded=client.get(f"{P}/documents/{f['document']}/download",headers=f['student_headers'])
    assert downloaded.status_code==200 and downloaded.data==b'%PDF-test'
    assert sql(app,'SELECT COUNT(*) FROM portal_course_registrations')==0


def test_bootstrap_projects_customer_text_and_actual_discount_without_rewriting_records(app,client,portal):
    f=portal
    description='Học phí gốc theo chu kỳ của HoaDon_HocPhi; lịch lấy từ DanhSachLop_LichHoc.'
    note='Nguồn BH00001; Ôn tập Unit 3; chuẩn bị bài nghe'
    with app.app_context():
        db.session.execute(text('UPDATE courses SET description=:description WHERE id=:id'), {'description':description,'id':f['course']})
        db.session.execute(text('UPDATE class_sessions SET note=:note WHERE id=:id'), {'note':note,'id':f['past']})
        db.session.execute(text('UPDATE tuition_invoices SET discount_amount=125000,final_amount=875000 WHERE id=:id'), {'id':f['invoice']})
        db.session.commit()
    data=bootstrap(client,f)
    course=next(c for c in data['khoaHoc'] if c['ma']==str(f['class_id']))
    session=next(s for s in data['lichHoc'] if s['ma'].startswith(str(f['past'])+'-'))
    invoice=next(i for i in data['hoaDon'] if i['ma']==str(f['invoice']))
    assert course['moTa']==''
    assert session['noiDung']=='Ôn tập Unit 3; chuẩn bị bài nghe'
    assert (invoice['soTienGoc'],invoice['soTienGiamTru'],invoice['soTien'],invoice['conLai'])==(1000000,125000,875000,875000)
    assert sql(app,'SELECT description FROM courses WHERE id=:id',{'id':f['course']})==description
    assert sql(app,'SELECT note FROM class_sessions WHERE id=:id',{'id':f['past']})==note
    assert sql(app,'SELECT COUNT(*) FROM payments')==0


def test_bootstrap_reads_only_course_catalog_with_grouped_counts_and_linked_history(app,client,portal):
    f=portal
    with app.app_context():
        cls=db.session.execute(text('SELECT * FROM classes WHERE id=:id'),{'id':f['class_id']}).mappings().one()
        for days,state in ((7,'SCHEDULED'),(14,'CANCELLED')):
            insert('class_sessions',dict(class_id=f['class_id'],session_date=(f['now']+timedelta(days=days)).date(),
                start_time='17:00',end_time='18:30',room_id=cls['default_room_id'],lecturer_id=cls['lecturer_id'],status=state))
        outsider=insert('classes',dict(class_code='PORTAL-OLD-OTHER',name='Unlinked completed class',course_id=f['course'],
            lecturer_id=cls['lecturer_id'],default_room_id=cls['default_room_id'],max_students=20,
            start_date=(f['now']-timedelta(days=30)).date(),end_date=(f['now']-timedelta(days=2)).date(),status='COMPLETED'))
        db.session.execute(text("UPDATE classes SET status='COMPLETED',end_date=:ended WHERE id=:id"),
            {'ended':(f['now']-timedelta(days=1)).date(),'id':f['class_id']})
        db.session.commit()
    data=bootstrap(client,f)
    courses={c['ma']:c for c in data['khoaHoc']}
    assert courses[str(f['class_id'])]['soBuoi']==3  # Two fixture meetings plus the new scheduled one.
    assert courses[str(f['class_id'])]['siSo']==2
    assert courses[str(f['available'])]['soBuoi']==courses[str(f['available'])]['siSo']==0
    assert str(outsider) not in courses
    assert {i['maHocVien'] for i in data['hoaDon']}=={str(f['student'])}


def test_family_links_are_live_and_revocable(app,client,users,portal):
    f=portal
    with app.app_context():
        db.session.execute(text("INSERT INTO student_user_links(user_id,student_id,relationship,can_view) VALUES(:user,:sid,'GUARDIAN',1)"),
            {'user':users['student'],'sid':f['students'][1]})
        db.session.commit()
    assert len(bootstrap(client,f)['hocVien'])==2
    with app.app_context():
        db.session.execute(text('UPDATE student_user_links SET can_view=0 WHERE student_id=:sid'),{'sid':f['students'][1]})
        db.session.commit()
    assert len(bootstrap(client,f)['hocVien'])==1
    body={'maHocVien':f['students'][1],'maKhoa':f['available'],'phuongThuc':'tienMat'}
    assert client.post(P+'/registrations',headers=f['student_headers'],json=body).status_code==403


def test_outsider_cannot_read_invoice_documents_notification_or_manager_inbox(client,portal,create_user,auth_header):
    f=portal
    outsider=auth_header(create_user('portal-outsider',RoleCode.STUDENT_PARENT))
    assert client.get(P+'/bootstrap',headers=outsider).json['hocVien']==[]
    assert client.post(f"{P}/invoices/{f['invoice']}/payment-requests",headers=outsider,json={'phuongThuc':'tienMat','requestKey':uuid4().hex}).status_code==403
    assert client.get(f"{P}/documents/{f['document']}/download",headers=outsider).status_code==404
    assert client.patch(f"{P}/notifications/{f['notification']}/read",headers=outsider,json={'isRead':True}).status_code==404
    assert client.get(M+'/inbox',headers=f['student_headers']).status_code==403


def test_registration_persists_retries_and_manager_approval_enrolls_once(app,client,portal):
    f=portal
    body={'maHocVien':str(f['student']),'maKhoa':str(f['available']),'phuongThuc':'tienMat'}
    first=client.post(P+'/registrations',headers=f['student_headers'],json=body)
    assert first.status_code==201,first.json
    again=client.post(P+'/registrations',headers=f['student_headers'],json=body)
    assert again.json['id']==first.json['id']
    assert any(e['trangThai']=='choXacNhan' for e in bootstrap(client,f)['ghiDanh'])
    url=f"{M}/registrations/{first.json['id']}/review"
    approved=client.post(url,headers=f['manager_headers'],json={'approve':True})
    assert approved.status_code==200,approved.json
    assert client.post(url,headers=f['manager_headers'],json={'approve':True}).status_code==200
    assert sql(app,'SELECT COUNT(*) FROM class_enrollments WHERE class_id=:id',{'id':f['available']})==1
    assert any(e['maKhoa']==str(f['available']) and e['trangThai']=='dangHoc' for e in bootstrap(client,f)['ghiDanh'])


def test_registration_approval_rechecks_capacity_atomically(app,client,portal):
    f=portal
    created=client.post(P+'/registrations',headers=f['student_headers'],json={'maHocVien':f['student'],'maKhoa':f['available'],'phuongThuc':'chuyenKhoan'})
    assert created.status_code==201,created.json
    with app.app_context():
        db.session.execute(text('UPDATE classes SET max_students=1 WHERE id=:id'),{'id':f['available']})
        db.session.execute(text("INSERT INTO class_enrollments(class_id,student_id,enrolled_date,status) VALUES(:cid,:sid,:date,'ACTIVE')"),
            {'cid':f['available'],'sid':f['students'][1],'date':f['now'].date()})
        db.session.commit()
    response=client.post(f"{M}/registrations/{created.json['id']}/review",headers=f['manager_headers'],json={'approve':True})
    assert response.status_code==409,response.json
    assert sql(app,'SELECT status FROM portal_course_registrations WHERE id=:id',{'id':created.json['id']})=='PENDING'


def test_payment_request_never_collects_until_manager_confirms_and_retry_is_idempotent(app,client,portal):
    f=portal
    key=uuid4().hex
    first=request_payment(client,f,key)
    assert first.status_code==201,first.json
    assert first.json['status']=='PENDING'
    assert request_payment(client,f,key).json['id']==first.json['id']
    assert request_payment(client,f,key,reference='different-transfer-reference').status_code==409
    assert request_payment(client,f).status_code==409
    assert bootstrap(client,f)['hoaDon'][0]['conLai']==1000000
    assert sql(app,'SELECT COUNT(*) FROM payments')==0
    url=f"{M}/payment-requests/{first.json['id']}/review"
    assert client.post(url,headers=f['student_headers'],json={'approve':True}).status_code==403
    approved=client.post(url,headers=f['manager_headers'],json={'approve':True})
    assert approved.status_code==200,approved.json
    assert client.post(url,headers=f['manager_headers'],json={'approve':True}).json['payment_id']==approved.json['payment_id']
    assert bootstrap(client,f)['hoaDon'][0]['conLai']==0
    assert sql(app,'SELECT COUNT(*) FROM payments')==sql(app,'SELECT COUNT(*) FROM receipts')==sql(app,'SELECT COUNT(*) FROM finance_transactions')==1
    assert sql(app,'SELECT COUNT(*) FROM finance_transaction_attachments')==1
    assert sql(app,'''SELECT COUNT(*) FROM finance_transaction_attachments a
        JOIN portal_payment_requests p ON p.proof_file_id=a.file_id WHERE p.id=:id''',{'id':first.json['id']})==1


def test_payment_proof_is_private_and_the_original_is_reviewable(app,client,users,portal,create_user,auth_header):
    f=portal
    baseline=sql(app,'SELECT COUNT(*) FROM stored_files')
    key=uuid4().hex
    created=request_payment(client,f,key)
    assert created.status_code==201,created.json
    proof=created.json['proof']
    assert proof['name']=='chuyen-khoan.png' and proof['mime']=='image/png'
    assert sql(app,'SELECT COUNT(*) FROM stored_files')==baseline+1
    assert request_payment(client,f,key,proof=None).json['id']==created.json['id']
    assert sql(app,'SELECT COUNT(*) FROM stored_files')==baseline+1
    student_path=f"{P}/payment-requests/{created.json['id']}/proof"
    manager_path=f"{M}/payment-requests/{created.json['id']}/proof"
    assert client.get(student_path,headers=f['student_headers']).json['id']==proof['id']
    downloaded=client.get(student_path+'/download',headers=f['student_headers'])
    assert downloaded.status_code==200 and downloaded.data==base64.b64decode(PNG_PROOF['content'])
    assert downloaded.headers['Cache-Control']=='private, no-store'
    assert downloaded.headers['X-Content-Type-Options']=='nosniff'
    assert client.get(student_path+'/download').status_code==401
    outsider=auth_header(create_user('proof-outsider',RoleCode.STUDENT_PARENT))
    assert client.get(student_path,headers=outsider).status_code==404
    assert client.get(student_path+'/download',headers=outsider).status_code==404
    assert client.get(manager_path+'/download',headers=f['student_headers']).status_code==403
    assert client.get(manager_path+'/download',headers=auth_header(users['lecturer'])).status_code==403
    assert client.get(manager_path+'/download',headers=f['manager_headers']).data==downloaded.data
    inbox=client.get(M+'/inbox',headers=f['manager_headers']).json
    row=next(item for item in inbox['items'] if item['type']=='payment')
    assert row['proof']['downloadPath']==manager_path.removeprefix('/api/v1')+'/download'
    # Sharing the student's profile does not share another account's upload.
    with app.app_context():
        other_id=db.session.execute(text("SELECT id FROM users WHERE username='proof-outsider'")).scalar_one()
        db.session.execute(text("INSERT INTO student_user_links(user_id,student_id,relationship,can_view) VALUES(:uid,:sid,'GUARDIAN',1)"),{'uid':other_id,'sid':f['student']})
        db.session.commit()
    assert client.get(student_path+'/download',headers=outsider).status_code==404
    with app.app_context():
        db.session.execute(text('UPDATE students SET user_id=NULL WHERE id=:id'),{'id':f['student']});db.session.commit()
    assert client.get(student_path+'/download',headers=f['student_headers']).status_code==403


@pytest.mark.parametrize('proof',[
    None,
    {'name':'empty.png','mime':'image/png','content':''},
    {'name':'wrong.png','mime':'image/png','content':'not-base64!'},
    {'name':'fake.png','mime':'image/png','content':base64.b64encode(b'\x89PNG\r\n\x1a\n').decode()},
    {**PNG_PROOF,'mime':'image/jpeg'},
    {'name':'script.svg','mime':'image/svg+xml','content':base64.b64encode(b'<svg/>').decode()},
    {**PNG_PROOF,'name':'<script>.png'},
])
def test_transfer_rejects_missing_malformed_or_mismatched_proof_without_writes(app,client,portal,proof):
    before=sql(app,'SELECT COUNT(*) FROM stored_files')
    response=request_payment(client,portal,proof=proof)
    assert response.status_code in (400,422),response.json
    assert sql(app,'SELECT COUNT(*) FROM stored_files')==before
    assert sql(app,'SELECT COUNT(*) FROM portal_payment_requests')==0
    assert sql(app,'SELECT COUNT(*) FROM payments')==0


def test_transfer_rejects_oversized_image_before_writes(app,client,portal):
    proof={**PNG_PROOF,'content':base64.b64encode(b'X'*(5*1024*1024+1)).decode()}
    before=sql(app,'SELECT COUNT(*) FROM stored_files')
    response=request_payment(client,portal,proof=proof)
    assert response.status_code in (400,422),response.json
    assert sql(app,'SELECT COUNT(*) FROM stored_files')==before
    assert sql(app,'SELECT COUNT(*) FROM portal_payment_requests')==0


def test_cash_request_needs_no_proof_and_legacy_transfer_retry_stays_accepted(app,client,portal,users):
    f=portal
    response=request_payment(client,f,phuongThuc='tienMat',proof=None)
    assert response.status_code==201 and response.json['proof'] is None,response.json
    assert sql(app,'SELECT proof_file_id FROM portal_payment_requests') is None
    # Pre-migration BANK_TRANSFER requests retain their existing pending state.
    with app.app_context():
        db.session.execute(text('DELETE FROM portal_payment_requests'))
        key=uuid4().hex
        rid=insert('portal_payment_requests',dict(invoice_id=f['invoice'],requested_by=users['student'],
            method='BANK_TRANSFER',amount=1000000,reference='',request_key=key))
        db.session.commit()
    replay=request_payment(client,f,key,proof=None)
    assert replay.status_code==201 and replay.json['id']==rid,replay.json
    assert sql(app,'SELECT COUNT(*) FROM portal_payment_requests')==1


def test_failed_collection_rolls_back_entire_decision(app,client,portal):
    f=portal
    created=request_payment(client,f)
    with app.app_context():
        db.session.execute(text("DELETE FROM finance_categories WHERE code='TUITION'"));db.session.commit()
    response=client.post(f"{M}/payment-requests/{created.json['id']}/review",headers=f['manager_headers'],json={'approve':True})
    assert response.status_code==409,response.json
    assert sql(app,'SELECT COUNT(*) FROM payments')==sql(app,'SELECT COUNT(*) FROM receipts')==0
    assert sql(app,'SELECT status FROM portal_payment_requests')=='PENDING'
    assert bootstrap(client,f)['hoaDon'][0]['conLai']==1000000


@pytest.mark.parametrize('extra',[{'amount':1},{'status':'APPROVED'},{'phuongThuc':'viDienTu'},{'requestKey':'bad'}])
def test_payment_forgery_and_unavailable_methods_are_rejected(client,portal,extra):
    response=request_payment(client,portal,**extra)
    assert response.status_code==422,response.json


@pytest.mark.parametrize('score',[0,6,1.5,True,'5'])
def test_review_validates_integer_ratings(client,portal,score):
    f=portal
    response=client.post(P+'/reviews',headers=f['student_headers'],json={'maHocVien':f['student'],'maKhoa':f['class_id'],
        'chatLuongGiangDay':score,'coSoVatChat':5,'hoTroTrungTam':5,'nhanXet':'Useful feedback'})
    assert response.status_code==422,response.json


def test_review_and_feedback_persist_and_are_visible_to_manager(app,client,portal):
    f=portal
    review={'maHocVien':f['student'],'maKhoa':f['class_id'],'chatLuongGiangDay':5,'coSoVatChat':4,'hoTroTrungTam':5,'nhanXet':'Good course'}
    assert client.post(P+'/reviews',headers=f['student_headers'],json=review).status_code==201
    assert client.post(P+'/reviews',headers=f['student_headers'],json=review).status_code==409
    url=f"{P}/notifications/{f['notification']}"
    assert client.patch(url+'/read',headers=f['student_headers'],json={'isRead':True}).status_code==200
    assert bootstrap(client,f)['thongBao'][0]['daDoc'] is True
    assert client.post(url+'/replies',headers=f['student_headers'],json={'maHocVien':f['student'],'noiDung':'Please help'}).status_code==201
    assert bootstrap(app.test_client(),f)['phanHoiThongBao'][0]['noiDung']=='Please help'
    inbox=client.get(M+'/inbox',headers=f['manager_headers'])
    assert inbox.status_code==200,inbox.json
    assert {'review','feedback'}.issubset({i['type'] for i in inbox.json['items']})


def test_profile_validation_and_invalid_avatar_are_atomic(app,client,portal):
    f=portal
    old=bootstrap(client,f)['taiKhoan']
    profile={'ten':'Updated parent','email':'updated@neko.edu.vn','dienThoai':'0901234567','diaChi':'New address',
        'anhDaiDien':'data:image/png;base64,'+base64.b64encode(b'not an image').decode()}
    response=client.put(P+'/profile',headers=f['student_headers'],json=profile)
    assert response.status_code==400,response.json
    assert bootstrap(client,f)['taiKhoan']['ten']==old['ten']
    profile['anhDaiDien']=''
    saved=client.put(P+'/profile',headers=f['student_headers'],json=profile)
    assert saved.status_code==200,saved.json
    assert bootstrap(app.test_client(),f)['taiKhoan']['ten']=='Updated parent'


def test_published_grades_are_scoped_and_drafts_hidden(app,client,users,portal):
    f=portal
    with app.app_context():
        level=db.session.execute(text('SELECT level_id FROM courses WHERE id=:id'),{'id':f['course']}).scalar_one()
        for status in ('DRAFT','PUBLISHED'):
            aid=insert('assessments',dict(class_id=f['class_id'],level_id=level,assessment_type='MONTHLY',title=status,
                test_date=f['now'].date(),score_min=0,score_max=9,status=status,created_by=users['manager'],
                published_by=users['manager'] if status=='PUBLISHED' else None,published_at=f['now'] if status=='PUBLISHED' else None))
            for sid in f['students']:
                insert('assessment_results',dict(assessment_id=aid,student_id=sid,score=7,comment='Published comment',recorded_by=users['lecturer']))
        db.session.commit()
    results=bootstrap(client,f)['ketQua']
    assert len(results)==1 and results[0]['tieuDe']=='PUBLISHED'
    assert results[0]['maHocVien']==str(f['student']) and results[0]['thangDiem']==9
    assert results[0]['siSo']==2


def test_embedded_collections_respect_explicit_view_denials(app,client,users,portal):
    f=portal
    with app.app_context():
        role=db.session.execute(text('SELECT role_id FROM users WHERE id=:id'),{'id':users['student']}).scalar_one()
        db.session.execute(text("INSERT INTO role_permissions(role_id,resource_id,action_code,effect) SELECT :role,id,'VIEW','DENY' FROM permission_resources WHERE code='LEARNING_MATERIALS'"),{'role':role})
        db.session.commit()
    assert bootstrap(client,f)['taiLieu']==[]
    assert client.get(f"{P}/documents/{f['document']}/download",headers=f['student_headers']).status_code==403


def test_template_crud_soft_deletes_and_validates(client,portal):
    f=portal
    payload={'title':'Tuition notice','content':'A real reusable template','messageType':'TUITION'}
    url=M+'/templates'
    assert client.post(url,headers=f['student_headers'],json=payload).status_code==403
    assert client.post(url,headers=f['manager_headers'],json={**payload,'title':' '}).status_code==422
    created=client.post(url,headers=f['manager_headers'],json=payload)
    assert created.status_code==201,created.json
    tid=created.json['id']
    assert client.put(f'{url}/{tid}',headers=f['manager_headers'],json={**payload,'content':'Updated body'}).status_code==200
    assert client.get(url,headers=f['manager_headers']).json['items'][0]['content']=='Updated body'
    assert client.delete(f'{url}/{tid}',headers=f['manager_headers']).status_code==200
    assert client.get(url,headers=f['manager_headers']).json['items']==[]


def test_portal_seed_is_additive_idempotent_and_creates_working_sql_accounts(app,client,portal):
    from app.services.student_portal_seed import seed_portal
    with app.app_context():
        old_money=db.session.execute(text('SELECT SUM(paid_amount) FROM tuition_invoices')).scalar_one()
        seeded=seed_portal(password='Neko@2026',today=portal['now'].date())
        assert seeded['created']['students']==2
        assert seed_portal(password='DifferentPass123',today=portal['now'].date()+timedelta(days=1))['created']=={}
        assert db.session.execute(text('SELECT SUM(paid_amount) FROM tuition_invoices')).scalar_one()==old_money
        assert db.session.execute(text('SELECT COUNT(*) FROM payments')).scalar_one()==0
    login=client.post('/api/v1/auth/login',json={'username':'ph01','password':'Neko@2026'})
    assert login.status_code==200,login.json
    data=client.get(P+'/bootstrap',headers={'Authorization':'Bearer '+login.json['access_token']})
    assert data.status_code==200,data.json
    assert len(data.json['hocVien'])==2 and len(data.json['hoaDon'])==2
    assert len(data.json['ketQua'])==2 and len(data.json['taiLieu'])==1
    assert len(data.json['thongBao'])==1


def test_payment_approval_rejects_changed_debt_without_partial_writes(app,client,portal):
    f=portal
    created=request_payment(client,f)
    partial=client.post('/api/v1/manager/payments',headers=f['manager_headers'],json={
        'invoice':'PORTAL-INV','amount':200000,'method':'CASH','date':f['now'].date().isoformat()})
    assert partial.status_code==201,partial.json
    response=client.post(f"{M}/payment-requests/{created.json['id']}/review",headers=f['manager_headers'],json={'approve':True})
    assert response.status_code==409,response.json
    assert sql(app,'SELECT COUNT(*) FROM payments')==1
    assert sql(app,'SELECT status FROM portal_payment_requests')=='PENDING'
    assert bootstrap(client,f)['hoaDon'][0]['conLai']==800000


def test_revocation_blocks_payment_retry_and_shared_document(app,client,users,portal):
    f=portal
    key=uuid4().hex
    assert request_payment(client,f,key).status_code==201
    with app.app_context():
        db.session.execute(text('UPDATE students SET user_id=NULL WHERE id=:id'),{'id':f['student']})
        db.session.commit()
    assert bootstrap(client,f)['hocVien']==[]
    assert request_payment(client,f,key).status_code==403
    assert client.get(f"{P}/documents/{f['document']}/download",headers=f['student_headers']).status_code==404


def test_targeted_announcement_reply_reaches_manager_and_revocation_removes_attachment(app,client,users,portal):
    f=portal
    with app.app_context():
        aid=insert('announcements',dict(title='Targeted announcement',content='Personal class details',message_type='SYSTEM',
            audience_type='STUDENTS',status='SENT',sent_at=f['now'],created_by=users['manager']))
        db.session.execute(text('INSERT INTO announcement_students(announcement_id,student_id) VALUES(:aid,:sid)'),{'aid':aid,'sid':f['student']})
        nid=insert('notifications',dict(recipient_user_id=users['student'],notification_type='GENERAL',title='Targeted announcement',content='Personal class details',announcement_id=aid,created_by=users['manager']))
        file_id=db.session.execute(text('SELECT file_id FROM teaching_documents WHERE id=:id'),{'id':f['document']}).scalar_one()
        db.session.execute(text('INSERT INTO announcement_attachments(announcement_id,file_id,display_order) VALUES(:aid,:file,1)'),{'aid':aid,'file':file_id})
        db.session.commit()
    received=next(n for n in bootstrap(client,f)['thongBao'] if n['ma']==str(nid))
    assert received['maHocVienDuocNhan']==[str(f['student'])]
    assert client.post(f'{P}/notifications/{nid}/replies',headers=f['student_headers'],json={'maHocVien':f['student'],'noiDung':'Received thanks'}).status_code==201
    assert sql(app,'SELECT COUNT(*) FROM announcement_replies WHERE announcement_id=:aid',{'aid':aid})==1
    assert client.get(f'{P}/notification-files/{file_id}/download',headers=f['student_headers']).status_code==200
    with app.app_context():
        db.session.execute(text('UPDATE students SET user_id=NULL WHERE id=:sid'),{'sid':f['student']});db.session.commit()
    assert not any(n['ma']==str(nid) for n in bootstrap(client,f)['thongBao'])
    assert client.get(f'{P}/notification-files/{file_id}/download',headers=f['student_headers']).status_code==404


def test_concurrent_registration_approvals_cannot_overbook_last_seat(app,client,users,portal):
    f=portal
    with app.app_context():
        db.session.execute(text('UPDATE classes SET max_students=1 WHERE id=:id'),{'id':f['available']})
        db.session.execute(text("INSERT INTO student_user_links(user_id,student_id,relationship,can_view) VALUES(:user,:sid,'GUARDIAN',1)"),{'user':users['student'],'sid':f['students'][1]})
        db.session.commit()
    requests=[]
    for sid in f['students']:
        response=client.post(P+'/registrations',headers=f['student_headers'],json={'maHocVien':sid,'maKhoa':f['available'],'phuongThuc':'tienMat'})
        assert response.status_code==201,response.json
        requests.append(response.json['id'])
    def approve(rid):
        return app.test_client().post(f'{M}/registrations/{rid}/review',headers=f['manager_headers'],json={'approve':True}).status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes=list(executor.map(approve,requests))
    assert sorted(outcomes)==[200,409]
    assert sql(app,'SELECT COUNT(*) FROM class_enrollments WHERE class_id=:cid',{'cid':f['available']})==1


def test_manager_curriculum_persists_to_student_course_detail_and_checks_scope(client,portal):
    f=portal
    url=f"{M}/classes/{f['class_id']}/curriculum"
    units=[{'donVi':'Unit 1','ten':'Greetings','trangThai':'hoanThanh'},
           {'donVi':'Unit 2','ten':'Family','trangThai':'dangHoc'}]
    assert client.get(url,headers=f['student_headers']).status_code==403
    assert client.put(url,headers=f['manager_headers'],json={'units':units}).status_code==200
    assert client.get(url,headers=f['manager_headers']).json['units']==units

    course=next(c for c in bootstrap(client,f)['khoaHoc'] if c['ma']==str(f['class_id']))
    assert course['chuongTrinh']==units
    bad=[units[0],{**units[1],'donVi':'Unit 1'}]
    assert client.put(url,headers=f['manager_headers'],json={'units':bad}).status_code==400
    assert client.put(url,headers=f['manager_headers'],json={'units':[{**units[0],'trangThai':'fake'}]}).status_code==422
    assert client.get(url,headers=f['manager_headers']).json['units']==units


@pytest.mark.parametrize('status,expected', [('EXCUSED_ABSENCE','vangCoPhep'), ('UNEXCUSED_ABSENCE','vangKhongPhep')])
def test_bootstrap_accepts_normalized_actual_attendance_statuses(app,client,users,portal,status,expected):
    f=portal
    with app.app_context():
        db.session.execute(text("UPDATE class_sessions SET status='COMPLETED' WHERE id=:id"), {'id':f['past']})
        db.session.execute(text("""INSERT INTO attendances(session_id,student_id,status,recorded_by,recorded_at)
            VALUES(:session,:student,:status,:actor,SYSDATETIMEOFFSET())"""),
            {'session':f['past'],'student':f['student'],'status':status,'actor':users['lecturer']})
        db.session.commit()
    attendance=bootstrap(client,f)['diemDanh']
    assert len(attendance)==1 and attendance[0]['trangThai']==expected
