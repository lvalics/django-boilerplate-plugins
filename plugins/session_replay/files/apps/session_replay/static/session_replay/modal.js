/* Recording list: ▶ opens the replay in a modal, with previous / next through the rows of this page
   (also ← / →) and a "viewed" box. Opening a recording marks it viewed (the events view does that). */
(function () {
  'use strict';
  var modal = document.getElementById('sr-modal');
  if (!modal || !window.sessionReplay || !modal.showModal) return;
  var links = Array.prototype.slice.call(document.querySelectorAll('#result_list a.sr-play'));
  var holder = modal.querySelector('.sr-modal-player');
  var meta = modal.querySelector('.sr-meta');
  var viewedBox = modal.querySelector('[data-sr=viewed]');
  var labels = JSON.parse(modal.dataset.labels || '{}');
  var current = -1;
  var player = null;
  var viewedUrl = null;

  function csrf() {
    var m = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : '';
  }

  function setRowViewed(index, viewed) {
    var row = links[index].closest('tr');
    var icon = row && row.querySelector('td.field-viewed img');
    if (icon) {
      icon.src = icon.src.replace(/icon-(yes|no)\.svg/, viewed ? 'icon-yes.svg' : 'icon-no.svg');
      icon.alt = viewed ? 'True' : 'False';
    }
  }

  function addMeta(label, value) {
    if (!value) return;
    var span = document.createElement('span');
    var b = document.createElement('b');
    b.textContent = label + ': ';
    span.appendChild(b);
    span.appendChild(document.createTextNode(value));
    meta.appendChild(span);
  }

  function destroy() {
    if (player) {
      try { player.getReplayer().destroy(); } catch (e) {}
      try { player.$destroy(); } catch (e) {}
    }
    player = null;
    holder.textContent = '';
  }

  function show(index) {
    if (index < 0 || index >= links.length) return;
    destroy();
    document.querySelectorAll('#result_list tr.sr-current').forEach(function (r) { r.classList.remove('sr-current'); });
    current = index;
    var link = links[index];
    link.closest('tr').classList.add('sr-current');
    modal.querySelector('.sr-modal-pos').textContent = (index + 1) + ' / ' + links.length;
    modal.querySelector('[data-sr=prev]').disabled = index === 0;
    modal.querySelector('[data-sr=next]').disabled = index === links.length - 1;
    modal.querySelector('.sr-modal-open').href = link.href;
    meta.textContent = '';
    viewedBox.checked = true;
    viewedUrl = null;
    holder.dataset.empty = modal.dataset.empty;
    holder.dataset.error = modal.dataset.error;
    holder.textContent = '…';
    if (!modal.open) modal.showModal();
    // fit the player (video + ~110 px of controls) in the window height
    var width = Math.min(holder.clientWidth || 1024, 1280, Math.round((window.innerHeight - 260) / 0.6));
    var props = { autoPlay: true, width: width, height: Math.round(width * 0.6) };
    window.sessionReplay.mount(holder, link.dataset.eventsUrl, props).then(function (result) {
      if (current !== index) { if (result.player) { try { result.player.$destroy(); } catch (e) {} } return; }
      player = result.player || null;
      var m = result.data.meta || {};
      viewedUrl = m.viewedUrl;
      setRowViewed(index, true);
      addMeta(labels.started, m.started && new Date(m.started).toLocaleString());
      addMeta(labels.duration, m.duration);
      addMeta(labels.device, m.device);
      addMeta(labels.user, m.user);
      addMeta(labels.referrer, m.referrer);
      addMeta(labels.paths, (m.paths || []).join(' → '));
    }).catch(function () {});
  }

  links.forEach(function (link, index) {
    link.addEventListener('click', function (e) {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return;  // new tab still opens the replay page
      e.preventDefault();
      show(index);
    });
  });

  modal.addEventListener('click', function (e) {
    var action = e.target.dataset && e.target.dataset.sr;
    if (action === 'prev') show(current - 1);
    else if (action === 'next') show(current + 1);
    else if (action === 'close') modal.close();
    else if (e.target === modal) modal.close();  // click on the backdrop
  });

  viewedBox.addEventListener('change', function () {
    if (!viewedUrl) return;
    var index = current;
    var body = new URLSearchParams({ viewed: viewedBox.checked ? '1' : '0' });
    fetch(viewedUrl, { method: 'POST', body: body, credentials: 'same-origin', headers: { 'X-CSRFToken': csrf() } })
      .then(function (res) { if (res.ok) setRowViewed(index, viewedBox.checked); });
  });

  document.addEventListener('keydown', function (e) {
    if (!modal.open || e.target.tagName === 'INPUT') return;
    if (e.key === 'ArrowLeft') show(current - 1);
    else if (e.key === 'ArrowRight') show(current + 1);
  });

  modal.addEventListener('close', destroy);
})();
