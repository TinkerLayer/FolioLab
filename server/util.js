'use strict';
const fs = require('fs');
const fsp = fs.promises;
const path = require('path');
const crypto = require('crypto');

const ROOT = path.resolve(__dirname, '..');

class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function exists(p) {
  try {
    await fsp.access(p);
    return true;
  } catch {
    return false;
  }
}

async function readText(p) {
  try {
    return await fsp.readFile(p, 'utf8');
  } catch {
    return null;
  }
}

/** Recursively list files under dir. Returns [{rel, abs, isDir, size, mtimeMs}] with '/' separators. */
async function walk(dir, rel = '', out = []) {
  let entries;
  try {
    entries = await fsp.readdir(dir, { withFileTypes: true });
  } catch {
    return out;
  }
  for (const e of entries) {
    const abs = path.join(dir, e.name);
    const r = rel ? rel + '/' + e.name : e.name;
    if (e.isDirectory()) {
      out.push({ rel: r, abs, isDir: true, size: 0, mtimeMs: 0 });
      await walk(abs, r, out);
    } else if (e.isFile()) {
      const st = await fsp.stat(abs);
      out.push({ rel: r, abs, isDir: false, size: st.size, mtimeMs: st.mtimeMs });
    }
  }
  return out;
}

async function copyDir(src, dest) {
  await fsp.mkdir(dest, { recursive: true });
  for (const e of await fsp.readdir(src, { withFileTypes: true })) {
    const s = path.join(src, e.name);
    const d = path.join(dest, e.name);
    if (e.isDirectory()) await copyDir(s, d);
    else if (e.isFile()) await fsp.copyFile(s, d);
  }
}

function sha1(data) {
  return crypto.createHash('sha1').update(data).digest('hex');
}

/**
 * Normalise a user-supplied relative path and make sure it stays inside base.
 * Returns { rel, abs }.
 */
function safeJoin(base, rel) {
  if (typeof rel !== 'string' || !rel.trim()) throw new HttpError(400, 'Missing path');
  let r = rel.replace(/\\/g, '/').replace(/^\/+/, '').replace(/\/+$/, '');
  const parts = r.split('/').filter((p) => p && p !== '.');
  if (!parts.length) throw new HttpError(400, 'Invalid path');
  for (const p of parts) {
    if (p === '..') throw new HttpError(400, 'Invalid path');
    if (/[<>:"|?*\x00-\x1f]/.test(p)) throw new HttpError(400, `Invalid character in "${p}"`);
  }
  r = parts.join('/');
  const abs = path.resolve(base, ...parts);
  const baseResolved = path.resolve(base);
  if (abs !== baseResolved && !abs.startsWith(baseResolved + path.sep)) {
    throw new HttpError(400, 'Path escapes project');
  }
  return { rel: r, abs };
}

// ---------------------------------------------------------------- safe writes
const TRANSIENT = new Set(['EPERM', 'EBUSY', 'EACCES', 'EMFILE', 'ENFILE']);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Run an fs operation again a few times when Windows (antivirus, indexer, a viewer) holds the file for a moment. */
async function retryFs(fn, tries = 6) {
  for (let i = 0; ; i++) {
    try {
      return await fn();
    } catch (e) {
      if (i >= tries - 1 || !TRANSIENT.has(e.code)) throw e;
      await sleep(40 * (i + 1));
    }
  }
}

/** Write a file so a crash or a full disk never leaves it half written: data goes to a temp file in the same folder
 *  and is renamed over the target. */
async function writeFileAtomic(file, data, tmpDir) {
  const tmp = path.join(tmpDir || path.dirname(file), `${path.basename(file)}.${crypto.randomBytes(4).toString('hex')}.tmp`);
  try {
    if (tmpDir) await fsp.mkdir(tmpDir, { recursive: true });
    await fsp.writeFile(tmp, data);
    await retryFs(() => fsp.rename(tmp, file));
  } catch (e) {
    await fsp.rm(tmp, { force: true }).catch(() => {});
    throw e;
  }
}

const writeJsonAtomic = (file, obj, space = 2, tmpDir) => writeFileAtomic(file, JSON.stringify(obj, null, space), tmpDir);

/** Parsed JSON file or null (missing or damaged). */
async function readJsonFile(p) {
  const t = await readText(p);
  if (t == null) return null;
  try {
    return JSON.parse(t);
  } catch {
    return null;
  }
}

/** rm -r that survives short-lived locks on Windows. */
const rmRetry = (p, opts = {}) => retryFs(() => fsp.rm(p, { recursive: true, force: true, ...opts }));

/** Move a path, creating the parent folder; EXDEV falls back to copy + remove. */
async function movePath(from, to) {
  await fsp.mkdir(path.dirname(to), { recursive: true });
  try {
    await retryFs(() => fsp.rename(from, to));
  } catch (e) {
    if (e.code !== 'EXDEV') throw e;
    await fsp.cp(from, to, { recursive: true });
    await rmRetry(from);
  }
}

// One queue per key: callers of withLock(key, fn) run one after the other (also when fn throws).
const locks = new Map();
function withLock(key, fn) {
  const prev = locks.get(key) || Promise.resolve();
  const run = prev.then(fn, fn);
  const tail = run.catch(() => {});
  locks.set(key, tail);
  tail.then(() => {
    if (locks.get(key) === tail) locks.delete(key);
  });
  return run;
}

const PID_RE = /^[a-f0-9]{12}$/;
/** Relative path of a file inside a result bundle or a report (letters, digits, _ . - /; never ".."). */
const FILE_RE = /^[A-Za-z0-9_][A-Za-z0-9_.\-/]{0,120}$/;
const isBundleRel = (rel) => FILE_RE.test(String(rel || '')) && !String(rel).includes('..');
/** Name safe for a Content-Disposition header and for Windows file systems. */
const safeFilename = (name, fallback = 'download') =>
  String(name || '').replace(/[\\/:*?"<>|\x00-\x1f]/g, '_').replace(/^\.+/, '').trim().slice(0, 150) || fallback;

/** Retention of everything the hub moves to a trash instead of deleting (project trash, file trash). */
const TRASH_DAYS = 30;

module.exports = {
  ROOT, HttpError, exists, readText, walk, copyDir, sha1, safeJoin,
  retryFs, writeFileAtomic, writeJsonAtomic, readJsonFile, rmRetry, movePath, withLock, PID_RE, FILE_RE, isBundleRel, safeFilename, TRASH_DAYS, sleep,
};
