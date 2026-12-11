from django.db.models.signals import pre_delete
from django.dispatch import receiver

from . import storage
from .models import Recording


@receiver(pre_delete, sender=Recording)
def delete_recording_files(sender, instance, **kwargs):
    """The events live in file storage, not in the row: remove them whenever a recording is deleted
    (admin, cleanup task, cascade), so no orphan files with personal data stay behind."""
    storage.delete_files(instance.pk)
