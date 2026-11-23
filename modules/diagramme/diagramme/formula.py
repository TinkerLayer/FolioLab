"""Formulas of a document (derived columns, filters, functions, scales, own fit models).

Every formula goes through `labcalc.expr` (the Rechner's language, units and constants), never `eval`. On top of it a
document may only use the functions in `ALLOWED`: calculating with values, no functions that allocate arrays of a size
given in the formula (`zeros`, `seq`, `rand`) or run loops (`sum`, `integral`, `nsolve`). The syntax tree is checked before anything is
evaluated, so attribute access, indexing tricks and unknown calls never reach evaluation.
"""
from __future__ import annotations

import ast
from functools import lru_cache

import numpy as np
from labcalc import expr as E
from labcalc import units as U

from .doc import LIMITS
from .messages import FormulaError

ALLOWED = frozenset((
    "sin", "cos", "tan", "cot", "asin", "acos", "atan", "atan2", "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "sqrt", "cbrt", "exp", "ln", "log", "log10", "log2", "abs", "sign", "floor", "ceil", "round", "mod", "hypot", "deg",
    "rad", "erf", "erfc", "gamma", "min", "max", "mean", "median", "std", "var", "cumsum", "if_", "if",
))
_NODES = (ast.Constant, ast.Name, ast.BinOp, ast.UnaryOp, ast.Compare, ast.BoolOp, ast.Call, ast.IfExp, ast.Load,
          ast.operator, ast.unaryop, ast.cmpop, ast.boolop)
_CATCH = (E.CalcError, TypeError, ValueError, ZeroDivisionError, OverflowError, RecursionError, MemoryError,
          FloatingPointError, np.linalg.LinAlgError, IndexError, KeyError, AttributeError)


def _check(tree, src: str) -> None:
    for n in ast.walk(tree):
        if not isinstance(n, _NODES):
            raise FormulaError(f"Formel nicht erlaubt: {src[:60]}", f"Formula not allowed: {src[:60]}")
        if isinstance(n, ast.Call):
            if not isinstance(n.func, ast.Name) or n.func.id not in ALLOWED or n.keywords:
                name = getattr(n.func, "id", "?")
                raise FormulaError(f"Funktion „{name}“ ist in Formeln nicht erlaubt.",
                                   f"Function “{name}” is not allowed in formulas.")
        if isinstance(n, ast.Name) and n.id.startswith("__"):
            raise FormulaError(f"Formel nicht erlaubt: {src[:60]}", f"Formula not allowed: {src[:60]}")
        if isinstance(n, ast.Constant) and not isinstance(n.value, (int, float, str)):
            raise FormulaError(f"Formel nicht erlaubt: {src[:60]}", f"Formula not allowed: {src[:60]}")


@lru_cache(maxsize=1024)
def _parse(src: str):
    if len(src) > LIMITS["formula"]:
        raise FormulaError(f"Formel länger als {LIMITS['formula']} Zeichen.",
                           f"Formula longer than {LIMITS['formula']} characters.")
    try:
        tree = E.parse(src, ALLOWED)
    except FormulaError:
        raise
    except _CATCH as e:
        raise FormulaError(str(e) if isinstance(e, E.CalcError) else f"Formel nicht lesbar: {src[:60]}",
                           E_en(e, src)) from None
    _check(tree, src)
    return tree


def E_en(e, src: str) -> str:
    import labmsg
    return labmsg.shared_en(str(e)) if isinstance(e, E.CalcError) else f"Formula not readable: {src[:60]}"


def parse(src) -> ast.AST:
    """The checked syntax tree of a formula; raises FormulaError."""
    s = str(src or "").strip()
    if not s:
        raise FormulaError("Leere Formel.", "Empty formula.")
    return _parse(s)


def names_in(src) -> set:
    """Variable names a formula uses (without functions and constants)."""
    tree = parse(src)
    funcs = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call)}
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id not in funcs and n.id not in U.CONSTANTS
            and n.id not in ("inf", "nan", "i", "j")}


def evaluate(src, names: dict, n: int | None = None) -> np.ndarray:
    """The formula as a float array (a single number is repeated to length `n`). Raises FormulaError."""
    tree = parse(src)
    try:
        with np.errstate(all="ignore"):
            v = E.evaluate(tree, E.Ctx(names=names))
        a = np.asarray(v)
    except FormulaError:
        raise
    except _CATCH as e:
        raise FormulaError(str(e) if isinstance(e, E.CalcError) else f"Formel nicht auswertbar: {str(src)[:60]}",
                           E_en(e, str(src)) if isinstance(e, E.CalcError) else f"Formula cannot be evaluated: {str(src)[:60]}") from None
    if a.dtype.kind == "c":
        if np.iscomplex(a).any():
            raise FormulaError(f"Formel ergibt komplexe Werte: {str(src)[:60]}", f"Formula gives complex values: {str(src)[:60]}")
        a = a.real
    if a.dtype.kind not in "fiub":
        raise FormulaError(f"Formel ergibt keine Zahlen: {str(src)[:60]}", f"Formula gives no numbers: {str(src)[:60]}")
    a = a.astype(float)
    if a.ndim > 1:
        raise FormulaError(f"Formel ergibt keine Spalte: {str(src)[:60]}", f"Formula gives no column: {str(src)[:60]}")
    if n is not None:
        if a.ndim == 0:
            return np.full(n, float(a))
        if a.size != n:
            raise FormulaError(f"Formel ergibt {a.size} Werte statt {n}: {str(src)[:60]}",
                               f"Formula gives {a.size} values instead of {n}: {str(src)[:60]}")
    return a


def mask(src, names: dict, n: int) -> np.ndarray:
    """A filter: True where the formula holds (NaN and 0 are False). An empty filter keeps every row."""
    if not str(src or "").strip():
        return np.ones(n, dtype=bool)
    tree = parse(src)
    try:
        with np.errstate(all="ignore"):
            v = np.asarray(E.evaluate(tree, E.Ctx(names=names)))
    except _CATCH as e:
        raise FormulaError(str(e) if isinstance(e, E.CalcError) else f"Filter nicht auswertbar: {str(src)[:60]}",
                           E_en(e, str(src)) if isinstance(e, E.CalcError) else f"Filter cannot be evaluated: {str(src)[:60]}") from None
    if v.dtype.kind not in "bfiu":
        raise FormulaError(f"Filter ergibt keine Bedingung: {str(src)[:60]}", f"Filter gives no condition: {str(src)[:60]}")
    if v.ndim == 0:
        return np.full(n, bool(v) and v == v)
    if v.size != n:
        raise FormulaError(f"Filter ergibt {v.size} Werte statt {n}.", f"Filter gives {v.size} values instead of {n}.")
    return np.nan_to_num(v.astype(float), nan=0.0) != 0


_PY_FUNCS = {"sin": "np.sin", "cos": "np.cos", "tan": "np.tan", "asin": "np.arcsin", "acos": "np.arccos", "atan": "np.arctan",
             "atan2": "np.arctan2", "sinh": "np.sinh", "cosh": "np.cosh", "tanh": "np.tanh", "sqrt": "np.sqrt", "cbrt": "np.cbrt",
             "exp": "np.exp", "ln": "np.log", "log10": "np.log10", "log2": "np.log2", "abs": "np.abs", "sign": "np.sign",
             "floor": "np.floor", "ceil": "np.ceil", "hypot": "np.hypot"}


class _ToNumpy(ast.NodeTransformer):
    def __init__(self, var: str):
        self.var = var

    def visit_Call(self, node):
        name = node.func.id
        if name not in _PY_FUNCS:
            raise KeyError(name)
        node.args = [self.visit(a) for a in node.args]
        node.func = ast.Name(id=_PY_FUNCS[name], ctx=ast.Load())
        return node

    def visit_Name(self, node):
        if node.id == self.var:
            return node
        if node.id in U.CONSTANTS:
            return ast.Constant(float(U.CONSTANTS[node.id][0]))
        raise KeyError(node.id)


def to_python(src, var: str = "x") -> str | None:
    """The formula as Python/numpy source of one variable, for the standalone script; None when it has no direct form."""
    import copy
    try:
        tree = _ToNumpy(var).visit(copy.deepcopy(parse(src)))
        return ast.unparse(tree)
    except (KeyError, FormulaError, ValueError, TypeError):
        return None
