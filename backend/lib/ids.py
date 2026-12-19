"""ID, token, and hash helpers."""

import base64
import hashlib
import secrets

REPORT_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I


def generate_report_id() -> str:
    """Public report ID, e.g. AW-7K3M9Q."""
    raw = secrets.token_bytes(6)
    out = "".join(REPORT_ALPHABET[b % len(REPORT_ALPHABET)] for b in raw)
    return f"AW-{out}"


def random_token(nbytes: int = 32) -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(nbytes)).decode("ascii").rstrip("=")


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
