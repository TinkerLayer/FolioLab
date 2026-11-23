"""Every drawing call goes through `Recorder.call`. When recording is on, the call is also written down as Python source, so
the standalone script export reproduces the figure with plain matplotlib, without Folio Lab."""
from __future__ import annotations

import math

import numpy as np


class Sym:
    """A value together with the source text that makes it in the standalone script."""

    def __init__(self, code: str, value):
        self.code, self.value = code, value


def unwrap(v):
    if isinstance(v, Sym):
        return v.value
    if isinstance(v, list):
        return [unwrap(x) for x in v]
    if isinstance(v, tuple):
        return tuple(unwrap(x) for x in v)
    if isinstance(v, dict):
        return {k: unwrap(x) for k, x in v.items()}
    return v


def _num(v: float) -> str:
    if v != v:
        return "nan"
    if math.isinf(v):
        return "inf" if v > 0 else "-inf"
    return f"{v:.10g}"


class Recorder:
    def __init__(self, on: bool = False):
        self.on = on
        self.lines: list = []          # [(variable or None, source)]
        self._names: dict = {}         # id(object) -> source name
        self._keep: list = []          # keeps recorded objects alive, so an id is never reused
        self._used: set = set()
        self._n = 0
        self.imports: set = set()

    # ---- writing
    def line(self, text: str) -> None:
        if self.on:
            self.lines.append((None, text))

    def bind(self, obj, name: str, code: str):
        """`name = code`, with `obj` known under that name from now on."""
        if self.on:
            self._names[id(obj)] = name
            self._keep.append(obj)
            self._used.add(name)
            self.lines.append((name, code))
        return obj

    def _register(self, obj, name: str) -> None:
        if obj is None or isinstance(obj, (int, float, str, bool, np.ndarray)):
            return
        self._names[id(obj)] = name
        self._keep.append(obj)
        if isinstance(obj, (list, tuple)):
            for i, x in enumerate(obj[:64]):
                self._register(x, f"{name}[{i}]")
        elif isinstance(obj, dict):
            for k, x in list(obj.items())[:32]:
                self._register(x, f"{name}[{k!r}]")

    def code(self, v) -> str:
        if isinstance(v, Sym):
            return v.code
        if id(v) in self._names and not isinstance(v, (int, float, str, bool, type(None))):
            name = self._names[id(v)]
            self._used.add(name.split("[")[0])
            return name
        if isinstance(v, np.bool_):
            return repr(bool(v))
        if v is None or isinstance(v, (bool, str)):
            return repr(v)
        if isinstance(v, (int, np.integer)):
            return str(int(v))
        if isinstance(v, (float, np.floating)):
            return _num(float(v))
        if isinstance(v, np.ndarray):
            if v.dtype.kind in "fiub":
                return "np.array(" + self._nested(v.astype(float).tolist()) + ")"
            return "np.array(" + repr(v.tolist()) + ")"
        if isinstance(v, (list, tuple)):
            body = ", ".join(self.code(x) for x in v)
            if isinstance(v, tuple):
                return "(" + body + ("," if len(v) == 1 else "") + ")"
            return "[" + body + "]"
        if isinstance(v, dict):
            return "{" + ", ".join(f"{k!r}: {self.code(x)}" for k, x in v.items()) + "}"
        raise TypeError(type(v).__name__)

    def _nested(self, v) -> str:
        if isinstance(v, list):
            return "[" + ",".join(self._nested(x) for x in v) + "]"
        return _num(v)

    def _text(self, obj, method, a, k) -> str:
        args = [self.code(x) for x in a] + [f"{n}={self.code(x)}" for n, x in k.items()]
        owner = obj.code if isinstance(obj, Sym) else self.code(obj)
        return f"{owner}.{method}({', '.join(args)})"

    # ---- calling
    def call(self, obj, method: str, *a, **k):
        fn = obj.value if isinstance(obj, Sym) else obj
        for part in method.split("."):
            fn = getattr(fn, part)
        out = fn(*[unwrap(x) for x in a], **{n: unwrap(x) for n, x in k.items()})
        if self.on:
            try:
                text = self._text(obj, method, a, k)
            except TypeError:
                self.lines.append((None, f"# {method}: not reproducible in this script"))
                return out
            self._n += 1
            var = f"r{self._n}"
            self._register(out, var)
            self.lines.append((var, text))
        return out

    def new(self, cls_name: str, cls, *a, **k):
        """An object made outside an axes (a collection, a proxy artist)."""
        obj = cls(*[unwrap(x) for x in a], **{n: unwrap(x) for n, x in k.items()})
        if self.on:
            self._n += 1
            var = f"o{self._n}"
            args = [self.code(x) for x in a] + [f"{n}={self.code(x)}" for n, x in k.items()]
            self.imports.add(cls_name)
            self._register(obj, var)
            self._used.add(var)
            self.lines.append((var, f"{cls_name}({', '.join(args)})"))
        return obj

    def source(self) -> str:
        out = []
        for var, text in self.lines:
            if var is None:
                out.append(text)
            elif var in self._used:
                out.append(f"{var} = {text}")
            else:
                out.append(text)
        return "\n".join(out)
