"""Matrixfenster: Katalog, erkannte Eigenschaften, Zerlegungen, Variablen für eine gewählte Eigenschaft."""
from __future__ import annotations

import labcite
import numpy as np

from labcalc import expr as E

MAX_SIZE = 12


def _cell(x, known=None):
    if isinstance(x, bool) or x is None:
        raise E.CalcError("Die Matrix enthält ungültige Zellen")
    if isinstance(x, str) and known:                     # a cell that names what the sheet defines: k, 2*k + 1
        try:
            return complex(E.evaluate(E.parse(x), E.Ctx(names=known, complex_ok=True)))
        except (E.CalcError, TypeError, ValueError):
            pass
    if isinstance(x, (int, float)):
        return complex(x)
    if isinstance(x, dict) and "re" in x:
        return complex(float(x.get("re") or 0), float(x.get("im") or 0))
    raise E.CalcError("Die Matrix enthält noch Variablen")


def numeric(cells, known=None) -> np.ndarray:
    """Zellen aus der Seite -> Zahlenmatrix (reell, wenn kein Eintrag komplex ist)."""
    if not isinstance(cells, list) or not cells:
        raise E.CalcError("Keine Matrix angegeben")
    rows = [r if isinstance(r, list) else [r] for r in cells]
    if len({len(r) for r in rows}) != 1 or not rows[0]:
        raise E.CalcError("Die Zeilen der Matrix sind verschieden lang")
    if len(rows) > MAX_SIZE or len(rows[0]) > MAX_SIZE:
        raise E.CalcError(f"Matrizen bis {MAX_SIZE}×{MAX_SIZE}")
    A = np.array([[_cell(x, known) for x in r] for r in rows], dtype=complex)
    if not np.isfinite(A).all():
        raise E.CalcError("Die Matrix enthält keine endlichen Zahlen")
    return A.real if not np.any(A.imag) else A


def _json(v):
    a = np.asarray(v)
    if a.dtype == object:
        return str(v)
    if a.ndim == 0:
        z = complex(a)
        return z.real if not z.imag else {"re": z.real, "im": z.imag}
    if np.iscomplexobj(a) and not np.any(a.imag):
        a = a.real
    if np.iscomplexobj(a):
        return [_json(x) for x in a]
    return a.tolist()


def catalog() -> dict:
    from labcalc import matops as O
    from labcalc import matprops as P
    from labcalc import matsolve as MS
    refs = {k: {"short": labcite.short(v), "note": v.get("note", "")}
            for k, v in {**O.MATRIX_REFS, **P.MATRIX_PROP_REFS}.items()}
    return {"ops": O.CATALOG, "props": P.CATALOG, "decomp": list(O.DECOMPOSITIONS), "sympy": MS.available(), "refs": refs}


def route(name: str, req: dict, known=None) -> dict:
    if name == "catalog":
        return catalog()
    if name == "analyze":
        from labcalc import matprops as P
        return P.analyze(numeric(req.get("cells"), known))
    if name == "decompose":
        from labcalc import matops as O
        key = req.get("id")
        if key not in O.DECOMPOSITIONS:
            raise E.CalcError("Unbekannte Zerlegung")
        return {"id": key, "factors": {k: _json(v) for k, v in O.DECOMPOSITIONS[key](numeric(req.get("cells"), known)).items()}}
    if name == "solve":
        from labcalc import matsolve as MS
        return MS.solve_guarded({"cells": req.get("cells"), "goals": req.get("goals"),
                                 "domain": "complex" if req.get("domain") == "complex" else "real",
                                 "angle": "deg" if req.get("angle") == "deg" else "rad", "known": known})
    raise E.CalcError("Unbekannte Anfrage")
