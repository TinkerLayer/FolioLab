'use strict';
// All values of a report in one place, for the editor's Values panel: what the stored results hold, where the text uses
// them, and values calculated from others (percent decline between two points, a difference, a mean ...).
//
// A calculated value is an ordinary value of one ordinary result (module "derived", lab/<slug>/), so inserting it, the
// import manager, exports and removal treat it like any other. Its definition is in derived.json in that folder, and its
// number is worked out again whenever a result of the report changes (sync, called from lab.rebuildReferences). When a
// source is gone it keeps its last number, marked with \labstale, rather than printing a number nothing backs.
const fsp = require('fs').promises;
const path = require('path');
const { HttpError, writeFileAtomic, writeJsonAtomic } = require('./util');
const P = require('./projects');

const MODULE = 'derived';
const STORE = 'derived.json';
const SLUG = 'berechnete-werte';
const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,59}$/;
const KEY_RE = /^[A-Za-z0-9-]{1,80}$/;
const MAX_VALUES = 300;
const MAX_ARGS = 12;

const fraction = (top, bottom) => `\\frac{${top}}{${bottom}}`;
const OPS = {
  drop: { min: 2, max: 2, sym: '\\Delta_{\\%}', unit: 'percent', nd: 1, de: 'Prozentualer Abfall', en: 'Percent decline',
    calc: ([a, b]) => ((a - b) / a) * 100, tex: ([a, b]) => `${fraction(`${a} - ${b}`, a)} \\cdot 100\\,\\%` },
  change: { min: 2, max: 2, sym: '\\delta_{\\%}', unit: 'percent', nd: 1, de: 'Prozentuale Änderung', en: 'Percent change',
    calc: ([a, b]) => ((b - a) / a) * 100, tex: ([a, b]) => `${fraction(`${b} - ${a}`, a)} \\cdot 100\\,\\%` },
  diff: { min: 2, max: 2, sym: '\\Delta', unit: 'same', de: 'Differenz', en: 'Difference',
    calc: ([a, b]) => a - b, tex: ([a, b]) => `${a} - ${b}` },
  ratio: { min: 2, max: 2, sym: 'r', unit: 'ratio', nd: 3, de: 'Verhältnis', en: 'Ratio',
    calc: ([a, b]) => a / b, tex: ([a, b]) => fraction(a, b) },
  sum: { min: 2, max: MAX_ARGS, sym: '\\Sigma', unit: 'same', de: 'Summe', en: 'Sum',
    calc: (xs) => xs.reduce((s, x) => s + x, 0), tex: (xs) => xs.join(' + ') },
  mean: { min: 2, max: MAX_ARGS, sym: '\\bar{x}', unit: 'same', de: 'Mittelwert', en: 'Mean',
    calc: (xs) => xs.reduce((s, x) => s + x, 0) / xs.length, tex: (xs) => fraction(xs.join(' + '), xs.length) },
};

// ---------------------------------------------------------------- reading values
const NUMBER = /^\s*([+\-−]?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?)(?:\s+|(?=[^\d.,])|$)(.*?)\s*$/;
const UNIT = /^(?:1\/)?[A-Za-zµμΩ°%‰²³⁻¹·/()^][A-Za-z0-9µμΩ°%‰²³⁻¹·/()^ -]*$/;

/** {num, unit} of a printed value ("12.3 N"), or null; the same rule as labbundle.value_number. */
function parseValue(text) {
  const m = NUMBER.exec(String(text ?? ''));
  if (!m || (m[2] && !UNIT.test(m[2]))) return null;
  const n = Number(m[1].replace('−', '-').replace(',', '.'));
  return Number.isFinite(n) ? { num: n, unit: m[2] } : null;
}

const SUPERSCRIPT = { 0: '⁰', 1: '¹', 2: '²', 3: '³', 4: '⁴', 5: '⁵', 6: '⁶', 7: '⁷', 8: '⁸', 9: '⁹', '-': '⁻', '−': '⁻' };
/** What a value prints as plain text; some modules give only the LaTeX. The same rule as labbundle.latex_text. */
function textOf(v) {
  if (v.text) return v.text;
  return String(v.latex ?? '').replace(/\{,\}/g, ',').replace(/\\[,;: ]|~/g, ' ').replace(/\\([%&#])/g, '$1')
    .replace(/\^\{?([-−]?\d+)\}?/g, (_, n) => [...n].map((c) => SUPERSCRIPT[c]).join(''))
    .replace(/\$/g, '').replace(/\s+/g, ' ').trim();
}

function numberOf(v) {
  if (typeof v.num === 'number' && Number.isFinite(v.num)) return { num: v.num, unit: v.unit || (parseValue(textOf(v)) || {}).unit || '' };
  return parseValue(textOf(v));
}

/** Decimals the value is printed with. */
const decimals = (v) => {
  const m = /^\s*[+\-−]?\d+[.,](\d+)/.exec(textOf(v));
  return m ? m[1].length : 0;
};

/** The unit as LaTeX, from the printed value (the module already escaped it). */
function texUnit(v, unit) {
  const m = /\\,(.+)$/.exec(String(v.latex ?? ''));
  if (m) return m[1];
  return String(unit || '').replace(/[%&#_]/g, '\\$&');
}

/** The left side of "x = ...", where it is a short symbol. */
function leftSide(eq) {
  let depth = 0;
  const s = String(eq || '');
  for (let i = 0; i < s.length; i++) {
    if (s[i] === '\\') i++;
    else if (s[i] === '{') depth++;
    else if (s[i] === '}') depth--;
    else if (s[i] === '=' && !depth) return s.slice(0, i).trim().length <= 40 ? s.slice(0, i).trim() : '';
  }
  return '';
}

const symbolOf = (v) => v.sym || leftSide(v.eq) || `\\text{${String(v.label || v.key)}}`;
const valuesIn = (man) => (man.items || []).filter((i) => i.kind === 'values').flatMap((i) => i.values || []);

function printed(x, nd, lang) {
  let s = x.toFixed(nd);
  if (s.startsWith('-') && !/[1-9]/.test(s)) s = s.slice(1);
  return { text: s, latex: (lang === 'en' ? s : s.replace('.', ',')).replace('-', '$-$') };
}

// ---------------------------------------------------------------- calculating
/** A calculated value from its definition, or {problem}. find(slug, key) -> the source value with its result's lang. */
function evaluate(def, find) {
  const op = OPS[def.op];
  if (!op) return { problem: 'unknown' };
  const src = def.args.map((a) => find(a.slug, a.key));
  if (src.some((s) => !s)) return { problem: 'missing' };
  const nums = src.map(numberOf);
  if (nums.some((n) => !n)) return { problem: 'number' };
  const units = nums.map((n) => n.unit);
  if (op.unit !== 'ratio' && units.some((u) => u !== units[0])) return { problem: 'units' };
  const x = op.calc(nums.map((n) => n.num));
  if (!Number.isFinite(x)) return { problem: 'undefined' };
  const lang = src[0].lang === 'en' ? 'en' : 'de';
  const nd = Number.isInteger(def.nd) ? def.nd : op.nd ?? Math.max(...src.map(decimals));
  const unit = op.unit === 'percent' ? '%' : op.unit === 'same' ? units[0] : units[0] === units[1] ? '' : `${units[0]}/${units[1]}`;
  const uTex = op.unit === 'percent' ? '\\%' : op.unit === 'same' ? texUnit(src[0], units[0]) : units[0] === units[1] ? '' : `${texUnit(src[0], units[0])}/${texUnit(src[1], units[1])}`;
  const p = printed(x, nd, lang);
  const latex = p.latex + (uTex ? `\\,${uTex}` : '');
  const eq = `${op.sym} = ${op.tex(src.map(symbolOf))}`;
  const eqn = `${op.sym} = ${op.tex(src.map((s) => `\\text{${s.latex}}`))} = \\text{${latex}}`;
  return {
    value: { key: def.key, label: def.label, latex, text: p.text + (unit ? ` ${unit}` : ''), group: lang === 'en' ? 'Calculated' : 'Berechnet', sym: op.sym, eq, eqn, num: x, ...(unit ? { unit } : {}), derived: { op: def.op, args: def.args, nd } },
  };
}

/** All definitions in order (a value can use the ones before it). Returns the values and the definitions with the last
 *  good number of each; a value without a usable source keeps that number, marked. */
function computeAll(store, all) {
  const known = new Map();
  for (const man of all) {
    if (man.fork || man.module === MODULE) continue;
    for (const v of valuesIn(man)) known.set(`${man.slug}/${v.key}`, { ...v, lang: man.lang });
  }
  const derivedSlug = (all.find((m) => m.module === MODULE) || {}).slug;
  const values = [];
  const defs = [];
  for (const d of store.values) {
    const r = evaluate(d, (slug, key) => known.get(`${slug}/${key}`));
    let v = r.value;
    let last = d.last;
    if (v) last = { latex: v.latex, text: v.text, num: v.num, unit: v.unit || '', eq: v.eq, eqn: v.eqn, group: v.group, lang: known.get(`${d.args[0].slug}/${d.args[0].key}`).lang };
    else {
      // no usable source: the last number stays, marked, and an equation already in the text keeps printing
      const held = d.last || { latex: '--', text: '--' };
      v = { key: d.key, label: d.label, latex: `\\labstale{${held.latex}}`, text: held.text, group: held.group || 'Berechnet', problem: r.problem,
        derived: { op: d.op, args: d.args, ...(Number.isInteger(d.nd) ? { nd: d.nd } : {}) }, ...(typeof held.num === 'number' ? { num: held.num } : {}), ...(held.unit ? { unit: held.unit } : {}),
        ...(held.eq ? { eq: held.eq } : {}), ...(held.eqn ? { eqn: `${held.eqn}\\labstalemark` } : {}) };
    }
    values.push(v);
    defs.push({ key: d.key, label: d.label, op: d.op, args: d.args, ...(Number.isInteger(d.nd) ? { nd: d.nd } : {}), ...(last ? { last } : {}) });
    if (derivedSlug) known.set(`${derivedSlug}/${d.key}`, { ...v, lang: last ? last.lang : 'de' });
  }
  return { values, defs };
}

const clean = (s) => String(s ?? '').replace(/[\r\n%]+/g, ' ').trim();

function valuesTex(slug, values) {
  const lines = ['% Values calculated from other values of this report. Generated by Folio Lab; do not edit.', `% Use as \\labval{${slug}}{<key>}.`];
  for (const v of values) {
    lines.push(`\\labset{${slug}}{${v.key}}{${v.latex}}% ${clean(v.label)}`);
    for (const f of ['eq', 'eqn']) if (v[f]) lines.push(`\\labset{${slug}}{${v.key}-${f}}{${v[f]}}% ${f}: ${clean(v.label)}`);
  }
  return `${lines.join('\n')}\n`;
}

// ---------------------------------------------------------------- the result that holds them
const stagingRoot = (id) => path.join(P.projectDir(id), '.staging');

async function readStore(id, slug) {
  const lab = require('./lab');
  try {
    const s = JSON.parse(await fsp.readFile(path.join(lab.labDir(id), slug, STORE), 'utf8'));
    return { values: Array.isArray(s.values) ? s.values.filter((d) => d && KEY_RE.test(String(d.key)) && Array.isArray(d.args)) : [] };
  } catch {
    return { values: [] };
  }
}

/** Write the calculated values into their result. Only when something changed; returns true then. */
async function writeOut(id, slug, store, all) {
  const lab = require('./lab');
  const dir = path.join(lab.labDir(id), slug);
  const man = await lab.readManifest(id, slug);
  const { values, defs } = computeAll(store, all);
  const before = valuesIn(man);
  const sameDefs = JSON.stringify((await readStore(id, slug)).values) === JSON.stringify(defs);
  if (sameDefs && JSON.stringify(before) === JSON.stringify(values)) return false;
  const root = stagingRoot(id);
  await writeJsonAtomic(path.join(dir, STORE), { format: 1, values: defs }, 2, root);
  if (values.length) await writeFileAtomic(path.join(dir, 'values.tex'), valuesTex(slug, values), root);
  const items = values.length ? [{ kind: 'values', file: 'values.tex', values }] : [];
  const files = [...new Set([...(man.files || []).filter((f) => f !== 'values.tex'), STORE, ...(values.length ? ['values.tex'] : [])])].sort();
  await writeJsonAtomic(path.join(dir, 'bundle.json'), { ...man, items, files, lang: (defs.find((d) => d.last) || { last: {} }).last.lang || man.lang, updated: new Date().toISOString() }, 2, root);
  return true;
}

/** Follow the other results: called whenever a result changes. Definitions whose value was deleted (import manager) go. */
async function sync(id) {
  const lab = require('./lab');
  const all = await lab.list(id);
  const man = all.find((m) => m.module === MODULE);
  if (!man) return false;
  const store = await readStore(id, man.slug);
  const kept = new Set(valuesIn(man).map((v) => v.key));
  store.values = store.values.filter((d) => kept.has(d.key));
  return writeOut(id, man.slug, store, all);
}

async function holder(id, lang) {
  const lab = require('./lab');
  const found = (await lab.list(id)).find((m) => m.module === MODULE);
  if (found) return found;
  return lab.save(id, {
    format: lab.FORMAT, module: MODULE, module_name: 'Folio Lab', title: lang === 'en' ? 'Calculated values' : 'Berechnete Werte', slug: SLUG, lang: lang === 'en' ? 'en' : 'de',
    summary: lang === 'en' ? 'Values calculated from other values of this report' : 'Aus anderen Werten dieses Berichts berechnet', created: new Date().toISOString(), items: [],
    files: { [STORE]: Buffer.from(JSON.stringify({ format: 1, values: [] })).toString('base64') }, source: null,
  }, 'new', { action: 'derived' });
}

function checkDef(body, all, derivedSlug, before) {
  const op = OPS[body.op];
  if (!op) throw new HttpError(400, 'Unknown calculation');
  const args = Array.isArray(body.args) ? body.args.map((a) => ({ slug: String((a && a.slug) || ''), key: String((a && a.key) || '') })) : [];
  if (args.length < op.min || args.length > op.max) throw new HttpError(400, op.min === op.max ? `This calculation takes ${op.min} values` : `This calculation takes ${op.min} to ${op.max} values`);
  const earlier = new Set(before.map((d) => d.key));
  for (const a of args) {
    if (!SLUG_RE.test(a.slug) || !KEY_RE.test(a.key)) throw new HttpError(400, 'Invalid value');
    // a calculated value may use only the ones made before it, so the order of calculation stays clear
    if (a.slug === derivedSlug && !earlier.has(a.key)) throw new HttpError(400, 'A calculated value can only use values made before it');
  }
  const nd = body.nd === undefined || body.nd === null || body.nd === '' ? undefined : Number(body.nd);
  if (nd !== undefined && !(Number.isInteger(nd) && nd >= 0 && nd <= 8)) throw new HttpError(400, 'Decimals must be 0 to 8');
  return { op, args, nd };
}

function defaultLabel(op, src, lang) {
  const name = (v) => clean(v.label || v.key);
  const word = op[lang === 'en' ? 'en' : 'de'];
  return src.length === 2 ? `${word}: ${name(src[0])} → ${name(src[1])}` : `${word}: ${src.map(name).join(', ')}`;
}

/** Why a calculation cannot be made, in words for the panel. */
function problemText(problem, lang) {
  const en = lang === 'en';
  return {
    missing: en ? 'A source value is no longer in the report.' : 'Ein Ausgangswert ist nicht mehr im Bericht.',
    number: en ? 'A source value is not a single number.' : 'Ein Ausgangswert ist keine einzelne Zahl.',
    units: en ? 'The values have different units.' : 'Die Werte haben verschiedene Einheiten.',
    undefined: en ? 'The result is undefined (division by zero).' : 'Das Ergebnis ist nicht definiert (Division durch null).',
  }[problem] || (en ? 'This calculation is not possible.' : 'Diese Rechnung ist nicht möglich.');
}

/** Check a calculation against the values there are now, without storing anything. */
async function trialOf(id, body) {
  const lab = require('./lab');
  const lang = body.lang === 'en' ? 'en' : 'de';
  const first = await lab.list(id);
  const dman = first.find((m) => m.module === MODULE);
  const pre = dman ? await readStore(id, dman.slug) : { values: [] };
  const { op, args, nd } = checkDef(body, first, dman ? dman.slug : null, pre.values);
  const look = computeAll(pre, first);
  const lookup = (slug, key) => {
    if (dman && slug === dman.slug) {
      const v = look.values.find((x) => x.key === key);
      return v ? { ...v, lang: dman.lang } : null;
    }
    const m = first.find((x) => x.slug === slug && !x.fork);
    const v = m && valuesIn(m).find((x) => x.key === key);
    return v ? { ...v, lang: m.lang } : null;
  };
  const trial = evaluate({ key: 'x', label: 'x', op: body.op, args, nd }, lookup);
  if (trial.problem) throw new HttpError(400, problemText(trial.problem, lang));
  return { op, args, nd, lookup, lang, pre, value: trial.value };
}

/** What a calculation would give. body as for addDerived. */
async function previewDerived(id, body = {}) {
  const { value } = await trialOf(id, body);
  return { value: { latex: value.latex, text: value.text, eq: value.eq, eqn: value.eqn, unit: value.unit || '' } };
}

/** A new calculated value. body: {op, args: [{slug, key}], label?, nd?, lang?}. */
async function addDerived(id, body = {}) {
  const lab = require('./lab');
  // the calculation is checked before anything is stored, so a refused one leaves no empty result behind
  const { op, args, nd, lookup, lang, pre } = await trialOf(id, body);
  if (pre.values.length >= MAX_VALUES) throw new HttpError(400, `At most ${MAX_VALUES} calculated values`);
  const man = await holder(id, lookup(args[0].slug, args[0].key).lang || lang);
  return lab.lock(id, async () => {
    const all = await lab.list(id);
    const store = await readStore(id, man.slug);
    let n = store.values.length + 1;
    const have = new Set(store.values.map((d) => d.key));
    while (have.has(`${body.op}-${n}`)) n++;
    const key = `${body.op}-${n}`;
    const label = clean(body.label).slice(0, 120) || defaultLabel(op, args.map((a) => lookup(a.slug, a.key)), lookup(args[0].slug, args[0].key).lang);
    store.values.push({ key, label, op: body.op, args, ...(nd !== undefined ? { nd } : {}) });
    await writeOut(id, man.slug, store, all);
    await lab.rebuildReferences(id);
    await P.touch(id);
    const saved = valuesIn(await lab.readManifest(id, man.slug)).find((v) => v.key === key);
    return { slug: man.slug, value: saved };
  });
}

/** Change a calculated value. body: {label?, nd?, op?, args?}. */
async function updateDerived(id, key, body = {}) {
  const lab = require('./lab');
  return lab.lock(id, async () => {
    const all = await lab.list(id);
    const man = all.find((m) => m.module === MODULE);
    if (!man) throw new HttpError(404, 'No calculated values in this report');
    const store = await readStore(id, man.slug);
    const i = store.values.findIndex((d) => d.key === key);
    if (i < 0) throw new HttpError(404, `No calculated value "${key}"`);
    const old = store.values[i];
    const next = { ...old };
    if ('op' in body || 'args' in body || 'nd' in body) {
      const c = checkDef({ op: body.op ?? old.op, args: body.args ?? old.args, nd: 'nd' in body ? body.nd : old.nd }, all, man.slug, store.values.slice(0, i));
      next.op = body.op ?? old.op;
      next.args = c.args;
      if (c.nd === undefined) delete next.nd;
      else next.nd = c.nd;
    }
    if ('label' in body) next.label = clean(body.label).slice(0, 120) || old.label;
    store.values[i] = next;
    await writeOut(id, man.slug, store, all);
    await P.touch(id);
    return { slug: man.slug, value: valuesIn(await lab.readManifest(id, man.slug)).find((v) => v.key === key) };
  });
}

// ---------------------------------------------------------------- the panel
const LABVAL = /\\labval\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g;

/** The text without its comments (an escaped \% stays). */
const uncommented = (t) => t.split('\n').map((l) => l.replace(/(^|[^\\])((?:\\\\)*)%.*$/, '$1$2')).join('\n');

/** Where the report's own .tex files use values: {file: {'slug/key': count}}. */
async function usesByFile(id) {
  const root = P.filesDir(id);
  const out = {};
  const walk = async (d, rel) => {
    for (const e of await fsp.readdir(d, { withFileTypes: true }).catch(() => [])) {
      if (e.name.startsWith('.') || e.name === 'node_modules' || (!rel && e.name === 'lab')) continue;
      const abs = path.join(d, e.name);
      if (e.isDirectory()) await walk(abs, `${rel}${e.name}/`);
      else if (/\.tex$/i.test(e.name)) {
        const text = uncommented(await fsp.readFile(abs, 'utf8').catch(() => ''));
        const counts = {};
        for (const m of text.matchAll(LABVAL)) {
          const k = `${m[1].trim()}/${m[2].trim()}`;
          counts[k] = (counts[k] || 0) + 1;
        }
        if (Object.keys(counts).length) out[`${rel}${e.name}`] = counts;
      }
    }
  };
  await walk(root, '');
  return out;
}

/** Every value of the report, by result, with where the text uses them. */
async function catalogue(id) {
  const lab = require('./lab');
  const all = await lab.list(id);
  const results = all.filter((m) => !m.fork && valuesIn(m).length).map((m) => ({
    slug: m.slug, title: m.title, module: m.module, module_name: m.module_name || m.module, lang: m.lang, updated: m.updated, derived: m.module === MODULE,
    picked: m.pick && Array.isArray(m.pick.values) ? m.pick.values : [],      // chosen in the module or the import dialog
    values: valuesIn(m).map((v) => {
      const read = v.num === undefined ? parseValue(textOf(v)) : null;
      return { ...v, text: textOf(v), ...(read ? { num: read.num, unit: v.unit || read.unit } : {}) };
    }),
  }));
  results.sort((a, b) => a.derived - b.derived);
  return { results, uses: await usesByFile(id), ops: Object.entries(OPS).map(([id_, o]) => ({ id: id_, de: o.de, en: o.en, min: o.min, max: o.max })) };
}

module.exports = { MODULE, OPS, catalogue, addDerived, previewDerived, updateDerived, sync, parseValue, evaluate };
