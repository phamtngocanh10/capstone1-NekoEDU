import pandas as pd
import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

import app.database as database_module
from app.config import get_settings
from app.database import (
    ADMISSION_COLUMNS,
    DatabaseConfigurationError,
    check_database,
    fetch_admission_leads,
    fetch_levels,
)

PERSONAL_COLUMNS = ("full_name", "phone", "email", "parent_name", "address", "note")


@pytest.fixture
def sqlite_engine(monkeypatch):
    """In-memory database where ``dbo.<table>`` works through an attached schema."""
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def attach(connection, _record):
        connection.execute("ATTACH DATABASE ':memory:' AS dbo")

    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE dbo.admission_leads ("
            "id INTEGER PRIMARY KEY, source TEXT, interested_level_id INTEGER,"
            " placement_score REAL, status TEXT, consultant_user_id INTEGER,"
            " child_dob TEXT, created_at TEXT, converted_at TEXT,"
            " full_name TEXT, phone TEXT, email TEXT, parent_name TEXT,"
            " address TEXT, note TEXT)"
        ))
        connection.execute(text("CREATE TABLE dbo.levels (id INTEGER PRIMARY KEY, name TEXT, secret TEXT)"))
        rows = [
            (3, "ZALO", 2, None, "NEW", 1, "2017-01-01", "2026-02-01T09:00:00", None),
            (1, "FACEBOOK", 1, 7.5, "ENROLLED", 2, "2016-05-05", "2026-01-05T09:00:00", "2026-01-20"),
            (2, "WEBSITE", None, None, "LOST", None, None, "2026-01-05T09:00:00", None),
        ]
        for row in rows:
            connection.execute(
                text(
                    "INSERT INTO dbo.admission_leads VALUES (:id,:source,:lvl,:score,:status,:cons,:dob,:created,"
                    ":conv,'Nguyen Van A','0900000000','a@example.com','Parent','Hanoi','private note')"
                ),
                dict(zip(("id", "source", "lvl", "score", "status", "cons", "dob", "created", "conv"), row)),
            )
        connection.execute(text("INSERT INTO dbo.levels VALUES (2,'KID 1','x'),(1,'KINDY','y')"))
    monkeypatch.setattr(database_module, "get_engine", lambda: engine)
    return engine


# --- queries ------------------------------------------------------------- #
def test_fetch_admission_leads_returns_only_allowed_columns_in_order(sqlite_engine) -> None:
    frame = fetch_admission_leads()
    assert tuple(frame.columns) == ADMISSION_COLUMNS
    for column in PERSONAL_COLUMNS:
        assert column not in frame.columns


def test_fetch_admission_leads_is_ordered_by_created_at_then_id(sqlite_engine) -> None:
    assert fetch_admission_leads()["id"].tolist() == [1, 2, 3]


def test_fetch_admission_leads_keeps_nulls_as_missing(sqlite_engine) -> None:
    row = fetch_admission_leads().set_index("id").loc[2]
    assert pd.isna(row["interested_level_id"]) and pd.isna(row["converted_at"])


def test_fetch_admission_leads_on_empty_table(sqlite_engine) -> None:
    with sqlite_engine.begin() as connection:
        connection.execute(text("DELETE FROM dbo.admission_leads"))
    frame = fetch_admission_leads()
    assert frame.empty and tuple(frame.columns) == ADMISSION_COLUMNS


def test_fetch_levels_returns_id_and_name_only(sqlite_engine) -> None:
    frame = fetch_levels()
    assert list(frame.columns) == ["id", "name"]
    assert frame["id"].tolist() == [1, 2] and frame["name"].tolist() == ["KINDY", "KID 1"]


def test_queries_are_select_only() -> None:
    import inspect

    source = inspect.getsource(database_module)
    for verb in ("INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "EXEC", "TRUNCATE", "MERGE"):
        assert verb not in source.replace("HAS_PERMS_BY_NAME", "").replace("'INSERT'", "").replace(
            "'UPDATE'", "").replace("'DELETE'", ""), verb


def test_analytics_run_against_database_frames(sqlite_engine) -> None:
    from app.services.analytics import enrollment_overview

    result = enrollment_overview(fetch_admission_leads(), "2026-01", "2026-02")
    assert result["total_leads"] == 3 and result["enrolled"] == 1 and result["lost"] == 1


# --- permission check ---------------------------------------------------- #
class FakeResult:
    def __init__(self, row):
        self.row = row

    def mappings(self):
        return self

    def one(self):
        return self.row


class FakeConnection:
    def __init__(self, row):
        self.row = row

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, _statement):
        return FakeResult(self.row)


class FakeEngine:
    def __init__(self, row):
        self.row = row

    def connect(self):
        return FakeConnection(self.row)


def permissions(select=1, insert=0, update=0, delete=0, database="neko_edu", login="neko_ai_reader"):
    return {
        "database_name": database, "login_name": login, "can_select": select,
        "can_insert": insert, "can_update": update, "can_delete": delete,
    }


def use(monkeypatch, row):
    monkeypatch.setattr(database_module, "get_engine", lambda: FakeEngine(row))


def test_check_database_accepts_select_only_account(monkeypatch) -> None:
    use(monkeypatch, permissions())
    assert check_database() == {
        "connected": True, "database": "neko_edu", "login": "neko_ai_reader",
        "permissions": {"select": True, "insert": False, "update": False, "delete": False},
        "read_only": True,
    }


@pytest.mark.parametrize("granted", ["insert", "update", "delete"])
def test_check_database_rejects_any_write_permission(monkeypatch, granted) -> None:
    use(monkeypatch, permissions(**{granted: 1}))
    result = check_database()
    assert result["connected"] is True and result["read_only"] is False
    assert result["permissions"][granted] is True


def test_check_database_rejects_all_write_permissions_together(monkeypatch) -> None:
    use(monkeypatch, permissions(insert=1, update=1, delete=1))
    assert check_database()["read_only"] is False


def test_check_database_requires_select(monkeypatch) -> None:
    use(monkeypatch, permissions(select=0))
    assert check_database()["read_only"] is False


@pytest.mark.parametrize("value", [None, 0])
def test_check_database_treats_null_permission_as_denied(monkeypatch, value) -> None:
    use(monkeypatch, permissions(select=1, insert=value))
    assert check_database()["permissions"]["insert"] is False


# --- engine ---------------------------------------------------------------- #
def test_get_engine_requires_configuration(monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    get_settings.cache_clear()
    database_module.get_engine.cache_clear()
    with pytest.raises(DatabaseConfigurationError, match="DATABASE_URL"):
        database_module.get_engine()
    monkeypatch.setenv("DATABASE_URL", "")
    get_settings.cache_clear()
    database_module.get_engine.cache_clear()
    with pytest.raises(DatabaseConfigurationError):
        database_module.get_engine()
    database_module.get_engine.cache_clear()


def test_get_engine_uses_secret_url_and_timeouts(monkeypatch) -> None:
    captured = {}
    monkeypatch.setenv("DATABASE_URL", "mssql+pyodbc://u:pw@h/db")
    monkeypatch.setenv("DATABASE_CONNECT_TIMEOUT_SECONDS", "7")
    get_settings.cache_clear()
    database_module.get_engine.cache_clear()
    monkeypatch.setattr(
        database_module, "create_engine", lambda url, **kw: captured.update(url=url, **kw) or "engine"
    )
    assert database_module.get_engine() == "engine"
    assert captured["url"] == "mssql+pyodbc://u:pw@h/db"
    assert captured["pool_pre_ping"] is True
    assert captured["connect_args"] == {"timeout": 7}
    database_module.get_engine.cache_clear()
