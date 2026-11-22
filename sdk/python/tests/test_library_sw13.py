"""Library fixes: round trips that keep value metadata, import that recognises existing entries, backups, device import,
trigonal cells, nu = 0.5, the combined uncertainty of a device, laminate ply fields and the value kind of own materials."""
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import labassist as A                          # noqa: E402
import labentry as LE                          # noqa: E402
import lablib as LB                            # noqa: E402
import labunc                                  # noqa: E402
from labcalc import materials as MT            # noqa: E402
from labcalc import uncertainty as UN          # noqa: E402
from labcalc import units as U                 # noqa: E402

CRC = {"type": "book", "title": "CRC Handbook of Chemistry and Physics", "year": "2020"}
N_A = 6.02214076e23


class _Envs:
    def __init__(self, root):
        self.suite = type("S", (), {"root": Path(root)})()

    def ensure(self):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(U.set_custom)
        self.addCleanup(UN.set_own_instruments, [])
        self.addCleanup(MT.set_user_materials, [])
        self.addCleanup(setattr, LB, "_synced", (None, object()))
        self.lib = LB.Library.at(self.tmp.name)
        self.envs = _Envs(self.tmp.name)


class RoundTrip(Base):
    """B1: opening and saving an entry unchanged must give the same values back."""

    def test_substance_rows_keep_phase_estimate_method_and_row_source(self):
        raw = {"name": "Testsalz", "formula": "NaCl", "values": {
            "dfH": [{"v": -411.1, "u": "kJ/mol", "phase": "cr", "source": CRC},
                    {"v": -407.3, "u": "kJ/mol", "phase": "aq", "source": CRC, "date": "2020"}],
            "bp": [{"v": 1413, "u": "°C", "est": True, "method": "Joback", "src": "own"}]}}
        first = LE.clean("substance", raw)
        again = LE.clean("substance", LE.for_form(first))              # the form sends back what it was given
        self.assertEqual(again["values"], first["values"])
        self.assertEqual(again["values"]["dfH"][1]["phase"], "aq")
        self.assertTrue(again["values"]["bp"][0]["est"])
        self.assertEqual(again["values"]["bp"][0]["method"], "Joback")
        self.assertEqual(again["values"]["dfH"][1]["source"]["title"], CRC["title"])

    def test_unknown_fields_of_a_stored_entry_survive_a_save(self):
        stored = {"id": "x1", "ltype": "material", "name": "Alt", "from_newer_version": {"a": 1}, "description": "weg"}
        out = LE.carry_unknown("material", stored, LE.clean("material", {"id": "x1", "name": "Alt"}))
        self.assertEqual(out["from_newer_version"], {"a": 1})
        self.assertNotIn("description", out)                           # a cleared description stays cleared


class ImportMatching(Base):
    """B2: importing the same file twice must not double the library."""

    def put(self, ltype, raw):
        return self.lib.put(ltype, LE.clean(ltype, raw))

    def check(self, x):
        return {**LE.clean(x["ltype"], x), "ltype": x["ltype"]}

    def setUp(self):
        super().setUp()
        self.put("constant", {"name": "Hauskonstante", "sym": "k_h", "unit": "J/K", "values": {"value": [{"v": 2.5}]}})
        self.put("equation", {"name": "Gl", "expr": "y = 2*x", "modules": ["tga"]})
        self.put("material", {"name": "Alu X", "designation": "EN AW-6061", "condition": "T6",
                              "values": {"E": [{"v": 69, "u": "GPa"}]}})
        self.file = self.lib.export()

    def count(self):
        return len(self.lib.items())

    def test_second_import_adds_nothing(self):
        self.assertEqual(self.lib.import_(self.file, validate=self.check, on_conflict="skip"), 0)
        self.assertEqual(self.count(), 3)
        self.assertEqual(self.lib.last_import["unchanged"], 3)
        plan = self.lib.plan_import(self.file, validate=self.check)
        self.assertEqual(plan["counts"], {"new": 0, "same": 3, "conflict": 0})

    def test_export_to_a_second_library_and_back(self):
        other = LB.Library.at(tempfile.mkdtemp(dir=self.tmp.name))
        self.assertEqual(other.import_(self.file, validate=self.check, on_conflict="skip"), 3)
        self.assertEqual(other.import_(self.file, validate=self.check, on_conflict="skip"), 0)
        self.assertEqual(len(other.items()), 3)

    def test_same_item_under_a_new_id_is_recognised_by_its_fields(self):
        rows = json.loads(json.dumps(self.file["items"]))
        for r in rows:
            r["id"] = "other-" + r["id"]
        plan = self.lib.plan_import(rows, validate=self.check)
        self.assertEqual(plan["counts"]["new"], 0)
        self.assertTrue(all(r["match"]["by"] == "name" for r in plan["rows"]))

    def changed_file(self):
        rows = json.loads(json.dumps(self.file["items"]))
        for r in rows:
            if r["ltype"] == "constant":
                r["values"]["value"][0]["v"] = 3.5
            if r["ltype"] == "equation":
                r["expr"] = "3*x"
        return rows

    def test_conflict_choices(self):
        rows = self.changed_file()
        self.assertEqual(self.lib.plan_import(rows, validate=self.check)["counts"], {"new": 0, "same": 1, "conflict": 2})
        # skip keeps the library's entry
        self.assertEqual(self.lib.import_(rows, validate=self.check, on_conflict="skip"), 0)
        self.assertEqual(self.lib.items("constant")[0]["values"]["value"][0]["v"], 2.5)
        self.assertEqual(len(self.lib.last_import["skipped"]), 2)
        # update overwrites in place, same id
        cid = self.lib.items("constant")[0]["id"]
        self.assertEqual(self.lib.import_(rows, validate=self.check, on_conflict="update"), 2)
        self.assertEqual(self.count(), 3)
        self.assertEqual(self.lib.get(cid)["values"]["value"][0]["v"], 3.5)
        self.assertTrue(self.lib.backups())                              # the overwrite made a backup first

    def test_keep_both_but_never_two_equations_with_one_symbol(self):
        rows = self.changed_file()
        n = self.lib.import_(rows, validate=self.check, on_conflict="both")
        self.assertEqual(n, 1)                                          # the constant; the equation clashes on y in tga
        self.assertEqual(len(self.lib.items("constant")), 2)
        self.assertEqual(len(self.lib.items("equation")), 1)
        self.assertEqual(self.lib.last_import["kept_both"], 1)
        self.assertEqual(len(self.lib.last_import["skipped"]), 1)

    def test_default_behaviour_is_unchanged_for_old_callers(self):
        self.assertEqual(self.lib.import_(self.file, validate=self.check), 3)
        self.assertEqual(self.count(), 6)

    def test_devices_with_the_same_name_but_another_serial_are_two_devices(self):
        a = LE.clean("device", {"name": "Waage", "unit": "g", "serial": "A1", "values": {"res": [{"v": 0.01}]}})
        b = LE.clean("device", {"name": "Waage", "unit": "g", "serial": "B2", "values": {"res": [{"v": 0.01}]}})
        self.lib.put("device", a)
        plan = self.lib.plan_import([{**b, "ltype": "device"}], validate=self.check)
        self.assertEqual(plan["counts"]["new"], 1)


class Backups(Base):
    def test_delete_makes_a_backup_and_restore_brings_it_back(self):
        a = self.lib.put("constant", LE.clean("constant", {"name": "A", "sym": "k_a", "unit": "J/K", "values": {"value": [{"v": 1}]}}))
        self.assertEqual(self.lib.backups(), [])                          # a new entry loses nothing
        self.lib.delete(a["id"])
        names = [b["name"] for b in self.lib.backups()]
        self.assertEqual(len(names), 1)
        self.assertEqual(self.lib.items("constant"), [])
        self.assertEqual(self.lib.restore(names[0]), 1)
        self.assertEqual([x["name"] for x in self.lib.items("constant")], ["A"])

    def test_a_burst_of_changes_shares_one_backup(self):
        ids = [self.lib.put("constant", LE.clean("constant", {"name": f"K{i}", "sym": f"k_{i}", "unit": "J/K",
                                                                "values": {"value": [{"v": i + 1}]}}))["id"] for i in range(4)]
        for i in ids:
            self.lib.delete(i)
        self.assertEqual(len(self.lib.backups()), 1)
        self.lib.restore(self.lib.backups()[0]["name"])
        self.assertEqual(len(self.lib.items("constant")), 4)             # the one copy is the state before the burst

    def test_unreadable_file_offers_the_backup_and_restore_keeps_the_broken_file(self):
        a = self.lib.put("constant", LE.clean("constant", {"name": "A", "sym": "k_a", "unit": "J/K", "values": {"value": [{"v": 1}]}}))
        self.lib.delete(a["id"])
        self.lib.put("constant", LE.clean("constant", {"name": "B", "sym": "k_b", "unit": "J/K", "values": {"value": [{"v": 2}]}}))
        Path(self.lib.path).write_text("{ kaputt", encoding="utf-8")
        self.lib._cache = self.lib._stamp = None
        with self.assertRaises(LB.LibraryError) as cm:
            self.lib.items()
        self.assertIn("Sicherung", str(cm.exception))
        self.lib.restore(self.lib.backups()[0]["name"])
        self.assertTrue(list(Path(self.tmp.name).glob("bibliothek.json.corrupt-*")))
        self.assertIsInstance(self.lib.items(), list)

    def test_retention_keeps_recent_copies_and_one_per_day(self):
        folder = Path(self.tmp.name) / LB.BACKUP_DIR
        folder.mkdir()
        for day in range(1, 31):                                          # 30 days, 3 copies each
            for hh in (8, 12, 18):
                (folder / f"bibliothek-202610{day:02d}-{hh:02d}0000.json").write_text(json.dumps({"items": []}), encoding="utf-8")
        self.lib._prune_backups()
        left = self.lib.backups()
        days = {b["time"][:10] for b in left}
        self.assertLessEqual(len(left), LB.BACKUP_KEEP_RECENT + LB.BACKUP_KEEP_DAYS)
        self.assertGreaterEqual(len(left), LB.BACKUP_KEEP_RECENT)
        self.assertIn("2026-10-30", days)
        self.assertNotIn("2026-10-01", days)                              # older than the retention window
        self.assertEqual(left[0]["time"], "2026-10-30 18:00:00")          # the newest is never dropped

    def test_restore_refuses_a_path(self):
        with self.assertRaises(LB.LibraryError):
            self.lib.restore("../bibliothek.json")


class DeviceImport(Base):
    """B3: a library device exported in the uncertainty window and imported again keeps all its fields."""

    def device(self):
        return self.lib.put("device", LE.clean("device", {
            "name": "Kraftaufnehmer 5 kN", "category": "force", "unit": "N", "manufacturer": "Hersteller AG", "model": "KA-5",
            "serial": "SN-0815", "cert": "K-2025-7", "cal_date": "2025-06-30", "cal_months": "12",
            "values": {"res": [{"v": 0.1}], "mpe": [{"v": 0.5}], "cap": [{"v": 5000}]}}))

    def test_export_delete_import_keeps_everything(self):
        d = self.device()
        exp = labunc.route(self.envs, "own_export", {})
        self.lib.delete(d["id"])
        r = labunc.route(self.envs, "own_import", {"data": exp})
        self.assertEqual(r["imported"], 1)
        got = labunc.route(self.envs, "devices", {})["items"]
        self.assertEqual(len(got), 1)
        x = self.lib.items("device")[0]
        for k in ("manufacturer", "model", "serial", "cert", "cal_date", "cal_months", "category"):
            self.assertEqual(x[k], d[k], k)
        self.assertEqual(x["values"]["mpe"][0]["v"], 0.5)
        self.assertEqual(x["values"]["cap"][0]["v"], 5000)

    def test_replace_does_not_strip_the_library_fields(self):
        self.device()
        exp = labunc.route(self.envs, "own_export", {})
        labunc.route(self.envs, "own_import", {"data": exp, "replace": True})
        x = self.lib.items("device")[0]
        self.assertEqual((x["manufacturer"], x["model"], x["serial"], x["cal_date"]),
                         ("Hersteller AG", "KA-5", "SN-0815", "2025-06-30"))

    def test_merge_twice_does_not_duplicate(self):
        self.device()
        exp = labunc.route(self.envs, "own_export", {})
        r = labunc.route(self.envs, "own_import", {"data": exp})
        self.assertEqual((r["imported"], r["unchanged"]), (0, 1))
        self.assertEqual(len(self.lib.items("device")), 1)

    def test_old_messmittel_file_is_still_read(self):
        old = {"items": [{"id": "m1", "name": "Alt", "group": "own", "unit": "mm", "calibrated": "2024-03-01",
                          "parts": [{"label": "Auflösung", "a": "0.005", "dist": "rect"}], "params": []}]}
        r = labunc.route(self.envs, "own_import", {"data": old})
        self.assertEqual(r["imported"], 1)
        x = self.lib.items("device")[0]
        self.assertEqual((x["name"], x["cal_date"]), ("Alt", "2024-03-01"))
        self.assertEqual(len(x["parts"]), 1)


class Trigonal(unittest.TestCase):
    def test_corundum_in_hexagonal_axes(self):
        r = A.assist("phase", {"a": {"v": 0.4759, "u": "nm"}, "c": {"v": 1.2991, "u": "nm"}, "Z": 6, "M": 101.96},
                     {"system": "trigonal"})
        self.assertEqual(r["errors"], {})
        self.assertEqual((r["derived"]["gamma"]["v"], r["derived"]["alpha"]["v"]), (120.0, 90.0))
        v = math.sqrt(3) / 2 * 0.4759 ** 2 * 1.2991                      # hexagonal cell volume, independent of the code
        self.assertAlmostEqual(r["derived"]["V"]["v"], v, places=6)
        self.assertAlmostEqual(r["derived"]["rho_x"]["v"], 6 * 101.96 / (N_A * v * 1e-21), places=4)
        self.assertAlmostEqual(r["derived"]["rho_x"]["v"], 3.99, delta=0.01)    # literature value of corundum

    def test_rhombohedral_axes_still_work_and_agree_with_the_hexagonal_cell(self):
        r = A.assist("phase", {"a": {"v": 0.5128, "u": "nm"}, "alpha": {"v": 55.28, "u": "°"}, "Z": 2, "M": 101.96},
                     {"system": "trigonal"})
        self.assertEqual(r["errors"], {})
        d = r["derived"]
        self.assertEqual((d["b"]["v"], d["c"]["v"], d["beta"]["v"], d["gamma"]["v"]), (0.5128, 0.5128, 55.28, 55.28))
        self.assertAlmostEqual(3 * d["V"]["v"], math.sqrt(3) / 2 * 0.4759 ** 2 * 1.2991, delta=0.001)

    def test_a_wrong_angle_is_still_refused(self):
        r = A.assist("phase", {"a": 0.4759, "c": 1.2991, "gamma": 90}, {"system": "trigonal"})
        self.assertIn("gamma", r["errors"])

    def test_saved_phase_is_usable_by_the_x_ray_tools(self):
        it = LE.clean("phase", {"name": "Korund", "formula": "Al2O3", "system": "trigonal", "spacegroup": "R-3c",
                                "atoms": "Al 0 0 0.3523\nO 0.3064 0 0.25",
                                "values": {"a": [{"v": 0.4759, "u": "nm"}], "c": [{"v": 1.2991, "u": "nm"}]}})
        it["id"] = "k1"
        ph = LE.phase_record(it)
        self.assertEqual(ph["system"], "trigonal")
        self.assertEqual(ph["centring"], "R")
        self.assertAlmostEqual(ph["cell"]["c"], 12.991)


class Poisson(unittest.TestCase):
    def test_incompressible_material_can_be_saved(self):
        it = LE.clean("material", {"name": "Gummi", "values": {"E": [{"v": 0.01, "u": "GPa"}], "nu": [{"v": "0,5"}]}})
        self.assertEqual(it["values"]["nu"][0]["v"], 0.5)
        self.assertAlmostEqual(it["derived"]["G"]["v"], 0.01 / 3)         # G = E/(2(1+0.5)) = E/3
        self.assertNotIn("K", it["derived"])                              # K is infinite

    def test_outside_the_range_is_refused(self):
        for nu in (0.51, -1, -1.5):
            with self.assertRaises(LE.EntryError, msg=str(nu)):
                LE.clean("material", {"name": "x", "values": {"nu": [{"v": nu}]}})


class DeviceCombinedUncertainty(unittest.TestCase):
    def test_u_c_is_the_gum_root_sum_of_squares(self):
        r = A.assist("device", {"res": 0.1, "mpe": 0.2, "U_cal": 0.5, "k_cal": 2})
        u = [0.1 / (2 * math.sqrt(3)), 0.2 / math.sqrt(3), 0.5 / 2]       # rectangular d/(2 sqrt 3), a/sqrt 3, U/k
        self.assertAlmostEqual(r["derived"]["u_c"]["v"], math.sqrt(sum(x * x for x in u)), places=12)
        self.assertEqual(r["notes"], [])

    def test_percent_of_reading_is_left_out_and_said_so(self):
        vals = {"res": 0.1, "mpe": 0.2, "rel_pct": 0.5}
        r = A.assist("device", vals)
        uc = r["derived"]["u_c"]["v"]
        self.assertIn("ohne", r["derived"]["u_c"]["formula"])
        self.assertTrue(any("Messwert" in n["de"] and "reading" in n["en"] for n in r["notes"]))
        # the uncertainty window adds the reading-dependent term: u(x)^2 = u_c^2 + (p/100 * x / sqrt 3)^2
        x = 80.0
        snap = {"name": "d", "unit": "mm", "parts": A.device_parts(vals, "mm"), "params": []}
        got = math.sqrt(sum(p["u"] ** 2 for p in UN.instrument_parts("own", x, "mm", None, "de", snap)))
        self.assertAlmostEqual(got, math.sqrt(uc ** 2 + (0.5 / 100 * x / math.sqrt(3)) ** 2), places=9)


class PlyFieldsAndValueKind(Base):
    def test_ply_values_are_kept_and_reach_the_material_core(self):
        raw = {"name": "UD CFK Test", "family": "verbund", "value_type": "min", "values": {
            "E1": [{"v": 135, "u": "GPa"}], "E2": [{"v": 10, "u": "GPa"}], "G12": [{"v": 5, "u": "GPa"}],
            "nu12": [{"v": 0.3}], "Xt": [{"v": 1500, "u": "MPa"}], "Xc": [{"v": 1200, "u": "MPa"}],
            "Yt": [{"v": 50, "u": "MPa"}], "Yc": [{"v": 250, "u": "MPa"}], "S12": [{"v": 70, "u": "MPa"}]}}
        it = LE.clean("material", raw)
        for k in ("E1", "E2", "G12", "nu12", "Xt", "Xc", "Yt", "Yc", "S12"):
            self.assertIn(k, it["values"], k)
        self.assertEqual(LE.clean("material", LE.for_form(it))["values"], it["values"])
        self.assertEqual(it["value_type"], "min")
        with self.assertRaises(LE.EntryError):                            # a unit of the wrong kind is still refused
            LE.clean("material", {"name": "x", "values": {"Xt": [{"v": 5, "u": "GPa/kg"}]}})

    def test_value_kind_reaches_the_material_core(self):
        for kind, art in (("min", "min"), ("max", "max"), ("typ", "typ"), ("mean", "mitte")):
            it = LE.clean("material", {"id": "m" + kind, "name": "Mat " + kind, "value_type": kind,
                                       "values": {"Rm": [{"v": 400, "u": "MPa"}]}})
            MT.set_user_materials([it])
            self.assertEqual(MT.value("Mat " + kind, "Rm")["art"], art, kind)

    def test_english_value_kind_name_is_normalised(self):
        self.assertEqual(LE.clean("material", {"name": "x", "value_type": "Typical"})["value_type"], "typ")


if __name__ == "__main__":
    unittest.main()
