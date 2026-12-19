"""Application error with an HTTP status and stable machine-readable code."""

from typing import Any


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def bad_request(code: str, message: str, details: Any = None) -> AppError:
    return AppError(400, code, message, details)


def unauthorized(message: str = "You need to sign in to continue.") -> AppError:
    return AppError(401, "unauthenticated", message)


def forbidden(message: str = "You do not have permission to do that.") -> AppError:
    return AppError(403, "forbidden", message)


def not_found(message: str = "Not found.") -> AppError:
    return AppError(404, "not_found", message)


def conflict(code: str, message: str) -> AppError:
    return AppError(409, code, message)


def too_many(code: str, message: str) -> AppError:
    return AppError(429, code, message)
