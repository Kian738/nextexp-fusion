/* MULTI-IFE Cockpit · shared visual helpers (classic script, globals).
 * elementTile(sym, size)   periodic-table tile for a material (or 'DT' fuel)
 * stackStrip(layers, size) row of tiles, DT first, then layers inner to outer
 * wlGlyph(wl)              tiny SVG sine glyph for a laser wavelength
 * wlChip(wl, small)        wavelength chip: glyph + "351 nm"
 */
(function () {
  'use strict';

  var SVGNS = 'http://www.w3.org/2000/svg';
  var STEEL = '#B7BECC';

  // Wavelength colours: 351 nm UV violet, 527 nm green, 1053 nm infrared deep red.
  // cycles: the glyph shows more cycles for shorter wavelength.
  var WL_STYLE = {
    351: { color: '#7B5CFF', cycles: 3 },
    527: { color: '#3BD16F', cycles: 2 },
    1053: { color: '#C2185B', cycles: 1 }
  };

  // Periodic-table data for the tiles. Soft category colours.
  var ELEMENTS = {
    Be: { z: 4, mass: '9.012', name: 'beryllium', color: '#F7E3A1' },   // alkaline earth
    C: { z: 6, mass: '12.011', name: 'carbon', color: '#BDE9D3' },       // nonmetal
    Al: { z: 13, mass: '26.982', name: 'aluminium', color: '#C7D7FA' }, // post-transition
    W: { z: 74, mass: '183.84', name: 'tungsten', color: '#F4BCCB' },    // transition metal
    DT: { z: 1, mass: '2.5', name: 'DT fuel', color: '#A8DCE8' }         // fuel (mean mass)
  };

  function mfEl(tag, attrs) {
    var e = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v == null || v === false) return;
        if (k === 'class') e.className = v;
        else if (k === 'text') e.textContent = v;
        else e.setAttribute(k, v === true ? '' : String(v));
      });
    }
    for (var i = 2; i < arguments.length; i++) mfAppend(e, arguments[i]);
    return e;
  }
  function mfAppend(e, k) {
    if (k == null || k === false) return;
    if (Array.isArray(k)) k.forEach(function (x) { mfAppend(e, x); });
    else if (k instanceof Node) e.appendChild(k);
    else e.appendChild(document.createTextNode(String(k)));
  }
  function mfSvg(tag, attrs) {
    var e = document.createElementNS(SVGNS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, String(attrs[k])); });
    return e;
  }
  function hasEl(sym) { return Object.prototype.hasOwnProperty.call(ELEMENTS, sym); }

  function elementTile(sym, size) {
    var isFuel = sym === 'DT';
    var el = hasEl(sym) ? ELEMENTS[sym] : { z: '?', mass: '', name: String(sym), color: STEEL };
    var tile = mfEl('div', {
      class: 'el-tile' + (isFuel ? ' el-fuel' : ''), role: 'img',
      'aria-label': isFuel ? 'DT fuel, mean mass 2.5' : el.name + ', Z ' + el.z + ', mass ' + el.mass,
      title: isFuel ? 'DT fuel (mean mass 2.5)' : el.name
    });
    tile.style.setProperty('--tile', (size || 56) + 'px');
    tile.style.setProperty('--el-bg', el.color);
    tile.appendChild(mfEl('span', { class: 'el-z' }, String(el.z)));
    tile.appendChild(mfEl('span', { class: 'el-sym' }, isFuel ? 'D·T' : String(sym)));
    tile.appendChild(mfEl('span', { class: 'el-mass' }, String(el.mass)));
    if (isFuel) tile.appendChild(mfEl('span', { class: 'el-tag' }, 'fuel'));
    return tile;
  }

  function stackStrip(layers, size) {
    var strip = mfEl('div', { class: 'stack-strip', role: 'group', 'aria-label': 'Target stack, inner to outer' });
    strip.appendChild(elementTile('DT', size));
    (layers || []).forEach(function (l) {
      strip.appendChild(mfEl('span', { class: 'stack-arrow', 'aria-hidden': 'true' }, '›'));
      strip.appendChild(elementTile(String(l.material || '?'), size));
    });
    return strip;
  }

  function wlGlyph(wl) {
    var st = WL_STYLE[wl] || { color: STEEL, cycles: 1 };
    var W = 22;
    var H = 10;
    var d = '';
    for (var x = 0; x <= W; x += 0.5) {
      var y = H / 2 - 3.5 * Math.sin(2 * Math.PI * st.cycles * x / W);
      d += (x === 0 ? 'M' : 'L') + x.toFixed(1) + ' ' + y.toFixed(2) + ' ';
    }
    var svg = mfSvg('svg', { viewBox: '0 0 ' + W + ' ' + H, width: W, height: H, class: 'wl-glyph', 'aria-hidden': 'true' });
    svg.appendChild(mfSvg('path', { d: d, fill: 'none', stroke: st.color, 'stroke-width': 1.8, 'stroke-linecap': 'round' }));
    return svg;
  }

  function wlChip(wl, small) {
    var n = Number(wl);
    var st = WL_STYLE[n];
    var chip = mfEl('span', { class: 'wl-chip' + (small ? ' sm' : ''), title: n + ' nm laser wavelength' },
      wlGlyph(n), String(wl) + ' nm');
    if (st) chip.style.setProperty('--wl', st.color);
    return chip;
  }

  window.ELEMENTS = ELEMENTS;
  window.WL_STYLE = WL_STYLE;
  window.elementTile = elementTile;
  window.stackStrip = stackStrip;
  window.wlGlyph = wlGlyph;
  window.wlChip = wlChip;
})();
