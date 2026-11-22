"""Every German message the package raises has an English wording (ftir/messages.py); the editing steps have English labels."""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from ftir import messages as MSG  # noqa: E402
from ftir import process  # noqa: E402

RAISED = ("OpError", "ReadError", "ValueError", "LookupError", "PermissionError", "EnvError")
SKIP = ("Quelle:",)         # prefixes built from the shared source check


def raised_texts():
    for f in sorted((ROOT / "ftir").glob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and getattr(n.exc.func, "id", "") in RAISED and n.exc.args:
                a = n.exc.args[0]
                parts = []
                if isinstance(a, ast.JoinedStr):
                    parts = [v.value if isinstance(v, ast.Constant) else "7" for v in a.values]
                elif isinstance(a, ast.Constant) and isinstance(a.value, str):
                    parts = [a.value]
                elif isinstance(a, ast.BinOp) and isinstance(a.left, ast.Constant) and isinstance(a.left.value, str):
                    parts = [a.left.value, "7"]
                else:
                    continue                      # text built elsewhere (e.g. a message passed through)
                # adjacent string literals are one constant already; a continuation line is part of the same node
                yield f.name, n.lineno, "".join(parts)


class Messages(unittest.TestCase):
    def test_every_raised_message_has_an_english_wording(self):
        missing = [(f, ln, t) for f, ln, t in raised_texts() if MSG.en(t) == t and not t.startswith(SKIP)]
        self.assertEqual(missing, [])

    def test_examples(self):
        self.assertEqual(MSG.en("Schritt 3: im Bereich 700–3800 cm⁻¹ liegen kaum Messpunkte."),
                         "Step 3: there are hardly any data points between 700 and 3800 cm⁻¹.")
        self.assertEqual(MSG.en("Kein Spektrum gewählt."), "No spectrum selected.")
        self.assertEqual(MSG.en("Datei.csv: keine Intensitätsspalte gefunden"), "Datei.csv: no intensity column found")

    def test_editing_step_labels_have_english(self):
        ops = MSG.ops_en(process.OPS)
        for k, d in ops.items():
            for p in d["params"]:
                self.assertNotEqual(p["label_en"], p["label"] if any(ch in p["label"] for ch in "äöüß") else "", (k, p["key"]))
                for o in p.get("options") or []:
                    self.assertEqual(len(o), 3)
                    if o[1] != o[2]:
                        continue
                    # an option that stays equal must be language-neutral (numbers, "linear", names)
                    self.assertFalse(any(ch in o[1] for ch in "äöüß"), (k, o))


if __name__ == "__main__":
    unittest.main()
