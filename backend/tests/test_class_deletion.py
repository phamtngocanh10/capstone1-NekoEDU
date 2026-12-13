import pytest
from sqlalchemy import text

from app.extensions import db
from test_integration_operations import operations_scope, scalar  # noqa: F401


@pytest.fixture
def empty_class(app, users, operations_scope):
    with app.app_context():
        params = {"source": operations_scope["class"], "manager": users["manager"]}
        params["id"] = scalar("""
            INSERT INTO classes(class_code,name,course_id,lecturer_id,default_room_id,max_students,start_date,end_date,status)
            OUTPUT INSERTED.id
            SELECT 'DELETE-CLASS','Class to delete',course_id,lecturer_id,default_room_id,max_students,
                   '2027-11-15','2027-12-31','PLANNED' FROM classes WHERE id=:source
        """, params)
        params["schedule"] = scalar("""
            INSERT INTO class_schedules(class_id,day_of_week,start_time,end_time,room_id)
            OUTPUT INSERTED.id
            SELECT id,1,'15:30','17:00',default_room_id FROM classes WHERE id=:id
        """, params)
        db.session.execute(text("""
            INSERT INTO class_sessions(class_id,session_date,start_time,end_time,room_id,lecturer_id,status)
            SELECT id,'2027-11-15','15:30','17:00',default_room_id,lecturer_id,'SCHEDULED' FROM classes WHERE id=:id
        """), params)
        db.session.commit()
    return params


def add_rule(params, code, status):
    plan = scalar("""
        INSERT INTO foreign_teaching_plans(plan_code,effective_from,status,created_by)
        OUTPUT INSERTED.id VALUES(:code,'2027-11-15',:status,:manager)
    """, {**params, "code": code, "status": status})
    db.session.execute(text("""
        INSERT INTO foreign_teaching_rules(plan_id,class_id,schedule_id,staff_id,start_time,end_time)
        SELECT :plan,id,:schedule,lecturer_id,'15:30','16:00' FROM classes WHERE id=:id
    """), {**params, "plan": plan})


def test_delete_class_after_cancelling_removes_draft_rule_and_schedule(app, client, users, auth_header, empty_class):
    cid = empty_class["id"]
    path = f"/api/v1/manager/classes/{cid}"
    manager = auth_header(users["manager"])
    assert client.delete(f"{path}/permanent", headers=manager).status_code == 409

    assert client.delete(path, headers=manager).get_json()["status"] == "CANCELLED"
    assert client.get(path, headers=manager).status_code == 200
    with app.app_context():
        add_rule(empty_class, "AFTER-CANCEL-DRAFT", "DRAFT")
        db.session.commit()

    assert client.delete(f"{path}/permanent", headers=auth_header(users["lecturer"])).status_code == 403
    assert client.delete(f"{path}/permanent", headers=manager).status_code == 204
    assert client.get(path, headers=manager).status_code == 404
    listed = client.get("/api/v1/manager/classes", headers=manager).get_json()
    assert all(item["backendId"] != cid for item in listed)
    with app.app_context():
        for table in ("class_schedules", "class_sessions", "foreign_teaching_rules"):
            assert scalar(f"SELECT COUNT(*) FROM {table} WHERE class_id=:id", empty_class) == 0
        assert scalar("SELECT COUNT(*) FROM foreign_teaching_plans WHERE plan_code='AFTER-CANCEL-DRAFT'") == 1
        assert scalar("""SELECT COUNT(*) FROM audit_logs
            WHERE entity_name='classes' AND entity_id=:id AND action='DELETE'""", empty_class) == 1


def test_approved_rule_blocks_deletion_and_keeps_draft_rule(app, client, users, auth_header, empty_class):
    path = f"/api/v1/manager/classes/{empty_class['id']}"
    manager = auth_header(users["manager"])
    assert client.delete(path, headers=manager).status_code == 200
    with app.app_context():
        add_rule(empty_class, "KEEP-APPROVED", "SUPERSEDED")
        add_rule(empty_class, "KEEP-DRAFT", "DRAFT")
        db.session.commit()

    assert client.delete(f"{path}/permanent", headers=manager).status_code == 409
    with app.app_context():
        assert scalar("SELECT COUNT(*) FROM foreign_teaching_rules WHERE class_id=:id", empty_class) == 2
        assert scalar("SELECT COUNT(*) FROM class_sessions WHERE class_id=:id", empty_class) == 1


def test_cancelled_class_with_enrollment_history_is_kept(app, client, users, auth_header, operations_scope):
    with app.app_context():
        db.session.execute(text("UPDATE classes SET status='CANCELLED' WHERE id=:id"), {"id": operations_scope["class"]})
        db.session.commit()
    manager = auth_header(users["manager"])
    path = f"/api/v1/manager/classes/{operations_scope['class']}"
    response = client.delete(f"{path}/permanent", headers=manager)
    assert response.status_code == 409
    assert "ghi danh" in response.get_json()["message"]
    assert client.get(path, headers=manager).status_code == 200
