"""Every German message the package raises has an English wording (mikro/messages.py), and errors in answers carry `error_en`."""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from mikro import messages as MSG  # noqa: E402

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
    for f in sorted((ROOT / "mikro").glob("*.py")):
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

    def test_examples(self):
        self.assertEqual(MSG.en("Schritt 2 (Schwelle): Die Auswahl liegt ausserhalb des Bildes."),
                         "Step 2 (Schwelle): The selection lies outside the image.")
        self.assertEqual(MSG.en("Ausdruck nicht lesbar: 1 +"), "Expression not readable: 1 +")
        self.assertEqual(MSG.en("Quelle: Titel, DOI oder URL fehlt"), "Source: title, DOI or URL missing")

    def test_threshold_on_a_binary_image_says_so_in_both_languages(self):
        import numpy as np
        from mikro import ops
        from mikro.imageio import Calib, Stack
        img = np.zeros((20, 20), np.float32)
        img[5:15, 5:15] = 200.0
        st = Stack(name="t.tif", data=img[None], kind="gray", bitdepth=8, calib=Calib())
        once = ops.apply(st, [{"op": "threshold", "method": "default"}])
        self.assertEqual(once.notes, [])                       # a first threshold is a normal step
        twice = ops.apply(st, [{"op": "threshold", "method": "default"}, {"op": "threshold", "method": "default"}])
        self.assertEqual(len(twice.notes), 1)
        self.assertEqual(twice.notes[0]["step"], 2)
        self.assertIn("bereits binär", twice.notes[0]["de"])
        self.assertIn("already binary", twice.notes[0]["en"])
        self.assertTrue(np.array_equal(twice.stack.data, once.stack.data))      # the step changes nothing, the pipeline stays valid

    def test_errors_in_results_get_error_en(self):
        out = MSG.annotate({"a": {"error": "Kein Bild gewählt.", "rows": []}, "b": {"error": "n muss positiv sein"}})
        self.assertEqual(out["a"]["error_en"], "No image selected.")
        self.assertEqual(out["b"]["error_en"], "n must be positive")


if __name__ == "__main__":
    unittest.main()
