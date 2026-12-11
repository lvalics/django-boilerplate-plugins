"""Settings of the plugin. Every value can be overridden in settings.py as SESSION_REPLAY_<NAME>."""

from django.conf import settings

DEFAULTS = {
    # Master switch. Off: the template tag renders nothing and the ingest endpoint answers 404.
    "ENABLED": False,
    # Share of browser sessions that are recorded, 0.0 to 1.0. Decided once per tab, in the browser.
    "SAMPLE_RATE": 1.0,
    # Path prefixes to record; a rule ending in "$" matches that exact path ("/$" is the home page).
    # Empty list: every page the tag is on.
    "PATHS": [],
    # Path prefixes never recorded, even when they match PATHS.
    "EXCLUDE_PATHS": ["/admin/", "/accounts/"],
    # Elements replaced by an empty box of the same size (photos, avatars, videos, anything personal).
    "BLOCK_SELECTOR": ".rr-block, [data-replay-block]",
    # Elements whose text is replaced by asterisks. Form inputs are always masked.
    "MASK_TEXT_SELECTOR": "[data-replay-mask]",
    # Category name for orestbida/cookieconsent: the script then runs only after the visitor accepts it.
    # Empty string: the script is a plain <script> and consent is the project's job.
    "CONSENT_CATEGORY": "",
    # Alias in settings.STORAGES where the event chunks are written. Use a private storage.
    "STORAGE": "default",
    "STORAGE_PREFIX": "session_replay/",
    # Recordings older than this are deleted by the cleanup task / command.
    "RETENTION_DAYS": 30,
    # A recording stops after this many seconds or chunks; the browser starts a new one afterwards.
    "MAX_DURATION": 1800,
    "MAX_CHUNKS": 400,
    # Largest request body accepted (compressed) and largest chunk after decompression, in bytes.
    "MAX_BODY_BYTES": 2 * 1024 * 1024,
    "MAX_CHUNK_BYTES": 16 * 1024 * 1024,
    # New recordings allowed per client IP per hour (the IP is used for this counter only, never stored).
    "MAX_RECORDINGS_PER_IP_HOUR": 30,
}


def get(name: str):
    return getattr(settings, f"SESSION_REPLAY_{name}", DEFAULTS[name])
