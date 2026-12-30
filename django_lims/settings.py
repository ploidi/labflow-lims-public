"""Local-development settings for the separate Django LIMS."""

import os
import secrets
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parents[1]
DEBUG = os.getenv("LABFLOW_DJANGO_DEBUG", "1") == "1"
SECRET_KEY = os.getenv("LABFLOW_DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set LABFLOW_DJANGO_SECRET_KEY when debug is disabled.")
    SECRET_KEY = secrets.token_urlsafe(48)

ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"]
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_lims.workflow",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "django_lims.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "django_lims.wsgi.application"

if os.getenv("LABFLOW_DJANGO_PG_HOST"):
    database = {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ["LABFLOW_DJANGO_PG_HOST"],
        "PORT": os.getenv("LABFLOW_DJANGO_PG_PORT", "5432"),
        "NAME": os.getenv("LABFLOW_DJANGO_PG_DATABASE", "labflow_django"),
        "USER": os.getenv("LABFLOW_DJANGO_PG_USER", "labflow_django"),
        "PASSWORD": os.getenv("LABFLOW_DJANGO_PG_PASSWORD", ""),
    }
else:
    database = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.getenv("LABFLOW_DJANGO_SQLITE", BASE_DIR / "labflow-django.sqlite3"),
        "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 10},
    }
DATABASES = {"default": database}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
STATIC_URL = "/static/"
LOGIN_URL = "rest_framework:login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "dashboard"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
    "EXCEPTION_HANDLER": "django_lims.workflow.api.workflow_exception_handler",
}
