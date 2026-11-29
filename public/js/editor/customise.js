// Editing window for one piece of a Folio Lab result: a figure (the module redraws it with a style: journal preset,
// size, font, every drawn element, frame colours, axes and zoom, legend, title, crop), a table (columns, decimals) or a
// text block, plus the caption and, for figures, where the float sits in the document.
// Saving makes a variant ("fork") of the original, stored as its own result in lab/<slug>/: live (follows the
// original on Refresh) or a snapshot (frozen). The original stays untouched.
import { api, fileUrl, esc, h, icon, modal, toast, store as savedPref } from '../ui.js';
import { PLACE_POS, PLACE_ALIGN, cleanPlace, zoomFromBox } from './labuses.mjs';
import { L, locale } from '../i18n.js';
import { plain } from './mathview.mjs';
import { GROUPS, buildSpec, stateFrom, effective, rangeKeys, labelTargets, countMatches, replaceAll, dashFor, plainText, setPart, choosePart, contentGroups, applyPreset, presetActive, legendAt, legendGoesBelow, applyRemembered, rescaleRange, partOn, pointsOut, setPoints, flipPoint } from './cusedit.mjs';

const PRESETS = [
  ['standard', L('Modulstandard', 'Module default')],
  ['elsevier-1', L('Elsevier, einspaltig (90 mm)', 'Elsevier, single column (90 mm)')],
  ['elsevier-2', L('Elsevier, zweispaltig (190 mm)', 'Elsevier, double column (190 mm)')],
  ['springer-1', L('Springer, einspaltig (84 mm)', 'Springer, single column (84 mm)')],
  ['springer-2', L('Springer, zweispaltig (174 mm)', 'Springer, double column (174 mm)')],
  ['ieee-1', L('IEEE, einspaltig (88 mm)', 'IEEE, single column (88 mm)')],
  ['ieee-2', L('IEEE, zweispaltig (181 mm)', 'IEEE, double column (181 mm)')],
  ['acs-1', L('ACS, einspaltig (82,5 mm)', 'ACS, single column (82.5 mm)')],
  ['nature-1', L('Nature, einspaltig (89 mm)', 'Nature, single column (89 mm)')],
  ['nature-2', L('Nature, zweispaltig (183 mm)', 'Nature, double column (183 mm)')],
  ['thesis', L('Abschlussarbeit (150 mm, 10 pt)', 'Thesis (150 mm, 10 pt)')],
  ['slides', L('Folien (gross)', 'Slides (large)')],
];
const PALETTES = [
  ['', L('Modulfarben', 'Module colours')],
  ['okabe-ito', L('Okabe–Ito (farbenblindsicher)', 'Okabe–Ito (colour-blind safe)')],
  ['tol-bright', L('Tol hell (farbenblindsicher)', 'Tol bright (colour-blind safe)')],
  ['grey', L('Grautöne (Druck)', 'Greys (print)')],
];
const FONTS = [['', L('wie Voreinstellung', 'as preset')], ['sans', L('Serifenlos (DejaVu Sans)', 'Sans serif (DejaVu Sans)')], ['serif', L('Serifen (DejaVu Serif)', 'Serif (DejaVu Serif)')], ['cm', L('Computer Modern (wie LaTeX)', 'Computer Modern (as LaTeX)')]];
const LINESTYLES = [['', '—'], ['-', L('durchgezogen', 'solid')], ['--', L('gestrichelt', 'dashed')], [':', L('gepunktet', 'dotted')], ['-.', L('strichpunktiert', 'dash-dot')]];
const LOCS = ['best', 'below', 'outside', 'upper right', 'upper left', 'lower left', 'lower right', 'center right'];
const LOC_DE = { best: 'automatisch', below: 'unter dem Diagramm', 'upper right': 'oben rechts', 'upper left': 'oben links', 'lower left': 'unten links', 'lower right': 'unten rechts', 'center right': 'rechts Mitte', outside: 'rechts daneben' };
const LOC_EN = { best: 'automatic', below: 'below the plot', outside: 'beside the plot' };
const GROUP_DE = { axis_labels: 'Achsenbeschriftungen', tick_labels: 'Skalenbeschriftungen', series_names: 'Legendeneinträge', annotations: 'Texte im Diagramm', lines: 'Linien', markers: 'Marker', areas: 'Flächen und Balken' };
const FRAME_COLORS = [['background', L('Hintergrund', 'Background')], ['plot', L('Diagrammfläche', 'Plot area')], ['axes', L('Achsenlinien', 'Axis lines')], ['ticks', L('Skalenstriche', 'Ticks')], ['grid', L('Gitter', 'Grid')], ['text', L('Beschriftungen und Titel', 'Labels and titles')]];
const KIND = { line: L('Linie', 'Line'), lines: L('Linien', 'Lines'), markers: L('Marker', 'Markers'), area: L('Fläche', 'Area'), bars: L('Balken', 'Bars'), label: L('Wertbeschriftung', 'Value label'), text: L('Text', 'Text'), collection: L('Formen', 'Shapes') };
const LINEISH = new Set(['line', 'lines', 'area', 'bars', 'markers', 'collection']);
const PICK_HINT = L('Punkt anklicken: aus dem Ausgleich nehmen oder wieder aufnehmen', 'click a point to take it out of the fit or put it back');

const num = (v) => (v === '' || v === null || v === undefined || Number.isNaN(+v) ? undefined : +v);
const sig = (v) => +(+v).toPrecision(4);

/** Header cells of the first tabular row (for the column ticks of a table). */
export function tableColumns(tex) {
  const m = String(tex || '').match(/\\begin\{tabular\}\{((?:[^{}]|\{[^{}]*\})*)\}([\s\S]*?)\\end\{tabular\}/);
  if (!m) return [];
  const body = m[2].replace(/\\(toprule|midrule|bottomrule|hline|addlinespace)\b(\[[^\]]*\])?/g, '').replace(/\\cmidrule(\([^)]*\))?\{[^}]*\}/g, '');
  const first = body.split(/\\\\/).find((r) => r.trim());
  if (!first) return [];
  const cells = [];
  let depth = 0;
  let cur = '';
  for (let i = 0; i < first.length; i++) {
    const c = first[i];
    if (c === '\\' && i + 1 < first.length) { cur += c + first[i + 1]; i++; continue; }
    if (c === '{') depth++;
    else if (c === '}') depth = Math.max(0, depth - 1);
    if (c === '&' && depth === 0) { cells.push(cur); cur = ''; continue; }
    cur += c;
  }
  cells.push(cur);
  return cells.map((c) => plain(c.replace(/\\multicolumn\{\d+\}\{[^}]*\}/g, '')) || L('(leer)', '(empty)'));
}

/** The SVG of a preview, safe to put in the page: no scripts, event handlers, outside links or style sheets (the
 *  figure's own sheet would style the whole page). Null when it is not an SVG. */
function cleanSvg(text) {
  const doc = new DOMParser().parseFromString(String(text || ''), 'image/svg+xml');
  const svg = doc.documentElement;
  if (!svg || svg.nodeName.toLowerCase() !== 'svg' || doc.querySelector('parsererror')) return null;
  svg.querySelectorAll('script, foreignObject, style, iframe, a').forEach((n) => n.remove());
  for (const n of [svg, ...svg.querySelectorAll('*')]) {
    for (const a of [...n.attributes]) {
      const nm = a.name.toLowerCase();
      if (nm.startsWith('on')) n.removeAttribute(a.name);
      else if ((nm === 'href' || nm === 'xlink:href') && !/^#|^data:image\/(png|jpeg);base64,/i.test(a.value)) n.removeAttribute(a.name);
    }
  }
  // the module's fonts (DejaVu, Computer Modern) are rarely installed in the browser: fall back to look-alikes
  for (const t of svg.querySelectorAll('text')) {
    const ff = t.style.fontFamily;
    if (ff && !/serif|monospace/i.test(ff.replace(/DejaVu Serif|DejaVu Sans/gi, ''))) {
      t.style.fontFamily = /serif|cmr|cmmi|stix|times/i.test(ff) && !/sans/i.test(ff) ? `${ff}, 'Times New Roman', serif` : `${ff}, Verdana, 'Segoe UI', sans-serif`;
    }
  }
  const vb = (svg.getAttribute('viewBox') || '').split(/[\s,]+/).map(Number);
  svg.removeAttribute('width');
  svg.removeAttribute('height');
  svg.setAttribute('class', 'cus-svg');
  const out = document.importNode(svg, true);
  // the glow of selected elements (a CSS filter function does not apply to parts of an SVG everywhere)
  const NS = 'http://www.w3.org/2000/svg';
  const mk = (tag, attrs) => Object.entries(attrs).reduce((n, [k, v]) => (n.setAttribute(k, v), n), document.createElementNS(NS, tag));
  const filter = mk('filter', { id: 'cus-glow', x: '-20%', y: '-20%', width: '140%', height: '140%' });
  filter.append(mk('feDropShadow', { dx: 0, dy: 0, stdDeviation: 1.4, 'flood-color': '#1a73e8', 'flood-opacity': 0.9 }));
  const defs = mk('defs', {});
  defs.append(filter);
  out.prepend(defs);
  out.dataset.w = vb[2] || 400;
  out.dataset.h = vb[3] || 300;
  return out;
}


/**
 * Open the editing window for piece `item` of result `slug` (an original or one of its variants).
 * Resolves to {slug, item, bundle} of the saved variant, or null when cancelled.
 * `local`: the same window for a figure on a module page, before it is in a report: {man (the bundle), style, image(item),
 * preview(item, style, {signal}), save(item, style)}. There is no variant, caption or place in a document to choose.
 */
export async function openCustomise({ projectId, slug, item, itemKind = '', reloadFromDisk, local = null }) {
  const base = `/api/projects/${projectId}/lab`;
  const all = local ? [local.man] : await api('GET', base);
  const man = all.find((b) => b.slug === slug);
  if (!man) throw new Error(L(`Kein Ergebnis «${slug}» in diesem Bericht`, `No result “${slug}” in this report`));
  const isFork = !!man.fork;
  const origSlug = isFork ? man.fork.of : slug;
  const orig = all.find((b) => b.slug === origSlug) || man;
  const itemId = item || (man.fork && man.fork.item);
  // a figure and a table of one result may share an id (Elementrechner: kinetik-1)
  const it = (orig.items || []).find((i) => i.id === itemId && (itemKind ? i.kind === itemKind : ['figure', 'table', 'text'].includes(i.kind)));
  if (!it) throw new Error(L('Wähle eine Abbildung, Tabelle oder einen Textbaustein dieses Ergebnisses', 'Choose a figure, table or text block of this result'));
  const kind = it.kind;
  const prev = isFork ? man.fork : null;
  const canStyle = kind === 'figure' && orig.source && orig.module !== 'import';

  // a figure styled in its module arrives with that style (it lives in the result's request, so Refresh keeps it)
  const fromModule = orig.source && orig.source.request && orig.source.request.styles && orig.source.request.styles[itemId];
  const st = stateFrom(prev ? prev.style : (local ? local.style : fromModule) || {});
  const place = { width: '', pos: '', align: '', ...((prev && prev.place) || {}) };
  // the caption follows what the figure shows (the module writes it from the shown parts) until the user edits it;
  // only an edited caption is stored with the variant
  const forkIt = isFork ? (man.items || []).find((i) => i.id === itemId && i.kind === kind) : null;
  let capAuto = (forkIt || it).caption || '';
  const ownCap = prev && prev.caption !== undefined && prev.caption !== it.caption && prev.caption !== it.caption_full && prev.caption !== capAuto;
  let caption = ownCap ? prev.caption : capAuto;
  let text = prev && prev.text !== undefined ? prev.text : null;
  const table = { hide: new Set(prev && prev.table ? prev.table.hide || [] : []), digits: prev && prev.table && prev.table.digits !== null && prev.table.digits !== undefined ? prev.table.digits : '' };
  let mode = prev ? prev.mode : 'live';
  let describe = null; // the figure as the module draws it (element keys, axes) before any style
  let nowAxes = []; // per axes where it sits in the shown image, with its limits (drag to zoom)
  let nowLegends = {}; // per axes where its legend sits in the shown image (drag to move)
  let nowPoints = []; // points of a fit where they sit in the shown image: [{option, id, panel, x, y}]
  let pickPoints = false; // a click on the preview takes the nearest point out of the fit or puts it back
  const closedSecs = new Set(); // sections the user folded that would otherwise open by themselves
  let cropMode = false;
  let gidKey = {}; // SVG id of the shown preview -> element key ("@xlabel0" for axis labels)
  let gids = {}; // element key -> SVG ids
  const sel = new Set(); // selected element keys (click, Ctrl adds, Shift a range)
  let anchor = null;
  const find = { q: '', r: '', cs: false };
  let undoReplace = null;
  let prefsRead = false;

  const body = h(`<div class="cus">
    <div class="cus-view"><div class="cus-pv"></div><div class="hint cus-state"></div></div>
    <div class="cus-form"></div>
  </div>`);
  const pv = body.querySelector('.cus-pv');
  const stateEl = body.querySelector('.cus-state');
  const form = body.querySelector('.cus-form');

  // ------------------------------------------------------------ preview with zoom box, crop handles and selection
  /** Show a preview answer: the SVG (changes show at once, elements can be clicked) or else the PNG. */
  function showResult(r) {
    const now = (r.describe && r.describe.now) || {};
    nowAxes = now.axes || [];
    nowLegends = now.legends || {};
    nowPoints = now.points || [];
    gids = now.gids || {};
    gidKey = {};
    for (const [k, ids] of Object.entries(gids)) for (const id of ids) gidKey[id] = k;
    const svg = r.svg ? cleanSvg(r.svg) : null;
    if (svg) {
      // the full width of the pane, but no higher than 60 % of the window (no letterbox: the drag maps to the box)
      svg.style.width = `min(100%, ${((60 * svg.dataset.w) / svg.dataset.h).toFixed(1)}vh)`;
      mountStage(svg);
      liveApply();
    } else if (r.png) {
      const img = new Image();
      img.alt = '';
      img.draggable = false;
      img.src = `data:image/png;base64,${r.png}`;
      mountStage(img);
    } else pv.innerHTML = `<div class="hint">${L('Kein Vorschaubild.', 'No preview image.')}</div>`;
  }
  function mountStage(pic) {
    const stage = h(`<div class="cus-stage${canStyle ? ' can-drag' : ''}${cropMode ? ' cropping' : ''}${pic.tagName === 'IMG' ? '' : ' is-svg'}"><div class="cus-box" hidden></div>${cropMode ? '<div class="cus-crop"><i data-h="w"></i><i data-h="e"></i><i data-h="n"></i><i data-h="s"></i></div>' : ''}</div>`);
    stage.prepend(pic);
    pv.replaceChildren(stage);
    if (canStyle) wireStage(stage, pic);
    drawPicks();
  }

  // ------------------------------------------------------------ points left out of a fitted function
  const secondFigure = () => (compose().others || []).find((x) => st.combine && x.id === st.combine.figure);
  const pointOption = (panel, id) => ((panel ? (secondFigure() || {}).options : compose().options) || []).find((o) => o.id === id && o.kind === 'points');
  const pointStore = (panel) => (panel ? (st.combine.options ||= {}) : st.options);
  /** Take a point out of the fit or put it back; two panels of the same measurement keep the same points. */
  function togglePoint(panel, id, point) {
    const o = pointOption(panel, id);
    if (!o) return;
    if (!flipPoint(o, pointStore(panel), point)) {
      toast(L(`Mindestens ${o.min} Punkte müssen im Ausgleich bleiben`, `At least ${o.min} points must stay in the fit`), 'info', 3000);
      return;
    }
    const twin = pointOption(panel ? 0 : 1, id);
    if (twin && twin.of && twin.of === o.of) setPoints(twin, pointStore(panel ? 0 : 1), pointsOut(o, pointStore(panel)));
    render();
    drawPicks();
    schedule();
  }
  /** Rings on the clickable points while picking: dashed for those left out. */
  function drawPicks() {
    const stage = pv.querySelector('.cus-stage');
    if (!stage) return;
    stage.classList.toggle('picking', pickPoints);
    const svg = stage.querySelector('svg.cus-svg');
    if (!svg) return;
    svg.querySelector('.cus-picks')?.remove();
    if (!pickPoints) return;
    const NS = 'http://www.w3.org/2000/svg';
    const g = document.createElementNS(NS, 'g');
    g.setAttribute('class', 'cus-picks');
    for (const p of nowPoints) {
      const o = pointOption(p.panel, p.option);
      if (!o) continue;
      const ring = document.createElementNS(NS, 'circle');
      ring.setAttribute('cx', p.x * svg.dataset.w);
      ring.setAttribute('cy', p.y * svg.dataset.h);
      ring.setAttribute('r', 6);
      ring.setAttribute('class', pointsOut(o, pointStore(p.panel)).includes(p.id) ? 'cus-pick out' : 'cus-pick');
      g.append(ring);
    }
    svg.append(g);
  }
  /** The point within 14 screen pixels of a click, the nearest first. */
  function pointAt(e, pic) {
    const r = pic.getBoundingClientRect();
    let best = null;
    let dist = 14;
    for (const p of nowPoints) {
      const d = Math.hypot(r.left + p.x * r.width - e.clientX, r.top + p.y * r.height - e.clientY);
      if (d <= dist) {
        dist = d;
        best = p;
      }
    }
    return best;
  }

  /** Change the shown SVG to the form state at once (colour, visibility, width, line style, opacity, size, weight,
   *  plain texts); the module's exact redraw follows. Every change starts from the SVG as it came. */
  function liveApply() {
    const svg = pv.querySelector('svg.cus-svg');
    if (!svg) return;
    svg.querySelectorAll('[data-o]').forEach((n) => (n.dataset.o ? n.setAttribute('style', n.dataset.o) : n.removeAttribute('style')));
    svg.querySelectorAll('[data-ot]').forEach((n) => (n.textContent = n.dataset.ot));
    svg.querySelectorAll('.cus-off, .cus-hl').forEach((n) => n.classList.remove('cus-off', 'cus-hl'));
    const touch = (n) => {
      if (n.dataset.o === undefined) n.dataset.o = n.getAttribute('style') || '';
      return n.style;
    };
    const setText = (g, raw, text) => {
      if (!plainText(text) || !plainText(raw)) return;
      const ts = [...g.querySelectorAll('text')];
      const lines = text.split('\n');
      if (!ts.length || (ts.length !== lines.length && ts.length !== 1)) return;
      ts.forEach((t, k) => {
        if (t.dataset.ot === undefined) t.dataset.ot = t.textContent;
        t.textContent = ts.length === 1 ? text : lines[k];
      });
    };
    const style = (g, d) => {
      if (d.hidden) {
        g.classList.add('cus-off');
        return;
      }
      if (d.alpha !== undefined) touch(g).opacity = d.alpha;
      for (const n of g.querySelectorAll('path, use, rect, circle, ellipse, polygon, polyline, line')) {
        const s = touch(n);
        if (d.color) {
          if (s.stroke && s.stroke !== 'none') s.stroke = d.color;
          if (s.fill && s.fill !== 'none') s.fill = d.color;
        }
        if (n.tagName === 'path' && !n.closest('defs') && s.stroke && s.stroke !== 'none') {
          if (d.lw !== undefined) s.strokeWidth = d.lw;
          if (d.ls) s.strokeDasharray = dashFor(d.ls, d.lw ?? (parseFloat(s.strokeWidth) || 1.5));
        }
      }
      for (const t of g.querySelectorAll('text')) {
        const s = touch(t);
        if (d.color) s.fill = d.color;
        if (d.size !== undefined) s.fontSize = `${d.size}px`;
        if (d.bold !== undefined) s.fontWeight = d.bold ? '700' : '400';
      }
    };
    const byId = (id) => svg.querySelector(`[id="${CSS.escape(id)}"]`);
    for (const e of (describe && describe.elements) || []) {
      const d = effective(st, e);
      for (const id of gids[e.key] || []) {
        const g = byId(id);
        if (!g) continue;
        style(g, d);
        if (d.text !== undefined) setText(g, e.raw, d.text);
      }
    }
    const al = st.groups.axis_labels || {};
    ((describe && describe.axes) || []).forEach((a, i) => {
      for (const k of ['xlabel', 'ylabel']) {
        const g = byId(`cax${i}${k[0]}`);
        if (!g) continue;
        style(g, al);
        const t = (st.axes[i] || {})[k];
        if (t) setText(g, a[k], t);
      }
    });
    for (const k of sel) for (const id of gids[k] || []) byId(id)?.classList.add('cus-hl');
  }

  function wireStage(stage, img) {
    const box = stage.querySelector('.cus-box');
    const crop = stage.querySelector('.cus-crop');
    const ready = () => img.tagName !== 'IMG' || img.complete;
    const frac = (e) => {
      const r = img.getBoundingClientRect();
      return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))];
    };
    const place2 = (el, x0, y0, x1, y1) => {
      const r = img.getBoundingClientRect();
      const s = stage.getBoundingClientRect();
      el.style.left = `${r.left - s.left + Math.min(x0, x1) * r.width}px`;
      el.style.top = `${r.top - s.top + Math.min(y0, y1) * r.height}px`;
      el.style.width = `${Math.abs(x1 - x0) * r.width}px`;
      el.style.height = `${Math.abs(y1 - y0) * r.height}px`;
    };
    const cropRect = () => { const c = st.crop || [0, 0, 0, 0]; return [c[0], c[1], 1 - c[2], 1 - c[3]]; };
    const showCrop = () => { if (crop) { const [a, b, c, d] = cropRect(); place2(crop, a, b, c, d); } };
    if (crop) (ready() ? showCrop() : img.addEventListener('load', showCrop));
    const setCrop = (x0, y0, x1, y1) => {
      const l = Math.min(x0, x1), r = Math.max(x0, x1), t = Math.min(y0, y1), b = Math.max(y0, y1);
      const cl = (v) => Math.min(0.45, Math.max(0, v));
      st.crop = [cl(l), cl(t), cl(1 - r), cl(1 - b)];
      showCrop();
      syncCropInputs();
    };
    stage.onpointerdown = (e) => {
      if (e.button !== 0 || !ready()) return;
      e.preventDefault();
      if (pickPoints && !cropMode) {       // while picking, a click only ever takes or returns a point
        const p = pointAt(e, img);
        if (p) togglePoint(p.panel, p.option, p.id);
        return;
      }
      const legend = !cropMode && e.target.closest && e.target.closest('[id^="cleg"]');
      if (legend && dragLegend(e, stage, img, legend, frac)) return;
      const handle = e.target.dataset && e.target.dataset.h;
      const hit = e.target.closest && e.target.closest('[id^="cel"], [id^="cax"]');
      const mods = { ctrl: e.ctrlKey || e.metaKey, shift: e.shiftKey };
      const [sx, sy] = frac(e);
      const r0 = cropRect();
      stage.setPointerCapture(e.pointerId);
      stage.onpointermove = (m) => {
        const [x, y] = frac(m);
        if (cropMode && handle) {
          const r = [...r0];
          if (handle === 'w') r[0] = x;
          if (handle === 'e') r[2] = x;
          if (handle === 'n') r[1] = y;
          if (handle === 's') r[3] = y;
          setCrop(...r);
        } else if (cropMode) setCrop(sx, sy, x, y);
        else {
          box.hidden = false;
          place2(box, sx, sy, x, y);
        }
      };
      stage.onpointerup = (u) => {
        stage.onpointermove = stage.onpointerup = null;
        box.hidden = true;
        if (cropMode) return;
        const [x, y] = frac(u);
        if (Math.abs(x - sx) < 0.015 && Math.abs(y - sy) < 0.015) {
          clickPreview(hit, mods);        // a click, not a box: select what is under the pointer
          return;
        }
        if (Math.abs(x - sx) < 0.015 || Math.abs(y - sy) < 0.015) return;
        const z = zoomFromBox(nowAxes, sx, sy, x, y);
        if (!z.length) {
          toast(L('Beginne den Rahmen innerhalb eines Diagramms', 'Start the box inside a plot'), 'info', 3000);
          return;
        }
        for (const { i, ...lim } of z) {
          while (st.axes.length <= i) st.axes.push({});
          Object.assign(st.axes[i], lim);
        }
        render();
        runPreview();
      };
    };
  }

  /** Drag a legend on the preview; a double click puts it back. False when this legend cannot be placed. */
  let legendClick = 0;
  function dragLegend(e, stage, svg, g, frac) {
    const i = g.id.slice(4);
    const from = nowLegends[i];
    const ax = nowAxes[+i];
    if (!from || !ax || !ax.box) return false;
    const [sx, sy] = frac(e);
    let dx = 0;
    let dy = 0;
    // the strip under the plot: dropped there, the legend goes below the x axis and the image grows with it
    const zone = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
    zone.setAttribute('x', ax.box[0] * svg.dataset.w);
    zone.setAttribute('y', ax.box[3] * svg.dataset.h);
    zone.setAttribute('width', (ax.box[2] - ax.box[0]) * svg.dataset.w);
    zone.setAttribute('height', Math.max(0, 1 - ax.box[3]) * svg.dataset.h);
    zone.setAttribute('style', 'display:none;fill:var(--accent,#1a73e8);fill-opacity:.12;stroke:var(--accent,#1a73e8);stroke-dasharray:4 3;pointer-events:none');
    svg.append(zone);
    stage.setPointerCapture(e.pointerId);
    stage.onpointermove = (m) => {
      const [x, y] = frac(m);
      dx = x - sx;
      dy = y - sy;
      g.setAttribute('transform', `translate(${dx * svg.dataset.w} ${dy * svg.dataset.h})`);
      zone.style.display = legendGoesBelow(ax.box, from, dy) ? '' : 'none';
    };
    stage.onpointerup = () => {
      stage.onpointermove = stage.onpointerup = null;
      zone.remove();
      if (Math.abs(dx) < 0.006 && Math.abs(dy) < 0.006) {
        g.removeAttribute('transform');
        const now = Date.now();
        if (now - legendClick < 400 && st.legend.at && st.legend.at[i]) {
          delete st.legend.at[i];
          if (!Object.keys(st.legend.at).length) delete st.legend.at;
          render();
          schedule();
        }
        legendClick = now;
        return;
      }
      st.legend.at = { ...(st.legend.at || {}), [i]: legendGoesBelow(ax.box, from, dy) ? 'below' : legendAt(ax.box, from[0] + dx, from[1] + dy) };
      render();
      schedule();
    };
    return true;
  }

  /** Select an element: alone, Ctrl adds or removes it, Shift adds the range from the last one clicked. */
  function select(key, { ctrl = false, shift = false } = {}) {
    const order = ((describe && describe.elements) || []).map((e) => e.key);
    if (shift && anchor) rangeKeys(order, anchor, key).forEach((k) => sel.add(k));
    else if (ctrl) {
      if (sel.has(key)) sel.delete(key);
      else sel.add(key);
      anchor = key;
    } else {
      const only = sel.size === 1 && sel.has(key);
      sel.clear();
      if (!only) sel.add(key);
      anchor = key;
    }
  }
  function clickPreview(hit, mods) {
    const key = hit && gidKey[hit.id];
    if (!key) {
      if (sel.size && !mods.ctrl && !mods.shift) {
        sel.clear();
        render();
        liveApply();
      }
      return;
    }
    const ax = key.match(/^@([xy])label(\d+)$/);
    const sec = ax ? 'axes' : 'elements';
    if (!ax) select(key, mods);
    render();
    const d = form.querySelector(`details[data-sec="${sec}"]`);
    if (d) d.open = true;
    const target = ax ? form.querySelector(`[data-ax="${ax[2]}"] [data-k="${ax[1]}label"]`) : form.querySelector(`[data-el="${CSS.escape(key)}"]`);
    if (target) {
      target.closest('details.cus-elgrp')?.setAttribute('open', '');
      target.scrollIntoView({ block: 'nearest' });
      if (ax) target.focus();
    }
    liveApply();
  }

  // the module's exact redraw: after a short pause in typing, the one before cancelled, the same spec answered from a
  // cache; the shown SVG already follows every change (liveApply)
  let seq = 0;
  let timer = null;
  let ctrl = null;
  const cache = new Map();
  async function runPreview() {
    if (kind !== 'figure') return;
    clearTimeout(timer);
    const my = ++seq;
    const style = canStyle ? buildSpec(st, { noCrop: cropMode }) : {};
    const key = JSON.stringify(style);
    if (ctrl) ctrl.abort();
    ctrl = null;
    let r = cache.get(key);
    if (!r) {
      ctrl = new AbortController();
      stateEl.innerHTML = `${icon('loader')} ${L('Das Modul zeichnet die Abbildung neu…', 'The module redraws the figure…')}`;
      try {
        r = local ? await local.preview(itemId, style, { signal: ctrl.signal }) : await api('POST', `${base}/${slug}/preview`, { item: itemId, style }, { signal: ctrl.signal });
      } catch (e) {
        if (my === seq) stateEl.textContent = e.message;
        return;
      }
      if (my !== seq) return;
      ctrl = null;
      cache.delete(key);
      cache.set(key, r);
      if (cache.size > 24) cache.delete(cache.keys().next().value);
    }
    // what is drawn follows the choices: the element rows and the second figure's options change with them
    const listed = (d) => (d ? `${(d.elements || []).map((e) => e.key).join('|')}#${JSON.stringify(d.compose || null)}` : '');
    const changed = !!r.describe && listed(describe) !== listed(r.describe);
    if (r.describe) describe = r.describe;
    if (changed) {
      for (const k of [...sel]) if (!(describe.elements || []).some((e) => e.key === k)) sel.delete(k);
      render();
    }
    if (r.describe && !prefsRead) {         // a new variant starts with what the user prefers (the unit in the legend)
      prefsRead = true;
      if (!prev && applyRemembered(compose().options, st.options, (id) => savedPref(`option.${id}`))) {
        render();
        schedule();
      }
    }
    if (typeof r.caption === 'string' && caption === capAuto && r.caption !== capAuto) {
      capAuto = caption = r.caption;        // a hidden part leaves the caption (and its sources) with it
      const cap = form.querySelector('[data-cap]');
      if (cap) cap.value = caption;
    }
    showResult(r);
    const now = (r.describe && r.describe.now) || {};
    const d = now.width_mm ? now : (r.describe || {});
    const notes = (now.notes || []).join(' ');
    const tall = Math.round(d.width_mm * (now.image_aspect || d.aspect)); // the image, with a legend below the plot
    stateEl.textContent = [d.width_mm ? L(`${d.width_mm} mm breit · Höhe ${tall} mm`, `${d.width_mm} mm wide · height ${tall} mm`) : '', cropMode ? L('Ränder oder einen neuen Rahmen zum Zuschneiden ziehen', 'drag the edges or a new box to crop') : pickPoints ? PICK_HINT : canStyle ? L('Rahmen im Diagramm zum Zoomen ziehen, Element zum Auswählen anklicken', 'drag a box on the plot to zoom, click an element to select it') : '', notes].filter(Boolean).join(' · ');
  }
  const schedule = () => {
    liveApply();
    clearTimeout(timer);
    timer = setTimeout(runPreview, 450);
  };

  async function tablePreview() {
    const r = await api('GET', fileUrl(projectId, `lab/${origSlug}/${it.file}`), undefined, { raw: true });
    return r.text();
  }

  // ------------------------------------------------------------ form
  const opt = (list, sel) => list.map(([v, l]) => `<option value="${esc(v)}" ${String(v) === String(sel) ? 'selected' : ''}>${esc(l)}</option>`).join('');
  function fontOptions() {
    const fonts = (describe && describe.fonts) || [];
    const extra = st.font && !FONTS.some(([v]) => v === st.font) && !fonts.includes(st.font) ? [st.font] : [];
    return `${opt(FONTS, st.font)}${fonts.length || extra.length ? `<optgroup label="${esc(L('Installierte Schriften', 'Installed fonts'))}">${opt([...extra, ...fonts].map((f) => [f, f]), st.font)}</optgroup>` : ''}`;
  }
  function seriesRows() {
    // older variants styled series by legend name; keep editing them
    const list = Object.keys(st.series).map((label) => ({ label }));
    if (!list.length) return '';
    return `<div class="hint">${L('Serieneinstellungen dieser Variante (nach Legendenname)', 'Series settings of this variant (by legend name)')}</div>${list.map((s) => {
      const d = st.series[s.label] || {};
      return `<div class="cus-ser" data-ser="${esc(s.label)}">
        <input type="color" value="${esc(d.color || '#000000')}" data-k="color" title="${esc(L('Farbe', 'Colour'))}">
        <input class="input sm cus-el-name" data-k="label" value="${esc(d.label ?? '')}" placeholder="${esc(s.label)}" title="${esc(L('Name in der Legende', 'Name in the legend'))}">
        <select class="input sm" data-k="ls" title="${esc(L('Linienart', 'Line style'))}">${opt(LINESTYLES, d.ls || '')}</select>
        <label class="hint" title="${esc(L('Diese Serie weglassen', 'Leave this series out'))}"><input type="checkbox" data-k="hidden" ${d.hidden ? 'checked' : ''}> ${L('ausblenden', 'hide')}</label></div>`;
    }).join('')}`;
  }
  function elementRow(e) {
    const d = st.elements[e.key] || {};
    const isText = e.kind === 'text' || e.kind === 'label';
    const lines = String(d.text || e.raw || '').includes('\n');   // a one-line field would drop the line break
    const name = isText
      ? lines
        ? `<textarea class="input sm cus-el-name" rows="2" data-k="text" placeholder="${esc(e.raw || e.text)}" title="${esc(L('Text', 'Text'))}">${esc(d.text ?? '')}</textarea>`
        : `<input class="input sm cus-el-name" data-k="text" value="${esc(d.text ?? '')}" placeholder="${esc(e.text)}" title="${esc(L('Text', 'Text'))}">`
      : e.named
        ? `<input class="input sm cus-el-name" data-k="label" value="${esc(d.label ?? '')}" placeholder="${esc(e.text)}" title="${esc(L('Name in der Legende', 'Name in the legend'))}">`
        : `<span class="cus-el-name" title="${esc(e.key)}">${esc(e.text)}</span>`;
    const ctl = [
      e.kind === 'line' || e.kind === 'lines' ? `<select class="input sm" data-k="ls" title="${esc(L('Linienart', 'Line style'))}">${opt(LINESTYLES, d.ls || '')}</select>` : '',
      LINEISH.has(e.kind) && e.kind !== 'markers' ? `<input class="input sm num" data-k="lw" value="${esc(d.lw ?? '')}" placeholder="${esc(L('Breite', 'width'))}" title="${esc(L('Linienbreite (pt)', 'Line width (pt)'))}">` : '',
      isText || e.kind === 'markers' || e.kind === 'line' ? `<input class="input sm num" data-k="size" value="${esc(d.size ?? '')}" placeholder="${isText ? 'pt' : L('Marker', 'mark')}" title="${esc(isText ? L('Schriftgrösse (pt)', 'Font size (pt)') : L('Markergrösse', 'Marker size'))}">` : '',
    ].join('');
    const changed = Object.keys(d).length;
    const eff = effective(st, e);
    const gc = (st.groups[e.group] || {}).color;
    return `<div class="cus-el${eff.hidden ? ' off' : ''}${sel.has(e.key) ? ' sel' : ''}" data-el="${esc(e.key)}" title="${esc(L('Zum Auswählen klicken; Strg fügt hinzu, Umschalt wählt einen Bereich', 'Click to select; Ctrl adds, Shift selects a range'))}">
      <input type="checkbox" data-k="show" ${eff.hidden ? '' : 'checked'} title="${esc(L('Anzeigen', 'Show'))}" aria-label="${esc(L('Anzeigen', 'Show'))}">
      <input type="color" value="${esc(d.color || gc || e.color || '#000000')}" data-k="color" title="${esc(L('Farbe', 'Colour'))}" aria-label="${esc(L('Farbe', 'Colour'))}">
      <span class="cus-el-kind">${esc(KIND[e.kind] || e.kind)}</span>${name}<span class="cus-el-ctl">${ctl}</span>
      <button class="btn xs ghost" data-k="reset" title="${esc(L('Wie das Modul es zeichnet', 'As the module draws it'))}" aria-label="${esc(L('Wie das Modul es zeichnet', 'As the module draws it'))}" ${changed ? '' : 'hidden'}>${icon('x')}</button></div>`;
  }
  /** One row per kind of element: a change applies to all of them; an element's own setting still wins. */
  function groupRows() {
    const counts = (describe && describe.groups) || {};
    const els = (describe && describe.elements) || [];
    const textCol = (describe && describe.colors && describe.colors.text) || '#000000';
    const list = GROUPS.filter(([g]) => counts[g]);
    if (!list.length) return '';
    return `<div class="hint">${L('Alle einer Art: eine Änderung für alle.', 'All of a kind: one change for every one of them.')}</div><div class="cus-els cus-grps">${list.map(([g, label, props]) => {
      const d = st.groups[g] || {};
      const rep = d.color || (els.find((e) => e.group === g && e.color) || {}).color || textCol;
      const ctl = [
        props.includes('size') ? `<input class="input sm num" data-k="size" value="${esc(d.size ?? '')}" placeholder="${g === 'markers' ? L('Marker', 'mark') : 'pt'}" title="${esc(g === 'markers' ? L('Markergrösse', 'Marker size') : L('Schriftgrösse (pt)', 'Font size (pt)'))}">` : '',
        props.includes('lw') ? `<input class="input sm num" data-k="lw" value="${esc(d.lw ?? '')}" placeholder="${esc(L('Breite', 'width'))}" title="${esc(L('Linienbreite (pt)', 'Line width (pt)'))}">` : '',
        props.includes('ls') ? `<select class="input sm" data-k="ls" title="${esc(L('Linienart', 'Line style'))}">${opt(LINESTYLES, d.ls || '')}</select>` : '',
        props.includes('alpha') ? `<input class="input sm num" data-k="alpha" value="${esc(d.alpha ?? '')}" placeholder="${esc(L('Deckkraft', 'opacity'))}" title="${esc(L('Deckkraft, 0 bis 1', 'Opacity, 0 to 1'))}">` : '',
        props.includes('bold') ? `<select class="input sm" data-k="bold" title="${esc(L('Schnitt', 'Weight'))}">${opt([['', L('Schnitt', 'weight')], ['1', L('fett', 'bold')], ['0', L('normal', 'normal')]], d.bold === undefined ? '' : d.bold ? '1' : '0')}</select>` : '',
      ].join('');
      return `<div class="cus-el cus-grp${d.hidden ? ' off' : ''}" data-grp="${g}">
        ${props.includes('hidden') ? `<input type="checkbox" data-k="show" ${d.hidden ? '' : 'checked'} title="${esc(L('Alle anzeigen', 'Show all'))}" aria-label="${esc(L('Alle anzeigen', 'Show all'))}">` : '<span class="cus-nochk"></span>'}
        <input type="color" value="${esc(rep)}" data-k="color" title="${esc(L('Farbe aller', 'Colour of all'))}" aria-label="${esc(L('Farbe aller', 'Colour of all'))}">
        <span class="cus-el-name"><b>${esc(L(GROUP_DE[g] || label, label))}</b> <span class="hint">${counts[g]}</span></span><span class="cus-el-ctl">${ctl}</span>
        <button class="btn xs ghost" data-k="reset" title="${esc(L('Wie das Modul sie zeichnet', 'As the module draws them'))}" aria-label="${esc(L('Wie das Modul sie zeichnet', 'As the module draws them'))}" ${Object.keys(d).length ? '' : 'hidden'}>${icon('x')}</button></div>`;
    }).join('')}</div>`;
  }
  /** What can be done to all selected elements at once. */
  function selBar() {
    if (!sel.size) return `<div class="hint cus-selhint">${L('Zeilen oder Elemente in der Vorschau anklicken, um sie auszuwählen; Strg fügt eines hinzu, Umschalt einen Bereich.', 'Click rows or elements in the preview to select them; Ctrl adds one, Shift a range.')}</div>`;
    return `<div class="cus-selbar"><b>${sel.size} ${L('ausgewählt', 'selected')}</b>
      <button class="btn xs" data-sa="show">${L('Anzeigen', 'Show')}</button><button class="btn xs" data-sa="hide">${L('Ausblenden', 'Hide')}</button>
      <input type="color" data-sa="color" title="${esc(L('Farbe der Auswahl', 'Colour of the selected'))}" aria-label="${esc(L('Farbe der Auswahl', 'Colour of the selected'))}">
      <input class="input sm num" data-sa="lw" placeholder="${esc(L('Breite', 'width'))}" title="${esc(L('Linienbreite (pt)', 'Line width (pt)'))}">
      <select class="input sm" data-sa="ls" title="${esc(L('Linienart', 'Line style'))}">${opt(LINESTYLES, '')}</select>
      <input class="input sm num" data-sa="size" placeholder="${esc(L('Grösse', 'size'))}" title="${esc(L('Schrift- oder Markergrösse', 'Font or marker size'))}">
      <input class="input sm num" data-sa="alpha" placeholder="${esc(L('Deckkraft', 'opacity'))}" title="${esc(L('Deckkraft, 0 bis 1', 'Opacity, 0 to 1'))}">
      <button class="btn xs ghost" data-sa="reset" title="${esc(L('Wie das Modul sie zeichnet', 'As the module draws them'))}">${L('Wie gezeichnet', 'As drawn')}</button>
      <button class="btn xs ghost" data-sa="none">${L('Auswahl aufheben', 'Clear selection')}</button></div>`;
  }
  const matchText = (c) => L(`${c.matches} ${c.matches === 1 ? 'Treffer' : 'Treffer'} in ${c.labels} ${c.labels === 1 ? 'Beschriftung' : 'Beschriftungen'}`, `${c.matches} match${c.matches === 1 ? '' : 'es'} in ${c.labels} label${c.labels === 1 ? '' : 's'}`);
  function findRows() {
    const c = countMatches(labelTargets(describe, st), find.q, find.cs);
    return `<div class="cus-find">
      <input class="input sm" data-f="q" value="${esc(find.q)}" placeholder="${esc(L('Suchen', 'Find'))}" aria-label="${esc(L('Suchen', 'Find'))}">
      <input class="input sm" data-f="r" value="${esc(find.r)}" placeholder="${esc(L('Ersetzen durch', 'Replace with'))}" aria-label="${esc(L('Ersetzen durch', 'Replace with'))}">
      <label class="hint"><input type="checkbox" data-f="cs" ${find.cs ? 'checked' : ''}> ${L('Gross-/Kleinschreibung', 'match case')}</label></div>
      <div class="row"><span class="hint" data-f="count">${find.q ? matchText(c) : ''}</span>
      <button class="btn sm" data-act="replace" ${c.matches ? '' : 'disabled'}>${L('Alle ersetzen', 'Replace all')}</button>
      <button class="btn sm ghost" data-act="unreplace" ${undoReplace ? '' : 'hidden'}>${L('Ersetzen rückgängig', 'Undo replace')}</button></div>
      <div class="hint">${L('Durchsucht Texte im Diagramm, Legendennamen, Achsenbeschriftungen und den Titel, LaTeX wie geschrieben.', 'Searches texts in the plot, legend names, axis labels and the title, LaTeX as written.')}</div>`;
  }
  /** The parts the module says the figure shows (envelope, reference curve, field …): switching one off hides its
   *  elements and drops its words and sources from the caption and its sentences from the methods text. */
  const compose = () => (describe && describe.compose) || { parts: it.parts || [], options: [], presets: [], others: [] };
  /** Grouped checkboxes of a figure. `attr`: data-part (this figure) or data-bpart (the second figure). */
  function partList(parts, chosen, attr) {
    const groups = contentGroups(parts, chosen);
    const row = (r) => `<label class="imp-step cus-part${r.on ? ' on' : ''}${r.child ? ' child' : ''}"${r.hint ? ` title="${esc(r.hint)}"` : ''}><input type="checkbox" ${attr}="${esc(r.id)}" ${r.on ? 'checked' : ''}><span>${esc(r.label)}</span></label>`;
    if (groups.length === 1 && !groups[0].name) return `<div class="cus-parts">${groups[0].rows.map(row).join('')}</div>`;
    return groups.map((g) => {
      const sec = `cg-${attr}-${g.name}`;
      return `<details class="cus-cgrp" data-sec="${esc(sec)}" ${g.on && !closedSecs.has(sec) ? 'open' : ''}><summary>${esc(g.name)} <span class="hint">${g.on}/${g.total}</span></summary><div class="cus-parts">${g.rows.map(row).join('')}</div></details>`;
    }).join('');
  }
  /** Which points are in a fit: one chip per point, or a click on the point in the preview. Unfolds when one is out. */
  function pointsBlock(o, now, panel) {
    const out = pointsOut(o, now);
    const sec = `pts-${panel}-${o.id}`;
    const chips = o.choices.map(([v, l]) => `<button type="button" class="cus-chip${out.includes(v) ? '' : ' on'}" data-point="${esc(v)}" data-popt="${esc(o.id)}" data-panel="${panel}" aria-pressed="${out.includes(v) ? 'false' : 'true'}">${esc(l)}</button>`).join('');
    return `<details class="cus-cgrp" data-sec="${esc(sec)}" ${out.length && !closedSecs.has(sec) ? 'open' : ''}><summary>${esc(o.label)} <span class="hint">${o.choices.length - out.length} ${L('von', 'of')} ${o.choices.length}</span></summary>
      <div class="cus-presets"><button type="button" class="cus-chip${pickPoints ? ' on' : ''}" data-pick aria-pressed="${pickPoints}">${L('In der Vorschau anklicken', 'Click on the preview')}</button>${out.length ? `<button type="button" class="cus-chip" data-pall="${esc(o.id)}" data-panel="${panel}">${L('Alle aufnehmen', 'Include all')}</button>` : ''}</div>
      <div class="cus-presets">${chips}</div>${o.hint ? `<div class="hint">${esc(o.hint)}</div>` : ''}</details>`;
  }
  const optionRows = (options, now, attr, parts, shown) => (options || []).map((o) => {
    if (o.kind === 'points') {
      const need = o.needs && (parts || []).find((p) => p.id === o.needs);   // without the fit line there is nothing to change
      return need && !partOn(need, shown) ? '' : pointsBlock(o, now, attr === 'data-bopt' ? 1 : 0);
    }
    return `<label class="cus-optrow" ${o.note ? `title="${esc(o.note)}"` : ''}>${esc(o.label)} <select class="input sm" ${attr}="${esc(o.id)}" ${o.note ? 'disabled' : ''}>${opt(o.choices, now[o.id] ?? o.default)}</select></label>${o.note ? `<div class="hint">${esc(o.note)}</div>` : ''}`;
  }).join('');
  /** What the figure shows: quick sets, the module's options and one checkbox per thing it can draw. */
  function contentBlock() {
    const c = compose();
    if (!(c.parts || []).length && !(c.options || []).length) return '';
    const groups = contentGroups(c.parts, st.parts);
    const on = groups.reduce((n, g) => n + g.on, 0);
    const total = (c.parts || []).length;
    const presets = (c.presets || []).length ? `<div class="cus-presets">${c.presets.map((p) => `<button type="button" class="cus-chip${presetActive(st.parts, c.parts, p) ? ' on' : ''}" data-preset="${esc(p.id)}">${esc(p.label)}</button>`).join('')}</div>` : '';
    return `<details class="cus-content" data-sec="content" ${closedSecs.has('content') ? '' : 'open'}><summary>${L('Was die Abbildung zeigt', 'What the figure shows')} ${total ? `<span class="hint">${on} ${L('von', 'of')} ${total}</span>` : ''}</summary>
      ${presets}${optionRows(c.options, st.options, 'data-opt', c.parts, st.parts)}${partList(c.parts, st.parts, 'data-part')}
      <div class="hint">${L('Was aus ist, wird nicht gezeichnet; Legende, Quellen und Methodensätze folgen der Auswahl.', 'What is off is not drawn; caption, sources and methods sentences follow the choice.')}</div></details>`;
  }
  /** A second figure of this result beside or below the first, with its own choices. */
  function secondBlock() {
    const others = compose().others || [];
    if (!others.length) return '';
    const cb = st.combine || {};
    const o = others.find((x) => x.id === cb.figure);
    const list = [['', L('keines', 'none')], ...others.map((x) => [x.id, plain(x.name)])];
    const more = o ? `<div class="cus-grid">
        <label>${L('Anordnung', 'Layout')} <select class="input sm" data-cb="layout">${opt([['side', L('nebeneinander', 'side by side')], ['stack', L('übereinander', 'stacked')]], cb.layout || 'side')}</select></label>
        <label>${L('Grösse des zweiten', 'Size of the second')} <input type="range" min="0.5" max="2" step="0.1" data-cb="ratio" value="${esc(cb.ratio ?? 1)}"></label>
        <label class="cus-check"><input type="checkbox" data-cb="letters" ${cb.letters === false ? '' : 'checked'}> ${L('(a) und (b)', '(a) and (b)')}</label></div>
        ${optionRows(o.options, cb.options || {}, 'data-bopt', o.parts, cb.parts || {})}${partList(o.parts, cb.parts || {}, 'data-bpart')}` : '';
    return `<details data-sec="second" ${o ? 'open' : ''}><summary>${L('Zweites Diagramm', 'Second plot')} ${o ? `<span class="hint">${esc(plain(o.name).slice(0, 34))}</span>` : ''}</summary>
      <label>${L('Daneben zeigen', 'Show alongside')} <select class="input sm" data-cb="figure">${opt(list, cb.figure || '')}</select></label>${more}</details>`;
  }
  function legendBlock() {
    const dragged = Object.values(st.legend.at || {});
    const allBelow = dragged.length > 0 && dragged.every((v) => v === 'below') && dragged.length >= Object.keys(nowLegends).length;
    const moved = dragged.length > 0 && !allBelow;
    const where = moved ? '' : allBelow ? 'below' : st.legend.loc || '';
    return `<details data-sec="legend"><summary>${L('Legende und Beschriftungen', 'Legend and labels')}</summary>
      <div class="cus-grid">
        <label>${L('Legende', 'Legend')} <select class="input sm" data-lg="show">${opt([['', L('wie gezeichnet', 'as drawn')], ['1', L('anzeigen', 'show')], ['0', L('ausblenden', 'hide')]], st.legend.show === undefined ? '' : st.legend.show ? '1' : '0')}</select></label>
        <label>${L('Position', 'Position')} <select class="input sm" data-lg="loc">${opt([['', moved ? L('verschoben', 'moved') : L('wie gezeichnet', 'as drawn')], ...LOCS.map((l) => [l, L(LOC_DE[l] || l, LOC_EN[l] || l)])], where)}</select></label>
        <label>${L('Spalten', 'Columns')} <select class="input sm" data-lg="ncol">${opt([['', where === 'below' ? L('so viele, wie passen', 'as many as fit') : L('wie gezeichnet', 'as drawn')], ['1', '1'], ['2', '2'], ['3', '3'], ['4', '4']], st.legend.ncol || '')}</select></label>
        <label class="cus-check"><input type="checkbox" data-lg="frame" ${st.legend.frame ? 'checked' : ''}> ${L('Rahmen', 'frame')}</label></div>
      <div class="hint">${L('Zieh die Legende in der Vorschau an jede Stelle. Unter die x-Achse gezogen rastet sie dort ein, und das Bild wächst mit. Ein Doppelklick setzt sie zurück.', 'Drag the legend anywhere on the preview. Dropped under the x axis it snaps there and the image grows with it. A double click puts it back.')}</div>
      <button class="btn sm ghost" data-act="legreset" ${dragged.length ? '' : 'hidden'}>${L('Legende zurücksetzen', 'Reset legend')}</button>
      <label class="cus-check"><input type="checkbox" data-spread ${(st.spread ?? !!compose().spread) ? 'checked' : ''}> ${L('Überlappende Nummern entzerren', 'Spread overlapping numbers')}</label></details>`;
  }
  /** Reference curves on this figure: on or off, colour, name; more are added in the shared window. */
  function refsBlock() {
    const list = st.overlays || [];
    const on = list.filter((c) => c.on !== false).length;
    const rows = list.map((c, i) => `<div class="cus-ref" data-ref="${i}" style="display:flex;align-items:center;gap:6px;margin:3px 0">
        <input type="checkbox" data-rf="on" ${c.on !== false ? 'checked' : ''} aria-label="${esc(L('Einblenden', 'Show'))}: ${esc(c.name)}">
        <input type="color" data-rf="color" value="${esc(c.color)}" aria-label="${esc(L('Farbe', 'Colour'))}: ${esc(c.name)}">
        <input class="input sm" style="flex:1;min-width:0" data-rf="name" value="${esc(c.name)}" aria-label="${esc(L('Name', 'Name'))}">
        <select class="input sm" style="width:auto" data-rf="ls" aria-label="${esc(L('Linie', 'Line'))}">${opt([['--', '- -'], ['-.', '- ·'], [':', '···'], ['-', '—']], c.ls)}</select>
        <button class="btn sm ghost" data-rfdel title="${esc(L('Entfernen', 'Remove'))}" aria-label="${esc(L('Entfernen', 'Remove'))}: ${esc(c.name)}">×</button></div>`).join('');
    return `<details data-sec="refs" ${list.length ? 'open' : ''}><summary>${L('Referenzen', 'References')} ${list.length ? `<span class="hint">${on} ${L('von', 'of')} ${list.length}</span>` : ''}</summary>
      ${rows}<button class="btn sm" data-rfadd ${list.length >= 8 ? 'disabled' : ''}>${L('+ Referenz', '+ Reference')}</button></details>`;
  }
  function elementRows() {
    const els = (describe && describe.elements) || [];
    if (!els.length) return `<div class="hint">${describe ? L('Nichts gezeichnet, das einzeln gestaltet werden kann.', 'Nothing drawn that can be styled one by one.') : L('Die Elemente erscheinen nach der ersten Vorschau.', 'The elements appear after the first preview.')}</div>`;
    const groups = new Map();
    for (const e of els) {
      const g = e.ax === null || e.ax === undefined ? 'f' : e.ax;
      if (!groups.has(g)) groups.set(g, []);
      groups.get(g).push(e);
    }
    const multi = groups.size > 1;
    return [...groups.entries()].map(([g, list]) => {
      const rows = list.map(elementRow).join('');
      if (!multi) return rows;
      const hidden = list.filter((e) => effective(st, e).hidden).length;
      return `<details class="cus-elgrp" data-sec="el-${g}"><summary>${g === 'f' ? L('Abbildungstexte', 'Figure texts') : `${L('Diagramm', 'Plot')} ${+g + 1}`} <span class="hint">${list.length} ${L(list.length === 1 ? 'Element' : 'Elemente', list.length === 1 ? 'element' : 'elements')}${hidden ? L(`, ${hidden} ausgeblendet`, `, ${hidden} hidden`) : ''}</span></summary>${rows}</details>`;
    }).join('');
  }
  function colorRows() {
    const now = (describe && describe.colors) || {};
    return FRAME_COLORS.map(([k, l]) => `<label class="cus-col"><input type="color" data-fcol="${k}" value="${esc(st.colors[k] || now[k] || '#000000')}"> ${esc(l)}${st.colors[k] ? ` <span class="hint">${L('geändert', 'changed')}</span>` : ''}</label>`).join('');
  }
  function axesRows() {
    const ax = ((describe && describe.axes) || []).map((a, i) => ({ a, i })).filter(({ a }) => Object.keys(a).length);
    if (!ax.length) return `<div class="hint">${L('Die Achsen erscheinen nach der ersten Vorschau.', 'The axes appear after the first preview.')}</div>`;
    return ax.map(({ a, i }) => {
      const s = st.axes[i] || {};
      const lim = (v) => (v === undefined || v === null ? '' : sig(v));
      return `<div class="cus-ax" data-ax="${i}">${ax.length > 1 ? `<div class="hint">${L('Diagramm', 'Plot')} ${i + 1}</div>` : ''}
        <label>${L('x-Beschriftung', 'x label')} <input class="input sm" data-k="xlabel" value="${esc(s.xlabel || '')}" placeholder="${esc(plain(a.xlabel))}"></label>
        <label>${L('y-Beschriftung', 'y label')} <input class="input sm" data-k="ylabel" value="${esc(s.ylabel || '')}" placeholder="${esc(plain(a.ylabel))}"></label>
        <label>${L('x von', 'x from')} <input class="input sm num" data-k="xmin" value="${esc(s.xmin ?? '')}" placeholder="${lim(a.xlim && a.xlim[0])}"> ${L('bis', 'to')} <input class="input sm num" data-k="xmax" value="${esc(s.xmax ?? '')}" placeholder="${lim(a.xlim && a.xlim[1])}"></label>
        <label>${L('y von', 'y from')} <input class="input sm num" data-k="ymin" value="${esc(s.ymin ?? '')}" placeholder="${lim(a.ylim && a.ylim[0])}"> ${L('bis', 'to')} <input class="input sm num" data-k="ymax" value="${esc(s.ymax ?? '')}" placeholder="${lim(a.ylim && a.ylim[1])}"></label>
        <span class="cus-checks"><label><input type="checkbox" data-k="xlog" ${s.xlog ? 'checked' : ''}> ${L('x logarithmisch', 'x log')}</label>
        <label><input type="checkbox" data-k="ylog" ${s.ylog ? 'checked' : ''}> ${L('y logarithmisch', 'y log')}</label>
        <label><input type="checkbox" data-k="grid" ${s.grid === false ? '' : s.grid || (s.grid === undefined && a.grid) ? 'checked' : ''}> ${L('Gitter', 'grid')}</label></span></div>`;
    }).join('');
  }
  const pct = (v) => Math.round((v || 0) * 1000) / 10;
  function cropRows() {
    const c = st.crop || [0, 0, 0, 0];
    return `<div class="cus-grid">${[L('links', 'left'), L('oben', 'top'), L('rechts', 'right'), L('unten', 'bottom')].map((s, k) => `<label>${L('Zuschnitt', 'Cut')} ${s} (%) <input class="input sm num" data-crop="${k}" value="${pct(c[k]) || ''}" placeholder="0"></label>`).join('')}</div>
      <div class="row"><button class="btn sm" data-act="crop">${cropMode ? L('Zuschneiden beenden', 'Done cropping') : L('In der Vorschau zuschneiden', 'Crop on the preview')}</button>
      <button class="btn sm ghost" data-act="uncrop" ${st.crop ? '' : 'disabled'}>${L('Kein Zuschnitt', 'No crop')}</button></div>`;
  }
  function syncCropInputs() {
    const c = st.crop || [0, 0, 0, 0];
    form.querySelectorAll('[data-crop]').forEach((el) => (el.value = pct(c[+el.dataset.crop]) || ''));
  }
  function placeRows() {
    const w = place.width === 'full' ? 100 : place.width ? Math.round(place.width * 100) : Math.round((+it.width || 0.9) * 100);
    return `<div class="cus-grid">
      <label class="cus-span">${L('Breite', 'Width')} <span class="row cus-plw"><input type="range" min="10" max="100" step="5" data-pl="width" value="${w}" ${place.width === 'full' ? 'disabled' : ''}> <span class="hint" data-plw>${place.width === 'full' ? L('Seite', 'page') : `${w} %${place.width ? '' : L(' (wie eingefügt)', ' (as inserted)')}`}</span></span></label>
      <label class="cus-span cus-check"><input type="checkbox" data-pl="full" ${place.width === 'full' ? 'checked' : ''}> ${L('über beide Spalten (figure*)', 'across both columns (figure*)')}</label>
      <label>${L('Position', 'Position')} <select class="input sm" data-pl="pos">${opt([['', L('wie eingefügt', 'as inserted')], ...PLACE_POS.map(([v, en, de]) => [v, L(de, en)])], place.pos)}</select></label>
      <label>${L('Ausrichtung', 'Alignment')} <select class="input sm" data-pl="align">${opt([['', L('wie eingefügt (zentriert)', 'as inserted (centred)')], ...PLACE_ALIGN.map(([v, en, de]) => [v, L(de, en)])], place.align)}</select></label></div>
      <div class="hint">${L('Wird beim Speichern dort angewendet, wo diese Variante in deinem Text steht, und beim Einfügen verwendet. Um eine Abbildung zu ändern, die schon im Text steht, klicke dort mit der rechten Maustaste und wähle «Anpassen».', 'Applied where this variant is in your text when you save, and used when you insert it. To change a figure already in the text, right-click it there and choose Customise.')}</div>`;
  }

  function render() {
    const open = new Set([...form.querySelectorAll('details[open]')].map((d) => d.dataset.sec));
    const capRow = kind === 'text' || local ? '' : `<label class="cus-cap">${L('Legende', 'Caption')} <span class="hint">${L('LaTeX; <code>\\cite{…}</code> für die Quellen beibehalten', 'LaTeX; keep <code>\\cite{…}</code> for the sources')}</span>
      <textarea class="input" rows="3" data-cap>${esc(caption)}</textarea></label>`;
    let parts = '';
    let first = '';     // what the figure shows comes before its wording and layout
    if (kind === 'figure') {
      if (canStyle) first = `${contentBlock()}${secondBlock()}${refsBlock()}${legendBlock()}`;
      parts = canStyle ? `
        <label>${L('Zeitschrift oder Layout', 'Journal or layout')} <select class="input sm" data-st="preset">${opt(PRESETS, st.preset)}</select></label>
        <details data-sec="size"><summary>${L('Grösse und Schrift', 'Size and font')}</summary><div class="cus-grid">
          <label>${L('Breite (mm)', 'Width (mm)')} <input class="input sm num" data-st="width_mm" value="${esc(st.width_mm)}" placeholder="${describe ? describe.width_mm : ''}"></label>
          <label>${L('Höhe/Breite', 'Height/width')} <input class="input sm num" data-st="aspect" value="${esc(st.aspect)}" placeholder="${describe ? describe.aspect : ''}"></label>
          <label>${L('Schrift', 'Font')} <select class="input sm" data-st="font">${fontOptions()}</select></label>
          <label>${L('Schriftgrösse (pt)', 'Font size (pt)')} <input class="input sm num" data-st="font_size" value="${esc(st.font_size)}"></label>
          <label>${L('Linienbreite (pt)', 'Line width (pt)')} <input class="input sm num" data-st="line_width" value="${esc(st.line_width)}"></label></div></details>
        <details data-sec="elements"><summary>${L('Linien, Beschriftungen und Flächen', 'Lines, labels and areas')}</summary>
          <label>${L('Palette für benannte Serien', 'Palette for named series')} <select class="input sm" data-st="palette">${opt(PALETTES, st.palette)}</select></label>
          ${groupRows()}
          <div class="hint">${L('Einzeln: ankreuzen zum Anzeigen, Farbe wählen, umbenennen oder Text ändern.', 'One by one: tick to show, pick a colour, rename or change the text.')}</div>
          ${selBar()}
          <div class="cus-els">${elementRows()}</div>${seriesRows()}</details>
        <details data-sec="find"><summary>${L('Suchen und Ersetzen in Beschriftungen', 'Find and replace in labels')}</summary>${findRows()}</details>
        <details data-sec="colour"><summary>${L('Rahmenfarben', 'Frame colours')}</summary><div class="cus-fcols">${colorRows()}</div>
          <button class="btn sm ghost" data-act="nocolors" ${Object.keys(st.colors).length ? '' : 'disabled'}>${L('Modulfarben', 'Module colours')}</button></details>
        <details data-sec="axes"><summary>${L('Achsen, Zoom und Titel', 'Axes, zoom and title')}</summary>
          <div class="hint">${L('Ziehe einen Rahmen auf der Vorschau, um nur diesen Bereich zu zeigen; die Grenzen unten ändern sich mit.', 'Drag a box on the preview to show only that area; the limits below change with it.')}</div>
          <button class="btn sm ghost" data-act="unzoom">${L('Zoom zurücksetzen', 'Reset zoom')}</button>
          <div class="cus-axes">${axesRows()}</div>
          <div class="cus-grid">
            <label>${L('Titel', 'Title')} <input class="input sm" data-st="title" value="${esc(st.title)}" placeholder="${esc(describe ? plain(describe.title) : '')}" ${st.noTitle ? 'disabled' : ''}></label>
            <label><input type="checkbox" data-st="noTitle" ${st.noTitle ? 'checked' : ''}> ${L('kein Titel', 'no title')}</label></div></details>
        <details data-sec="crop"><summary>${L('Zuschneiden', 'Crop')}</summary>${cropRows()}</details>`
        : `<div class="hint">${L('Dieses Ergebnis hat keine gespeicherte Messung, daher kann das Modul die Abbildung nicht neu zeichnen. Legende und Platzierung kannst du weiterhin ändern.', 'This result has no stored measurement, so the module cannot redraw the figure. You can still change the caption and the placement.')}</div>`;
      if (!local) parts += `<details data-sec="place"><summary>${L('Platzierung im Dokument', 'Place in the document')}</summary>${placeRows()}</details>`;
    } else if (kind === 'table') {
      parts = `<div class="cus-cols"><div class="hint">${L('Beizubehaltende Spalten', 'Columns to keep')}</div><div class="cus-collist">${icon('loader')}</div></div>
        <label>${L('Dezimalstellen einfacher Zahlen', 'Decimals of plain numbers')} <input class="input sm num" data-digits value="${esc(table.digits)}" placeholder="${esc(L('wie berechnet', 'as computed'))}"></label>`;
    } else {
      parts = `<label class="cus-text">${L('Text', 'Text')} <span class="hint">${L('LaTeX; diese Variante behält deine Formulierung, wenn das Original aktualisiert wird', 'LaTeX; this variant keeps your wording when the original is refreshed')}</span>
        <textarea class="input mono" rows="16" data-text>${esc(text ?? '')}</textarea></label>`;
    }
    form.innerHTML = `${first}${capRow}${parts}${local ? '' : `
      <fieldset class="cus-mode"><legend>${L('Variante behalten', 'Keep the variant')}</legend>
        <label title="${esc(L('Aktualisieren des Originals zeichnet diese Variante mit den neuen Daten neu', 'Refresh of the original redraws this variant with the new data'))}"><input type="radio" name="cus-mode" value="live" ${mode === 'live' ? 'checked' : ''}> ${L('live: folgt dem Original', 'live: follows the original')}</label>
        <label title="${esc(L('Eingefroren wie jetzt; aktualisiere sie einzeln, wenn du möchtest', 'Frozen as it is now; refresh it on its own when you want'))}"><input type="radio" name="cus-mode" value="snapshot" ${mode === 'snapshot' ? 'checked' : ''}> ${L('Momentaufnahme: bleibt wie sie ist', 'snapshot: stays as it is')}</label></fieldset>`}`;
    form.querySelectorAll('details').forEach((d) => { if (open.has(d.dataset.sec)) d.open = true; });
    wire();
  }

  function wire() {
    const cap = form.querySelector('[data-cap]');
    if (cap) cap.oninput = () => (caption = cap.value);
    const redo = () => {
      render();
      schedule();
    };
    const c = compose();
    form.querySelectorAll('[data-ref]').forEach((row) => {
      const cv = st.overlays[+row.dataset.ref];
      row.querySelectorAll('[data-rf]').forEach((el) => (el.onchange = () => {
        const k = el.dataset.rf;
        cv[k] = k === 'on' ? el.checked : k === 'name' ? el.value.trim() || cv.name : el.value;
        redo();
      }));
      row.querySelector('[data-rfdel]').onclick = (e) => {
        e.preventDefault();
        st.overlays.splice(+row.dataset.ref, 1);
        redo();
      };
    });
    const addRef = form.querySelector('[data-rfadd]');
    if (addRef) addRef.onclick = async (e) => {
      e.preventDefault();
      try {
        const mod = local ? local.man.module : man.module;
        const { openOverlayAdd } = await import('/lab/overlay.mjs');
        const unitIn = (s) => (/[[(]([^[\]()]+)[\])]\s*$/.exec(plain(s || '')) || [])[1] || '';
        const axes = ((describe && describe.axes) || []).map((a) => (a && Object.keys(a).length ? { ...a, xunit: unitIn(a.xlabel), yunit: unitIn(a.ylabel) } : null));
        openOverlayAdd({
          module: mod, lang: locale().startsWith('en') ? 'en' : 'de', used: st.overlays, axes, own: [],
          api: (method, url, body) => api(method, url, body),
          onAdd: (curves) => {
            st.overlays.push(...curves);
            redo();
          },
        });
      } catch (err) {
        toast(err.message, 'error', 8000);
      }
    };
    form.querySelectorAll('details.cus-cgrp, details.cus-content').forEach((d) => {
      d.ontoggle = () => (d.open ? closedSecs.delete(d.dataset.sec) : closedSecs.add(d.dataset.sec));
    });
    form.querySelectorAll('[data-part]').forEach((el) => (el.onchange = () => {
      setPart(st, describe, el.dataset.part, el.checked, (c.parts || []).find((p) => p.id === el.dataset.part));
      redo();
    }));
    form.querySelectorAll('[data-preset]').forEach((el) => (el.onclick = () => {
      const p = c.presets.find((x) => x.id === el.dataset.preset);
      for (const part of c.parts) if (p.on.includes(part.id)) setPart(st, describe, part.id, true, part);
      applyPreset(st.parts, c.parts, p);
      for (const [k, v] of Object.entries(p.options || {})) st.options[k] = v;
      redo();
    }));
    const setOption = (store, list, id, value, axis) => {
      const o = (list || []).find((x) => x.id === id);
      rescaleRange(axis, o, store[id] ?? (o && o.default), value);
      if (o && value === o.default) delete store[id];
      else store[id] = value;
      if (o && o.remember) savedPref(`option.${id}`, value);
    };
    form.querySelectorAll('[data-opt]').forEach((el) => (el.onchange = () => {
      setOption(st.options, c.options, el.dataset.opt, el.value, st.axes[0]);
      redo();
    }));
    form.querySelectorAll('[data-point]').forEach((el) => (el.onclick = () => togglePoint(+el.dataset.panel, el.dataset.popt, el.dataset.point)));
    form.querySelectorAll('[data-pall]').forEach((el) => (el.onclick = () => {
      const panel = +el.dataset.panel;
      setPoints(pointOption(panel, el.dataset.pall), pointStore(panel), []);
      if (!pointsOut(pointOption(panel, el.dataset.pall), pointStore(panel)).length) {
        const twin = pointOption(panel ? 0 : 1, el.dataset.pall);
        if (twin && twin.of && twin.of === pointOption(panel, el.dataset.pall).of) setPoints(twin, pointStore(panel ? 0 : 1), []);
      }
      redo();
      drawPicks();
    }));
    form.querySelectorAll('[data-pick]').forEach((el) => (el.onclick = () => {
      pickPoints = !pickPoints;
      if (pickPoints && !nowPoints.length) toast(L('In dieser Ansicht sind keine Punkte zu sehen.', 'This view shows no points.'), 'info', 3000);
      if (pickPoints && cropMode) cropMode = false;
      stateEl.textContent = pickPoints ? PICK_HINT : '';
      render();
      drawPicks();
    }));
    const second = secondFigure;
    form.querySelectorAll('[data-cb]').forEach((el) => (el.onchange = () => {
      const k = el.dataset.cb;
      if (k === 'figure') {
        st.combine = el.value ? { figure: el.value, layout: (st.combine && st.combine.layout) || 'side', parts: {}, options: {} } : null;
        if (st.combine) {
          applyRemembered((second() || {}).options, st.combine.options, (id) => savedPref(`option.${id}`));
          for (const o of (second() || {}).options || []) {   // the same measurement starts with the same points left out
            const first = o.kind === 'points' && pointOption(0, o.id);
            if (first && first.of && first.of === o.of) setPoints(o, st.combine.options, pointsOut(first, st.options));
          }
        }
      } else if (k === 'letters') st.combine.letters = el.checked;
      else if (k === 'ratio') st.combine.ratio = +el.value;
      else st.combine[k] = el.value;
      redo();
    }));
    form.querySelectorAll('[data-bopt]').forEach((el) => (el.onchange = () => {
      setOption((st.combine.options ||= {}), (second() || {}).options, el.dataset.bopt, el.value, st.axes[1]);
      redo();
    }));
    form.querySelectorAll('[data-bpart]').forEach((el) => (el.onchange = () => {
      const def = ((second() || {}).parts || []).find((p) => p.id === el.dataset.bpart) || { id: el.dataset.bpart };
      choosePart((st.combine.parts ||= {}), def, el.checked);
      redo();
    }));
    const spreadEl = form.querySelector('[data-spread]');
    if (spreadEl) spreadEl.onchange = () => {
      st.spread = spreadEl.checked;
      schedule();
    };
    form.querySelectorAll('[name=cus-mode]').forEach((r) => (r.onchange = () => (mode = r.value)));
    form.querySelectorAll('[data-st]').forEach((el) => {
      el.onchange = el.oninput = () => {
        const k = el.dataset.st;
        st[k] = el.type === 'checkbox' ? el.checked : el.value;
        if (k === 'noTitle') form.querySelector('[data-st=title]').disabled = el.checked;
        schedule();
      };
    });
    form.querySelectorAll('[data-lg]').forEach((el) => {
      el.onchange = () => {
        const k = el.dataset.lg;
        if (k === 'frame') st.legend.frame = el.checked;
        else if (el.value === '') delete st.legend[k];
        else st.legend[k] = k === 'show' ? el.value === '1' : k === 'ncol' ? +el.value : el.value;
        if (k === 'loc') {                  // a chosen position replaces a dragged one
          delete st.legend.at;
          render();
        }
        schedule();
      };
    });
    form.querySelectorAll('[data-ser]').forEach((row) => {
      row.querySelectorAll('[data-k]').forEach((el) => {
        el.onchange = el.oninput = () => {
          const d = (st.series[row.dataset.ser] ||= {});
          d[el.dataset.k] = el.type === 'checkbox' ? el.checked : el.value;
          schedule();
        };
      });
    });
    const elOf = Object.fromEntries(((describe && describe.elements) || []).map((e) => [e.key, e]));
    form.querySelectorAll('[data-el]').forEach((row) => {
      const key = row.dataset.el;
      row.onclick = (ev) => {
        if (ev.target.closest('input, select, button, textarea, label')) return;
        select(key, { ctrl: ev.ctrlKey || ev.metaKey, shift: ev.shiftKey });
        render();
        liveApply();
      };
      row.querySelectorAll('[data-k]').forEach((el) => {
        const k = el.dataset.k;
        if (k === 'reset') {
          el.onclick = () => {
            delete st.elements[key];
            render();
            schedule();
          };
          return;
        }
        el.onchange = el.oninput = () => {
          const d = (st.elements[key] ||= {});
          if (k === 'show') {
            const grpHidden = !!(st.groups[(elOf[key] || {}).group] || {}).hidden || !!(st.parts[(elOf[key] || {}).part] || {}).hidden;
            delete d.hidden;
            if (el.checked && grpHidden) d.hidden = false;      // shown although its kind is hidden
            if (!el.checked && !grpHidden) d.hidden = true;
            row.classList.toggle('off', !el.checked);
          } else if (el.value === '') delete d[k];
          else d[k] = el.value;
          if (!Object.keys(d).length) delete st.elements[key];
          row.querySelector('[data-k=reset]').hidden = !st.elements[key];
          schedule();
        };
      });
    });
    form.querySelectorAll('[data-grp]').forEach((row) => {
      const g = row.dataset.grp;
      row.querySelectorAll('[data-k]').forEach((el) => {
        const k = el.dataset.k;
        if (k === 'reset') {
          el.onclick = () => {
            delete st.groups[g];
            render();
            schedule();
          };
          return;
        }
        el.oninput = () => {
          const d = (st.groups[g] ||= {});
          if (k === 'show') {
            if (el.checked) delete d.hidden;
            else d.hidden = true;
            row.classList.toggle('off', !el.checked);
          } else if (k === 'bold') {
            if (el.value === '') delete d.bold;
            else d.bold = el.value === '1';
          } else if (el.value === '') delete d[k];
          else d[k] = el.value;
          if (!Object.keys(d).length) delete st.groups[g];
          row.querySelector('[data-k=reset]').hidden = !st.groups[g];
          schedule();
        };
        el.onchange = () => {
          el.oninput();
          render();            // the rows below show the new state of their kind
        };
      });
    });
    form.querySelectorAll('[data-sa]').forEach((el) => {
      const k = el.dataset.sa;
      const each = (fn) => {
        for (const key of sel) {
          const d = (st.elements[key] ||= {});
          fn(d, elOf[key] || {});
          if (!Object.keys(d).length) delete st.elements[key];
        }
      };
      if (el.tagName === 'BUTTON') {
        el.onclick = () => {
          if (k === 'none') sel.clear();
          else if (k === 'reset') each((d) => Object.keys(d).forEach((p) => delete d[p]));
          else
            each((d, e) => {
              const grpHidden = !!(st.groups[e.group] || {}).hidden || !!(st.parts[e.part] || {}).hidden;
              delete d.hidden;
              if (k === 'show' && grpHidden) d.hidden = false;
              if (k === 'hide' && !grpHidden) d.hidden = true;
            });
          render();
          schedule();
        };
        return;
      }
      el.oninput = () => {
        if (el.value === '') return;
        each((d) => (d[k] = el.value));
        schedule();
      };
      el.onchange = () => render();
    });
    form.querySelectorAll('[data-f]').forEach((el) => {
      const k = el.dataset.f;
      if (k === 'count') return;
      el.oninput = () => {
        find[k] = el.type === 'checkbox' ? el.checked : el.value;
        const c = countMatches(labelTargets(describe, st), find.q, find.cs);
        form.querySelector('[data-f=count]').textContent = find.q ? matchText(c) : '';
        form.querySelector('[data-act=replace]').disabled = !c.matches;
      };
    });
    form.querySelectorAll('[data-fcol]').forEach((el) => {
      el.oninput = () => {
        st.colors[el.dataset.fcol] = el.value;
        schedule();
      };
      el.onchange = () => render();
    });
    form.querySelectorAll('[data-ax]').forEach((row) => {
      row.querySelectorAll('[data-k]').forEach((el) => {
        el.onchange = el.oninput = () => {
          const i = +row.dataset.ax;
          while (st.axes.length <= i) st.axes.push({});
          st.axes[i][el.dataset.k] = el.type === 'checkbox' ? el.checked : el.value;
          schedule();
        };
      });
    });
    form.querySelectorAll('[data-crop]').forEach((el) => {
      el.oninput = () => {
        const c = st.crop || [0, 0, 0, 0];
        c[+el.dataset.crop] = Math.min(0.45, Math.max(0, (num(el.value) || 0) / 100));
        st.crop = c.some((v) => v > 0) ? c : null;
        schedule();
      };
    });
    form.querySelectorAll('[data-pl]').forEach((el) => {
      el.oninput = el.onchange = () => {
        const k = el.dataset.pl;
        if (k === 'full') place.width = el.checked ? 'full' : '';
        else if (k === 'width') place.width = +el.value / 100;
        else place[k] = el.value;
        if (k === 'full') render();
        else if (k === 'width') form.querySelector('[data-plw]').textContent = `${el.value} %`;
      };
    });
    const act = (name, fn) => {
      const b = form.querySelector(`[data-act=${name}]`);
      if (b) b.onclick = fn;
    };
    act('replace', () => {
      undoReplace = JSON.stringify({ elements: st.elements, axes: st.axes, title: st.title });
      const n = replaceAll(st, labelTargets(describe, st), find.q, find.r, find.cs);
      toast(L(`In ${n} ${n === 1 ? 'Beschriftung' : 'Beschriftungen'} ersetzt`, `Replaced in ${n} label${n === 1 ? '' : 's'}`), 'ok', 3000);
      render();
      schedule();
    });
    act('unreplace', () => {
      if (!undoReplace) return;
      Object.assign(st, JSON.parse(undoReplace));
      undoReplace = null;
      render();
      schedule();
    });
    act('legreset', () => {
      delete st.legend.at;
      delete st.legend.loc;
      redo();
    });
    act('nocolors', () => {
      st.colors = {};
      render();
      schedule();
    });
    act('unzoom', () => {
      st.axes.forEach((a) => ['xmin', 'xmax', 'ymin', 'ymax'].forEach((k) => delete a[k]));
      render();
      runPreview();
    });
    act('crop', () => {
      cropMode = !cropMode;
      render();
      runPreview();
    });
    act('uncrop', () => {
      st.crop = null;
      render();
      runPreview();
    });
    const dg = form.querySelector('[data-digits]');
    if (dg) dg.oninput = () => (table.digits = dg.value);
    const tx = form.querySelector('[data-text]');
    if (tx) tx.oninput = () => (text = tx.value);
  }

  async function fillTable() {
    const box = form.querySelector('.cus-collist');
    if (!box) return;
    try {
      const tex = await tablePreview();
      const cols = tableColumns(tex);
      box.innerHTML = cols.length
        ? cols.map((c, i) => `<label class="imp-step ${table.hide.has(i) ? '' : 'on'}"><input type="checkbox" data-col="${i}" ${table.hide.has(i) ? '' : 'checked'}><span>${esc(c)}</span></label>`).join('')
        : `<div class="hint">${L('Die Spalten dieser Tabelle können nicht gelesen werden; nur die Dezimalstellen lassen sich ändern.', 'The columns of this table cannot be read; only the decimals can change.')}</div>`;
      box.querySelectorAll('[data-col]').forEach((c) => (c.onchange = () => {
        if (c.checked) table.hide.delete(+c.dataset.col);
        else table.hide.add(+c.dataset.col);
        c.closest('.imp-step').classList.toggle('on', c.checked);
      }));
      pv.innerHTML = `<pre class="cus-tex">${esc(tex.trim())}</pre>`;
    } catch (e) {
      box.innerHTML = `<div class="hint">${esc(e.message)}</div>`;
    }
  }

  if (kind === 'text' && text === null) {
    try {
      // a methods text starts from the sentences chosen for the report (with their edits), not the full text
      const r = await api('GET', fileUrl(projectId, `lab/${origSlug}/${it.shown_file || it.file}`), undefined, { raw: true });
      text = await r.text();
    } catch {
      text = '';
    }
  }
  render();
  if (kind === 'table') fillTable();
  if (kind === 'text') pv.innerHTML = `<div class="hint">${L('Bearbeite den Text rechts. Der Originaltext bleibt in seinem Ergebnis.', 'Edit the text on the right. The original text stays in its result.')}</div>`;
  if (kind === 'figure') {
    // first the figure as the module draws it (element keys, axes), then with the stored style if any
    pv.innerHTML = `<img alt="" src="${esc(local ? local.image(itemId) : `${fileUrl(projectId, `lab/${slug}/${(isFork ? (man.items.find((i) => i.id === itemId && i.kind === kind) || it) : it).preview || it.file}`)}&v=${encodeURIComponent(man.updated)}`)}">`;
    if (canStyle) stateEl.innerHTML = `${icon('loader')} ${L('Abbildung wird gelesen…', 'Reading the figure…')}`;
    if (canStyle) (local ? local.preview(itemId, {}) : api('POST', `${base}/${origSlug}/preview`, { item: itemId, style: {} }))
      .then((r) => {
        describe = r.describe;
        render();
        stateEl.textContent = '';
        if (Object.keys(buildSpec(st)).length) runPreview();
        else if (r.png || r.svg) {
          showResult(r);
          stateEl.textContent = r.svg ? L('Rahmen im Diagramm zum Zoomen ziehen, Element zum Auswählen anklicken', 'Drag a box on the plot to zoom, click an element to select it') : L('Rahmen im Diagramm zum Zoomen ziehen', 'Drag a box on the plot to zoom');
        }
      })
      .catch((e) => (stateEl.textContent = e.message));
  }

  async function save(asNew) {
    if (local) {
      await local.save(itemId, buildSpec(st));
      return { item: itemId };
    }
    const payload = { item: itemId, kind, mode };
    if (kind !== 'text' && (caption !== capAuto || !canStyle)) payload.caption = caption;
    if (kind === 'figure' && canStyle) payload.style = buildSpec(st);
    if (kind === 'figure') payload.place = cleanPlace(place);
    if (kind === 'table') payload.table = { hide: [...table.hide], digits: table.digits === '' ? null : +table.digits };
    if (kind === 'text') payload.text = text;
    if (isFork && !asNew) payload.target = slug;
    const out = await api('POST', `${base}/${origSlug}/fork`, payload);
    if (reloadFromDisk) await reloadFromDisk(`lab/${out.slug}/`).catch(() => {});
    toast(`${isFork && !asNew ? L('Variante aktualisiert', 'Variant updated') : L('Variante gespeichert', 'Variant saved')}: ${plain(out.title)}`, 'ok', 4000);
    return { slug: out.slug, item: itemId, bundle: out };
  }

  let result = null;
  const buttons = [{ label: L('Abbrechen', 'Cancel'), value: null }];
  if (isFork) buttons.push({ label: L('Als neue Variante speichern', 'Save as new variant'), value: 'new' });
  buttons.push({ label: local ? L('Übernehmen', 'Apply') : isFork ? L('Änderungen speichern', 'Save changes') : L('Als Variante speichern', 'Save as variant'), value: 'save', cls: 'primary' });
  await modal({
    title: `${kind === 'figure' ? L('Abbildung anpassen', 'Customise figure') : kind === 'table' ? L('Tabelle anpassen', 'Customise table') : L('Text anpassen', 'Customise text')}: ${plain(it.caption || it.title || it.id).slice(0, 60)}`,
    body,
    wide: true,
    buttons,
    onOpen: (m) => m.classList.add('cus-modal'),
    validate: async (v, m) => {
      const btns = m.querySelectorAll('footer .btn');
      btns.forEach((b) => (b.disabled = true));
      try {
        result = await save(v === 'new');
        return true;
      } catch (e) {
        toast(e.message, 'error', 8000);
        btns.forEach((b) => (b.disabled = false));
        return false;
      }
    },
  });
  clearTimeout(timer);
  seq++;
  if (ctrl) ctrl.abort();
  return result;
}
