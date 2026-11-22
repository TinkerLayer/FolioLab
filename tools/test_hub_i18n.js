// German texts of the hub's messages (server/i18n.js): known texts are translated, unknown ones (LaTeX log lines, user
// data) pass unchanged, English stays English.
const path = require('path');
const { localize, localizeDeep, langOf } = require(path.join(__dirname, '..', 'server', 'i18n.js'));

let n = 0;
const eq = (got, want, what) => {
  n++;
  if (JSON.stringify(got) !== JSON.stringify(want)) {
    console.error(`FAIL ${what}\n  got:  ${JSON.stringify(got)}\n  want: ${JSON.stringify(want)}`);
    process.exit(1);
  }
};

eq(localize('Nothing to search for', 'de'), 'Nichts zu suchen', 'plain text');
eq(localize('Nothing to search for', 'en'), 'Nothing to search for', 'English stays');
eq(localize('"a.tex" was changed elsewhere', 'de'), '«a.tex» wurde anderswo geändert', 'with a name');
eq(localize('! Undefined control sequence.', 'de'), '! Undefined control sequence.', 'a LaTeX line passes');
eq(localize('Nothing to search for and more', 'de'), 'Nothing to search for and more', 'patterns are anchored');
eq(localize('The compile was stopped after reaching its time limit (biber did not finish).', 'de'),
  'Die Kompilierung wurde nach Erreichen der Zeitgrenze abgebrochen (biber wurde nicht fertig).', 'function replacement');
eq(localize('No PDF was produced.', 'de'), 'Es wurde kein PDF erzeugt.', 'compile text');
eq(localize('x: file y.png not found in the source.', 'de'), 'x: Datei y.png in der Quelle nicht gefunden.', 'import warning');
eq(localizeDeep({ errors: [{ message: 'No PDF was produced.', hint: 'Install bibtex or run setup.ps1 again.' }], name: 'Not found', skipped: [{ name: 'Not found', reason: 'encrypted' }] }, 'de'),
  { errors: [{ message: 'Es wurde kein PDF erzeugt.', hint: 'Installiere bibtex oder führe setup.ps1 erneut aus.' }], name: 'Not found', skipped: [{ name: 'Not found', reason: 'verschlüsselt' }] }, 'deep keys only');
eq(langOf({ headers: { 'x-folio-lang': 'de' } }), 'de', 'header de');
eq(langOf({ headers: { 'x-folio-lang': 'fr' } }), 'en', 'other is English');
eq(langOf({ headers: {} }), 'en', 'no header is English');
console.log(`hub i18n: ${n} checks passed`);
