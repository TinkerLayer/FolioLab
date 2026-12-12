"""Speciation with several metal ions, ligands and precipitates (labcalc.equilibria) in the report, the values and the data."""
import base64
import copy
import csv
import io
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
import labstyle  # noqa: E402

from elementrechner import analysis as AN  # noqa: E402
from elementrechner import bundle as B  # noqa: E402
from elementrechner import catalogue as CT  # noqa: E402
from laboptional import skip_unless  # noqa: E402

STATE = {"speciation": {"mode": "multi", "metals": "0,01 M Cu2+; 0,005 M Ni2+", "ligands": "0,1 M tartrate; 0,02 M DMG", "I": "0,1", "pH_at": "8"}}
CHARGE = {"speciation": {"mode": "multi", "metals": "0,01 M Zn2+; 0,01 M Mg2+", "c_base": "0,015", "ligands": "0,05 M NH3", "own": "Zn2+ | | 1 0 -2 | -12 | s"}}
RAW_TEX = re.compile(r"[°²³µ₀-₉⁰-⁹⁻⁺]|(?<!\\)%")


def files(d, ext=".tex"):
    return {k: base64.b64decode(v).decode("utf-8") for k, v in d["files"].items() if k.endswith(ext)}


class Names(unittest.TestCase):
    def test_species_in_math_mode(self):
        for name, tex in (("Cu₂(OH)₂", r"\mathrm{Cu_{2}(OH)_{2}}"), ("Cu2+", r"\mathrm{Cu^{2+}}"), ("Cl-", r"\mathrm{Cl^{-}}"), ("SO4^2-", r"\mathrm{SO_{4}^{2-}}"),
                          ("Cu₂H₋₁(tartrate)₂", r"\mathrm{Cu_{2}H_{-1}(tartrate)_{2}}"), ("Fe₂O₃", r"\mathrm{Fe_{2}O_{3}}"), ("NO3-", r"\mathrm{NO_{3}^{-}}"), ("SO42-", r"\mathrm{SO_{4}^{2-}}"), ("Na+", r"\mathrm{Na^{+}}")):
            self.assertEqual(CT.sp_math(name), tex)
        self.assertNotEqual(CT.sp_key("CuH₂(L)"), CT.sp_key("CuH₋₂(L)"))

    def test_definitions(self):
        self.assertEqual(B._def_tex("[M₂(H-₁L)L]/[M₂(H-₁L)₂][H]"), r"$\mathrm{[M_{2}(H_{-1}L)L]/[M_{2}(H_{-1}L)_{2}][H]}$")
        self.assertEqual(B._def_tex("[M][L]²/[ML₂(s)]"), r"$\mathrm{[M][L]^{2}/[ML_{2}(s)]}$")


@skip_unless('srd46')
class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FOLIO_STRICT_IDS"] = "1"
        cls.builds = {(n, lang): B.build({"state": copy.deepcopy(st)}, lang) for n, st in (("mask", STATE), ("charge", CHARGE)) for lang in ("de", "en")}

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("FOLIO_STRICT_IDS", None)

    def values(self, case, lang="de"):
        return {v["key"]: v for i in self.builds[(case, lang)]["items"] if i["kind"] == "values" for v in i["values"]}

    def test_every_value_says_where_it_comes_from(self):
        for (case, lang), d in self.builds.items():
            vals = next(i["values"] for i in d["items"] if i["kind"] == "values")
            gaps = labbundle.disclosure_gaps(vals)
            with self.subTest(case=case, lang=lang):
                self.assertEqual((gaps["no_values"], gaps["no_equation"]), ([], []))
                self.assertEqual(len({v["key"] for v in vals}), len(vals))

    def test_values(self):
        v = self.values("mask")
        for k in ("spm-Cu2-geloest", "spm-Cu2-maskierung", "spm-Cu2-beginn-ohne", "spm-Ni2-beginn", "spm-Ni2-gefaellt-anteil", "spm-n-NiDMG2", "spm-si-CuOH2",
                  "spm-fenster-Ni2-Cu2-von", "spm-fenster-Ni2-Cu2-bis", "spm-kond-Cutartrate", "spm-lgb-Cu2tartrate2", "spm-lgb-NiDMG2-s", "spm-base", "spm-pkw"):
            self.assertIn(k, v)
        self.assertNotIn("spm-Cu2-beginn", v)                                # bleibt maskiert
        self.assertGreater(v["spm-Ni2-gefaellt-anteil"]["num"], 99.9)
        self.assertIn("Ende des gerechneten Bereichs", v["spm-fenster-Ni2-Cu2-bis"]["label"])
        self.assertEqual(v["spm-ph"].get("kind"), "input")
        c = self.values("charge")
        self.assertIn("z_j c_j", c["spm-ph"]["eq"])
        self.assertEqual(c["spm-lgb-ZnOH2-s"]["kind"], "input")

    def test_text_tables_and_files(self):
        for (case, lang), d in self.builds.items():
            tex = files(d)
            with self.subTest(case=case, lang=lang):
                for name, t in tex.items():
                    if "speziation" in name:
                        t.encode("latin-1")
                        self.assertIsNone(RAW_TEX.search(t), f"{name}: {RAW_TEX.search(t)}")
                        self.assertEqual(t.count("{"), t.count("}"), name)
                self.assertIn("Redox", tex["text-speziation.tex"])
                kinds = {(i["kind"], i.get("id")) for i in d["items"]}
                for k in (("table", "speziation-ergebnis"), ("table", "speziation-konstanten-liganden"), ("figure", "speziation-faellung"), ("data", "speziation-faellung-daten")):
                    self.assertIn(k, kinds)
        self.assertIn("Ladungsbilanz", files(self.builds[("charge", "de")])["text-speziation.tex"])
        self.assertIn("end of the calculated range", files(self.builds[("mask", "en")])["text-speziation.tex"])

    def test_figures_have_their_data(self):
        for (case, lang), d in self.builds.items():
            figs = [i["id"] for i in d["items"] if i["kind"] == "figure" and i["id"].startswith("speziation")]
            data = {i["id"]: i for i in d["items"] if i["kind"] == "data"}
            self.assertEqual(len(figs), 3)
            for f in figs:
                it = data[f + "-daten"]
                rows = list(csv.reader(io.StringIO(base64.b64decode(d["files"][it["file"]]).decode("utf-8"))))
                with self.subTest(case=case, lang=lang, figure=f):
                    self.assertEqual(rows[0], it["columns"])
                    self.assertEqual(len(rows), 142)
                    self.assertEqual(set(it["labels"]), set(it["columns"]))
                    for lab in it["labels"].values():
                        self.assertIsNone(RAW_TEX.search(lab), lab)
                    if f != "speziation-faellung":                            # alle Anteile eines Metalls geben 1
                        for r in rows[1:]:
                            self.assertAlmostEqual(sum(float(x or 0) for x in r[1:]), 1.0, places=4)

    def test_figures_with_every_part(self):
        import matplotlib.pyplot as plt
        for st in (STATE, CHARGE):
            r = AN.speciation_call(st["speciation"])
            mts = ["$" + CT.sp_math(m["name"]) + "$" for m in r["metals"]]
            for lang in ("de", "en"):
                P = B._EQ_T[lang]
                every = {"ph", "beginn", "fenster", "ohne"} | {f"m.{CT.slug_n(m['name'])}" for m in r["metals"]}
                draws = [B._eq_solid_figure(P, lang, r, mts)]
                for i, m in enumerate(mts):
                    big = [(e, ys) for e, ys in B._eq_series(r, i) if max(ys) >= 0.01]
                    every |= {B._eq_part(e) for e, _ in big}
                    draws.append(B._eq_metal_figure(P, lang, r, i, big, m))
                for draw in draws:
                    fig = draw(show=every)
                    labstyle.clear_legends(fig)
                    labstyle.legends_below(fig)
                    labstyle.fit_texts(fig)
                    self.assertEqual(labstyle.layout_faults(fig), [])
                    plt.close(fig)

    def test_switches(self):
        d = B.build({"state": copy.deepcopy(STATE), "include": {"tables": False, "data": False}}, "de")
        kinds = {i["kind"] for i in d["items"]}
        self.assertFalse(kinds & {"table", "data"})
        self.assertIn("figure", kinds)

    def test_the_old_state_still_means_one_metal_and_one_ligand(self):
        r = AN.speciation_call({"metal": "Cu2+", "ligand": "NH3", "c_M": "0,001", "c_L": "0,1"})
        self.assertIn("betas", r)
        self.assertNotIn("mode", r)

    def test_an_error_is_reported(self):
        a = AN.run({"speciation": {"mode": "multi", "metals": "0,01 M Cl-"}})
        self.assertIn("positiver Ladung", str(a.get("errors")))


if __name__ == "__main__":
    unittest.main()