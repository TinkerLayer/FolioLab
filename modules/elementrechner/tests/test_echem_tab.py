"""Tab „Elektrochemie“ (tickets EC-3 and EC-8): reference electrodes, Nernst, cell diagram, battery, electroplating.

Known answers from the closed forms with the tabulated values (E° Cu²⁺/Cu 0.339 V, Zn²⁺/Zn −0.762 V, Bratsch 1989;
Ag|AgCl sat. 0.197 V, SCE 0.2412 V vs SHE; LFP 165 mAh/g at 3.40 V, graphite 372 mAh/g at 0.05 V, Nitta et al. 2015),
CODATA 2022 constants and CIAAW molar masses. The report must carry every value with its equation (RULES.md, rule 11).
"""
from __future__ import annotations

import base64
import math
import re
import unittest
from pathlib import Path

import labbundle
from elementrechner import analysis as AN
from elementrechner import bundle as B

F, R = 96485.33212, 8.314462618
S25 = math.log(10) * R * 298.15 / F                    # 0.059159 V
PAGE = Path(__file__).resolve().parents[1] / "elementrechner" / "static" / "index.html"

ITEMS = [
    {"kind": "convert", "req": {"E": "-0,250", "from": "agcl_sat", "to": "sce", "T_C": "25"}},
    {"kind": "nernst", "req": {"couple": "Cu2+/Cu", "a_ox": "0,01", "a_red": "1", "T_C": "25"}},
    {"kind": "nernst", "req": {"couple": "O2/H2O", "pH": "7"}},
    {"kind": "cell", "req": {"notation": "Zn|Zn2+(0.01)||Cu2+(1)|Cu"}},
    {"kind": "battery", "req": {"mode": "cell", "cathode": "LFP", "anode": "graphite", "basis": "practical"}},
    {"kind": "battery", "req": {"mode": "formula", "formula": "LiFePO4", "n": "1", "U": "3,4"}},
    {"kind": "plating", "req": {"formula": "Ni", "n": "2", "I": "0,5", "t_min": "30", "rho": "8,9", "A": "10", "eta": "95", "d_um": "20"}},
]


def _text(bundle: dict, name: str) -> str:
    v = bundle["files"][name]
    return base64.b64decode(v).decode("utf-8") if isinstance(v, str) else str(v)


class Calculations(unittest.TestCase):
    def call(self, i):
        return AN.echem_call(ITEMS[i]["kind"], ITEMS[i]["req"])

    def test_reference_conversion(self):
        r = self.call(0)
        self.assertAlmostEqual(r["E"], -0.250 + 0.197 - 0.2412, places=9)
        self.assertIn("kawashima2023", r["refs"])

    def test_nernst_with_activity_and_ph(self):
        self.assertAlmostEqual(self.call(1)["E"], 0.339 - S25 / 2 * 2, places=6)          # a(Ox) = 0.01: two decades, n = 2
        from labcalc import potentials as P
        self.assertAlmostEqual(self.call(2)["E"], P.couples()["O2/H2O"]["E0"] - S25 * 7, places=6)   # O2/H2O: 4 H+ for 4 e−

    def test_cell_from_diagram(self):
        r = self.call(3)
        self.assertAlmostEqual(r["left"]["E"], -0.762 - S25, places=6)                    # Zn²⁺ 0.01: one decade lower
        self.assertAlmostEqual(r["E"], 0.339 + 0.762 + S25, places=6)
        self.assertEqual(r["n"], 2)
        self.assertAlmostEqual(r["dG_kJ"], -2 * F * r["E"] / 1000, places=6)

    def test_battery_cell_and_formula(self):
        c = self.call(4)
        self.assertAlmostEqual(c["Q"], 165 * 372 / (165 + 372), places=9)
        self.assertAlmostEqual(c["Wh_kg"], (3.40 - 0.05) * c["Q"], places=9)
        f = self.call(5)
        self.assertAlmostEqual(f["mAh_g"] / (F / (3.6 * f["M"])), 1, places=9)
        self.assertAlmostEqual(f["M"], 157.76, delta=0.02)
        self.assertAlmostEqual(f["Wh_kg"], 3.4 * f["mAh_g"], places=9)

    def test_plating_thickness_and_time(self):
        r = self.call(6)
        m = 0.95 * r["M"] * 0.5 * 1800 / (2 * F)                                           # g
        self.assertAlmostEqual(r["m"] * 1000, m, places=9)
        self.assertAlmostEqual(r["d"] * 1e6, m / (8.9 * 10) * 1e4, places=6)               # cm → µm
        self.assertAlmostEqual(r["t_for_d"], 20e-4 * 8.9 * 10 * 2 * F / (0.95 * r["M"] * 0.5), places=6)

    def test_refused_inputs(self):
        for kind, req in (("convert", {}), ("nernst", {}), ("cell", {"notation": "Zn|Zn2+|Cu2+|Cu"}),
                          ("battery", {"mode": "cell", "cathode": "graphite", "anode": "LFP"}), ("plating", {"formula": "Ni"}),
                          ("nernst", {"couple": "Cu2+/Cu", "a_ox": "abc"})):
            with self.subTest(kind=kind, req=req):
                with self.assertRaises(ValueError):
                    AN.echem_call(kind, req)

    def test_lists_for_the_selects(self):
        L = AN.echem_lists()
        self.assertIn("agcl_sat", {e["id"] for e in L["electrodes"]})
        self.assertEqual([c["E0"] for c in L["couples"]], sorted(c["E0"] for c in L["couples"]))
        self.assertEqual({m["role"] for m in L["materials"]}, {"cathode", "anode"})


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = {lang: B.build({"state": {"echem": ITEMS, "tools": ["echem"]}, "lang": lang}, lang=lang) for lang in ("de", "en")}

    def values(self, lang):
        return [v for it in self.b[lang]["items"] if it.get("kind") == "values" for v in it["values"]]

    def test_section_text_and_sources(self):
        for lang, head in (("de", "Elektrochemie"), ("en", "Electrochemistry")):
            with self.subTest(lang=lang):
                sec = [it for it in self.b[lang]["items"] if it.get("id") == "elektrochemie"]
                self.assertEqual([s["title"] for s in sec], [head])
                tex = _text(self.b[lang], sec[0]["file"])
                self.assertEqual(tex.count(r"\cite{"), len(ITEMS))                         # every paragraph cites its sources
                self.assertNotRegex(tex, r"[°²³µ|]")                                       # LaTeX forms only
                bib = _text(self.b[lang], "references.bib") if "references.bib" in self.b[lang]["files"] else ""
                for key in ("bratsch1989", "nitta2015", "kawashima2023"):
                    self.assertIn(key, tex + bib)

    def test_every_value_has_its_equation(self):
        for lang in ("de", "en"):
            with self.subTest(lang=lang):
                vs = [v for v in self.values(lang) if re.match(r"ec\d", v["key"])]
                self.assertGreater(len(vs), 30)
                self.assertEqual(labbundle.disclosure_gaps(vs), {"no_values": [], "no_equation": []})

    def test_worked_numbers(self):
        by = {v["key"]: v for v in self.values("en")}
        self.assertIn("= -0.2942", by["ec1-E"]["eqn"])
        self.assertIn("298.15", by["ec2-E"]["eqn"])
        self.assertIn(r"\mathrm{lcm}(2, 2) = 2", by["ec4-n"]["eqn"])
        self.assertIn("= 114.3", by["ec5-Q"]["eqn"])

    def test_removed_tool_leaves_the_report(self):
        out = B.build({"state": {"equation": "2 H2 + O2 -> 2 H2O", "echem": ITEMS, "tools": ["kern"]}, "lang": "de"}, lang="de")
        self.assertFalse([it for it in out["items"] if it.get("id") == "elektrochemie"])

    def test_failed_request_is_named(self):
        res = AN.run({"echem": [{"kind": "cell", "req": {"notation": "Zn|Zn2+|Cu2+|Cu"}}]})
        self.assertEqual([e["where"] for e in res["errors"]], ["echem:cell"])


class Page(unittest.TestCase):
    def test_tool_is_wired(self):
        page = PAGE.read_text("utf-8")
        self.assertIn('{ id: "echem", grp: "rx", pane: "echem" }', page)
        self.assertIn('<div class="pane" data-pane="echem" hidden>', page)
        for key in ("er.t_echem", "er.tt_echem", "er.th_echem"):
            self.assertEqual(page.count(f'"{key}":'), 2, key)                              # German and English
        for g in ("ecv", "ecn", "ecz", "ecb", "ecg"):
            self.assertIn(f'id="{g}Out"', page)
        self.assertIn('echem: ["echem"]', page)                                            # removing the tool drops its section
        self.assertIn("state.echem = er", page)


if __name__ == "__main__":
    unittest.main()
