from django.core.management.base import BaseCommand

from apps.session_replay.tasks import delete_old_recordings


class Command(BaseCommand):
    help = "Delete session recordings older than SESSION_REPLAY_RETENTION_DAYS (rows and stored files)."

    def handle(self, *args, **options):
        self.stdout.write(f"Deleted {delete_old_recordings()} recordings.")
