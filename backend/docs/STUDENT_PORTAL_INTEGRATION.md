# Tích hợp đầy đủ FE Học viên / Phụ huynh — 19/11/2026

> Tài liệu lịch sử của lần tích hợp dữ liệu mẫu ngày 19/11. Các tài khoản, schema và lệnh seed
> phía dưới không thuộc bản dữ liệu thực đang chạy và không dùng để mở lại demo hiện tại.
> Trạng thái mới: [INTEGRATION_STATUS.md](../INTEGRATION_STATUS.md); cách chạy và đối soát ảnh:
> [DEMO.md](../DEMO.md). Bản hiện tại chỉ dùng dữ liệu thực do trung tâm cung cấp.

> Tài liệu lịch sử của lần tích hợp dữ liệu mẫu ngày 19/11. Các tài khoản, schema và lệnh seed
> phía dưới không thuộc bản dữ liệu thực đang chạy và không dùng để mở lại demo hiện tại.
> Trạng thái mới: [INTEGRATION_STATUS.md](../INTEGRATION_STATUS.md); cách chạy và đối soát ảnh:
> [DEMO.md](../DEMO.md). Bản hiện tại chỉ dùng dữ liệu thực do trung tâm cung cấp.

Frontend sử dụng `D:\NekoEDU-FE\frontend`; backend sử dụng `D:\capstone1-NekoEDU\backend`.
Giữ các màn hình/menu của nhóm, thay nguồn dữ liệu trình duyệt bằng API JWT và SQL Server.
Các thay đổi Manager/Giảng viên/Trợ giảng có sẵn trên máy được giữ lại.

## Kết quả

| Phần FE | Backend và dữ liệu |
|---|---|
| Đăng nhập / đăng xuất / đổi mật khẩu | Cùng JWT, thu hồi token, hash và auth_version của hệ thống; bỏ kiểm tra mật khẩu JS ph01/hv01 |
| Bộ chọn học viên | students.user_id và student_user_links.can_view, truy vấn lại quyền hiện tại |
| Trang chủ / khóa học | Catalog lớp thật, ghi danh, tiến độ theo dữ liệu lớp; không tự ghi danh khi GET |
| Chương trình lớp | classes.curriculum_json; Manager sửa tại Khóa học → Chi tiết lớp → Nội dung chương trình |
| Đăng ký | portal_course_registrations PENDING; Manager duyệt mới tạo enrollment, kiểm tra cấp độ/trạng thái/sĩ số |
| Lịch và chuyên cần | class_sessions, class_enrollments, attendances; giữ phạm vi ngày ghi danh/rời lớp |
| Điểm / nhận xét | Chỉ assessments PUBLISHED, điểm kỹ năng 0–9, thang điểm tổng từ assessment; nhận xét từ student_comments |
| Tài liệu / audio | File nhị phân trong stored_files và phạm vi teaching_document_classes; FE lấy blob bằng Bearer rồi mở/tải |
| Học phí | Hóa đơn SQL, tách tổng phải thu / đã thu / còn nợ; không đánh dấu PAID từ trình duyệt |
| Xác nhận thanh toán | portal_payment_requests PENDING; Manager đối soát rồi dùng nghiệp vụ thu tiền cũ để ghi payment + receipt + ledger trong cùng transaction |
| Thông báo / phản hồi | Recipient thực, đọc/chưa đọc SQL, kiểm tra học viên đích; phản hồi đồng bộ hộp tiếp nhận và chi tiết thông báo của Manager |
| Đánh giá | Ba tiêu chí 1–5, một đánh giá cho mỗi học viên/lớp; lưu SQL và xuất hiện trong hộp tiếp nhận Manager |
| Hồ sơ / avatar | Lưu users và binary stored_files; kiểm tra email/điện thoại/ảnh, rollback toàn bộ khi lỗi |
| Hai nút Manager còn thiếu | “Xem tất cả” đơn từ mở hộp xử lý; “Quản lý mẫu” thêm/sửa/ngừng dùng mẫu thông báo SQL |

Student/Parent không còn lưu nghiệp vụ vào `neko-student-parent-data-v1` hoặc dùng phiên demo cũ.
Hai file dữ liệu mẫu trình duyệt đã được gỡ; localStorage chỉ giữ JWT/thông tin phiên và tên đăng nhập được ghi nhớ.
Không reset dữ liệu khi làm mới trang. Dữ liệu lỗi có trạng thái thử lại; form đợi API thành công trước khi đóng.

## API

Tiền tố `/api/v1/student-portal`, yêu cầu role STUDENT_PARENT:

- `GET /bootstrap`: aggregate tương thích cấu trúc FE; chỉ học viên đang được liên kết.
- `POST /registrations`, `POST /reviews`.
- `POST /invoices/{id}/payment-requests`: phương thức CASH/BANK_TRANSFER, requestKey để chống gửi trùng; số tiền lấy từ công nợ SQL.
- `PATCH /notifications/{id}/read`, `POST /notifications/read-all`, `POST /notifications/{id}/replies`.
- `PUT /profile`.
- `GET /documents/{id}/download`, `GET /notification-files/{id}/download`.

Tiền tố `/api/v1/manager/student-portal`, chỉ Manager:

- `GET /inbox`: đăng ký, yêu cầu khoản thu, đơn nghỉ/bảo lưu, phản hồi, đánh giá.
- `POST /registrations/{id}/review`, `POST /payment-requests/{id}/review`, `POST /leave-requests/{id}/review`.
- `GET/POST /templates`, `PUT/DELETE /templates/{id}`; DELETE ngừng sử dụng mẫu.
- `GET/PUT /classes/{id}/curriculum`.

Quyết định `{approve, note}` được ghi audit. Duyệt lặp không tạo thêm ghi danh/giao dịch.
Khóa lớp trước khi kiểm tra sĩ số; khóa hóa đơn trước request khi đối soát. Công nợ thay đổi sau khi gửi yêu cầu thì không tự thu số tiền cũ.
DENY trong ma trận quyền vẫn áp dụng cho endpoint và các collection nhúng trong bootstrap.

## Dữ liệu demo và cách chạy

```powershell
node .\scripts\start_demo.mjs
```

Mở `http://127.0.0.1:5173`. Tài khoản SQL demo mặc định:

| Tài khoản | Vai trò / phạm vi |
|---|---|
| mg01 | Manager; Tổng quan → Xem tất cả hoặc Thông báo → Yêu cầu và phản hồi học viên |
| gv01 | Giảng viên, gồm lớp Demo Portal 1 |
| tg01 | Trợ giảng, gồm lớp demo được phân công |
| ph01 | Phụ huynh của hai học viên Demo Portal |
| hv01 | Một học viên Demo Portal |

Mật khẩu mặc định: `Neko@2026`; seeder có thể lấy `NEKO_PORTAL_DEMO_PASSWORD` cho hai tài khoản portal mới.
Seeder không đổi mật khẩu của tài khoản đã có. Tên trùng khác nguồn demo làm seeder dừng và rollback.

Đã thêm riêng: 2 user, 1 guardian, 2 student, 2 class, 1 course, 1 room, 2 enrollment,
6 session, 6 attendance, 1 assessment đã công bố, 2 bộ điểm, 2 nhận xét, 2 tài liệu DOCX/MP3,
1 template, 1 announcement với 2 notification và chương trình cho hai lớp demo.
Hai hóa đơn `DEMO-P-HV01` / `DEMO-P-HV02`, mỗi hóa đơn 1.000.000đ, đều chưa thu tiền.
Không tạo payment/receipt/ledger thành công để giả lập giao dịch.

Script riêng, không dùng `flask seed` vì lệnh đó reset dữ liệu:

```powershell
.\.venv\Scripts\python.exe scripts\seed_student_portal.py --expected-database NEKO_EDU
.\.venv\Scripts\python.exe scripts\seed_student_portal.py --expected-database NEKO_EDU --apply
.\.venv\Scripts\python.exe scripts\check_student_portal.py
```

Lệnh đầu chỉ kiểm tra. Seeder thêm dữ liệu có khóa ổn định, giữ các sửa đổi hiện có;
lịch tương đối được neo vào ngày khai giảng đã lưu nên chạy lại ngày khác không nối thêm lịch mẫu.

## Schema, sao lưu và xác minh

- Migration 0014 thêm bốn bảng portal; 0015 thêm curriculum_json có CHECK JSON array. Schema hiện tại: **0015, 75 bảng**.
- Đã tạo COPY_ONLY backup và chạy RESTORE VERIFYONLY trước mỗi lần nâng schema.
- Backup trước 0014: `C:\Program Files\Microsoft SQL Server\MSSQL17.SQLEXPRESS\MSSQL\Backup\NEKO_EDU_BeforeUpgrade_20261119_005827_58f115df3ae5.bak`.
- Backup trước 0015: `C:\Program Files\Microsoft SQL Server\MSSQL17.SQLEXPRESS\MSSQL\Backup\NEKO_EDU_BeforeUpgrade_20261119_011410_d24809d38e3f.bak`.
- 488 hóa đơn cũ giữ nguyên: gốc 488.000.000đ, phải thu 478.000.000đ, đã thu 417.800.000đ.
- Giữ 427 payment tổng 417.800.000đ; ledger 727.286.000đ; payroll 152.380.000đ.
- Tổng gốc/phải thu toàn DB tăng đúng 2.000.000đ từ hai hóa đơn demo chưa thu; không tăng tiền đã thu.
- Dữ liệu sau bổ sung: 175 student, 18 class, 187 user, 490 invoice.

Kiểm thử chỉ chạy trên `NEKO_EDU_20261119_004335_1709ffe43a82_test`, fixture kiểm tra đúng database trước khi dọn dữ liệu test.
Các JUnit trong `.local-backups/`: `student-portal-regression-results.xml`, `student-portal-final-results.xml`, `student-portal-curriculum-results.xml`.
Báo cáo gộp theo case, lấy kết quả mới nhất: `student-portal-test-summary.json`.
Kết quả cuối theo từng case: **113 PASS, 0 FAIL, 0 SKIP** (gộp ba lượt 96, 83 và 30 ca, loại trùng theo tên case).
Đã kiểm tra rollback khoản thu, retry, suất cuối đồng thời, thu hồi liên kết, phạm vi file/thông báo, chỉ công bố điểm,
avatar, seeder chạy lại/ngày khác, template và chương trình lớp. FE build đạt; HTTP đủ bốn vai trò và tải DOCX/MP3 đạt.
`student-portal-live-check.json` lưu kết quả HTTP và đối chiếu tiền cũ; không lưu token/mật khẩu.

Chưa xác minh thao tác bấm trực tiếp trên mọi trang: browser access host không kết nối được.
Email/push ngoài ứng dụng, cổng thanh toán online và dự báo AI vẫn cần transport/provider/mô hình thật.
Các dịch vụ này không được báo thành công giả. Nội dung chương trình của lớp cũ chưa nhập được hiển thị là chưa cập nhật;
Manager có thể nhập tại màn chi tiết lớp. Không tự tạo điểm hoặc chương trình cho học viên cũ.
