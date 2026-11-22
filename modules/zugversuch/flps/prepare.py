"""Datenaufbereitung (Spezifikation Abschnitt 2)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from .parser import FlpsFile

MIN_POINTS = 10


@dataclass
class Prepared:
    """Alle Messpunkte, inklusive der Leerwerte nach dem Bruch."""
    timestamps: list[datetime]
    t_coarse: np.ndarray      # Sekunden seit Start, sekundengenau (Beleg)
    t_fine: np.ndarray        # verteilte Zeit (fuer jede Rechnung)
    force_raw: np.ndarray     # mit Vorzeichen, wie gespeichert
    force_abs: np.ndarray     # Betrag
    displacement: np.ndarray
    resolution: float         # Anzeigeaufloesung der Kraft (aus ForceDecimalPoint)
    test_type: str            # "Zug" oder "Druck"
    break_index: int | None   # erster Messpunkt des Lastabfalls (0-basiert), None = kein Bruch
    active_end: int           # letzter Index des aktiven Abschnitts (inklusive)
    rate_hz: float
    criteria_ref: float       # Fmax ueber alle Punkte, Bezug der Bruchkriterien
    offset: int = 0           # Zahl der vorn abgeschnittenen Punkte (Zuschnitt); Indizes zählen ab dem Zuschnitt
    n_dropped: int = 0        # Punkte mit nicht endlicher Kraft, entfernt
    n_backwards: int = 0      # Zeitstempel, die rückwärts laufen
    break_mode: str = "auto"  # wie der Bruch bestimmt wurde: auto, fall, manual, none

    @property
    def n_total(self) -> int:
        return len(self.force_abs)

    @property
    def n_active(self) -> int:
        return self.active_end + 1

    @property
    def n_cut(self) -> int:
        return self.n_total - self.n_active

    @property
    def dt(self) -> float:
        return 1.0 / self.rate_hz if self.rate_hz > 0 else float("nan")


def fine_time(timestamps: list[datetime]) -> tuple[np.ndarray, np.ndarray]:
    """Abschnitt 2.2: Gruppen gleicher Zeitstempel, gleichmaessig verteilt."""
    t_start = timestamps[0]
    coarse = np.array([(ts - t_start).total_seconds() for ts in timestamps], dtype=float)
    fine = coarse.copy()
    n = len(coarse)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and timestamps[j + 1] == timestamps[i]:
            j += 1
        size = j - i + 1
        for k in range(size):
            fine[i + k] = coarse[i] + k / size
        i = j + 1
    return coarse, fine


def find_break(force_abs: np.ndarray, ref: float, upper: float, lower: float) -> int | None:
    """Abschnitt 4.6: erster Punkt, dessen Vorgaenger ueber dem oberen und der selbst
    unter dem unteren Kriterium liegt. Rueckgabe: Index dieses Punktes (Lastabfall)."""
    hi, lo = upper * ref, lower * ref
    for i in range(1, len(force_abs)):
        if force_abs[i - 1] > hi and force_abs[i] < lo:
            return i
    return None


def find_break_fall(force_abs: np.ndarray, ref: float, frac: float) -> int | None:
    """Wie die Prüfmaschinen mit Abschaltschwelle: erster Punkt nach dem Maximum, dessen Kraft unter frac · Fmax liegt.
    Der Bruchpunkt ist sein Vorgänger. Rückgabe: Index dieses Punktes oder None."""
    imax = int(np.argmax(force_abs))
    thr = frac * ref
    for i in range(max(imax + 1, 1), len(force_abs)):
        if force_abs[i] < thr:
            return i
    return None


def prepare(f: FlpsFile, break_upper: float = 0.10, break_lower: float = 0.01, *, fall_frac: float | None = None,
            break_at: int | None = None, start: int = 0, end: int | None = None) -> Prepared:
    """fall_frac: Bruch beim ersten Punkt unter fall_frac · Fmax (statt Sprung unter break_lower in einem Schritt).
    break_at: Bruchpunkt von Hand (Index im zugeschnittenen Verlauf, letzter Punkt unter Last). start/end: Zuschnitt
    (Indizes der Datei, end inklusive)."""
    if not f.points:
        raise ValueError("Datei enthaelt keine Messpunkte")
    pts = f.points
    s = max(0, int(start or 0))
    e = len(pts) - 1 if end is None else min(len(pts) - 1, int(end))
    pts = pts[s:e + 1]
    finite = [p for p in pts if np.isfinite(p.force)]
    dropped = len(pts) - len(finite)
    pts = finite
    if len(pts) < MIN_POINTS:
        raise ValueError(f"Zu wenige gültige Messpunkte ({len(pts)}); es braucht mindestens {MIN_POINTS}")
    ts = [p.timestamp for p in pts]
    backwards = sum(1 for a, b in zip(ts, ts[1:]) if b < a)
    coarse, fine = fine_time(ts)
    raw = np.array([p.force for p in pts], dtype=float)
    absf = np.abs(raw)
    disp = np.array([p.displacement for p in pts], dtype=float)

    imax = int(np.argmax(absf))
    test_type = "Zug" if raw[imax] < 0 else "Druck"

    dp = pts[0].force_decimal_point
    resolution = 10.0 ** (-dp) if isinstance(dp, int) and 0 <= dp < 6 else 0.1

    ref = float(absf.max())
    mode = "auto"
    if break_at is not None and 0 <= int(break_at) < len(absf) - 1:
        b, mode = int(break_at) + 1, "manual"
    elif fall_frac and 0 < fall_frac < 1:
        b, mode = find_break_fall(absf, ref, fall_frac), "fall"
    else:
        b = find_break(absf, ref, break_upper, break_lower)
    active_end = b if b is not None else len(absf) - 1

    # Abschnitt 2.3: Messpunkte bis zum Lastabfall / zugehoerige feine Zeit
    t_end = fine[active_end] - fine[0]
    rate = active_end / t_end if t_end > 0 else float("nan")

    return Prepared(
        timestamps=ts, t_coarse=coarse, t_fine=fine, force_raw=raw, force_abs=absf,
        displacement=disp, resolution=resolution, test_type=test_type,
        break_index=b, active_end=active_end, rate_hz=rate, criteria_ref=ref,
        offset=s, n_dropped=dropped, n_backwards=backwards, break_mode=mode if b is not None else "none",
    )
