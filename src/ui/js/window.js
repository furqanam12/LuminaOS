/* LuminaOS app window chrome: Win11 caption buttons + snap layouts, macOS-style motion */
(function () {
  const L = window.Lumina;
  const M = parseInt(L.qs.get('m') || '16', 10);
  let ARGS = [];
  try { ARGS = JSON.parse(L.qs.get('args') || '[]'); } catch (e) { }
  const SNAP = [
    { cols: '1fr 1fr', rows: '1fr', cells: [['left', '1/2', '1/2'], ['right', '2/3', '1/2']] },
    { cols: '2fr 1fr', rows: '1fr', cells: [['left', '1/2', '1/2'], ['right', '2/3', '1/2']] },
    { cols: '1fr 1fr 1fr', rows: '1fr', cells: [['left3', '1/2', '1/2'], ['center3', '2/3', '1/2'], ['right3', '3/4', '1/2']] },
    { cols: '1fr 1fr', rows: '1fr 1fr', cells: [['tl', '1/2', '1/2'], ['tr', '2/3', '1/2'], ['bl', '1/2', '2/3'], ['br', '2/3', '2/3']] },
    { cols: '1fr 1fr', rows: '1fr 1fr', cells: [['left', '1/2', '1/3'], ['tr', '2/3', '1/2'], ['br', '2/3', '2/3']] },
    { cols: '1fr', rows: '1fr', cells: [['max', '1/2', '1/2']] },
  ];

  const APP = (location.pathname.match(/apps\/([^./]+)\.html/) || [])[1] || '';
  // Read the live setting: Lumina.settings is refreshed after init() resolves,
  // so a cached copy captured at load time would stay stale.
  const motionOn = () => !!(L.settings && (L.motionOn ? L.motionOn() : !L.settings.reduceMotion));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const tr = (k, en, vars) => (L.tr ? L.tr(k, en, vars) : (en != null ? en : k));
  let winAnim = null;
  const stopWinAnim = () => { try { if (winAnim) winAnim.cancel(); } catch (e) { } winAnim = null; };
  // Clear the minimise pose.  The shrink animation fills forwards (opacity 0),
  // so a window restored after the 3 s minimising flag expired stayed mapped,
  // focused and invisible unless the fill is cancelled here.
  const showWin = () => {
    const w = document.getElementById('win');
    stopWinAnim();
    if (w) {
      try { if (L.motion && L.motion.cancel) L.motion.cancel(w); } catch (e) { }
      w.style.opacity = ''; w.style.transform = '';
    }
    return w;
  };
  // The current visual pose of the window, so a close that interrupts a
  // minimise/restore starts from what is on screen instead of snapping.
  function currentPose(w) {
    try {
      const cs = getComputedStyle(w);
      return { opacity: cs.opacity || '1', transform: cs.transform && cs.transform !== 'none' ? cs.transform : 'none' };
    } catch (e) { return { opacity: '1', transform: 'none' }; }
  }
  const play = (el, frames, opts) => (L.motion && L.motion.play ? L.motion.play(el, frames, opts) : null);
  const animateWin = (el, frames, opts) => {
    if (!el) return null;
    el.classList.add('animating');
    const a = play(el, frames, opts);
    const clear = () => { try { el.classList.remove('animating'); } catch (e) { } };
    if (a && a.finished) a.finished.then(clear, clear); else clear();
    return a;
  };

  // The dock publishes the screen-space centre of every icon.  Windows use it
  // to collapse toward the real icon rather than a hard-coded point below the
  // screen; the native window still clips the transform, so the target is used
  // for direction/origin while the visible shrink stays in bounds.
  L.dockIcons = L.dockIcons || {};
  L.on('dockrect', d => { if (d && d.icons) L.dockIcons = d.icons; });
  function dockIcon() {
    let icons = L.dockIcons || {};
    if (!Object.keys(icons).length) {
      try { icons = (JSON.parse(localStorage.getItem('lumina-dock-icons') || '{}') || {}).icons || {}; } catch (e) { icons = {}; }
    }
    if (APP) {
      const hit = Object.keys(icons).find(k => k === APP || k === 'lumina-' + APP + '.desktop' || k.indexOf('lumina-' + APP + '.') === 0);
      if (hit) return icons[hit];
    }
    const keys = Object.keys(icons);
    return keys.length ? icons[keys[keys.length - 1]] : null;
  }
  function launchOrigin() {
    try {
      const d = JSON.parse(localStorage.getItem('lumina-launch-origin') || '{}');
      const match = d && (d.id === APP || d.id === 'lumina-' + APP + '.desktop' || (d.id || '').indexOf('lumina-' + APP + '.') === 0);
      if (match && d.t && Date.now() - d.t < 6000) return d;
    } catch (e) { }
    return null;
  }
  function minimizeVector() {
    const p = dockIcon();
    const sx = window.screenX != null ? window.screenX : (window.screenLeft || 0);
    const sy = window.screenY != null ? window.screenY : (window.screenTop || 0);
    const ww = window.outerWidth || innerWidth, wh = window.outerHeight || innerHeight;
    if (!p) return { x: 0, y: innerHeight * 0.55, ox: 50, oy: 95 };
    const dx = p[0] - (sx + ww / 2), dy = p[1] - (sy + wh / 2);
    return {
      x: clamp(dx * 0.16, -innerWidth * 0.16, innerWidth * 0.16),
      y: clamp(dy * 0.35, -innerHeight * 0.08, innerHeight * 0.55),
      ox: dx < -ww * 0.12 ? 15 : dx > ww * 0.12 ? 85 : 50,
      oy: dy > 0 ? 95 : 5,
    };
  }
  // Exposed so shell pages (dock) can drive the one-shot icon animations from
  // their own click handlers; L.ui events are async and can land mid-animation.
  window.__luminaPulse = (id, cls, ms) => {};
  const W = window.LWin = {
    args: ARGS, maximized: false, focused: true, state: 'open',
    init(opts) {
      opts = opts || {};
      document.documentElement.style.setProperty('--m', M + 'px');
      const body = document.body;
      const content = Array.from(body.childNodes);
      body.innerHTML = `<div id="win"><div class="titlebar" id="tb">
          ${opts.icon ? `<img class="ti" src="${opts.icon}" alt="">` : ''}<span class="tt" id="tt" dir="auto">${L.esc(opts.title || document.title)}</span>
          <div id="tbslot" style="display:contents"></div><div class="drag"></div>
          <div class="caps" role="group" aria-label="${tr('win.controls', 'Window controls')}"><button type="button" class="mn" title="${tr('win.minimise', 'Minimise')}" aria-label="${tr('win.minimise', 'Minimise')}">${L.icon('minus')}</button><button type="button" class="mx" title="${tr('win.maximise', 'Maximise')}" aria-label="${tr('win.maximise', 'Maximise')}">${L.icon('max')}</button><button type="button" class="cl" title="${tr('win.close', 'Close')}" aria-label="${tr('win.close', 'Close')}">${L.icon('x')}</button></div>
          <div class="snapfly" id="snapfly"></div>
        </div><div class="win-body" id="wb"></div></div>
        <div id="rzwrap">${['n', 's', 'e', 'w', 'nw', 'ne', 'sw', 'se'].map(e => `<div class="rz ${e}" data-e="${e}"></div>`).join('')}</div>`;
      const wb = document.getElementById('wb');
      content.forEach(n => wb.appendChild(n));
      if (opts.titlebar) document.getElementById('tbslot').innerHTML = opts.titlebar;

      // Grow the window from the icon that launched it.
      const lo = launchOrigin();
      if (lo) {
        const el = document.getElementById('win');
        const sx = window.screenX != null ? window.screenX : (window.screenLeft || 0);
        const sy = window.screenY != null ? window.screenY : (window.screenTop || 0);
        const ww = window.outerWidth || innerWidth, wh = window.outerHeight || innerHeight;
        el.style.transformOrigin = `${clamp((lo.x - sx) / ww * 100, 8, 92)}% ${clamp((lo.y - sy) / wh * 100, 8, 92)}%`;
      }

      const tb = document.getElementById('tb');
      tb.addEventListener('mousedown', e => {
        if (e.button !== 0 || e.target.closest('button,input,.caps,.snapfly,.tab,.nodrag')) return;
        // detail === 2 is the second press of a double-click: maximise once and
        // do not start a move drag.  There is deliberately no separate dblclick
        // handler - two maximise calls in one double-click cancel each other.
        if (e.detail === 2) { L.native('maximize'); return; }
        tb.classList.add('dragging');
        setTimeout(() => tb.classList.remove('dragging'), 400);
        L.native('move', { x: e.screenX, y: e.screenY });
      });
      tb.querySelector('.mn').onclick = () => W.minimize();
      tb.querySelector('.mx').onclick = () => L.native('maximize');
      tb.querySelector('.cl').onclick = () => W.close();
      document.querySelectorAll('.rz').forEach(r => r.addEventListener('mousedown', e => {
        if (e.button === 0) { e.preventDefault(); L.native('resize', { edge: r.dataset.e, x: e.screenX, y: e.screenY }); }
      }));

      // snap layouts flyout (Win11)
      const fly = document.getElementById('snapfly');
      const zoneNames = () => ({
        left: tr('win.snap_left', 'Snap left'), right: tr('win.snap_right', 'Snap right'),
        left3: tr('win.snap_left_third', 'Snap left third'), center3: tr('win.snap_centre_third', 'Snap centre third'),
        right3: tr('win.snap_right_third', 'Snap right third'), tl: tr('win.snap_top_left', 'Snap top left'),
        tr: tr('win.snap_top_right', 'Snap top right'), bl: tr('win.snap_bottom_left', 'Snap bottom left'),
        br: tr('win.snap_bottom_right', 'Snap bottom right'), max: tr('win.maximise', 'Maximise'),
      });
      const ZONE_NAMES = zoneNames();
      fly.innerHTML = SNAP.map(s => `<div class="lay" style="grid-template-columns:${s.cols};grid-template-rows:${s.rows}">${s.cells.map(c => `<i data-z="${c[0]}" role="button" tabindex="0" aria-label="${ZONE_NAMES[c[0]] || 'Snap window'}" style="grid-column:${c[1]};grid-row:${c[2]}"></i>`).join('')}</div>`).join('');
      fly.querySelectorAll('i').forEach(i => {
        i.onclick = () => { fly.classList.remove('on'); L.native('snap', { zone: i.dataset.z }); };
        i.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); i.click(); } };
      });
      L.on('i18n', () => {
        const names = zoneNames();
        fly.querySelectorAll('i').forEach(i => { i.setAttribute('aria-label', names[i.dataset.z] || 'Snap window'); });
      });
      let ht, ot;
      const mx = tb.querySelector('.mx');
      const show = () => { clearTimeout(ot); ht = setTimeout(() => !W.maximized && fly.classList.add('on'), 450); };
      const hide = () => { clearTimeout(ht); ot = setTimeout(() => fly.classList.remove('on'), 300); };
      mx.addEventListener('mouseenter', show); mx.addEventListener('mouseleave', hide);
      fly.addEventListener('mouseenter', () => clearTimeout(ot)); fly.addEventListener('mouseleave', hide);

      let stateReady = false;
      L.on('state', s => {
        const wasMax = W.maximized;
        const wasMin = W.minimized;
        W.maximized = !!s.maximized; W.focused = s.focused !== false; W.minimized = !!s.minimized;
        document.documentElement.classList.toggle('maximized', W.maximized);
        document.documentElement.classList.toggle('inactive', !W.focused);
        mx.innerHTML = L.icon(W.maximized ? 'restore' : 'max');
        mx.title = W.maximized ? tr('win.restore', 'Restore down') : tr('win.maximise', 'Maximise');
        mx.setAttribute('aria-label', mx.title);
        if (stateReady && wasMax !== W.maximized && motionOn()) {
          // Native geometry snaps instantly; a short content settle hides the
          // seam without pretending the window itself was morphed.  The origin
          // sits at the titlebar so maximise reads as growing from the top.
          wb.style.transformOrigin = W.maximized ? '50% 0%' : '50% 50%';
          animateWin(wb, [{ opacity: .9, transform: 'scale(.992)' }, { opacity: 1, transform: 'none' }],
            { duration: 200, easing: 'cubic-bezier(.16,1,.3,1)' });
        }
        stateReady = true;
        if (wasMin && !W.minimized) {
          W.minimizing = false; W._minimized = false;
          const running = winAnim && winAnim.playState === 'running';
          if (!running) showWin();
        }
        if (!W.minimized) W.state = W.maximized ? 'maximized' : 'open';
      });
      L.on('closing', () => W.close());
      L.on('ui', m => { if (m && m.cmd === 'win-minimize-req' && (m.id === APP || m.id === 'lumina-' + APP + '.desktop')) W.minimize(); });
      L.on('restored', () => {
        // Always clear the minimise pose, even when the restore arrives long
        // after our own minimise finished (W.minimizing expires after 3 s):
        // the shrink animation fills forwards at opacity 0, so returning early
        // left the window mapped, focused and invisible.
        if (W._closing) return;
        const own = W.minimizing || W._minimized;
        W.minimizing = false; W._minimized = false; W.state = 'open';
        const w = showWin();
        // Only animate/broadcast when undoing our own minimize.  Un-iconify can
        // arrive on its own (a stale titlebar click, xfwm restore), and a dock
        // pulse for a window that never left would be a phantom.
        if (!own || !w || !motionOn()) { if (own && APP) L.ui('win-restored', { id: APP }); return; }
        const v = W._minVec || minimizeVector();
        w.style.transformOrigin = `${v.ox}% ${v.oy}%`;
        winAnim = animateWin(w, [
          { opacity: 0, transform: `translate(${v.x * 0.8}px, ${v.y * 0.8}px) scale(.34,.26)` },
          { opacity: 1, transform: 'none' },
        ], { duration: 300, easing: 'cubic-bezier(.16,1,.3,1)' });
        if (winAnim) winAnim.finished.catch(() => { });
        if (APP) L.ui('win-restored', { id: APP });
      });
      L.on('args', a => { W.args = a || []; opts.onArgs && opts.onArgs(W.args); });
      document.addEventListener('keydown', e => {
        if (e.key === 'F11') { e.preventDefault(); L.native('maximize'); }
        if (e.ctrlKey && e.key.toLowerCase() === 'w' && opts.ctrlW !== false) { e.preventDefault(); W.close(); }
        // Ctrl+M matches macOS Cmd+M: shrinks in place, does not fly to the dock
        if (e.ctrlKey && e.key.toLowerCase() === 'm' && !e.shiftKey) { e.preventDefault(); W.minimize('keys'); }
      });
      return L.init().then(s => { opts.onReady && opts.onReady(W.args); return s; });
    },
    setTitle(t) { document.getElementById('tt').textContent = t; L.native('title', { title: t }); },
    close() {
      if (W._closing) return;
      W._closing = true; W.state = 'closing';
      const w = document.getElementById('win');
      // Capture the on-screen pose before cancelling a running minimise or
      // restore so an interrupted close never snaps back to full size first.
      const pose = w ? currentPose(w) : { opacity: '1', transform: 'none' };
      stopWinAnim();
      if (!w || !motionOn()) { L.native('close-now'); return; }
      let sent = false;
      const done = () => { if (sent) return; sent = true; L.native('close-now'); };
      w.style.pointerEvents = 'none';
      winAnim = animateWin(w, [{ opacity: pose.opacity, transform: pose.transform }, { opacity: 0, transform: 'scale(.96)' }],
        { duration: 150, easing: 'cubic-bezier(.4,0,.2,1)', fill: 'forwards' });
      if (!winAnim) { done(); return; }
      winAnim.finished.then(done).catch(done);
      setTimeout(done, 260);
    },
    minimize(mode) {
      if (W.minimizing || W._closing) return;
      W.minimizing = true; W.state = 'minimizing';
      stopWinAnim();
      if (APP) L.ui('win-minimize', { id: APP });
      const w = document.getElementById('win');
      if (!w || !motionOn()) { W._minimized = true; L.native('minimize'); setTimeout(() => { W.minimizing = false; }, 3000); return; }
      const v = minimizeVector(); W._minVec = v;
      w.style.transformOrigin = `${v.ox}% ${v.oy}%`;
      const keys = mode === 'keys';
      const frames = keys
        ? [{ opacity: 1, transform: 'none' }, { opacity: .9, transform: 'scale(.94)' }, { opacity: 0, transform: 'scale(.2)' }]
        : [{ opacity: 1, transform: 'none' }, { opacity: .5, transform: `translate(${v.x * 0.45}px, ${v.y * 0.45}px) scale(.55,.45)` }, { opacity: 0, transform: `translate(${v.x}px, ${v.y}px) scale(.2,.16)` }];
      winAnim = animateWin(w, frames, { duration: keys ? 260 : 300, easing: 'cubic-bezier(.4,0,.2,1)', fill: 'forwards' });
      if (!winAnim) { W._minimized = true; L.native('minimize'); setTimeout(() => { W.minimizing = false; }, 3000); return; }
      let sent = false;
      const done = () => { if (sent || W._closing || !W.minimizing) return; sent = true; W._minimized = true; L.native('minimize'); };
      winAnim.finished.then(done).catch(done);
      // never leave the window stuck invisible if the iconify request is lost
      setTimeout(done, 420);
      setTimeout(() => { if (W.minimizing) W.minimizing = false; }, 3000);
    },
  };
})();
