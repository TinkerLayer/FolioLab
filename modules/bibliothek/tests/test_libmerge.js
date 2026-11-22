// The library form keeps what it does not show. Run with: node modules/bibliothek/tests/test_libmerge.js
const assert = require("assert");
const path = require("path");
const M = require(path.join(__dirname, "..", "bibliothek", "static", "libmerge.js"));

const fmt = (v) => String(+Number(v).toPrecision(6));
const crc = { type: "book", title: "CRC Handbook" };
const stored = {
  dfH: [{ v: -411.1, u: "kJ/mol", phase: "cr", source: crc }, { v: -407.3, u: "kJ/mol", phase: "aq", source: crc, date: "2020" }],
  bp: [{ v: 1413, u: "°C", est: true, method: "Joback", src: "own" }],
  rho: [{ v: 0.123456789, u: "g/cm^3" }],
  Hspecial: [{ v: 5, u: "kJ", phase: "g" }],              // a key the form does not know
};
const base = {
  fmt, editable: ["dfH", "bp", "rho"],
  primary: { dfH: { v: "-411,1".replace(",", "."), u: "kJ/mol" }, bp: { v: "1413", u: "°C" }, rho: { v: "0.123457", u: "g/cm^3" } },
  extras: [{ k: "dfH", k0: "dfH", i: 1, v: "-407.3", u: "kJ/mol", T: "", txt: "", phase: "aq" }],
};

// 1. unchanged form: identical rows, including the 9-digit number the form only shows with 6
let out = M.mergeValues(stored, base);
assert.deepStrictEqual(out, stored);

// 2. the second dfH row keeps its phase, its own source and the estimate flag of bp stays
assert.strictEqual(out.dfH[1].phase, "aq");
assert.strictEqual(out.dfH[1].source.title, "CRC Handbook");
assert.strictEqual(out.bp[0].est, true);
assert.strictEqual(out.bp[0].method, "Joback");

// 3. the user types a new boiling point: it is no longer the designer's estimate
out = M.mergeValues(stored, { ...base, primary: { ...base.primary, bp: { v: "1420", u: "°C" } } });
assert.strictEqual(out.bp[0].v, "1420");
assert.ok(!("est" in out.bp[0]) && !("method" in out.bp[0]) && !("src" in out.bp[0]));

// 4. editing only the note of an extra row keeps value, phase and source
out = M.mergeValues(stored, { ...base, extras: [{ ...base.extras[0], txt: "Probe 2" }] });
assert.strictEqual(out.dfH[1].txt, "Probe 2");
assert.strictEqual(out.dfH[1].v, -407.3);
assert.strictEqual(out.dfH[1].phase, "aq");
assert.strictEqual(out.dfH[1].source.title, "CRC Handbook");

// 5. changing the quantity of an extra row makes it a new row (no stored base)
out = M.mergeValues(stored, { ...base, extras: [{ ...base.extras[0], k: "S0", v: "10", u: "J/(mol*K)", phase: "" }] });
assert.deepStrictEqual(out.S0, [{ v: "10", u: "J/(mol*K)" }]);
assert.strictEqual(out.dfH.length, 1);                      // the old second dfH row was moved away

// 6. removing the extra row removes it; clearing a main value removes the quantity
out = M.mergeValues(stored, { ...base, extras: [] });
assert.strictEqual(out.dfH.length, 1);
const p2 = { ...base.primary }; delete p2.rho;
assert.ok(!("rho" in M.mergeValues(stored, { ...base, primary: p2 })));

// 7. a key the form does not edit is copied unchanged
assert.deepStrictEqual(M.mergeValues(stored, base).Hspecial, stored.Hspecial);

// 8. clearing the phase of an extra row clears it; a new row only holds what was typed
out = M.mergeValues(stored, { ...base, extras: [{ ...base.extras[0], phase: "" }] });
assert.ok(!("phase" in out.dfH[1]));
out = M.mergeValues({}, { fmt, editable: ["bp"], primary: { bp: { v: "100", u: "°C" } },
  extras: [{ k: "bp", k0: "bp", i: null, v: "101", u: "°C", T: "25", txt: "", phase: "" }] });
assert.deepStrictEqual(out, { bp: [{ v: "100", u: "°C" }, { v: "101", u: "°C", T: "25" }] });

// 9. a type without a measurement table keeps the stored extra rows
const dev = { res: [{ v: 0.1, u: "N" }, { v: 0.2, u: "N", txt: "zweite" }] };
out = M.mergeValues(dev, { fmt, editable: ["res"], primary: { res: { v: "0.1", u: "N" } }, extras: [], keepExtras: true });
assert.deepStrictEqual(out, dev);

console.log("libmerge: ok");
