"""Result disclosure (docs/RULES.md, rule 11): every value of a plot's bundle has its equation with the numbers put in, or says
what kind of number it is."""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import labbundle  # noqa: E402
from diagramme import bundle as B  # noqa: E402
from diagramme import doc as D  # noqa: E402
from diagramme import figure as F  # noqa: E402
from diagramme import tables as T  # noqa: E402
from diagramme.messages import Notes  # noqa: E402
from helpers import simple_doc  # noqa: E402


def build(fits, lang="de"):
    n = Notes()
    doc = D.normalise(simple_doc(fits=fits), n)
    tabs = T.resolve(doc, None, n)
    b = B.build(doc, tabs, {"lang": lang, "preview": {"item": "@values"}}, Notes(), None)
    return {v["key"]: v for it in b["items"] if it["kind"] == "values" for v in it["values"]}


class Disclosure(unittest.TestCase):
    def assert_no_gaps(self, vals):
        self.assertEqual(labbundle.disclosure_gaps(list(vals.values())), {"no_values": [], "no_equation": []})

    def test_every_model_has_no_gaps(self):
        for model, extra in (("linear", {}), ("poly", {"degree": 2}), ("exp", {}), ("power", {}), ("log", {}), ("michaelis", {})):
            with self.subTest(model):
                self.assert_no_gaps(build([{"id": "f1", "layer": "l1", "model": model, **extra}]))

    def test_weighted_and_fixed_have_no_gaps(self):
        self.assert_no_gaps(build([{"id": "f1", "layer": "l1", "model": "linear", "weight": "y"}]))
        v = build([{"id": "f1", "layer": "l1", "model": "linear", "fixed": {"a": 2.0}}], "en")
        self.assert_no_gaps(v)
        self.assertIn(r"\text{(fixed)}", v["fit-f1-a"]["eqn"])

    def test_equations_are_one_line(self):
        for lang in ("de", "en"):
            for x in build([{"id": "f1", "layer": "l1", "model": "poly", "degree": 2}], lang).values():
                for field in ("eq", "eqn"):
                    t = x.get(field)
                    if t:
                        self.assertNotIn("$", t, x["key"])
                        self.assertNotIn("\n", t, x["key"])
                        self.assertEqual(t.count("{"), t.count("}"), x["key"])

    def test_numbers_put_in(self):
        v = build([{"id": "f1", "layer": "l1", "model": "linear"}], "en")
        n = int(v["fit-f1-stat-n"]["num"])
        sse = v["fit-f1-stat-sse"]["num"]
        self.assertEqual(n, 40)
        self.assertIn(r"\frac{" + f"{sse:.5g}" + "}{40}", v["fit-f1-rmse"]["eqn"])
        self.assertTrue(v["fit-f1-rmse"]["eqn"].endswith(f"= {math.sqrt(sse / n):.5g}"), v["fit-f1-rmse"]["eqn"])
        self.assertEqual(v["fit-f1-stat-dof"]["eqn"], r"\nu = 40 - 2 = 38")
        self.assertTrue(v["fit-f1-b"]["eqn"].endswith(f"b = {v['fit-f1-b']['num']:.5g}"), v["fit-f1-b"]["eqn"])
        self.assertTrue(v["fit-f1-b-u"]["eqn"].endswith(f"= {v['fit-f1-b-u']['num']:.5g}"), v["fit-f1-b-u"]["eqn"])

    def test_decimal_comma_in_german(self):
        v = build([{"id": "f1", "layer": "l1", "model": "linear"}], "de")
        for k in ("fit-f1-b", "fit-f1-rmse", "fit-f1-r2"):
            self.assertIn("{,}", v[k]["eqn"], k)
            self.assertNotRegex(v[k]["eqn"], r"\d\.\d", k)

    def test_counts_say_so(self):
        v = build([{"id": "f1", "layer": "l1", "model": "linear"}])
        self.assertEqual(v["fit-f1-stat-n"]["kind"], "count")
        self.assertEqual(v["fit-f1-stat-k"]["kind"], "count")

    def test_private_sums_stay_out_of_the_page(self):
        n = Notes()
        doc = D.normalise(simple_doc(fits=[{"id": "f1", "layer": "l1", "model": "linear", "show_eq": True}]), n)
        out = F.render(doc, None, "de", "png", 60, n)
        self.assertFalse([k for k in out["fits"]["f1"]["stats"] if k.startswith("_")])

    def test_result_block_numbers_have_places(self):
        n = Notes()
        doc = D.normalise(simple_doc(fits=[{"id": "f1", "layer": "l1", "model": "linear", "show_eq": True}]), n)
        spots = F.render(doc, None, "de", "png", 60, n)["hitmap"]["panels"][0]["fits"][0]["result"]
        self.assertEqual({(s["name"], s["part"]) for s in spots}, {("a", "value"), ("a", "u"), ("b", "value"), ("b", "u"), ("r2", "value")})
        for s in spots:
            self.assertLess(s["box"][0], s["box"][2])
            self.assertLess(s["box"][1], s["box"][3])
            self.assertRegex(s["text"], r"\d")


if __name__ == "__main__":
    unittest.main()
