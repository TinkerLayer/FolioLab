"""labserve: JSON cleaning, request limits, refusals, error mapping, static files, CLI."""
import argparse
import contextlib
import fractions
import http.client
import io
import json
import math
import socket
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np

import labserve as S


class CleanJsonTest(unittest.TestCase):
    def test_values(self):
        o = {"a": float("nan"), "b": [float("inf"), -math.inf, 1.5], "c": np.array([1.0, np.nan, 3.0]), "d": np.int64(4),
             "e": np.float32(0.5), "f": np.bool_(True), "g": Path("x/y"), "h": fractions.Fraction(1, 4), 3: "int key",
             "i": (1, 2), "j": {1, 2}, "k": np.array([[1, 2], [3, 4]]), "_p": 1}
        r = S.clean_json(o)
        self.assertEqual(r["a"], None)
        self.assertEqual(r["b"], [None, None, 1.5])
        self.assertEqual(r["c"], [1.0, None, 3.0])
        self.assertIs(type(r["d"]), int)
        self.assertEqual(r["e"], 0.5)
        self.assertIs(r["f"], True)
        self.assertEqual(r["g"], str(Path("x/y")))
        self.assertEqual(r["h"], 0.25)
        self.assertEqual(r["3"], "int key")
        self.assertEqual(r["i"], [1, 2])
        self.assertEqual(sorted(r["j"]), [1, 2])
        self.assertEqual(r["k"], [[1, 2], [3, 4]])
        self.assertIn("_p", r)
        json.dumps(r, allow_nan=False)

    def test_drop_private_and_rounding(self):
        r = S.clean_json({"_x": 1, "y": {"_z": 2, "w": np.array([1.23456789, 2.0])}}, drop_private=True, round_arrays=3)
        self.assertEqual(r, {"y": {"w": [1.235, 2.0]}})
        self.assertEqual(S.clean_json(np.array([1.23456789]), round_arrays=None), [1.23456789])
        self.assertEqual(S.clean_json([1.23456789]), [1.23456789])           # python floats are never rounded
        self.assertEqual(S.clean_json(np.array([1, 2]), round_arrays=1), [1, 2])

    def test_dumps_is_compact_utf8_and_never_nan(self):
        self.assertEqual(S.dumps({"a": [1, float("nan")], "b": "äö"}), '{"a":[1,null],"b":"äö"}'.encode("utf-8"))
        with self.assertRaises(TypeError):
            S.dumps({"x": object()})


class MyError(Exception):
    pass


class Handler(S.ModuleHandler):
    server_version = "FolioTest/1.0"
    module_id = "test"
    errors = ((MyError, 422),)
    max_json = 1000
    max_upload = 5000

    def get(self, path, query):
        if path == "/api/meta":
            return {"v": float("nan"), "arr": np.array([1.0, np.inf]), "q": query}
        if path == "/api/raw":
            return S.Raw(b"a;b\n1;2\n", "text/csv; charset=utf-8", headers={"X-Test": "1"})
        if path == "/api/sent":
            self.send(200, b"hi", "text/plain")
            return True
        if path == "/api/err/key":
            raise KeyError("fehlt")
        if path == "/api/err/perm":
            raise PermissionError("nein")
        if path == "/api/err/value":
            raise ValueError("falsch")
        if path == "/api/err/custom":
            raise MyError("eigen")
        if path == "/api/err/http":
            raise S.HttpError(409, "da")
        if path == "/api/err/boom":
            raise RuntimeError("kaputt")
        return None

    def post(self, path, query):
        if path == "/api/echo":
            return {"got": self.json()}
        if path == "/api/upload":
            return {"n": len(self.body())}
        if path == "/api/early":
            raise PermissionError("vorher abgelehnt")      # the body was never read
        return None


class ServerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        (root / "static").mkdir()
        (root / "static" / "index.html").write_text("<html>start</html>", encoding="utf-8")
        (root / "static" / "a.js").write_text("var a=1;", encoding="utf-8")
        (root / "secret.txt").write_text("geheim", encoding="utf-8")
        Handler.static_dir = root / "static"
        Handler.out_root = root / "out"
        (root / "out").mkdir()
        cls.root = root
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.srv.daemon_threads = True
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            c.request(method, path, body=body, headers=headers or {})
            r = c.getresponse()
            data = r.read()
        c.close()
        return r.status, data, dict(r.getheaders()), err.getvalue()

    def js(self, method, path, obj=None, headers=None):
        h = {"Content-Type": "application/json", **(headers or {})}
        st, data, hd, _ = self.req(method, path, None if obj is None else json.dumps(obj), h)
        return st, json.loads(data or b"null")


class RoutesTest(ServerCase):
    def test_json_is_clean(self):
        st, data, hd, _ = self.req("GET", "/api/meta?x=1&x=2")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(data), {"v": None, "arr": [1.0, None], "q": {"x": ["1", "2"]}})
        self.assertEqual(hd["Cache-Control"], "no-store")
        self.assertTrue(hd["Content-Type"].startswith("application/json"))

    def test_raw_and_sent(self):
        st, data, hd, _ = self.req("GET", "/api/raw")
        self.assertEqual((st, data, hd["X-Test"]), (200, b"a;b\n1;2\n", "1"))
        self.assertEqual(self.req("GET", "/api/sent")[:2], (200, b"hi"))

    def test_head(self):
        st, data, hd, _ = self.req("HEAD", "/api/meta")
        self.assertEqual((st, data), (200, b""))

    def test_unknown_routes_404(self):
        self.assertEqual(self.js("GET", "/api/none")[0], 404)
        self.assertEqual(self.js("POST", "/api/none", {})[0], 404)

    def test_static_index_assets_and_traversal(self):
        self.assertEqual(self.req("GET", "/")[:2], (200, b"<html>start</html>"))
        self.assertEqual(self.req("GET", "/index.html")[0], 200)
        st, data, hd, _ = self.req("GET", "/static/a.js")
        self.assertEqual((st, data, hd["Content-Type"]), (200, b"var a=1;", "text/javascript; charset=utf-8"))
        for p in ("/static/../secret.txt", "/static/..%2Fsecret.txt", "/static/%2e%2e/secret.txt", "/static/nope.js",
                  "/static/", "/static/.."):
            st, data, _, _ = self.req("GET", p)
            self.assertEqual(st, 404, p)
            self.assertNotIn(b"geheim", data)

    def test_shared_scripts_without_module_code(self):
        st, data, hd, _ = self.req("GET", "/labui.js")
        self.assertEqual(st, 200)
        self.assertGreater(len(data), 1000)
        self.assertTrue(hd["Content-Type"].startswith("text/javascript"))
        self.assertEqual(self.req("GET", "/labnope.js")[0], 404)
        self.assertEqual(self.req("GET", "/..%2Flabui.js")[0], 404)


class BodyTest(ServerCase):
    def test_json_object(self):
        self.assertEqual(self.js("POST", "/api/echo", {"a": 1}), (200, {"got": {"a": 1}}))
        st, data, _, _ = self.req("POST", "/api/echo", b"", {})
        self.assertEqual((st, json.loads(data)), (200, {"got": {}}))

    def test_not_an_object_or_not_json(self):
        for body in ("[1,2]", '"x"', "5", "{oops", "\xff"):
            st, data, _, err = self.req("POST", "/api/echo", body.encode("latin-1"))
            self.assertEqual(st, 400, body)
            self.assertIn("error", json.loads(data))
        self.assertIn("[test] POST /api/echo -> 400", err)

    def test_json_too_large_is_413_and_upload_limit_differs(self):
        st, data, _, _ = self.req("POST", "/api/echo", b'{"a":"' + b"x" * 2000 + b'"}')
        self.assertEqual(st, 413)
        st, data, _, _ = self.req("POST", "/api/upload", b"x" * 4000)
        self.assertEqual((st, json.loads(data)), (200, {"n": 4000}))
        st, data, _, _ = self.req("POST", "/api/upload", b"x" * 6000)
        self.assertEqual(st, 413)
        self.assertIn("zu gross", json.loads(data)["error"])

    def raw_request(self, header_lines, body=b""):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        s.sendall(("POST /api/upload HTTP/1.1\r\nHost: 127.0.0.1\r\n" + header_lines + "\r\n").encode() + body)
        out = b""
        try:
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                out += chunk
        except socket.timeout:
            pass
        s.close()
        return out

    def test_bad_content_length(self):
        for cl in ("-5", "abc", "1e3"):
            out = self.raw_request(f"Content-Length: {cl}\r\nConnection: close\r\n")
            self.assertTrue(out.startswith(b"HTTP/1.0 400") or out.startswith(b"HTTP/1.1 400"), (cl, out[:40]))

    def test_unread_big_body_still_gets_the_answer(self):
        # refused before the route reads the body: the 403 must arrive although 3 MB are still on the wire
        big = b"x" * (3 << 20)
        st, data, _, _ = self.req("POST", "/api/early", big, {"Content-Type": "application/octet-stream"})
        self.assertEqual(st, 403)
        st, data, _, _ = self.req("POST", "/api/early", big, {"Origin": "http://evil.example"})
        self.assertEqual(st, 403)
        self.assertIn("Herkunft", json.loads(data)["error"])


class RefusalTest(ServerCase):
    def test_foreign_origin_refused_local_accepted(self):
        for o in ("http://evil.example", "https://localhost.evil.com", "http://127.0.0.1.evil.com:80", "null"):
            self.assertEqual(self.js("POST", "/api/echo", {}, {"Origin": o})[0], 403, o)
        for o in ("http://localhost:4330", "http://127.0.0.1:5000", "https://localhost", "http://[::1]:9"):
            self.assertEqual(self.js("POST", "/api/echo", {}, {"Origin": o})[0], 200, o)
        self.assertEqual(self.js("POST", "/api/echo", {})[0], 200)               # no Origin header: allowed

    def test_foreign_host_refused_on_get_too(self):
        st, data, _, _ = self.req("GET", "/api/meta", None, {"Host": "evil.example"})
        self.assertEqual(st, 403)
        st, data, _, _ = self.req("GET", "/api/meta", None, {"Host": "rebind.evil.example:8080"})
        self.assertEqual(st, 403)
        for h in ("localhost", "localhost:4330", "127.0.0.1:1", "[::1]:80"):
            self.assertEqual(self.req("GET", "/api/meta", None, {"Host": h})[0], 200, h)

    def test_host_check_can_be_switched_off(self):
        class Open(Handler):
            check_host = False
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Open)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
            c.request("GET", "/api/meta", headers={"Host": "mypc.local"})
            self.assertEqual(c.getresponse().status, 200)
        finally:
            srv.shutdown()
            srv.server_close()


class ErrorMappingTest(ServerCase):
    def test_mapping(self):
        cases = {"/api/err/key": (404, "fehlt"), "/api/err/perm": (403, "nein"), "/api/err/value": (400, "falsch"),
                 "/api/err/custom": (422, "eigen"), "/api/err/http": (409, "da")}
        for p, (code, msg) in cases.items():
            st, data, _, err = self.req("GET", p)
            self.assertEqual((st, json.loads(data)["error"]), (code, msg), p)
            self.assertIn(f"-> {code}: {msg}", err)

    def test_500_has_traceback_on_stderr_and_type_in_message(self):
        st, data, _, err = self.req("GET", "/api/err/boom")
        self.assertEqual(st, 500)
        self.assertEqual(json.loads(data)["error"], "RuntimeError: kaputt")
        self.assertIn("Traceback", err)
        self.assertIn("RuntimeError: kaputt", err)

    def test_errors_can_be_silenced(self):
        class Quiet(Handler):
            log_errors = False
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
                c.request("GET", "/api/err/value")
                self.assertEqual(c.getresponse().status, 400)
            self.assertEqual(err.getvalue(), "")
        finally:
            srv.shutdown()
            srv.server_close()


class OpenFolderTest(ServerCase):
    def test_outside_missing_and_inside(self):
        st, d = self.js("POST", "/api/open", {"folder": str(self.root)})
        self.assertEqual((st, d["ok"]), (200, False))                           # outside the output root
        st, d = self.js("POST", "/api/open", {"folder": str(self.root / "out" / "nope")})
        self.assertFalse(d["ok"])
        st, d = self.js("POST", "/api/open", {})
        self.assertFalse(d["ok"])
        self.assertIn("error", d)

    def test_function(self):
        out = self.root / "out"
        (out / "sub").mkdir(exist_ok=True)
        self.assertFalse(S.open_folder(out, self.root))
        self.assertFalse(S.open_folder(out, out / ".." / ".."))
        self.assertFalse(S.open_folder(out, out / "missing"))
        self.assertFalse(S.open_folder(out, None))
        import os
        started = []
        had = hasattr(os, "startfile")
        os.startfile = lambda p: started.append(p)
        try:
            self.assertTrue(S.open_folder(out, out / "sub"))
            self.assertTrue(S.open_folder(out, out))
            self.assertEqual(len(started), 2)
        finally:
            if not had:
                del os.startfile


class CliTest(unittest.TestCase):
    def test_options_and_german_aliases(self):
        ap = argparse.ArgumentParser()
        S.add_cli(ap, default_port=8800, default_out="Ausgaben")
        a = ap.parse_args([])
        self.assertEqual((a.port, a.out, a.no_browser), (8800, "Ausgaben", False))
        a = ap.parse_args(["--port", "9", "--out", "x", "--no-browser"])
        self.assertEqual((a.port, a.out, a.no_browser), (9, "x", True))
        a = ap.parse_args(["--aus", "y", "--kein-browser"])
        self.assertEqual((a.out, a.no_browser), ("y", True))


if __name__ == "__main__":
    unittest.main()
