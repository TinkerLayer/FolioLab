'use strict';
// Checks for the helpers of the figure editing window (public/js/editor/cusedit.mjs): style spec with groups, what an
// element looks like with its group, range selection, find and replace across labels. No server, no browser.
// Usage: node tools/test_cus_edit.js
const assert = require('node:assert/strict');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

const tests = [];
const test = (name, fn) => tests.push([name, fn]);

const DESCRIBE = {
  title: 'Spannung über Dehnung',
  axes: [{ xlabel: 'Dehnung in %', ylabel: 'Spannung in MPa' }, {}],
  elements: [
    { key: '0.line:elastisch', kind: 'line', named: true, group: 'lines', text: 'elastisch', raw: 'elastisch' },
    { key: '0.line0', kind: 'line', named: false, group: 'lines', text: 'line (2 points)' },
    { key: '0.text0', kind: 'text', named: false, group: 'annotations', text: '105 MPa', raw: '105 MPa' },
    { key: '0.text1', kind: 'label', named: false, group: 'annotations', text: 'Rm = 140 MPa', raw: '$R_m$ = 140 MPa' },
  ],
};

test('buildSpec keeps groups with their own props only', (U) => {
  const st = U.stateFrom({});
  st.groups.annotations = { color: '#ff0000', size: '8', bold: true, lw: 3 };
  st.groups.lines = { ls: '--', hidden: false };
  st.groups.bogus = { color: '#000000' };
  const s = U.buildSpec(st);
  assert.deepEqual(s.groups, { annotations: { color: '#ff0000', size: 8, bold: true }, lines: { ls: '--' } });
});

test('stateFrom and buildSpec round-trip groups and element overrides', (U) => {
  const spec = { groups: { lines: { lw: 2, hidden: true } }, elements: { '0.line0': { hidden: false, bold: false } } };
  assert.deepEqual(U.buildSpec(U.stateFrom(spec)), spec);
});

test('an element takes its group, its own setting wins', (U) => {
  const st = U.stateFrom({ groups: { lines: { color: '#111111', lw: 2, hidden: true } }, elements: { '0.line0': { hidden: false, color: '#00ff00' } } });
  assert.deepEqual(U.effective(st, DESCRIBE.elements[0]), { color: '#111111', lw: 2, hidden: true });
  assert.deepEqual(U.effective(st, DESCRIBE.elements[1]), { color: '#00ff00', lw: 2, hidden: false });
  assert.deepEqual(U.effective(st, DESCRIBE.elements[2]), {});
});

test('rangeKeys selects from the anchor in list order', (U) => {
  const order = ['a', 'b', 'c', 'd'];
  assert.deepEqual(U.rangeKeys(order, 'b', 'd'), ['b', 'c', 'd']);
  assert.deepEqual(U.rangeKeys(order, 'd', 'a'), ['a', 'b', 'c', 'd']);
  assert.deepEqual(U.rangeKeys(order, 'x', 'c'), ['c']);
});

test('find counts matches across texts, legend names, axis labels and title', (U) => {
  const st = U.stateFrom({ axes: [{ ylabel: 'Stress in MPa' }] });
  const t = U.labelTargets(DESCRIBE, st);
  assert.deepEqual(t.map((x) => x.prop), ['label', 'text', 'text', 'xlabel', 'ylabel', 'title']);
  assert.deepEqual(U.countMatches(t, 'mpa'), { matches: 3, labels: 3 });
  assert.deepEqual(U.countMatches(t, 'mpa', true), { matches: 0, labels: 0 });
  assert.deepEqual(U.countMatches(t, ''), { matches: 0, labels: 0 });
});

test('replace all writes the new texts into the form state', (U) => {
  const st = U.stateFrom({});
  const n = U.replaceAll(st, U.labelTargets(DESCRIBE, st), 'MPa', 'N/mm²');
  assert.equal(n, 3);
  assert.equal(st.elements['0.text0'].text, '105 N/mm²');
  assert.equal(st.elements['0.text1'].text, '$R_m$ = 140 N/mm²');
  assert.equal(st.axes[0].ylabel, 'Spannung in N/mm²');
  assert.equal(st.axes[0].xlabel, undefined);
  const s = U.buildSpec(st);
  assert.equal(s.axes[0].ylabel, 'Spannung in N/mm²');
  // special characters are searched literally, the replacement is taken as it is
  const st2 = U.stateFrom({});
  assert.equal(U.replaceAll(st2, U.labelTargets(DESCRIBE, st2), '$R_m$', '$R_\\mathrm{m}$ ($&)'), 1);
  assert.equal(st2.elements['0.text1'].text, '$R_\\mathrm{m}$ ($&) = 140 MPa');
  // the title and legend names too
  const st3 = U.stateFrom({});
  U.replaceAll(st3, U.labelTargets(DESCRIBE, st3), 'Dehnung', 'Strain');
  assert.equal(st3.title, 'Spannung über Strain');
  U.replaceAll(st3, U.labelTargets(DESCRIBE, st3), 'elastisch', 'elastic');
  assert.equal(st3.elements['0.line:elastisch'].label, 'elastic');
});

test('instant preview helpers: dash patterns and plain texts', (U) => {
  assert.equal(U.dashFor('--', 2), '7.4,3.2');
  assert.equal(U.dashFor('-', 2), 'none');
  assert.equal(U.dashFor(':', 1), '1,1.65');
  assert.ok(U.plainText('105 MPa'));
  assert.ok(!U.plainText('$R_m$'));
  assert.ok(!U.plainText('\\textbf{x}'));
});

test('a typed y range moves with a unit option', (U) => {
  const unit = { id: 'einheit', default: 'MPa', scale: { N: 4, MPa: 1, beide: 1 } };
  const axis = { ymin: '10', ymax: 25 };
  U.rescaleRange(axis, unit, 'MPa', 'N');
  assert.deepEqual(axis, { ymin: 40, ymax: 100 });
  U.rescaleRange(axis, unit, 'N', 'beide');
  assert.deepEqual(axis, { ymin: 10, ymax: 25 });
  const open = { ymin: '', ymax: 5 };
  U.rescaleRange(open, unit, 'MPa', 'N');
  assert.deepEqual(open, { ymin: '', ymax: 20 });                 // an open end stays open
  const plain = { ymin: 1, ymax: 2 };
  U.rescaleRange(plain, { id: 'x' }, 't', 'weg');                 // an option without a scale changes nothing
  U.rescaleRange(undefined, unit, 'MPa', 'N');
  assert.deepEqual(plain, { ymin: 1, ymax: 2 });
});

test('a legend dropped under the plot goes below the x axis', (U) => {
  const plot = [0.1, 0.05, 0.9, 0.7];
  const legend = [0.5, 0.1, 0.85, 0.4];
  assert.equal(U.legendGoesBelow(plot, legend, 0.1), false);
  assert.equal(U.legendGoesBelow(plot, legend, 0.46), true);
  assert.equal(U.legendGoesBelow(plot, [0.2, 0.8, 0.8, 1], -0.05), true);   // moved a little while it is already there
  assert.equal(U.legendGoesBelow(plot, [0.2, 0.8, 0.8, 1], -0.5), false);   // pulled back into the plot
});

test('a remembered choice fills only an unset option it can take', (U) => {
  const o = { id: 'legende', default: 'auto', remember: true, choices: [['auto', 'a'], ['N', 'N'], ['MPa', 'MPa']] };
  const other = { id: 'x', default: 't', choices: [['t', 't'], ['s', 's']] };
  const fill = (chosen, value) => [U.applyRemembered([o, other], chosen, () => value), chosen];
  assert.deepEqual(fill({}, 'MPa'), [true, { legende: 'MPa' }]);
  assert.deepEqual(fill({ legende: 'N' }, 'MPa'), [false, { legende: 'N' }]);
  assert.deepEqual(fill({}, 'auto'), [false, {}]);
  assert.deepEqual(fill({}, 'furlong'), [false, {}]);
  assert.deepEqual(fill({}, undefined), [false, {}]);
  assert.deepEqual(fill({}, null), [false, {}]);
});

test('points leave a fit and come back, and enough always stay', (U) => {
  const o = { id: 'ohne', kind: 'points', min: 3, default: '', choices: ['1', '2', '3', '4', '5'].map((v) => [v, v]) };
  const chosen = {};
  assert.deepEqual(U.pointsOut(o, chosen), []);
  assert.equal(U.flipPoint(o, chosen, '4'), true);
  assert.equal(U.flipPoint(o, chosen, '1'), true);
  assert.equal(chosen.ohne, '1,4');                       // in the order of the points
  assert.equal(U.flipPoint(o, chosen, '2'), false);       // only 2 of 5 would remain
  assert.equal(chosen.ohne, '1,4');
  U.flipPoint(o, chosen, '1');
  U.flipPoint(o, chosen, '4');
  assert.equal('ohne' in chosen, false);                  // back at the default: nothing stored
});

test('points the module left out can be put back', (U) => {
  const o = { id: 'ohne', kind: 'points', min: 2, default: '2', choices: ['1', '2', '3', '4'].map((v) => [v, v]) };
  const chosen = {};
  assert.deepEqual(U.pointsOut(o, chosen), ['2']);
  U.flipPoint(o, chosen, '2');
  assert.equal(chosen.ohne, '');                          // an empty list differs from the module's default
  assert.deepEqual(U.pointsOut(o, chosen), []);
  assert.deepEqual(U.buildSpec({ ...U.stateFrom({}), options: chosen }).options, { ohne: '' });
  U.setPoints(o, chosen, ['2']);
  assert.equal('ohne' in chosen, false);

  const series = { ...o, of: 'a' }, kept = {};
  U.flipPoint(series, kept, '3');
  assert.equal(kept['ohne:of'], 'a');                     // the numbers belong to this series
  assert.deepEqual(U.pointsOut({ ...o, of: 'b' }, kept), ['2']);
  U.setPoints(series, kept, ['2']);
  assert.equal('ohne:of' in kept, false);
});

test('a part is off when switched off or when all its elements are hidden', (U) => {
  const item = { parts: [{ id: 'env', label: 'Hüllkurve', cites: ['fit'] }, { id: 'ref', label: 'Referenz' }] };
  const desc = { elements: [
    { key: 'a', kind: 'line', group: 'lines', part: 'env' },
    { key: 'b', kind: 'text', group: 'annotations', part: 'env' },
    { key: 'c', kind: 'line', group: 'lines', part: 'ref' },
  ] };
  const st = U.stateFrom({});
  assert.deepEqual(U.partRows(item, st, desc).map((r) => r.shown), [true, true]);
  st.elements.a = { hidden: true };
  assert.equal(U.partRows(item, st, desc)[0].shown, true);        // one of two still visible
  st.elements.b = { hidden: true };
  assert.equal(U.partRows(item, st, desc)[0].shown, false);
  U.setPart(st, desc, 'env', true);                               // on again: its elements come back
  assert.deepEqual(st.elements, {});
  assert.equal(U.partRows(item, st, desc)[0].shown, true);
  U.setPart(st, desc, 'ref', false);
  assert.deepEqual(U.buildSpec(st).parts, { ref: { hidden: true } });
  assert.equal(U.partRows(item, U.stateFrom(U.buildSpec(st)), desc)[1].shown, false);

  // parts the module leaves off: a choice is stored only where it differs from the default
  const parts = [
    { id: 'peaks', label: 'Peaks', group: 'P' }, { id: 'peaks.nr', label: 'Numbers', group: 'P', parent: 'peaks' },
    { id: 'drops', label: 'Drops', group: 'P', off: true }, { id: 'stat', label: 'Mean', group: 'K', off: true },
  ];
  const ch = {};
  assert.deepEqual(parts.map((p) => U.partOn(p, ch)), [true, true, false, false]);
  U.choosePart(ch, parts[2], true);
  U.choosePart(ch, parts[0], false);
  assert.deepEqual(ch, { drops: { hidden: false }, peaks: { hidden: true } });
  const g = U.contentGroups(parts, ch);
  assert.deepEqual(g.map((x) => x.name), ['P', 'K']);
  assert.deepEqual(g[0].rows.map((r) => r.id), ['peaks', 'drops']);          // the numbers wait for their parent
  U.choosePart(ch, parts[0], true);
  assert.deepEqual(U.contentGroups(parts, ch)[0].rows.map((r) => [r.id, r.child]), [['peaks', false], ['peaks.nr', true], ['drops', false]]);
  assert.deepEqual(ch, { drops: { hidden: false } });
  U.choosePart(ch, parts[2], false);
  assert.deepEqual(ch, {});
  const preset = { id: 'x', on: ['peaks', 'stat'] };
  assert.equal(U.presetActive(ch, parts, preset), false);
  U.applyPreset(ch, parts, preset);
  assert.equal(U.presetActive(ch, parts, preset), true);
  assert.deepEqual(ch, { 'peaks.nr': { hidden: true }, stat: { hidden: false } });

  // options, a second figure and a dragged legend survive the way through the spec
  const full = U.stateFrom({
    parts: { stat: { hidden: false } }, options: { x: 'strain' }, spread: false, legend: { at: { 0: [0.5, 0.9] }, ncol: 2 },
    combine: { figure: 'b', layout: 'stack', ratio: 1.4, letters: false, parts: { m: { hidden: true } }, options: { v: 'k' } },
  });
  assert.deepEqual(U.buildSpec(full), {
    parts: { stat: { hidden: false } }, options: { x: 'strain' }, spread: false, legend: { at: { 0: [0.5, 0.9] }, ncol: 2 },
    combine: { figure: 'b', layout: 'stack', ratio: 1.4, letters: false, parts: { m: { hidden: true } }, options: { v: 'k' } },
  });
  assert.equal(U.buildSpec(U.stateFrom({ combine: { figure: 'b' } })).combine.layout, 'side');
  assert.equal(U.buildSpec({ ...U.stateFrom({}), combine: null }).combine, undefined);
  assert.deepEqual(U.legendAt([0.1, 0.1, 0.9, 0.7], 0.5, 0.4), [0.5, 0.5]);
});

(async () => {
  const U = await import(pathToFileURL(path.join(__dirname, '..', 'public', 'js', 'editor', 'cusedit.mjs')).href);
  let failed = 0;
  for (const [name, fn] of tests) {
    try {
      await fn(U);
      console.log(`ok   ${name}`);
    } catch (e) {
      failed++;
      console.log(`FAIL ${name}\n     ${e.message}`);
    }
  }
  console.log(`${tests.length - failed}/${tests.length} passed`);
  process.exit(failed ? 1 : 0);
})();
