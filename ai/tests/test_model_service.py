import json
import math
from datetime import date

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import Ridge

from app.services.model_service import (
    INTERVAL_METHOD,
    MAX_HORIZON,
    STATUS_INVALID,
    STATUS_LOADED,
    STATUS_MISSING,
    ForecastInputError,
    ModelService,
    ModelUnavailableError,
)
from training.baselines import BASELINE_STRATEGIES
from training.features import create_forecast_features
from training.model_selection import (
    FEATURE_COLUMNS,
    feature_row_from_values,
    predict_next_from_artifact,
)

FINGERPRINT = "abc123"
VALUES = [3, 5, 4, 6, 8, 7, 5, 9, 6, 4, 7, 10, 8, 6]  # 14 months from 2025-01


def make_history(values=VALUES, start="2025-01") -> list[dict]:
    months = pd.period_range(start, periods=len(values), freq="M").astype(str)
    return [{"month": m, "enrollment_count": int(v)} for m, v in zip(months, values)]


def make_metadata(history, **extra) -> dict:
    return {
        "trained_at_utc": "2026-11-12T14:07:49+00:00",
        "data_period": {
            "from": history[0]["month"], "to": history[-1]["month"], "months": len(history)
        },
        "data_fingerprint_sha256": FINGERPRINT,
        "split": {"test_period": {"from": "2026-01", "to": "2026-12"}},
        "production_metrics": {"mae": 1.5, "rmse": 2.0, "wape": 0.3},
        "selected_ml_candidate": "ridge_alpha_100_0",
        "ml_beats_best_baseline": False,
        **extra,
    }


def make_artifact(strategy="baseline:rolling_3_month", values=VALUES, estimator=None, **meta):
    history = make_history(values)
    return {
        "production_strategy": strategy,
        "monthly_history": history,
        "estimator": estimator,
        "metadata": make_metadata(history, **meta),
    }


def make_report(strategy="baseline:rolling_3_month", errors=(1, -2, 0.5, 3, -1, 2, 0, 1, -1, 2, 1, -3),
                fingerprint=FINGERPRINT) -> dict:
    points = [
        {"month": f"2026-{i + 1:02d}", "actual": 10 + e, "predicted": 10.0}
        for i, e in enumerate(errors)
    ]
    comparison = {
        "selected_ml_candidate": {"predictions": points},
        "baseline_results": {
            name: {"predictions": points} for name in BASELINE_STRATEGIES
        },
    }
    return {
        "production_strategy": strategy,
        "data_fingerprint_sha256": fingerprint,
        "test_comparison": comparison,
    }


def loaded(strategy="baseline:rolling_3_month", report=True, **kwargs) -> ModelService:
    artifact = make_artifact(strategy, **kwargs)
    service = ModelService.from_artifact(
        artifact, report=make_report(strategy) if report is True else report
    )
    assert service.loaded, service.error
    return service


class FakeEstimator:
    def __init__(self, fn):
        self.fn = fn
        self.rows: list[pd.DataFrame] = []

    def predict(self, frame):
        self.rows.append(frame)
        return np.array([self.fn(len(self.rows), frame)])


# --------------------------------------------------------------------------- #
# Validation at load time
# --------------------------------------------------------------------------- #
def test_valid_artifact_is_loaded() -> None:
    service = ModelService.from_artifact(make_artifact())
    assert service.status == STATUS_LOADED and service.loaded
    assert service.error is None
    assert service.strategy == "baseline:rolling_3_month"


@pytest.mark.parametrize("name", sorted(BASELINE_STRATEGIES))
def test_every_baseline_strategy_loads_with_enough_history(name) -> None:
    assert ModelService.from_artifact(make_artifact(f"baseline:{name}")).loaded


def _without(key):
    def build():
        artifact = make_artifact()
        artifact.pop(key)
        return artifact
    return build


@pytest.mark.parametrize(
    ("artifact", "message"),
    [
        (None, "dictionary"),
        ([], "dictionary"),
        ("model", "dictionary"),
        (_without("production_strategy")(), "production strategy"),
        ({**make_artifact(), "production_strategy": 7}, "production strategy"),
        (make_artifact("baseline:magic"), "Unknown baseline"),
        (make_artifact("neural:x"), "Unknown production strategy"),
        (make_artifact("ml:ridge", estimator=None), "fitted estimator"),
        (_without("monthly_history")(), "no monthly history"),
        ({**make_artifact(), "monthly_history": []}, "no monthly history"),
        (_without("metadata")(), "metadata is missing"),
        ({**make_artifact(), "metadata": {"data_period": {"from": "a", "to": "b", "months": 1}}}, "trained_at_utc"),
        ({**make_artifact(), "metadata": {"trained_at_utc": "x"}}, "data_period"),
        ({**make_artifact(), "metadata": {"trained_at_utc": "x", "data_period": {"from": "a"}}}, "data_period"),
        ({**make_artifact(), "monthly_history": [{"month": "bad", "enrollment_count": 1}] * 3}, ""),
        ({**make_artifact(), "monthly_history": [{"month": "2025-01", "enrollment_count": -1}]}, ""),
    ],
)
def test_invalid_artifacts_are_rejected_without_raising(artifact, message) -> None:
    service = ModelService.from_artifact(artifact)
    assert service.status == STATUS_INVALID and not service.loaded
    assert message in service.error


def test_history_too_short_for_strategy_is_rejected() -> None:
    assert not ModelService.from_artifact(make_artifact("baseline:rolling_6_month", values=[1, 2, 3])).loaded
    assert not ModelService.from_artifact(make_artifact("baseline:seasonal_naive", values=[1] * 11)).loaded
    assert ModelService.from_artifact(make_artifact("baseline:seasonal_naive", values=[1] * 12)).loaded


def test_estimator_failing_smoke_test_is_rejected() -> None:
    def boom(*_):
        raise RuntimeError("bad estimator")

    service = ModelService.from_artifact(make_artifact("ml:x", estimator=FakeEstimator(boom)))
    assert service.status == STATUS_INVALID


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_non_finite_prediction_is_rejected(bad) -> None:
    service = ModelService.from_artifact(
        make_artifact("ml:x", estimator=FakeEstimator(lambda *_: bad))
    )
    assert service.status == STATUS_INVALID and "non-finite" in service.error


def test_ml_artifact_needs_twelve_months() -> None:
    estimator = FakeEstimator(lambda *_: 5.0)
    assert not ModelService.from_artifact(make_artifact("ml:x", values=[1] * 11, estimator=estimator)).loaded
    assert ModelService.from_artifact(make_artifact("ml:x", values=[1] * 12, estimator=FakeEstimator(lambda *_: 5.0))).loaded


def test_metadata_falls_back_to_separate_file_content() -> None:
    artifact = make_artifact()
    fallback = artifact.pop("metadata")
    assert not ModelService.from_artifact(artifact).loaded
    assert ModelService.from_artifact(artifact, fallback_metadata=fallback).loaded


def test_unavailable_service_state() -> None:
    service = ModelService.unavailable()
    assert service.status == STATUS_MISSING and not service.loaded
    assert service.strategy is None and service.artifact is None


# --------------------------------------------------------------------------- #
# Forecast values
# --------------------------------------------------------------------------- #
def values_of(result, key="predicted_enrollments"):
    return [row[key] for row in result["forecasts"]]


def test_horizon_one_matches_training_prediction_for_every_baseline() -> None:
    for name in BASELINE_STRATEGIES:
        service = loaded(f"baseline:{name}")
        expected = predict_next_from_artifact(service.artifact)
        result = service.forecast(1)
        assert result["forecasts"][0]["month"] == expected["month"]
        assert result["forecasts"][0]["predicted_enrollments"] == expected["predicted_enrollments"]


def test_last_month_baseline_is_flat_for_all_steps() -> None:
    result = loaded("baseline:last_month").forecast(3)
    assert values_of(result) == [6.0, 6.0, 6.0]


def test_rolling_three_baseline_recurses_on_its_own_forecasts() -> None:
    result = loaded("baseline:rolling_3_month").forecast(3)
    first = (10 + 8 + 6) / 3
    second = (8 + 6 + first) / 3
    third = (6 + first + second) / 3
    assert values_of(result) == [round(first, 4), round(second, 4), round(third, 4)]


def test_rolling_six_baseline_recursion() -> None:
    result = loaded("baseline:rolling_6_month").forecast(2)
    window = VALUES[-6:]
    first = sum(window) / 6
    second = (sum(window[1:]) + first) / 6
    assert values_of(result) == [round(first, 4), round(second, 4)]


def test_seasonal_naive_uses_value_twelve_months_back() -> None:
    values = list(range(1, 15))  # 14 months, 2025-01..2026-02
    result = loaded("baseline:seasonal_naive", values=values).forecast(3)
    # next months 2026-03.. map to months 2025-03.. (values 3, 4, 5)
    assert values_of(result) == [3.0, 4.0, 5.0]


def test_months_are_consecutive_and_roll_over_the_year() -> None:
    service = loaded("baseline:last_month", values=[4] * 11 + [5])  # ends 2025-12
    months = [row["month"] for row in service.forecast(3)["forecasts"]]
    assert months == ["2026-01", "2026-02", "2026-03"]
    service = loaded("baseline:last_month", values=[4] * 12 + [5] * 11)  # ends 2026-11
    months = [row["month"] for row in service.forecast(3)["forecasts"]]
    assert months == ["2026-12", "2027-01", "2027-02"]
    assert [row["horizon_step"] for row in service.forecast(3)["forecasts"]] == [1, 2, 3]


def test_forecast_length_follows_horizon() -> None:
    service = loaded()
    for horizon in range(1, MAX_HORIZON + 1):
        assert len(service.forecast(horizon)["forecasts"]) == horizon
        assert service.forecast(horizon)["horizon"] == horizon


def test_ml_forecast_uses_fractional_recursive_features() -> None:
    estimator = FakeEstimator(lambda call, frame: 6.5 + call * 0.25)
    service = ModelService.from_artifact(make_artifact("ml:fake", estimator=estimator))
    estimator.rows.clear()
    result = service.forecast(3)
    assert values_of(result) == [6.75, 7.0, 7.25]
    # step 2 sees the (fractional) step 1 forecast as lag_1 - not a truncated int
    assert estimator.rows[1].iloc[0]["lag_1"] == 6.75
    assert estimator.rows[2].iloc[0]["lag_1"] == 7.0
    assert estimator.rows[2].iloc[0]["lag_2"] == 6.75
    assert list(estimator.rows[0].columns) == list(FEATURE_COLUMNS)


def test_ml_forecast_month_features_match_the_forecast_month() -> None:
    estimator = FakeEstimator(lambda *_: 5.0)
    service = ModelService.from_artifact(make_artifact("ml:fake", estimator=estimator))
    estimator.rows.clear()
    service.forecast(2)  # history ends 2026-02 -> 2026-03, 2026-04
    for row, month in zip(estimator.rows, (3, 4)):
        assert row.iloc[0]["month_sin"] == pytest.approx(math.sin(2 * math.pi * month / 12))
        assert row.iloc[0]["month_cos"] == pytest.approx(math.cos(2 * math.pi * month / 12))


def test_real_ridge_estimator_end_to_end() -> None:
    values = [3 + (i % 5) + i // 6 for i in range(30)]
    history = pd.DataFrame(make_history(values))
    features = create_forecast_features(history).dropna(subset=list(FEATURE_COLUMNS))
    ridge = Ridge(alpha=10).fit(features[list(FEATURE_COLUMNS)], features["enrollment_count"])
    artifact = make_artifact("ml:ridge", values=values, estimator=ridge)
    service = ModelService.from_artifact(artifact)
    result = service.forecast(3)
    assert all(v >= 0 and math.isfinite(v) for v in values_of(result))
    expected_first = float(ridge.predict(feature_row_from_values(pd.Series(values), pd.Period("2027-07", "M")))[0])
    assert values_of(result)[0] == round(max(0, expected_first), 4)
    assert result["forecasts"][0]["predicted_enrollments"] == predict_next_from_artifact(artifact)["predicted_enrollments"]


def test_negative_model_output_is_clipped_to_zero_every_step() -> None:
    service = ModelService.from_artifact(make_artifact("ml:fake", estimator=FakeEstimator(lambda *_: -4.0)))
    result = service.forecast(3)
    assert values_of(result) == [0.0, 0.0, 0.0]
    assert values_of(result, "predicted_enrollments_rounded") == [0, 0, 0]


def test_zero_history_gives_zero_forecast() -> None:
    result = loaded("baseline:rolling_3_month", values=[0] * 14).forecast(3)
    assert values_of(result) == [0.0, 0.0, 0.0]


@pytest.mark.parametrize(
    ("value", "rounded"), [(0.49, 0), (0.5, 1), (2.5, 3), (3.5, 4), (6.0, 6), (6.4999, 6)]
)
def test_rounded_forecast_is_half_up(value, rounded) -> None:
    service = ModelService.from_artifact(make_artifact("ml:fake", estimator=FakeEstimator(lambda *_: value)))
    assert service.forecast(1)["forecasts"][0]["predicted_enrollments_rounded"] == rounded


def test_forecast_is_repeatable_and_does_not_mutate_the_artifact() -> None:
    service = loaded("baseline:rolling_6_month")
    before = json.dumps(service.artifact["monthly_history"])
    first, second = service.forecast(3), service.forecast(3)
    assert values_of(first) == values_of(second)
    assert json.dumps(service.artifact["monthly_history"]) == before
    assert len(service.forecast(1)["forecasts"]) == 1


# --------------------------------------------------------------------------- #
# Horizon / availability errors
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("horizon", [0, -1, 4, 10, 100])
def test_horizon_out_of_range_is_rejected(horizon) -> None:
    with pytest.raises(ForecastInputError, match="between 1 and 3"):
        loaded().forecast(horizon)


@pytest.mark.parametrize("horizon", [1.5, "2", None, True])
def test_non_integer_horizon_is_rejected(horizon) -> None:
    with pytest.raises(ForecastInputError, match="integer"):
        loaded().forecast(horizon)


@pytest.mark.parametrize("status", [STATUS_MISSING, STATUS_INVALID])
def test_unavailable_service_raises(status) -> None:
    service = ModelService.unavailable(status, "secret/path/file.pkl")
    with pytest.raises(ModelUnavailableError) as info:
        service.forecast(1)
    assert info.value.status == status
    assert "secret" not in str(info.value)


def test_invalid_horizon_is_checked_after_availability() -> None:
    with pytest.raises(ModelUnavailableError):
        ModelService.unavailable().forecast(99)


def test_runtime_failure_after_loading_becomes_unavailable() -> None:
    calls = {"n": 0}

    def flaky(*_):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("runtime failure")
        return 5.0

    service = ModelService.from_artifact(make_artifact("ml:x", estimator=FakeEstimator(flaky)))
    with pytest.raises(ModelUnavailableError) as info:
        service.forecast(1)
    assert info.value.status == STATUS_INVALID


# --------------------------------------------------------------------------- #
# Prediction interval
# --------------------------------------------------------------------------- #
ERRORS = (1, -2, 0.5, 3, -1, 2, 0, 1, -1, 2, 1, -3)


def test_interval_uses_empirical_abs_error_quantile() -> None:
    service = loaded("baseline:last_month")
    expected = float(np.quantile(np.abs(ERRORS), 0.8))
    assert service.interval["half_width"] == round(expected, 4)
    assert service.interval["available"] and service.interval["based_on_months"] == 12
    assert service.interval["method"] == INTERVAL_METHOD and service.interval["level"] == 0.8
    assert service.interval["reason"] is None


def test_interval_bounds_for_each_step_scale_with_sqrt_horizon() -> None:
    service = loaded("baseline:last_month", values=[20] * 14)
    half = service.interval["half_width"]
    rows = service.forecast(3)["forecasts"]
    for row in rows:
        width = half * math.sqrt(row["horizon_step"])
        assert row["lower_bound"] == round(20 - width, 4)
        assert row["upper_bound"] == round(20 + width, 4)
        assert row["lower_bound"] <= row["predicted_enrollments"] <= row["upper_bound"]


def test_lower_bound_is_never_negative() -> None:
    service = loaded("baseline:last_month", values=[1] * 14)
    for row in service.forecast(3)["forecasts"]:
        assert row["lower_bound"] == 0.0
        assert row["upper_bound"] > 1.0


def test_interval_is_nested_across_horizons() -> None:
    rows = loaded("baseline:last_month", values=[30] * 14).forecast(3)["forecasts"]
    widths = [r["upper_bound"] - r["lower_bound"] for r in rows]
    assert widths == sorted(widths) and widths[0] < widths[-1]


def test_ml_strategy_reads_selected_candidate_residuals() -> None:
    report = make_report("ml:fake", errors=(4,) * 12)
    report["test_comparison"]["baseline_results"] = {}
    service = ModelService.from_artifact(
        make_artifact("ml:fake", estimator=FakeEstimator(lambda *_: 10.0)), report=report
    )
    assert service.interval["half_width"] == 4.0


@pytest.mark.parametrize(
    ("mutate", "reason"),
    [
        (lambda r: None, "not available"),
        (lambda r: {**r, "data_fingerprint_sha256": "other"}, "does not match"),
        (lambda r: {**r, "production_strategy": "baseline:last_month"}, "does not match"),
        (lambda r: {**r, "test_comparison": {}}, "Only 0"),
        (lambda r: {**r, "test_comparison": {"baseline_results": {"rolling_3_month": {"predictions": r["test_comparison"]["baseline_results"]["rolling_3_month"]["predictions"][:7]}}}}, "Only 7"),
    ],
)
def test_interval_unavailable_cases(mutate, reason) -> None:
    report = mutate(make_report("baseline:rolling_3_month"))
    service = ModelService.from_artifact(make_artifact("baseline:rolling_3_month"), report=report)
    assert service.loaded
    assert service.interval["available"] is False
    assert reason in service.interval["reason"]
    result = service.forecast(2)
    assert all(r["lower_bound"] is None and r["upper_bound"] is None for r in result["forecasts"])
    assert any(w["code"] == "INTERVAL_UNAVAILABLE" for w in result["warnings"])


def test_interval_requires_exactly_eight_residuals() -> None:
    def with_n(n):
        report = make_report(errors=(1,) * n)
        return ModelService.from_artifact(make_artifact(), report=report).interval["available"]

    assert with_n(8) is True and with_n(7) is False


def test_malformed_report_points_are_skipped() -> None:
    report = make_report(errors=(1,) * 10)
    points = report["test_comparison"]["baseline_results"]["rolling_3_month"]["predictions"]
    points.extend([{"month": "x"}, {"actual": None, "predicted": 1}, {"actual": "a", "predicted": 1},
                   {"actual": float("nan"), "predicted": 1}])
    service = ModelService.from_artifact(make_artifact(), report=report)
    assert service.interval["based_on_months"] == 10 and service.interval["available"]


# --------------------------------------------------------------------------- #
# Metadata, warnings and limitations
# --------------------------------------------------------------------------- #
def test_model_info_reports_name_training_period_and_metrics() -> None:
    info = loaded().forecast(1)["model"]
    assert info["name"] == "baseline:rolling_3_month" and info["type"] == "baseline"
    assert info["trained_at_utc"] == "2026-11-12T14:07:49+00:00"
    assert info["training_period"] == {"from": "2025-01", "to": "2026-02", "months": 14}
    assert info["test_period"] == {"from": "2026-01", "to": "2026-12"}
    assert info["test_metrics"] == {"mae": 1.5, "rmse": 2.0, "wape": 0.3}
    assert info["selected_ml_candidate"] == "ridge_alpha_100_0"
    assert info["ml_beats_best_baseline"] is False


def test_ml_model_type_is_reported() -> None:
    service = ModelService.from_artifact(
        make_artifact("ml:ridge_alpha_100_0", estimator=FakeEstimator(lambda *_: 5.0), ml_beats_best_baseline=True)
    )
    info = service.forecast(1)["model"]
    assert info["type"] == "ml" and info["ml_beats_best_baseline"] is True


def test_optional_metadata_may_be_missing() -> None:
    artifact = make_artifact()
    artifact["metadata"] = {"trained_at_utc": "t", "data_period": {"from": "2025-01", "to": "2026-02", "months": 14}}
    info = ModelService.from_artifact(artifact).forecast(1)["model"]
    assert info["test_period"] is None and info["test_metrics"] is None


def test_stale_data_warning_boundaries() -> None:
    service = loaded()  # data ends 2026-02
    codes = lambda d: [w["code"] for w in service.forecast(1, as_of=d)["warnings"]]
    assert "DATA_STALE" not in codes(date(2026, 3, 1))
    assert "DATA_STALE" not in codes(date(2026, 5, 31))  # 3 months old
    assert "DATA_STALE" in codes(date(2026, 6, 1))       # 4 months old
    message = next(w["message"] for w in service.forecast(1, as_of=date(2026, 6, 1))["warnings"] if w["code"] == "DATA_STALE")
    assert "2026-02" in message and "retrain" in message


def test_no_warnings_for_fresh_data_with_interval() -> None:
    assert loaded().forecast(1, as_of=date(2026, 3, 10))["warnings"] == []


def test_limitations_cover_horizon_and_baseline_selection() -> None:
    one = " ".join(loaded().forecast(1)["limitations"])
    three = " ".join(loaded().forecast(3)["limitations"])
    assert "nhiều tháng" not in one and "nhiều tháng" in three
    assert "baseline rolling_3_month" in one
    assert "Manager" in one and "khoảng dự báo" in one.lower()


def test_ml_strategy_limitations_do_not_claim_baseline() -> None:
    service = ModelService.from_artifact(
        make_artifact("ml:x", estimator=FakeEstimator(lambda *_: 5.0), ml_beats_best_baseline=True)
    )
    assert "baseline" not in " ".join(service.forecast(1)["limitations"])


def test_baseline_without_ml_comparison_flag_has_generic_note() -> None:
    artifact = make_artifact()
    artifact["metadata"].pop("ml_beats_best_baseline")
    text = " ".join(ModelService.from_artifact(artifact).forecast(1)["limitations"])
    assert "quy tắc baseline" in text


def test_result_is_json_serialisable() -> None:
    json.dumps(loaded().forecast(3))


def test_generated_timestamp_is_utc_iso() -> None:
    assert loaded().forecast(1)["generated_at_utc"].endswith("+00:00")


# --------------------------------------------------------------------------- #
# Loading from disk
# --------------------------------------------------------------------------- #
def write_files(tmp_path, strategy="baseline:rolling_3_month", with_report=True, embedded=True):
    artifact = make_artifact(strategy)
    metadata = artifact["metadata"]
    if not embedded:
        artifact.pop("metadata")
    joblib.dump(artifact, tmp_path / "model.pkl")
    (tmp_path / "metadata.json").write_text(json.dumps(metadata))
    if with_report:
        (tmp_path / "report.json").write_text(json.dumps(make_report(strategy)))
    return tmp_path / "model.pkl", tmp_path / "metadata.json", tmp_path / "report.json"


def test_load_reads_artifact_metadata_and_report(tmp_path) -> None:
    service = ModelService.load(*write_files(tmp_path))
    assert service.loaded and service.interval["available"]


def test_load_missing_file(tmp_path) -> None:
    service = ModelService.load(tmp_path / "none.pkl")
    assert service.status == STATUS_MISSING and not service.loaded


def test_load_corrupt_pickle_does_not_raise(tmp_path) -> None:
    path = tmp_path / "bad.pkl"
    path.write_bytes(b"not a pickle")
    service = ModelService.load(path)
    assert service.status == STATUS_INVALID
    assert str(tmp_path) not in service.error


def test_load_empty_file(tmp_path) -> None:
    path = tmp_path / "empty.pkl"
    path.write_bytes(b"")
    assert ModelService.load(path).status == STATUS_INVALID


def test_load_wrong_object_type(tmp_path) -> None:
    path = tmp_path / "list.pkl"
    joblib.dump([1, 2, 3], path)
    assert ModelService.load(path).status == STATUS_INVALID


def test_load_without_report_still_serves_without_interval(tmp_path) -> None:
    model, meta, report = write_files(tmp_path, with_report=False)
    service = ModelService.load(model, meta, report)
    assert service.loaded and service.interval["available"] is False


def test_load_ignores_corrupt_report_json(tmp_path) -> None:
    model, meta, report = write_files(tmp_path)
    report.write_text("{not json")
    service = ModelService.load(model, meta, report)
    assert service.loaded and service.interval["available"] is False


@pytest.mark.parametrize("content", ["[1, 2]", "42", "null", ""])
def test_load_ignores_non_object_json(tmp_path, content) -> None:
    model, meta, report = write_files(tmp_path)
    report.write_text(content)
    assert ModelService.load(model, meta, report).loaded


def test_load_uses_metadata_file_when_not_embedded(tmp_path) -> None:
    model, meta, report = write_files(tmp_path, embedded=False)
    assert ModelService.load(model, meta, report).loaded
    meta.write_text("{broken")
    assert ModelService.load(model, meta, report).status == STATUS_INVALID


def test_load_with_paths_omitted(tmp_path) -> None:
    model, _, _ = write_files(tmp_path)
    assert ModelService.load(model).loaded


def test_real_artifact_if_present() -> None:
    from app.config import get_settings

    settings = get_settings()
    if not settings.model_path.exists():
        pytest.skip("trained artifact not present")
    service = ModelService.load(
        settings.model_path, settings.model_metadata_path, settings.model_training_report_path
    )
    assert service.loaded, service.error
    result = service.forecast(3)
    expected = predict_next_from_artifact(service.artifact)
    assert result["forecasts"][0]["predicted_enrollments"] == expected["predicted_enrollments"]
    assert service.interval["available"] is True
    assert all(r["predicted_enrollments"] >= 0 for r in result["forecasts"])
