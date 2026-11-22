"""Own units of the library are known on every route of the module, also in a fresh process (no sync route ran before)."""
import json
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python")]

import labentry as LE                            # noqa: E402
import lablib                                    # noqa: E402
from labcalc import units as U                   # noqa: E402
from labproject import suite_root                # noqa: E402


class LibrarySync(unittest.TestCase):
    def setUp(self):
        from daten import server as S
        self.S = S
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(U.set_custom)
        self.addCleanup(setattr, lablib, "_synced", (None, object()))
        lib = lablib.Library.at(suite_root(Path(self.tmp.name)))
        lib.put("unit", LE.clean("unit", {"name": "Hausmass", "symbol": "Hausmass", "base": "m", "values": {"factor": [{"v": 0.25}]},
                                          "source": {"type": "misc", "title": "Hausnorm"}}))
        S.STATE = S.State(Path(self.tmp.name))
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def post(self, path, obj):
        req = urllib.request.Request(self.base + path, data=json.dumps(obj).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())

    def test_unit_dialog_knows_an_own_unit_without_a_prior_sync_route(self):
        U.set_custom()                                  # a fresh process: nothing synced yet
        lablib._synced = (None, object())
        j = self.post("/api/unit", {"unit": "Hausmass"})
        self.assertTrue(j["ok"], j)
        self.assertEqual(j["dims"], "m")

    def test_meta_reports_no_library_error(self):
        with urllib.request.urlopen(self.base + "/api/meta", timeout=60) as r:
            self.assertIsNone(json.loads(r.read())["library_error"])


if __name__ == "__main__":
    unittest.main()
