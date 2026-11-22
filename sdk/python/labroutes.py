"""Route logic that every module had pasted: own equations and the import of own items.

A module's `/api/equations/<action>` becomes one call:

    def post(self, path, query):
        if path.startswith("/api/equations/"):
            return labroutes.equations(STATE.eqs, path.rsplit("/", 1)[1], self.json(),
                                       reserved=("A", "y", "area"), error=MyModuleError)

`STATE.eqs` is a `lablib.View` of type "equation". Saving and importing use the same checks (name, formula, source), so
an import cannot bring in an equation that saving would refuse.
"""
from __future__ import annotations

import json

import labcite

__all__ = ["equation_check", "equations", "own_import"]


def equation_check(item: dict, *, reserved=()) -> dict:
    """One equation definition checked and normalised (`labcalc.formulas.clean_defs`), its name against the reserved
    names, its source with `labcite.errors`. Raises ValueError with the reason. The id of `item` is kept."""
    from labcalc import formulas as F
    d = F.clean_defs([item if isinstance(item, dict) else {}])
    if not d:
        raise ValueError("Gleichung leer")
    x = d[0]
    err = F.check_name(x["sym"], reserved=tuple(reserved))
    if err:
        raise ValueError(err)
    if x.get("source"):
        e = labcite.errors(x["source"])
        if e:
            raise ValueError("Quelle: " + "; ".join(e))
        x["source"] = labcite.clean(x["source"])
    if isinstance(item, dict) and item.get("id"):
        x["id"] = item.get("id")
    return x


def _conflict(req: dict) -> dict:
    """`on_conflict` ("skip", "update", "both") and per-row `choices` of an import request, for `View.import_`. Without
    them an entry that is already there (same id or same identifying fields) is not added a second time when its
    content is identical, and added as a new entry when it differs."""
    out = {}
    if req.get("on_conflict") in ("skip", "update", "both"):
        out["on_conflict"] = req["on_conflict"]
    if isinstance(req.get("choices"), dict):
        out["choices"] = req["choices"]
    return out


def equations(view, action: str, req: dict, *, reserved=(), error=ValueError) -> dict:
    """The own-equations routes on a `lablib.View`:

    list    -> {"items"}
    save    {item} -> {"item", "items"}
    delete  {id} -> {"items"}
    export  -> {"text", "filename", "mime"}  (JSON text for a download)
    import  {data, replace} -> {"added", "skipped", "items"}; every item passes `equation_check`, refused ones are listed
            in "skipped" as `name: reason`
    Unknown action raises LookupError (404). Check failures raise `error` (default ValueError, 400); pass the module's own
    exception class when its server maps that one to 400."""
    if action == "list":
        return {"items": view.items()}
    req = req if isinstance(req, dict) else {}
    if action == "save":
        try:
            x = equation_check(req.get("item") or {}, reserved=reserved)
        except ValueError as e:
            raise error(str(e)) from None
        x["id"] = (req.get("item") or {}).get("id")
        return {"item": view.merge(x), "items": view.items()}
    if action == "delete":
        view.delete(str(req.get("id") or ""))
        return {"items": view.items()}
    if action == "export":
        return {"text": json.dumps(view.export(), ensure_ascii=False, indent=1), "filename": "eigene_gleichungen.json",
                "mime": "application/json"}
    if action == "import":
        n = view.import_(req.get("data") or {}, bool(req.get("replace")),
                         validate=lambda x: equation_check(x, reserved=reserved), **_conflict(req))
        skipped = [f"{s['name'] or '?'}: {s['reason']}" for s in view.last_import.get("skipped", [])]
        return {"added": n, "skipped": skipped, "unchanged": view.last_import.get("unchanged", 0), "items": view.items()}
    raise LookupError("unbekannte Aktion")


def own_import(view, req: dict, *, validate, rebuild=None) -> dict:
    """Import of own items (materials, devices, substances ...) with a per-item check.

    `validate(item) -> item` raises ValueError (reason) or returns the cleaned item; it may return None to skip silently.
    Result `{"added", "skipped": ["name: reason", ...], "items"}`; a module adds its own keys afterwards (for example
    `no_source`). `rebuild()` is called once after a successful import (module caches). Replace mode replaces the whole
    type, as `View.import_` does."""
    req = req if isinstance(req, dict) else {}
    data = req.get("data") or {}
    rows = data.get("items") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("Import: Liste von Einträgen erwartet")
    n = view.import_(rows, bool(req.get("replace")), validate=validate, **_conflict(req))
    skipped = [f"{s['name'] or '?'}: {s['reason']}" for s in view.last_import.get("skipped", [])]
    if rebuild is not None:
        rebuild()
    return {"added": n, "skipped": skipped, "unchanged": view.last_import.get("unchanged", 0),
            "updated": view.last_import.get("updated", 0), "items": view.items()}
