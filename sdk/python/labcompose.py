"""Figures a user composes: what a figure shows, the module's options for it, and a second figure beside it.

A module declares what a figure *can* show as parts of ``Bundle.add_figure`` (see docs/MODULES.md, "Composed figures"):

- a part with ``"off": True`` is available but not drawn until the user switches it on;
- ``"group"`` is the heading it is listed under, ``"parent"`` a part it depends on (the numbers of the peaks need the
  peaks), ``"hint"`` one line of explanation;
- ``options`` are choices that change the drawing (the x axis), ``presets`` named sets of parts.

The figure function may take the keywords ``show`` (set of part ids to draw) and ``options`` ({option id: value}). It
then draws only what is on. A function without them keeps working: its parts are hidden after drawing, as before.

The style spec carries the user's choice: ``parts`` ({id: {"hidden": bool}}), ``options``, and ``combine`` for a second
figure beside or below the first: {"figure": id, "layout": "side"|"stack", "ratio": 1.0, "letters": true, "parts": {...},
"options": {...}}. Both panels are drawn by their modules' functions into one matplotlib figure, so the result stays
vector graphics. A figure that was handed over already drawn can only join as a 300 dpi image.
"""
from __future__ import annotations

import inspect
import io
import threading
from contextlib import contextmanager

_local = threading.local()
_install_lock = threading.Lock()
PANEL_B = "b:"                  # part ids of the second panel carry this prefix


# ----------------------------------------------------------------------------- what is declared
def points_option(points, label: str, text: str, default=(), id: str = "ohne", min_left: int = 3, needs: str = "",
                  hint: str = "", of: str = "") -> dict:
    """An option that leaves single points out of a fitted function. ``points``: their numbers or names; its value is
    the comma list of those left out. ``text`` goes into the caption at ``{opt:<id>}`` while any is out ("{list}": which).
    ``min_left``: how many must stay in the fit. ``needs``: the part (the fit line) without which the choice has no effect.
    ``of``: what the points belong to; two panels of the same measurement leave out the same points. The figure function
    gets the list in ``options`` and refits; ``ax._lab_points = {"option": id, "points": [(point, x, y), ...]}`` makes the
    points clickable in the editing window."""
    return {"id": id, "kind": "points", "label": label, "choices": [[str(p), str(p)] for p in points],
            "default": ",".join(str(p) for p in default), "text": text, "min": int(min_left),
            **({"needs": needs} if needs else {}), **({"hint": hint} if hint else {}), **({"of": of} if of else {})}


def point_list(value, values) -> str:
    """The comma list of chosen points, in the order of ``values``; anything else is dropped."""
    want = {v.strip() for v in str(value or "").split(",")}
    return ",".join(v for v in values if v in want)


def clean_options(options) -> list[dict]:
    """Options of a figure: [{id, label, choices: [[value, label], ...], default}]. A choice of one is no choice,
    unless a ``note`` says why there is nothing else to choose (the window shows it greyed with the note). With
    ``"kind": "points"`` (see ``points_option``) several values are chosen at once."""
    out, seen = [], set()
    for o in options or []:
        if not isinstance(o, dict) or not o.get("id") or str(o["id"]) in seen:
            continue
        choices = []
        for c in o.get("choices") or []:
            if isinstance(c, (list, tuple)) and len(c) == 2:
                choices.append([str(c[0]), str(c[1])])
        if o.get("kind") == "points":
            keep = max(1, int(o.get("min") or 1))
            if len(choices) <= keep:                 # nothing could be left out
                continue
            entry = {"id": str(o["id"]), "kind": "points", "label": str(o.get("label") or o["id"]), "choices": choices,
                     "default": point_list(o.get("default"), [c[0] for c in choices]), "min": keep,
                     "text": str(o.get("text") or "")}
            entry.update({k: str(o[k]) for k in ("needs", "hint", "of") if o.get(k)})
            out.append(entry)
            seen.add(entry["id"])
            continue
        if len(choices) < (1 if o.get("note") else 2):
            continue
        values = [c[0] for c in choices]
        default = str(o.get("default", values[0]))
        entry = {"id": str(o["id"]), "label": str(o.get("label") or o["id"]), "choices": choices,
                 "default": default if default in values else values[0]}
        if isinstance(o.get("words"), dict):     # the value's form inside a caption word ("Dehnungs-")
            entry["words"] = {str(k): str(v) for k, v in o["words"].items()}
        if o.get("note"):
            entry["note"] = str(o["note"])
        if isinstance(o.get("scale"), dict):     # a unit: what a y range typed by hand is multiplied by for each value
            entry["scale"] = {str(k): float(v) for k, v in o["scale"].items()}
        if o.get("remember"):                    # a preference: the window starts new variants with the last choice
            entry["remember"] = True
        out.append(entry)
        seen.add(str(o["id"]))
    return out


def clean_presets(presets, part_ids) -> list[dict]:
    """Named sets of parts: [{id, label, on: [part ids], options: {...}}]; ids the figure does not have are dropped."""
    have = set(part_ids)
    out = []
    for p in presets or []:
        if not isinstance(p, dict) or not p.get("id"):
            continue
        out.append({"id": str(p["id"]), "label": str(p.get("label") or p["id"]),
                    "on": [str(x) for x in (p.get("on") or []) if str(x) in have],
                    "options": {str(k): str(v) for k, v in (p.get("options") or {}).items()}})
    return out


def active(parts, spec=None) -> set:
    """Ids of the parts that are on for a spec: the spec's choice, else the module's default. A part whose parent is
    off is off too."""
    chosen = (spec or {}).get("parts") or {}
    on = set()
    for p in parts or []:
        c = chosen.get(p["id"]) or {}
        if ("hidden" in c and not c["hidden"]) or ("hidden" not in c and not p.get("off")):
            on.add(p["id"])
    changed = True
    while changed:                                   # a chain of parents
        changed = False
        for p in parts or []:
            if p["id"] in on and p.get("parent") and p["parent"] not in on:
                on.discard(p["id"])
                changed = True
    return on


def chosen_options(options, spec=None) -> dict:
    """{option id: value}: the spec's value where it is one of the choices, else the default."""
    want = (spec or {}).get("options") or {}
    out = {}
    for o in options or []:
        if o.get("kind") == "points":
            values = [c[0] for c in o["choices"]]
            made_on = want.get(o["id"] + ":of")      # numbers chosen on another series say nothing about this one
            stale = made_on is not None and o.get("of") and str(made_on) != o["of"]
            v = point_list(o["default"] if stale else want.get(o["id"], o["default"]), values)
            left_out = len(v.split(",")) if v else 0
            out[o["id"]] = v if len(values) - left_out >= o.get("min", 1) else o["default"]
            continue
        v = str(want.get(o["id"], o["default"]))
        out[o["id"]] = v if v in [c[0] for c in o["choices"]] else o["default"]
    return out


def option_words(text: str, options, spec=None) -> str:
    """A caption with ``{opt:<id>}`` replaced by the label of the chosen value ("Kraft-{opt:x}-Verlauf")."""
    text = str(text)
    if "{opt:" not in text:
        return text
    now = chosen_options(options, spec)
    for o in options or []:
        if o.get("kind") == "points":
            names = now[o["id"]].replace(",", ", ")
            text = text.replace("{opt:" + o["id"] + "}", o.get("text", "").replace("{list}", names) if names else "")
            continue
        label = next((c[1] for c in o["choices"] if c[0] == now[o["id"]]), "")
        text = text.replace("{opt:" + o["id"] + "}", (o.get("words") or {}).get(now[o["id"]], label))
    return text


def points_apart(words: str, options, spec=None) -> tuple[str, str]:
    """A caption after option_words, with the sentences about left-out points taken out and returned separately. They
    state the user's choice, so the citations of the caption must not land on them."""
    if not any(o.get("kind") == "points" for o in options or []):
        return words, ""
    now, after = chosen_options(options, spec), ""
    for o in options or []:
        if o.get("kind") != "points" or not now[o["id"]]:
            continue
        sentence = o.get("text", "").replace("{list}", now[o["id"]].replace(",", ", "))
        if not sentence.lstrip().startswith("(") and sentence in words:     # words in brackets belong to their sentence
            words = words.replace(sentence, "", 1)
            after += sentence
    return words, after + "." if after and not after.endswith(".") else after


# ----------------------------------------------------------------------------- drawing into a panel
def _install() -> None:
    """Let pyplot hand out the current panel. Only the thread drawing a panel is affected: everywhere else the original
    functions run."""
    import matplotlib.pyplot as plt
    with _install_lock:
        if getattr(plt.subplots, "_lab_panel", False):
            return
        real_subplots, real_figure, real_close = plt.subplots, plt.figure, plt.close
        fig_keys = ("figsize", "dpi", "layout", "constrained_layout", "tight_layout", "facecolor", "edgecolor", "num",
                    "clear", "frameon")

        def subplots(*a, **k):
            t = getattr(_local, "target", None)
            if t is None:
                return real_subplots(*a, **k)
            for key in fig_keys:
                k.pop(key, None)
            return t, t.subplots(*a, **k)

        def figure(*a, **k):
            t = getattr(_local, "target", None)
            return real_figure(*a, **k) if t is None else t

        def close(fig=None):
            t = getattr(_local, "target", None)
            if t is not None and (fig is None or fig is t):
                return None
            return real_close(fig) if fig is not None else real_close()

        subplots._lab_panel = True
        plt.subplots, plt.figure, plt.close = subplots, figure, close


@contextmanager
def into(target):
    """While active, ``plt.subplots`` and ``plt.figure`` of this thread give ``target`` (a SubFigure). Calls that only
    make sense for a whole figure (tight_layout, set_size_inches) do nothing."""
    _install()
    import numpy as np
    noop = lambda *a, **k: None                      # noqa: E731
    for name in ("tight_layout", "subplots_adjust", "set_size_inches", "set_tight_layout", "set_constrained_layout",
                 "set_layout_engine"):
        setattr(target, name, noop)
    target.get_size_inches = lambda: np.array([target.bbox.width, target.bbox.height]) / target.dpi
    before = getattr(_local, "target", None)
    _local.target = target
    try:
        yield target
    finally:
        _local.target = before


def embed(target, fig, dpi: int = 300) -> None:
    """A figure that cannot be redrawn into a panel goes in as an image."""
    from matplotlib import image as mimage
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    buf.seek(0)
    ax = target.add_subplot(111)
    ax.imshow(mimage.imread(buf, format="png"))
    ax.set_axis_off()
    target._lab_raster = True


def _takes(fn) -> set:
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return set()
    if any(p.kind == p.VAR_KEYWORD for p in params.values()):
        return {"show", "options"}
    return {k for k in ("show", "options") if k in params}


def draw(make, show=None, options=None, target=None):
    """Call a figure function with what it accepts. With ``target`` it draws into that panel; a function that makes
    its own figure there anyway (``Figure()`` instead of pyplot) joins as an image. Returns the figure."""
    takes = _takes(make)
    kw = {}
    if "show" in takes:
        kw["show"] = set(show or ())
    if "options" in takes:
        kw["options"] = dict(options or {})
    if target is None:
        return make(**kw)
    with into(target):
        fig = make(**kw)
    if fig is not None and fig is not target:
        embed(target, fig)
        try:
            import matplotlib.pyplot as plt
            plt.close(fig)
        except Exception:                            # noqa: BLE001 - a figure outside pyplot has nothing to close
            pass
    return target


def prefix_parts(fig, attr: str = "_labpart") -> None:
    """Mark the artists of a second panel, so a part id used in both panels stays two parts."""
    for ax in fig.axes:
        for a in [*ax.get_children(), *ax.containers]:
            p = getattr(a, attr, None)
            if p and not str(p).startswith(PANEL_B):
                setattr(a, attr, PANEL_B + str(p))


def combine(first, second, layout: str = "side", ratio: float = 1.0, letters: bool = True):
    """One figure of two panels. ``first`` and ``second`` draw into the SubFigure they are given. Stays vector."""
    import matplotlib.pyplot as plt
    side = layout != "stack"
    fig = plt.figure(figsize=(10.8, 4.2) if side else (6.4, 7.6), layout="constrained")
    if side:
        a, b = fig.subfigures(1, 2, wspace=0.03, width_ratios=[1, ratio])
    else:
        a, b = fig.subfigures(2, 1, hspace=0.03, height_ratios=[1, ratio])
    first(a)
    second(b)
    if letters:
        for sub, tag in ((a, "(a)"), (b, "(b)")):
            if sub.axes:
                sub.axes[0].set_title(tag, loc="left", fontsize=10, fontweight="bold")
    plt.close(fig)                                   # leaves pyplot; the object can still be saved
    return fig
