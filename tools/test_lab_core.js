'use strict';
// Pure-logic checks for sdk/web/labcore.js (number parse/format, CSV, tick algorithm, escaping, debounce).
// No browser, no server. Usage: node tools/test_lab_core.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function load(lang) {
  const sandbox = { console, setTimeout, clearTimeout };
  sandbox.window = sandbox;
  sandbox.LabUI = { lang: () => lang || 'de' };
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'sdk', 'web', 'labcore.js'), 'utf8'), sandbox, { filename: 'labcore.js' });
  return sandbox.LabCore;
}
const eq = (a, b, m) => assert.deepEqual(JSON.parse(JSON.stringify(a)), b, m);   // arrays from the vm context have another prototype
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('esc escapes the five characters', () => {
  const C = load();
  assert.equal(C.esc(`<a href="x" b='y'>&</a>`), '&lt;a href=&quot;x&quot; b=&#39;y&#39;&gt;&amp;&lt;/a&gt;');
  assert.equal(C.esc(null), '');
  assert.equal(C.esc(0), '0');
});

test('num.parse accepts comma, point, minus sign, spaces, exponents', () => {
  const { num } = load();
  const ok = [['1,5', 1.5], ['1.5', 1.5], ['  -2,25 ', -2.25], ['−3,5', -3.5], ['1 234,5', 1234.5], ['1 234,5', 1234.5],
    ['1.234,5', 1234.5], ['1,234.5', 1234.5], ['1\'234.5', 1234.5], ['1.234.567', 1234567], ['1,234,567', 1234567], ['1e-3', 0.001],
    ['1,5E3', 1500], ['+4', 4], ['.5', 0.5], ['5.', 5], ['0', 0], [7, 7], ['1.234', 1.234]];
  for (const [s, v] of ok) assert.equal(num.parse(s), v, `parse(${JSON.stringify(s)})`);
});

test('num.parse never returns NaN and refuses trailing junk', () => {
  const { num } = load();
  for (const s of ['', ' ', '-', '–', 'abc', '12abc', '1,2,3', '1.2.3', '1,5.5', '1.234,5,6', '--1', '1e', 'e5', NaN, Infinity, null, undefined, '∞', '1,2 3,4'])
    assert.equal(num.parse(s), null, `parse(${String(s)})`);
});

test('num.fmt: decimal comma in German, point in English', () => {
  const de = load('de').num, en = load('en').num;
  assert.equal(de.fmt(1.5), '1,5');
  assert.equal(en.fmt(1.5), '1.5');
  assert.equal(de.fmt(1.5, { lang: 'en' }), '1.5');
  assert.equal(de.fmt(0.123456789, { sig: 4 }), '0,1235');
  assert.equal(en.fmt(12.3456, { dec: 2 }), '12.35');
  assert.equal(de.fmt(12.3456, { dec: 2 }), '12,35');
  assert.equal(de.fmt(2, { dec: 3 }), '2,000');
  assert.equal(de.fmt(2), '2');
  assert.equal(de.fmt(123456.7), '123457');
});

test('num.fmt: null, NaN, infinity, minus sign, negative zero', () => {
  const { num } = load('de');
  assert.equal(num.fmt(null), '–');
  assert.equal(num.fmt(undefined), '–');
  assert.equal(num.fmt(NaN), '–');
  assert.equal(num.fmt(NaN, { nan: '' }), '');
  assert.equal(num.fmt(Infinity), '∞');
  assert.equal(num.fmt(-Infinity), '-∞');
  assert.equal(num.fmt(-1.5, { minus: true }), '−1,5');
  assert.equal(num.fmt(-0.0004, { dec: 2 }), '0,00');
  assert.equal(num.fmt(0), '0');
  assert.equal(num.fmt(-0), '0');
});

test('num.fmt: exponent styles', () => {
  const de = load('de').num;
  assert.equal(de.fmt(1.5e-5), '1,5·10⁻⁵');
  assert.equal(de.fmt(1.5e-5, { expStyle: 'e' }), '1,5e-5');
  assert.equal(de.fmt(2.5e7, { expStyle: 'caret' }), '2,5·10^7');
  assert.equal(de.fmt(2.5e7, { expStyle: 'sup' }), '2,5·10<sup>7</sup>');
  assert.equal(de.fmt(1234, { exp: 'always', sig: 3, expStyle: 'e' }), '1,23e3');
  assert.equal(de.fmt(1e-4), '0,0001');
  assert.equal(de.fmt(99999.5), '99999,5');
});

test('num.fmt and num.parse round-trip', () => {
  const { num } = load('de');
  for (const v of [0, 1, -1, 0.5, 3.14159, 1234.5678, -0.001234, 1e-7, 2.5e8])
    assert.ok(Math.abs(num.parse(num.fmt(v, { sig: 12, expStyle: 'e' })) - v) <= Math.abs(v) * 1e-11, String(v));
});

test('num.csv uses full precision and the requested decimal sign', () => {
  const { num } = load();
  assert.equal(num.csv(1.5), '1,5');
  assert.equal(num.csv(1.5, '.'), '1.5');
  assert.equal(num.csv(1 / 3), '0,3333333');
  assert.equal(num.csv(null), '');
  assert.equal(num.csv(NaN), '');
  assert.equal(num.csv(1e21 / 3, '.'), '333333300000000000000');
});

test('csv quotes separators, quotes and line breaks; numbers follow dec', () => {
  const { csv } = load();
  assert.equal(csv([['a', 'b;c', 'd"e'], [1.5, null, 'x\ny']]), 'a;"b;c";"d""e"\r\n1,5;;"x\ny"\r\n');
  assert.equal(csv([['a', 'b,c'], [1.5, 2]], { sep: ',', dec: '.' }), 'a,"b,c"\r\n1.5,2\r\n');
  assert.equal(csv([]), '');
  assert.equal(csv([['=1+1', '@x', '-5']], { safe: true }), "'=1+1;'@x;-5\r\n");
});

test('csvParse reads what csv writes, detects the separator, handles quotes', () => {
  const { csv, csvParse } = load();
  const rows = [['name', 'wert'], ['a;b', '1,5'], ['mit "Anfuehrung"', 'x\ny'], ['', '']];
  eq(csvParse(csv(rows)), rows.map((r) => r.slice()));
  eq(csvParse('a,b\n1,2\n'), [['a', 'b'], ['1', '2']]);
  eq(csvParse('a\tb\r\n1\t2'), [['a', 'b'], ['1', '2']]);
  eq(csvParse('﻿x;y\n1;2'), [['x', 'y'], ['1', '2']]);
  eq(csvParse(''), []);
});

test('num.nice gives 1-2-5 ticks inside the range', () => {
  const { num } = load();
  eq(num.nice(0, 10, 5), [0, 2, 4, 6, 8, 10]);
  eq(num.nice(0, 1, 5), [0, 0.2, 0.4, 0.6, 0.8, 1]);
  eq(num.nice(-5, 5, 5), [-4, -2, 0, 2, 4]);
  eq(num.nice(400, 4000, 6), [500, 1000, 1500, 2000, 2500, 3000, 3500, 4000]);
  eq(num.nice(10, 0, 5), [0, 2, 4, 6, 8, 10]);
  eq(num.nice(3, 3, 5), [3]);
  eq(num.nice(NaN, 3, 5), []);
});

test('num.nice: every tick is inside the range, evenly spaced, count close to n', () => {
  const { num } = load();
  const spans = [[0, 1], [0, 0.0123], [-3.7, 12.9], [1e5, 1.3e5], [-1e-6, 3e-6], [400, 4000], [0, 100], [-0.5, 0.5], [12345, 12399]];
  for (const [a, b] of spans) for (const n of [3, 5, 6, 8]) {
    const t = num.nice(a, b, n);
    assert.ok(t.length >= 2 && t.length <= n * 2 + 2, `${a}..${b} n=${n}: ${t.length}`);
    for (const v of t) assert.ok(v >= a - 1e-9 * (b - a) && v <= b + 1e-9 * (b - a), `tick ${v} in ${a}..${b}`);
    const st = t[1] - t[0];
    for (let i = 2; i < t.length; i++) assert.ok(Math.abs(t[i] - t[i - 1] - st) <= 1e-9 * Math.abs(st), 'even spacing');
    const mag = 10 ** Math.floor(Math.log10(st) + 1e-9), f = Math.round((st / mag) * 1e6) / 1e6;
    assert.ok([1, 2, 5, 10].includes(f), `step ${st} is 1-2-5`);
  }
});

test('num.nice has no floating-point noise in its values', () => {
  const { num } = load();
  for (const v of num.nice(0, 1, 10)) assert.equal(String(v), String(+v.toPrecision(10)));
  eq(num.nice(0, 0.3, 3), [0, 0.1, 0.2, 0.3]);
});

test('num.niceStep and stepDecimals', () => {
  const { num } = load();
  assert.equal(num.niceStep(10, 5), 2);
  assert.equal(num.niceStep(0, 5), 0);
  assert.equal(num.niceStep(1, 10), 0.1);
  assert.equal(num.stepDecimals(0.2), 1);
  assert.equal(num.stepDecimals(5), 0);
  assert.equal(num.stepDecimals(0.01), 2);
  assert.equal(num.stepDecimals(1000), 0);
});

test('debounce coalesces calls and supports flush and cancel', async () => {
  const { debounce } = load();
  const seen = [];
  const d = debounce((x) => seen.push(x), 10);
  d(1); d(2); d(3);
  await new Promise((r) => setTimeout(r, 40));
  eq(seen, [3]);
  d(4); d.flush();
  eq(seen, [3, 4]);
  d(5); d.cancel();
  await new Promise((r) => setTimeout(r, 30));
  eq(seen, [3, 4]);
  assert.equal(d.flush(), undefined);
});

test('store tolerates broken or missing localStorage', () => {
  const { store } = load();
  const s = store('folio.x.');
  assert.equal(s.get('a', 5), 5);
  assert.equal(s.set('a', 1), false);
});

test('clamp, stem, lang and L', () => {
  const C = load('en');
  assert.equal(C.clamp(5, 0, 3), 3);
  assert.equal(C.stem('a.b.csv'), 'a.b');
  assert.equal(C.lang(), 'en');
  assert.equal(C.L('Hallo', 'Hello'), 'Hello');
  assert.equal(load('de').L('Hallo', 'Hello'), 'Hallo');
});

test('api: a restarted module server gets its files reloaded once and the request repeated', async () => {
  const calls = [];
  let reloaded = false;
  const sandboxFetch = async (url, opt) => {
    calls.push(url);
    if (url === 'api/env/open') { reloaded = true; return { ok: true, status: 200, json: async () => ({ items: [] }) }; }
    if (!reloaded) return { ok: false, status: 404, json: async () => ({ error: 'Spektrum nicht geladen' }) };
    return { ok: true, status: 200, json: async () => ({ x: [1] }) };
  };
  const sb = { console, setTimeout, clearTimeout, fetch: sandboxFetch };
  sb.window = sb;
  sb.LabUI = { lang: () => 'de' };
  vm.createContext(sb);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'sdk', 'web', 'labcore.js'), 'utf8'), sb, { filename: 'labcore.js' });
  const j = await sb.LabCore.api('api/spectrum', { id: 'a' });
  eq(calls, ['api/spectrum', 'api/env/open', 'api/spectrum']);
  eq(j.x, [1]);
  // no loop: a module that still cannot find the file reports the error after one reload
  calls.length = 0; reloaded = false;
  const sb2 = { console, setTimeout, clearTimeout, fetch: async (u) => { calls.push(u); return u === 'api/env/open' ? { ok: true, status: 200, json: async () => ({}) } : { ok: false, status: 404, json: async () => ({ error: 'Lauf nicht geladen' }) }; } };
  sb2.window = sb2; sb2.LabUI = { lang: () => 'de' };
  vm.createContext(sb2);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'sdk', 'web', 'labcore.js'), 'utf8'), sb2, { filename: 'labcore.js' });
  const k = await sb2.LabCore.api('api/spectrum', { id: 'a' });
  eq(calls, ['api/spectrum', 'api/env/open', 'api/spectrum']);
  assert.equal(k.error, 'Lauf nicht geladen');
});

(async () => {
  let bad = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log('ok   ' + name); } catch (e) { bad++; console.log('FAIL ' + name + '\n     ' + String(e.message).split('\n').join('\n     ')); }
  }
  console.log(`${tests.length - bad}/${tests.length} passed`);
  process.exit(bad ? 1 : 0);
})();
