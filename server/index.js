'use strict';
// Folio Lab hub: report editor API, analysis-module proxy (/m/<id>/) and static frontend. Localhost only.
const http = require('http');
const fs = require('fs');
const fsp = fs.promises;
const path = require('path');
const { ROOT, HttpError, exists, safeFilename, readJsonFile } = require('./util');
const { localizeDeep, langOf } = require('./i18n');
const P = require('./projects');
const tools = require('./projecttools');
const spell = require('./spell');
const compiler = require('./compiler');
const synctex = require('./synctex');
const tex = require('./tex');
const combiner = require('./combine');
const modules = require('./modules');
const lab = require('./lab');
const labManager = require('./labmanager');
const labValues = require('./labvalues');
const suite = require('./suite');
const portable = require('./portable');
const importer = require('./importer');
const folio = require('./folio');
const exporter = require('./exporter');

// 4330 by default so Folio Lab can run next to a plain Folio (4321). Override with FOLIO_PORT or --port=N.
const PORT = +(process.argv.find((a) => a.startsWith('--port=')) || '').slice(7) || +process.env.FOLIO_PORT || 4330;
const HOST = process.env.FOLIO_HOST || '127.0.0.1';
const PUBLIC = path.join(ROOT, 'public');
const NM = path.join(ROOT, 'node_modules');
const MAX_BODY = 512 * 1024 * 1024; // ZIP imports and file uploads
const MAX_JSON = 128 * 1024 * 1024; // JSON routes (result bundles carry figures and raw files as base64)

const STATIC_MOUNTS = [
  ['/vendor/monaco/', path.join(NM, 'monaco-editor', 'min')],
  ['/vendor/pdfjs/', path.join(NM, 'pdfjs-dist', 'build')],
  ['/vendor/pdfjs-cmaps/', path.join(NM, 'pdfjs-dist', 'cmaps')],
  ['/vendor/pdfjs-fonts/', path.join(NM, 'pdfjs-dist', 'standard_fonts')],
  ['/', PUBLIC],
];

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.map': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.webp': 'image/webp',
  '.bmp': 'image/bmp',
  '.ico': 'image/x-icon',
  '.pdf': 'application/pdf',
  '.ttf': 'font/ttf',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.pfb': 'application/octet-stream',
  '.bcmap': 'application/octet-stream',
  '.tex': 'text/plain; charset=utf-8',
  '.bib': 'text/plain; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8',
  '.csv': 'text/plain; charset=utf-8',
  '.log': 'text/plain; charset=utf-8',
};
const mime = (p) => MIME[path.extname(p).toLowerCase()] || 'application/octet-stream';

// ---------------------------------------------------------------- helpers
const SECURITY_HEADERS = { 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer' };
// Files of a project, an imported ZIP or a module environment are user data, not part of the app. Types that can
// run script when opened in a tab (SVG, HTML, XML) are served in a sandbox with no script and no network.
const ACTIVE_TYPE = /\.(svg|svgz|html?|xhtml|xml|xsl|mht|mhtml)$/i;
const SANDBOX_CSP = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:";

function send(res, status, body, headers = {}) {
  res.writeHead(status, { 'Cache-Control': 'no-store', ...SECURITY_HEADERS, ...headers });
  res.end(body);
}
function json(res, data, status = 200) {
  if (res.folioLang === 'de') data = localizeDeep(data, 'de');
  send(res, status, JSON.stringify(data), { 'Content-Type': 'application/json; charset=utf-8' });
}
/** Send a file. `user` marks user data (see ACTIVE_TYPE). A failing stream ends the response instead of crashing the hub. */
async function sendFile(res, abs, extraHeaders = {}, { user = false, head = false } = {}) {
  let st;
  try {
    st = await fsp.stat(abs);
  } catch {
    throw new HttpError(404, 'Not found');
  }
  if (!st.isFile()) throw new HttpError(404, 'Not found');
  const headers = { 'Content-Type': mime(abs), 'Content-Length': st.size, 'Cache-Control': 'no-store', ...SECURITY_HEADERS, ...extraHeaders };
  if (user && (ACTIVE_TYPE.test(abs) || !MIME[path.extname(abs).toLowerCase()])) headers['Content-Security-Policy'] = SANDBOX_CSP;
  await new Promise((resolve, reject) => {
    const stream = fs.createReadStream(abs);
    stream.once('open', () => {
      res.writeHead(200, headers);
      if (head) {
        stream.destroy();
        res.end();
      } else {
        stream.pipe(res);
      }
      resolve();
    });
    // a file that vanishes or is locked before it opens is a 404/409; after that the response is simply ended
    stream.once('error', (e) => (res.headersSent ? res.destroy() : reject(e.code === 'ENOENT' ? new HttpError(404, 'Not found') : new HttpError(409, 'The file is busy; try again'))));
    res.once('close', () => stream.destroy());
  });
}
function readBody(req, max = MAX_BODY) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    if (+req.headers['content-length'] > max) {
      req.resume();
      return reject(new HttpError(413, 'Upload too large'));
    }
    req.on('data', (c) => {
      size += c.length;
      if (size > max) {
        reject(new HttpError(413, 'Upload too large'));
        req.destroy();
        return;
      }
      chunks.push(c);
    });
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
    req.on('aborted', () => reject(new HttpError(400, 'Request cancelled')));
  });
}
async function readJson(req) {
  const b = await readBody(req, MAX_JSON);
  if (!b.length) return {};
  try {
    return JSON.parse(b.toString('utf8'));
  } catch {
    throw new HttpError(400, 'Invalid JSON');
  }
}
function contentDisposition(name) {
  const ascii = name.replace(/[^\x20-\x7e]/g, '_').replace(/"/g, '');
  return `attachment; filename="${ascii}"; filename*=UTF-8''${encodeURIComponent(name)}`;
}
const projectFilename = (meta, ext) => contentDisposition(safeFilename(meta.name, 'project') + ext);

// ---------------------------------------------------------------- routes
const routes = [];
function route(method, pattern, handler) {
  const keys = [];
  const re = new RegExp('^' + pattern.replace(/:(\w+)/g, (_, k) => (keys.push(k), '([^/]+)')) + '$');
  routes.push({ method, re, keys, handler });
}

route('GET', '/api/status', async (req, res, p, q) => {
  const t = tex.detect(q.get('refresh') === '1');
  json(res, { tex: t, version: require('../package.json').version, engines: P.ENGINES });
});

route('GET', '/api/templates', async (req, res) => json(res, await P.listTemplates()));
route('GET', '/api/projects', async (req, res) => json(res, await P.listProjects()));
route('POST', '/api/projects', async (req, res) => json(res, await P.createProject(await readJson(req)), 201));
route('POST', '/api/projects/import', async (req, res, p, q) => {
  const buf = await readBody(req);
  json(res, await P.importZip(q.get('name') || 'Imported Project', buf), 201);
});
// project trash: a deleted report stays restorable for 30 days
route('GET', '/api/trash', async (req, res) => json(res, await P.listTrashedProjects()));
route('POST', '/api/trash/:entry/restore', async (req, res, p) => json(res, await P.restoreProject(p.entry)));

// Combine several projects into one (see server/combine.js).
// one handler for both stage routes (Combine and the import dialog)
const stageUpload = async (req, res, p, q) => {
  const buf = await readBody(req);
  json(res, await combiner.stageZip(q.get('name') || 'Project.zip', buf), 201);
};
route('POST', '/api/combine/stage', stageUpload);
route('DELETE', '/api/combine/stage/:sid', async (req, res, p) => {
  await combiner.removeStage(p.sid);
  json(res, { ok: true });
});
route('POST', '/api/combine/analyze', async (req, res) => {
  const body = await readJson(req);
  json(res, await combiner.analyzeProject(String(body.project || '')));
});
route('POST', '/api/combine', async (req, res) => json(res, await combiner.combine(await readJson(req)), 201));

route('GET', '/api/projects/:id', async (req, res, p) => {
  const meta = await P.readMeta(p.id);
  const files = await P.listFiles(p.id);
  const build = await readJsonFile(path.join(P.outputDir(p.id), 'build.json')); // null: never compiled
  json(res, { ...meta, files, build, compiling: compiler.isRunning(p.id) });
});
route('PATCH', '/api/projects/:id', async (req, res, p) => json(res, await P.updateMeta(p.id, await readJson(req))));
route('DELETE', '/api/projects/:id', async (req, res, p) => {
  await compiler.stopAndWait(p.id); // the TeX process must have ended before the folder moves
  json(res, { ok: true, ...(await P.deleteProject(p.id)) });
});
route('POST', '/api/projects/:id/recover', async (req, res, p) => json(res, await P.recoverProject(p.id, res.folioLang)));
route('POST', '/api/projects/:id/duplicate', async (req, res, p) => json(res, await P.duplicateProject(p.id, { history: (await readJson(req)).history === true, lang: res.folioLang }), 201));
// Q22 a): exporting the PDF or ZIP fixes the current result revisions. The export button calls this (POST) before it
// downloads; the download itself (GET) changes nothing.
route('POST', '/api/projects/:id/issue', async (req, res, p) => {
  const how = (await readJson(req)).how;
  await lab.issueAll(p.id, how === 'pdf' ? 'pdf' : 'zip');
  json(res, { ok: true });
});
route('GET', '/api/projects/:id/zip', async (req, res, p, q) => {
  const meta = await P.readMeta(p.id);
  if (q.get('portable') === '1') {
    // self-contained folder for any other LaTeX project (server/portable.js)
    const out = await portable.exportPortable(p.id, { prefix: q.get('prefix') || '' });
    send(res, 200, out.buffer, { 'Content-Type': 'application/zip', 'Content-Disposition': contentDisposition(out.filename) });
    return;
  }
  const deps = await lab.dependencies(p.id).catch(() => null); // A8 / UI-09: what the results rest on
  const buf = await P.zipProject(p.id, deps ? [{ name: 'lab/dependencies.json', data: Buffer.from(JSON.stringify(deps, null, 2)) }] : []);
  send(res, 200, buf, { 'Content-Type': 'application/zip', 'Content-Disposition': projectFilename(meta, '.zip') });
});

route('GET', '/api/projects/:id/files', async (req, res, p) => json(res, await P.listFiles(p.id)));
route('GET', '/api/projects/:id/file', async (req, res, p, q) => {
  await P.readMeta(p.id);
  const { abs, rel } = P.resolveFile(p.id, q.get('path'));
  const headers = q.get('download') === '1' ? { 'Content-Disposition': contentDisposition(path.basename(rel)) } : {};
  const version = await P.fileVersion(p.id, rel);
  if (version) headers['X-Folio-Version'] = version; // the editor sends it back as the base of its next save
  await sendFile(res, abs, headers, { user: true });
});
// Saving carries the version the editor last saw (X-Folio-Base). A file that changed since answers 409 with
// {conflict: true}; X-Folio-Force: 1 saves anyway (the user chose "keep mine"). Without the header nothing is checked.
route('PUT', '/api/projects/:id/file', async (req, res, p, q) => {
  await P.readMeta(p.id);
  const data = await readBody(req);
  const base = String(req.headers['x-folio-base'] || '') || null;
  const r = await P.writeFile(p.id, q.get('path'), data, { base, force: req.headers['x-folio-force'] === '1' });
  json(res, { ok: true, path: r.path, size: data.length, version: r.version });
});
route('DELETE', '/api/projects/:id/file', async (req, res, p, q) => {
  json(res, { ok: true, ...(await P.deletePath(p.id, q.get('path'))) }); // goes to the project's trash
});
route('GET', '/api/projects/:id/trash', async (req, res, p) => json(res, await P.listTrash(p.id)));
route('POST', '/api/projects/:id/trash/:entry/restore', async (req, res, p) => json(res, await P.restoreTrash(p.id, p.entry)));
route('GET', '/api/projects/:id/history', async (req, res, p, q) => json(res, await P.fileHistory(p.id, q.get('path'))));
route('GET', '/api/projects/:id/history/file', async (req, res, p, q) => {
  const data = await P.readSnapshot(p.id, q.get('path'), q.get('id'));
  send(res, 200, data, { 'Content-Type': 'text/plain; charset=utf-8' });
});
// restore = write the snapshot back as the current text; the text it replaces is snapshotted first, so a restore can be undone
route('POST', '/api/projects/:id/history/restore', async (req, res, p) => {
  const body = await readJson(req);
  const data = await P.readSnapshot(p.id, body.path, body.id);
  const r = await P.writeFile(p.id, body.path, data, { snapshot: 'force' });
  json(res, { ok: true, path: r.path, version: r.version });
});
route('POST', '/api/projects/:id/folder', async (req, res, p) => {
  const body = await readJson(req);
  json(res, { ok: true, path: await P.makeDir(p.id, body.path) });
});
// body.updateRefs: also fix \input, \include, \includegraphics and bibliography paths; body.dryRun: only list them
route('POST', '/api/projects/:id/rename', async (req, res, p) => {
  const body = await readJson(req);
  if (!body.updateRefs && !body.dryRun) return json(res, { ok: true, path: await P.renamePath(p.id, body.from, body.to) });
  json(res, { ok: true, ...(await tools.renameWithRefs(p.id, body.from, body.to, { updateRefs: !!body.updateRefs, dryRun: !!body.dryRun })) });
});
// project-wide search and replace (preview first: replace without apply writes nothing) and word count
route('POST', '/api/projects/:id/search', async (req, res, p) => {
  await P.readMeta(p.id);
  json(res, await tools.search(p.id, await readJson(req)));
});
route('POST', '/api/projects/:id/replace', async (req, res, p) => {
  await P.readMeta(p.id);
  json(res, await tools.replaceAll(p.id, await readJson(req)));
});
route('GET', '/api/projects/:id/wordcount', async (req, res, p) => json(res, await tools.wordCount(p.id)));
// spell check of the editor (worker thread, dictionaries are separate npm packages; the text stays on this computer)
route('GET', '/api/projects/:id/spell', async (req, res, p) => json(res, await spell.status(P, p.id)));
route('POST', '/api/projects/:id/spell/check', async (req, res, p) => json(res, await spell.check(P, p.id, await readJson(req))));
route('POST', '/api/projects/:id/spell/suggest', async (req, res, p) => json(res, await spell.suggest(P, p.id, await readJson(req))));
route('POST', '/api/projects/:id/spell/words', async (req, res, p) => json(res, await spell.words(P, p.id, await readJson(req))));
route('GET', '/api/projects/:id/symbols', async (req, res, p) => json(res, await P.symbols(p.id)));

route('POST', '/api/projects/:id/compile', async (req, res, p) => {
  const body = await readJson(req);
  json(res, await compiler.compile(p.id, body));
});
route('POST', '/api/projects/:id/stop', async (req, res, p) => json(res, { stopped: compiler.stop(p.id) }));
route('POST', '/api/projects/:id/clean', async (req, res, p) => {
  await P.readMeta(p.id);
  await compiler.clean(p.id);
  json(res, { ok: true });
});
route('GET', '/api/projects/:id/output.pdf', async (req, res, p, q) => {
  const meta = await P.readMeta(p.id);
  const headers = q.get('download') === '1' ? { 'Content-Disposition': projectFilename(meta, '.pdf') } : { 'Content-Disposition': 'inline' };
  await sendFile(res, path.join(P.outputDir(p.id), 'output.pdf'), headers);
});
route('GET', '/api/projects/:id/output.log', async (req, res, p) => {
  await P.readMeta(p.id);
  await sendFile(res, path.join(P.outputDir(p.id), 'output.log'));
});

const buildInfo = async (id) => {
  const b = await readJsonFile(path.join(P.outputDir(id), 'build.json'));
  if (!b || !b.job) throw new HttpError(404, 'Compile the document first');
  return b;
};
route('GET', '/api/projects/:id/synctex/forward', async (req, res, p, q) => {
  const build = await buildInfo(p.id);
  const boxes = await synctex.forward(P.buildDir(p.id), build.job + '.pdf', q.get('file'), +q.get('line') || 1, +q.get('column') || 0);
  json(res, boxes);
});
route('GET', '/api/projects/:id/synctex/inverse', async (req, res, p, q) => {
  const build = await buildInfo(p.id);
  const r = await synctex.inverse(P.buildDir(p.id), build.job + '.pdf', +q.get('page'), +q.get('x'), +q.get('y'));
  json(res, r || {});
});

// ---------------------------------------------------------------- analysis modules (server/modules.js)
route('GET', '/api/suite', async (req, res) => json(res, await suite.list()));
route('GET', '/api/suite/envs', async (req, res) => json(res, await suite.envs())); // UI-09: open environment per module
route('POST', '/api/suite/projects', async (req, res) => json(res, await suite.create(await readJson(req)), 201));
route('PATCH', '/api/suite/projects/:pid', async (req, res, p) => json(res, await suite.update(p.pid, await readJson(req))));
route('POST', '/api/suite/active', async (req, res) => json(res, await suite.activate((await readJson(req)).id)));
route('GET', '/api/modules', async (req, res) => json(res, (await modules.list()).map(modules.publicInfo)));
route('POST', '/api/modules/:id/start', async (req, res, p) => {
  await modules.ensure(p.id);
  json(res, modules.publicInfo(await modules.get(p.id)));
});
route('POST', '/api/modules/:id/stop', async (req, res, p) => json(res, { stopped: modules.stop(p.id) }));
route('POST', '/api/modules/:id/figure', async (req, res, p) => json(res, await lab.previewLive(p.id, await readJson(req))));
route('POST', '/api/modules/:id/restyle', async (req, res, p) => json(res, await lab.restyle(p.id, await readJson(req))));
// reference curves of a graph (sdk/python/laboverlay.py), for module pages and the report's graph window alike
route('POST', '/api/modules/:id/overlay/:action', async (req, res, p) => {
  if (!['load', 'save', 'parse', 'datasets', 'dataset', 'factor'].includes(p.action)) throw new HttpError(404, 'Unknown action');
  const answer = await modules.call(p.id, `/api/env/overlay_${p.action}`, await readJson(req));
  if (answer && answer.error) throw new HttpError(400, answer.error);
  json(res, answer);
});

// ---------------------------------------------------------------- results in reports (server/lab.js)
route('GET', '/api/projects/:id/lab', async (req, res, p) => json(res, await lab.list(p.id)));
route('POST', '/api/projects/:id/lab', async (req, res, p, q) => json(res, await lab.save(p.id, await readJson(req), q.get('mode') || undefined), 201));
route('POST', '/api/projects/:id/lab/:slug/refresh', async (req, res, p) => json(res, await lab.refresh(p.id, p.slug, await readJson(req))));
route('POST', '/api/projects/:id/lab/:slug/pick', async (req, res, p) => json(res, await lab.repick(p.id, p.slug, await readJson(req))));
route('POST', '/api/projects/:id/lab/:slug/fork', async (req, res, p) => json(res, await lab.fork(p.id, p.slug, await readJson(req))));
route('POST', '/api/projects/:id/lab/:slug/preview', async (req, res, p) => json(res, await lab.preview(p.id, p.slug, await readJson(req))));
route('GET', '/api/projects/:id/lab/:slug/forks', async (req, res, p) => json(res, await lab.forksOf(p.id, p.slug)));
route('GET', '/api/projects/:id/lab/:slug/revisions', async (req, res, p) => json(res, await lab.revisions(p.id, p.slug)));
route('GET', '/api/projects/:id/lab/:slug/history', async (req, res, p) => json(res, await lab.history(p.id, p.slug))); // UI-09
route('GET', '/api/projects/:id/lab/:slug/compare', async (req, res, p, q) => json(res, await lab.compare(p.id, p.slug, q.get('a'), q.get('b'))));
route('POST', '/api/projects/:id/lab/:slug/restore', async (req, res, p) => json(res, await lab.restore(p.id, p.slug, (await readJson(req)).revision)));
route('POST', '/api/projects/:id/lab/:slug/issue', async (req, res, p) => json(res, await lab.issue(p.id, p.slug, 'manual')));
route('DELETE', '/api/projects/:id/lab/:slug', async (req, res, p, q) => {
  json(res, { ok: true, ...(await lab.remove(p.id, p.slug, { section: q.get('section') === '1' })) });
});
route('GET', '/api/projects/:id/lab/:slug/uses-info', async (req, res, p) => json(res, await lab.usesInfo(p.id, p.slug)));
route('POST', '/api/projects/:id/lab-undo', async (req, res, p) => json(res, await lab.restoreRemoved(p.id, (await readJson(req)).undo)));
// import manager (server/labmanager.js): list everything imported, delete any of it for good
route('GET', '/api/projects/:id/lab-values', async (req, res, p) => json(res, await labValues.catalogue(p.id)));
route('POST', '/api/projects/:id/lab-values/preview', async (req, res, p) => json(res, await labValues.previewDerived(p.id, await readJson(req))));
route('POST', '/api/projects/:id/lab-values/derived', async (req, res, p) => json(res, await labValues.addDerived(p.id, await readJson(req)), 201));
route('POST', '/api/projects/:id/lab-values/derived/:key', async (req, res, p) => json(res, await labValues.updateDerived(p.id, p.key, await readJson(req))));
route('GET', '/api/projects/:id/lab-manager', async (req, res, p) => json(res, await labManager.overview(p.id)));
route('POST', '/api/projects/:id/lab-manager/plan', async (req, res, p) => json(res, await labManager.plan(p.id, await readJson(req))));
route('POST', '/api/projects/:id/lab-manager/delete', async (req, res, p) => json(res, await labManager.execute(p.id, await readJson(req))));
route('POST', '/api/projects/:id/lab-manager/undo', async (req, res, p) => json(res, await labManager.undo(p.id, (await readJson(req)).undo)));
route('DELETE', '/api/projects/:id/lab-manager/kept/:name', async (req, res, p) => json(res, await labManager.deleteKept(p.id, p.name)));

// ---------------------------------------------------------------- import into reports (server/importer.js)
const srcDesc = (q) => ({ type: q.get('type'), project: q.get('project'), stage: q.get('stage') });
route('GET', '/api/import/sources', async (req, res, p, q) => json(res, await importer.sources(q.get('target') || '')));
route('GET', '/api/import/pieces', async (req, res, p, q) => json(res, await importer.pieces(srcDesc(q))));
route('GET', '/api/import/file', async (req, res, p, q) => sendFile(res, await importer.sourceFile(srcDesc(q), q.get('path')), {}, { user: true }));
route('POST', '/api/import/stage', stageUpload);
// Module environments of the active suite project as import sources (server/folio.js)
route('GET', '/api/folio/modules', async (req, res) => json(res, await folio.listModules()));
route('GET', '/api/folio/env', async (req, res, p, q) => json(res, await folio.envPieces(q.get('module'), q.get('env'), q.get('lang'), q.get('target'))));
route('GET', '/api/folio/file', async (req, res, p, q) => sendFile(res, await folio.stageFile(q.get('stage'), q.get('path')), {}, { user: true }));
// Export (overview → Export): chosen pieces of module environments, with data, measurement files and sources, as a ZIP
route('POST', '/api/export/zip', async (req, res) => {
  const out = await exporter.zip(await readJson(req));
  send(res, 200, out.buffer, { 'Content-Type': 'application/zip', 'Content-Disposition': contentDisposition(out.filename) });
});
route('POST', '/api/projects/:id/import', async (req, res, p) => json(res, await importer.importPieces(p.id, await readJson(req)), 201));
route('GET', '/api/projects/:id/import/links', async (req, res, p) => json(res, await importer.linkStates(p.id)));
route('POST', '/api/projects/:id/import/:slug/update', async (req, res, p) => json(res, await importer.update(p.id, p.slug, await readJson(req))));
route('POST', '/api/projects/:id/import/:slug/mode', async (req, res, p) => json(res, await importer.setMode(p.id, p.slug, (await readJson(req)).mode)));

// ---------------------------------------------------------------- static
async function serveStatic(req, res, pathname) {
  const head = req.method === 'HEAD';
  if (pathname === '/' || pathname === '/index.html') return sendFile(res, path.join(PUBLIC, 'index.html'), {}, { head });
  if (/^\/project\/[a-f0-9]{12}\/?$/.test(pathname)) return sendFile(res, path.join(PUBLIC, 'editor.html'), {}, { head });
  if (pathname === '/export' || pathname === '/export/') return sendFile(res, path.join(PUBLIC, 'export.html'), {}, { head });
  for (const [prefix, dir] of STATIC_MOUNTS) {
    if (!pathname.startsWith(prefix)) continue;
    const rel = decodeURIComponent(pathname.slice(prefix.length)); // a bad %-sequence throws URIError -> 400
    const abs = path.resolve(dir, rel);
    if (!abs.startsWith(path.resolve(dir) + path.sep)) continue;
    if (await exists(abs)) return sendFile(res, abs, prefix.startsWith('/vendor/') ? { 'Cache-Control': 'max-age=86400' } : {}, { head });
  }
  throw new HttpError(404, 'Not found');
}

// ---------------------------------------------------------------- server
function isAllowedHost(host) {
  if (!host) return false;
  const h = host.replace(/:\d+$/, '').replace(/^\[|\]$/g, '');
  return h === 'localhost' || h === '127.0.0.1' || h === '::1' || h === HOST;
}

/** Where a browser request comes from, by the headers the browser itself sets (a page cannot forge them). Requests
 *  without them (scripts, curl, the test tools) are not browser requests and pass. */
function checkOrigin(req, area) {
  const site = req.headers['sec-fetch-site'];
  if (site === 'cross-site' || site === 'same-site') {
    // a plain link click that opens a module page in a tab is harmless; anything else (image, frame, fetch, form) is not
    const navigation = area === 'm' && req.method === 'GET' && req.headers['sec-fetch-mode'] === 'navigate' && req.headers['sec-fetch-dest'] === 'document';
    if (!navigation) throw new HttpError(403, 'Cross-site request refused');
  }
  const origin = req.headers.origin;
  if (origin && origin !== 'null') {
    let oh = '';
    try {
      oh = new URL(origin).host;
    } catch {
      /* malformed */
    }
    if (oh !== req.headers.host) throw new HttpError(403, 'Forbidden origin');
  } else if (origin === 'null') {
    throw new HttpError(403, 'Forbidden origin');
  }
}

const server = http.createServer(async (req, res) => {
  res.folioLang = langOf(req);
  try {
    // Guard against DNS rebinding and cross-site requests from other web pages.
    if (!isAllowedHost(req.headers.host)) throw new HttpError(403, 'Forbidden host');
    let url;
    try {
      url = new URL(req.url, `http://${req.headers.host}`);
    } catch {
      throw new HttpError(400, 'Malformed URL');
    }
    const pathname = url.pathname;
    const mm = /^\/m\/([a-z0-9-]+)(\/.*)?$/.exec(pathname);
    if (mm) {
      checkOrigin(req, 'm');
      if (!mm[2]) return send(res, 302, '', { Location: `/m/${mm[1]}/${url.search}` });
      return await modules.proxy(req, res, mm[1], mm[2], url.search);
    }
    if (pathname.startsWith('/api/')) {
      checkOrigin(req, 'api');
      if (req.method !== 'GET' && req.headers['x-folio'] !== '1') throw new HttpError(403, 'Missing X-Folio header');
      for (const r of routes) {
        if (r.method !== req.method) continue;
        const m = r.re.exec(pathname);
        if (!m) continue;
        const params = {};
        r.keys.forEach((k, i) => (params[k] = decodeURIComponent(m[i + 1])));
        return await r.handler(req, res, params, url.searchParams);
      }
      throw new HttpError(404, 'Unknown API route');
    }
    if (req.method !== 'GET' && req.method !== 'HEAD') throw new HttpError(405, 'Method not allowed');
    await serveStatic(req, res, pathname);
  } catch (e) {
    const status = e instanceof URIError ? 400 : e.status || 500;
    if (status === 500) console.error(e);
    const message = e instanceof URIError ? 'Malformed URL' : e.message || 'Server error';
    if (!res.headersSent) json(res, { error: message, ...(e.body || {}) }, status);
    else res.destroy();
  }
});
server.on('clientError', (err, socket) => {
  if (socket.writable) socket.end('HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n');
});

// One bad request must not take the hub (and with it every module's proxy) down.
process.on('uncaughtException', (e) => console.error('Unexpected error (the hub keeps running):', e));
process.on('unhandledRejection', (e) => console.error('Unhandled rejection (the hub keeps running):', e));
server.on('error', (e) => {
  if (e.code === 'EADDRINUSE') {
    console.error(`Port ${PORT} is already in use. Is Folio Lab already running? Open http://localhost:${PORT}`);
    process.exit(1);
  }
  throw e;
});

server.listen(PORT, HOST, () => {
  const t = tex.detect();
  console.log('');
  console.log('  Folio Lab - data analysis and report writing');
  console.log(`  Open:      http://localhost:${PORT}`);
  console.log(`  Projects:  ${P.PROJECTS_DIR}`);
  const noTex = process.platform === 'win32' ? 'NOT FOUND - run setup.ps1'
    : 'NOT FOUND - install TeX Live (MacTeX on macOS) or set FOLIO_TEX_BIN to the folder with pdflatex';
  console.log(`  TeX:       ${t.found ? `${t.distribution} (${t.binDir})` : noTex}`);
  P.housekeeping(); // purge old trash, leftover temp files of a crashed write
  modules.reclaimStale(); // end module processes an earlier, crashed hub left behind
  modules.list().then((ms) => console.log(`  Modules:   ${ms.map((m) => m.name + (m.status === 'ready' ? '' : ' (' + m.status + ')')).join(', ') || 'none'}`));
  console.log('  Press Ctrl+C to stop.');
  console.log('');
  if (process.argv.includes('--open')) {
    const url = `http://localhost:${PORT}`;
    const cmd = process.platform === 'win32' ? 'cmd' : process.platform === 'darwin' ? 'open' : 'xdg-open';
    const args = process.platform === 'win32' ? ['/c', 'start', '', url] : [url];
    // no xdg-open (a server, a minimal Linux, WSL): say so instead of an "Unexpected error" trace
    const opener = require('child_process').spawn(cmd, args, { detached: true, stdio: 'ignore', windowsHide: true });
    opener.on('error', () => console.log(`  Could not open a browser (${cmd} not available). Open ${url} yourself.`));
    opener.unref();
  }
});
