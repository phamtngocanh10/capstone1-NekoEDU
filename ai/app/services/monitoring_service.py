# filepath: app/services/monitoring_service.py
"""Post-Deployment Prediction Logging, Ground-Truth Reconciliation & Model Drift Monitoring Service.

Supports dual persistence:
1. SQL Server `dbo.ai_prediction_logs` (primary production audit store when connected).
2. Local SQLite mirror (`models/ai_prediction_logs.sqlite3`, auto-falling back to OS temp dir on
   read-only container filesystems or offline test environments).
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import text

from app.config import PROJECT_ROOT, get_settings

logger = logging.getLogger(__name__)
_LOG_LOCK = threading.Lock()
_TELEMETRY_LOCK = threading.Lock()
_TELEMETRY_STATE: dict[str, Any] = {
    "total_requests": 0,
    "status_2xx_count": 0,
    "error_4xx_count": 0,
    "error_5xx_count": 0,
    "rate_limited_429_count": 0,
    "total_latency_ms": 0.0,
    "max_latency_ms": 0.0,
}


def record_request_telemetry(status_code: int, latency_ms: float) -> None:
    """Thread-safe HTTP request latency & error-rate counter for operational monitoring."""
    with _TELEMETRY_LOCK:
        _TELEMETRY_STATE["total_requests"] += 1
        _TELEMETRY_STATE["total_latency_ms"] += float(latency_ms)
        if float(latency_ms) > _TELEMETRY_STATE["max_latency_ms"]:
            _TELEMETRY_STATE["max_latency_ms"] = float(latency_ms)
        if 200 <= status_code < 300:
            _TELEMETRY_STATE["status_2xx_count"] += 1
        elif 400 <= status_code < 500:
            _TELEMETRY_STATE["error_4xx_count"] += 1
            if status_code == 429:
                _TELEMETRY_STATE["rate_limited_429_count"] += 1
        elif status_code >= 500:
            _TELEMETRY_STATE["error_5xx_count"] += 1


def get_operational_telemetry() -> dict[str, Any]:
    """Return current operational request telemetry snapshot."""
    with _TELEMETRY_LOCK:
        tot = max(1, int(_TELEMETRY_STATE["total_requests"]))
        raw_tot = int(_TELEMETRY_STATE["total_requests"])
        e4 = int(_TELEMETRY_STATE["error_4xx_count"])
        e5 = int(_TELEMETRY_STATE["error_5xx_count"])
        return {
            "total_requests": raw_tot,
            "status_2xx_count": int(_TELEMETRY_STATE["status_2xx_count"]),
            "error_4xx_count": e4,
            "error_5xx_count": e5,
            "rate_limited_429_count": int(_TELEMETRY_STATE["rate_limited_429_count"]),
            "error_4xx_rate_pct": round((e4 / tot) * 100.0, 2) if raw_tot > 0 else 0.0,
            "error_5xx_rate_pct": round((e5 / tot) * 100.0, 2) if raw_tot > 0 else 0.0,
            "avg_latency_ms": round(float(_TELEMETRY_STATE["total_latency_ms"]) / tot, 2) if raw_tot > 0 else 0.0,
            "max_latency_ms": round(float(_TELEMETRY_STATE["max_latency_ms"]), 2),
        }

BENCHMARK_THRESHOLDS: dict[str, dict[str, float]] = {
    "AI01_TUITION": {"min_f1": 0.78, "min_precision": 0.72},
    "AI02_ENROLLMENT": {"max_wape_pct": 18.0},
    "AI02_COURSES": {"max_wape_pct": 38.0},
    "AI02_RETENTION": {"min_f1": 0.78, "min_precision": 0.80},
    "AI02_DROPOUT": {"min_f1": 0.70, "min_precision": 0.72},
    "AI03_FINANCIAL": {"max_wape_pct": 10.0},
}


def _resolve_sqlite_path() -> Path:
    env_override = os.environ.get("AI_PREDICTION_LOG_SQLITE_PATH")
    if env_override:
        return Path(env_override)
    candidate = PROJECT_ROOT / "models" / "ai_prediction_logs.sqlite3"
    try:
        candidate.parent.mkdir(parents=True, exist_ok=True)
        test_touch = candidate.parent / ".write_probe_tmp"
        if not candidate.exists():
            test_touch.write_text("ok", encoding="utf-8")
            test_touch.unlink(missing_ok=True)
        elif not os.access(candidate, os.W_OK):
            raise PermissionError("SQLite file is read-only")
        return candidate
    except OSError:
        return Path(tempfile.gettempdir()) / "neko_ai_prediction_logs.sqlite3"


def _sqlite_conn() -> sqlite3.Connection:
    db_path = _resolve_sqlite_path()
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_prediction_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prediction_key TEXT NOT NULL UNIQUE,
            service_code TEXT NOT NULL,
            endpoint TEXT NOT NULL,
            target_period TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            prediction_type TEXT NOT NULL,
            predicted_value REAL NOT NULL,
            predicted_label INTEGER NULL,
            actual_value REAL NULL,
            abs_error REAL NULL,
            model_name TEXT NOT NULL,
            model_version TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            reconciled_at_utc TEXT NULL
        )
        """
    )
    return conn


def _try_sqlserver_upsert(record: dict[str, Any]) -> bool:
    """Best-effort upsert into SQL Server dbo.ai_prediction_logs without breaking read-only or offline runs."""
    if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("AI_ENABLE_SQL_PREDICTION_LOG_IN_TESTS"):
        return False
    try:
        from app.database import get_engine

        eng = get_engine()
        stmt = text(
            """
            IF OBJECT_ID('dbo.ai_prediction_logs', 'U') IS NOT NULL
            BEGIN
                MERGE dbo.ai_prediction_logs AS tgt
                USING (SELECT :prediction_key AS prediction_key) AS src
                ON tgt.prediction_key = src.prediction_key
                WHEN MATCHED THEN
                    UPDATE SET
                        predicted_value = :predicted_value,
                        predicted_label = :predicted_label,
                        actual_value = COALESCE(:actual_value, tgt.actual_value),
                        abs_error = COALESCE(:abs_error, tgt.abs_error),
                        model_name = :model_name,
                        model_version = :model_version,
                        reconciled_at_utc = COALESCE(:reconciled_at_utc, tgt.reconciled_at_utc)
                WHEN NOT MATCHED THEN
                    INSERT (
                        prediction_key, service_code, endpoint, target_period, entity_id,
                        prediction_type, predicted_value, predicted_label, actual_value,
                        abs_error, model_name, model_version, created_at_utc, reconciled_at_utc
                    )
                    VALUES (
                        :prediction_key, :service_code, :endpoint, :target_period, :entity_id,
                        :prediction_type, :predicted_value, :predicted_label, :actual_value,
                        :abs_error, :model_name, :model_version, :created_at_utc, :reconciled_at_utc
                    );
            END
            """
        )
        with eng.begin() as conn:
            conn.execute(stmt, record)
        return True
    except Exception as exc:
        logger.debug("SQL Server prediction log skipped (fallback SQLite active): %s", exc)
        return False


def log_prediction(
    *,
    service_code: str,
    endpoint: str,
    target_period: str,
    entity_id: str = "CENTER",
    prediction_type: str = "FORECAST",
    predicted_value: float,
    predicted_label: int | None = None,
    model_name: str = "unknown",
    model_version: str = "1.0.0",
    actual_value: float | None = None,
) -> dict[str, Any]:
    """Idempotently record a model prediction to SQLite + SQL Server (if connected)."""
    now_iso = datetime.now(timezone.utc).isoformat()
    pred_key = f"{service_code}:{target_period}:{entity_id}:{model_version}"
    abs_err = abs(float(actual_value) - float(predicted_value)) if actual_value is not None else None
    rec_at = now_iso if actual_value is not None else None
    record = {
        "prediction_key": pred_key,
        "service_code": str(service_code),
        "endpoint": str(endpoint),
        "target_period": str(target_period),
        "entity_id": str(entity_id),
        "prediction_type": str(prediction_type),
        "predicted_value": round(float(predicted_value), 6),
        "predicted_label": int(predicted_label) if predicted_label is not None else None,
        "actual_value": round(float(actual_value), 6) if actual_value is not None else None,
        "abs_error": round(float(abs_err), 6) if abs_err is not None else None,
        "model_name": str(model_name),
        "model_version": str(model_version),
        "created_at_utc": now_iso,
        "reconciled_at_utc": rec_at,
    }
    try:
        with _LOG_LOCK:
            with _sqlite_conn() as conn:
                conn.execute(
                    """
                    INSERT INTO ai_prediction_logs (
                        prediction_key, service_code, endpoint, target_period, entity_id,
                        prediction_type, predicted_value, predicted_label, actual_value,
                        abs_error, model_name, model_version, created_at_utc, reconciled_at_utc
                    ) VALUES (
                        :prediction_key, :service_code, :endpoint, :target_period, :entity_id,
                        :prediction_type, :predicted_value, :predicted_label, :actual_value,
                        :abs_error, :model_name, :model_version, :created_at_utc, :reconciled_at_utc
                    )
                    ON CONFLICT(prediction_key) DO UPDATE SET
                        predicted_value = excluded.predicted_value,
                        predicted_label = excluded.predicted_label,
                        actual_value = COALESCE(excluded.actual_value, ai_prediction_logs.actual_value),
                        abs_error = COALESCE(excluded.abs_error, ai_prediction_logs.abs_error),
                        model_name = excluded.model_name,
                        reconciled_at_utc = COALESCE(excluded.reconciled_at_utc, ai_prediction_logs.reconciled_at_utc)
                    """,
                    record,
                )
                conn.commit()
        _try_sqlserver_upsert(record)
    except Exception as exc:
        logger.warning("Prediction logging non-fatal error: %s", exc)
    return record


def _latest_data_month() -> str:
    """Resolve the latest historical data period dynamically from enrollment_metadata.json."""
    enr_meta_path = get_settings().model_metadata_path
    if enr_meta_path.exists():
        try:
            em = json.loads(enr_meta_path.read_text(encoding="utf-8"))
            val = (em.get("data_period") or {}).get("to")
            if val:
                return str(val)
        except Exception:
            pass
    return datetime.now(timezone.utc).strftime("%Y-%m")


def seed_baseline_prediction_logs_if_empty() -> int:
    """Seed real walk-forward holdout predictions if historical logs are not yet seeded."""
    cutoff_month = _latest_data_month()
    try:
        with _sqlite_conn() as conn:
            cnt = int(
                conn.execute(
                    "SELECT COUNT(*) FROM ai_prediction_logs WHERE target_period <= ?",
                    (cutoff_month,),
                ).fetchone()[0]
            )
            if cnt > 0:
                return 0
    except Exception:
        return 0

    inserted = 0
    models_dir = PROJECT_ROOT / "models"
    # 1. Seed 12-month walk-forward AI02 Enrollment predictions from forecast_training_report.json
    enr_rep_path = models_dir / "forecast_training_report.json"
    enr_meta_path = models_dir / "enrollment_metadata.json"
    if enr_rep_path.exists() and enr_meta_path.exists():
        rep = json.loads(enr_rep_path.read_text(encoding="utf-8"))
        meta = json.loads(enr_meta_path.read_text(encoding="utf-8"))
        strat = str(meta.get("production_strategy", "ml:ridge_alpha_1_0"))
        ver = str(meta.get("artifact_version", "1"))
        pts = ((rep.get("test_comparison") or {}).get("selected_ml_candidate") or {}).get("predictions") or []
        for pt in pts:
            log_prediction(
                service_code="AI02_ENROLLMENT",
                endpoint="/api/v1/enrollment/forecast",
                target_period=str(pt["month"]),
                entity_id="CENTER",
                prediction_type="FORECAST",
                predicted_value=float(pt["predicted"]),
                model_name=strat,
                model_version=ver,
                actual_value=float(pt["actual"]),
            )
            inserted += 1

    # 2. Seed 12-month walk-forward AI03 Financial Revenue predictions from financial_forecast.pkl
    fin_pkl = models_dir / "financial_forecast.pkl"
    if fin_pkl.exists():
        fin_art = joblib.load(fin_pkl)
        m_name = str(fin_art.get("selected_model_name", "voting_ridge_poisson_histgb_3_1_1"))
        m_ver = str(fin_art.get("artifact_version", "3.0.0"))
        for pt in fin_art.get("test_predictions", []):
            log_prediction(
                service_code="AI03_FINANCIAL",
                endpoint="/api/v1/financial/forecast",
                target_period=str(pt["month"]),
                entity_id="CENTER",
                prediction_type="FORECAST",
                predicted_value=float(pt["predicted"]),
                model_name=m_name,
                model_version=m_ver,
                actual_value=float(pt["actual"]),
            )
            inserted += 1
    return inserted


def _load_ground_truth_maps() -> dict[tuple[str, str, str], float]:
    """Build `(service_code, target_period, entity_id) -> actual_value` lookup from SQL Server or CSV fallback."""
    gt: dict[tuple[str, str, str], float] = {}
    proc_dir = PROJECT_ROOT / "data" / "processed"
    has_db_url = get_settings().database_url is not None

    # 1. AI02 Enrollment & Courses
    cm_df = pd.DataFrame()
    if has_db_url:
        try:
            from app.database import fetch_course_enrollment_monthly

            cm_df = fetch_course_enrollment_monthly()
        except Exception:
            cm_df = pd.DataFrame()
    if cm_df.empty:
        p_cm = proc_dir / "course_enrollment_monthly.csv"
        cm_df = pd.read_csv(p_cm) if p_cm.exists() else pd.DataFrame()

    if not cm_df.empty:
        for m_str, grp in cm_df.groupby("month"):
            gt[("AI02_ENROLLMENT", str(m_str), "CENTER")] = float(grp["enrolled_count"].sum())
            for _, r in grp.iterrows():
                gt[("AI02_COURSES", str(m_str), str(r["course_code"]))] = float(r["enrolled_count"])

    # 2. AI03 Financial Revenue
    fin_df = pd.DataFrame()
    m_col, r_col = "period_month", "total_revenue"
    if has_db_url:
        try:
            from app.database import fetch_financial_ledger

            fin_df = fetch_financial_ledger()
        except Exception:
            fin_df = pd.DataFrame()
    if fin_df.empty:
        p_fin = proc_dir / "financial_data.csv"
        fin_df = pd.read_csv(p_fin) if p_fin.exists() else pd.DataFrame()
        m_col, r_col = "period_str", "actual_revenue"

    if not fin_df.empty and m_col in fin_df.columns and r_col in fin_df.columns:
        for _, r in fin_df.iterrows():
            gt[("AI03_FINANCIAL", str(r[m_col]), "CENTER")] = float(r[r_col])

    # 3. AI01 Tuition Overdue Outcomes
    th_df = pd.DataFrame()
    if has_db_url:
        try:
            from app.database import fetch_tuition_historical_cycles

            th_df = fetch_tuition_historical_cycles()
        except Exception:
            th_df = pd.DataFrame()
    if th_df.empty:
        p_th = proc_dir / "tuition_history_data.csv"
        th_df = pd.read_csv(p_th) if p_th.exists() else pd.DataFrame()

    if not th_df.empty and {"cycle_month", "student_id", "target_overdue"} <= set(th_df.columns):
        for _, r in th_df.tail(3000).iterrows():
            gt[("AI01_TUITION", str(r["cycle_month"]), str(r["student_id"]))] = float(r["target_overdue"])

    # 4. AI02 Retention Completed Outcomes
    ret_df = pd.DataFrame()
    if has_db_url:
        try:
            from app.database import fetch_retention_records

            ret_df = fetch_retention_records()
        except Exception:
            ret_df = pd.DataFrame()
    if ret_df.empty:
        p_ret = proc_dir / "retention_data.csv"
        ret_df = pd.read_csv(p_ret) if p_ret.exists() else pd.DataFrame()

    if not ret_df.empty:
        comp = ret_df[ret_df["record_status"] == "COMPLETED"]
        for _, r in comp.iterrows():
            gt[("AI02_RETENTION", str(r["cohort_month"]), str(r["student_id"]))] = float(r["reenrolled"])

    # 5. AI02 Dropout Outcomes
    drp_df = pd.DataFrame()
    if has_db_url:
        try:
            from app.database import fetch_dropout_records

            drp_df = fetch_dropout_records()
        except Exception:
            drp_df = pd.DataFrame()
    if drp_df.empty:
        p_drp = proc_dir / "dropout_data.csv"
        drp_df = pd.read_csv(p_drp) if p_drp.exists() else pd.DataFrame()

    if not drp_df.empty:
        hist = drp_df[drp_df["record_status"].isin(["ACTIVE_HISTORY", "DROPPED"])]
        for _, r in hist.iterrows():
            gt[("AI02_DROPOUT", str(r["observe_month"]), str(r["student_id"]))] = float(r["dropped"])

    return gt


def reconcile_predictions_with_actuals(
    target_period: str | None = None,
    service_code: str | None = None,
    manual_actuals: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Match logged predictions against ground-truth DB actuals (or explicit manual overrides) and compute Live WAPE / F1."""
    seed_baseline_prediction_logs_if_empty()
    gt_map = _load_ground_truth_maps()
    if manual_actuals:
        for item in manual_actuals:
            key = (
                str(item["service_code"]),
                str(item["target_period"]),
                str(item.get("entity_id", "CENTER")),
            )
            gt_map[key] = float(item["actual_value"])

    now_iso = datetime.now(timezone.utc).isoformat()
    reconciled_now = 0
    with _LOG_LOCK:
        with _sqlite_conn() as conn:
            query = "SELECT * FROM ai_prediction_logs WHERE 1=1"
            params: list[Any] = []
            if target_period:
                query += " AND target_period = ?"
                params.append(target_period)
            if service_code:
                query += " AND service_code = ?"
                params.append(service_code)
            rows = [dict(r) for r in conn.execute(query, params).fetchall()]

            for row in rows:
                k = (row["service_code"], row["target_period"], row["entity_id"])
                if k in gt_map:
                    act_v = float(gt_map[k])
                    abs_e = round(abs(act_v - float(row["predicted_value"])), 6)
                    conn.execute(
                        """
                        UPDATE ai_prediction_logs
                        SET actual_value = ?, abs_error = ?, reconciled_at_utc = ?
                        WHERE id = ?
                        """,
                        (act_v, abs_e, now_iso, row["id"]),
                    )
                    row["actual_value"] = act_v
                    row["abs_error"] = abs_e
                    row["reconciled_at_utc"] = now_iso
                    reconciled_now += 1
                    _try_sqlserver_upsert(row)
            conn.commit()

    report = build_monitoring_report(service_code=service_code)
    return {
        "status": "success",
        "reconciled_at_utc": now_iso,
        "filter_period": target_period,
        "filter_service": service_code,
        "matched_and_updated_count": reconciled_now,
        "total_evaluated_rows": len(rows),
        "live_metrics_by_service": report["services_monitoring"],
        "drift_alerts": report["drift_alerts"],
        "retrain_recommended": report["retrain_recommended"],
    }


def build_monitoring_report(service_code: str | None = None) -> dict[str, Any]:
    """Compute post-deployment Live WAPE / Live F1 time-series, DATA_STALE + MODEL_DRIFT alerts, and retrain advice."""
    seed_baseline_prediction_logs_if_empty()
    with _sqlite_conn() as conn:
        if service_code:
            rows = [dict(r) for r in conn.execute("SELECT * FROM ai_prediction_logs WHERE service_code = ? ORDER BY target_period, id", (service_code,)).fetchall()]
        else:
            rows = [dict(r) for r in conn.execute("SELECT * FROM ai_prediction_logs ORDER BY target_period, id").fetchall()]

    df = pd.DataFrame(rows)
    services_summary: list[dict[str, Any]] = []
    monthly_history: list[dict[str, Any]] = []
    drift_alerts: list[dict[str, Any]] = []
    retrain_reasons: list[str] = []

    # Check DATA_STALE dynamically from enrollment_metadata.json
    latest_data_month = _latest_data_month()
    try:
        now_p = pd.Period(datetime.now(timezone.utc).strftime("%Y-%m"), freq="M")
        data_p = pd.Period(latest_data_month, freq="M")
        months_stale = int(now_p.ordinal - data_p.ordinal)
        if months_stale > 3:
            msg = f"Dữ liệu huấn luyện mới nhất ({latest_data_month}) đã cũ {months_stale} tháng (> 3 tháng)."
            drift_alerts.append({
                "code": "DATA_STALE",
                "severity": "WARNING",
                "service_code": "ALL",
                "message": msg,
                "recommended_action": "Nạp dữ liệu kỳ mới vào SQL Server và chạy scripts/retrain_all.py",
            })
            retrain_reasons.append(msg)
    except Exception:
        pass

    if not df.empty:
        for svc, grp in df.groupby("service_code"):
            svc_str = str(svc)
            rec = grp[grp["actual_value"].notna()].copy()
            total_n = int(len(grp))
            rec_n = int(len(rec))
            pend_n = total_n - rec_n
            pred_type = str(grp["prediction_type"].iloc[0])

            live_wape: float | None = None
            live_mae: float | None = None
            live_f1: float | None = None
            live_prec: float | None = None
            drift_status = "INSUFFICIENT_ACTUALS"

            if rec_n > 0:
                if pred_type == "FORECAST":
                    act_arr = rec["actual_value"].astype(float).to_numpy()
                    pred_arr = rec["predicted_value"].astype(float).to_numpy()
                    live_wape = round(float(np.sum(np.abs(act_arr - pred_arr)) / max(1.0, np.sum(np.abs(act_arr)))) * 100.0, 2)
                    live_mae = round(float(np.mean(np.abs(act_arr - pred_arr))), 4)
                    max_w = BENCHMARK_THRESHOLDS.get(svc_str, {}).get("max_wape_pct", 25.0)
                    # Check recent 3-month degradation too
                    rec_recent = rec.sort_values("target_period").tail(3)
                    recent_wape = float(
                        np.sum(np.abs(rec_recent["actual_value"] - rec_recent["predicted_value"]))
                        / max(1.0, np.sum(np.abs(rec_recent["actual_value"])))
                    ) * 100.0
                    if live_wape > max_w or recent_wape > max_w * 1.15:
                        drift_status = "DRIFT_DETECTED"
                        reason = f"[{svc_str}] Live WAPE={live_wape:.2f}% (3 kỳ gần nhất {recent_wape:.2f}%) vượt ngưỡng an toàn {max_w:.1f}%."
                        drift_alerts.append({
                            "code": "MODEL_DRIFT",
                            "severity": "HIGH",
                            "service_code": svc_str,
                            "message": reason,
                            "recommended_action": "Kích hoạt scripts/retrain_all.py để cập nhật phân phối mùa vụ mới",
                        })
                        retrain_reasons.append(reason)
                    else:
                        drift_status = "HEALTHY"
                else:
                    y_true = (rec["actual_value"].astype(float) >= 0.5).astype(int).to_numpy()
                    if rec["predicted_label"].notna().all():
                        y_hat = rec["predicted_label"].astype(int).to_numpy()
                    else:
                        y_hat = (rec["predicted_value"].astype(float) >= 0.5).astype(int).to_numpy()
                    tp = int(((y_true == 1) & (y_hat == 1)).sum())
                    fp = int(((y_true == 0) & (y_hat == 1)).sum())
                    fn = int(((y_true == 1) & (y_hat == 0)).sum())
                    prec = tp / max(1, tp + fp)
                    rec_score = tp / max(1, tp + fn)
                    f1_val = (2 * prec * rec_score / max(1e-9, prec + rec_score)) if (tp > 0) else 0.0
                    live_f1 = round(float(f1_val), 4)
                    live_prec = round(float(prec), 4)
                    min_f1 = BENCHMARK_THRESHOLDS.get(svc_str, {}).get("min_f1", 0.72)
                    if rec_n >= 10 and live_f1 < min_f1:
                        drift_status = "ACCURACY_DEGRADATION"
                        reason = f"[{svc_str}] Live F1={live_f1:.4f} giảm dưới ngưỡng chuẩn {min_f1:.2f}."
                        drift_alerts.append({
                            "code": "ACCURACY_DEGRADATION",
                            "severity": "HIGH",
                            "service_code": svc_str,
                            "message": reason,
                            "recommended_action": "Kiểm tra phân phối hồ sơ mới và chạy scripts/retrain_all.py",
                        })
                        retrain_reasons.append(reason)
                    else:
                        drift_status = "HEALTHY"

                for per, m_grp in rec.groupby("target_period"):
                    a_v = m_grp["actual_value"].astype(float).to_numpy()
                    p_v = m_grp["predicted_value"].astype(float).to_numpy()
                    m_wape = round(float(np.sum(np.abs(a_v - p_v)) / max(1.0, np.sum(np.abs(a_v)))) * 100.0, 2) if pred_type == "FORECAST" else None
                    monthly_history.append({
                        "period": str(per),
                        "service_code": svc_str,
                        "sample_count": int(len(m_grp)),
                        "predicted_sum": round(float(p_v.sum()), 2),
                        "actual_sum": round(float(a_v.sum()), 2),
                        "live_wape_pct": m_wape,
                    })

            services_summary.append({
                "service_code": svc_str,
                "prediction_type": pred_type,
                "model_name": str(grp["model_name"].iloc[-1]),
                "model_version": str(grp["model_version"].iloc[-1]),
                "total_logged": total_n,
                "reconciled_count": rec_n,
                "pending_count": pend_n,
                "live_wape_pct": live_wape,
                "live_mae": live_mae,
                "live_f1": live_f1,
                "live_precision": live_prec,
                "drift_status": drift_status,
            })

    # Ensure all 6 canonical AI services are always represented in services_monitoring
    # (including classification models that have not yet logged live reconciled outcomes)
    if not service_code:
        existing_codes = {s["service_code"] for s in services_summary}
        canonical_defaults = [
            ("AI01_TUITION", "CLASSIFICATION", "tuition_risk_model.pkl", "Stacking_Ensemble_GB_XGB_RF", "2.4.0"),
            ("AI02_ENROLLMENT", "FORECAST", "enrollment_metadata.json", "ml:ridge_alpha_1_0", "1.0.0"),
            ("AI02_COURSES", "FORECAST", "course_enrollment_forecast.pkl", "Hierarchical_TopDown_TwoStream", "3.0.0"),
            ("AI02_RETENTION", "CLASSIFICATION", "retention_model.pkl", "Logistic_Regression", "2.0.0"),
            ("AI02_DROPOUT", "CLASSIFICATION", "dropout_risk_model.pkl", "Logistic_Regression", "2.0.0"),
            ("AI03_FINANCIAL", "FORECAST", "financial_forecast.pkl", "voting_ridge_poisson_histgb_3_1_1", "3.0.0"),
        ]
        models_dir = PROJECT_ROOT / "models"
        for code, pred_type, art_file, default_name, default_ver in canonical_defaults:
            if code in existing_codes:
                continue
            m_name, m_ver = default_name, default_ver
            art_path = models_dir / art_file
            if art_path.exists():
                try:
                    if art_file.endswith(".json"):
                        meta = json.loads(art_path.read_text(encoding="utf-8"))
                        m_name = str(meta.get("production_strategy") or default_name)
                        m_ver = str(meta.get("artifact_version") or default_ver)
                    else:
                        art = joblib.load(art_path)
                        if isinstance(art, dict):
                            m_name = str(art.get("selected_model_name") or default_name)
                            m_ver = str(art.get("artifact_version") or default_ver)
                except Exception:
                    pass
            services_summary.append({
                "service_code": code,
                "prediction_type": pred_type,
                "model_name": m_name,
                "model_version": m_ver,
                "total_logged": 0,
                "reconciled_count": 0,
                "pending_count": 0,
                "live_wape_pct": None,
                "live_mae": None,
                "live_f1": None,
                "live_precision": None,
                "drift_status": "INSUFFICIENT_ACTUALS",
            })
        order_idx = {code: i for i, (code, *_rest) in enumerate(canonical_defaults)}
        services_summary.sort(key=lambda s: order_idx.get(s["service_code"], 99))

    monthly_history.sort(key=lambda x: (x["period"], x["service_code"]))
    has_high = any(a["severity"] == "HIGH" for a in drift_alerts)
    overall = "DEGRADED" if has_high else ("WARNING" if drift_alerts else "HEALTHY")

    return {
        "status": "success",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "overall_health": overall,
        "retrain_recommended": len(retrain_reasons) > 0,
        "retrain_command": "python scripts/retrain_all.py",
        "retrain_reasons": retrain_reasons,
        "storage_backend": "sqlserver+sqlite_dual_store",
        "services_monitoring": services_summary,
        "monthly_error_history": monthly_history,
        "drift_alerts": drift_alerts,
        "operational_telemetry": get_operational_telemetry(),
    }
