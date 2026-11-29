'use strict';
// A new revision of a result keeps the files the report still names (server/lab.js keepUsedFiles): a chart inserted with
// Daten → Diagramm reads lab/<slug>/<file>.csv, and a refresh whose result no longer has that file must not leave the
// chart empty. Runs on a temporary projects folder, never on the user's projects:  node tools/test_lab_kept.js
const os = require('os');
const path = require('path');
const fs = require('fs');
const assert = require('assert');

const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'folio-kept-'));
process.env.FOLIO_PROJECTS_DIR = TMP;
const P = require('../server/projects');
const lab = require('../server/lab');
const modules = require('../server/modules');

const b64 = (s) => Buffer.from(s).toString('base64');
function bundle(value, files) {
  return {
    format: lab.FORMAT, module: 'testmod', module_name: 'Test', title: 'Probe', slug: 'probe', lang: 'de',
    created: '2026-11-28T00:00:00Z',
    items: [{ kind: 'values', values: [{ key: 'rm', label: 'Rm', text: `${value} MPa` }] }],
    files: { 'values.tex': b64(`\\labset{probe}{rm}{${value}}\n`), ...files },
    source: { request: { a: 1 } },
  };
}

(async () => {
  let ok = 0;
  try {
    const { id } = await P.createProject({ name: 'Kept files test' });
    modules.get = async () => ({ id: 'testmod', version: '9.9.9', bundle: {} });
    modules.call = async () => bundle(501, {});                  // the new result has neither the data nor the figure

    await lab.save(id, bundle(480, { 'data-messreihe.csv': b64('V_mL;pH\n0;3\n1;4\n'), 'fig/kurve.pdf': b64('%PDF-1.4 x'),
      'data-alt.csv': b64('a;b\n1;2\n') }));
    const root = P.filesDir(id);
    fs.mkdirSync(path.join(root, 'kapitel'), { recursive: true });
    fs.writeFileSync(path.join(root, 'main.tex'), '\\addplot+[mark=*] table[x=V_mL, y=pH, col sep=semicolon] {lab/probe/data-messreihe.csv};\n');
    fs.writeFileSync(path.join(root, 'kapitel', 'b.tex'), '\\includegraphics[width=\\linewidth]{lab/probe/fig/kurve}\n% lab/probe/data-messreihe.csv\n');

    const m = await lab.refresh(id, 'probe');
    const dir = path.join(root, 'lab', 'probe');
    assert.strictEqual(fs.readFileSync(path.join(dir, 'data-messreihe.csv'), 'utf8'), 'V_mL;pH\n0;3\n1;4\n');
    assert.ok(fs.existsSync(path.join(dir, 'fig', 'kurve.pdf')), 'a figure named without its extension is kept');
    assert.ok(!fs.existsSync(path.join(dir, 'data-alt.csv')), 'a file nothing names goes with the old revision');
    assert.deepStrictEqual(m.kept_files, [
      { file: 'data-messreihe.csv', used_in: ['kapitel/b.tex', 'main.tex'] },
      { file: 'fig/kurve.pdf', used_in: ['kapitel/b.tex'] },
    ]);
    assert.ok((m.bundle_warnings || []).some((w) => w.where === 'kept file' && /data-messreihe\.csv/.test(w.msg)));
    assert.match(fs.readFileSync(path.join(dir, 'values.tex'), 'utf8'), /\{501\}/);
    ok++;

    // a file the new result brings itself is not "kept": the new one wins
    modules.call = async () => bundle(502, { 'data-messreihe.csv': b64('V_mL;pH\n0;5\n') });
    const m2 = await lab.refresh(id, 'probe');
    assert.strictEqual(fs.readFileSync(path.join(dir, 'data-messreihe.csv'), 'utf8'), 'V_mL;pH\n0;5\n');
    assert.deepStrictEqual((m2.kept_files || []).map((k) => k.file), ['fig/kurve.pdf']);
    ok++;

    // nothing names the result any more: nothing is kept
    fs.writeFileSync(path.join(root, 'main.tex'), 'leer\n');
    fs.writeFileSync(path.join(root, 'kapitel', 'b.tex'), 'leer\n');
    const m3 = await lab.refresh(id, 'probe');
    assert.ok(!m3.kept_files || !m3.kept_files.length);
    assert.ok(!fs.existsSync(path.join(dir, 'fig', 'kurve.pdf')));
    ok++;
    console.log(`lab kept files: ${ok} checks OK`);
  } catch (e) {
    console.error(e);
    process.exitCode = 1;
  } finally {
    fs.rmSync(TMP, { recursive: true, force: true });
  }
})();
