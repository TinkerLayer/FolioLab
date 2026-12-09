"""Auswertealgorithmus (Spezifikation Abschnitte 3, 4 und 7).

Einstieg: run(flps_file, Config) -> Result. Jeder Schritt ist als eigene Funktion testbar.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

import numpy as np

from . import alloys as alloys_mod
from . import iso6892 as iso
from . import peaks as peaks_mod
from .parser import FlpsFile
from .prepare import Prepared, prepare

# --- 3.1 Probengeometrie ----------------------------------------------------------
SPECIMEN_PATH = Path(__file__).resolve().parent.parent / "data" / "specimens.json"


def load_shapes(path: str | Path | None = None) -> dict:
    """Genormte Probenformen aus data/specimens.json, Name -> Masse."""
    raw = json.loads(Path(path or SPECIMEN_PATH).read_text(encoding="utf-8"))
    out = {}
    for p in raw["proben"]:
        e = {k: p.get(k) for k in ("b", "d", "L0", "h", "l3", "l1", "b2", "r", "h_min", "h_max")}
        e.update(section=p.get("section", "rechteckig"), note=p.get("note", ""), norm=p.get("norm", ""),
                 gruppe=p.get("gruppe", ""), werkstoffe=p.get("werkstoffe", []))
        out[p["name"]] = e
    return out


SHAPES = load_shapes()
_BUILTIN_SHAPES = dict(SHAPES)
MANUAL_SHAPE = "Frei"


def set_own_shapes(shapes: list[dict]) -> None:
    """Eigene Probenformen aus der Bibliothek einhängen; eingebaute Namen bleiben. SHAPES bleibt dasselbe Objekt."""
    new = {}
    for sh in shapes:
        name = sh.get("name")
        if name:
            new[name if name not in _BUILTIN_SHAPES else f"{name} (eigene)"] = sh
    for k in [k for k, v in SHAPES.items() if v.get("own") and k not in new]:
        del SHAPES[k]
    SHAPES.update(new)

YIELD_DETENTS = (0.005, 0.01, 0.02, 0.05)
PLATEAU_FRACTION = 0.8      # Plateau: von 80 % bis 100 % der Zeit vom Kraftanstieg t0 bis zum Maximum

PHASES = ["Setzen", "elastisch", "plastisch", "Abfall", "Bruch", "nach Bruch", "Anstieg", "Lastspitzen"]
# Reihenfolge, in der die Phasen einer Kurve aufeinander folgen (Diagramme, Phasentabellen); 4 und 5 sind keine Linien
PHASE_ORDER = (0, 1, 2, 6, 7, 3)
# Elastisch/plastisch-Einteilung (4.4): "auto" teilt nicht bei fortschreitendem Versagen (>= 2 Lastspitzen)
EP_MODES = ("auto", "ein", "aus")


MODULUS_METHODS = ("steepest", "stress", "strain")
_NEW_FIELDS = {"rp_offset_pct", "rt_strain_pct", "break_fall_pct", "modulus_method", "modulus_lo", "modulus_hi",
               "compliance_mm_kn", "su_mm2", "final_width_mm", "final_thickness_mm", "final_diameter_mm", "lu_mm",
               "n_lo_pct", "n_hi_pct", "ops", "r_width_mm", "r_length_mm", "r_thickness_mm"}
OP_KINDS = ("trim_start", "trim_end", "fit", "break")


def _clean_ops(v) -> list | None:
    """Protokollschritte prüfen: bekannte Art, ganzzahlige nicht negative Indizes; höchstens 200."""
    out = []
    for x in v or []:
        if not isinstance(x, dict) or x.get("op") not in OP_KINDS:
            continue
        try:
            e = {"op": x["op"], "idx": int(float(x["idx"]))}
            if x["op"] == "fit":
                e["hi"] = int(float(x["hi"]))
        except (KeyError, TypeError, ValueError):
            continue
        if e["idx"] < 0 or e.get("hi", 0) < 0:
            continue
        out.append(e)
    return out[:200] or None


def ops_state(cfg: "Config") -> dict:
    """Wirksame Schritte: von jeder Art gilt der letzte. Rückgabe {trim_start, trim_end, fit: (lo, hi) | None, break}."""
    st: dict = {"trim_start": None, "trim_end": None, "fit": None, "break": None}
    for e in cfg.ops or []:
        if e["op"] == "fit":
            lo, hi = sorted((e["idx"], e["hi"]))
            st["fit"] = (lo, hi)
        else:
            st[e["op"]] = e["idx"]
    return st


@dataclass
class Config:
    # Probengeometrie
    specimen_mode: str = "norm"           # "norm" (Normprobe waehlen) oder "manuell"
    shape: str = "Frei"
    section: str = "rechteckig"          # "rechteckig", "rund" oder "rohr"
    width_mm: float | None = None         # Stegbreite b
    thickness_mm: float | None = None
    diameter_mm: float | None = None
    outer_d_mm: float | None = None       # Rohr: Aussendurchmesser
    wall_mm: float | None = None          # Rohr: Wanddicke
    a0_mm2: float | None = None           # direkt eingegeben, ueberschreibt die Rechnung
    l0_mm: float | None = None
    # Pruefbedingungen
    speed_mm_min: float | None = None
    displacement_source: str | None = None   # "probe", "traverse" oder None
    material: str = ""
    material_ref: str | None = None       # gewaehlter Referenzwerkstoff (gemeinsame Werkstoffdatenbank)
    compare_group: str | None = None      # Vergleichsgruppe der Rangliste, leer = Aluminium
    batch: str = ""
    operator: str = ""
    remark: str = ""
    # Auswerteparameter (3.3)
    slope_window_s: float = 1.0
    tol_stress_mpa: float = 1.0
    tol_force_n: float = 0.20
    yield_threshold: float = 0.02
    # Einteilung elastisch/plastisch mit Fliessbeginn: "auto" (aus bei >= 2 Lastspitzen), "ein" oder "aus"
    elastic_plastic: str = "auto"
    break_upper: float = 0.10
    break_lower: float = 0.01
    hold_threshold: float = 0.90
    fit_start_points: int = 3
    # Lastspitzen (fortschreitendes Versagen, flps/peaks.py): Mindestabfall als Anteil von y_max; Spitzen (Nummern
    # ab 1), die nicht in den Ausgleich der Spitzenlasten gehen
    peak_drop_frac: float = 0.05
    peak_fit_exclude: list | None = None
    # Zusätzlich im Spannungs-Dehnungs-Feld gezeigte Werkstoffe (Namen), gleich welcher Gruppe
    extra_refs: list | None = None
    # Eigene Gleichungen (vollständige Einträge, damit der Bericht sie auch nach Änderungen reproduziert)
    equations: list | None = None
    # Werte anderer Umgebungen (Verbindung in der Übersicht), als zusätzliche Variablen der Gleichungen
    ext_values: list | None = None
    # Messunsicherheit (flps/uncertainty.py): Verfahren, Kraft-/Extensometerklasse, ± an den Eingabefeldern
    unc: dict | None = None
    # --- Auswertung nach ISO 6892-1 (flps/iso6892.py); alle Felder fehlen in to_dict(), solange sie auf dem Standard stehen
    rp_offset_pct: float = 0.2            # Dehngrenze Rp bei dieser bleibenden Dehnung in %
    rt_strain_pct: float = 0.5            # Rt bei dieser Gesamtdehnung in %
    break_fall_pct: float | None = None   # Bruch beim ersten Punkt nach Fmax unter diesem Anteil von Fmax in % (None: wie bisher)
    modulus_method: str = "steepest"      # "steepest" (steilstes Fenster), "stress" (Spannungsbereich), "strain" (Dehnungsbereich)
    modulus_lo: float | None = None       # Bereich: % von Rm (stress) bzw. % Dehnung (strain)
    modulus_hi: float | None = None
    compliance_mm_kn: float | None = None  # Nachgiebigkeit des Aufbaus in mm je kN, wird von der Dehnung abgezogen
    su_mm2: float | None = None           # Querschnitt der gebrochenen Probe (Z)
    final_width_mm: float | None = None
    final_thickness_mm: float | None = None
    final_diameter_mm: float | None = None
    lu_mm: float | None = None            # Messlänge nach dem Bruch (A von Hand)
    n_lo_pct: float | None = None         # Bereich der wahren plastischen Dehnung für n, in %
    n_hi_pct: float | None = None
    # r-Wert einer Flachprobe (ISO 10113): Breite, Messlänge und (statt der Messlänge) Dicke nach dem Versuch, von Hand gemessen
    r_width_mm: float | None = None
    r_length_mm: float | None = None
    r_thickness_mm: float | None = None
    # Von Hand gesetzte Schritte (Protokoll): [{"op": "trim_start"|"trim_end"|"fit"|"break", "idx": i, "hi": j}], Indizes der Datei
    ops: list | None = None

    @classmethod
    def from_dict(cls, d: dict | None) -> "Config":
        d = d or {}
        kw = {}
        for f in fields(cls):
            if f.name not in d:
                continue
            v = d[f.name]
            if f.name == "extra_refs":
                v = [str(x) for x in (v or []) if isinstance(x, str) and x.strip()][:20] or None
                kw[f.name] = v
                continue
            if f.name == "peak_fit_exclude":
                if isinstance(v, str):
                    v = [x for x in v.replace(";", ",").replace(" ", ",").split(",") if x.strip()]
                out = []
                for x in v or []:
                    try:
                        k = int(float(str(x).strip()))
                    except ValueError:
                        continue
                    if k >= 1 and k not in out:
                        out.append(k)
                kw[f.name] = sorted(out)[:200] or None
                continue
            if f.name in ("equations", "ext_values"):
                v = [x for x in (v or []) if isinstance(x, dict)][:200 if f.name == "ext_values" else 60] or None
                kw[f.name] = v
                continue
            if f.name == "unc":
                kw[f.name] = v if isinstance(v, dict) and v else None
                continue
            if f.name == "ops":
                kw[f.name] = _clean_ops(v)
                continue
            if f.name == "modulus_method":
                v = str(v or "").strip().lower()
                kw[f.name] = v if v in MODULUS_METHODS else "steepest"
                continue
            if f.name == "elastic_plastic":
                v = str(v or "").strip().lower()
                kw[f.name] = v if v in EP_MODES else "auto"
                continue
            if isinstance(v, str) and f.type in ("float | None", "float", "int"):
                v = v.strip().replace(",", ".")
                v = None if v == "" else float(v)
            if v is not None and f.type in ("float | None", "float"):
                v = float(v)
            if v is not None and f.type == "int":
                v = int(v)
            if f.type in ("float", "int") and v is None:
                continue
            if f.type == "str | None" and v == "":
                v = None
            if f.type == "str" and v is None:
                v = ""
            kw[f.name] = v
        return cls(**kw)

    def to_dict(self) -> dict:
        d = asdict(self)
        if d.get("unc") is None:          # ohne Unsicherheit wie bisher (Berichtsquelle, Goldens)
            d.pop("unc", None)
        for f in fields(self):            # neue Felder nur, wenn sie vom Standard abweichen (alte Berichte bleiben gleich)
            if f.name in _NEW_FIELDS and d.get(f.name) == f.default:
                d.pop(f.name, None)
        return d

    def area(self) -> float | None:
        """A0 in mm^2: Direkteingabe vor Rechnung aus der Geometrie."""
        if self.a0_mm2 is not None and self.a0_mm2 > 0:
            return self.a0_mm2
        if self.section == "rund":
            if self.diameter_mm and self.diameter_mm > 0:
                return math.pi * self.diameter_mm ** 2 / 4.0
            return None
        if self.section == "rohr":
            D, t = self.outer_d_mm, self.wall_mm
            if D and t and D > 0 and 0 < t <= D / 2:
                return math.pi / 4.0 * (D ** 2 - (D - 2 * t) ** 2)
            return None
        if self.width_mm and self.thickness_mm and self.width_mm > 0 and self.thickness_mm > 0:
            return self.width_mm * self.thickness_mm
        return None

    def area_source(self) -> str:
        if self.a0_mm2 is not None and self.a0_mm2 > 0:
            return "direkt eingegeben"
        if self.area() is None:
            return "fehlt"
        return {"rund": "π d² / 4", "rohr": "π/4 (D² − (D − 2t)²)"}.get(self.section, "b × Dicke")

    def norm_deviations(self) -> list[str]:
        """Masse, die im Normmodus von der gewaehlten Normprobe abweichen."""
        sh = SHAPES.get(self.shape)
        if self.specimen_mode != "norm" or not sh:
            return []
        out = []
        for key, val, label in (("b", self.width_mm, "b"), ("d", self.diameter_mm, "d"), ("L0", self.l0_mm, "L0")):
            if sh.get(key) is not None and val is not None and abs(val - sh[key]) > 1e-9:
                out.append(f"{label} = {fmt(val, 2)} mm statt {fmt(sh[key], 2)} mm")
        return out

    @property
    def speed_mm_s(self) -> float | None:
        return self.speed_mm_min / 60.0 if self.speed_mm_min and self.speed_mm_min > 0 else None


# --- 4.1 Steigung -------------------------------------------------------------------
def sliding_slope(t: np.ndarray, y: np.ndarray, window_points: int) -> np.ndarray:
    """Differenzenquotient ueber ein gleitendes Fenster, an den Raendern beschnitten."""
    n = len(y)
    h = max(1, window_points // 2)
    s = np.zeros(n)
    for i in range(n):
        a, b = max(0, i - h), min(n - 1, i + h)
        s[i] = (y[b] - y[a]) / (t[b] - t[a]) if t[b] > t[a] else 0.0
    return s


# --- 4.2 Fitfenster -----------------------------------------------------------------
@dataclass
class LineFit:
    lo: int
    hi: int
    k: float
    q: float
    r2: float
    max_dev: float

    @property
    def n(self) -> int:
        return self.hi - self.lo + 1


def line_fit(t: np.ndarray, y: np.ndarray, lo: int, hi: int) -> LineFit:
    x, v = t[lo:hi + 1], y[lo:hi + 1]
    k, q = np.polyfit(x, v, 1)
    # Konstante Werte: polyfit liefert je nach BLAS eine Steigung von ±1e-17 statt 0, und t0 = −q/k wird ±1e17 s.
    # Ein Anstieg über das Fenster unter 1e-9 der Werte ist Rundungsrauschen: die Gerade ist flach.
    if abs(k) * float(x[-1] - x[0]) <= 1e-9 * float(np.max(np.abs(v))):
        k, q = 0.0, float(v.mean())
    r = v - (k * x + q)
    ss = float(np.sum((v - v.mean()) ** 2))
    r2 = 1.0 - float(np.sum(r ** 2)) / ss if ss > 0 else 1.0
    return LineFit(lo, hi, float(k), float(q), r2, float(np.max(np.abs(r))))


EXACT_ROUNDS = 400   # so viele Runden (je eine Zeile links und rechts) wachsen Punkt für Punkt; danach galoppiert die Suche


def _gallop(t, y, lo, hi, best, tol, n):
    """Schnelle Vorsuche für lange Kurven: das Fenster wächst zunächst Punkt für Punkt (wie bisher); danach wird
    die grösste Rundenzahl s gesucht (Verdopplung, dann Halbierung), bei der das um s Punkte je Seite gewachsene Fenster die
    Toleranz noch einhält. Gerade aus Summen (O(1)), Abweichung vektorisiert; angenommen wird, dass die
    Abweichung mit dem Fenster praktisch monoton wächst. Der Rest wächst wieder genau wie im Einzelschritt."""
    # exakte Anfangsphase
    for _ in range(EXACT_ROUNDS):
        grew = False
        for side in (-1, 1):
            nlo, nhi = (lo - 1, hi) if side < 0 else (lo, hi + 1)
            if nlo < 0 or nhi >= n:
                continue
            cand = line_fit(t, y, nlo, nhi)
            if cand.max_dev < tol:
                lo, hi, best = nlo, nhi, cand
                grew = True
        if not grew:
            return lo, hi, best
    t0_, y0_ = float(t[lo]), float(y[lo])
    tc = np.asarray(t[:n], dtype=float) - t0_
    yc = np.asarray(y[:n], dtype=float) - y0_
    S = [np.concatenate([[0.0], np.cumsum(a)]) for a in (tc, yc, tc * tc, tc * yc)]

    def dev(a, b):
        m = b - a + 1
        sx, sy, sxx, sxy = (s[b + 1] - s[a] for s in S)
        den = m * sxx - sx * sx
        if den <= 0:
            return math.inf
        k = (m * sxy - sx * sy) / den
        q = (sy - k * sx) / m
        return float(np.max(np.abs(yc[a:b + 1] - (k * tc[a:b + 1] + q))))

    def window(s):
        return max(0, lo - s), min(n - 1, hi + s)

    s_ok, s_bad = 0, None
    step = 1
    while s_bad is None:
        a, b = window(s_ok + step)
        if (a, b) == window(s_ok):
            break                                   # beide Seiten am Rand
        if dev(a, b) < tol:
            s_ok += step
            step *= 2
        else:
            s_bad = s_ok + step
    if s_bad is not None:
        while s_bad - s_ok > 1:
            mid = (s_ok + s_bad) // 2
            if dev(*window(mid)) < tol:
                s_ok = mid
            else:
                s_bad = mid
    lo, hi = window(s_ok)
    return lo, hi, line_fit(t, y, lo, hi)


def grow_fit_window(t: np.ndarray, y: np.ndarray, center: int, tol: float, start: int = 3,
                    end: int | None = None) -> LineFit:
    """Start mit `start` Punkten beidseits der groessten Steigung, abwechselnd links und rechts
    wachsen, solange die groesste Abweichung unter der Toleranz bleibt.

    Gierige Suche: jeder Schritt wird nur behalten, wenn die neue Gerade die Toleranz einhaelt, und die Suche endet,
    sobald keine Seite mehr wachsen kann. Das Ergebnis ist ein zusammenhaengendes Fenster um die Startstelle, nicht
    notwendig das laengste Fenster, das die Toleranz einhaelt. `end`: das Fenster reicht hoechstens bis zu diesem
    Index (erste Lastspitze bei fortschreitendem Versagen)."""
    n = len(y) if end is None else max(2, min(len(y), end + 1))
    lo, hi = max(0, center - start), min(n - 1, center + start)
    best = line_fit(t, y, lo, hi)
    if n > EXACT_ROUNDS * 4:
        lo, hi, best = _gallop(t, y, lo, hi, best, tol, n)
    while True:
        grew = False
        for side in (-1, 1):  # abwechselnd links, rechts
            nlo, nhi = (lo - 1, hi) if side < 0 else (lo, hi + 1)
            if nlo < 0 or nhi >= n:
                continue
            cand = line_fit(t, y, nlo, nhi)
            if cand.max_dev < tol:
                lo, hi, best = nlo, nhi, cand
                grew = True
        if not grew:
            return best


# --- 4.4 Fliessbeginn ---------------------------------------------------------------
def find_yield(t: np.ndarray, y: np.ndarray, fit: LineFit, threshold_abs: float, end: int | None = None) -> int | None:
    """Erster Punkt nach dem Fitfenster, der um mehr als die Schwelle unter der Geraden liegt; gesucht wird nur vor
    `end` (Maximum bzw. erste Lastspitze), weil ein Fliessbeginn nach dem Maximum auf der fallenden Flanke läge."""
    dev = (fit.k * t + fit.q) - y
    stop = len(y) if end is None else min(len(y), end)
    for i in range(fit.hi + 1, stop):
        if dev[i] > threshold_abs:
            return i
    return None


# --- 4.7 Haltezeit ------------------------------------------------------------------
def hold_run(t: np.ndarray, y: np.ndarray, imax: int, limit: float) -> dict:
    """Haltezeit: zusammenhaengender Abschnitt um das Maximum, in dem y >= limit bleibt.

    dauer = t(letzter Punkt) - t(erster Punkt) dieses Abschnitts; ein Punkt unter der Grenze beendet ihn. Zusaetzlich
    (nur zur Information): spanne = erster bis letzter Punkt ueber der Grenze ueberhaupt (frühere Definition, schliesst
    Einbrueche ein), summe = Summe der Dauern aller Abschnitte ueber der Grenze, abschnitte = deren Anzahl."""
    mask = np.asarray(y) >= limit
    idx = np.where(mask)[0]
    out = {"dauer": 0.0, "von": None, "bis": None, "idx_von": None, "idx_bis": None,
           "spanne": float(t[idx[-1]] - t[idx[0]]) if len(idx) else 0.0, "summe": 0.0, "abschnitte": 0}
    if not len(idx):
        return out
    starts = idx[np.concatenate([[True], np.diff(idx) > 1])]
    ends = idx[np.concatenate([np.diff(idx) > 1, [True]])]
    out["abschnitte"] = int(len(starts))
    out["summe"] = float(np.sum(t[ends] - t[starts]))
    if not mask[imax]:
        return out
    k = int(np.searchsorted(starts, imax, side="right") - 1)
    i0, i1 = int(starts[k]), int(ends[k])
    out.update(dauer=float(t[i1] - t[i0]), von=float(t[i0]), bis=float(t[i1]), idx_von=i0, idx_bis=i1)
    return out


# --- Ergebnis -----------------------------------------------------------------------
@dataclass
class Result:
    source: str
    name: str
    config: Config
    device: dict
    prep: Prepared
    mode: str                     # "Spannung" oder "Kraft"
    a0: float | None
    l0: float | None
    v_mm_s: float | None
    unit: str                     # "MPa" oder "N"
    t: np.ndarray                 # feine Zeit im aktiven Abschnitt
    y: np.ndarray                 # Auswertegroesse (sigma oder |F|)
    force: np.ndarray             # |F| im aktiven Abschnitt
    slope: np.ndarray
    window_points: int
    fit: LineFit
    t0: float
    strain: np.ndarray | None     # dimensionslos, aktiver Abschnitt
    yield_idx: int | None
    yield_table: list[dict]
    imax: int
    break_idx: int | None         # Index der Bruchkraft (Vorgaenger des Lastabfalls)
    drop_idx: int | None          # erster Punkt des Lastabfalls
    phases: np.ndarray            # Phasencode je Messpunkt (alle Punkte)
    kv: dict                      # Kennwerte
    warnings: list[dict]
    comparison: dict | None
    e_schein_gpa: float | None
    alloys: list = field(default_factory=list)          # Vergleichsgruppe
    all_alloys: list = field(default_factory=list)      # gesamte Datenbank
    reference: object = None                            # gewaehlter Referenzwerkstoff (Alloy) oder None
    ref_cmp: dict | None = None
    group: str = "Aluminium"
    extras: list = field(default_factory=list)          # zusätzlich eingeblendete Werkstoffe (Alloy)
    equations: list = field(default_factory=list)       # ausgewertete eigene Gleichungen (labcalc.formulas)
    variables: dict = field(default_factory=dict)       # Messwerte als Variablen für die Gleichungen
    unc: dict | None = None                             # Messunsicherheit der Kennwerte (flps/uncertainty.py)
    true: dict | None = None                            # wahre Spannung/Dehnung bis Fmax (iso6892.true_curve)

    @property
    def shape_info(self) -> dict:
        return SHAPES.get(self.config.shape, {})

    # Hilfsgroessen
    def to_force(self, v: float | None) -> float | None:
        if v is None:
            return None
        return v * self.a0 if self.mode == "Spannung" else v

    def phase_bounds(self) -> list[dict]:
        out = []
        n_all = len(self.phases)
        i = 0
        while i < n_all:
            j = i
            while j + 1 < n_all and self.phases[j + 1] == self.phases[i]:
                j += 1
            out.append({"phase": PHASES[int(self.phases[i])], "von": i, "bis": j,
                        "t_von": float(self.prep.t_fine[i]), "t_bis": float(self.prep.t_fine[j])})
            i = j + 1
        return out


def _warn(lst: list, code: str, text: str, level: str = "warn"):
    lst.append({"code": code, "level": level, "text": text})


TEXT_7_2 = ("Der Modul ist scheinbar: der Weg stammt aus der Traverse (oder ist nicht dokumentiert) und "
            "enthält die Nachgiebigkeit von Einspannung und Rahmen. Bei kurzen Messlängen überwiegt dieser "
            "Anteil, der scheinbare Modul liegt dann um ein Vielfaches unter dem wahren. Kein Werkstoffkennwert.")
TEXT_7_3 = ("Einschnürung ist nicht belegt: gemessen ist nur, dass die Kraft nach dem Maximum zurückgeht. "
            "Dieselbe Form entsteht durch Rissfortschritt, Herausrutschen aus der Einspannung oder Relaxation. "
            "Nur die Bruchfläche entscheidet.")
TEXT_7_4 = ("Elastisch und plastisch sind ausgelegt: die Grenze stammt aus einer gesetzten Schwelle von {thr} "
            "auf der Kraftkurve, nicht aus einer Dehnungsmessung. Die Schwelle ist eine Festlegung, keine Norm; "
            "der Wert ist keine Rp0,2.")
TEXT_7_4_AUTO = ("Elastisch/plastisch ist nicht eingeteilt: die Kurve hat {n} Lastspitzen (fortschreitendes Versagen, "
                 "z. B. Seil, Faserbündel, Verbund). Teile versagen nacheinander, eine Grenze elastisch/plastisch auf "
                 "der Kraftkurve beschriebe keinen Werkstoffzustand. Gezeigt werden Anstieg, Lastspitzen und Abfall; "
                 "Fliessbeginn, Ag und A entfallen, die Steigung bleibt als Steifigkeit des Anstiegs. Unter "
                 "Auswerteparameter lässt sich die Einteilung erzwingen.")
TEXT_7_4_OFF = ("Elastisch/plastisch ist ausgeschaltet (Auswerteparameter): gezeigt werden Anstieg, bei mindestens 2 "
                "Lastspitzen ({n} erkannt) die Lastspitzen, und Abfall; Fliessbeginn, Ag und A entfallen, die "
                "Steigung bleibt als Steifigkeit des Anstiegs.")
TEXT_7_5 = ("Die Belastungsart prägt die Kurve: ohne dokumentierte Vorschubgeschwindigkeit lässt sich ein "
            "Fliessplateau nicht von der Grenze dessen trennen, was von Hand aufgebracht wurde.")
TEXT_7_1 = ("Ohne Querschnitt keine Spannung: A0 fehlt, die App rechnet in Kraft. Spannungen, Vergleiche und "
            "Rangliste sind ausgeblendet, eine Kraft lässt sich nicht mit einer Festigkeit vergleichen.")


def fmt(v, nd=1, unit: str = "") -> str:
    """Zahl mit Dezimalkomma."""
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "–"
    s = f"{v:.{nd}f}".replace(".", ",").replace("-", "−")
    return f"{s} {unit}".rstrip() if unit else s


def pct(v: float) -> str:
    return fmt(v * 100, 1 if (v * 100) % 1 else 0, "%")


def _fix_dataset_geometry(f: FlpsFile, cfg: Config, warnings: list) -> None:
    """I-03: Masse, mit denen ein Datensatz übersetzt wurde, bleiben fest – sonst stimmten Spannung (F = σ·A0),
    Dehnung (ΔL = ε·L0) oder die Zeitachse (t = Σ|ΔL|/v) nicht mehr. Eine andere Eingabe wird ersetzt und gemeldet."""
    o = getattr(f, "origin", None)
    if not o:
        return
    g, roles = o.get("geometry") or {}, o.get("roles") or {}
    fixed = []
    if (roles.get("load") or {}).get("q") == "stress" and g.get("a0_mm2"):
        fixed.append(("a0_mm2", "A0", "mm²"))
    if (roles.get("ext") or {}).get("q") == "strain" and g.get("l0_mm"):
        fixed.append(("l0_mm", "L0", "mm"))
    if o.get("time_from") == "elongation" and g.get("speed_mm_min"):
        fixed.append(("speed_mm_min", "v", "mm/min"))
    for k, lab, u in fixed:
        want = float(g[k])
        have = getattr(cfg, k)
        if k == "a0_mm2" and have is None:
            have = cfg.area()
        if have is None or abs(have - want) > 1e-9 * max(1.0, abs(want)):
            if have is not None:
                _warn(warnings, "I-03", f"{lab} bleibt {fmt(want, 4 if k == 'a0_mm2' else 2, u)}: damit wurde der Datensatz "
                                        f"übersetzt (eingegeben: {fmt(have, 4 if k == 'a0_mm2' else 2, u)}).", "info")
            if k == "a0_mm2":
                cfg.a0_mm2 = want
            else:
                setattr(cfg, k, want)


def _iso_values(cfg, kv, t, y, force, strain, e_mod, fit, imax, a0, l0, resolution, ep_on, progressive, warnings,
                timestamps) -> dict:
    """Kennwerte nach ISO 6892-1 in kv eintragen (flps/iso6892.py). Rp, Rt, ReH/ReL, n brauchen Dehnung und Spannung und
    eine Einteilung elastisch/plastisch; Z und A(Lu) brauchen die Masse der gebrochenen Probe bzw. die Länge danach."""
    out: dict = {}
    measured = cfg.displacement_source == "probe"
    app = "" if measured else " (scheinbar: Weg nicht an der Probe gemessen)"
    if a0 and strain is not None and e_mod and ep_on and not progressive:
        off = (cfg.rp_offset_pct or 0.2) / 100.0
        rp = iso.rp_offset(strain, y, e_mod, off, imax)
        if rp is not None:
            rp["uhrzeit"] = timestamps[rp["idx"]].strftime("%H:%M:%S")
            rp["apparent"] = not measured
            rp["pct"] = off * 100.0
        kv["Rp02"] = rp
        if rp is None:
            _warn(warnings, "6.1", f"Keine Dehngrenze Rp{fmt(off * 100, 1)}: die Kurve schneidet die Parallele zum elastischen "
                                   "Teil vor der Höchstkraft nicht." + app, "info")
        elif not measured:
            _warn(warnings, "6.1", f"Rp{fmt(off * 100, 1)} ist scheinbar: die Dehnung stammt nicht aus einer Messung an der "
                                   "Probe (Nachgiebigkeit des Aufbaus, Anfahrbereich).", "info")
        tt = (cfg.rt_strain_pct or 0.5) / 100.0
        rt = iso.rt_total(strain, y, tt, imax)
        if rt is not None:
            rt["apparent"] = not measured
        kv["Rt05"] = rt
        yp = iso.yield_point(y, fit.hi, imax, max(fit.max_dev, resolution))
        kv["ReH_ReL"] = yp
        # Wahre Kurve bis zur Höchstkraft und n
        sig_t, eps_t = iso.true_curve(strain, y, imax)
        out["_true"] = {"stress": sig_t, "strain": eps_t}
        kv["true_max"] = {"stress": float(sig_t[-1]), "strain": float(eps_t[-1])}
        ag_pl = float((eps_t - sig_t / e_mod)[-1] * 100.0)           # wahre plastische Dehnung bei Höchstkraft
        lo = cfg.n_lo_pct if cfg.n_lo_pct is not None else 5.0
        hi = cfg.n_hi_pct if cfg.n_hi_pct is not None else ag_pl
        nv = iso.n_value(strain, y, e_mod, imax, lo, hi)
        kv["n_value"] = nv
        if nv is None and cfg.n_lo_pct is not None:
            _warn(warnings, "6.2", "n: im gewählten Bereich der wahren plastischen Dehnung liegen weniger als 5 Punkte.", "info")
    else:
        for k in ("Rp02", "Rt05", "ReH_ReL", "n_value", "true_max"):
            kv[k] = None
    # Z und A aus den Massen nach dem Bruch
    su = iso.final_area(cfg.section, cfg.final_width_mm, cfg.final_thickness_mm, cfg.final_diameter_mm, cfg.su_mm2)
    kv["Su_mm2"] = su
    kv["Z_pct"] = iso.reduction_of_area(a0, su) if a0 else None
    kv["A_lu_pct"] = iso.elongation_after_fracture(l0, cfg.lu_mm)
    # r-Wert: nur mit eingegebenen Massen nach dem Versuch an einer Flachprobe (kv bekommt den Schlüssel sonst nicht)
    if cfg.section == "rechteckig" and cfg.r_width_mm:
        rv = iso.plastic_strain_ratio(cfg.width_mm, l0, cfg.r_width_mm, cfg.r_length_mm, cfg.thickness_mm, cfg.r_thickness_mm)
        if rv is None:
            _warn(warnings, "6.3", "r-Wert nicht bestimmt: es braucht die Ausgangsbreite, die Breite nach dem Versuch und entweder die "
                                   "Messlänge vor und nach dem Versuch oder die Dicke vor und nach dem Versuch; die Dickendehnung darf nicht null sein.", "info")
        else:
            kv["r_value"] = rv
            if rv["r"] <= 0:
                _warn(warnings, "6.3", "r-Wert nicht positiv: Breite und Messlänge nach dem Versuch prüfen.", "info")
            ag = kv.get("Ag_pct")
            if rv.get("elong_pct") is not None and ag is not None and rv["elong_pct"] > ag + 0.5:
                _warn(warnings, "6.3", f"r-Wert: die Dehnung bei der Messung ({fmt(rv['elong_pct'], 1, '%')}) liegt über der "
                                       f"Gleichmassdehnung Ag ({fmt(ag, 1, '%')}); der r-Wert gilt nur im Bereich der gleichmässigen Dehnung.", "info")
    return out


def _range_window(y: np.ndarray, end: int, lo: float, hi: float) -> tuple[int, int] | None:
    """Zusammenhängendes Fenster der ersten Belastung (bis Index `end`), in dem lo <= y <= hi; None unter 3 Punkten."""
    stop = min(end, len(y))
    start = next((i for i in range(stop) if y[i] >= lo), None)
    if start is None:
        return None
    last = start
    for i in range(start, stop):
        if y[i] > hi:
            break
        last = i
    return (start, last) if last - start >= 2 else None


def _measured_ext_mm(f: FlpsFile, prep, n: int):
    """Verlängerung in mm (Vorzeichen so, dass Zug positiv ist) im aktiven Abschnitt, wenn ein Datensatz sie enthält."""
    o = getattr(f, "origin", None) or {}
    if not ((o.get("roles") or {}).get("ext") and f.displacement_unit_code == 4):
        return None
    sg = float((o.get("geometry") or {}).get("ext_sign") or 1.0)
    return sg * np.asarray(prep.displacement[:n], dtype=float) / 1000.0


def run(f: FlpsFile, cfg: Config | None = None, alloy_list: list | None = None) -> Result:
    cfg = cfg or Config()
    if alloy_list is None:
        alloy_list = alloys_mod.load_alloys()
    warnings: list[dict] = []
    _fix_dataset_geometry(f, cfg, warnings)

    ops = ops_state(cfg)
    s_trim = ops["trim_start"] or 0
    prep = prepare(f, cfg.break_upper, cfg.break_lower,
                   fall_frac=cfg.break_fall_pct / 100.0 if cfg.break_fall_pct else None,
                   break_at=None if ops["break"] is None else ops["break"] - s_trim,
                   start=s_trim, end=ops["trim_end"])
    if prep.n_dropped:
        _warn(warnings, "8.1", f"{prep.n_dropped} Messpunkt(e) mit ungültigem Kraftwert (keine Zahl) entfernt.")
    if prep.n_backwards:
        _warn(warnings, "8.2", f"Die Zeitstempel laufen {prep.n_backwards}-mal rückwärts (Uhrumstellung oder zusammengesetzte "
                               "Datei): Steigungsfenster, Dehnung und Zeiten sind dann nicht verlässlich.")
    if prep.break_mode == "manual":
        _warn(warnings, "4.6", "Bruchpunkt von Hand gesetzt (Protokoll).", "info")
    elif prep.break_mode == "fall":
        _warn(warnings, "4.6", f"Bruch beim ersten Punkt unter {fmt(cfg.break_fall_pct, 0, '%')} von Fmax "
                               "(Abschaltschwelle der Maschine), der Bruchpunkt ist der Vorgänger.", "info")
    if prep.offset or ops["trim_end"] is not None:
        _warn(warnings, "8.3", f"Zuschnitt: Punkte {prep.offset} bis {prep.offset + prep.n_total - 1 + prep.n_dropped} der Datei "
                               "werden ausgewertet (Protokoll).", "info")
    n = prep.n_active
    t = prep.t_fine[:n] - prep.t_fine[0]
    force = prep.force_abs[:n]

    a0 = cfg.area()
    l0 = cfg.l0_mm if cfg.l0_mm and cfg.l0_mm > 0 else None
    v = cfg.speed_mm_s
    mode = "Spannung" if a0 else "Kraft"
    unit = "MPa" if a0 else "N"
    y = force / a0 if a0 else force.copy()
    tol = cfg.tol_stress_mpa if a0 else cfg.tol_force_n
    resolution = prep.resolution / a0 if a0 else prep.resolution
    # Eine Toleranz unter der Anzeigeauflösung lässt das Fitfenster auf einer Stufe gleicher Werte wachsen: die
    # Gerade wird flach und t0 = −q/k unbrauchbar (z. B. dünner Draht: 11 MPa je Anzeigeschritt bei 1 MPa Toleranz).
    # Mindestens zwei Anzeigeschritte wie bei der Schwelle des Fliessbeginns (4.4).
    if math.isfinite(resolution) and resolution > 0 and tol < 2 * resolution:
        _warn(warnings, "4.2", f"Toleranz des Fitfensters ({fmt(tol, 2, unit)}) liegt unter zwei Schritten der "
                               f"Anzeigeauflösung ({fmt(resolution, 2, unit)} je Schritt); verwendet wird "
                               f"{fmt(2 * resolution, 2, unit)}.", "info")
        tol = 2 * resolution

    # 4.1 / 4.2
    wp = max(2, int(round(prep.rate_hz * cfg.slope_window_s))) if math.isfinite(prep.rate_hz) else 10
    slope = sliding_slope(t, y, wp)
    imax = int(np.argmax(y))
    ymax = float(y[imax])
    # Bei fortschreitendem Versagen (>= 2 Lastspitzen, 4.9) ist ein Wiederanstieg nach einem Lastabfall oft steiler
    # als die Erstbelastung. Die groesste Steigung wird dann nur bis zur ersten Spitze gesucht, damit Fitgerade,
    # E und t0 aus der Erstbelastung kommen.
    frac = cfg.peak_drop_frac if cfg.peak_drop_frac and 0 < cfg.peak_drop_frac < 1 else peaks_mod.DEFAULT_DROP_FRAC
    pk_idx = peaks_mod.detect(y, peaks_mod.threshold(ymax, resolution, frac)[0])
    search_end = pk_idx[0][0] + 1 if len(pk_idx) >= 2 else n
    center = int(np.argmax(slope[:max(1, search_end)]))
    manual_fit = None
    if ops["fit"] is not None:
        lo_f, hi_f = ops["fit"][0] - prep.offset, ops["fit"][1] - prep.offset
        if 0 <= lo_f < hi_f < n and hi_f - lo_f >= 2:
            manual_fit = (lo_f, hi_f)
        else:
            _warn(warnings, "4.2", "Das von Hand gesetzte Fitfenster liegt nicht im ausgewerteten Verlauf (mindestens "
                                   "3 Punkte) und wird ignoriert.")
    rng = None
    if manual_fit is None and cfg.modulus_method == "stress":
        lo_p, hi_p = (cfg.modulus_lo or 10.0) / 100.0, (cfg.modulus_hi or 40.0) / 100.0
        rng = _range_window(y, search_end, lo_p * ymax, hi_p * ymax)
        if rng is None:
            _warn(warnings, "4.2", "Der Spannungsbereich für den Modul liefert weniger als 3 Punkte; es gilt das steilste Fenster.")
    if manual_fit is not None:
        fit = line_fit(t, y, *manual_fit)
        _warn(warnings, "4.2", f"Fitfenster von Hand gesetzt: Punkte {manual_fit[0] + prep.offset} bis "
                               f"{manual_fit[1] + prep.offset} (Protokoll).", "info")
    elif rng is not None:
        fit = line_fit(t, y, *rng)
        _warn(warnings, "4.2", f"Modul aus dem Spannungsbereich {fmt(lo_p * 100, 0)} bis {fmt(hi_p * 100, 0, '%')} von Rm "
                               "(statt des steilsten Fensters).", "info")
    else:
        fit = grow_fit_window(t, y, center, tol, cfg.fit_start_points, search_end - 1 if len(pk_idx) >= 2 else None)

    # 4.3
    if fit.k > 0:
        t0 = -fit.q / fit.k
    else:   # keine steigende Gerade: kein Fusspunkt; Dehnungen ab dem ersten Messpunkt
        t0 = float(t[0]) if len(t) else 0.0
        _warn(warnings, "4.3", "Kein steigender linearer Abschnitt gefunden: der Fusspunkt t0 ist der erste Messpunkt, "
                               "Modul und Dehnungen sind nicht aussagekräftig.")

    # Dehnung (2.5), Nachgiebigkeit, Modul
    ext_mm = _measured_ext_mm(f, prep, n)
    from_channel = bool(l0 and ext_mm is not None and (getattr(f, "origin", None) or {}).get("time_from") == "elongation")
    comp = (cfg.compliance_mm_kn / 1000.0) if (cfg.compliance_mm_kn and cfg.compliance_mm_kn > 0) else None   # mm je N

    def _strain(t0_):
        if not (v and l0):
            return None
        if from_channel:
            # Datensatz mit gemessenem Weg: die Dehnung kommt aus dem Kanal, nicht aus der aus dem Weg gebauten Zeit
            # (diese ist nur eine streng steigende Hilfsachse). Nullpunkt: Wert der Verlängerung am Fusspunkt t0.
            e = (ext_mm - float(np.interp(t0_, t, ext_mm))) / l0
        else:
            e = (t - t0_) * v / l0
        if comp:                       # Nachgiebigkeit des Aufbaus: Verlängerung − F · C
            e = e - force * comp / l0
        return e

    strain = _strain(t0)
    if cfg.modulus_method == "strain" and manual_fit is None and strain is not None:
        # Modul aus einem Dehnungsbereich (Sehne): erst Dehnung mit dem Fusspunkt des steilsten Fensters, dann neues Fenster
        lo_e, hi_e = (cfg.modulus_lo if cfg.modulus_lo is not None else 0.05) / 100.0, \
                     (cfg.modulus_hi if cfg.modulus_hi is not None else 0.25) / 100.0
        w = _range_window(strain, search_end, lo_e, hi_e)
        if w is not None:
            fit = line_fit(t, y, *w)
            if fit.k > 0:
                t0 = -fit.q / fit.k
                strain = _strain(t0)
            _warn(warnings, "4.2", f"Modul aus dem Dehnungsbereich {fmt(lo_e * 100, 2)} bis {fmt(hi_e * 100, 2, '%')} "
                                   "(Sehne, statt des steilsten Fensters).", "info")
        else:
            _warn(warnings, "4.2", "Der Dehnungsbereich für den Modul liefert weniger als 3 Punkte; es gilt das steilste Fenster.")
    # Modul in der Dehnung: Steigung von y über der Dehnung im Fitfenster (bei Zeitdehnung ohne Korrektur = k·L0/v)
    e_mod = None
    if strain is not None and fit.k > 0:
        if from_channel or comp:
            xs, ys_ = strain[fit.lo:fit.hi + 1], y[fit.lo:fit.hi + 1]
            e_mod = float(np.polyfit(xs, ys_, 1)[0]) if np.ptp(xs) > 0 else None
            if e_mod is not None and e_mod <= 0:
                e_mod = None
        else:
            e_mod = fit.k * l0 / v

    # 4.5

    # 4.4 Einteilung elastisch/plastisch. Der Anstieg endet am Maximum, bei fortschreitendem Versagen an der ersten
    # Lastspitze; danach folgen Lastspitzen (bis zur letzten) und der Abfall. "auto" teilt den Anstieg nur bei einer
    # einzelnen Spitze: bei Seilen, Faserbündeln und Verbunden versagen Teile nacheinander, eine Grenze elastisch/
    # plastisch auf der Kraftkurve beschreibt dort keinen Werkstoffzustand.
    progressive = len(pk_idx) >= 2
    rise_end = int(pk_idx[0][0]) if progressive else imax
    last_peak = int(pk_idx[-1][0]) if progressive else imax
    ep_on = cfg.elastic_plastic == "ein" or (cfg.elastic_plastic == "auto" and not progressive)
    thr_abs = cfg.yield_threshold * ymax
    yield_idx = find_yield(t, y, fit, thr_abs, rise_end) if ep_on else None
    yield_table = []
    for d in YIELD_DETENTS:
        yi = find_yield(t, y, fit, d * ymax, rise_end) if ep_on else None
        yield_table.append({"schwelle": d, "idx": yi,
                            "y": float(y[yi]) if yi is not None else None,
                            "F": float(force[yi]) if yi is not None else None,
                            "t": float(t[yi]) if yi is not None else None})
    if ep_on and thr_abs < 2 * resolution:
        _warn(warnings, "4.4", f"Schwelle des Fliessbeginns ({fmt(thr_abs, 2, unit)}) liegt unter dem Doppelten "
                               f"der Anzeigeauflösung ({fmt(2 * resolution, 2, unit)}) und löst auf Rauschen aus.")

    # 4.6
    drop_idx = prep.break_index
    break_idx = drop_idx - 1 if drop_idx is not None else None

    # Phasen
    phases = np.full(prep.n_total, 5, dtype=int)
    phases[:n] = 0
    phases[fit.lo:n] = 1 if ep_on else 6
    if yield_idx is not None:
        phases[yield_idx:n] = 2
    if progressive:
        phases[rise_end:n] = 7
        phases[last_peak:n] = 3
    else:
        phases[imax:n] = 3
    if drop_idx is not None:
        phases[drop_idx] = 4

    # Dehnung (2.5)
    # 4.7 Abgeleitete Kennwerte
    kv: dict = {}
    kv["n_total"] = prep.n_total
    kv["n_active"] = n
    kv["n_cut"] = prep.n_cut
    kv["trim_offset"] = prep.offset            # Zahl der vorn abgeschnittenen Punkte (Indizes der Seite zählen ab dem Zuschnitt)
    kv["rate_hz"] = prep.rate_hz
    kv["dt_s"] = prep.dt
    kv["test_type"] = prep.test_type
    kv["fit"] = {"t_von": float(t[fit.lo]), "t_bis": float(t[fit.hi]), "n": fit.n, "lo": fit.lo, "hi": fit.hi,
                 "k": fit.k, "q": fit.q, "r2": fit.r2, "max_dev": fit.max_dev, "tol": tol,
                 "k_N_s": fit.k * a0 if a0 else fit.k, "q_N": fit.q * a0 if a0 else fit.q}
    kv["t0"] = t0
    kv["max"] = {"idx": imax, "y": ymax, "F": float(force[imax]), "t": float(t[imax]),
                 "uhrzeit": prep.timestamps[imax].strftime("%H:%M:%S")}
    if yield_idx is not None:
        kv["yield"] = {"idx": yield_idx, "y": float(y[yield_idx]), "F": float(force[yield_idx]),
                       "t": float(t[yield_idx]), "schwelle": cfg.yield_threshold,
                       "uhrzeit": prep.timestamps[yield_idx].strftime("%H:%M:%S")}
        kv["ratio"] = ymax / float(y[yield_idx])
    else:
        kv["yield"] = None
        kv["ratio"] = None
        if ep_on:
            _warn(warnings, "4.4", "Kein Fliessbeginn gefunden: die Abweichung zur Geraden überschreitet die Schwelle "
                                   + ("vor der ersten Lastspitze" if progressive else "vor dem Maximum") + " nie.")
    kv["ep"] = {"setting": cfg.elastic_plastic, "on": ep_on, "progressive": progressive,
                "rise_end": rise_end, "last_peak": last_peak}
    if break_idx is not None:
        yb = float(y[break_idx])
        kv["break"] = {"idx": break_idx, "drop_idx": drop_idx, "y": yb, "F": float(force[break_idx]),
                       "t": float(t[break_idx]), "uhrzeit": prep.timestamps[break_idx].strftime("%H:%M:%S")}
        kv["drop"] = {"abs": ymax - yb, "abs_F": float(force[imax] - force[break_idx]),
                      "pct": (ymax - yb) / ymax * 100.0, "dauer": float(t[break_idx] - t[imax])}
    else:
        kv["break"] = None
        kv["drop"] = None
        _warn(warnings, "4.6", "Kein Bruch erkannt: die Kraft fällt nie unter das untere Bruchkriterium. "
                               "Der aktive Abschnitt endet am letzten Messpunkt.", "info")
    # Haltezeit: zusammenhaengender Abschnitt um das Maximum über der Halteschwelle (Einbrüche beenden ihn)
    kv["hold"] = {"schwelle": cfg.hold_threshold, "grenze": cfg.hold_threshold * ymax,
                  **hold_run(t, y, imax, cfg.hold_threshold * ymax)}
    # Plateau: letzte 20 % der Zeit bis zum Maximum, gezählt ab dem Kraftanstieg t0 (wie tmax und die Dehnung)
    tm = float(t[imax])
    t_ref = max(float(t0), 0.0)
    t_von = t_ref + PLATEAU_FRACTION * (tm - t_ref)
    pm = (t >= t_von) & (t <= tm)
    kv["plateau"] = {"t_von": t_von, "t_bis": tm, "t_ref": t_ref, "anteil": PLATEAU_FRACTION,
                     "mittel": float(y[pm].mean()) if (pm.any() and tm > t_ref) else None}
    kv["phases"] = None  # wird unten gefuellt
    kv["break_duration_text"] = (f"< {fmt(prep.dt, 1, 's')} (ein Abtastintervall, bei {fmt(prep.rate_hz, 1, 'Hz')} "
                                 f"nicht aufgelöst)") if break_idx is not None else "–"
    if a0:
        kv["Rm"] = ymax
    if strain is not None:
        # Gesamtdehnungen unter Last (ISO 6892-1: Agt bei Höchstkraft, At beim Bruch) und die plastischen Anteile
        # Ag = Agt − y_max/m_E, A = At − y_Bruch/m_E (Extensometerverfahren: der elastische Anteil wird abgezogen).
        # m_E ist die Steigung des linearen Abschnitts in derselben Dehnung (dy/dε = k·L0/v), also dieselbe
        # Nachgiebigkeit wie in der gemessenen Dehnung.
        # Ohne Einteilung elastisch/plastisch gibt es keinen elastischen Anteil abzuziehen: Ag und A entfallen.
        m_e = e_mod if (fit.k > 0 and ep_on) else None
        agt = float(strain[imax] * 100)
        at = float(strain[break_idx] * 100) if break_idx is not None else None
        kv["strain_max_pct"] = agt                 # alter Schlüssel, = Agt
        kv["strain_break_pct"] = at                # alter Schlüssel, = At
        kv["Agt_pct"] = agt
        kv["At_pct"] = at
        kv["Ag_pct"] = agt - 100.0 * ymax / m_e if m_e else None
        kv["A_pct"] = (at - 100.0 * float(y[break_idx]) / m_e) if (m_e and at is not None) else None
        kv["E_fit"] = e_mod                         # MPa (Spannung) bzw. N (Kraft) je Dehnung 1
        kv["strain_from"] = "channel" if from_channel else "time"
        if comp:
            kv["compliance_mm_kn"] = cfg.compliance_mm_kn

    # 4.8 scheinbarer Modul
    e_schein = None
    if v and l0 and a0 and e_mod:
        e_schein = e_mod / 1000.0
    kv["E_schein_GPa"] = e_schein

    # ISO 6892-1: Rp, Rt, ReH/ReL, Z, A(Lu), wahre Kurve, n (nur mit Dehnung und Spannung, nicht bei fortschreitendem Versagen)
    res_iso = _iso_values(cfg, kv, t, y, force, strain, e_mod, fit, imax, a0, l0, resolution, ep_on, progressive, warnings,
                          prep.timestamps)
    true_c = res_iso.pop("_true", None)

    # 5.4 Vergleich innerhalb der Vergleichsgruppe
    reference = alloys_mod.find(alloy_list, cfg.material_ref)
    group = cfg.compare_group or (reference.category if reference else alloys_mod.DEFAULT_GROUP)
    group_list = alloys_mod.select_group(alloy_list, group)
    comparison = None
    ref_cmp = None
    if a0:
        ys = kv["yield"]["y"] if kv["yield"] else None
        rp_like = (kv.get("Rp02") or {}).get("y") if (cfg.displacement_source == "probe" and (cfg.rp_offset_pct or 0.2) == 0.2) else None
        comparison = alloys_mod.compare(ymax, ys, float(force[imax]), group_list, group, rp02=rp_like)
        ref_cmp = alloys_mod.reference_comparison(ymax, ys, e_schein, reference, rp02=rp_like)
    if reference is not None and not a0:
        ref_cmp = alloys_mod.reference_comparison(None, None, None, reference)
        # Rueckrechnung: Flaeche, bei der Fmax genau dem Rm des Referenzwerkstoffs entspraeche
        ref_cmp["A_needed_mm2"] = float(force[imax]) / reference.rm
        ref_cmp["d_equiv_mm"] = math.sqrt(4.0 * ref_cmp["A_needed_mm2"] / math.pi)

    # --- 7 Pflichtwarnungen ---------------------------------------------------------
    if not a0:
        _warn(warnings, "7.1", TEXT_7_1)
    if e_schein is not None or cfg.displacement_source != "probe":
        if cfg.displacement_source != "probe":
            _warn(warnings, "7.2", TEXT_7_2)
    if e_schein is not None and group_list:
        emin, emax = alloys_mod.e_range(group_list)
        if e_schein < 0.5 * emin:
            _warn(warnings, "7.2", f"Scheinbarer Modul {fmt(e_schein, 1, 'GPa')} liegt um mehr als die Hälfte unter "
                                   f"dem Bereich der Vergleichsgruppe {group} ({fmt(emin, 1)} bis {fmt(emax, 1, 'GPa')}). "
                                   "Das ist die Nachgiebigkeit des Aufbaus, nicht der Werkstoff.")
    _warn(warnings, "7.3", TEXT_7_3, "info")
    if ep_on:
        _warn(warnings, "7.4", TEXT_7_4.format(thr=pct(cfg.yield_threshold) + (" von Rm" if a0 else " von Fmax")), "info")
    else:
        _warn(warnings, "7.4", (TEXT_7_4_AUTO if cfg.elastic_plastic == "auto" else TEXT_7_4_OFF).format(n=len(pk_idx)),
              "info")
    if not v:
        _warn(warnings, "7.5", TEXT_7_5)
    shape = SHAPES.get(cfg.shape, {}) if cfg.specimen_mode == "norm" else {}
    h = cfg.thickness_mm if cfg.section == "rechteckig" else None
    if shape.get("norm") == "ISO 527-2" and h is not None and h < 1.0:
        _warn(warnings, "7.6", "Dicke unter 1 mm bei einer Probenform nach ISO 527-2: ISO 527-2 schliesst Folien und "
                               "Platten unter 1 mm aus, dafür gilt ISO 527-3. Für Metalle ist ISO 6892-1 zuständig. "
                               "Die Geometrie bleibt benutzbar, nur der Normbezug stimmt nicht.")
    elif shape.get("norm") == "ISO 527-2":
        _warn(warnings, "7.6", "ISO 527-2 gilt für Kunststoffe. Für metallische Werkstoffe ist ISO 6892-1 zuständig.", "info")
    if shape.get("h_max") is not None and h is not None and h >= shape["h_max"]:
        _warn(warnings, "7.6", f"Dicke {fmt(h, 2, 'mm')} bei {cfg.shape}: die Norm {shape['norm']} gilt für Dicken "
                               f"unter {fmt(shape['h_max'], 0, 'mm')}. Der Normbezug stimmt nicht.")
    if shape and reference is not None and shape.get("werkstoffe") and reference.category not in shape["werkstoffe"]:
        _warn(warnings, "7.6", f"Die Probenform {cfg.shape} ({shape.get('norm') or 'ohne Norm'}) ist für "
                               f"{', '.join(shape['werkstoffe'])} gedacht, der Referenzwerkstoff gehört zu "
                               f"{reference.category}. Die Geometrie bleibt benutzbar, nur der Normbezug stimmt nicht.",
              "info")
    dev = cfg.norm_deviations()
    if dev:
        _warn(warnings, "3.1", f"Masse weichen von der Normprobe {cfg.shape} ab: {'; '.join(dev)}.", "info")
    if cfg.specimen_mode == "manuell":
        _warn(warnings, "3.1", "Manuelle Probenabmessungen, kein Normbezug.", "info")
    _warn(warnings, "7.7", f"Zeitangaben tragen die Unsicherheit eines Abtastintervalls (≈ {fmt(prep.dt, 1, 's')}). "
                           "Der Bruchvorgang selbst ist nicht aufgelöst.", "info")
    # Einheiten (1.4)
    if not f.force_unit_confirmed:
        _warn(warnings, "1.4", f"Krafteinheit '{f.force_unit}' (Code {f.force_unit_code}) ist unbestätigt.")
    plaus = f.plausibility_warning()
    if plaus:
        _warn(warnings, "1.4", plaus, "error")

    device = {
        "model": f.model_name, "serial": f.serial_number, "comment": f.comment,
        "operator_dept": f.meta_text("operator_dept"), "operator_name": f.meta_text("operator_name"),
        "condition": f.meta_text("condition_name"),
        "force_unit": f.force_unit, "force_unit_code": f.force_unit_code,
        "force_unit_confirmed": f.force_unit_confirmed,
        "displacement_unit": f.displacement_unit, "displacement_unit_code": f.displacement_unit_code,
        "displacement_unit_confirmed": f.displacement_unit_confirmed,
        "displacement_all_zero": bool(np.all(prep.displacement == 0)),
        "start": prep.timestamps[0].strftime("%d.%m.%Y %H:%M:%S"),
        "end": prep.timestamps[-1].strftime("%d.%m.%Y %H:%M:%S"),
        "date": prep.timestamps[0].strftime("%d.%m.%Y"),
        "resolution": prep.resolution,
        "origin": getattr(f, "origin", None),      # I-03: aus einem Datensatz (sonst None = .flps-Datei)
    }
    if device["origin"]:
        o = device["origin"]
        if o.get("time_from") == "elongation":
            _warn(warnings, "I-03", "Aus einem Datensatz: die Zeitachse ist aus dem Weg und der Prüfgeschwindigkeit "
                                    "berechnet (t = Σ|ΔL| / v); Dehnung und Modul folgen dem gemessenen Weg.", "info")
        for n in o.get("notes") or []:
            _warn(warnings, "I-03", str(n) + ".", "info")

    import os
    res = Result(
        source=f.path, name=os.path.splitext(os.path.basename(f.path))[0] if f.path else "Messung",
        config=cfg, device=device, prep=prep, mode=mode, a0=a0, l0=l0, v_mm_s=v, unit=unit,
        t=t, y=y, force=force, slope=slope, window_points=wp, fit=fit, t0=t0, strain=strain,
        yield_idx=yield_idx, yield_table=yield_table, imax=imax, break_idx=break_idx, drop_idx=drop_idx,
        phases=phases, kv=kv, warnings=warnings, comparison=comparison, e_schein_gpa=e_schein,
        alloys=group_list, all_alloys=alloy_list, reference=reference, ref_cmp=ref_cmp, group=group, true=true_c,
    )
    kv["phases"] = res.phase_bounds()
    # 4.9 Lastspitzen (fortschreitendes Versagen)
    kv["peaks"] = peak_analysis(res)
    if kv["peaks"]["progressive"]:
        _warn(warnings, "4.9", peaks_mod.warning_text(kv["peaks"], bool(a0), fmt), "info")
    seen = {a.name for a in group_list}
    for nm in cfg.extra_refs or []:
        a = alloys_mod.find(alloy_list, nm)
        if a is not None and a.name not in seen:
            res.extras.append(a)
            seen.add(a.name)
    if cfg.unc:
        from . import uncertainty as unc_mod
        try:
            res.unc = unc_mod.evaluate_all(res)
        except ImportError:                                 # SDK fehlt: Auswertung ohne Unsicherheit
            res.unc = None
    res.variables = equation_variables(res)
    if cfg.ext_values:
        F = _labcalc()
        if F is not None:
            F.merge_ext(res.variables, cfg.ext_values)        # Werte anderer Umgebungen (Verbindung)
    if cfg.equations:
        res.equations = evaluate_equations(cfg.equations, res.variables, unc=_unc_opts(res))
    return res


def _unc_opts(r: "Result") -> dict | None:
    """Verfahren der Messunsicherheit für die eigenen Gleichungen (wie für die Kennwerte)."""
    st = (r.unc or {}).get("settings")
    return {"method": st["method"], "p": st["p"], "k": st["k"]} if st else None


# --- Eigene Gleichungen -----------------------------------------------------------------
def _labcalc():
    try:
        from labcalc import formulas
    except ImportError:  # ausserhalb des Hubs gestartet: SDK aus dem Suite-Ordner holen
        import sys
        p = Path(__file__).resolve().parents[3] / "sdk" / "python"
        if not p.is_dir():
            return None
        sys.path.insert(0, str(p))
        try:
            from labcalc import formulas
        except ImportError:
            return None
    return formulas


def equation_variables(r: "Result") -> dict:
    """Kennwerte einer Messung als Variablen für eigene Gleichungen: Name -> {value, unit, label}."""
    kv = r.kv
    v: dict = {}

    def put(name, value, unit, label):
        if value is not None and math.isfinite(float(value)):
            v[name] = {"value": float(value), "unit": unit, "label": label}

    m = kv["max"]
    put("Fmax", m["F"], "N", "Maximalkraft")
    put("tmax", m["t"] - r.t0, "s", "Zeit bis zum Maximum (ab Kraftanstieg)")
    if r.a0:
        put("Rm", kv.get("Rm"), "MPa", "Zugfestigkeit")
    y = kv.get("yield")
    if y:
        put("Fy", y["F"], "N", "Kraft bei Fliessbeginn (Schwelle, keine Rp0,2)")
        if r.a0:
            put("sy", y["y"], "MPa", "Spannung bei Fliessbeginn (Schwelle, keine Rp0,2)")
    br = kv.get("break")
    if br:
        put("Fbreak", br["F"], "N", "Kraft vor dem Bruch")
        if r.a0:
            put("sbreak", br["y"], "MPa", "Spannung vor dem Bruch")
    if kv.get("drop"):
        put("drop", kv["drop"]["pct"], "%", "Abfall Maximum bis Bruch")
    put("hold", kv["hold"]["dauer"], "s", "Haltezeit über der Halteschwelle (zusammenhängend um das Maximum)")
    put("ratio", kv.get("ratio"), "", "Verhältnis Maximum/Fliessbeginn (Schwelle, keine Rp0,2)")
    put("E", r.e_schein_gpa, "GPa", "Elastizitätsmodul (scheinbar)")
    app = "" if r.config.displacement_source == "probe" else " (scheinbar)"
    if kv.get("Rp02"):
        put("Rp02", kv["Rp02"]["y"], "MPa", "Dehngrenze Rp" + app)
    if kv.get("Rt05"):
        put("Rt05", kv["Rt05"]["y"], "MPa", "Rt bei Gesamtdehnung" + app)
    if kv.get("ReH_ReL"):
        put("ReH", kv["ReH_ReL"]["ReH"], "MPa", "Obere Streckgrenze" + app)
        put("ReL", kv["ReH_ReL"]["ReL"], "MPa", "Untere Streckgrenze" + app)
    put("Z", kv.get("Z_pct"), "%", "Brucheinschnürung Z")
    put("A_lu", kv.get("A_lu_pct"), "%", "Bruchdehnung aus Lu")
    if kv.get("r_value"):
        put("r_val", kv["r_value"]["r"], "", "r-Wert (plastisches Dehnungsverhältnis)")
    if kv.get("n_value"):
        put("n_hard", kv["n_value"]["n"], "", "Verfestigungsexponent n" + app)
    put("A0", r.a0, "mm²", "Ausgangsquerschnitt")
    put("L0", r.l0, "mm", "Messlänge")
    put("v", r.config.speed_mm_min, "mm/min", "Prüfgeschwindigkeit")
    put("k", kv["fit"]["k_N_s"], "N/s", "Steigung des linearen Abschnitts")
    if r.strain is not None:
        put("Agt", kv.get("Agt_pct"), "%", "Gesamtdehnung bei Höchstkraft Agt")
        put("Ag", kv.get("Ag_pct"), "%", "plastische Dehnung bei Höchstkraft Ag (Agt ohne elastischen Anteil)")
        put("At", kv.get("At_pct"), "%", "Gesamtdehnung beim Bruch At (unter Last)")
        put("A", kv.get("A_pct"), "%", "Bruchdehnung A (At ohne elastischen Anteil beim Bruch)")
    w = work_to_break(r)
    if w is not None:
        put("Wbreak", w[0], "J", "Arbeit bis zum Bruch " + w[1])
    pk = kv.get("peaks")
    if pk:
        put("npk", pk["n"], "", "Anzahl Lastspitzen (je mit Lastabfall ≥ Δ danach)")
        if pk["n"] >= 2:
            for e in pk["list"][:peaks_mod.MAX_VARS]:
                put(f"Fpk{e['nr']}", e["F"], "N", f"Kraft der Lastspitze {e['nr']}")
            fit = pk.get("fit") or {}
            xs = f"x = {pk['x_label']} in {pk['x_unit']}"
            for m, tag, name in (("line", "L", "Gerade y = a + b·x"), ("exp", "E", "Exponentialfunktion y = a·exp(b·x)")):
                d = fit.get(m)
                if d and d.get("ok"):
                    put(f"pk{tag}a", d["a"], d["a_unit"], f"Spitzenlasten, {name}: a ({xs})")
                    put(f"pk{tag}b", d["b"], d["b_unit"], f"Spitzenlasten, {name}: b ({xs})")
                    put(f"pk{tag}R2", d["r2"], "", f"Spitzenlasten, {name}: R²")
    ref = r.reference
    if ref is not None:
        put("Rm_ref", ref.rm, "MPa", f"Rm von {ref.name}")
        if ref.rp:
            put("Rp_ref", ref.rp, "MPa", f"Rp0,2 von {ref.name}")
        put("A_ref", ref.a_pct, "%", f"Bruchdehnung von {ref.name}")
        put("E_ref", ref.e_gpa, "GPa", f"E-Modul von {ref.name}")
    if r.unc:                                            # Standardunsicherheiten der Kennwerte (gemeinsame Werte, Gleichungen)
        from . import uncertainty as unc_mod
        for name, extra in unc_mod.var_u(r).items():
            if name in v:
                v[name].update(extra)
    return v


def _trapz(y, x) -> float:
    return float(np.trapezoid(y, x)) if hasattr(np, "trapezoid") else float(np.trapz(y, x))


def measured_elongation_mm(r: "Result") -> np.ndarray | None:
    """Gemessene Verlängerung ΔL in mm im aktiven Abschnitt, wenn es sie gibt: nur bei Messungen aus einem Datensatz
    mit Weg- oder Dehnungsspalte (Weg in µm, Code 4). Der Weg einer .flps-Datei ist in keiner Einheit bestätigt."""
    o = r.device.get("origin") or {}
    if not ((o.get("roles") or {}).get("ext") and r.device.get("displacement_unit_code") == 4):
        return None
    sg = float((o.get("geometry") or {}).get("ext_sign") or 1.0)
    return sg * np.asarray(r.prep.displacement[:len(r.t)], dtype=float) / 1000.0


def work_to_break(r: "Result") -> tuple[float, str] | None:
    """Arbeit bis zum Bruch W = ∫ F dL in J, vom ersten Punkt bis zum Bruchpunkt (ohne Bruch: bis zum Ende).

    Mit gemessener Verlängerung (Datensatz mit Weg oder Dehnung) über deren Verlauf, sonst über den Traversenweg
    x = max(t − t0, 0)·v. Ohne beides: None."""
    end = r.break_idx if r.break_idx is not None else len(r.t) - 1
    sel = slice(0, end + 1)
    dl = measured_elongation_mm(r)
    if dl is not None:
        return _trapz(r.force[sel], dl[sel]) / 1000.0, "(aus der gemessenen Verlängerung, ∫F dL)"
    if r.v_mm_s:
        x = np.clip(r.t[sel] - r.t0, 0, None) * r.v_mm_s           # Weg in mm ab Kraftanstieg
        return _trapz(r.force[sel], x) / 1000.0, "(aus dem Traversenweg v·(t − t0))"
    return None


def elongation_path_mm(r: "Result") -> tuple[np.ndarray | None, str | None]:
    """Verlängerung in mm für Arbeitsintegrale (wie work_to_break): die gemessene, sonst der Traversenweg
    x = max(t − t0, 0)·v, sonst (None, None). Zweiter Wert: "gemessen" oder "traverse"."""
    dl = measured_elongation_mm(r)
    if dl is not None:
        return dl, "gemessen"
    if r.v_mm_s:
        return np.clip(r.t - r.t0, 0, None) * r.v_mm_s, "traverse"
    return None, None


def peak_analysis(r: "Result") -> dict:
    """4.9 Lastspitzen im aktiven Abschnitt (flps/peaks.py), Schwelle und Ausschlüsse aus der Konfiguration."""
    path, basis = elongation_path_mm(r)
    res = r.prep.resolution / r.a0 if r.a0 else r.prep.resolution
    dt = r.prep.dt if math.isfinite(r.prep.dt) else None
    frac = r.config.peak_drop_frac
    if not (frac and 0 < frac < 1):
        frac = peaks_mod.DEFAULT_DROP_FRAC
    pk = peaks_mod.evaluate(r.t, r.y, r.force, ymax=float(r.y[r.imax]), resolution=res, frac=frac, t0=r.t0,
                            v_mm_s=r.v_mm_s, l0=r.l0, a0=r.a0, path_mm=path, work_basis=basis, dt=dt,
                            exclude=r.config.peak_fit_exclude, unit=r.unit)
    pk["x_apparent"] = pk["x_kind"] != "time" and r.config.displacement_source != "probe"
    return pk


def evaluate_equations(defs, variables: dict, lang: str = "de", unc: dict | None = None) -> list:
    F = _labcalc()
    if F is None:
        return []
    from .taken import guard                               # Indexwerte: unpassende Einheiten ablehnen
    return guard(F.evaluate(defs, variables, lang=lang, unc=unc), variables, lang=lang)


def material_label(r: Result) -> str:
    """Werkstoffangabe fuer Ausgaben: Freitext des Benutzers, sonst der gewaehlte Referenzwerkstoff."""
    if r.config.material:
        return r.config.material
    if r.reference is not None:
        return f"{r.reference.name} (Referenz, nicht gemessen)"
    return ""


def device_label(r: Result, sep: str = ", ") -> str:
    """Gerät für die Ausgaben: das auf der Seite gewählte (ohne Seriennummer), sonst die Angabe aus der Datei."""
    d = r.device
    if d.get("chosen"):
        import labdevice
        return labdevice.sentence(d["chosen"], "de", tex=False)
    return f"{d['model']}{sep}SN {d['serial']}"


def specimen_label(r: Result, lang: str = "de") -> str:
    c = r.config
    en = lang == "en"

    def mm(v):                                    # decimal point in English
        s = fmt(v, 2, "mm")
        return s.replace(",", ".") if en else s
    if c.specimen_mode == "manuell" or c.shape == MANUAL_SHAPE:
        base = "Manual" if en else "Manuell"
    else:
        base = c.shape
    if c.section == "rund":
        return f"{base}, {'round' if en else 'rund'} d = {mm(c.diameter_mm)}"
    if c.section == "rohr":
        return f"{base}, {'tube' if en else 'Rohr'} D = {mm(c.outer_d_mm)}, t = {mm(c.wall_mm)}"
    parts = []                                    # a shape given only by its cross-section has neither width nor thickness
    if c.width_mm:
        parts.append(f"b = {mm(c.width_mm)}")
    if c.thickness_mm:
        parts.append(f"{'thickness' if en else 'Dicke'} {mm(c.thickness_mm)}")
    return base + (", " + ", ".join(parts) if parts else "")


def _clean(o):
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    if isinstance(o, (np.floating,)):
        o = float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def result_to_dict(r: Result, include_series: bool = True, lang: str = "de") -> dict:
    d = {
        "source": r.source, "name": r.name, "config": r.config.to_dict(), "device": r.device,
        "mode": r.mode, "unit": r.unit, "a0": r.a0, "a0_source": r.config.area_source(), "l0": r.l0,
        "v_mm_s": r.v_mm_s, "t0": r.t0, "window_points": r.window_points,
        "kv": r.kv, "warnings": r.warnings, "comparison": r.comparison,
        "yield_table": r.yield_table, "e_schein_gpa": r.e_schein_gpa,
        "group": r.group, "reference": r.ref_cmp, "shape_info": r.shape_info,
        "material_label": material_label(r),
        "extras": [a.name for a in r.extras],
        "equations": list(r.equations),
        "variables": [{"name": k, **v} for k, v in r.variables.items()],
    }
    if r.unc:
        d["unc"] = r.unc
    if include_series:
        d["series"] = {
            "t": np.round(r.t, 4), "y": r.y, "F": r.force,
            "strain": r.strain if r.strain is not None else None,
            "phase": r.phases[:len(r.t)],
            "line": r.fit.k * r.t + r.fit.q,
        }
        if r.true:                                     # wahre Spannung und Dehnung bis zur Höchstkraft
            d["series"]["true_stress"] = r.true["stress"]
            d["series"]["true_strain"] = r.true["strain"]
    d = _clean(d)
    if lang == "en":                                   # Hinweise und feste Texte der Seite auf Englisch (Kopie, r bleibt deutsch)
        from .warn_en import translate as tx
        for w in d["warnings"]:
            w["text"] = tx(w["text"], "en")
        c = d.get("comparison")
        if c:
            for k in ("criterion", "ratio_basis", "hinweis"):
                c[k] = tx(c.get(k), "en")
        ref = d.get("reference")
        if ref and ref.get("d_rp_basis"):
            ref["d_rp_basis"] = tx(ref["d_rp_basis"], "en")
        d["kv"]["break_duration_text"] = tx(d["kv"].get("break_duration_text"), "en")
        d["a0_source"] = tx(d.get("a0_source"), "en")
        from .warn_en import translate_label as tl
        for v in d.get("variables") or []:
            v["label"] = tl(v.get("label"), "en")
        fit = ((d["kv"].get("peaks") or {}).get("fit") or {})
        if fit.get("reason"):
            fit["reason"] = tx(fit["reason"], "en")
    return d
