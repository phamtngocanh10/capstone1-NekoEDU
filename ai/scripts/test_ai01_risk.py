"""Manual test script for classify_risk (ZeroDivisionError defensive handling)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Add project root to sys.path to allow running directly with `python scripts/test_ai01_risk.py`
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.financial_engine import classify_risk


def run_tests() -> None:
    print("=" * 65)
    print("TEST SUITE: classify_risk (app.services.financial_engine)")
    print("=" * 65)

    # 1. Trường hợp 1: Tính toán tỷ lệ bình thường (expenses=75,000,000, revenue=100,000,000)
    print("\n--- Trường hợp 1: Tính toán tỷ lệ bình thường ---")
    expenses_normal = 75_000_000
    revenue_normal = 100_000_000
    res_normal = classify_risk(expenses=expenses_normal, revenue=revenue_normal)
    print(f"Đầu vào: expenses = {expenses_normal:,} VNĐ, actual_revenue = {revenue_normal:,} VNĐ")
    print("Kết quả trả về:")
    print(json.dumps(res_normal, indent=2, ensure_ascii=False))

    expected_ratio = round(expenses_normal / revenue_normal, 4)
    assert res_normal["ratio"] == expected_ratio, f"Sai tỷ lệ: kỳ vọng {expected_ratio}, thực tế {res_normal['ratio']}"
    assert res_normal["level"] == "YELLOW", "Sai mức cảnh báo (kỳ vọng YELLOW cho 75%)"
    print(f"-> [PASS] Tính toán tỷ lệ bình thường thành công ({res_normal['ratio'] * 100}%).")

    # 2. Trường hợp 2: Cố tình ép actual_revenue = 0 để kích hoạt ZeroDivisionError
    print("\n--- Trường hợp 2: Cố tình ép actual_revenue = 0 ---")
    expenses_zero_rev = 50_000_000
    revenue_zero = 0
    res_zero = classify_risk(expenses=expenses_zero_rev, revenue=revenue_zero)
    print(f"Đầu vào: expenses = {expenses_zero_rev:,} VNĐ, actual_revenue = {revenue_zero} VNĐ")
    print("Kết quả trả về:")
    print(json.dumps(res_zero, indent=2, ensure_ascii=False))

    assert res_zero["level"] == "UNKNOWN", "Sai level: kỳ vọng UNKNOWN"
    assert res_zero["label"] == "KHÔNG_THỂ_TÍNH_TOÁN_DOANH_THU_BẰNG_0", (
        f"Sai nhãn thông báo: {res_zero['label']}"
    )
    assert res_zero["ratio"] is None, "Tỷ lệ phải là None khi chia cho 0"
    print("-> [PASS] Bắt lỗi ZeroDivisionError thành công và trả về đúng nhãn KHÔNG_THỂ_TÍNH_TOÁN_DOANH_THU_BẰNG_0!")

    print("\n" + "=" * 65)
    print("KẾT QUẢ: TẤT CẢ TEST CASES CHO classify_risk ĐÃ VƯỢT QUA!")
    print("=" * 65)


if __name__ == "__main__":
    run_tests()
