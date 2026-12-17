import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "").strip()
if not SECRET_KEY:
    raise RuntimeError(
        "DJANGO_SECRET_KEY is required (set it in the environment or .env; "
        "see .env.sample). Refusing to start with an insecure default."
    )
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = [host for host in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",") if host]
ROOT_URLCONF = "backend.urls"
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "backend.remote_access.RemoteAccessMiddleware",
]
INSTALLED_APPS = ["backend.spector.apps.SpectorConfig"]
TEMPLATES = []
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "America/Sao_Paulo"
LANGUAGE_CODE = "pt-br"
STATIC_URL = "/static/"
