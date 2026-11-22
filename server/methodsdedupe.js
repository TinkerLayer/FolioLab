'use strict';
// Repeated methods text in a report. When several results in a document carry the same methods sentences, a later
// entry leaves out what an earlier one already says and refers back to it ("The method is the same as for Figure 2").
//
// The user's files and the stored results are never changed. The shortened texts are written next to the mirrored
// sources in the build folder (and into the portable export), so they are worked out again on every compile: a value
// that changes, a result that is removed or a figure that moves simply gives a different outcome.
//
// "The same" means the same printed content: \labval is compared by its value and \cite by the entry it points to, so
// two results with different keys but equal values match, and a sentence whose number or source differs stays.
// A sentence is kept when another part of the document refers to a label inside it, and when the back-reference would
// not be shorter than what it replaces.
const fsp = require('fs').promises;
const path = require('path');
const T = require('./combine').tex;

const DIR = 'lab/_dedupe';
const MAP_FILE = '.folio-dedupe.json';
const METHODS_RE = /method|methodik/i;
const LAB_TEXT_RE = /^lab\/([a-z0-9][a-z0-9-]{0,59})\/(text-[^/]+\.tex)$/;
const TOKEN_RE = /\\(input|include)\s*\{([^{}]+)\}|\\begin\s*\{(figure|table)(\*?)\}/g;
const WORD = { de: { figure: 'Abbildung', table: 'Tabelle' }, en: { figure: 'Figure', table: 'Table' } };

const isMethods = (it) => !!it && it.kind === 'text' && (it.methods === true || METHODS_RE.test(it.id || '') || METHODS_RE.test(it.title || ''));
const squash = (s) => String(s ?? '').replace(/\s+/g, ' ').trim();

/** Comments and \iffalse blocks as blanks: every offset stays valid for the original text. */
function blank(text) {
  const out = String(text).split('\n').map((l) => {
    const s = T.stripLineComment(l);
    return s + ' '.repeat(l.length - s.length);
  }).join('\n');
  return out.replace(/\\iffalse\b[\s\S]*?\\fi\b/g, (m) => m.replace(/[^\n]/g, ' '));
}

const labelsIn = (text) => [...blank(text).matchAll(/\\(?:label|zlabel)\s*\{([^{}]+)\}/g)].map((m) => m[1].trim());

/** Running text of steps: same paragraph with a space, otherwise a blank line (as the hub composes a selection). */
function compose(steps) {
  let out = '';
  let last = null;
  for (const st of steps) {
    if (out) out += st.par === last ? ' ' : '\n\n';
    out += st.text;
    last = st.par;
  }
  return out;
}

/** The sentence that replaces what an earlier entry already says. anchors: floats [{kind, label}] or null. */
function backReference(lang, anchors, partial) {
  const l = lang === 'en' ? 'en' : 'de';
  if (!anchors || !anchors.length) {
    if (l === 'en') return partial ? 'Unless stated otherwise, the method is as described above.' : 'The method is as described above.';
    return partial ? 'Soweit nicht anders angegeben, entspricht die Methodik der oben beschriebenen.' : 'Die Methodik entspricht der oben beschriebenen.';
  }
  const names = anchors.map((a) => `${WORD[l][a.kind]}~\\ref{${a.label}}`);
  const list = names.length < 2 ? names[0] : `${names.slice(0, -1).join(', ')} ${l === 'en' ? 'and' : 'und'} ${names[names.length - 1]}`;
  if (l === 'en') return partial ? `Unless stated otherwise, the method is the same as for ${list}.` : `The method is the same as for ${list}.`;
  return partial ? `Soweit nicht anders angegeben, entspricht die Methodik der zu ${list}.` : `Die Methodik entspricht der zu ${list}.`;
}

/** The sentences of one methods text as printed; the whole text as one block when they cannot be matched to it. */
async function stepsOf(en, get) {
  const whole = String((await get(en.target)) ?? '').trim();
  const block = [{ id: 'all', par: 0, eq: false, text: whole }];
  const steps = Array.isArray(en.item.steps) ? en.item.steps : [];
  if (!steps.length) return block;
  const name = en.target.slice(`lab/${en.slug}/`.length);
  const shown = name === en.item.shown_file;
  const pick = en.man.pick && typeof en.man.pick.methods === 'object' ? en.man.pick.methods : null;
  const edits = (shown && pick && pick.edits) || {};
  const ids = new Set(shown ? en.item.shown_steps || [] : steps.filter((s) => !s.brief).map((s) => s.id));
  const out = [];
  for (const st of steps) {
    if (!ids.has(st.id)) continue;
    const t = String(edits[st.id] ? edits[st.id].text : (await get(`lab/${en.slug}/${st.file}`)) ?? '').trim();
    if (t) out.push({ id: st.id, par: st.par, eq: !!st.eq, text: t });
  }
  return squash(out.map((s) => s.text).join(' ')) === squash(whole) ? out : block;
}

/**
 * Work out what a document repeats. read(rel) -> text or null. Returns
 * {changes: [{file, start, end, to}], extra: {rel: text}, origin: {rel: source rel}, entries, steps}.
 */
async function planDedupe(read, mainFile) {
  const none = { changes: [], extra: {}, origin: {}, entries: 0, steps: 0 };
  const cache = new Map();
  const get = async (rel) => {
    if (!cache.has(rel)) cache.set(rel, await read(rel));
    return cache.get(rel);
  };
  const manifests = new Map();
  const manifest = async (slug) => {
    if (!manifests.has(slug)) {
      let m = null;
      try {
        m = JSON.parse((await get(`lab/${slug}/bundle.json`)) || 'null');
      } catch {
        /* no readable manifest: not a result */
      }
      manifests.set(slug, m);
    }
    return manifests.get(slug);
  };
  const resolve = async (ref) => {
    const r = T.posixNorm(String(ref).trim());
    if (!r || /^(\.\.|\/|[A-Za-z]:)/.test(r) || /[#\\]/.test(r)) return null;
    for (const c of /\.tex$/i.test(r) ? [r] : [`${r}.tex`]) if ((await get(c)) != null) return c;
    return null;
  };

  // ------------------------------------------------ the document in reading order
  const events = [];
  const referenced = new Set();
  const visited = new Set([mainFile]);
  const noteRefs = (src) => {
    for (const r of src.matchAll(T.LABEL_CMD_RE)) {
      if (r[1] === 'label' || r[1] === 'zlabel') continue;
      r[3].split(',').forEach((k) => referenced.add(k.trim()));
    }
  };
  const scan = async (rel, text, from = 0) => {
    const src = blank(text);
    noteRefs(src);
    const re = new RegExp(TOKEN_RE.source, 'g');
    re.lastIndex = from;
    let m;
    while ((m = re.exec(src))) {
      if (m[3]) {
        const tag = `\\end{${m[3]}${m[4]}}`;
        const e = src.indexOf(tag, m.index);
        if (e < 0) break;
        const body = src.slice(m.index, e);
        const label = /\\label\s*\{([^{}]+)\}/.exec(body);
        const slugs = [...new Set([...body.matchAll(/lab\/([a-z0-9][a-z0-9-]{0,59})\//g)].map((x) => x[1]))];
        for (const s of slugs) await manifest(s);
        events.push({ type: 'float', kind: m[3], label: label ? label[1].trim() : null, slugs });
        re.lastIndex = e + tag.length;
        continue;
      }
      const target = await resolve(m[2]);
      if (!target) continue;
      const hit = LAB_TEXT_RE.exec(target);
      if (hit && m[1] === 'input') {
        const man = await manifest(hit[1]);
        const item = man && (man.items || []).find((i) => isMethods(i) && (i.file === hit[2] || i.shown_file === hit[2]));
        if (item) {
          noteRefs(blank(await get(target)));
          events.push({ type: 'methods', file: rel, start: m.index, end: m.index + m[0].length, target, slug: hit[1], man, item });
          continue;
        }
      }
      if (!visited.has(target) && !/^lab\/labdata\.tex$/i.test(target)) {
        visited.add(target);
        await scan(target, await get(target));
      }
    }
  };
  const mainText = await get(mainFile);
  if (mainText == null) return none;
  const begin = /\\begin\s*\{document\}/.exec(blank(mainText));
  if (!begin) return none;
  await scan(mainFile, mainText, begin.index + begin[0].length);
  const entries = events.filter((e) => e.type === 'methods');
  if (entries.length < 2) return none;

  // ------------------------------------------------ what each sentence says
  const bib = new Map();
  for (const e of T.parseBib((await get('lab/references.bib')) || '', 'lab/references.bib')) {
    if (e.kind === 'entry') bib.set(e.key, `${e.type}${squash(e.raw.slice(e.raw.indexOf(',')))}`);
  }
  const values = new Map();
  const valuesOf = async (ns) => {
    if (!values.has(ns)) {
      const map = new Map();
      if (/^[a-z0-9][a-z0-9-]{0,59}$/.test(ns)) {
        for (const line of String((await get(`lab/${ns}/values.tex`)) || '').split('\n')) {
          const v = /^\\labset\{[^}]*\}\{([^}]*)\}\{(.*)\}%/.exec(line) || /^\\labset\{[^}]*\}\{([^}]*)\}\{(.*)\}\s*$/.exec(line);
          if (v) map.set(v[1], v[2]);
        }
      }
      values.set(ns, map);
    }
    return values.get(ns);
  };
  const canon = async (text) => {
    let s = blank(text);
    for (const m of s.matchAll(/\\labval\s*\{([^{}]*)\}/g)) await valuesOf(m[1].trim());
    s = s.replace(/\\labval\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, (all, ns, key) => {
      const v = (values.get(ns.trim()) || new Map()).get(key.trim());
      return v === undefined ? all : `{${v}}`;
    });
    s = s.replace(T.CITE_CMD_RE, (all, cmd, star, opts, arg) => (arg.includes('\\') ? all
      : `\\${cmd}${star}${opts}{${arg.split(',').map((k) => bib.get(k.trim()) || k.trim()).join('|')}}`));
    return squash(s.replace(/\\(?:label|zlabel)\s*\{[^{}]*\}/g, ''));
  };
  for (const en of entries) {
    en.steps = await stepsOf(en, get);
    for (const st of en.steps) {
      st.key = await canon(st.text);
      st.labels = labelsIn(st.text);
    }
  }

  // ------------------------------------------------ the float an entry belongs to
  const rootOf = (s) => {
    const m = manifests.get(s);
    return (m && m.fork && m.fork.of) || s;
  };
  const anchorOf = (en) => {
    const at = events.indexOf(en);
    const fam = rootOf(en.slug);
    const mine = (e) => e.type === 'float' && e.label && e.slugs.some((s) => rootOf(s) === fam);
    for (let j = at - 1; j >= 0; j--) if (mine(events[j])) return events[j];
    for (let j = at + 1; j < events.length; j++) if (mine(events[j])) return events[j];
    return null;
  };

  // ------------------------------------------------ later entries refer back
  const seen = new Map();
  const plan = { changes: [], extra: {}, origin: {}, entries: 0, steps: 0 };
  for (const en of entries) {
    let dropped = [];
    let kept = [];
    const sources = new Set();
    for (const st of en.steps) {
      const first = st.key ? seen.get(st.key) : null;
      if (first && !st.labels.some((l) => referenced.has(l) && !first.labels.has(l))) {
        dropped.push(st);
        sources.add(first.entry);
      } else kept.push(st);
    }
    if (dropped.length) {
      const own = anchorOf(en);
      const found = entries.filter((e) => sources.has(e)).map(anchorOf);
      const anchors = found.some((a) => !a || a === own) ? null : [...new Map(found.map((a) => [a.label, a])).values()];
      const sentence = backReference(en.man.lang, anchors, kept.length > 0);
      const saved = dropped.reduce((n, st) => n + st.text.length, 0);
      if (saved > sentence.replace(/\\ref\{[^}]*\}/g, '1').length) {
        const rel = `${DIR}/m${plan.entries + 1}.tex`;
        const sep = kept.length && kept[0].eq ? '\n\n' : ' ';
        plan.extra[rel] = `% Folio Lab: ${en.target} without what an earlier entry already says.\n${sentence}${kept.length ? sep + compose(kept) : ''}\n`;
        plan.origin[rel] = en.target;
        plan.changes.push({ file: en.file, start: en.start, end: en.end, to: `\\input{${rel.replace(/\.tex$/, '')}}` });
        plan.entries++;
        plan.steps += dropped.length;
      } else {
        kept = en.steps;
        dropped = [];
      }
    }
    for (const st of kept) if (st.key && !seen.has(st.key)) seen.set(st.key, { entry: en, labels: new Set(st.labels) });
  }
  return plan;
}

function applyChanges(text, list, shift = 0) {
  let out = text;
  for (const c of [...list].sort((a, b) => b.start - a.start)) out = out.slice(0, c.start - shift) + c.to + out.slice(c.end - shift);
  return out;
}

const byFile = (changes) => {
  const m = new Map();
  for (const c of changes) {
    if (!m.has(c.file)) m.set(c.file, []);
    m.get(c.file).push(c);
  }
  return m;
};

/** Compile step, after the sources were mirrored: returns {entries, steps, origin} or null when nothing repeats. */
async function applyToBuild(build, mainFile, enabled = true) {
  await fsp.rm(path.join(build, ...DIR.split('/')), { recursive: true, force: true });
  await fsp.rm(path.join(build, MAP_FILE), { force: true });
  if (!enabled) return null;
  const abs = (rel) => path.join(build, ...rel.split('/'));
  const plan = await planDedupe((rel) => fsp.readFile(abs(rel), 'utf8').catch(() => null), mainFile.replace(/\\/g, '/'));
  if (!plan.changes.length) return null;
  await fsp.mkdir(abs(DIR), { recursive: true });
  for (const [rel, text] of Object.entries(plan.extra)) await fsp.writeFile(abs(rel), text);
  // a new modification time: the next compile mirrors the user's file again
  for (const [file, list] of byFile(plan.changes)) await fsp.writeFile(abs(file), applyChanges(await fsp.readFile(abs(file), 'utf8'), list));
  await fsp.writeFile(path.join(build, MAP_FILE), JSON.stringify(plan.origin));
  return { entries: plan.entries, steps: plan.steps, origin: plan.origin };
}

/** Portable export: the same shortened texts, so the exported document reads like the compiled PDF. */
async function applyToPart(part, dir, enabled = true) {
  if (!enabled || !part.mainFile) return null;
  const abs = (rel) => path.join(dir, ...rel.split('/'));
  const read = (rel) => fsp.readFile(abs(rel), 'utf8').catch(() => null);
  const plan = await planDedupe(read, part.mainFile);
  if (!plan.changes.length) return null;
  const mainText = await read(part.mainFile);
  const shift = mainText == null ? -1 : mainText.indexOf(part.body, (part.preambleText || '').length);
  if (shift < 0) return null;
  for (const [file, list] of byFile(plan.changes)) {
    if (file === part.mainFile) part.body = applyChanges(part.body, list, shift);
    else part.tex.set(file, applyChanges(part.tex.get(file) || '', list));
  }
  for (const [rel, text] of Object.entries(plan.extra)) {
    part.tex.set(rel, text);
    part.files.push({ rel, abs: null, size: Buffer.byteLength(text) });
  }
  return { entries: plan.entries, steps: plan.steps };
}

/** The source of a shortened text for log messages and PDF clicks (file as reported, relative or absolute). */
function originOf(file, origin) {
  const m = /(?:^|[\\/])lab[\\/]_dedupe[\\/](m\d+\.tex)$/.exec(String(file || ''));
  return m && origin ? origin[`${DIR}/${m[1]}`] || null : null;
}

async function readOrigin(build) {
  try {
    return JSON.parse(await fsp.readFile(path.join(build, MAP_FILE), 'utf8'));
  } catch {
    return null;
  }
}

module.exports = { planDedupe, applyToBuild, applyToPart, applyChanges, backReference, originOf, readOrigin, DIR };
