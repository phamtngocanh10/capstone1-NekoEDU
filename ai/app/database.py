# filepath: app/database.py
from __future__ import annotations

import logging
from functools import lru_cache

import pandas as pd
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings


logger = logging.getLogger(__name__)

ADMISSION_COLUMNS = (
    "id",
    "source",
    "interested_level_id",
    "placement_score",
    "status",
    "consultant_user_id",
    "child_dob",
    "created_at",
    "converted_at",
)


class DatabaseConfigurationError(RuntimeError):
    pass


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    if settings.database_url is None or not settings.database_url.get_secret_value():
        raise DatabaseConfigurationError(
            "DATABASE_URL is not configured. Copy .env.example to .env first."
        )
    return create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"timeout": settings.database_connect_timeout_seconds},
    )


def check_database() -> dict:
    try:
        with get_engine().connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT
                        DB_NAME() AS database_name,
                        ORIGINAL_LOGIN() AS login_name,
                        HAS_PERMS_BY_NAME('dbo.admission_leads', 'OBJECT', 'SELECT') AS can_select,
                        HAS_PERMS_BY_NAME('dbo.admission_leads', 'OBJECT', 'INSERT') AS can_insert,
                        HAS_PERMS_BY_NAME('dbo.admission_leads', 'OBJECT', 'UPDATE') AS can_update,
                        HAS_PERMS_BY_NAME('dbo.admission_leads', 'OBJECT', 'DELETE') AS can_delete
                    """
                )
            ).mappings().one()
    except DatabaseConfigurationError:
        logger.warning("Database check failed: DATABASE_URL is not configured")
        return {"connected": False, "read_only": False, "error": "Database is not configured"}
    except SQLAlchemyError as exc:
        # Details go to the (redacted) log only; the response stays generic.
        logger.warning("Database check failed: %s: %s", type(exc).__name__, exc)
        return {"connected": False, "read_only": False, "error": "Database connection failed"}

    permissions = {
        "select": bool(row["can_select"]),
        "insert": bool(row["can_insert"]),
        "update": bool(row["can_update"]),
        "delete": bool(row["can_delete"]),
    }
    read_only = permissions["select"] and not any(
        permissions[name] for name in ("insert", "update", "delete")
    )
    return {
        "connected": True,
        "database": row["database_name"],
        "login": row["login_name"],
        "permissions": permissions,
        "read_only": read_only,
    }


def fetch_admission_leads() -> pd.DataFrame:
    columns = ", ".join(ADMISSION_COLUMNS)
    query = text(f"SELECT {columns} FROM dbo.admission_leads ORDER BY created_at, id")
    with get_engine().connect() as connection:
        return pd.read_sql(query, connection)


def fetch_levels() -> pd.DataFrame:
    query = text("SELECT id, name FROM dbo.levels ORDER BY id")
    with get_engine().connect() as connection:
        return pd.read_sql(query, connection)


def fetch_tuition_records() -> pd.DataFrame:
    """Truy vấn toàn bộ dữ liệu từ dbo.tuition_records."""
    try:
        query = text("SELECT * FROM dbo.tuition_records ORDER BY id")
        with get_engine().connect() as connection:
            return pd.read_sql(query, connection)
    except Exception as e:
        logger.exception("Database error while fetching tuition records: %s", e)
        raise HTTPException(
            status_code=503,
            detail="Database is unavailable",
        ) from e


def fetch_financial_ledger() -> pd.DataFrame:
    """Truy vấn toàn bộ dữ liệu từ dbo.financial_ledger."""
    try:
        query = text("SELECT * FROM dbo.financial_ledger ORDER BY period_month, id")
        with get_engine().connect() as connection:
            return pd.read_sql(query, connection)
    except Exception as e:
        logger.exception("Database error while fetching financial ledger: %s", e)
        raise HTTPException(
            status_code=503,
            detail="Database is unavailable",
        ) from e


def fetch_tuition_historical_cycles() -> pd.DataFrame:
    """Truy vấn lịch sử đóng học phí đa chu kỳ từ dbo.tuition_historical_cycles."""
    try:
        query = text("SELECT * FROM dbo.tuition_historical_cycles ORDER BY cycle_month, id")
        with get_engine().connect() as connection:
            return pd.read_sql(query, connection)
    except Exception as e:
        logger.warning("Could not fetch tuition_historical_cycles: %s", e)
        return pd.DataFrame()


def fetch_retention_records() -> pd.DataFrame:
    """Truy vấn dữ liệu lịch sử hoàn thành khóa và tái đăng ký từ dbo.student_retention_records."""
    try:
        query = text("SELECT * FROM dbo.student_retention_records ORDER BY cohort_month, id")
        with get_engine().connect() as connection:
            return pd.read_sql(query, connection)
    except Exception as e:
        logger.exception("Database error while fetching retention records: %s", e)
        raise HTTPException(
            status_code=503,
            detail="Database is unavailable",
        ) from e


def fetch_dropout_records() -> pd.DataFrame:
    """Truy vấn dữ liệu lịch sử và kết quả nghỉ học từ dbo.student_dropout_records."""
    try:
        query = text("SELECT * FROM dbo.student_dropout_records ORDER BY observe_month, id")
        with get_engine().connect() as connection:
            return pd.read_sql(query, connection)
    except Exception as e:
        logger.exception("Database error while fetching student_dropout_records: %s", e)
        raise HTTPException(
            status_code=503,
            detail="Database is unavailable",
        ) from e


def fetch_classes() -> pd.DataFrame:
    """Truy vấn danh sách lớp học và tỷ lệ lấp đầy từ dbo.classes."""
    try:
        query = text("SELECT * FROM dbo.classes ORDER BY id")
        with get_engine().connect() as connection:
            return pd.read_sql(query, connection)
    except Exception as e:
        logger.warning("Could not fetch dbo.classes: %s", e)
        return pd.DataFrame()


def fetch_cashbook_vouchers() -> pd.DataFrame:
    """Truy vấn sổ quỹ chứng từ hóa đơn chi tiết từ dbo.cashbook_vouchers."""
    try:
        query = text("SELECT * FROM dbo.cashbook_vouchers ORDER BY record_date, id")
        with get_engine().connect() as connection:
            return pd.read_sql(query, connection)
    except Exception as e:
        logger.warning("Could not fetch dbo.cashbook_vouchers: %s", e)
        return pd.DataFrame()


COURSE_CATALOG: tuple[tuple[int, str, str, int, str], ...] = (
    (1, "KINDY", "Kindy English", 1, "Kindy"),
    (2, "KID_1", "Kid Explorer 1", 2, "Kid"),
    (3, "KID_2", "Kid Explorer 2", 2, "Kid"),
    (4, "KID_3", "Kid Flyers 3", 2, "Kid"),
    (5, "KID_4", "Kid Flyers 4", 2, "Kid"),
    (6, "TEEN_1", "Teen Academic 1", 3, "Teen"),
    (7, "TEEN_2", "Teen Academic 2", 3, "Teen"),
    (8, "TEEN_3", "IELTS Foundation (Teen 3)", 4, "Teen"),
)


def fetch_course_enrollment_monthly() -> pd.DataFrame:
    """Tổng hợp bảng tuyển sinh theo tháng × 8 khóa học trực tiếp từ SQL Server (dbo.admission_leads, không PII).

    Bao gồm thêm `open_leads_start` (số lead tạo ở kỳ p-1 chưa chốt tính đến 23:59 cuối kỳ p-1 —
    hoàn toàn không rò rỉ tương lai) và `open_converted_count` (chỉ dùng cho các tháng lịch sử < t)
    phục vụ Hierarchical Top-Down Reconciliation.
    """
    query = text(
        "SELECT course_code, status, created_at, converted_at, updated_at "
        "FROM dbo.admission_leads WHERE course_code IS NOT NULL"
    )
    with get_engine().connect() as connection:
        raw = pd.read_sql(query, connection)
    if raw.empty:
        return pd.DataFrame(
            columns=[
                "month", "course_id", "course_code", "course_name", "level_id",
                "level_group", "lead_count", "enrolled_count", "open_leads_start", "open_converted_count",
            ]
        )

    raw["course_code"] = raw["course_code"].astype(str).str.strip().str.upper()
    raw["status_u"] = raw["status"].astype(str).str.strip().str.upper()
    raw["created_m"] = pd.to_datetime(raw["created_at"], errors="coerce").dt.to_period("M")
    raw["converted_m"] = pd.to_datetime(raw["converted_at"], errors="coerce").dt.to_period("M")
    raw["updated_m"] = pd.to_datetime(raw["updated_at"], errors="coerce").dt.to_period("M")

    valid_m = pd.concat([raw["created_m"].dropna(), raw["converted_m"].dropna()])
    all_months = pd.period_range(valid_m.min(), valid_m.max(), freq="M")

    lead_counts = raw.groupby(["created_m", "course_code"]).size().to_dict()
    enr_raw = raw[(raw["status_u"] == "ENROLLED") & raw["converted_m"].notna()]
    enr_counts = enr_raw.groupby(["converted_m", "course_code"]).size().to_dict()

    open_start_map: dict[tuple[pd.Period, str], int] = {}
    open_conv_map: dict[tuple[pd.Period, str], int] = {}
    for p in all_months:
        p_prev = p - 1
        created_prev = raw[raw["created_m"] == p_prev]
        if created_prev.empty:
            continue
        still_open = (~created_prev["status_u"].isin(["ENROLLED", "LOST"])) | (
            created_prev["updated_m"].notna() & (created_prev["updated_m"] > p_prev)
        )
        for cc, cnt in created_prev[still_open].groupby("course_code").size().items():
            open_start_map[(p, str(cc))] = int(cnt)
        conv_mask = still_open & (created_prev["status_u"] == "ENROLLED") & (created_prev["converted_m"] == p)
        for cc, cnt in created_prev[conv_mask].groupby("course_code").size().items():
            open_conv_map[(p, str(cc))] = int(cnt)

    rows = []
    for p in all_months:
        m_str = str(p)
        for cid, ccode, cname, lid, lgrp in COURSE_CATALOG:
            rows.append({
                "month": m_str,
                "course_id": cid,
                "course_code": ccode,
                "course_name": cname,
                "level_id": lid,
                "level_group": lgrp,
                "lead_count": int(lead_counts.get((p, ccode), 0)),
                "enrolled_count": int(enr_counts.get((p, ccode), 0)),
                "open_leads_start": int(open_start_map.get((p, ccode), 0)),
                "open_converted_count": int(open_conv_map.get((p, ccode), 0)),
            })
    return pd.DataFrame(rows)
