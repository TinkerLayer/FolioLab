"""CSV of the results of a workspace: every calculation line with its value (lists and matrices one row per entry) and
the quantities of every sheet. One file, UTF-8 with a byte-order mark so that Excel opens it; German: ``;`` and a decimal
comma, English: ``,`` and a decimal point."""
from __future__ import annotations

import csv
import io

from . import units as U
from . import workspace as W


def _flat(v, path=()):
    """(index tuple, scalar) for a number, a list or a nested list."""
    if isinstance(v, list):
        for i, x in enumerate(v, 1):
            yield from _flat(x, path + (i,))
    else:
        yield path, v


def _text(v, lang: str) -> str:
    if isinstance(v, bool) or v is None:
        return "" if v is None else str(v).lower()
    if isinstance(v, dict) and "re" in v:                     # complex number
        s = f"{v['re']:.12g} {'+' if v.get('im', 0) >= 0 else '-'} {abs(v.get('im', 0)):.12g}i"
    elif isinstance(v, (int, float)):
        s = f"{v:.12g}"
    else:
        s = str(v)
    return s.replace(".", ",") if lang == "de" and isinstance(v, (int, float, dict)) and not isinstance(v, bool) else s


def results_csv(req: dict, lang: str = "de") -> str:
    """CSV text for a workspace request (same body as /api/workspace)."""
    de = lang != "en"
    runs, _ = W.run_all({**req, "unc": "off"}, req.get("envs") or [])
    head = (["Blatt", "Zeile", "Name", "Index", "Wert", "Einheit", "Ausdruck"] if de else
            ["Sheet", "Line", "Name", "Index", "Value", "Unit", "Expression"])
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";" if de else ",", lineterminator="\r\n")
    w.writerow(head)
    for k, (env, _sh, out) in enumerate(runs, 1):
        sheet = str(env.get("name") or f"{'Blatt' if de else 'Sheet'} {k}")
        for q in out.get("known") or []:                      # values and derived values of the sheet, in SI
            kind = U.KINDS.get(q.get("kind"))
            w.writerow([sheet, "", q["sym"], "", _text(q["si"], lang), (kind.si if kind else "").replace("*", "·"), ""])
        for n, it in enumerate([i for i in env.get("items") or [] if i.get("type") == "calc"], 1):
            o = (out.get("lines") or {}).get(str(it.get("id"))) or {}
            if o.get("error") or o.get("empty"):
                continue
            val = (o.get("result") or {}).get("value")
            if val is None:
                continue
            name = o.get("name") or ""
            unit = "" if o.get("unit") in (None, "?") else o["unit"]
            for path, x in _flat(val):
                w.writerow([sheet, n, name, ",".join(str(i) for i in path) if path else "", _text(x, lang), unit,
                            str(it.get("src") or "")])
    return "﻿" + buf.getvalue()
