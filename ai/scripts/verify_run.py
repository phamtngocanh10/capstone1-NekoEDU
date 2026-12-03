"""Check trained artifacts and serving guards without touching SQL."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from neko_ai.runtime import forecast_series, load_bundle, score_tuition


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--source-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    bundle = load_bundle(args.model_dir)
    report = json.loads((args.model_dir / "training_report.json").read_text(encoding="utf-8"))
    require(set(bundle.data["models"]) == {"tuition", "enrollment", "revenue", "expenses"}, "Four task artifacts required")
    checks = []
    for name, entry in report["reports"].items():
        if name.startswith("operational_"):
            continue
        source = entry["source"]
        digest = hashlib.sha256((args.source_dir / source["file"]).read_bytes()).hexdigest()
        require(digest == source["sha256"], f"Source hash mismatch: {name}")
        checks.append(f"source_hash:{name}")
    tuition = report["reports"]["tuition"]
    require(tuition["serving_mode"] == "rules", "Experimental classifier must remain rule served")
    require(sum(part["rows"] for part in tuition["split"].values() if isinstance(part, dict)) == tuition["source"]["rows"], "Split row count differs")
    require(tuition["portable_max_absolute_error"] <= 1e-10, "Portable classifier parity failed")
    require(tuition["test"]["n"] == tuition["split"]["test"]["rows"], "Test metrics differ from held-out split")
    require(score_tuition(bundle, {"outstanding": 500000, "overdue_days": 31})["action_risk"] == "HIGH", "Debt rule failed")
    no_mapping = score_tuition(bundle, {"outstanding": 0})
    require(no_mapping["probability"] is None and no_mapping["validated"] is False, "Missing SQL mapping exposed ML probability")
    checks.extend(["classifier_split", "classifier_portable_parity", "tuition_rule_serving", "missing_mapping_guard"])

    with (args.source_dir / "enrollment_monthly.csv").open(encoding="utf-8-sig", newline="") as handle:
        history = [{"month": row["month"], "value": float(row["enrollment_count"])} for row in csv.DictReader(handle)]
    result = forecast_series(bundle, "enrollment", history, horizon=12)
    require(len(result["points"]) == 12, "Expected twelve forecast periods")
    require(result["points"][0]["month"] > history[-1]["month"], "Forecast overlaps observed history")
    require(result["is_scenario"], "Annual extrapolation must be labelled as a scenario")
    for point in result["points"]:
        require(all(math.isfinite(point[key]) and point[key] >= 0 for key in ("value", "lower", "upper")), "Invalid forecast amount")
        require(point["lower"] <= point["value"] <= point["upper"], "Invalid variation band")
    course = forecast_series(bundle, "enrollment", history, horizon=3, scope="course:1")
    require(course["is_scenario"] and course["validated_horizons"] == [], "Untrained course scope claimed validation")
    checks.extend(["future_forecast_periods", "nonnegative_finite_bands", "annual_scenario_guard", "course_scope_guard"])
    summary = {"passed": True, "checks": checks, "model_version": report["version"],
               "created_at": report["created_at"], "tuition_deployment_gate_failures": tuition["deployment_gate_failures"],
               "operational": report["operational"]}
    (args.model_dir.parent / "verification.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
