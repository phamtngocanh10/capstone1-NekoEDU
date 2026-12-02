# AI01 – Data Dictionary

Source: `data/NEKO_Edu_387HS_DayDu_6Sheet.xlsx`, sheet `TheoDoiHocPhi`, header row index 2.
Cleaned output: `data/processed/tuition_data.csv` (UTF-8-BOM, 387 rows, 16 columns).

---

## Column Definitions

| Column (CSV) | Original Vietnamese | Type | Description |
|---|---|---|---|
| `student_id` | Mã học sinh | string | Unique student identifier, e.g. `HS001` |
| `full_name` | Họ và tên | string | Full Vietnamese name |
| `english_name` | Tên tiếng Anh | string | English nickname used in class |
| `class_name` | Lớp học | string | Class group, e.g. `Kindy A`, `Kid 1A`, `Teen 3A` |
| `has_sibling` | Có anh chị em cùng học | bool | `True` if a sibling is also enrolled → 10 % discount applies |
| `base_fee_original` | Học phí gốc / chu kỳ | int | Published base fee before discount (always 1 000 000 VND) |
| `discount_rate` | Tỷ lệ giảm giá | float | Discount fraction (0.0 or 0.1) |
| `base_fee_cycle` | Học phí cơ sở / chu kỳ | int | Effective base fee after discount (900 000 or 1 000 000 VND) |
| `month7_fee` | Tháng 7 - Phải nộp | int | Amount due for July (VND) |
| `month7_status` | Tháng 7 - Trạng thái | string | Payment status for July (see Status Values) |
| `month8_fee` | Tháng 8 - Phải nộp | int | Amount due for August (VND) |
| `month8_status` | Tháng 8 - Trạng thái | string | Payment status for August |
| `month9_deduction` | Giảm trừ T9 (Vắng >4b / Hủy buổi) | int | Total deduction applied to September fee (VND) |
| `month9_deduction_reason` | Lý do giảm trừ T9 | string | Free-text reason for T9 deduction |
| `month9_fee` | Tháng 9 - Phải nộp | int | Amount due for September after deductions (VND) |
| `month9_status` | Tháng 9 - Trạng thái | string | Payment status for September |

---

## Status Values

| Raw Value | Canonical Label | Meaning |
|---|---|---|
| `Đã nộp` | `PAID` | Payment received and confirmed |
| `Quá hạn (>4 buổi)` | `OVERDUE` | Student has missed > 4 sessions; payment overdue |
| `Chờ xác minh` | `PENDING` | Payment submitted but not yet verified |
| `Chưa nhập học` | `NOT_ENROLLED` | Student not yet enrolled for this cycle |
| `Chưa nộp` | `NOT_PAID` | Enrolled but payment not received |
| *(other)* | `UNKNOWN` | Unmapped value; flag for data quality review |

---

## Class Groups

| Prefix | Age Group | Example Classes |
|---|---|---|
| `Kindy` | Kindergarten | Kindy A, Kindy B |
| `Kid` | Primary | Kid 1A, Kid 2J, Kid 4C |
| `Teen` | Teenager | Teen 1A, Teen 3C |

---

## Business Constants

| Constant | Value | Description |
|---|---|---|
| `BASE_FEE` | 1 000 000 VND | Standard fee per 8-session cycle |
| `SESSION_RATE` | 125 000 VND | Per-session rate (BASE_FEE ÷ 8) |
| `SIBLING_BASE_FEE` | 900 000 VND | Discounted fee for students with enrolled siblings |
| `SIBLING_DISCOUNT_RATE` | 10 % | Sibling discount fraction |

---

## Notes

- All monetary values are in Vietnamese Dong (VND), stored as integers.
- `month9_fee` already incorporates `month9_deduction`; it is the net amount due.
- `month7_fee` and `month8_fee` values below the base fee indicate deductions
  applied from prior cycles (rule R3) or centre cancellations (rule R4).
- Students with `Chưa nhập học` across all three months are excluded from
  collection-rate denominators and ML feature extraction.
