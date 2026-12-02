import numpy as np
import pandas as pd
import pytest

from training.baselines import (
    baseline_prediction,
    calculate_metrics,
    evaluate_all_baselines,
    walk_forward_evaluate,
    write_baseline_report,
)


def monthly(values: list[int], start: str = "2025-01") -> pd.DataFrame:
    return pd.DataFrame(
        {
            "month": pd.period_range(start, periods=len(values), freq="M").astype(str),
            "enrollment_count": values,
        }
    )


def test_each_baseline_prediction() -> None:
    history = pd.Series(range(1, 13), dtype=float)
    assert baseline_prediction(history, "last_month") == 12
    assert baseline_prediction(history, "drift") == 13
    assert baseline_prediction(history, "rolling_3_month") == 11
    assert baseline_prediction(history, "rolling_6_month") == 9.5
    assert round(baseline_prediction(history, "wma_3_month"), 4) == round((10*1 + 11*2 + 12*3) / 6.0, 4)
    assert round(baseline_prediction(history, "wma_6_month"), 4) == round((7*1 + 8*2 + 9*3 + 10*4 + 11*5 + 12*6) / 21.0, 4)
    assert baseline_prediction(history, "seasonal_naive") == 1


def test_baseline_rejects_insufficient_history() -> None:
    with pytest.raises(ValueError, match="6 months"):
        baseline_prediction(pd.Series([1, 2, 3]), "rolling_6_month")
    with pytest.raises(ValueError, match="12 months"):
        baseline_prediction(pd.Series(range(6)), "seasonal_naive")


def test_metrics_are_calculated_exactly() -> None:
    result = calculate_metrics(np.array([2, 4]), np.array([1, 6]))
    assert result == {"mae": 1.5, "rmse": 1.5811, "wape": 0.5}


def test_wape_is_none_when_all_actual_values_are_zero() -> None:
    result = calculate_metrics(np.array([0, 0]), np.array([1, 0]))
    assert result["mae"] == 0.5
    assert result["wape"] is None


def test_walk_forward_uses_expanding_history() -> None:
    result = walk_forward_evaluate(
        monthly(list(range(1, 16))), "last_month", minimum_train_months=12
    )
    assert result["test_months"] == 3
    assert [point["predicted"] for point in result["predictions"]] == [12, 13, 14]
    assert result["metrics"]["mae"] == 1.0


def test_walk_forward_rejects_short_dataset() -> None:
    with pytest.raises(ValueError, match="13 months"):
        walk_forward_evaluate(monthly([1] * 12), "seasonal_naive")


def test_all_baselines_select_lowest_mae() -> None:
    report = evaluate_all_baselines(monthly([5] * 18))
    assert report["selected_strategy"] == "last_month"
    assert set(report["results"]) == {
        "last_month",
        "drift",
        "rolling_3_month",
        "rolling_6_month",
        "wma_3_month",
        "wma_6_month",
        "seasonal_naive",
    }
    assert all(item["metrics"]["mae"] == 0 for item in report["results"].values())


def test_unknown_strategy_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown"):
        baseline_prediction(pd.Series([1]), "magic")


def test_empty_history_and_short_rolling_three_are_rejected() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        baseline_prediction(pd.Series(dtype=float), "last_month")
    with pytest.raises(ValueError, match="3 months"):
        baseline_prediction(pd.Series([1, 2]), "rolling_3_month")


def test_metrics_reject_empty_or_different_lengths() -> None:
    with pytest.raises(ValueError, match="same non-zero length"):
        calculate_metrics(np.array([]), np.array([]))
    with pytest.raises(ValueError, match="same non-zero length"):
        calculate_metrics(np.array([1]), np.array([1, 2]))


def test_walk_forward_rejects_invalid_minimum_and_strategy() -> None:
    data = monthly([1] * 15)
    with pytest.raises(ValueError, match="positive"):
        walk_forward_evaluate(data, "last_month", minimum_train_months=0)
    with pytest.raises(ValueError, match="Unknown"):
        walk_forward_evaluate(data, "magic")


def test_baseline_report_can_be_written(tmp_path) -> None:
    path = tmp_path / "nested" / "report.json"
    write_baseline_report({"selected_strategy": "last_month"}, path)
    assert '"selected_strategy": "last_month"' in path.read_text()

