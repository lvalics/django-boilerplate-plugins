from django.core.management.base import BaseCommand

from apps.session_replay.clicks import extract_finished


class Command(BaseCommand):
    help = "Read the clicks of finished recordings for the heatmap (also run by the extract_clicks beat task)."

    def handle(self, *args, **options):
        self.stdout.write(f"Extracted clicks of {extract_finished()} recordings.")
