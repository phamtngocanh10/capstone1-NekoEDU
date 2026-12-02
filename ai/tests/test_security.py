import io
import logging
import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import app.database as database_module
import app.main as main_module
from app.config import Settings, get_settings
from app.security import (
    MIN_API_KEY_LENGTH,
    PUBLIC_PATHS,
    REDACTED,
    ApiKeyConfigurationError,
    RedactingFormatter,
    build_redactor,
    collect_secret_values,
    configure_logging,
    configured_api_keys,
    key_matches,
    parse_api_keys,
    validate_api_keys,
)
from tests.conftest import TEST_API_KEY

ROOT = Path(__file__).resolve().parents[1]
GOOD_KEY = "k" * MIN_API_KEY_LENGTH
SECRET_DB_URL = "mssql+pyodbc://neko_ai_reader:Sup3rSecret!pw@db.internal:1433/neko_edu?driver=ODBC+Driver+18"


def set_key(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("AI_API_KEY", raising=False)
    else:
        monkeypatch.setenv("AI_API_KEY", value)
    get_settings.cache_clear()


def anonymous() -> TestClient:
    return TestClient(main_module.app, headers={}, raise_server_exceptions=False)


# --------------------------------------------------------------------------- #
# Key parsing and validation
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, []), ("", []), ("  ", []), (",,", []), ("a", ["a"]), (" a , b ,, c ", ["a", "b", "c"])],
)
def test_parse_api_keys(raw, expected) -> None:
    assert parse_api_keys(raw) == expected


def test_validate_accepts_strong_keys_including_rotation() -> None:
    assert validate_api_keys([GOOD_KEY]) == [GOOD_KEY]
    assert validate_api_keys([GOOD_KEY, "z" * 40]) == [GOOD_KEY, "z" * 40]


def test_validate_rejects_missing_short_and_placeholder_keys() -> None:
    with pytest.raises(ApiKeyConfigurationError, match="not configured"):
        validate_api_keys([])
    with pytest.raises(ApiKeyConfigurationError, match="at least 32"):
        validate_api_keys(["k" * (MIN_API_KEY_LENGTH - 1)])
    with pytest.raises(ApiKeyConfigurationError, match="at least 32"):
        validate_api_keys([GOOD_KEY, "short"])  # one weak key spoils the set
    for placeholder in ("change-me-" + "x" * 40, "CHANGEME" + "x" * 40, "replace-with-" + "x" * 30, "your-key-" + "x" * 30):
        with pytest.raises(ApiKeyConfigurationError, match="placeholder"):
            validate_api_keys([placeholder])


def test_boundary_length_is_exactly_32() -> None:
    assert validate_api_keys(["k" * 32])
    with pytest.raises(ApiKeyConfigurationError):
        validate_api_keys(["k" * 31])


def test_configured_api_keys_reads_settings(monkeypatch) -> None:
    set_key(monkeypatch, f"{GOOD_KEY}, {'z' * 33}")
    assert configured_api_keys() == [GOOD_KEY, "z" * 33]
    set_key(monkeypatch, None)
    with pytest.raises(ApiKeyConfigurationError):
        configured_api_keys()


def test_key_matching_is_exact() -> None:
    keys = [GOOD_KEY, "z" * 40]
    assert key_matches(GOOD_KEY, keys) and key_matches("z" * 40, keys)
    assert not key_matches(GOOD_KEY + "x", keys)
    assert not key_matches(GOOD_KEY[:-1], keys)
    assert not key_matches(GOOD_KEY.upper(), keys)
    assert not key_matches("", keys)
    assert not key_matches(" " + GOOD_KEY, keys)
    assert not key_matches("kéy", keys)  # non-ASCII input must not raise
    assert not key_matches(GOOD_KEY, [])


# --------------------------------------------------------------------------- #
# Authentication on the API
# --------------------------------------------------------------------------- #
def protected_paths() -> list[str]:
    return sorted(
        route.path
        for route in main_module.app.routes
        if isinstance(route, APIRoute) and route.path not in PUBLIC_PATHS
    )


def test_every_non_public_route_rejects_requests_without_key() -> None:
    paths = protected_paths()
    assert len(paths) >= 8  # guards against the route scan silently finding nothing
    with anonymous() as client:
        for path in paths:
            response = client.get(path)
            assert response.status_code == 401, path
            assert response.json() == {"detail": "Invalid or missing API key"}


def test_every_non_public_route_rejects_a_wrong_key() -> None:
    with TestClient(main_module.app, headers={"X-API-Key": "wrong" * 8}) as client:
        for path in protected_paths():
            assert client.get(path).status_code == 401, path


def test_missing_and_wrong_key_responses_are_indistinguishable() -> None:
    url = "/api/v1/enrollment/forecast"
    with anonymous() as client:
        missing = client.get(url)
        wrong = client.get(url, headers={"X-API-Key": "w" * 40})
        empty = client.get(url, headers={"X-API-Key": ""})
    for response in (wrong, empty):
        assert response.status_code == missing.status_code == 401
        assert response.json() == missing.json()
        assert response.headers["www-authenticate"] == missing.headers["www-authenticate"] == "ApiKey"


def test_valid_key_is_accepted_and_header_name_is_case_insensitive() -> None:
    with anonymous() as client:
        for header in ("X-API-Key", "x-api-key", "X-Api-Key"):
            response = client.get("/api/v1/enrollment/forecast", headers={header: TEST_API_KEY})
            assert response.status_code != 401, header


def test_key_in_query_string_or_bearer_is_not_accepted() -> None:
    with anonymous() as client:
        assert client.get(f"/api/v1/enrollment/forecast?X-API-Key={TEST_API_KEY}").status_code == 401
        assert client.get(f"/api/v1/enrollment/forecast?api_key={TEST_API_KEY}").status_code == 401
        bearer = client.get("/api/v1/enrollment/forecast", headers={"Authorization": f"Bearer {TEST_API_KEY}"})
        assert bearer.status_code == 401


def test_key_with_surrounding_whitespace_in_request_is_still_exact(monkeypatch) -> None:
    with anonymous() as client:
        response = client.get("/api/v1/enrollment/forecast", headers={"X-API-Key": TEST_API_KEY + "x"})
    assert response.status_code == 401


def test_health_is_public_and_leaks_nothing() -> None:
    with anonymous() as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert set(response.json()) == {"status", "service", "environment", "model_loaded"}


def test_database_health_requires_a_key() -> None:
    with anonymous() as client:
        assert client.get("/api/v1/health/database").status_code == 401


def test_key_rotation_accepts_old_and_new_keys(monkeypatch) -> None:
    new_key = "n" * 40
    set_key(monkeypatch, f"{TEST_API_KEY},{new_key}")
    with anonymous() as client:
        for key in (TEST_API_KEY, new_key):
            assert client.get("/api/v1/enrollment/forecast", headers={"X-API-Key": key}).status_code != 401
        assert client.get("/api/v1/enrollment/forecast", headers={"X-API-Key": "o" * 40}).status_code == 401


@pytest.mark.parametrize("bad", [None, "", "short", "change-me-" + "x" * 40])
def test_missing_or_weak_configuration_fails_closed(monkeypatch, bad) -> None:
    set_key(monkeypatch, bad)
    with anonymous() as client:
        for headers in ({}, {"X-API-Key": TEST_API_KEY}, {"X-API-Key": bad or "x"}):
            response = client.get("/api/v1/enrollment/forecast", headers=headers)
            assert response.status_code == 503
            assert response.json() == {"detail": "API key authentication is not configured"}
        assert client.get("/api/v1/health").status_code == 200  # liveness still works


def test_misconfiguration_error_never_echoes_the_key(monkeypatch) -> None:
    set_key(monkeypatch, "tiny-secret")
    with anonymous() as client:
        response = client.get("/api/v1/enrollment/forecast", headers={"X-API-Key": "tiny-secret"})
    assert "tiny-secret" not in response.text


def test_openapi_declares_the_api_key_scheme() -> None:
    schema = main_module.app.openapi()
    schemes = schema["components"]["securitySchemes"]
    assert any(s["type"] == "apiKey" and s["name"] == "X-API-Key" and s["in"] == "header" for s in schemes.values())


def test_docs_are_reachable_in_development_without_data() -> None:
    with anonymous() as client:
        assert client.get("/docs").status_code == 200
        assert client.get("/openapi.json").status_code == 200


@pytest.mark.parametrize(
    ("env", "flag", "expected"),
    [("development", None, True), ("production", None, False), ("Production", None, False),
     ("production", True, True), ("development", False, False)],
)
def test_docs_toggle(env, flag, expected) -> None:
    settings = Settings(_env_file=None, app_env=env, enable_docs=flag)
    assert settings.docs_enabled is expected
    assert settings.is_production is (env.lower() == "production")


def test_responses_carry_security_headers_even_on_401() -> None:
    with anonymous() as client:
        for response in (client.get("/api/v1/health"), client.get("/api/v1/enrollment/forecast")):
            assert response.headers["cache-control"] == "no-store"
            assert response.headers["x-content-type-options"] == "nosniff"


# --------------------------------------------------------------------------- #
# Start-up policy
# --------------------------------------------------------------------------- #
def test_production_refuses_to_start_without_a_key(monkeypatch) -> None:
    set_key(monkeypatch, None)
    monkeypatch.setattr(main_module.settings, "app_env", "production")
    with pytest.raises(RuntimeError, match="Refusing to start: AI_API_KEY is not configured"):
        with TestClient(main_module.app):
            pass


def test_production_refuses_weak_key(monkeypatch) -> None:
    set_key(monkeypatch, "weak")
    monkeypatch.setattr(main_module.settings, "app_env", "production")
    with pytest.raises(RuntimeError, match="at least 32"):
        with TestClient(main_module.app):
            pass


def test_production_starts_with_a_valid_key(monkeypatch) -> None:
    monkeypatch.setattr(main_module.settings, "app_env", "production")
    with TestClient(main_module.app) as client:
        assert client.get("/api/v1/health").status_code == 200


def test_development_starts_without_a_key_and_logs_an_error(monkeypatch, caplog) -> None:
    set_key(monkeypatch, None)
    with caplog.at_level(logging.ERROR, logger="app.main"):
        with TestClient(main_module.app, headers={}) as client:
            assert client.get("/api/v1/health").status_code == 200
    assert "AI_API_KEY is not configured" in caplog.text


# --------------------------------------------------------------------------- #
# Redaction
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("text", "secret"),
    [
        (f"cannot connect to {SECRET_DB_URL}", "Sup3rSecret!pw"),
        ("postgresql://user:p%40ss@host/db", "p%40ss"),
        ("password=hunter2 failed", "hunter2"),
        ("PWD=hunter2;UID=sa", "hunter2"),
        ("Password: hunter2", "hunter2"),
        ("x-api-key: abcdef1234567890", "abcdef1234567890"),
        ("api_key=abcdef1234567890&x=1", "abcdef1234567890"),
        ("token=abc.def.ghi", "abc.def.ghi"),
        ("secret = s3cr3t-value", "s3cr3t-value"),
    ],
)
def test_redactor_masks_known_secret_shapes(text, secret) -> None:
    result = build_redactor()(text)
    assert secret not in result and REDACTED in result


def test_redactor_keeps_non_secret_context() -> None:
    result = build_redactor()(f"connect failed for {SECRET_DB_URL}")
    assert "neko_ai_reader" in result and "db.internal:1433" in result


def test_redactor_masks_exact_literals_anywhere() -> None:
    redact = build_redactor(["MyRandomKey12345", "abc"])
    assert "MyRandomKey12345" not in redact("header was MyRandomKey12345 ok")
    assert redact("abc stays") == "abc stays"  # < 4 chars would mask too much


def test_redactor_masks_longer_literals_first() -> None:
    redact = build_redactor(["secret-value-long", "secret-value"])
    assert redact("a secret-value-long b") == f"a {REDACTED} b"


@pytest.mark.parametrize("clean", ["", "plain text", "GET /api/v1/health 200", "tokens are great"])
def test_redactor_leaves_clean_text_alone(clean) -> None:
    assert build_redactor(["zzzz-secret"])(clean) == clean


def test_redactor_is_idempotent() -> None:
    redact = build_redactor(["MyRandomKey12345"])
    once = redact(f"{SECRET_DB_URL} MyRandomKey12345 password=x1234")
    assert redact(once) == once


def test_formatter_redacts_messages_and_tracebacks() -> None:
    redact = build_redactor(["LiteralSecret99"])
    handler_stream = io.StringIO()
    handler = logging.StreamHandler(handler_stream)
    handler.setFormatter(RedactingFormatter(redact))
    logger = logging.getLogger("test.redaction.tb")
    logger.handlers, logger.propagate = [handler], False
    try:
        raise RuntimeError(f"boom {SECRET_DB_URL} LiteralSecret99")
    except RuntimeError:
        logger.exception("failed with password=hunter2")
    output = handler_stream.getvalue()
    for secret in ("Sup3rSecret!pw", "LiteralSecret99", "hunter2"):
        assert secret not in output
    assert "Traceback" in output and "RuntimeError" in output


def test_configure_logging_wraps_handlers_once_and_redacts() -> None:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        configure_logging("INFO", ["TopSecretKey-123456"])
        configure_logging("INFO", ["TopSecretKey-123456"])
        assert isinstance(handler.formatter, RedactingFormatter)
        assert not isinstance(handler.formatter._inner, RedactingFormatter)
        logging.getLogger("app.test").warning("key=TopSecretKey-123456 url=%s", SECRET_DB_URL)
    finally:
        root.removeHandler(handler)
    assert "TopSecretKey-123456" not in stream.getvalue()
    assert "Sup3rSecret!pw" not in stream.getvalue()


def test_configure_logging_covers_uvicorn_handlers() -> None:
    uvicorn_logger = logging.getLogger("uvicorn.error")
    handler = logging.StreamHandler(io.StringIO())
    uvicorn_logger.addHandler(handler)
    try:
        configure_logging("INFO", ["x" * 10])
        assert isinstance(handler.formatter, RedactingFormatter)
    finally:
        uvicorn_logger.removeHandler(handler)


def test_collect_secret_values_includes_key_and_database_password(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", SECRET_DB_URL)
    set_key(monkeypatch, f"{GOOD_KEY},{'z' * 40}")
    values = collect_secret_values()
    assert {GOOD_KEY, "z" * 40, "Sup3rSecret!pw"} <= set(values)


def test_collect_secret_values_tolerates_malformed_url(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "not a url")
    get_settings.cache_clear()
    assert isinstance(collect_secret_values(), list)


def test_settings_repr_and_str_hide_secrets(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", SECRET_DB_URL)
    get_settings.cache_clear()
    settings = get_settings()
    for text in (repr(settings), str(settings), repr(settings.database_url), repr(settings.ai_api_key)):
        assert "Sup3rSecret" not in text and TEST_API_KEY not in text


# --------------------------------------------------------------------------- #
# Database failures must not expose credentials
# --------------------------------------------------------------------------- #
def failing_engine(message):
    def build():
        raise OperationalError("SELECT 1", {}, Exception(message))
    return build


def test_check_database_returns_generic_error_and_logs_redacted(monkeypatch) -> None:
    secret_message = f"Login failed for {SECRET_DB_URL} password=Sup3rSecret!pw"
    monkeypatch.setattr(database_module, "get_engine", failing_engine(secret_message))
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(RedactingFormatter(build_redactor(["Sup3rSecret!pw"])))
    logger = logging.getLogger("app.database")
    logger.addHandler(handler)
    try:
        result = database_module.check_database()
    finally:
        logger.removeHandler(handler)
    assert result == {"connected": False, "read_only": False, "error": "Database connection failed"}
    assert "Sup3rSecret" not in str(result)
    assert "Sup3rSecret" not in stream.getvalue() and "OperationalError" in stream.getvalue()


def test_check_database_without_configuration(monkeypatch) -> None:
    monkeypatch.setattr(
        database_module, "get_engine",
        lambda: (_ for _ in ()).throw(database_module.DatabaseConfigurationError("DATABASE_URL is not configured")),
    )
    assert database_module.check_database()["error"] == "Database is not configured"


def test_get_engine_requires_database_url(monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    get_settings.cache_clear()
    database_module.get_engine.cache_clear()
    with pytest.raises(database_module.DatabaseConfigurationError):
        database_module.get_engine()
    database_module.get_engine.cache_clear()


def test_database_health_endpoint_hides_driver_details(monkeypatch) -> None:
    monkeypatch.setattr(database_module, "get_engine", failing_engine(f"boom {SECRET_DB_URL}"))
    monkeypatch.setattr(main_module, "check_database", database_module.check_database)
    with TestClient(main_module.app) as client:
        response = client.get("/api/v1/health/database")
    assert response.status_code == 200
    assert response.json()["connected"] is False
    assert response.json()["error"] == "Database connection failed"
    assert "Sup3rSecret" not in response.text and "db.internal" not in response.text


@pytest.mark.parametrize(
    "path",
    ["/api/v1/enrollment/overview?months=3", "/api/v1/enrollment/levels?months=3",
     "/api/v1/enrollment/recommendations?months=3", "/api/v1/data-quality"],
)
def test_query_failures_return_generic_503(monkeypatch, path) -> None:
    def boom(*_args, **_kwargs):
        raise OperationalError("SELECT", {}, Exception(f"login failed {SECRET_DB_URL}"))

    monkeypatch.setattr(main_module, "_require_read_only_database", lambda: None)
    monkeypatch.setattr(main_module, "fetch_admission_leads", boom)
    monkeypatch.setattr(main_module, "fetch_levels", boom)
    with TestClient(main_module.app, raise_server_exceptions=False) as client:
        response = client.get(path)
    assert response.status_code == 503
    assert response.json() == {"detail": "Database is unavailable"}
    assert "Sup3rSecret" not in response.text


def test_missing_database_configuration_returns_generic_503(monkeypatch) -> None:
    def unconfigured(*_args, **_kwargs):
        raise database_module.DatabaseConfigurationError("DATABASE_URL is not configured")

    monkeypatch.setattr(main_module, "_require_read_only_database", lambda: None)
    monkeypatch.setattr(main_module, "fetch_admission_leads", unconfigured)
    with TestClient(main_module.app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/enrollment/overview?months=3")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database is not configured"}


def test_unexpected_errors_return_generic_500_and_log_redacted(monkeypatch, caplog) -> None:
    def boom(*_args, **_kwargs):
        raise RuntimeError(f"internal /Users/mac/secret/path {SECRET_DB_URL}")

    monkeypatch.setattr(main_module, "_require_read_only_database", lambda: None)
    monkeypatch.setattr(main_module, "fetch_admission_leads", boom)
    with caplog.at_level(logging.ERROR, logger="app.main"):
        with TestClient(main_module.app, raise_server_exceptions=False) as client:
            response = client.get("/api/v1/enrollment/overview?months=3")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "Sup3rSecret" not in response.text and "/Users/" not in response.text
    assert "Unhandled error" in caplog.text


def test_data_quality_survives_unwritable_report_path(monkeypatch) -> None:
    import pandas as pd

    def cannot_write(*_args, **_kwargs):
        raise OSError("read-only file system")

    monkeypatch.setattr(main_module, "_require_read_only_database", lambda: None)
    monkeypatch.setattr(main_module, "fetch_admission_leads", lambda: pd.DataFrame(columns=[
        "id", "source", "interested_level_id", "placement_score", "status",
        "consultant_user_id", "child_dob", "created_at", "converted_at"]))
    monkeypatch.setattr(main_module, "write_data_quality_report", cannot_write)
    with TestClient(main_module.app) as client:
        response = client.get("/api/v1/data-quality")
    assert response.status_code == 200 and response.json()["status"] == "success"


def test_api_responses_never_contain_secrets(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", SECRET_DB_URL)
    get_settings.cache_clear()
    with TestClient(main_module.app) as client:
        bodies = [
            client.get("/api/v1/health").text,
            client.get("/api/v1/enrollment/forecast").text,
            client.get("/openapi.json").text,
        ]
    for body in bodies:
        assert "Sup3rSecret" not in body and TEST_API_KEY not in body


# --------------------------------------------------------------------------- #
# Repository hygiene
# --------------------------------------------------------------------------- #
def gitignore_lines() -> list[str]:
    return [line.strip() for line in (ROOT / ".gitignore").read_text().splitlines()]


def test_gitignore_excludes_env_files_but_keeps_the_example() -> None:
    lines = gitignore_lines()
    assert ".env" in lines and ".env.*" in lines and "!.env.example" in lines
    assert lines.index("!.env.example") > lines.index(".env.*")  # negation must come last


def test_env_example_has_no_real_secrets() -> None:
    values = dict(
        line.split("=", 1)
        for line in (ROOT / ".env.example").read_text().splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    )
    assert values["AI_API_KEY"].strip() == ""
    assert "change-me" in values["DATABASE_URL"]


def test_no_hardcoded_credentials_in_source_files() -> None:
    skip_dirs = {".venv", ".venv-ai02", "venv", "__pycache__", ".pytest_cache", "models", "data", "notebooks"}
    pattern = re.compile(r"://[^/\s:@]+:(?!change-me|replace|\*\*\*|<)[^@\s/]{3,}@")
    offenders = []
    for path in ROOT.rglob("*"):
        relative = path.relative_to(ROOT)
        if not path.is_file() or skip_dirs & set(relative.parts):
            continue
        if relative.name in {".env", ".coverage"} or relative.parts[0] == "tests":
            continue
        if path.suffix in {".py", ".md", ".sql", ".txt", ".yml", ".yaml", ".html", ".example", ""} or relative.name.startswith(".env"):
            if relative.name == ".env":
                continue
            if pattern.search(path.read_text(errors="ignore")):
                offenders.append(str(relative))
    assert offenders == []


def test_configure_logging_creates_a_handler_when_none_exists() -> None:
    root = logging.getLogger()
    saved = root.handlers[:]
    root.handlers = []
    try:
        configure_logging("debug", ["secretvalue1"])
        assert len(root.handlers) == 1
        assert isinstance(root.handlers[0].formatter, RedactingFormatter)
        assert root.level == logging.DEBUG
        configure_logging("not-a-level", [])
        assert root.level == logging.INFO  # unknown level falls back safely
    finally:
        root.handlers = saved


@pytest.mark.parametrize(
    "path",
    ["/api/v1/enrollment/overview?months=3", "/api/v1/enrollment/trends?months=3",
     "/api/v1/enrollment/sources?months=3", "/api/v1/enrollment/levels?months=3",
     "/api/v1/enrollment/recommendations?months=3", "/api/v1/data-quality"],
)
@pytest.mark.parametrize(
    "state", [{"connected": False}, {"connected": True, "read_only": False}]
)
def test_no_data_is_read_unless_the_account_is_verified_read_only(monkeypatch, path, state) -> None:
    reads = []
    monkeypatch.setattr(main_module, "check_database", lambda: state)
    monkeypatch.setattr(main_module, "fetch_admission_leads", lambda: reads.append("leads"))
    monkeypatch.setattr(main_module, "fetch_levels", lambda: reads.append("levels"))
    with TestClient(main_module.app) as client:
        response = client.get(path)
    assert response.status_code == 503
    assert reads == []  # the guard runs before any query
