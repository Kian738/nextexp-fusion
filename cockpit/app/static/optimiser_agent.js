'use strict';
/* MULTI-IFE Cockpit: optimiser agent view.
   Views 4-6: agent (plan -> approve -> live runs over SSE -> verdict) with a physicist chat,
   the compute pool (polled every 10 s), and optimiser convergence (best-so-far vs evaluations).
   Renders into #opt-agent-root and relies on window.OPT from optimiser.js.
   All user and server text is inserted with textContent; innerHTML is never used. */
(function () {

  // ------------------------------------------------------------------ constants
  const ORANGE = '#FF4D1A';
  const VIOLET = '#7B6CF6';
  const TEAL = '#2E8FA8';
  const ICE = '#E5EBED';
  const STEEL = '#B7BECC';
  const FONT = 'Aptos, "Helvetica Neue", Helvetica, Arial, sans-serif';
  const WLS = [351, 527, 1053];
  const BUDGET = { 351: 1.0, 527: 1.5, 1053: 2.0 };
  const PCFG = { displayModeBar: false, responsive: true };
  const DEFAULT_API = 'http://localhost:8001';
  const OFFLINE_MSG = 'Optimiser backend offline - start: python -c "from nextexp import api; api.main(8001)"';
  const PLAN_TIMEOUT_MS = 240000;
  const COMPUTE_POLL_MS = 10000;
  const PLAN_STORE = 'opt-agent-plan-id';
  const HOST_ORDER = ['pc', 'vps'];

  const AGENT_EXAMPLES = [
    'Does a thicker C outer layer help at 351 nm?',
    'Try a longer foot to soften the first shock at 527 nm',
    'Would a larger DT radius raise ρR at 1053 nm?',
    'Push more late-time peak power on the current best at 351 nm'
  ];
  const CHAT_EXAMPLES = [
    'Why does Al (inner) + C (outer) beat Be?',
    'Why does a picket help at 527 and 1053 nm but hurt at 351 nm?',
    'Why does 351 nm give the highest ρR at equal energy?',
    'Which runs look suspicious, and why?'
  ];

  // ------------------------------------------------------------------ helpers
  function O() { return window.OPT || {}; }

  function base() {
    let b = null;
    try { b = localStorage.nextexpApi; } catch (e) { b = null; }
    if (!b) {
      const o = O();
      try { b = typeof o.API === 'function' ? o.API() : o.API; } catch (e) { b = null; }
    }
    return String(b || DEFAULT_API).trim().replace(/\/+$/, '');
  }

  function parseLenient(text) {
    try { return JSON.parse(text); } catch (e) {
      return JSON.parse(text.replace(/[-+]?\bInfinity\b|\bNaN\b/g, 'null'));
    }
  }

  async function req(path, opts) {
    opts = opts || {};
    const o = { method: opts.method || 'GET', headers: {} };
    if (opts.body !== undefined) {
      o.method = opts.method || 'POST';
      o.headers['Content-Type'] = 'application/json';
      o.body = JSON.stringify(opts.body);
    }
    let res;
    try {
      res = await fetch(base() + path, o);
    } catch (e) {
      const err = new Error(OFFLINE_MSG);
      err.offline = true;
      setOffline(true);
      throw err;
    }
    setOffline(false);
    const text = await res.text();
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
    if (parseErr) throw new Error('Invalid JSON from backend');
    return data;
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
    addKids(e, Array.prototype.slice.call(arguments, 2));
    return e;
  }
  function addKids(e, kids) {
    for (const k of kids) {
      if (k == null || k === false) continue;
      if (Array.isArray(k)) addKids(e, k);
      else if (k instanceof Node) e.appendChild(k);
      else e.appendChild(document.createTextNode(String(k)));
    }
  }

  function isNum(v) { return typeof v === 'number' && Number.isFinite(v); }
  function fmt(v, d) {
    const n = typeof v === 'number' ? v : (v == null || v === '' ? NaN : Number(v));
    return Number.isFinite(n) ? n.toFixed(d) : '—';
  }
  function fmtSigned(v, d) {
    if (!isNum(v)) return '—';
    return (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(d);
  }
  function fmtDuration(sec) {
    if (!isNum(sec) || sec < 0) return '—';
    if (sec < 90) return '~' + Math.round(sec) + ' s';
    if (sec < 5400) return '~' + Math.round(sec / 60) + ' min';
    return '~' + (sec / 3600).toFixed(1) + ' h';
  }
  function fmtClock(ts) {
    const d = ts ? new Date(ts) : new Date();
    if (isNaN(d.getTime())) return '';
    return d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  }
  function short(v, n) {
    n = n || 80;
    let s;
    if (isNum(v)) s = Math.abs(v) >= 1000 || Math.abs(v) < 0.01 ? v.toPrecision(3) : String(+v.toFixed(3));
    else if (typeof v === 'string') s = v;
    else if (typeof v === 'boolean') s = v ? 'yes' : 'no';
    else {
      try { s = JSON.stringify(v); } catch (e) { s = String(v); }
    }
    s = String(s == null ? '' : s);
    return s.length > n ? s.slice(0, n - 1) + '…' : s;
  }
  function hasPlotly() { return typeof window.Plotly !== 'undefined'; }

  function throttle(fn, ms) {
    let last = 0;
    let timer = null;
    return function () {
      const now = Date.now();
      const wait = ms - (now - last);
      if (wait <= 0) {
        last = now;
        fn();
      } else if (!timer) {
        timer = setTimeout(() => { timer = null; last = Date.now(); fn(); }, wait);
      }
    };
  }

  function hostOf(campaignId) {
    return String(campaignId || '').startsWith('vps_') ? 'vps' : 'pc';
  }

  function pulseStats(p) {
    if (!p || !Array.isArray(p.t_ns) || !Array.isArray(p.P_TW)) return { peak: null, E: null };
    const t = p.t_ns;
    const P = p.P_TW;
    const n = Math.min(t.length, P.length);
    let peak = null;
    let e = 0;
    for (let i = 0; i < n; i++) {
      const pi = Number(P[i]);
      if (Number.isFinite(pi)) peak = peak == null ? pi : Math.max(peak, pi);
      if (i + 1 < n) {
        const dt = Number(t[i + 1]) - Number(t[i]);
        const pa = Number(P[i]);
        const pb = Number(P[i + 1]);
        if (Number.isFinite(dt) && Number.isFinite(pa) && Number.isFinite(pb)) e += dt * (pa + pb) / 2;
      }
    }
    return { peak: peak, E: n > 1 ? e / 1000 : null };   // TW*ns = kJ -> MJ
  }

  function layersText(layers) {
    if (!Array.isArray(layers) || !layers.length) return 'no ablator';
    return layers.map((L) => (L && L.material ? L.material : '?') + ' ' + fmt(L && Number(L.thickness_um), 1) + ' µm').join(' → ');
  }

  function designSummary(d) {
    if (!d || typeof d !== 'object') return '—';
    const ps = pulseStats(d.pulse);
    const parts = ['R_DT ' + fmt(Number(d.dt_radius_um), 0) + ' µm', layersText(d.layers)];
    if (ps.peak != null) parts.push('peak ' + fmt(ps.peak, 0) + ' TW');
    if (ps.E != null) parts.push(fmt(ps.E, 2) + ' MJ');
    return parts.join(' · ');
  }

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
      margin: { l: 56, r: 16, t: 34, b: 44 }, showlegend: false, hovermode: 'closest'
    };
    for (const k of Object.keys(o)) if (k !== 'xaxis' && k !== 'yaxis') L[k] = o[k];
    L.xaxis = axis(o.xaxis);
    L.yaxis = axis(o.yaxis);
    return L;
  }

  function openRun(id) {
    if (!id) return;
    const o = O();
    if (typeof o.openRun === 'function') {
      try { o.openRun(id); return; } catch (e) { /* fall through to the generic route */ }
    }
    try { localStorage.setItem('optOpenRun', String(id)); } catch (e) { /* storage unavailable */ }
    window.dispatchEvent(new CustomEvent('opt:open-run', { detail: { id: String(id) } }));
    location.hash = '#results';
  }

  function toast(msg, kind) {
    const box = document.getElementById('toasts');
    if (!box) return;
    const t = h('div', { class: 'toast ' + (kind || 'err'), role: 'status' }, String(msg));
    box.appendChild(t);
    setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 400); }, 5000);
  }

  // ------------------------------------------------------------------ state
  const S = {
    built: false,
    visible: false,
    lastBase: null,
    // SSE
    es: null, esBase: null, esState: 'closed', esRetry: null,
    // agent
    planId: null, plan: null, planToken: 0, planTimer: null, planStart: 0,
    approveAt: 0, planDesignIds: new Set(), bestBefore: null, liveRuns: new Map(),
    planBusy: false, approveBusy: false, logs: [],
    // chat
    chat: [], chatBusy: false,
    // compute
    compute: null, computeAt: 0, computeTimer: null, hostActive: {}, hostSse: {},
    // convergence
    campaigns: [], campaignsAt: 0, campSel: null, campRuns: new Map(), compare: true,
    convToken: 0, convDirty: false
  };
  const E = {};

  // ------------------------------------------------------------------ offline banner + SSE status
  function setOffline(off) {
    if (!E.offline) return;
    E.offline.hidden = !off;
  }

  function renderSse() {
    if (!E.sse) return;
    const st = S.esState;
    const color = st === 'live' ? '#3ecf8e' : (st === 'reconnecting' ? '#f5b941' : '#e5484d');
    E.sseDot.style.background = color;
    E.sseDot.style.boxShadow = st === 'live' ? '0 0 6px ' + color : 'none';
    E.sseTxt.textContent = st === 'live' ? 'live events' : (st === 'reconnecting' ? 'reconnecting…' : 'events offline');
    E.sse.title = 'SSE ' + base() + '/api/events';
  }

  function openSSE() {
    closeSSE();
    if (typeof window.EventSource === 'undefined') { S.esState = 'closed'; renderSse(); return; }
    const b = base();
    S.esBase = b;
    let es;
    try { es = new EventSource(b + '/api/events'); } catch (e) {
      S.esState = 'closed';
      renderSse();
      scheduleSseRetry();
      return;
    }
    S.es = es;
    S.esState = 'reconnecting';
    renderSse();
    es.onopen = () => {
      if (S.es !== es) return;
      S.esState = 'live';
      renderSse();
    };
    es.onerror = () => {
      if (S.es !== es) return;
      if (es.readyState === 2) {
        S.esState = 'closed';
        renderSse();
        scheduleSseRetry();
      } else {
        S.esState = 'reconnecting';
        renderSse();
      }
    };
    es.onmessage = (ev) => {
      if (S.es !== es) return;
      let m;
      try { m = JSON.parse(ev.data); } catch (e) { return; }
      if (!m || typeof m !== 'object') return;
      handleEvent(m.type, m.payload);
    };
  }
  function closeSSE() {
    clearTimeout(S.esRetry);
    if (S.es) {
      try { S.es.close(); } catch (e) { /* already closed */ }
    }
    S.es = null;
  }
  function scheduleSseRetry() {
    clearTimeout(S.esRetry);
    S.esRetry = setTimeout(openSSE, 5000);
  }

  function handleEvent(type, payload) {
    if (!payload || typeof payload !== 'object') return;
    if (type === 'run') onRunEvent(payload);
    else if (type === 'plan') {
      if (payload.plan_id && payload.plan_id === S.planId) setPlan(payload);
    } else if (type === 'campaign') onCampaignEvent(payload);
    else if (type === 'log') addLog(payload);
  }

  // ------------------------------------------------------------------ build UI
  function build(root) {
    const hasWrap = !!root.closest('.wrap');
    const C = hasWrap ? root : h('div', { class: 'wrap' });
    root.replaceChildren();
    if (!hasWrap) root.appendChild(C);

    // header
    E.sseDot = h('span', { class: 'opt-sse-dot', style: 'display:inline-block;width:9px;height:9px;border-radius:50%;background:#e5484d;margin-right:6px;vertical-align:middle' });
    E.sseTxt = h('span', { class: 'opt-sse-txt muted' }, 'events offline');
    E.sse = h('div', { class: 'opt-sse', style: 'font-size:13px;white-space:nowrap' }, E.sseDot, E.sseTxt);
    C.appendChild(h('div', { class: 'section-head' },
      h('div', null,
        h('div', { class: 'eyebrow' }, 'Human-in-the-loop optimiser'),
        h('h2', { class: 'big-title' }, 'Agent'),
        h('p', { class: 'lede muted' },
          'Ask a design question. The AI turns it into a plan of MULTI runs, you approve it, and MULTI scores every design. ' +
          'The LLM never scores: it plans, explains and flags.')),
      E.sse));

    E.offline = h('div', { class: 'msg err opt-offline', hidden: true, style: 'margin-bottom:16px' }, OFFLINE_MSG);
    C.appendChild(E.offline);

    const grid = h('div', { class: 'opt-agent-grid',
      style: 'display:grid;grid-template-columns:repeat(auto-fit,minmax(min(440px,100%),1fr));gap:20px;align-items:start;margin-bottom:28px' });
    grid.appendChild(buildAgentCard());
    grid.appendChild(buildChatCard());
    C.appendChild(grid);

    C.appendChild(buildCompute());
    C.appendChild(buildConvergence());
    S.built = true;
  }

  function buildAgentCard() {
    E.agText = h('textarea', { id: 'opt-ag-text', rows: '3', maxlength: '2000',
      placeholder: 'e.g. Does a thicker C outer layer help at 351 nm?' });
    E.agWl = h('select', { id: 'opt-ag-wl', 'aria-label': 'Wavelength' },
      WLS.map((w) => h('option', { value: String(w) }, w + ' nm · ' + BUDGET[w].toFixed(1) + ' MJ')));
    E.agPlanBtn = h('button', { class: 'btn primary', type: 'button' }, 'Plan runs');
    E.agResetBtn = h('button', { class: 'btn ghost', type: 'button' }, 'New question');
    E.agSteps = h('ol', { class: 'opt-steps stepper' });
    E.agStatus = h('p', { class: 'opt-status muted', style: 'min-height:1.3em;margin:8px 0' });
    E.agPlan = h('div', { class: 'opt-plan' });
    E.agLive = h('div', { class: 'opt-live' });
    E.agVerdict = h('div', { class: 'opt-verdict' });
    E.agLog = h('div', { class: 'opt-log mono',
      style: 'max-height:180px;overflow:auto;font-size:12px;line-height:1.45;padding:8px;background:#000;color:' + ICE + ';border-radius:8px' });

    const examples = h('div', { class: 'opt-examples', style: 'display:flex;flex-wrap:wrap;gap:6px;margin:8px 0' },
      AGENT_EXAMPLES.map((q) => {
        const b = h('button', { type: 'button', class: 'btn ghost small opt-chip-btn' }, q);
        b.addEventListener('click', () => {
          E.agText.value = q;
          const m = q.match(/\b(351|527|1053)\b/);
          if (m) E.agWl.value = m[1];
          E.agText.focus();
        });
        return b;
      }));

    E.agPlanBtn.addEventListener('click', submitPlan);
    E.agResetBtn.addEventListener('click', resetAgent);
    E.agText.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); submitPlan(); }
    });

    return h('div', { class: 'card opt-agent-card' },
      h('div', { class: 'card-head' },
        h('h3', { class: 'card-title' }, 'Ask the agent'),
        h('span', { class: 'muted' }, 'question → plan → approve → MULTI runs → verdict')),
      E.agSteps,
      h('label', { class: 'field grow' }, h('span', { class: 'flabel' }, 'Design question'), E.agText),
      h('div', { class: 'opt-ag-row', style: 'display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end;margin-top:8px' },
        h('label', { class: 'field' }, h('span', { class: 'flabel' }, 'Wavelength'), E.agWl),
        E.agPlanBtn, E.agResetBtn),
      examples,
      E.agStatus,
      E.agPlan,
      E.agLive,
      E.agVerdict,
      h('details', { class: 'opt-log-wrap', style: 'margin-top:14px' },
        h('summary', { class: 'muted', style: 'cursor:pointer' }, 'Agent and backend log (live)'),
        E.agLog));
  }

  function buildChatCard() {
    E.chatBox = h('div', { class: 'opt-chat-msgs', role: 'log', 'aria-live': 'polite',
      style: 'max-height:440px;min-height:160px;overflow:auto;display:flex;flex-direction:column;gap:10px;padding:4px 2px;margin-bottom:10px' });
    E.chatInput = h('textarea', { rows: '2', maxlength: '2000', placeholder: 'Ask about the physics or our results…' });
    E.chatSend = h('button', { class: 'btn primary', type: 'button' }, 'Ask');
    E.chatClear = h('button', { class: 'btn ghost small', type: 'button' }, 'Clear');
    E.chatSugg = h('div', { class: 'opt-examples', style: 'display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px' },
      CHAT_EXAMPLES.map((q) => {
        const b = h('button', { type: 'button', class: 'btn ghost small opt-chip-btn' }, q);
        b.addEventListener('click', () => { E.chatInput.value = q; sendChat(); });
        return b;
      }));
    E.chatSend.addEventListener('click', sendChat);
    E.chatClear.addEventListener('click', () => { S.chat = []; renderChat(); });
    E.chatInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendChat(); }
    });
    const card = h('div', { class: 'card opt-chat-card' },
      h('div', { class: 'card-head' },
        h('h3', { class: 'card-title' }, 'Ask the physicist'),
        h('span', { class: 'muted' }, 'grounded in our run data · via backend')),
      E.chatBox,
      E.chatSugg,
      h('div', { class: 'opt-chat-form', style: 'display:flex;gap:8px;align-items:flex-end' },
        h('label', { class: 'field grow', style: 'flex:1' }, h('span', { class: 'flabel' }, 'Question'), E.chatInput),
        h('div', { style: 'display:flex;flex-direction:column;gap:6px' }, E.chatSend, E.chatClear)));
    renderChat();
    return card;
  }

  function buildCompute() {
    E.hosts = h('div', { class: 'opt-hosts',
      style: 'display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:16px' });
    E.computeMeta = h('span', { class: 'muted opt-compute-meta' }, 'polled every 10 s');
    return h('div', { class: 'opt-compute', style: 'margin-bottom:28px' },
      h('div', { class: 'card-head', style: 'display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:10px' },
        h('h3', { class: 'card-title' }, 'Compute pool'), E.computeMeta),
      E.hosts);
  }

  function buildConvergence() {
    E.convSel = h('select', { class: 'opt-conv-sel', 'aria-label': 'Campaign' });
    E.convCmp = h('input', { type: 'checkbox', checked: true });
    E.convStats = h('div', { class: 'chips opt-conv-stats', style: 'margin:10px 0' });
    E.convPlot = h('div', { id: 'opt-conv-plot', class: 'plot opt-conv-plot', style: 'height:380px' });
    E.convEmpty = h('div', { class: 'anim-empty opt-conv-empty' }, 'Loading campaigns…');
    E.convSel.addEventListener('change', () => { S.campSel = E.convSel.value; renderConv(); });
    E.convCmp.addEventListener('change', () => { S.compare = E.convCmp.checked; renderConv(); });
    return h('div', { class: 'panel-dark opt-conv', style: 'margin-bottom:28px' },
      h('div', { class: 'panel-title' }, 'Optimiser story · best-so-far ρR vs evaluations'),
      h('div', { class: 'opt-conv-controls', style: 'display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin:10px 0' },
        h('label', { class: 'field', style: 'min-width:280px;flex:1' }, h('span', { class: 'flabel' }, 'Campaign'), E.convSel),
        h('label', { class: 'check dark' }, E.convCmp, ' compare with the other strategy (CMA-ES vs random) at the same λ')),
      E.convStats,
      E.convEmpty,
      E.convPlot,
      h('p', { class: 'muted', style: 'font-size:12px;margin-top:8px' },
        'Each dot is one MULTI evaluation; the line is the cumulative maximum. Static figures for the deck are in docs/figs/.'));
  }

  // ------------------------------------------------------------------ agent
  function stage() {
    const p = S.plan;
    if (!S.planId) return 0;
    if (!p) return 1;
    if (p.status === 'planned') return 2;
    if (p.status === 'running') return 3;
    if (p.status === 'done') return 4;
    return 1;
  }

  function renderSteps() {
    const names = ['Question', 'AI plans', 'Human approves', 'MULTI runs', 'Verdict'];
    const st = stage();
    E.agSteps.replaceChildren();
    names.forEach((n, i) => {
      let cls = 'step';
      const done = i < st || (st === 4 && S.plan && S.plan.verdict);
      if (done) cls += ' done';
      else if (i === st) cls += ' active';
      E.agSteps.appendChild(h('li', { class: cls }, h('span', { class: 'step-dot' }), h('span', { class: 'step-label' }, n)));
    });
  }

  function setStatus(text, kind) {
    E.agStatus.replaceChildren();
    if (!text) return;
    if (kind === 'busy') E.agStatus.appendChild(h('span', { class: 'spinner small', 'aria-hidden': 'true', style: 'margin-right:8px' }));
    E.agStatus.appendChild(h('span', { class: kind === 'err' ? 'opt-err' : '', style: kind === 'err' ? 'color:#e5484d' : null }, text));
  }

  function resetAgent() {
    S.planToken++;
    clearTimeout(S.planTimer);
    S.planId = null;
    S.plan = null;
    S.approveAt = 0;
    S.planDesignIds = new Set();
    S.liveRuns = new Map();
    S.bestBefore = null;
    S.planBusy = false;
    S.approveBusy = false;
    try { sessionStorage.removeItem(PLAN_STORE); } catch (e) { /* ignore */ }
    E.agPlanBtn.disabled = false;
    setStatus('');
    renderAgent();
  }

  async function fetchBestBefore(wl) {
    try {
      const lb = await req('/api/leaderboard?n=1');
      const rows = lb && (lb[String(wl)] || lb[wl]);
      const v = Array.isArray(rows) && rows[0] ? Number(rows[0].rhoR_gcm2) : NaN;
      if (Number.isFinite(v)) S.bestBefore = v;
    } catch (e) {
      /* the delta column simply stays empty */
    }
    renderLive();
    renderVerdict();
  }

  async function submitPlan() {
    if (S.planBusy) return;
    const text = E.agText.value.trim();
    if (!text) { setStatus('Write a design question first.', 'err'); E.agText.focus(); return; }
    const wl = Number(E.agWl.value) || 351;
    resetAgent();
    S.planBusy = true;
    E.agPlanBtn.disabled = true;
    setStatus('Sending the question to the planner…', 'busy');
    try {
      const r = await req('/api/agent', { body: { text: text, wavelength_nm: wl, mode: 'plan' } });
      if (!r || !r.plan_id) throw new Error('backend returned no plan_id');
      S.planId = String(r.plan_id);
      S.planStart = Date.now();
      try { sessionStorage.setItem(PLAN_STORE, S.planId); } catch (e) { /* ignore */ }
      setStatus('The AI is drafting a plan (LLM + rule checks). Nothing runs until you approve.', 'busy');
      renderAgent();
      fetchBestBefore(wl);
      const token = ++S.planToken;
      S.planTimer = setTimeout(() => pollPlan(token), 1200);
    } catch (e) {
      S.planBusy = false;
      E.agPlanBtn.disabled = false;
      setStatus(e.offline ? OFFLINE_MSG : 'Planning failed: ' + e.message, 'err');
      renderAgent();
    }
  }

  async function pollPlan(token) {
    if (token !== S.planToken || !S.planId) return;
    let next = 1500;
    try {
      const p = await req('/api/agent/plan/' + encodeURIComponent(S.planId));
      if (token !== S.planToken) return;
      setPlan(p);
    } catch (e) {
      if (token !== S.planToken) return;
      if (e.status === 404 && !S.plan) {
        if (Date.now() - S.planStart > PLAN_TIMEOUT_MS) {
          S.planBusy = false;
          E.agPlanBtn.disabled = false;
          setStatus('The planner did not answer within 4 minutes. Check the log below, or ask again.', 'err');
          renderAgent();
          return;
        }
      } else if (e.status === 404) {
        setStatus('This plan is no longer on the backend (was the server restarted?).', 'err');
        return;
      } else {
        setStatus((e.offline ? OFFLINE_MSG : 'Connection problem: ' + e.message) + ' (retrying…)', 'err');
        next = 4000;
      }
    }
    const p = S.plan;
    if (!p) {
      S.planTimer = setTimeout(() => pollPlan(token), next);
      return;
    }
    if (p.status === 'running') {
      await fetchRecentRuns();
      if (token !== S.planToken) return;
      S.planTimer = setTimeout(() => pollPlan(token), 3000);
    } else if (p.status === 'done') {
      await fetchRecentRuns();
    }
    // 'planned': wait for the human; SSE delivers further plan updates
  }

  function setPlan(p) {
    if (!p || typeof p !== 'object') return;
    if (S.planId && p.plan_id && p.plan_id !== S.planId) return;
    const prev = S.plan;
    S.plan = p;
    S.planBusy = false;
    E.agPlanBtn.disabled = false;
    const ids = new Set();
    for (const it of (Array.isArray(p.items) ? p.items : [])) {
      if (it && it.design && it.design.id) ids.add(String(it.design.id));
    }
    S.planDesignIds = ids;
    if (p.status === 'planned') setStatus('Plan ready. Review it and press Approve to launch the runs.');
    else if (p.status === 'running') {
      if (!S.approveAt) S.approveAt = Date.now();
      setStatus('Runs in progress. Live updates stream over SSE.', 'busy');
    } else if (p.status === 'done') {
      setStatus(p.verdict ? 'Done. MULTI has scored every design.' : 'Runs finished. Waiting for the verdict…', p.verdict ? '' : 'busy');
      if (!p.verdict) {
        const token = S.planToken;
        clearTimeout(S.planTimer);
        S.planTimer = setTimeout(() => pollPlan(token), 3000);
      }
    }
    if (!prev || prev.status !== p.status || prev.verdict !== p.verdict || (prev.items || []).length !== (p.items || []).length) {
      renderAgent();
    } else {
      renderSteps();
    }
  }

  async function approvePlan() {
    const p = S.plan;
    if (!p || S.approveBusy || p.status !== 'planned') return;
    S.approveBusy = true;
    renderPlan();
    try {
      await req('/api/agent/approve', { body: { plan_id: p.plan_id } });
      S.approveAt = Date.now();
      S.liveRuns = new Map();
      p.status = 'running';
      setStatus('Approved. Launching MULTI runs…', 'busy');
      renderAgent();
      const token = ++S.planToken;
      clearTimeout(S.planTimer);
      S.planTimer = setTimeout(() => pollPlan(token), 1500);
    } catch (e) {
      if (e.status === 409) {
        setStatus('The plan has already been approved.', '');
        const token = ++S.planToken;
        pollPlan(token);
      } else {
        setStatus(e.offline ? OFFLINE_MSG : 'Approve failed: ' + e.message, 'err');
      }
    } finally {
      S.approveBusy = false;
      renderPlan();
    }
  }

  function matchesPlan(run) {
    if (!S.plan || !S.approveAt || !run) return false;
    if (run.design_id && S.planDesignIds.has(String(run.design_id))) return true;
    if (run.design && run.design.id && S.planDesignIds.has(String(run.design.id))) return true;
    if (run.campaign_id) return false;
    const t = Date.parse(run.created_at);
    return Number.isFinite(t) && t >= S.approveAt - 30000;
  }

  async function fetchRecentRuns() {
    try {
      const rows = await req('/api/runs?limit=40');
      if (!Array.isArray(rows)) return;
      let changed = false;
      for (const r of rows) {
        if (r && r.id && matchesPlan(r)) {
          const old = S.liveRuns.get(r.id);
          if (!old || old.status !== r.status || old.rhoR_gcm2 !== r.rhoR_gcm2) changed = true;
          S.liveRuns.set(r.id, Object.assign({}, old || {}, r));
        }
      }
      if (changed) { renderLive(); renderVerdict(); }
    } catch (e) {
      /* SSE remains the primary channel */
    }
  }

  const liveThrottled = throttle(() => { renderLive(); renderVerdict(); }, 400);

  function onRunEvent(run) {
    if (!run.id) return;
    const host = hostOf(run.campaign_id);
    S.hostActive[host] = Date.now();
    if (run.status === 'done') S.hostSse[host] = (S.hostSse[host] || 0) + 1;
    if (matchesPlan(run)) {
      S.liveRuns.set(run.id, Object.assign({}, S.liveRuns.get(run.id) || {}, run));
      liveThrottled();
    }
  }

  function renderAgent() {
    renderSteps();
    renderPlan();
    renderLive();
    renderVerdict();
  }

  function renderPlan() {
    const box = E.agPlan;
    box.replaceChildren();
    const p = S.plan;
    if (!p) return;
    const items = Array.isArray(p.items) ? p.items : [];
    const nValid = items.filter((it) => it && it.valid).length;
    const wl = Number(p.wavelength_nm);
    const chip = (k, v) => h('div', { class: 'chip' }, h('span', { class: 'chip-k' }, k), h('span', { class: 'chip-v' }, v));

    const statusBadge = h('span', {
      class: 'badge ' + (p.status === 'done' ? 'ok' : (p.status === 'running' ? 'running' : 'wl'))
    }, p.status || 'planned');

    const tbody = h('tbody');
    items.forEach((it, i) => {
      if (!it || typeof it !== 'object') return;
      const args = it.args && typeof it.args === 'object' ? it.args : {};
      let change;
      if (it.kind === 'design') {
        const rat = args.rationale || (it.design && it.design.rationale);
        change = 'LLM design' + (rat ? ': ' + short(rat, 220) : '');
      } else {
        const ents = Object.entries(args).slice(0, 8).map(([k, v]) => k + ' ' + short(v, 40));
        change = ents.length ? ents.join(', ') : (it.design && it.design.rationale ? short(it.design.rationale, 220) : 'variation');
      }
      tbody.appendChild(h('tr', { class: it.valid ? 'valid' : 'invalid' },
        h('td', { class: 'rank' }, String(i + 1)),
        h('td', null, it.kind || '—'),
        h('td', { style: 'max-width:280px' }, change),
        h('td', { class: 'mono', style: 'font-size:12px' }, designSummary(it.design)),
        h('td', null, it.valid
          ? h('span', { class: 'badge ok' }, 'valid')
          : h('span', { class: 'badge bad', title: it.reason || '' }, 'rejected' + (it.reason ? ': ' + short(it.reason, 60) : '')))));
    });

    const approve = h('button', { class: 'btn primary', type: 'button',
      disabled: p.status !== 'planned' || nValid === 0 || S.approveBusy }, S.approveBusy ? 'Approving…' : 'Approve and run ' + nValid + ' design' + (nValid === 1 ? '' : 's'));
    approve.addEventListener('click', approvePlan);
    const discard = h('button', { class: 'btn ghost', type: 'button', disabled: p.status !== 'planned' }, 'Discard');
    discard.addEventListener('click', resetAgent);

    box.appendChild(h('div', { class: 'panel-dark opt-plan-card', style: 'margin-top:10px' },
      h('div', { class: 'panel-title', style: 'display:flex;gap:10px;align-items:center;flex-wrap:wrap' },
        h('span', null, 'Plan'), h('span', { class: 'mono muted', style: 'font-size:12px' }, p.plan_id || ''), statusBadge),
      p.text ? h('p', { style: 'margin:6px 0 10px;color:' + ICE }, '“' + p.text + '”') : null,
      h('div', { class: 'chips', style: 'margin-bottom:10px' },
        chip('wavelength', isNum(wl) ? wl + ' nm' : '—'),
        chip('runs', String(isNum(Number(p.n_runs)) ? p.n_runs : nValid)),
        chip('valid / proposed', nValid + ' / ' + items.length),
        chip('est. time', fmtDuration(Number(p.est_seconds))),
        chip('current best', S.bestBefore != null ? fmt(S.bestBefore, 3) + ' g/cm²' : '—')),
      p.hypothesis ? h('div', { class: 'opt-hyp', style: 'margin-bottom:10px' },
        h('div', { class: 'ai-label' }, 'Hypothesis'),
        h('p', { style: 'white-space:pre-wrap;margin:4px 0;color:' + ICE }, String(p.hypothesis))) : null,
      items.length ? h('div', { class: 'table-wrap' },
        h('table', { class: 'lb opt-plan-table' },
          h('thead', null, h('tr', null, h('th', null, '#'), h('th', null, 'Kind'), h('th', null, 'Change'),
            h('th', null, 'Design (rule-checked)'), h('th', null, 'Check'))),
          tbody)) : h('p', { class: 'muted' }, 'The planner proposed no designs.'),
      p.status === 'planned' ? h('div', { style: 'display:flex;gap:10px;align-items:center;margin-top:12px;flex-wrap:wrap' },
        approve, discard,
        h('span', { class: 'muted', style: 'font-size:12px' }, 'Nothing runs until a human approves. MULTI does the scoring.')) : null));
  }

  function renderLive() {
    const box = E.agLive;
    box.replaceChildren();
    const p = S.plan;
    if (!p || (p.status === 'planned' && !S.liveRuns.size) || !S.approveAt && !S.liveRuns.size) return;
    const runs = Array.from(S.liveRuns.values()).sort((a, b) => String(a.created_at || '').localeCompare(String(b.created_at || '')));
    const expected = isNum(Number(p.n_runs)) ? Number(p.n_runs) : runs.length;
    const nDone = runs.filter((r) => r.status === 'done').length;
    const nFail = runs.filter((r) => r.status === 'failed' || r.status === 'invalid').length;

    const tbody = h('tbody');
    for (const r of runs) {
      const prog = r.status === 'done' ? 1 : (isNum(r.progress) ? r.progress : 0);
      const v = isNum(r.rhoR_gcm2) ? r.rhoR_gcm2 : null;
      const delta = v != null && S.bestBefore != null ? v - S.bestBefore : null;
      const statusCell = h('td', { class: 'status' },
        r.status === 'running' || r.status === 'queued' ? h('span', { class: 'spinner small', 'aria-hidden': 'true' }) : null,
        h('span', { class: 'status-txt' }, r.status || '—'),
        r.status === 'running' || r.status === 'queued'
          ? h('span', { class: 'opt-prog', style: 'display:inline-block;width:70px;height:5px;background:#333;border-radius:3px;margin-left:8px;vertical-align:middle;overflow:hidden' },
            h('span', { style: 'display:block;height:100%;width:' + Math.round(prog * 100) + '%;background:' + ORANGE }))
          : null,
        r.error ? h('div', { class: 'muted', style: 'font-size:11px' }, short(r.error, 90)) : null);
      const open = h('button', { class: 'btn ghost small', type: 'button', disabled: r.status !== 'done' }, 'Implosion');
      open.addEventListener('click', () => openRun(r.id));
      tbody.appendChild(h('tr', { class: r.status === 'done' ? 'valid' : (r.status === 'failed' || r.status === 'invalid' ? 'failed invalid' : 'running') },
        h('td', { class: 'mono', style: 'font-size:12px' }, r.id),
        h('td', { class: 'mono', style: 'font-size:12px' }, designSummary(r.design)),
        statusCell,
        h('td', { class: 'score' }, v != null ? fmt(v, 3) : '—'),
        h('td', { style: delta == null ? null : 'color:' + (delta > 0 ? '#3ecf8e' : '#e5484d') }, fmtSigned(delta, 3)),
        h('td', null, open)));
    }

    box.appendChild(h('div', { class: 'opt-live-card', style: 'margin-top:14px' },
      h('div', { class: 'ai-label' }, 'Live runs · ' + nDone + ' done' + (nFail ? ' · ' + nFail + ' failed' : '') + ' / ' + expected),
      runs.length ? h('div', { class: 'table-wrap' },
        h('table', { class: 'lb opt-live-table' },
          h('thead', null, h('tr', null, h('th', null, 'Run'), h('th', null, 'Design'), h('th', null, 'Status'),
            h('th', null, 'ρR ', h('em', null, 'g/cm²')), h('th', null, 'Δ vs best'), h('th', null, ''))),
          tbody))
        : h('p', { class: 'muted' }, 'Waiting for the first run events…')));
  }

  function renderVerdict() {
    const box = E.agVerdict;
    box.replaceChildren();
    const p = S.plan;
    if (!p || p.status === 'planned') return;
    const runs = Array.from(S.liveRuns.values()).filter((r) => r.status === 'done' && isNum(r.rhoR_gcm2));
    let best = null;
    for (const r of runs) if (!best || r.rhoR_gcm2 > best.rhoR_gcm2) best = r;
    const summary = best
      ? 'Best of this batch: ' + fmt(best.rhoR_gcm2, 3) + ' g/cm²' +
        (S.bestBefore != null ? ' (' + fmtSigned(best.rhoR_gcm2 - S.bestBefore, 3) + ' vs previous best ' + fmt(S.bestBefore, 3) + ')' : '')
      : null;
    if (!p.verdict && !summary) return;
    let openBest = null;
    if (best) {
      openBest = h('button', { class: 'btn small', type: 'button' }, 'Open best implosion');
      openBest.addEventListener('click', () => openRun(best.id));
    }
    const improved = best && S.bestBefore != null && best.rhoR_gcm2 > S.bestBefore;
    box.appendChild(h('div', { class: 'card opt-verdict-card',
      style: 'margin-top:14px;border-left:4px solid ' + (improved ? '#3ecf8e' : ORANGE) },
      h('div', { class: 'ai-label' }, 'Verdict'),
      p.verdict ? h('p', { style: 'white-space:pre-wrap;margin:6px 0' }, String(p.verdict))
        : h('p', { class: 'muted', style: 'margin:6px 0' }, p.status === 'done' ? 'Waiting for the verdict…' : 'The verdict follows when all runs are scored.'),
      summary ? h('p', { class: 'mono', style: 'font-size:13px;margin:6px 0' }, summary) : null,
      openBest,
      h('p', { class: 'muted', style: 'font-size:12px;margin-top:6px' }, 'Every ρR here was computed by MULTI; the AI only wrote the plan and the explanation.')));
  }

  function addLog(pl) {
    S.logs.push({ level: pl.level || 'info', msg: String(pl.msg == null ? '' : pl.msg), ts: pl.ts || new Date().toISOString() });
    if (S.logs.length > 80) S.logs.splice(0, S.logs.length - 80);
    if (!E.agLog) return;
    const color = pl.level === 'error' ? '#e5484d' : (pl.level === 'warn' ? '#f5b941' : ICE);
    const row = h('div', { style: 'color:' + color },
      h('span', { style: 'color:' + STEEL }, fmtClock(pl.ts) + ' '),
      (pl.level && pl.level !== 'info' ? '[' + pl.level + '] ' : '') + String(pl.msg == null ? '' : pl.msg));
    const atBottom = E.agLog.scrollTop + E.agLog.clientHeight >= E.agLog.scrollHeight - 4;
    E.agLog.appendChild(row);
    while (E.agLog.childNodes.length > 80) E.agLog.removeChild(E.agLog.firstChild);
    if (atBottom) E.agLog.scrollTop = E.agLog.scrollHeight;
  }

  async function restorePlan() {
    let id = null;
    try { id = sessionStorage.getItem(PLAN_STORE); } catch (e) { id = null; }
    if (!id) return;
    S.planId = id;
    S.planStart = Date.now();
    try {
      const p = await req('/api/agent/plan/' + encodeURIComponent(id));
      if (S.planId !== id) return;
      if (p && p.status === 'running') S.approveAt = Date.now() - 15 * 60000;
      setPlan(p);
      if (p && p.wavelength_nm) {
        E.agWl.value = String(p.wavelength_nm);
        fetchBestBefore(p.wavelength_nm);
      }
      if (p && p.text) E.agText.value = String(p.text);
      if (p && (p.status === 'running' || p.status === 'done')) {
        const token = ++S.planToken;
        pollPlan(token);
      }
    } catch (e) {
      S.planId = null;
      try { sessionStorage.removeItem(PLAN_STORE); } catch (x) { /* ignore */ }
      renderAgent();
    }
  }

  // ------------------------------------------------------------------ chat
  function renderChat() {
    const box = E.chatBox;
    box.replaceChildren();
    if (!S.chat.length && !S.chatBusy) {
      box.appendChild(h('p', { class: 'muted' },
        'Ask why a design wins, what a run shows, or which runs look suspicious. Answers are grounded in our MULTI run data; the key stays on the backend.'));
    }
    for (const m of S.chat) {
      const user = m.role === 'user';
      box.appendChild(h('div', { class: 'opt-chat-msg ' + (user ? 'user' : 'assistant') + (m.error ? ' error' : ''),
        style: 'max-width:92%;padding:8px 12px;border-radius:12px;white-space:pre-wrap;line-height:1.45;' +
          (user ? 'align-self:flex-end;background:' + ORANGE + ';color:#fff'
            : 'align-self:flex-start;background:#111;color:' + (m.error ? '#ffb4a8' : ICE)) },
        h('div', { style: 'font-size:11px;opacity:.75;margin-bottom:2px' }, user ? 'You' : (m.error ? 'Error' : 'Physicist')),
        m.content));
    }
    if (S.chatBusy) {
      box.appendChild(h('div', { class: 'opt-chat-msg assistant muted', style: 'align-self:flex-start' },
        h('span', { class: 'spinner small', 'aria-hidden': 'true', style: 'margin-right:8px' }), 'Thinking…'));
    }
    box.scrollTop = box.scrollHeight;
    E.chatSend.disabled = S.chatBusy;
  }

  async function sendChat() {
    if (S.chatBusy) return;
    const q = E.chatInput.value.trim();
    if (!q) return;
    const history = S.chat.filter((m) => !m.error).slice(-8).map((m) => ({ role: m.role, content: m.content }));
    S.chat.push({ role: 'user', content: q });
    E.chatInput.value = '';
    S.chatBusy = true;
    renderChat();
    try {
      const r = await req('/api/chat', { body: { question: q.slice(0, 2000), history: history } });
      const ans = r && typeof r.answer === 'string' ? r.answer : '(no answer)';
      S.chat.push({ role: 'assistant', content: ans });
    } catch (e) {
      let msg;
      if (e.offline) msg = OFFLINE_MSG;
      else if (e.status === 503) msg = 'The backend has no OPENAI_API_KEY configured, so chat is disabled. Keys never live in the browser.';
      else if (e.status === 502) msg = 'The LLM call failed on the backend. Try again.';
      else msg = 'Chat failed: ' + e.message;
      S.chat.push({ role: 'assistant', content: msg, error: true });
    } finally {
      S.chatBusy = false;
      renderChat();
    }
  }

  // ------------------------------------------------------------------ compute pool
  async function refreshCompute() {
    try {
      const d = await req('/api/compute');
      S.compute = d && typeof d === 'object' ? d : null;
      S.computeAt = Date.now();
      renderCompute();
    } catch (e) {
      if (!S.compute) {
        E.hosts.replaceChildren(h('div', { class: 'msg err' }, e.offline ? OFFLINE_MSG : 'Compute pool: ' + e.message));
      }
      E.computeMeta.textContent = 'last update failed · retrying every 10 s';
    }
  }

  function renderCompute() {
    const d = S.compute;
    E.hosts.replaceChildren();
    if (!d) { E.hosts.appendChild(h('p', { class: 'muted' }, 'Loading…')); return; }
    const keys = HOST_ORDER.filter((k) => d[k]).concat(Object.keys(d).filter((k) => !HOST_ORDER.includes(k)));
    let total = 0;
    for (const k of keys) total += Number(d[k] && d[k].runs) || 0;
    const bestAll = {};
    for (const k of keys) {
      const b = (d[k] && d[k].best) || {};
      for (const wl of WLS) {
        const v = Number(b[wl] != null ? b[wl] : b[String(wl)]);
        if (Number.isFinite(v) && (bestAll[wl] == null || v > bestAll[wl])) bestAll[wl] = v;
      }
    }
    for (const k of keys) {
      const host = d[k] || {};
      const runs = Number(host.runs) || 0;
      const workers = Math.max(0, Math.min(32, Math.round(Number(host.workers) || 0)));
      const active = S.hostActive[k] && Date.now() - S.hostActive[k] < 90000;
      const share = total > 0 ? runs / total : 0;
      const dots = h('div', { class: 'opt-workers', style: 'display:flex;gap:5px;margin:6px 0 10px' });
      for (let i = 0; i < workers; i++) {
        dots.appendChild(h('span', { class: 'opt-worker', title: 'worker ' + (i + 1),
          style: 'width:12px;height:12px;border-radius:3px;background:' + (active ? ORANGE : '#333') + ';border:1px solid #555' }));
      }
      const best = host.best || {};
      const bestRows = h('div', { class: 'opt-host-best' }, WLS.map((wl) => {
        const v = Number(best[wl] != null ? best[wl] : best[String(wl)]);
        const ok = Number.isFinite(v) && v > 0;
        const top = ok && bestAll[wl] != null && v >= bestAll[wl];
        const frac = ok && bestAll[wl] ? v / bestAll[wl] : 0;
        return h('div', { style: 'display:grid;grid-template-columns:64px 1fr 64px;gap:8px;align-items:center;margin:3px 0;font-size:13px' },
          h('span', { style: 'color:' + STEEL }, wl + ' nm'),
          h('span', { style: 'height:6px;background:#222;border-radius:3px;overflow:hidden' },
            h('span', { style: 'display:block;height:100%;width:' + Math.round(frac * 100) + '%;background:' + (top ? ORANGE : TEAL) })),
          h('span', { class: 'mono', style: 'text-align:right;color:' + (top ? ORANGE : ICE) }, ok ? fmt(v, 3) : '—'));
      }));
      E.hosts.appendChild(h('div', { class: 'panel-dark opt-host' },
        h('div', { class: 'panel-title', style: 'display:flex;justify-content:space-between;gap:8px;align-items:center' },
          h('span', null, host.name || k.toUpperCase()),
          h('span', { class: 'badge ' + (active ? 'running' : 'muted') }, active ? 'active' : 'idle')),
        h('div', { class: 'muted', style: 'font-size:12px' }, workers + ' MULTI worker' + (workers === 1 ? '' : 's') +
          (S.hostSse[k] ? ' · ' + S.hostSse[k] + ' finished since page load' : '')),
        dots,
        h('div', { style: 'display:flex;align-items:baseline;gap:8px' },
          h('span', { style: 'font-size:34px;font-weight:600;color:#fff' }, runs.toLocaleString()),
          h('span', { class: 'muted' }, 'runs · ' + Math.round(share * 100) + '% of pool')),
        h('div', { style: 'height:4px;background:#222;border-radius:2px;margin:6px 0 12px;overflow:hidden' },
          h('span', { style: 'display:block;height:100%;width:' + Math.round(share * 100) + '%;background:' + VIOLET })),
        h('div', { class: 'ai-label', style: 'margin-bottom:4px' }, 'Best ρR found here (g/cm²)'),
        bestRows));
    }
    E.computeMeta.textContent = total.toLocaleString() + ' runs in total · updated ' + fmtClock(S.computeAt) + ' · polled every 10 s';
  }

  // ------------------------------------------------------------------ convergence
  function campFinal(c) {
    const b = Array.isArray(c.best_so_far) ? c.best_so_far : [];
    return b.length ? Number(b[b.length - 1]) || 0 : 0;
  }
  function stratLabel(s) {
    if (s === 'bo') return 'CMA-ES';
    if (s === 'llm+bo') return 'LLM + CMA-ES';
    if (s === 'random') return 'random';
    return String(s || '?');
  }

  async function loadCampaigns() {
    try {
      const list = await req('/api/campaigns');
      S.campaigns = Array.isArray(list) ? list.filter((c) => c && c.id) : [];
      S.campaignsAt = Date.now();
      fillCampaignSelect();
      renderConv();
    } catch (e) {
      E.convEmpty.hidden = false;
      E.convEmpty.textContent = e.offline ? OFFLINE_MSG : 'Could not load campaigns: ' + e.message;
    }
  }

  function fillCampaignSelect() {
    const list = S.campaigns;
    if (!S.campSel || !list.some((c) => c.id === S.campSel)) {
      const pool = list.filter((c) => c.strategy !== 'random' && (c.run_ids || []).length >= 20);
      const cand = (pool.length ? pool : list).slice().sort((a, b) => campFinal(b) - campFinal(a));
      S.campSel = cand[0] ? cand[0].id : null;
    }
    E.convSel.replaceChildren();
    for (const wl of WLS) {
      const cs = list.filter((c) => Number(c.wavelength_nm) === wl).sort((a, b) => campFinal(b) - campFinal(a));
      if (!cs.length) continue;
      E.convSel.appendChild(h('optgroup', { label: wl + ' nm' }, cs.map((c) =>
        h('option', { value: c.id }, c.id + ' · ' + stratLabel(c.strategy) + ' · ' + (c.run_ids || []).length + ' evals · best ' +
          fmt(campFinal(c), 3) + (c.status === 'running' ? ' · running' : '')))));
    }
    const other = list.filter((c) => !WLS.includes(Number(c.wavelength_nm)));
    for (const c of other) E.convSel.appendChild(h('option', { value: c.id }, c.id));
    if (S.campSel) E.convSel.value = S.campSel;
  }

  const campSelectThrottled = throttle(fillCampaignSelect, 3000);
  const convThrottled = throttle(() => renderConv(), 4000);

  function onCampaignEvent(c) {
    if (!c.id) return;
    const i = S.campaigns.findIndex((x) => x.id === c.id);
    if (i >= 0) S.campaigns[i] = c; else S.campaigns.push(c);
    if (!S.campaignsAt) return;
    if (S.visible) campSelectThrottled();
    if (c.id === S.campSel) {
      if (S.visible) convThrottled(); else S.convDirty = true;
    }
  }

  async function campaignRows(c) {
    const n = (c.run_ids || []).length;
    const cached = S.campRuns.get(c.id);
    if (cached && (cached.n === n || Date.now() - cached.at < 15000)) return cached.map;
    const rows = await req('/api/runs?summary=1&campaign_id=' + encodeURIComponent(c.id));
    const map = new Map();
    for (const r of (Array.isArray(rows) ? rows : [])) if (r && r.id) map.set(r.id, r);
    S.campRuns.set(c.id, { at: Date.now(), n: n, map: map });
    return map;
  }

  async function renderConv() {
    const c = S.campaigns.find((x) => x.id === S.campSel);
    const token = ++S.convToken;
    E.convStats.replaceChildren();
    if (!c) {
      E.convEmpty.hidden = false;
      E.convEmpty.textContent = S.campaigns.length ? 'Choose a campaign.' : 'No optimiser campaigns ingested yet.';
      if (hasPlotly()) Plotly.purge(E.convPlot);
      return;
    }
    if (!S.visible) { S.convDirty = true; return; }
    S.convDirty = false;
    let map = new Map();
    try {
      map = await campaignRows(c);
    } catch (e) {
      /* fall back to best_so_far only */
    }
    if (token !== S.convToken) return;

    const ids = Array.isArray(c.run_ids) ? c.run_ids : [];
    const bsf = (Array.isArray(c.best_so_far) ? c.best_so_far : []).map(Number);
    const xs = bsf.map((_, i) => i + 1);
    const dx = [];
    const dy = [];
    const dt = [];
    ids.forEach((id, i) => {
      const r = map.get(id);
      if (r && isNum(r.rhoR_gcm2)) { dx.push(i + 1); dy.push(r.rhoR_gcm2); dt.push(id); }
    });
    const final = bsf.length ? bsf[bsf.length - 1] : 0;
    let to95 = null;
    for (let i = 0; i < bsf.length; i++) if (bsf[i] >= 0.95 * final && final > 0) { to95 = i + 1; break; }
    const nFailed = ids.filter((id) => { const r = map.get(id); return r && r.status !== 'done'; }).length;

    let other = null;
    if (S.compare) {
      const wantRandom = c.strategy !== 'random';
      const pool = S.campaigns.filter((x) => x.id !== c.id && Number(x.wavelength_nm) === Number(c.wavelength_nm) &&
        (wantRandom ? x.strategy === 'random' : x.strategy !== 'random') && (x.best_so_far || []).length);
      pool.sort((a, b) => (wantRandom ? (b.best_so_far.length - a.best_so_far.length) : (campFinal(b) - campFinal(a))));
      other = pool[0] || null;
    }

    const chip = (k, v, cls) => h('div', { class: 'chip' + (cls ? ' ' + cls : '') }, h('span', { class: 'chip-k' }, k), h('span', { class: 'chip-v' }, v));
    E.convStats.appendChild(chip('strategy', stratLabel(c.strategy)));
    E.convStats.appendChild(chip('wavelength', c.wavelength_nm + ' nm'));
    E.convStats.appendChild(chip('evaluations', String(bsf.length) + (c.status === 'running' ? ' (running)' : '')));
    E.convStats.appendChild(chip('best ρR', fmt(final, 3) + ' g/cm²'));
    E.convStats.appendChild(chip('evals to 95 % of best', to95 != null ? String(to95) : '—'));
    if (nFailed) E.convStats.appendChild(chip('failed / invalid', String(nFailed), 'warn'));
    if (other) E.convStats.appendChild(chip(stratLabel(other.strategy) + ' best', fmt(campFinal(other), 3) + ' g/cm² · ' + other.best_so_far.length + ' evals'));
    if (c.best_run_id) {
      const b = h('button', { class: 'btn ghost-dark small', type: 'button' }, 'Open best run');
      b.addEventListener('click', () => openRun(c.best_run_id));
      E.convStats.appendChild(b);
    }

    if (!bsf.length) {
      E.convEmpty.hidden = false;
      E.convEmpty.textContent = 'This campaign has no evaluations yet.';
      if (hasPlotly()) Plotly.purge(E.convPlot);
      return;
    }
    E.convEmpty.hidden = true;
    if (!hasPlotly()) {
      E.convEmpty.hidden = false;
      E.convEmpty.textContent = 'Plotly could not be loaded, so charts are disabled.';
      return;
    }
    const traces = [{
      x: dx, y: dy, text: dt, type: 'scattergl', mode: 'markers', name: 'evaluation',
      marker: { color: 'rgba(183,190,204,0.45)', size: 4 },
      hovertemplate: 'eval %{x}<br>ρR %{y:.4f}<br>%{text}<extra></extra>'
    }];
    if (other) {
      const ob = other.best_so_far.map(Number);
      traces.push({
        x: ob.map((_, i) => i + 1), y: ob, type: 'scatter', mode: 'lines', name: stratLabel(other.strategy) + ' (' + other.id + ')',
        line: { color: VIOLET, width: 2, dash: 'dash', shape: 'hv' },
        hovertemplate: stratLabel(other.strategy) + ' · eval %{x}<br>best %{y:.4f}<extra></extra>'
      });
    }
    traces.push({
      x: xs, y: bsf, type: 'scatter', mode: 'lines', name: stratLabel(c.strategy) + ' best-so-far',
      line: { color: ORANGE, width: 2.5, shape: 'hv' },
      hovertemplate: 'eval %{x}<br>best %{y:.4f} g/cm²<extra></extra>'
    });
    const shapes = [];
    const annotations = [];
    if (to95 != null) {
      shapes.push({ type: 'line', xref: 'x', yref: 'paper', x0: to95, x1: to95, y0: 0, y1: 1, line: { color: STEEL, width: 1, dash: 'dot' } });
      annotations.push({ x: to95, xref: 'x', y: 1, yref: 'paper', yanchor: 'bottom', showarrow: false,
        text: '95 % of best', font: { size: 10, color: STEEL } });
    }
    const allY = dy.concat(bsf).concat(other ? other.best_so_far.map(Number) : []).filter(isNum);
    const yMax = allY.length ? Math.max.apply(null, allY) : 1;
    Plotly.react(E.convPlot, traces, darkLayout({
      height: 380,
      showlegend: true,
      legend: { orientation: 'h', x: 0, y: 1.12, font: { size: 11, color: ICE } },
      margin: { l: 56, r: 16, t: 44, b: 44 },
      xaxis: { title: axTitle('evaluations (MULTI runs)'), rangemode: 'tozero' },
      yaxis: { title: axTitle('ρR [g/cm²]'), range: [0, yMax * 1.08] },
      shapes: shapes,
      annotations: annotations
    }), PCFG);
  }

  // ------------------------------------------------------------------ visibility + lifecycle
  function isVisible() {
    const sec = document.getElementById('view-agent');
    if (sec) return !sec.hidden && sec.style.display !== 'none';
    return location.hash.replace(/^#/, '') === 'agent';
  }

  function onShow() {
    if (!S.computeAt || Date.now() - S.computeAt > COMPUTE_POLL_MS / 2) refreshCompute();
    if (!S.campaignsAt || Date.now() - S.campaignsAt > 60000) loadCampaigns();
    else if (S.convDirty) { fillCampaignSelect(); renderConv(); }
    requestAnimationFrame(() => {
      if (hasPlotly() && E.convPlot && E.convPlot.data) Plotly.Plots.resize(E.convPlot);
    });
  }

  function watch() {
    const b = base();
    if (S.lastBase !== null && b !== S.lastBase) {
      // API base changed via the connection input: reconnect everything
      S.compute = null;
      S.computeAt = 0;
      S.campaignsAt = 0;
      S.campRuns = new Map();
      openSSE();
      if (S.visible) onShow();
    } else if (S.esBase !== b && !S.es) {
      openSSE();
    }
    S.lastBase = b;
    const v = isVisible();
    if (v && !S.visible) { S.visible = true; onShow(); } else if (!v && S.visible) S.visible = false;
  }

  function init(tries) {
    const root = document.getElementById('opt-agent-root');
    if (!root) {
      if ((tries || 0) < 40) setTimeout(() => init((tries || 0) + 1), 250);
      return;
    }
    if (S.built) return;
    build(root);
    S.lastBase = base();
    renderAgent();
    renderSse();
    openSSE();
    restorePlan();
    window.addEventListener('hashchange', () => setTimeout(watch, 0));
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && S.visible) onShow();
    });
    window.addEventListener('storage', (e) => { if (e.key === 'nextexpApi') watch(); });
    window.addEventListener('opt:api-changed', watch);
    setInterval(watch, 1000);
    S.computeTimer = setInterval(() => {
      if (S.visible && !document.hidden) refreshCompute();
    }, COMPUTE_POLL_MS);
    let rsTimer = null;
    window.addEventListener('resize', () => {
      clearTimeout(rsTimer);
      rsTimer = setTimeout(() => {
        if (S.visible && hasPlotly() && E.convPlot && E.convPlot.data) Plotly.Plots.resize(E.convPlot);
      }, 150);
    });
    watch();
    if (!hasPlotly()) {
      window.addEventListener('load', () => { if (S.visible) renderConv(); });
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => init(0));
  else init(0);
})();
