'use strict';
// Analysis modules: discovery, sidecar processes and the /m/<id>/ reverse proxy.
//
// Every folder under modules/ with a module.json is a module. A module with a runtime is a small
// local HTTP app (Python today, anything that can listen on a port tomorrow). The hub starts it on
// demand on a free localhost port and proxies it under /m/<id>/, so the module page shares the
// hub's origin and can talk to the report side through /lab/sdk.js. See docs/MODULES.md.
const fs = require('fs');
const fsp = fs.promises;
const path = require('path');
const http = require('http');
const net = require('net');
const { spawn, spawnSync, execFile } = require('child_process');
const { ROOT, HttpError, withLock, readJsonFile, writeJsonAtomic } = require('./util');

const MODULES_DIR = path.join(ROOT, 'modules');
const SDK_PY = path.join(ROOT, 'sdk', 'python');
const OUTPUTS_DIR = process.env.LAB_OUTPUTS || path.join(ROOT, 'outputs');
const START_TIMEOUT = 45000;

const running = new Map(); // id -> { proc, port, ready: Promise<number>, state, error, log: [] }

// ---------------------------------------------------------------- discovery
async function readManifest(dir) {
  try {
    const m = JSON.parse(await fsp.readFile(path.join(MODULES_DIR, dir, 'module.json'), 'utf8'));
    if (!m.id || !/^[a-z0-9-]{1,40}$/.test(m.id)) return null;
    return { status: 'ready', icon: 'chart', ...m, dir: path.join(MODULES_DIR, dir) };
  } catch {
    return null;
  }
}

async function list() {
  let dirs = [];
  try {
    dirs = (await fsp.readdir(MODULES_DIR, { withFileTypes: true })).filter((d) => d.isDirectory()).map((d) => d.name);
  } catch {
    /* no modules folder */
  }
  const out = [];
  for (const d of dirs) {
    const m = await readManifest(d);
    if (m) out.push(m);
  }
  out.sort((a, b) => (a.order ?? 100) - (b.order ?? 100) || a.name.localeCompare(b.name));
  return out;
}

async function get(id) {
  const m = (await list()).find((x) => x.id === id);
  if (!m) throw new HttpError(404, `Unknown module "${id}"`);
  return m;
}

function publicInfo(m) {
  const r = running.get(m.id);
  const { dir, runtime, ...rest } = m;
  return {
    ...rest,
    runtime: runtime ? runtime.type : null,
    state: m.status !== 'ready' ? m.status : r ? r.state : 'stopped',
    error: r && r.error ? r.error : null,
    url: m.status === 'ready' && runtime ? `/m/${m.id}/` : null,
  };
}

// ---------------------------------------------------------------- python
let pythonCache;
function findPython() {
  if (pythonCache !== undefined) return pythonCache;
  const candidates = [];
  if (process.env.LAB_PYTHON) candidates.push([process.env.LAB_PYTHON, []]);
  const lad = process.env.LOCALAPPDATA;
  if (lad) {
    const base = path.join(lad, 'Programs', 'Python');
    try {
      fs.readdirSync(base)
        .filter((n) => /^Python3\d+$/.test(n))
        .sort((a, b) => +b.slice(7) - +a.slice(7))
        .forEach((n) => candidates.push([path.join(base, n, 'python.exe'), []]));
    } catch {
      /* not installed per-user */
    }
  }
  if (process.platform === 'win32') candidates.push(['py', ['-3']]);
  candidates.push(['python3', []], ['python', []]);
  for (const [cmd, pre] of candidates) {
    try {
      const r = spawnSync(cmd, [...pre, '-c', 'import sys; print(sys.version_info[0]*100+sys.version_info[1])'], {
        encoding: 'utf8',
        windowsHide: true,
        timeout: 8000,
      });
      if (r.status === 0 && +r.stdout.trim() >= 310) return (pythonCache = { cmd, pre });
    } catch {
      /* try next */
    }
  }
  return (pythonCache = null);
}

// ---------------------------------------------------------------- lifecycle
function freePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.unref();
    s.on('error', reject);
    s.listen(0, '127.0.0.1', () => {
      const { port } = s.address();
      s.close(() => resolve(port));
    });
  });
}

function probe(port, p) {
  return new Promise((resolve) => {
    const req = http.get({ host: '127.0.0.1', port, path: p, timeout: 1500 }, (res) => {
      res.resume();
      resolve(res.statusCode < 500);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
  });
}

// ---- process bookkeeping: outputs/.pids.json lists the module processes of every running hub, so a hub that was
// killed (crash, taskkill /F, power loss) can end the orphans it left behind instead of leaving stale module code
// running on old ports.
const PID_FILE = path.join(OUTPUTS_DIR, '.pids.json');

async function pidFile(update) {
  return withLock('pids', async () => {
    const data = (await readJsonFile(PID_FILE)) || {};
    if (!data.hubs || typeof data.hubs !== 'object') data.hubs = {};
    const r = update ? update(data) : null;
    if (update) {
      await fsp.mkdir(OUTPUTS_DIR, { recursive: true });
      await writeJsonAtomic(PID_FILE, data, 1).catch(() => {});
    }
    return r === undefined ? data : r || data;
  });
}
const recordPid = (id, info) => pidFile((d) => ((d.hubs[process.pid] = d.hubs[process.pid] || {})[id] = info)).catch(() => {});
const forgetPid = (id, pid) =>
  pidFile((d) => {
    const mine = d.hubs[process.pid];
    if (mine && mine[id] && mine[id].pid === pid) delete mine[id];
    if (mine && !Object.keys(mine).length) delete d.hubs[process.pid];
  }).catch(() => {});

const alive = (pid) => {
  try {
    process.kill(pid, 0);
    return true;
  } catch (e) {
    return e.code === 'EPERM';
  }
};

/** Command line of a process, or null when it does not exist. */
function commandLineOf(pid) {
  return new Promise((resolve) => {
    const [cmd, args] =
      process.platform === 'win32'
        ? ['powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', `(Get-CimInstance Win32_Process -Filter 'ProcessId=${+pid}').CommandLine`]]
        : ['ps', ['-o', 'args=', '-p', String(+pid)]];
    execFile(cmd, args, { windowsHide: true, timeout: 15000 }, (err, out) => resolve(err ? null : String(out).trim() || null));
  });
}

function killTree(proc) {
  if (!proc || proc.exitCode !== null) return;
  if (process.platform === 'win32') execFile('taskkill', ['/pid', String(proc.pid), '/T', '/F'], { windowsHide: true }, () => {});
  else proc.kill('SIGTERM');
}
function killPidSync(pid) {
  try {
    if (process.platform === 'win32') spawnSync('taskkill', ['/pid', String(pid), '/T', '/F'], { windowsHide: true, timeout: 8000 });
    else process.kill(pid, 'SIGTERM');
  } catch {
    /* gone */
  }
}

let reclaimed = null;
/** End module processes left by a hub that no longer runs. A process is only touched when its command line still
 *  names the module's outputs folder (a reused PID of some other program is left alone). Returns the PIDs ended. */
function reclaimStale() {
  if (!reclaimed) {
    reclaimed = (async () => {
      const ended = [];
      const data = await pidFile();
      const drop = [];
      for (const [hub, mods] of Object.entries(data.hubs)) {
        if (+hub === process.pid || alive(+hub)) continue; // a hub that is still running owns its modules
        for (const [id, info] of Object.entries(mods || {})) {
          if (!info || !info.pid || !alive(info.pid)) continue;
          const cl = await commandLineOf(info.pid);
          if (cl && info.marker && cl.toLowerCase().includes(String(info.marker).toLowerCase())) {
            killPidSync(info.pid);
            ended.push({ id, pid: info.pid });
          }
        }
        drop.push(hub);
      }
      if (drop.length) await pidFile((d) => drop.forEach((h) => delete d.hubs[h])).catch(() => {});
      if (ended.length) console.log(`  Ended ${ended.length} module process(es) left by an earlier run: ${ended.map((e) => e.id).join(', ')}`);
      return ended;
    })().catch(() => []);
  }
  return reclaimed;
}

// ---- code stamp: a module whose files changed since it started is restarted on the next request
const STAMP_SKIP = /^(tests?|__pycache__|node_modules|\.git|outputs?)$/i;
async function stampDir(dir, depth, acc) {
  for (const e of await fsp.readdir(dir, { withFileTypes: true }).catch(() => [])) {
    if (STAMP_SKIP.test(e.name)) continue;
    const abs = path.join(dir, e.name);
    if (e.isDirectory()) {
      if (depth < 4) await stampDir(abs, depth + 1, acc);
    } else if (/\.(py|json)$/i.test(e.name)) {
      const st = await fsp.stat(abs).catch(() => null);
      if (st) {
        acc.n++;
        acc.t = Math.max(acc.t, Math.round(st.mtimeMs));
        acc.s += st.size;
      }
    }
  }
}
async function codeStamp(m) {
  const acc = { n: 0, t: 0, s: 0 };
  await stampDir(m.dir, 0, acc);
  await stampDir(SDK_PY, 0, acc);
  return `${acc.n}:${acc.t}:${acc.s}`;
}
const STAMP_EVERY_MS = 5000;

async function start(m, entry) {
  const rt = m.runtime;
  if (!rt) throw new HttpError(400, `Module "${m.id}" has no runtime`);
  let cmd;
  let pre = [];
  if (rt.type === 'python') {
    const py = findPython();
    if (!py) throw new HttpError(500, 'Python 3.10+ not found. Run setup.ps1 or set LAB_PYTHON.');
    ({ cmd, pre } = py);
  } else if (rt.type === 'command') {
    cmd = rt.command;
  } else {
    throw new HttpError(400, `Unsupported runtime "${rt.type}"`);
  }
  const port = await freePort();
  const outputs = path.join(OUTPUTS_DIR, m.id);
  await fsp.mkdir(outputs, { recursive: true });
  entry.stamp = await codeStamp(m);
  entry.stampAt = Date.now();
  const subst = (a) => String(a).replace('{port}', port).replace('{outputs}', outputs).replace('{module}', m.dir);
  const args = [...pre, ...(rt.args || []).map(subst)];
  const env = {
    ...process.env,
    PYTHONPATH: [m.dir, SDK_PY, process.env.PYTHONPATH].filter(Boolean).join(path.delimiter),
    PYTHONIOENCODING: 'utf-8',
    PYTHONUNBUFFERED: '1',
    FOLIO_LAB: '1',
    FOLIO_SUITE_DIR: require('./suite').SUITE_DIR,
  };
  const proc = spawn(cmd, args, { cwd: path.resolve(m.dir, rt.cwd || '.'), env, windowsHide: true });
  entry.proc = proc;
  entry.port = port;
  const keep = (buf) => {
    for (const line of buf.toString('utf8').split(/\r?\n/)) {
      if (!line.trim()) continue;
      entry.log.push(line);
      if (entry.log.length > 200) entry.log.shift();
      console.log(`  [${m.id}] ${line}`);
    }
  };
  proc.stdout.on('data', keep);
  proc.stderr.on('data', keep);
  proc.stdout.on('error', () => {});
  proc.stderr.on('error', () => {});
  if (proc.pid) recordPid(m.id, { pid: proc.pid, port, marker: outputs, started: new Date().toISOString() });

  return new Promise((resolve, reject) => {
    let done = false;
    proc.on('exit', (code) => {
      forgetPid(m.id, proc.pid);
      entry.state = 'stopped';
      if (!done) {
        done = true;
        entry.error = `exited with code ${code}: ${entry.log.slice(-6).join(' | ')}`;
        entry.state = 'error';
        reject(new HttpError(502, `Module "${m.id}" could not start (${entry.error})`));
      } else if (running.get(m.id) === entry) {
        running.delete(m.id);
      }
    });
    proc.on('error', (e) => {
      if (done) return;
      done = true;
      entry.state = 'error';
      entry.error = e.message;
      reject(new HttpError(502, `Module "${m.id}" could not start: ${e.message}`));
    });
    const t0 = Date.now();
    (async function poll() {
      while (!done) {
        if (await probe(port, rt.health || '/')) {
          done = true;
          entry.state = 'running';
          return resolve(port);
        }
        if (Date.now() - t0 > START_TIMEOUT) {
          done = true;
          entry.state = 'error';
          entry.error = 'start timed out';
          killTree(proc);
          return reject(new HttpError(504, `Module "${m.id}" did not answer within ${START_TIMEOUT / 1000} s`));
        }
        await new Promise((r) => setTimeout(r, 200));
      }
    })();
  });
}

/** Port of the running module, starting it if needed. The slot in `running` is taken before the first await, so
 *  parallel first requests (the module page and its API calls, the dashboard) share one start and one process. */
async function ensure(id) {
  await reclaimStale();
  const r = running.get(id);
  if (r && (r.state === 'starting' || r.state === 'running')) {
    if (r.state === 'running' && Date.now() - r.stampAt > STAMP_EVERY_MS) {
      r.stampAt = Date.now();
      const m = await get(id).catch(() => null);
      const now = m ? await codeStamp(m).catch(() => r.stamp) : r.stamp;
      if (now !== r.stamp && running.get(id) === r) {
        console.log(`  [${id}] files changed since the module started: restarting it`);
        running.delete(id);
        killTree(r.proc);
        return ensure(id);
      }
    }
    return r.ready;
  }
  const entry = { proc: null, port: null, state: 'starting', error: null, log: [], ready: null, stamp: '', stampAt: Date.now() };
  running.set(id, entry);
  entry.ready = (async () => {
    try {
      const m = await get(id);
      if (m.status !== 'ready') throw new HttpError(409, `Module "${m.name}" is ${m.status}`);
      return await start(m, entry);
    } catch (e) {
      entry.state = 'error';
      entry.error = entry.error || e.message;
      throw e;
    }
  })();
  entry.ready.catch(() => {});
  return entry.ready;
}

function stop(id) {
  const r = running.get(id);
  if (!r) return false;
  running.delete(id);
  killTree(r.proc);
  return true;
}

function stopAll() {
  for (const [id, r] of [...running.entries()]) {
    running.delete(id);
    if (r.proc && r.proc.pid && r.proc.exitCode === null) killPidSync(r.proc.pid);
  }
  try {
    // forget this hub's entry (sync: the process is exiting)
    const d = JSON.parse(fs.readFileSync(PID_FILE, 'utf8'));
    if (d.hubs && d.hubs[process.pid]) {
      delete d.hubs[process.pid];
      fs.writeFileSync(PID_FILE, JSON.stringify(d));
    }
  } catch {
    /* no file */
  }
}
process.on('exit', stopAll);
for (const sig of ['SIGINT', 'SIGTERM', 'SIGBREAK', 'SIGHUP']) {
  process.on(sig, () => {
    stopAll();
    process.exit(0);
  });
}
// ---------------------------------------------------------------- calls and proxy
/** JSON POST to a module endpoint (used by the hub, e.g. for Refresh). */
async function call(id, p, body) {
  const port = await ensure(id);
  const data = Buffer.from(JSON.stringify(body || {}));
  return new Promise((resolve, reject) => {
    const req = http.request(
      { host: '127.0.0.1', port, path: p, method: 'POST', headers: { 'Content-Type': 'application/json', 'Content-Length': data.length } },
      (res) => {
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          let j;
          try {
            j = JSON.parse(Buffer.concat(chunks).toString('utf8'));
          } catch {
            return reject(new HttpError(502, `Module "${id}" answered with something other than JSON`));
          }
          if (res.statusCode >= 400) return reject(new HttpError(res.statusCode, j.error || `Module "${id}" error ${res.statusCode}`));
          resolve(j);
        });
      }
    );
    req.setTimeout(300000, () => req.destroy(new HttpError(504, `Module "${id}" timed out`)));
    req.on('error', reject);
    req.end(data);
  });
}

const HOP = new Set(['connection', 'keep-alive', 'proxy-connection', 'transfer-encoding', 'upgrade', 'host']);

/** Forward a browser request under /m/<id>/... to the module. */
async function proxy(req, res, id, rest, search) {
  const port = await ensure(id);
  const headers = {};
  for (const [k, v] of Object.entries(req.headers)) if (!HOP.has(k)) headers[k] = v;
  headers.host = `127.0.0.1:${port}`;
  headers['x-forwarded-prefix'] = `/m/${id}`;
  await new Promise((resolve, reject) => {
    const up = http.request({ host: '127.0.0.1', port, path: rest + search, method: req.method, headers }, (ur) => {
      const h = {};
      for (const [k, v] of Object.entries(ur.headers)) if (!HOP.has(k)) h[k] = v;
      res.writeHead(ur.statusCode, h);
      ur.pipe(res);
      ur.on('end', resolve);
      // the module died mid-answer: end what the browser got instead of leaving it hanging
      ur.on('error', () => {
        res.destroy();
        resolve();
      });
      ur.on('aborted', () => {
        res.destroy();
        resolve();
      });
    });
    up.setTimeout(300000, () => up.destroy(new HttpError(504, `Module "${id}" timed out`)));
    up.on('error', (e) => reject(e.status ? e : new HttpError(502, `Module "${id}" unreachable: ${e.message}`)));
    // the browser left (tab closed, request cancelled): stop the upstream request too
    res.on('close', () => {
      if (!res.writableFinished) up.destroy();
      resolve();
    });
    req.on('error', () => up.destroy());
    req.pipe(up);
  });
}

module.exports = { MODULES_DIR, OUTPUTS_DIR, list, get, publicInfo, ensure, stop, stopAll, call, proxy, findPython, reclaimStale };
