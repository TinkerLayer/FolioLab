'use strict';
// Deleting single pieces (a figure, table, text, data set, value or reference) out of a stored result.
//
// What was deleted is kept in the manifest as `deleted: {items, values, citations}`. The same strip runs on the
// current folder, on every history/<n>/ and on the variants, and again in lab.save(), so Refresh and Update cannot
// bring a deleted piece back. No dependency on lab.js: its composeMethods is passed in.
const fs = require('fs');
const fsp = fs.promises;
const path = require('path');

const METHODS_RE = /method|methodik/i;
const { isBundleRel } = require('./util');
const STEP_KINDS = ['figure', 'table', 'text'];
const PIECE_KINDS = ['figure', 'table', 'text', 'data'];

const isMethods = (it) => it.kind === 'text' && (it.methods === true || METHODS_RE.test(it.id || '') || METHODS_RE.test(it.title || ''));
const isPiece = (it) => PIECE_KINDS.includes(it.kind) && !isMethods(it);
const stem = (f) => String(f || '').replace(/\.[^./]+$/, '');
const safeRel = isBundleRel;
const strList = (v) => (Array.isArray(v) ? [...new Set(v.map(String))].slice(0, 2000) : []);
// a figure and its data set can share an id: deleted pieces are named "<kind>:<id>" (a bare id means every kind)
const pieceKey = (it) => `${it.kind}:${it.id}`;
const isNamed = (names, it) => names.has(pieceKey(it)) || names.has(it.id);

/** {items, values, citations}, or null when nothing is named. */
function cleanDeleted(d) {
  const out = { items: strList(d && d.items), values: strList(d && d.values), citations: strList(d && d.citations) };
  return out.items.length || out.values.length || out.citations.length ? out : null;
}

function mergeDeleted(a, b) {
  return cleanDeleted({
    items: [...((a && a.items) || []), ...((b && b.items) || [])],
    values: [...((a && a.values) || []), ...((b && b.values) || [])],
    citations: [...((a && a.citations) || []), ...((b && b.citations) || [])],
  });
}

const CITE_RE = /\\([a-zA-Z]*[cC]ite[a-zA-Z]*)\*?((?:\s*\[[^\]]*\]){0,2})\s*\{([^{}]*)\}/g;

function citesIn(t) {
  const out = [];
  for (const m of String(t || '').matchAll(CITE_RE)) out.push(...m[3].split(',').map((s) => s.trim()).filter(Boolean));
  return out;
}

/** The text without citation keys `keys`; a \cite left empty goes, with the tie or space before it. */
function dropCites(text, keys) {
  if (!keys.size) return text;
  let out = '';
  let at = 0;
  for (const m of String(text).matchAll(CITE_RE)) {
    const list = m[3].split(',').map((s) => s.trim()).filter(Boolean);
    if (!list.some((k) => keys.has(k))) continue;
    const rest = list.filter((k) => !keys.has(k));
    let start = m.index;
    if (!rest.length && (text[start - 1] === '~' || (text[start - 1] === ' ' && /\S/.test(text[start - 2] || '')))) start--;
    out += text.slice(at, Math.max(at, start));
    if (rest.length) out += m[0].replace(/\{[^{}]*\}$/, `{${rest.join(',')}}`);
    at = m.index + m[0].length;
  }
  return out + text.slice(at);
}

const VALUE_RE = /\\labval\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g;
const ABBREVIATION = /(?:^|[\s(~])(?:Abb|Fig|Tab|Gl|Eq|Nr|bzw|ca|vgl|ggf|sog|vs|Ref|Kap|Sec|etc|z\.B|d\.h|u\.a)$/;
const endsSentence = (t, i) => /[.!?]/.test(t[i]) && (i + 1 >= t.length || /\s/.test(t[i + 1])) && t[i - 1] !== '\\' && !ABBREVIATION.test(t.slice(Math.max(0, i - 8), i));

function balanced(s) {
  let depth = 0;
  let dollars = 0;
  for (let i = 0; i < s.length; i++) {
    if (s[i] === '\\') i++;
    else if (s[i] === '{') depth++;
    else if (s[i] === '}' && --depth < 0) return false;
    else if (s[i] === '$') dollars++;
  }
  return depth === 0 && dollars % 2 === 0;
}

/** The sentence around [s, e) as [start, end], or null when it cannot be cut safely (table row, environment, argument). */
function sentenceAround(t, s, e) {
  const parA = t.lastIndexOf('\n\n', s);
  const lo = parA < 0 ? 0 : parA + 2;
  let a = lo;
  for (let i = s - 1; i >= lo; i--) {
    if (endsSentence(t, i)) {
      a = i + 1;
      break;
    }
  }
  while (a < s && /\s/.test(t[a])) a++;
  const parZ = t.indexOf('\n\n', e);
  const hi = parZ < 0 ? t.length : parZ;
  let b = hi;
  for (let i = e; i < hi; i++) {
    if (endsSentence(t, i)) {
      b = i + 1;
      break;
    }
  }
  const seg = t.slice(a, b);
  if (!balanced(seg) || /\\begin|\\end|&|\\\\/.test(seg)) return null;
  while (b < hi && (t[b] === ' ' || t[b] === '\t')) b++;
  return [a, b];
}

/** The text without the sentences printing values `keys` of result `slug`. Where a sentence cannot be cut (a table
 *  row, an environment) the value prints a dash, marked †. Returns {text, sentences}. */
function dropValues(text, slug, keys) {
  const t = String(text);
  const hits = [...t.matchAll(VALUE_RE)].filter((m) => m[1].trim() === slug && keys.has(m[2].trim()));
  if (!hits.length) return { text: t, sentences: 0 };
  const cuts = [];
  for (const m of hits) {
    const span = sentenceAround(t, m.index, m.index + m[0].length);
    cuts.push(span ? { a: span[0], b: span[1], rep: '', whole: true } : { a: m.index, b: m.index + m[0].length, rep: `\\labstale[${slug}]{--}`, whole: false });
  }
  cuts.sort((x, y) => x.a - y.a || y.b - x.b);
  const merged = [];
  for (const c of cuts) {
    const last = merged[merged.length - 1];
    if (last && c.a < last.b) {
      if (last.whole) {
        last.b = Math.max(last.b, c.b);
        continue;
      }
      if (c.whole) {
        merged[merged.length - 1] = { ...c, a: last.a, b: Math.max(last.b, c.b) };
        continue;
      }
    }
    merged.push({ ...c });
  }
  let out = '';
  let at = 0;
  for (const c of merged) {
    out += t.slice(at, c.a) + c.rep;
    at = c.b;
  }
  out = (out + t.slice(at)).replace(/[ \t]+(?=\n|$)/g, '');
  return { text: out, sentences: merged.filter((c) => c.whole).length };
}

/**
 * What deleting `del` does to a result; changes nothing. read(rel) -> text of a file of the result.
 * Returns {items, files, pick, removeFiles, writes, gone: {items, values, citations, steps, sentences}}.
 *   A methods sentence goes when only deleted pieces named its step. A reference goes when nothing left cites it; one
 *   deleted by name also leaves the captions and sentences that cite it. A deleted value takes the sentence of the
 *   result's own text that prints it.
 */
function stripPlan(man, del, read, compose) {
  const D = cleanDeleted(del) || { items: [], values: [], citations: [] };
  const goneIds = new Set(D.items);
  const goneVals = new Set(D.values);
  const goneCites = new Set(D.citations);
  const before = man.items || [];
  const removed = before.filter((it) => it.id && isNamed(goneIds, it) && it.kind !== 'values' && it.kind !== 'citation');
  const kept = before.filter((it) => !removed.includes(it));
  const files = man.files || [];
  const removeFiles = new Set();
  const writes = {};
  const textOf = (rel) => (rel in writes ? writes[rel] : read(rel));

  const inUse = new Set();
  for (const it of kept) for (const f of [it.file, it.preview, it.shown_file]) if (f) inUse.add(f);
  const dropFile = (f) => {
    if (f && !inUse.has(f) && safeRel(f)) removeFiles.add(f);
  };
  let methodsJson = null;
  try {
    methodsJson = JSON.parse(read('methods.json') || 'null');
  } catch {
    methodsJson = null;
  }
  for (const it of removed) {
    [it.file, it.preview, it.shown_file].forEach(dropFile);
    if (it.file) files.filter((f) => stem(f) === stem(it.file)).forEach(dropFile);
    if (isMethods(it)) {
      (it.steps || []).forEach((s) => dropFile(s.file));
      if (it.file) dropFile(it.file.replace(/\.tex$/i, '-auswahl.tex'));
      if (methodsJson && methodsJson.id === it.id) dropFile('methods.json');
    }
  }

  // a reference deleted by name also leaves what is left of the result
  if (goneCites.size) {
    for (const rel of files) {
      if (!/\.tex$/i.test(rel) || removeFiles.has(rel) || rel === 'values.tex') continue;
      const t = read(rel);
      const t2 = dropCites(t, goneCites);
      if (t2 !== t) writes[rel] = t2;
    }
  }

  // a deleted value takes the sentence that prints it, in every text of the result that stays
  let sentencesGone = 0;
  const valueKeys = new Set((man.items || []).filter((it) => it.kind === 'values').flatMap((it) => it.values || []).map((v) => v.key).filter((k) => goneVals.has(k)));
  if (valueKeys.size) {
    for (const rel of files) {
      if (!/\.tex$/i.test(rel) || removeFiles.has(rel) || rel === 'values.tex') continue;
      const r = dropValues(textOf(rel), man.slug, valueKeys);
      if (r.text === textOf(rel)) continue;
      writes[rel] = r.text;
      if (!rel.startsWith('methods/') && !/-auswahl\.tex$/i.test(rel)) sentencesGone += r.sentences;
    }
  }

  // methods sentences that only deleted pieces needed
  const stepsOf = (it) => [...(((it.needs || {}).steps) || []), ...(it.parts || []).flatMap((p) => p.steps || [])];
  const valuesAll = before.filter((it) => it.kind === 'values').flatMap((it) => it.values || []);
  const stepPieces = kept.filter((it) => STEP_KINDS.includes(it.kind) && !isMethods(it));
  const removedNames = new Set([
    ...removed.filter((it) => STEP_KINDS.includes(it.kind) && !isMethods(it)).flatMap(stepsOf),
    ...valuesAll.filter((v) => goneVals.has(v.key)).flatMap((v) => v.needs || []),
  ]);
  const keptNames = new Set([...stepPieces.flatMap(stepsOf), ...valuesAll.filter((v) => !goneVals.has(v.key)).flatMap((v) => v.needs || [])]);
  const undeclared = stepPieces.some((it) => !it.needs && !it.parts);    // counts as needing every step
  const dropNames = new Set(undeclared ? [] : [...removedNames].filter((s) => !keptNames.has(s)));

  const choice = man.pick && man.pick.methods && typeof man.pick.methods === 'object' ? man.pick.methods : null;
  const edits = {};
  for (const [k, v] of Object.entries((choice && choice.edits) || {})) {
    edits[k] = v && typeof v.text === 'string' ? { ...v, text: dropValues(dropCites(v.text, goneCites), man.slug, valueKeys).text } : v;
  }
  const lostSteps = [];
  let items = kept.map((it) => {
    if (!isMethods(it) || !Array.isArray(it.steps)) return it;
    const steps = it.steps.filter((s) => !dropNames.has(s.of || s.id));
    const changed = steps.length !== it.steps.length;
    const next = { ...it, steps };
    if (changed) {
      for (const s of it.steps) {
        if (steps.includes(s)) continue;
        lostSteps.push(s.id);
        if (safeRel(s.file)) removeFiles.add(s.file);
      }
      const have = new Set(steps.map((s) => s.id));
      for (const k of ['inactive_steps', 'edited_steps', 'edited_changed']) if (Array.isArray(it[k])) next[k] = it[k].filter((s) => have.has(s));
      if (methodsJson && methodsJson.id === it.id) writes['methods.json'] = JSON.stringify({ ...methodsJson, steps: (methodsJson.steps || []).filter((s) => have.has(s.id)) }, null, 1);
    }
    if (changed || steps.some((s) => s.file in writes)) {
      if (it.file && safeRel(it.file) && it.steps.length) writes[it.file] = compose(steps, textOf, steps.filter((s) => !s.brief).map((s) => s.id));
      if (it.shown_file && safeRel(it.shown_file)) {
        const have = new Set(steps.map((s) => s.id));
        const shown = (it.shown_steps || []).filter((s) => have.has(s));
        writes[it.shown_file] = compose(steps, textOf, shown, Object.fromEntries(Object.entries(edits).filter(([k]) => shown.includes(k))));
        next.shown_steps = shown;
      }
    }
    return next;
  });

  // captions of what stays
  if (goneCites.size || valueKeys.size) {
    const cleanCaption = (c) => dropValues(dropCites(c, goneCites), man.slug, valueKeys).text;
    items = items.map((it) => {
      if (it.kind === 'citation' || it.kind === 'values') return it;
      const next = { ...it };
      if (it.caption) next.caption = cleanCaption(it.caption);
      if (it.caption_full) next.caption_full = cleanCaption(it.caption_full);
      if (Array.isArray(it.cites)) next.cites = it.cites.filter((k) => !goneCites.has(k));
      return next;
    });
  }

  const liveTex = [...new Set([...files, ...Object.keys(writes)])].filter((f) => /\.tex$/i.test(f) && !removeFiles.has(f) && f !== 'values.tex');
  const usedCites = new Set();
  for (const it of items) {
    (it.cites || []).forEach((k) => usedCites.add(k));
    citesIn(it.caption).forEach((k) => usedCites.add(k));
  }
  for (const rel of liveTex) citesIn(textOf(rel)).forEach((k) => usedCites.add(k));

  // references only the deleted part cited
  const candidates = new Set(goneCites);
  for (const it of removed) {
    (it.cites || []).forEach((k) => candidates.add(k));
    citesIn(it.caption).forEach((k) => candidates.add(k));
  }
  for (const rel of removeFiles) if (/\.tex$/i.test(rel)) citesIn(read(rel)).forEach((k) => candidates.add(k));
  const citationsGone = [...candidates].filter((k) => !usedCites.has(k) && before.some((it) => it.kind === 'citation' && it.key === k));
  const bibGone = new Set([...candidates].filter((k) => !usedCites.has(k)));
  if (bibGone.size && files.includes('refs.bib')) {
    const kept2 = read('refs.bib').split(/\n(?=@)/).filter((entry) => {
      const m = /^\s*@\w+\s*\{\s*([^,\s]+)\s*,/.exec(entry);
      return !m || !bibGone.has(m[1]);
    });
    const next = kept2.join('\n');
    if (next.trim()) writes['refs.bib'] = next.endsWith('\n') ? next : `${next}\n`;
    else {
      removeFiles.add('refs.bib');
      delete writes['refs.bib'];
    }
  }
  items = items.filter((it) => !(it.kind === 'citation' && citationsGone.includes(it.key)));

  const valuesGone = [...valueKeys];
  if (valuesGone.length) {
    const out = new Set(valuesGone);
    items = items.map((it) => (it.kind === 'values' ? { ...it, values: (it.values || []).filter((v) => !out.has(v.key)) } : it));
    const valueItem = items.find((it) => it.kind === 'values');
    if (valueItem && !(valueItem.values || []).length) {
      items = items.filter((it) => it !== valueItem);
      removeFiles.add('values.tex');
    } else if (files.includes('values.tex')) {
      writes['values.tex'] = read('values.tex').split('\n').filter((line) => {
        const m = /^\\labset\{[^}]*\}\{([^}]*)\}/.exec(line);
        return !m || !(out.has(m[1]) || out.has(m[1].replace(/-eqn?$/, '')));     // a value's equation goes with it
      }).join('\n');
    }
  }
  for (const rel of removeFiles) delete writes[rel];

  let pick = man.pick;
  if (pick && typeof pick === 'object') {
    pick = { ...pick };
    if (Array.isArray(pick.items)) pick.items = pick.items.filter((s) => kept.some((it) => it.id === s));
    if (Array.isArray(pick.values)) pick.values = pick.values.filter((s) => !valuesGone.includes(s));
    if (choice) {
      const lost = new Set(lostSteps);
      const m = { ...choice };
      if (Array.isArray(m.steps)) m.steps = m.steps.filter((s) => !lost.has(s));
      if (m.edits) {
        const e = Object.fromEntries(Object.entries(edits).filter(([k]) => !lost.has(k)));
        if (Object.keys(e).length) m.edits = e;
        else delete m.edits;
      }
      pick.methods = m;
    }
  }
  const nextFiles = [...new Set([...files.filter((f) => !removeFiles.has(f)), ...Object.keys(writes)])].sort();
  return {
    items, files: nextFiles, pick, removeFiles: [...removeFiles], writes,
    gone: { items: removed.map(pieceKey), values: valuesGone, citations: [...bibGone], steps: lostSteps, sentences: sentencesGone },
  };
}

function readerFor(dir) {
  return (rel) => {
    if (!safeRel(rel)) return '';
    try {
      return fs.readFileSync(path.join(dir, rel), 'utf8');
    } catch {
      return '';
    }
  };
}

/** Apply `del` to the folder `dir` and to the manifest object `man` (not written here). */
async function applyDeleted(dir, man, del, compose) {
  const D = cleanDeleted(del);
  if (!D) return null;
  const p = stripPlan(man, D, readerFor(dir), compose);
  for (const [rel, text] of Object.entries(p.writes)) {
    if (!safeRel(rel)) continue;
    await fsp.mkdir(path.dirname(path.join(dir, rel)), { recursive: true });
    await fsp.writeFile(path.join(dir, rel), text);
  }
  const parents = new Set();
  for (const rel of p.removeFiles) {
    await fsp.rm(path.join(dir, rel), { force: true });
    if (rel.includes('/')) parents.add(path.dirname(path.join(dir, rel)));
  }
  for (const d of parents) await fsp.rmdir(d).catch(() => {});    // only when empty
  man.items = p.items;
  man.files = p.files;
  if (man.pick) man.pick = p.pick;
  man.deleted = D;
  return p;
}

module.exports = { pieceKey, isNamed, cleanDeleted, mergeDeleted, stripPlan, applyDeleted, readerFor, dropCites, dropValues, citesIn, isMethods, isPiece };
