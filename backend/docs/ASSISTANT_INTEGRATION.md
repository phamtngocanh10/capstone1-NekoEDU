# Tích hợp Trợ giảng — 15/11/2026

Frontend đang dùng: `D:\NekoEDU-FE\frontend`, theo lựa chọn của người dùng.
Backend: `D:\capstone1-NekoEDU\backend`. Giữ nguyên bản Aurora trong thư mục frontend của monorepo.

`node scripts/start_demo.mjs` ưu tiên worktree FE trên khi tồn tại. Có thể đặt
`NEKO_FRONTEND_DIR` để chọn đường dẫn khác; máy không có worktree ngoài sẽ dùng `../frontend`.

## Hợp đồng API

Tất cả đường dẫn dưới đây có tiền tố `/api/v1/assistant`, yêu cầu JWT của Trợ giảng đang hoạt động.

| API | Dữ liệu và kiểm tra |
|---|---|
| `GET /workspace` | Lớp/phân quyền, kỳ điểm, quyền nhập điểm, yêu cầu và lịch sử bài nộp của chính trợ giảng |
| `GET /sessions?date=YYYY-MM-DD&end=YYYY-MM-DD` | Lịch hỗ trợ, tối đa 62 ngày; hai đầu đều được tính |
| `GET /classes/{id}/students` | Cần quyền xem danh sách lớp |
| `GET /attendance-session` | Chọn theo sessionId hoặc classId/date; kiểm tra phạm vi buổi và lớp |
| `GET/PUT /sessions/{id}/attendance` | Quyền điểm danh; buổi đã bắt đầu/chưa hủy; đầy đủ học viên đúng ngày buổi học |
| `POST /grading-requests` | classId, assessmentId, from, to, note; khoảng đề nghị phải nằm trong kỳ Manager đặt |
| `GET/PUT /grants/{id}/draft` | Bốn kỹ năng, có thể nhập thiếu; version null cho lần đầu, sau đó là chuỗi ROWVERSION hex |
| `POST /grants/{id}/submissions` | version và rows tùy chọn; lấy điểm từ bản nháp SQL, từ chối rows khác bản đã lưu |

Điểm từ 0 đến 9, bước 0,5. Danh sách chấm điểm lấy theo enrollment tại ngày kiểm tra;
điểm danh lấy theo enrollment tại ngày buổi học. Các quyền tường minh đã bị thu hồi hoặc tắt
không được thay bằng quyền suy ra từ cột assistant_id cũ. Grant nhập điểm cấp riêng quyền
đọc danh sách cần chấm, không yêu cầu quyền xem toàn bộ hồ sơ học viên.

Lưu/nộp khóa assignment → grant → draft trong cùng transaction. Mỗi lần lưu và nộp đều đổi
ROWVERSION ở bảng cha. GET bản nháp giữ khóa đọc để version và các dòng điểm khớp nhau.
Nộp điểm tạo snapshot độc lập; giảng viên duyệt/trả lại qua luồng hiện có. Hai tab cùng phiên bản
không thể ghi đè nhau. Nộp điểm làm phiên bản cũ mất hiệu lực kể cả sau khi được trả lại.

Ma trận quyền đã lưu vẫn áp dụng cho các route mới. API workspace dùng quyền xem lớp;
không dùng quyền quản lý trợ giảng vốn chỉ dành cho giảng viên/Manager.

## Migration và kiểm tra

Revision `0013` thêm requested_from/requested_to, assistant_grade_drafts và assistant_grade_draft_rows.
Các dữ liệu nghiệp vụ cũ không bị chuyển đổi. SQL Server cần thực hiện thêm cột và ràng buộc
CHECK trong hai batch riêng; lỗi này của bản migration dang dở đã được sửa.

Kiểm thử thực hiện trên database riêng `NEKO_EDU_20261115_154134_e2e1ecb5a8af_test`.
Bản cuối: **81 case PASS, 0 FAIL, 0 SKIP**, lấy kết quả mới nhất cho từng case từ các lượt chạy.
Báo cáo gộp: `.local-backups/assistant-combined-results.xml`; chỉ mục nguồn và số lượng:
`.local-backups/assistant-results-summary.json`.

- Lượt schema/tích hợp: 79 PASS, 1 FAIL ở ánh xạ quyền workspace.
- Sau sửa ánh xạ quyền: 34/34 PASS, gồm toàn bộ hợp đồng Trợ giảng, Giảng viên và ma trận quyền.
- Kiểm tra bổ sung phân công cũ/theo buổi: 2/2 PASS, gồm một case mới.
- 46 case schema và migration đã PASS; không chạy lại ca binary lớn vì đã xác minh thành công.

Các báo cáo gốc lần lượt là assistant-integration-results.xml, assistant-final-results.xml,
assistant-scope-results.xml trong `.local-backups/`. Ca binary lớn làm SQL Server chờ
MEMORY_ALLOCATION_EXT khoảng 4,5 phút; kết thúc thành công, không phải deadlock nghiệp vụ.
Build FE: `.local-backups/assistant-fe-build-20261115`.

NEKO_EDU đã nâng từ **0012 lên 0013** ngày 15/11/2026. Backup COPY_ONLY đã chạy
RESTORE VERIFYONLY thành công tại:

```text
C:\Program Files\Microsoft SQL Server\MSSQL17.SQLEXPRESS\MSSQL\Backup\NEKO_EDU_BeforeUpgrade_20261115_155434_677db3946760.bak
```

Sau nâng: 71 bảng, 165 khóa ngoại hợp lệ; số bản ghi cũ và cả sáu tổng tiền không đổi.
`scripts/check_demo.py`, application factory, health, OpenAPI và yêu cầu JWT đều PASS.
Chưa kiểm tra thủ công tất cả nút trong trình duyệt.

Luồng demo nhập điểm: Manager thiết lập kỳ → Giảng viên tạo bảng điểm và phân công Trợ giảng
→ Trợ giảng gửi yêu cầu → Giảng viên mở quyền → Trợ giảng lưu nháp/nộp → Giảng viên duyệt
hoặc trả lại. Không tự tạo bài kiểm tra, phân công hay dữ liệu mẫu khi GET workspace.

Lệnh đã dùng để nâng database demo sau khi kiểm tra migration:

```powershell
.\.venv\Scripts\python.exe scripts\prepare_database.py upgrade --expected-revision 0012 --approved-revision 0013
```

Utility này tạo COPY_ONLY backup, chạy RESTORE VERIFYONLY rồi mới nâng schema; sau đó
đối chiếu số bản ghi cũ, khóa ngoại và sáu tổng tiền. Không chạy seed/reset trên NEKO_EDU.
