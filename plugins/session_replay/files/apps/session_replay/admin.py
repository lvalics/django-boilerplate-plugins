from django.contrib import admin
from django.db.models import Exists, OuterRef
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from . import heatmap, storage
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


class ViewedFilter(admin.SimpleListFilter):
    title = _("viewed by me")
    parameter_name = "viewed"

    def lookups(self, request, model_admin):
        return [("no", _("not yet")), ("yes", _("viewed"))]

    def queryset(self, request, queryset):
        if self.value() in ("yes", "no"):
            return queryset.filter(is_viewed=self.value() == "yes")
        return queryset


@admin.register(Recording)
class RecordingAdmin(admin.ModelAdmin):
    list_display = [
        "created_at",
        "viewed",
        "play_link",
        "duration",
        "first_path",
        "page_count",
        "device",
        "user",
        "event_count",
    ]
    list_filter = [ViewedFilter, "is_mobile", DurationFilter, HasUserFilter, "created_at", "host"]
    search_fields = ["first_path", "paths", "referrer", "user__email"]
    list_select_related = ["user"]
    date_hierarchy = "created_at"
    readonly_fields = [f.name for f in Recording._meta.fields]
    exclude = ["viewed_by"]
    change_list_template = "admin/session_replay/recording/change_list.html"

    def get_queryset(self, request):
        mine = Recording.objects.filter(pk=OuterRef("pk"), viewed_by=request.user)
        return super().get_queryset(request).annotate(is_viewed=Exists(mine))

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description=_("replay"))
    def play_link(self, obj):
        url = reverse("admin:session_replay_recording_play", args=[obj.pk])
        return format_html(
            '<a class="button sr-play" href="{}" data-events-url="{}">▶ {}</a>',
            url,
            reverse("admin:session_replay_recording_events", args=[obj.pk]),
            _("Play"),
        )

    @admin.display(description=_("viewed"), boolean=True, ordering="is_viewed")
    def viewed(self, obj):
        return obj.is_viewed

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
            path("<uuid:pk>/viewed/", view(require_POST(self.viewed_view)), name="session_replay_recording_viewed"),
            path("heatmap/", view(lambda r: heatmap.page_view(self, r)), name="session_replay_recording_heatmap"),
            path("heatmap/data/", view(lambda r: heatmap.data_view(self, r)), name="session_replay_heatmap_data"),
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
        if not request.GET.get("peek"):  # the heatmap borrows a recording as background without viewing it
            recording.viewed_by.add(request.user)
        return JsonResponse(
            {
                "events": storage.load_events(recording.pk),
                "meta": {
                    "title": str(recording),
                    "started": recording.created_at.isoformat(),
                    "duration": self.duration(recording),
                    "device": str(self.device(recording)),
                    "user": str(recording.user or ""),
                    "referrer": recording.referrer,
                    "paths": recording.paths,
                    "viewedUrl": reverse("admin:session_replay_recording_viewed", args=[recording.pk]),
                },
            }
        )

    def viewed_view(self, request, pk):
        """Mark (viewed=1) or unmark (viewed=0) a recording as viewed by the current admin."""
        recording = get_object_or_404(Recording, pk=pk)
        if not self.has_view_permission(request, recording):
            return self._no_permission()
        if request.POST.get("viewed") == "0":
            recording.viewed_by.remove(request.user)
        else:
            recording.viewed_by.add(request.user)
        return JsonResponse({"viewed": request.POST.get("viewed") != "0"})

    def _no_permission(self):
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied
