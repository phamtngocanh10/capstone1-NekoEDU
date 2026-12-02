import json

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import Ridge

import training.model_selection as selection_module
from training.model_selection import (
    Candidate,
    FEATURE_COLUMNS,
    atomic_joblib_dump,
    atomic_json_dump,
    candidate_registry,
    compare_on_test,
    existing_mae_on_current_window,
    fit_final_estimator,
    monthly_fingerprint,
    next_feature_row,
    predict_next_from_artifact,
    select_candidate_on_validation,
    should_promote,
    train_and_promote,
    train_and_select,
    validate_split_points,
    walk_forward_model_evaluate,
)


def monthly_data(values: list[int]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "month": pd.period_range("2023-01", periods=len(values), freq="M").astype(str),
            "enrollment_count": values,
        }
    )


def ridge_candidate(name: str, alpha: float) -> Candidate:
    return Candidate(
        name=name,
        family="ridge",
        parameters={"alpha": alpha},
        factory=lambda: Ridge(alpha=alpha),
    )


def test_candidate_registry_is_complete_and_unique() -> None:
    candidates = candidate_registry()
    assert len(candidates) == 20
    assert len({candidate.name for candidate in candidates}) == len(candidates)
    assert {candidate.family for candidate in candidates} == {
        "ridge",
        "poisson",
        "tweedie",
        "random_forest",
        "gradient_boosting",
    }


@pytest.mark.parametrize(
    ("total", "validation", "test"),
    [(45, 12, 33), (45, 24, 24), (45, 34, 33), (33, 24, 33)],
)
def test_invalid_split_points_are_rejected(total, validation, test) -> None:
    with pytest.raises(ValueError):
        validate_split_points(total, validation, test)


def test_valid_split_points() -> None:
    validate_split_points(45, 24, 33)


def test_walk_forward_model_predictions_are_non_negative() -> None:
    data = monthly_data([0, 1, 2, 3] * 8)
    result = walk_forward_model_evaluate(
        data, ridge_candidate("ridge", 1.0), start_index=24, end_index=28
    )
    assert result["test_months"] == 4
    assert all(point["predicted"] >= 0 for point in result["predictions"])
    assert result["predictions"][0]["month"] == "2025-01"


def test_walk_forward_rejects_invalid_window() -> None:
    data = monthly_data([1] * 20)
    with pytest.raises(ValueError, match="Invalid"):
        walk_forward_model_evaluate(
            data, ridge_candidate("ridge", 1.0), start_index=12
        )


def test_candidate_selection_does_not_look_at_test_period() -> None:
    values = [3 + (index % 4) for index in range(45)]
    original = monthly_data(values)
    changed_test = original.copy()
    changed_test.loc[33:, "enrollment_count"] = 1000
    candidates = [ridge_candidate("ridge_1", 1.0), ridge_candidate("ridge_100", 100.0)]

    selected_original, results_original = select_candidate_on_validation(
        original, 24, 33, candidates
    )
    selected_changed, results_changed = select_candidate_on_validation(
        changed_test, 24, 33, candidates
    )
    assert selected_original.name == selected_changed.name
    assert results_original == results_changed


def test_empty_candidate_registry_is_rejected() -> None:
    with pytest.raises(ValueError, match="At least one"):
        select_candidate_on_validation(monthly_data([1] * 45), 24, 33, [])


def test_test_comparison_uses_identical_months_for_ml_and_baselines() -> None:
    data = monthly_data([2 + index % 5 for index in range(45)])
    result = compare_on_test(data, ridge_candidate("ridge", 10.0), test_start=33)
    ml_months = [
        point["month"] for point in result["selected_ml_candidate"]["predictions"]
    ]
    assert len(ml_months) == 12
    for baseline in result["baseline_results"].values():
        assert [point["month"] for point in baseline["predictions"]] == ml_months
    assert result["production_winner"].startswith(("ml:", "baseline:"))


def test_final_estimator_fits_all_complete_feature_rows() -> None:
    data = monthly_data([2 + index % 4 for index in range(30)])
    estimator = fit_final_estimator(data, ridge_candidate("ridge", 1.0))
    prediction = estimator.predict(pd.DataFrame([[1] * len(FEATURE_COLUMNS)], columns=FEATURE_COLUMNS))
    assert prediction.shape == (1,)


def test_fingerprint_is_stable_and_changes_with_data() -> None:
    data = monthly_data([1] * 15)
    assert monthly_fingerprint(data) == monthly_fingerprint(data.copy())
    changed = data.copy()
    changed.loc[14, "enrollment_count"] = 2
    assert monthly_fingerprint(data) != monthly_fingerprint(changed)


def test_promotion_policy_rejects_worse_mae() -> None:
    existing = {"production_metrics": {"mae": 1.2}}
    assert should_promote({"production_metrics": {"mae": 1.1}}, existing)
    assert should_promote({"production_metrics": {"mae": 1.2}}, existing)
    assert not should_promote({"production_metrics": {"mae": 1.3}}, existing)
    assert should_promote({"production_metrics": {"mae": 9.0}}, None)
    assert should_promote({"production_metrics": {"mae": 9.0}}, {})


def test_atomic_artifact_and_json_writes(tmp_path) -> None:
    model_path = tmp_path / "models" / "artifact.pkl"
    metadata_path = tmp_path / "models" / "metadata.json"
    atomic_joblib_dump({"value": np.array([1, 2])}, model_path)
    atomic_json_dump({"mae": 1.2}, metadata_path)
    assert joblib.load(model_path)["value"].tolist() == [1, 2]
    assert json.loads(metadata_path.read_text()) == {"mae": 1.2}
    assert not model_path.with_suffix(".pkl.tmp").exists()
    assert not metadata_path.with_suffix(".json.tmp").exists()


def test_train_and_select_end_to_end() -> None:
    values = [3 + (index % 6) + (index // 18) for index in range(36)]
    metadata, report, artifact = train_and_select(
        monthly_data(values), validation_start=24, test_start=30
    )
    assert metadata["split"]["validation_months"] == 6
    assert metadata["split"]["test_months"] == 6
    assert len(report["validation_results"]) == len(candidate_registry())
    assert report["production_strategy"].startswith(("ml:", "baseline:"))
    assert artifact["production_strategy"] == report["production_strategy"]
    assert len(artifact["monthly_history"]) == 36
    assert artifact["selected_ml_estimator"] is not None
    if artifact["production_strategy"].startswith("ml:"):
        assert artifact["estimator"] is not None
    else:
        assert artifact["estimator"] is None


def test_train_and_promote_writes_then_protects_better_artifact(
    tmp_path, monkeypatch
) -> None:
    model_path = tmp_path / "forecast.pkl"
    metadata_path = tmp_path / "metadata.json"
    report_path = tmp_path / "report.json"
    monthly = monthly_data([1] * 15)

    first_metadata = {"production_metrics": {"mae": 1.0}}
    first_report = {
        **first_metadata,
        "production_strategy": "baseline:last_month",
    }
    first_artifact = {"marker": "better"}
    monkeypatch.setattr(
        selection_module,
        "train_and_select",
        lambda *args, **kwargs: (first_metadata, first_report.copy(), first_artifact),
    )
    result = train_and_promote(monthly, model_path, metadata_path, report_path)
    assert result["promotion"]["promoted"] is True
    assert joblib.load(model_path)["marker"] == "better"

    worse_metadata = {"production_metrics": {"mae": 2.0}}
    worse_report = {
        **worse_metadata,
        "production_strategy": "baseline:rolling_3_month",
    }
    monkeypatch.setattr(
        selection_module,
        "train_and_select",
        lambda *args, **kwargs: (
            worse_metadata,
            worse_report.copy(),
            {"marker": "worse"},
        ),
    )
    result = train_and_promote(monthly, model_path, metadata_path, report_path)
    assert result["promotion"]["promoted"] is False
    assert joblib.load(model_path)["marker"] == "better"
    assert json.loads(metadata_path.read_text())["production_metrics"]["mae"] == 1.0


def test_next_feature_row_uses_latest_history() -> None:
    data = monthly_data(list(range(1, 14)))
    row = next_feature_row(data).iloc[0]
    assert row["lag_1"] == 13
    assert row["lag_2"] == 12
    assert row["rolling_mean_3"] == 12
    assert row["rolling_mean_6"] == 10.5
    assert row["lag_12"] == 2


def test_next_feature_row_requires_twelve_months() -> None:
    with pytest.raises(ValueError, match="12 months"):
        next_feature_row(monthly_data([1] * 11))


def test_predict_next_from_baseline_artifact() -> None:
    data = monthly_data([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
    artifact = {
        "production_strategy": "baseline:rolling_6_month",
        "monthly_history": data.to_dict(orient="records"),
        "estimator": None,
    }
    result = predict_next_from_artifact(artifact)
    assert result == {
        "month": "2024-01",
        "predicted_enrollments": 9.5,
        "strategy": "baseline:rolling_6_month",
    }


def test_predict_next_from_ml_artifact_is_non_negative() -> None:
    data = monthly_data([2 + index % 4 for index in range(20)])
    estimator = fit_final_estimator(data, ridge_candidate("ridge", 10.0))
    artifact = {
        "production_strategy": "ml:ridge",
        "monthly_history": data.to_dict(orient="records"),
        "estimator": estimator,
    }
    result = predict_next_from_artifact(artifact)
    assert result["predicted_enrollments"] >= 0


@pytest.mark.parametrize(
    ("artifact", "message"),
    [
        ({"monthly_history": monthly_data([1] * 12).to_dict("records")}, "strategy"),
        (
            {
                "production_strategy": "ml:missing",
                "monthly_history": monthly_data([1] * 12).to_dict("records"),
                "estimator": None,
            },
            "fitted estimator",
        ),
        (
            {
                "production_strategy": "unknown",
                "monthly_history": monthly_data([1] * 12).to_dict("records"),
            },
            "Unknown production strategy",
        ),
    ],
)
def test_invalid_artifacts_are_rejected(artifact, message) -> None:
    with pytest.raises(ValueError, match=message):
        predict_next_from_artifact(artifact)


def _report(baseline_mae: float, ml_name: str = "ridge", ml_mae: float = 3.0) -> dict:
    return {
        "test_comparison": {
            "baseline_results": {"rolling_6_month": {"metrics": {"mae": baseline_mae}}},
            "selected_ml_candidate": {"candidate": ml_name, "metrics": {"mae": ml_mae}},
        }
    }


def test_existing_mae_uses_current_window_for_baseline() -> None:
    existing = {"production_strategy": "baseline:rolling_6_month",
                "production_metrics": {"mae": 0.5}}
    mae = existing_mae_on_current_window(existing, monthly_data([1] * 45), _report(2.5), 33)
    assert mae == 2.5  # not the stale 0.5


def test_existing_mae_for_ml_strategy_reuses_or_reevaluates() -> None:
    data = monthly_data([2 + i % 5 for i in range(45)])
    same = {"production_strategy": "ml:ridge"}
    assert existing_mae_on_current_window(same, data, _report(9, "ridge", 1.7), 33) == 1.7
    other = {"production_strategy": "ml:ridge_alpha_10_0"}
    mae = existing_mae_on_current_window(other, data, _report(9, "ridge", 1.7), 33)
    assert mae is not None and mae >= 0


def test_existing_mae_returns_none_when_not_comparable() -> None:
    data = monthly_data([1] * 45)
    assert existing_mae_on_current_window(None, data, _report(1), 33) is None
    assert existing_mae_on_current_window({}, data, _report(1), 33) is None
    assert existing_mae_on_current_window(
        {"production_strategy": "ml:gone"}, data, _report(1), 33) is None
    assert existing_mae_on_current_window(
        {"production_strategy": "baseline:rolling_6_month"}, data, {}, 33) is None


def test_stale_low_mae_does_not_block_promotion_on_shifted_window(
    tmp_path, monkeypatch
) -> None:
    model_path, metadata_path = tmp_path / "m.pkl", tmp_path / "m.json"
    atomic_json_dump(
        {"production_strategy": "baseline:rolling_6_month",
         "production_metrics": {"mae": 0.5}}, metadata_path)
    new_meta = {"production_strategy": "baseline:rolling_6_month",
                "production_metrics": {"mae": 2.0}}
    new_report = {**new_meta, **_report(2.0)}
    monkeypatch.setattr(selection_module, "train_and_select",
                        lambda *a, **k: (new_meta, new_report, {"marker": "new"}))
    result = train_and_promote(
        monthly_data([1] * 45), model_path, metadata_path, tmp_path / "r.json")
    assert result["promotion"]["promoted"] is True
    assert result["promotion"]["existing_mae_on_current_window"] == 2.0
    assert joblib.load(model_path)["marker"] == "new"


def test_final_estimator_requires_complete_feature_rows() -> None:
    with pytest.raises(ValueError, match="No complete rows"):
        fit_final_estimator(monthly_data([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]), ridge_candidate("r", 1.0))


def test_existing_mae_is_none_for_unknown_strategy_prefix() -> None:
    assert existing_mae_on_current_window(
        {"production_strategy": "neural:x"}, monthly_data([1] * 45), _report(1), 33
    ) is None
