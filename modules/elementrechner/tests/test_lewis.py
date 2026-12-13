"""Lewis-Formel des Moleküldesigners: Zählung, Anordnung, Bericht, Werte und Schnittstelle."""
import base64
import unittest

from elementrechner import bundle as B
from elementrechner import structure as ST
from test_molcard import ETHANOL, GLY_ZW, molfile

THIOSULFATE = molfile([("S", 0, 0, 0), ("O", -1, 0, -1), ("O", 0, 1, 0), ("O", 0, -1, 0), ("S", 1, 0, -1)],
                      [(1, 2, 1, 0), (1, 3, 2, 0), (1, 4, 2, 0), (1, 5, 1, 0)])
TRIIODIDE = molfile([("I", 0, 0, 0), ("I", 1, 0, -1), ("I", 2, 0, 0)], [(1, 2, 1, 0), (2, 3, 1, 0)])
NO2 = molfile([("N", 0, 0, 0), ("O", -.87, -.5, 0), ("O", .87, -.5, 0)], [(1, 2, 2, 0), (1, 3, 1, 0)])
BOROHYDRIDE = molfile([("B", 0, 0, -1)], [])
PERMANGANATE = molfile([("Mn", 0, 0, 0), ("O", -1, 0, -1), ("O", 1, 0, 0), ("O", 0, 1, 0), ("O", 0, -1, 0)],
                       [(1, 2, 1, 0), (1, 3, 2, 0), (1, 4, 2, 0), (1, 5, 2, 0)])
NACL = molfile([("Na", 0, 0, 1), ("Cl", 3, 0, -1)], [])


def layout(mf, h=None, **opt):
    return ST.lewis_layout(ST.lewis_count(mf, h), ST.lewis_options(opt))


class Count(unittest.TestCase):
    def test_counts(self):
        for mf, h, want in ((THIOSULFATE, None, (32, 6, 10, 0)), (TRIIODIDE, None, (22, 2, 9, 0)), (ETHANOL, None, (20, 8, 2, 0)),
                            (GLY_ZW, None, (30, 10, 5, 0)), (NO2, [0, 0, 0], (17, 3, 5, 1)), (BOROHYDRIDE, None, (8, 4, 0, 0)),
                            (PERMANGANATE, None, (32, 7, 9, 0))):
            c = ST.lewis_count(mf, h)
            got = (c["valence"], c["bonding_pairs"], c["lone_pairs"], c["unpaired"])
            self.assertEqual(got, want)
            self.assertEqual(got[0], 2 * (got[1] + got[2]) + got[3])            # alle Elektronen verteilt

    def test_wrong_h_list_falls_back(self):
        for bad in ([1], ["1", 2, 1], [9, 0, 0], "x", None):
            self.assertEqual(ST.lewis_count(ETHANOL, bad)["h"], [3, 2, 1])


class Layout(unittest.TestCase):
    def test_one_bracket_per_ion(self):
        self.assertEqual([b["t"] for b in layout(THIOSULFATE)["brackets"]], ["2−"])
        self.assertEqual(layout(THIOSULFATE)["charges"], [])
        g = layout(THIOSULFATE, charge="atoms")
        self.assertEqual((g["brackets"], [c["t"] for c in g["charges"]]), ([], ["−", "−"]))
        g = layout(THIOSULFATE, charge="both")
        self.assertEqual((len(g["brackets"]), len(g["charges"])), (1, 2))
        x0, y0, x1, y1 = g["brackets"][0]["box"]
        self.assertTrue(all(x0 + 0.15 < c["x"] < x1 - 0.15 and y0 < c["y"] < y1 for c in g["charges"]))   # neben der Klammer

    def test_zwitterion_keeps_its_formal_charges(self):
        g = layout(GLY_ZW)
        self.assertEqual(g["brackets"], [])
        self.assertEqual(sorted(c["t"] for c in g["charges"]), ["+", "−"])

    def test_salt(self):
        g = layout(NACL)                                     # Na+ ohne Elektronen: Ladung am Symbol, Cl- in der Klammer
        self.assertEqual([b["t"] for b in g["brackets"]], ["−"])
        self.assertEqual([c["t"] for c in g["charges"]], ["+"])

    def test_pairs_sit_in_the_gaps(self):
        g = layout(THIOSULFATE)
        by = lambda i: sorted(round(e["angle"]) % 360 for e in g["electrons"] if e["atom"] == i)
        self.assertEqual(by(0), [])                          # Schwefel in der Mitte: kein Paar
        self.assertEqual(by(1), [90, 180, 270])              # O⁻ links
        self.assertEqual(by(2), [0, 180])                    # =O oben: beidseits der Bindung
        self.assertEqual(by(4), [0, 90, 270])

    def test_hydrogen_atoms_or_symbol(self):
        self.assertEqual(len(layout(ETHANOL)["hyd"]), 6)
        g = ST.lewis_layout(ST.lewis_count(ETHANOL), ST.lewis_options({"h": "symbol"}))
        self.assertEqual(g["hyd"], [])
        self.assertEqual([t.get("sub") for t in g["texts"] if t["t"] == "H"], [3, 2, None])


class Drawing(unittest.TestCase):
    def test_formats(self):
        for fmt, head in (("svg", b"<?xml"), ("png", b"\x89PNG"), ("pdf", b"%PDF")):
            r = ST.lewis_response(THIOSULFATE, [0] * 5, {}, fmt)
            self.assertTrue(base64.b64decode(r["data"]).startswith(head), fmt)
            self.assertEqual(r["info"]["valence"], 32)

    def test_colours(self):
        def cols(**o):
            ax = ST.draw_lewis(THIOSULFATE, [0] * 5, {"charge": "both", **o}).axes[0]
            return ({(t.get_text(), t.get_color()) for t in ax.texts},
                    {ln.get_color() for ln in ax.lines if ln.get_marker() == "o"}, {ln.get_color() for ln in ax.lines if ln.get_marker() != "o"})
        texts, dots, lines = cols()
        self.assertEqual(({c for _, c in texts}, dots, lines), ({"black"}, {"black"}, {"black"}))      # Vorgabe
        texts, dots, lines = cols(color="element")
        O, S = ST.ELEMENT_COLOR["O"], ST.ELEMENT_COLOR["S"]
        self.assertEqual(texts, {("O", O), ("S", S), ("\u2212", O), ("\u2212", S), ("2\u2212", "black")})
        self.assertEqual((dots, lines), ({O, S}, {"black"}))                                           # Bindungen und Klammern schwarz
        self.assertEqual(ST.lewis_options({"color": "pink"})["color"], "black")

    def test_errors_are_messages(self):
        with self.assertRaises(ValueError):
            ST.lewis_response("CCO", None, {})
        with self.assertRaises(ValueError):                  # mehr Bindungen als Valenzelektronen
            ST.lewis_response(molfile([("Li", 0, 0, 0), ("F", 1, 0, 0), ("F", -1, 0, 0)], [(1, 2, 1, 0), (1, 3, 1, 0)]), [0, 0, 0], {})


def values(d):
    return next((i["values"] for i in d["items"] if i.get("kind") == "values"), [])


class Report(unittest.TestCase):
    def build(self, lang="de", lewis=None, mf=THIOSULFATE, smiles="[O-]S(=O)(=O)[S-]", **kw):
        des = {"smiles": smiles, "molfile": mf, "names": {"de": "Thiosulfat", "en": "thiosulfate", "src": "Ionenliste"}}
        if lewis is not None:
            des["lewis"] = lewis
        return B.build({"state": {"design": des}, **kw}, lang)

    def test_only_when_chosen(self):
        d = self.build()
        self.assertNotIn("lewis-formel", {i.get("id") for i in d["items"]})
        self.assertFalse([v for v in values(d) if v["key"].startswith("mol-lewis")])

    def test_figure_text_and_values(self):
        for lang in ("de", "en"):
            d = self.build(lang, {"h": [0] * 5, "options": {"pairs": "dots"}})
            fig = next(i for i in d["items"] if i.get("id") == "lewis-formel")
            self.assertIn("Thiosulfat" if lang == "de" else "thiosulfate", fig["caption"])
            self.assertNotIn("{", fig["caption"].replace("\\", ""))
            self.assertIn("freien Elektronenpaaren" if lang == "de" else "lone pairs", fig["caption"])
            self.assertTrue(base64.b64decode(d["files"]["fig/lewis-formel.pdf"]).startswith(b"%PDF"))
            t = base64.b64decode(d["files"]["text-molekuel.tex"]).decode("utf-8")
            self.assertIn("32 Valenzelektronen" if lang == "de" else "32 valence electrons", t)
            self.assertIn("S (12 Elektronen)" if lang == "de" else "S (12 electrons)", t)
            vals = {v["key"]: v for v in values(d)}
            self.assertEqual([vals[k]["text"] for k in ("mol-lewis-n", "mol-lewis-bp", "mol-lewis-lp")], ["32", "6", "10"])
            self.assertIn("mol-lewis-over-s-12", vals)

    def test_equation_with_gibbs_energy_only(self):
        """Ohne DfH des Thiosulfats: nur der Satz zur freien Enthalpie (frueher brach der Bericht ab)."""
        for lang, word in (("de", "exergonisch"), ("en", "exergonic")):
            d = B.build({"state": {"equation": "I2 + 2 S2O3^2- = 2 I^- + S4O6^2-"}}, lang)
            t = "".join(base64.b64decode(v).decode("utf-8") for k, v in d["files"].items() if k.endswith(".tex"))
            self.assertIn(word, t)
            self.assertNotIn("endotherm", t)

    def test_colour_is_an_option_of_the_figure(self):
        for lang in ("de", "en"):
            d = self.build(lang, {"h": [0] * 5, "options": {"color": "element"}}, describe_figures=True)
            it = next(i for i in d["items"] if i.get("id") == "lewis-formel")
            o = next(o for o in it["describe"]["compose"]["options"] if o["id"] == "farbe")
            self.assertEqual(o["default"], "element")
        png = [self.build(lewis={"h": [0] * 5, "options": {"color": c}}, styles=s)["files"]["fig/lewis-formel.png"] for c, s in (
            ("black", {}), ("element", {}), ("black", {"lewis-formel": {"options": {"farbe": "element"}}}))]
        self.assertNotEqual(png[0], png[1])
        self.assertEqual(png[1], png[2])                     # im Bericht umgestellt = im Designer gewählt

    def test_bad_structure_leaves_the_card(self):
        d = self.build(lewis={"h": [8, 8, 8, 8, 8]})
        ids = {i.get("id") for i in d["items"]}
        self.assertIn("molekuel", ids)
        self.assertNotIn("lewis-formel", ids)


if __name__ == "__main__":
    unittest.main()
