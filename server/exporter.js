'use strict';
// Export (overview → Export): chosen pieces of the module environments of the active project in one ZIP, with
// everything they rest on. Per environment the folder <module>/<environment>/ holds
//   figures as PDF (vector) and PNG (and SVG where the module wrote one), tables as LaTeX and as CSV read from it,
//   the data sets (CSV), the values (CSV, JSON and the \labset macros), the texts (LaTeX and plain text),
//   the original measurement files as they were loaded (with SHA-256), the sources of the analysis (BibTeX) and
//   bundle.json (captions, labels, the module's request, its version) so the result can be rebuilt.
// At the top: a readme, all sources once (sources/literature.bib, sources.md: who cites what) and manifest.json with
// the size and SHA-256 of every file. The pieces come from the environment's report bundle (server/folio.js
// envPieces), the measurement files from the environment's own store (raw/), never from the page.
const fsp = require('fs').promises;
const path = require('path');
const crypto = require('crypto');
const { HttpError, isBundleRel, readJsonFile } = require('./util');
const { createZip } = require('./zip');

const FORMAT = 'folio-lab-export/1';
const MAX_ENVS = 60;
const MAX_BYTES = 1536 * 1024 * 1024;              // the ZIP writer has no zip64: stay well below 4 GB
const SUITE_VERSION = (() => {
  try {
    return require('../package.json').version || null;
  } catch {
    return null;
  }
})();

const listOf = (x) => (Array.isArray(x) ? x.map(String) : typeof x === 'string' && x ? [x] : []);
const sha256 = (buf) => crypto.createHash('sha256').update(buf).digest('hex');

// ---------------------------------------------------------------- names
const DIRS = {
  de: { fig: 'abbildungen', tab: 'tabellen', data: 'daten', val: 'werte', text: 'texte', raw: 'messdaten', src: 'quellen', readme: 'LIESMICH.md', contents: 'INHALT.md' },
  en: { fig: 'figures', tab: 'tables', data: 'data', val: 'values', text: 'texts', raw: 'measurements', src: 'sources', readme: 'README.md', contents: 'CONTENTS.md' },
};
const RESERVED = /^(con|prn|aux|nul|com\d|lpt\d)$/i;

/** A file or folder name that works on Windows, macOS and Linux. */
function safeName(s, fallback = 'item') {
  let t = String(s ?? '').normalize('NFC').replace(/[\u0000-\u001f\u007f<>:"/\\|?*]+/g, '_').replace(/\s+/g, ' ').trim();
  t = t.replace(/^[. ]+|[. ]+$/g, '').slice(0, 64).trim();
  return !t || RESERVED.test(t) ? fallback : t;
}

/** Names unique in one folder (case-insensitive, as on Windows): "a.csv", "a (2).csv". */
function uniquer() {
  const used = new Set();
  return (name) => {
    const ext = path.extname(name);
    const stem = name.slice(0, name.length - ext.length);
    let n = name;
    for (let i = 2; used.has(n.toLowerCase()); i++) n = `${stem} (${i})${ext}`;
    used.add(n.toLowerCase());
    return n;
  };
}

// ---------------------------------------------------------------- LaTeX → readable text
const GREEK = { alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ε', varepsilon: 'ε', zeta: 'ζ', eta: 'η', theta: 'θ', vartheta: 'ϑ', kappa: 'κ', lambda: 'λ', mu: 'µ', nu: 'ν', xi: 'ξ', pi: 'π', rho: 'ρ', sigma: 'σ', tau: 'τ', phi: 'φ', varphi: 'φ', chi: 'χ', psi: 'ψ', omega: 'ω', Gamma: 'Γ', Delta: 'Δ', Theta: 'Θ', Lambda: 'Λ', Xi: 'Ξ', Pi: 'Π', Sigma: 'Σ', Phi: 'Φ', Psi: 'Ψ', Omega: 'Ω', ohm: 'Ω', micro: 'µ' };
const SYMBOLS = { cdot: '·', times: '×', div: '÷', pm: '±', mp: '∓', leq: '≤', le: '≤', geq: '≥', ge: '≥', neq: '≠', ne: '≠', approx: '≈', sim: '∼', propto: '∝', to: '→', rightarrow: '→', leftarrow: '←', Rightarrow: '⇒', rightleftharpoons: '⇌', infty: '∞', partial: '∂', ll: '≪', gg: '≫', degree: '°', textdegree: '°', circ: '°', dots: '…', ldots: '…', cdots: '⋯', textendash: '–', textemdash: '—', AA: 'Å', permil: '‰', textperthousand: '‰', sqrt: '√', minus: '−', textpm: '±', textmu: 'µ', textasciitilde: '~', lbrace: '\u0002', rbrace: '\u0003', percent: '%', quad: ' ', qquad: ' ', in: '∈', notin: '∉', sum: '∑', prod: '∏', int: '∫', mid: '|', vert: '|', lvert: '|', rvert: '|', langle: '⟨', rangle: '⟩', forall: '∀', exists: '∃', cup: '∪', cap: '∩', subset: '⊂', neg: '¬', wedge: '∧', vee: '∨', colon: ':', ell: 'ℓ', hbar: 'ℏ', nabla: '∇', ast: '*', star: '*',
  surd: '√', equiv: '≡', longrightarrow: '→', longleftarrow: '←', leftrightarrow: '↔', dagger: '†', ddagger: '‡', prime: '′', textbar: '|',
  l: 'ł', L: 'Ł', o: 'ø', O: 'Ø', ss: 'ß', textbackslash: '\u0004', textasciicircum: '\u0006' };
const ACCENT = { bar: '\u0304', overline: '\u0304', hat: '\u0302', widehat: '\u0302', tilde: '\u0303', dot: '\u0307' };   // over one letter: x̄
const FUNCS = new Set(['max', 'min', 'arg', 'argmax', 'argmin', 'log', 'ln', 'lg', 'exp', 'sin', 'cos', 'tan', 'sinh', 'cosh', 'tanh', 'arcsin', 'arccos', 'arctan', 'sup', 'inf', 'lim', 'det', 'mod', 'gcd', 'deg', 'dim', 'sgn']);
const SUP = { 0: '⁰', 1: '¹', 2: '²', 3: '³', 4: '⁴', 5: '⁵', 6: '⁶', 7: '⁷', 8: '⁸', 9: '⁹', '-': '⁻', '−': '⁻', '+': '⁺' };
const SUB = { 0: '₀', 1: '₁', 2: '₂', 3: '₃', 4: '₄', 5: '₅', 6: '₆', 7: '₇', 8: '₈', 9: '₉', '-': '₋', '+': '₊' };

/** LaTeX snippet → plain text for captions, value tables and the readme (the .tex files themselves stay as they are).
 *  labval(key) gives the text of a value the snippet prints with \labval{<result>}{<key>}. */
function plainTex(s, labval) {
  let t = String(s ?? '');
  t = t.replace(/(^|[^\\])%[^\n]*/g, '$1');                                       // comments
  t = t.replace(/\\labval\{[^}]*\}\{([^}]*)\}/g, (_, k) => {
    const v = labval ? labval(k) : null;
    return v === null || v === undefined ? k : v;
  });
  t = t.replace(/\$''\$/g, '″').replace(/\$'\$/g, '′');
  t = t.replace(/,,/g, '„').replace(/``/g, '“').replace(/''/g, '”').replace(/\\\{/g, '\u0002').replace(/\\\}/g, '\u0003');
  t = t.replace(/~?\\(?:cite[pt]?|parencite|textcite|autocite)\*?(?:\[[^\]]*\])*\{([^}]*)\}/g, (_, k) => ` [${k.split(',').map((x) => x.trim()).join(', ')}]`);
  t = t.replace(/~?\\(?:label|ref|eqref|autoref|cref|Cref|pageref)\{[^}]*\}/g, '');
  t = t.replace(/\\(?:SI|qty)\{([^}]*)\}\{([^}]*)\}/g, '$1 $2').replace(/\\(?:num|si|unit)\{([^}]*)\}/g, '$1');
  t = fracs(t);
  t = t.replace(/\\_/g, '\u0001').replace(/\\\$/g, '\u0005').replace(/\\([%&#])/g, '$1').replace(/\{,\}/g, ',');
  t = t.replace(/\\[,;:!]|\\ |~/g, ' ').replace(/---/g, '—').replace(/--/g, '–');
  t = t.replace(/\\([a-zA-Z]+)(?:\{\})?/g, (m, n) => GREEK[n] || SYMBOLS[n] || (FUNCS.has(n) ? `${n} ` : /^(left|right|big|Big|bigg|Bigg|displaystyle|textstyle|limits|nolimits)$/.test(n) ? '' : m));
  t = t.replace(/\^\{?\\circ\}?|\^\{?°\}?/g, '°');
  t = t.replace(/\\(bar|overline|widehat|hat|tilde|dot)\s*(?:\{\s*(\p{L})\s*\}|(\p{L}))/gu, (_, c, a, b) => ((a || b) + ACCENT[c]).normalize('NFC'));
  t = t.replace(/\^\{([-−+]?\d+|\d*[-−+])\}|\^([-−+]?\d|[-−+])/g, (_, a, b) => [...(a || b)].map((c) => SUP[c] || c).join(''));
  t = t.replace(/_\{(\d+)\}|_(\d)/g, (_, a, b) => [...(a || b)].map((c) => SUB[c] || c).join(''));
  for (let i = 0; i < 4; i++) t = t.replace(/\\[a-zA-Z]+\*?(?:\[[^\]]*\])?\{([^{}]*)\}/g, '$1');   // \textbf{x} → x (nested)
  t = t.replace(/\\[a-zA-Z]+\*?/g, '').replace(/[_^]\{([^}]*)\}/g, '$1').replace(/_([A-Za-z0-9])/g, '$1').replace(/[{}$\\]/g, '');
  return t.replace(/\u0001/g, '_').replace(/\u0002/g, '{').replace(/\u0003/g, '}').replace(/\u0004/g, '\\').replace(/\u0005/g, () => '$').replace(/\u0006/g, '^').replace(/[ \t]+/g, ' ').replace(/\s*\n\s*/g, '\n').trim();
}

/** A name, title or description of one line: "95 %" is a per cent sign there and never starts a comment. */
const plainLabel = (s, labval) => plainTex(String(s ?? '').replace(/(?<!\\)%/g, '\\%'), labval);

/** \frac{a}{b} → a/(b) with balanced groups (a single symbol needs no brackets). */
function fracs(t) {
  for (let guard = 0; guard < 200; guard++) {
    const i = t.search(/\\[dt]?frac\s*\{/);
    if (i < 0) return t;
    const o1 = t.indexOf('{', i);
    const [a, e1] = group(t, o1);
    const o2 = t.slice(e1).search(/\S/) + e1;
    if (t[o2] !== '{') return t;
    const [b, e2] = group(t, o2);
    const w = (x) => (/^\s*[A-Za-z0-9.]+\s*$/.test(x) ? x.trim() : `(${x})`);
    t = `${t.slice(0, i)}${w(a)}/${w(b)}${t.slice(e2)}`;
  }
  return t;
}

/** Text of a balanced {...} group starting at s[i] === '{'; returns [content, index after it]. */
function group(s, i) {
  let depth = 0;
  for (let j = i; j < s.length; j++) {
    if (s[j] === '\\') {
      j++;
      continue;
    }
    if (s[j] === '{') depth++;
    else if (s[j] === '}' && --depth === 0) return [s.slice(i + 1, j), j + 1];
  }
  return [s.slice(i + 1), s.length];
}

/** The first tabular of a LaTeX table as rows of plain cells, or null when there is none. */
function tabularRows(tex, labval) {
  const s = String(tex || '');
  const m = /\\begin\{(tabular\*?|tabularx|tabulary|longtable|array)\}/.exec(s);
  if (!m) return null;
  const end = s.indexOf(`\\end{${m[1]}}`, m.index);
  let body = s.slice(m.index + m[0].length, end < 0 ? s.length : end);
  let groups = /^(tabular\*|tabularx|tabulary)$/.test(m[1]) ? 2 : 1;     // width and column spec, or the spec only
  body = body.replace(/^\s*\[[^\]]*\]/, '');
  while (groups-- > 0) {
    const k = body.search(/\S/);
    if (k < 0 || body[k] !== '{') break;
    body = body.slice(group(body, k)[1]);
  }
  body = body.replace(/\\(?:toprule|midrule|bottomrule|hline|endhead|endfirsthead|endfoot|endlastfoot|noalign\{[^}]*\})(?:\[[^\]]*\])?/g, '')
    .replace(/\\(?:cmidrule|cline)(?:\([^)]*\))?\{[^}]*\}/g, '').replace(/\\addlinespace(?:\[[^\]]*\])?/g, '');
  const rows = [];
  for (const line of body.split(/\\\\(?:\s*\[[^\]]*\])?/)) {
    if (!line.trim()) continue;
    const cells = [];
    for (const cell of line.split(/(?<!\\)&/)) {
      const mc = /^\s*\\multicolumn\{(\d+)\}\{[^}]*\}\{([\s\S]*)\}\s*$/.exec(cell);
      if (mc) {
        cells.push(plainTex(mc[2], labval));
        for (let k = 1; k < Number(mc[1]); k++) cells.push('');
      } else cells.push(plainTex(cell.replace(/\\multirow\{[^}]*\}\{[^}]*\}\{([^}]*)\}/g, '$1'), labval));
    }
    if (cells.some((c) => c !== '')) rows.push(cells);
  }
  return rows.length ? rows : null;
}

// ---------------------------------------------------------------- CSV and text
/** CSV with a BOM (spreadsheets then read umlauts right); German uses ';' as Excel does there. */
function csv(rows, lang) {
  const sep = lang === 'en' ? ',' : ';';
  const cell = (v) => {
    const s = v === null || v === undefined ? '' : typeof v === 'string' ? v : Array.isArray(v) ? v.join(', ') : String(v);
    return /["\n\r]/.test(s) || s.includes(sep) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return Buffer.from(`﻿${rows.map((r) => r.map(cell).join(sep)).join('\r\n')}\r\n`, 'utf8');
}

const kb = (n) => (n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`);
const mdCell = (s) => String(s ?? '').replace(/\|/g, '\\|').replace(/\s*\n\s*/g, ' ');

/** BibTeX entries by key (the text of each entry as written). */
function bibEntries(text) {
  const out = [];
  const s = String(text || '');
  const re = /@([a-zA-Z]+)\s*\{\s*([^,\s]+)\s*,/g;
  let m;
  while ((m = re.exec(s))) {
    const open = s.indexOf('{', m.index);
    const [, endAt] = group(s, open);
    out.push({ key: m[2], type: m[1].toLowerCase(), text: s.slice(m.index, endAt).trim() });
    re.lastIndex = endAt;
  }
  return out;
}

/** One field of a BibTeX entry, plain (title, author, year, doi, url). */
function bibField(entry, field) {
  const m = new RegExp(`(?:^|[,\\s])${field}\\s*=\\s*`, 'i').exec(entry.text);
  if (!m) return '';
  const s = entry.text.slice(m.index + m[0].length);
  if (s[0] === '{') return plainTex(group(s, 0)[0]);
  if (s[0] === '"') return plainTex(s.slice(1, s.indexOf('"', 1)));
  return plainTex((/^[^,}\n]*/.exec(s) || [''])[0]);
}

// ---------------------------------------------------------------- assembling
/**
 * The export of the given environments (no I/O: everything is passed in, so it can be tested on its own).
 * envs: [{ module, module_name, module_version, env, env_name, created, modified, bundle, read(rel) → Buffer|null,
 *          raw: [{name, data, added?}], keys: null (everything) | ['item:<id>', 'value:<key>', …] }]
 * Returns { entries: [{name, data}], manifest, warnings }.
 */
function assemble({ envs, lang = 'de', project = {}, now = new Date() }) {
  const lg = lang === 'en' ? 'en' : 'de';
  const T = (de, en) => (lg === 'en' ? en : de);
  const D = DIRS[lg];
  const root = safeName(`FolioLab-Export ${project.name || ''} ${now.toISOString().slice(0, 10)}`, 'FolioLab-Export');
  const entries = [];
  const files = [];
  const warnings = [];
  let total = 0;
  const put = (rel, data, origin) => {
    const buf = Buffer.isBuffer(data) ? data : Buffer.from(String(data), 'utf8');
    total += buf.length;
    if (total > MAX_BYTES) throw new HttpError(413, T('Der Export wäre grösser als 1.5 GB; wähle weniger aus.', 'The export would be larger than 1.5 GB; choose less.'));
    entries.push({ name: `${root}/${rel}`, data: buf, mtime: now });
    if (origin !== false) files.push({ path: rel, bytes: buf.length, sha256: sha256(buf), ...(origin || {}) });
    return rel;
  };

  const allBib = new Map();                       // key → {entry, users: [label]}
  const envOut = [];
  const modFolders = uniquer();
  const modNames = new Map();
  const envFolders = new Map();

  for (const e of envs) {
    const b = e.bundle || {};
    const items = Array.isArray(b.items) ? b.items : [];
    const keys = Array.isArray(e.keys) ? new Set(e.keys.map(String)) : null;
    const want = (k) => !keys || keys.has(k);
    if (!modNames.has(e.module)) {
      modNames.set(e.module, modFolders(safeName(e.module_name || b.module_name || e.module, e.module)));
      envFolders.set(e.module, uniquer());
    }
    const dir = `${modNames.get(e.module)}/${envFolders.get(e.module)(safeName(e.env_name || e.env, e.env))}`;
    const label = `${e.module_name || e.module} · ${e.env_name || e.env}`;
    const origin = { module: e.module, env: e.env };
    const names = { fig: uniquer(), tab: uniquer(), data: uniquer(), text: uniquer(), raw: uniquer() };
    const cites = new Map(items.filter((i) => i.kind === 'citation').map((i) => [i.key, i.title || i.key]));
    const read = (rel) => (rel && isBundleRel(rel) ? e.read(rel) : null);
    const got = { figures: [], tables: [], data: [], texts: [], values: [], raw: [] };
    const citedBy = new Map();                    // key → [piece]
    const cite = (list, piece) => (list || []).forEach((k) => {
      if (!citedBy.has(k)) citedBy.set(k, []);
      citedBy.get(k).push(piece);
    });
    const known = new Set();
    // the text of every value of the result, so plain texts and table CSVs show numbers instead of \labval macros
    const vtext = new Map();
    for (const vi of items.filter((i) => i.kind === 'values')) {
      for (const v of vi.values || []) {
        // the LaTeX form carries the decimal mark of the export language (448{,}6; the text form is always "448.6"),
        // unless it spells the unit in siunitx macros, which plainTex does not translate
        const fromTex = v.latex && !/\\(SI|si|qty|unit|num)\b/.test(v.latex) ? plainTex(v.latex) : '';
        vtext.set(v.key, fromTex || v.text || plainTex(v.latex));
        if (v.eq) vtext.set(`${v.key}-eq`, plainTex(v.eq));
        if (v.eqn) vtext.set(`${v.key}-eqn`, plainTex(v.eqn));
      }
    }
    const lv = (k) => (vtext.has(k) ? vtext.get(k) : null);

    for (const it of items) {
      if (it.kind === 'figure') {
        known.add(`item:${it.id}`);
        if (!want(`item:${it.id}`)) continue;
        const base = safeName(it.id, 'figure');
        const out = [];
        for (const [rel, ext] of [[it.file, '.pdf'], [it.preview, '.png'], [`fig/${it.id}.svg`, '.svg']]) {
          const data = read(rel);
          if (data && data.length) out.push(put(`${dir}/${D.fig}/${names.fig(base + (path.extname(rel || '') || ext))}`, data, { ...origin, item: it.id, kind: 'figure' }));
        }
        if (!out.length) warnings.push(`${label}: ${T('Abbildung', 'figure')} ${it.id} ${T('hat keine Datei', 'has no file')}`);
        got.figures.push({ id: it.id, caption: plainLabel(it.caption || it.title || '', lv), files: out, cites: it.cites || [], label: it.label || '' });
        cite(it.cites, `${T('Abb.', 'Fig.')} ${it.id}`);
      } else if (it.kind === 'table') {
        known.add(`item:${it.id}`);
        if (!want(`item:${it.id}`)) continue;
        const base = safeName(it.id, 'table');
        const tex = read(it.file);
        const out = [];
        if (tex) {
          out.push(put(`${dir}/${D.tab}/${names.tab(`${base}.tex`)}`, tex, { ...origin, item: it.id, kind: 'table' }));
          const rows = tabularRows(tex.toString('utf8'), lv);
          if (rows) out.push(put(`${dir}/${D.tab}/${names.tab(`${base}.csv`)}`, csv(rows, lg), { ...origin, item: it.id, kind: 'table-csv' }));
        } else warnings.push(`${label}: ${T('Tabelle', 'table')} ${it.id} ${T('hat keine Datei', 'has no file')}`);
        got.tables.push({ id: it.id, caption: plainLabel(it.caption || '', lv), notes: plainLabel(it.notes || '', lv), files: out, cites: it.cites || [] });
        cite(it.cites, `${T('Tab.', 'Table')} ${it.id}`);
      } else if (it.kind === 'data') {
        known.add(`item:${it.id}`);
        if (!want(`item:${it.id}`)) continue;
        const data = read(it.file);
        const ext = path.extname(it.file || '') || '.csv';
        const out = data ? [put(`${dir}/${D.data}/${names.data(safeName(it.id, 'data') + ext)}`, data, { ...origin, item: it.id, kind: 'data' })] : [];
        if (!data) warnings.push(`${label}: ${T('Datensatz', 'data set')} ${it.id} ${T('hat keine Datei', 'has no file')}`);
        got.data.push({ id: it.id, description: plainLabel(it.description || ''), columns: it.columns || [], labels: it.labels || {}, rows: it.rows || null, files: out });
      } else if (it.kind === 'text') {
        known.add(`item:${it.id}`);
        if (!want(`item:${it.id}`)) continue;
        const tex = read(it.file);
        const base = safeName(it.id, 'text');
        const out = [];
        if (tex) {
          out.push(put(`${dir}/${D.text}/${names.text(`${base}.tex`)}`, tex, { ...origin, item: it.id, kind: 'text' }));
          out.push(put(`${dir}/${D.text}/${names.text(`${base}.txt`)}`, `${plainTex(tex.toString('utf8'), lv)}\n`, { ...origin, item: it.id, kind: 'text-plain' }));
        }
        // the methods sentences one by one, when the module writes them as files of their own
        const steps = (it.steps || []).map((s) => ({ id: s.id, title: s.title || s.id, text: plainTex((read(s.file) || '').toString('utf8'), lv) })).filter((s) => s.text);
        got.texts.push({ id: it.id, title: plainLabel(it.title || it.id), files: out, steps });
        cite(it.cites, `${T('Text', 'Text')} ${it.id}`);
      } else if (it.kind === 'values') {
        for (const v of it.values || []) {
          known.add(`value:${v.key}`);
          if (want(`value:${v.key}`)) got.values.push(v);
        }
      }
    }
    if (keys) for (const k of keys) if (!known.has(k)) warnings.push(`${label}: ${k} ${T('gibt es in dieser Umgebung nicht mehr', 'is no longer in this environment')}`);

    // values: one table to read, one to compute with, and the macros the report uses
    if (got.values.length) {
      const head = lg === 'en'
        ? ['key', 'group', 'quantity', 'value', 'number', 'unit', 'equation', 'equation with numbers', 'kind', 'sources', 'LaTeX']
        : ['Schlüssel', 'Gruppe', 'Grösse', 'Wert', 'Zahl', 'Einheit', 'Gleichung', 'Gleichung mit Zahlen', 'Art', 'Quellen', 'LaTeX'];
      const rows = got.values.map((v) => [v.key, v.group || '', plainLabel(v.label || v.key), v.text || plainTex(v.latex), typeof v.num === 'number' && lg === 'de' ? String(v.num).replace('.', ',') : v.num ?? '', v.unit || '',
        v.eq ? plainTex(v.eq) : '', v.eqn ? plainTex(v.eqn) : '', v.kind || '', listOf(v.cites || v.refs).join(', '), v.latex || '']);
      put(`${dir}/${D.val}/${lg === 'en' ? 'values' : 'werte'}.csv`, csv([head, ...rows], lg), { ...origin, kind: 'values' });
      put(`${dir}/${D.val}/${lg === 'en' ? 'values' : 'werte'}.json`, `${JSON.stringify(got.values, null, 2)}\n`, { ...origin, kind: 'values' });
      const vt = read('values.tex');
      if (vt) put(`${dir}/${D.val}/values.tex`, vt, { ...origin, kind: 'values-tex' });
      got.values.forEach((v) => cite(listOf(v.cites || v.refs), `${T('Wert', 'value')} ${v.key}`));
    }

    // the original measurement files: from the environment's store, else from the bundle's source
    const raws = (e.raw || []).length ? e.raw : Object.entries((b.source && b.source.files) || {})
      .filter(([, d]) => typeof d === 'string' && d).map(([name, d]) => ({ name, data: Buffer.from(d, 'base64') }));
    for (const r of raws) {
      const data = Buffer.isBuffer(r.data) ? r.data : Buffer.from(r.data || '');
      const rel = put(`${dir}/${D.raw}/${names.raw(safeName(path.basename(String(r.name || 'file')), 'file'))}`, data, { ...origin, kind: 'measurement', original: r.name || '' });
      got.raw.push({ name: r.name || '', path: rel, bytes: data.length, sha256: sha256(data), added: r.added || null });
    }

    // sources: the whole bibliography of the analysis (also what a left-out piece cites: the methods rest on it)
    const bib = read('refs.bib');
    const entriesHere = bibEntries(bib ? bib.toString('utf8') : '');
    if (bib) put(`${dir}/${D.src}.bib`, bib, { ...origin, kind: 'bibliography' });
    for (const en of entriesHere) {
      if (!allBib.has(en.key)) allBib.set(en.key, { entry: en, users: [] });
      allBib.get(en.key).users.push(dir);
    }
    for (const k of cites.keys()) if (!entriesHere.some((x) => x.key === k)) warnings.push(`${label}: ${T('Quelle', 'source')} ${k} ${T('ohne BibTeX-Eintrag', 'has no BibTeX entry')}`);

    // bundle.json: what the module made, without the file contents, so the result can be traced and rebuilt
    const source = b.source ? { ...b.source, files: b.source.files ? Object.keys(b.source.files) : undefined } : null;
    put(`${dir}/bundle.json`, `${JSON.stringify({
      format: b.format, module: b.module || e.module, module_name: b.module_name || e.module_name, module_version: e.module_version || b.module_version || null,
      title: b.title, lang: b.lang, summary: b.summary, created: b.created, origin: b.origin || null, methods: b.methods || null,
      items: items.filter((i) => i.kind === 'citation' || (i.kind === 'values' ? true : want(`item:${i.id}`))).map((i) => (i.kind === 'values' ? { ...i, values: (i.values || []).filter((v) => want(`value:${v.key}`)) } : i)),
      source, warnings: b.warnings || undefined,
    }, null, 2)}\n`, { ...origin, kind: 'bundle' });

    // the environment's own contents list
    const srcLine = (k) => {
      const en = entriesHere.find((x) => x.key === k);
      const t = en ? [bibField(en, 'author'), bibField(en, 'year'), bibField(en, 'title')].filter(Boolean).join(', ') : plainTex(cites.get(k) || '');
      return `\`${k}\` ${t || ''}`.trim();
    };
    const md = [`# ${label}`, ''];
    md.push(`| | |`, `|---|---|`,
      `| ${T('Modul', 'Module')} | ${mdCell(e.module_name || e.module)} (\`${e.module}\`${e.module_version ? `, ${T('Version', 'version')} ${e.module_version}` : ''}) |`,
      `| ${T('Umgebung', 'Environment')} | ${mdCell(e.env_name || e.env)} (\`${e.env}\`) |`,
      ...(b.title ? [`| ${T('Titel', 'Title')} | ${mdCell(plainLabel(b.title))} |`] : []),
      ...(b.summary ? [`| ${T('Zusammenfassung', 'Summary')} | ${mdCell(plainLabel(b.summary))} |`] : []),
      ...(e.created ? [`| ${T('Angelegt', 'Created')} | ${e.created} |`] : []),
      ...(e.modified ? [`| ${T('Zuletzt geändert', 'Last changed')} | ${e.modified} |`] : []),
      `| ${T('Bericht erstellt', 'Report built')} | ${b.created || '–'} |`, '');
    if (got.figures.length) {
      md.push(`## ${T('Abbildungen', 'Figures')}`, '');
      for (const f of got.figures) md.push(`- **${f.id}**: ${f.caption || '–'}`, `  ${f.files.map((x) => `\`${x.slice(dir.length + 1)}\``).join(', ')}${f.cites.length ? ` · ${T('zitiert', 'cites')} ${f.cites.map((k) => `\`${k}\``).join(', ')}` : ''}`);
      md.push('');
    }
    if (got.tables.length) {
      md.push(`## ${T('Tabellen', 'Tables')}`, '');
      for (const t of got.tables) md.push(`- **${t.id}**: ${t.caption || '–'}${t.notes ? ` (${t.notes})` : ''}`, `  ${t.files.map((x) => `\`${x.slice(dir.length + 1)}\``).join(', ')}${t.cites.length ? ` · ${T('zitiert', 'cites')} ${t.cites.map((k) => `\`${k}\``).join(', ')}` : ''}`);
      md.push('', T('Die CSV einer Tabelle ist aus ihrer LaTeX-Fassung gelesen; massgebend ist die .tex-Datei.', 'A table\'s CSV is read from its LaTeX version; the .tex file is authoritative.'), '');
    }
    if (got.data.length) {
      md.push(`## ${T('Datensätze', 'Data sets')}`, '');
      for (const d of got.data) {
        const cols = (d.columns || []).map((c) => (d.labels && d.labels[c] ? `${c} (${plainLabel(d.labels[c])})` : c)).join(', ');
        md.push(`- **${d.id}**: ${d.description || '–'}`, `  ${d.files.map((x) => `\`${x.slice(dir.length + 1)}\``).join(', ')}${cols ? ` · ${T('Spalten', 'columns')}: ${cols}` : ''}${d.rows ? ` · ${d.rows} ${T('Zeilen', 'rows')}` : ''}`);
      }
      md.push('');
    }
    if (got.values.length) {
      md.push(`## ${T('Werte', 'Values')} (${got.values.length})`, '', `| ${T('Grösse', 'Quantity')} | ${T('Wert', 'Value')} | ${T('Gleichung', 'Equation')} |`, '|---|---|---|');
      for (const v of got.values) md.push(`| ${mdCell(plainLabel(v.label || v.key))} | ${mdCell(v.text || plainTex(v.latex))} | ${mdCell(v.eq ? plainTex(v.eq) : v.kind || '')} |`);
      md.push('', T(`Alle Spalten (Schlüssel, Zahl, Einheit, Gleichung mit Zahlen, Quellen, LaTeX) in \`${D.val}/werte.csv\` und \`${D.val}/werte.json\`; \`${D.val}/values.tex\` setzt sie als \\labval-Makros.`, `All columns (key, number, unit, equation with numbers, sources, LaTeX) in \`${D.val}/values.csv\` and \`${D.val}/values.json\`; \`${D.val}/values.tex\` defines them as \\labval macros.`), '');
    }
    if (got.texts.length) {
      md.push(`## ${T('Texte', 'Texts')}`, '');
      for (const t of got.texts) md.push(`- **${t.title}**: ${t.files.map((x) => `\`${x.slice(dir.length + 1)}\``).join(', ')}`);
      md.push('');
    }
    md.push(`## ${T('Messdaten (Originaldateien)', 'Measurements (original files)')}`, '');
    if (got.raw.length) {
      md.push(`| ${T('Datei', 'File')} | ${T('Grösse', 'Size')} | SHA-256 |`, '|---|---|---|');
      for (const r of got.raw) md.push(`| \`${r.path.slice(dir.length + 1)}\`${r.name && path.basename(r.path) !== r.name ? ` (${mdCell(r.name)})` : ''} | ${kb(r.bytes)} | \`${r.sha256}\` |`);
    } else md.push(e.rawOff ? T('Nicht mit exportiert (abgewählt).', 'Not exported (switched off).') : T('Diese Umgebung hat keine gespeicherten Messdateien.', 'This environment has no stored measurement files.'));
    md.push('', `## ${T('Quellen', 'Sources')}`, '');
    const keysHere = [...new Set([...cites.keys(), ...entriesHere.map((x) => x.key)])];
    if (keysHere.length) {
      for (const k of keysHere) md.push(`- ${srcLine(k)}${citedBy.has(k) ? ` · ${T('zitiert von', 'cited by')} ${citedBy.get(k).join(', ')}` : ''}`);
      md.push('', T(`BibTeX: \`${D.src}.bib\` (alle Quellen der Auswertung, auch die des Methodentexts).`, `BibTeX: \`${D.src}.bib\` (every source of the analysis, also those of the methods text).`));
    } else md.push(T('Keine Quellen angegeben.', 'No sources given.'));
    md.push('');
    put(`${dir}/${D.contents}`, md.join('\n'), { ...origin, kind: 'contents' });

    envOut.push({
      module: e.module, module_name: e.module_name || b.module_name || e.module, module_version: e.module_version || b.module_version || null,
      env: e.env, env_name: e.env_name || e.env, folder: dir, title: b.title || '', bundle_created: b.created || null,
      figures: got.figures.map((f) => f.id), tables: got.tables.map((t) => t.id), data: got.data.map((d) => d.id), texts: got.texts.map((t) => t.id),
      values: got.values.map((v) => v.key), measurements: got.raw.map((r) => ({ name: r.name, path: r.path, bytes: r.bytes, sha256: r.sha256 })), sources: keysHere,
    });
  }

  // all sources once
  if (allBib.size) {
    put(`${D.src}/${lg === 'en' ? 'literature' : 'literatur'}.bib`, `${[...allBib.values()].map((x) => x.entry.text).join('\n\n')}\n`, { kind: 'bibliography' });
    const md = [`# ${T('Quellen', 'Sources')}`, '', T(`${allBib.size} Quellen aus ${envs.length} Umgebung(en). BibTeX: \`literatur.bib\`.`, `${allBib.size} sources from ${envs.length} environment(s). BibTeX: \`literature.bib\`.`), ''];
    for (const [k, x] of [...allBib].sort((a, b) => a[0].localeCompare(b[0]))) {
      const f = (n) => bibField(x.entry, n);
      const where = [f('journal'), f('booktitle'), f('publisher'), f('institution'), f('organization')].filter(Boolean)[0] || '';
      const link = f('doi') ? `https://doi.org/${f('doi').replace(/^https?:\/\/(dx\.)?doi\.org\//, '')}` : f('url');
      md.push(`- \`${k}\` ${[f('author'), f('year') && `(${f('year')})`, f('title'), where].filter(Boolean).join('. ')}${link ? ` <${link}>` : ''}`, `  ${T('verwendet in', 'used in')}: ${[...new Set(x.users)].map((u) => `[${u}](../${encodeURI(u)}/${D.contents})`).join('; ')}`);
    }
    put(`${D.src}/${lg === 'en' ? 'sources' : 'quellen'}.md`, `${md.join('\n')}\n`, { kind: 'sources' });
  }

  const manifest = {
    format: FORMAT, created: now.toISOString(), folio_version: SUITE_VERSION, lang: lg,
    project: { id: project.id || null, name: project.name || null }, environments: envOut, warnings,
  };
  const readme = [
    `# ${T('Folio Lab – Export', 'Folio Lab – export')}`, '',
    `| | |`, '|---|---|',
    `| ${T('Projekt', 'Project')} | ${mdCell(project.name || '–')} |`,
    `| ${T('Erstellt', 'Created')} | ${now.toISOString().replace('T', ' ').slice(0, 19)} UTC |`,
    `| Folio Lab | ${SUITE_VERSION || '–'} |`,
    `| ${T('Sprache der Beschriftungen', 'Language of captions')} | ${lg === 'en' ? 'English' : 'Deutsch'} |`, '',
    `## ${T('Inhalt', 'Contents')}`, '',
    `| ${T('Modul', 'Module')} | ${T('Umgebung', 'Environment')} | ${T('Abb.', 'Fig.')} | ${T('Tab.', 'Tab.')} | ${T('Daten', 'Data')} | ${T('Werte', 'Values')} | ${T('Texte', 'Texts')} | ${T('Messdateien', 'Measurement files')} | ${T('Quellen', 'Sources')} |`,
    '|---|---|---|---|---|---|---|---|---|',
    ...envOut.map((x) => `| ${mdCell(x.module_name)}${x.module_version ? ` ${x.module_version}` : ''} | [${mdCell(x.env_name)}](${encodeURI(x.folder)}/${D.contents}) | ${x.figures.length} | ${x.tables.length} | ${x.data.length} | ${x.values.length} | ${x.texts.length} | ${x.measurements.length} | ${x.sources.length} |`),
    '', `## ${T('Aufbau', 'Layout')}`, '',
    '```',
    `${T('<Modul>/<Umgebung>/', '<module>/<environment>/')}`,
    `  ${D.contents.padEnd(20)}${T('was in diesem Ordner liegt, mit Bildunterschriften, Werten, Prüfsummen und Quellen', 'what is in this folder, with captions, values, checksums and sources')}`,
    `  ${(D.fig + '/').padEnd(20)}${T('Abbildungen als PDF (Vektor) und PNG', 'figures as PDF (vector) and PNG')}`,
    `  ${(D.tab + '/').padEnd(20)}${T('Tabellen als LaTeX und CSV', 'tables as LaTeX and CSV')}`,
    `  ${(D.data + '/').padEnd(20)}${T('die Datensätze hinter den Abbildungen (CSV)', 'the data sets behind the figures (CSV)')}`,
    `  ${(D.val + '/').padEnd(20)}${T('Werte mit Gleichung, Einheit und Quelle (CSV, JSON, LaTeX)', 'values with equation, unit and source (CSV, JSON, LaTeX)')}`,
    `  ${(D.text + '/').padEnd(20)}${T('Texte (Methoden usw.) als LaTeX und Klartext', 'texts (methods etc.) as LaTeX and plain text')}`,
    `  ${(D.raw + '/').padEnd(20)}${T('die Messdateien, wie sie geladen wurden', 'the measurement files as they were loaded')}`,
    `  ${(D.src + '.bib').padEnd(20)}${T('alle Quellen der Auswertung', 'every source of the analysis')}`,
    `  ${'bundle.json'.padEnd(20)}${T('Beschriftungen, Labels, Anfrage und Version des Moduls (zum Nachvollziehen)', 'captions, labels, the module\'s request and version (to trace and rebuild)')}`,
    `${(D.src + '/').padEnd(22)}${T('alle Quellen einmal, mit Angabe, wo sie verwendet werden', 'every source once, with where it is used')}`,
    `${'manifest.json'.padEnd(22)}${T('jede Datei mit Grösse und SHA-256, ihrer Herkunft und den Modulversionen', 'every file with size and SHA-256, its origin and the module versions')}`,
    '```', '',
    T('Die Prüfsummen in manifest.json und in den INHALT-Dateien belegen, dass die Messdateien unverändert sind (z. B. `Get-FileHash -Algorithm SHA256 <Datei>` unter Windows, `sha256sum <Datei>` unter Linux/macOS).',
      'The checksums in manifest.json and the CONTENTS files show that the measurement files are unchanged (e.g. `Get-FileHash -Algorithm SHA256 <file>` on Windows, `sha256sum <file>` on Linux/macOS).'),
    '', ...(warnings.length ? [`## ${T('Hinweise', 'Notes')}`, '', ...warnings.map((w) => `- ${w}`), ''] : []),
  ];
  put(D.readme, readme.join('\n'), { kind: 'readme' });
  // the manifest lists every file but itself
  entries.push({ name: `${root}/manifest.json`, data: Buffer.from(`${JSON.stringify({ ...manifest, files }, null, 2)}\n`, 'utf8'), mtime: now });
  return { entries, manifest: { ...manifest, files }, warnings, root };
}

// ---------------------------------------------------------------- loading from the active project
/** The measurement files an environment uses (state.json items → raw/), else all it stores. */
async function envRaw(envDir) {
  const man = (await readJsonFile(path.join(envDir, 'manifest.json'))) || {};
  const state = (await readJsonFile(path.join(envDir, 'state.json'))) || {};
  const all = man.raw && typeof man.raw === 'object' ? man.raw : {};
  const used = new Set(Object.values(state.items || {}).map((v) => v && v.raw).filter(Boolean));
  const ids = Object.keys(all).filter((rid) => !used.size || used.has(rid));
  for (const rid of used) if (!ids.includes(rid)) ids.push(rid);
  const out = [];
  for (const rid of ids) {
    // a plain file name inside raw/ (the modules keep the original name, spaces included: "<sha16>-M1 PDP.txt")
    if (!/^[^\\/:*?"<>|\x00-\x1f]{1,200}$/.test(rid) || /^\.+$/.test(rid) || /^\s|\s$/.test(rid)) continue;
    const data = await fsp.readFile(path.join(envDir, 'raw', rid)).catch(() => null);
    if (data) out.push({ name: (all[rid] && all[rid].name) || rid.replace(/^[0-9a-f]{16}-/, ''), data, added: (all[rid] && all[rid].added) || null });
  }
  return { raw: out, manifest: man };
}

/** body: {lang, envs: [{module, env, keys?: [..] | null, raw?: false}]} → {buffer, filename, manifest}. */
async function zip(body = {}) {
  const folio = require('./folio');
  const modules = require('./modules');
  const lang = body.lang === 'en' ? 'en' : 'de';
  const picks = Array.isArray(body.envs) ? body.envs.slice(0, MAX_ENVS + 1) : [];
  if (!picks.length) throw new HttpError(400, lang === 'en' ? 'Choose at least one environment to export' : 'Wähle mindestens eine Umgebung für den Export');
  if (picks.length > MAX_ENVS) throw new HttpError(400, `At most ${MAX_ENVS} environments per export`);
  const proj = await folio.activeProject();
  const seen = new Set();
  const envs = [];
  for (const p of picks) {
    const module = String(p.module || '');
    const env = String(p.env || '');
    if (!folio.ID.test(module) || !folio.ID.test(env)) throw new HttpError(400, 'Invalid module or environment');
    if (seen.has(`${module}/${env}`)) continue;
    seen.add(`${module}/${env}`);
    const keys = Array.isArray(p.keys) ? p.keys.map(String).slice(0, 5000) : null;
    const m = await modules.get(module);
    const d = await folio.envPieces(module, env, lang);
    const b = await folio.stageBundle(d.stage);
    const envDir = path.join(proj.dir, 'env', module, env);
    const { raw, manifest } = p.raw === false ? { raw: [], manifest: (await readJsonFile(path.join(envDir, 'manifest.json'))) || {} } : await envRaw(envDir);
    const files = new Map();
    for (const rel of b.files || []) {
      if (!isBundleRel(rel)) continue;
      const abs = await folio.stageFile(d.stage, rel);
      files.set(rel, await fsp.readFile(abs).catch(() => null));
    }
    envs.push({
      module, module_name: lang === 'en' ? m.name_en || m.name : m.name, module_version: m.version || b.module_version || null,
      env, env_name: manifest.name || env, created: manifest.created || null, modified: manifest.modified || null,
      bundle: b, read: (rel) => files.get(rel) || null, raw, rawOff: p.raw === false, keys,
    });
  }
  const out = assemble({ envs, lang, project: { id: proj.id, name: proj.name } });
  return { buffer: createZip(out.entries), filename: `${out.root}.zip`, manifest: out.manifest };
}

module.exports = { zip, assemble, plainTex, tabularRows, bibEntries, safeName, csv, FORMAT };
