"""Metall–Ligand-Speziation (ER-S02) aus den Stabilitätskonstanten (NIST SRD 46) und den Protonierungskonstanten
des Liganden.

Modell: einkernige Komplexe MLₙ (lg βₙ) und, wo vorhanden, MHL (lg K = [MHL]/[ML][H]); pH vorgegeben (gepuffert).
Massenbilanzen für Metall und Ligand löst der gemeinsame Löser (equilibria.Solver); die Ladungsbilanz ist bei vorgegebenem pH
nicht geschlossen – ihr Rest ist die Ladung, die Puffer und Gegenionen ausgleichen müssen (wird angegeben).
Hydroxid als Ligand: [OH⁻] folgt aus dem pH. Mehrkernige Komplexe und Niederschläge sind nicht enthalten; mehrere Metalle
und Liganden, alle tabellierten Spezies und Niederschläge rechnet equilibria.run.
Konstanten gelten bei ihrer Ionenstärke (Konzentrationskonstanten). Mit Angabe von I: der bei I gemessene Wert, sonst
der nächste, bis 0,5 mol/L mit Davies umgerechnet (srd46); ohne Angabe Werte bei I = 0, wo vorhanden, ohne Umrechnung.
"""
from __future__ import annotations

import math

from . import chem as C
from . import substances as S

REFS = ["srd46", "harris"]
OH_ID = "10076"                                               # Hydroxid in NIST SRD 46
HYDROXIDE = {"oh-", "oh⁻", "hydroxide", "hydroxid", "hydroxide ion", "hydroxidion"}


class SpeciationError(C.ChemError):
    pass


def _charge(text: str) -> int:
    """Ladung aus „Cu2+“, „Cu^2+“, „Fe³⁺“, „Fe+3“."""
    import re
    t = text.strip().translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-"))
    m = re.search(r"\^?(\d*)([+-])(\d*)$", t)
    if not m:
        return 0
    n = int(m.group(1) or m.group(3) or 1)
    return n if m.group(2) == "+" else -n


def _src(v: dict) -> dict:
    return {k: v.get(k) for k in ("T_C", "I", "ref", "label", "value_src", "I_mode") if k in v or k in ("T_C", "I", "ref", "label")}


def system(metal: str, ligand: str, T_C: float = 25.0, I: float | None = None) -> dict:
    zM = _charge(metal)
    if zM <= 0:
        raise SpeciationError("Metallion mit positiver Ladung angeben, z. B. Cu2+")
    betas, src = {}, {}
    for n in range(1, 9):
        try:
            v = S.logk(metal, ligand, n, T_C, I)
        except C.ChemError:
            continue
        betas[n], src[n] = v["value"], _src(v)
    if not betas:
        raise SpeciationError(f"keine Stabilitätskonstanten für {metal} / {ligand} in NIST SRD 46")
    hyd = S._ligand_ids(ligand) == [OH_ID] or ligand.strip().lower() in HYDROXIDE
    out = {"metal": metal, "ligand": ligand, "zM": zM, "betas": betas, "src": src, "hydroxide": hyd, "K_MHL": None,
           "notes": []}
    missing = [n for n in range(1, max(betas) + 1) if n not in betas]
    if missing:
        out["notes"].append("Keine Konstante für n = " + ", ".join(map(str, missing)) + " (Spezies fehlt im Modell).")
    if hyd:
        out.update(zL=-1, lig_steps=None)
        out["notes"].append("Hydroxokomplexe: nur einkernige Spezies; mehrkernige Komplexe und Fällung (Hydroxid, Oxid) "
                            "sind nicht berücksichtigt.")
        return out
    lig = S.ligand_system(ligand, T_C, I)
    if not lig or not lig["complete"]:
        raise SpeciationError(f"keine vollständigen Protonierungskonstanten für den Liganden {ligand}")
    out["lig_steps"] = {j: v["value"] for j, v in sorted(lig["steps"].items())}
    out["lig_src"] = {j: _src(v) for j, v in sorted(lig["steps"].items())}
    out["lig_name"] = lig["name"]
    out["zL"] = lig["zL"]
    out["notes"] += lig["notes"]
    mhl = [v for v in S.logk_values(metal, ligand)["values"]
           if v.get("def") == "[MHL]/[ML][H]" and abs((v.get("T_C") or 25) - T_C) <= 5]
    if mhl:
        v = mhl[0] if I is None else S.choose(mhl, T_C, I)
        out["K_MHL"], out["src_MHL"] = v["value"], _src(v)
    return out


def _model(sysd: dict, c_M: float, c_L: float | None, pKw: float):
    """Das System als Spezies des gemeinsamen Lösers (equilibria): Komponenten M und L, bei Hydroxid nur M (OH⁻ aus dem pH)."""
    from . import equilibria as EQ
    b, hyd = sysd["betas"], sysd["hydroxide"]
    keys = [0] + list(b)
    if hyd:
        sp = [{"nu": [1.0], "h": float(-n), "lgb": b.get(n, 0.0) - n * pKw} for n in keys]
        return keys, EQ.Solver(sp, [], [c_M])
    if not c_L or c_L <= 0:
        raise SpeciationError("Gesamtkonzentration des Liganden angeben")
    sp = [{"nu": [1.0, float(n)], "h": 0.0, "lgb": b.get(n, 0.0)} for n in keys]
    if sysd.get("K_MHL") is not None:
        keys = keys + ["MHL"]
        sp.append({"nu": [1.0, 1.0], "h": 1.0, "lgb": b.get(1, 0.0) + sysd["K_MHL"]} if 1 in b else {"nu": [1.0, 1.0], "h": 1.0, "lgb": -400.0})
    sp.append({"nu": [0.0, 1.0], "h": 0.0, "lgb": 0.0})
    acc = 0.0
    for j, pk in sorted((sysd["lig_steps"] or {}).items()):
        acc += pk
        sp.append({"nu": [0.0, 1.0], "h": float(j), "lgb": acc})
    return keys, EQ.Solver(sp, [], [c_M, c_L])


def at_pH(sysd: dict, pH: float, c_M: float, c_L: float | None, pKw: float = 14.0, model=None) -> dict:
    keys, solver = model or _model(sysd, c_M, c_L, pKw)
    s = solver.solve(pH)
    k = len(keys)
    conc = dict(zip(keys, (float(x) for x in s["c"][:k])))
    if sysd["hydroxide"]:
        L, aL, lig_res = 10 ** (pH - pKw), 1.0, None
    else:
        L = float(s["c"][k])
        aL = L / float(s["c"][k:].sum())
        lig_res = float(s["residual"][1])
    zM, zL = sysd["zM"], sysd["zL"]
    z = {n: zM + zL + 1 if n == "MHL" else zM + n * zL for n in keys}
    rows = [{"n": n, "c": conc[n], "frac": conc[n] / c_M, "charge": z[n]} for n in sorted(x for x in keys if x != "MHL")]
    if "MHL" in conc:
        rows.append({"n": "MHL", "c": conc["MHL"], "frac": conc["MHL"] / c_M, "charge": z["MHL"]})
    return {"pH": pH, "L_free": L, "alpha_L": aL, "M_free": conc[0], "rows": rows, "iterations": s["iterations"],
            "residual_metal": float(s["residual"][0]), "residual_ligand": lig_res, "charge_rest": sum(z[n] * c for n, c in conc.items()),
            "conditional": {n: lb + n * math.log10(aL) for n, lb in sysd["betas"].items()}}


def saturation(salt: str, cation: str, c_cat: float, anion: str, c_an: float, I_extra: float = 0.0,
               model: str | None = "davies", T_C: float = 25.0) -> dict:
    """ER-S03: Sättigungsindex SI = lg(IAP/Ksp). IAP aus Aktivitäten (Davies bzw. erweiterte D–H), wenn Ksp bei
    I = 0 gilt; sonst aus Konzentrationen (Konzentrationskonstante). Ergebnis: „Fällung möglich“ (SI > 0) – keine
    vorhergesagte Menge (Kinetik, Übersättigung, Komplexbildung bleiben aussen vor)."""
    from . import activity as ACT
    zc, za = _charge(cation), _charge(anion)
    if zc <= 0 or za >= 0:
        raise SpeciationError("Kation mit positiver und Anion mit negativer Ladung angeben, z. B. Ca2+ und CO3^2-")
    if c_cat <= 0 or c_an <= 0:
        raise SpeciationError("Konzentrationen > 0 angeben")
    g = math.gcd(zc, -za)
    nu_c, nu_a = -za // g, zc // g
    k = S.ksp(salt, T_C)
    lgksp = k["value"]
    I = 0.5 * (c_cat * zc * zc + c_an * za * za) + max(0.0, I_extra)
    thermo = (k.get("I") in (None, 0, 0.0))
    if model and thermo:
        lgc, lga = ACT.log_gamma(zc, I, model, None, T_C), ACT.log_gamma(za, I, model, None, T_C)
    else:
        lgc = lga = 0.0
    lg_iap = nu_c * (math.log10(c_cat) + lgc) + nu_a * (math.log10(c_an) + lga)
    si = lg_iap - lgksp
    state = "übersättigt: Fällung möglich" if si > 0.05 else ("untersättigt: keine Fällung" if si < -0.05 else
                                                               "nahe Sättigung")
    notes = ["SI > 0 heisst nur, dass Fällung thermodynamisch möglich ist; ob und wie viel ausfällt, hängt von "
             "Keimbildung, Kinetik und Nebenreaktionen ab (keine Mengenvorhersage).",
             "Freie Ionenkonzentrationen eingesetzt: Komplexbildung und Protolyse (z. B. CO₃²⁻/HCO₃⁻) sind nicht "
             "berücksichtigt."]
    if not thermo:
        notes.append(f"Ksp gilt bei I = {k.get('I')} mol/L (Konzentrationskonstante): IAP aus Konzentrationen.")
    elif model:
        notes += ACT._notes(model, I)
    return {"salt": salt, "cation": cation, "anion": anion, "nu": [nu_c, nu_a], "c": [c_cat, c_an], "I": I,
            "model": model if thermo else None, "lg_gamma": [lgc, lga], "lg_IAP": lg_iap, "lgKsp": lgksp,
            "ksp_src": {x: k.get(x) for x in ("source", "T_C", "I", "label", "quality")}, "SI": si, "state": state,
            "notes": notes, "refs": list(dict.fromkeys(["srd46"] + list(k.get("sources") or [])
                                                        + (ACT.REFS[:2] if model and thermo else [])))}


def distribution(metal: str, ligand: str, c_M: float, c_L: float | None = None, pH_from: float = 0.0,
                 pH_to: float = 14.0, n: int = 141, T_C: float = 25.0, I: float | None = None) -> dict:
    if c_M <= 0:
        raise SpeciationError("Metallkonzentration > 0 angeben")
    if I is not None and not 0 <= I <= 20:
        raise SpeciationError("Ionenstärke zwischen 0 und 20 mol/L angeben")
    sysd = system(metal, ligand, T_C, I)
    pkw = 14.0
    if sysd["hydroxide"] and I is not None:                   # Ionenprodukt bei derselben Ionenstärke (NIST SRD 46)
        kw = S.choose(S._srd_pka(OH_ID), T_C, I)
        if kw:
            pkw, sysd["lig_src"] = kw["value"], {1: _src(kw)}
    model = _model(sysd, c_M, c_L, pkw)
    pts = [at_pH(sysd, pH_from + (pH_to - pH_from) * i / (n - 1), c_M, c_L, pkw, model) for i in range(n)]
    worst = max(max(abs(p["residual_metal"]), abs(p["residual_ligand"] or 0)) for p in pts)
    notes = list(sysd["notes"]) + [
        "pH vorgegeben (gepuffert): die Ladungsbilanz gleichen Puffer und Gegenionen aus; ihr Rest ist angegeben.",
        "Konstanten bei ihrer Ionenstärke (NIST SRD 46), nicht umgerechnet."] if I is None else list(sysd["notes"]) + [
        "pH vorgegeben (gepuffert): die Ladungsbilanz gleichen Puffer und Gegenionen aus; ihr Rest ist angegeben."] + _I_notes(sysd, I)
    return {"metal": metal, "ligand": ligand, "c_M": c_M, "c_L": c_L, "betas": sysd["betas"], "src": sysd["src"],
            "K_MHL": sysd.get("K_MHL"), "lig_steps": sysd.get("lig_steps"), "zM": sysd["zM"], "zL": sysd["zL"],
            "I": I, "pKw": pkw if sysd["hydroxide"] else None, "src_MHL": sysd.get("src_MHL"), "lig_src": sysd.get("lig_src"), "lig_name": sysd.get("lig_name"),
            "points": pts, "max_residual": worst, "notes": notes,
            "refs": REFS + (["davies1962"] if any(s.get("I_mode") == "converted" for s in _sources(sysd)) else [])}


def _sources(sysd) -> list[dict]:
    return list(sysd["src"].values()) + list((sysd.get("lig_src") or {}).values()) + \
        ([sysd["src_MHL"]] if sysd.get("src_MHL") else [])


def _I_notes(sysd, I) -> list[str]:
    modes = [s.get("I_mode") for s in _sources(sysd)]
    k = {m: modes.count(m) for m in ("measured", "converted", "nearest")}
    txt = f"{I:g}".replace(".", ",")
    out = [f"Konstanten für I = {txt} mol/L: {k['measured']} bei dieser Ionenstärke gemessen, {k['converted']} mit der "
           f"Davies-Gleichung umgerechnet, {k['nearest']} vom nächsten gemessenen Wert übernommen."]
    if k["nearest"]:
        out.append("Über I = 0,5 mol/L wird nicht umgerechnet: übernommene Werte gelten bei ihrer eigenen Ionenstärke.")
    return out
