"""Übernahme aus dem Werkstoffe-Werkzeug "Elektrochemie" (bis 0.9.14 lag die Elektrochemie dort).

``candidates(menvs)`` listet die Werkstoffe-Umgebungen des aktiven Projekts, die eine elektrochemische Messung halten:
Eingaben des Werkzeugs mit einer Datei oder Dateien .mpt/.DTA. ``take(menvs, eid, name)`` legt eine neue Umgebung dieses
Moduls an und kopiert dorthin die Rohdateien (mit derselben ID, damit die Eingaben auf sie zeigen) und die Eingaben.

In den Werkstoffe-Ordnern wird nur gelesen: kein Manifest angelegt, keine beschädigte Datei verschoben, nichts gelöscht.
"""
from __future__ import annotations

import re
from pathlib import Path

from labproject import EnvError, read_json

ECHEM_EXT = (".mpt", ".dta")
_RID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")


def _werk_base(menvs) -> Path:
    menvs.ensure()
    return menvs.suite.project_dir(menvs.project) / "env" / "werkstoffe"


def _read(p: Path) -> dict:
    d = read_json(p, None, quarantine=False)
    return d if isinstance(d, dict) else {}


def _env_dirs(base: Path):
    if not base.is_dir():
        return
    for d in sorted(base.iterdir()):
        if d.is_dir() and not d.name.startswith("_") and (d / "manifest.json").is_file():
            yield d


def _found(d: Path) -> dict | None:
    """Was eine Werkstoffe-Umgebung an Elektrochemie hält: Eingaben und die Einträge (iid → Zustand des Eintrags)."""
    st = _read(d / "state.json")
    items = st.get("items") if isinstance(st.get("items"), dict) else {}
    client = st.get("client") if isinstance(st.get("client"), dict) else {}
    extra = client.get("extra") if isinstance(client.get("extra"), dict) else {}
    inp = ((extra.get("inp") or {}).get("elektrochemie") if isinstance(extra.get("inp"), dict) else None) or {}
    if not isinstance(inp, dict):
        inp = {}
    take = {}
    for iid, v in items.items():
        if not isinstance(v, dict) or not v.get("raw"):
            continue
        if iid == inp.get("item") or str(v.get("file") or "").lower().endswith(ECHEM_EXT):
            take[iid] = v
    if not take:
        return None
    view = (extra.get("view") or {}).get("elektrochemie") if isinstance(extra.get("view"), dict) else None
    names = {iid: ((client.get("items") or {}).get(iid) or {}) for iid in take} if isinstance(client.get("items"), dict) else {}
    return {"inp": inp if inp.get("item") in take else {}, "items": take, "view": view, "names": names}


def candidates(menvs) -> list[dict]:
    """Werkstoffe-Umgebungen mit Elektrochemie: [{id, name, files, item, mode, last_tool}]."""
    out = []
    for d in _env_dirs(_werk_base(menvs)):
        f = _found(d)
        if not f:
            continue
        m = _read(d / "manifest.json")
        st = _read(d / "state.json")
        extra = ((st.get("client") or {}).get("extra") or {}) if isinstance(st.get("client"), dict) else {}
        item = f["inp"].get("item")
        out.append({"id": d.name, "name": m.get("name") or d.name, "modified": m.get("modified"),
                    "files": [str(v.get("file") or "") for v in f["items"].values()],
                    "item": str(f["items"][item].get("file") or "") if item else "",
                    "mode": f["inp"].get("mode") or "", "last_tool": extra.get("tool") == "elektrochemie"})
    return out


def take(menvs, eid: str, name: str = "") -> dict:
    """Neue Umgebung dieses Moduls aus der Werkstoffe-Umgebung ``eid``; sie wird die aktive. Gibt {env, files} zurück."""
    if not isinstance(eid, str) or not _RID.match(eid):
        raise EnvError("Umgebung nicht gefunden")
    d = _werk_base(menvs) / eid
    if not (d / "manifest.json").is_file():
        raise EnvError("Umgebung nicht gefunden")
    f = _found(d)
    if not f:
        raise EnvError("Diese Werkstoffe-Umgebung hält keine elektrochemische Messung")
    raws = {}
    for iid, v in f["items"].items():
        rid = str(v["raw"])
        if not _RID.match(rid) or not (d / "raw" / rid).is_file():
            raise EnvError(f"{v.get('file') or iid}: Rohdatei fehlt")
        raws[iid] = (d / "raw" / rid).read_bytes()
    title = (name or "").strip() or (_read(d / "manifest.json").get("name") or eid)
    new = menvs.create(title)
    for iid, v in f["items"].items():
        menvs.remember(iid, raws[iid], str(v.get("file") or iid), int(v.get("idx") or 0), v.get("name"), kind="table")
    names = {iid: {k: x for k, x in (f["names"].get(iid) or {}).items() if k in ("name", "kind")} for iid in f["items"]}
    extra = {"tool": "elektrochemie", "inp": {"elektrochemie": f["inp"]} if f["inp"] else {},
             "view": {"elektrochemie": f["view"]} if f["view"] else {}, "from": {"module": "werkstoffe", "env": eid}}
    menvs.set_client({"items": names, "extra": extra, "sel": 0})
    return {"env": new, "files": [str(v.get("file") or "") for v in f["items"].values()]}
