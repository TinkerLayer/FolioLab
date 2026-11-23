"""German and English text of everything this module tells the user.

Errors are raised with both wordings: ``raise DiagError("deutsch", "english")``. The server answers with `error` (German)
and `error_en` (see `labmsg.annotate`). Warnings are collected in `Notes`, each with both languages. Messages that come
from the SDK (`labcalc.expr`, the source check) get their English wording from `labmsg.shared_en`, those of the shares and
environments from the few rules below.
"""
from __future__ import annotations

from collections import OrderedDict

import labmsg

_PAIRS: "OrderedDict[str, str]" = OrderedDict()
_MAX_PAIRS = 4000

_SDK = labmsg.Rules([
    (r"Freigabe nicht gefunden$", "Share not found"),
    (r"Freigabe nicht mehr vorhanden$", "The share no longer exists"),
    (r"Diese Freigabe ist nicht für dieses Modul bestimmt$", "This share is not meant for this module"),
    (r"Diese Freigabe ist kein Datensatz$", "This share is not a dataset"),
    (r"Version (\d+) nicht gefunden$", r"Version \1 not found"),
    (r"Version (\d+) wurde am (.+) gelöscht$", r"Version \1 was deleted on \2"),
    (r"Datensatz: (.+) fehlt$", r"Dataset: \1 is missing"),
    (r"Datensatz unlesbar: (.*)$", r"Dataset not readable: \1"),
    (r"Datensatz passt nicht zur Prüfsumme der Freigabe$", "The dataset does not match the checksum of the share"),
    (r"Markierungen passen nicht zur Prüfsumme der Freigabe$", "The flags do not match the checksum of the share"),
    (r"Datensatz nicht verfügbar$", "Dataset not available"),
    (r"Datensatz zu gross zum Teilen \((.+) MB\)$", r"Dataset too large to share (\1 MB)"),
    (r"Nur das erzeugende Modul darf eine neue Version veröffentlichen$",
     "Only the module that made it may publish a new version"),
    (r"Spaltenschlüssel „(.+)“ ungültig \(Buchstaben, Ziffern, _; max\. 40\)$",
     r"Column key “\1” is invalid (letters, digits, _; at most 40)"),
    (r"Spalte „(.+)“: (.*)$", r"Column “\1”: \2"),
    (r"Datensatz ohne Spalten$", "Dataset without columns"),
    (r"Zu viele Spalten \((.+)\)$", r"Too many columns (\1)"),
    (r"Unbekannte Umgebung$", "Unknown environment"),
    (r"unbekannte Umgebungsaktion$", "Unknown environment action"),
    (r"Seitenzustand zu gross zum Speichern$", "The page state is too large to save"),
    (r"nicht gefunden$", "not found"),
    (r"Anfrage ist zu gross$", "The request is too large"),
    (r"Datei ist zu gross$", "The file is too large"),
    (r"Fremde Herkunft abgelehnt$", "Foreign origin refused"),
    (r"Fremder Host abgelehnt$", "Foreign host refused"),
], fallback=labmsg.shared_en)


def _remember(de: str, en_text: str) -> None:
    _PAIRS[de] = en_text
    _PAIRS.move_to_end(de)
    while len(_PAIRS) > _MAX_PAIRS:
        _PAIRS.popitem(last=False)


class DiagError(ValueError):
    """An error the user can act on, in both languages. A ValueError, so labserve answers 400."""

    def __init__(self, de: str, en_text: str | None = None):
        super().__init__(de)
        self.de = de
        self.en = en_text if en_text is not None else _SDK.en(de)
        _remember(de, self.en)


class FormulaError(DiagError):
    """A formula that cannot be read or evaluated."""


class ScriptError(DiagError):
    """A script that was refused or failed."""


def en(text) -> str:
    """English wording of a message of this module or of the SDK; the text itself when none is known."""
    s = str(text)
    hit = _PAIRS.get(s)
    return hit if hit is not None else _SDK.en(s)


def annotate(obj):
    """The answer with `error_en` next to every `error` (labmsg.annotate)."""
    return labmsg.annotate(obj, en)


class Notes:
    """Warnings of one request: what was left out or changed, in both languages, without repeats."""

    def __init__(self):
        self.items: list[dict] = []

    def add(self, de: str, en_text: str, where: str = "") -> None:
        rec = {"de": de, "en": en_text}
        if where:
            rec["where"] = str(where)
        if rec not in self.items and len(self.items) < 60:
            self.items.append(rec)

    def extend(self, other) -> None:
        for r in (other.items if isinstance(other, Notes) else other or []):
            self.add(r.get("de", ""), r.get("en", ""), r.get("where", ""))

    def texts(self, lang: str = "de") -> list[str]:
        return [r["en" if lang == "en" else "de"] for r in self.items]

    def __bool__(self) -> bool:
        return bool(self.items)
