# Xác nhận thanh toán học phí

Luồng học viên/phụ huynh dùng hóa đơn có thật và công nợ hiện tại trong SQL.
Gửi ảnh chuyển khoản chỉ tạo yêu cầu chờ xác nhận, chưa ghi nhận khoản thu.
Quản lý vào **Học phí → Xác nhận thanh toán** để xem ảnh và đối chiếu số tiền
trung tâm thực nhận trước khi duyệt hoặc từ chối.

## Gửi yêu cầu

`POST /api/v1/student-portal/invoices/{invoice_id}/payment-requests`
yêu cầu JWT vai trò `STUDENT_PARENT` và quyền xem hồ sơ hiện tại:

```json
{
  "maHocVien": 123,
  "phuongThuc": "chuyenKhoan",
  "requestKey": "unique-request-key",
  "reference": "Ma giao dich ngan hang",
  "proof": { "name": "chuyen-khoan.png", "mime": "image/png", "content": "BASE64" }
}
```

- `content` là base64 thuần, không có tiền tố data URL. Chỉ nhận PNG, JPEG,
  WebP có dấu hiệu định dạng khớp MIME; tối đa 5 MiB sau giải mã.
- Chuyển khoản mới bắt buộc có ảnh. Tiền mặt dùng `phuongThuc: "tienMat"`
  và bỏ `proof`. Server lấy số tiền còn nợ từ hóa đơn, không nhận số tiền từ client.
- Ảnh và yêu cầu được lưu cùng transaction; lỗi không để lại tệp mồ côi.
- `requestKey` chống gửi trùng. Gửi lại cùng yêu cầu không ghi thêm tệp/khoản thu;
  đổi học viên, hóa đơn, phương thức, nội dung đối chiếu hoặc ảnh gốc gây xung đột.
- Yêu cầu đã tồn tại trước migration 0018 vẫn có thể được gửi lại bằng khóa cũ
  mà không cần ảnh mới. Gửi lại không bổ sung/thay thế ảnh của yêu cầu cũ.

Phản hồi tạo mới gồm `{id, status: "PENDING", proof}`. `proof` là null nếu
không có ảnh, hoặc `{id, name, mime, size, downloadPath}`. Phản hồi retry cũ
có thể chỉ gồm `{id, status}`.

## Xem ảnh và xét duyệt

- Học viên: `GET /api/v1/student-portal/payment-requests/{id}/proof` và
  `/proof/download`. Chỉ tài khoản đã tải ảnh lên và còn quyền xem hồ sơ
  của hóa đơn mới truy cập được. Liên kết hồ sơ với một tài khoản khác không
  tự chia sẻ ảnh do người gửi trước tải lên.
- Quản lý: cùng đường dẫn dưới `/api/v1/manager/student-portal/`.
- Các đường dẫn yêu cầu Bearer token; ảnh không có URL công khai. Phản hồi
  tải ảnh có `Cache-Control: private, no-store` và `X-Content-Type-Options: nosniff`.
- `GET /api/v1/manager/student-portal/inbox` trả metadata `proof` cho yêu cầu khoản thu.
- `POST /api/v1/manager/student-portal/payment-requests/{id}/review`
  nhận `{approve: true|false, note: "..."}`.

Khi duyệt, server khóa hóa đơn và yêu cầu, kiểm tra lại công nợ, rồi tạo
payment, biên lai, giao dịch sổ quỹ và liên kết **đúng tệp ảnh gốc** trong cùng
transaction. Thiếu danh mục thu hoặc công nợ đã thay đổi làm rollback toàn bộ.
Từ chối không ghi khoản thu. Duyệt lặp không tạo thêm khoản thu hoặc bản sao ảnh.

## Schema và kiểm tra

Migration `0018` chỉ thêm `portal_payment_requests.proof_file_id` nullable,
khóa ngoại tới `stored_files`. Không sửa hóa đơn, khoản thu hay số dư đã nhập.
Downgrade dừng nếu còn tham chiếu ảnh để tránh làm mất liên kết chứng từ.

Chạy `python scripts/run_recipient_workflow_tests.py` bằng môi trường backend.
Runner xác minh database thử riêng có hậu tố `_test`, chạy các kiểm thử
operations, portal và tài khoản nhận tiền; trước/sau đối chiếu dấu vân tay
các bảng nghiệp vụ của database thật. Không gửi thông báo thử hoặc tạo khoản
thu thử trong database thật.
