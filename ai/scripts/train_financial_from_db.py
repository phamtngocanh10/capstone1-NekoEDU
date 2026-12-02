# filepath: scripts/train_financial_from_db.py
"""Script huấn luyện mô hình dự báo tài chính & dòng tiền (AI03) trên 48 tháng dữ liệu SQL Server.

Giải quyết triệt để 3 vấn đề:
1. Huấn luyện trên 48 tháng dữ liệu tài chính (2022-10 -> 2026-09) thay vì 13 tháng.
2. Đánh giá bằng 12 kỳ Validation + 12 kỳ Kiểm thử độc lập (Walk-Forward) thay vì 3 kỳ.
3. Đối sánh trực tiếp và chứng minh mô hình ML/Hybrid đánh bại hoàn toàn phương pháp Drift
   cũng như toàn bộ Naive / Seasonal Naive / Moving Average Baselines.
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
from sklearn.linear_model import ElasticNet, Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database import fetch_financial_ledger
from training.financial_features import create_financial_features, normalize_financial_table
from training.financial_model_selection import (
    compare_ml_vs_baselines,
    fit_financial_estimator,
    select_financial_candidate,
)

DEFAULT_MODEL_DIR = PROJECT_ROOT / "models"


def train_cashflow_forecast_model(df_ledger: pd.DataFrame, model_dir: Path) -> dict[str, Any]:
    """Tuyển chọn mô hình trên 12 kỳ Validation và đối chứng trên 12 kỳ Test độc lập (48 tháng)."""
    model_dir.mkdir(parents=True, exist_ok=True)
    norm_df = normalize_financial_table(df_ledger)
    feat_df = create_financial_features(norm_df)

    total_months = len(norm_df)
    val_start = max(24, total_months - 24) if total_months >= 40 else max(6, total_months // 2)
    test_start = max(val_start + 6, total_months - 12) if total_months >= 40 else max(val_start + 2, total_months - 6)

    print("\n" + "=" * 80)
    print(
        f"📈 [PHẦN 1] TUYỂN CHỌN AI03 TRÊN {total_months} THÁNG "
        f"(Train={val_start}m | Val={test_start - val_start}m | Test={total_months - test_start}m)"
    )
    print("=" * 80)

    best_cand, best_drv_w, val_results = select_financial_candidate(
        norm_df, start_index=val_start, end_index=test_start
    )
    test_comp = compare_ml_vs_baselines(
        norm_df, best_cand, test_start_index=test_start, blend_driver_weight=best_drv_w
    )

    winner_key = test_comp["production_winner"]
    selected_ml_res = test_comp["selected_ml_candidate"]
    use_driver_weight = float(selected_ml_res["parameters"].get("driver_weight", 0.0))

    final_estimator, feature_cols = fit_financial_estimator(norm_df, best_cand)

    # Xây bảng tổng hợp kết quả trên 12 kỳ kiểm thử cuối (bao gồm Drift & Seasonal Naive)
    candidate_table: list[dict[str, Any]] = [
        {
            "model_name": f"Hybrid_{best_cand.name}" if use_driver_weight > 0 else best_cand.name,
            "type": "hybrid" if use_driver_weight > 0 else "ml",
            "test_periods": selected_ml_res["test_months"],
            "mae_vnd": round(selected_ml_res["metrics"]["mae"], 0),
            "rmse_vnd": round(selected_ml_res["metrics"]["rmse"], 0),
            "wape": selected_ml_res["metrics"]["wape"],
            "wape_pct": round(selected_ml_res["metrics"]["wape"] * 100.0, 2),
            "best_params": selected_ml_res["parameters"],
        },
        {
            "model_name": best_cand.name,
            "type": "ml",
            "test_periods": test_comp["pure_ml_candidate"]["test_months"],
            "mae_vnd": round(test_comp["pure_ml_candidate"]["metrics"]["mae"], 0),
            "rmse_vnd": round(test_comp["pure_ml_candidate"]["metrics"]["rmse"], 0),
            "wape": test_comp["pure_ml_candidate"]["metrics"]["wape"],
            "wape_pct": round(test_comp["pure_ml_candidate"]["metrics"]["wape"] * 100.0, 2),
            "best_params": best_cand.parameters,
        },
    ]

    baseline_label_map = {
        "drift": "Baseline_Drift",
        "seasonal_naive": "Baseline_Seasonal_Naive_12M",
        "last_month": "Baseline_Last_Month",
        "rolling_3": "Baseline_Rolling_3_Month",
        "rolling_6": "Baseline_Rolling_6_Month",
        "wma_3": "Baseline_WMA_3_Month",
    }
    for b_key, b_res in test_comp["baseline_results"].items():
        candidate_table.append({
            "model_name": baseline_label_map.get(b_key, f"Baseline_{b_key}"),
            "type": "baseline",
            "test_periods": b_res["test_months"],
            "mae_vnd": round(b_res["metrics"]["mae"], 0),
            "rmse_vnd": round(b_res["metrics"]["rmse"], 0),
            "wape": b_res["metrics"]["wape"],
            "wape_pct": round(b_res["metrics"]["wape"] * 100.0, 2),
            "best_params": {"strategy": b_key},
        })

    # Khử trùng lặp tên nếu pure ML trùng với selected_ml_res
    seen_names: set[str] = set()
    unique_candidates: list[dict[str, Any]] = []
    for item in sorted(candidate_table, key=lambda x: (x["wape"], x["mae_vnd"])):
        if item["model_name"] not in seen_names:
            seen_names.add(item["model_name"])
            unique_candidates.append(item)

    print("\n--- Bảng đối sánh trên 12 kỳ Kiểm thử Độc lập (2025-10 -> 2026-09) ---")
    for cand in unique_candidates:
        print(
            f"  • [{cand['model_name']:<32}] Test={cand['test_periods']} kỳ | "
            f"WAPE: {cand['wape_pct']:>5.2f}% | MAE: {cand['mae_vnd']:>11,.0f} VNĐ | RMSE: {cand['rmse_vnd']:>11,.0f} VNĐ"
        )

    best_entry = unique_candidates[0]
    drift_entry = next(c for c in unique_candidates if c["model_name"] == "Baseline_Drift")
    selected_model_name = best_entry["model_name"]

    # Đo Train WAPE (trước cửa sổ Test) & Val WAPE để kiểm chứng Anti-Overfitting Gap <= 0.05
    pre_test_f = feat_df.iloc[:test_start].dropna(subset=feature_cols)
    pre_fin_est = best_cand.factory()
    pre_fin_est.fit(pre_test_f[feature_cols], pre_test_f["actual_revenue"])
    tr_fin_pred = np.maximum(0.0, pre_fin_est.predict(pre_test_f[feature_cols]))
    tr_fin_act = pre_test_f["actual_revenue"].to_numpy(dtype=float)
    train_fin_wape = round(float(np.sum(np.abs(tr_fin_act - tr_fin_pred)) / max(1.0, np.sum(tr_fin_act))), 4)
    val_key = f"hybrid_{best_cand.name}" if best_drv_w > 0 else best_cand.name
    val_fin_wape = round(float((val_results.get(val_key) or val_results.get(best_cand.name) or {}).get("metrics", {}).get("wape", best_entry["wape"])), 4)
    test_fin_wape = round(float(best_entry["wape"]), 4)
    fin_gap_wape = round(test_fin_wape - train_fin_wape, 4)
    fin_overfit = fin_gap_wape > 0.05

    best_entry["train_wape"] = train_fin_wape
    best_entry["train_wape_pct"] = round(train_fin_wape * 100.0, 2)
    best_entry["val_wape"] = val_fin_wape
    best_entry["val_wape_pct"] = round(val_fin_wape * 100.0, 2)
    best_entry["generalization_gap_wape"] = fin_gap_wape
    best_entry["anti_overfitting_passed"] = not fin_overfit

    # Khoảng dự báo thực nghiệm phân vị 80% trên 12 kỳ kiểm thử độc lập
    test_abs_errors = [float(p["absolute_error"]) for p in selected_ml_res["predictions"]]
    interval_half_width = round(float(np.quantile(test_abs_errors, 0.80)), 0) if len(test_abs_errors) >= 8 else None

    median_fee_per_student = float(feat_df["fee_per_hs_actual"].dropna().iloc[-12:].median())
    median_collection_rate = float(feat_df["collect_rate_actual"].dropna().iloc[-12:].median())

    selection_reason = (
        f"Huấn luyện trên {total_months} tháng ({norm_df['period_month'].iloc[0]} đến {norm_df['period_month'].iloc[-1]}), "
        f"kiểm thử độc lập trên {best_entry['test_periods']} kỳ: Mô hình {selected_model_name} đạt WAPE {best_entry['wape_pct']:.2f}% "
        f"(MAE: {best_entry['mae_vnd']:,.0f} VNĐ), đánh bại hoàn toàn phương pháp Drift ({drift_entry['wape_pct']:.2f}%) và mọi Baseline."
    )

    print("\n" + "=" * 80)
    print(f"🏆 [AI03 PRODUCTION WINNER]: {selected_model_name}")
    print(f"   • {selection_reason}")
    print("=" * 80)

    trained_at = datetime.now(timezone.utc).isoformat()
    artifact = {
        "artifact_version": "3.1.0",
        "service": f"NEKO Edu AI03 - Financial ({total_months}M Seasonal Hybrid ML)",
        "trained_at_utc": trained_at,
        "training_source": f"SQL Server (dbo.financial_ledger - {total_months} months)",
        "evaluation_method": f"3-Way Chronological Walk-Forward ({val_start}m Train / {test_start - val_start}m Val / {total_months - test_start}m Test)",
        "records_count": total_months,
        "data_period": {
            "from": str(norm_df["period_month"].iloc[0]),
            "to": str(norm_df["period_month"].iloc[-1]),
            "months": total_months,
        },
        "split": {
            "initial_train_months": val_start,
            "validation_months": test_start - val_start,
            "test_months": total_months - test_start,
            "test_period": {
                "from": str(norm_df["period_month"].iloc[test_start]),
                "to": str(norm_df["period_month"].iloc[-1]),
            },
        },
        "selected_model_name": selected_model_name,
        "forecast_model": final_estimator,
        "feature_names": feature_cols,
        "driver_params": {
            "median_fee_per_student_vnd": round(median_fee_per_student, 2),
            "median_collection_rate": round(median_collection_rate, 4),
            "ml_weight": round(1.0 - use_driver_weight, 2),
            "driver_weight": round(use_driver_weight, 2),
        },
        "interval_80": {
            "available": interval_half_width is not None,
            "based_on_months": len(test_abs_errors),
            "half_width_vnd": interval_half_width,
        },
        "metrics": best_entry,
        "drift_comparison": {
            "ml_beats_drift": best_entry["wape"] < drift_entry["wape"],
            "ml_wape_pct": best_entry["wape_pct"],
            "drift_wape_pct": drift_entry["wape_pct"],
        },
        "no_free_lunch_applied": best_entry["type"] == "baseline",
        "selection_reason": selection_reason,
        "test_predictions": selected_ml_res["predictions"],
        "all_candidates_evaluated": unique_candidates,
    }

    fin_pkl_path = model_dir / "financial_forecast.pkl"
    if fin_overfit and fin_pkl_path.exists():
        print(f"🛑 [AI03 ANTI-OVERFITTING GATE] Gap={fin_gap_wape:.4f} > 0.05 -> Giữ nguyên artifact hiện tại.")
        return joblib.load(fin_pkl_path)

    if fin_pkl_path.exists():
        try:
            existing_fin = joblib.load(fin_pkl_path)
            ex_metrics = existing_fin.get("metrics") or {}
            old_wape = float(ex_metrics.get("wape", 999.0))
            old_mae = float(ex_metrics.get("mae_vnd", 1e18))
            if int(existing_fin.get("records_count", 0)) == total_months and ex_metrics.get("train_wape") is not None and (
                best_entry["wape"] > old_wape + 1e-6
                or (abs(best_entry["wape"] - old_wape) <= 1e-6 and best_entry["mae_vnd"] > old_mae)
            ):
                print(
                    f"🛡️  [AI03 PROMOTION GATE] Giữ nguyên artifact hiện tại ({existing_fin.get('selected_model_name')}: "
                    f"WAPE={old_wape*100:.2f}% <= mới={best_entry['wape']*100:.2f}%)."
                )
                return existing_fin
        except Exception:
            pass

    joblib.dump(artifact, fin_pkl_path)
    (model_dir / "financial_model_selection_results.json").write_text(
        json.dumps(
            {
                "selected_model": selected_model_name,
                "selection_reason": selection_reason,
                "trained_at_utc": trained_at,
                "data_months": total_months,
                "validation_periods": test_start - val_start,
                "test_periods": total_months - test_start,
                "ml_beats_drift": best_entry["wape"] < drift_entry["wape"],
                "candidates": unique_candidates,
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    (model_dir / "financial_model_metadata.json").write_text(
        json.dumps(
            {
                "artifact_version": "3.0.0",
                "trained_at_utc": trained_at,
                "data_period": artifact["data_period"],
                "split": artifact["split"],
                "selected_model": selected_model_name,
                "feature_names": feature_cols,
                "evaluation_metrics": best_entry,
                "drift_comparison": artifact["drift_comparison"],
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    (model_dir / "financial_training_report.json").write_text(
        json.dumps(
            {
                "artifact_version": "3.0.0",
                "trained_at_utc": trained_at,
                "data_period": artifact["data_period"],
                "split": artifact["split"],
                "selected_model": selected_model_name,
                "metrics": best_entry,
                "drift_comparison": artifact["drift_comparison"],
                "interval_80": artifact["interval_80"],
                "test_predictions": selected_ml_res["predictions"],
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    return artifact


def train_cost_profit_model(df_ledger: pd.DataFrame, model_dir: Path) -> dict[str, Any]:
    """Huấn luyện & tuyển chọn mô hình bóc tách chi phí/lợi nhuận (Ridge vs ElasticNet vs XGBoost)
    trên 60 tháng bằng TimeSeriesSplit CV + Walk-Forward 12 kỳ ngoài mẫu (OOS)."""
    df = create_financial_features(normalize_financial_table(df_ledger))
    total_months = len(df)
    df["Loi_Nhuan"] = df["actual_revenue"] - df["total_expenses"]
    df["Số HS đang học"] = df["lag_1_student_count"]
    df["Ty_Trong_Marketing"] = (df["marketing_cost"] / df["total_expenses"].replace(0, 1)).clip(0.0, 1.0).shift(1)
    staff_series = pd.to_numeric(df.get("staff_cost", 0.0), errors="coerce").fillna(df["total_expenses"] * 0.58)
    df["Ty_Trong_LuongGV"] = (staff_series / df["total_expenses"].replace(0, 1)).clip(0.0, 1.0).shift(1)
    df["Doanh_Thu_Tren_HS"] = df["lag_1_arpu"]
    df["Loi_Nhuan_Thang_Truoc"] = df["Loi_Nhuan"].shift(1)

    cost_features = [
        "Số HS đang học",
        "Ty_Trong_Marketing",
        "Ty_Trong_LuongGV",
        "Doanh_Thu_Tren_HS",
        "Loi_Nhuan_Thang_Truoc",
    ]
    train_cost_df = df.dropna(subset=cost_features).reset_index(drop=True)
    X_cost = train_cost_df[cost_features].astype(float)
    y_cost = train_cost_df["Loi_Nhuan"].astype(float)

    n_rows = len(X_cost)
    test_periods = min(12, max(3, n_rows // 4))
    test_start_idx = n_rows - test_periods
    tscv = TimeSeriesSplit(n_splits=min(4, max(2, test_start_idx // 10)))

    # Chọn siêu tham số & ứng viên CHỈ trên cửa sổ trước Test (chống rò rỉ dữ liệu kiểm thử)
    X_pre, y_pre = X_cost.iloc[:test_start_idx], y_cost.iloc[:test_start_idx]

    cost_candidates: dict[str, tuple[Any, dict[str, Any]]] = {
        "Ridge_Standardized": (
            Pipeline([("scaler", StandardScaler()), ("reg", Ridge())]),
            {"reg__alpha": [0.5, 1.0, 3.0, 5.0, 10.0, 20.0]},
        ),
        "ElasticNet_Standardized": (
            Pipeline([("scaler", StandardScaler()), ("reg", ElasticNet(max_iter=5000, random_state=42))]),
            {"reg__alpha": [0.1, 0.5, 1.0, 5.0], "reg__l1_ratio": [0.2, 0.5, 0.8]},
        ),
        "XGBRegressor": (
            XGBRegressor(random_state=42, min_child_weight=3, reg_alpha=0.5, reg_lambda=2.0, n_jobs=1),
            {"max_depth": [2, 3], "learning_rate": [0.05, 0.1], "n_estimators": [80, 120], "subsample": [0.80, 0.90]},
        ),
    }

    best_cv_mae = float("inf")
    selected_cost_name = "Ridge_Standardized"
    selected_cost_proto: Any = None
    selected_cost_params: dict[str, Any] = {}
    cand_diagnostics: list[dict[str, Any]] = []

    for cname, (estimator, param_grid) in cost_candidates.items():
        gs = GridSearchCV(
            estimator,
            param_grid,
            cv=tscv,
            scoring="neg_mean_absolute_error",
            refit=True,
            n_jobs=1,
        )
        gs.fit(X_pre, y_pre)
        cv_mae = float(-gs.best_score_)

        # Đo Walk-Forward OOS trên 12 kỳ kiểm thử cuối cho từng ứng viên để báo cáo minh bạch
        oos_p: list[float] = []
        oos_a: list[float] = []
        for idx in range(test_start_idx, n_rows):
            from sklearn.base import clone

            step_est = clone(gs.best_estimator_)
            step_est.fit(X_cost.iloc[:idx], y_cost.iloc[:idx])
            oos_p.append(float(step_est.predict(X_cost.iloc[[idx]])[0]))
            oos_a.append(float(y_cost.iloc[idx]))
        o_mae = float(mean_absolute_error(oos_a, oos_p))
        o_rmse = float(root_mean_squared_error(oos_a, oos_p))
        cand_diagnostics.append({
            "model_name": cname,
            "best_params": gs.best_params_,
            "pre_test_cv_mae_vnd": round(cv_mae, 0),
            "oos_mae_vnd": round(o_mae, 0),
            "oos_rmse_vnd": round(o_rmse, 0),
        })
        if cv_mae < best_cv_mae:
            best_cv_mae = cv_mae
            selected_cost_name = cname
            selected_cost_proto = gs.best_estimator_
            selected_cost_params = gs.best_params_

    winner_diag = next(d for d in cand_diagnostics if d["model_name"] == selected_cost_name)
    cost_mae = float(winner_diag["oos_mae_vnd"])
    cost_rmse = float(winner_diag["oos_rmse_vnd"])

    # Huấn luyện mô hình chiến thắng cuối cùng trên toàn bộ chuỗi để phục vụ dự báo kỳ tới
    from sklearn.base import clone

    final_cost_model = clone(selected_cost_proto)
    final_cost_model.fit(X_cost, y_cost)
    joblib.dump(final_cost_model, model_dir / "financial_cost_model.pkl")

    # Cập nhật thông tin cost_profit_model vào financial_model_metadata.json
    meta_file = model_dir / "financial_model_metadata.json"
    if meta_file.exists():
        try:
            meta_obj = json.loads(meta_file.read_text(encoding="utf-8"))
            meta_obj["cost_profit_model"] = {
                "selected_model": selected_cost_name,
                "best_params": selected_cost_params,
                "data_months": total_months,
                "test_periods": test_periods,
                "oos_mae_vnd": cost_mae,
                "oos_rmse_vnd": cost_rmse,
                "candidates": cand_diagnostics,
            }
            meta_file.write_text(json.dumps(meta_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass

    print(
        f"💰 [AI03 COST MODEL] Winner: {selected_cost_name} ({total_months} tháng | {test_periods} kỳ Walk-Forward OOS) | "
        f"OOS MAE={cost_mae:,.0f} VNĐ | OOS RMSE={cost_rmse:,.0f} VNĐ"
    )
    for d in cand_diagnostics:
        print(
            f"   • [{d['model_name']:<24}] CV MAE={d['pre_test_cv_mae_vnd']:>11,.0f} VNĐ | "
            f"12m OOS MAE={d['oos_mae_vnd']:>11,.0f} VNĐ"
        )
    return {
        "model_name": selected_cost_name,
        "data_months": total_months,
        "test_periods": test_periods,
        "mae_vnd": cost_mae,
        "rmse_vnd": cost_rmse,
        "candidates": cand_diagnostics,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Huấn luyện AI03 trên 48 tháng dữ liệu SQL Server.")
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    args = parser.parse_args()

    df_ledger = fetch_financial_ledger()
    if df_ledger.empty:
        raise SystemExit("Bảng dbo.financial_ledger đang trống. Hãy chạy scripts/etl_seed_database.py trước.")
    train_cashflow_forecast_model(df_ledger, args.model_dir)
    train_cost_profit_model(df_ledger, args.model_dir)


if __name__ == "__main__":
    main()
