"""
Django settings for the Cryptid Films backend.

Values that differ between machines or deployments are read from the
environment (see `.env.example`). Everything else is a project-wide decision
and lives here as a literal.

Docs: https://docs.djangoproject.com/en/6.1/ref/settings/
"""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    DJANGO_CORS_ALLOWED_ORIGINS=(list, ["http://localhost:5173"]),
    DJANGO_CSRF_TRUSTED_ORIGINS=(list, []),
    DJANGO_TIME_ZONE=(str, "Asia/Kathmandu"),
    DJANGO_SQLITE_PATH=(str, "db.sqlite3"),
    DJANGO_CACHE_DIR=(str, ""),
    DJANGO_MEDIA_ROOT=(str, ""),
    # Where the public React site lives. The CMS builds "View on site" links
    # from it, because the two halves are on different domains in production.
    DJANGO_SITE_BASE_URL=(str, "http://localhost:5173"),
    DJANGO_COOKIE_DOMAIN=(str, ""),
    DJANGO_NUM_PROXIES=(int, 0),
)

environ.Env.read_env(BASE_DIR / ".env")


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------

SECRET_KEY = env("DJANGO_SECRET_KEY")

DEBUG = env("DJANGO_DEBUG")

ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")

ROOT_URLCONF = "config.urls"

WSGI_APPLICATION = "config.wsgi.application"

ASGI_APPLICATION = "config.asgi.application"


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------

DJANGO_APPS = [
    # Not "django.contrib.admin": this AppConfig swaps `admin.site` for the
    # branded CMS in core/admin_site.py. Every @admin.register in the project
    # targets `admin.site`, so none of them need to change.
    "core.admin_site.CryptidAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "corsheaders",
    "drf_spectacular",
    # Serves the Swagger UI assets from this project rather than a CDN, so the
    # docs work offline and don't depend on a third party staying up.
    "drf_spectacular_sidecar",
]

LOCAL_APPS = [
    "core",
    "assets",
    "chrome",
    "pages",
    "films",
    "people",
    "services",
    "contact",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # CorsMiddleware goes above CommonMiddleware so CORS headers are attached
    # even to responses CommonMiddleware short-circuits, such as redirects.
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Created in M0; templates/email/ holds the M6 notification bodies.
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
# SQLite in every environment, production included. The WAL journal and a
# non-zero busy timeout are what make that workable once more than one request
# is in flight; without them a second writer fails straight away with
# "database is locked".

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        # Resolved against BASE_DIR so a relative path means the same thing
        # whatever directory the process was started from.
        "NAME": BASE_DIR / env("DJANGO_SQLITE_PATH"),
        "OPTIONS": {
            "init_command": (
                "PRAGMA journal_mode=WAL;"
                "PRAGMA synchronous=NORMAL;"
                "PRAGMA foreign_keys=ON;"
            ),
            "transaction_mode": "IMMEDIATE",
            "timeout": 20,
        },
    }
}


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# ---------------------------------------------------------------------------
# REST framework
# ---------------------------------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticatedOrReadOnly",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "rest_framework.filters.OrderingFilter",
        "rest_framework.filters.SearchFilter",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "600/min",
        # Scoped rates. Only views that set `throttle_scope` are affected.
        "contact": "5/hour",
    },
    # ScopedRateThrottle returns True immediately for any view without a
    # `throttle_scope` (rest_framework/throttling.py), so adding it globally
    # leaves every existing read endpoint untouched and never hits the cache.
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    # Must match the real number of proxies in front of Django. Left unset,
    # api_settings.NUM_PROXIES is None and DRF trusts the whole
    # X-Forwarded-For header verbatim — one forged header per request would
    # defeat the contact throttle entirely. Update this when the hop count
    # changes; it is wrong the moment the nginx layer does.
    "NUM_PROXIES": env.int("DJANGO_NUM_PROXIES"),
    "EXCEPTION_HANDLER": "core.exceptions.json_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

if DEBUG:
    # The browsable API is a development convenience. In production the only
    # client is the React app, which speaks JSON.
    REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"].append(
        "rest_framework.renderers.BrowsableAPIRenderer"
    )


# ---------------------------------------------------------------------------
# API schema and docs (drf-spectacular)
# ---------------------------------------------------------------------------

SPECTACULAR_SETTINGS = {
    "TITLE": "Cryptid Films API",
    "DESCRIPTION": (
        "REST API for the Cryptid Films studio site — films, productions and "
        "everything the public website reads."
    ),
    "VERSION": "0.1.0",
    # The schema endpoint is plumbing, not part of the API being described.
    "SERVE_INCLUDE_SCHEMA": False,
    # Paths are already namespaced; stripping the prefix keeps operation IDs
    # readable ("films_list" rather than "api_films_list").
    "SCHEMA_PATH_PREFIX": "/api",
    # Separate request and response components, so read-only fields don't show
    # up as writable in the "Try it out" payloads.
    "COMPONENT_SPLIT_REQUEST": True,
    "SORT_OPERATIONS": False,
    # Assets come from drf-spectacular-sidecar instead of a CDN.
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
    "SWAGGER_UI_SETTINGS": {
        "persistAuthorization": True,
        "displayRequestDuration": True,
        "filter": True,
    },
    # Docs are open locally and admin-only once DEBUG is off, so deploying
    # doesn't publish the API surface by accident.
    "SERVE_PERMISSIONS": (
        ["rest_framework.permissions.AllowAny"]
        if DEBUG
        else ["rest_framework.permissions.IsAdminUser"]
    ),
}


# ---------------------------------------------------------------------------
# CORS / CSRF
# ---------------------------------------------------------------------------
# The frontend is a separate origin (the Vite dev server locally, its own
# domain in production), so it has to be named explicitly.

CORS_ALLOWED_ORIGINS = env("DJANGO_CORS_ALLOWED_ORIGINS")

CORS_ALLOW_CREDENTIALS = True

CSRF_TRUSTED_ORIGINS = env("DJANGO_CSRF_TRUSTED_ORIGINS") or CORS_ALLOWED_ORIGINS

# The API is deployed at api.cryptidfilms.com while the site is served from
# cryptidfilms.com: cross-ORIGIN but same-SITE, since they share a registrable
# domain. That is the branch where session cookies still work — but only with
# an explicit cookie domain.
#
# Without it the csrftoken cookie is host-scoped to the API, so the browser
# SENDS it on same-site requests yet JavaScript on the site cannot READ it to
# echo in X-CSRFToken. The cookie looks correct and every write still fails.
#
# SameSite stays Lax rather than None: these are same-site requests, so Lax
# does not restrict them and None would weaken the protection for nothing. If
# the frontend ends up on a DIFFERENT registrable domain the requests become
# cross-site, this setting stops helping, and the signed submission token in
# core/signing.py becomes the sole protection on the contact POST — see
# docs/BACKEND_PLAN.md, "Confirmed decisions".
if env("DJANGO_COOKIE_DOMAIN"):
    SESSION_COOKIE_DOMAIN = env("DJANGO_COOKIE_DOMAIN")
    CSRF_COOKIE_DOMAIN = env("DJANGO_COOKIE_DOMAIN")

SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
# The frontend must read this cookie to set the X-CSRFToken header.
CSRF_COOKIE_HTTPONLY = False


# ---------------------------------------------------------------------------
# Internationalization
# ---------------------------------------------------------------------------

LANGUAGE_CODE = "en-us"

TIME_ZONE = env("DJANGO_TIME_ZONE")

USE_I18N = True

USE_TZ = True


# ---------------------------------------------------------------------------
# Static and media files
# ---------------------------------------------------------------------------

# Trailing slash stripped so the CMS can join paths onto it without doubling.
SITE_BASE_URL = env("DJANGO_SITE_BASE_URL").rstrip("/")

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# The CMS stylesheet lives here. Project-level, not inside an app, because it
# restyles django.contrib.admin rather than anything this project owns.
STATICFILES_DIRS = [BASE_DIR / "static"]

MEDIA_URL = "media/"
# Point this at persistent storage outside the deployment directory in
# production, the same way DJANGO_SQLITE_PATH is handled — a redeploy would
# otherwise take the uploaded media with it.
MEDIA_ROOT = Path(env("DJANGO_MEDIA_ROOT")) if env("DJANGO_MEDIA_ROOT") else BASE_DIR / "media"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "django.contrib.staticfiles.storage.ManifestStaticFilesStorage"
        ),
    },
}


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------

# Django 6 takes per-mailer settings in a nested OPTIONS dict with lowercase
# keys; they are the backend's constructor arguments. Sibling keys next to
# BACKEND are not read.
MAILERS = {
    "default": (
        {"BACKEND": "django.core.mail.backends.console.EmailBackend"}
        if DEBUG
        else {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": env("DJANGO_EMAIL_HOST", default="localhost"),
                "port": env.int("DJANGO_EMAIL_PORT", default=587),
                "username": env("DJANGO_EMAIL_USER", default=""),
                "password": env("DJANGO_EMAIL_PASSWORD", default=""),
                "use_tls": env.bool("DJANGO_EMAIL_USE_TLS", default=True),
            },
        }
    ),
}

DEFAULT_FROM_EMAIL = env("DJANGO_DEFAULT_FROM_EMAIL", default="noreply@cryptidfilms.com")


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------
# This exists for throttle state, not for response caching. The default is
# LocMemCache, which is per-process: with N workers a "5/hour" limit becomes
# 5xN/hour, and it resets on every reload. FileBasedCache is shared across
# workers and survives a restart, which is what a rate limit needs to mean
# anything. DatabaseCache is the reasonable alternative if the filesystem is
# not shared — it costs a SQLite write per throttled request.

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": env("DJANGO_CACHE_DIR") or str(BASE_DIR / ".cache"),
        "TIMEOUT": None,
        "OPTIONS": {"MAX_ENTRIES": 10000},
    }
}


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "{levelname} {asctime} {name} {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}


# ---------------------------------------------------------------------------
# Security, applied once DEBUG is off
# ---------------------------------------------------------------------------

if not DEBUG:
    SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
    SECURE_HSTS_SECONDS = env.int("DJANGO_SECURE_HSTS_SECONDS", default=31536000)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
