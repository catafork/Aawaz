"""Input & query parameter validation helpers."""

from typing import Any
from .errors import bad_request


def empty_to_none(value: Any) -> Any:
    if isinstance(value, str) and value.strip() == "":
        return None
    return value


def int_param(value: Any, name: str) -> int:
    try:
        if isinstance(value, bool):
            raise ValueError()
        n = int(value)
        if str(value).strip() != str(n) and float(value) != n:
            raise ValueError()
    except (TypeError, ValueError):
        raise bad_request("invalid_parameter", f"{name} must be a positive integer.")
    if n <= 0:
        raise bad_request("invalid_parameter", f"{name} must be a positive integer.")
    return n


def optional_int(value: Any, name: str) -> int | None:
    if value is None or value == "":
        return None
    return int_param(value, name)


def int_query(value: Any, fallback: int, minimum: int, maximum: int) -> int:
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        return fallback
    return min(maximum, max(minimum, n))
