/* Result disclosure: every calculated number on a module page tells how it was obtained (docs/RULES.md, rule 11).
 *
 * Hovering a number opens a small floating window with its equation; it goes when the cursor leaves. A click pins it: it
 * stays above everything, moves nothing and does not scroll with the page. The window starts with the general formula and
 * can switch to the formula with the individual values.
 *
 * The page's markup is not touched. The number under the cursor is found from the text at that point and matched to the
 * module's values (the same list as the Values window). A number is only explained when the match is safe: a wrong
 * equation is worse than none. A page can be exact where it knows better:
 *
 *   data-lab-key="<value key>"                       this element shows that value
 *   data-lab-eq="<LaTeX>"  data-lab-eqn="<LaTeX>"    its equation, general and with numbers
 *   data-lab-label="..."                             what it is
 *   data-lab-kind="measured|input|literature|count|script"  a number without a formula here says what it is
 *   data-lab-plain                                   nothing in here is a result
 *   data-lab-unit="..."                              the unit of a form field that shows a calculated value
 *
 * A form field or button takes part only with one of these attributes. Hovering explains its number. A click into an
 * editable field stays a click for typing, and a click on a button stays the button's.
 */

const WORDS = {
  de: { formula: 'Formel', values: 'Werte', close: 'Schließen', none: 'Für diesen Wert ist keine Gleichung hinterlegt.', noValues: 'Die Einzelwerte sind für diesen Wert nicht hinterlegt.',
    gone: 'Dieser Wert ist nicht mehr aktuell.', title: 'Rechenweg', measured: 'Messwert, nicht berechnet.', input: 'Eingabe, nicht berechnet.', literature: 'Literaturwert, nicht berechnet.', count: 'Anzahl, durch Zählen ermittelt.', script: 'Von Ihrem Skript berechnet. Der Rechenweg steht im Skript.', several: 'Mehrere Werte haben diese Zahl. Die Einzelwerte sind deshalb nicht eindeutig.', which: 'Diese Zahl passt zu mehreren Werten:' },
  en: { formula: 'Formula', values: 'Values', close: 'Close', none: 'No equation is stored for this value.', noValues: 'The individual values are not stored for this value.',
    gone: 'This value is no longer current.', title: 'How this was calculated', measured: 'Measured value, not calculated.', input: 'Input, not calculated.', literature: 'Literature value, not calculated.', count: 'A count.', script: 'Calculated by your script. The steps are in the script.', several: 'Several values have this number, so the individual values are not unambiguous.', which: 'This number fits several values:' },
};

const NUM = /[-−+]?\d+(?:[.,]\d+)?(?:\s?[eE][-+−]?\d+|\s?[·×*]\s?10(?:\^?[-−+]?\d+|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))?/g;
const SUP = { '⁰': '0', '¹': '1', '²': '2', '³': '3', '⁴': '4', '⁵': '5', '⁶': '6', '⁷': '7', '⁸': '8', '⁹': '9', '⁻': '-', '⁺': '+' };
const UNIT_AFTER = /^(?:mL|µL|L|mg|µg|kg|g|GPa|MPa|kPa|Pa|kN|mN|N|nm|µm|mm|cm|m|K|min|ms|s|h|kJ|mJ|J|mol|mmol|V|mV|W|mW|Hz|kHz|MHz|eV)(?![\p{L}\d])/u;
const SKIP = 'input,textarea,select,option,button,a,[contenteditable=""],[contenteditable="true"],th,label,h1,h2,h3,h4,h5,h6,script,style,code,pre,nav,[data-lab-plain]';
const STOP = new Set(['der', 'die', 'das', 'den', 'dem', 'des', 'und', 'oder', 'bei', 'mit', 'von', 'fur', 'aus', 'zum', 'zur', 'the', 'and', 'for', 'with', 'from', 'nach', 'uber', 'ein', 'eine', 'erste', 'first']);

/** A number in its text: value, decimals, and where it stands. */
export function tokenAt(text, offset) {
  NUM.lastIndex = 0;
  for (let m; (m = NUM.exec(text));) {
    let start = m.index, str = m[0];
    const before = text[start - 1] || '';
    if (/[-−+]/.test(str[0]) && /[\p{L}\d)\]]/u.test(before)) { start += 1; str = str.slice(1); }  // "5-10", "H+2"
    const end = start + str.length;
    if (offset < start || offset > end) {
      if (start > offset) return null;
      continue;
    }
    const prev = text[start - 1] || '', next = text.slice(end, end + 8);
    if (/[\p{L}\d_]/u.test(prev) || /[.,:/]/.test(prev) && /\d/.test(text[start - 2] || '')) return null;   // H2O, 22.11.2026, 12:30
    if (/^[.,:/]\d/.test(next)) return null;
    if (/^[′″']*[-‐]\p{L}/u.test(next) || /^[′″]/.test(next)) return null;
    if (/[-‐]/.test(prev) && /\p{L}/u.test(text[start - 2] || '')) return null;   // part of a designation: "Fm-3m", "Ti-6Al-4V"   // locants of a name: "2,4-Dinitrophenol", "2,2′-Bipyridin"
    if (/^[\p{L}_]/u.test(next) && !UNIT_AFTER.test(next)) return null;
    if (/^(1[6-9]|20)\d\d$/.test(str) && /^\s*[a-z]?\s*[);,]|^\s*$/.test(text.slice(end, end + 4))
      && /\p{Lu}[\p{Ll}.]+(?:\s+(?:et al\.|und|and|&)(?:\s+\p{Lu}\p{Ll}+)?)?,?\s$/u.test(text.slice(Math.max(0, start - 40), start))) return null;   // "(Andrews 1965)"
    if (/\b(?:DIN|EN|ISO|ASTM|IEC|VDI|SEW|SN|BS|JIS|ANSI|ASME|UNI|NF)(?:\s+(?:EN|ISO|IEC))*\s+[A-Z]?\d*(?:[-–:/.]\d+)*[-–:/.]?$/
      .test(text.slice(Math.max(0, start - 30), start))) return null;   // a standard: "EN 1011-2", "ASTM E739-10", "DIN EN ISO 6892-1"
    const open = Math.max(...['(', '[', '{', '⟨'].map((c) => text.lastIndexOf(c, start)));
    if (open >= 0) {                                                       // Miller indices "(1 1 1)", "[1 -1 0]"
      const grp = text.slice(open).match(/^[([{⟨]\s*[-−]?\d(?:\s+[-−]?\d){2,3}\s*[)\]}⟩]/);
      if (grp && open + grp[0].length > start) return null;
    }
    const n = parseNumber(str);
    if (n === null) return null;
    return { start, end, str, ...n, after: text.slice(end, end + 12).trim() };
  }
  return null;
}

export function parseNumber(s) {
  const t = s.replace(/−/g, '-').replace(/\s/g, '');
  const m = t.match(/^([-+]?\d+)(?:[.,](\d+))?(?:[eE]([-+]?\d+)|[·×*]10\^?([-+]?\d+|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))?$/);
  if (!m) return null;
  const ex = m[3] !== undefined ? +m[3] : m[4] !== undefined ? +m[4].replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]/g, (c) => SUP[c]) : 0;
  const dec = m[2] ? m[2].length : 0;
  const value = Number(`${m[1]}.${m[2] || 0}e${ex}`);
  if (!Number.isFinite(value)) return null;
  return { value, dec: dec - ex, sig: (m[1].replace(/^[-+]?0*/, '') + (m[2] || '')).replace(/^0+/, '').length, plainInt: !m[2] && !ex };
}

const stripTex = (s) => String(s ?? '').replace(/\\[a-zA-Z]+/g, ' ').replace(/[{}$^_\\~]/g, ' ');
// "R_m", "F_{\max}", "T_{on}" are written "Rm", "Fmax", "Ton" in running text and graph labels
const joinSubscripts = (s) => String(s ?? '').replace(/([A-Za-z])_\{?\\?(?:mathrm\{)?([A-Za-z0-9]{1,6})\}?\}?/g, '$1$2');
function wordsOf(s) {
  // NFKD: "Eₐ" → "Ea", "R²" → "R2", "A₀" → "A0"; the accents go on both sides alike ("Rückstand" → "ruckstand")
  const t = String(s ?? '').replace(/\$/g, '').replace(/\^\{?(\d)\}?/g, '$1').normalize('NFKD').replace(/\p{M}/gu, '');   // "Fe$_3$C" → "Fe3C"
  return stripTex(joinSubscripts(t)).toLowerCase().split(/[^\p{L}\d]+/u).filter((w) => w && !STOP.has(w));   // "T 1 %" names a number too
}
const unitKey = (u) => String(u ?? '').replace(/[\s\\{}$]/g, '').replace('°', '').toLowerCase();

/** The text that names a number: its table row and column, its row or card, the label before it. */
export function contextOf(el) {
  const parts = [];
  const td = el.closest && el.closest('td');
  if (td && td.parentElement) {
    const tr = td.parentElement, table = td.closest('table');
    parts.push(tr.cells[0] && tr.cells[0] !== td ? tr.cells[0].textContent : '');
    const headRow = table && (table.tHead ? table.tHead.rows[0] : table.rows[0] !== tr ? table.rows[0] : null);
    if (headRow && headRow.cells[td.cellIndex]) parts.push(headRow.cells[td.cellIndex].textContent);
    if (table && table.caption) parts.push(table.caption.textContent);
  }
  let block = '';
  for (let n = el, i = 0; n && n.nodeType === 1 && i < 5; n = n.parentElement, i++) {
    const t = n.textContent || '';
    if (t.length > 220) break;
    block = t;
    const p = n.previousElementSibling;
    if (p && (p.textContent || '').length < 90) parts.push(p.textContent);
    if (n.title) parts.push(n.title);
  }
  parts.push(block);
  return new Set(wordsOf(parts.join(' ')));
}

/** The value this number shows, or null. Several candidates need the words around the number to decide. */
export function matchValue(tok, words, values) {
  words = new Set([...words].map((w) => String(w).normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()));
  const span = 0.5 * 10 ** (-tok.dec) * 1.0001 + Math.abs(tok.value) * 1e-9;
  const near = (v) => Number.isFinite(v.num) && (Math.abs(v.num - tok.value) <= span || Math.abs(Math.abs(v.num) - Math.abs(tok.value)) <= span);
  let hits = values.filter(near);
  if (!hits.length) return null;
  const after = unitKey(tok.after.split(/\s/)[0]);
  let unitFits = false;
  if (after) {
    const same = hits.filter((v) => v.unit && after.startsWith(unitKey(v.unit)));
    unitFits = same.length > 0;
    if (same.length) hits = same;
    else if (UNIT_AFTER.test(tok.after) || tok.after.startsWith('%')) hits = hits.filter((v) => !v.unit);
  }
  if (!hits.length) return null;
  const scored = hits.map((v) => {
    const own = [...new Set(wordsOf(v.label))];
    const have = own.filter((w) => words.has(w)).length;
    const sym = wordsOf(v.sym || String(v.eq || '').split('=')[0]).join('');      // its symbol named on its own: "Rm: 512 MPa"
    const bySym = sym.length >= 2 && words.has(sym) ? 1 : 0;
    return { v, score: Math.max(own.length ? have / own.length : 0, bySym), exact: Math.abs(v.num - tok.value) <= span };
  }).sort((a, b) => b.score - a.score || b.exact - a.exact);
  const best = scored[0];
  const weakNumber = tok.plainInt && Math.abs(tok.value) < 1000 || tok.sig < 3;   // "2", "25": too common to go by the number
  const oneMeaning = scored.every((s) => s.v.eq === best.v.eq && s.v.label === best.v.label);   // the same value in two scopes
  // A distinctive number with its unit that nothing around it can decide: the window names the candidates instead of guessing.
  const choose = (list) => {
    const seen = new Set(), options = [];
    for (const { v } of list) {
      const id = `${v.label}\n${v.eq}`;
      if (!seen.has(id)) { seen.add(id); options.push(v); }
    }
    return !weakNumber && unitFits && options.length >= 2 && options.length <= 5 ? { v: options[0], options } : null;
  };
  if (best.score === 0 && weakNumber) return null;
  if (best.score === 0 && !oneMeaning) return best.exact ? choose(scored.filter((s) => s.exact)) : null;
  if (best.score < 0.34 && weakNumber) return null;
  if (!best.exact && best.score < 0.5 && !oneMeaning) return null;                // only its size fits: a sign needs a name
  const tied = scored.filter((s) => s.score === best.score && s.exact === best.exact);
  if (tied.length === 1) return { v: best.v };
  if (tied.some((s) => s.v.eq !== best.v.eq)) return choose(tied);
  if (tied.some((s) => s.v.eqn !== best.v.eqn)) return { v: best.v, unsure: true };
  return { v: best.v };
}

const STYLE = `
:host{all:initial;position:fixed;inset:0;width:100vw;height:100vh;margin:0;padding:0;border:0;background:transparent;overflow:visible;pointer-events:none;z-index:2147483600;
  --bg:#fff;--fg:#1f2430;--mut:#667085;--line:#d9dde5;--acc:#2563eb;--soft:#eef3fe;font:13px/1.4 system-ui,'Segoe UI',sans-serif;color:var(--fg)}
@media (prefers-color-scheme:dark){:host(:not([data-light])){--bg:#20242c;--fg:#e8ebf0;--mut:#a2a9b6;--line:#3a404c;--acc:#7aa5f8;--soft:#2a3347}}
.card{position:fixed;box-sizing:border-box;max-width:min(440px,calc(100vw - 16px));min-width:190px;max-height:min(52vh,420px);overflow:auto;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:9px;
  box-shadow:0 6px 22px rgba(16,24,40,.22);padding:9px 11px 8px;pointer-events:auto;cursor:default}
.card.pin{border-color:var(--acc);box-shadow:0 8px 26px rgba(16,24,40,.3)}
.card.flash{outline:2px solid var(--acc);outline-offset:1px}
.top{display:flex;align-items:flex-start;gap:8px}
.lb{flex:1;font-size:12px;color:var(--mut);overflow-wrap:anywhere}
.x{all:unset;cursor:pointer;width:18px;height:18px;line-height:17px;text-align:center;border-radius:5px;color:var(--mut);font-size:15px;flex:none}
.x:hover,.x:focus-visible{background:var(--soft);color:var(--fg)}
.val{font-weight:650;font-size:15px;margin:1px 0 5px;overflow-wrap:anywhere}
.eq{overflow-x:auto;padding:3px 0 5px;font-size:15px}
.eq math{font-size:1.02em}
.note{font-size:12px;color:var(--mut);padding:2px 0 4px}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:6px;overflow:hidden;margin-top:2px}
.seg button{all:unset;cursor:pointer;padding:2px 9px;font-size:12px;color:var(--mut)}
.seg button+button{border-left:1px solid var(--line)}
.seg button.on{background:var(--acc);color:#fff}
.seg button:disabled{cursor:not-allowed;opacity:.5}
.seg button:focus-visible{outline:2px solid var(--acc);outline-offset:-2px}
.opts{display:flex;flex-wrap:wrap;gap:3px 4px;align-items:center;font-size:11.5px;color:var(--mut);margin:0 0 5px}
.opts span{flex-basis:100%}
.opts button{all:unset;cursor:pointer;padding:1px 7px;border:1px solid var(--line);border-radius:10px;color:var(--fg);overflow-wrap:anywhere}
.opts button.on{background:var(--soft);border-color:var(--acc)}
.opts button:focus-visible{outline:2px solid var(--acc);outline-offset:1px}`;

const PAGE_STYLE = `::highlight(lab-result){background-color:rgba(37,99,235,.18)}html.lab-result-hit,html.lab-result-hit *{cursor:help!important}html.lab-result-wait,html.lab-result-wait *{cursor:progress!important}`;

/** source(i) gives the values of the page's i-th scope: {values, more}. */
export function attach({ lang, source, math, roots = () => [], spots = () => [] }) {
  const t = (k) => (WORDS[lang()] || WORDS.de)[k];
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const host = document.createElement('div');
  host.id = 'folio-lab-disclose';
  if ('popover' in host) host.popover = 'manual';
  const sr = host.attachShadow({ mode: 'open' });
  sr.innerHTML = `<style>${STYLE}</style>`;
  const ps = document.createElement('style');
  ps.textContent = PAGE_STYLE;
  document.head.appendChild(ps);

  // ---- the window layer lies above everything, also above a dialog that opens later
  const topDialog = () => [...document.querySelectorAll('dialog[open]')].filter((d) => d.matches(':modal')).pop() || null;
  function raise() {
    const parent = topDialog() || document.body;
    if (host.parentNode !== parent) parent.appendChild(host);
    if (!host.showPopover) return;
    try {
      if (host.matches(':popover-open')) host.hidePopover();
      host.showPopover();
    } catch { /* not connected yet */ }
  }
  const isUp = () => sr.querySelector('.card');
  function layer() {
    if (isUp()) raise();
    else if (host.isConnected) {
      try { if (host.showPopover && host.matches(':popover-open')) host.hidePopover(); } catch { /* gone */ }
      host.remove();
    }
  }

  // ---- values
  const cat = { values: [], scopes: 0, more: true, dirty: true, busy: null, at: 0 };
  async function load(i = 0) {
    const got = await source(i);
    if (!got) return false;
    if (i === 0) cat.values = [];
    const seen = new Set(cat.values.map((v) => v.key));
    for (const v of got.values || []) {
      if (seen.has(v.key)) continue;
      seen.add(v.key);
      const num = Number.isFinite(v.num) ? v.num : (parseNumber(String(v.text ?? '').trim().split(/\s/)[0]) || {}).value;
      cat.values.push({ ...v, num });
    }
    cat.scopes = i + 1;
    cat.more = !!got.more;
    return true;
  }
  function fresh() {
    if (!cat.dirty && !cat.busy) return Promise.resolve();
    if (cat.busy) return cat.busy;
    cat.dirty = false;
    cat.at = Date.now();
    cat.busy = load(0).catch(() => { cat.dirty = true; }).finally(() => { cat.busy = null; refreshPins(); });
    return cat.busy;
  }

  // ---- what lies under the cursor
  function caretAt(x, y) {
    if (document.caretPositionFromPoint) {
      const r = roots().filter(Boolean);
      const p = r.length ? document.caretPositionFromPoint(x, y, { shadowRoots: r }) : document.caretPositionFromPoint(x, y);
      return p ? { node: p.offsetNode, offset: p.offset } : null;
    }
    const p = document.caretRangeFromPoint && document.caretRangeFromPoint(x, y);
    return p ? { node: p.startContainer, offset: p.startOffset } : null;
  }
  /** A number drawn in a graph: the page or the figure says where its labels are ({l, t, r, b, text, key?, words?}). */
  function spotAt(x, y) {
    let list = [];
    try { list = spots() || []; } catch { return null; }
    const s = list.find((b) => x >= b.l - 2 && x <= b.r + 2 && y >= b.t - 2 && y <= b.b + 2);
    if (!s) return null;
    const at = ((x - s.l) / Math.max(1, s.r - s.l)) * s.text.length;
    let best = null;
    NUM.lastIndex = 0;
    const marks = [];
    for (let m; (m = NUM.exec(s.text));) marks.push(m.index + (/[-−+]/.test(m[0][0]) ? 1 : 0));
    for (const i of marks) {
      const tok = tokenAt(s.text, i);
      if (tok && (!best || Math.abs((tok.start + tok.end) / 2 - at) < Math.abs((best.start + best.end) / 2 - at))) best = tok;
    }
    if (!best) return null;
    const share = (i) => s.l + (i / Math.max(1, s.text.length)) * (s.r - s.l);
    return { spot: s, node: `spot:${s.text}:${Math.round(s.l)}:${Math.round(s.t)}`, el: null, tok: best, range: null,
      rect: { left: share(best.start), right: share(best.end), top: s.t, bottom: s.b } };
  }
  /** On the page for the reader: the content of a closed <details> keeps its boxes in newer browsers, but is not shown. */
  const shownOnPage = (el) => (el.checkVisibility ? el.checkVisibility({ visibilityProperty: true }) : el.getClientRects().length > 0);
  /** The closer mark decides: a bound number inside a plain container counts, a plain note inside a bound cell does not. */
  function skipped(el) {
    const s = el.closest(SKIP);
    if (!s) return false;
    const bound = el.closest('[data-lab-key],[data-lab-eq],[data-lab-kind]');
    return !bound || !s.contains(bound);
  }
  function hitAt(x, y) {
    const top = document.elementFromPoint(x, y);
    if (!top || host.contains(top) || top === host) return null;
    const field = top.closest && top.closest('input[data-lab-eq],input[data-lab-key],input[data-lab-kind]');
    if (field) {                                       // a calculated value shown in a form field
      const text = field.value || field.placeholder || '';
      const i = text.search(/\d/);
      const tok = i < 0 ? null : tokenAt(text, i);
      if (!tok) return null;
      return { node: field, el: field, field, tok: { ...tok, after: field.dataset.labUnit || tok.after }, range: null, rect: field.getBoundingClientRect() };
    }
    const onSpot = spotAt(x, y);
    if (onSpot) return onSpot;
    const c = caretAt(x, y);
    if (!c || !c.node || c.node.nodeType !== 3) return null;
    const el = c.node.parentElement;
    if (!el || skipped(el)) return null;
    const tok = tokenAt(c.node.data, c.offset);
    if (!tok) return null;
    const range = document.createRange();
    range.setStart(c.node, tok.start);
    range.setEnd(c.node, tok.end);
    const rects = [...range.getClientRects()];
    if (!rects.some((r) => x >= r.left - 1 && x <= r.right + 1 && y >= r.top - 1 && y <= r.bottom + 1)) return null;
    return { node: c.node, el, tok, range, rect: rects[0] };
  }
  function explicit(el) {
    const a = el.closest('[data-lab-key],[data-lab-eq],[data-lab-kind]');
    if (!a) return null;
    const d = a.dataset;
    const v = d.labKey ? cat.values.find((x) => x.key === d.labKey) : null;
    if (d.labKey && !v && !d.labEq && !d.labKind) return { wait: true };
    return { ...(v || {}), key: d.labKey || `@${d.labEq || d.labKind}`, label: d.labLabel || (v && v.label) || '', eq: d.labEq || (v && v.eq) || '', eqn: d.labEqn || (v && v.eqn) || '', kind: d.labKind || (v && v.kind) || '' };
  }
  async function resolve(hit) {
    const named = () => {
      if (hit.el) return explicit(hit.el);
      const s = hit.spot;
      if (s.eq || s.kind) return { key: s.key || `@${s.eq || s.kind}`, label: s.label || s.text, eq: s.eq || '', eqn: s.eqn || '', kind: s.kind || '' };
      if (!s.key) return null;
      const v = cat.values.find((x) => x.key === s.key);
      return v || { wait: true };
    };
    let rec = named();
    if (rec && !rec.wait) return rec;
    await fresh();
    rec = named();
    while (rec && rec.wait && cat.more) {             // a named value can belong to a later scope (a comparison)
      if (!await load(cat.scopes).catch(() => false)) break;
      rec = named();
    }
    if (rec && !rec.wait) return rec;
    const words = hit.el ? contextOf(hit.el) : new Set(wordsOf(`${hit.spot.text} ${hit.spot.words || ''}`));
    for (;;) {
      const m = matchValue(hit.tok, words, cat.values);
      if (m) return { ...m.v, unsure: !!m.unsure, options: m.options || null };
      if (!cat.more) return null;
      const ok = await load(cat.scopes).catch(() => false);    // the number may belong to another scope (a comparison)
      if (!ok) return null;
    }
  }

  // ---- the window
  const pins = [];
  let hover = null;
  function fill(card) {
    const r = card.rec, mode = card.mode;
    const eq = mode === 'values' && r.eqn ? r.eqn : r.eq;
    const shown = r.shown || r.text || '';
    const kindText = r.kind && WORDS.de[r.kind] ? t(r.kind) : '';
    const body = eq ? (math ? math.texToMathML(eq) : `<code>${esc(eq)}</code>`) : '';
    const noteText = card.gone ? t('gone') : !eq ? (kindText || t('none')) : mode === 'values' && !r.eqn ? t(r.unsure ? 'several' : 'noValues') : r.unsure && mode === 'values' ? t('several') : '';
    const opts = r.options ? `<div class="opts" role="group"><span>${esc(t('which'))}</span>${r.options.map((o, i) => `<button type="button" data-o="${i}" class="${o.key === r.key ? 'on' : ''}" aria-pressed="${o.key === r.key}">${esc(math ? math.plain(o.label) : o.label)}</button>`).join('')}</div>` : '';
    card.el.setAttribute('aria-label', t('title'));
    card.el.innerHTML = `<div class="top"><div class="lb">${esc(math ? math.plain(r.label) : r.label)}</div>${card.pinned ? `<button type="button" class="x" title="${esc(t('close'))}" aria-label="${esc(t('close'))}">×</button>` : ''}</div>
      <div class="val">${esc(math ? math.plain(shown) : shown)}</div>${opts}${body ? `<div class="eq">${body}</div>` : ''}${noteText ? `<div class="note">${esc(noteText)}</div>` : ''}
      ${eq ? `<div class="seg" role="group" aria-label="${esc(t('title'))}"><button type="button" data-m="formula" class="${mode === 'formula' ? 'on' : ''}" aria-pressed="${mode === 'formula'}">${esc(t('formula'))}</button><button type="button" data-m="values" class="${mode === 'values' ? 'on' : ''}" aria-pressed="${mode === 'values'}" ${r.eqn ? '' : `disabled title="${esc(t('noValues'))}"`}>${esc(t('values'))}</button></div>` : ''}`;
  }
  function place(card, rect) {
    const b = card.el.getBoundingClientRect(), W = window.innerWidth, H = window.innerHeight, gap = 6;
    let y = rect.bottom + gap;
    if (y + b.height > H - 6 && rect.top - gap - b.height >= 6) y = rect.top - gap - b.height;
    const x = Math.max(6, Math.min(W - b.width - 6, rect.left));
    card.el.style.left = `${Math.round(x)}px`;
    card.el.style.top = `${Math.round(Math.max(6, Math.min(H - b.height - 6, y)))}px`;
  }
  function makeCard(rec, rect, pinned) {
    const el = document.createElement('div');
    el.className = pinned ? 'card pin' : 'card';
    el.setAttribute('role', pinned ? 'dialog' : 'tooltip');
    const card = { el, rec, pinned, mode: 'formula', gone: false };
    sr.appendChild(el);
    raise();
    fill(card);
    place(card, rect);
    el.addEventListener('click', (e) => {
      e.stopPropagation();
      const opt = e.target.closest('[data-o]');
      if (opt) {
        const { options, shown } = card.rec;
        card.rec = { ...options[+opt.dataset.o], options, shown };
        if (card.pinned) fill(card);
        else pin(card);
        return;
      }
      const seg = e.target.closest('[data-m]');
      if (seg && !seg.disabled) {
        card.mode = seg.dataset.m;
        if (card.pinned) fill(card);                  // the position is left alone: a pinned window stays where it is
        else pin(card);
        return;
      }
      if (e.target.closest('.x')) return closeCard(card);
      if (!card.pinned) pin(card);
    });
    el.addEventListener('pointerenter', () => { if (card === hover) clearTimeout(hideTimer); });
    el.addEventListener('pointerleave', () => { if (card === hover) hideSoon(); });
    return card;
  }
  function pin(card) {
    card.pinned = true;
    card.el.classList.add('pin');
    card.el.setAttribute('role', 'dialog');
    if (hover === card) hover = null;
    clearMark();
    pins.push(card);
    fill(card);
  }
  function closeCard(card) {
    card.el.remove();
    const i = pins.indexOf(card);
    if (i >= 0) pins.splice(i, 1);
    if (hover === card) hover = null;
    layer();
  }
  function refreshPins() {
    for (const c of pins) {
      if (String(c.rec.key || '').startsWith('@')) continue;
      const v = cat.values.find((x) => x.key === c.rec.key);
      c.gone = !v;
      if (v) {
        const options = c.rec.options && c.rec.options.map((o) => cat.values.find((x) => x.key === o.key) || o);
        c.rec = { ...c.rec, ...v, shown: v.text || c.rec.shown, options };   // the number moves with the data
      }
      const box = c.el.getBoundingClientRect();
      fill(c);
      c.el.style.left = `${Math.round(Math.min(box.left, window.innerWidth - c.el.getBoundingClientRect().width - 6))}px`;
    }
  }

  // ---- pointer
  let hideTimer = 0, moveTimer = 0, last = null, shownFor = null, run = 0;
  const hl = window.CSS && CSS.highlights && window.Highlight ? new Highlight() : null;
  const clearMark = () => {
    if (hl) { hl.clear(); CSS.highlights.delete('lab-result'); }
    document.documentElement.classList.remove('lab-result-hit', 'lab-result-wait');
  };
  const mark = (range) => {
    if (hl && range) { hl.clear(); hl.add(range); CSS.highlights.set('lab-result', hl); }
    document.documentElement.classList.add('lab-result-hit');
  };
  const hideHover = () => {
    clearTimeout(hideTimer);
    clearMark();
    shownFor = null;
    if (hover) { const c = hover; hover = null; c.el.remove(); layer(); }
  };
  function hideSoon() {
    clearTimeout(hideTimer);
    hideTimer = setTimeout(hideHover, 170);          // time to reach the window and its switch
  }
  const sameHit = (a, b) => a && b && a.node === b.node && a.tok.start === b.tok.start;
  const shownText = (hit, rec) => hit.tok.str + (rec.unit && hit.tok.after.startsWith(rec.unit) ? ` ${rec.unit}` : '');
  async function onHover(x, y) {
    const hit = hitAt(x, y);
    if (sameHit(hit, shownFor)) { clearTimeout(hideTimer); return; }
    if (!hit) {
      run++;
      if (shownFor || document.documentElement.classList.contains('lab-result-wait')) { document.documentElement.classList.remove('lab-result-wait'); hideSoon(); }
      return;
    }
    const me = ++run;
    clearTimeout(hideTimer);
    if (cat.busy || cat.dirty) document.documentElement.classList.add('lab-result-wait');
    const rec = await resolve(hit).catch(() => null);
    document.documentElement.classList.remove('lab-result-wait');
    if (me !== run) return;
    if (!rec) { if (shownFor) hideSoon(); return; }
    if (hover) { const c = hover; hover = null; c.el.remove(); }
    shownFor = hit;
    mark(hit.range);
    hover = makeCard({ ...rec, shown: shownText(hit, rec) }, hit.rect, false);
  }
  document.addEventListener('pointermove', (e) => {
    if (e.pointerType === 'touch' || e.buttons) return;
    if (e.composedPath().includes(host)) return;
    last = [e.clientX, e.clientY];
    clearTimeout(moveTimer);
    moveTimer = setTimeout(() => onHover(last[0], last[1]), 90);
  }, { passive: true, capture: true });
  document.addEventListener('scroll', () => { if (hover) hideHover(); }, { passive: true, capture: true });
  document.addEventListener('pointerleave', hideSoon);
  let downAt = null;
  document.addEventListener('pointerdown', (e) => { downAt = [e.clientX, e.clientY]; }, { capture: true, passive: true });
  document.addEventListener('click', async (e) => {
    if (e.composedPath().includes(host) || e.button !== 0) return;
    if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 4) return;           // a drag or a selection
    const sel = window.getSelection && window.getSelection();
    if (sel && !sel.isCollapsed) return;
    const hit = hitAt(e.clientX, e.clientY);
    if (!hit || hit.field && !hit.field.readOnly) return;   // a click into an editable field is for typing
    if (hit.el && hit.el.closest('button,a,[role="button"]')) return;   // a number on a button: hover explains, the click is the button's
    const rec = await resolve(hit).catch(() => null);
    if (!rec) return;
    const key = rec.key, shown = shownText(hit, rec);
    const same = pins.find((c) => c.rec.key === key && (!String(key).startsWith('@') || c.rec.shown === shown));   // "@": a kind, not one value
    if (same) {                                       // already open: show where it is
      same.el.classList.add('flash');
      setTimeout(() => same.el.classList.remove('flash'), 650);
      if (hover) hideHover();
      return;
    }
    if (hover && sameHit(hit, shownFor)) { pin(hover); shownFor = null; return; }
    if (hover) hideHover();
    const card = makeCard({ ...rec, shown }, hit.rect, true);
    pins.push(card);
  }, true);
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (hover) { hideHover(); e.stopPropagation(); return; }
    const c = pins[pins.length - 1];
    if (c && !topDialog()) { closeCard(c); e.stopPropagation(); }
  }, true);

  // ---- the page changed: the numbers may have changed too
  let pinTimer = 0;
  new MutationObserver((list) => {
    if (list.every((m) => m.target === host || host.contains(m.target))) return;
    cat.dirty = true;
    if (list.some((m) => m.type === 'attributes')) layer();
    if (pins.length) {
      clearTimeout(pinTimer);
      pinTimer = setTimeout(() => fresh(), Math.max(900, 3000 - (Date.now() - cat.at)));
    }
  }).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['open'] });

  return {
    changed() { cat.dirty = true; if (pins.length) fresh(); },
    /** What a page shows that is not explained yet: every number in visible text, with or without a value. */
    async audit(root = document.body) {
      await fresh();
      while (cat.more && await load(cat.scopes).catch(() => false));
      const out = { matched: 0, open: [] };
      const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      for (let n; (n = walk.nextNode());) {
        const el = n.parentElement;
        if (!el || skipped(el) || !shownOnPage(el)) continue;
        NUM.lastIndex = 0;
        const spots = [];
        for (let m; (m = NUM.exec(n.data));) spots.push(m.index + (/[-−+]/.test(m[0][0]) ? 1 : 0));
        for (const at of spots) {
          const tok = tokenAt(n.data, at);
          if (!tok) continue;
          const rec = explicit(el) || (matchValue(tok, contextOf(el), cat.values) || {}).v;
          if (rec && !rec.wait) out.matched += 1;
          else out.open.push({ text: tok.str, where: n.data.trim().slice(0, 70), tag: el.tagName.toLowerCase(), cls: String(el.className || '').slice(0, 30), ...(rec && rec.wait ? { badKey: el.closest('[data-lab-key]').dataset.labKey } : {}) });
        }
      }
      return out;
    },
    close() { [...pins].forEach(closeCard); hideHover(); },
    get pins() { return pins.length; },
    get values() { return cat.values; },
    get spots() { return spots() || []; },
  };
}
