'use strict';
// HTTP checks of the writing-tool routes on a throwaway hub: search, replace, word count, rename with references,
// history restore, ZIP backup with settings and its re-import.
//   node tools/test_hub_routes.js     (own hub on port 4393, data in a temporary folder or HUBTEST_DIR)
const assert = require('node:assert/strict');
const os = require('node:os');
const path = require('node:path');
const fs = require('node:fs');
const http = require('node:http');
const { spawn, spawnSync } = require('node:child_process');

const ROOT = path.resolve(__dirname, '..');
const PORT = +process.env.HUBTEST_PORT || 4393;
if ([4330, 4331].includes(PORT)) throw new Error('refusing to use the port of the real hub');
const DATA = process.env.HUBTEST_DIR || path.join(os.tmpdir(), 'folio-hub-routes-test');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ok = 0;
const check = (name) => {
  ok++;
  console.log('ok  ' + name);
};

function request(method, urlPath, { body, json } = {}) {
  return new Promise((resolve, reject) => {
    const h = { 'X-Folio': '1' };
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
        resolve({ status: res.statusCode, buf, text: buf.toString('utf8'), json: j });
      });
    });
    req.on('error', reject);
    if (data !== undefined) req.write(data);
    req.end();
  });
}
const get = (p) => request('GET', p);
const post = (p, json) => request('POST', p, { json });
const put = (id, rel, txt) => request('PUT', `/api/projects/${id}/file?path=${encodeURIComponent(rel)}`, { body: Buffer.from(txt) });
const read = (id, rel) => get(`/api/projects/${id}/file?path=${encodeURIComponent(rel)}`).then((r) => r.text);

let hub = null;
async function startHub() {
  const env = {
    ...process.env,
    FOLIO_PROJECTS_DIR: path.join(DATA, 'projects'),
    FOLIO_SUITE_DIR: path.join(DATA, 'suite'),
    LAB_OUTPUTS: path.join(DATA, 'outputs'),
    FOLIO_PORT: String(PORT),
  };
  hub = spawn(process.execPath, [path.join(ROOT, 'server', 'index.js'), `--port=${PORT}`], { cwd: ROOT, env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
  hub.log = '';
  hub.stdout.on('data', (d) => (hub.log += d));
  hub.stderr.on('data', (d) => (hub.log += d));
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

async function run() {
  const created = await post('/api/projects', { name: 'Routes' });
  assert.equal(created.status, 201);
  const id = created.json.id;
  await put(id, 'main.tex', '\\documentclass{article}\n\\begin{document}\nOne cat. Two cats.\n\\input{ch/a}\n\\end{document}\n');
  await put(id, 'ch/a.tex', 'Three words cat.\n');

  let r = await post(`/api/projects/${id}/search`, { q: 'cat' });
  assert.equal(r.status, 200);
  assert.equal(r.json.total, 3);
  assert.equal(r.json.files[0].path, 'ch/a.tex');
  r = await post(`/api/projects/${id}/search`, { q: '(', regex: true });
  assert.equal(r.status, 400);
  assert.match(r.json.error, /regular expression/);
  check('POST /search finds matches; a bad expression answers 400');

  const prev = await post(`/api/projects/${id}/replace`, { q: 'cat', replacement: 'dog' });
  assert.equal(prev.json.total, 3);
  assert.equal(await read(id, 'ch/a.tex'), 'Three words cat.\n');
  const done = await post(`/api/projects/${id}/replace`, { q: 'cat', replacement: 'dog', apply: true, files: prev.json.files.map((f) => ({ path: f.path, base: f.base })) });
  assert.equal(done.json.changed.length, 2);
  assert.equal(await read(id, 'ch/a.tex'), 'Three words dog.\n');
  check('POST /replace previews without writing, then applies the chosen files');

  const wc = await get(`/api/projects/${id}/wordcount`);
  assert.equal(wc.json.followsMain, true);
  assert.equal(wc.json.total, 4 + 3); // "One dog. Two dogs." and "Three words dog."
  check('GET /wordcount follows \\input from the main file');

  const dry = await post(`/api/projects/${id}/rename`, { from: 'ch/a.tex', to: 'ch/b.tex', dryRun: true });
  assert.deepEqual(dry.json.changes.map((c) => [c.file, c.from, c.to]), [['main.tex', 'ch/a', 'ch/b']]);
  assert.equal((await get(`/api/projects/${id}/file?path=ch%2Fa.tex`)).status, 200);
  const rn = await post(`/api/projects/${id}/rename`, { from: 'ch/a.tex', to: 'ch/b.tex', updateRefs: true });
  assert.equal(rn.json.path, 'ch/b.tex');
  assert.ok((await read(id, 'main.tex')).includes('\\input{ch/b}'));
  const plain = await post(`/api/projects/${id}/rename`, { from: 'ch/b.tex', to: 'ch/c.tex' });
  assert.equal(plain.json.path, 'ch/c.tex');
  assert.ok((await read(id, 'main.tex')).includes('\\input{ch/b}')); // the old route changes no other file
  check('POST /rename: dry run, with references, and plain (unchanged behaviour)');

  await put(id, 'h.tex', 'v1');
  await post(`/api/projects/${id}/replace`, { q: 'v1', replacement: 'v2', apply: true, files: [{ path: 'h.tex' }] });
  const hist = await get(`/api/projects/${id}/history?path=h.tex`);
  assert.equal(hist.json.length, 1);
  const back = await post(`/api/projects/${id}/history/restore`, { path: 'h.tex', id: hist.json[0].id });
  assert.equal(back.status, 200);
  assert.equal(await read(id, 'h.tex'), 'v1');
  assert.equal((await get(`/api/projects/${id}/history?path=h.tex`)).json.length, 2); // the text before the restore is kept
  check('POST /history/restore writes the old version back and keeps the replaced text');

  await request('PATCH', `/api/projects/${id}`, { json: { engine: 'xelatex' } });
  const zip = await get(`/api/projects/${id}/zip`);
  assert.equal(zip.status, 200);
  const imp = await request('POST', `/api/projects/import?name=${encodeURIComponent('backup.zip')}`, { body: zip.buf });
  assert.equal(imp.status, 201, imp.text);
  assert.equal(imp.json.name, 'Routes');
  assert.equal(imp.json.engine, 'xelatex');
  assert.equal(await read(imp.json.id, 'ch/c.tex'), 'Three words dog.\n');
  assert.equal((await get(`/api/projects/${imp.json.id}/file?path=meta.json`)).status, 404);
  check('the project ZIP restores name and settings through the import route');
}

(async () => {
  fs.rmSync(DATA, { recursive: true, force: true });
  fs.mkdirSync(DATA, { recursive: true });
  try {
    await startHub();
    await run();
    console.log(`\nhub routes: ${ok} checks passed`);
  } catch (e) {
    console.error(e);
    if (hub) console.error(hub.log.slice(-1500));
    process.exitCode = 1;
  } finally {
    if (hub && process.platform === 'win32') spawnSync('taskkill', ['/pid', String(hub.pid), '/T', '/F'], { windowsHide: true });
    else if (hub) hub.kill('SIGTERM');
    setTimeout(() => process.exit(process.exitCode || 0), 500);
  }
})();
