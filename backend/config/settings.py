"""Django settings for the stateless truck-routing API."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / ".env")

# Debug is off unless asked for, so a deployment that loses its settings does
# not start showing debug pages.
DEBUG = os.getenv("DJANGO_DEBUG", "").strip().lower() in {"1", "true", "yes", "on"}

# Vercel sets VERCEL=1. A deployment must bring its own secret; a local run may
# use the fixed development value so that tests need no .env file.
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if os.getenv("VERCEL"):
        raise RuntimeError("DJANGO_SECRET_KEY is required on a deployment")
    SECRET_KEY = "local-development-only-secret-key"

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

ALLOWED_HOSTS = [".vercel.app", "localhost", "127.0.0.1"]

INSTALLED_APPS = ["rest_framework", "planner"]

MIDDLEWARE = [
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "truck-routing-cache",
        # One plan stores a forecast per weather point (up to about 550), next to
        # cached routes and the throttle counters. The default of 300 entries
        # would make every plan evict its own data.
        "OPTIONS": {"MAX_ENTRIES": 10_000},
    }
}

TIME_ZONE = "UTC"
APPEND_SLASH = False

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_THROTTLE_RATES": {
        "plan": "30/min",
        "prepare": "30/min",
        "heatmap": "30/min",
        "suggest": "300/min",
    },
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
