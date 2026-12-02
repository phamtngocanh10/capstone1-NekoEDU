# syntax=docker/dockerfile:1
FROM python:3.14-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Microsoft ODBC Driver 18 for SQL Server (+ unixODBC).
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates gnupg unixodbc \
    && curl -sSL https://packages.microsoft.com/keys/microsoft.asc \
        | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
    && echo "deb [arch=amd64,arm64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
        > /etc/apt/sources.list.d/mssql-release.list \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
    && apt-get purge -y --auto-remove curl gnupg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Exact scientific-stack versions: the model pickle must load with the versions
# it was trained with.
COPY requirements.txt constraints.txt ./
RUN pip install -r requirements.txt -c constraints.txt

# No .env here (see .dockerignore): configuration arrives as environment variables.
COPY app ./app
COPY training ./training
COPY data/NEKO_Edu_387HS_DayDu_6Sheet.xlsx data/NEKO_Edu_NamHoc_2025_2026.xlsx ./data/
COPY data/processed ./data/processed
COPY models/enrollment_forecast.pkl models/enrollment_metadata.json models/forecast_training_report.json models/tuition_risk_model.pkl models/tuition_model_metadata.json models/tuition_training_report.json models/financial_forecast.pkl models/financial_cost_model.pkl models/financial_model_metadata.json models/retention_model.pkl models/retention_metadata.json models/dropout_risk_model.pkl models/dropout_metadata.json models/course_enrollment_forecast.pkl models/course_forecast_report.json ./models/

RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin ai02 \
    && chown -R ai02:ai02 /app
USER ai02

ENV APP_ENV=production \
    HOST=0.0.0.0 \
    PORT=8001

EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8001/api/v1/health', timeout=4).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001", "--proxy-headers"]
