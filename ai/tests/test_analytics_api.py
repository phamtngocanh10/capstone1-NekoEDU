from fastapi.testclient import TestClient

import app.main as main_module


def test_analytics_endpoints_return_expected_shapes(
    monkeypatch, admission_frame, levels_frame
) -> None:
    monkeypatch.setattr(main_module, "_require_read_only_database", lambda: None)
    monkeypatch.setattr(main_module, "fetch_admission_leads", lambda: admission_frame)
    monkeypatch.setattr(main_module, "fetch_levels", lambda: levels_frame)
    with TestClient(main_module.app) as client:
        overview = client.get(
            "/api/v1/enrollment/overview?from=2026-01&to=2026-03"
        )
        trends = client.get(
            "/api/v1/enrollment/trends?from=2026-01&to=2026-03"
        )
        sources = client.get(
            "/api/v1/enrollment/sources?from=2026-01&to=2026-03"
        )
        levels = client.get(
            "/api/v1/enrollment/levels?from=2026-01&to=2026-03"
        )
    assert overview.status_code == 200
    assert overview.json()["total_leads"] == 5
    assert len(trends.json()["data"]) == 3
    assert {row["source"] for row in sources.json()["data"]} == {
        "FACEBOOK",
        "REFERRAL",
        "ZALO",
    }
    assert {row["level_name"] for row in levels.json()["data"]} == {
        "KINDY",
        "KID 1",
        "KID 2",
    }


def test_api_rejects_invalid_month_format(monkeypatch, admission_frame) -> None:
    monkeypatch.setattr(main_module, "_require_read_only_database", lambda: None)
    monkeypatch.setattr(main_module, "fetch_admission_leads", lambda: admission_frame)
    with TestClient(main_module.app) as client:
        response = client.get("/api/v1/enrollment/overview?from=2026-1")
    assert response.status_code == 422


def test_api_rejects_reversed_period(monkeypatch, admission_frame) -> None:
    monkeypatch.setattr(main_module, "_require_read_only_database", lambda: None)
    monkeypatch.setattr(main_module, "fetch_admission_leads", lambda: admission_frame)
    with TestClient(main_module.app) as client:
        response = client.get(
            "/api/v1/enrollment/overview?from=2026-03&to=2026-01"
        )
    assert response.status_code == 422
    assert "must not be after" in response.json()["detail"]
