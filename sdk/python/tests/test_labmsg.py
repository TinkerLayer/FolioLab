"""Shared English wording of equation-editor and source-check messages (labmsg)."""
import ast
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import labcite  # noqa: E402
import labmsg  # noqa: E402
from labcalc import formulas as F  # noqa: E402

EXPR = HERE / "labcalc" / "expr.py"


def calc_messages():
    """Constant and f-string texts of every `raise CalcError(...)` in labcalc/expr.py (placeholders filled with a number)."""
    for n in ast.walk(ast.parse(EXPR.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and getattr(n.exc.func, "id", "") == "CalcError" and n.exc.args:
            a = n.exc.args[0]
            if isinstance(a, ast.JoinedStr):
                yield n.lineno, "".join(v.value if isinstance(v, ast.Constant) else "7" for v in a.values)
            elif isinstance(a, ast.Constant) and isinstance(a.value, str):
                yield n.lineno, a.value


class Shared(unittest.TestCase):
    def test_every_calc_error_has_an_english_wording(self):
        # a text that is only placeholders ("name: message from numpy") has nothing to translate
        missing = [(ln, t) for ln, t in calc_messages() if labmsg.shared_en(t) == t and t.replace("7", "").strip(" :") != ""]
        self.assertEqual(missing, [])

    def test_examples(self):
        self.assertEqual(labmsg.shared_en("Ausdruck nicht lesbar: 2 +* 3"), "Expression not readable: 2 +* 3")
        self.assertEqual(labmsg.shared_en("Unbekannter Name „abc“"), "Unknown name “abc”")
        self.assertEqual(labmsg.shared_en("Etwas ganz anderes"), "Etwas ganz anderes")

    def test_name_check_messages(self):
        for bad in ("1x", "if", "pi", "x" * 30):
            msg = F.check_name(bad)
            self.assertTrue(msg)
            self.assertNotEqual(labmsg.shared_en(msg), msg, msg)

    def test_source_messages_equal_the_labcite_english(self):
        recs = [{"type": "article"}, {"doi": "abc", "url": "x y", "accessed": "gestern", "type": "article"},
                {"title": "T", "type": "article"}]
        for rec in recs:
            de, en = labcite.errors(rec, "de"), labcite.errors(rec, "en")
            self.assertTrue(de)
            self.assertEqual(labmsg.shared_en("Quelle: " + "; ".join(de)), "Source: " + "; ".join(en))

    def test_annotate_reaches_nested_errors_without_changing_the_original(self):
        src = {"ok": [1.0, 2.0], "comp": {"error": "Leerer Ausdruck", "rows": []},
               "peaks": [{"lo": 1, "error": "Operator ohne Operand"}, {"lo": 2}], "error": "Unbekannt xyz"}
        out = labmsg.annotate(src, labmsg.shared_en)
        self.assertEqual(out["comp"]["error_en"], "Empty expression")
        self.assertEqual(out["peaks"][0]["error_en"], "Operator without operand")
        self.assertNotIn("error_en", out["peaks"][1])
        self.assertNotIn("error_en", out)               # no English wording known: nothing added
        self.assertNotIn("error_en", src["comp"])
        self.assertIs(out["ok"], src["ok"])
        plain = {"a": [{"b": 1}]}
        self.assertIs(labmsg.annotate(plain, labmsg.shared_en), plain)

    def test_rules_fallback(self):
        r = labmsg.Rules([(r"Hallo (.+)$", r"Hello \1")], fallback=labmsg.shared_en)
        self.assertEqual(r.en("Hallo Welt"), "Hello Welt")
        self.assertEqual(r.en("Leerer Ausdruck"), "Empty expression")


if __name__ == "__main__":
    unittest.main()
