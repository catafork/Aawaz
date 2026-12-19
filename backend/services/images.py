"""Image validation, metadata stripping (WebP re-encoding), and 64-bit dHash."""

from __future__ import annotations

import io
import re
import secrets
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

from backend.config import config
from backend.lib.errors import AppError, bad_request

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
Image.MAX_IMAGE_PIXELS = 40_000_000


def compute_dhash(image_bytes: bytes) -> str:
    """Compute a 64-bit difference hash as 16 lowercase hex chars."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        gray = img.convert("L").resize((9, 8), Image.Resampling.BILINEAR)
        pixels = gray.tobytes()
    bits = 0
    for row in range(8):
        row_offset = row * 9
        for col in range(8):
            left = pixels[row_offset + col]
            right = pixels[row_offset + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return f"{bits:016x}"


def hamming_distance(a: str, b: str) -> int:
    if not re.fullmatch(r"[0-9a-fA-F]{16}", a or "") or not re.fullmatch(r"[0-9a-fA-F]{16}", b or ""):
        return 64
    return (int(a, 16) ^ int(b, 16)).bit_count()


def process_and_store_image(raw: bytes, base_name: str, index: int = 0) -> dict[str, Any]:
    if not raw:
        raise bad_request("empty_image", "One of the uploaded images is empty.")
    try:
        with Image.open(io.BytesIO(raw)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_FORMATS:
                raise bad_request("unsupported_image", "Images must be JPEG, PNG or WebP.")
            img = ImageOps.exif_transpose(img)
            max_dim = config.uploads.max_image_dimension
            if img.width > max_dim or img.height > max_dim:
                img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
            width, height = img.size
            out_buf = io.BytesIO()
            img.save(out_buf, format="WEBP", quality=82, method=4)
            webp_bytes = out_buf.getvalue()
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise bad_request("invalid_image", "One of the uploaded files is not a readable image.")

    phash = compute_dhash(webp_bytes)
    safe_base = re.sub(r"[^A-Za-z0-9_-]", "", base_name)
    filename = f"{safe_base}-{index}-{secrets.token_hex(4)}.webp"
    config.upload_dir.mkdir(parents=True, exist_ok=True)
    (config.upload_dir / filename).write_bytes(webp_bytes)

    return {
        "filename": filename,
        "width": width,
        "height": height,
        "phash": phash,
        "buffer": webp_bytes,
    }


def remove_stored_file(filename: str) -> None:
    safe = Path(filename).name
    target = config.upload_dir / safe
    if target.exists():
        target.unlink(missing_ok=True)


def to_public_image_url(filename: str) -> str:
    return f"/uploads/{filename}"
