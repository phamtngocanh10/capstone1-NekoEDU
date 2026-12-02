"""Pure-python calculation and risk warning engine for AI03 - Financial."""
from __future__ import annotations

import math
from typing import Any
import pandas as pd


RED_THRESHOLD = 0.80      # >= 80% is RED Warning
YELLOW_THRESHOLD = 0.70   # >= 70% and < 80% is YELLOW Attention


class FinancialInputError(ValueError):
    """Raised when financial inputs are invalid."""


class FinancialEngineError(FinancialInputError):
    """Alias for financial engine error."""


def classify_risk(ratio: float | None = None, expenses: float | None = None, revenue: float | None = None) -> dict[str, Any]:
    """Classify expense-to-revenue risk level according to Capstone specifications.
    
    Rules:
    - If revenue == 0: caught by ZeroDivisionError -> status is "KHÔNG_THỂ_TÍNH_TOÁN_DOANH_THU_BẰNG_0"
    - If ratio >= 0.80: RED Warning ("CẢNH BÁO (≥ 80%)")
    - If 0.70 <= ratio < 0.80: YELLOW Attention ("Chú ý (70–79%)")
    - If ratio < 0.70: GREEN Safe ("An toàn (< 80%)")
    """
    try:
        if expenses is not None and revenue is not None:
            calculated_ratio = expenses / revenue
        elif ratio is not None:
            calculated_ratio = float(ratio)
            if math.isnan(calculated_ratio):
                raise ZeroDivisionError("NaN ratio from zero revenue")
        else:
            raise ZeroDivisionError("Missing revenue or ratio value")

        ratio_rounded = round(float(calculated_ratio), 4)
        if ratio_rounded >= RED_THRESHOLD:
            return {
                "level": "RED",
                "label": "CẢNH BÁO (≥ 80%)",
                "ratio": ratio_rounded,
                "is_alert": True,
                "action_required": "Cần cắt giảm chi phí biến đổi và đẩy mạnh thu hồi công nợ ngay lập tức",
            }
        if ratio_rounded >= YELLOW_THRESHOLD:
            return {
                "level": "YELLOW",
                "label": "Chú ý (70–79%)",
                "ratio": ratio_rounded,
                "is_alert": False,
                "action_required": "Theo dõi sát sao các chi phí phát sinh",
            }
        return {
            "level": "GREEN",
            "label": "An toàn (< 80%)",
            "ratio": ratio_rounded,
            "is_alert": False,
            "action_required": "Duy trì cơ cấu chi phí hiện tại",
        }
    except ZeroDivisionError:
        return {
            "level": "UNKNOWN",
            "label": "KHÔNG_THỂ_TÍNH_TOÁN_DOANH_THU_BẰNG_0",
            "ratio": None,
            "is_alert": False,
            "action_required": "Kiểm tra doanh thu kỳ này trước khi tính toán tỷ lệ",
        }


def compute_health_score(df: pd.DataFrame) -> float:
    """Calculate Composite Financial Health Score (0 to 100).
    
    Factors:
    1. Average expense ratio (lower is better, max 50 pts).
    2. Zero warning months in recent periods (max 30 pts).
    3. Positive net cashflow margin (max 20 pts).
    """
    if df.empty or "total_expenses" not in df.columns or "actual_revenue" not in df.columns:
        return 50.0

    valid_df = df[df["actual_revenue"] > 0]
    if valid_df.empty:
        return 0.0

    avg_ratio = (valid_df["total_expenses"] / valid_df["actual_revenue"]).mean()
    # Score component 1: Ratio efficiency (40% ratio -> 50 pts, 90% ratio -> 10 pts)
    ratio_score = max(0.0, min(50.0, (1.0 - avg_ratio) * 100 * 0.8))

    # Score component 2: Safe months percentage
    red_count = (valid_df["total_expenses"] / valid_df["actual_revenue"] >= RED_THRESHOLD).sum()
    safe_pct = (len(valid_df) - red_count) / len(valid_df)
    safe_score = safe_pct * 30.0

    # Score component 3: Net income positivity
    net_positive = (valid_df["actual_revenue"] > valid_df["total_expenses"]).sum() / len(valid_df)
    net_score = net_positive * 20.0

    total_score = round(ratio_score + safe_score + net_score, 1)
    return max(0.0, min(100.0, total_score))
