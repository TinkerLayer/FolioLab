'use strict';
// Spell check of the LaTeX editor: the worker thread (server/spellworker.js) and the project API behind
// /api/projects/:id/spell/*. Nothing leaves the computer: the dictionaries are the npm packages dictionary-en and
// dictionary-de (separate, unmodified packages in node_modules), checked with nspell.
//
// The worker starts on the first request and loads a language only when a text in that language is checked. A request
// that takes too long (a very large text, a stuck dictionary) ends the worker; the next request starts a new one.
// The worker also ends after IDLE_MS without requests, to give the memory back (German needs a few hundred MB).
const { Worker } = require('worker_threads');
const fs = require('fs');
const fsp = fs.promises;
const path = require('path');
const { ROOT, HttpError } = require('./util');
const S = require('./spellscan');

const NM = process.env.FOLIO_NODE_MODULES || path.join(ROOT, 'node_modules');
const PKG = { de: 'dictionary-de', en: 'dictionary-en' };
const MAX_TEXT = 600 * 1024; // characters per check request
const MAX_WORDS = 20000; // distinct words checked per request
const MAX_SUGGEST_WORDS = 5; // words per suggest request
const CHECK_BUDGET_MS = 8000; // the worker stops checking after this and says so (truncated)
const SUGGEST_BUDGET_MS = 2500;
const WATCHDOG_MS = { check: 90000, suggest: 20000, info: 3000 }; // the first check of a language includes loading it
const IDLE_MS = 10 * 60 * 1000;
const MAX_PENDING = 6;

let worker = null;
let nextId = 1;
const pending = new Map();
let idleTimer = null;

const fail = (code, status, message, extra = {}) => Object.assign(new HttpError(status, message), { body: { code, ...extra } });

function missing(lang) {
  const out = [];
  if (!fs.existsSync(path.join(NM, 'nspell', 'package.json'))) out.push('nspell');
  const pkg = PKG[lang];
  if (pkg && !['index.aff', 'index.dic'].every((f) => fs.existsSync(path.join(NM, pkg, f)))) out.push(pkg);
  return out;
}

function stop() {
  clearTimeout(idleTimer);
  if (worker) {
    const w = worker;
    worker = null;
    w.terminate().catch(() => {});
  }
  for (const [id, p] of pending) {
    clearTimeout(p.timer);
    pending.delete(id);
    p.reject(fail('spell-stopped', 503, 'The spell check was restarted; try again'));
  }
}

function spawn() {
  const w = new Worker(path.join(__dirname, 'spellworker.js'), { workerData: { nodeModules: NM } });
  w.on('message', (m) => {
    const p = pending.get(m.id);
    if (!p) return;
    pending.delete(m.id);
    clearTimeout(p.timer);
    p.resolve(m);
  });
  w.on('error', (e) => {
    console.error('Spell check worker:', e.message);
    if (worker === w) stop();
  });
  w.on('exit', () => {
    if (worker === w) stop();
  });
  w.unref();
  return w;
}

function call(msg) {
  if (pending.size >= MAX_PENDING) return Promise.reject(fail('spell-busy', 429, 'The spell check is busy'));
  if (!worker) worker = spawn();
  const id = nextId++;
  clearTimeout(idleTimer);
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      pending.delete(id);
      stop(); // the worker cannot be interrupted from outside; start afresh next time
      reject(fail('spell-timeout', 503, 'The spell check took too long'));
    }, WATCHDOG_MS[msg.op] || 30000);
    pending.set(id, { resolve, reject, timer });
    worker.postMessage({ ...msg, id });
  }).then((r) => {
    idleTimer = setTimeout(stop, IDLE_MS);
    idleTimer.unref();
    if (!r.ok) {
      if (r.missing) throw fail('spell-missing', 503, r.error || 'Dictionary missing', { missing: r.missing });
      throw fail('spell-error', 500, r.error || 'Spell check failed');
    }
    return r;
  });
}

// ------------------------------------------------------------------ project API
const settingsOf = (meta) => S.cleanSpell(meta.spell) || { lang: 'auto', words: [], ignore: {} };

async function mainSource(P, id, meta) {
  try {
    const { abs } = P.resolveFile(id, meta.mainFile);
    const fh = await fsp.open(abs, 'r');
    try {
      const buf = Buffer.alloc(200 * 1024);
      const { bytesRead } = await fh.read(buf, 0, buf.length, 0);
      return buf.toString('utf8', 0, bytesRead);
    } finally {
      await fh.close();
    }
  } catch {
    return '';
  }
}

/** { lang, source, supported } for the project: the manual choice, else what its main file says. */
async function languageOf(P, id, meta) {
  const s = settingsOf(meta);
  if (s.lang === 'de' || s.lang === 'en') return { lang: s.lang, source: 'manual', supported: true };
  return S.detectLanguage(await mainSource(P, id, meta));
}

/** What the settings dialog needs: which packages are there, the language, the word list. Starts no worker. */
async function status(P, id) {
  const meta = await P.readMeta(id);
  const s = settingsOf(meta);
  const available = {};
  for (const l of ['de', 'en']) {
    const m = missing(l);
    available[l] = { ok: m.length === 0, missing: m };
  }
  let stats = null;
  if (worker) stats = await call({ op: 'info' }).then((r) => ({ loaded: r.loaded, heapMb: r.heapMb, rssMb: r.rssMb })).catch(() => null);
  const effective = await languageOf(P, id, meta);
  // what "automatic" would pick, even while a manual choice is set (the Settings entry names it)
  const detected = effective.source === 'manual' ? await S.detectLanguage(await mainSource(P, id, meta)) : effective;
  return { available, lang: s.lang, effective, detected, words: s.words, ignore: s.ignore, stats };
}

async function check(P, id, body) {
  const meta = await P.readMeta(id);
  const text = typeof body.text === 'string' ? body.text : '';
  if (text.length > MAX_TEXT) throw fail('spell-too-large', 413, 'The text is too large for the spell check');
  const eff = await languageOf(P, id, meta);
  if (!eff.supported) return { lang: eff.lang, source: eff.source, supported: false, issues: [] };
  const m = missing(eff.lang);
  if (m.length) throw fail('spell-missing', 503, 'Dictionary missing: ' + m.join(', '), { missing: m, lang: eff.lang });
  const s = settingsOf(meta);
  const rel = typeof body.path === 'string' ? body.path : '';
  const r = await call({
    op: 'check', lang: eff.lang, text, personal: s.words, ignore: (rel && s.ignore[rel]) || [], budgetMs: CHECK_BUDGET_MS, maxWords: MAX_WORDS,
  });
  return { lang: eff.lang, source: eff.source, supported: true, issues: r.issues, truncated: r.truncated, ms: r.ms, loadMs: r.loadMs };
}

async function suggest(P, id, body) {
  const meta = await P.readMeta(id);
  const eff = await languageOf(P, id, meta);
  if (!eff.supported) return { lang: eff.lang, suggestions: {} };
  const m = missing(eff.lang);
  if (m.length) throw fail('spell-missing', 503, 'Dictionary missing: ' + m.join(', '), { missing: m, lang: eff.lang });
  const words = S.cleanList(body.words, MAX_SUGGEST_WORDS);
  const r = await call({ op: 'suggest', lang: eff.lang, words, maxWords: MAX_SUGGEST_WORDS, budgetMs: SUGGEST_BUDGET_MS, limit: 6 });
  return { lang: eff.lang, suggestions: r.suggestions, truncated: r.truncated };
}

/** Change the project's own word list or the ignore list of one file. body: { add, remove, set } for the words,
 *  { ignore: { path, add, remove, set } } for a file. Written to meta.json (so it travels with the ZIP backup). */
async function words(P, id, body) {
  const edit = (cur, op, max) => {
    const lower = (a) => new Set(a.map((w) => w.toLowerCase()));
    let list = op.set !== undefined ? S.cleanList(op.set, max) : cur.slice();
    if (op.remove !== undefined) {
      const rm = lower(S.cleanList(op.remove, max));
      list = list.filter((w) => !rm.has(w.toLowerCase()));
    }
    if (op.add !== undefined) {
      const add = S.cleanList(op.add, max);
      if (!add.length && Array.isArray(op.add) && op.add.length) throw new HttpError(400, 'Not a valid word');
      const have = lower(list);
      for (const w of add) if (!have.has(w.toLowerCase())) list.push(w);
      if (list.length > max) throw new HttpError(400, 'The word list is full');
    }
    return list;
  };
  await P.mutateMeta(id, (meta) => {
    const s = settingsOf(meta);
    if (body.add !== undefined || body.remove !== undefined || body.set !== undefined) s.words = edit(s.words, body, S.MAX_WORDS);
    const ig = body.ignore;
    if (ig && typeof ig.path === 'string' && ig.path && ig.path.length <= 300 && !['__proto__', 'constructor', 'prototype'].includes(ig.path)) {
      if (!s.ignore[ig.path] && Object.keys(s.ignore).length >= S.MAX_IGNORE_PATHS) throw new HttpError(400, 'Too many files with ignored words');
      const list = edit(s.ignore[ig.path] || [], ig, S.MAX_IGNORE_WORDS);
      if (list.length) s.ignore[ig.path] = list;
      else delete s.ignore[ig.path];
    }
    meta.spell = s;
  });
  const meta = await P.readMeta(id);
  return { spell: settingsOf(meta) };
}

module.exports = { status, check, suggest, words, stop, missing, languageOf, MAX_TEXT };
