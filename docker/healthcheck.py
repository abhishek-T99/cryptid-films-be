"""Container health check: GET /api/health/, which also checks the database.

Standard library only, since the slim image has no curl. The request names a
host from DJANGO_ALLOWED_HOSTS and claims HTTPS, so it passes ALLOWED_HOSTS
and is not redirected once DEBUG is off and SECURE_SSL_REDIRECT is on.
"""

import os
import sys
import urllib.request

host = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost").split(",")[0].strip()
host = host.lstrip(".") or "localhost"

request = urllib.request.Request(
    "http://127.0.0.1:8000/api/health/",
    headers={"Host": host, "X-Forwarded-Proto": "https"},
)

try:
    with urllib.request.urlopen(request, timeout=4) as response:
        sys.exit(0 if response.status == 200 else 1)
except Exception:
    sys.exit(1)
