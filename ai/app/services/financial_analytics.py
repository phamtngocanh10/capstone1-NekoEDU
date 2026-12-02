# filepath: app/services/financial_analytics.py
"""Financial analytics and summary aggregation for AI03."""
from __future__ import annotations

from typing import Any
import pandas as pd
from app.services.financial_engine import FinancialInputError, classify_risk


def financial_overview(df: pd.DataFrame) -> dict[str, Any]:
    """Aggregate total financials across all recorded months."""
    if df.empty:
        raise FinancialInputError("DataFrame must not be empty")

    rev_col = "thuc_thu_hoc_phi" if "thuc_thu_hoc_phi" in df.columns else "actual_revenue"
    exp_col = "tong_chi_phi" if "tong_chi_phi" in df.columns else "total_expenses"
    period_col = "thang_nam" if "thang_nam" in df.columns else ("period_str" if "period_str" in df.columns else "period_month")
    student_col = "so_hs_dang_hoc" if "so_hs_dang_hoc" in df.columns else "student_count"

    total_revenue = int(df[rev_col].sum())
    total_expenses = int(df[exp_col].sum())
    surplus = total_revenue - total_expenses
    months = len(df)
    
    ratios = (df[exp_col] / df[rev_col]).replace([float("inf"), -float("inf")], 0).fillna(0)
    avg_ratio_pct = round(float(ratios.mean() * 100), 2)

    red_months = 0
    yellow_months = 0
    green_months = 0

    for r in ratios:
        if r >= 0.80:
            red_months += 1
        elif r >= 0.70:
            yellow_months += 1
        else:
            green_months += 1

    avg_students = float(df[student_col].mean()) if student_col in df.columns else 0.0

    return {
        "months": months,
        "total_revenue_vnd": total_revenue,
        "total_expense_vnd": total_expenses,
        "total_surplus_vnd": surplus,
        "data_period": {
            "from": str(df[period_col].iloc[0]) if period_col in df.columns else "",
            "to": str(df[period_col].iloc[-1]) if period_col in df.columns else "",
        },
        "avg_risk_ratio_pct": avg_ratio_pct,
        "red_months": red_months,
        "yellow_months": yellow_months,
        "green_months": green_months,
        "avg_students": avg_students,
    }


def monthly_trend(df: pd.DataFrame) -> dict[str, Any]:
    """Calculate month-over-month trend in revenues, expenses, and risk status."""
    if df.empty:
        raise FinancialInputError("DataFrame must not be empty")

    period_col = "thang_nam" if "thang_nam" in df.columns else "period_str"
    rev_col = "thuc_thu_hoc_phi" if "thuc_thu_hoc_phi" in df.columns else "actual_revenue"
    exp_col = "tong_chi_phi" if "tong_chi_phi" in df.columns else "total_expenses"
    student_col = "so_hs_dang_hoc" if "so_hs_dang_hoc" in df.columns else "student_count"

    data = []
    prev_ratio: float | None = None

    for _, row in df.iterrows():
        rev = float(row[rev_col])
        exp = float(row[exp_col])
        surplus = rev - exp
        ratio = exp / rev if rev > 0 else 0.0
        risk_info = classify_risk(expenses=exp, revenue=rev)
        
        ratio_change = round(ratio - prev_ratio, 4) if prev_ratio is not None else None
        prev_ratio = ratio

        data.append({
            "month": str(row[period_col]),
            "students": int(row[student_col]) if student_col in row else 0,
            "revenue_vnd": int(rev),
            "expense_vnd": int(exp),
            "surplus_vnd": int(surplus),
            "risk_ratio": round(ratio, 4),
            "risk_label": risk_info["label"],
            "risk_ratio_change": ratio_change,
        })

    return {"data": data}


def cost_breakdown(df: pd.DataFrame) -> dict[str, Any]:
    """Breakdown expenses into fixed and variable categories."""
    if df.empty:
        raise FinancialInputError("DataFrame must not be empty")

    fixed_cols = [
        ("thue_mat_bang", "Thuê mặt bằng"),
        ("don_ve_sinh", "Dọn vệ sinh"),
        ("luong_co_ban_gv_vn", "Lương cơ bản GV VN"),
    ]
    var_cols = [
        ("thuong_hd_gv_vn", "Thưởng HĐ GV VN"),
        ("luong_gv_nuoc_ngoai", "Lương GV nước ngoài"),
        ("luong_tro_giang_ta", "Lương trợ giảng TA"),
        ("dien_nuoc_internet", "Điện nước Internet"),
        ("do_van_phong_in_an", "Đồ văn phòng in ấn"),
        ("bao_tri_sua_chua", "Bảo trì sửa chữa"),
        ("marketing_su_kien", "Marketing & Sự kiện"),
    ]

    total_fixed = 0
    total_variable = 0
    categories = []

    for col, name in fixed_cols:
        if col in df.columns:
            val = int(df[col].sum())
            total_fixed += val
            categories.append({"name": name, "type": "fixed", "total_vnd": val})

    for col, name in var_cols:
        if col in df.columns:
            val = int(df[col].sum())
            total_variable += val
            categories.append({"name": name, "type": "variable", "total_vnd": val})

    categories.sort(key=lambda x: x["total_vnd"], reverse=True)
    all_costs = total_fixed + total_variable
    fixed_pct = round((total_fixed / all_costs) * 100, 2) if all_costs > 0 else 0.0
    var_pct = round((total_variable / all_costs) * 100, 2) if all_costs > 0 else 0.0

    return {
        "total_fixed_costs_vnd": total_fixed,
        "total_variable_costs_vnd": total_variable,
        "fixed_pct": fixed_pct,
        "variable_pct": var_pct,
        "categories": categories,
    }


def revenue_vs_expense_trend(df: pd.DataFrame) -> dict[str, Any]:
    """Track monthly surplus or deficit direction."""
    if df.empty:
        raise FinancialInputError("DataFrame must not be empty")

    period_col = "thang_nam" if "thang_nam" in df.columns else "period_str"
    rev_col = "thuc_thu_hoc_phi" if "thuc_thu_hoc_phi" in df.columns else "actual_revenue"
    exp_col = "tong_chi_phi" if "tong_chi_phi" in df.columns else "total_expenses"

    data = []
    for _, row in df.iterrows():
        rev = int(row[rev_col])
        exp = int(row[exp_col])
        surplus = rev - exp
        direction = "surplus" if surplus >= 0 else "deficit"
        data.append({
            "month": str(row[period_col]),
            "actual_revenue_vnd": rev,
            "total_expense_vnd": exp,
            "surplus_vnd": surplus,
            "direction": direction,
        })

    return {"data": data}


def debt_summary(df: pd.DataFrame) -> dict[str, Any]:
    """Aggregate unverified receivables / debt over time."""
    if df.empty or "cong_no_cho_xac_minh" not in df.columns:
        raise FinancialInputError("DataFrame must contain 'cong_no_cho_xac_minh'")

    period_col = "thang_nam" if "thang_nam" in df.columns else "period_str"
    total_debt = int(df["cong_no_cho_xac_minh"].sum())
    max_idx = df["cong_no_cho_xac_minh"].idxmax()
    max_row = df.loc[max_idx]
    max_month = str(max_row[period_col])
    max_debt = int(max_row["cong_no_cho_xac_minh"])
    avg_debt = float(df["cong_no_cho_xac_minh"].mean())

    months = [
        {"month": str(row[period_col]), "debt_vnd": int(row["cong_no_cho_xac_minh"])}
        for _, row in df.iterrows()
    ]

    return {
        "total_debt_vnd": total_debt,
        "max_debt_month": max_month,
        "max_debt_vnd": max_debt,
        "avg_debt_per_month_vnd": avg_debt,
        "months": months,
    }


def get_risk_warnings(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Return only months where expense/revenue ratio >= 80% (RED warning)."""
    if df.empty:
        return []

    warnings = []
    rev_col = "thuc_thu_hoc_phi" if "thuc_thu_hoc_phi" in df.columns else "actual_revenue"
    exp_col = "tong_chi_phi" if "tong_chi_phi" in df.columns else "total_expenses"
    period_col = "thang_nam" if "thang_nam" in df.columns else ("period_str" if "period_str" in df.columns else "period_month")

    for _, row in df.iterrows():
        rev = float(row.get(rev_col, 0))
        exp = float(row.get(exp_col, 0))
        ratio = exp / rev if rev > 0 else None
        risk = classify_risk(ratio)
        if risk["level"] == "RED":
            warnings.append({
                "period": str(row.get(period_col, "")),
                "actual_revenue": int(rev),
                "total_expenses": int(exp),
                "ratio_pct": round(ratio * 100, 2) if ratio else 0.0,
                "status": risk["label"],
                "action_required": risk["action_required"],
            })
    return warnings

