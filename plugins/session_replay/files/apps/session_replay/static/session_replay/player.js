/* Admin replay page: loads the events of one recording and hands them to rrweb-player. */
(function () {
  'use strict';
  var root = document.getElementById('session-replay-player');
  if (!root || !window.rrwebPlayer) return;
  fetch(root.dataset.eventsUrl, { credentials: 'same-origin' })
    .then(function (res) { if (!res.ok) throw new Error(res.status); return res.json(); })
    .then(function (data) {
      if (!data.events || data.events.length < 2) { root.textContent = root.dataset.empty; return; }
      root.textContent = '';
      var Player = window.rrwebPlayer.Player || window.rrwebPlayer.default || window.rrwebPlayer;
      var width = Math.min(root.clientWidth || 1024, 1280);
      new Player({
        target: root,
        props: { events: data.events, width: width, height: Math.round(width * 0.6), autoPlay: false, skipInactive: true },
      });
    })
    .catch(function () { root.textContent = root.dataset.error; });
})();
