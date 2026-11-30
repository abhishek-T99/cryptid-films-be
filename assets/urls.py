"""No public endpoints: assets are embedded in other payloads, never listed.

`app_name` is set regardless, because config/urls.py mounts the api namespace
and every reverse() in the project is namespaced ("api:core:health"). An app
added later without it breaks reverse() for its own views in a way that only
shows up at call time.
"""

app_name = "assets"

urlpatterns = []
