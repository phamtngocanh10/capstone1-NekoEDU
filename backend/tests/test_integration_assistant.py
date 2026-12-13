"""Teaching Assistant contracts against an explicitly isolated SQL Server test DB."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.extensions import db
from app.models import StaffPosition
from test_integration_lecturer import workflow, set_window, save_grade, scores

PREFIX = '/api/v1'


def test_unconfigured_assessment_is_visible_and_becomes_requestable_after_configuration(client, users, auth_header, workflow):
    lecturer = auth_header(users['lecturer'])
    assistant = auth_header(users['assistant'])
    assert save_grade(client, lecturer, workflow).status_code == 200
    periods = client.get(f'{PREFIX}/assistant/workspace', headers=assistant).json['periods']
    assert periods and periods[0]['opensAt'] is None and periods[0]['closesAt'] is None
    assert set_window(client, auth_header(users['manager']), workflow).status_code == 200
    periods = client.get(f'{PREFIX}/assistant/workspace', headers=assistant).json['periods']
    assert periods[0]['opensAt'] and periods[0]['closesAt']


def test_assistant_scores_only_enter_class_grades_after_review(app, client, assistant_flow):
    f = assistant_flow
    with app.app_context():
        before = db.session.execute(text('SELECT listening_score FROM assessment_skill_results WHERE class_id=:id ORDER BY student_id'), {'id': f['class_id']}).scalars().all()
    saved = save_draft(client, f, rows=scores(f, (9, 9, 9, 9)))
    assert saved.status_code == 200
    submitted = client.post(f['submit_url'], headers=f['headers'], json={'version': saved.json['version']})
    assert submitted.status_code == 201
    with app.app_context():
        unchanged = db.session.execute(text('SELECT listening_score FROM assessment_skill_results WHERE class_id=:id ORDER BY student_id'), {'id': f['class_id']}).scalars().all()
        assert unchanged == before
    url = f"{PREFIX}/lecturer/assistants/{f['assistant']}/review"
    body = {'classId': f['class_id'], 'approve': True, 'submissionId': '99999999'}
    assert client.post(url, headers=f['lecturer_headers'], json=body).status_code == 409
    body['submissionId'] = submitted.json['id']
    assert client.post(url, headers=f['lecturer_headers'], json=body).status_code == 200
    with app.app_context():
        assert db.session.execute(text('SELECT listening_score FROM assessment_skill_results WHERE class_id=:id'), {'id': f['class_id']}).scalars().all() == [9, 9]
        assert db.session.execute(text('SELECT status FROM assessments WHERE class_id=:id'), {'id': f['class_id']}).scalar_one() == 'DRAFT'


def test_lecturer_cannot_grant_expired_or_published_assessment(client, assistant_flow):
    f = assistant_flow
    body = {'id': str(f['assistant']), 'classId': str(f['class_id']),
            'permissions': ['attendance', 'roster'], 'open': True,
            'start': (f['now']-timedelta(hours=2)).isoformat(),
            'end': (f['now']-timedelta(hours=1)).isoformat()}
    assert client.put(f'{PREFIX}/lecturer/assistants', headers=f['lecturer_headers'], json=body).status_code == 422
    assert save_grade(client, f['lecturer_headers'], f, status='published').status_code == 200
    body['end'] = (f['now']+timedelta(hours=1)).isoformat()
    assert client.put(f'{PREFIX}/lecturer/assistants', headers=f['lecturer_headers'], json=body).status_code == 409


@pytest.fixture
def assistant_flow(app, client, users, auth_header, workflow):
    manager = auth_header(users['manager'])
    lecturer = auth_header(users['lecturer'])
    assistant = auth_header(users['assistant'])
    assert set_window(client, manager, workflow).status_code == 200
    assert save_grade(client, lecturer, workflow).status_code == 200
    assigned = client.put(f'{PREFIX}/lecturer/assistants', headers=lecturer, json={
        'id': str(workflow['assistant']), 'classId': str(workflow['class_id']),
        'permissions': ['attendance', 'roster'], 'open': True,
        'start': (workflow['now']-timedelta(hours=1)).isoformat(),
        'end': (workflow['now']+timedelta(hours=1)).isoformat(),
    })
    assert assigned.status_code == 200, assigned.json
    # Formal assignments must work even when the legacy class/session columns differ.
    with app.app_context():
        db.session.execute(text('UPDATE classes SET assistant_id=NULL WHERE id=:id'), {'id': workflow['class_id']})
        db.session.execute(text('UPDATE class_sessions SET assistant_id=NULL WHERE class_id=:id'), {'id': workflow['class_id']})
        db.session.commit()
    space = client.get(f'{PREFIX}/assistant/workspace', headers=assistant)
    assert space.status_code == 200, space.json
    grant = space.json['grants'][0]['id']
    return {**workflow, 'lecturer_headers': lecturer, 'headers': assistant, 'grant': grant,
            'draft_url': f'{PREFIX}/assistant/grants/{grant}/draft',
            'submit_url': f'{PREFIX}/assistant/grants/{grant}/submissions'}


def save_draft(client, flow, version=None, **extra):
    return client.put(flow['draft_url'], headers=flow['headers'], json={
        'version': version, 'rows': scores(flow), **extra})


def test_assistant_workspace_roster_schedule_and_read_only_draft(app, client, assistant_flow):
    f = assistant_flow
    space = client.get(f'{PREFIX}/assistant/workspace', headers=f['headers']).json
    assert space['classes'][0]['permissions'] == ['attendance', 'roster']
    assert space['periods'][0]['assessmentId'] == space['grants'][0]['assessmentId']
    roster = client.get(f"{PREFIX}/assistant/classes/{f['class_id']}/students", headers=f['headers'])
    assert roster.status_code == 200 and {r['id'] for r in roster.json} == set(map(str, f['students']))
    day = (f['now']-timedelta(days=1)).date().isoformat()
    schedule = client.get(f'{PREFIX}/assistant/sessions?date={day}', headers=f['headers'])
    assert schedule.status_code == 200 and schedule.json[0]['id'] == str(f['past'])
    draft = client.get(f['draft_url'], headers=f['headers'])
    assert draft.status_code == 200 and draft.json['version'] is None
    assert draft.json['editable'] and draft.json['rows'][0]['scores'] == ['']*4
    with app.app_context():
        assert db.session.execute(text('SELECT COUNT(*) FROM assistant_grade_drafts')).scalar_one() == 0


def test_assistant_draft_persists_partial_scores_and_rejects_stale_tabs(app, client, assistant_flow):
    f = assistant_flow
    partial = scores(f, (7.5, '', '', 0))
    saved = save_draft(client, f, rows=partial)
    assert saved.status_code == 200, saved.json
    assert len(saved.json['version']) == 16 and saved.json['rows'][0]['scores'] == [7.5, '', '', 0]
    assert save_draft(client, f).status_code == 409
    loaded = app.test_client().get(f['draft_url'], headers=f['headers'])
    assert loaded.json['rows'] == saved.json['rows']
    updated = save_draft(client, f, saved.json['version'])
    assert updated.status_code == 200 and updated.json['version'] != saved.json['version']
    assert save_draft(client, f, saved.json['version']).status_code == 409


@pytest.mark.parametrize('case', ['missing', 'duplicate', 'outsider', 'step', 'boolean', 'nonfinite', 'note'])
def test_assistant_invalid_draft_is_atomic(app, client, assistant_flow, case):
    f = assistant_flow
    body = scores(f)
    if case == 'missing': body.pop()
    elif case == 'duplicate': body[1]['studentId'] = body[0]['studentId']
    elif case == 'outsider': body[1]['studentId'] = '999999'
    elif case == 'step': body[1]['scores'][0] = 7.25
    elif case == 'boolean': body[1]['scores'][0] = True
    elif case == 'nonfinite': body[1]['scores'][0] = 'NaN'
    elif case == 'note': body[1]['note'] = 'x'*501
    result = save_draft(client, f, rows=body)
    assert result.status_code == 422, result.json
    with app.app_context():
        assert db.session.execute(text('SELECT COUNT(*) FROM assistant_grade_drafts')).scalar_one() == 0


def test_assistant_submission_uses_persisted_snapshot_and_supports_return(client, assistant_flow):
    f = assistant_flow
    partial = save_draft(client, f, rows=scores(f, (7, '', 6, 8))).json
    assert client.post(f['submit_url'], headers=f['headers'], json={'version': partial['version']}).status_code == 422
    saved = save_draft(client, f, partial['version']).json
    forged = client.post(f['submit_url'], headers=f['headers'], json={'version': saved['version'], 'rows': scores(f, (9, 9, 9, 9))})
    assert forged.status_code == 409
    submitted = client.post(f['submit_url'], headers=f['headers'], json={'version': saved['version'], 'rows': scores(f)})
    assert submitted.status_code == 201, submitted.json
    assert not client.get(f['draft_url'], headers=f['headers']).json['editable']
    assert save_draft(client, f, saved['version']).status_code == 403
    assert client.post(f['submit_url'], headers=f['headers'], json={'version': saved['version']}).status_code == 403
    review_url = f"{PREFIX}/lecturer/assistants/{f['assistant']}/review"
    returned = client.post(review_url, headers=f['lecturer_headers'], json={'classId': f['class_id'], 'approve': False, 'reason': 'Kiểm tra lại'})
    assert returned.status_code == 200, returned.json
    assert save_draft(client, f, saved['version']).status_code == 409
    loaded = client.get(f['draft_url'], headers=f['headers']).json
    assert loaded['editable'] and loaded['version'] != saved['version']
    assert client.post(f['submit_url'], headers=f['headers'], json={'version': loaded['version']}).status_code == 201
    approved = client.post(review_url, headers=f['lecturer_headers'], json={'classId': f['class_id'], 'approve': True})
    assert approved.status_code == 200, approved.json
    space = client.get(f'{PREFIX}/assistant/workspace', headers=f['headers']).json
    assert {s['status'] for s in space['submissions']} == {'APPROVED', 'RETURNED'}
    assert space['submissions'][0]['studentCount'] == 2


def test_assistant_attendance_sql_round_trip_and_session_validation(app, client, assistant_flow):
    f = assistant_flow
    url = f"{PREFIX}/assistant/sessions/{f['past']}/attendance"
    loaded = client.get(url, headers=f['headers'])
    assert loaded.status_code == 200 and loaded.json['editable']
    records = [{'studentId': str(sid), 'status': 'late' if i == 0 else 'absent', 'note': 'Ghi chú'} for i, sid in enumerate(f['students'])]
    saved = client.put(url, headers=f['headers'], json={'records': records})
    assert saved.status_code == 200, saved.json
    assert saved.json['rows'][0]['note'] == 'Ghi chú' and saved.json['rows'][0]['status'] == 'late'
    assert app.test_client().get(url, headers=f['headers']).json == saved.json
    invalid = records + [records[0]]
    assert client.put(url, headers=f['headers'], json={'records': invalid}).status_code == 422
    assert client.put(f"{PREFIX}/assistant/sessions/{f['future']}/attendance", headers=f['headers'], json={'records': records}).status_code == 409
    selected = client.get(f"{PREFIX}/assistant/attendance-session?sessionId={f['past']}", headers=f['headers'])
    assert selected.status_code == 200 and selected.json['attendance']['rows'] == saved.json['rows']
    with app.app_context():
        assert db.session.execute(text('SELECT COUNT(*) FROM attendances')).scalar_one() == 2


def test_assistant_request_window_is_validated_persisted_and_visible_to_lecturer(client, assistant_flow):
    f = assistant_flow
    assessment = client.get(f'{PREFIX}/assistant/workspace', headers=f['headers']).json['periods'][0]
    body = {'classId': str(f['class_id']), 'assessmentId': assessment['assessmentId'],
            'from': f['now'].isoformat(), 'to': (f['now']+timedelta(minutes=30)).isoformat(), 'note': 'Hỗ trợ nhập điểm'}
    invalid = {**body, 'to': (f['now']+timedelta(days=3)).isoformat()}
    assert client.post(f'{PREFIX}/assistant/grading-requests', headers=f['headers'], json=invalid).status_code == 422
    result = client.post(f'{PREFIX}/assistant/grading-requests', headers=f['headers'], json=body)
    assert result.status_code == 201, result.json
    assert client.post(f'{PREFIX}/assistant/grading-requests', headers=f['headers'], json=body).status_code == 409
    request = client.get(f'{PREFIX}/assistant/workspace', headers=f['headers']).json['requests'][0]
    assert request['note'] == body['note'] and request['from'].startswith(body['from'][:19])
    lecturers = client.get(f'{PREFIX}/lecturer/assistants', headers=f['lecturer_headers']).json
    assert lecturers[0]['requestStart'] == body['from'][:16]


def test_assistant_cannot_access_other_staff_or_revoked_permissions(app, client, assistant_flow, create_staff, auth_header):
    f = assistant_flow
    other = create_staff('tg_other', StaffPosition.TEACHING_ASSISTANT, 'TG-OTHER')
    other_headers = auth_header(other)
    assert client.get(f['draft_url'], headers=other_headers).status_code == 403
    assert client.get(f"{PREFIX}/assistant/sessions/{f['past']}/attendance", headers=other_headers).status_code == 403
    assert client.get(f['draft_url'], headers=f['lecturer_headers']).status_code == 403
    with app.app_context():
        db.session.execute(text('UPDATE class_assistant_assignments SET can_view_roster=0,can_attend=0'))
        db.session.commit()
    assert client.get(f"{PREFIX}/assistant/classes/{f['class_id']}/students", headers=f['headers']).status_code == 403
    assert client.get(f"{PREFIX}/assistant/sessions/{f['past']}/attendance", headers=f['headers']).status_code == 403
    assert client.get(f['draft_url'], headers=f['headers']).status_code == 200
    with app.app_context():
        db.session.execute(text('UPDATE class_assistant_assignments SET revoked_at=SYSDATETIMEOFFSET(),revoked_by=:actor'), {'actor': other})
        db.session.commit()
    assert client.get(f['draft_url'], headers=f['headers']).status_code == 403
    assert client.get(f'{PREFIX}/assistant/workspace', headers=f['headers']).json['classes'] == []


@pytest.mark.parametrize('state', ['expired', 'scheduled', 'revoked'])
def test_assistant_closed_grant_cannot_save_or_submit(app, client, assistant_flow, state):
    f = assistant_flow
    with app.app_context():
        if state == 'revoked':
            statement = 'revoked_at=SYSDATETIMEOFFSET(),revoked_by=granted_by'
        elif state == 'expired':
            statement = 'opens_at=DATEADD(hour,-2,SYSDATETIMEOFFSET()),closes_at=DATEADD(hour,-1,SYSDATETIMEOFFSET())'
        else:
            statement = 'opens_at=DATEADD(hour,1,SYSDATETIMEOFFSET()),closes_at=DATEADD(hour,2,SYSDATETIMEOFFSET())'
        db.session.execute(text(f'UPDATE assistant_grading_grants SET {statement} WHERE id=:id'), {'id': f['grant']})
        db.session.commit()
    draft = client.get(f['draft_url'], headers=f['headers'])
    assert draft.status_code == 200 and draft.json['state'] == state and not draft.json['editable']
    assert save_draft(client, f).status_code == 403
    assert client.post(f['submit_url'], headers=f['headers'], json={'version': None}).status_code == 403


def test_assistant_saved_role_permissions_apply_to_new_routes(app, client, assistant_flow, users, auth_header):
    f = assistant_flow
    manager = auth_header(users['manager'])
    url = f'{PREFIX}/manager/roles/Teaching%20Assistant/permissions'
    defaults = client.get(url+'?defaults=true', headers=manager)
    matrix = [{'perms': row['perms'], 'note': row['note']} for row in defaults.json['rows']]
    assert client.put(url, headers=manager, json={'rows': matrix}).status_code == 200
    assert client.get(f'{PREFIX}/assistant/workspace', headers=f['headers']).status_code == 200
    assert save_draft(client, f).status_code == 200
    with app.app_context():
        db.session.execute(text("""UPDATE rp SET effect='DENY' FROM role_permissions rp
            JOIN permission_resources pr ON pr.id=rp.resource_id JOIN roles r ON r.id=rp.role_id
            WHERE r.code='TEACHING_ASSISTANT' AND pr.code='GRADES' AND rp.action_code='VIEW'"""))
        db.session.commit()
    assert client.get(f['draft_url'], headers=f['headers']).status_code == 403


def test_assistant_legacy_assignment_remains_readable(client, users, auth_header, workflow):
    headers = auth_header(users['assistant'])
    space = client.get(f'{PREFIX}/assistant/workspace', headers=headers)
    assert space.status_code == 200 and space.json['classes'][0]['assignmentId'] is None
    assert client.get(f"{PREFIX}/assistant/classes/{workflow['class_id']}/students", headers=headers).status_code == 200
    assert client.get(f"{PREFIX}/assistant/sessions/{workflow['past']}/attendance", headers=headers).status_code == 200


def test_assistant_session_assignment_cannot_unlock_class_roster_or_other_sessions(app, client, users, auth_header, workflow):
    headers = auth_header(users['assistant'])
    with app.app_context():
        db.session.execute(text('UPDATE classes SET assistant_id=NULL WHERE id=:id'), {'id': workflow['class_id']})
        db.session.execute(text('UPDATE class_sessions SET assistant_id=NULL WHERE id=:id'), {'id': workflow['future']})
        db.session.commit()
    space = client.get(f'{PREFIX}/assistant/workspace', headers=headers)
    assert space.status_code == 200 and space.json['classes'][0]['permissions'] == ['attendance']
    assert client.get(f"{PREFIX}/assistant/classes/{workflow['class_id']}/students", headers=headers).status_code == 403
    assert client.get(f"{PREFIX}/assistant/sessions/{workflow['past']}/attendance", headers=headers).status_code == 200
    assert client.get(f"{PREFIX}/assistant/sessions/{workflow['future']}/attendance", headers=headers).status_code == 403


@pytest.mark.parametrize('existing', [False, True])
def test_assistant_concurrent_saves_have_one_winner(app, client, assistant_flow, existing):
    f = assistant_flow
    version = save_draft(client, f).json['version'] if existing else None
    def save():
        with app.test_client() as fresh:
            return save_draft(fresh, f, version).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: save(), range(2)))
    assert sorted(results) == [200, 409]
