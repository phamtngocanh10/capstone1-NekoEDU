import pytest
import pandas as pd

from training.validation import build_data_quality_report, validate_admission_leads


def valid_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "id": 1,
                "source": "FACEBOOK",
                "interested_level_id": 4,
                "placement_score": 7.5,
                "status": "ENROLLED",
                "consultant_user_id": 2,
                "child_dob": "2016-05-20",
                "created_at": "2026-01-01T09:00:00+07:00",
                "converted_at": "2026-01-10",
            },
            {
                "id": 2,
                "source": "REFERRAL",
                "interested_level_id": 5,
                "placement_score": None,
                "status": "LOST",
                "consultant_user_id": None,
                "child_dob": None,
                "created_at": "2026-01-03T09:00:00+07:00",
                "converted_at": None,
            },
        ]
    )


def test_valid_rows_have_no_issues() -> None:
    result = validate_admission_leads(valid_frame())
    assert result["is_valid"].all()
    assert result["issues"].tolist() == [[], []]


def test_invalid_enrolled_row_is_reported() -> None:
    frame = valid_frame()
    frame.loc[0, "converted_at"] = None
    report = build_data_quality_report(frame)
    assert report["invalid_rows"] == 1
    assert report["issue_counts"]["enrolled_missing_converted_at"] == 1


def test_duplicate_ids_are_reported_for_both_rows() -> None:
    frame = valid_frame()
    frame.loc[1, "id"] = 1
    report = build_data_quality_report(frame)
    assert report["issue_counts"]["duplicate_id"] == 2



def test_validation_rejects_frames_missing_required_columns() -> None:
    import pandas as pd
    from training.validation import validate_admission_leads

    with pytest.raises(ValueError, match="Missing required columns: .*consultant_user_id"):
        validate_admission_leads(pd.DataFrame({"id": [1]}))
