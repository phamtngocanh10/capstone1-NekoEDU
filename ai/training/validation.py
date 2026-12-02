from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


VALID_STATUSES = {"NEW", "CONTACTED", "TESTED", "ENROLLED", "LOST"}
VALID_SOURCES = {
    "FACEBOOK",
    "ZALO",
    "WEBSITE",
    "REFERRAL",
    "WALK_IN",
    "SCHOOL_EVENT",
}


def validate_admission_leads(frame: pd.DataFrame) -> pd.DataFrame:
    required = {
        "id",
        "source",
        "interested_level_id",
        "placement_score",
        "status",
        "consultant_user_id",
        "child_dob",
        "created_at",
        "converted_at",
    }
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")

    data = frame.copy()
    data["created_at"] = pd.to_datetime(data["created_at"], errors="coerce", utc=True)
    data["converted_at"] = pd.to_datetime(data["converted_at"], errors="coerce", utc=True)
    data["placement_score"] = pd.to_numeric(data["placement_score"], errors="coerce")

    issue_columns: dict[str, pd.Series] = {
        "duplicate_id": data["id"].duplicated(keep=False) | data["id"].isna(),
        "missing_created_at": data["created_at"].isna(),
        "invalid_status": ~data["status"].isin(VALID_STATUSES),
        "invalid_source": ~data["source"].isin(VALID_SOURCES),
        "invalid_placement_score": data["placement_score"].notna()
        & ~data["placement_score"].between(0, 10),
        "missing_interested_level": data["interested_level_id"].isna(),
        "enrolled_missing_converted_at": data["status"].eq("ENROLLED")
        & data["converted_at"].isna(),
        "non_enrolled_has_converted_at": ~data["status"].eq("ENROLLED")
        & data["converted_at"].notna(),
        "converted_before_created": data["converted_at"].notna()
        & data["created_at"].notna()
        & (data["converted_at"] < data["created_at"].dt.normalize()),
    }
    for name, mask in issue_columns.items():
        data[name] = mask.fillna(False)

    issue_names = list(issue_columns)
    data["is_valid"] = ~data[issue_names].any(axis=1)
    data["issues"] = data.apply(
        lambda row: [name for name in issue_names if bool(row[name])], axis=1
    )
    return data


def build_data_quality_report(frame: pd.DataFrame, sample_limit: int = 20) -> dict:
    validated = validate_admission_leads(frame)
    issue_names = [
        column
        for column in validated.columns
        if column
        in {
            "duplicate_id",
            "missing_created_at",
            "invalid_status",
            "invalid_source",
            "invalid_placement_score",
            "missing_interested_level",
            "enrolled_missing_converted_at",
            "non_enrolled_has_converted_at",
            "converted_before_created",
        }
    ]
    invalid = validated.loc[~validated["is_valid"], ["id", "status", "issues"]]
    samples = invalid.head(sample_limit).to_dict(orient="records")
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_rows": int(len(validated)),
        "valid_rows": int(validated["is_valid"].sum()),
        "invalid_rows": int((~validated["is_valid"]).sum()),
        "issue_counts": {name: int(validated[name].sum()) for name in issue_names},
        "invalid_samples": samples,
    }


def write_data_quality_report(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

