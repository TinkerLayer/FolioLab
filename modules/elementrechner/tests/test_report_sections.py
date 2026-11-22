"""Report completeness (equilibrium composition, parts that could not be calculated) and CIP descriptors.

Reference values: CIP configurations of named compounds from the literature (L-amino acids are S except L-cysteine R,
L-threonine is 2S,3R, (S)-butan-2-ol, fumaric acid E, maleic acid Z); the equilibrium is checked against the mass-action
law with the partial pressures the report table shows, independent of the solver.
"""
from __future__ import annotations

import base64
import math
import unittest

from elementrechner import analysis as AN
from elementrechner import bundle as B
from elementrechner import design as D
from elementrechner import stereo as ST

HABER = {"equation": "N2 + 3 H2 -> 2 NH3", "T": 700, "p": 10, "n0": {"0": 1, "1": 3, "2": 0}}


def _text(bundle: dict, name: str) -> str:
    v = bundle["files"][name]
    return base64.b64decode(v).decode("utf-8") if isinstance(v, str) else str(v)


class CipDescriptors(unittest.TestCase):
    CENTRES = {
        "C[C@H](N)C(=O)O": "S",           # L-alanine
        "C[C@@H](N)C(=O)O": "R",          # D-alanine
        "N[C@@H](C)C(=O)O": "S",          # L-alanine, other writing order
        "N[C@@H](CS)C(=O)O": "R",         # L-cysteine: the sulfur raises CH2SH above COOH
        "N[C@@H](CO)C(=O)O": "S",         # L-serine
        "C1C[C@H](NC1)C(=O)O": "S",       # L-proline (ring closure in the neighbour order)
        "C[C@H](O)C(=O)O": "S",           # L-lactic acid
        "OC[C@@H](O)C=O": "R",            # D-glyceraldehyde
        "CC[C@H](C)O": "S",               # (S)-butan-2-ol
        "[C@H](F)(Cl)Br": "S",            # bromochlorofluoromethane, H written first
    }

    def test_centres(self):
        for smi, cip in self.CENTRES.items():
            d = ST.describe(smi)
            self.assertEqual([c["cip"] for c in d["centers"]], [cip], smi)
            self.assertEqual(d["skipped"], [], smi)

    def test_threonine_two_centres(self):
        d = ST.describe("C[C@@H](O)[C@H](N)C(=O)O")            # L-threonine, (2S,3R)
        by_atom = {c["atom"]: c["cip"] for c in d["centers"]}
        self.assertEqual(by_atom, {2: "R", 4: "S"})            # atom 2 is C3, atom 4 is C2
        self.assertEqual(ST.prefix(d), "")                     # two units: no single prefix is invented

    def test_double_bonds(self):
        cases = {"C/C=C/C": "E", "C/C=C\\C": "Z", "F/C=C/Cl": "E", "F/C=C\\Cl": "Z", "C(/F)=C/F": "Z",
                 "OC(=O)/C=C/C(=O)O": "E", "O=C(O)/C=C\\C(=O)O": "Z", "O=C(O)/C=C/c1ccccc1": "E"}
        for smi, cip in cases.items():
            d = ST.describe(smi)
            self.assertEqual([b["cip"] for b in d["bonds"]], [cip], smi)
            self.assertEqual(d["skipped"], [], smi)

    def test_not_guessed(self):
        d = ST.describe("C[C@H](C)N")                          # two methyl groups: not a stereocentre
        self.assertEqual(d["centers"], [])
        self.assertTrue(d["skipped"])
        self.assertEqual(ST.prefix(d), "")
        self.assertIsNone(ST.describe("CC(N)C(=O)O"))         # no marks, no descriptor

    def test_name_with_prefix(self):
        n = D.rule_name("C[C@H](N)C(=O)O")
        self.assertEqual(n["en"], "(S)-2-aminopropanoic acid")
        self.assertTrue(n["de"].startswith("(S)-"))
        self.assertFalse(any("ohne Stereodeskriptor" in x for x in n["notes"]))
        self.assertEqual(D.rule_name("C/C=C\\C")["en"], "(Z)-but-2-ene")

    def test_unavailable_says_so(self):
        for smi in ("OC(=O)CC(O)(CC(=O)O)C(=O)O", "CS(C)=O", "CC(=O)[O-].[Na+]", "[Na+].[Cl-]"):   # citric acid, DMSO, salts
            n = D.rule_name(smi)
            self.assertTrue(n["unavailable"], smi)
            self.assertTrue(n["reason"], smi)
            self.assertNotIn("en", n)

    def test_analyze_carries_descriptors(self):
        r = D.analyze("C[C@@H](N)C(=O)O")                       # D-alanine
        self.assertEqual(r["stereo_cip"]["centers"][0]["cip"], "R")
        self.assertTrue(r["name"]["en"].startswith("(R)-"))


class EquilibriumInReport(unittest.TestCase):
    def test_run_has_mass_action_consistent_composition(self):
        r = AN.run({"equilibrium": HABER})["equilibrium"]
        p = {row["name"]: row["p_bar"] for row in r["rows"]}
        kp = p["NH₃"] ** 2 / (p["N₂"] * p["H₂"] ** 3)             # p° = 1 bar, ideal gas
        self.assertAlmostEqual(math.log(kp), r["lnK"], places=6)
        self.assertAlmostEqual(sum(p.values()), 10.0, places=9)
        self.assertEqual([row["tex"] for row in r["rows"]], ["\\mathrm{N_{2}}", "\\mathrm{H_{2}}", "\\mathrm{NH_{3}}"])

    def test_report_contains_equilibrium_section(self):
        for lang, word in (("de", "Gleichgewichtszusammensetzung"), ("en", "Equilibrium composition")):
            b = B.build({"state": {"equilibrium": HABER}, "lang": lang}, lang=lang)
            self.assertIn(word, [i.get("title") for i in b["items"] if i["kind"] == "text"])
            self.assertTrue(any(i["kind"] == "table" and i.get("file") == "gleichgewicht.tex" for i in b["items"]))
            txt = _text(b, "text-gleichgewicht.tex")
            self.assertIn("700" + ("{,}" if lang == "de" else ".") + "00", txt)
            self.assertIn("\\cite{", txt)

    def test_equilibrium_alone_is_enough(self):
        b = B.build({"state": {"equilibrium": HABER}}, lang="de")      # no equation, no species: still a report
        self.assertTrue(b["items"])


class FailedPartsAreReported(unittest.TestCase):
    def test_failed_ph_is_listed_and_warned(self):
        state = {"equation": "H2 + O2 -> H2O", "ph": {"mixture": "0,1 M Quatsch"}}
        for lang, head in (("de", "Nicht berechnet"), ("en", "Not calculated")):
            b = B.build({"state": state, "lang": lang}, lang=lang)
            self.assertIn(head, [i.get("title") for i in b["items"] if i["kind"] == "text"])
            self.assertIn("Quatsch", _text(b, "text-nicht-berechnet.tex"))
            self.assertTrue(any(w["where"] == "not calculated" for w in b["warnings"]))

    def test_page_reported_failures_are_listed(self):
        state = {"equation": "H2 + O2 -> H2O",
                 "failed": [{"where": "saturation", "error": "kein Ksp tabelliert"},
                            {"where": "prep:stock", "label": "Stammlösung", "error": "Dichte fehlt"}]}
        b = B.build({"state": state, "lang": "de"}, lang="de")
        t = _text(b, "text-nicht-berechnet.tex")
        self.assertIn("kein Ksp tabelliert", t)
        self.assertIn("Dichte fehlt", t)
        self.assertIn("Stammlösung", t)

    def test_no_section_when_everything_worked(self):
        b = B.build({"state": {"equation": "H2 + O2 -> H2O"}, "lang": "de"}, lang="de")
        self.assertNotIn("Nicht berechnet", [i.get("title") for i in b["items"] if i["kind"] == "text"])
        self.assertFalse(b.get("warnings"))

    def test_bad_species_card_is_listed(self):
        b = B.build({"state": {"equation": "H2 + O2 -> H2O", "species": ["Qq2"]}, "lang": "en"}, lang="en")
        self.assertIn("Qq2", _text(b, "text-nicht-berechnet.tex"))


class RemovedToolsLeaveTheReport(unittest.TestCase):
    STATE = {"equation": "H2 + O2 -> H2O", "equilibrium": HABER,
             "kinetics": [{"kind": "flame", "req": {"fuel": "CH4"}}],
             "prep": [{"kind": "gas", "req": {"p": 1, "V": 1, "T": 300, "T_unit": "K", "p_unit": "bar"}}]}

    def _titles(self, state):
        b = B.build({"state": state, "lang": "en"}, lang="en")
        return [i.get("title") for i in b["items"] if i["kind"] == "text"]

    def test_tool_on_board_is_included(self):
        t = self._titles({**self.STATE, "tools": ["thermo", "kinetik", "ansetzen"]})
        self.assertIn("Equilibrium composition", t)

    def test_removed_tool_is_not_mentioned(self):
        t = self._titles({**self.STATE, "tools": ["stoich"]})
        self.assertNotIn("Equilibrium composition", t)
        self.assertNotIn("Not calculated", t)
        f = B.tool_filter({**self.STATE, "tools": ["stoich"]})
        for k in ("equilibrium", "kinetics", "prep"):
            self.assertNotIn(k, f)

    def test_state_without_tool_list_is_unchanged(self):
        self.assertIn("equilibrium", B.tool_filter(dict(self.STATE)))

class GlossaryCoversServerReasons(unittest.TestCase):
    """The English glossary of the page must know every reason text the stereo module and the name generator can show."""

    def test_reasons_have_english(self):
        import re
        from pathlib import Path
        html = (Path(__file__).resolve().parents[1] / "elementrechner" / "static" / "index.html").read_text(encoding="utf-8")
        keys = set(re.findall(r'^  "((?:[^"\\]|\\.)*)": "', html, flags=re.M))
        src = (Path(ST.__file__)).read_text(encoding="utf-8")
        reasons = re.findall(r'Unresolved\("((?:[^"\\]|\\.)*)"\)', src)
        self.assertTrue(reasons)
        for r in reasons:
            self.assertIn(r, keys, r)
        import labcalc.naming as NM
        plain = re.findall(r'Refuse\("([^"{]*)"\)', Path(NM.__file__).read_text(encoding="utf-8"))
        self.assertGreater(len(plain), 30)
        missing = [p for p in plain if not any(k in p for k in keys if len(k) > 12)]
        self.assertEqual(missing, [])

class ToolMigration(unittest.TestCase):
    """Older saved states keep their sections; from the marked version on, no tool means removed (runs the page's own function in node)."""

    def _run(self, state):
        import json, re, shutil, subprocess
        from pathlib import Path
        root = Path(__file__).resolve().parents[3]
        node = root / "tools" / "node" / "node.exe"
        exe = str(node) if node.exists() else shutil.which("node")
        if not exe:
            self.skipTest("node not available")
        html = (Path(__file__).resolve().parents[1] / "elementrechner" / "static" / "index.html").read_text(encoding="utf-8")
        code = re.search(r"// <migrateTools>(.*?)// </migrateTools>", html, re.S).group(1)
        js = code + "\nconst st = %s; console.log(JSON.stringify(migrateTools(st)));" % json.dumps(state)
        out = subprocess.run([exe, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_old_state_gets_its_tools(self):
        r = self._run({"prep": {"s": {"V": "100"}}, "nuc": {"d": {"nuclide": "C-14"}}, "kin": {}, "tools": ["stoich"]})
        self.assertEqual(sorted(r["tools"]), ["ansetzen", "kern", "stoich"])
        self.assertEqual(r["toolsV"], 2)

    def test_old_state_without_tool_list(self):
        r = self._run({"phMix": "0,1 M HCl", "kin": {"f": {"T": "300 310"}}})
        self.assertEqual(sorted(r["tools"]), ["kinetik", "ph"])

    def test_new_state_keeps_a_removal(self):
        r = self._run({"prep": {"s": {"V": "100"}}, "tools": ["stoich"], "toolsV": 2})
        self.assertEqual(r["tools"], ["stoich"])

if __name__ == "__main__":
    unittest.main()
