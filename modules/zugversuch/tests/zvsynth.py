"""Synthetic tensile curves for tests (no real measurements): stress/strain columns turned into a measurement by
flps.dataset.make_raw, exactly as a dataset import does."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (str(ROOT), str(ROOT.parents[1] / "sdk" / "python")):
    if p not in sys.path:
        sys.path.insert(0, p)

import labdataset as DSET  # noqa: E402
from flps import analyse  # noqa: E402
from flps import dataset as ZD  # noqa: E402
from flps.parser import parse_bytes  # noqa: E402

A0, L0, V = 20.0, 50.0, 5.0
E = 200000.0


def make(eps, sig, name="x", noise=0.0, geo=None, roles=None, ext_unit="%", cols_extra=None):
    """-> (raw bytes, file name, config dict)"""
    rng = np.random.default_rng(1)
    e = np.asarray(eps) * 100 + (rng.normal(0, noise, len(eps)) if noise else 0)
    cols = [{"key": "e", "name": "Dehnung", "unit": ext_unit, "values": e},
            {"key": "s", "name": "Spannung", "unit": "MPa", "values": np.asarray(sig)}] + (cols_extra or [])
    ds = DSET.from_columns(name, cols)
    return ZD.make_raw(ds, roles or {"load": "s", "ext": "e"},
                       geo or {"a0_mm2": A0, "l0_mm": L0, "speed_mm_min": V, "displacement_source": "probe"},
                       {"share": "s-0", "title": name, "version": 1, "created": "2026-01-01T00:00:00"})


def run(eps, sig, name="x", noise=0.0, geo=None, roles=None, cfgkw=None, ext_unit="%", alloys=None):
    raw, nm, c = make(eps, sig, name, noise, geo, roles, ext_unit)
    f = parse_bytes(raw, nm)
    cfg = analyse.Config.from_dict({**c, **(cfgkw or {})})
    return analyse.run(f, cfg, alloys if alloys is not None else [])


def steel(n=3000):
    """E = 200 GPa, ReH 300 / ReL 280 with Lueders plateau to 2 %, hardening to 450 MPa, necking from 18 %."""
    eps = np.linspace(0, 0.25, n)
    ey = 300 / E
    sig = np.where(eps <= ey, E * eps, 0)
    lud = (eps > ey) & (eps <= 0.02)
    sig = np.where(lud, 280 + 20 * np.exp(-(eps - ey) / 0.0003), sig)
    sig = np.where(eps > 0.02, 280 + (450 - 280) * (1 - np.exp(-(eps - 0.02) / 0.05)), sig)
    s18 = sig[np.searchsorted(eps, 0.18)]
    sig = np.where(eps > 0.18, s18 - (eps - 0.18) / 0.07 * 120, sig)
    return eps, sig


def with_break(eps, sig):
    return np.append(eps, [eps[-1] + 1e-5, eps[-1] + 2e-5]), np.append(sig, [1.0, 0.5])
