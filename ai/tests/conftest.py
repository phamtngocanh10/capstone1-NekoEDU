import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings

TEST_API_KEY = "test-key-0123456789-abcdefghijklmnopqrstuvwxyz"


@pytest.fixture(autouse=True)
def api_key_environment(monkeypatch, tmp_path):
    """Configure a valid API key and send it by default from every TestClient.

    Tests that exercise authentication pass ``headers={}`` (or their own
    headers) to opt out of the default key.
    """
    # Tests must never depend on (or leak) the developer's real .env file or production SQLite prediction log.
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("AI_API_KEY", TEST_API_KEY)
    monkeypatch.setenv("AI_PREDICTION_LOG_SQLITE_PATH", str(tmp_path / "pytest_prediction_logs.sqlite3"))
    get_settings.cache_clear()
    original_init = TestClient.__init__

    def init_with_key(self, *args, **kwargs):
        if kwargs.get("headers") is None:
            kwargs["headers"] = {"X-API-Key": TEST_API_KEY}
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(TestClient, "__init__", init_with_key)
    yield
    get_settings.cache_clear()


@pytest.fixture
def admission_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "id": 1,
                "source": "FACEBOOK",
                "interested_level_id": 1,
                "placement_score": None,
                "status": "NEW",
                "consultant_user_id": 1,
                "child_dob": "2018-01-01",
                "created_at": "2026-01-02T09:00:00+07:00",
                "converted_at": None,
            },
            {
                "id": 2,
                "source": "REFERRAL",
                "interested_level_id": 2,
                "placement_score": 7.0,
                "status": "ENROLLED",
                "consultant_user_id": 1,
                "child_dob": "2016-01-01",
                "created_at": "2026-01-10T09:00:00+07:00",
                "converted_at": "2026-02-03",
            },
            {
                "id": 3,
                "source": "FACEBOOK",
                "interested_level_id": 1,
                "placement_score": 5.0,
                "status": "LOST",
                "consultant_user_id": 2,
                "child_dob": "2018-06-01",
                "created_at": "2026-02-02T09:00:00+07:00",
                "converted_at": None,
            },
            {
                "id": 4,
                "source": "REFERRAL",
                "interested_level_id": 2,
                "placement_score": 8.0,
                "status": "ENROLLED",
                "consultant_user_id": 2,
                "child_dob": "2016-04-01",
                "created_at": "2026-03-01T09:00:00+07:00",
                "converted_at": "2026-03-20",
            },
            {
                "id": 5,
                "source": "ZALO",
                "interested_level_id": 3,
                "placement_score": 6.0,
                "status": "TESTED",
                "consultant_user_id": 2,
                "child_dob": "2015-04-01",
                "created_at": "2026-03-10T09:00:00+07:00",
                "converted_at": None,
            },
        ]
    )


@pytest.fixture
def levels_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"id": 1, "name": "KINDY"},
            {"id": 2, "name": "KID 1"},
            {"id": 3, "name": "KID 2"},
        ]
    )

