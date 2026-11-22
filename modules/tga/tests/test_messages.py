"""Every German message the package raises has an English wording (tga/messages.py), and errors in answers carry `error_en`."""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from tga import dataset  # noqa: E402
from tga import messages as MSG  # noqa: E402

SKIP_CLASSES = ("KeyError",)           # internal, never shown


def flat(a):
    """Text of a constant, an f-string (placeholders become 7) or a sum of these; None for anything else."""
    if isinstance(a, ast.Constant) and isinstance(a.value, str):
        return a.value
    if isinstance(a, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "7" for v in a.values)
    if isinstance(a, ast.BinOp) and isinstance(a.op, ast.Add):
        l, r = flat(a.left), flat(a.right)
        return None if l is None or r is None else l + r
    return None


def raised_texts():
    for f in sorted((ROOT / "tga").glob("*.py")):
        if f.name == "messages.py":
            continue
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not (isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and n.exc.args):
                continue
            name = getattr(n.exc.func, "id", getattr(n.exc.func, "attr", ""))
            a = n.exc.args[-1] if name == "HttpError" else n.exc.args[0]
            if name in SKIP_CLASSES:
                continue
            t = flat(a)
            if t is None:
                continue                                   # text built elsewhere (a message passed through)
            yield f.name, n.lineno, t


class Messages(unittest.TestCase):
    def test_every_raised_message_has_an_english_wording(self):
        missing = [(f, ln, t) for f, ln, t in raised_texts() if MSG.en(t) == t]
        self.assertEqual(missing, [])

    def test_dataset_refusals(self):
        col = {"name": "Temp", "unit": "mm"}
        for role in ("t", "T", "m", "flow"):
            e = str(dataset._refuse(col, role))
            en = MSG.en(e)
            self.assertNotEqual(en, e, e)
            self.assertNotIn("Spalte", en)
            self.assertNotIn("erwartet", en)
        e = str(dataset._refuse({"name": "x", "unit": ""}, "m"))
        self.assertEqual(MSG.en(e), "Column “x” has no unit; mass needs a mass (mg, g) or a fraction in % (set the unit in data preparation)")
        e = str(dataset._refuse({"name": "dT", "unit": "K"}, "T", "die Spalte ist als Temperaturdifferenz angelegt"))
        self.assertIn("(the column is defined as a temperature difference)", MSG.en(e))

    def test_examples(self):
        self.assertEqual(MSG.en("Schritt 2: 500 °C wird nicht erreicht"), "Step 2: 500 °C is not reached")
        self.assertEqual(MSG.en("Ausdruck nicht lesbar: 1 +"), "Expression not readable: 1 +")
        self.assertEqual(MSG.en("Quelle: Titel, DOI oder URL fehlt"), "Source: title, DOI or URL missing")

    def test_methods_sentence_for_the_composition_preset(self):
        from test_sweep_fixes import d7582_run, methods_text
        from tga import bundle as B
        from tga import readers as RD
        run, _ = d7582_run()
        raw = RD.to_csv(run).encode("utf-8")
        for lang, want, bad in (("de", "Die Zusammensetzung wurde als Kurzanalyse nach ASTM D7582 bestimmt", "folgt Kurzanalyse"),
                                ("en", "The composition was determined as a proximate analysis according to ASTM D7582", "follows Proximate")):
            b = B.build([(raw, "d.csv", None, {"composition": {"preset": "d7582"}})], {"items": [{"name": "d.csv"}]}, lang=lang)
            text = methods_text(b)
            self.assertIn(want, text)
            self.assertNotIn(bad, text)

    def test_errors_in_results_get_error_en(self):
        out = MSG.annotate({"comp": {"error": "Kein Lauf gewählt.", "rows": []}, "kissinger": {"error": "Kissinger braucht mindestens drei Heizraten."}})
        self.assertEqual(out["comp"]["error_en"], "No run selected.")
        self.assertEqual(out["kissinger"]["error_en"], "Kissinger needs at least three heating rates.")


if __name__ == "__main__":
    unittest.main()
