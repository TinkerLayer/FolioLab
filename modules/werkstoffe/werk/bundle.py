"""Ergebnisse für den Berichtseditor (Format folio-lab-bundle/1).

Ein Bericht besteht aus Abschnitten {"tool", "req"}; jeder wird mit demselben Werkzeug wie auf der Seite gerechnet
(tools.run) und schreibt Abbildungen, Tabellen, Werte, Daten, Quellen und Methodentext. Werte, die aus der
Werkstoffdatenbank, der Literatur oder einem Modell stammen, sind in Bildunterschrift und Text als solche benannt.
"""
from __future__ import annotations

import math
import re

import labcite
from labbundle import _UNI, Bundle, booktabs, num, slugify, step_tag, tex_escape

from . import charts as CH
from . import figparts as FP
from . import laminate as LMN
from . import refs as RF
from . import tools as T
from . import valuecat as VC

_EXTRA = {"ε̇": r"$\dot\varepsilon$", "η": r"$\eta$", "κ": r"$\kappa$", "½": r"$\frac{1}{2}$", "⅓": r"$\frac{1}{3}$",
          "⅔": r"$\frac{2}{3}$", "ϑ": r"$\vartheta$", "Θ": r"$\Theta$", "′": "'", "″": r"\ensuremath{^{\prime\prime}}", "⁄": "/", "Å": r"\AA{}", "≠": r"$\neq$",
          "₁₂": r"$_{12}$"}

NAMES = {
    "auswahl": ("Werkstoffauswahl", "Material selection"), "karten": ("Werkstoffvergleich", "Material comparison"),
    "kristall": ("Kristallstruktur", "Crystal structure"), "struktur": ("Werkstoffstruktur", "Material structure"), "gitter": ("Gittermodell", "Lattice model"), "xrd": ("Röntgenbeugung", "X-ray diffraction"),
    "phasen": ("Zustandsdiagramm", "Phase diagram"), "stahl": ("Stahl", "Steel"), "laminat": ("Laminat", "Laminate"),
    "ermuedung": ("Ermüdung", "Fatigue"), "weibull": ("Weibull-Statistik", "Weibull statistics"),
    "bruch": ("Bruchmechanik", "Fracture mechanics"), "haerte": ("Härte und Gefüge", "Hardness and microstructure"),
    "korrosion": ("Korrosion", "Corrosion"), "kriechen": ("Kriechen", "Creep"), "elektrochemie": ("Elektrochemie", "Electrochemistry"),
}


def tx(s) -> str:
    s = str(s)
    for k, v in _EXTRA.items():
        s = s.replace(k, "\x00" + str(list(_EXTRA).index(k)) + "\x01")
    out = tex_escape(s)
    return re.sub("\x00(\\d+)\x01", lambda m: _EXTRA[list(_EXTRA)[int(m.group(1))]], out)


_UNI_ONLY = {k: v for k, v in {**_UNI, **_EXTRA}.items() if k not in "<>" and not k.isascii()}


def uni(s: str) -> str:
    """Unicode-Zeichen ausserhalb von $…$ in LaTeX umsetzen (LaTeX-Befehle bleiben unberührt)."""
    parts = re.split(r"(?<!\\)\$", s)
    for i in range(0, len(parts), 2):
        p = parts[i]
        for k in sorted(_UNI_ONLY, key=len, reverse=True):
            if k in p:
                p = p.replace(k, _UNI_ONLY[k])
        parts[i] = p
    return "$".join(parts).replace("$$", "")


def big(v: float, lang: str) -> str:
    """Grosse Zahlen als a·10^n."""
    if v is None:
        return "--"
    if abs(v) < 1e5:
        return num(v, 0, lang)
    e = int(f"{v:e}".split("e")[1])
    m = v / 10 ** e
    return (num(m, 2, lang).rstrip("0").rstrip(",.") if abs(m - round(m)) > 1e-9 else str(int(round(m)))) + f"\\,$\\cdot$\\,10$^{{{e}}}$"


SYM = {"E": "E", "rho": "\\rho", "Rp": "R_p", "KIc": "K_{Ic}", "lambda": "\\lambda", "alpha": "\\alpha", "Rm": "R_m",
       "G": "G", "cp": "c_p", "Tm": "T_m", "nu": "\\nu", "A": "A"}


def idx_tex(expo: dict) -> str:
    """Kennzahl als LaTeX, z. B. {'E': 0.5, 'rho': -1} -> $E^{1/2}/\\rho$."""
    from fractions import Fraction

    def term(p, e):
        f = Fraction(abs(e)).limit_denominator(6)
        s = SYM.get(p, "\\mathrm{" + p + "}")
        return s if f == 1 else f"{s}^{{{f.numerator}/{f.denominator}}}" if f.denominator != 1 else f"{s}^{{{f.numerator}}}"
    num_ = [term(p, e) for p, e in expo.items() if e > 0]
    den = [term(p, e) for p, e in expo.items() if e < 0]
    top = " ".join(num_) or "1"
    if not den:
        return f"${top}$"
    bot = " ".join(den)
    return f"${top}/" + (f"({bot})" if len(den) > 1 else bot) + "$"


def pname(ph: dict, lang: str) -> str:
    return (ph.get("name_en") if lang == "en" and ph.get("name_en") else ph.get("name")) or ph.get("id", "")


LAM_SRC = {"Einstellung": ("Einstellung", "setting"), "Datei": ("aus der Datei", "from the file"),
           "angenommen: Cu Kα1/Kα2": ("nicht in der Datei, Cu Kα1/Kα2 angenommen", "not in the file, Cu Kα1/Kα2 assumed")}


def used_items(sections: list[dict]) -> list[str]:
    """IDs geladener Dateien, die die Abschnitte brauchen (für die Quelle des Bundles)."""
    out = []
    for s in sections:
        r = s.get("req") or {}
        for k in ("item", "ocp_item"):
            if r.get(k) and r[k] not in out:
                out.append(str(r[k]))
        conv = (r.get("convert") or {}).get("table")
        if conv and conv not in out:
            out.append(str(conv))
        for pid in [r.get("phase"), (r.get("opt") or {}).get("phase_ref")] + list((r.get("opt") or {}).get("overlay") or []) \
                + list((r.get("opt") or {}).get("quant_ids") or []) + list((r.get("opt") or {}).get("search_ids") or []):
            if isinstance(pid, str) and pid.startswith("cif:") and pid[4:] not in out:
                out.append(pid[4:])
    return out


def decimal_ticks(fig, lang: str) -> None:
    """Tick labels of the linear axes with the decimal mark of the report language (comma in German) and a true minus.
    Log axes and axes with their own labels (categories, text) keep their formatter."""
    from matplotlib.ticker import ScalarFormatter

    import labstyle
    for ax in fig.axes:
        x = ax.get_xscale() == "linear" and isinstance(ax.xaxis.get_major_formatter(), ScalarFormatter)
        y = ax.get_yscale() == "linear" and isinstance(ax.yaxis.get_major_formatter(), ScalarFormatter)
        if x or y:
            labstyle.comma_ticks(ax, lang, x=x, y=y)


def _only(words: str, part: str) -> str:
    """Wörter der Bildunterschrift, die nur stimmen, solange der Teil gezeigt wird. Der Mechanismus kennt keine
    Klammern in den Wörtern: solche Wörter (etwa eine Formel) bleiben stehen."""
    return words if "{" in words or "}" in words else "{?" + part + "|" + words + "}"


def _draw(fn, *args, **kw):
    """Zeichenfunktion mit ``show`` und ``options`` für eine Abbildung mit Teilen (labcompose)."""
    def make(show=None, options=None):
        return fn(*args, show=show, options=options, **kw)
    return make


def _plain(fn, *args, **kw):
    """Zeichenfunktion für eine Abbildung ohne Teile: neu zeichenbar, als zweites Bild bleibt sie Vektorgrafik."""
    def make(show=None, options=None):
        return fn(*args, **kw)
    return make


class Sec:
    """Sammelt, was ein Abschnitt schreibt."""

    def __init__(self, b: Bundle, lang: str, inc: dict, pid: str, ctx: T.Ctx):
        self.b, self.lang, self.inc, self.pid, self.ctx = b, lang, inc, pid, ctx
        self.m: list[str] = []          # Methodik
        self.r: list[str] = []          # Ergebnisse
        self.vals: list[tuple] = []
        self.own: list[str] = []        # Schlüssel eigener Quellen (Freitext des Nutzers), schon in der Literatur

    @property
    def de(self):
        return self.lang == "de"

    def L(self, de, en):
        return de if self.de else en

    def id(self, s):
        return f"{self.pid}-{s}" if s else self.pid

    def cite(self, keys) -> list[str]:
        if not self.inc.get("citations", True):
            return []
        keys = [keys] if isinstance(keys, str) else list(keys or [])
        out = RF.cite(self.b, [k for k in keys if k not in self.own])
        return out + [k for k in keys if k in self.own and k not in out]

    def own_cite(self, name: str, src: str) -> str:
        """Eigene Quellenangabe (Freitext) als Literatureintrag; gibt den Schlüssel zurück, leer ohne Angabe."""
        if not src or not self.inc.get("citations", True):
            return ""
        key = "own-" + slugify(src, 30)
        if key not in self.own:
            m = re.search(r"https?://\S+", src)
            url = m.group(0).rstrip(".,;)") if m else ""
            title = (src.replace(url, "").strip(" ,;:-") if url else src) or url
            rec = labcite.from_legacy(title, url=url)
            n0 = len(self.b.bib)
            labcite.to_bib(self.b, key, rec)
            _sortkey(self.b, n0, src[:40])
            self.own.append(key)
        return key

    def own_cite_rec(self, name: str, rec) -> str:
        """Structured source record of an own library entry as a literature entry; the key, empty without a usable record."""
        if not rec or not isinstance(rec, dict) or labcite.errors(rec) or not self.inc.get("citations", True):
            return ""
        key = "own-" + slugify(name, 30)
        if key not in self.own:
            n0 = len(self.b.bib)
            labcite.to_bib(self.b, key, rec)
            _sortkey(self.b, n0, name[:40])
            self.own.append(key)
        return key

    def c(self, keys) -> str:
        k = self.cite(keys)
        return f"~\\cite{{{','.join(k)}}}" if k else ""

    def _ticked(self, make, has_parts: bool):
        """Zeichenfunktion für add_figure/add_panel: Dezimalzeichen der Sprache; ohne Teile zählt ``show`` nicht."""
        lang = self.lang

        def draw(show=None, options=None):
            f = make(show=show if has_parts else None, options=options)
            decimal_ticks(f, lang)
            return f
        return draw

    def fig(self, f, id, caption, cites=None, width="0.8", parts=None, options=None, presets=None, name=None, lead=None):
        """``f``: Funktion ``(show=None, options=None)`` (neu zeichenbar, siehe labcompose) oder eine fertige Figur
        (3D-Ansichten; sie kann nur als Bild neben eine andere). Quellen eines Teils stehen nach denen der Abbildung."""
        drawn = hasattr(f, "savefig")
        if not self.inc.get("figures", True):
            if drawn:
                CH.close(f)
            return
        keys = self.cite(cites or [])
        cleaned = [{**p, "cites": self.cite(p.get("cites") or [])} for p in parts or []]
        if drawn:
            decimal_ticks(f, self.lang)
        self.b.add_figure(f if drawn else self._ticked(f, bool(cleaned)), self.id(id), caption, width=width, dpi=150, cites=keys,
                          steps=[self.pid], parts=cleaned or None, options=options, presets=presets, name=name, parts_lead=lead)

    def panel(self, make, id, name, caption, parts=None, options=None):
        """Eine Zeichnung, die nur als zweites Bild einer Abbildung gewählt werden kann."""
        if self.inc.get("figures", True):
            self.b.add_panel(self._ticked(make, bool(parts)), self.id(id), name, caption, parts=parts or None, options=options,
                             steps=[self.pid])

    def warn(self, msg: str, where: str = ""):
        """Was im Bericht fehlt oder zweifelhaft ist, steht in ``bundle["warnings"]`` und auf stderr (nie stumm)."""
        self.b.warn(msg, where=where or self.pid)

    def try_fig(self, draw, id, caption, cites=None, width="0.8", redraw=False) -> bool:
        """Abbildung, die scheitern darf: ``draw()`` liefert die Figur; ein Fehler wird als Warnung gemeldet.
        ``redraw``: eine 2D-Zeichnung, die danach neu gezeichnet werden kann (als zweites Bild bleibt sie Vektorgrafik)."""
        try:
            f = draw()
        except Exception as e:  # noqa: BLE001 - jeder Fehler wird gemeldet, nicht verschluckt
            self.warn(f"Abbildung „{id}“ nicht gezeichnet / figure not drawn: {type(e).__name__}: {e}")
            return False
        if redraw:
            CH.close(f)
            f = _plain(draw)
        self.fig(f, id, caption, cites=cites, width=width)
        return True

    def table(self, id, head, rows, align, caption, cites=None, notes="", small=False):
        if self.inc.get("tables", True) and rows:
            self.b.add_table(self.id(id), booktabs([tx(h) for h in head], rows, align, small=small, escape_header=False),
                             caption, notes=notes, cites=self.cite(cites or []), steps=[self.pid])

    def val(self, key, label, v, nd=2, unit="", text=None):
        if v is None:
            return None
        k = re.sub(r"[^A-Za-z0-9-]+", "-", f"{self.pid}-{key}").strip("-")
        self.vals.append((k, tx(label), num(v, nd, self.lang, unit), text if text is not None else f"{v:.{nd}f} {unit}".strip()))
        return f"\\labval{{{self.b.slug}}}{{{k}}}"

    def alias(self, old, key, warning=""):
        """Ein älterer Wertschlüssel bleibt in vorhandenen Berichten gültig (labbundle add_value_alias)."""
        full = lambda x: re.sub(r"[^A-Za-z0-9-]+", "-", f"{self.pid}-{x}").strip("-")  # noqa: E731
        self.b.add_value_alias(full(old), full(key), warning.format(pid=self.pid) if warning else "")

    def unc(self, res: dict):
        """Messunsicherheit (Runde U): Werte ± U, Budgettabellen und ein Methodensatz mit Quellen."""
        rs = [dict(v, name=self.id("" if k == self.pid else k.lower())) for k, v in (res.get("unc") or {}).items()
              if isinstance(v, dict) and not v.get("error") and v.get("value") is not None]
        if not rs:
            return
        from labcalc import uncertainty as UN
        o = UN.to_report(self.b, rs, self.lang)
        if o["latex"]:
            self.m.append(o["latex"])

    def data(self, id, header, rows, desc, labels=None, plot=None):
        if self.inc.get("data", True) and rows:
            self.b.add_data_csv(self.id(id), header, rows, desc, labels=labels or {}, plot=plot or {})

    def finish(self):
        self.m = [uni(x) for x in self.m]
        self.r = [uni(x) for x in self.r]
        if self.inc.get("values", True) and self.vals:
            self.b.add_values(self.vals)


def _sortkey(b: Bundle, n0: int, text: str):
    """Sortierschlüssel für einen eben angelegten Eintrag ohne Autor (sonst BibTeX-Warnung). Nicht als Argument
    key= übergeben: das stösst mit dem Parameter key von add_citation zusammen."""
    if len(b.bib) > n0:
        b.bib[-1] = b.bib[-1].replace(",\n", f",\n  key = {{{tex_escape(text)}}},\n", 1)


def _file_cite(s: Sec, it: dict) -> str:
    key = "data-" + slugify(it["name"], 30)
    if s.inc.get("citations", True):
        n0 = len(s.b.bib)
        s.b.add_citation(key, "misc", title=tex_escape(it["name"]),
                         howpublished=s.L("Messdatei", "Data file"))
        _sortkey(s.b, n0, it["name"])
    return f"~\\cite{{{key}}}"


def _unchecked(s: Sec, res) -> str:
    """Hinweis, wenn Quellenangaben nicht am Original geprüft wurden."""
    if any(r.get("unchecked") for r in res.get("refs") or []):
        return s.L(" Einzelne Quellenangaben sind als nicht am Original geprüft gekennzeichnet.",
                   " Some source details are marked as not checked against the original.")
    return ""


# ----------------------------------------------------------------------------- Auswahl
def _as_entered(v: float, lang: str) -> str:
    """Eigene Werte so, wie sie eingegeben wurden (bis 6 Stellen, ohne angehängte Nullen)."""
    t = f"{v:.6g}"
    if "e" in t:
        m, e = t.split("e")
        return f"${m.replace('.', ',' if lang == 'de' else '.')}\\cdot 10^{{{int(e)}}}$"
    return t.replace(".", ",") if lang == "de" else t


def w_auswahl(s: Sec, res: dict, req: dict):
    rk = res.get("rank") or {}
    idx = req.get("index")
    from . import select as SL
    form = idx_tex(res.get("expo") or {}) if res.get("expo") else ""
    iname = SL.INDICES[idx][0 if s.de else 1].split(":")[0] if idx in SL.INDICES else ""
    lab = f"{tx(iname)} ({form})" if iname else form
    pts = res["points"]
    keys = sorted({q for p in pts for q in p["q"]})
    view = req.get("view") or {}
    groups = bool(view.get("groups"))
    mp = any(p["mp"] for p in pts) and not groups
    sel = next((p for p in pts if p["id"] == view.get("sel")), None) if view.get("sel") else None
    fam = (sel or {}).get("familie") or view.get("fam") if groups else None
    fname = SL.family_name(fam, s.lang) if fam else ""
    what = (s.L("Umrisse: Gesamtbereich jeder Werkstofffamilie aus Werten und Spannen der Werkstoffdatenbank",
                "outlines: overall range of each material family from the values and ranges of the materials database")
            + (s.L(f"; Punkte: {fname}", f"; points: {fname}") if fam else "")) if groups else \
        s.L("Werte aus der Werkstoffdatenbank", "values from the materials database")
    cap = tx(s.L(f"Werkstoffe im Diagramm {res['y']['label']} über {res['x']['label']} ({what}",
                 f"Materials in the chart {res['y']['label']} versus {res['x']['label']} ({what}"))
    if sel:
        cap += _only(tx(s.L(f"; grün: {sel['name']} mit seiner Spanne", f"; green: {sel['name']} with its range")), "auswahl")
    if mp:
        cap += _only(tx(s.L(", Dreiecke: berechnet (DFT), Materials Project", ", triangles: computed (DFT), Materials Project")), "dft")
    cap += tx(")")
    own = res.get("own") or []
    okeys = {p["id"]: s.own_cite(p["name"], p.get("src", "")) for p in own}
    if own:
        names = ", ".join(p["name"] for p in own)
        cap += _only(tx(s.L(f"; Rauten: eigene Werte ({names})", f"; diamonds: own values ({names})")), "eigen")
    spec = FP.ashby(res, view, s.lang, s.pid)
    offered = {p["id"] for p in spec["parts"]}
    if "rang" in offered:                      # die Kennzahl enthält Klammern: als Bildunterschriftsteil des Teils "rang"
        cap += "{parts}."
        next(p for p in spec["parts"] if p["id"] == "rang")["caption"] = s.L(f"Zahlen: Rang nach der Kennzahl {lab}",
                                                                             f"numbers: rank by the index {lab}")
        spec["lead"] = ";"
    elif rk:                                   # keine Rangnummer im gezeigten Ausschnitt: der Satz bleibt wie bisher stehen
        cap += s.L(f"; Zahlen: Rang nach der Kennzahl {lab}.", f"; numbers: rank by the index {lab}.")
    else:
        cap += "."
    for p in spec["parts"]:                    # eigene Quellen hängen an den eigenen Werten (dieselbe Reihenfolge wie bisher)
        if p["id"] == "eigen":
            p["cites"] = [k for k in okeys.values() if k]
    s.fig(_draw(CH.fig_ashby, res, s.lang, view=view), "diagramm", cap,
          cites=["ashby"] + keys + (["jain2013"] if mp and "dft" not in offered else []), **spec)
    if own:
        no_src = s.L("ohne Quellenangabe", "no source given")
        orows = [[tx(p["name"]), _as_entered(p["x"], s.lang), _as_entered(p["y"], s.lang),
                  (f"\\cite{{{okeys[p['id']]}}}" if okeys[p["id"]] else
                   (tx(p["src"]) if p.get("src") else "\\emph{" + no_src + "}"))] for p in own]
        s.table("eigen", [s.L("Werkstoff", "Material"), f"{res['x']['label']} [{res['x']['unit']}]",
                          f"{res['y']['label']} [{res['y']['unit']}]", s.L("Quelle", "Source")], orows, "lrrl",
                s.L("Eigene Werte im Diagramm (vom Nutzer eingegeben, mit seiner Quellenangabe).",
                    "Own values in the chart (entered by the user, with their source)."),
                cites=[k for k in okeys.values() if k])
        miss = [p["name"] for p in own if not p.get("src")]
        s.m.append(s.L(f"Zusätzlich sind {len(own)} eigene Werte eingetragen; ihre Quellen nennt die Tabelle der "
                       "eigenen Werte." + (f" Für {tx(', '.join(miss))} ist keine Quelle angegeben." if miss else ""),
                       f"In addition, {len(own)} own values are plotted; the table of own values gives their sources."
                       + (f" No source is given for {tx(', '.join(miss))}." if miss else "")))
    if rk:
        rows = [[str(r["rank"]), tx(r["name"]) + (r" (DFT)" if r["mp"] else "") + ("$^\\dagger$" if r["unchecked"] else "")
                 + (s.L(" (eigen)", " (own)") if r.get("own") else ""),
                 tx(res["classes"].get(r["klasse"], s.L("eigener Wert", "own value") if r.get("own") else r["klasse"])),
                 num(r["M"], 3 if r["M"] < 10 else 2, s.lang)]
                for r in rk["ranked"][:20]]
        note = s.L(r"$^\dagger$ Mindestens ein Wert ist nicht am Original geprüft (siehe Werkstoffdatenbank).",
                   r"$^\dagger$ At least one value is not checked against the original (see materials database).") \
            if any(r["unchecked"] for r in rk["ranked"][:20]) else ""
        s.table("rang", [s.L("Rang", "Rank"), s.L("Werkstoff", "Material"), s.L("Klasse", "Class"), "M"], rows, "rllr",
                s.L(f"Rangliste nach der Kennzahl {lab} ({rk['n_ok']} Werkstoffe mit allen Werten, {rk['n_out']} "
                    "ausgeschlossen).", f"Ranking by the index {lab} ({rk['n_ok']} materials with all values, "
                                        f"{rk['n_out']} excluded)."), cites=["ashby"], notes=note)
        if rk["ranked"]:
            top = rk["ranked"][0]
            v1 = s.val("best-M", s.L("Kennzahl des besten Werkstoffs", "Index of the best material"), top["M"], 3)
            s.r.append(s.L(f"Nach der Kennzahl {lab} steht {tx(top['name'])} vorn (M = {v1}, in den Einheiten der Datenbank).",
                           f"By the index {lab}, {tx(top['name'])} ranks first (M = {v1}, in the units of the database)."))
        if req.get("limits"):
            lim = "; ".join(f"{l['prop']} {('≥ ' + str(l['min'])) if l.get('min') not in (None, '') else ''}"
                            f"{(' ≤ ' + str(l['max'])) if l.get('max') not in (None, '') else ''}" for l in req["limits"])
            s.m.append(s.L(f"Ausgeschlossen wurden Werkstoffe ausserhalb der Grenzen {tx(lim)} sowie solche ohne die "
                           "nötigen Werte.", f"Materials outside the limits {tx(lim)} and those without the required "
                                             "values were excluded."))
    s.m.insert(0, s.L(f"Die Auswahl folgt der Methode nach Ashby{s.c('ashby')}: eine Leistungskennzahl M als Produkt von "
                      "Potenzen der Eigenschaften wird für alle Werkstoffe der Datenbank berechnet und absteigend "
                      "geordnet; im doppelt-logarithmischen Diagramm liegen Werkstoffe gleicher Kennzahl auf Geraden. "
                      "Die Werte sind Typwerte oder Spannen aus der Literatur; die Quelle jedes Werts nennt die "
                      "Werkstoffdatenbank." + (" Einträge aus dem Materials Project sind mit Dichtefunktionaltheorie "
                                               f"berechnet{s.c(['jain2013', 'dejong2015'])} und als solche gekennzeichnet." if mp else ""),
                      f"The selection follows Ashby's method{s.c('ashby')}: a performance index M, a product of powers of "
                      "properties, is computed for all materials of the database and sorted in descending order; on "
                      "double-logarithmic axes, materials of equal index lie on straight lines. Values are typical "
                      "values or ranges from the literature; the materials database gives the source of each value."
                      + (" Entries from the Materials Project are computed by density functional theory"
                         f"{s.c(['jain2013', 'dejong2015'])} and marked as such." if mp else "")))
    s.data("punkte", ["x", "y", "name", "klasse"], [[p["x"], p["y"], p["name"].replace(",", " "), p["klasse"]] for p in pts]
           + [[p["x"], p["y"], p["name"].replace(",", " "), "eigen"] for p in own],
           tx(s.L("Punkte des Diagramms.", "Points of the chart.")),
           labels={"x": tx(f"{res['x']['label']} [{res['x']['unit']}]"), "y": tx(f"{res['y']['label']} [{res['y']['unit']}]")},
           plot={"x": "x", "y": "y", "style": "marks"})


def w_karten(s: Sec, res: dict, req: dict):
    cards = res["cards"]
    if not cards:
        return
    keys = sorted({w["key"] for c in cards for w in c["werte"] if w.get("key")})
    head = [s.L("Eigenschaft", "Property")] + [c["name"] for c in cards]
    rows = []
    for r in res["rows"]:
        cells = [tx(r["label"])]
        for w in r["cells"]:
            if not w:
                cells.append("--")
            else:
                cells.append(tx(w["text"]) + (f"~\\cite{{{w['key']}}}" if w.get("key") and s.inc.get("citations", True) else "")
                             + ("$^\\dagger$" if w.get("nicht_geprueft") else ""))
        rows.append(cells)
    s.cite(keys)
    note = s.L(r"$^\dagger$ Nicht am Original geprüft.", r"$^\dagger$ Not checked against the original.") \
        if any(w and w.get("nicht_geprueft") for r in res["rows"] for w in r["cells"]) else ""
    s.table("vergleich", head, rows, "l" + "r" * len(cards),
            tx(s.L("Kennwerte im Vergleich (Werkstoffdatenbank, Quelle je Wert).",
                   "Properties compared (materials database, source per value).")), cites=keys, notes=note, small=True)
    s.m.append(s.L("Die Kennwerte stammen aus der gemeinsamen Werkstoffdatenbank; jeder Wert trägt seine Quelle und "
                   "die Art (Typwert, Mindestwert, Spanne).", "The properties come from the shared materials database; "
                   "each value carries its source and its kind (typical, minimum, range)."))


# ----------------------------------------------------------------------------- Kristall
def _phase_cite(s: Sec, info: dict) -> list[str]:
    if info.get("q"):
        return [info["q"]]
    src = info.get("source")
    if src and s.inc.get("citations", True):
        key = "cif-" + slugify(info.get("name") or info["id"], 24)
        labcite.to_bib(s.b, key, src)
        return [key]
    return []


def w_kristall(s: Sec, res: dict, req: dict):
    lam = res["lam"][0]
    pc = _phase_cite(s, res)
    s.cite(pc)
    name = res["name"]
    lam_de = f"{lam:.5f}".replace(".", ",")                                  # decimal comma in the German caption
    s.fig(_draw(CH.fig_lines, res, s.lang), "linien",
          tx(s.L(f"Berechnetes Pulverdiagramm von {name} (λ = {lam_de} Å, Linien",
                 f"Computed powder pattern of {name} (λ = {lam:.5f} Å, lines"))
          + _only(tx(s.L(" und Profil, Pseudo-Voigt", " and profile, pseudo-Voigt")), "profil") + ").",
          cites=["cullity", "itc_c"] + pc, **FP.lines(res, s.lang, s.pid))
    s.try_fig(lambda: CH.fig_cell(res, s.lang), "zelle", tx(s.L(f"Elementarzelle von {name}.", f"Unit cell of {name}.")), cites=pc, width="0.5")
    L = res["lines"][:30]
    s.table("linien", ["hkl", "d [Å]", "2θ [°]", "m", "I_rel [%]"],
            [[tx(x["hkl"]), num(x["d"], 4, s.lang), num(x["tth"], 3, s.lang), str(x["m"]), num(x["Irel"], 1, s.lang)] for x in L],
            "lrrrr", tx(s.L(f"Berechnete Reflexe von {name}.", f"Computed reflections of {name}.")), cites=["cullity"] + pc, small=True)
    c = res["cell"]
    va = s.val("a", "a", c["a"], 4, "Å")
    vv = s.val("V", s.L("Zellvolumen", "Cell volume"), c["V"], 2, "Å³")
    vr = s.val("rho", s.L("Röntgendichte", "X-ray density"), res.get("rho"), 3, "g/cm³")
    sg = f" ({tx(res['spacegroup'])})" if res.get("spacegroup") else ""        # an own cell has no space group
    s.r.append(s.L(f"{tx(name)}{sg}: a = {va}, Zellvolumen {vv}" + (f", Röntgendichte {vr}." if vr else "."),
                   f"{tx(name)}{sg}: a = {va}, cell volume {vv}" + (f", X-ray density {vr}." if vr else ".")))
    s.m.append(s.L("Reflexlagen aus der Bragg-Gleichung mit dem metrischen Tensor der Zelle; Intensitäten "
                   "$I = m\\,|F_{hkl}|^2\\,LP$ mit dem Strukturfaktor aus den Atomlagen (Symmetrie und Zentrierung "
                   f"ausgeschrieben), Atomformfaktoren nach Cromer und Mann{s.c('itc_c')}, isotropem Debye-Waller-Faktor "
                   "(ohne Angabe $B = 0{,}5$\\,Å$^2$) und Lorentz-Polarisationsfaktor für ungefiltertes Licht"
                   f"{s.c('cullity')}. Die Intensitäten sind integriert; Absorption, Textur und Extinktion sind nicht "
                   "berücksichtigt." + (f" Struktur nach{s.c(pc)}." if pc else ""),
                   "Reflection positions from Bragg's law with the metric tensor of the cell; intensities "
                   "$I = m\\,|F_{hkl}|^2\\,LP$ with the structure factor from the atom positions (symmetry and centring "
                   f"expanded), Cromer-Mann form factors{s.c('itc_c')}, an isotropic Debye-Waller factor (if not given "
                   f"$B = 0.5$\\,Å$^2$) and the Lorentz-polarisation factor for unfiltered radiation{s.c('cullity')}. "
                   "Intensities are integrated; absorption, texture and extinction are not considered."
                   + (f" Structure after{s.c(pc)}." if pc else "")).replace("Å", r"\AA{}"))


# ----------------------------------------------------------------------------- Struktur
def _vk(tool: str, view: str) -> list[str]:
    """Feste Quellen einer Ansicht (views.py) für ihre Abbildung."""
    from . import views as VW
    return VW.figure_keys(tool, view)


def _panel_cites(p: dict) -> list[str]:
    keys = list(p.get("q") or [])
    for k in p.get("refs") or []:
        k = k["key"] if isinstance(k, dict) else k
        if k not in keys:
            keys.append(k)
    if any(str(k).startswith("cod") for k in keys):
        keys.append("grazulis2012")                         # die Datenbank selbst, neben dem Eintrag
    return keys


def _panel_caption(s: Sec, p: dict, name: str, at: str) -> str:
    kind = (s.L("Skizze, schematisch, nicht massstäblich", "Sketch, schematic, not to scale") if p.get("kind") == "sketch" else
            s.L("Elementarzelle aus Strukturdaten", "Unit cell from structure data") if p.get("phase") else
            s.L("Modell, kein Messbild", "Model, not a micrograph"))
    ph = p.get("phase") or {}
    extra = ""
    if ph:
        extra = (f" {ph.get('spacegroup')}" if ph.get("spacegroup") else "") + (f", COD {ph['cod']}" if ph.get("cod") else "")
    parts = [f"{name}, {p['title']}{extra} {at}.", (p.get("caption") or "").strip(), kind + "."]
    return tx(" ".join(x for x in parts if x).replace("..", "."))


def w_struktur(s: Sec, res: dict, req: dict):
    lang = s.lang
    mat = res.get("material") or {}
    name = res.get("name") or mat.get("name") or str(req.get("material", ""))
    keys = [r["key"] for r in res.get("refs") or []]
    if res.get("mech"):                                    # Mechanismus: acht Bilder der Folge
        fr = res["frames"]
        pick = sorted({round(k * (len(fr) - 1) / 7) for k in range(8)})
        sel = [{**fr[k], "label": f"{round(100 * fr[k].get('f', 0)):d} %"} for k in pick]
        s.fig(_plain(CH.fig_temper_frames, {"frames": sel}, lang, "mech"), "mech",
              tx(s.L(f"{name}: Bildfolge (schematisch, nach den angegebenen Quellen).",
                     f"{name}: sequence of frames (schematic, after the sources given).")), cites=keys[:6], width="0.95")
        s.table("mech", ["#", s.L("Fortschritt", "Progress"), s.L("Was geschieht", "What happens")],
                [[str(n + 1), tx(sel[n]["label"]),
                  tx(sel[n].get("caption") or "") if n == 0 or sel[n].get("caption") != sel[n - 1].get("caption") else s.L("(wie oben)", "(as above)")]
                 for n in range(len(sel))],
                "rlp{0.62\\linewidth}", tx(s.L(f"{name}: Abschnitte der Bildfolge.", f"{name}: stages of the sequence.")),
                cites=keys[:6], small=True)
        s.r.append(tx(" ".join(dict.fromkeys(f.get("caption") or "" for f in sel))))
        s.m.append(s.L(f"Schematische Bildfolge „{tx(name)}“ nach der Literatur{s.c(keys[:5])}; Geometrie und Ablauf sind angedeutet, nicht berechnet.",
                       f"Schematic sequence “{tx(name)}” after the literature{s.c(keys[:5])}; geometry and course are indicated, not computed."))
        return
    if res.get("atlas"):                                   # Gefügeatlas: Skizze und Steckbrief
        inf = res.get("info") or {}
        p = (res.get("panels") or [None])[0]
        if p:
            s.fig(_plain(CH.fig_panel, p, lang), "atlas", tx(s.L(f"Gefüge {name} (Skizze, schematisch; typischer Bildausschnitt {inf.get('scale', '')}).",
                                                        f"Microstructure {name} (sketch, schematic; typical field of view {inf.get('scale', '')}).")),
                  cites=keys[:4], width="0.85")
        hv = inf.get("hv") or []
        s.table("atlas", [s.L("Merkmal", "Property"), s.L("Angabe", "Value")],
                [[tx(s.L("Beschreibung", "Description")), tx(inf.get("what", ""))],
                 [tx(s.L("Entsteht durch", "Formed by")), tx(inf.get("conditions", ""))],
                 [tx(s.L("Ätzung", "Etchant")), tx(inf.get("etch", ""))],
                 [tx(s.L("Härte (typisch)", "Hardness (typical)")), f"{num(hv[0], 0, lang)}–{num(hv[1], 0, lang)} HV" if len(hv) == 2 else "–"]],
                "lp{0.7\\linewidth}", tx(s.L(f"Steckbrief {name}.", f"Fact sheet {name}.")), cites=keys[:4], small=True)
        s.r.append(tx(f"{name}: {inf.get('what', '')}"))
        s.m.append(s.L(f"Gefügeskizze „{tx(name)}“ nach Lehrbüchern und Atlanten{s.c(keys[:4])}, schematisch und nicht massstäblich.",
                       f"Microstructure sketch “{tx(name)}” after textbooks and atlases{s.c(keys[:4])}, schematic and not to scale."))
        return
    if res.get("frames"):                                  # Wärmebehandlung
        fr = [f for f in res["frames"] if not f.get("inter")]      # Schlüsselbilder; Zwischenbilder nur im Browser
        steps = res.get("steps") or []
        s.fig(_draw(CH.fig_temper_path, res, lang), "weg",
              tx(s.L(f"Wärmebehandlung von {name}: Temperaturverlauf", f"Heat treatment of {name}: temperature path"))
              + _only(tx(s.L(" mit den Zeitpunkten der Bilder", " with the times of the frames")), "bilder")
              + tx(s.L(" (Heiz- und Abkühlzeiten angenommen).", " (heating and cooling times assumed).")),
              cites=_vk("struktur", "weg"), width="0.8", **FP.temper(res, lang, s.pid))
        view = str(req.get("show") or "")
        s.fig(_plain(CH.fig_temper_frames, res, lang, view), "bilder",
              tx(s.L(f"{name} entlang der Wärmebehandlung, je Bild dieselbe Ansicht (Modell bzw. Skizze, schematisch).",
                     f"{name} along the heat treatment, the same view in each frame (model or sketch, schematic).")),
              cites=keys[:6], width="0.95")
        s.table("schritte", [s.L("Schritt", "Step"), "T [°C]", s.L("Halten [h]", "Hold [h]"), s.L("Abkühlen", "Cooling")],
                [[tx(x.get("name") or str(n + 1)), num(x.get("T", 0), 0, lang), num(x.get("t", 0) or 0, 2, lang),
                  tx(s.L("abgeschreckt", "quenched") if x.get("quench") else s.L("an Luft", "in air"))] for n, x in enumerate(steps)],
                "lrrl", tx(s.L(f"Schritte der Wärmebehandlung von {name}.", f"Heat-treatment steps of {name}.")))
        s.table("bilder", ["#", s.L("Bild", "Frame"), "t [h]", "T [°C]", s.L("Zustand", "State")],
                [[str(n + 1), tx(f["label"]), num(f["t"], 2, lang), num(f["T"], 0, lang), tx(" ".join(f.get("statements") or [])[:220])]
                 for n, f in enumerate(fr)],
                "rlrrp{0.45\\linewidth}", tx(s.L(f"Zustände von {name} entlang der Wärmebehandlung.", f"States of {name} along the heat treatment.")),
                cites=keys[:6], small=True)
        last = fr[-1]
        s.r.append(tx(s.L(f"{name} nach der Wärmebehandlung ({last['label']}, {last['T']:.0f} °C): ",
                          f"{name} after the heat treatment ({last['label']}, {last['T']:.0f} °C): ")) + tx(" ".join(last.get("statements") or [])))
        s.m.append(s.L("Zustände entlang des Wärmebehandlungswegs aus Regeln der Literatur: Anlassstufen des Martensits über den "
                       f"Hollomon–Jaffe-Parameter, Ausscheidungsfolgen aushärtbarer Legierungen mit Arrhenius-gleichwertigen Zeiten{s.c(keys[:4])}. "
                       "Die Bilder sind Modelle bzw. Skizzen; Heiz- und Abkühlzeiten sind angenommen.",
                       "States along the heat-treatment path from rules in the literature: tempering stages of martensite via the "
                       f"Hollomon-Jaffe parameter, precipitation sequences of age-hardening alloys with Arrhenius-equivalent times{s.c(keys[:4])}. "
                       "The frames are models or sketches; heating and cooling times are assumed."))
        return
    T = res["T"]
    at = s.L("bei", "at") + f" {T:.0f} °C"
    shown = str(req.get("show") or "")
    panels = sorted(res.get("panels") or [], key=lambda p: p["id"] != shown)
    for p in panels:
        s.try_fig(lambda p=p: CH.fig_panel(p, lang), "a-" + re.sub(r"[^a-z0-9]+", "-", p["id"].lower()).strip("-"),
                  _panel_caption(s, p, name, at), cites=_panel_cites(p) or keys[:3], width="0.85" if p.get("kind") == "sketch" else "0.75",
                  redraw=True)
    cells = [p for p in panels if p.get("phase")]
    if cells:
        rows = []
        for p in cells:
            ph = p["phase"]
            c = ph.get("cell") or {}
            rows.append([tx(ph.get("name") or ""), tx(ph.get("formula") or ""), tx(ph.get("spacegroup") or "–"),
                         ", ".join(num(c[k], 3, lang) for k in ("a", "b", "c") if c.get(k)) or "–",
                         tx(f"COD {ph['cod']}" if ph.get("cod") else s.L("Literatur", "literature") if ph.get("art") == "lit" else s.L("eigene", "own") if ph.get("art") == "own" else s.L("eingebaut", "built-in"))])
        s.table("phasen", [s.L("Phase", "Phase"), s.L("Formel", "Formula"), s.L("Raumgruppe", "Space group"), "a, b, c [Å]", s.L("Daten", "Data")],
                rows, "lllll", tx(s.L(f"Phasen und Elementarzellen von {name} {at}.", f"Phases and unit cells of {name} {at}.")),
                cites=[k for p in cells for k in _panel_cites(p)])
    s.r.append(tx(s.L(f"{name} {at}: ", f"{name} {at}: ")) + tx(" ".join(res.get("statements") or [])))
    s.m.append(s.L(f"Strukturansichten von {tx(name)} {tx(at)}: Phasen nach Zustandsdiagramm bzw. Werkstoffregeln, Elementarzellen aus "
                   f"Strukturdaten (Crystallography Open Database bzw. Literatur), Ketten und Netzwerke als Modelle mit "
                   f"Standardbindungslängen, Gefüge als Skizzen{s.c(keys[:5])}.",
                   f"Structure views of {tx(name)} {tx(at)}: phases from the phase diagram or material rules, unit cells from "
                   f"structure data (Crystallography Open Database or literature), chains and networks as models with standard "
                   f"bond lengths, microstructures as sketches{s.c(keys[:5])}.") + (" " + tx(" ".join(res.get("notes") or [])) if res.get("notes") else ""))


# ----------------------------------------------------------------------------- Gitter
def _sci(v: float, lang: str, nd: int = 2) -> str:
    """Zahl für LaTeX-Text, kleine und grosse als a·10^n."""
    if v is None:
        return "--"
    if v == 0:
        return "0"
    e = int(f"{v:e}".split("e")[1])
    if -3 <= e <= 4:
        return num(v, max(nd, -e + 1), lang)
    return num(v / 10 ** e, nd, lang) + f"\\,$\\cdot$\\,10$^{{{e}}}$"


def w_gitter(s: Sec, res: dict, req: dict):
    de, lang = s.de, s.lang
    keys = [r["key"] if isinstance(r, dict) else r for r in res.get("refs") or []]
    lat_keys = [k for k in keys if k not in ("callister", "porter", "ehrhart1991", "willis1975", "eshelby1956", "hirth1982",
                                             "hirth1980", "cordero2008", "massalski1990", "kittel")]
    host, T = res["host"], res["T"]
    sols = res.get("solutes") or []
    unit_of = {"at": s.L("At.-\\%", "at\\%"), "wt": s.L("Gew.-\\%", "wt\\%")}
    comp = host + "".join(f"--{num(x['c'], 2, lang)}\\,{unit_of.get(x['einheit'], '')}\\,{x['el']}" for x in sols)
    ph = res["phase"]
    phase = tx(ph["name"]) + ("" if res["liquid"] else f" ({tx(ph['gitter'])})")
    own = [s.own_cite(f"{el}", src) for el, src in (req.get("limit_src") or {}).items()]
    own = [k for k in own if k]
    boost, vb = res.get("boost", 1) or 1, res.get("vib_boost", 1) or 1
    def fac(v):
        e = math.log10(v) if v > 0 else 0
        if v >= 1e4 and abs(e - round(e)) < 1e-9:
            return f"10$^{{{int(round(e))}}}$"
        return _sci(v, lang, 1) if v >= 1e4 else num(v, 0 if float(v).is_integer() else 1, lang)
    labels = []
    if boost > 1:
        labels.append(s.L(f"Leerstellen {fac(boost)}-fach überhöht", f"vacancies exaggerated {fac(boost)}-fold"))
    if vb > 1:
        labels.append(s.L(f"Schwingungsamplitude {fac(vb)}-fach überhöht", f"vibration amplitude exaggerated {fac(vb)}-fold"))
    schem = [x for x, on in ((s.L("Ausscheidung", "precipitate"), any(z.get("atoms") for z in res.get("second") or [])),
                             (s.L("Versetzung", "dislocation"), bool(res.get("disl"))), (s.L("Stapelfehler", "stacking fault"), bool(res.get("sf"))),
                             (s.L("Korngrenze", "grain boundary"), bool(res.get("gb")))) if on]
    tail = tx(s.L("Modell, kein Messbild", "Model, not a micrograph") + ("; " + ", ".join(schem) + s.L(" schematisch", " schematic") if schem else "")) + \
        ("; " + "; ".join(labels) if labels else "") + "."
    at_T = s.L("bei", "at") + f" {num(T, 0, lang)}\\," + tx("°C")
    s.fig(CH.fig_lattice(res, lang), "gitter",
          s.L("Gitterausschnitt von ", "Lattice section of ") + comp + " " + at_T + ": " +
          tx(s.L(f"{ph['name']}, {res['count']} Atome, Elementarzelle hervorgehoben. ",
                 f"{ph['name']}, {res['count']} atoms, unit cell highlighted. ")) + tail,
          cites=["callister"] + lat_keys[:3] + own, width="0.75")
    if res.get("cell"):
        s.fig(CH.fig_lattice(res, lang, cell_only=True), "zelle",
              tx(s.L(f"Elementarzelle von {ph['name']} ({ph['gitter']}) aus dem Ausschnitt, mit Fremdatomen und Leerstellen, "
                     f"die in ihr liegen. Modell.", f"Unit cell of {ph['name']} ({ph['gitter']}) taken from the section, with the "
                     f"solutes and vacancies inside it. Model.")), cites=["callister"], width="0.5")
    if req.get("slice") and not res["liquid"]:
        if CH.slice_points(res, req["slice"]) is not None:
            s.fig(_plain(CH.fig_slice, res, req["slice"], lang), "schnitt", tx(s.L(f"Atomlage ({req['slice']}) durch die Mitte des Ausschnitts, Atome in wahrer Grösse "
                                       f"(Metall- bzw. Kovalenzradius). Modell.",
                                       f"Atomic layer ({req['slice']}) through the centre of the section, atoms at true size "
                                       f"(metallic or covalent radius). Model.")), cites=["callister"], width="0.55")
    # Kennwerte
    lt = res["lattice"]
    rows = []
    va = None
    if not res["liquid"]:
        va = s.val("a", s.L("Gitterparameter a", "Lattice parameter a"), lt["a"], 4, "Å")
        rows.append([tx(s.L("Gitterparameter a", "Lattice parameter a")), num(lt["a"], 4, lang) + r"\,\AA{}",
                     tx(s.L("Daten, auf T umgerechnet", "data, converted to T"))])
        if lt.get("c"):
            s.val("c", s.L("Gitterparameter c", "Lattice parameter c"), lt["c"], 4, "Å")
            rows.append([tx(s.L("Gitterparameter c", "Lattice parameter c")), num(lt["c"], 4, lang) + r"\,\AA{}",
                         tx(s.L("Daten, auf T umgerechnet", "data, converted to T"))])
        s.val("d1", s.L("Abstand nächster Nachbarn", "Nearest-neighbour distance"), lt["dnn"], 3, "Å")
        rows.append([tx(s.L("Abstand nächster Nachbarn", "Nearest-neighbour distance")), num(lt["dnn"], 3, lang) + r"\,\AA{}",
                     tx(s.L("berechnet", "computed"))])
    hom = (T + 273.15) / (res["Tm"] + 273.15)
    s.val("TTm", s.L("Homologe Temperatur", "Homologous temperature"), hom, 3)
    rows.append([tx(s.L("Homologe Temperatur T/Tm", "Homologous temperature T/Tm")), num(hom, 3, lang), tx(s.L("berechnet", "computed"))])
    vac = res.get("vac") or {}
    if vac.get("Hv"):
        s.vals.append((re.sub(r"[^A-Za-z0-9-]+", "-", f"{s.pid}-cv").strip("-"), tx(s.L("Leerstellenanteil", "Vacancy fraction")),
                       _sci(vac["c"], lang), f"{vac['c']:.3e}"))
        rows.append([tx(s.L("Leerstellenanteil", "Vacancy fraction")) + " $c_v$", _sci(vac["c"], lang),
                     tx(s.L("berechnet (Modell)", "computed (model)"))])
        rows.append([tx(s.L("Leerstellen im Ausschnitt erwartet / gezeigt", "Vacancies in the section expected / shown")),
                     _sci(vac["expected"], lang) + " / " + str(vac["placed"]),
                     tx(s.L("berechnet", "computed")) + (s.L(", Bild ×", ", figure ×").replace("×", "$\\times$") + fac(boost) if boost > 1 else "")])
    if res.get("sigma"):
        s.val("u", s.L("Schwingungsamplitude", "Vibration amplitude"), res["sigma"], 3, "Å")
        rows.append([tx(s.L("Schwingungsamplitude √⟨u²⟩", "Vibration amplitude √⟨u²⟩")).replace("√⟨u²⟩", r"$\sqrt{\langle u_x^2\rangle}$"),
                     num(res["sigma"], 3, lang) + r"\,\AA{}", tx(s.L("berechnet (Debye)", "computed (Debye)"))])
    s.val("N", s.L("Atome im Ausschnitt", "Atoms in the section"), res["count"], 0, text=str(res["count"]))
    s.table("kennwerte", [s.L("Grösse", "Quantity"), s.L("Wert", "Value"), s.L("Herkunft", "Origin")], rows,
            r"p{0.4\linewidth}rp{0.24\linewidth}",
            s.L("Kennwerte des Gitters von ", "Lattice data of ") + comp + " " + at_T + ".",
            cites=["callister", "ehrhart1991", "willis1975"] + lat_keys[:3], small=True)
    how = {"diagramm": s.L("Zustandsdiagramm", "phase diagram"), "vollstaendig": s.L("lückenlos", "complete"),
           "eigen": s.L("eigene Grenze", "own limit"), "unbekannt": s.L("nicht hinterlegt", "not available")}
    if sols:
        site = {"sub": s.L("Gitterplatz", "lattice site"), "okt": s.L("Oktaederlücke", "octahedral"), "tet": s.L("Tetraederlücke", "tetrahedral")}
        s.table("fremdatome", [s.L("Element", "Element"), s.L("Platz", "Site"), s.L("Δr/r", "Δr/r"), s.L("erwartet", "expected"),
                               s.L("gezeigt", "shown"), s.L("Löslichkeit", "Solubility")],
                [[tx(x["el"]), tx(site.get(x.get("site"), "")), num(100 * x["misfit"], 0, lang) + r"\,\%", num(x.get("expected") or 0, 1, lang),
                  str(x.get("placed") or 0), tx(how.get(x["how"], x["how"]))] for x in sols], "llrrrl",
                tx(s.L("Fremdatome im Ausschnitt: Platz nach Grösse und Art, Zahl aus dem gelösten Anteil.",
                       "Solute atoms in the section: site by size and kind, number from the dissolved fraction.")),
                cites=["cordero2008", "callister"] + own, small=True)
    # Daten der Atomlagen (zitierbar, nachrechenbar)
    kinds = res["kinds"]
    s.data("atome", ["x_A", "y_A", "z_A", "art"], [[a[0], a[1], a[2], kinds[a[3]]["name"]] for a in res["atoms"]],
           tx(s.L(f"Atomlagen des Gittermodells ({res['count']} Atome, Å)", f"Atom positions of the lattice model ({res['count']} atoms, Å)")),
           labels={"x_A": "x [Å]", "y_A": "y [Å]", "z_A": "z [Å]"})
    # Ergebnis und Methodik
    sec_txt = "; ".join(f"{tx(z['name'])} {num(100 * z['frac'], 1, lang)}\\,\\%" for z in res.get("second") or [])
    s.r.append(f"{comp} {at_T}: {phase}" + (f", $a$ = {va}" if va else "") +
               (s.L("; zweite Phase nach dem Hebelgesetz: ", "; second phase by the lever rule: ") + sec_txt if sec_txt else "") + ".")
    m = []
    m.append(s.L(f"Die Phase bei der Temperatur folgt aus der Allotropie des Grundelements bzw. dem Zustandsdiagramm, die "
                 f"Anteile aus dem Hebelgesetz{s.c('callister')}. Der Gitterparameter wird auf die Temperatur umgerechnet, "
                 f"$a(T) = a(T_0)\\,[1 + \\alpha\\,(T - T_0)]$ bzw. linear zwischen Messpunkten{s.c(lat_keys[:3])}.",
                 f"The phase at the temperature follows from the allotropy of the base element or the phase diagram, the "
                 f"fractions from the lever rule{s.c('callister')}. The lattice parameter is converted to the temperature, "
                 f"$a(T) = a(T_0)\\,[1 + \\alpha\\,(T - T_0)]$, or interpolated between measured points{s.c(lat_keys[:3])}."))
    if sols:
        m.append(s.L(f"H, B, C, N und O besetzen Zwischengitterplätze (Oktaeder- bzw. Tetraederlücke je Gittertyp"
                     f"{s.c(['porter', 'cordero2008'])}), alle übrigen Elemente Gitterplätze; ein Radienunterschied über 15\\,\\% "
                     f"wird nach Hume-Rothery gemeldet{s.c('callister')}. Ihre Zahl im Ausschnitt ist der gelöste Anteil mal der "
                     f"Zahl der Plätze, die Plätze sind zufällig gewählt (Startwert {res['seed']}).",
                     f"H, B, C, N and O occupy interstitial sites (octahedral or tetrahedral per lattice type"
                     f"{s.c(['porter', 'cordero2008'])}), all other elements lattice sites; a radius difference above 15\\,\\% "
                     f"is flagged after Hume-Rothery{s.c('callister')}. Their number in the section is the dissolved fraction "
                     f"times the number of sites; the sites are chosen at random (seed {res['seed']})."))
    if vac.get("Hv"):
        m.append(s.L(f"Leerstellen im Gleichgewicht: $c_v = \\exp(S_v/k)\\,\\exp(-H_v/kT)$ mit $H_v = {num(vac['Hv'], 2, lang)}$\\,eV "
                     f"und angenommenem $S_v = {num(vac['Sv'], 1, lang)}\\,k${s.c(['ehrhart1991', 'porter'])}"
                     + (f"; im Bild {fac(boost)}-fach überhöht." if boost > 1 else "; im Bild die wahre erwartete Zahl."),
                     f"Equilibrium vacancies: $c_v = \\exp(S_v/k)\\,\\exp(-H_v/kT)$ with $H_v = {num(vac['Hv'], 2, lang)}$\\,eV "
                     f"and an assumed $S_v = {num(vac['Sv'], 1, lang)}\\,k${s.c(['ehrhart1991', 'porter'])}"
                     + (f"; exaggerated {fac(boost)}-fold in the figure." if boost > 1 else "; the figure shows the true expected number.")))
    if res.get("sigma"):
        m.append(s.L(f"Die thermische Auslenkung folgt dem Debye-Modell, "
                     f"$\\langle u_x^2\\rangle = \\frac{{3\\hbar^2}}{{m k \\theta_D}}\\left[\\frac{{\\Phi(x)}}{{x}} + \\frac{{1}}{{4}}\\right]$, "
                     f"$\\Phi(x) = \\frac{{1}}{{x}}\\int_0^x \\frac{{t}}{{e^t - 1}}\\,dt$, "
                     f"$x = \\theta_D/T$, $\\theta_D = {num(res['theta_D'], 0, lang)}$\\,K{s.c('willis1975')}; die Atome sind "
                     f"normalverteilt um ihre Plätze verschoben" + (f" (Amplitude {fac(vb)}-fach überhöht)." if vb > 1 else "."),
                     f"Thermal displacement follows the Debye model, "
                     f"$\\langle u_x^2\\rangle = \\frac{{3\\hbar^2}}{{m k \\theta_D}}\\left[\\frac{{\\Phi(x)}}{{x}} + \\frac{{1}}{{4}}\\right]$, "
                     f"$\\Phi(x) = \\frac{{1}}{{x}}\\int_0^x \\frac{{t}}{{e^t - 1}}\\,dt$, "
                     f"$x = \\theta_D/T$, $\\theta_D = {num(res['theta_D'], 0, lang)}$\\,K{s.c('willis1975')}; atoms are displaced "
                     f"normally about their sites" + (f" (amplitude exaggerated {fac(vb)}-fold)." if vb > 1 else ".")))
    if (res.get("fx") or {}).get("distort") and not res["liquid"]:
        m.append(s.L(f"Um Fremdatome und Leerstellen sind die Nachbarn radial um $u(r) = \\delta\\,(d_1/r)^2$ bis $2d_1$ verschoben, "
                     f"$\\delta$ aus dem Radienunterschied; schematisch{s.c('eshelby1956')}.",
                     f"Around solutes and vacancies the neighbours are displaced radially by $u(r) = \\delta\\,(d_1/r)^2$ up to $2d_1$, "
                     f"$\\delta$ from the radius difference; schematic{s.c('eshelby1956')}."))
    if res.get("disl") or res.get("sf") or res.get("gb"):
        d = res.get("disl") or {}
        m.append(s.L((f"Stufenversetzung mit dem isotropen Verschiebungsfeld nach Volterra, $b = {num(d['b'], 3, lang)}$\\,\\AA{{}}, "
                      f"$\\nu = {num(d['nu'], 2, lang)}$. " if d else "") +
                     ("Stapelfehler als Verschiebung der Lagen über einer dichtest gepackten Ebene. " if res.get("sf") else "") +
                     ("Symmetrische Kippkorngrenze aus zwei gegeneinander gedrehten Körnern. " if res.get("gb") else "") +
                     f"Lage und Grösse dieser Fehler sind schematisch{s.c('hirth1982')}.",
                     (f"Edge dislocation with the isotropic Volterra displacement field, $b = {num(d['b'], 3, lang)}$\\,\\AA{{}}, "
                      f"$\\nu = {num(d['nu'], 2, lang)}$. " if d else "") +
                     ("Stacking fault as a shift of the layers above a close-packed plane. " if res.get("sf") else "") +
                     ("Symmetric tilt grain boundary from two grains rotated against each other. " if res.get("gb") else "") +
                     f"Position and size of these defects are schematic{s.c('hirth1982')}."))
    if own:
        m.append(s.L(f"Eigene Löslichkeitsgrenzen nach{s.c(own)}.", f"Own solubility limits after{s.c(own)}."))
    for n_ in res.get("notes") or []:
        m.append(tx(n_))
    s.m.append(" ".join(m))


# ----------------------------------------------------------------------------- XRD
def w_xrd(s: Sec, res: dict, req: dict):
    it = s.ctx.get(req["item"], "xrd")
    fc = _file_cite(s, it)
    pk = res["peaks"]
    name = it["name"]
    lam = res["lam1"]
    sticks = res.get("sticks") or []
    pcs = []
    for st in sticks:
        try:
            ph = s.ctx.phase(st["id"])
            pcs += _phase_cite(s, {"q": ph.get("q"), "source": ph.get("source"), "name": ph.get("name"), "id": ph["id"]})
        except Exception as e:  # noqa: BLE001 - ohne Phase fehlt die Quelle der Linien: das steht in den Warnungen
            s.warn(f"Quelle der Vergleichsphase „{st.get('id')}“ nicht aufgelöst, Linien ohne Quellenangabe / source of reference phase not resolved: {type(e).__name__}: {e}")
    spec = FP.xrd(res, s.lang, s.pid, line_cites=["cullity"] + pcs if sticks else None)
    named = any(p.get("caption") for p in spec["parts"])     # Untergrund und Reflexe stehen als Teile in der Unterschrift
    cap = tx(s.L(f"Diffraktogramm {name}", f"Diffraction pattern {name}")) + ("{parts}" if named else tx(
        s.L(" mit Untergrund und gefundenen Reflexen", " with background and detected peaks")))
    if sticks:
        cap += _only(tx(s.L(" sowie berechneten Linien der Vergleichsphasen", " and computed lines of the reference phases")), "linien")
    s.fig(_draw(CH.fig_xrd, res, s.lang), "diagramm", cap + "." + fc,
          cites=[] if sticks else _vk("xrd", "pattern"), **spec)
    if CH.peak_values(res):
        s.panel(_draw(CH.fig_peak_values, res, s.lang), "reflexwerte", s.L("Kennwert je Reflex", "Value per peak"),
                tx(s.L(f"Reflexe in {name}: ", f"Peaks in {name}: ")) + "{opt:wert}" + s.L(" je Reflex.", " per peak."),
                **FP.peak_panel(res, s.lang, s.pid))
    hk ={q["peak"]: q["hkl"] for q in (res.get("ref_match") or {}).get("pairs", [])}
    rows = []
    for i, p in enumerate(pk):
        rows.append([num(p["tth"], 3, s.lang), num(p["d"], 4, s.lang), num(p.get("fwhm"), 3, s.lang),
                     num(p["Irel"], 1, s.lang), num(p.get("D_nm"), 1, s.lang), tx(hk.get(i, ""))])
    s.table("reflexe", ["2θ [°]", "d [Å]", "FWHM [°]", "I_rel [%]", "D [nm]", "hkl"], rows, "rrrrrl",
            tx(s.L(f"Reflexe in {name} (Pseudo-Voigt-Anpassung, Kristallitgrösse nach Scherrer).",
                   f"Peaks in {name} (pseudo-Voigt fit, crystallite size after Scherrer).")), small=True)
    from .xrd import DEFAULTS
    o = {**DEFAULTS, **(req.get("opt") or {})}
    s.val("n", s.L("Zahl der Reflexe", "Number of peaks"), len(pk), 0, text=str(len(pk)))
    vlam = s.val("lam", "λ", lam, 5, "Å")
    lsrc = LAM_SRC.get(res["lam_src"], (res["lam_src"], res["lam_src"]))[0 if s.de else 1]
    m = [s.L(f"Ausgewertet wurde {tx(name)}{fc} mit λ = {vlam} ({tx(lsrc)}).",
             f"{tx(name)}{fc} was evaluated with λ = {vlam} ({tx(lsrc)}).")]
    if int(o.get("smooth") or 0) >= 5:
        m.append(s.L(f"Geglättet nach Savitzky und Golay{s.c('savitzky1964')} (Fenster {o['smooth']}, Grad 2).",
                     f"Smoothed after Savitzky and Golay{s.c('savitzky1964')} (window {o['smooth']}, degree 2)."))
    if o.get("bg"):
        m.append(s.L(f"Untergrund mit dem SNIP-Verfahren{s.c(['ryan1988', 'morhac1997'])} (Breite {num(o['bg_width'], 1, s.lang)}°).",
                     f"Background by the SNIP method{s.c(['ryan1988', 'morhac1997'])} (width {num(o['bg_width'], 1, s.lang)}°)."))
    if o.get("strip_ka2"):
        m.append(s.L(f"Kα2 nach Rachinger abgezogen{s.c('rachinger1948')}.", f"Kα2 stripped after Rachinger{s.c('rachinger1948')}."))
    m.append(s.L("Reflexe wurden als lokale Maxima mit topographischer Prominenz gesucht und gruppenweise mit "
                 "Pseudo-Voigt-Profilen und linearem Untergrund nach Levenberg-Marquardt angepasst"
                 + (", als Kα1/Kα2-Dublett mit festem Lageversatz und Intensitätsverhältnis" if res.get("doublet") else "") + ".",
                 "Peaks were located as local maxima with topographic prominence and fitted group-wise with pseudo-Voigt "
                 "profiles and a linear background by Levenberg-Marquardt"
                 + (", as a Kα1/Kα2 doublet with fixed position offset and intensity ratio" if res.get("doublet") else "") + "."))
    if any(p.get("D_nm") for p in pk):
        corr = {"quadratic": s.L("quadratisch", "quadratic"), "linear": s.L("linear", "linear")}.get(o["correction"], o["correction"])
        m.append(s.L(f"Kristallitgrösse nach Scherrer{s.c(['scherrer1918', 'langford1978'])} mit K = {num(o['K'], 2, s.lang)}"
                     + (f", Gerätebreite {num(o['inst_fwhm'], 3, s.lang)}° ({corr} abgezogen)" if float(o.get("inst_fwhm") or 0) > 0
                        else ", ohne Abzug der Gerätebreite (Werte sind Untergrenzen)") + ".",
                     f"Crystallite size after Scherrer{s.c(['scherrer1918', 'langford1978'])} with K = {num(o['K'], 2, s.lang)}"
                     + (f", instrumental breadth {num(o['inst_fwhm'], 3, s.lang)}° (subtracted, {corr})" if float(o.get("inst_fwhm") or 0) > 0
                        else ", without subtracting the instrumental breadth (values are lower bounds)") + "."))
    wh = res.get("wh")
    if wh:
        spec = FP.wh(wh, s.lang, s.pid)
        s.fig(_draw(CH.fig_wh, wh, s.lang), "wh", tx(s.L("Williamson-Hall-Auftragung", "Williamson-Hall plot")) + FP.out_words(spec) + ".",
              cites=["williamson1953"], width="0.55", **spec)
        vd = s.val("whD", s.L("Kristallitgrösse (Williamson-Hall)", "Crystallite size (Williamson-Hall)"), wh.get("D_nm"), 1, "nm")
        ve = s.val("whStrain", s.L("Mikrodehnung (Williamson-Hall)", "Microstrain (Williamson-Hall)"), wh["strain"] * 100, 4, "%")
        m.append(s.L(f"Williamson-Hall-Gerade{s.c('williamson1953')}: $\\beta\\cos\\theta = K\\lambda/D + 4\\varepsilon\\sin\\theta$.",
                     f"Williamson-Hall line{s.c('williamson1953')}: $\\beta\\cos\\theta = K\\lambda/D + 4\\varepsilon\\sin\\theta$."))
        s.r.append(s.L(f"Nach Williamson-Hall beträgt die Kristallitgrösse {vd or '--'} und die Mikrodehnung {ve} "
                       f"(R² = {num(wh['r2'], 3, s.lang)}).",
                       f"Williamson-Hall gives a crystallite size of {vd or '--'} and a microstrain of {ve} "
                       f"(R² = {num(wh['r2'], 3, s.lang)}).").replace("R²", "$R^2$"))
    cr = res.get("cubic_refined")
    if cr and res.get("cubic"):
        best = res["cubic"][0]
        va = s.val("aCubic", s.L("Gitterparameter (kubisch indiziert)", "Lattice parameter (cubic indexing)"), cr["a"], 4, "Å")
        s.r.append(s.L(f"Die Reflexe lassen sich {tx(best['label'])} indizieren mit a = {va}.",
                       f"The peaks index as {tx(best.get('label_en') or best['label'])} with a = {va}."))
        if cr.get("nr"):
            spec = FP.nr(cr["nr"], s.lang, s.pid)
            s.fig(_draw(CH.fig_nr, cr["nr"], s.lang), "nr",
                  tx(s.L("Extrapolation nach Nelson und Riley", "Nelson-Riley extrapolation")) + FP.out_words(spec) + ".",
                  cites=["nelson1945"], width="0.55", **spec)
            va0 = s.val("aNR", s.L("Gitterparameter (Nelson-Riley)", "Lattice parameter (Nelson-Riley)"), cr["nr"]["a0"], 5, "Å")
            s.r.append(s.L(f"Extrapoliert nach Nelson und Riley{s.c('nelson1945')}: a₀ = {va0}.",
                           f"Extrapolated after Nelson and Riley{s.c('nelson1945')}: a₀ = {va0}.").replace("a₀", "$a_0$"))
    rm = res.get("ref_match")
    if rm:
        ph = s.ctx.phase(rm["id"])
        pc = _phase_cite(s, {"q": ph.get("q"), "source": ph.get("source"), "name": ph.get("name"), "id": ph["id"]})
        vs = s.val("refScore", s.L("Übereinstimmung mit der Vergleichsphase", "Match with the reference phase"), rm["score"], 1)
        s.r.append(s.L(f"Mit der berechneten Phase {tx(pname(ph, 'de'))}{s.c(pc)} stimmen {len(rm['pairs'])} von {rm.get('n_ref', 0)} "
                       f"Linien überein (Gütezahl {vs} von 100, Verschiebung {num(rm['shift'], 3, s.lang)}°).",
                       f"{len(rm['pairs'])} of {rm.get('n_ref', 0)} lines of the computed phase {tx(pname(ph, 'en'))}{s.c(pc)} "
                       f"match (score {vs} of 100, shift {num(rm['shift'], 3, s.lang)}°)."))
    sr = res.get("search")
    if sr:
        def _pn(pid, fallback):
            try:
                return pname(s.ctx.phase(pid), s.lang)
            except Exception as e:  # noqa: BLE001
                s.warn(f"Phasenname „{pid}“ nicht aufgelöst / phase name not resolved: {type(e).__name__}: {e}")
                return fallback
        rows = [[str(i + 1), tx(_pn(r["id"], r["name"])), num(r["score"], 1, s.lang), num(100 * r["coverage"], 0, s.lang),
                 num(100 * r["explained"], 0, s.lang), num(r["shift"], 3, s.lang)] for i, r in enumerate(sr[:8])]
        s.table("suche", ["#", s.L("Phase", "Phase"), s.L("Güte", "Score"), s.L("Abdeckung [%]", "Coverage [%]"),
                          s.L("erklärt [%]", "explained [%]"), "Δ2θ [°]"], rows, "rlrrrr",
                tx(s.L("Phasensuche gegen berechnete Diagramme (eingebaute Strukturen und geladene CIF).",
                       "Phase search against computed patterns (built-in structures and loaded CIF).")), small=True)
        m.append(s.L("Die Phasensuche vergleicht die Reflexlagen mit Diagrammen, die aus den Kristallstrukturen berechnet "
                     f"wurden (nicht aus einer Pulverdatenbank){s.c('wyckoff1963')}: Gütezahl = 100 · Abdeckung · (0,5 + 0,5 · Lage), "
                     "Abdeckung = Anteil der Referenzintensität mit zugeordnetem Reflex, Lage = 1 − mittlere |Δ2θ| / Toleranz "
                     f"(Toleranz {num(o['tol'], 2, s.lang)}°, gemeinsame Verschiebung bis ±{num(2 * float(o['tol']), 2, s.lang)}°).",
                     "The phase search compares the peak positions with patterns computed from the crystal structures (not "
                     f"from a powder database){s.c('wyckoff1963')}: score = 100 · coverage · (0.5 + 0.5 · position), coverage = "
                     "share of the reference intensity with an assigned peak, position = 1 − mean |Δ2θ| / tolerance "
                     f"(tolerance {num(o['tol'], 2, s.lang)}°, common shift up to ±{num(2 * float(o['tol']), 2, s.lang)}°)."))
    q = res.get("quant")
    if q and q.get("rows"):
        rows = [[tx(pname(s.ctx.phase(r["id"]), s.lang)), str(r["n"]), num(100 * r["vol"], 1, s.lang), num(100 * r["mass"], 1, s.lang)]
                for r in q["rows"]]
        s.table("anteile", [s.L("Phase", "Phase"), s.L("Linien", "Lines"), s.L("Vol.-%", "vol%"), s.L("Ma.-%", "wt%")], rows, "lrrr",
                tx(s.L("Halbquantitative Phasenanteile (aus der Struktur berechnete Referenzintensitäten).",
                       "Semi-quantitative phase fractions (reference intensities computed from the structure).")), cites=["chung1974"])
        for r in q["rows"]:
            s.val(f"mass-{slugify(r['name'], 16)}", s.L(f"Massenanteil {r['name']}", f"Mass fraction {r['name']}"), 100 * r["mass"], 1, "%")
        m.append(s.L(f"Phasenanteile halbquantitativ nach dem Verfahren der Referenzintensitäten{s.c(['chung1974', 'hubbard1988'])}, "
                     "die Referenzintensitäten aus der Struktur berechnet; Absorptionsunterschiede, Textur, Mikroabsorption und "
                     "amorphe Anteile sind nicht berücksichtigt.",
                     f"Phase fractions semi-quantitatively by the reference intensity method{s.c(['chung1974', 'hubbard1988'])}, "
                     "with reference intensities computed from the structure; absorption contrast, texture, microabsorption "
                     "and amorphous content are not considered."))
    s.m += [x.replace("Å", r"\AA{}") for x in m]
    c = res["curve"]
    s.data("kurve", ["tth", "counts", "bg"], [[a, b, d] for a, b, d in zip(c["x"], res.get("raw") or c["y"], c["bg"])],
           tx(s.L(f"Diffraktogramm {name} und Untergrund.", f"Pattern {name} and background.")),
           labels={"tth": r"$2\theta$ [\textdegree{}]", "counts": s.L("Intensität", "Intensity"), "bg": s.L("Untergrund", "Background")},
           plot={"x": "tth", "y": "counts"})


# ----------------------------------------------------------------------------- Phasendiagramme
_GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "ζ": "zeta", "η": "eta", "θ": "theta",
          "ι": "iota", "κ": "kappa", "λ": "lambda", "μ": "mu", "ν": "nu", "ξ": "xi", "π": "pi", "ρ": "rho", "σ": "sigma",
          "τ": "tau", "υ": "upsilon", "φ": "phi", "χ": "chi", "ψ": "psi", "ω": "omega"}
_PRIMES = {"′": "prime", "″": "prime prime", "'": "prime"}


def _spelled(name: str) -> str:
    """Schlüsselteil einer Phase mit ausgeschriebenen griechischen Buchstaben und Strichen (α′ → alpha-prime)."""
    return slugify("".join(f" {_GREEK.get(c.lower()) or _PRIMES.get(c) or c} " if c.lower() in _GREEK or c in _PRIMES else c
                           for c in name), 24)


def phase_keys(names: list) -> tuple:
    """(Schlüssel je Phase, bisheriger Schlüssel je Phase). Der bisherige kürzte auf 8 Zeichen und liess griechische
    Buchstaben weg, sodass α und β denselben Schlüssel hatten. Eindeutige lateinische Namen behalten ihren Schlüssel."""
    old = [slugify(n, 8) for n in names]
    keys: list = []
    for n, o in zip(names, old):
        shared = old.count(o) > 1
        k = _spelled(n) if shared or any(c.lower() in _GREEK or c in _PRIMES for c in n) else o
        if shared and k == o:                 # der alte Schlüssel bleibt bei dem Wert, den er bisher gedruckt hat
            k = f"{k}-phase"
        base, nr = k, 2
        while k in keys:
            k, nr = f"{base}-{nr}", nr + 1
        keys.append(k)
    return keys, old


def _phase_values(s: Sec, phases: list):
    """Anteil jeder Phase als Wert. Ein bisheriger Schlüssel druckt weiter, was er gedruckt hat (bei mehreren Phasen die
    letzte); stand er für mehrere Phasen, meldet LaTeX das an der Stelle, die ihn benutzt."""
    keys, old = phase_keys([ph["name"] for ph in phases])
    for ph, k in zip(phases, keys):
        s.val(f"frac-{k}", s.L(f"Anteil {ph['name']}", f"Fraction {ph['name']}"), 100 * ph["frac"], 1, "%")
    for o in dict.fromkeys(old):
        if o in keys:
            continue
        mine = [k for k, x in zip(keys, old) if x == o]
        note = "" if len(mine) == 1 else (f"Value key {{pid}}-frac-{o} stands for several phases and prints the last one. Use "
                                          + " or ".join(f"{{pid}}-frac-{k}" for k in mine) + ".")
        s.alias(f"frac-{o}", f"frac-{mine[-1]}", note)


def w_phasen(s: Sec, res: dict, req: dict):
    if res.get("computed"):
        p = res["model"]
        q = list(p.get("q") or [])
        s.fig(_draw(CH.fig_computed, res, s.lang), "diagramm",
              tx(s.L(f"Berechnetes Zustandsdiagramm {p['A']}–{p['B']} (Modell, kein gemessenes Diagramm).",
                     f"Computed phase diagram {p['A']}–{p['B']} (model, not a measured diagram).")), cites=["porter"] + q,
              **FP.computed(res, s.lang, s.pid))
        ideal = not (p.get("omega_L") or p.get("omega_S"))
        s.m.append(s.L(f"Das Diagramm ist aus einem Lösungsmodell berechnet{s.c('porter')}: "
                       + ("ideale Lösung" if ideal else f"reguläre Lösung mit Ω_L = {num(p['omega_L'], 1, s.lang)} und Ω_S = {num(p['omega_S'], 1, s.lang)} kJ/mol")
                       + " in Schmelze und Mischkristall, Schmelzenthalpien und -temperaturen der reinen Stoffe"
                       f"{s.c(q)}; die Gleichgewichte folgen aus der konvexen Hülle der freien Enthalpie (gemeinsame Tangente).",
                       f"The diagram is computed from a solution model{s.c('porter')}: "
                       + ("ideal solution" if ideal else f"regular solution with Ω_L = {num(p['omega_L'], 1, s.lang)} and Ω_S = {num(p['omega_S'], 1, s.lang)} kJ/mol")
                       + " in liquid and solid, with melting enthalpies and temperatures of the pure components"
                       f"{s.c(q)}; equilibria follow from the convex hull of the Gibbs energy (common tangent).").replace("Ω_L", "$\\Omega_L$").replace("Ω_S", "$\\Omega_S$"))
        lv = res.get("lever")
        if lv and lv.get("phases"):
            _phase_values(s, lv["phases"])
            s.r.append(s.L(f"Bei {num(lv['T'], 0, s.lang)}\\,°C und {num(lv['x'], 1, s.lang)} % {tx(p['B'])} liegen nach dem Modell "
                           + " und ".join(f"{num(100 * ph['frac'], 1, s.lang)} % {tx(ph['name'])} ({num(ph['x'], 1, s.lang)} %)" for ph in lv["phases"]) + " vor.",
                           f"At {num(lv['T'], 0, s.lang)}\\,°C and {num(lv['x'], 1, s.lang)} % {tx(p['B'])}, the model gives "
                           + " and ".join(f"{num(100 * ph['frac'], 1, s.lang)} % {tx(ph['name'])} ({num(ph['x'], 1, s.lang)} %)" for ph in lv["phases"]) + ".").replace("%", "\\%").replace("°", "\\textdegree{}"))
        return
    d = res["diagram"]
    q = list(d.get("q") or [])
    alloy_x = float(req["x"]) if req.get("x") not in (None, "") else None
    s.fig(_draw(CH.fig_diagram, res, s.lang, alloy_x=alloy_x), "diagramm",
          tx(s.L(f"Zustandsdiagramm {d['name']}, schematisch: geglättete Linien durch Eckpunkte aus der Literatur.",
                 f"Phase diagram {d['name']}, schematic: smoothed lines through key points from the literature.")), cites=q,
          **FP.diagram(res, s.lang, s.pid, alloy_x))
    if (res.get("cooling") or {}).get("series"):
        s.panel(_draw(CH.fig_cooling, res["cooling"], s.lang), "abkuehlung", s.L("Phasenanteile beim Abkühlen", "Phase fractions on cooling"),
                tx(s.L("Phasenanteile beim langsamen Abkühlen (Gleichgewicht, schematisches Diagramm).",
                       "Phase fractions on slow cooling (equilibrium, schematic diagram).")),
                **FP.cooling_panel(res["cooling"], s.lang, s.pid))
    s.m.append(s.L(f"Das Zustandsdiagramm {tx(d['name'])} ist schematisch: Die invarianten Punkte (Temperatur und Zusammensetzung) "
                   f"stammen aus der Literatur{s.c(q)}, die Linien dazwischen sind nachgezeichnet und geglättet (Catmull-Rom-Spline). Phasenanteile nach dem Hebelgesetz "
                   f"auf der Konode{s.c('callister')}; Gefügebestandteile aus dem Hebelgesetz knapp oberhalb der invarianten Reaktion.",
                   f"The phase diagram {tx(d['name'])} is schematic: the invariant points (temperature and composition) are taken "
                   f"from the literature{s.c(q)}; the lines between them are traced and smoothed (Catmull-Rom spline). Phase fractions by the lever rule on the tie line"
                   f"{s.c('callister')}; microconstituents from the lever rule just above the invariant reaction."))
    lv = res.get("lever")
    if lv:
        if lv.get("phases"):
            rows = [[tx(ph["name"]), num(ph["x"], 3, s.lang), num(100 * ph["frac"], 1, s.lang)] for ph in lv["phases"]]
            s.table("hebel", [s.L("Phase", "Phase"), s.L("Zusammensetzung", "Composition"), s.L("Anteil [%]", "Fraction [%]")], rows, "lrr",
                    tx(s.L(f"Hebelgesetz bei {lv['T']:g} °C, x = {lv['x']:g} ({lv['region']}).",
                           f"Lever rule at {lv['T']:g} °C, x = {lv['x']:g} ({lv['region']}).")), cites=["callister"] + q)
            _phase_values(s, lv["phases"])
            s.r.append(s.L(f"Bei {num(lv['T'], 0, s.lang)}\\,\\textdegree{{}}C liegt die Legierung im Feld {tx(lv['region'])}: "
                           + ", ".join(f"{num(100 * ph['frac'], 1, s.lang)}\\,\\% {tx(ph['name'])}" for ph in lv["phases"]) + ".",
                           f"At {num(lv['T'], 0, s.lang)}\\,\\textdegree{{}}C the alloy lies in the field {tx(lv['region'])}: "
                           + ", ".join(f"{num(100 * ph['frac'], 1, s.lang)}\\,\\% {tx(ph['name'])}" for ph in lv["phases"]) + "."))
        elif lv.get("note"):
            s.r.append(tx(lv["note"]))
    mic = res.get("micro")
    if mic and lv:
        p = {"kind": "sketch", "id": "gefuege", "title": mic.get("name") or "", "sketch": mic.get("sketch")}
        s.try_fig(lambda p=p: CH.fig_panel(p, s.lang), "gefuege-punkt",
                  tx(s.L(f"Gefüge bei {lv['T']:g} °C und x = {lv['x']:g} nach langsamer Abkühlung (Skizze, schematisch). {mic.get('caption', '')}",
                         f"Microstructure at {lv['T']:g} °C and x = {lv['x']:g} after slow cooling (sketch, schematic). {mic.get('caption', '')}")),
                  cites=list(mic.get("refs") or [])[:4], width="0.75", redraw=True)
    for k, cst in enumerate(res.get("constituents") or []):
        rows = [[tx(pt["name"]), num(100 * pt["frac"], 1, s.lang)] for pt in cst["parts"]]
        s.table(f"gefuege{k + 1}" if k else "gefuege", [s.L("Gefügebestandteil", "Microconstituent"), s.L("Anteil [%]", "Fraction [%]")],
                rows, "lr", tx(s.L(f"Gefügebestandteile unterhalb {cst['T']:g} °C ({cst['reaction']}).",
                                   f"Microconstituents below {cst['T']:g} °C ({cst['reaction']}).")), cites=["callister"] + q)
        s.r.append(s.L("Nach der Reaktion " + tx(cst["reaction"]) + " bei " + num(cst["T"], 0, s.lang) + "\\,\\textdegree{}C: "
                       + ", ".join(f"{num(100 * pt['frac'], 1, s.lang)}\\,\\% {tx(pt['name'])}" for pt in cst["parts"]) + ".",
                       "After the reaction " + tx(cst["reaction"]) + " at " + num(cst["T"], 0, s.lang) + "\\,\\textdegree{}C: "
                       + ", ".join(f"{num(100 * pt['frac'], 1, s.lang)}\\,\\% {tx(pt['name'])}" for pt in cst["parts"]) + "."))
    co = res.get("cooling")
    if co and co.get("events"):
        rows = [[num(e["T"], 0, s.lang), tx(e["from"]), tx(e["to"])] for e in co["events"]]
        s.table("abkuehlung", ["T [°C]", s.L("von", "from"), s.L("nach", "to")], rows, "rll",
                tx(s.L("Phasenwechsel beim langsamen Abkühlen (Gleichgewicht, schematisches Diagramm).",
                       "Phase changes on slow cooling (equilibrium, schematic diagram).")), cites=q)


# ----------------------------------------------------------------------------- Stahl
def w_stahl(s: Sec, res: dict, req: dict):
    s.unc(res)
    rows = []
    cmap = [("CE", "CE (IIW)", 2, "%", "en1011_2"), ("CET", "CET", 2, "%", "en1011_2"), ("Pcm", "Pcm", 3, "%", "ito1968"),
            ("Ms", "Ms", 0, "°C", "andrews1965"), ("Ac1", "Ac1", 0, "°C", "andrews1965"), ("Ac3", "Ac3", 0, "°C", "andrews1965")]
    for k, lab, nd, u, q in cmap:
        if res.get(k) is not None:
            rows.append([tx(lab), num(res[k], nd, s.lang, u if u != "%" else ""), "~\\cite{" + q + "}" if s.inc.get("citations", True) else ""])
            s.val(k, lab, res[k], nd, u if u != "%" else "")
    s.cite([c[4] for c in cmap])
    comp = res.get("comp") or {}
    ctext = ", ".join(f"{k} {num(v, 3, s.lang)}" for k, v in comp.items() if v)
    s.table("kennwerte", [s.L("Kennwert", "Quantity"), s.L("Wert", "Value"), s.L("Quelle", "Source")], rows, "lrl",
            tx(s.L(f"Kennwerte aus der Zusammensetzung (Ma.-%: {ctext}).", f"Quantities from the composition (wt%: {ctext}).")).replace(
                tx(ctext), ctext))
    s.m.append(s.L("Kohlenstoffäquivalente nach IIW (CE) und CET nach EN 1011-2" + s.c("en1011_2") + ", Pcm nach Ito und Bessyo"
                   + s.c("ito1968") + "; Ms, Ac1 und Ac3 nach den empirischen Formeln von Andrews" + s.c("andrews1965")
                   + " (gültig nur im Bereich der Stähle, aus denen sie gewonnen wurden).",
                   "Carbon equivalents after IIW (CE) and CET after EN 1011-2" + s.c("en1011_2") + ", Pcm after Ito and Bessyo"
                   + s.c("ito1968") + "; Ms, Ac1 and Ac3 by Andrews' empirical formulas" + s.c("andrews1965")
                   + " (valid only within the range of the steels they were derived from)."))
    for n in res.get("notes") or []:
        s.r.append(tx(n) + ".")
    ph = res.get("preheat")
    if ph:
        v = s.val("Tp", s.L("Vorwärmtemperatur", "Preheat temperature"), ph["Tp"], 0, "°C")
        s.r.append(s.L(f"Vorwärmtemperatur nach EN 1011-2, Verfahren B{s.c('en1011_2')}: {v} (Blechdicke {num(ph['d'], 0, s.lang)}\\,mm, "
                       f"Wasserstoff {num(ph['HD'], 0, s.lang)}\\,ml/100\\,g, Wärmeeinbringung {num(ph['Q'], 1, s.lang)}\\,kJ/mm).",
                       f"Preheat temperature after EN 1011-2, method B{s.c('en1011_2')}: {v} (plate thickness {num(ph['d'], 0, s.lang)}\\,mm, "
                       f"hydrogen {num(ph['HD'], 0, s.lang)}\\,ml/100\\,g, heat input {num(ph['Q'], 1, s.lang)}\\,kJ/mm)."))
        for w in ph.get("warn") or []:
            s.r.append(tx(w) + ".")
    hj = res.get("hj")
    if hj:
        vp = s.val("HJ", s.L("Anlassparameter", "Tempering parameter"), hj["P"], 0, text=f"{hj['P']:.0f}")
        s.r.append(s.L(f"Anlassparameter nach Hollomon und Jaffe{s.c('hollomonjaffe1945')} $P = T\\,(C + \\lg t)$ mit C = {num(hj['C'], 0, s.lang)}: P = {vp}",
                       f"Hollomon-Jaffe tempering parameter{s.c('hollomonjaffe1945')} $P = T\\,(C + \\lg t)$ with C = {num(hj['C'], 0, s.lang)}: P = {vp}")
                   + (s.L(f"; gleichwertig bei {num(hj['equiv']['T2_C'], 0, s.lang)}\\,\\textdegree{{}}C sind {num(hj['equiv']['t2_h'], 2, s.lang)}\\,h.",
                          f"; equivalent at {num(hj['equiv']['T2_C'], 0, s.lang)}\\,\\textdegree{{}}C is {num(hj['equiv']['t2_h'], 2, s.lang)}\\,h.")
                      if hj.get("equiv") else "."))
    cb = res.get("carb")
    if cb:
        src = cb.get("src") or {}
        q = [src.get("q")] if src.get("q") else []
        s.fig(_draw(CH.fig_carb, cb, s.lang), "aufkohlung",
              tx(s.L(f"Kohlenstoffprofil nach {cb['t_h']:g} h bei {cb['T_C']:g} °C (Lösung der Diffusionsgleichung, halbunendlicher Körper).",
                     f"Carbon profile after {cb['t_h']:g} h at {cb['T_C']:g} °C (solution of the diffusion equation, semi-infinite body).")),
              cites=["callister"] + q, width="0.6", **FP.carb(cb, s.lang, s.pid))
        vd = s.val("caseDepth", s.L("Einsatzhärtungstiefe (Grenzgehalt)", "Case depth (limit content)"), cb.get("depth_mm"), 2, "mm")
        s.m.append(s.L(f"Aufkohlung als Diffusion in einen halbunendlichen Körper mit konstanter Randkonzentration{s.c('callister')}: "
                       "$c(x,t) = c_s - (c_s - c_0)\\,\\mathrm{erf}(x / (2\\sqrt{Dt}))$, $D = D_0 \\exp(-Q/(RT))$ mit "
                       f"$D_0$ = {num(cb['D0'] * 1e6, 1, s.lang)}\\,mm$^2$/s und Q = {num(cb['Q_kJ'], 0, s.lang)}\\,kJ/mol{s.c(q)}.",
                       f"Carburising as diffusion into a semi-infinite body with constant surface concentration{s.c('callister')}: "
                       "$c(x,t) = c_s - (c_s - c_0)\\,\\mathrm{erf}(x / (2\\sqrt{Dt}))$, $D = D_0 \\exp(-Q/(RT))$ with "
                       f"$D_0$ = {num(cb['D0'] * 1e6, 1, s.lang)}\\,mm$^2$/s and Q = {num(cb['Q_kJ'], 0, s.lang)}\\,kJ/mol{s.c(q)}."))
        if vd:
            s.r.append(s.L(f"Der Gehalt {num(cb['c_limit'], 2, s.lang)}\\,\\% C wird in {vd} Tiefe erreicht.",
                           f"The content of {num(cb['c_limit'], 2, s.lang)}\\,\\% C is reached at a depth of {vd}."))
        s.data("profil", ["x_mm", "c"], list(zip(cb["x_mm"], cb["c"])), tx(s.L("Kohlenstoffprofil.", "Carbon profile.")),
               labels={"x_mm": "x [mm]", "c": s.L("C [Ma.-\\%]", "C [wt\\%]")}, plot={"x": "x_mm", "y": "c"})


# ----------------------------------------------------------------------------- Laminat
CRIT = {"maxstress": ("Maximalspannung", "Maximum stress"), "tsaihill": ("Tsai-Hill", "Tsai-Hill"),
        "tsaiwu": ("Tsai-Wu", "Tsai-Wu"), "hashin": ("Hashin", "Hashin")}


def w_laminat(s: Sec, res: dict, req: dict):
    mat = res.get("material")
    mq = sorted({v["key"] for v in (mat or {}).get("src", {}).values() if v.get("key")})
    recs = [v["rec"] for v in (mat or {}).get("src", {}).values() if not v.get("key") and v.get("rec")]
    if recs:                                    # an own ply of the library: its structured source goes into the references
        k = s.own_cite_rec(str(mat.get("name") or "ply"), recs[0])
        if k:
            mq.append(k)
    layup = req.get("layup") or ""
    e = res["eng"]
    rows = [[tx("E_x"), num(e["Ex"], 2, s.lang, "GPa")], [tx("E_y"), num(e["Ey"], 2, s.lang, "GPa")],
            [tx("G_xy"), num(e["Gxy"], 2, s.lang, "GPa")], [tx("ν_xy"), num(e["nuxy"], 3, s.lang)]]
    rows = [[r[0].replace("E\\_x", "$E_x$").replace("E\\_y", "$E_y$").replace("G\\_xy", "$G_{xy}$").replace("$\\nu$\\_xy", "$\\nu_{xy}$"), r[1]] for r in rows]
    s.table("steifigkeit", [s.L("Grösse", "Quantity"), s.L("Wert", "Value")], rows, "lr",
            tx(s.L(f"Ingenieurkonstanten des Laminats {layup} (Membran, aus A⁻¹).", f"Engineering constants of the laminate {layup} (membrane, from A⁻¹).")),
            cites=["daniel2006"] + mq)
    for k, lab, nd, u in (("Ex", "E_x", 2, "GPa"), ("Ey", "E_y", 2, "GPa"), ("Gxy", "G_xy", 2, "GPa"), ("nuxy", "ν_xy", 3, "")):
        s.val(k, lab, e[k], nd, u)
    fp = res.get("fpf") or {}
    rows = []
    for k, f in fp.items():
        if not f:
            continue
        rows.append([tx(CRIT.get(k, (k, k))[0 if s.de else 1]), num(f["R"], 2, s.lang), str(f["ply"]), num(f["angle"], 0, s.lang),
                     tx(LMN.mode_name(f.get("mode") or "", s.lang))])
        s.val(f"R-{k}", s.L(f"Reservefaktor {CRIT.get(k, (k,))[0]}", f"Reserve factor {CRIT.get(k, (k, k))[1]}"), f["R"], 2)
    s.table("versagen", [s.L("Kriterium", "Criterion"), "R", s.L("Lage", "Ply"), s.L("Winkel [°]", "Angle [°]"), s.L("Art", "Mode")],
            rows, "lrrrl", tx(s.L("Erstes Lagenversagen: Reservefaktor R (Last mal R bis zum Versagen der ersten Lage).",
                                  "First-ply failure: reserve factor R (load times R until the first ply fails).")),
            cites=["tsai1971", "azzi1965", "hashin1980"])
    s.fig(_draw(CH.fig_laminate, res, s.lang), "spannungen",
          tx(s.L(f"Spannungen in Lagenkoordinaten über die Dicke, Laminat {layup}.", f"Stresses in ply coordinates through the thickness, laminate {layup}.")),
          cites=["daniel2006"], width="0.85", **FP.laminate(s.lang, s.pid))
    s.m.append(s.L(f"Klassische Laminattheorie{s.c(['daniel2006', 'jones1999'])}: reduzierte Steifigkeiten je Lage, Transformation in "
                   "Laminatkoordinaten, ABD-Matrix, Verzerrungen und Krümmungen aus den Schnittgrössen. Versagenskriterien: "
                   f"Maximalspannung, Tsai-Hill{s.c('azzi1965')}, Tsai-Wu{s.c('tsai1971')} (F₁₂* = {num(float(req.get('F12') if req.get('F12') not in (None, '') else -0.5), 2, s.lang)}) "
                   f"und Hashin{s.c('hashin1980')}; ausgewertet an Ober- und Unterseite jeder Lage."
                   + (f" Lagenkennwerte {tx(mat['name'])}{s.c(mq)}." if mat else " Lagenkennwerte vom Nutzer."),
                   f"Classical laminate theory{s.c(['daniel2006', 'jones1999'])}: reduced stiffnesses per ply, transformation into laminate "
                   "coordinates, ABD matrix, strains and curvatures from the stress resultants. Failure criteria: maximum stress, "
                   f"Tsai-Hill{s.c('azzi1965')}, Tsai-Wu{s.c('tsai1971')} (F₁₂* = {num(float(req.get('F12') if req.get('F12') not in (None, '') else -0.5), 2, s.lang)}) "
                   f"and Hashin{s.c('hashin1980')}; evaluated at the top and bottom of each ply."
                   + (f" Ply properties {tx(mat['name'])}{s.c(mq)}." if mat else " Ply properties entered by the user.")).replace("F₁₂*", "$F_{12}^*$"))
    if fp:
        worst = min((f for f in fp.values() if f), key=lambda f: f["R"])
        s.r.append(s.L(f"Die erste Lage versagt bei R = {num(worst['R'], 2, s.lang)} (Lage {worst['ply']}, {num(worst['angle'], 0, s.lang)}\\,\\textdegree{{}}).",
                       f"The first ply fails at R = {num(worst['R'], 2, s.lang)} (ply {worst['ply']}, {num(worst['angle'], 0, s.lang)}\\,\\textdegree{{}})."))
    if not res.get("symmetric"):
        s.r.append(s.L("Das Laminat ist nicht symmetrisch (B ≠ 0): Membran- und Biegeverformung sind gekoppelt.",
                       "The laminate is not symmetric (B ≠ 0): membrane and bending deformation are coupled.").replace("≠", "$\\neq$"))


# ----------------------------------------------------------------------------- Ermüdung
def w_ermuedung(s: Sec, res: dict, req: dict):
    model = req.get("model") or "none"
    if res.get("fit"):
        f = res["fit"]
        best = f.get("mle") or f["lsq"]
        n_target = float(req["N_target"]) if req.get("N_target") else None
        spec = FP.sn(res, s.lang, s.pid, n_target)
        s.fig(_draw(CH.fig_sn, res, s.lang, N_target=n_target), "woehler",
              tx(s.L("Wöhlerlinie nach Basquin", "S-N curve after Basquin")) + "{parts}" + FP.out_words(spec) + ".",
              cites=["basquin1910"] + (["nelson1990"] if f.get("mle") else []), width="0.7", **spec)
        rows = [[s.L("kleinste Quadrate", "least squares"), num(f["lsq"]["sigma_f"], 0, s.lang), num(f["lsq"]["b"], 4, s.lang),
                 num(f["lsq_fit"]["r2"], 3, s.lang)]]
        if f.get("mle"):
            rows.append([s.L("Maximum Likelihood", "maximum likelihood"), num(f["mle"]["sigma_f"], 0, s.lang), num(f["mle"]["b"], 4, s.lang), "--"])
        s.table("basquin", [s.L("Verfahren", "Method"), "σ_f' [MPa]", "b", "R²"], rows, "lrrr",
                tx(s.L(f"Basquin-Parameter ({f['n_fail']} Brüche, {f['n_runout']} Durchläufer).",
                       f"Basquin parameters ({f['n_fail']} failures, {f['n_runout']} run-outs).")), cites=["basquin1910", "astme739"])
        vs = s.val("sigmaf", "σ_f'", best["sigma_f"], 0, "MPa")
        vb = s.val("b", s.L("Basquin-Exponent", "Basquin exponent"), best["b"], 4)
        s.m.append(s.L(f"Wöhlerlinie nach Basquin{s.c('basquin1910')} $\\sigma_a = \\sigma_f' (2N)^b$, ausgeglichen als lg N über lg σ_a "
                       f"nach ASTM E739{s.c('astme739')}" + (f"; Durchläufer als zensierte Werte nach Maximum Likelihood{s.c('nelson1990')}" if f.get("mle") else "") + ".",
                       f"S-N curve after Basquin{s.c('basquin1910')} $\\sigma_a = \\sigma_f' (2N)^b$, fitted as lg N on lg σ_a "
                       f"after ASTM E739{s.c('astme739')}" + (f"; run-outs as censored values by maximum likelihood{s.c('nelson1990')}" if f.get("mle") else "") + ".").replace("σ_a", "$\\sigma_a$"))
        s.r.append(s.L(f"Basquin: σ_f' = {vs}, b = {vb}.", f"Basquin: σ_f' = {vs}, b = {vb}.").replace("σ_f'", "$\\sigma_f'$"))
        if model != "none":
            names = {"goodman": "Goodman", "gerber": "Gerber", "soderberg": "Soderberg", "morrow": "Morrow", "swt": "Smith-Watson-Topper"}
            s.m.append(s.L(f"Mittelspannungen wurden nach {names.get(model, model)}{s.c(['swt1970'] if model == 'swt' else ['dowling'])} in "
                           "gleichwertige Wechselamplituden umgerechnet.",
                           f"Mean stresses were converted to equivalent fully reversed amplitudes after {names.get(model, model)}"
                           f"{s.c(['swt1970'] if model == 'swt' else ['dowling'])}."))
            if res.get("compressive"):
                s.m.append(s.L("Druckmittelspannungen wurden dabei konservativ nicht angerechnet ($\\sigma_{ar} = \\sigma_a$).",
                               "Compressive mean stresses were conservatively not credited ($\\sigma_{ar} = \\sigma_a$)."))
        if res.get("S_at_N"):
            vn = s.val("SatN", s.L("Dauerfestigkeit bei N", "Strength at N"), res["S_at_N"], 0, "MPa")
            s.r.append(s.L(f"Bei N = {big(float(req['N_target']), s.lang)} ergibt die Linie {vn}.",
                           f"At N = {big(float(req['N_target']), s.lang)} the curve gives {vn}."))
        s.data("woehler", ["N", "sar", "runout"], [[p["N"], p["sar"], int(p["runout"])] for p in res["points"]],
               tx(s.L("Wöhlerversuche (gleichwertige Amplitude).", "Fatigue tests (equivalent amplitude).")),
               labels={"N": "N", "sar": r"$\sigma_{ar}$ [MPa]"}, plot={"x": "N", "y": "sar", "style": "marks"})
    mr = res.get("marin")
    if mr:
        rows = [[k, num(mr[k], 3, s.lang)] for k in ("ka", "kb", "kc", "kd", "ke")] + [["Se'", num(mr["Se_prime"], 0, s.lang, "MPa")],
                                                                                     ["Se", num(mr["Se"], 0, s.lang, "MPa")]]
        s.table("marin", [s.L("Faktor", "Factor"), s.L("Wert", "Value")], [[tx(a), b] for a, b in rows], "lr",
                tx(s.L("Dauerfestigkeit des Bauteils nach Marin (Näherungen nach Shigley).", "Component endurance limit after Marin (approximations after Shigley).")),
                cites=["shigley"])
        vse = s.val("Se", s.L("Bauteil-Dauerfestigkeit", "Component endurance limit"), mr["Se"], 0, "MPa")
        s.m.append(s.L(f"Bauteildauerfestigkeit $S_e = k_a k_b k_c k_d k_e S_e'$ nach Marin mit den Faktoren aus Shigley{s.c('shigley')}"
                       + ("; $S_e'$ aus der Stahlnäherung $0{,}5\\,R_m$ (höchstens 700\\,MPa)." if "Näherung" in " ".join(mr.get("notes") or []) else "."),
                       f"Component endurance limit $S_e = k_a k_b k_c k_d k_e S_e'$ after Marin with factors from Shigley{s.c('shigley')}"
                       + ("; $S_e'$ from the steel approximation $0.5\\,R_m$ (at most 700\\,MPa)." if "Näherung" in " ".join(mr.get("notes") or []) else ".")))
        s.r.append(s.L(f"Bauteildauerfestigkeit: {vse}.", f"Component endurance limit: {vse}."))
    if res.get("haigh"):
        s.fig(_draw(CH.fig_haigh, res, s.lang), "haigh", tx(s.L(f"Haigh-Diagramm mit S_e = {res['haigh_Se']:.0f} MPa.",
                                                               f"Haigh diagram with S_e = {res['haigh_Se']:.0f} MPa.")), cites=["dowling"], width="0.65",
              **FP.haigh(res, s.lang, s.pid))
    rf = res.get("rainflow")
    if rf:
        s.fig(_draw(CH.fig_rainflow, rf, s.lang, miner=res.get("miner")), "rainflow",
              tx(s.L(f"Rainflow-Zählung ({rf['n_cycles']:g} Zyklen).", f"Rainflow count ({rf['n_cycles']:g} cycles).")),
              cites=["astme1049"], width="0.6", **FP.rainflow(rf, res.get("miner"), s.lang, s.pid))
        if any(c.get("d") and math.isfinite(c["d"]) for c in (res.get("miner") or {}).get("rows") or []):
            s.panel(_draw(CH.fig_miner, res["miner"], s.lang), "schaedigung", s.L("Schädigung je Zyklus", "Damage per cycle"),
                    tx(s.L("Schädigung je Zyklus über der Schwingbreite (lineare Schadensakkumulation).",
                           "Damage per cycle versus range (linear damage accumulation).")), **FP.miner_panel(s.lang, s.pid))
        s.m.append(s.L(f"Lastfolge mit dem Rainflow-Verfahren nach ASTM E1049{s.c('astme1049')} gezählt.",
                       f"Load history counted by the rainflow method after ASTM E1049{s.c('astme1049')}."))
        mi = res.get("miner")
        if mi:
            vd = s.val("D", s.L("Schadenssumme", "Damage sum"), mi["D"], 4, text=f"{mi['D']:.4g}")
            s.m.append(s.L(f"Schadenssumme linear nach Palmgren-Miner{s.c('miner1945')}.", f"Damage summed linearly after Palmgren-Miner{s.c('miner1945')}."))
            if mi.get("compressive") and not res.get("compressive"):
                s.m.append(s.L("Druckmittelspannungen der Zyklen wurden konservativ nicht angerechnet ($\\sigma_{ar} = \\sigma_a$).",
                               "Compressive mean stresses of the cycles were conservatively not credited ($\\sigma_{ar} = \\sigma_a$)."))
            s.r.append(s.L(f"Schadenssumme je Durchlauf D = {vd}" + (f", rechnerisch {num(mi['blocks_to_failure'], 0, s.lang)} Durchläufe bis zum Bruch." if mi.get("blocks_to_failure") and mi["blocks_to_failure"] < 1e12 else "."),
                           f"Damage per pass D = {vd}" + (f", i.e. {num(mi['blocks_to_failure'], 0, s.lang)} passes to failure." if mi.get("blocks_to_failure") and mi["blocks_to_failure"] < 1e12 else ".")))


# ----------------------------------------------------------------------------- Weibull, Bruch
def w_weibull(s: Sec, res: dict, req: dict):
    meth = res["method"]
    best = res[meth]
    spec = FP.weibull(res, s.lang, s.pid)
    s.fig(_draw(CH.fig_weibull, res, s.lang), "diagramm",
          tx(s.L(f"Weibull-Diagramm ({best['n']} Proben)", f"Weibull plot ({best['n']} specimens)")) + "{parts}" + FP.out_words(spec) + ".",
          cites=["weibull1951", "bernard1953"], width="0.65", **spec)
    bo = res.get("boot") or {}
    rows = [[s.L("Weibull-Modul m", "Weibull modulus m"), num(best["m"], 2, s.lang),
             (num(bo["m_ci"][0], 2, s.lang) + " -- " + num(bo["m_ci"][1], 2, s.lang)) if bo else "--"],
            [s.L("Skalenparameter σ₀", "Scale parameter σ₀"), num(best["sigma0"], 1, s.lang),
             (num(bo["sigma0_ci"][0], 1, s.lang) + " -- " + num(bo["sigma0_ci"][1], 1, s.lang)) if bo else "--"]]
    for P, v in res["q"].items():
        rows.append([s.L(f"Festigkeit bei P_f = {float(P) * 100:g} %", f"Strength at P_f = {float(P) * 100:g} %"), num(v, 1, s.lang), "--"])
    lev = int(round(100 * bo.get("level", 0.9)))
    s.table("kennwerte", [s.L("Grösse", "Quantity"), s.L("Wert", "Value"), s.L(f"{lev}-%-Bereich", f"{lev} % interval")],
            [[tx(r[0]), r[1], r[2]] for r in rows], "lrr",
            tx(s.L(f"Weibull-Parameter ({'Maximum Likelihood' if meth == 'mle' else 'Rangregression'}).",
                   f"Weibull parameters ({'maximum likelihood' if meth == 'mle' else 'rank regression'}).")),
            cites=["weibull1951"] + (["astmc1239"] if meth == "mle" else ["bernard1953"]) + (["efron1993"] if bo else []))
    vm = s.val("m", s.L("Weibull-Modul", "Weibull modulus"), best["m"], 2)
    vs = s.val("sigma0", s.L("Skalenparameter", "Scale parameter"), best["sigma0"], 1)
    s.m.append(s.L(f"Zweiparametrige Weibull-Verteilung{s.c('weibull1951')} $P_f = 1 - \\exp(-(\\sigma/\\sigma_0)^m)$, "
                   + (f"Parameter nach Maximum Likelihood (ASTM C1239{s.c('astmc1239')}, ohne Korrekturfaktor für kleine Stichproben)"
                      if meth == "mle" else f"Parameter aus der Regression der Ränge $F_i = (i - 0{{,}}3)/(n + 0{{,}}4)${s.c('bernard1953')}")
                   + (f"; Vertrauensbereiche durch parametrischen Bootstrap{s.c('efron1993')} ({bo['B']} Stichproben, Startwert {bo['seed']})." if bo else "."),
                   f"Two-parameter Weibull distribution{s.c('weibull1951')} $P_f = 1 - \\exp(-(\\sigma/\\sigma_0)^m)$, "
                   + (f"parameters by maximum likelihood (ASTM C1239{s.c('astmc1239')}, without small-sample correction factor)"
                      if meth == "mle" else f"parameters from regression on the ranks $F_i = (i - 0.3)/(n + 0.4)${s.c('bernard1953')}")
                   + (f"; confidence intervals by parametric bootstrap{s.c('efron1993')} ({bo['B']} samples, seed {bo['seed']})." if bo else ".")))
    s.r.append(s.L(f"Weibull-Modul m = {vm}, Skalenparameter σ₀ = {vs}.", f"Weibull modulus m = {vm}, scale parameter σ₀ = {vs}.").replace("σ₀", "$\\sigma_0$"))
    sz = res.get("size")
    if sz:
        v2 = s.val("sigma2", s.L("Festigkeit beim zweiten Volumen", "Strength at the second volume"), sz["sigma2"], 1)
        s.m.append(s.L(f"Grösseneffekt über effektive Volumina{s.c(['weibull1951', 'quinn2003'])}: $\\sigma_2/\\sigma_1 = (V_1/V_2)^{{1/m}}$.",
                       f"Size effect via effective volumes{s.c(['weibull1951', 'quinn2003'])}: $\\sigma_2/\\sigma_1 = (V_1/V_2)^{{1/m}}$."))
        s.r.append(s.L(f"Auf das zweite effektive Volumen übertragen: σ₀ = {v2}.", f"Scaled to the second effective volume: σ₀ = {v2}.").replace("σ₀", "$\\sigma_0$"))
    s.data("werte", ["sigma", "F"], list(zip(res["lsq"]["x"], res["lsq"]["F"])), tx(s.L("Festigkeiten und Ränge.", "Strengths and ranks.")),
           labels={"sigma": r"$\sigma$", "F": "F"}, plot={"x": "sigma", "y": "F", "style": "marks"})


def w_bruch(s: Sec, res: dict, req: dict):
    s.unc(res)
    kq = res.get("kq")
    if kq:
        geom = {"senb": "SE(B)", "ct": "C(T)"}.get((req.get("kq") or {}).get("geom", "senb"), "")
        rows = [[tx(c["name"]), num(c["value"], 3, s.lang), num(c.get("limit"), 3, s.lang), s.L("ja", "yes") if c["ok"] else s.L("nein", "no")]
                for c in kq["checks"]]
        s.table("e399", [s.L("Prüfung", "Check"), s.L("Wert", "Value"), s.L("Grenze", "Limit"), "OK"], rows, "lrrl",
                tx(s.L(f"Gültigkeit nach ASTM E399, Probe {geom}.", f"Validity after ASTM E399, specimen {geom}.")), cites=["astme399"])
        vk = s.val("KQ", "K_Q", kq["K"], 2, "MPa√m")
        s.m.append(s.L(f"K_Q nach ASTM E399{s.c('astme399')} mit der Geometriefunktion f(a/W) der Probe {geom}.",
                       f"K_Q after ASTM E399{s.c('astme399')} with the geometry function f(a/W) of the {geom} specimen.").replace("K_Q", "$K_Q$"))
        s.r.append(s.L(f"$K_Q$ = {vk}; " + ("die Prüfungen sind erfüllt, $K_Q$ gilt als $K_{Ic}$." if kq["valid_KIc"] else
                                           ("mindestens eine Prüfung ist nicht erfüllt, $K_Q$ ist kein gültiger $K_{Ic}$." if kq["complete"]
                                            else "nicht alle Prüfungen sind möglich (Rp oder P_max fehlt).")),
                       f"$K_Q$ = {vk}; " + ("all checks pass, $K_Q$ qualifies as $K_{Ic}$." if kq["valid_KIc"] else
                                            ("at least one check fails, $K_Q$ is not a valid $K_{Ic}$." if kq["complete"]
                                             else "not all checks are possible (Rp or P_max missing)."))).replace("P_max", "$P_{max}$"))
    cr = res.get("crack")
    if cr:
        s.fig(_draw(CH.fig_crack, cr, s.lang), "risslaenge", tx(s.L("Kritische Risslänge über der Spannung.", "Critical crack length versus stress.")),
              cites=["anderson"], width="0.6", **FP.crack(s.lang, s.pid))
        va = s.val("ac", s.L("kritische Risslänge", "critical crack length"), cr["a_c_mm"], 2, "mm")
        s.m.append(s.L(f"Kritische Risslänge $a_c = (1/\\pi)(K_{{Ic}}/(Y\\sigma))^2${s.c('anderson')}.",
                       f"Critical crack length $a_c = (1/\\pi)(K_{{Ic}}/(Y\\sigma))^2${s.c('anderson')}."))
        s.r.append(s.L(f"Bei σ = {num(cr['sigma'], 0, s.lang)}\\,MPa und Y = {num(cr['Y'], 2, s.lang)} ist die kritische Risslänge {va}.",
                       f"At σ = {num(cr['sigma'], 0, s.lang)}\\,MPa and Y = {num(cr['Y'], 2, s.lang)} the critical crack length is {va}.").replace("σ", "$\\sigma$"))


# ----------------------------------------------------------------------------- Härte
def w_haerte(s: Sec, res: dict, req: dict):
    s.unc(res)
    meth = res["method"]
    q = {"HV": "iso6507", "HBW": "iso6506", "HK": "iso4545"}[meth]
    ok = [r for r in res["rows"] if "value" in r]
    if ok:
        rows = [[str(i + 1), num(r["d"], 4, s.lang), tx(r["scale"]), num(r["value"], 0 if r["value"] >= 100 else 1, s.lang)] for i, r in enumerate(ok)]
        st = res["stats"]
        s.table("eindruecke", ["#", "d [mm]", s.L("Skala", "Scale"), s.L("Härte", "Hardness")], rows, "rrlr",
                tx(s.L(f"Härte aus den Eindrücken ({meth}).", f"Hardness from the indents ({meth}).")), cites=[q])
        vm = s.val("mean", s.L("Mittlere Härte", "Mean hardness"), st["mean"], 0 if st["mean"] >= 100 else 1, ok[0]["scale"].split()[0])
        vs = s.val("sd", s.L("Standardabweichung", "Standard deviation"), st.get("sd"), 1)
        names = {"HV": "Vickers", "HBW": "Brinell", "HK": "Knoop"}
        form = {"HV": "HV = 0{,}1891\\,F/d^2", "HBW": "HBW = 0{,}102 \\cdot 2F/(\\pi D (D - \\sqrt{D^2 - d^2}))", "HK": "HK = 1{,}451\\,F/d^2"}[meth]
        if not s.de:
            form = form.replace("{,}", ".")
        s.m.append(s.L(f"Härte nach {names[meth]}{s.c(q)}: ${form}$ (F in N, d in mm).", f"Hardness after {names[meth]}{s.c(q)}: ${form}$ (F in N, d in mm)."))
        s.r.append(s.L(f"Mittlere Härte {vm}" + (f" (Standardabweichung {vs}, n = {st['n']})." if vs else "."),
                       f"Mean hardness {vm}" + (f" (standard deviation {vs}, n = {st['n']})." if vs else ".")))
        for r in ok:
            for n in r.get("notes") or []:
                s.r.append(tx(n) + ".")
    if res.get("converted") and res.get("table"):
        tb = res["table"]
        key = "umwertung-" + slugify(tb["name"], 20)
        if s.inc.get("citations", True):
            s.b.add_citation(key, "misc", title=tex_escape(tb["source"] or tb["name"]),
                             note=tex_escape(s.L("vom Nutzer geladene Umwertungstabelle", "conversion table loaded by the user")))
        cv = res["converted"]
        to = (req.get("convert") or {}).get("to")
        if cv.get("value") is not None:
            v = s.val("conv", s.L(f"Umgewertet in {to}", f"Converted to {to}"), cv["value"], 1, to if to == "Rm" else "")
            s.r.append(s.L(f"Umgewertet nach der Tabelle~\\cite{{{key}}} (linear interpoliert): {v} {tx(to)}.",
                           f"Converted with the table~\\cite{{{key}}} (linear interpolation): {v} {tx(to)}."))
        else:
            s.r.append(tx(cv.get("note") or ""))
    elif res.get("rule"):
        v = s.val("RmRule", s.L("Zugfestigkeit (Faustregel)", "Tensile strength (rule of thumb)"), res["rule"]["value"], 0, "MPa")
        # no citation: the origin of the factor is not confirmed (the page says so as well)
        s.r.append(s.L(f"Nur als Faustregel für Stahl (Herkunft des Faktors nicht bestätigt): $R_m \\approx 3{{,}}3\\cdot HV$ = {v} (keine Umwertung nach Norm).",
                       f"Only as a rule of thumb for steel (origin of the factor not confirmed): $R_m \\approx 3.3\\cdot HV$ = {v} (not a standard conversion)."))
    g = res.get("grain")
    if g:
        vg = s.val("G", s.L("Korngrössenkennzahl G", "Grain size number G"), g["G"], 1)
        s.m.append(s.L(f"Korngrösse nach ASTM E112{s.c('astme112')}" + (": Linienschnittverfahren, $G = -6{,}6457 \\lg \\bar\\ell - 3{,}298$ ($\\bar\\ell$ in mm)."
                                                                      if "l_mm" in g else ": Planimetrie, $G = 3{,}3219 \\lg N_A - 2{,}954$."),
                       f"Grain size after ASTM E112{s.c('astme112')}" + (": intercept method, $G = -6.6457 \\lg \\bar\\ell - 3.298$ ($\\bar\\ell$ in mm)."
                                                                         if "l_mm" in g else ": planimetric method, $G = 3.3219 \\lg N_A - 2.954$.")))
        if "l_mm" in g:
            vl = s.val("l", s.L("mittlere Sehnenlänge", "mean intercept length"), g["l_um"], 1, "µm")
            s.r.append(s.L(f"Mittlere Sehnenlänge {vl}, Korngrössenkennzahl G = {vg}.", f"Mean intercept length {vl}, grain size number G = {vg}."))
        else:
            s.r.append(s.L(f"Korngrössenkennzahl G = {vg}.", f"Grain size number G = {vg}."))
    hp = res.get("hp")
    if hp:
        spec = FP.hp(hp, s.lang, s.pid)
        s.fig(_draw(CH.fig_hp, hp, s.lang), "hallpetch", tx(s.L("Hall-Petch-Auftragung", "Hall-Petch plot")) + FP.out_words(spec) + ".",
              cites=["hall1951", "petch1953"], width="0.55", **spec)
        v0 = s.val("hpSigma0", "σ₀", hp["sigma0"], 0, "MPa")
        vk = s.val("hpK", "k_y", hp["k"], 3, "MPa√m")
        s.m.append(s.L(f"Hall-Petch-Gerade{s.c(['hall1951', 'petch1953'])} $\\sigma_y = \\sigma_0 + k_y d^{{-1/2}}$.",
                       f"Hall-Petch line{s.c(['hall1951', 'petch1953'])} $\\sigma_y = \\sigma_0 + k_y d^{{-1/2}}$."))
        s.r.append(s.L(f"Hall-Petch: $\\sigma_0$ = {v0}, $k_y$ = {vk} ($R^2$ = {num(hp['r2'], 3, s.lang)}).",
                       f"Hall-Petch: $\\sigma_0$ = {v0}, $k_y$ = {vk} ($R^2$ = {num(hp['r2'], 3, s.lang)})."))


# ----------------------------------------------------------------------------- Korrosion, Kriechen
_J_LAB = r"$j$ [$\mu$A/cm$^2$]"
_I_LAB = r"$I$ [$\mu$A]"


def _curve_data(s: Sec, id: str, cols, xs, ys, desc: str, labels: dict, plot: dict, absolute: bool = False):
    """Die Punkte hinter einer Korrosionsabbildung als CSV (wie gezeichnet, also ohne ausgeschlossene Punkte und für die
    Darstellung ausgedünnt; die vollständige Messung liegt den Messdaten bei). absolute: eine dritte Spalte |y| für die
    logarithmische Achse."""
    rows = []
    for a, b in zip(xs or [], ys or []):
        try:
            a, b = float(a), float(b)
        except (TypeError, ValueError):
            continue
        if math.isfinite(a) and math.isfinite(b):
            rows.append([a, b, abs(b)] if absolute else [a, b])
    s.data(id, list(cols), rows, tx(desc), labels=labels, plot=plot)


def _pol_data(s: Sec, id: str, curve: dict, ref, desc: str):
    """Polarisationskurve E, j, |j|."""
    if curve:
        _curve_data(s, id, ["E_V", "j_uA_cm2", "abs_j_uA_cm2"], curve.get("E"), curve.get("j"), desc,
                    {"E_V": tx(CH._e_axis(ref, s.lang)), "j_uA_cm2": _J_LAB, "abs_j_uA_cm2": "$|j|$ [$\\mu$A/cm$^2$]"},
                    {"x": "abs_j_uA_cm2", "y": "E_V"}, absolute=True)


_THIN = (" Für die Darstellung ausgedünnt; die vollständige Messung liegt den Messdaten bei.",
         " Thinned for plotting; the full measurement is in the measurement files.")


def _ocp_text(s: Sec, o: dict, req: dict):
    fc = _file_cite(s, s.ctx.get(req["ocp_item"])) if req.get("ocp_item") else ""
    s.fig(_draw(CH.fig_ocp, o, s.lang), "ocp",
          tx(s.L("Ruhepotential über der Zeit", "Open-circuit potential over time")) + "{parts}." + fc,
          cites=["astmg59"], width="0.65", **FP.ocp(o, s.lang, s.pid))
    c = o.get("curve") or {}
    _curve_data(s, "ocp-kurve", ["t_s", "E_V"], c.get("t"), c.get("E"),
                s.L("Ruhepotential über der Zeit.", "Open-circuit potential over time."),
                {"t_s": "$t$ [s]", "E_V": tx(CH._e_axis(o.get("ref") or req.get("ref"), s.lang))}, {"x": "t_s", "y": "E_V"})
    ve = s.val("ocpE", s.L("Ruhepotential", "Open-circuit potential"), o["E_end"] * 1e3, 1, "mV")
    vd = s.val("ocpDrift", s.L("Drift des Ruhepotentials", "Drift of the open-circuit potential"), o["drift"], 2, "mV/min")
    w = num(o["window_s"], 0, s.lang)
    s.m.append(s.L(f"Ruhepotential: Mittel über die letzten {w}\\,s der Aufzeichnung, Drift als Steigung einer Geraden über dasselbe Fenster; "
                   f"vor der Polarisation soll das Potential stabil sein (ASTM G59{s.c('astmg59')}, ISO 17475{s.c('iso17475')}), "
                   f"Grenze hier {num(o['drift_limit'], 1, s.lang)}\\,mV/min.",
                   f"Open-circuit potential: mean over the last {w}\\,s of the record, drift as the slope of a straight line over the same window; "
                   f"the potential is to be stable before the scan (ASTM G59{s.c('astmg59')}, ISO 17475{s.c('iso17475')}), "
                   f"limit here {num(o['drift_limit'], 1, s.lang)}\\,mV/min."))
    shape = {"ennobling": ("steigt (Deckschichtbildung)", "rises (film growth)"), "activating": ("fällt (Aktivierung)", "falls (activation)"),
             "peak": ("durchläuft ein Maximum", "passes a maximum"), "flat": ("bleibt flach", "stays flat")}[o["shape"]]
    stab = s.L("stabil", "stable") if o["stable"] else s.L("noch nicht stabil: $E_{corr}$ und $i_{corr}$ gelten als vorläufig",
                                                           "not yet stable: $E_{corr}$ and $i_{corr}$ count as provisional")
    s.r.append(s.L(f"Ruhepotential nach {num(o['t_total'], 0, s.lang)}\\,s: {ve}, Drift {vd} ({stab}); der Verlauf {shape[0]}.",
                   f"Open-circuit potential after {num(o['t_total'], 0, s.lang)}\\,s: {ve}, drift {vd} ({stab}); the record {shape[1]}."))
    if o.get("dE_corr") is not None and abs(o["dE_corr"]) > 0.03:
        s.r.append(s.L(f"Das $E_{{corr}}$ der Polarisation liegt {num(o['dE_corr'] * 1e3, 0, s.lang)}\\,mV vom Ruhepotential entfernt: "
                       "der kathodische Beginn des Durchlaufs hat die Oberfläche verändert.",
                       f"The $E_{{corr}}$ of the scan lies {num(o['dE_corr'] * 1e3, 0, s.lang)}\\,mV from the open-circuit potential: "
                       "the cathodic start of the scan altered the surface."))


def _pdp_text(s: Sec, res: dict, req: dict):
    pas, br, fl = res.get("passive"), res.get("breakdown"), res.get("flags") or {}
    if fl.get("n_over") or fl.get("n_lost"):
        s.m.append(s.L(f"Punkte mit Gerätemeldung \\emph{{Overload}} ({fl.get('n_over', 0)}) und Punkte, an denen das Arbeitselektrodenpotential "
                       f"mehr als 50\\,mV vom angelegten abweicht ({fl.get('n_lost', 0)}; iR-Abfall, Strombegrenzung), gehen in keinen Ausgleich ein.",
                       f"Points flagged \\emph{{Overload}} by the instrument ({fl.get('n_over', 0)}) and points where the working-electrode potential "
                       f"deviates by more than 50\\,mV from the applied one ({fl.get('n_lost', 0)}; iR drop, current limit) enter no fit."))
    s.m.append(s.L(f"Passivbereich: längster Abschnitt oberhalb $E_{{corr}}$ + 0{{,}}1\\,V mit $|\\mathrm{{d}}\\lg j/\\mathrm{{d}}E| < 0{{,}}5$\\,dec/V, "
                   f"mindestens 0{{,}}2\\,V breit und unter 1\\,mA/cm$^2$; $i_{{pass}}$ als Median. Durchbruchpotential $E_b$: erstes Potential, "
                   f"an dem $|j|$ {num(res['j_b'], 0, s.lang)}\\,µA/cm$^2$ überschreitet und darüber bleibt (ASTM G5{s.c('astmg5')}, G61{s.c('astmg61')}, "
                   "ISO 17475); Stromtransienten als Abfälle um mehr als das Doppelte zwischen zwei Schritten bei steigendem Potential (metastabile Lochkeime).",
                   f"Passive range: longest stretch above $E_{{corr}}$ + 0.1\\,V with $|\\mathrm{{d}}\\lg j/\\mathrm{{d}}E| < 0.5$\\,dec/V, "
                   f"at least 0.2\\,V wide and below 1\\,mA/cm$^2$; $i_{{pass}}$ as the median. Breakdown potential $E_b$: first potential where "
                   f"$|j|$ exceeds {num(res['j_b'], 0, s.lang)}\\,µA/cm$^2$ and stays above (ASTM G5{s.c('astmg5')}, G61{s.c('astmg61')}, "
                   "ISO 17475); current transients as drops by more than a factor of two between two steps while the potential rises (metastable pits)."))
    if pas:
        v0 = s.val("passE0", s.L("Beginn des Passivbereichs", "Start of the passive range"), pas["E0"], 3, "V")
        v1 = s.val("passE1", s.L("Ende des Passivbereichs", "End of the passive range"), pas["E1"], 3, "V")
        vp = s.val("ipass", "i_pass", pas["j_pass"], 3, "µA/cm²")
        s.r.append(s.L(f"Passivbereich von {v0} bis {v1} ({num(pas['width'], 2, s.lang)}\\,V), $i_{{pass}}$ = {vp}.",
                       f"Passive range from {v0} to {v1} ({num(pas['width'], 2, s.lang)}\\,V), $i_{{pass}}$ = {vp}."))
    else:
        s.r.append(s.L("Kein Passivbereich im Durchlauf.", "No passive range in the scan."))
    ide = res.get("ident") or {}
    if br:
        vb = s.val("Eb", "E_b", br["E_b"], 3, "V")
        tp = s.L(" (oberhalb von +1\\,V vs. SCE: Sauerstoffentwicklung bzw. Transpassivität, kein Lochfrass)",
                 " (above +1\\,V vs SCE: oxygen evolution or transpassivity, not pitting)") if ide.get("transpassive") else ""
        s.r.append(s.L(f"$|j|$ überschreitet {num(res['j_b'], 0, s.lang)}\\,µA/cm$^2$ bei $E_b$ = {vb}{tp}.",
                       f"$|j|$ exceeds {num(res['j_b'], 0, s.lang)}\\,µA/cm$^2$ at $E_b$ = {vb}{tp}."))
    elif res.get("E_max") is not None:
        s.r.append(s.L(f"$|j|$ bleibt bis {num(res['E_max'], 2, s.lang)}\\,V unter {num(res['j_b'], 0, s.lang)}\\,µA/cm$^2$.",
                       f"$|j|$ stays below {num(res['j_b'], 0, s.lang)}\\,µA/cm$^2$ up to {num(res['E_max'], 2, s.lang)}\\,V."))
    n = res.get("transients") or 0
    vt = s.val("nTrans", s.L("Stromtransienten", "Current transients"), n, 0)
    s.r.append(s.L(f"Stromtransienten vor dem Durchbruch: {vt}.", f"Current transients before breakdown: {vt}."))


def _ident_text(s: Sec, res: dict, req: dict):
    from labcalc import polarisation as PZ
    ide = res["ident"]
    cands = ide.get("candidates") or []
    if not cands:
        return
    refs = PZ.references()
    el = PZ.electrolytes().get(ide.get("electrolyte") or "other") or {}
    rn = refs.get(ide.get("ref") or "")
    scale = s.L(f"Potentiale gegen {tx(rn['de'])} gemessen und zum Vergleich auf SCE umgerechnet", f"potentials measured against {tx(rn['en'])} and converted to SCE for comparison") if rn \
        else s.L("Bezugselektrode nicht angegeben: Potentialfenster nicht gewertet, nur Formmerkmale", "reference electrode not given: potential windows not scored, shape features only")
    chk, info = ide.get("checked"), ide.get("check") or {}
    if chk is True:
        state = s.L("und sind am Original geprüft", "and were checked against the printed source")
    elif chk == "accessible":
        state = s.L(f"und wurden am {info.get('date', '')} mit frei zugänglichen Quellen verglichen (Lehrbücher nicht eingesehen; Protokoll in docs/SOURCE\\_CHECKS.md)",
                    f"and were compared with accessible sources on {info.get('date', '')} (printed textbooks not reached; log in docs/SOURCE\\_CHECKS.md)")
    else:
        state = s.L("und sind noch nicht am Original geprüft", "and have not yet been checked against the printed source")
    s.m.append(s.L(f"Einordnung des Metalls: jedes Merkmal ($E_{{corr}}$, Passivität, $i_{{pass}}$, $E_b$, Transienten, $i_{{corr}}$) wird mit den Fenstern "
                   f"einer Signaturtabelle ({len(cands)} Klassen) verglichen ({tx(el.get('de', ''))}; {scale}); ein Merkmal im Fenster zählt 1, am Rand (±0{{,}}1\\,V bzw. Faktor 3) ½, "
                   f"sonst 0, der Anteil ist der Wert der Übereinstimmung. Die Liste ist eine Verträglichkeitsaussage, keine Bestimmung; die Fenster stammen aus den "
                   f"genannten Quellen{s.c(sorted({k for c in cands[:3] for k in c.get('src', [])}))} {state}.",
                   f"Classification of the metal: each feature ($E_{{corr}}$, passivity, $i_{{pass}}$, $E_b$, transients, $i_{{corr}}$) is compared with the windows "
                   f"of a signature table ({len(cands)} classes) ({tx(el.get('en', ''))}; {scale}); a feature inside its window counts 1, at the edge (±0.1\\,V or a factor of 3) ½, "
                   f"otherwise 0, and the fraction is the consistency score. The list is a consistency statement, not an identification; the windows come from the "
                   f"sources named{s.c(sorted({k for c in cands[:3] for k in c.get('src', [])}))} {state}."))
    top = cands[0]
    vs = s.val("identScore", s.L("Übereinstimmung", "Consistency"), top["score"] * 100, 0, "%")
    name = top["de"] if s.de else top["en"]
    tail = ""
    if ide.get("note") == "ambiguous" and len(cands) > 1:
        tail = s.L(f"; {cands[1]['de']} liegt gleichauf ({num(cands[1]['score'] * 100, 0, s.lang)}\\,\\%)",
                   f"; {cands[1]['en']} is level with it ({num(cands[1]['score'] * 100, 0, s.lang)}\\,\\%)")
    s.r.append(s.L(f"Am besten verträglich mit \\emph{{{tex_escape(name)}}}: {vs} ({top['n_ok']} von {top['n']} Merkmalen im Fenster){tail}.",
                   f"Most consistent with \\emph{{{tex_escape(name)}}}: {vs} ({top['n_ok']} of {top['n']} features inside their window){tail}."))
    feats = [f for f in (ide.get("features") or PZ.FEATURES) if f in PZ.FEATURES_ALL]
    extra = [f for f in feats if f not in PZ.FEATURES]
    if extra:
        s.m.append(s.L("Zusätzlich gewertet: " + ", ".join({"hysteresis": "das Vorzeichen der Hysterese im Rücklauf (positiv erwartet bei Klassen mit Lochfrassfenster, negativ bei Klassen ohne Durchbruch; Lesart nach ASTM G61)",
                                                              "pren": "die PREN aus der eingegebenen Zusammensetzung (16-N-Form) gegen den Bereich, der aus den Analysengrenzen der Sorten nach EN 10088-1 folgt (am Rand ±3)",
                                                              "tafel": "die Tafel-Steigungen gegen die Bereiche aus der Literatur, nur bei Klassen mit solchen Bereichen ($\\beta_a$ nur bei aktiv korrodierenden Metallen; am Rand Faktor 1,5, weil die Steigung vom Auswertebereich abhängt)", "width": "die Breite $E_b - E_{corr}$ gegen den Bereich, der aus den Fenstern von $E_{corr}$ und $E_b$ folgt (nur ohne bekannte Bezugselektrode, weil sie dann nicht von der Skala abhängt)"}[f] for f in extra) + ".",
                       "Also scored: " + ", ".join({"hysteresis": "the sign of the hysteresis on the reverse scan (positive expected for classes with a pitting window, negative for classes without breakdown; ASTM G61 reading)",
                                                    "pren": "the PREN from the typed composition (16 N form) against the range that follows from the composition limits of the grades in EN 10088-1 (edge ±3)",
                                                    "tafel": "the Tafel slopes against the ranges from the literature, only for classes that have such ranges ($\\beta_a$ only for actively corroding metals; edge factor 1.5, because the slope depends on the fit window)", "width": "the width $E_b - E_{corr}$ against the range that follows from the $E_{corr}$ and $E_b$ windows (only without a known reference electrode, since it does not depend on the scale)"}[f] for f in extra) + "."))
    own = [c for c in cands if c.get("user")]
    if own:
        s.m.append(s.L("Eigene Klassen (nicht aus der Literaturtabelle, Fenster und Quelle vom Benutzer): ",
                       "Own classes (not from the literature table; windows and source given by the user): ")
                   + "; ".join(f"{tex_escape(c['de'] if s.de else c['en'])} ({tex_escape(c.get('source') or '')})" for c in own) + ".")
    wset = {k: x for k, x in (ide.get("weights") or {}).items() if x != 1}
    if wset:
        s.m.append(s.L("Gewichte der Merkmale (Standard 1): ", "Feature weights (default 1): ") + ", ".join(f"{k} {num(x, 2, s.lang)}" for k, x in wset.items())
                   + s.L("; der Wert ist der gewichtete Anteil.", "; the score is the weighted fraction."))
    sym = {"ok": "+", "weak": "(+)", "no": "–", "na": "·"}
    lab = {"Ecorr": "E_corr", "passive": s.L("passiv", "passive"), "ipass": "i_pass", "Eb": "E_b", "transients": s.L("Trans.", "trans."),
           "icorr": "i_corr", "hysteresis": s.L("Hyst.", "hyst."), "pren": "PREN", "tafel": "Tafel", "width": s.L("Breite", "width")}
    head = [s.L("Klasse", "Class"), s.L("Wert", "Score")] + [lab[f] for f in feats] + ["CR [mm/a]"]
    rows = []
    for c in cands[:6]:
        v = c["verdicts"]
        rows.append([tex_escape(c["de"] if s.de else c["en"]) + ("*" if c.get("user") else ""), num(c["score"] * 100, 0, s.lang)] + [sym[v[k]] for k in feats]
                    + [num(c["rate"]["mm_a"], 3, s.lang) if c.get("rate") else "–"])
    s.table("ident", head, rows, "lr" + "c" * len(feats) + "r",
            tx(s.L("Verträglichkeit der Messung mit den Signaturen der Metallklassen (+ im Fenster, (+) am Rand, – ausserhalb, · nicht gewertet); Wert in Prozent; CR: Abtragsrate, falls es dieses Metall wäre.",
                   "Consistency of the measurement with the signatures of the metal classes (+ inside the window, (+) at the edge, – outside, · not scored); score in percent; CR: corrosion rate if it were this metal."))
            + (tx(s.L(" *: eigene Klasse.", " *: own class.")) if any(c.get("user") for c in cands[:6]) else ""),
            cites=sorted({k for c in cands[:3] for k in c.get("src", [])}), small=True)
    feat = "{opt:merkmal}" if ide.get("scale_known") else s.L("i_corr und i_pass", "i_corr and i_pass")
    s.fig(_draw(CH.fig_signatures, res, s.lang), "signatur",
          tx(s.L("Signaturfenster der Metallklassen für ", "Signature windows of the metal classes for ")) + feat
          + tx(s.L(", eingefärbt nach dem Urteil", ", coloured by the verdict")) + "{parts}.",
          cites=["astmg82"], width="0.7", **FP.signatures(res, s.lang, s.pid))


def w_korrosion(s: Sec, res: dict, req: dict):
    fc = ""
    if req.get("item"):
        fc = _file_cite(s, s.ctx.get(req["item"]))
    if res.get("ocp"):
        _ocp_text(s, res["ocp"], req)
    s.fig(_draw(CH.fig_tafel, res, s.lang), "tafel", tx(s.L("Polarisationskurve", "Polarisation curve")) + "{parts}." + fc,
          cites=["stern1957"], width="0.65", **FP.tafel(res, s.lang, s.pid))
    _pol_data(s, "kurve", res.get("curve"), req.get("ref"),
              s.L("Polarisationskurve: Hinlauf ohne ausgeschlossene Punkte, Stromdichte auf die Fläche bezogen.",
                  "Polarisation curve: forward scan without excluded points, current density per area.") + s.L(*_THIN))
    ve = s.val("Ecorr", "E_corr", res["Ecorr"], 3, "V")
    vi = s.val("icorr", "i_corr", res["icorr"], 3, "µA/cm²")
    va = s.val("ba", "β_a", res["ba"], 0, "mV/dec")
    vc = s.val("bc", "β_c", res["bc"], 0, "mV/dec")
    s.m.append(s.L(f"Tafel-Auswertung{s.c(['stern1957', 'bard'])}: je Ast eine Gerade E über lg|i| im Bereich η = "
                   f"{num(1e3 * float(req.get('eta_min') or 0.05), 0, s.lang)} bis {num(1e3 * float(req.get('eta_max') or 0.15), 0, s.lang)}\\,mV; "
                   "der Schnittpunkt ergibt $E_{corr}$ und $i_{corr}$.",
                   f"Tafel evaluation{s.c(['stern1957', 'bard'])}: one line E versus lg|i| per branch in the range η = "
                   f"{num(1e3 * float(req.get('eta_min') or 0.05), 0, s.lang)} to {num(1e3 * float(req.get('eta_max') or 0.15), 0, s.lang)}\\,mV; "
                   "their intersection gives $E_{corr}$ and $i_{corr}$.").replace("η", "$\\eta$"))
    s.r.append(s.L(f"$E_{{corr}}$ = {ve}, $i_{{corr}}$ = {vi}, $\\beta_a$ = {va}, $\\beta_c$ = {vc}.",
                   f"$E_{{corr}}$ = {ve}, $i_{{corr}}$ = {vi}, $\\beta_a$ = {va}, $\\beta_c$ = {vc}."))
    if res.get("Rp"):
        vr = s.val("Rp", "R_p", res["Rp"], 1, "Ω·cm²")
        s.m.append(s.L(f"Polarisationswiderstand aus der Steigung in ±10\\,mV um $E_{{corr}}$ (ASTM G59{s.c('astmg59')}), Stern-Geary-Konstante "
                       "$B = \\beta_a\\beta_c/(2{,}303(\\beta_a + \\beta_c))$.",
                       f"Polarisation resistance from the slope within ±10\\,mV of $E_{{corr}}$ (ASTM G59{s.c('astmg59')}), Stern-Geary constant "
                       "$B = \\beta_a\\beta_c/(2.303(\\beta_a + \\beta_c))$.").replace("±", "$\\pm$"))
        s.r.append(s.L(f"$R_p$ = {vr}.", f"$R_p$ = {vr}."))
    if res.get("bv") and not res["bv"].get("error"):
        bv = res["bv"]
        s.m.append(s.L("Zusätzlich wurde die Butler-Volmer-Gleichung um $E_{corr}$ angepasst (Levenberg-Marquardt).",
                       "In addition, the Butler-Volmer equation was fitted around $E_{corr}$ (Levenberg-Marquardt)."))
        s.r.append(s.L(f"Butler-Volmer: $i_{{corr}}$ = {num(bv['icorr'], 3, s.lang)}\\,$\\mu$A/cm$^2$, $\\beta_a$ = {num(bv['ba'], 0, s.lang)}, $\\beta_c$ = {num(bv['bc'], 0, s.lang)}\\,mV/dec.",
                       f"Butler-Volmer: $i_{{corr}}$ = {num(bv['icorr'], 3, s.lang)}\\,$\\mu$A/cm$^2$, $\\beta_a$ = {num(bv['ba'], 0, s.lang)}, $\\beta_c$ = {num(bv['bc'], 0, s.lang)}\\,mV/dec."))
    if res.get("rate"):
        vcr = s.val("CR", s.L("Abtragsrate", "Corrosion rate"), res["rate"]["mm_a"], 4, "mm/a")
        s.m.append(s.L(f"Abtragsrate nach ASTM G102{s.c('astmg102')}: $CR = K_1\\,i_{{corr}}\\,EW/\\rho$ mit EW = {num(res['EW'], 2, s.lang)} und "
                       f"ρ = {num(res['rho'], 3, s.lang)}\\,g/cm$^3$.",
                       f"Corrosion rate after ASTM G102{s.c('astmg102')}: $CR = K_1\\,i_{{corr}}\\,EW/\\rho$ with EW = {num(res['EW'], 2, s.lang)} and "
                       f"ρ = {num(res['rho'], 3, s.lang)}\\,g/cm$^3$.").replace("ρ", "$\\rho$"))
        s.r.append(s.L(f"Abtragsrate {vcr}.", f"Corrosion rate {vcr}."))
    if res.get("passive") or res.get("breakdown") or res.get("flags") or res.get("ident"):
        _pdp_text(s, res, req)
    if res.get("cyclic") or res.get("pren") or res.get("cpt"):
        _pitting_text(s, res, req)
    if res.get("galvanic"):
        _galvanic_text(s, res, req)
    if res.get("pourbaix"):
        _pourbaix_text(s, res, req)
    if res.get("refcurve"):
        _refcurve_text(s, res, req)
    if res.get("overlay"):
        _overlay_text(s, res, req)
    if res.get("coupon"):
        _coupon_text(s, res)
    if res.get("cp"):
        _cp_text(s, res)
    if res.get("ident"):
        _ident_text(s, res, req)


def _coupon_text(s: Sec, res: dict):
    """Massenverlust gewogener Coupons nach ASTM G1 (EC-6)."""
    m = res["coupon"]
    n = m["n"]
    dens = ""
    if m.get("rho"):
        dens = s.L(f" und der Dichte {num(m['rho'], 3, s.lang)}\\,g/cm$^3$", f" and the density {num(m['rho'], 3, s.lang)}\\,g/cm$^3$")
    s.m.append(s.L(f"Massenverlust von {n} Coupon{'s' if n > 1 else ''} nach ASTM G1{s.c('astmg1')} (Abschnitt 8.1): $CR = K\\,W/(A\\,T\\,\\rho)$ mit $W$ in g, "
                   f"$A$ = {num(m['A'], 2, s.lang)}\\,cm$^2$, $T$ = {num(m['t_h'], 1, s.lang)}\\,h{dens}; $K$ = 8{{,}}76$\\cdot 10^4$ für mm/a, "
                   "2{,}40$\\cdot 10^5$ für g/(m$^2$\\,d). Der Massenverlust gilt nach dem Reinigen; ob die Reinigung das Grundmetall angreift, "
                   "zeigt erst die Reinigungskurve (G1, Abschnitt 7.1.2).",
                   f"Mass loss of {n} coupon{'s' if n > 1 else ''} after ASTM G1{s.c('astmg1')} (section 8.1): $CR = K\\,W/(A\\,T\\,\\rho)$ with $W$ in g, "
                   f"$A$ = {num(m['A'], 2, s.lang)}\\,cm$^2$, $T$ = {num(m['t_h'], 1, s.lang)}\\,h{dens}; $K$ = 8.76$\\cdot 10^4$ for mm/a, "
                   "2.40$\\cdot 10^5$ for g/(m$^2$\\,d). The mass loss is taken after cleaning; whether cleaning attacks the base metal only the "
                   "cleaning curve shows (G1, section 7.1.2)."))
    cc = m.get("clean")
    if cc:
        vb = s.val("mlWB", s.L("Massenverlust bei Punkt B", "Mass loss at point B"), cc["W_B"], 2, "mg")
        use = s.L(" Dieser Wert ist der Massenverlust des Coupons.", " This value is the mass loss of the coupon.") if cc.get("used") else ""
        s.m.append(s.L(f"Reinigungskurve nach ASTM G1{s.c('astmg1')} (Abschnitt 7.1.2) aus {cc['n']} Schritten: zwei Geraden nach kleinsten "
                       "Quadraten, AB (Abtrag der Korrosionsprodukte) und BC (Angriff auf das Grundmetall), mit der Trennstelle, die die "
                       "Summe der Fehlerquadrate am kleinsten macht; der Massenverlust durch Korrosion liegt bei ihrem Schnittpunkt B.",
                       f"Cleaning curve after ASTM G1{s.c('astmg1')} (section 7.1.2) from {cc['n']} steps: two least-squares lines, AB "
                       "(removal of corrosion products) and BC (attack on the base metal), split where the sum of squared residuals is "
                       "smallest; the mass loss due to corrosion lies at their intersection B."))
        s.r.append(s.L(f"Punkt B nach {num(cc['n_B'], 2, s.lang)} Reinigungen: $W_B$ = {vb}.{use}",
                       f"Point B after {num(cc['n_B'], 2, s.lang)} cleanings: $W_B$ = {vb}.{use}"))
    vf = s.val("mlFlux", s.L("Massenverlustrate", "Mass loss rate"), m["flux"], 3, "g/(m²·d)")
    parts = [s.L(f"Massenverlustrate {vf}", f"mass loss rate {vf}")]
    if m.get("mm_a") is not None:
        vc = s.val("mlCR", s.L("Abtragsrate aus dem Massenverlust", "Corrosion rate from the mass loss"), m["mm_a"], 4, "mm/a")
        parts.insert(0, s.L(f"Abtragsrate {vc}", f"corrosion rate {vc}") + (s.L(" (Mittel)", " (mean)") if n > 1 else ""))
        if m.get("rsd") is not None:
            vs = s.val("mlRsd", s.L("Relative Standardabweichung", "Relative standard deviation"), m["rsd"] * 100, 1, "%")
            parts.append(s.L(f"Streuung zwischen den Coupons {vs}", f"scatter between the coupons {vs}"))
    head = s.L("Aus dem Massenverlust: ", "From the mass loss: ")
    s.r.append(head + "; ".join(parts) + ".")
    if m.get("ratio") is not None:
        vr = s.val("mlRatio", s.L("Verhältnis elektrochemisch / gravimetrisch", "Ratio electrochemical / gravimetric"), m["ratio"], 2, "")
        s.r.append(s.L(f"Die Rate aus $i_{{corr}}$ ist das {vr}-fache der gravimetrischen. Die Polarisationskurve misst einen Augenblick, die Coupons "
                       "mitteln über die ganze Auslagerung; eine Abweichung um den Faktor 2 bis 3 ist ohne weiteren Befund nicht ungewöhnlich.",
                       f"The rate from $i_{{corr}}$ is {vr} times the gravimetric one. The polarisation curve measures one moment, the coupons average over "
                       "the whole exposure; a difference by a factor of 2 to 3 is not unusual without further findings."))


CP_CLIMATE = {"tropical": ("tropisch", "tropical"), "subtropical": ("subtropisch", "subtropical"), "temperate": ("gemässigt", "temperate"),
              "arctic": ("arktisch", "arctic")}
CP_ANODE = {"al_sw": ("Al-Legierung in Meerwasser", "Al alloy in seawater"), "al_sed": ("Al-Legierung im Sediment", "Al alloy in sediment"),
            "zn_sw": ("Zink in Meerwasser", "zinc in seawater"), "zn_sed": ("Zink im Sediment", "zinc in sediment")}


def _cp_text(s: Sec, res: dict):
    """Schutzstrombedarf und Netto-Anodenmasse nach DNV-RP-B401 (EC-6)."""
    d = res["cp"]
    depth = {"0-30": "0–30\\,m", "30-100": "30–100\\,m", "100-300": "100–300\\,m", ">300": s.L("über 300\\,m", "over 300\\,m")}[d["depth"]]
    coat = (s.L(f"Beschichtungskategorie {d['coating']}", f"coating category {d['coating']}") if d.get("coating")
            else s.L("blanker Stahl", "bare steel"))
    s.m.append(s.L(f"Kathodischer Schutz mit galvanischen Anoden nach DNV-RP-B401 (2010){s.c('dnvrpb401')}: Schutzstrom $I_c = A_c\\,i_c\\,f_c$ mit der "
                   f"Schutzstromdichte für {CP_CLIMATE[d['climate']][0]}es Klima und {depth} Wassertiefe (Tabellen 10-1 und 10-2), {coat}, "
                   f"{tex_escape(CP_ANODE[d['anode']][0])}; Netto-Anodenmasse $M_a = I_{{cm}}\\,t_f\\cdot 8760/(u\\,\\varepsilon)$. Eine Auslegung "
                   "auf dem Papier: Anodenzahl, Widerstand und Endstrom der Anoden prüft sie nicht.",
                   f"Cathodic protection with galvanic anodes after DNV-RP-B401 (2010){s.c('dnvrpb401')}: current demand $I_c = A_c\\,i_c\\,f_c$ with the "
                   f"design current density for a {CP_CLIMATE[d['climate']][1]} climate and {depth} water depth (tables 10-1 and 10-2), {coat}, "
                   f"{tex_escape(CP_ANODE[d['anode']][1])}; net anode mass $M_a = I_{{cm}}\\,t_f\\cdot 8760/(u\\,\\varepsilon)$. A design on paper: "
                   "it does not check the number of anodes, their resistance or their final current output."))
    vi = s.val("cpIcm", s.L("Schutzstrom Mittel", "Current demand, mean"), d["I_cm"], 2, "A")
    vf = s.val("cpIcf", s.L("Schutzstrom Ende", "Current demand, final"), d["I_cf"], 2, "A")
    vm = s.val("cpM", s.L("Netto-Anodenmasse", "Net anode mass"), d["M_a"], 0, "kg")
    s.r.append(s.L(f"Für {num(d['A'], 1, s.lang)}\\,m$^2$ über {num(d['t_f'], 0, s.lang)} Jahre: mittlerer Schutzstrom {vi}, am Ende {vf}; "
                   f"Netto-Anodenmasse {vm}.",
                   f"For {num(d['A'], 1, s.lang)}\\,m$^2$ over {num(d['t_f'], 0, s.lang)} years: mean current demand {vi}, final {vf}; "
                   f"net anode mass {vm}."))


def _refcurve_text(s: Sec, res: dict, req: dict):
    """Vergleich mit einer gespeicherten Referenzkurve (EC-13)."""
    rc = res["refcurve"]
    d = rc["compare"]
    fc = _file_cite(s, s.ctx.get(req["refcurve_item"])) if req.get("refcurve_item") else ""
    nm = tex_escape(rc.get("name") or s.L("Referenz", "reference"))
    s.m.append(s.L(f"Referenzkurve {nm}{fc}: gleich ausgewertet wie die Probe (Hinlauf, Tafel-Fenster, Durchbruchkriterium); verglichen werden "
                   "$\\Delta E_{corr}$, $\\Delta\\lg i_{corr}$ und $\\Delta E_b$ (Probe minus Referenz). Als ähnlich gilt die Probe bei "
                   "$|\\Delta E_{corr}| \\le 0{,}05$\\,V, $|\\Delta\\lg i_{corr}| \\le 0{,}5$ und $|\\Delta E_b| \\le 0{,}1$\\,V.",
                   f"Reference curve {nm}{fc}: evaluated like the sample (forward branch, Tafel windows, breakdown criterion); compared are "
                   "$\\Delta E_{corr}$, $\\Delta\\lg i_{corr}$ and $\\Delta E_b$ (sample minus reference). The sample counts as similar at "
                   "$|\\Delta E_{corr}| \\le 0.05$\\,V, $|\\Delta\\lg i_{corr}| \\le 0.5$ and $|\\Delta E_b| \\le 0.1$\\,V."))
    parts = []
    if "dEcorr" in d:
        parts.append("$\\Delta E_{corr}$ = " + s.val("refDEcorr", s.L("Abstand E_corr zur Referenz", "E_corr distance to the reference"), d["dEcorr"] * 1000, 0, "mV"))
    if "dlg_icorr" in d:
        parts.append("$\\Delta\\lg i_{corr}$ = " + s.val("refDlgI", s.L("Abstand lg i_corr zur Referenz", "lg i_corr distance to the reference"), d["dlg_icorr"], 2, ""))
    if "dEb" in d:
        parts.append("$\\Delta E_b$ = " + s.val("refDEb", s.L("Abstand E_b zur Referenz", "E_b distance to the reference"), d["dEb"] * 1000, 0, "mV"))
    if d.get("Eb_only_one"):
        parts.append(s.L("nur eine der beiden Kurven bricht durch", "only one of the two curves breaks down"))
    verdict = s.L("ähnlich", "similar") if d["similar"] else s.L("verschieden", "different")
    s.r.append(s.L(f"Gegen die Referenz {nm}: ", f"Against the reference {nm}: ") + ", ".join(parts) + f"; {verdict}.")
    rn = str(rc.get("name") or s.L("Referenz", "reference"))
    _pol_data(s, "referenzkurve", rc.get("curve"), req.get("ref"),
              s.L(f"Referenzkurve {rn}, gleich ausgewertet wie die Probe.", f"Reference curve {rn}, evaluated like the sample.") + s.L(*_THIN))


def _overlay_text(s: Sec, res: dict, req: dict):
    """Mehrere Proben in einem Bild (EC-5): Kennwerte je Kurve, Mittelwert und Streuung."""
    ov = res["overlay"]
    st, sam = ov["stats"], ov["samples"]
    n = st["n"]
    files = ", ".join(dict.fromkeys(_file_cite(s, s.ctx.get(x["item"])).lstrip("~") for x in sam[1:] if x.get("item") and s.ctx.get(x["item"])))
    s.m.append(s.L(f"Vergleich mehrerer Kurven: {n} Kurven, jede wie die Probe ausgewertet (Hinlauf, gleiche Tafel-Fenster und gleiches "
                   f"Durchbruchkriterium), jede mit ihrer eigenen Fläche{files and ' (' + files + ')'}. Über alle Kurven Mittelwert und "
                   "Standardabweichung $s$ (Nenner $n - 1$) von $E_{corr}$ und $\\lg i_{corr}$; zurückgerechnet ergibt $\\lg i_{corr}$ das geometrische "
                   "Mittel $10^{\\overline{\\lg i_{corr}}}$ und den Streufaktor $10^{s}$. $E_b$ wird nur über die Kurven gemittelt, die durchbrechen. "
                   f"Darstellung von Wiederholungen als Mittelwert mit Streuung wie bei der Referenzkurve nach ASTM G5{s.c('astmg5')}.",
                   f"Comparison of several curves: {n} curves, each evaluated like the sample (forward branch, the same Tafel windows and the same "
                   f"breakdown criterion), each with its own area{files and ' (' + files + ')'}. Over all curves the mean and standard deviation $s$ "
                   "(denominator $n - 1$) of $E_{corr}$ and $\\lg i_{corr}$; converted back, $\\lg i_{corr}$ gives the geometric mean "
                   "$10^{\\overline{\\lg i_{corr}}}$ and the scatter factor $10^{s}$. $E_b$ is averaged only over the curves that break down. "
                   f"Repeats are reported as a mean with its scatter as for the reference curve of ASTM G5{s.c('astmg5')}."))
    # plain text: Sec.table escapes the header (tx), as in the identification table
    head = [s.L("Kurve", "Curve"), "A [cm²]", "E_corr [V]", "i_corr [µA/cm²]", "β_a [mV/dec]", "β_c [mV/dec]", "E_b [V]"]
    rows = [[tex_escape(x.get("label") or x.get("name") or str(k + 1)) + (s.L(" (Probe)", " (sample)") if x.get("own") else ""),
             num(x["area"], 3, s.lang), num(x["Ecorr"], 3, s.lang), num(x["icorr"], 3, s.lang),
             num(x["ba"], 0, s.lang) if x.get("ba") is not None else "–", num(x["bc"], 0, s.lang) if x.get("bc") is not None else "–",
             num(x["Eb"], 3, s.lang) if x.get("Eb") is not None else "–"] for k, x in enumerate(sam)]
    s.table("vergleich", head, rows, "lrrrrrr", s.L("Kennwerte der verglichenen Kurven, gleich ausgewertet.", "Key values of the compared curves, evaluated alike."))
    vn = s.val("ovN", s.L("Zahl der Kurven", "Number of curves"), n, 0, "")
    e, lg, eb = st["Ecorr"], st["lg_icorr"], st["Eb"]
    parts = []
    vem = s.val("ovEm", s.L("Mittleres E_corr", "Mean E_corr"), e["mean"], 3, "V")
    if e.get("s") is not None:
        parts.append(f"$E_{{corr}}$ = {vem} $\\pm$ " + s.val("ovEs", s.L("Standardabweichung von E_corr", "Standard deviation of E_corr"), e["s"] * 1000, 0, "mV"))
    vig = s.val("ovIgm", s.L("Geometrisches Mittel von i_corr", "Geometric mean of i_corr"), st["icorr_gm"], 3, "µA/cm²")
    if lg.get("s") is not None:
        s.val("ovLgm", s.L("Mittelwert von lg i_corr", "Mean of lg i_corr"), lg["mean"], 3, "")
        s.val("ovLgs", s.L("Standardabweichung von lg i_corr", "Standard deviation of lg i_corr"), lg["s"], 3, "")
        parts.append(s.L("$i_{corr}$ geometrisch gemittelt ", "$i_{corr}$ geometric mean ") + vig + s.L(", Streufaktor ", ", scatter factor ")
                     + s.val("ovF", s.L("Streufaktor von i_corr", "Scatter factor of i_corr"), st["icorr_factor"], 2, ""))
    if eb.get("s") is not None:
        parts.append(f"$E_b$ = " + s.val("ovEbm", s.L("Mittleres E_b", "Mean E_b"), eb["mean"], 3, "V") + " $\\pm$ "
                     + s.val("ovEbs", s.L("Standardabweichung von E_b", "Standard deviation of E_b"), eb["s"] * 1000, 0, "mV")
                     + s.L(f" ({eb['n']} Kurven mit Durchbruch)", f" ({eb['n']} curves with breakdown)"))
    elif 0 < eb["n"] < n:
        parts.append(s.L(f"nur {eb['n']} von {n} Kurven brechen durch", f"only {eb['n']} of {n} curves break down"))
    s.r.append(s.L(f"Über {vn} Kurven: ", f"Over {vn} curves: ") + "; ".join(parts) + ".")
    s.fig(_draw(CH.fig_overlay, ov, s.lang, ref=req.get("ref")), "vergleich", tx(s.L(f"{n} Polarisationskurven in einem Bild", f"{n} polarisation curves in one figure"))
          + "{parts}.", cites=["astmg5"], width="0.7", **FP.overlay(ov, s.lang, s.pid))
    for k, x in enumerate(sam):
        nm = str(x.get("label") or x.get("name") or k + 1)
        _pol_data(s, f"vergleich-kurve{k + 1}", x.get("curve"), req.get("ref"),
                  s.L(f"Verglichene Kurve {k + 1}: {nm}", f"Compared curve {k + 1}: {nm}")
                  + s.L(" (Probe)", " (sample)") * bool(x.get("own")) + "." + s.L(*_THIN))


def _chem_tex(f: str) -> str:
    """Formel für LaTeX: Fe2O3 → Fe$_{2}$O$_{3}$, Fe^2+ → Fe$^{2+}$."""
    import re
    base, _, ch = f.partition("^")
    out = re.sub(r"(?<=[A-Za-z)])(\d+)", lambda m: "$_{" + m.group(1) + "}$", base)
    return out + ("$^{" + ch + "}$" if ch else "")


PB_REGION = {"immunity": ("Immunität", "immunity"), "corrosion": ("Korrosion", "corrosion"),
             "passivation": ("Passivierung möglich", "passivation possible")}


def _pourbaix_text(s: Sec, res: dict, req: dict):
    """Potential-pH-Diagramm mit dem gemessenen E_corr (EC-7)."""
    pb = res["pourbaix"]
    p = pb["point"]
    a = num(pb["a"], 2, s.lang)
    s.m.append(s.L(f"Potential-pH-Diagramm des Systems {pb['metal']}–Wasser bei 25\\,°C nach Pourbaix{s.c('pourbaix1974')}: je Spezies die freie "
                   f"Bildungsenthalpie (CODATA{s.c('cox1989')}, sonst NBS-Tabellen{s.c('wagman1982')}), je Punkt die Spezies mit der kleinsten "
                   f"freien Enthalpie je Metallatom; gelöste Spezies mit der Aktivität {a}. Das gemessene $E_{{corr}}$ ist mit "
                   f"{num(p['shift'], 3, s.lang)}\\,V auf die SHE-Skala umgerechnet. Das Diagramm sagt, was thermodynamisch stabil ist, nicht wie "
                   "schnell es entsteht und nicht, ob ein Oxid schützt; Komplexe mit Chlorid oder anderen Anionen fehlen.",
                   f"Potential–pH diagram of the system {pb['metal']}–water at 25\\,°C after Pourbaix{s.c('pourbaix1974')}: for each species the Gibbs "
                   f"energy of formation (CODATA{s.c('cox1989')}, otherwise the NBS tables{s.c('wagman1982')}), at each point the species with the "
                   f"lowest Gibbs energy per metal atom; dissolved species at activity {a}. The measured $E_{{corr}}$ is converted to the SHE scale "
                   f"with {num(p['shift'], 3, s.lang)}\\,V. The diagram tells what is thermodynamically stable, not how fast it forms and not whether "
                   "an oxide protects; complexes with chloride or other anions are missing."))
    ve = s.val("EcorrSHE", s.L("E_corr vs. SHE", "E_corr vs SHE"), p["E"], 3, "V")
    vp = num(p["pH"], 1, s.lang)                                       # an input, not a result
    reg = PB_REGION[p["region"]][0 if s.de else 1]
    tail = "" if p["in_water"] else s.L("; der Punkt liegt ausserhalb des Stabilitätsbereichs von Wasser",
                                         "; the point lies outside the stability range of water")
    s.r.append(s.L(f"$E_{{corr}}$ = {ve} vs. SHE bei pH {vp}: Feld {_chem_tex(p['f'])}, {reg}{tail}.",
                   f"$E_{{corr}}$ = {ve} vs SHE at pH {vp}: field {_chem_tex(p['f'])}, {reg}{tail}."))
    s.fig(_draw(CH.fig_pourbaix, pb, s.lang), "pourbaix", tx(s.L(f"Potential-pH-Diagramm {pb['metal']}–Wasser", f"Potential–pH diagram {pb['metal']}–water"))
          + "{parts}.", cites=["pourbaix1974"], width="0.7", **FP.pourbaix(pb, s.lang, s.pid))


def _galvanic_text(s: Sec, res: dict, req: dict):
    """Galvanische Reihe (Paar) und Kopplung zweier gemessener Kurven (EC-5)."""
    g = res["galvanic"]
    gs = g.get("series")
    if gs:
        nm = lambda r: tex_escape(r["de"] if s.de else r["en"])   # noqa: E731
        env = {"harsh": ("rauhe", "harsh"), "normal": ("normale", "normal"), "controlled": ("klimatisierte", "controlled")}[gs["environment"]]
        s.m.append(s.L(f"Galvanische Reihe in strömendem Meerwasser (Spannen in V vs. SCE nach LaQue, ASTM G82{s.c(['calder1995', 'astmg82'])}); "
                       f"Verträglichkeit gegen die Faustregel für {env[0]} Umgebung, {num(gs['limit'], 2, s.lang)}\\,V{s.c('eun2020')}. Die Reihe sagt, welches "
                       "Metall Anode wird, nicht wie schnell es angegriffen wird.",
                       f"Galvanic series in flowing seawater (ranges in V vs SCE after LaQue, ASTM G82{s.c(['calder1995', 'astmg82'])}); compatibility against "
                       f"the rule of thumb for a {env[1]} environment, {num(gs['limit'], 2, s.lang)}\\,V{s.c('eun2020')}. The series tells which metal becomes the "
                       "anode, not how fast it is attacked."))
        vd = s.val("galvDE", s.L("Potentialdifferenz im Paar", "Potential difference of the couple"), gs["dE"], 2, "V")
        verdict = s.L("verträglich" if gs["compatible"] else "nicht verträglich", "compatible" if gs["compatible"] else "not compatible")
        tail = ""
        if gs.get("large_cathode"):
            tail = s.L(f"; die Kathode ist {num(gs['area_ratio'], 1, s.lang)}-mal grösser als die Anode, das verstärkt den Angriff",
                       f"; the cathode is {num(gs['area_ratio'], 1, s.lang)} times larger than the anode, which concentrates the attack")
        s.r.append(s.L(f"Paar {nm(gs['anode'])} (Anode) – {nm(gs['cathode'])} (Kathode): $\\Delta E$ = {vd} (Spannen {num(gs['dE_min'], 2, s.lang)} bis "
                       f"{num(gs['dE_max'], 2, s.lang)}\\,V), {verdict}{tail}.",
                       f"Couple {nm(gs['anode'])} (anode) – {nm(gs['cathode'])} (cathode): $\\Delta E$ = {vd} (ranges {num(gs['dE_min'], 2, s.lang)} to "
                       f"{num(gs['dE_max'], 2, s.lang)}\\,V), {verdict}{tail}."))
        s.fig(_draw(CH.fig_series, gs, s.lang), "reihe", tx(s.L("Galvanische Reihe in Meerwasser", "Galvanic series in seawater")) + "{parts}.",
              cites=["calder1995", "astmg82"], width="0.7", **FP.series(gs, s.lang, s.pid))
    ev = g.get("evans")
    if ev:
        fc = _file_cite(s, s.ctx.get(req["couple_item"])) if req.get("couple_item") else ""
        s.m.append(s.L(f"Kopplung mit einer zweiten gemessenen Kurve nach der Mischpotentialtheorie{s.c('wagner1938')}: beide Stromdichten mit dem Vorzeichen "
                       "von $E - E_{corr}$ (anodisch positiv), mit der eigenen Fläche multipliziert und auf einem gemeinsamen Potentialgitter addiert; das "
                       "Kopplungspotential $E_c$ ist die Nullstelle der Summe, der galvanische Strom $I_g$ der anodische Strom dort.",
                       f"Coupling with a second measured curve by mixed-potential theory{s.c('wagner1938')}: both current densities with the sign of "
                       "$E - E_{corr}$ (anodic positive), multiplied by their own area and summed on a common potential grid; the couple potential $E_c$ is "
                       "the zero of the sum, the galvanic current $I_g$ the anodic current there."))
        ve = s.val("Ecouple", s.L("Kopplungspotential", "Couple potential"), ev["E_couple"], 3, "V")
        vi = s.val("Igalv", s.L("Galvanischer Strom", "Galvanic current"), ev["I_galv"], 3, "µA")
        vj = s.val("jGalvAnode", s.L("Stromdichte an der Anode", "Current density on the anode"), ev["j_anode"], 3, "µA/cm²")
        an = s.L("die Probe", "the sample") if ev["anode"] == 1 else tex_escape(ev.get("name") or s.L("der Partner", "the partner"))
        s.r.append(s.L(f"Gekoppelt: $E_c$ = {ve}, $I_g$ = {vi}; Anode ist {an} mit {vj}.",
                       f"Coupled: $E_c$ = {ve}, $I_g$ = {vi}; the anode is {an} at {vj}."))
        s.fig(_draw(CH.fig_couple, ev, s.lang, ref=req.get("ref")), "kopplung", tx(s.L("Evans-Diagramm der beiden Elektroden", "Evans diagram of the two electrodes")) + "{parts}." + fc,
              cites=["wagner1938"], width="0.6", **FP.couple(ev, s.lang, s.pid))
        for k, (cur, nm) in enumerate(((ev["self"], s.L("Probe", "sample")), (ev["partner"], ev.get("name") or s.L("Partner", "partner")))):
            _curve_data(s, f"kopplung-elektrode{k + 1}", ["E_V", "I_uA", "abs_I_uA"], cur.get("E"), cur.get("I"),
                        s.L(f"Gekoppelte Elektrode {k + 1} ({nm}): Strom I = A·j über dem Potential.",
                            f"Coupled electrode {k + 1} ({nm}): current I = A·j over the potential."),
                        {"E_V": tx(CH._e_axis(req.get("ref"), s.lang)), "I_uA": _I_LAB, "abs_I_uA": "$|I|$ [$\\mu$A]"},
                        {"x": "abs_I_uA", "y": "E_V"}, absolute=True)


def _pitting_text(s: Sec, res: dict, req: dict):
    """Rücklauf eines zyklischen Scans (ASTM G61), PREN und kritische Lochfrasstemperatur (ASTM G150)."""
    cy = res.get("cyclic")
    if cy:
        s.m.append(s.L(f"Zyklische Polarisation (ASTM G61{s.c('astmg61')}): Tafel-, Passiv- und Durchbruchauswertung nur aus dem Hinlauf bis zum "
                       "Umkehrpotential; der Rücklauf wird bei gleichem Potential in $\\lg|j|$ mit dem Hinlauf verglichen. Positive Hysterese: der "
                       "Rücklaufstrom liegt über dem Hinlaufstrom; das Schutzpotential $E_{prot}$ ist das Potential, an dem der Rücklauf den Hinlauf "
                       "wieder erreicht. Die Schleifenfläche ist das Integral der Differenz über das Potential bis $E_{prot}$.",
                       f"Cyclic polarisation (ASTM G61{s.c('astmg61')}): the Tafel, passive and breakdown evaluation uses only the forward scan up to the "
                       "vertex; the reverse scan is compared with the forward scan at equal potential in $\\lg|j|$. Positive hysteresis: the reverse "
                       "current lies above the forward current; the protection potential $E_{prot}$ is the potential where the reverse scan meets the "
                       "forward scan again. The loop area is the integral of the difference over the potential down to $E_{prot}$."))
        vv = s.val("Evertex", s.L("Umkehrpotential", "Vertex potential"), cy["E_vertex"], 3, "V")
        if cy["hysteresis"] == "positive":
            if cy.get("E_prot") is not None:
                vp = s.val("Eprot", "E_prot", cy["E_prot"], 3, "V")
                if cy.get("repassivates") is None:
                    tail = ""
                elif cy["repassivates"]:
                    tail = s.L("; es liegt über $E_{corr}$, gewachsene Löcher repassivieren am freien Korrosionspotential",
                               "; it lies above $E_{corr}$, so grown pits repassivate at the free corrosion potential")
                else:
                    tail = s.L("; es liegt unter $E_{corr}$, einmal entstandene Löcher wachsen am freien Korrosionspotential weiter",
                               "; it lies below $E_{corr}$, so pits, once formed, keep growing at the free corrosion potential")
                s.r.append(s.L(f"Umkehr bei {vv}, positive Hysterese, $E_{{prot}}$ = {vp}{tail}.",
                               f"Reversal at {vv}, positive hysteresis, $E_{{prot}}$ = {vp}{tail}."))
            else:
                s.r.append(s.L(f"Umkehr bei {vv}, positive Hysterese; der Rücklauf erreicht den Hinlauf im gemessenen Bereich nicht mehr.",
                               f"Reversal at {vv}, positive hysteresis; the reverse scan does not meet the forward scan again within the range measured."))
        else:
            s.r.append(s.L(f"Umkehr bei {vv}, negative Hysterese: die Oberfläche repassiviert sofort, kein Schutzpotential.",
                           f"Reversal at {vv}, negative hysteresis: the surface repassivates at once; no protection potential."))
        if cy.get("area_decV") is not None:
            va = s.val("loopDec", s.L("Schleifenfläche", "Loop area"), cy["area_decV"], 3, "dec·V")
            s.r.append(s.L(f"Schleifenfläche {va}.", f"Loop area {va}."))
    pr = res.get("pren")
    if pr:
        vpr = s.val("PREN", "PREN", pr["PREN"], 1, "")
        ck = {"N16": "norsokm001", "N30": "cramer2005", "W": "iso15156_3"}.get(pr["form"], "norsokm001")
        s.m.append(s.L(f"Wirksumme gegen Lochfrass {tex_escape(pr['de'])} aus der Zusammensetzung in Masse-\\%{s.c(ck)}; sie ordnet Stähle, "
                       "ersetzt aber keine Messung.",
                       f"Pitting resistance equivalent number {tex_escape(pr['en'])} from the composition in mass-\\%{s.c(ck)}; it ranks steels "
                       "but does not replace a measurement."))
        s.r.append(s.L(f"PREN = {vpr}.", f"PREN = {vpr}."))
    cp = res.get("cpt")
    if cp:
        fc = _file_cite(s, s.ctx.get(req["cpt_item"])) if req.get("cpt_item") else ""
        s.fig(_draw(CH.fig_cpt, cp, s.lang), "cpt", tx(s.L("Stromdichte über der Temperatur", "Current density over temperature")) + "{parts}." + fc,
              cites=["astmg150"], width="0.6", **FP.cpt(cp, s.lang, s.pid))
        c = cp.get("curve") or {}
        _curve_data(s, "cpt-kurve", ["T_C", "j_uA_cm2"], c.get("T"), c.get("j"),
                    s.L("Stromdichte über der Temperatur.", "Current density over temperature."),
                    {"T_C": r"$T$ [\textdegree{}C]", "j_uA_cm2": _J_LAB}, {"x": "T_C", "y": "j_uA_cm2"})
        s.m.append(s.L(f"Kritische Lochfrasstemperatur (ASTM G150{s.c('astmg150')}): Temperatur, bei der $|j|$ erstmals "
                       f"{num(cp['level'], 0, s.lang)}\\,µA/cm$^2$ überschreitet und mindestens {num(cp['hold_s'], 0, s.lang)}\\,s darüber bleibt.",
                       f"Critical pitting temperature (ASTM G150{s.c('astmg150')}): temperature at which $|j|$ first exceeds "
                       f"{num(cp['level'], 0, s.lang)}\\,µA/cm$^2$ and stays above it for at least {num(cp['hold_s'], 0, s.lang)}\\,s."))
        if cp.get("result"):
            vc = s.val("CPT", "CPT", cp["result"]["CPT"], 1, "°C")
            s.r.append(s.L(f"CPT = {vc}.", f"CPT = {vc}."))
        elif cp.get("T_range"):
            s.r.append(s.L(f"Kriterium bis {num(cp['T_range'][1], 1, s.lang)}\\,°C nicht erreicht.",
                           f"Criterion not met up to {num(cp['T_range'][1], 1, s.lang)}\\,°C."))


def w_kriechen(s: Sec, res: dict, req: dict):
    lmp = res.get("lmp")
    if lmp:
        pr0, p0 = res.get("predict") or {}, req.get("predict") or {}
        marker = {**pr0, "s": float(p0["s"]), "T": float(p0["T"])} if pr0.get("t_h") and p0.get("s") not in (None, "") else None
        spec = FP.lmp(lmp, marker, s.lang, s.pid)
        s.fig(_draw(CH.fig_lmp, lmp, s.lang, predict=marker), "lmp",
              tx(s.L("Larson-Miller-Auftragung", "Larson-Miller plot")) + "{parts}" + FP.out_words(spec) + ".",
              cites=["larsonmiller1952"], width="0.6", **spec)
        vc = s.val("C", "C", lmp["C"], 1)
        s.m.append(s.L(f"Larson-Miller-Parameter{s.c('larsonmiller1952')} $P = T\\,(C + \\lg t_r)$ (T in K, $t_r$ in h), "
                       + ("C angepasst (kleinste Streuung)" if lmp["C_fitted"] else f"C = {num(lmp['C'], 0, s.lang)}")
                       + f"; lg σ als Polynom {lmp['deg']}. Grades in P.",
                       f"Larson-Miller parameter{s.c('larsonmiller1952')} $P = T\\,(C + \\lg t_r)$ (T in K, $t_r$ in h), "
                       + ("C fitted (least scatter)" if lmp["C_fitted"] else f"C = {num(lmp['C'], 0, s.lang)}")
                       + f"; lg σ as a polynomial of degree {lmp['deg']} in P.").replace("σ", "$\\sigma$"))
        s.r.append(s.L(f"Larson-Miller: C = {vc}, $R^2$ = {num(lmp['r2'], 3, s.lang)}.", f"Larson-Miller: C = {vc}, $R^2$ = {num(lmp['r2'], 3, s.lang)}."))
        pr = res.get("predict")
        if pr and pr.get("t_h"):
            vt = s.val("tr", s.L("Bruchzeit", "Rupture time"), pr["t_h"], 0, "h")
            p = req.get("predict") or {}
            s.r.append(s.L(f"Für σ = {num(float(p['s']), 0, s.lang)}\\,MPa bei {num(float(p['T']), 0, s.lang)}\\,\\textdegree{{}}C ergibt die Kurve {vt}.",
                           f"For σ = {num(float(p['s']), 0, s.lang)}\\,MPa at {num(float(p['T']), 0, s.lang)}\\,\\textdegree{{}}C the curve gives {vt}.").replace("σ", "$\\sigma$"))
        elif pr:
            s.r.append(tx(pr.get("note") or ""))
    nt = res.get("norton")
    if nt:
        spec = FP.norton(nt, s.lang, s.pid)
        s.fig(_draw(CH.fig_norton, nt, s.lang), "norton",
              tx(s.L("Kriechraten", "Creep rates")) + _only(tx(s.L(" nach Norton", " after Norton")), "gerade") + FP.out_words(spec) + ".",
              cites=["norton1929"], width="0.6", **spec)
        vn = s.val("n", s.L("Spannungsexponent", "Stress exponent"), nt["n"], 2)
        vq = s.val("Q", s.L("Aktivierungsenergie", "Activation energy"), nt.get("Q_kJ"), 0, "kJ/mol")
        s.m.append(s.L(f"Stationäres Kriechen nach Norton{s.c(['norton1929', 'dowling'])}: $\\dot\\varepsilon = A\\sigma^n\\exp(-Q/(RT))$, "
                       "Ausgleich in lg-Form (multiple Regression).",
                       f"Steady-state creep after Norton{s.c(['norton1929', 'dowling'])}: $\\dot\\varepsilon = A\\sigma^n\\exp(-Q/(RT))$, "
                       "fitted in log form (multiple regression)."))
        s.r.append(s.L(f"Norton: n = {vn}" + (f", Q = {vq}." if vq else "."), f"Norton: n = {vn}" + (f", Q = {vq}." if vq else ".")))


def _amp(v: float, lang: str) -> tuple[str, float]:
    """Strom in der Einheit, in der er zwischen 1 und 1000 liegt: (Einheit, Faktor)."""
    f, u = CH._iscale([v])
    return u, f


def w_elektrochemie(s: Sec, res: dict, req: dict):
    """Elektrochemie (EC-10): je Messart Abbildungen, Methodentext und Werte."""
    fc = _file_cite(s, s.ctx.get(req["item"])) if req.get("item") else ""
    fl = res["file"]
    what = {"cv": ("Zyklovoltammetrie", "Cyclic voltammetry"), "eis": ("Impedanzspektrum", "Impedance spectrum"),
            "zyklen": ("Zyklierdaten", "Cycling data"), "ca": ("Chronoamperometrie", "Chronoamperometry"),
            "polar": ("Polarisationskurve", "Polarisation curve")}[res["mode"]]
    s.m.append(s.L(f"Messdatei {tex_escape(fl['name'])}{fc} ({tex_escape(fl['format'])}, {fl['n']} Zeilen), ausgewertet als {what[0]}.",
                   f"Data file {tex_escape(fl['name'])}{fc} ({tex_escape(fl['format'])}, {fl['n']} rows), evaluated as {what[1].lower()}."))
    {"cv": _ec_cv, "eis": _ec_eis, "zyklen": _ec_zyklen, "ca": _ec_ca, "polar": _ec_polar}[res["mode"]](s, res, req)


def _ec_cv(s: Sec, res: dict, req: dict):
    pk = res["peaks"]
    cyc = f", {s.L('Zyklus', 'cycle')} {res['cycle']}" if res.get("cycle") else ""
    s.fig(_draw(CH.fig_cv, res, s.lang), "cv", tx(s.L("Zyklovoltammogramm", "Cyclic voltammogram")) + cyc + "{parts}.",
          cites=["bard"], width="0.65", **FP.cv(res, s.lang, s.pid))
    s.m.append(s.L(f"Peakströme über einer Geraden durch den Fuss jedes Asts (erste {num(100 * float(req.get('foot') or 0.15), 0, s.lang)}\\,\\%); "
                   f"reversibel heisst $\\Delta E_p \\le 1{{,}}25 \\cdot 2{{,}}218\\,RT/(nF)$ und $0{{,}}8 \\le |i_{{pc}}/i_{{pa}}| \\le 1{{,}}25${s.c('bard')}.",
                   f"Peak currents above a straight line through the foot of each branch (first {num(100 * float(req.get('foot') or 0.15), 0, s.lang)}\\,\\%); "
                   f"reversible means $\\Delta E_p \\le 1.25 \\cdot 2.218\\,RT/(nF)$ and $0.8 \\le |i_{{pc}}/i_{{pa}}| \\le 1.25${s.c('bard')}."))
    parts = []
    for side, key, sym in (("anodic", "Epa", "E_{pa}"), ("cathodic", "Epc", "E_{pc}")):
        p = pk.get(side)
        if p:
            u, f = _amp(p["ip"], s.lang)
            ve = s.val(key, sym.replace("{", "").replace("}", ""), p["E"], 3, "V")
            vi = s.val("ip" + key[-1], "i_p" + key[-1], p["ip"] * f, 2, u)
            parts.append(f"${sym}$ = {ve}, $i_{{p{key[-1]}}}$ = {vi}")
    if not parts:
        s.r.append(s.L("Im gewählten Zyklus wurde kein Peak gefunden.", "No peak was found in the chosen cycle."))
        return
    s.r.append("; ".join(parts) + ".")
    if pk.get("dEp") is not None:
        vd = s.val("dEp", "ΔE_p", pk["dEp"] * 1000, 0, "mV")
        vh = s.val("Ehalf", "E_1/2", pk["E_half"], 3, "V")
        rev = s.L("reversibel", "reversible") if pk.get("reversible") else s.L("nicht reversibel", "not reversible")
        s.r.append(s.L(f"$\\Delta E_p$ = {vd} (reversibel erwartet {num(pk['dEp_rev'] * 1000, 0, s.lang)}\\,mV), $E_{{1/2}}$ = {vh}, "
                       f"$|i_{{pc}}/i_{{pa}}|$ = {num(pk['ratio'], 2, s.lang)}: {rev}.",
                       f"$\\Delta E_p$ = {vd} (reversible expected {num(pk['dEp_rev'] * 1000, 0, s.lang)}\\,mV), $E_{{1/2}}$ = {vh}, "
                       f"$|i_{{pc}}/i_{{pa}}|$ = {num(pk['ratio'], 2, s.lang)}: {rev}."))
    if res.get("v"):
        src = s.L("aus der Datei", "from the file") if res.get("v_file") and req.get("v") in (None, "") else s.L("Eingabe", "input")
        s.r.append(s.L(f"Vorschubgeschwindigkeit {num(res['v'] * 1000, 1, s.lang)}\\,mV/s ({src}).",
                       f"Scan rate {num(res['v'] * 1000, 1, s.lang)}\\,mV/s ({src})."))
    if res.get("D_peak"):
        d = res["D_peak"]
        s.m.append(s.L(f"Diffusionskoeffizient aus dem anodischen Peakstrom nach Randles–Ševčík{s.c('bard')}: "
                       "$D = \\left(\\frac{i_{pa}}{0{,}4463\\,nFAc}\\right)^2 \\frac{RT}{nFv}$.",
                       f"Diffusion coefficient from the anodic peak current after Randles–Ševčík{s.c('bard')}: "
                       "$D = \\left(\\frac{i_{pa}}{0.4463\\,nFAc}\\right)^2 \\frac{RT}{nFv}$."))
        s.r.append(s.L(f"Mit c = {num(d['C'], 4, s.lang)}\\,mol/L, A = {num(res['area'], 4, s.lang)}\\,cm$^2$, n = {num(res['n'], 0, s.lang)}: "
                       f"$D$ = {_sci(d['D'], s.lang)}\\,cm$^2$/s.",
                       f"With c = {num(d['C'], 4, s.lang)}\\,mol/L, A = {num(res['area'], 4, s.lang)}\\,cm$^2$, n = {num(res['n'], 0, s.lang)}: "
                       f"$D$ = {_sci(d['D'], s.lang)}\\,cm$^2$/s."))
    rs = res.get("rs")
    if rs:
        s.fig(_draw(CH.fig_rs, res, s.lang), "rs", tx(s.L("Peakströme über der Wurzel der Vorschubgeschwindigkeit (Randles–Ševčík)",
                                                          "Peak currents against the square root of the scan rate (Randles–Ševčík)")) + "{parts}.",
              cites=["bard"], width="0.6", **FP.rs(res, s.lang, s.pid))
        s.m.append(s.L(f"Aus {rs['n']} Peakströmen bei verschiedenen Vorschubgeschwindigkeiten: Gerade $i_p$ über $\\sqrt v$"
                       + (" durch den Ursprung" if not req.get("rs_intercept") else "") + f", $D = (s/(0{{,}}4463\\,nFAc))^2\\,RT/(nF)${s.c('bard')}.",
                       f"From {rs['n']} peak currents at different scan rates: line $i_p$ against $\\sqrt v$"
                       + (" through the origin" if not req.get("rs_intercept") else "") + f", $D = (s/(0.4463\\,nFAc))^2\\,RT/(nF)${s.c('bard')}."))
        s.r.append(s.L(f"Randles–Ševčík: $D$ = {_sci(rs['D'], s.lang)}\\,cm$^2$/s, $R^2$ = {num(rs['r2'], 4, s.lang)}.",
                       f"Randles–Ševčík: $D$ = {_sci(rs['D'], s.lang)}\\,cm$^2$/s, $R^2$ = {num(rs['r2'], 4, s.lang)}."))


def _ec_eis(s: Sec, res: dict, req: dict):
    cites = ["orazem2008"] + (["hsu2001"] if any(d["kind"] == "Q" for d in res["derived"]) else [])
    circ = tex_escape(res["circuit"])
    s.fig(_draw(CH.fig_nyquist, res, s.lang), "nyquist", tx(s.L("Nyquist-Diagramm mit dem angepassten Ersatzschaltbild ",
                                                                "Nyquist plot with the fitted equivalent circuit ")) + circ + "{parts}.",
          cites=cites, width="0.6", **FP.eis(res, s.lang, s.pid))
    s.fig(_draw(CH.fig_bode, res, s.lang), "bode", tx(s.L("Bode-Diagramm (Betrag und Phase)", "Bode plot (modulus and phase)")) + "{parts}.",
          cites=["orazem2008"], width="0.6", **FP.eis(res, s.lang, s.pid, bode=True))
    s.m.append(s.L(f"Ersatzschaltbild {circ} nach Levenberg–Marquardt angepasst an {res['n_points']} Frequenzen, Residuen relativ zu $|Z|${s.c('orazem2008')}; "
                   "Widerstände und Kapazitäten als Logarithmus, CPE-Exponent $\\alpha$ zwischen 0 und 1.",
                   f"Equivalent circuit {circ} fitted by Levenberg–Marquardt to {res['n_points']} frequencies, residuals relative to $|Z|${s.c('orazem2008')}; "
                   "resistances and capacitances as logarithms, CPE exponent $\\alpha$ between 0 and 1."))
    unit = {"R": "Ω", "C": "F", "Q": "F·s^(α−1)", "W": "Ω·s^(−1/2)", "L": "H"}
    rows = []
    for n in res["names"]:
        kind = "alpha" if n.endswith("_alpha") else n[0]
        se = (res.get("stderr") or {}).get(n)
        rows.append([tx(n), _sci(res["params"][n], s.lang, 3), _sci(se, s.lang, 2) if se is not None else "--",
                     tx("" if kind == "alpha" else unit.get(kind, ""))])
    s.table("param", [s.L("Parameter", "Parameter"), s.L("Wert", "Value"), s.L("Standardfehler", "Standard error"), s.L("Einheit", "Unit")],
            rows, "lrrl", tx(s.L("Angepasste Parameter des Ersatzschaltbilds ", "Fitted parameters of the equivalent circuit ")) + circ + ".",
            cites=["orazem2008"])
    s.r.append(s.L(f"Anpassung: $\\chi^2$ je Freiheitsgrad = {_sci(res['chi2_red'], s.lang)}, grösste relative Abweichung "
                   f"{num(100 * res['rel_res_max'], 1, s.lang)}\\,\\%" + ("" if res["converged"] else ", nicht konvergiert") + ".",
                   f"Fit: $\\chi^2$ per degree of freedom = {_sci(res['chi2_red'], s.lang)}, largest relative deviation "
                   f"{num(100 * res['rel_res_max'], 1, s.lang)}\\,\\%" + ("" if res["converged"] else ", not converged") + "."))
    for d in res["derived"]:
        rn = tex_escape(d["R"])
        if d["kind"] == "Q":
            s.m.append(s.L(f"Kapazität des CPE {tex_escape(d['el'])} parallel zu {rn} nach Hsu und Mansfeld{s.c('hsu2001')}: "
                           "$C = Q^{1/\\alpha} R^{(1-\\alpha)/\\alpha}$.",
                           f"Capacitance of the CPE {tex_escape(d['el'])} in parallel with {rn} after Hsu and Mansfeld{s.c('hsu2001')}: "
                           "$C = Q^{1/\\alpha} R^{(1-\\alpha)/\\alpha}$."))
        s.m.append(s.L(f"Austauschstrom aus {rn} als Durchtrittswiderstand{s.c('bard')}: $i_0 = RT/(nF R_{{ct}})$.",
                       f"Exchange current from {rn} as charge-transfer resistance{s.c('bard')}: $i_0 = RT/(nF R_{{ct}})$."))
        vr = s.val(f"Rct-{d['R']}", f"R_ct ({d['R']})", d["Rct"], 2, "Ω")
        s.r.append(s.L(f"{rn}: $R_{{ct}}$ = {vr}, C = {_sci(d['C'], s.lang)}\\,F ({_sci(d['C_area'] * 1e6, s.lang)}\\,µF/cm$^2$), "
                       f"Scheitelfrequenz {_sci(d['f_peak'], s.lang)}\\,Hz, $i_0$ = {_sci(d['i0'], s.lang)}\\,A, "
                       f"$j_0$ = {_sci(d['j0'], s.lang)}\\,A/cm$^2$.",
                       f"{rn}: $R_{{ct}}$ = {vr}, C = {_sci(d['C'], s.lang)}\\,F ({_sci(d['C_area'] * 1e6, s.lang)}\\,µF/cm$^2$), "
                       f"apex frequency {_sci(d['f_peak'], s.lang)}\\,Hz, $i_0$ = {_sci(d['i0'], s.lang)}\\,A, "
                       f"$j_0$ = {_sci(d['j0'], s.lang)}\\,A/cm$^2$."))


def _ec_zyklen(s: Sec, res: dict, req: dict):
    rows = res["cycles"]
    spec = bool(res.get("mass"))
    key, unit = ("q", "mAh/g") if spec else ("Q", "mAh")
    s.fig(_draw(CH.fig_zyklen, res, s.lang), "zyklen", tx(s.L("Kapazität und Effizienz je Zyklus", "Capacity and efficiency per cycle")) + "{parts}.",
          width="0.65", **FP.zyklen(res, s.lang, s.pid))
    s.m.append(s.L("Kapazität je Halbzyklus als Integral $Q = \\int |I|\\,dt$ (Trapez), Energie $\\int |UI|\\,dt$; Laden und Entladen nach dem Vorzeichen "
                   "des Stroms" + (", Zyklen nach der Zyklusspalte der Datei" if not req.get("own_cycles") else ", ein neuer Zyklus mit jedem Laden nach einem Entladen")
                   + ". Coulomb-Effizienz $CE = Q_{dis}/Q_{ch}$, Energieeffizienz $EE = E_{dis}/E_{ch}$"
                   + (f"; spezifisch auf {num(res['mass'], 2, s.lang)}\\,mg Aktivmasse" if spec else "") + ".",
                   "Capacity of each half-cycle as the integral $Q = \\int |I|\\,dt$ (trapezoid), energy $\\int |UI|\\,dt$; charge and discharge by the sign "
                   "of the current" + (", cycles from the cycle column of the file" if not req.get("own_cycles") else ", a new cycle with every charge after a discharge")
                   + ". Coulombic efficiency $CE = Q_{dis}/Q_{ch}$, energy efficiency $EE = E_{dis}/E_{ch}$"
                   + (f"; specific to {num(res['mass'], 2, s.lang)}\\,mg of active mass" if spec else "") + "."))
    trows = []
    for r in rows[:30]:
        trows.append([str(r["cycle"]), num(r[key + "_ch"], 2, s.lang), num(r[key + "_dis"], 2, s.lang),
                      num(100 * r["CE"], 2, s.lang) if r.get("CE") is not None else "--",
                      num(100 * r["EE"], 2, s.lang) if r.get("EE") is not None else "--"])
    s.table("zyklen", [s.L("Zyklus", "Cycle"), f"{key}_ch [{unit}]", f"{key}_dis [{unit}]", "CE [%]", "EE [%]"], trows, "rrrrr",
            tx(s.L("Kapazität und Effizienz je Zyklus", "Capacity and efficiency per cycle")) + (s.L(" (erste 30)", " (first 30)") if len(rows) > 30 else "") + ".")
    v1 = s.val("Qdis1", s.L("Entladekapazität im ersten Zyklus", "Discharge capacity in the first cycle"), rows[0][key + "_dis"], 2, unit)
    s.r.append(s.L(f"{res['n_cycles']} Zyklen; Entladekapazität im ersten Zyklus {v1}.", f"{res['n_cycles']} cycles; discharge capacity in the first cycle {v1}."))
    fd = res.get("fade")
    if fd:
        vl = s.val("loss", s.L("Kapazitätsverlust je Zyklus", "Capacity loss per cycle"), fd["loss_pct_per_cycle"], 3, "%")
        vr = s.val("ret", s.L("Kapazitätserhalt im letzten Zyklus", "Capacity retention in the last cycle"), 100 * fd["retention_last"], 1, "%")
        s.m.append(s.L(f"Kapazitätsverlust als Gerade durch die Entladekapazitäten; Lebensende bei {num(100 * fd['limit'], 0, s.lang)}\\,\\% "
                       "der ersten Entladekapazität, gemessen oder entlang der Geraden extrapoliert.",
                       f"Capacity loss as a line through the discharge capacities; end of life at {num(100 * fd['limit'], 0, s.lang)}\\,\\% "
                       "of the first discharge capacity, measured or extrapolated along the line."))
        eol = ""
        if fd.get("cycle_at_limit") is not None:
            eol = s.L(f"; {num(100 * fd['limit'], 0, s.lang)}\\,\\% bei Zyklus {num(fd['cycle_at_limit'], 0, s.lang)}"
                      + (" (extrapoliert)" if fd.get("extrapolated") else ""),
                      f"; {num(100 * fd['limit'], 0, s.lang)}\\,\\% at cycle {num(fd['cycle_at_limit'], 0, s.lang)}"
                      + (" (extrapolated)" if fd.get("extrapolated") else ""))
        s.r.append(s.L(f"Verlust {vl} je Zyklus, Erhalt im letzten Zyklus {vr}{eol}.", f"Loss {vl} per cycle, retention in the last cycle {vr}{eol}."))
    dq = res.get("dqdv") or {}
    if dq:
        s.fig(_draw(CH.fig_dqdv, res, s.lang), "dqdv", tx(s.L(f"Inkrementelle Kapazität dQ/dU im Zyklus {res['dq_cycle']}",
                                                              f"Incremental capacity dQ/dU in cycle {res['dq_cycle']}")) + "{parts}.",
              width="0.6", **FP.dqdv(res, s.lang, s.pid))
        s.m.append(s.L(f"dQ/dU: Ladung auf ein Spannungsraster von {num(res['dU'] * 1000, 1, s.lang)}\\,mV interpoliert, zentrale Differenzen, "
                       f"gleitendes Mittel über {res['smooth']} Punkte; Peaks über 10\\,\\% des Höchstwerts, die innerhalb ±50\\,mV um 5\\,\\% abfallen.",
                       f"dQ/dU: charge interpolated onto a voltage grid of {num(res['dU'] * 1000, 1, s.lang)}\\,mV, central differences, "
                       f"moving average over {res['smooth']} points; peaks above 10\\,\\% of the maximum that fall by 5\\,\\% within ±50\\,mV.").replace("±", "$\\pm$"))
        for kind, de, en in (("charge", "Laden", "charge"), ("discharge", "Entladen", "discharge")):
            pk = (dq.get(kind) or {}).get("peaks") or []
            if pk:
                us = ", ".join(num(p["U"], 3, s.lang) for p in pk[:6])
                s.r.append(s.L(f"dQ/dU-Peaks beim {de}: {us}\\,V.", f"dQ/dU peaks on {en}: {us}\\,V."))


def _ec_ca(s: Sec, res: dict, req: dict):
    s.fig(_draw(CH.fig_cottrell, res, s.lang), "cottrell", tx(s.L("Strom über ", "Current against ")) + "$t^{-1/2}$ (Cottrell){parts}.",
          cites=["bard"], width="0.6", **FP.cottrell(res, s.lang, s.pid))
    w0, w1 = res["window"]
    s.m.append(s.L(f"Zeitfenster {num(w0, 3, s.lang)} bis {num(w1, 2, s.lang)}\\,s ({res['n_fit']} Punkte), Zeit ab Beginn der Technik in der Datei.",
                   f"Time window {num(w0, 3, s.lang)} to {num(w1, 2, s.lang)}\\,s ({res['n_fit']} points), time from the start of the technique in the file."))
    ct = res.get("cottrell")
    if ct:
        s.m.append(s.L(f"Cottrell{s.c('bard')}: Gerade $|I|$ über $t^{{-1/2}}$" + (" durch den Ursprung" if not req.get("intercept") else "")
                       + ", $D = \\pi\\,(s/(nFAc))^2$.",
                       f"Cottrell{s.c('bard')}: line $|I|$ against $t^{{-1/2}}$" + (" through the origin" if not req.get("intercept") else "")
                       + ", $D = \\pi\\,(s/(nFAc))^2$."))
        s.r.append(s.L(f"Mit c = {num(ct['C'], 4, s.lang)}\\,mol/L, A = {num(res['area'], 4, s.lang)}\\,cm$^2$, n = {num(res['n'], 0, s.lang)}: "
                       f"$D$ = {_sci(ct['D'], s.lang)}\\,cm$^2$/s, $R^2$ = {num(ct['r2'], 4, s.lang)}.",
                       f"With c = {num(ct['C'], 4, s.lang)}\\,mol/L, A = {num(res['area'], 4, s.lang)}\\,cm$^2$, n = {num(res['n'], 0, s.lang)}: "
                       f"$D$ = {_sci(ct['D'], s.lang)}\\,cm$^2$/s, $R^2$ = {num(ct['r2'], 4, s.lang)}."))
    else:
        s.r.append(s.L("Ohne Konzentration kein Diffusionskoeffizient.", "No diffusion coefficient without a concentration."))


def _ec_polar(s: Sec, res: dict, req: dict):
    """Polarisationskurve einer Brennstoffzelle oder eines Elektrolyseurs (EC-10)."""
    fc = res["device"] == "fuelcell"
    f, w = res["fit"], res["water"]
    dev = s.L("Brennstoffzelle", "fuel cell") if fc else s.L("Elektrolyseur", "electrolyser")
    s.fig(_draw(CH.fig_polar, res, s.lang), "polar", tx(s.L(f"Polarisationskurve ({dev})", f"Polarisation curve ({dev})")) + "{parts}.",
          cites=["kim1995"] if fc else ["larminie2003"], width="0.65", **FP.polar(res, s.lang, s.pid))
    tC = num(res["T"] - 273.15, 1, s.lang)
    s.m.append(s.L(f"Spalte E als Zellspannung, Betrag des Stroms durch die Fläche A = {num(res['area'], 3, s.lang)}\\,cm$^2$ als Stromdichte; "
                   f"{res['n_fit']} Punkte mit $i > 0$ von {num(res['i_range'][0], 4, s.lang)} bis {num(res['i_range'][1], 3, s.lang)}\\,A/cm$^2$. "
                   f"Reversible und thermoneutrale Zellspannung von H$_2$ + ½ O$_2$ → H$_2$O(l) bei {tC}\\,\\textdegree C aus den CODATA-Werten{s.c('cox1989')} "
                   "($E_{rev} = -\\Delta_rG/(2F)$, $E_{tn} = -\\Delta_rH/(2F)$, $\\Delta_rH$ und $\\Delta_rS$ von 25\\,\\textdegree C).",
                   f"Column E as the cell voltage, the magnitude of the current over the area A = {num(res['area'], 3, s.lang)}\\,cm$^2$ as the current density; "
                   f"{res['n_fit']} points with $i > 0$ from {num(res['i_range'][0], 4, s.lang)} to {num(res['i_range'][1], 3, s.lang)}\\,A/cm$^2$. "
                   f"Reversible and thermoneutral cell voltage of H$_2$ + ½ O$_2$ → H$_2$O(l) at {tC}\\,\\textdegree C from the CODATA values{s.c('cox1989')} "
                   "($E_{rev} = -\\Delta_rG/(2F)$, $E_{tn} = -\\Delta_rH/(2F)$, $\\Delta_rH$ and $\\Delta_rS$ of 25\\,\\textdegree C).").replace("½", "$\\frac{1}{2}$").replace("→", "$\\rightarrow$"))
    if fc:
        s.m.append(s.L(f"Angepasst nach Kim et al.{s.c('kim1995')}: $U = E_0 - b\\lg i - R\\,i - m\\,e^{{n i}}$ (kleinste Quadrate, für festes $n$ linear, "
                       "$n$ durch Suche; Terme, die negativ würden, entfallen). $E_0$ ist eine Anpassungskonstante.",
                       f"Fitted after Kim et al.{s.c('kim1995')}: $U = E_0 - b\\lg i - R\\,i - m\\,e^{{n i}}$ (least squares, linear for fixed $n$, "
                       "$n$ by search; terms that would turn negative are dropped). $E_0$ is a fit constant."))
    else:
        s.m.append(s.L(f"Angepasst als $U = E_0 + b\\lg i + R\\,i$ (Aktivierung und Widerstand{s.c('larminie2003')}, lineare kleinste Quadrate); "
                       "ein Stofftransportterm fehlt.",
                       f"Fitted as $U = E_0 + b\\lg i + R\\,i$ (activation and resistance{s.c('larminie2003')}, linear least squares); "
                       "there is no mass-transport term."))
    vb = s.val("polB", s.L("Tafel-Steigung", "Tafel slope"), f["b"] * 1000, 1, "mV/dec")
    vr = s.val("polR", s.L("Flächenwiderstand", "Area-specific resistance"), f["R"], 4, "Ω·cm²")
    vu = s.val("polUat", s.L("Spannung bei der Bezugsstromdichte", "Voltage at the reference current density"), res["U_at"], 3, "V")
    ve = s.val("polEffH", s.L("Spannungswirkungsgrad (Brennwert)", "Voltage efficiency (higher heating value)"), 100 * res["eff"]["hhv"], 1, "%")
    src = {"pmax": s.L("beim Leistungsmaximum", "at the power maximum"), "one": "", "max": s.L("bei der grössten gemessenen Stromdichte", "at the largest measured current density"),
           "input": ""}[res["at_src"]]
    s.r.append(s.L(f"Tafel-Steigung {vb}, Flächenwiderstand {vr}" + (f", Stofftransport $m$ = {_sci(f['m'], s.lang)}\\,V, $n$ = {num(f['n'], 2, s.lang)}\\,cm$^2$/A" if f.get("m") else "")
                   + f"; RMS-Abweichung {num(f['rmse'] * 1000, 1, s.lang)}\\,mV. Bei $i$ = {num(res['i_at'], 3, s.lang)}\\,A/cm$^2$ {src}: $U$ = {vu}, "
                   f"Spannungswirkungsgrad gegen den Brennwert {ve}.",
                   f"Tafel slope {vb}, area-specific resistance {vr}" + (f", mass transport $m$ = {_sci(f['m'], s.lang)}\\,V, $n$ = {num(f['n'], 2, s.lang)}\\,cm$^2$/A" if f.get("m") else "")
                   + f"; RMS deviation {num(f['rmse'] * 1000, 1, s.lang)}\\,mV. At $i$ = {num(res['i_at'], 3, s.lang)}\\,A/cm$^2$ {src}: $U$ = {vu}, "
                   f"voltage efficiency against the higher heating value {ve}.").replace("  ", " ").replace(" :", ":"))
    if res.get("i0"):
        vi = s.val("polI0", s.L("Scheinbarer Austauschstrom", "Apparent exchange current density"), res["i0"], 3, "A/cm²")
        s.r.append(s.L(f"Scheinbarer Austauschstrom aus dem Achsenabschnitt {vi}; er gilt nur, wenn der Tafel-Term die Aktivierung allein beschreibt.",
                       f"Apparent exchange current density from the intercept {vi}; it holds only if the Tafel term alone describes activation."))
    pw = res.get("power")
    if pw:
        s.fig(_draw(CH.fig_power, res, s.lang), "leistung", tx(s.L("Leistungsdichte", "Power density")) + "{parts}.",
              cites=["larminie2003"], width="0.6", **FP.power(res, s.lang, s.pid))
        vp = s.val("polPmax", s.L("Grösste Leistungsdichte", "Maximum power density"), pw["P_max"], 3, "W/cm²")
        tail = s.L(" (am Ende der Messung: das Maximum liegt vielleicht höher)", " (at the end of the measurement: the maximum may lie higher)") if pw["at_end"] else ""
        s.r.append(s.L(f"Grösste Leistungsdichte {vp} bei {num(pw['i_Pmax'], 3, s.lang)}\\,A/cm$^2$ und {num(pw['U_Pmax'], 3, s.lang)}\\,V{tail}.",
                       f"Maximum power density {vp} at {num(pw['i_Pmax'], 3, s.lang)}\\,A/cm$^2$ and {num(pw['U_Pmax'], 3, s.lang)}\\,V{tail}."))


WRITERS = {"auswahl": w_auswahl, "karten": w_karten, "kristall": w_kristall, "struktur": w_struktur, "gitter": w_gitter, "xrd": w_xrd, "phasen": w_phasen,
           "stahl": w_stahl, "laminat": w_laminat, "ermuedung": w_ermuedung, "weibull": w_weibull, "bruch": w_bruch,
           "haerte": w_haerte, "korrosion": w_korrosion, "kriechen": w_kriechen, "elektrochemie": w_elektrochemie}


def build(request: dict, ctx: T.Ctx, files: dict[str, bytes]) -> dict:
    if any(x.get("tool") == "infotafel" for x in request.get("sections") or []):     # Infotafel: aus den Pin-Datensätzen
        from . import infoboard as IB
        return IB.build_bundle(request)
    lang = request.get("lang") if request.get("lang") in ("de", "en") else "de"
    inc = {"figures": True, "tables": True, "values": True, "data": True, "citations": True, "text": True,
           **(request.get("include") or {})}
    if inc["text"]:
        inc["values"] = inc["citations"] = True
    secs = [x for x in (request.get("sections") or []) if x.get("tool") in WRITERS]
    if not secs:
        raise T.ToolError("Kein Abschnitt für den Bericht")
    labels = [NAMES[x["tool"]][0 if lang == "de" else 1] for x in secs]
    title = request.get("title") or ((("Werkstoffe: " if lang == "de" else "Materials: ") + ", ".join(dict.fromkeys(labels))))
    b = Bundle(module="werkstoffe", module_name="Werkstoffe" if lang == "de" else "Materials", title=title, lang=lang,
               slug=request.get("slug") or None, summary=" · ".join(dict.fromkeys(labels)))
    b.use_device(request.get("device"), cite=inc.get("citations", True))
    count: dict[str, int] = {}
    named: set = set()
    methods, results, pids = [], [], []
    for x in secs:
        tool = x["tool"]
        count[tool] = count.get(tool, 0) + 1
        pid = tool if count[tool] == 1 else f"{tool}{count[tool]}"
        req = {**(x.get("req") or {}), "lang": lang}
        res = T.run(tool, req, ctx)
        s = Sec(b, lang, inc, pid, ctx)
        mark = b.added_mark()
        WRITERS[tool](s, res, req)
        s.finish()
        if inc.get("values", True):
            VC.extend(s, tool, res, req)               # alles, was Abbildung und Tabelle zeigen, auch als Wert
            if sum(1 for y in secs if y["tool"] == tool) > 1:
                VC.name_section(s, tool, res, req, count[tool], named)
        b.needs_since(mark, [pid])                     # Tabellen und Werte gehören zum Methodentext ihres Werkzeugs
        pids.append(pid)
        head = NAMES[tool][0 if lang == "de" else 1]
        if s.m:
            methods.append(step_tag(pid) + f"\\paragraph{{{tex_escape(head)}}} " + " ".join(s.m) + _unchecked(s, res))
        if s.r:
            results.append(f"\\paragraph{{{tex_escape(head)}}} " + " ".join(s.r))
    if inc["text"]:
        if methods:
            b.add_methods(methods, "Methodik" if lang == "de" else "Methods")
        if results:
            b.add_text("ergebnisse", "\n\n".join(results) + "\n", "Ergebnisse" if lang == "de" else "Results", steps=pids)
    b.set_source({**request, "slug": b.slug}, files)
    return b.to_dict()
