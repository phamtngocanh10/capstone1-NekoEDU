"""Lệnh CLI của dự án (chạy bằng `flask <lệnh>`)."""

from pathlib import Path

import click
import pyodbc
from flask import Flask, current_app

from app.extensions import db

BACKEND_DIR = Path(__file__).resolve().parent.parent


def run_sql_script(sql: str) -> None:
    """Chạy nguyên một file SQL nhiều câu lệnh.

    Dùng DBAPI cursor của pyodbc vì file seed là một T-SQL batch tự quản lý transaction.
    """
    connection = db.engine.raw_connection()
    cursor = None
    try:
        cursor = connection.cursor()
        cursor.execute(sql)
        while cursor.nextset():
            pass
        connection.commit()
        # SET options are scoped to the pooled SQL Server connection.
        cursor.execute("SET NOCOUNT OFF")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def register_commands(app: Flask) -> None:
    @app.cli.command('sync-class-schedules')
    @click.option('--dry-run', is_flag=True, help='Chỉ xem số buổi cần tạo, không ghi dữ liệu')
    def sync_class_schedules(dry_run):
        """Tiếp tục lịch học/lịch dạy theo lịch cố định đến ngày kết thúc lớp."""
        import json
        from app.services.recurring_schedule_service import sync_recurring_sessions
        try:
            result = sync_recurring_sessions(dry_run=dry_run)
            click.echo(json.dumps(result, ensure_ascii=False))
        finally:
            db.session.remove()

    @app.cli.command('process-pending-work')
    @click.option('--watch', is_flag=True, help='Theo dõi liên tục khi chạy demo')
    @click.option('--interval', type=click.IntRange(min=5, max=3600), default=30, show_default=True)
    def process_pending_work(watch, interval):
        """Phát hành điểm, nhắc hạn và gửi thông báo nội bộ đã đến giờ."""
        import json
        import time
        from app.services.lecturer_service import process_deadlines
        from app.services.operations_service import process_due_announcements
        from app.services.recurring_schedule_service import sync_recurring_sessions
        while True:
            try:
                schedules = sync_recurring_sessions()
                grades = process_deadlines()
                announcements = process_due_announcements()
                if not watch or any(grades.values()) or any(announcements.values()) or schedules['created'] or schedules['restored'] or schedules['cancelled'] or schedules['conflicts']:
                    click.echo(json.dumps({'schedules': schedules,'grades': grades, 'announcements': announcements}, ensure_ascii=False))
                if announcements['failed'] and not watch:
                    raise click.ClickException('Có thông báo đến hạn chưa xử lý được; xem các mã ở trên.')
            except Exception as error:
                db.session.rollback()
                if not watch:
                    raise
                current_app.logger.error('Pending-work processing failed: %s', type(error).__name__)
            finally:
                db.session.remove()
            if not watch:
                return
            time.sleep(interval)

    @app.cli.command("seed")
    @click.option(
        "--file",
        "file_path",
        type=click.Path(dir_okay=False, path_type=Path),
        default=None,
        show_default=False,
        help="Tùy chọn cũ; nạp dữ liệu mẫu đã bị tắt",
    )
    @click.option("--yes", is_flag=True, help="Không hỏi xác nhận")
    def seed(file_path: Path, yes: bool):
        """Lệnh cũ đã tắt; chỉ nhập dữ liệu thực của trung tâm."""
        raise click.ClickException('Đã tắt nạp dữ liệu mẫu. Dùng scripts/import_real_workbook.py để nhập file thực của trung tâm.')
