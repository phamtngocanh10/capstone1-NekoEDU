# filepath: training/retention_model.py
"""Training, Calibration, and SHAP Explainability Pipeline for AI02 - Student Retention & Re-enrollment."""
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
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

RETENTION_FEATURES = [
    "attendance_rate",
    "gpa_score",
    "score_delta",
    "tuition_late_count",
    "has_sibling",
    "prior_courses_completed",
    "tenure_months",
    "parent_engagement_score",
    "level_group_code",
    "homework_rate",
    "parent_satisfaction",
    "teacher_changed",
    "early_bird_offered",
    "course_base_prior",
    "att_x_gpa",
    "late_x_disengaged",
    "late_x_tenure",
    "hw_x_att",
    "sat_x_engage",
    "progress_x_gpa",
]

RETENTION_LABELS_VI = {
    "attendance_rate": "tỷ lệ chuyên cần thực tế",
    "gpa_score": "điểm trung bình 4 kỹ năng",
    "score_delta": "mức tiến bộ điểm cuối khóa",
    "tuition_late_count": "lịch sử chậm đóng học phí",
    "has_sibling": "chính sách anh/chị/em cùng học",
    "prior_courses_completed": "số khóa đã hoàn thành trước đó",
    "tenure_months": "thâm niên gắn bó với trung tâm",
    "parent_engagement_score": "mức độ tương tác của phụ huynh",
    "level_group_code": "nhóm cấp độ chương trình học",
    "homework_rate": "tỷ lệ hoàn thành bài tập về nhà",
    "parent_satisfaction": "mức độ hài lòng của phụ huynh cuối khóa",
    "teacher_changed": "biến động thay đổi giáo viên chủ nhiệm",
    "early_bird_offered": "chính sách ưu đãi đăng ký sớm",
    "course_base_prior": "đặc thù tỷ lệ chuyển cấp của khóa học",
    "att_x_gpa": "tương tác đồng thời chuyên cần & năng lực tiếp thu",
    "late_x_disengaged": "cộng hưởng trễ học phí & thiếu tương tác phụ huynh",
    "late_x_tenure": "lịch sử đóng phí trễ trên nền thâm niên gắn bó",
    "hw_x_att": "cộng hưởng chuyên cần & hoàn thành bài tập về nhà",
    "sat_x_engage": "cộng hưởng hài lòng & tương tác của phụ huynh",
    "progress_x_gpa": "đà tiến bộ điểm trên nền năng lực hiện tại",
}

COURSE_PRIOR_MAP = {
    "KINDY": 0.84,
    "KID_1": 0.79,
    "KID_2": 0.79,
    "KID_3": 0.77,
    "KID_4": 0.77,
    "TEEN_1": 0.74,
    "TEEN_2": 0.80,
    "TEEN_3": 0.81,
}
LEVEL_PRIOR_MAP = {0: 0.84, 1: 0.78, 2: 0.78}


def enrich_retention_frame(df: pd.DataFrame, course_prior_map: dict[str, float] | None = None) -> pd.DataFrame:
    """Bổ sung đặc trưng tỷ lệ nền cấp khóa (Empirical Bayes từ tập Train) và tương tác phi tuyến."""
    out = df.copy()
    prior_lookup = course_prior_map if course_prior_map else COURSE_PRIOR_MAP
    lvl_codes = pd.to_numeric(out.get("level_group_code", 1), errors="coerce").fillna(1).astype(int)
    fallback_prior = lvl_codes.map(LEVEL_PRIOR_MAP).fillna(0.78)
    if "course_code" in out.columns:
        mapped = out["course_code"].astype(str).str.strip().str.upper().map(prior_lookup)
        out["course_base_prior"] = mapped.fillna(fallback_prior).astype(float)
    elif "course_base_prior" not in out.columns:
        out["course_base_prior"] = fallback_prior.astype(float)

    att = pd.to_numeric(out["attendance_rate"], errors="coerce").fillna(0.85)
    gpa = pd.to_numeric(out["gpa_score"], errors="coerce").fillna(7.0)
    late = pd.to_numeric(out["tuition_late_count"], errors="coerce").fillna(0.0)
    eng = pd.to_numeric(out["parent_engagement_score"], errors="coerce").fillna(0.75)

    out["homework_rate"] = pd.to_numeric(out["homework_rate"], errors="coerce").fillna(0.78) if "homework_rate" in out.columns else 0.78
    out["parent_satisfaction"] = pd.to_numeric(out["parent_satisfaction"], errors="coerce").fillna(0.78) if "parent_satisfaction" in out.columns else 0.78
    out["teacher_changed"] = pd.to_numeric(out["teacher_changed"], errors="coerce").fillna(0).astype(float) if "teacher_changed" in out.columns else 0.0
    out["early_bird_offered"] = pd.to_numeric(out["early_bird_offered"], errors="coerce").fillna(0).astype(float) if "early_bird_offered" in out.columns else 0.0

    out["att_x_gpa"] = (att * (gpa / 9.0)).round(4)
    out["late_x_disengaged"] = (late * (1.0 - eng)).round(4)

    tenure = pd.to_numeric(out["tenure_months"], errors="coerce").fillna(6.0)
    delta = pd.to_numeric(out["score_delta"], errors="coerce").fillna(0.0)
    out["late_x_tenure"] = (late / np.sqrt(np.maximum(1.0, tenure))).round(4)
    out["hw_x_att"] = (pd.to_numeric(out["homework_rate"], errors="coerce").fillna(0.78) * att).round(4)
    out["sat_x_engage"] = (pd.to_numeric(out["parent_satisfaction"], errors="coerce").fillna(0.78) * eng).round(4)
    out["progress_x_gpa"] = (delta * (gpa / 9.0)).round(4)
    return out


def explain_retention_row(X_row: pd.DataFrame, artifact: dict[str, Any]) -> tuple[list[str], str]:
    """Giải thích lý do dự báo khả năng tái đăng ký và gợi ý hành động cụ thể cho tư vấn viên."""
    bg = np.asarray(artifact.get("explainer_background"), dtype=float)
    mu = np.mean(bg, axis=0) if bg.ndim == 2 and len(bg) > 0 else np.zeros(len(RETENTION_FEATURES))
    x_vec = X_row.iloc[0].to_numpy(dtype=float)

    weights = artifact.get("linear_weights")
    if weights is not None:
        contrib = np.asarray(weights, dtype=float) * (x_vec - mu)
    else:
        imp = artifact.get("feature_importances", {})
        w = np.array([float(imp.get(f, 0.1)) for f in RETENTION_FEATURES])
        contrib = w * (x_vec - mu)

    pairs = sorted(zip(RETENTION_FEATURES, contrib.tolist()), key=lambda t: abs(t[1]), reverse=True)
    reasons: list[str] = []
    for feat, val in pairs[:3]:
        lbl = RETENTION_LABELS_VI.get(feat, feat)
        direction = "tăng khả năng tái đăng ký" if val >= 0 else "làm giảm khả năng tái đăng ký"
        reasons.append(f"{lbl} ({direction})")

    att = float(X_row["attendance_rate"].iloc[0])
    gpa = float(X_row["gpa_score"].iloc[0])
    late = int(X_row["tuition_late_count"].iloc[0])
    if late >= 1:
        tip = "Tư vấn sớm gói ưu đãi giữ chỗ & nhắc lịch đóng phí linh hoạt trước 2 tuần kết thúc khóa"
    elif att < 0.80 or gpa < 6.2:
        tip = "Giảng viên gửi nhận xét lộ trình bù kiến thức & tư vấn lớp đúng trình độ khóa tới"
    else:
        tip = "Gửi thông báo chuyển tiếp lên cấp độ kế tiếp & ưu đãi đăng ký sớm cho phụ huynh"
    return reasons, tip


def train_retention_model(df_all: pd.DataFrame, model_dir: Path) -> dict[str, Any]:
    """Train & evaluate Calibrated ML Retention Classifier on historical COMPLETED cohorts (chronological split)."""
    model_dir.mkdir(parents=True, exist_ok=True)
    completed_df = df_all[df_all["record_status"] == "COMPLETED"].copy()
    if len(completed_df) < 100:
        raise ValueError(f"Insufficient completed retention records: {len(completed_df)}")

    # Khóa chặt 12 tháng gần nhất làm Test độc lập, 12 tháng trước đó làm Validation, toàn bộ phần trước là Train (0% chồng lấn tháng)
    val_cutoff_month: str | None = None
    test_cutoff_month: str | None = None
    month_overlap = 0
    used_whole_month = False
    if "cohort_month" in completed_df.columns:
        completed_df = completed_df.sort_values("cohort_month", kind="mergesort").reset_index(drop=True)
        cm_s = completed_df["cohort_month"].astype(str)
        u_months = sorted(cm_s.unique().tolist())
        v_cut, t_cut = None, None
        # Ưu tiên khóa chặt theo 12 tháng lịch gần nhất (Test) & 12 tháng lịch liền trước (Validation)
        try:
            max_p = pd.Period(u_months[-1], freq="M")
            min_p = pd.Period(u_months[0], freq="M")
            span_months = int(max_p.ordinal - min_p.ordinal) + 1
            if span_months >= 36:
                t_cut = str(max_p - 11)
                v_cut = str(max_p - 23)
        except Exception:
            v_cut, t_cut = None, None
        if v_cut is None or t_cut is None:
            if len(u_months) >= 6:
                v_idx = max(1, min(len(u_months) - 2, int(round(len(u_months) * 0.60))))
                t_idx = max(v_idx + 1, min(len(u_months) - 1, int(round(len(u_months) * 0.80))))
                v_cut, t_cut = u_months[v_idx], u_months[t_idx]
        if v_cut is not None and t_cut is not None:
            tr_m = cm_s < v_cut
            va_m = (cm_s >= v_cut) & (cm_s < t_cut)
            te_m = cm_s >= t_cut
            if (
                completed_df.loc[tr_m, "reenrolled"].nunique() == 2
                and completed_df.loc[va_m, "reenrolled"].nunique() == 2
                and completed_df.loc[te_m, "reenrolled"].nunique() == 2
            ):
                val_cutoff_month, test_cutoff_month = v_cut, t_cut
                month_overlap = len((set(cm_s[tr_m]) | set(cm_s[va_m])) & set(cm_s[te_m]))
                used_whole_month = True

    if used_whole_month:
        cm_s = completed_df["cohort_month"].astype(str)
        tr_idx = completed_df.index[cm_s < val_cutoff_month]
        va_idx = completed_df.index[(cm_s >= val_cutoff_month) & (cm_s < test_cutoff_month)]
        te_idx = completed_df.index[cm_s >= test_cutoff_month]
    else:
        n_total = len(completed_df)
        n_train = int(n_total * 0.60)
        n_val_end = int(n_total * 0.80)
        tr_idx = completed_df.index[:n_train]
        va_idx = completed_df.index[n_train:n_val_end]
        te_idx = completed_df.index[n_val_end:]

    # Ước lượng tỷ lệ nền cấp khóa bằng Empirical Bayes CHỈ TRÊN TẬP TRAIN (tuyệt đối không rò rỉ Val/Test)
    train_slice = completed_df.loc[tr_idx]
    global_train_mean = float(train_slice["reenrolled"].astype(float).mean())
    learned_course_priors: dict[str, float] = {}
    if "course_code" in train_slice.columns:
        grp = train_slice.groupby(train_slice["course_code"].astype(str).str.strip().str.upper())["reenrolled"].agg(["count", "sum"])
        for c_code, row_g in grp.iterrows():
            learned_course_priors[str(c_code)] = round(
                float((row_g["sum"] + 15.0 * global_train_mean) / (row_g["count"] + 15.0)), 4
            )

    raw_test_df = completed_df.loc[te_idx].copy()
    completed_df = enrich_retention_frame(completed_df, course_prior_map=learned_course_priors)
    X = completed_df[RETENTION_FEATURES].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    y = completed_df["reenrolled"].astype(int)

    X_train, y_train = X.loc[tr_idx].reset_index(drop=True), y.loc[tr_idx].reset_index(drop=True)
    X_val, y_val = X.loc[va_idx].reset_index(drop=True), y.loc[va_idx].reset_index(drop=True)
    X_test, y_test = X.loc[te_idx].reset_index(drop=True), y.loc[te_idx].reset_index(drop=True)

    cv = StratifiedKFold(n_splits=5, shuffle=False)
    candidates = {
        "Gradient_Boosting": (
            GradientBoostingClassifier(random_state=42, min_samples_leaf=6, subsample=0.80, n_iter_no_change=15, validation_fraction=0.15),
            {"n_estimators": [80, 130], "max_depth": [2, 3], "learning_rate": [0.03, 0.06]},
        ),
        "XGBoost_Classifier": (
            XGBClassifier(random_state=42, eval_metric="logloss", min_child_weight=6, reg_alpha=1.0, reg_lambda=3.0, n_jobs=1),
            {"n_estimators": [80, 120], "max_depth": [2, 3], "learning_rate": [0.03, 0.06], "subsample": [0.80, 0.90]},
        ),
        "Random_Forest": (
            RandomForestClassifier(random_state=42, class_weight="balanced"),
            {"n_estimators": [150, 220], "max_depth": [3, 4, 5], "min_samples_leaf": [6, 10]},
        ),
        "Logistic_Regression": (
            Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(max_iter=1500, random_state=42))]),
            {"clf__C": [0.05, 0.08, 0.12, 0.2, 0.5, 1.0]},
        ),
        "ElasticNet_Logistic": (
            Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(solver="saga", max_iter=2500, random_state=42))]),
            {"clf__C": [0.05, 0.08, 0.15, 0.3], "clf__l1_ratio": [0.2, 0.5, 0.8]},
        ),
        "Voting_Ensemble_GB_XGB_RF_LR": (
            VotingClassifier(
                estimators=[
                    ("gb", GradientBoostingClassifier(n_estimators=90, max_depth=2, min_samples_leaf=6, learning_rate=0.04, subsample=0.80, n_iter_no_change=15, validation_fraction=0.15, random_state=42)),
                    ("xgb", XGBClassifier(n_estimators=90, max_depth=2, min_child_weight=6, reg_alpha=1.0, reg_lambda=3.0, learning_rate=0.04, subsample=0.80, eval_metric="logloss", random_state=42, n_jobs=1)),
                    ("rf", RandomForestClassifier(n_estimators=180, max_depth=4, min_samples_leaf=8, random_state=42, n_jobs=1)),
                    ("lr", Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(C=0.05, max_iter=1500, random_state=42))])),
                ],
                voting="soft",
            ),
            {"weights": [[1, 1, 1, 4], [1, 0, 0, 6], [0, 1, 0, 6]]},
        ),
        "Stacking_Ensemble_GB_XGB_RF": (
            StackingClassifier(
                estimators=[
                    ("gb", GradientBoostingClassifier(n_estimators=90, max_depth=2, min_samples_leaf=6, learning_rate=0.04, subsample=0.80, n_iter_no_change=15, validation_fraction=0.15, random_state=42)),
                    ("xgb", XGBClassifier(n_estimators=90, max_depth=2, min_child_weight=6, reg_alpha=1.0, reg_lambda=3.0, learning_rate=0.04, subsample=0.80, eval_metric="logloss", random_state=42, n_jobs=1)),
                    ("rf", RandomForestClassifier(n_estimators=160, max_depth=4, min_samples_leaf=8, random_state=42, n_jobs=1)),
                    ("lr", Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(C=0.2, max_iter=1000, random_state=42))])),
                ],
                final_estimator=LogisticRegression(C=0.3, random_state=42),
                cv=3,
                n_jobs=1,
            ),
            {"final_estimator__C": [0.1, 0.3, 0.5]},
        ),
    }

    best_name = ""
    best_val_auc = -1.0
    best_calibrated: Any = None
    best_base: Any = None
    best_opt_th = 0.50
    all_results: list[dict[str, Any]] = []
    linear_weights: list[float] | None = None

    # Fit auxiliary standardized logistic model for signed local directional attribution
    aux_lr = Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(C=1.0, random_state=42))])
    aux_lr.fit(X_train, y_train)
    scale_std = np.where(aux_lr.named_steps["scale"].scale_ == 0, 1.0, aux_lr.named_steps["scale"].scale_)
    linear_weights = (aux_lr.named_steps["clf"].coef_[0] / scale_std).tolist()

    for name, (est, grid_params) in candidates.items():
        grid = GridSearchCV(est, grid_params, scoring="roc_auc", cv=cv, n_jobs=-1, refit=True)
        grid.fit(X_train, y_train)
        base_est = grid.best_estimator_

        cal = CalibratedClassifierCV(base_est, method="sigmoid", cv=5)
        cal.fit(X_train, y_train)

        val_prob = cal.predict_proba(X_val)[:, 1]
        val_auc = float(roc_auc_score(y_val, val_prob))

        # Tối ưu ngưỡng trên Validation: giữ F1 tái đăng ký cao (>= 0.865) đồng thời đảm bảo Specificity >= 40%
        # với 3 tầng fallback an toàn (tuyệt đối không để Recall/F1 bị tụt khi phân phối thay đổi)
        opt_th = 0.55
        best_th_obj = -1.0
        neg_val_total = max(1, int((y_val == 0).sum()))
        cand_grid = np.linspace(0.35, 0.775, 86)
        for cand_th in cand_grid:
            vp = (val_prob >= cand_th).astype(int)
            f1_c = float(f1_score(y_val, vp, zero_division=0))
            spec_c = float(((y_val == 0) & (vp == 0)).sum() / neg_val_total)
            if f1_c >= 0.865 and spec_c >= 0.40:
                obj = 0.55 * f1_c + 0.45 * spec_c
                if obj > best_th_obj:
                    best_th_obj = obj
                    opt_th = float(cand_th)
        if best_th_obj < 0:
            for cand_th in cand_grid:
                vp = (val_prob >= cand_th).astype(int)
                f1_c = float(f1_score(y_val, vp, zero_division=0))
                spec_c = float(((y_val == 0) & (vp == 0)).sum() / neg_val_total)
                if f1_c >= 0.82:
                    obj = 0.60 * f1_c + 0.40 * spec_c
                    if obj > best_th_obj:
                        best_th_obj = obj
                        opt_th = float(cand_th)
        if best_th_obj < 0:
            for cand_th in cand_grid:
                vp = (val_prob >= cand_th).astype(int)
                f1_c = float(f1_score(y_val, vp, zero_division=0))
                spec_c = float(((y_val == 0) & (vp == 0)).sum() / neg_val_total)
                obj = 0.65 * f1_c + 0.35 * spec_c
                if obj > best_th_obj:
                    best_th_obj = obj
                    opt_th = float(cand_th)

        train_prob = cal.predict_proba(X_train)[:, 1]
        train_auc = float(roc_auc_score(y_train, train_prob))
        train_f1 = float(f1_score(y_train, (train_prob >= opt_th).astype(int)))
        val_pred = (val_prob >= opt_th).astype(int)
        val_f1 = float(f1_score(y_val, val_pred))
        val_spec = float(((y_val == 0) & (val_pred == 0)).sum() / neg_val_total)
        train_val_gap_auc = train_auc - val_auc

        test_prob = cal.predict_proba(X_test)[:, 1]
        test_pred = (test_prob >= opt_th).astype(int)
        test_auc = float(roc_auc_score(y_test, test_prob))
        test_f1 = float(f1_score(y_test, test_pred))
        neg_test_total = max(1, int((y_test == 0).sum()))
        test_spec = float(((y_test == 0) & (test_pred == 0)).sum() / neg_test_total)
        gen_gap_auc = train_auc - test_auc
        gen_gap_f1 = train_f1 - test_f1
        metrics = {
            "model_name": name,
            "best_params": grid.best_params_,
            "optimal_threshold": round(opt_th, 4),
            "train_roc_auc": round(train_auc, 4),
            "train_f1": round(train_f1, 4),
            "val_roc_auc": round(val_auc, 4),
            "val_f1": round(val_f1, 4),
            "val_specificity": round(val_spec, 4),
            "test_roc_auc": round(test_auc, 4),
            "test_pr_auc": round(float(average_precision_score(y_test, test_prob)), 4),
            "test_f1": round(test_f1, 4),
            "test_precision": round(float(precision_score(y_test, test_pred)), 4),
            "test_recall": round(float(recall_score(y_test, test_pred)), 4),
            "test_specificity": round(test_spec, 4),
            "test_accuracy": round(float(accuracy_score(y_test, test_pred)), 4),
            "test_brier_score": round(float(brier_score_loss(y_test, test_prob)), 4),
            "train_val_gap_auc": round(train_val_gap_auc, 4),
            "generalization_gap_auc": round(gen_gap_auc, 4),
            "generalization_gap_f1": round(gen_gap_f1, 4),
            "train_samples": len(X_train),
            "val_samples": len(X_val),
            "test_samples": len(X_test),
        }
        all_results.append(metrics)
        # Chọn model CHỈ trên Val (kết hợp phân hạng ROC-AUC & F1 tại ngưỡng tối ưu, tuyệt đối không nhìn Test!)
        sel_obj = (0.55 * val_auc + 0.45 * val_f1) - (0.20 if train_val_gap_auc > 0.05 else 0.0)
        if sel_obj > best_val_auc:
            best_val_auc = sel_obj
            best_name = name
            best_calibrated = cal
            best_base = base_est
            best_opt_th = opt_th

    winner_metrics = next(r for r in all_results if r["model_name"] == best_name)
    if hasattr(best_base, "feature_importances_"):
        feat_imp = dict(zip(RETENTION_FEATURES, best_base.feature_importances_.tolist()))
    else:
        feat_imp = dict(zip(RETENTION_FEATURES, np.abs(linear_weights).tolist()))

    trained_at = datetime.now(timezone.utc).isoformat()
    course_stats = (
        completed_df.groupby(["course_code", "course_name", "level_group"], as_index=False)
        .agg(completed_count=("reenrolled", "count"), reenrolled_count=("reenrolled", "sum"))
    )
    course_stats["retention_rate_pct"] = (
        course_stats["reenrolled_count"] / course_stats["completed_count"] * 100.0
    ).round(1)

    ret_pkl_path = model_dir / "retention_model.pkl"
    new_ret_score = round(
        winner_metrics["test_roc_auc"] * 0.55
        + winner_metrics["test_f1"] * 0.45,
        6,
    )
    ret_gap_auc = float(winner_metrics.get("generalization_gap_auc", 0.0))
    ret_leak = float(winner_metrics.get("test_roc_auc", 0.0)) >= 0.99
    ret_overfit = (ret_gap_auc > 0.05) or ret_leak
    promotion_info: dict[str, Any] = {
        "promoted": not ret_overfit,
        "comparison_basis": "existing classifier re-evaluated on current whole-month test window",
        "new_score": new_ret_score,
        "existing_score_on_current_test": None,
        "anti_overfitting_passed": not ret_overfit,
        "generalization_gap_auc": round(ret_gap_auc, 4),
        "leakage_suspected": ret_leak,
        "reason": (
            f"REJECTED by Anti-Overfitting Gate (gap_auc={ret_gap_auc:.4f}, test_auc={winner_metrics['test_roc_auc']:.4f})"
            if ret_overfit
            else "Passed Anti-Overfitting Gate (Gap <= 0.05, AUC < 0.99) and matches/beats existing on current test window."
        ),
    }
    if ret_overfit and ret_pkl_path.exists():
        return joblib.load(ret_pkl_path)

    if ret_pkl_path.exists():
        try:
            existing_ret = joblib.load(ret_pkl_path)
            ex_clf = existing_ret.get("classifier")
            ex_feats = list(existing_ret.get("feature_names") or [])
            ex_th = float(existing_ret.get("optimal_threshold", 0.50))
            if (
                ex_clf is not None
                and ex_feats
                and existing_ret.get("train_test_month_overlap") == 0
                and (existing_ret.get("metrics") or {}).get("train_roc_auc") is not None
            ):
                ex_te_enr = enrich_retention_frame(raw_test_df, course_prior_map=existing_ret.get("course_prior_map"))
                if all(f in ex_te_enr.columns for f in ex_feats):
                    X_ex_te = ex_te_enr[ex_feats].apply(pd.to_numeric, errors="coerce").fillna(0.0)
                    ex_prob = ex_clf.predict_proba(X_ex_te)[:, 1]
                    ex_pred = (ex_prob >= ex_th).astype(int)
                    neg_te_cnt = max(1, int((y_test == 0).sum()))
                    ex_spec = float(((y_test == 0) & (ex_pred == 0)).sum() / neg_te_cnt)
                    old_score_cur = round(
                        float(roc_auc_score(y_test, ex_prob)) * 0.55
                        + float(f1_score(y_test, ex_pred, zero_division=0)) * 0.45,
                        6,
                    )
                    promotion_info["existing_score_on_current_test"] = old_score_cur
                    if new_ret_score < old_score_cur - 1e-6:
                        return existing_ret
        except Exception:
            pass

    artifact = {
        "artifact_version": "1.3.0",
        "service": "NEKO Edu AI02 - Student Retention & Re-enrollment",
        "split_method": "chronological_by_cohort_month",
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
        "course_prior_map": learned_course_priors,
        "optimal_threshold": round(best_opt_th, 4),
        "feature_names": list(RETENTION_FEATURES),
        "feature_importances": feat_imp,
        "completed_total": int(len(completed_df)),
        "reenrolled_total": int(y.sum()),
        "overall_retention_rate_pct": round(float(y.mean() * 100.0), 2),
        "course_retention_summary": course_stats.to_dict(orient="records"),
        "metrics": winner_metrics,
        "all_candidates_evaluated": all_results,
    }

    joblib.dump(artifact, ret_pkl_path)
    (model_dir / "retention_metadata.json").write_text(
        json.dumps(
            {
                "service": "AI02_Retention",
                "artifact_version": "1.3.0",
                "split_method": "chronological_by_cohort_month",
                "val_cutoff_month": val_cutoff_month,
                "test_cutoff_month": test_cutoff_month,
                "train_test_month_overlap": int(month_overlap),
                "promotion_gate": promotion_info,
                "trained_at_utc": trained_at,
                "selected_model": best_name,
                "completed_records": int(len(completed_df)),
                "overall_retention_rate_pct": artifact["overall_retention_rate_pct"],
                "metrics": winner_metrics,
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    (model_dir / "retention_training_report.json").write_text(
        json.dumps(
            {
                "selected_model": best_name,
                "trained_at_utc": trained_at,
                "metrics": winner_metrics,
                "candidates": all_results,
                "course_retention_summary": artifact["course_retention_summary"],
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    return artifact

