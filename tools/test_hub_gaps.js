'use strict';
// Checks of small hub gaps (no server, temporary folders only): bundle warnings in the manifest, bibliography preparation in the
// portable export, duplicate project with and without history, language of recovered/duplicated names, PDF text search maths.
//   node tools/test_hub_gaps.js
const assert = require('node:assert/strict');
const os = require('node:os');
const path = require('node:path');
const fs = require('node:fs');

const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'folio-hub-gaps-'));
process.env.FOLIO_PROJECTS_DIR = path.join(TMP, 'projects');
process.env.FOLIO_SUITE_DIR = path.join(TMP, 'projects', '_suite');
process.env.LAB_OUTPUTS = path.join(TMP, 'out');

const P = require('../server/projects');
const lab = require('../server/lab');
const portable = require('../server/portable');
const { readZip } = require('../server/zip');

let ok = 0;
const check = (name) => {
  ok++;
  console.log('ok  ' + name);
};
const put = (id, rel, text) => P.writeFile(id, rel, Buffer.from(text, 'utf8'));

function warnings() {
  assert.deepEqual(lab.cleanBundleWarnings(undefined), []);
  assert.deepEqual(lab.cleanBundleWarnings('x'), []);
  assert.deepEqual(lab.cleanBundleWarnings([{ msg: 'figure "a" was not drawn', where: 'try_figure' }, 'plain text', { msg: '  ' }, null, 'plain text']), [
    { msg: 'figure "a" was not drawn', where: 'try_figure' },
    { msg: 'plain text' },
  ]);
  assert.equal(lab.cleanBundleWarnings(Array.from({ length: 80 }, (_, i) => `w${i}`)).length, 50);
  assert.equal(lab.cleanBundleWarnings(['x'.repeat(1000)])[0].msg.length, 400);
  check('bundle warnings are cleaned: objects and strings, de-duplicated, capped; old bundles give none');
}

async function savedWarnings() {
  const { id } = await P.createProject({ name: 'Warn' });
  const png = Buffer.from('89504e470d0a1a0a', 'hex').toString('base64');
  const bundle = (extra) => ({ format: lab.FORMAT, module: 'rechner', module_name: 'Rechner', title: 'T', slug: 'w1', lang: 'en', created: new Date().toISOString(), items: [], files: { 'a.png': png }, module_version: '1', ...extra });
  const m1 = await lab.save(id, bundle({ warnings: [{ msg: 'figure "x" was not drawn', where: 'try_figure' }] }), 'new');
  assert.deepEqual(m1.bundle_warnings, [{ msg: 'figure "x" was not drawn', where: 'try_figure' }]);
  assert.deepEqual((await lab.list(id))[0].bundle_warnings, m1.bundle_warnings);
  const m2 = await lab.save(id, bundle({}), 'replace');
  assert.equal(m2.bundle_warnings, undefined, 'the next refresh replaces the notes');
  const labManager = require('../server/labmanager');
  const m3 = await lab.save(id, bundle({ warnings: ['one'] }), 'replace');
  const rows = await labManager.overview(id);
  assert.deepEqual(rows.results[0].notes, [{ msg: 'one' }]);
  assert.ok(m3);
  check('warnings are stored in the manifest, listed in the import manager and replaced by the next save');
}

async function portableBib() {
  const { id } = await P.createProject({ name: 'Bib export' });
  await put(id, 'main.tex', '\\documentclass{article}\n\\usepackage[backend=biber]{biblatex}\n\\addbibresource{refs.bib}\n\\begin{document}\nSee \\cite{ds1}.\n\\printbibliography\n\\end{document}\n');
  await put(id, 'refs.bib', '@dataset{ds1,\n  title = {Folio Lab: FTIR},\n  year = {2026}\n}\n');
  const r = await portable.exportPortable(id, {});
  const zip = readZip(r.buffer);
  const files = new Map(zip.map((e) => [e.name, e.data]));
  const names = [...files.keys()].filter((n) => /\.bib$/.test(n));
  assert.equal(names.length, 2, names.join(','));
  for (const n of names) {
    const t = files.get(n).toString('utf8');
    assert.match(t, /title = \{Folio \{Lab:\} \{FTIR\}\}/, n);
    assert.match(t, /\n {2}key = \{Folio Lab: FTIR\}/, n);
  }
  check('the portable export prepares its .bib files like lab/references.bib (protected capitals, sort key)');
}

async function duplicate() {
  const { id } = await P.createProject({ name: 'Copy me' });
  await put(id, 'main.tex', 'one');
  await put(id, 'main.tex', 'two');
  await put(id, 'extra.tex', 'x');
  await P.deletePath(id, 'extra.tex');
  const hist = path.join(P.projectDir(id), 'file-history');
  const trash = path.join(P.projectDir(id), 'trash');
  assert.ok(fs.existsSync(hist) && fs.existsSync(trash), 'the source has history and trash');
  const small = await P.duplicateProject(id);
  assert.equal(small.name, 'Copy me (copy)');
  assert.ok(!fs.existsSync(path.join(P.projectDir(small.id), 'file-history')) && !fs.existsSync(path.join(P.projectDir(small.id), 'trash')));
  const big = await P.duplicateProject(id, { history: true, lang: 'de' });
  assert.equal(big.name, 'Copy me (Kopie)');
  assert.ok(fs.readdirSync(path.join(P.projectDir(big.id), 'file-history')).length > 0);
  assert.ok(fs.readdirSync(path.join(P.projectDir(big.id), 'trash')).length > 0);
  assert.equal((await P.duplicateProject(id, { history: 'yes' })).name, 'Copy me (copy)');
  assert.ok(!fs.existsSync(path.join(P.projectDir((await P.duplicateProject(id, { history: 1 })).id), 'trash')), 'only true includes history');
  check('duplicating copies only the current files unless history is asked for; the name follows the UI language');
}

async function recoverName() {
  const { id } = await P.createProject({ name: 'Gone' });
  const mp = path.join(P.projectDir(id), 'meta.json');
  fs.rmSync(mp + '.bak', { force: true });
  fs.writeFileSync(mp, '');
  const rec = await P.recoverProject(id, 'de');
  assert.equal(rec.name, `Wiederhergestelltes Projekt ${id}`);
  const b = await P.createProject({ name: 'Gone2' });
  fs.rmSync(path.join(P.projectDir(b.id), 'meta.json.bak'), { force: true });
  fs.writeFileSync(path.join(P.projectDir(b.id), 'meta.json'), '');
  assert.equal((await P.recoverProject(b.id)).name, `Recovered project ${b.id}`);
  check('a recovered project gets a default name in the UI language');
}

function pdfSearch() {
  const src = fs.readFileSync(path.join(__dirname, '..', 'public', 'js', 'editor', 'pdfviewer.js'), 'utf8');
  const head = src.slice(src.indexOf('/** Text folded'), src.indexOf('export class PdfViewer')).replace(/export /g, '');
  const { foldText, findInPage } = new Function(head + '\nreturn { foldText, findInPage };')();
  assert.equal(foldText('Stra\u00dfe \u00c4pfel \ufb01nd').text.replace(/\s+/g, ' '), 'stra\u00dfe apfel find');
  const vp = { convertToViewportPoint: (x, y) => [x, 800 - y] };
  const item = (str, x, w, eol) => ({ str, hasEOL: !!eol, width: w, height: 10, transform: [10, 0, 0, 10, x, 700] });
  const items = [item('Das ist ein Zug', 100, 150), item('versuch mit F\u00fchrung', 100, 200, true)];
  const m = findInPage(items, vp, foldText('zug').text);
  assert.equal(m.length, 1);
  assert.equal(m[0].boxes.length, 1);
  assert.ok(Math.abs(m[0].boxes[0].x - (100 + (150 * 12) / 15)) < 1e-9, 'box starts at the character share of the item');
  assert.equal(findInPage(items, vp, foldText('zugversuch').text)[0].boxes.length, 2, 'a match across two items has one box per item');
  assert.equal(findInPage(items, vp, foldText('fuhrung').text).length, 1, 'accents are ignored');
  assert.equal(findInPage(items, vp, 'xyz').length, 0);
  assert.equal(findInPage(items, vp, '').length, 0);
  check('PDF text search: folding, boxes inside an item and across items');
}

(async () => {
  warnings();
  await savedWarnings();
  await portableBib();
  await duplicate();
  await recoverName();
  pdfSearch();
  console.log(`ok: ${ok} checks`);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
