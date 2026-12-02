# filepath: tests/test_ai_router.py
"""Unit and integration tests for AI01 (Tuition) and AI03 (Financial) API endpoints."""
from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import app.api.ai_router as ai_router_module
from app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def mock_db_records(monkeypatch):
    """Provide realistic mock DataFrames for database fetch functions during tests."""
    # Mock tuition records (387 total: 329 PAID, 58 OVERDUE)
    tuition_rows = []
    # 3 specific overdue students for alerts
    tuition_rows.append({
        "id": 1,
        "student_id": "HS042",
        "student_name": "Nguyễn Hoàng Nam",
        "class_name": "KID-02",
        "level_group": "Kid",
        "total_sessions": 8,
        "absent_sessions": 4,
        "prev_status_1": "PAID",
        "prev_status_2": "OVERDUE",
        "has_deduction": 0,
        "debt_amount": 1000000,
        "days_overdue": 14,
        "parent_phone": "0903***782",
    })
    tuition_rows.append({
        "id": 2,
        "student_id": "HS118",
        "student_name": "Trần Minh Khang",
        "class_name": "TEEN-01",
        "level_group": "Teen",
        "total_sessions": 8,
        "absent_sessions": 4,
        "prev_status_1": "PAID",
        "prev_status_2": "OVERDUE",
        "has_deduction": 0,
        "debt_amount": 1200000,
        "days_overdue": 15,
        "parent_phone": "0918***334",
    })
    tuition_rows.append({
        "id": 3,
        "student_id": "HS209",
        "student_name": "Lê Bảo Ngọc",
        "class_name": "KINDY-03",
        "level_group": "Kindy",
        "total_sessions": 8,
        "absent_sessions": 4,
        "prev_status_1": "PAID",
        "prev_status_2": "OVERDUE",
        "has_deduction": 0,
        "debt_amount": 900000,
        "days_overdue": 12,
        "parent_phone": "0987***551",
    })

    # Remaining 55 overdue
    for i in range(4, 59):
        tuition_rows.append({
            "id": i,
            "student_id": f"HS{i:03d}",
            "student_name": f"Học sinh HS{i:03d}",
            "class_name": "KID-01",
            "level_group": "Kid",
            "total_sessions": 8,
            "absent_sessions": 4,
            "prev_status_1": "PAID",
            "prev_status_2": "OVERDUE",
            "has_deduction": 0,
            "debt_amount": 1000000,
            "days_overdue": 10,
            "parent_phone": "0900000000",
        })

    # 329 PAID
    for i in range(59, 388):
        tuition_rows.append({
            "id": i,
            "student_id": f"HS{i:03d}",
            "student_name": f"Học sinh HS{i:03d}",
            "class_name": "KID-01",
            "level_group": "Kid",
            "total_sessions": 8,
            "absent_sessions": 0,
            "prev_status_1": "PAID",
            "prev_status_2": "PAID",
            "has_deduction": 0,
            "debt_amount": 0,
            "days_overdue": 0,
            "parent_phone": "0900000000",
        })

    mock_tuition_df = pd.DataFrame(tuition_rows)

    # Mock financial ledger records (6 months)
    financial_rows = [
        {
            "id": 1,
            "period_month": "2026-04",
            "total_revenue": 410000000.0,
            "total_expense": 265000000.0,
            "marketing_cost": 40000000.0,
            "facility_cost": 25000000.0,
            "staff_cost": 150000000.0,
            "debt_amount": 35000000.0,
            "student_count": 320,
        },
        {
            "id": 2,
            "period_month": "2026-05",
            "total_revenue": 435000000.0,
            "total_expense": 270000000.0,
            "marketing_cost": 42000000.0,
            "facility_cost": 25000000.0,
            "staff_cost": 152000000.0,
            "debt_amount": 40000000.0,
            "student_count": 335,
        },
        {
            "id": 3,
            "period_month": "2026-06",
            "total_revenue": 460000000.0,
            "total_expense": 285000000.0,
            "marketing_cost": 45000000.0,
            "facility_cost": 26000000.0,
            "staff_cost": 155000000.0,
            "debt_amount": 42000000.0,
            "student_count": 350,
        },
        {
            "id": 4,
            "period_month": "2026-07",
            "total_revenue": 480000000.0,
            "total_expense": 290000000.0,
            "marketing_cost": 48000000.0,
            "facility_cost": 26000000.0,
            "staff_cost": 158000000.0,
            "debt_amount": 45000000.0,
            "student_count": 368,
        },
        {
            "id": 5,
            "period_month": "2026-08",
            "total_revenue": 495000000.0,
            "total_expense": 298000000.0,
            "marketing_cost": 50000000.0,
            "facility_cost": 27000000.0,
            "staff_cost": 160000000.0,
            "debt_amount": 48000000.0,
            "student_count": 380,
        },
        {
            "id": 6,
            "period_month": "2026-09",
            "total_revenue": 500000000.0,
            "total_expense": 300000000.0,
            "marketing_cost": 65000000.0,  # > 80% of budget -> triggers marketing alert
            "facility_cost": 28000000.0,
            "staff_cost": 165000000.0,
            "debt_amount": 50000000.0,
            "student_count": 387,
        },
    ]
    mock_financial_df = pd.DataFrame(financial_rows)

    monkeypatch.setattr(ai_router_module, "fetch_tuition_records", lambda: mock_tuition_df)
    monkeypatch.setattr(ai_router_module, "fetch_financial_ledger", lambda: mock_financial_df)


# ==============================================================================
# 1. AI01: TUITION ANALYTICS & FORECAST ENDPOINT TESTS
# ==============================================================================

def test_ai01_predict_tuition_risk_success(client: TestClient):
    """Test POST /api/v1/tuition/predict-risk returns valid probability and risk category."""
    payload = {
        "student_id": "HS999",
        "has_sibling": True,
        "absent_sessions_prev": 5,
        "days_since_enrollment": 120,
        "enrollment_month": 5,
        "level_group": "Kindy",
        "prev_cycle_status_1": "PAID",
        "prev_cycle_status_2": "OVERDUE",
        "has_deduction": True,
    }
    response = client.post("/api/v1/tuition/predict-risk", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["student_id"] == "HS999"
    assert 0.0 <= data["overdue_probability"] <= 1.0
    assert data["risk_level"] in ["LOW", "MEDIUM", "HIGH"]
    assert isinstance(data["is_overdue_predicted"], bool)
    assert "recommended_action" in data


def test_ai01_predict_tuition_risk_validation_error(client: TestClient):
    """Test validation on invalid absent_sessions_prev (>8)."""
    payload = {
        "absent_sessions_prev": 12,  # Invalid: max is 8
    }
    response = client.post("/api/v1/tuition/predict-risk", json=payload)
    assert response.status_code == 422


def test_ai01_get_tuition_overview(client: TestClient):
    """Test GET /api/v1/tuition/overview returns valid tuition statistics and debt amount."""
    response = client.get("/api/v1/tuition/overview")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["total_students"] == 387
    assert data["paid_count"] == 329
    assert data["overdue_count"] == 58
    assert data["overdue_rate_pct"] == 14.99 or data["overdue_rate_pct"] == 15.0
    assert data["collection_rate_pct"] == 85.01 or data["collection_rate_pct"] == 85.0
    assert data["total_debt_vnd"] == 58_000_000


def test_ai01_get_tuition_debt_alerts(client: TestClient):
    """Test GET /api/v1/tuition/debt-alerts returns students with overdue debt."""
    response = client.get("/api/v1/tuition/debt-alerts")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["total_alerts"] >= 3
    assert len(data["alerts"]) >= 3
    for alert in data["alerts"][:3]:
        assert alert["overdue_sessions"] >= 4
        assert alert["debt_amount_vnd"] > 0
        assert "recommended_action" in alert
        assert alert["alert_severity"] in ["WARNING", "DANGER", "CRITICAL"]


def test_ai01_post_tuition_calculate(client: TestClient):
    """Test POST /api/v1/tuition/calculate calculates correct fees for different levels."""
    # Test Kid level with sibling discount
    payload = {
        "level_group": "Kid",
        "has_sibling": True,
        "absent_sessions_prev": 5,  # > 4 sessions -> deduct 5 * 125,000 = 625,000
        "centre_cancelled_sessions": 0,
        "additional_deduction": 0,
    }
    response = client.post("/api/v1/tuition/calculate", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["level_group"] == "Kid"
    assert data["base_fee_vnd"] == 1_000_000
    assert data["sibling_discount_vnd"] == 100_000
    assert data["cycle_base_fee_vnd"] == 900_000
    assert data["absent_deduction_vnd"] == 625_000
    assert data["final_payable_vnd"] == 275_000  # 900,000 - 625,000


# ==============================================================================
# 2. AI03: FINANCIAL ANALYTICS & FORECAST ENDPOINT TESTS
# ==============================================================================

def test_ai03_financial_forecast_success(client: TestClient):
    """Test GET /api/v1/financial/forecast returns cashflow predictions and risk assessment."""
    response = client.get("/api/v1/financial/forecast")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "forecast_month" in data
    assert data["predicted_revenue_vnd"] >= 0
    assert "risk_assessment" in data
    assert data["risk_assessment"]["level"] in ["RED", "YELLOW", "GREEN", "UNKNOWN"]
    assert "model_name" in data


def test_ai03_get_financial_summary(client: TestClient):
    """Test GET /api/v1/financial/summary returns KPI overview matching prompt requirements."""
    response = client.get("/api/v1/financial/summary")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["total_revenue_vnd"] == 500_000_000
    assert data["total_expenses_vnd"] == 300_000_000
    assert data["net_income_vnd"] == 200_000_000
    assert data["debt_amount_vnd"] == 50_000_000
    assert data["expense_to_revenue_ratio_pct"] == 60.0
    assert data["financial_status"] == "AN TOÀN"


def test_ai03_get_financial_trends(client: TestClient):
    """Test GET /api/v1/financial/trends returns 6 months of historical metrics."""
    response = client.get("/api/v1/financial/trends")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["months_count"] == 6
    assert len(data["trends"]) == 6
    for item in data["trends"]:
        assert "month" in item
        assert item["revenue_vnd"] > 0
        assert item["expenses_vnd"] > 0
        assert item["student_count"] > 0


def test_ai03_get_financial_risk_warnings(client: TestClient):
    """Test GET /api/v1/financial/risk-warnings returns array of warnings including marketing overrun."""
    response = client.get("/api/v1/financial/risk-warnings")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["total_warnings"] >= 1
    assert any("Marketing" in w["message"] for w in data["warnings"])
    for warning in data["warnings"]:
        assert "alert_id" in warning
        assert "category" in warning
        assert warning["level"] in ["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
        assert "recommended_action" in warning
