"""The HTTP skeleton of a module server, once.

Every module ran a copy of the same `Handler` with small differences (body limits, NaN handling, error mapping, what
happens to an unread upload when a request is refused). This is the best of them as a base class. A module keeps only
its routes and its payload builders:

    import labserve

    class Handler(labserve.ModuleHandler):
        server_version = "FolioTGA/1.0"
        module_id = "tga"
        static_dir = STATIC                       # index.html and /static/<file> are served from here
        out_root = None                           # set to the output folder to get POST /api/open
        errors = ((ReadError, 400), (OpError, 400))    # module exceptions on top of the defaults

        def get(self, path, query):
            if path == "/api/meta":
                return meta_payload()             # any JSON-able object is sent as JSON
            return None                           # not handled here: shared assets, static files, then 404

        def post(self, path, query):
            if path == "/api/load":
                return {"runs": load_file(self.body(), query["name"][0])}      # self.body() = upload bytes
            if path.startswith("/api/tool/"):
                return run_tool(path.rsplit("/", 1)[1], self.json())           # self.json() = request dict

    def main(argv=None):
        ap = argparse.ArgumentParser()
        labserve.add_cli(ap, default_port=8768, default_out=str(ROOT / "Ausgaben"))
        a = ap.parse_args(argv)
        Handler.out_root = Path(a.out).resolve()
        return labserve.serve(Handler, port=a.port, name="TGA", open_browser=not a.no_browser)

What the base class does for every module:
- NaN and infinity never reach the browser (`clean_json`, `allow_nan=False`); numpy, Path, Fraction are converted;
- a request body is limited (`max_json`, `max_upload`), a missing, negative or non-numeric Content-Length is answered
  with 400, and an unread body is read before any early answer, so Windows does not reset the connection;
- the request must come from this machine: Host `localhost`, `127.0.0.1` or `[::1]`, and (POST) a local Origin;
- a JSON body that is not an object is 400, not a crash;
- exceptions map to ValueError 400, PermissionError 403, LookupError 404, anything else 500 with the traceback on
  stderr; one line per failed request goes to stderr with the module id (the hub keeps module stderr);
- the shared scripts of sdk/web (`/labenv.js` ...), `/` and `/static/...` are served without any module code.
"""
from __future__ import annotations

import datetime
import json
import math
import os
import re
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import numpy as np

import labcite

__all__ = ["ModuleHandler", "HttpError", "Raw", "clean_json", "dumps", "serve", "add_cli", "open_folder",
           "ORIGIN_OK", "HOST_OK", "MIME"]

ORIGIN_OK = re.compile(r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$", re.I)
HOST_OK = re.compile(r"^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$", re.I)
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".mjs": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".txt": "text/plain; charset=utf-8",
        ".wasm": "application/wasm", ".ico": "image/x-icon", ".woff2": "font/woff2", ".map": "application/json"}
DRAIN_MAX = 256 << 20           # an unread body up to this size is read before the answer; larger: connection closed


class HttpError(Exception):
    """Raise anywhere in a route to answer with this status and message: `raise HttpError(409, "exists")`."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = int(status)
        self.message = str(message)


class Raw:
    """A non-JSON answer: `return Raw(b"...", "text/csv; charset=utf-8", headers={"Content-Disposition": "..."})`."""

    def __init__(self, body: bytes, ctype: str = "application/octet-stream", status: int = 200, headers: dict | None = None):
        self.body, self.ctype, self.status, self.headers = body, ctype, int(status), headers or {}


# ----------------------------------------------------------------------------- JSON
def clean_json(o, *, drop_private: bool = False, round_arrays: int | None = None):
    """Python and numpy values to what `json` accepts and a browser can parse.

    NaN and infinity become None; numpy arrays, integers, floats and bools become Python values; Path becomes str; Fraction
    and Decimal-like numbers become float; sets become lists; datetime and date become ISO text; dict keys become str.
    drop_private: leave out dict keys that start with `_` (a module's internal fields).
    round_arrays: round float arrays to this many decimals (a payload size measure for plots; never for reports)."""
    if isinstance(o, dict):
        return {str(k): clean_json(v, drop_private=drop_private, round_arrays=round_arrays) for k, v in o.items()
                if not (drop_private and str(k).startswith("_"))}
    if isinstance(o, (list, tuple, set, frozenset)):
        return [clean_json(v, drop_private=drop_private, round_arrays=round_arrays) for v in o]
    if isinstance(o, np.ndarray):
        if round_arrays is not None and o.dtype.kind == "f":
            o = np.round(o.astype(float), round_arrays)
        return clean_json(o.tolist(), drop_private=drop_private, round_arrays=round_arrays)
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (int, np.integer)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        f = float(o)
        return f if math.isfinite(f) else None
    if isinstance(o, Path):
        return str(o)
    if isinstance(o, (datetime.datetime, datetime.date)):
        return o.isoformat()
    if hasattr(o, "numerator") and hasattr(o, "denominator"):          # Fraction
        return float(o)
    return o


def dumps(o, *, drop_private: bool = False, round_arrays: int | None = None) -> bytes:
    """`clean_json`, then compact UTF-8 JSON with `allow_nan=False` (a leftover NaN is an error here, never `NaN` on
    the wire)."""
    return json.dumps(clean_json(o, drop_private=drop_private, round_arrays=round_arrays), ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


# ----------------------------------------------------------------------------- folders
def open_folder(out_root, folder) -> bool:
    """Open `folder` in the file manager when it exists below `out_root` (Windows only). Returns whether it was opened:
    False for a path outside the output folder, a missing folder or a platform without `os.startfile`, so the caller can
    say so instead of pretending."""
    try:
        root, f = Path(out_root).resolve(), Path(str(folder)).resolve()
    except (OSError, ValueError, TypeError):
        return False
    if not f.is_dir() or (f != root and root not in f.parents):
        return False
    if not hasattr(os, "startfile"):
        return False
    os.startfile(str(f))  # noqa: S606 - only a folder below the output root
    return True


# ----------------------------------------------------------------------------- handler
class ModuleHandler(BaseHTTPRequestHandler):
    """Base class of a module's HTTP handler (see the module text). Override `get` and `post`; call `self.json()`,
    `self.body()` and `self.query`; return JSON-able objects or `Raw`."""

    server_version = "FolioModule/1.0"
    module_id: str = "module"
    static_dir: Path | None = None
    index_file: str = "index.html"
    out_root: Path | None = None            # set it to answer POST /api/open
    max_json: int = 20 << 20
    max_upload: int = 200 << 20
    errors: tuple = ()                       # ((ExceptionClass, status), ...) checked before the defaults
    drop_private: bool = False               # clean_json option for this module's payloads
    round_arrays: int | None = None
    check_host: bool = True
    log_errors: bool = True
    cache_control = "no-store"

    # ---- hooks for the module
    def before(self, method: str, path: str, query: dict) -> None:
        """Called before every route (e.g. `sync_library()`); may raise like a route."""

    def get(self, path: str, query: dict):
        """Route GET. Return a JSON-able object, `Raw`, True (the answer was sent), or None (not handled)."""
        return None

    def post(self, path: str, query: dict):
        """Route POST. Same return values as `get`."""
        return None

    # ---- request helpers for routes
    @property
    def query(self) -> dict:
        return self._query

    def _length(self) -> int:
        raw = self.headers.get("Content-Length")
        if raw is None or str(raw).strip() == "":
            return 0
        try:
            n = int(str(raw).strip())
        except ValueError:
            raise HttpError(400, "Content-Length ist keine Zahl") from None
        if n < 0:
            raise HttpError(400, "Content-Length ist negativ")
        return n

    def body(self, limit: int | None = None) -> bytes:
        """The request body (once). `limit` defaults to `max_upload`; use `self.json()` for a JSON request."""
        if self._body_read:
            return self._body_cache
        limit = self.max_upload if limit is None else limit
        n = self._length()
        if n > limit:
            raise HttpError(413, "Datei ist zu gross" if limit == self.max_upload else "Anfrage ist zu gross")
        self._body_cache = self.rfile.read(n) if n else b""
        self._body_read = True
        return self._body_cache

    def json(self) -> dict:
        """The JSON request body as a dict (limited to `max_json`); empty body gives {}; anything but an object is 400."""
        raw = self.body(self.max_json)
        if not raw.strip():
            return {}
        try:
            d = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError) as e:
            raise HttpError(400, f"Anfrage ist kein gültiges JSON: {e}") from None
        if not isinstance(d, dict):
            raise HttpError(400, "Anfrage muss ein JSON-Objekt sein")
        return d

    # ---- answers
    def _drain(self) -> None:
        """Read an unread POST body before answering: otherwise Windows resets the connection and the client sees an
        error instead of the answer. A body too large to read is not read; the connection is closed after the answer."""
        if self.command != "POST" or self._body_read:
            return
        self._body_read = True
        self._body_cache = b""
        try:
            n = int(str(self.headers.get("Content-Length") or "0").strip())
        except ValueError:
            n = -1
        if n <= 0:
            if n < 0:
                self.close_connection = True
            return
        if n <= DRAIN_MAX:
            try:
                self.rfile.read(n)
            except OSError:
                self.close_connection = True
        else:
            self.close_connection = True

    def send(self, code: int, body: bytes, ctype: str, headers: dict | None = None) -> None:
        self._drain()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if self.cache_control:
            self.send_header("Cache-Control", self.cache_control)
        for k, v in (headers or {}).items():
            self.send_header(k, str(v))
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, obj, code: int = 200) -> None:
        self.send(code, dumps(obj, drop_private=self.drop_private, round_arrays=self.round_arrays),
                  "application/json; charset=utf-8")

    def send_error_json(self, code: int, message: str) -> None:
        if self.log_errors:
            print(f"[{self.module_id}] {self.command} {self.path.split('?', 1)[0]} -> {code}: {message}", file=sys.stderr)
        self.send_json({"error": message}, code)

    def send_static(self, name: str) -> bool:
        """Serve `static_dir/<name>` (a path below it, no traversal). False when there is no such file."""
        if self.static_dir is None:
            return False
        root = Path(self.static_dir).resolve()
        try:
            f = (root / unquote(name)).resolve()
        except (OSError, ValueError):                # NUL byte, reserved device name
            return False
        if root not in f.parents or not f.is_file():
            return False
        self.send(200, f.read_bytes(), MIME.get(f.suffix.lower(), "application/octet-stream"))
        return True

    def _answer(self, res) -> None:
        if res is True:
            return
        if isinstance(res, Raw):
            return self.send(res.status, res.body, res.ctype, res.headers)
        self.send_json(res)

    # ---- dispatch
    def log_message(self, fmt, *args):          # the hub keeps module stderr: only errors are written (send_error_json)
        pass

    def _guard(self) -> bool:
        """Local requests only. False when a refusal was sent."""
        self._body_read, self._body_cache = False, b""
        parsed = urlparse(self.path)
        self._path, self._query = parsed.path, parse_qs(parsed.query)
        if self.check_host:
            host = self.headers.get("Host")
            if host is not None and not HOST_OK.match(host.strip()):
                self.send_error_json(403, "Fremder Host abgelehnt")
                return False
        if self.command == "POST":
            origin = self.headers.get("Origin")
            if origin and not ORIGIN_OK.match(origin):
                self.send_error_json(403, "Fremde Herkunft abgelehnt")
                return False
        return True

    def _fail(self, e: BaseException) -> None:
        if isinstance(e, HttpError):
            return self.send_error_json(e.status, e.message)
        for cls, status in self.errors:
            if isinstance(e, cls):
                return self.send_error_json(status, str(e).strip("'\"") if isinstance(e, LookupError) else str(e))
        if isinstance(e, PermissionError):
            return self.send_error_json(403, str(e))
        if isinstance(e, LookupError):
            return self.send_error_json(404, str(e).strip("'\""))
        if isinstance(e, ValueError):
            return self.send_error_json(400, str(e))
        traceback.print_exc()
        self.send_error_json(500, f"{type(e).__name__}: {e}")

    def do_GET(self):
        if not self._guard():
            return
        try:
            self.before("GET", self._path, self._query)
            res = self.get(self._path, self._query)
            if res is not None and res is not False:
                return self._answer(res)
            p = self._path
            if p in ("/", "/index.html") and self.static_dir is not None:
                if self.send_static(self.index_file):
                    return
            if labcite.is_web_asset(p):
                return self.send(200, labcite.web_asset(p[1:]), "text/javascript; charset=utf-8")
            if p.startswith("/static/") and self.send_static(p[len("/static/"):]):
                return
            self.send_error_json(404, "nicht gefunden")
        except Exception as e:  # noqa: BLE001 - mapped to a status in _fail
            self._fail(e)

    do_HEAD = do_GET

    def do_POST(self):
        if not self._guard():
            return
        try:
            self.before("POST", self._path, self._query)
            res = self.post(self._path, self._query)
            if res is not None and res is not False:
                return self._answer(res)
            if self._path == "/api/open" and self.out_root is not None:
                folder = self.json().get("folder", "")
                ok = open_folder(self.out_root, folder)
                return self.send_json({"ok": ok} if ok else {"ok": False, "error": "Ordner nicht gefunden oder ausserhalb des Ausgabeordners"})
            self.send_error_json(404, "nicht gefunden")
        except Exception as e:  # noqa: BLE001
            self._fail(e)


# ----------------------------------------------------------------------------- start
def add_cli(ap, *, default_port: int, default_out: str | None = None) -> None:
    """The command line every module shares: `--port`, `--out` (also `--aus`), `--no-browser` (also `--kein-browser`).
    The hub passes `--port`, `--out` and `--no-browser`; the German spellings keep older start scripts working."""
    ap.add_argument("--port", type=int, default=default_port)
    ap.add_argument("--out", "--aus", dest="out", default=default_out, help="root folder of exports and libraries")
    ap.add_argument("--no-browser", "--kein-browser", dest="no_browser", action="store_true")


def serve(handler_cls, *, port: int, name: str, open_browser: bool = True) -> int:
    """Run a module server on 127.0.0.1 until Ctrl+C. Returns 0."""
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler_cls)
    srv.daemon_threads = True
    url = f"http://127.0.0.1:{port}/"
    print(f"{name} läuft auf {url}  (Beenden mit Strg+C)", flush=True)
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0
