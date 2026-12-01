/* MULTI-IFE Board: results from the cockpit API. Vanilla JS, no dependencies. */
(() => {
  'use strict';

  const WL = [351, 527, 1053];
  const MAT_COLOR = { DT: '#38bdf8', Be: '#facc15', C: '#9ca3af', Al: '#e5e7eb', W: '#fb923c' };
  const OTHER_COLOR = '#a78bfa';
  const Z = {
    Be: 4, B: 5, C: 6, N: 7, O: 8, Al: 13, Si: 14, Ti: 22, Cr: 24, Fe: 26, Ni: 28, Cu: 29,
    Zn: 30, Ge: 32, Mo: 42, Ag: 47, Sn: 50, Ta: 73, W: 74, Pt: 78, Au: 79, Pb: 82,
  };
const API = (new URLSearchParams(location.search).get('api') || (location.port === '8050' ? 'http://localhost:8001' : location.origin + '/b')).replace(/\/+$/, '');

  const state = { host: '', selected: null, lastDraw: null };
  const profileCache = new Map();
  let lbSeq = 0;
  let profSeq = 0;

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  /* ---------- formatting ---------- */
  const num = (v) => (v === null || v === undefined || v === '' ? NaN : Number(v));
  const fmt3 = (v) => { const n = num(v); return Number.isFinite(n) ? n.toFixed(3) : '—'; };
  const fmt0 = (v) => { const n = num(v); return Number.isFinite(n) ? String(Math.round(n)) : '—'; };
  const fmtInt = (v) => { const n = num(v); return Number.isFinite(n) ? Math.round(n).toLocaleString('en-US') : '—'; };
  const fmtAxis = (v) => (Math.abs(v) >= 100 ? String(Math.round(v)) : String(+v.toFixed(2)));

  /* ---------- DOM helpers ---------- */
  function h(tag, attrs, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      node.setAttribute(k, v === true ? '' : String(v));
    }
    for (const kid of kids.flat()) {
      if (kid === null || kid === undefined || kid === false) continue;
      node.append(kid instanceof Node ? kid : String(kid));
    }
    return node;
  }

  // Calls an optional global helper (tiles.js) and turns its result into a DOM node; null on any problem.
  function extNode(fn, ...args) {
    let out;
    try { out = fn(...args); } catch (_) { return null; }
    if (out === null || out === undefined || out === false || out === '') return null;
    if (out instanceof Node) return out;
    const tpl = document.createElement('template');
    tpl.innerHTML = String(out);
    return tpl.content.childNodes.length ? tpl.content : null;
  }

  function chip(wl) {
    const ext = typeof window.wlChip === 'function' ? extNode(window.wlChip, wl) : null;
    return ext || h('span', { class: `chip wl-${wl}` }, `${wl} nm`);
  }

  function tile(sym, size, title) {
    const ext = typeof window.elementTile === 'function' ? extNode(window.elementTile, sym, size) : null;
    if (ext) return ext;
    return h('span', { class: 'tile', title: title || sym, style: `--tile:${size}px` },
      h('b', null, sym), h('i', null, Z[sym] || '?'));
  }

  function rowMsg(tbody, cols, text, kind) {
    tbody.replaceChildren(h('tr', null,
      h('td', { colspan: cols, class: `msg ${kind || ''}` },
        kind === 'busy' ? h('span', { class: 'spinner', 'aria-hidden': 'true' }) : null, text)));
  }

  function setBox(box, text, kind) {
    box.replaceChildren(h('p', { class: `state ${kind || ''}` },
      kind === 'busy' ? h('span', { class: 'spinner', 'aria-hidden': 'true' }) : null, text));
  }

  /* ---------- API ---------- */
  async function getJSON(path) {
    let res;
    try {
      res = await fetch(API + path, { headers: { Accept: 'application/json' } });
    } catch (_) {
      throw Object.assign(new Error(`API unreachable at ${API}`), { status: 0 });
    }
    let body = null;
    try { body = await res.json(); } catch (_) { body = null; }
    if (!res.ok) {
      throw Object.assign(new Error((body && body.error) || `HTTP ${res.status}`), { status: res.status });
    }
    return body;
  }

  /* ---------- hero: submitted best rhoR per wavelength ---------- */
  async function loadHero() {
    const note = $('#hero-note');
    try {
      const subs = await getJSON('/api/submission');
      const best = {};
      for (const s of Array.isArray(subs) ? subs : []) {
        const wl = Number(s.wavelength_nm);
        const v = num(s.rhoR_gcm2);
        if (Number.isFinite(v) && (best[wl] === undefined || v > best[wl])) best[wl] = v;
      }
      for (const wl of WL) {
        const val = $(`.hero-num[data-wl="${wl}"] .hero-val`);
        if (val) val.textContent = fmt3(best[wl]);
      }
      note.textContent = 'Submitted values, from /api/submission.';
    } catch (e) {
      $$('.hero-val').forEach((v) => { v.textContent = '—'; });
      note.textContent = `Submission unavailable: ${e.message}`;
      note.classList.add('error');
    }
  }

  /* ---------- leaderboard ---------- */
  async function loadLeaderboard() {
    const seq = ++lbSeq;
    const body = $('#lb-body');
    $('#lb-meta').textContent = state.host ? `${state.host.toUpperCase()} only` : 'all machines · search fidelity (hero: full-fidelity re-runs)';
    rowMsg(body, 6, 'Loading runs…', 'busy');
    const q = state.host ? `&host=${encodeURIComponent(state.host)}` : '';
    let data;
    try {
      data = await getJSON(`/api/leaderboard?n=20${q}`);
    } catch (e) {
      if (seq === lbSeq) rowMsg(body, 6, `Leaderboard unavailable: ${e.message}`, 'error');
      return;
    }
    if (seq !== lbSeq) return;
    renderLeaderboard(data || {});
  }

  function renderLeaderboard(data) {
    const frag = document.createDocumentFragment();
    for (const wl of WL) {
      const rows = Array.isArray(data[wl]) ? data[wl] : [];
      frag.append(h('tr', { class: 'group' },
        h('th', { colspan: 6 }, chip(wl), ` ${rows.length} run${rows.length === 1 ? '' : 's'}`)));
      if (!rows.length) {
        frag.append(h('tr', null, h('td', { colspan: 6, class: 'msg' },
          `No valid runs at ${wl} nm${state.host ? ` on ${state.host.toUpperCase()}` : ''} yet.`)));
      }
      rows.forEach((row, i) => frag.append(leaderRow(row, i + 1, wl)));
    }
    $('#lb-body').replaceChildren(frag);
    markSelected();
  }

  function leaderRow(row, rank, wl) {
    const layers = (row.layers || []).map((l) =>
      h('span', { class: 'lay' }, tile(l.material, 24, `${l.material} · ${fmt0(l.thickness_um)} µm`), h('small', null, `${fmt0(l.thickness_um)} µm`)));
    const tr = h('tr', { class: 'run', tabindex: '0', 'data-id': row.id, title: 'Show implosion' },
      h('td', { class: 'num rank' }, rank),
      h('td', null, chip(wl)),
      h('td', { class: 'num strong' }, fmt3(row.rhoR_gcm2)),
      h('td', null, h('div', { class: 'layers' }, layers)),
      h('td', { class: 'num' }, fmt0(row.dt_radius_um)),
      h('td', null, h('span', { class: `badge ${row.host || ''}` }, row.host || '—')));
    tr.addEventListener('click', () => showRun(row));
    tr.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); showRun(row); }
    });
    return tr;
  }

  function markSelected() {
    const id = state.selected ? state.selected.id : null;
    $$('#lb-body tr.run').forEach((tr) => tr.classList.toggle('sel', tr.dataset.id === id));
  }

  /* ---------- implosion ---------- */
  async function fetchProfile(row) {
    if (profileCache.has(row.id)) return profileCache.get(row.id);
    try {
      const p = await getJSON(`/api/runs/${encodeURIComponent(row.id)}/profiles`);
      if (p && Array.isArray(p.t_ns) && p.t_ns.length) {
        profileCache.set(row.id, p);
        return p;
      }
      return null;
    } catch (e) {
      if (e.status === 404) return null;
      throw e;
    }
  }

  async function showRun(row) {
    state.selected = row;
    markSelected();
    const seq = ++profSeq;
    const box = $('#imp');
    state.lastDraw = null;
    setBox(box, 'Loading implosion…', 'busy');
    try {
      const p = await fetchProfile(row);
      if (seq !== profSeq) return;
      state.lastDraw = p ? { p, row } : null;
      if (p) drawImplosion(box, p, row);
      else setBox(box, 'no profile stored');
    } catch (e) {
      if (seq === profSeq) setBox(box, `Profile unavailable: ${e.message}`, 'error');
    }
  }

  // Tick positions at "nice" values between lo and hi.
  function ticks(lo, hi, k) {
    const span = hi - lo;
    if (!(span > 0)) return [lo];
    const raw = span / k;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw);
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toFixed(10));
    return out;
  }

  // Material of a cell: index 0 is the DT fuel, index k is the k-th ablator layer of the design.
  function matName(idx, row) {
    if (idx === 0) return 'DT';
    const layer = (row.layers || [])[idx - 1];
    return layer ? layer.material : '?';
  }
  const matColor = (name) => MAT_COLOR[name] || OTHER_COLOR;

  function svgNode(markup) {
    const tpl = document.createElement('template');
    tpl.innerHTML = markup.trim();
    return tpl.content;
  }

  function linePath(xs, ys, sx, sy) {
    let d = '';
    for (let k = 0; k < xs.length; k++) {
      if (ys[k] === null || ys[k] === undefined || !Number.isFinite(ys[k])) continue;
      d += `${d ? 'L' : 'M'}${sx(xs[k]).toFixed(1)} ${sy(ys[k]).toFixed(1)}`;
    }
    return d;
  }

  // One SVG chart: y grid + labels, x ticks, and body(sy) drawn inside a clip rect.
  function chart({ id, label, width, height, yMax, yFmt, sx, t0, t1, body }) {
    const L = 44;
    const R = width - 8;
    const top = 8;
    const bot = height - 22;
    const sy = (v) => bot - (v / yMax) * (bot - top);
    const yGrid = ticks(0, yMax, 3).map((v) =>
      `<line class="grid" x1="${L}" x2="${R}" y1="${sy(v)}" y2="${sy(v)}"/>` +
      `<text x="${L - 6}" y="${sy(v) + 4}" text-anchor="end">${yFmt(v)}</text>`).join('');
    const xTicks = ticks(t0, t1, 5).map((v) =>
      `<line class="tick" x1="${sx(v)}" x2="${sx(v)}" y1="${bot}" y2="${bot + 4}"/>` +
      `<text x="${sx(v)}" y="${bot + 16}" text-anchor="middle">${fmtAxis(v)}</text>`).join('');
    return svgNode(
      `<svg class="plot" viewBox="0 0 ${width} ${height}" role="img" aria-label="${label}">` +
      `<defs><clipPath id="${id}"><rect x="${L}" y="${top}" width="${R - L}" height="${bot - top}"/></clipPath></defs>` +
      `${yGrid}${xTicks}<g clip-path="url(#${id})">${body(sy)}</g></svg>`);
  }

  function drawImplosion(box, p, row) {
    const t = p.t_ns;
    const n = t.length;
    const t0 = t[0];
    const t1 = t[n - 1] > t0 ? t[n - 1] : t0 + 1;
    const cells = (p.r_um[0] || []).length;
    const r0 = Math.max(...(p.r_um[0] || [0]));
    const rMax = 1.15 * r0;
    const width = Math.max(300, Math.min(960, box.clientWidth || 720));
    const sx = (v) => 44 + ((v - t0) / (t1 - t0)) * (width - 44 - 8);

    // r-t diagram: each cell interface radius vs time, coloured by material.
    const rt = chart({
      id: 'clip-rt', label: 'Cell radii versus time, coloured by material',
      width, height: 240, yMax: rMax || 1, yFmt: (v) => fmtAxis(v), sx, t0, t1,
      body: (sy) => {
        let out = '';
        for (let i = 0; i < cells; i++) {
          const color = matColor(matName(p.material_idx ? p.material_idx[i] : 0, row));
          const xs = [];
          const ys = [];
          for (let k = 0; k < n; k++) {
            xs.push(t[k]);
            ys.push(p.r_um[k] ? p.r_um[k][i] : NaN);
          }
          out += `<path class="life" stroke="${color}" d="${linePath(xs, ys, sx, sy)}"/>`;
        }
        return out;
      },
    });

    // rhoR(t), in the selected run's wavelength colour.
    const rho = p.rhoR_t || [];
    const rhoMax = (Math.max(...rho, 0) || 1e-9) * 1.08;
    const wlColor = { 351: '#7B5CFF', 527: '#3BD16F', 1053: '#E0457B' }[row.wavelength_nm] || '#e8eaf0';
    const rhoChart = chart({
      id: 'clip-rho', label: 'Areal density rhoR versus time',
      width, height: 120, yMax: rhoMax, yFmt: (v) => v.toFixed(2), sx, t0, t1,
      body: (sy) => `<path class="rho" stroke="${wlColor}" d="${linePath(t, rho, sx, sy)}"/>`,
    });

    // Laser power, as an area.
    const laser = p.laser_TW || [];
    const laserMax = (Math.max(...laser, 0) || 1e-9) * 1.1;
    const laserChart = chart({
      id: 'clip-las', label: 'Laser power versus time',
      width, height: 120, yMax: laserMax, yFmt: (v) => fmtAxis(v), sx, t0, t1,
      body: (sy) => {
        const line = linePath(t, laser, sx, sy);
        const base = sy(0);
        const area = `${line}L${sx(t[n - 1]).toFixed(1)} ${base}L${sx(t0).toFixed(1)} ${base}Z`;
        return `<path class="area" d="${area}"/><path class="laser" d="${line}"/>`;
      },
    });

    const names = [...new Set((p.material_idx || []).map((i) => matName(i, row)))];
    box.replaceChildren(
      h('div', { class: 'imp-meta' },
        chip(row.wavelength_nm),
        h('span', { class: 'muted' }, `ρR ${fmt3(row.rhoR_gcm2)} g/cm²`),
        h('span', { class: 'muted' }, `R_DT ${fmt0(row.dt_radius_um)} µm`),
        h('span', { class: 'imp-id' }, row.id)),
      h('div', { class: 'legend' },
        names.map((nm) => h('span', { style: `--k:${matColor(nm)}` }, nm))),
      h('div', { class: 'sublabel' }, 'radius (µm) vs time (ns)'),
      rt,
      h('div', { class: 'sublabel' }, 'ρR(t), g/cm²'),
      rhoChart,
      h('div', { class: 'sublabel' }, 'laser power (TW)'),
      laserChart);
  }

  // Redraw the last implosion when the viewport width changes.
  let resizeFrame = 0;
  window.addEventListener('resize', () => {
    if (resizeFrame) return;
    resizeFrame = requestAnimationFrame(() => {
      resizeFrame = 0;
      if (state.lastDraw) drawImplosion($('#imp'), state.lastDraw.p, state.lastDraw.row);
    });
  });

  /* ---------- efficiency ---------- */
  async function loadEfficiency() {
    const box = $('#eff');
    setBox(box, 'Loading…', 'busy');
    try {
      const rows = await getJSON('/api/efficiency');
      renderEfficiency(box, Array.isArray(rows) ? rows : []);
    } catch (e) {
      setBox(box, `Efficiency unavailable: ${e.message}`, 'error');
    }
  }

  function renderEfficiency(box, rows) {
    if (!rows.length) { setBox(box, 'No efficiency runs yet.'); return; }
    const energies = [...new Set(rows.map((r) => num(r.E_MJ)))].sort((a, b) => a - b);
    const cell = new Map(rows.map((r) => [`${r.wl}|${num(r.E_MJ)}`, r]));
    let top = null;
    for (const r of rows) {
      if (Number.isFinite(num(r.best)) && (!top || num(r.best) > num(top.best))) top = r;
    }
    const head = h('tr', null, h('th', null, 'λ'),
      energies.map((E) => h('th', { class: 'num' }, `${E.toFixed(1)} MJ`)));
    const body = WL.map((wl) => h('tr', { class: `wl-${wl}` },
      h('th', null, chip(wl)),
      energies.map((E) => {
        const r = cell.get(`${wl}|${E}`);
        const v = r ? num(r.best) : NaN;
        return h('td', { class: `num${r && r === top ? ' best' : ''}` },
          Number.isFinite(v) ? v.toFixed(3) : '—',
          r && r.official ? h('small', { class: 'off', title: 'official run' }, '●') : null);
      })));
    box.replaceChildren(h('table', { class: 'eff' }, h('thead', null, head), h('tbody', null, body)));
  }

  /* ---------- compute pool ---------- */
  async function loadPool() {
    const box = $('#cmp');
    setBox(box, 'Loading…', 'busy');
    try {
      const pool = await getJSON('/api/compute');
      const keys = Object.keys(pool || {});
      if (!keys.length) { setBox(box, 'No compute hosts yet.'); return; }
      box.replaceChildren(...keys.map((k) => machineCard(k, pool[k] || {})));
    } catch (e) {
      setBox(box, `Compute pool unavailable: ${e.message}`, 'error');
    }
  }

  function machineCard(key, m) {
    const best = m.best || {};
    return h('article', { class: 'machine' },
      h('header', null,
        h('h3', null, m.name || key),
        h('span', { class: `badge ${key}` }, key)),
      h('dl', { class: 'kv' },
        h('dt', null, 'workers'), h('dd', null, fmtInt(m.workers)),
        h('dt', null, 'runs'), h('dd', null, fmtInt(m.runs))),
      h('ul', { class: 'best-list' }, WL.map((wl) =>
        h('li', null, chip(wl), h('span', { class: 'num strong' }, fmt3(best[wl]))))));
  }

  /* ---------- machine selector ---------- */
  function setHost(btn) {
    const host = btn.dataset.host || '';
    if (host === state.host) return;
    state.host = host;
    $$('.seg button').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    loadLeaderboard();
  }

  /* ---------- boot ---------- */
  $('#api-base').textContent = `API ${API}`;
  $$('.seg button').forEach((btn) => btn.addEventListener('click', () => setHost(btn)));
  loadHero();
  loadLeaderboard();
  loadEfficiency();
  loadPool();
})();
