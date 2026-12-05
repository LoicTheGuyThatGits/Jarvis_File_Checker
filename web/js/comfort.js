/* Everyday extras: pack my bag, the private journal, tidy Downloads and game mode.
   Their cards in the chat (window.JarvisComfort.reply) and their parts of Settings. */
(function () {
  'use strict';
  function $(id) { return document.getElementById(id); }
  function t(s) { return window.JarvisI18n ? window.JarvisI18n.t(s) : s; }
  function fill(s, v) { return t(s).replace(/\{(\w+)\}/g, function (m, k) { return v[k] != null ? String(v[k]) : m; }); }
  function api(path, body) {
    var opts = body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : undefined;
    return fetch(path, opts).then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || 'Request failed'); return d; }); });
  }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function lang() { try { return (window.JarvisI18n && window.JarvisI18n.code && window.JarvisI18n.code()) || document.documentElement.lang || 'en'; } catch (e) { return 'en'; } }
  function dayName(iso, long) {
    var d = new Date(iso + 'T12:00:00');
    try { return d.toLocaleDateString(lang(), long ? { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' } : { weekday: 'long', day: 'numeric', month: 'long' }); } catch (e) { return iso; }
  }
  function isoToday(offset) { var d = new Date(); d.setDate(d.getDate() + (offset || 0)); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function toChat(section) {
    var conv = $('conversation'); if (!conv) return;
    conv.append(section); if (typeof scrollDown === 'function') scrollDown();
  }
  var MOODS = { 1: '😞', 2: '🙁', 3: '😐', 4: '🙂', 5: '😄' };
  var WHY = { 'every school day': 'every school day', 'this day only': 'this day only', 'due that day': 'due that day' };

  /* ---------- pack my bag ---------- */
  function bagCard(card, into) {
    var section = el('section', 'file-results bag-card');
    var head = el('div', 'file-results-heading', t('PACK FOR') + ' ' + dayName(card.day).toUpperCase()); section.append(head);
    var progress = el('p', 'bag-progress');
    var list = el('ul', 'bag-items');
    function count() {
      var all = list.querySelectorAll('input').length, done = list.querySelectorAll('input:checked').length;
      progress.textContent = !all ? t('Nothing special to pack.') : done === all ? t('All packed.') : fill('{done} of {all} packed', { done: done, all: all });
      section.classList.toggle('bag-done', all > 0 && done === all);
    }
    (card.items || []).forEach(function (item) {
      var li = el('li'), label = el('label', 'bag-item'), box = document.createElement('input');
      box.type = 'checkbox'; box.checked = !!item.done;
      var what = el('span', 'bag-what', item.text.indexOf('Hand in: ') === 0 ? t('Hand in:') + ' ' + item.text.slice(9) : item.text);
      var why = el('span', 'bag-why', item.why.split(', ').map(function (w) { return WHY[w] ? t(w) : w; }).join(', '));
      box.addEventListener('change', function () {
        count();
        api('/api/bag', { tick: { day: card.day, id: item.id, done: box.checked } }).catch(function () { box.checked = !box.checked; count(); });
      });
      label.append(box, what, why); li.append(label); list.append(li);
    });
    section.append(list, progress); count();
    if (into) { into.textContent = ''; into.append(section); } else toChat(section);
  }

  /* ---------- the journal, read back in the chat ---------- */
  function openJournal() { if (window.JarvisUI) window.JarvisUI.openPane('journal'); }
  function journalCard(entries) {
    var section = el('section', 'file-results journal-card');
    section.append(el('div', 'file-results-heading', t('FROM YOUR JOURNAL')));
    entries.forEach(function (e) {
      var item = el('article', 'journal-entry');
      var top = el('div', 'journal-date', dayName(e.day, true) + (e.mood ? '  ' + MOODS[e.mood] : ''));
      item.append(top, el('div', 'journal-body', e.text)); section.append(item);
    });
    var open = el('button', 'file-reveal', t('Open my journal')); open.type = 'button'; open.addEventListener('click', openJournal);
    section.append(open); toChat(section);
  }

  /* ---------- tidy Downloads ---------- */
  function tidyCard(card, into, after) {
    var section = el('section', 'file-results tidy-card');
    section.append(el('div', 'file-results-heading', t('TIDY DOWNLOADS')));
    var rows = el('ul', 'tidy-folders');
    Object.keys(card.counts || {}).sort(function (a, b) { return card.counts[b] - card.counts[a]; }).forEach(function (k) {
      var li = el('li'); li.append(el('span', 'tidy-folder', '📁 ' + k), el('span', 'tidy-count', card.counts[k] === 1 ? t('1 file') : fill('{n} files', { n: card.counts[k] }))); rows.append(li);
    });
    if (rows.children.length) section.append(rows);
    var keep = null;
    if (card.cleanup) {
      var details = document.createElement('details'); details.className = 'tidy-aside';
      details.append(el('summary', '', fill('{n} to put aside in “{folder}” ({size})', { n: card.cleanup, folder: card.aside_folder, size: card.cleanup_size })));
      var ul = el('ul');
      (card.aside || []).forEach(function (a) {
        ul.append(el('li', '', a.name + ' · ' + a.size + ' · ' + (a.copy_of ? fill('a copy of {name}', { name: a.copy_of }) : fill('an installer from {n} days ago', { n: a.days }))));
      });
      details.append(ul); section.append(details);
      var lab = el('label', 'settings-check tidy-keep'); keep = document.createElement('input'); keep.type = 'checkbox'; keep.checked = true;
      lab.append(keep, document.createTextNode(' ' + t('Also put these aside (nothing is deleted)'))); section.append(lab);
    }
    var bar = el('div', 'tidy-actions'), go = el('button', 'file-reveal', t('Tidy now')), note = el('p', 'tidy-note');
    go.type = 'button';
    go.addEventListener('click', function () {
      go.disabled = true; note.textContent = t('Moving…');
      api('/api/tidy', { apply: card.id, cleanup: !!(keep && keep.checked) }).then(function (r) {
        note.textContent = (r.moved === 1 ? t('Done: 1 file moved.') : fill('Done: {n} files moved.', { n: r.moved })) + (r.failed && r.failed.length ? ' ' + fill('{n} could not be moved (open in another program?).', { n: r.failed.length }) : '');
        go.remove(); if (keep) keep.disabled = true;
        bar.append(undoButton(note), openButton());
        if (after) after();
      }).catch(function (e) { go.disabled = false; note.textContent = e.message; });
    });
    bar.append(go, openButton()); section.append(bar, note);
    if (into) { into.textContent = ''; into.append(section); } else toChat(section);
  }
  function undoButton(note) {
    var b = el('button', 'file-reveal', t('Undo')); b.type = 'button';
    b.addEventListener('click', function () {
      b.disabled = true;
      api('/api/tidy', { undo: true }).then(function (r) { note.textContent = t(r.text); b.remove(); tidyLoad(); }).catch(function (e) { b.disabled = false; note.textContent = e.message; });
    });
    return b;
  }
  function openButton() {
    var b = el('button', 'file-reveal', t('Open Downloads')); b.type = 'button';
    b.addEventListener('click', function () { api('/api/tidy', { open: 'downloads' }).catch(function () {}); });
    return b;
  }
  function tidyLoad() {
    if (!$('tidy-undo')) return;
    api('/api/tidy').then(function (d) { $('tidy-undo').hidden = !d.undo; }).catch(function () {});
  }
  if ($('tidy-look')) {
    $('tidy-look').addEventListener('click', function () {
      $('tidy-status').textContent = t('Looking…');
      api('/api/tidy', { plan: true }).then(function (d) {
        if (!d.card) { $('tidy-status').textContent = t('Your Downloads folder is already tidy.'); $('tidy-preview').textContent = ''; return; }
        $('tidy-status').textContent = fill('{sort} files to sort, {aside} to put aside. Nothing has moved yet.', { sort: d.card.sort, aside: d.card.cleanup });
        tidyCard(d.card, $('tidy-preview'), tidyLoad);
      }).catch(function (e) { $('tidy-status').textContent = e.message; });
    });
    $('tidy-undo').addEventListener('click', function () {
      api('/api/tidy', { undo: true }).then(function (r) { $('tidy-status').textContent = t(r.text); tidyLoad(); }).catch(function (e) { $('tidy-status').textContent = e.message; });
    });
    $('tidy-open').addEventListener('click', function () { api('/api/tidy', { open: 'downloads' }).catch(function () {}); });
    window.addEventListener('jarvis:pane', function (e) { if (e.detail && window.paneHas && window.paneHas(e.detail.pane, 'tidy-look')) tidyLoad(); });
  }

  /* ---------- game mode ---------- */
  var gameState = null;
  function gameShow(d) {
    gameState = d;
    var chip = $('game-chip');
    if (chip) chip.classList.toggle('hidden', !d.active);
    document.documentElement.classList.toggle('game-on', !!d.active);
    if (!$('game-status')) return;
    var c = d.config || {};
    $('game-auto').checked = !!c.auto; $('game-awareness').checked = !!c.awareness; $('game-free').checked = !!c.free_memory; $('game-wake').checked = !!c.wake_word;
    if (document.activeElement !== $('game-ignore')) $('game-ignore').value = (c.ignore || []).join(', ');
    $('game-status').textContent = d.active ? fill('On for {n} min', { n: d.minutes }) + (d.app ? ' (' + d.app + ')' : '') + '.' : t('Off.');
    $('game-toggle').textContent = d.active ? t('Turn off now') : t('Turn on now');
  }
  function gameLoad() { return api('/api/game').then(gameShow).catch(function () {}); }
  function gameSet(body) { return api('/api/game', body).then(gameShow).catch(function (e) { if ($('game-status')) $('game-status').textContent = e.message; }); }
  if ($('game-chip')) $('game-chip').addEventListener('click', function () { gameSet({ active: false }); });
  if ($('game-status')) {
    [['game-auto', 'auto'], ['game-awareness', 'awareness'], ['game-free', 'free_memory'], ['game-wake', 'wake_word']].forEach(function (p) {
      $(p[0]).addEventListener('change', function () { var b = {}; b[p[1]] = $(p[0]).checked; gameSet(b); });
    });
    $('game-ignore').addEventListener('change', function () { gameSet({ ignore: $('game-ignore').value }); });
    $('game-toggle').addEventListener('click', function () { gameSet({ active: !(gameState && gameState.active) }); });
    window.addEventListener('jarvis:pane', function (e) { if (e.detail && window.paneHas && window.paneHas(e.detail.pane, 'game-auto')) gameLoad(); });
  }
  window.addEventListener('jarvis:game', function () { gameLoad(); });
  gameLoad(); setInterval(gameLoad, 30000);

  /* ---------- pack my bag in Settings ---------- */
  function bagShow(d) {
    var always = $('bag-always-list'), once = $('bag-once-list');
    always.textContent = ''; once.textContent = '';
    d.always.forEach(function (a) { always.append(listItem(a, function () { return api('/api/bag', { remove: a }); })); });
    if (!d.always.length) always.append(el('li', 'settings-empty-line', t('Nothing yet.')));
    d.once.forEach(function (o) { once.append(listItem(dayName(o.day) + ' · ' + o.item, function () { return api('/api/bag', { remove: o.item, day: o.day }); })); });
    if (!d.once.length) once.append(el('li', 'settings-empty-line', t('Nothing yet.')));
  }
  function listItem(text, remove) {
    var li = el('li'), x = el('button', 'list-x', '×'); x.type = 'button'; x.setAttribute('aria-label', t('Remove') + ' ' + text);
    x.addEventListener('click', function () { x.disabled = true; remove().then(bagShow).catch(function () { x.disabled = false; }); });
    li.append(el('span', '', text), x); return li;
  }
  function bagLoad() { api('/api/bag').then(bagShow).catch(function () {}); }
  if ($('bag-always-add')) {
    $('bag-once-day').value = isoToday(1);
    var addAlways = function () { var v = $('bag-always').value.trim(); if (!v) return; api('/api/bag', { always_add: v }).then(function (d) { $('bag-always').value = ''; bagShow(d); }).catch(function () {}); };
    var addOnce = function () { var v = $('bag-once-item').value.trim(); if (!v || !$('bag-once-day').value) return; api('/api/bag', { once_add: { day: $('bag-once-day').value, item: v } }).then(function (d) { $('bag-once-item').value = ''; bagShow(d); }).catch(function () {}); };
    $('bag-always-add').addEventListener('click', addAlways);
    $('bag-always').addEventListener('keydown', function (e) { if (e.key === 'Enter') addAlways(); });
    $('bag-once-add').addEventListener('click', addOnce);
    $('bag-once-item').addEventListener('keydown', function (e) { if (e.key === 'Enter') addOnce(); });
    $('bag-show').addEventListener('click', function () {
      api('/api/bag').then(function (d) {
        if (d.card) bagCard(d.card, $('bag-preview')); else $('bag-preview').textContent = t('No school day in the coming week.');
      }).catch(function () {});
    });
    window.addEventListener('jarvis:pane', function (e) { if (e.detail && window.paneHas && window.paneHas(e.detail.pane, 'bag-always')) bagLoad(); });
  }

  /* ---------- the journal in Settings ---------- */
  var jEntries = [], jAllCache = [], jShown = 20, jMood = null, jQuery = '', jConfirm = false;
  function jSetMood(m) {
    jMood = m;
    document.querySelectorAll('.journal-mood').forEach(function (b) { var on = Number(b.dataset.mood) === m; b.classList.toggle('on', on); b.setAttribute('aria-checked', on ? 'true' : 'false'); });
  }
  function jFillDay() {
    var day = $('journal-day').value, e = jAllCache.find(function (x) { return x.day === day; });
    $('journal-text').value = e ? e.text : ''; jSetMood(e ? e.mood : null);
    $('journal-delete').hidden = !e; $('journal-delete').textContent = t('Delete this day'); jConfirm = false;
  }
  function jList() {
    var list = $('journal-list'); list.textContent = '';
    if (!jEntries.length) { list.append(el('li', 'settings-empty-line', jQuery ? t('Nothing found.') : t('Nothing written yet.'))); $('journal-more').hidden = true; return; }
    jEntries.slice(0, jShown).forEach(function (e) {
      var li = el('li', 'journal-entry');
      var top = el('div', 'journal-date', dayName(e.day, true) + (e.mood ? '  ' + MOODS[e.mood] : ''));
      var edit = el('button', 'reply-tool', t('Edit')); edit.type = 'button';
      edit.addEventListener('click', function () { $('journal-day').value = e.day; jFillDay(); $('journal-text').focus(); });
      top.append(edit); li.append(top, el('div', 'journal-body', e.text)); list.append(li);
    });
    $('journal-more').hidden = jEntries.length <= jShown;
  }
  function jLoad() {
    var q = jQuery;
    return api('/api/journal' + (q ? '?q=' + encodeURIComponent(q) : '')).then(function (d) {
      jEntries = d.entries; if (!q) jAllCache = d.entries; jShown = 20; jList();
      if (!q) {
        $('journal-nudge').checked = d.config.nudge; if (document.activeElement !== $('journal-time')) $('journal-time').value = d.config.time;
        $('journal-day').max = d.today; if (!$('journal-day').value) $('journal-day').value = d.today;
        jFillDay();
      }
    }).catch(function (e) { $('journal-status').textContent = e.message; });
  }
  if ($('journal-save')) {
    document.querySelectorAll('.journal-mood').forEach(function (b) { b.addEventListener('click', function () { var m = Number(b.dataset.mood); jSetMood(jMood === m ? null : m); }); });
    $('journal-day').addEventListener('change', jFillDay);
    $('journal-save').addEventListener('click', function () {
      var day = $('journal-day').value; if (!day) return;
      api('/api/journal', { day: day, text: $('journal-text').value, mood: jMood }).then(function (d) {
        $('journal-status').textContent = d.entry ? t('Saved. It stays on this PC only.') : t('Deleted.');
        jQuery = ''; $('journal-find').value = ''; return jLoad();
      }).catch(function (e) { $('journal-status').textContent = e.message; });
    });
    $('journal-delete').addEventListener('click', function () {
      if (!jConfirm) { jConfirm = true; $('journal-delete').textContent = t('Click again to delete'); return; }
      api('/api/journal', { delete: $('journal-day').value }).then(function () { $('journal-status').textContent = t('Deleted.'); jQuery = ''; return jLoad(); })
        .catch(function (e) { $('journal-status').textContent = e.message; });
    });
    var findTimer = null;
    $('journal-find').addEventListener('input', function () { clearTimeout(findTimer); findTimer = setTimeout(function () { jQuery = $('journal-find').value.trim(); jLoad(); }, 250); });
    $('journal-more').addEventListener('click', function () { jShown += 20; jList(); });
    $('journal-nudge').addEventListener('change', function () { api('/api/journal', { config: { nudge: $('journal-nudge').checked } }).catch(function () {}); });
    $('journal-time').addEventListener('change', function () { api('/api/journal', { config: { time: $('journal-time').value } }).catch(function (e) { $('journal-status').textContent = e.message; }); });
    window.addEventListener('jarvis:pane', function (e) { if (e.detail && window.paneHas && window.paneHas(e.detail.pane, 'journal-save')) jLoad(); });
  }

  /* ---------- what a chat reply carries ---------- */
  window.JarvisComfort = {
    reply: function (data) {
      if (data.bag) bagCard(data.bag);
      if (Array.isArray(data.journal) && data.journal.length) journalCard(data.journal);
      if (data.tidy) tidyCard(data.tidy, null, tidyLoad);
      if (data.open === 'journal') openJournal();
    },
    game: function () { return gameState; }
  };
})();
