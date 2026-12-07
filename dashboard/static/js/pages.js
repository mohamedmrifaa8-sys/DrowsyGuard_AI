/* Data, Model Lab, Training, Hardware, Settings and Guide pages. */

/* ======================= DATA ======================= */
Pages.data = {
  page: 0, per: 100,
  render(root) {
    root.innerHTML = `
    <div class="panel"><div class="pb filters">
      <label class="field">${t('data.file')}<select id="dFile" style="min-width:230px"></select></label>
      <label class="field">${t('data.from')}<input type="datetime-local" step="1" id="dFrom"></label>
      <label class="field">${t('data.to')}<input type="datetime-local" step="1" id="dTo"></label>
      <label class="field">${t('data.state')}<select id="dState"><option value="">${t('common.all')}</option>${STATES.map(s => `<option value="${s}">${t('st.' + s)}</option>`).join('')}</select></label>
      <button class="btn primary" id="dApply">${t('data.apply')}</button>
      <button class="btn ghost" id="dReset">${t('data.reset')}</button>
      <span class="spacer"></span>
      <button class="btn" id="dRefresh">${icon('refresh')}${t('common.refresh')}</button>
      <a class="btn" id="dExport" href="#">${icon('download')}${t('data.export')}</a>
      <button class="btn danger" id="dDelete" title="${t('data.delete')}">${icon('trash')}</button>
    </div></div>
    <div id="dBody" style="margin-top:16px"></div>`;
    $('#dApply').onclick = () => { this.page = 0; this.load(); };
    $('#dReset').onclick = () => { $('#dFrom').value = $('#dTo').value = ''; $('#dState').value = ''; this.page = 0; this.load(); };
    $('#dRefresh').onclick = () => this.boot();
    $('#dFile').onchange = () => { this.page = 0; this.load(); };
    $('#dDelete').onclick = async () => {
      const f = $('#dFile').value; if (!f) return;
      if (!await confirmDialog(t('data.delete'), t('data.delete.body', { f }), t('common.delete'), true)) return;
      try { await api.post('/api/logs/delete', { file: f }); toast(t('common.done')); this.boot(); } catch (e) { toast(e.message, true); }
    };
    this.boot();
  },
  async boot() {
    const f = await api.get('/api/logs/files');
    const sel = $('#dFile'), keep = sel.value;
    sel.innerHTML = f.files.length ? f.files.map(x => `<option value="${esc(x.name)}">${esc(x.name)} (${bytes(x.size)})${x.default ? ' ★' : ''}</option>`).join('') : `<option value="">—</option>`;
    sel.value = f.files.some(x => x.name === keep) ? keep : (f.files.find(x => x.default) || f.files[0] || {}).name || '';
    this.load();
  },
  qs() {
    const q = new URLSearchParams(); const f = $('#dFile').value; if (f) q.set('file', f);
    const conv = v => v ? v.replace('T', ' ').padEnd(19, ':00').slice(0, 19) : '';
    if ($('#dFrom').value) q.set('start', conv($('#dFrom').value)); if ($('#dTo').value) q.set('end', conv($('#dTo').value)); if ($('#dState').value) q.set('state', $('#dState').value);
    return q;
  },
  async load() {
    const q = this.qs(); $('#dExport').href = '/api/logs/export.csv?' + q.toString();
    q.set('offset', this.page * this.per); q.set('limit', this.per);
    let d; try { d = await api.get('/api/logs?' + q); } catch (e) { toast(e.message, true); return; }
    const body = $('#dBody');
    if (!d.exists || !d.total) {
      body.innerHTML = `<div class="panel"><div class="empty">${icon('table').replace('<svg', '<svg width="40" height="40"')}<h3>${d.exists ? t('data.none.filter') : t('data.none')}</h3><div style="max-width:440px">${t('data.none.hint')}</div></div></div>`; return;
    }
    const s = d.summary, tot = s.total || 1;
    const dur = (() => { const a = new Date(s.first.replace(' ', 'T')), b = new Date(s.last.replace(' ', 'T')); return (b - a) / 1000; })();
    body.innerHTML = `
    ${s.source_demo ? `<div class="notice info" style="margin-bottom:16px">${icon('info')}<div>${t('data.demo')}</div></div>` : ''}
    <div class="grid">
      <section class="panel c12"><div class="pb"><div class="cnt" style="grid-template-columns:repeat(auto-fit,minmax(150px,1fr))">
        <div><div class="v num">${s.total}</div><div class="l">${t('data.records')}</div></div>
        <div><div class="v num">${hms(dur)}</div><div class="l">${t('data.span')}</div></div>
        <div><div class="v num">${fmt(s.avg_ear, 3)}</div><div class="l">${t('data.avgear')}</div></div>
        <div><div class="v num">${s.avg_bpm === null ? '—' : Math.round(s.avg_bpm)}</div><div class="l">${t('data.avgbpm')}${s.min_bpm !== null ? ` <span class="num">(${Math.round(s.min_bpm)}–${Math.round(s.max_bpm)})</span>` : ''}</div></div>
        <div><div class="v num">${s.avg_perclos === null ? '—' : fmt(s.avg_perclos, 1) + '%'}</div><div class="l">${t('data.avgperclos')}</div></div>
        <div><div class="v num">${s.with_sensors}</div><div class="l">${t('data.withsensors')}</div></div></div>
        <div class="stack" style="margin-top:16px">${STATES.map(k => `<i style="width:${s.counts[k] / tot * 100}%;background:${stateColor(k)}" title="${t('st.' + k)}"></i>`).join('')}</div>
        <div class="legend" style="margin-top:8px">${STATES.filter(k => s.counts[k]).map(k => `<span><i style="background:${stateColor(k)}"></i>${t('st.' + k)} <b class="num">${s.counts[k]}</b> <span class="num">(${(s.counts[k] / tot * 100).toFixed(1)}%)</span></span>`).join('')}</div></div></section>
      <section class="panel c6"><div class="ph"><h2>${t('data.chart.ear')}</h2></div><div class="pb"><canvas class="chart" id="chEar"></canvas></div></section>
      <section class="panel c6"><div class="ph"><h2>${t('data.chart.bpm')}</h2></div><div class="pb"><canvas class="chart" id="chBpm"></canvas></div></section>
      <section class="panel c12"><div class="ph"><h2>${t('data.table')}</h2><span class="hint num">${this.page * this.per + 1}–${Math.min(s.total, (this.page + 1) * this.per)} / ${s.total}</span><span class="spacer"></span>
        <button class="btn sm" id="pPrev" ${this.page === 0 ? 'disabled' : ''}>${t('common.prev')}</button><button class="btn sm" id="pNext" ${(this.page + 1) * this.per >= s.total ? 'disabled' : ''}>${t('common.next')}</button></div>
        <div class="pb"><div class="tscroll"><table><thead><tr>${d.fields.map(f => `<th>${esc(f)}</th>`).join('')}</tr></thead><tbody>
        ${d.rows.map(r => `<tr>${d.fields.map(f => { let v = r[f]; if (v === '' || v === undefined) v = '—'; if (f === 'driver_state') return `<td><span class="chip st s${esc(v)}">${esc(t('st.' + v))}</span></td>`; const n = +v; if (v !== '—' && v !== '' && !isNaN(n) && /\./.test(v) && f !== 'timestamp') v = (Math.abs(n) < 1000 ? n.toFixed(3) : n.toFixed(1)); return `<td class="mono">${esc(v)}</td>`; }).join('')}</tr>`).join('')}
        </tbody></table></div><p class="muted" style="font-size:12px;margin:10px 0 0">${t('data.blank.note')}</p></div></section>
    </div>`;
    const x = d.series.t.map((_, i) => i), fx = i => (d.series.t[i] || '').slice(5, 16);
    this.c1 = new Chart($('#chEar'), { yMin: 0, yMax: .5, ticks: [0, .1, .2, .3, .4, .5], height: 200, fmtX: fx, fmtY: v => v.toFixed(1), series: [{ key: 'ear', color: '--accent', label: 'EAR', width: 1.6 }] });
    this.c1.set({ x, series: { ear: d.series.ear }, bands: d.series.state });
    const bv = d.series.bpm.filter(v => v !== null);
    const lo = bv.length ? Math.floor(Math.min(...bv) / 10) * 10 - 10 : 40, hi = bv.length ? Math.ceil(Math.max(...bv) / 10) * 10 + 10 : 120;
    this.c2 = new Chart($('#chBpm'), { yMin: lo, yMax: hi, ticks: [lo, (lo + hi) / 2, hi], height: 200, fmtX: fx, fmtY: v => Math.round(v), series: [{ key: 'bpm', color: '--s0', label: 'BPM', width: 1.8, fmt: v => Math.round(v) }] });
    this.c2.set({ x, series: { bpm: d.series.bpm }, bands: d.series.state });
    $('#pPrev').onclick = () => { this.page--; this.load(); }; $('#pNext').onclick = () => { this.page++; this.load(); };
  },
  destroy() { this.c1 && this.c1.destroy(); this.c2 && this.c2.destroy(); },
};

/* ======================= MODEL LAB ======================= */
const probRow = (label, pOpen, color) => `<div class="probrow"><span>${label}</span><div class="bar ${color}"><i style="width:${pOpen * 100}%"></i></div><b class="num">${(pOpen * 100).toFixed(1)}%</b></div>`;
function modelCard(name, r, lbl) {
  if (!r) return `<div class="panel" style="background:var(--bg2);box-shadow:none"><div class="pb"><b>${name}</b><div class="muted">${t('lab.notrun')}</div></div></div>`;
  const good = r.acc >= .8, mid = r.acc >= .6;
  return `<div class="panel s${good ? 0 : mid ? 1 : 2}" style="background:var(--bg2);box-shadow:none"><div class="pb">
    <div style="display:flex;justify-content:space-between;align-items:baseline"><b>${name}</b><span class="muted num">n=${r.n}</span></div>
    <div class="stat-big" style="color:var(--state);margin:6px 0">${(r.acc * 100).toFixed(1)}%</div><div class="muted" style="margin-bottom:10px">${t('lab.acc')}</div>
    <table style="font-size:12px;text-align:center"><thead><tr><th></th><th>${t('lab.pred.open')}</th><th>${t('lab.pred.closed')}</th></tr></thead>
      <tbody><tr><th>${t('lab.true.open')}</th><td class="num">${r.tn}</td><td class="num" style="color:var(--s1)">${r.fp}</td></tr><tr><th>${t('lab.true.closed')}</th><td class="num" style="color:var(--s2)">${r.fn}</td><td class="num">${r.tp}</td></tr></tbody></table>
    <dl class="kv" style="margin-top:10px"><dt>${t('lab.fp')}</dt><dd class="num">${r.fp}</dd><dt>${t('lab.fn')}</dt><dd class="num">${r.fn}</dd>
      <dt>${t('lab.mean.open')}</dt><dd class="num">${fmt(r.mean_closed_on_open, 2)}</dd><dt>${t('lab.mean.closed')}</dt><dd class="num">${fmt(r.mean_closed_on_closed, 2)}</dd></dl></div></div>`;
}
function parseReport(text) {
  const rows = [];
  for (const ln of text.split('\n')) { const m = ln.match(/^(.*?)\s+acc=\s*([\d.]+)%\s+FP=(\d+)\s+FN=(\d+)/); if (m) rows.push({ name: m[1].trim(), acc: +m[2], fp: +m[3], fn: +m[4] }); }
  return rows;
}
Pages.lab = {
  render(root) {
    root.innerHTML = `<div class="grid">
      <section class="panel c12" id="labStatus"></section>
      <section class="panel c6"><div class="ph"><h2>${t('lab.single')}</h2></div><div class="pb">
        <label class="dz" id="dz" for="file" style="display:block"><div>${icon('upload').replace('<svg', '<svg width="28" height="28"')}</div>${t('lab.drop')}</label>
        <input type="file" id="file" accept="image/*" hidden><div id="single" style="margin-top:14px"></div></div></section>
      <section class="panel c6"><div class="ph"><h2>${t('lab.samples')}</h2><span class="spacer"></span><div class="seg" id="smSeg"><button data-c="open" aria-pressed="true">${t('eye.open')}</button><button data-c="closed" aria-pressed="false">${t('eye.closed')}</button></div></div>
        <div class="pb"><div class="gallery" id="gal"></div><p class="muted" style="font-size:12px;margin:10px 0 0">${t('lab.samples.hint')}</p></div></section>
      <section class="panel c12"><div class="ph"><h2>${t('lab.bench')}</h2><span class="hint">${t('lab.bench.hint')}</span></div><div class="pb">
        <div class="filters"><label class="field">${t('lab.dataset')}<select id="bDs"></select></label>
          <label class="field">${t('lab.perclass')}<input type="number" id="bN" value="300" min="10" max="2000" style="width:110px"></label>
          <button class="btn primary" id="bRun">${icon('play')}${t('lab.run')}</button><button class="btn" id="bStop" hidden>${icon('stop')}${t('common.stop')}</button></div>
        <div id="bProg" class="bar" style="margin-top:14px" hidden><i></i></div><div id="bOut" style="margin-top:14px"></div></div></section>
      <section class="panel c12"><div class="ph"><h2>${t('lab.reports')}</h2><span class="hint">${t('lab.reports.hint')}</span></div><div class="pb" id="reports"></div></section>
    </div>`;
    this.loadStatus(); this.loadSamples('open'); this.loadReports(); this.loadDatasets();
    const dz = $('#dz'), inp = $('#file');
    inp.onchange = () => inp.files[0] && this.predictFile(inp.files[0]);
    ['dragover', 'dragenter'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add('over'); }));
    ['dragleave', 'drop'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove('over'); }));
    dz.addEventListener('drop', e => e.dataTransfer.files[0] && this.predictFile(e.dataTransfer.files[0]));
    $$('#smSeg button').forEach(b => b.onclick = () => { $$('#smSeg button').forEach(x => x.setAttribute('aria-pressed', x === b)); this.loadSamples(b.dataset.c); });
    $('#bRun').onclick = () => this.runBench(); $('#bStop').onclick = () => this.job && api.post('/api/jobs/' + this.job + '/stop');
  },
  async loadStatus() {
    const m = await api.get('/api/models'), L = m.libs;
    const chip = (ok, n) => `<span class="chip ${ok ? 'st s0' : 'st s2'}">${n} ${ok ? '✓' : '✗'}</span>`;
    $('#labStatus').innerHTML = `<div class="pb"><div class="grid" style="grid-template-columns:repeat(12,1fr)">
      <div class="c4" style="grid-column:span 4"><b>YOLO</b> <span class="muted">${t('lab.yolo.desc')}</span><dl class="kv" style="margin-top:8px"><dt>${t('lab.file')}</dt><dd class="mono">${esc(m.yolo.path)}</dd><dt>${t('lab.size')}</dt><dd class="num">${bytes(m.yolo.size)}</dd><dt>${t('lab.input')}</dt><dd class="num">${m.yolo.input}</dd></dl></div>
      <div class="c4" style="grid-column:span 4"><b>CNN</b> <span class="muted">${t('lab.cnn.desc')}</span><dl class="kv" style="margin-top:8px"><dt>${t('lab.file')}</dt><dd class="mono">${esc(m.cnn.path)}</dd><dt>${t('lab.size')}</dt><dd class="num">${bytes(m.cnn.size)}</dd><dt>${t('lab.input')}</dt><dd class="num">${m.cnn.input}</dd></dl></div>
      <div class="c4" style="grid-column:span 4"><b>${t('lab.libs')}</b><div class="legend" style="margin-top:10px;gap:8px">${chip(L.ultralytics, 'ultralytics')}${chip(L.tensorflow, 'tensorflow')}${chip(L.mediapipe, 'mediapipe')}${chip(L.cv2, 'opencv')}${chip(L.serial, 'pyserial')}${chip(L.torch, 'torch')}</div></div></div>
      ${(!L.ultralytics || !L.tensorflow) ? `<div class="notice" style="margin-top:14px">${icon('alert')}<div>${t('lab.missing')}<div class="mono" style="margin-top:6px">pip install ultralytics tensorflow</div></div></div>` : ''}</div>`;
  },
  async loadSamples(c) {
    const s = await api.get('/api/samples?root=test_eyes&n=60');
    const g = $('#gal'); this.cls = c;
    g.innerHTML = (s[c] || []).map(n => `<img loading="lazy" src="/api/img/test_eyes/${c}/${encodeURIComponent(n)}" data-n="${esc(n)}" alt="${esc(n)}" title="${esc(n)}">`).join('') || `<div class="empty">${t('common.nodata')}</div>`;
    g.onclick = e => { const n = e.target.dataset && e.target.dataset.n; if (n) this.predictSample(c, n); };
  },
  showSingle(src, p, name) {
    const out = $('#single');
    const errs = Object.values(p.errors || {});
    let h = `<div style="display:grid;grid-template-columns:120px 1fr;gap:16px;align-items:start"><img src="${src}" alt="" style="width:120px;border-radius:10px;border:1px solid var(--line)"><div>`;
    h += `<div class="muted mono" style="font-size:12px;margin-bottom:6px">${esc(name || '')}</div>`;
    if (p.yolo) h += `<b>YOLO</b> <span class="chip st s${p.yolo.label === 'open' ? 0 : 2}">${t('eye.' + p.yolo.label)}</span>${probRow(t('eye.open'), p.yolo.p_open, 's0')}${probRow(t('eye.closed'), p.yolo.p_closed, 's2')}`;
    if (p.cnn) h += `<b>CNN</b> <span class="chip st s${p.cnn.label === 'open' ? 0 : 2}">${t('eye.' + p.cnn.label)}</span>${probRow(t('eye.open'), p.cnn.p_open, 's0')}${probRow(t('eye.closed'), p.cnn.p_closed, 's2')}`;
    if (p.agree !== undefined) h += `<span class="chip st ${p.agree ? 's0' : 's1'}">${p.agree ? t('lab.agree') : t('lab.disagree')}</span>`;
    h += `</div></div>`;
    if (errs.length) h += `<div class="notice bad" style="margin-top:12px">${icon('alert')}<div class="mono" style="font-size:12px">${errs.map(esc).join('<br>')}</div></div>`;
    out.innerHTML = h;
  },
  async predictFile(f) {
    const fd = new FormData(); fd.append('image', f); $('#single').innerHTML = `<span class="muted">${t('common.loading')}</span>`;
    try { const r = await fetch('/api/models/predict', { method: 'POST', body: fd }); const j = await r.json(); if (!j.ok) throw new Error(j.error); this.showSingle(URL.createObjectURL(f), j.result, f.name); }
    catch (e) { $('#single').innerHTML = `<div class="notice bad">${icon('alert')}<div>${esc(e.message)}</div></div>`; }
  },
  async predictSample(c, n) {
    $('#single').innerHTML = `<span class="muted">${t('common.loading')}</span>`;
    try { const j = await api.post('/api/models/predict_sample', { root: 'test_eyes', cls: c, name: n }); this.showSingle(`/api/img/test_eyes/${c}/${encodeURIComponent(n)}`, j.result, `${c}/${n}`); $('#single').scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }
    catch (e) { $('#single').innerHTML = `<div class="notice bad">${icon('alert')}<div>${esc(e.message)}</div></div>`; }
  },
  async loadDatasets() {
    const d = await api.get('/api/datasets'); const sel = $('#bDs');
    const opts = Object.entries(d).filter(([k, v]) => v.splits.all || k === 'labeled_crops');
    sel.innerHTML = opts.map(([k, v]) => `<option value="${k}">${k} (${v.path})</option>`).join('') || '<option value="">—</option>';
  },
  async runBench() {
    const root = $('#bDs').value; if (!root) return toast(t('lab.nods'), true);
    try {
      const j = await api.post('/api/models/benchmark', { root, per_class: +$('#bN').value });
      this.job = j.job; $('#bRun').hidden = true; $('#bStop').hidden = false; $('#bProg').hidden = false; $('#bOut').innerHTML = '';
      const poll = async () => {
        if (!$('#bProg')) return;
        const s = await api.get('/api/jobs/' + this.job); $('#bProg i').style.width = (s.progress * 100) + '%';
        if (s.status === 'running') return setTimeout(poll, 700);
        $('#bRun').hidden = false; $('#bStop').hidden = true; $('#bProg').hidden = true;
        if (s.status === 'error') $('#bOut').innerHTML = `<div class="notice bad">${icon('alert')}<div class="mono" style="font-size:12px">${esc((s.result && s.result.error) || s.lines.slice(-3).join('\n'))}</div></div>`;
        else if (s.result) this.showBench(s.result, root);
      };
      poll();
    } catch (e) { toast(e.message, true); }
  },
  showBench(r, root) {
    const worst = Math.max(r.yolo ? r.yolo.acc : 0, r.cnn ? r.cnn.acc : 0);
    let note = '';
    if (r.cnn && r.cnn_reversed && r.cnn_reversed.acc > r.cnn.acc + .15) note += `<div class="notice" style="margin-top:12px">${icon('alert')}<div>${t('lab.cnn.reversed', { a: pct(r.cnn_reversed.acc, 1) })}</div></div>`;
    if (worst < .65) note += `<div class="notice bad" style="margin-top:12px">${icon('alert')}<div>${t('lab.chance')} <a href="#train" style="color:var(--accent)">${t('nav.train')}</a></div></div>`;
    $('#bOut').innerHTML = `<div class="grid" style="grid-template-columns:repeat(12,1fr)"><div style="grid-column:span 4">${modelCard('YOLO', r.yolo)}</div><div style="grid-column:span 4">${modelCard('CNN (sigmoid = P(open))', r.cnn)}</div>
      <div style="grid-column:span 4"><div class="panel" style="background:var(--bg2);box-shadow:none"><div class="pb"><b>${t('lab.summary')}</b><dl class="kv" style="margin-top:8px"><dt>${t('lab.dataset')}</dt><dd class="mono">${esc(root)}</dd><dt>${t('lab.samples.n')}</dt><dd class="num">${r.total} (${r.open}/${r.closed})</dd><dt>${t('lab.agreement')}</dt><dd class="num">${r.agreement === null ? '—' : pct(r.agreement, 1)}</dd>${r.cnn_reversed ? `<dt>${t('lab.cnn.rev')}</dt><dd class="num">${pct(r.cnn_reversed.acc, 1)}</dd>` : ''}</dl></div></div></div></div>${note}
      ${r.wrong.length ? `<h3 style="font-size:13.5px;margin:18px 0 8px">${t('lab.wrong')}</h3><div class="gallery">${r.wrong.map(w => `<img loading="lazy" src="/api/img/${root}/${w.truth}/${encodeURIComponent(w.name)}" data-c="${w.truth}" data-n="${esc(w.name)}" title="${esc(w.truth)}: YOLO ${w.yolo === null ? '—' : w.yolo.toFixed(2)} / CNN ${w.cnn === null ? '—' : w.cnn.toFixed(2)}" alt="">`).join('')}</div>` : ''}`;
    $('#bOut').querySelectorAll('.gallery img').forEach(i => i.onclick = () => this.predictSample(i.dataset.c, i.dataset.n));
  },
  async loadReports() {
    const r = await api.get('/api/reports'), box = $('#reports'), names = Object.keys(r);
    if (!names.length) { box.innerHTML = `<div class="muted">${t('common.nodata')}</div>`; return; }
    box.innerHTML = `<div class="grid" style="grid-template-columns:repeat(12,1fr)">${names.map(n => {
      const rows = parseReport(r[n]); const others = r[n].split('\n').filter(l => l.trim() && !/acc=/.test(l));
      return `<div style="grid-column:span 6"><div class="chip" style="margin-bottom:8px" dir="ltr">${esc(n)}</div>
        <table><thead><tr><th>${t('lab.model')}</th><th>${t('lab.acc')}</th><th>FP</th><th>FN</th></tr></thead><tbody>${rows.map(x => `<tr><td>${esc(x.name)}</td><td class="num" style="color:${x.acc < 65 ? 'var(--s2)' : 'var(--s0)'};font-weight:600">${x.acc.toFixed(1)}%</td><td class="num">${x.fp}</td><td class="num">${x.fn}</td></tr>`).join('')}</tbody></table>
        <pre class="mono muted" style="white-space:pre-wrap;font-size:12px;margin:10px 0 0">${esc(others.join('\n'))}</pre></div>`; }).join('')}</div>`;
  },
  destroy() { },
};

/* ======================= TRAINING ======================= */
Pages.train = {
  render(root) {
    root.innerHTML = `<div class="grid">
      <section class="panel c5"><div class="ph"><h2>${t('train.datasets')}</h2></div><div class="pb" id="dsBox"></div></section>
      <section class="panel c7"><div class="ph"><h2>${t('train.collect')}</h2><span class="hint">${t('train.collect.hint')}</span></div><div class="pb">
        <p class="muted" style="margin-top:0">${t('train.collect.body')}</p>
        <div class="filters"><button class="btn" data-lbl="open">${icon('eye')}${t('train.lbl.open')}</button><button class="btn" data-lbl="closed">${icon('eye')}${t('train.lbl.closed')}</button>
          <label class="chip" style="gap:8px"><input type="checkbox" id="burst"> ${t('train.burst')}</label><span class="spacer"></span>
          <span class="chip" id="lblCnt"></span></div><div id="lblMsg" class="muted" style="margin-top:10px;font-size:12.5px"></div></div></section>
      <section class="panel c12"><div class="ph"><h2>${t('train.pipeline')}</h2><span class="hint" id="gpuHint"></span></div><div class="pb"><div class="steps" id="steps"></div></div></section>
      <section class="panel c12"><div class="ph"><h2>${t('train.console')}</h2><span class="spacer"></span><button class="btn sm danger" id="jStop" hidden>${icon('stop')}${t('common.stop')}</button></div><div class="pb"><div class="console" id="con">${t('train.console.idle')}</div></div></section>
    </div>`;
    const steps = [
      ['prepare_dataset', 'train.s1', 'train.s1.d', false], ['check_data', 'train.s2', 'train.s2.d', false],
      ['train_yolo', 'train.s3', 'train.s3.d', true], ['train_esp', 'train.s4', 'train.s4.d', true]];
    $('#steps').innerHTML = steps.map(([k, a, b, heavy], i) => `<div class="step"><div class="n">${i + 1}</div><div><b>${t(a)}</b><p>${t(b)}</p></div><button class="btn sm ${heavy ? '' : ''}" data-tool="${k}" data-heavy="${heavy}">${icon('play')}${t('common.run')}</button></div>`).join('');
    $$('#steps [data-tool]').forEach(b => b.onclick = async () => {
      if (b.dataset.heavy === 'true' && !await confirmDialog(t('train.confirm'), t('train.confirm.body'), t('common.run'))) return;
      try { const j = await api.post('/api/tools/run', { tool: b.dataset.tool }); this.follow(j.job); } catch (e) { toast(e.message, true); }
    });
    $$('[data-lbl]').forEach(b => b.onclick = () => this.label(b.dataset.lbl));
    $('#jStop').onclick = () => this.job && api.post('/api/jobs/' + this.job + '/stop');
    this.loadDs(); api.get('/api/system').then(s => { $('#gpuHint').textContent = s.gpu ? 'GPU: ' + s.gpu : (s.gpu === false ? t('train.nogpu') : t('train.notorch')); }).catch(() => { });
    this.timer = setInterval(() => this.loadDs(), 4000); if (App.snap) this.update(App.snap);
  },
  async loadDs() {
    try {
      const d = await api.get('/api/datasets'), box = $('#dsBox'); if (!box) return;
      const names = Object.keys(d);
      box.innerHTML = names.length ? names.map(k => {
        const v = d[k]; const rows = Object.entries(v.splits).map(([sp, c]) => { const o = c.open || 0, cl = c.closed || 0, tot = (o + cl) || 1;
          return `<div style="display:grid;grid-template-columns:54px 1fr auto;gap:10px;align-items:center;font-size:12.5px;margin:4px 0"><span class="muted">${sp === 'all' ? '' : sp}</span><div class="stack" style="height:10px"><i style="width:${o / tot * 100}%;background:var(--s0)"></i><i style="width:${cl / tot * 100}%;background:var(--s2)"></i></div><span class="num">${o} / ${cl}</span></div>`; }).join('');
        return `<div style="margin-bottom:14px"><div class="mono" style="font-size:12px;margin-bottom:2px">${esc(v.path)}</div>${rows}</div>`; }).join('') + `<div class="legend"><span><i style="background:var(--s0)"></i>${t('eye.open')}</span><span><i style="background:var(--s2)"></i>${t('eye.closed')}</span></div>`
        : `<div class="empty" style="padding:20px">${t('train.nods')}</div>`;
    } catch (e) { /* ignore */ }
  },
  update(s) {
    const l = s.labels || { open: 0, closed: 0 }; const c = $('#lblCnt'); if (!c) return;
    c.innerHTML = `${t('eye.open')} <b class="num">${l.open}</b> &nbsp; ${t('eye.closed')} <b class="num">${l.closed}</b>`;
    $$('[data-lbl]').forEach(b => b.disabled = !(s.engine.running && s.engine.mode === 'live'));
    $('#lblMsg').textContent = s.engine.running && s.engine.mode === 'live' ? '' : t('train.collect.need');
  },
  async label(cls) {
    const n = $('#burst').checked ? 20 : 1;
    try { for (let i = 0; i < n; i++) { await api.post('/api/engine/command', { name: 'label_' + cls }); if (n > 1) await sleep(150); } toast(t('train.saved', { n, c: t('eye.' + cls) })); } catch (e) { toast(e.message, true); }
  },
  follow(id) {
    this.job = id; const con = $('#con'); con.textContent = ''; $('#jStop').hidden = false; let since = 0;
    const poll = async () => {
      if (!$('#con')) return;
      const s = await api.get(`/api/jobs/${id}?since=${since}`); since = s.next;
      if (s.lines.length) { con.textContent += s.lines.join('\n') + '\n'; con.scrollTop = con.scrollHeight; }
      if (s.status === 'running') return setTimeout(poll, 800);
      $('#jStop').hidden = true; con.textContent += `\n— ${t('job.' + s.status)} —\n`; con.scrollTop = con.scrollHeight; this.loadDs();
    };
    poll();
  },
  destroy() { clearInterval(this.timer); },
};

/* ======================= HARDWARE ======================= */
Pages.hardware = {
  diagram() {
    const box = (x, y, w, h, title, sub, c) => `<g><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="12" fill="var(--panel2)" stroke="${c}" stroke-width="2"/><text x="${x + w / 2}" y="${y + 30}" text-anchor="middle" fill="var(--text)" font-size="15" font-weight="700">${title}</text>${sub.map((s, i) => `<text x="${x + w / 2}" y="${y + 54 + i * 17}" text-anchor="middle" fill="var(--muted)" font-size="11.5">${s}</text>`).join('')}</g>`;
    const arrow = (x1, y, x2, top, bottom) => `<g><line x1="${x1}" y1="${y}" x2="${x2}" y2="${y}" stroke="var(--accent)" stroke-width="2" marker-end="url(#ah)"/>${top ? `<text x="${(x1 + x2) / 2}" y="${y - 8}" text-anchor="middle" fill="var(--accent)" font-size="11" font-family="Consolas,monospace">${top}</text>` : ''}${bottom ? `<text x="${(x1 + x2) / 2}" y="${y + 18}" text-anchor="middle" fill="var(--muted)" font-size="10.5" font-family="Consolas,monospace">${bottom}</text>` : ''}</g>`;
    return `<svg viewBox="0 0 1120 300" style="width:100%;min-width:900px;height:auto;display:block" role="img" aria-label="${t('hw.diagram')}"><defs><marker id="ah" markerWidth="9" markerHeight="9" refX="7" refY="4.5" orient="auto"><path d="M0 0L9 4.5 0 9z" fill="var(--accent)"/></marker></defs>
      ${box(10, 20, 190, 110, t('hw.pc'), ['main.py / dashboard', 'MediaPipe + YOLO + CNN'], 'var(--accent)')}
      ${box(330, 20, 190, 110, 'ESP32-CAM', ['OV2640 QVGA', 'Wi-Fi :81 / UDP :4210'], 'var(--s0)')}
      ${box(650, 20, 190, 110, 'Remote Nano', ['OLED · joystick', 'MAX30102 · HC-05'], 'var(--s3)')}
      ${box(930, 20, 180, 110, 'Car Uno', ['L298N · servo · HC-SR04', 'MPU6050 · LEDs · HC-06'], 'var(--s1)')}
      ${arrow(200, 56, 330, 'UDP  0/1/2/3/N')}
      <g><line x1="330" y1="104" x2="200" y2="104" stroke="var(--accent)" stroke-width="2" marker-end="url(#ah)"/><text x="265" y="96" text-anchor="middle" fill="var(--accent)" font-size="11" font-family="Consolas,monospace">MJPEG video</text></g>
      ${arrow(520, 75, 650, 'UART 9600', 'GPIO13 → D0')}
      ${arrow(840, 75, 930, 'Bluetooth', 'H,bpm,ir')}
      <polyline points="1020,130 1020,250 105,250 105,132" fill="none" stroke="var(--accent)" stroke-width="2" marker-end="url(#ah)"/>
      <text x="560" y="240" text-anchor="middle" fill="var(--accent)" font-size="11" font-family="Consolas,monospace">WiFi UDP 4211  TEL,ms,bpm,ir,pitch,roll,hr_ok,mpu_ok</text>
      <text x="560" y="275" text-anchor="middle" fill="var(--muted)" font-size="11">telemetry_reader.py</text>
    </svg>`;
  },
  render(root) {
    const boards = [
      ['ESP32-CAM', 's0', ['hw.esp1', 'hw.esp2', 'hw.esp3']],
      ['Remote Nano', 's3', ['hw.nano1', 'hw.nano2', 'hw.nano3', 'hw.nano4']],
      ['Car Uno', 's1', ['hw.uno1', 'hw.uno2', 'hw.uno3', 'hw.uno4', 'hw.uno5']]];
    root.innerHTML = `<div class="grid">
      <section class="panel c12"><div class="ph"><h2>${t('hw.arch')}</h2></div><div class="pb" style="overflow-x:auto" dir="ltr">${this.diagram()}</div></section>
      ${boards.map(([n, c, items]) => `<section class="panel c4 ${c}" style="border-top:3px solid var(--state)"><div class="ph"><h2>${n}</h2></div><div class="pb"><ul style="margin:0;padding-inline-start:18px;display:grid;gap:7px;font-size:13px">${items.map(k => `<li>${t(k)}</li>`).join('')}</ul></div></section>`).join('')}
      <section class="panel c12"><div class="ph"><h2>${t('hw.states')}</h2></div><div class="pb"><table><thead><tr><th>${t('hw.col.char')}</th><th>${t('hw.col.meaning')}</th><th>${t('hw.col.led')}</th><th>${t('hw.col.buzz')}</th></tr></thead><tbody>
        ${[['0', 'led0', 'off'], ['1', 'led1', 'off'], ['2', 'led2', 'on'], ['3', 'led3', 'off'], ['N', 'ledN', 'off']].map(([c, l, b]) => `<tr class="s${c}"><td><span class="chip st">${c}</span></td><td>${t('st.' + c)}</td><td>${t('hw.' + l)}</td><td>${t('hw.buzz.' + b)}</td></tr>`).join('')}</tbody></table>
        <p class="muted" style="font-size:12.5px;margin:12px 0 0">${t('hw.states.note')}</p></div></section>
      <section class="panel c12"><div class="ph"><h2>${t('hw.firmware')}</h2><span class="spacer"></span><div class="tabs" id="fwTabs" role="tablist"></div></div><div class="pb"><div class="filters" style="margin-bottom:10px"><input type="text" id="fwQ" placeholder="${t('hw.search')}" style="min-width:240px"><span class="muted num" id="fwInfo"></span><span class="spacer"></span><button class="btn sm" id="fwCopy">${t('common.copy')}</button></div><pre class="code" id="fw"></pre></div></section>
      <section class="panel c12"><div class="notice">${icon('alert')}<div>${t('hw.safety')}</div></div></section>
    </div>`;
    api.get('/api/firmware').then(d => {
      this.files = d.files; this.cur = 0;
      $('#fwTabs').innerHTML = d.files.map((f, i) => `<button role="tab" aria-selected="${i === 0}" data-i="${i}">${esc(f.name)}</button>`).join('');
      $$('#fwTabs button').forEach(b => b.onclick = () => { this.cur = +b.dataset.i; $$('#fwTabs button').forEach(x => x.setAttribute('aria-selected', x === b)); this.code(); });
      $('#fwQ').oninput = () => this.code(); $('#fwCopy').onclick = () => { navigator.clipboard && navigator.clipboard.writeText(this.files[this.cur].text).then(() => toast(t('common.copied'))); };
      this.code();
    }).catch(e => toast(e.message, true));
  },
  code() {
    const f = this.files[this.cur]; if (!f) return; const q = $('#fwQ').value.toLowerCase();
    const lines = f.text.split('\n'); let shown = 0;
    $('#fw').innerHTML = lines.map((ln, i) => {
      if (q && !ln.toLowerCase().includes(q)) return ''; shown++;
      let h = esc(ln).replace(/(\/\/.*)$/, '<span style="color:#6b7a8c">$1</span>').replace(/\b(const|void|int|byte|bool|char|float|long|unsigned|if|else|while|for|return|case|switch|break|enum|true|false|#include|#define)\b/g, '<span style="color:#7cc7ff">$1</span>');
      return `<span style="color:#4a5568;user-select:none">${String(i + 1).padStart(4)}  </span>${h}`;
    }).filter(Boolean).join('\n');
    $('#fwInfo').textContent = `${f.lines} ${t('hw.lines')}${q ? ' · ' + shown : ''}`;
  },
  destroy() { },
};

/* ======================= SETTINGS ======================= */
Pages.settings = {
  async render(root) {
    const [sc, sys] = await Promise.all([api.get('/api/settings'), api.get('/api/system')]);
    this.sc = sc;
    const cfgRow = c => {
      let input = `<input type="${c.type === 'str' ? 'text' : 'number'}" data-cfg="${c.key}" data-type="${c.type}" value="${esc(c.value ?? '')}" ${c.type === 'float' ? 'step="any"' : ''} class="ltr" style="width:100%">`;
      if (c.key === 'SERIAL_PORT' && sys.ports.length) input = `<input list="ports" type="text" data-cfg="${c.key}" data-type="str" value="${esc(c.value ?? '')}" class="ltr" style="width:100%"><datalist id="ports">${sys.ports.map(p => `<option value="${esc(p.device)}">${esc(p.desc)}</option>`).join('')}</datalist>`;
      return `<div class="frow" style="grid-template-columns:1fr"><div class="nm">${t('set.' + c.key)} <span class="mono faint" style="font-size:11.5px">${c.key}</span></div>${input}<div class="ds">${t('set.' + c.key + '.d')}</div></div>`;
    };
    const dRow = d => d.type === 'bool'
      ? `<div class="frow"><div><div class="nm">${t('set.' + d.key)} <span class="mono faint" style="font-size:11.5px">${d.key}</span></div><div class="ds" style="margin-top:2px">${t('set.' + d.key + '.d')}</div></div><label class="switch" style="justify-self:end"><input type="checkbox" data-det="${d.key}" data-type="bool" ${d.value ? 'checked' : ''}><i></i></label></div>`
      : `<div class="frow"><div class="nm">${t('set.' + d.key)} <span class="mono faint" style="font-size:11.5px">${d.key}</span></div><div class="val" id="v_${d.key}">${d.value}</div>
         <input type="range" data-det="${d.key}" data-type="float" min="${d.min}" max="${d.max}" step="${d.step}" value="${d.value}"><div class="ds">${t('set.' + d.key + '.d')} <span class="faint">(${t('set.default')}: ${d.default})</span></div></div>`;
    const grp = (items, g) => items.filter(i => i.group === g);
    root.innerHTML = `<div class="grid">
      <section class="panel c6"><div class="ph"><h2>${t('set.link')}</h2></div><div class="pb fgrid" style="grid-template-columns:1fr">${grp(sc.config, 'link').map(cfgRow).join('')}</div></section>
      <section class="panel c6"><div class="ph"><h2>${t('set.data')}</h2></div><div class="pb fgrid" style="grid-template-columns:1fr">${grp(sc.config, 'data').map(cfgRow).join('')}
        <div class="notice info">${icon('info')}<div>${t('set.config.note')}</div></div>
        <div><button class="btn primary" id="saveCfg">${icon('save')}${t('set.save.config')}</button></div></div></section>
      <section class="panel c12"><div class="ph"><h2>${t('set.detect')}</h2><span class="hint">${t('set.detect.hint')}</span><span class="spacer"></span><button class="btn sm ghost" id="resetDet">${t('set.reset')}</button><button class="btn sm primary" id="saveDet">${icon('save')}${t('set.save.detect')}</button></div>
        <div class="pb"><div class="notice" style="margin-bottom:16px">${icon('alert')}<div>${t('set.detect.warn')}</div></div>
        ${['timing', 'fusion', 'yawn'].map(g => `<h3 style="font-size:13.5px;margin:18px 0 10px">${t('set.g.' + g)}</h3><div class="fgrid">${grp(sc.detect, g).map(dRow).join('')}</div>`).join('')}</div></section></div>`;
    $$('[data-det][type=range]').forEach(r => r.oninput = () => { $('#v_' + r.dataset.det).textContent = r.value; });
    $('#saveCfg').onclick = async () => {
      const body = {}; $$('[data-cfg]').forEach(i => body[i.dataset.cfg] = i.dataset.type === 'str' ? i.value : +i.value);
      try { await api.post('/api/settings', { config: body }); toast(t('set.saved.config')); } catch (e) { toast(e.message, true); }
    };
    $('#saveDet').onclick = async () => {
      const body = {}; $$('[data-det]').forEach(i => body[i.dataset.det] = i.dataset.type === 'bool' ? i.checked : +i.value);
      try { await api.post('/api/settings', { detect: body }); toast(t('set.saved.detect')); } catch (e) { toast(e.message, true); }
    };
    $('#resetDet').onclick = async () => { if (!await confirmDialog(t('set.reset'), t('set.reset.body'), t('set.reset'))) return; await api.post('/api/settings/reset'); this.render(root); };
  },
  destroy() { },
};

/* ======================= GUIDE ======================= */
Pages.guide = {
  render(root) {
    const th = App.snap ? App.snap.thresholds : { warning: .8, drowsy: 7 };
    root.innerHTML = `<div class="grid">
      <section class="panel c6"><div class="ph"><h2>${t('guide.quick')}</h2></div><div class="pb"><ol style="margin:0;padding-inline-start:20px;display:grid;gap:9px">${[1, 2, 3, 4, 5].map(i => `<li>${t('guide.q' + i)}</li>`).join('')}</ol></div></section>
      <section class="panel c6"><div class="ph"><h2>${t('guide.logic')}</h2></div><div class="pb" style="display:grid;gap:9px">${[1, 2, 3, 4].map(i => `<div>${t('guide.l' + i, { w: th.warning, d: th.drowsy })}</div>`).join('')}</div></section>
      <section class="panel c12"><div class="ph"><h2>${t('guide.states')}</h2></div><div class="pb"><div class="cnt" style="grid-template-columns:repeat(auto-fit,minmax(180px,1fr))">${STATES.map(s => `<div class="s${s}" style="border-top:3px solid var(--state)"><div class="v" style="color:var(--state)">${s}</div><div class="l"><b style="color:var(--text)">${t('st.' + s)}</b><br>${t('guide.st.' + s)}</div></div>`).join('')}</div></div></section>
      <section class="panel c12"><div class="ph"><h2>${t('guide.docs')}</h2><span class="spacer"></span><div class="tabs" id="docTabs" role="tablist"></div></div><div class="pb"><pre class="doc" id="doc"></pre></div></section>
      <section class="panel c12"><div class="notice">${icon('alert')}<div>${t('hw.safety')}</div></div></section></div>`;
    api.get('/api/docs').then(d => {
      this.docs = d.docs; $('#docTabs').innerHTML = d.docs.map((x, i) => `<button role="tab" aria-selected="${i === 0}" data-i="${i}">${esc(x.name.replace('.txt', ''))}</button>`).join('');
      const show = i => { $('#doc').textContent = this.docs[i] ? this.docs[i].text : ''; $$('#docTabs button').forEach(b => b.setAttribute('aria-selected', +b.dataset.i === i)); };
      $$('#docTabs button').forEach(b => b.onclick = () => show(+b.dataset.i)); show(0);
    }).catch(() => { });
  },
  destroy() { },
};
