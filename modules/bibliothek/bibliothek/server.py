"""Lokaler Server des Sammelfensters. Die Einträge liegen in ``<suite>/bibliothek.json`` (siehe ``lablib``)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import labassist as A
import labcite
import labdevice as LD
import labentry as LE
import lablib as LB
import labserve
from labcalc import materials as MT
from labcalc import substances as SB
from labcalc import uncertainty as UN
from labcalc.sources import REFS
from labproject import suite_root

from . import __version__

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
OCL_DIR = ROOT.parents[1] / "elementrechner" / "elementrechner" / "static" / "vendor" / "openchemlib"
DEVICE_CATEGORY = {"force": ("Kraft", "Force"), "displacement": ("Weg, Dehnung", "Displacement, strain"),
                   "length": ("Länge", "Length"), "mass": ("Masse", "Mass"), "volume": ("Volumen", "Volume"),
                   "temperature": ("Temperatur", "Temperature"), "spectrometer": ("Spektrometer", "Spectrometer"),
                   "thermal": ("Thermoanalyse", "Thermal analysis"), "microscope": ("Mikroskop", "Microscope"),
                   "diffractometer": ("Diffraktometer", "Diffractometer"), "other": ("Sonstiges", "Other")}
_GROUP_CATEGORY = {"laenge": "length", "masse": "mass", "volumen": "volume", "temperatur": "temperature",
                   "kraft": "force", "weg": "displacement"}
# The modules that read own equations (they open `lablib.view(..., "equation", <id>, ...)`). A scope on any other module
# would be stored and never used, so it is not offered.
EQUATION_MODULES = (("rechner", "Rechner", "Calculator"), ("zugversuch", "Zugversuch", "Tensile test"),
                    ("ftir", "FTIR", "FTIR"), ("tga", "TGA", "TGA"), ("mikroskopie", "Mikroskopie", "Microscopy"))
VALUE_KINDS = (("typ", "Typwert", "Typical"), ("min", "Mindestwert", "Minimum"), ("max", "Höchstwert", "Maximum"),
               ("mean", "Mittelwert", "Mean"))
MIME_JS = "text/javascript; charset=utf-8"


class State:
    def __init__(self, out_root: Path):
        self.out_root = Path(out_root)
        self.lib = LB.Library.at(suite_root(self.out_root))


STATE: State | None = None


def meta() -> dict:
    out = {"version": __version__, "types": [{"id": k, **v} for k, v in LB.TYPES.items()],
           "fields": A.FIELDS, "systems": list(A.SYSTEMS),
           "device_categories": [{"id": k, "de": v[0], "en": v[1]} for k, v in DEVICE_CATEGORY.items()],
           "material_families": [{"id": k, "de": v[0], "en": v[1]} for k, v in MT.CLASSES.items()],
           "equation_modules": [{"id": i, "de": d, "en": e} for i, d, e in EQUATION_MODULES],
           "value_kinds": [{"id": i, "de": d, "en": e} for i, d, e in VALUE_KINDS],
           "structure": (OCL_DIR / "openchemlib.js").is_file(), "error": None}
    from labcalc import polarisation as PZ                # own corrosion classes (EC-13): scales and electrolytes
    out["corr_refs"] = [{"id": k, "de": v["de"], "en": v["en"]} for k, v in PZ.references().items()]
    out["corr_electrolytes"] = [{"id": k, "de": v["de"], "en": v["en"]} for k, v in PZ.signatures()["electrolytes"].items()
                                if k != "other"]
    try:
        out["counts"] = STATE.lib.counts()
    except LB.LibraryError as e:                  # unreadable file: the page offers the backups
        out["counts"], out["error"] = {k: 0 for k in LB.TYPES}, str(e)
    out["backups"] = [{k: b[k] for k in ("name", "time", "size")} for b in STATE.lib.backups()]
    out["library_sync"] = None if out["error"] else LB.sync_status(STATE.out_root)
    return out


def _ref(key):
    if isinstance(key, dict):
        return {"short": labcite.short(key), "text": labcite.text(key)}
    if key in REFS:
        r = REFS[key]
        return {"key": key, "short": r.get("short") or labcite.short(r), "text": labcite.text(r)}
    return None


def standard_devices(lang: str) -> list[dict]:
    """Die eingebauten Klassen als Vorlagen. Ihre Grenzen stammen aus der genannten Norm, nicht von einem Hersteller."""
    d = UN._instr_data()
    out = []
    for it in d["instruments"]:
        nm = it.get("name")
        out.append({"id": it["id"], "name": (nm.get(lang) or nm.get("de")) if isinstance(nm, dict) else str(nm),
                    "category": _GROUP_CATEGORY.get(it.get("group"), "other"), "unit": it.get("unit", ""),
                    "group": d["groups"].get(it.get("group"), {}).get(lang, ""), "note": it.get("note", ""),
                    "params": it.get("params") or [], "parts": [
                        {"label": (p["label"].get(lang) or p["label"].get("de")) if isinstance(p.get("label"), dict)
                         else p.get("label", ""), "a": p["a"], "dist": p.get("dist", "rect")}
                        for p in it.get("parts") or []],
                    "source_key": it.get("source") if isinstance(it.get("source"), str) else None,
                    "source": labcite.clean(REFS[it["source"]]) if isinstance(it.get("source"), str) and it["source"] in REFS else None,
                    "ref": _ref(it.get("source"))})
    return out


def lookup(ltype: str, q: str, lang: str) -> list[dict]:
    """Gibt es das schon in der Sammlung? Nur zum Hinweis beim Anlegen."""
    q = (q or "").strip()
    if len(q) < 2:
        return []
    out = []
    if ltype == "substance":
        for m in SB.find(q, limit=5):
            names = (m.get("en"), m.get("de")) if lang == "en" else (m.get("de"), m.get("en"))
            out.append({"name": names[0] or names[1] or m.get("name"), "detail": m.get("formula") or "",
                        "key": m.get("key"), "own": bool(m.get("own"))})
    elif ltype == "material":
        for m in MT.search(q, limit=5, lang=lang):
            out.append({"name": m.get("name") or m.get("name_de") or "", "detail": m.get("familie") or m.get("klasse") or ""})
    return out


def _importer(lang: str):
    """Validation of one imported row: the same check as saving it in the form."""
    def check(x):
        return {**LE.clean(x["ltype"], x, lang), "ltype": x["ltype"]}
    return check


def _import_data(r: dict, lang: str):
    """The rows of an import request that have a known type, and the refusals for the others."""
    data = r.get("data")
    rows = data.get("items") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("Import: Liste von Einträgen erwartet" if lang == "de" else "Import: list of entries expected")
    ok, unknown = [], []
    for x in rows:
        if isinstance(x, dict) and x.get("ltype") in LB.TYPES:
            ok.append(x)
        else:
            unknown.append({"name": str(x.get("name") or "?") if isinstance(x, dict) else "?",
                            "reason": "unbekannter Typ" if lang == "de" else "unknown type"})
    return ok, unknown


_REASON_EN = {"ist schon vorhanden": "already there", "gleiches Symbol im selben Geltungsbereich": "same symbol in the same scope",
              "abgelehnt": "refused"}
KEPT = "ist schon vorhanden"          # lablib's reason for a changed entry that the user chose to keep as it is


def _skipped(rows: list[dict], lang: str = "de") -> list[dict]:
    return [{"name": s.get("name", ""), "reason": (_REASON_EN.get(s.get("reason"), s.get("reason", "")) if lang == "en"
                                                    else s.get("reason", ""))} for s in rows]


class Handler(labserve.ModuleHandler):
    server_version = "FolioBibliothek/0.2"
    module_id = "bibliothek"
    static_dir = STATIC
    errors = ((LB.LibraryError, 400), (LE.EntryError, 400))

    def get(self, path, query):
        if path == "/api/meta":
            return meta()
        if path.startswith("/vendor/openchemlib/"):
            f = (OCL_DIR / path.rsplit("/", 1)[1]).resolve()
            if f.parent == OCL_DIR.resolve() and f.is_file():
                return labserve.Raw(f.read_bytes(), labserve.MIME.get(f.suffix, "application/octet-stream"))
        return None

    def post(self, p, qs):
        if not p.startswith("/api/"):
            return None
        r = self.json()
        lang = r.get("lang") if r.get("lang") in ("de", "en") else "de"
        lib = STATE.lib
        if p == "/api/list":
            q = str(r.get("q") or "").casefold()
            rows = [LE.for_form(x) for x in lib.items(r.get("type") or None)]
            if q:
                rows = [x for x in rows if q in _search_text(x)]
            for x in rows:
                x.pop("molfile", None)
                if x.get("ltype") == "device":
                    x["cal"] = LD.cal_state(x)
            rows.sort(key=lambda x: str(x.get("name", "")).casefold())
            return {"items": rows, "counts": lib.counts(), "sync": LB.sync_status(STATE.out_root)}
        if p == "/api/get":
            x = lib.get(str(r.get("id") or ""))
            if x is None:
                raise labserve.HttpError(404, "Eintrag nicht gefunden" if lang == "de" else "Entry not found")
            return {"item": LE.for_form(x)}
        if p == "/api/assist":
            ltype, text = str(r.get("type") or ""), r.get("text") or {}
            res = A.assist(ltype, r.get("values") or {}, text)
            return {**res, "disclosure": A.disclosure(ltype, res, text, lang)}
        if p == "/api/check_equation":
            return A.check_equation(str(r.get("expr") or ""), str(r.get("sym") or ""), str(r.get("unit") or ""), lang)
        if p == "/api/lookup":
            return {"hits": lookup(str(r.get("type") or ""), str(r.get("q") or ""), lang)}
        if p == "/api/save":
            ltype = str(r.get("type") or "")
            old = lib.get(str(r["item"]["id"])) if isinstance(r.get("item"), dict) and r["item"].get("id") else None
            item = LE.carry_unknown(ltype, old if old and old.get("ltype") == ltype else None,
                                    LE.clean(ltype, r.get("item") or {}, lang))
            if ltype == "equation":
                same = [x for x in lib.items("equation") if x.get("sym") == item["sym"] and x.get("id") != item.get("id")
                        and set(x.get("modules") or ["*"]) & set(item.get("modules") or ["*"])]
                if same:
                    raise ValueError(f"{item['sym']} gibt es dort schon" if lang == "de" else f"{item['sym']} already exists there")
            saved = lib.put(ltype, item)
            return {"item": saved, "counts": lib.counts()}
        if p == "/api/delete":
            ok = lib.delete(str(r.get("id") or ""))
            return {"ok": ok, "counts": lib.counts()}
        if p == "/api/export":
            return lib.export(r.get("type") or None)
        if p == "/api/import_plan":
            rows, unknown = _import_data(r, lang)
            plan = lib.plan_import(rows, validate=_importer(lang))
            plan["skipped"] = _skipped(unknown + plan["skipped"], lang)
            return plan
        if p == "/api/import":
            # `on_conflict` is the choice for every changed entry, `choices` {row index of import_plan: choice} overrides it.
            # `mode` is the name the page used before; it still works.
            rows, unknown = _import_data(r, lang)
            given = r.get("on_conflict") or r.get("mode")
            mode = given if given in ("skip", "update", "both") else "skip"
            choices = r.get("choices") if isinstance(r.get("choices"), dict) else None
            lib.import_(rows, validate=_importer(lang), on_conflict=mode, choices=choices)
            info = lib.last_import
            kept = [s for s in info.get("skipped", []) if s.get("reason") == KEPT]        # changed entries the user kept as they were
            refused = [s for s in info.get("skipped", []) if s.get("reason") != KEPT]
            return {"imported": info.get("imported", 0), "updated": info.get("updated", 0),
                    "unchanged": info.get("unchanged", 0), "kept_both": info.get("kept_both", 0), "kept": len(kept),
                    "skipped": _skipped(unknown + refused, lang), "counts": lib.counts(),
                    "backups": [{k: b[k] for k in ("name", "time", "size")} for b in lib.backups()]}
        if p == "/api/backups":
            return {"backups": [{k: b[k] for k in ("name", "time", "size")} for b in lib.backups()]}
        if p == "/api/restore":
            n = lib.restore(str(r.get("name") or ""))
            return {"restored": n, "counts": lib.counts(),
                    "backups": [{k: b[k] for k in ("name", "time", "size")} for b in lib.backups()]}
        if p == "/api/standard":
            return {"devices": standard_devices(lang)}
        return None


def _search_text(x: dict) -> str:
    keys = ("name", "name_en", "formula", "cas", "sym", "symbol", "model", "manufacturer", "assignment", "designation",
            "condition", "description", "tags", "synonyms")
    parts = []
    for k in keys:
        v = x.get(k)
        if isinstance(v, list):
            parts += [str(i) for i in v]
        elif v:
            parts.append(str(v))
    return " ".join(parts).casefold()


def main(argv=None):
    global STATE
    ap = argparse.ArgumentParser(description="Bibliothek, lokale Oberfläche")
    labserve.add_cli(ap, default_port=8771, default_out=str(ROOT.parent / "Ausgaben"))
    a = ap.parse_args(argv)
    STATE = State(Path(a.out).resolve())
    return labserve.serve(Handler, port=a.port, name="Bibliothek", open_browser=not a.no_browser)


if __name__ == "__main__":
    sys.exit(main())
