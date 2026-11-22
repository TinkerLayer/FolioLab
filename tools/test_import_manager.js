'use strict';
// Checks for the import manager: deleting a result or one piece of it from the lab folder, and from the text
// (no server, no module). Usage: node tools/test_import_manager.js
const assert = require('node:assert/strict');
const os = require('node:os');
const path = require('node:path');
const fs = require('node:fs');
const { pathToFileURL } = require('node:url');

// keep every path the server modules compute away from real data
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'folio-manager-test-'));
process.env.FOLIO_PROJECTS_DIR = path.join(tmp, 'projects');
process.env.FOLIO_SUITE_DIR = path.join(tmp, 'projects', '_suite');
process.env.LAB_OUTPUTS = path.join(tmp, 'out');

const P = require('../server/projects');
const lab = require('../server/lab');
const M = require('../server/labmanager');

const b64 = (s) => Buffer.from(s, 'utf8').toString('base64');
const BIB = '@misc{k-a,\n  title = {Source A},\n}\n@misc{k-b,\n  title = {Source B},\n}\n@misc{k-c,\n  title = {Source C},\n}\n';

const bundle = (slug, extra = {}) => ({
  format: lab.FORMAT, slug, title: `Result ${slug}`, module: 'zugversuch', module_version: '1.0.0', lang: 'en',
  items: [
    { kind: 'figure', id: 'a', file: 'fig/a.pdf', preview: 'fig/a.png', caption: 'Curve A~\\cite{k-a}', cites: ['k-a'], label: `fig:${slug}-a`, needs: { steps: ['fit'] } },
    { kind: 'figure', id: 'b', file: 'fig/b.pdf', preview: 'fig/b.png', caption: 'Curve B~\\cite{k-b,k-c}', cites: ['k-b', 'k-c'], label: `fig:${slug}-b`, needs: { steps: ['probe'] } },
    {
      kind: 'text', id: 'methodik', title: 'Methods', file: 'text-methodik.tex', methods: true,
      steps: [
        { id: 'probe', title: 'Probe', short: true, par: 0, file: 'methods/probe.tex' },
        { id: 'fit', title: 'Fit', short: false, par: 0, file: 'methods/fit.tex' },
        { id: 'software', title: 'Software', short: true, par: 0, file: 'methods/software.tex' },
      ],
    },
    { kind: 'values', file: 'values.tex', values: [{ key: 'Rm', label: 'Rm', latex: '412\\,MPa', text: '412 MPa' }, { key: 'E', label: 'E', latex: '70\\,GPa', text: '70 GPa' }] },
    { kind: 'citation', key: 'k-a', title: 'Source A' },
    { kind: 'citation', key: 'k-b', title: 'Source B' },
    { kind: 'citation', key: 'k-c', title: 'Source C' },
  ],
  files: {
    'fig/a.pdf': b64('%PDF a'), 'fig/a.png': b64('png a'), 'fig/b.pdf': b64('%PDF b'), 'fig/b.png': b64('png b'),
    'text-methodik.tex': b64('Probe sentence. Fit sentence~\\cite{k-a}. Software sentence.\n'),
    'methods/probe.tex': b64('Probe sentence.\n'), 'methods/fit.tex': b64('Fit sentence~\\cite{k-a}.\n'), 'methods/software.tex': b64('Software sentence.\n'),
    'methods.json': b64(JSON.stringify({ id: 'methodik', title: 'Methods', steps: [{ id: 'probe' }, { id: 'fit' }, { id: 'software' }] })),
    'values.tex': b64(`\\labset{${slug}}{Rm}{412\\,MPa}% Rm\n\\labset{${slug}}{E}{70\\,GPa}% E\n`),
    'refs.bib': b64(BIB),
  },
  source: null,
  ...extra,
});

let id;
let U;
const dirOf = (slug) => path.join(lab.labDir(id), slug);
const has = (slug, rel) => fs.existsSync(path.join(dirOf(slug), rel));
const read = (slug, rel) => fs.readFileSync(path.join(dirOf(slug), rel), 'utf8');
const fresh = async (slug, extra) => {
  fs.rmSync(dirOf(slug), { recursive: true, force: true });
  await lab.save(id, bundle(slug, extra), 'new', { action: 'test' });
};

let n = 0;
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('the overview lists results with their pieces, values, references and size', async () => {
  await fresh('over');
  const o = await M.overview(id);
  const r = o.results.find((x) => x.slug === 'over');
  assert.equal(o.dedupe, true);
  assert.deepEqual(r.pieces.map((p) => p.id), ['a', 'b', 'methodik']);
  assert.deepEqual(r.values.map((v) => v.key), ['Rm', 'E']);
  assert.deepEqual(r.citations.map((c) => c.key), ['k-a', 'k-b', 'k-c']);
  assert.ok(r.bytes > 0);
});

test('deleting one figure takes its files, its methods sentence and the reference only it used', async () => {
  await fresh('one');
  await M.execute(id, { targets: [{ slug: 'one', item: 'a' }] });
  const m = await lab.readManifest(id, 'one');
  assert.ok(!has('one', 'fig/a.pdf') && !has('one', 'fig/a.png') && !has('one', 'methods/fit.tex'));
  assert.ok(has('one', 'fig/b.pdf') && has('one', 'methods/probe.tex'));
  assert.ok(!m.files.includes('fig/a.pdf'));
  assert.ok(!m.items.some((i) => i.id === 'a'));
  assert.doesNotMatch(read('one', 'text-methodik.tex'), /Fit sentence/);
  assert.match(read('one', 'text-methodik.tex'), /Probe sentence\. Software sentence\./);
  assert.doesNotMatch(read('one', 'refs.bib'), /k-a/);
  assert.match(read('one', 'refs.bib'), /k-b/);
  assert.match(fs.readFileSync(path.join(lab.labDir(id), 'references.bib'), 'utf8'), /k-b/);
  assert.deepEqual(JSON.parse(read('one', 'methods.json')).steps.map((s) => s.id), ['probe', 'software']);
});

test('a figure and a data set with the same id are separate pieces', async () => {
  const b = bundle('twin');
  b.items.splice(1, 0, { kind: 'data', id: 'a', file: 'data/a.csv', description: 'Curve A', columns: ['x'] });
  b.files['data/a.csv'] = b64('x\n1\n');
  fs.rmSync(dirOf('twin'), { recursive: true, force: true });
  await lab.save(id, b, 'new', { action: 'test' });
  await M.execute(id, { targets: [{ slug: 'twin', item: 'a', kind: 'figure' }] });
  const m = await lab.readManifest(id, 'twin');
  assert.ok(!m.items.some((i) => i.kind === 'figure' && i.id === 'a'));
  assert.ok(m.items.some((i) => i.kind === 'data' && i.id === 'a'));
  assert.ok(!has('twin', 'fig/a.pdf') && has('twin', 'data/a.csv'));
  await lab.save(id, b, 'replace', { action: 'refresh' });
  const again = await lab.readManifest(id, 'twin');
  assert.ok(!again.items.some((i) => i.kind === 'figure' && i.id === 'a') && again.items.some((i) => i.kind === 'data' && i.id === 'a'));
});

test('a save from the module (Refresh, Update) does not bring a deleted piece back', async () => {
  await fresh('keep');
  await M.execute(id, { targets: [{ slug: 'keep', item: 'a' }, { slug: 'keep', value: 'E' }] });
  await lab.save(id, bundle('keep'), 'replace', { action: 'refresh' });
  const m = await lab.readManifest(id, 'keep');
  assert.ok(!m.items.some((i) => i.id === 'a'));
  assert.ok(!has('keep', 'fig/a.pdf'));
  assert.doesNotMatch(read('keep', 'values.tex'), /\{E\}/);
  assert.doesNotMatch(read('keep', 'text-methodik.tex'), /Fit sentence/);
  assert.deepEqual(m.deleted.items, ['a']);
  // the revision kept in history/ was stripped as well
  const old = path.join(dirOf('keep'), 'history');
  for (const d of fs.existsSync(old) ? fs.readdirSync(old) : []) assert.ok(!fs.existsSync(path.join(old, d, 'fig', 'a.pdf')));
});

test('old revisions lose the deleted piece too', async () => {
  await fresh('hist');
  await lab.save(id, bundle('hist'), 'replace', { action: 'refresh' });
  assert.ok(fs.existsSync(path.join(dirOf('hist'), 'history', '1', 'fig', 'a.pdf')));
  await M.execute(id, { targets: [{ slug: 'hist', item: 'a' }] });
  assert.ok(!fs.existsSync(path.join(dirOf('hist'), 'history', '1', 'fig', 'a.pdf')));
  assert.ok(fs.existsSync(path.join(dirOf('hist'), 'history', '1', 'fig', 'b.pdf')));
});

test('a whole result leaves the lab folder with its variants, also when it was issued', async () => {
  await fresh('whole');
  const v = await lab.fork(id, 'whole', { item: 'a', caption: 'Mine', mode: 'snapshot' });
  await lab.issue(id, 'whole', 'manual');
  const plan = await M.plan(id, { targets: [{ slug: 'whole' }] });
  assert.deepEqual(plan.groups.map((g) => g.slug).sort(), ['whole', v.slug].sort());
  assert.ok(plan.groups.find((g) => g.slug === 'whole').issued);
  const r = await M.execute(id, { targets: [{ slug: 'whole' }] });
  assert.ok(!fs.existsSync(dirOf('whole')) && !fs.existsSync(dirOf(v.slug)));
  const kept = path.join(lab.labDir(id), lab.REMOVED);
  assert.ok(!fs.existsSync(kept) || !fs.readdirSync(kept).some((d) => d.startsWith('whole-')));
  await M.undo(id, r.undo);
  assert.ok(fs.existsSync(dirOf('whole')) && fs.existsSync(dirOf(v.slug)));
  await M.execute(id, { targets: [{ slug: 'whole' }] });
});

test('deleting a piece takes the variants of that piece and leaves the others', async () => {
  await fresh('fam');
  const va = await lab.fork(id, 'fam', { item: 'a', caption: 'Variant A', mode: 'snapshot' });
  const vb = await lab.fork(id, 'fam', { item: 'b', caption: 'Variant B', mode: 'snapshot' });
  await M.execute(id, { targets: [{ slug: 'fam', item: 'a' }] });
  assert.ok(!fs.existsSync(dirOf(va.slug)));
  assert.ok(fs.existsSync(dirOf(vb.slug)));
  assert.ok(!has(vb.slug, 'fig/a.pdf'), 'the hidden copy in the other variant goes too');
  assert.ok(has(vb.slug, 'fig/b.pdf'));
});

test('a new variant gets its own label; an old variant sharing its original\'s label is reported', async () => {
  await fresh('lbl');
  const v = await lab.fork(id, 'lbl', { item: 'a', caption: 'Mine', mode: 'snapshot', title: 'V' });
  const orig = (await lab.readManifest(id, 'lbl')).items.find((i) => i.id === 'a').label;
  const label = (m) => m.items.find((i) => i.id === 'a' && !i.hidden).label;
  assert.notEqual(label(v), orig);
  assert.equal(label(await lab.fork(id, v.slug, { item: 'a', caption: 'Mine again', mode: 'snapshot' })), label(v), 'keeps the label the text uses');
  // as stored by an older version
  const mp = path.join(dirOf(v.slug), 'bundle.json');
  const old = JSON.parse(fs.readFileSync(mp, 'utf8'));
  old.items.find((i) => i.id === 'a' && !i.hidden).label = orig;
  fs.writeFileSync(mp, JSON.stringify(old));
  const plan = await M.plan(id, { targets: [{ slug: v.slug }] });
  assert.ok(plan.groups[0].info.shared_labels.includes(orig));
  await M.execute(id, { targets: [{ slug: 'lbl' }] });
});

test('a result left with nothing to show goes as a whole', async () => {
  await fresh('empty', { pick: { items: ['a'], values: [], methods: true } });
  await lab.repick(id, 'empty', { items: ['a'] });
  const plan = await M.plan(id, { targets: [{ slug: 'empty', item: 'a' }] });
  assert.equal(plan.groups[0].whole, true);
  assert.equal(plan.groups[0].promoted, true);
  await M.execute(id, { targets: [{ slug: 'empty', item: 'a' }] });
  assert.ok(!fs.existsSync(dirOf('empty')));
});

test('a reference deleted by name leaves captions, sentences and the bibliography of the result', async () => {
  await fresh('cite');
  await M.execute(id, { targets: [{ slug: 'cite', citation: 'k-a' }, { slug: 'cite', citation: 'k-c' }] });
  const m = await lab.readManifest(id, 'cite');
  assert.equal(m.items.find((i) => i.id === 'a').caption, 'Curve A');
  assert.equal(m.items.find((i) => i.id === 'b').caption, 'Curve B~\\cite{k-b}');
  assert.doesNotMatch(read('cite', 'text-methodik.tex'), /cite/);
  assert.doesNotMatch(read('cite', 'methods/fit.tex'), /cite/);
  assert.doesNotMatch(read('cite', 'refs.bib'), /k-a|k-c/);
  assert.match(read('cite', 'refs.bib'), /k-b/);
});

test('a deleted value takes the sentence of the result\'s own text that prints it', async () => {
  await fresh('val');
  fs.writeFileSync(path.join(dirOf('val'), 'methods', 'probe.tex'), 'Strength \\labval{val}{Rm} was found.\n');
  fs.writeFileSync(path.join(dirOf('val'), 'text-methodik.tex'), 'Strength \\labval{val}{Rm} was found. Fit sentence~\\cite{k-a}. Software sentence.\n');
  const plan = await M.plan(id, { targets: [{ slug: 'val', value: 'Rm' }] });
  assert.deepEqual(plan.groups[0].gone.values, ['Rm']);
  await M.execute(id, { targets: [{ slug: 'val', value: 'Rm' }] });
  assert.doesNotMatch(read('val', 'values.tex'), /\{Rm\}/);
  assert.match(read('val', 'values.tex'), /\{E\}/);
  assert.doesNotMatch(read('val', 'text-methodik.tex'), /labval|Strength/);
  assert.match(read('val', 'text-methodik.tex'), /Fit sentence/);
});

test('removing a value keeps the other sentences; in a table row it prints a dash', () => {
  const S = require('../server/labstrip');
  const keys = new Set(['a']);
  const t = 'First holds. It loses \\labval{r}{a} (peak \\labval{r}{b}), see Fig. 3. 5~\\% is reached at \\labval{r}{c}.\n';
  const out = S.dropValues(t, 'r', keys);
  assert.equal(out.sentences, 1);
  assert.equal(out.text, 'First holds. 5~\\% is reached at \\labval{r}{c}.\n');
  assert.equal(S.dropValues('A & \\labval{r}{a} \\\\\n', 'r', keys).text, 'A & \\labstale[r]{--} \\\\\n');
  assert.equal(S.dropValues('Other \\labval{x}{a} stays.', 'r', keys).sentences, 0);
});

test('the plan names exactly the piece for the text, and a reference another result needs stays', async () => {
  await fresh('p1');
  await fresh('p2');
  const plan = await M.plan(id, { targets: [{ slug: 'p1', item: 'a' }] });
  const info = plan.groups[0].info;
  assert.ok(info.only.paths.includes('lab/p1/fig/a'));
  assert.ok(!info.only.paths.includes('lab/p1/fig/b'));
  assert.ok(info.labels.includes('fig:p1-a') && !info.labels.includes('fig:p1-b'));
  assert.deepEqual(info.keys, [], 'k-a is also provided by another result');
  await M.execute(id, { targets: [{ slug: 'p2' }] });
});

test('the text loses only that piece; sentences stay valid LaTeX', () => {
  const info = {
    slug: 'res', lang: 'en', labels: ['fig:res-a'], keys: ['k-a'], values: { Rm: '412\\,MPa' }, numbers: { 'fig:res-a': { num: '3', page: '5' } }, section: null,
    only: { paths: ['lab/res/fig/a'], values: ['Rm'] }, removeOwn: true,
  };
  const doc = [
    '\\begin{figure}[htbp]\n\\includegraphics{lab/res/fig/a}\n\\caption{A~\\cite{k-a}}\n\\label{fig:res-a}\n\\end{figure}',
    '\\begin{figure}[htbp]\n\\includegraphics{lab/res/fig/b}\n\\caption{B}\n\\label{fig:res-b}\n\\end{figure}',
    'As shown (Figure~\\ref{fig:res-a}), it holds. See Figure~\\ref{fig:res-b}.',
    'The strength is $\\labval{res}{Rm}$ here.',
    'In math $x = \\labval{res}{Rm} + 1$ it is frozen.',
    '\\textbf{Bold \\labval{res}{Rm}} stays frozen.',
    'Known~\\cite{k-a,k-b}.',
  ].join('\n\n');
  const uses = U.findUses({ 'main.tex': doc }, info);
  const out = U.applyUses(doc, uses);
  assert.doesNotMatch(out, /lab\/res\/fig\/a/);
  assert.match(out, /lab\/res\/fig\/b/);
  assert.match(out, /As shown, it holds\. See Figure~\\ref\{fig:res-b\}\./);
  assert.match(out, /The strength is here\./);
  assert.match(out, /\$x = \\labstale\[res\]\{412\\,MPa\} \+ 1\$/);
  assert.match(out, /\\textbf\{Bold \\labstale\[res\]\{412\\,MPa\}\}/);
  assert.match(out, /Known~\\cite\{k-b\}\./);
  assert.ok(uses.filter((u) => u.kind === 'value' || u.kind === 'ref').every((u) => u.check));
});

test('one picture of a float with subfigures goes, the float stays', () => {
  const doc = '\\begin{figure}\n\\includegraphics{lab/res/fig/a}\n\\includegraphics{lab/res/fig/b}\n\\caption{Both}\n\\end{figure}\n';
  const info = { slug: 'res', lang: 'en', labels: [], keys: [], values: {}, numbers: {}, section: null, only: { paths: ['lab/res/fig/a'], values: [] } };
  const out = U.applyUses(doc, U.findUses({ 'main.tex': doc }, info));
  assert.doesNotMatch(out, /fig\/a/);
  assert.match(out, /\\begin\{figure\}\n\\includegraphics\{lab\/res\/fig\/b\}\n\\caption\{Both\}/);
});

test('a kept copy in lab/_removed can be deleted for good', async () => {
  await fresh('old');
  await lab.issue(id, 'old', 'manual');
  const r = await lab.remove(id, 'old', {});
  const name = r.kept.split('/').pop();
  assert.ok((await M.overview(id)).kept.some((k) => k.name === name));
  await M.deleteKept(id, name);
  assert.ok(!(await M.overview(id)).kept.some((k) => k.name === name));
  await assert.rejects(M.deleteKept(id, '../evil'), /Invalid/);
});

test('unknown targets are refused and change nothing', async () => {
  await fresh('safe');
  await assert.rejects(M.execute(id, { targets: [{ slug: 'nope' }] }), /not found/);
  await assert.rejects(M.execute(id, { targets: [{ slug: 'safe', item: 'nope' }] }), /No piece/);
  await assert.rejects(M.execute(id, { targets: [] }), /Choose/);
  assert.ok(has('safe', 'fig/a.pdf'));
});

(async () => {
  try {
    U = await import(pathToFileURL(path.join(__dirname, '..', 'public', 'js', 'editor', 'labuses.mjs')).href);
    id = (await P.createSkeleton({ name: 'Manager test' })).id;
    for (const [name, fn] of tests) {
      await fn();
      n++;
      console.log(`ok  ${name}`);
    }
    console.log(`import manager: ${n} of ${tests.length} checks passed`);
  } catch (e) {
    console.error(e);
    process.exitCode = 1;
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
})();
