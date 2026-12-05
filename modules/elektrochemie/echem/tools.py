"""Werkzeug des Moduls als Funktion req -> Ergebnis (JSON-tauglich). Server und Bericht rufen dasselbe auf.

Die Rechnung steht in der SDK (labechem.tool), dieselbe wie im Werkzeug "Elektrochemie" der Werkstoffe; hier nur der
Zugriff auf die geladenen Dateien und die Quellen je Ansicht.
"""
from __future__ import annotations

import labsection as LS
from labechem import tool as ET
from labechem import views as EW
from labsection import ToolError

TOOLS = ("elektrochemie",)
ERRORS = (ToolError,)


class Ctx:
    """Zugriff auf die geladenen Dateien: {iid: {"kind", "name", "obj"}}; ``obj`` ist der Text der Datei."""

    def __init__(self, items: dict | None = None):
        self.items = items or {}

    def get(self, iid, kind=None):
        it = self.items.get(str(iid))
        if it is None:
            raise LookupError("Datei nicht geladen")
        if kind and it["kind"] != kind:
            raise ToolError(f"{it['name']} ist keine {kind}-Datei")
        return it


DISPATCH = {"elektrochemie": ET.elektrochemie}


def run(name: str, req: dict, ctx: Ctx) -> dict:
    fn = DISPATCH.get(name)
    if fn is None:
        raise LookupError(f"Werkzeug „{name}“ unbekannt")
    out = LS.call_tool(fn, name, req, ctx, ERRORS, "elektrochemie")
    return EW.annotate(out, (req or {}).get("lang", "de"))
