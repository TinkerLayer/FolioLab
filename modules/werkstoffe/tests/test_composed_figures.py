"""Abbildungen des Berichts: Teile wählen und zwei Abbildungen als Vektorgrafik verbinden."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from werk import bundle as B  # noqa: E402
from werk import tools as T  # noqa: E402

WEIBULL = {"tool": "weibull", "req": {"values": [312, 335, 351, 362, 371, 380, 392, 405, 418, 440], "method": "lsq", "boot": False}}
FATIGUE = {"tool": "ermuedung", "req": {"rows": [{"sa": 400, "N": 1e4}, {"sa": 350, "N": 5e4}, {"sa": 300, "N": 2e5}, {"sa": 260, "N": 1e6}],
                                        "N_target": 1e6, "mat": {"Rm": 800, "Re": 600}, "Se": 200,
                                        "series": [-2, 1, -3, 5, -1, 3, -4, 4, -2]}}


def build(section, styles=None, lang="de"):
    req = {"sections": [section], "lang": lang, "slug": "teile"}
    if styles:
        req["styles"] = styles
    return B.build(req, T.Ctx(), {})


def figure(bundle, part):
    return next(i for i in bundle["items"] if i.get("kind") == "figure" and any(p["id"] == part for p in i.get("parts") or []))


class PhaseValueKeysTest(unittest.TestCase):
    """Jede Phase eines Zweiphasenfelds hat ihren eigenen Wert; ältere Berichte kompilieren weiter."""

    def test_keys_are_unique_in_every_two_phase_field(self):
        from werk import phasediag as P
        fields = 0
        for row in P.systems("de"):
            try:
                s = P.system(row["id"])
            except P.DiagramError:
                continue
            for r in s.get("regions") or []:
                if len(r.get("phases") or []) == 2:
                    fields += 1
                    keys, _ = B.phase_keys(list(r["phases"]))
                    self.assertEqual(len(set(keys)), 2, (row["id"], r["phases"]))
        self.assertGreater(fields, 100)

    def test_keys(self):
        self.assertEqual(B.phase_keys(["α", "β"]), (["alpha", "beta"], ["result", "result"]))
        self.assertEqual(B.phase_keys(["L", "α₂"])[0], ["l", "alpha-2"])
        self.assertEqual(B.phase_keys(["(Al)", "(Al)′"])[0], ["al-phase", "al-prime"])
        self.assertEqual(B.phase_keys(["Fe₃C", "Graphit"])[0], ["fe3c", "graphit"])     # eindeutige Namen bleiben

    def test_two_phases_print_their_own_value_and_old_key_still_works(self):
        import base64
        import re
        b = build({"tool": "phasen", "req": {"system": "pb-sn", "x": 40, "T": 150, "lang": "de"}})
        vals = {v["key"]: v for i in b["items"] if i.get("kind") == "values" for v in i["values"]}
        fr = {k: v for k, v in vals.items() if "-frac-" in k}
        self.assertEqual(len(fr), 2)
        self.assertEqual(len({v["text"] for v in fr.values()}), 2)
        self.assertFalse(any(k.endswith("-frac-result") for k in vals))                  # nicht mehr zur Auswahl
        tex = base64.b64decode(b["files"]["values.tex"]).decode("utf-8")
        old = re.search(r"\\labset\{[^}]*\}\{([^}]*-frac-result)\}\{(.*)\}% older key of (\S+)", tex)
        self.assertIsNotNone(old)
        self.assertTrue(old.group(2).startswith(vals[old.group(3)]["latex"]))            # druckt weiter die letzte Phase
        self.assertIn("\\PackageWarning{folio-lab}", old.group(2))


class ComposedFiguresTest(unittest.TestCase):
    def test_default_off_part_joins_figure_and_caption_only_when_chosen(self):
        words = "Ausfallwahrscheinlichkeit"
        plain = figure(build(WEIBULL), "quantile")
        self.assertNotIn(words, plain["caption"])
        chosen = build(WEIBULL, {plain["id"]: {"parts": {"quantile": {"hidden": False}}}})
        self.assertIn(words, figure(chosen, "quantile")["caption"])
        self.assertNotEqual(chosen["files"][plain["preview"]], build(WEIBULL)["files"][plain["preview"]])

    def test_two_figures_join_as_vector_graphics(self):
        plain = build(FATIGUE)
        first, second = figure(plain, "bruch"), figure(plain, "m.goodman")
        joined = build(FATIGUE, {first["id"]: {"combine": {"figure": second["id"]}}})
        item = next(i for i in joined["items"] if i.get("id") == first["id"])
        self.assertNotEqual(joined["files"][first["file"]], plain["files"][first["file"]])
        self.assertFalse([n for n in (item.get("style") or {}).get("notes") or [] if "dpi" in n])


if __name__ == "__main__":
    unittest.main()
