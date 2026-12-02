# AI03 - Phạm vi triển khai (Phân tích & Dự báo Tài chính Đa năm 84 Tháng)

## 1. Mục tiêu
AI03 là hệ thống phân tích, giám sát dòng tiền, phát hiện sớm nguy cơ thâm hụt tài chính và dự báo doanh thu & lợi nhuận theo mùa vụ cho trung tâm NEKO Edu.

## 2. Trong phạm vi (In-Scope)
- **Dữ liệu huấn luyện đa năm:** 84 tháng liên tục (`2019-10` – `2026-09`) đọc trực tiếp từ SQL Server (`dbo.financial_ledger`, `197` chứng từ phủ kín 7 năm `2020–2026` trong `dbo.cashbook_vouchers`) và đồng bộ ra `data/processed/financial_data.csv` (7 chu kỳ năm học đầy đủ).
- **Quy trình kiểm thử khách quan (Strict 12-Month Out-of-Time Holdout):** 60 tháng Train ban đầu (`2019-10` – `2024-09`) + 12 kỳ Validation (`2024-10` – `2025-09`) + **12 kỳ Kiểm thử độc lập (`2025-10` – `2026-09`)**, đối sánh trực tiếp với `Baseline_Drift`, `Seasonal_Naive_12M`, `Last_Month`, `Rolling_3`, `Rolling_6`, `WMA_3`.
- **Mô hình Doanh thu chiến thắng (`voting_ridge_poisson_histgb_3_1_1`):** Đạt **Test WAPE 5.47%** (`MAE = 17.74 triệu VNĐ`, `Train WAPE = 3.42%`, `Val WAPE = 3.76%`, `Gap = +2.05% <= 5%` — **Anti-Overfitting Gate PASS**), đánh bại hoàn toàn ngoại suy tuyến tính `Drift` (`WAPE 8.44%`) và mọi Baseline, kèm khoảng dự báo kinh nghiệm 80% và trường `risk_adjusted_revenue_vnd` liên thông trực tiếp dữ liệu AI01 + AI02.
- **Mô hình Chi phí & Lợi nhuận (`financial_cost_model.pkl`):** Đấu giải Walk-Forward CV 3 họ mô hình (`Ridge_Standardized` vs `ElasticNet` vs `XGBRegressor max_depth<=3`) — **`Ridge_Standardized`** chiến thắng với 12 kỳ OOS **MAE = 25.89 triệu VNĐ** (giảm ~4.6–6.4 triệu/tháng so với XGBoost cũ) + bóc tách SHAP tuyến tính chính xác.
- **Phân biệt doanh thu đã xác minh vs chờ xác minh:** Endpoint `/api/v1/financial/summary` tách bạch `verified_revenue_vnd` (thực thu đã xác minh), `pending_verification_revenue_vnd` (khoản đang chờ xác minh) và `overdue_debt_vnd` (công nợ quá hạn), khớp 100% từng đồng với AI01 kỳ `2026-09`.
- **Công thức Tỷ lệ rủi ro:** $\text{Tỷ lệ Chi/Thu} = \frac{\text{Tổng chi phí}}{\text{Thực thu học phí}}$.
- **Ngưỡng cảnh báo đa tầng (phủ đầy đủ 3 tầng trên 84 tháng: `71 GREEN`, `5 YELLOW`, `8 RED`):**
  - 🔴 **CẢNH BÁO ĐỎ ($\ge 80\%$):** Bắt buộc hành động cắt giảm chi phí biến đổi và đẩy mạnh thu nợ (TC-08).
  - 🟡 **CHÚ Ý VÀNG ($70\% - 79.9\%$):** Cần theo dõi sát sao.
  - 🟢 **AN TOÀN XANH ($< 70\%$):** Tình hình tài chính khỏe mạnh.
- **Xử lý biên an toàn (Zero-Division Safe):** Khi doanh thu thực nhận $= 0$, hệ thống trả trạng thái `KHÔNG_THỂ_TÍNH_TOÁN_DOANH_THU_BẰNG_0` thay vì gây lỗi ứng dụng.

## 3. Ngoài phạm vi (Out-of-Scope)
- Tự động thay đổi biểu phí hoặc tự động cắt giảm lương nhân viên.
- Phê duyệt chứng từ chi phí kế toán.

## 4. Bàn giao kỹ thuật
- Engine: `app/services/financial_engine.py`, `app/services/financial_analytics.py`, `app/api/ai_router.py`
- Training Pipeline: `training/financial_features.py`, `training/financial_baselines.py`, `training/financial_model_selection.py`, `scripts/train_financial_from_db.py`
- Model Artifacts: `models/financial_forecast.pkl`, `models/financial_cost_model.pkl`, `models/financial_model_metadata.json`, `models/financial_training_report.json`
