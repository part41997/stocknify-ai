"""Validate uploaded financial files before parsing."""

from pathlib import Path

from app.core.config import get_settings
from app.core.exceptions import AppError

ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
ALLOWED_CONTENT_TYPES = {
    "text/csv",
    "application/csv",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/octet-stream",
    "",
}


def validate_financial_upload(filename: str | None, content: bytes, content_type: str | None) -> str:
    settings = get_settings()
    name = (filename or "").strip()
    if not name:
        raise AppError("Upload a named CSV or XLSX file.", status_code=400, code="invalid_upload")

    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise AppError("Upload a CSV or XLSX file.", status_code=400, code="invalid_upload")

    media = (content_type or "").split(";")[0].strip().lower()
    if media not in ALLOWED_CONTENT_TYPES:
        raise AppError("Unsupported upload content type.", status_code=400, code="invalid_upload")

    if not content:
        raise AppError("The uploaded file is empty.", status_code=400, code="invalid_upload")
    if len(content) > settings.upload_max_bytes:
        raise AppError(
            f"Upload exceeds the {settings.upload_max_bytes} byte limit.",
            status_code=413,
            code="upload_too_large",
        )

    if suffix == ".xlsx" and not content.startswith(b"PK"):
        raise AppError("The XLSX file is not a valid workbook.", status_code=400, code="invalid_upload")
    if suffix == ".csv":
        if b"\x00" in content[:4096]:
            raise AppError("The CSV file contains binary data.", status_code=400, code="invalid_upload")
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise AppError("The CSV file must be UTF-8 text.", status_code=400, code="invalid_upload") from exc
    return name
