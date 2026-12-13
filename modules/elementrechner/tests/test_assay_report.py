"""Content determination (labcalc.assay) in the module: values, report, uncertainty, errors and the hand-over of the titre."""
import base64
import copy
import json
import math
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT.parents[1] / "sdk" / "python"), str(ROOT), str(Path(__file__).resolve().parent)]

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import labbundle  # noqa: E402

from elementrechner import analysis as AN  # noqa: E402
from elementrechner import bundle as B  # noqa: E402
from elementrechner import uncert as UC  # noqa: E402

RAW_TEX = re.compile(r"[°²³µ₀-₉⁰-⁹⁻⁺]|(?<!\\)%")
IODOMETRY = "Cu^2+ + I^- -> CuI + I2\nI2 + S2O3^2- -> I^- + S4O6^2-"
CU = {"analyte": "Cu", "titrant": "Na2S2O3", "equations": IODOMETRY, "c": "0,1", "titer": "0,995", "blank": "0,05", "V_stock": "250", "V_aliquot": "25",
      "m_sample": "2,5", "reference": "75", "reagents": [{"species": "KI", "value": "2", "unit": "g"}],
      "runs": [{"V": "29,5"}, {"V": "29,6"}, {"V": "29,55"}, {"V": "31", "off": True}]}
NI = {"kind": "gravimetry", "analyte": "Ni", "form": "Ni(C4H7N2O2)2", "m_sample": "2,5", "V_stock": "250", "V_aliquot": "25",
      "runs": [{"tare": "25,0", "gross": "25,3082 25,3081"}, {"tare": "24,0", "gross": "24,3090"}, {"tare": "24,0", "gross": "24,3085"}]}
KIO3 = {"kind": "standard", "analyte": "KIO3", "titrant": "Na2S2O3", "equations": "IO3^- + I^- + H^+ -> I2 + H2O; I2 + S2O3^2- -> I^- + S4O6^2-", "c": "0,1",
        "purity": "99,8", "runs": [{"V": "28,1", "m": "0,1"}, {"V": "33,65", "m": "0,12"}]}
NH3 = {"method": "back", "name": "Ammoniak im Dünger", "analyte": "NH3", "excess": "H2SO4", "titrant": "NaOH", "equations": "NH3 + H2SO4 -> (NH4)2SO4",
       "equations_back": "H2SO4 + NaOH -> Na2SO4 + H2O", "c_excess": "0,05", "V_excess": "50", "c": "0,1", "V_sample": "20", "runs": [{"V": "20"}]}
BAD = {"analyte": "Fe", "titrant": "KMnO4", "equations": "MnO4^- + Fe -> Mn", "c": "1", "runs": [{"V": "1"}]}
SPECS = {"method": "gum", "specs": {"a.0.V": {"parts": [{"kind": "limits", "a": 0.05}]}, "a.1.m_F": {"parts": [{"kind": "u", "u": 0.0001}]}}}
STATE = {"assay": [CU, NI, KIO3, NH3], "unc": SPECS}

# Every value the page shows with a key of its own (index.html, ayHtml): clicking it opens the equation of the same key.
PAGE_KEYS = ("mittel ki anzahl verhaeltnis s rsd grubbs grubbs-krit dixon dixon-krit 1-n 1-m 1-w 3-w").split()


def build(state, lang="de", **extra):
    return B.build({"state": copy.deepcopy(state), **extra}, lang)


def values(d):
    return {v["key"]: v for i in d["items"] if i["kind"] == "values" for v in i["values"]}


def tex(d):
    return {k: base64.b64decode(v).decode("utf-8") for k, v in d["files"].items() if k.endswith(".tex")}


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FOLIO_STRICT_IDS"] = "1"
        cls.d = {lang: build(STATE, lang) for lang in ("de", "en")}

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("FOLIO_STRICT_IDS", None)

    def test_every_value_says_where_it_comes_from(self):
        for lang, d in self.d.items():
            vals = list(next(i["values"] for i in d["items"] if i["kind"] == "values"))
            gaps = labbundle.disclosure_gaps(vals)
            with self.subTest(lang=lang):
                self.assertEqual((gaps["no_values"], gaps["no_equation"]), ([], []))
                self.assertEqual(len({v["key"] for v in vals}), len(vals))

    def test_values_by_hand(self):
        """w = 0.995 · 0.1 · (V − 0.05) mL · 10 · 63.546 g/mol / 2.5 g; F = 58.693 / 288.917."""
        v = values(self.d["de"])
        for i, V in enumerate((29.5, 29.6, 29.55, 31.0), 1):
            self.assertAlmostEqual(v[f"gehalt-cu-{i}-w"]["num"], 0.995 * 0.1 * (V - 0.05) * 10 * 63.546 / 1000 / 2.5 * 100, places=6)
        self.assertAlmostEqual(v["gehalt-cu-mittel"]["num"], 0.995 * 0.1 * 29.5 * 10 * 63.546 / 1000 / 2.5 * 100, places=6)     # ohne Nr. 4
        self.assertAlmostEqual(v["gehalt-ni-faktor"]["num"], 58.693 / 288.917, places=5)
        self.assertAlmostEqual(v["gehalt-ni-1-w"]["num"], 0.3081 * 10 * 58.693 / 288.917 / 2.5 * 100, places=3)                # letzte Wägung
        self.assertAlmostEqual(v["gehalt-kio3-1-c"]["num"], 6 * 100 * 0.998 / 213.995 / 28.1, places=6)
        self.assertAlmostEqual(v["gehalt-nh3-mittel"]["num"], 0.15, places=9)
        self.assertAlmostEqual(v["gehalt-cu-wiederfindung"]["num"], v["gehalt-cu-mittel"]["num"] / 75 * 100, places=9)
        self.assertAlmostEqual(v["gehalt-summe"]["num"] + v["gehalt-rest"]["num"], 100, places=9)

    def test_the_page_names_the_same_values(self):
        v = values(self.d["en"])
        for k in PAGE_KEYS:
            for who in ("cu", "ni"):
                self.assertIn(f"gehalt-{who}-{k}", v)
        for k in ("cu-1-v", "cu-t", "cu-t-krit", "cu-abweichung", "cu-reagenz-ki-n", "cu-reagenz-ki-bedarf", "cu-reagenz-ki-faktor", "ni-1-auswaage", "kio3-titer",
                  "nh3-verhaeltnis-rueck", "nh3-1-beta"):
            self.assertIn("gehalt-" + k, v)

    def test_text_and_tables(self):
        want = {"de": ("Ausreissertest", "Wiederfindung"), "en": ("Outlier test", "recovery", "not checked against the publication")}
        for lang, d in self.d.items():
            files = {k: t for k, t in tex(d).items() if "gehalt" in k}
            self.assertGreaterEqual(len(files), 8)
            every = "\n".join(files.values())
            with self.subTest(lang=lang):
                for name, t in files.items():
                    t.encode("latin-1")
                    self.assertIsNone(RAW_TEX.search(t), f"{name}: {RAW_TEX.search(t)}")
                    self.assertEqual(t.count("{"), t.count("}"), name)
                    self.assertEqual(len(re.findall(r"(?<!\\)\$", t)) % 2, 0, name)
                    self.assertNotIn("$$", t, name)
                for w in want[lang]:
                    self.assertIn(w.lower(), every.lower())
        self.assertIn(r"2\,\mathrm{CuI} + \mathrm{I_{2}}", tex(self.d["de"])["text-gehalt-cu.tex"])
        self.assertTrue(any("Ammoniak im Dünger" in str(i.get("title")) for i in self.d["de"]["items"]))

    def test_a_failing_determination_leaves_the_others(self):
        for lang, word in (("de", "kommt nur links vor"), ("en", "occurs only on the left")):
            d = build({"assay": [CU, BAD]}, lang)
            self.assertIn("gehalt-cu-mittel", values(d))
            self.assertFalse([k for k in values(d) if k.startswith("gehalt-fe")])
            note = [x for x in d.get("warnings") or [] if x.get("where") in ("not calculated", "nicht berechnet")]
            self.assertTrue(note and word in note[0]["msg"], (lang, d.get("warnings")))

    def test_switches(self):
        kinds = {i["kind"] for i in build({"assay": [CU]}, include={"tables": False, "data": False})["items"]}
        self.assertFalse(kinds & {"table", "data"})
        self.assertIn("text", kinds)

    def test_names_digits_and_verdicts(self):
        """Two weighings that disagree: the report names the runs, prints the inputs as typed and says how little two runs show."""
        item = {"kind": "gravimetry", "analyte": "Ni", "form": "Ni(C4H7N2O2)2", "equations": "Ni^2+ + C4H8N2O2 -> Ni(C4H7N2O2)2 + H^+", "m_sample": "2,4",
                "V_stock": "200", "V_aliquot": "20", "reference": "30", "reagents": [{"species": "C4H8N2O2", "value": "3", "unit": "mmol"}],
                "runs": [{"name": "T1", "tare": "30,11", "gross": "30,512"}, {"name": "T2", "tare": "31,25", "gross": "31,850"}]}
        for lang, words in (("de", ("{,}4$", "Bestimmung T2: gefunden ist mehr Ni", "erkennbar", "streuen stark", "Für den Sollwert")),
                            ("en", (".4$", "Run T2: more Ni", "would be detected", "scatter widely", "The reference value needs"))):
            d = build({"assay": [item]}, lang)
            t, f = tex(d), next(v for k, v in tex(d).items() if k.startswith("text-gehalt-ni"))
            for w in words:
                self.assertIn(w, f)
            self.assertNotIn("2{,}4000", f)
            table = next(v for k, v in t.items() if "messwerte" in k)
            for w in ("T1", "T2", "30{,}11$" if lang == "de" else "30.11$", "30{,}512$" if lang == "de" else "30.512$", "0{,}402$" if lang == "de" else "0.402$"):
                self.assertIn(w, table)
            v = values(d)
            self.assertAlmostEqual(v["gehalt-ni-reagenz-c4h8n2o2-bedarf-soll"]["num"], 2 * 10 * 30 * 2.4 / 58.693 / 10, places=9)
            self.assertAlmostEqual(v["gehalt-ni-reagenz-c4h8n2o2-faktor-soll"]["num"], 3 / (2 * 10 * 30 * 2.4 / 58.693 / 10), places=9)
            self.assertEqual(v["gehalt-ni-streuung-grenze"]["num"], 2)
            gaps = labbundle.disclosure_gaps(list(v.values()))
            self.assertEqual((gaps["no_values"], gaps["no_equation"]), ([], []), lang)

    def test_tool_filter(self):
        ids = {i.get("id") for i in build({**STATE, "equation": "Zn + Cu^2+ -> Zn^2+ + Cu", "tools": ["ph"]})["items"]}
        self.assertFalse([i for i in ids if i and i.startswith("gehalt")])
        ids = {i.get("id") for i in build({**STATE, "tools": ["gehalt"]})["items"]}
        self.assertTrue([i for i in ids if i and i.startswith("gehalt")])

    def test_two_determinations_of_one_analyte_keep_their_own_keys(self):
        v = values(build({"assay": [CU, {**CU, "c": "0,2"}]}))
        means = [x for k, x in v.items() if k.startswith("gehalt-cu") and k.endswith("-mittel")]
        self.assertEqual(len(means), 2)
        self.assertAlmostEqual(means[1]["num"] / means[0]["num"], 2, places=9)


class Errors(unittest.TestCase):
    def test_messages_in_both_languages(self):
        for item in (BAD, {**CU, "runs": [{"V": "-1"}]}, {**CU, "c": "0"}, {**CU, "V_aliquot": "0"}, {**NI, "runs": [{"tare": "25", "gross": "24"}]}, {**CU, "analyte": "Xx"}, {**CU, "runs": []}):
            de, en = (AN.assay_call({"list": [copy.deepcopy(item)], "lang": x})["items"][0] for x in ("de", "en"))
            with self.subTest(item=item):
                self.assertTrue(de.get("error"))
                self.assertTrue(en.get("error"))
                self.assertNotEqual(de["error"], en["error"])
                self.assertNotRegex(en["error"], r"[äöüß]|\b(nicht|muss|kommt|fehlt|eine?)\b")

    def test_nothing_entered(self):
        r = AN.run({"assay": []})
        self.assertFalse((r.get("assay") or {}).get("items"))


class Uncertainty(unittest.TestCase):
    def test_against_a_budget_by_hand(self):
        """Nickel: u(m) of two weighings and the scatter of three runs; M and the volumes carry no stated uncertainty."""
        item = {**NI, "runs": [{"tare": "25,0", "gross": "25,3081"}, {"tare": "24,0", "gross": "24,3090"}, {"tare": "24,0", "gross": "24,3085"}]}
        r = AN.run({"assay": [item], "unc": {"method": "gum", "specs": {"a.0.m_F": {"parts": [{"kind": "u", "u": 0.0001}]}}}})
        res = r["assay"]["unc"]["results"][0]
        self.assertIsNone(res.get("error"))
        it, m = r["assay"]["items"][0], (0.3081 + 0.3090 + 0.3085) / 3
        rep = it["stats"]["s"] / it["stats"]["mean"] / math.sqrt(3)
        hand = it["mean"] * math.hypot(math.sqrt(2) * 0.0001 / m, rep)
        self.assertAlmostEqual(res["u"] / hand, 1, delta=0.01)                                 # Rest: Unsicherheit der molaren Massen

    def test_each_weighing_has_its_own_uncertainty(self):
        item = {**NI, "runs": [{"tare": "25,0", "gross": "25,3081"}]}
        u = lambda **sp: AN.run({"assay": [item], "unc": {"method": "gum", "specs": {f"a.0.{k}": {"parts": [{"kind": "u", "u": x}]} for k, x in sp.items()}}}
                                )["assay"]["unc"]["results"][0]                                  # noqa: E731
        y = AN.run({"assay": [item]})["assay"]["items"][0]["mean"]
        self.assertAlmostEqual(u(m_t=0.003, m_g=0.0004)["u"] / (y * math.hypot(0.003, 0.0004) / 0.3081), 1, delta=0.001)
        self.assertAlmostEqual(u(m_F=0.0004)["u"], u(m_t=0.0004, m_g=0.0004)["u"], places=12)      # entry of 0.24.0: both weighings
        self.assertAlmostEqual(u(m_F=0.0004, m_t=0.003)["u"], u(m_t=0.003, m_g=0.0004)["u"], places=12)

    def test_all_methods_agree(self):
        c = UC.compare("assay", {"list": [copy.deepcopy(CU)], "unc": {"method": "gum", "specs": {"a.0.V": SPECS["specs"]["a.0.V"]}}}, "assay-1")
        us = [x["u"] for x in c.values() if isinstance(x, dict) and x.get("u")]
        self.assertGreaterEqual(len(us), 2)
        self.assertLess(max(us) / min(us), 1.25)

    def test_no_budget_without_a_stated_uncertainty(self):
        self.assertFalse(((AN.run({"assay": [copy.deepcopy(CU)]})["assay"].get("unc") or {}).get("results")))


class ReagentUncertainty(unittest.TestCase):
    """Chloride as AgCl, 1 mmol Ag+ in two doses: run A holds more than the reagent can give, by 12 % or by 0.5 %."""
    SPECS = {"a.0.r0.v": {"parts": [{"kind": "doses", "n": 2, "a": 0.02, "label": "2 × 10"}]}, "a.0.r0.c": {"parts": [{"kind": "limits", "a": 0.0005}], "note": "Annahme"},
             "a.0.m_g": {"parts": [{"kind": "limits", "a": 0.001}]}, "a.0.V_a": {"parts": [{"kind": "limits", "a": 0.03}]}}

    def state(self, gross, specs=None):
        q = {"kind": "gravimetry", "analyte": "Cl", "form": "AgCl", "equations": "Ag^+ + Cl^- -> AgCl", "m_sample": "0,5", "V_stock": "100", "V_aliquot": "20",
             "reagents": [{"species": "Ag^+", "value": "20", "unit": "mL", "c": "0,05"}], "runs": [{"name": "A", "tare": "20,000", "gross": gross}, {"name": "B", "tare": "20,000", "gross": "20,130"}]}
        return {"assay": [q], "unc": {"method": "gum", "specs": self.SPECS if specs is None else specs}}

    def test_against_a_budget_by_hand(self):
        r = AN.run(self.state("20,160"))["assay"]
        k = next(x for x in r["unc"]["results"] if x["name"] == "assay-1-reagenz-1")
        it = r["items"][0]
        self.assertAlmostEqual(k["value"], 1.0 / (0.160 / it["M_F"] * 1000), places=9)
        rel = math.sqrt((0.04 / 20) ** 2 + (0.0005 / 0.05) ** 2 + (0.001 / 0.160) ** 2) / math.sqrt(3)   # the aliquot cancels: both amounts are in it
        self.assertAlmostEqual(k["u"] / (k["value"] * rel), 1, delta=0.001)
        self.assertEqual(len(k["input_notes"]), 2)
        self.assertAlmostEqual(it["reagents"][0]["m_can"], 1e-3 * it["M_F"], places=12)                     # heaviest precipitate: 1 mmol AgCl

    def test_verdict_with_the_uncertainty(self):
        for gross, level, has in (("20,160", "err", "auch mit der Messunsicherheit"), ("20,144", "warn", "nicht gesichert")):
            it = AN.run(self.state(gross))["assay"]["items"][0]
            c = [x for x in it["checks"] if "reagent" in x]
            self.assertEqual([(x["level"], has in x["text"]) for x in c], [(level, True)], gross)
            self.assertEqual((it["reagents"][0]["sure"], it["reagents"][0]["open"]), ((["A"], []) if level == "err" else ([], ["A"])))
        bare = AN.run(self.state("20,144", {"a.0.V_a": self.SPECS["a.0.V_a"]}))["assay"]                        # no ± at the reagent: as before
        self.assertEqual([x["level"] for x in bare["items"][0]["checks"] if "reagent" in x], ["err"])
        self.assertEqual([x["name"] for x in bare["unc"]["results"]], ["assay-1"])

    def test_values_and_report(self):
        for lang in ("de", "en"):
            d = build(self.state("20,160"), lang)
            v, t = values(d), tex(d)
            for key in ("umsetzbar", "auswaage-max"):
                self.assertTrue(any(k.endswith(key) for k in v), key)
            self.assertIn("unc-assay-1-reagenz-1-pm", v)
            gaps = labbundle.disclosure_gaps(list(v.values()))
            self.assertEqual((gaps["no_values"], gaps["no_equation"]), ([], []), lang)
            everything = "\n".join(t.values())
            self.assertIn("Annahme", everything)
            self.assertIn("Dosierungen je" if lang == "de" else "2 doses, each", everything)
            self.assertEqual(RAW_TEX.findall("\n".join(x for k, x in t.items() if k.startswith("text-"))), [])

    def test_all_methods(self):
        st = self.state("20,160")
        c = UC.compare("assay", {"list": st["assay"], "unc": st["unc"]}, "assay-1-reagenz-1")
        self.assertEqual({m for m, x in c.items() if isinstance(x, dict) and not x.get("error")}, {"gum", "mc", "gauss", "worst"})


class WholeAnalysis(unittest.TestCase):
    """An alloy from dissolving to the sum of the contents, in one worksheet: redox, masking, titration and gravimetry."""

    def test_one_report(self):
        one = {**KIO3, "runs": [{"V": "28,1", "m": "0,1"}, {"V": "28,1", "m": "0,1"}]}
        st = {"equation": "Cu + NO3^- + H^+ -> Cu^2+ + NO2 + H2O",
              "speciation": {"mode": "multi", "metals": "0,01 M Cu2+; 0,005 M Ni2+", "ligands": "0,1 M tartrate; 0,02 M DMG", "I": "0,1", "pH_at": "8"},
              "redox": {}, **copy.deepcopy(STATE), "assay": [CU, NI, one]}
        for lang in ("de", "en"):
            d = build(st, lang)
            v = values(d)
            for k in ("gehalt-cu-mittel", "gehalt-ni-mittel", "gehalt-kio3-titer", "gehalt-summe"):
                self.assertIn(k, v)
            gaps = labbundle.disclosure_gaps(list(v.values()))
            self.assertEqual((gaps["no_values"], gaps["no_equation"]), ([], []), lang)
            t = tex(d)
            self.assertIn("m_\\mathrm{P} = 2", t["text-gehalt-cu.tex"])
            self.assertIn("$m = 0", t["text-gehalt-kio3.tex"])                # gleiche Einwaagen stehen im Text
            self.assertTrue(any(k.startswith("text-speziation") for k in t) or not any(k.startswith("spm-") for k in v))


class TitrationOutliers(unittest.TestCase):
    """The end volumes of a titration run through the same outlier test as the content determination."""
    STATE = {"titration": {"mode": "known", "sample": "HCl", "titrant": "NaOH", "c": 0.1, "V0": 25, "Va": 10, "ends": "10; 10.1; 10.05; 14", "indicator": "phenolphthalein"}}

    def test_flagged_and_still_counted(self):
        for lang, word in (("de", "Ausreissertest"), ("en", "Outlier test")):
            d = build(self.STATE, lang)
            v = values(d)
            self.assertGreater(v["ti-probe-endpunkte-grubbs"]["num"], v["ti-probe-endpunkte-grubbs-krit"]["num"])
            self.assertGreater(v["ti-probe-endpunkte-dixon"]["num"], v["ti-probe-endpunkte-dixon-krit"]["num"])
            cs = [v[f"ti-probe-ep{i}-c"]["num"] for i in range(1, 5)]
            self.assertAlmostEqual(v["ti-probe-endpunkte-mittel"]["num"], sum(cs) / 4, places=12)
            self.assertIn(word, tex(d)["text-titration.tex"])
            gaps = labbundle.disclosure_gaps(list(v.values()))
            self.assertEqual((gaps["no_values"], gaps["no_equation"]), ([], []), lang)


if __name__ == "__main__":
    unittest.main()
