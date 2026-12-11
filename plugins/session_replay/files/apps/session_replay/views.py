import json
import logging
import re
import uuid
import zlib
from urllib.parse import urlsplit

from django.core.cache import cache
from django.db import transaction
from django.http import Http404, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import conf, storage
from .models import Recording

logger = logging.getLogger(__name__)

BOT_RE = re.compile(r"bot|crawl|spider|slurp|headless|lighthouse|preview|monitor|pingdom", re.IGNORECASE)
MOBILE_RE = re.compile(r"Mobi|Android|iPhone|iPad", re.IGNORECASE)
MAX_PATHS = 50


def _same_origin(request) -> bool:
    """The endpoint takes no CSRF token (sendBeacon cannot send one), so it accepts only posts whose
    Origin (or Referer) is the site itself."""
    source = request.headers.get("Origin") or request.headers.get("Referer") or ""
    return bool(source) and urlsplit(source).netloc == request.get_host()


def _client_ip(request) -> str:
    forwarded = request.headers.get("CF-Connecting-IP") or request.headers.get("X-Forwarded-For", "")
    return forwarded.split(",")[0].strip() or request.META.get("REMOTE_ADDR", "")


def _read_payload(request) -> dict:
    body = request.body
    if len(body) > conf.get("MAX_BODY_BYTES"):
        raise ValueError("body too large")
    if request.headers.get("X-Replay-Encoding") == "gzip":
        inflater = zlib.decompressobj(wbits=31)
        body = inflater.decompress(body, conf.get("MAX_CHUNK_BYTES"))
        if inflater.unconsumed_tail:
            raise ValueError("chunk too large")
    payload = json.loads(body)
    events = payload["events"]
    if not isinstance(events, list) or not events:
        raise ValueError("no events")
    for event in (events[0], events[-1]):
        if not isinstance(event.get("timestamp"), int) or not isinstance(event.get("type"), int):
            raise TypeError("not rrweb events")
    payload["id"] = uuid.UUID(str(payload["id"]))
    payload["seq"] = int(payload.get("seq", 0))
    return payload


def _new_recording_allowed(request) -> bool:
    limit = conf.get("MAX_RECORDINGS_PER_IP_HOUR")
    key = f"session_replay:new:{_client_ip(request)}"
    cache.add(key, 0, 3600)
    try:
        return cache.incr(key) <= limit
    except ValueError:  # the key expired between add and incr
        return True


@csrf_exempt
@require_POST
def ingest(request):
    """Receives one chunk of rrweb events from `replay.js`.
    204 stored · 400 bad payload · 403 foreign origin · 410 recording is full, stop · 429 too many recordings."""
    if not conf.get("ENABLED"):
        raise Http404
    if not _same_origin(request):
        return HttpResponse(status=403)
    user_agent = request.headers.get("User-Agent", "")
    if not user_agent or BOT_RE.search(user_agent):
        return HttpResponse(status=204)
    try:
        payload = _read_payload(request)
    except (KeyError, TypeError, ValueError, AttributeError, zlib.error):
        return HttpResponse(status=400)

    events = payload["events"]
    first_ts, last_ts = events[0]["timestamp"], events[-1]["timestamp"]
    path = str(payload.get("path") or "")[:500]
    user = request.user if request.user.is_authenticated else None

    with transaction.atomic():
        recording = Recording.objects.select_for_update().filter(pk=payload["id"]).first()
        if recording is None:
            if not _new_recording_allowed(request):
                return HttpResponse(status=429)
            # Two first chunks can arrive together (a flush and the beacon on leave): the loser of the insert
            # takes the row the other request made.
            Recording.objects.get_or_create(
                pk=payload["id"],
                defaults={
                    "first_ts": first_ts,
                    "host": request.get_host()[:255],
                    "first_path": path,
                    "referrer": str(payload.get("ref") or "")[:500],
                    "user_agent": user_agent[:400],
                    "is_mobile": bool(MOBILE_RE.search(user_agent)),
                    "viewport_width": max(0, min(int(payload.get("w") or 0), 100000)),
                    "viewport_height": max(0, min(int(payload.get("h") or 0), 100000)),
                },
            )
            recording = Recording.objects.select_for_update().get(pk=payload["id"])
        elif (
            recording.chunk_count >= conf.get("MAX_CHUNKS")
            or last_ts - recording.first_ts > conf.get("MAX_DURATION") * 1000
        ):
            return HttpResponse(status=410)

        size = storage.save_chunk(recording.pk, first_ts, payload["seq"], events)
        recording.chunk_count += 1
        recording.event_count += len(events)
        recording.size_bytes += size
        recording.duration_ms = max(recording.duration_ms, last_ts - recording.first_ts, 0)
        if path and path not in recording.paths and len(recording.paths) < MAX_PATHS:
            recording.paths = [*recording.paths, path]
        if user and recording.user_id is None:
            recording.user = user
        recording.save()
    return HttpResponse(status=204)
