/* The Minimal interface (Settings > Appearance > Interface > Layout).
   Minimal is a second arrangement of the same Jarvis, not a second Jarvis: switching moves Classic's own conversation, message
   box (with its draft, edit, "/" suggestions and mic), chat list and top-bar indicators into the Minimal columns, and back.
   Its buttons press Classic's buttons, and it shows the real state: the status line and the reactor follow the mic, the answer
   being written, the voice and calls; the system column draws the same /api/system data as Classic's charts; the countdown
   line comes from your countdowns. The choice is saved in this browser (localStorage "jarvis-ui-mode"). */
(function () {
  'use strict';
  var root = document.documentElement, KEY = 'jarvis-ui-mode';
  function $(id) { return document.getElementById(id); }
  function tr(s) { return window.JarvisI18n ? window.JarvisI18n.t(s) : s; }
  function get() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function save(v) { try { localStorage.setItem(KEY, v); } catch (e) {} }
  function minimal() { return root.getAttribute('data-ui') === 'minimal'; }
  var shell = $('m-shell'); if (!shell) return;

  /* ---------- switching: the same elements, moved between the two layouts ---------- */
  var PARTS = [['chat-list', 'm-chat-slot'], ['conversation', 'm-log'], ['thinking', 'm-log'], ['live-screen', 'm-log'],
               ['composer', 'm-input-slot'], ['undo-toast', 'm-shell'], ['timer-chip', 'm-chips'], ['wake-chip', 'm-chips'], ['game-chip', 'm-chips'], ['aware-badge', 'm-chips']];
  var homes = {};
  function place(toMinimal) {
    var focused = document.activeElement, caret = focused && focused.id === 'message' ? [focused.selectionStart, focused.selectionEnd] : null;
    PARTS.forEach(function (p) {
      var el = $(p[0]); if (!el) return;
      if (!homes[p[0]]) { homes[p[0]] = document.createComment('home of #' + p[0]); el.parentNode.insertBefore(homes[p[0]], el); }
      if (toMinimal) {
        var slot = $(p[1]);
        if (p[0] === 'composer') slot.insertBefore(el, $('m-note')); else slot.appendChild(el);
      } else homes[p[0]].parentNode.insertBefore(el, homes[p[0]].nextSibling);
    });
    if (focused && focused !== document.body && document.contains(focused)) {        /* moving an element drops its focus */
      try { focused.focus({ preventScroll: true }); if (caret) focused.setSelectionRange(caret[0], caret[1]); } catch (e) {}
    }
  }
  function apply(mode, initial) {
    var on = mode === 'minimal';
    if (on) root.setAttribute('data-ui', 'minimal'); else root.removeAttribute('data-ui');
    place(on);
    var sel = $('ui-mode'); if (sel) sel.value = on ? 'minimal' : 'classic';
    if (on) { refresh(true); drawStats(); loadCountdown(); stick = true; toBottom(); }
    else if (!initial && typeof window.scrollTo === 'function') window.scrollTo(0, document.body.scrollHeight);
    window.dispatchEvent(new CustomEvent('jarvis:ui-mode', { detail: { mode: on ? 'minimal' : 'classic' } }));
  }
  var sel = $('ui-mode');
  if (sel) sel.addEventListener('change', function () { save(sel.value); apply(sel.value); });
  /* Settings gives the focus back to Classic's Settings button, which is hidden in Minimal: the one in the top bar takes it */
  var panel = $('settings'), wasOpen = false;
  if (panel) new MutationObserver(function () {
    var open = !panel.classList.contains('hidden');
    if (wasOpen && !open && minimal() && (!document.activeElement || document.activeElement === document.body || panel.contains(document.activeElement) || document.activeElement.id === 'open-settings')) $('m-settings').focus();
    wasOpen = open;
  }).observe(panel, { attributes: true, attributeFilter: ['class'] });

  /* ---------- buttons: they press Classic's ---------- */
  function press(id) { var b = $(id); if (b) b.click(); }
  $('m-settings').addEventListener('click', function () { press('open-settings'); });
  $('m-new').addEventListener('click', function () { press('new-chat'); var m = $('message'); if (m) m.focus(); });
  $('m-delete').addEventListener('click', function () { press('delete-chat'); });
  $('m-voice').addEventListener('click', function () { press('voice-toggle'); refresh(true); });
  $('m-computer').addEventListener('click', function () { press('computer-mode'); refresh(true); });
  $('m-call').addEventListener('click', function () {
    if (callOn() && window.JarvisCall) window.JarvisCall.hangup(); else press('call-button');
    refresh(true);
  });

  /* ---------- the real state: status line, reactor, button labels ---------- */
  function callOn() {
    var s = $('call-screen');
    return !!(s && !s.classList.contains('hidden') && s.dataset.phase && s.dataset.phase !== 'idle' && s.dataset.phase !== 'ended');
  }
  function state() {
    var mic = $('mic'), send = document.querySelector('#composer .send-button'), think = $('thinking'), call = callOn(), phase = call ? $('call-screen').dataset.phase : '';
    return {
      listening: !!(mic && mic.classList.contains('recording')) || phase === 'listening',
      speaking: root.hasAttribute('data-speaking'),
      thinking: !!(think && !think.classList.contains('hidden')) || !!(send && send.classList.contains('stop-mode')),
      call: call,
      voice: ($('voice-toggle') || {}).getAttribute ? $('voice-toggle').getAttribute('aria-pressed') === 'true' : false,
      computer: ($('computer-mode') || {}).getAttribute ? $('computer-mode').getAttribute('aria-pressed') === 'true' : false
    };
  }
  var last = {};
  function setText(el, text) { if (el.textContent !== text) el.textContent = text; }
  function setPressed(el, on) { var v = on ? 'true' : 'false'; if (el.getAttribute('aria-pressed') !== v) el.setAttribute('aria-pressed', v); }
  function refresh(force) {
    if (!minimal()) return;
    var s = state(), key = JSON.stringify(s);
    if (!force && key === last.key) return;
    last.key = key;
    setText($('m-status'), s.listening ? tr('Listening…') : s.speaking ? tr('Speaking…') : s.thinking ? tr('Thinking…') : s.call ? tr('On a call') : '');
    var r = $('m-reactor'), st = s.speaking ? 'speaking' : (s.listening || s.thinking || s.call) ? 'busy' : 'idle';
    if (r.getAttribute('data-state') !== st) { r.setAttribute('data-state', st); if (st === 'speaking') speechStarted(); else speechEnded(); }
    setText($('m-voice'), tr(s.voice ? 'Voice on' : 'Voice off')); setPressed($('m-voice'), s.voice);
    setText($('m-call'), tr(s.call ? 'End call' : 'Call')); setPressed($('m-call'), s.call);
    setText($('m-computer'), tr(s.computer ? 'Computer on' : 'Computer off')); setPressed($('m-computer'), s.computer);
    var conv = $('conversation'); $('m-empty').hidden = !!(conv && conv.children.length);
  }
  setInterval(refresh, 100);

  /* ---------- speaking: the reactor pulses with the voice ---------- */
  /* the natural voices report their real loudness; the browser voice reports each word; otherwise ~5 beats a second */
  var level = 0, lastSignal = 0, speakStart = 0, decayT = 0, beatI = 0;
  function setLevel(v) { level = v; $('m-reactor').style.setProperty('--lvl', v.toFixed(3)); }
  function beat() { setLevel(0.55 + Math.random() * 0.45); clearTimeout(decayT); decayT = setTimeout(function () { setLevel(0.12); }, 130); }
  function speechStarted() { speakStart = Date.now(); lastSignal = 0; setLevel(0.12); }
  function speechEnded() { clearInterval(beatI); beatI = 0; clearTimeout(decayT); setLevel(0); }
  window.addEventListener('jarvis:speech-beat', function () { if (!minimal()) return; lastSignal = Date.now(); if (beatI) { clearInterval(beatI); beatI = 0; } beat(); });
  window.addEventListener('jarvis:speech-level', function (e) {
    if (!minimal() || !e.detail) return; lastSignal = Date.now();
    if (beatI) { clearInterval(beatI); beatI = 0; }
    setLevel(Math.max(+e.detail.level || 0, level * 0.55));
  });
  setInterval(function () {
    if (!minimal() || $('m-reactor').getAttribute('data-state') !== 'speaking') return;
    var now = Date.now();
    if (!beatI && now - speakStart > 450 && now - lastSignal > 450) beatI = setInterval(beat, 190);
  }, 100);

  /* ---------- the conversation stays at the newest message ---------- */
  var log = $('m-log'), stick = true;
  function toBottom() { log.scrollTop = log.scrollHeight; }
  log.addEventListener('scroll', function () { stick = log.scrollHeight - log.scrollTop - log.clientHeight < 80; });
  new MutationObserver(function (list) {
    if (!minimal()) return;
    var mine = list.some(function (m) { return Array.prototype.some.call(m.addedNodes, function (n) { return n.classList && n.classList.contains('user'); }); });
    if (stick || mine) { stick = true; toBottom(); }
    refresh(true);
  }).observe(log, { childList: true, subtree: true, characterData: true });

  /* ---------- clock ---------- */
  function locale() {                                       /* like the menus: the browser's region when it speaks the same language */
    var l = root.lang || 'en', nav = navigator.language || '';
    if (l === 'ar') return 'ar-u-nu-latn';
    return nav.toLowerCase().indexOf(l + '-') === 0 ? nav : l;
  }
  function clock() {
    var d = new Date(), p = function (n) { return String(n).padStart(2, '0'); };
    setText($('m-time'), p(d.getHours()) + ':' + p(d.getMinutes()));
    var date; try { date = d.toLocaleDateString(locale(), { weekday: 'long', day: 'numeric', month: 'long' }); } catch (e) { date = d.toDateString(); }
    setText($('m-date'), date);
  }
  clock(); setInterval(clock, 1000);

  /* ---------- system: CPU, GPU, RAM and VRAM from the same data as Classic's charts ---------- */
  var N = 36, hist = { cpu: [], gpu: [], ram: [], vram: [] }, latest = null;
  function push(k, v) { if (v == null || isNaN(v)) return; var a = hist[k]; a.push(Math.max(0, Math.min(100, v))); while (a.length > N) a.shift(); }
  window.addEventListener('jarvis:system', function (e) {
    var d = e.detail || {}; latest = d;
    push('cpu', d.cpu);
    if (d.gpu && d.gpu.util != null) push('gpu', d.gpu.util);
    if (d.ram) push('ram', d.ram.percent);
    if (d.gpu && d.gpu.mem_total_mb) push('vram', 100 * d.gpu.mem_used_mb / d.gpu.mem_total_mb);
    if (minimal()) drawStats();
  });
  function sysOn() { try { return localStorage.getItem('jarvis-sysmon') !== '0'; } catch (e) { return true; } }
  var SVGNS = 'http://www.w3.org/2000/svg';
  function drawStats() {
    var box = $('m-stats'); if (!box) return;
    var shown = sysOn();
    box.parentNode.querySelector('.m-label').hidden = !shown; box.hidden = !shown;
    if (!shown) return;
    var d = latest || {}, rows = [];
    if (hist.cpu.length) rows.push(['cpu', 'CPU', '']);
    if (hist.gpu.length) rows.push(['gpu', 'GPU', '']);
    if (hist.ram.length) rows.push(['ram', 'RAM', d.ram && d.ram.used_gb != null ? ' · ' + d.ram.used_gb.toFixed(1) + ' GB' : '']);
    if (hist.vram.length) rows.push(['vram', 'VRAM', d.gpu && d.gpu.mem_used_mb != null ? ' · ' + (d.gpu.mem_used_mb / 1024).toFixed(1) + ' GB' : '']);
    if (!rows.length) { if (!box.querySelector('.m-stat-none')) { box.textContent = ''; var p = document.createElement('p'); p.className = 'm-stat-none'; p.textContent = tr('Waiting for the first readings…'); box.appendChild(p); } return; }
    var none = box.querySelector('.m-stat-none'); if (none) none.remove();
    rows.forEach(function (r) {
      var k = r[0], a = hist[k], v = a[a.length - 1], hot = v >= 90, row = box.querySelector('[data-k="' + k + '"]');
      if (!row) {
        row = document.createElement('div'); row.className = 'm-stat'; row.setAttribute('data-k', k);
        row.innerHTML = '<div class="m-stat-head"><span></span><span></span></div>';
        var svg = document.createElementNS(SVGNS, 'svg'); svg.setAttribute('viewBox', '0 0 200 36'); svg.setAttribute('preserveAspectRatio', 'none'); svg.setAttribute('role', 'img');
        svg.appendChild(document.createElementNS(SVGNS, 'polygon')); svg.appendChild(document.createElementNS(SVGNS, 'polyline'));
        row.appendChild(svg); box.appendChild(row);
      }
      var spans = row.querySelectorAll('.m-stat-head span'), color = hot ? 'var(--m-red)' : 'var(--m-accent)';
      setText(spans[0], r[1]); setText(spans[1], Math.round(v) + '%' + r[2]); spans[1].style.color = color;
      var W = 200, H = 36, off = N - a.length;              /* newest reading at the right edge; the line fills in from the right */
      var pts = a.map(function (x, i) { return ((off + i) * W / (N - 1)).toFixed(1) + ',' + (H - 1 - x / 100 * (H - 2)).toFixed(1); }).join(' ');
      var svg2 = row.querySelector('svg'), poly = svg2.querySelector('polygon'), line = svg2.querySelector('polyline');
      line.setAttribute('points', pts); line.style.stroke = color;
      poly.setAttribute('points', (off * W / (N - 1)).toFixed(1) + ',' + H + ' ' + pts + ' ' + W + ',' + H);
      poly.style.fill = hot ? 'color-mix(in srgb,var(--m-red) 14%,transparent)' : 'color-mix(in srgb,var(--m-accent) 10%,transparent)';
      svg2.setAttribute('aria-label', tr('{name} usage over time, now {n} percent').replace('{name}', r[1]).replace('{n}', Math.round(v)) + (hot ? tr(', high') : ''));
    });
  }

  /* ---------- the countdown line: your Christmas countdown, or else your next one ---------- */
  function loadCountdown() {
    fetch('/api/countdowns').then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      var items = ((d && d.items) || []).filter(function (c) { return !c.past; });
      var c = items.filter(function (x) { return /christmas|xmas|no[eë]l|weihnacht|navidad|natale|natal|kerst|bo[żz]e|クリスマス|圣诞|성탄|크리스마스|الميلاد|חג המולד/i.test(x.name); })[0] || items[0];
      var p = $('m-count'), sep = $('m-sep');
      p.hidden = sep.hidden = !c; if (!c) return;
      /* [brackets] mark the part in the accent colour, so a translation can put it where its language wants it */
      var tpl = c.on ? (c.left === 0 ? tr('{name}: [last day]') : c.left === 1 ? tr('{name}: [1 day] left') : tr('{name}: [{n} days] left'))
              : c.days === 0 ? tr('{name} starts [today]') : c.days === 1 ? tr('[1 day] to {name}') : tr('[{n} days] to {name}');
      var n = c.on ? c.left : c.days;
      p.textContent = '';
      tpl.split(/(\[[^\]]*\]|\{name\})/).forEach(function (part) {
        if (!part) return;
        if (part === '{name}') p.appendChild(document.createTextNode(c.name));
        else if (part.charAt(0) === '[') { var b = document.createElement('b'); b.textContent = part.slice(1, -1).replace('{n}', n); p.appendChild(b); }
        else p.appendChild(document.createTextNode(part.replace('{n}', n)));
      });
    }).catch(function () {});
  }
  setInterval(function () { if (minimal()) loadCountdown(); }, 10 * 60 * 1000);
  window.addEventListener('jarvis:reply', function (e) { if (minimal() && e.detail && /countdown|vacation|holiday|days/i.test(e.detail.text || '')) loadCountdown(); });

  /* new menu language: the words this script writes */
  window.addEventListener('jarvis:ui-language', function () { refresh(true); drawStats(); loadCountdown(); clock(); });

  apply(get() === 'minimal' ? 'minimal' : 'classic', true);
  window.JarvisMinimal = { apply: function (m) { save(m); apply(m); }, state: state, level: function () { return level; } };
})();
