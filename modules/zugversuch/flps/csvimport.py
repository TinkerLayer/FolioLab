"""Direkter Import einer Messdatei aus der Prüfmaschine (CSV/TSV/TXT) als Zugversuch.

Liest die Zahlentabelle mit dem gemeinsamen Leser (labtable), erkennt Trennzeichen, Dezimalzeichen, Kopfzeile und
Einheiten, und macht daraus einen Datensatz (labdataset) mit denselben Spaltenrollen wie der Weg über die
Datenaufbereitung. Danach läuft alles wie bei einem Datensatz (flps/dataset.py): Rollen, Masse, make_raw."""
from __future__ import annotations

import re

import numpy as np

import labdataset as DSET
import labtable as LT

MAX_BYTES = 60 << 20
_UNIT_IN_NAME = re.compile(r"^(.*?)\s*[\[(]\s*([^\])]+?)\s*[\])]\s*$")
# Einheiten, die die Einheitenrechnung nicht kennt oder anders schreibt
_UNIT_ALIASES = {"mpa": "MPa", "n/mm2": "MPa", "n/mm²": "MPa", "n/mm^2": "MPa", "kn": "kN", "n": "N", "mm": "mm", "s": "s",
                 "sec": "s", "min": "min", "%": "%", "µm": "µm", "um": "µm", "gpa": "GPa", "kgf": "kgf", "lbf": "lbf"}


def _name_unit(name: str, unit: str | None) -> tuple[str, str]:
    name = (name or "").strip()
    unit = (unit or "").strip()
    if not unit:
        m = _UNIT_IN_NAME.match(name)
        if m:
            name, unit = m.group(1).strip(), m.group(2).strip()
    return name, _UNIT_ALIASES.get(unit.lower(), unit)


def read(data: bytes, filename: str, sep=None, decimal=None) -> tuple[DSET.Dataset, dict]:
    """(Datensatz, Angaben zum Lesen): sep, dec_comma, Zeilen, Vorspann; ValueError mit lesbarem Text."""
    if len(data) > MAX_BYTES:
        raise ValueError(f"{filename}: Datei zu gross (höchstens {MAX_BYTES >> 20} MB)")
    text = LT.decode(data)
    rows, header, meta = LT.read_numeric_table(text, sep=sep, decimal=decimal)
    if len(rows) < 10 or not meta["ncol"] or meta["ncol"] < 2:
        raise ValueError(f"{filename}: keine Zahlentabelle mit mindestens zwei Spalten und 10 Zeilen gefunden")
    arr = np.array([r + [np.nan] * (meta["ncol"] - len(r)) if len(r) < meta["ncol"] else r[:meta["ncol"]] for r in rows],
                   dtype=float)
    units = meta.get("units") or []
    cols = []
    taken: list[str] = []
    for i in range(arr.shape[1]):
        nm, un = _name_unit((header[i] if header and i < len(header) else "") or f"Spalte {i + 1}",
                            units[i] if i < len(units) else "")
        if not nm:
            nm = f"Spalte {i + 1}"
        key = DSET.safe_key(nm, taken)
        taken.append(key)
        cols.append({"key": key, "name": nm, "unit": un, "values": arr[:, i]})
    title = re.sub(r"\.[A-Za-z0-9]{1,4}$", "", filename) or "Messung"
    ds = DSET.from_columns(title, cols, conditions=_conditions(meta.get("preamble") or []))
    info = {"sep": meta["sep"], "dec_comma": meta["dec_comma"], "sep_guessed": meta["sep_guessed"],
            "decimal_guessed": meta["decimal_guessed"], "rows": len(rows), "preamble": (meta.get("preamble") or [])[:8],
            "header": bool(header), "units": bool(units)}
    return ds, info


def _conditions(preamble: list[str]) -> dict:
    """Probenmasse aus dem Vorspann („Querschnitt: 20 mm²“, „Messlänge;50 mm“), soweit mit Einheit angegeben.
    Nur Vorschläge: die Oberfläche zeigt sie an, der Benutzer bestätigt sie."""
    out = {}
    pat = re.compile(r"^\s*([^:;=\t]+?)\s*[:;=\t]\s*([-+]?\d+(?:[.,]\d+)?)\s*([A-Za-zµ²/%²]+(?:/[A-Za-z]+)?)\s*$")
    for ln in preamble:
        m = pat.match(ln)
        if not m:
            continue
        try:
            val = float(m.group(2).replace(",", "."))
        except ValueError:
            continue
        out[m.group(1).strip()] = {"value": val, "unit": m.group(3)}
    return out
