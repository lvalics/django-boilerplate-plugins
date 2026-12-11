import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Recording(models.Model):
    """One recorded browser session (a tab, across page loads). The rrweb events themselves are
    gzip files in storage, see `storage.py`; this row holds what the admin list needs."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(_("started"), auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(_("last event"), auto_now=True)
    first_ts = models.BigIntegerField(_("first event (browser clock, ms)"), default=0)
    duration_ms = models.PositiveIntegerField(_("duration (ms)"), default=0)
    event_count = models.PositiveIntegerField(_("events"), default=0)
    chunk_count = models.PositiveIntegerField(_("chunks"), default=0)
    size_bytes = models.PositiveBigIntegerField(_("stored size"), default=0)

    host = models.CharField(_("host"), max_length=255, blank=True)
    first_path = models.CharField(_("first page"), max_length=500, blank=True)
    paths = models.JSONField(_("pages"), default=list, blank=True)
    referrer = models.CharField(_("referrer"), max_length=500, blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("user"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="session_recordings",
    )
    user_agent = models.CharField(_("user agent"), max_length=400, blank=True)
    is_mobile = models.BooleanField(_("mobile"), default=False)
    viewport_width = models.PositiveIntegerField(_("viewport width"), default=0)
    viewport_height = models.PositiveIntegerField(_("viewport height"), default=0)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("recording")
        verbose_name_plural = _("recordings")

    def __str__(self) -> str:
        return f"{self.first_path or '/'} ({self.created_at:%Y-%m-%d %H:%M})"
