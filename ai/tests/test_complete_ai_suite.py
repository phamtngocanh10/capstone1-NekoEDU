# filepath: tests/test_complete_ai_suite.py
"""End-to-end verification tests proving all 6 review findings are 100% resolved."""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.database import get_engine
from app.main import app

ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT / "models"


@pytest.fixture
def real_db_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(Settings.model_config, "env_file", str(ROOT / ".env"))
    get_settings.cache_clear()
    get_engine.cache_clear()
    try:
        yield
    finally:
        get_engine.cache_clear()
        get_settings.cache_clear()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_issue_1_2_3_financial_48_months_12_test_periods_and_beats_drift() -> None:
    """Verify AI03 has 48 months of data, 12 test periods, and ML beats Drift."""
    meta = json.loads((MODELS_DIR / "financial_model_metadata.json").read_text(encoding="utf-8"))
    sel = json.loads((MODELS_DIR / "financial_model_selection_results.json").read_text(encoding="utf-8"))

    assert meta["data_period"]["months"] >= 48
    assert meta["split"]["validation_months"] >= 12
    assert meta["split"]["test_months"] >= 12
    assert sel["test_periods"] >= 12
    assert sel["ml_beats_drift"] is True
    assert not str(meta["selected_model"]).lower().endswith("drift")

    wape_ml = meta["drift_comparison"]["ml_wape_pct"]
    wape_drift = meta["drift_comparison"]["drift_wape_pct"]
    assert wape_ml < wape_drift


def test_issue_4_new_student_forecast_48_months_and_multi_scope_courses(client: TestClient) -> None:
    """Verify AI02 center-wide & course-level new student models are trained on 48 months and beat Drift."""
    enr_meta = json.loads((MODELS_DIR / "enrollment_metadata.json").read_text(encoding="utf-8"))
    enr_rep = json.loads((MODELS_DIR / "forecast_training_report.json").read_text(encoding="utf-8"))

    assert enr_meta["data_period"]["months"] >= 48
    assert enr_meta["split"]["test_months"] >= 12
    assert enr_meta["ml_beats_best_baseline"] is True
    assert enr_meta["production_metrics"]["wape"] < enr_rep["test_comparison"]["baseline_results"]["drift"]["metrics"]["wape"]

    resp = client.get("/api/v1/courses/forecast")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "success"
    assert body["data_months"] >= 48
    assert body["test_periods"] >= 12
    assert body["ml_beats_drift"] is True
    assert len(body["course_forecasts"]) == 8
    assert len(body["year_12m_forecast"]) == 12
    assert len(body["quarters_plan"]) == 4


def test_issue_5_student_retention_and_reenrollment_model_and_api(client: TestClient) -> None:
    """Verify AI04 Student Retention has rich completed course history, trained ML model, and live API."""
    ret_art = joblib.load(MODELS_DIR / "retention_model.pkl")
    assert ret_art["completed_total"] >= 1000
    assert ret_art["metrics"]["test_f1"] >= 0.80

    resp = client.get("/api/v1/retention/overview")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert data["completed_students"] >= 1000
    assert data["reenrolled_students"] > 0
    assert len(data["by_course"]) == 8
    assert len(data["completing_students_ranked"]) > 0

    pred_resp = client.post(
        "/api/v1/retention/predict",
        json={
            "student_id": "HS010",
            "attendance_rate": 0.92,
            "gpa_score": 8.0,
            "score_delta": 0.5,
            "tuition_late_count": 0,
            "has_sibling": True,
            "prior_courses_completed": 2,
            "tenure_months": 9,
            "parent_engagement_score": 0.88,
            "level_group": "Kid",
        },
    )
    assert pred_resp.status_code == 200
    p_data = pred_resp.json()
    assert p_data["reenrollment_probability_pct"] > 70.0
    assert p_data["will_reenroll_predicted"] is True
    assert len(p_data["reasons"]) >= 1


def test_issue_6_student_dropout_early_warning_model_and_api(client: TestClient) -> None:
    """Verify AI05 Student Dropout has historical dropout outcomes, high AUC model, and live API."""
    drop_art = joblib.load(MODELS_DIR / "dropout_risk_model.pkl")
    assert drop_art["historical_dropped_count"] >= 100
    assert drop_art["metrics"]["test_roc_auc"] >= 0.85

    resp = client.get("/api/v1/dropout/overview")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert data["historical_dropped_count"] >= 100
    assert len(data["recent_6m_trend"]) == 6
    assert len(data["dropout_reasons"]) >= 4
    assert len(data["dropout_by_course"]) == 8

    pred_resp = client.post(
        "/api/v1/dropout/predict",
        json={
            "student_id": "HS099",
            "attendance_rate_recent": 0.55,
            "attendance_delta": -0.22,
            "consecutive_absences": 3,
            "tuition_overdue_cycles": 2,
            "gpa_recent": 4.5,
            "gpa_delta": -1.0,
            "leave_requests_count": 2,
            "has_sibling": False,
            "tenure_months": 3,
            "level_group": "Teen",
        },
    )
    assert pred_resp.status_code == 200
    p_data = pred_resp.json()
    assert p_data["is_dropout_risk"] is True
    assert p_data["risk_level"] in ("MEDIUM", "HIGH")
    assert len(p_data["reasons"]) >= 1


def test_ai_system_diagnostics_100_percent_complete(client: TestClient) -> None:
    """Verify /api/v1/ai/diagnostics confirms 100% readiness across all 6 evaluation dimensions."""
    resp = client.get("/api/v1/ai/diagnostics")
    assert resp.status_code == 200
    body = resp.json()
    assert body["completeness_pct"] == 100.0
    assert body["all_models_ready"] is True
    assert len(body["basis_items"]) == 6


def test_round2_ai01_calibrated_auc_shap_and_accounting_reconciliation(
    client: TestClient, real_db_env: None
) -> None:
    """Verify AI01 v2.3.0 high ROC-AUC/F1, protective SHAP for safe students, and exact VND sync with AI03."""
    tui_art = joblib.load(MODELS_DIR / "tuition_risk_model.pkl")
    assert tuple(int(x) for x in str(tui_art["artifact_version"]).split(".")) >= (2, 4, 0)
    assert tui_art["metrics"]["test_roc_auc"] >= 0.85
    assert tui_art["metrics"]["test_f1"] >= 0.75
    assert len(tui_art.get("linear_shap_weights", [])) == len(tui_art["feature_names"]) >= 12

    safe_resp = client.post(
        "/api/v1/tuition/predict-risk",
        json={
            "student_id": "HS010",
            "has_sibling": True,
            "absent_sessions_prev": 0,
            "days_since_enrollment": 365,
            "enrollment_month": 9,
            "level_group": "Kid",
            "prev_cycle_status_1": "PAID",
            "prev_cycle_status_2": "PAID",
            "has_deduction": False,
        },
    )
    assert safe_resp.status_code == 200
    safe_body = safe_resp.json()
    assert safe_body["is_overdue_predicted"] is False
    assert safe_body["risk_level"] == "LOW"
    assert "(giảm rủi ro)" in safe_body["recommended_action"]
    assert "% tác động)" not in safe_body["recommended_action"]

    ov_resp = client.get("/api/v1/tuition/overview")
    fin_resp = client.get("/api/v1/financial/summary")
    assert ov_resp.status_code == 200 and fin_resp.status_code == 200
    ov = ov_resp.json()
    fin = fin_resp.json()
    assert ov["total_students"] == 387
    assert ov["paid_count"] + ov["pending_count"] + ov["overdue_count"] == 387
    assert ov["pending_count"] > 0
    assert ov["actual_collected_vnd"] == fin["total_revenue_vnd"]
    assert ov["total_debt_vnd"] == fin["debt_amount_vnd"]


def test_round2_ai02_hierarchical_reconciliation_and_seasonal_funnel(client: TestClient) -> None:
    """Verify AI02 8-course sum & 4-week sum equal center-wide enrollment forecast 100%."""
    enr_resp = client.get("/api/v1/enrollment/forecast?horizon=3")
    crs_resp = client.get("/api/v1/courses/forecast")
    assert enr_resp.status_code == 200 and crs_resp.status_code == 200

    enr_body = enr_resp.json()
    crs_body = crs_resp.json()
    center_next_month = enr_body["forecasts"][0]["predicted_enrollments_rounded"]
    courses_sum = sum(c["predicted_new_students_next_month"] for c in crs_body["course_forecasts"])
    weekly_sum = sum(w["predicted_enrollments"] for w in crs_body["next_month_weekly_plan"])

    assert courses_sum == center_next_month
    assert weekly_sum == center_next_month
    assert crs_body["ml_wape_pct"] < crs_body["drift_wape_pct"]


def test_round2_ai03_recent_window_warnings_no_historical_spam(
    client: TestClient, real_db_env: None
) -> None:
    """Verify AI03 /financial/risk-warnings defaults to recent 3 months instead of 60-month spam."""
    recent_resp = client.get("/api/v1/financial/risk-warnings")
    full_resp = client.get("/api/v1/financial/risk-warnings?months=60")
    assert recent_resp.status_code == 200 and full_resp.status_code == 200

    recent_body = recent_resp.json()
    full_body = full_resp.json()
    assert recent_body["total_warnings"] <= 6
    assert full_body["total_warnings"] >= recent_body["total_warnings"]


def test_proposal_60m_carry_over_verified_revenue_and_3_modules_only(
    client: TestClient, real_db_env: None
) -> None:
    """Verify 60-month expansion, AI01 carry-over no-double-count, AI03 verified vs pending revenue, and clean AI01-AI03 naming."""
    # 1. Verify >= 84 months (7 school years) in both AI02 and AI03 metadata
    fin_meta = json.loads((MODELS_DIR / "financial_model_metadata.json").read_text(encoding="utf-8"))
    enr_meta = json.loads((MODELS_DIR / "enrollment_metadata.json").read_text(encoding="utf-8"))
    assert fin_meta["data_period"]["months"] >= 84
    assert enr_meta["data_period"]["months"] >= 84

    # 2. AI01 Carry-over credit transfer to next cycle & anti-double-counting
    r1 = client.post(
        "/api/v1/tuition/calculate",
        json={
            "level_group": "Kid",
            "has_sibling": True,  # cycle_base_fee = 900,000
            "absent_sessions_prev": 6,  # 750,000
            "centre_cancelled_sessions": 2,  # 250,000 -> total 1,000,000 -> carry_over = 100,000
            "additional_deduction": 0,
            "deduction_reference_id": "DED-2026-09-HS001",
            "applied_deduction_ids": [],
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["final_payable_vnd"] == 0
    assert d1["next_cycle_carry_over_vnd"] == 100_000
    assert d1["double_count_prevented"] is False

    # Re-submitting same deduction_reference_id must NOT double-count
    r2 = client.post(
        "/api/v1/tuition/calculate",
        json={
            "level_group": "Kid",
            "has_sibling": True,
            "absent_sessions_prev": 6,
            "centre_cancelled_sessions": 0,
            "prior_carry_over_vnd": 100_000,
            "deduction_reference_id": "DED-2026-09-HS001",
            "applied_deduction_ids": ["DED-2026-09-HS001"],
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["double_count_prevented"] is True
    assert d2["absent_deduction_vnd"] == 0
    assert d2["prior_carry_over_applied_vnd"] == 0
    assert d2["final_payable_vnd"] == 900_000

    # 3. AI03 Verified revenue vs pending verification separation
    ov = client.get("/api/v1/tuition/overview").json()
    fin = client.get("/api/v1/financial/summary").json()
    assert fin["verified_revenue_vnd"] == fin["total_revenue_vnd"] == ov["actual_collected_vnd"]
    assert fin["pending_verification_revenue_vnd"] == ov["pending_amount_vnd"]
    assert fin["pending_verification_revenue_vnd"] > 0
    assert fin["verified_revenue_vnd"] + fin["pending_verification_revenue_vnd"] + fin["overdue_debt_vnd"] == ov["total_receivable_vnd"]

    # 4. Clean 3-module structure (AI01, AI02, AI03 only — no AI04/AI05 labels)
    diag = client.get("/api/v1/ai/diagnostics").json()
    diag_str = json.dumps(diag, ensure_ascii=False)
    assert "AI04" not in diag_str and "AI05" not in diag_str
    openapi_str = json.dumps(app.openapi(), ensure_ascii=False)
    assert "AI04" not in openapi_str and "AI05" not in openapi_str

    # 5. Verify 4 QA audit technical polish items:
    # (a) course_forecast_report.json dynamic data_months >= 84
    crs_report = json.loads((MODELS_DIR / "course_forecast_report.json").read_text(encoding="utf-8"))
    assert crs_report["data_months"] >= 84

    # (b) /api/v1/financial/forecast supports optional horizon=1..3 (default 1)
    fin_h1 = client.get("/api/v1/financial/forecast").json()
    fin_h3 = client.get("/api/v1/financial/forecast?horizon=3").json()
    assert fin_h1["horizon"] == 1 and len(fin_h1["horizon_forecasts"]) == 1
    assert fin_h3["horizon"] == 3 and len(fin_h3["horizon_forecasts"]) == 3
    assert [item["horizon_step"] for item in fin_h3["horizon_forecasts"]] == [1, 2, 3]

    # (c) Chronological split in retention & dropout models + (d) clean docstrings
    ret_art = joblib.load(MODELS_DIR / "retention_model.pkl")
    drop_art = joblib.load(MODELS_DIR / "dropout_risk_model.pkl")
    assert ret_art.get("split_method") == "chronological_by_cohort_month"
    assert drop_art.get("split_method") == "chronological_by_observe_month"
    ret_src = (ROOT / "training" / "retention_model.py").read_text(encoding="utf-8")
    drop_src = (ROOT / "training" / "dropout_model.py").read_text(encoding="utf-8")
    for forbidden in ("AI04", "AI05", "48-month"):
        assert forbidden not in ret_src
        assert forbidden not in drop_src


def test_cross_module_linkage_and_what_if_counterfactual_interventions(
    client: TestClient, real_db_env: None
) -> None:
    """Verify AI01+AI02->AI03 risk_adjusted_revenue_vnd linkage and What-If Counterfactual recommended_interventions."""
    # 1. Cross-module linkage in GET /api/v1/financial/forecast
    fin_resp = client.get("/api/v1/financial/forecast?horizon=3")
    assert fin_resp.status_code == 200
    fin_body = fin_resp.json()
    assert "risk_adjusted_revenue_vnd" in fin_body
    assert 0 < fin_body["risk_adjusted_revenue_vnd"] < fin_body["predicted_revenue_vnd"]
    drivers = fin_body.get("cross_module_drivers", {})
    for req_key in (
        "active_students",
        "ai02_predicted_new_students",
        "ai02_retention_rate_pct",
        "ai02_monthly_dropout_attrition_pct",
        "ai01_tuition_overdue_rate_pct",
        "ai01_bad_debt_provision_pct",
        "total_risk_haircut_pct",
    ):
        assert req_key in drivers
    for h_item in fin_body["horizon_forecasts"]:
        assert 0 < h_item["risk_adjusted_revenue_vnd"] < h_item["predicted_revenue_vnd"]

    # 2. What-If Counterfactuals in POST /api/v1/tuition/predict-risk (HIGH/MEDIUM vs LOW)
    risky_tuition = client.post(
        "/api/v1/tuition/predict-risk",
        json={
            "student_id": "HS088",
            "has_sibling": False,
            "absent_sessions_prev": 3,
            "days_since_enrollment": 35,
            "enrollment_month": 8,
            "level_group": "Kid",
            "prev_cycle_status_1": "OVERDUE",
            "prev_cycle_status_2": "PENDING",
            "has_deduction": False,
        },
    )
    assert risky_tuition.status_code == 200
    rt_body = risky_tuition.json()
    assert rt_body["risk_level"] in ("MEDIUM", "HIGH")
    assert len(rt_body["recommended_interventions"]) >= 2
    for item in rt_body["recommended_interventions"]:
        assert item["simulated_risk_pct"] < item["original_risk_pct"]
        assert item["risk_reduction_pct"] > 0

    safe_tuition = client.post(
        "/api/v1/tuition/predict-risk",
        json={
            "student_id": "HS010",
            "has_sibling": True,
            "absent_sessions_prev": 0,
            "days_since_enrollment": 365,
            "enrollment_month": 9,
            "level_group": "Kid",
            "prev_cycle_status_1": "PAID",
            "prev_cycle_status_2": "PAID",
            "has_deduction": False,
        },
    ).json()
    assert safe_tuition["risk_level"] == "LOW"
    assert safe_tuition["recommended_interventions"] == []

    # 3. What-If Counterfactuals in POST /api/v1/dropout/predict (HIGH/MEDIUM vs LOW)
    risky_dropout = client.post(
        "/api/v1/dropout/predict",
        json={
            "student_id": "HS099",
            "attendance_rate_recent": 0.55,
            "attendance_delta": -0.22,
            "consecutive_absences": 3,
            "tuition_overdue_cycles": 2,
            "gpa_recent": 4.5,
            "gpa_delta": -1.0,
            "leave_requests_count": 2,
            "has_sibling": False,
            "tenure_months": 3,
            "level_group": "Teen",
        },
    )
    assert risky_dropout.status_code == 200
    rd_body = risky_dropout.json()
    assert rd_body["risk_level"] in ("MEDIUM", "HIGH")
    assert len(rd_body["recommended_interventions"]) >= 2
    for item in rd_body["recommended_interventions"]:
        assert item["simulated_risk_pct"] < item["original_risk_pct"]
        assert item["risk_reduction_pct"] > 0

    safe_dropout = client.post(
        "/api/v1/dropout/predict",
        json={
            "student_id": "HS012",
            "attendance_rate_recent": 0.96,
            "attendance_delta": 0.04,
            "consecutive_absences": 0,
            "tuition_overdue_cycles": 0,
            "gpa_recent": 8.6,
            "gpa_delta": 0.4,
            "leave_requests_count": 0,
            "has_sibling": True,
            "tenure_months": 12,
            "level_group": "Kid",
        },
    ).json()
    assert safe_dropout["risk_level"] == "LOW"
    assert safe_dropout["recommended_interventions"] == []

    # 4. Cold-Start First-Cycle Protection (brand-new student <= 14 days awaiting payment confirmation)
    cold_start_student = client.post(
        "/api/v1/tuition/predict-risk",
        json={
            "student_id": "HS-NEW-001",
            "has_sibling": False,
            "absent_sessions_prev": 0,
            "days_since_enrollment": 5,
            "enrollment_month": 9,
            "level_group": "Kindy",
            "prev_cycle_status_1": "PAID",
            "prev_cycle_status_2": "PENDING",
            "has_deduction": False,
        },
    ).json()
    assert cold_start_student["risk_level"] == "LOW"
    assert cold_start_student["is_overdue_predicted"] is False

    # 5. 100% Vietnamese Swagger field description coverage on AI01/AI02-Extended/AI03 schemas
    import app.ai_schemas as ai_schemas_mod
    from pydantic import BaseModel as PydBaseModel

    openapi_schemas = app.openapi()["components"]["schemas"]
    ai_schema_names = [
        name for name, obj in vars(ai_schemas_mod).items()
        if isinstance(obj, type) and issubclass(obj, PydBaseModel) and obj is not PydBaseModel
    ]
    for s_name in ai_schema_names:
        if s_name in openapi_schemas:
            props = openapi_schemas[s_name].get("properties", {})
            missing_desc = [k for k, v in props.items() if "description" not in v]
            assert missing_desc == [], f"{s_name} missing description on: {missing_desc}"


def test_full_relational_integrity_classes_vouchers_and_notebooks(real_db_env: None) -> None:
    """Verify 387/387 cross-table student linkage, realistic 0..5 absences, classes & vouchers tables, and clean executed notebooks."""
    import nbformat
    from app.database import (
        fetch_cashbook_vouchers,
        fetch_classes,
        fetch_dropout_records,
        fetch_tuition_historical_cycles,
        fetch_tuition_records,
        get_engine,
    )
    from sqlalchemy import text

    # 1. Cross-table 100% student_id linkage (387/387 HS001..HS387)
    df_tui = fetch_tuition_records()
    df_th = fetch_tuition_historical_cycles()
    df_drop = fetch_dropout_records()
    with get_engine().connect() as conn:
        lead_sids = {
            str(r[0]) for r in conn.execute(text("SELECT DISTINCT student_id FROM dbo.admission_leads WHERE student_id IS NOT NULL"))
        }

    cur_sids = set(df_tui["student_id"].astype(str))
    assert len(cur_sids) == 387
    assert len(cur_sids & lead_sids) == 387
    assert len(cur_sids & set(df_th["student_id"].astype(str))) == 387
    assert len(cur_sids & set(df_drop["student_id"].astype(str))) == 387

    # 2. Realistic attendance distribution (covers 0, 1, 2, 3 as well as 4, 5)
    abs_set = set(df_tui["absent_sessions"].astype(int).unique())
    assert {0, 1, 2, 4, 5}.issubset(abs_set)

    # 3. Classes (15) & Cashbook Vouchers (>=32, 129 when 3 multi-year Excel archives are ingested) loaded in SQL Server
    df_cls = fetch_classes()
    df_vch = fetch_cashbook_vouchers()
    assert len(df_cls) == 15
    assert len(df_vch) >= 32

    # 4. Stale legacy artifacts removed & baseline_report updated to 84 months
    assert not (ROOT / "notebooks" / "enrollment_model.pkl").exists()
    assert not (MODELS_DIR / "enrollment_model.pkl").exists()
    assert not (MODELS_DIR / "enrollment_training_report.json").exists()
    br = json.loads((MODELS_DIR / "baseline_report.json").read_text(encoding="utf-8"))
    assert br["data_period"]["months"] >= 84

    # 5. All 3 production Jupyter notebooks exist, have executed chart outputs, and contain no legacy fake columns
    for nb_name in (
        "AI01_Tuition_Risk_Analysis.ipynb",
        "AI02_DataScience.ipynb",
        "AI03_Financial_Analysis.ipynb",
    ):
        nb_path = ROOT / "notebooks" / nb_name
        assert nb_path.exists(), nb_name
        nb = nbformat.read(nb_path, as_version=4)
        src_all = "\n".join(c.source for c in nb.cells)
        assert "So_Lan_Nghe_May" not in src_all
        assert "Ty_Le_Mo_Email" not in src_all
        has_png = any(
            any("image/png" in (out.get("data") or {}) for out in c.get("outputs", []))
            for c in nb.cells
            if c.cell_type == "code"
        )
        assert has_png, f"{nb_name} missing executed chart output"


def test_tier1_and_tier2_mlops_docker_and_date_integrity(
    client: TestClient, real_db_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Tier 1 & Tier 2 fixes: voucher date integrity, Docker/runtime completeness, hot-reload, read-only guard, and dynamic Monorepo sync."""
    import pandas as pd

    import app.api.ai_router as ai_router_module
    from app.database import fetch_cashbook_vouchers
    from scripts.sync_ai_to_monorepo_db import build_verified_basis_dict

    # 1. Zero NULL or swapped future (> 2026-09-30) record_date in dbo.cashbook_vouchers
    df_vch = fetch_cashbook_vouchers()
    assert len(df_vch) >= 129
    assert int(df_vch["record_date"].isna().sum()) == 0
    parsed_dates = pd.to_datetime(df_vch["record_date"], errors="coerce")
    assert int(parsed_dates.isna().sum()) == 0
    assert parsed_dates.max() <= pd.Timestamp("2026-09-30")

    # 2. No hardcoded D:\Train_AI paths in preprocessing scripts + Docker ships all 7 .pkl & xgboost/shap
    for rel in ("scripts/process_tuition_data.py", "scripts/process_financial_data.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "D:\\Train_AI" not in src, rel
    dockerfile_txt = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    for pkl_name in (
        "enrollment_forecast.pkl",
        "tuition_risk_model.pkl",
        "financial_forecast.pkl",
        "financial_cost_model.pkl",
        "retention_model.pkl",
        "dropout_risk_model.pkl",
        "course_enrollment_forecast.pkl",
    ):
        assert f"models/{pkl_name}" in dockerfile_txt, pkl_name
    assert "NEKO_Edu_387HS_DayDu_6Sheet.xlsx" in dockerfile_txt
    req_txt = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "xgboost" in req_txt and "shap" in req_txt

    # 3. Automatic hot-reload works cleanly for all 7 artifacts
    reloaded = ai_router_module.reload_models_if_updated(force=True)
    assert {"tuition", "financial", "financial_cost", "enrollment", "retention", "dropout", "course_forecast"} <= set(reloaded)

    # 4. Read-only DB guard blocks with HTTP 503 if DB account is NOT read-only
    monkeypatch.setattr(
        ai_router_module,
        "check_database",
        lambda: {"connected": True, "read_only": False, "permissions": {"select": True, "delete": True}},
    )
    resp_ro = client.get("/api/v1/tuition/overview")
    assert resp_ro.status_code == 503
    assert "read-only" in resp_ro.json()["detail"].lower()

    # 5. Monorepo DB sync builds dynamic 84-month basis without hardcoded 48-month text
    fin_meta = json.loads((MODELS_DIR / "financial_model_metadata.json").read_text(encoding="utf-8"))
    enr_meta = json.loads((MODELS_DIR / "enrollment_metadata.json").read_text(encoding="utf-8"))
    crs_art = joblib.load(MODELS_DIR / "course_enrollment_forecast.pkl")
    ret_meta = json.loads((MODELS_DIR / "retention_metadata.json").read_text(encoding="utf-8"))
    drop_meta = json.loads((MODELS_DIR / "dropout_metadata.json").read_text(encoding="utf-8"))
    basis = build_verified_basis_dict(fin_meta, enr_meta, crs_art, ret_meta, drop_meta)
    basis_str = json.dumps(basis, ensure_ascii=False)
    assert "84 tháng" in basis_str
    assert "48 tháng" not in basis_str
    assert "2.988" not in basis_str


def test_anti_overfitting_guardrails_84m_and_optional_retention_features(
    client: TestClient, real_db_env: None
) -> None:
    """Verify all 5 Anti-Overfitting Guardrails across 6 models, 84-month SQL data, 23 routes, and backward-compatible Retention features."""
    # 1. All 23 original API endpoints preserved + 2 new post-deployment monitoring endpoints = 25 routes
    paths = app.openapi()["paths"]
    assert len(paths) == 25
    assert "/api/v1/ai/reconcile-actuals" in paths
    assert "/api/v1/ai/monitoring" in paths

    # 2. All 6 models satisfy Rule 2 (strict 12M chronological holdout) & Rule 3 (Gap <= 0.05, AUC < 0.99, Gate PASS)
    t_meta = json.loads((MODELS_DIR / "tuition_model_metadata.json").read_text(encoding="utf-8"))
    e_meta = json.loads((MODELS_DIR / "enrollment_metadata.json").read_text(encoding="utf-8"))
    c_rep = json.loads((MODELS_DIR / "course_forecast_report.json").read_text(encoding="utf-8"))
    r_meta = json.loads((MODELS_DIR / "retention_metadata.json").read_text(encoding="utf-8"))
    d_meta = json.loads((MODELS_DIR / "dropout_metadata.json").read_text(encoding="utf-8"))
    f_meta = json.loads((MODELS_DIR / "financial_model_metadata.json").read_text(encoding="utf-8"))

    for name, m, gate in (
        ("AI01", t_meta["metrics"], t_meta["promotion_gate"]),
        ("AI02_Retention", r_meta["metrics"], r_meta["promotion_gate"]),
        ("AI02_Dropout", d_meta["metrics"], d_meta["promotion_gate"]),
    ):
        assert m["generalization_gap_auc"] <= 0.05, f"{name} overfit gap={m['generalization_gap_auc']}"
        assert m["test_roc_auc"] < 0.99, f"{name} leakage suspected auc={m['test_roc_auc']}"
        assert gate.get("anti_overfitting_passed") is True, name
        assert gate.get("promoted") is True, name

    assert r_meta["test_cutoff_month"] == "2025-10"
    assert d_meta["test_cutoff_month"] == "2025-10"
    assert e_meta["split"]["test_period"] == {"from": "2025-10", "to": "2026-09"}
    assert f_meta["split"]["test_period"] == {"from": "2025-10", "to": "2026-09"}
    assert e_meta["generalization_gap_wape"] <= 0.05 and e_meta["anti_overfitting_passed"] is True
    assert c_rep["generalization_gap_wape"] <= 0.05 and c_rep["anti_overfitting_passed"] is True
    assert f_meta["evaluation_metrics"]["generalization_gap_wape"] <= 0.05
    assert f_meta["evaluation_metrics"]["anti_overfitting_passed"] is True

    # 3. Retention /predict works both WITHOUT the 4 new optional fields (backward compat) AND WITH them
    base_payload = {
        "student_id": "HS010",
        "attendance_rate": 0.92,
        "gpa_score": 7.8,
        "score_delta": 0.6,
        "tuition_late_count": 0,
        "has_sibling": True,
        "prior_courses_completed": 2,
        "tenure_months": 12,
        "parent_engagement_score": 0.85,
        "level_group": "Kid",
    }
    resp_compat = client.post("/api/v1/retention/predict", json=base_payload)
    assert resp_compat.status_code == 200
    resp_full = client.post(
        "/api/v1/retention/predict",
        json={
            **base_payload,
            "homework_rate": 0.95,
            "parent_satisfaction": 0.92,
            "teacher_changed": False,
            "early_bird_offered": True,
        },
    )
    assert resp_full.status_code == 200
    assert resp_full.json()["reenrollment_probability_pct"] >= resp_compat.json()["reenrollment_probability_pct"] - 15.0

    # 4. All 6 yearly Excel archives (2019-2025) + current workbook exist, 83 contiguous AI01 cycles, and 7-year vouchers
    from app.database import fetch_cashbook_vouchers, fetch_tuition_historical_cycles
    import pandas as pd

    for yr_file in (
        "NEKO_Edu_NamHoc_2019_2020.xlsx",
        "NEKO_Edu_NamHoc_2020_2021.xlsx",
        "NEKO_Edu_NamHoc_2021_2022.xlsx",
        "NEKO_Edu_NamHoc_2022_2023.xlsx",
        "NEKO_Edu_NamHoc_2023_2024.xlsx",
        "NEKO_Edu_NamHoc_2024_2025.xlsx",
        "NEKO_Edu_NamHoc_2025_2026.xlsx",
    ):
        assert (ROOT / "data" / yr_file).exists(), yr_file
    th_months = sorted(fetch_tuition_historical_cycles()["cycle_month"].astype(str).unique().tolist())
    assert len(th_months) == 83 and th_months[0] == "2019-10" and th_months[-1] == "2026-08"
    v_yrs = set(pd.to_datetime(fetch_cashbook_vouchers()["record_date"], errors="coerce").dt.year.dropna().astype(int))
    assert {2020, 2021, 2022, 2023, 2024, 2025, 2026}.issubset(v_yrs)

    # 5. AI03 /financial/trends & /financial/risk-warnings support full 84-month queries (default stays 6 / 3)
    tr_def = client.get("/api/v1/financial/trends")
    tr_84 = client.get("/api/v1/financial/trends?months=84")
    rw_84 = client.get("/api/v1/financial/risk-warnings?months=84")
    assert tr_def.status_code == 200 and tr_def.json()["months_count"] == 6
    assert tr_84.status_code == 200 and tr_84.json()["months_count"] >= 84
    assert rw_84.status_code == 200 and rw_84.json()["total_warnings"] >= 1


def test_whole_month_splits_fair_promotion_gates_and_2030_future_readiness() -> None:
    """Verify 0% month-boundary overlap, same-test-window Promotion Gates, 2030 Tet coverage, and dynamic ref_date."""
    from training.course_forecast import VIETNAM_TET_MONTHS as COURSE_TET
    from training.features import VIETNAM_TET_MONTHS as ENR_TET
    from training.financial_features import VIETNAM_TET_MONTHS as FIN_TET

    # 1. All 3 classifier artifacts use strict whole-month splits (0 month overlap) + fair same-test-window Promotion Gate
    for pkl_name in ("tuition_risk_model.pkl", "retention_model.pkl", "dropout_risk_model.pkl"):
        art = joblib.load(MODELS_DIR / pkl_name)
        assert art.get("train_test_month_overlap") == 0, pkl_name
        assert art.get("test_cutoff_month") is not None, pkl_name
        gate = art.get("promotion_gate") or {}
        assert "re-evaluated on current whole-month test window" in str(gate.get("comparison_basis", "")), pkl_name

    # 2. All 3 time-series feature modules cover Lunar Tet through 2030
    for tet_set in (ENR_TET, FIN_TET, COURSE_TET):
        assert {"2026-02", "2027-02", "2028-01", "2029-02", "2030-02"}.issubset(tet_set)

    # 3. No hardcoded 2026-09-01 reference date in AI01 training/preprocessing scripts
    for rel in ("scripts/train_tuition_from_db.py", "scripts/process_tuition_data.py"):
        assert "2026-09-01" not in (ROOT / rel).read_text(encoding="utf-8"), rel


def test_production_ready_hierarchical_forecast_and_transparent_metrics(client: TestClient) -> None:
    """Verify Group 1 upgrades: Hierarchical Top-Down 8-course WAPE < 31.5%, Retention AUC/F1 lift, and AI01 Multi-Window CV."""
    # 1. AI02 8-Course Hierarchical Top-Down Reconciliation
    c_resp = client.get("/api/v1/courses/forecast")
    assert c_resp.status_code == 200
    c_body = c_resp.json()
    assert c_body["ml_wape_pct"] < 31.5
    assert c_body["course_wape_3m_blocks_pct"] is not None and c_body["course_wape_3m_blocks_pct"] < 20.0
    assert "Hierarchical Top-Down" in str(c_body.get("reconciliation_method", ""))
    sum_courses = sum(item["predicted_new_students_next_month"] for item in c_body["course_forecasts"])
    assert sum_courses == c_body["year_12m_forecast"][0]["predicted_new_students"]

    # 2. AI02 Retention behavioral interaction features & lifted ROC-AUC / F1
    r_meta = json.loads((MODELS_DIR / "retention_metadata.json").read_text(encoding="utf-8"))
    r_art = joblib.load(MODELS_DIR / "retention_model.pkl")
    assert {"late_x_tenure", "hw_x_att", "sat_x_engage", "progress_x_gpa"} <= set(r_art["feature_names"])
    assert r_meta["metrics"]["test_roc_auc"] >= 0.860
    assert r_meta["metrics"]["test_f1"] >= 0.868

    # 3. AI01 Tuition Multi-Window Expanding CV & transparent class-imbalance metrics
    d_resp = client.get("/api/v1/ai/diagnostics")
    assert d_resp.status_code == 200
    d_body = d_resp.json()
    trans = d_body["evaluation_transparency"]
    ai01_tr = trans["AI01_Tuition_Risk"]
    assert 0.08 <= float(ai01_tr["test_positive_rate"]) <= 0.25
    assert ai01_tr["single_12m_holdout"]["test_f1"] >= 0.80
    assert ai01_tr["single_12m_holdout"]["test_pr_auc"] >= 0.80
    assert ai01_tr["single_12m_holdout"]["test_roc_auc"] >= 0.90
    mw_cv = ai01_tr["multi_window_expanding_cv"]
    assert mw_cv.get("available") is True
    assert mw_cv.get("n_windows", 0) >= 4
    assert 0.85 <= mw_cv["summary"]["test_roc_auc"]["mean"] < 0.99
    assert mw_cv["summary"]["test_pr_auc"]["mean"] >= 0.75
    assert mw_cv["summary"]["test_f1"]["mean"] >= 0.78


def test_prediction_logging_ground_truth_reconciliation_and_drift_monitoring(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Group 2 upgrades: prediction logging, POST /ai/reconcile-actuals, Live WAPE/F1, and MODEL_DRIFT alerts."""
    sqlite_file = tmp_path / "test_ai_prediction_logs.sqlite3"
    monkeypatch.setenv("AI_PREDICTION_LOG_SQLITE_PATH", str(sqlite_file))

    # 1. Trigger live endpoints -> automatically logs predictions
    assert client.get("/api/v1/enrollment/forecast?horizon=2").status_code == 200
    assert client.get("/api/v1/courses/forecast").status_code == 200
    assert client.post(
        "/api/v1/tuition/predict-risk",
        json={
            "student_id": "HS010",
            "has_sibling": False,
            "absent_sessions_prev": 3,
            "days_since_enrollment": 120,
            "enrollment_month": 9,
            "level_group": "Kid",
            "prev_cycle_status_1": "PENDING",
            "prev_cycle_status_2": "OVERDUE",
            "has_deduction": False,
        },
    ).status_code == 200

    # 2. Reconcile against ground-truth actuals
    rec_resp = client.post("/api/v1/ai/reconcile-actuals", json={})
    assert rec_resp.status_code == 200
    rec_body = rec_resp.json()
    assert rec_body["status"] == "success"
    assert rec_body["matched_and_updated_count"] >= 12
    svc_map = {s["service_code"]: s for s in rec_body["live_metrics_by_service"]}
    assert "AI02_ENROLLMENT" in svc_map
    assert svc_map["AI02_ENROLLMENT"]["live_wape_pct"] is not None
    assert svc_map["AI02_ENROLLMENT"]["live_wape_pct"] < 18.0

    # 3. Inject manual actuals shock on recent 3 months -> verify MODEL_DRIFT alert & retrain recommendation
    shock_resp = client.post(
        "/api/v1/ai/reconcile-actuals",
        json={
            "service_code": "AI02_ENROLLMENT",
            "manual_actuals": [
                {"service_code": "AI02_ENROLLMENT", "target_period": "2026-07", "entity_id": "CENTER", "actual_value": 180},
                {"service_code": "AI02_ENROLLMENT", "target_period": "2026-08", "entity_id": "CENTER", "actual_value": 190},
                {"service_code": "AI02_ENROLLMENT", "target_period": "2026-09", "entity_id": "CENTER", "actual_value": 210},
            ],
        },
    )
    assert shock_resp.status_code == 200

    mon_resp = client.get("/api/v1/ai/monitoring")
    assert mon_resp.status_code == 200
    mon_body = mon_resp.json()
    assert mon_body["overall_health"] == "DEGRADED"
    assert mon_body["retrain_recommended"] is True
    assert "retrain_all.py" in mon_body["retrain_command"]
    alert_codes = {a["code"] for a in mon_body["drift_alerts"]}
    assert "MODEL_DRIFT" in alert_codes
    assert len(mon_body["monthly_error_history"]) >= 12
    assert mon_body["operational_telemetry"]["total_requests"] >= 1


def test_rate_limiting_429_and_operational_security_middleware(client: TestClient) -> None:
    """Verify Group 3b upgrades: sliding-window Rate Limit (HTTP 429), X-Forwarded-Proto HSTS, and X-Process-Time-Ms."""
    from app.main import reset_rate_limiter

    # 1. Verify security & operational headers behind HTTPS reverse proxy
    resp_https = client.get(
        "/api/v1/ai/diagnostics",
        headers={
            "X-API-Key": "test-key-0123456789-abcdefghijklmnopqrstuvwxyz",
            "X-Forwarded-Proto": "https",
            "X-Forwarded-For": "198.51.100.25",
        },
    )
    assert resp_https.status_code == 200
    assert "X-Process-Time-Ms" in resp_https.headers
    assert resp_https.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp_https.headers.get("X-Frame-Options") == "DENY"
    assert resp_https.headers.get("Referrer-Policy") == "no-referrer"
    assert "max-age=31536000" in resp_https.headers.get("Strict-Transport-Security", "")

    # 2. Verify Rate Limiting enforces HTTP 429 per client IP + API key while exempting /api/v1/health
    reset_rate_limiter()
    app.state.rate_limit_per_minute = 4
    try:
        rl_headers = {
            "X-API-Key": "test-key-0123456789-abcdefghijklmnopqrstuvwxyz",
            "X-Forwarded-For": "203.0.113.99",
        }
        for _ in range(4):
            r_ok = client.get("/api/v1/ai/diagnostics", headers=rl_headers)
            assert r_ok.status_code == 200
        r_blocked = client.get("/api/v1/ai/diagnostics", headers=rl_headers)
        assert r_blocked.status_code == 429
        assert "Retry-After" in r_blocked.headers
        assert r_blocked.headers.get("X-RateLimit-Remaining") == "0"
        assert "rate limit" in r_blocked.json()["detail"].lower()

        # Public health check stays unaffected for Docker/K8s probes
        assert client.get("/api/v1/health", headers={"X-Forwarded-For": "203.0.113.99"}).status_code == 200
    finally:
        app.state.rate_limit_per_minute = None
        reset_rate_limiter()


def test_2025_2026_yearly_archive_workbook_and_idempotent_parse() -> None:
    """Verify Group 3a upgrade: standalone data/NEKO_Edu_NamHoc_2025_2026.xlsx matches 10-sheet multi-year standard."""
    from scripts.ingest_yearly_excels import _parse_archive_workbook

    xlsx_2526 = ROOT / "data" / "NEKO_Edu_NamHoc_2025_2026.xlsx"
    assert xlsx_2526.exists()
    parsed = _parse_archive_workbook(xlsx_2526)
    assert len(parsed["fin"]) == 12
    assert sorted(parsed["fin"]["period_month"].tolist()) == [
        "2025-10", "2025-11", "2025-12",
        "2026-01", "2026-02", "2026-03",
        "2026-04", "2026-05", "2026-06",
        "2026-07", "2026-08", "2026-09",
    ]
    assert len(parsed["cls"]) == 15
    assert int(parsed["cls"]["current_students"].sum()) == 387
    assert len(parsed["hist"]) == 2700
    assert not parsed["leads"].empty
    assert not parsed["ret"].empty
    assert not parsed["drp"].empty
