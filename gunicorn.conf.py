"""Gunicorn settings. Loaded automatically from the working directory.

Every value can be overridden from the environment, so a deploy tunes the
server without rebuilding the image.
"""

import os

bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:8000")

# Sync workers: the API is short, database-bound requests, and the site's
# traffic does not justify async workers. Roughly (2 x cores) + 1 on the box.
workers = int(os.environ.get("GUNICORN_WORKERS", "3"))

# A worker silent for this long is killed and replaced.
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "30"))
graceful_timeout = 30

# Recycle workers now and then, so a slow leak can never grow without bound.
# The jitter stops every worker restarting at the same moment.
max_requests = 1000
max_requests_jitter = 100

# Both logs to stdout/stderr, where `docker compose logs` reads them.
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOG_LEVEL", "info")

# Which upstream addresses may set X-Forwarded-Proto and friends. Gunicorn's
# default trusts only localhost. Once a reverse proxy sits in front, set this
# to the proxy's address (and DJANGO_NUM_PROXIES to 1).
forwarded_allow_ips = os.environ.get("GUNICORN_FORWARDED_ALLOW_IPS", "127.0.0.1,::1")

# Gunicorn 27's runtime control socket (for `gunicornc`). Unused here, and it
# would need a writable /app, which the unprivileged app user deliberately
# does not have.
control_socket_disable = True
