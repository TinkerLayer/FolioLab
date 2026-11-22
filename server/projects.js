'use strict';
// Project storage: projects/<id>/{meta.json, files/, build/, output/}
//
// Safety rules of this module (a project is months of work):
//   - meta.json is written through a temp file + rename, one writer at a time per project, with a meta.json.bak of
//     the previous good copy. A damaged meta.json is never overwritten: it is kept as meta.json.corrupt-<time>.
//   - a project whose meta.json cannot be read still shows in the list (damaged) and can be recovered from its folder.
//   - user files are written through a temp file + rename and carry a version (mtime + size) so a stale editor tab
//     cannot silently overwrite newer work (writeFile with opts.base answers 409 on a mismatch).
//   - before a text file is overwritten its old content is kept in projects/<id>/file-history/<path>/<time>
//     (at most one snapshot per file every SNAP_MIN_MS; 300 per file, older than 90 days dropped, the newest 20 stay).
//   - deleting a file or folder moves it to projects/<id>/trash/; deleting a project moves it to projects/_trash/.
//     Both are kept TRASH_DAYS (30) days, then purged, and can be restored.
const fs = require('fs');
const fsp = fs.promises;
const path = require('path');
const crypto = require('crypto');
const U = require('./util');
const { ROOT, HttpError, exists, readText, walk, copyDir, safeJoin, withLock, writeFileAtomic, writeJsonAtomic, movePath, rmRetry, PID_RE, TRASH_DAYS } = U;
const { readZip, createZip } = require('./zip');
const SPELL = require('./spellscan');

const PROJECTS_DIR = process.env.FOLIO_PROJECTS_DIR || path.join(ROOT, 'projects');
const TEMPLATES_DIR = path.join(__dirname, 'templates');
const ENGINES = ['pdflatex', 'xelatex', 'lualatex'];
const TRASH_ROOT = path.join(PROJECTS_DIR, '_trash');
// settings file inside a project ZIP (see zipProject); folio-project.json is used when the project has its own meta.json
const INFO_NAMES = ['meta.json', 'folio-project.json'];
const INFO_FORMAT = 'folio-project';
const DAY = 864e5;

fs.mkdirSync(PROJECTS_DIR, { recursive: true });

function projectDir(id) {
  if (!PID_RE.test(String(id))) throw new HttpError(404, 'Project not found');
  return path.join(PROJECTS_DIR, id);
}
const filesDir = (id) => path.join(projectDir(id), 'files');
const buildDir = (id) => path.join(projectDir(id), 'build');
const outputDir = (id) => path.join(projectDir(id), 'output');
const metaPath = (id) => path.join(projectDir(id), 'meta.json');
const tmpDir = (id) => path.join(projectDir(id), '.tmp');
const historyRoot = (id) => path.join(projectDir(id), 'file-history');
const trashRoot = (id) => path.join(projectDir(id), 'trash');

// ---------------------------------------------------------------- meta.json
const stamp = (d = new Date()) => d.toISOString().replace(/[:.]/g, '-');
const parseMeta = (txt) => {
  try {
    const m = JSON.parse(txt);
    return m && typeof m === 'object' && !Array.isArray(m) ? m : null;
  } catch {
    return null;
  }
};

/** Read meta.json. A damaged copy falls back to meta.json.bak (the previous good write); without one the project is
 *  reported as damaged (500 with body.damaged) so the UI can offer recovery instead of the project vanishing. */
async function readMeta(id) {
  const file = metaPath(id);
  const txt = await readText(file);
  if (txt == null) {
    if (await exists(filesDir(id))) throw Object.assign(new HttpError(500, 'Project data (meta.json) is missing'), { body: { damaged: true, id } });
    throw new HttpError(404, 'Project not found');
  }
  const m = parseMeta(txt);
  if (m) return m;
  const bak = parseMeta((await readText(file + '.bak')) || '');
  if (bak) return bak;
  throw Object.assign(new HttpError(500, 'Project data (meta.json) is damaged'), { body: { damaged: true, id } });
}

/** Keep a damaged meta.json aside (never overwrite it) and make a .bak of a good one. */
async function protectMeta(id) {
  const file = metaPath(id);
  const txt = await readText(file);
  if (txt == null) return;
  if (parseMeta(txt)) {
    await fsp.copyFile(file, file + '.bak').catch(() => {});
  } else {
    await fsp.copyFile(file, `${file}.corrupt-${stamp()}`).catch(() => {});
  }
}

async function writeMetaRaw(id, meta) {
  await fsp.mkdir(projectDir(id), { recursive: true });
  await protectMeta(id);
  await writeJsonAtomic(metaPath(id), meta);
  return meta;
}

/** Locked write of a whole meta object (new projects). Existing projects change through mutateMeta. */
const writeMeta = (id, meta) => withLock('meta:' + id, () => writeMetaRaw(id, meta));

/** Read-modify-write of meta.json with one writer at a time. fn may change the object in place or return a new one. */
function mutateMeta(id, fn) {
  return withLock('meta:' + id, async () => {
    let meta = await readMeta(id);
    const r = await fn(meta);
    if (r && typeof r === 'object') meta = r;
    return writeMetaRaw(id, meta);
  });
}

// "modified" is bumped at most every TOUCH_MS: an autosave every 600 ms must not rewrite meta.json each time.
const TOUCH_MS = 5000;
const lastTouch = new Map();
const touchTimers = new Map();
async function touchNow(id) {
  lastTouch.set(id, Date.now());
  await mutateMeta(id, (m) => {
    m.modified = new Date().toISOString();
  });
}
async function touch(id) {
  const last = lastTouch.get(id) || 0;
  if (Date.now() - last >= TOUCH_MS) return touchNow(id);
  if (!touchTimers.has(id)) {
    const t = setTimeout(() => {
      touchTimers.delete(id);
      touchNow(id).catch(() => {});
    }, TOUCH_MS);
    t.unref();
    touchTimers.set(id, t);
  }
}

// ---------------------------------------------------------------- listing
async function listProjects() {
  const out = [];
  for (const id of await fsp.readdir(PROJECTS_DIR)) {
    if (!PID_RE.test(id)) continue;
    try {
      const meta = await readMeta(id);
      meta.hasPdf = await exists(path.join(outputDir(id), 'output.pdf'));
      const b = await U.readJsonFile(path.join(outputDir(id), 'build.json'));
      if (b && b.pdf === false && meta.hasPdf) meta.pdfStale = true; // the last compile failed; this PDF is older
      out.push(meta);
    } catch (e) {
      if (e.body && e.body.damaged) {
        const st = await fsp.stat(projectDir(id)).catch(() => null);
        out.push({ id, name: `Damaged project ${id}`, damaged: true, modified: st ? new Date(st.mtimeMs).toISOString() : '', hasPdf: false });
      }
      /* an empty leftover folder is not listed */
    }
  }
  out.sort((a, b) => (b.modified || '').localeCompare(a.modified || ''));
  return out;
}

/** Rebuild meta.json of a damaged project from its folder (main file and engine are detected as on import). The
 *  damaged file stays next to it as meta.json.corrupt-<time>. */
async function recoverProject(id, lang) {
  if (!(await exists(filesDir(id)))) throw new HttpError(404, 'Project not found');
  return withLock('meta:' + id, async () => {
    try {
      await readMeta(id);
      throw new HttpError(409, 'This project is not damaged');
    } catch (e) {
      if (!(e.body && e.body.damaged)) throw e;
    }
    const file = metaPath(id);
    if (await exists(file)) await fsp.copyFile(file, `${file}.corrupt-${stamp()}`);
    const st = await fsp.stat(filesDir(id)).catch(() => null);
    const bak = parseMeta((await readText(file + '.bak')) || '') || {};
    const now = new Date().toISOString();
    const mainFile = (await findMainFile(filesDir(id))) || 'main.tex';
    const meta = {
      shellEscape: false, template: null, ...bak,
      id, name: bak.name || (lang === 'de' ? `Wiederhergestelltes Projekt ${id}` : `Recovered project ${id}`), mainFile: bak.mainFile || mainFile,
      engine: bak.engine || engineFromSource((await readText(path.join(filesDir(id), bak.mainFile || mainFile))) || ''),
      created: bak.created || (st ? new Date(st.birthtimeMs || st.mtimeMs).toISOString() : now), modified: now,
    };
    return writeMetaRaw(id, meta);
  });
}

async function listTemplates() {
  const out = [];
  for (const t of await fsp.readdir(TEMPLATES_DIR)) {
    const info = await readText(path.join(TEMPLATES_DIR, t, 'template.json'));
    if (info) out.push({ id: t, ...JSON.parse(info) });
  }
  out.sort((a, b) => (a.order || 99) - (b.order || 99));
  return out;
}

function newId() {
  return crypto.randomBytes(6).toString('hex');
}

/** Project name from user input: no control characters, at most 200 characters. */
const cleanName = (s) => String(s == null ? '' : s).replace(/[\x00-\x1f\x7f]+/g, ' ').trim().slice(0, 200);

async function createProject({ name, template = 'blank' }) {
  const templates = await listTemplates();
  const tpl = templates.find((t) => t.id === template) || templates.find((t) => t.id === 'blank');
  const id = newId();
  await fsp.mkdir(filesDir(id), { recursive: true });
  if (tpl) await copyDir(path.join(TEMPLATES_DIR, tpl.id, 'files'), filesDir(id));
  const now = new Date().toISOString();
  const meta = {
    id,
    name: cleanName(name) || (tpl ? tpl.name : 'Untitled Project'),
    mainFile: (tpl && tpl.mainFile) || 'main.tex',
    engine: (tpl && tpl.engine) || 'pdflatex',
    shellEscape: false,
    template: tpl ? tpl.id : null,
    created: now,
    modified: now,
  };
  await writeMeta(id, meta);
  return meta;
}

/** Unpack a ZIP into base (dropping OS junk and a single shared top-level folder). Returns {skipped: [{name, reason}]}:
 *  entries that were not imported (unsafe path, encrypted, unreadable, name clash on Windows). */
async function extractZip(buffer, base) {
  let entries;
  let skipped = [];
  try {
    const all = readZip(buffer);
    skipped = [...(all.skipped || [])];
    entries = all.filter((e) => !e.isDir);
  } catch (e) {
    throw new HttpError(400, e.message);
  }
  entries = entries.filter((e) => !/(^|\/)(__MACOSX|\.DS_Store|Thumbs\.db)(\/|$)/.test(e.name));
  if (!entries.length) throw new HttpError(400, skipped.length ? `No file of the ZIP could be imported (${skipped[0].name}: ${skipped[0].reason})` : 'ZIP file is empty');
  const tops = new Set(entries.map((e) => e.name.split('/')[0]));
  if (tops.size === 1 && entries.every((e) => e.name.includes('/'))) {
    const pre = [...tops][0] + '/';
    entries = entries.map((e) => ({ ...e, name: e.name.slice(pre.length) }));
  }
  // a Folio backup carries the project settings next to the files; they are not project files
  let info = null;
  for (const e of entries) {
    if (!INFO_NAMES.includes(e.name)) continue;
    const m = parseMeta(e.data.toString('utf8'));
    if (m && m.format === INFO_FORMAT) {
      info = m;
      entries = entries.filter((x) => x !== e);
      break;
    }
  }
  if (!entries.length) throw new HttpError(400, 'ZIP file is empty');
  await fsp.mkdir(base, { recursive: true });
  const seen = new Set();
  for (const e of entries) {
    let target;
    try {
      target = safeJoin(base, e.name);
    } catch {
      skipped.push({ name: e.name, reason: 'unsafe or invalid path' });
      continue;
    }
    // Windows treats names that differ only in capitalisation as one file: the second would overwrite the first
    const key = target.rel.toLowerCase();
    if (seen.has(key)) {
      skipped.push({ name: e.name, reason: 'same name as another file apart from capitalisation' });
      continue;
    }
    seen.add(key);
    await fsp.mkdir(path.dirname(target.abs), { recursive: true });
    await fsp.writeFile(target.abs, e.data);
  }
  return { skipped, info };
}

async function importZip(name, buffer) {
  const id = newId();
  let skipped;
  let info;
  try {
    ({ skipped, info } = await extractZip(buffer, filesDir(id)));
  } catch (e) {
    await rmRetry(projectDir(id));
    throw e;
  }
  const now = new Date().toISOString();
  const meta = {
    id,
    name: cleanName(String(name || '').replace(/\.zip$/i, '')) || 'Imported Project',
    mainFile: 'main.tex',
    engine: 'pdflatex',
    shellEscape: false,
    template: null,
    created: now,
    modified: now,
  };
  meta.mainFile = (await detectMainFile(id)) || 'main.tex';
  meta.engine = await detectEngine(id, meta.mainFile);
  const extra = {};
  if (info) {
    // settings of a Folio backup. Shell escape is never switched on from a file: a ZIP can come from anyone.
    if (cleanName(info.name)) meta.name = cleanName(info.name);
    if (typeof info.mainFile === 'string' && info.mainFile) {
      try {
        const m = safeJoin(filesDir(id), info.mainFile);
        if (await exists(m.abs)) meta.mainFile = m.rel;
      } catch {
        /* unusable path: keep the detected main file */
      }
    }
    if (ENGINES.includes(info.engine)) meta.engine = info.engine;
    if (typeof info.methodsDedupe === 'boolean') meta.methodsDedupe = info.methodsDedupe;
    if (typeof info.template === 'string' && info.template) meta.template = info.template.slice(0, 60);
    const spell = SPELL.cleanSpell(info.spell); // own word list, ignored words and language of the spell check
    if (spell) meta.spell = spell;
    if (typeof info.created === 'string' && !isNaN(Date.parse(info.created))) meta.created = new Date(info.created).toISOString();
    if (info.shellEscape === true) extra.shellEscapeWas = true;
  }
  await writeMeta(id, meta);
  return skipped.length || extra.shellEscapeWas ? { ...meta, ...(skipped.length ? { skipped } : {}), ...extra } : meta;
}

/** Find the .tex file containing \documentclass, preferring main.tex / root-level files. */
async function detectMainFile(id) {
  return findMainFile(filesDir(id));
}

async function findMainFile(dir) {
  const files = (await walk(dir)).filter((f) => !f.isDir && /\.tex$/i.test(f.rel));
  const candidates = [];
  for (const f of files) {
    const txt = (await readText(f.abs)) || '';
    if (/^[^%\n]*\\documentclass/m.test(txt)) candidates.push(f.rel);
  }
  const score = (p) => (/(^|\/)main\.tex$/i.test(p) ? 0 : 10) + p.split('/').length;
  candidates.sort((a, b) => score(a) - score(b));
  return candidates[0] || (files[0] && files[0].rel) || null;
}

async function detectEngine(id, mainFile) {
  return engineFromSource((await readText(path.join(filesDir(id), mainFile))) || '');
}

function engineFromSource(txt) {
  if (/\\usepackage(\[[^\]]*\])?\{(fontspec|unicode-math|polyglossia)\}/.test(txt)) return 'xelatex';
  if (/\\usepackage(\[[^\]]*\])?\{(luacode|luatexja|luacolor|lua-visual-debug)\}/.test(txt) || /\\directlua/.test(txt)) return 'lualatex';
  return 'pdflatex';
}

/** Empty project folder + meta; the caller fills files/. */
async function createSkeleton({ name, mainFile = 'main.tex', engine = 'pdflatex', extra = {} }) {
  const id = newId();
  await fsp.mkdir(filesDir(id), { recursive: true });
  const now = new Date().toISOString();
  return writeMeta(id, { id, name, mainFile, engine, shellEscape: false, template: null, created: now, modified: now, ...extra });
}

async function updateMeta(id, patch) {
  return mutateMeta(id, async (meta) => {
    if (patch.name !== undefined) meta.name = cleanName(patch.name) || meta.name;
    if (patch.mainFile !== undefined) {
      const { rel, abs } = safeJoin(filesDir(id), patch.mainFile);
      if (!(await exists(abs))) throw new HttpError(400, 'Main file does not exist');
      meta.mainFile = rel;
    }
    if (patch.engine !== undefined) {
      if (!ENGINES.includes(patch.engine)) throw new HttpError(400, 'Unknown engine');
      meta.engine = patch.engine;
    }
    if (patch.shellEscape !== undefined) meta.shellEscape = !!patch.shellEscape;
    if (patch.methodsDedupe !== undefined) meta.methodsDedupe = !!patch.methodsDedupe;
    if (patch.spell && typeof patch.spell === 'object') {
      // only the language here; the word lists change through /spell/words
      const cur = SPELL.cleanSpell(meta.spell) || { lang: 'auto', words: [], ignore: {} };
      if (['auto', 'de', 'en'].includes(patch.spell.lang)) cur.lang = patch.spell.lang;
      meta.spell = cur;
    }
    meta.modified = new Date().toISOString();
  });
}

// ---------------------------------------------------------------- project trash
async function purgeOld(dir, days = TRASH_DAYS) {
  const old = Date.now() - days * DAY;
  for (const d of await fsp.readdir(dir, { withFileTypes: true }).catch(() => [])) {
    if (!d.isDirectory()) continue;
    const st = await fsp.stat(path.join(dir, d.name)).catch(() => null);
    const info = (await U.readJsonFile(path.join(dir, d.name, 'info.json'))) || {};
    const at = info.at ? Date.parse(info.at) : st && st.mtimeMs;
    if (at && at < old) await rmRetry(path.join(dir, d.name)).catch(() => {});
  }
}

/** Move a project to projects/_trash/<id>-<time>/ (restorable for TRASH_DAYS days). The caller has stopped any
 *  compile first. The move is one rename, so the project is either still there or in the trash, never half deleted.
 *  opts.hard: delete for good (only for a project this call's caller has just created and is rolling back). */
async function deleteProject(id, opts = {}) {
  const dir = projectDir(id);
  if (!opts.hard) await readMeta(id).catch((e) => {
    if (!(e.body && e.body.damaged)) throw e;
  });
  else if (!(await exists(dir))) return;
  await rmRetry(buildDir(id)).catch(() => {}); // compiled leftovers are rebuilt on demand
  if (opts.hard) return rmRetry(dir);
  const meta = (await U.readJsonFile(metaPath(id))) || (await U.readJsonFile(metaPath(id) + '.bak')) || {};
  const entry = `${id}-${stamp()}`;
  const dest = path.join(TRASH_ROOT, entry);
  await fsp.mkdir(TRASH_ROOT, { recursive: true });
  await movePath(dir, path.join(dest, 'project'));
  await writeJsonAtomic(path.join(dest, 'info.json'), { id, name: meta.name || id, at: new Date().toISOString() });
  lastTouch.delete(id);
  purgeOld(TRASH_ROOT).catch(() => {});
  return { trash: entry };
}

async function listTrashedProjects() {
  const out = [];
  for (const d of await fsp.readdir(TRASH_ROOT, { withFileTypes: true }).catch(() => [])) {
    if (!d.isDirectory()) continue;
    const info = await U.readJsonFile(path.join(TRASH_ROOT, d.name, 'info.json'));
    if (!info || !info.id) continue;
    out.push({ entry: d.name, id: info.id, name: info.name, at: info.at, expires: new Date(Date.parse(info.at) + TRASH_DAYS * DAY).toISOString() });
  }
  out.sort((a, b) => String(b.at).localeCompare(String(a.at)));
  return out;
}

async function restoreProject(entry) {
  if (!/^[a-f0-9]{12}-[\dTZ-]+$/.test(String(entry))) throw new HttpError(400, 'Invalid trash entry');
  const src = path.join(TRASH_ROOT, entry, 'project');
  const info = await U.readJsonFile(path.join(TRASH_ROOT, entry, 'info.json'));
  if (!info || !(await exists(src))) throw new HttpError(404, 'This project is no longer in the trash');
  const id = info.id;
  if (await exists(projectDir(id))) throw new HttpError(409, 'A project with this ID exists again; nothing was overwritten');
  await movePath(src, projectDir(id));
  await rmRetry(path.join(TRASH_ROOT, entry)).catch(() => {});
  return { id, name: info.name };
}

/** A copy of a project. By default only the current files are copied; opts.history also copies the file history and the
 *  project's file trash (opts.lang 'de' names the copy "... (Kopie)"). */
async function duplicateProject(id, opts = {}) {
  const meta = await readMeta(id);
  const nid = newId();
  await copyDir(filesDir(id), filesDir(nid));
  if (opts.history === true) {
    for (const dir of [historyRoot, trashRoot]) if (await exists(dir(id))) await copyDir(dir(id), dir(nid));
  }
  const now = new Date().toISOString();
  return writeMeta(nid, { ...meta, id: nid, name: cleanName(meta.name + (opts.lang === 'de' ? ' (Kopie)' : ' (copy)')), created: now, modified: now });
}

// ---------------------------------------------------------------- files
async function listFiles(id) {
  await readMeta(id);
  return (await walk(filesDir(id))).map((f) => ({
    path: f.rel,
    type: f.isDir ? 'dir' : 'file',
    size: f.size,
    mtime: f.mtimeMs,
  }));
}

function resolveFile(id, rel) {
  return safeJoin(filesDir(id), rel);
}

/** Version of a stored file: changes with every write (mtime + size). Clients send it back as the base of an edit. */
const versionOf = (st) => `${Math.round(st.mtimeMs)}-${st.size}`;

async function fileVersion(id, rel) {
  const { abs } = resolveFile(id, rel);
  const st = await fsp.stat(abs).catch(() => null);
  return st && st.isFile() ? versionOf(st) : null;
}

// --- file history (snapshots before an overwrite)
const SNAP_MIN_MS = 5 * 60 * 1000;
const SNAP_MAX = 300;
const SNAP_DAYS = 90;
const SNAP_KEEP_NEWEST = 20;
const SNAP_MAX_BYTES = 2 * 1024 * 1024;
const TEXT_EXT = /\.(tex|bib|sty|cls|ltx|bbx|cbx|lbx|bst|txt|md|csv|tsv|dtx|ins|def|cfg|json)$/i;
const SNAP_RE = /^\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}-\d{3}Z$/;
const stampTime = (s) => Date.parse(s.replace(/T(\d{2})-(\d{2})-(\d{2})-(\d{3})Z$/, 'T$1:$2:$3.$4Z'));

async function snapshotsOf(id, rel) {
  const dir = path.join(historyRoot(id), ...resolveFile(id, rel).rel.split('/'));
  const names = (await fsp.readdir(dir, { withFileTypes: true }).catch(() => [])).filter((d) => d.isFile() && SNAP_RE.test(d.name)).map((d) => d.name);
  return { dir, names: names.sort() }; // oldest first
}

async function snapshot(id, rel, abs, st, force = false) {
  if (!TEXT_EXT.test(rel) || st.size > SNAP_MAX_BYTES) return;
  const { dir, names } = await snapshotsOf(id, rel);
  const newest = names.length ? stampTime(names[names.length - 1]) : 0;
  if (!force && names.length && Date.now() - newest < SNAP_MIN_MS) return;
  await fsp.mkdir(dir, { recursive: true });
  await fsp.copyFile(abs, path.join(dir, stamp()));
  // retention: the newest SNAP_KEEP_NEWEST always stay; beyond that SNAP_MAX per file and SNAP_DAYS days
  const all = (await snapshotsOf(id, rel)).names;
  const old = Date.now() - SNAP_DAYS * DAY;
  all.forEach((n, i) => {
    const fromNewest = all.length - 1 - i;
    if (fromNewest >= SNAP_KEEP_NEWEST && (fromNewest >= SNAP_MAX || stampTime(n) < old)) fsp.rm(path.join(dir, n), { force: true }).catch(() => {});
  });
}

/** Snapshots of a file, newest first: [{id, at, size}]. */
async function fileHistory(id, rel) {
  const { dir, names } = await snapshotsOf(id, rel);
  const out = [];
  for (const n of names.reverse()) {
    const st = await fsp.stat(path.join(dir, n)).catch(() => null);
    if (st) out.push({ id: n, at: new Date(stampTime(n)).toISOString(), size: st.size });
  }
  return out;
}

async function readSnapshot(id, rel, snap) {
  if (!SNAP_RE.test(String(snap))) throw new HttpError(400, 'Invalid snapshot');
  const { dir } = await snapshotsOf(id, rel);
  const data = await fsp.readFile(path.join(dir, snap)).catch(() => null);
  if (!data) throw new HttpError(404, 'Snapshot not found');
  return data;
}

/**
 * Write a project file. opts.base: the version the editor last saw; when the file on disk has another version (or is
 * gone) the write is refused with 409 {conflict: true, version} unless opts.force. Returns {path, version}.
 */
async function writeFile(id, rel, data, opts = {}) {
  const { abs, rel: r } = resolveFile(id, rel);
  return withLock(`file:${id}/${r}`, async () => {
    const st = await fsp.stat(abs).catch(() => null);
    if (st && st.isDirectory()) throw new HttpError(409, `"${r}" is a folder`);
    if (opts.base && !opts.force) {
      const cur = st ? versionOf(st) : null;
      if (cur !== opts.base) {
        throw Object.assign(new HttpError(409, st ? `"${r}" was changed elsewhere` : `"${r}" was deleted or moved elsewhere`), {
          body: { conflict: true, version: cur, deleted: !st },
        });
      }
    }
    await fsp.mkdir(path.dirname(abs), { recursive: true });
    if (st) await snapshot(id, r, abs, st, opts.snapshot === 'force').catch(() => {}); // a failing snapshot must not block saving
    await writeFileAtomic(abs, data, tmpDir(id));
    const now = await fsp.stat(abs);
    await touch(id).catch(() => {});
    return { path: r, version: versionOf(now) };
  });
}

async function makeDir(id, rel) {
  const { abs, rel: r } = resolveFile(id, rel);
  await fsp.mkdir(abs, { recursive: true });
  await touch(id);
  return r;
}

async function renamePath(id, from, to) {
  const a = resolveFile(id, from);
  const b = resolveFile(id, to);
  if (!(await exists(a.abs))) throw new HttpError(404, 'File not found');
  if (await exists(b.abs)) throw new HttpError(409, `"${b.rel}" already exists`);
  await fsp.mkdir(path.dirname(b.abs), { recursive: true });
  await U.retryFs(() => fsp.rename(a.abs, b.abs));
  await mutateMeta(id, (meta) => {
    if (meta.mainFile === a.rel) meta.mainFile = b.rel;
    else if (meta.mainFile.startsWith(a.rel + '/')) meta.mainFile = b.rel + meta.mainFile.slice(a.rel.length);
    if (meta.spell) meta.spell = SPELL.renameIgnore(meta.spell, a.rel, b.rel);
    meta.modified = new Date().toISOString();
  });
  return b.rel;
}

// --- file trash
const TRASH_RE = /^[\dTZ-]{20,30}-[a-f0-9]{6}$/;

/** Move a file or folder to the project's trash (restorable for TRASH_DAYS days). Returns {trash: entry}. */
async function deletePath(id, rel) {
  const { abs, rel: r } = resolveFile(id, rel);
  const st = await fsp.stat(abs).catch(() => null);
  if (!st) throw new HttpError(404, 'File not found');
  const entry = `${stamp()}-${crypto.randomBytes(3).toString('hex')}`;
  const dest = path.join(trashRoot(id), entry);
  await fsp.mkdir(dest, { recursive: true });
  await writeJsonAtomic(path.join(dest, 'info.json'), { path: r, type: st.isDirectory() ? 'dir' : 'file', size: st.size, at: new Date().toISOString() });
  try {
    await movePath(abs, path.join(dest, 'item'));
  } catch (e) {
    await rmRetry(dest).catch(() => {});
    throw e;
  }
  purgeOld(trashRoot(id)).catch(() => {});
  await touch(id).catch(() => {});
  return { trash: entry };
}

async function listTrash(id) {
  await readMeta(id);
  const out = [];
  for (const d of await fsp.readdir(trashRoot(id), { withFileTypes: true }).catch(() => [])) {
    if (!d.isDirectory() || !TRASH_RE.test(d.name)) continue;
    const info = await U.readJsonFile(path.join(trashRoot(id), d.name, 'info.json'));
    if (!info || !(await exists(path.join(trashRoot(id), d.name, 'item')))) continue;
    out.push({ entry: d.name, path: info.path, type: info.type, at: info.at, expires: new Date(Date.parse(info.at) + TRASH_DAYS * DAY).toISOString() });
  }
  out.sort((a, b) => String(b.at).localeCompare(String(a.at)));
  return out;
}

/** Put a trashed file or folder back. When its old path is taken the name gets " (restored)". Returns {path}. */
async function restoreTrash(id, entry) {
  await readMeta(id);
  if (!TRASH_RE.test(String(entry))) throw new HttpError(400, 'Invalid trash entry');
  const dir = path.join(trashRoot(id), entry);
  const info = await U.readJsonFile(path.join(dir, 'info.json'));
  if (!info || !(await exists(path.join(dir, 'item')))) throw new HttpError(404, 'This item is no longer in the trash');
  let rel = safeJoin(filesDir(id), info.path).rel;
  if (await exists(resolveFile(id, rel).abs)) {
    const ext = info.type === 'dir' ? '' : path.posix.extname(rel);
    const base = rel.slice(0, rel.length - ext.length);
    let n = 1;
    do rel = `${base} (restored${n > 1 ? ' ' + n : ''})${ext}`;
    while (await exists(resolveFile(id, rel).abs));
  }
  const { abs } = resolveFile(id, rel);
  await movePath(path.join(dir, 'item'), abs);
  await rmRetry(dir).catch(() => {});
  await touch(id).catch(() => {});
  return { path: rel };
}

async function zipProject(id, extra = []) {
  const meta = await readMeta(id);
  const files = (await walk(filesDir(id))).filter((f) => !f.isDir);
  const entries = [];
  // project settings, so a backup restores completely (importZip reads them back)
  const info = {
    format: INFO_FORMAT, version: 1, name: meta.name, mainFile: meta.mainFile, engine: meta.engine, shellEscape: !!meta.shellEscape,
    methodsDedupe: meta.methodsDedupe, template: meta.template || null, spell: SPELL.cleanSpell(meta.spell), created: meta.created, exported: new Date().toISOString(),
  };
  const infoName = files.some((f) => f.rel === INFO_NAMES[0]) ? INFO_NAMES[1] : INFO_NAMES[0];
  for (const f of files) entries.push({ name: f.rel, data: await fsp.readFile(f.abs), mtime: new Date(f.mtimeMs) });
  // Generated entries (e.g. lab/dependencies.json) never replace a file of the same name in the project.
  for (const e of extra) if (!entries.some((x) => x.name === e.name)) entries.push({ mtime: new Date(), ...e });
  entries.push({ name: infoName, data: Buffer.from(JSON.stringify(info, null, 2)), mtime: new Date() });
  return createZip(entries);
}

// Folders under files/ that hold old copies, not live content: history of results, results removed from the report,
// raw measurement files, and anything starting with a dot or underscore under lab/.
const NOT_LIVE = /^lab\/(?:[._][^/]*|[^/]+\/(?:history|source))(?:\/|$)/;
const isLive = (rel) => !NOT_LIVE.test(rel);

/** Labels, bibliography keys and file lists for editor autocompletion (live content only). */
async function symbols(id) {
  const files = (await walk(filesDir(id))).filter((f) => !f.isDir && isLive(f.rel));
  const labels = [];
  const cites = [];
  const commands = [];
  for (const f of files) {
    if (f.size > 4 * 1024 * 1024) continue;
    if (/\.(tex|sty|cls|ltx)$/i.test(f.rel)) {
      const txt = (await readText(f.abs)) || '';
      const lines = txt.split(/\r?\n/);
      lines.forEach((l, i) => {
        const code = l.replace(/(^|[^\\])%.*$/, '$1');
        for (const m of code.matchAll(/\\label\{([^}]+)\}/g)) labels.push({ label: m[1], file: f.rel, line: i + 1 });
        for (const m of code.matchAll(/\\(?:re)?newcommand\*?\{?\\([A-Za-z@]+)\}?(?:\[(\d)\])?/g))
          commands.push({ name: m[1], args: m[2] ? +m[2] : 0 });
        for (const m of code.matchAll(/\\DeclareMathOperator\*?\{?\\([A-Za-z@]+)\}?/g)) commands.push({ name: m[1], args: 0 });
      });
    } else if (/\.bib$/i.test(f.rel)) {
      const txt = (await readText(f.abs)) || '';
      const re = /@(\w+)\s*[{(]\s*([^,\s]+)\s*,/g;
      let m;
      while ((m = re.exec(txt))) {
        const type = m[1].toLowerCase();
        if (['comment', 'string', 'preamble'].includes(type)) continue;
        const body = txt.slice(m.index, m.index + 3000);
        const title = (/\btitle\s*=\s*[{"]+([^}"]*)/i.exec(body) || [])[1] || '';
        const author = (/\bauthor\s*=\s*[{"]+([^}"]*)/i.exec(body) || [])[1] || '';
        const year = (/\b(?:year|date)\s*=\s*[{"]?(\d{4})/i.exec(body) || [])[1] || '';
        cites.push({ key: m[2], type, title: title.trim(), author: author.trim(), year, file: f.rel });
      }
    }
  }
  return {
    labels,
    cites,
    commands,
    files: files.map((f) => f.rel),
  };
}

/** Startup housekeeping: old trash goes, leftover temp files of a crashed write go. Never throws. */
async function housekeeping() {
  try {
    await purgeOld(TRASH_ROOT);
    for (const id of await fsp.readdir(PROJECTS_DIR)) {
      if (!PID_RE.test(id)) continue;
      await purgeOld(trashRoot(id));
      await rmRetry(tmpDir(id)).catch(() => {});
    }
  } catch {
    /* best effort */
  }
}

module.exports = {
  PROJECTS_DIR,
  TRASH_ROOT,
  ENGINES,
  projectDir,
  filesDir,
  touch,
  buildDir,
  outputDir,
  readMeta,
  writeMeta,
  mutateMeta,
  listProjects,
  recoverProject,
  listTemplates,
  createProject,
  importZip,
  extractZip,
  detectMainFile,
  findMainFile,
  engineFromSource,
  createSkeleton,
  updateMeta,
  deleteProject,
  listTrashedProjects,
  restoreProject,
  duplicateProject,
  listFiles,
  resolveFile,
  fileVersion,
  fileHistory,
  readSnapshot,
  writeFile,
  makeDir,
  renamePath,
  deletePath,
  listTrash,
  restoreTrash,
  zipProject,
  symbols,
  isLive,
  housekeeping,
  cleanName,
};
