
import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured
from botocore.config import Config


BASE_DIR = Path(__file__).resolve().parent.parent

# Load local .env. On Vercel, environment variables are supplied
# by the Vercel project settings.
load_dotenv(BASE_DIR / ".env")


# ============================================================
# ENVIRONMENT
# ============================================================

DEBUG = os.environ.get("DJANGO_DEBUG", "False").lower() == "true"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")

if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY is required.")


# ============================================================
# HOSTS AND CSRF
# ============================================================

ALLOWED_HOSTS = [
    "127.0.0.1",
    "localhost",
    "mid-hackathon-project-iris.vercel.app",
]

vercel_url = os.environ.get("VERCEL_URL")
if vercel_url:
    ALLOWED_HOSTS.append(vercel_url)

extra_hosts = os.environ.get("DJANGO_ALLOWED_HOSTS", "")
ALLOWED_HOSTS.extend(
    host.strip()
    for host in extra_hosts.split(",")
    if host.strip()
)

CSRF_TRUSTED_ORIGINS = [
    "https://mid-hackathon-project-iris.vercel.app",
]

extra_origins = os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "")
CSRF_TRUSTED_ORIGINS.extend(
    origin.strip()
    for origin in extra_origins.split(",")
    if origin.strip()
)


# ============================================================
# APPLICATIONS
# ============================================================

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "iris",
]


# ============================================================
# MIDDLEWARE
# ============================================================

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "iris.authentication.middleware.SupabaseSessionMiddleware",
]


# ============================================================
# URLS AND TEMPLATES
# ============================================================

ROOT_URLCONF = "iris_project.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.contrib.auth.context_processors.auth",
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "iris_project.wsgi.application"


# ============================================================
# DATABASE - SUPABASE POSTGRESQL
# ============================================================

DATABASE_URL = os.environ.get("DATABASE_URL")

if not DATABASE_URL:
    raise ImproperlyConfigured(
        "DATABASE_URL is required. Configure Supabase PostgreSQL."
    )

DATABASES = {
    "default": dj_database_url.parse(
        DATABASE_URL,
        conn_max_age=0,
        ssl_require=True,
    )
}


# ============================================================
# STORAGE - SUPABASE PRIVATE STORAGE
# ============================================================

SUPABASE_S3_ENDPOINT = os.environ.get("SUPABASE_S3_ENDPOINT")
SUPABASE_S3_REGION = os.environ.get("SUPABASE_S3_REGION")
SUPABASE_S3_ACCESS_KEY_ID = os.environ.get(
    "SUPABASE_S3_ACCESS_KEY_ID"
)
SUPABASE_S3_SECRET_ACCESS_KEY = os.environ.get(
    "SUPABASE_S3_SECRET_ACCESS_KEY"
)
SUPABASE_STORAGE_BUCKET = os.environ.get(
    "SUPABASE_STORAGE_BUCKET",
    "iris-evidence",
)

required_storage_settings = {
    "SUPABASE_S3_ENDPOINT": SUPABASE_S3_ENDPOINT,
    "SUPABASE_S3_REGION": SUPABASE_S3_REGION,
    "SUPABASE_S3_ACCESS_KEY_ID": SUPABASE_S3_ACCESS_KEY_ID,
    "SUPABASE_S3_SECRET_ACCESS_KEY": SUPABASE_S3_SECRET_ACCESS_KEY,
}

missing_storage_settings = [
    name
    for name, value in required_storage_settings.items()
    if not value
]

if missing_storage_settings:
    raise ImproperlyConfigured(
        "Missing Supabase Storage settings: "
        + ", ".join(missing_storage_settings)
    )

STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "access_key": SUPABASE_S3_ACCESS_KEY_ID,
            "secret_key": SUPABASE_S3_SECRET_ACCESS_KEY,
            "bucket_name": SUPABASE_STORAGE_BUCKET,
            "endpoint_url": SUPABASE_S3_ENDPOINT,
            "region_name": SUPABASE_S3_REGION,
            "use_ssl": True,
            "default_acl": None,
            "querystring_auth": True,
            "querystring_expire": 300,
            "file_overwrite": False,
            "signature_version": "s3v4",
            "client_config": Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
            ),
            "object_parameters": {
                "CacheControl": "no-store",
            },
        },
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

# Default storage is Supabase, not local disk.
# MEDIA_ROOT is retained for compatibility only.
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "private_media"


# ============================================================
# STATIC FILES
# ============================================================

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = []


# ============================================================
# INTERNATIONALIZATION
# ============================================================

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True


# ============================================================
# SECURITY
# ============================================================

SECURE_PROXY_SSL_HEADER = (
    "HTTP_X_FORWARDED_PROTO",
    "https",
)
LOGIN_URL = "login"
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "")
SUPABASE_JWT_AUDIENCE = os.environ.get(
    "SUPABASE_JWT_AUDIENCE",
    "authenticated",
)
SUPABASE_JWT_ISSUER = os.environ.get(
    "SUPABASE_JWT_ISSUER",
    f"{SUPABASE_URL}/auth/v1" if SUPABASE_URL else "",
)
SUPABASE_JWKS_CACHE_SECONDS = 3600
SUPABASE_JWT_LEEWAY_SECONDS = int(
    os.environ.get("SUPABASE_JWT_LEEWAY_SECONDS", "60")
)
RAG_ENABLED = os.environ.get("RAG_ENABLED", "False").lower() == "true"
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_FALLBACK_MODEL = os.environ.get(
    "GROQ_FALLBACK_MODEL",
    "openai/gpt-oss-20b",
)
HF_TOKEN = os.environ.get("HF_TOKEN", "")
RAG_EMBEDDING_PROVIDER = os.environ.get(
    "RAG_EMBEDDING_PROVIDER",
    "local",
)
RAG_EMBEDDING_MODEL = os.environ.get(
    "RAG_EMBEDDING_MODEL",
    (
        "iris-hash-384-v1"
        if RAG_EMBEDDING_PROVIDER == "local"
        else "sentence-transformers/all-MiniLM-L6-v2"
    ),
)
RAG_EMBEDDING_DIMENSIONS = int(
    os.environ.get("RAG_EMBEDDING_DIMENSIONS", "384")
)
RAG_TOP_K = int(os.environ.get("RAG_TOP_K", "5"))
RAG_CHUNK_SIZE = int(os.environ.get("RAG_CHUNK_SIZE", "1000"))
RAG_CHUNK_OVERLAP = int(os.environ.get("RAG_CHUNK_OVERLAP", "150"))
RAG_MAX_CHUNKS_PER_DOCUMENT = int(
    os.environ.get("RAG_MAX_CHUNKS_PER_DOCUMENT", "250")
)
RAG_CHUNKS_PER_REQUEST = int(
    os.environ.get("RAG_CHUNKS_PER_REQUEST", "8")
)
IRIS_CHAT_MAX_MESSAGE_CHARS = int(
    os.environ.get("IRIS_CHAT_MAX_MESSAGE_CHARS", "2000")
)
IRIS_CHAT_MAX_CONTEXT_CHARS = int(
    os.environ.get("IRIS_CHAT_MAX_CONTEXT_CHARS", "18000")
)
IRIS_CHAT_MAX_PROMPT_CHARS = int(
    os.environ.get("IRIS_CHAT_MAX_PROMPT_CHARS", "12000")
)
IRIS_CHAT_REQUEST_TIMEOUT_SECONDS = int(
    os.environ.get("IRIS_CHAT_REQUEST_TIMEOUT_SECONDS", "30")
)

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"


# ============================================================
# FILE UPLOAD LIMITS
# ============================================================

FILE_UPLOAD_MAX_MEMORY_SIZE = 11 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024

MAX_LOG_BYTES = 5 * 1024 * 1024
MAX_LOG_RECORDS = 50000
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024

ALLOWED_EVIDENCE_EXTENSIONS = {
    "txt",
    "log",
    "csv",
    "json",
    "pdf",
    "png",
    "jpg",
    "jpeg",
    "zip",
    "docx",
    "xlsx",
    "pcap",
    "evtx",
}


# ============================================================
# IRIS APPLICATION SETTINGS
# ============================================================

ANALYST_NAME = "Demo Analyst (simulated)"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
