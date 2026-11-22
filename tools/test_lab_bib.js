'use strict';
// Bibliography entries of lab/references.bib (server/lab.js): protected title capitals and a sort key for entries without author.
// No server. Usage: node tools/test_lab_bib.js
const assert = require('node:assert/strict');
const { prepareBibEntry, protectCapitals } = require('../server/lab');

const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('capitals after the first letter of a word are protected, the first letter of the title keeps its case', () => {
  assert.equal(protectCapitals('Folio Lab: FTIR'), 'Folio {Lab:} {FTIR}');
  assert.equal(protectCapitals('Ps\\_trans'), 'Ps\\_trans');
  assert.equal(protectCapitals('FTIR of {BaTiO}3 and ISO 6892-1'), '{FTIR} of {BaTiO}3 and {ISO} 6892-1');
  assert.equal(protectCapitals('thermal decomposition of CaCO3'), 'thermal decomposition of {CaCO3}');
  assert.equal(protectCapitals('Eine Norm für Zugversuche'), 'Eine {Norm} für {Zugversuche}');
});

test('protecting twice changes nothing; words already in braces stay', () => {
  for (const t of ['Folio Lab: FTIR', 'The {PS} dataset', 'Mix of $T_g$ and DSC']) {
    const once = protectCapitals(t);
    assert.equal(protectCapitals(once), once, t);
  }
  assert.equal(protectCapitals('The {PS} dataset'), 'The {PS} dataset');
});

test('an entry without author gets a sort key; one with author, organization or key does not', () => {
  const dataset = '@dataset{d1,\n  title = {Folio Lab: FTIR},\n  year = {2026}\n}';
  const out = prepareBibEntry(dataset);
  assert.match(out, /title = \{Folio \{Lab:\} \{FTIR\}\}/);
  assert.match(out, /\n {2}key = \{Folio Lab: FTIR\},\n\}$/);
  assert.match(out, /year = \{2026\},\n/);
  for (const f of ['author = {Schmidt, A.}', 'organization = {ISO}', 'key = {iso}', 'editor = {Meier, B.}']) {
    const e = `@book{b1,\n  ${f},\n  title = {A Book},\n}`;
    const o = prepareBibEntry(e);
    assert.equal((o.match(/\bkey =/g) || []).length, f.startsWith('key') ? 1 : 0, f);
  }
});

test('the key of the entry and the other fields stay as they are (saved reports keep resolving)', () => {
  const e = '@misc{ftir-2026,\n  title = {Folio Lab: FTIR},\n  url = {https://example.org/x_y},\n  urldate = {2026-01-01}\n}';
  const o = prepareBibEntry(e);
  assert.match(o, /^@misc\{ftir-2026,/);
  assert.match(o, /url = \{https:\/\/example\.org\/x_y\}/);
  assert.match(o, /urldate = \{2026-01-01\}/);
  assert.equal(prepareBibEntry(o), o, 'idempotent');
});

test('entries without a title and unbalanced titles are left alone', () => {
  assert.equal(prepareBibEntry('@misc{k,\n  author = {A},\n  year = {2020}\n}'), '@misc{k,\n  author = {A},\n  year = {2020}\n}');
  assert.doesNotThrow(() => prepareBibEntry('@misc{k,\n  title = {Broken {Title}\n}'));
});

test('the same work from two modules (same DOI, other key) is listed once and both keys resolve', () => {
  const { mergeBibEntries } = require('../server/lab');
  const a = '@article{tga-savgol,\n  author = {Savitzky, A.},\n  title = {Smoothing},\n  doi = {10.1021/AC60214A047}\n}';
  const b = '@article{savitzky1964,\n  author = {Savitzky, Abraham},\n  title = {Smoothing},\n  doi = {https://doi.org/10.1021/ac60214a047}\n}';
  const c = '@misc{other,\n  title = {No DOI},\n}';
  const d = '@misc{other,\n  title = {Same key again},\n}';
  const out = mergeBibEntries([a, c, b, d]);
  assert.equal(out.length, 2);
  assert.match(out[0], /^@article\{tga-savgol,\n {2}ids = \{savitzky1964\},/);
  assert.doesNotMatch(out.join('\n'), /@article\{savitzky1964/);
  assert.match(out[1], /^@misc\{other,/);
  assert.doesNotMatch(out[1], /Same key again/);
});

test('entries without a DOI are never merged', () => {
  const { mergeBibEntries } = require('../server/lab');
  assert.equal(mergeBibEntries(['@misc{a,\n  title = {T},\n}', '@misc{b,\n  title = {T},\n}']).length, 2);
});

let failed = 0;
for (const [name, fn] of tests) {
  try {
    fn();
  } catch (e) {
    failed++;
    console.error(`FAIL ${name}\n  ${e.message}`);
  }
}
console.log(failed ? `${failed} of ${tests.length} failed` : `ok: ${tests.length} checks`);
process.exit(failed ? 1 : 0);
