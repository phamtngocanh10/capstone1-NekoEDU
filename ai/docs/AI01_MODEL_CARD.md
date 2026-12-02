# AI01 – Model Card: Hybrid Tuition Late-Payment Early-Warning System (v2.4.0)

## 1. Tổng quan mô hình

| Mục | Giá trị |
|---|---|
| **Phân hệ** | AI01 – Tuition Fee Engine, Early-Warning Risk & Debt Management |
| **Kiến trúc** | **Hybrid 2-Tier**: Tầng 1 Rule-Based (100% chính xác cho nợ quá hạn thực tế `OVERDUE` hoặc vắng $\ge 4$ buổi) + Tầng 2 Calibrated ML Early-Warning (Sigmoid 5-Fold CV + SHAP giải thích cục bộ + What-If Counterfactual) |
| **Phiên bản** | `2.4.0` |
| **Mô hình chiến thắng** | `Stacking_Ensemble_GB_XGB_RF` (`GB + XGB + RF` meta-learner `LogisticRegression(C=1.0)` + Calibrated 5-Fold Sigmoid) |
| **Kiểm chứng chống học vẹt (12M Test Holdout)** | **Train ROC-AUC = 0.9127** \| **Val ROC-AUC = 0.8700** \| **Test ROC-AUC = 0.9618** \| **Gap = `-0.0491`** (**PASS / PROMOTED**) |
| **Chỉ số Kiểm thử Độc lập (`2025-09 → 2026-08`, mẫu dương `14.32%`)** | **F1 = 0.8686** \| **F2 = 0.8931** \| **PR-AUC = 0.8704** \| **Precision = 0.8307** \| **Recall = 0.9101** \| **Accuracy = 0.9606** (`2,409` mẫu Test) |
| **Đánh giá Đa cửa sổ (Multi-Window Expanding CV – 4 cửa sổ 6 tháng)** | **ROC-AUC = `0.9446 ± 0.0210`** \| **PR-AUC = `0.8384 ± 0.0337`** \| **F1 = `0.8560 ± 0.0231`** \| **Gap trung bình = `-0.0486`** |
| **Artifact** | `models/tuition_risk_model.pkl`, `models/tuition_model_metadata.json`, `models/tuition_training_report.json` |

---

## 2. Dữ liệu huấn luyện & Phân tách chống rò rỉ

- **Nguồn dữ liệu:** Đọc trực tiếp từ SQL Server (`dbo.tuition_historical_cycles` gồm **15,538 chu kỳ lịch sử** trải đều **83 chu kỳ tháng liên tục `2019-10 → 2026-08` (`0` tháng khuyết)** + kỳ hiện tại `2026-09` = **84 tháng**, kết hợp đầy đủ 6 file sổ năm học `NEKO_Edu_NamHoc_2019_2020..2024_2025.xlsx` và sổ hiện hành `NEKO_Edu_387HS_DayDu_6Sheet.xlsx`).
- **Tách tầng nghiệp vụ:** Các học sinh đã quá hạn thực tế ở chu kỳ liền trước (`t8 == OVERDUE` hoặc `absent_sessions >= 4`) được xử lý ở Tầng 1 Rule-Based (`overdue_probability = 1.0`). Mô hình Production (`Gradient_Boosting`, được Promotion Gate bảo toàn do đạt điểm OOS cao nhất trên cửa sổ kiểm thử 12 tháng cuối `2025-09 → 2026-08` với `2,409` mẫu) chỉ dự báo sớm các học sinh chưa quá hạn, bao gồm nhóm Cold-Start `< 25 ngày`.
- **Khóa chặt tập Test thời gian & Anti-Overfitting Gate:** Khóa chặt **12 tháng gần nhất (`cycle_month >= 2025-09`)** làm tập Test độc lập (`train_test_month_overlap = 0`). Mọi bước chọn siêu tham số và tối ưu ngưỡng (`optimal_threshold = 0.3224`) chỉ chạy trên tập Train/Validation (ràng buộc `Precision >= 40%`). Promotion Gate tự động từ chối nếu `Generalization Gap > 0.05` hoặc `ROC-AUC >= 0.99`.

---

## 3. Hệ thống 14 đặc trưng (`TUITION_ENRICHED_FEATURES`)

1. `has_sibling_num`: Có anh/chị/em cùng theo học (hưởng chiết khấu gia đình 10%).
2. `t7_status_code`: Trạng thái thanh toán chu kỳ $T-2$ (`0=PAID`, `1=PENDING`, `2=OVERDUE`).
3. `t8_status_code`: Trạng thái thanh toán chu kỳ $T-1$.
4. `is_centre_cancel_deduction`: Giảm trừ do trung tâm hủy buổi/nghỉ lễ (tách nhiễu khỏi vắng cá nhân).
5. `is_student_absent_deduction`: Giảm trừ do học viên vắng $> 4$ buổi.
6. `absent_rate_prev`: Tỷ lệ buổi vắng trong chu kỳ 8 buổi gần nhất.
7. `days_since_enrollment`: Thâm niên theo học tại trung tâm.
8. `enrollment_month`: Tháng nhập học.
9. `level_group_code`: Cấp độ chương trình (`0=Kindy`, `1=Kid`, `2=Teen`).
10. `sibling_payment_risk_flag`: Anh/chị/em cùng SĐT phụ huynh từng chậm đóng học phí.
11. `paid_streak_2m`: Số chu kỳ đóng đúng hạn liên tiếp trong 2 kỳ gần nhất.
12. `tenure_x_absent`: Tương tác tỷ lệ vắng học sớm ở học viên mới nhập học.
13. `loyal_pending_guard`: Chốt chặn bảo vệ học viên gắn bó có lịch sử đóng đúng hạn đang chờ đối soát `PENDING`.
14. `sudden_absence_spike`: Tín hiệu tăng vọt buổi nghỉ đột ngột trên nền hồ sơ đang chờ thu.

---

## 4. Giải thích cục bộ SHAP & Quy tắc sử dụng có trách nhiệm

- **Hồ sơ rủi ro (`MEDIUM` / `HIGH`):** Trả về Top 2–3 đặc trưng đẩy xác suất trễ hạn lên cao kèm tỷ trọng tác động (%) và kịch bản **What-If Counterfactual** để Manager chủ động nhắc phí qua Zalo/Email trước buổi học số 4.
- **Hồ sơ an toàn (`LOW`):** Trả về Top 2 đặc trưng bảo vệ `(giảm rủi ro)` giúp nhân viên giáo vụ nắm rõ lý do hồ sơ ổn định.
- **Đối soát kế toán đồng nhất AI01 ↔ AI03:** Endpoint `GET /api/v1/tuition/overview` bóc tách đầy đủ 3 nhóm `paid_count` + `pending_count` + `overdue_count = 387` học sinh và khớp chính xác từng đồng với sổ cái `dbo.financial_ledger` kỳ `2026-09`.
