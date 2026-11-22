"""German/English texts produced on the Python side (warnings, notes, row names).

``pick(lang, de, en)`` chooses by report or page language. Texts that are created before the language is known (notes
from reading a file) are stored as one string ``de ‖ en`` (``pair``) and chosen later with ``one``.
"""
from __future__ import annotations

SEP = " ‖ "


def pick(lang: str, de: str, en: str) -> str:
    return en if lang == "en" else de


def pair(de: str, en: str) -> str:
    return f"{de}{SEP}{en}"


def one(s, lang: str) -> str:
    """The text of a pair for ``lang``; a plain string is returned unchanged."""
    if not isinstance(s, str) or SEP not in s:
        return s
    de, en = s.split(SEP, 1)
    return en if lang == "en" else de
