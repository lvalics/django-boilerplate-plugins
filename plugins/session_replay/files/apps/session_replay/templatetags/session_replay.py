from django import template
from django.templatetags.static import static
from django.urls import reverse

from .. import conf

register = template.Library()


@register.inclusion_tag("session_replay/snippet.html")
def session_replay():
    """Put `{% session_replay %}` before `</body>` in the base template. Renders nothing while
    SESSION_REPLAY_ENABLED is off. The output depends on settings only, so cached pages are safe."""
    if not conf.get("ENABLED"):
        return {"enabled": False}
    return {
        "enabled": True,
        "consent_category": conf.get("CONSENT_CATEGORY"),
        "config": {
            "url": reverse("session_replay:ingest"),
            "recordSrc": static("session_replay/vendor/rrweb-record.min.js"),
            "sampleRate": conf.get("SAMPLE_RATE"),
            "paths": list(conf.get("PATHS")),
            "exclude": list(conf.get("EXCLUDE_PATHS")),
            "blockSelector": conf.get("BLOCK_SELECTOR"),
            "maskTextSelector": conf.get("MASK_TEXT_SELECTOR"),
            "maxDuration": conf.get("MAX_DURATION"),
        },
    }
