'use strict';
// Writing tools over the text files of one project: search, replace, word count, and rename/move with references.
// Pure helpers (texWords, findRefs, ...) are exported for tests; the project-bound functions use projects.js.
const fsp = require('fs').promises;
const path = require('path');
const { HttpError } = require('./util');
const P = require('./projects');

const TEXT_FILE = /\.(tex|bib|sty|cls|ltx|bbx|cbx|lbx|bst|txt|md|csv|tsv|dtx|ins|def|cfg|json)$/i;
const MAX_TEXT_BYTES = 4 * 1024 * 1024;
const MAX_HITS = 1000;
const MAX_LINE = 400; // characters of a line shown in a result

// ---------------------------------------------------------------- reading the project
/** Live text files [{rel, abs, size}]. Folders under lab/ hold generated results: skipped unless opts.includeLab. */
async function textFiles(id, opts = {}) {
  const out = [];
  for (const f of (await P.listFiles(id)).filter((x) => x.type === 'file')) {
    if (!TEXT_FILE.test(f.path) || f.size > MAX_TEXT_BYTES) continue;
    if (!P.isLive(f.path)) continue;
    if (!opts.includeLab && f.path.startsWith('lab/')) continue;
    if (opts.exts && !opts.exts.includes(path.posix.extname(f.path).slice(1).toLowerCase())) continue;
    out.push({ rel: f.path, abs: P.resolveFile(id, f.path).abs, size: f.size });
  }
  out.sort((a, b) => a.rel.localeCompare(b.rel, undefined, { numeric: true }));
  return out;
}

async function readUtf8(abs) {
  const buf = await fsp.readFile(abs);
  const s = buf.toString('utf8');
  return s.includes('�') ? null : s; // not UTF-8 text: never touched
}

// ---------------------------------------------------------------- search and replace
function buildRegex(q, { regex = false, caseSensitive = false, word = false } = {}) {
  q = String(q == null ? '' : q);
  if (!q) throw new HttpError(400, 'Nothing to search for');
  if (q.length > 500) throw new HttpError(400, 'The search text is too long');
  let src = regex ? q : q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  if (word) src = `(?<![\\p{L}\\p{N}_])(?:${src})(?![\\p{L}\\p{N}_])`;
  let re;
  try {
    re = new RegExp(src, 'gmu' + (caseSensitive ? '' : 'i'));
  } catch (e) {
    throw new HttpError(400, 'Invalid regular expression: ' + e.message);
  }
  if (new RegExp(src, 'u' + (caseSensitive ? '' : 'i')).test('')) throw new HttpError(400, 'The expression also matches empty text');
  return re;
}

/** Matches of re in text: [{line, col, len, text (the line, shortened)}]. */
function matchesIn(text, re, limit = Infinity) {
  const hits = [];
  const starts = [0];
  for (let i = text.indexOf('\n'); i >= 0; i = text.indexOf('\n', i + 1)) starts.push(i + 1);
  re.lastIndex = 0;
  let m;
  let li = 0;
  while ((m = re.exec(text)) && hits.length < limit) {
    if (!m[0]) {
      re.lastIndex++;
      continue;
    }
    while (li + 1 < starts.length && starts[li + 1] <= m.index) li++;
    const end = text.indexOf('\n', starts[li]);
    let line = text.slice(starts[li], end < 0 ? undefined : end).replace(/\r$/, '');
    let col = m.index - starts[li];
    if (line.length > MAX_LINE) {
      const from = Math.max(0, col - 80);
      line = (from ? '…' : '') + line.slice(from, from + MAX_LINE);
      col = col - from + (from ? 1 : 0);
    }
    hits.push({ line: li + 1, col: col + 1, len: m[0].length, text: line });
  }
  return hits;
}

/** Search the project. Returns {files: [{path, count, hits}], total, truncated}. */
async function search(id, opts = {}) {
  const re = buildRegex(opts.q, opts);
  const files = [];
  let total = 0;
  let truncated = false;
  for (const f of await textFiles(id, opts)) {
    const text = await readUtf8(f.abs);
    if (text == null) continue;
    const room = MAX_HITS - total;
    if (room <= 0) {
      truncated = true;
      break;
    }
    const hits = matchesIn(text, re, room + 1);
    if (!hits.length) continue;
    if (hits.length > room) {
      hits.length = room;
      truncated = true;
    }
    total += hits.length;
    files.push({ path: f.rel, count: hits.length, hits });
  }
  return { files, total, truncated };
}

const replaceText = (text, re, replacement, literal) => {
  re.lastIndex = 0;
  return literal ? text.replace(re, () => replacement) : text.replace(re, replacement);
};

/**
 * Replace in the project. Without opts.apply nothing is written: the answer lists files, counts and the first lines
 * with the version of each file. With opts.apply the files named in opts.files ([{path, base}]) are changed; a file whose
 * version is no longer the previewed one is skipped. Every changed file gets a history snapshot first.
 */
async function replaceAll(id, opts = {}) {
  const re = buildRegex(opts.q, opts);
  const replacement = String(opts.replacement == null ? '' : opts.replacement);
  const literal = !opts.regex;
  if (!opts.apply) {
    const files = [];
    let total = 0;
    for (const f of await textFiles(id, opts)) {
      const text = await readUtf8(f.abs);
      if (text == null) continue;
      const hits = matchesIn(text, re, 200);
      if (!hits.length) continue;
      const count = (text.match(re) || []).length;
      total += count;
      // the changed lines as before/after pairs (each line on its own: a replacement across lines is shown per line)
      const seen = new Set();
      const shown = [];
      for (const h of hits) {
        if (seen.has(h.line)) continue;
        seen.add(h.line);
        shown.push({ line: h.line, before: h.text, after: replaceText(h.text, re, replacement, literal) });
        if (shown.length >= 40) break;
      }
      files.push({ path: f.rel, count, base: await P.fileVersion(id, f.rel), hits: shown, more: Math.max(0, count - shown.length) });
    }
    return { files, total, applied: false };
  }
  const wanted = Array.isArray(opts.files) ? opts.files : [];
  const allowed = new Set((await textFiles(id, opts)).map((f) => f.rel));
  const changed = [];
  const skipped = [];
  for (const w of wanted) {
    const rel = String(w && w.path);
    if (!allowed.has(rel)) {
      skipped.push({ path: rel, reason: 'not-searched' });
      continue;
    }
    const { abs } = P.resolveFile(id, rel);
    const text = await readUtf8(abs);
    if (text == null) {
      skipped.push({ path: rel, reason: 'unreadable' });
      continue;
    }
    const count = (text.match(re) || []).length;
    if (!count) {
      skipped.push({ path: rel, reason: 'no-match' });
      continue;
    }
    try {
      await P.writeFile(id, rel, Buffer.from(replaceText(text, re, replacement, literal), 'utf8'), { base: w.base || null, snapshot: 'force' });
      changed.push({ path: rel, count });
    } catch (e) {
      if (e.status === 409) skipped.push({ path: rel, reason: 'changed' });
      else throw e;
    }
  }
  return { changed, skipped, applied: true };
}

// ---------------------------------------------------------------- LaTeX text helpers
/** Replace the part of each line after an unescaped % by spaces (same length, so positions stay valid). */
function maskComments(text) {
  return text.replace(/^.*$/gm, (line) => {
    for (let i = 0; i < line.length; i++) {
      if (line[i] === '\\') i++;
      else if (line[i] === '%') return line.slice(0, i) + ' '.repeat(line.length - i);
    }
    return line;
  });
}

// commands whose argument is not running text. ARGS1: one argument; ARGS2: two (the second may be text, as in \href)
const ARGS1 = 'cite\\w*|ref|eqref|autoref|cref|Cref|pageref|nameref|vref|label|includegraphics|includepdf|input|include|subfile|usepackage|usetikzlibrary|documentclass|bibliography|bibliographystyle|addbibresource|url|vspace|hspace|pagestyle|thispagestyle|graphicspath|lstinputlisting|verbatiminput|color|geometry|hypersetup|printbibliography|nocite|gls|Gls|acrshort|acrlong|acrfull|qty|unit';
const ARGS2 = 'setlength|setcounter|addtocounter|definecolor|newcommand|renewcommand|providecommand|newenvironment|renewenvironment|DeclareMathOperator|newtheorem|SI|num';
const HREF = 'href|textcolor|colorbox'; // first argument is not text, the second is: only the first is dropped
const ENV_DROP = 'equation|align|alignat|gather|multline|flalign|eqnarray|displaymath|math|verbatim|Verbatim|lstlisting|minted|tikzpicture|axis|thebibliography|comment|filecontents|split|array|cases|matrix|pmatrix|bmatrix';

/** Visible words of LaTeX source: comments, preamble, math, commands and the arguments of references are left out. */
function texWords(source, { stripPreamble = true } = {}) {
  let s = maskComments(String(source));
  if (stripPreamble) {
    const b = s.indexOf('\\begin{document}');
    if (b >= 0) s = s.slice(b + 16);
    const e = s.indexOf('\\end{document}');
    if (e >= 0) s = s.slice(0, e);
  }
  const envRe = new RegExp(`\\\\begin\\{(${ENV_DROP})\\*?\\}[\\s\\S]*?\\\\end\\{\\1\\*?\\}`, 'g');
  s = s.replace(envRe, ' ');
  s = s.replace(/\$\$[\s\S]*?\$\$/g, ' ').replace(/\\\[[\s\S]*?\\\]/g, ' ').replace(/\\\([\s\S]*?\\\)/g, ' ').replace(/(?<!\\)\$[^$]*?(?<!\\)\$/g, ' ');
  // commands whose arguments are not text (one or two braces after optional [..])
  const arg = '(?:\\[[^\\]]*\\]\\s*)*\\{[^{}]*\\}';
  s = s.replace(new RegExp(`\\\\(?:${ARGS1})\\*?\\s*${arg}`, 'g'), ' ');
  s = s.replace(new RegExp(`\\\\(?:${ARGS2})\\*?\\s*${arg}\\s*(?:${arg}|\\{[^{}]*\\})?`, 'g'), ' ');
  s = s.replace(new RegExp(`\\\\(?:${HREF})\\*?\\s*${arg}`, 'g'), ' ');
  s = s.replace(/\\(?:begin|end)\s*\{[^{}]*\}(?:\[[^\]]*\])?/g, ' ');
  s = s.replace(/\\[A-Za-z@]+\*?(?:\[[^\]]*\])?/g, ' ').replace(/\\./g, ' ').replace(/[{}~&^_#\\]/g, ' ');
  const m = s.match(/[\p{L}\p{N}]+(?:['’\-.][\p{L}\p{N}]+)*/gu);
  return m ? m.length : 0;
}

// ---------------------------------------------------------------- references between files
const REF_RE = /\\(input|include|subfile|includegraphics|includepdf|addbibresource|addglobalbib|bibliography|lstinputlisting|verbatiminput)(\*?)(\s*(?:\[[^\]]*\]\s*)*)\{([^{}]*)\}/g;
const KIND = { input: 'tex', include: 'tex', subfile: 'tex', includegraphics: 'graphic', includepdf: 'graphic', addbibresource: 'bib', addglobalbib: 'bib', bibliography: 'bib', lstinputlisting: 'any', verbatiminput: 'any' };
const KIND_EXT = { tex: ['.tex'], graphic: ['.pdf', '.png', '.jpg', '.jpeg', '.eps', '.svg', '.gif'], bib: ['.bib'], any: [] };

/** References in LaTeX source: [{cmd, kind, text (one name), offset (in source), index (of the group), group, line}]. */
function findRefs(source) {
  const masked = maskComments(String(source));
  const out = [];
  REF_RE.lastIndex = 0;
  let m;
  while ((m = REF_RE.exec(masked))) {
    const groupStart = m.index + m[0].length - m[4].length - 1; // position after "{"
    const line = masked.slice(0, m.index).split('\n').length;
    const names = KIND[m[1]] === 'bib' ? m[4].split(',') : [m[4]];
    let off = groupStart;
    for (const n of names) {
      const trimmed = n.trim();
      if (trimmed) out.push({ cmd: m[1], kind: KIND[m[1]], text: trimmed, offset: off + n.indexOf(trimmed), line });
      off += n.length + 1;
    }
  }
  return out;
}

/** The project file a reference names (as LaTeX finds it: from the project root, extension optional), or null. */
function resolveRef(kind, text, fileSet) {
  const t = text.replace(/^\.\//, '');
  if (fileSet.has(t)) return t;
  for (const ext of KIND_EXT[kind]) if (fileSet.has(t + ext)) return t + ext;
  return null;
}

/** The reference text after a file moved from `old` to `neu`, in the style of the old text (extension kept or left out). */
function rewriteRef(text, old, neu) {
  const lead = text.startsWith('./') ? './' : '';
  const body = text.slice(lead.length);
  if (body === old) return lead + neu;
  const ext = old.slice(body.length); // the part the author left out
  if (old.startsWith(body) && neu.toLowerCase().endsWith(ext.toLowerCase())) return lead + neu.slice(0, neu.length - ext.length);
  return lead + neu;
}

const mapMove = (from, to) => (rel) => (rel === from ? to : rel.startsWith(from + '/') ? to + rel.slice(from.length) : null);

/** Edits that keep references working when `from` moves to `to`: [{file, line, from, to, offset, length}]. */
async function planRename(id, from, to) {
  const a = P.resolveFile(id, from).rel;
  const b = P.resolveFile(id, to).rel;
  const map = mapMove(a, b);
  const all = (await P.listFiles(id)).filter((f) => f.type === 'file');
  const fileSet = new Set(all.map((f) => f.path));
  const edits = [];
  for (const f of await textFiles(id, { includeLab: true, exts: ['tex', 'sty', 'cls', 'ltx'] })) {
    const text = await readUtf8(f.abs);
    if (text == null) continue;
    for (const r of findRefs(text)) {
      const found = resolveRef(r.kind, r.text, fileSet);
      const neu = found && map(found);
      if (!neu) continue;
      const next = rewriteRef(r.text, found, neu);
      if (next !== r.text) edits.push({ file: f.rel, line: r.line, from: r.text, to: next, offset: r.offset, length: r.text.length });
    }
  }
  return edits;
}

/**
 * Rename or move a file or folder. opts.updateRefs also rewrites \input, \include, \includegraphics and bibliography
 * paths in the other files; opts.dryRun only returns what would change. Returns {path, changes, updated, skipped}.
 */
async function renameWithRefs(id, from, to, opts = {}) {
  const edits = opts.updateRefs || opts.dryRun ? await planRename(id, from, to) : [];
  if (opts.dryRun) {
    P.resolveFile(id, to);
    return { dryRun: true, changes: edits.map(({ file, line, from: f, to: t }) => ({ file, line, from: f, to: t })) };
  }
  const a = P.resolveFile(id, from).rel;
  const map = mapMove(a, P.resolveFile(id, to).rel);
  const versions = new Map();
  for (const e of edits) if (!versions.has(e.file)) versions.set(e.file, await P.fileVersion(id, e.file));
  const newPath = await P.renamePath(id, from, to);
  const updated = [];
  const skipped = [];
  const byFile = new Map();
  for (const e of edits) (byFile.get(e.file) || byFile.set(e.file, []).get(e.file)).push(e);
  for (const [file, list] of byFile) {
    const where = map(file) || file; // the file itself may have moved
    try {
      const { abs } = P.resolveFile(id, where);
      let text = await readUtf8(abs);
      if (text == null) throw Object.assign(new Error('unreadable'), { status: 409 });
      let n = 0;
      for (const e of list.sort((x, y) => y.offset - x.offset)) {
        if (text.substr(e.offset, e.length) !== e.from) continue; // changed meanwhile: left alone
        text = text.slice(0, e.offset) + e.to + text.slice(e.offset + e.length);
        n++;
      }
      if (n) {
        // the version check only applies to a file that did not move (its stat changed with the move)
        await P.writeFile(id, where, Buffer.from(text, 'utf8'), { base: where === file ? versions.get(file) : null, snapshot: 'force' });
        updated.push({ file: where, count: n });
      }
    } catch (e) {
      if (e.status === 409 || e.code === 'ENOENT') skipped.push({ file: where, reason: 'changed' });
      else throw e;
    }
  }
  return { path: newPath, updated, skipped };
}

// ---------------------------------------------------------------- word count
/** Words per file and for the project. The total follows \input/\include from the main file; without a main file
 *  tree every .tex file outside lab/ counts. */
async function wordCount(id) {
  const meta = await P.readMeta(id);
  const files = await textFiles(id, { includeLab: true, exts: ['tex'] });
  const fileSet = new Set(files.map((f) => f.rel));
  const texts = new Map();
  for (const f of files) {
    const t = await readUtf8(f.abs);
    if (t != null) texts.set(f.rel, t);
  }
  const tree = new Set();
  const walkTree = (rel) => {
    if (tree.has(rel) || !texts.has(rel)) return;
    tree.add(rel);
    for (const r of findRefs(texts.get(rel))) if (r.kind === 'tex') walkTree(resolveRef('tex', r.text, fileSet));
  };
  if (texts.has(meta.mainFile)) walkTree(meta.mainFile);
  const inTree = (rel) => (tree.size ? tree.has(rel) : !rel.startsWith('lab/'));
  const out = [];
  let total = 0;
  for (const [rel, text] of texts) {
    const words = texWords(text);
    const counted = inTree(rel);
    if (counted) total += words;
    out.push({ path: rel, words, counted });
  }
  return { total, files: out, followsMain: tree.size > 0 };
}

module.exports = { search, replaceAll, planRename, renameWithRefs, wordCount, texWords, findRefs, resolveRef, rewriteRef, buildRegex, matchesIn, maskComments, textFiles };
