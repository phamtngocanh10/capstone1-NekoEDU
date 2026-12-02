"""Every endpoint's real response must match its published OpenAPI schema."""

import pandas as pd
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

import app.main as main_module
from app.services.model_service import ModelService
from tests.test_model_service import make_artifact, make_report
from tests.test_recommendations import LEVELS, frame, resolved, windows


def lead_frame() -> pd.DataFrame:
    return frame(
        resolved("REFERRAL", 18, 2, "2026-02", level=2),
        resolved("FACEBOOK", 6, 14, "2026-03", level=2),
        windows(6, 12),
    )


@pytest.fixture
def client(monkeypatch):
    model = ModelService.from_artifact(make_artifact(), report=make_report())
    monkeypatch.setattr(main_module, "_load_model_service", lambda: model)
    monkeypatch.setattr(main_module, "_require_read_only_database", lambda: None)
    monkeypatch.setattr(main_module, "fetch_admission_leads", lead_frame)
    monkeypatch.setattr(main_module, "fetch_levels", lambda: LEVELS)
    monkeypatch.setattr(
        main_module, "check_database",
        lambda: {"connected": True, "read_only": True, "database": "neko_edu",
                 "login": "neko_ai_reader",
                 "permissions": {"select": True, "insert": False, "update": False, "delete": False}},
    )
    with TestClient(main_module.app) as test_client:
        yield test_client


ENDPOINTS = [
    "/api/v1/health",
    "/api/v1/health/database",
    "/api/v1/data-quality",
    "/api/v1/enrollment/overview?from=2026-01&to=2026-06",
    "/api/v1/enrollment/trends?from=2026-01&to=2026-06",
    "/api/v1/enrollment/sources?from=2026-01&to=2026-06",
    "/api/v1/enrollment/levels?from=2026-01&to=2026-06",
    "/api/v1/enrollment/recommendations?from=2026-01&to=2026-06",
    "/api/v1/enrollment/forecast?horizon=3",
]


def resolve(schema: dict, spec: dict) -> dict:
    while "$ref" in schema:
        node = spec
        for part in schema["$ref"].lstrip("#/").split("/"):
            node = node[part]
        schema = node
    return schema


def check(value, schema: dict, spec: dict, path: str = "$") -> None:
    schema = resolve(schema, spec)
    if "anyOf" in schema:
        errors = []
        for option in schema["anyOf"]:
            try:
                check(value, option, spec, path)
                return
            except AssertionError as exc:
                errors.append(str(exc))
        raise AssertionError(f"{path}: no anyOf option matched ({errors})")
    kind = schema.get("type")
    if kind == "null":
        assert value is None, f"{path}: expected null"
    elif kind == "object":
        assert isinstance(value, dict), f"{path}: expected object"
        properties = schema.get("properties")
        if properties is not None:
            assert set(value) == set(properties), (
                f"{path}: keys {sorted(value)} != schema {sorted(properties)}"
            )
            for name, item in value.items():
                check(item, properties[name], spec, f"{path}.{name}")
        elif isinstance(schema.get("additionalProperties"), dict):
            for name, item in value.items():
                check(item, schema["additionalProperties"], spec, f"{path}.{name}")
    elif kind == "array":
        assert isinstance(value, list), f"{path}: expected array"
        for index, item in enumerate(value):
            check(item, schema["items"], spec, f"{path}[{index}]")
    elif kind == "string":
        assert isinstance(value, str), f"{path}: expected string"
    elif kind == "boolean":
        assert isinstance(value, bool), f"{path}: expected boolean"
    elif kind == "integer":
        assert isinstance(value, int) and not isinstance(value, bool), f"{path}: expected integer"
    elif kind == "number":
        assert isinstance(value, (int, float)) and not isinstance(value, bool), f"{path}: expected number"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema:
            assert value >= schema["minimum"], f"{path}: {value} < minimum"
        if "maximum" in schema:
            assert value <= schema["maximum"], f"{path}: {value} > maximum"


def response_schema(spec: dict, url: str) -> dict:
    path = url.split("?")[0]
    return spec["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]


@pytest.mark.parametrize("url", ENDPOINTS)
def test_response_matches_published_schema(client, url) -> None:
    response = client.get(url)
    assert response.status_code == 200, response.text
    check(response.json(), response_schema(client.get("/openapi.json").json(), url), client.get("/openapi.json").json())


def test_every_public_route_is_covered_by_the_contract_tests(client) -> None:
    routes = {
        route.path for route in main_module.app.routes
        if isinstance(route, APIRoute) and route.path.startswith("/api/")
    }
    assert routes == {url.split("?")[0] for url in ENDPOINTS}


def test_status_field_is_success_on_data_endpoints(client) -> None:
    for url in ENDPOINTS[2:]:
        assert client.get(url).json()["status"] == "success", url


def test_schema_checker_detects_violations() -> None:
    spec = {"components": {"schemas": {}}}
    schema = {"type": "object", "properties": {"a": {"type": "integer", "minimum": 0}, "b": {"anyOf": [{"type": "string"}, {"type": "null"}]}}}
    check({"a": 1, "b": None}, schema, spec)
    for bad in ({"a": 1}, {"a": 1, "b": None, "c": 1}, {"a": "x", "b": None}, {"a": -1, "b": None}, {"a": True, "b": None}, {"a": 1, "b": 3}):
        with pytest.raises(AssertionError):
            check(bad, schema, spec)


# --- Swagger ----------------------------------------------------------------- #
def operations(spec: dict):
    for path, methods in spec["paths"].items():
        for method, operation in methods.items():
            yield path, method, operation


def test_swagger_ui_and_openapi_are_served(client) -> None:
    docs = client.get("/docs")
    assert docs.status_code == 200 and "swagger" in docs.text.lower()
    spec = client.get("/openapi.json").json()
    assert spec["info"]["title"] == "NEKO Edu AI02" and spec["openapi"].startswith("3.")


def test_every_operation_is_documented(client) -> None:
    spec = client.get("/openapi.json").json()
    endpoint_paths = {endpoint.split("?")[0] for endpoint in ENDPOINTS}
    found = [op for op in operations(spec) if op[0] in endpoint_paths]
    assert len(found) == len(ENDPOINTS)
    for path, method, operation in found:
        assert method == "get", path
        assert operation.get("tags"), path
        assert operation.get("summary") and not operation["summary"].startswith("Get "), path
        assert operation.get("description"), path
        assert "200" in operation["responses"], path


def test_swagger_declares_authentication_and_input_limits(client) -> None:
    spec = client.get("/openapi.json").json()
    assert any(s["type"] == "apiKey" and s["name"] == "X-API-Key"
               for s in spec["components"]["securitySchemes"].values())
    for path in (p for p in spec["paths"] if p.startswith("/api/v1/enrollment/") and not p.endswith("forecast")):
        params = {p["name"]: p for p in spec["paths"][path]["get"]["parameters"]}
        assert {"from", "to", "months"} <= set(params), path
        assert params["months"]["schema"]["minimum"] == 1 and params["months"]["schema"]["maximum"] == 120
        assert "pattern" in params["from"]["schema"]["anyOf"][0]


def test_error_responses_are_documented_where_they_occur(client) -> None:
    spec = client.get("/openapi.json").json()
    assert "422" in spec["paths"]["/api/v1/enrollment/overview"]["get"]["responses"]
    assert "503" in spec["paths"]["/api/v1/enrollment/forecast"]["get"]["responses"]
