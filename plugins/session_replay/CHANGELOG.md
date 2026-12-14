# Changelog

## 1.1.0

- Admin list: "Play" opens the replay in a modal with previous / next (also ← / →) through the rows of the page.
- "Viewed" per admin: opening a recording marks it viewed for you; a box in the modal unmarks it; list column and
  "viewed by me" filter. Migration `0002`.
- Click heatmap (Admin > Recordings > Click heatmap): clicks are read from recordings that have finished
  (`extract_clicks` beat task every 15 minutes, or `manage.py session_replay_clicks`) into `Click` rows, and drawn
  per page and device over the page as one recording showed it.

## 1.0.1

- Fix: two first chunks of the same recording arriving together (a flush and the beacon on page leave)
  made the second insert fail with `IntegrityError`; the ingest now takes the row the other request made.

## 1.0.0 - First release

- Recorder (`replay.js` + vendored `@rrweb/record` 2.4.0): per-tab sampling, path include/exclude,
  inputs always masked, block and mask selectors, gzip upload, beacon on page leave.
- Ingest endpoint with same-origin check, bot filter, size limits, per-IP limit on new recordings
  and per-recording limits on chunks and duration.
- Events stored as gzip files in a configurable storage; `Recording` rows hold the list metadata.
- Django admin: list with device / duration / account filters and a replay page (vendored
  `rrweb-player` 2.4.0).
- Retention: Celery task and `session_replay_cleanup` command; files are removed with the row.
- Optional orestbida/cookieconsent gating through `SESSION_REPLAY_CONSENT_CATEGORY`.
