"""Unit literals inside expressions: ``3 m + 20 cm``, ``2 kW*3 h``, ``5 m/s + 2 km/h``, ``30 deg``, ``100 °C``, ``3 [m]``.

A number followed by a known unit is one quantity. ``literalize`` replaces each such pair by a placeholder name and
returns, for every placeholder, its value in SI base units, its dimension and how to draw it. The caller puts the
values into ``ctx.names`` and the dimensions into ``ctx.dims``; the existing dimension check then does the rest
(3 m + 2 s is an error, 3 m + 20 cm is 3.2 m).

Rules, all deliberate:
- A unit word is read as a unit only when no variable or function of that name is in scope, so ``3 m`` stays 3*m on a
  sheet that defines ``m = 2 kg`` (write ``3 [m]`` to force the unit).
- Physical constants do not block a unit: ``3 h`` is three hours, not three times Planck's constant.
- A single letter needs a space after the number (``2 m`` is a quantity, ``2m`` stays 2*m), and a, d, t, u are never
  read as units without brackets (year, day, tonne, atomic mass unit are far more often variables).
- ``number unit`` binds tighter than ``/``: ``5 m/2 s`` is (5 m)/(2 s). A unit needs no space around ``*``, ``/``, ``^``.
- Temperatures in °C and °F are absolute temperatures (kelvin value with the offset); 10 °C - 5 °C is 5 K.
- ``deg``, ``°`` and ``rad`` give the number in the current angle mode, so ``sin(30 deg)`` is 0.5 in both modes.
- Everything after ``->`` is the target unit and is not touched; text in quotes is not touched.
"""
from __future__ import annotations

import math
import re

from . import units as U

PREFIX = "qlit__"
_NUM = re.compile(r"(?<![\w.^])(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_ATOM = re.compile(r"°[A-Za-z]*|[A-Za-zµμΩÅ]+\d?")
_EXP = re.compile(r"\^[-+]?\d+(?:\.\d+)?")
_BRACKET = re.compile(r"\[([^\[\]=,;]+)\]")
_NEVER_ALONE = {"a", "d", "t", "u"}
_ANGLE = {"deg": "deg", "°": "deg", "rad": "rad"}


def _ok_unit(text: str):
    try:
        return U.parse_unit(text)
    except (U.UnitError, ValueError, KeyError, TypeError):
        return None


def _scan_unit(s: str, i: int, scope, first_needs_space: bool):
    """End index of the unit expression that starts at s[i], or None. Each atom must be a unit and not in scope."""
    def atom(k, first):
        m = _ATOM.match(s, k)
        if not m:
            return None
        word = m.group(0)
        letters = re.sub(r"\d", "", word)
        if letters in scope or word in scope or (k + len(word) < len(s) and s[k + len(word)] == "("):
            return None
        if len(letters) == 1 and letters in _NEVER_ALONE:
            return None
        if word in U._AMBIGUOUS:
            raise U.UnitError(U._AMBIGUOUS[word])                 # 3 pt: say why, do not guess pico-tonne
        if first and len(letters) == 1 and letters.isalpha() and first_needs_space:
            return None
        if _ok_unit(word) is None:
            return None
        end = m.end()
        e = _EXP.match(s, end)
        return e.end() if e else end

    end = atom(i, True)
    if end is None:
        return None
    while end < len(s) and s[end] in "*·/":
        k = end + 1
        if k < len(s) and s[k] == "(":
            depth, j = 0, k
            while j < len(s):
                depth += s[j] == "("
                depth -= s[j] == ")"
                if depth == 0:
                    break
                j += 1
            inner = s[k + 1:j] if j < len(s) else None
            if not inner or _ok_unit(inner) is None or any(w in scope for w in re.findall(r"[A-Za-z]+", inner)):
                break
            end = j + 1
            continue
        nxt = atom(k, False)
        if nxt is None:
            break
        end = nxt
    return end


def _angle_value(v: float, unit: str, angle: str) -> float:
    kind = _ANGLE[unit]
    if kind == angle:
        return v
    return v * math.pi / 180 if kind == "deg" else v * 180 / math.pi


def _quote_spans(s: str):
    return [(m.start(), m.end()) for m in re.finditer(r'"[^"]*"', s)]


def literalize(src: str, scope=(), angle: str = "rad", lang: str = "de"):
    """(new_src, literals). literals: {placeholder: {si, dims, tex, html, value, unit}}."""
    from . import render as R
    s = str(src)
    scope = set(scope)
    cut = len(s)
    for arrow in ("->", "→"):
        k = s.find(arrow)
        if k >= 0:
            cut = min(cut, k)
    head, tail = s[:cut], s[cut:]
    quotes = _quote_spans(head)
    out, lits, pos = [], {}, 0
    while pos < len(head):
        m = _NUM.search(head, pos)
        if not m:
            break
        if any(a <= m.start() < b for a, b in quotes):
            out.append(head[pos:m.end()])
            pos = m.end()
            continue
        j = m.end()
        gap = 0
        while j < len(head) and head[j] in " \t":
            j += 1
            gap += 1
        unit = end = None
        b = _BRACKET.match(head, j)
        if b and _ok_unit(b.group(1).strip()) is not None:
            unit, end = b.group(1).strip(), b.end()
        else:
            e = _scan_unit(head, j, scope, gap == 0)
            if e is not None:
                unit, end = head[j:e], e
        if unit is None:
            out.append(head[pos:m.end()])
            pos = m.end()
            continue
        value = float(m.group(0))
        f, d, off = U.parse_unit(unit)
        if unit in _ANGLE:
            si = _angle_value(value, unit, angle)
            dims = U.D0
        else:
            si = value * f + off
            dims = d
        name = f"{PREFIX}{len(lits) + 1}"
        tex = R.num_tex(value, lang, 8) + r"\," + R.unit_tex(unit)
        html = R.num_html(value, lang, 8) + " " + R.unit_html(unit)
        lits[name] = {"si": si, "dims": tuple(dims), "tex": tex, "html": html, "value": value, "unit": unit}
        out.append(head[pos:m.start()] + name)
        pos = end
    out.append(head[pos:])
    return "".join(out) + tail, lits
