# filepath: tests/test_financial_model.py
"""Unit tests for AI03 financial feature extraction, model selection, and No Free Lunch rule."""
from __future__ import annotations

from pathlib import Path
import joblib
import pandas as pd
import pytest

from training.financial_features import FINANCIAL_FEATURES, build_time_features
from training.financial_model import BaselineRollingModel, run_financial_model_selection


@pytest.fixture
def sample_financial_df() -> pd.DataFrame:
    """Create a minimal synthetic financial dataframe with 10 months."""
    rows = []
    base_rev = 100_000_000
    for i in range(10):
        student_count = 100 + i * 20
        actual_rev = base_rev + i * 15_000_000
        total_exp = 70_000_000 + i * 5_000_000
        fixed_costs = 50_000_000
        variable_costs = total_exp - fixed_costs

        rows.append({
            "period_str": f"2026-{i+1:02d}",
            "student_count": student_count,
            "actual_revenue": actual_rev,
            "total_expenses": total_exp,
            "ARPU": actual_rev / student_count,
            "fixed_cost_ratio": fixed_costs / total_exp,
            "variable_cost_ratio": variable_costs / total_exp,
        })
    return pd.DataFrame(rows)


def test_build_time_features_columns_and_shapes(sample_financial_df: pd.DataFrame):
    """Verify time series lag creation and column alignment."""
    X, y, features = build_time_features(sample_financial_df)
    assert list(X.columns) == FINANCIAL_FEATURES
    assert features == FINANCIAL_FEATURES
    assert len(X) == len(y)
    # Lags drop rows that have NaNs, so length should be non-empty
    assert len(X) > 0
    assert not X.isna().any().any()


def test_baseline_rolling_model_predict():
    """Verify BaselineRollingModel behavior."""
    model = BaselineRollingModel(window=3)
    mock_X = pd.DataFrame({
        "rolling_3_revenue": [100.0, 110.0, 120.0],
        "lag_1_revenue": [95.0, 105.0, 115.0],
    })
    preds = model.predict(mock_X)
    assert (preds == mock_X["rolling_3_revenue"].to_numpy()).all()


def test_run_financial_model_selection_produces_valid_artifact(tmp_path: Path, sample_financial_df: pd.DataFrame):
    """Verify end-to-end financial model selection and artifact export."""
    csv_path = tmp_path / "mock_finance.csv"
    model_dir = tmp_path / "models"
    sample_financial_df.to_csv(csv_path, index=False)

    artifact = run_financial_model_selection(data_path=csv_path, model_dir=model_dir)

    expected_pkl = model_dir / "financial_forecast.pkl"
    expected_report = model_dir / "financial_model_selection_results.json"
    expected_meta = model_dir / "financial_model_metadata.json"

    assert expected_pkl.exists()
    assert expected_report.exists()
    assert expected_meta.exists()

    loaded = joblib.load(expected_pkl)
    assert loaded["artifact_version"] == "2.0.0"
    assert loaded["service"] == "NEKO Edu AI03 - Financial"
    assert "forecast_model" in loaded
    assert loaded["feature_names"] == FINANCIAL_FEATURES
