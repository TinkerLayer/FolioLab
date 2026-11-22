"""English wording of the German messages of the microscopy module that reach the page.

The modules raise their errors in German (the language of the code base). The server answers every error with the German text in
`error` and the English text in `error_en` (also for errors inside a result, see `labmsg.annotate`); the page shows the one of its
language. A message without an entry here is shown in German in both languages: `tests/test_messages.py` checks that every message
raised in the package has an entry. The messages of the equation editor and of the source check come from `labmsg`.
"""
from __future__ import annotations

import labmsg

_RULES = [
    # analysis
    (r"Die Partikelanalyse braucht ein Binärbild\. Zuerst Binär ▸ Schwelle anwenden\.$",
     "The particle analysis needs a binary image. Apply Binary ▸ Threshold first."),
    (r"Die Korngrösse braucht ein Binärbild \(Korngrenzen bzw\. Körner\)\. Zuerst Binär ▸ Schwelle anwenden\.$",
     "The grain size needs a binary image (grain boundaries or grains). Apply Binary ▸ Threshold first."),
    # comparison
    (r"Bilder mit und ohne Massstab lassen sich nicht in einem Vergleich zusammenfassen(.*)$",
     r"Images with and without a scale cannot be combined in one comparison\1"),
    (r"Das Bild hat keinen Massstab – erst kalibrieren, dann vergleichen$", "The image has no scale: calibrate first, then compare"),
    (r"Kalibriereinheit „(.+)“ ist keine Länge$", r"Calibration unit “\1” is not a length"),
    (r"„(.+)“ \((.*)\) ist keine Länge$", r"“\1” (\2) is not a length"),
    (r"„(.+)“ hat nur (\d+) positive Werte; es braucht mindestens 3$", r"“\1” has only \2 positive values; at least 3 are needed"),
    (r"Zu viele Werte \((\d+)\); höchstens (\d+)$", r"Too many values (\1); at most \2"),
    # grain size
    (r"Die Korngrösse braucht ein Binärbild \(Graustufen\)\.$", "The grain size needs a binary image (grey levels)."),
    (r"Das Bild ist für Prüfkreise zu klein\.$", "The image is too small for test circles."),
    (r"Die Auswahl liegt ausserhalb des Bildes\.$", "The selection lies outside the image."),
    # image files
    (r"(.+): keine Bildebenen$", r"\1: no image planes"),
    (r"(.+): das Bild ist für die Sicherheitsgrenze von Pillow zu gross \(mehr als etwa 178 Megapixel\)\. Bitte verkleinern oder in Teilen öffnen\.$",
     r"\1: the image is too large for the safety limit of Pillow (more than about 178 megapixels). Please reduce it or open it in parts."),
    (r"(.+): kein lesbares Bild \(unterstützt: (.+)\)$", r"\1: not a readable image (supported: \2)"),
    (r"(.+): die Ebenen haben verschiedene Grössen \((\d+) Ebenen, nur (\d+) mit (\d+)×(\d+) px\)\. Bitte als einzelne Bilder öffnen\.$",
     r"\1: the planes have different sizes (\2 planes, only \3 with \4×\5 px). Please open them as single images."),
    (r"Keine Flächenauswahl: (.*)$", r"No area selection: \1"),
    # processing steps
    (r"Unbekannter Schritt: (.+)$", r"Unknown step: \1"),
    (r"„(.+)“ geht nur mit Graustufenbildern\. Zuerst Bild ▸ Typ ▸ 8-bit\.$", r"“\1” works only with grey-level images. Apply Image ▸ Type ▸ 8-bit first."),
    (r"„(.+)“ geht nur mit RGB-Bildern\.$", r"“\1” works only with RGB images."),
    (r"„(.+)“ geht nur mit Binärbildern\. Zuerst Binär ▸ Schwelle anwenden\.$", r"“\1” works only with binary images. Apply Binary ▸ Threshold first."),
    (r"Schritt (\d+) \((.+?)\): (.*)$", lambda m: f"Step {m[1]} ({m[2]}): {en(m[3])}"),
    # phases
    (r"Keine Phase definiert\.$", "No phase defined."),
    (r"Phase (.+): die obere Grenze liegt unter der unteren\.$", r"Phase \1: the upper limit is below the lower one."),
    (r"Raster: 1 bis (\d+) Punkte\.$", r"Grid: 1 to \1 points."),
    (r"Kein Rasterpunkt liegt in der Auswahl\.$", "No grid point lies in the selection."),
    (r"Phase (.+): untere und obere Grenze müssen Zahlen sein\.$", r"Phase \1: lower and upper limit must be numbers."),
    (r"Raster: Zeilen und Spalten müssen ganze Zahlen sein\.$", "Grid: rows and columns must be whole numbers."),
    # thresholds, uncertainty
    (r"Unbekannte Schwellenmethode: (.+)$", r"Unknown threshold method: \1"),
    (r"Schwellen gehen nur mit Graustufenbildern\.$", "Thresholds work only with grey-level images."),
    (r"n muss positiv sein$", "n must be positive"),
    (r"Keine Messunsicherheit eingestellt$", "No measurement uncertainty set"),
    (r"Kennwert (.+) hat keine Unsicherheit$", r"Quantity \1 has no uncertainty"),
    # server
    (r"Unbekannte Aktion$", "Unknown action"),
    (r"Kein Bild dieser Umgebung im Berichtsstand$", "No image of this environment in the report state"),
    (r"Bild nicht geladen$", "Image not loaded"),
    (r"Kein Bild gewählt\.$", "No image selected."),
    (r"Gleichung leer$", "Equation is empty"),
    (r"Quelldatei (.+) fehlt im Bundle$", r"Source file \1 is missing in the bundle"),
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
