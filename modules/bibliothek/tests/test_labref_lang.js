// The shared citation form follows the interface language. Run with: node modules/bibliothek/tests/test_labref_lang.js
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const src = fs.readFileSync(path.join(__dirname, "..", "..", "..", "sdk", "web", "labref.js"), "utf8");

function load(lang) {
  const window = { LabUI: { lang: () => lang } };
  const document = { getElementById: () => ({}), createElement: () => ({}), head: { appendChild() {} } };
  vm.runInNewContext(src, { window, document, LabUI: window.LabUI, Event: function () {} });
  return window.LabRef;
}

const de = load("de"), en = load("en");
assert.ok(de.form({}).includes("Zeitschriftenartikel"));
assert.ok(en.form({}).includes("Journal article"));
assert.ok(!en.form({}).includes("Zeitschriftenartikel"));
assert.ok(en.form({ type: "book" }).includes("Publisher"));
assert.strictEqual(en.errors({}).join("|"), "Title, DOI or URL missing");
assert.strictEqual(de.errors({}).join("|"), "Titel, DOI oder URL fehlt");
const many = { authors: "Smith, A.; Jones, B.; Lee, C.", year: "2020" };
assert.strictEqual(en.short(many), "Smith et al. 2020");
assert.strictEqual(de.short(many), "Smith u. a. 2020");
assert.ok(en.text({ title: "T", url: "https://example.org", accessed: "2026-01-01" }).includes("accessed 2026-01-01"));
console.log("labref language: ok");
