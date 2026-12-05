"""Electrochemistry instrument files (ticket EC-10): text exports of BioLogic EC-Lab (.mpt), Gamry (.DTA),
CH Instruments (.txt), PalmSens PSTrace (.csv), Arbin and Neware (.csv), Metrohm Autolab NOVA (.txt), and any
delimited table whose column names say what they hold.

``read(text, name="")`` returns {format, kind, columns: [{name, unit, values}], roles: {role: column index}, meta}.
Roles: t [s], E [V], I [A], cycle, f [Hz], Zre [Ω], Zim [Ω] (Z'' with its sign: negative for capacitive behaviour),
Q [mAh]. Values of the role columns are converted to these units (mA → A, mV → V, h:mm:ss → s, kΩ → Ω, …); other
columns are left as they are. ``kind`` guesses the technique from the roles: "eis" (f, Zre, Zim), "cycler" (cycle
or charge counter and a time base of hours), "cv" (E and I and E turns back), "ca" (t and I, E constant),
"ocp" (t and E, no I), "lsv" (E and I), "" otherwise.

The parsers follow the published layouts of the export formats; they are tested with synthetic files written in
those layouts, not with files from every instrument and software version. A file that does not match falls back to
the generic table reader.
"""
from __future__ import annotations

import re

import numpy as np


class EchemFileError(ValueError):
    pass


_NUM = re.compile(r"^[+-]?(\d+([.,]\d*)?|[.,]\d+)([eE][+-]?\d+)?$")


def _num(s: str):
    s = s.strip()
    if not s or not _NUM.match(s):
        return None
    return float(s.replace(",", "."))


def _hms(s: str):
    """h:mm:ss(.s) or d-hh:mm:ss → seconds."""
    m = re.match(r"^(?:(\d+)-)?(\d+):(\d{1,2}):(\d{1,2}(?:[.,]\d+)?)$", s.strip())
    if not m:
        return None
    d, h, mi, se = m.groups()
    return (int(d or 0) * 24 + int(h)) * 3600 + int(mi) * 60 + float(se.replace(",", "."))


def _split(line: str, delim: str | None):
    return [c.strip().strip('"') for c in (line.split(delim) if delim else line.split())]


def _is_unit(u: str) -> bool:
    u = u.strip()
    return bool(u) and (u.lower() in _SCALE or u in _SCALE or u.lower() in _OTHER_UNITS)


def _name_unit(h: str):
    """'Ewe/V' → ('Ewe', 'V'); 'Current(mA)' → ('Current', 'mA'); '<I>/mA' → ('<I>', 'mA'); 'Time [s]' → ('Time', 's');
    a bare unit as the name ('V', 'µA', as PSTrace writes) → ('Potential', 'V'), ('Current', 'µA')."""
    h = h.strip()
    if "/" in h:
        a, _, b = h.rpartition("/")
        if a and _is_unit(b):
            return a.strip(), b.strip()
    m = re.match(r"^(.*\S)\s*[\[(]([^\[\]()]+)[\])]$", h)
    if m and _is_unit(m.group(2)):
        return m.group(1).strip(), m.group(2).strip()
    if _is_unit(h):
        dim = {"v": "Potential", "mv": "Potential", "a": "Current", "ma": "Current", "ua": "Current", "µa": "Current",
               "μa": "Current", "na": "Current", "s": "Time", "hz": "Freq"}.get(h.lower())
        if dim:
            return dim, h
    return h, ""


# ----------------------------------------------------------------------------- roles and units
_ROLE_PAT = [
    ("f", r"^(freq(uency)?|f)$"),
    ("Zre", r"^(re\(z\)|zreal|z'|z_?re|z real|zre)$"),
    ("Zim", r"^(-?im\(z\)|zimag|z''|z\"|-z''|-z\"|z_?im|z imag|zim|-zim|-zimag)$"),
    ("cycle", r"^(cycle( number| index| id)?|cycle_index|cycle_id|cycle id|cyc)$"),
    ("t", r"^(time|t|test_time|test time|total time|elapsed time|corrected time|time_s)$"),
    ("E", r"^(ewe|e|potential|voltage|vf|we\(1\)\.potential|u|e we|ecell|v)$"),
    ("I", r"^(<i>|i|current|im|we\(1\)\.current|i/ma|current_a)$"),
    ("Q", r"^(\(q-qo\)|q charge/discharge|capacity|charge_capacity|q)$"),
]
_SCALE = {
    "s": 1.0, "sec": 1.0, "ms": 1e-3, "min": 60.0, "h": 3600.0, "hr": 3600.0,
    "v": 1.0, "mv": 1e-3, "v vs. ref.": 1.0, "v vs ref": 1.0,
    "a": 1.0, "ma": 1e-3, "ua": 1e-6, "µa": 1e-6, "μa": 1e-6, "na": 1e-9,
    "hz": 1.0, "khz": 1e3, "ohm": 1.0, "Ω": 1.0, "kohm": 1e3, "kΩ": 1e3, "mohm": 1e6,
    "mah": 1.0, "ah": 1000.0, "c": 1 / 3.6, "ma.h": 1.0, "a.h": 1000.0, "mc": 1 / 3600.0,
}
_OTHER_UNITS = {"deg", "°", "%", "#", "bits", "deg c", "°c", "v/s", "w", "wh", "mwh", "s/cm", "ohm.cm²", "v/ma"}


def _roles(names, units):
    roles = {}
    low_all = [re.sub(r"\s+", " ", n.strip().lower()) for n in names]
    for pref in ("test_time", "total time", "time"):
        if pref in low_all:
            roles["t"] = low_all.index(pref)
            break
    for k, (n, u) in enumerate(zip(names, units)):
        low = re.sub(r"\s+", " ", n.strip().lower())
        for role, pat in _ROLE_PAT:
            if role not in roles and re.match(pat, low):
                if role == "I" and low == "im" and "Zim" in roles:
                    continue
                roles[role] = k
                break
    return roles


def _finish(fmt, names, units, rows, meta=None, extra_roles=None, cycles=None) -> dict:
    if not rows:
        raise EchemFileError("keine Datenzeilen")
    w = max(len(r) for r in rows)
    names = list(names) + [f"col{k + 1}" for k in range(len(names), w)]
    units = list(units) + [""] * (w - len(units))
    cols = []
    for k in range(w):
        vals = []
        for r in rows:
            x = r[k] if k < len(r) else None
            if isinstance(x, str):
                v = _num(x)
                x = v if v is not None else (_hms(x) if _hms(x) is not None else x)
            vals.append(x)
        cols.append({"name": names[k], "unit": units[k], "values": vals})
    roles = _roles(names, units)
    roles.update(extra_roles or {})
    if cycles is not None:
        cols.append({"name": "cycle", "unit": "", "values": cycles})
        roles["cycle"] = len(cols) - 1
    for role, k in roles.items():
        c = cols[k]
        u = c["unit"].strip()
        if role in ("t", "E", "I", "f", "Zre", "Zim", "Q"):
            fac = _SCALE.get(u.lower(), _SCALE.get(u, None))
            if fac is None and u:
                continue                                         # unknown unit: leave the column, say so in meta
            neg = role == "Zim" and c["name"].strip().startswith("-")
            c["values"] = [(-x if neg else x) * (fac or 1.0) if isinstance(x, (int, float)) else None for x in c["values"]]
            c["si"] = True
    meta = dict(meta or {})
    return {"format": fmt, "kind": _kind(cols, roles), "columns": cols, "roles": roles, "meta": meta, "n": len(rows)}


def _arr(cols, roles, r):
    if r not in roles:
        return None
    a = np.array([x if isinstance(x, (int, float)) else np.nan for x in cols[roles[r]]["values"]], float)
    return a


def _kind(cols, roles):
    has = lambda *r: all(x in roles for x in r)                  # noqa: E731
    if has("f", "Zre", "Zim"):
        return "eis"
    if has("cycle", "I", "E", "t"):
        I, t, c = _arr(cols, roles, "I"), _arr(cols, roles, "t"), _arr(cols, roles, "cycle")
        ncyc = max(1, len(np.unique(c[np.isfinite(c)])))
        if np.nanmax(I) > 0 > np.nanmin(I) and (np.nanmax(t) - np.nanmin(t)) / ncyc > 1800:
            return "cycler"
    if has("E", "I"):
        E = _arr(cols, roles, "E")
        if np.nanmax(E) - np.nanmin(E) < 0.005:
            return "ca" if "t" in roles else ""
        return "cv" if _turns(E) >= 1 else "lsv"
    if has("t", "E"):
        return "ocp"
    if has("t", "I"):
        return "ca"
    return ""


def _turns(E):
    d = np.diff(E[np.isfinite(E)])
    d = d[np.abs(d) > 1e-9]
    if len(d) < 3:
        return 0
    s = np.sign(d)
    # count sustained reversals only (ignore noise: a reversal must hold for 3 steps)
    n, cur, run = 0, s[0], 0
    for x in s[1:]:
        if x != cur:
            run += 1
            if run >= 3:
                n, cur, run = n + 1, x, 0
        else:
            run = 0
    return n


# ----------------------------------------------------------------------------- formats
def _mpt(lines):
    n_hdr = None
    for ln in lines[:5]:
        m = re.search(r"Nb header lines\s*:\s*(\d+)", ln)
        if m:
            n_hdr = int(m.group(1))
    if not n_hdr:
        raise EchemFileError("EC-Lab: 'Nb header lines' fehlt")
    head = lines[n_hdr - 1]
    hdr = [h for h in head.rstrip("\n").split("\t")]
    while hdr and not hdr[-1].strip():
        hdr.pop()
    names, units = zip(*[_name_unit(h) for h in hdr])
    rows = [ln.rstrip("\n").split("\t")[:len(hdr)] for ln in lines[n_hdr:] if ln.strip()]
    tech = next((ln.strip() for ln in lines[2:6] if ln.strip() and ":" not in ln), "")
    return _finish("biologic_mpt", names, units, rows, {"technique": tech})


def _dta(lines):
    meta, tables, k = {}, [], 0
    while k < len(lines):
        p = lines[k].rstrip("\n").split("\t")
        if len(p) >= 2 and p[0] and p[1] == "TABLE" and k + 2 < len(lines):
            names = [x.strip() for x in lines[k + 1].rstrip("\n").split("\t")[1:]]
            units = [x.strip() for x in lines[k + 2].rstrip("\n").split("\t")[1:]]
            rows, j = [], k + 3
            while j < len(lines) and lines[j].startswith("\t") and lines[j].strip():
                rows.append([x.strip() for x in lines[j].rstrip("\n").split("\t")[1:]])
                j += 1
            tables.append((p[0], names, units, rows))
            k = j
            continue
        if len(p) >= 3 and p[0] and p[0].isupper() and p[1] in ("LABEL", "QUANT", "IQUANT", "POTEN", "SELECTOR", "TOGGLE", "STRING"):
            meta[p[0]] = p[2]
        elif p[0] == "TAG" and len(p) > 1:
            meta["TAG"] = p[1]
        k += 1
    curves = [t for t in tables if t[0].startswith(("CURVE", "ZCURVE"))]
    if not curves:
        raise EchemFileError("Gamry: keine CURVE- oder ZCURVE-Tabelle")
    if curves[0][0].startswith("ZCURVE"):
        _, names, units, rows = curves[0]
        return _finish("gamry_dta", names, units, rows, meta)
    names, units = curves[0][1], curves[0][2]
    rows, cyc = [], []
    for n, (_, _, _, r) in enumerate(curves, 1):
        rows += r
        cyc += [n] * len(r)
    gam = {"Vf": "E", "Im": "I", "T": "t"}
    extra = {gam[n]: i for i, n in enumerate(names) if n in gam}
    return _finish("gamry_dta", names, units, rows, meta, extra_roles=extra, cycles=cyc if len(curves) > 1 else None)


def _chi(lines):
    for k, ln in enumerate(lines):
        if re.match(r"^\s*(Potential/V|Time/sec|Freq/Hz)\s*,", ln):
            hdr = [h.strip() for h in ln.split(",")]
            names, units = zip(*[_name_unit(h.replace("/sec", "/s")) for h in hdr])
            names = ["Z'" if n.lower() == "z'" else ("Z''" if n.lower() in ('z"', "z''") else n) for n in names]
            rows = [[c.strip() for c in r.split(",")] for r in lines[k + 1:] if r.strip() and _num(r.split(",")[0]) is not None]
            return _finish("chi_txt", names, units, rows, {"technique": next((x.strip() for x in lines[:4] if x.strip() and not re.search(r"\d{4}", x)), "")})
    raise EchemFileError("CHI: Kopfzeile Potential/V, Time/sec oder Freq/Hz fehlt")


def _generic(lines, fmt="table"):
    sample = "".join(lines[:50])
    delim = max(("\t", ";", ","), key=lambda d: sample.count(d)) if any(d in sample for d in "\t;,") else None
    split = [_split(ln, delim) for ln in lines]
    hdr_i = None
    for k, cells in enumerate(split[:200]):
        if len(cells) >= 2 and sum(_num(c) is None for c in cells) >= max(2, len(cells) - 1):
            nxt = split[k + 1] if k + 1 < len(split) else []
            if len(nxt) >= 2 and sum(_num(c) is not None or _hms(c) is not None for c in nxt) >= len(nxt) // 2 + 1:
                hdr_i = k
                break
    if hdr_i is None:
        raise EchemFileError("keine Kopfzeile mit Spaltennamen über Zahlenzeilen gefunden")
    names, units = zip(*[_name_unit(h) for h in split[hdr_i]])
    rows = [r for r in split[hdr_i + 1:] if r and any(c for c in r)]
    low = " ".join(n.lower() for n in names)
    if "cycle_index" in low or "test_time" in low:
        fmt = "arbin_csv"
    elif "cycle id" in low or "step type" in low:
        fmt = "neware_csv"
    elif "we(1)" in low:
        fmt = "nova_txt"
    elif any(u in ("µA", "uA", "V") for u in units) and fmt == "table" and lines and lines[0].lower().startswith(("date and time", "pstrace", "method")):
        fmt = "palmsens_csv"
    return _finish(fmt, names, units, rows)


def read(text: str, name: str = "") -> dict:
    if isinstance(text, bytes):
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                text = text.decode(enc)
                break
            except UnicodeDecodeError:
                continue
    lines = str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    first = "\n".join(lines[:3])
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    if "EC-Lab ASCII FILE" in first or "BT-Lab ASCII FILE" in first or ext == "mpt":
        return _mpt(lines)
    if lines and lines[0].strip() == "EXPLAIN" or ext == "dta":
        return _dta(lines)
    if any(re.match(r"^\s*(Potential/V|Time/sec|Freq/Hz)\s*,", ln) for ln in lines[:80]):
        return _chi(lines)
    fmt = "palmsens_csv" if re.search(r"pstrace|palmsens", first, re.I) else "table"
    return _generic(lines, fmt)


def arrays(res: dict) -> dict:
    """The role columns as float arrays (NaN where a cell is not a number)."""
    return {r: _arr(res["columns"], res["roles"], r) for r in res["roles"]}
