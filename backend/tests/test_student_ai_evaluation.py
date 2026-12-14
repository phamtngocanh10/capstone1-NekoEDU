from unittest.mock import Mock

from app.services import ai_bridge_service as bridge


def test_student_evaluation_waits_for_attendance_even_if_an_invoice_exists(monkeypatch):
    monkeypatch.setattr(bridge, "_one", Mock(return_value={"id": 1, "student_code": "HS001"}))
    monkeypatch.setattr(bridge, "load_live_student_features", Mock(return_value={
        "HS001": {
            "attendance_record_count": 0,
            "attendance_rate": bridge.COLD_START_ATTENDANCE,
            "has_invoice_history": True,
            "is_cold_start": False,
        },
    }))
    get_client = Mock(side_effect=AssertionError("Should not call AI without attendance"))
    monkeypatch.setattr(bridge, "get_ai_client", get_client)

    assert bridge.get_student_ai_evaluation("HS001") == {
        "available": False,
        "found": True,
        "insufficientAttendance": True,
    }
    get_client.assert_not_called()


def test_student_evaluation_can_score_after_first_recorded_class(monkeypatch):
    monkeypatch.setattr(bridge, "_one", Mock(side_effect=[
        {"id": 1, "student_code": "HS001"},
        {"completed_courses": 0, "excused_count": 0},
    ]))
    monkeypatch.setattr(bridge, "_rows", Mock(return_value=[{"status": "PRESENT"}]))
    monkeypatch.setattr(bridge, "load_live_student_features", Mock(return_value={
        "HS001": {
            "class_name": "Kindy A",
            "course_name": "KINDY",
            "level_group": "Kindy",
            "attendance_record_count": 1,
            "attendance_rate": 1.0,
            "gpa_score": bridge.COLD_START_GPA,
            "has_published_score": False,
            "has_invoice_history": False,
            "prev_cycle_status_2": "PAID",
            "tuition_overdue_cycles": 0,
            "consecutive_absences": 0,
            "has_sibling": False,
            "tenure_months": 1,
            "is_cold_start": False,
        },
    }))
    client = Mock()
    client.post.side_effect = [
        (True, {"reenrollment_probability_pct": 80.0}, 200),
        (True, {"dropout_probability_pct": 12.0}, 200),
    ]
    monkeypatch.setattr(bridge, "get_ai_client", lambda: client)

    result = bridge.get_student_ai_evaluation("HS001")

    assert result["retention"]["probabilityPct"] == 80.0
    assert result["dropout"]["probabilityPct"] == 12.0
    assert client.post.call_count == 2
    assert result["liveSignals"]["attendanceRatePct"] == 100.0
    assert result["liveSignals"]["gpaScore9"] is None
    assert result["liveSignals"]["latestInvoiceStatus"] is None
