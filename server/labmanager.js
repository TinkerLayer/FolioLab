'use strict';
// Import manager: everything imported into a report, and deleting any of it for good.
//
//   overview(id)            every result with its pieces, variants, values, references and size; kept copies
//   plan(id, {targets})     what a deletion takes along; changes nothing (the editor uses it to change the .tex files)
//   execute(id, {targets})  deletes from lab/: whole folders, or single pieces in the folder, its history and variants
//   undo(id, token)         brings back the last deletion from one snapshot outside lab/ (<project>/lab-bin/del-<time>)
//
// A target is {slug} for a whole result (with its variants) or {slug, item | value | citation} for one piece. A result
// left with nothing to show goes as a whole. Issued results are deleted too, on the user's explicit request: unlike
// lab.remove() no copy stays in lab/_removed/.
const fs = require('fs');
const fsp = fs.promises;
const path = require('path');
const { HttpError, exists, writeJsonAtomic, movePath, rmRetry } = require('./util');
const P = require('./projects');
const lab = require('./lab');
const S = require('./labstrip');

const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,59}$/;
const KEPT_RE = /^[a-z0-9][a-z0-9-]{0,59}-\d{4}-\d{2}-\d{2}T[\dZ-]+$/;
const UNDO_RE = /^del-[0-9TZ-]+$/;
const MAX_TARGETS = 500;

async function sizeOf(p) {
  let st;
  try {
    st = await fsp.stat(p);
  } catch {
    return 0;
  }
  if (!st.isDirectory()) return st.size;
  let n = 0;
  for (const e of await fsp.readdir(p).catch(() => [])) n += await sizeOf(path.join(p, e));
  return n;
}

const bibKeys = (t) => [...String(t).matchAll(/^\s*@\w+\s*\{\s*([^,\s]+)\s*,/gm)].map((m) => m[1]);
const valuesOf = (man) => (man.items || []).filter((i) => i.kind === 'values').flatMap((i) => i.values || []);

async function rowOf(id, m) {
  const dir = path.join(lab.labDir(id), m.slug);
  const items = m.items || [];
  return {
    slug: m.slug, title: m.title, module: m.module, module_name: m.module_name || m.module, lang: m.lang, updated: m.updated,
    link: !!m.link, issued: await lab.wasIssued(dir), bytes: await sizeOf(dir), revisions: m.history_count || 0,
    fork: m.fork ? { of: m.fork.of, item: m.fork.item, mode: m.fork.mode } : null,
    notes: lab.cleanBundleWarnings(m.bundle_warnings),   // what the module reported at the last import or refresh (old results: none)
    pieces: items.filter((it) => it.id && ['figure', 'table', 'text', 'data'].includes(it.kind)).map((it) => ({
      id: it.id, kind: it.kind, title: it.caption || it.title || it.description || it.id, file: it.file || null,
      shown_file: it.shown_file || null, preview: it.preview || null, label: it.label || null, hidden: !!it.hidden, methods: S.isMethods(it),
    })),
    values: valuesOf(m).map((v) => ({ key: v.key, label: v.label || v.key, text: v.text ?? v.latex ?? '' })),
    citations: items.filter((i) => i.kind === 'citation').map((c) => ({ key: c.key, title: c.title || c.key })),
  };
}

/** Everything imported into the report. */
async function overview(id) {
  const meta = await P.readMeta(id);
  const results = [];
  for (const m of await lab.list(id)) results.push(await rowOf(id, m));
  const kept = [];
  const keptDir = path.join(lab.labDir(id), lab.REMOVED);
  for (const e of await fsp.readdir(keptDir, { withFileTypes: true }).catch(() => [])) {
    if (!e.isDirectory() || !KEPT_RE.test(e.name)) continue;
    let man = {};
    try {
      man = JSON.parse(await fsp.readFile(path.join(keptDir, e.name, 'bundle.json'), 'utf8'));
    } catch {
      /* a kept folder without a readable manifest is still listed */
    }
    kept.push({ name: e.name, title: man.title || e.name, at: (man.removed && man.removed.at) || null, bytes: await sizeOf(path.join(keptDir, e.name)) });
  }
  kept.sort((a, b) => String(b.at || '').localeCompare(String(a.at || '')));
  return { dedupe: meta.methodsDedupe !== false, results, kept, bytes: results.reduce((n, r) => n + r.bytes, 0) };
}

function targetsOf(body) {
  const t = body && body.targets;
  if (!Array.isArray(t) || !t.length || t.length > MAX_TARGETS) throw new HttpError(400, 'Choose what to delete');
  const opt = (v) => (v === undefined || v === null || v === '' ? null : String(v));
  return t.map((x) => ({ slug: String((x && x.slug) || ''), item: opt(x && x.item), kind: opt(x && x.kind), value: opt(x && x.value), citation: opt(x && x.citation) }));
}

/** True when deleting `d` leaves the result with nothing to show (methods text alone does not count). */
function emptyAfter(man, d) {
  const goneI = new Set(d.items);
  const goneV = new Set(d.values);
  const isGone = (it) => S.isNamed(goneI, it);
  const items = man.items || [];
  const shownPiece = (it) => S.isPiece(it) && !it.hidden;
  const picked = man.pick && Array.isArray(man.pick.items) ? new Set(man.pick.values || []) : null;
  const shownValue = (v) => !picked || picked.has(v.key);
  const values = valuesOf(man);
  if (!items.some(shownPiece) && !values.some(shownValue)) {
    return items.filter((it) => S.isMethods(it) && !it.hidden).every(isGone);     // a methods-only result
  }
  if (items.some((it) => shownPiece(it) && !isGone(it))) return false;
  return !values.some((v) => shownValue(v) && !goneV.has(v.key));
}

/** Targets -> whole results and pieces per result. */
async function resolve(id, targets) {
  await P.readMeta(id);
  const all = await lab.list(id);
  const bySlug = new Map(all.map((m) => [m.slug, m]));
  const forks = (s) => all.filter((b) => b.fork && b.fork.of === s);
  const whole = new Set();
  const partial = new Map();
  const part = (s) => {
    if (!partial.has(s)) partial.set(s, { items: [], values: [], citations: [] });
    return partial.get(s);
  };
  for (const t of targets) {
    const m = bySlug.get(t.slug);
    if (!m) throw new HttpError(404, `Result "${t.slug}" not found`);
    if (t.item === null && t.value === null && t.citation === null) {
      whole.add(m.slug);
      if (!m.fork) forks(m.slug).forEach((f) => whole.add(f.slug));
      continue;
    }
    if (m.fork && t.item === m.fork.item && (!t.kind || t.kind === m.fork.kind)) {     // the one piece a variant shows is the variant
      whole.add(m.slug);
      continue;
    }
    const base = m.fork && bySlug.has(m.fork.of) ? m.fork.of : m.slug;
    const man = bySlug.get(base);
    const d = part(base);
    if (t.item !== null) {
      if (!(man.items || []).some((i) => i.id === t.item && (!t.kind || i.kind === t.kind))) throw new HttpError(404, `No piece "${t.item}" in ${base}`);
      d.items.push(t.kind ? `${t.kind}:${t.item}` : t.item);
      forks(base).filter((f) => f.fork.item === t.item && (!t.kind || f.fork.kind === t.kind)).forEach((f) => whole.add(f.slug));
    }
    if (t.value !== null) {
      if (!valuesOf(man).some((v) => v.key === t.value)) throw new HttpError(404, `No value "${t.value}" in ${base}`);
      d.values.push(t.value);
    }
    if (t.citation !== null) {
      if (!(man.items || []).some((i) => i.kind === 'citation' && i.key === t.citation)) throw new HttpError(404, `No reference "${t.citation}" in ${base}`);
      d.citations.push(t.citation);
    }
  }
  const promoted = new Set();
  for (const [slug, d] of partial) {
    if (whole.has(slug) || (!d.items.length && !d.values.length)) continue;
    if (forks(slug).some((f) => !whole.has(f.slug))) continue;
    if (emptyAfter(bySlug.get(slug), d)) {
      whole.add(slug);
      promoted.add(slug);
    }
  }
  for (const s of whole) partial.delete(s);
  return { all, bySlug, forks, whole, partial, promoted };
}

async function buildPlan(id, r) {
  const groups = [];
  // older variants can carry their original's label: references to it go only if no float with that label is left
  const heldElsewhere = (labels, own) => {
    const held = new Set(r.all.filter((b) => !r.whole.has(b.slug) && b.slug !== own).flatMap((b) => (b.items || []).map((i) => i.label).filter(Boolean)));
    return labels.filter((l) => held.has(l));
  };
  for (const slug of r.whole) {
    const man = r.bySlug.get(slug);
    const dir = path.join(lab.labDir(id), slug);
    const info = await lab.usesInfo(id, slug, { ignore: r.whole });
    info.shared_labels = heldElsewhere(info.labels, slug);
    groups.push({
      slug, title: man.title, whole: true, promoted: r.promoted.has(slug), fork: man.fork ? { of: man.fork.of } : null,
      issued: await lab.wasIssued(dir), bytes: await sizeOf(dir), revisions: man.history_count || 0, info,
      gone: { items: (man.items || []).filter((i) => i.id && S.isPiece(i) && !i.hidden).map((i) => i.id), values: [], citations: info.keys, steps: [], sentences: 0 },
    });
  }
  for (const [slug, d] of r.partial) {
    const man = r.bySlug.get(slug);
    const dir = path.join(lab.labDir(id), slug);
    const family = r.forks(slug).filter((f) => !r.whole.has(f.slug));
    const full = await lab.usesInfo(id, slug, { ignore: new Set([...r.whole, ...family.map((f) => f.slug)]) });
    const read = S.readerFor(dir);
    const p = S.stripPlan(man, d, read, lab.composeMethods);
    const labels = new Set();
    for (const it of man.items || []) {
      if (!it.id || !p.gone.items.includes(S.pieceKey(it))) continue;
      if (it.label) labels.add(it.label);
      if (it.kind === 'data') labels.add(`fig:${slug}-${it.id}-plot`);
    }
    for (const rel of p.removeFiles) {
      if (!/\.tex$/i.test(rel)) continue;
      for (const m of read(rel).matchAll(/\\label\{([^}]+)\}/g)) labels.add(m[1].trim());
    }
    const familyLeft = new Set();
    const followers = [];
    for (const f of family) {
      const fdir = path.join(lab.labDir(id), f.slug);
      const fread = S.readerFor(fdir);
      const fp = S.stripPlan(f, d, fread, lab.composeMethods);
      const goneKeys = new Set(fp.gone.citations);
      for (const k of bibKeys(fread('refs.bib'))) if (!goneKeys.has(k)) familyLeft.add(k);
      if (fp.gone.values.length) {
        const fvals = Object.fromEntries(valuesOf(f).filter((v) => fp.gone.values.includes(v.key)).map((v) => [v.key, v.latex ?? v.text ?? '']));
        followers.push({
          slug: f.slug, title: f.title, whole: false, follower: true, gone: { items: [], values: fp.gone.values, citations: [], steps: [], sentences: 0 }, bytes: 0,
          info: { slug: f.slug, title: f.title, lang: f.lang || 'de', labels: [], keys: [], shared_keys: [], values: fvals, numbers: {}, section: null, variants: [], only: { paths: [], values: fp.gone.values } },
        });
      }
    }
    const keys = p.gone.citations.filter((k) => full.keys.includes(k) && !familyLeft.has(k));
    let bytes = 0;
    for (const rel of p.removeFiles) bytes += await sizeOf(path.join(dir, rel));
    groups.push({
      slug, title: man.title, whole: false, issued: await lab.wasIssued(dir), bytes, revisions: man.history_count || 0,
      gone: { ...p.gone, files: p.removeFiles },
      info: {
        slug, title: man.title, lang: man.lang || 'de', labels: [...labels], shared_labels: heldElsewhere([...labels], slug), keys, shared_keys: full.shared_keys,
        values: Object.fromEntries(p.gone.values.map((k) => [k, full.values[k] ?? null])), numbers: full.numbers, section: null, variants: [],
        only: { paths: p.removeFiles.map((rel) => `lab/${slug}/${rel.replace(/\.[^./]+$/, '')}`), values: p.gone.values },
      },
    }, ...followers);
  }
  return { groups, bytes: groups.reduce((n, g) => n + (g.bytes || 0), 0) };
}

async function plan(id, body) {
  return buildPlan(id, await resolve(id, targetsOf(body)));
}

async function stripFolder(id, slug, d) {
  const dir = path.join(lab.labDir(id), slug);
  const man = await lab.readManifest(id, slug);
  await S.applyDeleted(dir, man, S.mergeDeleted(man.deleted, d), lab.composeMethods);
  man.updated = new Date().toISOString();
  await writeJsonAtomic(path.join(dir, 'bundle.json'), man, 2, path.join(P.projectDir(id), '.staging'));
  for (const n of await lab.revisionNumbers(dir)) {
    const hd = path.join(dir, 'history', String(n));
    let old;
    try {
      old = JSON.parse(await fsp.readFile(path.join(hd, 'bundle.json'), 'utf8'));
    } catch {
      continue;
    }
    await S.applyDeleted(hd, old, S.mergeDeleted(old.deleted, d), lab.composeMethods);
    await writeJsonAtomic(path.join(hd, 'bundle.json'), old, 2, path.join(P.projectDir(id), '.staging'));
  }
}

/** Delete from the lab folder. Keeps one snapshot for Undo, outside lab/; the snapshot of the deletion before goes. */
async function execute(id, body) {
  const r = await resolve(id, targetsOf(body));
  const p = await buildPlan(id, r);
  const affected = new Set([...r.whole, ...r.partial.keys()]);
  for (const slug of r.partial.keys()) r.forks(slug).forEach((f) => affected.add(f.slug));
  const originals = new Set(r.partial.keys());
  for (const slug of r.whole) {
    const m = r.bySlug.get(slug);
    if (m.fork && r.bySlug.has(m.fork.of)) {
      affected.add(m.fork.of);
      if (!r.whole.has(m.fork.of)) originals.add(m.fork.of);
    }
  }
  const bin = lab.binDir(id);
  for (const e of await fsp.readdir(bin, { withFileTypes: true }).catch(() => [])) {
    if (e.isDirectory() && UNDO_RE.test(e.name)) await fsp.rm(path.join(bin, e.name), { recursive: true, force: true });
  }
  const token = `del-${new Date().toISOString().replace(/[:.]/g, '-')}`;
  const entry = path.join(bin, token);
  await fsp.mkdir(path.join(entry, 'results'), { recursive: true });
  for (const slug of affected) await fsp.cp(path.join(lab.labDir(id), slug), path.join(entry, 'results', slug), { recursive: true });
  const sections = [];
  for (const slug of r.whole) {
    const rel = lab.sectionRel(slug);
    const abs = path.join(P.filesDir(id), rel);
    if (!(await exists(abs))) continue;
    await fsp.mkdir(path.join(entry, 'sections'), { recursive: true });
    await fsp.copyFile(abs, path.join(entry, 'sections', `${slug}.tex`));
    sections.push({ slug, rel });
  }
  await fsp.writeFile(path.join(entry, 'removed.json'), JSON.stringify({ at: new Date().toISOString(), results: [...affected], whole: [...r.whole], sections }, null, 2));

  for (const [slug, d] of r.partial) {
    await stripFolder(id, slug, d);
    for (const f of r.forks(slug)) if (!r.whole.has(f.slug)) await stripFolder(id, f.slug, d);
  }
  for (const slug of r.whole) await fsp.rm(path.join(lab.labDir(id), slug), { recursive: true, force: true });
  for (const s of sections) await fsp.rm(path.join(P.filesDir(id), s.rel), { force: true });
  await lab.rebuildReferences(id);
  for (const slug of originals) await lab.followVariants(id, slug);
  await lab.purgeBin(id).catch(() => {});
  await P.touch(id);
  return {
    ok: true, undo: token, whole: [...r.whole], changed: [...r.partial.keys()], sections: sections.map((s) => s.rel), bytes: p.bytes,
    files: p.groups.filter((g) => !g.whole && g.gone.files).flatMap((g) => g.gone.files.map((f) => `lab/${g.slug}/${f}`)),
  };
}

/** Undo of execute(): the affected folders and results sections as they were. */
async function undo(id, token) {
  await P.readMeta(id);
  if (!UNDO_RE.test(String(token || ''))) throw new HttpError(400, 'Nothing to restore');
  const entry = path.join(lab.binDir(id), token);
  let meta;
  try {
    meta = JSON.parse(await fsp.readFile(path.join(entry, 'removed.json'), 'utf8'));
  } catch {
    throw new HttpError(404, 'This deletion can no longer be undone');
  }
  for (const slug of meta.results || []) {
    if (!SLUG_RE.test(slug)) continue;
    const dir = path.join(lab.labDir(id), slug);
    // the folder that is there now is newer than the snapshot: it is set aside in the bin, not deleted
    if (await exists(dir)) {
      const kept = path.join(lab.binDir(id), `replaced-${slug}-${new Date().toISOString().replace(/[:.]/g, '-')}`);
      await movePath(dir, kept);
      await fsp.utimes(kept, new Date(), new Date()).catch(() => {}); // the bin's 14 days count from now
    }
    await movePath(path.join(entry, 'results', slug), dir);
  }
  for (const s of meta.sections || []) {
    if (!SLUG_RE.test(s.slug) || s.rel !== lab.sectionRel(s.slug)) continue;
    const abs = path.join(P.filesDir(id), s.rel);
    await fsp.mkdir(path.dirname(abs), { recursive: true });
    await fsp.rename(path.join(entry, 'sections', `${s.slug}.tex`), abs);
  }
  await fsp.rm(entry, { recursive: true, force: true });
  await lab.rebuildReferences(id);
  await P.touch(id);
  return { ok: true, results: meta.results || [], sections: (meta.sections || []).map((s) => s.rel) };
}

/** Delete a copy of a removed, issued result from lab/_removed/. */
async function deleteKept(id, name) {
  await P.readMeta(id);
  if (!KEPT_RE.test(String(name || ''))) throw new HttpError(400, 'Invalid name');
  const keptDir = path.join(lab.labDir(id), lab.REMOVED);
  const dir = path.join(keptDir, name);
  if (!(await exists(dir))) throw new HttpError(404, 'This copy no longer exists');
  await fsp.rm(dir, { recursive: true, force: true });
  await fsp.rmdir(keptDir).catch(() => {});      // only when empty
  await P.touch(id);
  return { ok: true };
}

module.exports = { overview, plan, execute, undo, deleteKept };
