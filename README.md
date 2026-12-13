# capstone1-NekoEDU

Monorepo NEKO Edu gồm giao diện React, API Flask và dịch vụ dự báo FastAPI.

```text
capstone1-NekoEDU/
  backend/    Flask, .venv cục bộ, migrations và seeds gốc
  frontend/   React/Vite, source FE hiện tại
  database/   Tài liệu và chỉ mục nguồn schema/migration/seed
  ai/         Scripts, notebooks, dữ liệu và mô hình AI của nhóm
  docs/
```

[Chạy demo và tài khoản](RUN_DEMO.md) · [Database](database/README.md) · [Báo cáo tổ chức lại và khôi phục](MONOREPO.md)

Dịch vụ [AI](ai/README.md) dùng các mô hình đã đóng gói trong `ai/models/`. Flask gọi FastAPI để phục vụ các tính năng dự báo trên giao diện.

## Cài lần đầu trên máy thành viên (PowerShell)

Mở terminal tại thư mục gốc `capstone1-NekoEDU` vừa clone. Để chạy cả ba phân hệ, cần Python 3.12 trở lên, Node.js đáp ứng `^20.19.0 || >=22.12.0` theo Vite trong `frontend/package-lock.json`, Microsoft SQL Server và Microsoft ODBC Driver 18 for SQL Server. SQL Server phải có database và quyền kết nối phù hợp với máy của bạn.

```powershell
# Chạy tại thư mục gốc của bản clone; giữ môi trường cục bộ nếu đã có.
if (-not (Test-Path -LiteralPath '.\backend\.venv')) {
    py -3 -m venv .\backend\.venv
}
.\backend\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt
if (-not (Test-Path -LiteralPath '.\ai\venv')) {
    py -3 -m venv .\ai\venv
}
.\ai\venv\Scripts\python.exe -m pip install -r .\ai\requirements.txt
npm.cmd --prefix .\frontend ci

# Chỉ tạo cấu hình khi chưa có, không ghi đè .env hiện tại.
if (-not (Test-Path -LiteralPath '.\backend\.env')) {
    Copy-Item -LiteralPath '.\backend\.env.example' -Destination '.\backend\.env'
}
if (-not (Test-Path -LiteralPath '.\frontend\.env')) {
    Copy-Item -LiteralPath '.\frontend\.env.example' -Destination '.\frontend\.env'
}
if (-not (Test-Path -LiteralPath '.\ai\.env')) {
    Copy-Item -LiteralPath '.\ai\.env.example' -Destination '.\ai\.env'
}
notepad .\backend\.env
```

Trong `backend/.env`, thay placeholder trong `DATABASE_URL` bằng SQL Server, tên database, tài khoản và mật khẩu được cấp trên máy của bạn; ký tự đặc biệt trong tên/mật khẩu cần URL-encode. Mẫu dùng SQL authentication qua TCP; nếu dùng Windows authentication hoặc named instance, cấu hình kết nối phải tương ứng với SQL Server của bạn. Đặt `SECRET_KEY` và `JWT_SECRET_KEY` riêng; JWT cần ít nhất 32 ký tự ngẫu nhiên. Lệnh tạo một giá trị để tự điền vào mỗi khóa:

```powershell
.\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Giữ `VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1` trong `frontend/.env` khi chạy BE trên cùng máy. Ví dụ CORS cho phép cả `localhost:5173` và `127.0.0.1:5173`. Không đưa `.env` thật hoặc thông tin kết nối cá nhân lên Git.

Cấu hình `DATABASE_URL` của Flask tới DB nghiệp vụ `neko_edu`. Cấu hình FastAPI tới DB `neko_edu_ai` bằng tài khoản chỉ đọc. Đặt cùng một `AI_API_KEY` trong `backend/.env` và `ai/.env`. Flask mặc định gọi FastAPI tại `http://127.0.0.1:8001`. Xem [hướng dẫn AI](ai/README.md) để kiểm tra kết nối.

Sau khi clone, cấu hình quyền kết nối tới SQL Server của nhóm hoặc chuẩn bị database trên máy của bạn. Nếu chủ động tạo database mẫu mới, làm theo [hướng dẫn backend](backend/README.md), [tài liệu database](database/README.md) và [quy trình nâng cấp](backend/DATABASE.md). Chỉ chạy seed trên database mẫu riêng vì seed xóa dữ liệu trong database đích. Các lệnh kiểm thử dùng database riêng có tên kết thúc bằng `_test`.

## Chạy sau khi đã cài và cấu hình

Mở ba terminal PowerShell tại thư mục gốc. Khởi động AI trước, sau đó chạy backend và frontend.

Terminal AI

```powershell
Set-Location .\ai
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Terminal Backend

```powershell
.\backend\.venv\Scripts\python.exe -m flask --app backend/run.py run --host 127.0.0.1 --port 8000 --no-reload --no-debugger
```

Terminal Frontend

```powershell
npm.cmd --prefix .\frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Mở http://127.0.0.1:5173. Swagger Flask ở http://127.0.0.1:8000/docs và Swagger AI ở http://127.0.0.1:8001/docs trong môi trường phát triển. Giữ các terminal mở trong lúc dùng ứng dụng.

Sau khi mở AI, có thể dùng `node .\backend\scripts\start_demo.mjs` để khởi động Flask, React và worker hẹn giờ.

BE giữ nguyên `.env` và `.venv` tại `backend/`. API base URL, CORS và Vite port không đổi vì chỉ thay vị trí source. Dependencies FE đã được chép cục bộ từ bản đang chạy, được Git bỏ qua. Nếu cần cài lại: `npm.cmd --prefix .\frontend ci`.

Giữ `.env` thật, mật khẩu, `node_modules`, `.venv`, caches và các bản backup ngoài commit. Không cần migration hay seed để mở lại demo.
