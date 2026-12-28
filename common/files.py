import uuid
from pathlib import Path


def safe_ext(original_name: str) -> str:
    return Path(original_name).suffix.lower().lstrip(".")[:10]


def private_upload_path(prefix: str):
    """نام‌گذاری امن UUID؛ فایل در MEDIA_ROOT خصوصی (بدون سرو عمومی Nginx)."""
    def _upload(instance, filename):
        return f"{prefix}/{uuid.uuid4().hex}.{safe_ext(filename)}"
    return _upload