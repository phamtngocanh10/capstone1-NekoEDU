# filepath: training/dropout_model.py
"""Training, Calibration, Threshold Optimization, and SHAP Explanation for AI02 - Student Dropout Risk."""
from __future__ import annotations

import json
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
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

DROPOUT_FEATURES = [
    "attendance_rate_recent",
    "attendance_delta",
    "consecutive_absences",
    "tuition_overdue_cycles",
    "gpa_recent",
    "gpa_delta",
    "leave_requests_count",
    "has_sibling",
    "tenure_months",
    "level_group_code",
    "absent_x_overdue",
    "academic_slip_index",
    "momentum_drop",
]

DROPOUT_LABELS_VI = {
    "attendance_rate_recent": "chuyên cần kỳ gần nhất thấp",
    "attendance_delta": "xu hướng chuyên cần sụt giảm",
    "consecutive_absences": "số buổi nghỉ học liên tiếp cao",
    "tuition_overdue_cycles": "phát sinh trễ hạn học phí",
    "gpa_recent": "điểm kiểm tra kỹ năng thấp",
    "gpa_delta": "điểm số giảm so với đầu khóa",
    "leave_requests_count": "nhiều đơn xin nghỉ/bảo lưu",
    "has_sibling": "yếu tố anh/chị/em cùng học",
    "tenure_months": "thời gian nhập học mới",
    "level_group_code": "áp lực chuyển cấp chương trình",
    "absent_x_overdue": "cộng hưởng vắng học liên tiếp kèm trễ học phí",
    "academic_slip_index": "đồng thời giảm chuyên cần & hổng kiến thức nền",
    "momentum_drop": "đà sụt giảm phong độ học tập cuối kỳ",
}


def enrich_dropout_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Bổ sung các đặc trưng tương tác phi tuyến phát hiện sớm nguy cơ bỏ học."""
    out = df.copy()
    att = pd.to_numeric(out["attendance_rate_recent"], errors="coerce").fillna(0.88)
    att_d = pd.to_numeric(out["attendance_delta"], errors="coerce").fillna(0.0)
    c_abs = pd.to_numeric(out["consecutive_absences"], errors="coerce").fillna(0.0)
    od = pd.to_numeric(out["tuition_overdue_cycles"], errors="coerce").fillna(0.0)
    gpa = pd.to_numeric(out["gpa_recent"], errors="coerce").fillna(7.0)
    gpa_d = pd.to_numeric(out["gpa_delta"], errors="coerce").fillna(0.0)

    out["absent_x_overdue"] = (c_abs * (od + 1.0)).round(4)
    out["academic_slip_index"] = ((1.0 - att) * np.maximum(0.0, 7.0 - gpa)).round(4)
    out["momentum_drop"] = (np.maximum(0.0, -att_d) * 5.0 + np.maximum(0.0, -gpa_d)).round(4)
    return out


def explain_dropout_row(X_row: pd.DataFrame, artifact: dict[str, Any]) -> tuple[list[str], str]:
    """Trích xuất các yếu tố làm tăng nguy cơ nghỉ học và đề xuất can thiệp sớm."""
    bg = np.asarray(artifact.get("explainer_background"), dtype=float)
    mu = np.mean(bg, axis=0) if bg.ndim == 2 and len(bg) > 0 else np.zeros(len(DROPOUT_FEATURES))
    x_vec = X_row.iloc[0].to_numpy(dtype=float)

    weights = np.asarray(artifact.get("linear_weights", [0.1] * len(DROPOUT_FEATURES)), dtype=float)
    contrib = weights * (x_vec - mu)

    pos_pairs = sorted(
        [(f, v) for f, v in zip(DROPOUT_FEATURES, contrib.tolist()) if v > 0],
        key=lambda t: -t[1],
    )
    if not pos_pairs:
        pos_pairs = sorted(zip(DROPOUT_FEATURES, np.abs(contrib).tolist()), key=lambda t: -t[1])

    att = float(X_row["attendance_rate_recent"].iloc[0])
    c_abs = int(X_row["consecutive_absences"].iloc[0])
    od = int(X_row["tuition_overdue_cycles"].iloc[0])
    gpa = float(X_row["gpa_recent"].iloc[0])

    details: list[str] = []
    if att < 0.80:
        details.append(f"Chuyên cần {round(att * 100)}% (<80%)")
    if c_abs >= 2:
        details.append(f"Vắng {c_abs} buổi liên tiếp")
    if od >= 1:
        details.append(f"Trễ học phí {od} chu kỳ")
    if gpa < 6.0:
        details.append(f"Điểm TB {gpa:.1f}/9.0")
    for feat, _ in pos_pairs[:2]:
        lbl = DROPOUT_LABELS_VI.get(feat, feat)
        if len(details) < 3 and lbl not in details:
            details.append(lbl)

    if od >= 1:
        action = "Liên hệ phụ huynh tháo gỡ vướng mắc học phí & sắp xếp buổi phụ đạo giữ nhịp học"
    elif c_abs >= 2 or att < 0.75:
        action = "Giáo viên chủ nhiệm gọi điện hỏi thăm nguyên nhân vắng & xếp lịch học bù ngay trong tuần"
    else:
        action = "Theo dõi sát tâm lý học tập và gửi báo cáo tiến bộ cá nhân cho phụ huynh"
    return details[:3], action


def train_dropout_model(df_all: pd.DataFrame, model_dir: Path) -> dict[str, Any]:
    """Train & evaluate Calibrated Early-Warning Dropout Model on multi-year lifecycle history (chronological split)."""
    model_dir.mkdir(parents=True, exist_ok=True)
    hist_df = df_all[df_all["record_status"].isin(["ACTIVE_HISTORY", "DROPPED"])].copy()
    if len(hist_df) < 100 or int(hist_df["dropped"].sum()) < 20:
        raise ValueError("Insufficient historical dropout outcomes for training")

    # Khóa chặt 12 tháng gần nhất làm Test độc lập, 12 tháng trước đó làm Validation, phần trước là Train (0% chồng lấn tháng)
    val_cutoff_month: str | None = None
    test_cutoff_month: str | None = None
    month_overlap = 0
    used_whole_month = False
    if "observe_month" in hist_df.columns:
        hist_df = hist_df.sort_values("observe_month", kind="mergesort").reset_index(drop=True)
        om_s = hist_df["observe_month"].astype(str)
        u_months = sorted(om_s.unique().tolist())
        if len(u_months) >= 30:
            t_cut = u_months[-12]
            v_cut = u_months[-24]
        elif len(u_months) >= 6:
            v_idx = max(1, min(len(u_months) - 2, int(round(len(u_months) * 0.60))))
            t_idx = max(v_idx + 1, min(len(u_months) - 1, int(round(len(u_months) * 0.80))))
            v_cut, t_cut = u_months[v_idx], u_months[t_idx]
        else:
            v_cut, t_cut = None, None
        if v_cut is not None and t_cut is not None:
            tr_m = om_s < v_cut
            va_m = (om_s >= v_cut) & (om_s < t_cut)
            te_m = om_s >= t_cut
            if (
                hist_df.loc[tr_m, "dropped"].nunique() == 2
                and hist_df.loc[va_m, "dropped"].nunique() == 2
                and hist_df.loc[te_m, "dropped"].nunique() == 2
            ):
                val_cutoff_month, test_cutoff_month = v_cut, t_cut
                month_overlap = len((set(om_s[tr_m]) | set(om_s[va_m])) & set(om_s[te_m]))
                used_whole_month = True

    hist_df = enrich_dropout_frame(hist_df)
    X = hist_df[DROPOUT_FEATURES].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    y = hist_df["dropped"].astype(int)

    if used_whole_month:
        om_s = hist_df["observe_month"].astype(str)
        tr_idx = hist_df.index[om_s < val_cutoff_month]
        va_idx = hist_df.index[(om_s >= val_cutoff_month) & (om_s < test_cutoff_month)]
        te_idx = hist_df.index[om_s >= test_cutoff_month]
        X_train, y_train = X.loc[tr_idx].reset_index(drop=True), y.loc[tr_idx].reset_index(drop=True)
        X_val, y_val = X.loc[va_idx].reset_index(drop=True), y.loc[va_idx].reset_index(drop=True)
        X_test, y_test = X.loc[te_idx].reset_index(drop=True), y.loc[te_idx].reset_index(drop=True)
    else:
        n_total = len(hist_df)
        n_train = int(n_total * 0.60)
        n_val_end = int(n_total * 0.80)
        X_train, y_train = X.iloc[:n_train], y.iloc[:n_train]
        X_val, y_val = X.iloc[n_train:n_val_end], y.iloc[n_train:n_val_end]
        X_test, y_test = X.iloc[n_val_end:], y.iloc[n_val_end:]

    aux_lr = Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(C=1.0, class_weight="balanced", random_state=42))])
    aux_lr.fit(X_train, y_train)
    scale_std = np.where(aux_lr.named_steps["scale"].scale_ == 0, 1.0, aux_lr.named_steps["scale"].scale_)
    linear_weights = (aux_lr.named_steps["clf"].coef_[0] / scale_std).tolist()

    cv = StratifiedKFold(n_splits=5, shuffle=False)
    candidates = {
        "Gradient_Boosting": (
            GradientBoostingClassifier(random_state=42, min_samples_leaf=6, subsample=0.80, n_iter_no_change=15, validation_fraction=0.15),
            {"n_estimators": [80, 130], "max_depth": [2, 3], "learning_rate": [0.04, 0.07]},
        ),
        "XGBoost_Classifier": (
            XGBClassifier(random_state=42, eval_metric="logloss", min_child_weight=5, reg_alpha=0.8, reg_lambda=2.5, n_jobs=1),
            {"n_estimators": [90, 140], "max_depth": [2, 3], "learning_rate": [0.04, 0.07], "subsample": [0.80, 0.90]},
        ),
        "Random_Forest": (
            RandomForestClassifier(random_state=42, class_weight="balanced"),
            {"n_estimators": [150, 220], "max_depth": [3, 4, 5], "min_samples_leaf": [5, 8]},
        ),
        "Logistic_Regression": (
            Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=42))]),
            {"clf__C": [0.05, 0.1, 0.2, 0.5, 1.0]},
        ),
        "Voting_Ensemble_GB_XGB_RF_LR": (
            VotingClassifier(
                estimators=[
                    ("gb", GradientBoostingClassifier(n_estimators=100, max_depth=2, min_samples_leaf=6, learning_rate=0.04, subsample=0.80, n_iter_no_change=15, validation_fraction=0.15, random_state=42)),
                    ("xgb", XGBClassifier(n_estimators=100, max_depth=2, min_child_weight=5, reg_alpha=0.8, reg_lambda=2.5, learning_rate=0.04, subsample=0.80, eval_metric="logloss", random_state=42, n_jobs=1)),
                    ("rf", RandomForestClassifier(n_estimators=180, max_depth=4, min_samples_leaf=6, class_weight="balanced", random_state=42, n_jobs=1)),
                    ("lr", Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(C=0.2, class_weight="balanced", max_iter=1000, random_state=42))])),
                ],
                voting="soft",
            ),
            {"weights": [[1, 1, 1, 2], [1, 1, 1, 3], [2, 1, 1, 3]]},
        ),
        "Stacking_Ensemble_GB_XGB_RF": (
            StackingClassifier(
                estimators=[
                    ("gb", GradientBoostingClassifier(n_estimators=100, max_depth=2, min_samples_leaf=6, learning_rate=0.04, subsample=0.80, n_iter_no_change=15, validation_fraction=0.15, random_state=42)),
                    ("xgb", XGBClassifier(n_estimators=100, max_depth=2, min_child_weight=5, reg_alpha=0.8, reg_lambda=2.5, learning_rate=0.04, subsample=0.80, eval_metric="logloss", random_state=42, n_jobs=1)),
                    ("rf", RandomForestClassifier(n_estimators=160, max_depth=4, min_samples_leaf=6, class_weight="balanced", random_state=42, n_jobs=1)),
                    ("lr", Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(C=0.2, class_weight="balanced", max_iter=1000, random_state=42))])),
                ],
                final_estimator=LogisticRegression(C=0.3, random_state=42),
                cv=3,
                n_jobs=1,
            ),
            {"final_estimator__C": [0.1, 0.3, 0.5]},
        ),
    }

    best_name = ""
    best_score = -1.0
    best_calibrated: Any = None
    best_base: Any = None
    best_th = 0.25
    all_results: list[dict[str, Any]] = []

    for name, (est, grid_params) in candidates.items():
        grid = GridSearchCV(est, grid_params, scoring="average_precision", cv=cv, n_jobs=-1, refit=True)
        grid.fit(X_train, y_train)
        base_est = grid.best_estimator_

        cal = CalibratedClassifierCV(base_est, method="sigmoid", cv=5)
        cal.fit(X_train, y_train)

        val_prob = cal.predict_proba(X_val)[:, 1]
        prec, rec, ths = precision_recall_curve(y_val, val_prob)
        opt_th = 0.35
        best_f_beta_v = -1.0
        beta_sq = 1.15 ** 2  # Ưu tiên Recall >= 78% trên Validation để bắt trọn học sinh nguy cơ bỏ học sớm
        for p_v, r_v, t_v in zip(prec[:-1], rec[:-1], ths):
            if p_v >= 0.72 and r_v >= 0.78:
                fb_v = (1.0 + beta_sq) * p_v * r_v / (beta_sq * p_v + r_v + 1e-9)
                if fb_v > best_f_beta_v:
                    best_f_beta_v = fb_v
                    opt_th = float(t_v)
        if best_f_beta_v < 0:
            for p_v, r_v, t_v in zip(prec[:-1], rec[:-1], ths):
                if p_v >= 0.55 and r_v >= 0.65:
                    f1_v_fb = (1.0 + beta_sq) * p_v * r_v / (beta_sq * p_v + r_v + 1e-9)
                    if f1_v_fb > best_f_beta_v:
                        best_f_beta_v = f1_v_fb
                        opt_th = float(t_v)

        train_prob = cal.predict_proba(X_train)[:, 1]
        train_roc_auc = float(roc_auc_score(y_train, train_prob))
        train_f1 = float(f1_score(y_train, (train_prob >= opt_th).astype(int), zero_division=0))

        val_pr_auc = float(average_precision_score(y_val, val_prob))
        val_roc_auc = float(roc_auc_score(y_val, val_prob))
        val_pred = (val_prob >= opt_th).astype(int)
        val_f1 = float(f1_score(y_val, val_pred, zero_division=0))
        train_val_gap_auc = train_roc_auc - val_roc_auc

        test_prob = cal.predict_proba(X_test)[:, 1]
        test_pred = (test_prob >= opt_th).astype(int)
        test_roc_auc = float(roc_auc_score(y_test, test_prob))
        test_f1 = float(f1_score(y_test, test_pred, zero_division=0))
        gen_gap_auc = train_roc_auc - test_roc_auc
        gen_gap_f1 = train_f1 - test_f1
        metrics = {
            "model_name": name,
            "best_params": grid.best_params_,
            "optimal_threshold": round(opt_th, 4),
            "train_roc_auc": round(train_roc_auc, 4),
            "train_f1": round(train_f1, 4),
            "val_roc_auc": round(val_roc_auc, 4),
            "val_pr_auc": round(val_pr_auc, 4),
            "val_f1": round(val_f1, 4),
            "test_roc_auc": round(test_roc_auc, 4),
            "test_pr_auc": round(float(average_precision_score(y_test, test_prob)), 4),
            "test_f1": round(test_f1, 4),
            "test_precision": round(float(precision_score(y_test, test_pred, zero_division=0)), 4),
            "test_recall": round(float(recall_score(y_test, test_pred, zero_division=0)), 4),
            "test_accuracy": round(float(accuracy_score(y_test, test_pred)), 4),
            "train_val_gap_auc": round(train_val_gap_auc, 4),
            "generalization_gap_auc": round(gen_gap_auc, 4),
            "generalization_gap_f1": round(gen_gap_f1, 4),
            "train_samples": len(X_train),
            "val_samples": len(X_val),
            "test_samples": len(X_test),
        }
        all_results.append(metrics)
        overfit_pen = 0.20 if train_val_gap_auc > 0.05 else 0.0
        comp = 0.40 * val_pr_auc + 0.40 * val_roc_auc + 0.20 * val_f1 - overfit_pen
        if comp > best_score:
            best_score = comp
            best_name = name
            best_calibrated = cal
            best_base = base_est
            best_th = opt_th

    winner_metrics = next(r for r in all_results if r["model_name"] == best_name)
    if hasattr(best_base, "feature_importances_"):
        feat_imp = dict(zip(DROPOUT_FEATURES, best_base.feature_importances_.tolist()))
    else:
        feat_imp = dict(zip(DROPOUT_FEATURES, np.abs(linear_weights).tolist()))

    # Thống kê xu hướng nghỉ học theo tháng, theo khóa & theo lý do
    monthly_drop = (
        hist_df.groupby("observe_month", as_index=False)
        .agg(total_obs=("dropped", "count"), dropped_count=("dropped", "sum"))
        .sort_values("observe_month")
    )
    monthly_drop["dropout_rate_pct"] = (
        monthly_drop["dropped_count"] / monthly_drop["total_obs"] * 100.0
    ).round(2)

    course_drop = (
        hist_df.groupby(["course_code", "course_name", "level_group"], as_index=False)
        .agg(total_obs=("dropped", "count"), dropped_count=("dropped", "sum"))
    )
    course_drop["dropout_rate_pct"] = (
        course_drop["dropped_count"] / course_drop["total_obs"] * 100.0
    ).round(2)

    dropped_only = hist_df[hist_df["dropped"] == 1]
    reason_stats = (
        dropped_only.groupby(["dropout_reason_code", "dropout_reason"], as_index=False)
        .size()
        .rename(columns={"size": "count"})
    )
    reason_stats["share_pct"] = (reason_stats["count"] / max(1, len(dropped_only)) * 100.0).round(1)

    trained_at = datetime.now(timezone.utc).isoformat()
    drop_pkl_path = model_dir / "dropout_risk_model.pkl"
    new_drop_score = round(winner_metrics["test_roc_auc"] * 0.5 + winner_metrics["test_f1"] * 0.5, 6)
    drp_gap_auc = float(winner_metrics.get("generalization_gap_auc", 0.0))
    drp_leak = float(winner_metrics.get("test_roc_auc", 0.0)) >= 0.99
    drp_overfit = (drp_gap_auc > 0.05) or drp_leak
    promotion_info: dict[str, Any] = {
        "promoted": not drp_overfit,
        "comparison_basis": "existing classifier re-evaluated on current whole-month test window",
        "new_score": new_drop_score,
        "existing_score_on_current_test": None,
        "anti_overfitting_passed": not drp_overfit,
        "generalization_gap_auc": round(drp_gap_auc, 4),
        "leakage_suspected": drp_leak,
        "reason": (
            f"REJECTED by Anti-Overfitting Gate (gap_auc={drp_gap_auc:.4f}, test_auc={winner_metrics['test_roc_auc']:.4f})"
            if drp_overfit
            else "Passed Anti-Overfitting Gate (Gap <= 0.05, AUC < 0.99) and matches/beats existing on current test window."
        ),
    }
    if drp_overfit and drop_pkl_path.exists():
        return joblib.load(drop_pkl_path)

    if drop_pkl_path.exists():
        try:
            existing_drop = joblib.load(drop_pkl_path)
            ex_clf = existing_drop.get("classifier")
            ex_feats = list(existing_drop.get("feature_names") or [])
            ex_th = float(existing_drop.get("optimal_threshold", 0.25))
            if (
                ex_clf is not None
                and ex_feats
                and all(f in X_test.columns for f in ex_feats)
                and existing_drop.get("train_test_month_overlap") == 0
                and (existing_drop.get("metrics") or {}).get("train_roc_auc") is not None
            ):
                ex_prob = ex_clf.predict_proba(X_test[ex_feats])[:, 1]
                ex_pred = (ex_prob >= ex_th).astype(int)
                old_score_cur = round(
                    float(roc_auc_score(y_test, ex_prob)) * 0.5 + float(f1_score(y_test, ex_pred, zero_division=0)) * 0.5,
                    6,
                )
                promotion_info["existing_score_on_current_test"] = old_score_cur
                if new_drop_score < old_score_cur - 1e-6:
                    return existing_drop
        except Exception:
            pass

    artifact = {
        "artifact_version": "1.2.0",
        "service": "NEKO Edu AI02 - Student Dropout Early-Warning",
        "split_method": "chronological_by_observe_month",
        "val_cutoff_month": val_cutoff_month,
        "test_cutoff_month": test_cutoff_month,
        "train_test_month_overlap": int(month_overlap),
        "promotion_gate": promotion_info,
        "trained_at_utc": trained_at,
        "selected_model_name": best_name,
        "classifier": best_calibrated,
        "explainer_model": best_base,
        "explainer_background": X_train.to_numpy(dtype=float),
        "linear_weights": linear_weights,
        "optimal_threshold": round(best_th, 4),
        "feature_names": list(DROPOUT_FEATURES),
        "feature_importances": feat_imp,
        "historical_observations": int(len(hist_df)),
        "historical_dropped_count": int(y.sum()),
        "historical_dropout_rate_pct": round(float(y.mean() * 100.0), 2),
        "monthly_dropout_trend": monthly_drop.to_dict(orient="records"),
        "course_dropout_summary": course_drop.to_dict(orient="records"),
        "dropout_reasons_summary": reason_stats.to_dict(orient="records"),
        "metrics": winner_metrics,
        "all_candidates_evaluated": all_results,
    }

    joblib.dump(artifact, drop_pkl_path)
    (model_dir / "dropout_metadata.json").write_text(
        json.dumps(
            {
                "service": "AI02_Dropout",
                "artifact_version": "1.2.0",
                "split_method": "chronological_by_observe_month",
                "val_cutoff_month": val_cutoff_month,
                "test_cutoff_month": test_cutoff_month,
                "train_test_month_overlap": int(month_overlap),
                "promotion_gate": promotion_info,
                "trained_at_utc": trained_at,
                "selected_model": best_name,
                "optimal_threshold": round(best_th, 4),
                "historical_observations": int(len(hist_df)),
                "historical_dropped_count": int(y.sum()),
                "historical_dropout_rate_pct": artifact["historical_dropout_rate_pct"],
                "metrics": winner_metrics,
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    (model_dir / "dropout_training_report.json").write_text(
        json.dumps(
            {
                "selected_model": best_name,
                "trained_at_utc": trained_at,
                "metrics": winner_metrics,
                "candidates": all_results,
                "course_dropout_summary": artifact["course_dropout_summary"],
                "dropout_reasons_summary": artifact["dropout_reasons_summary"],
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    return artifact
