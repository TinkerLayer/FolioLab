"""Folio Lab bundle toolkit for Python analysis modules.

A *bundle* is what an analysis module hands to the report editor: figures (vector PDF plus a
PNG preview), LaTeX tables, live values, CSV data, citations and ready-made text. The hub
writes it into a report project under ``lab/<slug>/``; the editor inserts the pieces.

Format: see docs/MODULES.md ("folio-lab-bundle/1"). Typical use in a module::

    from labbundle import Bundle, booktabs, tex_escape, num
    b = Bundle(module="ftir", module_name="FTIR", title="FTIR Probe A", lang="en")
    b.add_figure(fig, "spectrum", caption="Absorbance spectrum of sample A")
    b.add_table("peaks", booktabs(["Peak", "Wavenumber"], rows), caption="Assigned peaks")
    b.add_values([("A_max", "Maximum absorbance", num(0.82, 2, "en"), "")])
    b.add_citation("iso-xyz", "misc", title="...", year="2020")
    return b.to_dict()
"""
from __future__ import annotations

import base64
import csv
import io
import math
import os
import re
import unicodedata
from datetime import datetime

FORMAT = "folio-lab-bundle/1"
# Process-wide switch for Bundle.strict_ids. Off for users: a duplicate id is a warning and never blocks a report. The test runner sets
# FOLIO_STRICT_IDS=1 so that a duplicate id in any module fails its suite.
STRICT_IDS = os.environ.get("FOLIO_STRICT_IDS", "").strip().lower() in ("1", "true", "yes", "on")


# ----------------------------------------------------------------------------- text helpers
def slugify(s: str, maxlen: int = 40) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return (s[:maxlen].rstrip("-")) or "result"


# Unicode characters that pdfLaTeX cannot set in text mode, mapped to LaTeX.
_UNI = {
    "σ": r"$\sigma$", "ε": r"$\varepsilon$", "Δ": r"$\Delta$", "δ": r"$\delta$", "μ": r"$\mu$", "µ": r"$\mu$",
    "λ": r"$\lambda$", "ν": r"$\nu$", "π": r"$\pi$", "α": r"$\alpha$", "β": r"$\beta$", "γ": r"$\gamma$",
    "Ω": r"$\Omega$", "θ": r"$\theta$", "τ": r"$\tau$", "ρ": r"$\rho$", "φ": r"$\varphi$",
    "₀": r"$_0$", "₁": r"$_1$", "₂": r"$_2$", "₃": r"$_3$", "²": r"$^2$", "³": r"$^3$", "⁻": r"$^-$", "¹": r"$^1$",
    "′": r"$'$", "″": r"$''$",
    "≈": r"$\approx$", "±": r"$\pm$", "·": r"$\cdot$", "×": r"$\times$", "−": r"$-$", "→": r"$\rightarrow$",
    "≤": r"$\leq$", "≥": r"$\geq$", "°": r"\textdegree{}", "–": "--", "—": "---", "…": r"\dots{}",
    "„": ",,", "“": "``", "”": "''", "‘": "`", "’": "'", "√": r"$\surd$", "∞": r"$\infty$",
    "₄": r"$_4$", "₅": r"$_5$", "₆": r"$_6$", "₇": r"$_7$", "₈": r"$_8$", "₉": r"$_9$", "⁰": r"$^0$", "⁴": r"$^4$",
    "⁵": r"$^5$", "⁶": r"$^6$", "⁷": r"$^7$", "⁸": r"$^8$", "⁹": r"$^9$", "⁺": r"$^+$", "⇌": r"$\rightleftharpoons$",
    "<": r"$<$", ">": r"$>$",
    "≡": r"$\equiv$", "ł": r"\l{}", "Ł": r"\L{}", "ø": r"\o{}", "Ø": r"\O{}",
}
_SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
            "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
            "|": r"\textbar{}"}                        # a raw | is a dash in OT1 (Ag|AgCl in the electrode names)


_SUP = {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9", "⁻": "-",
        "⁺": "+"}
_SUB = {"₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4", "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9"}
_RUN = re.compile("([" + "".join(_SUP) + "]{2,}|[" + "".join(_SUB) + "]{2,})")


def _runs(s: str) -> str:
    """Runs of two or more super-/subscript characters as one group (10⁻⁶ -> $^{-6}$, not $^-^6$)."""
    def rep(m):
        t = m.group(0)
        if t[0] in _SUP:
            return "\x02" + "".join(_SUP[c] for c in t) + "\x03"
        return "\x04" + "".join(_SUB[c] for c in t) + "\x05"
    return _RUN.sub(rep, s)


# Combining accents (ν̃ = ν + U+0303) set as math accents over the base character.
_COMB = {"̃": "tilde", "̂": "hat", "̄": "bar", "̇": "dot", "̈": "ddot", "⃗": "vec"}


def tex_escape(s) -> str:
    """Plain text -> LaTeX text-mode source (special characters, Greek letters and combining accents handled)."""
    out = []
    t = _runs(str(s))
    for i, ch in enumerate(t):
        if ch in _COMB:
            continue
        nxt = t[i + 1] if i + 1 < len(t) else ""
        if nxt in _COMB and (ch.isalpha() or ch in _UNI):
            base = _UNI.get(ch, ch).strip("$")
            out.append(f"$\\{_COMB[nxt]}{{{base}}}$")
        elif ch == "\x02":
            out.append("$^{")
        elif ch == "\x04":
            out.append("$_{")
        elif ch in "\x03\x05":
            out.append("}$")
        elif ch in _SPECIAL:
            out.append(_SPECIAL[ch])
        elif ch in _UNI:
            out.append(_UNI[ch])
        else:
            out.append(ch)
    return "".join(out).replace("$$", "")


def num(v, nd: int = 1, lang: str = "de", unit: str = "") -> str:
    """Number as LaTeX text with the decimal mark of the language and a thin space before the unit."""
    if v is None:
        return "--"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return tex_escape(v)
    if not math.isfinite(f):                # NaN and +-infinity have no digits to print
        return "--"
    s = f"{f:.{nd}f}"
    if s.startswith("-") and not s.strip("-0."):     # -0.00 (a small negative rounded to zero) is printed as 0.00
        s = s[1:]
    if lang == "de":
        s = s.replace(".", ",")
    s = s.replace("-", r"$-$")
    return s + (r"\," + tex_escape(unit) if unit else "")


def _finite(v):
    """v as a float, or None for anything that is not a finite number."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


_PLAIN_NUMBER = re.compile(r"\s*([+\-−]?\d+(?:[.,]\d+)?(?:[eE][+\-]?\d+)?)(?:\s+|(?=[^\d.,])|$)(.*?)\s*")
_PLAIN_UNIT = re.compile(r"(?:1/)?[A-Za-zµμΩ°%‰²³⁻¹·/()^][A-Za-z0-9µμΩ°%‰²³⁻¹·/()^ \-]*")


def value_number(text):
    """(number, unit) of a printed value ("12.3 N", "1,5 %", "0.82"), or None when it is not one number with a unit
    ("3.2 ± 0.1 N", a date, a model name)."""
    m = _PLAIN_NUMBER.fullmatch(str(text or ""))
    if not m or (m.group(2) and not _PLAIN_UNIT.fullmatch(m.group(2))):
        return None
    n = _finite(m.group(1).replace("−", "-").replace(",", "."))
    return None if n is None else (n, m.group(2))


_SUPERSCRIPT = str.maketrans("0123456789-−", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁻")


def latex_text(latex) -> str:
    """A printed LaTeX value as plain text, to read its number from ("3,2000\\,mm$^2$" gives "3,2000 mm²")."""
    s = str(latex or "").replace("{,}", ",")
    s = re.sub(r"\\[,;: ]|~", " ", s)
    s = re.sub(r"\\([%&#])", r"\1", s)
    s = re.sub(r"\^\{?([-−]?\d+)\}?", lambda m: m.group(1).translate(_SUPERSCRIPT), s)
    return re.sub(r"\s+", " ", s.replace("$", "")).strip()


def distinct_names(names) -> list:
    """The names of compared items, each one usable as a group of its own: a repeated name gets its position ("a (1)", "a (3)")."""
    clean = [" ".join(str(n).split()) for n in names]
    return [f"{n} ({i})" if clean.count(n) > 1 else n for i, n in enumerate(clean, 1)]


def tx(s) -> str:
    """Report text to LaTeX: `tex_escape` (None gives an empty string). The one text function of every module; it handles
    Greek letters, sub- and superscripts, combining accents (nu with tilde), the identical-to sign and Polish/Nordic
    letters. Never encodes to Latin-1, so no character becomes `?`."""
    return "" if s is None else tex_escape(s)


def num_or_dash(v, nd: int = 1, lang: str = "de", unit: str = "") -> str:
    """`num`, but `--` for None, NaN and infinity (also numpy scalars)."""
    try:
        if v is None or not math.isfinite(float(v)):
            return "--"
    except (TypeError, ValueError):
        pass
    return num(v, nd, lang, unit)


def _loc_num(s: str, lang: str) -> str:
    s = s.replace("-", r"$-$")
    return s.replace(".", ",") if lang == "de" else s


def fmt_pm(v, u, lang: str = "de", unit: str = "", sig: int = 2, sig_v: int = 6, sci: bool = True,
           math_mode: bool = False) -> tuple[str, str]:
    """Value with its uncertainty as `(latex, plain)`, rounded by the GUM rule (labcalc.uncertainty.round_pm): the
    uncertainty to `sig` significant digits (GUM 7.2.6: 2), the value to the same decimal place; no (or zero, or
    non-finite) uncertainty gives the value alone with `sig_v` significant digits.

        fmt_pm(12.3456, 0.0567, "de", "mm")  ->  ("12,346 $\\pm$ 0,057\\,mm", "12,346 ± 0,057 mm")

    sci: values of 1e5 and above, or below 1e-3, are written with a common power of ten, `(m ± s)·10^e`.
    math_mode: the LaTeX part is math-mode source without `$` signs (`12{,}346 \\pm 0{,}057`), for formula text.
    None for v gives `("--", "--")`."""
    from labcalc.uncertainty import round_pm
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "--", "--"
    if not math.isfinite(v):
        return "--", "--"
    try:
        u = None if u is None else float(u)
    except (TypeError, ValueError):
        u = None
    has_u = u is not None and u > 0 and math.isfinite(u)
    unit_tex = (r"\," + tex_escape(unit)) if unit else ""
    unit_txt = (" " + unit) if unit else ""

    def loc(s):
        if math_mode:
            return s.replace(".", "{,}" if lang == "de" else ".")
        return _loc_num(s, lang)
    pm_tex = r" \pm " if math_mode else r" $\pm$ "
    if not has_u:
        s = f"{v:.{sig_v}g}"
        plain = s.replace(".", ",") if lang == "de" else s
        if "e" in s:
            mant, ex = s.split("e")
            e = int(ex)
            lx = loc(mant) + (r" \cdot 10^{%d}" % e if math_mode else r"$\cdot 10^{%d}$" % e)
        else:
            lx = loc(s)
        return lx + ("" if math_mode else unit_tex), plain + unit_txt
    if sci and (abs(v) >= 1e5 or (0 < abs(v) < 1e-3)):
        last = math.floor(math.log10(u)) - (sig - 1)
        ev = max(math.floor(math.log10(abs(v))), last + 1)
        d = max(0, ev - last)
        m, mu = v / 10.0 ** ev, u / 10.0 ** ev
        ms, us = f"{m:.{d}f}", f"{mu:.{d}f}"
        lx = f"({loc(ms)}{pm_tex}{loc(us)})" + (r"\cdot 10^{%d}" % ev if math_mode else r"$\cdot 10^{%d}$" % ev)
        pl =f"({ms.replace('.', ',') if lang == 'de' else ms} ± {us.replace('.', ',') if lang == 'de' else us})·10^{ev}"
        return lx + ("" if math_mode else unit_tex), pl + unit_txt
    ys, us, d = round_pm(v, u, sig)
    lx = loc(ys) + pm_tex + loc(us)
    pl = f"{ys} ± {us}"
    if lang == "de":
        pl = pl.replace(".", ",")
    return lx + ("" if math_mode else unit_tex), pl + unit_txt


def eq_needs(b, at: tuple, steps) -> None:
    """User-defined equations: the tables, values and budgets added since `at` (= `b.added_mark()`) need the equation
    block of the methods text. Was `_eq_needs` in the TGA and Zugversuch bundle modules."""
    steps = [str(s) for s in steps]
    for it in b.items[at[0]:]:
        if it.get("kind") == "table":
            it["needs"] = {"steps": list(steps)}
    b.needs_since(at, steps)


def cite_keys(*groups) -> list[str]:
    """Citation keys from several lists/strings ("a,b"), in order, without duplicates or blanks."""
    out: list[str] = []
    for g in groups:
        for k in ([g] if isinstance(g, str) else (g or [])):
            for part in str(k).split(","):
                part = part.strip()
                if part and part not in out:
                    out.append(part)
    return out


def cite(keys, sep: str = "~") -> str:
    """``~\\cite{a,b}`` (empty string without keys)."""
    keys = cite_keys(keys)
    return f"{sep}\\cite{{{','.join(keys)}}}" if keys else ""


def cite_caption(caption: str, keys) -> str:
    """Caption with the sources of what it shows: ``... field of group X~\\cite{a,b}.``

    Figures and tables that show third-party data (reference spectra, material values, standards) carry their
    citations in the caption, so inserting only that figure or table into a report still cites its sources."""
    c = cite(keys)
    if not c:
        return caption
    s = caption.rstrip()
    if s.endswith("."):
        return s[:-1] + c + "."
    return s + c


def join_list(frags, lang: str = "de") -> str:
    """"A, B und C" / "A, B and C"."""
    frags = [f for f in frags if f]
    if len(frags) <= 1:
        return "".join(frags)
    return ", ".join(frags[:-1]) + (" und " if lang == "de" else " and ") + frags[-1]


def clean_parts(parts) -> list[dict]:
    """Parts of a figure as declared by a module (see add_figure), checked: {id, label, cites, steps, caption, note,
    match} and, for the composing window, {group, off, parent, hint} (labcompose)."""
    out, seen = [], set()
    for p in parts or []:
        if not isinstance(p, dict) or not p.get("id") or str(p["id"]) in seen:
            continue
        pid = str(p["id"])
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,59}", pid):
            raise ValueError(f"part id must be alphanumeric (with _ . : -): {pid!r}")
        seen.add(pid)
        m = p.get("match") or []
        out.append({"id": pid, "label": str(p.get("label") or pid), "cites": cite_keys(p.get("cites")),
                    "steps": [str(s) for s in (p.get("steps") or []) if s], "caption": str(p.get("caption") or ""),
                    "note": str(p.get("note") or ""), "list": str(p.get("list") or ""),
                    "match": [m] if isinstance(m, str) else [str(x) for x in m],
                    "group": str(p.get("group") or ""), "off": bool(p.get("off")),
                    "parent": str(p.get("parent") or ""), "hint": str(p.get("hint") or "")})
    return out


def compose_caption(caption: str, cites, parts=(), shown=None, lang: str = "de", lead: str | None = None):
    """Caption and citations of a figure from what it shows. Returns (caption, cite keys).

    ``caption`` is the sentence about what is always shown; ``{parts}`` in it marks where the inline fragments of the
    shown parts go (" mit A, B und C"; without the mark they go before the final full stop). ``lead`` is the word
    before the list ("mit"/"with" by language; "" for fragments with their own preposition; one starting with a comma
    is set without a space before it, ", with"). A part's ``note`` is a
    sentence added after the caption. A part's citations follow its fragment (or its note); a part with neither adds
    them to the end of the caption, with the figure's own ``cites``. ``shown``: {part id: bool}, missing = shown."""
    shown = shown or {}
    # "{?part|words}": words that are only true while that part is shown ("by phase" without the phase colours is wrong)
    caption = re.sub(r"\{\?([A-Za-z0-9_.:-]+)\|([^{}]*)\}", lambda m: m.group(2) if shown.get(m.group(1), True) else "", caption)
    vis = [p for p in parts if shown.get(p["id"], True)]
    frags, notes, tail, lists = [], [], list(cite_keys(cites)), {}
    for p in vis:
        if p.get("caption"):
            frags.append(p["caption"] + ("" if p.get("note") else cite(p["cites"])))
        if p.get("note") and p.get("list"):     # parts with the same ``list`` share one sentence: "<list> A, B und C."
            if p["list"] not in lists:
                lists[p["list"]] = []
                notes.append(lists[p["list"]])
            lists[p["list"]].append(p["note"] + cite(p["cites"]))
        elif p.get("note"):
            notes.append(cite_caption(p["note"], p["cites"]))
        if not p.get("caption") and not p.get("note"):
            tail += p["cites"]
    for head, items in lists.items():
        notes[next(i for i, x in enumerate(notes) if x is items)] = f"{head} {join_list(items, lang)}."
    lead = lead if lead is not None else ("mit" if lang == "de" else "with")
    pre = lead if lead[:1] in ",;:" else (" " + lead if lead else "")
    ins = (pre + " " + join_list(frags, lang)) if frags else ""
    text = caption.rstrip()
    if "{parts}" in text:
        text = text.replace("{parts}", ins)
    elif ins:
        text = (text[:-1] + ins + ".") if text.endswith(".") else text + ins
    text = cite_caption(text, tail)
    if notes:
        text = text.rstrip() + " " + " ".join(n.strip() for n in notes)
    keys = cite_keys(cites, *[p["cites"] for p in vis])
    return text, keys


def _option_caption(caption: str, options, spec, cites, parts, shown, lang: str, lead):
    """compose_caption of a caption with option words; a sentence about left-out fit points follows the citations."""
    import labcompose
    on = shown or {}
    words = re.sub(r"\{\?([A-Za-z0-9_.:-]+)\|([^{}]*)\}", lambda m: m.group(2) if on.get(m.group(1), True) else "",
                   labcompose.option_words(caption, options, spec))
    words, after = labcompose.points_apart(words, options, spec)
    text, keys = compose_caption(words, cites, parts, shown, lang, lead)
    return text.rstrip() + after if after else text, keys


def booktabs(header: list[str], rows: list[list[str]], align: str | None = None, small: bool = False,
             escape_header: bool = True) -> str:
    """A complete tabular with booktabs rules. Cells are taken as LaTeX source (escape them yourself)."""
    n = len(header)
    align = align or ("l" + "r" * (n - 1))
    head = " & ".join(tex_escape(h) if escape_header else h for h in header)
    lines = [r"\small" if small else "", rf"\begin{{tabular}}{{{align}}}", r"\toprule", head + r" \\", r"\midrule"]
    lines += [" & ".join(str(c) for c in row) + r" \\" for row in rows]
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(x for x in lines if x) + "\n"


VALUE_KINDS = ("measured", "input", "literature", "count", "script")    # numbers without a formula here (describe_values)


def disclosure_gaps(values) -> dict:
    """What result disclosure (docs/RULES.md, rule 11) cannot explain yet. ``no_values``: an equation without the numbers put
    in. ``no_equation``: neither an equation nor a kind that says why there is none."""
    vals = [v for v in values or [] if isinstance(v, dict)]
    return {"no_values": [v["key"] for v in vals if v.get("eq") and not v.get("eqn")],
            "no_equation": [v["key"] for v in vals if not v.get("eq") and v.get("kind") not in VALUE_KINDS]}


def bib_entry(key: str, entry_type: str = "misc", **fields) -> str:
    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields.items() if v not in (None, ""))
    return f"@{entry_type}{{{key},\n{body}\n}}\n"


_MODULES: dict | None = None


def module_info(module: str) -> dict:
    """module.json of a module (name, name_en, version) from the modules/ folder next to the SDK; {} if not found."""
    global _MODULES
    if _MODULES is None:
        import json as _json
        from pathlib import Path
        _MODULES = {}
        for p in (Path(__file__).resolve().parents[2] / "modules").glob("*/module.json"):
            try:
                d = _json.loads(p.read_text(encoding="utf-8"))
                _MODULES[str(d.get("id") or p.parent.name)] = d
            except (OSError, ValueError):
                pass
    return _MODULES.get(module, {})


# a sentence that names the standard the evaluation follows (ISO 6892-1, ASTM E1131, DIN EN …, or a cite key like it)
_STD_RE = re.compile(r"\b(ISO|ASTM|DIN|EN|IEC|VDI|ICTAC|JIS)[\s~]?[A-Z]?[\s~]?\d"
                     r"|\\cite[a-z]*\{[^}]*\b(?i:iso|astm|din|en|iec|vdi|ictac|jis)[-\d]")
_SOFT_RE = re.compile(r"Folio[\s~]*Lab")
SHORT_MAX = 3


def short_steps(steps: list) -> set:
    """Ids of the Short methods text (at most SHORT_MAX sentences): what was measured (the first sentence), the
    standard the evaluation follows (the first later sentence naming or citing one) and the software with its version
    and citation. A module that marks steps as short itself keeps its choice (cut to SHORT_MAX)."""
    plain = [s for s in steps if not s.get("eq")]
    own = [s["id"] for s in plain if s.get("own_short")]
    if own:
        return set(own[:SHORT_MAX])
    pick = []
    if plain:
        pick.append(plain[0]["id"])
    std = next((s for s in plain[1:] if _STD_RE.search(s["text"]) and not _SOFT_RE.search(s["text"])), None)
    if std:
        pick.append(std["id"])
    soft = next((s for s in plain if _SOFT_RE.search(s["text"])), None)
    if soft and soft["id"] not in pick:
        pick.append(soft["id"])
    return set(pick[:SHORT_MAX])


def _step_title(tex: str, words: int = 7) -> str:
    """Readable title of a methods step: its first words without LaTeX."""
    s = re.sub(r"~?\\cite[a-z]*\{[^}]*\}", "", tex)
    s = re.sub(r"\\labval\{[^}]*\}\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?\{([^{}]*)\}", r"\2", s)
    s = re.sub(r"\\[a-zA-Z]+", "", s)
    s = re.sub(r"[{}$^_\\]", "", s).replace("~", " ")
    w = s.split()
    return " ".join(w[:words]) + (" …" if len(w) > words else "")


_ABBR = {"z", "b", "bzw", "ca", "nr", "abb", "tab", "fig", "figs", "eq", "eqs", "gl", "vgl", "e", "g", "i", "al", "u", "a",
         "approx", "resp", "max", "min", "s", "sog", "ggf", "inkl", "evtl", "usw", "etc", "vs", "cf", "no", "bspw", "d", "h",
         "mind", "rel", "std", "St", "Kap", "kap", "sec", "ref", "refs", "vol", "pp", "ed", "eds", "dr", "prof"}


def split_sentences(par: str) -> list[str]:
    """A LaTeX paragraph cut into sentences: at . ! ? followed by space and a capital, $ or \\, never inside math or
    braces and not after common abbreviations (z. B., e.g., Fig., Abb., …) or a single letter."""
    out, start, depth, math = [], 0, 0, False
    i, n = 0, len(par)
    while i < n:
        c = par[i]
        if c == "\\" and i + 1 < n:
            i += 2
            continue
        if c == "$":
            math = not math
        elif c == "{":
            depth += 1
        elif c == "}":
            depth = max(0, depth - 1)
        elif c in ".!?" and not math and depth == 0:
            j = i + 1
            while j < n and par[j] in ")'\"":
                j += 1
            if j < n and par[j] in " \t\n":
                k = j
                while k < n and par[k] in " \t\n":
                    k += 1
                if k < n and (par[k].isupper() or par[k] in "$\\"):
                    w = re.search(r"([A-Za-zÄÖÜäöüß]+)$", par[start:i])
                    word = w.group(1) if w else ""
                    if word.lower() not in _ABBR and word not in _ABBR and not (len(word) == 1 and c == "."):
                        out.append(par[start:j].strip())
                        start = k
                        i = k
                        continue
        i += 1
    if par[start:].strip():
        out.append(par[start:].strip())
    return out


def compose_methods(steps: list[dict], texts: dict[str, str], chosen) -> str:
    """Running text of the chosen methods steps (ids, in step order): same paragraph joined by a space, otherwise
    by a blank line. texts: step id -> LaTeX."""
    want = set(chosen)
    parts, last = [], None
    for st in steps:
        if st["id"] not in want:
            continue
        t = texts.get(st["id"], "").strip()
        if not t:
            continue
        if parts:
            parts.append(" " if st.get("par") == last else "\n\n")
        parts.append(t)
        last = st.get("par")
    return "".join(parts) + "\n" if parts else ""


_STEP_TAG = re.compile("\x01([^\x02]*)\x02")


def step_tag(name: str = "") -> str:
    """Mark in a methods text given as a plain string: the sentences from here on belong to the evaluation step
    ``name`` ("" = to none), until the next mark. add_methods removes the marks, so the text, its sentence ids (s1, s2,
    ...) and thus picks and edits saved in a report stay as they were. Pieces name the step (add_figure steps/parts)."""
    return f"\x01{name}\x02"


def _untag(text: str) -> tuple[str, list]:
    """Text without step marks, and the marks as [(offset in the clean text, name)]."""
    out, marks, pos = [], [], 0
    for m in _STEP_TAG.finditer(text):
        out.append(text[pos:m.start()])
        marks.append((sum(len(x) for x in out), m.group(1)))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out), marks

def _mark_matches(fig, parts, labstyle):
    """Mark the artists of parts declared with ``match`` (globs over labstyle element keys, e.g. "*.line:Hüllkurve*")
    that the module did not mark itself."""
    import fnmatch
    want = [(p["id"], p["match"]) for p in parts if p.get("match")]
    if not want:
        return
    for el in labstyle.inventory(fig):
        if el.get("part"):
            continue
        for pid, globs in want:
            if any(fnmatch.fnmatchcase(el["key"], g) for g in globs):
                labstyle.mark(el["artists"], pid)
                break


def _declare(it: dict, steps, parts) -> dict:
    """Mark a piece as declared (what it shows and needs is known): needs.steps and its parts (without the caption
    templates, which stay in the module)."""
    if steps is None and parts is None:
        return it
    it["needs"] = {"steps": [str(s) for s in (steps or []) if s]}
    if parts:
        it["parts"] = [{"id": p["id"], "label": p["label"], "cites": p["cites"], "steps": p["steps"],
                        **({"off": True, "shown": False} if p.get("off") else {}),
                        **({"group": p["group"]} if p.get("group") else {}),
                        **({"parent": p["parent"]} if p.get("parent") else {})} for p in parts]
    return it


# ----------------------------------------------------------------------------- bundle
class Bundle:
    def __init__(self, module: str, module_name: str, title: str, lang: str = "de", slug: str | None = None,
                 summary: str = ""):
        self.module, self.module_name, self.title, self.lang = module, module_name, title, lang
        self.slug = slug or slugify(title)
        self.summary = summary
        self.items: list[dict] = []
        self.files: dict[str, bytes] = {}
        self.bib: list[str] = []
        self.values: list[dict] = []
        self.value_aliases: dict[str, tuple[str, str]] = {}  # older key -> (key, warning), see add_value_alias
        self.source: dict = {}
        self.styles: dict = {}          # figure id -> style spec (labstyle); also taken from source.request.styles
        self._figs: dict = {}           # figure id -> (Figure, dpi), kept for a styled redraw in to_dict
        self._pending: set = set()      # figure ids whose files to_dict still has to write
        self._lazy: dict = {}           # figure id -> function that draws it (add_figure with a function)
        self._capdef: dict = {}         # figure id -> caption, cites and parts, to set them again for what is shown
        self._panels: list = []         # ids that can only be the second panel of a combined figure (add_panel)
        self.device: dict | None = None  # the user's own measuring device (labdevice), named in the methods
        self.device_cites: list = []
        self.device_named = False       # the module's own text already names the device
        self.warnings: list[dict] = []  # things left out or doubtful while building (see warn); in to_dict only when any
        self._cite_sig: dict = {}       # citation key -> (title, doi) of the first entry

    def use_device(self, raw, cite: bool = True):
        """The device chosen on the page (a copy kept in source.request, so Refresh does not depend on the library)."""
        import labdevice
        self.device = labdevice.clean_copy(raw)
        self.device_cites = labdevice.cite(self, self.device) if self.device and cite else []
        return self.device

    def device_phrase(self) -> str:
        """The device with its certificate, calibration date and citation, for a sentence of the methods."""
        import labdevice
        if not self.device:
            return ""
        return labdevice.sentence(self.device, self.lang) + (cite(self.device_cites) if self.device_cites else "")

    # ---- pieces
    def add_figure(self, fig, id: str, caption: str, width: str = "0.9", dpi: int = 130, close: bool = True,
                   cites=None, parts=None, steps=None, parts_lead: str | None = None, options=None, presets=None,
                   name: str | None = None, spread: bool | None = None):
        """Matplotlib figure -> vector PDF (used by LaTeX) plus PNG preview (shown in the editor).

        The files are written in to_dict (CS-01): a preview for the editing window (source.request.preview) then
        draws only the figure being edited, without PDFs. A figure is drawn as it is when to_dict runs, so a module
        must not change it after adding it (pass close=False and keep drawing only on a new figure).
        fig may also be a function without arguments that returns the figure: it is called only when the figure is
        written, so a preview of another figure skips drawing it.
        cites: citation keys of what the figure always shows (added to the caption, see cite_caption).

        Report pieces cite and describe only what they show (see docs/MODULES.md, "Parts"):
        steps: ids of the methods steps (add_methods) the figure always needs, e.g. the evaluation it plots.
        parts: what can be switched off, each {id, label, cites, steps, caption, note, match}: the artists are marked
        with labstyle.mark(artists, id) (or found by ``match``, globs over labstyle element keys); ``caption`` is an
        inline fragment ("die Hüllkurve") set where ``{parts}`` stands in the caption (or before its full stop) after
        ``parts_lead`` ("mit"/"with"), ``note`` a sentence after the caption. A part hidden in a style spec (Customise,
        or "parts": {id: {"hidden": true}}) drops its fragment, note, citations and steps.
        Passing steps or parts (even []) declares the figure: the hub then knows which methods steps it needs.

        Composing (labcompose, docs/MODULES.md "Composed figures"): a part with "off": True is offered but drawn only
        when switched on ("group", "parent" and "hint" place it in the window); the figure function then takes the
        keywords ``show`` and ``options``. options: choices that change the drawing, presets: named sets of parts,
        name: short name in the list of figures, spread: True moves the number labels apart always, False keeps them as
        drawn, None (default) moves apart only labels that overlap (labstyle.fit_texts)."""
        import labcompose
        cites = cite_keys(cites)
        if id in self._figs or any(it.get("kind") == "figure" and it.get("id") == id for it in self.items):
            self._duplicate(f"figure id used twice: {id!r}")
        declared_parts = parts is not None          # no parts given: the figure stays undeclared
        parts = clean_parts(parts)
        self._capdef[id] = {"caption": caption, "cites": cites, "parts": parts, "lead": parts_lead,
                            "steps": [str(s) for s in (steps or []) if s], "declared": steps is not None or declared_parts,
                            "options": labcompose.clean_options(options),
                            "presets": labcompose.clean_presets(presets, [p["id"] for p in parts]),
                            "name": name, "spread": spread}
        caption, all_cites = _option_caption(caption, self._capdef[id]["options"], None, cites, parts,
                                             {p["id"]: False for p in parts if p.get("off")}, self.lang, parts_lead)
        import matplotlib
        matplotlib.rcParams["pdf.fonttype"] = 42
        import labstyle
        labstyle.guard_mathtext()       # several figures may be drawn at once in a module server's threads
        if callable(fig) and not hasattr(fig, "savefig"):
            if close:
                self._lazy[id] = fig        # drawn in to_dict, and only when written
                fig = None
            else:
                fig = fig()
        if fig is None:
            self._pending.add(id)
        elif not close:
            # the module may keep drawing on this figure: write it now, as it is (legends laid out as in _render)
            labstyle.clear_legends(fig)
            labstyle.legends_below(fig)
            if spread:
                labstyle.spread_labels(fig)
            labstyle.fit_texts(fig, spread=spread is not False)     # G-4: labels inside, overlapping ones apart
            pdf, png = io.BytesIO(), io.BytesIO()
            fig.savefig(pdf, format="pdf", bbox_inches="tight")
            fig.savefig(png, format="png", dpi=dpi, bbox_inches="tight")
            self.files[f"fig/{id}.pdf"] = pdf.getvalue()
            self.files[f"fig/{id}.png"] = png.getvalue()
        else:
            import matplotlib.pyplot as plt
            plt.close(fig)                  # leaves pyplot; the object can still be saved
            self._pending.add(id)
        self._figs[id] = (fig, dpi)
        it = {"kind": "figure", "id": id, "file": f"fig/{id}.pdf", "preview": f"fig/{id}.png",
              "caption": caption, "label": f"fig:{self.slug}-{id}", "width": width, "cites": all_cites}
        self.items.append(_declare(it, steps, parts if declared_parts else None))

    def add_panel(self, make, id: str, name: str, caption: str, cites=None, parts=None, steps=None,
                  parts_lead: str | None = None, options=None, presets=None, spread: bool | None = None):
        """A drawing that is no piece of the report by itself but can be chosen as the second panel of a combined
        figure (labcompose). ``make`` is a function as for add_figure; the arguments mean the same."""
        import labcompose
        if id in self._capdef:
            self._duplicate(f"figure id used twice: {id!r}")
        declared = steps is not None or parts is not None
        parts = clean_parts(parts)
        self._capdef[id] = {"caption": caption, "cites": cite_keys(cites), "parts": parts, "lead": parts_lead,
                            "steps": [str(s) for s in (steps or []) if s], "declared": declared,
                            "options": labcompose.clean_options(options),
                            "presets": labcompose.clean_presets(presets, [p["id"] for p in parts]),
                            "name": name, "spread": spread}
        self._lazy[id] = make
        self._panels.append(id)

    strict_ids = False      # True: a duplicate figure, table, data or value id raises ValueError instead of a warning

    def _duplicate(self, msg: str) -> None:
        """Two pieces with one id: the later file replaces the earlier one while both items are listed, and two
        `\\labset` lines make the later value win. Raises when `strict_ids` is set (turn it on once a module has no
        collisions); otherwise the old behaviour stays and the bundle carries a warning."""
        if self.strict_ids or STRICT_IDS:
            raise ValueError(msg)
        self.warn(msg, where="duplicate id")

    def warn(self, msg: str, *, where: str = "") -> None:
        """Record that something was left out or is doubtful while the bundle was built (a figure that failed to draw,
        a source that could not be resolved). Replaces a silent `except: pass`. The list goes into the bundle as
        `warnings` (only when there are any) and into stderr; a module may also show it on its page."""
        import sys
        item = {"msg": str(msg), **({"where": str(where)} if where else {})}
        if item not in self.warnings:
            self.warnings.append(item)
            print(f"[{self.module}] bundle warning{f' ({where})' if where else ''}: {msg}", file=sys.stderr)

    def try_figure(self, id: str, draw, caption: str, **kw) -> bool:
        """`add_figure` for a figure that may fail to draw. `draw` is a function without arguments that returns the
        matplotlib figure (called now). On an exception no figure is added, a warning names the figure and the
        error, and False is returned; a duplicate id still raises ValueError (that is a programming error)."""
        try:
            fig = draw()
        except Exception as e:                                       # noqa: BLE001 - the point is to report any failure
            self.warn(f"figure {id!r} was not drawn: {type(e).__name__}: {e}", where="try_figure")
            return False
        self.add_figure(fig, id, caption, **kw)
        return True

    def add_table(self, id: str, tabular: str, caption: str, notes: str = "", cites=None, steps=None):
        """A LaTeX tabular with its caption. cites: sources of the data shown; steps: ids of the methods steps the
        table needs (declares it, see add_figure)."""
        cites = cite_keys(cites)
        if any(it.get("kind") == "table" and it.get("id") == id for it in self.items):
            self._duplicate(f"table id used twice: {id!r}")
        self.files[f"{id}.tex"] = tabular.encode("utf-8")
        it = {"kind": "table", "id": id, "file": f"{id}.tex", "caption": cite_caption(caption, cites),
              "label": f"tab:{self.slug}-{id}", "notes": notes, "cites": cites}
        self.items.append(_declare(it, steps, None))

    def add_data_csv(self, id: str, header: list[str], rows, description: str = "", nd: int = 6,
                     labels: dict[str, str] | None = None, plot: dict | None = None):
        """CSV with point decimals and comma separator (what pgfplots and Excel import expect).

        labels: column -> axis label as LaTeX (e.g. {"F_N": r"Force $F$ [N]"}); plot: default {"x": col, "y": col}
        for the editor's "Plot" action, optionally "style": "marks" for a scatter plot instead of a line.
        Non-numeric columns should be last and have no label."""
        if any(it.get("kind") == "data" and it.get("id") == id for it in self.items):
            self._duplicate(f"data id used twice: {id!r}")
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)      # a text cell with , " or a newline is quoted
        w.writerow([str(h) for h in header])
        n = 0
        for row in rows:
            w.writerow(["" if v is None else (f"{v:.{nd}g}" if isinstance(v, float) else str(v)) for v in row])
            n += 1
        self.files[f"data/{id}.csv"] = buf.getvalue().encode("utf-8")
        self.items.append({"kind": "data", "id": id, "file": f"data/{id}.csv", "columns": header,
                           "labels": labels or {}, "plot": plot or {},
                           "description": description, "rows": n})

    def add_values(self, values, needs: dict | None = None):
        """values: iterable of (key, label, latex_text, plain_text). Usable as \\labval{slug}{key}.
        needs: {key: [methods step ids]}: the steps a single imported value needs (its evaluation)."""
        needs = needs or {}
        have = {v["key"] for v in self.values}
        for key, label, latex, plain in values:
            if not re.fullmatch(r"[A-Za-z0-9-]+", key):
                raise ValueError(f"value key must be alphanumeric/hyphen: {key!r}")
            if key in have:
                self._duplicate(f"value key used twice: {key!r}")      # two \labset lines: the later one wins in LaTeX
            have.add(key)
            v = {"key": key, "label": label, "latex": latex, "text": plain}
            if needs.get(key):
                v["needs"] = [str(s) for s in needs[key]]
            self.values.append(v)

    def add_value(self, key: str, label: str, value, nd: int = 1, unit: str = "", needs=None, **info) -> bool:
        """One number as a value: printed for the report's language, with its exact number kept for further calculation.
        info: group, sym, eq, eqn (see describe_values). No number (None, NaN) adds nothing and returns False."""
        n = _finite(value)
        if n is None:
            return False
        digits = f"{n:.{nd}f}"
        if digits.startswith("-") and not digits.strip("-0."):      # -0.00 is printed as 0.00, as in num()
            digits = digits[1:]
        text = f"{digits} {unit}" if unit else digits
        self.add_values([(key, label, num(n, nd, self.lang, unit), text)], needs={key: needs} if needs else None)
        self.describe_values({key: {"num": n, "unit": unit, **info}})
        return True

    def describe_values(self, info: dict) -> None:
        """Say what the values are, as {key: {...}}; a key this bundle has no value for is skipped, so a module can keep
        one table for everything it may report.
          group  heading in the value lists ("Lastspitzen")
          sym    the symbol, LaTeX math ("F_{\\max}"), used when a value is calculated from this one
          eq     the defining equation, one line of LaTeX math without $ ("\\Delta F = F_S - F_T"): also usable in the
                 text as \\labval{slug}{<key>-eq}, so it stays live
          eqn    the same equation with the numbers put in, as \\labval{slug}{<key>-eqn}
          kind   for a number that is not calculated: "measured", "input", "literature" or "count". Its result
                 disclosure says so instead of showing an equation
          num, unit  the exact number and its unit; without them they are read from the printed value"""
        by_key = {v["key"]: v for v in self.values}
        for key, d in (info or {}).items():
            v = by_key.get(key)
            if v is None or not d:
                continue
            for field in ("group", "sym", "unit"):
                if d.get(field):
                    v[field] = str(d[field])
            if d.get("kind") in VALUE_KINDS:
                v["kind"] = d["kind"]
            for field in ("eq", "eqn"):
                if d.get(field):
                    eq = self._one_line_math(key, d[field])
                    if eq:
                        v[field] = eq
            n = _finite(d.get("num"))
            if n is not None:
                v["num"] = n

    def _one_line_math(self, key: str, tex) -> str:
        """An equation that can stand in a \\labset line (balanced braces, no $, no comment, one line), or ''."""
        s = str(tex).strip()
        depth, i = 0, 0
        while i < len(s) and depth >= 0:
            c = s[i]
            if c == "\\":
                i += 2
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            elif c in "%$\r\n":
                depth = -1
            i += 1
        if depth != 0 or not s:
            self.warn(f"equation of value {key!r} is not one line of LaTeX math; left out", where="describe_values")
            return ""
        return s

    def add_value_alias(self, old: str, key: str, warning: str = "") -> None:
        """Keep an older value key working in reports that already use it: \\labval with ``old`` prints the value of
        ``key``. The older key is not listed, so it is not offered for new use. warning: LaTeX reports it wherever the
        text uses the older key (for a key that stood for several things)."""
        if not re.fullmatch(r"[A-Za-z0-9-]+", old):
            raise ValueError(f"value key must be alphanumeric/hyphen: {old!r}")
        self.value_aliases[old] = (key, re.sub(r"[{}\\%#]", "", str(warning)))

    def add_citation(self, key: str, entry_type: str = "misc", **fields):
        """Add a bibliography entry; the first entry for a key wins. When the same key comes again with a different
        title or DOI, the later one is dropped and a warning is recorded (see `warn`), because two sources under one key
        mean one of them would be cited as the other."""
        sig = (str(fields.get("title", key)), str(fields.get("doi", "")))
        if key in self._cite_sig:
            if self._cite_sig[key] != sig:
                self.warn(f"citation key {key!r} used for two different sources; the first one is kept",
                          where="add_citation")
            return
        self._cite_sig[key] = sig
        entry = bib_entry(key, entry_type, **fields)
        self.bib.append(entry)
        self.items.append({"kind": "citation", "key": key, "title": fields.get("title", key)})

    def add_bib_alias(self, alias: str, key: str) -> bool:
        """Make `\\cite{alias}` resolve to the entry of `key`: the same bibliography entry is written a second time
        under the old name, without a citation item (the editor lists the source once). Used when a source got a new
        key but saved reports still cite the old one (labcite.ALIASES). Returns False when `key` is unknown or the alias
        name is taken."""
        if alias == key or alias in self._cite_sig:
            return False
        for e in self.bib:
            m = re.match(r"@(\w+)\{" + re.escape(key) + r",\n", e)
            if m:
                self.bib.append(f"@{m.group(1)}{{{alias},\n" + e[m.end():])
                self._cite_sig[alias] = self._cite_sig.get(key, ("", ""))
                return True
        return False

    def add_text(self, id: str, latex: str, title: str, steps=None):
        """A text block. steps: ids of the methods steps it needs (declares it; an undeclared text counts as needing
        every step)."""
        self.files[f"text-{id}.tex"] = latex.encode("utf-8")
        self.items.append(_declare({"kind": "text", "id": id, "file": f"text-{id}.tex", "title": title}, steps, None))

    def _software(self):
        info = module_info(self.module)
        en = self.lang == "en"
        name = (info.get("name_en") if en else None) or info.get("name") or self.module_name
        ver = info.get("version")
        key = f"folio-lab-{slugify(self.module, 30)}"
        self.add_citation(key, "misc", author="{Folio Lab}", title=f"Folio Lab: {name}", version=ver,
                          note="analysis module" if en else "Analysemodul")
        return name, ver, key

    def software_clause(self) -> str:
        """"ausgewertet mit Folio Lab, Modul Zugversuch, Version 1.4.1~\\cite{folio-lab-zugversuch}" (lower case, no
        full stop), for the one-sentence methods text of a reduced piece (add_methods brief=)."""
        name, ver, key = self._software()
        if self.lang == "en":
            return f"evaluated with Folio Lab, {name} module{f', version {ver}' if ver else ''}~\\cite{{{key}}}"
        return f"ausgewertet mit Folio Lab, Modul {name}{f', Version {ver}' if ver else ''}~\\cite{{{key}}}"

    def brief_from(self, text: str, evaluated: bool = False) -> str:
        """The one-sentence methods text of a reduced piece: the first sentence of ``text`` plus the software clause.
        evaluated: that sentence already says it was evaluated ("... wurde ausgewertet"), so only "mit Folio Lab ..."
        is added."""
        first = split_sentences(_untag(text)[0].strip())[0].strip().rstrip(".")
        clause = self.software_clause()
        return first + (" " + clause.split(" ", 1)[1] if evaluated else "; " + clause) + "."

    def added_mark(self) -> tuple:
        """Where the piece lists stand now, for needs_since."""
        return len(self.items), len(self.values)

    def needs_since(self, mark: tuple, steps) -> None:
        """Declare the tables and values added since ``mark`` (by a helper that knows nothing of methods steps) as
        needing ``steps``, e.g. the budget tables and +/- values of an uncertainty report."""
        steps = [str(s) for s in steps]
        for v in self.values[mark[1]:]:
            v.setdefault("needs", list(steps))
        for it in self.items[mark[0]:]:
            if it.get("kind") == "table":
                it.setdefault("needs", {"steps": list(steps)})

    def software_sentence(self) -> str:
        """"Ausgewertet wurde mit Folio Lab, Modul Zugversuch, Version 1.4.1~\\cite{folio-lab-zugversuch}." plus its
        citation (version from the module's module.json)."""
        name, ver, key = self._software()
        if self.lang == "en":
            return f"The analysis used Folio Lab, {name} module{f', version {ver}' if ver else ''}~\\cite{{{key}}}."
        return f"Ausgewertet wurde mit Folio Lab, Modul {name}{f', Version {ver}' if ver else ''}~\\cite{{{key}}}."

    def add_methods(self, steps, title: str, id: str = "methodik", sep: str = "\n\n", eq: str = "",
                    eq_title: str | None = None, tail: str = "\n", software: bool = True, brief: str = ""):
        """Methods text as steps the report can pick from (import: tick steps, Short/Full).

        steps: the pieces the module joined with ``sep`` so far: plain LaTeX strings or dicts {id, title, text, short}.
        text-<id>.tex is written exactly as before (pieces joined with sep, then the equations block ``eq``). For
        picking, every string is cut into paragraphs and sentences (each a step titled by its first words); a dict is
        one step (``short: True`` marks the module's own choice for Short). Steps carry their paragraph number ``par`` so a
        selection can be set again as running text (same paragraph: space, else blank line). The equations are a step
        of their own (not short). Also writes methods.json and methods/<step>.tex; the text item lists the steps.

        Short (see short_steps) is at most three sentences: the measurement, the standard and the software; unless
        the text names Folio Lab already, a software sentence with version and citation is added (software=False
        leaves it out).

        brief: one sentence (measurement, standard, machine or software, e.g. ending in ``software_clause()``) that
        stands alone when the imported pieces show no evaluation: a step of its own (``brief``), never part of the full
        text. A step given as a dict with an ``id`` keeps that id, so figures, tables and values can name it as a step
        they need (add_figure steps/parts, add_values needs); a dict with ``of`` instead keeps its running id (s1, s2,
        ..., so picks and sentence edits saved in a report stay valid) and belongs to the step named by ``of``. The hub
        leaves out steps that only serve pieces or parts not shown."""
        steps = [s for s in steps if s]
        if software and not any(_SOFT_RE.search(s if isinstance(s, str) else str(s.get("text") or "")) for s in steps):
            steps.append({"id": "software", "title": "Software", "text": self.software_sentence()})
        if self.device and not self.device_named:     # at the end: the running ids of saved picks stay valid
            de = self.lang == "de"
            steps.append({"id": "geraet", "title": "Messgerät" if de else "Measuring device",
                          "text": ("Gemessen wurde mit " if de else "Measured with ") + self.device_phrase() + "."})
        texts =[_untag(s)[0] if isinstance(s, str) else str(s.get("text") or "") for s in steps if s]
        full = sep.join(texts)
        if eq:
            full = full.rstrip("\n") + "\n\n" + eq.strip()
        self.files[f"text-{id}.tex"] = (full.rstrip("\n") + tail).encode("utf-8")
        same_par = "\n" not in sep
        out, seen, par = [], set(), -1
        for k, s in enumerate(s for s in steps if s):
            clean, marks = _untag(s) if isinstance(s, str) else (str(s.get("text") or ""), [])
            d = {"text": clean} if isinstance(s, str) else dict(s)
            pars = [p for p in re.split(r"\n[ \t]*\n", clean) if p.strip()]
            at = 0                              # where in the clean text the current sentence starts (for step marks)
            for j, ptxt in enumerate(pars):
                if not (same_par and k > 0 and j == 0) or par < 0:
                    par += 1
                pieces = split_sentences(ptxt) if isinstance(s, str) else [ptxt.strip()]
                for txt in pieces:
                    sid = slugify(d.get("id") or f"s{len(out) + 1}", 30) if not isinstance(s, str) else f"s{len(out) + 1}"
                    while sid in seen:
                        sid += "-x"
                    seen.add(sid)
                    own = bool(d.get("short")) if not isinstance(s, str) else False
                    out.append({"id": sid, "title": str((d.get("title") if not isinstance(s, str) else None) or _step_title(txt)),
                                "own_short": own, "text": txt, "par": par})
                    if isinstance(s, str):
                        hit = clean.find(txt, at)
                        at = hit if hit >= 0 else at
                        tag = next((n for o, n in reversed(marks) if o <= at), "")
                        at += len(txt)
                        base = slugify(tag, 30) if tag else ""
                    else:
                        base = slugify(d.get("of") or d.get("id") or "", 30)
                    if base and sid != base:
                        out[-1]["of"] = base    # the named step this sentence belongs to; it goes with that step
        short = short_steps(out)
        for st in out:
            st["short"] = st["id"] in short
        if eq:
            out.append({"id": "gleichungen", "title": eq_title or ("Gleichungen" if self.lang == "de" else "Equations"),
                        "short": False, "text": eq.strip(), "eq": True, "par": par + 1})
        if brief:
            bid = "kurz"
            while bid in seen:
                bid += "-x"
            out.insert(0, {"id": bid, "title": "Ein Satz" if self.lang == "de" else "One sentence", "short": False,
                           "text": str(brief).strip(), "brief": True, "par": -1})
        meta = []
        for st in out:
            f = f"methods/{st['id']}.tex"
            self.files[f] = (st["text"] + "\n").encode("utf-8")
            meta.append({"id": st["id"], "title": st["title"], "short": st["short"], "par": st["par"], "file": f,
                         **({"eq": True} if st.get("eq") else {}), **({"brief": True} if st.get("brief") else {}),
                         **({"of": st["of"]} if st.get("of") else {})})
        import json as _json
        self.files["methods.json"] = _json.dumps({"id": id, "title": title, "steps": meta},
                                                 ensure_ascii=False, indent=1).encode("utf-8")
        self.items.append({"kind": "text", "id": id, "file": f"text-{id}.tex", "title": title, "methods": True,
                           "steps": meta})
    def _show_parts(self, it: dict, cdef: dict, shown: dict, chosen: dict | None = None):
        """Set caption, citations and the parts' shown flags of a figure item for what is still visible."""
        import labcompose
        for p in it.get("parts") or []:
            if shown.get(p["id"], True):
                p.pop("shown", None)
            else:
                p["shown"] = False
        cap, keys = _option_caption(cdef["caption"], cdef.get("options"), chosen, cdef["cites"], cdef["parts"], shown,
                                    self.lang, cdef.get("lead"))
        if cap != it["caption"]:
            it.setdefault("caption_full", it["caption"])
        it["caption"], it["cites"] = cap, keys

    def _show_overlays(self, it: dict, drawn: list, preview: bool = False) -> None:
        """The caption names the reference curves that are shown and cites them; their data becomes a piece of the
        result. A curve that is off is not mentioned."""
        import labcite
        names = []
        for d in drawn:
            name = tex_escape(d["name"])
            if d.get("cite"):
                rec = labcite.from_legacy(d["cite"])
                key = labcite.key_for("ref", rec, d["name"])
                if not preview:
                    labcite.to_bib(self, key, rec)
                    it["cites"] = cite_keys(it.get("cites"), [key])
                name += f"~\\cite{{{key}}}"
            names.append(name)
            if not preview:
                data_id = f"referenz-{it['id']}-{d['id']}".lower()
                data_id = re.sub(r"[^a-z0-9-]+", "-", data_id)[:70]
                head = [f"x_{d['xunit']}" if d["xunit"] else "x", f"y_{d['yunit']}" if d["yunit"] else "y"]
                rows = [(float(a), float(b)) for a, b in zip(d["x"], d["y"]) if a == a and b == b]
                if not any(i.get("kind") == "data" and i.get("id") == data_id for i in self.items):
                    self.add_data_csv(data_id, head, rows, description=d["name"], plot={"x": head[0], "y": head[1]})
        lead = "Superimposed for comparison" if self.lang == "en" else "Zum Vergleich überlagert"
        it.setdefault("caption_full", it["caption"])
        it["caption"] = f"{it['caption'].rstrip()} {lead}: {', '.join(names)}."

    def _combined(self, fid: str, spec: dict, combo: dict):
        """Figure ``fid`` and the figure named in ``combo`` as two panels of one figure, each drawn with its choices."""
        import labcompose
        import labstyle

        def panel(i, chosen, target):
            d = self._capdef.get(i) or {}
            if i in self._lazy:
                labcompose.draw(self._lazy[i], labcompose.active(d.get("parts"), chosen),
                                labcompose.chosen_options(d.get("options"), chosen), target)
            else:
                labcompose.embed(target, self._figs[i][0])

        def second(target):
            other = combo["figure"]
            panel(other, {"parts": combo.get("parts") or {}, "options": combo.get("options") or {}}, target)
            parts = (self._capdef.get(other) or {}).get("parts")
            if parts:
                _mark_matches(target, parts, labstyle)
            labcompose.prefix_parts(target)
        return labcompose.combine(lambda t: panel(fid, spec, t), second, combo.get("layout", "side"),
                                  combo.get("ratio", 1.0), combo.get("letters", True))

    def _show_second(self, it: dict, combo: dict) -> None:
        """Caption "(a) ... (b) ...", citations, methods steps and parts of a figure with a second panel."""
        import labcompose
        o = self._capdef[combo["figure"]]
        chosen = {"parts": combo.get("parts") or {}}
        on = labcompose.active(o.get("parts"), chosen)
        cap, keys = _option_caption(o["caption"], o.get("options"), {"options": combo.get("options") or {}}, o["cites"],
                                    o["parts"], {p["id"]: p["id"] in on for p in o["parts"]}, self.lang, o.get("lead"))
        it.setdefault("caption_full", it["caption"])
        it["caption"] = f"(a) {it['caption']} (b) {cap}"
        it["cites"] = cite_keys(it.get("cites"), keys)
        if not (it.get("needs") or it.get("parts")) or not o.get("declared"):
            it.pop("needs", None)           # one panel does not say what it needs: the report keeps every step
            it.pop("parts", None)
            return
        needs = it.setdefault("needs", {"steps": []})
        needs["steps"] = list(dict.fromkeys([*needs.get("steps", []), *o.get("steps", [])]))
        it["parts"] = [*(it.get("parts") or []),
                       *({"id": labcompose.PANEL_B + p["id"], "label": p["label"], "cites": p["cites"], "steps": p["steps"],
                          **({} if p["id"] in on else {"shown": False})} for p in o["parts"])]

    def _catalogue(self, fid: str) -> dict:
        """What the composing window offers for a figure: its parts, options and presets, and the other figures of this
        result that can stand beside it."""
        import labcompose
        import labstyle

        def entry(i):
            d = self._capdef.get(i) or {}
            text = re.sub(r"\{\?[^|{}]*\|([^{}]*)\}", r"\1", labcompose.option_words(d.get("caption", ""), d.get("options")))
            name = d.get("name") or labstyle._plain(text.replace("{parts}", ""), 70)
            return {"id": i, "name": name,
                    "parts": [{k: p[k] for k in ("id", "label", "group", "off", "parent", "hint") if p.get(k)}
                              for p in d.get("parts") or []],
                    "options": d.get("options") or [], "presets": d.get("presets") or [], "spread": bool(d.get("spread"))}
        out = entry(fid)
        ids = [it["id"] for it in self.items if it.get("kind") == "figure" and it.get("id") in self._figs] + self._panels
        out["others"] = [entry(i) for i in ids if i != fid]
        return out

    def set_source(self, request: dict, files: dict[str, bytes]):
        """What the module needs to rebuild this bundle later (Refresh in the editor)."""
        self.source = {"request": request, "files": {k: base64.b64encode(v).decode("ascii") for k, v in files.items()}}

    # ---- output
    def _render(self):
        """Write the figure files (at to_dict). Redraw the figures named in the style specs (self.styles
        or source.request.styles) and, with source.request.describe_figures, describe every figure for the editing
        window. With source.request.preview = {item, svg?} only that figure is drawn, as PNG (and SVG with element
        ids, see labstyle.tag), no PDF: the editing window's preview, which is never stored."""
        req = (self.source or {}).get("request") or {}
        styles = {**(req.get("styles") if isinstance(req.get("styles"), dict) else {}), **self.styles}
        want_desc = bool(req.get("describe_figures"))
        pv = req.get("preview") if isinstance(req.get("preview"), dict) else None
        import labcompose
        import labstyle
        for it in self.items:
            fid = it.get("id")
            if it.get("kind") != "figure" or fid not in self._figs:
                continue
            if pv and fid != pv.get("item"):
                continue                    # a preview draws the edited figure only
            fig, dpi = self._figs[fid]
            spec = styles.get(fid)
            chosen = labstyle.clean(spec) if spec else {}
            cdef = self._capdef.get(fid) or {}
            combo = chosen.get("combine")
            if combo and (combo["figure"] == fid or combo["figure"] not in self._capdef):
                combo = None                # the other figure is gone from this result: show the first alone
                chosen = {k: v for k, v in chosen.items() if k != "combine"}
                spec = {k: v for k, v in spec.items() if k != "combine"}
            if combo:
                fig = self._combined(fid, chosen, combo)
                spec = {**spec, "parts": {**chosen.get("parts", {}),
                                          **{labcompose.PANEL_B + k: v for k, v in (combo.get("parts") or {}).items()}}}
            elif fid in self._lazy:
                import matplotlib.pyplot as plt
                fig = labcompose.draw(self._lazy[fid], labcompose.active(cdef.get("parts"), chosen),
                                      labcompose.chosen_options(cdef.get("options"), chosen))
                plt.close(fig)
            if not (spec or want_desc or pv):
                if fid in self._pending:    # as the module drew it
                    # a legend over the data goes below (G-3); a legend under the axis is left out of the layout,
                    # without legends_below the tight box cuts it off
                    labstyle.clear_legends(fig)
                    labstyle.legends_below(fig)
                    if cdef.get("spread"):
                        labstyle.spread_labels(fig)
                    labstyle.fit_texts(fig, spread=cdef.get("spread") is not False)   # G-4
                    pdf, png = io.BytesIO(), io.BytesIO()
                    fig.savefig(pdf, format="pdf", bbox_inches="tight")
                    fig.savefig(png, format="png", dpi=dpi, bbox_inches="tight")
                    self.files[it["file"]] = pdf.getvalue()
                    self.files[it["preview"]] = png.getvalue()
                continue
            if cdef.get("parts"):
                _mark_matches(fig, cdef["parts"], labstyle)
            if want_desc:
                it["describe"] = labstyle.describe(fig)
                it["describe"]["compose"] = self._catalogue(fid)
            gids = labstyle.tag(fig) if pv and pv.get("svg") else None
            used = labstyle.apply(fig, spec or {}, self.lang)
            overlays = used.pop("overlays_drawn", [])
            if combo:
                labstyle.fit_legends(fig)
            placed = chosen.get("legend") or {}
            if not (placed.get("loc") or placed.get("at")):
                labstyle.clear_legends(fig)  # G-3, unless the user placed the legend
            labstyle.legends_below(fig)     # the plot keeps its place, the image grows by the legend
            if "spread" in chosen:          # the user's choice holds for the whole figure
                spread_on = list(fig.axes) if chosen["spread"] else []
            elif combo:                     # else each panel as its module declared it
                other = self._capdef.get(combo["figure"]) or {}
                spread_on = [*(fig.subfigs[0].axes if cdef.get("spread") else []),
                             *(fig.subfigs[1].axes if other.get("spread") else [])]
            else:
                spread_on = list(fig.axes) if cdef.get("spread") else []
            if spread_on:
                labstyle.spread_labels(fig, spread_on)
            if "spread" in chosen:
                fit_on = bool(chosen["spread"])
            elif combo:                     # a panel declared spread=False keeps its labels as drawn
                fit_on = [*(fig.subfigs[0].axes if cdef.get("spread") is not False else []),
                          *(fig.subfigs[1].axes if other.get("spread") is not False else [])]
            else:
                fit_on = cdef.get("spread") is not False
            labstyle.fit_texts(fig, spread=fit_on)   # G-4: labels inside the plot, overlapping ones apart
            if gids is not None:
                gids.update(labstyle.tag_legends(fig))
            if cdef.get("parts"):
                on = labcompose.active(cdef["parts"], chosen)
                shown = labstyle.shown_parts(fig, [p["id"] for p in cdef["parts"]], spec=used)
                self._show_parts(it, cdef, {k: bool(v and k in on) for k, v in shown.items()}, chosen)
            elif cdef.get("options"):
                self._show_parts(it, cdef, {}, chosen)
            if combo:
                self._show_second(it, combo)
                if getattr(fig, "_lab_raster", False) or any(getattr(s, "_lab_raster", False) for s in fig.subfigs):
                    used.setdefault("notes", []).append("A panel was drawn before composing and is included as a 300 dpi image.")
            if overlays:
                self._show_overlays(it, overlays, bool(pv))
            # one region for PDF and PNG: the tight box, cut by the crop
            bb = labstyle.frame(fig, used.get("crop"))
            if pv and pv.get("live"):       # the module's plot stays a working surface on this image
                it["live"] = labstyle.live_info(fig, bb)
            if not (pv and gids is not None):
                png = io.BytesIO()
                sharp = pv.get("dpi") if pv else None           # the module's own view asks for a sharper image
                fig.savefig(png, format="png", bbox_inches=bb,
                            dpi=max(72, min(300, int(sharp))) if isinstance(sharp, (int, float)) else dpi)
                self.files[it["preview"]] = png.getvalue()
            if pv:
                if gids is not None:
                    import matplotlib
                    svg = io.BytesIO()
                    with matplotlib.rc_context({"svg.fonttype": "none"}):   # texts stay text: edits show at once
                        fig.savefig(svg, format="svg", bbox_inches=bb)
                    self.files[f"fig/{fid}.svg"] = svg.getvalue()
            else:
                pdf = io.BytesIO()
                fig.savefig(pdf, format="pdf", bbox_inches=bb)
                self.files[it["file"]] = pdf.getvalue()
            if spec:
                it["style"] = used
            if want_desc:
                # describe is the figure as the module draws it (element keys are those of a spec); add the state
                # now: size, and per axes where it sits in the image with its limits (drag a box to zoom)
                w, h = fig.get_size_inches()
                it["describe"]["now"] = {"width_mm": round(float(w) * 25.4, 1), "aspect": round(float(h / w), 3) if w else 0.7,
                                         "image_aspect": round(float(bb.height / bb.width), 3) if bb.width else 0.7,
                                         "axes": labstyle.boxes(fig, bb), "notes": used.get("notes") or [],
                                         "legends": labstyle.legend_boxes(fig, bb),
                                         "points": labstyle.point_boxes(fig, bb)}
                if gids is not None:
                    it["describe"]["now"]["gids"] = gids
        self._pending.clear()
        self._lazy.clear()
    def to_dict(self) -> dict:
        self._render()
        self._figs = {}
        files = dict(self.files)
        if self.values:
            lines = [f"% Values of '{self.title}' ({self.module_name}). Generated by Folio Lab; do not edit.",
                     f"% Use as \\labval{{{self.slug}}}{{<key>}}."]
            by_key = {v["key"]: v for v in self.values}
            for v in self.values:
                lines.append(f"\\labset{{{self.slug}}}{{{v['key']}}}{{{v['latex']}}}% {v['label']}")
                read = value_number(v.get("text") or latex_text(v.get("latex")))
                if "num" not in v and read:             # any printed number can be calculated with
                    v["num"], unit = read
                    if unit and "unit" not in v:
                        v["unit"] = unit
                for field in ("eq", "eqn"):             # the equation is a value of its own, so it stays live in the text
                    if v.get(field) and f"{v['key']}-{field}" not in by_key:
                        lines.append(f"\\labset{{{self.slug}}}{{{v['key']}-{field}}}{{{v[field]}}}% {field}: {v['label']}")
            for old, (key, warning) in self.value_aliases.items():
                if key in by_key and old not in by_key:
                    note = f"\\protect\\PackageWarning{{folio-lab}}{{{warning}}}" if warning else ""
                    lines.append(f"\\labset{{{self.slug}}}{{{old}}}{{{by_key[key]['latex']}{note}}}% older key of {key}")
            files["values.tex"] = ("\n".join(lines) + "\n").encode("utf-8")
            self.items.append({"kind": "values", "file": "values.tex", "values": self.values})
        if self.bib:
            files["refs.bib"] = "\n".join(self.bib).encode("utf-8")
        source = self.source
        if isinstance(((source or {}).get("request") or {}).get("preview"), dict) and source.get("files"):
            # a preview is never stored: the page needs the file names (they key its styles), not the measurement back
            source = {**source, "files": {k: "" for k in source["files"]}}
        out = {
            "format": FORMAT, "module": self.module, "module_name": self.module_name, "title": self.title,
            "slug": self.slug, "lang": self.lang, "summary": self.summary,
            "created": datetime.now().isoformat(timespec="seconds"),
            "items": self.items,
            "files": {k: base64.b64encode(v).decode("ascii") for k, v in files.items()},
            "source": source,
        }
        if self.warnings:
            out["warnings"] = list(self.warnings)
        return out
