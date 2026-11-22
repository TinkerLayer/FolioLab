"""English wording of the German messages of the TGA module that reach the page.

The modules raise their errors in German (the language of the code base). The server answers every error with the German text in
`error` and the English text in `error_en` (also for errors inside a result, see `labmsg.annotate`); the page shows the one of its
language. A message without an entry here is shown in German in both languages: `tests/test_messages.py` checks that every message
raised in the package has an entry. The messages of the equation editor and of the source check come from `labmsg`.
"""
from __future__ import annotations

import labmsg

_LABEL = {"Zeit": "time", "Probentemperatur": "sample temperature", "Programmtemperatur": "program temperature", "Masse": "mass",
          "DTG (Gerät)": "DTG (instrument)", "Wärmestrom / DTA": "heat flow / DTA", "Gas": "gas", "Gasfluss": "gas flow",
          "Segment": "segment", "DTG": "DTG", "nicht verwenden": "not used"}
_EXPECT = {"eine Zeit (s, min, h)": "a time (s, min, h)", "eine Temperatur (°C, K)": "a temperature (°C, K)",
           "eine Masse (mg, g) oder einen Anteil in %": "a mass (mg, g) or a fraction in %", "einen Volumenstrom (ml/min)": "a volume flow (ml/min)",
           "eine Einheit": "a unit", "eine andere Einheit": "another unit"}
_WHY = {"die Spalte ist als Temperaturdifferenz angelegt": "the column is defined as a temperature difference"}


def _l(s):
    return _LABEL.get(s, s)


def _x(s):
    return _EXPECT.get(s, s)


_RULES = [
    # analysis, composition
    (r"Schritt (\d+): (.+) °C wird nicht erreicht$", r"Step \1: \2 °C is not reached"),
    (r"(.+) °C wird nicht erreicht$", r"\1 °C is not reached"),
    (r"Kein Lauf gewählt\.$", "No run selected."),
    (r"Formel „(.+)“: Klammern passen nicht$", r"Formula “\1”: brackets do not match"),
    (r"Unbekannte Zersetzung „(.+)“$", r"Unknown decomposition “\1”"),
    (r"mindestens ein Kalibrierpunkt$", "at least one calibration point"),
    (r"Formel „(.+)“: unbekanntes Element bei „(.+)“$", r"Formula “\1”: unknown element at “\2”"),
    # dataset
    (r"Rolle (.+) unbekannt$", r"Unknown role \1"),
    (r"Spalte „(.+)“ ist Text; für (.+) werden Zahlen gebraucht$", lambda m: f"Column “{m[1]}” is text; {_l(m[2])} needs numbers"),
    (r"Spalte „(.+)“ hat keine Einheit; für (.+) wird (.+) gebraucht \(Einheit in der Datenaufbereitung setzen\)$",
     lambda m: f"Column “{m[1]}” has no unit; {_l(m[2])} needs {_x(m[3])} (set the unit in data preparation)"),
    (r"Spalte „(.+)“ \((.*)\) passt nicht zur Rolle (.+): erwartet (.+?)(?: – (.+))?$",
     lambda m: f"Column “{m[1]}” ({m[2]}) does not fit the role {_l(m[3])}: expected {_x(m[4])}"
               + (f" ({_WHY.get(m[5], m[5])})" if m[5] else "")),
    (r"Bitte eine Massenspalte wählen\.$", "Please choose a mass column."),
    (r"Bitte eine Temperatur- oder Zeitspalte wählen\.$", "Please choose a temperature or time column."),
    (r"Eine Spalte kann nicht zugleich Zeit, Temperatur und Masse sein\.$", "A column cannot be time, temperature and mass at once."),
    (r"Datensatz „(.+)“: zu wenige gültige Zeilen \((\d+)\) für einen Lauf$", r"Dataset “\1”: too few valid rows (\2) for a run"),
    (r"Spalte „(.+)“: für (.+) wird eine Textspalte erwartet \(z\. B\. N2, Luft\)$",
     lambda m: f"Column “{m[1]}”: {_l(m[2])} needs a text column (e.g. N2, air)"),
    (r"(.+): Datensatz-Lauf unlesbar \((.*)\)$", r"\1: dataset run unreadable (\2)"),
    (r"Datensatz nicht verfügbar$", "Dataset not available"),
    (r"Dieser Lauf stammt nicht aus einem Datensatz\.$", "This run does not come from a dataset."),
    # deconvolution, DSC
    (r"Für die Trennung einen Bereich mit DTG-Daten und mindestens eine Spitze angeben\.$",
     "For the separation give a range with DTG data and at least one peak."),
    (r"Bereich (.+)–(.+) °C enthält zu wenige Messpunkte$", r"The range \1–\2 °C contains too few data points"),
    (r"im Bereich (.+)–(.+) °C keine Stufe gefunden$", r"No step found in the range \1–\2 °C"),
    # evolved-gas series
    (r"(.+): Datenform „(.+)“ nicht unterstützt$", r"\1: data form “\2” not supported"),
    (r"(.+): zu wenige Spektren \((\d+)\) für eine Zeitreihe$", r"\1: too few spectra (\2) for a time series"),
    (r"(.+): keine Zahlenwerte$", r"\1: no numeric values"),
    (r"(.+): zu wenige Zeilen$", r"\1: too few rows"),
    (r"(.+): Kopfzeile muss Wellenzahlen oder Zeiten enthalten$", r"\1: the header row must contain wavenumbers or times"),
    (r"(.+): JCAMP mit weniger als drei Spektren – keine Zeitreihe$", r"\1: JCAMP with fewer than three spectra, not a time series"),
    (r"(.+): Datei ist leer$", r"\1: file is empty"),
    (r"Bereich enthält zu wenige Punkte$", "The range contains too few points"),
    (r"(.+): keine Wellenzahlachse \(400–4000 cm⁻¹\) erkannt$", r"\1: no wavenumber axis (400–4000 cm⁻¹) recognised"),
    (r"(.+): XYDATA ohne FIRSTX/LASTX/NPOINTS$", r"\1: XYDATA without FIRSTX/LASTX/NPOINTS"),
    (r"(.+): Block (.+) \(„(.*)“\) ohne Zeitangabe$", r"\1: block \2 (“\3”) without a time"),
    (r"(.+): komprimierte JCAMP-Daten \(ASDF/PAC\) werden für Serien nicht gelesen; bitte als CSV-Matrix oder unkomprimiert exportieren$",
     r"\1: compressed JCAMP data (ASDF/PAC) are not read for series; please export as a CSV matrix or uncompressed"),
    (r"Gasspektren-Serie nicht geladen$", "Gas spectra series not loaded"),
    # kinetics
    (r"(.+): Bereich (.+)–(.+) °C enthält kaum Messpunkte$", r"\1: the range \2–\3 °C contains hardly any data points"),
    (r"(.+): im Bereich kaum Massenverlust \((.+) %\)$", r"\1: hardly any mass loss in the range (\2 %)"),
    (r"Für Isokonversionsverfahren mindestens drei Läufe mit verschiedenen Heizraten laden \(ICTAC 2011\)\.$",
     "For isoconversional methods load at least three runs with different heating rates (ICTAC 2011)."),
    (r"Zwei Läufe haben dieselbe Heizrate; für die Kinetik verschiedene Heizraten verwenden\.$",
     "Two runs have the same heating rate; use different heating rates for the kinetics."),
    (r"Kissinger braucht mindestens drei Heizraten\.$", "Kissinger needs at least three heating rates."),
    (r"(.+): Heizrate nicht bestimmbar$", r"\1: heating rate cannot be determined"),
    (r"Wiederholungsläufe bei (.+) K/min decken den Umsatz nicht gemeinsam ab; Stufengrenzen prüfen\.$",
     r"Replicate runs at \1 K/min do not share a common conversion range; check the step limits."),
    # library
    (r"Eintrag nicht gefunden$", "Entry not found"),
    (r"Stufe: Massenverlust 0–100 %, Temperatur −50–1500 °C$", "Step: mass loss 0–100 %, temperature −50–1500 °C"),
    (r"„(.+)“ ist schreibgeschützt\.$", r"“\1” is read-only."),
    (r"Name fehlt$", "Name missing"),
    (r"Mindestens eine Stufe mit DTG-Spitze und Massenverlust angeben\.$", "Give at least one step with a DTG peak and mass loss."),
    (r"Zu wenige Messpunkte für eine Referenz$", "Too few data points for a reference"),
    (r"Mindestens eine Stufe angeben\.$", "Give at least one step."),
    (r"Bibliothek „(.+)“ nicht gefunden$", r"Library “\1” not found"),
    (r"Bitte einen Namen für die Bibliothek angeben\.$", "Please enter a name for the library."),
    (r"„(.+)“ ist mitgeliefert und lässt sich nicht löschen\.$", r"“\1” is shipped with the module and cannot be deleted."),
    (r"Stufe: „(.+)“ ist keine Zahl$", r"Step: “\1” is not a number"),
    (r"(.+): keine Zahl$", r"\1: not a number"),
    (r"Keine Bibliothek gewählt\.$", "No library selected."),
    (r"Keine Stufen gefunden – nichts zu teilen\.$", "No steps found: nothing to share."),
    # editing steps
    (r"Schritt (\d+): nicht umgesetzt$", r"Step \1: not implemented"),
    (r"Ungültiger Wert für (.+)$", r"Invalid value for \1"),
    (r"Schritt (\d+): unbekannter Bearbeitungsschritt „(.+)“$", r"Step \1: unknown processing step “\2”"),
    (r"Schritt (\d+): Bezugsmasse ist null$", r"Step \1: the reference mass is zero"),
    (r"Schritt (\d+): im Bereich liegen kaum Messpunkte$", r"Step \1: there are hardly any data points in the range"),
    (r"Schritt (\d+): Segmente (.+) enthalten kaum Punkte$", r"Step \1: segments \2 contain hardly any points"),
    (r"Steigung der Kalibrierung unplausibel$", "Slope of the calibration implausible"),
    (r"Auftriebskorrektur in % braucht die Einwaage$", "The buoyancy correction in % needs the sample mass"),
    (r"Zeitschritt zu klein$", "Time step too small"),
    (r"Umrechnung in mg braucht die Einwaage$", "Conversion to mg needs the sample mass"),
    (r"Schritt (\d+): ungültig$", r"Step \1: invalid"),
    (r"Schritt (\d+): Segmentnummern als Liste, z\. B\. 1,3$", r"Step \1: segment numbers as a list, e.g. 1,3"),
    (r"Keine Temperatur im Lauf$", "No temperature in the run"),
    (r"Bezugsmasse in mg braucht die Einwaage$", "A reference mass in mg needs the sample mass"),
    (r"Stufe zu schmal$", "Step too narrow"),
    (r"Schritt (\d+): (.+)$", r"Step \1: \2"),
    # readers
    (r"(.+): keine Messwerttabelle gefunden \(Trennzeichen, Kopfzeilen prüfen\)$",
     r"\1: no data table found (check separator and header lines)"),
    (r"(.+): keine Massenspalte erkannt; bitte Spalten zuordnen$", r"\1: no mass column recognised; please assign the columns"),
    (r"(.+): weder Temperatur- noch Zeitspalte erkannt; bitte Spalten zuordnen$",
     r"\1: neither a temperature nor a time column recognised; please assign the columns"),
    (r"(.+): zu wenige gültige Messpunkte$", r"\1: too few valid data points"),
    (r"(.+): Temperaturwerte unplausibel \((.+) … (.+) °C\); Spalten prüfen$",
     r"\1: temperature values implausible (\2 … \3 °C); check the columns"),
    (r"(.+): in keinem Tabellenblatt eine Messwerttabelle gefunden$", r"\1: no data table found in any worksheet"),
    (r"(.+): \.ngb enthält keine Massenspalte \(nur (.*)\)$", r"\1: the .ngb file contains no mass column (only \2)"),
    (r"(.+): Binärformat des Geräts\. Bitte in der Gerätesoftware als Text \(ASCII/CSV\) exportieren\.$",
     r"\1: binary instrument format. Please export it as text (ASCII/CSV) in the instrument software."),
    (r"(.+): Spalte enthält Massenänderung; Einwaage fehlt im Kopf$", r"\1: the column contains a mass change; the sample mass is missing in the header"),
    (r"Für \.xlsx wird openpyxl gebraucht$", "openpyxl is needed for .xlsx"),
    (r"(.+): NETZSCH-Binärformat \(\.ngb\)\. Direkt lesbar mit dem optionalen Paket pyngb \(„pip install pyngb“\); sonst in Proteus als ASCII/CSV exportieren\.$",
     r"\1: NETZSCH binary format (.ngb). Directly readable with the optional package pyngb (“pip install pyngb”); otherwise export it as ASCII/CSV in Proteus."),
    (r"(.+): pyngb konnte die Datei nicht lesen \((.*)\)$", r"\1: pyngb could not read the file (\2)"),
    # search
    (r"Der Lauf überdeckt zu wenig vom Bereich 25–1000 °C \(Heizabschnitt\) für eine Suche\.$",
     "The run covers too little of the range 25–1000 °C (heating segment) for a search."),
    # server
    (r"unbekannt$", "unknown"),
    (r"Lauf nicht geladen$", "Run not loaded"),
    (r"Kein Lauf dieser Umgebung im Berichtsstand$", "No run of this environment in the report state"),
    (r"Bitte mindestens zwei Läufe wählen\.$", "Please select at least two runs."),
    (r"Probe und Leerkurve müssen dieselbe Masseneinheit haben \(beide mg oder beide %\)\.$",
     "Sample and blank curve must have the same mass unit (both mg or both %)."),
    (r"Ungültige Gewichtung der DTG-Kurve \(0 bis 1\)\.$", "Invalid weighting of the DTG curve (0 to 1)."),
    (r"Die Gewichtung der DTG-Kurve muss zwischen 0 und 1 liegen\.$", "The weighting of the DTG curve must be between 0 and 1."),
    (r"Quelldatei (.+) fehlt im Bundle$", r"Source file \1 is missing in the bundle"),
    (r"Gleichung leer$", "Equation is empty"),
    (r"Unbekannte Aktion$", "Unknown action"),
    (r"Datei zu gross\.$", "File too large."),
    (r"Datei ist zu gross$", "File too large"),
    (r"Anfrage ist zu gross$", "Request too large"),
    (r"Fremde Herkunft abgelehnt$", "Foreign origin refused"),
    (r"Fremder Host abgelehnt$", "Foreign host refused"),
    (r"Anfrage muss ein JSON-Objekt sein$", "The request must be a JSON object"),
    (r"nicht gefunden$", "not found"),
    (r"Ordner nicht gefunden oder ausserhalb des Ausgabeordners$", "Folder not found or outside the output folder"),
]

_RULES_OBJ = labmsg.Rules(_RULES, fallback=labmsg.shared_en)


def en(text) -> str:
    """English text of a German message of this module; the text itself when no rule fits."""
    return _RULES_OBJ.en(text)


def annotate(obj):
    """Answer with `error_en` next to every `error` (see labmsg.annotate)."""
    return labmsg.annotate(obj, en)
