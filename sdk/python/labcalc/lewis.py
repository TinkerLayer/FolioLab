"""Electron count of a drawn structure: lone pairs, unpaired electrons, formal charges, octets (Lewis formula).

The drawing fixes the bonds, the H atoms and the formal charges. What is left of the valence electrons of an atom is not
bonding:  n_i = V_i - q_i - b_i  with V_i valence electrons of the neutral atom (group number; groups 13 to 18: minus 10),
q_i formal charge and b_i the sum of its bond orders, H atoms included. n_i is split into pairs; an odd electron stays
unpaired. A free atom follows Hund's rule (N: one pair, three single electrons).

The module does not look for a better resonance structure: it counts what was drawn. Electrons of d and f shells that are
left at a metal are not drawn and are named in "undrawn".
"""
from __future__ import annotations

from . import chem as C

_CORES = (0, 2, 10, 18, 36, 54, 86)


class LewisError(ValueError):
    """The drawing has no electron count (unknown atom, aromatic bond, more bonds than electrons)."""


def valence_electrons(el: str) -> int | None:
    """Valence electrons of the neutral atom; None for the f elements (Ce-Yb, Th-No)."""
    if el in ("D", "T"):
        el = "H"
    if el not in C.SYMBOLS:
        raise LewisError(f"„{el}“ ist kein Element")
    Z = C.SYMBOLS.index(el) + 1
    if Z <= 2:
        return Z
    core = max(c for c in _CORES if c < Z)
    n = Z - core
    if core >= 54:
        if 4 <= n <= 16:
            return None
        n -= 14 if n > 16 else 0
    if core >= 18 and n >= 12:                              # a full d shell belongs to the core (Zn, Ga …)
        n -= 10
    return n


def is_main(el: str) -> bool:
    """s and p block, Zn group included (its d shell is full)."""
    if el in ("D", "T"):
        return True
    Z = C.SYMBOLS.index(el) + 1
    core = max(c for c in _CORES if c < Z)
    n = Z - core - (14 if core >= 54 and Z - core > 16 else 0)
    return n <= 2 or core < 18 or n >= 12


def count(atoms: list[dict], bonds: list[dict], h: list[int]) -> dict:
    """atoms: [{el, charge}], bonds: [{a, b, order}], h: H atoms at each atom that are not atoms of their own.

    Returns per atom "pairs", "single", "q", "around" (electrons around the atom) and the sums "valence" (None with an
    f element), "bonding_pairs", "lone_pairs", "unpaired", the atoms over or under the octet and the notes."""
    n = len(atoms)
    if len(h) != n:
        raise LewisError("Wasserstoffzahlen passen nicht zu den Atomen")
    order = [float(x) for x in h]
    deg = [int(x) for x in h]
    for b in bonds:
        if b["order"] not in (1, 2, 3):
            raise LewisError("aromatische oder unbestimmte Bindung: bitte als Einfach- und Doppelbindungen zeichnen")
        for i in (b["a"], b["b"]):
            order[i] += b["order"]
            deg[i] += 1
    out, over, under, undrawn = [], [], [], []
    total, known = sum(h), True
    for i, a in enumerate(atoms):
        V, q = valence_electrons(a["el"]), int(a.get("charge") or 0)
        rest = None if V is None else V - q - int(order[i])
        if V is None:
            known = False
            pairs = single = 0
            undrawn.append({"atom": i, "el": a["el"], "n": None})
        else:
            total += V - q
            if rest < 0 or (is_main(a["el"]) and a["el"] not in ("H", "D", "T") and rest > 8) or \
                    (a["el"] in ("H", "D", "T", "He") and 2 * order[i] + rest > 2):
                raise LewisError(f"{a['el']}: Bindungen und Ladung passen nicht zu {V} Valenzelektronen")
            if not is_main(a["el"]):
                pairs = single = 0
                if rest:
                    undrawn.append({"atom": i, "el": a["el"], "n": rest})
            elif not deg[i] and not q and 3 <= rest <= 7:   # free atom: Hund's rule
                single = min(rest, 8 - rest)
                pairs = (rest - single) // 2
            else:
                pairs, single = divmod(rest, 2)
        around = None if V is None else 2 * int(order[i]) + rest
        out.append({"pairs": pairs, "single": single, "q": q, "around": around})
        if deg[i] and around is not None and is_main(a["el"]) and a["el"] not in ("H", "D", "T"):
            if around > 8:
                over.append({"atom": i, "el": a["el"], "n": around})
            elif around < 8:
                under.append({"atom": i, "el": a["el"], "n": around})
    return {"atoms": out, "valence": total if known else None,
            "bonding_pairs": sum(b["order"] for b in bonds) + sum(h),
            "lone_pairs": sum(a["pairs"] for a in out), "unpaired": sum(a["single"] for a in out),
            "charge": sum(a["q"] for a in out), "over": over, "under": under, "undrawn": undrawn,
            "terms": _terms(atoms, h) if known else []}


def _terms(atoms, h) -> list[list]:
    """[[element, atoms, valence electrons each]] for the worked sum."""
    n: dict[str, int] = {}
    for a, k in zip(atoms, h):
        n[a["el"]] = n.get(a["el"], 0) + 1
        if k:
            n["H"] = n.get("H", 0) + k
    return [[el, k, valence_electrons(el)] for el, k in sorted(n.items())]
