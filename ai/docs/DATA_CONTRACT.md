# AI02 - Data contract

## Nguon du lieu

Bang: `dbo.admission_leads`

AI chi doc cac cot sau:

| Cot | Kieu logic | Bat buoc | Muc dich |
|---|---|---:|---|
| `id` | integer | Co | Khoa va kiem tra trung lap |
| `source` | category | Co | Phan tich kenh tuyen sinh |
| `interested_level_id` | integer | Khong | Phan tich nhu cau theo level |
| `placement_score` | decimal | Khong | Phan tich diem dau vao |
| `status` | category | Co | Xac dinh trang thai chuyen doi |
| `consultant_user_id` | integer | Khong | Phan tich theo tu van vien |
| `child_dob` | date | Khong | Tinh nhom tuoi; khong tra qua API |
| `created_at` | datetime | Co | Thoi diem tao lead |
| `converted_at` | date | Khong | Thoi diem ghi danh |

## Gia tri hop le

- `source`: `FACEBOOK`, `ZALO`, `WEBSITE`, `REFERRAL`, `WALK_IN`, `SCHOOL_EVENT`.
- `status`: `NEW`, `CONTACTED`, `TESTED`, `ENROLLED`, `LOST`.
- `placement_score`: tu 0 den 10 neu co.
- Lead `ENROLLED` phai co `converted_at` va `converted_at >= created_at`.
- Lead khong phai `ENROLLED` khong duoc co `converted_at`.

## Dinh nghia KPI

```text
resolved_leads = ENROLLED + LOST
conversion_rate = ENROLLED / resolved_leads
monthly_enrollments = count(ENROLLED grouped by month(converted_at))
```

