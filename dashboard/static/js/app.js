/* App shell: router, top bar, status poller, alerts. */
const NAV = [['live', 'eye'], ['sensors', 'pulse'], ['data', 'table'], ['lab', 'flask'], ['train', 'cpu'], ['hardware', 'board'], ['settings', 'sliders'], ['guide', 'book']];
const App = {
  snap: null, offline: false, route: 'live', page: null, inflight: false, sound: store.get('sound', '0') === '1', audio: null, lastBeep: 0,

  async start(mode) {
    try {
      await api.post('/api/engine', { action: 'start', mode, source: store.get('source', 'esp32'), log: true });
      toast(mode === 'demo' ? t('toast.demo') : t('toast.live'));
    } catch (e) { toast(e.message, true); }
    this.poll();
  },
  async stop() { try { await api.post('/api/engine', { action: 'stop' }); toast(t('toast.stopped')); } catch (e) { toast(e.message, true); } this.poll(); },

  navigate(route) {
    if (!Pages[route]) route = 'live';
    if (this.page && this.page.destroy) { try { this.page.destroy(); } catch (e) { /* page already gone */ } }
    this.route = route; this.page = Pages[route];
    $$('#nav button').forEach(b => b.toggleAttribute('aria-current', b.dataset.r === route) || (b.dataset.r !== route && b.removeAttribute('aria-current')));
    $$('#nav button').forEach(b => { if (b.dataset.r === route) b.setAttribute('aria-current', 'page'); });
    this.renderTop();
    const root = $('#page'); root.innerHTML = '';
    try { const r = this.page.render(root); if (r && r.catch) r.catch(e => this.fail(root, e)); } catch (e) { this.fail(root, e); }
    window.scrollTo(0, 0);
  },
  fail(root, e) { root.innerHTML = `<div class="notice bad">${icon('alert')}<div>${esc(e.message || e)}</div></div>`; },

  renderNav() {
    $('#nav').innerHTML = NAV.map(([r, ic]) => `<button data-r="${r}" ${r === this.route ? 'aria-current="page"' : ''}>${icon(ic)}<span>${t('nav.' + r)}</span></button>`).join('');
    $$('#nav button').forEach(b => b.onclick = () => { location.hash = b.dataset.r; });
  },

  PALETTES: [['navygold', '#08101f', '#dcb450'], ['gold', '#111112', '#dcb450'], ['black', '#080808', '#dcb450'], ['burgundy', '#14090d', '#dcb450'], ['emerald', '#07130f', '#dcb450'], ['tealgold', '#08151a', '#dcb450'], ['plum', '#120b1c', '#dcb450'], ['brown', '#130d08', '#dcb450'], null, ['blue', '#090e1b', '#5b8cff'], ['teal', '#0b1213', '#2dd4bf'], ['violet', '#100d1c', '#9d86f7'], ['silver', '#0f1012', '#cfd6e2']],
  palMenu() {
    const old = $('.pal-pop'); if (old) { old.remove(); return; }
    const cur = document.documentElement.dataset.palette || 'gold', wrap = $('.pal-wrap');
    const pop = document.createElement('div'); pop.className = 'pal-pop'; pop.setAttribute('role', 'menu');
    pop.innerHTML = this.PALETTES.map(x => !x ? '<hr>' : `<button role="menuitemradio" aria-checked="${x[0] === cur}" data-pal="${x[0]}"><span class="pal-sw" style="background:linear-gradient(135deg, ${x[1]} 50%, ${x[2]} 50%)"></span>${t('pal.' + x[0])}</button>`).join('');
    wrap.appendChild(pop);
    pop.querySelectorAll('[data-pal]').forEach(b => b.onclick = () => {
      const k = b.dataset.pal; if (k === 'gold') delete document.documentElement.dataset.palette; else document.documentElement.dataset.palette = k;
      store.set('palette', k); pop.remove(); if (this.page && this.page.chart) this.page.chart.draw();
    });
    const close = (ev) => { if (!pop.contains(ev.target)) { pop.remove(); document.removeEventListener('click', close); } };
    setTimeout(() => document.addEventListener('click', close), 0);
  },

  renderTop() {
    const r = this.route, dark = document.documentElement.dataset.theme !== 'light';
    $('#top').innerHTML = `<div><h1>${t('nav.' + r)}</h1><div class="sub">${t('sub.' + r)}</div></div><span class="spacer"></span>
      <span class="pill" id="enginePill"><span class="dot" id="engDot"></span><span id="engTxt"></span></span>
      <span id="engBtns"></span>
      <button class="icon-btn" id="soundBtn" aria-pressed="${this.sound}" title="${t('top.sound')}" aria-label="${t('top.sound')}">${icon(this.sound ? 'volume' : 'mute')}</button>
      <span class="pal-wrap"><button class="icon-btn" id="palBtn" title="${t('top.palette')}" aria-label="${t('top.palette')}" aria-haspopup="true">${icon('palette')}</button></span>
      <button class="icon-btn" id="themeBtn" title="${t('top.theme')}" aria-label="${t('top.theme')}">${icon(dark ? 'sun' : 'moon')}</button>
      <button class="icon-btn" id="langBtn" title="Language" aria-label="Language" style="width:auto;padding:0 12px;gap:6px;display:inline-flex;align-items:center">${icon('globe')}<b>${I18N.lang === 'ar' ? 'EN' : 'ع'}</b></button>`;
    $('#soundBtn').onclick = () => {
      this.sound = !this.sound; store.set('sound', this.sound ? '1' : '0');
      if (this.sound) { try { this.audio = this.audio || new (window.AudioContext || window.webkitAudioContext)(); this.beep(); } catch (e) { /* audio unavailable */ } }
      $('#soundBtn').setAttribute('aria-pressed', this.sound); $('#soundBtn').innerHTML = icon(this.sound ? 'volume' : 'mute');
    };
    $('#themeBtn').onclick = () => { const n = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light'; document.documentElement.dataset.theme = n; store.set('theme', n); this.renderTop(); if (this.page && this.page.chart) this.page.chart.draw(); this.updateTop(); };
    $('#palBtn').onclick = (e) => { e.stopPropagation(); this.palMenu(); };
    $('#langBtn').onclick = () => this.setLang(I18N.lang === 'ar' ? 'en' : 'ar');
    this.updateTop();
  },

  updateTop() {
    const s = this.snap; if (!$('#engTxt')) return;
    const dot = $('#engDot'), txt = $('#engTxt'), btns = $('#engBtns');
    let html;
    if (this.offline || !s) { dot.className = 'dot bad'; txt.textContent = t('top.offline'); html = ''; }
    else if (s.engine.running) {
      dot.className = 'dot on';
      txt.innerHTML = `${s.engine.mode === 'demo' ? t('top.mode.demo') : t('top.mode.live')} <span class="faint">|</span> <span class="num">${Math.round(s.engine.fps)} FPS</span>`;
      html = `<button class="btn danger" data-act="stop">${icon('stop')}${t('live.stop')}</button>`;
    } else {
      dot.className = 'dot'; txt.textContent = t('top.idle');
      html = `<button class="btn" data-act="start-demo">${icon('eye')}${t('live.demo')}</button><button class="btn primary" data-act="start-live">${icon('play')}${t('live.start')}</button>`;
    }
    if (btns.dataset.h !== html) { btns.innerHTML = html; btns.dataset.h = html; btns.style.cssText = 'display:inline-flex;gap:8px'; }
  },

  setLang(l) {
    I18N.lang = l; store.set('lang', l); document.documentElement.lang = l; document.documentElement.dir = l === 'ar' ? 'rtl' : 'ltr';
    this.renderNav(); this.navigate(this.route);
  },

  beep() {
    if (!this.audio) return; const a = this.audio, o = a.createOscillator(), g = a.createGain();
    o.type = 'square'; o.frequency.value = 880; g.gain.value = .07; o.connect(g); g.connect(a.destination); o.start(); o.stop(a.currentTime + .25);
  },

  async poll() {
    if (this.inflight) return; this.inflight = true;
    try {
      const r = await fetch('/api/status', { cache: 'no-store' }); this.snap = await r.json(); this.offline = false;
    } catch (e) { this.offline = true; }
    this.inflight = false;
    this.updateTop();
    const s = this.snap; if (!s || this.offline) return;
    const st = s.engine.running ? s.detect.state : 'N';
    $('#logo').setAttribute('class', 'logo s' + st);
    const al = $('#alertbar'), drowsy = s.engine.running && st === '2';
    al.classList.toggle('show', drowsy); if (drowsy) al.querySelector('span').textContent = t('alert.drowsy', { s: s.detect.closed_seconds.toFixed(1) });
    if (drowsy && this.sound && Date.now() - this.lastBeep > 900) { this.lastBeep = Date.now(); this.beep(); }
    document.title = (drowsy ? '⚠ ' : '') + 'DrowsyGuard';
    if (this.page && this.page.update) { try { this.page.update(s); } catch (e) { console.error(e); } }
  },

  init() {
    const al = document.createElement('div'); al.id = 'alertbar'; al.className = 'alertbar'; al.setAttribute('role', 'alert');
    al.style.margin = '16px 24px 0'; al.innerHTML = icon('alert') + '<span></span>'; $('#top').after(al);
    document.addEventListener('click', e => {
      const b = e.target.closest('[data-act]'); if (!b) return; const a = b.dataset.act;
      if (a === 'start-live') this.start('live'); else if (a === 'start-demo') this.start('demo'); else if (a === 'stop') this.stop();
      else if (a === 'snapshot') window.open('/api/snapshot.jpg', '_blank');
      else if (a.startsWith('cmd-')) api.post('/api/engine/command', { name: a.slice(4) }).then(() => toast(t('toast.cmd'))).catch(err => toast(err.message, true));
    });
    document.addEventListener('change', e => { if (e.target.id === 'srcSel') store.set('source', e.target.value); });
    window.addEventListener('hashchange', () => this.navigate(location.hash.slice(1)));
    this.route = Pages[location.hash.slice(1)] ? location.hash.slice(1) : 'live';
    this.renderNav(); this.navigate(this.route);
    this.poll(); setInterval(() => this.poll(), 250);
  },
};
document.addEventListener('DOMContentLoaded', () => App.init());
