"""Ausgabe der Kennwerte nach ISO 6892-1 (je Messung) und der Serienstatistik (CSV und Mappe, Werte aus der App)."""
from __future__ import annotations

from pathlib import Path

from .. import iso6892
from ..analyse import Result


def _write(path: Path, lines: list[str]) -> None:
    """UTF-8 mit BOM, CRLF (newline="" verhindert ein zweites CR unter Windows)."""
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        fh.write("\r\n".join(lines) + "\r\n")


def _fmt(v, nd) -> str:
    if v is None:
        return ""
    return f"{v:.{nd}f}".replace(".", ",")


def iso_rows(r: Result) -> list[list]:
    """[Kennwert, Wert, Einheit, Hinweis] der Auswertung; dehnungsbasierte Werte tragen "scheinbar", wenn der Weg nicht an
    der Probe gemessen wurde. Nur Kennwerte, die es gibt."""
    kv = r.kv
    app = "" if r.config.displacement_source == "probe" else "scheinbar (Weg nicht an der Probe gemessen)"
    out = []

    def add(name, v, unit, nd, note=""):
        if v is not None:
            out.append([name, v, unit, nd, note])

    rp, rt, yp, nv, tm = kv.get("Rp02"), kv.get("Rt05"), kv.get("ReH_ReL"), kv.get("n_value"), kv.get("true_max")
    add("Rm", kv.get("Rm"), "MPa", 1)
    if rp:
        add(f"Dehngrenze Rp{rp['pct']:g}".replace(".", ","), rp["y"], "MPa", 1, app)
    if rt:
        add(f"Rt bei {rt['strain'] * 100:g} % Gesamtdehnung".replace(".", ","), rt["y"], "MPa", 1, app)
    if yp:
        add("ReH (obere Streckgrenze)", yp["ReH"], "MPa", 1, app)
        add("ReL (untere Streckgrenze)", yp["ReL"], "MPa", 1, app)
    add("E", r.e_schein_gpa, "GPa", 2, app)
    for key, name in (("Agt_pct", "Agt"), ("Ag_pct", "Ag"), ("At_pct", "At"), ("A_pct", "A")):
        add(name, kv.get(key), "%", 3, app)
    add("A aus Lu (von Hand gemessen)", kv.get("A_lu_pct"), "%", 2)
    add("Z (Brucheinschnürung)", kv.get("Z_pct"), "%", 2)
    add("Su (Querschnitt nach dem Bruch)", kv.get("Su_mm2"), "mm²", 4)
    if nv:
        add("n (Verfestigungsexponent)", nv["n"], "", 4, f"wahre plastische Dehnung {nv['lo_pct']:g} bis {nv['hi_pct']:.3g} %, R² = {nv['r2']:.4f}; " + app)
    rv = kv.get("r_value")
    if rv:
        how = "Dicke gemessen" if rv["method"] == "thickness" else "Dickendehnung aus der Volumenkonstanz"
        el = f"; Dehnung bei der Messung {rv['elong_pct']:.1f} %".replace(".", ",") if rv.get("elong_pct") is not None else ""
        add("r-Wert (plastisches Dehnungsverhältnis)", rv["r"], "", 3, f"{how}{el}; Definition nach ISO 10113, nicht am Original geprüft")
    if tm:
        add("wahre Spannung bei Fmax", tm["stress"], "MPa", 1, "nur bis Höchstkraft gültig")
        add("wahre Dehnung bei Fmax", tm["strain"] * 100, "%", 3, "nur bis Höchstkraft gültig")
    return out


def true_curve_data(r: Result):
    """(wahre Dehnung [%], wahre Spannung [MPa], technische Dehnung [%], technische Spannung [MPa]) bis zur Höchstkraft als
    Arrays, oder None, wenn die Auswertung keine wahre Kurve hat (keine Dehnung, kein A0, Kraftauswertung)."""
    if not r.true or r.strain is None:
        return None
    import numpy as np
    n = len(r.true["stress"])
    return (np.asarray(r.true["strain"]) * 100.0, np.asarray(r.true["stress"]),
            np.asarray(r.strain[:n], dtype=float) * 100.0, np.asarray(r.y[:n], dtype=float))


def write_true_csv(r: Result, folder: Path) -> Path | None:
    """<Name>_wahre_Kurve.csv: wahre und technische Werte je Messpunkt bis Fmax (Semikolon, Dezimalkomma, BOM)."""
    d = true_curve_data(r)
    if d is None:
        return None
    path = folder / f"{r.name}_wahre_Kurve.csv"
    lines = ["Dehnung technisch [%];Spannung technisch [MPa];wahre Dehnung [%];wahre Spannung [MPa]"]
    for et, st, e, s in zip(d[0], d[1], d[2], d[3]):
        lines.append(";".join(_fmt(float(v), 5) if v == v else "" for v in (e, s, et, st)))
    lines += ["", "Wahre Spannung = σ·(1 + ε), wahre Dehnung = ln(1 + ε); nur bis zur Höchstkraft gültig (gleichmässige Dehnung)."]
    _write(path, lines)
    return path


def add_true_sheet(wb, r: Result) -> None:
    """Blatt "Wahre Kurve" mit den Werten bis Fmax (keine Formeln); nichts, wenn es keine wahre Kurve gibt."""
    from openpyxl.styles import Font
    d = true_curve_data(r)
    if d is None:
        return
    ws = wb.create_sheet("Wahre Kurve")
    for i, h in enumerate(["Dehnung technisch [%]", "Spannung technisch [MPa]", "wahre Dehnung [%]", "wahre Spannung [MPa]"], 1):
        ws.cell(1, i, h).font = Font(bold=True)
        ws.column_dimensions[chr(64 + i)].width = 26
    for k, (et, st, e, s) in enumerate(zip(d[0], d[1], d[2], d[3]), 2):
        for i, v in enumerate((e, s, et, st), 1):
            if v == v:
                ws.cell(k, i, float(v))
    ws.cell(len(d[0]) + 3, 1, "σ_wahr = σ·(1 + ε), ε_wahr = ln(1 + ε); nur bis zur Höchstkraft gültig. Werte aus der App (keine Formeln).").font = Font(italic=True, color="666666")


def write_iso_csv(r: Result, folder: Path) -> Path:
    path = folder / f"{r.name}_ISO6892.csv"
    lines = ["Kennwert;Wert;Einheit;Hinweis"]
    for name, v, unit, nd, note in iso_rows(r):
        lines.append(";".join([name, _fmt(v, nd), unit, note.replace(";", ",")]))
    lines += ["", "Verfahren nach ISO 6892-1:2019 (ISO 10275 für n); Angaben nicht am Original geprüft."]
    _write(path, lines)
    return path


def add_iso_sheet(wb, r: Result) -> None:
    """Blatt "ISO 6892-1" mit den Kennwerten als Werte (keine Formeln)."""
    from openpyxl.styles import Font
    ws = wb.create_sheet("ISO 6892-1")
    ws.cell(1, 1, f"Kennwerte nach ISO 6892-1: {r.name}").font = Font(bold=True, size=14)
    for i, h in enumerate(["Kennwert", "Wert", "Einheit", "Hinweis"], 1):
        ws.cell(3, i, h).font = Font(bold=True)
    rr = 4
    for name, v, unit, nd, note in iso_rows(r):
        ws.cell(rr, 1, name)
        ws.cell(rr, 2, float(v)).number_format = "0." + "0" * nd if nd else "0"
        ws.cell(rr, 3, unit)
        ws.cell(rr, 4, note)
        rr += 1
    ws.cell(rr + 1, 1, "Werte aus der App (keine Formeln). Verfahren nach ISO 6892-1:2019, nicht am Original geprüft.").font = Font(italic=True, color="666666")
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["D"].width = 70


def _curve_sheets(wb, results: list[Result], excluded) -> None:
    """Blätter "Kurven" (technisch, ganze ausgewertete Kurve) und "Wahre Kurven" (bis Fmax) aller Proben nebeneinander,
    je Probe zwei Spalten (Dehnung [%], Spannung [MPa]); Proben ohne Dehnung oder Spannung fehlen."""
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    full, true = [], []
    for k, r in enumerate(results):
        nm = r.name + (" (ausgeschlossen)" if k in excluded else "")
        if r.mode == "Spannung" and r.strain is not None:
            full.append((nm, r.strain * 100.0, r.y))
        d = true_curve_data(r)
        if d is not None:
            true.append((nm, d[0], d[1]))
    for title, series in (("Kurven", full), ("Wahre Kurven", true)):
        if not series:
            continue
        ws = wb.create_sheet(title)
        for k, (nm, xs, ys) in enumerate(series):
            c = 1 + 2 * k
            ws.cell(1, c, nm).font = Font(bold=True)
            ws.cell(2, c, "Dehnung [%]" if title == "Kurven" else "wahre Dehnung [%]").font = Font(bold=True)
            ws.cell(2, c + 1, "Spannung [MPa]" if title == "Kurven" else "wahre Spannung [MPa]").font = Font(bold=True)
            ws.column_dimensions[get_column_letter(c)].width = 18
            ws.column_dimensions[get_column_letter(c + 1)].width = 18
            for i, (x, y) in enumerate(zip(xs, ys), 3):
                if x == x and y == y:
                    ws.cell(i, c, float(x))
                    ws.cell(i, c + 1, float(y))


def write_series(results: list[Result], base: Path, exclude: set | None = None) -> list[Path]:
    """Serienstatistik neben dem Vergleichsbericht: <base>_Serie.csv und <base>_Serie.xlsx, eine gemeinsame Mappe mit
    Statistik, Einzelwerten und den Kurven aller Proben (technisch und wahr)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    st = iso6892.series_stats(results, exclude or set(), 0.05, "de")
    base = Path(base)
    csv_path = base.with_name(base.stem + "_Serie.csv")
    head = ["Kennwert", "Einheit", "n", "Mittelwert", "s", "VK [%]", "CI95 (±)", "Min", "Max", "Ausreisser (Grubbs)"]
    lines = [";".join(head)]
    for x in st["rows"]:
        d = x["digits"]
        lines.append(";".join([x["label"], x["unit"], str(x["n"]), _fmt(x["mean"], d), _fmt(x["s"], d + 1), _fmt(x["cv"], 1),
                               _fmt(x["ci"], d + 1), _fmt(x["min"], d), _fmt(x["max"], d),
                               st["names"][x["outlier"]] if x["outlier"] is not None else ""]))
    ex = ", ".join(st["names"][i] for i in st["excluded"])
    lines += ["", f"Proben in der Statistik: {st['n_used']} von {len(results)}" + (f"; ausgeschlossen: {ex}" if ex else ""),
              "s mit n − 1; CI95: Student-t; Grubbs-Test zweiseitig 5 %, nur Markierung."]
    _write(csv_path, lines)

    wb = Workbook()
    ws = wb.active
    ws.title = "Statistik"
    for i, h in enumerate(head, 1):
        ws.cell(1, i, h).font = Font(bold=True)
    for j, x in enumerate(st["rows"], 2):
        vals = [x["label"], x["unit"], x["n"], x["mean"], x["s"], x["cv"], x["ci"], x["min"], x["max"],
                st["names"][x["outlier"]] if x["outlier"] is not None else ""]
        for i, v in enumerate(vals, 1):
            ws.cell(j, i, v)
    ws.column_dimensions["A"].width = 34
    w2 = wb.create_sheet("Einzelwerte")
    w2.cell(1, 1, "Kennwert").font = Font(bold=True)
    w2.cell(1, 2, "Einheit").font = Font(bold=True)
    for k, nm in enumerate(st["names"]):
        w2.cell(1, 3 + k, nm + (" (ausgeschlossen)" if k in st["excluded"] else "")).font = Font(bold=True)
    for j, x in enumerate(st["rows"], 2):
        w2.cell(j, 1, x["label"])
        w2.cell(j, 2, x["unit"])
        for k, v in enumerate(x["values"]):
            if v is not None:
                w2.cell(j, 3 + k, v)
    w2.column_dimensions["A"].width = 34
    ws.cell(len(st["rows"]) + 3, 1, "Werte aus der App (keine Formeln); s mit n − 1, CI95 mit Student-t, Grubbs nur Markierung.").font = Font(italic=True, color="666666")
    _curve_sheets(wb, results, st["excluded"])
    xl_path = base.with_name(base.stem + "_Serie.xlsx")
    wb.save(xl_path)
    return [csv_path, xl_path]
