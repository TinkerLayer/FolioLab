"""Messunsicherheit in jedem Modulserver: gemeinsame Endpunkte ``/api/unc/<aktion>`` und eigene Messmittel der Suite.

Eigene Messmittel liegen für die ganze Suite in ``<suite>/messmittel.json`` (lesbar, von Hand editierbar, teilbar);
jedes Modul sieht dieselbe Liste. Die Rechnungen selbst stehen in ``labcalc.uncertainty``.

Aktionen:
    instruments                 → {"groups", "items"}  eingebaute Klassen (mit Quelle) und eigene
    own_save {item}             → gespeichertes Messmittel
    devices {category?}         → eigene Geräte für die Auswahl „Messgerät“ (mit Kopie für den Bericht)
    own_delete {id}             → {"ok"}
    own_export / own_import {data, replace}
    preview {value, unit, parts}→ Standardunsicherheit einer Eingabe (für das ±-Fenster)
    evaluate {expr, inputs, method | "all", corr, p, k, unit, label, name}
                                → Ergebnis eines Verfahrens oder aller vier (``compare``)
    methods                     → Verfahren mit Namen und Quellen
"""
from __future__ import annotations

from labcalc import uncertainty as UN
from labcalc.sources import REFS
from labproject import EnvError
import labassist as LA
import labdevice as LD
import labentry as LE
import lablib as LB

KIND = "folio-messmittel/1"


# Own constants with a standard uncertainty (library entry field `u`) are counted by `labcalc.uncertainty.evaluate` itself.
# These names stay importable from here.
own_constant_inputs = UN.own_constant_inputs

def store(envs) -> LB.View:
    """Eigene Geräte der Bibliothek; eine frühere ``messmittel.json`` wird einmal übernommen."""
    envs.ensure()
    root = envs.suite.root
    return LB.Library.at(root).view("device", legacy=root / "messmittel.json", kind=KIND, max_items=500)


def _load_own(envs) -> tuple[list[dict], str | None]:
    try:
        st = store(envs)
        items = [x for x in st.items() if x.get("parts")]
        errs = LB.sync_calc(st.lib)
        err = "; ".join(str(e) for e in errs) if errs else None
    except (OSError, ValueError, EnvError) as e:
        items, err = [], str(e)
    UN.set_own_instruments(items)
    return items, err


def load_own(envs) -> list[dict]:
    """Eigene Geräte, Einheiten und Konstanten für die Rechnung bekannt machen (vor jeder Auswertung aufrufen).
    Geräte ohne Genauigkeitsangabe stehen in der Bibliothek, tragen aber nichts zur Unsicherheit bei."""
    return _load_own(envs)[0]


def ensure_own(envs) -> str | None:
    """`load_own`, but the failure is returned: None when the suite's own instruments, units and constants are loaded,
    otherwise the error text (unreadable library, a bad own unit) for the page to show. One call replaces the six
    `try: own_instruments(...) except: pass` variants of the module servers; the instrument list is empty on failure."""
    return _load_own(envs)[1]


def method_settings(state_or_unc, *, strict: bool = True) -> dict:
    """Method, coverage probability and coverage factor from what the page sends: `{"method", "p", "k"}`.

    Accepts a module state that holds `unc_method` (or `unc`), or the settings dict itself. Unknown method gives "gum";
    an unreadable p gives the default 0.95; an empty or zero k gives None (k from p).
    strict=True (default): p outside 0.5 <= p < 1 or k <= 0 raises UncError, the same refusal `labcalc.uncertainty`
    gives later, so a wrong value is visible. strict=False: p is limited to 0.5..0.999 and a bad k becomes None
    (the behaviour of Zugversuch and Mikroskopie)."""
    d = state_or_unc if isinstance(state_or_unc, dict) else {}
    m = d.get("unc_method") if isinstance(d.get("unc_method"), dict) else d.get("unc") if isinstance(d.get("unc"), dict) else d
    method = m.get("method") if m.get("method") in UN.METHODS else "gum"
    try:
        p = float(m.get("p") or UN.P_DEFAULT)
    except (TypeError, ValueError):
        p = UN.P_DEFAULT
    try:
        k = float(m["k"]) if m.get("k") not in (None, "", 0) else None
    except (TypeError, ValueError, KeyError):
        k = None
    if strict:
        if p != p or not 0.5 <= p < 1:
            raise UN.UncError("Überdeckungswahrscheinlichkeit zwischen 50 und 99,9 %")
    else:
        p = UN.P_DEFAULT if p != p else min(max(p, 0.5), 0.999)
    if k is not None and not (k > 0 and k < float("inf")):
        if strict:
            raise UN.UncError("Erweiterungsfaktor k muss positiv sein")
        k = None
    return {"method": method, "p": p, "k": k}


def _save_own(st, it: dict) -> dict:
    """Änderung aus dem ±-Fenster: Felder der Bibliothek bleiben, von Hand geänderte Grenzen haben Vorrang."""
    old = st.get(str(it["id"])) if it.get("id") else None
    if not old:
        it.pop("id", None)
        it.setdefault("category", "other")
        return st.put(it)
    new = {**old, **it}
    if old.get("parts") != it.get("parts"):
        new["values"] = {k: v for k, v in (old.get("values") or {}).items() if k == "cap"}
        new.pop("derived", None)
    cal = LA.calibration_due(it.get("calibrated"), old.get("cal_months"))
    if cal and not cal.get("error"):
        new["cal_date"] = cal["date"]
    return st.put(new)


def device_from_file(x) -> dict | None:
    """A device from an exported file as a library entry, or None when it cannot be read.

    The library's own check keeps everything the Library form holds (manufacturer, model, serial, certificate, calibration
    date and interval, the entered values). A file from the old `messmittel.json` has only the uncertainty parts: those
    are checked as before and the fields it does have are kept."""
    if not isinstance(x, dict):
        return None
    x = {k: v for k, v in x.items() if k != "ltype"}
    if not x.get("cal_date") and x.get("calibrated"):
        x["cal_date"] = x["calibrated"]
    try:
        c = LE.clean("device", x)
    except (LE.EntryError, UN.UncError, ValueError):
        try:
            c = {**{k: v for k, v in x.items() if k in ("name", "category", "unit", "manufacturer", "model", "serial",
                                                          "cert", "cal_date", "cal_months", "note", "values", "source",
                                                          "description", "links", "tags")},
                 **UN.check_own_instrument(x)}
        except (UN.UncError, ValueError):
            return None
        c.setdefault("category", "other")
    c["id"] = x.get("id")
    return c


def methods(lang: str = "de") -> list[dict]:
    N = UN.NAMES.get(lang, UN.NAMES["de"])
    return [{"id": m, "name": N[m], "refs": [{"key": k, **REFS[k]} for k in UN.REF_KEYS[m] if k in REFS]}
            for m in UN.METHODS]


def route(envs, action: str, req: dict, lang: str | None = None):
    lang = lang or (req.get("lang") if req.get("lang") in ("de", "en") else "de")
    try:
        if action == "instruments":
            load_own(envs)
            d = UN._instr_data()
            items = UN.instruments(lang)
            for it in items:
                src = it.get("source")
                it["ref"] = {"key": src, **REFS[src]} if isinstance(src, str) and src in REFS else src
                if it.get("own"):
                    it["instr"] = LD.uncertainty_copy(it)
                    it["cal"] = LD.cal_state(it)
            return {"groups": [{"id": g, "name": n.get(lang, n["de"])} for g, n in d["groups"].items()],
                    "items": items, "methods": methods(lang)}
        if action == "methods":
            return {"methods": methods(lang)}
        if action == "own_save":
            it = UN.check_own_instrument(req.get("item") or {})
            saved = _save_own(store(envs), it)
            load_own(envs)
            return saved
        if action == "devices":
            return {"items": LD.listing(store(envs).items(), req.get("category"))}
        if action == "own_delete":
            ok = store(envs).delete(str(req.get("id") or ""))
            load_own(envs)
            return {"ok": ok}
        if action == "own_export":
            return store(envs).export()
        if action == "own_import":
            data = req.get("data")
            items = data.get("items") if isinstance(data, dict) else data
            clean = []
            for x in items or []:
                c = device_from_file(x)
                if c is not None:
                    clean.append(c)
            st = store(envs)
            if req.get("replace"):
                n = st.import_(clean, replace=True)
                info = dict(st.last_import)
            else:                                      # merge: an entry that is already there is not added a second time
                st._ready()
                mode = req.get("on_conflict") if req.get("on_conflict") in ("skip", "update", "both") else "skip"
                n = st.lib.import_(clean, "device", on_conflict=mode)
                info = dict(st.lib.last_import)
            load_own(envs)
            return {"imported": n, "updated": info.get("updated", 0), "unchanged": info.get("unchanged", 0),
                    "skipped": info.get("skipped", [])}
        if action == "preview":
            load_own(envs)
            return UN.standard_u({"parts": req.get("parts") or []}, req.get("value"), str(req.get("unit") or ""), lang)
        if action == "evaluate":
            load_own(envs)
            model = {"expr": str(req.get("expr") or "")}
            if not model["expr"]:
                raise UN.UncError("Modell (Ausdruck) fehlt")
            kw = dict(corr=req.get("corr"), p=req.get("p") or UN.P_DEFAULT, k=req.get("k") or None,
                      seed=int(req.get("seed") or 20261119), lang=lang, unit=str(req.get("unit") or ""),
                      label=str(req.get("label") or ""), name=str(req.get("name") or "y"))
            if (req.get("method") or "gum") == "all":
                return UN.compare(model, req.get("inputs") or [], **kw)
            return UN.evaluate(model, req.get("inputs") or [], req.get("method") or "gum", **kw)
    except UN.UncError as e:
        raise EnvError(str(e)) from None
    raise EnvError("unbekannte Aktion")
