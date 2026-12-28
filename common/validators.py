from django.conf import settings
from django.core.exceptions import ValidationError

from common.files import safe_ext


def validate_document(uploaded):
    ext = safe_ext(uploaded.name)
    if ext not in settings.UPLOAD_ALLOWED_DOCUMENT_EXT:
        raise ValidationError("فرمت فایل مجاز نیست. (PDF, JPG, PNG, DOCX, TXT)")
    max_bytes = settings.UPLOAD_MAX_DOCUMENT_MB * 1024 * 1024
    if uploaded.size > max_bytes:
        raise ValidationError(f"حجم فایل بیش از {settings.UPLOAD_MAX_DOCUMENT_MB} مگابایت است.")
    if ext in {"jpg", "jpeg", "png"}:
        validate_image_file(uploaded, max_mb=settings.UPLOAD_MAX_DOCUMENT_MB)


def validate_image_file(uploaded, max_mb=None):
    """علاوه بر پسوند/حجم، تصویر واقعاً باز و verify می‌شود (ضد فایل جعلی)."""
    from PIL import Image

    ext = safe_ext(uploaded.name)
    if ext not in settings.UPLOAD_ALLOWED_IMAGE_EXT:
        raise ValidationError("فقط تصاویر JPG و PNG مجاز هستند.")
    max_bytes = (max_mb or settings.UPLOAD_MAX_IMAGE_MB) * 1024 * 1024
    if uploaded.size > max_bytes:
        raise ValidationError(f"حجم تصویر بیش از {max_mb or settings.UPLOAD_MAX_IMAGE_MB} مگابایت است.")
    try:
        uploaded.seek(0)
        img = Image.open(uploaded)
        img.verify()
    except Exception:
        raise ValidationError("فایل تصویری معتبر نیست.")
    finally:
        uploaded.seek(0)