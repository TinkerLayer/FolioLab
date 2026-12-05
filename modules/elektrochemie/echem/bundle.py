"""Ergebnisse für den Berichtseditor (Format folio-lab-bundle/1).

Ein Bericht besteht aus Abschnitten {"tool": "elektrochemie", "req"}; jeder wird mit demselben Werkzeug wie auf der Seite
gerechnet (tools.run) und von labechem.report geschrieben: Abbildungen, Tabellen, Methodentext, Ergebnisse, Werte mit
Gruppe und Gleichung (labechem.values), Quellen. Der Abschnitt heisst wie im Werkstoffe-Werkzeug ``elektrochemie``, die
Werte also ``elektrochemie-…``: ein Bericht kann von dort hierher wechseln, ohne dass seine Wertverweise brechen.
"""
from __future__ import annotations

import labsection as LS
from labechem import report as ER
from labechem import values as EV

from . import tools as T

NAMES = {"elektrochemie": ("Elektrochemie", "Electrochemistry")}
WRITERS = {"elektrochemie": ER.w_elektrochemie}


class Cat(LS.Cat):
    """Werte mit den Gruppen der Elektrochemie (labechem.values.GROUPS)."""

    groups = {**LS.GROUPS, **EV.GROUPS}
    tool_names = NAMES


def extend(s, tool: str, res: dict, req: dict) -> None:
    """Werte eines Abschnitts ergänzen und beschreiben (Gruppe, Symbol, Gleichung); ein Fehler bleibt sichtbar."""
    c = Cat(s)
    EV._elektrochemie(c, res, req)
    LS.unc_values(c, res)
    c.finish(tool)


def name_section(s, tool: str, res: dict, req: dict, nth: int, used: set) -> None:
    LS.name_section(s, tool, res, req, nth, used, NAMES)


def used_items(sections: list[dict]) -> list[str]:
    """IDs geladener Dateien, die die Abschnitte brauchen (für die Quelle des Bundles)."""
    out = []
    for s in sections:
        iid = (s.get("req") or {}).get("item")
        if iid and str(iid) not in out:
            out.append(str(iid))
    return out


def build(request: dict, ctx: T.Ctx, files: dict[str, bytes]) -> dict:
    return LS.build_bundle(request, ctx, files, module="elektrochemie", module_name=("Elektrochemie", "Electrochemistry"),
                           title_prefix=("", ""), names=NAMES, writers=WRITERS, run=T.run,
                           extend=extend, name_section=name_section)
