"""Bounded parsers for the three accepted content types."""

import csv
import io
import logging
import unicodedata
from pathlib import PurePosixPath

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .objects import MAX_FILE

logging.getLogger("pypdf").setLevel(logging.CRITICAL)


class Rejected(ValueError):
    pass


def extract(filename, raw):
    suffix = PurePosixPath(filename).suffix.lower()
    if not raw or len(raw) > MAX_FILE:
        raise Rejected("invalid_file_size")
    if suffix not in {".pdf", ".txt", ".csv"}:
        raise Rejected("unsupported_format")
    is_pdf = raw.startswith(b"%PDF-")
    if is_pdf != (suffix == ".pdf"):
        raise Rejected("format_mismatch")
    try:
        if is_pdf:
            reader = PdfReader(io.BytesIO(raw), strict=True)
            if reader.is_encrypted or not 0 < len(reader.pages) <= 12:
                raise Rejected("unsupported_pdf")
            extracted = "\n".join(page.extract_text() for page in reader.pages)
        else:
            extracted = raw.decode("utf-8-sig")
            if suffix == ".csv":
                rows = list(csv.reader(io.StringIO(extracted), strict=True))
                if (not 2 <= len(rows) <= 1500 or not 1 <= len(rows[0]) <= 24
                        or any(not field.strip() for field in rows[0])
                        or any(len(row) != len(rows[0]) for row in rows)):
                    raise Rejected("invalid_csv")
                extracted = "\n".join(" | ".join(row) for row in rows)
    except (UnicodeError, csv.Error, PyPdfError, RecursionError, OverflowError, ValueError) as error:
        if isinstance(error, Rejected):
            raise
        raise Rejected("invalid_file") from error
    if any(unicodedata.category(char) == "Cc" and char not in "\r\n\t" for char in extracted):
        raise Rejected("invalid_control_character")
    text = "\n".join(line.strip() for line in unicodedata.normalize("NFKC", extracted).splitlines()).strip()
    if not text or len(text.encode()) > MAX_FILE:
        raise Rejected("invalid_extracted_text")
    return suffix[1:], text
