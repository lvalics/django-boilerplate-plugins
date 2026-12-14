"""Clicks for the heatmap, read from the rrweb events of finished recordings.

rrweb gives a click in viewport coordinates; the page offset comes from the latest scroll event of the
document node. The page (path) and the viewport width come from the Meta and ViewportResize events."""

from datetime import timedelta
from urllib.parse import urlsplit

from django.db import transaction
from django.utils import timezone

from . import conf, storage
from .models import Click, Recording

# rrweb event and source numbers
FULL_SNAPSHOT, INCREMENTAL, META = 2, 3, 4
MOUSE_INTERACTION, SCROLL, VIEWPORT_RESIZE = 2, 3, 4
CLICK = 2


def clicks_from_events(events: list, fallback_width: int) -> list[dict]:
    """[{path, x (0..1), y (page px), timestamp}] for every click in an rrweb event stream."""
    path, width, doc_id, scroll_y = "", fallback_width, None, 0
    clicks = []
    for event in events:
        kind, data = event.get("type"), event.get("data") or {}
        if kind == META:
            path = urlsplit(str(data.get("href") or "")).path
            width = data.get("width") or width
        elif kind == FULL_SNAPSHOT:
            doc_id = (data.get("node") or {}).get("id")
            scroll_y = (data.get("initialOffset") or {}).get("top") or 0
        elif kind == INCREMENTAL:
            source = data.get("source")
            if source == SCROLL and data.get("id") == doc_id:
                scroll_y = data.get("y") or 0
            elif source == VIEWPORT_RESIZE:
                width = data.get("width") or width
            elif source == MOUSE_INTERACTION and data.get("type") == CLICK and path and width:
                x, y = data.get("x"), data.get("y")
                if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                    clicks.append(
                        {
                            "path": path[:500],
                            "x": min(max(x / width, 0.0), 1.0),
                            "y": max(int(y + scroll_y), 0),
                            "timestamp": event.get("timestamp") or 0,
                        }
                    )
    return clicks


def extract_recording(recording: Recording) -> int:
    """Replace the stored clicks of one recording with those read from its events. Returns how many."""
    found = clicks_from_events(storage.load_events(recording.pk), recording.viewport_width)
    with transaction.atomic():
        recording.clicks.all().delete()
        Click.objects.bulk_create(Click(recording=recording, is_mobile=recording.is_mobile, **c) for c in found)
        Recording.objects.filter(pk=recording.pk).update(clicks_extracted=True)
    return len(found)


def extract_finished() -> int:
    """Extract the clicks of every recording that can no longer grow. Returns how many recordings."""
    cutoff = timezone.now() - timedelta(seconds=conf.get("MAX_DURATION") + 600)
    pending = Recording.objects.filter(clicks_extracted=False, created_at__lt=cutoff)
    count = 0
    for recording in pending.iterator():
        extract_recording(recording)
        count += 1
    return count
