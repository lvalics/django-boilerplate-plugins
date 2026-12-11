from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SessionReplayConfig(AppConfig):
    name = "apps.session_replay"
    label = "session_replay"
    verbose_name = _("Session Replay")
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from . import signals  # noqa: F401
