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
    uploaded.seek(0)
    head = uploaded.read(8)
    uploaded.seek(0)
    if ext == "pdf" and not head.startswith(b"%PDF"):
        raise ValidationError("فایل PDF معتبر نیست.")
    if ext == "docx" and not head.startswith(b"PK"):
        raise ValidationError("فایل DOCX معتبر نیست.")
    if ext in {"jpg", "jpeg", "png"}:
        validate_image_file(uploaded, max_mb=settings.UPLOAD_MAX_DOCUMENT_MB)


def validate_image_file(uploaded, max_mb=None):
    from PIL import Image

    ext = safe_ext(uploaded.name)
    if ext not in settings.UPLOAD_ALLOWED_IMAGE_EXT:
        raise ValidationError("فقط تصاویر JPG و PNG مجاز هستند.")
    max_bytes = (max_mb or settings.UPLOAD_MAX_IMAGE_MB) * 1024 * 1024
    if uploaded.size > max_bytes:
        raise ValidationError(f"حجم تصویر بیش از {max_mb or settings.UPLOAD_MAX_IMAGE_MB} مگابایت است.")
    try:
        uploaded.seek(0)
        Image.open(uploaded).verify()
    except Exception:
        raise ValidationError("فایل تصویری معتبر نیست.")
    finally:
        uploaded.seek(0)