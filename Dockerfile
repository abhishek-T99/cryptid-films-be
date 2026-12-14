# syntax=docker/dockerfile:1
#
# Production image for the Cryptid Films API: gunicorn serving config.wsgi.
#   docker compose build web
#   docker compose up -d --wait

# --- Build stage: turn every pinned requirement into a wheel ----------------
FROM python:3.14-slim AS build

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build
COPY requirements.txt .
RUN pip wheel --wheel-dir /wheels -r requirements.txt


# --- Runtime stage: wheels in, no compilers, no pip cache -------------------
FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# An unprivileged user, so a compromise of the app is not root in the container.
RUN groupadd --system app && useradd --system --gid app --home-dir /app app

COPY --from=build /wheels /wheels
RUN pip install --no-index --find-links /wheels /wheels/* && rm -rf /wheels

WORKDIR /app
COPY --chown=app:app . .

# Static files are baked into the image: hashed and pre-compressed for
# WhiteNoise. Settings refuse to import without a secret key and a database
# URL, so throwaway values are passed for this one command only. Nothing
# connects to a database here.
#
# Then: mount points for the media and throttle-cache volumes, owned by the
# app user so a fresh named volume inherits that ownership; and CRLF stripped
# from the entrypoint in case a Windows checkout ignored .gitattributes (a CR
# in the shebang line stops the container from starting at all).
RUN DJANGO_SECRET_KEY=build-only-not-secret \
    DJANGO_DATABASE_URL=postgres://build@localhost/build \
    DJANGO_DEBUG=False \
    python manage.py collectstatic --noinput \
 && mkdir -p /app/media /app/.cache \
 && chown -R app:app /app/media /app/.cache /app/staticfiles \
 && sed -i 's/\r$//' /app/docker/entrypoint.sh \
 && chmod +x /app/docker/entrypoint.sh

USER app

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "/app/docker/healthcheck.py"]

ENTRYPOINT ["/app/docker/entrypoint.sh"]
# Reads ./gunicorn.conf.py automatically.
CMD ["gunicorn", "config.wsgi:application"]
