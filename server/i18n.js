// German texts for the messages the hub sends to its pages (errors, hints, import notes). The server code writes
// English; a page that runs in German sends "X-Folio-Lang: de" and gets the German text here. A text no rule knows
// (a LaTeX log line, a message of a module) passes unchanged. One table, anchored patterns, so a user's own text
// is never rewritten.
//
//   localize(text, lang)         one text
//   localizeDeep(value, lang)    the strings under the keys error, message, hint, warnings, reason, detail of a JSON value

const R = (re, de) => [re, de];

const RULES = [
  // paths, requests
  R(/^Missing path$/, 'Pfad fehlt'),
  R(/^Invalid path$/, 'Ungültiger Pfad'),
  R(/^Invalid character in "(.*)"$/, 'Ungültiges Zeichen in «$1»'),
  R(/^Path escapes project$/, 'Der Pfad verlässt das Projekt'),
  R(/^Not found$/, 'Nicht gefunden'),
  R(/^Unknown API route$/, 'Unbekannte API-Route'),
  R(/^Method not allowed$/, 'Methode nicht erlaubt'),
  R(/^The file is busy; try again$/, 'Die Datei ist belegt; versuche es erneut'),
  R(/^Upload too large$/, 'Upload zu gross'),
  R(/^Request cancelled$/, 'Anfrage abgebrochen'),
  R(/^Invalid JSON$/, 'Ungültiges JSON'),
  R(/^Malformed URL$/, 'Ungültige URL'),
  R(/^Cross-site request refused$/, 'Seitenübergreifende Anfrage abgelehnt'),
  R(/^Forbidden origin$/, 'Herkunft nicht erlaubt'),
  R(/^Forbidden host$/, 'Host nicht erlaubt'),
  R(/^Missing X-Folio header$/, 'X-Folio-Header fehlt'),
  R(/^Server error$/, 'Serverfehler'),
  R(/^Compile the document first$/, 'Kompiliere zuerst das Dokument'),
  // projects
  R(/^Project not found$/, 'Projekt nicht gefunden'),
  R(/^Project data \(meta\.json\) is missing$/, 'Die Projektdaten (meta.json) fehlen'),
  R(/^Project data \(meta\.json\) is damaged$/, 'Die Projektdaten (meta.json) sind beschädigt'),
  R(/^This project is not damaged$/, 'Dieses Projekt ist nicht beschädigt'),
  R(/^No file of the ZIP could be imported \((.*)\)$/, 'Keine Datei des ZIP konnte importiert werden ($1)'),
  R(/^ZIP file is empty$/, 'Die ZIP-Datei ist leer'),
  R(/^Main file does not exist$/, 'Die Hauptdatei existiert nicht'),
  R(/^Unknown engine$/, 'Unbekannte Engine'),
  R(/^Invalid trash entry$/, 'Ungültiger Papierkorb-Eintrag'),
  R(/^This project is no longer in the trash$/, 'Dieses Projekt ist nicht mehr im Papierkorb'),
  R(/^A project with this ID exists again; nothing was overwritten$/, 'Ein Projekt mit dieser ID existiert wieder; nichts wurde überschrieben'),
  R(/^Invalid snapshot$/, 'Ungültiger Stand'),
  R(/^Snapshot not found$/, 'Stand nicht gefunden'),
  R(/^"(.*)" is a folder$/, '«$1» ist ein Ordner'),
  R(/^"(.*)" was changed elsewhere$/, '«$1» wurde anderswo geändert'),
  R(/^"(.*)" was deleted or moved elsewhere$/, '«$1» wurde anderswo gelöscht oder verschoben'),
  R(/^File not found$/, 'Datei nicht gefunden'),
  R(/^"(.*)" already exists$/, '«$1» existiert bereits'),
  R(/^This item is no longer in the trash$/, 'Dieses Element ist nicht mehr im Papierkorb'),
  // search, replace
  R(/^Nothing to search for$/, 'Nichts zu suchen'),
  R(/^The search text is too long$/, 'Der Suchtext ist zu lang'),
  R(/^Invalid regular expression: (.*)$/, 'Ungültiger regulärer Ausdruck: $1'),
  R(/^The expression also matches empty text$/, 'Der Ausdruck passt auch auf leeren Text'),
  // zip
  R(/^Not a valid ZIP file$/, 'Keine gültige ZIP-Datei'),
  R(/^ZIP file has too many entries \((\d+); the limit is (\d+)\)$/, 'Die ZIP-Datei hat zu viele Einträge ($1; Grenze $2)'),
  R(/^Corrupt ZIP central directory$/, 'Beschädigtes zentrales ZIP-Verzeichnis'),
  R(/^Corrupt ZIP file$/, 'Beschädigte ZIP-Datei'),
  R(/^"(.*)" is too large to import \((.*) MB; the limit is (.*) MB\)$/, '«$1» ist zu gross zum Importieren ($2 MB; Grenze $3 MB)'),
  R(/^"(.*)" expands to more than its stated size; the ZIP file looks damaged or hostile$/, '«$1» wird grösser als angegeben; die ZIP-Datei wirkt beschädigt oder bösartig'),
  R(/^The ZIP file expands to more than (.*) MB; it was not imported$/, 'Die ZIP-Datei wird grösser als $1 MB; sie wurde nicht importiert'),
  R(/^encrypted$/, 'verschlüsselt'),
  R(/^ZIP64 is not supported$/, 'ZIP64 wird nicht unterstützt'),
  R(/^unsupported compression \(method (\d+)\)$/, 'nicht unterstützte Kompression (Methode $1)'),
  R(/^damaged data$/, 'beschädigte Daten'),
  R(/^checksum mismatch \(file damaged\)$/, 'Prüfsumme stimmt nicht (Datei beschädigt)'),
  R(/^unsafe or invalid path$/, 'unsicherer oder ungültiger Pfad'),
  R(/^same name as another file apart from capitalisation$/, 'gleicher Name wie eine andere Datei, ausser in der Gross-/Kleinschreibung'),
  R(/^changed$/, 'geändert'),  // compile
  R(/^A compile is already running for this project$/, 'Für dieses Projekt läuft bereits eine Kompilierung'),
  R(/^A compile is running for this project; stop it first$/, 'Für dieses Projekt läuft eine Kompilierung; stoppe sie zuerst'),
  R(/^(\w+) was not found in the TeX installation, so the bibliography could not be built \(citations show as \[\?\]\)\.$/, '$1 wurde in der TeX-Installation nicht gefunden, daher konnte das Literaturverzeichnis nicht erstellt werden (Zitate erscheinen als [?]).'),
  R(/^Install biber \(MiKTeX Console > Packages\) or run setup\.ps1 again; or switch the document to backend=bibtex\.$/, 'Installiere biber (MiKTeX Console > Packages) oder führe setup.ps1 erneut aus; oder stelle das Dokument auf backend=bibtex um.'),
  R(/^Install bibtex or run setup\.ps1 again\.$/, 'Installiere bibtex oder führe setup.ps1 erneut aus.'),
  R(/^(\w+) failed \(exit code (.*)\); the bibliography was not built\.$/, '$1 ist fehlgeschlagen (Exit-Code $2); das Literaturverzeichnis wurde nicht erstellt.'),
  R(/^A frequent cause: the biber program and the biblatex package are different versions\. Update all MiKTeX packages \(MiKTeX Console > Updates\), then compile again\.$/, 'Häufige Ursache: das Programm biber und das Paket biblatex haben verschiedene Versionen. Aktualisiere alle MiKTeX-Pakete (MiKTeX Console > Updates) und kompiliere erneut.'),
  R(/^Check the \.bib file for unbalanced braces or a missing field\.$/, 'Prüfe die .bib-Datei auf ungleiche Klammern oder ein fehlendes Feld.'),
  R(/^The compile was stopped after reaching its time limit(?: \((.*) did not finish\))?\.$/, (m, t) => `Die Kompilierung wurde nach Erreichen der Zeitgrenze abgebrochen${t ? ` (${t} wurde nicht fertig)` : ''}.`),
  R(/^MiKTeX may be waiting to download a missing package\. If this computer is offline, install the package beforehand or remove the \\usepackage line, then compile again\.$/, 'MiKTeX wartet vielleicht auf den Download eines fehlenden Pakets. Ist dieser Computer offline, installiere das Paket vorher oder entferne die \\usepackage-Zeile und kompiliere erneut.'),
  R(/^Check for an endless loop in the document or a very large figure\.$/, 'Prüfe das Dokument auf eine Endlosschleife oder eine sehr grosse Abbildung.'),
  R(/^No PDF was produced\.$/, 'Es wurde kein PDF erzeugt.'),
  R(/^This file exists in the project as (".*"), but LaTeX searched a different folder\. (.*)$/, (m, hits, rest) => `Diese Datei gibt es im Projekt als ${hits}, aber LaTeX hat einen anderen Ordner durchsucht. ${rest.replace(/^Add the folder to \\graphicspath, e\.g\. (.*), or write the full path (.*) in the command\.$/, 'Füge den Ordner zu \\graphicspath hinzu, z. B. $1, oder schreibe den vollen Pfad $2 in den Befehl.')}`),
  R(/^No file with exactly this name exists, but "(.*)" looks similar \(check spaces, underscores and capital letters\)\.$/, 'Es gibt keine Datei mit genau diesem Namen, aber «$1» sieht ähnlich aus (prüfe Leerzeichen, Unterstriche und Grossbuchstaben).'),
  R(/^No file named "(.*)" exists in this project\. Upload it \(drag it onto the file tree\) or check the spelling\.$/, 'Im Projekt gibt es keine Datei namens «$1». Lade sie hoch (auf den Dateibaum ziehen) oder prüfe die Schreibweise.'),
  // portable, combine
  R(/^Prefix: lowercase letters, digits and hyphens, starting with a letter \(max\. 40\)\.$/, 'Präfix: Kleinbuchstaben, Ziffern und Bindestriche, beginnend mit einem Buchstaben (höchstens 40).'),
  R(/^Bad stage id$/, 'Ungültige Zwischenspeicher-ID'),
  R(/^An uploaded ZIP has expired\. Please add it again\.$/, 'Ein hochgeladenes ZIP ist abgelaufen. Bitte füge es erneut hinzu.'),
  R(/^The uploaded ZIP has expired\. Please add it again\.$/, 'Das hochgeladene ZIP ist abgelaufen. Bitte füge es erneut hinzu.'),
  R(/^Invalid part$/, 'Ungültiger Teil'),
  R(/^Choose at least two projects to combine\.$/, 'Wähle mindestens zwei Projekte zum Zusammenführen.'),
  R(/^Too many parts\.$/, 'Zu viele Teile.'),
  // lab results
  R(/^Invalid bundle name$/, 'Ungültiger Paketname'),
  R(/^Bundle "(.*)" not found$/, 'Paket «$1» nicht gefunden'),
  R(/^File "(.*)" in the bundle is not valid base64$/, 'Die Datei «$1» im Paket ist kein gültiges Base64'),
  R(/^Not a (.*) bundle$/, 'Kein $1-Paket'),
  R(/^Invalid file name in bundle: (.*)$/, 'Ungültiger Dateiname im Paket: $1'),
  R(/^Invalid source file name: (.*)$/, 'Ungültiger Name der Quelldatei: $1'),
  R(/^A result named "(.*)" already exists$/, 'Ein Ergebnis namens «$1» existiert bereits'),
  R(/^This result has no stored source and cannot be redrawn$/, 'Dieses Ergebnis hat keine gespeicherte Quelle und kann nicht neu gezeichnet werden'),
  R(/^This result has no stored source and cannot be refreshed$/, 'Dieses Ergebnis hat keine gespeicherte Quelle und kann nicht aktualisiert werden'),
  R(/^(.*) returned no report bundle$/, '$1 hat kein Berichtspaket geliefert'),
  R(/^Style too large$/, 'Stil zu gross'),
  R(/^Not a tabular this variant can change$/, 'Keine Tabelle, die diese Variante ändern kann'),
  R(/^Columns of this table cannot be hidden \(spanning cells or rules in the column layout\)$/, 'Die Spalten dieser Tabelle lassen sich nicht ausblenden (verbundene Zellen oder Linien im Spaltenlayout)'),
  R(/^At least one column must stay$/, 'Mindestens eine Spalte muss bleiben'),
  R(/^“(.*)” is no longer in the original result$/, '«$1» ist nicht mehr im ursprünglichen Ergebnis'),
  R(/^No figure, table or text “(.*)” in (.*)$/, 'Keine Abbildung, Tabelle oder Text «$1» in $2'),
  R(/^This result has no stored source, so its module cannot redraw the figure$/, 'Dieses Ergebnis hat keine gespeicherte Quelle, daher kann sein Modul die Abbildung nicht neu zeichnen'),
  R(/^Choose a figure, table or text of this result$/, 'Wähle eine Abbildung, Tabelle oder einen Text dieses Ergebnisses'),
  R(/^(.*) is not a variant of (.*)$/, '$1 ist keine Variante von $2'),
  R(/^No figure “(.*)”$/, 'Keine Abbildung «$1»'),
  R(/^Invalid revision$/, 'Ungültige Revision'),
  R(/^Revision (.*) of "(.*)" not found$/, 'Revision $1 von «$2» nicht gefunden'),
  R(/^Revision (.*) is already the current one$/, 'Revision $1 ist bereits die aktuelle'),
  R(/^Nothing to restore$/, 'Nichts wiederherzustellen'),
  R(/^This removal can no longer be undone$/, 'Dieses Entfernen lässt sich nicht mehr rückgängig machen'),
  R(/^A result “(.*)” exists again; it was not overwritten$/, 'Ein Ergebnis «$1» existiert wieder; es wurde nicht überschrieben'),
  R(/^Methods steps no longer in the result: (.*)$/, 'Methodenschritte nicht mehr im Ergebnis: $1'),
  R(/^Methods: the module changed (a sentence|\d+ sentences) you edited \((.*)\); your wording is kept$/, (m, n, ids) => `Methoden: das Modul hat ${n === 'a sentence' ? 'einen Satz' : n.replace(' sentences', ' Sätze')} geändert, den du bearbeitet hast (${ids}); deine Formulierung bleibt erhalten`),
  // import manager
  R(/^Choose what to delete$/, 'Wähle, was gelöscht werden soll'),
  R(/^Result "(.*)" not found$/, 'Ergebnis «$1» nicht gefunden'),
  R(/^No piece "(.*)" in (.*)$/, 'Kein Teil «$1» in $2'),
  R(/^No value "(.*)" in (.*)$/, 'Kein Wert «$1» in $2'),
  R(/^No reference "(.*)" in (.*)$/, 'Keine Literaturangabe «$1» in $2'),
  R(/^This deletion can no longer be undone$/, 'Dieses Löschen lässt sich nicht mehr rückgängig machen'),
  R(/^Invalid name$/, 'Ungültiger Name'),
  R(/^This copy no longer exists$/, 'Diese Kopie existiert nicht mehr'),
  // folio import
  R(/^Invalid module$/, 'Ungültiges Modul'),
  R(/^Invalid environment$/, 'Ungültige Umgebung'),
  R(/^(.*) cannot write report pieces$/, '$1 kann keine Berichtsteile schreiben'),
  R(/^This environment no longer exists$/, 'Diese Umgebung existiert nicht mehr'),
  R(/^Invalid stage$/, 'Ungültiger Zwischenspeicher'),
  R(/^The pieces of this environment are gone; open it again in the dialog$/, 'Die Teile dieser Umgebung sind nicht mehr da; öffne sie im Dialog erneut'),
  R(/^Mode must be live, pin or copy$/, 'Der Modus muss live, fixiert oder Kopie sein'),
  R(/^Choose at least one piece to import$/, 'Wähle mindestens ein Teil zum Importieren'),
  R(/^Not in this environment: (.*)$/, 'Nicht in dieser Umgebung: $1'),
  R(/^Belongs to another project; activate it to update$/, 'Gehört zu einem anderen Projekt; aktiviere es zum Aktualisieren'),
  R(/^The environment no longer exists$/, 'Die Umgebung existiert nicht mehr'),
  R(/^A copy has no source to update from$/, 'Eine Kopie hat keine Quelle zum Aktualisieren'),
  R(/^(.*): no longer in the environment; left out\.$/, '$1: nicht mehr in der Umgebung; weggelassen.'),
  // importer
  R(/^Invalid report$/, 'Ungültiger Bericht'),
  R(/^Unknown source$/, 'Unbekannte Quelle'),
  R(/^Only images can be previewed$/, 'Nur Bilder lassen sich in der Vorschau zeigen'),
  R(/^not an \.npy array$/, 'kein .npy-Array'),
  R(/^fortran order not supported$/, 'Fortran-Reihenfolge wird nicht unterstützt'),
  R(/^dtype (.*) not supported$/, 'Datentyp $1 wird nicht unterstützt'),
  R(/^Shared data: file missing$/, 'Gemeinsame Daten: Datei fehlt'),
  R(/^Shared data has no readable columns$/, 'Gemeinsame Daten haben keine lesbaren Spalten'),
  R(/^Cannot store (.*)$/, '$1 kann nicht gespeichert werden'),
  R(/^Not found in the source: (.*)$/, 'In der Quelle nicht gefunden: $1'),
  R(/^Shared result (.*) not found$/, 'Gemeinsames Ergebnis $1 nicht gefunden'),
  R(/^Index value (.*) not found$/, 'Indexwert $1 nicht gefunden'),
  R(/^Unknown piece (.*)$/, 'Unbekanntes Teil $1'),
  R(/^The result is no longer in the source report$/, 'Das Ergebnis ist nicht mehr im Quellbericht'),
  R(/^The source report no longer exists$/, 'Der Quellbericht existiert nicht mehr'),
  R(/^Belongs to the project (.*); open it to update$/, 'Gehört zum Projekt $1; öffne es zum Aktualisieren'),
  R(/^This result is not linked to a source$/, 'Dieses Ergebnis ist nicht mit einer Quelle verknüpft'),
  R(/^Unknown link$/, 'Unbekannte Verknüpfung'),
  R(/^Reference key (.*) exists with another entry in this report; imported as (.*)\.$/, 'Der Literaturschlüssel $1 existiert in diesem Bericht mit einem anderen Eintrag; importiert als $2.'),
  R(/^Value (.*) was not found in the source\.$/, 'Der Wert $1 wurde in der Quelle nicht gefunden.'),
  R(/^(.*): file (.*) not found in the source\.$/, '$1: Datei $2 in der Quelle nicht gefunden.'),
  R(/^(.*): \\cite\{(.*)\} has no entry in the source\.$/, '$1: \\cite{$2} hat in der Quelle keinen Eintrag.'),
  R(/^(.*): refers to (.*) outside the imported piece\.$/, '$1: verweist auf $2 ausserhalb des importierten Teils.'),
  R(/^(.*): columns are separated by "(.*)"; set col sep in pgfplots accordingly\.$/, '$1: Spalten sind durch «$2» getrennt; stelle col sep in pgfplots entsprechend ein.'),
  R(/^This ZIP was exported from the report "(.*)"; the import links to that report\.$/, 'Dieses ZIP wurde aus dem Bericht «$1» exportiert; der Import verknüpft mit diesem Bericht.'),
  R(/^(.*): no longer in the source; left out\.$/, '$1: nicht mehr in der Quelle; weggelassen.'),
  // modules
  R(/^Unknown module "(.*)"$/, 'Unbekanntes Modul «$1»'),
  R(/^Module "(.*)" has no runtime$/, 'Das Modul «$1» hat keine Laufzeit'),
  R(/^Python 3\.10\+ not found\. Run setup\.ps1 or set LAB_PYTHON\.$/, 'Python 3.10+ nicht gefunden. Führe setup.ps1 aus oder setze LAB_PYTHON.'),
  R(/^Unsupported runtime "(.*)"$/, 'Nicht unterstützte Laufzeit «$1»'),
  R(/^Module "(.*)" could not start \((.*)\)$/, 'Das Modul «$1» konnte nicht starten ($2)'),
  R(/^Module "(.*)" could not start: (.*)$/, 'Das Modul «$1» konnte nicht starten: $2'),
  R(/^Module "(.*)" did not answer within (.*) s$/, 'Das Modul «$1» hat nicht innert $2 s geantwortet'),
  R(/^Module "(.*)" is (.*)$/, 'Das Modul «$1» ist $2'),
  R(/^Module "(.*)" answered with something other than JSON$/, 'Das Modul «$1» hat nicht mit JSON geantwortet'),
  R(/^Module "(.*)" error (\d+)$/, 'Fehler $2 im Modul «$1»'),
  R(/^Module "(.*)" timed out$/, 'Zeitüberschreitung im Modul «$1»'),
  R(/^Module "(.*)" unreachable: (.*)$/, 'Das Modul «$1» ist nicht erreichbar: $2'),
];

function localize(text, lang) {
  if (lang !== 'de' || typeof text !== 'string' || !text) return text;
  for (const [re, de] of RULES) {
    if (re.test(text)) return text.replace(re, de);
  }
  return text;
}

const KEYS = new Set(['error', 'message', 'hint', 'reason', 'detail']);

function localizeDeep(v, lang, key, depth = 0) {
  if (lang !== 'de' || depth > 4) return v;
  if (typeof v === 'string') return key && (KEYS.has(key) || key === 'warnings') ? localize(v, lang) : v;
  if (Array.isArray(v)) return v.map((x) => localizeDeep(x, lang, key, depth + 1));
  if (v && typeof v === 'object' && Object.getPrototypeOf(v) === Object.prototype) {
    const out = {};
    for (const [k, x] of Object.entries(v)) out[k] = localizeDeep(x, lang, k, depth + 1);
    return out;
  }
  return v;
}

/** The language of a request: "de" or "en" (header X-Folio-Lang); anything else counts as English. */
function langOf(req) {
  return String((req && req.headers && req.headers['x-folio-lang']) || '').toLowerCase() === 'de' ? 'de' : 'en';
}

module.exports = { localize, localizeDeep, langOf };
