"""Common ions by structure, formula or name (data/ions.json), shared by the molecule designer and the equation cards.

The collection (molecules.json) holds compounds, so an ion drawn on its own was "unknown". A structure is compared by its
skeleton (molgraph.same_skeleton): every resonance structure of an ion is recognised, whichever one is drawn.
Monatomic cations are named from the element and the charge.
"""
from __future__ import annotations

from functools import lru_cache

from . import chem as C
from . import molgraph as G
from . import smiles as SM

# one common charge: the name needs no number (sodium ion); every other cation carries it (iron(III) ion)
_FIXED = {"H": 1, "Li": 1, "Na": 1, "K": 1, "Rb": 1, "Cs": 1, "Ag": 1, "Be": 2, "Mg": 2, "Ca": 2, "Sr": 2, "Ba": 2, "Ra": 2,
          "Zn": 2, "Cd": 2, "Al": 3, "Sc": 3, "Y": 3, "La": 3, "Ga": 3}
_ROMAN = ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII")


def _hill(m: G.Mol) -> str:
    return _with_charge(C._hill(m.element_counts()), m.charge())


def _with_charge(hill: str, q: int) -> str:
    return hill + (f"^{abs(q) if abs(q) > 1 else ''}{'+' if q > 0 else '-'}" if q else "")


@lru_cache(maxsize=1)
def table() -> list[dict]:
    out = []
    for smi, en, de, alias in (C._json("ions.json") or {}).get("ions", []):
        m = G.parse(smi)
        out.append({"smiles": smi, "en": en, "de": de, "alias": list(alias), "formula": SM.equation_formula(smi)[0],
                    "hill": _hill(m), "charge": m.charge()})
    return out


def source() -> str:
    return (C._json("ions.json") or {}).get("_source") or ""


@lru_cache(maxsize=1)
def _by_hill() -> dict:
    out: dict[str, list[dict]] = {}
    for r in table():
        out.setdefault(r["hill"], []).append(r)
    return out


def _monatomic(el: str, q: int) -> dict | None:
    """Monatomic cation; anions are in the table."""
    if q < 1 or q >= len(_ROMAN) or el not in C.SYMBOLS:
        return None
    i = C.SYMBOLS.index(el)
    de, en = C.NAMES_DE[i], C.NAMES_EN[i].lower()
    num = "" if _FIXED.get(el) == q else f"({_ROMAN[q]})"
    f = _with_charge(el, q)
    return {"smiles": f"[{el}+{q if q > 1 else ''}]", "en": f"{en}{num} ion", "de": f"{de}{num}-Ion", "alias": [], "formula": f,
            "hill": f, "charge": q}


def recognise(m: G.Mol) -> dict | None:
    """The ion of a drawn structure (one fragment with a charge), or None."""
    if not m.charge() or len(m.fragments()) != 1 or any(m.iso):
        return None
    if m.n() == 1 and not m.h[0]:
        mono = _monatomic(m.el[0], m.charge())
        if mono:
            return mono
    for r in _by_hill().get(_hill(m), []):
        if G.same_skeleton(m, G.parse(r["smiles"])):
            return r
    return None


def by_formula(hill: str) -> list[dict]:
    """Ions with this Hill formula, charge included ("O3S2^2-"); the more common one first."""
    hits = list(_by_hill().get(hill, []))
    if hits or "^" not in (hill or ""):
        return hits
    el, q = hill.split("^", 1)
    n = q.rstrip("+-")
    if q[-1:] != "+" or (n and not n.isdigit()):
        return []
    mono = _monatomic(el, int(n or 1))
    return [mono] if mono else []


def _element_ion(q: str) -> dict | None:
    """„eisen(iii)“, "sodium": element name with its charge number, or without one where only one charge is common."""
    name, _, num = q.partition("(")
    num = num.rstrip(")").upper()
    for names in (C.NAMES_DE, C.NAMES_EN):
        low = [x.lower() for x in names]
        if name in low:
            el = C.SYMBOLS[low.index(name)]
            return _monatomic(el, _ROMAN.index(num) if num in _ROMAN[1:] else 0 if num else _FIXED.get(el, 0))
    return None


def find(text: str) -> dict | None:
    """Exact name (German or English) or formula with its charge."""
    from . import substances as S
    q = S.norm(text).replace("−", "-")
    for suffix in ("-ion", " ion"):
        if q.endswith(suffix):
            hit = find(q[:-len(suffix)]) or _element_ion(q[:-len(suffix)])
            if hit:
                return hit
    if not q:
        return None
    for r in table():
        if q in {S.norm(x) for x in (r["en"], r["de"], *r["alias"])}:
            return r
    try:
        sp = C.parse_species(text.strip())
        return next(iter(by_formula(C.hill_formula(sp))), None) if sp.charge else None
    except C.ChemError:
        return None
