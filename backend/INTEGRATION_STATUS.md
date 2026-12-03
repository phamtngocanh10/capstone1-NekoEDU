# Kết quả tích hợp dữ liệu NEKO EDU

## Bản hiện tại — 30/11/2026

Trạng thái: đang sửa theo phản hồi, chưa xác nhận đủ điều kiện bàn giao.

- Nguồn nghiệp vụ: `Nekoedudulieu.xlsx`, người cung cấp xác nhận dữ liệu thực, chốt 30/09/2026.
  387 học viên, 15 lớp, 1.101 hóa đơn, 1.188 giao dịch, 3.561 điểm danh, 1.548 kết quả điểm.
  Schema 0018 (0017 lưu nguồn thực; 0018 thêm ảnh minh chứng); dữ liệu nghiệp vụ mẫu không thuộc nguồn hoạt động.
- Frontend cho Manager, Giảng viên và Học viên/Phụ huynh (`/student`). `mg01` giữ mật khẩu; `gvvn01` đã được mở từ hồ sơ
  thực, giữ 3 lớp. Mật khẩu và bản sao tài khoản nằm trong thư mục riêng được Git bỏ qua.
- Sửa bản in thanh toán theo tháng học phí, in trong tài liệu riêng, chỉ dùng giao dịch và số
  biên lai thật. Bỏ banner tên file nhập/thông tin kỹ thuật khỏi giao diện khách hàng.
- Thêm kiểm tra người nhận và cấp tài khoản được Manager xác nhận, mật khẩu trả một lần;
  không tự cấp hàng loạt 387 học viên. Portal nhận/đọc/phản hồi qua API thật. IN_APP có bản ghi
  giao nhận SENT, nhắc học phí tránh trùng chưa đọc; Email/Push chưa hỗ trợ và bị chặn khi phát hành.
- Đã sửa điều hướng Student/Parent về giao diện nhóm ở `/student/trangchu`: layout, 8 menu,
  các trang chi tiết và hồ sơ từ `D:\NekoEDU-FE\frontend`; giữ tài khoản đã cấp, không tạo lại.
  Trang ba tab thêm tạm đã được lưu riêng và gỡ khỏi source hoạt động.
- Điểm hiển thị kết quả/nhận xét gốc, bỏ chú thích nguồn nhập khỏi trang chủ, bảng điểm, chi tiết
  và PDF; dữ liệu gốc trong SQL giữ nguyên. Bỏ banner dư và ưu đãi 5% không có dữ liệu xác nhận.
- Mô tả khóa học và ghi chú lịch học bỏ đúng chú thích nhập liệu kỹ thuật đã xác định; giữ mô tả,
  nội dung giảng dạy và lý do hủy thực. Bỏ lời dẫn thử nghiệm/khuyến khích dư ở các trang khách hàng.
- Trang chủ và Học phí cùng ưu tiên hóa đơn chưa đóng có hạn cũ nhất, ghi rõ kỳ, học phí gốc,
  khoản giảm trừ đã có, đã đóng và còn phải đóng. Danh sách khóa học ghi rõ học phí chuẩn / 8 buổi.
  Đã đối chiếu HS001: tháng 7–8/2026 mỗi kỳ 1.000.000 − 125.000 = 875.000đ; tháng 9 là 1.000.000đ;
  tổng còn phải đóng 2.750.000đ. Khoản giảm trừ gốc chưa có lý do chi tiết; không tự gán chính sách
  hay sửa hóa đơn. API chỉ bổ sung trường hiển thị `soTienGiamTru` từ số giảm trừ hiện có.
- Chuyển khoản có tài khoản Techcombank và QR nguyên bản trung tâm cung cấp; yêu cầu mới
  bắt buộc ảnh JPG/PNG/WebP tối đa 5 MB. Manager xem ảnh và duyệt tại `/hocphi/xac-nhan-thanh-toan`.
  Chưa duyệt chưa thu tiền; ảnh gốc gắn cùng giao dịch khi duyệt. Ảnh chỉ tải qua API có xác thực.
- Tuyển sinh → Dự báo vận hành: dữ liệu 13 tháng, dự phóng 10–12/2026, bảng số liệu/sai số,
  biểu đồ ghi nhận/dự phóng và xuất CSV. Phương pháp xu hướng đơn giản; chưa chứng minh ML
  vượt baseline. Nghỉ học/tái đăng ký/tuyển sinh mới chưa có mô hình đủ dữ liệu.
- Quy định học phí người dùng xác nhận đã lưu DRAFT, chưa ngày hiệu lực, không tự áp dụng.
  Luồng tính phí thực còn cần cập nhật trước khi kích hoạt; xem `config/tuition_policy.draft.json`.
- Lịch học/lịch dạy tiếp tục theo 30 lịch tuần của 15 lớp, từ 01/10/2026 đến ngày kết thúc từng lớp
  (10/2027–01/2028), thay vì chỉ hiện 360 buổi lịch sử trong Excel. Đã bổ sung 1.820 buổi SCHEDULED,
  dùng chung ID thật cho Manager, giảng viên, học viên và các thao tác điểm danh/hủy. Lịch sử cũ và
  12 bảng nghiệp vụ còn lại giữ nguyên, xác minh sau COPY_ONLY backup + RESTORE VERIFYONLY.
  Không tự đánh dấu đã học, thêm điểm danh, hóa đơn hay thanh toán. Audit log lưu quy tắc/ngày hiệu lực
  và các buổi được sinh để bảo toàn buổi hủy, chỉnh riêng, đã học hoặc đã gắn chu kỳ học phí.
- Demo đồng bộ lịch trước khi sẵn sàng và duy trì bằng worker 30 giây/lần. Sửa lịch cố định cập nhật
  các buổi kế hoạch tương lai chưa chỉnh riêng, giữ ngày hiệu lực của phân công giảng viên.
  API đọc lịch không ghi SQL; nếu chạy server thủ công cần chạy worker như README.
- Sửa lỗi trang học viên báo mất kết nối khi tải quá 15 giây: truy vấn danh mục gom số buổi/sĩ số
  theo lớp một lần, lọc học viên bằng tập mã được liên kết thay cho điều kiện OR tương quan lặp lại.
  StrictMode dùng chung đúng yêu cầu khởi tạo; làm mới thủ công/sau lưu vẫn đọc mới. Timeout và lỗi
  mạng có thông báo riêng, màn hình tải/lỗi dùng giao diện NEKO EDU và khóa thao tác thử lại đang chờ.
  Demo ghi log tiến trình trực tiếp ra tệp để không nghẽn luồng stdout của IDE/công cụ.

Kiểm tra trong đợt bàn giao:

| Kiểm tra | Kết quả |
|---|---|
| Khắc phục tải trang học viên | 95 kiểm thử tích hợp quyền/portal/thanh toán đạt trên DB thử, dữ liệu thật không đổi. Hai script frontend kiểm tra timeout/mạng/hủy/401, giao diện tải/lỗi, StrictMode và làm mới sau lưu đạt; build đạt. API live trả 200 và CORS đúng; 120 health GET liên tiếp đạt khi không đọc stdout server |
| Lịch lặp theo lớp | 150 kiểm thử SQL riêng đạt (6 ca lịch lặp + 144 hợp đồng lịch cũ): qua tháng/năm, giới hạn lớp, không tạo trùng, hủy/đổi giờ/quay lại lịch cũ, ngày hiệu lực giảng viên và không tự điểm danh/thu tiền |
| Lịch live sau bổ sung | Tháng 12/2026: Manager 138 buổi, giảng viên kiểm tra 28; tháng 01/2027: 126 và 24. Học viên có cả hai tháng; 1.820 buổi sinh vẫn là kế hoạch. Chạy đồng bộ lần hai/start demo tạo thêm 0 buổi, 0 xung đột |
| Nội dung khách hàng và thống nhất học phí | 4 unit backend, 4 tích hợp SQL riêng, 7 selector frontend đạt; SSR 6 trang nội dung và 11 trang bằng API live đạt. Trang chủ/Học phí chọn cùng hóa đơn, số tiền khớp SQL, bảng nghiệp vụ thật không đổi; build đạt |
| `scripts/check_actual_data.py --live` | 7 API live 200; nguồn/hash/ngày chốt, dự báo, 1.548 điểm và dữ liệu thực khớp |
| `scripts/check_integration_reads.py` | 36 lượt: 35 trả 200, 1 trả 404 do chưa cấu hình kỳ nhập điểm; 0 lỗi bất thường |
| `scripts/test_ai_actual_preview.py` | 6 kiểm thử đạt; tách quy mô/tuyển sinh, dữ liệu thiếu và nguồn không khớp |
| `scripts/check_tuition_draft.py` | 13 kiểm thử đạt; từ buổi nghỉ thứ 5, sau ưu đãi, khấu trừ/hoàn và không kích hoạt |
| Tài khoản Giảng viên live | Đăng nhập được; 17 kiểm tra quyền đạt, dữ liệu nghiệp vụ không đổi |
| API học phí dự thảo live | Manager 200, Giảng viên 403, chưa đăng nhập 401; 7 bảng tài chính/chính sách không đổi |
| Thông báo, portal, ảnh và tài khoản nhận tiền | 93 kiểm thử tích hợp đạt trong `NekoRecipient_20261130_test`; thêm lượt 17 ca thanh toán đạt sau kiểm tra reset DB test. Bao gồm lưu/đọc ảnh, phân quyền/thu hồi, từ chối ảnh sai, retry, rollback và gắn ảnh gốc vào giao dịch; dữ liệu thật không đổi |
| Nâng schema thật | COPY_ONLY + CHECKSUM + RESTORE VERIFYONLY đạt trước nâng 0017→0018; 13 bảng nghiệp vụ và các yêu cầu thanh toán cũ giữ nguyên; thêm đúng một cột nullable và FK |
| API bản demo sau khởi động lại | Manager 200, Giảng viên 403, chưa đăng nhập 401; 387 hồ sơ hiện có tài khoản nhận; dữ liệu tháng hóa đơn dùng in, kênh IN_APP và hộp đối soát ảnh đúng |
| Frontend | Build đạt; 5 script kiểm tra biên lai/người nhận/nguồn/render đạt; sau khôi phục UI nhóm, 3 kiểm thử selector đạt và 11 trang gốc render được với dữ liệu API của tài khoản hiện có, nghiệp vụ thật không đổi |
| Giao diện chuyển khoản/điểm | Script kiểm tra payload ảnh, cash/transfer, bank/QR, trang điểm/header đạt; 5 kiểm thử làm sạch nhận xét backend đạt; QR live trùng SHA256 ảnh trung tâm cung cấp |

Chưa hoàn tất kiểm tra trực quan toàn bộ trình duyệt: công cụ dừng do không xác định được URL
hiện tại. Các kiểm tra API và render không thay thế toàn bộ thao tác tạo/sửa bằng giao diện.
Email/Push chưa hỗ trợ; kỳ nhập điểm mới chưa thiết lập; portal trợ giảng chưa hoàn chỉnh.
Kịch bản và lệnh chạy hiện tại: [DEMO.md](DEMO.md).

## Bằng chứng lịch sử — không dùng làm trạng thái bản hiện tại

Các số liệu, tài khoản mẫu, đường dẫn frontend và số kiểm thử trong phần dưới thuộc các lần
tích hợp trước khi thay dữ liệu thực. Những số như 952 PASS hoặc schema 0015 không phải kết quả
chạy lại toàn bộ trong đợt bàn giao 30/11. Giữ phần này để truy vết quá trình phát triển.

Cập nhật 19/11/2026: đã nối FE Học viên/Phụ huynh với JWT/SQL, thêm hộp tiếp nhận và duyệt của Manager,
CRUD mẫu thông báo và chương trình lớp. Schema hiện tại **0015 / 75 bảng**; dữ liệu demo bổ sung có nhãn riêng,
không ghi đè 488 hóa đơn cũ hoặc tạo khoản thu giả. Chi tiết API, kiểm thử và sao lưu:
[STUDENT_PORTAL_INTEGRATION.md](docs/STUDENT_PORTAL_INTEGRATION.md).

Cập nhật 19/11/2026: đã nối FE Học viên/Phụ huynh với JWT/SQL, thêm hộp tiếp nhận và duyệt của Manager,
CRUD mẫu thông báo và chương trình lớp. Schema hiện tại **0015 / 75 bảng**; dữ liệu demo bổ sung có nhãn riêng,
không ghi đè 488 hóa đơn cũ hoặc tạo khoản thu giả. Chi tiết API, kiểm thử và sao lưu:
[STUDENT_PORTAL_INTEGRATION.md](docs/STUDENT_PORTAL_INTEGRATION.md).

Cập nhật 15/11/2026: tích hợp Trợ giảng tại `D:\NekoEDU-FE\frontend`, API assistant, bản nháp SQL
và migration 0013 đã hoàn tất; 81 case đạt khi gộp kết quả cuối từng case, frontend build đạt.
Database demo đã sao lưu/xác minh và nâng lên 0013, giữ số bản ghi cũ và sáu tổng tiền.
Chi tiết và bằng chứng: [ASSISTANT_INTEGRATION.md](docs/ASSISTANT_INTEGRATION.md).

Ngày 08/11/2026. Giữ CSS/bố cục/menu FE, sửa logic dữ liệu và API. Không reset NEKO_EDU; dùng schema0012 hiện có, không có migration mới trong đợt tích hợp API này.

Đã kiểm tra **23 nhóm chức năng**: **22 nhóm nối/sửa**, **1 nhóm quy tắc học phí cũ giữ nguyên**. Các nhóm dưới đây có bằng chứng API/SQL; không đồng nghĩa đã bấm thủ công mọi nút trên trình duyệt.

Kết quả cuối theo từng case (gộp các lượt, ca chạy lại thay kết quả cũ): **952 PASS, 0 FAIL, 0 SKIP**. Riêng luồng tích hợp mới: **83 case / 61 hàm kiểm thử**.

Các lượt chạy được ghi bên dưới. Một bài test đứng đúng ranh giới hai ngày được chuyển sang mốc ba ngày; một bài test quyền sửa kỳ vọng thành403 đúng quy tắc chưa được phân công. Không sửa quy tắc production để làm các kỳ vọng sai này qua.

| Module | Chức năng | Lỗi phát hiện | Cách sửa | Kết quả |
|---|---|---|---|---|
| Xác thực | Đăng nhập/đăng xuất/đổi mật khẩu | FE từng có nhánh demo và hash local | JWT, thu hồi token và hash BE | PASS API/SQL |
| Hồ sơ | Sửa thông tin/ảnh | Chỉ đổi state | Lưu users + binary stored_files, đọc lại phiên mới | PASS API/SQL |
| Khôi phục | Đặt lại bằng liên kết | Chỉ báo mật khẩu hợp lệ | Link có hạn/dùng một lần, SQL auth_version; SMTP thiếu báo 503 | PASS API/SQL |
| Học viên | Thêm/sửa/ngừng học | Liên kết lớp và tài khoản còn mock | Giữ API tạo cũ; adapter transaction, xóa mềm, refetch | PASS API/SQL |
| Phụ huynh | Liên kết gia đình/tài khoản | Thiếu giao dịch liên kết | Đối chiếu điện thoại; rollback toàn bộ, audit phụ huynh chung | PASS API/SQL |
| Ghi danh | Xếp lớp/chưa xếp lớp | Lớp mẫu không khớp SQL | Khóa/cấp thật, giới hạn chỗ/ngày; hồ sơ chưa có lớp vẫn lưu | PASS API/SQL |
| Khóa/lớp | Đọc/tạo/sửa/ngừng lớp trống | Store mẫu | Catalog SQL, lịch36buổi, kiểm tra trùng/capacity, bảo vệ lớp có lịch sử | PASS API/SQL |
| Giảng viên | Hồ sơ/phân công/thay thế/ngừng | Chỉ state hoặc toast | Users/staff/classes/sessions cùng transaction | PASS API/SQL |
| Tài khoản | Tạo/sửa/khóa/mở/ngừng | Mock, hạn khóa chưa áp dụng | SQL, hash, metadata khóa; hết hạn giữ token cũ vô hiệu | PASS API/SQL |
| Phân quyền | Lưu/khôi phục ma trận | Toast, chưa thực thi | 36 ô SQL; DENY ở middleware, không vượt vai trò/phạm vi | PASS API/SQL |
| Lịch | Đọc/hủy/thông báo/học bù chờ xếp | Lịch trình duyệt | SQL session; hủy và thông báo atomic, bảo toàn tính học phí | PASS API/SQL |
| Điểm danh | Đọc/lưu/sửa | localStorage | SQL attendance/history, phạm vi lớp, yêu cầu tính lại học phí | PASS API/SQL |
| Điểm | Nháp/xác nhận/công bố/mở lại | Mock hoặc localStorage | 4 kỹ năng + điểm tổng hợp, version và transaction | PASS API/SQL |
| Kỳ điểm | Thiết lập/nhắc/hẹn công bố | Thiết lập mẫu | Grading periods, deadline, worker, giữ offset +07 | PASS API/SQL |
| Nhập dữ liệu | Nhập học viên/điểm từ file | Chưa ghi SQL đầy đủ | XLSX/CSV preview/validation và rollback cả lô | PASS API/SQL |
| Tài liệu | Upload/đổi tên/chia sẻ/tải/gỡ | IndexedDB và metadata giả | Binary SQL + scope + lịch sử + xóa mềm | PASS API/SQL |
| Nhận xét | Lưu/đọc lại | Local state | Student comments, học viên đúng lớp | PASS API/SQL |
| Trợ giảng | Phân công/cấp/thu hồi/nộp/duyệt/trả | Workflow trình duyệt | Assignment/request/grant/submission SQL và trigger bảo vệ | PASS API/SQL |
| Học phí | 8 buổi/giảm10%/vắng/hủy/điều chỉnh | BE đã có nghiệp vụ | Giữ quy tắc; không tạo chính sách hay thu giả khi chưa cấu hình | PASS API/SQL |
| Thanh toán | Thu/biên lai/lịch sử/minh chứng | State mẫu | SQL transaction, khóa hóa đơn, chống vượt nợ và retry trùng | PASS API/SQL |
| Thu chi/lương | Thu/chi/chứng từ/chốt lương | State trang | Ledger idempotent, giờ hoàn thành; bảo toàn lương SESSION cũ | PASS API/SQL |
| Thông báo | Tự lưu/nháp/hẹn/gửi/tệp/đọc/phản hồi/nhắc | Store mẫu, autosave chỉ là chữ | SQL, PATCH draft, worker nội bộ; external delivery PENDING | PASS API/SQL |
| Tổng quan/tuyển sinh | Đọc chỉ số/cảnh báo/duyệt đề xuất | Số liệu/AI mẫu | Aggregate SQL và lưu review; dự báo rỗng khi chưa có mô hình | PASS API/SQL |

## Bằng chứng chạy

| Artifact JUnit | Số case | PASS | FAIL |
|---|---:|---:|---:|
| .local-backups/full-integration-results.xml | 948 | 947 | 1 |
| .local-backups/profile-recovery-results.xml | 26 | 26 | 0 |
| .local-backups/operations-final-results.xml | 42 | 42 | 0 |
| .local-backups/lecturer-final-results.xml | 12 | 12 | 0 |
| .local-backups/permission-final-results.xml | 21 | 20 | 1 |
| .local-backups/permission-recheck-results.xml | 2 | 2 | 0 |

Build cuối: `npm.cmd run build` thành công; Python compile, Node syntax và 10 test offline bảo vệ ODBC thành công. Các file CSS, menu, router path và Vite config của FE giữ nguyên (router chỉ bổ sung yêu cầu token).

Kiểm tra dữ liệu thật chỉ đọc: 36 request, 35 trả200; 1 trả404 đúng trạng thái Manager chưa tạo kỳ nhập điểm. Script chặn câu SQL ghi: `.local-backups/integration-read-results.json`.

Mốc NEKO_EDU: 173 học viên,15 lớp,185 tài khoản,488 hóa đơn,427 thanh toán. Sáu tổng tiền giữ nguyên: gốc488.000.000; phải thu478.000.000; đã thu417.800.000; payments417.800.000; ledger727.286.000; payroll152.380.000. Kiểm thử chỉ dọn ba database *_test được tạo trước đó, không tạo database mới trong đợt này.

Các bài test xác minh bằng truy vấn SQL trực tiếp và phiên/client mới; một số case dispose connection pool trước khi đọc lại. Chưa có kiểm thử thao tác thủ công đủ mọi màn hoặc khởi động lại cả FE+BE bằng trình duyệt: browser automation host không khả dụng. Không đánh dấu phần đó PASS.

## Giới hạn còn lại

- Email/push ra ngoài chưa có transport: lưu PENDING. In-app và worker hẹn giờ đã kiểm thử SQL.
- Email khôi phục chưa có SMTP thật: báo503; đường reset token đã kiểm thử SQL với transport giả lập, không gửi email ra ngoài.
- Chưa có mô hình/kết quả AI thật trong database: trả danh sách rỗng, không làm giả dự báo.
- Database chưa có chính sách học phí mới; có thể cấu hình qua API cũ. FE gốc chưa có form tạo chính sách/hóa đơn: không thêm UI; hồ sơ vẫn lưu, thu trên hóa đơn thật có sẵn.
- Hai nút điều hướng gốc Quản lý mẫu/Xem tất cả đơn từ chưa có editor/màn hình nguồn. Không tự thêm UI thay cho thiết kế nhóm.

## API và bảng

Các router auth/management/lecturer/workflows/operations đăng ký **104 hợp đồng method/path** (gồm auth cũ được giữ). Danh sách cụ thể:

- `DELETE /api/v1/lecturer/documents/<int:did>`
- `DELETE /api/v1/manager/accounts/<int:user_id>`
- `DELETE /api/v1/manager/catalog/courses/<int:item_id>`
- `DELETE /api/v1/manager/classes/<int:class_id>`
- `DELETE /api/v1/manager/rooms/<int:item_id>`
- `DELETE /api/v1/manager/students/<int:student_id>`
- `GET /api/v1/auth/avatar`
- `GET /api/v1/auth/me`
- `GET /api/v1/lecturer/assistant-candidates`
- `GET /api/v1/lecturer/assistants`
- `GET /api/v1/lecturer/assistants/<int:sid>/submission`
- `GET /api/v1/lecturer/classes`
- `GET /api/v1/lecturer/classes/<int:cid>/comments`
- `GET /api/v1/lecturer/classes/<int:cid>/grades`
- `GET /api/v1/lecturer/classes/<int:cid>/grading-window`
- `GET /api/v1/lecturer/classes/<int:cid>/students`
- `GET /api/v1/lecturer/documents`
- `GET /api/v1/lecturer/documents/<int:did>/download`
- `GET /api/v1/lecturer/sessions`
- `GET /api/v1/lecturer/sessions/<int:sid>`
- `GET /api/v1/lecturer/sessions/<int:sid>/attendance`
- `GET /api/v1/manager/accounts`
- `GET /api/v1/manager/admissions/dropout`
- `GET /api/v1/manager/admissions/forecast/<string:scope>`
- `GET /api/v1/manager/admissions/proposals`
- `GET /api/v1/manager/admissions/retention`
- `GET /api/v1/manager/announcements`
- `GET /api/v1/manager/announcements/<int:announcement_id>`
- `GET /api/v1/manager/announcements/options`
- `GET /api/v1/manager/catalog`
- `GET /api/v1/manager/classes`
- `GET /api/v1/manager/classes/<int:class_id>`
- `GET /api/v1/manager/courses`
- `GET /api/v1/manager/dashboard`
- `GET /api/v1/manager/grades/classes/<int:cid>`
- `GET /api/v1/manager/grades/windows`
- `GET /api/v1/manager/lecturers`
- `GET /api/v1/manager/lecturers/<int:staff_id>`
- `GET /api/v1/manager/ledger`
- `GET /api/v1/manager/operations/files/<int:file_id>`
- `GET /api/v1/manager/roles/<string:role>/permissions`
- `GET /api/v1/manager/rooms`
- `GET /api/v1/manager/schedule`
- `GET /api/v1/manager/schedule/slot`
- `GET /api/v1/manager/students`
- `GET /api/v1/manager/students/<string:identifier>`
- `GET /api/v1/manager/students/<string:student_id>/payments`
- `GET /api/v1/manager/tuition`
- `GET /api/v1/manager/tuition/risks`
- `GET /api/v1/notifications`
- `PATCH /api/v1/auth/password`
- `PATCH /api/v1/manager/announcements/<int:announcement_id>`
- `PATCH /api/v1/manager/students/<int:student_id>`
- `POST /api/v1/auth/avatar`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `POST /api/v1/auth/recovery`
- `POST /api/v1/auth/reset-password`
- `POST /api/v1/lecturer/assistants/<int:sid>/review`
- `POST /api/v1/lecturer/classes/<int:cid>/assistants/<int:sid>/requests`
- `POST /api/v1/lecturer/classes/<int:cid>/assistants/<int:sid>/submissions`
- `POST /api/v1/lecturer/comments`
- `POST /api/v1/lecturer/documents`
- `POST /api/v1/manager/accounts`
- `POST /api/v1/manager/accounts/<int:user_id>/lock`
- `POST /api/v1/manager/accounts/<int:user_id>/unlock`
- `POST /api/v1/manager/ai-alerts/<int:alert_id>/review`
- `POST /api/v1/manager/announcements`
- `POST /api/v1/manager/announcements/<int:announcement_id>/preview`
- `POST /api/v1/manager/announcements/<int:announcement_id>/remind`
- `POST /api/v1/manager/announcements/<int:announcement_id>/replies`
- `POST /api/v1/manager/announcements/<int:announcement_id>/send`
- `POST /api/v1/manager/catalog/courses`
- `POST /api/v1/manager/classes`
- `POST /api/v1/manager/classes/<int:class_id>/enrollments`
- `POST /api/v1/manager/grades/classes/<int:cid>/reopen`
- `POST /api/v1/manager/grades/import`
- `POST /api/v1/manager/grades/import/confirm`
- `POST /api/v1/manager/grades/remind`
- `POST /api/v1/manager/lecturers`
- `POST /api/v1/manager/lecturers/<int:staff_id>/assignments`
- `POST /api/v1/manager/lecturers/<int:staff_id>/stop`
- `POST /api/v1/manager/ledger`
- `POST /api/v1/manager/lessons/<int:sid>/cancel`
- `POST /api/v1/manager/payments`
- `POST /api/v1/manager/payroll/<string:month>/close`
- `POST /api/v1/manager/rooms`
- `POST /api/v1/manager/students`
- `POST /api/v1/manager/students/import`
- `POST /api/v1/manager/tuition/risks/<int:alert_id>/remind`
- `POST /api/v1/notifications/read-all`
- `PUT /api/v1/auth/profile`
- `PUT /api/v1/lecturer/assistants`
- `PUT /api/v1/lecturer/classes/<int:cid>/grades`
- `PUT /api/v1/lecturer/documents/<int:did>`
- `PUT /api/v1/lecturer/sessions/<int:sid>/attendance`
- `PUT /api/v1/manager/accounts/<int:user_id>`
- `PUT /api/v1/manager/catalog/courses/<int:item_id>`
- `PUT /api/v1/manager/classes/<int:class_id>`
- `PUT /api/v1/manager/grades/classes/<int:cid>`
- `PUT /api/v1/manager/grades/windows/<group>`
- `PUT /api/v1/manager/lecturers/<int:staff_id>`
- `PUT /api/v1/manager/roles/<string:role>/permissions`
- `PUT /api/v1/manager/rooms/<int:item_id>`

Không thêm bảng/cột trong đợt nối API. Dùng users/staff_profiles/guardians/students, courses/classes/enrollments/schedules/sessions, attendance/history, tuition/payout/ledger/payroll, các bảng workflow điểm/trợ giảng, stored_files/documents/comments, announcements/notifications/delivery, role_permissions và AI outputs đã có ở0012.

## Chạy và đối chiếu SSMS

Xem [DEMO.md](DEMO.md) hoặc RUN_DEMO.md ở thư mục dự án: có lệnh BE/FE/worker, tài khoản SQL, thứ tự đủ menu Manager/Giảng viên và câu SELECT SSMS cho từng nhóm. Lệnh chung: `node .\scripts\start_demo.mjs`.

Chạy lại test chỉ trên database test đã xác minh: ` .\.venv\Scripts\python.exe scripts\prepare_database.py test --reuse-database NEKO_EDU_20261108_062203_dcd41c54fb16_test -- -q`. Fixture xóa dữ liệu thử trong database đó; không dùng NEKO_EDU.
