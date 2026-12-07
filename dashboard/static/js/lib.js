/* Shared helpers: DOM, API, icons, toasts, dialogs, charts. */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const fmt = (n, d = 2) => (n === null || n === undefined || Number.isNaN(+n)) ? '—' : (+n).toFixed(d);
const pct = (n, d = 0) => (n === null || n === undefined) ? '—' : (n * 100).toFixed(d) + '%';
const STATES = ['0', '1', '2', '3', 'N'];
const cssVar = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const stateColor = s => cssVar('--s' + (STATES.includes(s) ? s : 'N'));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const store = {
  get(k, d) { try { const v = localStorage.getItem('dg.' + k); return v === null ? d : v; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('dg.' + k, v); } catch (e) { /* storage unavailable */ } },
};

const api = {
  async req(url, opt) {
    let r;
    try { r = await fetch(url, opt); } catch (e) { throw new Error(t('err.offline')); }
    let j = null;
    try { j = await r.json(); } catch (e) { /* not json */ }
    if (!r.ok || (j && j.ok === false)) throw new Error((j && j.error) || (r.status + ' ' + r.statusText));
    return j;
  },
  get(url) { return this.req(url); },
  post(url, body) { return this.req(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body || {}) }); },
};

/* ---------- icons ---------- */
const ICONS = {
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  pulse: '<path d="M3 12h4l2.5-6 4 12 2.5-6H21"/>',
  table: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M9 4v16"/>',
  flask: '<path d="M9 3h6M10 3v6L4.5 19a1.6 1.6 0 0 0 1.4 2.4h12.2a1.6 1.6 0 0 0 1.4-2.4L14 9V3"/><path d="M7.5 14h9"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>',
  board: '<rect x="4" y="7" width="16" height="10" rx="2"/><path d="M8 7V4M12 7V4M16 7V4M8 20v-3M12 20v-3M16 20v-3"/>',
  sliders: '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
  book: '<path d="M4 5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0-2 2V5z"/><path d="M19 18v3H6a2 2 0 0 1-2-2"/>',
  play: '<path d="M7 4.5v15l12-7.5-12-7.5z"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"/>',
  camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
  download: '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>',
  upload: '<path d="M12 16V5M7 9l5-5 5 5M5 20h14"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  alert: '<path d="M12 3 2 20h20L12 3zM12 10v5M12 17.5v.5"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
  car: '<path d="M3 15v-3l2-5h14l2 5v3M3 15h18M3 15v3h3v-3M18 15v3h3v-3"/>',
  volume: '<path d="M4 9v6h4l5 4V5L8 9H4zM17 8.5a5 5 0 0 1 0 7"/>',
  mute: '<path d="M4 9v6h4l5 4V5L8 9H4zM17 9l5 6M22 9l-5 6"/>',
  palette: '<circle cx="12" cy="12" r="9"/><circle cx="8" cy="10" r="1.2"/><circle cx="12" cy="7.5" r="1.2"/><circle cx="16" cy="10" r="1.2"/><path d="M12 21c-1.5 0-2-1-1.6-2 .5-1.2-.4-2.2-1.6-2.2H7"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5 19 19M5 19l1.5-1.5M17.5 6.5 19 5"/>',
  moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
  save: '<path d="M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3"/>',
  wifi: '<path d="M2 9a14 14 0 0 1 20 0M5 12.5a9.5 9.5 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19" r="1"/>',
  folder: '<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6z"/>',
};
const icon = (n, cls = '') => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n] || ''}</svg>`;

/* ---------- toasts / dialogs ---------- */
function toast(msg, bad = false) {
  const el = document.createElement('div');
  el.className = 'toast' + (bad ? ' bad' : '');
  el.textContent = msg;
  $('#toasts').appendChild(el);
  setTimeout(() => el.remove(), bad ? 7000 : 3500);
}
function confirmDialog(title, body, okLabel, danger = false) {
  return new Promise(res => {
    const d = $('#dlg');
    d.innerHTML = `<h3 style="margin:0 0 8px">${esc(title)}</h3><div class="muted">${body}</div>
      <menu><button class="btn ghost" value="no">${esc(t('common.cancel'))}</button>
      <button class="btn ${danger ? 'danger' : 'primary'}" value="yes">${esc(okLabel || t('common.confirm'))}</button></menu>`;
    d.onclose = () => res(d.returnValue === 'yes');
    d.querySelectorAll('button').forEach(b => b.onclick = () => { d.returnValue = b.value; d.close(); });
    d.returnValue = 'no';
    d.showModal();
  });
}

/* ---------- time formatting ---------- */
const hms = s => { s = Math.max(0, Math.floor(s || 0)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return (h ? h + ':' : '') + String(m).padStart(h ? 2 : 1, '0') + ':' + String(x).padStart(2, '0'); };
const clock = ts => new Date(ts * 1000).toLocaleTimeString([], { hour12: false });
const ago = ts => { if (!ts) return '—'; const s = Math.max(0, Date.now() / 1000 - ts); return s < 2 ? t('common.now') : hms(s) + ' ' + t('common.ago'); };
const bytes = n => n > 1e6 ? (n / 1e6).toFixed(1) + ' MB' : n > 1e3 ? (n / 1e3).toFixed(0) + ' KB' : n + ' B';

/* ---------- line chart on canvas (dependency free) ---------- */
class Chart {
  constructor(canvas, o) {
    this.c = canvas; this.ctx = canvas.getContext('2d');
    this.o = Object.assign({ yMin: 0, yMax: 1, ticks: [0, .5, 1], height: 190, fmtX: x => x, fmtY: v => v, lines: [] }, o);
    this.data = null; this.hx = null;
    this.tip = document.createElement('div'); this.tip.className = 'tip'; this.tip.hidden = true;
    canvas.parentElement.style.position = 'relative'; canvas.parentElement.appendChild(this.tip);
    canvas.addEventListener('mousemove', e => { const r = canvas.getBoundingClientRect(); this.hx = e.clientX - r.left; this.draw(); });
    canvas.addEventListener('mouseleave', () => { this.hx = null; this.tip.hidden = true; this.draw(); });
    this.ro = new ResizeObserver(() => this.draw()); this.ro.observe(canvas.parentElement);
  }
  set(data) { this.data = data; this.draw(); }
  draw() {
    const c = this.c, ctx = this.ctx, o = this.o, d = this.data;
    const w = c.parentElement.clientWidth, h = o.height, dpr = window.devicePixelRatio || 1;
    if (!w) return;
    if (c.width !== w * dpr || c.height !== h * dpr) { c.width = w * dpr; c.height = h * dpr; c.style.height = h + 'px'; }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
    const rtl = document.documentElement.dir === 'rtl';
    const L = 40, R = 10, T = 8, B = 22, pw = w - L - R, ph = h - T - B;
    const line = cssVar('--line'), muted = cssVar('--muted');
    ctx.font = '11px ' + cssVar('--num'); ctx.textBaseline = 'middle';
    const yOf = v => T + ph * (1 - (v - o.yMin) / (o.yMax - o.yMin));
    ctx.strokeStyle = line; ctx.fillStyle = muted; ctx.lineWidth = 1; ctx.textAlign = 'right';
    for (const tk of o.ticks) { const y = Math.round(yOf(tk)) + .5; ctx.beginPath(); ctx.moveTo(L, y); ctx.lineTo(w - R, y); ctx.stroke(); ctx.fillText(o.fmtY(tk), L - 6, y); }
    if (!d || !d.x || d.x.length < 2) { ctx.textAlign = 'center'; ctx.fillText(t('common.nodata'), w / 2, h / 2); this._m = null; return; }
    const n = d.x.length, x0 = d.x[0], x1 = d.x[n - 1], span = (x1 - x0) || 1;
    const xOf = v => L + pw * (v - x0) / span;
    // state bands
    if (d.bands) {
      let s = 0;
      while (s < n) {
        let e = s; while (e + 1 < n && d.bands[e + 1] === d.bands[s]) e++;
        if (d.bands[s] && d.bands[s] !== '0') {
          ctx.globalAlpha = .16; ctx.fillStyle = stateColor(d.bands[s]);
          const xa = xOf(d.x[s]), xb = xOf(d.x[Math.min(n - 1, e + 1)]);
          ctx.fillRect(xa, T, Math.max(2, xb - xa), ph);
          ctx.globalAlpha = 1;
        }
        s = e + 1;
      }
    }
    for (const ln of o.lines) { const y = Math.round(yOf(ln.v)) + .5; ctx.setLineDash([4, 4]); ctx.strokeStyle = cssVar(ln.color || '--faint'); ctx.beginPath(); ctx.moveTo(L, y); ctx.lineTo(w - R, y); ctx.stroke(); ctx.setLineDash([]); }
    // x labels
    ctx.fillStyle = muted; ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
    for (let i = 0; i <= 4; i++) { const idx = Math.round((n - 1) * i / 4); ctx.fillText(o.fmtX(d.x[idx], idx), clamp(xOf(d.x[idx]), L + 18, w - R - 18), h - 5); }
    // series
    for (const s of o.series) {
      const vals = d.series[s.key]; if (!vals) continue;
      const col = cssVar(s.color); ctx.strokeStyle = col; ctx.lineWidth = s.width || 1.8; ctx.lineJoin = 'round';
      let open = false; ctx.beginPath();
      vals.forEach((v, i) => {
        if (v === null || v === undefined) { open = false; return; }
        const x = xOf(d.x[i]), y = yOf(clamp(v, o.yMin, o.yMax));
        if (!open) { ctx.moveTo(x, y); open = true; } else ctx.lineTo(x, y);
      });
      ctx.stroke();
      if (s.fill) {
        ctx.save(); ctx.globalAlpha = .13; ctx.fillStyle = col;
        let a = -1;
        const flush = b => { if (a >= 0 && b > a) { ctx.beginPath(); ctx.moveTo(xOf(d.x[a]), yOf(o.yMin)); for (let i = a; i <= b; i++) ctx.lineTo(xOf(d.x[i]), yOf(clamp(vals[i], o.yMin, o.yMax))); ctx.lineTo(xOf(d.x[b]), yOf(o.yMin)); ctx.closePath(); ctx.fill(); } a = -1; };
        vals.forEach((v, i) => { if (v === null || v === undefined) flush(i - 1); else if (a < 0) a = i; });
        flush(n - 1); ctx.restore();
      }
    }
    // hover
    if (this.hx !== null && this.hx >= L && this.hx <= w - R) {
      const target = x0 + span * (this.hx - L) / pw;
      let best = 0, bd = 1e18; d.x.forEach((v, i) => { const dd = Math.abs(v - target); if (dd < bd) { bd = dd; best = i; } });
      const xx = xOf(d.x[best]);
      ctx.strokeStyle = muted; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(xx + .5, T); ctx.lineTo(xx + .5, T + ph); ctx.stroke();
      const rows = o.series.map(s => { const v = d.series[s.key] && d.series[s.key][best]; return `<span style="color:${cssVar(s.color)}">●</span> ${esc(t(s.label))}: <b class="num">${v === null || v === undefined ? '—' : (s.fmt ? s.fmt(v) : (+v).toFixed(2))}</b>`; });
      const st = d.bands ? `<div><span style="color:${stateColor(d.bands[best])}">●</span> ${esc(t('st.' + d.bands[best]))}</div>` : '';
      this.tip.innerHTML = `<div class="muted">${esc(o.fmtX(d.x[best], best))}</div>${st}${rows.map(r => `<div>${r}</div>`).join('')}`;
      this.tip.hidden = false;
      const tw = this.tip.offsetWidth; let left = xx + 12; if (left + tw > w - 4) left = xx - tw - 12; this.tip.style.left = left + 'px'; this.tip.style.top = (T + 6) + 'px';
    } else this.tip.hidden = true;
  }
  destroy() { this.ro.disconnect(); this.tip.remove(); }
}

function sparkline(canvas, values, color, opts = {}) {
  const w = canvas.parentElement.clientWidth || 200, h = opts.height || 44, dpr = window.devicePixelRatio || 1;
  canvas.width = w * dpr; canvas.height = h * dpr; canvas.style.height = h + 'px'; canvas.style.width = '100%';
  const ctx = canvas.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
  const v = values.filter(x => x !== null && x !== undefined);
  if (v.length < 2) return;
  let lo = opts.min ?? Math.min(...v), hi = opts.max ?? Math.max(...v); if (hi - lo < 1e-6) { hi += 1; lo -= 1; }
  const col = cssVar(color); ctx.strokeStyle = col; ctx.lineWidth = 1.8; ctx.lineJoin = 'round'; ctx.beginPath();
  let open = false;
  values.forEach((val, i) => {
    if (val === null || val === undefined) { open = false; return; }
    const x = 2 + (w - 4) * i / (values.length - 1), y = h - 3 - (h - 6) * (val - lo) / (hi - lo);
    if (!open) { ctx.moveTo(x, y); open = true; } else ctx.lineTo(x, y);
  });
  ctx.stroke();
}
