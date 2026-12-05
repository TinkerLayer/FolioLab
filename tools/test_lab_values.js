'use strict';
// Checks for the values of a report: the catalogue, values calculated from other values, their equations, and reuse
// instead of a second import (no server, no module). Usage: node tools/test_lab_values.js
const assert = require('node:assert/strict');
const os = require('node:os');
const path = require('node:path');
const fs = require('node:fs');
const { pathToFileURL } = require('node:url');

// keep every path the server modules compute away from real data
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'folio-values-test-'));
process.env.FOLIO_PROJECTS_DIR = path.join(tmp, 'projects');
process.env.FOLIO_SUITE_DIR = path.join(tmp, 'projects', '_suite');
process.env.LAB_OUTPUTS = path.join(tmp, 'out');

const P = require('../server/projects');
const lab = require('../server/lab');
const V = require('../server/labvalues');
const M = require('../server/labmanager');
const folio = require('../server/folio');

const b64 = (s) => Buffer.from(s, 'utf8').toString('base64');

function bundle(slug, peak = 412, valley = 338, extra = {}) {
  const values = [
    { key: 'peak', label: 'Peak', latex: `${peak},0\\,N`, text: `${peak}.0 N`, group: 'Forces', eq: 'F_{\\max} = \\max_i F_i', num: peak, unit: 'N' },
    { key: 'valley', label: 'Valley', latex: `${valley},0\\,N`, text: `${valley}.0 N`, group: 'Forces', num: valley, unit: 'N' },
    { key: 'strain', label: 'Strain', latex: '2,5\\,\\%', text: '2.5 %', group: 'Strain' },          // no num: read from the text
    { key: 'zero', label: 'Zero', latex: '0,0\\,N', text: '0.0 N', num: 0, unit: 'N' },
    { key: 'model', label: 'Model', latex: 'linear', text: 'linear' },
  ];
  const tex = values.map((v) => `\\labset{${slug}}{${v.key}}{${v.latex}}% ${v.label}`);
  tex.splice(1, 0, `\\labset{${slug}}{peak-eq}{F_{\\max} = \\max_i F_i}% eq: Peak`);
  return {
    format: lab.FORMAT, slug, title: `Result ${slug}`, module: 'zugversuch', module_version: '1.0.0', lang: 'de',
    items: [{ kind: 'values', file: 'values.tex', values }],
    files: { 'values.tex': b64(`${tex.join('\n')}\n`) }, source: null, ...extra,
  };
}

let id;
let n = 0;
const tests = [];
const test = (name, fn) => tests.push([name, fn]);
const dirOf = (slug) => path.join(lab.labDir(id), slug);
const read = (slug, rel) => fs.readFileSync(path.join(dirOf(slug), rel), 'utf8');
const args = (slug, ...keys) => keys.map((key) => ({ slug, key }));
const clear = async () => {
  for (const b of await lab.list(id)) fs.rmSync(dirOf(b.slug), { recursive: true, force: true });
  await lab.rebuildReferences(id);
};
const valueOf = async (slug, key) => {
  const m = await lab.readManifest(id, slug);
  return m.items.find((i) => i.kind === 'values').values.find((v) => v.key === key);
};

test('the catalogue lists every value of every result and counts its uses, not comments', async () => {
  await clear();
  await lab.save(id, bundle('seil'), 'new', { action: 'test' });
  fs.writeFileSync(path.join(P.filesDir(id), 'kap.tex'), 'A \\labval{seil}{peak} und \\labval{seil}{peak}.\n% \\labval{seil}{valley}\nB 5\\% \\labval{seil}{peak-eq}\n');
  const c = await V.catalogue(id);
  const r = c.results.find((x) => x.slug === 'seil');
  assert.equal(r.values.length, 5);
  assert.equal(r.values.find((v) => v.key === 'strain').num, 2.5, 'read from the printed value');
  assert.equal(r.values.find((v) => v.key === 'strain').unit, '%');
  assert.equal(r.values.find((v) => v.key === 'model').num, undefined);
  assert.deepEqual(c.uses['kap.tex'], { 'seil/peak': 2, 'seil/peak-eq': 1 });
  fs.rmSync(path.join(P.filesDir(id), 'kap.tex'));
});

test('a value printed only in LaTeX still has its number and can be calculated with', async () => {
  await clear();
  const b = bundle('seil');
  b.items[0].values.push({ key: 'area', label: 'Area', latex: '3,2000\\,mm$^2$', text: '' },
    { key: 'hi', label: 'High', latex: '10,0\\,N', text: '' }, { key: 'lo', label: 'Low', latex: '8,0\\,N', text: '' });
  b.files['values.tex'] = b64(`${Buffer.from(b.files['values.tex'], 'base64').toString('utf8')}\\labset{seil}{area}{3,2000\\,mm$^2$}\n\\labset{seil}{hi}{10,0\\,N}\n\\labset{seil}{lo}{8,0\\,N}\n`);
  await lab.save(id, b, 'new', { action: 'test' });
  const area = (await V.catalogue(id)).results.find((x) => x.slug === 'seil').values.find((v) => v.key === 'area');
  assert.deepEqual([area.num, area.unit, area.text], [3.2, 'mm²', '3,2000 mm²']);
  const r = await V.addDerived(id, { op: 'drop', args: args('seil', 'hi', 'lo') });
  assert.equal(r.value.text, '20.0 %');
});

test('percent decline between two values, with its equation and the numbers', async () => {
  await clear();
  await lab.save(id, bundle('seil'), 'new', { action: 'test' });
  const r = await V.addDerived(id, { op: 'drop', args: args('seil', 'peak', 'valley') });
  assert.equal(r.value.text, '18.0 %');         // (412-338)/412 = 17.96 %
  assert.equal(r.value.latex, '18,0\\,\\%');
  assert.match(r.value.eq, /^\\Delta_\{\\%\} = \\frac\{F_\{\\max\} - \\text\{Valley\}\}\{F_\{\\max\}\}/);
  assert.match(r.value.eqn, /\\text\{412,0\\,N\}/);
  const tex = read(r.slug, 'values.tex');
  assert.ok(tex.includes(`\\labset{${r.slug}}{drop-1}{18,0\\,\\%}`));
  assert.ok(tex.includes(`\\labset{${r.slug}}{drop-1-eq}{`));
  assert.ok(tex.includes(`\\labset{${r.slug}}{drop-1-eqn}{`));
  assert.ok(fs.readFileSync(path.join(lab.labDir(id), 'labdata.tex'), 'utf8').includes(`lab/${r.slug}/values`));
});

test('every calculation gives the right number', async () => {
  await clear();
  await lab.save(id, bundle('seil', 200, 150), 'new', { action: 'test' });
  const cases = { drop: ['25.0 %', 2], change: ['-25.0 %', 2], diff: ['50.0 N', 2], ratio: ['1.333', 2], sum: ['350.0 N', 2], mean: ['175.0 N', 2] };
  for (const [op, [want]] of Object.entries(cases)) {
    const r = await V.addDerived(id, { op, args: args('seil', 'peak', 'valley') });
    assert.equal(r.value.text, want, op);
  }
  const three = await V.addDerived(id, { op: 'mean', args: args('seil', 'peak', 'valley', 'zero') });
  assert.equal(three.value.text, '116.7 N');
  assert.match(three.value.eq, /\{3\}$/);
});

test('a calculation that makes no sense is refused and leaves nothing behind', async () => {
  await clear();
  await lab.save(id, bundle('seil'), 'new', { action: 'test' });
  await assert.rejects(V.addDerived(id, { op: 'diff', args: args('seil', 'peak', 'strain') }), /Einheiten|units/);
  await assert.rejects(V.addDerived(id, { op: 'drop', args: args('seil', 'zero', 'peak') }), /null|zero/);
  await assert.rejects(V.addDerived(id, { op: 'diff', args: args('seil', 'peak', 'model') }), /Zahl|number/);
  await assert.rejects(V.addDerived(id, { op: 'diff', args: args('seil', 'peak') }), /takes 2/);
  await assert.rejects(V.addDerived(id, { op: 'nope', args: args('seil', 'peak', 'valley') }), /Unknown/);
  assert.ok(!(await lab.list(id)).some((b) => b.module === V.MODULE), 'no empty result');
});

test('a calculated value follows its sources when they change', async () => {
  await clear();
  await lab.save(id, bundle('seil'), 'new', { action: 'test' });
  const r = await V.addDerived(id, { op: 'drop', args: args('seil', 'peak', 'valley') });
  await lab.save(id, bundle('seil', 400, 300), 'replace', { action: 'test' });
  const v = await valueOf(r.slug, 'drop-1');
  assert.equal(v.text, '25.0 %');
  assert.ok(read(r.slug, 'values.tex').includes('{25,0\\,\\%}'));
  assert.match(v.eqn, /\\text\{400,0\\,N\}/);
});

test('with its source gone it keeps the last number, marked, and comes back with it', async () => {
  await clear();
  await lab.save(id, bundle('seil'), 'new', { action: 'test' });
  const r = await V.addDerived(id, { op: 'drop', args: args('seil', 'peak', 'valley') });
  await lab.remove(id, 'seil', { bin: false });
  let v = await valueOf(r.slug, 'drop-1');
  assert.equal(v.problem, 'missing');
  assert.equal(v.text, '18.0 %');
  assert.ok(read(r.slug, 'values.tex').includes('\\labstale{18,0\\,\\%}'));
  assert.ok(read(r.slug, 'values.tex').includes('drop-1-eq'), 'an equation already in the text keeps printing');
  await lab.save(id, bundle('seil', 400, 300), 'new', { action: 'test' });
  v = await valueOf(r.slug, 'drop-1');
  assert.equal(v.problem, undefined);
  assert.equal(v.text, '25.0 %');
});

test('a calculated value can use an earlier one, and name and decimals can change', async () => {
  await clear();
  await lab.save(id, bundle('seil', 200, 150), 'new', { action: 'test' });
  const a = await V.addDerived(id, { op: 'diff', args: args('seil', 'peak', 'valley') });
  const b = await V.addDerived(id, { op: 'ratio', args: [{ slug: a.slug, key: a.value.key }, { slug: 'seil', key: 'peak' }] });
  assert.equal(b.value.text, '0.250');
  await lab.save(id, bundle('seil', 200, 100), 'replace', { action: 'test' });
  assert.equal((await valueOf(a.slug, b.value.key)).text, '0.500');
  const u = await V.updateDerived(id, a.value.key, { nd: 2, label: 'Spitze minus Tal' });
  assert.equal(u.value.text, '100.00 N');
  assert.equal(u.value.label, 'Spitze minus Tal');
  await assert.rejects(V.updateDerived(id, a.value.key, { args: [{ slug: a.slug, key: b.value.key }, { slug: 'seil', key: 'peak' }] }), /made before/);
});

test('deleting a value takes its equations and its definition', async () => {
  await clear();
  await lab.save(id, bundle('seil'), 'new', { action: 'test' });
  const a = await V.addDerived(id, { op: 'drop', args: args('seil', 'peak', 'valley') });
  const b = await V.addDerived(id, { op: 'diff', args: args('seil', 'peak', 'valley') });
  await M.execute(id, { targets: [{ slug: a.slug, value: 'drop-1' }] });
  const tex = read(a.slug, 'values.tex');
  assert.ok(!tex.includes('drop-1'));
  assert.ok(tex.includes(b.value.key));
  const defs = JSON.parse(read(a.slug, 'derived.json')).values.map((d) => d.key);
  assert.deepEqual(defs, [b.value.key]);
  await M.execute(id, { targets: [{ slug: 'seil', value: 'peak' }] });
  assert.ok(!read('seil', 'values.tex').includes('peak-eq'), 'a module value takes its equation along');
});

test('values of an environment already in the report are reused, not imported again', async () => {
  await clear();
  const stage = 'zugversuch-standard-0123456789ab-de';
  const dir = path.join(P.PROJECTS_DIR, '.staging', 'folio', stage);
  const b = bundle('env-seil');
  fs.mkdirSync(path.join(dir, 'files'), { recursive: true });
  fs.writeFileSync(path.join(dir, 'files', 'values.tex'), Buffer.from(b.files['values.tex'], 'base64'));
  fs.writeFileSync(path.join(dir, 'bundle.json'), JSON.stringify({ ...b, files: ['values.tex'], _hash: 'h1', _env: { project: 'p', module: 'zugversuch', env: 'standard', name: 'Standard' } }));
  const first = await folio.importEnv(id, { source: { type: 'env', stage }, keys: ['value:peak'], mode: 'live' });
  assert.ok(!first.reused);
  const second = await folio.importEnv(id, { source: { type: 'env', stage }, keys: ['value:valley', 'value:strain'], mode: 'live' });
  assert.equal(second.reused, true);
  assert.equal(second.results[0].slug, first.results[0].slug);
  assert.equal((await lab.list(id)).length, 1, 'the library did not grow');
  assert.deepEqual(new Set(second.results[0].pick.values), new Set(['peak', 'valley', 'strain']));
  const other = JSON.parse(fs.readFileSync(path.join(dir, 'bundle.json'), 'utf8'));
  fs.writeFileSync(path.join(dir, 'bundle.json'), JSON.stringify({ ...other, _hash: 'h2' }));
  const changed = await folio.importEnv(id, { source: { type: 'env', stage }, keys: ['value:peak'], mode: 'live' });
  assert.ok(!changed.reused, 'a changed environment is a new result');
  fs.rmSync(dir, { recursive: true, force: true });
});

test('an equation is drawn as MathML, and odd input stays readable', async () => {
  const { texToMathML, plain } = await import(pathToFileURL(path.join(__dirname, '..', 'public', 'js', 'editor', 'mathview.mjs')).href);
  // list captions: symbols become characters, not their command names ("cdot")
  assert.equal(plain(String.raw`(+ im Fenster, $\cdot$ nicht gewertet; $\beta_a$ in $\mu$A, \toprule)`), '(+ im Fenster, · nicht gewertet; βa in µA, toprule)');   // \to is not taken out of \toprule
  const a = texToMathML(String.raw`\overline{\Delta F} = \frac{1}{n}\sum_{i=1}^{n}\left(F_{\mathrm{S},i} - F_{\mathrm{T},i}\right)`);
  for (const tag of ['<mfrac>', '<munderover>', '<mover', 'Δ', '∑']) assert.ok(a.includes(tag), tag);
  assert.ok(!a.includes('\\'));
  const b = texToMathML(String.raw`\Delta_{\%} = \frac{\text{12,3\,N}}{2} \cdot 100\,\%`);
  assert.ok(b.includes('<mtext>12,3') && b.includes('%'));
  assert.ok(texToMathML('\\unknown{x}').includes('\\unknown'));
  for (const odd of ['x}<script>', '\\text{<img src=x>}', '\\unknown{<b>}']) assert.ok(!/<(script|img|b)\b/.test(texToMathML(odd)), `escaped: ${odd}`);
});

(async () => {
  id = (await P.createSkeleton({ name: 'Values test' })).id;
  let failed = 0;
  for (const [name, fn] of tests) {
    try {
      await fn();
      n++;
    } catch (e) {
      failed++;
      console.error(`FAILED: ${name}\n`, e);
    }
  }
  fs.rmSync(tmp, { recursive: true, force: true });
  if (failed) {
    console.error(`${failed} of ${tests.length} failed`);
    process.exit(1);
  }
  console.log(`test_lab_values: ${n} checks passed`);
})();
