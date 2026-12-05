"""Die persönliche Bibliothek der Suite: eigene Stoffe, Werkstoffe, Gleichungen, Konstanten, Einheiten, Geräte und mehr.

Alle Einträge liegen in einer lesbaren Datei ``<suite>/bibliothek.json``, damit ein Eintrag in jedem Modul und jedem
Projekt gilt. Mehrere Modulprozesse schreiben in dieselbe Datei; deshalb läuft jede Änderung unter einer Sperrdatei und
wird atomar ersetzt.

    lib = Library.at(suite_root(out_root))
    lib.items("material")
    view = lib.view("material", module="zugversuch", legacy=out_root / "eigene_werkstoffe.json")
    view.items(); view.put({...}); view.delete(id)     # dieselben Aufrufe wie labuser.JsonStore

Frühere persönliche Dateien eines Moduls (``legacy``) werden beim ersten Zugriff einmal übernommen und nie verändert.
Ein Eintrag ist ein flaches dict. Zwei Felder gehören der Bibliothek:

- ``ltype``: der Typ (siehe ``TYPES``)
- ``modules``: wo der Eintrag gilt, ``["*"]`` für überall. Gleichungen beginnen in dem Modul, dessen Grössen sie nutzen.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata
import uuid
from contextlib import contextmanager
from pathlib import Path

import labfs

FILE = "bibliothek.json"
KIND = "folio-bibliothek/1"
MAX_ITEMS = 20000
LOCK_WAIT_S = 10.0
LOCK_STALE_S = 20.0

# Safety net: before a change that can lose data (delete, replace, overwrite, import with update) the current file is copied
# to <suite>/bibliothek.backups/bibliothek-YYYYmmdd-HHMMSS.json. A burst of changes shares one copy: no new copy while the
# newest one is younger than BACKUP_MIN_GAP_S. Kept: the newest BACKUP_KEEP_RECENT copies plus the newest of each of the last
# BACKUP_KEEP_DAYS days.
BACKUP_DIR = "bibliothek.backups"
BACKUP_MIN_GAP_S = 60.0
BACKUP_KEEP_RECENT = 10
BACKUP_KEEP_DAYS = 14
_BACKUP_NAME = re.compile(r"^bibliothek-(\d{8})-(\d{6})(-\d+)?\.json$")

TYPES = {
    "substance": {"de": "Stoffe", "en": "Substances"},
    "material": {"de": "Werkstoffe", "en": "Materials"},
    "equation": {"de": "Gleichungen", "en": "Equations"},
    "constant": {"de": "Konstanten", "en": "Constants"},
    "unit": {"de": "Einheiten", "en": "Units"},
    "device": {"de": "Geräte", "en": "Devices"},
    "phase": {"de": "Kristallphasen", "en": "Crystal phases"},
    "irband": {"de": "IR-Banden", "en": "IR bands"},
    "specimen": {"de": "Probenformen", "en": "Specimen shapes"},
    "corrclass": {"de": "Korrosionsklassen", "en": "Corrosion classes"},
}
SCOPED = {"equation"}                 # gelten zuerst nur im Modul, dessen Grössen sie verwenden
_OWN_FIELDS = ("ltype", "modules", "anywhere")


class LibraryError(ValueError):
    pass


class Library:
    _open: dict[str, "Library"] = {}
    _open_lock = threading.Lock()

    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / FILE
        self._mutex = threading.RLock()
        self._depth = 0
        self._cache = None
        self._stamp = None
        self.last_import = {"imported": 0, "skipped": []}
        self.backup_error = None

    @classmethod
    def at(cls, root) -> "Library":
        key = os.path.normcase(os.path.abspath(str(root)))
        with cls._open_lock:
            if key not in cls._open:
                cls._open[key] = cls(root)
            return cls._open[key]

    # ------------------------------------------------------------------ Datei
    @contextmanager
    def _locked(self):
        with self._mutex:
            if self._depth:
                self._depth += 1
                try:
                    yield
                finally:
                    self._depth -= 1
                return
            self.root.mkdir(parents=True, exist_ok=True)
            try:
                with labfs.file_lock(self.path, wait_s=LOCK_WAIT_S, stale_s=LOCK_STALE_S):     # <file>.lock, O_EXCL
                    self._depth = 1
                    try:
                        yield
                    finally:
                        self._depth = 0
            except labfs.LockTimeout:
                raise LibraryError("Bibliothek ist gerade gesperrt, bitte noch einmal versuchen") from None

    def _read(self) -> dict:
        for attempt in range(25):
            try:
                st = self.path.stat()
            except FileNotFoundError:
                self._cache, self._stamp = None, None
                return {"format": KIND, "items": [], "absorbed": {}}
            stamp = (st.st_mtime_ns, st.st_size)
            if self._cache is not None and self._stamp == stamp:
                return self._cache
            try:
                d = json.loads(self.path.read_text(encoding="utf-8"))
            except PermissionError:                    # Windows: die Datei wird gerade ersetzt
                time.sleep(0.02)
                continue
            except (OSError, ValueError) as e:
                if attempt < 3 and not isinstance(e, json.JSONDecodeError):
                    time.sleep(0.02)
                    continue
                raise LibraryError(f"{FILE} ist nicht lesbar: {e}{self._backup_hint()}") from e
            if not isinstance(d, dict) or not isinstance(d.get("items"), list):
                raise LibraryError(f"{FILE} hat nicht das erwartete Format{self._backup_hint()}")
            d.setdefault("absorbed", {})
            self._cache, self._stamp = d, stamp
            return d
        raise LibraryError(f"{FILE} ist gerade nicht lesbar")

    def _write(self, d: dict, snapshot: bool = False):
        """Write the file atomically. snapshot=True: copy the current file to the backup folder first (see BACKUP_DIR)."""
        if snapshot:
            self._snapshot()
        d["format"] = KIND
        labfs.atomic_write_json(self.path, d, allow_nan=True)
        st = self.path.stat()
        self._cache, self._stamp = d, (st.st_mtime_ns, st.st_size)

    # ------------------------------------------------------------------ Sicherungen
    def backups(self) -> list[dict]:
        """Existing backup copies, newest first: `{"name", "time" (YYYY-MM-DD HH:MM:SS), "size", "mtime"}`."""
        folder = self.root / BACKUP_DIR
        out = []
        try:
            names = os.listdir(folder)
        except OSError:
            return out
        for n in names:
            m = _BACKUP_NAME.match(n)
            if not m:
                continue
            try:
                st = (folder / n).stat()
            except OSError:
                continue
            d, t = m.group(1), m.group(2)
            out.append({"name": n, "time": f"{d[:4]}-{d[4:6]}-{d[6:]} {t[:2]}:{t[2:4]}:{t[4:]}", "size": st.st_size,
                        "mtime": st.st_mtime, "_key": (d, t, int((m.group(3) or "-0")[1:]))})
        out.sort(key=lambda b: b["_key"], reverse=True)
        for b in out:
            b.pop("_key")
        return out

    def _backup_hint(self) -> str:
        b = self.backups()
        return f" Letzte Sicherung: {b[0]['time']} (in der Bibliothek unter „Sicherungen“ wiederherstellen)" if b else ""

    def _snapshot(self, force: bool = False) -> str | None:
        """Copy the current file into the backup folder (never raises: a failed copy must not block the change; it is kept in
        `self.backup_error`). Returns the new copy's name, or None when none was needed or possible."""
        self.backup_error = None
        try:
            raw = self.path.read_bytes()
        except OSError:
            return None
        if not raw.strip():
            return None
        try:
            have = self.backups()
            if have and not force:
                newest = self.root / BACKUP_DIR / have[0]["name"]
                if time.time() - have[0]["mtime"] < BACKUP_MIN_GAP_S or newest.read_bytes() == raw:
                    return None
            stamp = time.strftime("%Y%m%d-%H%M%S")
            name = f"bibliothek-{stamp}.json"
            n = 0
            while (self.root / BACKUP_DIR / name).exists():
                n += 1
                name = f"bibliothek-{stamp}-{n}.json"
            labfs.atomic_write_bytes(self.root / BACKUP_DIR / name, raw)
            self._prune_backups()
            return name
        except OSError as e:
            self.backup_error = str(e)
            return None

    def _prune_backups(self):
        have = self.backups()
        keep = {b["name"] for b in have[:BACKUP_KEEP_RECENT]}
        days = {}
        for b in have:                                       # newest first: the first one of a day is that day's newest
            days.setdefault(b["time"][:10], b["name"])
        keep |= set(list(days.values())[:BACKUP_KEEP_DAYS])
        for b in have:
            if b["name"] not in keep:
                try:
                    (self.root / BACKUP_DIR / b["name"]).unlink()
                except OSError:
                    pass

    def restore(self, name: str) -> int:
        """Replace the library file with a backup copy. The file that is replaced is not lost: a readable one is copied
        to the backup folder first, an unreadable one is moved aside as `bibliothek.json.corrupt-<time>`. Returns the
        number of items restored."""
        if not _BACKUP_NAME.match(str(name or "")):
            raise LibraryError("Unbekannte Sicherung")
        src = self.root / BACKUP_DIR / name
        try:
            raw = src.read_bytes()
            d = json.loads(raw.decode("utf-8-sig"))
        except (OSError, ValueError) as e:
            raise LibraryError(f"Die Sicherung ist nicht lesbar: {e}") from e
        if not isinstance(d, dict) or not isinstance(d.get("items"), list):
            raise LibraryError("Die Sicherung hat nicht das erwartete Format")
        with self._locked():
            if self.path.exists():
                try:
                    self._cache = self._stamp = None
                    self._read()
                    self._snapshot(force=True)
                except LibraryError:
                    labfs.quarantine(self.path)
            labfs.atomic_write_bytes(self.path, raw)
            self._cache = self._stamp = None
        return len(d["items"])

    # ------------------------------------------------------------------ Einträge
    @staticmethod
    def _check_type(ltype: str):
        if ltype not in TYPES:
            raise LibraryError(f"unbekannter Typ: {ltype}")

    @staticmethod
    def _applies(x: dict, module: str | None) -> bool:
        mods = x.get("modules") or ["*"]
        return not module or "*" in mods or module in mods

    def items(self, ltype: str | None = None, module: str | None = None) -> list[dict]:
        if ltype:
            self._check_type(ltype)
        return [json.loads(json.dumps(x)) for x in self._read()["items"]
                if isinstance(x, dict) and (not ltype or x.get("ltype") == ltype) and self._applies(x, module)]

    def get(self, iid: str) -> dict | None:
        return next((json.loads(json.dumps(x)) for x in self._read()["items"] if x.get("id") == iid), None)

    def counts(self) -> dict:
        out = {k: 0 for k in TYPES}
        for x in self._read()["items"]:
            if x.get("ltype") in out:
                out[x["ltype"]] += 1
        return out

    def put(self, ltype: str, item: dict, module: str = "") -> dict:
        self._check_type(ltype)
        if not isinstance(item, dict):
            raise LibraryError("Eintrag fehlt")
        with self._locked():
            d = json.loads(json.dumps(self._read()))
            new = json.loads(json.dumps(item))
            new["id"] = str(new.get("id") or uuid.uuid4().hex[:10])
            new["ltype"] = ltype
            new["changed"] = time.strftime("%Y-%m-%d %H:%M")
            for i, x in enumerate(d["items"]):
                if x.get("id") != new["id"]:
                    continue
                if x.get("ltype") != ltype:
                    raise LibraryError("Die Kennung gehört zu einem Eintrag eines anderen Typs")
                new["modules"] = new.get("modules") or x.get("modules") or ["*"]
                d["items"][i] = new
                overwrite = True
                break
            else:
                overwrite = False
                if len(d["items"]) >= MAX_ITEMS:
                    raise LibraryError("zu viele Einträge")
                new["modules"] = new.get("modules") or ([module] if module and ltype in SCOPED else ["*"])
                d["items"].append(new)
            self._write(d, snapshot=overwrite)
            return json.loads(json.dumps(new))

    def delete(self, iid: str, ltype: str | None = None) -> bool:
        with self._locked():
            d = json.loads(json.dumps(self._read()))
            keep = [x for x in d["items"] if not (x.get("id") == iid and (not ltype or x.get("ltype") == ltype))]
            if len(keep) == len(d["items"]):
                return False
            d["items"] = keep
            self._write(d, snapshot=True)
            return True

    def replace(self, ltype: str, items: list[dict], module: str | None = None):
        """Alle Einträge eines Typs (im Sichtbereich des Moduls) ersetzen."""
        self._check_type(ltype)
        with self._locked():
            d = json.loads(json.dumps(self._read()))
            rest = [x for x in d["items"] if not (x.get("ltype") == ltype and self._applies(x, module))]
            now = time.strftime("%Y-%m-%d %H:%M")
            new = []
            for x in items:
                x = json.loads(json.dumps(x))
                x["id"] = str(x.get("id") or uuid.uuid4().hex[:10])
                x["ltype"] = ltype
                x.setdefault("changed", now)
                x["modules"] = x.get("modules") or ([module] if module and ltype in SCOPED else ["*"])
                new.append(x)
            d["items"] = (rest + new)[:MAX_ITEMS]
            self._write(d, snapshot=True)

    def export(self, ltype: str | None = None) -> dict:
        return {"format": KIND, "exported": time.strftime("%Y-%m-%d %H:%M"), "items": self.items(ltype)}

    def _import_rows(self, data, ltype, validate):
        rows = data.get("items") if isinstance(data, dict) else data
        if not isinstance(rows, list):
            raise LibraryError("Import: Liste von Einträgen erwartet")
        rows = [x for x in rows if isinstance(x, dict) and (x.get("ltype") or ltype) in TYPES
                and (not ltype or (x.get("ltype") or ltype) == ltype)]
        return _validated(rows, validate)

    @staticmethod
    def _index(items):
        by_id, by_key = {}, {}
        for x in items:
            if isinstance(x, dict):
                _add_index(by_id, by_key, x, x.get("ltype"))
        return by_id, by_key

    def plan_import(self, data, ltype: str | None = None, validate=None) -> dict:
        """What importing `data` would do, without changing anything.

        Each row that passes `validate` is matched against the library: by id and type first, then by the identifying
        fields of its type (`match_keys`). Result: `{"rows": [{"index", "ltype", "name", "status", "match"}], "skipped": [...],
        "counts": {"new", "same", "conflict"}}` where status is "new" (not there), "same" (there, identical content) or
        "conflict" (there, content differs; `match` = `{"id", "name", "by"}` of the library entry)."""
        rows, skipped = self._import_rows(data, ltype, validate)
        by_id, by_key = self._index(self._read()["items"])
        out, counts = [], {"new": 0, "same": 0, "conflict": 0}
        for i, x in enumerate(rows):
            t = x.get("ltype") or ltype
            hit, how = _find_match(by_id, by_key, x, t)
            status = "new" if hit is None else "same" if _same_content(hit, x) else "conflict"
            counts[status] += 1
            out.append({"index": i, "ltype": t, "name": _label(x), "status": status,
                        "match": None if hit is None else {"id": hit.get("id"), "name": _label(hit), "by": how}})
            if hit is None:                                  # a second copy in the same file matches the first
                _add_index(by_id, by_key, x, t)
        return {"rows": out, "skipped": skipped, "counts": counts}

    def import_(self, data, ltype: str | None = None, replace: bool = False, validate=None,
                on_conflict: str | None = None, choices: dict | None = None) -> int:
        """Eine exportierte Bibliothek einlesen.

        validate: optional `fn(item) -> item`; it may return a cleaned copy, or raise ValueError (text = reason) or
        return None to refuse the item. Refused items are not imported and listed in `self.last_import["skipped"]`
        as `{"index", "name", "reason"}`; `last_import["imported"]` is the count that was taken.

        on_conflict None (default, the old behaviour): every row is added, an id that already exists gets a new one, so a
        second import doubles everything. "skip" | "update" | "both": rows are matched as in `plan_import`; an identical
        entry is never imported again; for an entry that differs "skip" keeps the library's, "update" overwrites it in
        place (same id; a backup copy is made first), "both" adds the row as a new entry (not for an equation whose symbol
        already exists in an overlapping scope: two of those are ambiguous, the row is skipped). `choices` maps a row index
        (as in `plan_import`) to its own choice. `last_import` then also holds "updated", "unchanged", "kept_both"."""
        rows, skipped = self._import_rows(data, ltype, validate)
        self.last_import = {"imported": len(rows), "skipped": skipped}
        with self._locked():
            if replace:
                for t in {x.get("ltype") or ltype for x in rows}:
                    self.replace(t, [x for x in rows if (x.get("ltype") or ltype) == t])
                return len(rows)
            by_id, by_key = self._index(self._read()["items"])
            if on_conflict is None:
                for x in rows:
                    x = dict(x)
                    t = x.pop("ltype", None) or ltype
                    if x.get("id") in by_id:
                        x["id"] = None
                    self.put(t, x)
                return len(rows)
            if on_conflict not in ("skip", "update", "both"):
                raise LibraryError("Import: on_conflict muss skip, update oder both sein")
            choices = choices or {}
            added = updated = same = both = 0
            for i, x in enumerate(rows):
                x = dict(x)
                t = x.pop("ltype", None) or ltype
                hit, _how = _find_match(by_id, by_key, x, t)
                if hit is not None and _same_content(hit, x):
                    same += 1
                    continue
                if hit is None:
                    if x.get("id") in by_id:                  # the id belongs to an entry of another type
                        x["id"] = None
                    saved = self.put(t, x)
                    _add_index(by_id, by_key, saved, t)
                    added += 1
                    continue
                choice = choices.get(str(i)) or choices.get(i) or on_conflict
                if choice == "update":
                    x["id"] = hit["id"]
                    x["modules"] = x.get("modules") or hit.get("modules")
                    self.put(t, x)
                    updated += 1
                elif choice == "both" and not (t == "equation" and _equation_clash(hit, x)):
                    x["id"] = None
                    saved = self.put(t, x)
                    _add_index(by_id, by_key, saved, t)
                    both += 1
                else:
                    skipped.append({"index": i, "name": _label(x), "reason": "ist schon vorhanden"
                                    if choice != "both" else "gleiches Symbol im selben Geltungsbereich"})
            self.last_import = {"imported": added + both, "updated": updated, "unchanged": same, "kept_both": both,
                                "skipped": skipped}
            return added + both + updated

    # ------------------------------------------------------------------ frühere Dateien der Module
    def absorb(self, path, ltype: str, module: str = "") -> int:
        """Frühere persönliche Datei einmal übernehmen. Die Datei selbst bleibt unverändert."""
        self._check_type(ltype)
        path = Path(path)
        key = f"{ltype}:{module}:{path.name}"
        if key in self._read().get("absorbed", {}) or not path.exists():
            return 0
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise LibraryError(f"{path.name} ist nicht lesbar: {e}") from e
        rows = raw.get("items") if isinstance(raw, dict) else raw
        rows = [x for x in (rows or []) if isinstance(x, dict)]
        with self._locked():
            d = json.loads(json.dumps(self._read()))
            if key in d["absorbed"]:
                return 0
            ids = {x.get("id"): x.get("ltype") for x in d["items"]}
            n = 0
            for x in rows:
                x = json.loads(json.dumps(x))
                iid = str(x.get("id") or uuid.uuid4().hex[:10])
                if iid in ids:
                    if ids[iid] == ltype:          # schon übernommen, etwa aus einer Kopie der Datei
                        continue
                    iid = uuid.uuid4().hex[:10]
                x["id"] = iid
                x["ltype"] = ltype
                x["modules"] = [module] if module and ltype in SCOPED else ["*"]
                x["origin"] = {"module": module, "file": path.name}
                d["items"].append(x)
                ids[iid] = ltype
                n += 1
            d["absorbed"][key] = time.strftime("%Y-%m-%d %H:%M")
            self._write(d)
            return n

    def view(self, ltype: str, module: str = "", legacy=None, kind: str | None = None, max_items: int = 2000) -> "View":
        return View(self, ltype, module, legacy, kind, max_items)


class View:
    """Ein Typ der Bibliothek mit den Aufrufen von ``labuser.JsonStore``; die Module bleiben dadurch unverändert."""

    def __init__(self, lib: Library, ltype: str, module: str = "", legacy=None, kind: str | None = None,
                 max_items: int = 2000):
        Library._check_type(ltype)
        self.lib = lib
        self.ltype = ltype
        self.module = module
        self.legacy = Path(legacy) if legacy else None
        self.kind = kind or KIND
        self.max_items = max_items
        self._absorbed = False
        self.last_import = {"imported": 0, "skipped": [], "truncated": 0}

    def _ready(self):
        if self.legacy is not None and not self._absorbed:
            self.lib.absorb(self.legacy, self.ltype, self.module)
            self._absorbed = True

    @staticmethod
    def _plain(x: dict) -> dict:
        return {k: v for k, v in x.items() if k not in _OWN_FIELDS}

    def _scope(self):
        return self.module if self.ltype in SCOPED else None

    def _row(self, x: dict) -> dict:
        """``anywhere``: gilt in allen Modulen, ist dort aber nicht von selbst aktiv (dem Modul fehlen evtl. die Grössen)."""
        out = self._plain(x)
        if self.ltype in SCOPED and "*" in (x.get("modules") or ["*"]):
            out["anywhere"] = True
        return out

    def items(self) -> list[dict]:
        self._ready()
        return [self._row(x) for x in self.lib.items(self.ltype, self._scope())]

    def get(self, iid: str) -> dict | None:
        return next((x for x in self.items() if x.get("id") == iid), None)

    def put(self, item: dict) -> dict:
        self._ready()
        item = dict(item)
        item.pop("anywhere", None)
        old = self.lib.get(str(item.get("id"))) if item.get("id") else None
        if old is None and len(self.lib.items(self.ltype, self._scope())) >= self.max_items:
            raise ValueError("zu viele Einträge")
        if old is not None:
            item.setdefault("modules", old.get("modules"))
        return self._plain(self.lib.put(self.ltype, item, self.module))

    def merge(self, item: dict) -> dict:
        """Änderung aus einem Modulformular: Felder, die nur die Bibliothek kennt (Beschreibung, Links …), bleiben."""
        old = self.get(str(item["id"])) if item.get("id") else None
        new = {**(old or {}), **item}
        if self.ltype == "equation":
            new["name"] = new.get("label") or new.get("name") or new.get("sym")
        return self.put(new)

    def replace_all(self, items: list[dict]):
        self._ready()
        rows = [{k: v for k, v in x.items() if k != "anywhere"} for x in items[: self.max_items]]
        self.lib.replace(self.ltype, rows, self._scope())

    def delete(self, iid: str) -> bool:
        self._ready()
        hit = self.get(iid)
        return bool(hit) and self.lib.delete(iid, self.ltype)

    def export(self) -> dict:
        return {"format": self.kind, "exported": time.strftime("%Y-%m-%d %H:%M"), "items": self.items()}

    def import_(self, data, replace: bool = False, validate=None, on_conflict: str | None = None,
                choices: dict | None = None) -> int:
        """Import a list of items (or an export dict). `validate(item) -> item` is optional (see `Library.import_`):
        a module passes its own checks (name, formula, source) so that an import cannot bring in what saving refuses.
        Result and refusals: `self.last_import = {"imported": n, "skipped": [...], "truncated": n_over_the_limit}`.

        Entries are recognised as in `Library.plan_import` (id, then the identifying fields of the type), so importing the
        same file twice adds nothing the second time. An entry that is already there with identical content is counted
        in `last_import["unchanged"]`. For an entry that is there with different content `on_conflict` decides: None or
        "both" (default, as before) adds it as a new entry, "skip" keeps the existing one, "update" overwrites it in place
        (the library keeps a backup copy). `choices` maps a row index to its own choice. An equation whose symbol is
        already taken in an overlapping scope is never added twice: it is skipped with a reason."""
        items = data.get("items") if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ValueError("Import: Liste von Einträgen erwartet")
        if on_conflict not in (None, "skip", "update", "both"):
            raise ValueError("Import: on_conflict muss skip, update oder both sein")
        items = [x for x in items if isinstance(x, dict)]
        items, skipped = _validated(items, validate)
        over = max(0, len(items) - self.max_items) if replace else 0
        self.last_import = {"imported": len(items) - over, "skipped": skipped, "truncated": over}
        if replace:
            self.replace_all(items)
            return len(items) - over
        self._ready()
        by_id, by_key = Library._index(self.lib._read()["items"])
        choices = choices or {}
        n = updated = same = 0
        for i, x in enumerate(items):
            x = {k: v for k, v in x.items() if k not in ("anywhere", "ltype")}
            probe = dict(x, ltype=self.ltype)
            if self.ltype in SCOPED and not probe.get("modules"):
                probe["modules"] = [self.module] if self.module else ["*"]
            hit, _how = _find_match(by_id, by_key, probe, self.ltype)
            if hit is not None and _same_content(hit, probe):
                same += 1
                continue
            if hit is None:
                if x.get("id") in by_id:                  # the id belongs to an entry of another type
                    x["id"] = None
                saved = self.put(x)
                _add_index(by_id, by_key, dict(saved, ltype=self.ltype, modules=(self.lib.get(saved["id"]) or {}).get("modules")),
                           self.ltype)
                n += 1
                continue
            choice = choices.get(str(i)) or choices.get(i) or on_conflict or "both"
            if choice == "update":
                x["id"] = hit["id"]
                self.put(x)
                updated += 1
            elif choice == "both" and not (self.ltype == "equation" and _equation_clash(hit, probe)):
                x["id"] = None
                saved = self.put(x)
                _add_index(by_id, by_key, dict(saved, ltype=self.ltype, modules=(self.lib.get(saved["id"]) or {}).get("modules")),
                           self.ltype)
                n += 1
            else:
                skipped.append({"index": i, "name": _label(x), "reason": "ist schon vorhanden"
                                if choice != "both" else "gleiches Symbol im selben Geltungsbereich"})
        self.last_import["imported"] = n + updated
        self.last_import.update({"updated": updated, "unchanged": same})
        return n + updated

# ---------------------------------------------------------------------------------- matching entries on import
_VOLATILE = ("id", "changed", "origin", "ltype", "anywhere")


def _norm(s) -> str:
    """Comparison form: case, umlauts, spaces, hyphens and punctuation do not matter ("EN AW-6061" = "en aw 6061")."""
    s = unicodedata.normalize("NFKC", str(s or "")).casefold().replace("ß", "ss")
    return re.sub(r"[\s\-_.,/()]+", "", s)


def _first_v(x: dict, key: str):
    rows = (x.get("values") or {}).get(key)
    return rows[0].get("v") if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None


def match_keys(item: dict, ltype: str | None = None) -> list[tuple]:
    """The fields that say "this is the same entry" for each type, strongest first. Two entries that share one key are
    the same entry. A device is told apart by serial number and model, not by name alone (two scales named "Waage")."""
    t = ltype or item.get("ltype")
    n = _norm(item.get("name") or item.get("label"))
    keys = []
    if t == "substance":
        if item.get("cas"):
            keys.append(("cas", _norm(item["cas"])))
        if n:
            keys.append(("name", n, _norm(item.get("formula"))))
    elif t == "material":
        if n:
            keys.append(("name", n, _norm(item.get("designation")), _norm(item.get("condition"))))
    elif t == "equation":
        if item.get("sym"):
            keys.append(("sym", str(item["sym"])))
    elif t == "constant":
        if item.get("sym"):
            keys.append(("sym", str(item["sym"])))
    elif t == "unit":
        if item.get("symbol"):
            keys.append(("symbol", str(item["symbol"])))
    elif t == "device":
        if n:
            keys.append(("name", n, _norm(item.get("manufacturer")), _norm(item.get("model")), _norm(item.get("serial"))))
    elif t == "phase":
        if n:
            keys.append(("name", n, _norm(item.get("formula"))))
    elif t == "irband":
        a = _norm(item.get("assignment") or item.get("name"))
        nu = _first_v(item, "nu")
        if a or nu is not None:
            keys.append(("band", a, round(float(nu), 1) if isinstance(nu, (int, float)) else None))
    elif t == "specimen":
        if n:
            keys.append(("name", n, _norm(item.get("shape"))))
    elif t == "corrclass":
        if n:
            keys.append(("name", n, _norm(item.get("electrolyte") or "chloride")))
    return keys


def _add_index(by_id: dict, by_key: dict, item: dict, ltype: str | None):
    t = ltype or item.get("ltype")
    if item.get("id"):
        by_id[item["id"]] = item
    for k in match_keys(item, t):
        by_key.setdefault((t, k), []).append(item)


def _scopes_overlap(a: dict, b: dict) -> bool:
    ma, mb = set(a.get("modules") or ["*"]), set(b.get("modules") or ["*"])
    return "*" in ma or "*" in mb or bool(ma & mb)


def _equation_clash(a: dict, b: dict) -> bool:
    return a.get("sym") == b.get("sym") and _scopes_overlap(a, b)


def _find_match(by_id: dict, by_key: dict, row: dict, ltype: str | None):
    """The library entry that `row` is (id and type equal, then the identifying fields), with how it was found."""
    t = ltype or row.get("ltype")
    hit = by_id.get(row.get("id")) if row.get("id") else None
    if hit is not None and hit.get("ltype") == t:
        return hit, "id"
    for k in match_keys(row, t):
        for cand in by_key.get((t, k), []):
            if cand is row:
                continue
            if t == "equation" and not _scopes_overlap(cand, row):    # the same symbol in another module is another entry
                continue
            return cand, "name"
    return None, ""


def _same_content(a: dict, b: dict) -> bool:
    def core(x):                                      # no `modules` means "everywhere", as in the library
        body = {k: v for k, v in x.items() if k not in _VOLATILE and k != "modules"}
        body["modules"] = sorted(x.get("modules") or ["*"])
        return json.dumps(body, sort_keys=True, ensure_ascii=False, default=str)
    return core(a) == core(b)


def _label(x: dict) -> str:
    return str(x.get("name") or x.get("label") or x.get("sym") or x.get("symbol") or x.get("id") or "")


def _validated(rows: list, validate) -> tuple[list, list]:
    if validate is None:
        return rows, []
    ok, skipped = [], []
    for i, x in enumerate(rows):
        try:
            y = validate(dict(x))
            reason = "" if y is not None else "abgelehnt"
        except (ValueError, KeyError, TypeError) as e:
            y, reason = None, str(e).strip("'\"") or "abgelehnt"
        if y is None:
            skipped.append({"index": i, "name": str(x.get("name") or x.get("label") or x.get("sym") or x.get("id") or ""),
                            "reason": reason})
        else:
            ok.append(y)
    return ok, skipped


def view(out_root, ltype: str, module: str = "", legacy=None, kind: str | None = None, max_items: int = 2000) -> View:
    """Sicht für einen Modulserver; ``out_root`` ist sein Ausgabeordner."""
    from labproject import suite_root
    return Library.at(suite_root(out_root)).view(ltype, module, legacy, kind, max_items)


def _first(item: dict, key: str):
    rows = (item.get("values") or {}).get(key) or []
    return rows[0].get("v") if rows and isinstance(rows[0], dict) else None


_synced: tuple = (None, object())
_synced_errs: list = []
_SUB_KEYS = {"pka", "dfH", "dfG", "S0", "Cp"}          # next to `labcalc.substances.PROPS`: the values an own substance may carry


def substance_records(lib: Library) -> dict:
    """Own substances of the library in the format of the collection (key "own:<id>"), for `labcalc.substances`."""
    import labentry as LE
    from labcalc import substances as S
    keys = frozenset(S.PROPS) | _SUB_KEYS
    out = {}
    for it in lib.items("substance"):
        out["own:" + it["id"]] = {
            "own": True, "id": it["id"], "name": it.get("name"), "en": it.get("name_en") or it.get("name"),
            "de": it.get("name"), "formula": it.get("formula") or None, "smiles": it.get("smiles") or None,
            "cas": it.get("cas") or None, "kind": it.get("kind") or ("molecule" if it.get("smiles") else "mixture"),
            "classes": ["Eigene Stoffe | Own substances"] + [c for c in it.get("classes", []) if c],
            "syn_de": [s for s in it.get("synonyms", []) if s], "note": it.get("description") or it.get("note") or "",
            "source": it.get("source"), "values": LE.substance_values(it, keys), "changed": it.get("changed"),
            "ref": it.get("ref") or None}
    return out


def _sync_substances(lib: Library):
    """Make the own substances known to `labcalc.substances` in this process (`M("own name")`, pKa, density ... in any
    module). The Elementrechner installs its own store over this one, built from the same file."""
    from labcalc import substances as S
    cache = {"at": object(), "rows": {}}

    def rows() -> dict:
        try:
            lib._read()
        except LibraryError:
            return dict(cache["rows"])
        if cache["at"] != lib._stamp:
            cache["rows"], cache["at"] = substance_records(lib), lib._stamp
        return dict(cache["rows"])
    S.set_user_store(rows)


def sync_calc(lib: Library) -> list[str]:
    """Eigene Einheiten und Konstanten im Rechenkern dieses Prozesses bekannt machen (nur wenn sich die Datei änderte)."""
    global _synced, _synced_errs
    from labcalc import materials as MT
    from labcalc import units as U
    try:
        lib._read()
    except LibraryError as e:
        return [str(e)]
    key = (str(lib.path), lib._stamp)
    if _synced == key:
        return list(_synced_errs)                  # the failure stays visible until the file changes
    errs = U.set_custom(
        [{"symbol": x.get("symbol"), "base": x.get("base"), "factor": _first(x, "factor")} for x in lib.items("unit")],
        [{"sym": x.get("sym"), "unit": x.get("unit"), "value": _first(x, "value"), "name": x.get("name"),
          "name_en": x.get("name_en"), "source": x.get("source"), "u": _first(x, "u")} for x in lib.items("constant")])
    MT.set_user_materials(lib.items("material"))
    _sync_substances(lib)
    for fn in _SYNC_HOOKS:
        try:
            fn(lib)
        except (ValueError, KeyError, TypeError) as e:
            errs.append(str(e))
    _synced, _synced_errs = key, list(errs)
    return errs


_SYNC_HOOKS: list = []


def on_sync(fn):
    """Ein Modul meldet, was es nach einer Änderung der Bibliothek neu einlesen muss (fn(lib))."""
    if fn not in _SYNC_HOOKS:
        _SYNC_HOOKS.append(fn)
    global _synced
    _synced = (None, object())
    return fn


def sync(out_root) -> list[str]:
    """Bibliothek der Suite in diesem Prozess aktuell halten; kostet ohne Änderung nur einen Dateivergleich."""
    from labproject import suite_root
    return sync_calc(Library.at(suite_root(out_root)))

def sync_quiet(out_root) -> str | None:
    """`sync`, but it never raises and never hides a failure: returns None when the library is in sync, otherwise the
    error text (unreadable bibliothek.json, a bad own unit or constant) for the module to show in its UI.
    Replaces the `try: sync() except (OSError, ValueError): pass` wrapper every module server had."""
    try:
        errs = sync(out_root)
    except (OSError, ValueError) as e:
        return str(e)
    return "; ".join(str(x) for x in errs) if errs else None


_SYNC_EN = (("gibt es schon", "already exists"), ("Umrechnung fehlt", "conversion missing"),
            ("Umrechnung nicht möglich", "conversion not possible"), ("Basiseinheit unbekannt", "base unit unknown"),
            ("Wert oder Einheit nicht lesbar", "value or unit not readable"), ("ist nicht lesbar", "is not readable"))


def sync_status(out_root) -> dict | None:
    """The helper for every module that wants to show a library sync failure (`sync_quiet` as a structured, bilingual answer).

    None when the library is in sync. Otherwise `{"items": [{"name", "de", "en"}], "de", "en"}`: one item per own unit or
    constant (or other entry a sync hook refused) that the modules cannot use, `name` is its symbol (empty for a failure of
    the whole file), `de`/`en` the reason, and `de`/`en` of the whole dict a one-line message for a toast or a folded note.
    The reasons the library itself produces are translated; a reason raised by a module's own sync hook stays as written.
    Never raises. Put it in the module's `/api/meta` (for example as `library_sync`) and render `meta.library_sync.de|en`."""
    try:
        errs = sync(out_root)
    except (OSError, ValueError) as e:
        errs = [str(e)]
    if not errs:
        return None
    items = []
    for e in errs:
        text = str(e)
        name, sep, rest = text.partition(": ")
        if not sep or " " in name or name.endswith(".json"):          # a failure of the whole file, not of one entry
            name, rest = "", text
        en = rest
        for de_s, en_s in _SYNC_EN:
            en = en.replace(de_s, en_s)
        items.append({"name": name, "de": rest, "en": en})
    join = lambda k: "; ".join((i["name"] + ": " if i["name"] else "") + i[k] for i in items)    # noqa: E731
    return {"items": items, "de": "Bibliothek nicht vollständig geladen: " + join("de"),
            "en": "Library not fully loaded: " + join("en")}
