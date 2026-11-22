"""English wording of the module's German messages that reach the page (errors) and of the German labels of the editing steps.

The modules raise their errors in German (the language of the code base). The server answers every error with the German text in
`error` and the English text in `error_en`; the page shows the one of its language. A message without an entry here is shown in
German in both languages: `tests/test_messages.py` checks that every message raised in the package has an entry.

`en(text)` translates one message; `param_en(label)` one label or option text of an editing step.
"""
from __future__ import annotations

import re

import labmsg

# (German pattern, English template). Patterns are matched from the start of the text, first match wins; \1... are the groups.
_RULES = [
    (r"(.+) cm⁻¹ liegt ausserhalb des Spektrums \((.+)\)$", r"\1 cm⁻¹ is outside the spectrum (\2)"),
    (r"Bereich zu schmal \(weniger als drei Messpunkte\)$", "Range too narrow (fewer than three data points)"),
    (r"(.+): Spektrum (\d+) fehlt$", r"\1: spectrum \2 is missing"),
    (r"Kein Spektrum gewählt\.$", "No spectrum selected."),
    (r"Bitte mindestens zwei Spektren wählen\.$", "Please select at least two spectra."),
    (r"Spalte „(.+)“ ist Text; für die x-Achse werden Zahlen gebraucht$", r"Column “\1” is text; the x axis needs numbers"),
    (r"Spalte „(.+)“ hat keine Einheit; für die x-Achse wird eine Wellenzahl \(1/cm\) oder eine (.*)$",
     r"Column “\1” has no unit; the x axis needs a wavenumber (1/cm) or a wavelength (µm, nm)"),
    (r"Spalte „(.+)“: Wellenlängen müssen positiv sein, um sie in Wellenzahlen umzurechnen$",
     r"Column “\1”: wavelengths must be positive to convert them to wavenumbers"),
    (r"Spalte „(.+)“ \((.+)\) passt nicht zur x-Achse: erwartet eine Wellenzahl \(1/cm\) (.*)$",
     r"Column “\1” (\2) does not fit the x axis: expected a wavenumber (1/cm) or a wavelength (µm, nm)"),
    (r"Spalte „(.+)“ ist Text; ein Spektrum braucht Zahlen$", r"Column “\1” is text; a spectrum needs numbers"),
    (r"Spalte „(.+)“ \((.+)\) ist keine Absorbanz oder Transmission: erwartet dimensionslos oder %$",
     r"Column “\1” (\2) is not absorbance or transmittance: expected dimensionless or %"),
    (r"Spalte „(.+)“ \((.+)\): (.+) ist dimensionslos, nicht in (.+) – (.*)$",
     r"Column “\1” (\2): \3 is dimensionless, not in \4"),
    (r"Bitte die x-Spalte \(Wellenzahl\) wählen\.$", "Please choose the x column (wavenumber)."),
    (r"Bitte mindestens eine y-Spalte wählen\.$", "Please choose at least one y column."),
    (r"Die x-Spalte kann nicht zugleich ein Spektrum sein\.$", "The x column cannot also be a spectrum."),
    (r"y-Einheit (.+) unbekannt$", r"Unknown y unit \1"),
    (r"Spalte „(.+)“: zu wenige gültige Punkte \((\d+)\) für ein Spektrum$", r"Column “\1”: too few valid points (\2) for a spectrum"),
    (r"Spalte „(.+)“: x-Werte passen nicht zu Wellenzahlen \((.+)\)$", r"Column “\1”: x values do not fit wavenumbers (\2)"),
    (r"Das Spektrum überdeckt zu wenig vom Bereich 400–4000 cm⁻¹\.$", "The spectrum covers too little of the range 400–4000 cm⁻¹."),
    (r"„(.+)“ ist schreibgeschützt\.$", r"“\1” is read-only."),
    (r"Eintrag nicht gefunden$", "Entry not found"),
    (r"Bibliothek (.+): Daten und Einträge passen nicht zusammen$", r"Library \1: data and entries do not match"),
    (r"Bibliothek „(.+)“ nicht gefunden$", r"Library “\1” not found"),
    (r"Bitte einen Namen für die Bibliothek angeben\.$", "Please enter a name for the library."),
    (r"„(.+)“ ist mitgeliefert und lässt sich nicht löschen\.$", r"“\1” is shipped with the module and cannot be deleted."),
    (r"(.+): OPUS-Verzeichnis unlesbar \(Offset (.+), (.+) Blöcke\)$", r"\1: OPUS directory unreadable (offset \2, \3 blocks)"),
    (r"(.+): OPUS-Block (.+) zeigt ausserhalb der Datei$", r"\1: OPUS block \2 points outside the file"),
    (r"(.+): OPUS-Parameterblock bei Byte (.+) beschädigt$", r"\1: OPUS parameter block damaged at byte \2"),
    (r"(.+): OPUS-Parameter (.+) zu lang$", r"\1: OPUS parameter \2 too long"),
    (r"(.+): keine OPUS-Datei \(Kennung fehlt\)$", r"\1: not an OPUS file (signature missing)"),
    (r"(.+): OPUS-Datei ohne lesbares Spektrum \((.*)\)$", r"\1: OPUS file without a readable spectrum (\2)"),
    (r"Für die Basislinie von Hand mindestens zwei Stützpunkte setzen \(Werkzeug „Basislinienpunkte“\)\.$",
     "For a manual baseline set at least two anchor points (tool “Baseline points”)."),
    (r"ALS: unbekannter Bezug für λ „(.+)“$", r"ALS: unknown reference for λ “\1”"),
    (r"Unbekanntes Basislinienverfahren: (.+)$", r"Unknown baseline method: \1"),
    (r"Ungültiger Wert für (.+)$", r"Invalid value for \1"),
    (r"Schritt (\d+): unbekannter Bearbeitungsschritt „(.+)“$", r"Step \1: unknown processing step “\2”"),
    (r"Schritt (\d+) \((.+)\): braucht ein Spektrum in (.+)\.$", r"Step \1 (\2): needs a spectrum in \3."),
    (r"Schritt (\d+): im Bereich (.+)–(.+) cm⁻¹ liegen kaum Messpunkte\.$", r"Step \1: there are hardly any data points between \2 and \3 cm⁻¹."),
    (r"Abstand muss grösser als 0 sein$", "The spacing must be greater than 0"),
    (r"Schritt (\d+): unbekannte CO₂-Bereiche „(.+)“$", r"Step \1: unknown CO₂ ranges “\2”"),
    (r"Schritt (\d+): Bezugswellenzahl muss grösser als 0 sein$", r"Step \1: the reference wavenumber must be greater than 0"),
    (r"Schritt (\d+) \(Normieren auf eine Bande\): nur für absorbanzartige Spektren (.*)$",
     r"Step \1 (normalise to a band): only for absorbance-like spectra (absorbance, log(1/R), Kubelka-Munk, intensity). "
     r"Apply “Convert to absorbance” first."),
    (r"Schritt (\d+): (.+) cm⁻¹ liegt ausserhalb des Spektrums\.$", r"Step \1: \2 cm⁻¹ is outside the spectrum."),
    (r"Schritt (\d+): bei (.+) cm⁻¹ ist keine positive Bande \(Maximum (.+)\); (.*)$",
     r"Step \1: there is no positive band at \2 cm⁻¹ (maximum \3); normalising to it is not possible."),
    (r"Schritt (\d+): nicht umgesetzt$", r"Step \1: not implemented"),
    (r"Schritt (\d+): ungültig$", r"Step \1: invalid"),
    (r"Schritt (\d+): (.+)$", r"Step \1: \2"),
    (r"(.+): zu wenige Datenpunkte \((\d+)\)$", r"\1: too few data points (\2)"),
    (r"(.+): x-Werte passen nicht zu Wellenzahlen \((.+)\)$", r"\1: x values do not fit wavenumbers (\2)"),
    (r"Unbekannte x-Einheit „(.+)“ \(möglich: (.+)\)$", r"Unknown x unit “\1” (possible: \2)"),
    (r"Unbekannte y-Einheit „(.+)“ \(möglich: (.+)\)$", r"Unknown y unit “\1” (possible: \2)"),
    (r"(.+): keine Zahlenspalten gefunden \(erwartet: Wellenzahl und Intensität\)$",
     r"\1: no numeric columns found (expected: wavenumber and intensity)"),
    (r"(.+): keine Intensitätsspalte gefunden$", r"\1: no intensity column found"),
    (r"DIF-Wert ohne Ausgangswert$", "DIF value without a starting value"),
    (r"(.+): keine Spektrendaten in der JCAMP-Datei \(nur eine Peaktabelle, PEAK TABLE\)$",
     r"\1: no spectrum data in the JCAMP file (only a peak table, PEAK TABLE)"),
    (r"(.+): keine Spektrendaten in der JCAMP-Datei$", r"\1: no spectrum data in the JCAMP file"),
    (r"(.+): zu kurz für eine OMNIC-Datei$", r"\1: too short for an OMNIC file"),
    (r"(.+): OMNIC-Datei nicht lesbar$", r"\1: OMNIC file not readable"),
    (r"(.+): zu kurz für eine SPC-Datei$", r"\1: too short for an SPC file"),
    (r"(.+): nur das neue SPC-Format \(GRAMS ab Version 4\) wird unterstützt$", r"\1: only the new SPC format (GRAMS from version 4) is supported"),
    (r"(.+): SPC-x-Achse vom Typ (.+) \((.+)\) ist keine (.*)$", r"\1: SPC x axis of type \2 (\3) is not a wavenumber or wavelength axis"),
    (r"(.+): keine Daten in der SPC-Datei$", r"\1: no data in the SPC file"),
    (r"(.+): unbekanntes Binärformat \(unterstützt: (.+)\)$", r"\1: unknown binary format (supported: \2)"),
    (r"Spektrum nicht geladen$", "Spectrum not loaded"),
    (r"Datensatz nicht verfügbar$", "Dataset not available"),
    (r"Dieses Spektrum stammt nicht aus einem Datensatz\.$", "This spectrum does not come from a dataset."),
    (r"Kein Spektrum dieser Umgebung im Berichtsstand$", "No spectrum of this environment in the report state"),
    (r"Keine Banden gefunden – nichts zu teilen\.$", "No bands found: nothing to share."),
    (r"Keine Bibliothek gewählt\.$", "No library selected."),
    (r"Quelle: unlesbar$", "Source: unreadable"),
    (r"Gleichung leer$", "Equation is empty"),
    (r"Quelldatei (.+) fehlt im Bundle$", r"Source file \1 is missing in the bundle"),
    (r"Unbekannte Bandenform „(.+)“$", r"Unknown band shape “\1”"),
    (r"Unbekannte Basis „(.+)“$", r"Unknown baseline “\1”"),
    (r"Im Bereich liegen zu wenige Messpunkte für eine Anpassung \(mindestens 12\)$", "Too few data points in the range for a fit (at least 12)"),
    (r"Keine Bande im Bereich gefunden; Startpositionen angeben$", "No band found in the range; give start positions"),
    (r"Höchstens (\d+) Banden je Anpassung$", r"At most \1 bands per fit"),
    (r"Datei zu gross\.$", "File too large."),
    (r"Datei ist zu gross$", "File too large"),
    (r"Anfrage ist zu gross$", "Request too large"),
    (r"Fremde Herkunft abgelehnt$", "Foreign origin refused"),
    (r"Fremder Host abgelehnt$", "Foreign host refused"),
    (r"Anfrage muss ein JSON-Objekt sein$", "The request must be a JSON object"),
    (r"nicht gefunden$", "not found"),
    (r"Ordner nicht gefunden oder ausserhalb des Ausgabeordners$", "Folder not found or outside the output folder"),
]
_COMPILED = [(re.compile(p, re.S), t) for p, t in _RULES]


def en(text) -> str:
    """English text of a German message of this module; the text itself when no rule fits."""
    s = str(text)
    for rx, tpl in _COMPILED:
        m = rx.match(s)
        if m:
            return m.expand(tpl)
    return labmsg.shared_en(s)          # equation editor and source check (labmsg)


# Labels and options of the editing steps (process.OPS) in English
_PARAMS = {
    "von [cm⁻¹]": "from [cm⁻¹]", "bis [cm⁻¹]": "to [cm⁻¹]", "Abstand [cm⁻¹]": "Spacing [cm⁻¹]", "Verfahren": "Method",
    "Gleitender Mittelwert": "Moving mean", "Fensterbreite [Punkte, ungerade]": "Window width [points, odd]",
    "Polynomgrad (Savitzky-Golay)": "Polynomial degree (Savitzky-Golay)", "Gummiband (konvexe Hülle)": "Rubber band (convex hull)",
    "Asymmetrische kleinste Quadrate (ALS)": "Asymmetric least squares (ALS)", "Polynom, iterativ": "Polynomial, iterative",
    "Stützpunkte von Hand": "Anchor points by hand", "ALS: Steifigkeit log₁₀ λ": "ALS: stiffness log₁₀ λ",
    "ALS: λ bezogen auf": "ALS: λ refers to", "1 cm⁻¹ Punktabstand (unabhängig vom Raster)": "1 cm⁻¹ point spacing (independent of the grid)",
    "je Datenpunkt (wie bis Version 1.4)": "per data point (as up to version 1.4)", "ALS: Asymmetrie p": "ALS: asymmetry p",
    "Polynom: Grad": "Polynomial: degree", "Stützpunkte: Verbindung": "Anchor points: connection", "linear": "linear", "Spline": "Spline",
    "Stützpunkte [cm⁻¹]": "Anchor points [cm⁻¹]", "Bereiche": "Ranges", "eng: 2390–2280 und 680–655 cm⁻¹": "narrow: 2390–2280 and 680–655 cm⁻¹",
    "weit: 2400–2250 und 720–630 cm⁻¹ (wie bis 1.4)": "wide: 2400–2250 and 720–630 cm⁻¹ (as up to 1.4)",
    "Bezugswellenzahl [cm⁻¹]": "Reference wavenumber [cm⁻¹]", "Art": "Type", "Maximum = 1": "Maximum = 1",
    "Minimum 0, Maximum 1": "Minimum 0, maximum 1", "Vektornorm = 1": "Vector norm = 1", "Fläche = 1": "Area = 1",
    "Bande bei … = 1": "Band at … = 1", "Bande bei [cm⁻¹] (für „Bande bei …“)": "Band at [cm⁻¹] (for “Band at …”)",
    "Minimum auf 0": "Minimum to 0", "Wert addieren": "Add a value", "Wert": "Value", "Faktor": "Factor", "Ordnung": "Order",
    "1. Ableitung": "1st derivative", "2. Ableitung": "2nd derivative",
}


def param_en(label) -> str:
    return _PARAMS.get(str(label), str(label))


def ops_en(ops: dict) -> dict:
    """Copy of process.OPS with `label_en` on every parameter and English option texts (options as [value, text_de, text_en])."""
    out = {}
    for k, d in ops.items():
        nd = dict(d)
        ps = []
        for p in d.get("params", []):
            q = dict(p, label_en=param_en(p["label"]))
            if p.get("options"):
                q["options"] = [[o[0], o[1], param_en(o[1])] for o in p["options"]]
            ps.append(q)
        nd["params"] = ps
        out[k] = nd
    return out
