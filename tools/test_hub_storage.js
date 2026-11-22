'use strict';
// Checks of the hub's storage safety (no server, temporary folders only): meta.json, project files, trash, history,
// ZIP limits, results (stage + rollback) and the suite registry.   node tools/test_hub_storage.js
const assert = require('node:assert/strict');
const os = require('node:os');
const path = require('node:path');
const fs = require('node:fs');
const zlib = require('node:zlib');

const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'folio-hub-storage-'));
process.env.FOLIO_PROJECTS_DIR = path.join(TMP, 'projects');
process.env.FOLIO_SUITE_DIR = path.join(TMP, 'projects', '_suite');
process.env.LAB_OUTPUTS = path.join(TMP, 'out');

const U = require('../server/util');
const P = require('../server/projects');
const lab = require('../server/lab');
const modules = require('../server/modules');
const suite = require('../server/suite');
const { readZip, createZip } = require('../server/zip');
const fsp = fs.promises;

let ok = 0;
const check = (name) => {
  ok++;
  console.log('ok  ' + name);
};
const b64 = (s) => Buffer.from(s).toString('base64');
const rejects = async (p, test) => {
  try {
    await p;
  } catch (e) {
    if (test) test(e);
    return e;
  }
  assert.fail('expected a rejection');
};
const DAY = 864e5;

async function metaAndConcurrency() {
  const { id } = await P.createProject({ name: 'Storage test' });
  // 40 parallel read-modify-write cycles and 40 parallel file saves: no lost update, meta.json always parseable
  await Promise.all(Array.from({ length: 40 }, () => P.mutateMeta(id, (m) => void (m.counter = (m.counter || 0) + 1))));
  await Promise.all(Array.from({ length: 40 }, (_, i) => P.writeFile(id, `chapters/c${i}.tex`, Buffer.from(`text ${i}`))));
  const m = JSON.parse(fs.readFileSync(path.join(P.projectDir(id), 'meta.json'), 'utf8'));
  assert.equal(m.counter, 40);
  check('40 concurrent meta updates lose nothing and meta.json stays valid');
  assert.deepEqual(fs.existsSync(path.join(P.projectDir(id), '.tmp')) ? fs.readdirSync(path.join(P.projectDir(id), '.tmp')) : [], []);
  check('atomic writes leave no temp files behind');
  return id;
}

async function damagedMeta(id) {
  const mp = path.join(P.projectDir(id), 'meta.json');
  // a damaged meta.json with a good .bak: the project still opens
  fs.writeFileSync(mp, '{"id": "trunc');
  assert.equal((await P.readMeta(id)).name, 'Storage test');
  check('a damaged meta.json falls back to meta.json.bak');
  // the next write keeps the damaged file aside instead of overwriting it
  await P.updateMeta(id, { name: 'Renamed after damage' });
  const aside = fs.readdirSync(P.projectDir(id)).filter((f) => f.startsWith('meta.json.corrupt-'));
  assert.equal(aside.length, 1);
  assert.equal(fs.readFileSync(path.join(P.projectDir(id), aside[0]), 'utf8'), '{"id": "trunc');
  assert.equal(JSON.parse(fs.readFileSync(mp, 'utf8')).name, 'Renamed after damage');
  check('a damaged meta.json is kept aside (meta.json.corrupt-<time>), never overwritten');

  // no backup either (an old version truncated the file): the project is listed as damaged and can be recovered
  fs.rmSync(mp + '.bak');
  fs.writeFileSync(mp, '');
  const list = await P.listProjects();
  const row = list.find((p) => p.id === id);
  assert.ok(row && row.damaged === true, 'listed as damaged, not skipped');
  await rejects(P.readMeta(id), (e) => assert.equal(e.body && e.body.damaged, true));
  const rec = await P.recoverProject(id);
  assert.equal(rec.id, id);
  assert.equal(rec.mainFile, 'main.tex');
  assert.ok((await P.listProjects()).find((p) => p.id === id && !p.damaged));
  assert.ok(fs.readdirSync(P.projectDir(id)).filter((f) => f.startsWith('meta.json.corrupt-')).length >= 2);
  check('a project without readable meta.json is listed as damaged and recovered from its folder');
  await rejects(P.recoverProject(id), (e) => assert.equal(e.status, 409));
  check('recovery refuses a healthy project');
}

async function conflicts(id) {
  const w1 = await P.writeFile(id, 'main.tex', Buffer.from('\\documentclass{article}\n\\begin{document}A\\end{document}\n'));
  assert.ok(w1.version);
  const w2 = await P.writeFile(id, 'main.tex', Buffer.from('second'), { base: w1.version });
  assert.notEqual(w2.version, w1.version);
  const e = await rejects(P.writeFile(id, 'main.tex', Buffer.from('stale tab'), { base: w1.version }), (x) => {
    assert.equal(x.status, 409);
    assert.equal(x.body.conflict, true);
    assert.equal(x.body.version, w2.version);
  });
  assert.ok(e);
  assert.equal(fs.readFileSync(path.join(P.filesDir(id), 'main.tex'), 'utf8'), 'second');
  check('a save based on an old version is refused with 409 and the file is unchanged');
  const w3 = await P.writeFile(id, 'main.tex', Buffer.from('mine'), { base: w1.version, force: true });
  assert.equal(fs.readFileSync(path.join(P.filesDir(id), 'main.tex'), 'utf8'), 'mine');
  assert.ok(w3.version);
  check('"keep mine" (force) overwrites');
  await P.deletePath(id, 'chapters/c0.tex');
  await rejects(P.writeFile(id, 'chapters/c0.tex', Buffer.from('x'), { base: '1-1' }), (x) => assert.equal(x.body.deleted, true));
  check('saving a file that was deleted elsewhere is a conflict, not a silent re-creation');
  assert.ok(await P.writeFile(id, 'new.tex', Buffer.from('n'))); // no base: no check (old clients, other callers)
  check('a save without a base version is not checked');
}

async function history(id) {
  await P.writeFile(id, 'thesis.tex', Buffer.from('version one'));
  await P.writeFile(id, 'thesis.tex', Buffer.from('version two'));
  await P.writeFile(id, 'thesis.tex', Buffer.from('version three'));
  const h = await P.fileHistory(id, 'thesis.tex');
  assert.equal(h.length, 1, 'one snapshot per 5 minutes');
  assert.equal((await P.readSnapshot(id, 'thesis.tex', h[0].id)).toString(), 'version one');
  check('the content before an overwrite is kept as a snapshot (at most one per 5 minutes)');
  await rejects(P.readSnapshot(id, 'thesis.tex', '../../meta.json'), (e) => assert.equal(e.status, 400));
  check('snapshot ids cannot reach other files');
}

async function fileTrash(id) {
  await P.writeFile(id, 'keep/a.tex', Buffer.from('AAA'));
  await P.writeFile(id, 'keep/b.tex', Buffer.from('BBB'));
  const del = await P.deletePath(id, 'keep');
  assert.ok(del.trash);
  assert.ok(!(await P.listFiles(id)).some((f) => f.path.startsWith('keep')));
  const tr = await P.listTrash(id);
  assert.ok(tr.some((t) => t.path === 'keep' && t.type === 'dir'));
  await P.writeFile(id, 'keep/other.tex', Buffer.from('taken'));
  const back = await P.restoreTrash(id, del.trash);
  assert.equal(back.path, 'keep (restored)');
  assert.equal(fs.readFileSync(path.join(P.filesDir(id), 'keep (restored)', 'a.tex'), 'utf8'), 'AAA');
  assert.equal(fs.readFileSync(path.join(P.filesDir(id), 'keep', 'other.tex'), 'utf8'), 'taken');
  check('deleting a folder moves it to the trash; restore puts it back (never over a new file of the same name)');
  const d2 = await P.deletePath(id, 'new.tex');
  const info = path.join(P.projectDir(id), 'trash', d2.trash, 'info.json');
  const j = JSON.parse(fs.readFileSync(info, 'utf8'));
  j.at = new Date(Date.now() - 31 * DAY).toISOString();
  fs.writeFileSync(info, JSON.stringify(j));
  await P.housekeeping();
  assert.ok(!(await P.listTrash(id)).some((t) => t.entry === d2.trash));
  check('trash older than 30 days is purged');
  await rejects(P.restoreTrash(id, '../../x'), (e) => assert.equal(e.status, 400));
  await rejects(P.deletePath(id, '../escape.tex'), (e) => assert.equal(e.status, 400));
  check('trash entries and paths are validated');
}

async function projectTrash() {
  const { id } = await P.createProject({ name: 'To delete' });
  await P.writeFile(id, 'chapters/x.tex', Buffer.from('precious'));
  const r = await P.deleteProject(id);
  assert.ok(r.trash && !fs.existsSync(P.projectDir(id)));
  assert.ok(!(await P.listProjects()).some((p) => p.id === id));
  const tp = await P.listTrashedProjects();
  assert.ok(tp.some((t) => t.id === id && t.name === 'To delete'));
  await P.restoreProject(r.trash);
  assert.equal(fs.readFileSync(path.join(P.filesDir(id), 'chapters', 'x.tex'), 'utf8'), 'precious');
  assert.ok((await P.listProjects()).some((p) => p.id === id));
  check('deleting a project moves it to projects/_trash/; restore brings back all files');
  const r2 = await P.deleteProject(id);
  const info = path.join(P.TRASH_ROOT, r2.trash, 'info.json');
  const j = JSON.parse(fs.readFileSync(info, 'utf8'));
  j.at = new Date(Date.now() - 31 * DAY).toISOString();
  fs.writeFileSync(info, JSON.stringify(j));
  await P.housekeeping();
  assert.ok(!fs.existsSync(path.join(P.TRASH_ROOT, r2.trash)));
  check('a trashed project is purged after 30 days');
}

function lieAboutSize(buf, at) {
  const b = Buffer.from(buf);
  const eocd = b.lastIndexOf(Buffer.from([0x50, 0x4b, 0x05, 0x06]));
  const cd = b.readUInt32LE(eocd + 16);
  return { b, cd: cd + (at || 0) };
}

async function zipLimits() {
  const zeros = Buffer.alloc(5 * 1024 * 1024);
  const good = createZip([{ name: 'a.tex', data: Buffer.from('hello') }, { name: 'big.bin', data: zeros }]);
  assert.equal(readZip(good).length, 2);
  await rejects(Promise.resolve().then(() => readZip(good, { maxEntryBytes: 1024 * 1024 })), (e) => assert.match(e.message, /too large/));
  await rejects(Promise.resolve().then(() => readZip(good, { maxTotalBytes: 1024 * 1024 })), (e) => assert.match(e.message, /expands to more/));
  await rejects(Promise.resolve().then(() => readZip(good, { maxEntries: 1 })), (e) => assert.match(e.message, /too many entries/));
  check('ZIP reader enforces entry size, total size and entry count limits');
  // a bomb that states a small size in its directory but inflates to much more
  const one = createZip([{ name: 'bomb.bin', data: zeros }]);
  const { b, cd } = lieAboutSize(one);
  b.writeUInt32LE(100, cd + 24);
  await rejects(Promise.resolve().then(() => readZip(b)), (e) => assert.match(e.message, /expands to more than its stated size/));
  check('an entry that expands beyond its stated size is refused (no memory blow-up)');
  // wrong CRC, encrypted flag, unknown compression: skipped and reported
  const mk = () => createZip([{ name: 'a.tex', data: Buffer.from('aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa') }, { name: 'b.tex', data: Buffer.from('b') }]);
  const crc = mk();
  const c1 = lieAboutSize(crc);
  c1.b.writeUInt32LE(0xdeadbeef, c1.cd + 16);
  let z = readZip(c1.b);
  assert.deepEqual(z.map((e) => e.name), ['b.tex']);
  assert.match(z.skipped[0].reason, /checksum/);
  const enc = lieAboutSize(mk());
  enc.b.writeUInt16LE(enc.b.readUInt16LE(enc.cd + 8) | 1, enc.cd + 8);
  z = readZip(enc.b);
  assert.equal(z.skipped[0].reason, 'encrypted');
  const meth = lieAboutSize(mk());
  meth.b.writeUInt16LE(12, meth.cd + 10);
  z = readZip(meth.b);
  assert.match(z.skipped[0].reason, /unsupported compression/);
  check('checksum mismatch, encryption and unknown compression are reported instead of silently dropped');
  // import: unsafe paths and case clashes are reported
  const imp = await P.importZip('Zip test.zip', createZip([
    { name: 'main.tex', data: Buffer.from('\\documentclass{article}') },
    { name: '../evil.tex', data: Buffer.from('x') },
    { name: 'Chapter.tex', data: Buffer.from('1') },
    { name: 'chapter.tex', data: Buffer.from('2') },
  ]));
  const reasons = imp.skipped.map((s) => `${s.name}:${s.reason}`).join('|');
  assert.match(reasons, /evil\.tex:unsafe/);
  assert.match(reasons, /chapter\.tex:same name/);
  assert.equal(fs.readFileSync(path.join(P.filesDir(imp.id), 'Chapter.tex'), 'utf8'), '1');
  check('importing reports skipped entries (unsafe path, name clash on Windows)');
  const e = await rejects(P.importZip('x', Buffer.from('not a zip at all, just text')));
  assert.equal(e.status, 400);
  check('garbage is refused with 400');
}

async function symbols() {
  const { id } = await P.createProject({ name: 'Symbols' });
  const put = (rel, txt) => {
    const abs = path.join(P.filesDir(id), rel);
    fs.mkdirSync(path.dirname(abs), { recursive: true });
    fs.writeFileSync(abs, txt);
  };
  put('lab/res/t.tex', '\\label{fig:live}');
  put('lab/res/history/1/t.tex', '\\label{fig:old}');
  put('lab/res/source/x.tex', '\\label{fig:raw}');
  put('lab/_removed/res-2026/t.tex', '\\label{fig:removed}');
  put('lab/references.bib', '@misc{live-key,\n title={T},\n}');
  put('lab/res/history/1/refs.bib', '@misc{old-key,\n title={T},\n}');
  put('chapters/own.tex', '\\label{sec:own}');
  const s = await P.symbols(id);
  assert.deepEqual(s.labels.map((l) => l.label).sort(), ['fig:live', 'sec:own']);
  assert.deepEqual(s.cites.map((c) => c.key), ['live-key']);
  assert.ok(!s.files.some((f) => /history|_removed|source/.test(f)));
  check('labels, citations and files from history/, _removed/ and source/ are not offered');
}

function compilerUnits() {
  const C = require('../server/compiler')._test;
  assert.deepEqual([0, 1, 2, -1, null].map(C.bibOk), [true, true, false, false, false]);
  const miss = C.bibToolError({ tool: 'biber', code: -1, missing: true }, '');
  assert.match(miss.message, /biber was not found/);
  const crash = C.bibToolError({ tool: 'biber', code: 2, output: 'x' }, 'INFO\nCannot find control file main.bcf!\n');
  assert.match(crash.message, /biber failed \(exit code 2\)/);
  assert.match(crash.content, /control file/);
  assert.match(crash.hint, /biblatex/);
  const to = C.timeoutError({ timedOutTool: 'pdflatex' }, { distribution: 'MiKTeX' });
  assert.match(to.message, /pdflatex did not finish/);
  assert.match(to.hint, /offline/);
  check('missing or crashed bibliography tools and timeouts produce explained errors');
}

// ---------------------------------------------------------------- results
const bundle = (value, slug = 'probe', extra = {}) => ({
  format: lab.FORMAT, module: 'testmod', module_name: 'Test', title: 'Probe', slug, lang: 'de',
  created: '2026-11-17T00:00:00Z',
  items: [{ kind: 'values', file: 'values.tex', values: [{ key: 'rm', label: 'Rm', text: `${value} MPa` }] }],
  files: { 'values.tex': b64(`\\labset{${slug}}{rm}{${value}}\n`), 'fig/a.png': b64('png' + value) },
  source: { request: { a: 1 }, files: { 'messung.csv': b64('x;y\n1;2\n') } },
  ...extra,
});

async function withRenameFailing(match, fn) {
  const real = fsp.rename;
  let hits = 0;
  fsp.rename = async (a, b) => {
    if (match(String(a), String(b)) && ++hits === 1) throw Object.assign(new Error('simulated disk error'), { code: 'EIO' });
    return real.call(fsp, a, b);
  };
  try {
    return await fn();
  } finally {
    fsp.rename = real;
  }
}

const leftovers = (id) => {
  const s = path.join(P.projectDir(id), '.staging');
  return fs.existsSync(s) ? fs.readdirSync(s) : [];
};

async function results() {
  modules.get = async () => ({ id: 'testmod', version: '9.9.9', bundle: {} });
  const { id } = await P.createProject({ name: 'Lab storage' });
  const cur = () => JSON.parse(fs.readFileSync(path.join(lab.labDir(id), 'probe', 'bundle.json'), 'utf8'));
  const val = () => fs.readFileSync(path.join(lab.labDir(id), 'probe', 'values.tex'), 'utf8');

  await lab.save(id, bundle(480));
  await lab.save(id, bundle(490), 'replace');
  assert.equal(cur().revision, 2);
  check('a result is stored and replaced (revision kept in history/)');

  // a failure while the new revision is moved into place: the old one is put back
  await withRenameFailing((a, b) => /[\\/]\.staging[\\/]/.test(a) && /values\.tex$/.test(a), async () => {
    await rejects(lab.save(id, bundle(500), 'replace'), (e) => assert.match(e.message, /simulated/));
  });
  assert.equal(cur().revision, 2);
  assert.match(val(), /490/);
  assert.ok(fs.existsSync(path.join(lab.labDir(id), 'probe', 'fig', 'a.png')));
  assert.deepEqual(await lab.revisionNumbers(path.join(lab.labDir(id), 'probe')), [1]);
  assert.deepEqual(leftovers(id), []);
  check('Replace that fails half way rolls back: previous revision intact, no stray history entry, no staging left');

  // ... also when the failure hits while the current files are archived
  await withRenameFailing((a, b) => /history[\\/]2[\\/]/.test(b), async () => {
    await rejects(lab.save(id, bundle(501), 'replace'), (e) => assert.match(e.message, /simulated/));
  });
  assert.equal(cur().revision, 2);
  assert.match(val(), /490/);
  assert.deepEqual(await lab.revisionNumbers(path.join(lab.labDir(id), 'probe')), [1]);
  check('rollback also works when archiving the current revision fails');

  // restore, same
  await withRenameFailing((a, b) => /[\\/]\.staging[\\/]/.test(a) && /bundle\.json$/.test(a), async () => {
    await rejects(lab.restore(id, 'probe', 1), (e) => assert.match(e.message, /simulated/));
  });
  assert.equal(cur().revision, 2);
  assert.match(val(), /490/);
  assert.deepEqual(leftovers(id), []);
  const r = await lab.restore(id, 'probe', 1);
  assert.equal(r.revision, 3);
  assert.match(val(), /480/);
  assert.deepEqual(await lab.revisionNumbers(path.join(lab.labDir(id), 'probe')), [1, 2]);
  check('restoring an old revision rolls back on failure and works afterwards');

  // an invalid base64 entry is refused before anything is touched
  const before = JSON.stringify(cur());
  const bad = bundle(600);
  bad.files['fig/a.png'] = 'this is !!! not base64';
  await rejects(lab.save(id, bad, 'replace'), (e) => assert.equal(e.status, 400));
  assert.equal(JSON.stringify(cur()), before);
  check('invalid base64 in a bundle is refused with 400, the stored result is untouched');

  // a folder whose manifest is unreadable (a save died half way) keeps its history when the result is replaced
  fs.writeFileSync(path.join(lab.labDir(id), 'probe', 'bundle.json'), '');
  assert.ok(!(await lab.list(id)).some((m) => m.slug === 'probe'));
  const m = await lab.save(id, bundle(700), 'replace');
  assert.ok(fs.existsSync(path.join(lab.labDir(id), 'probe', 'history', '1', 'bundle.json')), 'history/1 survives');
  assert.ok(fs.existsSync(path.join(lab.labDir(id), 'probe', 'history', '2', 'bundle.json')), 'history/2 survives');
  assert.equal(m.revision, 3);
  const unread = path.join(lab.labDir(id), '_unreadable');
  assert.ok(fs.existsSync(unread) && fs.readdirSync(unread).length === 1, 'the unreadable leftovers are set aside, not deleted');
  assert.ok(fs.existsSync(path.join(unread, fs.readdirSync(unread)[0], 'values.tex')));
  check('Replace on a result with an unreadable manifest keeps history/ and sets the files aside (no rm -rf)');

  // parallel saves are serialised
  await Promise.all([1, 2, 3, 4, 5].map((n) => lab.save(id, bundle(800 + n), 'replace')));
  assert.equal(cur().revision, 8);
  assert.deepEqual(await lab.revisionNumbers(path.join(lab.labDir(id), 'probe')), [1, 2, 3, 4, 5, 6, 7]);
  check('five parallel Replace calls give consecutive revisions and a consistent folder');

  // import manager Undo still replaces without losing the newer folder
  const M = require('../server/labmanager');
  await lab.save(id, bundle(900, 'other'), 'new');
  const del = await M.execute(id, { targets: [{ slug: 'other' }] });
  assert.ok(del.undo);
  await lab.save(id, bundle(901, 'other'), 'new');
  await M.undo(id, del.undo);
  assert.match(fs.readFileSync(path.join(lab.labDir(id), 'other', 'values.tex'), 'utf8'), /900/);
  const bin = fs.readdirSync(lab.binDir(id)).filter((n) => n.startsWith('replaced-other-'));
  assert.equal(bin.length, 1, 'the newer folder is set aside in the bin');
  check('import manager Undo sets the newer folder aside instead of deleting it');
}

async function suiteRegistry() {
  await Promise.all(Array.from({ length: 12 }, (_, i) => suite.create({ name: 'P' + i })));
  const l = await suite.list();
  assert.equal(l.projects.filter((p) => /^P\d+$/.test(p.name)).length, 12);
  check('parallel suite actions do not drop each other');
  const reg = path.join(process.env.FOLIO_SUITE_DIR, 'suite.json');
  fs.writeFileSync(reg, '{broken');
  await suite.list();
  assert.ok(fs.readdirSync(process.env.FOLIO_SUITE_DIR).some((f) => f.startsWith('suite.json.corrupt-')));
  check('a damaged suite registry is kept aside, not replaced silently');
}

(async () => {
  try {
    const id = await metaAndConcurrency();
    await damagedMeta(id);
    await conflicts(id);
    await history(id);
    await fileTrash(id);
    await projectTrash();
    await zipLimits();
    await symbols();
    compilerUnits();
    await results();
    await suiteRegistry();
    console.log(`\nhub storage: ${ok} checks passed`);
  } catch (e) {
    console.error('FAILED', e);
    process.exitCode = 1;
  } finally {
    fs.rmSync(TMP, { recursive: true, force: true });
    setTimeout(() => process.exit(process.exitCode || 0), 100);
  }
})();
