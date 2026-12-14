import gzip
import json
import uuid
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.template import Context, Template
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.session_replay import storage
from apps.session_replay.clicks import clicks_from_events, extract_finished
from apps.session_replay.models import Click, Recording
from apps.session_replay.tasks import delete_old_recordings

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile/15E148 Safari/604.1"


def events(start=1_000_000, count=3):
    return [{"type": 3, "timestamp": start + i * 1000, "data": {}} for i in range(count)]


@override_settings(
    SESSION_REPLAY_ENABLED=True,
    SESSION_REPLAY_STORAGE="default",
    STORAGES=STORAGES,
    CACHES=CACHES,
    ALLOWED_HOSTS=["testserver"],
)
class IngestTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("session_replay:ingest")
        self.rid = str(uuid.uuid4())

    def post(self, payload=None, **extra):
        payload = payload or {"id": self.rid, "seq": 0, "path": "/pricing/", "w": 390, "h": 800, "events": events()}
        headers = {"HTTP_ORIGIN": "http://testserver", "HTTP_USER_AGENT": UA, **extra}
        body = payload if isinstance(payload, bytes) else json.dumps(payload)
        return self.client.post(self.url, body, content_type="text/plain", **headers)

    def test_first_chunk_creates_recording_and_file(self):
        self.assertEqual(self.post().status_code, 204)
        recording = Recording.objects.get(pk=self.rid)
        self.assertEqual((recording.event_count, recording.chunk_count), (3, 1))
        self.assertEqual(recording.duration_ms, 2000)
        self.assertEqual(recording.paths, ["/pricing/"])
        self.assertTrue(recording.is_mobile)
        self.assertEqual(len(storage.load_events(self.rid)), 3)

    def test_two_first_chunks_at_once_share_one_recording(self):
        def other_request_inserts_first(request):
            Recording.objects.create(pk=self.rid, first_ts=1_000_000)
            return True

        with mock.patch("apps.session_replay.views._new_recording_allowed", other_request_inserts_first):
            self.assertEqual(self.post().status_code, 204)
        self.assertEqual(Recording.objects.get(pk=self.rid).chunk_count, 1)

    def test_next_chunks_extend_the_recording_in_time_order(self):
        self.post()
        later = {"id": self.rid, "seq": 1, "path": "/checkout/", "events": events(start=1_010_000)}
        self.assertEqual(self.post(later).status_code, 204)
        recording = Recording.objects.get(pk=self.rid)
        self.assertEqual((recording.event_count, recording.chunk_count), (6, 2))
        self.assertEqual(recording.duration_ms, 12000)
        self.assertEqual(recording.paths, ["/pricing/", "/checkout/"])
        stamps = [e["timestamp"] for e in storage.load_events(self.rid)]
        self.assertEqual(stamps, sorted(stamps))

    def test_gzip_body(self):
        body = gzip.compress(json.dumps({"id": self.rid, "events": events()}).encode())
        self.assertEqual(self.post(body, HTTP_X_REPLAY_ENCODING="gzip").status_code, 204)
        self.assertEqual(Recording.objects.get(pk=self.rid).event_count, 3)

    def test_logged_in_user_is_attached(self):
        user = get_user_model().objects.create_user(username="ana", email="ana@example.com", password="x")
        self.client.force_login(user)
        self.post()
        self.assertEqual(Recording.objects.get(pk=self.rid).user, user)

    def test_foreign_or_missing_origin_is_refused(self):
        self.assertEqual(self.post(HTTP_ORIGIN="https://evil.example").status_code, 403)
        response = self.client.post(self.url, "{}", content_type="text/plain", HTTP_USER_AGENT=UA)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Recording.objects.exists())

    def test_bad_payloads_are_400(self):
        for payload in (
            b"not json",
            {"id": "nope", "events": events()},
            {"id": self.rid, "events": []},
            {"id": self.rid, "events": [{"foo": 1}]},
            {"events": events()},
        ):
            self.assertEqual(self.post(payload).status_code, 400, payload)
        self.assertFalse(Recording.objects.exists())

    def test_bots_are_dropped_silently(self):
        self.assertEqual(self.post(HTTP_USER_AGENT="Googlebot/2.1").status_code, 204)
        self.assertFalse(Recording.objects.exists())

    @override_settings(SESSION_REPLAY_MAX_CHUNKS=1)
    def test_full_recording_tells_the_browser_to_stop(self):
        self.post()
        self.assertEqual(self.post().status_code, 410)
        self.assertEqual(Recording.objects.get(pk=self.rid).chunk_count, 1)

    @override_settings(SESSION_REPLAY_MAX_DURATION=5)
    def test_recording_past_max_duration_stops(self):
        self.post()
        late = {"id": self.rid, "seq": 1, "events": events(start=1_060_000)}
        self.assertEqual(self.post(late).status_code, 410)

    @override_settings(SESSION_REPLAY_MAX_RECORDINGS_PER_IP_HOUR=1)
    def test_new_recordings_are_limited_per_ip(self):
        self.post()
        other = {"id": str(uuid.uuid4()), "events": events()}
        self.assertEqual(self.post(other).status_code, 429)
        self.assertEqual(self.post().status_code, 204)  # the existing recording still accepts chunks
        self.assertEqual(Recording.objects.count(), 1)

    @override_settings(SESSION_REPLAY_ENABLED=False)
    def test_disabled_is_404(self):
        self.assertEqual(self.post().status_code, 404)


@override_settings(
    SESSION_REPLAY_ENABLED=True, SESSION_REPLAY_STORAGE="default", STORAGES=STORAGES, ALLOWED_HOSTS=["testserver"]
)
class AdminAndCleanupTests(TestCase):
    def setUp(self):
        cache.clear()
        self.recording = Recording.objects.create(first_path="/pricing/", paths=["/pricing/"], first_ts=1_000_000)
        storage.save_chunk(self.recording.pk, 1_000_000, 0, events())
        self.play = reverse("admin:session_replay_recording_play", args=[self.recording.pk])
        self.events = reverse("admin:session_replay_recording_events", args=[self.recording.pk])

    def test_replay_needs_staff(self):
        self.assertEqual(self.client.get(self.events).status_code, 302)
        user = get_user_model().objects.create_user(username="bob", email="bob@example.com", password="x")
        self.client.force_login(user)
        self.assertEqual(self.client.get(self.events).status_code, 302)

    def test_staff_sees_list_player_and_events(self):
        admin = get_user_model().objects.create_superuser(username="boss", email="boss@example.com", password="x")
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse("admin:session_replay_recording_changelist")), self.play)
        self.assertContains(self.client.get(self.play), self.events)
        self.assertEqual(len(self.client.get(self.events).json()["events"]), 3)

    def test_deleting_a_recording_removes_its_files(self):
        self.recording.delete()
        self.assertEqual(storage.load_events(self.recording.pk), [])

    def test_cleanup_deletes_only_old_recordings(self):
        old = Recording.objects.create(first_path="/old/")
        Recording.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=31))
        storage.save_chunk(old.pk, 1, 0, events())
        self.assertEqual(delete_old_recordings(), 1)
        self.assertEqual(list(Recording.objects.all()), [self.recording])
        self.assertEqual(storage.load_events(old.pk), [])


def page_events(start=1_000_000):
    """A visit to /pricing/ (1000 px wide) that scrolls 500 px down and clicks twice."""
    return [
        {"type": 4, "timestamp": start, "data": {"href": "https://x.ro/pricing/?a=1", "width": 1000, "height": 800}},
        {"type": 2, "timestamp": start + 1, "data": {"node": {"id": 1}, "initialOffset": {"top": 0, "left": 0}}},
        {"type": 3, "timestamp": start + 100, "data": {"source": 2, "type": 2, "id": 9, "x": 250, "y": 100}},
        {"type": 3, "timestamp": start + 200, "data": {"source": 3, "id": 1, "x": 0, "y": 500}},
        {"type": 3, "timestamp": start + 250, "data": {"source": 3, "id": 7, "x": 0, "y": 9999}},  # inner box
        {"type": 3, "timestamp": start + 300, "data": {"source": 2, "type": 0, "id": 9, "x": 1, "y": 1}},  # mouseup
        {"type": 3, "timestamp": start + 400, "data": {"source": 2, "type": 2, "id": 9, "x": 500, "y": 100}},
    ]


class ClickTests(TestCase):
    def test_clicks_get_page_path_width_share_and_scroll(self):
        clicks = clicks_from_events(page_events(), 390)
        self.assertEqual(
            [(c["path"], c["x"], c["y"]) for c in clicks], [("/pricing/", 0.25, 100), ("/pricing/", 0.5, 600)]
        )

    @override_settings(SESSION_REPLAY_STORAGE="default", STORAGES=STORAGES)
    def test_only_finished_recordings_are_extracted_once(self):
        done = Recording.objects.create(first_ts=1_000_000, is_mobile=True)
        Recording.objects.filter(pk=done.pk).update(created_at=timezone.now() - timedelta(hours=1))
        storage.save_chunk(done.pk, 1_000_000, 0, page_events())
        running = Recording.objects.create(first_ts=1_000_000)
        storage.save_chunk(running.pk, 1_000_000, 0, page_events())
        self.assertEqual(extract_finished(), 1)
        self.assertEqual(extract_finished(), 0)
        self.assertEqual(Click.objects.filter(recording=done, is_mobile=True).count(), 2)
        self.assertFalse(Click.objects.filter(recording=running).exists())


@override_settings(SESSION_REPLAY_STORAGE="default", STORAGES=STORAGES, ALLOWED_HOSTS=["testserver"])
class ViewedAndHeatmapTests(TestCase):
    def setUp(self):
        self.recording = Recording.objects.create(first_path="/pricing/", first_ts=1_000_000, viewport_width=1000)
        storage.save_chunk(self.recording.pk, 1_000_000, 0, page_events())
        self.admin = get_user_model().objects.create_superuser(username="boss", email="boss@example.com", password="x")
        self.client.force_login(self.admin)
        self.events = reverse("admin:session_replay_recording_events", args=[self.recording.pk])
        self.list = reverse("admin:session_replay_recording_changelist")

    def test_opening_marks_viewed_for_me_only_and_peek_does_not(self):
        self.client.get(self.events + "?peek=1")
        self.assertFalse(self.recording.viewed_by.exists())
        self.assertEqual(self.client.get(self.events).json()["meta"]["paths"], [])
        self.assertEqual(list(self.recording.viewed_by.all()), [self.admin])
        self.assertEqual(len(self.client.get(self.list + "?viewed=no").context["cl"].result_list), 0)
        other = get_user_model().objects.create_superuser(username="zs", email="zs@example.com", password="x")
        self.client.force_login(other)
        self.assertEqual(len(self.client.get(self.list + "?viewed=no").context["cl"].result_list), 1)

    def test_viewed_box_unmarks(self):
        self.recording.viewed_by.add(self.admin)
        url = reverse("admin:session_replay_recording_viewed", args=[self.recording.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url, {"viewed": "0"})
        self.assertFalse(self.recording.viewed_by.exists())

    def test_heatmap_lists_pages_and_serves_points_with_background(self):
        Recording.objects.filter(pk=self.recording.pk).update(created_at=timezone.now() - timedelta(hours=1))
        extract_finished()
        page = self.client.get(reverse("admin:session_replay_recording_heatmap"))
        self.assertContains(page, "/pricing/")
        data = self.client.get(reverse("admin:session_replay_heatmap_data"), {"path": "/pricing/"}).json()
        self.assertEqual(data["points"], [[0.25, 100], [0.5, 600]])
        self.assertEqual(data["background"]["at"], 1_000_100)
        self.assertTrue(data["background"]["eventsUrl"].endswith("?peek=1"))


class TemplateTagTests(TestCase):
    def render(self):
        return Template("{% load session_replay %}{% session_replay %}").render(Context()).strip()

    def test_renders_nothing_when_disabled(self):
        self.assertEqual(self.render(), "")

    @override_settings(
        SESSION_REPLAY_ENABLED=True, SESSION_REPLAY_CONSENT_CATEGORY="analytics", SESSION_REPLAY_PATHS=["/pricing/"]
    )
    def test_renders_config_and_consent_gated_script(self):
        html = self.render()
        self.assertIn('id="session-replay-config"', html)
        self.assertIn('"paths": ["/pricing/"]', html)
        self.assertIn('type="text/plain" data-category="analytics"', html)
        self.assertIn("session_replay/replay.js", html)
