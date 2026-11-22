"""Library gaps: the uncertainty of an own constant counts, a sync failure stays visible and is told in two languages."""
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import labentry as LE                          # noqa: E402
import lablib as LB                            # noqa: E402
import labunc                                  # noqa: E402
from labcalc import materials as MT            # noqa: E402
from labcalc import substances as SB           # noqa: E402
from labcalc import uncertainty as UN          # noqa: E402
from labcalc import units as U                 # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(U.set_custom)
        self.addCleanup(MT.set_user_materials, [])
        self.addCleanup(SB.set_user_store, None)
        self.addCleanup(setattr, LB, "_synced", (None, object()))
        self.lib = LB.Library.at(self.tmp.name)

    def constant(self, sym, value, unit, u=None):
        vals = {"value": [{"v": value}]}
        if u is not None:
            vals["u"] = [{"v": u}]
        self.lib.put("constant", LE.clean("constant", {"name": "Konstante " + sym, "sym": sym, "unit": unit, "values": vals,
                                                        "source": {"type": "misc", "title": "Datenblatt Testkonstante"}}))
        LB.sync_calc(self.lib)


A_IN = {"name": "a", "value": 5, "parts": [{"kind": "u", "u": 0.1}]}


class OwnConstantUncertainty(Base):
    def test_u_of_the_constant_is_an_input_uncertainty(self):
        self.constant("kx", 2, "mm", 0.01)                      # 2 mm +- 0.01 mm, the expression sees 0.002 m
        r = UN.evaluate({"expr": "kx*a"}, [A_IN], "gum")
        self.assertAlmostEqual(r["value"], 0.002 * 5, places=12)
        ref = math.sqrt((5 * 1e-5) ** 2 + (0.002 * 0.1) ** 2)       # u_c^2 = (a u_k)^2 + (k u_a)^2, GUM 5.1.2
        self.assertAlmostEqual(r["u"] / ref, 1.0, places=6)
        rows = {b["name"]: b for b in r["budget"]}
        self.assertAlmostEqual(rows["kx"]["u"], 1e-5, places=12)      # the budget row of the constant, in SI
        self.assertFalse(rows["kx"]["exact"])

    def test_without_u_nothing_changes_by_one_digit(self):
        self.constant("kx", 2, "mm")
        for method in ("gum", "gauss", "worst", "mc"):          # the same model with the constant written as a number
            self.assertEqual(UN.evaluate({"expr": "kx*a"}, [A_IN], method), UN.evaluate({"expr": "0.002*a"}, [A_IN], method))
        got = UN.evaluate({"expr": "kx*a"}, [A_IN], "gum")
        self.assertAlmostEqual(got["u"], 0.002 * 0.1, places=15)
        self.assertNotIn("own_constants", got)
        # a built-in constant never gets an uncertainty
        self.assertNotIn("own_constants", UN.evaluate({"expr": "kB*a"}, [A_IN], "gum"))

    def test_zero_or_bad_u_is_exact(self):
        self.constant("kx", 2, "mm", 0)
        self.assertEqual(labunc.own_constant_inputs({"expr": "kx*a"}, [A_IN])[1], [])
        self.constant("ky", 2, "mm", -1)
        self.assertEqual(labunc.own_constant_inputs({"expr": "ky*a"}, [A_IN])[1], [])

    def test_only_constants_that_the_expression_uses_enter(self):
        self.constant("kx", 2, "mm", 0.01)
        self.constant("ky", 3, "mm", 0.02)
        r = UN.evaluate("kx*a", [A_IN], "gum")
        self.assertEqual([x["name"] for x in r["budget"]], ["a", "kx"])

    def test_a_given_input_wins(self):
        self.constant("kx", 2, "mm", 0.01)
        mine = {"name": "kx", "value": 0.002, "parts": [{"kind": "u", "u": 4e-5}]}
        r = UN.evaluate({"expr": "kx*a"}, [A_IN, mine], "gum")
        self.assertEqual([x["name"] for x in r["budget"]], ["a", "kx"])
        self.assertAlmostEqual(r["u"], math.sqrt((5 * 4e-5) ** 2 + (0.002 * 0.1) ** 2), places=12)

    def test_all_four_methods_and_compare_count_it(self):
        self.constant("kx", 2, "mm", 0.01)
        for method in ("gum", "gauss", "worst", "mc"):
            r = UN.evaluate({"expr": "kx*a"}, [A_IN], method)
            self.assertIn("kx", [b["name"] for b in r["budget"]], method)
        c = UN.compare({"expr": "kx*a"}, [A_IN])
        self.assertTrue(all("kx" in [b["name"] for b in c[m]["budget"]] for m in UN.METHODS))

    def test_result_says_it_in_both_languages_and_cites_the_source(self):
        self.constant("kx", 2, "mm", 0.01)
        de = UN.evaluate({"expr": "kx*a"}, [A_IN], "gum", lang="de")
        en = UN.evaluate({"expr": "kx*a"}, [A_IN], "gum", lang="en")
        self.assertEqual(de["own_constants"][0]["name"], "kx")
        self.assertTrue(any("Eigene Konstanten" in t and "kx" in t for t in de["note_texts"]))
        self.assertTrue(any("Own constants" in t and "kx" in t for t in en["note_texts"]))
        self.assertTrue(any("Testkonstante" in t for t in de["refs_full"]))
        part = [b for b in de["budget"] if b["name"] == "kx"][0]["parts"][0]
        self.assertIn("eigenen Konstante", part["label"])
        self.assertIn("own constant", [b for b in en["budget"] if b["name"] == "kx"][0]["parts"][0]["label"])

    def test_route_evaluate_uses_it(self):
        self.constant("kx", 2, "mm", 0.01)

        class Envs:
            def ensure(self):
                pass
            suite = type("S", (), {"root": Path(self.tmp.name)})()
        r = labunc.route(Envs(), "evaluate", {"expr": "kx*a", "inputs": [A_IN], "method": "gum"})
        self.assertIn("kx", [b["name"] for b in r["budget"]])

    def test_a_function_model_stays_as_before(self):
        self.constant("kx", 2, "mm", 0.01)
        r = UN.evaluate(lambda v: v["a"] * 0.002, [A_IN], "gum")
        self.assertEqual([b["name"] for b in r["budget"]], ["a"])


class SyncStatus(Base):
    def setUp(self):
        super().setUp()
        env = os.environ.pop("FOLIO_SUITE_DIR", None)
        if env:
            self.addCleanup(os.environ.__setitem__, "FOLIO_SUITE_DIR", env)
        self.lib = LB.Library.at(Path(self.tmp.name) / "suite")          # where sync(out_root) looks

    def broken(self):
        self.lib.put("unit", {"name": "zz", "symbol": "zz", "base": "nonsense", "values": {"factor": [{"v": 2}]}})
        self.lib.put("unit", {"name": "m", "symbol": "m", "base": "m", "values": {"factor": [{"v": 1}]}})

    def test_none_when_in_sync(self):
        self.assertIsNone(LB.sync_status(self.tmp.name))

    def test_failure_is_structured_and_bilingual(self):
        self.broken()
        s = LB.sync_status(self.tmp.name)
        self.assertEqual(sorted(i["name"] for i in s["items"]), ["m", "zz"])
        by = {i["name"]: i for i in s["items"]}
        self.assertEqual(by["m"]["de"], "gibt es schon")
        self.assertEqual(by["m"]["en"], "already exists")
        self.assertEqual(by["zz"]["en"], "base unit unknown")
        self.assertIn("nicht vollständig geladen", s["de"])
        self.assertIn("not fully loaded", s["en"])
        self.assertIn("zz: base unit unknown", s["en"])

    def test_failure_stays_visible_on_the_next_call(self):
        self.broken()
        first, second = LB.sync_quiet(self.tmp.name), LB.sync_quiet(self.tmp.name)
        self.assertTrue(first)
        self.assertEqual(first, second)                  # it used to come back as None the second time
        self.assertEqual(len(LB.sync_status(self.tmp.name)["items"]), 2)

    def test_failure_goes_when_the_entry_is_fixed(self):
        self.broken()
        self.assertIsNotNone(LB.sync_status(self.tmp.name))
        for x in self.lib.items("unit"):
            self.lib.delete(x["id"])
        self.assertIsNone(LB.sync_status(self.tmp.name))

    def test_unreadable_file_is_one_item_without_a_name(self):
        (Path(self.tmp.name) / "suite").mkdir(exist_ok=True)
        (Path(self.tmp.name) / "suite" / LB.FILE).write_text("{ not json", encoding="utf-8")
        s = LB.sync_status(self.tmp.name)
        self.assertEqual(s["items"][0]["name"], "")
        self.assertIn("is not readable", s["en"])


if __name__ == "__main__":
    unittest.main()

