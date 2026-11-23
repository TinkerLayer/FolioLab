// The Values panel beside the text: every value of the report's results in one searchable list. A click puts it at the
// cursor as \labval, however often, so a value is imported once and stays live everywhere. Each value can show the
// equation behind it and insert that too, and new values can be calculated from any others (see server/labvalues.js).
import { api, esc, icon, toast } from '../ui.js';
import { L } from '../i18n.js';
import { insertValueTex, plain } from './lab.js';
import { deleteTargets } from './manager.js';
import { equationHtml, equationTex, groupName, groupValues } from './valueview.js';

let ctx;              // the editor's context (lab.js), plus openTexts(): [[path, text]] of the open .tex files
let panel = null;
let data = null;
let loadedAt = 0;
let query = '';
const openResults = new Set(['@picked']);
const openGroups = new Set();
const openEq = new Set();
const build = { op: 'drop', args: ['', ''] };

const base = () => `/api/projects/${ctx.projectId}/lab-values`;
const keyOf = (r, v) => `${r.slug}/${v.key}`;

export function initValues(c) {
  ctx = c;
  panel = document.getElementById('values-panel');
  window.addEventListener('folio:files', () => {
    data = null;
    if (panel && !panel.hidden) load().then(render).catch(() => {});
  });
}

async function load(force = false) {
  if (data && !force && Date.now() - loadedAt < 4000) return data;
  data = await api('GET', base());
  loadedAt = Date.now();
  return data;
}

/** 'slug/key' -> the value with its result, equations under their own keys too (hover, completion in the editor). */
export async function valueIndex() {
  const d = await load().catch(() => null);
  const out = new Map();
  if (!d) return out;
  for (const r of d.results) {
    for (const v of r.values) {
      out.set(keyOf(r, v), { v, r, role: 'value' });
      if (v.eq) out.set(`${r.slug}/${v.key}-eq`, { v, r, role: 'eq' });
      if (v.eqn) out.set(`${r.slug}/${v.key}-eqn`, { v, r, role: 'eqn' });
    }
  }
  return out;
}

const LABVAL = /\\labval\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g;
const uncommented = (t) => t.split('\n').map((l) => l.replace(/(^|[^\\])((?:\\\\)*)%.*$/, '$1$2')).join('\n');

/** How often the text uses each value: the saved files, with the open ones as they are right now. */
export function useCounts() {
  const perFile = { ...((data && data.uses) || {}) };
  for (const [file, text] of ctx.openTexts()) {
    if (file.startsWith('lab/')) continue;
    const c = {};
    for (const m of uncommented(text).matchAll(LABVAL)) {
      const k = `${m[1].trim()}/${m[2].trim()}`;
      c[k] = (c[k] || 0) + 1;
    }
    perFile[file] = c;
  }
  const out = {};
  for (const c of Object.values(perFile)) for (const [k, n] of Object.entries(c)) out[k] = (out[k] || 0) + n;
  return out;
}

/** Opened from a module ("Open report" after sending values): the panel with that result unfolded. */
export async function showValues(slug) {
  openResults.add(slug);
  if (panel && panel.hidden) await toggleValues();
}

export async function toggleValues() {
  if (!panel) return;
  if (!panel.hidden) {
    panel.hidden = true;
    ctx.editor()?.focus();
    return;
  }
  panel.hidden = false;
  panel.innerHTML = `<div class="vp-head"><b>${L('Werte', 'Values')}</b></div><div class="hint vp-empty">${L('Lade …', 'Loading …')}</div>`;
  try {
    await load(true);
    render();
    panel.querySelector('.vp-search')?.focus();
  } catch (e) {
    panel.hidden = true;
    toast(e.message, 'error');
  }
}

const hay = (r, v) => `${plain(v.label)} ${v.key} ${v.text || ''} ${v.group || ''} ${plain(r.title)}`.toLowerCase();
const words = () => query.trim().toLowerCase().split(/\s+/).filter(Boolean);
const matches = (r, v, w) => w.every((x) => hay(r, v).includes(x));

function rowHtml(r, v, uses) {
  const k = keyOf(r, v);
  const n = (uses[k] || 0) + (uses[`${k}-eq`] || 0) + (uses[`${k}-eqn`] || 0);
  return `<div class="vp-row ${v.problem ? 'off' : ''}" data-k="${esc(k)}">
    <button class="vp-ins" title="${esc(L('Am Cursor einfügen', 'Insert at the cursor'))}: \\labval{${esc(r.slug)}}{${esc(v.key)}}"><span>${esc(plain(v.label))}</span><b>${esc(plain(v.text || v.latex))}</b></button>
    ${n ? `<i class="vp-n" title="${esc(L(`${n}× im Text`, `${n}× in the text`))}">${n}×</i>` : ''}
    ${v.eq || v.derived ? `<button class="vp-f ${openEq.has(k) ? 'on' : ''}" data-eq aria-expanded="${openEq.has(k)}" title="${esc(L('Gleichung zeigen', 'Show the equation'))}">ƒ</button>` : ''}
  </div>${openEq.has(k) ? eqBox(r, v) : ''}`;
}

function eqBox(r, v) {
  return `<div class="vp-eq" data-k="${esc(keyOf(r, v))}">
    ${v.problem ? `<div class="hint vp-warn">${esc(problemWords(v.problem))}</div>` : ''}
    ${equationHtml(v)}
    ${v.eq ? `<div class="vp-btns"><button class="btn xs" data-put="block" title="${esc(L('Als nummerierte Gleichung einfügen; sie bleibt mit dem Wert verbunden', 'Insert as a numbered equation; it stays linked to the value'))}">${L('Gleichung einfügen', 'Insert equation')}</button>
      <button class="btn xs ghost" data-put="numbers" title="${esc(L('Mit den Zahlen und dem Ergebnis', 'With the numbers and the result'))}">${L('mit Zahlen', 'with numbers')}</button>
      <button class="btn xs ghost" data-put="inline" title="${esc(L('In der Zeile', 'Within the line'))}">${L('im Text', 'inline')}</button></div>` : ''}
    ${v.derived ? `<div class="vp-own"><label>${L('Name', 'Name')} <input class="input xs" data-name value="${esc(v.label)}"></label>
      <label>${L('Stellen', 'Decimals')} <input class="input xs" data-nd type="number" min="0" max="8" value="${v.derived.nd ?? ''}"></label>
      <button class="btn xs ghost danger" data-del>${icon('trash')}${L('Löschen', 'Delete')}</button></div>` : ''}
  </div>`;
}

function problemWords(p) {
  return {
    missing: L('Ein Ausgangswert ist nicht mehr im Bericht. Der letzte Wert bleibt stehen und ist im PDF mit † markiert.', 'A source value is no longer in the report. The last number stays and is marked † in the PDF.'),
    number: L('Ein Ausgangswert ist keine einzelne Zahl mehr. Der letzte Wert bleibt, mit † markiert.', 'A source value is no longer a single number. The last number stays, marked †.'),
    units: L('Die Ausgangswerte haben jetzt verschiedene Einheiten. Der letzte Wert bleibt, mit † markiert.', 'The source values now have different units. The last number stays, marked †.'),
    undefined: L('Division durch null. Der letzte Wert bleibt, mit † markiert.', 'Division by zero. The last number stays, marked †.'),
  }[p] || L('Diese Rechnung geht nicht mehr auf.', 'This calculation no longer works.');
}

// ---------------------------------------------------------------- calculating a new value
const OP_HELP = {
  drop: ['Abfall von A auf B, in Prozent von A', 'Decline from A to B, in percent of A'],
  change: ['Änderung von A auf B, in Prozent von A', 'Change from A to B, in percent of A'],
  diff: ['A minus B', 'A minus B'],
  ratio: ['A geteilt durch B', 'A divided by B'],
  sum: ['Summe aller gewählten Werte', 'Sum of all chosen values'],
  mean: ['Mittelwert aller gewählten Werte', 'Mean of all chosen values'],
};

function optionsHtml(sel) {
  const out = [`<option value="">${L('Wert wählen …', 'Choose a value …')}</option>`];
  for (const r of data.results) {
    for (const [g, vals] of groupValues(r.values.filter((v) => typeof v.num === 'number'))) {
      const label = `${plain(r.title)}${g ? ` · ${g}` : ''}`;
      out.push(`<optgroup label="${esc(label)}">${vals.map((v) => `<option value="${esc(keyOf(r, v))}" ${keyOf(r, v) === sel ? 'selected' : ''}>${esc(plain(v.label))} = ${esc(plain(v.text))}</option>`).join('')}</optgroup>`);
    }
  }
  return out.join('');
}

function builderHtml() {
  const op = data.ops.find((o) => o.id === build.op) || data.ops[0];
  const letters = 'ABCDEFGHIJKL';
  return `<details class="vp-build" ${build.open ? 'open' : ''}><summary>${icon('plus')}${L('Wert berechnen', 'Calculate a value')}</summary>
    <label class="vp-f1">${L('Rechnung', 'Calculation')} <select class="input xs" data-op>${data.ops.map((o) => `<option value="${o.id}" ${o.id === op.id ? 'selected' : ''}>${esc(L(o.de, o.en))}</option>`).join('')}</select></label>
    <div class="hint">${esc(L(...OP_HELP[op.id]))}</div>
    ${build.args.map((a, i) => `<label class="vp-f1"><b>${letters[i]}</b> <select class="input xs" data-arg="${i}">${optionsHtml(a)}</select>${i >= op.min ? `<button class="btn xs ghost" data-rm="${i}" aria-label="${esc(L('Entfernen', 'Remove'))}">×</button>` : ''}</label>`).join('')}
    ${op.max > build.args.length ? `<button class="btn xs ghost" data-more>${L('Weiteren Wert', 'Add a value')}</button>` : ''}
    <div class="vp-prev" aria-live="polite"></div>
    <div class="vp-btns"><button class="btn xs primary" data-make="insert" disabled>${L('Berechnen und einfügen', 'Calculate and insert')}</button><button class="btn xs ghost" data-make="keep" disabled>${L('Nur speichern', 'Save only')}</button></div>
  </details>`;
}

const buildArgs = () => build.args.filter(Boolean).map((a) => ({ slug: a.slice(0, a.indexOf('/')), key: a.slice(a.indexOf('/') + 1) }));

let previewSeq = 0;
async function preview() {
  const box = panel.querySelector('.vp-prev');
  if (!box) return;
  const make = panel.querySelectorAll('[data-make]');
  make.forEach((b) => (b.disabled = true));
  const args = buildArgs();
  const op = data.ops.find((o) => o.id === build.op);
  if (args.length < op.min || args.length !== build.args.length) {
    box.innerHTML = '';
    return;
  }
  const seq = ++previewSeq;
  try {
    const r = await api('POST', `${base()}/preview`, { op: build.op, args });
    if (seq !== previewSeq) return;
    box.innerHTML = `<b>${esc(plain(r.value.text))}</b>${equationHtml({ eq: r.value.eqn })}`;
    make.forEach((b) => (b.disabled = false));
  } catch (e) {
    if (seq === previewSeq) box.innerHTML = `<span class="vp-warn">${esc(e.message)}</span>`;
  }
}

async function make(insertIt) {
  const r = await api('POST', `${base()}/derived`, { op: build.op, args: buildArgs(), lang: L('de', 'en') });
  build.args = build.args.slice(0, 2).map(() => '');
  build.open = true;
  await ctx.refreshFiles();
  await load(true);
  openResults.add(r.slug);
  openGroups.add(`${r.slug}|${r.value.group}`);
  render();
  if (insertIt) await insertValueTex(`\\labval{${r.slug}}{${r.value.key}}`);
  toast(L(`Berechnet: ${plain(r.value.text)}`, `Calculated: ${plain(r.value.text)}`), 'ok');
}

// ---------------------------------------------------------------- the list
function listHtml() {
  const w = words();
  const uses = useCounts();
  const usedRows = [], pickedRows = [];
  for (const r of data.results) for (const v of r.values) {
    const k = keyOf(r, v);
    if (!matches(r, v, w)) continue;
    if (uses[k] || uses[`${k}-eq`] || uses[`${k}-eqn`]) usedRows.push(rowHtml(r, v, uses));
    else if ((r.picked || []).includes(v.key)) pickedRows.push(rowHtml(r, v, uses));
  }
  const section = (id, title, rows, open) => (rows.length ? `<details class="vp-res vp-used" ${open ? 'open' : ''} data-r="${id}"><summary><span>${title}</span><i>${rows.length}</i></summary>${rows.join('')}</details>` : '');
  const res = data.results.map((r) => {
    const vals = r.values.filter((v) => matches(r, v, w));
    if (!vals.length) return '';
    const groups = groupValues(vals);
    const openR = w.length > 0 || openResults.has(r.slug) || data.results.length === 1;
    return `<details class="vp-res" data-r="${esc(r.slug)}" ${openR ? 'open' : ''}><summary><span>${esc(plain(r.title))}</span><i>${vals.length}</i></summary>
      ${groups.length === 1 && !groups[0][0] ? vals.map((v) => rowHtml(r, v, uses)).join('') : groups.map(([g, gv]) => {
        const gid = `${r.slug}|${g}`;
        return `<details class="vp-group" data-g="${esc(gid)}" ${w.length || openGroups.has(gid) || groups.length === 1 ? 'open' : ''}><summary><span>${esc(groupName(g))}</span><i>${gv.length}</i></summary>${gv.map((v) => rowHtml(r, v, uses)).join('')}</details>`;
      }).join('')}</details>`;
  }).join('');
  const none = !data.results.length
    ? `<div class="hint vp-empty">${L('Noch keine Werte in diesem Bericht. Importiere ein Ergebnis aus einem Modul, dann stehen alle seine Werte hier.', 'No values in this report yet. Import a result from a module and all its values appear here.')}</div>`
    : !res ? `<div class="hint vp-empty">${L('Nichts passt.', 'Nothing matches.')}</div>` : '';
  return `${section('@picked', L('Ausgewählt, noch nicht im Text', 'Chosen, not yet in the text'), pickedRows, openResults.has('@picked') || w.length)}${section('@used', L('Im Text verwendet', 'Used in the text'), usedRows, openResults.has('@used') || w.length)}${res}${none}`;
}

function findValue(k) {
  const i = k.indexOf('/');
  const r = data.results.find((x) => x.slug === k.slice(0, i));
  const v = r && r.values.find((x) => x.key === k.slice(i + 1));
  return v ? { r, v } : null;
}

function drawList() {
  const body = panel.querySelector('.vp-list');
  if (!body) return;
  const top = body.scrollTop;
  body.innerHTML = listHtml();
  body.scrollTop = top;
}

function render() {
  if (!panel) return;
  const total = data.results.reduce((n, r) => n + r.values.length, 0);
  panel.innerHTML = `<div class="vp-head"><b>${L('Werte', 'Values')}</b><span class="hint">${total}</span><span style="flex:1"></span>
      <button class="btn ghost icon xs" data-close aria-label="${esc(L('Schliessen', 'Close'))}" title="${esc(L('Schliessen', 'Close'))}">${icon('x')}</button></div>
    <input class="input sm vp-search" type="search" placeholder="${esc(L('Wert suchen', 'Search values'))}" aria-label="${esc(L('Wert suchen', 'Search values'))}" value="${esc(query)}">
    <div class="vp-list"></div>
    ${data.results.length ? `<div class="vp-foot">${builderHtml()}</div>` : ''}`;
  drawList();
  preview();
  panel.querySelector('[data-close]').onclick = () => toggleValues();
  panel.querySelector('.vp-search').oninput = (e) => {
    query = e.target.value;
    drawList();
  };
  wireList();
  wireBuilder();
}

function wireList() {
  const list = panel.querySelector('.vp-list');
  list.ontoggle = null;
  list.addEventListener('toggle', (e) => {
    const d = e.target;
    if (d.dataset.r) (d.open ? openResults.add(d.dataset.r) : openResults.delete(d.dataset.r));
    if (d.dataset.g) (d.open ? openGroups.add(d.dataset.g) : openGroups.delete(d.dataset.g));
  }, true);
  list.onclick = async (e) => {
    const row = e.target.closest('.vp-row');
    const box = e.target.closest('.vp-eq');
    try {
      if (row && e.target.closest('[data-eq]')) {
        const k = row.dataset.k;
        if (openEq.has(k)) openEq.delete(k);
        else openEq.add(k);
        const section = row.closest('.vp-res')?.dataset.r || '';
        drawList();
        if (openEq.has(k)) panel.querySelector(`.vp-res[data-r="${CSS.escape(section)}"] .vp-eq[data-k="${CSS.escape(k)}"]`)?.scrollIntoView({ block: 'nearest' });
        return;
      }
      if (row && e.target.closest('.vp-ins')) {
        const hit = findValue(row.dataset.k);
        if (hit) {
          await insertValueTex(`\\labval{${hit.r.slug}}{${hit.v.key}}`);
          drawList();
        }
        return;
      }
      if (box && e.target.closest('[data-put]')) {
        const hit = findValue(box.dataset.k);
        await insertValueTex(equationTex(hit.r.slug, hit.v, e.target.closest('[data-put]').dataset.put), { math: true });
        drawList();
        return;
      }
      if (box && e.target.closest('[data-del]')) {
        const hit = findValue(box.dataset.k);
        if (await deleteTargets([{ slug: hit.r.slug, value: hit.v.key }])) {
          await ctx.refreshFiles();
          await load(true);
          render();
        }
      }
    } catch (err) {
      toast(err.message, 'error', 8000);
    }
  };
  list.onchange = async (e) => {
    const box = e.target.closest('.vp-eq');
    if (!box || !(e.target.matches('[data-name]') || e.target.matches('[data-nd]'))) return;
    const hit = findValue(box.dataset.k);
    const body = e.target.matches('[data-name]') ? { label: e.target.value } : { nd: e.target.value };
    try {
      await api('POST', `${base()}/derived/${encodeURIComponent(hit.v.key)}`, body);
      await ctx.reloadFromDisk(`lab/${hit.r.slug}/`);
      await load(true);
      drawList();
    } catch (err) {
      toast(err.message, 'error', 8000);
    }
  };
}

function wireBuilder() {
  const foot = panel.querySelector('.vp-foot');
  if (!foot) return;
  const again = () => {
    foot.innerHTML = builderHtml();
    wireBuilder();
    preview();
  };
  const det = foot.querySelector('details');
  det.ontoggle = () => (build.open = det.open);
  foot.querySelector('[data-op]').onchange = (e) => {
    build.op = e.target.value;
    const op = data.ops.find((o) => o.id === build.op);
    build.args = build.args.slice(0, op.max);
    while (build.args.length < op.min) build.args.push('');
    again();
  };
  foot.querySelectorAll('[data-arg]').forEach((s) => (s.onchange = () => {
    build.args[+s.dataset.arg] = s.value;
    preview();
  }));
  foot.querySelectorAll('[data-rm]').forEach((b) => (b.onclick = (e) => {
    e.preventDefault();
    build.args.splice(+b.dataset.rm, 1);
    again();
  }));
  const more = foot.querySelector('[data-more]');
  if (more) more.onclick = (e) => {
    e.preventDefault();
    build.args.push('');
    again();
  };
  foot.querySelectorAll('[data-make]').forEach((b) => (b.onclick = async () => {
    b.disabled = true;
    try {
      await make(b.dataset.make === 'insert');
    } catch (err) {
      toast(err.message, 'error', 8000);
      b.disabled = false;
    }
  }));
}

/** Monaco: suggestions after \labval{. used first, then the rest; the range covers what was typed. */
export async function valueSuggestions(monaco, range, typed, { closeAfter = false } = {}) {
  const idx = await valueIndex();
  const uses = useCounts();
  const kinds = monaco.languages.CompletionItemKind;
  const out = [];
  for (const [k, e] of idx) {
    if (e.role !== 'value') continue;
    const used = uses[k] || 0;
    out.push({
      label: { label: plain(e.v.label), description: plain(e.v.text) },
      kind: kinds.Value,
      detail: `${plain(e.r.title)}${e.v.group ? ` · ${e.v.group}` : ''}${used ? ` · ${used}×` : ''}`,
      documentation: e.v.eq ? { value: `\`\`\`latex\n${e.v.eq}\n\`\`\`` } : undefined,
      filterText: `${e.r.slug} ${e.v.key} ${plain(e.v.label)} ${e.v.group || ''}`,
      sortText: `${used ? '0' : '1'}${plain(e.v.label).toLowerCase()}`,
      insertText: `${e.r.slug}}{${e.v.key}${closeAfter ? '' : '}'}`,
      range,
    });
  }
  return { suggestions: out };
}

/** Monaco: what \labval{slug}{key} under the mouse is. */
export async function valueHover(slug, key) {
  const idx = await valueIndex();
  const e = idx.get(`${slug}/${key}`);
  if (!e) return [{ value: `⚠ ${L('Kein Wert', 'No value')} **${slug} / ${key}** ${L('in diesem Bericht.', 'in this report.')}` }];
  const n = useCounts()[`${slug}/${key}`] || 0;
  const head = e.role === 'value' ? `**${plain(e.v.label)}** = ${plain(e.v.text)}` : `${L('Gleichung von', 'Equation of')} **${plain(e.v.label)}**`;
  const lines = [{ value: head }, { value: `_${plain(e.r.title)}${e.v.group ? ` · ${e.v.group}` : ''}${n ? ` · ${L(`${n}× im Text`, `${n}× in the text`)}` : ''}_` }];
  if (e.v.eq) lines.push({ value: `\`\`\`latex\n${e.role === 'eqn' ? e.v.eqn : e.v.eq}\n\`\`\`` });
  if (e.v.problem) lines.push({ value: `⚠ ${problemWords(e.v.problem)}` });
  return lines;
}
