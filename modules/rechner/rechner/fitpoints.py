"""Einzelne Punkte aus einer Anpassung nehmen, nur für eine Abbildung (labcompose.points_option).

Ein Ausgleich im Bild ist ein dict: ``key`` (Zeile), ``part`` (seine Kurve), ``data`` (Teil der Messpunkte; "" wenn sie
nicht gezeichnet sind, None wenn sie keine eigene Reihe sind), ``name``, ``color``, ``nparams``, ``rows``, ``x``, ``y``
und ``refit``. Die Punkte heissen nach ihrer Tabellenzeile (ab 1), so bleiben die Namen beim Neuzeichnen gleich, auch
wenn einzelne Zeilen Lücken haben. Text zur Anpassung und Werte im Bericht bleiben beim Ausgleich über alle Punkte.
"""
from __future__ import annotations

import math
import re

import labcompose

# Je Punkt gibt es einen Schalter im Fenster: über 60 Punkte wäre die Liste nicht mehr bedienbar.
MAX_POINTS = 60


def choose(candidates: list, fig: str) -> list:
    """Die Anpassungen eines Bildes, die Punkte zur Wahl stellen: es muss mehr Punkte geben, als bleiben müssen
    (mehr als Parameter), und höchstens MAX_POINTS. ``fig``: die Abbildung, Teil der festen Kennung ``of``."""
    names = [c["name"] for c in candidates]
    out = []
    for k, c in enumerate(candidates, 1):
        pts = [(int(i) + 1, float(x), float(y)) for i, x, y in zip(c["rows"], c["x"], c["y"])
               if math.isfinite(x) and math.isfinite(y)]
        need = c["nparams"] + 1
        if c["nparams"] < 1 or not need < len(pts) <= MAX_POINTS:
            continue
        name = c["name"] if names.count(c["name"]) == 1 else f"{c['name']} ({k})"
        out.append({**c, "id": "ohne-" + re.sub(r"^z\.", "", c["part"]).replace(".", "-"), "of": f"{fig}:{c['key']}",
                    "name": name, "min": need, "points": pts, "nr": k, "many": len(candidates) > 1})
    return out


def _caption_name(f: dict, de: bool) -> str:
    """Name einer Anpassung für die Bildunterschrift. Dort steht er in {?teil|…} und darf keine Klammern enthalten."""
    from labbundle import tex_escape
    text = tex_escape(re.sub(r"\s+", " ", re.sub(r"[{}\\~^$]", " ", f["name"])).strip())
    return (f"Anpassung {f['nr']}" if de else f"fit {f['nr']}") if not text or set(text) & set("{}") else text


def options(fits: list, title: str, lang: str = "de") -> list:
    """Die Optionen der Abbildung. Die Überschrift im Rechner endet meist ohne Punkt: dann beginnt der Zusatz mit einem.
    Bei mehreren Anpassungen endet er dann ohne, sonst stünden zwei Punkte, wo zwei Zusätze aufeinanderfolgen."""
    de = lang == "de"
    stopped = title.rstrip().endswith(".")
    hint = ("Gilt für diese Abbildung. Der Text zur Anpassung und die Werte im Bericht bleiben beim Ausgleich über alle "
            "Punkte." if de else
            "Applies to this figure. The fit text and the values in the report keep the fit through all points.")
    out = []
    for f in fits:
        which = f" ({_caption_name(f, de)})" if f["many"] else ""
        words = f" Nicht im Ausgleich{which}: Nr. {{list}}" if de else f" Not in the fit{which}: no. {{list}}"
        label = "Punkte im Ausgleich" if de else "Points in the fit"
        out.append(labcompose.points_option(
            [p[0] for p in f["points"]], f"{label}: {f['name']}" if f["many"] else label,
            ("" if stopped else ".") + words + ("." if stopped or not f["many"] else ""),
            id=f["id"], min_left=f["min"], needs=f["part"], hint=hint, of=f["of"]))
    return out


def caption(title: str, fits: list) -> str:
    """Die Bildunterschrift mit den Stellen für die Optionen. ``{parts}`` hält die Wörter der Teile bei der Überschrift,
    vor dem Zusatz. Ohne Option bleibt sie, wie sie ist, sonst stünde ``{opt:…}`` wörtlich im Bericht."""
    if not fits:
        return title
    t = title.rstrip()
    head = t[:-1] + "{parts}." if t.endswith(".") else t + "{parts}"
    return head + "".join("{?" + f["part"] + "|{opt:" + f["id"] + "}}" for f in fits)


def left_out(options_now, f: dict) -> set:
    """Die Nummern, die in dieser Abbildung nicht in der Anpassung ``f`` sind."""
    value = labcompose.point_list((options_now or {}).get(f["id"]), [str(p[0]) for p in f["points"]])
    out = {int(v) for v in value.split(",") if v}
    return out if len(f["points"]) - len(out) >= f["min"] else set()


def chosen(fits, options_now) -> list:
    """[(Anpassung, ausgelassene Nummern)] für die Anpassungen, aus denen etwas ausgelassen ist."""
    pairs = [(f, left_out(options_now, f)) for f in fits or ()]
    return [(f, out) for f, out in pairs if out]


def blank(item: dict, lang: str = "de") -> dict:
    """Die Kurve einer Anpassung, die ohne diese Punkte nicht zu rechnen ist: keine Linie, die Legende sagt es."""
    why = "ohne diese Punkte nicht berechenbar" if lang == "de" else "cannot be fitted without these points"
    return {**item, "x": [], "y": [], "kw": {**item["kw"], "label": f"{item['name']}: {why}".replace("$", r"\$")}}


def draw_out(ax, picked: list, on, lang: str = "de") -> None:
    """Die ausgelassenen Punkte, hohl, in der Farbe ihrer Anpassung und über dem gefüllten Punkt. Fehlt derselbe Punkt in
    zwei Anpassungen, liegen die Ringe ineinander. Sie gehören zur Kurve und fallen mit ihr oder den Messpunkten weg."""
    import labstyle
    word = "nicht im Ausgleich" if lang == "de" else "not in the fit"
    for j, (f, out) in enumerate(picked):
        data = f.get("data")
        if not on(f["part"]) or (data is not None and not (data and on(data))):
            continue
        pts = [p for p in f["points"] if p[0] in out]
        label = f"{word}: {f['name']}" if f["many"] else word
        labstyle.layer(ax.plot([p[1] for p in pts], [p[2] for p in pts], linestyle="none", marker="o", ms=6 + 1.6 * j,
                               mfc="white", mec=f["color"], mew=1.2, zorder=5 - 0.01 * j,
                               label=label.replace("$", r"\$")), f["part"])


def clickable(ax, fits, on) -> None:
    """Die Punkte, die sich im Bearbeitungsfenster anklicken lassen (nach der letzten Skalierung aufrufen)."""
    if fits:
        ax._lab_points = [{"option": f["id"], "points": f["points"]} for f in fits if on(f["part"])]
