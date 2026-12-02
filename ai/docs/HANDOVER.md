# NEKO Edu AI (AI01 – AI02 – AI03) - Bàn giao cho Backend

Backend chính chỉ cần hai biến cấu hình để tích hợp toàn bộ 23 endpoint của service NEKO Edu AI:

| Biến (phía backend) | Giá trị |
|---|---|
| `AI_BASE_URL` | URL gốc của service AI, ví dụ `http://neko-ai:8001` (trong mạng Docker) hoặc `http://127.0.0.1:8001` |
| `AI_API_KEY` | Đúng giá trị `AI_API_KEY` trong `.env` của AI service (gửi trong header `X-API-Key`) |

**Cách bàn giao khóa**: lấy `AI_API_KEY` từ `.env` và chuyển cho người phụ trách backend qua kênh riêng (trình quản lý bí mật hoặc tin nhắn riêng), **không** ghi vào repo, issue, tài liệu hay log. Khóa ghi trong `.env.example` để trống có chủ ý. Khi cần đổi khóa, xem mục "Xác thực" trong [DEPLOYMENT.md](DEPLOYMENT.md).

## Kiểm tra nhanh trước khi tích hợp

```bash
curl "$AI_BASE_URL/api/v1/health"                                                      # 200, không cần khóa
curl -i "$AI_BASE_URL/api/v1/enrollment/forecast"                                      # 401
curl -H "X-API-Key: $AI_API_KEY" "$AI_BASE_URL/api/v1/enrollment/forecast?horizon=3"   # 200
curl -H "X-API-Key: $AI_API_KEY" "$AI_BASE_URL/api/v1/health/database"                 # connected: true, read_only: true
curl -H "X-API-Key: $AI_API_KEY" "$AI_BASE_URL/api/v1/ai/diagnostics"                  # 200, 6/6 models ready
```

## Danh sách đầy đủ 25 Endpoint

| Nhóm | Endpoint | Dùng cho |
|---|---|---|
| Hệ thống & Giám sát | `GET /api/v1/health`, `GET /api/v1/health/database`, `GET /api/v1/data-quality`, `GET /api/v1/ai/diagnostics`, `POST /api/v1/ai/reconcile-actuals`, `GET /api/v1/ai/monitoring` | Vận hành, kiểm tra DB chỉ-đọc `neko_ai_reader`, chất lượng dữ liệu, minh bạch đa chỉ số, đối soát thực tế & cảnh báo Model Drift |
| AI02 Tuyển sinh | `GET /api/v1/enrollment/overview`, `GET /api/v1/enrollment/trends`, `GET /api/v1/enrollment/sources`, `GET /api/v1/enrollment/levels`, `GET /api/v1/enrollment/recommendations`, `GET /api/v1/enrollment/forecast?horizon=1..3` | KPI tuyển sinh, biểu đồ 84 tháng, nguồn, cấp độ, gợi ý có evidence & dự báo ghi danh toàn trung tâm |
| AI02 Mở rộng | `GET /api/v1/courses/forecast`, `GET /api/v1/retention/overview`, `POST /api/v1/retention/predict`, `GET /api/v1/dropout/overview`, `POST /api/v1/dropout/predict` | Dự báo 8 khóa học khớp tổng 100%, dự báo tái đăng ký (Retention) & cảnh báo sớm nghỉ học (Dropout) |
| AI01 Học phí | `GET /api/v1/tuition/overview`, `GET /api/v1/tuition/debt-alerts`, `POST /api/v1/tuition/calculate`, `POST /api/v1/tuition/predict-risk` | Tổng quan học phí 387 HS, nhắc nợ sau buổi 4, tính học phí 8 buổi tự động & dự báo sớm trễ học phí + SHAP + What-If |
| AI03 Tài chính | `GET /api/v1/financial/summary`, `GET /api/v1/financial/trends`, `GET /api/v1/financial/risk-warnings`, `GET /api/v1/financial/forecast` | Sổ cái 84 tháng, cảnh báo dòng tiền 3 tầng (`GREEN/YELLOW/RED`), dự báo doanh thu & lợi nhuận liên thông AI01+AI02 |

Chi tiết tham số và response: [API_CONTRACT.md](API_CONTRACT.md) và [AI01_API_CONTRACT.md](AI01_API_CONTRACT.md); ý nghĩa từng trường: [DATA_DICTIONARY.md](DATA_DICTIONARY.md); giới hạn & chỉ số kiểm chứng chống học vẹt: [MODEL_CARD.md](MODEL_CARD.md) và [AI01_MODEL_CARD.md](AI01_MODEL_CARD.md). Swagger: `/docs` (tắt mặc định ở production).

## Gợi ý tích hợp (Python)

```python
import requests

class AiClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers["X-API-Key"] = api_key
        self.timeout = timeout

    def get(self, path: str, **params):
        response = self.session.get(f"{self.base_url}/api/v1{path}", params=params, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def post(self, path: str, payload: dict):
        response = self.session.post(f"{self.base_url}/api/v1{path}", json=payload, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

ai = AiClient(AI_BASE_URL, AI_API_KEY)
forecast = ai.get("/enrollment/forecast", horizon=3)
```

Nguyên tắc tích hợp:

- Đặt `timeout`; xử lý `503` (DB hoặc model tạm thời không sẵn sàng) bằng thông báo "chưa có dữ liệu" thay vì lỗi hệ thống, và `401` như lỗi cấu hình khóa.
- Chỉ Manager được xem kết quả: phân quyền người dùng cuối do backend chính xử lý, AI service chỉ xác thực service-to-service.
- Hiển thị kèm `limitations`, `warnings` và khoảng dự báo; không trình bày dự báo như cam kết tuyệt đối.
- Với gợi ý, hiển thị `evidence` và `period`; `rules[].status = "skipped"` nghĩa là thiếu dữ liệu, không phải "không có gợi ý nào đáng kể".
- Không tự động hành động (loại lead, cắt lương, khóa học viên) dựa trên kết quả AI.
- Service hỗ trợ **tự động nạp nóng model (Auto Hot-Reload theo mtime)** sau khi retrain mà không cần khởi động lại server.

## Việc vận hành & Học liên tục sau bàn giao

| Việc | Tần suất | Cách làm |
|---|---|---|
| Nạp thêm sổ năm học Excel & Retrain trọn gói 6 mô hình | Hàng tháng / cuối năm học hoặc khi thấy `DATA_STALE` | `.\venv\Scripts\python.exe scripts\retrain_all.py` (tự nạp gộp Excel không trùng, train trực tiếp từ SQL Server, kiểm duyệt Anti-Overfitting Gate `Gap <= 5%` & tự động Hot-Reload) |
| Trình diễn & kiểm chứng Scorecard chống học vẹt | Khi cần báo cáo Manager | `.\venv\Scripts\python.exe scripts\demo_continuous_learning.py` |
| Đối chiếu dự báo với thực tế | Hàng tháng | So `forecasts[0]` của tháng trước với thực tế phát sinh trên SQL Server |
| Đổi `AI_API_KEY` | Định kỳ hoặc khi nghi lộ | Xem mục Xác thực trong [DEPLOYMENT.md](DEPLOYMENT.md) |
| Kiểm tra `/health/database` | Khi triển khai | `read_only` phải là `true` trên toàn bộ bảng SQL |

## Bằng chứng kiểm thử

Chạy toàn bộ bộ test tự động trên Windows (Active Virtual Environment `venv/` — Python 3.14.7):

```powershell
.\venv\Scripts\python.exe -m pytest tests -q
```

| Nhóm | Tệp test |
|---|---|
| Database (truy vấn chỉ-đọc, quyền, engine) | `test_database.py` |
| Kiểm tra dữ liệu 9 quy tắc | `test_validation.py` |
| Analytics (service và API) | `test_analytics.py`, `test_analytics_api.py` |
| Feature engineering, baseline, chọn model | `test_features.py`, `test_baselines.py`, `test_model_selection.py` |
| Nạp model, dự báo & gợi ý | `test_model_service.py`, `test_forecast_api.py`, `test_recommendations.py`, `test_recommendations_api.py` |
| Xác thực, che bí mật, lỗi DB, schema Swagger | `test_security.py`, `test_response_contract.py` |
| AI01 Tuition Engine, AI02 Mở rộng, AI03 Tài chính & Anti-Overfitting Gates | `test_tuition_engine.py`, `test_complete_ai_suite.py` |
| Cấu hình Docker/compose & tính nhất quán tài liệu | `test_deployment_files.py`, `test_documentation.py` |

## Giới hạn đã biết khi bàn giao

- Dữ liệu hiện phủ **84 tháng liên tục (`2019-10` → `2026-09`)**; khi trung tâm mở rộng cơ sở mới hoặc thay đổi đột biến biểu phí/chính sách marketing, cần chạy `scripts/retrain_all.py` để cập nhật phân phối mới.
- Đã tích hợp sẵn **Rate Limiting (`RATE_LIMIT_PER_MINUTE=600`, trả `HTTP 429` + `Retry-After`)**, theo dõi độ trễ `X-Process-Time-Ms`, bộ đếm lỗi 4xx/5xx và security headers (`Strict-Transport-Security`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`) tương thích `X-Forwarded-For` / `X-Forwarded-Proto` sau Nginx/HTTPS.
- Kết nối thật tới SQL Server của môi trường triển khai cần được kiểm tra bằng `/api/v1/health/database` (`read_only: true`).
