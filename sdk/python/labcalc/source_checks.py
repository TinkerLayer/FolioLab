"""Prüfvermerke je Quelle: was wann an welchem Original verglichen wurde (``data/source_checks.json``).

Stufen (``level``):

* ``values``: alle von dieser Quelle getragenen Werte mit Wert, Einheit und Bedingungen am Original verglichen;
* ``partial``: ein Teil der Werte verglichen, je Eigenschaft in ``props``;
* ``accessible``: Katalogangaben beim Herausgeber bestätigt und die übernommenen Werte und Aussagen an frei zugänglichen
  Wiedergaben verglichen (Anwendungsnotizen, Artikel, Tabellen, die die Quelle nennen), wo das Original nicht frei
  zugänglich ist. Das Original selbst ist nicht eingesehen; ``against`` nennt die Wiedergaben. Diese Stufe nimmt die
  Kennzeichnung † weg (Entscheidung vom 2026-12-07), gilt im Kompendium aber nur als teilweise geprüft;
* ``biblio``: nur die bibliografischen Angaben im Katalog bestätigt. Das sagt nichts darüber, ob die Quelle den Wert
  enthält, und nimmt deshalb keine Kennzeichnung † weg;
* ``none``: das Original war nicht erreichbar; ``result`` und ``reason`` sagen warum.

Zustand einer Eigenschaft (``props``): ``match`` (Wert und Bedingungen stimmen), ``value`` (Wert stimmt, Bedingungen
auf der Seite nicht vollständig belegt), ``differs`` (das Original nennt einen anderen Wert, siehe ``differs``) und
``absent`` (steht nicht im Original).

Einzelne Aussagen (``seen``, Schlüssel ist die Kennung der Aussage): eine Quelle bleibt auf ihrer Stufe, auch wenn eine
einzelne Aussage am Original gesehen wurde. ``match`` heisst: genau diese Aussage steht an der Fundstelle ``locator``;
nur das nimmt bei dieser Aussage die Kennzeichnung † weg. ``part`` heisst: nur ein Teil der Aussage steht dort, † bleibt.
``differs`` heisst: das Original sagt etwas anderes, † bleibt. ``absent`` heisst: das Dokument wurde geöffnet und diese Aussage
oder dieser Wert steht nicht darin (``locator`` nennt Dokument und durchsuchte Seiten); † bleibt. Kein Eintrag heisst: nie geprüft.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "source_checks.json"
LEVELS = ("values", "partial", "accessible", "biblio", "none")
PROP_STATES = ("match", "value", "differs", "absent")
SEEN_STATES = ("match", "part", "differs", "absent")


@lru_cache(maxsize=1)
def checks() -> dict:
    if not DATA.is_file():
        return {}
    return json.loads(DATA.read_text("utf-8")).get("checks") or {}


def record(key: str | None) -> dict | None:
    return checks().get(str(key)) if key else None


def level(key: str | None) -> str:
    """Stufe der Prüfung, leer ohne Vermerk."""
    return (record(key) or {}).get("level", "")


def prop_state(key: str | None, prop: str) -> str | None:
    """Zustand einer Eigenschaft. ``None``: die Quelle führt keine Einzelwerte; was fehlt, gilt als nicht verglichen."""
    c = record(key)
    if not c or "props" not in c:
        return None
    return c["props"].get(prop, "absent")


def seen(key: str | None, statement: str | None) -> dict | None:
    """Vermerk zu einer einzelnen Aussage: Zustand, Fundstelle, Vergleichsstelle, Datum; ``None`` ohne Vermerk."""
    c = record(key)
    return (c.get("seen") or {}).get(str(statement)) if c and statement else None


def statement_state(key: str | None, statement: str | None) -> str | None:
    """``match``, ``part``, ``differs`` oder ``None``, wenn diese Aussage nicht einzeln am Original gesehen wurde."""
    s = seen(key, statement)
    return s.get("state") if s else None


_LV = {"values": ("Werte am Original verglichen", "Values compared with the original"),
       "partial": ("Teilweise am Original verglichen", "Partly compared with the original"),
       "accessible": ("Katalogangaben bestätigt, Werte an frei zugänglichen Wiedergaben verglichen, Original nicht eingesehen",
                      "Catalogue details confirmed, values compared with accessible reproductions, original not read"),
       "biblio": ("Bibliografische Angaben bestätigt, Inhalt nicht verglichen", "Bibliographic details confirmed, content not compared"),
       "none": ("Original nicht erreicht", "Original not reached")}


def summary(key: str | None, lang: str = "de") -> str:
    """Ein Satz zum Prüfstand für die Quellenliste; leer ohne Vermerk."""
    c = record(key)
    if not c:
        return ""
    i = 1 if lang == "en" else 0
    hits = [s for s in (c.get("seen") or {}).values() if s.get("state") == "match"]
    label = _LV[c["level"]][i]
    if hits and c["level"] == "biblio":
        label = ("Bibliografische Angaben bestätigt, Inhalt nur bei einzelnen Aussagen verglichen",
                 "Bibliographic details confirmed, content compared for single statements only")[i]
    if (c.get("seen") or {}) and c["level"] == "none":
        label = ("Dokument geöffnet, nur einzelne Aussagen verglichen", "Document opened, single statements compared only")[i]
    parts = [label + (f" ({c['against']}, {c['date']})" if c.get("against") else f" ({c['date']})")]
    if hits:
        where = ", ".join(dict.fromkeys(str(s.get("locator") or "") for s in hits if s.get("locator")))
        parts.append((f"{len(hits)} einzelne Aussage(n) am Original gesehen" if i == 0 else f"{len(hits)} individual statement(s) seen in the original")
                     + (f": {where}" if where else ""))
    nab = sum(1 for s in (c.get("seen") or {}).values() if s.get("state") == "absent")
    if nab:
        parts.append(f"{nab} Aussage(n) im geöffneten Dokument nicht gefunden" if i == 0 else f"{nab} statement(s) not found in the opened document")
    if c.get("withdrawn"):
        parts.append("Zitierte Ausgabe zurückgezogen" if i == 0 else "Cited edition withdrawn")
    if c.get("current"):
        parts.append(("Aktuell: " if i == 0 else "Current: ") + c["current"])
    for d in c.get("differs") or []:
        parts.append(("Original: " if i == 0 else "Original: ") + f"{d['prop']} {d['original']} ({'hier' if i == 0 else 'here'} {d['ours']})")
    return "; ".join(parts) + "."
