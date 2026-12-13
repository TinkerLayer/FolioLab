"""Lokale Oberfläche des Elementrechners.

Läuft nur auf 127.0.0.1. Das Netz wird nur auf ausdrücklichen Knopfdruck benutzt (Name eines gezeichneten Moleküls
bei PubChem nachschlagen; gesendet wird nur die Struktur). Geschrieben wird nur in die eigenen Stoffe
(<ausgaben>/eigene_stoffe.json). Datensätze anderer Module (DP-12, /api/dataset) werden nur gelesen.

Start:  python -m elementrechner.server  [--port 8769] [--out Ausgaben] [--no-browser]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import labcite
import labserve
from labcalc import chem as C
from labcalc import expr as _E  # noqa: F401 - meldet M(), pKa() … und den Namensauflöser an
from labcalc import substances as S
import labentry as LE
import lablib

from . import __version__
from . import analysis as AN
from . import ptable as PT
from .refs import REFS

STATIC = Path(__file__).resolve().parent / "static"
ROOT = Path(__file__).resolve().parents[1]
MAX_BODY = 20 * 1024 * 1024


class State:
    def __init__(self, out_root: Path):
        self.out_root = out_root
        self.own = lablib.view(out_root, "substance", "elementrechner", out_root / "eigene_stoffe.json", "folio-stoffe/1")
        self._rows, self._rows_at, self._seen = {}, object(), object()
        S.set_user_store(self.own_records)
        from labproject import ModuleEnvs
        self.envs = ModuleEnvs(out_root, "elementrechner")   # A2: Arbeitsstand je Umgebung, keine Dateien

    def own_records(self) -> dict:
        """Eigene Stoffe im Format der Sammlung, Schlüssel „own:<id>“. Die Sammlung fragt oft: nur nach Änderungen neu lesen."""
        self.own._ready()
        self.own.lib._read()
        if self._rows_at == self.own.lib._stamp:
            return dict(self._rows)
        out = lablib.substance_records(self.own.lib)          # the same records lablib.sync_calc registers for every module
        self._rows, self._rows_at = out, self.own.lib._stamp
        return dict(out)

    def refresh(self):
        """Änderungen aus dem Sammelfenster (anderer Prozess) übernehmen: Namensindex, Einheiten, Konstanten."""
        try:
            lablib.sync(self.out_root)
            self.own._ready()
            self.own.lib._read()
        except lablib.LibraryError:
            return
        if self._seen != self.own.lib._stamp:
            self._seen = self.own.lib._stamp
            S.set_user_store(self.own_records)


THERMO_KEYS = ("dfH", "dfG", "S0", "Cp")   # kJ/mol, kJ/mol, J/(mol·K), J/(mol·K) bei 298,15 K
VALUE_KEYS = frozenset(S.PROPS) | {"pka", *THERMO_KEYS}
OWN_KEYS = {"id", "name", "name_en", "formula", "smiles", "molfile", "cas", "kind", "classes", "synonyms", "note",
            "source", "values", "ref"}


def own_clean(item: dict) -> dict:
    """Eigenen Stoff prüfen: Name Pflicht; Formel (falls angegeben) muss lesbar sein; Werte mit Quelle."""
    it = {k: v for k, v in (item or {}).items() if k in OWN_KEYS}
    it["name"] = str(it.get("name") or "").strip()[:120]
    if not it["name"]:
        raise ValueError("Name fehlt")
    if it.get("formula"):
        it["formula"] = str(it["formula"]).strip()[:120]
        C.parse_species(it["formula"])
    if it.get("smiles") and len(str(it["smiles"])) > 4000:
        raise ValueError("SMILES zu lang")
    vals = {}
    for k, lst in (it.get("values") or {}).items():
        if k not in S.PROPS and k not in ("pka",) + THERMO_KEYS:
            continue
        out = []
        for v in lst or []:
            try:
                num = float(v["v"])
            except (KeyError, TypeError, ValueError):
                continue
            src = v.get("source") if isinstance(v.get("source"), dict) else None
            row = {"v": num, "u": str(v.get("u") or ""), "T": float(v["T"]) if v.get("T") not in (None, "") else None,
                   "txt": str(v.get("txt") or "")[:200], "source": src, "src": "own"}
            if v.get("est"):                           # Schätzwert aus dem Moleküldesigner (Verfahren in "method")
                row["est"] = True
                row["method"] = str(v.get("method") or "")[:120]
            if k in THERMO_KEYS:                       # Bildungsgrössen gelten für eine Phase (cr, l, g, aq)
                ph = str(v.get("phase") or "").strip()
                row["phase"] = ph if ph in ("cr", "l", "g", "aq", "s") else ""
            out.append(row)
        if out:
            vals[k] = out
    it["values"] = vals
    return it


STATE: State | None = None


def own_put(it: dict) -> dict:
    """Speichern, ohne die Angaben zu verlieren, die nur das Sammelfenster kennt (Beschreibung, Links, Ka, Antoine …)."""
    old = STATE.own.get(str(it["id"])) if it.get("id") else None
    return STATE.own.put(LE.merge_substance(old, it, VALUE_KEYS))


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if hasattr(o, "numerator") and hasattr(o, "denominator") and not isinstance(o, (int, bool)):
        return float(o)
    return o


def meta_payload() -> dict:
    try:
        aw = C.atomic_weights()
    except C.ChemError as e:                    # Daten noch nicht eingespielt: Seite zeigt den Hinweis
        aw = {"_missing": str(e)}
    els = []
    for d in PT.table():
        w = aw.get(d["symbol"]) or {}
        els.append({**d, "Ar": w.get("value"), "Ar_text": w.get("text"), "mass_number": w.get("mass_number")})
    return {"version": __version__, "elements": els, "refs": {k: {"short": v.get("short") or labcite.short(v), "text": labcite.text(v)}
                                                               for k, v in REFS.items()},
            "atomic_weights_source": aw.get("_source"), "data_missing": aw.get("_missing"),
            "library_sync": lablib.sync_status(STATE.out_root) if STATE is not None else None}


def unit_fit(a: str, b: str) -> dict:
    """Passt ein Wert in Einheit a unverändert in ein Feld mit Einheit b? known=False: Einheit nicht lesbar."""
    from labcalc import units as U
    try:
        fa, _, oa = U.parse_unit(a)
        fb, _, ob = U.parse_unit(b)
    except U.UnitError:
        return {"known": False}
    fits = U.compatible(a, b)
    return {"known": True, "compatible": fits, "same": fits and math.isclose(fa, fb, rel_tol=1e-12) and oa == ob}


class Handler(labserve.ModuleHandler):
    server_version = "FolioElementrechner/1.0"
    module_id = "elementrechner"
    static_dir = STATIC
    drop_private = True                      # keys starting with "_" are internal fields
    max_json = MAX_BODY

    def before(self, method, path, query):
        if method == "POST":
            STATE.refresh()

    def get(self, p, query):
        if p == "/api/meta":
            return meta_payload()
        return None

    def post(self, p, query):
        return self._route(p)

    def _route(self, p):
        if p.startswith("/api/env/"):
            return STATE.envs.route(p.rsplit("/", 1)[1], self.json(), list)
        if p.startswith("/api/unc/"):                  # Runde U: Messmittel, ±-Vorschau, Verfahren (labunc)
            import labunc
            return (labunc.route(STATE.envs, p.rsplit("/", 1)[1], self.json()))
        if p == "/api/uncer":                          # Runde U: „Verfahren vergleichen“ für ein Ergebnis des Moduls
            import labunc
            from labcalc import uncertainty as UNC
            from . import uncert as UC
            r = self.json()
            labunc.load_own(STATE.envs)
            try:
                return (UC.compare(str(r.get("where") or ""), r.get("req") or {}, str(r.get("name") or ""),
                                             r.get("lang") if r.get("lang") in ("de", "en") else "de"))
            except UNC.UncError as e:
                raise labserve.HttpError(400, str(e)) from None
        if p == "/api/run" or p.startswith("/api/prep/") or p in ("/api/species", "/api/ph", "/api/assay"):
            try:                                        # eigene Messmittel der Suite für ±-Angaben mit Messmittel
                import labunc
                labunc.load_own(STATE.envs)
            except Exception:  # noqa: BLE001 – ohne Projekt: nur eingebaute Messmittel
                pass
        if p == "/api/unit_fit":                       # Indexwert in ein Eingabefeld: gleiche Einheit? (nie still umrechnen)
            r = self.json()
            return (unit_fit(str(r.get("a") or ""), str(r.get("b") or "")))
        if p.startswith("/api/index/"):                # A7: Projektindex
            import labindex
            return (labindex.route(STATE.envs, "elementrechner", __version__, p.rsplit("/", 1)[1], self.json()))
        if p.startswith("/api/prov/"):                 # A8: Herkunftskette, Abhängigkeiten
            import labprov
            return (labprov.route(STATE.envs, p.rsplit("/", 1)[1], self.json()))
        if p.startswith("/api/share/"):                # A3: geteilte TGA-Stufen (nur lesen; Kopie liegt im Seitenzustand)
            from . import shared as SH
            req, act = self.json(), p.rsplit("/", 1)[1]
            if act == "list":
                return ({"shares": SH.list_shares(STATE.envs, req.get("kind") or SH.KIND)})
            if act == "board":                         # UI-11: Kästen der Übersicht
                return (SH.board_shares(STATE.envs))
            if act == "ir":                            # A6: Struktur gegen geteilte FTIR-Banden
                env = req.get("envelope") or SH.get_share(STATE.envs, req.get("id") or "", req.get("version"))
                return (SH.compare_ir(env, req.get("smiles") or ""))
            if act == "get":
                return (SH.get_share(STATE.envs, req.get("id") or "", req.get("version")))
            if act == "values":
                return (SH.publish_values(STATE.envs, req.get("items") or [], __version__))
            if act == "envvalues":                     # UI-15: Werte an andere Umgebungen
                return (SH.publish_env_values(STATE.envs, str(req.get("env") or ""), req.get("items") or [], __version__))
            if act == "resolve":
                return (SH.resolve(STATE.envs, req.get("binding") or {}))
            if act == "compare":
                env = req.get("envelope") or SH.get_share(STATE.envs, req.get("id") or "", req.get("version"))
                return ({"rows": SH.compare(env, req.get("rows") or [])})
            if act == "theory":
                return (SH.theoretical_loss(req.get("equation") or "", req.get("basis") or ""))
            raise labserve.HttpError(404, "unbekannt")
        if p == "/api/dataset":                        # DP-12: Messreihen aus einem Datensatz der Datenaufbereitung
            from . import datasets as DSET
            return (DSET.route(STATE.envs, self.json()))
        if p == "/api/run":
            return (AN.run(self.json().get("state") or {}))
        if p == "/api/chain":                          # UI-12: Reaktionskette einer Umgebung
            from . import chain as CH
            r = self.json()
            return (CH.analyse(r.get("steps") or [], r.get("feeds") or {}, r.get("target") or None))
        if p == "/api/species":
            r = self.json()
            card = AN.species_card(r.get("formula") or "")
            if isinstance(r.get("unc"), dict) and card.get("molar_mass"):   # Runde U: M ± U (Possolo et al. 2018)
                from . import uncert as UC
                try:
                    card["M_unc"] = UC.molar_mass(r.get("formula") or "", r["unc"], r.get("lang") or "de")
                except (C.ChemError, ValueError) as e:
                    card["M_unc"] = {"error": str(e)}
            return (card)
        if p == "/api/element":
            info = C.element_info(self.json().get("symbol") or "")
            if info.get("Z"):                                             # ER-X02: alle Ionisierungsenergien (NIST ASD)
                from labcalc import ionization as IO
                info["ie_series"] = IO.series(info["Z"])
                from labcalc import radii as RA
                info["radii"] = RA.for_element(info.get("symbol") or "")
            return (info)
        if p in ("/api/bundle", "/api/bundle/rebuild"):
            from . import bundle as B
            req = self.json()
            if p.endswith("rebuild"):
                src = (req.get("source") or {}).get("request") or {}
                req = {**src, **{k: v for k, v in req.items() if k != "source"}}
            return (B.build(req, lang=req.get("lang") or "de"))
        if p == "/api/search":
            r = self.json()
            return ({"hits": S.find(str(r.get("q") or ""), int(r.get("limit") or 60), r.get("cls") or None),
                               "classes": S.collection().get("classes", []) + ["Eigene Stoffe | Own substances"]})
        if p == "/api/substance":
            r = self.json()
            key = r.get("key") or S.resolve(str(r.get("q") or ""))
            m = S.get(key) if key else None
            if not m and r.get("q"):                          # an ion on its own is not a compound of the collection
                from labcalc import ions as IONS
                ion = IONS.find(str(r["q"]))
                if ion:
                    return {"ion": ion}
            if not m:
                raise LookupError(f"„{r.get('q') or key}“ ist nicht in der Sammlung")
            out = {"substance": m, "props": S.properties(key), "pka": S.pka_values(key)["values"]}
            if m.get("formula"):
                try:
                    out["ksp"] = S.ksp_values(m["formula"])["values"]
                except C.ChemError:
                    out["ksp"] = []
            return (out)
        if p == "/api/lookup":
            return (lookup(self.json()))
        if p.startswith("/api/own/"):
            return self._own(p[len("/api/own/"):])
        if p == "/api/equilibrium":
            return (AN.equilibrium_call(self.json()))
        if p == "/api/vapor":
            return (AN.vapor_call(self.json()))
        if p == "/api/saturation":
            return (AN.saturation_call(self.json()))
        if p == "/api/assay":                          # Gehaltsbestimmung: Titration, Gravimetrie, Titerstellung
            return (AN.assay_call(self.json()))
        if p == "/api/speciation":
            return (AN.speciation_call(self.json()))
        if p.startswith("/api/kinetics/") and p[len("/api/kinetics/"):] in AN.KIN_KINDS:
            return (AN.kinetics_call(p[len("/api/kinetics/"):], self.json()))
        if p.startswith("/api/nuclear/") and p[len("/api/nuclear/"):] in AN.NUC_KINDS:
            return (AN.nuclear_call(p[len("/api/nuclear/"):], self.json()))
        if p.startswith("/api/prep/") and p[len("/api/prep/"):] in AN.PREP_KINDS:
            return (AN.prep_call(p[len("/api/prep/"):], self.json()))
        if p == "/api/echem/lists":                    # EC-3/EC-8: Bezugselektroden, Redoxpaare, Elektrodenmaterialien
            return AN.echem_lists()
        if p.startswith("/api/echem/") and p[len("/api/echem/"):] in AN.ECH_KINDS:
            return (AN.echem_call(p[len("/api/echem/"):], self.json()))
        if p == "/api/constants":                      # UI-13: Konstanten mit Quelle (CODATA 2022, SI-Broschüre)
            from labcalc import units as UN
            return ({"constants": UN.constants_list()})
        if p == "/api/indicators":
            from labcalc import acidbase as AB
            r = self.json()
            pH = r.get("pH")
            return ({"indicators": AB.indicators(), "meta": AB._indicator_data()["_meta"],
                               "colours": AB.indicator_colours(float(pH)) if pH is not None else None})
        if p in ("/api/ph", "/api/titration", "/api/buffer", "/api/buffers"):
            from labcalc import acidbase as AB
            r = self.json()
            T = float(r.get("T") or 25)
            act = r.get("activity") if r.get("activity") in ("davies", "edh") else None   # ER-S01, aus per Vorgabe
            if p == "/api/ph":
                out = AB.ph(str(r.get("mixture") or ""), T)
                if act:
                    from labcalc import activity as ACT
                    out["activity"] = ACT.ph_corrected(str(r.get("mixture") or ""), T, act)
                if isinstance(r.get("unc"), dict):     # Runde U: u(pH) aus c und pKa
                    from . import uncert as UC
                    try:
                        out["unc"] = UC.ph(str(r.get("mixture") or ""), T, r["unc"], r.get("lang") or "de")
                    except (C.ChemError, ValueError) as e:
                        out["unc"] = {"error": str(e)}
                return (out)
            if p == "/api/titration":                  # the same evaluation as the report (analysis.titration_call)
                return AN.titration_call(r, r.get("lang") or "de")
            if p == "/api/buffer":
                out = AB.buffer(str(r.get("q") or ""), float(r.get("pH") or 7), float(r.get("c") or 0.1), T_C=T)
                if act:
                    from labcalc import activity as ACT
                    out["activity"] = ACT.buffer_corrected(out, act)
                return (out)
            return ({"hits": AB.buffer_suggestions(float(r.get("pH") or 7))})
        if p == "/api/design/analyze":
            from . import design as D
            return (D.analyze(str(self.json().get("smiles") or "")))
        if p == "/api/design/lewis":                   # Lewis-Formel: gleiche Zeichnung wie im Bericht
            from . import structure as ST
            r = self.json()
            return (ST.lewis_response(str(r.get("molfile") or ""), r.get("h"), r.get("options"), str(r.get("format") or "svg")))
        if p == "/api/design/pubchem":                 # Netz nur auf Knopfdruck; gesendet wird nur die Struktur
            from . import design as D
            return (D.pubchem(str(self.json().get("smiles") or "")))
        return None

    def _own(self, op):
        r = self.json()
        if op == "list":
            return ({"items": [{**x, "note": x.get("description") or x.get("note") or ""} for x in STATE.own.items()]})
        if op == "save":
            it = own_put(own_clean(r.get("item") or {}))
            S.set_user_store(STATE.own_records)
            return ({"item": it, "key": "own:" + it["id"]})
        if op == "delete":
            ok = STATE.own.delete(str(r.get("id") or ""))
            S.set_user_store(STATE.own_records)
            return ({"deleted": ok})
        if op == "export":
            return (STATE.own.export())
        if op == "table":                                              # ER-X04: CSV/JSON-Tabelle mit Quellenpflicht
            from . import tables as TB
            rows, tsrc = TB.parse(str(r.get("text") or ""), str(r.get("format") or ""))
            items, errors = TB.to_items(rows, tsrc, STATE.own.items())
            ok = []
            for it in items:
                try:
                    ok.append(own_clean(it))
                except ValueError as e:
                    errors.append({"row": None, "error": f"{it.get('name')}: {e}"})
            bad = {it.get("name") for it in items} - {it["name"] for it in ok}
            n_vals = sum(1 for x in rows if (x.get("name") or "").strip() not in bad) - len([e for e in errors if e["row"]])
            if not r.get("dry"):
                for it in ok:
                    own_put(it)
                S.set_user_store(STATE.own_records)
            return ({"rows": len(rows), "substances": [it["name"] for it in ok], "values": n_vals,
                               "rejected": errors, "table_source": tsrc, "saved": not r.get("dry")})
        if op == "table_export":
            from . import tables as TB
            return ({"csv": TB.export_csv(STATE.own.items())})
        if op == "import":
            items = (r.get("data") or {}).get("items") if isinstance(r.get("data"), dict) else r.get("data")
            n = STATE.own.import_([own_clean(x) for x in (items or [])], replace=bool(r.get("replace")))
            S.set_user_store(STATE.own_records)
            return ({"imported": n})
        return None


def lookup(r: dict) -> dict:
    """Nachschlagewerte mit allen Quellen; „choice“ ist der Vorschlag nach substances.choose."""
    kind = r.get("kind")
    q = str(r.get("q") or "")
    T = float(r.get("T") or 25)
    if kind == "pka":
        res = S.pka_values(q)
        steps = sorted({v["step"] for v in res["values"] if v.get("step")})
        res["choice"] = {str(s): S.choose([v for v in res["values"] if v.get("step") == s], T) for s in steps}
        return res
    if kind == "pkb":
        try:
            return {"query": q, "choice": S.pkb(q, int(r.get("step") or 1), T)}
        except C.ChemError as e:
            return {"query": q, "choice": None, "error": str(e)}
    if kind == "ksp":
        res = S.ksp_values(q)
        try:
            res["choice"] = S.ksp(q, T)
        except C.ChemError:
            res["choice"] = None
        return res
    if kind == "logk":
        res = S.logk_values(str(r.get("metal") or ""), str(r.get("ligand") or ""))
        ns = sorted({v["n"] for v in res["values"] if v.get("n")})
        res["choice"] = {str(n): S.choose([v for v in res["values"] if v.get("n") == n], T) for n in ns}
        return res
    if kind == "props":
        return S.properties(q)
    raise ValueError("unbekannte Art der Abfrage")


def env_bundle(_stored, report: dict, lang: str) -> dict:
    """Bündel einer gespeicherten Umgebung aus dem Berichtsauftrag ihrer Seite (keine Dateien)."""
    from . import bundle as B
    return B.build({**report, "lang": lang}, lang=lang)


def main(argv=None):
    global STATE
    ap = argparse.ArgumentParser(description="Elementrechner, lokale Oberfläche")
    labserve.add_cli(ap, default_port=8769, default_out=str(ROOT / "Ausgaben"))
    a = ap.parse_args(argv)
    STATE = State(Path(a.out).resolve())
    STATE.envs.env_bundle = env_bundle
    return labserve.serve(Handler, port=a.port, name="Elementrechner", open_browser=not a.no_browser)


if __name__ == "__main__":
    sys.exit(main())
