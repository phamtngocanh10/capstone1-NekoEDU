# AI01 – API Contract

Base path: `/api/v1/tuition`

Mọi endpoint yêu cầu header `X-API-Key: <AI_API_KEY>`, trả về `Content-Type: application/json`, và dùng `{"detail": "<message>"}` cho mã lỗi (`401`, `422`, `503`, `500`).

---

## `GET /api/v1/tuition/overview`

**Mô tả:** Tổng quan tình hình học phí kỳ hiện hành (`387` học sinh, đọc từ SQL Server `dbo.tuition_records`), đối soát khớp 100% từng đồng với sổ cái AI03 (`dbo.financial_ledger`).

**Response 200 (trích yếu):**
```json
{
  "status": "success",
  "total_students": 387,
  "paid_count": 329,
  "pending_count": 30,
  "overdue_count": 28,
  "sibling_discount_count": 84,
  "total_expected_vnd": 351250000,
  "total_collected_vnd": 299750000,
  "total_pending_vnd": 27125000,
  "total_overdue_vnd": 24375000,
  "collection_rate_pct": 85.34
}
```

---

## `GET /api/v1/tuition/debt-alerts`

**Mô tả:** Danh sách học sinh quá hạn và chờ xác minh kèm mức ưu tiên nhắc phí (sau buổi học số 4) và xác suất rủi ro từ mô hình AI01.

**Query Parameters:**
- `limit` (`int`, mặc định `50`, từ `1..500`): số học sinh tối đa trả về.

**Response 200 (trích yếu):**
```json
{
  "status": "success",
  "total_alerts": 58,
  "overdue_count": 28,
  "pending_count": 30,
  "alerts": [
    {
      "student_id": "HS003",
      "class_name": "Kid 1A",
      "payment_status": "OVERDUE",
      "amount_due_vnd": 1000000,
      "risk_level": "HIGH",
      "overdue_probability": 1.0,
      "recommended_action": "Liên hệ phụ huynh xác nhận công nợ ngay"
    }
  ]
}
```

---

## `POST /api/v1/tuition/calculate`

**Mô tả:** Tính học phí tự động chu kỳ 8 buổi theo bộ quy tắc nghiệp vụ AI01 (chiết khấu anh/chị/em 10%, khấu trừ vắng `> 4` buổi, khấu trừ trung tâm hủy buổi, chống âm `>= 0`, tách số dư `next_cycle_carry_over_vnd` và kiểm soát chống áp trùng `double_count_prevented`).

**Request Body:**
```json
{
  "level_group": "Kid",
  "has_sibling": true,
  "absent_sessions_prev": 5,
  "centre_cancelled_sessions": 1,
  "additional_deduction": 0,
  "prior_carry_over_vnd": 0,
  "deduction_reference_id": "DED-2026-09-001",
  "applied_deduction_ids": []
}
```

**Response 200 (trích yếu):**
```json
{
  "status": "success",
  "base_fee_vnd": 1000000,
  "sibling_discount_vnd": 100000,
  "absence_deduction_vnd": 625000,
  "centre_cancel_deduction_vnd": 125000,
  "final_payable_vnd": 150000,
  "next_cycle_carry_over_vnd": 0,
  "double_count_prevented": false
}
```

---

## `POST /api/v1/tuition/predict-risk`

**Mô tả:** Dự báo sớm xác suất trễ học phí chu kỳ kế tiếp cho một hồ sơ học sinh bằng kiến trúc Hybrid 2-Tier (Tầng 1 Rule-Based + Tầng 2 Calibrated `Gradient_Boosting` + giải thích SHAP + kịch bản What-If Counterfactual).

**Request Body:**
```json
{
  "student_id": "HS003",
  "has_sibling": false,
  "prev_cycle_status_1": "PAID",
  "prev_cycle_status_2": "PENDING",
  "absent_sessions_prev": 2,
  "days_since_enrollment": 45,
  "enrollment_month": 8,
  "level_group": "Kid",
  "has_deduction": false
}
```

**Response 200 (trích yếu):**
```json
{
  "status": "success",
  "student_id": "HS003",
  "overdue_probability": 0.4125,
  "risk_level": "MEDIUM",
  "is_overdue_predicted": true,
  "recommended_action": "Gửi tin nhắn Zalo nhắc phí lịch sự kèm lịch học bù",
  "model_version": "2.4.0",
  "recommended_interventions": [
    {
      "intervention": "Xác nhận hoàn tất thanh toán kỳ T-1",
      "parameter_change": "prev_cycle_status_2: PENDING -> PAID",
      "original_risk_pct": 41.25,
      "simulated_risk_pct": 4.12,
      "risk_reduction_pct": 37.13,
      "relative_reduction_pct": 90.01
    }
  ]
}
```
