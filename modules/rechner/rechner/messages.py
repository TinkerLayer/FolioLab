"""English wording of the German error messages of the calculation core that reach the Rechner page.

The core raises its errors in German. When the page runs in English (`ui_lang` "en" in the request) the server answers with the English
text (`en`). A message without a rule stays German, which is better than a wrong translation. The messages of the equation
editor and of the source check come from `labmsg.shared_en`.
"""
from __future__ import annotations

import labmsg

_UNIT = r"(.+?)"

_RULES = [
    # units and dimensions
    (r"Einheiten passen nicht: Summe aus (.+) und (.+)$", r"Units do not match: sum of \1 and \2"),
    (r"Einheiten passen nicht: hypot aus (.+) und (.+)$", r"Units do not match: hypot of \1 and \2"),
    (r"Einheiten passen nicht: (\w+)\(\) braucht ein dimensionsloses Argument, nicht ([^.]+)\. Durch die Bezugseinheit teilen, "
     r"z\. B\. (.+), dann ist das Argument eine Zahl$",
     lambda m: (f"Units do not match: {m.group(1)}() needs a dimensionless argument, not {m.group(2)}. Divide by the reference unit, "
                f"e.g. {m.group(3).replace(' oder ', ' or ')}, so that the argument is a number")),
    (r"Einheiten passen nicht: (\w+)\(\) braucht ein dimensionsloses Argument, nicht (.+)$",
     r"Units do not match: \1() needs a dimensionless argument, not \2"),
    (r"Einheiten passen nicht: (.+)$", r"Units do not match: \1"),
    (r"Exponent einer Grösse mit Einheit muss eine Zahl sein$", "The exponent of a quantity with a unit must be a number"),
    (r"Unbekannte Einheit „(.+)“$", r"Unknown unit “\1”"),
    (r"Einheit „(.+)“ nicht lesbar$", r"Unit “\1” not readable"),
    (r"Einheit „(.+)“ unvollständig$", r"Unit “\1” incomplete"),
    (r"Klammer in „(.+)“ nicht geschlossen$", r"Bracket in “\1” not closed"),
    (r"Exponent in „(.+)“ fehlt$", r"Exponent in “\1” missing"),
    (r"Grössenart (.+) unbekannt$", r"Kind of quantity \1 unknown"),
    (r"Ergebnis hat die Einheit (.+), nicht (.+)$", r"The result has the unit \1, not \2"),
    (r"Die Lösung hat die Einheit (.+), nicht (.+)$", r"The solution has the unit \1, not \2"),
    # symbolic functions
    (r"Symbolische Funktionen rechnen im Bogenmass: Winkelmodus auf rad stellen$",
     "Symbolic functions work in radians: set the angle mode to rad"),
    (r"Nur Zahlen und Namen sind in symbolischen Funktionen erlaubt$", "Only numbers and names are allowed in symbolic functions"),
    (r"„(.+)“ wird in symbolischen Funktionen nicht unterstützt$", r"“\1” is not supported in symbolic functions"),
    (r"Ausdruck für die symbolische Rechnung nicht unterstützt$", "Expression not supported for symbolic calculation"),
    (r"limit\(f, x, a\) oder limit\(f, x, a, \"\+\"\) / limit\(f, x, a, \"-\"\)$", r'limit(f, x, a) or limit(f, x, a, "+") / limit(f, x, a, "-")'),
    (r"limit: die Richtung ist \"\+\" oder \"-\"$", 'limit: the direction is "+" or "-"'),
    (r"taylor: die Ordnung n ist eine ganze Zahl von 0 bis 30$", "taylor: the order n is an integer from 0 to 30"),
    (r"taylor\(f, x, x0, n\)$", "taylor(f, x, x0, n)"),
    (r"(\w+): Argumente fehlen$", r"\1: arguments missing"),
    (r"(\w+): das zweite Argument ist die Variable, z\. B\. (.+)$", r"\1: the second argument is the variable, e.g. \2"),
    (r"(\w+): Zeitlimit von (.+) s überschritten; Ausdruck vereinfachen$", r"\1: time limit of \2 s exceeded; simplify the expression"),
    (r"(\w+): keine Antwort$", r"\1: no answer"),
    (r"(.+) hat eine Einheit; symbolische Funktionen rechnen ohne Einheiten \(Zahl ohne Einheit verwenden\)$",
     r"\1 has a unit; symbolic functions work without units (use a number without a unit)"),
    (r"Symbolische Funktionen brauchen SymPy \(pip install sympy\)\.$", "Symbolic functions need SymPy (pip install sympy)."),
    (r"solve\(Gleichung, x\): .*$", "solve(equation, x): equation(s) first, then the unknown(s)"),
    # lines of the calculator
    (r"Leere Eingabe$", "Empty input"),
    (r"(\w+)\(…\) muss allein in der Zeile stehen \(auch als Zuweisung, p = \w+\(…\)\); in einem Ausdruck geht es nicht$",
     r"\1(…) must stand alone in the line (or as an assignment, p = \1(…)); not inside an expression"),
    (r"Unbekannte Funktion „(.+)“\. Eine Funktion definieren: (.+); als Produkt (.+) schreiben$",
     r"Unknown function “\1”. Define one with \2; write \3 for a product"),
    (r"„(.+)“ ist eine eingebaute Funktion$", r"“\1” is a built-in function"),
    (r"„(.+)“ ist reserviert$", r"“\1” is reserved"),
    (r"„(.+)“ ist schon vergeben$", r"“\1” is already taken"),
    (r"„(.+)“ ist mehrfach definiert$", r"“\1” is defined more than once"),
    (r"Unbekannter Name „(.+)“ in der Bedingung$", r"Unknown name “\1” in the condition"),
    (r"Nach dem Komma steht eine Bedingung \(x > 0\) oder die gesuchte Grösse \(x\)$",
     "After the comma comes a condition (x > 0) or the wanted quantity (x)"),
    (r"(\d+) Unbekannte \((.+)\) in einer Gleichung – für ein Gleichungssystem die Gleichungen mit ; trennen, z\. B\. (.+)$",
     r"\1 unknowns (\2) in one equation; for a system of equations separate the equations with ;, e.g. \3"),
    (r"Grössen passen nicht: (.+) und (.+)$", r"Sizes do not fit: \1 and \2"),
    (r"Keine Lösung: das System ist widersprüchlich \(Rang der Matrix (\d+), mit rechter Seite (\d+)\)$",
     r"No solution: the system is inconsistent (rank of the matrix \1, with right-hand side \2)"),
    (r"Keine eindeutige Lösung: die Matrix ist singulär \(Rang (\d+) bei (\d+) Spalten\), es gibt unendlich viele Lösungen$",
     r"No unique solution: the matrix is singular (rank \1 with \2 columns), there are infinitely many solutions"),
    (r"Integral konvergiert numerisch nicht \(Schätzwert (.+), geschätzter Fehler (.+)\): der Integrand oszilliert oder ist singulär\. "
     r"Bei unendlichen Grenzen eine endliche Grenze wählen, bei Singularitäten das Intervall teilen\.$",
     r"Integral does not converge numerically (estimate \1, estimated error \2): the integrand oscillates or is singular. "
     r"With infinite limits choose a finite limit, with singularities split the interval."),
    (r"(\w+)\(Liste\) oder (.+)$", r"\1(list) or \2"),
    (r"(\w+): die Grenzen müssen endliche Zahlen sein; für eine unendliche Reihe eine grosse obere Grenze wählen, z\. B\. (.+)$",
     r"\1: the limits must be finite numbers; for an infinite series choose a large upper limit, e.g. \2"),
    # sheet cards, fits, graph
    (r"Name fehlt$", "Name missing"),
    (r"Wert ist nicht endlich$", "Value is not finite"),
    (r"Eine reelle Zahl erwartet$", "A real number expected"),
    (r"Die Formelkarte hat noch kein Ergebnis$", "The formula card has no result yet"),
    (r"x-Variable muss eine der gegebenen Grössen sein$", "The x variable must be one of the given quantities"),
    (r"(.+) hat die Grössenart (.+), gebraucht wird (.+)$", r"\1 has the kind of quantity \2, but \3 is needed"),
    (r"(.+) \((.+)\) ist schon durch „(.+)“ belegt(.*)$", r"\1 (\2) is already taken by “\3”\4"),
    (r"Zu wenige Wertepaare für (\d+) Parameter$", r"Too few value pairs for \1 parameter(s)"),
    (r"Anpassung konvergiert nicht – Startwerte über Schieberegler oder anderes Modell versuchen$",
     "The fit does not converge; try other start values with the sliders, or another model"),
    (r"Datensätze sind hier nicht lesbar \(keine Projektumgebung\)$", "Datasets cannot be read here (no project environment)"),
    (r"Text ist hier kein Wert$", "Text is not a value here"),
    (r"Gleichung ohne x und y – für einen Wert a = … schreiben$", "Equation without x and y; write a = … for a value"),
    (r"Mindestens zwei Wertepaare nötig$", "At least two value pairs needed"),
    (r"Für Grad (\d+) mindestens (\d+) Wertepaare$", r"For degree \1 at least \2 value pairs"),
    (r"Potenzanpassung braucht x > 0 und y > 0$", "A power fit needs x > 0 and y > 0"),
    (r"Modell nicht elementweise$", "Model is not element-wise"),
    (r"Die Matrix enthält ungültige Zellen$", "The matrix contains invalid cells"),
    (r"Die Matrix enthält noch Variablen$", "The matrix still contains variables"),
    (r"Die Matrix enthält keine endlichen Zahlen$", "The matrix contains no finite numbers"),
    (r"Blatt nicht gefunden$", "Sheet not found"),
]

_RULES_OBJ = labmsg.Rules(_RULES, fallback=labmsg.shared_en)


def en(text) -> str:
    """The English wording of one error message (the text itself when no rule fits)."""
    s = str(text)
    if s.startswith("Quelle: "):
        return labmsg.source_en(s)
    return _RULES_OBJ.en(s)


def line_error(text, lang) -> str:
    """The error text of a line in the page language (`lang` "en" translates, anything else keeps the German text)."""
    return en(text) if str(lang or "").lower().startswith("en") else str(text)
