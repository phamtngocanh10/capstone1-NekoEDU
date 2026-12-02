"""CLI prediction script for NEKO Edu AI01 — Tuition Late-Payment Early-Warning (Production v2.4.0).

Usage:
    python scripts/predict_tuition.py --student HS001
    python scripts/predict_tuition.py --all --top 10
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import joblib
import pandas as pd

from training.tuition_features import build_enriched_feature_row

MODEL_PATH = _REPO_ROOT / "models" / "tuition_risk_model.pkl"
CSV_PATH = _REPO_ROOT / "data" / "processed" / "tuition_data.csv"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Predict tuition late-payment risk (AI01).")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--student", help="Predict for a single student ID (e.g. HS001).")
    group.add_argument("--all", action="store_true", help="Predict for all enrolled students.")
    parser.add_argument("--csv", default=str(CSV_PATH), help="Path to cleaned tuition CSV.")
    parser.add_argument("--model", default=str(MODEL_PATH), help="Path to model pickle.")
    parser.add_argument("--top", type=int, default=None, help="When --all, return top-N highest risk.")
    return parser.parse_args(argv)


def _norm_status(val: object) -> str:
    s = str(val or "").strip().upper()
    if "OVERDUE" in s or "QUÁ HẠN" in s:
        return "OVERDUE"
    if "PENDING" in s or "CHỜ" in s or "CHƯA" in s:
        return "PENDING"
    return "PAID"


def predict_rows(artifact: dict, df: pd.DataFrame, top_n: int | None = None) -> list[dict]:
    clf = artifact["classifier"]
    feats = list(artifact["feature_names"])
    opt_th = float(artifact.get("optimal_threshold", 0.35))
    results: list[dict] = []

    for _, row in df.iterrows():
        t7 = _norm_status(row.get("t7_status", row.get("prev_status_1", "PAID")))
        t8 = _norm_status(row.get("t8_status", row.get("prev_status_2", "PAID")))
        abs_prev = int(pd.to_numeric(row.get("absent_sessions_prev", row.get("absent_sessions", 0)), errors="coerce") or 0)
        lvl_raw = str(row.get("level_group", "Kid")).strip()
        lvl = "Kindy" if "kindy" in lvl_raw.lower() else ("Teen" if "teen" in lvl_raw.lower() else "Kid")

        if t8 == "OVERDUE" or abs_prev >= 4:
            prob = 1.0
            tier = "RULE_BASED_CONFIRMED"
        else:
            row_dict = build_enriched_feature_row(
                has_sibling=bool(int(row.get("has_sibling_num", row.get("has_sibling", 0)) or 0)),
                prev_cycle_status_1=t7,
                prev_cycle_status_2=t8,
                absent_sessions_prev=abs_prev,
                days_since_enrollment=int(pd.to_numeric(row.get("days_since_enrollment", 90), errors="coerce") or 90),
                enrollment_month=int(pd.to_numeric(row.get("enrollment_month", 9), errors="coerce") or 9),
                level_group=lvl,
                has_deduction=bool(int(row.get("has_deduction", 0) or 0)),
                sibling_payment_risk_flag=int(pd.to_numeric(row.get("sibling_payment_risk_flag", 0), errors="coerce") or 0),
            )
            feat_df = pd.DataFrame([{col: row_dict.get(col, 0.0) for col in feats}])[feats]
            prob = float(clf.predict_proba(feat_df)[0, 1])
            tier = "ML_EARLY_WARNING"

        level = "HIGH" if prob >= max(0.65, opt_th + 0.25) else ("MEDIUM" if prob >= opt_th else "LOW")
        results.append({
            "student_id": str(row.get("student_id", "")),
            "full_name": str(row.get("full_name", row.get("student_name", ""))),
            "risk_tier": tier,
            "risk_probability": round(prob, 4),
            "risk_level": level,
            "predicted_late": bool(prob >= opt_th),
            "model_name": artifact.get("selected_model_name", "unknown"),
        })

    results.sort(key=lambda r: -r["risk_probability"])
    return results[:top_n] if top_n is not None else results


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    artifact = joblib.load(args.model)
    df = pd.read_csv(args.csv, encoding="utf-8")

    if args.all:
        print(json.dumps(predict_rows(artifact, df, top_n=args.top), ensure_ascii=False, indent=2))
    else:
        sub = df[df["student_id"].astype(str).str.strip() == args.student.strip()]
        if sub.empty:
            print(json.dumps({"error": f"Student {args.student} not found."}, ensure_ascii=False))
            sys.exit(1)
        print(json.dumps(predict_rows(artifact, sub)[0], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
