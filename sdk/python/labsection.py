"""Report sections of a module: what one section writes into a folio-lab bundle, and the values it describes.

Lifted from the Werkstoffe module (0.9.14) so that a second module (Elektrochemie, ticket EC-10) writes its sections with
the same code (docs/RULES.md rule 2). Nothing here knows a module: the module's own sources, tool names and value groups
come in as class attributes of a subclass (``Sec.refs_cite``, ``Cat.groups``, ``Cat.tool_names``).

- ``ToolError``, ``field``, ``thin``: input checks and display thinning of a tool.
- ``tx``, ``uni``, ``sci``, ``decimal_ticks``, ``draw``, ``plain``: text and figures of a report.
- ``Sec``: collects methods, results, figures, tables, values and data of one section.
- ``Cat``: writes values with group, symbol, equation and the equation with numbers.
- ``Parts``: the parts of a composed figure (labcompose).
- ``ref_*``: the sources every module shares (labcite.SHARED, labcalc.sources).
"""
from __future__ import annotations

import math
import re

import labcite
from labbundle import _UNI, Bundle, booktabs, num, slugify, tex_escape

MAX_POINTS = 6000
NG = "Angaben nicht am Original geprüft"            # note of a source not checked against the original


# ----------------------------------------------------------------------------- Inputs of a tool
class ToolError(ValueError):
    """An input the tool cannot use; the message is shown on the page."""


def field(v, name: str, lo: float | None = None, hi: float | None = None, default=None) -> float:
    """A number field of a request: empty gives ``default`` (or an error), out of [lo, hi] is an error."""
    if v in (None, ""):
        if default is not None:
            return float(default)
        raise ToolError(f"{name} fehlt")
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ToolError(f"{name} ist keine Zahl") from None
    if not math.isfinite(x) or (lo is not None and x < lo) or (hi is not None and x > hi):
        raise ToolError(f"{name} = {x:g} ausserhalb des zulässigen Bereichs")
    return x


def thin(x, *ys, n: int = MAX_POINTS):
    """For display: at most n points (min and max of each stretch, so that spikes stay visible)."""
    import numpy as np
    x = np.asarray(x, float)
    if len(x) <= n:
        return [x.tolist()] + [np.asarray(y, float).tolist() for y in ys]
    B = n // 2
    edges = np.linspace(0, len(x), B + 1).astype(int)
    idx = []
    ref = np.asarray(ys[0], float)
    for a, b in zip(edges[:-1], edges[1:]):
        if b <= a:
            continue
        seg = ref[a:b]
        i0, i1 = a + int(np.argmin(seg)), a + int(np.argmax(seg))
        idx += sorted({i0, i1})
    idx = np.array(sorted(set(idx)))
    return [x[idx].tolist()] + [np.asarray(y, float)[idx].tolist() for y in ys]


def check_request(o) -> None:
    """NaN or ∞ in a request is never a valid input."""
    if isinstance(o, float):
        if not math.isfinite(o):
            raise ToolError("Eingabe enthält einen ungültigen Zahlenwert")
    elif isinstance(o, dict):
        for v in o.values():
            check_request(v)
    elif isinstance(o, list):
        for v in o:
            check_request(v)


def call_tool(fn, name: str, req: dict, ctx, errors=(ToolError,), log: str = "lab"):
    """Run a tool ``fn(req, ctx)``: the module's own errors pass through; an empty field, text instead of a number or
    a value outside the domain becomes one readable ToolError (the detail goes to the log)."""
    import logging

    import numpy as np
    check_request(req or {})
    try:
        return fn(req or {}, ctx)
    except errors:
        raise
    except (TypeError, ValueError, ArithmeticError, np.linalg.LinAlgError) as e:
        logging.getLogger(log).info("%s: %s: %s", name, type(e).__name__, e)
        raise ToolError("Eingabe unvollständig oder nicht auswertbar: bitte die Felder prüfen."
                        if (req or {}).get("lang") != "en" else "Input incomplete or not computable: please check the fields.") from e


# ----------------------------------------------------------------------------- Shared sources
def ref_known(key: str) -> bool:
    from labcalc import sources as S
    return key in labcite.SHARED or key in S.REFS


def ref_rec(key: str) -> dict:
    """Source record from labcite.SHARED or labcalc.sources."""
    from labcalc import sources as S
    if key in labcite.SHARED:
        return dict(labcite.SHARED[key])
    if key in S.REFS:
        return S.ref(key)
    raise KeyError(f"Quelle {key} unbekannt")


def ref_cite(b, keys) -> list[str]:
    """Write the shared sources into the bundle's literature; the keys written (unknown ones are left out)."""
    out = []
    for k in [keys] if isinstance(keys, str) else (keys or []):
        if k and ref_known(k) and k not in out:
            labcite.to_bib(b, k, ref_rec(k))
            out.append(k)
    return out


def ref_listing(keys, lang: str = "de") -> list[dict]:
    """For the page: key, short form and full reference of each shared source."""
    out = []
    for k in keys or []:
        if ref_known(k):
            r = ref_rec(k)
            out.append({"key": k, "short": labcite.short(r, lang), "text": labcite.text(r, lang),
                        "unchecked": NG in (r.get("note") or "")})
    return out


# ----------------------------------------------------------------------------- Text
EXTRA = {"ε̇": r"$\dot\varepsilon$", "η": r"$\eta$", "κ": r"$\kappa$", "½": r"$\frac{1}{2}$", "⅓": r"$\frac{1}{3}$",
         "⅔": r"$\frac{2}{3}$", "ϑ": r"$\vartheta$", "Θ": r"$\Theta$", "′": "'", "″": r"\ensuremath{^{\prime\prime}}", "⁄": "/", "Å": r"\AA{}", "≠": r"$\neq$",
         "₁₂": r"$_{12}$"}


def tx(s) -> str:
    """Plain text (labels, captions) as LaTeX, with the symbols tex_escape does not know."""
    s = str(s)
    for k, v in EXTRA.items():
        s = s.replace(k, "\x00" + str(list(EXTRA).index(k)) + "\x01")
    out = tex_escape(s)
    return re.sub("\x00(\\d+)\x01", lambda m: EXTRA[list(EXTRA)[int(m.group(1))]], out)


UNI_ONLY = {k: v for k, v in {**_UNI, **EXTRA}.items() if k not in "<>" and not k.isascii()}


def uni(s: str) -> str:
    """Unicode characters outside $…$ as LaTeX (LaTeX commands stay as they are)."""
    parts = re.split(r"(?<!\\)\$", s)
    for i in range(0, len(parts), 2):
        p = parts[i]
        for k in sorted(UNI_ONLY, key=len, reverse=True):
            if k in p:
                p = p.replace(k, UNI_ONLY[k])
        parts[i] = p
    return "$".join(parts).replace("$$", "")


def sci(v: float, lang: str, nd: int = 2) -> str:
    """Number for LaTeX text, small and large ones as a·10^n."""
    if v is None:
        return "--"
    if v == 0:
        return "0"
    e = int(f"{v:e}".split("e")[1])
    if -3 <= e <= 4:
        return num(v, max(nd, -e + 1), lang)
    return num(v / 10 ** e, nd, lang) + f"\\,$\\cdot$\\,10$^{{{e}}}$"


def sortkey(b: Bundle, n0: int, text: str):
    """Sort key of an entry just added without an author (otherwise a BibTeX warning). Not passed as the argument
    key=: that clashes with the parameter key of add_citation."""
    if len(b.bib) > n0:
        b.bib[-1] = b.bib[-1].replace(",\n", f",\n  key = {{{tex_escape(text)}}},\n", 1)


def file_cite(s: "Sec", it: dict) -> str:
    """A loaded data file as a literature entry; the citation."""
    key = "data-" + slugify(it["name"], 30)
    if s.inc.get("citations", True):
        n0 = len(s.b.bib)
        s.b.add_citation(key, "misc", title=tex_escape(it["name"]),
                         howpublished=s.L("Messdatei", "Data file"))
        sortkey(s.b, n0, it["name"])
    return f"~\\cite{{{key}}}"


def unchecked(s: "Sec", res) -> str:
    """Note when source details were not checked against the original."""
    if any(r.get("unchecked") for r in res.get("refs") or []):
        return s.L(" Einzelne Quellenangaben sind als nicht am Original geprüft gekennzeichnet.",
                   " Some source details are marked as not checked against the original.")
    return ""


# ----------------------------------------------------------------------------- Figures
def decimal_ticks(fig, lang: str) -> None:
    """Tick labels of the linear axes with the decimal mark of the report language (comma in German) and a true minus.
    Log axes and axes with their own labels (categories, text) keep their formatter."""
    from matplotlib.ticker import ScalarFormatter

    import labstyle
    for ax in fig.axes:
        x = ax.get_xscale() == "linear" and isinstance(ax.xaxis.get_major_formatter(), ScalarFormatter)
        y = ax.get_yscale() == "linear" and isinstance(ax.yaxis.get_major_formatter(), ScalarFormatter)
        if x or y:
            labstyle.comma_ticks(ax, lang, x=x, y=y)


def draw(fn, *args, **kw):
    """Drawing function with ``show`` and ``options`` for a figure with parts (labcompose)."""
    def make(show=None, options=None):
        return fn(*args, show=show, options=options, **kw)
    return make


def plain(fn, *args, **kw):
    """Drawing function for a figure without parts: it can be redrawn, as a second image it stays a vector graphic."""
    def make(show=None, options=None):
        return fn(*args, **kw)
    return make


def close(fig) -> None:
    import matplotlib.pyplot as plt
    plt.close(fig)


# ----------------------------------------------------------------------------- Section
class Sec:
    """Collects what a section writes. ``refs_cite(b, keys)`` writes the module's sources (default: the shared ones)."""

    refs_cite = staticmethod(ref_cite)

    def __init__(self, b: Bundle, lang: str, inc: dict, pid: str, ctx):
        self.b, self.lang, self.inc, self.pid, self.ctx = b, lang, inc, pid, ctx
        self.m: list[str] = []          # methods
        self.r: list[str] = []          # results
        self.vals: list[tuple] = []
        self.own: list[str] = []        # keys of own sources (free text of the user), already in the literature

    @property
    def de(self):
        return self.lang == "de"

    def L(self, de, en):
        return de if self.de else en

    def id(self, s):
        return f"{self.pid}-{s}" if s else self.pid

    def cite(self, keys) -> list[str]:
        if not self.inc.get("citations", True):
            return []
        keys = [keys] if isinstance(keys, str) else list(keys or [])
        out = self.refs_cite(self.b, [k for k in keys if k not in self.own])
        return out + [k for k in keys if k in self.own and k not in out]

    def own_cite(self, name: str, src: str) -> str:
        """Own source (free text) as a literature entry; returns the key, empty without a source."""
        if not src or not self.inc.get("citations", True):
            return ""
        key = "own-" + slugify(src, 30)
        if key not in self.own:
            m = re.search(r"https?://\S+", src)
            url = m.group(0).rstrip(".,;)") if m else ""
            title = (src.replace(url, "").strip(" ,;:-") if url else src) or url
            rec = labcite.from_legacy(title, url=url)
            n0 = len(self.b.bib)
            labcite.to_bib(self.b, key, rec)
            sortkey(self.b, n0, src[:40])
            self.own.append(key)
        return key

    def own_cite_rec(self, name: str, rec) -> str:
        """Structured source record of an own library entry as a literature entry; the key, empty without a usable record."""
        if not rec or not isinstance(rec, dict) or labcite.errors(rec) or not self.inc.get("citations", True):
            return ""
        key = "own-" + slugify(name, 30)
        if key not in self.own:
            n0 = len(self.b.bib)
            labcite.to_bib(self.b, key, rec)
            sortkey(self.b, n0, name[:40])
            self.own.append(key)
        return key

    def c(self, keys) -> str:
        k = self.cite(keys)
        return f"~\\cite{{{','.join(k)}}}" if k else ""

    def _ticked(self, make, has_parts: bool):
        """Drawing function for add_figure/add_panel: decimal mark of the language; without parts ``show`` does not count."""
        lang = self.lang

        def draw_(show=None, options=None):
            f = make(show=show if has_parts else None, options=options)
            decimal_ticks(f, lang)
            return f
        return draw_

    def fig(self, f, id, caption, cites=None, width="0.8", parts=None, options=None, presets=None, name=None, lead=None):
        """``f``: function ``(show=None, options=None)`` (can be redrawn, see labcompose) or a finished figure
        (3D views; it can only go next to another as an image). Sources of a part come after those of the figure."""
        drawn = hasattr(f, "savefig")
        if not self.inc.get("figures", True):
            if drawn:
                close(f)
            return
        keys = self.cite(cites or [])
        cleaned = [{**p, "cites": self.cite(p.get("cites") or [])} for p in parts or []]
        if drawn:
            decimal_ticks(f, self.lang)
        self.b.add_figure(f if drawn else self._ticked(f, bool(cleaned)), self.id(id), caption, width=width, dpi=150, cites=keys,
                          steps=[self.pid], parts=cleaned or None, options=options, presets=presets, name=name, parts_lead=lead)

    def panel(self, make, id, name, caption, parts=None, options=None):
        """A drawing that can only be chosen as the second image of a figure."""
        if self.inc.get("figures", True):
            self.b.add_panel(self._ticked(make, bool(parts)), self.id(id), name, caption, parts=parts or None, options=options,
                             steps=[self.pid])

    def warn(self, msg: str, where: str = ""):
        """What is missing or doubtful in the report goes into ``bundle["warnings"]`` and to stderr (never silent)."""
        self.b.warn(msg, where=where or self.pid)

    def try_fig(self, draw_, id, caption, cites=None, width="0.8", redraw=False) -> bool:
        """Figure that may fail: ``draw_()`` returns the figure; an error is reported as a warning.
        ``redraw``: a 2D drawing that can be redrawn afterwards (as a second image it stays a vector graphic)."""
        try:
            f = draw_()
        except Exception as e:  # noqa: BLE001 - every error is reported, not swallowed
            self.warn(f"Abbildung „{id}“ nicht gezeichnet / figure not drawn: {type(e).__name__}: {e}")
            return False
        if redraw:
            close(f)
            f = plain(draw_)
        self.fig(f, id, caption, cites=cites, width=width)
        return True

    def table(self, id, head, rows, align, caption, cites=None, notes="", small=False):
        if self.inc.get("tables", True) and rows:
            self.b.add_table(self.id(id), booktabs([tx(h) for h in head], rows, align, small=small, escape_header=False),
                             caption, notes=notes, cites=self.cite(cites or []), steps=[self.pid])

    def val(self, key, label, v, nd=2, unit="", text=None):
        if v is None:
            return None
        k = re.sub(r"[^A-Za-z0-9-]+", "-", f"{self.pid}-{key}").strip("-")
        self.vals.append((k, tx(label), num(v, nd, self.lang, unit), text if text is not None else f"{v:.{nd}f} {unit}".strip()))
        return f"\\labval{{{self.b.slug}}}{{{k}}}"

    def alias(self, old, key, warning=""):
        """An older value key stays valid in existing reports (labbundle add_value_alias)."""
        full = lambda x: re.sub(r"[^A-Za-z0-9-]+", "-", f"{self.pid}-{x}").strip("-")  # noqa: E731
        self.b.add_value_alias(full(old), full(key), warning.format(pid=self.pid) if warning else "")

    def unc(self, res: dict):
        """Measurement uncertainty: values ± U, budget tables and a methods sentence with sources."""
        rs = [dict(v, name=self.id("" if k == self.pid else k.lower())) for k, v in (res.get("unc") or {}).items()
              if isinstance(v, dict) and not v.get("error") and v.get("value") is not None]
        if not rs:
            return
        from labcalc import uncertainty as UN
        o = UN.to_report(self.b, rs, self.lang)
        if o["latex"]:
            self.m.append(o["latex"])

    def data(self, id, header, rows, desc, labels=None, plot=None):
        if self.inc.get("data", True) and rows:
            self.b.add_data_csv(self.id(id), header, rows, desc, labels=labels or {}, plot=plot or {})

    def curve(self, id, cols, columns, desc, labels=None, plot=None):
        """The points behind a figure as a data item (IN-9): ``columns`` are equal-length sequences, one per column name in
        ``cols``; a row with a missing or non-finite number is left out. ``desc`` is plain text (escaped here)."""
        rows = []
        for vals in zip(*[list(c) for c in columns]):
            try:
                r = [float(v) for v in vals]
            except (TypeError, ValueError):
                continue
            if all(math.isfinite(v) for v in r):
                rows.append(r)
        self.data(id, list(cols), rows, tx(desc), labels=labels,
                  plot=plot or ({"x": cols[0], "y": cols[1]} if len(cols) > 1 else {}))

    def finish(self):
        self.m = [uni(x) for x in self.m]
        self.r = [uni(x) for x in self.r]
        if self.inc.get("values", True) and self.vals:
            self.b.add_values(self.vals)


# ----------------------------------------------------------------------------- Values
GROUPS = {"unsicherheit": ("Messunsicherheit", "Measurement uncertainty")}
EQ_R2 = r"R^2 = 1 - \frac{\sum_i (y_i - \hat y_i)^2}{\sum_i (y_i - \bar y)^2}"


def finite(v):
    """v as a finite number, else None."""
    if v is None or isinstance(v, str):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def decimals(v, digits: int = 4) -> int:
    """Decimal places for ``digits`` significant digits."""
    v = finite(v)
    if not v:
        return 1
    s = f"{v:.{digits}g}"                        # like the property card: {:.4g}, without trailing zeros
    return len(s.split(".")[1]) if "." in s and "e" not in s else 0


def v4(x) -> tuple:
    """Number with four significant digits for an equation with numbers."""
    return (x, decimals(x))


class Cat:
    """Writes values and their description; a key the bundle already has is not created again.
    ``groups``: group id → (German, English); ``tool_names``: tool → (German, English) for values without a group."""

    groups: dict = GROUPS
    tool_names: dict = {}

    def __init__(self, s):
        self.s, self.b, self.pid, self.lang, self.de = s, s.b, s.pid, s.lang, s.lang == "de"
        self._tx, self._sci = tx, sci
        self.have = {v["key"] for v in s.b.values}
        self.g = ""

    def names(self) -> dict:
        """Tool names of the module (a subclass may read them late, against an import cycle)."""
        return self.tool_names

    def use(self, group: str) -> None:
        """Group of the following values."""
        self.g = group

    def t(self, de: str, en: str) -> str:
        return de if self.de else en

    def key(self, k: str) -> str:
        """Like Sec.val: so ``say`` finds the value of the section."""
        return re.sub(r"[^A-Za-z0-9-]+", "-", f"{self.pid}-{k}").strip("-")

    def n(self, v, nd: int = 3) -> str:
        """Number for an equation with numbers."""
        x = float(v)
        if x != 0 and (abs(x) < 0.5 * 10 ** -nd or abs(x) >= 1e6):
            m, e = f"{x:.2e}".split("e")
            s = m + r"\cdot 10^{" + str(int(e)) + "}"
        else:
            s = f"{x:.{nd}f}"
            if s.startswith("-") and not s.strip("-0."):
                s = s[1:]
        return s.replace(".", "{,}") if self.de else s

    def f(self, template: str, *vals) -> str:
        """Equation with numbers: every # becomes a value (number or (number, places)). If a number is missing, there is
        no equation with numbers. Negative numbers and powers of ten before an exponent go in parentheses."""
        parts = template.split("#")
        if len(parts) != len(vals) + 1:
            raise ValueError(f"equation template needs {len(parts) - 1} numbers: {template}")
        out = parts[0]
        for tail, item in zip(parts[1:], vals):
            x, nd = item if isinstance(item, tuple) else (item, 3)
            x = finite(x)
            if x is None:
                return ""
            t = self.n(x, nd)
            negative = t.startswith("-")
            before = out.rstrip()[-1:]
            power = tail.lstrip().startswith("^")
            if (negative and (power or before not in ("", "=", "(", "{", "["))) or (power and r"\cdot" in t):
                t = "(" + t + ")"
            out += t + tail
        return out

    def _math(self, s: str) -> str:
        """Decimal mark of the language also in the fixed numbers of an equation."""
        return re.sub(r"(?<=\d)\.(?=\d)", "{,}", s) if self.de else s

    def _info(self, group: str, sym: str, eq: str, eqn: str, kind: str = "") -> dict:
        g = group or self.g
        d = {}
        if g:
            d["group"] = self.groups[g][0 if self.de else 1] if g in self.groups else g      # else already the name
        if sym:
            d["sym"] = self._math(sym)
        if eq:
            d["eq"] = self._math(eq)
        if eqn:
            d["eqn"] = self._math(eqn)
        if kind:                                     # not computed: measured, input, literature, count
            d["kind"] = kind
        return d

    def add(self, key, label, value, nd=2, unit="", sym="", eq="", eqn="", group="", kind="") -> bool:
        k = self.key(key)
        if re.search(r"-eqn?$", k):                  # ...-eq and ...-eqn are the equations of a value
            k += "-v"
        v = finite(value)
        if k in self.have or v is None:
            return False
        info = self._info(group, sym, eq, eqn, kind)
        if v != 0 and (abs(v) < 0.5 * 10 ** -nd or abs(v) >= 1e7):    # else it would read 0,00
            tex = self._sci(v, self.lang) + (r"\," + self._tx(unit) if unit else "")
            self.b.add_values([(k, self._tx(label), tex, f"{v:.3e} {unit}".strip())])
            self.b.describe_values({k: {"num": v, "unit": unit, **info}})
        else:
            self.b.add_value(k, self._tx(label), v, nd, unit, **info)
        self.have.add(k)
        return True

    def say(self, key, sym="", eq="", eqn="", num=None, unit="", group="", kind="") -> None:
        k = self.key(key)
        if k not in self.have:
            return
        d = self._info(group, sym, eq, eqn, kind)
        if unit:
            d["unit"] = unit
        if finite(num) is not None:
            d["num"] = finite(num)
        self.b.describe_values({k: d})

    def finish(self, tool: str) -> None:
        """What else the section wrote (measurement uncertainty) also goes into a group."""
        i = 0 if self.de else 1
        info = {}
        for v in self.b.values:
            if v["key"].startswith(self.pid + "-") and not v.get("group"):
                name = self.groups["unsicherheit"] if re.search(r"-(pm|U|u)$", v["key"]) else self.names()[tool]
                info[v["key"]] = {"group": name[i]}
        self.b.describe_values(info)


def name_section(s, tool: str, res: dict, req: dict, nth: int, used: set, names: dict) -> None:
    """The same tool more than once in a bundle: the groups of each section carry the name of its subject (result or
    request name, material, phase), else "<tool name> <n>"."""
    item = next((x.strip() for x in (res.get("name"), req.get("name"), req.get("material"), req.get("phase"))
                 if isinstance(x, str) and x.strip()), f"{names[tool][0 if s.lang == 'de' else 1]} {nth}")
    if item in used:
        item = f"{item} ({nth})"
    used.add(item)
    stem = s.pid + "-"
    s.b.describe_values({v["key"]: {"group": f"{item}: {v['group']}"} for v in s.b.values
                         if v["key"].startswith(stem) and v.get("group")})


def sse_sst(x, y, a, b) -> tuple:
    """Sums of squares of the line y = a + b x, as the fit computes them."""
    import numpy as np
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    return float(((y - (a + b * x)) ** 2).sum()), float(((y - y.mean()) ** 2).sum())


def r2n(c: Cat, x, y, a, b, r2) -> str:
    """R² with its two sums of squares."""
    sse, sst = sse_sst(x, y, a, b)
    return c.f(r"R^2 = 1 - \frac{#}{#} = #", v4(sse), v4(sst), (r2, 4))


def fit_eqn(c: Cat, line: str, a, b, n, lhs: str, v, nd: int = 4) -> str:
    """Fit line with its coefficients (two # in line), number of points and the quantity sought."""
    return c.f(line + r",\quad n = #,\quad " + lhs + " = #", v4(a), v4(b), (n, 0), (v, nd))


def unc_values(c: Cat, res: dict) -> None:
    """Values of the measurement uncertainty (labcalc writes only number and text): equation of the chosen method."""
    info = {}
    c.use("")                                         # finish sets the group
    for k, r in (res.get("unc") or {}).items():
        if not isinstance(r, dict) or r.get("error") or r.get("value") is None:
            continue
        stem = re.sub(r"[^A-Za-z0-9-]", "-", c.s.id("" if k == c.pid else str(k).lower())).strip("-") or "y"
        y, u, n_in = r["value"], r.get("u"), len(r.get("budget") or [])
        if r.get("method") in ("gum", "gauss"):
            info[f"{stem}-pm"] = c._info("", "", r"Y = y \pm U", c.f(r"Y = # \pm #", v4(y), v4(r["U"])))
            info[f"{stem}-U"] = c._info("", "", r"U = k\,u_c", c.f(r"U = # \cdot # = #", (r["k"], 3), v4(u), v4(r["U"])))
            eq_u = (r"u_c = \sqrt{\sum_{i,j} c_i u_i\,r_{ij}\,c_j u_j}" if r["method"] == "gum" else r"u_c = \sqrt{\sum_i (c_i u_i)^2}")
            info[f"{stem}-u"] = c._info("", "", eq_u, c.f(r"n = #,\quad u_c = \sqrt{#} = #", (n_in, 0), v4(u * u), v4(u)))
        else:
            info[f"{stem}-pm"] = c._info("", "", r"Y = y\;[y_{\mathrm{lo}};\,y_{\mathrm{hi}}]",
                                         c.f(r"Y = #\;[#;\,#]", v4(y), v4(r.get("lo")), v4(r.get("hi"))))
            if u is not None:
                eq_u = r"u = \sqrt{\frac{1}{M - 1}\sum_k (y_k - \bar y)^2}"
                info[f"{stem}-u"] = c._info("", "", eq_u, eq_u + c.f(" = #", v4(u)))
    c.b.describe_values({k: d for k, d in info.items() if k in c.have})


# ----------------------------------------------------------------------------- The bundle of a report request
def build_bundle(request: dict, ctx, files: dict, *, module: str, module_name: tuple, title_prefix: tuple, names: dict,
                 writers: dict, run, extend, name_section=None, sec=Sec) -> dict:
    """A report request {"sections": [{"tool", "req"}], "lang", "include", "title", "slug", "device"} as a bundle.

    Each section is computed with the same ``run(tool, req, ctx)`` as on the page and written by ``writers[tool](s, res,
    req)``; ``extend(s, tool, res, req)`` adds its values. The section id (``pid``) is the tool, from the second section
    of the same tool on with a number (``elektrochemie2``); value keys are ``<pid>-<key>``. ``name_section(s, tool, res,
    req, nth, used)`` names the value groups when a tool appears more than once. ``module_name``, ``title_prefix`` and
    each entry of ``names``: (German, English)."""
    from labbundle import step_tag
    lang = request.get("lang") if request.get("lang") in ("de", "en") else "de"
    i = 0 if lang == "de" else 1
    inc = {"figures": True, "tables": True, "values": True, "data": True, "citations": True, "text": True,
           **(request.get("include") or {})}
    if inc["text"]:
        inc["values"] = inc["citations"] = True
    secs = [x for x in (request.get("sections") or []) if x.get("tool") in writers]
    if not secs:
        raise ToolError("Kein Abschnitt für den Bericht")
    labels = [names[x["tool"]][i] for x in secs]
    title = request.get("title") or (title_prefix[i] + ", ".join(dict.fromkeys(labels)))
    b = Bundle(module=module, module_name=module_name[i], title=title, lang=lang,
               slug=request.get("slug") or None, summary=" · ".join(dict.fromkeys(labels)))
    b.use_device(request.get("device"), cite=inc.get("citations", True))
    count: dict[str, int] = {}
    named: set = set()
    methods, results, pids = [], [], []
    for x in secs:
        tool = x["tool"]
        count[tool] = count.get(tool, 0) + 1
        pid = tool if count[tool] == 1 else f"{tool}{count[tool]}"
        req = {**(x.get("req") or {}), "lang": lang}
        res = run(tool, req, ctx)
        s = sec(b, lang, inc, pid, ctx)
        mark = b.added_mark()
        writers[tool](s, res, req)
        s.finish()
        if inc.get("values", True):
            extend(s, tool, res, req)                   # everything figure and table show, also as a value
            if name_section and sum(1 for y in secs if y["tool"] == tool) > 1:
                name_section(s, tool, res, req, count[tool], named)
        b.needs_since(mark, [pid])                      # tables and values belong to the methods text of their tool
        pids.append(pid)
        head = names[tool][i]
        if s.m:
            methods.append(step_tag(pid) + f"\\paragraph{{{tex_escape(head)}}} " + " ".join(s.m) + unchecked(s, res))
        if s.r:
            results.append(f"\\paragraph{{{tex_escape(head)}}} " + " ".join(s.r))
    if inc["text"]:
        if methods:
            b.add_methods(methods, "Methodik" if lang == "de" else "Methods")
        if results:
            b.add_text("ergebnisse", "\n\n".join(results) + "\n", "Ergebnisse" if lang == "de" else "Results", steps=pids)
    b.set_source({**request, "slug": b.slug}, files)
    return b.to_dict()


# ----------------------------------------------------------------------------- Parts of a figure (labcompose)
PART_GROUPS = {"d": ("Daten", "Data"), "f": ("Ausgleich", "Fit"), "m": ("Marken und Grenzen", "Marks and limits"),
               "l": ("Beschriftung", "Labels"), "k": ("Kennzahlen in der Legende", "Key figures in the legend")}


class Parts:
    """Collects the parts of a figure in the language of the report."""

    def __init__(self, lang: str, step: str):
        self.de, self.step = lang == "de", step
        self.out: list[dict] = []

    def t(self, de: str, en: str) -> str:
        return de if self.de else en

    def add(self, pid: str, de: str, en: str, group: str, off: bool = False, parent: str = "", hint: str = "",
            caption: str = "", cites=None, calc: bool = True):
        """``calc``: the part shows a result of the evaluation and needs its methods step."""
        self.out.append({"id": pid, "label": self.t(de, en), "group": self.t(*PART_GROUPS[group]), "off": off, "parent": parent,
                         "hint": hint, "caption": caption, "cites": list(cites or []), "steps": [self.step] if calc else []})

    def key(self, pid: str, de: str, en: str, have=True, cites=None):
        """Key figure as a legend row, off until chosen; without a value no part. ``cites``: where a literature value
        in the row comes from (G-14)."""
        if have:
            self.add(pid, de, en, "k", off=True, hint=self.t("Steht in der Legende", "Shown in the legend"), cites=cites)

    def ids(self) -> set:
        return {p["id"] for p in self.out}

    def spec(self, **kw) -> dict:
        return {"parts": self.out, **{k: v for k, v in kw.items() if v}}
