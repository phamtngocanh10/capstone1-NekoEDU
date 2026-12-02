import json

import joblib
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.services.model_service import ModelService
from tests.test_recommendations import LEVELS, leads, resolved, windows, frame

URL = "/api/v1/enrollment/recommendations"
PERIOD = "from=2026-01&to=2026-06"


def lead_frame() -> pd.DataFrame:
    return frame(
        resolved("REFERRAL", 18, 2, "2026-02", level=2),
        resolved("FACEBOOK", 6, 14, "2026-03", level=2),
        windows(6, 12),
    )


def forecast_artifact(values, predicted_strategy="baseline:last_month") -> dict:
    months = pd.period_range("2025-07", periods=len(values), freq="M").astype(str)
    return {
        "production_strategy": predicted_strategy,
        "monthly_history": [
            {"month": m, "enrollment_count": v} for m, v in zip(months, values)
        ],
        "estimator": None,
        "metadata": {"production_metrics": {"mae": 1.0}},
    }


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main_module, "_require_read_only_database", lambda: None)
    monkeypatch.setattr(main_module, "fetch_admission_leads", lead_frame)
    monkeypatch.setattr(main_module, "fetch_levels", lambda: LEVELS)
    monkeypatch.setattr(main_module, "_load_model_service", ModelService.unavailable)
    with TestClient(main_module.app) as test_client:
        yield test_client


def test_returns_expected_schema(client) -> None:
    response = client.get(f"{URL}?{PERIOD}")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["period"] == {"from": "2026-01", "to": "2026-06"}
    assert body["total_found"] == len(body["recommendations"]) >= 1
    assert [rule["rule"] for rule in body["rules"]] == [
        "source_priority", "level_demand_growth", "forecast_change"
    ]
    for item in body["recommendations"]:
        assert {"id", "rule", "type", "severity", "title", "message",
                "period", "evidence"} <= set(item)
    assert body["limitations"]


def test_without_artifact_only_forecast_rule_is_skipped(client) -> None:
    body = client.get(f"{URL}?{PERIOD}").json()
    rules = {rule["rule"]: rule for rule in body["rules"]}
    assert rules["forecast_change"]["status"] == "skipped"
    assert "artifact" in rules["forecast_change"]["reason"]
    assert rules["source_priority"]["status"] == "evaluated"
    assert {item["rule"] for item in body["recommendations"]} == {
        "source_priority"
    } | ({"level_demand_growth"} if rules["level_demand_growth"]["recommendations"] else set())


def test_uses_forecast_artifact_loaded_once_at_startup(monkeypatch) -> None:
    monkeypatch.setattr(main_module, "_require_read_only_database", lambda: None)
    monkeypatch.setattr(main_module, "fetch_admission_leads", lead_frame)
    monkeypatch.setattr(main_module, "fetch_levels", lambda: LEVELS)
    # History ends last calendar month so the staleness guard passes at any date.
    last_month = pd.Timestamp.now(tz="UTC").tz_localize(None).to_period("M") - 1
    months = pd.period_range(end=last_month, periods=12, freq="M").astype(str)
    values = [10] * 11 + [40]
    artifact = {
        "production_strategy": "baseline:last_month",  # predicts 40, mean of last 3 is 20
        "monthly_history": [
            {"month": m, "enrollment_count": v} for m, v in zip(months, values)
        ],
        "estimator": None,
        "metadata": {
            "production_metrics": {"mae": 1.0},
            "trained_at_utc": "2026-01-01T00:00:00+00:00",
            "data_period": {"from": str(months[0]), "to": str(months[-1]), "months": 12},
        },
    }
    loads = []
    monkeypatch.setattr(
        main_module, "_load_model_service",
        lambda: loads.append(1) or ModelService.from_artifact(artifact),
    )
    with TestClient(main_module.app) as test_client:
        first = test_client.get(f"{URL}?{PERIOD}")
        second = test_client.get(f"{URL}?{PERIOD}")
    assert len(loads) == 1  # loaded once, not per request
    assert first.status_code == second.status_code == 200
    body = first.json()
    rules = {r["rule"]: r for r in body["rules"]}
    assert rules["forecast_change"]["status"] == "evaluated"
    forecast = next(i for i in body["recommendations"] if i["rule"] == "forecast_change")
    assert forecast["type"] == "FORECAST_INCREASE"
    assert forecast["evidence"]["predicted_enrollments"] == 40.0
    assert forecast["evidence"]["reference_mean"] == 20.0
    assert body["recommendations"][0]["id"] == forecast["id"]  # warnings first


def test_invalid_model_disables_only_forecast_rule(monkeypatch) -> None:
    monkeypatch.setattr(main_module, "_require_read_only_database", lambda: None)
    monkeypatch.setattr(main_module, "fetch_admission_leads", lead_frame)
    monkeypatch.setattr(main_module, "fetch_levels", lambda: LEVELS)
    monkeypatch.setattr(
        main_module, "_load_model_service",
        lambda: ModelService.from_artifact({"production_strategy": "ml:broken"}),
    )
    with TestClient(main_module.app) as test_client:
        response = test_client.get(f"{URL}?{PERIOD}")
    assert response.status_code == 200
    rules = {r["rule"]: r for r in response.json()["rules"]}
    assert rules["forecast_change"]["status"] == "skipped"
    assert rules["source_priority"]["status"] == "evaluated"


def test_context_failure_disables_only_forecast_rule(monkeypatch, client) -> None:
    def boom(_artifact):
        raise RuntimeError("boom")

    monkeypatch.setattr(main_module, "forecast_context_from_artifact", boom)
    response = client.get(f"{URL}?{PERIOD}")
    assert response.status_code == 200
    rules = {r["rule"]: r for r in response.json()["rules"]}
    assert rules["forecast_change"]["status"] == "skipped"


def test_max_items_limits_list_but_not_total(client) -> None:
    full = client.get(f"{URL}?{PERIOD}").json()
    limited = client.get(f"{URL}?{PERIOD}&max_items=1").json()
    assert len(limited["recommendations"]) == 1
    assert limited["total_found"] == full["total_found"]
    assert limited["recommendations"][0]["id"] == full["recommendations"][0]["id"]


@pytest.mark.parametrize(
    "query",
    ["from=2026-6", "to=June", "months=0", "months=121", "max_items=0", "max_items=101",
     "max_items=abc", "from=2026-13"],
)
def test_invalid_query_parameters_return_422(client, query) -> None:
    assert client.get(f"{URL}?{query}").status_code == 422


def test_reversed_period_returns_422_with_reason(client) -> None:
    response = client.get(f"{URL}?from=2026-06&to=2026-01")
    assert response.status_code == 422
    assert "must not be after" in response.json()["detail"]


def test_response_has_no_personal_data(client) -> None:
    text = client.get(f"{URL}?{PERIOD}").text
    for forbidden in ("child_dob", "consultant", "placement_score", "password", "DATABASE_URL"):
        assert forbidden not in text


def test_database_unavailable_returns_503(monkeypatch) -> None:
    monkeypatch.setattr(main_module, "_load_model_service", ModelService.unavailable)
    monkeypatch.setattr(main_module, "fetch_admission_leads", lead_frame)
    monkeypatch.setattr(main_module, "fetch_levels", lambda: LEVELS)
    monkeypatch.setattr(main_module, "check_database", lambda: {"connected": False})
    with TestClient(main_module.app) as test_client:
        response = test_client.get(f"{URL}?{PERIOD}")
    assert response.status_code == 503
    assert response.json()["detail"] == "Database is unavailable"


def test_non_read_only_account_returns_503(monkeypatch) -> None:
    monkeypatch.setattr(main_module, "_load_model_service", ModelService.unavailable)
    monkeypatch.setattr(main_module, "fetch_admission_leads", lead_frame)
    monkeypatch.setattr(main_module, "fetch_levels", lambda: LEVELS)
    monkeypatch.setattr(
        main_module, "check_database", lambda: {"connected": True, "read_only": False}
    )
    with TestClient(main_module.app) as test_client:
        response = test_client.get(f"{URL}?{PERIOD}")
    assert response.status_code == 503
    assert "not read-only" in response.json()["detail"]


def test_empty_database_with_explicit_period_returns_empty_list(monkeypatch, client) -> None:
    monkeypatch.setattr(main_module, "fetch_admission_leads", lambda: frame())
    body = client.get(f"{URL}?{PERIOD}").json()
    assert body["recommendations"] == [] and body["total_found"] == 0
    assert all(rule["status"] == "skipped" for rule in body["rules"])


def test_empty_database_without_period_returns_422(monkeypatch, client) -> None:
    monkeypatch.setattr(main_module, "fetch_admission_leads", lambda: frame())
    assert client.get(URL).status_code == 422


def test_appears_in_openapi_schema(client) -> None:
    schema = client.get("/openapi.json").json()
    assert URL in schema["paths"]
    parameters = {p["name"] for p in schema["paths"][URL]["get"]["parameters"]}
    assert {"from", "to", "months", "max_items"} <= parameters


def test_real_artifact_produces_forecast_context() -> None:
    from app.services.recommendations import forecast_context_from_artifact

    path = main_module.settings.model_path
    if not path.exists():
        pytest.skip("trained artifact not present")
    context = forecast_context_from_artifact(joblib.load(path))
    assert context["predicted_enrollments"] >= 0
    assert context["mae"] > 0
    assert len(context["history"]) >= 12
    json.dumps(context)  # serialisable
