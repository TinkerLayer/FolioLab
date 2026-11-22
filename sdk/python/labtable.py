"""Text tables: decoding, delimiter and decimal-comma detection, numeric blocks, header names and units, numbers.

Shared by every module that reads CSV/TXT exports (TGA, FTIR, Elementrechner own tables, Datenaufbereitung).
The sniffing functions came from `tga/readers.py` (DP-01) and keep their behaviour; `number()` is the general cell
parser (German and English formats, Unicode minus, thin spaces, `E`, `·10^`).

Rules for ambiguous numbers (documented, tested):
- one comma and no dot (`12,5`) is a decimal comma (German first, as everywhere in Folio Lab);
- `1.234,5` and `1 234,5` are German with thousands separators; `1,234.5` and `1,234,567` are English;
- several dots and no comma (`1.234.567`) are thousands dots.
"""
from __future__ import annotations

import math
import re

__all__ = ["decode", "split", "isnum", "is_code", "tofloat", "number", "sniff_sep", "comma_decimal", "data_block",
           "name_unit", "is_unit_row", "norm_unit", "sniff", "UNIT_ROW_GENERAL", "resolve_sep", "resolve_decimal",
           "read_numeric_table", "SEPARATORS"]


# ----------------------------------------------------------------------------- decoding
def decode(data: bytes) -> str:
    """Bytes to text: BOM / UTF-16 (also without BOM), then UTF-8, cp1252, latin-1."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    if len(data) > 4 and data[1:4:2] == b"\x00\x00" and data[0] != 0:
        return data.decode("utf-16-le", errors="replace")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


# ----------------------------------------------------------------------------- fields and numbers
_NUM = re.compile(r"^[+\-−]?(\d+([.,]\d*)?|[.,]\d+)([eE][+\-−]?\d+)?$")
# grouped numbers: 1.234,5  1 234,5  1,234.5  1'234.5  1.234.567  (thousands groups of exactly three digits)
_NUM_GROUPED = re.compile(r"^[+\-−]?\d{1,3}([.,    '’]\d{3})+([.,]\d+)?([eE][+\-−]?\d+)?$")

SEPARATORS = {"tab": "\t", "semicolon": ";", "comma": ",", "space": " ", "\t": "\t", ";": ";", ",": ",", " ": " "}


def split(line: str, sep: str) -> list[str]:
    if sep == " ":
        return line.split()
    return [c.strip().strip('"') for c in line.split(sep)]


def isnum(s: str) -> bool:
    """Plain or grouped number (`12,5`, `1.234,5`, `1 234,5`). Letter+digit codes such as `T1` or `x5` are not numbers."""
    t = s.strip().strip('"')
    return bool(_NUM.match(t) or _NUM_GROUPED.match(t))


def is_code(s) -> bool:
    """True for cell text that looks like a number but is an identifier whose leading zeros or sign must survive:
    `007`, `0012`, `+41...`, or a digit string longer than 15 digits (beyond float precision). `0`, `0,5`, `0.5`,
    `10` and `1e5` are ordinary numbers."""
    t = str(s).strip().strip('"')
    if re.fullmatch(r"0\d+([.,]\d*)?", t):
        return True
    if re.fullmatch(r"\+\d[\d ]*", t):
        return True
    return bool(re.fullmatch(r"\d{16,}", t))


def tofloat(s: str, dec_comma: bool) -> float:
    """Field to float when the file's decimal sign is known (NaN when not a number)."""
    s = s.strip().strip('"').replace("−", "-")
    if not s:
        return math.nan
    if dec_comma:
        s = s.replace(".", "").replace(",", ".") if s.count(",") == 1 and s.count(".") >= 1 and s.index(".") < s.index(",") \
            else s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return math.nan


_SPACES = dict.fromkeys(map(ord, "     '’"), None)   # thousands spaces and apostrophes
_POW10 = re.compile(r"^(.*?)\s*[·x×*]\s*10\s*\^?\s*\(?([+\-−]?\d+)\)?$")
_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")


def number(s, decimal: str | None = None, keep_codes: bool = False) -> float | None:
    """Cell text to float, or None when it is not a plain number.

    Understands `12,5`, `12.5`, `1.234,5`, `1 234,5`, `1,234.5`, `1'234.5`, `−3`, `+4`, `1,2E-3`, `1.2e3`,
    `1,2·10^-3`, `1.2×10⁻³`. Anything else (units, text, `<0,01`, `n.d.`) gives None; such markers are handled by the
    caller (Datenaufbereitung parsing rules).

    decimal: None guesses per cell (the rules above); "," or "." fixes the decimal sign for the whole file, the other
    sign is then a thousands separator (`1.234` is 1234 with ",", `1,234` is 1234 with ".").
    keep_codes: identifiers such as `007` or `+4179...` give None (see `is_code`), so the caller keeps them as text."""
    if isinstance(s, bool):
        return None
    if isinstance(s, (int, float)):
        return float(s) if math.isfinite(float(s)) else None
    t = str(s).strip().strip('"').translate(_SUP).replace("−", "-").replace("–", "-")
    if not t:
        return None
    if keep_codes and is_code(t):
        return None
    m = _POW10.match(t)
    if m:
        mant = number(m.group(1), decimal) if m.group(1).strip() else 1.0
        if mant is None:
            return None
        try:
            return mant * 10.0 ** int(m.group(2).replace("−", "-"))
        except (ValueError, OverflowError):
            return None
    exp = ""
    me = re.search(r"[eE]([+-]?\d+)$", t)
    if me:
        exp, t = "e" + me.group(1), t[:me.start()]
    t = t.translate(_SPACES)
    if not re.fullmatch(r"[+-]?[\d.,]*\d[\d.,]*|[+-]?[\d.,]*[.,]", t):
        return None
    nc, nd = t.count(","), t.count(".")
    if decimal == ",":
        t = t.replace(".", "").replace(",", ".")
    elif decimal == ".":
        t = t.replace(",", "")
    elif nc and nd:
        if t.rfind(",") > t.rfind("."):          # 1.234,5
            t = t.replace(".", "").replace(",", ".")
        else:                                     # 1,234.5
            t = t.replace(",", "")
    elif nc == 1:
        t = t.replace(",", ".")                   # decimal comma
    elif nc > 1:
        t = t.replace(",", "")                    # 1,234,567
    elif nd > 1:
        t = t.replace(".", "")                    # 1.234.567
    try:
        v = float(t + exp)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


# ----------------------------------------------------------------------------- sniffing
_DEC_COMMA = re.compile(r"[+\-−]?(\d+,\d+|\d{1,3}([.   '’]\d{3})+,\d+)([eE][+\-−]?\d+)?")
_DEC_POINT = re.compile(r"[+\-−]?(\d+\.\d+|\d{1,3}(,\d{3})+\.\d+)([eE][+\-−]?\d+)?")
_SAMPLE = 2000                              # lines taken from the head, the middle and the tail of a long file


def _spread(lines, n=_SAMPLE):
    """All lines of a short file; head, middle and tail of a long one (a decimal sign must not be decided by the
    first lines alone: a file may start with integers)."""
    if len(lines) <= 3 * n:
        return list(lines)
    mid = len(lines) // 2
    return list(lines[:n]) + list(lines[mid - n // 2: mid + n // 2]) + list(lines[-n:])


def _count_decimals(lines, sep) -> tuple[int, int]:
    k = n = 0
    for ln in lines:
        for p in (ln.split() if sep == " " else ln.split(sep)):
            p = p.strip().strip('"')
            if _DEC_COMMA.fullmatch(p):
                k += 1
            elif _DEC_POINT.fullmatch(p):
                n += 1
    return k, n


def comma_decimal(lines, sep) -> bool:
    """Decimal comma? Only when comma is not the delimiter and numbers like 12,34 or 1.234,5 outnumber 12.34.

    The decision uses head, middle and tail of the file; when that sample has no decimal number at all, the rest of the
    file is searched too (a file may begin with integer rows)."""
    k, n = _count_decimals(_spread(lines), sep)
    if k == 0 and n == 0 and len(lines) > 3 * _SAMPLE:
        k, n = _count_decimals(lines, sep)
    return k > n


def sniff_sep(lines: list[str]) -> str:
    """Delimiter among tab, `;`, `,` and space: the one giving the most rows with the same number of numeric fields.

    A grouped number (`1.234,5`) counts as numeric. When no delimiter gives rows with two numeric fields (one numeric
    column next to text that may itself contain a comma), the delimiter with the most consistent field count wins."""
    sample = [ln for ln in lines if ln.strip()]
    sample = sample[:400] if len(sample) <= 1200 else sample[:200] + sample[len(sample) // 2: len(sample) // 2 + 200] + sample[-200:]
    best, score = " ", -1
    for sep in ("\t", ";", ",", " "):
        counts = {}
        for ln in sample:
            parts = split(ln, sep)
            if len(parts) >= 2 and sum(isnum(p) for p in parts) >= 2:
                counts[len(parts)] = counts.get(len(parts), 0) + 1
        if not counts:
            continue
        n, c = max(counts.items(), key=lambda kv: kv[1])
        sc = c * (1.2 if sep != " " else 1.0) + 0.01 * n
        if sep == "," and any(comma_decimal(sample, s) for s in (";", "\t", " ")):
            sc *= 0.3                     # decimal comma with another delimiter: comma is not the delimiter
        if sc > score:
            best, score = sep, sc
    if score >= 0:
        return best
    # fallback: consistent field count, quote-aware (csv), at least two fields in most rows
    import csv
    top, top_sc = best, 0.0
    for sep in ("\t", ";", ","):
        counts = {}
        for row in csv.reader(sample, delimiter=sep):
            if row:
                counts[len(row)] = counts.get(len(row), 0) + 1
        if not counts:
            continue
        n, c = max(counts.items(), key=lambda kv: kv[1])
        if n >= 2 and c >= 0.8 * len(sample) and c > top_sc:
            top, top_sc = sep, c
            if sep == "," and any(comma_decimal(sample, s) for s in (";", "\t")):
                top_sc = c * 0.3
    return top


def data_block(lines: list[str], sep: str) -> tuple[int, int, int]:
    """Longest run of consecutive lines with the same number of mostly numeric fields: (start, end, ncol)."""
    best = (0, 0, 0)
    i, N = 0, len(lines)
    while i < N:
        parts = split(lines[i], sep)
        nnum = sum(isnum(p) for p in parts)
        if len(parts) >= 2 and nnum >= 2 and nnum >= len(parts) - 2:
            j = i + 1
            ncol = len(parts)
            while j < N:
                pj = split(lines[j], sep)
                if not lines[j].strip():
                    break
                if abs(len(pj) - ncol) > 1 or sum(isnum(p) for p in pj) < 2:
                    break
                j += 1
            if j - i > best[1] - best[0]:
                best = (i, j, ncol)
            i = j
        else:
            i += 1
    return best


# ----------------------------------------------------------------------------- headers and units
_UNIT_IN = re.compile(r"\s*(?:\(([^()]*)\)|\[([^\[\]]*)\]|/\s*([^/;,\t]+)$|\bin\s+(\S+)$)\s*$")


def name_unit(h: str) -> tuple[str, str]:
    """`T (°C)`, `m [mg]`, `t / min`, `Masse in mg` -> (name, unit)."""
    h = h.strip().strip('"')
    m = _UNIT_IN.search(h)
    if m:
        unit = next(g for g in m.groups() if g is not None).strip()
        return h[:m.start()].strip(), unit
    return h, ""


# A unit row has mostly unit-like tokens. Single letters that are also common column names (m, t, T, c, x, y, A)
# are left out on purpose, so a header row "t T m" is not taken for units.
UNIT_ROW_GENERAL = re.compile(
    r"^\[?\(?("
    r"s|sec|min|h|d|ms|µs|us|°c|°f|k|mk|"
    r"mg|g|kg|µg|ug|ng|%|‰|ppm|ppb|"
    r"mol|mmol|µmol|umol|mol/l|mmol/l|µmol/l|umol/l|mol/kg|mol/m3|mol/m³|g/l|mg/l|µg/l|ug/l|g/ml|g/cm3|g/cm³|kg/m3|kg/m³|"
    r"l|ml|µl|ul|m3|m³|cm3|cm³|mm|cm|nm|µm|um|"
    r"pa|kpa|mpa|gpa|hpa|bar|mbar|atm|torr|mmhg|psi|"
    r"v|mv|µv|uv|ma|µa|ua|ω|ohm|s/m|ms/cm|µs/cm|us/cm|"
    r"j|kj|j/mol|kj/mol|j/g|j/\(mol\*?k\)|w|mw|w/g|mw/mg|"
    r"n|kn|mn|n/mm2|n/mm²|"
    r"1/s|s-1|s⁻¹|1/min|min-1|1/cm|cm-1|cm⁻¹|"
    r"%/min|mg/min|ml/min|°c/min|k/min|l/min|"
    r"au|a\.u\.|abs|-|–|1"
    r")\)?\]?$", re.I)


def is_unit_row(parts: list[str], pattern: re.Pattern | None = None) -> bool:
    """True when at least half (and at least two) of the non-empty tokens look like units."""
    pat = pattern or UNIT_ROW_GENERAL
    toks = [p.strip() for p in parts if p.strip()]
    if not toks:
        return False
    return sum(bool(pat.match(t)) for t in toks) >= max(2, len(toks) // 2)


def norm_unit(u: str) -> str:
    """Lower case, no spaces, deg/º → °, µ/μ → u (for comparing unit spellings)."""
    u = (u or "").strip().lower().replace(" ", "").replace("deg", "°").replace("º", "°")
    u = u.replace("°°", "°").replace("µ", "u").replace("μ", "u")
    return u


# ----------------------------------------------------------------------------- one call
def resolve_sep(sep) -> str | None:
    """`"tab"`, `"\\t"`, `"semicolon"`, `";"`, ... to the delimiter character; None/"auto"/"" stay None (= guess)."""
    if sep in (None, "", "auto"):
        return None
    try:
        return SEPARATORS[str(sep).lower() if len(str(sep)) > 1 else sep]
    except KeyError:
        raise ValueError(f"unknown delimiter {sep!r} (tab, semicolon, comma, space)") from None


def resolve_decimal(decimal) -> str | None:
    """`","`, `"."`, `"comma"`, `"point"`; None/"auto"/"" = guess."""
    if decimal in (None, "", "auto"):
        return None
    d = {"comma": ",", "point": ".", "dot": ".", ",": ",", ".": "."}.get(str(decimal).lower())
    if d is None:
        raise ValueError(f"unknown decimal separator {decimal!r} (comma or point)")
    return d


def sniff(text: str, *, sep: str | None = None, decimal: str | None = None) -> dict:
    """First guess for a text table: delimiter, decimal comma, data block, header row and unit row.

    sep / decimal override the guess (`"tab"`, `";"`, ... and `","` or `"."`); the result then carries
    `"sep_guessed": False` / `"decimal_guessed": False` so a page can show what was chosen and by whom.

    Returns {"sep", "dec_comma", "start", "end", "ncol", "header": index | None, "units": index | None,
    "sep_guessed", "decimal_guessed"} (indices into `text.splitlines()`)."""
    lines = text.splitlines()
    sep_o, dec_o = resolve_sep(sep), resolve_decimal(decimal)
    sep = sep_o if sep_o is not None else sniff_sep(lines)
    if dec_o is not None:
        dec = dec_o == ","
    else:
        dec = comma_decimal(lines, sep) if sep != "," else False
    i, j, ncol = data_block(lines, sep)
    header = units = None
    k = i - 1
    while k >= 0 and not lines[k].strip():
        k -= 1
    if k >= 0 and is_unit_row(split(lines[k], sep)):
        units, k = k, k - 1
        while k >= 0 and not lines[k].strip():
            k -= 1
    if k >= 0:
        parts = split(lines[k], sep)
        if len(parts) >= max(2, ncol - 1) and sum(isnum(p) for p in parts) < 2:
            header = k
    return {"sep": sep, "dec_comma": dec, "start": i, "end": j, "ncol": ncol, "header": header, "units": units,
            "sep_guessed": sep_o is None, "decimal_guessed": dec_o is None}


# ----------------------------------------------------------------------------- numeric table in one call
def read_numeric_table(text: str, *, sep: str | None = None, decimal: str | None = None, keep_codes: bool = False,
                       min_numeric: int = 2) -> tuple[list[list[float]], list[str] | None, dict]:
    """The numeric block of a text export: `(rows, header, meta)`.

    rows    list of float lists (NaN for an empty or non-numeric cell inside the block)
    header  column names from the line above the block (unit row skipped), or None
    meta    {"sep", "dec_comma", "ncol", "start", "end", "units": list | None, "preamble": [lines before the
            header], "footer": [lines after the block], "sep_guessed", "decimal_guessed", "text_cells": n}

    sep / decimal override the guess as in `sniff`. keep_codes: cells such as `007` count as NaN (not numbers) and
    are counted in meta["text_cells"], so the caller can re-read that column as text.
    Base of ftir.read_table, tga.parse_table and the hardness table reader; each module applies its own scoring on
    top. The data block is the longest run of consistent lines (see `data_block`)."""
    s = sniff(text, sep=sep, decimal=decimal)
    lines = text.splitlines()
    sp, dec = s["sep"], (s["dec_comma"])
    dsign = "," if dec else "."
    if sp == ",":
        dsign = "."                                 # comma cannot be both delimiter and decimal sign
    rows, text_cells = [], 0
    for ln in lines[s["start"]:s["end"]]:
        if not ln.strip():
            continue
        vals = []
        for p in split(ln, sp):
            v = number(p, dsign, keep_codes) if p.strip() else None
            if v is None and p.strip() and keep_codes and is_code(p):
                text_cells += 1
            vals.append(math.nan if v is None else v)
        rows.append(vals)
    header = None
    if s["header"] is not None:
        header = split(lines[s["header"]], sp)
    units = split(lines[s["units"]], sp) if s["units"] is not None else None
    first = s["header"] if s["header"] is not None else (s["units"] if s["units"] is not None else s["start"])
    meta = {"sep": sp, "dec_comma": dec, "ncol": s["ncol"], "start": s["start"], "end": s["end"], "units": units,
            "preamble": [x for x in lines[:first] if x.strip()], "footer": [x for x in lines[s["end"]:] if x.strip()],
            "sep_guessed": s["sep_guessed"], "decimal_guessed": s["decimal_guessed"], "text_cells": text_cells}
    return rows, header, meta
