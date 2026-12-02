# AI02 - Trien khai va van hanh

## Bien moi truong

| Bien | Bat buoc | Y nghia |
|---|---|---|
| `DATABASE_URL` | co | Chuoi ket noi SQL Server cua tai khoan `neko_ai_reader` (chi SELECT). |
| `AI_API_KEY` | co | Khoa chung backend gui trong header `X-API-Key`. Toi thieu 32 ky tu, khong dung gia tri mau. Co the nhieu khoa cach nhau dau phay de doi khoa khong downtime. |
| `APP_ENV` | khong | `production` bat buoc co `AI_API_KEY` hop le (neu khong service tu choi khoi dong) va tat Swagger mac dinh. |
| `ENABLE_DOCS` | khong | `true`/`false` de ep bat/tat `/docs`, `/redoc`, `/openapi.json`. |
| `LOG_LEVEL` | khong | Mac dinh `INFO`. |

Tao khoa moi: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

## Xac thuc

- Moi endpoint can header `X-API-Key`, tru `GET /api/v1/health` (chi bao song/chet, khong co du lieu).
- Khoa thieu hoac sai -> `401 {"detail": "Invalid or missing API key"}` (hai truong hop giong het nhau).
- Chua cau hinh khoa hoac khoa yeu -> `503` cho moi endpoint can khoa (fail closed).
- So sanh khoa theo thoi gian khong doi; khoa chi nhan qua header, khong qua query string.
- Doi khoa: dat `AI_API_KEY=khoa_cu,khoa_moi`, khoi dong lai, cap nhat backend sang khoa moi,
  roi bo khoa cu va khoi dong lai.

## Bao ve thong tin

- Response khong chua thong tin ca nhan hoc vien (chi so lieu tong hop).
- Loi database tra `503` voi thong bao chung; chi tiet driver chi nam trong log.
- Log di qua bo loc che mat: mat khau trong URL, `password=`/`token=`/`api_key=`, gia tri
  `AI_API_KEY` va mat khau database. Header va body cua request khong duoc ghi log.
- `DATABASE_URL` va `AI_API_KEY` la `SecretStr`, khong hien trong `repr`.
- `.env` nam trong `.gitignore` va `.dockerignore`; image khong chua `.env`.

## Chay bang Docker

```bash
cp .env.example .env     # dien DATABASE_URL va AI_API_KEY
docker build -t neko-ai02 .
docker run --rm -p 127.0.0.1:8001:8001 --env-file .env \
  --read-only --tmpfs /tmp -e DATA_QUALITY_REPORT_PATH=/tmp/data_quality_report.json \
  --cap-drop ALL --security-opt no-new-privileges neko-ai02
```

Hoac `docker compose up -d --build` (Compose v2). Container chay bang user khong phai root,
filesystem chi doc, chi mo cong tren `127.0.0.1`; dat reverse proxy co TLS truoc service neu can
truy cap tu xa.

`DATABASE_URL` phai tro toi host truy cap duoc tu ben trong container. Neu SQL Server chay tren
may chu Docker, dung `host.docker.internal` (hoac IP) thay cho `localhost`.

Kiem tra:

```bash
curl http://127.0.0.1:8001/api/v1/health
curl -H "X-API-Key: $AI_API_KEY" http://127.0.0.1:8001/api/v1/enrollment/forecast
curl -i http://127.0.0.1:8001/api/v1/enrollment/forecast        # 401
```

## Artifact model

Image chi chua `enrollment_forecast.pkl`, `enrollment_metadata.json` va
`forecast_training_report.json`. `constraints.txt` co dinh phien ban numpy/pandas/scikit-learn
dung voi phien ban da train de pickle nap duoc. Khi retrain, cap nhat `constraints.txt` theo
`runtime` trong `enrollment_metadata.json` (test `test_constraints_match_the_model_metadata`
se bao neu lech).

## Gioi han hien tai

- Khong co gioi han toc do (rate limit) trong service; dat o reverse proxy neu can.
- Khoa API la xac thuc service-to-service, khong phan quyen tung Manager; backend chinh lam viec do.
