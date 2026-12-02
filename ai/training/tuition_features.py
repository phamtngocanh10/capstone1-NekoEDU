# filepath: training/tuition_features.py
"""Feature extraction and engineering for AI01 - Late-Payment Risk Predictor."""
from __future__ import annotations

import pandas as pd


TUITION_FEATURES = [
    "has_sibling_num",
    "t7_status_code",
    "t8_status_code",
    "has_t9_deduction",
    "absent_rate_prev",
    "days_since_enrollment",
    "enrollment_month",
    "level_group_code",
]

TUITION_ENRICHED_FEATURES = [
    "has_sibling_num",
    "t7_status_code",
    "t8_status_code",
    "is_centre_cancel_deduction",
    "is_student_absent_deduction",
    "absent_rate_prev",
    "days_since_enrollment",
    "enrollment_month",
    "level_group_code",
    "sibling_payment_risk_flag",
    "paid_streak_2m",
    "tenure_x_absent",
    "loyal_pending_guard",
    "sudden_absence_spike",
]

TUITION_FEATURE_LABELS_VI = {
    "has_sibling_num": "chính sách chiết khấu gia đình (anh/chị/em cùng học)",
    "t7_status_code": "lịch sử chậm/xác minh học phí chu kỳ T-2",
    "t8_status_code": "trạng thái thanh toán chu kỳ liền kề T-1",
    "is_centre_cancel_deduction": "giảm trừ do trung tâm hủy buổi",
    "is_student_absent_deduction": "giảm trừ do học viên vắng nhiều buổi",
    "absent_rate_prev": "tỷ lệ vắng học chu kỳ trước",
    "days_since_enrollment": "thâm niên theo học tại trung tâm",
    "enrollment_month": "mùa vụ thời điểm nhập học",
    "level_group_code": "nhóm cấp độ lớp học (Kindy/Kid/Teen)",
    "sibling_payment_risk_flag": "anh/chị/em cùng phụ huynh từng chậm đóng phí",
    "paid_streak_2m": "chuỗi số kỳ đóng đúng hạn liên tiếp",
    "tenure_x_absent": "tương tác vắng học sớm ở học viên mới",
    "loyal_pending_guard": "hồ sơ học viên gắn bó lâu năm đang chờ đối soát",
    "sudden_absence_spike": "đột biến vắng học dù lịch sử đóng phí tốt",
}


def build_enriched_feature_row(
    *,
    has_sibling: bool,
    prev_cycle_status_1: str,
    prev_cycle_status_2: str,
    absent_sessions_prev: int,
    days_since_enrollment: int,
    enrollment_month: int,
    level_group: str,
    has_deduction: bool = False,
    is_centre_cancel_deduction: int | None = None,
    is_student_absent_deduction: int | None = None,
    sibling_payment_risk_flag: int = 0,
) -> dict[str, float]:
    """Tạo vector đặc trưng chuẩn 12 chiều đồng nhất giữa lúc train và inference."""
    status_code_map = {"PAID": 0, "PENDING": 1, "OVERDUE": 2}
    level_code_map = {"Kindy": 0, "Kid": 1, "Teen": 2}

    t7_code = float(status_code_map.get(str(prev_cycle_status_1).upper(), 0))
    t8_code = float(status_code_map.get(str(prev_cycle_status_2).upper(), 0))
    absent_rate = max(0.0, min(1.0, float(absent_sessions_prev) / 8.0))
    days = max(0.0, float(days_since_enrollment))

    # Tách rõ giảm trừ do học viên nghỉ (>4 buổi) vs do trung tâm hủy buổi
    if is_centre_cancel_deduction is None or is_student_absent_deduction is None:
        if has_deduction:
            stu_absent_ded = 1.0 if absent_sessions_prev > 4 else 0.0
            centre_cancel_ded = 0.0 if absent_sessions_prev > 4 else 1.0
        else:
            stu_absent_ded = 0.0
            centre_cancel_ded = 0.0
    else:
        centre_cancel_ded = float(is_centre_cancel_deduction)
        stu_absent_ded = float(is_student_absent_deduction)

    paid_streak_2m = float(int(t7_code == 0.0) + int(t8_code == 0.0))
    tenure_x_absent = absent_rate / (days + 30.0)
    loyal_pending_guard = 1.0 if (t8_code == 1.0 and days >= 240.0 and absent_rate <= 0.125) else 0.0
    sudden_absence_spike = absent_rate * (1.5 if paid_streak_2m >= 2.0 else 0.5)

    return {
        "has_sibling_num": 1.0 if has_sibling else 0.0,
        "t7_status_code": t7_code,
        "t8_status_code": t8_code,
        "is_centre_cancel_deduction": centre_cancel_ded,
        "is_student_absent_deduction": stu_absent_ded,
        "absent_rate_prev": absent_rate,
        "days_since_enrollment": days,
        "enrollment_month": float(enrollment_month),
        "level_group_code": float(level_code_map.get(level_group, 1)),
        "sibling_payment_risk_flag": float(sibling_payment_risk_flag),
        "paid_streak_2m": paid_streak_2m,
        "tenure_x_absent": tenure_x_absent,
        "loyal_pending_guard": loyal_pending_guard,
        "sudden_absence_spike": sudden_absence_spike,
    }


def prepare_features(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, list[str]]:
    """Extract and validate feature set for late-payment risk classification."""
    features = list(TUITION_FEATURES)
    X = df[features].copy()
    for col in features:
        X[col] = pd.to_numeric(X[col], errors="coerce").fillna(0)
    y = df["is_overdue_t9"].fillna(0).astype(int)
    return X, y, features
