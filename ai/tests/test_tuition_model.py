# filepath: tests/test_tuition_model.py
"""Unit tests for AI01 tuition feature extraction, model selection, and artifact verification."""
from __future__ import annotations

from pathlib import Path
import joblib
import pandas as pd
import pytest

from training.tuition_features import TUITION_FEATURES, prepare_features
from training.tuition_model import run_model_selection


@pytest.fixture
def sample_tuition_df() -> pd.DataFrame:
    """Create a minimal synthetic dataframe matching tuition_data.csv structure."""
    rows = []
    for i in range(30):
        rows.append({
            "has_sibling_num": 1 if i % 2 == 0 else 0,
            "t7_status_code": i % 3,
            "t8_status_code": (i + 1) % 3,
            "has_t9_deduction": 1 if i % 5 == 0 else 0,
            "absent_rate_prev": 0.125 * (i % 8),
            "days_since_enrollment": i * 10,
            "enrollment_month": (i % 12) + 1,
            "level_group_code": i % 3,
            "is_overdue_t9": 1 if i in [3, 7, 12, 19, 25] else 0,
        })
    return pd.DataFrame(rows)


def test_prepare_features_schema_and_length(sample_tuition_df: pd.DataFrame):
    """Verify that prepare_features outputs correct features and matches TUITION_FEATURES."""
    X, y, feature_names = prepare_features(sample_tuition_df)
    assert list(X.columns) == TUITION_FEATURES
    assert feature_names == TUITION_FEATURES
    assert len(X) == len(sample_tuition_df)
    assert len(y) == len(sample_tuition_df)
    assert not X.isna().any().any()


def test_prepare_features_handles_missing_values():
    """Verify that prepare_features fills NaNs defensively with 0."""
    dirty_df = pd.DataFrame([{
        "has_sibling_num": None,
        "t7_status_code": None,
        "t8_status_code": None,
        "has_t9_deduction": None,
        "absent_rate_prev": None,
        "days_since_enrollment": None,
        "enrollment_month": None,
        "level_group_code": None,
        "is_overdue_t9": None,
    }])
    X, y, _ = prepare_features(dirty_df)
    assert (X.iloc[0] == 0).all()
    assert y.iloc[0] == 0


def test_run_model_selection_produces_valid_artifact(tmp_path: Path, sample_tuition_df: pd.DataFrame):
    """Verify end-to-end training and artifact saving to disk."""
    csv_path = tmp_path / "mock_tuition.csv"
    model_dir = tmp_path / "models"
    sample_tuition_df.to_csv(csv_path, index=False)

    artifact = run_model_selection(data_path=csv_path, model_dir=model_dir)

    expected_pkl = model_dir / "tuition_risk_model.pkl"
    expected_report = model_dir / "tuition_model_selection_results.json"
    expected_meta = model_dir / "tuition_model_metadata.json"

    assert expected_pkl.exists()
    assert expected_report.exists()
    assert expected_meta.exists()

    loaded = joblib.load(expected_pkl)
    assert loaded["artifact_version"] == "2.0.0"
    assert loaded["service"] == "NEKO Edu AI01 - Tuition"
    assert "classifier" in loaded
    assert loaded["feature_names"] == TUITION_FEATURES
