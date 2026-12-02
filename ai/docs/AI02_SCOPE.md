# AI02 - Pham vi trien khai

## Muc tieu

AI02 la service doc lap ho tro Manager phan tich va du bao tuyen sinh. Service
tu doc Microsoft SQL Server, xu ly du lieu, nap model da train va tra JSON cho
backend chinh qua REST API.

## Trong pham vi

- Kiem tra chat luong du lieu tuyen sinh (60 thang lien tuc: `2021-10` – `2026-09`).
- Thong ke tong quan, xu huong theo thang, nguon, level va ty le chuyen doi lead -> hoc vien.
- Du bao so luong hoc vien ghi danh theo thang (tong trung tam + dong bo 100% theo 8 khoa hoc / 4 tuan / 12 thang).
- Phan tich ty le duy tri & du bao tai dang ky khoa tiep theo (`/api/v1/retention/*`).
- Phan tich ket qua nghi hoc & canh bao som hoc vien co nguy co bo hoc (`/api/v1/dropout/*`).
- Sinh goi y tuyen sinh co so lieu dan chung.
- Cung cap FastAPI va Swagger cho backend chinh.

## Ngoai pham vi

- Xac thuc nguoi dung cuoi va phan quyen Manager; backend chinh xu ly.
- Tu dong chap nhan, tu choi lead hoac chay chien dich marketing.
- Ghi, sua hoac xoa du lieu nghiep vu trong SQL Server.
- Train model trong request API.

## Nguyen tac

- Database account cua AI chi co quyen `SELECT`.
- `ENROLLED` va `LOST` la hai trang thai da co ket qua cuoi cung.
- Khong tao nhan ngau nhien.
- Ket qua AI chi ho tro quyet dinh va luon kem ky du lieu, metrics, gioi han.
- Neu model ML khong tot hon baseline thi dung baseline.

## Dau ra ban giao

- FastAPI service chay doc lap.
- Training pipeline va model artifact.
- REST API contract, data dictionary, model card va test suite.

