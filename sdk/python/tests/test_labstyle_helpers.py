"""labstyle: use_agg, theme, comma_ticks, mark with an empty part."""
import unittest

import matplotlib

import labstyle as LS

LS.use_agg()
import matplotlib.pyplot as plt  # noqa: E402


class UseAggTest(unittest.TestCase):
    def test_idempotent(self):
        LS.use_agg()
        LS.use_agg()
        self.assertEqual(matplotlib.get_backend().lower(), "agg")


class ThemeTest(unittest.TestCase):
    def test_theme(self):
        fig, ax = plt.subplots()
        ax.set_xlabel("x")
        LS.theme(ax)
        self.assertFalse(ax.spines["top"].get_visible())
        self.assertFalse(ax.spines["right"].get_visible())
        self.assertTrue(ax.spines["left"].get_visible())
        self.assertTrue(ax.get_axisbelow())
        self.assertEqual(matplotlib.colors.to_hex(ax.xaxis.label.get_color()), LS.INK)
        fig.canvas.draw()
        plt.close(fig)

    def test_no_grid(self):
        fig, ax = plt.subplots()
        LS.theme(ax, grid=False)
        self.assertFalse(any(g.get_visible() for g in ax.get_xgridlines()))
        plt.close(fig)


class CommaTicksTest(unittest.TestCase):
    def labels(self, lang, values):
        fig, ax = plt.subplots()
        LS.comma_ticks(ax, lang)
        f = ax.xaxis.get_major_formatter()
        out = [f(v, 0) for v in values]
        plt.close(fig)
        return out

    def test_de(self):
        self.assertEqual(self.labels("de", [0, 1.5, -2.25, 100, 12345.678]), ["0", "1,5", "−2,25", "100", "12345,678"])

    def test_en(self):
        self.assertEqual(self.labels("en", [0, 1.5, -2.25]), ["0", "1.5", "−2.25"])

    def test_large_and_small_values_become_powers_of_ten(self):
        got = self.labels("de", [1e6, 2.5e-5, -1e-7, 1.5e12])
        self.assertEqual(got, ["1000000", "$2{,}5\\cdot 10^{-5}$", "$-10^{-7}$", "$1{,}5\\cdot 10^{12}$"])
        self.assertEqual(self.labels("en", [2.5e-5]), ["$2.5\\cdot 10^{-5}$"])

    def test_renders(self):
        fig, ax = plt.subplots()
        ax.plot([0, 1e-5], [0, 2e6])
        LS.comma_ticks(ax, "de")
        fig.canvas.draw()                    # mathtext labels parse
        plt.close(fig)

    def test_only_one_axis(self):
        fig, ax = plt.subplots()
        LS.comma_ticks(ax, "de", y=False)
        self.assertNotEqual(type(ax.yaxis.get_major_formatter()).__name__, "FuncFormatter")
        plt.close(fig)


class MarkTest(unittest.TestCase):
    def test_empty_part_marks_nothing_and_returns_the_artists(self):
        fig, ax = plt.subplots()
        lines = ax.plot([0, 1], [0, 1])
        self.assertIs(LS.mark(lines, None), lines)
        self.assertIs(LS.mark(lines, ""), lines)
        self.assertFalse(hasattr(lines[0], LS.PART_ATTR))
        LS.mark(lines, "envelope")
        self.assertEqual(getattr(lines[0], LS.PART_ATTR), "envelope")
        plt.close(fig)


class GuardMathtextTest(unittest.TestCase):
    def test_wrapped_once(self):
        from matplotlib import mathtext
        LS.guard_mathtext()
        first = mathtext.MathTextParser.parse
        self.assertTrue(getattr(first, "_lab_guarded", False))
        LS.guard_mathtext()
        self.assertIs(mathtext.MathTextParser.parse, first)        # a second call does not wrap again

    def test_threads_draw_math_labels(self):
        """Many figures with math labels at once, as a module server draws them: none may fail."""
        import io
        import threading

        from matplotlib.figure import Figure
        LS.guard_mathtext()
        errors = []

        def work(k):
            for i in range(6):
                try:
                    fig = Figure(figsize=(3, 2))
                    ax = fig.subplots()
                    ax.plot([0, 1], [1, 2], label=f"$c_{{eq}}$ {k}.{i}")
                    ax.set_xlabel(f"$V$(NaOH) in mL {i}")
                    ax.legend()
                    fig.savefig(io.BytesIO(), format="png", dpi=40)
                except Exception as e:                       # noqa: BLE001
                    errors.append(repr(e))
        ts = [threading.Thread(target=work, args=(k,)) for k in range(8)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
