"""Exports of a document: PDF, SVG, PNG, EPS, the document as JSON, a template (no data), and a standalone Python script.

The standalone script holds the data and every drawing call, needs only numpy and matplotlib, and reproduces the figure.
An approved user script is added at its end; a script that was not approved is left out and the file says so.
"""
from __future__ import annotations

import inspect
import json
import re

import matplotlib.pyplot as plt

from . import doc as D
from . import figure as F
from . import script as SC
from . import tables as T
from . import tickfmt
from .messages import DiagError, Notes
from .record import Recorder

MIME = {"png": "image/png", "pdf": "application/pdf", "svg": "image/svg+xml", "eps": "application/postscript",
        "json": "application/json", "template": "application/json", "py": "text/x-python; charset=utf-8"}
EXT = {"png": "png", "pdf": "pdf", "svg": "svg", "eps": "eps", "json": "diagramme.json", "template": "vorlage.diagramme.json", "py": "py"}
_IMPORTS = {"LineCollection": "matplotlib.collections", "Rectangle": "matplotlib.patches", "Ellipse": "matplotlib.patches"}


def file_name(doc: dict, fmt: str) -> str:
    stem = re.sub(r"[^\w.-]+", "_", doc.get("title") or "diagramm", flags=re.UNICODE).strip("_.")[:60] or "diagramm"
    return f"{stem}.{EXT[fmt]}"


def _script_state(doc: dict, store) -> str:
    """off, approved or refused."""
    sc = doc["script"]
    if sc["mode"] == "off" or not sc["code"].strip():
        return "off"
    return "approved" if store is not None and store.approved(sc["code"]) else "refused"


def refused_note(notes: Notes) -> None:
    notes.add("Skript nicht freigegeben: es wurde nicht ausgeführt.", "Script not approved: it was not run.", "script")


def image(doc: dict, tabs: dict, fmt: str, lang: str, dpi, notes: Notes, store) -> bytes:
    """The figure as a file, through the approved script when the document has one."""
    pix = F.checked_dpi(doc, dpi, notes)
    state = _script_state(doc, store)
    if state == "refused":
        refused_note(notes)
    if state == "approved":
        res = SC.run(store, doc, tabs, lang, pix, (fmt,))
        if res["ok"] and fmt in res["files"]:
            return res["files"][fmt]
        notes.add(f"Skript fehlgeschlagen: {res['error']}", f"Script failed: {res['error']}", "script")
    out = F.render(doc, None, lang, fmt, pix, notes, hit=False, tabs=tabs)
    return out["image"]


# ------------------------------------------------------------------------------ standalone script
def _rc_source(rc: dict) -> str:
    lines = ["plt.rcParams.update({"]
    for k in sorted(rc):
        v = rc[k]
        if isinstance(v, (bool, int, float, str)) or v is None:
            lines.append(f"    {k!r}: {v!r},")
        elif isinstance(v, (list, tuple)) and all(isinstance(x, (bool, int, float, str)) for x in v):
            lines.append(f"    {k!r}: {list(v)!r},")
    lines.append("})")
    return "\n".join(lines)


def _tables_source(rec: Recorder, tabs: dict) -> str:
    lines = ["tables = {"]
    for t in tabs.values():
        lines.append(f"    {t.id!r}: {{")
        for k, a in t.data.items():
            lines.append(f"        {k!r}: {rec.code(a)},")
        lines.append("    },")
    lines.append("}")
    return "\n".join(lines)


def standalone(doc: dict, tabs: dict, lang: str, notes: Notes, store) -> str:
    """A Python file that draws this figure with numpy and matplotlib only."""
    rec = Recorder(True)
    state = _script_state(doc, store)
    with F.style_context(doc, notes) as rc:
        S = F.build(doc, tabs, lang, notes, rec=rec, dpi=F.checked_dpi(doc, None, notes))
        panels = {P.id: rec.code(P.ax) for P in S.panels if P.ax is not None}
        plt.close(S.fig)
    head = ['"""Standalone figure from Folio Lab (Diagramme). Needs only numpy and matplotlib: python this_file.py"""',
            "import math", "", "import matplotlib", 'matplotlib.use("Agg")', "import matplotlib.pyplot as plt", "import numpy as np",
            "from matplotlib.ticker import AutoMinorLocator, FuncFormatter, LogLocator, MaxNLocator, MultipleLocator"]
    for name in sorted(rec.imports):
        head.append(f"from {_IMPORTS[name]} import {name}")
    parts = ["\n".join(head), inspect.getsource(tickfmt.fmt_tick).rstrip(), _rc_source(rc), rec.source()]
    tail = []
    sc = doc["script"]
    if state == "approved":
        tail += ["", "# ---- the document's script (approved in Folio Lab)", _tables_source(rec, tabs),
                 "axes = {" + ", ".join(f"{k!r}: {v}" for k, v in panels.items()) + "}", "results = {}", sc["code"].rstrip(), ""]
    elif state == "refused":
        refused_note(notes)
        tail += ["", "# The document holds a script that was not approved. It is not part of this file.", ""]
    dpi = doc["figure"]["dpi"]
    tail += [f'fig.savefig("figure.pdf")', f'fig.savefig("figure.png", dpi={int(dpi)})', 'print("figure.pdf, figure.png")', ""]
    return "\n\n".join(parts) + "\n" + "\n".join(tail)


# ------------------------------------------------------------------------------ dispatch
def export(doc: dict, tabs: dict, fmt: str, lang: str, dpi, notes: Notes, store) -> bytes:
    if fmt in ("png", "pdf", "svg", "eps"):
        return image(doc, tabs, fmt, lang, dpi, notes, store)
    if fmt == "json":
        return json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=1).encode("utf-8")
    if fmt == "template":
        return json.dumps(D.strip_data(doc), ensure_ascii=False, allow_nan=False, indent=1).encode("utf-8")
    if fmt == "py":
        return standalone(doc, tabs, lang, notes, store).encode("utf-8")
    raise DiagError(f"Unbekanntes Exportformat: {str(fmt)[:20]}", f"Unknown export format: {str(fmt)[:20]}")
