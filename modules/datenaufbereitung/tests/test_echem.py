"""EC-10: electrochemistry exports in the Datenaufbereitung, on synthetic files written in the EC-Lab, Gamry, NOVA and
CHI layouts: the first guess gives potential, current, time, frequency and impedance their symbol, quantity kind and
unit, takes the controlled quantity as x and groups by cycle; the dataset checks with labdataset."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from daten import readers as R  # noqa: E402
from daten import recipe as RC  # noqa: E402


def tri(n=30):
    e = np.r_[np.linspace(-0.2, 0.6, n), np.linspace(0.6, -0.2, n)[1:]]
    return e, 1e-5 * e


def mpt_cv() -> bytes:
    E, I = tri()
    hdr = ["mode", "time/s", "Ewe/V", "<I>/mA", "cycle number"]
    lines = ["EC-Lab ASCII FILE", "Nb header lines : 5", "", "Cyclic Voltammetry", "\t".join(hdr)]
    for k, (e, i) in enumerate(zip(E, I)):
        lines.append("\t".join(["2", f"{0.1 * k:.3f}".replace(".", ","), f"{e:.4f}".replace(".", ","),
                                f"{i * 1e3:.6e}".replace(".", ","), "1" if k < len(E) // 2 else "2"]))
    return ("\n".join(lines) + "\n").encode("cp1252")


def dta_cv() -> bytes:
    E, I = tri()

    def curve(name):
        out = [f"{name}\tTABLE\t{len(E)}", "\tPt\tT\tVf\tIm\tOver", "\t#\ts\tV vs. Ref.\tA\tbits"]
        out += [f"\t{k}\t{0.05 * k:.3f}\t{e:.5f}\t{i:.6e}\t..........." for k, (e, i) in enumerate(zip(E, I))]
        return out
    head = ["EXPLAIN", "TAG\tCV", "TITLE\tLABEL\tCyclic Voltammetry\tTest &Identifier"]
    return "\n".join(head + curve("CURVE1") + curve("CURVE2")).encode("utf-8")


def eis_csv() -> bytes:
    f = np.logspace(4, 0, 9)
    z = 5 + 50 / (1 + 1j * 2 * np.pi * f * 50 * 2e-5)
    rows = ["Freq/Hz,Z'/ohm,-Z''/ohm"] + [f"{ff:.6e},{zz.real:.6e},{-zz.imag:.6e}" for ff, zz in zip(f, z)]
    return "\n".join(rows).encode("utf-8")


def nova_ca() -> bytes:
    rows = ["Time (s);WE(1).Potential (V);WE(1).Current (A)"]
    rows += [f"{0.5 * k:.1f};0,4000;{1e-4 / np.sqrt(0.5 * k + 0.5):.5e}".replace(".", ",") for k in range(40)]
    return "\n".join(rows).encode("utf-8")


def cols(tbl):
    return {c["name"]: c for c in tbl["columns"]}


class EchemImport(unittest.TestCase):
    def test_accepts_instrument_files(self):
        self.assertIn(".mpt", R.ACCEPT)
        self.assertIn(".dta", R.ACCEPT)
        self.assertFalse(R.is_text_file("cv.mpt"))

    def test_ec_lab_cv(self):
        sh = R.load_bytes(mpt_cv(), "cv.mpt")[0]
        self.assertEqual(sh.meta["echem"]["kind"], "cv")
        self.assertEqual(sh.meta["echem"]["technique"], "Cyclic Voltammetry")
        steps = RC.guess(sh)
        ec = RC.echem_of(sh, steps)
        self.assertEqual(ec["kind"], "cv")
        t = RC.extract(sh, steps)
        c = cols(t)
        self.assertEqual((c["Ewe"]["role"], c["Ewe"]["symbol"], c["Ewe"]["kind"], c["Ewe"]["unit"]), ("x", "E", "voltage", "V"))
        self.assertEqual((c["<I>"]["role"], c["<I>"]["symbol"], c["<I>"]["kind"], c["<I>"]["unit"]), ("y", "I", "current", "A"))
        self.assertEqual((c["time"]["role"], c["time"]["kind"]), ("y", "time"))
        self.assertEqual(c["cycle number"]["role"], "group")
        E, I = tri()
        np.testing.assert_allclose(c["<I>"]["values"], I, rtol=1e-5)          # mA in the file → A
        ds = RC.to_dataset(t, "CV", [{"name": "cv.mpt", "sha256": "0" * 64}], steps, "test")
        self.assertEqual({x["key"]: x.get("kind") for x in ds.header["columns"]}["Ewe"], "voltage")

    def test_gamry_two_curves(self):
        sh = R.load_bytes(dta_cv(), "cv.DTA")[0]
        self.assertEqual((sh.meta["echem"]["format"], sh.meta["echem"]["technique"]), ("gamry_dta", "CV"))
        t = RC.extract(sh, RC.guess(sh))
        c = cols(t)
        self.assertEqual((c["Vf"]["role"], c["Vf"]["symbol"], c["Vf"]["unit"]), ("x", "E", "V"))
        self.assertEqual(c["cycle"]["role"], "group")
        self.assertEqual(sorted(set(np.asarray(c["cycle"]["values"], float).tolist())), [1.0, 2.0])
        self.assertEqual(len(c["Im"]["values"]), 2 * len(tri()[0]))

    def test_impedance_table(self):
        sh = R.load_bytes(eis_csv(), "eis.csv")[0]
        steps = RC.guess(sh)
        t = RC.extract(sh, steps)
        c = cols(t)
        self.assertEqual((c["Freq"]["role"], c["Freq"]["kind"]), ("x", "frequency"))
        self.assertEqual((c["Z'"]["symbol"], c["Z'"]["unit"], c["Z'"]["kind"]), ("Z_re", "Ω", "resistance"))
        self.assertEqual((c["-Z''"]["symbol"], c["-Z''"]["unit"]), ("-Z_im", "Ω"))
        self.assertTrue((np.asarray(c["-Z''"]["values"]) > 0).all())           # values as in the file, sign in the symbol
        self.assertEqual(RC.echem_of(sh, steps)["kind"], "eis")

    def test_nova_chronoamperometry_takes_time_as_x(self):
        sh = R.load_bytes(nova_ca(), "ca.txt")[0]
        steps = RC.guess(sh)
        self.assertEqual(RC.echem_of(sh, steps)["kind"], "ca")
        c = cols(RC.extract(sh, steps))
        self.assertEqual((c["Time"]["role"], c["Time"]["symbol"]), ("x", "t"))
        self.assertEqual((c["WE(1).Potential"]["role"], c["WE(1).Current"]["kind"]), ("y", "current"))

    def test_nova_open_circuit_record(self):
        rows = ["Time (s);WE(1).Potential (V);Index"] + [f"{k};{-0.3 + 1e-4 * k:.5f};{k + 1}".replace(".", ",") for k in range(30)]
        sh = R.load_bytes("\n".join(rows).encode("utf-8"), "ocp.txt")[0]
        steps = RC.guess(sh)
        self.assertEqual(RC.echem_of(sh, steps)["kind"], "ocp")
        c = cols(RC.extract(sh, steps))
        self.assertEqual((c["Time"]["role"], c["WE(1).Potential"]["symbol"], c["WE(1).Potential"]["kind"]), ("x", "E", "voltage"))
        self.assertIsNone(c["Index"].get("symbol"))                          # other columns as the first guess gave them

    def test_other_tables_unchanged(self):
        txt = "t;T;c\n;°C;mg/L\n0;25;1,5\n5;25;1,4\n10;25;1,3\n"
        sh = R.load_bytes(txt.encode("utf-8"), "x.csv")[0]
        steps = RC.guess(sh)
        self.assertIsNone(RC.echem_of(sh, steps))
        self.assertFalse(any(s["op"] == "colprop" for s in steps))
        txt = "time;U\n0;1,0\n1;1,1\n2;1,2\n"                             # a voltage over time without current: not taken
        sh = R.load_bytes(txt.encode("utf-8"), "u.csv")[0]
        self.assertIsNone(RC.echem_of(sh, RC.guess(sh)))

    def test_broken_instrument_file(self):
        with self.assertRaises(R.ReadError):
            R.load_bytes(b"EC-Lab ASCII FILE\nno header count\n", "x.mpt")


class EchemServer(unittest.TestCase):
    def test_load_and_guess_say_what_was_recognised(self):
        import json
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        from tempfile import TemporaryDirectory
        from daten import server as S
        with TemporaryDirectory() as tmp:
            old = S.STATE
            S.STATE = S.State(Path(tmp))
            srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                def post(path, raw):
                    req = urllib.request.Request(base + path, data=raw, method="POST", headers={"Content-Type": "application/json"})
                    with urllib.request.urlopen(req, timeout=60) as r:
                        return json.loads(r.read())
                j = post("/api/load?name=cv.mpt", mpt_cv())
                fid = j["files"][0]["id"]
                g = post("/api/recipe/guess", json.dumps({"id": fid, "sheet": 0}).encode())
                self.assertEqual(g["echem"]["kind"], "cv")
                self.assertEqual(g["echem"]["technique"], "Cyclic Voltammetry")
                self.assertEqual(g["echem"]["text"], ["Zyklovoltammetrie", "cyclic voltammetry"])
                self.assertEqual(g["echem"]["n"], 4)
                self.assertTrue(any(s["op"] == "colprop" and s.get("symbol") == "E" for s in g["steps"]))
                self.assertEqual(len(g["describe"]), len(g["steps"]))
            finally:
                srv.shutdown()
                srv.server_close()
                S.STATE = old


if __name__ == "__main__":
    unittest.main()
