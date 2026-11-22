"""Stammfunktion für ``integral(f, x)`` und ``integral(f)`` (Integral ohne Grenzen).

Die Rechnung macht SymPy in einem eigenen, dauerhaft laufenden Prozess: ein schwieriges Integral kann lange dauern und
wird nach ``LIMIT_S`` abgebrochen, ohne den Server zu blockieren. Der Ausdruck geht über einen festen Übersetzer
(nie über ``sympify``) hin und zurück. Jedes Ergebnis wird mit dem Rechner selbst geprüft: die numerische Ableitung der
Stammfunktion muss an mehreren Stellen den Integranden ergeben.

Konventionen:
- Die Integrationskonstante wird angezeigt, gilt in späteren Rechnungen aber als C = 0.
- ∫1/x dx = ln|x|: wenn der Integrand keinen Logarithmus enthält, steht im Ergebnis ln|u| statt ln(u).
- Fallunterscheidungen in einem Parameter (∫x^n dx mit n ≠ −1): es gilt der allgemeine Fall, die Bedingung steht als
  Hinweis an der Zeile. Fallunterscheidungen in x bleiben als ``if`` stehen.
- Nenner ohne geschlossene Nullstellen: Partialbruchzerlegung mit numerischen Nullstellen, mit Hinweis.
- Im Gradmodus gilt sin(x) = sin(π·x/180), wie in ``labcalc.deriv``.
"""
from __future__ import annotations

import ast
import atexit
import copy
import json
import math
import os
import queue
import random
import subprocess
import sys
import threading

import numpy as np

from . import deriv as D
from . import expr as E
from . import units as U

LIMIT_S = 12.0
_FIXED = ("pi", "e", "tau", "i", "j", "inf", "nan")


class AntiderivError(E.CalcError):
    """Meldung in beiden Sprachen; ``str()`` ist Deutsch wie bei allen Fehlern des Rechners."""

    def __init__(self, de: str, en: str):
        super().__init__(de)
        self.de, self.en = de, en

    def text(self, lang="de"):
        return self.en if lang == "en" else self.de


# ----------------------------------------------------------------------------- Ausdrucksbaum
def _is_indef(n) -> bool:
    return (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "integral"
            and len(n.args) in (1, 2))


def has_indef(node) -> bool:
    """Enthält der Ausdruck ein Integral ohne Grenzen?"""
    return any(_is_indef(n) for n in ast.walk(node))


def carries_constant(n) -> bool:
    """Darf hinter dem Ergebnis „+ C“ stehen? Nur wenn das Integral als Summand steht, höchstens mit Zahlenfaktor."""
    if _is_indef(n):
        return True
    if isinstance(n, ast.UnaryOp):
        return carries_constant(n.operand)
    if isinstance(n, ast.BinOp):
        if isinstance(n.op, (ast.Add, ast.Sub)):
            return carries_constant(n.left) or carries_constant(n.right)
        if isinstance(n.op, ast.Mult):
            return (carries_constant(n.left) and not _names_in(n.right)) or (carries_constant(n.right) and not _names_in(n.left))
        if isinstance(n.op, ast.Div):
            return carries_constant(n.left) and not _names_in(n.right)
    return False


def _names_in(node):
    called = {id(c.func) for c in ast.walk(node) if isinstance(c, ast.Call)}
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.Name) and id(n) not in called and n.id not in out:
            out.append(n.id)
    return out


def var_of(f, known=(), prefer=()) -> str:
    """Integrationsvariable, wenn sie nicht angegeben ist. Geraten wird nie: bei mehreren offenen Namen eine Meldung."""
    seen = [n for n in _names_in(f) if n not in _FIXED and (n not in U.CONSTANTS or n in known)]
    if not seen:
        return "x"
    pref = [n for n in seen if n in prefer]
    if len(pref) == 1:
        return pref[0]
    open_names = [n for n in seen if n not in known]
    if len(open_names) == 1:
        return open_names[0]
    if len(seen) == 1:
        return seen[0]
    names = ", ".join(open_names or seen)
    raise AntiderivError(f"Integral: nach welcher Variable ({names})? Bitte hinter dem d eintragen",
                         f"Integral: with respect to which variable ({names})? Please enter it after the d")


def fill_vars(node, ctx, prefer=()):
    """integral(f) -> integral(f, x): für die Anzeige und alles Weitere steht die Variable dann da."""
    if not any(_is_indef(n) and len(n.args) == 1 for n in ast.walk(node)):
        return node

    class _Fill(ast.NodeTransformer):
        def visit_Call(self, n):
            n.args = [self.visit(a) for a in n.args]
            if _is_indef(n) and len(n.args) == 1:
                n.args.append(ast.Name(id=var_of(n.args[0], set(ctx.names), prefer), ctx=ast.Load()))
            return n
    return _Fill().visit(copy.deepcopy(node))


def _inline(node, funcs, angle):
    """Eigene Funktionen und Ableitungen im Integranden einsetzen."""
    if D.has_deriv(node):
        node = D.expand(node, funcs, angle)[0]
    if not funcs:
        return node

    def go(n, depth):
        if depth > 30:
            raise E.CalcError("Integral: zu tiefe Verschachtelung eigener Funktionen")

        class _In(ast.NodeTransformer):
            def visit_Call(self, c):
                c.args = [self.visit(a) for a in c.args]
                fn = c.func.id if isinstance(c.func, ast.Name) else None
                if fn in funcs:
                    args, body = funcs[fn]
                    if len(args) != len(c.args):
                        raise E.CalcError(f"{fn} erwartet {len(args)} Argument(e)")
                    return go(D.subst(body, dict(zip(args, c.args))), depth + 1)
                return c
        return _In().visit(copy.deepcopy(n))
    return go(node, 0)


_CACHE: dict = {}


def antiderivative(f_node, x, angle="rad", shadow=()):
    """-> (Ausdruck der Stammfunktion, Hinweise als [(de, en)]). Fehler: AntiderivError."""
    shadow = tuple(sorted(n for n in shadow if n in _FIXED))
    key = (D.text(f_node), x, angle, shadow)
    hit = _CACHE.get(key)
    if hit is None:
        out = _ask({"f": key[0], "x": x, "angle": angle, "shadow": list(shadow)})
        hit = ({"de": out["error_de"], "en": out["error_en"]} if "error_de" in out
               else (E.parse(out["text"]), [tuple(t) for t in out.get("notes", [])]))
        if len(_CACHE) > 512:
            _CACHE.clear()
        _CACHE[key] = hit
    if isinstance(hit, dict):
        raise AntiderivError(hit["de"], hit["en"])
    return copy.deepcopy(hit[0]), list(hit[1])


def _call_result(args, ctx, prefer=()):
    f = args[0]
    if len(args) == 2:
        if not isinstance(args[1], ast.Name):
            raise E.CalcError("integral: das zweite Argument ist die Variable, z. B. integral(x^2, x)")
        x = args[1].id
    else:
        x = var_of(f, set(ctx.names), prefer)
    res, notes = antiderivative(_inline(f, ctx.funcs, ctx.angle), x, ctx.angle, [n for n in _FIXED if n in ctx.names])
    return res, x, notes


def evaluate_call(args, ctx, local):
    """Ausdruck der Stammfunktion für die Auswertung an der Stelle (eigene Funktion, Grafik)."""
    res, _, notes = _call_result(args, ctx, set(local or ()))
    for de, _en in notes:
        ctx.note(de)
    return res


def expand(node, ctx, lang="de"):
    """Alle Integrale ohne Grenzen durch ihre Stammfunktion ersetzen -> (Ausdruck, Variablen, Hinweise)."""
    variables, notes = [], []

    def walk(n):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            c = ast.Call(func=n.func, args=[walk(a) for a in n.args], keywords=[])
            if _is_indef(c):
                res, x, nn = _call_result(c.args, ctx)
                if x not in variables:
                    variables.append(x)
                for t in nn:
                    s = t[1] if lang == "en" else t[0]
                    if s not in notes:
                        notes.append(s)
                return res
            return c
        for field, old in ast.iter_fields(n):
            if isinstance(old, list):
                setattr(n, field, [walk(v) if isinstance(v, ast.expr) else v for v in old])
            elif isinstance(old, ast.expr):
                setattr(n, field, walk(old))
        return n
    try:
        return walk(copy.deepcopy(node)), variables, notes
    except AntiderivError as e:
        raise E.CalcError(e.text(lang)) from None


# ----------------------------------------------------------------------------- Rechenprozess
class _Worker:
    def __init__(self):
        self.proc, self.lines = None, None
        self.lock = threading.Lock()

    def start(self):
        sdk = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env = dict(os.environ)
        env["PYTHONPATH"] = sdk + os.pathsep + env.get("PYTHONPATH", "")
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.proc = subprocess.Popen([sys.executable, "-m", "labcalc.antideriv"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                     bufsize=1, env=env, cwd=sdk, creationflags=flags)
        self.lines = queue.Queue()
        threading.Thread(target=self._read, args=(self.proc, self.lines), daemon=True).start()

    @staticmethod
    def _read(proc, lines):
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)

    def stop(self):
        p, self.proc = self.proc, None
        if p is not None:
            try:
                p.kill()
                p.wait(timeout=3)
                p.stdin.close()
                p.stdout.close()
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass

    def ask(self, payload):
        with self.lock:
            if self.proc is None or self.proc.poll() is not None:
                self.stop()
                self.start()
            try:
                self.proc.stdin.write(json.dumps(payload) + "\n")
                self.proc.stdin.flush()
                line = self.lines.get(timeout=LIMIT_S)
            except queue.Empty:
                self.stop()
                return {"error_de": f"Keine Stammfunktion innerhalb von {LIMIT_S:.0f} s gefunden",
                        "error_en": f"No antiderivative found within {LIMIT_S:.0f} s"}
            except OSError:
                line = None
            if line is None:
                self.stop()
                return {"error_de": "Die Rechnung wurde abgebrochen", "error_en": "The calculation was aborted"}
            return json.loads(line)


_WORKER = _Worker()
atexit.register(_WORKER.stop)


def _ask(payload):
    return _WORKER.ask(payload)


# ----------------------------------------------------------------------------- Im Rechenprozess: SymPy
def _to_sympy(node, x, deg, shadow):
    import sympy as sp
    symbols = {}

    def name(n):
        if n == x.name:
            return x
        if n not in shadow:
            fixed = {"pi": sp.pi, "e": sp.E, "tau": 2 * sp.pi, "i": sp.I, "j": sp.I}.get(n)
            if fixed is not None:
                return fixed
        return symbols.setdefault(n, sp.Symbol(n, real=True))

    def rad(u):
        return u * sp.pi / 180 if deg else u

    def deg_of(v):
        return v * 180 / sp.pi if deg else v

    one = {"sin": lambda u: sp.sin(rad(u)), "cos": lambda u: sp.cos(rad(u)), "tan": lambda u: sp.tan(rad(u)),
           "cot": lambda u: sp.cot(rad(u)), "asin": lambda u: deg_of(sp.asin(u)), "acos": lambda u: deg_of(sp.acos(u)),
           "atan": lambda u: deg_of(sp.atan(u)), "sinh": sp.sinh, "cosh": sp.cosh, "tanh": sp.tanh, "asinh": sp.asinh,
           "acosh": sp.acosh, "atanh": sp.atanh, "sqrt": sp.sqrt, "cbrt": lambda u: u ** sp.Rational(1, 3),
           "exp": sp.exp, "ln": sp.log, "log": lambda u: sp.log(u) / sp.log(10), "log10": lambda u: sp.log(u) / sp.log(10),
           "log2": lambda u: sp.log(u) / sp.log(2), "abs": sp.Abs, "sign": sp.sign, "erf": sp.erf, "erfc": sp.erfc}

    def go(n):
        if isinstance(n, ast.Constant):
            v = n.value
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise AntiderivError("Integral: Wert im Ausdruck nicht lesbar", "Integral: cannot read a value in the expression")
            return sp.Integer(v) if isinstance(v, int) else sp.Rational(repr(v))
        if isinstance(n, ast.Name):
            return name(n.id)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            a = go(n.operand)
            return -a if isinstance(n.op, ast.USub) else a
        if isinstance(n, ast.BinOp):
            a, b = go(n.left), go(n.right)
            op = type(n.op)
            if op is ast.Add:
                return a + b
            if op is ast.Sub:
                return a - b
            if op in (ast.Mult, ast.MatMult):
                return a * b
            if op is ast.Div:
                return a / b
            if op is ast.Pow:
                return a ** b
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            fn, args = n.func.id, n.args
            if fn in one and len(args) == 1:
                return one[fn](go(args[0]))
            if fn == "log" and len(args) == 2:
                return sp.log(go(args[0])) / sp.log(go(args[1]))
            if fn == "root" and len(args) == 2:
                return go(args[0]) ** (1 / go(args[1]))
            raise AntiderivError(f"Integral ohne Grenzen: für „{fn}“ gibt es keine Stammfunktion",
                                 f"Integral without limits: no antiderivative for “{fn}”")
        raise AntiderivError("Integral ohne Grenzen: dieser Ausdruck wird nicht unterstützt",
                             "Integral without limits: this expression is not supported")
    return go(node)


def _cond_text(c):
    import sympy as sp
    if isinstance(c, sp.Ne):
        return f"{_text(c.lhs, False)} ≠ {_text(c.rhs, False)}"
    if isinstance(c, sp.And):
        return ", ".join(_cond_text(a) for a in c.args)
    return str(c)


def _generic_case(F, x, notes):
    """Fallunterscheidung in einem Parameter: der allgemeine Fall gilt, die Bedingung wird genannt."""
    import sympy as sp
    for _ in range(8):
        todo = [p for p in F.atoms(sp.Piecewise) if not p.args[0].cond.has(x)]
        if not todo:
            break
        p = todo[0]
        expr, cond = p.args[0]
        if cond != sp.true:
            t = _cond_text(cond)
            notes.append((f"gilt für {t}", f"valid for {t}"))
        F = F.xreplace({p: expr})
    return F


NUMERIC_NOTE = ("Koeffizienten numerisch: der Nenner hat keine geschlossenen Nullstellen",
                "coefficients are numerical: the denominator has no closed-form roots")


def _fl(v):
    import sympy as sp
    return sp.Float(float(v), 13)


def _log_terms(x, pairs):
    """Σ c·ln(x − s) über alle Nullstellen s -> reelle Summe: konjugierte Paare ergeben ln und atan."""
    import sympy as sp
    out = sp.Integer(0)
    for c, s in pairs:
        if abs(s.imag) < 1e-11 * max(1.0, abs(s)):
            out += _fl(c.real) * sp.log(sp.Abs(x - _fl(s.real)))
        elif s.imag > 0:                         # c·ln(x−s) + c̄·ln(x−s̄), Konstanten fallen weg
            a, b = _fl(s.real), _fl(s.imag)
            out += _fl(c.real) * sp.log((x - a) ** 2 + b ** 2) - 2 * _fl(c.imag) * sp.atan((x - a) / b)
    return out


def _hard_rational(f, x) -> bool:
    """Gebrochen rational in x allein, und der Nenner hat einen unzerlegbaren Faktor ab Grad 3?"""
    import sympy as sp
    if f.free_symbols - {x} or not f.is_rational_function(x):
        return False
    d = sp.fraction(sp.together(f))[1]
    if not d.has(x):
        return False
    return any(sp.Poly(g, x).degree() >= 3 for g, _ in sp.factor_list(d, x)[1])


def _rational_numeric(f, x):
    """Polynomteil und Hermite-Reduktion exakt, der logarithmische Teil mit numerischen Nullstellen (Residuen)."""
    import sympy as sp
    from sympy.integrals.rationaltools import ratint_ratpart
    n, d = sp.fraction(sp.cancel(f))
    p, q = sp.Poly(n, x), sp.Poly(d, x)
    poly, rem = p.div(q)
    out = sp.integrate(poly.as_expr(), x)
    if rem.is_zero:
        return out
    rat, log_part = ratint_ratpart(rem, q, x)
    out += rat
    if log_part == 0:
        return out
    a, b = sp.fraction(sp.cancel(log_part))
    A1, B1 = sp.Poly(a, x), sp.Poly(b, x)
    dB = B1.diff(x)
    pairs = []
    for r in B1.nroots(n=30, maxsteps=300):
        pairs.append((complex((A1.as_expr() / dB.as_expr()).subs(x, r).evalf(25)), complex(r)))
    return out + _log_terms(x, pairs)


def _numeric_rootsum(F, x, notes):
    """RootSum (Nenner ohne geschlossene Nullstellen) -> reelle Summe aus ln und atan mit numerischen Nullstellen."""
    import sympy as sp
    sums = list(F.atoms(sp.RootSum))
    if not sums:
        return F

    for rs in sums:
        t = rs.fun.variables[0]
        logs = list(rs.fun.expr.atoms(sp.log))
        if len(logs) != 1:
            raise AntiderivError("Keine geschlossene Stammfunktion gefunden", "No closed-form antiderivative found")
        coef = sp.cancel(rs.fun.expr / logs[0])
        u = sp.expand(logs[0].args[0])
        A1, B1 = u.coeff(x, 1), u.coeff(x, 0)
        if coef.has(x) or sp.expand(u - A1 * x - B1) != 0:
            raise AntiderivError("Keine geschlossene Stammfunktion gefunden", "No closed-form antiderivative found")
        pairs = [(complex(coef.subs(t, r).evalf(25)), complex((-B1 / A1).subs(t, r).evalf(25)))
                 for r in rs.poly.nroots(n=30, maxsteps=300)]
        F = F.xreplace({rs: _log_terms(x, pairs)})
    notes.append(NUMERIC_NOTE)
    return F


def _abs_logs(F, f, x):
    """∫1/x dx = ln|x|: Beträge in den Logarithmen, wenn der Integrand selbst keinen enthält."""
    import sympy as sp
    if f.has(sp.log):
        return F

    def positive(u):
        if not u.has(x):
            return bool(u.is_positive)
        try:
            p = sp.Poly(u, x)
            return float(p.LC()) > 0 and all(abs(complex(r).imag) > 1e-12 for r in p.nroots(n=20, maxsteps=200))
        except (sp.PolynomialError, sp.polys.polyerrors.PolynomialError, TypeError, ValueError):
            return False

    def fix(u):
        return sp.log(u) if u.has(sp.Abs) or positive(u) or not u.has(x) else sp.log(sp.Abs(u))
    return F.replace(sp.log, fix)


def _par(e, deg):
    s = _text(e, deg)
    return f"({s})" if e.is_Add or e.is_Mul or e.is_Pow or s.startswith("-") else s


def _text(e, deg) -> str:
    """SymPy -> Schreibweise des Rechners. Andere Funktionen als die des Rechners (Si, Ei …): Meldung."""
    import sympy as sp
    if isinstance(e, (bool, sp.logic.boolalg.BooleanTrue, sp.logic.boolalg.BooleanFalse)):
        raise AntiderivError("Keine geschlossene Stammfunktion gefunden", "No closed-form antiderivative found")
    if e.is_Integer:
        return str(int(e))
    if e.is_Rational:
        return f"{e.p}/{e.q}"
    if e.is_Float:
        return format(float(e), ".12g")
    if e is sp.pi:
        return "pi"
    if e is sp.E:
        return "e"
    if e is sp.I:
        raise AntiderivError("Die Stammfunktion ist nur komplex darstellbar", "The antiderivative exists only in complex form")
    if e.is_Symbol:
        return e.name
    if e.is_Add:
        s = ""
        for t in e.as_ordered_terms():
            neg = t.could_extract_minus_sign()
            part = _text(-t if neg else t, deg)
            s = (f"-{part}" if neg else part) if not s else f"{s} {'-' if neg else '+'} {part}"
        return s
    if e.is_Mul or (e.is_Pow and e.exp.is_negative):
        if e.could_extract_minus_sign():
            inner = -e
            return f"-{_par(inner, deg) if inner.is_Add else _text(inner, deg)}"
        n, d = sp.fraction(e)
        if d != 1:
            return f"{_par(n, deg) if n.is_Add or n.is_Mul else _text(n, deg)}/{_par(d, deg)}"
        return "*".join(_par(a, deg) if a.is_Add else _text(a, deg) for a in e.as_ordered_factors())
    if e.is_Pow:
        b, x = e.base, e.exp
        if b is sp.E:
            return f"exp({_text(x, deg)})"
        if x == sp.Rational(1, 2):
            return f"sqrt({_text(b, deg)})"
        return f"{_par(b, deg)}^{_par(x, deg) if not x.is_Integer else _text(x, deg)}"
    if isinstance(e, sp.Piecewise):
        pairs = list(e.args)
        out = _text(pairs[-1][0], deg)
        for expr, cond in reversed(pairs[:-1]):
            if not isinstance(cond, (sp.core.relational.Relational)):
                raise AntiderivError("Keine geschlossene Stammfunktion gefunden", "No closed-form antiderivative found")
            op = {sp.Le: "<=", sp.Lt: "<", sp.Ge: ">=", sp.Gt: ">"}.get(type(cond))
            if op is None:
                raise AntiderivError("Keine geschlossene Stammfunktion gefunden", "No closed-form antiderivative found")
            out = f"if({_text(cond.lhs, deg)} {op} {_text(cond.rhs, deg)}, {_text(expr, deg)}, {out})"
        return out
    if e.is_Function:
        fn = type(e)
        trig = {sp.sin: "sin", sp.cos: "cos", sp.tan: "tan", sp.cot: "cot"}
        if fn in trig:
            u = e.args[0]
            return f"{trig[fn]}({_text(sp.simplify(u * 180 / sp.pi) if deg else u, deg)})"
        arc = {sp.asin: "asin", sp.acos: "acos", sp.atan: "atan"}
        if fn in arc:
            s = f"{arc[fn]}({_text(e.args[0], deg)})"
            return f"pi/180*{s}" if deg else s
        plain = {sp.sinh: "sinh", sp.cosh: "cosh", sp.tanh: "tanh", sp.asinh: "asinh", sp.acosh: "acosh", sp.atanh: "atanh",
                 sp.log: "ln", sp.exp: "exp", sp.Abs: "abs", sp.erf: "erf", sp.erfc: "erfc", sp.sign: "sign"}
        if fn in plain:
            return f"{plain[fn]}({_text(e.args[0], deg)})"
        n = fn.__name__
        raise AntiderivError(f"Die Stammfunktion braucht die Spezialfunktion {n}, die der Rechner nicht kennt",
                             f"The antiderivative needs the special function {n}, which the calculator does not have")
    raise AntiderivError("Keine geschlossene Stammfunktion gefunden", "No closed-form antiderivative found")


def _check(f_node, F_node, x, angle, shadow) -> str:
    """Numerische Probe mit dem Rechner: d/dx F = f. -> "ok", "bad" oder "unchecked" (zu wenige gültige Stellen)."""
    rng = random.Random(7)
    names = {}
    for n in _names_in(f_node) + _names_in(F_node):
        if n != x and n not in names and (n in shadow or (n not in _FIXED and n not in U.CONSTANTS)):
            names[n] = rng.uniform(0.7, 2.4)
    ctx = E.Ctx(names=names, angle=angle)
    scale = 11.0 if angle == "deg" else 1.0
    good = 0

    def F(t):
        v = E.evaluate(F_node, ctx, {x: t})
        return np.real(v) if np.iscomplexobj(v) and not np.any(np.imag(v)) else v

    with np.errstate(all="ignore"):
        for p in (-8.1, -5.3, -3.1, -2.2, -1.4, -0.7, 0.3, 0.6, 1.2, 1.9, 2.7, 3.6, 5.3, 8.1, 13.7):
            t = p * scale
            try:
                fv = E.evaluate(f_node, ctx, {x: t})
                if np.iscomplexobj(fv) or not np.isfinite(fv):
                    continue
                if np.iscomplexobj(F(t)) or not np.isfinite(F(t)):
                    continue
                dv, err = E.deriv_est(F, t, 1)
            except (E.CalcError, ValueError, TypeError, ZeroDivisionError, OverflowError):
                continue
            dv, err, fv = float(np.real(dv)), float(np.real(err)), float(fv)
            size = max(1.0, abs(fv), abs(dv))
            if not (math.isfinite(dv) and math.isfinite(err)) or err > 1e-4 * size:
                continue                                 # Polstelle oder Knick ganz in der Nähe: keine Aussage
            if abs(dv - fv) > max(2e-5 * size, 4 * err):
                return "bad"
            good += 1
    return "ok" if good >= 3 else "unchecked"


def compute(f_text, x_name, angle="rad", shadow=()) -> dict:
    try:
        import sympy as sp
    except ImportError:
        return {"error_de": "Für Integrale ohne Grenzen fehlt das Paket SymPy (pip install sympy)",
                "error_en": "Integrals without limits need the SymPy package (pip install sympy)"}
    shadow = set(shadow or ())
    deg = angle == "deg"
    f_node = E.parse(f_text)
    x = sp.Symbol(x_name, real=True)
    f = _to_sympy(f_node, x, deg, shadow)
    notes = []
    if _hard_rational(f, x):                             # exakt wären das seitenlange Wurzelausdrücke
        F = _rational_numeric(f, x)
        notes.append(NUMERIC_NOTE)
    else:
        F = sp.integrate(f, x)
    if F.has(sp.Integral):
        raise AntiderivError("Keine geschlossene Stammfunktion gefunden. Mit Grenzen lässt sich das Integral numerisch berechnen",
                             "No closed-form antiderivative found. With limits the integral can be calculated numerically")
    F = _generic_case(F, x, notes)
    F = _numeric_rootsum(F, x, notes)
    F = _abs_logs(F, f, x)
    text = _text(F, deg)
    state = _check(f_node, E.parse(text), x_name, angle, shadow)
    if state == "bad":
        raise AntiderivError("Die gefundene Stammfunktion hat die Probe nicht bestanden und wird nicht angezeigt",
                             "The antiderivative found failed the check and is not shown")
    if state == "unchecked":
        notes.append(("numerisch nicht geprüft: zu wenige gültige Stellen", "not checked numerically: too few valid points"))
    return {"text": text, "notes": notes}


def _main():
    for line in sys.stdin:
        try:
            q = json.loads(line)
            out = compute(q["f"], q["x"], q.get("angle", "rad"), q.get("shadow"))
        except AntiderivError as e:
            out = {"error_de": e.de, "error_en": e.en}
        except Exception as e:  # noqa: BLE001 - jede Meldung geht an die Zeile, der Prozess läuft weiter
            out = {"error_de": f"Keine Stammfunktion gefunden ({type(e).__name__})",
                   "error_en": f"No antiderivative found ({type(e).__name__})"}
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    _main()
