"""Result disclosure (docs/RULES.md, rule 11): every value of the report says how it was obtained.

The states are synthetic and built from the fixtures of the other tests. logP, logS and TPSA are left out of the molecule:
OpenChemLib works them out in the browser, so this module cannot state an equation for them.
"""
import copy
import math
import os
import re
import unittest

import labbundle

from elementrechner import bundle as B

R = 8.314462618
TEMPS = [300, 310, 320, 330, 340, 350]
RATES = [1e10 * math.exp(-75000 / (R * t)) for t in TEMPS]
TIMES = [0, 60, 120, 240, 480]
CONC = [0.1 * math.exp(-2e-3 * t) for t in TIMES]
TOLUENE = {"value": 0.867, "unit": "g/mL", "T_C": 20, "source": "Datenblatt Toluol"}
ETHANOL = {"value": 0.789, "unit": "g/mL", "T_C": 20, "source": "Datenblatt Ethanol"}
REACTION = {"equation": "CH3COOH + C2H5OH -> CH3COOC2H5 + H2O", "reference": {"i": 0, "value": 50, "unit": "mmol"},
            "reagents": {"1": {"equiv": 3, "density": ETHANOL}},
            "extras": [{"name": "Toluol", "role": "solvent", "value": 20, "unit": "mL", "density": TOLUENE}],
            "conditions": {"T": "Rueckfluss", "t": "3 h"}, "observed": {"masses": {"2": 3.5}}, "metrics": True}
PREP = [
    {"kind": "solid", "req": {"components": [{"substance": "CuSO4·5H2O", "basis": "Cu", "value": 0.1, "unit": "mol/L"}], "V": 250, "V_unit": "mL"}},
    {"kind": "stock", "req": {"substance": "HCl", "stock": {"value": 37, "unit": "%(w/w)", "basis": "form",
                                                           "density": {"value": 1.18, "unit": "g/mL", "T_C": 20, "source": "Datenblatt"}},
                              "value": 1, "unit": "mol/L", "V": 1000}},
    {"kind": "series", "req": {"c0": 1, "unit": "mol/L", "factor": 10, "steps": 3, "V": 10}},
    {"kind": "mixsolve", "req": {"parts": [{"c": 1, "V": None}, {"c": 0, "V": 50}], "c_final": 0.1, "V_final": 100}},
    {"kind": "buffer", "req": {"pH": 7.4, "c": 0.1, "V": 1000, "acid": "NaH2PO4·H2O", "base": "Na2HPO4·2H2O"}},
    {"kind": "gas", "req": {"p": 101.325, "V": "", "n": 1, "T": 0, "formula": "N2", "mix": {"N2": 78.08, "O2": 20.95}}},
    {"kind": "reaction", "req": REACTION},
]
NUCLEAR = [
    {"kind": "q", "req": {"nuclide": "U-238", "mode": "A"}},
    {"kind": "binding", "req": {"nuclide": "Fe-56"}},
    {"kind": "decay", "req": {"nuclide": "C-14", "A0": 1, "A_unit": "kBq", "t": 5700, "t_unit": "a"}},
    {"kind": "dating", "req": {"method": "c14", "F": 0.5}},
    {"kind": "dating", "req": {"method": "rbsr", "points": "0.5 0.7071\n1.0 0.7142\n2.0 0.7284"}},
    {"kind": "pattern", "req": {"formula": "Cl2"}},
]
KINETICS = [
    {"kind": "arrhenius", "req": {"T": " ".join(map(str, TEMPS)), "k": " ".join(f"{k:.8e}" for k in RATES), "unit_k": "s⁻¹"}},
    {"kind": "eyring", "req": {"T": " ".join(map(str, TEMPS)), "k": " ".join(f"{k:.8e}" for k in RATES)}},
    {"kind": "order", "req": {"t": " ".join(map(str, TIMES)), "c": " ".join(f"{c:.10f}" for c in CONC)}},
    {"kind": "sim", "req": {"model": "consec", "params": {"k1": 0.3, "k2": 0.1, "a0": 1}}},
    {"kind": "flame", "req": {"fuel": "CH4"}},
]
MOLFILE = """
  test

  3  2  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.3000    0.7500    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    2.6000    0.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0
  2  3  1  0
M  END"""
STATES = {
    "equation": {"equation": "Zn + CuSO4 -> ZnSO4 + Cu", "amounts": {"0": {"mass_g": 6.5}}, "actual": {"3": {"mass_g": 6.0}},
                 "thermo": {"T": 500}, "redox": {"activities": {"1": 0.01}, "T": 298.15, "faraday": {"I": 2, "t": 3600, "eta": 90, "actual": {"3": 2.0}}},
                 "ph": {"mixture": "0,1 M CH3COOH; 0,05 M CH3COONa", "activity": "davies"},
                 "titration": {"analyte": "0,1 M CH3COOH", "V0": 25, "titrant": "NaOH", "c": 0.1, "Vmax": 50},
                 "species": ["NaCl", "H2SO4"],
                 "unc": {"method": "gum", "specs": {"st.0": {"parts": [{"kind": "u", "u": 0.01}]}, "st.3": {"parts": [{"kind": "u", "u": 0.01}]}}}},
    "nuclear": {"nuclear": NUCLEAR},
    "kinetics": {"kinetics": KINETICS},
    "tools": {"equilibrium": {"equation": "N2 + 3 H2 -> 2 NH3", "T": 700, "p": 10, "n0": {"0": 1, "1": 3, "2": 0}},
              "vapor": {"solvent": "Wasser", "T_C": "25", "p_bar": "1,01325", "b": "0,1", "i": "2"},
              "saturation": {"salt": "CaCO3", "cation": "Ca2+", "c_cat": "1e-3", "anion": "CO3^2-", "c_an": "1e-3"},
              "speciation": {"metal": "Cu2+", "ligand": "NH3", "c_M": "0,001", "c_L": "0,1"},
              "empirical": {"fractions": {"C": 40.0, "H": 6.7, "O": 53.3}, "M": 180.16}},
    "activity": {"saturation": {"salt": "CaCO3", "cation": "Ca2+", "c_cat": "1e-3", "anion": "CO3^2-", "c_an": "1e-5", "model": "davies"}},
    "unknown": {"titration": {"mode": "unknown", "known": "NaOH", "c": 0.1, "V0": 25, "Veq": "25", "pH0": 2.88, "pHeq": "8.72",
                              "pHf": 12.6, "Vf": 60, "T": 25}},
    "prep": {"prep": PREP, "plans": [{"label": "Plan A", "req": REACTION}]},
    "other": {"chain": {"steps": [{"id": "s1", "equation": "CaCO3(s) -> CaO(s) + CO2(g)", "yield": 90},
                                  {"id": "s2", "equation": "CaO(s) + H2O(l) -> Ca(OH)2(s)", "yield": 80}],
                        "feeds": {"s1|CaCO3": {"value": 100.0869, "unit": "g"}}},
              "values": [{"sym": "pKa_HAc", "label": "pKa Essigsaeure", "value": "4,756", "unit": "", "source": {"short": "SRD 46", "text": "NIST SRD 46"}}],
              "design": {"smiles": "CCO", "molfile": MOLFILE, "ocl": {"hbd": 1, "hba": 1, "rot": 0, "stereo": 0},
                         "names": {"de": "Ethanol", "en": "ethanol", "src": "nach Regeln erzeugt (IUPAC 2013)"}}},
}


def values_of(state, lang):
    d = B.build({"state": copy.deepcopy(state)}, lang)
    return next((i["values"] for i in d["items"] if i.get("kind") == "values"), [])


class Disclosure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._strict = os.environ.get("FOLIO_STRICT_IDS")
        os.environ["FOLIO_STRICT_IDS"] = "1"          # a catalogue error must fail the test, not drop values silently
        cls.values = {(name, lang): values_of(st, lang) for name, st in STATES.items() for lang in ("de", "en")}

    @classmethod
    def tearDownClass(cls):
        if cls._strict is None:
            os.environ.pop("FOLIO_STRICT_IDS", None)
        else:
            os.environ["FOLIO_STRICT_IDS"] = cls._strict

    def by_key(self, name, lang="de"):
        return {v["key"]: v for v in self.values[(name, lang)]}

    def test_no_gaps(self):
        for (name, lang), vals in self.values.items():
            with self.subTest(state=name, lang=lang):
                self.assertTrue(vals)
                gaps = labbundle.disclosure_gaps(vals)
                self.assertEqual(gaps["no_values"], [])
                self.assertEqual(gaps["no_equation"], [])

    def test_one_line_math(self):
        for (name, lang), vals in self.values.items():
            for v in vals:
                for field in ("eq", "eqn"):
                    s = v.get(field) or ""
                    with self.subTest(state=name, lang=lang, key=v["key"], field=field):
                        self.assertNotIn("$", s)
                        self.assertNotIn("\n", s)
                        self.assertEqual(s.count("{"), s.count("}"))
                        self.assertIsNone(re.search(r"\^\{[^{}]*\}\^", s), "double superscript")

    def test_decimal_mark_follows_language(self):
        de, en = self.by_key("kinetics", "de"), self.by_key("kinetics", "en")
        self.assertIn("{,}", de["ea-1"]["eqn"])
        self.assertNotIn("{,}", en["ea-1"]["eqn"])

    def test_numbers_in_equations(self):
        v = self.by_key("equation")
        self.assertIn(r"0{,}099419 \cdot 161{,}436", v["masse-znso4"]["eqn"])      # n * M of the product
        self.assertTrue(v["masse-znso4"]["eqn"].endswith("16{,}050"))
        k = self.by_key("kinetics")
        self.assertIn(r"8{,}314463", k["ea-1"]["eqn"])
        self.assertTrue(k["ea-1"]["eqn"].endswith(r"75{,}000"))

    def test_activity_model_in_the_equation(self):
        de, en = self.by_key("activity", "de"), self.by_key("activity", "en")
        self.assertIn("0{,}3", de["si-lgg-kat"]["eq"])
        self.assertIn("0.3", en["si-lgg-kat"]["eq"])

    def test_candidate_rows(self):
        v = self.by_key("unknown")
        rows = [x for x in v if re.fullmatch(r"ti-u-k\d+-rms", x)]
        self.assertTrue(rows)
        for key in rows:
            self.assertTrue(v[key]["eq"])
            self.assertTrue(v[key]["eqn"])
            c = v[key[:-3] + "c"]
            self.assertIn(r"\frac", c["eqn"])

    def test_kinds(self):
        v = self.by_key("unknown")
        self.assertEqual(v["ti-V0"]["kind"], "input")
        p = self.by_key("prep")
        self.assertEqual(p["an3-c0"]["kind"], "input")
        self.assertEqual(self.by_key("other")["wert-1"]["kind"], "literature")


if __name__ == "__main__":
    unittest.main()
