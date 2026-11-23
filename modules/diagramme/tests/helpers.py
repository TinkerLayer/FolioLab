"""Shared test data and small helpers."""
import shutil
import tempfile
from pathlib import Path

import numpy as np


def line_table(n=40, seed=1):
    rng = np.random.default_rng(seed)
    x = np.linspace(1, 10, n)
    y = 2.0 + 0.5 * x + rng.normal(0, 0.2, n)
    z = np.sin(x) + 2
    u = rng.uniform(0.1, 0.3, n)
    return {"id": "t1", "name": "Lauf", "columns": [
        {"key": "x", "name": "Zeit", "unit": "s", "values": x.tolist()},
        {"key": "y", "name": "Kraft", "unit": "N", "u": "u", "values": y.tolist()},
        {"key": "z", "name": "Weg", "unit": "mm", "values": z.tolist()},
        {"key": "u", "name": "u(F)", "unit": "N", "values": u.tolist()},
        {"key": "cat", "name": "Gruppe", "dtype": "text", "values": (["A", "B", "C", "D"] * n)[:n]}]}


def grid_table():
    gx, gy = np.meshgrid(np.linspace(0, 4, 21), np.linspace(0, 3, 16))
    gz = np.sin(gx) * np.cos(gy)
    return {"id": "t2", "name": "Raster", "columns": [
        {"key": "gx", "name": "X", "values": gx.ravel().tolist()},
        {"key": "gy", "name": "Y", "values": gy.ravel().tolist()},
        {"key": "gz", "name": "Z", "values": gz.ravel().tolist()},
        {"key": "gu", "name": "U", "values": (-gy).ravel().tolist()},
        {"key": "gv", "name": "V", "values": gx.ravel().tolist()}]}


T = {"table": "t1", "x": "x", "y": "y"}
G = {"table": "t2", "x": "gx", "y": "gy", "z": "gz"}
F = {"table": "t2", "x": "gx", "y": "gy", "u": "gu", "v": "gv"}
XYZ = {"table": "t1", "x": "x", "y": "y", "z": "z"}
YS = {"table": "t1", "x": "x", "ys": ["y", "z"]}
ONE = {"table": "t1", "y": "y"}
CAT = {"table": "t1", "x": "cat", "y": "y"}

LAYER_CASES = {
    "line": T, "scatter": {**T, "err": {"y": {"kind": "u"}}}, "step": T, "stem": T, "area": T, "band": {**T, "y2": "z"}, "bar": T, "barh": T,
    "bar_stacked": YS, "area_stacked": YS, "hist": ONE, "ecdf": ONE, "kde": ONE, "box": CAT, "violin": CAT, "strip": CAT, "qq": ONE,
    "bubble": {**T, "size_by": "z"}, "cmap_scatter": {**T, "color_by": "z"}, "hexbin": T, "hist2d": T, "heatmap": G, "contour": G,
    "contourf": G, "quiver": {**F, "opts": {"scale": 8}}, "stream": F, "waterfall": YS, "surface": G, "wireframe": G, "scatter3d": G,
    "polar_line": T, "polar_scatter": T, "ternary_line": XYZ, "ternary_scatter": XYZ, "pie": {"table": "t1", "y": "z", "where": "x < 3"},
    "function": {"formula": "sin(x)", "opts": {"xmin": 0, "xmax": 10}}, "refline": {"opts": {"value": 3}},
    "refband": {"opts": {"from": 1, "to": 2}}, "labels": {"table": "t1", "x": "x", "y": "y", "labels": "cat", "where": "x < 3"},
}


def doc_with(layers, **fig):
    return {"title": "Test", "tables": [line_table(), grid_table()], "figure": {"width_mm": 90, "height_mm": 70, **fig},
            "panels": [{"id": "p1", "layers": layers}]}


def simple_doc(**panel):
    p = {"id": "p1", "layers": [{"id": "l1", "type": "line", "table": "t1", "x": "x", "y": "y", "label": "Kurve"}], **panel}
    return {"title": "Einfach", "tables": [line_table()], "figure": {"width_mm": 90, "height_mm": 70}, "panels": [p]}


def frame_of(x, y, u=None):
    """A layer Frame from arrays."""
    from diagramme.tables import Frame
    c = {"x": np.asarray(x, float), "y": np.asarray(y, float), "row": np.arange(len(x), dtype=float)}
    if u is not None:
        c["yerr_lo"] = c["yerr_hi"] = np.asarray(u, float)
    return Frame(c, len(x))


def fit_spec(model, **kw):
    from diagramme import doc as D
    from diagramme.messages import Notes
    return D._fit({"id": "f1", "layer": "l1", "model": model, **kw}, set(), Notes())


class TempDir:
    def __enter__(self):
        self.path = Path(tempfile.mkdtemp(prefix="diagramme-test-"))
        return self.path

    def __exit__(self, *exc):
        shutil.rmtree(self.path, ignore_errors=True)
