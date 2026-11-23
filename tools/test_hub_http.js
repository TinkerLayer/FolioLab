'use strict';
// End-to-end checks of the hub's HTTP surface on a throwaway hub: security headers and guards, bad URLs, version
// conflicts, trash, results and exports, compile slot and stale PDF, module start race and orphan clean-up.
//   node tools/test_hub_http.js          (starts its own hub on port 4393 with data in a temporary folder,
//                                          or in HUBTEST_DIR; set HUBTEST_PORT to change the port)
// It never touches projects/ or outputs/ of the installation and never port 4330/4331.
const assert = require('node:assert/strict');
const os = require('node:os');
const path = require('node:path');
const fs = require('node:fs');
const http = require('node:http');
const { spawn } = require('node:child_process');

const ROOT = path.resolve(__dirname, '..');
const PORT = +process.env.HUBTEST_PORT || 4393;
if ([4330, 4331].includes(PORT)) throw new Error('refusing to use the port of the real hub');
const DATA = process.env.HUBTEST_DIR || path.join(os.tmpdir(), 'folio-hub-http-test');
const NODE = process.execPath;

let ok = 0;
const check = (name) => {
  ok++;
  console.log('ok  ' + name);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const b64 = (s) => Buffer.from(s).toString('base64');

function request(method, urlPath, { headers = {}, body, json } = {}) {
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
        resolve({ status: res.statusCode, headers: res.headers, buf, text: buf.toString('utf8'), json: j });
      });
    });
    req.on('error', reject);
    if (data !== undefined) req.write(data);
    req.end();
  });
}
const get = (p, o) => request('GET', p, o);
const post = (p, json, o) => request('POST', p, { json, ...o });

let hub = null;
function env() {
  return {
    ...process.env,
    FOLIO_PROJECTS_DIR: path.join(DATA, 'projects'),
    FOLIO_SUITE_DIR: path.join(DATA, 'suite'),
    LAB_OUTPUTS: path.join(DATA, 'outputs'),
    FOLIO_PORT: String(PORT),
  };
}
async function startHub() {
  hub = spawn(NODE, [path.join(ROOT, 'server', 'index.js'), `--port=${PORT}`], { cwd: ROOT, env: env(), windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
  hub.log = '';
  hub.stdout.on('data', (d) => (hub.log += d));
  hub.stderr.on('data', (d) => (hub.log += d));
  for (let i = 0; i < 100; i++) {
    try {
      if ((await get('/api/status')).status === 200) return hub;
    } catch {
      /* not yet */
    }
    await sleep(150);
  }
  throw new Error('hub did not start: ' + hub.log);
}
function killTree(pid) {
  try {
    if (process.platform === 'win32') require('node:child_process').spawnSync('taskkill', ['/pid', String(pid), '/T', '/F'], { windowsHide: true });
    else process.kill(pid, 'SIGKILL');
  } catch {
    /* gone */
  }
}
const alive = (pid) => {
  try {
    process.kill(pid, 0);
    return true;
  } catch (e) {
    return e.code === 'EPERM';
  }
};

async function newProject(name) {
  const r = await post('/api/projects', { name });
  assert.equal(r.status, 201, r.text);
  return r.json.id;
}
const put = (id, rel, txt, headers = {}) => request('PUT', `/api/projects/${id}/file?path=${encodeURIComponent(rel)}`, { body: Buffer.from(txt), headers });

async function badUrls() {
  for (const p of ['/api/projects/%E0%A4%A', '/%E0%A4%A', '/vendor/monaco/%zz', '/api/projects/%FF/file?path=x']) {
    const r = await get(p);
    assert.equal(r.status, 400, `${p} -> ${r.status} ${r.text}`);
  }
  assert.equal((await get('/api/status')).status, 200);
  check('malformed percent-sequences are answered with 400 and the hub keeps running');
}

async function headersAndGuards(id) {
  await put(id, 'img/evil.svg', '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>');
  await put(id, 'notes.txt', 'plain');
  const svg = await get(`/api/projects/${id}/file?path=img/evil.svg`);
  assert.equal(svg.status, 200);
  assert.equal(svg.headers['x-content-type-options'], 'nosniff');
  assert.match(svg.headers['content-security-policy'], /^sandbox;/);
  assert.match(svg.headers['content-type'], /image\/svg\+xml/);
  const txt = await get(`/api/projects/${id}/file?path=notes.txt`);
  assert.equal(txt.headers['x-content-type-options'], 'nosniff');
  assert.equal(txt.headers['content-security-policy'], undefined);
  const page = await get('/');
  assert.equal(page.headers['x-content-type-options'], 'nosniff');
  check('project files are served with nosniff; SVG/HTML in a script-free sandbox');
  const head = await request('HEAD', '/');
  assert.equal(head.status, 200);
  assert.equal(head.buf.length, 0);
  check('HEAD answers without a body');

  const cross = await get('/api/projects', { headers: { 'Sec-Fetch-Site': 'cross-site', 'Sec-Fetch-Mode': 'no-cors', 'Sec-Fetch-Dest': 'image' } });
  assert.equal(cross.status, 403);
  const same = await get('/api/projects', { headers: { 'Sec-Fetch-Site': 'same-site' } });
  assert.equal(same.status, 403);
  const own = await get('/api/projects', { headers: { 'Sec-Fetch-Site': 'same-origin' } });
  assert.equal(own.status, 200);
  const none = await get('/api/projects', { headers: { 'Sec-Fetch-Site': 'none' } });
  assert.equal(none.status, 200);
  check('cross-site and same-site browser requests to /api are refused; same-origin passes');

  // /m/: unknown module id -> 404 when the guards pass, 403 when they do not
  const mPass = await get('/m/no-such-module/x', { headers: { Origin: `http://127.0.0.1:${PORT}`, 'Sec-Fetch-Site': 'same-origin' } });
  assert.equal(mPass.status, 404);
  const mEvil = await get('/m/no-such-module/x', { headers: { Origin: 'http://evil.example' } });
  assert.equal(mEvil.status, 403);
  const mOther = await get('/m/no-such-module/x', { headers: { Origin: 'http://localhost:3000' } });
  assert.equal(mOther.status, 403);
  const mNull = await post('/m/no-such-module/x', {}, { headers: { Origin: 'null' } });
  assert.equal(mNull.status, 403);
  const mImg = await get('/m/no-such-module/x', { headers: { 'Sec-Fetch-Site': 'cross-site', 'Sec-Fetch-Mode': 'no-cors', 'Sec-Fetch-Dest': 'image' } });
  assert.equal(mImg.status, 403);
  const mNav = await get('/m/no-such-module/x', { headers: { 'Sec-Fetch-Site': 'cross-site', 'Sec-Fetch-Mode': 'navigate', 'Sec-Fetch-Dest': 'document' } });
  assert.equal(mNav.status, 404, 'a plain link click to a module page is not blocked');
  check('/m/ checks Origin on every method (other origins, "null", localhost on another port) and refuses cross-site sub-requests');

  const noHeader = await request('POST', '/api/projects', { headers: { 'X-Folio': '' }, json: { name: 'x' } });
  assert.equal(noHeader.status, 403);
  check('state-changing requests still need the X-Folio header');

  const noSource = await post('/api/modules/zugversuch/figure', { item: 'x' });
  assert.equal(noSource.status, 400);
  const noModule = await post('/api/modules/no-such-module/restyle', { source: { request: {} }, styles: {} });
  assert.equal(noModule.status, 404);
  const tooBig = await post('/api/modules/zugversuch/figure', { source: { request: {} }, item: 'x', style: { title: 'x'.repeat(30000) } });
  assert.equal(tooBig.status, 400);
  check('the graph window of a module refuses a missing source, an unknown module and an oversized style');
}

async function conflictsAndTrash(id) {
  const g = await get(`/api/projects/${id}/file?path=notes.txt`);
  const v1 = g.headers['x-folio-version'];
  assert.ok(v1);
  const w = await put(id, 'notes.txt', 'tab A edit', { 'X-Folio-Base': v1 });
  assert.equal(w.status, 200);
  assert.ok(w.json.version && w.json.version !== v1);
  const stale = await put(id, 'notes.txt', 'tab B edit', { 'X-Folio-Base': v1 });
  assert.equal(stale.status, 409);
  assert.equal(stale.json.conflict, true);
  assert.equal(stale.json.version, w.json.version);
  assert.equal((await get(`/api/projects/${id}/file?path=notes.txt`)).text, 'tab A edit');
  const forced = await put(id, 'notes.txt', 'tab B wins', { 'X-Folio-Base': v1, 'X-Folio-Force': '1' });
  assert.equal(forced.status, 200);
  check('a stale editor tab gets 409 {conflict} instead of overwriting; forcing is explicit');

  const del = await request('DELETE', `/api/projects/${id}/file?path=notes.txt`);
  assert.equal(del.status, 200);
  assert.ok(del.json.trash);
  assert.equal((await get(`/api/projects/${id}/file?path=notes.txt`)).status, 404);
  const tr = await get(`/api/projects/${id}/trash`);
  assert.ok(tr.json.some((t) => t.path === 'notes.txt'));
  const back = await post(`/api/projects/${id}/trash/${del.json.trash}/restore`, {});
  assert.equal(back.json.path, 'notes.txt');
  assert.equal((await get(`/api/projects/${id}/file?path=notes.txt`)).text, 'tab B wins');
  const hist = await get(`/api/projects/${id}/history?path=notes.txt`);
  assert.ok(hist.json.length >= 1);
  const snap = await get(`/api/projects/${id}/history/file?path=notes.txt&id=${hist.json[0].id}`);
  assert.equal(snap.status, 200);
  check('deleting a file goes to the trash and can be restored; earlier content is available from history');
}

async function exportsDoNotIssue() {
  const id = await newProject('Export test');
  const bundle = {
    format: 'folio-lab-bundle/1', module: 'testmod', module_name: 'T', title: 'Probe', slug: 'probe', lang: 'de', created: '2026-11-17T00:00:00Z',
    items: [{ kind: 'values', file: 'values.tex', values: [{ key: 'rm', label: 'Rm', text: '1' }] }],
    files: { 'values.tex': b64('\\labset{probe}{rm}{1}\n') }, source: null,
  };
  const s = await post(`/api/projects/${id}/lab`, bundle);
  assert.equal(s.status, 201, s.text);
  await get(`/api/projects/${id}/zip`);
  await get(`/api/projects/${id}/output.pdf?download=1`);
  let l = await get(`/api/projects/${id}/lab`);
  assert.equal(l.json[0].issued, null);
  check('GET exports (ZIP, PDF download) no longer change anything');
  const z = await get(`/api/projects/${id}/zip`);
  assert.equal(z.status, 200);
  assert.match(z.headers['content-disposition'], /Export test\.zip/);
  const i = await post(`/api/projects/${id}/issue`, { how: 'zip' });
  assert.equal(i.status, 200);
  l = await get(`/api/projects/${id}/lab`);
  assert.ok(l.json[0].issued && l.json[0].issued.how === 'zip');
  check('issuing on export is an explicit POST');
  const bad = await post(`/api/projects/${id}/lab`, { ...bundle, slug: 'bad', files: { 'values.tex': '***' } });
  assert.equal(bad.status, 400);
  const big = await new Promise((resolve) => {
    const req = http.request({ host: '127.0.0.1', port: PORT, path: `/api/projects/${id}/lab`, method: 'POST', headers: { 'X-Folio': '1', 'Content-Type': 'application/json', 'Content-Length': 300 * 1024 * 1024 } }, (res) => {
      resolve(res.statusCode);
      req.destroy();
    });
    req.on('error', () => resolve('error'));
    req.write('{');
  });
  assert.equal(big, 413);
  check('JSON routes cap the body (413) and bad bundle data is a 400');
}

async function zipImport() {
  const { createZip } = require('../server/zip');
  const zip = createZip([
    { name: 'main.tex', data: Buffer.from('\\documentclass{article}\\begin{document}x\\end{document}') },
    { name: '../../outside.tex', data: Buffer.from('x') },
  ]);
  const r = await request('POST', '/api/projects/import?name=Zip', { body: zip });
  assert.equal(r.status, 201);
  assert.equal(r.json.skipped.length, 1);
  assert.match(r.json.skipped[0].reason, /unsafe/);
  const garbage = await request('POST', '/api/projects/import?name=Zip', { body: Buffer.from('nope') });
  assert.equal(garbage.status, 400);
  check('ZIP import reports skipped entries and refuses garbage');
}

async function damagedProject() {
  const id = await newProject('Will be damaged');
  fs.writeFileSync(path.join(DATA, 'projects', id, 'meta.json'), '');
  fs.rmSync(path.join(DATA, 'projects', id, 'meta.json.bak'), { force: true });
  const list = await get('/api/projects');
  const row = list.json.find((p) => p.id === id);
  assert.ok(row && row.damaged);
  const open = await get(`/api/projects/${id}`);
  assert.equal(open.status, 500);
  assert.equal(open.json.damaged, true);
  const rec = await post(`/api/projects/${id}/recover`, {});
  assert.equal(rec.status, 200);
  assert.equal(rec.json.id, id);
  assert.equal((await get(`/api/projects/${id}`)).status, 200);
  check('a damaged project shows in the list, is explained when opened and recovers from its folder');
}

async function projectTrash() {
  const id = await newProject('Trash me');
  await put(id, 'main.tex', 'precious');
  const d = await request('DELETE', `/api/projects/${id}`);
  assert.equal(d.status, 200);
  assert.ok(d.json.trash);
  assert.ok(!(await get('/api/projects')).json.some((p) => p.id === id));
  const t = await get('/api/trash');
  const row = t.json.find((x) => x.id === id);
  assert.ok(row && row.expires);
  const r = await post(`/api/trash/${row.entry}/restore`, {});
  assert.equal(r.json.id, id);
  assert.equal((await get(`/api/projects/${id}/file?path=main.tex`)).text, 'precious');
  check('deleting a report goes to the trash; the list shows it with its expiry; restore brings it back');
}

async function compileChecks() {
  const st = (await get('/api/status')).json;
  if (!st.tex.found) {
    console.log('skip compile checks: no TeX distribution found');
    return;
  }
  const id = await newProject('Compile test');
  await put(id, 'main.tex', '\\documentclass{article}\n\\begin{document}\nHello\n\\end{document}\n');
  const [a, b] = await Promise.all([post(`/api/projects/${id}/compile`, {}), post(`/api/projects/${id}/compile`, {})]);
  const codes = [a.status, b.status].sort();
  assert.deepEqual(codes, [200, 409], `got ${a.status} ${b.status}: ${a.text.slice(0, 200)} ${b.text.slice(0, 200)}`);
  const good = a.status === 200 ? a : b;
  assert.equal(good.json.pdf, true, good.text.slice(0, 400));
  assert.equal(good.json.stalePdf, null);
  check('two simultaneous compiles: one runs, the other gets 409 (one build folder, one PDF)');

  // a document that cannot produce a PDF: the old PDF stays but is marked as not current
  await put(id, 'main.tex', '\\documentclass{article}\n\\begin{document}\nHello without end\n');
  const bad = await post(`/api/projects/${id}/compile`, {});
  assert.equal(bad.status, 200);
  assert.equal(bad.json.pdf, false);
  assert.ok(bad.json.stalePdf && bad.json.stalePdf.at, 'result says the PDF on disk is from an earlier compile');
  const list = (await get('/api/projects')).json.find((p) => p.id === id);
  assert.equal(list.hasPdf, true);
  assert.equal(list.pdfStale, true);
  const proj = (await get(`/api/projects/${id}`)).json;
  assert.ok(proj.build && proj.build.stalePdf && proj.build.lastGood);
  check('after a failed compile the earlier PDF is marked stale (result, project info and list)');

  // a good compile makes it current again
  await put(id, 'main.tex', '\\documentclass{article}\n\\begin{document}\nHello again\n\\end{document}\n');
  const again = await post(`/api/projects/${id}/compile`, {});
  assert.equal(again.json.pdf, true);
  assert.equal((await get('/api/projects')).json.find((p) => p.id === id).pdfStale, undefined);
  check('a good compile clears the stale mark');

  // history/removed/source files of results are not mirrored into the build folder
  const bundle = { format: 'folio-lab-bundle/1', module: 'testmod', module_name: 'T', title: 'P', slug: 'p', lang: 'de', created: '2026-11-17T00:00:00Z', items: [], files: { 'a.tex': b64('1') }, source: { request: { a: 1 }, files: { 'raw.csv': b64('a;b') } } };
  await post(`/api/projects/${id}/lab`, bundle);
  await request('POST', `/api/projects/${id}/lab?mode=replace`, { json: { ...bundle, files: { 'a.tex': b64('2') } } });
  await post(`/api/projects/${id}/compile`, {});
  const build = path.join(DATA, 'projects', id, 'build', 'lab', 'p');
  assert.ok(fs.existsSync(path.join(build, 'a.tex')));
  assert.ok(!fs.existsSync(path.join(build, 'history')) && !fs.existsSync(path.join(build, 'source')));
  check('the compile mirrors live result files only (no history/ and source/)');

  // bibliography: a good biber run is silent, a broken .bib is surfaced as an error (never just "[?]" in the PDF)
  if (st.tex.tools.biber) {
    const bid = await newProject('Biber test');
    const doc = '\\documentclass{article}\n\\usepackage[backend=biber]{biblatex}\n\\addbibresource{refs.bib}\n\\begin{document}\nSee \\cite{k1}.\n\\printbibliography\n\\end{document}\n';
    await put(bid, 'main.tex', doc);
    await put(bid, 'refs.bib', '@book{k1,\n  author = {Doe, Jane},\n  title = {A Book},\n  year = {2020},\n  publisher = {P},\n}\n');
    const okc = await post(`/api/projects/${bid}/compile`, {});
    assert.equal(okc.json.pdf, true, okc.text.slice(0, 500));
    assert.equal(okc.json.bibTool, 'biber');
    assert.ok(!okc.json.errors.some((e) => /biber/i.test(e.message)), JSON.stringify(okc.json.errors).slice(0, 400));
    await put(bid, 'refs.bib', '@book{k1,\n  author = {Doe, Jane\n  title = {A Book\n  year = 2020\n');
    const brk = await post(`/api/projects/${bid}/compile`, {});
    assert.ok(brk.json.errors.some((e) => /bib|biber|syntax|entry/i.test(`${e.message} ${e.content || ''}`)), 'a broken .bib is reported: ' + JSON.stringify(brk.json.errors).slice(0, 400));
    check('biber runs for biblatex; a broken .bib is reported as an error');
  }

  // deleting while a compile runs waits for the TeX process and moves the folder whole
  await put(id, 'main.tex', '\\documentclass{article}\n\\begin{document}\n\\newcount\\n \\loop\\advance\\n1 \\ifnum\\n<2000000000 \\repeat\n\\end{document}\n');
  const running = post(`/api/projects/${id}/compile`, {});
  await sleep(1500);
  const t0 = Date.now();
  const del = await request('DELETE', `/api/projects/${id}`);
  assert.equal(del.status, 200, del.text);
  assert.ok(Date.now() - t0 < 25000);
  const r = await running;
  assert.ok(['cancelled', 'failure'].includes(r.json.status) || r.status >= 400, 'the compile ended: ' + r.text.slice(0, 120));
  assert.ok(!fs.existsSync(path.join(DATA, 'projects', id)));
  assert.ok((await get('/api/trash')).json.some((x) => x.id === id));
  check('deleting a project during a compile stops it, waits for the process and trashes the whole folder');
}

async function moduleRace() {
  const mods = (await get('/api/modules')).json;
  const m = mods.find((x) => x.id === 'elementrechner' && x.state !== 'unavailable');
  if (!m) {
    console.log('skip module checks: elementrechner not available');
    return;
  }
  const [a, b, c] = await Promise.all([1, 2, 3].map(() => post('/api/modules/elementrechner/start', {})));
  for (const r of [a, b, c]) assert.equal(r.status, 200, r.text);
  const pidsFile = path.join(DATA, 'outputs', '.pids.json');
  const pids = JSON.parse(fs.readFileSync(pidsFile, 'utf8')).hubs[hub.pid];
  assert.equal(Object.keys(pids).length, 1);
  const modPid = pids.elementrechner.pid;
  assert.ok(alive(modPid));
  check('three parallel first requests start one module process (recorded in outputs/.pids.json)');

  // Clean shutdown or hard kill: on Windows the module dies with its hub (Node puts children in a job object), so a
  // real orphan is simulated: a detached process that names the module's outputs folder, recorded by a dead hub.
  killTree(hub.pid);
  await sleep(500);
  const idle = ['-e', 'setInterval(() => {}, 1000)'];
  const spawnIdle = (extra = []) => {
    const p = spawn(NODE, [...idle, '--', ...extra], { detached: true, stdio: 'ignore', windowsHide: true });
    p.unref();
    return p;
  };
  const dead = spawn(NODE, ['-e', '0'], { stdio: 'ignore' });
  await new Promise((r) => dead.on('exit', r));
  const marker = path.join(DATA, 'outputs', 'elementrechner');
  const orphan = spawnIdle([marker]);
  const bystander = spawnIdle(); // a reused PID of an unrelated program: its command line does not name the module
  await sleep(500);
  assert.ok(alive(orphan.pid) && alive(bystander.pid));
  fs.writeFileSync(pidsFile, JSON.stringify({ hubs: { [dead.pid]: { elementrechner: { pid: orphan.pid, port: 1, marker }, ghost: { pid: bystander.pid, port: 2, marker: path.join(DATA, 'outputs', 'ghost') } } } }));
  hub = await startHub();
  for (let i = 0; i < 60 && alive(orphan.pid); i++) await sleep(300);
  assert.ok(!alive(orphan.pid), 'the new hub ended the orphaned module process');
  assert.ok(alive(bystander.pid), 'a process whose command line does not name the module is left alone');
  for (let i = 0; i < 30 && !/Ended 1 module process/.test(hub.log); i++) await sleep(200);
  assert.match(hub.log, /Ended 1 module process/);
  assert.ok(!JSON.parse(fs.readFileSync(pidsFile, 'utf8')).hubs[dead.pid]);
  killTree(bystander.pid);
  check('a hub started after a crash ends orphaned module processes (and only those)');
}
(async () => {
  fs.rmSync(DATA, { recursive: true, force: true });
  fs.mkdirSync(DATA, { recursive: true });
  try {
    await startHub();
    await badUrls();
    const id = await newProject('Guards');
    await headersAndGuards(id);
    await conflictsAndTrash(id);
    await exportsDoNotIssue();
    await zipImport();
    await damagedProject();
    await projectTrash();
    await compileChecks();
    await moduleRace();
    assert.equal((await get('/api/status')).status, 200);
    console.log(`\nhub http: ${ok} checks passed`);
  } catch (e) {
    console.error('FAILED', e);
    if (hub) console.error('--- hub log ---\n' + hub.log.slice(-2000));
    process.exitCode = 1;
  } finally {
    if (hub) killTree(hub.pid);
    try {
      const pf = JSON.parse(fs.readFileSync(path.join(DATA, 'outputs', '.pids.json'), 'utf8'));
      for (const mods of Object.values(pf.hubs || {})) for (const info of Object.values(mods)) if (info.pid && alive(info.pid)) killTree(info.pid);
    } catch {
      /* none */
    }
    setTimeout(() => process.exit(process.exitCode || 0), 500);
  }
})();
