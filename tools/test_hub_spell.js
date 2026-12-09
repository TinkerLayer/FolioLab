'use strict';
// Spell check of the editor: the LaTeX tokenizer, language detection, stored settings, and the routes on a throwaway
// hub (worker thread with nspell and the dictionary packages), incl. the hub starting without the packages.
//   node tools/test_hub_spell.js     (own hub on port 4393, data in a temporary folder; needs node_modules with the
//                                     spell packages for the route part, which is skipped with a notice if they are absent)
const assert = require('node:assert/strict');
const os = require('node:os');
const path = require('node:path');
const fs = require('node:fs');
const http = require('node:http');
const { spawn, spawnSync } = require('node:child_process');

const ROOT = path.resolve(__dirname, '..');
const S = require('../server/spellscan');
const PORT = +process.env.HUBTEST_PORT || 4393;
if ([4330, 4331].includes(PORT)) throw new Error('refusing to use the port of the real hub');
const DATA = fs.mkdtempSync(path.join(os.tmpdir(), 'folio-hub-spell-'));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ok = 0;
const check = (name) => {
  ok++;
  console.log('ok  ' + name);
};
const U = { a: '\u00e4', o: '\u00f6', u: '\u00fc', ss: '\u00df', A: '\u00c4' };

// ------------------------------------------------------------------ tokenizer (no dictionary)
function words(src, lang = 'de') {
  return S.scan(src, { lang }).map((t) => t.word);
}
function pure() {
  const w = words(String.raw`Das \cite{key_a} ist \ref{fig:a} \label{x} \emph{betont} und $x = fehlr$ \(a b\) \[ qq \] % Kommentar hier
Text.`);
  assert.deepEqual(w, ['Das', 'ist', 'betont', 'und', 'Text']);
  check('tokenizer skips commands, citation keys, labels, math and comments');

  const env = String.raw`\begin{equation} abc \end{equation} vor \begin{verbatim} xyz \end{verbatim} \begin{lstlisting}[language=C] qrs \end{lstlisting} nach \begin{tabular}{lcr} zelle \\ \end{tabular} \begin{figure}[htbp] bild \end{figure}`;
  assert.deepEqual(words(env), ['vor', 'nach', 'zelle', 'bild']);
  check('tokenizer skips maths, verbatim and code environments and column specifications');

  assert.deepEqual(words(String.raw`\section{Einleitung} \caption[kurz]{Lange Beschriftung} \footnote{Fussnote} \textbf{fett} \usepackage[utf8]{inputenc} \includegraphics[width=3cm]{pics/bild} \input{kapitel/eins}`),
    ['Einleitung', 'Lange', 'Beschriftung', 'Fussnote', 'fett']);
  check('tokenizer checks section, caption, footnote and emphasis text but not package or file arguments');

  assert.deepEqual(words(String.raw`K"orper Gro\ss e K\"{o}rper Gro{\ss}e Zug\-versuch Zug"-Dehnung`), [`K${U.o}rper`, `Gro${U.ss}e`, `K${U.o}rper`, `Gro${U.ss}e`, 'Zugversuch', 'Zug-Dehnung']);
  assert.deepEqual(words(String.raw`K"orper`, 'en'), ['K', 'orper']); // the shorthand exists only in German documents
  const t = String.raw`Test K"orper`;
  const k = S.scan(t, { lang: 'de' })[1];
  assert.equal(t.slice(k.from, k.to), 'K"orper'); // offsets point at the source text
  check('umlaut commands, babel shorthands, \\ss and hyphens are normalised; offsets stay in the source');

  assert.deepEqual(words("don't geht's 'quoted' students' e\u2019s"), ["don't", "geht's", 'quoted', 'students', "e's"]);
  assert.deepEqual(words('Wert 5mm 100MPa file_name E2 x2 3.5 https://example.org/a_b mail@x.org'), ['Wert']);
  assert.equal(S.skipPart('MPa'), true);
  assert.equal(S.skipPart('FTIR'), true);
  assert.equal(S.skipPart('mm'), true);
  assert.equal(S.skipPart('Tset'), false);
  check('apostrophes, numbers, units, identifiers, acronyms and addresses');

  assert.deepEqual(words(String.raw`vor \end{document} nach`), ['vor']);
  assert.deepEqual(words(String.raw`$ offen und weiter

naechster Absatz`), ['offen', 'und', 'weiter', 'naechster', 'Absatz']); // an unclosed $ does not swallow the document
  assert.deepEqual(words(String.raw`A \\[2mm] B \% C % D`).filter((x) => x.length > 1), []);
  check('end of document, unclosed dollar, line breaks and escaped percent');

  assert.equal(S.detectLanguage('\\documentclass{article}\n\\usepackage[english,ngerman]{babel}').lang, 'de');
  assert.equal(S.detectLanguage('\\usepackage[ngerman,english]{babel}').lang, 'en');
  assert.equal(S.detectLanguage('\\usepackage[main=english,german]{babel}').lang, 'en');
  assert.equal(S.detectLanguage('\\documentclass[a4paper,ngerman]{article}').source, 'documentclass');
  assert.equal(S.detectLanguage('\\setmainlanguage{german}').lang, 'de');
  assert.equal(S.detectLanguage('% \\usepackage[ngerman]{babel}\nthe quick fox and the lazy dog is in the garden with that').lang, 'en');
  const fr = S.detectLanguage('\\usepackage[french]{babel}');
  assert.deepEqual([fr.lang, fr.supported], ['fr', false]);
  assert.equal(S.detectLanguage('Der Hund ist nicht in dem Haus und die Katze ist mit dem Mann auf dem Dach').lang, 'de');
  assert.equal(S.detectLanguage('x').source, 'default');
  check('language from babel (last option wins, main= wins), polyglossia, class options, commented lines and text');

  const sp = S.cleanSpell({ lang: 'xx', words: ['Ytterbium', 'ytterbium', 'a b', '', 5, "O'Neil", 'Bad1'], ignore: { 'a.tex': ['Foo', 'foo'], '__proto__': ['x'], 'b.tex': [] } });
  assert.deepEqual(sp, { lang: 'auto', words: ['Ytterbium', "O'Neil"], ignore: { 'a.tex': ['Foo'] } });
  assert.equal(S.cleanSpell('x'), undefined);
  const moved = S.renameIgnore({ lang: 'de', words: [], ignore: { 'ch/a.tex': ['x'], 'ch/sub/b.tex': ['y'], 'other.tex': ['z'] } }, 'ch', 'text');
  assert.deepEqual(Object.keys(moved.ignore).sort(), ['other.tex', 'text/a.tex', 'text/sub/b.tex']);
  check('stored settings are sanitised and per-file lists follow a rename');
}

// ------------------------------------------------------------------ hub
function request(method, urlPath, { body, json, headers = {} } = {}) {
  return new Promise((resolve, reject) => {
    const h = { 'X-Folio': '1', ...headers };
    let data = body;
    if (json !== undefined) {
      data = Buffer.from(JSON.stringify(json));
      h['Content-Type'] = 'application/json';
    }
    if (data !== undefined) h['Content-Length'] = Buffer.byteLength(data);
    const req = http.request({ host: '127.0.0.1', port: PORT, path: urlPath, method, headers: h }, (res) => {
      const chunks = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => {
        const buf = Buffer.concat(chunks);
        let j = null;
        try {
          j = JSON.parse(buf.toString('utf8'));
        } catch {
          /* not json */
        }
        resolve({ status: res.statusCode, buf, json: j });
      });
    });
    req.on('error', reject);
    if (data !== undefined) req.write(data);
    req.end();
  });
}
const get = (p, o) => request('GET', p, o);
const post = (p, json, o = {}) => request('POST', p, { json, ...o });
const put = (id, rel, txt) => request('PUT', `/api/projects/${id}/file?path=${encodeURIComponent(rel)}`, { body: Buffer.from(txt) });

let hub = null;
async function startHub(extraEnv = {}) {
  const env = {
    ...process.env,
    FOLIO_PROJECTS_DIR: path.join(DATA, 'projects'),
    FOLIO_SUITE_DIR: path.join(DATA, 'suite'),
    LAB_OUTPUTS: path.join(DATA, 'outputs'),
    FOLIO_PORT: String(PORT),
    ...extraEnv,
  };
  hub = spawn(process.execPath, [path.join(ROOT, 'server', 'index.js'), `--port=${PORT}`], { cwd: ROOT, env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
  const h = hub;                       // output that arrives after stopHub() goes to this process, not to null
  h.log = '';
  h.stdout.on('data', (d) => (h.log += d));
  h.stderr.on('data', (d) => (h.log += d));
  for (let i = 0; i < 100; i++) {
    try {
      if ((await get('/api/status')).status === 200) return;
    } catch {
      /* not yet */
    }
    await sleep(150);
  }
  throw new Error('hub did not start: ' + hub.log);
}
function stopHub() {
  if (hub) {
    if (process.platform === 'win32') spawnSync('taskkill', ['/pid', String(hub.pid), '/T', '/F'], { windowsHide: true });
    else hub.kill('SIGTERM');          // the hub ends its module processes on SIGTERM
  }
  hub = null;
}

const DE_DOC =
  '\\documentclass{article}\n\\usepackage[ngerman]{babel}\n\\begin{document}\n' +
  `\\section{Einf\\"uhrung}\nDer Zugversuch liefert Spannungs-Dehnungs-Kurven. Die Zugfestigkeit und die Querkontraktionszahl sind K"orper-Eigenschaften.\n` +
  `Flurbix und Mesung sowie das Tset, $x = fehlr$ und \\cite{key_a}. % Komentar\n\\end{document}\n`;

async function routes() {
  const have = ['nspell', 'dictionary-de', 'dictionary-en'].every((p) => fs.existsSync(path.join(ROOT, 'node_modules', p)));
  if (!have) {
    console.log('skip routes: spell packages are not installed here');
    return;
  }
  const created = await post('/api/projects', { name: 'Spell' });
  assert.equal(created.status, 201);
  const id = created.json.id;
  await put(id, 'main.tex', DE_DOC);
  const B = `/api/projects/${id}/spell`;

  // browser-style requests are checked like the other routes
  assert.equal((await request('POST', B + '/check', { body: Buffer.from('{}'), headers: { 'X-Folio': '' } })).status, 403);
  assert.equal((await post(B + '/check', { text: 'x' }, { headers: { Origin: 'http://evil.example' } })).status, 403);
  check('spell routes need the X-Folio header and refuse a foreign Origin');

  let st = (await get(B)).json;
  assert.equal(st.available.de.ok, true);
  assert.equal(st.available.en.ok, true);
  assert.deepEqual([st.effective.lang, st.effective.source], ['de', 'babel']);
  assert.equal(st.stats, null); // no worker started by asking for the status
  check('status: packages found, language from babel, no worker started');

  // everyday verbs and adjectives that the German dictionary lists twice (word and compound-only twin), Swiss ss, lab words
  const common = await post(`${B}/check`, { text: 'Sie wirken gut. Wir gehen, sehen und stehen da. Die Fliessgrenze und der Massstab; anschliessend Martensit.', path: 'main.tex' });
  assert.deepEqual(common.json.issues.map((i) => i.word), []);
  check('common German words, Swiss ss spelling and materials vocabulary are not flagged');

  const text = DE_DOC;
  let t0 = Date.now();
  let r = (await post(B + '/check', { text, path: 'main.tex' })).json;
  const first = Date.now() - t0;
  assert.equal(r.lang, 'de');
  assert.deepEqual(r.issues.map((i) => i.word), ['Flurbix', 'Mesung', 'Tset']);
  for (const i of r.issues) assert.equal(text.slice(i.from, i.to), i.word);
  t0 = Date.now();
  r = (await post(B + '/check', { text, path: 'main.tex' })).json;
  const second = Date.now() - t0;
  assert.ok(second < first || second < 100);
  console.log(`    German: first check ${first} ms (includes loading the dictionary, worker reported ${r.loadMs} ms), repeat ${second} ms`);
  check('German check: compounds with known parts accepted, typos flagged, offsets exact, math and comments skipped');

  const sug = (await post(B + '/suggest', { words: ['Mesung', 'Tset'] })).json;
  assert.ok(sug.suggestions.Mesung.includes(`Messung`));
  assert.ok(sug.suggestions.Tset.includes('Test'));
  const many = (await post(B + '/suggest', { words: ['aa', 'bb', 'cc', 'dd', 'ee', 'ff', 'gg'] })).json;
  assert.ok(Object.keys(many.suggestions).length <= 5);
  check('suggestions work and are capped per request');

  // own words, ignore per file
  let w = await post(B + '/words', { add: ['Mesung'] });
  assert.deepEqual(w.json.spell.words, ['Mesung']);
  assert.equal((await post(B + '/words', { add: ['two words'] })).status, 400);
  r = (await post(B + '/check', { text, path: 'main.tex' })).json;
  assert.deepEqual(r.issues.map((i) => i.word), ['Flurbix', 'Tset']);
  w = await post(B + '/words', { ignore: { path: 'main.tex', add: ['Tset'] } });
  r = (await post(B + '/check', { text, path: 'main.tex' })).json;
  assert.deepEqual(r.issues.map((i) => i.word), ['Flurbix']);
  r = (await post(B + '/check', { text, path: 'other.tex' })).json;
  assert.deepEqual(r.issues.map((i) => i.word), ['Flurbix', 'Tset']);
  const meta = (await get(`/api/projects/${id}`)).json;
  assert.deepEqual(meta.spell.words, ['Mesung']);
  assert.deepEqual(meta.spell.ignore, { 'main.tex': ['Tset'] });
  check('own word list and per-file ignore change the result and are stored in the project');

  // language: manual choice wins
  assert.equal((await request('PATCH', `/api/projects/${id}`, { json: { spell: { lang: 'en' } } })).status, 200);
  r = (await post(B + '/check', { text: 'The tensile test gives a stress-strain curve. Yound modulus wich is mesured.' })).json;
  assert.equal(r.lang, 'en');
  assert.equal(r.source, 'manual');
  assert.deepEqual(r.issues.map((i) => i.word), ['Yound', 'wich', 'mesured']);
  assert.equal((await get(`/api/projects/${id}`)).json.spell.words[0], 'Mesung'); // the PATCH kept the word list
  st = (await get(B)).json;
  assert.deepEqual([st.effective.source, st.detected.source], ['manual', 'babel']); // the Settings entry "Automatic" still names the document's language
  assert.equal(st.detected.lang, 'de');
  assert.ok(st.stats && st.stats.loaded.de && st.stats.loaded.en);
  console.log('    loaded dictionaries:', JSON.stringify(st.stats));
  await request('PATCH', `/api/projects/${id}`, { json: { spell: { lang: 'auto' } } });
  check('manual language overrides the document; English check; settings keep the word list');

  const big = await post(B + '/check', { text: 'a '.repeat(400 * 1024) });
  assert.equal(big.status, 413);
  check('a text over the size cap is refused');

  // ZIP backup carries the settings, an import restores them, a duplicate keeps them, a rename moves the ignore list
  const zip = await get(`/api/projects/${id}/zip`);
  assert.equal(zip.status, 200);
  const imp = await request('POST', '/api/projects/import?name=backup.zip', { body: zip.buf });
  assert.equal(imp.status, 201, JSON.stringify(imp.json));
  assert.deepEqual(imp.json.spell.words, ['Mesung']);
  assert.deepEqual(imp.json.spell.ignore, { 'main.tex': ['Tset'] });
  const dup = await post(`/api/projects/${id}/duplicate`, {});
  assert.deepEqual(dup.json.spell.words, ['Mesung']);
  await post(`/api/projects/${id}/rename`, { from: 'main.tex', to: 'doc.tex' });
  assert.deepEqual((await get(`/api/projects/${id}`)).json.spell.ignore, { 'doc.tex': ['Tset'] });
  // an old project (no "spell" in meta.json) and a damaged list in a ZIP still open
  const old = await post('/api/projects', { name: 'Old' });
  assert.equal(old.json.spell, undefined);
  assert.equal((await get(`/api/projects/${old.json.id}/spell`)).json.words.length, 0);
  check('settings travel with the ZIP backup and duplicates; a rename moves the ignore list; old projects open');
}

async function missing() {
  const empty = path.join(DATA, 'empty-node-modules');
  fs.mkdirSync(empty, { recursive: true });
  await startHub({ FOLIO_NODE_MODULES: empty });
  const id = (await post('/api/projects', { name: 'NoDict' })).json.id;
  await put(id, 'main.tex', DE_DOC);
  const st = (await get(`/api/projects/${id}/spell`)).json;
  assert.equal(st.available.de.ok, false);
  assert.deepEqual(st.available.de.missing, ['nspell', 'dictionary-de']);
  assert.deepEqual(st.available.en.missing, ['nspell', 'dictionary-en']);
  const r = await post(`/api/projects/${id}/spell/check`, { text: 'Hallo Welt' });
  assert.equal(r.status, 503);
  assert.equal(r.json.code, 'spell-missing');
  assert.deepEqual(r.json.missing, ['nspell', 'dictionary-de']);
  assert.equal((await get('/api/status')).status, 200); // the hub itself runs
  check('without the packages the hub starts and the spell routes say what is missing');
  stopHub();
}

(async () => {
  try {
    pure();
    await startHub();
    await routes();
    stopHub();
    await missing();
    console.log(`\nhub spell: ${ok} checks passed`);
  } catch (e) {
    console.error(e);
    if (hub) console.error(hub.log.slice(-1500));
    process.exitCode = 1;
  } finally {
    stopHub();
    setTimeout(() => process.exit(process.exitCode || 0), 500);
  }
})();
