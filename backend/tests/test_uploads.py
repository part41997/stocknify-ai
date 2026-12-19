"""Upload validation for financial CSV/XLSX files."""

import pytest

from app.core.exceptions import AppError
from app.core.uploads import validate_financial_upload


def test_csv_upload_is_accepted() -> None:
    name = validate_financial_upload("results.csv", b"symbol,revenue\nRELIANCE,1\n", "text/csv")
    assert name == "results.csv"


def test_rejects_executable_and_empty_uploads() -> None:
    with pytest.raises(AppError) as exe:
        validate_financial_upload("payload.exe", b"abc", "application/octet-stream")
    assert exe.value.code == "invalid_upload"

    with pytest.raises(AppError):
        validate_financial_upload("results.csv", b"", "text/csv")


def test_rejects_fake_xlsx_and_binary_csv() -> None:
    with pytest.raises(AppError):
        validate_financial_upload("results.xlsx", b"not-a-workbook", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    with pytest.raises(AppError):
        validate_financial_upload("results.csv", b"symbol,\x00revenue", "text/csv")


def test_xlsx_magic_bytes_are_accepted() -> None:
    name = validate_financial_upload(
        "results.xlsx",
        b"PK\x03\x04fake-xlsx-bytes",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    assert name == "results.xlsx"
