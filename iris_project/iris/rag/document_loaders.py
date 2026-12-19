import csv
import io
import json
from pathlib import Path

from django.core.files.storage import default_storage
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from botocore.exceptions import BotoCoreError, ClientError


SUPPORTED_TEXT_EXTENSIONS = {"txt", "log", "csv", "json", "pdf"}
MAX_EXTRACTED_TEXT_CHARS = 250_000


def extract_evidence_text(evidence):
    extension = Path(evidence.original_filename).suffix.lower().lstrip(".")
    if extension not in SUPPORTED_TEXT_EXTENSIONS:
        return "", "unsupported"
    try:
        with default_storage.open(evidence.stored_name, "rb") as source_file:
            data = source_file.read(evidence.size_bytes + 1)
    except (OSError, BotoCoreError, ClientError):
        return "", "unavailable"
    if len(data) > evidence.size_bytes:
        return "", "invalid_size"
    if extension == "pdf":
        try:
            reader = PdfReader(io.BytesIO(data), strict=True)
            if reader.is_encrypted:
                return "", "encrypted_pdf"
            pages = [page.extract_text() or "" for page in reader.pages]
            text = "\n".join(pages)
        except (PdfReadError, ValueError, OSError):
            return "", "invalid_pdf"
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return "", "invalid_text_encoding"
        if extension == "json":
            try:
                text = json.dumps(
                    json.loads(text),
                    ensure_ascii=False,
                    indent=2,
                )
            except json.JSONDecodeError:
                return "", "invalid_json"
        elif extension == "csv":
            try:
                rows = list(csv.reader(io.StringIO(text)))
                text = "\n".join(" | ".join(row) for row in rows)
            except csv.Error:
                return "", "invalid_csv"
    return text[:MAX_EXTRACTED_TEXT_CHARS], ""
