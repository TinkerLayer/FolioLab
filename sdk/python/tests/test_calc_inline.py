"""Calculator rules: rounding, equality tolerance, unit mismatch, customary units, unit literals, symbolic functions.

Reference values are independent: NIST SP 811 definitions, hand arithmetic, textbook limits and series."""
import math
import unittest

import numpy as np

from labcalc import expr as E
from labcalc import inlineunits as IU
from labcalc import symbolic as SYM
from labcalc import units as U


def ev(src, **names):
    return E.evaluate(E.parse(src), E.Ctx(names=names))


class RoundingTest(unittest.TestCase):
    def test_half_away_from_zero(self):
        for x, want in [(0.5, 1), (1.5, 2), (2.5, 3), (-0.5, -1), (-2.5, -3), (3.4999, 3), (-3.5, -4)]:
            self.assertEqual(float(ev(f"round({x})")), want, x)

    def test_digits_follow_the_written_decimal(self):
        self.assertAlmostEqual(float(ev("round(2.675, 2)")), 2.68)       # binary 2.675 is 2.67499..., written 2.675
        self.assertAlmostEqual(float(ev("round(-2.675, 2)")), -2.68)
        self.assertAlmostEqual(float(ev("round(1234.5678, -2)")), 1200.0)
        self.assertAlmostEqual(float(ev("round(0.125, 2)")), 0.13)

    def test_arrays_and_special_values(self):
        self.assertEqual(ev("round([0.5, 1.5, -2.5])").tolist(), [1.0, 2.0, -3.0])
        self.assertTrue(math.isnan(float(ev("round(nan)"))))
        self.assertEqual(float(ev("round(1e300)")), 1e300)


class EqualityTest(unittest.TestCase):
    def test_tolerance_for_rounding_noise(self):
        self.assertTrue(bool(ev("0.1*3 == 0.3")))
        self.assertTrue(bool(ev("sqrt(2)^2 == 2")))
        self.assertFalse(bool(ev("0.1*3 != 0.3")))

    def test_real_differences_stay_different(self):
        self.assertFalse(bool(ev("1 == 1.0000001")))
        self.assertTrue(bool(ev("1 != 1.0000001")))
        self.assertFalse(bool(ev("1e-30 == 2e-30")))

    def test_zero_is_exact(self):
        self.assertTrue(bool(ev("0 == 0")))
        self.assertFalse(bool(ev("0.1 + 0.2 - 0.3 == 0")))                # documented: a comparison with 0 is exact

    def test_complex_and_arrays(self):
        self.assertTrue(bool(ev("(1 + 2i) == (1 + 2i)")))
        self.assertEqual(ev("[1, 2, 3] == [1, 2, 4]").tolist(), [True, True, False])


class UnitMismatchTest(unittest.TestCase):
    D = {"x": U.parse_unit("m")[1], "t": U.parse_unit("s")[1], "T": U.parse_unit("K")[1]}

    def dims(self, src):
        return E.dims_of(E.parse(src), self.D, "mismatch")

    def test_real_mismatches_raise(self):
        for src in ("x + t", "x - t", "exp(x)", "sin(x)", "ln(x)", "hypot(x, t)"):
            with self.assertRaises(E.DimError, msg=src):
                self.dims(src)

    def test_valid_forms_pass(self):
        self.assertTrue(U.deq(self.dims("x + x"), self.D["x"]))
        self.assertTrue(U.deq(self.dims("x/t"), U.ddiv(self.D["x"], self.D["t"])))
        self.assertTrue(U.deq(self.dims("exp(x/x)"), U.D0))
        self.assertTrue(U.deq(self.dims("sin(0.5)"), U.D0))

    def test_unknown_stays_unknown(self):
        self.assertIsNone(E.dims_of(E.parse("foo(x)"), self.D, "mismatch"))

    def test_temperature_with_a_bare_number_is_still_allowed(self):
        self.assertIsNone(self.dims("T - 273.15"))                        # K to degC by hand: unknown unit, no error
        with self.assertRaises(E.DimError):
            self.dims("T - t")

    def test_message_names_both_units(self):
        with self.assertRaises(E.DimError) as c:
            self.dims("x + t")
        self.assertIn("m", str(c.exception))
        self.assertIn("s", str(c.exception))


class CustomaryUnitsTest(unittest.TestCase):
    def si(self, text):
        f, d, off = U.parse_unit(text)
        return f, U.dims_text(d)

    def test_exact_definitions(self):
        for unit, factor, dim in [
            ("yd", 0.9144, "m"), ("mi", 1609.344, "m"), ("oz", 0.028349523125, "kg"),
            ("mph", 0.44704, "m/s"), ("kgf", 9.80665, "N"), ("cc", 1e-6, "m³"), ("ha", 1e4, "m²"),
            ("gal", 3.785411784e-3, "m³"), ("galUK", 4.54609e-3, "m³"),
            ("BTU", 1055.05585262, "J"), ("PS", 735.49875, "W"),
        ]:
            f, d = self.si(unit)
            self.assertAlmostEqual(f / factor, 1.0, places=13, msg=unit)
            self.assertEqual(d, dim, unit)

    def test_horsepower_is_550_ft_lbf_per_second(self):
        ft, lbf = 0.3048, 0.45359237 * 9.80665
        self.assertAlmostEqual(U.parse_unit("hp")[0] / (550 * ft * lbf), 1.0, places=14)
        self.assertAlmostEqual(U.parse_unit("hp")[0], 745.6998715822702, places=9)

    def test_prefixes_still_work(self):
        self.assertAlmostEqual(U.parse_unit("kBTU")[0], 1055055.85262)
        self.assertAlmostEqual(U.parse_unit("kgf")[0], 9.80665)            # not kilo-gf

    def test_collisions_are_gone(self):
        self.assertNotAlmostEqual(U.parse_unit("PS")[0], 1e15)             # was peta-siemens
        with self.assertRaises(U.UnitError):
            U.parse_unit("pt")                                             # was pico-tonne
        self.assertAlmostEqual(U.parse_unit("cc")[0], 1e-6)                # was centi-coulomb
        self.assertAlmostEqual(U.parse_unit("ha")[0], 1e4)                 # was hecto-year


class InlineUnitsTest(unittest.TestCase):
    def run_line(self, src, angle="rad", scope=()):
        s, lits = IU.literalize(src, set(scope), angle)
        ctx = E.Ctx(names={k: v["si"] for k, v in lits.items()}, dims={k: v["dims"] for k, v in lits.items()}, angle=angle)
        node = E.parse(s)
        return float(np.real(E.evaluate(node, ctx))), E.dims_of(node, {**ctx.dims}, "mismatch")

    def test_sum_with_prefixed_units(self):
        v, d = self.run_line("3 m + 20 cm")
        self.assertAlmostEqual(v, 3.2)
        self.assertEqual(U.dims_text(d), "m")

    def test_power_times_time_is_energy(self):
        v, d = self.run_line("2 kW*3 h")
        self.assertAlmostEqual(v, 2000 * 3 * 3600)
        self.assertEqual(U.dims_text(d), "J")

    def test_velocities(self):
        v, d = self.run_line("5 m/s + 2 km/h")
        self.assertAlmostEqual(v, 5 + 2 / 3.6)
        self.assertEqual(U.dims_text(d), "m/s")

    def test_pressure_and_customary(self):
        v, _ = self.run_line("2 bar + 3 psi")
        self.assertAlmostEqual(v, 2e5 + 3 * 6894.757293168)
        v, _ = self.run_line("1 mi + 10 yd")
        self.assertAlmostEqual(v, 1609.344 + 9.144)

    def test_a_number_with_a_unit_is_one_quantity(self):
        v, d = self.run_line("6 m/3 s")
        self.assertAlmostEqual(v, 2.0)
        self.assertEqual(U.dims_text(d), "m/s")

    def test_exponent_on_the_unit(self):
        v, d = self.run_line("3 m^2 + 1 cm^2")
        self.assertAlmostEqual(v, 3.0001)
        self.assertEqual(U.dims_text(d), "m²")

    def test_temperature_offsets(self):
        v, d = self.run_line("100 °C")
        self.assertAlmostEqual(v, 373.15)
        v, _ = self.run_line("10 °C - 5 °C")
        self.assertAlmostEqual(v, 5.0)                                    # a difference of two absolute temperatures

    def test_angles_follow_the_angle_mode(self):
        self.assertAlmostEqual(self.run_line("sin(30 deg)")[0], 0.5)
        self.assertAlmostEqual(self.run_line("sin(30 deg)", angle="deg")[0], 0.5)
        self.assertAlmostEqual(self.run_line("sin(1 rad)", angle="deg")[0], math.sin(1.0))      # a radian is a radian in both modes

    def test_brackets_force_a_unit_and_names_win_otherwise(self):
        v, _ = self.run_line("3 [m] + 1 [km]")
        self.assertAlmostEqual(v, 1003.0)
        s, lits = IU.literalize("3 m + 2", {"m"})                          # m is a name on the sheet: 3*m stays
        self.assertFalse(lits)
        s, lits = IU.literalize("3 [m] + 2", {"m"})
        self.assertEqual(len(lits), 1)

    def test_what_stays_algebra(self):
        for src in ("2x + 3", "2m", "3 t", "2 a + 1", "k*2 + 5", "f(2) + 1", "2 sin(x)", "7 % 2", 'M("H2O") + 1'):
            self.assertFalse(IU.literalize(src, set())[1], src)

    def test_unit_words_that_are_also_function_names(self):
        v, d = self.run_line("3 min + 30 s")
        self.assertAlmostEqual(v, 210.0)
        self.assertFalse(IU.literalize("3 min(a, b)", set())[1])                  # a call, not minutes

    def test_target_unit_and_quotes_are_untouched(self):
        s, lits = IU.literalize("3 m -> 5 cm", set())
        self.assertEqual(len(lits), 1)                                    # only the 3 m before the arrow
        self.assertTrue(s.endswith("-> 5 cm"))


@unittest.skipUnless(SYM.available(), "SymPy not installed")
class SymbolicTest(unittest.TestCase):
    def run_fn(self, text, **kw):
        name, fn, args = SYM.parse_call(text)
        return SYM.run(fn, args, **kw)

    def test_limits(self):
        self.assertAlmostEqual(self.run_fn("limit(sin(x)/x, x, 0)")["number"], 1.0)
        self.assertAlmostEqual(self.run_fn("limit((1 + 1/n)^n, n, inf)")["number"], math.e)
        self.assertIsNone(self.run_fn('limit(1/x, x, 0, "+")')["number"])        # +infinity
        self.assertEqual(self.run_fn('limit(1/x, x, 0, "+")')["text"], "oo")
        self.assertEqual(self.run_fn('limit(1/x, x, 0, "-")')["text"], "-oo")

    def test_taylor_is_a_polynomial_up_to_degree_n(self):
        self.assertEqual(self.run_fn("taylor(exp(x), x, 0, 4)")["text"], "x**4/24 + x**3/6 + x**2/2 + x + 1")
        self.assertEqual(self.run_fn("series(sin(x), x, 0, 5)")["text"], "x**5/120 - x**3/6 + x")

    def test_simplify_expand_factor(self):
        self.assertEqual(self.run_fn("simplify((x^2 - 1)/(x - 1))")["text"], "x + 1")
        self.assertEqual(self.run_fn("expand((x + 1)^3)")["text"], "x**3 + 3*x**2 + 3*x + 1")
        self.assertEqual(self.run_fn("factor(x^2 - 5*x + 6)")["text"], "(x - 3)*(x - 2)")

    def test_solve_with_parameters(self):
        r = self.run_fn("solve(a*x^2 + b*x + c = 0, x)")
        self.assertEqual(len(r["sets"]), 2)
        self.assertEqual(r["free"], ["a", "b", "c"])
        self.assertIn("sqrt(-4*a*c + b**2)", r["sets"][0][0][2])

    def test_solve_numbers_and_systems(self):
        r = self.run_fn("solve(x^2 - 2 = 0, x)")
        self.assertEqual([s[0][2] for s in r["sets"]], ["-sqrt(2)", "sqrt(2)"])
        r = self.run_fn("solve(x + y = 3, x - y = 1, x, y)")
        self.assertEqual([(k, v) for k, _, v in r["sets"][0]], [("x", "2"), ("y", "1")])

    def test_defined_numbers_are_inserted_and_units_refused(self):
        self.assertEqual(self.run_fn("expand((x + a)^2)", scalars={"a": 3})["text"], "x**2 + 6*x + 9")
        with self.assertRaises(SYM.SymbolicError):
            self.run_fn("expand((x + L)^2)", scalars={"L": 3}, blocked={"L"})

    def test_degrees_are_refused_not_guessed(self):
        with self.assertRaises(SYM.SymbolicError):
            self.run_fn("limit(sin(x)/x, x, 0)", angle="deg")

    def test_no_eval(self):
        with self.assertRaises(E.CalcError):
            self.run_fn("simplify(__import__('os'))")


class ChemistryFixesTest(unittest.TestCase):
    def test_ionic_strength_of_strong_bases(self):
        from labcalc import acidbase as AB
        # I = 1/2 sum c z^2, by hand: NaOH 0.1 M -> Na+ and OH-, I = 0.1; Ba(OH)2 0.05 M -> 0.05*4/2 + 0.1/2 = 0.15
        self.assertAlmostEqual(AB.ph("0.1 M NaOH")["I"], 0.100, places=4)
        self.assertAlmostEqual(AB.ph("0.05 M Ba(OH)2")["I"], 0.150, places=4)
        self.assertAlmostEqual(AB.ph("0.1 M NaOH + 0.1 M HCl")["I"], 0.100, places=4)   # neutralised NaCl
        self.assertAlmostEqual(AB.ph("0.1 M HCl")["I"], 0.100, places=4)

    def test_activity_corrected_ph_uses_the_right_ionic_strength(self):
        from labcalc import activity as AC
        r = AC.ph_corrected("0.1 M NaOH")
        self.assertAlmostEqual(r["I"], 0.100, places=4)

    def test_negative_amounts_are_refused_zero_is_noted(self):
        from labcalc import chem as C
        eq = C.parse_equation("2 H2 + O2 -> 2 H2O") if hasattr(C, "parse_equation") else None
        if eq is None:
            self.skipTest("no equation parser under this name")
        coefs = [2, 1, 2]
        with self.assertRaises(C.ChemError):
            C.stoichiometry(eq, coefs, {0: {"mass_g": -4.0}, 1: {"mass_g": 32.0}})
        r = C.stoichiometry(eq, coefs, {0: {"mass_g": 0.0}, 1: {"mass_g": 32.0}})
        self.assertEqual(r["extent"], 0.0)
        self.assertIn("Menge 0", r["notes"][0])


class OwnMaterialRowTest(unittest.TestCase):
    def prop(self):
        from labcalc import materials as M
        return next(iter(M._OWN_PROPS)), M

    def test_source_and_kind_of_each_value_are_kept(self):
        p, M = self.prop()
        rowsrc = {"type": "misc", "title": "Datenblatt A"}
        itemsrc = {"type": "misc", "title": "Sammelquelle"}
        base = {"id": "m1", "name": "Probe", "source": itemsrc}
        def row(**r):
            return M.user_row({**base, "values": {p: [{"v": 1.0, "u": M.PROPS[p][1], **r}]}})["werte"][p]
        w = row(source=rowsrc)
        self.assertEqual(w["q"], rowsrc)                       # the row source before the item source
        self.assertEqual(w["art"], "typ")
        self.assertEqual(row()["q"], itemsrc)
        self.assertEqual(row(value_type="Minimum")["art"], "min")
        self.assertEqual(row(value_type="max. Wert")["art"], "max")
        self.assertEqual(row(value_type="typisch")["art"], "typ")
        self.assertEqual(row(value_type="Mittelwert")["art"], "mitte")
        self.assertEqual(row(value_type="Bereichsmitte")["art"], "mitte")
        self.assertEqual(row(value_type="irgendwas")["art"], "typ")
        self.assertEqual(row(est=True, value_type="min")["art"], "berechnet")
        item_kind = M.user_row({**base, "value_type": "max", "values": {p: [{"v": 1.0, "u": M.PROPS[p][1]}]}})
        self.assertEqual(item_kind["werte"][p]["art"], "max")          # the item's value_type when the row has none


if __name__ == "__main__":
    unittest.main()
