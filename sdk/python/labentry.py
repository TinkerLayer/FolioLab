"""Einträge der Bibliothek prüfen und vervollständigen, bevor sie gespeichert werden.

Alle Typen teilen: ``name``, ``name_en``, ``description``, ``tags``, ``links`` (Bezeichnung und URL), ``source`` (labcite)
und ``values``. ``values`` hat die Form ``{Schlüssel: [Zeile, ...]}``, eine Zeile ist ``{"v", "u", "T"?, "txt"?, "source"?}``.
Die erste Zeile ist der Hauptwert, weitere Zeilen sind zusätzliche Messungen. ``derived`` hält, was daraus berechnet wurde.

Die Felder, die bestehende Module lesen, bleiben erhalten: Zugversuch (``rm``, ``rp``, ``a_pct``, ``e_gpa``, ``cite``),
Messmittel (``parts``, ``params``, ``unit``), Gleichungen (``sym``, ``expr``, ``unit``, ``digits``).
"""
from __future__ import annotations

import math
import re

import labassist as A
import labcite

MAX_ROWS = 200
TEXT = {
    "substance": ("formula", "smiles", "molfile", "cas", "kind", "pubchem"),
    "material": ("family", "designation", "condition", "category", "basis", "value_type"),
    "equation": ("sym", "expr", "unit", "label"),
    "constant": ("sym", "unit"),
    "unit": ("symbol", "base"),
    "device": ("category", "manufacturer", "model", "serial", "unit", "cal_date", "cal_months", "cert", "note"),
    "phase": ("formula", "system", "spacegroup", "structure"),
    "irband": ("assignment", "group", "intensity"),
    "specimen": ("shape", "standard"),
    "corrclass": ("metal", "ref", "electrolyte", "passive", "breakdown", "transients"),
}
_LONG = {"molfile": 200000, "smiles": 4000, "basis": 300, "note": 600}
# Kind of the values of an own material (the calculation core reads it, see `labcalc.materials`): minimum, maximum,
# typical, mean. English names of older entries map to the same four.
VALUE_TYPES = {"typical": "typ", "minimum": "min", "maximum": "max", "average": "mean", "mittel": "mean", "mitte": "mean"}
VALUE_KINDS = ("typ", "min", "max", "mean")
# Every top-level key `clean` writes or removes on purpose. Anything else on a stored entry came from a newer version or
# another tool; `carry_unknown` keeps it when the entry is saved again.
_HANDLED = frozenset((
    "id", "modules", "origin", "curve", "rm_min", "rm_max", "params", "no_source", "ref", "name", "name_en", "description",
    "tags", "synonyms", "classes", "links", "source", "cite", "values", "derived", "conflicts", "composition", "cal",
    "M_check", "atoms", "parts", "group", "calibrated", "label", "digits", "names", "var_units", "ltype", "changed",
    "e_gpa", "rp", "rm", "a_pct", "note", "anywhere", "kind"))
DEVICE_CATEGORIES = ("force", "displacement", "length", "mass", "volume", "temperature", "spectrometer", "thermal",
                     "microscope", "diffractometer", "other")


class EntryError(ValueError):
    pass


def _rows(raw) -> list:
    """Ein Wert in jeder zulässigen Form als Zeilenliste."""
    if raw is None:
        return []
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        return [raw]
    return [{"v": raw}]


def _source(raw):
    if not raw:
        return None
    if isinstance(raw, str):
        return labcite.from_legacy(raw)
    rec = labcite.clean(raw)
    if not labcite.is_record(rec):
        return None
    bad = labcite.errors(rec)
    if bad:
        raise EntryError("Quelle: " + "; ".join(bad))
    return rec


def _values(ltype: str, raw: dict) -> dict:
    keys = {f["key"]: f for f in A.FIELDS.get(ltype, []) if not f.get("calc")}
    out = {}
    for k, val in (raw or {}).items():
        if k not in keys and ltype != "substance":
            continue
        rows = []
        for r in _rows(val)[:MAX_ROWS]:
            r = r if isinstance(r, dict) else {"v": r}
            try:
                num = A._number(r.get("v"))
            except ValueError:
                raise EntryError(f"{k}: „{r.get('v')}“ ist keine Zahl") from None
            if num is None:
                continue
            if not math.isfinite(num):
                raise EntryError(f"{k}: Wert ist nicht endlich")
            row = {"v": num, "u": str(r.get("u") if r.get("u") is not None else keys.get(k, {}).get("unit", ""))[:30]}
            if r.get("T") not in (None, ""):
                try:
                    row["T"] = float(A._number(r["T"]))
                except (TypeError, ValueError):
                    raise EntryError(f"{k}: Temperatur ist keine Zahl") from None
            for extra in ("txt", "method", "phase", "date", "value_type"):
                if r.get(extra):
                    row[extra] = str(r[extra])[:200]
            if r.get("est"):
                row["est"] = True
            src = _source(r.get("source"))
            if src:
                row["source"] = src
            if r.get("src"):
                row["src"] = str(r["src"])[:12]
            rows.append(row)
        if rows:
            out[k] = rows
    return out


def main_values(item: dict) -> dict:
    """Erste Zeile je Grösse, in der Form, die ``labassist.assist`` liest."""
    out = {}
    for k, rows in (item.get("values") or {}).items():
        rows = _rows(rows)
        if rows and isinstance(rows[0], dict) and rows[0].get("v") is not None:
            out[k] = {"v": rows[0]["v"], "u": rows[0].get("u")}
    return out


def _material_from_legacy(it: dict):
    """Ein früher im Zugversuch angelegter Werkstoff bekommt die gemeinsamen Felder."""
    vals = it.setdefault("values", {})
    for k, old, unit in (("E", "e_gpa", "GPa"), ("Rp", "rp", "MPa"), ("Rm", "rm", "MPa"), ("A", "a_pct", "%")):
        if k not in vals and it.get(old) not in (None, ""):
            vals[k] = [{"v": it[old], "u": unit}]
    if isinstance(it.get("cite"), dict) and it["cite"]:
        it["source"] = it["cite"]


def for_form(item: dict) -> dict:
    """Eintrag, wie ihn das Formular braucht: frühere Einträge der Module bekommen die gemeinsamen Felder."""
    it = dict(item)
    if it.get("ltype") == "material":
        _material_from_legacy(it)
    if it.get("ltype") == "substance" and it.get("note") and not it.get("description"):
        it["description"] = it["note"]                 # frühere Bemerkung aus dem Elementrechner
    if it.get("ltype") == "equation" and not it.get("name"):
        it["name"] = it.get("label") or it.get("sym") or ""
    if isinstance(it.get("source"), str):
        it["source"] = labcite.from_legacy(it["source"]) if it["source"].strip() else None
    if it.get("ltype") == "specimen":
        _refresh_specimen(it)
    return it


def _refresh_specimen(it: dict):
    """Derived values and contradictions of a stored specimen shape are recomputed when it is read. Entries saved before the
    tube cross-section was corrected (pi/4 d0^2 instead of pi t0 (d0 - t0)) show the right number at once, and a stored
    S0 that disagrees with d0 and t0 is flagged."""
    try:
        res = A.assist("specimen", main_values(it), {"shape": it.get("shape")})
    except ValueError:
        return
    it["derived"] = res["derived"]
    if res["conflicts"]:
        it["conflicts"] = res["conflicts"]
    else:
        it.pop("conflicts", None)


def merge_tensile(old: dict | None, row: dict) -> dict:
    """Änderung aus dem Zugversuch: Felder der Bibliothek bleiben, die vier Zugkennwerte folgen der Eingabe."""
    it = {**(old or {}), **row}
    vals = dict(it.get("values") or {})
    for k, key, unit in (("E", "e_gpa", "GPa"), ("Rp", "rp", "MPa"), ("Rm", "rm", "MPa"), ("A", "a_pct", "%")):
        rows = list(vals.get(k) or [])
        if row.get(key) in (None, ""):
            rows = rows[1:]
        else:
            rows = [{"v": float(row[key]), "u": unit}] + rows[1:]
        if rows:
            vals[k] = rows
        else:
            vals.pop(k, None)
    it["values"] = vals
    try:
        res = A.assist("material", main_values(it), {})
    except ValueError:
        return it
    it["derived"] = res["derived"]
    if res["conflicts"]:
        it["conflicts"] = res["conflicts"]
    else:
        it.pop("conflicts", None)
    return it


def merge_substance(old: dict | None, row: dict, form_keys=()) -> dict:
    """Änderung aus dem Elementrechner: Beschreibung, Links und Grössen, die sein Formular nicht kennt, bleiben erhalten."""
    it = {**(old or {}), **row}
    vals = dict(row.get("values") or {})
    for k, rows in ((old or {}).get("values") or {}).items():
        if k not in form_keys:
            vals[k] = rows
    it["values"] = vals
    if "note" in it:
        note = str(it.pop("note") or "").strip()
        if note:
            it["description"] = note
        else:
            it.pop("description", None)
    res = A.assist("substance", main_values(it), {k: it.get(k) for k in TEXT["substance"]})
    it["derived"] = res["derived"]
    for extra in ("conflicts", "composition", "M_check"):
        if res.get(extra):
            it[extra] = res[extra]
        else:
            it.pop(extra, None)
    return it


def substance_values(item: dict, keys) -> dict:
    """Werte eines Stoffs für die Stoffsammlung: in der Einheit des Feldes, mit Quelle, ergänzt um berechnete Grössen."""
    fields = {f["key"]: f for f in A.FIELDS["substance"]}
    src = item.get("source")
    out = {}
    for k, rows in (item.get("values") or {}).items():
        if k not in keys:
            continue
        new = []
        for r in _rows(rows):
            if not isinstance(r, dict) or r.get("v") is None:
                continue
            row = dict(r)
            unit = (fields.get(k) or {}).get("unit")
            if unit and r.get("u") and r["u"] != unit:
                conv, _ = A._read("substance", {k: {"v": r["v"], "u": r["u"]}})
                if k in conv:
                    row["v"], row["u"] = conv[k], unit
            if not row.get("source") and src:
                row["source"] = src
            new.append(row)
        if new:
            out[k] = new
    for k, d in (item.get("derived") or {}).items():
        if k in keys and k not in out:
            row = {"v": d["v"], "u": d.get("unit") or "", "T": 25.0 if k == "pka" else None, "txt": d.get("formula") or "",
                   "source": src, "src": "own"}
            if k != "pka":                            # Siedepunkt aus Antoine: Messwerte gehen vor
                row["est"], row["method"] = True, d.get("formula") or ""
            out[k] = [row]
    return out


def rows_of(fn, items) -> list:
    """Ein beschädigter Eintrag darf die übrigen nicht blockieren."""
    out = []
    for it in items:
        try:
            r = fn(it)
        except (ValueError, KeyError, TypeError):
            continue
        if r is not None:
            out.append(r)
    return out


def _known(ltype: str, item: dict, text: dict | None = None) -> dict:
    res = A.assist(ltype, main_values(item), text or {})
    return {**res["entered"], **{k: d["v"] for k, d in res["derived"].items()}}


def parse_atoms(text, lang: str = "de") -> list[dict]:
    """Atomlagen je Zeile: Element x y z [Besetzung]. Brüche wie 1/3 sind erlaubt."""
    from fractions import Fraction

    from labcalc import chem as C
    if isinstance(text, list):
        text = "\n".join(" ".join(str(a.get(k, "")) for k in ("el", "x", "y", "z", "occ")).strip() for a in text if isinstance(a, dict))
    out = []
    for no, line in enumerate(str(text or "").splitlines(), 1):
        p = line.replace(",", " ").replace(";", " ").split()
        if not p:
            continue
        msg = f"Atomlage, Zeile {no}" if lang == "de" else f"Atom site, line {no}"
        if len(p) not in (4, 5):
            raise EntryError(msg + (": Element x y z [Besetzung]" if lang == "de" else ": element x y z [occupancy]"))
        try:
            C.element_weight(p[0])
            nums = [float(Fraction(s)) for s in p[1:]]
        except (ValueError, ZeroDivisionError, C.ChemError) as e:
            raise EntryError(f"{msg}: {e}") from None
        if len(nums) == 4 and not 0 < nums[3] <= 1:
            raise EntryError(msg + (": Besetzung zwischen 0 und 1" if lang == "de" else ": occupancy between 0 and 1"))
        row = {"el": p[0], "x": nums[0], "y": nums[1], "z": nums[2]}
        if len(nums) == 4:
            row["occ"] = nums[3]
        out.append(row)
    return out[:500]


def phase_record(item: dict) -> dict | None:
    """Kristallphase im Format des Röntgenteils (Å). Ohne Zelle oder Atomlagen lässt sich kein Diagramm rechnen: None."""
    atoms = item.get("atoms") or []
    if not atoms:
        return None
    system = str(item.get("system") or "").lower()
    v = _known("phase", item, {"system": system})
    if "a" not in v:
        return None
    cell = {k: v[k] * 10 for k in ("a", "b", "c") if k in v}
    cell.update({k: v[k] for k in ("alpha", "beta", "gamma") if k in v})
    sg = str(item.get("spacegroup") or "").strip()
    cen = sg[0].upper() if sg and sg[0].upper() in "PIFCABR" else "P"
    if system == "trigonal" and abs(cell.get("gamma", 120) - 120) > 1e-6:     # rhomboedrische Achsen
        system, cen = "triclinic", "P" if cen == "R" else cen
    return {"id": f"own:{item['id']}", "name": item.get("name") or "", "name_en": item.get("name_en") or item.get("name") or "",
            "formula": item.get("formula") or "", "system": system or "triclinic", "spacegroup": sg, "cell": cell,
            "centring": cen, "atoms": atoms, "source": item.get("source"), "own": True}


IR_HALF_WIDTH = 10.0     # cm⁻¹: Suchfenster um eine einzelne Wellenzahl, wenn kein Bereich eingetragen ist


def irband_row(item: dict) -> tuple | None:
    """Zeile der Korrelationstabelle (id, von, bis, Stärke, Form, deutsch, englisch, Gruppe)."""
    v = _known("irband", item)
    lo, hi = v.get("low"), v.get("high")
    if lo is None or hi is None:
        if v.get("nu") is None:
            return None
        lo, hi = v["nu"] - IR_HALF_WIDTH, v["nu"] + IR_HALF_WIDTH
    inten = str(item.get("intensity") or "")
    tag = f" [{labcite.short(item['source'])}]" if item.get("source") else ""
    de = str(item.get("assignment") or item.get("name") or "")
    en = str(item.get("assignment") or item.get("name_en") or item.get("name") or "")
    return (f"own:{item['id']}", max(lo, hi), min(lo, hi), inten if inten in ("s", "m", "w") else "m",
            "br" if inten == "br" else "", de + tag, en + tag, str(item.get("group") or "Eigene"))


def specimen_shape(item: dict) -> dict:
    """Probenform im Format des Zugversuchs (data/specimens.json)."""
    v = _known("specimen", item, {"shape": item.get("shape")})
    s0 = v.get("S0")
    if item.get("shape") == "tube" and v.get("d0") and v.get("t0"):
        try:                                          # a tube's S0 never disagrees with its D and t
            s0 = A._tube_area(v["d0"], v["t0"])
        except ValueError:
            pass
    return {"name": item.get("name"), "b": v.get("b0"), "d": v.get("d0"), "L0": v.get("L0"), "h": v.get("a0"),
            "S0": s0, "wall": v.get("t0"),
            "l3": None, "l1": None, "b2": None,
            "r": None, "h_min": None, "h_max": None,
            "section": {"round": "rund", "flat": "rechteckig", "tube": "rohr"}.get(item.get("shape"), "rechteckig"),
            "note": str(item.get("description") or "")[:200], "norm": str(item.get("standard") or ""),
            "gruppe": "Eigene Probenformen", "werkstoffe": [], "own": True, "source": item.get("source")}


def _corr_pair(v: dict, key: str, shift: float = 0.0):
    lo, hi = v.get(key + "_lo"), v.get(key + "_hi")
    if lo is None and hi is None:
        return None
    if lo is None or hi is None:
        raise EntryError(f"{key}: von und bis angeben")
    return [lo + shift, hi + shift]


def corrclass_block(item: dict) -> tuple[str, dict]:
    """Electrolyte and signature windows of one own corrosion class (EC-13), in the input form of
    ``polarisation.validate_class``: potentials converted from the entry's reference electrode to SCE."""
    from labcalc import polarisation as PZ
    v = _known("corrclass", item)
    ref = str(item.get("ref") or "sce")
    shift = PZ.to_sce(0.0, ref)
    if shift is None:
        raise EntryError(f"unbekannte Bezugselektrode: {ref}")
    shift = float(shift)
    el = str(item.get("electrolyte") or "chloride")
    block = {"Ecorr": _corr_pair(v, "Ecorr", shift), "passive": str(item.get("passive") or "no"),
             "ipass": _corr_pair(v, "ipass"), "transients": str(item.get("transients") or "no"),
             "icorr": _corr_pair(v, "icorr")}
    block["Eb"] = "none" if item.get("breakdown") == "none" else _corr_pair(v, "Eb", shift)
    for k in ("ba", "bc"):
        p = _corr_pair(v, k)
        if p:
            block[k] = p
    return el, block


def corrclass_rows(items) -> list[dict]:
    """Own corrosion classes of the library, checked (``polarisation.validate_class``). Entries with the same name are
    one class with one block per electrolyte; a second entry for the same electrolyte and a damaged entry are skipped."""
    from labcalc import polarisation as PZ
    groups: dict[str, dict] = {}
    for it in items:
        try:
            el, block = corrclass_block(it)
        except (EntryError, ValueError, KeyError, TypeError):
            continue
        name = str(it.get("name") or "").strip()
        key = name.lower()
        if not key or not it.get("source"):
            continue
        g = groups.setdefault(key, {"id": "lib_" + str(it.get("id") or key), "de": name,
                                    "en": str(it.get("name_en") or name), "metal": it.get("metal") or None,
                                    "source": "", "_src": []})
        if el in g:
            continue
        g[el] = block
        cite = labcite.text(it["source"])
        if cite not in g["_src"]:
            g["_src"].append(cite)
    out = []
    for g in groups.values():
        g["source"] = "; ".join(g.pop("_src"))
        try:
            out.append(PZ.validate_class(g))
        except PZ.PolarisationError:
            continue
    return out


def _corrclass_check(out: dict, lang: str):
    from labcalc import polarisation as PZ
    if not out.get("source"):
        raise EntryError("Quelle der Fenster fehlt" if lang == "de" else "source of the windows missing")
    for k, opts in (("passive", ("yes", "no", "pits")), ("transients", ("typical", "rare", "no")),
                    ("breakdown", ("none",)), ("ref", tuple(PZ.references()))):
        if out.get(k) and out[k] not in opts:
            raise EntryError(f"{k}: {out[k]}")
    els = [e for e in PZ.signatures()["electrolytes"] if e != "other"]
    if out.get("electrolyte") and out["electrolyte"] not in els:
        raise EntryError(f"electrolyte: {out['electrolyte']}")
    el, block = corrclass_block(out)
    try:
        PZ.validate_class({"id": "x", "de": out["name"], "source": "x", el: block})
    except PZ.PolarisationError as e:
        raise EntryError(str(e)) from None


def _material_to_legacy(it: dict, known: dict):
    """Die Felder, die der Zugversuch liest."""
    for k, old in (("E", "e_gpa"), ("Rp", "rp"), ("Rm", "rm"), ("A", "a_pct")):
        if k in known:
            it[old] = known[k]
        else:
            it.pop(old, None)
    if it.get("source"):
        it["cite"] = it["source"]
    else:
        it.pop("cite", None)


def clean(ltype: str, raw: dict, lang: str = "de") -> dict:
    """Eintrag prüfen, berechnete Werte ergänzen. Löst EntryError mit einer Meldung für das Formular aus."""
    if ltype not in A.FIELDS:
        raise EntryError(f"unbekannter Typ: {ltype}")
    if not isinstance(raw, dict):
        raise EntryError("Eintrag fehlt")
    it = dict(raw)
    if ltype == "material":
        _material_from_legacy(it)
    out = {k: v for k, v in it.items() if k in ("id", "modules", "origin", "curve", "rm_min", "rm_max", "params", "no_source", "ref")}
    name = str(it.get("name") or it.get("label") or it.get("sym") or it.get("symbol") or "").strip()[:120]
    if not name:
        raise EntryError("Name fehlt" if lang == "de" else "name missing")
    out["name"] = name
    for k in ("name_en", "description"):
        v = str(it.get(k) or "").strip()[:4000]
        if v:
            out[k] = v
    for k in ("tags", "synonyms", "classes"):
        vals = [str(x).strip()[:60] for x in (it.get(k) or []) if str(x).strip()][:40]
        if vals:
            out[k] = vals
    links = []
    for x in (it.get("links") or [])[:20]:
        url = str((x or {}).get("url") or "").strip()
        if not url:
            continue
        if not labcite.safe_url(url):
            raise EntryError(f"Link: {url} muss mit http(s):// beginnen" if lang == "de" else f"Link: {url} must start with http(s)://")
        links.append({"label": str(x.get("label") or "")[:80], "url": url})
    if links:
        out["links"] = links
    for k in TEXT[ltype]:
        raw_v = str(it.get(k) or "")
        # Die erste Zeile eines Molfiles darf leer sein; sie gehört zum festen Kopf
        v = (raw_v.rstrip() if k == "molfile" else raw_v.strip())[: _LONG.get(k, 200)]
        if v:
            out[k] = v
    if out.get("value_type"):
        out["value_type"] = VALUE_TYPES.get(out["value_type"].lower(), out["value_type"])
    src = _source(it.get("source") or it.get("cite"))
    if src:
        out["source"] = src
    if ltype == "equation":
        return _equation(out, it, lang)
    if ltype == "unit":
        _unit(out, it, lang)
    out["values"] = _values(ltype, it.get("values"))
    if ltype == "constant":
        if "value" not in out["values"]:
            raise EntryError("Wert fehlt" if lang == "de" else "value missing")
        _check_unit(out.get("unit"), lang)
        _sym(out, lang)
    if ltype == "device":
        _device(out, it, lang)
    if ltype == "phase" and out.get("system") and out["system"].lower() not in A.SYSTEMS:
        raise EntryError(f"unbekanntes Kristallsystem: {out['system']}")
    if ltype == "phase":
        atoms = parse_atoms(it.get("atoms"), lang)
        if atoms:
            out["atoms"] = atoms
    res = A.assist(ltype, main_values(out), {k: out.get(k) for k in TEXT[ltype]})
    if res["errors"]:
        k, msg = next(iter(res["errors"].items()))
        raise EntryError(f"{k}: {msg}")
    out["derived"] = res["derived"]
    if res["conflicts"]:
        out["conflicts"] = res["conflicts"]
    else:
        out.pop("conflicts", None)
    for extra in ("composition", "cal", "M_check"):
        if extra in res:
            out[extra] = res[extra]
    if ltype == "material":
        _material_to_legacy(out, {**res["entered"], **{k: d["v"] for k, d in res["derived"].items()}})
    if ltype == "substance" and out.get("formula") and res.get("formula"):
        out["formula"] = str(it.get("formula")).strip()
    if ltype == "corrclass":
        _corrclass_check(out, lang)
    return out


def carry_unknown(ltype: str, old: dict | None, new: dict) -> dict:
    """Saving an entry again must not drop fields this version does not know (written by a newer version or another
    tool): they are copied from the stored entry `old` into `new`. Fields `clean` handles are not copied, so clearing a
    description or a source still works."""
    if not old:
        return new
    known = _HANDLED | set(TEXT.get(ltype, ()))
    for k, v in old.items():
        if k not in known and k not in new:
            new[k] = v
    return new


def _check_unit(unit, lang):
    if not unit:
        return
    from labcalc import units as U
    try:
        U.parse_unit(unit)
    except U.UnitError as e:
        import labmsg
        raise EntryError(labmsg.unit_en(str(e)) if lang == "en" else str(e)) from None


def _sym(out, lang):
    sym = out.get("sym") or ""
    if not sym:
        raise EntryError("Symbol fehlt" if lang == "de" else "symbol missing")
    from labcalc import formulas as FM
    from labcalc import units as U
    if sym in U.CUSTOM_CONSTANTS and sym.isidentifier():     # die eigene Konstante wird gerade bearbeitet
        return
    msg = FM.check_name(sym)
    if msg:
        raise EntryError(msg)


def _equation(out: dict, it: dict, lang: str) -> dict:
    from labcalc import formulas as FM
    chk = A.check_equation(out.get("expr", ""), out.get("sym", ""), out.get("unit", ""), lang)
    if not chk["ok"]:
        raise EntryError(chk["error"] or ("Gleichung nicht lesbar" if lang == "de" else "equation not readable"))
    if chk.get("sym") and not it.get("sym"):
        out["sym"] = chk["sym"]
    if chk.get("expr"):
        out["expr"] = chk["expr"]
    _sym(out, lang)
    if out["sym"] in chk["names"]:
        raise EntryError(f"{out['sym']} steht auf beiden Seiten" if lang == "de" else f"{out['sym']} is on both sides")
    out["label"] = out.get("label") or out["name"]
    try:
        out["digits"] = max(1, min(10, int(it.get("digits") or 4)))
    except (TypeError, ValueError):
        out["digits"] = 4
    out["names"] = chk["names"]
    units = {}
    for k, v in (it.get("var_units") or {}).items():         # Einheit, in der die Formel eine Grösse erwartet
        v = str(v or "").strip()[:30]
        if v and k in chk["names"]:
            _check_unit(v, lang)
            units[k] = v
    if units:
        out["var_units"] = units
    FM.clean_defs([out])
    return out


def _unit(out: dict, it: dict, lang: str):
    from labcalc import units as U
    sym, base = out.get("symbol") or "", out.get("base") or ""
    if not sym or not base:
        raise EntryError("Symbol und Basiseinheit fehlen" if lang == "de" else "symbol and base unit are required")
    if not re.fullmatch(r"[A-Za-zµ°%‰Å_]+", sym):
        raise EntryError("Symbol: nur Buchstaben" if lang == "de" else "symbol: letters only")
    _check_unit(base, lang)
    custom = sym in U_custom()
    if not custom:
        try:
            U.parse_unit(sym)
        except U.UnitError:
            pass
        else:
            raise EntryError(f"{sym} ist schon eine Einheit" if lang == "de" else f"{sym} is already a unit")


def U_custom() -> set:
    from labcalc import units as U
    return set(getattr(U, "CUSTOM_UNITS", {}))


def _device(out: dict, it: dict, lang: str):
    from labcalc import uncertainty as UN
    cat = out.get("category") or "other"
    out["category"] = cat if cat in DEVICE_CATEGORIES else "other"
    _check_unit(out.get("unit"), lang)
    parts = A.device_parts(main_values(out), out.get("unit", ""), lang)
    if not parts:
        parts = [p for p in (it.get("parts") or []) if isinstance(p, dict) and p.get("a")]
    if parts:
        chk = UN.check_own_instrument({"name": out["name"], "unit": out.get("unit", ""), "parts": parts,
                                       "params": out.get("params") or [], "source": out.get("source")})
        out["parts"], out["params"] = chk["parts"], chk["params"]
    else:
        out["parts"], out["params"] = [], []
    out["group"] = "own"
    out["calibrated"] = out.get("cal_date", "")
    if out.get("cal_date"):
        c = A.calibration_due(out["cal_date"], out.get("cal_months"))
        if c and c.get("error"):
            raise EntryError(c["error"])
