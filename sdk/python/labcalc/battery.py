"""Batteries and electroplating on paper (ticket EC-8, first part).

All from Faraday's law and the potential table, no materials table yet:

* ``specific_capacity`` – theoretical capacity of one active material, Q = n·F / M (mAh/g = n·F / (3.6·M));
* ``reaction_capacity`` – capacity per mass of all reactants of a cell reaction, Q = n·F / Σ ν_i·M_i;
* ``specific_energy`` – theoretical specific energy W = E·Q (Wh/kg = V · mAh/g);
* ``ocv`` – open-circuit voltage of a cell from two couples (``potentials.cell``), ΔG = −n·F·E;
* ``load_voltage`` – U = U_0 − I·R_i with the internal (DC) resistance, power P = U·I;
* ``peukert`` – run time at current I from the rated capacity C at the rated time H: t = H·(C / (I·H))^k (Peukert 1897);
* ``plating`` – electroplated thickness d = η·M·I·t / (n·F·ρ·A) and the time for a target thickness.

Molar masses from ``chem.molar_mass`` (CIAAW standard atomic weights).
"""
from __future__ import annotations

import math
import re

from . import chem
from . import potentials as POT

F = chem.FARADAY
REFS_PEUKERT = ["peukert1897"]
REFS_FARADAY = ["bard"]


class BatteryError(ValueError):
    pass


def _M(formula) -> float:
    if isinstance(formula, (int, float)):
        M = float(formula)
    else:
        try:
            M = float(chem.molar_mass(str(formula))["M"])
        except Exception as e:                                  # noqa: BLE001 – the chem module raises its own errors
            raise BatteryError(f"Formel {formula!r}: {e}") from None
    if not (M > 0):
        raise BatteryError("molare Masse muss > 0 sein")
    return M


def _pos(x, name):
    x = float(x)
    if not (x > 0) or not math.isfinite(x):
        raise BatteryError(f"{name} muss > 0 sein")
    return x


def specific_capacity(formula, n: float) -> dict:
    """Theoretical specific capacity of an active material transferring n electrons per formula unit."""
    M, n = _M(formula), _pos(n, "n")
    q = n * F / M                                               # C/g
    return {"M": M, "n": n, "C_per_g": q, "mAh_g": q / 3.6, "C_per_kg": q * 1000.0}


def reaction_capacity(reactants, n: float) -> dict:
    """Capacity per total reactant mass: ``reactants`` = [(formula or M, ν), …] for n electrons of the cell reaction."""
    n = _pos(n, "n")
    if not reactants:
        raise BatteryError("Reaktanden fehlen")
    m = sum(_pos(nu, "ν") * _M(f) for f, nu in reactants)
    return {"M_sum": m, "n": n, "mAh_g": n * F / m / 3.6, "C_per_kg": n * F / m * 1000.0}


def specific_energy(E: float, mAh_g: float) -> dict:
    """W = E·Q: Wh/kg from V and mAh/g (numerically equal), J/kg in SI."""
    q = _pos(mAh_g, "Q")
    return {"Wh_kg": float(E) * q, "J_per_kg": float(E) * q * 3.6 * 1000.0}


def ocv(cathode: str, anode: str, T: float = POT.T0) -> dict:
    """Thermodynamic open-circuit voltage E = E°(cathode) − E°(anode) and ΔG° = −nFE."""
    return POT.cell(cathode, anode, T)


def load_voltage(U0: float, I: float, R: float) -> dict:
    """Terminal voltage under load (discharge current I > 0): U = U_0 − I·R_i; P = U·I; heat I²·R_i."""
    I, R = float(I), float(R)
    if R < 0:
        raise BatteryError("Innenwiderstand ≥ 0")
    U = float(U0) - I * R
    return {"U": U, "P": U * I, "P_loss": I * I * R, "drop": I * R}


def peukert(C: float, I: float, k: float, H: float) -> dict:
    """Run time t = H·(C/(I·H))^k; C rated capacity (charge), H rated discharge time, any consistent units.
    The effective capacity at I is I·t."""
    C, I, k, H = _pos(C, "C"), _pos(I, "I"), _pos(k, "k"), _pos(H, "H")
    t = H * (C / (I * H)) ** k
    return {"t": t, "C_eff": I * t, "k": k}


def plating(formula, n: float, I: float, t: float | None, rho: float, A: float, eta: float = 1.0,
            d_target: float | None = None) -> dict:
    """Electroplating by Faraday's law. SI in and out: I in A, t in s, ρ in kg/m³, A in m², d in m; M from the formula
    (or a number in g/mol). Returns the deposited mass, thickness d after time t, and the time for ``d_target``."""
    M = _M(formula) / 1000.0                                    # kg/mol
    n, I, rho, A = _pos(n, "n"), _pos(I, "I"), _pos(rho, "ρ"), _pos(A, "A")
    eta = float(eta)
    if not (0 < eta <= 1):
        raise BatteryError("Stromausbeute zwischen 0 und 1")
    rate = eta * M * I / (n * F)                                # kg/s
    out = {"M": M * 1000.0, "rate_kg_s": rate, "v_m_s": rate / (rho * A)}
    if t is not None:
        t = _pos(t, "t")
        out.update(t=t, m=rate * t, d=rate * t / (rho * A))
    if d_target is not None:
        out["t_for_d"] = _pos(d_target, "d") * rho * A / rate
    return out


def cite_sources(src: str) -> list[str]:
    keys = []
    if re.search(r"\b(Qsp|dplate|tplate)\s*\(", src or ""):
        keys += REFS_FARADAY
    return keys


# ----------------------------------------------------------------------------- Rechner
def calc_Qsp(ctx, formula, n):
    if not isinstance(formula, str):
        raise BatteryError('Qsp("LiFePO4", n) – Formel in Anführungszeichen')
    return specific_capacity(formula, n)["C_per_kg"]


def calc_dplate(ctx, formula, n, I, t, rho, A, eta=1.0):
    if not isinstance(formula, str):
        raise BatteryError('dplate("Ni", n, I, t, ρ, A, η) – Formel in Anführungszeichen')
    return plating(formula, n, I, t, rho, A, eta)["d"]


def calc_tplate(ctx, formula, n, I, d, rho, A, eta=1.0):
    if not isinstance(formula, str):
        raise BatteryError('tplate("Ni", n, I, d, ρ, A, η) – Formel in Anführungszeichen')
    return plating(formula, n, I, None, rho, A, eta, d_target=d)["t_for_d"]


def register_calc_functions():
    from . import expr as E
    from . import units as U
    g = "Elektrochemie"
    qm = tuple(a - b for a, b in zip(U.kind_dims("charge"), U.kind_dims("mass")))
    E.register_string_function("Qsp", calc_Qsp, 2, 2, qm,
                               'Qsp("LiFePO4", 1) – theoretische spezifische Kapazität n·F/M (in mAh/g umrechenbar)', g)
    E.register_string_function("dplate", calc_dplate, 6, 7, U.kind_dims("length"),
                               'dplate("Ni", 2, I, t, ρ, A, η) – galvanisch abgeschiedene Schichtdicke (Faraday)', g)
    E.register_string_function("tplate", calc_tplate, 6, 7, U.kind_dims("time"),
                               'tplate("Ni", 2, I, d, ρ, A, η) – Zeit für eine Schichtdicke d (Faraday)', g)
