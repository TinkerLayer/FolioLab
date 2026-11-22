"""Zusammensetzung aus TGA-Stufen.

- Vorlagen nach ASTM E1131 (Feuchte/leichtflüchtig, Polymer/mittelflüchtig, brennbarer Kohlenstoff nach Wechsel auf
  Luft, Asche/Füllstoff) und ASTM D7582 (Kurzanalyse: Feuchte, flüchtige Bestandteile, Asche, fixer Kohlenstoff) sowie
  freie Temperaturgrenzen.
- Stöchiometrische Umrechnung: Gehalt einer bekannten Komponente aus ihrer Stufe (z. B. CaCO₃ = Verlust / 0,4397).
  Die theoretischen Verluste werden aus den Standard-Atomgewichten (IUPAC CIAAW 2021, gekürzte Werte) berechnet.
- Kalibrierprüfung mit Calciumoxalat-Monohydrat (drei Stufen) und Zwei-Punkt-Temperaturkalibrierung an
  ITS-90-Fixpunkten.
"""
from __future__ import annotations

import re

import numpy as np

from .lang import pick as _pick
from .readers import Run

# Gekürzte Standard-Atomgewichte (Prohaska u. a. 2022, IUPAC CIAAW 2021; Zr nach CIAAW-Änderung 2024)
ATOMIC_WEIGHT = {
    "H": 1.0080, "Li": 6.94, "B": 10.81, "C": 12.011, "N": 14.007, "O": 15.999, "F": 18.998, "Na": 22.990,
    "Mg": 24.305, "Al": 26.982, "Si": 28.085, "P": 30.974, "S": 32.06, "Cl": 35.45, "K": 39.098, "Ca": 40.078,
    "Ti": 47.867, "Cr": 51.996, "Mn": 54.938, "Fe": 55.845, "Co": 58.933, "Ni": 58.693, "Cu": 63.546, "Zn": 65.38,
    "Br": 79.904, "Sr": 87.62, "Zr": 91.222, "Ag": 107.87, "Sb": 121.76, "Ba": 137.33, "Ce": 140.12, "Pb": 207.2,
}


def formula_mass(f: str) -> float:
    """Molare Masse aus einer Summenformel: Klammern, Hydrate (· oder *), Koeffizienten vor Teilformeln."""
    total = 0.0
    for part in re.split(r"[·*•]", f.replace(" ", "")):
        m = re.match(r"^(\d+(?:\.\d+)?)(.*)$", part)
        k = float(m.group(1)) if m else 1.0
        total += k * _mass(m.group(2) if m else part)
    return total


def _mass(f: str) -> float:
    stack = [0.0]
    i = 0
    while i < len(f):
        c = f[i]
        if c == "(":
            stack.append(0.0)
            i += 1
        elif c == ")":
            i += 1
            m = re.match(r"\d+(?:\.\d+)?", f[i:])
            n = float(m.group()) if m else 1.0
            i += len(m.group()) if m else 0
            v = stack.pop() * n
            stack[-1] += v
        else:
            m = re.match(r"([A-Z][a-z]?)(\d+(?:\.\d+)?)?", f[i:])
            if not m or m.group(1) not in ATOMIC_WEIGHT:
                raise ValueError(f"Formel „{f}“: unbekanntes Element bei „{f[i:]}“")
            stack[-1] += ATOMIC_WEIGHT[m.group(1)] * (float(m.group(2)) if m.group(2) else 1.0)
            i += len(m.group())
    if len(stack) != 1:
        raise ValueError(f"Formel „{f}“: Klammern passen nicht")
    return stack[0]


# Zersetzungen: (Schlüssel, Bezeichnung, Ausgangsstoff, abgegebene Gase [(Koeff., Formel)], fester Rest, Bezugsstoff
# falls anders als Ausgangsstoff). Reaktionswege nach Brown (2001); Verluste berechnet.
REACTIONS = [
    ("caco3", "Calciumcarbonat → CaO + CO₂", "CaCO3", [(1, "CO2")], "CaO", None),
    ("mgco3", "Magnesiumcarbonat → MgO + CO₂", "MgCO3", [(1, "CO2")], "MgO", None),
    ("dolomit", "Dolomit → CaO + MgO + 2 CO₂", "CaMg(CO3)2", [(2, "CO2")], "CaO + MgO", None),
    ("caoh2", "Calciumhydroxid → CaO + H₂O", "Ca(OH)2", [(1, "H2O")], "CaO", None),
    ("mgoh2", "Magnesiumhydroxid (MDH) → MgO + H₂O", "Mg(OH)2", [(1, "H2O")], "MgO", None),
    ("ath", "Aluminiumhydroxid (ATH) → ½ Al₂O₃ + 1½ H₂O", "Al(OH)3", [(1.5, "H2O")], "½ Al2O3", None),
    ("boehmit", "Böhmit → ½ Al₂O₃ + ½ H₂O", "AlO(OH)", [(0.5, "H2O")], "½ Al2O3", None),
    ("gips", "Gips → CaSO₄ + 2 H₂O", "CaSO4·2H2O", [(2, "H2O")], "CaSO4", None),
    ("gips_halb", "Gips → Halbhydrat + 1½ H₂O", "CaSO4·2H2O", [(1.5, "H2O")], "CaSO4·0.5H2O", None),
    ("kaolinit", "Kaolinit → Metakaolin + 2 H₂O", "Al2Si2O5(OH)4", [(2, "H2O")], "Al2Si2O7", None),
    ("talk", "Talk → 3 MgSiO₃ + SiO₂ + H₂O", "Mg3Si4O10(OH)2", [(1, "H2O")], "3 MgSiO3 + SiO2", None),
    ("hydromagnesit", "Hydromagnesit → 5 MgO + 4 CO₂ + 5 H₂O", "Mg5(CO3)4(OH)2·4H2O", [(4, "CO2"), (5, "H2O")], "5 MgO", None),
    ("nahco3", "Natriumhydrogencarbonat → ½ Na₂CO₃ + ½ H₂O + ½ CO₂", "NaHCO3", [(0.5, "H2O"), (0.5, "CO2")], "½ Na2CO3", None),
    ("cuso4", "Kupfersulfat-Pentahydrat → CuSO₄ + 5 H₂O", "CuSO4·5H2O", [(5, "H2O")], "CuSO4", None),
    ("pvc", "PVC → HCl (Dehydrochlorierung)", "C2H3Cl", [(1, "HCl")], "Polyen", None),
    ("oxalat1", "Ca-Oxalat-Monohydrat → CaC₂O₄ + H₂O", "CaC2O4·H2O", [(1, "H2O")], "CaC2O4", None),
    ("oxalat2", "Ca-Oxalat → CaCO₃ + CO", "CaC2O4·H2O", [(1, "CO")], "CaCO3", "CaC2O4·H2O"),
    ("oxalat3", "aus Ca-Oxalat-Monohydrat: CaCO₃ → CaO + CO₂", "CaC2O4·H2O", [(1, "CO2")], "CaO", "CaC2O4·H2O"),
]


REACTION_EN = {'caco3': 'Calcium carbonate → CaO + CO₂', 'mgco3': 'Magnesium carbonate → MgO + CO₂', 'dolomit': 'Dolomite → CaO + MgO + 2 CO₂', 'caoh2': 'Calcium hydroxide → CaO + H₂O', 'mgoh2': 'Magnesium hydroxide (MDH) → MgO + H₂O', 'ath': 'Aluminium hydroxide (ATH) → ½ Al₂O₃ + 1½ H₂O', 'boehmit': 'Boehmite → ½ Al₂O₃ + ½ H₂O', 'gips': 'Gypsum → CaSO₄ + 2 H₂O', 'gips_halb': 'Gypsum → hemihydrate + 1½ H₂O', 'kaolinit': 'Kaolinite → metakaolin + 2 H₂O', 'talk': 'Talc → 3 MgSiO₃ + SiO₂ + H₂O', 'hydromagnesit': 'Hydromagnesite → 5 MgO + 4 CO₂ + 5 H₂O', 'nahco3': 'Sodium bicarbonate → ½ Na₂CO₃ + ½ H₂O + ½ CO₂', 'cuso4': 'Copper sulfate pentahydrate → CuSO₄ + 5 H₂O', 'pvc': 'PVC → HCl (dehydrochlorination)', 'oxalat1': 'Ca oxalate monohydrate → CaC₂O₄ + H₂O', 'oxalat2': 'Ca oxalate → CaCO₃ + CO', 'oxalat3': 'from Ca oxalate monohydrate: CaCO₃ → CaO + CO₂'}


def reactions(lang: str = "de") -> list[dict]:
    out = []
    for key, label, start, gases, rest, _ in REACTIONS:
        M = formula_mass(start)
        Mg = sum(k * formula_mass(g) for k, g in gases)
        out.append({"key": key, "label": label, "label_en": REACTION_EN.get(key, label), "formula": start, "gases": [[k, g] for k, g in gases], "rest": rest,
                    "M": round(M, 3), "loss": 100.0 * Mg / M, "source": ["ciaaw2021", "brown2001"]})
    return out


def content_from_loss(loss_pct: float, key: str) -> dict:
    r = next((x for x in reactions() if x["key"] == key), None)
    if r is None:
        raise ValueError(f"Unbekannte Zersetzung „{key}“")
    return {"key": key, "label": r["label"], "theory": r["loss"], "content": 100.0 * loss_pct / r["loss"]}


# ----------------------------------------------------------------------------- Vorlagen
PRESETS = {
    "e1131": {"de": "Zusammensetzung nach ASTM E1131 (N₂ → Luft)", "en": "Composition after ASTM E1131 (N₂ → air)", "ref": "astm-e1131",
              "sent": {"de": "Die Zusammensetzung wurde nach ASTM E1131 bestimmt (N₂ → Luft)",
                       "en": "The composition was determined according to ASTM E1131 (N₂ → air)"},
              "params": {"T1": 200.0, "T2": 600.0}},
    "d7582": {"de": "Kurzanalyse nach ASTM D7582 (Feuchte, Flüchtige, Asche, fixer C)", "en": "Proximate analysis after ASTM D7582 (moisture, volatiles, ash, fixed C)", "ref": "astm-d7582",
              "sent": {"de": "Die Zusammensetzung wurde als Kurzanalyse nach ASTM D7582 bestimmt (Feuchte, Flüchtige, Asche, fixer C)",
                       "en": "The composition was determined as a proximate analysis according to ASTM D7582 (moisture, volatiles, ash, fixed C)"},
              "params": {"T1": 107.0, "T2": 950.0}},
    "free": {"de": "Freie Temperaturgrenzen", "en": "Free temperature limits", "ref": None, "params": {"bounds": [200.0, 400.0, 600.0]},
             "sent": {"de": "Die Zusammensetzung wurde zwischen frei gewählten Temperaturgrenzen bestimmt",
                      "en": "The composition was determined between freely chosen temperature limits"}},
}


def _m_at_T(run: Run, m, T, stop=None):
    """Masse beim ersten Erreichen von T (nur bis Index stop)."""
    idx = np.nonzero(run.T[:stop] >= T)[0] if run.has_T else []
    if not len(idx):
        return None, None
    j = int(idx[0])
    return float(m[j]), j


HOLD_TOL = 15.0      # K: ein isothermer Abschnitt gilt als Haltestufe bei T, wenn seine Temperatur so nah an T liegt
HOLD_MIN = 1.0       # min: kürzere isotherme Abschnitte sind keine Haltestufe


def _m_after_hold(run: Run, m, T, stop=None):
    """Masse am Ende der isothermen Haltestufe bei T (ASTM D7582: Feuchte bei etwa 107 °C bzw. flüchtige Anteile bei etwa
    950 °C werden bis zur Massenkonstanz gehalten und erst danach abgelesen).

    Gibt (Masse in %, Index, True) zurück, wenn der Lauf bei T (± HOLD_TOL) mindestens HOLD_MIN lang isotherm war; die
    Masse ist der Median der letzten drei Punkte der Haltestufe. Sonst (m, Index, False) beim ersten Erreichen von T."""
    from .process import segments
    if run.has_T:
        for s in segments(run):
            if stop is not None and s["i0"] >= stop:
                break
            if s["kind"] != "iso" or s.get("T0") is None or abs(s["T0"] - T) > HOLD_TOL:
                continue
            if s["t1"] - s["t0"] < HOLD_MIN or s["i1"] - s["i0"] < 5:
                continue
            i1 = s["i1"] if stop is None else min(s["i1"], stop)
            Ts = run.T[s["i0"]:i1]
            near = np.nonzero(np.abs(Ts - np.nanmedian(Ts)) <= 1.0)[0]     # Ende der Haltestufe ohne den Anfang der folgenden Rampe
            if not len(near):
                continue
            j = s["i0"] + int(near[-1])
            return float(np.median(m[max(s["i0"], j - 2):j + 1])), int(j), True
    mm, j = _m_at_T(run, m, T, stop)
    return mm, j, False


def compose(run: Run, preset: str = "e1131", params: dict | None = None, switch: int | None = None, lang: str = "de") -> dict:
    """Anteile in % der Bezugsmasse (Einwaage oder Bezugsmasse aus dem Protokoll)."""
    from .process import gas_switch
    p = {**PRESETS.get(preset, PRESETS["e1131"])["params"], **(params or {})}
    m = run.pct()
    mg = run.mg()
    n = len(m)
    start = float(np.median(m[:3]))
    warn = []
    basis = None

    def tt(de, en):
        return _pick(lang, de, en)
    if switch is None:
        switch = gas_switch(run)
        if p.get("t_switch") not in (None, ""):
            switch = int(np.searchsorted(run.time(), float(p["t_switch"])))
    rows = []
    # Ablesungen und Terme je Zeile für die Messunsicherheit (uncert.py): Name -> {pct, T (Temperaturgrenze), i}
    read = {"S": {"pct": start, "T": None, "i": None}}

    def terms(plus, minus=None, basis="ref"):
        rows[-1]["_terms"] = {"plus": plus, "minus": minus, "basis": basis}

    def row(name, a_m, b_m, frm, to, note=""):
        v = a_m - b_m
        rows.append({"name": name, "from": frm, "to": to, "pct": float(v),
                     "mg": float(v / 100.0 * run.ref_mass()) if run.ref_mass() else None,
                     "note": note})

    if preset in ("e1131", "d7582"):
        T1, T2 = float(p["T1"]), float(p["T2"])
        stop = switch if switch else None
        # Mit isothermer Haltestufe bei T1 bzw. T2 wird am Ende der Haltestufe abgelesen (Massenkonstanz), sonst beim
        # ersten Erreichen der Temperatur.
        m1, j1, hold1 = _m_after_hold(run, m, T1, stop)
        if m1 is None:
            raise ValueError(tt(f"{T1:g} °C wird im Lauf nicht erreicht", f"{T1:g} °C is not reached in the run"))
        hold2 = False
        if switch:
            m2, j2 = float(m[switch]), switch
            to2 = (tt(f"Gaswechsel ({run.T[switch]:.0f} °C)", f"gas switch ({run.T[switch]:.0f} °C)") if run.has_T else tt("Gaswechsel", "gas switch"))
        else:
            m2, j2, hold2 = _m_after_hold(run, m, T2)
            if m2 is None:
                m2, j2 = float(m[-1]), n - 1
                warn.append(tt(f"{T2:g} °C nicht erreicht; Ende des Laufs verwendet", f"{T2:g} °C not reached; end of the run used"))
            to2 = f"{T2:g} °C"
        if preset == "d7582":
            if not hold1:
                warn.append(tt(f"Kein isothermer Abschnitt bei {T1:g} °C: Feuchte beim ersten Erreichen der Temperatur abgelesen, "
                               "nicht nach der Haltestufe (ASTM D7582 hält bis zur Massenkonstanz).",
                               f"No isothermal segment at {T1:g} °C: moisture read on first reaching the temperature, "
                               "not after the hold (ASTM D7582 holds until constant mass)."))
            if not switch and not hold2:
                warn.append(tt(f"Kein isothermer Abschnitt bei {T2:g} °C: flüchtige Anteile beim ersten Erreichen der Temperatur "
                               "abgelesen, nicht nach der Haltestufe.",
                               f"No isothermal segment at {T2:g} °C: volatile matter read on first reaching the temperature, "
                               "not after the hold."))
        end = float(np.median(m[-3:]))
        read["M1"] = {"pct": m1, "T": T1, "i": j1}
        read["M2"] = {"pct": m2, "T": (T2 if (not switch and j2 != n - 1) else None), "i": j2}
        read["E"] = {"pct": end, "T": None, "i": None}
        if preset == "e1131":
            row(tt("Feuchte / leichtflüchtige Anteile", "Moisture / light volatiles"), start, m1, tt("Start", "start"), f"{T1:g} °C")
            terms("S", "M1")
            row(tt("Mittelflüchtige Anteile (Polymer)", "Medium volatiles (polymer)"), m1, m2, f"{T1:g} °C", to2)
            terms("M1", "M2")
            if switch:
                row(tt("Brennbares (Russ / Kohlenstoff)", "Combustibles (soot / carbon)"), m2, end, to2, tt("Ende", "end"))
                terms("M2", "E")
                rows.append({"name": tt("Asche / Füllstoff (Rückstand)", "Ash / filler (residue)"), "from": tt("Ende", "end"), "to": "", "pct": end,
                             "mg": float(end / 100 * run.ref_mass()) if run.ref_mass() else None, "note": ""})
                terms("E")
            else:
                rows.append({"name": tt("Rückstand (Füllstoff, Asche, Russ)", "Residue (filler, ash, soot)"), "from": to2, "to": "", "pct": m2,
                             "mg": float(m2 / 100 * run.ref_mass()) if run.ref_mass() else None,
                             "note": tt("ohne Gaswechsel nicht getrennt", "not separated without a gas switch")})
                terms("M2")
                warn.append(tt("Kein Gaswechsel erkannt: Russ und Asche lassen sich nicht trennen (Zeit des Wechsels von Hand angeben).", "No gas switch found: soot and ash cannot be separated (enter the switch time by hand)."))
        else:
            # ASTM D7582: alle Werte auf die Analysenprobe wie eingewogen ("as-determined"): Bezug = Masse am Start
            # (m_start). Fixer Kohlenstoff = 100 − (Feuchte + Flüchtige + Asche), alle auf dieser Basis; die
            # wasserfreie Basis (dry) ist X_d = X · 100 / (100 − Feuchte). Liegt m_start nicht bei 100 % der
            # Bezugsmasse (z. B. Bezugsmasse bei 120 °C), werden die Werte auf m_start umgerechnet, damit die Basen
            # nicht gemischt werden.
            s = 100.0 / start if start > 0 else 1.0
            ref_mg = run.ref_mass()
            mg_start = start / 100.0 * ref_mg if ref_mg else None
            if abs(start - 100.0) > 0.05:
                warn.append(tt(f"Masse am Start = {start:.2f} % der Bezugsmasse; die Kurzanalyse ist auf die Masse am Start "
                               "(Analysenprobe wie eingewogen) umgerechnet.",
                               f"Mass at the start = {start:.2f} % of the reference mass; the proximate analysis is converted to the "
                               "mass at the start (analysis sample as weighed)."))

            def prow(name, v, frm, to, note=""):
                rows.append({"name": name, "from": frm, "to": to, "pct": float(v),
                             "mg": float(v / 100.0 * mg_start) if mg_start else None, "note": note})

            moist = (start - m1) * s
            vol = (m1 - m2) * s
            N_moist = tt("Feuchte", "Moisture")
            prow(N_moist, moist, tt("Start", "start"), f"{T1:g} °C")
            terms("S", "M1", "S")
            prow(tt("Flüchtige Bestandteile", "Volatile matter"), vol, f"{T1:g} °C", to2)
            terms("M1", "M2", "S")
            ash = end * s if switch else None
            if ash is None:
                warn.append(tt("Asche braucht den Wechsel auf Luft/O₂; ohne Wechsel kein fixer Kohlenstoff.", "Ash needs the switch to air/O₂; without it there is no fixed carbon."))
            else:
                fixed = 100.0 - moist - vol - ash
                prow(tt("Fixer Kohlenstoff (Differenz)", "Fixed carbon (difference)"), fixed, "", "", tt("100 − Feuchte − Flüchtige − Asche", "100 − moisture − volatiles − ash"))
                terms("M2", "E", "S")                    # 100 − Feuchte − Flüchtige − Asche = (m₂ − m_E)/m_S
                prow(tt("Asche", "Ash"), ash, tt("Ende", "end"), "")
                terms("E", None, "S")
            dry = 100.0 - moist
            for r in rows:
                if r["name"] != N_moist and dry > 0:
                    r["dry"] = float(r["pct"] / dry * 100.0)
            basis = {"de": "Werte wie bestimmt (bezogen auf die Analysenprobe am Start); Spalte „trocken“ = wasserfrei, "
                           "X·100/(100 − Feuchte)",
                     "en": "values as determined (based on the analysis sample at the start); column “dry” = moisture-free, "
                           "X·100/(100 − moisture)"}
    else:
        bounds = sorted(float(b) for b in p.get("bounds") or [])
        prev_m, prev_lab, prev_key = start, tt("Start", "start"), "S"
        for k, b in enumerate(bounds, 1):
            mb, jb = _m_at_T(run, m, b)
            if mb is None:
                warn.append(tt(f"{b:g} °C nicht erreicht", f"{b:g} °C not reached"))
                break
            read[f"B{k}"] = {"pct": mb, "T": b, "i": jb}
            row(f"{prev_lab} – {b:g} °C", prev_m, mb, prev_lab, f"{b:g} °C")
            terms(prev_key, f"B{k}")
            prev_m, prev_lab, prev_key = mb, f"{b:g} °C", f"B{k}"
        end = float(np.median(m[-3:]))
        read["E"] = {"pct": end, "T": None, "i": None}
        row(f"{prev_lab} – {tt('Ende', 'end')}", prev_m, end, prev_lab, tt("Ende", "end"))
        terms(prev_key, "E")
        rows.append({"name": tt("Rückstand", "Residue"), "from": tt("Ende", "end"), "to": "", "pct": end,
                     "mg": float(end / 100 * run.ref_mass()) if run.ref_mass() else None, "note": ""})
        terms("E")
    hold = {"T1": hold1, "T2": hold2} if preset in ("e1131", "d7582") else None
    return {"preset": preset, "label": PRESETS.get(preset, {}).get("en" if lang == "en" else "de", preset), "rows": rows, "warnings": warn, "hold": hold,
            "sentence": (PRESETS.get(preset, {}).get("sent") or {}).get("en" if lang == "en" else "de"),   # opening of the methods sentence
            "switch": switch, "switch_T": float(run.T[switch]) if switch and run.has_T else None,
            "ref": PRESETS.get(preset, {}).get("ref"), "params": p, "basis": basis, "_read": read}


# ----------------------------------------------------------------------------- Kalibrierung
OXALATE = [("H₂O", "oxalat1"), ("CO", "oxalat2"), ("CO₂", "oxalat3")]


def check_oxalate(steps: list[dict], tol: float = 0.5) -> dict:
    """Vergleicht die drei grössten Stufen (in Temperaturreihenfolge) mit den theoretischen Verlusten."""
    th = {r["key"]: r["loss"] for r in reactions()}
    big = sorted(sorted(steps, key=lambda s: -s["loss"])[:3], key=lambda s: s.get("T_peak") or s["t_peak"])
    rows = []
    for (gas, key), s in zip(OXALATE, big):
        d = s["loss"] - th[key]
        rows.append({"gas": gas, "theory": th[key], "measured": s["loss"], "delta": d, "ok": abs(d) <= tol,
                     "T_peak": s.get("T_peak")})
    ok = len(rows) == 3 and all(r["ok"] for r in rows)
    return {"rows": rows, "ok": ok, "tol": tol, "complete": len(rows) == 3}


# ITS-90-Fixpunkte (Erstarrungs-/Schmelzpunkte), Preston-Thomas (1990)
ITS90 = {"In": 156.5985, "Sn": 231.928, "Zn": 419.527, "Al": 660.323, "Ag": 961.78}


def two_point(measured: list[tuple[float, float]]) -> dict:
    """Lineare Temperaturkalibrierung T_wahr = a + b·T_gemessen aus Paaren (gemessen, Referenz)."""
    pts = [(float(x), float(y)) for x, y in measured]
    if len(pts) < 1:
        raise ValueError("mindestens ein Kalibrierpunkt")
    if len(pts) == 1:
        return {"a": pts[0][1] - pts[0][0], "b": 1.0, "n": 1}
    x = np.array([p[0] for p in pts])
    y = np.array([p[1] for p in pts])
    b, a = np.polyfit(x, y, 1)
    return {"a": float(a), "b": float(b), "n": len(pts), "resid": [float(v) for v in y - (a + b * x)]}
