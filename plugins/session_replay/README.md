# Session Replay

Self-hosted session recording for Django, built on [rrweb](https://github.com/rrweb-io/rrweb).
It records what a visitor does on your pages (DOM changes, clicks, scrolls, typing position, not
video) and plays it back in the Django admin, so you can see how people navigate and where they
get lost. Nothing is sent to a third party: the recorder, the player and the data are all yours.

## How it works

1. `{% session_replay %}` in the base template writes a small JSON config and loads `replay.js`.
2. `replay.js` decides once per browser tab whether the session is recorded (sample rate, path
   rules), loads the rrweb recorder and posts events every 5 seconds to
   `session-replay/ingest/`, gzip compressed. The recording continues across page loads in
   the same tab.
3. The server stores each chunk as a gzip file in a Django storage and keeps one `Recording` row
   with the metadata (pages, duration, device, user if logged in).
4. In Admin > Session Replay > Recordings, "Play" opens the replay in a modal (previous / next, ← / →; opened
   recordings are marked viewed for you). "Click heatmap" shows the clicks per page and device.

## Install

```bash
python install.py session_replay /path/to/project --apply
```

Then follow the printed steps: migrate, add the template tag, enable in settings.

```django
{% load session_replay %}
...
{% session_replay %}
</body>
```

## Settings

All optional; defaults in `apps/session_replay/conf.py`.

| Setting | Default | Meaning |
| --- | --- | --- |
| `SESSION_REPLAY_ENABLED` | `False` | Master switch. Off: the tag renders nothing, the endpoint answers 404. |
| `SESSION_REPLAY_SAMPLE_RATE` | `1.0` | Share of tabs recorded (0.0 to 1.0). |
| `SESSION_REPLAY_PATHS` | `[]` | Path prefixes to record; empty means every page with the tag. |
| `SESSION_REPLAY_EXCLUDE_PATHS` | `["/admin/", "/accounts/"]` | Path prefixes never recorded. |
| `SESSION_REPLAY_BLOCK_SELECTOR` | `.rr-block, [data-replay-block]` | Elements replaced by an empty box. |
| `SESSION_REPLAY_MASK_TEXT_SELECTOR` | `[data-replay-mask]` | Elements whose text becomes asterisks. |
| `SESSION_REPLAY_CONSENT_CATEGORY` | `""` | orestbida/cookieconsent category that gates the script. |
| `SESSION_REPLAY_STORAGE` | `"default"` | Alias in `STORAGES` for the event files. |
| `SESSION_REPLAY_STORAGE_PREFIX` | `"session_replay/"` | Folder inside that storage. |
| `SESSION_REPLAY_RETENTION_DAYS` | `30` | Older recordings are deleted by the cleanup. |
| `SESSION_REPLAY_MAX_DURATION` | `1800` | Seconds after which a recording stops (a new one starts later). |
| `SESSION_REPLAY_MAX_CHUNKS` | `400` | Chunks after which a recording stops. |
| `SESSION_REPLAY_MAX_BODY_BYTES` | `2 MiB` | Largest request body accepted. Keep it at or below Django's `DATA_UPLOAD_MAX_MEMORY_SIZE`. |
| `SESSION_REPLAY_MAX_CHUNK_BYTES` | `16 MiB` | Largest chunk after decompression. |
| `SESSION_REPLAY_MAX_RECORDINGS_PER_IP_HOUR` | `30` | New recordings per client IP per hour. |

## Privacy

A recording contains everything the visitor saw on the page. Treat it as personal data.

- **Inputs are always masked**: what people type is never recorded.
- **Photos and personal text are your job**: add `data-replay-block` to an element (or list it in
  `SESSION_REPLAY_BLOCK_SELECTOR`) to replace it with an empty box, and `data-replay-mask` to turn
  its text into asterisks. Block uploaded photos, avatars and anything showing children or documents.
- **Storage must be private.** With S3, point `SESSION_REPLAY_STORAGE` at a storage with a private
  ACL; the default storage of many projects is public-read.
- **Consent**: session recording is tracking. Set `SESSION_REPLAY_CONSENT_CATEGORY` if you use
  orestbida/cookieconsent with `manageScriptTags`, or render the tag only for consenting visitors.
  Describe it in your privacy and cookie policy.
- **No IP address is stored.** The IP is used only for the hourly counter of new recordings.
- **Retention**: schedule the cleanup task; 30 days by default.

## Limits and notes

- The endpoint takes no CSRF token (a beacon cannot send one). It accepts only same-origin posts,
  skips bots, and caps sizes and counts. Put it behind your usual rate limiting if you have one.
- Images and fonts are replayed from their original URLs, so a replay of a page whose images were
  deleted shows empty boxes. Stylesheets are inlined by rrweb when the browser allows it.
- A strict Content-Security-Policy on the admin can stop the replay iframe from loading the
  recorded page's styles and images; allow your own static and media hosts there.
- Canvas content and cross-origin iframes are not recorded.
- Chunks are written during the request. With S3 that is one PUT per chunk; lower the sample rate
  or the paths before raising server capacity.

## Updating rrweb

See `apps/session_replay/static/session_replay/vendor/README.md`.
