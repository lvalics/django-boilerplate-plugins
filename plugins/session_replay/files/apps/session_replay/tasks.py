from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from . import conf
from .clicks import extract_finished
from .models import Recording


def delete_old_recordings() -> int:
    """Delete recordings past the retention period, files included. Returns how many."""
    cutoff = timezone.now() - timedelta(days=conf.get("RETENTION_DAYS"))
    count = 0
    # one by one: pre_delete removes the files of each recording
    for recording in Recording.objects.filter(created_at__lt=cutoff).iterator():
        recording.delete()
        count += 1
    return count


@shared_task
def cleanup_old_recordings() -> int:
    return delete_old_recordings()


@shared_task
def extract_clicks() -> int:
    return extract_finished()
