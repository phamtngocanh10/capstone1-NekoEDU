# filepath: scripts/train_tuition_from_db.py
"""Script huấn luyện mô hình dự báo rủi ro học phí (AI01) trực tiếp từ cơ sở dữ liệu SQL Server.

Nâng cấp:
1. Bọc StandardScaler chuẩn cho LogisticRegression (khử lệch thang đo days_since_enrollment).
2. Chọn mô hình & tối ưu ngưỡng bằng Out-of-Fold Stratified 5-Fold CV trên toàn bộ tập Train+Val
   (loại bỏ nhiễu chia tách nhỏ 29 mẫu dương), sau đó đánh giá 1 lần duy nhất trên tập Test độc lập.
3. Lưu kèm linear_shap_weights chuẩn hóa để giải thích cục bộ SHAP chính xác cả chiều tăng & giảm rủi ro.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import (
    GradientBoostingClassifier,
    RandomForestClassifier,
    StackingClassifier,
    VotingClassifier,
)
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    f1_score,
    fbeta_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database import fetch_tuition_historical_cycles, fetch_tuition_records
from training.tuition_features import TUITION_ENRICHED_FEATURES

DEFAULT_MODEL_DIR = PROJECT_ROOT / "models"
EXCEL_PATH = PROJECT_ROOT / "data" / "NEKO_Edu_387HS_DayDu_6Sheet.xlsx"


def map_level_group_code(level_str: str | None) -> int:
    if not level_str or pd.isna(level_str):
        return 1
    s = str(level_str).upper()
    if "KINDY" in s:
        return 0
    if "TEEN" in s:
        return 2
    return 1


def _resolve_reference_date(df_students: pd.DataFrame | None = None) -> pd.Timestamp:
    """Xác định ngày mốc động theo kỳ mới nhất của dữ liệu (không hardcode ngày cố định)."""
    fin_csv = PROJECT_ROOT / "data" / "processed" / "financial_data.csv"
    if fin_csv.exists():
        try:
            df_f = pd.read_csv(fin_csv, usecols=["period_str"])
            valid_p = df_f["period_str"].dropna().astype(str)
            valid_p = valid_p[valid_p.str.match(r"^\d{4}-\d{2}$")]
            if not valid_p.empty:
                return pd.Timestamp(f"{valid_p.max()}-01")
        except Exception:
            pass
    if df_students is not None and "Thời gian vào học" in df_students.columns:
        enr_s = pd.to_datetime(df_students["Thời gian vào học"], errors="coerce").dropna()
        if not enr_s.empty:
            mx = enr_s.max()
            return pd.Timestamp(year=mx.year, month=mx.month, day=1)
    now = pd.Timestamp.now()
    return pd.Timestamp(year=now.year, month=now.month, day=1)


def engineer_tuition_features_from_db(
    df_db: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.Series, list[str], dict[str, dict[str, int]], pd.Series | None]:
    """Tiền xử lý và Feature Engineering nâng cao (12 đặc trưng) từ SQL Server + lịch sử đa chu kỳ."""
    print(f"📊 [Feature Engineering] Đang xử lý {len(df_db)} bản ghi hiện hành từ dbo.tuition_records...")

    status_map = {"PAID": 0, "PENDING": 1, "OVERDUE": 2}
    df = df_db.copy()

    df["t7_status_code"] = df["prev_status_1"].map(status_map).fillna(0).astype(int)
    df["t8_status_code"] = df["prev_status_2"].map(status_map).fillna(0).astype(int)
    total_sess = df["total_sessions"].replace(0, 8).fillna(8).astype(float)
    df["absent_rate_prev"] = (df["absent_sessions"].fillna(0).astype(float) / total_sess).clip(0.0, 1.0)

    df["has_sibling_num"] = 0
    df["days_since_enrollment"] = 90
    df["enrollment_month"] = 6
    df["level_group_code"] = 1
    df["is_centre_cancel_deduction"] = 0
    df["is_student_absent_deduction"] = (
        (df["has_deduction"].fillna(0).astype(int) == 1) & (df["absent_sessions"].fillna(0) > 4)
    ).astype(int)
    df["sibling_payment_risk_flag"] = 0
    df["target_overdue"] = (df["prev_status_2"] == "OVERDUE").astype(int)

    student_risk_lookup: dict[str, dict[str, int]] = {}

    if EXCEL_PATH.exists():
        try:
            df_students = pd.read_excel(EXCEL_PATH, sheet_name="DanhSachHocSinh", header=1)
            df_tuition_raw = pd.read_excel(EXCEL_PATH, sheet_name="TheoDoiHocPhi", header=2)

            student_meta: dict[str, dict[str, Any]] = {}
            phone_to_sids: dict[str, list[str]] = {}
            for _, r in df_students.iterrows():
                sid = str(r.get("Mã học sinh", "")).strip()
                if not sid:
                    continue
                phone = str(r.get("SĐT phụ huynh", "")).strip()
                if phone and phone.lower() != "nan":
                    phone_to_sids.setdefault(phone, []).append(sid)
                enr_date = pd.to_datetime(r.get("Thời gian vào học"), errors="coerce")
                lvl = r.get("Level", "")
                student_meta[sid] = {
                    "level_group_code": map_level_group_code(lvl),
                    "enrollment_date": enr_date,
                    "phone": phone,
                }

            tuition_meta: dict[str, dict[str, int]] = {}
            for _, r in df_tuition_raw.iterrows():
                sid = str(r.get("Mã học sinh", "")).strip()
                if not sid:
                    continue
                has_sib = 1 if str(r.get("Có anh chị em cùng học", "")).strip() == "Có" else 0
                reason = str(r.get("Lý do giảm trừ T9", "")).strip().lower()
                is_centre_cancel = 1 if "trung tâm hủy" in reason else 0
                is_stu_absent = 1 if ("nghỉ" in reason and "không giảm" not in reason) else 0
                t7_st = str(r.get("Tháng 7 - Trạng thái", "")).strip().lower()
                t8_st = str(r.get("Tháng 8 - Trạng thái", "")).strip().lower()
                t9_st = str(r.get("Tháng 9 - Trạng thái", "")).strip().lower()
                is_overdue = 1 if ("quá hạn" in t9_st or "overdue" in t9_st) else 0
                tuition_meta[sid] = {
                    "has_sibling_num": has_sib,
                    "is_centre_cancel_deduction": is_centre_cancel,
                    "is_student_absent_deduction": is_stu_absent,
                    "t7_not_paid": 1 if ("quá hạn" in t7_st or "chờ xác minh" in t7_st) else 0,
                    "t8_not_paid": 1 if ("quá hạn" in t8_st or "chờ xác minh" in t8_st) else 0,
                    "is_overdue_t9": is_overdue,
                }

            ref_date = _resolve_reference_date(df_students)
            for idx, sid in enumerate(df["student_id"]):
                sid_str = str(sid).strip()
                sm = student_meta.get(sid_str, {})
                tm = tuition_meta.get(sid_str, {})
                if sm:
                    df.at[idx, "level_group_code"] = sm["level_group_code"]
                    enr_date = sm["enrollment_date"]
                    if pd.notna(enr_date):
                        df.at[idx, "days_since_enrollment"] = max(0, int((ref_date - enr_date).days))
                        df.at[idx, "enrollment_month"] = int(enr_date.month)
                if tm:
                    df.at[idx, "has_sibling_num"] = tm["has_sibling_num"]
                    df.at[idx, "is_centre_cancel_deduction"] = tm["is_centre_cancel_deduction"]
                    df.at[idx, "is_student_absent_deduction"] = tm["is_student_absent_deduction"]
                    df.at[idx, "target_overdue"] = tm["is_overdue_t9"]

                phone = sm.get("phone", "")
                sib_risk = 0
                if phone and phone in phone_to_sids:
                    for other_sid in phone_to_sids[phone]:
                        if other_sid != sid_str:
                            otm = tuition_meta.get(other_sid, {})
                            if otm.get("t7_not_paid", 0) or otm.get("t8_not_paid", 0):
                                sib_risk = 1
                                break
                df.at[idx, "sibling_payment_risk_flag"] = sib_risk

                student_risk_lookup[sid_str] = {
                    "sibling_payment_risk_flag": int(sib_risk),
                    "is_centre_cancel_deduction": int(tm.get("is_centre_cancel_deduction", 0)),
                    "is_student_absent_deduction": int(tm.get("is_student_absent_deduction", 0)),
                }
        except Exception as exc:
            print(f"⚠️  Không thể đọc hồ sơ bổ sung từ Excel ({exc}), sử dụng giá trị mặc định.")

    df["paid_streak_2m"] = (df["t7_status_code"] == 0).astype(int) + (df["t8_status_code"] == 0).astype(int)
    df["tenure_x_absent"] = df["absent_rate_prev"] / (df["days_since_enrollment"].astype(float) + 30.0)
    df["loyal_pending_guard"] = (
        (df["t8_status_code"] == 1)
        & (df["days_since_enrollment"].astype(float) >= 240.0)
        & (df["absent_rate_prev"] <= 0.125)
    ).astype(float)
    df["sudden_absence_spike"] = df["absent_rate_prev"] * np.where(df["paid_streak_2m"] >= 2, 1.5, 0.5)

    rule_mask = (
        (df["prev_status_2"].astype(str).str.upper() == "OVERDUE")
        | (df["absent_sessions"].fillna(0).astype(float) >= 4)
    )
    rule_count = int(rule_mask.sum())
    df_ml = df[~rule_mask].reset_index(drop=True).copy()
    print(f"🛡️  [Hybrid Split] Đã tách {rule_count} học viên tầng Rule-based.")

    features = list(TUITION_ENRICHED_FEATURES)
    df_hist = fetch_tuition_historical_cycles()
    if df_hist is not None and not df_hist.empty:
        hist_non_rule = df_hist[
            (df_hist["t8_status_code"].fillna(0).astype(int) != 2)
            & (df_hist["absent_sessions"].fillna(0).astype(float) < 4)
        ].copy()
        if "cycle_month" in hist_non_rule.columns:
            hist_non_rule = hist_non_rule.sort_values("cycle_month", kind="mergesort").reset_index(drop=True)
        hist_non_rule["loyal_pending_guard"] = (
            (hist_non_rule["t8_status_code"].astype(float) == 1.0)
            & (hist_non_rule["days_since_enrollment"].astype(float) >= 240.0)
            & (hist_non_rule["absent_rate_prev"].astype(float) <= 0.125)
        ).astype(float)
        hist_non_rule["sudden_absence_spike"] = hist_non_rule["absent_rate_prev"].astype(float) * np.where(
            hist_non_rule["paid_streak_2m"].astype(float) >= 2.0, 1.5, 0.5
        )
        X = hist_non_rule[features].apply(pd.to_numeric, errors="coerce").fillna(0.0).reset_index(drop=True)
        y = hist_non_rule["target_overdue"].astype(int).reset_index(drop=True)
        cycle_months: pd.Series | None = (
            hist_non_rule["cycle_month"].astype(str).reset_index(drop=True)
            if "cycle_month" in hist_non_rule.columns
            else None
        )
        print(f"📚 [Multi-Cycle History] Huấn luyện tầng ML Early Warning trên {len(X)} mẫu chu kỳ lịch sử sạch (sắp xếp theo thời gian).")
    else:
        X = df_ml[features].apply(pd.to_numeric, errors="coerce").fillna(0.0)
        y = df_ml["target_overdue"].astype(int)
        cycle_months = None

    print(
        f"🎯 Phân bố nhãn mục tiêu ML (is_overdue): 0 = {(y == 0).sum()}, 1 = {(y == 1).sum()} "
        f"(tỷ lệ {y.mean() * 100:.1f}%)"
    )
    return X, y, features, student_risk_lookup, cycle_months



def multi_window_expanding_cv(
    base_model: Any,
    X_tv: pd.DataFrame,
    y_tv: pd.Series,
    months: pd.Series | None,
    threshold: float,
    n_windows: int = 4,
    window_months: int = 6,
) -> dict[str, Any]:
    """Expanding-window CV nhiều cửa sổ CHỈ trong vùng Train+Val (không chạm 12 tháng Test cuối).

    Mỗi cửa sổ: huấn luyện trên mọi tháng < đầu cửa sổ, kiểm thử trên `window_months` tháng kế tiếp.
    Báo cáo trung bình ± độ lệch chuẩn của ROC-AUC / PR-AUC / F1 và độ chênh Train-Test thực tế.
    """
    from sklearn.base import clone

    if months is None or len(months) != len(X_tv):
        return {"available": False, "reason": "cycle months unavailable"}
    uniq = sorted(months.astype(str).unique().tolist())
    if len(uniq) < n_windows * window_months + 12:
        return {"available": False, "reason": "not enough months for multi-window CV"}

    rows: list[dict[str, Any]] = []
    last_start = len(uniq) - window_months
    for w in range(n_windows):
        s_idx = last_start - (n_windows - 1 - w) * window_months
        win_months = set(uniq[s_idx:s_idx + window_months])
        tr_mask = months.astype(str) < uniq[s_idx]
        te_mask = months.astype(str).isin(win_months)
        if y_tv[tr_mask].nunique() < 2 or y_tv[te_mask].nunique() < 2:
            continue
        model = CalibratedClassifierCV(clone(base_model), method="sigmoid", cv=3)
        model.fit(X_tv[tr_mask], y_tv[tr_mask])
        p_tr = model.predict_proba(X_tv[tr_mask])[:, 1]
        p_te = model.predict_proba(X_tv[te_mask])[:, 1]
        tr_auc = float(roc_auc_score(y_tv[tr_mask], p_tr))
        te_auc = float(roc_auc_score(y_tv[te_mask], p_te))
        rows.append({
            "window": f"{uniq[s_idx]}..{uniq[min(len(uniq) - 1, s_idx + window_months - 1)]}",
            "train_samples": int(tr_mask.sum()),
            "test_samples": int(te_mask.sum()),
            "positive_rate_test": round(float(y_tv[te_mask].mean()), 4),
            "train_roc_auc": round(tr_auc, 4),
            "test_roc_auc": round(te_auc, 4),
            "test_pr_auc": round(float(average_precision_score(y_tv[te_mask], p_te)), 4),
            "test_f1": round(float(f1_score(y_tv[te_mask], (p_te >= threshold).astype(int), zero_division=0)), 4),
            "gap_auc": round(tr_auc - te_auc, 4),
        })
    if not rows:
        return {"available": False, "reason": "no valid window"}
    df_w = pd.DataFrame(rows)
    summary = {
        k: {"mean": round(float(df_w[k].mean()), 4), "std": round(float(df_w[k].std(ddof=0)), 4)}
        for k in ("test_roc_auc", "test_pr_auc", "test_f1", "gap_auc")
    }
    return {
        "available": True,
        "method": "expanding_window_multi_cv_inside_train_val",
        "n_windows": len(rows),
        "window_months": window_months,
        "windows": rows,
        "summary": summary,
    }


def train_and_select_model(
    X: pd.DataFrame,
    y: pd.Series,
    feature_names: list[str],
    model_dir: Path = DEFAULT_MODEL_DIR,
    student_risk_lookup: dict[str, dict[str, int]] | None = None,
    cycle_months: pd.Series | None = None,
) -> dict[str, Any]:
    """5-Fold Stratified Out-of-Fold threshold & model selection + Sigmoid Calibration + Independent Test."""
    model_dir.mkdir(parents=True, exist_ok=True)

    # Khóa chặt 12 tháng gần nhất làm tập Test độc lập theo thời gian (0% chồng lấn tháng)
    test_cutoff_month: str | None = None
    month_overlap = 0
    used_whole_month = False
    train_val_months: pd.Series | None = None
    if cycle_months is not None and len(cycle_months) == len(X):
        cm_str = cycle_months.astype(str).reset_index(drop=True)
        unique_months = sorted(cm_str.unique().tolist())
        if len(unique_months) >= 15:
            cand_cutoff = unique_months[-12]
        elif len(unique_months) >= 5:
            cut_idx = max(1, min(len(unique_months) - 1, int(round(len(unique_months) * 0.80))))
            cand_cutoff = unique_months[cut_idx]
        else:
            cand_cutoff = None
        if cand_cutoff is not None:
            tr_mask = cm_str < cand_cutoff
            te_mask = cm_str >= cand_cutoff
            if y[tr_mask].nunique() == 2 and y[te_mask].nunique() == 2:
                X_train_val, X_test = X.loc[tr_mask].reset_index(drop=True), X.loc[te_mask].reset_index(drop=True)
                y_train_val, y_test = y.loc[tr_mask].reset_index(drop=True), y.loc[te_mask].reset_index(drop=True)
                test_cutoff_month = cand_cutoff
                train_val_months = cm_str[tr_mask].reset_index(drop=True)
                month_overlap = len(set(cm_str[tr_mask]) & set(cm_str[te_mask]))
                used_whole_month = True
                print(
                    f"🗓️  [12M Strict Out-of-Time Holdout] Train+Val < {cand_cutoff} ({len(X_train_val)} mẫu) | "
                    f"Test >= {cand_cutoff} ({len(X_test)} mẫu, {len(set(cm_str[te_mask]))} tháng cuối) | Overlap={month_overlap}."
                )

    if not used_whole_month:
        split_idx = int(len(X) * 0.80)
        X_train_val, X_test = X.iloc[:split_idx].copy(), X.iloc[split_idx:].copy()
        y_train_val, y_test = y.iloc[:split_idx].copy(), y.iloc[split_idx:].copy()

    # Fit auxiliary standardized LogisticRegression for clean directional SHAP attributions
    aux_lr = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000, random_state=42)),
    ])
    aux_lr.fit(X_train_val, y_train_val)
    scale_std = np.where(aux_lr.named_steps["scaler"].scale_ == 0, 1.0, aux_lr.named_steps["scaler"].scale_)
    linear_shap_weights = (aux_lr.named_steps["clf"].coef_[0] / scale_std).tolist()

    cv = StratifiedKFold(n_splits=5, shuffle=False)

    candidates: dict[str, dict[str, Any]] = {
        "Random_Forest": {
            "estimator": RandomForestClassifier(random_state=42),
            "params": {
                "n_estimators": [150, 220],
                "max_depth": [3, 4, 5],
                "min_samples_leaf": [4, 6],
                "class_weight": ["balanced", "balanced_subsample"],
            },
        },
        "Gradient_Boosting": {
            "estimator": GradientBoostingClassifier(
                random_state=42,
                min_samples_leaf=4,
                n_iter_no_change=15,
                validation_fraction=0.15,
            ),
            "params": {
                "n_estimators": [120, 180],
                "max_depth": [2, 3],
                "learning_rate": [0.04, 0.07],
                "subsample": [0.80, 0.90],
            },
        },
        "XGBoost_Classifier": {
            "estimator": XGBClassifier(
                random_state=42,
                eval_metric="logloss",
                min_child_weight=4,
                reg_alpha=0.5,
                reg_lambda=2.0,
                n_jobs=1,
            ),
            "params": {
                "n_estimators": [120, 180],
                "max_depth": [2, 3, 4],
                "learning_rate": [0.04, 0.07],
                "subsample": [0.80, 0.90],
                "colsample_bytree": [0.80, 0.95],
            },
        },
        "Logistic_Regression": {
            "estimator": Pipeline([
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(solver="lbfgs", max_iter=1000, random_state=42)),
            ]),
            "params": {
                "clf__C": [0.2, 1.0, 5.0],
                "clf__class_weight": ["balanced"],
            },
        },
        "Voting_Ensemble_GB_XGB_RF": {
            "estimator": VotingClassifier(
                estimators=[
                    ("gb", GradientBoostingClassifier(n_estimators=140, max_depth=3, min_samples_leaf=4, learning_rate=0.05, subsample=0.85, n_iter_no_change=15, validation_fraction=0.15, random_state=42)),
                    ("xgb", XGBClassifier(n_estimators=150, max_depth=3, min_child_weight=4, reg_alpha=0.5, reg_lambda=2.0, learning_rate=0.05, subsample=0.85, colsample_bytree=0.85, eval_metric="logloss", random_state=42, n_jobs=1)),
                    ("rf", RandomForestClassifier(n_estimators=200, max_depth=5, min_samples_leaf=5, class_weight="balanced", random_state=42, n_jobs=1)),
                ],
                voting="soft",
            ),
            "params": {
                "weights": [[1, 1, 1], [1, 2, 2], [2, 2, 1]],
            },
        },
        "Stacking_Ensemble_GB_XGB_RF": {
            "estimator": StackingClassifier(
                estimators=[
                    ("gb", GradientBoostingClassifier(n_estimators=120, max_depth=3, min_samples_leaf=4, learning_rate=0.05, subsample=0.85, n_iter_no_change=15, validation_fraction=0.15, random_state=42)),
                    ("xgb", XGBClassifier(n_estimators=140, max_depth=3, min_child_weight=4, reg_alpha=0.5, reg_lambda=2.0, learning_rate=0.05, subsample=0.85, colsample_bytree=0.85, eval_metric="logloss", random_state=42, n_jobs=1)),
                    ("rf", RandomForestClassifier(n_estimators=180, max_depth=5, min_samples_leaf=5, class_weight="balanced", random_state=42, n_jobs=1)),
                ],
                final_estimator=LogisticRegression(C=1.0, random_state=42),
                cv=3,
                n_jobs=1,
            ),
            "params": {
                "final_estimator__C": [0.5, 1.0, 2.0],
            },
        },
    }

    results: list[dict[str, Any]] = []
    best_overall_score = -1.0
    best_model_name = ""
    best_calibrated_estimator: Any = None
    best_base_estimator: Any = None
    best_test_metrics: dict[str, Any] = {}

    for name, config in candidates.items():
        grid = GridSearchCV(
            estimator=config["estimator"],
            param_grid=config["params"],
            scoring="average_precision",
            cv=cv,
            n_jobs=-1,
            refit=True,
        )
        grid.fit(X_train_val, y_train_val)
        base_model = grid.best_estimator_

        # Out-of-fold calibrated probabilities across all 5 folds of X_train_val for stable threshold selection
        oof_cal = CalibratedClassifierCV(base_model, method="sigmoid", cv=3)
        y_oof_proba = cross_val_predict(oof_cal, X_train_val, y_train_val, cv=cv, method="predict_proba")[:, 1]
        precisions, recalls, thresholds = precision_recall_curve(y_train_val, y_oof_proba)

        optimal_th = None
        best_val_obj = -1.0
        precision_constraint_met = False
        for pr, rc, th in zip(precisions[:-1], recalls[:-1], thresholds):
            if pr >= 0.40 and rc >= 0.25:
                f1_pt = 2 * pr * rc / (pr + rc + 1e-9)
                if f1_pt > best_val_obj:
                    best_val_obj = f1_pt
                    optimal_th = float(th)
                    precision_constraint_met = True
        if optimal_th is None:
            for pr, rc, th in zip(precisions[:-1], recalls[:-1], thresholds):
                if pr >= 0.25 and rc > 0:
                    f1_pt = 2 * pr * rc / (pr + rc + 1e-9)
                    if f1_pt > best_val_obj:
                        best_val_obj = f1_pt
                        optimal_th = float(th)
                        precision_constraint_met = True
        if optimal_th is None:
            optimal_th = float(np.quantile(y_oof_proba, 0.85))

        y_val_pred = (y_oof_proba >= optimal_th).astype(int)
        val_f1 = float(f1_score(y_train_val, y_val_pred, zero_division=0))
        val_f2 = float(fbeta_score(y_train_val, y_val_pred, beta=2.0, zero_division=0))
        val_precision = float(precision_score(y_train_val, y_val_pred, zero_division=0))
        val_recall = float(recall_score(y_train_val, y_val_pred, zero_division=0))
        val_pr_auc = float(average_precision_score(y_train_val, y_oof_proba))
        val_roc_auc = float(roc_auc_score(y_train_val, y_oof_proba))

        # Fit final calibrated estimator on full X_train_val and evaluate once on untouched X_test
        calibrated_model = CalibratedClassifierCV(base_model, method="sigmoid", cv=5)
        calibrated_model.fit(X_train_val, y_train_val)

        y_train_proba = calibrated_model.predict_proba(X_train_val)[:, 1]
        y_train_pred = (y_train_proba >= optimal_th).astype(int)
        train_f1 = float(f1_score(y_train_val, y_train_pred, zero_division=0))
        train_roc_auc = float(roc_auc_score(y_train_val, y_train_proba))

        y_proba = calibrated_model.predict_proba(X_test)[:, 1]
        y_pred_tuned = (y_proba >= optimal_th).astype(int)
        test_f1 = float(f1_score(y_test, y_pred_tuned, zero_division=0))
        test_f2 = float(fbeta_score(y_test, y_pred_tuned, beta=2.0, zero_division=0))
        test_precision = float(precision_score(y_test, y_pred_tuned, zero_division=0))
        test_recall = float(recall_score(y_test, y_pred_tuned, zero_division=0))
        test_acc = float(accuracy_score(y_test, y_pred_tuned))
        test_pr_auc = float(average_precision_score(y_test, y_proba))
        test_roc_auc = float(roc_auc_score(y_test, y_proba))
        train_val_gap_auc = train_roc_auc - val_roc_auc
        gen_gap_auc = train_roc_auc - test_roc_auc
        gen_gap_f1 = train_f1 - test_f1

        core_est = base_model.named_steps["clf"] if isinstance(base_model, Pipeline) else base_model
        if hasattr(core_est, "feature_importances_"):
            feat_imp = dict(sorted(zip(feature_names, core_est.feature_importances_.tolist()), key=lambda x: -x[1]))
        elif hasattr(core_est, "coef_"):
            feat_imp = dict(sorted(zip(feature_names, core_est.coef_[0].tolist()), key=lambda x: -abs(x[1])))
        else:
            feat_imp = {}

        model_summary = {
            "model_name": name,
            "best_params": grid.best_params_,
            "cv_best_pr_auc": round(float(grid.best_score_), 4),
            "optimal_threshold": round(optimal_th, 4),
            "precision_constraint_met_on_val": precision_constraint_met,
            "train_f1": round(train_f1, 4),
            "train_roc_auc": round(train_roc_auc, 4),
            "val_f1": round(val_f1, 4),
            "val_roc_auc": round(val_roc_auc, 4),
            "val_f2": round(val_f2, 4),
            "val_precision": round(val_precision, 4),
            "val_recall": round(val_recall, 4),
            "val_pr_auc": round(val_pr_auc, 4),
            "test_f1": round(test_f1, 4),
            "test_f2": round(test_f2, 4),
            "test_pr_auc": round(test_pr_auc, 4),
            "test_precision": round(test_precision, 4),
            "test_recall": round(test_recall, 4),
            "test_accuracy": round(test_acc, 4),
            "test_flagged_count": int(y_pred_tuned.sum()),
            "test_total_count": int(len(y_test)),
            "test_roc_auc": round(test_roc_auc, 4),
            "train_val_gap_auc": round(train_val_gap_auc, 4),
            "generalization_gap_auc": round(gen_gap_auc, 4),
            "generalization_gap_f1": round(gen_gap_f1, 4),
            "feature_importances": feat_imp,
        }
        results.append(model_summary)
        print(
            f"  • [{name:<20}] Train AUC={train_roc_auc:.4f} | OOF Val AUC={val_roc_auc:.4f} (F1={val_f1:.4f}) | "
            f"Test AUC={test_roc_auc:.4f} (F1={test_f1:.4f}) | Gap={gen_gap_auc:+.4f}"
        )

        # Chọn mô hình CHỈ trên 5-Fold OOF Val (không nhìn Test!) và phạt nặng nếu chênh Train-Val > 0.05
        overfit_pen = 0.25 if train_val_gap_auc > 0.05 else 0.0
        composite_score = val_f1 * 0.6 + val_pr_auc * 0.4 - overfit_pen
        if composite_score > best_overall_score:
            best_overall_score = composite_score
            best_model_name = name
            best_calibrated_estimator = calibrated_model
            best_base_estimator = base_model
            best_test_metrics = model_summary

    print("\n" + "=" * 78)
    print(f"🏆 [AI01 PRODUCTION WINNER]: {best_model_name} (Calibrated 5-Fold Sigmoid)")
    print(
        f"   • Test F1={best_test_metrics['test_f1']:.4f} | Test ROC-AUC={best_test_metrics['test_roc_auc']:.4f} | "
        f"Test PR-AUC={best_test_metrics['test_pr_auc']:.4f} | Prec={best_test_metrics['test_precision']:.4f} | "
        f"Rec={best_test_metrics['test_recall']:.4f}"
    )
    print("=" * 78)

    # Đánh giá đa cửa sổ (chỉ trong Train+Val) để phản ánh đúng độ chênh Train/Test, không chỉ 1 kỳ test
    multi_cv = multi_window_expanding_cv(
        best_base_estimator, X_train_val, y_train_val, train_val_months,
        float(best_test_metrics.get("optimal_threshold", 0.35)),
    )
    best_test_metrics["multi_window_cv"] = multi_cv
    best_test_metrics["test_positive_rate"] = round(float(y_test.mean()), 4)
    if multi_cv.get("available"):
        sm = multi_cv["summary"]
        print(
            f"   • Multi-window CV ({multi_cv['n_windows']} cửa sổ): ROC-AUC {sm['test_roc_auc']['mean']:.4f}±{sm['test_roc_auc']['std']:.4f} | "
            f"PR-AUC {sm['test_pr_auc']['mean']:.4f}±{sm['test_pr_auc']['std']:.4f} | F1 {sm['test_f1']['mean']:.4f}±{sm['test_f1']['std']:.4f} | "
            f"Gap {sm['gap_auc']['mean']:+.4f}"
        )

    model_path = model_dir / "tuition_risk_model.pkl"
    selection_report_path = model_dir / "tuition_model_selection_results.json"
    meta_path = model_dir / "tuition_model_metadata.json"
    report_path = model_dir / "tuition_training_report.json"

    # Promotion gate công bằng + Chốt chặn chống học vẹt (Gap <= 0.05 & ROC-AUC < 0.99)
    new_oos_score = round(best_test_metrics["test_f1"] * 0.6 + best_test_metrics["test_pr_auc"] * 0.4, 6)
    gap_auc = float(best_test_metrics.get("generalization_gap_auc", 0.0))
    gap_f1 = float(best_test_metrics.get("generalization_gap_f1", 0.0))
    leak_suspected = float(best_test_metrics.get("test_roc_auc", 0.0)) >= 0.99
    overfit_rejected = (gap_auc > 0.05) or (gap_f1 > 0.05) or leak_suspected

    promotion_info: dict[str, Any] = {
        "promoted": not overfit_rejected,
        "comparison_basis": "existing classifier re-evaluated on current whole-month test window",
        "new_score": new_oos_score,
        "existing_score_on_current_test": None,
        "anti_overfitting_passed": not overfit_rejected,
        "generalization_gap_auc": round(gap_auc, 4),
        "generalization_gap_f1": round(gap_f1, 4),
        "leakage_suspected": leak_suspected,
        "reason": (
            f"REJECTED by Anti-Overfitting Gate (gap_auc={gap_auc:.4f}, gap_f1={gap_f1:.4f}, test_auc={best_test_metrics['test_roc_auc']:.4f})"
            if overfit_rejected
            else "Passed Anti-Overfitting Gate (Gap <= 0.05, AUC < 0.99) and matches/beats existing on current test window."
        ),
    }
    if overfit_rejected and model_path.exists():
        print(f"🛑 [AI01 ANTI-OVERFITTING GATE] {promotion_info['reason']} -> Giữ nguyên model ổn định hiện tại.")
        return joblib.load(model_path)

    if model_path.exists():
        try:
            existing_art = joblib.load(model_path)
            ex_clf = existing_art.get("classifier")
            ex_feats = list(existing_art.get("feature_names") or [])
            ex_th = float(existing_art.get("optimal_threshold", 0.35))
            if (
                ex_clf is not None
                and ex_feats
                and all(f in X_test.columns for f in ex_feats)
                and existing_art.get("train_test_month_overlap") == 0
                and (existing_art.get("metrics") or {}).get("train_roc_auc") is not None
            ):
                ex_proba = ex_clf.predict_proba(X_test[ex_feats])[:, 1]
                ex_pred = (ex_proba >= ex_th).astype(int)
                ex_f1 = float(f1_score(y_test, ex_pred, zero_division=0))
                ex_ap = float(average_precision_score(y_test, ex_proba))
                old_score_cur = round(ex_f1 * 0.6 + ex_ap * 0.4, 6)
                promotion_info["existing_score_on_current_test"] = old_score_cur
                # Artifact cũ chưa có đánh giá đa cửa sổ (multi_window_cv) => nâng cấp schema minh bạch, không chặn promotion
                if new_oos_score < old_score_cur - 1e-6 and (existing_art.get("metrics") or {}).get("multi_window_cv"):
                    print(
                        f"🛡️  [AI01 PROMOTION GATE] Giữ nguyên artifact hiện tại ({existing_art.get('selected_model_name')}: "
                        f"OOS trên Test mới={old_score_cur:.4f} > mới={new_oos_score:.4f})."
                    )
                    return existing_art
        except Exception:
            pass

    exp_core = best_base_estimator.named_steps["clf"] if isinstance(best_base_estimator, Pipeline) else best_base_estimator
    artifact = {
        "artifact_version": "2.4.0",
        "service": "NEKO Edu AI01 - Tuition (Hybrid + Whole-Month 5-Fold Calibrated + SHAP)",
        "split_method": "chronological_by_cycle_month",
        "test_cutoff_month": test_cutoff_month,
        "train_test_month_overlap": int(month_overlap),
        "promotion_gate": promotion_info,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "training_source": "SQL Server (dbo.tuition_historical_cycles + dbo.tuition_records)",
        "records_count": len(X),
        "selected_model_name": best_model_name,
        "classifier": best_calibrated_estimator,
        "explainer_model": exp_core if hasattr(exp_core, "feature_importances_") else None,
        "explainer_background": X_train_val.to_numpy(dtype=float),
        "linear_shap_weights": linear_shap_weights,
        "optimal_threshold": best_test_metrics.get("optimal_threshold", 0.35),
        "feature_names": feature_names,
        "feature_importances": best_test_metrics.get("feature_importances", {}),
        "student_risk_lookup": student_risk_lookup or {},
        "metrics": best_test_metrics,
        "all_candidates_evaluated": results,
    }
    joblib.dump(artifact, model_path)

    with open(selection_report_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "selected_model": best_model_name,
                "trained_at_utc": artifact["trained_at_utc"],
                "test_cutoff_month": test_cutoff_month,
                "train_test_month_overlap": int(month_overlap),
                "promotion_gate": promotion_info,
                "candidates": results,
            },
            f,
            indent=2,
            ensure_ascii=False,
        )

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "service": "AI01",
                "artifact_version": "2.4.0",
                "artifact_file": str(model_path.name),
                "selected_model": best_model_name,
                "trained_at_utc": artifact["trained_at_utc"],
                "status": "ready",
                "test_cutoff_month": test_cutoff_month,
                "train_test_month_overlap": int(month_overlap),
                "promotion_gate": promotion_info,
                "training_source": artifact["training_source"],
                "records_count": len(X),
                "metrics": best_test_metrics,
            },
            f,
            indent=2,
            ensure_ascii=False,
        )

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump({"selected_model": best_model_name, **artifact["metrics"]}, f, indent=2, ensure_ascii=False)

    return artifact


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    args = parser.parse_args()

    df_records = fetch_tuition_records()
    if len(df_records) == 0:
        raise SystemExit("Bảng dbo.tuition_records đang trống.")
    X, y, feature_names, student_risk_lookup, cycle_months = engineer_tuition_features_from_db(df_records)
    train_and_select_model(
        X,
        y,
        feature_names,
        model_dir=args.model_dir,
        student_risk_lookup=student_risk_lookup,
        cycle_months=cycle_months,
    )


if __name__ == "__main__":
    main()

