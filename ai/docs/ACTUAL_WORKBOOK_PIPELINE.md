# Pipeline AI từ workbook đã xác nhận

Tài liệu này mô tả luồng `neko_ai` được backend Flask sử dụng. Dịch vụ FastAPI có pipeline và bộ dữ liệu riêng, xem [README AI](../README.md); các tệp của dịch vụ đó không được dùng làm nguồn dự phòng cho luồng workbook.

## Nguồn dữ liệu đang dùng

Từ ngày **26/11/2026**, luồng huấn luyện và mô hình đang phục vụ chỉ dùng **Nekoedudulieu.xlsx** do người dùng cung cấp. Người cung cấp xác nhận đây là dữ liệu hoạt động thực; các ghi chú “mô phỏng” trong file là ghi nhầm. Thanh toán đã đầy đủ đến **30/09/2026**. File gốc được giữ nguyên.

- SHA-256: `e88542c3806bf774f5e43870344a786274d1632242840f7a9f85a636b05ecf42`.
- Nguồn đang hoạt động: `data/actual/manifest.json`; số liệu tháng: `data/actual/finance_monthly.json`.
- Mô hình đang hoạt động: `models/bundle.json`; báo cáo kiểm thử: `models/training_report.json`.
- Git lưu bốn tệp phục vụ hiện tại: `models/bundle.json`, `models/training_report.json`, `data/actual/manifest.json` và `data/actual/finance_monthly.json`. Chúng chứa mô hình, kết quả đánh giá, thông tin nguồn và số liệu tổng hợp theo tháng; `.gitattributes` giữ nguyên byte để xác thực checksum trên các hệ điều hành.
- Workbook gốc, dữ liệu từng học viên, thư mục `runs/`, `outputs/` và bản sao lưu được giữ cục bộ. Huấn luyện lại và các kiểm thử đọc dữ liệu từng học viên cần được cung cấp bộ dữ liệu riêng; kiểm thử runtime dùng được với các tệp phục vụ đã lưu trong Git.
- Dữ liệu CSV, bản xuất SQL và mô hình cũ đã được chuyển khỏi thư mục hoạt động vào `.local-backups/before-actual-only-.../` để có thể phục hồi. Chúng không được mở bởi lệnh train thông thường và không dùng làm dữ liệu dự phòng.
- `neko_ai.train` giữ các hàm tính toán phục vụ kiểm thử và trainer mới; lệnh CLI huấn luyện archive cũ đã bị khóa.

Manifest ghi checksum file, ngày chốt, checksum mô hình và checksum chuỗi tháng. Runtime chỉ tạo dự phóng từ đúng nguồn và đúng 13 quan sát đã kiểm tra; nguồn khác hoặc dữ liệu khác trả về trạng thái chưa khả dụng. Không lấy mô hình tuyển sinh cũ thay cho dữ liệu thiếu.

## Kết quả và phạm vi sử dụng

| Phần | Dữ liệu và kết quả | Trạng thái |
|---|---|---|
| Quy mô học viên đang học | 13 tháng 09/2025–09/2026; WAPE H1 2,82% trên 3 kỳ kiểm thử | Dự phóng quy mô, không phải số tuyển sinh mới |
| Doanh thu | 13 tháng; WAPE H1 7,65% trên 3 kỳ kiểm thử | Ngoại suy xu hướng (drift) |
| Chi phí | 13 tháng; WAPE H1 2,52% trên 3 kỳ kiểm thử | Ngoại suy xu hướng (drift) |
| Học phí | 1.101 hóa đơn, 1.188 giao dịch; test 345 hóa đơn tháng 9 | Chỉ phục vụ quy tắc dựa trên số dư và hạn đóng; không công bố điểm ML |
| Nghỉ học / tái đăng ký | Chưa có kết quả nghỉ học hoặc hoàn thành khóa và đăng ký tiếp được xác nhận | Chưa đủ dữ liệu để tính xu hướng hoặc train |
| Tuyển sinh mới | Danh sách học viên đang học không phải toàn bộ lịch sử ghi danh của trung tâm | Chưa có mô hình dự báo tuyển sinh mới |

Mô hình học phí thử nghiệm cảnh báo cả 345 hóa đơn, gồm 34 cảnh báo đúng và 311 cảnh báo nhầm; precision 9,86%, recall 100%, F1 17,94%, bằng quy tắc cảnh báo tất cả. Mô hình này chưa đạt để triển khai. Artifact được giữ phục vụ kiểm toán kết quả; runtime không tính điểm thử nghiệm từ payload cũ hoặc tự điền đầu vào thiếu.

Chỉ có 3 kỳ kiểm thử dự báo tháng kế tiếp, và 1 điểm kiểm thử chân trời 3 tháng. Phương pháp drift được chọn bằng validation, chưa chứng minh mô hình ML tốt hơn baseline. Các giá trị tháng **10–12/2026** là dự phóng từ ngày chốt **30/09/2026**, chưa được xác nhận bằng số thực tế sau tháng 9. Dải dao động lịch sử không phải khoảng tin cậy được hiệu chỉnh.

## Báo cáo đã bàn giao

Từ bản cập nhật 30/11/2026, Manager mở **Tuyển sinh → Dự báo vận hành**
(`http://127.0.0.1:5173/tuyensinh/van-hanh`) để xem 13 tháng ghi nhận,
dự phóng 10–12/2026, bảng sai số kiểm thử và xuất CSV. Dữ liệu được đọc từ
`GET /api/v1/manager/ai/preview`; quy mô học viên dùng trường riêng
`active_students`, không dùng làm số tuyển sinh mới. Xem hoặc tải lại trang
không tự công bố kết quả mới vào SQL.

Báo cáo Excel 7 sheet, có 3 biểu đồ:
`outputs/nekoedu-training-20261126/Bao_cao_huan_luyen_AI_NekoEDU_20261126.xlsx`.

Run gốc: `runs/workbook-20261126-e88542c3/`. Các kết luận kiểm thử, phân bổ hóa đơn và báo cáo gốc được giữ nguyên. Việc kích hoạt bản dữ liệu thực là sự kiện riêng trong manifest, không viết lại kết luận của lần đánh giá trước.

Những ô tái đăng ký và nghỉ học hiển thị “Chưa đủ dữ liệu” vì file chưa có nhãn cần thiết. Cụ thể cần ngày kết thúc khóa, kết quả hoàn thành, mã học viên, khóa tiếp theo và ngày đăng ký tiếp; với nghỉ học cần lịch sử trạng thái, ngày hiệu lực và xác nhận nghỉ. Không tạo số liệu để lấp biểu đồ.

## Huấn luyện lại

Từ PowerShell trong thư mục `ai`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\train.ps1
```

Lệnh mặc định chỉ nhận đúng file đã xác nhận tại `C:\Users\ACER\Downloads\Nekoedudulieu.xlsx` và ngày chốt 30/09/2026. Nếu file thay đổi checksum, script dừng để kiểm tra nguồn và thời gian theo dõi trước khi gán nhãn. Có thể chỉ định `-Workbook`, `-TrainingPython`, `-BackendPython` cho cùng nội dung file và môi trường phù hợp.

Script thực hiện: kiểm tra checksum → phân tích workbook vào run riêng → chia tập theo thời gian → train và kiểm thử → kiểm tra mô hình tái tạo đúng dự phóng → sao lưu mô hình cũ → kích hoạt mô hình từ file thực. Không nhập SQL, không chạy seed và không đọc CSV archive. Môi trường `D:\NekoEDU-MAIN\ai\.venv` chỉ được tái sử dụng interpreter/thư viện; không lấy dữ liệu từ dự án đó.

Kiểm thử:

```powershell
& '.\.venv\Scripts\python.exe' -B -m unittest discover -s tests -p 'test_actual_only_serving.py' -v
& '.\.venv\Scripts\python.exe' -B -m unittest discover -s tests -p 'test_training_guards.py' -v
# Cần run dữ liệu riêng để chạy thêm test_workbook_training.py.
```

Chuẩn bị môi trường riêng bằng Python 3.14: `python -m pip install -r requirements.txt -c constraints.txt`; profiler cần `openpyxl` từ môi trường backend. Các run dữ liệu cá nhân, báo cáo sinh tự động và bản sao lưu được bỏ qua bởi Git; bốn tệp phục vụ hiện tại được lưu trong Git như mô tả ở trên.
