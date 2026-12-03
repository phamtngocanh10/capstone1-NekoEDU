# Database NEKO Edu

Thư mục này lưu tài liệu database và bản backup đầy đủ của SQL Server `NEKO_EDU` để các thành viên khôi phục cùng cấu trúc và dữ liệu.

## Backup đầy đủ để bàn giao cho nhóm

- [NEKO_EDU_20261203T134716Z.bak.zip](snapshots/NEKO_EDU_20261203T134716Z.bak.zip): chứa `NEKO_EDU.bak`, bản FULL COPY_ONLY của toàn bộ database, bao gồm dữ liệu nghiệp vụ, tài khoản ứng dụng và các tệp nhị phân lưu trong database.
- [Manifest](snapshots/manifest.json): SHA-256 của ZIP và BAK, phiên bản SQL Server, revision schema, số bản ghi từng bảng và kết quả kiểm chứng.
- [Script restore](restore_snapshot.sql): khôi phục vào database chưa tồn tại; script dừng nếu tên database đã được sử dụng.

Bản chụp lúc **20:47:16 ngày 03/12/2026 (UTC+7)**, schema **0021**, gồm **85 bảng / 26.179 bản ghi**. Đã kiểm tra `RESTORE VERIFYONLY WITH CHECKSUM`, khôi phục thực tế vào database tạm, chạy `DBCC CHECKDB` không phát hiện lỗi, kiểm tra CRC của ZIP và đối chiếu SHA-256 của BAK trong ZIP. Database kiểm chứng tạm đã được xóa; database nguồn được giữ nguyên.

### Khôi phục trên máy thành viên

1. Pull nhánh `main` rồi giải nén ZIP vào một thư mục SQL Server đọc được, ví dụ `C:\NekoEDU-backup`. Trong thư mục đó phải có `NEKO_EDU.bak`.
2. Dùng `Get-FileHash -Algorithm SHA256` kiểm tra ZIP và BAK theo giá trị trong `snapshots/manifest.json`.
3. Mở `restore_snapshot.sql` bằng SSMS, kết nối đúng instance đích và sửa `@BackupFile` theo nơi đã giải nén. Script dùng đường dẫn data/log mặc định của instance và logical file `NEKO_EDU`, `NEKO_EDU_log` từ bản backup.
4. Chạy script khi máy đích chưa có database `NEKO_EDU`. Nếu tên này đã tồn tại, giữ database hiện có và chọn tên mới trong `@DatabaseName` để thử khôi phục riêng.
5. Cấu hình `backend/.env` trên máy thành viên theo instance, database và tài khoản SQL Server của máy đó. Tài khoản đăng nhập ứng dụng được giữ theo backup; thông tin đăng nhập hiện tại được bàn giao riêng.

Nguồn backup chạy **SQL Server 17.0.1000.7**; engine đích cần **17.x hoặc mới hơn**. Phiên bản SSMS không thay thế yêu cầu phiên bản engine. Backup database không bao gồm login cấp server, biến môi trường hoặc mật khẩu kết nối SQL Server trong `.env`.

Tham khảo Microsoft: [sao chép database bằng backup/restore](https://learn.microsoft.com/en-us/sql/relational-databases/databases/copy-databases-with-backup-and-restore?view=sql-server-ver17), [khôi phục tới vị trí mới với MOVE](https://learn.microsoft.com/en-us/sql/relational-databases/backup-restore/restore-a-database-to-a-new-location-sql-server?view=sql-server-ver17).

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
