"""Eigene Messgeräte in Auswertung und Bericht.

Ein Bericht speichert eine Kopie (``report_copy``) des gewählten Geräts. Damit bleibt er beim Aktualisieren gleich, auch
wenn das Gerät später geändert oder gelöscht wird. Die Seriennummer steht nie in dieser Kopie.

    rec = LD.clean_copy(req.get("device"))        # aus der Anfrage, geprüft
    text = LD.sentence(rec, "de")                 # „auf dem Gerät … (kalibriert am …)“
    keys = LD.cite(bundle, rec)                   # Literatureintrag des Geräts, falls eine Quelle angegeben ist
"""
from __future__ import annotations

import labassist as LA
import labcite

COPY_FIELDS = ("id", "name", "manufacturer", "model", "category", "unit", "cert", "cal_date", "cal_months")
_MAX = 200


def _plain(v) -> str:
    return str(v or "").strip()[:_MAX]


def cal_state(item: dict) -> dict | None:
    """Kalibrierstatus von heute aus (abgelaufen ist ein Hinweis, nie eine Sperre)."""
    d = item.get("cal_date") or item.get("calibrated")
    if not d:
        return None
    c = LA.calibration_due(d, item.get("cal_months"))
    return None if not c or c.get("error") else c


def uncertainty_copy(item: dict) -> dict:
    """Was die Unsicherheitsrechnung von einem Gerät braucht."""
    return {"name": item.get("name"), "unit": item.get("unit", ""), "parts": item.get("parts") or [],
            "params": item.get("params") or [], "source": item.get("source") if isinstance(item.get("source"), dict) else None}


def report_copy(item: dict) -> dict:
    """Kopie für den Bericht, ohne Seriennummer."""
    rec = {k: _plain(item.get(k)) for k in COPY_FIELDS if item.get(k) not in (None, "")}
    rec.update(uncertainty_copy(item))
    return rec


def listing(items: list[dict], category: str | None = None) -> list[dict]:
    rows = [x for x in items if not category or x.get("category") in (category, "other", None)]
    rows.sort(key=lambda x: (x.get("category") != category, str(x.get("name", "")).casefold()))
    return [{"id": x.get("id"), "name": x.get("name"), "category": x.get("category") or "other", "unit": x.get("unit", ""),
             "model": x.get("model", ""), "manufacturer": x.get("manufacturer", ""), "cal": cal_state(x), "copy": report_copy(x)}
            for x in rows]


def clean_copy(raw) -> dict | None:
    """Gerätekopie aus einer Anfrage prüfen. Unbrauchbares wird ignoriert."""
    if not isinstance(raw, dict) or not _plain(raw.get("name")):
        return None
    rec = {k: _plain(raw.get(k)) for k in COPY_FIELDS if raw.get(k) not in (None, "")}
    src = raw.get("source")
    if isinstance(src, dict) and labcite.is_record(src) and not labcite.errors(src):
        rec["source"] = labcite.clean(src)
    if isinstance(raw.get("parts"), list):
        rec["parts"] = [{"label": _plain(p.get("label")), "a": _plain(p.get("a")), "dist": _plain(p.get("dist")) or "rect"}
                        for p in raw["parts"][:8] if isinstance(p, dict) and p.get("a")]
    if isinstance(raw.get("params"), list):
        rec["params"] = [p for p in raw["params"][:6] if isinstance(p, dict)]
    return rec


def label(rec: dict) -> str:
    """„Hersteller Modell“, sonst der Name."""
    txt = " ".join(x for x in (rec.get("manufacturer"), rec.get("model")) if x)
    return txt or str(rec.get("name") or "")


def _tex(s: str) -> str:
    from labbundle import tex_escape
    return tex_escape(s)


def sentence(rec: dict | None, lang: str = "de", tex: bool = True) -> str:
    """Satzteil für die Methodik, z. B. „Gerät X (Kalibrierschein 12, kalibriert am 2026-01-15)“."""
    if not rec:
        return ""
    esc = _tex if tex else (lambda s: s)
    bits = []
    if rec.get("cert"):
        bits.append(("Kalibrierschein " if lang == "de" else "certificate ") + esc(rec["cert"]))
    if rec.get("cal_date"):
        bits.append(("kalibriert am " if lang == "de" else "calibrated on ") + esc(rec["cal_date"]))
    return esc(label(rec)) + (f" ({', '.join(bits)})" if bits else "")


def cite(bundle, rec: dict | None, prefix: str = "device") -> list[str]:
    """Quelle des Geräts (Datenblatt, Kalibrierschein) in die Literatur des Berichts."""
    if not rec or not isinstance(rec.get("source"), dict):
        return []
    key = labcite.key_for(prefix, rec["source"], label(rec))
    labcite.to_bib(bundle, key, rec["source"])
    return [key]
