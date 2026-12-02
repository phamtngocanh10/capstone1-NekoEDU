# filepath: scripts/retrain_all.py
"""Chạy toàn bộ pipeline huấn luyện liên tục (Continuous Training) cho 3 phân hệ AI01, AI02, AI03:
1. Tự động quét & nạp gộp chống trùng lặp mọi file sổ sách năm học (data/NEKO_Edu_NamHoc_*.xlsx).
2. Tiền xử lý đồng bộ CSV cho AI01, AI02, AI03.
3. Huấn luyện & đối sánh qua Promotion Gate ngoài mẫu (tuyệt đối không hạ cấp model production).
4. Ghi lịch sử tiến hóa chỉ số sau mỗi chu kỳ train vào models/continuous_training_history.json.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"

PIPELINE_STEPS: list[tuple[str, str]] = [
    ("1/8 Ingest Multi-Year Excel Archives (Deduplicated SQL Sync)", "scripts/ingest_yearly_excels.py"),
    ("2/8 Preprocess AI01 (Current Cycle Tuition & Attendance CSV)", "scripts/process_tuition_data.py"),
    ("3/8 Preprocess AI03 (Financial Ledger 84-Month CSV)", "scripts/process_financial_data.py"),
    ("4/8 Preprocess AI02 (Enrollment 84-Month Features)", "scripts/prepare_training_data.py"),
    ("5/8 Train AI01 (Tuition 84-Month Hybrid + Calibrated + SHAP)", "scripts/train_tuition_from_db.py"),
    ("6/8 Train AI02 (Enrollment 84-Month Walk-Forward + Drift Check)", "scripts/train_forecast.py"),
    ("7/8 Train AI03 (Financial 84-Month Hybrid ML vs Drift on 12 Test Periods)", "scripts/train_financial_from_db.py"),
    ("8/8 Train AI02 Extended (Retention, Dropout & 8-Course Forecasts)", "scripts/train_retention_and_dropout.py"),
]


def _snapshot_metrics() -> dict[str, Any]:
    snap: dict[str, Any] = {"recorded_at_utc": datetime.now(timezone.utc).isoformat()}
    try:
        tui = joblib.load(MODELS_DIR / "tuition_risk_model.pkl")
        tm = tui.get("metrics") or {}
        snap["ai01_tuition"] = {
            "model": tui.get("selected_model_name"),
            "test_f1": tm.get("test_f1"),
            "test_roc_auc": tm.get("test_roc_auc"),
            "test_pr_auc": tm.get("test_pr_auc"),
            "test_samples": tm.get("test_total_count"),
        }
    except Exception:
        pass
    try:
        enr = json.loads((MODELS_DIR / "enrollment_metadata.json").read_text(encoding="utf-8"))
        snap["ai02_enrollment"] = {
            "strategy": enr.get("production_strategy"),
            "wape": (enr.get("production_metrics") or {}).get("wape"),
            "mae": (enr.get("production_metrics") or {}).get("mae"),
        }
    except Exception:
        pass
    try:
        crs = json.loads((MODELS_DIR / "course_forecast_report.json").read_text(encoding="utf-8"))
        snap["ai02_8course"] = {"wape": crs.get("ml_wape"), "drift_wape": crs.get("drift_wape")}
    except Exception:
        pass
    try:
        ret = json.loads((MODELS_DIR / "retention_metadata.json").read_text(encoding="utf-8"))
        rm = ret.get("metrics") or {}
        snap["ai02_retention"] = {
            "model": ret.get("selected_model"),
            "test_f1": rm.get("test_f1"),
            "test_roc_auc": rm.get("test_roc_auc"),
            "test_specificity": rm.get("test_specificity"),
        }
    except Exception:
        pass
    try:
        drp = json.loads((MODELS_DIR / "dropout_metadata.json").read_text(encoding="utf-8"))
        dm = drp.get("metrics") or {}
        snap["ai02_dropout"] = {
            "model": drp.get("selected_model"),
            "test_roc_auc": dm.get("test_roc_auc"),
            "test_pr_auc": dm.get("test_pr_auc"),
            "test_f1": dm.get("test_f1"),
        }
    except Exception:
        pass
    try:
        fin = json.loads((MODELS_DIR / "financial_model_metadata.json").read_text(encoding="utf-8"))
        fm = fin.get("evaluation_metrics") or {}
        snap["ai03_financial"] = {
            "model": fin.get("selected_model"),
            "wape_pct": fm.get("wape_pct"),
            "mae_vnd": fm.get("mae_vnd"),
        }
    except Exception:
        pass
    return snap


def _append_training_history(elapsed_s: float, status: str) -> None:
    hist_path = MODELS_DIR / "continuous_training_history.json"
    history: list[dict[str, Any]] = []
    if hist_path.exists():
        try:
            loaded = json.loads(hist_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history = loaded
        except Exception:
            history = []
    entry = {
        "run_number": len(history) + 1,
        "status": status,
        "duration_seconds": round(elapsed_s, 2),
        **_snapshot_metrics(),
    }
    history.append(entry)
    hist_path.write_text(json.dumps(history[-50:], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    print("=" * 82)
    print("🚀 NEKO EDU AI — CHẠY TOÀN BỘ PIPELINE HUẤN LUYỆN LIÊN TỤC (AI01 -> AI02 -> AI03)")
    print("=" * 82)

    total_start = time.perf_counter()
    summary: list[tuple[str, float, str]] = []

    for label, rel_script in PIPELINE_STEPS:
        script_path = PROJECT_ROOT / rel_script
        print(f"\n▶ [{label}] {rel_script}")
        step_start = time.perf_counter()
        env = os.environ.copy()
        env["PYTHONPATH"] = str(PROJECT_ROOT)
        proc = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(PROJECT_ROOT),
            env=env,
            check=False,
        )
        elapsed = time.perf_counter() - step_start
        if proc.returncode != 0:
            summary.append((label, elapsed, "FAIL"))
            print(f"❌ Thất bại tại bước [{label}] (exit code {proc.returncode}) sau {elapsed:.2f}s.")
            _append_training_history(time.perf_counter() - total_start, "FAIL")
            return proc.returncode
        summary.append((label, elapsed, "PASS"))
        print(f"✅ Hoàn tất [{label}] trong {elapsed:.2f}s.")

    total_elapsed = time.perf_counter() - total_start
    _append_training_history(total_elapsed, "PASS")

    print("\n" + "=" * 82)
    print("📋 TỔNG KẾT PIPELINE HUẤN LUYỆN LIÊN TỤC")
    print("=" * 82)
    for label, elapsed, status in summary:
        print(f"  • {label:<70} | {elapsed:6.2f}s | {status}")
    print(f"\n🎉 HOÀN TẤT TOÀN BỘ {len(PIPELINE_STEPS)}/{len(PIPELINE_STEPS)} BƯỚC TRONG {total_elapsed:.2f}s!")
    print("📝 Đã lưu nhật ký tiến hóa chỉ số vào models/continuous_training_history.json")
    print("=" * 82)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
