import ast
from pathlib import Path

from installer import runner

PLUGINS = Path(__file__).resolve().parents[1] / "plugins"


def _fake_boilerplate(tmp_path: Path) -> Path:
    root = tmp_path / "bp"
    (root / "apps").mkdir(parents=True)
    (root / "manage.py").write_text("#\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("[project]\nname='bp'\n", encoding="utf-8")
    pkg = root / "project"
    pkg.mkdir()
    (pkg / "settings.py").write_text("INSTALLED_APPS = []\nMIDDLEWARE = []\n", encoding="utf-8")
    (pkg / "urls.py").write_text("from django.urls import path\nurlpatterns = []\n", encoding="utf-8")
    (pkg / "wsgi.py").write_text("application=None\n", encoding="utf-8")
    return root


def test_session_replay_installs_and_settings_stay_valid(tmp_path):
    target = _fake_boilerplate(tmp_path)
    runner.install(PLUGINS, "session_replay", target, apply=True, force=False)
    settings = (target / "project" / "settings.py").read_text()
    urls = (target / "project" / "urls.py").read_text()
    ast.parse(settings)
    ast.parse(urls)
    assert 'INSTALLED_APPS += ["apps.session_replay"]' in settings
    assert "apps.session_replay.tasks.cleanup_old_recordings" in settings
    assert 'include("apps.session_replay.urls")' in urls
    app = target / "apps" / "session_replay"
    for name in ("replay.js", "player.js", "vendor/rrweb-record.min.js", "vendor/rrweb-player.min.js"):
        assert (app / "static" / "session_replay" / name).exists()
    assert (app / "migrations" / "0001_initial.py").exists()


def test_session_replay_uninstall_is_clean(tmp_path):
    target = _fake_boilerplate(tmp_path)
    runner.install(PLUGINS, "session_replay", target, apply=True, force=False)
    runner.uninstall(PLUGINS, "session_replay", target, apply=True)
    assert "session_replay" not in (target / "project" / "settings.py").read_text()
    assert not (target / "apps" / "session_replay").exists()
