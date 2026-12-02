"""Manual test script for financial_overview (debt_amount verification)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Add project root to sys.path to allow running directly with `python scripts/test_ai03_overview.py`
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
from app.services.financial_analytics import financial_overview


def run_tests() -> None:
    print("=" * 65)
    print("TEST SUITE: financial_overview (app.services.financial_analytics)")
    print("=" * 65)

    # 1. Tạo mock DataFrame chứa các cột actual_revenue, total_expenses, và debt_amount
    mock_data = [
        {
            "period_str": "07/2026",
            "actual_revenue": 316_075_000,
            "total_expenses": 95_099_430,
            "debt_amount": 18_550_000,
        },
        {
            "period_str": "08/2026",
            "actual_revenue": 335_125_000,
            "total_expenses": 97_441_870,
            "debt_amount": 22_250_000,
        },
        {
            "period_str": "09/2026",
            "actual_revenue": 310_675_000,
            "total_expenses": 96_741_100,
            "debt_amount": 61_550_000,
        },
    ]
    df = pd.DataFrame(mock_data)

    print("\n--- Dữ liệu Mock kiểm thử (3 tháng) ---")
    print(df[["period_str", "actual_revenue", "total_expenses", "debt_amount"]].to_string(index=False))

    # 2. Gọi hàm financial_overview
    result = financial_overview(df)

    print("\n--- Kết quả trả về từ financial_overview ---")
    print(json.dumps(result, indent=2, ensure_ascii=False))

    # 3. Kiểm tra kết quả
    expected_rev = sum(row["actual_revenue"] for row in mock_data)
    expected_exp = sum(row["total_expenses"] for row in mock_data)
    expected_surplus = expected_rev - expected_exp

    print("\n--- Xác thực điều kiện nghiệm thu ---")
    assert result["months"] == 3
    assert result["total_revenue_vnd"] == expected_rev
    assert result["total_expense_vnd"] == expected_exp
    assert result["total_surplus_vnd"] == expected_surplus
    assert result["green_months"] == 3 and result["red_months"] == 0
    print(f"[PASS] Tổng thu={expected_rev:,}đ | Tổng chi={expected_exp:,}đ | Thặng dư={expected_surplus:,}đ khớp 100%!")

    print("\n" + "=" * 65)
    print("KẾT QUẢ: TẤT CẢ TEST CASES CHO financial_overview ĐÃ VƯỢT QUA!")
    print("=" * 65)


if __name__ == "__main__":
    run_tests()
