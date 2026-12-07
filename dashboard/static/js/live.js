/* Live monitor + vehicle/sensors pages (driven by the status poller in app.js). */
const Pages = {};

function reasonText(r) {
  if (!r) return '';
  const map = [[/^eyes open/, 'why.open'], [/^eyes closing/, 'why.closing'], [/^eyes closed - warning/, 'why.warn'],
    [/^eyes reopened/, 'why.reopened'], [/^eyes closed for/, 'why.drowsy'], [/^no face/, 'why.noface'],
    [/^no camera/, 'why.nocam'], [/^engine stopped/, 'why.stopped']];
  for (const [re, k] of map) if (re.test(r)) return t(k, { s: (r.match(/for ([\d.]+)/) || [])[1] || '' });
  return r;
}

function engineEmpty(snap, compact) {
  const e = snap.engine;
  const src = store.get('source', 'esp32');
  return `<div class="empty">
    ${icon('eye', '').replace('<svg', '<svg width="44" height="44"')}
    <h3>${t('live.stopped')}</h3>
    <div style="max-width:420px">${t('live.stopped.hint')}</div>
    ${e.error ? `<div class="notice bad" style="text-align:start;max-width:520px">${icon('alert')}<div><b>${t('live.error')}</b><br><span class="mono" style="font-size:12px;word-break:break-word">${esc(e.error)}</span></div></div>` : ''}
    <div class="filters" style="justify-content:center">
      <select id="srcSel" aria-label="${t('live.source')}">
        <option value="esp32" ${src === 'esp32' ? 'selected' : ''}>${t('live.src.esp')}</option>
        <option value="webcam:0" ${src === 'webcam:0' ? 'selected' : ''}>${t('live.src.web0')}</option>
        <option value="webcam:1" ${src === 'webcam:1' ? 'selected' : ''}>${t('live.src.web1')}</option>
      </select>
      <button class="btn primary" data-act="start-live">${icon('play')}${t('live.start')}</button>
      <button class="btn" data-act="start-demo">${icon('eye')}${t('live.demo')}</button>
    </div></div>`;
}

Pages.live = {
  render(root) {
    root.innerHTML = `
    <div class="grid">
      <section class="panel c7" style="overflow:hidden">
        <div class="video" id="video">
          <img id="vid" alt="${t('live.video')}" hidden>
          <div id="vempty" style="position:absolute;inset:0;display:grid;place-items:center"></div>
          <div class="badges" id="vbadges" hidden>
            <span class="chip st" id="bState"></span><span class="chip" id="bSrc"></span><span class="chip" id="bFps"></span><span class="chip" id="bCal" hidden></span>
          </div>
          <div class="frame-ring" id="vring" hidden></div>
        </div>
        <div class="vtools">
          <button class="btn sm" data-act="cmd-recalibrate" title="${t('live.recal.tip')}">${icon('refresh')}${t('live.recal')}</button>
          <button class="btn sm" data-act="snapshot">${icon('camera')}${t('live.snap')}</button>
          <button class="btn sm" data-act="cmd-save_crops" title="${t('live.crops.tip')}">${icon('download')}${t('live.crops')}</button>
          <span class="spacer"></span>
          <label class="chip" style="gap:10px;cursor:pointer">${t('live.sendcar')}
            <span class="switch"><input type="checkbox" id="carToggle" checked><i></i></span></label>
        </div>
      </section>

      <section class="panel hero c5 s0" id="hero">
        <div class="ph"><h2>${t('live.driver')}</h2><span class="spacer"></span><span class="chip" id="faceChip"></span></div>
        <div class="eye-wrap">
          <svg viewBox="0 0 320 190" role="img" aria-label="${t('live.eye.aria')}">
            <defs><clipPath id="lensClip"><path id="lensClipPath" d=""/></clipPath></defs>
            <path id="lensFill" d="" fill="#e9eef3" opacity=".96"/>
            <g clip-path="url(#lensClip)" id="irisG">
              <circle cx="160" cy="95" r="41" fill="#4a3427"/><circle cx="160" cy="95" r="41" fill="none" stroke="#2b1d14" stroke-width="4"/>
              <circle cx="160" cy="95" r="17" fill="#0b0b0e"/><circle cx="171" cy="83" r="6" fill="#fff" opacity=".85"/>
            </g>
            <path id="lidUp" d="" fill="none" stroke="var(--state)" stroke-width="6" stroke-linecap="round" style="transition:stroke .3s"/>
            <path id="lidLow" d="" fill="none" stroke="var(--state)" stroke-width="3" stroke-linecap="round" opacity=".6" style="transition:stroke .3s"/>
            <path id="crease" d="" fill="none" stroke="var(--faint)" stroke-width="2" stroke-linecap="round" opacity=".6"/>
          </svg>
        </div>
        <div class="statebox"><div class="word" id="stWord">—</div><div class="why" id="stWhy"></div></div>
        <div class="closure">
          <div class="row"><span>${t('live.closure')}</span><span><b id="clSec">0.0</b> <span class="muted">${t('unit.s')}</span></span></div>
          <div class="track"><i class="tick" id="tkWarn"></i><div class="fill" id="clFill"></div></div>
          <div class="track-labels" style="position:relative;margin-top:6px;font-size:11.5px;color:var(--muted)">
            <span id="lbWarn" style="position:absolute;inset-inline-start:0;transform:translateX(var(--tx,-50%))"></span>
            <span id="lbDrowsy" style="position:absolute;inset-inline-end:0"></span>
          </div>
        </div>
      </section>

      <section class="panel c12">
        <div class="ph"><h2>${t('live.timeline')}</h2><span class="hint">${t('live.timeline.hint')}</span><span class="spacer"></span>
          <div class="seg" id="rangeSeg"><button data-r="60">1 ${t('unit.min')}</button><button data-r="120">2 ${t('unit.min')}</button><button data-r="600">10 ${t('unit.min')}</button></div></div>
        <div class="pb"><canvas class="chart" id="tl"></canvas>
          <div class="legend" style="margin-top:8px"><span><i style="background:var(--accent)"></i>${t('live.score')}</span><span><i style="background:var(--s1)"></i>PERCLOS</span>
          <span><i style="background:var(--s1);opacity:.4"></i>${t('st.1')}</span><span><i style="background:var(--s2);opacity:.4"></i>${t('st.2')}</span><span><i style="background:var(--sN);opacity:.4"></i>${t('st.N')}</span></div></div>
      </section>

      <section class="panel c4"><div class="ph"><h2>${t('live.eyes')}</h2><span class="hint">${t('live.eyes.hint')}</span></div>
        <div class="pb eyecol">${['L', 'R'].map(s => `
          <div class="eyerow"><img class="crop" id="crop${s}" alt="" onerror="this.style.visibility='hidden'" onload="this.style.visibility='visible'">
            <div class="dual"><div class="lbl"><b>${t('live.eye.' + s)}</b><span class="chip st" id="eyeSt${s}">—</span></div>
              <div class="mini"><span>YOLO</span><span class="num" id="yo${s}">—</span></div><div class="bar"><i id="yb${s}"></i></div>
              <div class="mini"><span>CNN</span><span class="num" id="co${s}">—</span></div><div class="bar"><i id="cb${s}"></i></div></div></div>`).join('')}
          <div class="mini"><span>${t('live.openprob')}</span></div>
        </div></section>

      <section class="panel c4"><div class="ph"><h2>${t('live.ear')}</h2><span class="hint">${t('live.ear.hint')}</span></div>
        <div class="pb">
          <div style="display:flex;align-items:baseline;gap:8px"><span class="stat-big" id="earV">—</span><span class="muted">EAR</span></div>
          <div style="margin:6px 0 14px"><canvas id="earSpark"></canvas></div>
          <div class="mini"><span>PERCLOS <span class="faint">(${t('live.perclos.derived')})</span></span><span class="num" id="pcV">—</span></div><div class="bar"><i id="pcB"></i></div>
          <div class="mini" style="margin-top:10px"><span>${t('live.score')}</span><span class="num" id="scV">—</span></div><div class="bar"><i id="scB"></i></div>
        </div></section>

      <section class="panel c4"><div class="ph"><h2>${t('live.yawn')}</h2></div>
        <div class="pb">
          <div style="display:flex;align-items:baseline;gap:8px"><span class="stat-big" id="yawnN">0</span><span class="muted">${t('live.yawn.count')}</span><span class="spacer"></span><span class="chip" id="yawnChip">${t('live.yawn.no')}</span></div>
          <div class="mini" style="margin-top:16px"><span>MAR</span><span class="num" id="marV">—</span></div>
          <div class="bar" style="position:relative"><i id="marB"></i></div>
          <p class="muted" style="font-size:12px;margin:14px 0 0">${t('live.yawn.note')}</p>
        </div></section>

      <section class="panel c7"><div class="ph"><h2>${t('live.events')}</h2></div><div class="pb"><div class="events" id="events"></div></div></section>

      <section class="panel c5"><div class="ph"><h2>${t('live.session')}</h2><span class="hint" id="sessUp"></span></div>
        <div class="pb">
          <div class="cnt" id="cnt"></div>
          <div class="stack" id="stack" style="margin:16px 0 8px"></div>
          <div class="legend" id="stackLeg"></div>
          <dl class="kv" style="margin-top:14px"><dt>${t('live.logfile')}</dt><dd class="mono" id="logFile" style="font-size:12px">—</dd><dt>${t('live.rows')}</dt><dd class="num" id="rowsLogged">0</dd></dl>
        </div></section>
    </div>`;

    this.root = root; this.range = +store.get('range', 120);
    this.chart = new Chart($('#tl'), { yMin: 0, yMax: 1, ticks: [0, .5, 1], height: 200, fmtY: v => Math.round(v * 100) + '%', fmtX: x => clock(x),
      lines: [{ v: .5, color: '--faint' }],
      series: [{ key: 'score', color: '--accent', fill: true, label: 'live.score', fmt: v => Math.round(v * 100) + '%' }, { key: 'perclos', color: '--s1', label: 'PERCLOS', fmt: v => Math.round(v * 100) + '%' }] });
    $$('#rangeSeg button').forEach(b => { b.setAttribute('aria-pressed', +b.dataset.r === this.range); b.onclick = () => { this.range = +b.dataset.r; store.set('range', this.range); $$('#rangeSeg button').forEach(x => x.setAttribute('aria-pressed', +x.dataset.r === this.range)); this.pullHistory(); }; });
    $('#carToggle').onchange = e => api.post('/api/car/enable', { enabled: e.target.checked }).catch(err => toast(err.message, true));
    this.aperture = .6; this.targetAp = .6; this.faded = false;
    const tick = () => { this.aperture += (this.targetAp - this.aperture) * .25; this.paintEye(); this.raf = requestAnimationFrame(tick); };
    this.raf = requestAnimationFrame(tick);
    this.histTimer = setInterval(() => this.pullHistory(), 1000); this.pullHistory();
    this.cropTimer = setInterval(() => this.refreshCrops(), 700);
    this.lastMode = null;
    if (App.snap) this.update(App.snap);
  },
  paintEye() {
    const a = clamp(this.aperture, 0, 1), U = 66, Lw = 46, y = 95;
    const up = `M26 ${y} Q160 ${y - 2 * U * a} 294 ${y}`, low = `M294 ${y} Q160 ${y + 2 * Lw * a} 26 ${y}`;
    $('#lensClipPath').setAttribute('d', `${up} ${low.replace('M294 ' + y, 'L294 ' + y)} Z`);
    $('#lensFill').setAttribute('d', `${up} ${low.replace('M294 ' + y, 'L294 ' + y)} Z`);
    $('#lidUp').setAttribute('d', up); $('#lidLow').setAttribute('d', low.replace('M294 ' + y, 'M294 ' + y));
    $('#crease').setAttribute('d', `M44 ${y - 20 - 26 * a} Q160 ${y - U * a - 46} 276 ${y - 20 - 26 * a}`);
    $('#irisG').style.opacity = a < .05 ? 0 : 1;
  },
  async pullHistory() {
    try {
      const h = await api.get('/api/history?seconds=' + this.range);
      this.chart.set({ x: h.t, series: { score: h.score, perclos: h.perclos.map(v => v === null ? null : v / 100) }, bands: h.state });
      const ear = h.ear.slice(-60); sparkline($('#earSpark'), ear, '--accent', { min: 0, max: .45 });
    } catch (e) { /* engine idle */ }
  },
  refreshCrops() {
    const s = App.snap; if (!s || !s.engine.running) return;
    const ts = Date.now();
    $('#cropL').src = '/api/crop/L.jpg?' + ts; $('#cropR').src = '/api/crop/R.jpg?' + ts;
  },
  update(s) {
    const e = s.engine, d = s.detect, run = e.running;
    const hero = $('#hero'); if (!hero) return;
    const st = d.state;
    hero.className = 'panel hero c5 s' + st; $('#video').className = 'video s' + st;
    // video area
    const vid = $('#vid');
    if (run) {
      if (this.lastMode !== 'run') { vid.src = '/video.mjpg?' + Date.now(); this.lastMode = 'run'; }
      vid.hidden = false; $('#vempty').innerHTML = ''; $('#vbadges').hidden = false; $('#vring').hidden = false;
    } else {
      if (this.lastMode !== 'idle') { vid.removeAttribute('src'); this.lastMode = 'idle'; }
      vid.hidden = true; $('#vbadges').hidden = true; $('#vring').hidden = true;
      const sig = JSON.stringify([e.error]);
      if (this._emptySig !== sig || !$('#vempty').innerHTML) { $('#vempty').innerHTML = engineEmpty(s); this._emptySig = sig; }
    }
    $('#bState').textContent = t('st.' + st); $('#bState').className = 'chip st s' + st;
    $('#bSrc').textContent = (e.mode === 'demo' ? t('live.demo.badge') : e.source); $('#bFps').textContent = e.fps ? Math.round(e.fps) + ' FPS' : '';
    const cal = $('#bCal'); cal.hidden = !(run && s.camera.calibrating); cal.textContent = t('live.calibrating');
    $('#carToggle').checked = s.car.enabled;
    $('#carToggle').closest('label').hidden = e.mode === 'demo';
    // hero
    $('#stWord').textContent = run ? t('st.' + st) : t('live.idle');
    $('#stWhy').textContent = run ? reasonText(d.reason) : '';
    const fc = $('#faceChip'); fc.textContent = !run ? t('common.off') : d.face_detected ? t('live.face.yes') : t('live.face.no'); fc.className = 'chip' + (run && d.face_detected ? ' st s0' : '');
    const sc = d.closed_score; this.targetAp = !run || sc === null ? .55 : 1 - clamp((sc - .1) / .8, 0, 1);
    $('#irisG').parentElement.style.opacity = run && d.face_detected ? 1 : .45;
    const th = s.thresholds, cs = d.closed_seconds || 0;
    $('#clSec').textContent = cs.toFixed(1);
    $('#clFill').style.width = clamp(cs / th.drowsy, 0, 1) * 100 + '%';
    $('#tkWarn').style.insetInlineStart = (th.warning / th.drowsy * 100) + '%';
    $('#lbWarn').style.insetInlineStart = (th.warning / th.drowsy * 100) + '%';
    document.documentElement.style.setProperty('--tx', document.documentElement.dir === 'rtl' ? '50%' : '-50%');
    $('#lbWarn').textContent = t('live.warnAt', { s: th.warning }); $('#lbDrowsy').textContent = t('live.drowsyAt', { s: th.drowsy });
    // eyes
    for (const side of ['L', 'R']) {
      const pc = d[(side === 'L' ? 'left' : 'right') + '_p_closed'], cc = d['cnn_' + (side === 'L' ? 'left' : 'right') + '_p_closed'];
      const lab = $('#eyeSt' + side), closed = pc !== null && pc >= .5;
      lab.textContent = pc === null ? '—' : closed ? t('eye.closed') : t('eye.open'); lab.className = 'chip st ' + (pc === null ? 'sN' : closed ? 's2' : 's0');
      $('#yo' + side).textContent = pc === null ? '—' : pct(1 - pc); $('#co' + side).textContent = cc === null ? '—' : pct(1 - cc);
      const yb = $('#yb' + side), cb = $('#cb' + side);
      yb.style.width = pc === null ? 0 : (1 - pc) * 100 + '%'; yb.parentElement.className = 'bar s' + (closed ? 2 : 0);
      cb.style.width = cc === null ? 0 : (1 - cc) * 100 + '%'; cb.parentElement.className = 'bar s' + (cc !== null && cc >= .5 ? 2 : 0);
    }
    // ear / perclos / score
    $('#earV').textContent = fmt(d.ear, 3);
    $('#pcV').textContent = d.perclos === null ? t('live.perclos.wait') : fmt(d.perclos, 1) + '%'; $('#pcB').style.width = clamp(d.perclos || 0, 0, 100) + '%';
    $('#pcB').parentElement.className = 'bar s' + ((d.perclos || 0) > 40 ? 2 : (d.perclos || 0) > 15 ? 1 : 0);
    $('#scV').textContent = pct(d.closed_score); $('#scB').style.width = (d.closed_score || 0) * 100 + '%'; $('#scB').parentElement.className = 'bar s' + ((d.closed_score || 0) >= .8 ? 2 : (d.closed_score || 0) >= .5 ? 1 : 0);
    // yawn
    $('#yawnN').textContent = d.yawn_count; const yc = $('#yawnChip');
    yc.textContent = d.yawn_detected ? t('live.yawn.yes') : t('live.yawn.no'); yc.className = 'chip' + (d.yawn_detected ? ' st s1' : '');
    $('#marV').textContent = fmt(d.mar, 2); $('#marB').style.width = clamp((d.mar || 0) / .7, 0, 1) * 100 + '%'; $('#marB').parentElement.className = 'bar s' + ((d.mar || 0) >= .4 ? 1 : 0);
    // events
    const ev = $('#events');
    ev.innerHTML = s.events.length ? s.events.map(x => `<div class="ev s${x.to}"><span class="num muted">${clock(x.t)}</span><span><span class="st">${t('st.' + x.to)}</span> <span class="muted">${esc(reasonText(x.reason))}</span></span><span class="muted num">${x.closed ? x.closed.toFixed(1) + t('unit.s') : ''}</span></div>`).join('')
      : `<div class="empty" style="padding:22px">${t('live.events.empty')}</div>`;
    // session
    const se = s.session; $('#sessUp').textContent = run ? t('live.uptime') + ' ' + hms(e.uptime) : '';
    $('#cnt').innerHTML = [['warnings', 's1', 'live.c.warn'], ['drowsy_events', 's2', 'live.c.drowsy'], ['yawns', 's1', 'live.c.yawn'], ['max_closed', '', 'live.c.max']]
      .map(([k, c, l]) => `<div class="${c}"><div class="v num" style="${c ? 'color:var(--state)' : ''}">${k === 'max_closed' ? fmt(se[k], 1) + '<small class="muted" style="font-size:12px">' + t('unit.s') + '</small>' : se[k]}</div><div class="l">${t(l)}</div></div>`).join('');
    const tot = STATES.reduce((a, k) => a + (se.seconds[k] || 0), 0) || 1;
    $('#stack').innerHTML = STATES.map(k => `<i style="width:${(se.seconds[k] || 0) / tot * 100}%;background:${stateColor(k)}" title="${t('st.' + k)}"></i>`).join('');
    $('#stackLeg').innerHTML = STATES.filter(k => se.seconds[k] > 0.5).map(k => `<span><i style="background:${stateColor(k)}"></i>${t('st.' + k)} <b class="num">${hms(se.seconds[k])}</b></span>`).join('') || `<span>${t('common.nodata')}</span>`;
    $('#logFile').textContent = e.logging ? (e.log_file || '—') : t('common.off'); $('#rowsLogged').textContent = se.rows_logged;
  },
  destroy() { cancelAnimationFrame(this.raf); clearInterval(this.histTimer); clearInterval(this.cropTimer); this.chart && this.chart.destroy(); },
};

/* ---------------- vehicle & sensors ---------------- */
Pages.sensors = {
  render(root) {
    const cmds = ['0', '1', '2', '3', 'N'];
    root.innerHTML = `
    <div class="notice" id="fwNote" style="margin-bottom:16px" hidden>${icon('alert')}<div>${t('sen.fw.note')}</div></div>
    <section class="panel" style="margin-bottom:16px"><div class="ph"><h2>${t('sen.wifi')}</h2><span class="hint">${t('sen.wifi.hint')}</span><span class="spacer"></span><span class="chip" id="wifiChip"></span></div>
      <div class="pb"><div id="wifiMsg" style="margin-bottom:10px"></div><ol class="muted" style="margin:0;padding-inline-start:20px;line-height:1.9">${[1, 2, 3, 4].map(n => `<li>${t('sen.wifi.s' + n)}</li>`).join('')}</ol></div></section>
    <div class="grid">
      <section class="panel c5"><div class="ph"><h2>${t('sen.heart')}</h2><span class="spacer"></span><span class="chip" id="hrChip"></span></div>
        <div class="pb"><div style="display:flex;align-items:baseline;gap:10px"><span class="bpm off" id="bpm">—</span><span class="muted">BPM</span></div>
          <div style="margin:10px 0"><canvas id="bpmSpark"></canvas></div>
          <dl class="kv"><dt>${t('sen.ir')}</dt><dd class="num" id="irV">—</dd><dt>${t('sen.fresh')}</dt><dd id="telAge">—</dd></dl>
          <p class="muted" style="font-size:12px;margin:12px 0 0">${t('sen.heart.note')}</p></div></section>

      <section class="panel c7"><div class="ph"><h2>${t('sen.tilt')}</h2><span class="spacer"></span><span class="chip" id="mpuChip"></span></div>
        <div class="pb"><div class="rig">
          <div class="cell"><svg viewBox="0 0 200 120"><g class="g" id="carSide"><path d="M20 82V66l16-4 26-22h56l22 22 24 4v16z" fill="var(--panel2)" stroke="var(--accent)" stroke-width="3" stroke-linejoin="round"/><path d="M68 44h46l16 18H52z" fill="none" stroke="var(--line2)" stroke-width="2"/><circle cx="54" cy="86" r="14" fill="var(--bg2)" stroke="var(--text)" stroke-width="3"/><circle cx="150" cy="86" r="14" fill="var(--bg2)" stroke="var(--text)" stroke-width="3"/></g>
            <line x1="10" x2="190" y1="100" y2="100" stroke="var(--line2)" stroke-dasharray="3 5"/></svg>
            <div class="muted">${t('sen.pitch')}</div><div class="stat-big" id="pitchV">—</div></div>
          <div class="cell"><svg viewBox="0 0 200 120"><g class="g" id="carRear"><path d="M52 84V52l12-18h72l12 18v32z" fill="var(--panel2)" stroke="var(--accent)" stroke-width="3" stroke-linejoin="round"/><path d="M70 40h60l8 12H62z" fill="none" stroke="var(--line2)" stroke-width="2"/><rect x="38" y="70" width="16" height="30" rx="4" fill="var(--bg2)" stroke="var(--text)" stroke-width="3"/><rect x="146" y="70" width="16" height="30" rx="4" fill="var(--bg2)" stroke="var(--text)" stroke-width="3"/></g>
            <line x1="10" x2="190" y1="108" y2="108" stroke="var(--line2)" stroke-dasharray="3 5"/></svg>
            <div class="muted">${t('sen.roll')}</div><div class="stat-big" id="rollV">—</div></div>
        </div></div></section>

      <section class="panel c7"><div class="ph"><h2>${t('sen.car')}</h2><span class="spacer"></span><span class="chip" id="carChip"></span></div>
        <div class="pb">
          <dl class="kv" style="margin-bottom:14px"><dt>${t('sen.target')}</dt><dd class="mono" id="carTarget">—</dd><dt>${t('sen.transport')}</dt><dd class="mono" id="carTrans">—</dd>
            <dt>${t('sen.last')}</dt><dd id="carLast">—</dd><dt>${t('sen.serial')}</dt><dd id="serialSt">—</dd></dl>
          <div class="notice" style="margin-bottom:12px">${icon('alert')}<div>${t('sen.bench.warn')}</div></div>
          <div class="cmdgrid">${cmds.map(c => `<button class="s${c}" data-cmd="${c}"><b>${c}</b><span>${t('car.' + c)}</span></button>`).join('')}</div>
          <p class="muted" style="font-size:12px;margin:10px 0 0">${t('sen.cmd.note')}</p>
        </div></section>

      <section class="panel c5"><div class="ph"><h2>${t('sen.proto')}</h2></div>
        <div class="pb flow">
          <div><code>0 1 2 3 N</code><span>${t('sen.proto.udp')}</span></div>
          <div><code>T pitch,roll</code><span>${t('sen.proto.bt')}</span></div>
          <div><code>TEL,…</code><span>${t('sen.proto.usb')}</span></div>
        </div></section>
    </div>`;
    root.querySelectorAll('[data-cmd]').forEach(b => b.onclick = async () => {
      const c = b.dataset.cmd;
      const ok = await confirmDialog(t('sen.cmd.title', { c }), t('sen.cmd.body', { c, d: t('car.' + c) }), t('sen.cmd.send'), c === '2');
      if (!ok) return;
      try { await api.post('/api/car/send', { state: c }); toast(t('sen.cmd.sent', { c })); } catch (e) { toast(e.message, true); }
    });
    this.timer = setInterval(() => this.pull(), 1000); this.pull();
    if (App.snap) this.update(App.snap);
  },
  async pull() { try { const h = await api.get('/api/history?seconds=120'); sparkline($('#bpmSpark'), h.bpm, '--s0', { height: 56 }); } catch (e) { /* idle */ } },
  update(s) {
    const tl = s.telemetry, run = s.engine.running;
    const b = $('#bpm'); if (!b) return;
    const waiting = run && s.engine.mode === 'live' && !tl.serial_connected;
    $('#fwNote').hidden = true;
    const wc = $('#wifiChip'), wm = $('#wifiMsg');
    wc.textContent = tl.serial_connected ? t('sen.serial.on') : t('sen.serial.off'); wc.className = 'chip' + (tl.serial_connected ? ' st s0' : '');
    wm.innerHTML = s.engine.mode === 'demo' ? `<span class="muted">${t('sen.wifi.demo')}</span>` : !run ? `<span class="muted">${t('sen.wifi.stopped')}</span>`
      : tl.tel_error ? `<div class="notice bad">${icon('alert')}<div>${t('sen.wifi.err')}<div class="mono muted" style="font-size:12px">${esc(tl.tel_error)}</div></div></div>`
      : tl.serial_connected ? `<div class="notice info">${icon('check')}<div>${t('sen.wifi.ok', { n: tl.tel_packets })}${tl.heart_valid ? '' : '<br><span class="muted">' + t('sen.wifi.nofinger') + '</span>'}</div></div>`
      : `<div class="notice">${icon('alert')}<div>${t('sen.wifi.wait')}</div></div>`;
    b.textContent = tl.bpm ?? '—'; b.className = 'bpm' + (tl.bpm ? '' : ' off');
    const hc = $('#hrChip'); hc.textContent = tl.heart_valid ? t('sen.valid') : t('sen.invalid'); hc.className = 'chip' + (tl.heart_valid ? ' st s0' : '');
    const mc = $('#mpuChip'); mc.textContent = tl.mpu_valid ? t('sen.valid') : t('sen.invalid'); mc.className = 'chip' + (tl.mpu_valid ? ' st s0' : '');
    $('#irV').textContent = tl.ir_value ?? '—';
    $('#pitchV').innerHTML = tl.pitch_deg === null ? '—' : tl.pitch_deg + '<small class="muted" style="font-size:14px">°</small>';
    $('#rollV').innerHTML = tl.roll_deg === null ? '—' : tl.roll_deg + '<small class="muted" style="font-size:14px">°</small>';
    $('#carSide').style.transform = `rotate(${clamp(-(tl.pitch_deg || 0), -45, 45)}deg)`; $('#carRear').style.transform = `rotate(${clamp(tl.roll_deg || 0, -45, 45)}deg)`;
    $('#serialSt').innerHTML = `<span class="dot ${tl.serial_connected ? 'on' : ''}"></span> ${tl.serial_connected ? t('sen.serial.on') : t('sen.serial.off')}`;
    $('#telAge').textContent = tl.serial_connected ? t('sen.fresh.ok') : t('sen.fresh.none');
    const c = s.car; $('#carTarget').textContent = c.target; $('#carTrans').textContent = c.transport;
    $('#carLast').innerHTML = c.last_sent ? `<span class="chip st s${c.last_sent}">${c.last_sent} - ${t('car.' + c.last_sent)}</span> <span class="muted">${ago(c.last_sent_at)}</span>` : '—';
    const cc = $('#carChip'); cc.textContent = s.engine.mode === 'demo' ? t('sen.car.demo') : c.enabled ? t('sen.car.on') : t('sen.car.off'); cc.className = 'chip' + (c.enabled && s.engine.mode !== 'demo' ? ' st s0' : '');
    if (c.error) $('#carLast').innerHTML += ` <span class="chip st s2">${esc(c.error)}</span>`;
  },
  destroy() { clearInterval(this.timer); },
};
