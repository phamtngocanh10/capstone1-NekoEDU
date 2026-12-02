# AI02 - Data dictionary

Tài liệu mô tả mọi trường dữ liệu AI02 đọc, tạo ra và trả về. Quy tắc kiểm tra dữ liệu nằm trong
[DATA_CONTRACT.md](DATA_CONTRACT.md); định nghĩa feature của model nằm trong
[FEATURE_CONTRACT.md](FEATURE_CONTRACT.md).

## 1. Dữ liệu đầu vào (SQL Server, chỉ đọc)

Tài khoản `neko_ai_reader` chỉ có `SELECT` trên `dbo.admission_leads` và `dbo.levels`
(`INSERT/UPDATE/DELETE` bị `DENY`, xem `scripts/sql/create_ai_reader.sql`). Service chỉ chọn các
cột liệt kê dưới đây; các cột định danh cá nhân của bảng gốc (tên, số điện thoại, email, ghi chú…)
**không bao giờ được chọn**.

### `dbo.admission_leads`

| Cột | Kiểu | Bắt buộc | Giá trị hợp lệ | Dùng để | Trả qua API |
|---|---|:-:|---|---|:-:|
| `id` | integer | có | duy nhất | phát hiện trùng lặp | không |
| `source` | category | có | `FACEBOOK`, `ZALO`, `WEBSITE`, `REFERRAL`, `WALK_IN`, `SCHOOL_EVENT` | phân tích kênh | có (tổng hợp) |
| `interested_level_id` | integer | không (DB cho phép null) | id trong `levels`; thiếu bị báo lỗi `missing_interested_level` | nhu cầu theo level | có (tổng hợp) |
| `placement_score` | decimal | không | 0–10 | kiểm tra chất lượng | không |
| `status` | category | có | `NEW`, `CONTACTED`, `TESTED`, `ENROLLED`, `LOST` | chuyển đổi | có (tổng hợp) |
| `consultant_user_id` | integer | không | — | kiểm tra chất lượng | không |
| `child_dob` | date | không | — | kiểm tra chất lượng | không |
| `created_at` | datetime | có | — | tháng tạo lead (cohort) | có (theo tháng) |
| `converted_at` | date | không | bắt buộc khi `ENROLLED`, không được có ở trạng thái khác; ≥ `created_at` | tháng ghi danh | có (theo tháng) |

Ý nghĩa trạng thái: `ENROLLED` và `LOST` là **kết quả cuối** (resolved). `NEW`, `CONTACTED`,
`TESTED` là **chưa có kết quả** (unresolved) và không bị tính là thất bại.

### `dbo.levels`

| Cột | Kiểu | Dùng để |
|---|---|---|
| `id` | integer | nối với `interested_level_id` |
| `name` | string | tên level hiển thị |

## 2. Chỉ số tính toán

```text
resolved_leads      = ENROLLED + LOST
unresolved_leads    = total_leads - resolved_leads
conversion_rate     = ENROLLED / resolved_leads          (null nếu resolved_leads = 0)
enrollment_count    = số lead ENROLLED có converted_at trong tháng
cohort_enrolled     = số lead tạo trong tháng hiện ở trạng thái ENROLLED
enrollment_change   = enrollment_count(tháng) - enrollment_count(tháng trước)  (null ở tháng đầu)
```

Múi giờ: `created_at` có offset được chuẩn hóa về UTC trước khi lấy tháng.

## 3. Trường trả về của API

Ký hiệu: `period` = `{"from": "YYYY-MM", "to": "YYYY-MM"}`. Mọi tỷ lệ nằm trong [0, 1].

### Chung

| Trường | Ý nghĩa |
|---|---|
| `status` | `success` khi thành công |
| `period` | khoảng tháng đã phân tích, gồm `from` (tháng đầu) và `to` (tháng cuối), cả hai dạng `YYYY-MM` |
| `data` | danh sách kết quả theo từng tháng (`/trends`), nguồn (`/sources`) hoặc level (`/levels`) |
| `generated_at_utc` | thời điểm tạo response (UTC, ISO 8601) |

### `/health`, `/health/database`

| Trường | Ý nghĩa |
|---|---|
| `service`, `environment` | tên dịch vụ và `APP_ENV` |
| `model_loaded` | model dự báo đã nạp thành công |
| `connected` | kết nối SQL Server thành công |
| `read_only` | tài khoản có `SELECT` và không có quyền ghi |
| `database`, `login` | tên database và login đang dùng |
| `permissions` | `select`, `insert`, `update`, `delete` (boolean) |
| `error` | thông báo lỗi chung, không chứa chi tiết driver |

### `/data-quality`

| Trường | Ý nghĩa |
|---|---|
| `total_rows`, `valid_rows`, `invalid_rows` | số dòng theo kết quả kiểm tra |
| `issue_counts` | số lỗi theo từng quy tắc (9 quy tắc ở DATA_CONTRACT) |
| `invalid_samples` | tối đa 20 dòng lỗi, mỗi dòng chỉ gồm `id`, `status` và danh sách mã lỗi `issues` |

### `/enrollment/overview`

| Trường | Ý nghĩa |
|---|---|
| `total_leads` | lead tạo trong kỳ |
| `resolved_leads`, `unresolved_leads` | đã/chưa có kết quả |
| `enrolled`, `lost` | số `ENROLLED`, `LOST` |
| `conversion_rate` | `enrolled / resolved_leads` |

### `/enrollment/trends` (`data[]`)

| Trường | Ý nghĩa |
|---|---|
| `month` | tháng `YYYY-MM` |
| `lead_count` | lead tạo trong tháng |
| `resolved_count` | lead tạo trong tháng đã có kết quả |
| `cohort_enrolled_count` | lead tạo trong tháng đã ghi danh |
| `enrollment_count` | ghi danh xảy ra trong tháng (`converted_at`) |
| `conversion_rate` | `cohort_enrolled_count / resolved_count` |
| `enrollment_change` | chênh lệch so với tháng trước |

### `/enrollment/sources` (`data[]`) và `/enrollment/levels` (`data[]`)

| Trường | Ý nghĩa |
|---|---|
| `source` | nguồn lead; thiếu thì `UNKNOWN` |
| `level_id`, `level_name` | level quan tâm; `level_id` null nếu lead không có level |
| `lead_count`, `resolved_count`, `enrolled`, `lost` | như overview, theo từng nhóm |
| `conversion_rate` | `enrolled / resolved_count` |

### `/enrollment/recommendations`

| Trường | Ý nghĩa |
|---|---|
| `total_found` | số gợi ý tìm thấy trước khi cắt theo `max_items` |
| `recommendations[].id` | mã ổn định, dạng `rule:khóa` |
| `recommendations[].rule` | `source_priority`, `level_demand_growth`, `forecast_change` |
| `recommendations[].type` | `SOURCE_PRIORITY`, `LEVEL_DEMAND_UP`, `FORECAST_INCREASE`, `FORECAST_DECREASE` |
| `recommendations[].severity` | `warning` (dự báo) hoặc `info` |
| `recommendations[].title`, `message` | nội dung tiếng Việt cho Manager |
| `recommendations[].period` | kỳ dữ liệu của gợi ý |
| `recommendations[].evidence` | số liệu kích hoạt quy tắc (khác nhau theo `rule`) |
| `rules` | trạng thái từng quy tắc: `rule`, `status` (`evaluated`/`skipped`), `reason` (lý do bỏ qua), `recommendations` (số gợi ý sinh ra) |
| `limitations` | giới hạn sử dụng |

Trường `evidence` theo quy tắc:

- `source_priority`: `source`, `resolved_leads`, `enrolled`, `conversion_rate`,
  `conversion_rate_lower_95`, `other_sources_resolved`, `other_sources_enrolled`,
  `other_sources_conversion_rate`, `lift`.
- `level_demand_growth`: `level_id`, `level_name`, `window_months`, `recent_period`,
  `previous_period`, `recent_leads`, `previous_leads`, `increase`, `growth_rate`,
  `all_levels_growth_rate`.
- `forecast_change`: `forecast_month`, `predicted_enrollments`, `strategy`, `reference_months`,
  `reference_values`, `reference_mean`, `change`, `relative_change`, `model_mae`,
  `history_last_month`.

### `/enrollment/forecast`

| Trường | Ý nghĩa |
|---|---|
| `horizon` | số tháng dự báo (1–3) |
| `model` | thông tin model đã dùng (các trường `model.*` bên dưới) |
| `interval` | mô tả khoảng dự báo (các trường `interval.*` bên dưới) |
| `forecasts` | danh sách dự báo, mỗi tháng một phần tử (các trường `forecasts[].*` bên dưới) |
| `warnings` | cảnh báo kèm theo (`warnings[].*` bên dưới) |
| `model.name`, `model.type` | chiến lược đang dùng, ví dụ `baseline:rolling_6_month` (`baseline` hoặc `ml`) |
| `model_used` | tên chiến lược đang dùng phục vụ dự báo |
| `wape` | sai số kiểm định out-of-sample WAPE |
| `is_reference_only` | cờ cảnh báo dự báo chỉ mang tính tham khảo khi chuỗi ngắn |
| `model.selected_ml_candidate` | model ML tốt nhất trên validation |
| `model.ml_beats_best_baseline` | ML có vượt baseline trên tập kiểm tra cuối không |
| `model.trained_at_utc`, `model.training_period` | thời điểm train và kỳ dữ liệu train |
| `model.test_period`, `model.test_metrics` | kỳ kiểm tra cuối và `mae`, `rmse`, `wape` |
| `interval.available`, `interval.level`, `interval.method`, `interval.based_on_months`, `interval.reason` | mô tả khoảng dự báo |
| `forecasts[].month`, `horizon_step` | tháng dự báo và số bước từ dữ liệu cuối |
| `forecasts[].predicted_enrollments` | số ghi danh dự báo (≥ 0, 4 chữ số thập phân) |
| `forecasts[].predicted_enrollments_rounded` | làm tròn lên .5, số nguyên |
| `forecasts[].lower_bound`, `upper_bound` | cận dưới/trên (null nếu không có khoảng) |
| `warnings[].code`, `message` | `DATA_STALE`, `INTERVAL_UNAVAILABLE` |
| `limitations` | giới hạn sử dụng |

## 4. Bảng chuỗi thời gian dùng để train

Mỗi dòng là một tháng liên tục (tháng thiếu được điền 0). Xem `data/processed/enrollment_monthly.csv`
và [FEATURE_CONTRACT.md](FEATURE_CONTRACT.md).

| Cột | Ý nghĩa |
|---|---|
| `month` | `YYYY-MM` |
| `lead_count`, `resolved_count`, `cohort_enrolled_count`, `conversion_rate` | như `/trends` |
| `enrollment_count` | **biến mục tiêu** của model |

Feature: `lag_1`, `lag_2`, `lag_3`, `rolling_mean_3`, `rolling_mean_6`, `lag_12`, `month_sin`,
`month_cos`, `lead_count_lag_1`, `lead_rolling_3`, `open_pipeline_leads`,
`trailing_conversion_rate_3m`, `is_summer_intake`, `is_back_to_school`, `is_tet_month`,
`is_year_end_dip`, `tet_shifted_lag_12`
(chỉ dùng thông tin trước tháng cần dự báo và lịch mùa vụ).

## 5. Tệp sinh ra

| Tệp | Nội dung |
|---|---|
| `models/enrollment_forecast.pkl` | artifact: chiến lược production, lịch sử tháng, metadata, ước lượng ML đã fit |
| `models/enrollment_metadata.json` | metadata artifact: kỳ train, split, metrics, fingerprint dữ liệu, phiên bản thư viện |
| `models/forecast_training_report.json` | báo cáo đầy đủ: kết quả validation, so sánh trên tập kiểm tra, quyết định thay artifact |
| `models/baseline_report.json` | kết quả 4 baseline (giai đoạn 6) |
| `models/data_quality_report.json` | báo cáo chất lượng dữ liệu lần chạy gần nhất |
