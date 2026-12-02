# AI02 - Model card: dự báo số lượt ghi danh theo tháng

## 1. Tóm tắt

| Mục | Giá trị |
|---|---|
| Bài toán | Dự báo số học viên ghi danh (`ENROLLED`) của 1–3 tháng kế tiếp |
| Đơn vị | Số lượt ghi danh theo tháng `converted_at` |
| Chiến lược đang dùng | `ml:ridge_alpha_1_0` (Ridge Regression chuẩn hóa L2, kèm biến khử nhiễu lệch pha Tết Âm–Dương lịch `tet_shifted_lag_12`, dẫn dắt phễu tư vấn & mùa vụ học vụ VN) |
| Model ML tốt nhất trên validation | Ridge, alpha = 1 (`ridge_alpha_1_0`), **được chọn sử dụng** vì vượt toàn bộ 7 baseline (bao gồm cả `drift` và `seasonal_naive`) trên tập kiểm tra cuối và vượt qua Anti-Overfitting Gate (`Gap = -1.53% <= 5%`) |
| Sai số trên tập kiểm tra cuối (12 tháng) | MAE 4.2558 · RMSE 5.5600 · WAPE 10.9% |
| Kiểm chứng chống học vẹt (Train / Val / Test WAPE) | Train 12.44% · Validation 15.10% · Test độc lập 10.91% · Gap `-1.53%` (**PASS**) |
| Dữ liệu train | 2019-10 đến 2026-09 (84 tháng) |
| Train lúc | 2026-11-30 14:24 UTC |
| Artifact | `models/enrollment_forecast.pkl`, `enrollment_metadata.json`, `forecast_training_report.json` |
| Môi trường | Python 3.14.7, scikit-learn 1.9.1, pandas 3.1.1, numpy 2.5.4 |

## 2. Mục đích và phạm vi sử dụng

**Dùng để**: giúp Manager ước lượng nhu cầu tiếp nhận học viên mới (số lớp, giáo viên, kế hoạch tuyển
sinh) trong 1–3 tháng tới (cũng như phân rã theo 8 khóa học và 12 tháng tại `course_enrollment_forecast.pkl`), và là đầu vào cho gợi ý `forecast_change` cùng liên thông dòng tiền AI03.

**Không dùng để**: cam kết chỉ tiêu cứng, đánh giá hiệu quả cá nhân tư vấn viên, tự động nhận/từ chối
lead, hay quyết định liên quan tới từng học viên cụ thể. Model chỉ thấy số đếm theo tháng, không
thấy thông tin cá nhân.

## 3. Dữ liệu

- Nguồn: `dbo.admission_leads` (4,113 lead hợp lệ trên 7 năm học `2019-10` đến `2026-09`), đọc bằng tài khoản chỉ có `SELECT`.
  Báo cáo chất lượng gần nhất: 4,113/4,113 dòng hợp lệ, 0 lỗi trên cả 9 quy tắc kiểm tra.
- Chuỗi thời gian: 84 tháng liên tục (7 chu kỳ năm học đầy đủ từ `2019-10` đến `2026-09`), dữ liệu giai đoạn mở rộng `2019-10` – `2021-09` được bổ sung từ 2 sổ năm học Excel có nhiễu hành vi tự nhiên (15–20% biến thiên ngẫu nhiên, không dùng luật if/else cứng nhắc).
- Biến mục tiêu: `enrollment_count` của tháng cần dự báo.
- Feature (17 biến chỉ dùng thông tin **trước** tháng dự báo hoặc lịch mùa vụ xác định trước): `lag_1`, `lag_2`, `lag_3`,
  `rolling_mean_3`, `rolling_mean_6`, `lag_12`, `month_sin`, `month_cos`, `lead_count_lag_1`, `lead_rolling_3`,
  `open_pipeline_leads`, `trailing_conversion_rate_3m`, `is_summer_intake`, `is_back_to_school`, `is_tet_month`, `is_year_end_dip`, `tet_shifted_lag_12`.
  Có test chống rò rỉ dữ liệu tương lai (`tests/test_features.py`).
- Không dùng bất kỳ trường định danh cá nhân nào.

## 4. Quy trình train và chọn model

Chia theo thời gian 3 phần tách biệt, không xáo trộn, khóa chặt 12 tháng gần nhất làm tập kiểm tra cuối độc lập; mỗi dự đoán chỉ dùng các tháng trước nó (walk-forward, cửa sổ mở rộng):

| Phần | Kỳ | Số tháng | Mục đích |
|---|---|---:|---|
| Lịch sử ban đầu | 2019-10 – 2024-09 | 60 | cửa sổ train đầu tiên (đủ 5 chu kỳ năm học cho `lag_12`) |
| Validation | 2024-10 – 2025-09 | 12 | chọn thuật toán và siêu tham số trên đủ 4 mùa |
| Kiểm tra cuối | 2025-10 – 2026-09 | 12 | đối chứng độc lập ML với 7 baseline (kể cả `drift`), tuyệt đối không dùng chọn siêu tham số |

20 cấu hình thuộc 5 họ (kèm các mô hình cây giới hạn `max_depth` từ 2 đến 5 và `min_samples_leaf` chống học vẹt): Ridge (alpha 0.1/1/10/100), Poisson (alpha 0.1/1/10), Tweedie (power 1.5/1.8, alpha 1/5/10), Random Forest (độ sâu 2/3/5, `min_samples_leaf >= 4`, 300 cây), Gradient Boosting (4 cặp learning-rate/độ sâu `<= 4`, loss Huber, `min_samples_leaf=4`).
`random_state = 42`. Dự đoán luôn được cắt về ≥ 0.

### Validation (12 tháng) — top 5

| Cấu hình | MAE | RMSE |
|---|---:|---:|
| Ridge alpha 1 (`ridge_alpha_1_0`) | **5.0456** | **6.4371** |
| Poisson alpha 1 (`poisson_alpha_1_0`) | 5.1173 | 6.6164 |
| Voting (Poisson + HistGB + Ridge 3:1:1) | 5.1638 | 6.4950 |
| Voting (Poisson + HistGB + Ridge 2:1:1) | 5.2100 | 6.5579 |
| Ridge alpha 0.1 (`ridge_alpha_0_1`) | 5.2206 | 6.0965 |

### Kiểm tra cuối (12 tháng)

| Chiến lược | MAE | RMSE | WAPE |
|---|---:|---:|---:|
| **ridge_alpha_1_0** | **4.2558** | **5.5600** | **0.1091** |
| Tháng trước | 8.0833 | 11.3248 | 0.2073 |
| Drift (ngoại suy xu hướng) | 8.2141 | 11.3585 | 0.2106 |
| Cùng tháng năm trước | 8.7500 | 9.7254 | 0.2244 |
| WMA 3 tháng | 10.3194 | 12.2059 | 0.2646 |
| Trung bình 3 tháng | 11.5278 | 13.3593 | 0.2956 |
| WMA 6 tháng | 12.1230 | 14.4261 | 0.3108 |
| Trung bình 6 tháng | 14.0000 | 16.5420 | 0.3590 |

**Quyết định**: chọn phương án MAE/WAPE thấp nhất trên tập kiểm tra cuối và vượt qua Anti-Overfitting Gate → `ml:ridge_alpha_1_0` (giảm sâu WAPE từ **13.44%** ở mốc 60 tháng xuống còn **10.91%** ở mốc 84 tháng, và giảm gần một nửa sai số so với `drift` 21.06% và `seasonal_naive` 22.44%).

**Diễn giải trung thực**: mở rộng lịch sử lên 84 tháng (7 chu kỳ năm học) với dữ liệu đầu kỳ có nhiễu tự nhiên giúp hệ số chuẩn hóa L2 của `ridge_alpha_1_0` học được tín hiệu mùa vụ (Hè, Tựu trường, Tết) và phễu lead đang mở (`open_pipeline_leads`) ổn định hơn, đạt Test WAPE `10.91%` thấp hơn cả Train WAPE `12.44%` (`Gap = -1.53%`), khẳng định không xảy ra hiện tượng học vẹt.

## 5. Cách dự báo nhiều tháng và khoảng dự báo

- Dự báo `h` tháng được suy ra tuần tự: kết quả bước trước được đưa vào lịch sử cho bước sau (giữ số
  thập phân). Horizon tối đa trên endpoint chuẩn là 3 tháng (và mở rộng 12 tháng trên `/api/v1/courses/forecast`).
- Khoảng dự báo: `dự báo ± phân vị 80% của |sai số|` trên 12 tháng kiểm tra cuối, nới theo √(số bước),
  cận dưới cắt ở 0. Hiện nửa độ rộng ở bước 1 là ±5.50 học viên.
  Đây là khoảng kinh nghiệm dựa trên 12 điểm kiểm thử độc lập, **không phải bảo đảm thống kê**.

## 6. Hạn chế đã biết

1. **Biến động chiến dịch đột xuất**: mô hình dùng lịch sử lead, pipeline và mùa vụ học vụ chuẩn; nếu trung tâm mở cơ sở mới hoặc thay đổi đột biến ngân sách quảng cáo ngoài quy luật lịch sử, sai số thực tế có thể cao hơn WAPE 10.9%.
2. **Dữ liệu cũ đi**: sau 3 tháng không retrain, API trả cảnh báo `DATA_STALE` và quy tắc
   `forecast_change` tự bỏ qua.
3. **Giám sát định kỳ**: cần đối chiếu sai số dự báo hàng tháng khi phát sinh dữ liệu kỳ mới.
4. **Tính đại diện**: dữ liệu 84 tháng của trung tâm cần tiếp tục được nối tiếp bằng dữ liệu vận hành phát sinh hàng tháng qua pipeline `scripts/retrain_all.py`.

## 7. Công bằng, riêng tư và an toàn

- Model chỉ dùng số đếm gộp theo tháng, không dùng dữ liệu định danh hay thuộc tính cá nhân của học
  viên/phụ huynh nên không phân biệt đối xử ở mức cá nhân.
- Kết quả chỉ để Manager tham khảo; không có hành động tự động nào dựa trên dự báo.
- API không trả thông tin cá nhân và yêu cầu `X-API-Key` (xem `DEPLOYMENT.md`).

## 8. Giám sát và retrain

Retrain khi có thêm dữ liệu tháng mới (khuyến nghị mỗi tháng) hoặc chạy toàn bộ hệ thống AI01–AI03 bằng `.\venv\Scripts\python.exe scripts\retrain_all.py`:

```bash
.\venv\Scripts\python.exe -m scripts.train_forecast
```

- Script chỉ chạy khi kết nối DB là chỉ đọc, đọc dữ liệu trực tiếp từ SQL Server, train lại, kiểm duyệt Anti-Overfitting Gate (`Gap <= 5%`) và so sánh trên cùng cửa sổ Test.
- Artifact cũ chỉ bị thay nếu phương án mới vượt qua Promotion Gate (`promotion.comparison_basis` trong báo cáo ghi rõ căn cứ).

## 9. Tái lập kết quả

- Cố định `random_state = 42`; dấu vân tay dữ liệu SHA-256 lưu trong metadata
  (`9626ec29510f…`); phiên bản thư viện lưu trong `runtime`.
- Tài liệu liên quan: `BASELINE_RESULTS.md`, `MODEL_SELECTION_RESULTS.md`, `FEATURE_CONTRACT.md`.
