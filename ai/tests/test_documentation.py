"""Handover documents must stay consistent with the code and the trained artifact."""

import json
import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute

import app.main as main_module
from app.config import Settings
from app.database import ADMISSION_COLUMNS
from app.security import MIN_API_KEY_LENGTH
from app.services.model_service import MAX_HORIZON
from app.services.recommendations import DEFAULT_THRESHOLDS
from training.baselines import BASELINE_STRATEGIES
from training.model_selection import FEATURE_COLUMNS, candidate_registry
from training.validation import VALID_SOURCES, VALID_STATUSES

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
HANDOVER_DOCS = ["API_CONTRACT.md", "MODEL_CARD.md", "DATA_DICTIONARY.md", "HANDOVER.md", "DEPLOYMENT.md"]


def read(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8") if name != "README.md" else (ROOT / name).read_text(encoding="utf-8")


def api_routes() -> list[str]:
    return sorted(
        route.path for route in main_module.app.routes
        if isinstance(route, APIRoute) and route.path.startswith("/api/v1")
    )


def metadata() -> dict:
    return json.loads((ROOT / "models" / "enrollment_metadata.json").read_text())


def report() -> dict:
    return json.loads((ROOT / "models" / "forecast_training_report.json").read_text())


# --- presence ------------------------------------------------------------------- #
@pytest.mark.parametrize("name", HANDOVER_DOCS + ["README.md"])
def test_handover_documents_exist_and_are_substantial(name) -> None:
    assert len(read(name)) > 1500, name


def test_readme_links_to_every_handover_document() -> None:
    readme = read("README.md")
    for name in ("API_CONTRACT.md", "MODEL_CARD.md", "DATA_DICTIONARY.md", "DEPLOYMENT.md", "HANDOVER.md"):
        assert f"docs/{name}" in readme, name


def test_relative_links_in_documents_resolve() -> None:
    for path in [ROOT / "README.md", *DOCS.glob("*.md")]:
        for target in re.findall(r"\]\(([^)#\s]+)\)", path.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            assert (path.parent / target).resolve().exists(), f"{path.name} -> {target}"


# --- API documentation vs routes ---------------------------------------------------- #
def test_every_route_is_documented_in_the_api_contract_and_readme() -> None:
    contract, readme = read("API_CONTRACT.md"), read("README.md")
    for path in api_routes():
        short = path.removeprefix("/api/v1")
        assert f"`GET {short}" in contract, f"API_CONTRACT missing {short}"
        assert f"`GET {path}" in readme, f"README missing {path}"


def test_every_route_is_listed_in_the_handover() -> None:
    handover = read("HANDOVER.md")
    for path in api_routes():
        assert path.removeprefix("/api/v1") in handover or path in handover, path


def test_api_contract_documents_error_codes_and_limits() -> None:
    contract = read("API_CONTRACT.md")
    for code in ("401", "422", "503", "500"):
        assert f"`{code}`" in contract
    assert "X-API-Key" in contract
    assert f"1..{MAX_HORIZON}" in contract and "1..120" in contract


def test_every_response_field_has_a_dictionary_entry() -> None:
    dictionary = read("DATA_DICTIONARY.md")
    schemas = main_module.app.openapi()["components"]["schemas"]
    generic = {"detail", "loc", "msg", "type", "input", "ctx", "url"}
    skip = {"HTTPValidationError", "ValidationError"}
    missing = []
    for name, schema in schemas.items():
        if name in skip or not name.startswith(("Forecast", "Overview", "Trend", "Source", "Level", "Recommendation", "Period", "Rule", "DataQuality", "Health", "Database")):
            continue
        for field in schema.get("properties", {}):
            if field not in generic and f"`{field}`" not in dictionary and f"{field}`" not in dictionary:
                missing.append(f"{name}.{field}")
    assert missing == []


# --- data dictionary vs code ------------------------------------------------------------ #
def test_data_dictionary_lists_every_input_column_and_value() -> None:
    dictionary = read("DATA_DICTIONARY.md")
    for column in ADMISSION_COLUMNS:
        assert f"`{column}`" in dictionary, column
    for value in VALID_SOURCES | VALID_STATUSES:
        assert f"`{value}`" in dictionary, value


def test_data_dictionary_lists_every_feature_and_quality_rule() -> None:
    dictionary = read("DATA_DICTIONARY.md")
    for feature in FEATURE_COLUMNS:
        assert f"`{feature}`" in dictionary, feature
    quality = json.loads((ROOT / "models" / "data_quality_report.json").read_text())
    assert len(quality["issue_counts"]) == 9
    assert "9 quy tắc" in dictionary


def test_data_dictionary_states_that_personal_columns_are_not_selected() -> None:
    assert "không bao giờ được chọn" in read("DATA_DICTIONARY.md")


# --- model card vs artifact ---------------------------------------------------------------- #
def test_model_card_numbers_match_the_artifact() -> None:
    card, meta, rep = read("MODEL_CARD.md"), metadata(), report()
    metrics = meta["production_metrics"]
    assert meta["production_strategy"] in card
    assert f"MAE {metrics['mae']:.4f}" in card and f"RMSE {metrics['rmse']:.4f}" in card
    assert f"WAPE {metrics['wape'] * 100:.1f}%" in card
    assert meta["data_period"]["from"] in card and meta["data_period"]["to"] in card
    assert f"({meta['data_period']['months']} tháng)" in card
    assert meta["data_fingerprint_sha256"][:12] in card
    assert meta["selected_ml_candidate"] in card
    runtime = meta["runtime"]
    assert runtime["scikit_learn"] in card and runtime["pandas"] in card and runtime["numpy"] in card


def test_model_card_evaluation_tables_match_the_report() -> None:
    card, rep = read("MODEL_CARD.md"), report()
    comparison = rep["test_comparison"]
    selected_name = rep["selected_ml_candidate"]
    ml_labels = {
        "ridge_alpha_10_0": "Ridge alpha 10",
        "poisson_alpha_1_0": "Poisson alpha 1",
    }
    rows = {ml_labels.get(selected_name, selected_name): comparison["selected_ml_candidate"]["metrics"]}
    labels = {"last_month": "Tháng trước", "drift": "Drift (ngoại suy xu hướng)",
              "rolling_3_month": "Trung bình 3 tháng",
              "rolling_6_month": "Trung bình 6 tháng", "wma_3_month": "WMA 3 tháng",
              "wma_6_month": "WMA 6 tháng", "seasonal_naive": "Cùng tháng năm trước"}
    for key, label in labels.items():
        rows[label] = comparison["baseline_results"][key]["metrics"]
    for label, m in rows.items():
        pattern = rf"\| (?:\*\*)?{re.escape(label)}(?:\*\*)? \| (?:\*\*)?{m['mae']:.4f}(?:\*\*)? \| (?:\*\*)?{m['rmse']:.4f}(?:\*\*)? \| (?:\*\*)?{m['wape']:.4f}(?:\*\*)? \|"
        assert re.search(pattern, card), label
    validation = rep["validation_results"][selected_name]["metrics"]
    assert f"{validation['mae']:.4f}" in card and f"{validation['rmse']:.4f}" in card


def test_model_card_split_and_candidate_counts_match() -> None:
    card, meta = read("MODEL_CARD.md"), metadata()
    split = meta["split"]
    assert f"{split['validation_period']['from']} – {split['validation_period']['to']}" in card
    assert f"{split['test_period']['from']} – {split['test_period']['to']}" in card
    assert f"{len(candidate_registry())} cấu hình" in card
    assert {"last_month", "rolling_3_month", "rolling_6_month", "seasonal_naive"} <= set(BASELINE_STRATEGIES)


def test_model_card_interval_example_matches_the_service() -> None:
    from app.services.model_service import ModelService
    from app.config import get_settings

    settings = get_settings()
    service = ModelService.load(settings.model_path, settings.model_metadata_path, settings.model_training_report_path)
    half = service.interval["half_width"]
    assert f"±{half:.2f}" in read("MODEL_CARD.md")


def test_model_card_states_the_decision_honestly() -> None:
    card = read("MODEL_CARD.md")
    assert "không phải bảo đảm thống kê" in card and "Hạn chế" in card
    if metadata()["ml_beats_best_baseline"]:
        assert "được chọn sử dụng" in card
    else:
        assert "không được dùng" in card


# --- configuration documentation ------------------------------------------------------------ #
def test_env_example_matches_settings_fields() -> None:
    env_names = set()
    for line in (ROOT / ".env.example").read_text().splitlines():
        match = re.match(r"#?\s*([A-Z][A-Z0-9_]+)=", line)
        if match:
            env_names.add(match.group(1))
    fields = {name.upper() for name in Settings.model_fields}
    assert env_names <= fields, sorted(env_names - fields)
    for required in ("DATABASE_URL", "AI_API_KEY"):
        assert required in env_names


def test_deployment_guide_documents_each_security_setting() -> None:
    deployment = read("DEPLOYMENT.md")
    for name in ("DATABASE_URL", "AI_API_KEY", "APP_ENV", "ENABLE_DOCS", "LOG_LEVEL", "X-API-Key"):
        assert name in deployment, name
    assert str(MIN_API_KEY_LENGTH) in deployment


def test_handover_names_the_backend_variables_and_keeps_the_key_secret() -> None:
    handover = read("HANDOVER.md")
    assert "AI_BASE_URL" in handover and "AI_API_KEY" in handover
    env_text = (ROOT / ".env").read_text() if (ROOT / ".env").exists() else ""
    for line in env_text.splitlines():
        if line.startswith("AI_API_KEY=") and len(line) > 20:
            secret = line.split("=", 1)[1].strip()
            for path in [ROOT / "README.md", *DOCS.glob("*.md"), ROOT / ".env.example"]:
                assert secret not in path.read_text(encoding="utf-8"), path.name


def test_documented_recommendation_thresholds_match_the_code() -> None:
    contract, t = read("API_CONTRACT.md"), DEFAULT_THRESHOLDS
    assert f">= {t.source_min_resolved} lead" in contract
    assert f"{int(t.source_min_lift * 100)} diem phan tram" in contract
    assert f"truoc >= {t.level_min_previous_leads}, gan day >= {t.level_min_recent_leads}" in contract
    assert f"tang >= {int(t.level_min_growth_rate * 100)}%" in contract
    assert f">= {int(t.forecast_min_relative_change * 100)}%" in contract
    assert f"max({int(t.forecast_min_absolute_change)}, MAE" in contract
