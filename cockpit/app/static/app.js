'use strict';
/* MULTI-IFE Cockpit — front-end logic (vanilla JS + Plotly). */
(function () {

  // ------------------------------------------------------------------ constants
  const ORANGE = '#FF4D1A';
  const TEAL = '#2E8FA8';
  const STEEL = '#B7BECC';
  // Shared helpers from tiles.js (loaded before this script).
  const { ELEMENTS, WL_STYLE, elementTile, stackStrip, wlGlyph, wlChip } = window;
  const FONT = 'Aptos, "Helvetica Neue", Helvetica, Arial, sans-serif';
  const WLS = [351, 527, 1053];
  const DEFAULT_BUDGET = { 351: 1.0, 527: 1.5, 1053: 2.0 };
  const STORE_KEY = 'mf-cockpit-form-v1';
  const ID_RE = /^[A-Za-z0-9_:.-]+$/;
  function validId(id) {
    return typeof id === 'string' && ID_RE.test(id) && id.indexOf('..') < 0 && id.charAt(0) !== '.';
  }
  const PCFG = { displayModeBar: false, responsive: true };
  const ANIM_FPS = 20;
  const STAGNATION_WINDOW_NS = 0.15;   // flash length after the rho-R peak (display only)
  const REDUCED = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);

  const PULSE_FIELDS = {
    kidder: [
      ['t_start', 't_start', 'ns', 0.1, 'start of the pulse'],
      ['t_end', 't_end', 'ns', 15, 'end of the ramp (pulse switches off)'],
      ['tau_frac', 'tau_frac', '', 1.08, 'τ = tau_frac · t_end (singularity time)'],
      ['expo', 'expo', '', 1.6, 'steepness of P ∝ (1−t/τ)^−expo'],
      ['p_foot', 'p_foot', 'TW', 1.0, 'foot power at t_start'],
      ['picket_p', 'picket_p', 'TW', 0, 'picket peak power (0 = no picket)'],
      ['picket_t', 'picket_t', 'ns', 0, 'picket centre time'],
      ['picket_w', 'picket_w', 'ns', 0.5, 'picket width']
    ],
    foot_ramp: [
      ['t_start', 't_start', 'ns', 0.1, 'start of the pulse'],
      ['t_foot', 't_foot', 'ns', 6, 'foot duration'],
      ['p_foot_frac', 'p_foot_frac', '', 0.03, 'foot power / peak power'],
      ['t_ramp', 't_ramp', 'ns', 3, 'rise time foot → peak'],
      ['t_flat', 't_flat', 'ns', 2, 'duration of the peak plateau'],
      ['picket_p_frac', 'picket_p_frac', '', 0, 'picket power / peak (0 = none)'],
      ['picket_w', 'picket_w', 'ns', 0.4, 'picket width']
    ]
  };
  const ZONING_FIELDS = [
    ['n_dt', 'n_dt', 'cells', 100, 'number of DT cells'],
    ['abl_dx_um', 'abl_dx', 'µm', 0.6, 'ablator cell size'],
    ['texit_ns', 't_exit', 'ns', 30, 'end time of the simulation'],
    ['dt_out_ps', 'dt_out', 'ps', 20, 'output interval']
  ];
  const DEFAULT_TABLE =
    '# t_ns, P_TW\n0.0, 0\n0.1, 1\n6.0, 3\n10.0, 20\n13.0, 120\n15.0, 300\n15.2, 0';

  const DEFAULT_FORM = {
    name: '',
    hypothesis: '',
    wavelength_nm: 351,
    r_dt_um: 900,
    layers: [{ material: 'Be', thickness_um: 60 }],
    pulse: { mode: 'kidder', t_start: 0.1, t_end: 15, tau_frac: 1.08, expo: 1.6, p_foot: 1.0,
      picket_p: 0, picket_t: 0, picket_w: 0.5 },
    zoning: { mode: 'coarse', n_dt: 100, abl_dx_um: 0.6, texit_ns: 30, dt_out_ps: 20 }
  };

  // ------------------------------------------------------------------ helpers
  const $ = (id) => document.getElementById(id);

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
  }

  function h(tag, attrs) {
    const e = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v == null || v === false) continue;
        if (k === 'class') e.className = v;
        else if (k === 'text') e.textContent = v;
        else e.setAttribute(k, v === true ? '' : String(v));
      }
    }
    const kids = Array.prototype.slice.call(arguments, 2);
    appendKids(e, kids);
    return e;
  }
  function appendKids(e, kids) {
    for (const k of kids) {
      if (k == null || k === false) continue;
      if (Array.isArray(k)) appendKids(e, k);
      else if (k instanceof Node) e.appendChild(k);
      else e.appendChild(document.createTextNode(String(k)));
    }
  }

  const SVGNS = 'http://www.w3.org/2000/svg';
  function svgEl(tag, attrs) {
    const e = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, String(v));
    return e;
  }

  function num(v) {
    if (v == null) return null;
    const s = String(v).trim();
    if (s === '') return null;
    const n = Number(s);
    return Number.isFinite(n) ? n : null;
  }
  function isNum(v) { return typeof v === 'number' && Number.isFinite(v); }
  function fmt(v, d) {
    const n = typeof v === 'number' ? v : (v == null ? NaN : Number(v));
    return Number.isFinite(n) ? n.toFixed(d) : '—';
  }
  function fmtExp(v, d) {
    const n = Number(v);
    if (v == null || !Number.isFinite(n)) return '—';
    return n.toExponential(d == null ? 1 : d).replace('e+', 'e');
  }
  function fmtDate(sec) {
    if (!sec) return '—';
    const d = new Date(Number(sec) * 1000);
    if (isNaN(d.getTime())) return '—';
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) + ' ' +
      d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
  }
  function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }

  function toast(msg, kind) {
    const box = $('toasts');
    if (!box) return;
    const t = h('div', { class: 'toast ' + (kind || 'err'), role: 'status' }, String(msg));
    box.appendChild(t);
    setTimeout(() => {
      t.classList.add('out');
      setTimeout(() => t.remove(), 400);
    }, 5000);
  }

  function parseJSONLenient(text) {
    try { return JSON.parse(text); } catch (e) {
      return JSON.parse(text.replace(/[-+]?\bInfinity\b|\bNaN\b/g, 'null'));
    }
  }

  async function api(url, opts) {
    opts = opts || {};
    const o = { method: opts.method || 'GET', headers: {} };
    if (opts.body !== undefined) {
      o.method = opts.method || 'POST';
      o.headers['Content-Type'] = 'application/json';
      o.body = JSON.stringify(opts.body);
    }
    const res = await fetch(url, o);
    const text = await res.text();
    let data = null;
    let parseErr = null;
    if (text) {
      try { data = parseJSONLenient(text); } catch (e) { parseErr = e; }
    }
    if (!res.ok) {
      const err = new Error((data && data.error) || ('HTTP ' + res.status));
      err.status = res.status;
      err.data = data;
      throw err;
    }
    if (parseErr) throw new Error('Invalid JSON from server');
    return data;
  }

  function hasPlotly() { return typeof window.Plotly !== 'undefined'; }

  function axis(a) {
    return Object.assign({
      gridcolor: '#222', zerolinecolor: '#333', linecolor: '#444',
      tickfont: { size: 10, color: STEEL }, automargin: true
    }, a || {});
  }
  function axTitle(t) { return { text: t, font: { size: 11, color: STEEL } }; }
  function darkLayout(o) {
    o = o || {};
    const L = {
      paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
      font: { color: '#fff', family: FONT, size: 11 },
      margin: { l: 52, r: 14, t: 30, b: 40 }, showlegend: false, hovermode: 'closest'
    };
    for (const k of Object.keys(o)) if (k !== 'xaxis' && k !== 'yaxis') L[k] = o[k];
    L.xaxis = axis(o.xaxis);
    L.yaxis = axis(o.yaxis);
    return L;
  }
  function plotTitle(t) {
    return { text: t, font: { size: 12, color: STEEL }, x: 0.01, xanchor: 'left', y: 0.97 };
  }
  function vline(x, color, dash, width) {
    return { type: 'line', xref: 'x', yref: 'paper', x0: x, x1: x, y0: 0, y1: 1,
      line: { color: color, width: width || 1, dash: dash || 'solid' } };
  }
  function hline(y, color, dash) {
    return { type: 'line', xref: 'paper', yref: 'y', x0: 0, x1: 1, y0: y, y1: y,
      line: { color: color, width: 1, dash: dash || 'dash' } };
  }

  // ------------------------------------------------------------------ markdown
  function inlineMd(s) {
    return s
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
      .replace(/__([^_]+)__/g, '<b>$1</b>')
      .replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?!\*)/g, '$1<i>$2</i>');
  }
  function mdToHtml(text) {
    const lines = String(text || '').replace(/\r/g, '').split('\n');
    let out = '';
    let inList = false;
    let para = [];
    const flush = () => {
      if (para.length) { out += '<p>' + para.map(inlineMd).join('<br>') + '</p>'; para = []; }
    };
    const closeList = () => { if (inList) { out += '</ul>'; inList = false; } };
    for (const raw of lines) {
      const t = esc(raw).trim();
      let m;
      if (!t) { flush(); closeList(); continue; }
      if ((m = t.match(/^#{1,6}\s+(.*)$/))) {
        flush(); closeList();
        out += '<p class="md-h"><b>' + inlineMd(m[1]) + '</b></p>';
        continue;
      }
      if ((m = t.match(/^(?:[-*•]|\d+[.)])\s+(.*)$/))) {
        flush();
        if (!inList) { out += '<ul>'; inList = true; }
        out += '<li>' + inlineMd(m[1]) + '</li>';
        continue;
      }
      closeList();
      para.push(t);
    }
    flush(); closeList();
    return out;
  }
  function setMd(el, text) { el.innerHTML = mdToHtml(text); }

  // ------------------------------------------------------------------ params
  let PARAMS = null;
  function budgetMJ(wl) {
    const b = PARAMS && PARAMS.budget_mj;
    let v = null;
    if (b) v = b[wl] != null ? b[wl] : b[String(wl)];
    return v != null && Number.isFinite(Number(v)) ? Number(v) : (DEFAULT_BUDGET[wl] || null);
  }
  function pmaxTW() {
    return PARAMS && PARAMS.pmax_tw != null ? Number(PARAMS.pmax_tw) : 330;
  }
  function materials() {
    return PARAMS && Array.isArray(PARAMS.materials) && PARAMS.materials.length
      ? PARAMS.materials.map(String) : ['Be', 'Al', 'C'];
  }
  function matColor(m) {
    return Object.prototype.hasOwnProperty.call(ELEMENTS, m) ? ELEMENTS[m].color : STEEL;
  }

  function decorateWavelengths() {
    document.querySelectorAll('#f-wl button[data-wl], #lb-wl button[data-wl]').forEach((b) => {
      const wl = Number(b.dataset.wl);
      if (WL_STYLE[wl]) b.insertBefore(wlGlyph(wl), b.firstChild);
    });
  }

  // rho-R hero: big monospaced number, gauge out to 1.0 g/cm2, count-up on change.
  const heroPrev = new Map();
  const heroRaf = new Map();
  function paintHero(s, x) {
    s.num.textContent = fmt(x, 3);
    s.fill.style.width = (clamp(x, 0, 1) * 100).toFixed(2) + '%';
    s.wrap.classList.toggle('glow', x > 0.9);
  }
  function rhorHero(key, value, compact) {
    const v = isNum(value) ? value : null;
    const num = h('span', { class: 'hero-val' }, '—');
    const fill = h('span', { class: 'gauge-fill' });
    const wrap = h('div', { class: 'hero-rhor' + (compact ? ' compact' : '') },
      h('div', { class: 'hero-num' }, num, h('small', null, 'g/cm²')),
      h('div', { class: 'gauge', role: 'meter', 'aria-label': 'ρR on a 0 to 1.0 g/cm² scale',
        'aria-valuemin': '0', 'aria-valuemax': '1', 'aria-valuenow': v != null ? v.toFixed(3) : null },
        fill, h('span', { class: 'gauge-tick', title: '0.9 g/cm²' })),
      h('div', { class: 'gauge-scale', 'aria-hidden': 'true' }, h('span', null, '0'), h('span', null, '1.0 g/cm²')));
    const s = { num: num, fill: fill, wrap: wrap };
    if (v == null) return wrap;
    const prev = heroPrev.get(key);
    heroPrev.set(key, v);
    cancelAnimationFrame(heroRaf.get(key) || 0);
    heroRaf.delete(key);
    if (REDUCED || prev === v) { paintHero(s, v); return wrap; }
    // Count up from the previous value (or from 0 on first show) to the new one.
    const from = prev != null ? prev : 0;
    const t0 = performance.now();
    const step = (now) => {
      const k = clamp((now - t0) / 700, 0, 1);
      paintHero(s, from + (v - from) * (1 - Math.pow(1 - k, 3)));
      if (k < 1) heroRaf.set(key, requestAnimationFrame(step));
      else heroRaf.delete(key);
    };
    paintHero(s, from);
    heroRaf.set(key, requestAnimationFrame(step));
    return wrap;
  }

  async function loadParams() {
    try {
      PARAMS = await api('/api/params');
    } catch (e) {
      toast('Could not load parameters: ' + e.message);
    }
    updateBudgetLabels();
    renderLayers();
    renderParams();
    schedulePreview();
  }

  function updateBudgetLabels() {
    document.querySelectorAll('[data-budget]').forEach((el) => {
      const b = budgetMJ(Number(el.dataset.budget));
      el.textContent = (b != null ? b.toFixed(1) : '?') + ' MJ budget';
    });
  }

  function renderParams() {
    const free = $('params-free');
    const fixed = $('params-fixed');
    const extra = $('params-extra');
    if (!free || !fixed || !extra) return;
    if (!PARAMS) {
      free.replaceChildren(h('tbody', null, h('tr', null, h('td', { class: 'muted' }, 'Parameters not loaded.'))));
      fixed.replaceChildren();
      extra.replaceChildren();
      return;
    }
    const fhead = h('thead', null, h('tr', null, h('th', null, 'Parameter'), h('th', null, 'Unit'), h('th', null, 'Note')));
    const fbody = h('tbody');
    for (const p of (PARAMS.free || [])) {
      fbody.appendChild(h('tr', null,
        h('td', null, h('div', { class: 'pname' }, p.label || p.key), h('code', { class: 'pkey' }, p.key || '')),
        h('td', { class: 'unit' }, p.unit || ''),
        h('td', { class: 'note-cell' }, p.note || '')));
    }
    free.replaceChildren(fhead, fbody);

    const xhead = h('thead', null, h('tr', null, h('th', null, 'Quantity'), h('th', null, 'Value')));
    const xbody = h('tbody');
    for (const row of (PARAMS.fixed || [])) {
      const name = Array.isArray(row) ? row[0] : (row && row.name);
      const val = Array.isArray(row) ? row[1] : (row && row.value);
      xbody.appendChild(h('tr', null, h('td', null, String(name == null ? '' : name)),
        h('td', { class: 'mono' }, typeof val === 'object' ? JSON.stringify(val) : String(val == null ? '' : val))));
    }
    fixed.replaceChildren(xhead, xbody);

    const chips = h('div', { class: 'chips' });
    for (const wl of WLS) {
      chips.appendChild(h('div', { class: 'chip' },
        h('span', { class: 'chip-k' }, wlChip(wl, true), ' budget'),
        h('span', { class: 'chip-v' }, fmt(budgetMJ(wl), 1) + ' MJ')));
    }
    chips.appendChild(h('div', { class: 'chip' }, h('span', { class: 'chip-k' }, 'peak power limit'),
      h('span', { class: 'chip-v' }, fmt(pmaxTW(), 0) + ' TW')));
    chips.appendChild(h('div', { class: 'chip' }, h('span', { class: 'chip-k' }, 'ablator materials'),
      h('span', { class: 'chip-v tiles' }, materials().map((m) => elementTile(m, 44)))));
    extra.replaceChildren(chips);
  }

  // ------------------------------------------------------------------ design form
  const F = {
    wl: 351,
    layers: [{ material: 'Be', thickness_um: 60 }],
    pulseMode: 'kidder',
    zoning: 'coarse'
  };
  let submitting = false;
  let pvOk = false;
  let pvTimer = null;
  let pvSeq = 0;

  function buildFields(container, defs, prefix) {
    container.replaceChildren();
    for (const d of defs) {
      const [key, label, unit, def, hint] = d;
      const inp = h('input', { id: prefix + key, type: 'number', step: 'any', inputmode: 'decimal' });
      inp.value = String(def);
      container.appendChild(h('label', { class: 'field' },
        h('span', { class: 'flabel' }, label, unit ? ' ' : null, unit ? h('em', null, unit) : null),
        inp,
        h('small', { class: 'hint' }, hint)));
    }
  }

  function setWl(wl) {
    if (!WLS.includes(wl)) wl = 351;
    F.wl = wl;
    document.querySelectorAll('#f-wl button[data-wl]').forEach((b) => {
      const on = Number(b.dataset.wl) === wl;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  function setPulseMode(mode) {
    if (!['kidder', 'foot_ramp', 'table'].includes(mode)) mode = 'kidder';
    F.pulseMode = mode;
    document.querySelectorAll('#pulse-tabs button[data-mode]').forEach((b) => {
      const on = b.dataset.mode === mode;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    document.querySelectorAll('.pulse-pane').forEach((p) => { p.hidden = p.dataset.pane !== mode; });
  }

  function setZoning(mode) {
    if (!['coarse', 'scoring', 'custom'].includes(mode)) mode = 'coarse';
    F.zoning = mode;
    document.querySelectorAll('#f-zoning button[data-zoning]').forEach((b) => {
      const on = b.dataset.zoning === mode;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    $('fields-zoning').hidden = mode !== 'custom';
  }

  function renderLayers() {
    const box = $('layers');
    if (!box) return;
    box.replaceChildren();
    const mats = materials();
    const n = F.layers.length;
    F.layers.forEach((L, i) => {
      const sel = h('select', { class: 'layer-mat', 'data-i': i, 'aria-label': 'Material of layer ' + (i + 1) });
      for (const m of mats) sel.appendChild(h('option', { value: m }, m));
      if (L.material && !mats.includes(L.material)) sel.appendChild(h('option', { value: L.material }, L.material));
      sel.value = L.material || mats[0];
      const inp = h('input', { type: 'number', class: 'layer-th', 'data-i': i, step: 'any', min: '0',
        inputmode: 'decimal', 'aria-label': 'Thickness of layer ' + (i + 1) + ' in µm' });
      inp.value = L.thickness_um == null ? '' : String(L.thickness_um);
      const mk = (txt, act, dis, title) => h('button', { type: 'button', class: 'icon-btn', 'data-act': act,
        'data-i': i, disabled: dis, title: title, 'aria-label': title }, txt);
      box.appendChild(h('div', { class: 'layer-row' },
        h('span', { class: 'layer-idx' }, String(i + 1)),
        elementTile(sel.value, 44),
        sel,
        h('label', { class: 'layer-th-wrap thick' }, inp, h('span', { class: 'unit' }, 'µm')),
        h('div', { class: 'layer-btns' },
          mk('↑', 'up', i === 0, 'Move layer inward'),
          mk('↓', 'down', i === n - 1, 'Move layer outward'),
          mk('×', 'rm', n <= 1, 'Remove layer'))));
    });
  }

  function parseTable(text) {
    const rows = [];
    const bad = [];
    String(text || '').split('\n').forEach((line, idx) => {
      const s = line.trim();
      if (!s || s.startsWith('#')) return;
      const parts = s.split(/[\s,;]+/).filter(Boolean);
      const a = parts.length >= 2 ? num(parts[0]) : null;
      const b = parts.length >= 2 ? num(parts[1]) : null;
      if (parts.length !== 2 || a == null || b == null) bad.push(idx + 1);
      else rows.push([a, b]);
    });
    return { rows, bad };
  }

  function readPulse() {
    const m = F.pulseMode;
    if (m === 'table') {
      return { mode: 'table', table: parseTable($('f-table').value).rows, scale_to_budget: $('f-scale').checked };
    }
    const p = { mode: m };
    for (const d of PULSE_FIELDS[m]) p[d[0]] = num($('p-' + m + '-' + d[0]).value);
    return p;
  }

  function readZoning() {
    const z = { mode: F.zoning };
    for (const d of ZONING_FIELDS) z[d[0]] = num($('z-' + d[0]).value);
    return z;
  }

  function getForm() {
    return {
      name: $('f-name').value.trim(),
      hypothesis: $('f-hypothesis').value.trim(),
      wavelength_nm: F.wl,
      r_dt_um: num($('f-rdt').value),
      layers: F.layers.map((L) => ({ material: L.material, thickness_um: L.thickness_um })),
      pulse: readPulse(),
      zoning: readZoning()
    };
  }

  function localErrors() {
    const errs = [];
    if (F.pulseMode === 'table') {
      const t = parseTable($('f-table').value);
      if (t.bad.length) errs.push('Pulse table: line(s) ' + t.bad.join(', ') + ' not understood (expected "t_ns, P_TW").');
      if (t.rows.length < 2) errs.push('Pulse table needs at least two points.');
    }
    F.layers.forEach((L, i) => {
      if (L.thickness_um == null) errs.push('Layer ' + (i + 1) + ': thickness missing.');
    });
    return errs;
  }

  function normLayers(layers) {
    if (!Array.isArray(layers)) return null;
    const out = [];
    for (const l of layers) {
      if (Array.isArray(l)) out.push({ material: String(l[0] || 'Be'), thickness_um: num(l[1]) });
      else if (l && typeof l === 'object') out.push({ material: String(l.material || 'Be'), thickness_um: num(l.thickness_um) });
    }
    return out.length ? out : null;
  }

  function setForm(f) {
    f = f || {};
    $('f-name').value = f.name || '';
    $('f-hypothesis').value = f.hypothesis || '';
    setWl(Number(f.wavelength_nm) || 351);
    const r = num(f.r_dt_um);
    $('f-rdt').value = String(r != null ? r : DEFAULT_FORM.r_dt_um);
    F.layers = normLayers(f.layers) || DEFAULT_FORM.layers.map((l) => Object.assign({}, l));
    renderLayers();

    const p = (f.pulse && typeof f.pulse === 'object') ? f.pulse : DEFAULT_FORM.pulse;
    const mode = ['kidder', 'foot_ramp', 'table'].includes(p.mode) ? p.mode : 'kidder';
    if (mode === 'table') {
      const tab = Array.isArray(p.table) ? p.table : [];
      $('f-table').value = tab.length
        ? '# t_ns, P_TW\n' + tab.map((row) => (Array.isArray(row) ? row[0] + ', ' + row[1] : '')).filter(Boolean).join('\n')
        : DEFAULT_TABLE;
      $('f-scale').checked = !!p.scale_to_budget;
    } else {
      for (const d of PULSE_FIELDS[mode]) {
        const v = num(p[d[0]]);
        $('p-' + mode + '-' + d[0]).value = String(v != null ? v : d[3]);
      }
    }
    setPulseMode(mode);

    const z = (f.zoning && typeof f.zoning === 'object') ? f.zoning : DEFAULT_FORM.zoning;
    for (const d of ZONING_FIELDS) {
      const v = num(z[d[0]]);
      $('z-' + d[0]).value = String(v != null ? v : d[3]);
    }
    setZoning(z.mode || 'coarse');
    schedulePreview();
  }

  function saveForm() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(getForm())); } catch (e) { /* storage unavailable */ }
  }
  function loadStoredForm() {
    try {
      const s = localStorage.getItem(STORE_KEY);
      if (s) {
        const f = JSON.parse(s);
        if (f && typeof f === 'object') return f;
      }
    } catch (e) { /* ignore */ }
    return null;
  }

  // ------------------------------------------------------------------ preview
  function schedulePreview() {
    clearTimeout(pvTimer);
    pvTimer = setTimeout(runPreview, 300);
    saveForm();
  }

  async function runPreview() {
    const seq = ++pvSeq;
    const form = getForm();
    const local = localErrors();
    drawTarget(form);
    try {
      const r = await api('/api/preview', { body: form });
      if (seq !== pvSeq) return;
      renderPreview(r || {}, local);
    } catch (e) {
      if (seq !== pvSeq) return;
      pvOk = false;
      updateRunBtn();
      renderMsgs(['Preview failed: ' + e.message].concat(local), []);
    }
  }

  function renderPreview(r, local) {
    const errors = local.concat(Array.isArray(r.errors) ? r.errors : []);
    const warnings = Array.isArray(r.warnings) ? r.warnings : [];
    const pulse = Array.isArray(r.pulse) ? r.pulse : [];
    const pmax = r.pmax_tw != null ? Number(r.pmax_tw) : pmaxTW();
    plotPreviewPulse(pulse, pmax);

    let peak = null;
    for (const p of pulse) if (Array.isArray(p) && isNum(p[1])) peak = peak == null ? p[1] : Math.max(peak, p[1]);

    const chips = $('pv-stats');
    chips.replaceChildren();
    const chip = (label, value, cls) => h('div', { class: 'chip' + (cls ? ' ' + cls : '') },
      h('span', { class: 'chip-k' }, label), h('span', { class: 'chip-v' }, value));
    const e = num(r.energy_kj);
    const b = num(r.budget_kj);
    chips.appendChild(chip('energy', fmt(e, 0) + ' / ' + fmt(b, 0) + ' kJ',
      e != null && b != null && e > b * 1.0000001 ? 'bad' : ''));
    chips.appendChild(chip('peak power', fmt(peak, 0) + ' / ' + fmt(pmax, 0) + ' TW',
      peak != null && pmax != null && peak > pmax ? 'bad' : ''));
    chips.appendChild(chip('R0', fmt(r.r0_um, 0) + ' µm'));
    chips.appendChild(chip('DT mass', fmt(r.dt_mass_mg, 3) + ' mg'));
    const il = num(r.ilambda2);
    chips.appendChild(chip('Iλ²', fmtExp(il, 1) + ' W·µm²/cm²', il != null && il > 1e15 ? 'warn' : ''));

    renderMsgs(errors, warnings);
    pvOk = errors.length === 0 && pulse.length > 0;
    updateRunBtn();
  }

  function renderMsgs(errors, warnings) {
    const ul = $('pv-msgs');
    ul.replaceChildren();
    for (const e of errors) ul.appendChild(h('li', { class: 'msg err' }, String(e)));
    for (const w of warnings) ul.appendChild(h('li', { class: 'msg warn' }, String(w)));
    if (!errors.length && !warnings.length) ul.appendChild(h('li', { class: 'msg ok' }, 'No problems found.'));
  }

  function plotPreviewPulse(pulse, pmax) {
    if (!hasPlotly()) return;
    const x = pulse.map((p) => p[0]);
    const y = pulse.map((p) => p[1]);
    const layout = darkLayout({
      height: 220,
      margin: { l: 48, r: 12, t: 12, b: 38 },
      xaxis: { title: axTitle('t [ns]'), rangemode: 'tozero' },
      yaxis: { title: axTitle('P [TW]'), rangemode: 'tozero' },
      shapes: pmax ? [hline(pmax, STEEL, 'dot')] : [],
      annotations: pmax ? [{ xref: 'paper', x: 0.01, xanchor: 'left', y: pmax, yref: 'y', yanchor: 'bottom',
        text: 'P_max ' + fmt(pmax, 0) + ' TW', showarrow: false, font: { size: 10, color: STEEL } }] : []
    });
    Plotly.react('pv-pulse', [{
      x: x, y: y, type: 'scatter', mode: 'lines', line: { color: ORANGE, width: 2 },
      fill: 'tozeroy', fillcolor: 'rgba(255,77,26,0.18)',
      hovertemplate: '%{x:.2f} ns<br>%{y:.1f} TW<extra></extra>'
    }], layout, PCFG);
  }

  function drawTarget(form) {
    const svg = $('pv-target');
    const legend = $('pv-legend');
    svg.replaceChildren();
    legend.replaceChildren();
    const rdt = num(form.r_dt_um);
    const layers = (form.layers || []).filter((l) => isNum(l.thickness_um) && l.thickness_um > 0);
    if (rdt == null || rdt <= 0) {
      const t = svgEl('text', { x: 110, y: 112, 'text-anchor': 'middle', fill: STEEL, 'font-size': 11 });
      t.textContent = 'enter a DT radius';
      svg.appendChild(t);
      return;
    }
    let R = rdt;
    const radii = layers.map((l) => (R += l.thickness_um));
    const s = 92 / R;
    const cx = 110;
    const cy = 110;
    for (let k = 0; k < 12; k++) {
      const a = (k + 0.5) * Math.PI / 6;
      svg.appendChild(svgEl('line', {
        x1: cx + Math.cos(a) * 109, y1: cy + Math.sin(a) * 109,
        x2: cx + Math.cos(a) * 97, y2: cy + Math.sin(a) * 97,
        stroke: ORANGE, 'stroke-width': 1.2, 'stroke-linecap': 'round', opacity: 0.8
      }));
    }
    for (let i = layers.length - 1; i >= 0; i--) {
      svg.appendChild(svgEl('circle', { cx: cx, cy: cy, r: Math.max(radii[i] * s, 0.5),
        fill: matColor(layers[i].material), stroke: '#000', 'stroke-width': 0.4 }));
    }
    svg.appendChild(svgEl('circle', { cx: cx, cy: cy, r: rdt * s, fill: TEAL, stroke: '#000', 'stroke-width': 0.4 }));
    svg.appendChild(svgEl('circle', { cx: cx, cy: cy, r: rdt * s, fill: 'none', stroke: '#fff',
      'stroke-width': 0.6, 'stroke-dasharray': '2 2', opacity: 0.6 }));

    const item = (node, text) => h('div', { class: 'legend-item' }, node, h('span', null, text));
    legend.appendChild(item(elementTile('DT', 40), 'DT  r = ' + fmt(rdt, 0) + ' µm'));
    layers.forEach((l, i) => legend.appendChild(item(elementTile(String(l.material), 40),
      (i + 1) + '. ' + l.material + '  ' + fmt(l.thickness_um, 1) + ' µm')));
    legend.appendChild(h('div', { class: 'legend-item muted' }, 'outer radius ' + fmt(R, 0) + ' µm · to scale'));
  }

  function updateRunBtn() {
    const btn = $('run-btn');
    btn.disabled = !pvOk || submitting;
    $('run-hint').textContent = submitting ? 'Submitting…' : (pvOk ? '' : 'Fix the errors in the preview first.');
  }

  async function submitRun() {
    if (submitting || !pvOk) return;
    submitting = true;
    updateRunBtn();
    try {
      const r = await api('/api/run', { body: { form: getForm(), ai_validation: $('f-aival').checked } });
      if (r && r.id) {
        location.hash = '#run/' + encodeURIComponent(r.id);
      } else {
        throw new Error((r && r.error) || 'server returned no run id');
      }
    } catch (e) {
      const errs = e.data && Array.isArray(e.data.errors) ? e.data.errors : [];
      toast('Run rejected: ' + e.message + (errs.length ? ' — ' + errs.join('; ') : ''));
    } finally {
      submitting = false;
      updateRunBtn();
    }
  }

  // ------------------------------------------------------------------ AI design
  async function aiDraft() {
    const hyp = $('ai-hypothesis').value.trim();
    if (!hyp) { toast('Write a hypothesis first.', 'warn'); return; }
    const wl = Number($('ai-wavelength').value) || 351;
    const btn = $('ai-draft');
    btn.disabled = true;
    $('ai-wait').hidden = false;
    $('ai-out').hidden = true;
    try {
      const r = await api('/api/design', { body: { hypothesis: hyp, wavelength_nm: wl } });
      showAiDesign(r || {}, hyp, wl);
    } catch (e) {
      toast('AI design failed: ' + e.message);
    } finally {
      btn.disabled = false;
      $('ai-wait').hidden = true;
    }
  }

  function showAiDesign(r, hyp, wl) {
    $('ai-out').hidden = false;
    const d = r.design;
    const claude = r.claude || {};
    const gpt = r.gpt || {};
    $('ai-rat-label').textContent = 'Rationale · ' + ((d && d.model) || claude.model || 'Claude Opus 5.5');
    const rat = $('ai-rationale');
    if (d && typeof d === 'object') {
      setMd(rat, d.rationale || '(no rationale given)');
      const current = getForm();
      setForm({
        name: d.name || current.name,
        hypothesis: hyp,
        wavelength_nm: Number(d.wavelength_nm) || wl,
        r_dt_um: d.r_dt_um,
        layers: d.layers,
        pulse: d.pulse,
        zoning: current.zoning
      });
      toast('AI design loaded into the form.', 'ok');
    } else {
      rat.replaceChildren(h('p', { class: 'ai-error' }, claude.error ? 'Error: ' + claude.error : 'No design returned.'));
    }
    $('ai-crit-label').textContent = 'Critique · ' + (gpt.model || 'GPT-5.5');
    const crit = $('ai-critique');
    if (gpt.text) setMd(crit, gpt.text);
    else crit.replaceChildren(h('p', { class: 'ai-error' }, gpt.error ? 'Error: ' + gpt.error : 'No critique returned.'));
  }

  // ------------------------------------------------------------------ leaderboard
  let lbTimer = null;
  let lbDebounce = null;
  let lbSeq = 0;
  let lbData = { rows: [], total: 0, facets: {}, best: null };
  let lbSig = '';
  let lbFacetSig = '';
  let lbErrShown = false;
  const LB = { wl: 'all', source: 'all', material: '', campaign: '', grade: 'all', working: false, valid: false, scoring: false,
    min: '', q: '', sort: 'score', limit: 300 };
  const RUNNING_STATES = ['queued', 'AI validation', 'waiting for CPU slot', 'running MULTI-IFE',
    'parsing output', 'AI analysis'];

  function isValidRow(r) { return !!r.ok && r.status === 'done'; }
  function isRunningRow(r) { return (!r.source || r.source === 'cockpit') && RUNNING_STATES.includes(r.status); }
  function isSubmission(r) { return r.source === 'submission'; }

  function startLb() {
    readLbFilters();
    refreshLb();
    clearInterval(lbTimer);
    lbTimer = setInterval(() => { if (!document.hidden) refreshLb(); }, 5000);
  }
  function stopLb() {
    clearInterval(lbTimer);
    lbTimer = null;
    clearTimeout(lbDebounce);
  }

  function lbVal(id, def) { const el = $(id); return el ? el.value : def; }
  function lbChk(id) { const el = $(id); return !!(el && el.checked); }

  function readLbFilters() {
    LB.source = lbVal('lb-source', 'all') || 'all';
    LB.material = lbVal('lb-material', '') || '';
    LB.campaign = lbVal('lb-campaign', '') || '';
    LB.grade = lbVal('lb-grade', 'all') || 'all';
    LB.min = String(lbVal('lb-min', '') || '').trim();
    LB.q = String(lbVal('lb-q', '') || '').trim();
    LB.sort = lbVal('lb-sort', 'score') === 'date' ? 'date' : 'score';
    LB.limit = Number(lbVal('lb-limit', '300')) || 300;
    LB.valid = lbChk('lb-valid');
    LB.working = lbChk('lb-working');
    LB.scoring = lbChk('lb-scoring');
  }

  function filtersActive() {
    return LB.wl !== 'all' || LB.source !== 'all' || !!LB.material || !!LB.campaign || LB.grade !== 'all' || LB.working || LB.valid ||
      LB.scoring || num(LB.min) != null || !!LB.q;
  }

  function lbQuery() {
    const p = new URLSearchParams();
    if (LB.wl !== 'all') p.set('wl', LB.wl);
    if (LB.source && LB.source !== 'all') p.set('source', LB.source);
    if (LB.material) p.set('material', LB.material);
    if (LB.campaign) p.set('campaign', LB.campaign);
    if (LB.grade && LB.grade !== 'all') p.set('grade', LB.grade);
    if (LB.working) p.set('working', '1');
    p.set('status', LB.valid ? 'ok' : 'all');
    if (LB.scoring) p.set('zoning', 'scoring');
    const m = num(LB.min);
    if (m != null) p.set('min_score', String(m));
    if (LB.q) p.set('q', LB.q);
    p.set('sort', LB.sort);
    p.set('limit', String(LB.limit));
    return p.toString();
  }

  function scheduleLb() {
    clearTimeout(lbDebounce);
    lbDebounce = setTimeout(refreshLb, 250);
  }

  function onLbFilter() {
    readLbFilters();
    scheduleLb();
  }

  async function refreshLb() {
    const seq = ++lbSeq;
    const query = lbQuery();
    try {
      let d = await api('/api/runs?' + query);
      if (seq !== lbSeq) return;
      if (Array.isArray(d)) d = { rows: d, total: d.length, facets: {}, best: null };
      if (!d || typeof d !== 'object') d = { rows: [], total: 0, facets: {}, best: null };
      if (!Array.isArray(d.rows)) d.rows = [];
      lbErrShown = false;
      const sig = query + '\u0003' + JSON.stringify(d);
      if (sig === lbSig) return;
      lbSig = sig;
      lbData = d;
      updateFacets(d.facets || {});
      renderLb();
    } catch (e) {
      if (seq !== lbSeq) return;
      if (!lbErrShown) toast('Leaderboard: ' + e.message);
      lbErrShown = true;
    }
  }

  function fillSelect(sel, values, allLabel) {
    if (!sel) return;
    const cur = sel.value;
    const vals = values.slice();
    if (cur && !vals.includes(cur)) vals.unshift(cur);
    sel.replaceChildren(h('option', { value: '' }, allLabel), ...vals.map((v) => h('option', { value: v }, v)));
    sel.value = cur;
  }

  function updateFacets(f) {
    const camps = Array.isArray(f.campaigns) ? f.campaigns.map(String) : [];
    const mats = Array.isArray(f.materials) ? f.materials.map(String) : [];
    const sig = camps.join('\u0001') + '\u0002' + mats.join('\u0001');
    if (sig === lbFacetSig) return;
    lbFacetSig = sig;
    fillSelect($('lb-material'), mats, 'All materials');
    fillSelect($('lb-campaign'), camps, 'All campaigns');
  }

  function zoningBadge(z) {
    const label = String(z || '—');
    const key = label.toLowerCase();
    const cls = ['coarse', 'scoring', 'custom'].includes(key) ? key : 'muted';
    return h('span', { class: 'badge ' + cls }, label);
  }

  function sourceBadge(r) {
    const s = String((r && r.source) || 'cockpit');
    const label = s + (r && r.host === 'vps' ? ' · vps' : '');
    return h('span', { class: 'badge src src-' + s.replace(/[^a-z]/g, '') }, label);
  }

  function checksMarks(c) {
    if (!c || typeof c !== 'object') return null;
    const span = h('span', { class: 'checks' });
    const items = [['valid', 'valid'], ['reached_100ns', '100 ns'], ['energy_ok', 'energy']];
    for (const [k, label] of items) {
      if (!Object.prototype.hasOwnProperty.call(c, k)) continue;
      const yes = !!c[k];
      span.appendChild(h('span', { class: 'chk ' + (yes ? 'yes' : 'no'), title: k }, (yes ? '✓ ' : '✗ ') + label));
    }
    if (isNum(c.peak_TW)) span.appendChild(h('span', { class: 'chk', title: 'peak_TW' }, 'peak ' + fmt(c.peak_TW, 0) + ' TW'));
    const rb = c.robustness_R_pm1pct;
    if (Array.isArray(rb) && rb.length === 2 && isNum(rb[0]) && isNum(rb[1])) {
      span.appendChild(h('span', { class: 'chk', title: 'ρR with R_DT ±1 %' }, 'R±1 %: ' + fmt(rb[0], 3) + '–' + fmt(rb[1], 3)));
    }
    return span;
  }

  function campaignCell(r) {
    if (!r.campaign) return '—';
    const sub = [r.recipe, r.tag, r.gen != null ? 'gen ' + r.gen : null]
      .filter((x) => x != null && x !== '').join(' · ');
    return h('div', null,
      h('div', { class: 'camp-name', title: String(r.campaign) }, String(r.campaign)),
      sub ? h('div', { class: 'camp-sub' }, sub) : null);
  }

  function renderBest(rows) {
    const best = $('lb-best');
    best.replaceChildren();
    const srv = lbData.best && typeof lbData.best === 'object' ? lbData.best : null;
    for (const wl of WLS) {
      let top = null;
      if (srv) top = srv[String(wl)] || null;
      else {
        const cand = rows.filter((r) => isValidRow(r) && Number(r.wavelength_nm) === wl && isNum(r.score));
        cand.sort((a, b) => b.score - a.score);
        top = cand[0] || null;
      }
      const sub = top ? [top.source || 'cockpit',
        isNum(top.t_peak_ns) ? 't_peak ' + fmt(top.t_peak_ns, 2) + ' ns' : null,
        top.zoning || null].filter(Boolean).join(' · ') : null;
      const card = h('div', { class: 'best-card' + (top ? '' : ' empty'), 'data-id': top ? top.id : null,
        tabindex: top ? '0' : null, role: top ? 'link' : null },
        h('div', { class: 'bc-wl' }, wlChip(wl, true), ' · ' + fmt(budgetMJ(wl), 1) + ' MJ'),
        rhorHero('best:' + wl, top ? top.score : null, true),
        h('div', { class: 'bc-name' }, top ? (top.name || top.id) : 'no valid run yet'),
        sub ? h('div', { class: 'bc-sub' }, sub) : null);
      best.appendChild(card);
    }
  }

  const GRADE_TIPS = {
    A: 'A: valid run, physically plausible, at most 2 physics warnings',
    B: 'B: valid run, physically plausible, 3+ physics warnings',
    C: 'C: valid run, but the physics screen flags it impossible (e.g. laser intensity beyond LPI limits) — result not credible',
    F: 'F: run failed or invalid',
  };
  function gradeBadge(r) {
    const g = r.grade;
    if (!g) return h('span', { class: 'grade-na' }, '—');
    const w = num(r.phys_warnings);
    const tip = GRADE_TIPS[g] + (w != null && g !== 'F' ? ' · ' + w + ' warning(s)' : '');
    return h('span', { class: 'grade-badge grade-' + g, title: tip }, g);
  }

  function lbRow(r, rank, seenTop) {
    const valid = isValidRow(r);
    const running = isRunningRow(r);
    let cls = running ? 'running' : (valid ? 'valid' : (r.status === 'failed' ? 'failed invalid' : 'invalid'));
    const wlKey = String(r.wavelength_nm);
    if (valid && !seenTop.has(wlKey)) { seenTop.add(wlKey); cls += ' top'; }
    if (isSubmission(r)) cls += ' submission-row';
    if (r.works === false) cls += ' broken';
    let statusText = r.status || '—';
    if (r.status === 'done' && !r.ok) statusText = 'invalid';
    const statusCell = h('td', { class: 'status' },
      running ? h('span', { class: 'spinner small' }) : null,
      h('span', { class: 'status-txt' }, String(statusText)));
    const ai = r.ai_valid === true ? h('span', { class: 'ai-yes', title: 'AI verification passed' }, '✓')
      : r.ai_valid === false ? h('span', { class: 'ai-no', title: 'AI verification failed' }, '✗')
        : h('span', { class: 'ai-na' }, '—');
    const il = num(r.ilambda2);
    const sub = isSubmission(r);
    return h('tr', { class: cls, 'data-id': r.id, tabindex: '0' },
      h('td', { class: 'rank' }, rank != null ? String(rank) : '—'),
      h('td', { class: 'grade' }, gradeBadge(r)),
      h('td', { class: 'name' },
        h('span', { class: 'name-txt' }, String(r.name || r.id)),
        sub ? h('span', { class: 'badge submission' }, 'SUBMISSION') : null,
        sub ? checksMarks(r.checks) : null,
        r.works === false && r.why
          ? h('div', { class: 'why-line', title: r.why + ' — open the run for the full brief' }, '✗ ' + r.why)
          : null),
      h('td', null, r.wavelength_nm != null ? wlChip(r.wavelength_nm, true) : '—'),
      h('td', { class: 'score' }, fmt(r.score, 3)),
      h('td', null, fmt(r.t_peak_ns, 2)),
      h('td', null, fmt(r.rho_max, 1)),
      h('td', null, fmt(r.r_dt_um, 0)),
      h('td', null, sourceBadge(r)),
      h('td', { class: 'camp' }, campaignCell(r)),
      h('td', { class: 'layers-cell mono' }, r.layers ? String(r.layers) : '—'),
      h('td', { class: 'il2' + (il != null && il > 1e15 ? ' warn' : ''),
        title: il != null && il > 1e15 ? 'above 1e15 W·µm²/cm² (LPI risk)' : null }, fmtExp(il, 1)),
      h('td', null, zoningBadge(r.zoning)),
      statusCell,
      h('td', { class: 'ai' }, ai),
      h('td', { class: 'date' }, fmtDate(r.created)));
  }

  function renderLb() {
    const rows = (Array.isArray(lbData.rows) ? lbData.rows : []).filter((r) => r && typeof r === 'object');
    const total = isNum(lbData.total) ? lbData.total : rows.length;
    renderBest(rows);

    const byScore = (a, b) => (isNum(b.score) ? b.score : -1) - (isNum(a.score) ? a.score : -1);
    const valid = rows.filter(isValidRow).sort(byScore);
    const rankOf = new Map();
    valid.forEach((r, i) => rankOf.set(r, i + 1));
    let ordered;
    if (LB.sort === 'date') {
      ordered = rows.slice();
    } else {
      const subs = valid.filter(isSubmission).sort((a, b) => Number(a.wavelength_nm) - Number(b.wavelength_nm));
      ordered = subs.concat(valid.filter((r) => !isSubmission(r)), rows.filter(isRunningRow),
        rows.filter((r) => !isValidRow(r) && !isRunningRow(r)));
    }
    const seenTop = new Set();
    const frag = document.createDocumentFragment();
    for (const r of ordered) frag.appendChild(lbRow(r, rankOf.get(r), seenTop));
    $('lb-body').replaceChildren(frag);

    const count = $('lb-count');
    if (count) count.textContent = 'showing ' + rows.length + ' of ' + total;
    const empty = $('lb-empty');
    empty.hidden = rows.length > 0;
    if (!rows.length) {
      empty.textContent = filtersActive()
        ? 'No runs match the filters.'
        : 'No runs yet — design a target and press “Run simulation”.';
    }
  }

  function openFromEvent(e) {
    const el = e.target.closest('[data-id]');
    if (el && el.dataset.id && validId(el.dataset.id)) location.hash = '#run/' + encodeURIComponent(el.dataset.id);
  }

  // ------------------------------------------------------------------ run detail
  const STEPS = ['AI validation', 'MULTI-IFE', 'parsing', 'AI analysis', 'done'];
  const STEP_MAP = { 'queued': -1, 'AI validation': 0, 'waiting for CPU slot': 1, 'running MULTI-IFE': 1,
    'parsing output': 2, 'AI analysis': 3, 'done': 5 };
  const R = { id: null, src: null, imp: null, active: false, token: 0, meta: null, viz: null,
    vizLoading: false, pollTimer: null };
  let A = null;
  let animSpeed = 1;

  function setDownload(id) {
    const dl = $('run-download');
    if (!dl) return;
    if (id) {
      dl.href = '/api/run/' + encodeURIComponent(id) + '/input';
      dl.setAttribute('download', id + '.input');
    } else {
      dl.href = '#';
      dl.removeAttribute('download');
    }
  }

  function openRun(id) {
    if (!validId(id)) {
      leaveRun();
      R.id = null;
      R.src = null;
      R.imp = null;
      resetRunView();
      $('run-name').textContent = 'Run not found';
      return;
    }
    if (R.src === id && R.active) return;
    leaveRun();
    R.src = id;
    R.id = id;
    R.imp = null;
    R.active = true;
    R.token++;
    R.meta = null;
    R.viz = null;
    R.vizLoading = false;
    resetRunView();
    poll(R.token);
  }

  function leaveRun() {
    R.active = false;
    R.token++;
    clearTimeout(R.pollTimer);
    pauseAnim();
  }

  function resetRunView() {
    pauseAnim();
    A = null;
    setImportedMode(false);
    $('run-id').textContent = R.id || '';
    $('run-name').textContent = 'Loading…';
    $('run-badges').replaceChildren();
    $('run-stepper').replaceChildren();
    $('run-status').textContent = '';
    $('run-kpis').replaceChildren();
    $('run-msgs').replaceChildren();
    $('ai-pre').replaceChildren();
    $('ai-post').replaceChildren();
    $('anim-empty').hidden = false;
    $('anim-empty').textContent = 'Waiting for simulation output…';
    $('anim-grid').hidden = true;
    $('anim-slider').max = '0';
    $('anim-slider').value = '0';
    $('anim-time').textContent = 't = — ns';
    $('anim-play').textContent = 'Play';
    setDownload(R.id);
    if (hasPlotly()) {
      ['plot-rho', 'plot-rt', 'plot-pulse', 'plot-rhor'].forEach((p) => { const el = $(p); if (el) Plotly.purge(el); });
    }
  }

  async function poll(token) {
    let again = true;
    try {
      const meta = await api('/api/run/' + encodeURIComponent(R.id));
      if (token !== R.token) return;
      R.meta = meta || {};
      if (R.meta.imported) {
        R.imp = R.meta;
        renderImported(R.meta);
        again = false;
        setupReplayButton(R.meta);  // re-simulation is opt-in (costs a MULTI-IFE run + AI calls)
      } else {
        renderRunMeta(R.meta);
        const st = R.meta.status;
        if (!R.viz && !R.vizLoading &&
          ['parsing output', 'AI analysis', 'done', 'failed'].includes(st)) loadViz(token, 0);
        if (st === 'done' || st === 'failed') again = false;
      }
    } catch (e) {
      if (token !== R.token) return;
      if (e.status === 404) {
        $('run-name').textContent = 'Run not found';
        $('run-status').textContent = 'No run with id ' + R.id + '.';
        $('anim-empty').textContent = 'No data.';
        again = false;
      } else {
        $('run-status').textContent = 'Connection problem (' + e.message + ') — retrying…';
      }
    }
    if (again && token === R.token) R.pollTimer = setTimeout(() => poll(token), 2000);
  }

  async function loadViz(token, attempt) {
    if (token !== R.token) return;
    R.vizLoading = true;
    try {
      const v = await api('/api/run/' + encodeURIComponent(R.id) + '/viz');
      if (token !== R.token) return;
      R.vizLoading = false;
      if (!v || !Array.isArray(v.frames) || !v.frames.length) {
        $('anim-empty').textContent = 'Simulation output contains no frames.';
        return;
      }
      R.viz = v;
      setupAnim();
    } catch (e) {
      if (token !== R.token) return;
      R.vizLoading = false;
      const final = R.meta && (R.meta.status === 'done' || R.meta.status === 'failed');
      if (final) {
        if (attempt < 5) {
          R.vizLoading = true;
          setTimeout(() => loadViz(token, attempt + 1), 2000);
        } else {
          $('anim-empty').textContent = e.status === 404
            ? 'No simulation output for this run.' : 'Could not load simulation output: ' + e.message;
        }
      }
    }
  }

  function replayLine() {
    const imp = R.imp || {};
    const s = imp.result && imp.result.score_g_cm2 != null ? imp.result.score_g_cm2 : imp.score;
    return 'Re-simulated in the cockpit from imported run ' + String(imp.id || R.src || '') +
      ' (original ρR ' + fmt(s, 3) + ' g/cm²)';
  }

  function setupReplayButton(meta) {
    const btn = $('imp-replay');
    const hint = $('imp-replay-hint');
    if (!btn) return;
    const d = meta.design || {};
    const complete = Array.isArray(d.layers) && d.layers.length && Array.isArray(d.pulse) && d.pulse.length >= 2 &&
      num(d.r_dt_um) != null;
    const existing = validId(meta.replay_id);
    btn.hidden = false;
    btn.disabled = !complete;
    btn.textContent = existing ? 'Show cockpit re-simulation' : 'Re-simulate in cockpit';
    if (hint) {
      hint.textContent = !complete ? 'No complete design stored for this run, so it cannot be re-simulated.'
        : existing ? 'This run was already re-simulated; opens the saved result.'
          : 'Runs MULTI-IFE on this design with Claude + GPT validation, for the implosion animation.';
    }
  }

  async function startReplay(token, imp) {
    const btn = $('imp-replay');
    if (btn) { btn.disabled = true; btn.hidden = true; }
    const hint = $('imp-replay-hint');
    if (hint) hint.textContent = '';
    const note = $('imp-note');
    if (note) note.textContent = 'Starting a cockpit re-simulation of this imported run…';
    try {
      const r = await api('/api/replay/' + encodeURIComponent(String(imp.id || R.src)), { body: {} });
      if (token !== R.token) return;
      if (!r || !validId(r.id)) throw new Error('server returned no run id');
      R.id = r.id;
      R.viz = null;
      R.vizLoading = false;
      setDownload(r.id);
      setImportedMode(false, true);
      if (note) note.textContent = replayLine();
      poll(token);
    } catch (e) {
      if (token !== R.token) return;
      const errs = e.data && Array.isArray(e.data.errors) ? e.data.errors : [];
      if (note) {
        note.textContent = 'Could not re-simulate this run in the cockpit: ' + e.message +
          (errs.length ? ' — ' + errs.join('; ') : '');
      }
      if (btn) { btn.hidden = false; btn.disabled = false; btn.textContent = 'Try again'; }
    }
  }

  function renderRunMeta(meta) {
    if (meta && meta.imported) { renderImported(meta); return; }
    const st = meta.status || 'queued';
    const design = meta.design || {};
    const wl = Number(design.wavelength_nm || (meta.form && meta.form.wavelength_nm)) || null;
    const zoningMode = (meta.zoning && meta.zoning.mode) || (meta.form && meta.form.zoning && meta.form.zoning.mode) || null;

    $('run-id').textContent = (meta.id || R.id) + ' · ' + fmtDate(meta.created);
    $('run-name').textContent = meta.name || meta.id || R.id;

    const badges = $('run-badges');
    badges.replaceChildren();
    const layers = normLayers((meta.form && meta.form.layers) || (meta.design && meta.design.layers)) || [];
    if (layers.length) badges.appendChild(stackStrip(layers, 44));
    if (wl) badges.appendChild(wlChip(wl));
    badges.appendChild(zoningBadge(zoningMode));
    if (st === 'done') badges.appendChild(h('span', { class: 'badge ' + (meta.ok ? 'ok' : 'bad') }, meta.ok ? 'OK' : 'invalid'));
    else if (st === 'failed') badges.appendChild(h('span', { class: 'badge bad' }, 'failed'));
    else badges.appendChild(h('span', { class: 'badge running' }, st));

    renderStepper(meta);
    let stText = 'Status: ' + st;
    if (st !== 'done' && st !== 'failed' && meta.created) {
      stText += ' · ' + Math.max(0, Math.round(Date.now() / 1000 - Number(meta.created))) + ' s since submission';
    }
    $('run-status').textContent = stText;

    renderKpis(meta, wl);
    renderRunMsgs(meta);
    renderAiPre(meta);
    renderAiPost(meta);
  }

  // ------------------------------------------------------------------ imported runs
  function setImportedMode(on, keepPanel) {
    const show = (id, vis) => {
      const el = $(id);
      if (!el) return;
      el.hidden = !vis;
      el.style.display = vis ? '' : 'none';
    };
    show('run-stepper', !on);
    show('run-status', !on);
    show('run-anim', !on);
    show('run-ai', !on);
    show('run-download', !on);
    show('run-imported', on || !!keepPanel);
    if (!on) { const rb = $('imp-replay'); if (rb) rb.hidden = true; const rh = $('imp-replay-hint'); if (rh) rh.textContent = ''; }
    const lb = $('run-load');
    if (lb) { lb.disabled = false; lb.removeAttribute('title'); }
    if (!on && !keepPanel && hasPlotly()) {
      const el = $('imp-pulse');
      if (el && el.data) Plotly.purge(el);
    }
  }

  function kpiEl(label, value, unit, sub, cls) {
    return h('div', { class: 'kpi' + (cls ? ' ' + cls : '') },
      h('div', { class: 'kpi-val' }, value, unit ? h('small', null, ' ' + unit) : null),
      h('div', { class: 'kpi-label' }, label),
      sub ? h('div', { class: 'kpi-sub' }, sub) : null);
  }

  function layerMat(l) { return String(Array.isArray(l) ? l[0] : ((l && l.material) || '')); }
  function layerTh(l) { return num(Array.isArray(l) ? l[1] : (l && l.thickness_um)); }

  function checkVal(v) {
    if (typeof v === 'boolean') return v ? '✓' : '✗';
    if (Array.isArray(v)) return v.map((x) => (isNum(x) ? fmt(x, 3) : String(x))).join(' – ');
    if (isNum(v)) return String(Math.round(v * 1000) / 1000);
    if (v && typeof v === 'object') return JSON.stringify(v);
    return String(v == null ? '—' : v);
  }

  function renderImported(meta) {
    setImportedMode(true);
    const d = meta.design || {};
    const wl = Number(d.wavelength_nm) || null;
    const res = meta.result || {};
    const pulse = (Array.isArray(d.pulse) ? d.pulse : [])
      .filter((p) => Array.isArray(p) && isNum(p[0]) && isNum(p[1]));
    const layers = Array.isArray(d.layers) ? d.layers : [];

    $('run-id').textContent = String(meta.id || R.id) + ' · ' + fmtDate(meta.created);
    $('run-name').textContent = String(meta.name || meta.id || R.id);
    const badges = $('run-badges');
    badges.replaceChildren();
    if (wl) badges.appendChild(h('span', { class: 'badge wl' }, wl + ' nm'));
    badges.appendChild(sourceBadge(meta));
    badges.appendChild(zoningBadge(meta.zoning && meta.zoning.mode));
    badges.appendChild(h('span', { class: 'badge ' + (meta.ok ? 'ok' : 'bad') },
      meta.ok ? 'OK' : String(meta.run_status && meta.run_status !== 'done' ? meta.run_status : 'invalid')));
    if (meta.source === 'submission') badges.appendChild(h('span', { class: 'badge submission' }, 'SUBMISSION'));

    const mats = layers.map(layerMat).filter(Boolean);
    const allowed = materials();
    const carbonFree = mats.every((m) => allowed.includes(m));
    const lb = $('run-load');
    if (!mats.length || pulse.length < 2 || num(d.r_dt_um) == null) {
      lb.disabled = true;
      lb.title = 'no complete design stored for this run';
    } else if (!carbonFree) {
      lb.disabled = true;
      lb.title = 'carbon designs need the optimiser backend';
    } else {
      lb.disabled = false;
      lb.removeAttribute('title');
    }

    const budget = wl ? budgetMJ(wl) : null;
    const box = $('run-kpis');
    box.replaceChildren();
    box.appendChild(kpiEl('ρR score', fmt(res.score_g_cm2, 3), 'g/cm²',
      meta.source === 'submission' ? 'scoring fidelity' : 'coarse-grid estimate', 'main'));
    if (res.t_peak_ns != null) box.appendChild(kpiEl('t_peak', fmt(res.t_peak_ns, 2), 'ns'));
    if (res.r_peak_um != null) box.appendChild(kpiEl('R at peak', fmt(res.r_peak_um, 1), 'µm'));
    const laser = num(res.laser_MJ_reported);
    if (laser != null) {
      box.appendChild(kpiEl('laser energy (reported)', fmt(laser, 5), 'MJ',
        budget != null ? 'budget ' + budget.toFixed(1) + ' MJ' : null,
        budget != null && laser > budget ? 'bad' : ''));
    } else {
      const ek = num(meta.energy_kj);
      box.appendChild(kpiEl('pulse energy', fmt(ek != null ? ek / 1000 : null, 4), 'MJ',
        (budget != null ? 'budget ' + budget.toFixed(1) + ' MJ · ' : '') + 'from P(t) table'));
    }
    box.appendChild(kpiEl('peak power', fmt(meta.peak_tw, 1), 'TW', 'limit ' + fmt(pmaxTW(), 0) + ' TW'));
    const il = num(meta.ilambda2);
    box.appendChild(kpiEl('Iλ²', fmtExp(il, 2), 'W·µm²/cm²', 'on initial outer radius',
      il != null && il > 1e15 ? 'warn' : ''));
    box.appendChild(kpiEl('R_DT', fmt(d.r_dt_um, 1), 'µm'));
    box.appendChild(kpiEl('R0', fmt(meta.r0_um, 1), 'µm'));
    if (res.absorbed_frac != null) box.appendChild(kpiEl('absorbed fraction', fmt(res.absorbed_frac, 3), ''));

    const msgs = $('run-msgs');
    msgs.replaceChildren();
    for (const e of (Array.isArray(res.errors) ? res.errors : [])) msgs.appendChild(h('div', { class: 'msg err' }, String(e)));
    if (meta.source !== 'submission') {
      msgs.appendChild(h('div', { class: 'msg info' }, 'ρR of optimiser campaign runs is a coarse-grid estimate.'));
    }

    let note = 'Imported optimiser run - no r-t profile stored; press “Re-simulate in cockpit” for the animation.';
    if (mats.length && !carbonFree) note += ' This design uses materials the cockpit cannot run (carbon designs need the optimiser backend).';
    $('imp-note').textContent = note;
    renderImpDesign(d, meta);
    renderImpInfo(meta, pulse);
    plotImpPulse(pulse);
  }

  function renderImpDesign(d, meta) {
    const tbl = $('imp-design');
    if (!tbl) return;
    const head = h('thead', null, h('tr', null, h('th', null, 'Region'), h('th', null, 'Material'),
      h('th', null, 'Thickness µm'), h('th', null, 'Outer r µm')));
    const body = h('tbody');
    const rdt = num(d.r_dt_um);
    body.appendChild(h('tr', null, h('td', null, 'core'),
      h('td', null, h('span', { class: 'layer-swatch-sm', style: 'background:' + TEAL }), ' DT'),
      h('td', null, fmt(rdt, 1)), h('td', null, fmt(rdt, 1))));
    let r = rdt;
    (Array.isArray(d.layers) ? d.layers : []).forEach((l, i) => {
      const m = layerMat(l);
      const th = layerTh(l);
      r = r != null && th != null ? r + th : null;
      body.appendChild(h('tr', null, h('td', null, 'layer ' + (i + 1)),
        h('td', null, h('span', { class: 'layer-swatch-sm', style: 'background:' + matColor(m) }), ' ' + (m || '—')),
        h('td', null, fmt(th, 2)), h('td', null, fmt(r, 1))));
    });
    if (!meta.has_design && !(d.layers && d.layers.length)) {
      body.appendChild(h('tr', null, h('td', { colspan: '4', class: 'muted' }, 'No design stored for this run.')));
    }
    tbl.replaceChildren(head, body);
  }

  function renderImpInfo(meta, pulse) {
    const tbl = $('imp-info');
    if (!tbl) return;
    const x = Array.isArray(meta.x) ? meta.x : null;
    const rows = [
      ['Source', meta.source],
      ['Campaign', meta.campaign],
      ['File', meta.file],
      ['Recipe', meta.recipe],
      ['Tag', meta.tag],
      ['Generation', meta.gen],
      ['Run #', meta.n],
      ['Host', meta.host],
      ['Optimiser status', meta.run_status],
      ['Parent best ρR', isNum(meta.parent_best) ? fmt(meta.parent_best, 3) + ' g/cm²' : null],
      ['Search vector x', x ? x.length + ' dims: ' + x.map((v) => (isNum(v) ? fmt(v, 3) : String(v))).join(', ') : null],
      ['Zoning', meta.zoning && meta.zoning.mode],
      ['Pulse points', pulse.length]
    ];
    if (meta.checks && typeof meta.checks === 'object') {
      for (const [k, v] of Object.entries(meta.checks)) rows.push(['check: ' + k, checkVal(v)]);
    }
    const body = h('tbody');
    for (const [k, v] of rows) {
      if (v == null || v === '') continue;
      body.appendChild(h('tr', null, h('td', { class: 'k' }, k), h('td', { class: 'v' }, String(v))));
    }
    tbl.replaceChildren(body);
  }

  function plotImpPulse(pulse) {
    const el = $('imp-pulse');
    if (!el) return;
    if (!hasPlotly()) {
      el.textContent = 'Plotly not available.';
      return;
    }
    if (!pulse.length) {
      Plotly.purge(el);
      el.replaceChildren(h('p', { class: 'muted' }, 'No pulse stored for this run.'));
      return;
    }
    const pmax = pmaxTW();
    Plotly.react(el, [{
      x: pulse.map((p) => p[0]), y: pulse.map((p) => p[1]), type: 'scatter', mode: 'lines',
      line: { color: ORANGE, width: 2 }, fill: 'tozeroy', fillcolor: 'rgba(255,77,26,0.18)',
      hovertemplate: '%{x:.2f} ns<br>%{y:.1f} TW<extra></extra>'
    }], darkLayout({
      height: 300,
      title: plotTitle('Laser power P(t)'),
      xaxis: { title: axTitle('t [ns]'), rangemode: 'tozero' },
      yaxis: { title: axTitle('P [TW]'), rangemode: 'tozero' },
      shapes: pmax ? [hline(pmax, STEEL, 'dot')] : []
    }), PCFG);
  }

  function renderStepper(meta) {
    const ol = $('run-stepper');
    ol.replaceChildren();
    const st = meta.status;
    let idx;
    let failed = false;
    if (st === 'failed') {
      failed = true;
      idx = meta.ai_analysis ? 3 : (meta.result ? 2 : (meta.ai_validation ? 1 : 0));
    } else {
      idx = STEP_MAP[st] != null ? STEP_MAP[st] : -1;
    }
    STEPS.forEach((s, i) => {
      let cls = 'step';
      if (st === 'done' || i < idx) cls += ' done';
      else if (i === idx) cls += failed ? ' failed' : ' active';
      let label = s;
      if (i === 0 && !meta.ai_validation && (idx > 0 || st === 'done')) label += ' (skipped)';
      if (i === 1 && st === 'waiting for CPU slot') label = 'MULTI-IFE (waiting for CPU)';
      if (i === idx && failed) label += ' — failed';
      ol.appendChild(h('li', { class: cls }, h('span', { class: 'step-dot' }), h('span', { class: 'step-label' }, label)));
    });
  }

  function renderKpis(meta, wl) {
    const res = meta.result || {};
    const budget = wl ? budgetMJ(wl) : null;
    const box = $('run-kpis');
    box.replaceChildren();
    const kpi = (label, value, unit, sub, cls) => h('div', { class: 'kpi' + (cls ? ' ' + cls : '') },
      h('div', { class: 'kpi-val' }, value, unit ? h('small', null, ' ' + unit) : null),
      h('div', { class: 'kpi-label' }, label),
      sub ? h('div', { class: 'kpi-sub' }, sub) : null);
    const laser = num(res.laser_MJ_reported);
    box.appendChild(h('div', { class: 'kpi main' },
      h('div', { class: 'kpi-label' }, 'ρR score'),
      rhorHero('run:' + (R.id || ''), num(res.score_g_cm2), false)));
    box.appendChild(kpi('t_peak', fmt(res.t_peak_ns, 2), 'ns'));
    box.appendChild(kpi('R at peak', fmt(res.r_peak_um, 1), 'µm'));
    box.appendChild(kpi('mass fraction', fmt(res.mass_frac, 3), ''));
    box.appendChild(kpi('ρ_max', fmt(res.rho_max_g_cc, 1), 'g/cc'));
    box.appendChild(kpi('implosion velocity', fmt(res.v_imp_kms, 1), 'km/s'));
    box.appendChild(kpi('laser energy (reported)', fmt(laser, 5), 'MJ',
      budget != null ? 'budget ' + budget.toFixed(1) + ' MJ' : null,
      laser != null && budget != null && laser > budget ? 'bad' : ''));
    box.appendChild(kpi('runtime', fmt(res.runtime_s, 1), 's', res.n_cells ? res.n_cells + ' cells' : null));
  }

  function renderRunMsgs(meta) {
    const box = $('run-msgs');
    box.replaceChildren();
    if (R.imp) box.appendChild(h('div', { class: 'msg info' }, replayLine()));
    const res = meta.result || {};
    for (const e of (Array.isArray(res.errors) ? res.errors : [])) box.appendChild(h('div', { class: 'msg err' }, String(e)));
    if (meta.result && res.normal_end === false) box.appendChild(h('div', { class: 'msg warn' }, 'MULTI-IFE did not report a normal end.'));
    for (const w of (Array.isArray(meta.warnings) ? meta.warnings : [])) box.appendChild(h('div', { class: 'msg warn' }, String(w)));
    if (meta.design && meta.design.note) box.appendChild(h('div', { class: 'msg info' }, String(meta.design.note)));
  }

  function verdictClass(v) {
    const s = String(v || '').toLowerCase();
    if (/(fail|reject|invalid|bad|no-go|nogo|error)/.test(s)) return 'bad';
    if (/(ok|pass|valid|approve|good|accept|go)/.test(s)) return 'ok';
    return 'warn';
  }

  function aiSub(label, content) {
    return h('div', { class: 'ai-block' },
      h('div', { class: 'ai-model' }, h('span', { class: 'ai-model-name' }, label)),
      content);
  }
  function listOf(items) {
    const arr = Array.isArray(items) ? items : [];
    if (!arr.length) return null;
    return h('ul', { class: 'notes' }, arr.map((x) => h('li', null, typeof x === 'string' ? x : JSON.stringify(x))));
  }

  function renderAiPre(meta) {
    const box = $('ai-pre');
    box.replaceChildren();
    const v = meta.ai_validation;
    if (!v) {
      const waiting = meta.status === 'queued' || meta.status === 'AI validation';
      box.appendChild(h('p', { class: 'muted' }, waiting ? 'Waiting for the models…' : 'No pre-run validation for this run.'));
      return;
    }
    for (const [key, def] of [['claude', 'Claude Opus 5.5'], ['gpt', 'GPT-5.5']]) {
      const r = v[key];
      const label = (r && r.model) || def;
      if (!r) { box.appendChild(aiSub(label, h('p', { class: 'ai-error' }, 'No response.'))); continue; }
      if (r.error) { box.appendChild(aiSub(label, h('p', { class: 'ai-error' }, 'Error: ' + r.error))); continue; }
      box.appendChild(aiSub(label, h('div', null,
        h('span', { class: 'verdict ' + verdictClass(r.verdict) }, r.verdict != null ? String(r.verdict) : 'no verdict'),
        listOf(r.notes))));
    }
  }

  function renderAiPost(meta) {
    const box = $('ai-post');
    box.replaceChildren();
    const v = meta.ai_analysis;
    if (!v) {
      let txt = 'Available after the run.';
      if (meta.status === 'AI analysis') txt = 'The models are analysing the run…';
      else if (meta.status === 'done' || meta.status === 'failed') txt = 'No post-run analysis for this run.';
      box.appendChild(h('p', { class: 'muted' }, txt));
      return;
    }
    const c = v.claude;
    const cLabel = ((c && c.model) || 'Claude Opus 5.5') + ' · verification';
    if (!c) box.appendChild(aiSub(cLabel, h('p', { class: 'ai-error' }, 'No response.')));
    else if (c.error) box.appendChild(aiSub(cLabel, h('p', { class: 'ai-error' }, 'Error: ' + c.error)));
    else {
      box.appendChild(aiSub(cLabel, h('div', null,
        h('span', { class: 'verdict ' + (c.valid ? 'valid' : 'invalid') }, c.valid ? 'valid' : 'not valid'),
        listOf(c.checks),
        c.summary ? h('p', { class: 'ai-summary' }, String(c.summary)) : null)));
    }
    const g = v.gpt;
    const gLabel = ((g && g.model) || 'GPT-5.5') + ' · analysis';
    if (!g) box.appendChild(aiSub(gLabel, h('p', { class: 'ai-error' }, 'No response.')));
    else if (g.error) box.appendChild(aiSub(gLabel, h('p', { class: 'ai-error' }, 'Error: ' + g.error)));
    else {
      const md = h('div', { class: 'md' });
      setMd(md, g.text || '');
      box.appendChild(aiSub(gLabel, md));
    }
  }

  function formFromMeta(meta) {
    if (meta.form && typeof meta.form === 'object') return JSON.parse(JSON.stringify(meta.form));
    const d = meta.design || {};
    return {
      name: meta.name || '',
      hypothesis: meta.hypothesis || '',
      wavelength_nm: d.wavelength_nm,
      r_dt_um: d.r_dt_um,
      layers: d.layers,
      pulse: { mode: 'table', table: Array.isArray(d.pulse) ? d.pulse : [], scale_to_budget: false },
      zoning: (!meta.imported && meta.zoning) || { mode: 'coarse' }
    };
  }

  // ------------------------------------------------------------------ animation
  const CMAP_STOPS = [
    [0.0, [0, 0, 4]], [0.15, [40, 11, 84]], [0.3, [101, 21, 110]], [0.45, [159, 42, 99]],
    [0.6, [212, 72, 66]], [0.75, [245, 125, 21]], [0.88, [250, 193, 39]], [1.0, [252, 255, 164]]
  ];
  const LUT = (() => {
    const out = [];
    for (let i = 0; i < 256; i++) {
      const t = i / 255;
      let k = 0;
      while (k < CMAP_STOPS.length - 2 && t > CMAP_STOPS[k + 1][0]) k++;
      const [t0, c0] = CMAP_STOPS[k];
      const [t1, c1] = CMAP_STOPS[k + 1];
      const f = clamp((t - t0) / (t1 - t0), 0, 1);
      const c = c0.map((v, j) => Math.round(v + (c1[j] - v) * f));
      out.push('rgb(' + c[0] + ',' + c[1] + ',' + c[2] + ')');
    }
    return out;
  })();

  function colorFor(rho) {
    if (!(rho > 0)) return LUT[0];
    const t = (Math.log10(rho) - A.lmin) / (A.lmax - A.lmin || 1);
    return LUT[Math.round(clamp(t, 0, 1) * 255)];
  }

  function interpPulse(t) {
    const p = A.pulse;
    if (!p.length || t < p[0][0] || t > p[p.length - 1][0]) return 0;
    for (let i = 1; i < p.length; i++) {
      if (t <= p[i][0]) {
        const [t0, p0] = p[i - 1];
        const [t1, p1] = p[i];
        return t1 > t0 ? p0 + (p1 - p0) * (t - t0) / (t1 - t0) : p1;
      }
    }
    return 0;
  }

  function nearestHistory(t) {
    const hst = A.history;
    if (!hst.length) return null;
    let lo = 0;
    let hi = hst.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (hst[mid][0] < t) lo = mid; else hi = mid;
    }
    return Math.abs(hst[lo][0] - t) <= Math.abs(hst[hi][0] - t) ? hst[lo] : hst[hi];
  }

  // Time of the rho-R peak (stagnation): the reported t_peak, else the maximum of the history.
  function peakTime() {
    if (!A) return null;
    let tPeak = R.meta && R.meta.result ? num(R.meta.result.t_peak_ns) : null;
    if (tPeak == null && A.history.length) {
      let best = -Infinity;
      for (const row of A.history) if (isNum(row[1]) && row[1] > best) { best = row[1]; tPeak = row[0]; }
    }
    return tPeak;
  }

  function peakIndex() {
    if (!A) return 0;
    const tPeak = peakTime();
    if (tPeak == null) return 0;
    let bi = 0;
    let bd = Infinity;
    A.frames.forEach((f, i) => { const d = Math.abs(f.t - tPeak); if (d < bd) { bd = d; bi = i; } });
    return bi;
  }

  function profileOf(f, K) {
    const xd = []; const yd = []; const xa = []; const ya = [];
    const n = Math.min(f.rho.length, f.r.length - 1);
    for (let j = 0; j < n; j++) {
      const x = (f.r[j] + f.r[j + 1]) / 2;
      const y = f.rho[j] > 0 ? f.rho[j] : null;
      if (j < K) { xd.push(x); yd.push(y); } else { xa.push(x); ya.push(y); }
    }
    return { xd, yd, xa, ya };
  }

  function radialTop() {
    if (!A) return 1;
    return A.full ? A.rMaxAll * 1.02 : A.rView;
  }

  function ensureFullToggle() {
    if ($('anim-full')) return;
    const z = $('anim-zoom');
    if (!z || !z.parentNode) return;
    const host = z.closest('label') || z;
    const inp = h('input', { type: 'checkbox', id: 'anim-full' });
    const lab = h('label', {
      class: host.tagName === 'LABEL' && host.className ? host.className : null,
      title: 'Show the full radial extent (including the expanding corona) in ρ(r) and the r–t diagram'
    }, inp, ' full extent');
    host.parentNode.insertBefore(lab, host.nextSibling);
  }

  function setupAnim() {
    const v = R.viz;
    const frames = v.frames.filter((f) => f && Array.isArray(f.r) && Array.isArray(f.rho) && f.r.length >= 2);
    if (!frames.length) { $('anim-empty').textContent = 'Simulation output contains no usable frames.'; return; }
    const NB = frames[0].r.length;
    const K = clamp(Math.round(Number(v.n_dt_bounds) || 0), 0, NB - 1);
    let rhoMin = Infinity;
    let rhoMax = 0;
    let rMaxAll = 0;
    for (const f of frames) {
      for (const x of f.rho) if (x > 0) { if (x < rhoMin) rhoMin = x; if (x > rhoMax) rhoMax = x; }
      const last = f.r[f.r.length - 1];
      if (isNum(last) && last > rMaxAll) rMaxAll = last;
    }
    let lmax = rhoMax > 0 ? Math.log10(rhoMax) : 3;
    let lmin = rhoMin < Infinity ? Math.max(Math.log10(rhoMin), lmax - 6) : lmax - 6;
    if (lmax - lmin < 0.5) lmin = lmax - 0.5;
    const r0K = frames[0].r[K] || frames[0].r[NB - 1] || 1;
    const r0Outer = isNum(frames[0].r[NB - 1]) && frames[0].r[NB - 1] > 0 ? frames[0].r[NB - 1] : r0K;
    const pulse = (R.meta && R.meta.design && Array.isArray(R.meta.design.pulse) ? R.meta.design.pulse : [])
      .filter((p) => Array.isArray(p) && isNum(p[0]) && isNum(p[1]));
    let pulseMax = 0;
    for (const p of pulse) pulseMax = Math.max(pulseMax, p[1]);
    const history = (Array.isArray(v.history) ? v.history : []).filter((row) => Array.isArray(row) && isNum(row[0]));

    const fullEl = $('anim-full');
    A = {
      frames, K, NB, i: 0, playing: false, raf: 0, startTime: null, startIdx: 0,
      lmin, lmax, rFixed: r0K * 1.15, rMaxAll: rMaxAll || r0K, rView: 1.5 * r0Outer,
      full: !!(fullEl && fullEl.checked),
      tMax: frames[frames.length - 1].t || 1,
      pulse, pulseMax, history
    };
    A.tPeak = peakTime();
    A.prof = frames.map((f) => profileOf(f, K));
    A.rs = frames.map((f) => {
      const hs = nearestHistory(f.t);
      return hs && isNum(hs[2]) ? hs[2] : null;
    });

    $('anim-empty').hidden = true;
    $('anim-grid').hidden = false;
    const slider = $('anim-slider');
    slider.max = String(frames.length - 1);
    slider.value = '0';
    $('cbar-min').textContent = fmtExp(Math.pow(10, lmin), 0);
    $('cbar-max').textContent = fmtExp(Math.pow(10, lmax), 0);
    drawColorbar();
    resizeCanvas();
    initPlots();
    setFrame(0);
  }

  function drawColorbar() {
    const c = $('anim-cbar');
    const ctx = c.getContext('2d');
    for (let i = 0; i < c.width; i++) {
      ctx.fillStyle = LUT[Math.round(i / (c.width - 1) * 255)];
      ctx.fillRect(i, 0, 1, c.height);
    }
  }

  function resizeCanvas() {
    const box = $('canvas-box');
    const c = $('anim-canvas');
    const w = Math.floor(box.clientWidth);
    if (!w) return;
    const dpr = window.devicePixelRatio || 1;
    c.style.width = w + 'px';
    c.style.height = w + 'px';
    c.width = Math.round(w * dpr);
    c.height = Math.round(w * dpr);
  }

  function drawCanvas() {
    if (!A) return;
    const c = $('anim-canvas');
    const ctx = c.getContext('2d');
    const W = c.width;
    const H = c.height;
    if (!W || !H) return;
    const dpr = window.devicePixelRatio || 1;
    const f = A.frames[A.i];
    const r = f.r;
    const rho = f.rho;
    const K = A.K;
    const cx = W / 2;
    const cy = H / 2;
    const Rpx = Math.min(W, H) / 2 * 0.94;
    const zoom = $('anim-zoom').checked;
    let viewR = A.rFixed;
    if (zoom) viewR = Math.max((r[K] || A.rFixed) * 1.3, 1);
    const s = Rpx / viewR;
    const diagPx = Math.hypot(W / 2, H / 2);
    const diagR = diagPx / s;

    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, W, H);
    const n = Math.min(rho.length, r.length - 1);
    for (let j = n - 1; j >= 0; j--) {
      if (!(r[j] <= diagR)) continue;
      const rad = Math.min(r[j + 1] * s, diagPx + 2);
      if (!(rad > 0)) continue;
      ctx.beginPath();
      ctx.arc(cx, cy, rad, 0, Math.PI * 2);
      ctx.fillStyle = colorFor(rho[j]);
      ctx.fill();
    }
    if (K > 0 && r[K] > 0) {
      ctx.save();
      ctx.setLineDash([5 * dpr, 4 * dpr]);
      ctx.strokeStyle = 'rgba(255,255,255,0.9)';
      ctx.lineWidth = 1.5 * dpr;
      ctx.beginPath();
      ctx.arc(cx, cy, r[K] * s, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
    const P = interpPulse(f.t);
    const alpha = A.pulseMax > 0 ? clamp(P / A.pulseMax, 0, 1) : 0;
    if (alpha > 0.003) {
      const outer = Math.min(W, H) / 2;
      const end = clamp((r[K] || 0) * s + 0.1 * Rpx, 0.15 * Rpx, 0.85 * Rpx);
      const nr = 12;
      ctx.save();
      ctx.strokeStyle = 'rgba(255,77,26,' + (0.15 + 0.85 * alpha).toFixed(3) + ')';
      ctx.fillStyle = ctx.strokeStyle;
      ctx.lineWidth = (1 + 2 * alpha) * dpr;
      for (let k = 0; k < nr; k++) {
        const a = (k + 0.5) * 2 * Math.PI / nr;
        const ux = Math.cos(a);
        const uy = Math.sin(a);
        const x0 = cx + ux * outer * 0.99;
        const y0 = cy + uy * outer * 0.99;
        const x1 = cx + ux * end;
        const y1 = cy + uy * end;
        ctx.beginPath();
        ctx.moveTo(x0, y0);
        ctx.lineTo(x1, y1);
        ctx.stroke();
        const hl = 8 * dpr;
        const px = -uy;
        const py = ux;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x1 + ux * hl + px * hl * 0.5, y1 + uy * hl + py * hl * 0.5);
        ctx.lineTo(x1 + ux * hl - px * hl * 0.5, y1 + uy * hl - py * hl * 0.5);
        ctx.closePath();
        ctx.fill();
      }
      ctx.restore();
    }
    // Stagnation: a short flash and an expanding ring from the frame where rho-R peaks.
    const dtp = A.tPeak != null ? f.t - A.tPeak : -1;
    if (dtp >= 0 && dtp < STAGNATION_WINDOW_NS) {
      const k = dtp / STAGNATION_WINDOW_NS;
      const rs0 = isNum(A.rs[A.i]) ? A.rs[A.i] : (r[K] || 0);
      ctx.save();
      if (!REDUCED) {
        ctx.fillStyle = 'rgba(255,255,255,' + (0.3 * (1 - k)).toFixed(3) + ')';
        ctx.fillRect(0, 0, W, H);
        ctx.strokeStyle = 'rgba(255,255,255,' + (0.9 * (1 - k)).toFixed(3) + ')';
        ctx.lineWidth = (1 + 3 * (1 - k)) * dpr;
        ctx.beginPath();
        ctx.arc(cx, cy, rs0 * s + k * 0.5 * Rpx, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.font = (12 * dpr) + 'px ' + FONT;
      ctx.fillStyle = 'rgba(255,220,190,0.95)';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.fillText('stagnation · ρR peak', cx, 10 * dpr);
      ctx.restore();
    }
    ctx.save();
    ctx.font = (12 * dpr) + 'px ' + FONT;
    ctx.fillStyle = 'rgba(255,255,255,0.9)';
    ctx.textBaseline = 'top';
    ctx.fillText('t = ' + fmt(f.t, 3) + ' ns', 10 * dpr, 10 * dpr);
    ctx.fillStyle = 'rgba(255,140,100,0.95)';
    ctx.fillText('P = ' + fmt(P, 1) + ' TW', 10 * dpr, 28 * dpr);
    ctx.fillStyle = 'rgba(183,190,204,0.9)';
    ctx.textBaseline = 'bottom';
    ctx.fillText('field of view ±' + fmt(viewR, 0) + ' µm' + (zoom ? ' (auto-zoom)' : ''),
      10 * dpr, H - 10 * dpr);
    ctx.restore();
  }

  function rhoTraces(pf) {
    return [
      { x: pf.xd, y: pf.yd, type: 'scatter', mode: 'lines', line: { color: TEAL, width: 2 }, name: 'DT',
        hovertemplate: 'r %{x:.1f} µm<br>ρ %{y:.3g} g/cc<extra>DT</extra>' },
      { x: pf.xa, y: pf.ya, type: 'scatter', mode: 'lines', line: { color: ORANGE, width: 2 }, name: 'ablator',
        hovertemplate: 'r %{x:.1f} µm<br>ρ %{y:.3g} g/cc<extra>ablator</extra>' }
    ];
  }
  function rhoLayout(rs) {
    const ok = isNum(rs);
    const x = ok ? rs : 0;
    return darkLayout({
      title: plotTitle('ρ(r) — current frame'),
      xaxis: { title: axTitle('r [µm]'), range: [0, radialTop()], autorange: false },
      yaxis: { title: axTitle('ρ [g/cc]'), type: 'log', range: [A.lmin - 0.1, A.lmax + 0.25], autorange: false },
      shapes: [Object.assign(vline(x, '#fff', 'dash', 1), { visible: ok })],
      annotations: [{ x: x, xref: 'x', y: 1, yref: 'paper', yanchor: 'bottom', text: 'R_score',
        showarrow: false, font: { size: 10, color: '#fff' }, visible: ok }]
    });
  }

  function initPlots() {
    if (!hasPlotly()) return;
    const frames = A.frames;
    const NB = A.NB;
    const K = A.K;
    const groups = { dt: { x: [], y: [] }, abl: { x: [], y: [] }, ifc: { x: [], y: [] } };
    for (let b = 0; b < NB; b++) {
      const g = b < K ? groups.dt : (b > K ? groups.abl : groups.ifc);
      for (const f of frames) { g.x.push(f.t); g.y.push(isNum(f.r[b]) ? f.r[b] : null); }
      g.x.push(null); g.y.push(null);
    }
    const t0 = frames[0].t;
    Plotly.newPlot('plot-rt', [
      { x: groups.abl.x, y: groups.abl.y, type: 'scatter', mode: 'lines', line: { color: 'rgba(255,77,26,0.55)', width: 0.7 }, hoverinfo: 'skip' },
      { x: groups.dt.x, y: groups.dt.y, type: 'scatter', mode: 'lines', line: { color: 'rgba(46,143,168,0.8)', width: 0.7 }, hoverinfo: 'skip' },
      { x: groups.ifc.x, y: groups.ifc.y, type: 'scatter', mode: 'lines', line: { color: '#fff', width: 2.2 },
        hovertemplate: 't %{x:.2f} ns<br>R_DT %{y:.1f} µm<extra></extra>' }
    ], darkLayout({
      title: plotTitle('r–t diagram (teal DT · orange ablator · white interface)'),
      xaxis: { title: axTitle('t [ns]'), range: [0, A.tMax], autorange: false },
      yaxis: { title: axTitle('r [µm]'), range: [0, radialTop()], autorange: false },
      shapes: [vline(t0, '#fff', 'solid', 1)]
    }), PCFG);

    const tEndPulse = A.pulse.length ? A.pulse[A.pulse.length - 1][0] : 0;
    Plotly.newPlot('plot-pulse', [{
      x: A.pulse.map((p) => p[0]), y: A.pulse.map((p) => p[1]), type: 'scatter', mode: 'lines',
      line: { color: ORANGE, width: 2 }, fill: 'tozeroy', fillcolor: 'rgba(255,77,26,0.18)',
      hovertemplate: '%{x:.2f} ns<br>%{y:.1f} TW<extra></extra>'
    }], darkLayout({
      title: plotTitle('Laser power P(t)'),
      xaxis: { title: axTitle('t [ns]'), range: [0, Math.max(A.tMax, tEndPulse)], autorange: false },
      yaxis: { title: axTitle('P [TW]'), rangemode: 'tozero' },
      shapes: [vline(t0, '#fff', 'solid', 1)]
    }), PCFG);

    const hx = A.history.map((r) => r[0]);
    const hy = A.history.map((r) => (isNum(r[1]) ? r[1] : null));
    let pk = -1;
    hy.forEach((y, i) => { if (y != null && (pk < 0 || y > hy[pk])) pk = i; });
    const traces = [{ x: hx, y: hy, type: 'scatter', mode: 'lines', line: { color: TEAL, width: 2 },
      hovertemplate: '%{x:.2f} ns<br>ρR %{y:.4f} g/cm²<extra></extra>' }];
    if (pk >= 0) {
      traces.push({ x: [hx[pk]], y: [hy[pk]], type: 'scatter', mode: 'markers+text',
        marker: { color: ORANGE, size: 10, symbol: 'diamond' },
        text: ['peak ' + fmt(hy[pk], 3)], textposition: 'top left', textfont: { color: ORANGE, size: 11 },
        hovertemplate: 'peak %{y:.4f} g/cm² at %{x:.3f} ns<extra></extra>' });
    }
    Plotly.newPlot('plot-rhor', traces, darkLayout({
      title: plotTitle('ρR_avg(t)'),
      xaxis: { title: axTitle('t [ns]'), range: [0, A.tMax], autorange: false },
      yaxis: { title: axTitle('ρR [g/cm²]'), rangemode: 'tozero' },
      shapes: [vline(t0, '#fff', 'solid', 1)]
    }), PCFG);

    Plotly.newPlot('plot-rho', rhoTraces(A.prof[0]), rhoLayout(A.rs[0]), PCFG);
  }

  function applyExtent() {
    if (!A || !hasPlotly()) return;
    const top = radialTop();
    const rhoEl = $('plot-rho');
    const rtEl = $('plot-rt');
    if (rhoEl && rhoEl.data) Plotly.relayout(rhoEl, { 'xaxis.range': [0, top], 'xaxis.autorange': false });
    if (rtEl && rtEl.data) Plotly.relayout(rtEl, { 'yaxis.range': [0, top], 'yaxis.autorange': false });
  }

  function updatePlots() {
    if (!hasPlotly() || !A) return;
    const i = A.i;
    const t = A.frames[i].t;
    const pf = A.prof[i];
    const rs = A.rs[i];
    const ok = isNum(rs);
    const rhoEl = $('plot-rho');
    if (rhoEl && rhoEl.data) {
      Plotly.restyle(rhoEl, { x: [pf.xd, pf.xa], y: [pf.yd, pf.ya] }, [0, 1]);
      const x = ok ? rs : 0;
      Plotly.relayout(rhoEl, {
        'shapes[0].x0': x, 'shapes[0].x1': x, 'shapes[0].visible': ok,
        'annotations[0].x': x, 'annotations[0].visible': ok
      });
    }
    const upd = { 'shapes[0].x0': t, 'shapes[0].x1': t };
    for (const id of ['plot-rt', 'plot-pulse', 'plot-rhor']) {
      const el = $(id);
      if (el && el.data) Plotly.relayout(el, upd);
    }
  }

  function setFrame(i) {
    if (!A) return;
    A.i = clamp(Math.round(i), 0, A.frames.length - 1);
    const f = A.frames[A.i];
    $('anim-slider').value = String(A.i);
    $('anim-time').textContent = 't = ' + fmt(f.t, 3) + ' ns';
    drawCanvas();
    updatePlots();
  }

  function tick(now) {
    if (!A || !A.playing) return;
    if (A.startTime == null) A.startTime = now;
    const elapsed = Math.max(0, now - A.startTime);
    const n = A.frames.length;
    const pos = A.startIdx + elapsed / 1000 * ANIM_FPS * animSpeed;
    const idx = Math.floor(pos) % n;
    if (idx !== A.i) setFrame(idx);
    A.raf = requestAnimationFrame(tick);
  }

  function rebaseClock() {
    if (!A) return;
    A.startIdx = A.i;
    A.startTime = null;
  }

  function playAnim() {
    if (!A) return;
    A.playing = true;
    rebaseClock();
    $('anim-play').textContent = 'Pause';
    cancelAnimationFrame(A.raf);
    A.raf = requestAnimationFrame(tick);
  }

  function pauseAnim() {
    if (!A) return;
    A.playing = false;
    cancelAnimationFrame(A.raf);
    $('anim-play').textContent = 'Play';
  }

  // ------------------------------------------------------------------ routing
  const VIEWS = ['design', 'leaderboard', 'run'];
  let currentView = null;

  function resizePlotsIn(ids) {
    if (!hasPlotly()) return;
    for (const id of ids) {
      const el = $(id);
      if (el && el.data) Plotly.Plots.resize(el);
    }
  }

  function route() {
    let hsh = location.hash.replace(/^#/, '');
    try { hsh = decodeURIComponent(hsh); } catch (e) { hsh = ''; }
    let view = 'design';
    let arg = null;
    if (hsh.startsWith('run/')) { view = 'run'; arg = hsh.slice(4); }
    else if (VIEWS.includes(hsh)) view = hsh;

    for (const v of VIEWS) {
      const el = $('view-' + v);
      if (el) el.hidden = v !== view;
    }
    const navKey = view === 'run' ? 'leaderboard' : view;
    document.querySelectorAll('.navpills a[data-nav]').forEach((a) => {
      a.classList.toggle('active', a.dataset.nav === navKey);
      if (a.dataset.nav === navKey) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });

    if (currentView === 'run' && view !== 'run') leaveRun();
    if (currentView === 'leaderboard' && view !== 'leaderboard') stopLb();
    const changed = currentView !== view;
    currentView = view;

    if (view === 'design') resizePlotsIn(['pv-pulse']);
    else if (view === 'leaderboard') startLb();
    else if (view === 'run') {
      openRun(arg);
      requestAnimationFrame(() => {
        resizeCanvas();
        drawCanvas();
        resizePlotsIn(['plot-rho', 'plot-rt', 'plot-pulse', 'plot-rhor', 'imp-pulse']);
      });
    }
    if (changed) window.scrollTo(0, 0);
  }

  // ------------------------------------------------------------------ wiring
  function wire() {
    $('f-wl').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-wl]');
      if (!b) return;
      setWl(Number(b.dataset.wl));
      schedulePreview();
    });
    $('pulse-tabs').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-mode]');
      if (!b) return;
      setPulseMode(b.dataset.mode);
      schedulePreview();
    });
    $('f-zoning').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-zoning]');
      if (!b) return;
      setZoning(b.dataset.zoning);
      schedulePreview();
    });
    const layers = $('layers');
    layers.addEventListener('input', (e) => {
      const t = e.target;
      const i = Number(t.dataset.i);
      if (!F.layers[i]) return;
      if (t.classList.contains('layer-th')) F.layers[i].thickness_um = num(t.value);
    });
    layers.addEventListener('change', (e) => {
      const t = e.target;
      const i = Number(t.dataset.i);
      if (!F.layers[i]) return;
      if (t.classList.contains('layer-mat')) {
        F.layers[i].material = t.value;
        const old = t.parentNode.querySelector('.el-tile');
        if (old) old.replaceWith(elementTile(t.value, 44));
      } else if (t.classList.contains('layer-th')) {
        F.layers[i].thickness_um = num(t.value);
      }
    });
    layers.addEventListener('click', (e) => {
      const b = e.target.closest('button[data-act]');
      if (!b || b.disabled) return;
      const i = Number(b.dataset.i);
      const L = F.layers;
      if (b.dataset.act === 'up' && i > 0) { const x = L[i]; L[i] = L[i - 1]; L[i - 1] = x; }
      else if (b.dataset.act === 'down' && i < L.length - 1) { const x = L[i]; L[i] = L[i + 1]; L[i + 1] = x; }
      else if (b.dataset.act === 'rm' && L.length > 1) L.splice(i, 1);
      renderLayers();
      schedulePreview();
    });
    $('add-layer').addEventListener('click', () => {
      const last = F.layers[F.layers.length - 1];
      F.layers.push({ material: last ? last.material : 'Be', thickness_um: 10 });
      renderLayers();
      schedulePreview();
    });
    const form = $('design-form');
    form.addEventListener('input', schedulePreview);
    form.addEventListener('change', schedulePreview);
    form.addEventListener('submit', (e) => e.preventDefault());
    $('run-btn').addEventListener('click', submitRun);
    $('ai-draft').addEventListener('click', aiDraft);

    $('lb-wl').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-wl]');
      if (!b) return;
      LB.wl = b.dataset.wl;
      $('lb-wl').querySelectorAll('button').forEach((x) => x.classList.toggle('active', x === b));
      onLbFilter();
    });
    for (const id of ['lb-scoring', 'lb-source', 'lb-material', 'lb-campaign', 'lb-grade', 'lb-sort', 'lb-limit', 'lb-valid', 'lb-working']) {
      const el = $(id);
      if (el) el.addEventListener('change', onLbFilter);
    }
    for (const id of ['lb-min', 'lb-q']) {
      const el = $(id);
      if (el) el.addEventListener('input', onLbFilter);
    }
    $('lb-body').addEventListener('click', openFromEvent);
    $('lb-body').addEventListener('keydown', (e) => { if (e.key === 'Enter') openFromEvent(e); });
    $('lb-best').addEventListener('click', openFromEvent);
    $('lb-best').addEventListener('keydown', (e) => { if (e.key === 'Enter') openFromEvent(e); });

    $('imp-replay').addEventListener('click', () => {
      if (R.imp && R.active) startReplay(R.token, R.imp);
    });
    $('run-load').addEventListener('click', () => {
      if (!R.meta) { toast('Run not loaded yet.', 'warn'); return; }
      setForm(formFromMeta(R.meta));
      location.hash = '#design';
      toast('Design loaded into the designer.', 'ok');
    });
    $('run-download').addEventListener('click', (e) => {
      if (!R.id) e.preventDefault();
    });
    $('anim-play').addEventListener('click', () => {
      if (!A) return;
      if (A.playing) pauseAnim(); else playAnim();
    });
    $('anim-speed').addEventListener('change', (e) => {
      const v = Number(e.target.value);
      animSpeed = v > 0 ? v : 1;
      if (A && A.playing) rebaseClock();
    });
    $('anim-slider').addEventListener('input', (e) => {
      if (!A) return;
      pauseAnim();
      setFrame(Number(e.target.value));
    });
    $('anim-peak').addEventListener('click', () => {
      if (!A) return;
      pauseAnim();
      setFrame(peakIndex());
    });
    $('anim-zoom').addEventListener('change', drawCanvas);
    const fullEl = $('anim-full');
    if (fullEl) {
      fullEl.addEventListener('change', () => {
        if (!A) return;
        A.full = fullEl.checked;
        applyExtent();
      });
    }

    let rsTimer = null;
    window.addEventListener('resize', () => {
      clearTimeout(rsTimer);
      rsTimer = setTimeout(() => {
        if (currentView === 'run' && A) {
          resizeCanvas();
          drawCanvas();
          resizePlotsIn(['plot-rho', 'plot-rt', 'plot-pulse', 'plot-rhor']);
        }
        if (currentView === 'run') resizePlotsIn(['imp-pulse']);
      }, 120);
    });
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && currentView === 'leaderboard') refreshLb();
    });
    window.addEventListener('hashchange', route);
  }

  function init() {
    decorateWavelengths();
    buildFields($('fields-kidder'), PULSE_FIELDS.kidder, 'p-kidder-');
    buildFields($('fields-foot_ramp'), PULSE_FIELDS.foot_ramp, 'p-foot_ramp-');
    buildFields($('fields-zoning'), ZONING_FIELDS, 'z-');
    $('f-table').value = DEFAULT_TABLE;
    $('f-scale').checked = true;
    ensureFullToggle();
    wire();
    setForm(loadStoredForm() || DEFAULT_FORM);
    if (!hasPlotly()) toast('Plotly could not be loaded — charts are disabled.', 'warn');
    loadParams();
    route();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
