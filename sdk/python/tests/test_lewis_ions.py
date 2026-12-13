"""Electron count of drawn structures (lewis), names of common ions (ions), same atoms with other bonds (molgraph)."""
import unittest

from labcalc import ions as I
from labcalc import lewis as W
from labcalc import molgraph as G


def atoms(*a):
    return [{"el": el, "charge": q} for el, q in a]


def bonds(*b):
    return [{"a": x, "b": y, "order": o} for x, y, o in b]


class ValenceElectrons(unittest.TestCase):
    def test_group_numbers(self):
        for el, n in {"H": 1, "He": 2, "C": 4, "N": 5, "O": 6, "S": 6, "I": 7, "Xe": 8, "Na": 1, "Ca": 2, "Al": 3, "Fe": 8,
                      "Cu": 11, "Zn": 2, "Hg": 2, "Tl": 3, "Pb": 4, "La": 3, "Lu": 3, "Hf": 4, "D": 1}.items():
            self.assertEqual(W.valence_electrons(el), n, el)
        self.assertIsNone(W.valence_electrons("Ce"))
        with self.assertRaises(W.LewisError):
            W.valence_electrons("Qq")


class Count(unittest.TestCase):
    def test_sum_of_electrons(self):
        cases = [(atoms(("O", 0)), [], [2], (8, 2, 2, 0)),                                      # water
                 (atoms(("C", -1), ("O", 1)), bonds((0, 1, 3)), [0, 0], (10, 3, 2, 0)),         # carbon monoxide
                 (atoms(("N", 0), ("O", 0)), bonds((0, 1, 2)), [0, 0], (11, 2, 3, 1)),          # nitrogen monoxide
                 (atoms(("N", 0)), [], [0], (5, 0, 1, 3)),                                      # free atom, Hund's rule
                 (atoms(("Cl", -1)), [], [0], (8, 0, 4, 0))]
        for a, b, h, want in cases:
            r = W.count(a, b, h)
            self.assertEqual((r["valence"], r["bonding_pairs"], r["lone_pairs"], r["unpaired"]), want)
            self.assertEqual(r["valence"], 2 * (want[1] + want[2]) + want[3])

    def test_octet_notes(self):
        bf3 = W.count(atoms(("B", 0), ("F", 0), ("F", 0), ("F", 0)), bonds((0, 1, 1), (0, 2, 1), (0, 3, 1)), [0] * 4)
        self.assertEqual([(x["el"], x["n"]) for x in bf3["under"]], [("B", 6)])
        i3 = W.count(atoms(("I", 0), ("I", -1), ("I", 0)), bonds((0, 1, 1), (1, 2, 1)), [0] * 3)
        self.assertEqual([(x["el"], x["n"]) for x in i3["over"]], [("I", 10)])

    def test_d_electrons_are_named(self):
        self.assertEqual([x["el"] for x in W.count(atoms(("Fe", 3)), [], [0])["undrawn"]], ["Fe"])

    def test_impossible_drawings(self):
        for a, b, h in ((atoms(("Li", 0), ("F", 0), ("F", 0)), bonds((0, 1, 1), (0, 2, 1)), [0] * 3),
                        (atoms(("C", 0), ("C", 0)), bonds((0, 1, 4)), [0, 0]), (atoms(("C", 0)), [], [])):
            with self.assertRaises(W.LewisError):
                W.count(a, b, h)


class Ions(unittest.TestCase):
    def test_every_entry_is_readable_and_finds_itself(self):
        t = I.table()
        self.assertGreater(len(t), 80)
        for r in t:
            hit = I.recognise(G.parse(r["smiles"]))
            self.assertEqual((hit["en"], hit["de"]), (r["en"], r["de"]), r["smiles"])
            self.assertNotEqual(G.parse(r["smiles"]).charge(), 0, r["en"])

    def test_names_are_unique(self):
        for k in ("en", "de"):
            names = [r[k] for r in I.table()]
            self.assertEqual(sorted(names), sorted(set(names)))

    def test_by_name_and_formula(self):
        for text, en in (("Thiosulfat", "thiosulfate"), ("thiosulfate", "thiosulfate"), ("Thiosulfat-Ion", "thiosulfate"),
                         ("S4O6^2-", "tetrathionate"), ("I3^-", "triiodide"), ("sodium ion", "sodium ion"), ("Fe^3+", "iron(III) ion")):
            self.assertEqual((I.find(text) or {}).get("en"), en, text)
        for text in ("", "NaCl", "Quatsch"):
            self.assertIsNone(I.find(text), text)

    def test_neutral_or_mixed_is_no_ion(self):
        for s in ("CCO", "[I-].II", "OCC(=O)[O-]"):
            self.assertIsNone(I.recognise(G.parse(s)), s)


class SameSkeleton(unittest.TestCase):
    def test_resonance_and_isomers(self):
        same = lambda a, b: G.same_skeleton(G.parse(a), G.parse(b))   # noqa: E731
        self.assertTrue(same("[S-]C#N", "S=C=[N-]"))
        self.assertTrue(same("[O-]S(=O)(=O)[S-]", "O=S([O-])([O-])=S"))
        self.assertFalse(same("[O-]C#N", "[C-]#[N+][O-]"))         # cyanate and fulminate
        self.assertFalse(same("CCO", "COC"))
        self.assertFalse(same("CC(=O)O", "CC(=O)[O-]"))


if __name__ == "__main__":
    unittest.main()
