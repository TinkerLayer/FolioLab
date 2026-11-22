"""English text of the evaluation notes for the page (the analysis writes German; the page asks for `lang`).

Each rule is (regular expression on the German text, English template with \\1, \\2 ... groups). Numbers in the German
text carry a decimal comma; in the English text it becomes a point. A text without a rule stays German (never lost)."""
from __future__ import annotations

import re

_R = [
    (r"^Der Modul ist scheinbar: .*", "The modulus is apparent: the displacement comes from the crosshead (or is not documented) and includes the "
     "compliance of the grips and frame. With short gauge lengths this part dominates, the apparent modulus is then many times lower than the "
     "true one. Not a material property."),
    (r"^Einschnürung ist nicht belegt: .*", "Necking is not proven: all that is measured is that the force falls after the maximum. The same shape "
     "arises from crack growth, slipping out of the grips or relaxation. Only the fracture surface decides."),
    (r"^Elastisch und plastisch sind ausgelegt: .*Schwelle von (.+?) auf der Kraftkurve.*",
     "Elastic and plastic are an interpretation: the limit comes from a set threshold of \\1 on the force curve, not from a strain measurement. "
     "The threshold is a convention, not a standard; the value is not an Rp0.2."),
    (r"^Elastisch/plastisch ist nicht eingeteilt: die Kurve hat (\d+) Lastspitzen.*",
     "Elastic/plastic is not divided: the curve has \\1 load peaks (progressive failure, e.g. rope, fibre bundle, composite). Parts fail one after "
     "the other; a limit between elastic and plastic on the force curve would not describe a material state. Rise, load peaks and drop are shown; "
     "yield onset, Ag and A are omitted, the slope stays as the stiffness of the rise. The division can be forced under evaluation parameters."),
    (r"^Elastisch/plastisch ist ausgeschaltet.*\((\d+) erkannt\).*",
     "Elastic/plastic is switched off (evaluation parameters): rise, with at least 2 load peaks (\\1 found) the load peaks, and drop are shown; "
     "yield onset, Ag and A are omitted, the slope stays as the stiffness of the rise."),
    (r"^Die Belastungsart prägt die Kurve: .*", "The type of loading shapes the curve: without a documented crosshead speed a yield plateau cannot be "
     "separated from the limit of what was applied by hand."),
    (r"^Ohne Querschnitt keine Spannung: .*", "No stress without a cross-section: A0 is missing, the app evaluates in force. Stresses, comparisons and "
     "ranking are hidden; a force cannot be compared with a strength."),
    (r"^(.+) bleibt (.+): damit wurde der Datensatz übersetzt \(eingegeben: (.+)\)\.$",
     "\\1 stays \\2: the dataset was translated with it (entered: \\3)."),
    (r"^Keine Dehngrenze Rp(.+?): die Kurve schneidet die Parallele zum elastischen Teil vor der Höchstkraft nicht\.(.*)$",
     "No proof strength Rp\\1: the curve does not intersect the line parallel to the elastic part before the maximum force.\\2"),
    (r"^Rp(.+?) ist scheinbar: .*", "Rp\\1 is apparent: the strain does not come from a measurement on the specimen (compliance of the set-up, take-up)."),
    (r"^n: im gewählten Bereich .*", "n: fewer than 5 points lie in the chosen range of true plastic strain."),
    (r"^(\d+) Messpunkt\(e\) mit ungültigem Kraftwert.*", "\\1 data point(s) with an invalid force value (not a number) removed."),
    (r"^Die Zeitstempel laufen (\d+)-mal rückwärts.*", "The time stamps run backwards \\1 times (clock change or merged file): slope window, strain and times are not reliable."),
    (r"^Bruchpunkt von Hand gesetzt.*", "Fracture point set by hand (protocol)."),
    (r"^Bruch beim ersten Punkt unter (.+?) von Fmax.*", "Fracture at the first point below \\1 of Fmax (switch-off threshold of the machine); the fracture point is its predecessor."),
    (r"^Zuschnitt: Punkte (\d+) bis (\d+) der Datei.*", "Trim: points \\1 to \\2 of the file are evaluated (protocol)."),
    (r"^Toleranz des Fitfensters \((.+?)\) liegt unter zwei Schritten der Anzeigeauflösung \((.+?) je Schritt\); verwendet wird (.+)\.$",
     "Fit-window tolerance (\\1) is below two steps of the display resolution (\\2 per step); \\3 is used."),
    (r"^Das von Hand gesetzte Fitfenster liegt nicht.*", "The fit window set by hand is not inside the evaluated record (at least 3 points) and is ignored."),
    (r"^Der Spannungsbereich für den Modul liefert weniger als 3 Punkte.*", "The stress range for the modulus gives fewer than 3 points; the steepest window is used."),
    (r"^Fitfenster von Hand gesetzt: Punkte (\d+) bis (\d+).*", "Fit window set by hand: points \\1 to \\2 (protocol)."),
    (r"^Modul aus dem Spannungsbereich (.+?) bis (.+?) von Rm.*", "Modulus from the stress range \\1 to \\2 of Rm (instead of the steepest window)."),
    (r"^Kein steigender linearer Abschnitt gefunden.*", "No rising linear section found: the foot point t0 is the first data point, modulus and strains are not meaningful."),
    (r"^Modul aus dem Dehnungsbereich (.+?) bis (.+?) \(Sehne.*", "Modulus from the strain range \\1 to \\2 (chord, instead of the steepest window)."),
    (r"^Der Dehnungsbereich für den Modul liefert weniger als 3 Punkte.*", "The strain range for the modulus gives fewer than 3 points; the steepest window is used."),
    (r"^Schwelle des Fliessbeginns \((.+?)\) liegt unter dem Doppelten der Anzeigeauflösung \((.+?)\) und löst auf Rauschen aus\.$",
     "The yield-onset threshold (\\1) is below twice the display resolution (\\2) and triggers on noise."),
    (r"^Kein Fliessbeginn gefunden: die Abweichung zur Geraden überschreitet die Schwelle (vor der ersten Lastspitze|vor dem Maximum) nie\.$",
     "No yield onset found: the deviation from the line never exceeds the threshold \\1."),
    (r"^Kein Bruch erkannt: .*", "No fracture detected: the force never falls below the lower fracture criterion. The active section ends at the last data point."),
    (r"^Scheinbarer Modul (.+?) liegt um mehr als die Hälfte unter dem Bereich der Vergleichsgruppe (.+?) \((.+?) bis (.+?)\)\. .*",
     "Apparent modulus \\1 is more than half below the range of the comparison group \\2 (\\3 to \\4). This is the compliance of the set-up, not the material."),
    (r"^Dicke unter 1 mm bei einer Probenform nach ISO 527-2.*", "Thickness below 1 mm for a specimen shape after ISO 527-2: ISO 527-2 excludes films and sheets "
     "below 1 mm, ISO 527-3 applies to them. For metals ISO 6892-1 applies. The geometry stays usable, only the reference to the standard is wrong."),
    (r"^ISO 527-2 gilt für Kunststoffe\..*", "ISO 527-2 applies to plastics. For metallic materials ISO 6892-1 applies."),
    (r"^Dicke (.+?) bei (.+?): die Norm (.+?) gilt für Dicken unter (.+?)\. .*", "Thickness \\1 for \\2: the standard \\3 applies to thicknesses below \\4. The reference to the standard is wrong."),
    (r"^Die Probenform (.+?) \((.+?)\) ist für (.+?) gedacht, der Referenzwerkstoff gehört zu (.+?)\. .*",
     "The specimen shape \\1 (\\2) is meant for \\3, the reference material belongs to \\4. The geometry stays usable, only the reference to the standard is wrong."),
    (r"^Masse weichen von der Normprobe (.+?) ab: (.+)\.$", "Dimensions differ from the standard specimen \\1: \\2."),
    (r"^Manuelle Probenabmessungen, kein Normbezug\.$", "Manual specimen dimensions, no reference to a standard."),
    (r"^Zeitangaben tragen die Unsicherheit eines Abtastintervalls \(≈ (.+?)\)\. .*", "Times carry the uncertainty of one sampling interval (≈ \\1). The fracture itself is not resolved."),
    (r"^Krafteinheit '(.+?)' \(Code (\d+)\) ist unbestätigt\.$", "Force unit '\\1' (code \\2) is unconfirmed."),
    (r"^Aus einem Datensatz: die Zeitachse ist aus dem Weg.*", "From a dataset: the time axis is calculated from the displacement and the test speed (t = Σ|ΔL| / v); strain and modulus follow the measured displacement."),
    (r"^Grösste Kraft (.+?) = (.+?) liegt über dem Messbereich (.+?) des Modells (.+?): Einheitenzuordnung ist falsch\.$",
     "Largest force \\1 = \\2 is above the measuring range \\3 of the model \\4: the unit assignment is wrong."),
    (r"^Einheitencode (\d+) unbekannt\.$", "Unit code \\1 unknown."),
    (r"^Fortschreitendes Versagen: (\d+) Lastspitzen, jede mit einem Lastabfall von mindestens (.+?) danach \((.+?) % von (Rm|Fmax)(, hier begrenzt durch 3 × Anzeigeauflösung)?\)\. .*",
     "Progressive failure: \\1 load peaks, each followed by a load drop of at least \\2 (\\3 % of \\4\\5). \\4 is the highest load (the global maximum); "
     "hold time, plateau, drop and fracture refer to this global maximum, not to the single peaks. The peaks, their drops and the fit of the peak loads are under “Load peaks”."),
    (r"^weniger als (\d+) Lastspitzen im Ausgleich \(n = (\d+)\).*", "fewer than \\1 load peaks in the fit (n = \\2): a fit with 2 parameters is not meaningful"),
    (r"^Rang: zuerst nach Status.*", "Rank: first by status (candidate, downgraded, unlikely, excluded), then by |ΔRm| = |Rm − Rm_material| / Rm_material. "
     "The hardening ratio only enters the status (downgraded), and only if an Rp0.2 was measured; not the distance."),
    (r"^Gemessenes Verhältnis Rm/Rp0,2 \(Dehnung an der Probe gemessen\).*", "Measured ratio Rm/Rp0.2 (strain measured on the specimen) against Rm/Rp0.2 or Rm/ReH of the source."),
    (r"^Gemessenes Verhältnis Rm/Fliessbeginn.*", "Measured ratio Rm/yield onset (deviation threshold on the curve) against Rm/Rp0.2 or Rm/ReH of the source: not like with like, for orientation only."),
    (r"^Kandidaten, keine Identifikation.*", "Candidates, not an identification: agreement in Rm alone does not determine the material."),
    (r"^Rp0,2 der Messung gegen Rp0,2 bzw\. ReH der Quelle$", "Rp0.2 of the measurement against Rp0.2 or ReH of the source"),
    (r"^Fliessbeginn \(Schwelle\) gegen Rp0,2 bzw\. ReH: .*", "Yield onset (threshold) against Rp0.2 or ReH: not like with like, for orientation only"),
    (r"^< (.+?) \(ein Abtastintervall, bei (.+?) nicht aufgelöst\)$", "< \\1 (one sampling interval, not resolved at \\2)"),
    (r"^r-Wert nicht bestimmt: .*", "r value not determined: the initial width, the width after the test and either the gauge length before and after "
     "the test or the thickness before and after the test are needed; the thickness strain must not be zero."),
    (r"^r-Wert nicht positiv: .*", "r value not positive: check the width and gauge length after the test."),
    (r"^r-Wert: die Dehnung bei der Messung \((.+?)\) liegt über der Gleichmassdehnung Ag \((.+?)\); .*",
     "r value: the strain at the measurement (\\1) is above the uniform elongation Ag (\\2); the r value is valid only within the range of uniform strain."),
    (r"^Prüfgeschwindigkeit aus der Zeitspalte gemittelt \(bis zur Höchstkraft\)\.$", "Test speed averaged from the time column (up to the maximum force)."),
    (r"^Prüfgeschwindigkeit aus der Zeitspalte gemittelt\.$", "Test speed averaged from the time column."),
    (r"^Prüfgeschwindigkeit nicht angegeben: 1 mm/min angenommen\. .*", "Test speed not given: 1 mm/min assumed. v scales the time axis (t = Σ|ΔL| / v); strain, modulus and Rm do not "
     "depend on it, but times (tmax, hold time, duration of the drop) and the number of points in the slope window (1 s), which determines the start of the linear section, do."),
    (r"^direkt eingegeben$", "entered directly"), (r"^fehlt$", "missing"), (r"^b × Dicke$", "b × thickness"),    (r"^labcalc \(SDK\) nicht gefunden.*", "labcalc (SDK) not found: no fit"),
]
_C = [(re.compile(p, re.S), t) for p, t in _R]
_TAIL = {", hier begrenzt durch 3 × Anzeigeauflösung": ", limited here by 3 × display resolution",
         " von Rm on the force curve": " of Rm on the force curve", " von Fmax on the force curve": " of Fmax on the force curve"}


def translate(text: str, lang: str = "en") -> str:
    """English text for a German evaluation note; unchanged for lang != "en" or without a rule."""
    if lang != "en" or not text:
        return text
    for rx, tpl in _C:
        m = rx.match(text)
        if m:
            out = rx.sub(lambda mm: mm.expand(tpl), text, count=1)
            for de, en in _TAIL.items():
                out = out.replace(de, en)
            return re.sub(r"(?<=\d),(?=\d)", ".", out)
    return text


# Messages the server answers with (HTTP 4xx, field `error`) and the page shows as a toast or inside a dialog. The page asks
# for the rules in `api/meta` (`err_en`) and applies them when it runs in English. Patterns stay JavaScript compatible
# (no inline flags, no lookbehind); templates use \1 \2 (the page turns them into $1 $2).
ERRORS = [
    (r"^Datei nicht geladen$", "File not loaded"), (r"^Keine Messung gewählt\.?$", "No measurement selected."),
    (r"^Messung nicht geladen$", "Measurement not loaded"), (r"^Diese Messung stammt nicht aus einem Datensatz$", "This measurement does not come from a dataset"),
    (r"^Keine Messung dieser Umgebung im Berichtsstand$", "No measurement of this environment in the report state"),
    (r"^Datensatz nicht verfügbar$", "Dataset not available"), (r"^unbekannte Datensatzaktion$", "Unknown dataset action"),
    (r"^unbekannte CSV-Aktion$", "Unknown CSV action"),
    (r"^Quelle fehlt: .*", "Source missing: please state where the values come from (DOI, data sheet, standard …)"),
    (r"^Quelle: strukturierte Angabe erwartet$", "Source: structured entry expected"), (r"^Quelle: Text erwartet$", "Source: text expected"),
    (r"^Quelle: (.*)$", "Source: \\1"), (r"^Gleichung leer$", "Equation is empty"),
    (r"^Import: Liste von Werkstoffen erwartet$", "Import: list of materials expected"),
    (r"^Quelldatei (.+) fehlt im Bundle$", "Source file \\1 is missing in the bundle"),
    (r"^„(.+)“ gibt es schon\. .*", "“\\1” already exists. Please choose a unique name."),
    (r"^(.+): keine lesbare \.flps Datei \((.*)\)$", "\\1: not a readable .flps file (\\2)"),
    (r"^(.+): Datei zu gross \(höchstens (\d+) MB\)$", "\\1: file too large (at most \\2 MB)"),
    (r"^(.+): keine Zahlentabelle .*", "\\1: no numeric table with at least two columns and 10 rows found"),
    (r"^Die Datei ist nicht mehr im Speicher.*", "The file is no longer in memory; please choose it again"),
    (r"^Zu wenige gültige Zeilen \((\d+)\); es braucht mindestens (\d+)$", "Too few valid rows (\\1); at least \\2 are needed"),
    (r"^Zu viele Zeilen \((\d+)\); höchstens (\d+)$", "Too many rows (\\1); at most \\2"),
    (r"^Zu wenige gültige Messpunkte \((\d+)\); es braucht mindestens (\d+)$", "Too few valid data points (\\1); at least \\2 are needed"),
    (r"^Datei enthaelt keine Messpunkte$", "The file contains no data points"),
    (r"^A0 fehlt: .*", "A0 is missing: stress becomes force F = σ·A0 (Rm, Rp and E do not depend on A0)"),
    (r"^L0 fehlt: .*", "L0 is missing: strain becomes elongation ΔL = ε·L0 (strain and E do not depend on L0)"),
    (r"^Bitte die Spalte für Kraft oder Spannung wählen$", "Please choose the force or stress column"),
    (r"^„(.+)“ \((.+)\) ist weder eine Kraft noch eine Spannung$", "“\\1” (\\2) is neither a force nor a stress"),
    (r"^„(.+)“ \((.+)\) ist weder eine Verlängerung noch eine Dehnung$", "“\\1” (\\2) is neither an elongation nor a strain"),
    (r"^„(.+)“ \((.+)\) ist keine Zeit$", "“\\1” (\\2) is not a time"),
    (r"^Es braucht einen Weg .*", "A displacement (elongation or strain) or a time column is needed"),
    (r"^Die Zeit läuft nicht vorwärts.*", "The time does not run forward – check the column or the order"),
    (r"^Der Weg ändert sich nicht.*", "The displacement does not change – check the elongation or strain"),
    (r"^Datensatzdatei unlesbar \((.*)\)$", "Dataset file unreadable (\\1)"), (r"^Keine Datensatzdatei des Zugversuchs$", "Not a dataset file of the tensile test"),
    (r"^Datensatzdatei: Spalten ungleich lang$", "Dataset file: columns of unequal length"),
    (r"^(.+): keine Zahl \((.*)\)$", "\\1: not a number (\\2)"), (r"^(.+): keine Zahl$", "\\1: not a number"),
    (r"^(.+) muss grösser als 0 sein$", "\\1 must be greater than 0"), (r"^(.+) muss eine positive Zahl sein$", "\\1 must be a positive number"),
    (r"^Kurve: Text oder Liste von Punkten erwartet$", "Curve: text or list of points expected"),
    (r"^Kurve: Punkt (.+) ist kein Zahlenpaar$", "Curve: point \\1 is not a pair of numbers"),
    (r"^Kurve: mindestens drei Punkte .*", "Curve: at least three points (strain in %, stress in MPa) needed"),
    (r"^Kurve: höchstens (\d+) Punkte$", "Curve: at most \\1 points"),
    (r"^Name: höchstens (\d+) Zeichen$", "Name: at most \\1 characters"), (r"^(.+) fehlt$", "\\1 is missing"),
    (r"^Rp0,2 ist grösser als Rm$", "Rp0.2 is greater than Rm"), (r"^Rm min ist grösser als Rm max$", "Rm min is greater than Rm max"),
    (r"^(.+): Name ist schon vergeben$", "\\1: name is already taken"),
    (r"^Keine Messunsicherheit eingestellt$", "No measurement uncertainty set"), (r"^Kennwert (.+) hat keine Unsicherheit$", "Value \\1 has no uncertainty"),
    (r"^Für einen Vergleichsbericht mindestens zwei Messungen laden\.$", "Load at least two measurements for a comparison report."),
    (r"^Messungen in Kraft und in Spannung lassen sich nicht in einem (Bericht|Bundle) vergleichen\..*",
     "Measurements in force and in stress cannot be compared in one \\1. Enter A₀ for all measurements or leave it empty for all."),
    (r"^Datei endet unerwartet$", "File ends unexpectedly"), (r"^ungueltige Stringlaenge$", "invalid string length"),
    (r"^unbekannter Primitivtyp (\d+)$", "unknown primitive type \\1"), (r"^Klassendefinition (.+) fehlt$", "class definition \\1 is missing"),
    (r"^unbekannter Record-Typ (\d+) an Position (\d+)$", "unknown record type \\1 at position \\2"),
    (r"^Wurzelobjekt nicht gefunden$", "Root object not found"), (r"^Kein IMADA\.SingleSaveData Objekt gefunden$", "No IMADA.SingleSaveData object found"),
    (r"^Formeln mit Fehlerwert: (.*)$", "Formulas with an error value: \\1"),
    (r"^Formel (.+) liefert (.+), App rechnet (.+)$", "Formula \\1 returns \\2, the app calculates \\3"),
    (r"^Lastspitzen (.+) liefert (.+), App(?::| rechnet) (.+)$", "Load peaks \\1 returns \\2, the app calculates \\3"),
]
_EC = [(re.compile(p, re.S), t) for p, t in ERRORS]
_TERMS = {"Bruchdehnung A": "Elongation A", "E-Modul": "Young's modulus E"}


def translate_error(text, lang: str = "en"):
    """English text for a message of the server (unchanged for lang != "en" or without a rule). Messages of the form
    "<name>: <message>" and lists joined with "; " are translated part by part."""
    if lang != "en" or not isinstance(text, str) or not text:
        return text
    for rx, tpl in _EC:
        m = rx.match(text)
        if m:
            out = rx.sub(lambda mm: mm.expand(tpl), text, count=1)
            if tpl.endswith(")") and rx.groups and re.search(r"\(\\\d\)$", tpl):     # the part in parentheses is a message itself
                g = m.group(rx.groups)
                out = out[:len(out) - len(g) - 1] + translate_error(g, lang) + ")"
            for de, en in _TERMS.items():
                out = out.replace(de, en)
            return out
    if "; " in text:
        parts = text.split("; ")
        done = [translate_error(p, lang) for p in parts]
        if done != parts:
            return "; ".join(done)
    m = re.match(r"^([^:]{1,90}): (.+)$", text, re.S)
    if m:
        rest = translate_error(m.group(2), lang)
        if rest != m.group(2):
            return f"{m.group(1)}: {rest}"
    return text


# Labels of the variables offered to own equations (analyse.equation_variables)
_L = [
    (r"^Dehngrenze Rp( \(scheinbar\))?$", "Proof strength Rp\\1"), (r"^Rt bei Gesamtdehnung( \(scheinbar\))?$", "Rt at total strain\\1"),
    (r"^Obere Streckgrenze( \(scheinbar\))?$", "Upper yield strength\\1"), (r"^Untere Streckgrenze( \(scheinbar\))?$", "Lower yield strength\\1"),
    (r"^Brucheinschnürung Z$", "Reduction of area Z"), (r"^Bruchdehnung aus Lu$", "Elongation after fracture from Lu"),
    (r"^Verfestigungsexponent n( \(scheinbar\))?$", "Strain hardening exponent n\\1"),
    (r"^r-Wert \(plastisches Dehnungsverhältnis\)$", "r value (plastic strain ratio)"),
    (r"^Maximalkraft$", "Maximum force"), (r"^Zeit bis zum Maximum \(ab Kraftanstieg\)$", "Time to the maximum (from the force rise)"),
    (r"^Zugfestigkeit$", "Tensile strength"), (r"^Kraft bei Fliessbeginn \(Schwelle, keine Rp0,2\)$", "Force at yield onset (threshold, not Rp0.2)"),
    (r"^Spannung bei Fliessbeginn \(Schwelle, keine Rp0,2\)$", "Stress at yield onset (threshold, not Rp0.2)"),
    (r"^Kraft vor dem Bruch$", "Force before fracture"), (r"^Spannung vor dem Bruch$", "Stress before fracture"),
    (r"^Abfall Maximum bis Bruch$", "Drop from maximum to fracture"), (r"^Haltezeit über der Halteschwelle.*", "Hold time above the hold threshold (contiguous around the maximum)"),
    (r"^Verhältnis Maximum/Fliessbeginn.*", "Ratio maximum/yield onset (threshold, not Rp0.2)"), (r"^Elastizitätsmodul \(scheinbar\)$", "Young's modulus (apparent)"),
    (r"^Ausgangsquerschnitt$", "Initial cross-section"), (r"^Messlänge$", "Gauge length"), (r"^Prüfgeschwindigkeit$", "Test speed"),
    (r"^Steigung des linearen Abschnitts$", "Slope of the linear section"), (r"^Gesamtdehnung bei Höchstkraft Agt$", "Total strain at maximum force Agt"),
    (r"^plastische Dehnung bei Höchstkraft Ag.*", "Plastic strain at maximum force Ag (Agt without the elastic part)"),
    (r"^Gesamtdehnung beim Bruch At.*", "Total strain at fracture At (under load)"), (r"^Bruchdehnung A \(At ohne.*", "Elongation after fracture A (At without the elastic part at fracture)"),
    (r"^Arbeit bis zum Bruch \(aus der gemessenen Verlängerung, ∫F dL\)$", "Work to fracture (from the measured extension, ∫F dL)"),
    (r"^Arbeit bis zum Bruch \(aus dem Traversenweg v·\(t − t0\)\)$", "Work to fracture (from the crosshead travel v·(t − t0))"),
    (r"^Arbeit bis zum Bruch (.*)$", "Work to fracture \\1"), (r"^\(aus der gemessenen Verlängerung, ∫F dL\)$", "(from the measured extension, ∫F dL)"),
    (r"^\(aus dem Traversenweg v·\(t − t0\)\)$", "(from the crosshead travel v·(t − t0))"),
    (r"^Anzahl Lastspitzen.*", "Number of load peaks (each followed by a load drop ≥ Δ)"), (r"^Kraft der Lastspitze (\d+)$", "Force of load peak \\1"),
    (r"^Spitzenlasten, (.+?): (a|b) \((.+)\)$", "Peak loads, \\1: \\2 (\\3)"), (r"^Spitzenlasten, (.+?): R²$", "Peak loads, \\1: R²"),
    (r"^Rm von (.+)$", "Rm of \\1"), (r"^Rp0,2 von (.+)$", "Rp0.2 of \\1"), (r"^Bruchdehnung von (.+)$", "Elongation after fracture of \\1"), (r"^E-Modul von (.+)$", "Young's modulus of \\1"),
    (r"^Gerade y = a \+ b·x$", "Line y = a + b·x"), (r"^Exponentialfunktion y = a·exp\(b·x\)$", "Exponential y = a·exp(b·x)"),
]
_LC = [(re.compile(p, re.S), t) for p, t in _L]


def translate_label(text: str, lang: str = "en") -> str:
    """English label of an equation variable (unchanged when no rule fits or lang is not en)."""
    if lang != "en" or not text:
        return text
    for rx, tpl in _LC:
        if rx.match(text):
            return rx.sub(lambda mm: mm.expand(tpl), text, count=1)
    return text