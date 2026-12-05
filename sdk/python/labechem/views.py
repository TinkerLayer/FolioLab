"""Views of the electrochemistry result: sources per view, and which views each mode shows. Lifted from Werkstoffe
(werk/views.py) in 0.9.14."""
from __future__ import annotations

# Sources per view (figure in the report, source list of the tool)
V = {"cv": (["bard"],), "rs": (["bard"],), "nyquist": (["orazem2008", "hsu2001"],),
     "bode": (["orazem2008", "bard"],), "zyklen": ([],), "dqdv": ([],), "cottrell": (["bard"],),
     "polar": (["kim1995", "larminie2003", "cox1989"],), "leistung": (["larminie2003"],)}
# Views per mode (only these appear in the result)
EC_VIEWS = {"cv": ("cv", "rs"), "eis": ("nyquist", "bode"), "zyklen": ("zyklen", "dqdv"), "ca": ("cottrell",), "polar": ("polar", "leistung")}
