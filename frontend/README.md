npm install
npm run dev

Mở `http://localhost:5173`. Dùng `npm run build` để kiểm tra và tạo bản chạy chính thức.

## Đọc code từ đâu?

| Thư mục / file             | Vai trò                                             |
| -------------------------- | --------------------------------------------------- |
| `src/main.jsx`             | Khởi động React và tải CSS                          |
| `src/router/index.jsx`     | Gắn đường dẫn với trang, kiểm tra vai trò đăng nhập |
| `src/pages/`               | Đăng nhập và khôi phục mật khẩu                     |
| `src/components/Manager/`  | Các trang và bố cục của Manager                     |
| `src/components/Lecturer/` | Các trang và bố cục của giảng viên                  |
| `src/components/StudentParent/` | Hộp thư, học phí và học tập của học viên/phụ huynh |
| `src/common/ui/`           | Nút, bảng, form, hộp thoại dùng chung               |
| `src/api/`                 | Hàm gọi Backend SQL qua API dùng chung              |
| `src/styles/`              | CSS của giao diện                                   |

Trong mỗi chức năng, bắt đầu từ `index.jsx`. Các file `data.js` hoặc `dulieu.js` giữ danh mục hiển thị, bộ nhớ đệm từ API và hàm xử lý dữ liệu.

## Cách đọc một component

1. Xem `import` để biết component sử dụng gì.
2. Xem `useState` để biết dữ liệu nào thay đổi khi người dùng thao tác.
3. Xem các hàm xử lý lưu, tìm kiếm, đổi bộ lọc hoặc mở hộp thoại.
4. Xem phần `return` để hiểu giao diện và các sự kiện `onClick`, `onChange`, `onSubmit`.

`useEffect` chạy tác vụ như tải dữ liệu hoặc đăng ký sự kiện. Hàm được trả về bên trong effect dùng để hủy bộ đếm, gỡ sự kiện hoặc bỏ qua kết quả tải cũ.

Khi cập nhật object hoặc array trong state, tạo giá trị mới bằng `{ ...object }`, `[...array]`, `map` hoặc `filter`. Với giá trị phụ thuộc state trước đó, dùng dạng `setState(current => ...)`.

## Dữ liệu và API

Giao diện có Manager, Giảng viên và Học viên/Phụ huynh. Manager `mg01` dùng mật khẩu hiện tại;
Giảng viên thực `gvvn01` dùng mật khẩu riêng được lưu cục bộ, xem [hướng dẫn demo](../backend/DEMO.md).
Tài khoản có vai trò `STUDENT_PARENT` được chuyển đến `/student/trangchu`; dữ liệu chỉ thuộc hồ sơ được phép xem.
Giao diện Student/Parent dùng đúng layout, menu và các trang của nhóm từ `D:\NekoEDU-FE\frontend`,
được nối vào API hiện tại. Trang ba tab từng thêm tạm đã được gỡ khỏi source hoạt động.
Portal trợ giảng chưa hoàn chỉnh trong bản frontend này.

Soạn thông báo và Học phí → Nguy cơ chậm học phí kiểm tra tài khoản nhận trước khi gửi.
Manager chọn đúng học viên, xác nhận cấp tài khoản còn thiếu rồi tải mật khẩu một lần để
chuyển riêng cho người nhận. Không tự tạo tài khoản toàn bộ học viên hoặc suy đoán phụ huynh.
Kênh hỗ trợ là hộp thư trong ứng dụng; Email/Push chưa có dịch vụ gửi.
Thông báo có người nhận thiếu tài khoản bị chặn toàn bộ, không gửi thiếu rồi báo thành công.

Học phí Student/Parent hiển thị tài khoản nhận và QR gốc do trung tâm cung cấp. Chuyển khoản
bắt buộc kèm ảnh JPG/PNG/WebP tối đa 5 MB; tiền mặt không cần ảnh. Gửi yêu cầu chỉ lưu chờ đối soát.
Manager vào **Học phí → Xác nhận thanh toán** (`/hocphi/xac-nhan-thanh-toan`) để xem ảnh và duyệt
hoặc từ chối. Chỉ sau khi duyệt mới ghi khoản thu; ảnh được giữ cùng giao dịch.
Thông tin nhận nằm tại `backend/config/center_payment_account.json`; QR được tải qua API có xác thực.

Học phí Student/Parent hiển thị tài khoản nhận và QR gốc do trung tâm cung cấp. Chuyển khoản
bắt buộc kèm ảnh JPG/PNG/WebP tối đa 5 MB; tiền mặt không cần ảnh. Gửi yêu cầu chỉ lưu chờ đối soát.
Manager vào **Học phí → Xác nhận thanh toán** (`/hocphi/xac-nhan-thanh-toan`) để xem ảnh và duyệt
hoặc từ chối. Chỉ sau khi duyệt mới ghi khoản thu; ảnh được giữ cùng giao dịch.
Thông tin nhận nằm tại `backend/config/center_payment_account.json`; QR được tải qua API có xác thực.

Lịch sử thanh toán có bộ chọn **tháng học phí**. Bản in riêng chỉ lấy giao dịch thuộc hóa đơn
của tháng đã chọn, kể cả trả chậm/trả nhiều lần. Sau khi thu, chỉ in giao dịch vừa ghi nhận.
Không đưa sidebar, tổng các tháng hoặc tên file nhập dữ liệu vào bản in/giao diện khách hàng.

Dữ liệu nghiệp vụ đọc từ SQL qua API; localStorage chỉ giữ phiên đăng nhập. Nguồn hiện tại là
`Nekoedudulieu.xlsx`, chốt 30/09/2026. Manager → Tuyển sinh → **Dự báo vận hành**
(`/tuyensinh/van-hanh`) có lịch sử 13 tháng, dự phóng 10–12/2026, sai số kiểm thử và xuất CSV.
Quy mô học viên đang học không phải tuyển sinh mới; chưa đủ nhãn nghỉ học/tái đăng ký.

Trang Học phí hiển thị quy định **DRAFT, chưa có ngày hiệu lực** từ
`GET /api/v1/tuition-policies/draft`. Cấu hình chưa tự điều chỉnh các hóa đơn thực.
Luồng tính phí cũ còn cần cập nhật trước khi kích hoạt quy định mới. Email ngoài ứng dụng
chưa cấu hình; xem [kết quả kiểm tra hiện tại](../backend/INTEGRATION_STATUS.md).

Backend mặc định `http://127.0.0.1:8000/api/v1`; có thể đặt `VITE_API_BASE_URL` (gồm `/api/v1`). Hướng dẫn đủ 11 menu Manager/8 menu Giảng viên ở `D:\capstone1-NekoEDU\backend\DEMO.md`; chạy cả hệ thống bằng `node D:\capstone1-NekoEDU\backend\scripts\start_demo.mjs`. Hướng dẫn API Giảng viên ở `src/components/Lecturer/huongdan.md`.

Kiểm tra các sửa đổi biên lai/tài khoản/thông báo:

```powershell
node scripts/check_payment_receipt.mjs
node scripts/check_recipient_workflow.mjs
node scripts/check_student_payment_proof.mjs
node scripts/check_grade_customer_views.mjs
node scripts/check_student_payment_proof.mjs
node scripts/check_grade_customer_views.mjs
node scripts/check_real_data_only.mjs
node scripts/check_operational_forecast.mjs
node scripts/check_admissions_render.mjs
node --test src/components/StudentParent/data/xuLyDuLieu.test.js
npm.cmd run build
```

Từ backend, `scripts/check_original_student_ui.py` chỉ đọc dữ liệu của tài khoản Student/Parent
đã có và kiểm tra render các trang gốc; không tạo tài khoản, gửi thông báo hay lưu dữ liệu mẫu.
