'use strict';
// Spell check worker (worker_threads). Loads nspell and one dictionary per language on first use, checks and suggests.
// Runs off the hub's main thread because German with nspell takes seconds to load and a lot of memory.
// Messages in:  { id, op: 'check'|'suggest'|'info', ... }   out: { id, ok, ... } (see server/spell.js)
const { parentPort, workerData } = require('worker_threads');
const fs = require('fs');
const path = require('path');
const scan = require('./spellscan');

const NM = workerData.nodeModules;
const DICT_PKG = { de: 'dictionary-de', en: 'dictionary-en' };
const loaded = {}; // lang -> { sp, loadMs, heapMb, rssMb }
const cache = { de: new Map(), en: new Map() }; // word -> boolean (dictionary verdict only)
const CACHE_MAX = 60000;
// Words of the materials and lab vocabulary that the general dictionaries miss. Lower case; used for any language.
const TECH = new Set(('petch ferrit perlit martensit bainit zementit ledeburit extensometer traverse traversen elastomer elastomere elastomeren ' +
  'thermoplast thermoplaste duromer duromere polyamid polycarbonat polypropylen polystyrol polyvinylchlorid polyethylen polyimid ' +
  'duktilität duktil kaltverfestigung kerbschlagbiegeversuch kerbschlagbiegeversuche vickers brinell rockwell charpy izod ' +
  'röntgendiffraktometrie diffraktometrie thermogravimetrie thermogravimetrisch thermogravimetrische thermogravimetrischen ' +
  'spektroskopie spektrometer spektren folio lab ftir tga dsc xrd gum extensometers fractography stress-strain ' +
  'dehnrate streckgrenze zugprobe zugproben probekörper kraftaufnehmer tiefpassfilter polymer polymere kristallinität ' +
  'hochpassfilter bruchdehnung gleichmaßdehnung einschnürung versetzungsdichte').split(' '));
const LINKS =['', 's', 'es', 'n', 'en', 'e', 'er', 'ns', 'ens'];

function missingFor(lang) {
  const out = [];
  if (!fs.existsSync(path.join(NM, 'nspell', 'package.json'))) out.push('nspell');
  const pkg = DICT_PKG[lang];
  for (const f of ['index.aff', 'index.dic']) if (!fs.existsSync(path.join(NM, pkg, f))) return out.concat(pkg);
  return out;
}

/** The German dictionary lists many everyday words twice: as a word ("gehen/DIVXW") and as a compound part with the flag
 *  `o` ("gehen/Sozm", ONLYINCOMPOUND). nspell keeps only one of the two, so "gehen", "gut", "stehen" and "wirken" came out
 *  as unknown. Where a word also has a line without `o`, the `o` line is dropped. */
function withoutCompoundOnlyTwins(text) {
  const lines = text.split(/\r?\n/);
  const split = (l) => {
    const i = l.indexOf('/');
    return i < 0 ? [l, ''] : [l.slice(0, i), l.slice(i + 1)];
  };
  const plain = new Set();
  for (let k = 1; k < lines.length; k++) {
    const [w, f] = split(lines[k]);
    if (w && !f.includes('o')) plain.add(w);
  }
  const out = [''];
  for (let k = 1; k < lines.length; k++) {
    const [w, f] = split(lines[k]);
    if (w && f.includes('o') && plain.has(w)) continue;
    out.push(lines[k]);
  }
  out[0] = String(out.length - 1);
  return Buffer.from(out.join('\n'), 'utf8');
}

function load(lang) {
  if (loaded[lang]) return loaded[lang];
  const miss = missingFor(lang);
  if (miss.length) throw Object.assign(new Error('Missing: ' + miss.join(', ')), { missing: miss });
  const t0 = process.hrtime.bigint();
  const rss0 = process.memoryUsage().rss;
  const heap0 = process.memoryUsage().heapUsed;
  const nspell = require(path.join(NM, 'nspell'));
  const dir = path.join(NM, DICT_PKG[lang]);
  let dic = fs.readFileSync(path.join(dir, 'index.dic'));
  if (lang === 'de') dic = withoutCompoundOnlyTwins(dic.toString('utf8'));
  const sp = nspell(fs.readFileSync(path.join(dir, 'index.aff')), dic);
  const m = process.memoryUsage();
  loaded[lang] = {
    sp,
    loadMs: Math.round(Number(process.hrtime.bigint() - t0) / 1e6),
    heapMb: Math.round((m.heapUsed - heap0) / 1048576),
    rssMb: Math.round((m.rss - rss0) / 1048576),
  };
  return loaded[lang];
}

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

/** German closed compounds: accepted when every part is a known word, with a linking element (s, es, n, en, e, er)
 *  between parts. Parts are at least 3 letters, at most 4 parts. nspell does not do this itself (only partly). */
function germanCompound(sp, word) {
  if (word.length < 7 || word.length > 48) return false;
  const memo = new Map();
  // a part may be a stem that only has a linking e in the dictionary (Kerb|e, Traverse)
  const one = (p) => sp.correct(p) || TECH.has(p.toLowerCase()) || (p.length >= 4 && (sp.correct(p + 'e') || sp.correct(cap(p) + 'e')));
  const known = (p, first) => (first ? one(p) || sp.correct(cap(p)) : sp.correct(cap(p)) || one(p));
  function rec(start, depth) {
    const key = start * 8 + depth;
    if (memo.has(key)) return memo.get(key);
    let ok = false;
    const rest = word.length - start;
    if (depth > 0 && rest >= 3 && known(word.slice(start), false)) ok = true; // last part
    if (!ok && depth < 3) {
      for (let len = 3; len <= rest - 3 && !ok; len++) {
        const part = word.slice(start, start + len);
        if (!known(part, depth === 0)) continue;
        for (const link of LINKS) {
          const next = start + len + link.length;
          if (link && word.slice(start + len, next) !== link) continue;
          if (word.length - next >= 3 && rec(next, depth + 1)) {
            ok = true;
            break;
          }
        }
      }
    }
    memo.set(key, ok);
    return ok;
  }
  return rec(0, 0);
}

/** Swiss spelling has no sharp s: "Fliessgrenze", "anschliessend". Known when the German form with the sharp s is
 *  (every "ss" replaced, or one at a time, or the whole word as a compound). */
function swissKnown(sp, word) {
  const ok = (w) => sp.correct(w) || sp.correct(cap(w)) || TECH.has(w.toLowerCase());
  const all = word.replace(/ss/gi, (m) => (m === 'SS' ? 'SS' : 'ß'));
  if (ok(all)) return true;
  let i = word.search(/ss/i);
  while (i >= 0) {
    if (ok(word.slice(0, i) + 'ß' + word.slice(i + 2))) return true;
    const j = word.slice(i + 2).search(/ss/i);
    i = j < 0 ? -1 : i + 2 + j;
  }
  return germanCompound(sp, all);
}

function partKnown(lang, sp, part) {
  if (scan.skipPart(part)) return true;
  if (sp.correct(part) || TECH.has(part.toLowerCase())) return true;
  if (lang === 'de') return germanCompound(sp, part) || (/ss/i.test(part) && swissKnown(sp, part));
  return false;
}

/** Dictionary verdict for one normalised word (cached). Hyphenated words are known when every part is. */
function wordKnown(lang, sp, word) {
  const c = cache[lang];
  const hit = c.get(word);
  if (hit !== undefined) return hit;
  let ok = sp.correct(word) || TECH.has(word.toLowerCase());
  if (!ok && lang === 'de' && /ss/i.test(word)) ok = swissKnown(sp, word);
  if (!ok && /'s$/i.test(word)) ok = sp.correct(word.slice(0, -2));
  if (!ok && word.includes('-')) {
    const parts = word.split('-').filter(Boolean);
    ok = parts.length > 0 && parts.every((p) => partKnown(lang, sp, p));
  } else if (!ok) ok = partKnown(lang, sp, word);
  if (c.size >= CACHE_MAX) c.clear();
  c.set(word, ok);
  return ok;
}

function check(msg) {
  const lang = msg.lang === 'de' ? 'de' : 'en';
  const t0 = Date.now();
  const L = load(lang);
  const personal = new Set((msg.personal || []).map((w) => w.toLowerCase()));
  const ignore = new Set((msg.ignore || []).map((w) => w.toLowerCase()));
  const budget = msg.budgetMs || 8000;
  const maxWords = msg.maxWords || 20000;
  const tokens = scan.scan(String(msg.text || ''), { lang });
  const issues = [];
  let checked = 0;
  let truncated = false;
  const seen = new Map(); // verdict of this request, by word
  for (const t of tokens) {
    let bad = seen.get(t.word);
    if (bad === undefined) {
      if (checked >= maxWords || Date.now() - t0 > budget) {
        truncated = true;
        break;
      }
      checked++;
      const lower = t.word.toLowerCase();
      bad = !(personal.has(lower) || ignore.has(lower) || wordKnown(lang, L.sp, t.word));
      seen.set(t.word, bad);
    }
    if (bad) issues.push({ from: t.from, to: t.to, word: t.word });
  }
  return { lang, issues, truncated, tokens: tokens.length, checked, ms: Date.now() - t0, loadMs: L.loadMs };
}

function suggest(msg) {
  const lang = msg.lang === 'de' ? 'de' : 'en';
  const t0 = Date.now();
  const L = load(lang);
  const budget = msg.budgetMs || 2500;
  const out = {};
  let truncated = false;
  for (const w of (msg.words || []).slice(0, msg.maxWords || 5)) {
    if (Date.now() - t0 > budget) {
      truncated = true;
      break;
    }
    let s = [];
    try {
      s = L.sp.suggest(w).slice(0, msg.limit || 6);
    } catch {
      /* a word nspell cannot handle gets no suggestions */
    }
    out[w] = s;
  }
  return { lang, suggestions: out, truncated, ms: Date.now() - t0 };
}

function info() {
  const m = process.memoryUsage();
  return {
    loaded: Object.fromEntries(Object.entries(loaded).map(([k, v]) => [k, { loadMs: v.loadMs, heapMb: v.heapMb, rssMb: v.rssMb }])),
    heapMb: Math.round(m.heapUsed / 1048576),
    rssMb: Math.round(m.rss / 1048576),
    cached: { de: cache.de.size, en: cache.en.size },
  };
}

parentPort.on('message', (msg) => {
  try {
    const r = msg.op === 'check' ? check(msg) : msg.op === 'suggest' ? suggest(msg) : msg.op === 'info' ? info() : null;
    if (!r) throw new Error('Unknown operation');
    parentPort.postMessage({ id: msg.id, ok: true, ...r });
  } catch (e) {
    parentPort.postMessage({ id: msg.id, ok: false, error: e.message, missing: e.missing });
  }
});
