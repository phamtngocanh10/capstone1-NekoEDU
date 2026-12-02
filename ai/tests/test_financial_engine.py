"""Unit tests for AI03 Financial Risk Engine (TC-08 and edge cases)."""
from __future__ import annotations

import pandas as pd
import pytest

from app.services.financial_engine import classify_risk, compute_health_score
from app.services.financial_analytics import get_risk_warnings, financial_overview


def test_tc08_ratio_80_percent_is_red_alert():
    """TC-08: Tổng chi/tổng thu bằng hoặc vượt 80% -> Phát cảnh báo ngưỡng rủi ro ĐỎ."""
    risk_80 = classify_risk(0.80)
    assert risk_80["level"] == "RED"
    assert risk_80["is_alert"] is True
    assert "CẢNH BÁO" in risk_80["label"]

    risk_94 = classify_risk(0.9413)
    assert risk_94["level"] == "RED"
    assert risk_94["is_alert"] is True


def test_ratio_75_percent_is_yellow():
    """Tỷ lệ từ 70% đến 79.9% -> Mức Chú ý VÀNG."""
    risk_75 = classify_risk(0.75)
    assert risk_75["level"] == "YELLOW"
    assert risk_75["is_alert"] is False
    assert "Chú ý" in risk_75["label"]


def test_ratio_below_70_is_green():
    """Tỷ lệ dưới 70% -> Mức An toàn XANH."""
    risk_45 = classify_risk(0.4549)
    assert risk_45["level"] == "GREEN"
    assert risk_45["is_alert"] is False
    assert "An toàn" in risk_45["label"]


def test_zero_revenue_safe_handling():
    """Trường hợp doanh thu = 0 hoặc None -> Xử lý an toàn, không bị crash chia cho 0."""
    risk_zero = classify_risk(None)
    assert risk_zero["level"] == "UNKNOWN"
    assert "DOANH_THU_BẰNG_0" in risk_zero["label"]
    assert risk_zero["is_alert"] is False


def test_get_risk_warnings_only_returns_red():
    """Chỉ trả về các tháng có cảnh báo ĐỎ (>= 80%)."""
    df = pd.DataFrame([
        {"period_str": "09/2025", "actual_revenue": 100_000_000, "total_expenses": 94_000_000}, # 94% -> RED
        {"period_str": "10/2025", "actual_revenue": 100_000_000, "total_expenses": 75_000_000}, # 75% -> YELLOW
        {"period_str": "11/2025", "actual_revenue": 100_000_000, "total_expenses": 50_000_000}, # 50% -> GREEN
    ])
    warnings = get_risk_warnings(df)
    assert len(warnings) == 1
    assert warnings[0]["period"] == "09/2025"
    assert warnings[0]["ratio_pct"] == 94.0


def test_financial_health_score_bounds():
    """Chỉ số sức khỏe tài chính nằm trong khoảng 0 - 100."""
    df = pd.DataFrame([
        {"actual_revenue": 100_000_000, "total_expenses": 50_000_000},
        {"actual_revenue": 120_000_000, "total_expenses": 60_000_000},
    ])
    score = compute_health_score(df)
    assert 0 <= score <= 100
    assert score >= 70.0  # Safe finances should have high score
