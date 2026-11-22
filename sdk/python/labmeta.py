"""Module identity from its `module.json`: one source for the version.

`module.json` (next to each module) is what the report text names ("Ausgewertet mit Folio Lab, Modul X, Version V"). A
module takes its own version from the same file instead of a second `__version__` literal that can drift:

    # modules/<id>/<package>/__init__.py
    import labmeta
    __version__ = labmeta.version("tga")
"""
from __future__ import annotations

import labbundle

__all__ = ["info", "version", "name"]


def info(module_id: str) -> dict:
    """The parsed module.json of `module_id` ({} when the module folder is not next to the SDK)."""
    return labbundle.module_info(module_id)


def version(module_id: str, default: str = "0.0.0") -> str:
    """Version string of the module from module.json; `default` when there is none (module run outside Folio Lab)."""
    v = info(module_id).get("version")
    return str(v) if v else default


def name(module_id: str, lang: str = "de") -> str:
    """Display name of the module (English name for `lang="en"` when it has one); the id when unknown."""
    d = info(module_id)
    return str((d.get("name_en") if lang == "en" else None) or d.get("name") or module_id)
