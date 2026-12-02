#!/usr/bin/env python
"""CLI prediction script for NEKO Edu AI03 — Financial Analytics & Forecast (Production 84-Month Model).

Usage:
    python scripts/predict_financial.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import joblib
import numpy as np
import pandas as pd

from app.services.financial_engine import classify_risk
from training.financial_features import (
    VIETNAM_TET_MONTHS,
    create_financial_features,
    normalize_financial_table,
)

MODEL_PATH = _REPO_ROOT / "models" / "financial_forecast.pkl"
COST_MODEL_PATH = _REPO_ROOT / "models" / "financial_cost_model.pkl"
DATA_PATH = _REPO_ROOT / "data" / "processed" / "financial_data.csv"


def main() -> None:
    if not MODEL_PATH.exists():
        print(json.dumps({"error": f"Model artifact not found: {MODEL_PATH}"}, ensure_ascii=False, indent=2))
        sys.exit(1)

    artifact = joblib.load(MODEL_PATH)
    df_raw = pd.read_csv(DATA_PATH, encoding="utf-8")
    df_feat = create_financial_features(normalize_financial_table(df_raw))
    last_row = df_feat.iloc[-1]

    last_period = pd.Period(str(last_row["period_str"]), freq="M")
    next_period = last_period + 1
    next_m_str = str(next_period)
    m_num = next_period.month

    rev_hist = df_feat["actual_revenue"].astype(float).tolist()
    exp_hist = df_feat["total_expenses"].astype(float).tolist()
    lag1_rev = rev_hist[-1]
    lag2_rev = rev_hist[-2] if len(rev_hist) >= 2 else lag1_rev
    lag3_rev = rev_hist[-3] if len(rev_hist) >= 3 else lag2_rev
    lag12_rev = rev_hist[-12] if len(rev_hist) >= 12 else lag1_rev
    is_tet = 1 if next_m_str in VIETNAM_TET_MONTHS else 0
    tet_shifted = (rev_hist[-13] if len(rev_hist) >= 13 else lag12_rev * 0.84) if is_tet else lag12_rev

    row_dict = {
        "lag_1_revenue": lag1_rev,
        "lag_2_revenue": lag2_rev,
        "lag_3_revenue": lag3_rev,
        "lag_12_revenue": lag12_rev,
        "rolling_3_revenue": float(np.mean(rev_hist[-3:])),
        "rolling_6_revenue": float(np.mean(rev_hist[-6:])),
        "lag_1_expense": exp_hist[-1],
        "rolling_3_expense": float(np.mean(exp_hist[-3:])),
        "lag_1_student_count": float(last_row["student_count"]),
        "lag_1_arpu": float(last_row["ARPU"]),
        "month_sin": float(np.sin(2.0 * np.pi * m_num / 12.0)),
        "month_cos": float(np.cos(2.0 * np.pi * m_num / 12.0)),
        "is_tet_month": is_tet,
        "is_summer_peak": 1 if m_num in (6, 7) else 0,
        "tet_shifted_lag_12_revenue": tet_shifted,
        "is_post_tet_month": 1 if str(last_period) in VIETNAM_TET_MONTHS else 0,
    }
    feature_names = list(artifact.get("feature_names") or list(row_dict.keys()))
    X_next = pd.DataFrame([{k: row_dict.get(k, 0.0) for k in feature_names}])
    reg = artifact.get("forecast_model") or artifact.get("regressor") or artifact.get("model")
    pred_rev = max(0.0, round(float(reg.predict(X_next)[0]), 0))

    est_exp = round(float(np.mean(exp_hist[-3:])), 0)
    pred_profit = round(pred_rev - est_exp, 0)
    if COST_MODEL_PATH.exists():
        cost_model = joblib.load(COST_MODEL_PATH)
        staff_cost = (
            float(last_row.get("cost_salary_vn_base", 0.0))
            + float(last_row.get("cost_bonus_vn", 0.0))
            + float(last_row.get("cost_salary_native", 0.0))
            + float(last_row.get("cost_salary_ta", 0.0))
        )
        X_cost = pd.DataFrame([{
            "Số HS đang học": float(last_row["student_count"]),
            "Ty_Trong_Marketing": float(last_row["cost_marketing"]) / max(1.0, float(last_row["total_expenses"])),
            "Ty_Trong_LuongGV": staff_cost / max(1.0, float(last_row["total_expenses"])),
            "Doanh_Thu_Tren_HS": float(last_row["ARPU"]),
            "Loi_Nhuan_Thang_Truoc": float(last_row["actual_revenue"] - last_row["total_expenses"]),
        }])
        pred_profit = round(float(cost_model.predict(X_cost)[0]), 0)

    risk_info = classify_risk(expenses=est_exp, revenue=pred_rev)
    result = {
        "month": next_m_str,
        "predicted_revenue_vnd": pred_rev,
        "estimated_expense_vnd": est_exp,
        "predicted_profit_vnd": pred_profit,
        "selected_model": artifact.get("selected_model_name", "unknown"),
        "data_months": len(df_raw),
        "risk_assessment": risk_info,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
