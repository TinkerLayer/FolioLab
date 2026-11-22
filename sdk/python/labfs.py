"""File safety in one place: atomic writes, JSON files that survive corruption, a cross-process lock, safe file names.

    labfs.atomic_write_json(path, data)              # temp file next to the target, then os.replace (retries on Windows)
    data = labfs.read_json(path, default={})         # a corrupt file is moved aside to <name>.corrupt-<stamp>, never overwritten
    with labfs.file_lock(path):                      # one writer at a time across processes (O_EXCL lock file)
        ...
    folder = labfs.safe_name(upload_name)            # for a folder or file name made from user text

The implementation is the one `lablib.Library` has used since the personal library was built (unique temporary name,
`os.replace` retried while another process holds the target, temporary file removed on failure, stale lock detection).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

__all__ = ["atomic_write_bytes", "atomic_write_text", "atomic_write_json", "read_json", "quarantine", "file_lock",
           "safe_name", "CorruptFileError", "LockTimeout"]


class CorruptFileError(ValueError):
    """A JSON file exists but cannot be parsed (and `on_corrupt="raise"` was asked)."""

    def __init__(self, path, reason=""):
        self.path = Path(path)
        super().__init__(f"{self.path.name} ist nicht lesbar: {reason}" if reason else f"{self.path.name} ist nicht lesbar")


class LockTimeout(TimeoutError):
    pass


# ----------------------------------------------------------------------------- atomic writes
def atomic_write_bytes(path, data: bytes, *, retries: int = 40) -> None:
    """Write `data` so that a reader sees either the old or the new file, never half of one.

    The temporary name is unique per process and call, so two processes cannot collide. On Windows `os.replace` fails
    while another process has the target open; it is retried `retries` times (25 ms apart)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        for attempt in range(max(1, retries)):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt >= retries - 1:
                    raise
                time.sleep(0.025)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def atomic_write_text(path, text: str, *, encoding: str = "utf-8", retries: int = 40) -> None:
    atomic_write_bytes(path, text.encode(encoding), retries=retries)


def atomic_write_json(path, obj, *, indent: int | None = 1, ensure_ascii: bool = False, retries: int = 40,
                      allow_nan: bool = False) -> None:
    """JSON file. NaN and infinity are refused by default (the token `NaN` is not JSON; a browser or Node cannot read
    it). Stores that always allowed it (project state) pass `allow_nan=True` to keep working."""
    atomic_write_text(path, json.dumps(obj, ensure_ascii=ensure_ascii, indent=indent, allow_nan=allow_nan),
                      retries=retries)


# ----------------------------------------------------------------------------- reading
def quarantine(path) -> Path | None:
    """Move a corrupt file to `<name>.corrupt-<YYYYmmdd-HHMMSS>` (numbered when that name exists). Returns the new path,
    or None when the file is gone or could not be moved (then it is left untouched)."""
    path = Path(path)
    if not path.exists():
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for i in range(100):
        dest = path.with_name(f"{path.name}.corrupt-{stamp}" + (f"-{i}" if i else ""))
        if dest.exists():
            continue
        try:
            os.replace(path, dest)
            return dest
        except OSError:
            try:
                shutil.copy2(path, dest)         # could not move (file open elsewhere): keep a copy, leave the original
                return dest
            except OSError:
                return None
    return None


def read_json(path, default=None, *, on_corrupt: str = "quarantine"):
    """JSON file to Python. A missing file gives `default` (a copy of it when it is a list or dict).

    on_corrupt "quarantine": the file is moved aside first (see `quarantine`), then `default` is returned, so the next
                             write cannot destroy the evidence; if it could not be moved aside, CorruptFileError is
                             raised instead (never overwrite what you could not save).
               "raise":      CorruptFileError, nothing is touched.
               "default":    `default`, nothing is touched (the caller must not write back blindly)."""
    if on_corrupt not in ("quarantine", "raise", "default"):
        raise ValueError("on_corrupt must be quarantine, raise or default")
    path = Path(path)
    last = None
    for attempt in range(6):
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return _copy(default)
        except PermissionError as e:             # Windows: the file is being replaced right now
            last = e
            time.sleep(0.02)
            continue
        except OSError as e:
            raise CorruptFileError(path, str(e)) from e
        try:
            return json.loads(raw.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError) as e:
            if attempt < 2 and not raw.strip():    # empty file: a writer may be in the middle of it
                time.sleep(0.02)
                continue
            if on_corrupt == "default":
                return _copy(default)
            if on_corrupt == "raise":
                raise CorruptFileError(path, str(e)) from e
            if quarantine(path) is None:
                raise CorruptFileError(path, f"{e} (could not be moved aside)") from e
            return _copy(default)
    raise CorruptFileError(path, str(last))


def _copy(v):
    return json.loads(json.dumps(v)) if isinstance(v, (list, dict)) else v


# ----------------------------------------------------------------------------- lock
class _Held:
    def __init__(self):
        self.mutex = threading.RLock()
        self.depth = 0


_PROC_LOCKS: dict[str, _Held] = {}
_PROC_GUARD = threading.Lock()


@contextmanager
def file_lock(path, *, wait_s: float = 5.0, stale_s: float = 60.0):
    """Exclusive lock for `path` across threads and processes: creates `<path>.lock` with O_EXCL.

    A lock file older than `stale_s` seconds belongs to a crashed process and is removed. Raises `LockTimeout`
    (a TimeoutError) after `wait_s` seconds. Re-entrant within one thread."""
    path = Path(path)
    key = os.path.normcase(os.path.abspath(str(path)))
    with _PROC_GUARD:
        held = _PROC_LOCKS.setdefault(key, _Held())
    with held.mutex:
        if held.depth:
            held.depth += 1
            try:
                yield
            finally:
                held.depth -= 1
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = path.with_name(path.name + ".lock")
        end = time.monotonic() + wait_s
        while True:
            try:
                fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.close(fd)
                break
            except (FileExistsError, PermissionError):
                try:
                    if time.time() - lock.stat().st_mtime > stale_s:
                        lock.unlink()
                        continue
                except OSError:
                    pass
                if time.monotonic() > end:
                    raise LockTimeout(f"{path.name} ist gerade gesperrt") from None
                time.sleep(0.02)
        held.depth = 1
        try:
            yield
        finally:
            held.depth = 0
            for _ in range(20):
                try:
                    lock.unlink()
                    break
                except FileNotFoundError:
                    break
                except PermissionError:
                    time.sleep(0.01)


# ----------------------------------------------------------------------------- names
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def safe_name(name, *, default: str = "datei", maxlen: int = 60) -> str:
    """User text to a single file or folder name: letters, digits, `_` and `-` only (anything else becomes `_`),
    no leading or trailing `_`, `.` or space, no path parts, no Windows device names, never empty, at most `maxlen`
    characters. `..`, `/`, `\\` and `CON` all become harmless names."""
    s = str(name or "")
    s = s.replace("\\", "/").rsplit("/", 1)[-1]
    s = re.sub(r"[^\w\-]+", "_", s).strip("_ .-") if s.strip("._ ") else ""
    s = s[:maxlen].rstrip("_ .-")
    if not s:
        s = default
    if s.split(".")[0].lower() in _RESERVED:
        s = "_" + s
    return s
