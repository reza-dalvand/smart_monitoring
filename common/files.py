import uuid
from functools import partial
from pathlib import Path

from django.http import FileResponse, Http404


def safe_ext(original_name: str) -> str:
    return Path(original_name).suffix.lower().lstrip(".")[:10]


def _upload_to(prefix: str, instance, filename: str) -> str:
    return f"{prefix}/{uuid.uuid4().hex}.{safe_ext(filename)}"


def private_upload_path(prefix: str):
    return partial(_upload_to, prefix)


def protected_file_response(filefield, filename):
    """دانلود فقط از ویوی مجوزدار؛ فایل خصوصی هرگز عمومی سرو نمی‌شود."""
    if not filefield:
        raise Http404("فایل یافت نشد.")
    resp = FileResponse(filefield.open("rb"), as_attachment=True, filename=filename)
    resp["X-Content-Type-Options"] = "nosniff"
    return resp