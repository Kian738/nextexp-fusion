'use strict';
/* Optimiser cockpit: wires the MULTI-IFE cockpit to the nextexp optimiser API.
   This file adds the routing hook, the API base and connection status, and the results views:
   results and leaderboard with the pinned submission and trust badges, the implosion r–t strata view,
   and the efficiency frontier.
   The agent view (#opt-agent-root) is rendered by optimiser_agent.js through window.OPT. */
(function () {

  // ------------------------------------------------------------------ constants
  const ORANGE = '#FF4D1A';
  const VIOLET = '#7B6CF6';
  const TEAL = '#2E8FA8';
  const ICE = '#E5EBED';
  const STEEL = '#B7BECC';
  const AMBER = '#F2B134';
  const GREEN = '#3DBA6F';
  const RED = '#E5484D';
  const FONT = 'Aptos, "Helvetica Neue", Helvetica, Arial, sans-serif';
  const WLS = [351, 527, 1053];
  const BUDGET = { 351: 1.0, 527: 1.5, 1053: 2.0 };
  const P_MAX_TW = 330;
  const REF_1MJ = { 351: 0.93, 527: 0.77, 1053: 0.53 };
  const WL_COLOR = { 351: VIOLET, 527: GREEN, 1053: ORANGE };
  const DEFAULT_API = 'http://localhost:8001';
  const START_CMD = 'python -c "from nextexp import api; api.main(8001)"';
  const ID_RE = /^[A-Za-z0-9_.\-]+$/;
  const PCFG = { displayModeBar: false, responsive: true };
  const SECTION = { results: 'view-results', agent: 'view-agent' };
  const ROOTS = { results: 'opt-results-root', agent: 'opt-agent-root' };

  // ------------------------------------------------------------------ helpers
  const $ = (id) => document.getElementById(id);

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
  }

  function appendKids(e, kids) {
    for (const k of kids) {
      if (k == null || k === false) continue;
      if (Array.isArray(k)) appendKids(e, k);
      else if (k instanceof Node) e.appendChild(k);
      else e.appendChild(document.createTextNode(String(k)));
    }
  }

  function h(tag, attrs) {
    const e = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v == null || v === false) continue;
        if (k === 'class') e.className = v;
        else if (k === 'text') e.textContent = String(v);
        else if (k.slice(0, 2) === 'on' && typeof v === 'function') e.addEventListener(k.slice(2).toLowerCase(), v);
        else e.setAttribute(k, v === true ? '' : String(v));
      }
    }
    appendKids(e, Array.prototype.slice.call(arguments, 2));
    return e;
  }

  function isNum(v) { return typeof v === 'number' && Number.isFinite(v); }
  function toNum(v) {
    if (v == null || v === '' || typeof v === 'boolean') return null;
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  }
  function fmt(v, d) {
    const n = toNum(v);
    return n == null ? '—' : n.toFixed(d);
  }
  function fmtG(v) {
    const n = toNum(v);
    if (n == null) return '—';
    const a = Math.abs(n);
    if (a >= 100) return n.toFixed(0);
    if (a >= 1) return n.toFixed(2);
    if (a === 0) return '0';
    return n.toPrecision(2);
  }
  function fmtPct(v, d) {
    const n = toNum(v);
    return n == null ? '—' : (n * 100).toFixed(d == null ? 0 : d) + ' %';
  }
  function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }
  function hasPlotly() { return typeof window.Plotly !== 'undefined'; }

  function matColor(m) {
    if (m === 'DT') return TEAL;
    if (m === 'Be') return ICE;
    if (m === 'Al') return VIOLET;
    if (m === 'C') return AMBER;
    if (m === 'W') return '#8C8C8C';
    return STEEL;
  }

  function hexRgb(hex) {
    const s = String(hex).replace('#', '');
    const f = s.length === 3 ? s.split('').map((c) => c + c).join('') : s;
    const n = parseInt(f, 16);
    if (!Number.isFinite(n)) return [183, 190, 204];
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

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

  function parseLenient(text) {
    try { return JSON.parse(text); } catch (e) {
      return JSON.parse(text.replace(/-?\bInfinity\b|\bNaN\b/g, 'null'));
    }
  }

  function swatch(color) {
    return h('span', {
      class: 'opt-swatch',
      style: 'display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:middle;background:' + color
    });
  }

  function layersNode(layers) {
    const arr = Array.isArray(layers) ? layers : [];
    if (!arr.length) return h('span', { class: 'opt-layers muted' }, '—');
    const parts = [];
    arr.forEach((L, i) => {
      const m = L && L.material ? String(L.material) : '?';
      if (i) parts.push(h('span', { class: 'opt-layer-sep muted' }, ' → '));
      parts.push(h('span', { class: 'opt-layer-chip' }, swatch(matColor(m)), m + ' ' + fmt(L && L.thickness_um, 1)));
    });
    parts.push(h('span', { class: 'muted' }, ' µm'));
    return h('span', { class: 'opt-layers', title: 'ablator layers, inner → outer' }, parts);
  }

  function hostBadge(host) {
    const k = String(host || '').toLowerCase();
    const label = k === 'vps' ? 'VPS' : (k === 'pc' ? 'PC' : (host ? String(host) : '—'));
    return h('span', { class: 'badge opt-host opt-host-' + (k || 'na') }, label);
  }

  // ------------------------------------------------------------------ plot styling
  function axis(a) {
    return Object.assign({
      gridcolor: '#222', zerolinecolor: '#333', linecolor: '#444',
      tickfont: { size: 10, color: STEEL }, automargin: true
    }, a || {});
  }
  function axTitle(t) { return { text: t, font: { size: 11, color: STEEL } }; }
  function plotTitle(t) {
    return { text: t, font: { size: 12, color: STEEL }, x: 0.01, xanchor: 'left', y: 0.97 };
  }
  function darkLayout(o) {
    o = o || {};
    const L = {
      paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
      font: { color: '#fff', family: FONT, size: 11 },
      margin: { l: 56, r: 16, t: 34, b: 42 }, showlegend: false, hovermode: 'closest'
    };
    for (const k of Object.keys(o)) if (k !== 'xaxis' && k !== 'yaxis') L[k] = o[k];
    L.xaxis = axis(o.xaxis);
    L.yaxis = axis(o.yaxis);
    return L;
  }
  function vline(x, color, dash, width) {
    return { type: 'line', xref: 'x', yref: 'paper', x0: x, x1: x, y0: 0, y1: 1,
      line: { color: color, width: width || 1, dash: dash || 'solid' } };
  }

  // ------------------------------------------------------------------ API base + status
  function normBase(s) {
    let v = String(s == null ? '' : s).trim().replace(/\/+$/, '');
    if (!v) return DEFAULT_API;
    if (!/^https?:\/\//i.test(v)) v = 'http://' + v;
    return v;
  }
  function readStoredApi() {
    try { return localStorage.getItem('nextexpApi'); } catch (e) { return null; }
  }

  let API = normBase(readStoredApi() || DEFAULT_API);
  let STATUS = 'checking';
  let MULTI_OK = null;
  const statusCbs = [];
  const viewCbs = [];
  const BANNERS = [];

  async function api(path, opts) {
    opts = opts || {};
    const p = String(path || '');
    const url = /^https?:\/\//i.test(p) ? p : API + (p.charAt(0) === '/' ? p : '/' + p);
    const init = { method: opts.method || (opts.body !== undefined ? 'POST' : 'GET'), headers: {} };
    if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    const ctrl = new AbortController();
    init.signal = ctrl.signal;
    let timedOut = false;
    let timer = null;
    let onAbort = null;
    if (opts.timeout) timer = setTimeout(() => { timedOut = true; ctrl.abort(); }, opts.timeout);
    if (opts.signal) {
      if (opts.signal.aborted) ctrl.abort();
      else { onAbort = () => ctrl.abort(); opts.signal.addEventListener('abort', onAbort); }
    }
    let res;
    let text;
    try {
      res = await fetch(url, init);
      text = await res.text();
    } catch (e) {
      const aborted = !timedOut && e && e.name === 'AbortError';
      const err = new Error(timedOut ? 'request timed out' : (aborted ? 'request aborted' : 'optimiser backend unreachable'));
      err.timeout = timedOut;
      err.aborted = aborted;
      err.offline = !timedOut && !aborted;
      if (err.offline) setStatus('offline');
      throw err;
    } finally {
      clearTimeout(timer);
      if (onAbort && opts.signal) opts.signal.removeEventListener('abort', onAbort);
    }
    setStatus('online');
    let data = null;
    let parseErr = null;
    if (text) {
      try { data = parseLenient(text); } catch (e) { parseErr = e; }
    }
    if (!res.ok) {
      const err = new Error((data && data.error) || ('HTTP ' + res.status));
      err.status = res.status;
      err.data = data;
      throw err;
    }
    if (parseErr) throw new Error('Invalid JSON from optimiser API');
    return data;
  }

  function setStatus(s) {
    if (s === STATUS) { updateConnUI(); return; }
    const prev = STATUS;
    STATUS = s;
    updateConnUI();
    for (const cb of statusCbs.slice()) {
      try { cb(s, prev); } catch (e) { /* listener error must not break status updates */ }
    }
    window.dispatchEvent(new CustomEvent('opt:status', { detail: { status: s, prev: prev } }));
  }

  async function checkHealth() {
    try {
      const r = await api('/api/health', { timeout: 15000 });
      MULTI_OK = r && typeof r.multi === 'boolean' ? r.multi : null;
      updateConnUI();
    } catch (e) {
      if (e.timeout && STATUS !== 'online') setStatus('slow');
    }
  }

  function setApi(v) {
    const nb = normBase(v);
    API = nb;
    try { localStorage.setItem('nextexpApi', nb); } catch (e) { /* storage unavailable */ }
    const inp = document.querySelector('.opt-conn-input');
    if (inp) inp.value = nb;
    MULTI_OK = null;
    setStatus('checking');
    BANNERS.forEach((b) => { const s = b.querySelector('.opt-offline-base'); if (s) s.textContent = nb; });
    checkHealth();
    window.dispatchEvent(new CustomEvent('opt:api', { detail: { API: nb } }));
    if (CUR === 'results') {
      loadResults();
      loadEff(true);
      if (IMP.id) loadImplosion(IMP.id, true);
    }
  }

  function buildConn() {
    if (document.querySelector('.opt-conn')) return;
    const bar = document.querySelector('header.topbar');
    if (!bar) return;
    const dot = h('span', { class: 'opt-dot', 'aria-hidden': 'true',
      style: 'display:inline-block;width:9px;height:9px;border-radius:50%;background:#888;flex:none' });
    const inp = h('input', { class: 'opt-conn-input', type: 'text', spellcheck: 'false', autocomplete: 'off',
      'aria-label': 'Optimiser API base URL', style: 'width:170px' });
    inp.value = API;
    const btn = h('button', { class: 'opt-conn-btn', type: 'button' }, 'Set');
    const status = h('span', { class: 'opt-conn-status', 'aria-live': 'polite' }, 'checking');
    const wrap = h('div', { class: 'opt-conn', title: 'Optimiser API (nextexp)',
      style: 'display:flex;align-items:center;gap:6px' }, dot, h('span', { class: 'opt-conn-label' }, 'API'), inp, btn, status);
    btn.addEventListener('click', () => setApi(inp.value));
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); setApi(inp.value); } });
    bar.appendChild(wrap);
  }

  function updateConnUI() {
    const colors = { online: GREEN, offline: RED, slow: AMBER, checking: '#888' };
    const labels = {
      online: MULTI_OK === false ? 'online · MULTI unavailable' : 'online',
      offline: 'offline', slow: 'slow', checking: 'checking…'
    };
    const dot = document.querySelector('.opt-dot');
    if (dot) {
      dot.style.background = colors[STATUS] || '#888';
      dot.className = 'opt-dot opt-dot--' + STATUS;
    }
    const st = document.querySelector('.opt-conn-status');
    if (st) st.textContent = labels[STATUS] || STATUS;
    const wrap = document.querySelector('.opt-conn');
    if (wrap) wrap.title = 'Optimiser API ' + API + ' — ' + (labels[STATUS] || STATUS);
    BANNERS.forEach((b) => { b.hidden = STATUS !== 'offline'; });
  }

  function buildBanners() {
    for (const rid of Object.values(ROOTS)) {
      const root = $(rid);
      if (!root || !root.parentNode) continue;
      const prev = root.previousElementSibling;
      if (prev && prev.classList.contains('opt-offline')) continue;
      const b = h('div', { class: 'opt-offline msg err', role: 'alert', hidden: true },
        h('b', null, 'Optimiser backend offline'),
        ' - start: ',
        h('code', { class: 'opt-offline-cmd' }, START_CMD),
        h('span', { class: 'opt-offline-meta muted' }, ' (API base ', h('span', { class: 'opt-offline-base' }, API), ') '),
        h('button', { type: 'button', class: 'btn ghost small opt-offline-retry', onclick: () => { setStatus('checking'); checkHealth(); } }, 'Retry'));
      root.parentNode.insertBefore(b, root);
      BANNERS.push(b);
    }
    updateConnUI();
  }

  // ------------------------------------------------------------------ routing hook
  let CUR = null;
  let CUR_SUB = null;

  function parseHash() {
    let hs = location.hash.replace(/^#/, '');
    try { hs = decodeURIComponent(hs); } catch (e) { hs = ''; }
    if (hs === 'results' || hs.indexOf('results/') === 0) return { view: 'results', sub: hs.slice(8) || '' };
    if (hs === 'efficiency') return { view: 'results', sub: 'efficiency' };
    if (hs === 'agent' || hs.indexOf('agent/') === 0) return { view: 'agent', sub: hs.slice(6) || '' };
    return null;
  }

  function setNav(view) {
    document.querySelectorAll('.navpills a').forEach((a) => {
      const key = a.dataset.nav || (a.getAttribute('href') || '').replace(/^#/, '');
      const on = key === view;
      a.classList.toggle('active', on);
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
  }

  function route() {
    const r = parseHash();
    if (!r) {
      for (const id of Object.values(SECTION)) { const s = $(id); if (s) s.hidden = true; }
      if (CUR) leaveView(CUR);
      CUR = null;
      CUR_SUB = null;
      return;
    }
    const target = SECTION[r.view];
    document.querySelectorAll('section.view').forEach((s) => { s.hidden = s.id !== target; });
    setNav(r.view);
    const entering = CUR !== r.view;
    if (entering && CUR) leaveView(CUR);
    CUR = r.view;
    const subChanged = entering || r.sub !== CUR_SUB;
    CUR_SUB = r.sub;
    if (entering) {
      window.scrollTo(0, 0);
      enterView(r.view);
    }
    if (subChanged) {
      handleSub(r);
      for (const cb of viewCbs.slice()) {
        try { cb(r.view, r.sub); } catch (e) { /* listener error */ }
      }
      window.dispatchEvent(new CustomEvent('opt:view', { detail: { view: r.view, sub: r.sub } }));
    }
  }

  function enterView(view) {
    if (view === 'results') {
      buildResults();
      loadResults();
      loadEff(false);
      clearInterval(LB.timer);
      LB.timer = setInterval(() => {
        if (!document.hidden && CUR === 'results') loadResults();
      }, 30000);
      requestAnimationFrame(resizeResultPlots);
    }
  }

  function leaveView(view) {
    if (view === 'results') {
      clearInterval(LB.timer);
      LB.timer = null;
    }
  }

  function handleSub(r) {
    if (r.view !== 'results') return;
    if (r.sub.indexOf('run/') === 0) {
      const id = r.sub.slice(4);
      loadImplosion(id, false);
      requestAnimationFrame(() => { const el = $('opt-implosion'); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' }); });
    } else if (r.sub === 'efficiency') {
      requestAnimationFrame(() => { const el = $('opt-efficiency'); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' }); });
    }
  }

  function openRunHash(id) {
    const v = String(id || '').trim();
    if (!v || !ID_RE.test(v)) { toast('Invalid run id: ' + v, 'warn'); return; }
    const target = '#results/run/' + encodeURIComponent(v);
    if (location.hash === target) {
      loadImplosion(v, false);
      const el = $('opt-implosion');
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else {
      location.hash = target;
    }
  }

  function resizeResultPlots() {
    if (!hasPlotly()) return;
    for (const id of ['opt-strata', 'opt-rhor', 'opt-eff-plot', 'opt-subpulse-351', 'opt-subpulse-527', 'opt-subpulse-1053']) {
      const el = $(id);
      if (el && el.data) { try { Plotly.Plots.resize(el); } catch (e) { /* not plotted yet */ } }
    }
  }

  // ------------------------------------------------------------------ results skeleton
  let RES_BUILT = false;
  const LB = { data: null, subs: null, wl: 351, timer: null, err: null, subErr: null, loading: false };

  function fact(title, text) {
    return h('div', { class: 'card opt-fact' }, h('div', { class: 'opt-fact-title' }, h('b', null, title)), h('div', { class: 'opt-fact-text' }, text));
  }

  function buildResults() {
    const root = $('opt-results-root');
    if (!root || RES_BUILT) return;
    RES_BUILT = true;

    const refresh = h('button', { type: 'button', class: 'btn ghost small opt-refresh' }, 'Refresh');
    refresh.addEventListener('click', () => { loadResults(); loadEff(true); });

    const pills = h('div', { id: 'opt-lb-wl', class: 'pillgroup opt-wl-pills', role: 'group', 'aria-label': 'Wavelength' },
      WLS.map((wl) => h('button', { type: 'button', 'data-wl': String(wl), class: wl === LB.wl ? 'active' : null }, wl + ' nm')));
    pills.addEventListener('click', (e) => {
      const b = e.target.closest('button[data-wl]');
      if (!b) return;
      LB.wl = Number(b.dataset.wl);
      renderLb();
    });

    const table = h('table', { class: 'lb opt-lb' },
      h('thead', null, h('tr', null,
        h('th', null, '#'), h('th', null, 'ρR ', h('em', null, 'g/cm²')), h('th', null, 'Δ vs #1'),
        h('th', null, 'R_DT ', h('em', null, 'µm')), h('th', null, 'Ablator ', h('em', null, 'inner → outer')),
        h('th', null, 't_peak ', h('em', null, 'ns')), h('th', null, 'Host'), h('th', null, 'Campaign'), h('th', null, 'Run'))),
      h('tbody', { id: 'opt-lb-body' }));
    const body = table.querySelector('tbody');
    body.addEventListener('click', (e) => {
      const tr = e.target.closest('tr[data-id]');
      if (tr) openRunHash(tr.dataset.id);
    });
    body.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter') return;
      const tr = e.target.closest('tr[data-id]');
      if (tr) openRunHash(tr.dataset.id);
    });

    const subs = h('div', { id: 'opt-subs', class: 'best-cards opt-subs' });
    subs.addEventListener('click', (e) => {
      const b = e.target.closest('button[data-run]');
      if (b) openRunHash(b.dataset.run);
    });

    root.replaceChildren(
      h('div', { class: 'section-head opt-head' },
        h('div', null,
          h('div', { class: 'eyebrow' }, 'Optimiser · CMA-ES + random campaigns on PC and VPS'),
          h('h2', { class: 'big-title' }, 'Results'),
          h('p', { class: 'lede muted' }, 'Best distinct designs per wavelength from every MULTI run, with the final submission pinned on top. Every number here comes from MULTI. The AI plans, explains and flags, but it never scores.')),
        h('div', { class: 'filters' }, refresh)),
      h('div', { class: 'opt-facts' },
        fact('Winning ablator', 'Al (thin, inner) + C (outer) wins at every wavelength, not Be. Be cannot be combined with Al or C because their opacity groups differ.'),
        fact('Who scores', 'MULTI scores every design. The LLM never scores; it plans, explains and flags.'),
        fact('Pickets', 'A short pre-pulse (picket) helps at 527 and 1053 nm but hurts at 351 nm.')),
      h('div', { class: 'opt-block' },
        h('h3', { class: 'card-title' }, 'Final submission ', h('span', { class: 'muted' }, '· re-run at scoring fidelity')),
        subs),
      h('div', { class: 'opt-block' },
        h('div', { class: 'opt-lb-head', style: 'display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap' },
          h('h3', { class: 'card-title' }, 'Leaderboard ', h('span', { class: 'muted' }, '· coarse fidelity, top 20 distinct designs')),
          pills),
        h('div', { class: 'table-wrap' }, table),
        h('p', { id: 'opt-lb-msg', class: 'muted opt-lb-msg' }, 'Loading leaderboard…')),
      buildImplosionShell(),
      h('div', { id: 'opt-efficiency', class: 'opt-block opt-eff' },
        h('div', { class: 'eyebrow' }, 'Wavelength × energy study'),
        h('h3', { class: 'big-title opt-sub-title' }, 'Efficiency frontier'),
        h('div', { id: 'opt-eff-body' }, h('p', { class: 'muted' }, 'Loading…')))
    );
    renderSubs();
    renderLb();
    renderImpAll();
  }

  // ------------------------------------------------------------------ results data
  async function loadResults() {
    if (LB.loading) return;
    LB.loading = true;
    const settled = await Promise.allSettled([
      api('/api/leaderboard?n=20', { timeout: 30000 }),
      api('/api/submission', { timeout: 30000 })
    ]);
    LB.loading = false;
    const lb = settled[0];
    const subs = settled[1];
    if (lb.status === 'fulfilled') { LB.data = lb.value && typeof lb.value === 'object' ? lb.value : {}; LB.err = null; }
    else LB.err = lb.reason;
    if (subs.status === 'fulfilled') { LB.subs = Array.isArray(subs.value) ? subs.value : []; LB.subErr = null; }
    else LB.subErr = subs.reason;
    renderSubs();
    renderLb();
    if (!IMP.id && CUR === 'results') {
      const top = lbRows(LB.wl)[0] || lbRows(351)[0];
      if (top && top.id && ID_RE.test(String(top.id))) loadImplosion(String(top.id), false);
    }
  }

  function lbRows(wl) {
    const d = LB.data || {};
    const r = d[wl] != null ? d[wl] : d[String(wl)];
    return Array.isArray(r) ? r.filter((x) => x && typeof x === 'object') : [];
  }

  function subFor(wl) {
    const arr = Array.isArray(LB.subs) ? LB.subs : [];
    return arr.find((s) => s && typeof s === 'object' &&
      Number(s.wavelength_nm != null ? s.wavelength_nm : (s.design && s.design.wavelength_nm)) === wl) || null;
  }

  function hasPicket(pulse) {
    if (!pulse || !Array.isArray(pulse.t_ns) || !Array.isArray(pulse.P_TW)) return false;
    const t = pulse.t_ns.map(Number);
    const p = pulse.P_TW.map(Number);
    for (let i = 1; i < p.length - 1; i++) {
      if (!(t[i] <= 4)) break;
      if (p[i] > 0 && p[i] > p[i - 1] && p[i] > 1.3 * p[i + 1]) return true;
    }
    return false;
  }

  function trustList(s, wl) {
    const c = (s && s.checks && typeof s.checks === 'object') ? s.checks : {};
    const budget = BUDGET[wl];
    const rho = toNum(s.rhoR_gcm2);
    const out = [];
    const tri = (v) => (v === true ? true : (v === false ? false : null));

    out.push({ label: 'Re-run at scoring fidelity', ok: tri(c.valid),
      detail: c.valid === true ? 'rules valid' : (c.valid === false ? 'invalid' : 'unknown'),
      title: 'checks.valid: the design passes the rules and was re-run with the jury zoning' });

    const e = toNum(s.laser_MJ_reported);
    out.push({ label: 'Energy ≤ budget', ok: tri(c.energy_ok),
      detail: fmt(e, 4) + ' / ' + (budget != null ? budget.toFixed(1) : '?') + ' MJ',
      title: 'checks.energy_ok: the laser energy MULTI reports is within the wavelength budget' });

    const pk = toNum(c.peak_TW);
    out.push({ label: 'Peak ≤ ' + P_MAX_TW + ' TW', ok: pk == null ? null : pk <= P_MAX_TW + 1e-6,
      detail: fmt(pk, 1) + ' TW', title: 'checks.peak_TW: peak laser power' });

    out.push({ label: 'Reached 100 ns', ok: tri(c.reached_100ns),
      detail: 't_last ' + fmt(s.t_last_ns, 1) + ' ns',
      title: 'checks.reached_100ns: the simulation ran to the end time without crashing' });

    const rob = Array.isArray(c.robustness_R_pm1pct) ? c.robustness_R_pm1pct.map(toNum).filter((v) => v != null) : [];
    let robOk = null;
    let robDetail = 'not checked';
    if (rob.length && rho != null && rho > 0) {
      const worst = Math.min.apply(null, rob);
      const rel = worst / rho - 1;
      robOk = worst / rho >= 0.97;
      robDetail = 'worst ' + (rel >= 0 ? '+' : '') + (rel * 100).toFixed(2) + ' %';
    }
    out.push({ label: '±1% radius robust', ok: robOk, detail: robDetail,
      title: 'checks.robustness_R_pm1pct: ρR with the DT radius at −1 % / +1 %: ' +
        (rob.length ? rob.map((v) => v.toFixed(4)).join(' / ') + ' g/cm²' : 'n/a') + ' (pass: ≥ 97 % of nominal)' });
    return out;
  }

  function trustBadges(s, wl) {
    const items = trustList(s, wl);
    const nOk = items.filter((x) => x.ok === true).length;
    return h('div', { class: 'opt-trust' },
      h('div', { class: 'opt-trust-sum muted' }, nOk + ' / ' + items.length + ' checks passed'),
      h('div', { class: 'badges opt-trust-list', style: 'display:flex;flex-wrap:wrap;gap:4px' },
        items.map((it) => h('span', {
          class: 'badge opt-trust-item ' + (it.ok === true ? 'ok' : (it.ok === false ? 'bad' : 'muted')),
          title: it.title
        }, (it.ok === true ? '✓ ' : (it.ok === false ? '✗ ' : '? ')) + it.label,
        h('small', { class: 'opt-trust-detail' }, ' · ' + it.detail)))));
  }

  function renderSubs() {
    const box = $('opt-subs');
    if (!box) return;
    box.replaceChildren();
    const plots = [];
    for (const wl of WLS) {
      const s = subFor(wl);
      const top = lbRows(wl)[0];
      if (!s) {
        box.appendChild(h('div', { class: 'best-card empty opt-sub-card' },
          h('div', { class: 'bc-wl' }, wl + ' nm · ' + BUDGET[wl].toFixed(1) + ' MJ'),
          h('div', { class: 'bc-score' }, '—'),
          h('div', { class: 'bc-name' }, LB.subErr ? 'Submission unavailable: ' + LB.subErr.message : (LB.subs ? 'No submission file' : 'Loading…')),
          top ? h('div', { class: 'bc-sub' }, 'Best coarse run ' + fmt(top.rhoR_gcm2, 3) + ' g/cm²') : null,
          top ? h('button', { type: 'button', class: 'btn ghost small opt-sub-open', 'data-run': String(top.id) }, 'Implosion · best coarse run') : null));
        continue;
      }
      const d = (s.design && typeof s.design === 'object') ? s.design : {};
      const pid = 'opt-subpulse-' + wl;
      const picket = hasPicket(d.pulse);
      const tags = h('div', { class: 'badges opt-sub-tags', style: 'display:flex;flex-wrap:wrap;gap:4px' },
        h('span', { class: 'badge wl' }, wl + ' nm'),
        picket ? h('span', { class: 'badge opt-picket', title: 'Early local maximum in the pulse (pre-pulse)' }, 'picket') : null,
        top && isNum(top.rhoR_gcm2) ? h('span', { class: 'badge muted', title: 'Best coarse-fidelity run at this wavelength' },
          'coarse best ' + fmt(top.rhoR_gcm2, 3)) : null);
      box.appendChild(h('div', { class: 'best-card opt-sub-card' },
        h('div', { class: 'bc-wl' }, wl + ' nm · ' + BUDGET[wl].toFixed(1) + ' MJ · ', h('b', null, 'FINAL')),
        h('div', { class: 'bc-score' }, fmt(s.rhoR_gcm2, 3), h('small', null, ' g/cm²')),
        h('div', { class: 'bc-name' }, 'R_DT ' + fmt(d.dt_radius_um, 0) + ' µm · ', layersNode(d.layers)),
        h('div', { class: 'bc-sub' }, 't_peak ' + fmt(s.t_peak_ns, 2) + ' ns · R_peak ' + fmt(s.R_peak_um, 0) +
          ' µm · absorbed ' + fmtPct(s.absorbed_frac, 0)),
        tags,
        trustBadges(s, wl),
        h('div', { id: pid, class: 'opt-sub-pulse', style: 'height:90px;width:100%' }),
        top ? h('button', { type: 'button', class: 'btn ghost small opt-sub-open', 'data-run': String(top.id),
          title: 'The submission was re-run at scoring fidelity; profiles are available for the coarse campaign runs' },
        'Implosion · best coarse run (' + fmt(top.rhoR_gcm2, 3) + ')') : null));
      if (d.pulse && Array.isArray(d.pulse.t_ns) && Array.isArray(d.pulse.P_TW)) plots.push([pid, d.pulse]);
    }
    if (!hasPlotly()) return;
    for (const [pid, pulse] of plots) {
      const el = $(pid);
      if (!el) continue;
      const n = Math.min(pulse.t_ns.length, pulse.P_TW.length);
      Plotly.newPlot(el, [{
        x: pulse.t_ns.slice(0, n).map(Number), y: pulse.P_TW.slice(0, n).map(Number), type: 'scatter', mode: 'lines',
        line: { color: ORANGE, width: 1.6 }, fill: 'tozeroy', fillcolor: 'rgba(255,77,26,0.18)',
        hovertemplate: '%{x:.2f} ns<br>%{y:.0f} TW<extra></extra>'
      }], darkLayout({
        height: 90, margin: { l: 30, r: 6, t: 6, b: 20 },
        xaxis: { rangemode: 'tozero', tickfont: { size: 9, color: STEEL } },
        yaxis: { rangemode: 'tozero', range: [0, P_MAX_TW * 1.08], tickfont: { size: 9, color: STEEL } },
        shapes: [{ type: 'line', xref: 'paper', yref: 'y', x0: 0, x1: 1, y0: P_MAX_TW, y1: P_MAX_TW,
          line: { color: STEEL, width: 1, dash: 'dot' } }]
      }), PCFG);
    }
  }

  function pinnedRow(wl) {
    const s = subFor(wl);
    if (!s) return null;
    const d = (s.design && typeof s.design === 'object') ? s.design : {};
    const items = trustList(s, wl);
    const nOk = items.filter((x) => x.ok === true).length;
    return h('tr', { class: 'valid top opt-pinned', title: 'Final submission (scoring fidelity)' },
      h('td', { class: 'rank' }, '★'),
      h('td', { class: 'score' }, fmt(s.rhoR_gcm2, 3)),
      h('td', null, h('span', { class: 'badge ' + (nOk === items.length ? 'ok' : 'muted') }, nOk + '/' + items.length + ' checks')),
      h('td', null, fmt(d.dt_radius_um, 0)),
      h('td', null, layersNode(d.layers)),
      h('td', null, fmt(s.t_peak_ns, 2)),
      h('td', null, '—'),
      h('td', null, h('b', null, 'FINAL submission')),
      h('td', { class: 'muted' }, 'scoring fidelity'));
  }

  function renderLb() {
    const body = $('opt-lb-body');
    if (!body) return;
    const pills = $('opt-lb-wl');
    if (pills) pills.querySelectorAll('button[data-wl]').forEach((b) => b.classList.toggle('active', Number(b.dataset.wl) === LB.wl));
    body.replaceChildren();
    const msg = $('opt-lb-msg');
    if (!LB.data) {
      if (msg) msg.textContent = LB.err ? 'Could not load the leaderboard: ' + LB.err.message : 'Loading leaderboard…';
      return;
    }
    const pin = pinnedRow(LB.wl);
    if (pin) body.appendChild(pin);
    const rows = lbRows(LB.wl);
    const best = rows.length ? toNum(rows[0].rhoR_gcm2) : null;
    rows.forEach((r, i) => {
      const v = toNum(r.rhoR_gcm2);
      const delta = best != null && v != null && i > 0 ? ((v / best - 1) * 100).toFixed(1) + ' %' : (i === 0 ? '—' : '');
      const id = String(r.id || '');
      const clickable = ID_RE.test(id);
      body.appendChild(h('tr', {
        class: 'valid' + (i === 0 && !pin ? ' top' : '') + (IMP.id === id ? ' opt-sel' : ''),
        'data-id': clickable ? id : null, tabindex: clickable ? '0' : null,
        style: clickable ? 'cursor:pointer' : null, title: clickable ? 'Open the implosion of ' + id : null
      },
      h('td', { class: 'rank' }, String(i + 1)),
      h('td', { class: 'score' }, fmt(v, 3)),
      h('td', { class: 'muted' }, delta),
      h('td', null, fmt(r.dt_radius_um, 0)),
      h('td', null, layersNode(r.layers)),
      h('td', null, fmt(r.t_peak_ns, 2)),
      h('td', null, hostBadge(r.host)),
      h('td', { class: 'mono opt-camp' }, r.campaign_id != null ? String(r.campaign_id) : '—'),
      h('td', { class: 'mono opt-runid' }, id || '—')));
    });
    if (msg) {
      msg.textContent = rows.length
        ? 'Top ' + rows.length + ' distinct designs at ' + LB.wl + ' nm. Designs count as distinct when R_DT and the layer thicknesses differ after rounding to 1 µm. Click a row to see its implosion.' +
          (LB.err ? ' (Last refresh failed: ' + LB.err.message + ')' : '')
        : 'No finished runs at ' + LB.wl + ' nm yet.';
    }
  }

  // ------------------------------------------------------------------ implosion view
  const IMP = { id: null, tok: 0, run: null, prof: null, full: false, state: 'empty', err: null, stats: null };

  function buildImplosionShell() {
    const inp = h('input', { id: 'opt-imp-input', type: 'text', class: 'mono', spellcheck: 'false',
      placeholder: 'run id, e.g. cma351_a_412', 'aria-label': 'Run id', style: 'min-width:220px' });
    const open = h('button', { type: 'button', class: 'btn small' }, 'Open run');
    open.addEventListener('click', () => openRunHash(inp.value));
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); openRunHash(inp.value); } });
    const full = h('input', { type: 'checkbox', id: 'opt-imp-full' });
    full.addEventListener('change', () => { IMP.full = full.checked; renderImpPlots(); });

    return h('div', { id: 'opt-implosion', class: 'opt-block opt-imp' },
      h('div', { id: 'opt-imp-head', class: 'opt-imp-head' }),
      h('div', { id: 'opt-imp-kpis', class: 'kpis opt-imp-kpis' }),
      h('div', { class: 'anim panel-dark opt-imp-panel' },
        h('div', { class: 'panel-title' }, 'Implosion · r–t strata'),
        h('div', { class: 'anim-controls opt-imp-bar', style: 'display:flex;flex-wrap:wrap;gap:8px;align-items:center' },
          inp, open,
          h('label', { class: 'check dark' }, full, ' full extent (time + corona)')),
        h('div', { id: 'opt-imp-msg', class: 'anim-empty opt-imp-msg' }, 'Click a leaderboard row to open its implosion.'),
        h('div', { id: 'opt-imp-plots', class: 'opt-imp-plots', hidden: true },
          h('div', { id: 'opt-imp-legend', class: 'legend opt-imp-legend', style: 'display:flex;flex-wrap:wrap;gap:10px;align-items:center' }),
          h('div', { id: 'opt-strata', class: 'plot opt-plot', style: 'min-height:420px' }),
          h('div', { id: 'opt-rhor', class: 'plot opt-plot', style: 'min-height:260px' }))));
  }

  function loadImplosion(id, force) {
    if (!id || !ID_RE.test(id)) {
      IMP.id = null;
      IMP.state = 'error';
      IMP.err = 'Invalid run id.';
      renderImpAll();
      return;
    }
    if (!force && IMP.id === id && (IMP.state === 'loading' || IMP.state === 'ready')) return;
    const tok = ++IMP.tok;
    IMP.id = id;
    IMP.run = null;
    IMP.prof = null;
    IMP.stats = null;
    IMP.err = null;
    IMP.state = 'loading';
    const inp = $('opt-imp-input');
    if (inp) inp.value = id;
    renderImpAll();
    renderLb();
    const enc = encodeURIComponent(id);
    api('/api/runs/' + enc).then((run) => {
      if (tok !== IMP.tok) return;
      IMP.run = run && typeof run === 'object' ? run : null;
      renderImpHead();
      if (IMP.prof) renderImpPlots();
    }).catch((e) => {
      if (tok !== IMP.tok) return;
      if (e.status === 404) {
        IMP.state = 'error';
        IMP.err = 'No run with id ' + id + '.';
        renderImpAll();
      } else {
        renderImpHead(e.message);
      }
    });
    api('/api/runs/' + enc + '/profiles').then((prof) => {
      if (tok !== IMP.tok) return;
      IMP.prof = prof && typeof prof === 'object' ? prof : null;
      IMP.state = IMP.prof ? 'ready' : 'error';
      if (!IMP.prof) IMP.err = 'Empty profiles.';
      renderImpAll();
    }).catch((e) => {
      if (tok !== IMP.tok) return;
      if (IMP.state === 'error' && IMP.err) return;
      IMP.state = 'error';
      IMP.err = e.status === 404
        ? 'No r–t profiles for this run. It is not finished, or it failed or was invalid.'
        : 'Could not load profiles: ' + e.message;
      renderImpAll();
    });
  }

  function renderImpAll() {
    renderImpHead();
    const msg = $('opt-imp-msg');
    const plots = $('opt-imp-plots');
    if (!msg || !plots) return;
    if (IMP.state === 'ready' && IMP.prof) {
      msg.hidden = true;
      plots.hidden = false;
      renderImpPlots();
      return;
    }
    plots.hidden = true;
    if (hasPlotly()) ['opt-strata', 'opt-rhor'].forEach((p) => { const el = $(p); if (el && el.data) Plotly.purge(el); });
    msg.hidden = false;
    if (IMP.state === 'loading') {
      msg.replaceChildren(h('span', { class: 'spinner', 'aria-hidden': 'true' }), ' Loading r–t profiles for ' + IMP.id +
        '… (the backend may replay MULTI from its cache, which can take a moment)');
    } else if (IMP.state === 'error') {
      msg.textContent = IMP.err || 'Could not load this run.';
    } else {
      msg.textContent = 'Click a leaderboard row to open its implosion.';
    }
  }

  function renderImpHead(runErr) {
    const head = $('opt-imp-head');
    const kp = $('opt-imp-kpis');
    if (!head || !kp) return;
    const run = IMP.run;
    const d = run && run.design && typeof run.design === 'object' ? run.design : {};
    const badges = h('div', { class: 'badges', style: 'display:flex;flex-wrap:wrap;gap:4px' });
    if (run) {
      if (d.wavelength_nm != null) badges.appendChild(h('span', { class: 'badge wl' }, d.wavelength_nm + ' nm'));
      const st = String(run.status || '—');
      badges.appendChild(h('span', { class: 'badge ' + (st === 'done' ? 'ok' : (st === 'running' || st === 'queued' ? 'running' : 'bad')) }, st));
      if (d.source) badges.appendChild(h('span', { class: 'badge muted' }, 'source: ' + d.source));
      if (run.campaign_id) badges.appendChild(hostBadge(String(run.campaign_id).indexOf('vps_') === 0 ? 'vps' : 'pc'));
      if (hasPicket(d.pulse)) badges.appendChild(h('span', { class: 'badge opt-picket' }, 'picket'));
    }
    head.replaceChildren(
      h('div', { class: 'eyebrow' }, IMP.id ? 'Implosion · run ' + IMP.id + (run && run.campaign_id ? ' · campaign ' + run.campaign_id : '') : 'Implosion'),
      h('h3', { class: 'opt-imp-title big-title' }, run
        ? [(d.wavelength_nm != null ? d.wavelength_nm : '?') + ' nm · R_DT ' + fmt(d.dt_radius_um, 0) + ' µm · ', layersNode(d.layers)]
        : (IMP.id ? (runErr ? 'Run metadata unavailable: ' + runErr : 'Loading…') : 'No run selected')),
      badges,
      d.rationale ? h('p', { class: 'muted opt-imp-rationale' }, String(d.rationale)) : null);

    kp.replaceChildren();
    if (!IMP.id) return;
    const S = IMP.stats || {};
    const kpi = (label, val, unit, sub, cls) => h('div', { class: 'kpi' + (cls ? ' ' + cls : '') },
      h('div', { class: 'kpi-val' }, val, unit ? h('small', null, ' ' + unit) : null),
      h('div', { class: 'kpi-label' }, label),
      sub ? h('div', { class: 'kpi-sub' }, sub) : null);
    const rho = run && isNum(run.rhoR_gcm2) ? run.rhoR_gcm2 : S.rhoRmax;
    const tPk = run && isNum(run.t_peak_ns) ? run.t_peak_ns : S.tPeak;
    const budget = BUDGET[Number(d.wavelength_nm)];
    const laser = run ? toNum(run.laser_MJ_reported) : null;
    kp.appendChild(kpi('ρR score (MULTI)', fmt(rho, 3), 'g/cm²', null, 'main'));
    kp.appendChild(kpi('t at ρR max', fmt(tPk, 2), 'ns'));
    kp.appendChild(kpi('R_score at peak', fmt(run && run.R_peak_um, 0), 'µm'));
    kp.appendChild(kpi('convergence R₀/R_DT', fmt(S.cr, 1), '', S.rdt0 != null ? fmt(S.rdt0, 0) + ' → ' + fmt(S.rdtPk, 0) + ' µm' : null));
    kp.appendChild(kpi('ρ_max at peak', fmtG(S.rhoMaxPk), 'g/cc'));
    kp.appendChild(kpi('stagnation (min R_DT)', fmt(S.tStag, 2), 'ns'));
    kp.appendChild(kpi('absorbed', fmtPct(run && run.absorbed_frac, 0), ''));
    kp.appendChild(kpi('laser (reported)', fmt(laser, 3), 'MJ', budget != null ? 'budget ' + budget.toFixed(1) + ' MJ' : null,
      laser != null && budget != null && laser > budget * 1.0005 ? 'bad' : ''));
  }

  function strataData(prof, layers, full) {
    const T = (Array.isArray(prof.t_ns) ? prof.t_ns : []).map(Number);
    const R = Array.isArray(prof.r_um) ? prof.r_um : [];
    const RHO = Array.isArray(prof.rho_gcc) ? prof.rho_gcc : [];
    const TE = Array.isArray(prof.Te_keV) ? prof.Te_keV : [];
    const nt = Math.min(T.length, R.length);
    if (nt < 2) return null;
    let nc = 0;
    for (let i = 0; i < nt; i++) if (Array.isArray(R[i])) nc = Math.max(nc, R[i].length);
    if (nc < 2) return null;

    const raw = Array.isArray(prof.material_idx) ? prof.material_idx : [];
    const mi = [];
    for (let j = 0; j < nc; j++) {
      const v = Number(raw[j]);
      mi.push(Number.isFinite(v) && v >= 0 ? Math.round(v) : (j ? mi[j - 1] : 0));
    }
    let maxM = 0;
    for (const m of mi) if (m > maxM) maxM = m;
    const nMat = maxM + 1;
    const names = [];
    const colors = [];
    for (let k = 0; k < nMat; k++) {
      const nm = k === 0 ? 'DT' : (layers[k - 1] && layers[k - 1].material ? String(layers[k - 1].material) : 'layer ' + k);
      names.push(nm);
      colors.push(k === 0 ? TEAL : matColor(nm));
    }
    const ifc = [];
    for (let j = 1; j < nc; j++) if (mi[j] !== mi[j - 1]) ifc.push(j);

    // cell edges per time: e[0]=0, e[j]=midpoint of centres j-1,j, e[nc]=last centre + half spacing
    const edges = new Array(nt).fill(null);
    for (let i = 0; i < nt; i++) {
      const row = R[i];
      if (!Array.isArray(row) || row.length < nc) continue;
      let ok = true;
      const r = new Float64Array(nc);
      for (let j = 0; j < nc; j++) {
        const v = Number(row[j]);
        if (!Number.isFinite(v)) { ok = false; break; }
        r[j] = v;
      }
      if (!ok) continue;
      const e = new Float64Array(nc + 1);
      e[0] = 0;
      for (let j = 1; j < nc; j++) e[j] = 0.5 * (r[j - 1] + r[j]);
      e[nc] = r[nc - 1] + Math.max(0, 0.5 * (r[nc - 1] - r[nc - 2]));
      edges[i] = e;
    }
    let first = edges.find((e) => e);
    if (!first) return null;
    let rMaxAll = 0;
    for (const e of edges) if (e && e[nc] > rMaxAll) rMaxAll = e[nc];
    const r0 = first[nc];
    const rTop = full ? rMaxAll * 1.02 : Math.min(rMaxAll * 1.02, r0 * 1.12);

    let lmax = -Infinity;
    let lmin = Infinity;
    for (let i = 0; i < nt; i++) {
      const e = edges[i];
      const rr = RHO[i];
      if (!e || !Array.isArray(rr)) continue;
      for (let j = 0; j < nc; j++) {
        if (e[j] >= rTop) break;
        const v = Number(rr[j]);
        if (v > 0 && Number.isFinite(v)) {
          const l = Math.log10(v);
          if (l > lmax) lmax = l;
          if (l < lmin) lmin = l;
        }
      }
    }
    if (!Number.isFinite(lmax)) { lmax = 0; lmin = -1; }
    lmin = Math.max(lmin, lmax - 5);
    if (lmax - lmin < 0.5) lmin = lmax - 0.5;
    const span = lmax - lmin;

    const NR = 240;
    const y = [];
    for (let k = 0; k < NR; k++) y.push((k + 0.5) * rTop / NR);
    const z = [];
    const text = [];
    for (let k = 0; k < NR; k++) { z.push(new Array(nt).fill(null)); text.push(new Array(nt).fill('')); }
    for (let i = 0; i < nt; i++) {
      const e = edges[i];
      if (!e) continue;
      const rr = Array.isArray(RHO[i]) ? RHO[i] : [];
      const te = Array.isArray(TE[i]) ? TE[i] : [];
      let j = 0;
      for (let k = 0; k < NR; k++) {
        const yy = y[k];
        if (yy >= e[nc]) break;
        while (j < nc - 1 && yy >= e[j + 1]) j++;
        const rho = Number(rr[j]);
        const f = rho > 0 && Number.isFinite(rho) ? clamp((Math.log10(rho) - lmin) / span, 0, 1) : 0;
        const m = mi[j];
        z[k][i] = m + f * 0.998;
        const tv = toNum(te[j]);
        text[k][i] = names[m] + ' · ρ ' + fmtG(rho) + ' g/cc' + (tv != null ? ' · Te ' + fmtG(tv) + ' keV' : '');
      }
    }

    const lines = [];
    const rdt = edges.map((e) => (e ? (ifc.length && mi[0] === 0 ? e[ifc[0]] : e[nc]) : null));
    ifc.forEach((j, n) => {
      lines.push({
        name: names[mi[j - 1]] + ' | ' + names[mi[j]],
        y: edges.map((e) => (e ? e[j] : null)),
        color: n === 0 ? 'rgba(255,255,255,0.95)' : 'rgba(255,255,255,0.55)',
        width: n === 0 ? 1.8 : 0.9, hover: true
      });
    });
    lines.push({ name: 'outer edge', y: edges.map((e) => (e ? e[nc] : null)),
      color: 'rgba(255,255,255,0.35)', width: 0.8, dash: 'dot', hover: false });

    return { T: T.slice(0, nt), y, z, text, nMat, names, colors, mi, edges, lines, rdt, rTop, lmin, lmax, nc, nt, RHO };
  }

  function buildColorscale(cols) {
    const n = cols.length;
    const cs = [];
    cols.forEach((c, k) => {
      const rgb = hexRgb(c);
      const dark = rgb.map((v) => Math.round(v * 0.12));
      const lo = k / n;
      const hi = k === n - 1 ? 1 : (k + 1) / n - 1e-6;
      cs.push([lo, 'rgb(' + dark.join(',') + ')']);
      cs.push([hi, 'rgb(' + rgb.join(',') + ')']);
    });
    return cs;
  }

  function nearestIdx(arr, x) {
    let bi = 0;
    let bd = Infinity;
    for (let i = 0; i < arr.length; i++) {
      const d = Math.abs(arr[i] - x);
      if (d < bd) { bd = d; bi = i; }
    }
    return bi;
  }

  function renderImpPlots() {
    const prof = IMP.prof;
    if (!prof || IMP.state !== 'ready') return;
    const msg = $('opt-imp-msg');
    const plots = $('opt-imp-plots');
    if (!hasPlotly()) {
      if (msg) { msg.hidden = false; msg.textContent = 'Plotly could not be loaded, so charts are disabled.'; }
      if (plots) plots.hidden = true;
      return;
    }
    const run = IMP.run;
    const d = run && run.design && typeof run.design === 'object' ? run.design : {};
    const layers = Array.isArray(d.layers) ? d.layers : [];
    const S = strataData(prof, layers, IMP.full);
    if (!S) {
      if (msg) { msg.hidden = false; msg.textContent = 'The profiles for this run contain no usable data.'; }
      if (plots) plots.hidden = true;
      return;
    }
    if (msg) msg.hidden = true;
    if (plots) plots.hidden = false;

    const T = S.T;
    const rhoR = (Array.isArray(prof.rhoR_t) ? prof.rhoR_t : []).slice(0, T.length).map(toNum);
    let iPk = -1;
    rhoR.forEach((v, i) => { if (v != null && (iPk < 0 || v > rhoR[iPk])) iPk = i; });
    let tPeak = run && isNum(run.t_peak_ns) ? run.t_peak_ns : (iPk >= 0 ? T[iPk] : null);
    if (tPeak != null) iPk = nearestIdx(T, tPeak);
    let iStag = -1;
    S.rdt.forEach((v, i) => { if (v != null && (iStag < 0 || v < S.rdt[iStag])) iStag = i; });
    const tStag = iStag >= 0 ? T[iStag] : null;

    let rhoMaxPk = null;
    if (iPk >= 0 && Array.isArray(S.RHO[iPk])) {
      for (const v of S.RHO[iPk]) { const n = toNum(v); if (n != null && (rhoMaxPk == null || n > rhoMaxPk)) rhoMaxPk = n; }
    }
    const rdt0 = S.rdt.find((v) => v != null);
    const rdtPk = iPk >= 0 ? S.rdt[iPk] : null;
    IMP.stats = {
      tPeak, tStag, rhoMaxPk, rdt0: rdt0 != null ? rdt0 : null, rdtPk,
      cr: rdt0 && rdtPk ? rdt0 / rdtPk : null,
      rhoRmax: iPk >= 0 ? rhoR[iPk] : null
    };
    renderImpHead();

    // laser: delivered power from profiles, else the design pulse
    let lx = [];
    let ly = [];
    const lt = Array.isArray(prof.laser_TW) ? prof.laser_TW : [];
    if (lt.length) {
      const n = Math.min(lt.length, T.length);
      lx = T.slice(0, n);
      ly = lt.slice(0, n).map(toNum);
    } else if (d.pulse && Array.isArray(d.pulse.t_ns) && Array.isArray(d.pulse.P_TW)) {
      const n = Math.min(d.pulse.t_ns.length, d.pulse.P_TW.length);
      lx = d.pulse.t_ns.slice(0, n).map(Number);
      ly = d.pulse.P_TW.slice(0, n).map(toNum);
    }
    let pMax = 0;
    ly.forEach((v) => { if (v != null && v > pMax) pMax = v; });
    let pulseEnd = null;
    for (let i = ly.length - 1; i >= 0; i--) { if (ly[i] != null && ly[i] > 0.01 * pMax) { pulseEnd = lx[i]; break; } }

    const tLast = T[T.length - 1];
    const tFocus = Math.max(tPeak || 0, tStag || 0, pulseEnd || 0);
    const tView = IMP.full || !(tFocus > 0) ? tLast : Math.min(tLast, tFocus * 1.2 + 1);

    // legend
    const legend = $('opt-imp-legend');
    if (legend) {
      legend.replaceChildren();
      S.names.forEach((nm, k) => {
        const thick = k > 0 && layers[k - 1] ? ' ' + fmt(layers[k - 1].thickness_um, 1) + ' µm' : (k === 0 ? ' r₀ ' + fmt(d.dt_radius_um, 0) + ' µm' : '');
        legend.appendChild(h('span', { class: 'legend-item' }, swatch(S.colors[k]), nm + thick));
      });
      legend.appendChild(h('span', { class: 'legend-item muted' },
        'brightness ∝ log₁₀ ρ, from ' + fmtG(Math.pow(10, S.lmin)) + ' to ' + fmtG(Math.pow(10, S.lmax)) + ' g/cc · white = material interfaces · ★ = stagnation (min R_DT)'));
    }

    const traces = [{
      type: 'heatmap', x: T, y: S.y, z: S.z, text: S.text,
      colorscale: buildColorscale(S.colors), zmin: 0, zmax: S.nMat, showscale: false,
      zsmooth: false, hoverongaps: false,
      hovertemplate: 't %{x:.2f} ns<br>r %{y:.0f} µm<br>%{text}<extra></extra>'
    }];
    for (const L of S.lines) {
      const tr = { type: 'scatter', mode: 'lines', x: T, y: L.y, name: L.name,
        line: { color: L.color, width: L.width, dash: L.dash || 'solid' }, connectgaps: false };
      if (L.hover) tr.hovertemplate = 't %{x:.2f} ns<br>' + L.name + ' %{y:.1f} µm<extra></extra>';
      else tr.hoverinfo = 'skip';
      traces.push(tr);
    }
    if (iStag >= 0) {
      traces.push({ type: 'scatter', mode: 'markers+text', x: [T[iStag]], y: [S.rdt[iStag]],
        marker: { symbol: 'star', size: 15, color: ORANGE, line: { color: '#000', width: 1 } },
        text: ['stagnation'], textposition: 'top right', textfont: { color: ORANGE, size: 11 },
        hovertemplate: 'stagnation<br>t %{x:.2f} ns<br>R_DT %{y:.1f} µm<extra></extra>' });
    }
    if (run && isNum(run.R_peak_um) && tPeak != null) {
      traces.push({ type: 'scatter', mode: 'markers', x: [tPeak], y: [run.R_peak_um],
        marker: { symbol: 'circle-open', size: 11, color: '#fff', line: { width: 2 } },
        hovertemplate: 'R_score %{y:.1f} µm at %{x:.2f} ns<extra>ρR max</extra>' });
    }
    const shapes = [];
    const annotations = [];
    if (tPeak != null) {
      shapes.push(vline(tPeak, ORANGE, 'dash', 1));
      annotations.push({ x: tPeak, xref: 'x', y: 1, yref: 'paper', yanchor: 'bottom', xanchor: 'left',
        text: ' ρR max', showarrow: false, font: { size: 10, color: ORANGE } });
    }
    Plotly.react('opt-strata', traces, darkLayout({
      height: 420,
      title: plotTitle('r–t strata · Lagrangian cells, coloured by material, shaded by density'),
      xaxis: { title: axTitle('t [ns]'), range: [0, tView], autorange: false },
      yaxis: { title: axTitle('r [µm]'), range: [0, S.rTop], autorange: false },
      shapes, annotations
    }), PCFG);

    const rt = [{
      type: 'scatter', mode: 'lines', x: T, y: rhoR, name: 'ρR(t)',
      line: { color: TEAL, width: 2 }, fill: 'tozeroy', fillcolor: 'rgba(46,143,168,0.15)',
      hovertemplate: '%{x:.2f} ns<br>ρR %{y:.4f} g/cm²<extra></extra>'
    }];
    if (lx.length) {
      rt.push({ type: 'scatter', mode: 'lines', x: lx, y: ly, name: 'laser P(t)', yaxis: 'y2',
        line: { color: ORANGE, width: 1.6 }, hovertemplate: '%{x:.2f} ns<br>%{y:.1f} TW<extra>laser</extra>' });
    }
    if (iPk >= 0 && rhoR[iPk] != null) {
      rt.push({ type: 'scatter', mode: 'markers+text', x: [T[iPk]], y: [rhoR[iPk]], name: 'ρR max',
        marker: { color: ORANGE, size: 10, symbol: 'diamond' },
        text: ['peak ' + fmt(rhoR[iPk], 3)], textposition: 'top left', textfont: { color: ORANGE, size: 11 },
        hovertemplate: 'peak %{y:.4f} g/cm² at %{x:.2f} ns<extra></extra>' });
    }
    const rshapes = [];
    if (tPeak != null) rshapes.push(vline(tPeak, ORANGE, 'dash', 1));
    if (tStag != null) rshapes.push(vline(tStag, '#fff', 'dot', 1));
    const rl = darkLayout({
      height: 260,
      title: plotTitle('ρR(t) with the laser pulse · dashed = ρR max · dotted = stagnation'),
      xaxis: { title: axTitle('t [ns]'), range: [0, tView], autorange: false },
      yaxis: { title: axTitle('ρR [g/cm²]'), rangemode: 'tozero' },
      showlegend: true,
      legend: { orientation: 'h', x: 1, xanchor: 'right', y: 1.18, font: { size: 10, color: STEEL } },
      margin: { l: 56, r: 56, t: 40, b: 42 },
      shapes: rshapes
    });
    rl.yaxis2 = axis({ title: axTitle('P [TW]'), overlaying: 'y', side: 'right', rangemode: 'tozero', showgrid: false });
    Plotly.react('opt-rhor', rt, rl, PCFG);
    attachSync(tView);
  }

  let syncing = false;
  function attachSync(tView) {
    const a = $('opt-strata');
    const b = $('opt-rhor');
    if (!a || !b || typeof a.on !== 'function' || typeof b.on !== 'function') return;
    a._optTView = tView;
    b._optTView = tView;
    const bind = (src, dst) => {
      if (src._optSync) return;
      src._optSync = true;
      src.on('plotly_relayout', (ev) => {
        if (syncing || !ev) return;
        let upd = null;
        if (ev['xaxis.range[0]'] != null && ev['xaxis.range[1]'] != null) upd = { 'xaxis.range': [ev['xaxis.range[0]'], ev['xaxis.range[1]']], 'xaxis.autorange': false };
        else if (Array.isArray(ev['xaxis.range'])) upd = { 'xaxis.range': ev['xaxis.range'].slice(), 'xaxis.autorange': false };
        else if (ev['xaxis.autorange']) upd = { 'xaxis.range': [0, src._optTView || 1], 'xaxis.autorange': false };
        if (!upd || !dst.data) return;
        syncing = true;
        Promise.resolve(Plotly.relayout(dst, upd)).catch(() => {}).then(() => { syncing = false; });
      });
    };
    bind(a, b);
    bind(b, a);
  }

  // ------------------------------------------------------------------ efficiency
  const EFF = { rows: null, loaded: false, loading: false, err: null };

  async function loadEff(force) {
    if (EFF.loading || (EFF.loaded && !force)) return;
    EFF.loading = true;
    renderEff();
    try {
      const r = await api('/api/efficiency', { timeout: 30000 });
      EFF.rows = Array.isArray(r) ? r : (r && Array.isArray(r.rows) ? r.rows : []);
      EFF.loaded = true;
      EFF.err = null;
    } catch (e) {
      EFF.err = e;
    } finally {
      EFF.loading = false;
      renderEff();
    }
  }

  function pick(o, keys) {
    if (!o || typeof o !== 'object') return null;
    for (const k of keys) if (o[k] != null) return o[k];
    return null;
  }
  function normWl(v) {
    const n = toNum(v);
    if (n == null) return null;
    for (const w of WLS) if (Math.abs(n - w) <= 5) return w;
    return null;
  }
  function normE(v) {
    let n = toNum(v);
    if (n == null || n <= 0) return null;
    if (n > 1e5) n /= 1e6;
    else if (n > 50) n /= 1e3;
    return Math.round(n * 10) / 10;
  }
  function valOf(o) {
    if (isNum(o)) return o;
    if (!o || typeof o !== 'object') return null;
    for (const k of ['rhoR_gcm2', 'rhoR', 'score', 'value', 'best_rhoR']) {
      const v = toNum(o[k]);
      if (v != null) return v;
    }
    return null;
  }
  function srcLabel(src) {
    if (src == null) return '—';
    if (typeof src === 'object') {
      const w = normWl(src.wavelength_nm);
      return w ? w + ' nm design' : 'design';
    }
    const w = normWl(src);
    if (w && String(src).trim().length <= 5) return w + ' nm design';
    return String(src);
  }

  function parseEff(rows) {
    const best = {};
    const fallback = {};
    const transfers = [];
    const energies = new Set([1.0, 1.5, 2.0]);
    const put = (map, wl, E, v) => {
      if (!map[wl]) map[wl] = {};
      if (map[wl][E] == null || v > map[wl][E]) map[wl][E] = v;
    };
    for (const row of (Array.isArray(rows) ? rows : [])) {
      if (!row || typeof row !== 'object') continue;
      const wl = normWl(pick(row, ['wavelength_nm', 'wl', 'lambda_nm', 'lam', 'wavelength']) != null
        ? pick(row, ['wavelength_nm', 'wl', 'lambda_nm', 'lam', 'wavelength'])
        : (row.design && row.design.wavelength_nm));
      const E = normE(pick(row, ['E_MJ', 'energy_MJ', 'budget_MJ', 'E', 'energy', 'MJ', 'mj', 'budget', 'laser_MJ']));
      if (!wl || E == null) continue;
      energies.add(E);
      const kind = String(pick(row, ['kind', 'type', 'tag', 'mode']) || '').toLowerCase();
      const src = pick(row, ['source_wl', 'src_wl', 'from_wl', 'source', 'src', 'from']);
      const isTransfer = kind.indexOf('transfer') >= 0 || (src != null && kind.indexOf('best') < 0);
      const cands = [valOf(row), row.best != null ? valOf(row.best) : null].filter((v) => v != null);
      const v = cands.length ? Math.max.apply(null, cands) : null;
      if (v != null) {
        if (isTransfer) {
          put(fallback, wl, E, v);
          transfers.push({ wl, E, src: srcLabel(src), val: v });
        } else {
          put(best, wl, E, v);
        }
      }
      const tr = row.transfer;
      if (Array.isArray(tr)) {
        tr.forEach((it, i) => {
          const tv = valOf(it);
          if (tv == null) return;
          const s = it && typeof it === 'object' ? pick(it, ['source_wl', 'src_wl', 'from_wl', 'source', 'src', 'from', 'id']) : null;
          transfers.push({ wl, E, src: s != null ? srcLabel(s) : 'design ' + (i + 1), val: tv });
          put(fallback, wl, E, tv);
        });
      } else if (tr && typeof tr === 'object') {
        for (const [k, it] of Object.entries(tr)) {
          const tv = valOf(it);
          if (tv == null) continue;
          transfers.push({ wl, E, src: srcLabel(k), val: tv });
          put(fallback, wl, E, tv);
        }
      }
    }
    const cells = {};
    for (const wl of WLS) {
      cells[wl] = {};
      const es = new Set(Object.keys(best[wl] || {}).concat(Object.keys(fallback[wl] || {})));
      for (const e of es) {
        const b = best[wl] && best[wl][e];
        cells[wl][e] = b != null ? b : fallback[wl][e];
      }
    }
    const ens = Array.from(energies).sort((a, b) => a - b);
    let n = 0;
    for (const wl of WLS) n += Object.keys(cells[wl]).length;
    return { cells, energies: ens, transfers, n };
  }

  function cellVal(cells, wl, E) {
    const m = cells[wl] || {};
    for (const k of Object.keys(m)) if (Math.abs(Number(k) - E) < 1e-6) return m[k];
    return null;
  }

  function renderEff() {
    const box = $('opt-eff-body');
    if (!box) return;
    if (EFF.loading && !EFF.loaded) { box.replaceChildren(h('p', { class: 'muted' }, h('span', { class: 'spinner small' }), ' Loading the efficiency study…')); return; }
    const P = parseEff(EFF.rows || []);
    const at1 = WLS.map((wl) => cellVal(P.cells, wl, 1.0));
    const fromData = at1.every((v) => v != null);
    const vals = fromData ? at1 : WLS.map((wl) => REF_1MJ[wl]);
    const winner = WLS[vals.indexOf(Math.max.apply(null, vals))];
    const headline = h('div', { class: 'card opt-eff-head' },
      h('div', { class: 'opt-eff-headline' },
        h('b', null, 'At equal 1 MJ: '),
        WLS.map((wl, i) => h('span', { class: 'opt-eff-hv' }, (i ? ' · ' : ''), swatch(WL_COLOR[wl]), wl + ' nm ', h('b', null, fmt(vals[i], 2)))),
        ' g/cm² → ', h('b', null, winner === 351 ? 'the shortest wavelength wins.' : winner + ' nm wins.')),
      h('div', { class: 'muted' }, fromData
        ? 'Computed from /api/efficiency (best ρR per cell).'
        : 'Reference values from the efficiency study' + (P.n ? ' (the 1 MJ column is incomplete in the current data).' : '.')));

    const nodes = [headline];
    if (EFF.err && !EFF.loaded) nodes.push(h('p', { class: 'msg err' }, 'Could not load /api/efficiency: ' + EFF.err.message));
    if (!P.n) {
      if (EFF.loaded) nodes.push(h('p', { class: 'muted' }, 'No efficiency data yet (runs/efficiency.jsonl missing or empty).'));
      box.replaceChildren.apply(box, nodes);
      return;
    }

    let vmax = 0;
    for (const wl of WLS) for (const E of P.energies) { const v = cellVal(P.cells, wl, E); if (v != null && v > vmax) vmax = v; }
    const thead = h('thead', null, h('tr', null, h('th', null, 'λ \\ E'), P.energies.map((E) => h('th', null, E.toFixed(1) + ' MJ'))));
    const tbody = h('tbody');
    for (const wl of WLS) {
      let rowBest = null;
      for (const E of P.energies) { const v = cellVal(P.cells, wl, E); if (v != null && (rowBest == null || v > rowBest)) rowBest = v; }
      tbody.appendChild(h('tr', null,
        h('td', null, swatch(WL_COLOR[wl]), h('b', null, wl + ' nm')),
        P.energies.map((E) => {
          const v = cellVal(P.cells, wl, E);
          const isBudget = Math.abs(BUDGET[wl] - E) < 1e-6;
          const a = v != null && vmax > 0 ? 0.08 + 0.55 * (v / vmax) : 0;
          return h('td', {
            class: 'opt-eff-cell' + (isBudget ? ' opt-eff-budget' : ''),
            style: 'text-align:center;background:rgba(255,77,26,' + a.toFixed(3) + ')' + (isBudget ? ';outline:2px solid ' + ORANGE + ';outline-offset:-2px' : ''),
            title: wl + ' nm at ' + E.toFixed(1) + ' MJ' + (isBudget ? ' (official budget)' : '')
          }, v != null ? (v === rowBest ? h('b', null, fmt(v, 3)) : fmt(v, 3)) : '—',
          isBudget ? h('div', null, h('small', { class: 'muted' }, 'budget')) : null);
        })));
    }
    nodes.push(h('div', { class: 'opt-eff-grid', style: 'display:grid;grid-template-columns:minmax(260px,1fr) minmax(320px,1.4fr);gap:16px;align-items:start' },
      h('div', null,
        h('h4', { class: 'card-title' }, 'Best ρR ', h('em', null, 'g/cm²'), ' · λ × laser energy'),
        h('div', { class: 'table-wrap' }, h('table', { class: 'ptable opt-eff-table' }, thead, tbody)),
        h('p', { class: 'muted' }, 'The outlined cells are the official budgets (351 nm 1.0 MJ · 527 nm 1.5 MJ · 1053 nm 2.0 MJ).')),
      h('div', { class: 'panel-dark opt-eff-plotwrap' },
        h('div', { id: 'opt-eff-plot', class: 'plot opt-plot', style: 'min-height:300px' }))));

    if (P.transfers.length) {
      const tb = h('tbody');
      P.transfers.slice().sort((a, b) => a.wl - b.wl || a.E - b.E || b.val - a.val).slice(0, 40).forEach((t) => {
        tb.appendChild(h('tr', null, h('td', null, t.src), h('td', null, t.wl + ' nm'), h('td', null, t.E.toFixed(1) + ' MJ'), h('td', { class: 'mono' }, fmt(t.val, 3))));
      });
      nodes.push(h('details', { class: 'opt-eff-transfer' },
        h('summary', null, 'Transfer: source designs re-evaluated at other λ / E (' + P.transfers.length + ')'),
        h('div', { class: 'table-wrap' }, h('table', { class: 'ptable' },
          h('thead', null, h('tr', null, h('th', null, 'Source design'), h('th', null, 'λ'), h('th', null, 'E'), h('th', null, 'ρR g/cm²'))), tb))));
    }
    box.replaceChildren.apply(box, nodes);

    if (!hasPlotly()) return;
    const traces = [];
    for (const wl of WLS) {
      const xs = [];
      const ys = [];
      for (const E of P.energies) { const v = cellVal(P.cells, wl, E); if (v != null) { xs.push(E); ys.push(v); } }
      if (!xs.length) continue;
      traces.push({ type: 'scatter', mode: 'lines+markers', x: xs, y: ys, name: wl + ' nm',
        line: { color: WL_COLOR[wl], width: 2 }, marker: { size: 7, color: WL_COLOR[wl] },
        hovertemplate: wl + ' nm · %{x:.1f} MJ<br>ρR %{y:.3f} g/cm²<extra></extra>' });
      const bv = cellVal(P.cells, wl, BUDGET[wl]);
      if (bv != null) {
        traces.push({ type: 'scatter', mode: 'markers', x: [BUDGET[wl]], y: [bv], showlegend: false,
          marker: { symbol: 'star', size: 15, color: WL_COLOR[wl], line: { color: '#fff', width: 1 } },
          hovertemplate: wl + ' nm at budget %{x:.1f} MJ<br>ρR %{y:.3f} g/cm²<extra></extra>' });
      }
    }
    Plotly.react('opt-eff-plot', traces, darkLayout({
      height: 300,
      title: plotTitle('ρR vs laser energy · ★ = official budget'),
      xaxis: { title: axTitle('laser energy [MJ]'), tickvals: P.energies, ticktext: P.energies.map((E) => E.toFixed(1)) },
      yaxis: { title: axTitle('best ρR [g/cm²]'), rangemode: 'tozero' },
      showlegend: true,
      legend: { orientation: 'h', x: 0, y: 1.15, font: { size: 10, color: STEEL } }
    }), PCFG);
  }

  // ------------------------------------------------------------------ public interface
  const OPT = {
    get API() { return API; },
    setApi: setApi,
    api: api,
    esc: esc,
    h: h,
    fmt: fmt,
    fmtG: fmtG,
    toast: toast,
    matColor: matColor,
    darkLayout: darkLayout,
    axTitle: axTitle,
    plotTitle: plotTitle,
    PCFG: PCFG,
    COLORS: { ORANGE, VIOLET, TEAL, ICE, STEEL, AMBER, GREEN, RED, WL: WL_COLOR },
    WLS: WLS,
    BUDGET: BUDGET,
    START_CMD: START_CMD,
    get status() { return STATUS; },
    get view() { return CUR; },
    onStatus: (cb) => { if (typeof cb === 'function') statusCbs.push(cb); },
    onView: (cb) => { if (typeof cb === 'function') viewCbs.push(cb); },
    openRun: openRunHash,
    route: route
  };
  window.OPT = OPT;

  // ------------------------------------------------------------------ init
  function init() {
    buildConn();
    buildBanners();
    statusCbs.push((s, prev) => {
      if (s === 'online' && (prev === 'offline' || prev === 'slow') && CUR === 'results') {
        if (!LB.data) loadResults();
        if (!EFF.loaded) loadEff(false);
        if (IMP.id && IMP.state === 'error') loadImplosion(IMP.id, true);
      }
    });
    window.addEventListener('hashchange', () => {
      route();
      setTimeout(route, 0);
    });
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && CUR === 'results') loadResults();
    });
    let rs = null;
    window.addEventListener('resize', () => {
      clearTimeout(rs);
      rs = setTimeout(() => { if (CUR === 'results') resizeResultPlots(); }, 150);
    });
    checkHealth();
    setInterval(() => { if (!document.hidden) checkHealth(); }, 15000);
    route();
    setTimeout(route, 0);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
