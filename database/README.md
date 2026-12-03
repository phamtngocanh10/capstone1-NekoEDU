# Database NEKO Edu

Thư mục đầu mối tài liệu database trong monorepo. Database thực tế vẫn là SQL Server `NEKO_EDU`; không nằm trong thư mục source và không được sao chép/reset khi tổ chức lại project.

Giữ nguyên cấu trúc Backend và một nguồn schema duy nhất:

| Thành phần | Nguồn chính |
|---|---|
| SQL schema ban đầu | [0001_initial_schema.sql](../backend/migrations/sql/0001_initial_schema.sql) |
| Các phiên bản migration | [backend/migrations/versions](../backend/migrations/versions/) |
| Nguồn dữ liệu thực | `Nekoedudulieu.xlsx`, SHA-256 `e88542c3806bf774f5e43870344a786274d1632242840f7a9f85a636b05ecf42`, chốt 30/09/2026 |
| Kiểm tra và nhập nguồn thực | [import_real_workbook.py](../backend/scripts/import_real_workbook.py) |
| Nguồn, dữ liệu nguyên bản và tổng hợp tháng | [migration 0017](../backend/migrations/versions/0017_actual_workbook_provenance.py) |
| Ảnh minh chứng chuyển khoản | [migration 0018](../backend/migrations/versions/0018_portal_payment_proofs.py), cột nullable và FK; giữ nguyên các khoản thu cũ |
| Mapping/schema và backup trước đây | [DATABASE.md](../backend/DATABASE.md) |
| Hướng dẫn demo/SSMS | [backend/DEMO.md](../backend/DEMO.md) |

[sources.json](sources.json) ghi đường dẫn và SHA-256 của schema/migration hiện có để đối chiếu. Chỉ mục không chạy SQL. Bộ mẫu cũ đã chuyển vào sao lưu cục bộ và lệnh seed bị tắt. Dữ liệu nghiệp vụ đang chạy chỉ từ file người dùng xác nhận; không tạo lượt hoàn thành khóa hoặc nghỉ học còn thiếu. Giữ nguyên đăng nhập Manager hiện có và nhật ký an ninh.

Kiểm tra SQL chỉ đọc từ thư mục gốc:

```powershell
.\backend\.venv\Scripts\python.exe .\backend\scripts\check_demo.py
```
