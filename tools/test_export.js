'use strict';
// Export (server/exporter.js): synthetic environments only, no server needed.
// Usage: node tools/test_export.js
const fs = require('fs');
const os = require('os');
const path = require('path');
const assert = require('assert');
const crypto = require('crypto');

// keep every path the server modules compute away from real data
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'folio-export-test-'));
process.env.FOLIO_PROJECTS_DIR = path.join(dir, 'projects');
process.env.FOLIO_SUITE_DIR = path.join(dir, 'projects', '_suite');
process.env.LAB_OUTPUTS = path.join(dir, 'out');

const X = require('../server/exporter');
const { readZip } = require('../server/zip');
const sha = (b) => crypto.createHash('sha256').update(b).digest('hex');

const TABLE = String.raw`\begin{table}[htbp]\centering
\caption{Kennwerte}\label{tab:x}
\begin{tabular}{@{}l S[table-format=2.1] l@{}}
\toprule
Grösse & {Wert} & Einheit \\
\midrule
$R_\mathrm{p}$ & 12,5 & \si{\ohm\centi\metre\squared} \\
\multicolumn{2}{l}{$i_\mathrm{corr}$ \cite{stern1957}} & µA \\
\bottomrule
\end{tabular}
\end{table}`;
const BIB1 = '@article{stern1957,\n  author = {Stern, M. and Geary, A. L.},\n  title = {{Electrochemical Polarization}},\n  journal = {J. Electrochem. Soc.},\n  year = {1957},\n  doi = {10.1149/1.2428496}\n}\n\n@book{bard,\n  author = {Bard, A. J. and Faulkner, L. R.},\n  title = {Electrochemical Methods},\n  publisher = {Wiley},\n  year = {2001}\n}\n';
const BIB2 = '@book{bard,\n  author = {Bard, A. J.},\n  title = {Electrochemical Methods},\n  year = {2001}\n}\n';

function bundle(n) {
  return {
    format: 'folio-lab-bundle/1', module: 'werkstoffe', module_name: 'Werkstoffe', title: `Probe ${n}`, lang: 'de', summary: 'Tafel-Auswertung',
    created: '2026-12-05T10:00:00',
    items: [
      { kind: 'figure', id: 'tafel', file: 'fig/tafel.pdf', preview: 'fig/tafel.png', caption: 'Tafel-Diagramm mit $\\beta_a$ \\cite{stern1957}', cites: ['stern1957'] },
      { kind: 'figure', id: 'ocp', file: 'fig/ocp.pdf', preview: 'fig/ocp.png', caption: 'OCP', cites: [] },
      { kind: 'table', id: 'kenn', file: 'kenn.tex', caption: 'Kennwerte', cites: ['stern1957'] },
      { kind: 'data', id: 'tafel', file: 'data/tafel.csv', columns: ['E_V', 'i_Acm2'], labels: { E_V: 'E (V)' }, rows: 3, description: 'Messpunkte' },
      { kind: 'text', id: 'methods', file: 'text-methods.tex', title: 'Methoden', cites: ['bard'] },
      { kind: 'values', file: 'values.tex', values: [
        { key: 'icorr', label: '$i_\\mathrm{corr}$', latex: '\\SI{1.10}{\\micro\\ampere\\per\\centi\\metre\\squared}', text: '1.10 µA/cm²', num: 1.1, unit: 'µA/cm²', eq: 'i_\\mathrm{corr} = \\frac{B}{R_\\mathrm{p}}', eqn: '1.10 = 26/23.6', group: 'tafel', cites: ['stern1957'] },
        { key: 'ba', label: '$\\beta_a$', latex: '60', text: '60 mV', kind: 'measured', group: 'tafel' },
        { key: 'ki', label: '$w$: Intervall 95 % (±)', latex: '3\\,\\%', text: '3 %', kind: 'given' },
    { key: 'note', label: 'Hinweis; mit "Anführung"', latex: 'x', text: 'a;b', kind: 'given' },
      ] },
      { kind: 'citation', key: 'stern1957', title: 'Electrochemical Polarization' },
      { kind: 'citation', key: 'bard', title: 'Electrochemical Methods' },
    ],
    files: ['fig/tafel.pdf', 'fig/tafel.png', 'fig/ocp.pdf', 'fig/ocp.png', 'kenn.tex', 'data/tafel.csv', 'text-methods.tex', 'values.tex', 'refs.bib'],
    source: { request: { tool: 'korrosion', item: 'abc' }, files: { 'probe.txt': '' } },
  };
}
const FILES = (bib) => ({
  'fig/tafel.pdf': Buffer.from('%PDF-1.4 tafel'), 'fig/tafel.png': Buffer.from([0x89, 0x50, 0x4e, 0x47, 1]), 'fig/ocp.pdf': Buffer.from('%PDF-1.4 ocp'),
  'fig/ocp.png': Buffer.from([0x89, 0x50, 0x4e, 0x47, 2]), 'kenn.tex': Buffer.from(TABLE), 'data/tafel.csv': Buffer.from('E_V,i_Acm2\n-0.5,1e-6\n'),
  'text-methods.tex': Buffer.from('Die Messung folgte ,,ASTM~G5`` \\cite{bard}: \\labval{x}{icorr}, $\\labval{x}{icorr-eq}$ und \\labval{x}{fehlt}.'), 'values.tex': Buffer.from('\\labset{x}{icorr}{1.10}\n'), 'refs.bib': Buffer.from(bib),
});
const RAW = Buffer.from('E/V;I/A\n-0.5;1e-6\n');

function unzip(buf) {
  const out = {};
  for (const e of readZip(buf)) out[e.name.slice(e.name.indexOf('/') + 1)] = e.data;
  return out;
}

// ---- plain text, tables, names
assert.strictEqual(X.plainTex('Tafel $\\beta_a$ \\cite{a,b} bei 25\\,\\textdegree C, 10^{-3} A/cm^2'), 'Tafel βa [a, b] bei 25 ° C, 10⁻³ A/cm²');
assert.strictEqual(X.plainTex('\\frac{B}{R_\\mathrm{p}} --- 50\\%'), 'B/(Rp) — 50%');
// characters the reports write (labbundle.tex_escape) come back as they were
for (const [tex, txt] of [['s/$\\surd$n', 's/√n'], ['a$\\equiv$b', 'a≡b'], ['\\l{}\\L{}\\o{}\\O{}', 'łŁøØ'], ['5\\,\\$', '5 $'], ['a\\textbar{}b', 'a|b'], ['a\\textasciicircum{}2', 'a^2'], ['C:\\textbackslash{}x', 'C:\\x'],
  ["5$'$ 6$''$", '5′ 6″'], ['\\Delta G^{\\ddagger}', 'Δ G‡'], ['Ag^+ + Cl^- \\longrightarrow AgCl', 'Ag⁺ + Cl⁻ → AgCl'], ['\\mathrm{SO_4^{2-}}, 10^{-3}, x^{+2}', 'SO₄²⁻, 10⁻³, x⁺²'],
  ['\\bar{w} = \\overline{x}/\\hat{\\beta}', 'w\u0304 = x\u0304/β\u0302'], ['\\overline{AB}', 'AB']]) assert.strictEqual(X.plainTex(tex), txt);
assert.strictEqual(X.plainTex('kept % a comment'), 'kept');
const rows = X.tabularRows(TABLE);
assert.deepStrictEqual(rows[0], ['Grösse', 'Wert', 'Einheit']);
assert.deepStrictEqual(rows[2], ['icorr [stern1957]', '', 'µA']);
assert.strictEqual(rows.length, 3);
assert.strictEqual(X.tabularRows('no table'), null);
assert.strictEqual(X.safeName('a/b:c*?'), 'a_b_c_');
assert.strictEqual(X.safeName('CON'), 'item');
assert.strictEqual(X.safeName('  ..  '), 'item');
assert.deepStrictEqual(X.bibEntries(BIB1).map((e) => e.key), ['stern1957', 'bard']);

// ---- everything of one environment, a selection of another
const f1 = FILES(BIB1);
const f2 = FILES(BIB2);
const out = X.assemble({
  lang: 'de', project: { id: 'p1', name: 'Gruppe 1' }, now: new Date('2026-12-05T12:00:00Z'),
  envs: [
    { module: 'werkstoffe', module_name: 'Werkstoffe', module_version: '0.16.0', env: 'standard', env_name: 'Standard', bundle: bundle(1), read: (r) => f1[r] || null, raw: [{ name: 'probe.txt', data: RAW }], keys: null },
    { module: 'werkstoffe', module_name: 'Werkstoffe', module_version: '0.16.0', env: 'b2', env_name: 'Standard', bundle: bundle(2), read: (r) => f2[r] || null, raw: [],
      keys: ['item:tafel', 'value:icorr', 'item:gone'] },
  ],
});
const z = unzip(require('../server/zip').createZip(out.entries));
const names = Object.keys(z).sort();
const A = 'Werkstoffe/Standard/';
const B = 'Werkstoffe/Standard (2)/';
for (const n of ['LIESMICH.md', 'manifest.json', 'quellen/literatur.bib', 'quellen/quellen.md',
  `${A}INHALT.md`, `${A}bundle.json`, `${A}quellen.bib`, `${A}abbildungen/tafel.pdf`, `${A}abbildungen/tafel.png`, `${A}abbildungen/ocp.pdf`,
  `${A}tabellen/kenn.tex`, `${A}tabellen/kenn.csv`, `${A}daten/tafel.csv`, `${A}texte/methods.tex`, `${A}texte/methods.txt`,
  `${A}werte/werte.csv`, `${A}werte/werte.json`, `${A}werte/values.tex`, `${A}messdaten/probe.txt`,
  `${B}abbildungen/tafel.pdf`, `${B}daten/tafel.csv`, `${B}werte/werte.csv`]) assert.ok(z[n], `missing ${n}\n${names.join('\n')}`);
// the selection leaves the rest out
assert.ok(!z[`${B}abbildungen/ocp.pdf`] && !z[`${B}tabellen/kenn.tex`] && !z[`${B}texte/methods.tex`]);
assert.ok(!names.some((n) => n.startsWith(`${B}messdaten/`)));
// the original measurement file is unchanged
assert.ok(z[`${A}messdaten/probe.txt`].equals(RAW));
// values: header, the selection, quoting of ';' and '"'
const w1 = z[`${A}werte/werte.csv`].toString('utf8');
assert.ok(w1.startsWith('\ufeffSchlüssel;Gruppe;Grösse;Wert;Zahl;Einheit;Gleichung'));
assert.ok(w1.includes('icorr;tafel;icorr;1.10 µA/cm²;1,1;µA/cm²;icorr = B/(Rp);1.10 = 26/23.6;;stern1957;'));
assert.ok(w1.includes(';w: Intervall 95 % (±);3 %;'), 'a per cent sign in a name is not a comment');
assert.ok(z[`${A}INHALT.md`].toString('utf8').includes('| w: Intervall 95 % (±) | 3 % |'));
assert.ok(w1.includes('"Hinweis; mit ""Anführung"""') && w1.includes('"a;b"'));
const w2 = z[`${B}werte/werte.csv`].toString('utf8').trim().split('\r\n');
assert.strictEqual(w2.length, 2);
assert.deepStrictEqual(JSON.parse(z[`${B}werte/werte.json`]).map((v) => v.key), ['icorr']);
// table CSV read from LaTeX
assert.ok(z[`${A}tabellen/kenn.csv`].toString('utf8').includes('Grösse;Wert;Einheit'));
// plain text: values instead of \labval, German quotes, function names kept
assert.strictEqual(z[`${A}texte/methods.txt`].toString('utf8'), 'Die Messung folgte „ASTM G5“ [bard]: 1.10 µA/cm², icorr = B/(Rp) und fehlt.\n');
assert.strictEqual(X.plainTex('F_\\max = \\max_i \\lvert F_i \\rvert, \\{a\\}'), 'Fmax = max i | Fi |, {a}');
// sources: each key once overall, the first entry wins; who uses it
const lit = z['quellen/literatur.bib'].toString('utf8');
assert.strictEqual((lit.match(/@book\{bard,/g) || []).length, 1);
assert.ok(lit.includes('Faulkner'));
const q = z['quellen/quellen.md'].toString('utf8');
assert.ok(q.includes('`stern1957` Stern, M. and Geary, A. L.. (1957). Electrochemical Polarization. J. Electrochem. Soc. <https://doi.org/10.1149/1.2428496>'), q);
assert.ok(q.includes('[Werkstoffe/Standard](../Werkstoffe/Standard/INHALT.md); [Werkstoffe/Standard (2)](../Werkstoffe/Standard%20(2)/INHALT.md)'), q);
// the bibliography of an environment is whole even when only a figure is chosen
assert.ok(z[`${B}quellen.bib`]);
// manifest: every file with its checksum, the unknown key as a warning
const man = JSON.parse(z['manifest.json']);
assert.strictEqual(man.format, 'folio-lab-export/1');
for (const f of man.files) assert.strictEqual(sha(z[f.path]), f.sha256, f.path);
assert.strictEqual(man.files.length, names.length - 1);
assert.ok(man.warnings.some((w) => w.includes('item:gone')));
assert.deepStrictEqual(man.environments[1].figures, ['tafel']);
assert.strictEqual(man.environments[0].measurements[0].sha256, sha(RAW));
// contents list and readme
const inh = z[`${A}INHALT.md`].toString('utf8');
assert.ok(inh.includes('**tafel**: Tafel-Diagramm mit βa [stern1957]') && inh.includes(sha(RAW)) && inh.includes('0.16.0'));
assert.ok(z['LIESMICH.md'].toString('utf8').includes('| Werkstoffe 0.16.0 | [Standard](Werkstoffe/Standard/INHALT.md) | 2 | 1 | 1 | 4 | 1 | 1 | 2 |'));
// bundle.json without file contents, with the request
const bj = JSON.parse(z[`${A}bundle.json`]);
assert.deepStrictEqual(bj.source, { request: { tool: 'korrosion', item: 'abc' }, files: ['probe.txt'] });
assert.ok(!JSON.stringify(bj).includes('PDF-1.4'));

// ---- English names
const en = unzip(require('../server/zip').createZip(X.assemble({ lang: 'en', envs: [{ module: 'm', module_name: 'M', env: 'e', env_name: 'E', bundle: bundle(1), read: (r) => f1[r] || null, raw: [], keys: null }] }).entries));
for (const n of ['README.md', 'sources/literature.bib', 'sources/sources.md', 'M/E/CONTENTS.md', 'M/E/figures/tafel.pdf', 'M/E/values/values.csv', 'M/E/sources.bib']) assert.ok(en[n], `missing ${n}`);
assert.ok(en['M/E/values/values.csv'].toString('utf8').startsWith('\ufeffkey,group,quantity'));

// ---- the route: environment store of the active project, raw files from raw/
(async () => {
  const suite = require('../server/suite');
  const s = await suite.list();
  const edir = path.join(suite.SUITE_DIR, 'projects', s.active, 'env', 'werkstoffe', 'standard');
  fs.mkdirSync(path.join(edir, 'raw'), { recursive: true });
  const rid = `${sha(RAW).slice(0, 16)}-Probe 1.txt`;                                // stored names keep their spaces
  const RAW2 = Buffer.from('E;I\n0,1;2e-6\n');
  const rid2 = `${sha(RAW2).slice(0, 16)}-M3 PDP.txt`;                                 // a second curve (overlay), not in the bundle source
  fs.writeFileSync(path.join(edir, 'raw', rid), RAW);
  fs.writeFileSync(path.join(edir, 'raw', rid2), RAW2);
  fs.writeFileSync(path.join(edir, 'raw', 'deadbeefdeadbeef-alt.txt'), 'old');        // no longer used by the page
  fs.writeFileSync(path.join(edir, 'manifest.json'), JSON.stringify({ id: 'standard', name: 'Standard', raw: { [rid]: { name: 'Probe 1.txt', sha256: sha(RAW) }, [rid2]: { name: 'M3 PDP.txt' }, 'deadbeefdeadbeef-alt.txt': { name: 'alt.txt' } } }));
  fs.writeFileSync(path.join(edir, 'state.json'), JSON.stringify({ items: { a: { raw: rid, file: 'Probe 1.txt' }, b: { raw: rid2 }, c: { raw: '../../suite.json' } } }));
  const folio = require('../server/folio');
  const modules = require('../server/modules');
  const stage = path.join(dir, 'stage');
  for (const [rel, b] of Object.entries(f1)) {
    fs.mkdirSync(path.dirname(path.join(stage, rel)), { recursive: true });
    fs.writeFileSync(path.join(stage, rel), b);
  }
  modules.get = async () => ({ id: 'werkstoffe', name: 'Werkstoffe', name_en: 'Materials', version: '0.16.0' });
  folio.envPieces = async () => ({ stage: 'st' });
  folio.stageBundle = async () => bundle(1);
  folio.stageFile = async (st, rel) => path.join(stage, rel);
  const r = await X.zip({ lang: 'en', envs: [{ module: 'werkstoffe', env: 'standard', keys: null }] });
  const zz = unzip(r.buffer);
  assert.ok(/^FolioLab-Export .*\.zip$/.test(r.filename), r.filename);
  assert.ok(zz['Materials/Standard/measurements/Probe 1.txt'].equals(RAW));
  assert.ok(zz['Materials/Standard/measurements/M3 PDP.txt'].equals(RAW2));
  assert.ok(!Object.keys(zz).some((n) => n.includes('alt.txt') || n.includes('suite.json')));
  const r2 = await X.zip({ lang: 'de', envs: [{ module: 'werkstoffe', env: 'standard', keys: ['value:icorr'], raw: false }] });
  const z2 = unzip(r2.buffer);
  assert.ok(!Object.keys(z2).some((n) => n.includes('messdaten/')) && z2['Werkstoffe/Standard/werte/werte.csv']);
  await assert.rejects(X.zip({ envs: [] }), /mindestens eine Umgebung/);
  await assert.rejects(X.zip({ envs: [{ module: '../x', env: 'standard' }] }), /Invalid/);
  fs.rmSync(dir, { recursive: true, force: true });
  console.log('test_export: all checks passed');
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
