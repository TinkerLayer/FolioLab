"""Result disclosure of the library's entry form: every calculated field names its equation, general and with numbers."""
import re
import unittest

import labassist as A


def balanced(s):
    depth = 0
    for c in re.sub(r"\\[{}]", "", s):
        depth += {"{": 1, "}": -1}.get(c, 0)
        if depth < 0:
            return False
    return depth == 0


GLYPHS = "νρλεπαβγΣ·−²⁴₀ᵢ√"


class EveryRelation(unittest.TestCase):
    def test_each_formula_becomes_clean_latex(self):
        for lang in ("de", "en"):
            for ltype, rels in A.RELATIONS.items():
                fields = {f["key"]: f for f in A.FIELDS[ltype]}
                for r in rels:
                    known = {k: 1.5 for k in r.needs}
                    res = {"entered": known, "conflicts": [],
                           "derived": {r.target: {"v": 2.25, "unit": fields[r.target]["unit"], "formula": r.text, "from": list(r.needs)}}}
                    d = A.disclosure(ltype, res, {}, lang)["derived"][r.target]
                    for s in (d["eq"], d["eqn"]):
                        self.assertTrue(balanced(s), f"{ltype} {r.text}: {s}")
                        self.assertFalse(set(s) & set(GLYPHS), f"{ltype} {r.text}: {s}")
                        self.assertNotIn("\n", s)
                    self.assertIn("2{,}25" if lang == "de" else "2.25", d["eqn"], r.text)
                    self.assertIn("1{,}5" if lang == "de" else "1.5", d["eqn"], r.text)


class RealEntries(unittest.TestCase):
    def test_a_shear_modulus(self):
        res = A.assist("material", {"E": 210, "nu": 0.3})
        d = A.disclosure("material", res, {}, "de")["derived"]["G"]
        self.assertEqual(d["eq"], r"G = E/(2(1+\nu ))")
        self.assertIn(r"E = 210\,\mathrm{GPa}", d["eqn"])
        self.assertIn(r"\nu = 0{,}3", d["eqn"])
        self.assertIn("80{,}7692", d["eqn"])

    def test_a_molar_mass_shows_the_sum_of_its_atoms(self):
        res = A.assist("substance", {}, {"formula": "H2O"})
        out = A.disclosure("substance", res, {"formula": "H2O"}, "en")
        self.assertIn(r"2\cdot 1.008", out["derived"]["M"]["eqn"])
        self.assertIn("15.999", out["derived"]["M"]["eqn"])
        self.assertIn(r"\frac", out["composition"]["O"]["eqn"])

    def test_a_contradiction_shows_how_far_off_it_is(self):
        res = A.assist("material", {"E": 210, "nu": 0.3, "G": 95})
        c = A.disclosure("material", res, {}, "de")["conflicts"]["G"]
        self.assertIn(r"\Rightarrow", c["eqn"])
        self.assertIn("95", c["dev_eqn"])

    def test_a_crystal_system_constraint(self):
        res = A.assist("phase", {"a": 0.28665, "Z": 2, "M": 55.845}, {"system": "cubic"})
        d = A.disclosure("phase", res, {"system": "cubic"}, "de")["derived"]
        self.assertEqual(d["b"]["eq"], r"b = a\ (\mathrm{cubic})")
        self.assertIn(r"\alpha = 90", d["alpha"]["eq"])

    def test_calibration_days_left(self):
        res = A.assist("device", {"res": 0.01}, {"cal_date": "2026-01-15", "cal_months": 12})
        d = A.disclosure("device", res, {}, "de")["cal"]
        self.assertIn(res["cal"]["due"], d["eqn"])
        self.assertIn(str(res["cal"]["days_left"]), d["eqn"])

    def test_what_is_stored_with_an_entry_is_unchanged(self):
        res = A.assist("material", {"E": 210, "nu": 0.3})
        self.assertEqual(set(res["derived"]["G"]), {"v", "unit", "formula", "from", "ref"})


if __name__ == "__main__":
    unittest.main()
