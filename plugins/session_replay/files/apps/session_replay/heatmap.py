"""Admin click heatmap: the clicks of one page, drawn over that page as one recording showed it."""

from django.db.models import Count, Min, Q
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse

from .models import Click

MAX_POINTS = 20000


def _filters(request) -> tuple[str, bool]:
    return request.GET.get("path", ""), request.GET.get("device") == "mobile"


def page_view(model_admin, request):
    """Pages with their click counts; with ?path=&device= also the heatmap of that page."""
    if not model_admin.has_view_permission(request):
        return model_admin._no_permission()
    path, mobile = _filters(request)
    pages = (
        Click.objects.values("path")
        .annotate(
            desktop=Count("id", filter=Q(is_mobile=False)),
            mobile=Count("id", filter=Q(is_mobile=True)),
            total=Count("id"),
        )
        .order_by("-total")[:200]
    )
    context = {
        **model_admin.admin_site.each_context(request),
        "opts": model_admin.model._meta,
        "title": "Heatmap",
        "pages": pages,
        "path": path,
        "device": "mobile" if mobile else "desktop",
    }
    return render(request, "admin/session_replay/recording/heatmap.html", context)


def data_view(model_admin, request):
    """{points: [[x share, y px], ...], background: {eventsUrl, at, width}} for one page and device."""
    if not model_admin.has_view_permission(request):
        return model_admin._no_permission()
    path, mobile = _filters(request)
    clicks = Click.objects.filter(path=path, is_mobile=mobile)
    points = list(clicks.values_list("x", "y")[:MAX_POINTS])
    # the background: the newest recording with clicks on this page, frozen just before its first click there
    shown = (
        clicks.values("recording", "recording__viewport_width")
        .annotate(at=Min("timestamp"))
        .order_by("-recording__created_at")
        .first()
    )
    background = None
    if shown:
        background = {
            "eventsUrl": reverse("admin:session_replay_recording_events", args=[shown["recording"]]) + "?peek=1",
            "at": shown["at"],
            "width": shown["recording__viewport_width"] or (390 if mobile else 1280),
        }
    return JsonResponse({"points": points, "background": background})
