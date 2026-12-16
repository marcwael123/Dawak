"""Registration side of the proposed private storage interface."""
import os
from uuid import uuid4

from flask import current_app, request
from werkzeug.exceptions import ServiceUnavailable


MAX_BYTES = 5 * 1024 * 1024


def required():
    bucket = current_app.config.get("S3_BUCKET_NAME", os.getenv("S3_BUCKET_NAME"))
    return bool(bucket or "pharmacy_documents" in current_app.extensions)


def available():
    store = current_app.extensions.get("pharmacy_documents")
    return callable(getattr(store, "put_private", None)) and callable(getattr(store, "delete_version", None))


def read_document(errors):
    files = request.files.getlist("document")
    if set(request.files) != {"document"} or len(files) != 1 or not files[0].filename:
        errors["document"] = "Choose one verification PDF."
        return None
    file = files[0]
    with file.stream:
        data = file.stream.read(MAX_BYTES + 1)
    if (not file.filename.lower().endswith(".pdf") or file.mimetype != "application/pdf"
            or len(data) > MAX_BYTES or not data.startswith(b"%PDF-")
            or not data.rstrip().endswith(b"%%EOF")):
        errors["document"] = "Choose a PDF up to 5 MiB."
        return None
    return data


def upload(data):
    store = current_app.extensions.get("pharmacy_documents")
    key = f"pharmacy-verification/{uuid4().hex}.pdf"
    try:
        version = store.put_private(key, data)
        if (not isinstance(version, str) or version.strip().lower() in ("", "null")
                or version != version.strip() or not version.isprintable()):
            raise ValueError("A versioned upload is required")
    except Exception:
        current_app.logger.error("Reconcile uncertain verification upload key=%s", key)
        raise ServiceUnavailable("Document upload failed. Please try again later.") from None
    return key, version


def undo_upload(key, version):
    try:
        current_app.extensions["pharmacy_documents"].delete_version(key, version)
    except Exception:
        current_app.logger.error("Retry verification cleanup key=%s version=%s", key, version)
