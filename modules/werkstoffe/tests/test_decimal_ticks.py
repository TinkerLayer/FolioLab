"""Axis tick labels of the report figures follow the report language (German decimal comma, English point)."""
import unittest

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from werk.bundle import decimal_ticks  # noqa: E402


def _labels(lang, **kw):
    fig, ax = plt.subplots()
    ax.plot([5.7, 6.2], [-1.5, 2.0])
    if kw.get("log"):
        ax.set_yscale("log")
        ax.set_ylim(1, 1000)
    decimal_ticks(fig, lang)
    fig.canvas.draw()
    out = ([t.get_text() for t in ax.get_xticklabels()], [t.get_text() for t in ax.get_yticklabels()])
    plt.close(fig)
    return out


class DecimalTicks(unittest.TestCase):
    def test_german_comma_and_english_point(self):
        xd, yd = _labels("de")
        xe, ye = _labels("en")
        self.assertIn("5,8", xd)
        self.assertIn("−1,5", yd)
        self.assertFalse([t for t in xd + yd if "." in t])
        self.assertIn("5.8", xe)
        self.assertIn("−1.5", ye)
        self.assertFalse([t for t in xe + ye if "," in t])

    def test_log_axis_keeps_its_formatter(self):
        _, y = _labels("de", log=True)
        self.assertTrue(any("10" in t for t in y), y)


class OwnCellText(unittest.TestCase):
    def test_no_empty_space_group_brackets(self):
        import base64
        from werk import bundle as B
        from werk import tools as T
        req = {"tool": "kristall", "req": {"custom": {"name": "Zelle X", "system": "cubic", "centring": "F", "cell": {"a": 4.05},
                                                      "atoms": [{"el": "Al", "x": 0, "y": 0, "z": 0, "occ": 1}]},
                                           "tube": "Cu", "tth_min": 10, "tth_max": 120, "fwhm": 0.1}}
        for lang in ("de", "en"):
            b = B.build({"sections": [req], "lang": lang}, T.Ctx(), {})
            txt = "".join(base64.b64decode(v).decode("utf-8") for k, v in b["files"].items() if k.startswith("text-") and k.endswith(".tex"))
            self.assertIn("Zelle X: a = ", txt)
            self.assertNotIn("()", txt)
            lam = [i["caption"] for i in b["items"] if i.get("kind") == "figure" and "lambda" in i.get("caption", "")]
            self.assertTrue(lam)
            self.assertIn("1,54060" if lang == "de" else "1.54060", lam[0])


if __name__ == "__main__":
    unittest.main()
