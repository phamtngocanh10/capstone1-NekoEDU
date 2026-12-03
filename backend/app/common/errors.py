from http import HTTPStatus

from flask import Flask, jsonify
from sqlalchemy.exc import DBAPIError


class AppError(Exception):
    """Lỗi nghiệp vụ: service raise, handler trả về JSON cùng format với lỗi của flask-smorest.

    {"code": 403, "status": "Forbidden", "message": "...", "errors": {...}}
    """

    status_code = HTTPStatus.BAD_REQUEST

    def __init__(self, message: str, status_code: int | None = None, errors: dict | None = None):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        self.errors = errors


class NotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND


class UnauthorizedError(AppError):
    status_code = HTTPStatus.UNAUTHORIZED


class ForbiddenError(AppError):
    status_code = HTTPStatus.FORBIDDEN


class ConflictError(AppError):
    status_code = HTTPStatus.CONFLICT


def error_response(status_code: int, message: str, errors: dict | None = None):
    status = HTTPStatus(status_code)
    body = {"code": status.value, "status": status.phrase, "message": message}
    if errors:
        body["errors"] = errors
    return jsonify(body), status.value


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(AppError)
    def handle_app_error(error: AppError):
        return error_response(error.status_code, error.message, error.errors)

    @app.errorhandler(DBAPIError)
    def handle_database_error(error: DBAPIError):
        from app.extensions import db
        db.session.rollback()
        if '51019' in str(error.orig):
            return error_response(409, 'Buổi học đã có công được xác nhận. Cần đối soát bảng công trước khi đổi lịch hoặc phân công.')
        app.logger.error('Database operation failed (%s)', type(error.orig).__name__)
        return error_response(500, 'Không thể lưu dữ liệu lúc này. Vui lòng thử lại.')
