'use strict';
// Checks of the writing tools (no server, temporary folders only): project-wide search and replace, word count,
// rename with references, ZIP backup with settings, file history restore.   node tools/test_hub_tools.js
const assert = require('node:assert/strict');
const os = require('node:os');
const path = require('node:path');
const fs = require('node:fs');

const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'folio-hub-tools-'));
process.env.FOLIO_PROJECTS_DIR = path.join(TMP, 'projects');
process.env.FOLIO_SUITE_DIR = path.join(TMP, 'projects', '_suite');
process.env.LAB_OUTPUTS = path.join(TMP, 'out');

const P = require('../server/projects');
const T = require('../server/projecttools');
const { readZip } = require('../server/zip');

let ok = 0;
const check = (name) => {
  ok++;
  console.log('ok  ' + name);
};
const put = (id, rel, text) => P.writeFile(id, rel, Buffer.from(text, 'utf8'));
const read = (id, rel) => fs.readFileSync(P.resolveFile(id, rel).abs, 'utf8');

function pure() {
  // word count: commands, comments, math, citations and the preamble are not words
  assert.equal(T.texWords('Das ist ein \\textbf{kurzer} Satz% comment here\n$x^2$ mit \\cite{a}.'), 6);
  assert.equal(T.texWords('\\documentclass{article}\n\\usepackage{amsmath}\n\\begin{document}\nOne two three.\n\\end{document}'), 3);
  assert.equal(T.texWords('a \\begin{equation} x = y + z \\end{equation} b \\[ q \\] c \\% d'), 4);
  assert.equal(T.texWords('See Fig.~\\ref{fig:a} and \\includegraphics[width=3cm]{pics/a} well-known e.g. 3.14 values'), 7);
  assert.equal(T.texWords('\\section{Einführung}\nÜber Größe und Maß'), 5);
  assert.equal(T.texWords('50\\% of it'), 3);
  assert.equal(T.texWords('\\vspace{1.5cm}\n{\\Large Untertitel\\par}'), 1); // a following group is text, not a second argument
  assert.equal(T.texWords('\\href{http://x.org}{link text} and \\textcolor{red}{red words}'), 5);
  assert.equal(T.texWords('\\setlength{\\parindent}{0pt} after'), 1);
  check('word count ignores commands, comments, math, references and the preamble');

  const src = '\\input{chapters/a}\n\\includegraphics[width=5cm]{fig/b.png} % \\input{commented}\n\\bibliography{refs, more}\n\\addbibresource{lit.bib}';
  const refs = T.findRefs(src);
  assert.deepEqual(refs.map((r) => [r.cmd, r.text, r.line]), [['input', 'chapters/a', 1], ['includegraphics', 'fig/b.png', 2], ['bibliography', 'refs', 3], ['bibliography', 'more', 3], ['addbibresource', 'lit.bib', 4]]);
  for (const r of refs) assert.equal(src.substr(r.offset, r.text.length), r.text);
  check('references are found with exact offsets, comments skipped');

  const set = new Set(['chapters/a.tex', 'fig/b.png', 'refs.bib']);
  assert.equal(T.resolveRef('tex', 'chapters/a', set), 'chapters/a.tex');
  assert.equal(T.resolveRef('graphic', 'fig/b', set), 'fig/b.png');
  assert.equal(T.resolveRef('bib', 'refs', set), 'refs.bib');
  assert.equal(T.resolveRef('tex', 'chapters/zz', set), null);
  assert.equal(T.rewriteRef('chapters/a', 'chapters/a.tex', 'text/a.tex'), 'text/a');
  assert.equal(T.rewriteRef('chapters/a.tex', 'chapters/a.tex', 'text/a.tex'), 'text/a.tex');
  assert.equal(T.rewriteRef('./fig/b', 'fig/b.png', 'img/b.png'), './img/b');
  assert.equal(T.rewriteRef('fig/b', 'fig/b.png', 'img/b.jpg'), 'img/b.jpg');
  check('references resolve with or without extension and are rewritten in the same style');

  assert.throws(() => T.buildRegex('(', { regex: true }), /Invalid regular expression/);
  assert.throws(() => T.buildRegex('a*', { regex: true }), /empty/);
  assert.throws(() => T.buildRegex('', {}), /Nothing/);
  check('bad or empty search expressions are refused');
}

async function searchReplace() {
  const { id } = await P.createProject({ name: 'Search' });
  await put(id, 'main.tex', '\\documentclass{article}\n\\begin{document}\nThe cat sat. Cat and CAT.\n\\input{ch/one}\n\\end{document}\n');
  await put(id, 'ch/one.tex', 'A cat here.\nNo match.\nconcatenate\n');
  await put(id, 'refs.bib', '@book{cat1, title={Cat}}\n');
  await put(id, 'lab/r1/section.tex', 'cat in a generated file\n');
  await put(id, 'lab/r1/history/1/old.tex', 'cat in history\n');
  await put(id, 'notes.png', 'cat binary');

  let r = await T.search(id, { q: 'cat' });
  assert.deepEqual(r.files.map((f) => [f.path, f.count]), [['ch/one.tex', 2], ['main.tex', 3], ['refs.bib', 2]]);
  assert.equal(r.total, 7);
  assert.equal(r.files[1].hits[0].line, 3);
  assert.equal(r.files[1].hits[0].col, 5);
  check('search finds all matches in text files, case-insensitive, skipping lab/ and binaries');

  r = await T.search(id, { q: 'cat', caseSensitive: true, word: true });
  assert.deepEqual(r.files.map((f) => [f.path, f.count]), [['ch/one.tex', 1], ['main.tex', 1]]);
  r = await T.search(id, { q: 'cat', includeLab: true });
  assert.ok(r.files.some((f) => f.path === 'lab/r1/section.tex'));
  assert.ok(!r.files.some((f) => /history/.test(f.path)));
  r = await T.search(id, { q: 'c.t', regex: true, exts: ['tex'] });
  assert.ok(r.files.every((f) => f.path.endsWith('.tex')));
  check('case, whole word, regex, extensions and lab/ on request (history never)');

  // preview writes nothing
  const before = read(id, 'main.tex');
  const prev = await T.replaceAll(id, { q: 'cat', replacement: 'dog', caseSensitive: true, word: true });
  assert.equal(read(id, 'main.tex'), before);
  assert.equal(prev.total, 2);
  assert.equal(prev.files[0].hits[0].after, 'A dog here.');
  check('replace preview changes nothing and shows before/after lines');

  const res = await T.replaceAll(id, { q: 'cat', replacement: 'dog', caseSensitive: true, word: true, apply: true, files: prev.files.map((f) => ({ path: f.path, base: f.base })) });
  assert.deepEqual(res.changed.map((c) => c.path).sort(), ['ch/one.tex', 'main.tex']);
  assert.equal(read(id, 'ch/one.tex'), 'A dog here.\nNo match.\nconcatenate\n');
  assert.ok(read(id, 'main.tex').includes('The dog sat. Cat and CAT.'));
  const hist = await P.fileHistory(id, 'ch/one.tex');
  assert.equal(hist.length, 1);
  assert.equal((await P.readSnapshot(id, 'ch/one.tex', hist[0].id)).toString(), 'A cat here.\nNo match.\nconcatenate\n');
  check('replace applies to the previewed files and keeps a history snapshot of each');

  // a file that changed after the preview is skipped, not overwritten
  const prev2 = await T.replaceAll(id, { q: 'dog', replacement: 'fox' });
  await put(id, 'ch/one.tex', 'edited meanwhile: dog\n');
  const res2 = await T.replaceAll(id, { q: 'dog', replacement: 'fox', apply: true, files: prev2.files.map((f) => ({ path: f.path, base: f.base })) });
  assert.deepEqual(res2.skipped.map((s) => [s.path, s.reason]), [['ch/one.tex', 'changed']]);
  assert.equal(read(id, 'ch/one.tex'), 'edited meanwhile: dog\n');
  assert.ok(read(id, 'main.tex').includes('The fox sat'));
  // files that were not part of the search cannot be named
  const res3 = await T.replaceAll(id, { q: 'cat', replacement: 'x', apply: true, files: [{ path: 'lab/r1/section.tex' }, { path: '../../etc/x' }] });
  assert.equal(res3.changed.length, 0);
  check('stale files are skipped, files outside the search cannot be replaced');

  // regex with group, and a "$" in a literal replacement stays literal
  await put(id, 'x.txt', 'price 5\n');
  let p3 = await T.replaceAll(id, { q: 'price (\\d)', regex: true, replacement: '$1 EUR', apply: true, files: [{ path: 'x.txt' }] });
  assert.equal(read(id, 'x.txt'), '5 EUR\n');
  await put(id, 'x.txt', 'a b\n');
  p3 = await T.replaceAll(id, { q: 'a', replacement: '$&$1', apply: true, files: [{ path: 'x.txt' }] });
  assert.equal(read(id, 'x.txt'), '$&$1 b\n');
  check('regex groups work, literal replacements are literal');
}

async function words() {
  const { id } = await P.createProject({ name: 'Words' });
  await put(id, 'main.tex', '\\documentclass{article}\n\\begin{document}\nOne two.\n\\input{ch/a}\n\\include{ch/b}\n\\end{document}\n');
  await put(id, 'ch/a.tex', 'Three four five % six\n');
  await put(id, 'ch/b.tex', '\\section{Seven} eight\n');
  await put(id, 'unused.tex', 'nine ten eleven twelve\n');
  await put(id, 'lab/r/section.tex', 'generated words here\n');
  const w = await T.wordCount(id);
  assert.equal(w.followsMain, true);
  assert.equal(w.total, 2 + 3 + 2);
  assert.deepEqual(w.files.filter((f) => !f.counted).map((f) => f.path).sort(), ['lab/r/section.tex', 'unused.tex']);
  assert.equal(w.files.find((f) => f.path === 'unused.tex').words, 4);
  check('word count per file; project total follows \\input and \\include from the main file');
}

async function rename() {
  const { id } = await P.createProject({ name: 'Rename' });
  await put(id, 'main.tex', '\\documentclass{article}\n\\begin{document}\n\\input{chapters/a}\n\\include{chapters/b.tex}\n\\includegraphics[width=3cm]{figs/p}\n\\bibliography{refs}\n% \\input{chapters/a}\n\\end{document}\n');
  await put(id, 'chapters/a.tex', 'see \\input{chapters/b}\n');
  await put(id, 'chapters/b.tex', 'bee\n');
  await put(id, 'figs/p.png', 'png');
  await put(id, 'refs.bib', '@book{k,}\n');

  let r = await T.renameWithRefs(id, 'chapters/a.tex', 'text/intro.tex', { dryRun: true });
  assert.deepEqual(r.changes.map((c) => [c.file, c.line, c.from, c.to]), [['main.tex', 3, 'chapters/a', 'text/intro']]);
  assert.ok(fs.existsSync(P.resolveFile(id, 'chapters/a.tex').abs));
  check('rename preview lists the changes and moves nothing');

  r = await T.renameWithRefs(id, 'chapters/a.tex', 'text/intro.tex', { updateRefs: true });
  assert.equal(r.path, 'text/intro.tex');
  assert.ok(read(id, 'main.tex').includes('\\input{text/intro}'));
  assert.ok(read(id, 'main.tex').includes('% \\input{chapters/a}')); // comment untouched
  check('a file move rewrites the reference, comments stay');

  // a folder move: references inside the moved files and in others
  r = await T.renameWithRefs(id, 'chapters', 'part1', { updateRefs: true });
  assert.ok(read(id, 'main.tex').includes('\\include{part1/b.tex}'));
  assert.ok(!fs.existsSync(P.resolveFile(id, 'chapters').abs));
  r = await T.renameWithRefs(id, 'figs/p.png', 'img/p2.png', { updateRefs: true });
  assert.ok(read(id, 'main.tex').includes('\\includegraphics[width=3cm]{img/p2}'));
  r = await T.renameWithRefs(id, 'refs.bib', 'lit.bib', { updateRefs: true });
  assert.ok(read(id, 'main.tex').includes('\\bibliography{lit}'));
  check('folder, image and bibliography moves update their references');

  // a moved file that itself refers to something that moves
  await put(id, 'part1/c.tex', 'x \\input{part1/b}\n');
  r = await T.renameWithRefs(id, 'part1/b.tex', 'part1/bb.tex', { updateRefs: true });
  assert.ok(read(id, 'part1/c.tex').includes('\\input{part1/bb}'));

  // without updateRefs only the rename happens
  const m0 = read(id, 'main.tex');
  await T.renameWithRefs(id, 'part1/bb.tex', 'part1/b.tex', {});
  assert.equal(read(id, 'main.tex'), m0);
  const h = await P.fileHistory(id, 'main.tex');
  assert.ok(h.length >= 1);
  check('rename without the option leaves other files alone; changed files keep a history snapshot');

  // the main file follows its own rename
  await T.renameWithRefs(id, 'main.tex', 'thesis.tex', { updateRefs: true });
  assert.equal((await P.readMeta(id)).mainFile, 'thesis.tex');
  await assert.rejects(T.renameWithRefs(id, 'thesis.tex', '../x.tex', { updateRefs: true }), /Invalid path/);
  check('main file follows its rename; unsafe targets are refused');
}

async function backup() {
  const { id } = await P.createProject({ name: 'Backup ä', template: 'blank' });
  await P.updateMeta(id, { engine: 'xelatex', shellEscape: true, methodsDedupe: false });
  await put(id, 'chapters/x.tex', 'hello');
  const zip = readZip(await P.zipProject(id));
  const names = zip.map((e) => e.name);
  assert.ok(names.includes('meta.json') && names.includes('chapters/x.tex'));
  const info = JSON.parse(zip.find((e) => e.name === 'meta.json').data.toString());
  assert.equal(info.format, 'folio-project');
  assert.equal(info.engine, 'xelatex');
  const back = await P.importZip('whatever.zip', await P.zipProject(id));
  assert.equal(back.name, 'Backup ä');
  assert.equal(back.engine, 'xelatex');
  assert.equal(back.methodsDedupe, false);
  assert.equal(back.mainFile, (await P.readMeta(id)).mainFile);
  assert.equal(back.shellEscape, false); // never switched on from a file
  assert.equal(back.shellEscapeWas, true);
  assert.ok(!fs.existsSync(P.resolveFile(back.id, 'chapters/x.tex').abs.replace('x.tex', 'nonexistent')));
  assert.ok(!fs.existsSync(path.join(P.filesDir(back.id), 'meta.json')));
  assert.equal(read(back.id, 'chapters/x.tex'), 'hello');
  check('ZIP export carries the settings; import restores them (shell escape stays off) and is not a project file');

  // a project with its own meta.json keeps it; the settings go to folio-project.json
  await put(id, 'meta.json', '{"mine":1}');
  const z2 = readZip(await P.zipProject(id));
  assert.equal(JSON.parse(z2.find((e) => e.name === 'meta.json').data.toString()).mine, 1);
  assert.ok(z2.some((e) => e.name === 'folio-project.json'));
  const back2 = await P.importZip('x.zip', await P.zipProject(id));
  assert.equal(back2.engine, 'xelatex');
  assert.equal(read(back2.id, 'meta.json'), '{"mine":1}');
  check('a meta.json of the user is kept as a file; settings use folio-project.json');

  // older ZIPs and foreign ZIPs (a meta.json that is not ours) import as before
  const { createZip } = require('../server/zip');
  const old = await P.importZip('Overleaf.zip', createZip([
    { name: 'proj/main.tex', data: Buffer.from('\\documentclass{article}\n\\begin{document}x\\end{document}'), mtime: new Date() },
    { name: 'proj/meta.json', data: Buffer.from('{"title":"not folio"}'), mtime: new Date() },
  ]));
  assert.equal(old.name, 'Overleaf');
  assert.equal(old.mainFile, 'main.tex');
  assert.equal(read(old.id, 'meta.json'), '{"title":"not folio"}');
  check('ZIPs without Folio settings (and a foreign meta.json) import as before');
}

async function history() {
  const { id } = await P.createProject({ name: 'History' });
  await put(id, 'a.tex', 'v1');
  await put(id, 'a.tex', 'v2'); // within 5 minutes: no second snapshot... the first overwrite snapshots v1
  const h = await P.fileHistory(id, 'a.tex');
  assert.equal(h.length, 1);
  assert.equal((await P.readSnapshot(id, 'a.tex', h[0].id)).toString(), 'v1');
  check('history lists snapshots newest first and reads them');
}

(async () => {
  pure();
  await searchReplace();
  await words();
  await rename();
  await backup();
  await history();
  console.log(`\n${ok} checks passed`);
  fs.rmSync(TMP, { recursive: true, force: true });
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
