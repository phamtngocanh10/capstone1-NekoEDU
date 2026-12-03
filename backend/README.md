# NEKO Edu – Backend API

Hệ thống hiện chỉ dùng dữ liệu thực từ `Nekoedudulieu.xlsx`, chốt **30/09/2026**.
Lệnh nạp mẫu đã bị tắt; dữ liệu mẫu cũ được sao lưu trước khi thay thế.
Nguồn, checksum và tổng hợp tháng lưu ở schema **0017**.
Schema hiện tại **0018** thêm cột lưu ảnh minh chứng cho yêu cầu chuyển khoản, giữ hóa đơn/giao dịch cũ.
Học viên tải ảnh khi chuyển khoản; Manager đối chiếu tại Học phí → Xác nhận thanh toán.
Thông tin nhận tiền được cấu hình ở `config/center_payment_account.json`; ảnh QR dùng đúng tệp trung tâm cung cấp.
Tài khoản Manager `mg01` giữ thông tin đăng nhập hiện có. Giảng viên thực `gvvn01` đã được
cấp đăng nhập cho bàn giao và giữ 3 lớp; mật khẩu riêng không nằm trong mã nguồn, xem [DEMO.md](DEMO.md).

Frontend tại `../frontend` có giao diện Manager, Giảng viên và Học viên/Phụ huynh (`/student`). Tab dự báo vận hành ở
`/tuyensinh/van-hanh` đọc kết quả thực từ `/api/v1/manager/ai/preview`.
Manager kiểm tra và cấp tài khoản người nhận qua `/api/v1/manager/recipient-accounts`;
POST `/provision` yêu cầu chọn rõ `student_ids` và `confirm: true`. Mật khẩu trả một lần,
không tự gửi email hoặc mở khóa tài khoản cũ. Thông báo chỉ hỗ trợ IN_APP; Email/Push chưa triển khai.
Portal trợ giảng chưa hoàn chỉnh trong bản frontend này.
Quy định học phí xác nhận 30/11/2026 được lưu DRAFT tại `config/tuition_policy.draft.json`,
chưa có ngày hiệu lực và chưa áp dụng vào hóa đơn thực. API đọc: `/api/v1/tuition-policies/draft`.
Chạy `node scripts/start_demo.mjs` để mở FE/BE/worker với dữ liệu hiện có; không chạy seed reset nếu cần giữ database.
Lịch học và lịch dạy tiếp tục theo thứ/giờ/phòng đã đăng ký đến ngày kết thúc lớp. Khi mở demo,
lịch được đồng bộ trước khi báo sẵn sàng; worker tiếp tục kiểm tra mỗi 30 giây. Các buổi sinh thêm
chỉ là kế hoạch SCHEDULED, không tự tạo điểm danh, kết quả học, hóa đơn hay giao dịch.
Nếu chạy BE/FE riêng, chạy `.venv\Scripts\python.exe -m flask --app run process-pending-work --watch`
để duy trì lịch và tác vụ hẹn giờ. Xem trước riêng lịch bằng `flask sync-class-schedules --dry-run`.

Flask REST API cho nền tảng quản lý trung tâm Anh ngữ NEKO Edu.

- **Flask 3** + **flask-smorest** (routing, validate dữ liệu bằng marshmallow, tự sinh Swagger)
- **Microsoft SQL Server / SQLEXPRESS** + **pyodbc** + **Flask-SQLAlchemy** + **Flask-Migrate**
- **JWT** (Flask-JWT-Extended), mật khẩu băm **bcrypt**
- **pytest** để test

## Yêu cầu

- Python 3.11+
- Microsoft SQL Server 2022 (local, Docker hoặc server dùng chung)
- Microsoft ODBC Driver 18 for SQL Server

## Cài đặt & chạy

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # sửa DATABASE_URL, TEST_DATABASE_URL, JWT_SECRET_KEY

# Tạo trước 2 database trên SQL Server: neko_edu và neko_edu_test
# Ví dụ với sqlcmd (thay user/password theo môi trường):
sqlcmd -S localhost,1433 -U sa -P 'your-password' -C \
  -Q "CREATE DATABASE neko_edu; CREATE DATABASE neko_edu_test;"

flask db upgrade                   # tạo bảng (migration)
python scripts/import_real_workbook.py  # kiểm tra nguồn thực và xem kế hoạch nhập, chưa ghi dữ liệu

python run.py                      # http://127.0.0.1:8000, Swagger: http://127.0.0.1:8000/docs
pytest                             # chạy test (dùng TEST_DATABASE_URL)
```

### Dữ liệu và tài khoản

Giữ đăng nhập Manager hiện có và mở đúng tài khoản Giảng viên thực `gvvn01` để bàn giao.
Các nhân sự khác giữ nguyên trạng thái chờ Manager cấp quyền. Tài khoản mẫu cũ không thuộc
bộ dữ liệu đang chạy. Thông tin đăng nhập riêng và báo cáo kiểm tra nằm trong `.local-backups`.
Không tự tạo lịch sử hoàn thành khóa, nghỉ học, tuyển sinh mới hay biên lai không có trong file.
Tổng thu chi 13 tháng được lưu riêng với 32 giao dịch sổ quỹ để tránh cộng trùng.

## API

| Method | URL | Quyền | Mô tả |
|---|---|---|---|
| GET | `/api/v1/health` | Public | Kiểm tra server |
| POST | `/api/v1/auth/login` | Public | Đăng nhập bằng username **hoặc** email |
| GET | `/api/v1/auth/me` | Đã đăng nhập | Tài khoản và hồ sơ nhân sự/học viên hiện tại |
| POST | `/api/v1/auth/logout` | Đã đăng nhập | Thu hồi access token hiện tại |
| PATCH | `/api/v1/auth/password` | Đã đăng nhập | Đổi mật khẩu (yêu cầu mật khẩu hiện tại) |
| GET | `/api/v1/users` | Manager | Danh sách tài khoản: `page`, `page_size` (≤100), `role`, `status`, `q` |
| POST | `/api/v1/users` | Manager | Tạo tài khoản |
| GET | `/api/v1/users/<id>` | Manager | Chi tiết tài khoản |
| PATCH | `/api/v1/users/<id>` | Manager | Cập nhật tài khoản và role |
| PATCH | `/api/v1/users/<id>/status` | Manager | Khóa, mở khóa hoặc ngừng hoạt động |
| POST | `/api/v1/users/<id>/reset-password` | Manager | Đặt lại mật khẩu tài khoản khác |
| GET | `/api/v1/staff` | Staff (Manager, GV, TG) | Danh bạ: `position`, `status`; chỉ Manager thấy đơn giá |
| POST | `/api/v1/staff` | Manager | Tạo hồ sơ nhân sự cho tài khoản staff |
| GET | `/api/v1/staff/<id>` | Manager | Chi tiết hồ sơ nhân sự và đơn giá |
| PATCH | `/api/v1/staff/<id>` | Manager | Cập nhật hồ sơ; đồng bộ position với role |
| GET | `/api/v1/classes/<id>/staff` | Manager/GV/TG được giao | Xem phân công trong phạm vi lớp |
| PATCH | `/api/v1/classes/<id>/staff` | Manager | Phân công giảng viên chính và trợ giảng |
| GET | `/api/v1/students` | Đã đăng nhập, theo phạm vi | Danh sách, tìm kiếm và filter học viên |
| POST | `/api/v1/students` | Manager | Tạo học viên, guardian/tài khoản trong một transaction |
| GET | `/api/v1/students/<id>` | Đã đăng nhập, theo phạm vi | Chi tiết học viên |
| PATCH | `/api/v1/students/<id>` | Manager | Cập nhật hành chính, không đổi level/tài khoản |
| POST | `/api/v1/students/<id>/level-transfers` | Manager | Chuyển cấp và lưu lịch sử bất biến |
| GET | `/api/v1/students/<id>/learning-history` | Theo phạm vi học viên | Lịch sử cấp độ, lớp, ghi danh và kết quả hiện có |
| GET/POST | `/api/v1/guardians` | Manager | Danh sách và tạo guardian |
| GET/PATCH | `/api/v1/guardians/<id>` | Manager | Xem và cập nhật guardian |
| POST/DELETE | `/api/v1/users/<user_id>/students/<student_id>` | Manager | Thêm/gỡ liên kết tài khoản-học viên |
| GET | `/api/v1/levels` | Đã đăng nhập | Danh mục 8 cấp độ cố định |
| PATCH | `/api/v1/levels/<id>` | Manager | Sửa tên và khoảng tuổi của cấp độ |
| GET/POST | `/api/v1/admission-leads` | Manager | Danh sách/tạo lead tuyển sinh |
| PATCH | `/api/v1/admission-leads/<id>` | Manager | Cập nhật lead, điểm đầu vào và trạng thái |
| POST | `/api/v1/admission-leads/<id>/convert` | Manager | Tạo/link học viên và chuyển lead sang ENROLLED |
| GET/POST | `/api/v1/classes/<id>/schedules` | Theo phạm vi/Manager | Xem hoặc tạo lịch học định kỳ |
| PATCH/DELETE | `/api/v1/schedules/<id>` | Manager | Sửa hoặc xóa lịch định kỳ |
| POST | `/api/v1/classes/<id>/sessions/generate` | Manager | Sinh buổi học idempotent từ lịch định kỳ |
| GET | `/api/v1/sessions` | Theo phạm vi | Danh sách buổi học và bộ lọc |
| GET/PATCH | `/api/v1/sessions/<id>` | Theo phạm vi/Manager | Xem hoặc sửa buổi ngoại lệ |
| POST | `/api/v1/classes/<id>/sessions` | Manager | Tạo buổi ngoại lệ hoặc học bù |
| POST | `/api/v1/sessions/<id>/cancel` | Manager | Hủy buổi với lý do và audit |
| POST | `/api/v1/sessions/<id>/complete` | Manager/GV phụ trách | Hoàn thành buổi sau khi đủ điểm danh |
| GET/PUT | `/api/v1/sessions/<id>/attendances` | Theo phạm vi/Manager, GV, TG phụ trách | Xem roster hoặc ghi điểm danh hàng loạt |
| PATCH | `/api/v1/attendances/<id>` | Manager/GV/TG phụ trách | Sửa điểm danh, bắt buộc lý do và lưu lịch sử |
| GET | `/api/v1/attendances/<id>/history` | Theo phạm vi | Xem lịch sử thay đổi điểm danh |
| GET | `/api/v1/attendances/report` | Theo phạm vi | Thống kê theo học sinh, lớp và thời gian từ dữ liệu gốc |
| GET/POST | `/api/v1/assessments` | Theo phạm vi/Manager, GV phụ trách | Danh sách hoặc tạo đợt đánh giá |
| GET/PATCH | `/api/v1/assessments/<id>` | Theo phạm vi/Manager, GV phụ trách | Xem hoặc sửa assessment DRAFT |
| GET/PUT | `/api/v1/assessments/<id>/results` | Theo phạm vi/Manager, GV phụ trách | Roster kết quả hoặc nhập điểm trực tiếp |
| POST | `/api/v1/assessments/<id>/imports/preview` | Manager/GV phụ trách | Preview file Excel trước khi import |
| POST | `/api/v1/assessments/<id>/imports/confirm` | Manager/GV phụ trách | Xác nhận import Excel atomic |
| PATCH | `/api/v1/results/<id>` | Manager/GV phụ trách | Sửa điểm có reason, history và audit |
| POST | `/api/v1/assessments/<id>/publish` | Manager/GV phụ trách | Công bố kết quả |
| POST | `/api/v1/assessments/<id>/unpublish` | Manager/GV phụ trách | Thu hồi công bố |
| GET | `/api/v1/students/<id>/results` | Theo phạm vi học sinh | Chỉ xem các assessment PUBLISHED |
| GET | `/api/v1/assessments/<id>/export` | Manager/GV phụ trách | Xuất kết quả assessment dạng Excel |
| GET | `/api/v1/classes/<id>/results/export` | Manager/GV phụ trách | Xuất toàn bộ kết quả lớp dạng Excel |

Chi tiết request/response xem trên Swagger `/docs`. Bấm **Authorize** rồi dán access token để gọi thử API cần đăng nhập.

### Demo: Login → nhận token → gọi API private

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username": "mg01", "password": "YOUR_CURRENT_PASSWORD"}' | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')

curl http://127.0.0.1:8000/api/v1/auth/me -H "Authorization: Bearer $TOKEN"     # 200
curl http://127.0.0.1:8000/api/v1/users   -H "Authorization: Bearer $TOKEN"     # 200 (Manager)
curl http://127.0.0.1:8000/api/v1/users                                          # 401 (chưa đăng nhập)
```

### Quy tắc xác thực & phân quyền

- **Đăng nhập:**
  - Có `@` thì tìm theo email (không phân biệt hoa thường), ngược lại tìm theo username (phân biệt hoa thường). Username được bỏ khoảng trắng hai đầu, mật khẩu thì giữ nguyên.
  - Sai username/email hay sai mật khẩu đều trả **cùng một lỗi 401**, nên không dò được tài khoản nào tồn tại.
  - Tài khoản `LOCKED`/`INACTIVE` chỉ nhận **403** khi đã nhập đúng mật khẩu.
  - Đăng nhập thành công thì cập nhật `last_login_at` và ghi `audit_logs` (action `LOGIN`, kèm IP).
- **Token:**
  - JWT HS256, hạn mặc định 480 phút (`JWT_ACCESS_TOKEN_EXPIRES_MINUTES`). Gửi ở header `Authorization: Bearer <token>`.
  - Token thiếu, sai, bị sửa hay hết hạn đều trả **401**.
  - Logout ghi token vào blacklist trong SQL Server; token đó không thể sử dụng lại.
  - Tài khoản bị xóa/khóa, được mở khóa hoặc đổi/reset mật khẩu thì token cũ không dùng được nữa (401).
- **Phân quyền:**
  - Role luôn lấy từ **DB** ở mỗi request, không tin claim `role` trong token, nên đổi role là có hiệu lực ngay.
  - Không đủ quyền thì trả **403**.
  - Quyền được kiểm tra **trước** khi validate input: chưa đăng nhập hoặc không đủ quyền sẽ nhận 401/403 chứ không nhận 422.
  - Service kiểm tra thêm phạm vi tài nguyên: staff chỉ truy cập lớp/buổi học khi được phân công ở cấp lớp hoặc buổi học.
  - Tài khoản Student/Parent có thể liên kết nhiều học viên qua `student_user_links`; chỉ liên kết có `can_view=true` được cấp quyền đọc.

## Database & migration

- Đối chiếu đầy đủ các màn Manager/Giảng viên, schema đích **0012**, quy trình backup và kiểm thử riêng: [DATABASE.md](DATABASE.md). Dùng `scripts/prepare_database.py` để kiểm tra/nâng cấp database hiện có; không chạy lại seed để nâng cấp.
- Database dùng Microsoft SQL Server qua URL `mssql+pyodbc` và ODBC Driver 18.
- Trên macOS có thể cài driver bằng Homebrew theo hướng dẫn chính thức của Microsoft;
  trên Windows cài Microsoft ODBC Driver 18 trực tiếp.
- Schema gốc do team Database quản lý. Migration đầu tiên (`migrations/versions/0001_initial_schema.py`) chạy file T-SQL `migrations/sql/0001_initial_schema.sql`, gồm 27 bảng. Schema đến 0012 có 69 bảng (gồm bảng Alembic): bổ sung xác thực, điểm danh, học phí, hồ sơ, quyền, điểm 4 kỹ năng, trợ giảng, tài liệu, nhận xét, thông báo và dự báo.
- **Không sửa** file SQL đó. Khi schema thay đổi, tạo migration mới:
  ```bash
  flask db migrate -m "mo ta thay doi"   # autogenerate từ model
  flask db revision -m "mo ta"          # hoặc migration viết tay (op.execute SQL)
  flask db upgrade
  ```
- Model (`app/models/`) khai báo các bảng đang dùng (`roles`, `users`, `staff_profiles`, `audit_logs`, `revoked_tokens`). Kiểu dữ liệu và tên constraint phải khớp schema. Kiểm tra bằng `flask db check`; test `test_models_match_database_schema` cũng kiểm tra việc này.
- Autogenerate **bỏ qua** các bảng chưa có model và bỏ qua comment cột (xem `migrations/env.py`), nên không sinh nhầm lệnh `DROP TABLE`.
- Dữ liệu thực: `scripts/import_real_workbook.py`. `flask seed` đã bị tắt; bản mẫu được chuyển sang kho sao lưu cục bộ.

## Cấu trúc thư mục

```
backend/
├── app/
│   ├── __init__.py                  # create_app(): tạo app, gắn extension, đăng ký router
│   ├── config.py                    # Cấu hình theo môi trường (development / testing / production)
│   ├── extensions.py                # api, db, migrate, jwt, cors
│   ├── commands.py                  # Worker, seed cũ bị chặn
│   ├── routers/                     # URL + middleware + schema + Swagger
│   │   ├── __init__.py              # register_routers(), prefix /api/v1
│   │   ├── auth_router.py
│   │   ├── user_router.py
│   │   ├── staff_router.py
│   │   └── health_router.py
│   ├── middlewares/
│   │   └── auth.py                  # auth_required(*roles) + xử lý lỗi JWT
│   ├── controllers/                 # auth_, user_, staff_, health_controller.py
│   ├── services/                    # nghiệp vụ + authorization_service kiểm tra quyền tài nguyên
│   ├── models/                      # Role, User, StaffProfile, AuditLog, RevokedToken
│   ├── schemas/                     # marshmallow: auth_, user_, staff_, common_schema.py
│   └── common/
│       ├── errors.py                # AppError, NotFoundError, ... + handler trả JSON
│       └── security.py              # hash/verify mật khẩu (bcrypt)
├── migrations/                      # Alembic (Flask-Migrate)
│   ├── sql/0001_initial_schema.sql  # Schema gốc từ team Database
│   └── versions/
├── scripts/import_real_workbook.py  # Kiểm tra / nhập dữ liệu thực có sao lưu
├── tests/                           # pytest
├── run.py                           # Entry point
├── requirements.txt / requirements-dev.txt
├── .env.example                     # Mẫu biến môi trường
└── .flaskenv                        # FLASK_APP=run.py cho lệnh flask
```

## Luồng xử lý: router → middleware → controller → service → model

| Layer | Làm gì | Không làm gì |
|---|---|---|
| **router** | Khai báo URL + method, gắn `auth_required`, validate input/output bằng schema, mô tả Swagger | Không viết logic, chỉ gọi controller |
| **middleware** | Xác thực token, kiểm tra role | |
| **controller** | Nhận input đã validate (body, query, path, user hiện tại), gọi service, trả data | Không truy cập database trực tiếp |
| **service** | Business logic, làm việc với model/database | Không đọc `request`, không trả response HTTP |
| **model** | Ánh xạ bảng database | |
| **schema** | Định nghĩa dữ liệu vào/ra (marshmallow) | |

Lỗi nghiệp vụ thì `raise` lỗi từ `app/common/errors.py` (ví dụ `raise NotFoundError("Không tìm thấy khóa học")`), handler sẽ tự trả JSON.

## Thêm chức năng mới

Ví dụ chức năng `courses`:

1. `app/models/course.py`: model, khớp với bảng `courses` (chạy `flask db check`).
2. `app/schemas/course_schema.py`: schema input/output.
3. `app/services/course_service.py`: logic.
4. `app/controllers/course_controller.py`: gọi service.
5. `app/routers/course_router.py`:
   ```python
   router = Blueprint("courses", __name__, description="Quản lý khóa học")

   @router.route("", methods=["POST"])
   @auth_required(RoleCode.MANAGER)             # đặt ngay dưới route: kiểm tra quyền trước
   @router.arguments(CourseCreateSchema)        # validate body, sai -> 422
   @router.response(201, CourseSchema)          # định dạng output
   def create_course(payload):
       """Tạo khóa học"""
       return course_controller.create_course(payload)
   ```
   API public (không cần token) thêm `@router.doc(security=[])` để Swagger không đòi token.
6. Đăng ký trong `app/routers/__init__.py`:
   ```python
   from app.routers.course_router import router as course_router
   api.register_blueprint(course_router, url_prefix=f"{API_PREFIX}/courses")
   ```
7. Viết test trong `tests/test_courses.py` (dùng fixture `users`, `auth_header` trong `conftest.py`).

## Format lỗi

Mọi lỗi đều trả JSON cùng một dạng:

```json
{ "code": 403, "status": "Forbidden", "message": "Bạn không có quyền thực hiện chức năng này" }
```

Lỗi validate input (422) có thêm trường `errors` chỉ ra field nào sai:

```json
{ "code": 422, "status": "Unprocessable Entity", "message": "Dữ liệu gửi lên không hợp lệ",
  "errors": { "json": { "password": ["Missing data for required field."] } } }
```

## Test

```bash
pytest          # toàn bộ test: auth, tài khoản, nhân sự, học viên, lịch học, điểm danh, migration, seed
```

Test chạy trên `TEST_DATABASE_URL`. Mỗi lần chạy, DB test bị **xóa sạch** rồi migrate lại, nên tên DB bắt buộc kết thúc bằng `_test` (test sẽ dừng nếu không đúng).
