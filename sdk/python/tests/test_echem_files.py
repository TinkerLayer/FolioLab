"""EC-10 readers on synthetic files written in the export layouts of BioLogic, Gamry, CHI, PalmSens, Arbin, Neware
and NOVA: format, technique, roles and unit conversion."""
import unittest

import numpy as np

from labcalc import echem_files as R


def tri(n=40):
    e = np.r_[np.linspace(-0.2, 0.6, n), np.linspace(0.6, -0.2, n)[1:]]
    return e, 1e-5 * e                                            # A


class ReaderTest(unittest.TestCase):
    def test_biologic_cv_mpt(self):
        E, I = tri()
        hdr = ["mode", "ox/red", "time/s", "control/V", "Ewe/V", "<I>/mA", "cycle number", "(Q-Qo)/mA.h"]
        lines = ["EC-Lab ASCII FILE", "Nb header lines : 6", "", "Cyclic Voltammetry", "", "\t".join(hdr)]
        for k, (e, i) in enumerate(zip(E, I)):
            lines.append("\t".join(["2", "1", f"{0.1 * k:.3f}".replace(".", ","), f"{e:.4f}".replace(".", ","), f"{e:.4f}".replace(".", ","),
                                    f"{i * 1e3:.6e}".replace(".", ","), "1", "0,0"]))
        r = R.read("\n".join(lines) + "\n", "cv.mpt")
        a = R.arrays(r)
        self.assertEqual((r["format"], r["kind"], r["meta"]["technique"]), ("biologic_mpt", "cv", "Cyclic Voltammetry"))
        self.assertEqual(r["n"], len(E))
        np.testing.assert_allclose(a["E"], np.round(E, 4), atol=1e-9)
        np.testing.assert_allclose(a["I"], I, rtol=1e-6)               # mA → A
        self.assertEqual(r["columns"][r["roles"]["t"]]["name"], "time")

    def test_biologic_eis_mpt(self):
        f = np.logspace(5, -1, 13)
        z = 10 + 100 / (1 + 1j * 2 * np.pi * f * 100 * 1e-5)
        hdr = ["freq/Hz", "Re(Z)/Ohm", "-Im(Z)/Ohm", "|Z|/Ohm", "Phase(Z)/deg", "time/s"]
        lines = ["EC-Lab ASCII FILE", "Nb header lines : 4", "Potentio Electrochemical Impedance Spectroscopy", "\t".join(hdr)]
        lines += ["\t".join(f"{x:.6e}" for x in (ff, zz.real, -zz.imag, abs(zz), np.degrees(np.angle(zz)), k)) for k, (ff, zz) in enumerate(zip(f, z))]
        r = R.read("\n".join(lines), "eis.mpt")
        a = R.arrays(r)
        self.assertEqual(r["kind"], "eis")
        np.testing.assert_allclose(a["Zim"], z.imag, rtol=1e-6)        # −Im(Z) column turned back into Z''
        np.testing.assert_allclose(a["f"], f, rtol=1e-6)

    def test_gamry_cv_two_cycles_and_eis(self):
        E, I = tri()
        def curve(name):
            out = [f"{name}\tTABLE\t{len(E)}", "\tPt\tT\tVf\tIm\tVu\tSig\tAch\tIERange\tOver",
                   "\t#\ts\tV vs. Ref.\tA\tV\tV\tV\t#\tbits"]
            out += [f"\t{k}\t{0.05 * k:.3f}\t{e:.5f}\t{i:.6e}\t0\t{e:.5f}\t0\t5\t..........." for k, (e, i) in enumerate(zip(E, I))]
            return out
        head = ["EXPLAIN", "TAG\tCV", "TITLE\tLABEL\tCyclic Voltammetry\tTest &Identifier", "AREA\tQUANT\t0.0707\tSample &Area (cm^2)"]
        r = R.read("\n".join(head + curve("CURVE1") + curve("CURVE2")), "cv.DTA")
        a = R.arrays(r)
        self.assertEqual((r["format"], r["kind"], r["meta"]["TAG"], r["meta"]["AREA"]), ("gamry_dta", "cv", "CV", "0.0707"))
        self.assertEqual(r["n"], 2 * len(E))
        self.assertEqual(sorted(set(a["cycle"])), [1.0, 2.0])
        np.testing.assert_allclose(a["I"][:len(E)], I, rtol=1e-6)
        f = np.logspace(4, 0, 9)
        z = 5 + 50 / (1 + 1j * 2 * np.pi * f * 50 * 2e-5)
        eis = ["EXPLAIN", "TAG\tEISPOT", f"ZCURVE\tTABLE\t{len(f)}", "\tPt\tTime\tFreq\tZreal\tZimag\tZsig\tZmod\tZphz",
               "\t#\ts\tHz\tohm\tohm\tV\tohm\t°"]
        eis += [f"\t{k}\t{k}\t{ff:.6e}\t{zz.real:.6e}\t{zz.imag:.6e}\t1\t{abs(zz):.6e}\t0" for k, (ff, zz) in enumerate(zip(f, z))]
        r2 = R.read("\n".join(eis), "eis.dta")
        self.assertEqual(r2["kind"], "eis")
        np.testing.assert_allclose(R.arrays(r2)["Zim"], z.imag, rtol=1e-6)

    def test_chi_cv_and_eis(self):
        E, I = tri()
        txt = ["Nov. 5, 2026   10:00:00", "Cyclic Voltammetry", "File: test.bin", "Init E (V) = -0.2", "", "Potential/V, Current/A", ""]
        txt += [f"{e:.3f}, {i:.4e}" for e, i in zip(E, I)]
        r = R.read("\n".join(txt), "cv.txt")
        self.assertEqual((r["format"], r["kind"]), ("chi_txt", "cv"))
        self.assertEqual(r["meta"]["technique"], "Cyclic Voltammetry")
        f = np.logspace(4, 0, 9)
        txt = ["A.C. Impedance", "", "Freq/Hz, Z'/ohm, Z\"/ohm, Z/ohm, Phase/deg", ""] + [f"{ff:.4e}, {10 + ff * 0:.4e}, {-1 / ff:.4e}, 10, -5" for ff in f]
        r2 = R.read("\n".join(txt), "eis.txt")
        self.assertEqual(r2["kind"], "eis")
        np.testing.assert_allclose(R.arrays(r2)["Zim"], -1 / f, rtol=1e-3)

    def test_palmsens_csv(self):
        E, I = tri()
        txt = ["Date and time measurement:,2026-12-05 10:00:00", "V,µA"] + [f"{e:.4f},{i * 1e6:.5f}" for e, i in zip(E, I)]
        r = R.read("\n".join(txt), "cv.csv")
        self.assertEqual((r["format"], r["kind"]), ("palmsens_csv", "cv"))
        np.testing.assert_allclose(R.arrays(r)["I"], I, atol=1e-11)    # µA → A

    def cyc_rows(self):
        rows, t = [], 0.0
        for c in (1, 2):
            for ph, cur, u0, u1 in (("CC_Chg", 1.0, 3.0, 4.2), ("CC_DChg", -1.0, 4.1, 3.0)):
                for s in range(0, 3600, 60):
                    rows.append((c, ph, t, cur, u0 + (u1 - u0) * s / 3600))
                    t += 60
        return rows

    def test_arbin_csv(self):
        lines = ["Data_Point,Test_Time(s),Date_Time,Step_Time(s),Step_Index,Cycle_Index,Current(A),Voltage(V),Charge_Capacity(Ah),Discharge_Capacity(Ah)"]
        for k, (c, ph, t, cur, u) in enumerate(self.cyc_rows()):
            lines.append(f"{k + 1},{t:.1f},2026-12-05 10:00:00,{t % 3600:.1f},{1 if cur > 0 else 2},{c},{cur:.3f},{u:.4f},0,0")
        r = R.read("\n".join(lines), "run.csv")
        a = R.arrays(r)
        self.assertEqual((r["format"], r["kind"]), ("arbin_csv", "cycler"))
        self.assertEqual(r["columns"][r["roles"]["t"]]["name"], "Test_Time")
        self.assertEqual(sorted(set(a["cycle"])), [1.0, 2.0])
        from labcalc import cycler as CY
        st = CY.cycle_stats(a["t"], a["I"], a["E"], cycle=a["cycle"])
        self.assertAlmostEqual(st["cycles"][0]["Q_ch"], 1000.0, delta=1e-6)

    def test_neware_csv_hms(self):
        lines = ["Record ID;Cycle ID;Step ID;Step Type;Time;Total Time;Current(mA);Voltage(V);Capacity(mAh)"]
        for k, (c, ph, t, cur, u) in enumerate(self.cyc_rows()):
            h, m, s = int(t // 3600), int(t % 3600 // 60), int(t % 60)
            lines.append(f"{k + 1};{c};1;{ph};00:{int(t % 3600 // 60):02d}:00;{h}:{m:02d}:{s:02d};{cur * 1000:.1f};{u:.4f};0")
        r = R.read("\n".join(lines), "neware.csv")
        a = R.arrays(r)
        self.assertEqual((r["format"], r["kind"]), ("neware_csv", "cycler"))
        self.assertEqual(r["columns"][r["roles"]["t"]]["name"], "Total Time")   # not the step time
        self.assertEqual(a["t"][61], 3660.0)
        self.assertEqual(a["I"][0], 1.0)                                         # mA → A

    def test_nova_and_errors(self):
        lines = ["Potential applied (V)\tTime (s)\tWE(1).Current (A)\tWE(1).Potential (V)"]
        E = np.linspace(-0.5, 0.5, 30)
        lines += [f"{e:.4f}\t{k:.1f}\t{1e-6 * np.sinh(e / 0.05):.4e}\t{e:.4f}" for k, e in enumerate(E)]
        r = R.read("\n".join(lines), "pdp.txt")
        self.assertEqual((r["format"], r["kind"]), ("nova_txt", "lsv"))
        self.assertEqual(r["roles"]["E"], 3)                           # WE(1).Potential, not the applied potential
        with self.assertRaises(R.EchemFileError):
            R.read("just some words\nno numbers here\n", "x.txt")
        with self.assertRaises(R.EchemFileError):
            R.read("EXPLAIN\nTAG\tCV\n", "x.DTA")


if __name__ == "__main__":
    unittest.main()
