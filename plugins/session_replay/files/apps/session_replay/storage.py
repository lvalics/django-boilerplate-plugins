"""Event chunks in file storage: `<prefix><recording id>/<first event ms>-<seq>.json.gz`, each a gzip
JSON list of rrweb events. Files, not database rows, so the recordings stay out of database backups."""

import gzip
import json
import logging

from django.core.files.base import ContentFile
from django.core.files.storage import storages

from . import conf

logger = logging.getLogger(__name__)


def get_storage():
    return storages[conf.get("STORAGE")]


def _dir(recording_id) -> str:
    return f"{conf.get('STORAGE_PREFIX')}{recording_id}"


def _files(recording_id) -> list[str]:
    try:
        return sorted(get_storage().listdir(_dir(recording_id))[1])
    except FileNotFoundError:
        return []


def save_chunk(recording_id, first_ts: int, seq: int, events: list) -> int:
    """Store one chunk; returns the stored size in bytes."""
    data = gzip.compress(json.dumps(events, separators=(",", ":")).encode())
    get_storage().save(f"{_dir(recording_id)}/{first_ts:015d}-{seq:06d}.json.gz", ContentFile(data))
    return len(data)


def load_events(recording_id) -> list:
    """All events of a recording, in time order. A chunk that cannot be read is skipped."""
    storage = get_storage()
    events: list = []
    for name in _files(recording_id):
        try:
            with storage.open(f"{_dir(recording_id)}/{name}") as f:
                events.extend(json.loads(gzip.decompress(f.read())))
        except (OSError, ValueError):
            logger.warning("session_replay: unreadable chunk %s/%s", recording_id, name)
    events.sort(key=lambda e: e.get("timestamp", 0))
    return events


def delete_files(recording_id) -> None:
    storage = get_storage()
    for name in _files(recording_id):
        storage.delete(f"{_dir(recording_id)}/{name}")
