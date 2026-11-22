"""Symbolic functions of the calculator lines with SymPy: limit, taylor (series), simplify, expand, factor, solve.

SymPy is optional and loaded on first use. The text of a call is read with the calculator's own restricted parser
(``expr.parse``) and converted to SymPy by a whitelist, never with ``eval`` or ``sympy.parse_expr``.

Rules
- Trigonometric functions work in radians; with the angle mode in degrees these functions refuse (no silent wrong answer).
- ``log(x)`` is the base-10 logarithm as everywhere in the calculator, ``ln`` the natural one.
- ``taylor(f, x, x0, n)`` is the polynomial up to and including degree n; ``series`` is the same.
- ``limit(f, x, a)`` is two-sided, ``limit(f, x, a, "+")`` or ``"-"`` one-sided. ``inf`` is oo.
- ``solve(eq, x)``: ``eq`` is ``lhs = rhs`` or an expression that is set to 0; several equations and unknowns:
  ``solve(eq1, eq2, x, y)`` (the trailing plain names are the unknowns). Other names stay parameters.
- Names that the sheet defines as plain numbers are inserted; names with a unit are refused (these functions work
  without units); the variable of the call is never replaced by a value.
- A call that takes longer than ``TIMEOUT`` seconds is abandoned with a message, and not started again for the same input.
"""
from __future__ import annotations

import ast
import re
import threading

from . import expr as E

FUNCS = ("limit", "taylor", "series", "simplify", "expand", "factor", "solve")
TIMEOUT = 10.0
_CALL = re.compile(r"^\s*(?:([^\W\d]\w*)\s*=\s*)?(" + "|".join(FUNCS) + r")\s*\((.*)\)\s*$", re.S)
_CACHE: dict = {}
_LOCK = threading.Lock()


class SymbolicError(E.CalcError):
    pass


def available() -> bool:
    try:
        import sympy  # noqa: F401
        return True
    except ImportError:
        return False


def _split_args(s: str) -> list:
    out, depth, cur, quote = [], 0, [], False
    for ch in s:
        if ch == '"':
            quote = not quote
        if not quote:
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
            elif ch == "," and depth == 0:
                out.append("".join(cur).strip())
                cur = []
                continue
        cur.append(ch)
    out.append("".join(cur).strip())
    return out


def parse_call(line: str):
    """``[name =] fn(args)`` -> (name or None, fn, [argument texts]); None if the line is not such a call."""
    m = _CALL.match(str(line))
    if not m:
        return None
    body = m.group(3)
    depth = 0
    for ch in body:                                 # the outer ( ) must close at the very end: not f(x)*g(y)
        depth += ch == "("
        depth -= ch == ")"
        if depth < 0:
            return None
    if depth:
        return None
    args = _split_args(body)
    return (E.norm_name(m.group(1)) if m.group(1) else None), m.group(2), [a for a in args if a != ""]


def _equation_text(s: str) -> str:
    """A single = at the top level becomes == so that the parser reads an equation."""
    depth = 0
    for i, ch in enumerate(s):
        depth += ch in "(["
        depth -= ch in ")]"
        if ch == "=" and depth == 0 and s[i - 1:i] not in ("<", ">", "!", "=") and s[i + 1:i + 2] != "=":
            return s[:i] + "==" + s[i + 1:]
    return s


class _Conv:
    def __init__(self, sp, variables, scalars, blocked, angle):
        self.sp, self.vars, self.scalars, self.blocked = sp, variables, scalars, blocked
        self.syms = {}
        self.used_blocked = set()
        self.deg = angle == "deg"

    def sym(self, name):
        if name not in self.syms:
            self.syms[name] = self.sp.Symbol(E.plain_name(name))
        return self.syms[name]

    def num(self, v):
        sp = self.sp
        if isinstance(v, bool):
            raise SymbolicError("Wert nicht erlaubt")
        if isinstance(v, int) or (float(v).is_integer() and abs(v) < 1e15):
            return sp.Integer(int(v))
        return sp.Rational(repr(float(v)))

    def go(self, n):
        sp = self.sp
        t = type(n)
        if t is ast.Constant:
            if isinstance(n.value, (int, float)):
                return self.num(n.value)
            raise SymbolicError("Nur Zahlen und Namen sind in symbolischen Funktionen erlaubt")
        if t is ast.Name:
            name = n.id
            if name in self.vars:
                return self.sym(name)
            if name == "pi":
                return sp.pi
            if name == "e" and name not in self.scalars:
                return sp.E
            if name == "inf":
                return sp.oo
            if name in ("i", "j") and name not in self.scalars:
                return sp.I
            if name in self.blocked:
                self.used_blocked.add(name)
                return self.sym(name)
            if name in self.scalars:
                return self.num(self.scalars[name])
            return self.sym(name)
        if t is ast.UnaryOp:
            v = self.go(n.operand)
            if isinstance(n.op, ast.USub):
                return -v
            if isinstance(n.op, ast.UAdd):
                return v
            raise SymbolicError("Operator nicht erlaubt")
        if t is ast.BinOp:
            a, b = self.go(n.left), self.go(n.right)
            op = type(n.op)
            if op is ast.Add:
                return a + b
            if op is ast.Sub:
                return a - b
            if op is ast.Mult:
                return a * b
            if op is ast.Div:
                return a / b
            if op is ast.Pow:
                return a ** b
            raise SymbolicError("Operator nicht erlaubt")
        if t is ast.Compare and len(n.ops) == 1 and isinstance(n.ops[0], ast.Eq):
            return sp.Eq(self.go(n.left), self.go(n.comparators[0]))
        if t is ast.Call and isinstance(n.func, ast.Name):
            f = n.func.id
            a = [self.go(x) for x in n.args]
            table = {"sin": sp.sin, "cos": sp.cos, "tan": sp.tan, "asin": sp.asin, "acos": sp.acos, "atan": sp.atan,
                     "sinh": sp.sinh, "cosh": sp.cosh, "tanh": sp.tanh, "asinh": sp.asinh, "acosh": sp.acosh,
                     "atanh": sp.atanh, "exp": sp.exp, "ln": sp.log, "sqrt": sp.sqrt, "abs": sp.Abs, "sign": sp.sign,
                     "erf": sp.erf, "erfc": sp.erfc, "gamma": sp.gamma, "cbrt": sp.cbrt, "floor": sp.floor,
                     "ceil": sp.ceiling, "atan2": sp.atan2}
            if f in ("sin", "cos", "tan", "asin", "acos", "atan", "atan2") and self.deg:
                raise SymbolicError("Symbolische Funktionen rechnen im Bogenmass: Winkelmodus auf rad stellen")
            if f in table and len(a) == (2 if f == "atan2" else 1):
                return table[f](*a)
            if f == "log" and len(a) in (1, 2):
                return sp.log(a[0], a[1] if len(a) == 2 else 10)
            if f == "log10" and len(a) == 1:
                return sp.log(a[0], 10)
            if f == "log2" and len(a) == 1:
                return sp.log(a[0], 2)
            raise SymbolicError(f"„{f}“ wird in symbolischen Funktionen nicht unterstützt")
        raise SymbolicError("Ausdruck für die symbolische Rechnung nicht unterstützt")


def _text_html(s: str) -> str:
    s = s.replace("**", "^").replace("*", "·").replace("oo", "∞")
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _first_name(node):
    return node.id if isinstance(node, ast.Name) else None


def _real(v):
    try:
        if v.is_number and v.is_real and v.is_finite:
            f = float(v)
            return f if f == f else None
    except (TypeError, ValueError):
        pass
    return None


def _compute(fn, args, scalars, blocked, angle):
    import sympy as sp
    if not args:
        raise SymbolicError(f"{fn}: Argumente fehlen")
    nodes = []
    for a in args:
        if len(a) >= 2 and a[0] == '"' and a[-1] == '"':
            nodes.append(ast.Constant(value=a[1:-1]))
            continue
        nodes.append(E.parse(_equation_text(a) if fn == "solve" else a, frozenset(E.BUILTINS)))
    variables, body, extra = set(), nodes, None
    if fn in ("limit", "taylor", "series"):
        if fn == "limit" and len(nodes) not in (3, 4):
            raise SymbolicError('limit(f, x, a) oder limit(f, x, a, "+") / limit(f, x, a, "-")')
        if fn != "limit" and len(nodes) != 4:
            raise SymbolicError("taylor(f, x, x0, n)")
        v = _first_name(nodes[1])
        if not v:
            raise SymbolicError(f"{fn}: das zweite Argument ist die Variable, z. B. {fn}(f, x, …)")
        variables = {v}
        extra = nodes[3] if fn == "limit" and len(nodes) == 4 else None
    elif fn == "solve":
        k = len(nodes)
        while k > 0 and isinstance(nodes[k - 1], ast.Name):
            k -= 1
        if k == len(nodes) or k == 0:
            raise SymbolicError("solve(Gleichung, x): Gleichung(en) zuerst, dann die Unbekannte(n), "
                                "z. B. solve(a*x^2 + b*x + c = 0, x)")
        variables = {n.id for n in nodes[k:]}
        body = nodes[:k]
    elif len(nodes) not in (1, 2):
        raise SymbolicError(f"{fn}(Ausdruck)")
    conv = _Conv(sp, variables, scalars, blocked, angle)
    out = {"fn": fn}
    if fn == "limit":
        f, x, a = conv.go(nodes[0]), conv.sym(nodes[1].id), conv.go(nodes[2])
        d = "+-"
        if extra is not None:
            if not (isinstance(extra, ast.Constant) and extra.value in ("+", "-")):
                raise SymbolicError('limit: die Richtung ist "+" oder "-"')
            d = extra.value
        res = sp.limit(f, x, a, d)
        out["input_tex"] = sp.latex(sp.Limit(f, x, a, d if d != "+-" else "+-"))
    elif fn in ("taylor", "series"):
        f, x, x0, n = conv.go(nodes[0]), conv.sym(nodes[1].id), conv.go(nodes[2]), conv.go(nodes[3])
        if not n.is_Integer or not 0 <= int(n) <= 30:
            raise SymbolicError("taylor: die Ordnung n ist eine ganze Zahl von 0 bis 30")
        res = sp.series(f, x, x0, int(n) + 1).removeO()
        out["input_tex"] = r"\mathrm{taylor}\left(%s, %s, %s, %s\right)" % tuple(sp.latex(v) for v in (f, x, x0, n))
    elif fn == "solve":
        eqs = [conv.go(n) for n in body]
        unk = [conv.sym(n.id) for n in nodes[len(body):]]
        res = sp.solve(eqs, unk, dict=True)
        out["input_tex"] = r"\mathrm{solve}\left(%s\right)" % ", ".join(sp.latex(v) for v in [*eqs, *unk])
    else:
        f = conv.go(nodes[0])
        res = {"simplify": sp.simplify, "expand": sp.expand, "factor": sp.factor}[fn](f)
        out["input_tex"] = r"\mathrm{%s}\left(%s\right)" % (fn, sp.latex(f))
    if conv.used_blocked:
        raise SymbolicError(f"{', '.join(sorted(conv.used_blocked))} hat eine Einheit; symbolische Funktionen rechnen "
                            "ohne Einheiten (Zahl ohne Einheit verwenden)")
    if fn == "solve":
        out["sets"] = [[(str(k), sp.latex(v), sp.sstr(v)) for k, v in s.items()] for s in res]
        out["tex"] = (r"\ \ \mathrm{oder}\ \ ".join(", ".join(f"{k} = {tx}" for k, tx, _ in s) for s in out["sets"])
                      if out["sets"] else r"\mathrm{keine\ L\ddot{o}sung}")
        out["html"] = (" oder ".join(", ".join(f"{k} = {_text_html(tx)}" for k, _, tx in s) for s in out["sets"])
                       if out["sets"] else "keine Lösung")
        out["text"] = None
        out["free"] = sorted({str(s) for d in res for v in d.values() for s in v.free_symbols})
        out["number"] = _real(next(iter(res[0].values()))) if len(res) == 1 and len(res[0]) == 1 else None
        return out
    out["tex"] = sp.latex(res)
    out["html"] = _text_html(sp.sstr(res))
    out["text"] = sp.sstr(res)
    out["free"] = sorted(str(s) for s in res.free_symbols)
    out["number"] = _real(res)
    return out


def run(fn: str, args: list, scalars=None, blocked=(), angle="rad") -> dict:
    """Result dict {tex, html, text, free, number, input_tex, ...}; raises SymbolicError. Cached per input."""
    scalars = {k: float(v) for k, v in (scalars or {}).items()}
    key = (fn, tuple(args), tuple(sorted(scalars.items())), tuple(sorted(blocked)), angle)
    with _LOCK:
        hit = _CACHE.get(key)
    if hit is not None:
        if isinstance(hit, Exception):
            raise hit
        return hit
    if not available():
        raise SymbolicError("Symbolische Funktionen brauchen SymPy (pip install sympy).")
    box = {}

    def work():
        try:
            box["out"] = _compute(fn, args, scalars, set(blocked), angle)
        except SymbolicError as e:
            box["err"] = e
        except E.CalcError as e:
            box["err"] = SymbolicError(str(e))
        except Exception as e:  # noqa: BLE001 - SymPy raises many kinds; the line shows the message
            msg = str(e).splitlines()[0] if str(e) else type(e).__name__
            box["err"] = SymbolicError(f"{fn}: {msg}")
    th = threading.Thread(target=work, daemon=True)
    th.start()
    th.join(TIMEOUT)
    if th.is_alive():
        res = SymbolicError(f"{fn}: Zeitlimit von {TIMEOUT:g} s überschritten; Ausdruck vereinfachen")
    else:
        res = box.get("out") or box.get("err") or SymbolicError(f"{fn}: keine Antwort")
    with _LOCK:
        if len(_CACHE) > 200:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = res
    if isinstance(res, Exception):
        raise res
    return res
