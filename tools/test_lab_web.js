'use strict';
// Pure-logic checks for sdk/web: LabPlot maths, LabKeys parsing, LabTable comparison, LabFile accept matching.
// No browser, no server. Usage: node tools/test_lab_web.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function load(lang) {
  const sandbox = { console, setTimeout, clearTimeout };
  sandbox.window = sandbox;
  sandbox.LabUI = { lang: () => lang || 'de' };
  vm.createContext(sandbox);
  sandbox.addEventListener = () => {};
  for (const f of ['labcore.js', 'labtabs.js', 'labtable.js', 'labfile.js', 'labplot.js', 'labenv.js'])
    vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'sdk', 'web', f), 'utf8'), sandbox, { filename: f });
  return sandbox;
}
const near = (a, b, m) => assert.ok(Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(b)), `${m || ''} ${a} vs ${b}`);
const J = (x) => JSON.parse(JSON.stringify(x));
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

const AREA = { l: 50, t: 10, r: 450, b: 210 };            // 400 x 200 px
const VIEW = { x0: 0, x1: 100, y0: -1, y1: 1 };

test('mapper: data to pixel and back, y runs upwards', () => {
  const { LabPlot: P } = load();
  const m = P.mapper(AREA, VIEW);
  near(m.x(0), 50); near(m.x(100), 450); near(m.x(50), 250);
  near(m.y(-1), 210); near(m.y(1), 10); near(m.y(0), 110);
  for (const v of [0, 13.7, 100]) near(m.ix(m.x(v)), v);
  for (const v of [-1, 0.3, 1]) near(m.iy(m.y(v)), v);
});

test('mapper: reversed x axis (wavenumber) mirrors the pixels', () => {
  const { LabPlot: P } = load();
  const m = P.mapper(AREA, { x0: 400, x1: 4000, y0: 0, y1: 1 }, { invertX: true });
  near(m.x(4000), 50); near(m.x(400), 450);
  near(m.ix(50), 4000); near(m.ix(450), 400);
  near(m.ix(m.x(1234)), 1234);
});

test('zoomAt keeps the anchor in place and scales the span', () => {
  const { LabPlot: P } = load();
  const v = P.zoomAt(VIEW, 25, 0, 2, 'xy');
  near(v.x0, 12.5); near(v.x1, 62.5); near(v.y0, -0.5); near(v.y1, 0.5);
  const m0 = P.mapper(AREA, VIEW), m1 = P.mapper(AREA, v);
  near(m1.x(25), m0.x(25));                                // the anchor stays at the same pixel
  const vx = P.zoomAt(VIEW, 25, 0, 2, 'x');
  near(vx.y0, -1); near(vx.y1, 1);
  const out = P.zoomAt(v, 25, 0, 0.5, 'xy');
  near(out.x0, 0); near(out.x1, 100);
  assert.deepEqual(J(P.zoomAt(VIEW, 5, 5, NaN, 'xy')), VIEW);
});

test('boxView takes the box corners in any order and respects the axes', () => {
  const { LabPlot: P } = load();
  assert.deepEqual(J(P.boxView(VIEW, { x: 60, y: 0.5 }, { x: 20, y: -0.25 }, 'xy')), { x0: 20, x1: 60, y0: -0.25, y1: 0.5 });
  assert.deepEqual(J(P.boxView(VIEW, { x: 60, y: 0.5 }, { x: 20, y: -0.25 }, 'x')), { x0: 20, x1: 60, y0: -1, y1: 1 });
});

test('panBy and fit: view never leaves the bounds or exceeds them', () => {
  const { LabPlot: P } = load();
  const b = { x0: 0, x1: 100, y0: -1, y1: 1 };
  assert.deepEqual(J(P.fit({ x0: -20, x1: 30, y0: -1, y1: 1 }, b)), { x0: 0, x1: 50, y0: -1, y1: 1 });
  assert.deepEqual(J(P.fit({ x0: 80, x1: 130, y0: -1, y1: 1 }, b)), { x0: 50, x1: 100, y0: -1, y1: 1 });
  assert.deepEqual(J(P.fit({ x0: -50, x1: 500, y0: -9, y1: 9 }, b)), b);
  const tiny = P.fit({ x0: 50, x1: 50 + 1e-12, y0: 0, y1: 0.5 }, b);
  assert.ok(tiny.x1 - tiny.x0 >= 100 * 1e-6 * 0.999, 'minimum span');
  assert.deepEqual(J(P.fit(VIEW, null)), VIEW);
  const p = P.panBy({ x0: 10, x1: 20, y0: 0, y1: 1 }, 5, -2);
  assert.deepEqual(J(p), { x0: 15, x1: 25, y0: -2, y1: -1 });
});

test('ticks are the shared nice-tick algorithm', () => {
  const { LabPlot: P } = load();
  assert.deepEqual(J(P.ticks(0, 10, 5)), [0, 2, 4, 6, 8, 10]);
});

test('LabKeys: specs and events give the same canonical combination', () => {
  const { LabKeys: K } = load();
  assert.equal(K.parse('mod+o'), 'mod+o');
  assert.equal(K.parse('Ctrl+Shift+Z'), 'mod+shift+z');
  assert.equal(K.parse('mod+y'), 'mod+y');
  assert.equal(K.parse('Escape'), 'escape');
  assert.equal(K.parse('F3'), 'f3');
  assert.equal(K.parse('0'), '0');
  assert.equal(K.parse('shift+?'), '?');
  assert.equal(K.parse('shift+arrowleft'), 'shift+arrowleft');
  assert.equal(K.fromEvent({ key: 'Z', ctrlKey: true, shiftKey: true }), 'mod+shift+z');
  assert.equal(K.fromEvent({ key: 'z', metaKey: true }), 'mod+z');
  assert.equal(K.fromEvent({ key: 'Escape' }), 'escape');
  assert.equal(K.fromEvent({ key: '?', shiftKey: true }), '?');
  assert.equal(K.fromEvent({ key: ' ' }), 'space');
  assert.equal(K.fromEvent({ key: 'o', ctrlKey: true, altKey: true }), 'mod+alt+o');
});

test('LabTable.colKind: numeric column with decimal comma, minus sign and dashes', () => {
  const { LabTable: T } = load();
  assert.equal(T.colKind(['1,5', '−2,25', '–', '', '10']), 'num');
  assert.equal(T.colKind(['1,5', 'abc']), 'text');
  assert.equal(T.colKind(['–', '']), 'text');
  assert.equal(T.colKind(['1.234,5', '12']), 'num');
});

test('LabTable.cmp: numbers numerically, missing values always last, text naturally', () => {
  const { LabTable: T } = load();
  const sortNum = (vals, dir) => vals.slice().sort((a, b) => T.cmp(a, b, 'num', dir, 'de'));
  assert.deepEqual(J(sortNum(['10', '9,5', '–', '−1', ''], 1)), ['−1', '9,5', '10', '–', '']);
  assert.deepEqual(J(sortNum(['10', '9,5', '–', '−1', ''], -1)), ['10', '9,5', '−1', '–', '']);
  const sortTxt = (vals, dir) => vals.slice().sort((a, b) => T.cmp(a, b, 'text', dir, 'de'));
  assert.deepEqual(J(sortTxt(['Probe 10', 'probe 2', 'Probe 1'], 1)), ['Probe 1', 'probe 2', 'Probe 10']);
  assert.deepEqual(J(sortTxt(['b', '–', 'a'], -1)), ['b', 'a', '–']);
  assert.ok(T.isMissing('n/a') && T.isMissing(' – ') && !T.isMissing('0'));
});

test('LabFile.matches: extensions, wildcards, exact types, case', () => {
  const { LabFile: F } = load();
  assert.ok(F.matches({ name: 'a.FLPS', type: '' }, '.flps'));
  assert.ok(F.matches({ name: 'a.csv', type: 'text/csv' }, '.txt, .csv'));
  assert.ok(!F.matches({ name: 'a.pdf', type: 'application/pdf' }, '.txt,.csv'));
  assert.ok(F.matches({ name: 'x.png', type: 'image/png' }, 'image/*'));
  assert.ok(!F.matches({ name: 'x.txt', type: 'text/plain' }, 'image/*'));
  assert.ok(F.matches({ name: 'x.json', type: 'application/json' }, 'application/json'));
  assert.ok(F.matches({ name: 'anything', type: '' }, ''));
});

// labui.js with a minimal DOM stub: enough for LabUI.syncNote / syncNoteHtml and the language switch
function loadUi(lang) {
  const store = lang ? { 'folio.lang': JSON.stringify(lang) } : {};
  const added = [];
  const mk = () => ({
    id: '', open: false, style: {}, classList: { add() {}, toggle() {} },
    set innerHTML(h) { this.html = h; this.firstElementChild = { id: '', open: false, html: h, replaceWith(n) { added.push('replace'); }, remove() { added.push('remove'); } }; },
    appendChild(n) { added.push(n.html || 'child'); return n; },
  });
  const doc = { getElementById: () => null, head: mk(), body: mk(), documentElement: { lang: '', getAttribute: () => null, setAttribute() {}, removeAttribute() {} },
    createElement: mk, querySelectorAll: () => [], addEventListener() {} };
  const sb = { console, setTimeout, clearTimeout, document: doc, localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = v; } },
    location: { pathname: '/' }, addEventListener() {}, CustomEvent: function () {} };
  sb.window = sb;
  vm.createContext(sb);
  for (const f of ['labcore.js', 'labui.js']) vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'sdk', 'web', f), 'utf8'), sb, { filename: f });
  return { LabUI: sb.LabUI, LabCore: sb.LabCore, added, store };
}

test('syncModel: reads library_sync first, then library_error / sync_error; null when fine', () => {
  const { LabCore: C } = loadUi();
  assert.equal(C.syncModel(null), null);
  assert.equal(C.syncModel({}), null);
  assert.equal(C.syncModel({ library_sync: null }), null);
  const sync = { items: [{ name: 'qa', de: 'Einheit fehlt', en: 'unit missing' }], de: 'x', en: 'y' };
  const m = J(C.syncModel({ library_sync: sync, library_error: 'old' }));
  assert.equal(m.n, 1);
  assert.equal(m.items[0].name, 'qa');
  assert.equal(m.head.en, '1 entry is not used here');
  assert.equal(m.head.de, '1 Eintrag wird hier nicht verwendet');
  assert.equal(J(C.syncModel({ library_sync: { items: [{}, {}], de: '', en: '' } })).head.en, '2 entries are not used here');
  assert.equal(J(C.syncModel({ library_sync: sync }, 'modules')).head.de, '1 Eintrag wird in den Modulen nicht verwendet');
  const flat = J(C.syncModel({ library_error: 'kaputt' }));
  assert.equal(flat.n, 0); assert.equal(flat.flat.de, 'kaputt'); assert.equal(flat.head.en, 'Library not fully loaded');
  assert.equal(J(C.syncModel({ sync_error: 'bad' })).flat.en, 'bad');
  assert.equal(J(C.syncModel(sync)).n, 1, 'a sync_status dict itself is accepted');
  // a module's whole meta: its loaded files in `items` are not library entries
  assert.equal(C.syncModel({ library_sync: null, items: [{ id: 'a1', name: 'cv.mpt' }] }), null);
  assert.equal(J(C.syncModel({ library_sync: sync, items: [{ id: 'a1' }, { id: 'a2' }] })).n, 1);
});

test('syncNoteHtml: German and English, escaped, folded (no open attribute), own classes', () => {
  const de = loadUi('de').LabUI, en = loadUi('en').LabUI;
  const sync = { items: [{ name: 'a<b', de: 'zu <gross>', en: 'too <big>' }], de: '', en: '' };
  const h1 = de.syncNoteHtml({ library_sync: sync });
  assert.match(h1, /^<details class="lab-sync"><summary>1 Eintrag wird hier nicht verwendet<\/summary>/);
  assert.ok(h1.includes('a&lt;b: zu &lt;gross&gt;') && !h1.includes('<gross>'));
  assert.ok(!/ open/.test(h1));
  const h2 = en.syncNoteHtml(sync, { cls: 'note warn syncnote', scope: 'modules' });
  assert.match(h2, /class="note warn syncnote"><summary>1 entry is not used in the modules<\/summary>/);
  assert.ok(h2.includes('too &lt;big&gt;'));
  assert.equal(en.syncNoteHtml({}), '');
});

test('syncNote: builds the pill, drops it when fine, and redraws on a language switch', () => {
  const { LabUI, added } = loadUi('de');
  assert.equal(LabUI.syncNote({}), null);
  const el = LabUI.syncNote({ library_error: 'kaputt' });
  assert.ok(el && el.id === 'labSync');
  assert.ok(added.some((h) => /Bibliothek nicht vollständig geladen/.test(h)));
  added.length = 0;
  LabUI.setLang('en');
  assert.ok(added.length >= 1, 'redrawn on language change');
  LabUI.setLang('de');
});

test('LabEnv: a failed autosave is retried once, reported once, and recovers', async () => {
  const { LabEnv } = load();
  const calls = [], toasts = [], states = [];
  let fail = true;
  const api = async (p) => {
    calls.push(p);
    if (p === 'api/env/open') return { project: { name: 'p' }, envs: [], active: 'standard', items: [], client: {} };
    return fail ? { error: 'disk full' } : {};
  };
  const E = LabEnv.create({ api, toast: (m, err) => toasts.push([m, !!err]), keep: [], list: () => [], sel: () => -1, reset() {}, add: async () => {}, done: () => 0 });
  E.onState((s) => states.push(s));
  await E.open();
  assert.equal(await E.flush(), false);
  assert.equal(calls.filter((c) => c === 'api/env/client').length, 2, 'one retry');
  assert.deepEqual(states.slice(-1), ['failed']);
  assert.equal(toasts.length, 1);
  assert.equal(toasts[0][1], true);
  assert.match(toasts[0][0], /disk full/);
  assert.equal(await E.flush(), false);
  assert.equal(toasts.length, 1, 'no second message while it keeps failing');
  fail = false;
  assert.equal(await E.retry(), true);
  assert.equal(E.state, 'saved');
});
test('LabUnc.doses: repeated doses typed into a field', () => {
  const box = load(); vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'sdk', 'web', 'labunc.js'), 'utf8'), box, { filename: 'labunc.js' });
  const U = box.LabUnc, d = (s) => J(U.doses(s));
  const part = (s) => d(s).spec.parts[0];
  for (const [s, value, n, a] of [['2x20 ± 0,05', '40', 2, 0.05], ['3 × 10,5 +- 0,02', '31,5', 3, 0.02], ['5+20 ± 0.2', '25', 2, 0.2], ['2*5 + 10 +/- 0.1', '20', 3, 0.1], ['1.25+2.5 ± .01', '3.75', 2, 0.01]]) {
    assert.equal(d(s).value, value, s); assert.equal(d(s).n, n, s);
    assert.equal(part(s).kind, 'doses'); assert.equal(part(s).n, n); assert.equal(part(s).a, a); assert.equal(part(s).dev, 'same');
  }
  assert.deepEqual([d('40 ± 0,06').value, part('40 ± 0,06').kind, part('40 ± 0,06').a], ['40', 'limits', 0.06]);
  assert.deepEqual([d('3x10').value, d('3x10').spec], ['30', null]);                        // the total without an uncertainty
  for (const s of ['', '40', '12,5', '1e-3', '24,1 24,2', '24,1; 24,2', 'x', '2x', '2x-5 ± 1', '5-10 ± 0,1', '0x5 ± 1', '101x1 ± 1', 'NaCl ± 1']) assert.equal(U.doses(s), null, JSON.stringify(s));
});
test('LabUnc: u of repeated doses, the note travels with the first contribution', () => {
  const box = load(); vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'sdk', 'web', 'labunc.js'), 'utf8'), box, { filename: 'labunc.js' });
  const U = box.LabUnc, p = { kind: 'doses', n: 4, a: 0.03, dist: 'rect', dev: 'same' };
  near(U.specU({ parts: [p] }, 40), 4 * 0.03 / Math.sqrt(3)); near(U.specU({ parts: [{ ...p, dev: 'each' }] }, 40), 2 * 0.03 / Math.sqrt(3));
  U.set('k', { parts: [p, { kind: 'u', u: 1, note: 'old' }], note: 'assumed' }, true);
  assert.deepEqual(J(U.get('k').parts.map((x) => x.note || null)), ['assumed', null]);
});
(async () => {
  let bad = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log('ok   ' + name); } catch (e) { bad++; console.log('FAIL ' + name + '\n     ' + String(e.message).split('\n').join('\n     ')); }
  }
  console.log(`${tests.length - bad}/${tests.length} passed`);
  process.exit(bad ? 1 : 0);
})();
