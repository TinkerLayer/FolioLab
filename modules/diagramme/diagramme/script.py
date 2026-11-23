"""User scripts: an approval store and a runner in a separate process.

A script runs only when the SHA-256 of its exact text is in the store. The store lies in the module's own outputs folder,
which is not part of any project, so a document or project from someone else cannot bring its own approval. Approval is
given only through `/api/script/approve` or a Run press on the page (`approve: true`).

This is NOT a sandbox: an approved script can do what any program of the user can do. The separate process gives it a
time limit, an empty working folder and a minimal environment, and it hands back JSON and image files, never pickle.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import OrderedDict
from pathlib import Path

import labfs
import numpy as np

from .doc import LIMITS
from .messages import ScriptError

STORE_NAME = "approved_scripts.json"
MAX_APPROVED = 5000
MAX_OUTPUT = 64_000
DEFAULT_TIMEOUT = 30.0
MAX_TIMEOUT = 300.0
FORMATS = ("png", "pdf", "svg", "eps")
_HERE = Path(__file__).resolve().parent


def digest(code: str) -> str:
    """SHA-256 of the script text; line endings do not count."""
    return hashlib.sha256(str(code or "").replace("\r\n", "\n").encode("utf-8")).hexdigest()


class Store:
    """The hashes of approved scripts. Lives in the module's outputs folder only."""

    def __init__(self, out_root):
        self.path = Path(out_root) / STORE_NAME
        self._lock = threading.Lock()

    def _read(self) -> dict:
        data = labfs.read_json(self.path, None)
        hashes = data.get("hashes") if isinstance(data, dict) else None
        return dict(hashes) if isinstance(hashes, dict) else {}

    def approved(self, code: str) -> bool:
        return bool(str(code or "").strip()) and digest(code) in self._read()

    def approve(self, code: str) -> str:
        if not str(code or "").strip():
            raise ScriptError("Leeres Skript.", "Empty script.")
        if len(code) > LIMITS["script"]:
            raise ScriptError(f"Skript länger als {LIMITS['script']} Zeichen.", f"Script longer than {LIMITS['script']} characters.")
        sha = digest(code)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with labfs.file_lock(self.path):
                hashes = self._read()
                hashes.pop(sha, None)
                hashes[sha] = time.strftime("%Y-%m-%dT%H:%M:%S")
                while len(hashes) > MAX_APPROVED:
                    hashes.pop(next(iter(hashes)))
                labfs.atomic_write_json(self.path, {"schema": 1, "hashes": hashes})
        return sha

    def revoke(self, code: str) -> str:
        sha = digest(code)
        with self._lock:
            if self.path.exists():
                with labfs.file_lock(self.path):
                    hashes = self._read()
                    if hashes.pop(sha, None) is not None:
                        labfs.atomic_write_json(self.path, {"schema": 1, "hashes": hashes})
        return sha


def check(store: Store, code: str) -> dict:
    """What the page shows before anything runs. Only parses the text."""
    code = str(code or "")
    out = {"sha256": digest(code), "approved": store.approved(code), "chars": len(code), "lines": code.count("\n") + 1 if code else 0,
           "syntax": {"ok": True}}
    if len(code) > LIMITS["script"]:
        out["syntax"] = {"ok": False, "line": 0, "error": "too long"}
        return out
    try:
        ast.parse(code)
    except SyntaxError as e:
        out["syntax"] = {"ok": False, "line": e.lineno or 0, "error": str(e.msg)[:200]}
    except (ValueError, RecursionError, MemoryError) as e:
        out["syntax"] = {"ok": False, "line": 0, "error": str(e)[:200]}
    return out


# ------------------------------------------------------------------------------ running
def _table_payload(tabs: dict) -> list:
    out = []
    for t in tabs.values():
        data = {}
        for c in t.cols:
            a = t.data.get(c["key"])
            if a is None:
                continue
            data[c["key"]] = a.tolist() if a.dtype.kind == "U" else [None if x != x or x in (np.inf, -np.inf) else x for x in a.tolist()]
        cols = [{k: c.get(k) for k in ("key", "name", "unit", "dtype", "u")} for c in t.cols]
        out.append({"id": t.id, "name": t.name, "columns": cols, "data": data, "n": t.n, "used": t.used.tolist(), "info": t.info})
    return out


def _env(tmp: Path) -> dict:
    env = {}
    for k in ("SYSTEMROOT", "SystemRoot", "WINDIR", "PATH", "APPDATA", "LOCALAPPDATA", "USERPROFILE", "HOME", "LANG"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    env.update(TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp), MPLBACKEND="Agg", MPLCONFIGDIR=str(tmp / "mpl"))
    return env


def _kill(proc) -> None:
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        import signal
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (OSError, ProcessLookupError):
            pass
    try:
        proc.kill()
    except OSError:
        pass


def _reader(stream, sink: list) -> threading.Thread:
    def run():
        left = MAX_OUTPUT
        try:
            while True:
                chunk = stream.read(8192)
                if not chunk:
                    break
                if left > 0:
                    sink.append(chunk[:left])
                    left -= len(chunk)
        except (OSError, ValueError):
            pass
    th = threading.Thread(target=run, daemon=True)
    th.start()
    return th


_CACHE: "OrderedDict[str, dict]" = OrderedDict()
_CACHE_MAX = 8
_CACHE_LOCK = threading.Lock()


def run(store: Store, doc: dict, tabs: dict, lang: str = "de", dpi: int = 150, formats=("png",), timeout: float | None = None,
        use_cache: bool = True) -> dict:
    """Run the document's script, if approved. Raises ScriptError when it is not.

    Returns {ok, error, traceback, values, stdout, stderr, seconds, timed_out, files: {fmt: bytes}}."""
    sc = doc.get("script") or {}
    code, mode = sc.get("code") or "", sc.get("mode") or "off"
    if not code.strip():
        raise ScriptError("Kein Skript vorhanden.", "No script present.")
    if not store.approved(code):                   # the one gate: nothing below runs without it
        raise ScriptError("Skript nicht freigegeben: es wird nicht ausgeführt.", "Script not approved: it is not run.")
    if getattr(sys, "frozen", False):
        raise ScriptError("Skripte brauchen eine Python-Installation.", "Scripts need a Python installation.")
    mode = mode if mode in ("after", "only") else "after"
    # an empty tuple asks for the values only: the script runs, no image is written
    formats = (tuple(f for f in formats if f in FORMATS) or ("png",)) if formats else ()
    limit =float(min(max(float(timeout or DEFAULT_TIMEOUT), 0.5), MAX_TIMEOUT))
    job = {"mode": mode, "code": code, "doc": doc, "tables": _table_payload(tabs), "lang": lang, "dpi": int(dpi), "formats": list(formats),
           "paths": [str(_HERE.parent), str(Path(labfs.__file__).resolve().parent)]}
    body = json.dumps(job, ensure_ascii=False, allow_nan=False, sort_keys=True)
    key = hashlib.sha256(body.encode("utf-8")).hexdigest()
    if use_cache:
        with _CACHE_LOCK:
            hit = _CACHE.get(key)
            if hit is not None:
                _CACHE.move_to_end(key)
                return dict(hit)
    tmp = Path(tempfile.mkdtemp(prefix="diagramme-script-"))
    try:
        job_dir, work, outd = tmp / "job", tmp / "work", tmp / "out"
        for d in (job_dir, work, outd, tmp / "mpl"):
            d.mkdir()
        job["out"] = str(outd)
        (job_dir / "in.json").write_text(json.dumps(job, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        shutil.copyfile(_HERE / "runner.py", job_dir / "runner.py")
        kw = {}
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            kw["start_new_session"] = True
        t0 = time.time()
        proc = subprocess.Popen([sys.executable, "-B", "-E", str(job_dir / "runner.py"), str(job_dir)], cwd=str(work), env=_env(tmp),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
        so, se = [], []
        readers = [_reader(proc.stdout, so), _reader(proc.stderr, se)]
        timed_out = False
        try:
            proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill(proc)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        for th in readers:
            th.join(timeout=2)
        for s in (proc.stdout, proc.stderr):
            try:
                s.close()
            except OSError:
                pass
        out = {"ok": False, "error": "", "traceback": "", "values": {}, "timed_out": timed_out, "seconds": round(time.time() - t0, 3),
               "stdout": b"".join(so).decode("utf-8", "replace"), "stderr": b"".join(se).decode("utf-8", "replace"), "files": {}}
        if timed_out:
            out["error"] = f"timeout {limit:g} s"
            return out
        res = outd / "result.json"
        if not res.exists():
            out["error"] = f"exit code {proc.returncode}"
            return out
        data = json.loads(res.read_text(encoding="utf-8"))
        out.update(ok=bool(data.get("ok")), error=str(data.get("error") or ""), traceback=str(data.get("traceback") or ""),
                   values=data.get("values") if isinstance(data.get("values"), dict) else {},
                   same_geometry=data.get("same_geometry") is True)
        if out["ok"]:
            for fmt in formats:
                p = outd / f"figure.{fmt}"
                if p.exists() and p.stat().st_size < 200_000_000:
                    out["files"][fmt] = p.read_bytes()
            with _CACHE_LOCK:
                _CACHE[key] = dict(out)
                _CACHE.move_to_end(key)
                while len(_CACHE) > _CACHE_MAX:
                    _CACHE.popitem(last=False)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
