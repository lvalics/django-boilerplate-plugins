/* Session Replay recorder. Reads its settings from the JSON block written by {% session_replay %},
   decides once per tab whether this session is recorded, then loads rrweb and posts the events in
   chunks to the ingest endpoint. Form inputs are always masked. */
(function () {
  'use strict';
  if (window.__sessionReplay) return;
  window.__sessionReplay = true;

  var cfgEl = document.getElementById('session-replay-config');
  if (!cfgEl || navigator.webdriver) return;
  var cfg;
  try { cfg = JSON.parse(cfgEl.textContent); } catch (e) { return; }

  var path = location.pathname;
  // a rule is a path prefix; with a trailing "$" it matches that exact path only ("/$" is the home page)
  function startsWithAny(list) {
    return list.some(function (rule) {
      return rule.slice(-1) === '$' ? path === rule.slice(0, -1) : path.indexOf(rule) === 0;
    });
  }
  if ((cfg.paths.length && !startsWithAny(cfg.paths)) || startsWithAny(cfg.exclude)) return;

  // One recording per tab, kept across page loads: { id, t0 (start, ms), seq (next chunk), on (sampled in) }
  var KEY = 'session_replay';
  var state = null;
  function saveState() { try { sessionStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} }
  function newId() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
      var r = (Math.random() * 16) | 0;
      return (c === 'x' ? r : (r & 3) | 8).toString(16);
    });
  }
  try { state = JSON.parse(sessionStorage.getItem(KEY)); } catch (e) {}
  if (!state || Date.now() - state.t0 > cfg.maxDuration * 1000) {
    state = { id: newId(), t0: Date.now(), seq: 0, on: Math.random() < cfg.sampleRate };
  }
  saveState();
  if (!state.on) return;

  var buffer = [];
  var stopRecording = null;
  var timer = null;

  function stop() {
    state.on = false;
    saveState();
    buffer = [];
    if (timer) clearInterval(timer);
    if (stopRecording) stopRecording();
  }

  function post(body, headers, keepalive) {
    return fetch(cfg.url, { method: 'POST', body: body, headers: headers, credentials: 'same-origin', keepalive: keepalive })
      .then(function (res) { if (res.status === 410 || res.status === 429) stop(); })
      .catch(function () {});
  }

  function flush(leaving) {
    if (!buffer.length || !state.on) return;
    var payload = JSON.stringify({
      id: state.id, seq: state.seq, path: path, w: window.innerWidth, h: window.innerHeight,
      ref: state.seq === 0 ? document.referrer : '', events: buffer,
    });
    buffer = [];
    state.seq += 1;
    saveState();
    if (leaving) {
      // the page is going away: only a beacon (or a small keepalive fetch) is still delivered
      var small = payload.length < 40000;
      if (small && navigator.sendBeacon) navigator.sendBeacon(cfg.url, new Blob([payload], { type: 'text/plain' }));
      else post(payload, {}, small);
      return;
    }
    if (window.CompressionStream) {
      var zipped = new Blob([payload]).stream().pipeThrough(new CompressionStream('gzip'));
      new Response(zipped).blob()
        .then(function (blob) { return post(blob, { 'X-Replay-Encoding': 'gzip' }, false); })
        .catch(function () { post(payload, {}, false); });
    } else {
      post(payload, {}, false);
    }
  }

  var lib = document.createElement('script');
  lib.src = cfg.recordSrc;
  lib.onload = function () {
    if (!window.rrwebRecord) return;
    stopRecording = window.rrwebRecord.record({
      emit: function (event) { buffer.push(event); },
      maskAllInputs: true,
      blockSelector: cfg.blockSelector || undefined,
      maskTextSelector: cfg.maskTextSelector || undefined,
      recordCanvas: false,
      collectFonts: false,
      inlineImages: false,
      sampling: { mousemove: 50, scroll: 150, input: 'last' },
    });
    setTimeout(flush, 1500);
    timer = setInterval(flush, 5000);
    document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'hidden') flush(true); });
    window.addEventListener('pagehide', function () { flush(true); });
  };
  document.head.appendChild(lib);
})();
