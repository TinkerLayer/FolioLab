"""Einzelne Punkte aus dem Ausgleich einer Abbildung lassen (labcompose.points_option)."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from werk import bundle as B  # noqa: E402
from werk import charts as CH  # noqa: E402
from werk import cryst as C  # noqa: E402
from werk import figparts as FP  # noqa: E402
from werk import reliability as RL  # noqa: E402
from werk import tools as T  # noqa: E402
from werk import xrdio as IO  # noqa: E402

FAT_ROWS = [{"sa": 400, "N": 1.1e4}, {"sa": 350, "N": 4.5e4}, {"sa": 320, "N": 1.6e5}, {"sa": 300, "N": 2.4e5},
            {"sa": 260, "N": 1.3e6}, {"sa": 230, "N": 1e7, "runout": True}]
CREEP = [{"s": 200, "T": 550, "t": 1000, "rate": 1.1e-4}, {"s": 170, "T": 550, "t": 2500, "rate": 4e-5},
         {"s": 150, "T": 600, "t": 800, "rate": 3.2e-4}, {"s": 120, "T": 600, "t": 3000, "rate": 1e-4},
         {"s": 100, "T": 650, "t": 500, "rate": 6.3e-4}, {"s": 80, "T": 650, "t": 2000, "rate": 2e-4}]
HP = [{"d": 10, "s": 300}, {"d": 25, "s": 250}, {"d": 50, "s": 222}, {"d": 80, "s": 205}, {"d": 120, "s": 192}]
WEIBULL = [312, 335, 351, 362, 371, 380, 392, 405, 418, 440]


def xrd_ctx():
    lines = C.reflections(C.phase("cu"), C.TUBES["Cu"][0], 20, 120)
    x = np.arange(20, 120, 0.02)
    y = C.profile(lines, x, 0.12, 0.5, C.TUBES["Cu"]) * 1000 + 50 + np.random.default_rng(1).normal(0, 3.0, len(x))
    return T.Ctx({"p1": {"kind": "xrd", "name": "cu.xy", "obj": IO.from_columns(x, y, "cu.xy", {"anode": "Cu"})}})


CASES = {
    "wh": ({"tool": "xrd", "req": {"item": "p1", "opt": {"phase_ref": "cu"}}}, "xrd-wh"),
    "nr": ({"tool": "xrd", "req": {"item": "p1", "opt": {"phase_ref": "cu"}}}, "xrd-nr"),
    "woehler": ({"tool": "ermuedung", "req": {"rows": FAT_ROWS, "N_target": 1e6}}, "ermuedung-woehler"),
    "weibull-lsq": ({"tool": "weibull", "req": {"values": WEIBULL, "method": "lsq", "boot": False}}, "weibull-diagramm"),
    "weibull-ml": ({"tool": "weibull", "req": {"values": WEIBULL, "method": "mle", "boot": False}}, "weibull-diagramm"),
    "hallpetch": ({"tool": "haerte", "req": {"method": "HV", "indents": [{"F": 98.07, "d1": 0.3, "d2": 0.302}], "hp": HP}},
                  "haerte-hallpetch"),
    "lmp": ({"tool": "kriechen", "req": {"rows": CREEP}}, "kriechen-lmp"),
    "lmp-C": ({"tool": "kriechen", "req": {"rows": CREEP, "fitC": True, "predict": {"s": 130, "T": 600}}}, "kriechen-lmp"),
    "norton": ({"tool": "kriechen", "req": {"rows": CREEP}}, "kriechen-norton"),
}


class Build:
    ctx = None

    @classmethod
    def run(cls, section, styles=None, lang="de", **extra):
        if cls.ctx is None:
            cls.ctx = xrd_ctx()
        return B.build({"sections": [section], "lang": lang, "slug": "punkte", **({"styles": styles} if styles else {}), **extra},
                       cls.ctx, {})


def item(bundle, fid):
    return next(i for i in bundle["items"] if i.get("id") == fid)


def option(section, fid, lang="de"):
    d = Build.run(section, lang=lang, describe_figures=True)
    return next((o for o in item(d, fid)["describe"]["compose"]["options"] if o.get("kind") == "points"), None)


class EveryFigure(unittest.TestCase):
    def test_leaving_a_point_out_changes_drawing_and_caption(self):
        for name, (sec, fid) in CASES.items():
            with self.subTest(name):
                o = option(sec, fid)
                self.assertIsNotNone(o)
                self.assertEqual(o["label"], "Punkte im Ausgleich")
                self.assertTrue(o["hint"].startswith("Gilt für diese Abbildung"))
                self.assertLess(o["min"], len(o["choices"]))
                plain = Build.run(sec)
                point = o["choices"][1][0]
                out = Build.run(sec, {fid: {"options": {"ohne": point}}})
                self.assertNotEqual(out["files"][item(out, fid)["preview"]], plain["files"][item(plain, fid)["preview"]])
                self.assertNotIn("nicht im Ausgleich", item(plain, fid)["caption"])
                self.assertIn(f"nicht im Ausgleich: {'hkl' if name == 'nr' else 'Nr.'} {point})", item(out, fid)["caption"])
                self.assertNotIn("{opt:", item(out, fid)["caption"])
                self.assertRegex(item(out, fid)["caption"], r"\)~\\cite\{[^}]+\}\.$")   # die Quelle bleibt am Satzende

    def test_english_words(self):
        sec, fid = CASES["hallpetch"]
        o = option(sec, fid, "en")
        self.assertEqual(o["label"], "Points in the fit")
        out = Build.run(sec, {fid: {"options": {"ohne": "2"}}}, lang="en")
        self.assertIn("(not in the fit: no. 2)", item(out, fid)["caption"])

    def test_points_are_clickable_in_describe_and_preview(self):
        for name, (sec, fid) in CASES.items():
            with self.subTest(name):
                for extra in ({"describe_figures": True}, {"describe_figures": True, "preview": {"item": fid}}):
                    now = item(Build.run(sec, **extra), fid)["describe"]["now"]
                    self.assertTrue(now["points"])
                    self.assertTrue(all(p["option"] == "ohne" for p in now["points"]))

    def test_no_choice_is_the_default_output(self):
        for name, (sec, fid) in CASES.items():
            with self.subTest(name):
                plain = Build.run(sec)
                unset = Build.run(sec, {fid: {"options": {"anderes": "1"}}})         # ein gespeicherter Stil ohne diese Wahl
                none = Build.run(sec, {fid: {"options": {"ohne": ""}}})
                self.assertEqual(item(none, fid)["caption"], item(plain, fid)["caption"])
                self.assertEqual(item(unset, fid)["caption"], item(plain, fid)["caption"])
                self.assertEqual(png(none, fid), png(unset, fid))

    def test_tables_and_values_stay_at_the_full_fit(self):
        for name in ("woehler", "weibull-ml", "hallpetch", "lmp"):
            sec, fid = CASES[name]
            with self.subTest(name):
                plain, out = Build.run(sec), Build.run(sec, {fid: {"options": {"ohne": "2"}}})
                self.assertEqual(plain["files"].get("values.tex"), out["files"].get("values.tex"))
                for it in plain["items"]:
                    if it.get("kind") == "table":
                        self.assertEqual(plain["files"][it["file"]], out["files"][it["file"]])

    def test_too_many_left_out_falls_back_to_the_default(self):
        sec, fid = CASES["hallpetch"]
        out = Build.run(sec, {fid: {"options": {"ohne": "1,2,3,4"}}})
        self.assertNotIn("nicht im Ausgleich", item(out, fid)["caption"])

    def test_without_the_fit_line_the_choice_has_no_effect(self):
        sec, fid = CASES["hallpetch"]
        off = {"parts": {"gerade": {"hidden": True}}}
        a = Build.run(sec, {fid: off})
        b = Build.run(sec, {fid: {**off, "options": {"ohne": "2"}}})
        self.assertEqual(item(a, fid)["caption"], item(b, fid)["caption"])
        self.assertEqual(a["files"][item(a, fid)["preview"]], b["files"][item(b, fid)["preview"]])


def png(bundle, fid):
    return bundle["files"][item(bundle, fid)["preview"]]


def texts(fig):
    return [t.get_text() for ax in fig.axes for t in ax.texts]


def legend(fig):
    return [t.get_text() for ax in fig.axes if ax.get_legend() for t in ax.get_legend().get_texts()]


class TooFewPoints(unittest.TestCase):
    def assert_absent(self, section, fid):
        d = Build.run(section, describe_figures=True)
        it = item(d, fid)
        self.assertFalse([o for o in it["describe"]["compose"]["options"] if o.get("kind") == "points"])
        self.assertNotIn("{opt", it["caption"])
        self.assertFalse(it["describe"]["now"]["points"])

    def test_line_with_three_points(self):
        self.assert_absent({"tool": "haerte", "req": {"method": "HV", "indents": [{"F": 98.07, "d1": 0.3}], "hp": HP[:3]}},
                           "haerte-hallpetch")

    def test_weibull_with_three_values(self):
        self.assert_absent({"tool": "weibull", "req": {"values": WEIBULL[:3], "method": "lsq", "boot": False}}, "weibull-diagramm")

    def test_woehler_with_three_failures_and_a_runout(self):
        rows = FAT_ROWS[:3] + FAT_ROWS[-1:]
        self.assert_absent({"tool": "ermuedung", "req": {"rows": rows}}, "ermuedung-woehler")

    def test_lmp_with_four_rows_of_degree_two(self):
        rows = [{k: v for k, v in r.items() if k != "rate"} for r in CREEP[:4]]
        self.assert_absent({"tool": "kriechen", "req": {"rows": rows}}, "kriechen-lmp")

    def test_norton_two_temperatures_with_one_stress_each_side(self):
        rows = [dict(CREEP[0]), dict(CREEP[2]), {**CREEP[1], "T": 600}]
        rows = [{k: v for k, v in r.items() if k != "t"} for r in rows]
        self.assert_absent({"tool": "kriechen", "req": {"rows": rows}}, "kriechen-norton")


class EveryAllowedChoiceFits(unittest.TestCase):
    """Die Bildunterschrift nennt die Wahl: jede erlaubte Auswahl muss einen Ausgleich ergeben."""

    def test_repeated_levels(self):
        from itertools import combinations
        rows = [{"sa": s, "N": n} for s, n in ((400, 1e4), (400, 1.3e4), (300, 2e5), (300, 2.6e5), (250, 1e6))]
        rows.append({"sa": 230, "N": 1e7, "runout": True})
        res = T.run("ermuedung", {"rows": rows}, T.Ctx())
        o = FP.sn(res, "de", "e")["options"][0]
        names = [c[0] for c in o["choices"]]
        for k in range(1, len(names) - o["min"] + 1):
            for out in combinations(names, k):
                CH.close(CH.fig_sn(res, options={"ohne": ",".join(out)}))

    def test_norton_keeps_two_temperatures(self):
        from itertools import combinations
        res = T.run("kriechen", {"rows": CREEP}, T.Ctx())["norton"]
        o = FP.norton(res, "de", "k")["options"][0]
        names = [c[0] for c in o["choices"]]
        for k in range(1, len(names) - o["min"] + 1):
            for out in combinations(names, k):
                fig = CH.fig_norton(res, show={"punkte", "gerade", "k.Q"}, options={"ohne": ",".join(out)})
                self.assertTrue(any(t.startswith("Q = ") for t in legend(fig)), out)     # Q bleibt im Modell
                CH.close(fig)


class SameMethod(unittest.TestCase):
    def test_woehler_stays_ml_with_runouts(self):
        res = T.run("ermuedung", {"rows": FAT_ROWS, "N_target": 1e6}, T.Ctx())
        kept = [p for i, p in enumerate(res["points"]) if CH.sn_names(res["points"])[i] != "2"]
        from werk import fatigue as FT
        want = FT.basquin_fit([p["sar"] for p in kept], [p["N"] for p in kept], [p["runout"] for p in kept])["mle"]
        fig = CH.fig_sn(res, show={"bruch", "durchlaeufer", "band", "k.basquin", "ziel"}, options={"ohne": "2"}, N_target=1e6)
        ax = fig.axes[0]
        line = next(l for l in ax.get_lines() if l.get_label() == "Basquin (ML)")
        self.assertAlmostEqual(float(np.log10(line.get_xdata()[0])), want["A"] + want["B"] * float(np.log10(line.get_ydata()[0])), places=8)
        self.assertTrue(any(f"b = {CH._g(want['b'], 'de', 4)}" in t for t in legend(fig)))
        self.assertTrue(any("nicht im Ausgleich" in t for t in legend(fig)))
        self.assertIn("2", texts(fig))
        CH.close(fig)

    def test_leaving_out_a_runout_keeps_the_failures_solid(self):
        res = T.run("ermuedung", {"rows": FAT_ROWS}, T.Ctx())
        fig = CH.fig_sn(res, options={"ohne": "6"})                              # Durchläufer stehen zuletzt
        self.assertEqual(len(next(l for l in fig.axes[0].get_lines() if l.get_label() == "Bruch").get_xdata()), 5)
        self.assertIn("6", texts(fig))
        CH.close(fig)

    def test_weibull_refits_ranks_and_quantiles(self):
        res = T.run("weibull", {"values": WEIBULL, "method": "mle", "boot": False}, T.Ctx())
        vals = WEIBULL[:2] + WEIBULL[3:]
        want = RL.weibull_mle(vals)
        fig = CH.fig_weibull(res, show={"punkte", "lsq", "ml", "quantile", "k.m", "k.n"}, options={"ohne": "3"})
        lab = legend(fig)
        self.assertTrue(any(t == f"m = {CH._fmt(want['m'], 'de', 2)}" for t in lab), lab)
        self.assertIn("n = 9 Proben", lab)
        solid = next(l for l in fig.axes[0].get_lines() if str(l.get_label()).startswith("Messwerte"))
        self.assertEqual(list(solid.get_ydata()), RL.weibull_lsq(vals)["Y"])
        q = next(l for l in fig.axes[0].get_lines() if l.get_label() == "Festigkeit bei P_f")
        self.assertAlmostEqual(float(np.exp(q.get_xdata()[0])), RL.quantile(want["m"], want["sigma0"], 0.01), places=8)
        CH.close(fig)

    def test_weibull_interval_and_size_follow(self):
        size = {"V1": 100, "V2": 1000, "kind1": "3pb", "kind2": "zug"}
        res = T.run("weibull", {"values": WEIBULL, "method": "mle", "B": 40, "size": size}, T.Ctx())
        vals = WEIBULL[1:]
        want = RL.weibull_mle(vals)
        boot = RL.bootstrap(vals, "mle", res["boot"]["B"], res["boot"]["seed"], res["boot"]["level"])
        fig = CH.fig_weibull(res, show={"punkte", "lsq", "ml", "k.m", "k.size"}, options={"ohne": "1"})
        lab = legend(fig)
        self.assertTrue(any(t.startswith(f"m = {CH._fmt(want['m'], 'de', 2)} (90 %: {CH._fmt(boot['m_ci'][0], 'de', 2)}") for t in lab), lab)
        sigma2 = RL.size_effect(want["sigma0"], want["m"], res["size"]["spec"])["sigma2"]
        self.assertTrue(any(t.endswith(f"= {CH._fmt(sigma2, 'de', 1)}") and "zweiten Volumen" in t for t in lab), lab)
        CH.close(fig)

    def test_lmp_with_fitted_c_moves_points_and_prediction(self):
        res = T.run("kriechen", {"rows": CREEP, "fitC": True, "predict": {"s": 130, "T": 600}}, T.Ctx())
        marker = {**res["predict"], "s": 130.0, "T": 600.0}
        rows = [r for i, r in enumerate(CREEP) if i != 1]
        from werk import corrcreep as CC
        new = CC.lmp_fit([r["s"] for r in rows], [r["T"] for r in rows], [r["t"] for r in rows], None, 2)
        fig = CH.fig_lmp(res["lmp"], show={"punkte", "kurve", "vorhersage", "k.C"}, options={"ohne": "2"}, predict=marker)
        pts = fig.axes[0].get_lines()[0].get_xdata()
        self.assertEqual(len(pts), 5)
        self.assertAlmostEqual(float(pts[0]), new["P"][0], places=6)
        self.assertTrue(any(t == f"C angepasst = {CH._fmt(new['C'], 'de', 2)}" for t in legend(fig)))
        again = CC.lmp_predict(new, 130.0, 600.0)
        self.assertTrue(any(f"t_r = {CH._g(again['t_h'], 'de')} h" in t for t in legend(fig)))
        CH.close(fig)

    def test_nr_uses_hkl_names(self):
        ctx = xrd_ctx()
        res = T.run("xrd", {"item": "p1", "opt": {"phase_ref": "cu"}}, ctx)
        names = CH.nr_names(res["cubic_refined"]["nr"])
        self.assertIn("111", names)
        self.assertEqual(names, res["cubic_refined"]["nr"]["hkl"])

    def test_wh_d_and_strain_follow(self):
        ctx = xrd_ctx()
        res = T.run("xrd", {"item": "p1", "opt": {"phase_ref": "cu"}}, ctx)["wh"]
        from werk import xrd as XR
        keep = [k for k in range(len(res["x"])) if k != 2]
        want = XR.williamson_hall([res["tth"][k] for k in keep], [res["breadth"][k] for k in keep], res["lam"], res["K"])
        fig = CH.fig_wh(res, show={"punkte", "gerade", "k.r2"}, options={"ohne": "3"})
        self.assertIn(f"R² = {CH._fmt(want['r2'], 'de', 4)}", legend(fig))
        self.assertIn("3", texts(fig))
        CH.close(fig)

    def test_old_result_without_the_new_keys_draws_as_before(self):
        res = T.run("haerte", {"method": "HV", "indents": [{"F": 98.07, "d1": 0.3}], "hp": HP}, T.Ctx())["hp"]
        old = {k: v for k, v in res.items() if k != "d_um"}
        self.assertFalse(FP.hp(old, "de", "h").get("options"))
        CH.close(CH.fig_hp(old, options={"ohne": "2"}))


if __name__ == "__main__":
    unittest.main()
