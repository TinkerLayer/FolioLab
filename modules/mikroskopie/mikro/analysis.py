"""Ein Bild mit seinem Arbeitsstand auswerten: Protokoll anwenden, Auswahlen messen, Partikel analysieren.

Der Arbeitsstand (``state``) kommt aus der Oberflaeche und wird im Bericht als Quelle gespeichert:
  {"pipeline": [...], "slice": 0, "display": {"min", "max", "lut"}, "calib": {"pw", "ph", "unit"} | None,
   "rois": [{..., "name"}], "particles": {params} | None, "region": roi | None,
   "scalebar": false | true | {"len", "pos", "color", "thick", "font", "label", "box"}}
Der Massstabsbalken wird in charts.scalebar_opts gelesen (ältere Stände mit true/false bleiben gültig).
"""
from __future__ import annotations

import json
import threading
from collections import OrderedDict
from dataclasses import dataclass, field

import numpy as np

from . import grain as GR
from . import measure as M
from . import ops
from . import phases as PH
from .imageio import Calib, Stack


@dataclass
class Analysis:
    name: str
    orig: Stack                     # Originalbild (fuer Typ und Quellenangabe)
    proc: ops.Proc
    slice: int
    img: np.ndarray                 # aktuelles 2D-Bild (bzw. H×W×3)
    pre: np.ndarray | None          # Graustufen vor der Schwelle (2D) oder None
    calib: Calib
    state: dict
    measurements: list = field(default_factory=list)
    part: dict | None = None
    grain: dict | None = None       # Korngrösse (grain.analyze)
    phases: dict | None = None      # Phasenanteile (phases.analyze)

    @property
    def kind(self) -> str:
        return self.proc.stack.kind

    @property
    def intensity(self) -> np.ndarray:
        """Bild fuer Intensitaetsmessungen: vor der Schwelle, sonst das aktuelle."""
        return self.pre if self.pre is not None else self.img


# ----------------------------------------------------------------------------- Zwischenspeicher
# Das Protokoll (Filter, Schwelle, Wasserscheide) ist der teure Teil. Jede Messung, jeder Partikellauf, Export und
# Bericht fuer denselben Stand nutzt das Ergebnis wieder. Schluessel: das Bildobjekt, das Protokoll und die Sprache der
# Schrittnamen. Das Bildobjekt wird im Eintrag festgehalten, damit seine id() nicht neu vergeben wird.
_CACHE: "OrderedDict" = OrderedDict()
_CACHE_LOCK = threading.Lock()
CACHE_MAX_BYTES = 600 * 1024 * 1024
CACHE_MAX_ENTRIES = 8


def _proc_bytes(p: ops.Proc) -> int:
    return int(p.stack.data.nbytes) + (int(p.pre.nbytes) if p.pre is not None else 0)


def cached_apply(stack: Stack, pipeline: list | None, lang: str = "de") -> ops.Proc:
    """ops.apply mit Zwischenspeicher. Das Ergebnis darf nicht veraendert werden."""
    pipeline = pipeline or []
    if not pipeline:
        return ops.apply(stack, pipeline, lang)             # nichts zu rechnen
    key = (id(stack), json.dumps(pipeline, sort_keys=True, default=str), lang)
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit is not None:
            _CACHE.move_to_end(key)
            return hit[1]
    proc = ops.apply(stack, pipeline, lang)
    size = _proc_bytes(proc)
    if size <= CACHE_MAX_BYTES:
        with _CACHE_LOCK:
            _CACHE[key] = (stack, proc, size)
            while len(_CACHE) > CACHE_MAX_ENTRIES or sum(v[2] for v in _CACHE.values()) > CACHE_MAX_BYTES:
                _CACHE.popitem(last=False)
    return proc


def cache_drop(stack: Stack | None = None) -> None:
    """Eintraege eines Bildes (oder alle) verwerfen."""
    with _CACHE_LOCK:
        for k in [k for k, v in _CACHE.items() if stack is None or v[0] is stack]:
            _CACHE.pop(k, None)


def run(stack: Stack, state: dict | None, lang: str = "de", with_particles: bool = True) -> Analysis:
    state = state or {}
    proc = cached_apply(stack, state.get("pipeline") or [], lang)
    st = proc.stack
    s = min(max(int(state.get("slice") or 0), 0), st.slices - 1)
    img = st.data[s]
    pre = proc.pre[min(s, proc.pre.shape[0] - 1)] if proc.pre is not None else None
    if pre is not None and pre.shape[:2] != img.shape[:2]:  # nach der Schwelle zugeschnitten/gedreht
        pre = None
    calib = Calib.from_dict(state.get("calib")) if state.get("calib") else st.calib
    if state.get("calib") and sum(1 for p in state.get("pipeline") or [] if p.get("op") == "rotate") % 2:
        # Kalibrierung gilt fuer das Original; nach einer ungeraden Zahl von 90°-Drehungen sind x und y vertauscht
        calib = Calib(calib.ph, calib.pw, calib.unit, calib.square_assumed)
    a = Analysis(name=stack.name, orig=stack, proc=proc, slice=s, img=img, pre=pre, calib=calib, state=state)
    for i, roi in enumerate(state.get("rois") or [], 1):
        roi = roi if roi and roi.get("type") not in (None, "image") else None   # None: ganzes Bild
        row = M.measure(a.intensity, roi, calib)
        if st.kind == "binary" and img.ndim == 2 and (roi is None or roi.get("type") in M.AREA_TYPES):
            # Flaechenanteil der Auswahl, der im Binaerbild Vordergrund ist (% Area, Phasenanteil). Die Grauwerte
            # (Mean, ...) stammen weiter aus dem Bild vor der Schwelle.
            m = M.full_mask(roi, img.shape)
            row["AreaFraction"] = float((img[m] > 0).mean() * 100.0) if m.any() else None
        row["Label"] = (roi or {}).get("name") or (f"ROI {i}" if roi else "Ganzes Bild")
        a.measurements.append(row)
    if with_particles and state.get("particles") is not None:
        if st.kind != "binary":
            raise ops.OpError("Die Partikelanalyse braucht ein Binärbild. Zuerst Binär ▸ Schwelle anwenden.")
        a.part = M.particles(img > 0, a.intensity, calib, state.get("particles"), state.get("region"))
    if state.get("grain") is not None:
        if st.kind != "binary" or img.ndim != 2:
            raise ops.OpError("Die Korngrösse braucht ein Binärbild (Korngrenzen bzw. Körner). Zuerst Binär ▸ Schwelle anwenden.")
        a.grain = GR.analyze(img, calib, state["grain"], (state["grain"] or {}).get("region"))
    if state.get("phases") is not None:
        a.phases = PH.analyze(a.intensity, state["phases"], (state["phases"] or {}).get("region"))
    return a


def display_for_pre(a: Analysis) -> dict:
    """Anzeigebereich fuer das Bild vor der Schwelle (0,35 % gesaettigt), LUT aus dem Arbeitsstand."""
    v = a.intensity
    if v.ndim == 3:
        return {"min": 0, "max": 255}
    lo, hi = np.nanpercentile(v, [0.175, 99.825])
    return {"min": float(lo), "max": float(hi), "lut": (a.state.get("display") or {}).get("lut", "grays")}
