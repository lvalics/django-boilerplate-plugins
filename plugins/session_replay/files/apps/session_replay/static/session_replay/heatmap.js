/* Admin heatmap: replays one recording up to the moment before its first click on the page (the background),
   stretches its iframe to the full page height, and paints the clicks of all recordings over it. */
(function () {
  'use strict';
  var box = document.getElementById('sr-hm');
  if (!box || !window.rrwebPlayer) return;
  var Player = window.rrwebPlayer.Player || window.rrwebPlayer.default || window.rrwebPlayer;

  function getJson(url) {
    return fetch(url, { credentials: 'same-origin' }).then(function (res) {
      if (!res.ok) throw new Error(res.status);
      return res.json();
    });
  }

  // rrweb-player does not export Replayer; a throwaway player hands over its class
  function replayerClass(events) {
    var tmp = document.createElement('div');
    tmp.style.cssText = 'position:absolute;left:-9999px;width:10px;height:10px;overflow:hidden';
    document.body.appendChild(tmp);  // rrweb needs a connected root for its iframe
    var player = new Player({ target: tmp, props: { events: events, autoPlay: false, showController: false } });
    var Replayer = player.getReplayer().constructor;
    try { player.getReplayer().destroy(); player.$destroy(); } catch (e) {}
    tmp.remove();
    return Replayer;
  }

  // heat: soft black dots summed in the alpha channel, then alpha mapped to a blue → red ramp
  function paint(canvas, points, width, height, scale) {
    canvas.width = Math.ceil(width * scale);
    canvas.height = Math.ceil(height * scale);
    canvas.style.width = width + 'px';
    canvas.style.height = height + 'px';
    var ctx = canvas.getContext('2d', { willReadFrequently: true });
    var r = Math.max(8, 22 * scale);
    var strength = Math.min(0.35, Math.max(0.04, 6 / Math.sqrt(points.length + 1)));
    points.forEach(function (p) {
      var x = p[0] * width * scale, y = p[1] * scale;
      var g = ctx.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0, 'rgba(0,0,0,' + strength + ')');
      g.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = g;
      ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
    });
    var img = ctx.getImageData(0, 0, canvas.width, canvas.height);
    var d = img.data;
    for (var i = 0; i < d.length; i += 4) {
      var a = d[i + 3] / 255;
      if (!a) continue;
      var hue = (1 - Math.min(a * 1.6, 1)) * 240;  // 240 blue (few) → 0 red (many)
      var rgb = hsl(hue / 360, 1, 0.5);
      d[i] = rgb[0]; d[i + 1] = rgb[1]; d[i + 2] = rgb[2];
      d[i + 3] = Math.min(255, 70 + a * 230);
    }
    ctx.putImageData(img, 0, 0);
  }

  function hsl(h, s, l) {
    function f(n) {
      var k = (n + h * 12) % 12;
      return Math.round(255 * (l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1))));
    }
    return [f(0), f(8), f(4)];
  }

  getJson(box.dataset.url).then(function (data) {
    document.getElementById('sr-hm-count').textContent = data.points.length + ' ' + box.dataset.clicks;
    if (!data.background) { box.textContent = ''; return; }
    return getJson(data.background.eventsUrl).then(function (bg) {
      box.textContent = '';
      var events = bg.events;
      var stage = document.createElement('div');
      stage.className = 'sr-hm-stage';
      box.appendChild(stage);
      var width = data.background.width;
      var Replayer = replayerClass(events);
      var replayer = new Replayer(events, { root: stage, mouseTail: false, showWarning: false, triggerFocus: false });
      replayer.pause(Math.max(0, data.background.at - events[0].timestamp - 300));
      var canvas = document.createElement('canvas');
      canvas.className = 'sr-hm-heat';
      stage.appendChild(canvas);

      var lastHeight = 0;
      function layout() {
        var iframe = replayer.iframe;
        var doc = iframe && iframe.contentDocument;
        if (!doc || !doc.documentElement) return;
        var maxY = data.points.reduce(function (m, p) { return Math.max(m, p[1]); }, 0);
        var height = Math.max(doc.documentElement.scrollHeight, maxY + 40);
        if (height === lastHeight) return;
        lastHeight = height;
        iframe.style.width = width + 'px';
        iframe.style.height = height + 'px';
        iframe.setAttribute('scrolling', 'no');
        var fit = Math.min(1, box.clientWidth / width);
        stage.style.width = width + 'px';
        stage.style.transform = 'scale(' + fit + ')';
        box.style.height = Math.ceil(height * fit) + 'px';
        // keep the canvas under ~16k px on its long side (Safari's limit)
        paint(canvas, data.points, width, height, Math.min(1, 16000 / height));
      }
      layout();
      // images and fonts keep changing the page height for a moment
      var tries = 0;
      var timer = setInterval(function () { layout(); if (++tries > 10) clearInterval(timer); }, 500);
    });
  }).catch(function (err) { console.error('session_replay heatmap', err); box.textContent = box.dataset.error; });
})();
