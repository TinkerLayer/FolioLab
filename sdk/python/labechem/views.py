"""Views of the electrochemistry result: sources per view, and which views each mode shows. Lifted from Werkstoffe
(werk/views.py) in 0.9.14."""
from __future__ import annotations

# Sources per view (figure in the report, source list of the tool)
V = {"cv": (["bard"],), "rs": (["bard"],), "nyquist": (["orazem2008", "hsu2001"],),
     "bode": (["orazem2008", "bard"],), "zyklen": ([],), "dqdv": ([],), "cottrell": (["bard"],),
     "polar": (["kim1995", "larminie2003", "cox1989"],), "leistung": (["larminie2003"],),
     "levich": (["bard"],), "kl": (["bard"],), "ocp": (["astmg59", "iso17475"],)}
# Views per mode (only these appear in the result)
EC_VIEWS = {"cv": ("cv", "rs", "levich", "kl"), "eis": ("nyquist", "bode"), "zyklen": ("zyklen", "dqdv"), "ca": ("cottrell",),
            "polar": ("polar", "leistung"), "ocp": ("ocp",)}


def shown(vid: str, out: dict) -> bool:
    """Does the result of this mode have the view? (An electrolyser has no power curve; the rotating-disk views need
    their rows, 0.9.16.)"""
    if vid not in EC_VIEWS.get(out.get("mode"), ()):
        return False
    if vid in ("levich", "kl"):
        return bool((out.get("rde") or {}).get(vid))
    return not (vid == "leistung" and not out.get("power"))


def annotate(out, lang: str = "de", entry=None):
    """``views_info`` for a result: view → {keys, entry}; ``entry(view)`` may give a compendium link (else None).
    A source a view names that is not yet in ``out["refs"]`` is added, so the page can write out every source."""
    import labsection as LS
    if not isinstance(out, dict) or out.get("error"):
        return out
    have = [r.get("key") for r in out.get("refs") or [] if isinstance(r, dict)]
    info = {}
    for vid, sp in V.items():
        if shown(vid, out):
            info[vid] = {"keys": [k for k in dict.fromkeys(sp[0]) if k and LS.ref_known(k)], "entry": entry(vid) if entry else None}
    missing = [k for k in dict.fromkeys(k for e in info.values() for k in e["keys"]) if k not in have]
    if missing:
        out["refs"] = list(out.get("refs") or []) + LS.ref_listing(missing, lang)
    out["views_info"] = info
    return out
