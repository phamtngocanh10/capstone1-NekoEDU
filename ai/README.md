# AI trong monorepo NekoEDU

Thư mục này giữ hai luồng AI với điểm chạy và bộ mô hình riêng:

| Luồng | Điểm chạy | Mô hình |
|---|---|---|
| Dịch vụ AI01/AI02/AI03 | Từ thư mục ai: python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 | Các tệp .pkl và metadata của dịch vụ FastAPI |
| Dự phóng từ workbook đã xác nhận | Backend Flask gọi trực tiếp neko_ai.runtime; frontend đọc /api/v1/manager/ai/preview | models/bundle.json và data/actual/manifest.json |

Pipeline workbook và phạm vi dữ liệu của bản tích hợp được mô tả tại [docs/ACTUAL_WORKBOOK_PIPELINE.md](docs/ACTUAL_WORKBOOK_PIPELINE.md). Việc gộp source giữ hai luồng độc lập; backend hiện chưa tự chuyển sang gọi dịch vụ FastAPI. Các chỉ số và kết luận mô hình của mỗi luồng chỉ áp dụng cho bộ dữ liệu của luồng đó.

Cài môi trường chung từ thư mục ai: python -m pip install -r requirements-dev.txt -c constraints.txt. Chạy hai ứng dụng từ đúng thư mục trong hai tiến trình riêng vì backend và dịch vụ FastAPI cùng có package tên app.

Các kiểm thử tests/test_workbook_training.py cần run dữ liệu riêng trong runs/; các tệp này không được lưu trong Git. Có thể kiểm tra runtime và guard của pipeline workbook bằng python -m unittest discover -s tests -p test_actual_only_serving.py và python -m unittest discover -s tests -p test_training_guards.py.

---

# NEKO Edu - Nền tảng AI Quản trị Trung tâm Anh ngữ (AI01 · AI02 · AI03)

Service FastAPI độc lập cung cấp **25 REST API endpoints** bao phủ trọn bộ 3 phân hệ AI cho NEKO Edu kèm hệ thống đối soát sai số thực tế & giám sát Model Drift sau triển khai, kết nối trực tiếp Microsoft SQL Server (`neko_edu_ai`) bằng tài khoản chỉ-đọc `neko_ai_reader`, tích hợp **Rate Limiting (`HTTP 429`) + Operational Telemetry**, tự động kiểm duyệt **Anti-Overfitting Gate (`Gap <= 5%`, `ROC-AUC < 0.99`, Strict 12-Month Out-of-Time Holdout)** và tự động nạp nóng model (**Auto Hot-Reload**):

- **AI01 — Kiểm soát & Cảnh báo Rủi ro Học phí:** Tính học phí tự động chu kỳ 8 buổi (ưu đãi anh/chị/em 10%, khấu trừ vắng/hủy buổi, chuyển số dư, chống áp trùng), đối soát công nợ 387 HS khớp 100% sổ cái AI03 và dự báo sớm rủi ro trễ hạn 2 tầng (`Stacking_Ensemble_GB_XGB_RF` + Multi-Window Expanding CV + SHAP + What-If Counterfactual).
- **AI02 — Phân tích, Dự báo Tuyển sinh Phân cấp, Duy trì & Nghỉ học:** Kiểm tra chất lượng dữ liệu 9 quy tắc, thống kê tuyển sinh 84 tháng (`4,113` leads), dự báo ghi danh toàn trung tâm (`ml:ridge_alpha_1_0`, WAPE `10.91%`), điều phối phân cấp **Hierarchical Top-Down** 8 khóa học khớp tổng 100% (WAPE tháng `30.38%`, chu kỳ khóa 3 tháng `15.87%`), dự báo tái đăng ký (`Logistic_Regression` `C=0.05` với 20 đặc trưng tương tác hành vi), cảnh báo sớm nghỉ học (`Logistic_Regression`) và gợi ý có dẫn chứng.
- **AI03 — Phân tích & Dự báo Tài chính 84 Tháng:** Giám sát dòng tiền 3 tầng (`GREEN/YELLOW/RED`), dự báo doanh thu mùa vụ khử nhiễu Tết (`voting_ridge_poisson_histgb_3_1_1`), dự báo lợi nhuận (`Ridge_Standardized` OOS MAE `25.89M VNĐ`) và doanh thu điều chỉnh rủi ro liên thông `AI01 + AI02 → AI03`.

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | Tham số, response, mã lỗi của toàn bộ 23 endpoint |
| [docs/MODEL_CARD.md](docs/MODEL_CARD.md) | Model AI02 Enrollment 84 tháng, đánh giá chống học vẹt, hạn chế, cách retrain |
| [docs/AI01_MODEL_CARD.md](docs/AI01_MODEL_CARD.md) & [docs/AI01_API_CONTRACT.md](docs/AI01_API_CONTRACT.md) | Model Card & API Contract cho phân hệ AI01 Học phí |
| [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | Ý nghĩa dữ liệu đầu vào và mọi trường trả về |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Biến môi trường, xác thực `X-API-Key`, Docker, vận hành |
| [docs/HANDOVER.md](docs/HANDOVER.md) | Bàn giao `AI_BASE_URL`/`AI_API_KEY` và hướng dẫn tích hợp backend |
| [docs/AI01_SCOPE.md](docs/AI01_SCOPE.md), [docs/AI02_SCOPE.md](docs/AI02_SCOPE.md), [docs/AI03_SCOPE.md](docs/AI03_SCOPE.md), [docs/DATA_CONTRACT.md](docs/DATA_CONTRACT.md), [docs/FEATURE_CONTRACT.md](docs/FEATURE_CONTRACT.md) | Phạm vi triển khai & hợp đồng dữ liệu |

## Cài đặt môi trường (Windows / Python 3.14)

Yêu cầu Python 3.12+ (môi trường hiện hành: `venv/` — Python 3.14.7) và ODBC Driver 17/18 for SQL Server.

```powershell
python -m venv venv
.\venv\Scripts\pip.exe install -r requirements-dev.txt
copy .env.example .env    # điền DATABASE_URL (read-only) và AI_API_KEY (>= 32 ký tự)
```

Tạo `AI_API_KEY` an toàn:
`.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"`

## Chạy pipeline, học liên tục & kiểm thử

```powershell
.\venv\Scripts\python.exe -m scripts.check_database            # kết nối SQL Server và xác nhận chỉ-đọc
.\venv\Scripts\python.exe -m scripts.validate_data             # kiểm tra 9 quy tắc chất lượng dữ liệu
.\venv\Scripts\python.exe scripts\retrain_all.py               # nạp Excel đa năm -> train đủ 6 mô hình từ SQL -> Promotion Gate
.\venv\Scripts\python.exe scripts\demo_continuous_learning.py  # xuất Scorecard chống học vẹt 6 mô hình & kiểm tra Live API
.\venv\Scripts\python.exe -m pytest tests -q                   # chạy toàn bộ bộ test tự động
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Swagger: `http://127.0.0.1:8001/docs` (tắt mặc định khi `APP_ENV=production`).
Mọi endpoint (trừ `GET /api/v1/health`) yêu cầu header `X-API-Key` khớp `AI_API_KEY`:

```bash
curl -H "X-API-Key: $AI_API_KEY" "http://127.0.0.1:8001/api/v1/enrollment/forecast?horizon=3"
```

## Danh mục 23 Endpoint

### Core AI02 & Vận hành (9 endpoints)
| Endpoint | Mô tả |
|---|---|
| `GET /api/v1/health` | Sống/chết và trạng thái model (công khai) |
| `GET /api/v1/health/database` | Kết nối SQL Server và xác nhận tài khoản chỉ-đọc |
| `GET /api/v1/data-quality` | Báo cáo chất lượng dữ liệu 9 quy tắc |
| `GET /api/v1/enrollment/overview` | KPI tuyển sinh của kỳ |
| `GET /api/v1/enrollment/trends` | Lead và ghi danh theo tháng |
| `GET /api/v1/enrollment/sources` | Chuyển đổi theo nguồn marketing |
| `GET /api/v1/enrollment/levels` | Nhu cầu và chuyển đổi theo cấp độ |
| `GET /api/v1/enrollment/recommendations` | Gợi ý điều hành có số liệu dẫn chứng |
| `GET /api/v1/enrollment/forecast?horizon=1..3` | Dự báo ghi danh kèm khoảng dự báo 80% |

### AI01 Học phí, AI02 Mở rộng, AI03 Tài chính, Đối soát & Giám sát Drift (16 endpoints)
| Endpoint | Mô tả |
|---|---|
| `GET /api/v1/courses/forecast` | Dự báo tuyển sinh phân cấp Hierarchical Top-Down 8 khóa học (1–12 tháng, khớp tổng 100%) |
| `GET /api/v1/retention/overview` & `POST /api/v1/retention/predict` | Tổng quan & dự báo xác suất tái đăng ký (20 đặc trưng tương tác hành vi) |
| `GET /api/v1/dropout/overview` & `POST /api/v1/dropout/predict` | Tổng quan & cảnh báo sớm nguy cơ nghỉ học kèm gợi ý can thiệp |
| `GET /api/v1/tuition/overview` & `GET /api/v1/tuition/debt-alerts` | Tổng quan học phí 387 HS & cảnh báo công nợ sau buổi 4 |
| `POST /api/v1/tuition/calculate` & `POST /api/v1/tuition/predict-risk` | Tính học phí chu kỳ 8 buổi & dự báo rủi ro trễ hạn + SHAP + What-If |
| `GET /api/v1/financial/summary`, `GET /api/v1/financial/trends`, `GET /api/v1/financial/risk-warnings`, `GET /api/v1/financial/forecast` | Sổ cái tài chính 84 tháng, cảnh báo 3 tầng & dự báo doanh thu/lợi nhuận liên thông AI01+AI02 |
| `GET /api/v1/ai/diagnostics` | Kiểm tra độ đầy đủ dữ liệu 100%, minh bạch đa chỉ số & phiên bản 6 mô hình đang phục vụ |
| `POST /api/v1/ai/reconcile-actuals` & `GET /api/v1/ai/monitoring` | Đối soát dự báo với thực tế (`dbo.ai_prediction_logs`), tính Live WAPE/F1 & cảnh báo Model Drift |

## Bảng kiểm chứng chống học vẹt 6 mô hình (84 tháng · Test 12 tháng độc lập)

| Mô hình | Thuật toán Production | Train | Validation | Test độc lập (12M) | Gap | Gate |
|---|---|---:|---:|---:|---:|---|
| AI01 Tuition Risk | `Stacking_Ensemble_GB_XGB_RF` | AUC 0.9127 | AUC 0.8700 | **AUC 0.9618** (PR-AUC 0.8704, F1 0.8686; 4-Win CV `0.9446±0.021`) | `-0.0491` | PASS |
| AI02 Enrollment | `ml:ridge_alpha_1_0` | WAPE 12.44% | WAPE 15.10% | **WAPE 10.91%** (MAE 4.26) | `-1.53%` | PASS |
| AI02 8-Course Forecast | Hierarchical Top-Down (Two-Stream) | WAPE 34.22% | WAPE 34.67% | **WAPE 30.38%** (3M Khóa `15.87%`, Drift 54.50%) | `-3.84%` | PASS |
| AI02 Student Retention | `Logistic_Regression (C=0.05)` | AUC 0.7837 | AUC 0.8756 | **AUC 0.8631** (PR-AUC 0.9665, F1 0.8706) | `-0.0794` | PASS |
| AI02 Student Dropout | `Logistic_Regression` | AUC 0.8972 | AUC 0.9729 | **AUC 0.9686** (PR-AUC 0.8877, F1 0.7797) | `-0.0714` | PASS |
| AI03 Financial Revenue | `voting_ridge_poisson_histgb_3_1_1` | WAPE 3.42% | WAPE 3.76% | **WAPE 5.47%** (Drift 8.44%) | `+2.05%` | PASS |

*(Mô hình chi phí/lợi nhuận AI03 `financial_cost_model.pkl`: `Ridge_Standardized` đạt 12M OOS MAE `25.89 triệu VNĐ`.)*

## Docker

```bash
docker build -t neko-edu-ai .
docker run --rm -p 127.0.0.1:8001:8001 --env-file .env neko-edu-ai
```

Chi tiết triển khai production (read-only filesystem, compose, xoay vòng khóa) xem tại [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
