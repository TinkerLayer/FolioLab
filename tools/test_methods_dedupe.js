'use strict';
// Repeated methods text: later entries refer back to the first one, only for what is really the same in print.
// No server and no LaTeX: planDedupe works on an in-memory project.
// Usage: node tools/test_methods_dedupe.js
const assert = require('node:assert/strict');
const os = require('node:os');
const path = require('node:path');
const fs = require('node:fs');

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'folio-dedupe-test-'));
process.env.FOLIO_PROJECTS_DIR = path.join(tmp, 'projects');
process.env.FOLIO_SUITE_DIR = path.join(tmp, 'projects', '_suite');
process.env.LAB_OUTPUTS = path.join(tmp, 'out');

const D = require('../server/methodsdedupe');

const BIB = `@manual{iso, title={ISO 527-2}, year={2012}}
@software{sw-a, title={Folio Lab}, version={1.0}}
@software{sw-b, title={Folio Lab}, version={1.0}}
@software{sw-c, title={Folio Lab}, version={2.0}}
@misc{data-a, title={Run A}}
@misc{data-b, title={Run B}}
`;
const S1 = 'Die Zugprüfung erfolgte an einer Probe nach ISO 527-2~\\cite{iso} bei Raumtemperatur im Normklima.';
const S2 = (slug) => `Die Prüfgeschwindigkeit betrug \\labval{${slug}}{v} und wurde konstant gehalten.`;
const S3 = (key) => `Ausgewertet wurde die Kurve mit der Software Folio Lab in der aktuellen Fassung~\\cite{${key}}.`;

/** A result with three sentences; over: {v, sw, lang, third, extra} */
function result(files, slug, over = {}) {
  const lang = over.lang || 'de';
  const texts = [S1, S2(slug), over.third || S3(over.sw || 'sw-a')];
  const steps = texts.map((t, i) => ({ id: `s${i + 1}`, title: `S${i + 1}`, short: true, par: 0, file: `methods/s${i + 1}.tex` }));
  texts.forEach((t, i) => { files[`lab/${slug}/methods/s${i + 1}.tex`] = `${t}\n`; });
  files[`lab/${slug}/text-methodik.tex`] = `${texts.join(' ')}\n`;
  files[`lab/${slug}/values.tex`] = `\\labset{${slug}}{v}{${over.v || '1\\,mm/min'}}% speed\n`;
  files[`lab/${slug}/bundle.json`] = JSON.stringify({
    slug, lang, ...(over.fork ? { fork: over.fork } : {}),
    items: [{ kind: 'figure', id: 'f', label: `fig:${slug}`, file: 'f.pdf' }, { kind: 'text', id: 'methodik', title: 'Methodik', methods: true, file: 'text-methodik.tex', steps }],
  });
}
const fig = (slug) => `\\begin{figure}[htbp]\n\\includegraphics{lab/${slug}/f}\n\\caption{C}\n\\label{fig:${slug}}\n\\end{figure}\n`;
const meth = (slug) => `\\input{lab/${slug}/text-methodik}\n`;
const doc = (body) => `\\documentclass{article}\n\\input{lab/labdata}\n\\begin{document}\n${body}\\end{document}\n`;
async function plan(files) {
  files['lab/references.bib'] = BIB;
  return D.planDedupe(async (rel) => (rel in files ? files[rel] : null), 'main.tex');
}

(async () => {
  // everything identical (values and sources by content, not by key): one sentence
  {
    const f = {};
    result(f, 'a');
    result(f, 'b', { sw: 'sw-b' });
    f['main.tex'] = doc(fig('a') + meth('a') + fig('b') + meth('b'));
    const p = await plan(f);
    assert.equal(p.entries, 1);
    assert.equal(p.steps, 3);
    const t = p.extra['lab/_dedupe/m1.tex'];
    assert.match(t, /Die Methodik entspricht der zu Abbildung~\\ref\{fig:a\}\./);
    assert.doesNotMatch(t, /Zugprüfung|Prüfgeschwindigkeit|Soweit/);
    assert.equal(p.origin['lab/_dedupe/m1.tex'], 'lab/b/text-methodik.tex');
    const out = D.applyChanges(f['main.tex'], p.changes);
    assert.match(out, /\\input\{lab\/a\/text-methodik\}/, 'the first entry stays whole');
    assert.match(out, /\\input\{lab\/_dedupe\/m1\}/);
    assert.doesNotMatch(out, /\\input\{lab\/b\/text-methodik\}/);
  }
  // a changed value stays, the rest refers back
  {
    const f = {};
    result(f, 'a');
    result(f, 'b', { v: '5\\,mm/min' });
    f['main.tex'] = doc(fig('a') + meth('a') + fig('b') + meth('b'));
    const p = await plan(f);
    assert.equal(p.steps, 2);
    const t = p.extra['lab/_dedupe/m1.tex'];
    assert.match(t, /Soweit nicht anders angegeben, entspricht die Methodik der zu Abbildung~\\ref\{fig:a\}\./);
    assert.match(t, /\\labval\{b\}\{v\}/);
    assert.doesNotMatch(t, /Zugprüfung/);
  }
  // a different source is a difference
  {
    const f = {};
    result(f, 'a');
    result(f, 'b', { sw: 'sw-c' });
    f['main.tex'] = doc(fig('a') + meth('a') + fig('b') + meth('b'));
    const p = await plan(f);
    assert.equal(p.steps, 2);
    assert.match(p.extra['lab/_dedupe/m1.tex'], /\\cite\{sw-c\}/);
  }
  // nothing in common, one entry only, or a commented-out entry: nothing changes
  {
    const f = {};
    result(f, 'a');
    f['main.tex'] = doc(fig('a') + meth('a'));
    assert.equal((await plan(f)).changes.length, 0);
    result(f, 'b');
    f['main.tex'] = doc(fig('a') + meth('a') + fig('b') + '% ' + meth('b'));
    assert.equal((await plan(f)).changes.length, 0);
    f['main.tex'] = doc('\\iffalse\n' + fig('a') + meth('a') + '\\fi\n' + fig('b') + meth('b'));
    assert.equal((await plan(f)).changes.length, 0, 'a text that is not printed is no target');
  }
  // the back-reference must save text
  {
    const f = {};
    result(f, 'a', { third: 'Kurz~\\cite{iso}.' });
    result(f, 'b', { v: '5\\,mm/min', third: 'Kurz~\\cite{iso}.' });
    for (const s of ['a', 'b']) {
      const st = JSON.parse(f[`lab/${s}/bundle.json`]);
      st.items[1].steps = st.items[1].steps.slice(1);
      f[`lab/${s}/bundle.json`] = JSON.stringify(st);
      f[`lab/${s}/text-methodik.tex`] = `${S2(s)} Kurz~\\cite{iso}.\n`;
    }
    f['main.tex'] = doc(fig('a') + meth('a') + fig('b') + meth('b'));
    assert.equal((await plan(f)).changes.length, 0);
  }
  // a third entry points at the entry that really holds the text, English wording, order of the document decides
  {
    const f = {};
    result(f, 'a', { lang: 'en' });
    result(f, 'b', { lang: 'en' });
    result(f, 'c', { lang: 'en' });
    f['main.tex'] = doc(fig('c') + meth('c') + fig('a') + meth('a') + fig('b') + meth('b'));
    const p = await plan(f);
    assert.equal(p.entries, 2);
    for (const t of Object.values(p.extra)) assert.match(t, /The method is the same as for Figure~\\ref\{fig:c\}\./);
  }
  // sentences from two earlier entries name both
  {
    const f = {};
    result(f, 'a');
    result(f, 'b', { v: '5\\,mm/min', third: 'Der dritte Satz dieses Eintrags ist nur hier zu finden und anders.' });
    result(f, 'c', { v: '5\\,mm/min' });
    f['main.tex'] = doc(fig('a') + meth('a') + fig('b') + meth('b') + fig('c') + meth('c'));
    const p = await plan(f);
    const t = Object.values(p.extra).find((x) => /text-methodik/.test(x) && /lab\/c\//.test(x));
    assert.match(t, /Abbildung~\\ref\{fig:a\} und Abbildung~\\ref\{fig:b\}/);
  }
  // the same methods file twice, and a variant of a result: the float of the family is the anchor
  {
    const f = {};
    result(f, 'a');
    result(f, 'a-v', { fork: { of: 'a', item: 'f' } });
    result(f, 'b');
    f['main.tex'] = doc(fig('a-v') + meth('a') + fig('b') + meth('b') + meth('b'));
    const p = await plan(f);
    assert.equal(p.entries, 2);
    assert.match(p.extra['lab/_dedupe/m1.tex'], /\\ref\{fig:a-v\}/);
    assert.match(p.extra['lab/_dedupe/m2.tex'], /\\ref\{fig:a-v\}/);
    assert.equal(p.changes.length, 2);
  }
  // no float to point at
  {
    const f = {};
    result(f, 'a');
    result(f, 'b');
    f['main.tex'] = doc(meth('a') + meth('b'));
    assert.match((await plan(f)).extra['lab/_dedupe/m1.tex'], /Die Methodik entspricht der oben beschriebenen\./);
  }
  // a sentence with a label someone refers to stays; an unused label does not hold it back
  {
    const f = {};
    const eq = (slug) => `Die Spannung folgt aus \\begin{equation}\\sigma = F/A \\label{eq:${slug}}\\end{equation} für alle Proben dieser Reihe.`;
    result(f, 'a', { third: eq('a') });
    result(f, 'b', { third: eq('b') });
    f['main.tex'] = doc(fig('a') + meth('a') + fig('b') + meth('b') + 'Siehe \\eqref{eq:b}.\n');
    let p = await plan(f);
    assert.match(p.extra['lab/_dedupe/m1.tex'], /\\label\{eq:b\}/);
    f['main.tex'] = doc(fig('a') + meth('a') + fig('b') + meth('b'));
    p = await plan(f);
    assert.doesNotMatch(p.extra['lab/_dedupe/m1.tex'], /equation/);
  }
  // sections pulled in with \input are followed; a change lands in the file that holds the line
  {
    const f = {};
    result(f, 'a');
    result(f, 'b');
    f['main.tex'] = doc('\\input{chapters/one}\n\\input{chapters/two}\n');
    f['chapters/one.tex'] = fig('a') + meth('a');
    f['chapters/two.tex'] = fig('b') + meth('b');
    const p = await plan(f);
    assert.equal(p.changes.length, 1);
    assert.equal(p.changes[0].file, 'chapters/two.tex');
  }
  // a text that no longer matches its steps is compared as a whole
  {
    const f = {};
    result(f, 'a');
    result(f, 'b', { v: '5\\,mm/min' });
    f['lab/b/text-methodik.tex'] = `${S1} Von Hand geänderter Text.\n`;
    f['main.tex'] = doc(fig('a') + meth('a') + fig('b') + meth('b'));
    assert.equal((await plan(f)).changes.length, 0);
  }
  // the build folder: only the copy changes, and switching off restores the full text
  {
    const build = path.join(tmp, 'build');
    const f = {};
    result(f, 'a');
    result(f, 'b');
    f['main.tex'] = doc(fig('a') + meth('a') + fig('b') + meth('b'));
    f['lab/references.bib'] = BIB;
    for (const [rel, t] of Object.entries(f)) {
      fs.mkdirSync(path.dirname(path.join(build, rel)), { recursive: true });
      fs.writeFileSync(path.join(build, rel), t);
    }
    const r = await D.applyToBuild(build, 'main.tex');
    assert.equal(r.entries, 1);
    assert.match(fs.readFileSync(path.join(build, 'main.tex'), 'utf8'), /lab\/_dedupe\/m1/);
    assert.equal(fs.readFileSync(path.join(build, 'lab/b/text-methodik.tex'), 'utf8'), f['lab/b/text-methodik.tex']);
    assert.equal(D.originOf(path.join(build, 'lab', '_dedupe', 'm1.tex'), await D.readOrigin(build)), 'lab/b/text-methodik.tex');
    assert.equal(await D.applyToBuild(build, 'main.tex', false), null);
    assert.equal(fs.existsSync(path.join(build, 'lab/_dedupe')), false);
    assert.equal(await D.readOrigin(build), null);
  }
  fs.rmSync(tmp, { recursive: true, force: true });
  console.log('methods dedupe: all checks passed');
})().catch((e) => {
  fs.rmSync(tmp, { recursive: true, force: true });
  console.error(e);
  process.exit(1);
});
