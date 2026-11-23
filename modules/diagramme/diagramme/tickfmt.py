"""Tick label text. One function without dependencies: the standalone script export copies its source."""
import math


def fmt_tick(v, mode="fixed", nd=2, pattern="", comma=False):
    """A tick value as text. mode: fixed, scientific, engineering, percent or printf (a pattern checked by doc.check_printf)."""
    if v is None or v != v or v in (float("inf"), float("-inf")):
        return ""
    if mode == "printf":
        s = pattern % v
    elif mode == "percent":
        s = "%.*f %%" % (nd, v * 100.0)
    elif mode == "scientific":
        if v == 0:
            s = "%.*f" % (nd, 0.0)
        else:
            e = int(math.floor(math.log10(abs(v))))
            m = v / 10.0 ** e
            if abs(round(m, nd)) >= 10:
                m, e = m / 10.0, e + 1
            s = "$%.*f\\cdot 10^{%d}$" % (nd, m, e)
            return s.replace(".", "{,}") if comma else s
    elif mode == "engineering":
        if v == 0:
            s = "%.*f" % (nd, 0.0)
        else:
            e = int(math.floor(math.log10(abs(v)) / 3.0)) * 3
            e = max(-24, min(24, e))
            prefix = {-24: "y", -21: "z", -18: "a", -15: "f", -12: "p", -9: "n", -6: "µ", -3: "m", 0: "", 3: "k", 6: "M",
                      9: "G", 12: "T", 15: "P", 18: "E", 21: "Z", 24: "Y"}[e]
            s = "%.*f %s" % (nd, v / 10.0 ** e, prefix)
            s = s.strip()
    else:
        s = "%.*f" % (nd, v)
    if comma:
        s = s.replace(".", ",")
    return s.replace("-", "−")
