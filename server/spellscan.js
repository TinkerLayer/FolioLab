'use strict';
// Spell check, the part that knows LaTeX (pure functions: no dictionary, no files, no worker).
//
//   scan(text, { lang })     -> [{ from, to, word }]  the prose words of a LaTeX source, with offsets into `text`.
//                               `word` is normalised (\"a and "a become ä, \ss becomes ß, ' and - kept inside).
//   detectLanguage(source)   -> { lang, source, supported }  from babel / polyglossia / documentclass options, else a
//                               stop-word count
//   cleanSpell(x)            -> the project's spell settings as stored in meta.json ({ lang, words, ignore })
//   renameIgnore(spell,a,b)  -> the same with per-file ignore lists moved when a file or folder is renamed
//
// What is not checked: comments, maths (inline, display, equation-like environments), verbatim-like environments,
// the arguments of commands that carry no prose (\cite, \ref, \label, \includegraphics, \input, \usepackage, \begin{...}
// names, column specs, author names, urls ...), numbers, units, identifiers with digits or underscores, acronyms and
// words with more than one capital letter (MPa, FTIR, camelCase). The text arguments of \section, \caption, \emph,
// \textbf, \footnote and similar are checked. A command this table does not know is treated as carrying no prose:
// its immediate {..} and [..] groups are skipped (quiet by default; a user macro that wraps text is not checked).

// ------------------------------------------------------------------ tables
// Environments whose whole content is skipped (code, maths, drawings, bibliography, other languages).
const SKIP_ENVS = new Set([
  'verbatim', 'Verbatim', 'BVerbatim', 'LVerbatim', 'lstlisting', 'minted', 'alltt', 'comment', 'filecontents', 'tabbing',
  'equation', 'align', 'alignat', 'flalign', 'gather', 'multline', 'eqnarray', 'displaymath', 'math', 'dmath', 'IEEEeqnarray',
  'tikzpicture', 'pgfpicture', 'axis', 'semilogxaxis', 'semilogyaxis', 'loglogaxis', 'forest', 'circuitikz',
  'thebibliography', 'otherlanguage', 'chemfig', 'schemestart',
]);
// Mandatory {..} arguments that follow \begin{env} (after an optional [..]) and carry no prose
const ENV_ARGS = {
  tabular: 1, 'tabular*': 2, tabularx: 2, tabulary: 2, longtable: 1, array: 1, minipage: 1, multicols: 1, wrapfigure: 2, wraptable: 2,
};
const LETTER_CMDS = new Set(['ss', 'ae', 'AE', 'oe', 'OE', 'aa', 'AA', 'o', 'O', 'l', 'L', 'i', 'j']);
// Commands with arguments. o = optional [..] skipped, x = mandatory {..} skipped, T = prose follows (checked; the scan
// simply continues inside the group). A command not listed here skips its immediate groups.
const SPEC = {
  part: 'oT', chapter: 'oT', section: 'oT', subsection: 'oT', subsubsection: 'oT', paragraph: 'oT', subparagraph: 'oT',
  caption: 'oT', subcaption: 'oT', captionof: 'xoT', title: 'oT', subtitle: 'T', keywords: 'T', footnote: 'oT', footnotetext: 'oT',
  marginpar: 'oT', emph: 'T', textbf: 'T', textit: 'T', textsc: 'T', textsl: 'T', textrm: 'T', textsf: 'T', textup: 'T', underline: 'T',
  uline: 'T', mbox: 'T', fbox: 'T', centerline: 'T', enquote: 'T', item: 'T', textcolor: 'xT', colorbox: 'xT', href: 'xT',
  hyperref: 'oT', multicolumn: 'xxT', multirow: 'xxoT', parbox: 'oxT', foreignlanguage: 'xx', texttt: 'x',
  author: 'ox', date: 'x', thanks: 'x', institute: 'ox', address: 'x', email: 'x', affil: 'ox', orcid: 'x',
};
const UNITS = new Set([
  'mm', 'cm', 'km', 'nm', 'um', 'pm', 'mg', 'kg', 'ml', 'dl', 'mol', 'mmol', 'min', 'sec', 'hz', 'rpm', 'dpi', 'px', 'pt', 'em',
  'ex', 'ppm', 'rad', 'deg', 'bar', 'mbar', 'kpa', 'mpa', 'gpa', 'wt', 'vol', 'tex', 'bib', 'pdf', 'csv', 'png', 'jpg', 'etc',
]);

// ------------------------------------------------------------------ masking
function skipGroup(text, p, open, close, limit) {
  let depth = 0;
  const end = Math.min(text.length, p + limit);
  for (let i = p; i < end; i++) {
    const c = text[i];
    if (c === '\\') i++;
    else if (c === open) depth++;
    else if (c === close && --depth === 0) return i + 1;
  }
  return -1;
}

/** Blank-line test: is there only whitespace between `i` and the next newline, followed by another newline? */
function blankLineAt(text, i) {
  if (text[i] !== '\n') return false;
  let j = i + 1;
  while (j < text.length && (text[j] === ' ' || text[j] === '\t' || text[j] === '\r')) j++;
  return text[j] === '\n';
}

function closingMath(text, from, delim) {
  for (let j = from; j < text.length; j++) {
    const c = text[j];
    if (c === '\\') j++;
    else if (c === '\n' && blankLineAt(text, j)) return -1;
    else if (text.startsWith(delim, j)) return j;
  }
  return -1;
}

/** One byte per character of `text`: 1 where the character is not prose. */
function skipMap(text) {
  const n = text.length;
  const skip = new Uint8Array(n);
  const mark = (a, b) => skip.fill(1, a, Math.min(b, n));
  const ws = (p) => {
    let q = p;
    while (q < n && (text[q] === ' ' || text[q] === '\t')) q++;
    if (text[q] === '\n') {
      q++;
      while (q < n && (text[q] === ' ' || text[q] === '\t')) q++;
      if (text[q] === '\n') return p; // a blank line ends the command
    }
    return q;
  };

  function command(i) {
    const j = i + 1;
    if (j >= n) return n;
    const ch = text[j];
    if (!/[A-Za-z@]/.test(ch)) {
      if (ch === '(' || ch === '[') {
        const close = text.indexOf(ch === '(' ? '\\)' : '\\]', j);
        const e = close < 0 ? j + 1 : close + 2;
        mark(i, e);
        return e;
      }
      if (ch === '-') return j + 1; // \- discretionary hyphen: part of the word
      if (/["'`^~]/.test(ch) && /[A-Za-z{]/.test(text[j + 1] || '')) return j + 1; // \"a: part of the word
      mark(i, j + 1);
      if (ch === '\\') {
        let k = j + 1;
        if (text[k] === '*') k++;
        if (text[k] === '[') {
          const e = skipGroup(text, k, '[', ']', 40);
          if (e > 0) {
            mark(k, e);
            k = e;
          }
        }
        return k;
      }
      return j + 1;
    }
    let k = j;
    while (k < n && /[A-Za-z@]/.test(text[k])) k++;
    const bare = text.slice(j, k);
    if (LETTER_CMDS.has(bare)) return k; // \ss, \ae ... stay in the word
    if (text[k] === '*') k++;
    const name = text.slice(j, k).replace(/\*$/, '');
    mark(i, k);

    if (name === 'verb' || name === 'lstinline' || name === 'mintinline') {
      let p = k;
      if (name === 'mintinline' && text[p] === '{') {
        const e = skipGroup(text, p, '{', '}', 200);
        if (e > 0) p = e;
      }
      const d = text[p];
      if (!d || /\s/.test(d)) return p;
      const e = text.indexOf(d, p + 1);
      const eol = text.indexOf('\n', p + 1);
      const stop = e > 0 && (eol < 0 || e < eol) ? e + 1 : eol < 0 ? n : eol;
      mark(p, stop);
      return stop;
    }

    if (name === 'begin' || name === 'end') {
      const m = /^\s*\{([^{}\n]*)\}/.exec(text.slice(k, k + 100));
      if (!m) return k;
      const envName = m[1];
      const argEnd = k + m[0].length;
      mark(k, argEnd);
      if (name === 'end') {
        if (envName === 'document') {
          mark(argEnd, n);
          return n;
        }
        return argEnd;
      }
      const base = envName.replace(/\*$/, '');
      if (SKIP_ENVS.has(base) || SKIP_ENVS.has(envName)) {
        const endTok = `\\end{${envName}}`;
        const e = text.indexOf(endTok, argEnd);
        const stop = e < 0 ? n : e + endTok.length;
        mark(argEnd, stop);
        return stop;
      }
      let p = argEnd;
      for (let guard = 0; guard < 4 && text[p] === '['; guard++) {
        const e = skipGroup(text, p, '[', ']', 2000);
        if (e < 0) break;
        mark(p, e);
        p = e;
      }
      for (let a = ENV_ARGS[envName] || ENV_ARGS[base] || 0; a > 0 && text[p] === '{'; a--) {
        const e = skipGroup(text, p, '{', '}', 2000);
        if (e < 0) break;
        mark(p, e);
        p = e;
      }
      return p;
    }

    const spec = SPEC[name];
    if (spec !== undefined) {
      let p = k;
      for (const s of spec) {
        p = ws(p);
        if (s === 'T') return p;
        if (s === 'o') {
          if (text[p] !== '[') continue;
          const e = skipGroup(text, p, '[', ']', 2000);
          if (e < 0) return p;
          mark(p, e);
          p = e;
        } else {
          if (text[p] !== '{') return p;
          const e = skipGroup(text, p, '{', '}', 20000);
          if (e < 0) return p;
          mark(p, e);
          p = e;
        }
      }
      return p;
    }

    // unknown command: its immediate groups carry no prose
    let p = k;
    for (;;) {
      const c = text[p];
      if (c !== '{' && c !== '[') break;
      const e = c === '{' ? skipGroup(text, p, '{', '}', 20000) : skipGroup(text, p, '[', ']', 2000);
      if (e < 0) break;
      mark(p, e);
      p = e;
    }
    return p;
  }

  let i = 0;
  while (i < n) {
    const c = text[i];
    if (c === '%') {
      let e = text.indexOf('\n', i);
      if (e < 0) e = n;
      mark(i, e);
      i = e;
    } else if (c === '$') {
      const delim = text[i + 1] === '$' ? '$$' : '$';
      const close = closingMath(text, i + delim.length, delim);
      if (close < 0) i++;
      else {
        mark(i, close + delim.length);
        i = close + delim.length;
      }
    } else if (c === '\\') {
      i = command(i);
    } else i++;
  }
  return skip;
}

// ------------------------------------------------------------------ words
const ACCENT_MARK = { '"': '̈', "'": '́', '`': '̀', '^': '̂', '~': '̃' };
const LETTER_MAP = { ss: 'ß', ae: 'æ', AE: 'Æ', oe: 'œ', OE: 'Œ', aa: 'å', AA: 'Å', o: 'ø', O: 'Ø', l: 'ł', L: 'Ł', i: 'i', j: 'j' };
const R_ACC = String.raw`\\["'` + '`' + String.raw`^~](?:[A-Za-z]|\{[A-Za-z]\})`;
const R_CMD = String.raw`\\(?:ss|ae|AE|oe|OE|aa|AA|o|O|l|L|i|j)(?![A-Za-z@])(?:\{\}|[ \t](?=\p{L}))?`;
const R_BRACED = String.raw`\{(?:` + R_ACC + '|' + R_CMD + String.raw`)\}`;
const wordRe = (de) => {
  const unit = `(?:${R_BRACED}|${R_ACC}|${R_CMD}${de ? '|"[aouAOUsS]' : ''}|[\\p{L}\\p{M}\\p{N}_])`;
  const join = `(?:['’‐-]|\\\\-${de ? '|"[-"|=]' : ''})`;
  return new RegExp(`${unit}+(?:${join}${unit}+)*`, 'gu');
};
const RE_WORD = { de: wordRe(true), en: wordRe(false) };

function normalise(raw) {
  return raw
    .replace(/"-|"=/g, '-')
    .replace(/""|"\||\\-/g, '')
    .replace(/\{?\\(["'`^~])\{?([A-Za-z])\}?\}?/g, (_, a, l) => l + ACCENT_MARK[a])
    .replace(/\{?\\(ss|ae|AE|oe|OE|aa|AA|o|O|l|L|i|j)(?:\{\}|[ \t])?\}?/g, (_, c) => LETTER_MAP[c])
    .replace(/"([aouAOUsS])/g, (_, l) => (l === 's' ? 'ß' : l === 'S' ? 'SS' : l + '̈'))
    .replace(/[’‐]/g, (m) => (m === '’' ? "'" : '-'))
    .normalize('NFC');
}

function scan(text, { lang = 'en' } = {}) {
  const skip = skipMap(text);
  const parts = [];
  let last = 0;
  for (let i = 0; i <= text.length; i++) {
    if (i === text.length || (skip[i] === 1) !== (skip[last] === 1)) {
      parts.push(skip[last] === 1 ? ' '.repeat(i - last) : text.slice(last, i));
      last = i;
    }
  }
  // urls, e-mail addresses
  const masked = parts.join('').replace(/(?:https?:\/\/|www\.)\S+|\S+@\S+\.\S+/g, (m) => ' '.repeat(m.length));
  const re = RE_WORD[lang === 'de' ? 'de' : 'en'];
  re.lastIndex = 0;
  const out = [];
  let m;
  while ((m = re.exec(masked))) {
    const word = normalise(m[0]);
    if (/[\p{N}_]/u.test(word)) continue; // numbers, identifiers
    out.push({ from: m.index, to: m.index + m[0].length, word });
  }
  return out;
}

/** True when this part of a word is not worth checking: a single letter, a unit, an acronym or camelCase. */
function skipPart(part) {
  if (part.length < 2) return true;
  if (UNITS.has(part.toLowerCase())) return true;
  const upper = part.match(/\p{Lu}/gu);
  return !!upper && upper.length >= 2;
}

// ------------------------------------------------------------------ language
const LANG_NAMES = {
  de: ['german', 'ngerman', 'germanb', 'austrian', 'naustrian', 'swissgerman', 'nswissgerman', 'deutsch', 'de', 'de-ch', 'de-de', 'de-at'],
  en: ['english', 'american', 'british', 'usenglish', 'ukenglish', 'australian', 'canadian', 'newzealand', 'en', 'en-gb', 'en-us'],
  fr: ['french', 'francais', 'frenchb', 'acadian'], es: ['spanish'], it: ['italian'], pt: ['portuguese', 'brazilian', 'portuges'],
  nl: ['dutch'], pl: ['polish'], cs: ['czech'], sv: ['swedish'], da: ['danish'], nb: ['norsk', 'norwegian'], fi: ['finnish'],
};
const NAME_TO_CODE = {};
for (const [code, names] of Object.entries(LANG_NAMES)) for (const n of names) NAME_TO_CODE[n] = code;
const SUPPORTED = ['de', 'en'];

const DE_STOP = ['der', 'die', 'das', 'und', 'ist', 'nicht', 'mit', 'ein', 'eine', 'zu', 'von', 'auf', 'für', 'im', 'den', 'dem', 'des', 'wird', 'sich', 'als'];
const EN_STOP = ['the', 'and', 'is', 'of', 'to', 'in', 'that', 'with', 'for', 'are', 'was', 'this', 'which', 'from', 'by', 'be'];

/** Document language of a LaTeX source: babel, polyglossia, class options, then a stop-word count. */
function detectLanguage(source) {
  const src = String(source || '').replace(/(^|[^\\])%.*$/gm, '$1');
  const found = (code, from) => ({ lang: code, source: from, supported: SUPPORTED.includes(code) });
  const pick = (opts) => {
    let main = null;
    let last = null;
    for (const raw of opts.split(',')) {
      const o = raw.trim().toLowerCase();
      const kv = /^main\s*=\s*([\w-]+)$/.exec(o);
      if (kv && NAME_TO_CODE[kv[1]]) main = NAME_TO_CODE[kv[1]];
      else if (NAME_TO_CODE[o]) last = NAME_TO_CODE[o]; // babel: the last language is the main one
    }
    return main || last;
  };
  let m;
  const babel = /\\usepackage\s*\[([^\]]*)\]\s*\{[^}]*\bbabel\b[^}]*\}/g;
  while ((m = babel.exec(src))) {
    const c = pick(m[1]);
    if (c) return found(c, 'babel');
  }
  const poly = /\\set(?:main|default)language\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}/.exec(src);
  if (poly && NAME_TO_CODE[poly[1].trim().toLowerCase()]) return found(NAME_TO_CODE[poly[1].trim().toLowerCase()], 'polyglossia');
  const cls = /\\documentclass\s*\[([^\]]*)\]/.exec(src);
  if (cls) {
    const c = pick(cls[1]);
    if (c) return found(c, 'documentclass');
  }
  const pk = /\\usepackage\s*(?:\[[^\]]*\])?\s*\{\s*(n?german|germanb|austrian|naustrian)\s*\}/.exec(src);
  if (pk) return found('de', 'babel');
  const words = src.toLowerCase().match(/[\p{L}]+/gu) || [];
  let de = 0;
  let en = 0;
  const deSet = new Set(DE_STOP);
  const enSet = new Set(EN_STOP);
  for (const w of words) {
    if (deSet.has(w)) de++;
    if (enSet.has(w)) en++;
  }
  if (de + en >= 8) return found(de > en ? 'de' : 'en', 'text');
  return found('en', 'default');
}

// ------------------------------------------------------------------ stored settings (meta.json "spell")
const MAX_WORDS = 5000;
const MAX_IGNORE_PATHS = 200;
const MAX_IGNORE_WORDS = 1000;
const WORD_OK = /^[\p{L}\p{M}][\p{L}\p{M}'-]{0,63}$/u;

function cleanWord(w) {
  if (typeof w !== 'string') return null;
  const s = w.trim().replace(/’/g, "'").normalize('NFC');
  return WORD_OK.test(s) ? s : null;
}
function cleanList(list, max) {
  const seen = new Set();
  const out = [];
  for (const w of Array.isArray(list) ? list : []) {
    const c = cleanWord(w);
    if (!c || seen.has(c.toLowerCase())) continue;
    seen.add(c.toLowerCase());
    out.push(c);
    if (out.length >= max) break;
  }
  return out;
}
/** Settings as stored: { lang: 'auto'|'de'|'en', words: [...], ignore: { 'path.tex': [...] } }. undefined for garbage. */
function cleanSpell(x) {
  if (!x || typeof x !== 'object' || Array.isArray(x)) return undefined;
  const out = { lang: ['de', 'en'].includes(x.lang) ? x.lang : 'auto', words: cleanList(x.words, MAX_WORDS), ignore: {} };
  let paths = 0;
  if (x.ignore && typeof x.ignore === 'object') {
    for (const [p, list] of Object.entries(x.ignore)) {
      if (paths >= MAX_IGNORE_PATHS) break;
      if (typeof p !== 'string' || !p || p.length > 300 || ['__proto__', 'constructor', 'prototype'].includes(p)) continue;
      const l = cleanList(list, MAX_IGNORE_WORDS);
      if (l.length) {
        out.ignore[p] = l;
        paths++;
      }
    }
  }
  return out;
}
function renameIgnore(spell, from, to) {
  if (!spell || !spell.ignore) return spell;
  const ignore = {};
  for (const [p, list] of Object.entries(spell.ignore)) {
    if (p === from) ignore[to] = list;
    else if (p.startsWith(from + '/')) ignore[to + p.slice(from.length)] = list;
    else ignore[p] = list;
  }
  return { ...spell, ignore };
}

module.exports = {
  scan, skipPart, normalise, detectLanguage, cleanSpell, cleanWord, cleanList, renameIgnore,
  MAX_WORDS, MAX_IGNORE_PATHS, MAX_IGNORE_WORDS, SUPPORTED, NAME_TO_CODE,
};
