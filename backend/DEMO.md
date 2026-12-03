# Chạy demo NEKO EDU với dữ liệu SQL

Bản đang được chỉnh sửa và kiểm tra theo phản hồi ngày 01/12/2026; chưa xác nhận bàn giao.

Website báo cáo dùng frontend `../frontend` trong cùng dự án. Dữ liệu nghiệp vụ chỉ từ
`Nekoedudulieu.xlsx`, chốt **30/09/2026**. Bộ mẫu cũ được chuyển vào sao lưu.
Hai biểu đồ hoàn thành khóa/nghỉ học chưa có đủ dữ liệu để tính và có hướng dẫn bổ sung.
Manager `mg01` giữ thông tin đăng nhập hiện có. Đã kiểm tra 8 GV và 8 TA đều đang hoạt động;
giữ nguyên mật khẩu hiện tại. 5 GV Việt Nam và 8 TA có đúng các lớp đã được phân công.
Giao diện có Manager, Giảng viên, Trợ giảng và portal Học viên/Phụ huynh tại `/student/trangchu`.
Portal dùng lại layout/menu/các trang nhóm đã làm trong `D:\NekoEDU-FE\frontend`, cùng tài khoản
STUDENT_PARENT do Manager cấp. Đã thay trang ba tab từng nối nhầm ở lần sửa trước.
Hồ sơ nhập từ dữ liệu thực chưa đồng nghĩa đã có tài khoản đăng nhập. Manager cấp tài khoản
cho đúng người nhận bằng thao tác xác nhận trong màn hình gửi; chưa cấp hàng loạt tự động.
Portal trợ giảng dùng lại giao diện của nhóm tại `/assistant/tongquan`, gồm lớp, lịch hỗ trợ,
điểm danh, nhập điểm theo quyền được mở, thông báo, hồ sơ và bảng công cá nhân.

Giữ bố cục, CSS và menu của FE nhóm. Các form hiện có dùng API thật; dữ liệu nghiệp vụ không lưu trong localStorage/IndexedDB.

## Khởi động

Mở Terminal PowerShell trong VS Code:

~~~powershell
cd D:\capstone1-NekoEDU\backend
node .\scripts\start_demo.mjs
~~~

Lệnh chạy BE, FE, bộ xử lý hẹn giờ 30 giây/lần rồi tự mở **http://127.0.0.1:5173**. Giữ terminal mở; Ctrl+C dừng các tiến trình do lần chạy đó tạo. Nếu báo Backend mã cũ, Ctrl+C terminal BE cũ rồi chạy lại.

Khởi động chỉ kiểm tra phiên bản CSDL, không tự chạy migration. Bản hiện tại cần schema `0021`.
Nếu cài mã mới lên CSDL `0018`–`0020`, cập nhật **một lần** trước khi chạy demo:

```powershell
.\.venv\Scripts\python.exe .\scripts\apply_staff_timesheet_migration.py --apply
```

Công cụ xác minh đúng database/instance, tạo SQL COPY_ONLY backup và RESTORE VERIFYONLY,
rồi đối chiếu dữ liệu thật sau migration. Không chạy seed/reset để sửa lỗi thiếu bảng.

Nhật ký Backend/Frontend/worker lưu trực tiếp tại `.local-backups/demo-logs/`; terminal in đường dẫn
đúng của mỗi tiến trình. Cách này tránh server chờ ghi log khi chạy qua terminal IDE hoặc công cụ tự động.

Lịch định kỳ được đồng bộ ngay khi mở demo, tiếp tục sang tháng/năm sau đến ngày kết thúc từng lớp.
Lịch học viên và giảng viên dùng chung các buổi này. Đổi lịch cố định có hiệu lực với các buổi kế hoạch
chưa chỉnh riêng; buổi hủy, buổi đã điểm danh và lịch sử đã ghi nhận được giữ nguyên. Các buổi bổ sung
không tự chuyển thành đã học hoặc tạo khoản thu. Khi chạy từng server thủ công cần giữ worker
`flask --app run process-pending-work --watch` hoạt động.

Có thể dùng **Run and Debug → NekoEDU: Demo BE + FE va mo web → F5**. Khi mở thư mục Backend, **Ctrl+Shift+B → NekoEDU: Chay demo BE + FE (Backend)**. Không bấm Run Code trên DEMO.md/data.js.

Lỗi SDK/devices/compiler path trong ảnh thuộc extension **Garmin Monkey C**. Extensions → Garmin Monkey C → Disable (Workspace), hoặc chạy lệnh Terminal trên. Flask/React không cần Garmin SDK.

SQL Server SQLEXPRESS phải đang chạy; dùng database **NEKO_EDU** hiện có. Không chạy seed/reset khi mở lại demo.

## Đăng nhập

| Vai trò | Username SQL | Thông tin đăng nhập |
|---|---|---|
| Manager | mg01 | Giữ mật khẩu hiện tại của người bàn giao |
| Giảng viên | gvvn01 | Mật khẩu riêng trong tệp cục bộ bên dưới |

Tệp riêng: `.local-backups/handoff-20261130/lecturer-188-20261130T102126300004Z/lecturer_credentials.json`.
Tệp này và bản sao tài khoản không đưa vào Git hoặc ZIP mã nguồn. Nhập CAPTCHA đang hiện
rồi đăng nhập. Nếu chữ nhỏ, Ctrl+0 đưa zoom về 100%.

Swagger: **http://127.0.0.1:8000/docs**. POST /api/v1/auth/login rồi đưa access_token vào Authorize khi demo API.

## Bảng công, lương và giáo viên nước ngoài

Manager → **Thu chi → Bảng công & đối soát lương**: chọn tháng, chọn nhân sự, duyệt công từng buổi.
Giờ theo lịch không tự trở thành giờ được trả lương. Ghi nhận nghỉ, đi trễ, dạy thay và điều chỉnh
phải có lý do phù hợp. Duyệt lương khóa số tiền; ghi nhận đã thanh toán mới tạo khoản chi một lần.
Có thể xuất CSV bảng công và bảng lương. GV/TA xem riêng bảng công của mình, không tự duyệt.

Chính sách được trung tâm xác nhận áp dụng từ đầu, cả khi chọn tháng cũ:

- GV Việt Nam: 6.000.000đ/tháng cho định mức 4 lớp; lớp vượt định mức tính 90.000đ/giờ thực tế
  được duyệt. Manager chọn rõ các lớp vượt định mức nếu có. Không tự thêm quy định trừ lương do nghỉ.
- TA: 40.000đ/giờ thực tế được xác nhận.
- GV nước ngoài: 400.000đ/giờ thực tế được xác nhận.

Dữ liệu hiện chưa có bảng lương cũ đã lưu hoặc giao dịch trả lương liên kết để ghi đè. Các tháng cũ
hiển thị theo công thức trên; bảng công chưa đối soát vẫn cần Manager xác nhận trước khi duyệt lương.

Manager → **Lịch & phân công → Phân công giáo viên nước ngoài**: đã có phương án dự thảo
15 lớp, chia đều 5 lớp/GV (150 phút/tuần). Kiểm tra khung 30 phút và ngày hiệu lực rồi xác nhận áp dụng.
Mỗi khung nằm trong buổi học 90 phút hiện có; không tăng học phí hay giảm thời gian tính công của GV Việt Nam/TA.
Phương án dự thảo chưa tạo quyền xem lớp hoặc công cho GV nước ngoài. Khi kích hoạt, GV nhận đúng
lớp và lịch 30 phút; thay đổi sau đó dùng phương án mới với ngày hiệu lực, giữ nguyên lịch sử.

## Kiểm tra biên lai và gửi/nhận thông báo

1. Học phí → Lịch sử thanh toán → chọn **Tháng học phí** → **In tháng đã chọn**.
   Có thể in riêng một hóa đơn. Các lần trả chậm/trả nhiều lần vẫn theo kỳ của hóa đơn.
   Khoản chờ đối soát được ghi rõ; chỉ dùng số biên lai đã phát hành.
2. Thông báo → Soạn → chọn lớp hoặc nhập mã học viên. Mục Người nhận cho biết bao nhiêu
   học viên đã có tài khoản. Chọn **Cấp tài khoản**, kiểm tra danh sách, xác nhận rồi tải mật khẩu
   một lần để chuyển riêng. Thao tác cấp tài khoản chưa gửi thông báo.
3. Chọn **Gửi ngay** để gửi vào hộp thư trong ứng dụng, hoặc hẹn thời điểm trong tương lai.
   Nếu thiếu tài khoản hoạt động của bất kỳ học viên nào trong danh sách, chưa gửi cho ai.
4. Đăng nhập bằng tài khoản người nhận → `/student/trangchu` → Thông báo → mở, đánh dấu đã đọc,
   gửi phản hồi. Manager mở chi tiết để xem tỷ lệ đọc và phản hồi.
5. Học phí → Nguy cơ chậm học phí → kiểm tra tài khoản → **Nhắc trong ứng dụng**.
   Thông báo giống nhau còn chưa đọc được giữ nguyên để tránh gửi trùng.
6. Học viên/Phụ huynh → Học phí → Thanh toán → Chuyển khoản: xem ngân hàng, chủ tài khoản,
   số tài khoản và QR do trung tâm cung cấp; tải ảnh giao dịch JPG/PNG/WebP tối đa 5 MB rồi gửi.
   Tiền mặt không cần ảnh. Yêu cầu mới chỉ ở trạng thái chờ đối soát, chưa thay đổi công nợ.
7. Manager → Học phí → **Xác nhận thanh toán** (`/hocphi/xac-nhan-thanh-toan`): xem/tải ảnh,
   kiểm tra tiền nhận rồi xác nhận hoặc từ chối. Khi duyệt, khoản thu, biên lai và ảnh gốc được
   ghi cùng giao dịch; duyệt lại không thu trùng.

Không gửi thông báo thử tới người nhận thật chỉ để kiểm tra. Các kiểm thử tự động dùng
database riêng `NekoRecipient_20261130_test`, có xác minh tên database và các bảng nghiệp vụ
thật trước/sau:

```powershell
.\.venv\Scripts\python.exe scripts\run_recipient_workflow_tests.py
.\.venv\Scripts\python.exe scripts\check_recipient_reads.py
```

Email, SMS và Push chưa có kênh gửi; không trình bày là đã gửi ngoài ứng dụng.
Tên file nhập và thông tin truy vết kỹ thuật giữ trong dữ liệu quản trị/tài liệu, không đặt
banner trên các trang khách hàng.

## Kịch bản báo cáo 5–10 phút với dữ liệu thực

1. Manager mở Tổng quan: trình bày nguồn `Nekoedudulieu.xlsx`, chốt 30/09/2026.
2. Học viên và Khóa học: xem 387 học viên/15 lớp; mở hồ sơ và danh sách lớp hiện có.
3. Điểm số: xem kết quả nhập từ nguồn, giữ nguyên thang điểm; không sửa điểm lịch sử để demo.
4. Học phí: xem hóa đơn, lịch sử nhận tiền và phân biệt khoản chờ đối soát với số còn nợ.
5. Tuyển sinh → **Dự báo vận hành**, hoặc `/tuyensinh/van-hanh`: xem 13 tháng ghi nhận,
   dự phóng 10–12/2026, đổi chỉ số biểu đồ, xem bảng sai số và xuất CSV.
6. Giải thích: đây là ngoại suy xu hướng; chưa chứng minh ML vượt baseline. Quy mô đang học
   không phải tuyển sinh mới. Nghỉ học/tái đăng ký thiếu nhãn nên chưa có mô hình hoàn chỉnh.
7. Học phí → mở phần **Quy định học phí đang chờ ngày hiệu lực**: quy định đã xác nhận được lưu
   dạng dự thảo, chưa tự áp dụng vào hóa đơn thực.
8. Đăng nhập `gvvn01`: xem 3 lớp, học viên và lịch được phân công. Các chức năng Manager và lớp
   ngoài phạm vi bị chặn. Kỳ nhập điểm mới chưa thiết lập; không trình bày như đã mở nhập điểm.

Các thao tác thêm/sửa trong bảng chức năng phía dưới là khả năng nghiệp vụ. Kịch bản báo cáo
trên chỉ đọc dữ liệu hiện có, không cần thêm học viên, hóa đơn hoặc thanh toán mẫu.

## Quy định học phí đã xác nhận, chưa có ngày hiệu lực

Nguồn cấu hình: `config/tuition_policy.draft.json`; API chỉ đọc dành cho Manager:
`GET /api/v1/tuition-policies/draft`.

- Chu kỳ 8 buổi theo lịch lớp; 2 buổi/tuần, 90 phút/buổi, 1.000.000đ/học viên/chu kỳ.
- Anh/chị/em ruột đủ điều kiện cùng theo học giảm 10%; chấm dứt ưu đãi từ chu kỳ tiếp theo
  khi một học viên nghỉ hẳn.
- Bốn buổi nghỉ đầu không giảm phí. Từ buổi thứ 5, mỗi buổi giảm 1/8 học phí sau ưu đãi,
  cho cả nghỉ có phép/không phép. Chưa thanh toán: điều chỉnh kỳ hiện tại; đã thanh toán:
  khấu trừ kỳ tiếp theo. Nghỉ học hẳn không hoàn phí.
- Trung tâm hủy buổi: không tính là học viên nghỉ; giảm theo 1/8 học phí sau ưu đãi.
  Chưa thanh toán: điều chỉnh hiện tại; đã thanh toán: Manager chọn hoàn hoặc khấu trừ kỳ sau.
  Buổi hủy và lịch sử vẫn được giữ.

Trạng thái **DRAFT**, `effective_from: null`, `automatic_application: false`.
Đây là đặc tả dự thảo đã lưu; luồng tính phí cũ còn cần cập nhật cách tính từ buổi nghỉ thứ 5,
đơn giá sau ưu đãi và lựa chọn hoàn/khấu trừ khi đã thanh toán. Cần hoàn tất các phần này
và xác nhận ngày hiệu lực trước khi kích hoạt. Chưa điều chỉnh hóa đơn/giao dịch đã nhập.

## Kiểm tra và đóng gói bàn giao

Từ thư mục backend:

~~~powershell
.\.venv\Scripts\python.exe -B .\scripts\check_actual_data.py --live
.\.venv\Scripts\python.exe -B .\scripts\check_integration_reads.py
.\.venv\Scripts\python.exe -B .\scripts\test_ai_actual_preview.py
.\.venv\Scripts\python.exe -B .\scripts\check_tuition_draft.py
~~~

Từ thư mục frontend:

~~~powershell
node .\scripts\check_operational_forecast.mjs
node .\scripts\check_real_data_only.mjs
npm.cmd run build
~~~

Đóng gói cục bộ từ backend, bao gồm bản sao lưu SQL COPY_ONLY được VERIFYONLY và file gốc:

~~~powershell
.\.venv\Scripts\python.exe -B .\scripts\package_handoff.py --with-database-backup --workbook C:\Users\ACER\Downloads\Nekoedudulieu.xlsx
~~~

Kết quả trong `.local-backups/handoff-20261130/release-.../`: ZIP mã nguồn kèm dữ liệu AI thực,
báo cáo Excel, bản sao SQL và manifest checksum. `.env` và mật khẩu riêng không có trong ZIP.
Khi chuyển máy cần tạo `.env` từ `.env.example`, cấu hình SQL và cài thư viện trước khi chạy.

## Demo Manager theo thứ tự

| Menu | Thao tác |
|---|---|
| Tổng quan | Xem số liệu, lịch, công nợ, đơn từ đọc SQL |
| Giảng viên | Thêm, sửa, F5; phân công khi có lớp; ngừng dạy cần người thay thế cho lớp hoạt động |
| Khóa học & Lớp học | Tạo lớp với khóa/cấp học, giảng viên, phòng, lịch rảnh và ngày hiện tại; lớp mới có 36 buổi theo thiết kế gốc |
| Học viên | Thêm hồ sơ, phụ huynh, khóa/cấp học thật; có thể chưa xếp lớp. Lớp được chọn phải còn chỗ/còn thời hạn. Sửa, nhập XLSX/CSV, xuất danh sách và ngừng học qua nguồn SQL; lịch sử được giữ |
| Lịch | Chọn ngày có buổi thật, mở chi tiết; hủy có lý do và tùy chọn thông báo. Học bù tạo việc chờ xếp lịch, chưa sinh ngày thay thế chưa được chọn |
| Điểm số | Thiết lập kỳ/thời gian cho khóa trước; nhập bốn kỹ năng, lưu nháp, công bố/mở lại, nhập Excel. Điểm 0–9, bước 0,5 |
| Học phí | Chọn học viên/hóa đơn còn nợ, thu tiền, lưu minh chứng, kiểm tra biên lai, F5. Không thu vượt nợ; gửi lặp cùng yêu cầu không tạo thanh toán trùng |
| Thu chi | Thêm khoản thu/chi, minh chứng; chốt lương từ giờ giảng đã hoàn thành. Thiếu mức lương theo giờ thì báo lỗi, không tự đoán. Lương lịch sử theo buổi giữ nguyên |
| Thông báo | Soạn, tự lưu/lưu nháp, chọn người nhận, đính kèm, xem trước, gửi ngay/hẹn giờ. Trạng thái đọc, phản hồi và nhắc lại lưu SQL |
| Tuyển sinh | Xem tổng hợp/cảnh báo SQL; chấp nhận/bỏ qua đề xuất lưu trạng thái. Dự báo trống nếu chưa có kết quả mô hình |
| Phân quyền & Cài đặt | Thêm/sửa tài khoản, khóa có hạn/mở khóa/ngừng đăng nhập; lưu quyền. Backend áp dụng DENY, vẫn giữ kiểm tra vai trò và phạm vi lớp |

Lưu ý: các lớp cũ thuộc 7–10/2026. Demo ghi danh mới nên tạo lớp có thời gian phù hợp. Hồ sơ chưa xếp lớp vẫn lưu được. Số điện thoại định danh hồ sơ phụ huynh dùng chung; sửa phụ huynh chung ảnh hưởng các con liên kết và có audit.

Menu ảnh đại diện: hồ sơ, ảnh và mật khẩu lưu SQL. Đổi mật khẩu thành công phải đăng nhập lại; token cũ bị vô hiệu hóa.

## Demo Giảng viên

Đăng nhập `gvvn01` hoặc giảng viên thực đã được Manager phân công và cấp đăng nhập.

| Menu | Thao tác |
|---|---|
| Tổng quan | Xem lớp, buổi và công việc thật |
| Lịch giảng dạy | Chọn khoảng có buổi học, mở buổi, xuất lịch |
| Lớp học của tôi | Mở lớp, tìm/xuất danh sách từ class_enrollments |
| Điểm danh | Chọn buổi đã bắt đầu/chưa hủy; có mặt/vắng/đi trễ, ghi chú, Lưu và F5 |
| Bảng điểm | Chọn lớp/kỳ đã mở; nhập, lưu nháp, xác nhận. Ngoài cửa sổ nhập thì báo lý do |
| Tài liệu | Tải tệp thật, chia sẻ lớp, đổi tên, tải lại, gỡ; binary/lịch sử ở SQL |
| Nhận xét | Chọn học viên thuộc lớp, lưu rồi F5 |
| Trợ giảng | Phân công, cấp cửa sổ, xem yêu cầu/bài nộp, duyệt/trả lại/thu hồi |

Đi trễ lưu PRESENT kèm ký hiệu trong ghi chú theo schema hiện tại. Tài khoản chưa được phân công sẽ không có lớp; không tạo dữ liệu giả để lấp chỗ trống.

## Học phí và các phần cần cấu hình

Chu kỳ vẫn là **8 buổi**; giảm anh chị em ruột **10% học phí gốc** theo quan hệ/thời gian hiệu lực. Không chuyển thành tính theo tháng.

NEKO_EDU chưa có tuition_business_policies. Thêm học viên vẫn lưu hồ sơ/xếp lớp; không giả tạo hóa đơn hoặc báo đã thu. Muốn demo tạo hóa đơn mới, Manager cấu hình qua Swagger /tuition-policies rồi dùng chuỗi /tuition-cycles: tạo từ enrollment, tính và phát hành. FE gốc chưa có màn hình tạo chính sách/hóa đơn mới nên không thêm UI. Thu tiền trên FE dùng hóa đơn thật đã có.

Gửi nội bộ và hẹn giờ được xử lý thật. Email/push ngoài ứng dụng giữ trạng thái PENDING khi chưa có dịch vụ gửi; không được hiểu là đã gửi ra email. Khôi phục mật khẩu cần MAIL_SERVER/MAIL_FROM và SMTP thật trong .env (xem .env.example); chưa cấu hình thì báo lỗi, Manager có thể đặt lại từ quản lý tài khoản.

Dữ liệu mô hình AI hiện trống nên không có dự báo giả. Hai nút gốc “Quản lý mẫu” và “Xem tất cả” đơn từ chưa có màn hình/form tương ứng; giữ nguyên, chưa bổ sung UI.

## Kiểm tra SSMS sau khi Lưu

Kết nối (local)\SQLEXPRESS, chọn NEKO_EDU:

~~~sql
USE NEKO_EDU;
SELECT TOP (10) id,student_code,full_name,guardian_id,current_level_id,created_at FROM dbo.students ORDER BY id DESC;
SELECT TOP (10) id,full_name,phone,relationship FROM dbo.guardians ORDER BY id DESC;
SELECT TOP (10) id,student_id,class_id,status,enrolled_date FROM dbo.class_enrollments ORDER BY id DESC;
SELECT TOP (10) id,class_code,name,lecturer_id,start_date,end_date FROM dbo.classes ORDER BY id DESC;
SELECT TOP (10) id,user_id,staff_code,position,hourly_rate,status FROM dbo.staff_profiles ORDER BY id DESC;
SELECT TOP (10) id,invoice_id,amount,method,paid_at FROM dbo.payments ORDER BY id DESC;
SELECT TOP (10) * FROM dbo.receipts ORDER BY id DESC;
SELECT TOP (10) id,txn_type,amount,txn_date,description FROM dbo.finance_transactions ORDER BY id DESC;
SELECT TOP (10) id,session_id,student_id,status,note FROM dbo.attendances ORDER BY id DESC;
SELECT TOP (10) * FROM dbo.assessment_skill_results ORDER BY assessment_id DESC,student_id DESC;
SELECT TOP (10) id,display_name,file_id,uploaded_by FROM dbo.teaching_documents ORDER BY id DESC;
SELECT TOP (10) id,title,status,scheduled_at,sent_at FROM dbo.announcements ORDER BY id DESC;
SELECT TOP (10) * FROM dbo.role_permissions ORDER BY id DESC;
~~~

Sau Lưu, F5 FE rồi đọc lại. Dừng/mở lại BE+FE bằng lệnh đầu tài liệu và kiểm tra cùng bản ghi. Không trình chiếu password_hash.

## Chạy từng tiến trình riêng

Terminal 1:

~~~powershell
cd D:\capstone1-NekoEDU\backend
.\.venv\Scripts\python.exe -m flask --app run run --host 127.0.0.1 --port 8000 --no-reload --no-debugger
~~~

Terminal 2:

~~~powershell
cd D:\capstone1-NekoEDU\frontend
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort --open
~~~

Terminal 3 (hẹn giờ khi chạy riêng):

~~~powershell
cd D:\capstone1-NekoEDU\backend
.\.venv\Scripts\python.exe -m flask --app run process-pending-work --watch
~~~

Kiểm tra chỉ đọc schema: .\.venv\Scripts\python.exe scripts\check_demo.py.
Báo cáo kết quả, API và giới hạn kiểm thử: INTEGRATION_STATUS.md.
## Lịch sử backend Học viên / Phụ huynh — 19/11/2026

Chạy `node scripts/start_demo.mjs`, mở `http://127.0.0.1:5173`.
Các tài khoản và học viên mẫu của lần tích hợp này đã được loại khỏi nguồn đang chạy.
Bản frontend hiện tại chưa có portal độc lập cho học viên/phụ huynh/trợ giảng.
Các mô tả dưới đây chỉ là bằng chứng lịch sử backend, không dùng làm kịch bản demo hiện tại.
Manager: **Tổng quan → Xem tất cả** hoặc **Thông báo → Yêu cầu và phản hồi học viên**.
Mẫu thông báo sửa tại **Thông báo → Quản lý mẫu**; chương trình sửa tại **Khóa học → Chi tiết lớp → Nội dung chương trình**.
Chi tiết, tài khoản và bằng chứng: [STUDENT_PORTAL_INTEGRATION.md](docs/STUDENT_PORTAL_INTEGRATION.md).
