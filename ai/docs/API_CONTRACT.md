# AI02 - API contract

Base path: `/api/v1`

## Xac thuc

Moi endpoint can header `X-API-Key: <AI_API_KEY>`, tru `GET /health` (cong khai, khong co
du lieu). Loi chung cho moi endpoint:

| Ma | Khi nao | Body |
|---|---|---|
| `401` | Thieu hoac sai khoa (hai truong hop giong het nhau) | `{"detail": "Invalid or missing API key"}` |
| `429` | Vuot nguong Rate Limit theo IP + API Key (`RATE_LIMIT_PER_MINUTE`) | `{"detail": "Rate limit exceeded. Please retry later."}` (kem `Retry-After`) |
| `503` | Service chua cau hinh `AI_API_KEY` hop le | `{"detail": "API key authentication is not configured"}` |
| `503` | Database loi hoac chua cau hinh | `{"detail": "Database is unavailable"}` / `"Database is not configured"` |
| `500` | Loi khong du doan | `{"detail": "Internal server error"}` |

Chi tiet van hanh: `docs/DEPLOYMENT.md`.

## Quy uoc chung

- Moi response thanh cong co `"status": "success"` (tru `/health*` co `status` rieng).
- Khoang thoi gian dung `from=YYYY-MM`, `to=YYYY-MM`, `months=1..120` (mac dinh 12). Neu
  chi co `to`, ky bat dau = `to` lui `months - 1` thang; khong co `to` thi lay thang moi nhat
  cua du lieu. `from` sau `to` -> `422`.
- Ty le (`conversion_rate`) nam trong [0, 1] va la `null` khi khong co lead da co ket qua.
- Khong endpoint nao tra thong tin ca nhan (ten, SDT, email, ngay sinh, id tu van vien).
- Swagger: `/docs` (tat mac dinh khi `APP_ENV=production`), schema: `/openapi.json`.

## Health va chat luong du lieu

### `GET /health` (cong khai)

Khong truy van DB. `model_loaded` phan anh model da nap thanh cong luc khoi dong.

```json
{"status": "healthy", "service": "NEKO Edu AI02", "environment": "production", "model_loaded": true}
```

### `GET /health/database`

Kiem tra ket noi SQL Server va xac nhan tai khoan khong co quyen `INSERT`, `UPDATE`, `DELETE`
tren `admission_leads`. Luon tra `200`; xem `status` (`healthy` / `unhealthy`).

```json
{"status": "healthy", "connected": true, "read_only": true, "database": "neko_edu_ai",
 "login": "neko_ai_reader",
 "permissions": {"select": true, "insert": false, "update": false, "delete": false},
 "error": null}
```

Khi loi: `connected=false`, `error` la thong bao chung (`Database connection failed` hoac
`Database is not configured`), chi tiet nam trong log.

### `GET /data-quality`

Doc cac cot AI cho phep tu `admission_leads`, chay validation va tra bao cao. `503` neu DB
khong ket noi duoc hoac tai khoan khong phai read-only.

```json
{"status": "success", "generated_at_utc": "2026-11-12T13:16:53+00:00", "total_rows": 346,
 "valid_rows": 346, "invalid_rows": 0,
 "issue_counts": {"duplicate_id": 0, "missing_created_at": 0, "invalid_status": 0,
                  "invalid_source": 0, "invalid_placement_score": 0,
                  "missing_interested_level": 0, "enrolled_missing_converted_at": 0,
                  "non_enrolled_has_converted_at": 0, "converted_before_created": 0},
 "invalid_samples": []}
```

## Analytics

Tat ca ho tro `from`, `to`, `months`. Cac chi so tinh tren cohort lead **tao** trong ky, tru
`enrollment_count` cua `/trends` tinh theo thang `converted_at`.

`conversion_rate` chi dung `ENROLLED + LOST` lam mau so. `NEW`, `CONTACTED`, `TESTED` duoc
bao cao la unresolved, khong bi xem la that bai.

### `GET /enrollment/overview`

```json
{"status": "success", "period": {"from": "2026-01", "to": "2026-02"}, "total_leads": 3,
 "resolved_leads": 2, "unresolved_leads": 1, "enrolled": 1, "lost": 1, "conversion_rate": 0.5}
```

### `GET /enrollment/trends`

Moi thang trong ky co mot dong (thang khong co du lieu = 0). `enrollment_change` la chenh lech
`enrollment_count` so voi thang truoc, `null` o thang dau.

```json
{"status": "success", "period": {"from": "2026-01", "to": "2026-02"}, "data": [
  {"month": "2026-01", "lead_count": 2, "resolved_count": 1, "cohort_enrolled_count": 1,
   "enrollment_count": 0, "conversion_rate": 1.0, "enrollment_change": null},
  {"month": "2026-02", "lead_count": 1, "resolved_count": 1, "cohort_enrolled_count": 0,
   "enrollment_count": 1, "conversion_rate": 0.0, "enrollment_change": 1}]}
```

### `GET /enrollment/sources`

Sap xep theo `lead_count` giam dan, sau do ten nguon. Nguon thieu duoc gom thanh `UNKNOWN`.

```json
{"status": "success", "period": {"from": "2026-01", "to": "2026-02"}, "data": [
  {"source": "FACEBOOK", "lead_count": 2, "resolved_count": 1, "enrolled": 0, "lost": 1,
   "conversion_rate": 0.0}]}
```

### `GET /enrollment/levels`

Kem ten level; level khong co trong bang `levels` hien `UNKNOWN`, lead khong co level co
`level_id: null`.

```json
{"status": "success", "period": {"from": "2026-01", "to": "2026-02"}, "data": [
  {"level_id": 1, "level_name": "KINDY", "lead_count": 2, "resolved_count": 1, "enrolled": 0,
   "lost": 1, "conversion_rate": 0.0}]}
```

Loi chung cua analytics: `422` tham so sai (dinh dang thang, `months` ngoai 1..120, khoang dao
nguoc, hoac du lieu rong ma khong co ca `from` va `to`), `503` DB khong san sang.

## Recommendations (giai doan 8)

`GET /enrollment/recommendations?from=YYYY-MM&to=YYYY-MM&months=1..120&max_items=1..100`

Sinh goi y bang quy tac xac dinh, moi goi y deu co `evidence` (so lieu kich hoat)
va `period`. Goi y chi ho tro Manager, khong tu dong thuc hien hanh dong. Neu thieu
du lieu, quy tac bi bo qua va ly do nam trong `rules[].reason` (khong tra loi).

| Rule | Type | Severity | Dieu kien |
|---|---|---|---|
| `source_priority` | `SOURCE_PRIORITY` | info | Nguon co >= 10 lead da co ket qua; conversion cao hon cac nguon con lai >= 5 diem phan tram va can duoi Wilson 95% van cao hon ty le cac nguon con lai. Nguon `UNKNOWN` khong duoc de xuat. |
| `level_demand_growth` | `LEVEL_DEMAND_UP` | info | So lead moi 3 thang gan nhat so voi 3 thang truoc: truoc >= 3, gan day >= 5, tang >= 25% va >= 3 lead. Can du 6 thang day du; thang dang dien ra khong duoc tinh. |
| `forecast_change` | `FORECAST_INCREASE` / `FORECAST_DECREASE` | warning | Du bao thang ke tiep lech so voi trung binh 3 thang thuc te gan nhat >= 30% va >= max(2, MAE cua model). Bo qua neu artifact thieu, lich su < 6 thang hoac cu hon 3 thang. |

Sap xep: `warning` truoc `info`, sau do theo loai va muc do (lift/growth/change giam dan).
`total_found` la tong goi y tim thay truoc khi cat theo `max_items`.

Response:

```json
{
  "status": "success",
  "period": {"from": "2026-01", "to": "2026-06"},
  "generated_at_utc": "...",
  "total_found": 1,
  "recommendations": [
    {"id": "source_priority:REFERRAL", "rule": "source_priority",
     "type": "SOURCE_PRIORITY", "severity": "info", "title": "...",
     "message": "...", "period": {"from": "...", "to": "..."}, "evidence": {}}
  ],
  "rules": [{"rule": "forecast_change", "status": "skipped",
             "reason": "No trained forecast artifact is available",
             "recommendations": 0}],
  "limitations": ["..."]
}
```

Loi: `422` tham so sai hoac khoang thoi gian dao nguoc; `503` DB khong ket noi hoac
tai khoan khong phai read-only. Artifact model duoc nap mot lan luc khoi dong; file
thieu hoac hong chi lam rule `forecast_change` bi bo qua.

## Forecast (giai doan 9)

`GET /enrollment/forecast?horizon=1..3` (mac dinh 1). Khong truy van DB; dung artifact
da nap mot lan luc khoi dong (`ModelService`). Tra du bao so hoc vien ghi danh cho
`horizon` thang ke tiep sau thang cuoi cung cua du lieu train.

Response:

```json
{
  "status": "success",
  "generated_at_utc": "...",
  "horizon": 3,
  "model": {
    "name": "ml:ridge_alpha_1_0", "type": "ml",
    "selected_ml_candidate": "ridge_alpha_1_0", "ml_beats_best_baseline": true,
    "trained_at_utc": "...", "training_period": {"from": "2019-10", "to": "2026-09", "months": 84},
    "test_period": {"from": "2025-10", "to": "2026-09"},
    "test_metrics": {"mae": 4.2558, "rmse": 5.56, "wape": 0.1091}
  },
  "interval": {"available": true, "level": 0.8, "method": "empirical_abs_error_quantile",
               "based_on_months": 12, "reason": null},
  "forecasts": [
    {"month": "2026-10", "horizon_step": 1, "predicted_enrollments": 44.97,
     "predicted_enrollments_rounded": 45, "lower_bound": 39.47, "upper_bound": 50.47}
  ],
  "warnings": [],
  "limitations": ["..."]
}
```

Quy tac:

- `horizon` toi da 3; ngoai 1..3 tra `422`.
- Du bao nhieu thang duoc suy tuan tu (buoc sau dung du bao buoc truoc, giu so thap
  phan); moi buoc bi cat ve >= 0. `predicted_enrollments_rounded` lam tron len .5.
- Khoang du bao = du bao +- `half_width` x sqrt(horizon_step), voi `half_width` la
  phan vi 80% cua sai so tuyet doi tren ky test cuoi (cua chien luoc dang dung).
  Can toi thieu 8 thang sai so va bao cao khop artifact (fingerprint + strategy);
  neu khong, `lower_bound`/`upper_bound` la `null` va co warning `INTERVAL_UNAVAILABLE`.
  Day la khoang kinh nghiem, khong phai bao dam thong ke.
- Warning `DATA_STALE` khi du lieu cua model cu hon 3 thang so voi hien tai; van tra
  du bao de backend tu quyet dinh.
- `503` khi artifact thieu/hong hoac loi luc tinh du bao; noi dung khong lo duong dan.
  Cac endpoint khac van chay binh thuong. `GET /health` tra `model_loaded` theo trang
  thai that cua model.
- Artifact duoc kiem tra luc nap: strategy hop le, du lich su cho strategy, co
  `trained_at_utc` va `data_period`, va chay thu duoc mot du bao.

## Cac phan he mo rong (AI01, AI02 Extended, AI03, Monitoring — tong cong 25 endpoints)

Ngoai 9 endpoint AI02 cot loi o tren, service cung cap them 16 endpoint bao phu AI01, AI02 mo rong, AI03, doi soat thuc te va giam sat Model Drift (tat ca deu yeu cau header `X-API-Key` va tu dong hot-reload model):

| Nhom | Endpoint | Mo ta |
|---|---|---|
| AI02 Extended | `GET /courses/forecast` | Du bao tuyen sinh phan cap Hierarchical Top-Down 8 khoa hoc (`ml_wape_pct=30.38%`, chu ky 3 thang `15.87%`), khop tong 100% voi du bao trung tam |
| AI02 Extended | `GET /retention/overview` | Tong quan ty le tai dang ky theo khoa & danh sach hoc vien sap hoan thanh can cham soc |
| AI02 Extended | `POST /retention/predict` | Du bao xac suat tai dang ky (`Logistic_Regression` `C=0.05` voi 20 dac trung tuong tac hanh vi) + giai thich yeu to |
| AI02 Extended | `GET /dropout/overview` | Tong quan canh bao som nguy co nghi hoc cho 387 HS dang hoc & co cau nguyen nhan lich su |
| AI02 Extended | `POST /dropout/predict` | Du bao xac suat nghi hoc som (`Logistic_Regression`) kem goi y can thiep cu the |
| AI01 Tuition | `GET /tuition/overview` | Tong quan cong no/thuc thu 387 HS (khop 100% voi so cai AI03 ky `2026-09`) |
| AI01 Tuition | `GET /tuition/debt-alerts` | Danh sach canh bao qua han & cho xac minh sau buoi hoc thu 4 |
| AI01 Tuition | `POST /tuition/calculate` | Tinh hoc phi chu ky 8 buoi (uu dai anh/chi/em 10%, giam tru vang/huy buoi, chuyen so du, chong tinh trung) |
| AI01 Tuition | `POST /tuition/predict-risk` | Du bao som rui ro tre hoc phi 2 tang (`Stacking_Ensemble_GB_XGB_RF` + SHAP + What-If) |
| AI03 Financial | `GET /financial/summary` | Tong hop thuc thu da xac minh, cho xac minh, no qua han & ty le Chi/Thu 3 tang |
| AI03 Financial | `GET /financial/trends` | Chuoi lich su thu - chi - loi nhuan 84 thang (`2019-10` -> `2026-09`) |
| AI03 Financial | `GET /financial/risk-warnings` | Lich su canh bao dong tien 3 tang (`GREEN`, `YELLOW`, `RED`) & goi y toi uu chi phi |
| AI03 Financial | `GET /financial/forecast` | Du bao doanh thu (`voting_ridge_poisson_histgb_3_1_1`), loi nhuan (`Ridge_Standardized`) & doanh thu dieu chinh rui ro lien thong AI01+AI02 |
| System | `GET /ai/diagnostics` | Kiem tra do day du du lieu 100%, minh bach da chi so (`F1`, `PR-AUC`, `ROC-AUC`, Multi-Window CV) va phien ban 6 mo hinh |
| Monitoring | `POST /ai/reconcile-actuals` | Doi soat du bao da luu (`dbo.ai_prediction_logs`) voi so lieu thuc te DB, tinh Live WAPE & Live F1/Precision |
| Monitoring | `GET /ai/monitoring` | Lich su sai so du bao theo thang, canh bao `MODEL_DRIFT` / `DATA_STALE`, so lieu HTTP telemetry va de xuat `retrain_all.py` |

Chi tiet rieng AI01 xem tai [AI01_API_CONTRACT.md](AI01_API_CONTRACT.md).
