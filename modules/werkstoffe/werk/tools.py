"""Werkzeuge des Moduls als Funktionen req -> Ergebnis (JSON-tauglich). Server und Bericht rufen dieselben auf."""
from __future__ import annotations

import logging
import math

import numpy as np

import labtable

from . import corrcreep as CC
from . import cryst as C
from . import fatigue as FT
from . import gitter as GT
from . import hardness as HD
from . import laminate as LM
from . import phasediag as PD
from . import refs as RF
from . import reliability as RL
from . import select as SL
from . import steel as ST
from . import struktur as SK
from . import xrd as XR
from . import xrdio as IO

MAX_POINTS = 6000
TOOLS = ("auswahl", "karten", "kristall", "gitter", "struktur", "xrd", "phasen", "stahl", "laminat", "ermuedung", "weibull", "bruch",
         "haerte", "korrosion", "kriechen", "elektrochemie")


class ToolError(ValueError):
    pass


ERRORS = (ToolError, C.CrystError, IO.XrdError, XR.XrdCalcError, PD.DiagramError, ST.SteelError, LM.LamError,
          FT.FatigueError, RL.RelError, HD.HardError, CC.CorrError, SL.SelError, GT.LatticeError, SK.StructError)


class Ctx:
    """Zugriff auf die geladenen Dateien: {iid: {"kind", "name", "obj"}}."""

    def __init__(self, items: dict | None = None, phases: list | None = None):
        self.items = items or {}
        self.kept = phases or []        # Kopien eigener Phasen aus einem Bericht: Vorrang vor dem heutigen Stand

    def get(self, iid, kind=None):
        it = self.items.get(str(iid))
        if it is None:
            raise LookupError("Datei nicht geladen")
        if kind and it["kind"] != kind:
            raise ToolError(f"{it['name']} ist keine {kind}-Datei")
        return it

    def cif_phases(self) -> list[dict]:
        out = []
        for iid, it in self.items.items():
            if it["kind"] == "cif":
                out.append({**it["obj"], "id": "cif:" + iid, "own": True})
        return out + list(self.kept)

    def phases_all(self) -> list[dict]:
        mine = self.cif_phases()
        ids = {p["id"] for p in mine}
        return [p for p in C.builtin_phases() if p["id"] not in ids] + mine

    def phase(self, pid: str) -> dict:
        return C.phase(pid, self.cif_phases())


def _f(v, name: str, lo: float | None = None, hi: float | None = None, default=None) -> float:
    if v in (None, ""):
        if default is not None:
            return float(default)
        raise ToolError(f"{name} fehlt")
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ToolError(f"{name} ist keine Zahl") from None
    if not math.isfinite(x) or (lo is not None and x < lo) or (hi is not None and x > hi):
        raise ToolError(f"{name} = {x:g} ausserhalb des zulässigen Bereichs")
    return x


def thin(x, *ys, n: int = MAX_POINTS):
    """Für die Anzeige: höchstens n Punkte (Min/Max je Abschnitt, damit Spitzen sichtbar bleiben)."""
    x = np.asarray(x, float)
    if len(x) <= n:
        return [x.tolist()] + [np.asarray(y, float).tolist() for y in ys]
    B = n // 2
    edges = np.linspace(0, len(x), B + 1).astype(int)
    idx = []
    ref = np.asarray(ys[0], float)
    for a, b in zip(edges[:-1], edges[1:]):
        if b <= a:
            continue
        seg = ref[a:b]
        i0, i1 = a + int(np.argmin(seg)), a + int(np.argmax(seg))
        idx += sorted({i0, i1})
    idx = np.array(sorted(set(idx)))
    return [x[idx].tolist()] + [np.asarray(y, float)[idx].tolist() for y in ys]


# ----------------------------------------------------------------------------- Tabellen
def parse_table_text(text: str) -> dict:
    """Zahlentabelle aus Text: Spalten mit Namen und Einheit."""
    if not text or not text.strip():
        raise ToolError("Tabelle ist leer")
    lines = text.splitlines()
    sn = labtable.sniff(text)
    sep, dec = sn["sep"], sn["dec_comma"]
    if sn["end"] - sn["start"] < 1 or sn["ncol"] < 1:
        raise ToolError("Keine Zahlenspalten gefunden")
    head = labtable.split(lines[sn["header"]], sep) if sn["header"] is not None else []
    units = labtable.split(lines[sn["units"]], sep) if sn["units"] is not None else []
    cols = []
    rows = [labtable.split(ln, sep) for ln in lines[sn["start"]:sn["end"]]]
    for j in range(sn["ncol"]):
        name, unit = labtable.name_unit(head[j]) if j < len(head) else (f"Spalte {j + 1}", "")
        if j < len(units) and units[j].strip():
            unit = units[j].strip().strip("[]()")
        vals = []
        for r in rows:
            v = labtable.tofloat(r[j], dec) if j < len(r) else float("nan")
            vals.append(v if math.isfinite(v) else None)
        texts = [r[j] if j < len(r) else "" for r in rows]
        cols.append({"name": name or f"Spalte {j + 1}", "unit": unit, "values": vals, "text": texts})
    return {"columns": cols, "n": len(rows)}


def table(req: dict, ctx: Ctx) -> dict:
    from labcalc import polarisation as PZ
    if req.get("item"):
        it = ctx.get(req["item"], "table")
        out = {**parse_table_text(it["obj"]), "name": it["name"]}
    else:
        out = parse_table_text(req.get("text") or "")
    out["roles"] = PZ.nova_roles([c["name"] for c in out["columns"]])      # Autolab-NOVA-Export: Spaltenrollen am Namen
    return out


# ----------------------------------------------------------------------------- Auswahl und Karten
def auswahl(req: dict, ctx: Ctx) -> dict:
    lang = req.get("lang", "de")
    px, py = req.get("x") or "rho", req.get("y") or "E"
    out = SL.chart(px, py, req.get("classes") or None, bool(req.get("mp")), lang)
    expo = req.get("expo")
    if req.get("index") in SL.INDICES and not expo:
        expo = SL.INDICES[req["index"]][2]
    own = _own_points(req.get("own") or [])
    if expo:
        expo = {k: float(v) for k, v in expo.items() if v not in (None, "", 0)}
        out["rank"] = SL.rank(expo, req.get("limits") or [], req.get("classes") or None, bool(req.get("mp")), lang)
        out["slope"] = SL.guide_slope(expo, px, py)
        out["expo"] = expo
        if own:
            _rank_own(out["rank"], own, expo, px, py, req.get("limits") or [], lang)
    out["own"] = own
    out["refs"] = RF.listing(SL.REFS + (["jain2013", "dejong2015"] if req.get("mp") else []), lang)
    return out


def _own_points(rows: list) -> list[dict]:
    """Eigene Punkte des Nutzers in den Anzeigeeinheiten der gewählten Achsen, je mit Quellenangabe (Freitext)."""
    out = []
    for k, p in enumerate(rows, 1):
        name = str(p.get("name") or "").strip()
        try:
            x, y = float(p.get("x")), float(p.get("y"))
        except (TypeError, ValueError):
            raise ToolError(f"Eigener Punkt {k}: x und y müssen Zahlen sein") from None
        if not name:
            raise ToolError(f"Eigener Punkt {k}: Name fehlt")
        if not (x > 0 and y > 0 and math.isfinite(x) and math.isfinite(y)):
            raise ToolError(f"Eigener Punkt {k} ({name}): x und y müssen positiv sein (logarithmische Achsen)")
        out.append({"id": f"own-{k}", "name": name, "x": x, "y": y, "src": str(p.get("src") or "").strip()})
    return out


def _rank_own(rank: dict, own: list[dict], expo: dict, px: str, py: str, limits: list, lang: str):
    """Eigene Punkte in die Rangliste: M nur, wenn die Kennzahl allein von den beiden Achsen abhängt."""
    de = lang == "de"
    for p in own:
        why = []
        if set(expo) - {px, py}:
            why.append("Kennzahl braucht weitere Eigenschaften" if de else "index needs further properties")
        val = {px: p["x"], py: p["y"]}
        for lim in limits:
            v = val.get(lim.get("prop"))
            if v is None:
                why.append(f"{lim.get('prop')} {'fehlt' if de else 'missing'}")
                continue
            if lim.get("min") not in (None, "") and v < float(lim["min"]):
                why.append(f"{lim['prop']} = {v:.4g} < {float(lim['min']):g}")
            if lim.get("max") not in (None, "") and v > float(lim["max"]):
                why.append(f"{lim['prop']} = {v:.4g} > {float(lim['max']):g}")
        M_ = None if why else math.prod(val[k] ** e for k, e in expo.items())
        row = {"id": p["id"], "name": p["name"], "klasse": "eigen", "M": M_, "why": why, "mp": False,
               "unchecked": False, "own": True, "src": p["src"]}
        (rank["excluded"] if why else rank["ranked"]).append(row)
    rank["ranked"].sort(key=lambda r: -r["M"])
    for i, r in enumerate(rank["ranked"], 1):
        r["rank"] = i
    rank["n_ok"] = len(rank["ranked"])
    rank["n_out"] = len(rank["excluded"])


def karten(req: dict, ctx: Ctx) -> dict:
    names = [n for n in (req.get("names") or []) if n]
    if not names:
        return {"cards": [], "rows": []}
    out = SL.compare(names, req.get("lang", "de"))
    for c in out.get("cards") or []:                     # entschlüsselte Bezeichnung unter dem Namen
        d = _decode(c.get("id") or c.get("name"), req.get("lang", "de"))
        if d and d.get("found"):
            c["decoded"] = d.get("summary") or d["found"][0].get("summary") or ""
    return out


def _decode(name, lang):
    try:
        from labcalc import designation as DG
    except ImportError:
        return None
    try:
        return DG.decode_material(name, lang)
    except Exception:  # noqa: BLE001 – the card works without the decoder
        return None


def werkstoff(req: dict, ctx: Ctx) -> dict:
    """Karte eines im Ashby-Diagramm gewählten Werkstoffs: alle Werte mit Spanne und Quelle der Spanne, die
    entschlüsselte Bezeichnung, Klasse und Familie."""
    import labcite
    from labcalc import materials as M
    lang = req.get("lang", "de")
    r = M.find(req.get("name") or req.get("id") or "")
    c = M.card(r, lang)
    for w in c["werte"]:
        try:
            v = M.value(r, w["prop"])
        except M.MatError:
            continue
        if v.get("si") is None:
            continue
        lo, hi = SL.disp(v.get("min_si"), w["prop"]), SL.disp(v.get("max_si"), w["prop"])
        w["v"] = SL.disp(v["si"], w["prop"])
        if lo is not None and hi is not None:
            w["min"], w["max"] = lo, hi
            src = v.get("range_source") or v.get("source")
            if src:
                w["range_source"] = labcite.short(src, lang)
            w["range_art"] = v.get("range_art") or ""
    # Eigenschaften ohne Einzelwert, aber mit zitierter Spanne (ranges.json)
    have = {w["prop"] for w in c["werte"]}
    for prop, (kind, unit, de_, en_) in M.PROPS.items():
        if prop in have or kind == "text" or not hasattr(M, "range_of"):
            continue
        rg = M.range_of(r, prop)
        if not rg:
            continue
        lo, hi = SL.disp(rg["min_si"], prop), SL.disp(rg["max_si"], prop)
        if lo is None or hi is None:
            continue
        c["werte"].append({"prop": prop, "label": de_ if lang != "en" else en_, "unit": unit, "v": None, "min": lo, "max": hi,
                           "text": ("nur Spanne" if lang != "en" else "range only"), "range_only": True,
                           "range_source": labcite.short(rg["range_source"], lang) if rg.get("range_source") else "",
                           "range_art": rg.get("range_art") or "", "source": "", "nicht_geprueft": True})
    keys = sorted({w["key"] for w in c["werte"] if w.get("key")})
    st = None
    try:
        st = r["id"] in {m["id"] for m in SK.materials(lang)}
    except Exception:  # noqa: BLE001
        st = None
    return {"card": c, "decode": _decode(r["id"], lang), "struktur": st, "refs": RF.listing(keys, lang)}


def bezeichnung(req: dict, ctx: Ctx) -> dict:
    """Bezeichnung entschlüsseln (Normkurzzeichen, Werkstoffnummern, Kunststoffkurzzeichen)."""
    try:
        from labcalc import designation as DG
    except ImportError:
        return {"error": "Entschlüsselung nicht verfügbar"}
    lang = req.get("lang", "de")
    text = str(req.get("text") or "")[:200]
    out = DG.decode(text, lang) if text.strip() else {"input": "", "found": [], "unknown": []}
    keys = sorted({k for f in out.get("found") or [] for k in f.get("refs") or []})
    out["refs"] = RF.listing(keys, lang)
    return out


def suche(req: dict, ctx: Ctx) -> dict:
    from labcalc import materials as M
    return {"rows": M.search(req.get("q") or "", req.get("klasse") or None, req.get("prop") or None, 60,
                             req.get("lang", "de"))}


# ----------------------------------------------------------------------------- Kristall
def _lam(req) -> tuple[float, float | None, float]:
    tube = req.get("tube") or "Cu"
    if req.get("lam1"):
        return _f(req["lam1"], "λ", 0.1, 5), (float(req["lam2"]) if req.get("lam2") else None), float(req.get("ratio") or 0.5)
    if tube not in C.TUBES:
        raise ToolError(f"Röhre {tube} unbekannt")
    return C.TUBES[tube]


def _triple(v, name: str) -> list[int] | None:
    """(hkl) oder [uvw] als drei ganze Zahlen; leer oder 0 0 0 heisst: nicht angegeben."""
    if not v:
        return None
    try:
        t = [int(x) for x in v]
    except (TypeError, ValueError, OverflowError):
        raise ToolError(f"{name}: drei ganze Zahlen angeben") from None
    if len(t) != 3:
        raise ToolError(f"{name}: drei ganze Zahlen angeben")
    return t if any(t) else None


def _check_cell(cell: dict) -> None:
    """Eigene Zelle: Längen und Winkel müssen endliche Zahlen in einem sinnvollen Bereich sein."""
    _f(cell.get("a"), "a", 0.1, 1000)
    for k in ("b", "c"):
        if cell.get(k) not in (None, ""):
            _f(cell[k], k, 0.1, 1000)
    for k, nm in (("alpha", "α"), ("beta", "β"), ("gamma", "γ")):
        if cell.get(k) not in (None, ""):
            _f(cell[k], nm, 1, 179)


def kristall(req: dict, ctx: Ctx) -> dict:
    lam1, lam2, ratio = _lam(req)
    lang = req.get("lang", "de")
    if req.get("custom"):
        cu = req["custom"]
        _check_cell(cu.get("cell") or {})
        p = {"id": "custom", "name": cu.get("name") or "Eigene Zelle", "system": cu.get("system", "cubic"),
             "cell": cu.get("cell") or {}, "centring": cu.get("centring", "P"), "atoms": cu.get("atoms") or [],
             "ops": cu.get("ops") or None}
        if not p["atoms"]:
            p["atoms"] = [{"el": cu.get("el") or "Fe", "x": 0, "y": 0, "z": 0}]
    else:
        p = ctx.phase(req.get("phase") or "cu")
    tmin, tmax = _f(req.get("tth_min"), "2θ min", 1, 170, 10), _f(req.get("tth_max"), "2θ max", 2, 175, 120)
    info = C.phase_info(p, lam1, lang)
    info["lines"] = [L for L in info["lines"] if tmin <= L["tth"] <= tmax]
    fw = _f(req.get("fwhm"), "FWHM", 0.005, 5, 0.1)
    if req.get("profile", True):
        x = np.arange(tmin, tmax, max(fw / 8, 0.005))
        y = C.profile(info["lines"], x, fw, 0.5, (lam1, lam2, ratio) if (lam2 and req.get("ka2", True)) else None)
        info["profile"] = {"x": x.tolist(), "y": y.tolist()}
    hkl = _triple(req.get("hkl"), "(hkl)")
    cell = C.Cell.of(p["cell"], p.get("system"))
    if hkl:
        d = float(cell.d(hkl))
        sin_t = lam1 / (2 * d)
        info["plane"] = {"hkl": hkl, "d": d, "tth": float(C.bragg_2theta(d, lam1)) if sin_t <= 1 else None}
    uvw = _triple(req.get("uvw"), "[uvw]")
    if uvw:
        u = np.array(uvw, float)
        info["direction"] = {"uvw": uvw, "length": float(math.sqrt(u @ cell.G @ u))}
    hkl2 = _triple(req.get("hkl2"), "2. Ebene")
    if hkl2 and hkl:
        info["angle_planes"] = cell.angle_hkl(hkl, hkl2)
    info["lam"] = [lam1, lam2, ratio]
    info["refs"] = RF.listing(C.REFS + [p.get("q")] if p.get("q") else C.REFS, lang)
    return info


def phasen_liste(req: dict, ctx: Ctx) -> dict:
    lang = req.get("lang", "de")
    return {"phases": [{"id": p["id"], "name": (p.get("name_en") if lang == "en" and p.get("name_en") else p.get("name")),
                        "formula": p.get("formula", ""), "system": p.get("system", ""), "own": bool(p.get("own"))}
                       for p in ctx.phases_all()]}


# ----------------------------------------------------------------------------- XRD
def xrd(req: dict, ctx: Ctx) -> dict:
    it = ctx.get(req.get("item"), "xrd")
    pat = it["obj"]
    opt = dict(req.get("opt") or {})
    for k, nm, lo, hi in (("min_rel", "Mindesthöhe", 0.1, 100), ("tol", "Toleranz", 0.001, 5)):   # 0 hiesse: jeder Rauschpunkt ist ein Reflex
        if opt.get(k) is not None:
            opt[k] = _f(opt[k], nm, lo, hi)
    tube = req.get("tube") or "file"
    if req.get("lam1"):
        opt.update(lam1=_f(req["lam1"], "λ", 0.1, 5), lam2=float(req["lam2"]) if req.get("lam2") else None,
                   ratio=float(req.get("ratio") or 0.5))
    elif tube != "file":
        if tube not in C.TUBES:
            raise ToolError(f"Röhre {tube} unbekannt")
        opt["lam1"], opt["lam2"], opt["ratio"] = C.TUBES[tube]
        if req.get("mono"):
            opt["lam2"] = None
    res = XR.analyse(pat, opt, ctx.phases_all())
    x, y, bg, net = thin(pat.tth, res.pop("y"), res.pop("bg"), res.pop("net"))
    res["curve"] = {"x": x, "y": y, "bg": bg, "net": net}
    res["raw"] = thin(pat.tth, pat.counts)[1] if len(pat.tth) > MAX_POINTS else pat.counts.tolist()
    res["meta"] = pat.describe()
    sticks = []
    for pid in opt.get("overlay") or []:
        try:
            ph = ctx.phase(pid)
        except C.CrystError:
            continue
        lines = C.reflections(ph, res["lam1"], max(pat.tth[0], 1), min(pat.tth[-1], 175))
        sticks.append({"id": pid, "name": ph.get("name"), "lines": [{"tth": L["tth"], "I": L["Irel"], "hkl": L["hkl"]} for L in lines]})
    res["sticks"] = sticks
    keys = set()
    for k in ("smooth", "background", "peaks", "scherrer", "wh", "nelson", "match", "quant", "kalpha2"):
        keys.update(XR.REFS.get(k, []))
    res["refs"] = RF.listing(sorted(keys), req.get("lang", "de"))
    return res


# ----------------------------------------------------------------------------- Phasendiagramme
def _micro_for(s: dict, x: float, T: float, lv: dict, lang: str, seed: int = 1) -> dict | None:
    """Gefügeskizze am gewählten Punkt eines Zustandsdiagramms (nach langsamer Abkühlung bzw. im Gleichgewicht bei T):
    Bestandteil des Gefügeatlas, Umwandlungszustand oder Körner der einen Phase. None, wenn nichts passt."""
    from . import gefuege as GF
    de = lang != "en"
    sid = s["id"]
    ph = [p["name"] for p in lv.get("phases") or []]
    fr = {p["name"]: p.get("frac", 0) for p in lv.get("phases") or []}
    liq = [n for n in ph if n == "L" or n.startswith(("L₁", "L₂", "L ")) or n in ("Schmelze", "melt")]
    sol = [n for n in ph if n not in liq]
    cid, par, sk, cap = None, {}, None, ""
    if liq and not sol:
        return None
    if liq:
        fs = sum(fr.get(n, 0) for n in sol)
        sk = GF.transition("erstarrung", 0.1 + 0.75 * fs, seed, de)
        cap = (f"Erstarrung: {round(100 * fs)} % Primärkristalle ({', '.join(sol)}) in der Restschmelze." if de else
               f"Solidification: {round(100 * fs)} % primary crystals ({', '.join(sol)}) in the remaining melt.")
    elif sid == "fe-c":
        if T < 727:
            cid, par = ("ferrit", {}) if x < 0.022 else ("ferrit_perlit", {"C": x}) if x < 0.68 else ("perlit", {"C": x}) if x < 0.85 \
                else ("zementitnetz", {"C": x}) if x < 2.14 else ("ledeburit", {"C": x})
        elif "α" in sol and "γ" in sol:
            sk = GF.steel_state(x, "ab", fr.get("γ", 0.5), seed, de)
            cap = (f"Zwischen A1 und A3: {round(100 * fr.get('γ', 0))} % Austenit wächst in den Ferrit." if de else
                   f"Between A1 and A3: {round(100 * fr.get('γ', 0))} % austenite growing into ferrite.")
        elif sol == ["γ"]:
            cid = "austenit"
        elif "γ" in sol and x >= 2.14:
            cid, par = "ledeburit", {"C": x}
        elif sol == ["δ"]:
            cid, par = "ferrit", {"label": "δ-Ferrit" if de else "δ ferrite"}
    elif sid == "fe-c-stabil" and T < 738 and x > 2.08:
        cid = "gjl"
    elif sid == "pb-sn" and T < 183:
        cid, par = "pb_sn_eutektikum", {"x_sn": x}
    elif sid == "al-si" and T < 577:
        cid = "al_si_eutektikum" if x > 1.65 else "al_mk"
    elif sid == "al-cu" and len(sol) == 2 and any("θ" in n for n in sol) and x < 5.65:
        cid = "al_ueberaltert"
    elif sid == "cu-zn" and len(sol) == 2 and "α" in sol and any(n.startswith("β") for n in sol):
        cid = "messing_ab"
    elif sid in ("ti-al", "ti-v") and len(sol) == 2 and "α" in sol and "β" in sol:
        cid = "ti_lamellar"
    if sk is None and cid is None and len(sol) == 1:
        cid, par = "ferrit", {"label": sol[0], "fill": "#e8ebef"}
        cap = (f"Einphasig: Körner von {sol[0]} (Korngrenzen geätzt)." if de else f"Single phase: grains of {sol[0]} (grain boundaries etched).")
    if sk is None and cid is None:
        return None
    refs = []
    name = ""
    if cid:
        sk = GF.sketch(cid, seed, de, **par)
        inf = GF.info(cid, de)
        refs = list(inf["refs"])
        if not cap:
            name, cap = inf["name"], inf["what"]
    else:
        refs = list(GF.TRANSITIONS[sk["info"]["tid"]]["refs"])
    return {"cid": cid if cid and not (cid == "ferrit" and "label" in par) else None, "name": name, "sketch": sk, "caption": cap,
            "refs": refs, "note": ("Gefüge nach langsamer Abkühlung bis zu diesem Punkt (Gleichgewicht), schematisch und nicht massstäblich."
                                   if de else "Microstructure after slow cooling to this point (equilibrium), schematic and not to scale.")}


def phasen(req: dict, ctx: Ctx) -> dict:
    lang = req.get("lang", "de")
    sid = req.get("system") or "fe-c"
    out: dict = {"systems": PD.systems(lang)}
    if req.get("model"):
        p = {**PD.preset("cu-ni"), **{k: v for k, v in req["model"].items() if v not in (None, "")}}
        for k in ("TmA", "TmB", "HA", "HB", "omega_L", "omega_S", "MA", "MB"):
            p[k] = float(p[k])
        p["Tlim"] = [float(v) for v in (req["model"].get("Tlim") or p.get("Tlim") or [p["TmA"] - 400, max(p["TmA"], p["TmB"]) + 50])]
        unit = req.get("unit") or "wt"
        out["computed"] = PD.computed_diagram(p, int(req.get("nT") or 121), 801, unit)
        out["model"] = p
        if req.get("x") not in (None, "") and req.get("T") not in (None, ""):
            out["lever"] = PD.lever_computed(p, _f(req["x"], "x", 0, 100), _f(req["T"], "T"), unit)
        out["refs"] = RF.listing(PD.REFS_MODEL + list(p.get("q") or []), lang)
        return out
    s = PD.system(sid)
    out["diagram"] = {k: s[k] for k in ("id", "A", "B", "xlim", "Tlim", "regions", "invariants", "points", "q")}
    out["diagram"]["name"] = s.get("name_en") if lang == "en" else s["name"]
    out["diagram"]["x_label"] = s.get("x_label_en") if lang == "en" else s["x_label"]
    out["diagram"]["lines"] = s.get("lines") or []
    hw = (s.get("hinweis_en") or s.get("hinweis")) if lang == "en" else s.get("hinweis")
    if hw:
        out["diagram"]["hinweis"] = hw
    if lang == "en":
        out["diagram"]["regions"] = [{**r, "label": r.get("label_en") or r["label"]} for r in s["regions"]]
        out["diagram"]["points"] = [{**p, "label": p.get("label_en") or p.get("label")} for p in s.get("points") or []]
    if req.get("x") not in (None, ""):
        x = _f(req["x"], "Zusammensetzung", *s["xlim"])
        if req.get("T") not in (None, ""):
            out["lever"] = PD.lever(s, x, _f(req["T"], "Temperatur"), lang)
        out["constituents"] = PD.constituents(s, x, lang)
        out["cooling"] = PD.cooling(s, x, 1.0, lang)
        if out.get("lever"):
            try:
                mic = _micro_for(s, x, float(req["T"]), out["lever"], lang, int(req.get("seed", 1) or 1))
            except Exception:  # noqa: BLE001 - die Skizze ist eine Beigabe, sie darf das Diagramm nicht verhindern
                mic = None
            if mic:
                out["micro"] = mic
                out["refs"] = RF.listing(list(dict.fromkeys(PD.REFS + s["q"] + mic["refs"])), lang)
                return out
    out["refs"] = RF.listing(PD.REFS + s["q"], lang)
    return out


# ----------------------------------------------------------------------------- Stahl
def stahl(req: dict, ctx: Ctx) -> dict:
    out = ST.composition_report(req.get("comp") or {}, req.get("preheat") or None)
    hj = req.get("hj") or {}
    if hj.get("T1") not in (None, "") and hj.get("t1") not in (None, ""):
        C_ = _f(hj.get("C"), "C", 5, 40, 20)
        out["hj"] = ST.hollomon_jaffe(_f(hj["T1"], "T₁"), _f(hj["t1"], "t₁", 1e-6), None, C_)
        if hj.get("T2") not in (None, ""):
            out["hj"]["equiv"] = ST.equivalent_tempering(float(hj["T1"]), float(hj["t1"]), _f(hj["T2"], "T₂"), C_)
    cb = req.get("carb") or {}
    if cb.get("T") not in (None, "") and cb.get("t") not in (None, ""):
        out["carb"] = ST.carburise_profile(_f(cb.get("c0"), "c₀", 0, 2, 0.2), _f(cb.get("cs"), "c_s", 0, 2.5, 0.9),
                                           _f(cb["T"], "T", 700, 1200), _f(cb["t"], "t", 1e-3, 1000),
                                           float(cb["D0"]) if cb.get("D0") not in (None, "") else None,
                                           float(cb["Q"]) if cb.get("Q") not in (None, "") else None,
                                           _f(cb.get("limit"), "Grenzgehalt", 0, 2.5, 0.4),
                                           float(cb["depth"]) if cb.get("depth") not in (None, "") else None)
    us = _u_specs(req, "stahl")
    if us:
        c0 = dict(out["comp"])
        ins = [_uin(us, "comp." + e, e, c0.get(e, 0.0), "%", e) for e in ("C", "Si", "Mn", "Cr", "Mo", "V", "Ni", "Cu", "B")]
        unc = {}
        for key, unit in (("CE", ""), ("CET", ""), ("Pcm", ""), ("Ms", "°C"), ("Ac1", "°C"), ("Ac3", "°C")):
            unc[key] = _u_eval(req, (lambda kk: lambda v: ST.formulas({**c0, **v})[kk])(key), ins, unit, key, "stahl-" + key.lower())
        pre = out.get("preheat")
        if pre:
            ins2 = ins + [_uin(us, "preheat.d", "d", pre["d"], "mm", L_(req, "Dicke", "thickness")),
                          _uin(us, "preheat.HD", "HD", pre["HD"], "ml/100 g", "HD"),
                          _uin(us, "preheat.Q", "Q", pre["Q"], "kJ/mm", L_(req, "Wärmeeinbringung", "heat input"))]
            unc["Tp"] = _u_eval(req, lambda v: ST.preheat_tp(ST.formulas({**c0, **v})["CET"], v["d"], v["HD"], v["Q"]),
                                ins2, "°C", "T_p", "stahl-tp")
        out["unc"] = {k_: v for k_, v in unc.items() if v}
    keys = set()
    for v in ST.REFS.values():
        keys.update(v)
    out["refs"] = RF.listing(sorted(keys), req.get("lang", "de"))
    return out


# ----------------------------------------------------------------------------- Laminat
def laminat(req: dict, ctx: Ctx) -> dict:
    ply = dict(req.get("ply") or {})
    if req.get("material"):
        base = LM.ply_from_material(req["material"])
        ply = {**{k: v for k, v in base.items() if k not in ("src", "name")}, **{k: v for k, v in ply.items() if v not in (None, "")}}
        src = base
    else:
        src = None
    angles = LM.parse_layup(req.get("layup") or "[0/90]s")
    t = _f(req.get("t"), "Schichtdicke", 1e-4, 100, 0.125)
    N = [float(req.get(k) or 0) for k in ("Nx", "Ny", "Nxy")]
    Mm = [float(req.get(k) or 0) for k in ("Mx", "My", "Mxy")]
    out = LM.analyse(ply, angles, t, N, Mm, float(req.get("F12") if req.get("F12") not in (None, "") else -0.5),
                     float(req["ST"]) if req.get("ST") not in (None, "") else None)
    out["ply"] = ply
    out["material"] = src
    keys = set()
    for v in LM.REFS.values():
        keys.update(v)
    if src:
        keys.update(s["key"] for s in src["src"].values() if s.get("key"))
    out["refs"] = RF.listing(sorted(keys), req.get("lang", "de"))
    if src:                                              # an own ply of the library: its structured source is listed as well
        import labcite
        rec = next((v["rec"] for v in src["src"].values() if v.get("rec")), None)
        if rec and not labcite.errors(rec):
            out["refs"].append({"key": "own:" + str(src.get("name") or ""), "short": labcite.short(rec, req.get("lang", "de")),
                                "text": labcite.text(rec, req.get("lang", "de")), "unchecked": False})
    return out


# ----------------------------------------------------------------------------- Ermüdung
def _rows(req, *names):
    rows = req.get("rows") or []
    out = []
    for r in rows:
        try:
            out.append([float(r[n]) if r.get(n) not in (None, "") else None for n in names] + [r])
        except (TypeError, ValueError):
            raise ToolError("Tabelle enthält Text, wo Zahlen erwartet werden") from None
    return out


def ermuedung(req: dict, ctx: Ctx) -> dict:
    lang = req.get("lang", "de")
    out: dict = {}
    rows = [r for r in _rows(req, "sa", "sm", "N") if r[0] is not None and r[2] is not None]
    mat = req.get("mat") or {}
    Rm = _f(mat["Rm"], "R_m", 1e-3) if mat.get("Rm") not in (None, "") else None
    Re = _f(mat["Re"], "R_e", 1e-3) if mat.get("Re") not in (None, "") else None
    model = req.get("model") or "none"
    sf_hint = _f(mat["sigma_f"], "σ′_f", 1e-3) if mat.get("sigma_f") not in (None, "") else None
    if rows:
        sar, notes = [], []
        for sa, sm, _N, r in rows:
            v = FT.equivalent(sa, sm or 0.0, model, Rm, Re, sf_hint) if (sm or model == "swt") else sa
            if v is None:
                notes.append(f"σa = {sa:g}, σm = {sm or 0:g}: Modell {model} nicht anwendbar, Punkt ausgelassen")
            sar.append(v)
        n_comp = sum(1 for r in rows if (r[1] or 0) < 0) if model in FT.NO_COMPRESSIVE_CREDIT else 0
        if n_comp:
            out["compressive"] = n_comp
            notes.append(f"{n_comp} Versuch(e) mit Druckmittelspannung: nicht angerechnet, σar = σa" if lang == "de"
                         else f"{n_comp} test(s) with compressive mean stress: not credited, σar = σa")
        keep = [i for i, v in enumerate(sar) if v is not None]
        fit = FT.basquin_fit([sar[i] for i in keep], [rows[i][2] for i in keep],
                             [bool(rows[i][3].get("runout")) for i in keep])
        out["fit"] = fit
        best = fit.get("mle") or fit["lsq"]
        grid = np.logspace(math.log10(min(sar[i] for i in keep) * 0.8), math.log10(max(sar[i] for i in keep) * 1.2), 60)
        if fit["lsq_fit"].get("s"):
            out["band"] = FT.band(fit["lsq_fit"], grid)
        out["points"] = [{"sar": sar[i], "N": rows[i][2], "runout": bool(rows[i][3].get("runout")), "sa": rows[i][0],
                          "sm": rows[i][1]} for i in keep]
        out["line"] = {"sa": grid.tolist(), "N": [FT.life(s, best) for s in grid]}
        out["notes"] = notes
        if req.get("N_target"):
            Nt = float(req["N_target"])
            out["S_at_N"] = 10 ** ((math.log10(Nt) - best["A"]) / best["B"])
    mr = req.get("marin") or {}
    if mr.get("Rm") not in (None, ""):
        out["marin"] = FT.marin(_f(mr["Rm"], "Rm", 1, 5000), mr.get("surface") or "bearbeitet",
                                float(mr["d"]) if mr.get("d") not in (None, "") else None, mr.get("loading") or "biegung",
                                True, _f(mr.get("kd"), "kd", 0, 2, 1), _f(mr.get("rel"), "Zuverlässigkeit", 50, 99.999, 50),
                                float(mr["Se_prime"]) if mr.get("Se_prime") not in (None, "") else None)
    Se = None
    if req.get("Se") not in (None, ""):
        Se = _f(req["Se"], "Se", 0)
    elif out.get("marin"):
        Se = out["marin"]["Se"]
    if Se and (Rm or Re):
        out["haigh"] = FT.haigh(Se, Rm, Re)
        out["haigh_Se"] = Se
    ser = req.get("series")
    if ser:
        vals = [float(v) for v in ser if v not in (None, "")]
        cyc = FT.rainflow(vals, float(req.get("hyst") or 0))
        out["rainflow"] = {"n_rev": len(FT.reversals(vals, float(req.get("hyst") or 0))), "cycles": cyc[:5000],
                           "n_cycles": sum(c["count"] for c in cyc)}
        if out.get("fit"):
            best = out["fit"].get("mle") or out["fit"]["lsq"]
            out["miner"] = FT.miner(cyc, best, req.get("miner_model") or model, Rm, Re,
                                    Se if req.get("miner_cutoff") else None, float(req.get("repeats") or 1))
            out["miner"]["rows"] = out["miner"]["rows"][:2000]
    keys = set(FT.REFS["sn"])
    if rows and any(r[3].get("runout") for r in rows):
        keys.update(FT.REFS["mle"])
    if model in ("goodman", "gerber", "soderberg", "morrow"):
        keys.update(FT.REFS["mean"])
    if model == "swt":
        keys.update(FT.REFS["swt"])
    if out.get("marin"):
        keys.update(FT.REFS["marin"])
    if ser:
        keys.update(FT.REFS["rainflow"] + FT.REFS["miner"])
    out["refs"] = RF.listing(sorted(keys), lang)
    return out


# ----------------------------------------------------------------------------- Weibull, Bruch
def weibull(req: dict, ctx: Ctx) -> dict:
    vals = [float(v) for v in (req.get("values") or []) if v not in (None, "")]
    out = {"lsq": RL.weibull_lsq(vals), "mle": RL.weibull_mle(vals)}
    meth = req.get("method") or "mle"
    best = out[meth]
    if req.get("boot", True):
        out["boot"] = RL.bootstrap(vals, meth, int(_f(req.get("B"), "Stichproben", 10, 100000, 1000)), int(req.get("seed") or 20261118),
                                   _f(req.get("level"), "Niveau", 0.5, 0.999, 0.9))
    out["method"] = meth
    out["q"] = {P: RL.quantile(best["m"], best["sigma0"], P) for P in (0.01, 0.05, 0.1, 0.5)}
    sz = req.get("size") or {}
    if sz.get("V1") not in (None, "") and sz.get("V2") not in (None, ""):
        spec = {"kind1": sz.get("kind1") or "zug", "V1": float(sz["V1"]), "Li1": sz.get("Li1") and float(sz["Li1"]),
                "L1": sz.get("L1") and float(sz["L1"]), "kind2": sz.get("kind2") or "zug", "V2": float(sz["V2"]),
                "Li2": sz.get("Li2") and float(sz["Li2"]), "L2": sz.get("L2") and float(sz["L2"])}
        out["size"] = RL.size_effect(best["sigma0"], best["m"], spec)
    keys = set(RL.REFS["weibull"] + RL.REFS["ranks"] + (RL.REFS["mle"] if meth == "mle" else []))
    if out.get("boot"):
        keys.update(RL.REFS["boot"])
    if out.get("size"):
        keys.update(RL.REFS["size"])
    out["refs"] = RF.listing(sorted(keys), req.get("lang", "de"))
    return out


# ----------------------------------------------------------------------------- Messunsicherheit (Runde U)
def _u_specs(req: dict, tool: str) -> dict:
    """Angaben der Seite für dieses Werkzeug: {Feldschlüssel: {"parts": [...]}} (Schlüssel ohne Werkzeugpräfix)."""
    pre = tool + "."
    return {k[len(pre):]: v for k, v in (req.get("unc") or {}).items() if str(k).startswith(pre) and isinstance(v, dict)}


def _u_eval(req: dict, model, ins: list[dict], unit: str, label: str, name: str):
    """Ein Ergebnis mit Unsicherheit nach dem gewählten Verfahren; None ohne unsichere Eingabe."""
    from labcalc import uncertainty as UN
    if not any(x.get("parts") for x in ins):
        return None
    m = req.get("unc_method") or {}
    lang = req.get("lang", "de")
    kw = dict(p=m.get("p") or UN.P_DEFAULT, k=m.get("k"), unit=unit, label=label, name=name, lang=lang)
    try:
        r = UN.evaluate(model, ins, m.get("method") or "gum", **kw)
        if not (r.get("u") or 0) > 0 and not (r.get("U") or 0) > 0:
            return None                              # hängt von keiner unsicheren Eingabe ab (z. B. Ac1 ohne Mn/Si-Angabe)
        if req.get("unc_compare") == name:
            r["compare"] = UN.compare(model, ins, **kw)
        return r
    except UN.UncError as e:
        return {"error": str(e), "name": name}


def L_(req: dict, de: str, en: str) -> str:
    return en if req.get("lang") == "en" else de


def _uin(specs: dict, key: str, sym: str, value, unit: str, label: str) -> dict:
    sp = specs.get(key) or {}
    return {"name": sym, "value": float(value), "unit": unit, "label": label, "parts": list(sp.get("parts") or []),
            **({"source": None, "note": sp.get("note")} if sp.get("note") else {})}


def bruch(req: dict, ctx: Ctx) -> dict:
    out = {}
    k = req.get("kq") or {}
    if k.get("P") not in (None, ""):
        out["kq"] = RL.k_q(k.get("geom") or "senb", _f(k["P"], "P_Q", 0), _f(k.get("B"), "B", 0), _f(k.get("W"), "W", 0),
                           _f(k.get("a"), "a", 0), float(k["S"]) if k.get("S") not in (None, "") else None,
                           float(k["Rp"]) if k.get("Rp") not in (None, "") else None,
                           float(k["Pmax"]) if k.get("Pmax") not in (None, "") else None)
    c = req.get("crack") or {}
    if c.get("KIc") not in (None, "") and c.get("sigma") not in (None, ""):
        out["crack"] = RL.critical_crack(_f(c["KIc"], "K_Ic", 0), _f(c["sigma"], "σ", 0), _f(c.get("Y"), "Y", 0, 10, 1))
        sig = np.linspace(0.2, 2.0, 60) * float(c["sigma"])
        out["crack"]["curve"] = {"sigma": sig.tolist(), "a_mm": [(float(c["KIc"]) / (float(c.get("Y") or 1) * s)) ** 2 / math.pi * 1e3 for s in sig]}
    us = _u_specs(req, "bruch")
    if us:
        unc = {}
        if out.get("kq"):
            geom, S_ = k.get("geom") or "senb", (float(k["S"]) if k.get("S") not in (None, "") else None)
            ins = [_uin(us, "kq.P", "P", k["P"], "kN", "P_Q"), _uin(us, "kq.B", "B", k["B"], "mm", "B"),
                   _uin(us, "kq.W", "W", k["W"], "mm", "W"), _uin(us, "kq.a", "a", k["a"], "mm", "a")]
            if S_ is not None and geom == "senb":
                ins.append(_uin(us, "kq.S", "S", S_, "mm", "S"))

            def kq_model(v):
                return RL.k_q(geom, v["P"], v["B"], v["W"], v["a"], v.get("S", S_))["K"]
            unc["kq"] = _u_eval(req, kq_model, ins, "MPa√m", "K_Q", "kq")
        if out.get("crack"):
            ins = [_uin(us, "crack.KIc", "KIc", c["KIc"], "MPa√m", "K_Ic"), _uin(us, "crack.sigma", "sigma", c["sigma"], "MPa", "σ"),
                   _uin(us, "crack.Y", "Y", c.get("Y") or 1, "", "Y")]
            unc["crack"] = _u_eval(req, {"expr": "(KIc/(Y*sigma))^2/pi*1000"}, ins, "mm", "a_c", "crack")
        out["unc"] = {k_: v for k_, v in unc.items() if v}
    out["refs"] = RF.listing(sorted(set(RL.REFS["e399"] + RL.REFS["crack"])), req.get("lang", "de"))
    return out


# ----------------------------------------------------------------------------- Härte
def haerte(req: dict, ctx: Ctx) -> dict:
    meth = req.get("method") or "HV"
    rows = req.get("indents") or []
    res = []
    for r in rows:
        try:
            F = _f(r.get("F"), "F", 0)
            if meth == "HV":
                v = HD.vickers(F, _f(r.get("d1"), "d1", 0), float(r["d2"]) if r.get("d2") not in (None, "") else None)
            elif meth == "HBW":
                v = HD.brinell(F, _f(r.get("D") or req.get("D"), "D", 0), _f(r.get("d1"), "d1", 0),
                               float(r["d2"]) if r.get("d2") not in (None, "") else None)
            elif meth == "HK":
                v = HD.knoop(F, _f(r.get("d1"), "d", 0))
            else:
                raise ToolError(f"Verfahren {meth} unbekannt")
            res.append({**v, "row": r})
        except (ToolError, HD.HardError) as e:
            res.append({"error": str(e), "row": r})
    vals = [x["value"] for x in res if "value" in x]
    out = {"method": meth, "rows": res}
    if vals:
        out["stats"] = HD.series(vals)
        conv = req.get("convert") or {}
        if conv.get("table"):
            tb = HD.parse_table(ctx.get(conv["table"], "hardtable")["obj"])
            out["table"] = {"scales": tb["scales"], "source": tb["source"], "n": tb["n"],
                            "name": ctx.get(conv["table"])["name"]}
            if conv.get("to"):
                out["converted"] = HD.convert(tb, out["stats"]["mean"], conv.get("from") or meth, conv["to"])
        elif meth == "HV":
            out["rule"] = HD.rule_of_thumb_Rm(out["stats"]["mean"])
    us = _u_specs(req, "haerte")
    okr = [x for x in res if "value" in x and x.get("d") is not None]
    if okr and (us or len(okr) >= 2):
        import numpy as np
        F0 = float(np.mean([float(x["row"]["F"]) for x in okr]))
        d0 = float(np.mean([x["d"] for x in okr]))
        Dball = float(req.get("D") or 10)
        ins = [{"name": "Hbar", "value": float(np.mean(vals)), "unit": meth, "label": L_(req, "Mittelwert der Eindrücke", "mean of the indents"),
                "parts": [{"kind": "repeats", "values": [x["value"] for x in okr]}] if len(okr) >= 2 else []},
               _uin(us, "F", "F", F0, "N", L_(req, "Prüfkraft", "test force")),
               _uin(us, "d", "d", d0, "mm", L_(req, "Diagonale bzw. Durchmesser", "diagonal or diameter"))]

        def h_model(v):                              # Mittelwert × Einfluss von Kraft und Längenmessung
            if meth == "HBW":
                g_ = lambda F_, d_: F_ / (Dball - np.sqrt(Dball ** 2 - d_ ** 2))   # noqa: E731
                return v["Hbar"] * g_(v["F"], v["d"]) / g_(F0, d0)
            return v["Hbar"] * (v["F"] / F0) * (d0 / v["d"]) ** 2
        r_ = _u_eval(req, h_model, ins, meth, L_(req, "Härte (Mittelwert)", "hardness (mean)"), "haerte")
        if r_:
            out["unc"] = {"haerte": r_}
    g = req.get("grain") or {}
    if g.get("L") not in (None, "") and g.get("N") not in (None, ""):
        out["grain"] = HD.grain_intercept(_f(g["L"], "Linienlänge", 0), _f(g["N"], "Schnittpunkte", 0), _f(g.get("M"), "Vergrösserung", 0, None, 1))
    elif g.get("NA") not in (None, ""):
        out["grain"] = HD.grain_planimetric(_f(g["NA"], "N_A", 0))
    hp = [r for r in (req.get("hp") or []) if r.get("d") not in (None, "") and r.get("s") not in (None, "")]
    if len(hp) >= 2:
        out["hp"] = HD.hall_petch([float(r["d"]) for r in hp], [float(r["s"]) for r in hp])
    keys = set(HD.REFS.get(meth, []))
    if out.get("rule"):
        keys.update(HD.REFS["rule"])
    if out.get("grain"):
        keys.update(HD.REFS["e112"])
    if out.get("hp"):
        keys.update(HD.REFS["hp"])
    out["refs"] = RF.listing(sorted(keys), req.get("lang", "de"))
    return out


# ----------------------------------------------------------------------------- Korrosion, Kriechen
def _col(tb: dict, k) -> np.ndarray:
    return np.array([float(v) if v is not None else np.nan for v in tb["columns"][int(k)]["values"]])


def _ocp(req: dict, ctx: Ctx) -> dict | None:
    """Ruhepotential aus einer zweiten Tabelle (Zeit, Potential); NOVA-Spalten am Namen, sonst die gewählten Spalten."""
    from labcalc import polarisation as PZ
    if not req.get("ocp_item"):
        return None
    tb = table({"item": req["ocp_item"]}, ctx)
    roles = tb["roles"]
    ct = req.get("ocp_colT") if req.get("ocp_colT") not in (None, "") else roles.get("t", 0)
    ce = req.get("ocp_colE") if req.get("ocp_colE") not in (None, "") else roles.get("E", 1)
    if int(ct) >= len(tb["columns"]) or int(ce) >= len(tb["columns"]):
        raise ToolError("OCP: Spalte fehlt")
    t, E = _col(tb, ct), _col(tb, ce)
    escale = {"V": 1, "mV": 1e-3}.get(req.get("ocp_Eunit") or req.get("Eunit") or "V", 1)
    E = E * escale
    try:
        o = PZ.ocp_summary(t, E, _f(req.get("ocp_window"), "OCP-Fenster", 1, 36000, 60), _f(req.get("drift_limit"), "Driftgrenze", 0, 1000, 1.0))
    except PZ.PolarisationError as e:
        raise ToolError(str(e)) from None
    o["name"] = tb.get("name")
    o["n_all"] = int(np.isfinite(t).sum())
    if roles.get("ocp") is not None:                               # Wert, den das Gerät selbst ausgibt
        dev = _col(tb, roles["ocp"])
        dev = dev[np.isfinite(dev)]
        if len(dev):
            o["E_device"] = float(dev[0])
    x, y = thin(t, E, n=2000)
    o["curve"] = {"t": x, "E": y}
    return o


def _cpt(req: dict, ctx: Ctx, area: float) -> dict | None:
    """Kritische Lochfrasstemperatur aus einer Temperaturrampe (ASTM G150): Tabelle mit Zeit, Temperatur, Strom."""
    from labcalc import polarisation as PZ
    if not req.get("cpt_item"):
        return None
    tb = table({"item": req["cpt_item"]}, ctx)
    roles = tb["roles"]
    ct = req.get("cpt_colt") if req.get("cpt_colt") not in (None, "") else roles.get("t", 0)
    cT = req.get("cpt_colT") if req.get("cpt_colT") not in (None, "") else 1
    ci = req.get("cpt_colI") if req.get("cpt_colI") not in (None, "") else roles.get("I", 2)
    if max(int(ct), int(cT), int(ci)) >= len(tb["columns"]):
        raise ToolError("CPT: Spalte fehlt")
    t, T, I = _col(tb, ct), _col(tb, cT), _col(tb, ci)
    j = CC._units_i(I, req.get("cpt_iunit") or req.get("iunit") or "A", area)
    level = _f(req.get("cpt_level"), "CPT-Kriterium", 0, None, 100.0)
    hold = _f(req.get("cpt_hold"), "CPT-Haltezeit", 0, 36000, 60.0)
    try:
        r = PZ.cpt_ramp(t, T, j, level, hold)
    except PZ.PolarisationError as e:
        raise ToolError("CPT: " + str(e)) from None
    m = np.isfinite(T) & np.isfinite(j)
    x, y = thin(T[m], np.abs(j[m]), n=1500)
    return {"result": r, "level": level, "hold_s": hold, "name": tb.get("name"), "curve": {"T": x, "j": y},
            "T_range": [float(np.nanmin(T)), float(np.nanmax(T))] if m.any() else None}


def _galvanic(req: dict, ctx: Ctx, Ef, jf, area: float, Ecorr: float, ref) -> dict | None:
    """Galvanische Reihe (Paar aus zwei Werkstoffen) und Kopplung mit einer zweiten gemessenen Kurve (Evans, EC-5)."""
    from labcalc import galvanic as GV
    from labcalc import polarisation as PZ
    out = {}
    try:
        if req.get("galv_self") and req.get("galv_partner"):
            ratio = _f(req.get("galv_ratio"), "Flächenverhältnis", 0, None) if req.get("galv_ratio") not in (None, "") else None
            c = GV.couple(req["galv_self"], req["galv_partner"], req.get("galv_env") or "normal", ratio)
            c["self"] = GV.find(req["galv_self"])["id"]
            sh = PZ.to_sce(0.0, ref)
            c["Ecorr_sce"] = Ecorr + sh if sh is not None else None
            out["series"] = c
        if req.get("couple_item"):
            tb = table({"item": req["couple_item"]}, ctx)
            ro = tb["roles"]
            ce = req.get("couple_colE") if req.get("couple_colE") not in (None, "") else ro.get("E", 0)
            ci = req.get("couple_colI") if req.get("couple_colI") not in (None, "") else ro.get("I", 1)
            if max(int(ce), int(ci)) >= len(tb["columns"]):
                raise ToolError("Kopplung: Spalte fehlt")
            E2 = _col(tb, ce) * {"V": 1, "mV": 1e-3}.get(req.get("Eunit") or "V", 1)
            A2 = _f(req.get("couple_area"), "Fläche des Partners", 0, None, 1)
            j2 = CC._units_i(_col(tb, ci), req.get("couple_iunit") or req.get("iunit") or "A", A2)
            try:
                sp = PZ.split_scan(E2)
                k = sp["fwd"]
            except PZ.PolarisationError:
                k = np.arange(len(E2))
            E2, j2 = E2[k], j2[k]
            ev = GV.evans(Ef, jf, area, E2, j2, A2)                        # µA/cm² × cm² = µA
            m2 = np.isfinite(E2) & np.isfinite(j2)
            o = np.argsort(E2[m2])
            x1, y1 = thin(np.asarray(Ef), np.abs(np.asarray(jf)) * area)
            x2, y2 = thin(E2[m2][o], np.abs(j2[m2][o]) * A2)
            ev.update(name=tb.get("name"), self={"E": x1, "I": y1}, partner={"E": x2, "I": y2})
            out["evans"] = ev
    except GV.GalvanicError as e:
        raise ToolError("Kopplung: " + str(e)) from None
    return out or None


def _refcurve(req: dict, ctx: Ctx, out: dict) -> dict | None:
    """Gespeicherte Messung als Referenzkurve (EC-13): gleiche Auswertung wie die Probe (Hinlauf, Tafel, Durchbruch),
    Abstand von E_corr, i_corr und E_b."""
    if not req.get("refcurve_item"):
        return None
    from labcalc import polarisation as PZ
    A = _f(req.get("refcurve_area"), "Fläche der Referenz", 0, None, _f(req.get("area"), "Fläche", 0, None, 1))
    rf = _eval_curve(req, ctx, req["refcurve_item"], A, out.get("j_b", 100.0), "Referenzkurve")
    me = {"Ecorr": out["Ecorr"], "icorr": out["icorr"], "Eb": (out.get("breakdown") or {}).get("E_b")}
    return {"name": rf["name"], "Ecorr": rf["Ecorr"], "icorr": rf["icorr"], "Eb": rf["Eb"], "area": A, "curve": rf["curve"],
            "compare": PZ.compare_reference(me, {k: rf[k] for k in ("Ecorr", "icorr", "Eb")})}


OVERLAY_MAX = 8


def _overlay(req: dict, ctx: Ctx, out: dict) -> dict | None:
    """Mehrere Proben in einem Bild (EC-5): jede weitere Kurve wie die Probe ausgewertet (Hinlauf, Tafel-Fenster,
    Durchbruchkriterium); über alle Proben Mittelwert und Standardabweichung (n − 1) von E_corr, lg i_corr und E_b."""
    ids = [x for x in dict.fromkeys(req.get("overlay_items") or []) if x and x != req.get("item")]
    if not ids:
        return None
    if len(ids) > OVERLAY_MAX:
        raise ToolError(f"Vergleich: höchstens {OVERLAY_MAX} weitere Kurven")
    A0 = _f(req.get("area"), "Fläche", 0, None, 1)
    areas = req.get("overlay_area") or {}
    name0 = table({"item": req["item"]}, ctx).get("name") if req.get("item") else None
    sam = [{"item": req.get("item") or "", "name": name0 or "Probe", "own": True, "Ecorr": out["Ecorr"], "icorr": out["icorr"],
            "Eb": (out.get("breakdown") or {}).get("E_b"), "ipass": (out.get("passive") or {}).get("j_pass"),
            "ba": out.get("ba"), "bc": out.get("bc"), "area": A0, "curve": out["curve"]}]
    for iid in ids:
        a = areas.get(iid)
        A = _f(a, "Fläche der Vergleichskurve", 0, None) if a not in (None, "") else A0
        sam.append({"item": iid, "own": False, **_eval_curve(req, ctx, iid, A, out.get("j_b", 100.0), "Vergleich")})
    seen = {}
    for s in sam:                                                  # gleiche Dateinamen unterscheidbar machen
        nm = str(s["name"] or "?")
        seen[nm] = seen.get(nm, 0) + 1
        s["label"] = nm if seen[nm] == 1 else f"{nm} ({seen[nm]})"
    return {"samples": sam, "stats": overlay_stats(sam)}


def overlay_stats(sam: list[dict]) -> dict:
    """Mittelwert und Standardabweichung (n − 1) von E_corr, lg i_corr und E_b; E_b nur über die Proben, die durchbrechen."""
    def ms(v):
        v = np.asarray([x for x in v if x is not None and np.isfinite(x)], float)
        if len(v) == 0:
            return {"n": 0, "mean": None, "s": None, "min": None, "max": None}
        return {"n": int(len(v)), "mean": float(v.mean()), "s": float(v.std(ddof=1)) if len(v) > 1 else None,
                "min": float(v.min()), "max": float(v.max()), "values": v.tolist()}
    lg = ms([math.log10(s["icorr"]) if s.get("icorr") and s["icorr"] > 0 else None for s in sam])
    return {"n": len(sam), "Ecorr": ms([s.get("Ecorr") for s in sam]), "lg_icorr": lg,
            "icorr_gm": 10 ** lg["mean"] if lg["mean"] is not None else None,
            "icorr_factor": 10 ** lg["s"] if lg.get("s") is not None else None, "Eb": ms([s.get("Eb") for s in sam])}


def _eval_curve(req: dict, ctx: Ctx, item: str, A: float, jb: float, what: str) -> dict:
    """Eine gespeicherte Polarisationskurve wie die Probe auswerten: Hinlauf, Tafel-Fenster, Passivbereich, Durchbruch."""
    from labcalc import polarisation as PZ
    tb = table({"item": item}, ctx)
    ro = tb["roles"]
    E = _col(tb, ro.get("E", 0)) * {"V": 1, "mV": 1e-3}.get(req.get("Eunit") or "V", 1)
    i = _col(tb, ro.get("I", 1))
    bad = np.zeros(len(E), bool)
    if ro.get("over") is not None:
        bad |= np.array([bool(str(s or "").strip()) for s in tb["columns"][ro["over"]]["text"]])
    if ro.get("Eappl") is not None:
        bad |= PZ.control_check(_col(tb, ro["Eappl"]) * {"V": 1, "mV": 1e-3}.get(req.get("Eunit") or "V", 1), E)
    try:
        sp = PZ.split_scan(E)
        use = np.zeros(len(E), bool)
        use[sp["fwd"]] = True
    except PZ.PolarisationError:
        use = np.ones(len(E), bool)
    use &= ~bad
    try:
        t = CC.tafel(E[use], i[use], req.get("iunit") or "A", A, _f(req.get("eta_min"), "η min", 0, 1, 0.05),
                     _f(req.get("eta_max"), "η max", 0, 2, 0.15), None, False, 0.02)
    except Exception as e:                                       # noqa: BLE001 – die Auswertung meldet ihre Fehler selbst
        raise ToolError(f"{what} {tb.get('name') or ''}: {e}".replace("  ", " ")) from None
    Ef, jf = np.asarray(t["E"]), np.asarray(t["j"])
    pas = PZ.passive_region(Ef, jf, t["Ecorr"], j_max=_f(req.get("j_pass_max"), "i_pass max", 0, None, 1000.0))
    br = PZ.breakdown(Ef, jf, t["Ecorr"], jb, E_from=pas["E0"] if pas else None)
    x, y = thin(Ef, jf)
    return {"name": tb.get("name"), "Ecorr": t["Ecorr"], "icorr": t["icorr"], "Eb": br["E_b"] if br else None,
            "ipass": pas["j_pass"] if pas else None, "ba": t.get("ba"), "bc": t.get("bc"), "area": A, "curve": {"E": x, "j": y}}


def _pourbaix(req: dict, Ecorr: float, ref) -> dict | None:
    """Potential-pH-Diagramm des gewählten Metalls mit dem gemessenen E_corr (auf SHE umgerechnet) beim angegebenen
    pH (EC-7)."""
    if not req.get("pb_metal"):
        return None
    from labcalc import polarisation as PZ
    from labcalc import pourbaix as PB
    r = PZ.references().get(ref or "")
    if r is None:
        raise ToolError("Pourbaix: Bezugselektrode angeben, E_corr wird auf die SHE-Skala umgerechnet")
    pH = _f(req.get("pb_pH"), "pH", -2, 16, 7.0)
    a = _f(req.get("pb_a"), "Aktivität der gelösten Spezies", 1e-12, 1, 1e-6)
    sh = float(r["E_vs_SHE"])
    try:
        d = PB.diagram(req["pb_metal"], a)
        st = PB.stable(req["pb_metal"], Ecorr + sh, pH, a)
    except PB.PourbaixError as e:
        raise ToolError("Pourbaix: " + str(e)) from None
    d["point"] = {**st, "E_meas": Ecorr, "shift": sh, "label": PB.pretty(st["f"])}
    return d


def _numlist(s, name: str) -> list:
    """Zahlen getrennt durch Leerzeichen oder Semikolon; Dezimalkomma erlaubt."""
    import re
    out = []
    for x in re.split(r"[;\s]+", str(s or "").strip()):
        if not x:
            continue
        try:
            v = float(x.replace(",", "."))
        except ValueError:
            raise ToolError(f"{name}: „{x}“ ist keine Zahl") from None
        if not math.isfinite(v):
            raise ToolError(f"{name}: „{x}“ ist keine Zahl")
        out.append(v)
    return out


def _coupon(req: dict, out: dict) -> dict | None:
    """Massenverlust gewogener Coupons (ASTM G1 §8.1, EC-6): Abtragsrate je Coupon, Mittel und Streuung, Vergleich mit
    der elektrochemischen Rate aus i_corr. Dichte aus dem Feld des Coupons, sonst die des Metalls oben."""
    import re
    from labcalc import corrosion as CO
    cc = None
    lines = [x for x in re.split(r"[\r\n]+", str(req.get("ml_clean") or "")) if x.strip()]
    if lines:
        rows = [_numlist(x, "Reinigungskurve") for x in lines]
        if any(len(r) != 2 for r in rows):
            raise ToolError("Reinigungskurve: je Zeile Zahl der Reinigungen und Massenverlust in mg")
        try:
            cc = CO.cleaning_cycles([r[0] for r in rows], [r[1] for r in rows])
        except CO.CorrosionError as e:
            raise ToolError("Reinigungskurve: " + str(e)) from None
        cc = {"W_B": cc["W_B"], "n_B": cc["n_B"], "AB": cc["AB"], "BC": cc["BC"], "n": len(rows), "split": cc["split"],
              "cycles": [r[0] for r in rows], "W": [r[1] for r in rows]}
    W = _numlist(req.get("ml_W"), "Massenverlust")
    if not W and cc:
        if cc["W_B"] < 0:
            raise ToolError("Reinigungskurve: Punkt B liegt bei negativem Massenverlust")
        W = [cc["W_B"]]
        cc["used"] = True
    if not W:
        return None
    A = _f(req.get("ml_A"), "Coupon-Fläche", 0)
    t = _f(req.get("ml_t"), "Auslagerungsdauer", 0)
    rho = req.get("ml_rho") if req.get("ml_rho") not in (None, "") else out.get("rho")
    rho = _f(rho, "Dichte", 0) if rho not in (None, "") else None
    if any(w < 0 for w in W):
        raise ToolError("Massenverlust: nicht negativ")
    try:
        per = [CO.mass_loss_rate(w / 1000.0, A, t, rho)["rates"] for w in W]
        mean = CO.mass_loss_rate(sum(W) / len(W) / 1000.0, A, t, rho)["rates"]
        rp = CO.replicates([p["mm/y"] for p in per]) if rho else None
        rf = CO.replicates([p["g/(m2·d)"] for p in per])
    except CO.CorrosionError as e:
        raise ToolError("Massenverlust: " + str(e)) from None
    r = {"W_mg": W, "n": len(W), "W_mean": sum(W) / len(W), "A": A, "t_h": t, "rho": rho,
         "rho_from": "coupon" if req.get("ml_rho") not in (None, "") else ("metal" if rho else None),
         "flux": mean["g/(m2·d)"], "flux_s": rf["s"], "per_flux": [p["g/(m2·d)"] for p in per]}
    if cc:
        r["clean"] = cc
    if rho:
        r.update(mm_a=mean["mm/y"], s=rp["s"], rsd=rp["rsd"], per_mm=[p["mm/y"] for p in per], mpy=mean["mpy"])
        ec = (out.get("rate") or {}).get("mm_a")
        if ec and mean["mm/y"] > 0:
            r["ec_mm_a"] = ec
            r["ratio"] = ec / mean["mm/y"]
    return r


def _cp(req: dict) -> dict | None:
    """Kathodischer Schutz nach DNV-RP-B401 (2010): Schutzstrombedarf und Netto-Anodenmasse (EC-6)."""
    if req.get("cp_A") in (None, ""):
        return None
    from labcalc import corrosion as CO
    try:
        return CO.cp_design(_f(req.get("cp_A"), "Geschützte Fläche", 0), _f(req.get("cp_tf"), "Auslegungsdauer", 0, 200, 25),
                            req.get("cp_depth") or "0-30", req.get("cp_climate") or "temperate", req.get("cp_coating") or None,
                            req.get("cp_anode") or "al_sw", req.get("cp_atype") or "long_standoff")
    except CO.CorrosionError as e:
        raise ToolError("Kathodischer Schutz: " + str(e)) from None


def korrosion(req: dict, ctx: Ctx) -> dict:
    from labcalc import polarisation as PZ
    E = req.get("E") or []
    i = req.get("i") or []
    Eappl = over = None
    roles = {}
    if req.get("item"):
        tb = table({"item": req["item"]}, ctx)
        roles = tb["roles"]
        ce = req.get("colE") if req.get("colE") not in (None, "") else roles.get("E", 0)
        ci = req.get("colI") if req.get("colI") not in (None, "") else roles.get("I", 1)
        if int(ce) >= len(tb["columns"]) or int(ci) >= len(tb["columns"]):
            raise ToolError("Spalte fehlt")
        E = tb["columns"][int(ce)]["values"]
        i = tb["columns"][int(ci)]["values"]
        if roles.get("Eappl") is not None and int(ce) == roles.get("E"):
            Eappl = _col(tb, roles["Eappl"])
        if roles.get("over") is not None:
            over = np.array([bool(str(s or "").strip()) for s in tb["columns"][roles["over"]]["text"]])
    E = np.array([float(v) if v is not None else np.nan for v in E])
    i = np.array([float(v) if v is not None else np.nan for v in i])
    escale = {"V": 1, "mV": 1e-3}.get(req.get("Eunit") or "V", 1)
    E = E * escale
    area = _f(req.get("area"), "Fläche", 0, None, 1)
    iunit = req.get("iunit") or "A"
    # Punkte, die in keinen Ausgleich gehören: Gerätemeldung "Overload" und nicht gehaltenes Potential
    lost = PZ.control_check(Eappl * escale, E) if Eappl is not None else np.zeros(len(E), bool)
    if over is None or len(over) != len(E):
        over = np.zeros(len(E), bool)
    bad = lost | over
    # Zyklischer Scan (ASTM G61): Tafel, Passivbereich und Durchbruch nur aus dem Hinlauf, der Rücklauf getrennt
    try:
        sp = PZ.split_scan(E)
    except PZ.PolarisationError:
        sp = {"rev": np.array([], int), "fwd": np.arange(len(E))}
    fwd = np.zeros(len(E), bool)
    fwd[sp["fwd"]] = True
    if len(sp["rev"]):
        fwd[sp["rev"][1:]] = False
    use = fwd & ~bad
    out = CC.tafel(E[use], i[use], iunit, area,
                   _f(req.get("eta_min"), "η min", 0, 1, 0.05), _f(req.get("eta_max"), "η max", 0, 2, 0.15),
                   float(req["Ecorr"]) if req.get("Ecorr") not in (None, "") else None, bool(req.get("bv")),
                   _f(req.get("eta_fit"), "η Butler–Volmer", 0.002, 0.5, 0.02))
    Ef, jf = np.asarray(out.pop("E")), np.asarray(out.pop("j"))          # µA/cm², sortiert, ohne die Ausreisser
    x, y = thin(Ef, jf)
    out["curve"] = {"E": x, "j": y}
    jall = CC._units_i(i, iunit, area)
    okp = np.isfinite(E) & np.isfinite(jall)
    if bad.any():
        out["flags"] = {"n_lost": int((lost & okp).sum()), "n_over": int((over & okp).sum()),
                        "lost": {"E": E[lost & okp].tolist(), "j": jall[lost & okp].tolist()},
                        "over": {"E": E[over & okp].tolist(), "j": jall[over & okp].tolist()}}
    out["E_max"] = float(np.nanmax(E)) if okp.any() else None
    out["n_points"] = int(okp.sum())
    # Passivbereich, Durchbruch, Transienten (labcalc.polarisation)
    Ec = out["Ecorr"]
    pas = PZ.passive_region(Ef, jf, Ec, j_max=_f(req.get("j_pass_max"), "i_pass max", 0, None, 1000.0))
    jb = _f(req.get("j_b"), "Durchbruchkriterium", 0, None, 100.0)
    br = PZ.breakdown(Ef, jf, Ec, jb, E_from=pas["E0"] if pas else None)
    if pas:
        out["passive"] = pas
    if br:
        out["breakdown"] = br
    hi = min(br["E_b"] + 0.5, float(Ef.max())) if br else float(Ef.max())
    tp = PZ.transient_points(Ef, jf, Ec + 0.03, hi)
    out["transients"] = int(tp.sum())
    if tp.any():
        out["transient_pts"] = {"E": Ef[tp].tolist(), "j": jf[tp].tolist()}
    out["j_b"] = jb
    if len(sp["rev"]):
        cy = PZ.cyclic(E, jall, ok=~bad, Ecorr=Ec, Eb=br["E_b"] if br else None)
        if cy:
            rx, ry = thin(np.asarray(cy["rev"]["E"]), np.asarray(cy["rev"]["j"]))
            cy["rev"] = {"E": rx, "j": ry}
            out["cyclic"] = cy
    if req.get("pren_Cr") not in (None, ""):
        try:
            out["pren"] = PZ.pren(_f(req.get("pren_Cr"), "Cr", 0, 100, 0), _f(req.get("pren_Mo"), "Mo", 0, 100, 0),
                                  _f(req.get("pren_N"), "N", 0, 100, 0), _f(req.get("pren_W"), "W", 0, 100, 0),
                                  req.get("pren_form") or "N16")
        except PZ.PolarisationError as e:
            raise ToolError("PREN: " + str(e)) from None
    cpt = _cpt(req, ctx, area)
    if cpt:
        out["cpt"] = cpt
    out["eta"] = [_f(req.get("eta_min"), "η min", 0, 1, 0.05), _f(req.get("eta_max"), "η max", 0, 2, 0.15)]   # Tafel-Fenster
    out["eta_fit"] = _f(req.get("eta_fit"), "η Butler–Volmer", 0.002, 0.5, 0.02)
    # Bezugselektrode, Elektrolyt, Einordnung
    ref = req.get("ref") or None
    if ref and ref not in PZ.references():
        raise ToolError(f"Bezugselektrode {ref} unbekannt")
    out["ref"] = ref
    gal = _galvanic(req, ctx, Ef, jf, area, Ec, ref)
    if gal:
        out["galvanic"] = gal
    pb = _pourbaix(req, Ec, ref)
    if pb:
        out["pourbaix"] = pb
    rc = _refcurve(req, ctx, out)
    if rc:
        out["refcurve"] = rc
    ov = _overlay(req, ctx, out)
    if ov:
        out["overlay"] = ov
    # Ruhepotential
    o = _ocp(req, ctx)
    if o:
        o["dE_corr"] = Ec - o["E_end"]
        o["Ecorr_pdp"] = Ec
        o["ref"] = ref
        out["ocp"] = o
    out["electrolyte"] = req.get("electrolyte") or "other"
    if req.get("ident", True):
        obs = {"Ecorr": Ec, "passive": bool(pas), "ipass": pas["j_pass"] if pas else None,
               "Eb": br["E_b"] if br else None, "transients": out["transients"], "icorr": out["icorr"],
               "hysteresis": (out.get("cyclic") or {}).get("hysteresis"), "ba": out.get("ba"), "bc": out.get("bc"),
               "pren": PZ.pren(**out["pren"]["composition"])["PREN"] if out.get("pren") else None}   # windows in the 16 N form
        wts = {k: _f(x, "Gewicht " + k, 0, 100, 1.0) for k, x in (req.get("id_weights") or {}).items() if x not in (None, "")}
        try:
            own = req.get("user_classes") or None
            if not own and str(req.get("user_classes_json") or "").strip():
                own = PZ.import_classes(req["user_classes_json"])
            ide = PZ.identify(obs, out["electrolyte"], ref, out["E_max"], wts, own)
        except PZ.PolarisationError as e:
            raise ToolError(str(e)) from None
        lang = req.get("lang", "de")
        for c in ide["candidates"][:5]:                           # Abtragsrate, falls es dieses Metall wäre
            if c.get("metal") in CC.VALENCE:
                m = CC.equivalent_weight(c["metal"])
                if m.get("rho"):
                    c["rate"] = CC.corrosion_rate(out["icorr"], m["EW"], m["rho"])
        out["ident"] = ide
    EW, rho = req.get("EW"), req.get("rho")
    if req.get("metal"):
        m = CC.equivalent_weight(req["metal"])
        EW, rho = EW or m["EW"], rho or m["rho"]
        out["metal"] = m
    if EW and rho:
        out["rate"] = CC.corrosion_rate(out["icorr"], float(EW), float(rho))
        out["EW"], out["rho"] = float(EW), float(rho)
    ml = _coupon(req, out)
    if ml:
        out["coupon"] = ml
    cp = _cp(req)
    if cp:
        out["cp"] = cp
    keys = set(CC.REFS["tafel"] + (CC.REFS["rp"] if out.get("Rp") else []) + (CC.REFS["rate"] if out.get("rate") else []))
    if out.get("ocp"):
        keys.update(CC.REFS["ocp"])
    if out.get("passive") or out.get("breakdown"):
        keys.update(CC.REFS["pdp"])
    for k in ("cyclic", "cpt", "pren"):
        if out.get(k):
            keys.update(CC.REFS[k])
    g = out.get("galvanic") or {}
    if g.get("series"):
        keys.update(CC.REFS["galvanic"])
    if g.get("evans"):
        keys.update(CC.REFS["evans"])
    if out.get("pourbaix"):
        keys.update(CC.REFS["pourbaix"])
    if out.get("coupon"):
        keys.update(CC.REFS["massloss"])
    if out.get("cp"):
        keys.update(CC.REFS["cp"])
    if out.get("pren") and out["pren"]["form"] != "N16":
        keys.update(CC.REFS["pren_" + out["pren"]["form"]])
    if out.get("ident"):
        keys.update(CC.REFS["ident"])
        for c in out["ident"]["candidates"][:3]:
            keys.update(c.get("src") or [])
        r = PZ.references().get(ref or "")
        if r:
            keys.update(r.get("src") or [])
    out["refs"] = RF.listing(sorted(k for k in keys if RF.known(k)), req.get("lang", "de"))
    return out


def kriechen(req: dict, ctx: Ctx) -> dict:
    out = {}
    rows = [r for r in (req.get("rows") or []) if r.get("s") not in (None, "") and r.get("T") not in (None, "")]
    lmp_rows = [r for r in rows if r.get("t") not in (None, "")]
    if len(lmp_rows) >= 3:
        Cv = None if req.get("fitC") else _f(req.get("C"), "C", 1, 60, 20)
        fit = CC.lmp_fit([float(r["s"]) for r in lmp_rows], [float(r["T"]) for r in lmp_rows],
                         [float(r["t"]) for r in lmp_rows], Cv, int(req.get("deg") or 2))
        fit["curve"] = CC.lmp_curve(fit)
        out["lmp"] = fit
        pr = req.get("predict") or {}
        if pr.get("s") not in (None, "") and pr.get("T") not in (None, ""):
            out["predict"] = CC.lmp_predict(fit, _f(pr["s"], "σ", 0), _f(pr["T"], "T"))
    nr = [r for r in rows if r.get("rate") not in (None, "")]
    if len(nr) >= 2:
        out["norton"] = CC.norton_fit([float(r["rate"]) for r in nr], [float(r["s"]) for r in nr],
                                      [float(r["T"]) for r in nr])
        out["norton"]["points"] = [{"s": float(r["s"]), "T": float(r["T"]), "rate": float(r["rate"])} for r in nr]
    keys = set((CC.REFS["lmp"] if out.get("lmp") else []) + (CC.REFS["norton"] if out.get("norton") else []))
    out["refs"] = RF.listing(sorted(keys), req.get("lang", "de"))
    return out


def gitter(req: dict, ctx: Ctx) -> dict:
    """KG: Gitterausschnitt eines Werkstoffs bei T (gitter.build) mit den Quellen als Liste."""
    lang = req.get("lang", "de")
    out = GT.build(req, lang)
    out["refs"] = RF.listing(out["refs"], lang)
    return out


def _mechanism(mid: str, lang: str, seed: int, n: int) -> dict:
    """Bildfolge eines Mechanismus (werk.gefuege) im Format der Wärmebehandlung: frames mit panels."""
    from . import gefuege as GF
    if mid not in GF.MECHANISMS:
        raise ToolError(f"Mechanismus „{mid}“ unbekannt")
    if not 12 <= n <= 60:
        raise ToolError("Bilder zwischen 12 und 60")
    de = lang != "en"
    m = GF.mechanism(mid, lang, seed, n)
    frames = []
    for f in m["frames"]:
        p = {**f["panel"], "id": "mech", "title": m["name"], "caption": f["caption"]}
        frames.append({"f": f["f"], "t": None, "T": None, "label": f["label"], "caption": f["caption"],
                       "statements": [f["caption"]], "panels": [p]})
    return {"mech": mid, "name": m["name"], "frames": frames, "refs_keys": list(m["refs_keys"]),
            "notes": [("Schematische Bildfolge: Geometrie und Abläufe nach den Quellen angedeutet, nicht berechnet."
                       if de else "Schematic sequence: geometry and course indicated after the sources, not computed.")]}


def _atlas(cid: str, lang: str, seed: int) -> dict:
    """Ein Gefügebestandteil des Atlas: Skizze und Steckbrief."""
    from . import gefuege as GF
    if cid not in GF.CONSTITUENTS:
        raise ToolError(f"Gefügebestandteil „{cid}“ unbekannt")
    de = lang != "en"
    info = GF.info(cid, de)
    sk = GF.sketch(cid, seed, de)
    return {"atlas": cid, "info": info, "name": info["name"], "refs_keys": list(info["refs"]), "statements": [],
            "panels": [{"kind": "sketch", "id": "atlas", "title": info["name"], "sketch": sk, "caption": info["what"]}],
            "notes": []}


def struktur(req: dict, ctx: Ctx) -> dict:
    """Struktur eines Werkstoffs bei T (struktur.build) oder entlang einer Wärmebehandlung (struktur.temper)."""
    lang = req.get("lang", "de")
    seed = int(req.get("seed", 1) or 1)
    mode = req.get("mode")
    if mode == "mech":
        out = _mechanism(str(req.get("mech") or "bain"), lang, seed, int(req.get("frames", 24) or 24))
        out["refs"] = RF.listing(out["refs_keys"], lang)
        return out
    if mode == "atlas":
        out = _atlas(str(req.get("gef") or "perlit"), lang, seed)
        out["refs"] = RF.listing(out["refs_keys"], lang)
        return out
    mid = str(req.get("material") or "")
    if not mid:
        raise ToolError("Werkstoff wählen")
    tp = req.get("temper")
    if tp:
        out = SK.temper(mid, list(tp.get("steps") or []), lang, seed, tp.get("kind"))
        out["name"] = SK._mat_name(mid, lang)[0]
    else:
        n = int(req.get("n", 5) or 5)
        if not 3 <= n <= 7:
            raise ToolError("Zellen je Kante zwischen 3 und 7")
        out = SK.build(mid, _f(req.get("T", 20), "T", -273.15, 4000, 20), lang, seed, n)
    out["refs"] = RF.listing(list(dict.fromkeys(out.get("refs_keys", []) + out.get("q", []))), lang)
    return out


def kompendium(req: dict, ctx: Ctx) -> dict:
    """Kompendium: mit ``id`` ein Eintrag samt Quellen und Prüfstatus, mit ``statement`` eine einzelne Aussage,
    sonst die Liste aller Einträge."""
    from . import kompendium as KP
    lang = req.get("lang", "de")
    if req.get("statement"):
        return {"statement": KP.statement(str(req["statement"]), lang)}
    if req.get("id"):
        return {"entry": KP.entry(str(req["id"]), lang)}
    return {"index": KP.index(lang), "groups": KP.groups(lang)}


_RATIO = {"%", "‰", "ppm", "ppb"}
_ANGLE = {"°", "rad", "mrad", "gon"}


def _dimless_class(unit: str) -> str:
    return "ratio" if unit in _RATIO else "angle" if unit in _ANGLE else "plain"


def einheit(req: dict, ctx: Ctx) -> dict:
    """Wert (z. B. aus dem Projektindex) in die Einheit eines Eingabefelds umrechnen. Verschiedene Grössenarten werden
    abgelehnt; auch unter den dimensionslosen zählen Zahl, Anteil (%) und Winkel (°) als verschieden."""
    from labcalc import units as U
    try:
        v = float(req.get("value"))
    except (TypeError, ValueError):
        raise ToolError("Kein Zahlenwert") from None
    if not math.isfinite(v):
        raise ToolError("Kein Zahlenwert")
    a, b = str(req.get("from") or "").strip(), str(req.get("to") or "").strip()
    name = lambda u: u or "ohne Einheit"
    u = req.get("u")
    if a == b:
        return {"value": v, "unit": b, "converted": False, **({"u": abs(float(u))} if u is not None else {})}
    if not U.compatible(a, b):
        raise ToolError(f"Einheit passt nicht: {name(a)} lässt sich nicht in {name(b)} umrechnen")
    if U.deq(U.parse_unit(a)[1], U.D0) and _dimless_class(a) != _dimless_class(b):
        raise ToolError(f"Einheit passt nicht: {name(a)} und {name(b)} sind verschiedene Grössen")
    out = float(f"{float(U.from_si(U.to_si(v, a), b)):.10g}")
    res = {"value": out, "unit": b, "converted": True}
    if u is not None:
        res["u"] = float(f"{abs(float(U.from_si(U.to_si(float(u), a, diff=True), b, diff=True))):.10g}")
    return res


def finden(req: dict, ctx: Ctx) -> dict:
    """Die eine Suche über Werkzeuge, Ansichten, Werkstoffe, Diagramme, Phasen und Kompendium."""
    from . import finder as FD
    limit = int(_f(req.get("limit"), "limit", 1, 200, 8))
    return FD.search(str(req.get("q") or ""), req.get("lang", "de"), limit, req.get("kinds"))


DISPATCH = {"auswahl": auswahl, "karten": karten, "werkstoff": werkstoff, "bezeichnung": bezeichnung, "suche": suche, "kristall": kristall, "gitter": gitter, "struktur": struktur, "phasen_liste": phasen_liste,
            "xrd": xrd, "phasen": phasen, "stahl": stahl, "laminat": laminat, "ermuedung": ermuedung,
            "weibull": weibull, "bruch": bruch, "haerte": haerte, "korrosion": korrosion, "kriechen": kriechen,
            "table": table, "kompendium": kompendium, "finden": finden, "einheit": einheit,
            "elektrochemie": lambda req, ctx: _echem().elektrochemie(req, ctx)}


def _echem():
    from . import echem as EC
    return EC


def _finite(o) -> None:
    """NaN oder ∞ in einer Anfrage sind nie eine gültige Eingabe."""
    if isinstance(o, float):
        if not math.isfinite(o):
            raise ToolError("Eingabe enthält einen ungültigen Zahlenwert")
    elif isinstance(o, dict):
        for v in o.values():
            _finite(v)
    elif isinstance(o, list):
        for v in o:
            _finite(v)


def run(name: str, req: dict, ctx: Ctx) -> dict:
    fn = DISPATCH.get(name)
    if fn is None:
        raise LookupError(f"Werkzeug „{name}“ unbekannt")
    _finite(req or {})
    try:
        out = fn(req or {}, ctx)
    except ERRORS:
        raise
    except (TypeError, ValueError, ArithmeticError, np.linalg.LinAlgError) as e:   # leeres Feld, Text statt Zahl, Wert ausserhalb des Definitionsbereichs
        logging.getLogger("werkstoffe").info("%s: %s: %s", name, type(e).__name__, e)
        raise ToolError("Eingabe unvollständig oder nicht auswertbar: bitte die Felder prüfen."
                        if (req or {}).get("lang") != "en" else "Input incomplete or not computable: please check the fields.") from e
    if name in TOOLS:                                    # Quellen und Kompendiumseintrag je Ansicht
        from . import views as VW
        VW.annotate(name, out, req or {}, (req or {}).get("lang", "de"))
    return out
