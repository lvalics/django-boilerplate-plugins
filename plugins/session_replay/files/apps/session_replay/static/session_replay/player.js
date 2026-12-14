/* Admin replay: loads the events of one recording and hands them to rrweb-player.
   window.sessionReplay.mount(root, eventsUrl) is shared by the replay page, the list modal and the heatmap. */
(function () {
  'use strict';

  function mount(root, eventsUrl, props) {
    return fetch(eventsUrl, { credentials: 'same-origin' })
      .then(function (res) { if (!res.ok) throw new Error(res.status); return res.json(); })
      .then(function (data) {
        root.textContent = '';
        if (!data.events || data.events.length < 2) { root.textContent = root.dataset.empty || ''; return { data: data }; }
        var Player = window.rrwebPlayer.Player || window.rrwebPlayer.default || window.rrwebPlayer;
        var width = Math.min(root.clientWidth || 1024, 1280);
        var base = { events: data.events, width: width, height: Math.round(width * 0.6), autoPlay: false, skipInactive: true };
        var player = new Player({ target: root, props: Object.assign(base, props || {}) });
        return { data: data, player: player };
      })
      .catch(function (err) { root.textContent = root.dataset.error || String(err); throw err; });
  }

  window.sessionReplay = { mount: mount };

  var root = document.getElementById('session-replay-player');
  if (root && window.rrwebPlayer) mount(root, root.dataset.eventsUrl).catch(function () {});
})();
