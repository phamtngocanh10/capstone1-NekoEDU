import pandas as pd
import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.services.model_service import (
    STATUS_INVALID,
    STATUS_MISSING,
    ForecastInputError,
    ModelService,
)
from tests.test_model_service import FakeEstimator, make_artifact, make_report

URL = "/api/v1/enrollment/forecast"


def service(with_report=True, strategy="baseline:rolling_3_month", **kwargs) -> ModelService:
    result = ModelService.from_artifact(
        make_artifact(strategy, **kwargs),
        report=make_report(strategy) if with_report else None,
    )
    assert result.loaded
    return result


def client_for(monkeypatch, model: ModelService):
    monkeypatch.setattr(main_module, "_load_model_service", lambda: model)
    return TestClient(main_module.app)


@pytest.fixture
def client(monkeypatch):
    with client_for(monkeypatch, service()) as test_client:
        yield test_client


def test_default_horizon_is_one_month(client) -> None:
    response = client.get(URL)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success" and body["horizon"] == 1
    assert [f["month"] for f in body["forecasts"]] == ["2026-03"]


@pytest.mark.parametrize("horizon", [1, 2, 3])
def test_horizon_returns_that_many_months(client, horizon) -> None:
    body = client.get(f"{URL}?horizon={horizon}").json()
    assert body["horizon"] == horizon
    assert len(body["forecasts"]) == horizon
    assert [f["horizon_step"] for f in body["forecasts"]] == list(range(1, horizon + 1))


def test_response_schema_is_complete(client) -> None:
    body = client.get(f"{URL}?horizon=3").json()
    assert set(body) == {
        "status", "generated_at_utc", "horizon", "model", "interval",
        "forecasts", "warnings", "limitations", "model_used", "wape", "is_reference_only",
    }
    assert set(body["model"]) == {
        "name", "type", "selected_ml_candidate", "ml_beats_best_baseline",
        "trained_at_utc", "training_period", "test_period", "test_metrics",
    }
    assert set(body["forecasts"][0]) == {
        "month", "horizon_step", "predicted_enrollments",
        "predicted_enrollments_rounded", "lower_bound", "upper_bound",
    }
    assert body["model"]["name"] == "baseline:rolling_3_month"
    assert body["model"]["training_period"]["to"] == "2026-02"
    assert body["interval"]["available"] is True and body["interval"]["level"] == 0.8
    assert body["limitations"]


def test_forecast_values_are_non_negative_and_bounded(client) -> None:
    for row in client.get(f"{URL}?horizon=3").json()["forecasts"]:
        assert row["predicted_enrollments"] >= 0
        assert 0 <= row["lower_bound"] <= row["predicted_enrollments"] <= row["upper_bound"]


@pytest.mark.parametrize("query", ["horizon=0", "horizon=4", "horizon=-1", "horizon=abc", "horizon=1.5", "horizon="])
def test_invalid_horizon_returns_422(client, query) -> None:
    assert client.get(f"{URL}?{query}").status_code == 422


def test_without_report_returns_null_bounds_and_warning(monkeypatch) -> None:
    with client_for(monkeypatch, service(with_report=False)) as test_client:
        body = test_client.get(f"{URL}?horizon=2").json()
    assert body["interval"]["available"] is False and body["interval"]["reason"]
    assert all(f["lower_bound"] is None and f["upper_bound"] is None for f in body["forecasts"])
    assert any(w["code"] == "INTERVAL_UNAVAILABLE" for w in body["warnings"])


def test_stale_model_still_answers_with_warning(monkeypatch) -> None:
    # Fixture data ends 2026-02; the real clock is far later than +3 months.
    with client_for(monkeypatch, service()) as test_client:
        body = test_client.get(URL).json()
    assert [w["code"] for w in body["warnings"]] == ["DATA_STALE"]


@pytest.mark.parametrize("status", [STATUS_MISSING, STATUS_INVALID])
def test_unavailable_model_returns_503_without_leaking_details(monkeypatch, status) -> None:
    model = ModelService.unavailable(status, "/secret/path/model.pkl")
    with client_for(monkeypatch, model) as test_client:
        response = test_client.get(URL)
    assert response.status_code == 503
    assert response.json()["detail"] == f"Forecast model is not available ({status})"
    assert "secret" not in response.text


def test_service_input_error_maps_to_422(monkeypatch) -> None:
    model = service()
    model.forecast = lambda horizon: (_ for _ in ()).throw(ForecastInputError("bad horizon"))
    with client_for(monkeypatch, model) as test_client:
        response = test_client.get(URL)
    assert response.status_code == 422 and response.json()["detail"] == "bad horizon"


def test_runtime_forecast_failure_maps_to_503(monkeypatch) -> None:
    calls = {"n": 0}

    def flaky(*_):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("boom with /secret/path")
        return 5.0

    model = ModelService.from_artifact(make_artifact("ml:x", estimator=FakeEstimator(flaky)))
    with client_for(monkeypatch, model) as test_client:
        response = test_client.get(URL)
    assert response.status_code == 503
    assert "secret" not in response.text


def test_forecast_needs_no_database(monkeypatch) -> None:
    def fail(*_args, **_kwargs):
        raise AssertionError("forecast must not touch the database")

    monkeypatch.setattr(main_module, "check_database", fail)
    monkeypatch.setattr(main_module, "fetch_admission_leads", fail)
    with client_for(monkeypatch, service()) as test_client:
        assert test_client.get(URL).status_code == 200


def test_model_is_loaded_once_and_reused(monkeypatch) -> None:
    loads = []
    model = service()
    monkeypatch.setattr(main_module, "_load_model_service", lambda: loads.append(1) or model)
    with TestClient(main_module.app) as test_client:
        for _ in range(3):
            assert test_client.get(URL).status_code == 200
    assert len(loads) == 1


def test_no_model_service_on_app_state_returns_503(monkeypatch) -> None:
    # Requests served without the lifespan having run must fail safely.
    monkeypatch.delattr(main_module.app.state, "model_service", raising=False)
    response = TestClient(main_module.app).get(URL)  # no context manager: no startup
    assert response.status_code == 503


def test_health_reports_model_loaded_state(monkeypatch) -> None:
    with client_for(monkeypatch, service()) as test_client:
        assert test_client.get("/api/v1/health").json()["model_loaded"] is True
    with client_for(monkeypatch, ModelService.unavailable()) as test_client:
        assert test_client.get("/api/v1/health").json()["model_loaded"] is False


def test_swagger_documents_the_endpoint(client) -> None:
    schema = client.get("/openapi.json").json()
    operation = schema["paths"][URL]["get"]
    horizon = next(p for p in operation["parameters"] if p["name"] == "horizon")
    assert horizon["schema"]["minimum"] == 1 and horizon["schema"]["maximum"] == 3
    assert horizon["schema"]["default"] == 1
    assert "503" in operation["responses"] and "422" in operation["responses"]
    assert operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "ForecastResponse"
    )
    assert {"ForecastResponse", "ForecastPoint", "ForecastModelInfo"} <= set(
        schema["components"]["schemas"]
    )


def test_response_has_no_personal_or_internal_data(client) -> None:
    text = client.get(f"{URL}?horizon=3").text
    for forbidden in ("child_dob", "consultant", "DATABASE_URL", "password", "monthly_history", "/Users/"):
        assert forbidden not in text


def test_real_artifact_through_the_api() -> None:
    settings = main_module.settings
    if not settings.model_path.exists():
        pytest.skip("trained artifact not present")
    with TestClient(main_module.app) as test_client:
        assert test_client.get("/api/v1/health").json()["model_loaded"] is True
        body = test_client.get(f"{URL}?horizon=3").json()
    assert body["model"]["name"].startswith(("baseline:", "ml:"))
    assert len(body["forecasts"]) == 3
    assert body["interval"]["available"] is True
    pd.Period(body["forecasts"][0]["month"], freq="M")
