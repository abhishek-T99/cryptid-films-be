from django.apps import AppConfig


class ChromeConfig(AppConfig):
    name = "chrome"
    verbose_name = "Site chrome"

    def ready(self):
        # Connects the ETag version bump. Imported here, not at module scope,
        # because the app registry is not ready at import time.
        from chrome import signals  # noqa: F401
