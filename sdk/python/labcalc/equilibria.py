"""Gleichgewichte mehrerer Metallionen und Liganden mit Niederschlägen.

Modell: Komponenten sind die Metallionen, die vollständig deprotonierten Liganden und H⁺. Jede Spezies MₚL_qHₕ hat eine
Gesamtkonstante lg β für p M + q L + h H ⇌ MₚL_qHₕ; OH zählt als H₋₁ (über pKw). Die Konstanten stammen aus NIST SRD 46: jede
Definition wird gelesen (srd46.parse_def) und, wenn nötig, über andere Konstanten auf die Komponenten zurückgeführt
(stufenweise → gesamt). Mehrkernige, protonierte, deprotonierte und Hydroxokomplexe sind damit enthalten, soweit sie
tabelliert sind.

Lösung bei gegebenem pH: Die Massenbilanzen mit Niederschlägen sind die Bedingungen eines konvexen Minimums,
    min Σⱼ cⱼ(x) − Σᵢ Tᵢ xᵢ   mit xᵢ = ln[Komponente i],  Nebenbedingung je Feststoff k: lg IAPₖ ≤ lg Kₖ;
die ausgefallenen Mengen nₖ ≥ 0 sind die Multiplikatoren. Das Minimum ist eindeutig. Gelöst wird mit Newton-Schritten und einer
Auswahl der Bodenkörper nach der Phasenregel (übersättigten Feststoff hinzunehmen, einen mit negativer Menge weglassen), wie in
MINEQL und PHREEQC. Ohne vorgegebenen pH folgt er aus der Ladungsbilanz (Bisektion).

Nicht enthalten: Redoxreaktionen, Kinetik, Mitfällung, gemischte Komplexe mit zwei verschiedenen Liganden, Aktivitäts-
koeffizienten ausser der Umrechnung der Konstanten auf eine Ionenstärke (srd46, bis 0,5 mol/L).
"""
from __future__ import annotations

import math
import re
from fractions import Fraction

import numpy as np

from . import chem as C
from . import srd46 as N
from . import substances as S

REFS = ["srd46"]
OH_ID = "10076"
LN10 = math.log(10.0)
SOLIDS = ("fresh", "stable", "none")
_SUBOUT = str.maketrans("0123456789-.", "₀₁₂₃₄₅₆₇₈₉₋.")


class EquilibriumError(C.ChemError):
    pass


# ----------------------------------------------------------------------------- Spezies und Konstanten
def _lab(n) -> str:
    n = Fraction(n)
    return "" if n == 1 else (str(int(n)) if n.denominator == 1 else f"{float(n):g}")


def species_name(metal: str | None, lig: str | None, p, q, h, oxide: str = "") -> str:
    """Name in Klartext mit tiefgestellten Zahlen: Cu₂(tartrate)₂, Cu(OH)₂, CuH(EDTA), Cu₂H₋₁(tartrate)₂."""
    sub = lambda n: _lab(n).translate(_SUBOUT)                        # noqa: E731
    if oxide:
        return oxide
    out = f"{metal}{sub(p)}" if p else ""
    if h > 0:
        out += f"H{sub(h)}"
    elif h < 0 and q:
        out += "H" + ("₋₁" if h == -1 else sub(h))
    elif h < 0:
        out += f"(OH){sub(-h)}" if p else ("OH" if h == -1 else f"(OH){sub(-h)}")
    if q:
        out += f"({lig}){sub(q)}" if (p or h) else f"{lig}{sub(q)}"
    return out


def _lig_symbol(text: str) -> str:
    """Ligandname ohne Ladung, für die Namen der Komplexe: Cl- -> Cl, SO4^2- -> SO4."""
    return re.sub(r"(\^\d*[-−+]|[⁰¹²³⁴⁵⁶⁷⁸⁹]*[⁻⁺]|[-−+])$", "", text.strip()) or text.strip()


def _metal_symbol(text: str) -> str:
    return re.sub(r"\s*\(?[\^⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]*\d*[+-]?\)?$", "", text.strip()) or text


def _solid_form(text: str, sym: str, p, h) -> tuple[str, str]:
    """(Modifikation, Oxidname) eines Feststoffs aus der Definition: „[MOOH(s,alpha)]“ -> ("alpha", "FeOOH")."""
    m = re.search(r"\(s,\s*([^)]*)\)", text)
    form = (m.group(1) if m else "").translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789"))
    body = text.split("/")[-1]
    ox = ""
    if "MOOH" in body:
        ox = f"{sym}OOH"
    elif "M₂O₃" in body:
        ox = f"{sym}₂O₃"
    elif "M₂O" in body:
        ox = f"{sym}₂O"
    elif "MO₂" in body:
        ox = f"{sym}O₂"
    elif re.search(r"\[MO\(", body):
        ox = f"{sym}O"
    return form, ox


def _pick(values: list[dict], T: float, I: float | None) -> dict:
    v = S.choose(values, T, I)
    return dict(v, value_src=v.get("value_src", v["value"]), I_mode=v.get("I_mode") or "table")


_MODE_ORDER = {"measured": 0, "table": 0, "input": 0, "converted": 1, "nearest": 2}


def _reactions(mids: list[str], lid: str, T: float, I: float | None) -> list[dict]:
    """Alle lesbaren Definitionen für Metall und Ligand mit dem gewählten Wert."""
    d, groups = S._srd(), {}
    oh = lid == OH_ID
    zL = d["ligands"][lid].get("Lq")
    if zL is None and not oh:
        return []
    for r in S._srd_by_ligand().get(lid, []):
        if r[1] not in mids or r[3] != "K":
            continue
        text = d["defs"].get(r[2], "")
        parsed = N.parse_def(text, oh)
        if parsed is None or any(ph == "g" for _, ph, _ in parsed):
            continue
        zM = d["metals"][r[1]]["charge"] if r[1] in d["metals"] else 0
        v = S._val(r[6], kind="lgK", source="srd46", T=S._fT(r[4]), I=S._fT(r[5]), quality="kritisch ausgewählt",
                   ref=S._srd_ref(lid, r[1]), extra={"def": text, "dz2": N.dz2(parsed, zM, zL or 0)})
        groups.setdefault((text, parsed), []).append(v)
    return [{"def": t, "parsed": p, "v": _pick(vals, T, I)} for (t, p), vals in groups.items()]


def _close(known: dict, reactions: list[dict]) -> None:
    """Gesamtkonstanten aus Definitionen mit genau einer unbekannten gelösten Spezies, bis nichts mehr dazukommt."""
    left = [r for r in reactions if not any(ph for _, ph, _ in r["parsed"])]
    while True:
        found = {}
        for r in left:
            new = [(s, n) for s, _, n in r["parsed"] if s not in known]
            if len(new) != 1:
                continue
            s, n = new[0]
            lg = (r["v"]["value"] - sum(float(m) * known[t]["lgb"] for t, _, m in r["parsed"] if t != s)) / float(n)
            deps = [known[t] for t, _, _ in r["parsed"] if t != s]
            steps = 1 + max([x["steps"] for x in deps] or [0])
            path = [r["v"]] + [w for x in deps for w in x["path"]]
            rank = (_MODE_ORDER[r["v"]["I_mode"]], steps, abs(float(n)))
            if s not in found or rank < found[s][0]:
                found[s] = (rank, {"lgb": lg, "steps": steps, "path": list({id(w): w for w in path}.values())})
        if not found:
            return
        known.update({s: x for s, (_, x) in found.items()})


def _src(path: list[dict]) -> list[dict]:
    return [{"def": v.get("def") or v.get("label"), "value": v["value"], "value_src": v.get("value_src"), "I": v.get("I"),
             "T_C": v.get("T_C"), "I_mode": v.get("I_mode"), "ref": v.get("ref")} for v in path]


def parse_list(text) -> list[tuple[str, float]]:
    """„0,01 M Cu2+; 0,005 M Ni2+“ oder „Cu2+ 0,01; Ni2+ 5e-3“ -> [(Name, mol/L)]."""
    if not isinstance(text, str):
        return [(str(a).strip(), float(c)) for a, c in text or []]
    out = []
    num = r"(\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?)"
    unit = r"(M|mM|[µu]M|mol/L|mmol/L)"
    fac = {"M": 1.0, "mol/L": 1.0, "mM": 1e-3, "mmol/L": 1e-3, "µM": 1e-6, "uM": 1e-6, "": 1.0}
    for part in re.split(r"[;\n]+", text):
        p = part.strip()
        if not p:
            continue
        m = re.fullmatch(num + r"\s*" + unit + r"?\s+(.+)", p)
        if m:
            c, u, name = m.groups()
        else:
            m = re.fullmatch(r"(.+?)\s*[:=]?\s+" + num + r"\s*" + unit + r"?", p)
            if not m:
                raise EquilibriumError(f"„{p}“ nicht lesbar: Konzentration und Stoff angeben, z. B. 0,01 M Cu2+")
            name, c, u = m.groups()
        out.append((name.strip(), float(c.replace(",", ".")) * fac[u or ""]))
    return out


def parse_own(text: str | None) -> list[dict]:
    """Eigene Konstanten, eine je Zeile: „Ni2+ | DMG | 1 2 0 | 23,8 | s“ = lg β für p M + q L + h H ⇌ Spezies; „s“ = Feststoff."""
    out = []
    for line in re.split(r"[\n;]+", text or ""):
        if not line.strip():
            continue
        f = [x.strip() for x in line.split("|")]
        try:
            p, q, h = (Fraction(x.replace(",", ".")) for x in f[2].split())
            lg = float(f[3].replace(",", ".").replace("−", "-"))
        except (IndexError, ValueError):
            raise EquilibriumError(f"Eigene Konstante „{line.strip()}“ nicht lesbar; Form: Metall | Ligand | p q h | lg β | s") from None
        if p < 0 or q < 0 or not (p or q):
            raise EquilibriumError(f"Eigene Konstante „{line.strip()}“: p und q müssen ≥ 0 sein, eines davon > 0")
        out.append({"metal": f[0], "ligand": f[1], "pqh": (p, q, h), "lgb": lg, "solid": len(f) > 4 and f[4].lower().startswith("s")})
    return out


def build(metals: list[tuple[str, float]], ligands: list[tuple[str, float]], T_C: float = 25.0, I: float | None = None,
          solids: str = "fresh", own=None) -> dict:
    """System aus Metallionen und Liganden: Spezies und Feststoffe mit lg β, Ladung und Herkunft.
    solids: „fresh“ löslichste tabellierte Form (frisch gefällt, kein Oxid), „stable“ stabilste Form, „none“ ohne Fällung."""
    from . import speciation as SP
    if solids not in SOLIDS:
        raise EquilibriumError("Fällung: fresh, stable oder none")
    if I is not None and not 0 <= I <= 20:
        raise EquilibriumError("Ionenstärke zwischen 0 und 20 mol/L angeben")
    if not metals:
        raise EquilibriumError("Mindestens ein Metallion mit Konzentration angeben")
    for name, c in list(metals) + list(ligands):
        if not (c > 0 and math.isfinite(c)):
            raise EquilibriumError(f"Konzentration von {name} muss > 0 sein")
    notes, d = [], S._srd()
    if not d:
        raise EquilibriumError("NIST SRD 46 ist nicht installiert (tools/fetch_optional_data.py srd46)")
    own = parse_own(own) if isinstance(own, str) else list(own or [])
    Ms = []
    for name, c in metals:
        mids = S._metal_ids(name)
        z = SP._charge(name) or (d["metals"][mids[0]]["charge"] if mids else 0)
        if z <= 0:
            raise EquilibriumError(f"{name}: Metallion mit positiver Ladung angeben, z. B. Cu2+")
        sym = d["metals"][mids[0]]["formula"] if mids else _metal_symbol(name)
        if any(m["sym"] == sym and m["z"] == z for m in Ms):
            raise EquilibriumError(f"{name} ist doppelt angegeben")
        Ms.append({"name": name, "sym": sym, "z": z, "c": c, "ids": mids})
    if len({m["sym"] for m in Ms}) < len(Ms):                         # Fe2+ und Fe3+: Ladung im Namen
        for m in Ms:
            m["sym"] = f"{m['sym']}({'I II III IV V VI VII VIII'.split()[m['z'] - 1]})"
    Ls = []
    for name, c in ligands:
        ids = S._ligand_ids(name)
        if ids == [OH_ID]:
            notes.append("OH⁻ ist immer im Modell (aus dem pH) und braucht keine Konzentration.")
            continue
        sys_ = S.ligand_system(name, T_C, I)
        if not sys_:
            raise EquilibriumError(f"Ligand „{name}“ nicht in NIST SRD 46 gefunden")
        if not sys_["complete"] or sys_["zL"] is None:
            raise EquilibriumError(f"keine vollständigen Protonierungskonstanten für den Liganden {name}")
        if any(x["id"] == sys_["id"] for x in Ls):
            raise EquilibriumError(f"{name} ist doppelt angegeben")
        Ls.append({"name": name, "sym": _lig_symbol(name), "id": sys_["id"], "z": sys_["zL"], "n": sys_["n"], "c": c, "steps": sys_["steps"], "full": sys_["name"]})
        notes += [f"{name}: {n}" for n in sys_["notes"]]
    kw = _pick(S._srd_pka(OH_ID), T_C, I)
    kw["def"] = "[H₂O]/[H][OH]"
    nc = len(Ms) + len(Ls)
    species, solid, nopair = [], [], []

    def add(lst, im, il, pqh, lgb, path, **kw_):
        nu = [Fraction(0)] * nc
        if im is not None:
            nu[im] = pqh[0]
        if il is not None:
            nu[len(Ms) + il] = pqh[1]
        M, L = (Ms[im] if im is not None else None), (Ls[il] if il is not None else None)
        z = (pqh[0] * M["z"] if M else 0) + (pqh[1] * L["z"] if L else 0) + pqh[2]
        e = {"name": kw_.pop("name", "") or species_name(M and M["sym"], L and L["sym"], *pqh, oxide=kw_.pop("oxide", "")), "metal": im, "ligand": il,
             "p": float(pqh[0]), "q": float(pqh[1]), "h": float(pqh[2]), "nu": [float(x) for x in nu], "z": float(z), "lgb": float(lgb),
             "src": _src(path), **kw_}
        lst.append(e)
        return e

    base = {(Fraction(0), Fraction(0), Fraction(1)): {"lgb": 0.0, "steps": 0, "path": []},
            (Fraction(0), Fraction(0), Fraction(-1)): {"lgb": -kw["value"], "steps": 0, "path": [kw]}}
    F0, F1 = Fraction(0), Fraction(1)
    hyd = []
    for im, M in enumerate(Ms):
        add(species, im, None, (F1, F0, F0), 0.0, [], name=f"{M['sym']}{M['z'] if M['z'] > 1 else ''}+")
        known = {**base, (F1, F0, F0): {"lgb": 0.0, "steps": 0, "path": []}}
        rs = _reactions(M["ids"], OH_ID, T_C, I)
        _close(known, rs)
        hyd.append(known)
        for s, x in known.items():
            if s[0] and s != (F1, F0, F0):
                add(species, im, None, s, x["lgb"], x["path"])
        if not rs:
            notes.append(f"Keine Hydroxokomplexe und kein Hydroxid für {M['name']} in NIST SRD 46.")
        _solids(solid, rs, known, add, im, None, M, solids)
    for il, L in enumerate(Ls):
        add(species, None, il, (F0, F1, F0), 0.0, [], name=L["name"])
        acc, path, lig = 0.0, [], {(F0, F1, F0): {"lgb": 0.0, "steps": 0, "path": []}}
        for j in sorted(L["steps"]):
            v = L["steps"][j]
            acc += v["value"]
            hl = lambda k: "L" if not k else f"H{_lab(k).translate(_SUBOUT)}L"     # noqa: E731
            path = [dict(v, value_src=v.get("value_src", v["value"]), I_mode=v.get("I_mode") or "table",
                         **{"def": f"[{hl(j)}]/[{hl(j - 1)}][H]"})] + path
            lig[(F0, F1, Fraction(j))] = {"lgb": acc, "steps": 0, "path": path}
            add(species, None, il, (F0, F1, Fraction(j)), acc, path)
        h_ids = [k for k, x in d["metals"].items() if x["formula"] == "H"]
        hr = _reactions(h_ids, L["id"], T_C, I)
        deprot = [r for r in hr if r["def"] == "[L]/[H-₁L][H]"]
        if deprot:
            lig[(F0, F1, Fraction(-1))] = {"lgb": -deprot[0]["v"]["value"], "steps": 0, "path": [deprot[0]["v"]]}
            add(species, None, il, (F0, F1, Fraction(-1)), -deprot[0]["v"]["value"], [deprot[0]["v"]])
        _solids(solid, hr, {**base, **lig}, add, None, il, None, solids)
        for im, M in enumerate(Ms):
            known = {**hyd[im], **lig}
            rs = _reactions(M["ids"], L["id"], T_C, I)
            n0 = len(species) + len(solid)
            _close(known, rs)
            for s, x in known.items():
                if s[0] and s[1]:
                    add(species, im, il, s, x["lgb"], x["path"])
            _solids(solid, rs, known, add, im, il, M, solids)
            if len(species) + len(solid) == n0 and not any(o["metal"] == M["name"] and o["ligand"] == L["name"] for o in own):
                nopair.append(f"{M['name']}/{L['name']}")
    if nopair:
        notes.append("Keine Konstanten in NIST SRD 46, also kein Komplex im Modell: " + ", ".join(nopair) + ".")
    for o in own:
        im = next((k for k, m in enumerate(Ms) if m["name"] == o["metal"]), None)
        il = next((k for k, x in enumerate(Ls) if x["name"] == o["ligand"]), None)
        if (o["pqh"][0] and im is None) or (o["pqh"][1] and il is None):
            raise EquilibriumError(f"Eigene Konstante für {o['metal']} / {o['ligand']}: Metall und Ligand wie oben schreiben")
        im, il = (im if o["pqh"][0] else None), (il if o["pqh"][1] else None)
        lst = solid if o["solid"] else species
        lst[:] = [e for e in lst if (e["metal"], e["ligand"], e["p"], e["q"], e["h"]) != (im, il, *map(float, o["pqh"]))]
        if not (o["solid"] and solids == "none"):
            v = {"value": o["lgb"], "value_src": o["lgb"], "I_mode": "input", "def": "eigene Konstante", "I": None, "T_C": None, "ref": ""}
            add(lst, im, il, o["pqh"], o["lgb"], [v], **({"form": "", "oxide_": False} if o["solid"] else {}))
    if solids == "none":
        solid = []
        notes.append("Ohne Fällung gerechnet: übersättigte Lösungen bleiben gelöst.")
    return {"metals": Ms, "ligands": Ls, "species": species, "solids": solid, "pKw": kw["value"], "src_pKw": _src([kw])[0], "I": I,
            "T_C": T_C, "solid_mode": solids, "notes": list(dict.fromkeys(notes))}


def _solids(out, reactions, known, add, im, il, M, mode):
    """Feststoffe aus den Löslichkeitsprodukten; je Zusammensetzung eine Form (frisch: löslichste, Oxide nur ohne Hydroxid)."""
    cand = {}
    for r in reactions:
        s = [(x, n) for x, ph, n in r["parsed"] if ph]
        if len(s) != 1 or any(x not in known for x, ph, _ in r["parsed"] if not ph):
            continue
        (sp, n), rest = s[0], [(x, m) for x, ph, m in r["parsed"] if not ph]
        lg = (r["v"]["value"] - sum(float(m) * known[x]["lgb"] for x, m in rest)) / float(n)
        form, ox = _solid_form(r["def"], M["sym"] if M else "", sp[0], sp[2])
        k = 1 if not sp[0] else sp[0]                                  # M₂O₃ und MOOH auf ein Metallatom bezogen vergleichen
        cand.setdefault(tuple(x / k for x in sp), []).append(
            {"sp": sp, "lg": lg, "form": form, "ox": ox, "path": [r["v"]] + [w for x, _ in rest for w in known[x]["path"]]})
    for lst in cand.values():
        if mode == "stable":
            best = max(lst, key=lambda e: e["lg"] / float(e["sp"][0] or 1))
        else:
            pool = [e for e in lst if not e["ox"]] or lst
            best = min(pool, key=lambda e: e["lg"] / float(e["sp"][0] or 1))
        add(out, im, il, best["sp"], best["lg"], list({id(w): w for w in best["path"]}.values()), form=best["form"], oxide=best["ox"],
            oxide_=bool(best["ox"]))


# ----------------------------------------------------------------------------- Löser
class Solver:
    """Gleichgewicht bei gegebenem pH für Spezies und Feststoffe mit lg β, Stöchiometrie nu (Spezies × Komponenten) und h."""

    def __init__(self, species: list[dict], solids: list[dict], totals: list[float]):
        self.T = np.array(totals, dtype=float)
        if np.any(self.T <= 0):
            raise EquilibriumError("Gesamtkonzentrationen müssen > 0 sein")
        self.nu = np.array([s["nu"] for s in species], dtype=float).reshape(len(species), len(totals))
        self.h = np.array([s["h"] for s in species], dtype=float)
        self.b = np.array([s["lgb"] for s in species], dtype=float) * LN10
        self.nuS = np.array([s["nu"] for s in solids], dtype=float).reshape(len(solids), len(totals))
        self.hS = np.array([s["h"] for s in solids], dtype=float)
        self.bS = np.array([s["lgb"] for s in solids], dtype=float) * LN10
        self._x = None

    def _conc(self, b, x):
        return np.exp(np.clip(b + self.nu @ x, -700.0, 600.0))

    def _start(self, b):
        """Grobe Lösung ohne Bodenkörper: multiplikative Korrektur jeder Massenbilanz."""
        x = np.log(self.T)
        k = np.maximum(self.nu.max(axis=0), 1.0)
        for _ in range(400):
            t = self.nu.T @ self._conc(b, x)
            dx = np.log(self.T / np.maximum(t, 1e-300)) / k / max(1.0, float((self.nu > 0).sum(axis=1).max()))
            x = x + dx
            if np.max(np.abs(dx)) < 0.05:
                break
        return x

    def _minimise(self, b, x, act, bs):
        """Minimum von Σc − T·x auf der Ebene ν_S x = −b_S der Bodenkörper (act). Newton im Nullraum mit Schrittweitenwahl."""
        n = len(self.T)
        if act:
            A = self.nuS[act]
            x = x + np.linalg.lstsq(A, -bs[act] - A @ x, rcond=None)[0]
            _, sv, vt = np.linalg.svd(A)
            Z = vt[int((sv > 1e-9).sum()):].T
        else:
            Z = np.eye(n)
        it = 0
        if Z.shape[1]:
            c = self._conc(b, x)
            f = c.sum() - self.T @ x
            for it in range(1, 400):
                g = Z.T @ (self.nu.T @ c - self.T)
                H = Z.T @ ((self.nu * c[:, None]).T @ self.nu) @ Z
                s = 1.0 / np.sqrt(np.maximum(np.diag(H), 1e-300))
                try:
                    y = s * np.linalg.solve(H * s[:, None] * s[None, :] + 1e-15 * np.eye(len(s)), -s * g)
                except np.linalg.LinAlgError:
                    y = -g * s * s
                dx = Z @ y
                m = float(np.max(np.abs(dx)))
                if m < 1e-13:
                    break
                t = min(1.0, 5.0 / m)
                slope = float(g @ y)
                for _ in range(60):
                    x2 = x + t * dx
                    c2 = self._conc(b, x2)
                    f2 = c2.sum() - self.T @ x2
                    if f2 <= f + 1e-4 * t * slope + 1e-15 * abs(f):
                        break
                    t *= 0.5
                else:
                    break                                              # keine Verbesserung mehr in der Rechengenauigkeit
                x, c, f = x2, c2, f2
                if t == 1.0 and m < 1e-11:
                    break
        n_s = np.zeros(0)
        if act:
            rest = self.T - self.nu.T @ self._conc(b, x)
            n_s = np.linalg.lstsq(self.nuS[act].T, rest, rcond=None)[0]
        return x, n_s, it

    def solve(self, pH: float) -> dict:
        b = self.b - self.h * pH * LN10
        bs = self.bS - self.hS * pH * LN10
        act: list[int] = []
        x = self._start(b) if self._x is None else self._x.copy()
        x, ns, iters = self._minimise(b, x, act, bs)
        if not np.all(np.isfinite(x)):
            x, ns, iters = self._minimise(b, self._start(b), act, bs)
        for _ in range(60 + 10 * len(self.bS)):
            while act and ns.min() < -1e-12 * self.T.max():
                act.pop(int(np.argmin(ns)))
                x, ns, k = self._minimise(b, x, act, bs)
                iters += k
            if not len(self.bS):
                break
            si = (bs + self.nuS @ x) / LN10
            si[act] = -np.inf
            s = int(np.argmax(si))
            if si[s] <= 1e-9:
                break
            if act:                                                    # Phasenregel: abhängiger Feststoff ersetzt einen vorhandenen
                a, res, *_ = np.linalg.lstsq(self.nuS[act].T, self.nuS[s], rcond=None)
                if np.max(np.abs(self.nuS[act].T @ a - self.nuS[s])) < 1e-9:
                    ratio = [(ns[i] / a[i], i) for i in range(len(act)) if a[i] > 1e-9]
                    if not ratio:
                        raise EquilibriumError(f"Gleichgewicht bei pH {pH:.2f} nicht gefunden (Phasenregel)")
                    act.pop(min(ratio)[1])
            act.append(s)
            x, ns, k = self._minimise(b, x, act, bs)
            iters += k
        else:
            raise EquilibriumError(f"Gleichgewicht bei pH {pH:.2f} nicht gefunden: die Auswahl der Bodenkörper wiederholt sich")
        c = self._conc(b, x)
        n_all = np.zeros(len(self.bS))
        for i, k in enumerate(act):
            n_all[k] = max(0.0, float(ns[i]))
        rest = (self.nu.T @ c + (self.nuS.T @ n_all if len(self.bS) else 0.0) - self.T) / self.T
        worst = float(np.max(np.abs(rest)))
        if not math.isfinite(worst) or worst > 1e-6:
            raise EquilibriumError(f"Gleichgewicht bei pH {pH:.2f} nicht gefunden: Rest der Massenbilanz {worst:.1e}")
        self._x = x
        si = (bs + self.nuS @ x) / LN10 if len(self.bS) else np.zeros(0)
        return {"pH": pH, "x": x, "c": c, "n": n_all, "SI": si, "residual": rest, "iterations": iters}


# ----------------------------------------------------------------------------- Auswertung
def point(sysd: dict, sol: dict) -> dict:
    """Kennzahlen eines pH-Werts: Anteile je Metall (frei, komplexiert, gefällt), Feststoffmengen, freie Liganden, Ladungsrest."""
    Ms, Ls, sp, sd, c, n = sysd["metals"], sysd["ligands"], sysd["species"], sysd["solids"], sol["c"], sol["n"]
    H = 10 ** -sol["pH"]
    OH = 10 ** (sol["pH"] - sysd["pKw"])
    out = {"pH": sol["pH"], "c": [float(x) for x in c], "solids": [float(x) for x in n], "SI": [float(x) for x in sol["SI"]],
           "residual": float(np.max(np.abs(sol["residual"]))), "metals": [], "ligands": []}
    for i, M in enumerate(Ms):
        free = float(c[next(k for k, s in enumerate(sp) if s["metal"] == i and s["ligand"] is None and s["p"] == 1 and s["h"] == 0)])
        hyd = sum(s["p"] * c[k] for k, s in enumerate(sp) if s["metal"] == i and s["ligand"] is None and s["h"] != 0)
        cpx = sum(s["p"] * c[k] for k, s in enumerate(sp) if s["metal"] == i and s["ligand"] is not None)
        ppt = sum(s["p"] * n[k] for k, s in enumerate(sd) if s["metal"] == i)
        dis = free + float(hyd) + float(cpx)
        out["metals"].append({"free": free, "hydroxo": float(hyd), "complexed": float(cpx), "dissolved": dis, "precipitated": float(ppt),
                              "f_dissolved": dis / M["c"], "f_precipitated": float(ppt) / M["c"],
                              "lg_alpha": math.log10(dis / free) if free > 0 else None})
    for i, L in enumerate(Ls):
        k = next(k for k, s in enumerate(sp) if s["ligand"] == i and s["metal"] is None and s["h"] == 0)
        unb = sum(s["q"] * c[j] for j, s in enumerate(sp) if s["ligand"] == i and s["metal"] is None)
        out["ligands"].append({"free": float(c[k]), "unbound": float(unb), "alpha": float(c[k] / unb) if unb > 0 else None})
    out["charge_rest"] = float(sum(s["z"] * c[k] for k, s in enumerate(sp)) + H - OH)
    out["I"] = 0.5 * float(sum(s["z"] ** 2 * c[k] for k, s in enumerate(sp)) + H + OH)
    return out


def _solver(sysd) -> Solver:
    return Solver(sysd["species"], sysd["solids"], [m["c"] for m in sysd["metals"]] + [x["c"] for x in sysd["ligands"]])


def counter_charge(sysd: dict, ligand_form: str = "acid", c_acid: float = 0.0, c_base: float = 0.0) -> float:
    """Ladung der nicht reagierenden Gegenionen (mol/L): Metalle als Salze starker Säuren, Liganden als neutrale Säure („acid“)
    oder als Salz einer starken Base („salt“), dazu zugesetzte starke Säure und Base."""
    if ligand_form not in ("acid", "salt"):
        raise EquilibriumError("Form der Liganden: acid oder salt")
    if min(c_acid, c_base) < 0:
        raise EquilibriumError("Zugesetzte Säure und Base müssen ≥ 0 sein")
    q = -sum(m["z"] * m["c"] for m in sysd["metals"]) - c_acid + c_base
    if ligand_form == "salt":
        q -= sum(x["z"] * x["c"] for x in sysd["ligands"])
    return q


def mixture_pH(sysd: dict, q_counter: float, solver: Solver | None = None) -> float:
    """pH aus der Ladungsbilanz (Bisektion; der Ladungsrest fällt monoton mit dem pH)."""
    sv = solver or _solver(sysd)

    def rest(pH):
        return point(sysd, sv.solve(pH))["charge_rest"] + q_counter
    lo, hi = -1.0, 15.0
    if rest(lo) < 0 or rest(hi) > 0:
        raise EquilibriumError("Kein pH zwischen −1 und 15 erfüllt die Ladungsbilanz: Zusammensetzung und zugesetzte Säure oder Base prüfen")
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if rest(mid) > 0 else (lo, mid)
        if hi - lo < 1e-9:
            break
    return (lo + hi) / 2


def _edges(ok, xs: list[float], tol: float = 1e-4) -> list[list[float]]:
    """Bereiche, in denen ok(pH) gilt; Grenzen zwischen Stützstellen durch Bisektion."""
    flags = [ok(x) for x in xs]

    def edge(a, b, inside_b):
        while b - a > tol:
            m = (a + b) / 2
            if ok(m) == inside_b:
                b = m
            else:
                a = m
        return (a + b) / 2
    out, start = [], xs[0] if flags[0] else None
    for i in range(1, len(xs)):
        if flags[i] and not flags[i - 1]:
            start = edge(xs[i - 1], xs[i], True)
        elif flags[i - 1] and not flags[i]:
            out.append([start, edge(xs[i - 1], xs[i], False)])
            start = None
    if start is not None:
        out.append([start, xs[-1]])
    return out


def run(metals, ligands=(), pH_from: float = 0.0, pH_to: float = 14.0, n: int = 141, T_C: float = 25.0, I: float | None = None,
        solids: str = "fresh", own=None, pH_at: float | None = None, ligand_form: str = "acid", c_acid: float = 0.0,
        c_base: float = 0.0, precipitated: float = 0.999, dissolved: float = 0.999) -> dict:
    """Verteilung über dem pH, Zusammensetzung bei einem pH (vorgegeben oder aus der Ladungsbilanz) und Trennfenster.
    precipitated/dissolved: Mindestanteile für „A gefällt“ und „B gelöst“ im Trennfenster."""
    metals, ligands = parse_list(metals), parse_list(ligands)
    if not (math.isfinite(pH_from) and math.isfinite(pH_to)) or pH_to <= pH_from or pH_from < -1 or pH_to > 15:
        raise EquilibriumError("pH-Bereich zwischen −1 und 15 mit Anfang < Ende angeben")
    if not (0 < precipitated < 1 and 0 < dissolved < 1):
        raise EquilibriumError("Anteile für das Trennfenster zwischen 0 und 100 % angeben")
    sysd = build(metals, ligands, T_C, I, solids, own)
    sv = _solver(sysd)
    cache = {}

    def at(pH):
        k = round(pH, 10)
        if k not in cache:
            cache[k] = point(sysd, sv.solve(pH))
        return cache[k]
    xs = [pH_from + (pH_to - pH_from) * i / (n - 1) for i in range(n)]
    pts = [at(x) for x in xs]
    notes = list(sysd["notes"])
    # Zusammensetzung bei einem pH
    q = counter_charge(sysd, ligand_form, c_acid, c_base)
    mode = "set"
    if pH_at is None:
        pH_at, mode = mixture_pH(sysd, q, sv), "charge"
    elif not -1 <= pH_at <= 15:
        raise EquilibriumError("pH der Auswertung zwischen −1 und 15 angeben")
    here = dict(at(pH_at), mode=mode, counter=q)
    if mode == "set":
        here["charge_needed"] = -(here["charge_rest"] + q)            # starke Base (+) oder Säure (−), die diesen pH einstellt
    here["conditional"] = conditional(sysd, here)
    # Ohne Liganden: Beginn der Fällung und Löslichkeit im Vergleich (Maskierung)
    bare = None
    if sysd["ligands"] and solids != "none" and any(s["ligand"] is None for s in sysd["solids"]):
        bare = {**sysd, "ligands": [], "species": [], "solids": []}
        for key in ("species", "solids"):
            bare[key] = [dict(s, nu=s["nu"][:len(sysd["metals"])]) for s in sysd[key] if s["ligand"] is None]
    bs = _solver(bare) if bare else None
    bp = [point(bare, bs.solve(x)) for x in xs] if bare else None
    here_b = point(bare, bs.solve(pH_at)) if bare else None
    summary = []
    for i, M in enumerate(sysd["metals"]):
        f = lambda p, i=i: at(p)["metals"][i]["f_precipitated"] > 1e-6  # noqa: E731
        e = {"metal": M["name"], "onset": _edges(f, xs), "complete": _edges(lambda p, i=i: at(p)["metals"][i]["f_precipitated"] >= precipitated, xs)}
        if bare:
            fb = lambda p, i=i: point(bare, bs.solve(p))["metals"][i]["f_precipitated"] > 1e-6   # noqa: E731
            e["onset_bare"] = _edges(fb, xs) if any(p["metals"][i]["f_precipitated"] > 1e-6 for p in bp) else []
            e["dissolved_bare"] = here_b["metals"][i]["dissolved"]
            e["masking"] = here["metals"][i]["dissolved"] / here_b["metals"][i]["dissolved"]
        summary.append(e)
    windows = []
    for a, A in enumerate(sysd["metals"]):
        for b_, B in enumerate(sysd["metals"]):
            if a != b_ and solids != "none":
                ok = lambda p, a=a, b_=b_: (at(p)["metals"][a]["f_precipitated"] >= precipitated                     # noqa: E731
                                            and at(p)["metals"][b_]["f_dissolved"] >= dissolved)
                windows.append({"precipitate": A["name"], "dissolved": B["name"], "ranges": _edges(ok, xs)})
    for w in windows + summary:
        for key in ("ranges", "onset", "complete", "onset_bare"):
            for r in w.get(key) or []:
                r.append(r[0] <= xs[0] + 1e-9)                        # Grenze liegt am Rand des pH-Bereichs, nicht im System
                r.append(r[1] >= xs[-1] - 1e-9)
    srcs = [s for e in sysd["species"] + sysd["solids"] for s in e["src"]]
    uniq = {(s["def"], s["value_src"], s["I"], s["T_C"]): s for s in srcs}.values()
    k = {m: sum(1 for s in uniq if s["I_mode"] == m) for m in ("measured", "converted", "nearest", "table", "input")}
    if I is None:
        Is = sorted({s["I"] for s in uniq if s["I"] is not None})
        if len(Is) > 1:
            notes.append("Konstanten bei ihrer Ionenstärke, nicht umgerechnet; sie stammen aus verschiedenen Ionenstärken ("
                         + " bis ".join(f"{x:g}".replace(".", ",") for x in (Is[0], Is[-1])) + " mol/L). Ionenstärke angeben, um sie anzugleichen.")
    else:
        notes.append(f"Konstanten für I = {I:g} mol/L: ".replace(".", ",") + f"{k['measured']} bei dieser Ionenstärke gemessen, {k['converted']} mit der "
                     f"Davies-Gleichung umgerechnet, {k['nearest']} vom nächsten gemessenen Wert übernommen.")
        if here["I"] and not I / 2 <= here["I"] + 0.5 * abs(q) <= 2 * I:
            notes.append(f"Die gelösten Ionen ergeben I ≈ {here['I'] + 0.5 * abs(q):.2g} mol/L; die Konstanten gelten für I = {I:g} mol/L".replace(".", ",") + ".")
    if any(s["T_C"] is not None and abs(s["T_C"] - T_C) > 2.5 for s in uniq):
        notes.append("Einige Konstanten sind nicht bei 25 °C gemessen; die Temperatur steht bei jedem Wert.")
    if solids == "fresh" and sysd["solids"]:
        notes.append("Niederschläge: löslichste tabellierte Form (frisch gefällt); Oxide nur, wenn kein Hydroxid tabelliert ist.")
    notes += ["pH = −lg[H⁺] (Konzentration), weil die Konstanten Konzentrationskonstanten sind.",
              "Nicht im Modell: Redoxreaktionen, Geschwindigkeit der Fällung, Mitfällung, Komplexe mit zwei verschiedenen Liganden und "
              "Spezies, die NIST SRD 46 nicht führt."]
    return {"mode": "multi", "metals": sysd["metals"], "ligands": [{k2: v for k2, v in x.items() if k2 != "steps"} | {"pka": {j: v["value"] for j, v in x["steps"].items()}}
                                                                 for x in sysd["ligands"]],
            "species": sysd["species"], "solids": sysd["solids"], "pKw": sysd["pKw"], "src_pKw": sysd["src_pKw"], "I": I, "T_C": T_C,
            "solid_mode": solids, "points": pts, "at": here, "bare": [[m["f_precipitated"] for m in p["metals"]] for p in bp] if bare else None, "summary": summary, "windows": windows, "constants": k,
            "targets": {"precipitated": precipitated, "dissolved": dissolved}, "ligand_form": ligand_form, "c_acid": c_acid, "c_base": c_base,
            "max_residual": max(p["residual"] for p in pts + [here]), "notes": notes,
            "refs": REFS + (["davies1962"] if k["converted"] else [])}


def conditional(sysd: dict, p: dict) -> list[dict]:
    """Konditionelle Konstanten β′ = [MLₙ]/([M′][L′]ⁿ) bei einem pH; M′ und L′ sind alle gelösten Formen ohne Bindung aneinander:
    lg β′ = lg β − lg α_M(OH) + n·lg α_L."""
    out = []
    for k, s in enumerate(sysd["species"]):
        if s["metal"] is None or s["ligand"] is None or s["p"] != 1 or s["h"] != 0:
            continue
        m, lig = p["metals"][s["metal"]], p["ligands"][s["ligand"]]
        if not m["free"] or not lig["alpha"]:
            continue
        a_m = (m["free"] + m["hydroxo"]) / m["free"]
        out.append({"species": s["name"], "n": s["q"], "lgb": s["lgb"], "lg_alpha_M": math.log10(a_m), "lg_alpha_L": math.log10(lig["alpha"]),
                    "value": s["lgb"] - math.log10(a_m) + s["q"] * math.log10(lig["alpha"])})
    return out
