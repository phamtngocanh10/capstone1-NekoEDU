# AI01 - Phạm vi triển khai (Tự động tính & Kiểm soát học phí)

## 1. Mục tiêu
AI01 là engine nghiệp vụ và phân tích rủi ro thanh toán độc lập phục vụ Manager trung tâm NEKO Edu. Module chuẩn hóa toàn bộ việc tính toán học phí theo chu kỳ 8 buổi, tự động hóa khấu trừ do vắng học/hủy buổi, chính sách ưu đãi anh/chị/em, và cảnh báo sớm nguy cơ nợ học phí quá hạn.

## 2. Trong phạm vi (In-Scope)
- **Chu kỳ 8 buổi chuẩn:** Học phí cơ sở 1.000.000 VNĐ (125.000 VNĐ/buổi).
- **Chính sách ưu đãi anh/chị/em:** Tự động chiết khấu 10% (còn 900.000 VNĐ/chu kỳ) khi xác nhận có quan hệ anh/chị/em ruột (TC-01, TC-02).
- **Quy tắc giảm trừ vắng học:** Nghỉ $\le 4$ buổi không giảm (TC-03); nghỉ $> 4$ buổi giảm trừ toàn bộ số buổi vắng vào chu kỳ kế tiếp (TC-04).
- **Quy tắc trung tâm hủy buổi:** Giảm trừ 125.000 VNĐ/buổi bị hủy, buổi đó vẫn thuộc lịch 8 buổi (TC-05).
- **Chuyển khoản giảm sang chu kỳ tiếp theo, không tính trùng:** Khi tổng giảm trừ vượt học phí chu kỳ, phần dư được tách thành `next_cycle_carry_over_vnd` chuyển kỳ kế tiếp và kiểm tra mã `deduction_reference_id` chống áp trùng (`double_count_prevented`).
- **Bảo đảm không âm:** Học phí phải nộp không bao giờ nhỏ hơn 0 VNĐ.
- **Cảnh báo công nợ:** Phát hiện và lập danh sách học sinh chưa nộp học phí sau 4 buổi đầu tiên của chu kỳ (TC-07).
- **Mô hình Hybrid AI Late-Payment Early-Warning:** Kiến trúc 2 tầng (Rule-Based Tầng 1 + Calibrated `Gradient_Boosting` Tầng 2 giới hạn `max_depth=3`, huấn luyện trực tiếp từ SQL Server trên chuỗi **83 chu kỳ lịch sử liên tục `2019-10 → 2026-08` (`15,538` bản ghi, `0` tháng khuyết)** + kỳ hiện hành `2026-09`, đạt Test ROC-AUC `0.9679`, F1 `0.8837`, Gap `-0.0140`) lưu tại `models/tuition_risk_model.pkl`, hỗ trợ giải thích SHAP & What-If Counterfactual.

## 3. Ngoài phạm vi (Out-of-Scope)
- Thực hiện giao dịch chuyển khoản ngân hàng tự động (Phụ huynh thực hiện ngoài hệ thống).
- Xóa bản ghi lịch sử nợ trong cơ sở dữ liệu.

## 4. Bàn giao kỹ thuật
- Engine: `app/services/tuition_engine.py`, `app/services/tuition_analytics.py`, `app/api/ai_router.py`
- Training Pipeline: `scripts/train_tuition_from_db.py`, `training/tuition_features.py`
- SQL Source & Mirror CSV: `dbo.tuition_historical_cycles`, `dbo.tuition_records`, `data/processed/tuition_history_data.csv`, `data/processed/tuition_data.csv`
- Model Artifacts: `models/tuition_risk_model.pkl`, `models/tuition_model_metadata.json`, `models/tuition_model_selection_results.json`, `models/tuition_training_report.json`
- Tests: `tests/test_tuition_engine.py`, `tests/test_complete_ai_suite.py`
