"""English wording of German server messages that reach the page.

The Python code raises its errors in German. A module answers every error with the German text in `error` and the English text in
`error_en`; the page shows the one of its language. This file holds the parts the modules share:

- `Rules`: a list of (German pattern, English template or function of the match) pairs; `Rules.en(text)` translates one message and returns the text itself when
  no pattern fits. Patterns are matched from the start of the text, the first match wins, `\\1`... are the groups.
- `shared_en(text)`: the messages of the equation editor (`labcalc.expr.CalcError`, `labcalc.formulas.check_name`) and of the source
  check (`labcite.errors`, "Quelle: ..."), which every module with its own equations raises.

A module builds `Rules(own_rules, fallback=shared_en)`. The module's test checks that every message raised in the package has an
English wording (see `tests/test_messages.py` of the modules).
"""
from __future__ import annotations

import re


class Rules:
    def __init__(self, rules, fallback=None):
        self._rules = [(re.compile(p, re.S), t) for p, t in rules]
        self._fallback = fallback

    def en(self, text) -> str:
        s = str(text)
        for rx, tpl in self._rules:
            m = rx.match(s)
            if m:
                return tpl(m) if callable(tpl) else m.expand(tpl)
        return self._fallback(s) if self._fallback else s


# labcite.errors(rec, "de") -> labcite.errors(rec, "en"), one entry per message
_SOURCE = {
    "Titel, DOI oder URL fehlt": "title, DOI or URL missing",
    "DOI sieht nicht wie 10.xxxx/… aus": "DOI does not look like 10.xxxx/…",
    "URL muss mit http(s):// beginnen und darf keine Leerzeichen enthalten": "URL must start with http(s):// and contain no spaces",
    "Abrufdatum als JJJJ-MM-TT": "access date as YYYY-MM-DD",
    "Zeitschrift oder DOI fehlt": "journal or DOI missing",
}


def source_en(text: str) -> str:
    """'Quelle: a; b' (the prefix the modules put before the messages of labcite.errors) in English."""
    if not text.startswith("Quelle: "):
        return text
    return "Source: " + "; ".join(_SOURCE.get(p, p) for p in text[len("Quelle: "):].split("; "))


_CALC = [
    (r"Zeichen „(.+)“ an Stelle (\d+) nicht erlaubt$", r"Character “\1” at position \2 is not allowed"),
    (r"Operator ohne Operand$", "Operator without operand"),
    (r"Klammern passen nicht$", "Brackets do not match"),
    (r"Zwei Zahlen ohne Operator$", "Two numbers without an operator"),
    (r"„(.+)“ ist kein gültiger Name \(beginnt mit einem Buchstaben, dann Buchstaben, Ziffern, _\)$",
     r"“\1” is not a valid name (starts with a letter, then letters, digits, _)"),
    (r"Leerer Ausdruck$", "Empty expression"),
    (r"Ausdruck nicht lesbar: (.*)$", r"Expression not readable: \1"),
    (r"Gleichungssystem: jede Gleichung mit genau einem =, getrennt durch ;$",
     "System of equations: each equation with exactly one =, separated by ;"),
    (r"Nach dem = fehlt ein Ausdruck$", "An expression is missing after the ="),
    (r"Funktionsargumente müssen Namen sein$", "Function arguments must be names"),
    (r"Nur ein = je Gleichung – für ein Gleichungssystem die Gleichungen mit ; trennen$",
     "Only one = per equation; separate the equations of a system with ;"),
    (r"Auf beiden Seiten des = muss etwas stehen$", "There must be something on both sides of the ="),
    (r"Zahl erwartet$", "Number expected"),
    (r"Matrixprodukt: Grössen (.+) und (.+) passen nicht$", r"Matrix product: sizes \1 and \2 do not match"),
    (r"Matrixpotenz nur mit ganzzahligem Exponenten$", "Matrix power only with an integer exponent"),
    (r"Wert nicht erlaubt$", "Value not allowed"),
    (r"„(.+)“ ist eine Funktion und braucht Klammern: (.*)$", r"“\1” is a function and needs brackets: \2"),
    (r"Unbekannter Name „(.+)“$", r"Unknown name “\1”"),
    (r"Operator nicht erlaubt$", "Operator not allowed"),
    (r"Vergleich nicht erlaubt$", "Comparison not allowed"),
    (r"Zeilen einer Matrix müssen gleich lang sein$", "Rows of a matrix must have the same length"),
    (r"Index (.+) ausserhalb von (.+) \(Zählung ab 1\)$", r"Index \1 outside \2 (counting from 1)"),
    (r"Nur benannte Funktionen erlaubt$", "Only named functions are allowed"),
    (r"Benannte Argumente sind nicht erlaubt$", "Named arguments are not allowed"),
    (r"(.+) erwartet (.+) Argument\(e\)$", r"\1 expects \2 argument(s)"),
    (r"(.+): zu tiefe Verschachtelung \(Rekursion\?\)$", r"\1: nesting too deep (recursion?)"),
    (r"Unbekannte Funktion „(.+)“$", r"Unknown function “\1”"),
    (r"Ausdruck nicht erlaubt \((.+)\)$", r"Expression not allowed (\1)"),
    (r"(.+): nur für reelle Werte, hier sind sie komplex$", r"\1: only for real values, here they are complex"),
    (r"gamma\((.+)\) ist nicht definiert \(Polstelle\)$", r"gamma(\1) is not defined (pole)"),
    (r"Fakultät nur für n ≥ 0$", "Factorial only for n ≥ 0"),
    (r"Die Liste ist leer$", "The list is empty"),
    (r"rref braucht eine Matrix$", "rref needs a matrix"),
    (r"linreg: x und y gleich lang, mindestens 2 Werte$", "linreg: x and y of equal length, at least 2 values"),
    (r"seq: Schrittweite ungültig oder zu viele Werte$", "seq: invalid step or too many values"),
    (r"convert\(Wert, \"von\", \"nach\"\) – Einheiten in Anführungszeichen$", 'convert(value, "from", "to"): units in quotation marks'),
    (r"(.+) und (.+) passen nicht zusammen$", r"\1 and \2 do not fit together"),
    (r"braucht eine Matrix$", "needs a matrix"),
    (r"Index ausserhalb der Matrix \(Zählung ab 1\)$", "Index outside the matrix (counting from 1)"),
    (r"braucht eine quadratische Matrix$", "needs a square matrix"),
    (r"(.+): das zweite Argument ist die Variable, z\. B\. (.*)$", r"\1: the second argument is the variable, e.g. \2"),
    (r"Integral: der Integrand ist im Intervall nicht endlich \(oder nicht definiert\)$",
     "Integral: the integrand is not finite (or not defined) in the interval"),
    (r"Integral: der Integrand ist im Intervall nicht endlich$", "Integral: the integrand is not finite in the interval"),
    (r"Integral konvergiert numerisch nicht \(Schätzwert (.+), geschätzter Fehler (.+)\): der Integrand oszilliert oder ist singulär\. "
     r"Bei unendlichen Grenzen eine endliche Grenze wählen, bei Singularitäten das Intervall teilen\.$",
     r"The integral does not converge numerically (estimate \1, estimated error \2): the integrand oscillates or is singular. "
     r"With infinite limits choose a finite limit, with singularities split the interval."),
    (r"„(.+)“ ist nicht definiert$", r"“\1” is not defined"),
    (r"integral\(Ausdruck, x\) oder integral\(Ausdruck, x, a, b\): beide Grenzen oder keine$",
     "integral(expression, x) or integral(expression, x, a, b): both limits or none"),
    (r"deriv: nur 1\. oder 2\. Ableitung$", "deriv: only the 1st or 2nd derivative"),
    (r"deriv\(Ausdruck, x, Stelle\[, Ordnung\]\)$", "deriv(expression, x, point[, order])"),
    (r"nsolve: f hat an beiden Grenzen dasselbe Vorzeichen$", "nsolve: f has the same sign at both limits"),
    (r"nsolve: keine Nullstelle gefunden – anderen Startwert versuchen$", "nsolve: no root found; try another starting value"),
    (r"nsolve\(Gleichung, x, Startwert\[, zweiter Wert\]\)$", "nsolve(equation, x, starting value[, second value])"),
    (r"(\w+)\(Liste\) oder (\w+)\(Ausdruck, k, von, bis\)$", r"\1(list) or \2(expression, k, from, to)"),
    (r"(.+): die Grenzen müssen endliche Zahlen sein; für eine unendliche Reihe eine grosse obere Grenze wählen, z\. B\. 100000$",
     r"\1: the limits must be finite numbers; for an infinite series choose a large upper limit, e.g. 100000"),
    (r"(.+): höchstens eine Million Glieder$", r"\1: at most one million terms"),
    (r"dnum_\(Ausdruck, x, n\)$", "dnum_(expression, x, n)"),
    (r"if\(Bedingung, dann, sonst\)$", "if(condition, then, else)"),
    (r"diff\(Ausdruck, x\) oder diff\(Ausdruck, x, n\) – bzw\. diff\(Liste\)$", "diff(expression, x) or diff(expression, x, n), or diff(list)"),
    (r"Mehr als zweidimensionale Felder werden nicht unterstützt$", "Arrays of more than two dimensions are not supported"),
    (r"Matrix ist singulär \(nicht invertierbar\)$", "Matrix is singular (not invertible)"),
    (r"(.+): Matrix ist singulär \(nicht invertierbar\)$", r"\1: matrix is singular (not invertible)"),
]

_NAME = [
    (r"Name: Buchstabe am Anfang, dann Buchstaben, Ziffern oder _ \(höchstens 24 Zeichen\)$",
     "Name: a letter at the start, then letters, digits or _ (at most 24 characters)"),
    (r"„(.+)“ ist ein reservierter Name$", r"“\1” is a reserved name"),
    (r"„(.+)“ ist eine Konstante$", r"“\1” is a constant"),
    (r"„(.+)“ ist bereits ein Messwert dieses Moduls$", r"“\1” is already a measured value of this module"),
]

# Messages of `labcalc.units.UnitError` (a unit that cannot be read), raised by every entry and formula that names a unit.
_UNIT = [
    (r"Unbekannte Einheit „(.+)“$", r"Unknown unit “\1”"),
    (r"Einheit „(.+)“ nicht lesbar$", r"Unit “\1” not readable"),
    (r"Einheit „(.+)“ unvollständig$", r"Unit “\1” incomplete"),
    (r"Klammer in „(.+)“ nicht geschlossen$", r"Bracket in “\1” not closed"),
    (r"Exponent in „(.+)“ fehlt$", r"Exponent in “\1” missing"),
    (r"Grössenart (.+) unbekannt$", r"Kind of quantity \1 unknown"),
    (r"„pt“ ist mehrdeutig \(Pint oder Punkt, nicht Piko-Tonne\); gal oder L verwenden$",
     "“pt” is ambiguous (pint or typographic point, not pico-tonne); use gal or L"),
]
_UNIT_RULES = Rules(_UNIT)


def unit_en(text) -> str:
    """English wording of a `labcalc.units.UnitError` message; the text itself when it is none of them."""
    return _UNIT_RULES.en(text)


_SHARED = Rules(_CALC + _NAME + _UNIT)


def annotate(obj, en, _depth: int = 0):
    """Copy of an answer with `error_en` next to every `error` text that has an English wording different from the German one.

    Errors travel not only as the answer of a failed request but also inside results (a failed sub-analysis); this reaches both.
    The object itself is not changed (it may be a state kept by the module); unchanged parts are shared with the copy.
    Lists of numbers are not entered.
    """
    if _depth > 8:
        return obj
    if isinstance(obj, dict):
        out = None
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                nv = annotate(v, en, _depth + 1)
                if nv is not v:
                    out = out if out is not None else dict(obj)
                    out[k] = nv
        e = obj.get("error")
        if isinstance(e, str) and e and "error_en" not in obj:
            t = en(e)
            if t != e:
                out = out if out is not None else dict(obj)
                out["error_en"] = t
        return obj if out is None else out
    if isinstance(obj, list) and obj and isinstance(obj[0], (dict, list)):
        new = [annotate(v, en, _depth + 1) if isinstance(v, (dict, list)) else v for v in obj]
        return obj if all(a is b for a, b in zip(new, obj)) else new
    return obj


# Messages of labcalc.equilibrium and labcalc.thermo (German in the calculation code, English here, one place). They appear
# inside longer texts (notes, "Name: message"), so `calc_en` substitutes each pattern wherever it occurs. Only the wording
# changes; no number is touched.
_EST_METHOD = {"Benson-Gruppenadditivität, Domalski & Hearing 1993": "Benson group additivity, Domalski & Hearing 1993",
               "Joback & Reid 1987": "Joback & Reid 1987"}


def _estimated(m) -> str:
    meth = " or ".join(_EST_METHOD.get(x, x) for x in m.group(1).split(" bzw. "))
    return (f"Result partly based on estimated values ({meth}, gas phase) for {m.group(2)}; "
            "estimated values are much less certain than tabulated values.")


_CALC_EN = [
    # labcalc.equilibrium
    (r"Hinreaktion \(Q < K\)", "forward reaction (Q < K)"),
    (r"Rückreaktion \(Q > K\)", "reverse reaction (Q > K)"),
    (r"^Gleichgewicht$", "equilibrium"),
    (r"Hinreaktion vollständig bis zum begrenzenden Stoff", "forward reaction to completion, up to the limiting substance"),
    (r"Rückreaktion vollständig \(K sehr klein gegenüber Q am Rand\)", "reverse reaction to completion (K very small compared with Q at the boundary)"),
    (r"^Bisektion in ξ$", "bisection in ξ"),
    (r"Gelöste Stoffe: Volumen der Lösung angeben", "Dissolved species: give the volume of the solution"),
    (r"Gesamtdruck > 0 angeben", "Give a total pressure > 0"),
    (r"Kein zulässiger Umsatz: Anfangsstoffmengen prüfen \(jede Seite braucht einen Stoff\)",
     "No feasible extent of reaction: check the initial amounts (each side needs a species)"),
    (r"Gleichgewicht nicht gefunden nach (\d+) Iterationen \(Intervall (.+)\)", r"Equilibrium not found after \1 iterations (interval \2)"),
    (r"Ideales Verhalten angenommen \(keine Fugazitäts- oder Aktivitätskoeffizienten\); bei hohem Druck oder konzentrierten Lösungen "
     r"weicht die reale Lage ab\.",
     "Ideal behaviour is assumed (no fugacity or activity coefficients); at high pressure or in concentrated solutions the real "
     "composition differs."),
    # labcalc.thermo
    (r"Phase nicht angegeben: \((\w+)\) angenommen, die bei 298,15 K und 1 bar stabile Phase \(kleinstes ΔfG° unter (.+)\)",
     r"phase not given: (\1) assumed, the phase stable at 298.15 K and 1 bar (smallest ΔfG° among \2)"),
    (r"Ion ohne Phasenangabe: (\S+) angenommen", r"ion without phase: \1 assumed"),
    (r"(.+?): weitere Isomere mit Daten \((.+?)\); verwendet: (.+?)\. Mit Name oder eindeutiger Schreibweise \(z\. B\. (.+?)\) wählbar\.",
     r"\1: further isomers with data (\2); used: \3. Selectable by name or unambiguous notation (e.g. \4)."),
    (r"Elektronen: Halbreaktionen werden über Standardpotenziale behandelt \(folgt mit Redox\)",
     "Electrons: half-reactions are handled through standard potentials (follows with redox)"),
    (r"(.+): keine thermochemischen Bildungsdaten \(Kernreaktion\)", r"\1: no thermochemical formation data (nuclear reaction)"),
    (r"keine Bildungsdaten für (.+) in den mitgelieferten Tabellen", r"no formation data for \1 in the bundled tables"),
    (r"keine Daten für (.+) in der Phase \((.+?)\); vorhanden: (.+)", r"no data for \1 in phase (\2); available: \3"),
    (r"keine passenden Bildungsdaten für (.+)", r"no suitable formation data for \1"),
    (r"Für (.+) fehlen Bildungsdaten", r"Formation data are missing for \1"),
    (r"Ergebnis beruht teilweise auf Schätzwerten \((.+?), Gasphase\) für (.+); Schätzwerte sind deutlich unsicherer als Tabellenwerte\.",
     _estimated),
    (r'in Anführungszeichen angeben, z\. B\. dfH\("H2O\(l\)"\)', 'give in quotation marks, e.g. dfH("H2O(l)")'),
    (r'Gleichung in Anführungszeichen, z\. B\. dHr\("(.+)"\)', r'Equation in quotation marks, e.g. dHr("\1")'),
    (r"Gleichung lässt sich nicht ausgleichen", "Equation cannot be balanced"),
    (r"(.+) nicht berechenbar: Bildungsdaten unvollständig", r"\1 not calculable: formation data incomplete"),
    (r"^kein Wert (\w+) für (.+)", r"no value \1 for \2"),
    # labcalc.chem.balance
    (r"(^|[;:] )(?:Ladung|charge) kommt nur links vor", r"\1charge occurs only on the left"),
    (r"(^|[;:] )(?:Ladung|charge) kommt nur rechts vor", r"\1charge occurs only on the right"),
    (r"(\w+) kommt nur links vor", r"\1 occurs only on the left"),
    (r"(\w+) kommt nur rechts vor", r"\1 occurs only on the right"),
    (r"müssten? auf der anderen Seite stehen", "should be on the other side"),
    (r"nimmt nicht teil \(Koeffizient 0\)", "takes no part (coefficient 0)"),
    (r"Kein Satz positiver Koeffizienten erfüllt alle Bilanzen gleichzeitig; prüfen Sie Formeln, Ladungen und ob ein Stoff fehlt \(z\. B\. H₂O, H⁺, OH⁻ oder e⁻\)",
     "No set of positive coefficients satisfies all balances at once; check the formulas, the charges and whether a substance is missing (e.g. H₂O, H⁺, OH⁻ or e⁻)"),
]
_CALC_RX = [(re.compile(p), t) for p, t in _CALC_EN]


def calc_en(text) -> str:
    """English wording of the German messages of `labcalc.equilibrium` and `labcalc.thermo` (and the notes they return),
    wherever they occur in `text`; other text is returned as it is."""
    s = str(text)
    for rx, t in _CALC_RX:
        s = rx.sub(t, s)
    return s


def shared_en(text) -> str:
    """English text of an equation-editor or source-check message or of a message of the equilibrium and thermochemistry
    code; the text itself when it is none of these."""
    s = str(text)
    if s.startswith("Quelle: "):
        return source_en(s)
    t = _SHARED.en(s)
    return t if t != s else calc_en(s)
