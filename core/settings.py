"""Django settings — env-driven. هویت عملیاتی پروژه قبلی حفظ شده است."""
from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(name: str, default: str = "0") -> bool:
    return os.getenv(name, default) == "1"


SECRET_KEY = os.getenv("SECRET_KEY", "django-insecure-dev-only-key-change-in-production")
DEBUG = _env_bool("DEBUG", "1")
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    "common",
    "accounts",
    "classrooms",
    "assignments",
    "examinations",
    "grading",
    "ai_grading",
    "attendance",
    "face",                      # ← اضافه شود
    "dashboard",

    "django_bootstrap5",
]

# ── face (اختیاری/کمکی) ──
FACE_ENABLED = _env_bool("FACE_ENABLED", "0")
FACE_MOCK = _env_bool("FACE_MOCK", "0")
FACE_MATCH_THRESHOLD = float(os.getenv("FACE_MATCH_THRESHOLD", "0.45"))
FACE_MODEL_NAME = os.getenv("FACE_MODEL_NAME", "buffalo_l")
FACE_MODEL_ROOT = os.getenv("FACE_MODEL_ROOT", str(BASE_DIR / "models"))


MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "accounts.middleware.ForcePasswordChangeMiddleware",
    "classrooms.middleware.StudentOnboardingMiddleware",
]

ROOT_URLCONF = "core.urls"
AUTH_USER_MODEL = "accounts.User"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.debug",
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

WSGI_APPLICATION = "core.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.getenv("SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
        "OPTIONS": {
            "timeout": 30,
            "transaction_mode": "IMMEDIATE",
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fa-ir"
TIME_ZONE = "Asia/Tehran"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
# فایل‌ها خصوصی‌اند: MEDIA_URL عمومی سرو نمی‌شود؛ دانلود فقط از ویوی مجوزدار.
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", str(BASE_DIR / "media")))

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "dashboard:home"
LOGOUT_REDIRECT_URL = "accounts:login"

SESSION_COOKIE_AGE = 60 * 60 * 12          # ۱۲ ساعت
SESSION_SAVE_EVERY_REQUEST = True

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = _env_bool("SECURE_SSL_REDIRECT", "0")   # SSL روی Nginx خاتمه می‌یابد
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "0"))
    X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

# ── محدودیت تلاش ورود ──
LOGIN_THROTTLE = {"MAX_FAILURES": 5, "WINDOW_SECONDS": 900, "LOCKOUT_SECONDS": 900}

# ── آپلود فایل (اعتبارسنجی سمت سرور) ──
UPLOAD_MAX_DOCUMENT_MB = int(os.getenv("UPLOAD_MAX_DOCUMENT_MB", "10"))
UPLOAD_MAX_IMAGE_MB = int(os.getenv("UPLOAD_MAX_IMAGE_MB", "5"))
UPLOAD_ALLOWED_DOCUMENT_EXT = {"pdf", "jpg", "jpeg", "png", "docx", "txt", "md"}
UPLOAD_ALLOWED_IMAGE_EXT = {"jpg", "jpeg", "png"}
DATA_UPLOAD_MAX_MEMORY_SIZE = 25 * 1024 * 1024
FILE_UPLOAD_PERMISSIONS = 0o640
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o750

# ── AI: فقط تصحیح تشریحی آزمون (کلید فقط از env — حفظ سرویس قبلی) ──
AI_ESSAY_GRADING = {
    "API_KEY": os.getenv("GAPGPT_API_KEY", ""),
    "BASE_URL": os.getenv("AI_BASE_URL", "https://api.gapgpt.app/v1"),
    "MODEL": os.getenv("AI_MODEL", "gapgpt-gemma-26b-a4b"),
    "MAX_TOKENS": 2048,
    "TEMPERATURE": 0.2,
    "TIMEOUT": 90,
    "MAX_RETRIES": 2,
    "RETRY_DELAY": 2,
    "MAX_GRADING_ATTEMPTS": 3,
    "MOCK": _env_bool("AI_MOCK", "0"),        # برای CI/تست
    "AUTO_APPLY": _env_bool("AI_AUTO_APPLY", "1"),
    "PROVIDER": os.getenv("AI_PROVIDER", "gapgpt"),
}
AI_RATE_LIMIT = {"REQUESTS_PER_MINUTE": 10, "REQUESTS_PER_HOUR": 100}


FACE_ENABLED = _env_bool("FACE_ENABLED", "0")
FACE_MOCK = _env_bool("FACE_MOCK", "0")
FACE_MATCH_THRESHOLD = float(os.getenv("FACE_MATCH_THRESHOLD", "0.45"))
FACE_MODEL_NAME = os.getenv("FACE_MODEL_NAME", "buffalo_l")
FACE_MODEL_ROOT = os.getenv("FACE_MODEL_ROOT", str(BASE_DIR / "models"))