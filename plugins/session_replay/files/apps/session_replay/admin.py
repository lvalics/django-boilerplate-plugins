from django.contrib import admin
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from . import storage
from .models import Recording


class DurationFilter(admin.SimpleListFilter):
    title = _("duration")
    parameter_name = "duration"
    BUCKETS = {"short": (0, 30), "medium": (30, 180), "long": (180, None)}

    def lookups(self, request, model_admin):
        return [
            ("short", _("under 30 seconds")),
            ("medium", _("30 seconds to 3 minutes")),
            ("long", _("over 3 minutes")),
        ]

    def queryset(self, request, queryset):
        bucket = self.BUCKETS.get(self.value())
        if not bucket:
            return queryset
        low, high = bucket
        queryset = queryset.filter(duration_ms__gte=low * 1000)
        return queryset.filter(duration_ms__lt=high * 1000) if high else queryset


class HasUserFilter(admin.SimpleListFilter):
    title = _("account")
    parameter_name = "has_user"

    def lookups(self, request, model_admin):
        return [("yes", _("logged in")), ("no", _("anonymous"))]

    def queryset(self, request, queryset):
        if self.value() in ("yes", "no"):
            return queryset.filter(user__isnull=self.value() == "no")
        return queryset


@admin.register(Recording)
class RecordingAdmin(admin.ModelAdmin):
    list_display = ["created_at", "play_link", "duration", "first_path", "page_count", "device", "user", "event_count"]
    list_filter = ["is_mobile", DurationFilter, HasUserFilter, "created_at", "host"]
    search_fields = ["first_path", "paths", "referrer", "user__email"]
    list_select_related = ["user"]
    date_hierarchy = "created_at"
    readonly_fields = [f.name for f in Recording._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description=_("replay"))
    def play_link(self, obj):
        url = reverse("admin:session_replay_recording_play", args=[obj.pk])
        return format_html('<a class="button" href="{}">▶ {}</a>', url, _("Play"))

    @admin.display(description=_("duration"), ordering="duration_ms")
    def duration(self, obj):
        seconds = obj.duration_ms // 1000
        return f"{seconds // 60}:{seconds % 60:02d}"

    @admin.display(description=_("pages"))
    def page_count(self, obj):
        return len(obj.paths)

    @admin.display(description=_("device"), ordering="is_mobile")
    def device(self, obj):
        kind = _("mobile") if obj.is_mobile else _("desktop")
        return f"{kind} {obj.viewport_width}×{obj.viewport_height}"

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path("<uuid:pk>/play/", view(self.play_view), name="session_replay_recording_play"),
            path("<uuid:pk>/events/", view(self.events_view), name="session_replay_recording_events"),
            *super().get_urls(),
        ]

    def play_view(self, request, pk):
        recording = get_object_or_404(Recording, pk=pk)
        if not self.has_view_permission(request, recording):
            return self._no_permission()
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": str(recording),
            "recording": recording,
            "duration": self.duration(recording),
            "device": self.device(recording),
        }
        return render(request, "admin/session_replay/recording/play.html", context)

    def events_view(self, request, pk):
        recording = get_object_or_404(Recording, pk=pk)
        if not self.has_view_permission(request, recording):
            return self._no_permission()
        return JsonResponse({"events": storage.load_events(recording.pk)})

    def _no_permission(self):
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied
