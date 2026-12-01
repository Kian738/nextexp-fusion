'use strict';
/* MULTI-IFE Cockpit: physics feasibility findings.
   Loaded after app.js. It observes API responses through a fetch wrapper that
   never alters the original responses, then renders physics findings:
   - design view: a panel inside the live preview and a banner above "Run simulation"
   - run view:    pre-run and post-run lists after the KPI row
   - leaderboard: a small "⚠ physics" badge on rows flagged phys_impossible */
(function () {
  if (typeof window.fetch !== 'function') return;

  // ------------------------------------------------------------------ constants
  const RED = '#E5262B';
  const RED_DARK_BG = '#ff5a4f';
  const AMBER = '#F5A623';
  const GREY = '#8A929E';
  const FONT = 'Aptos, "Helvetica Neue", Helvetica, Arial, sans-serif';
  const ID_RE = /^[A-Za-z0-9_.:-]+$/;  // cockpit ids + imported 'opt:<campaign>:<n>'
  const LEVEL_ORDER = { impossible: 0, warning: 1, info: 2 };

  // ------------------------------------------------------------------ state
  let previewSeq = 0;
  let previewLatest = 0;
  const physImp = Object.create(null);
  let lbObserverAttached = false;

  // ------------------------------------------------------------------ helpers
  const $ = (id) => document.getElementById(id);

  function el(tag, style, text) {
    const e = document.createElement(tag);
    if (style) e.setAttribute('style', style);
    if (text != null) e.textContent = String(text);
    return e;
  }

  function parseLenient(text) {
    try { return JSON.parse(text); } catch (e) {
      return JSON.parse(text.replace(/[-+]?\bInfinity\b|\bNaN\b/g, 'null'));
    }
  }

  function currentRunId() {
    let hsh = location.hash.replace(/^#/, '');
    try { hsh = decodeURIComponent(hsh); } catch (e) { return null; }
    if (!hsh.startsWith('run/')) return null;
    const id = hsh.slice(4);
    return ID_RE.test(id) ? id : null;
  }

  function currentViewName() {
    let hsh = location.hash.replace(/^#/, '');
    try { hsh = decodeURIComponent(hsh); } catch (e) { hsh = ''; }
    if (hsh.startsWith('run/')) return 'run';
    return hsh || 'design';
  }

  function classify(input, init) {
    let url = '';
    try {
      if (typeof input === 'string') url = input;
      else if (input && typeof input.url === 'string') url = input.url;
      else if (input != null) url = String(input);
      const u = new URL(url, location.href);
      if (u.origin !== location.origin) return null;
      const path = u.pathname;
      let method = (init && init.method) || (input && typeof input === 'object' && input.method) || 'GET';
      method = String(method).toUpperCase();
      if (path === '/api/preview' && method === 'POST') return { kind: 'preview' };
      if (path === '/api/runs' && method === 'GET') return { kind: 'runs' };
      const m = path.match(/^\/api\/run\/([^/]+)$/);
      if (m && method === 'GET') {
        let id;
        try { id = decodeURIComponent(m[1]); } catch (e) { return null; }
        if (ID_RE.test(id)) return { kind: 'run', id: id };
      }
    } catch (e) { /* ignore */ }
    return null;
  }

  function normFindings(list) {
    if (!Array.isArray(list)) return [];
    const out = [];
    for (const f of list) {
      if (!f || typeof f !== 'object') continue;
      let level = String(f.level || 'info').toLowerCase();
      if (!(level in LEVEL_ORDER)) level = 'info';
      out.push({
        level: level,
        id: f.id == null ? '' : String(f.id),
        title: f.title == null ? '' : String(f.title),
        detail: f.detail == null ? '' : String(f.detail),
        source: f.source == null ? '' : String(f.source)
      });
    }
    out.sort((a, b) => LEVEL_ORDER[a.level] - LEVEL_ORDER[b.level]);
    return out;
  }

  function levelStyle(level, dark) {
    if (level === 'impossible') return { color: dark ? RED_DARK_BG : RED, label: 'NOT PHYSICALLY POSSIBLE' };
    if (level === 'warning') return { color: AMBER, label: 'WARNING' };
    return { color: GREY, label: 'INFO' };
  }

  function findingItem(f, dark) {
    const ls = levelStyle(f.level, dark);
    const textColor = dark ? '#fff' : '#000';
    const subColor = dark ? '#B7BECC' : '#555b66';
    const li = el('li',
      'list-style:none;margin:0 0 10px 0;padding:8px 10px;border-left:3px solid ' + ls.color + ';' +
      'background:' + (dark ? 'rgba(255,255,255,0.04)' : 'rgba(0,0,0,0.03)') + ';');
    li.setAttribute('data-phys-level', f.level);
    if (f.id) li.setAttribute('data-phys-id', f.id);
    const head = el('div', 'display:flex;flex-wrap:wrap;align-items:baseline;gap:8px;');
    head.appendChild(el('span',
      'display:inline-block;font-size:10px;font-weight:600;letter-spacing:0.08em;padding:2px 8px;' +
      'border-radius:32px;border:1px solid ' + ls.color + ';color:' + ls.color + ';white-space:nowrap;',
      ls.label));
    head.appendChild(el('span', 'font-size:13px;font-weight:500;color:' + textColor + ';',
      f.title || f.id || 'Finding'));
    li.appendChild(head);
    if (f.detail) {
      li.appendChild(el('div', 'font-size:12px;line-height:1.45;margin-top:4px;color:' + textColor +
        ';opacity:0.9;white-space:pre-wrap;', f.detail));
    }
    if (f.source) {
      li.appendChild(el('div', 'font-size:11px;margin-top:4px;color:' + subColor + ';font-style:italic;',
        'Source: ' + f.source));
    }
    return li;
  }

  function findingsList(findings, dark, emptyText) {
    if (!findings.length) {
      return el('p', 'margin:4px 0 0 0;font-size:12px;color:' + (dark ? '#B7BECC' : '#555b66') + ';',
        emptyText || 'No physics findings.');
    }
    const ul = el('ul', 'margin:6px 0 0 0;padding:0;');
    for (const f of findings) ul.appendChild(findingItem(f, dark));
    return ul;
  }

  function countLevel(findings, level) {
    let n = 0;
    for (const f of findings) if (f.level === level) n++;
    return n;
  }

  // ------------------------------------------------------------------ design view
  function ensurePreviewPanel() {
    let panel = $('phys-preview');
    if (panel) return panel;
    const preview = $('preview');
    if (!preview) return null;
    panel = el('div', 'margin-top:16px;padding-top:12px;border-top:1px solid rgba(255,255,255,0.15);font-family:' + FONT + ';');
    panel.id = 'phys-preview';
    panel.hidden = true;
    const msgs = $('pv-msgs');
    if (msgs && msgs.parentNode === preview) preview.insertBefore(panel, msgs.nextSibling);
    else preview.appendChild(panel);
    return panel;
  }

  function ensureBanner() {
    let banner = $('phys-banner');
    if (banner) return banner;
    const btn = $('run-btn');
    if (!btn) return null;
    const row = btn.closest('.run-row') || btn;
    if (!row.parentNode) return null;
    banner = el('div',
      'margin:10px 0 12px 0;padding:10px 14px;border:1px solid ' + RED + ';border-left:4px solid ' + RED + ';' +
      'background:rgba(229,38,43,0.08);color:' + RED + ';font-family:' + FONT + ';font-size:13px;line-height:1.4;');
    banner.id = 'phys-banner';
    banner.setAttribute('role', 'alert');
    banner.hidden = true;
    row.parentNode.insertBefore(banner, row);
    return banner;
  }

  function renderPreviewPhysics(data) {
    const panel = ensurePreviewPanel();
    const banner = ensureBanner();
    const has = data && typeof data === 'object' && Array.isArray(data.physics);
    const findings = has ? normFindings(data.physics) : [];
    if (panel) {
      panel.replaceChildren();
      if (has) {
        panel.hidden = false;
        const title = el('div',
          'font-size:12px;letter-spacing:0.08em;text-transform:uppercase;color:#B7BECC;margin-bottom:4px;',
          'Physics feasibility');
        panel.appendChild(title);
        panel.appendChild(findingsList(findings, true, 'No physics concerns found.'));
      } else {
        panel.hidden = true;
      }
    }
    if (banner) {
      const nImp = countLevel(findings, 'impossible');
      banner.replaceChildren();
      if (nImp > 0) {
        banner.hidden = false;
        banner.appendChild(el('div', 'font-weight:600;letter-spacing:0.06em;', '⚠ NOT PHYSICALLY POSSIBLE'));
        const names = findings.filter((f) => f.level === 'impossible').map((f) => f.title || f.id).filter(Boolean);
        banner.appendChild(el('div', 'margin-top:4px;color:#000;',
          nImp + ' finding' + (nImp === 1 ? '' : 's') + ' mark this design as physically impossible' +
          (names.length ? ': ' + names.join('; ') : '') +
          '. You can still run the simulation — see the Physics feasibility panel for details.'));
      } else {
        banner.hidden = true;
      }
    }
  }

  // ------------------------------------------------------------------ run view
  function ensureRunPanel() {
    let panel = $('phys-run');
    if (panel) return panel;
    const kpis = $('run-kpis');
    if (!kpis || !kpis.parentNode) return null;
    panel = el('div', 'margin:24px 0;font-family:' + FONT + ';');
    panel.id = 'phys-run';
    panel.hidden = true;
    kpis.parentNode.insertBefore(panel, kpis.nextSibling);
    return panel;
  }

  function clearRunPanel() {
    const panel = $('phys-run');
    if (panel) {
      panel.replaceChildren();
      panel.hidden = true;
      panel.removeAttribute('data-run-id');
    }
  }

  function runSection(title, findings, emptyText) {
    const box = el('div',
      'flex:1 1 320px;min-width:0;padding:16px 18px;border:1px solid rgba(0,0,0,0.12);background:#fff;');
    const head = el('div', 'display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;');
    head.appendChild(el('h3', 'margin:0;font-size:16px;font-weight:400;color:#000;', title));
    if (Array.isArray(findings)) {
      const nImp = countLevel(findings, 'impossible');
      const nWarn = countLevel(findings, 'warning');
      if (nImp) {
        head.appendChild(el('span',
          'font-size:10px;font-weight:600;letter-spacing:0.08em;padding:2px 8px;border-radius:32px;background:' +
          RED + ';color:#fff;', 'NOT PHYSICALLY POSSIBLE'));
      } else if (nWarn) {
        head.appendChild(el('span',
          'font-size:10px;font-weight:600;letter-spacing:0.08em;padding:2px 8px;border-radius:32px;background:' +
          AMBER + ';color:#000;', nWarn + ' WARNING' + (nWarn === 1 ? '' : 'S')));
      }
    }
    box.appendChild(head);
    if (Array.isArray(findings)) box.appendChild(findingsList(findings, false, 'No physics concerns found.'));
    else box.appendChild(el('p', 'margin:6px 0 0 0;font-size:12px;color:#555b66;', emptyText));
    return box;
  }

  // Plain-language background per rule id: [why it matters, how to fix].
  const RULE_HELP = {
    A1: ['Only the three challenge wavelengths have an energy slot and opacity data.',
      'Use 351, 527 or 1053 nm.'],
    A2: ['MULTI-IFE and the jury runner only accept a well-formed pulse table.',
      'Start at t = 0 with P = 0, end by 15 ns with P = 0, keep steps of at least 0.1 ns and at most 100 points.'],
    A3: ['330 TW is the hard limit on laser power in the challenge.', 'Cap the peak power at 330 TW.'],
    A4: ['Each wavelength has a fixed energy budget (1.0 / 1.5 / 2.0 MJ).',
      'Rescale the pulse so its energy matches the slot.'],
    A5: ['Be and Al/C use different opacity-table groups, so the code cannot mix them in one target.',
      'Use Be on its own, or Al and C together.'],
    A6: ['A radius or layer thickness of zero or less is not a real target.', 'Use positive dimensions.'],
    A7: ['Above 1e16 W/cm² MULTI-IFE is outside the range it was built and validated for.',
      'Lower the peak power or make the target bigger.'],
    A8: ['At high Iλ² laser-plasma instabilities (SRS, TPD) scatter light and create hot electrons that preheat the fuel. ' +
      'MULTI-IFE does not model them, so the ρR it reports is too optimistic.',
      'Lower the peak power or increase the outer radius. Shorter wavelengths tolerate more.'],
    A9: ['Above this wavelength\'s intensity cap, experiments show strong laser-plasma instabilities and poor absorption. ' +
      'MULTI-IFE does not model them, so the ρR it reports is too optimistic.',
      'Lower the peak power or make the target bigger. The measured line above gives the exact numbers needed.'],
    A10: ['Ablation pressure above ~300 Mbar is a regime of hot electrons and non-local heat flow that a 1D collisional code does not capture.',
      'Reduce the peak intensity (less power or a bigger target).'],
    A12: ['Real pulse generators cannot rise faster than about 0.1 ns.', 'Slow down the final rise of the pulse.'],
    A13: ['A peak-to-foot ratio above 1000:1 cannot be reproduced reliably.', 'Raise the foot or lower the peak.'],
    A14: ['This fluence would damage the final optics of a real laser.', 'Lower the energy or spread it over more beams.'],
    A17: ['A solid DT sphere this large has never been made.', 'Use a smaller DT radius.'],
    'MAT-C': ['High-density carbon (diamond) is banned by the challenge.', 'Use graphite-like carbon (~2.0 g/cc).'],
    B1: ['The run used more laser energy than its slot allows.', 'Rescale the pulse energy to the slot.'],
    B3: ['Convergence above 30 cannot survive real-world asymmetries, so the 1D result is not credible.',
      'Use a less convergent design (thicker shell, gentler drive).'],
    B4: ['A very narrow central density spike means extreme convergence that a real 3D implosion would not reach.',
      'Use a less convergent design.'],
    B5: ['Implosion speeds above 500 km/s are far beyond anything demonstrated and very unstable.',
      'Drive the shell less hard or make it thicker.'],
    B6: ['The fuel holds an implausibly large share of the laser energy, so coupling is likely overestimated.',
      'Reduce the drive.'],
    B7: ['The best ρR comes right at the 100 ns scoring cut-off, so the maximum is not converged.',
      'Make the implosion stagnate earlier.'],
    B8: ['The score changes by more than 10% between grids, so it is not converged.',
      'Re-run on the scoring grid.'],
  };
  const FAIL_HELP = {
    failed: 'MULTI-IFE stopped before finishing (typically a tangled mesh or a collapsing time step). There is no ρR to score.',
    invalid: 'The design breaks a challenge rule (energy, power, pulse table or materials), so it was not counted.',
    done: 'The simulation finished but produced no positive ρR, so there is nothing to score.',
  };

  function smallCaps(t) {
    return el('div', 'font-size:12px;letter-spacing:0.08em;text-transform:uppercase;color:#555b66;margin:14px 0 6px;', t);
  }
  function para(t) {
    return el('p', 'margin:4px 0;font-size:13px;line-height:1.5;color:#000;', t);
  }

  function verdictCard(meta, findingsAll) {
    const v = meta.verdict && typeof meta.verdict === 'object' ? meta.verdict : null;
    const works = v ? v.works : null;
    const grade = v ? v.grade : null;
    const imp = findingsAll.filter((f) => f.level === 'impossible');
    const warn = findingsAll.filter((f) => f.level === 'warning');
    const color = works === false ? RED : works === true ? '#17643a' : GREY;
    const bg = works === false ? 'rgba(229,38,43,0.06)' : works === true ? 'rgba(23,100,58,0.06)' : 'rgba(0,0,0,0.03)';

    const card = el('div', 'padding:16px 18px;border:1px solid ' + color + ';border-left:5px solid ' + color +
      ';background:' + bg + ';margin-bottom:16px;');
    card.id = 'phys-verdict';
    const head = el('div', 'display:flex;align-items:center;gap:10px;flex-wrap:wrap;');
    if (grade) {
      head.appendChild(el('span', 'display:inline-block;min-width:1.8em;text-align:center;font-weight:700;' +
        'font-size:14px;padding:2px 8px;border-radius:6px;background:' + color + ';color:#fff;', grade));
    }
    head.appendChild(el('span', 'font-size:17px;font-weight:500;color:' + color + ';',
      works === false ? '✗ This run doesn\'t work' : works === true ? '✓ This run works' : 'Verdict pending'));
    card.appendChild(head);

    // Short description
    let short;
    if (works === false) short = (v && v.why) || 'Not physically possible.';
    else if (works === true) {
      short = 'Valid result, and no rule says it is physically impossible' +
        (warn.length ? ' (' + warn.length + ' warning' + (warn.length === 1 ? '' : 's') + ' to keep in mind).' : '.');
    } else short = 'The run is still in progress.';
    card.appendChild(el('div', 'margin-top:8px;font-size:14px;line-height:1.45;color:#000;', short));
    if (works === false && imp.length && RULE_HELP[imp[0].id]) {
      card.appendChild(el('div', 'margin-top:4px;font-size:13px;line-height:1.45;color:#555b66;',
        RULE_HELP[imp[0].id][0]));
    } else if (works === false && grade === 'F') {
      const st = String(meta.run_status || meta.status || '');
      if (FAIL_HELP[st]) card.appendChild(el('div', 'margin-top:4px;font-size:13px;line-height:1.45;color:#555b66;', FAIL_HELP[st]));
    }

    // Full brief (collapsed)
    const brief = el('div', 'margin-top:14px;padding-top:4px;border-top:1px solid rgba(0,0,0,0.12);');
    brief.id = 'phys-brief';
    brief.hidden = true;
    const btn = el('button', 'margin-top:12px;font:inherit;font-size:13px;padding:6px 14px;border-radius:32px;' +
      'cursor:pointer;border:1px solid rgba(0,0,0,0.25);background:#fff;color:#000;', 'Show full brief');
    btn.type = 'button';
    btn.setAttribute('aria-expanded', 'false');
    btn.setAttribute('aria-controls', 'phys-brief');
    btn.addEventListener('click', () => {
      brief.hidden = !brief.hidden;
      btn.textContent = brief.hidden ? 'Show full brief' : 'Hide full brief';
      btn.setAttribute('aria-expanded', String(!brief.hidden));
    });
    card.appendChild(btn);
    card.appendChild(brief);

    const r = meta.result || {};
    const d = meta.design || {};
    const facts = [];
    if (d.wavelength_nm) facts.push(d.wavelength_nm + ' nm');
    if (typeof r.score_g_cm2 === 'number') facts.push('ρR ' + r.score_g_cm2.toFixed(3) + ' g/cm²');
    if (typeof meta.peak_tw === 'number') facts.push('peak ' + meta.peak_tw.toFixed(1) + ' TW');
    if (typeof meta.r0_um === 'number') facts.push('outer radius ' + meta.r0_um.toFixed(0) + ' µm');
    if (typeof meta.ilambda2 === 'number') facts.push('Iλ² ' + meta.ilambda2.toExponential(2) + ' W·µm²/cm²');
    brief.appendChild(smallCaps('Summary'));
    brief.appendChild(para((facts.length ? facts.join(' · ') + '. ' : '') +
      'This run has ' + imp.length + ' impossible finding' + (imp.length === 1 ? '' : 's') + ' and ' +
      warn.length + ' warning' + (warn.length === 1 ? '' : 's') + '. ' +
      'Grades: A/B = works, C = valid run but not physically possible, F = failed.'));

    if (grade === 'F') {
      const st = String(meta.run_status || meta.status || '');
      brief.appendChild(smallCaps('Why it failed'));
      brief.appendChild(para(FAIL_HELP[st] || ('The run ended with status "' + st + '".')));
      const errs = Array.isArray(r.errors) ? r.errors.filter(Boolean) : [];
      for (const e of errs) brief.appendChild(para('• ' + String(e)));
      if (meta.imported) brief.appendChild(para('This is an imported optimiser run; its log does not record the exact error.'));
    }

    if (imp.length) {
      brief.appendChild(smallCaps('What makes it impossible'));
      for (const f of imp) {
        const box = el('div', 'margin:0 0 12px;padding:10px 12px;border-left:3px solid ' + RED + ';background:#fff;');
        box.appendChild(el('div', 'font-size:14px;font-weight:500;color:#000;', (f.id ? f.id + ' · ' : '') + f.title));
        if (f.detail) box.appendChild(el('div', 'margin-top:4px;font-size:12px;line-height:1.45;color:#000;', 'Measured: ' + f.detail));
        const hlp = RULE_HELP[f.id];
        if (hlp) {
          box.appendChild(el('div', 'margin-top:6px;font-size:12px;line-height:1.45;color:#333;', 'Why it matters: ' + hlp[0]));
          box.appendChild(el('div', 'margin-top:4px;font-size:12px;line-height:1.45;color:#333;', 'How to fix: ' + hlp[1]));
        }
        if (f.source) box.appendChild(el('div', 'margin-top:4px;font-size:11px;color:#555b66;font-style:italic;', 'Source: ' + f.source));
        brief.appendChild(box);
      }
    }

    if (warn.length) {
      brief.appendChild(smallCaps('Warnings (not disqualifying)'));
      const ul = el('ul', 'margin:4px 0 0 18px;padding:0;');
      for (const f of warn) {
        const li = el('li', 'margin:0 0 6px;font-size:12px;line-height:1.45;color:#000;');
        li.appendChild(el('strong', 'font-weight:500;', (f.id ? f.id + ' · ' : '') + f.title));
        if (f.detail) li.appendChild(document.createTextNode(' — ' + f.detail));
        ul.appendChild(li);
      }
      brief.appendChild(ul);
    }
    return { card, brief, btn };
  }

  function renderRunPhysics(id, meta) {
    if (!meta || typeof meta !== 'object') return;
    if (currentRunId() !== id) return;
    const panel = ensureRunPanel();
    if (!panel) return;
    // Keep the brief open across the run view's periodic refreshes.
    const prev = $('phys-brief');
    const wasOpen = panel.getAttribute('data-run-id') === id && !!prev && !prev.hidden;
    const hasPre = Array.isArray(meta.physics);
    const hasPost = Array.isArray(meta.physics_result);
    panel.replaceChildren();
    panel.setAttribute('data-run-id', id);
    if (!hasPre && !hasPost && !meta.verdict) { panel.hidden = true; return; }
    panel.hidden = false;
    const all = normFindings([].concat(hasPre ? meta.physics : [], hasPost ? meta.physics_result : []));
    const { card, brief, btn } = verdictCard(meta, all);
    panel.appendChild(card);

    brief.appendChild(smallCaps('All physics checks'));
    const row = el('div', 'display:flex;flex-wrap:wrap;gap:16px;');
    const st = meta.status;
    const finished = st === 'done' || st === 'failed';
    row.appendChild(runSection('Pre-run checks', hasPre ? normFindings(meta.physics) : null,
      'No pre-run physics checks for this run.'));
    row.appendChild(runSection('Post-run checks', hasPost ? normFindings(meta.physics_result) : null,
      meta.imported ? 'Imported runs only have pre-run checks (no simulation output is stored).'
        : finished ? 'No post-run physics checks for this run.' : 'Available after the run.'));
    brief.appendChild(row);
    if (wasOpen) {
      brief.hidden = false;
      btn.textContent = 'Hide full brief';
      btn.setAttribute('aria-expanded', 'true');
    }
  }

  // ------------------------------------------------------------------ leaderboard
  function applyLbBadges() {
    const body = $('lb-body');
    if (!body) return;
    const rows = body.querySelectorAll('tr[data-id]');
    rows.forEach((tr) => {
      const id = tr.getAttribute('data-id');
      const cell = tr.querySelector('td.name') || tr.children[1] || tr.firstElementChild;
      if (!cell) return;
      const existing = cell.querySelector('[data-phys-badge]');
      if (id && physImp[id] === true) {
        if (!existing) {
          const b = el('span',
            'display:inline-block;margin-left:8px;font-size:10px;font-weight:600;letter-spacing:0.04em;' +
            'padding:1px 7px;border-radius:32px;border:1px solid ' + RED + ';color:' + RED + ';' +
            'vertical-align:middle;white-space:nowrap;', '⚠ physics');
          b.setAttribute('data-phys-badge', '1');
          b.setAttribute('title', 'Physics check: not physically possible');
          cell.appendChild(b);
        }
      } else if (existing) {
        existing.remove();
      }
    });
  }

  function handleRuns(data) {
    // Superseded: the grade column and the red "why" line are rendered by app.js.
    // (This badge also expected /api/runs to return an array; it now returns {rows}.)
    const LEGACY_BADGES = false;
    if (!LEGACY_BADGES || !Array.isArray(data)) return;
    for (const k of Object.keys(physImp)) delete physImp[k];
    for (const r of data) {
      if (r && typeof r === 'object' && r.id != null) physImp[String(r.id)] = r.phys_impossible === true;
    }
    applyLbBadges();
  }

  function attachLbObserver() {
    if (lbObserverAttached) return;
    const body = $('lb-body');
    if (!body || typeof MutationObserver === 'undefined') return;
    const obs = new MutationObserver(() => applyLbBadges());
    obs.observe(body, { childList: true });
    lbObserverAttached = true;
  }

  // ------------------------------------------------------------------ dispatch
  function handle(info, text, seq) {
    let data;
    try { data = parseLenient(text); } catch (e) { return; }
    try {
      if (info.kind === 'preview') {
        if (seq !== previewLatest) return;
        renderPreviewPhysics(data);
      } else if (info.kind === 'run') {
        renderRunPhysics(info.id, data);
      } else if (info.kind === 'runs') {
        handleRuns(data);
      }
    } catch (e) {
      if (window.console) console.warn('physics_ui:', e);
    }
  }

  // ------------------------------------------------------------------ fetch wrapper
  const origFetch = window.fetch.bind(window);
  window.fetch = function (input, init) {
    const p = origFetch(input, init);
    let info = null;
    try { info = classify(input, init); } catch (e) { info = null; }
    if (info) {
      let seq = 0;
      if (info.kind === 'preview') { seq = ++previewSeq; previewLatest = seq; }
      p.then((res) => {
        try {
          if (!res || !res.ok) {
            if (info.kind === 'preview' && seq === previewLatest) renderPreviewPhysics(null);
            return;
          }
          res.clone().text().then((t) => handle(info, t, seq)).catch(() => {});
        } catch (e) { /* never break the original response */ }
      }, () => {});
    }
    return p;
  };

  // ------------------------------------------------------------------ routing
  let lastRunId = null;

  function onRoute() {
    const view = currentViewName();
    const rid = view === 'run' ? currentRunId() : null;
    if (rid !== lastRunId) {
      clearRunPanel();
      lastRunId = rid;
    }
    if (view === 'leaderboard') applyLbBadges();
  }

  function initialFetches() {
    const view = currentViewName();
    if (view === 'run') {
      const rid = currentRunId();
      if (rid) {
        origFetch('/api/run/' + encodeURIComponent(rid))
          .then((res) => (res.ok ? res.text() : null))
          .then((t) => { if (t) handle({ kind: 'run', id: rid }, t, 0); })
          .catch(() => {});
      }
    }
    origFetch('/api/runs')
      .then((res) => (res.ok ? res.text() : null))
      .then((t) => { if (t) handle({ kind: 'runs' }, t, 0); })
      .catch(() => {});
  }

  function init() {
    ensurePreviewPanel();
    ensureBanner();
    ensureRunPanel();
    attachLbObserver();
    lastRunId = currentViewName() === 'run' ? currentRunId() : null;
    window.addEventListener('hashchange', onRoute);
    initialFetches();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
