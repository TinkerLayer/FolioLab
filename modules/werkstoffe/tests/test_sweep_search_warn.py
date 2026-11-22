"""Search over properties, methods and statements in both languages; report warnings instead of silent drops."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from werk import bundle as B  # noqa: E402
from werk import finder as F  # noqa: E402
from werk import tools as T  # noqa: E402


def top(q, lang="de", kinds=None, k=None):
    g = F.search(q, lang, 60, kinds)["groups"]
    items = [i for x in g for i in x["items"]]
    items.sort(key=lambda i: -i["score"])
    return items if k is None else items[:k]


class SearchTest(unittest.TestCase):
    def test_quantity_names_find_the_property_in_both_languages(self):
        # Streckgrenze, Rp0,2 and yield strength all name the yield-strength property Rp
        for q in ("Streckgrenze", "Rp0,2", "yield strength", "Yield stress", "streckgrenze"):
            for lang in ("de", "en"):
                items = top(q, lang, k=4)
                self.assertTrue(any(i["act"].get("prop") == "Rp" for i in items), (q, lang, [i["id"] for i in items]))
        for q, p in (("Poisson", "nu"), ("Querkontraktion", "nu"), ("Wärmeleitfähigkeit", "lambda"),
                     ("thermal conductivity", "lambda"), ("Glasübergang", "Tg"), ("Bruchzähigkeit", "KIc"),
                     ("Zugfestigkeit", "Rm"), ("E-Modul", "E")):
            for lang in ("de", "en"):
                items = top(q, lang, k=4)
                self.assertTrue(any(i["act"].get("prop") == p for i in items), (q, lang, [i["id"] for i in items]))

    def test_property_opens_selection_with_the_axis(self):
        it = [i for i in top("Streckgrenze") if i["kind"] == "prop"][0]
        self.assertEqual(it["act"], {"tool": "auswahl", "prop": "Rp"})

    def test_method_names_find_their_tool_and_view(self):
        want = {"Scherrer": "xrd", "Williamson-Hall": "xrd", "Nelson-Riley": "xrd", "Basquin": "ermuedung",
                "Goodman": "ermuedung", "Morrow": "ermuedung", "Rainflow": "ermuedung", "Tafel": "korrosion",
                "Larson-Miller": "kriechen", "Norton": "kriechen", "Hall-Petch": "haerte", "Hollomon-Jaffe": "stahl",
                "Tsai-Wu": "laminat", "Weibull": "weibull", "E399": "bruch", "Hebelgesetz": "phasen", "lever rule": "phasen"}
        for q, tool in want.items():
            items = top(q, "de", kinds=["tool"], k=6) or []
            self.assertTrue(any(i["act"].get("tool") == tool for i in items), (q, [i["id"] for i in items]))
            items = top(q, "en", kinds=["entry"], k=8)
            self.assertTrue(any(i["act"]["entry"].split("#")[0] == "tool:" + tool for i in items), (q, [i["id"] for i in items]))

    def test_statement_hits_open_the_right_entry(self):
        items = top("Streckgrenze", "de", kinds=["entry"], k=5)
        self.assertTrue(items)
        for i in items:
            self.assertTrue(i["act"]["entry"].startswith("material:"), i)
            self.assertIn(".", i["act"]["statement"])
        self.assertTrue(all("Streckgrenze" in i["title"] for i in items))

    def test_body_text_is_searched_in_the_other_language(self):
        # a German word that only occurs in the German text of the fatigue entry also finds it from the English UI
        items = top("Wöhlerlinie", "en", kinds=["entry"], k=5)
        self.assertTrue(any(i["act"]["entry"].startswith("tool:ermuedung") for i in items), [i["id"] for i in items])

    def test_one_letter_tokens_do_not_match_word_beginnings(self):
        # "E-Modul" must not rank Weibull first, "Fe-C" must rank Fe-C before Fe-Cr
        self.assertFalse(any("Weibull" in i["title"] for i in top("E-Modul", "de", k=8)))
        syst = [i["title"] for i in top("Fe-C", "de", kinds=["system"])]
        self.assertTrue(syst[0].startswith("Fe–C"), syst)
        self.assertLess(next(n for n, t in enumerate(syst) if t.startswith("Fe–C")), next(n for n, t in enumerate(syst) if t.startswith("Fe–Cr")))

    def test_exact_name_still_wins(self):
        self.assertEqual(top("Weibull", "de", k=1)[0]["title"], "Weibull")
        self.assertEqual(F.search("zzzzqq", "de")["n"], 0)

    def test_tool_route_accepts_prop_kind(self):
        r = T.run("finden", {"q": "Poisson", "lang": "en", "kinds": ["prop", "entry"], "limit": 5}, T.Ctx())
        self.assertEqual(r["groups"][0]["kind"], "prop")


class WarningTest(unittest.TestCase):
    REQ = {"sections": [{"tool": "kristall", "req": {"phase": "si", "hkl": [1, 1, 1], "uvw": [1, 1, 0], "hkl2": [1, 0, 0]}}], "lang": "de"}

    def test_clean_build_has_no_warnings(self):
        b = B.build(self.REQ, T.Ctx(), {})
        self.assertFalse(b.get("warnings"))
        self.assertTrue(any("zelle" in it["id"] for it in b["items"] if it["kind"] == "figure"))

    def test_failed_figure_is_reported(self):
        with mock.patch.object(B.CH, "fig_cell", side_effect=RuntimeError("kaputt")):
            b = B.build(self.REQ, T.Ctx(), {})
        warn = b.get("warnings") or []
        self.assertTrue(any("zelle" in w["msg"] and "kaputt" in w["msg"] for w in warn), warn)
        self.assertFalse(any("zelle" in it["id"] for it in b["items"] if it["kind"] == "figure"))   # no half figure


if __name__ == "__main__":
    unittest.main()
