"""Unit tests for AI01 Tuition Calculation Engine (Test cases TC-01 to TC-05, TC-07)."""
from __future__ import annotations

import pandas as pd
import pytest

from app.services.tuition_engine import (
    STANDARD_FEE_PER_CYCLE,
    calculate_fee,
    classify_debt_status,
    compute_collection_rate,
    get_debt_alerts,
)


def test_tc01_with_sibling_discount():
    """TC-01: Thêm học sinh có liên kết anh/chị/em -> Giảm 10%, học phí cơ sở 900.000đ."""
    res = calculate_fee(base_fee=1_000_000, has_sibling=True)
    assert res["discount_rate"] == 0.10
    assert res["discount_amount"] == 100_000
    assert res["cycle_base_fee"] == 900_000
    assert res["final_payable"] == 900_000


def test_tc02_no_sibling_discount():
    """TC-02: Học sinh không có quan hệ anh/chị/em -> Học phí cơ sở mặc định 1.000.000đ."""
    res = calculate_fee(base_fee=1_000_000, has_sibling=False)
    assert res["discount_rate"] == 0.0
    assert res["cycle_base_fee"] == 1_000_000
    assert res["final_payable"] == 1_000_000


def test_tc03_absent_4_sessions_no_deduction():
    """TC-03: Học sinh nghỉ 4/8 buổi -> Không phát sinh giảm trừ vắng học."""
    res = calculate_fee(base_fee=1_000_000, has_sibling=False, absent_sessions_prev=4)
    assert res["absent_deduction"] == 0
    assert res["final_payable"] == 1_000_000


def test_tc04_absent_5_sessions_generates_deduction():
    """TC-04: Học sinh nghỉ 5/8 buổi -> Khoản giảm 625.000đ trừ vào chu kỳ kế tiếp."""
    res = calculate_fee(base_fee=1_000_000, has_sibling=False, absent_sessions_prev=5)
    assert res["absent_deduction"] == 625_000
    assert res["final_payable"] == 375_000


def test_tc05_centre_cancels_1_session():
    """TC-05: Trung tâm hủy 1/8 buổi -> Trừ 125.000đ; buổi vẫn thuộc chu kỳ 8 buổi."""
    res = calculate_fee(base_fee=1_000_000, has_sibling=False, centre_cancelled_sessions=1)
    assert res["cancellation_deduction"] == 125_000
    assert res["final_payable"] == 875_000


def test_sibling_and_absent_combined():
    """Kiểm tra kết hợp: Có anh/em (900k) + nghỉ 5 buổi (-625k) -> nộp 275k (giống HS005 trong Excel)."""
    res = calculate_fee(base_fee=1_000_000, has_sibling=True, absent_sessions_prev=5)
    assert res["cycle_base_fee"] == 900_000
    assert res["absent_deduction"] == 625_000
    assert res["final_payable"] == 275_000


def test_payable_cannot_be_negative():
    """Bảo đảm học phí phải nộp không bao giờ bị âm."""
    res = calculate_fee(base_fee=1_000_000, has_sibling=True, absent_sessions_prev=8, centre_cancelled_sessions=2)
    assert res["final_payable"] == 0


def test_classify_debt_status():
    """Kiểm tra chuẩn hóa trạng thái nợ."""
    assert classify_debt_status("Đã nộp") == "PAID"
    assert classify_debt_status("Quá hạn (>4 buổi)") == "OVERDUE"
    assert classify_debt_status("Chờ xác minh") == "PENDING"
    assert classify_debt_status(None) == "PENDING"


def test_tc07_debt_alerts():
    """TC-07: Cảnh báo quá hạn sau 4 buổi đầu."""
    df = pd.DataFrame([
        {"student_id": "HS001", "full_name": "Nguyen A", "t9_status_norm": "OVERDUE", "t9_receivable": 1000000},
        {"student_id": "HS002", "full_name": "Tran B", "t9_status_norm": "PAID", "t9_receivable": 1000000},
    ])
    alerts = get_debt_alerts(df, "t9_status_norm")
    assert len(alerts) == 1
    assert alerts[0]["student_id"] == "HS001"
    assert alerts[0]["status"] == "OVERDUE"


def test_collection_rate():
    """Kiểm tra tỷ lệ thu nộp."""
    df = pd.DataFrame([
        {"t9_status_norm": "PAID"},
        {"t9_status_norm": "PAID"},
        {"t9_status_norm": "OVERDUE"},
        {"t9_status_norm": "PENDING"},
    ])
    rate = compute_collection_rate(df, "t9_status_norm")
    assert rate == 0.5
