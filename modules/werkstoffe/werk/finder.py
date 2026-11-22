"""Eine Suche über das ganze Modul: Werkzeuge, Ansichten und Betriebsarten, Verfahren und Gleichungen, Kennwerte
(Grössen wie Streckgrenze oder Poisson-Zahl), Werkstoffe (Namen, Aliase, Bezeichnungen, ihre Kennwert-Aussagen),
Zustandsdiagramme, Phasen und Kompendiumseinträge samt ihren Aussagen. Deutsch und Englisch zugleich: die Anfrage
findet ihre Treffer unabhängig von der Oberflächensprache. ``search(q, lang)`` liefert die Treffer nach Art gruppiert;
jeder Treffer trägt ``act`` (was die Seite beim Öffnen einstellt)."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from . import kompendium as KP

KINDS = ("prop", "tool", "material", "entry", "system", "phase")
LABEL = {"tool": ("Werkzeuge und Ansichten", "Tools and views"), "prop": ("Kennwerte", "Properties"),
         "material": ("Werkstoffe", "Materials"), "entry": ("Kompendium", "Compendium"),
         "system": ("Zustandsdiagramme", "Phase diagrams"), "phase": ("Kristallphasen", "Crystal phases")}

# Suchbegriffe je Kennwert (Wortschatz, keine Werte): die Bezeichnungen in M.PROPS kommen dazu
PROP_TERMS = {
    "rho": "Dichte density rho ρ",
    "E": "E-Modul Elastizitätsmodul Youngscher Modul Young modulus modulus of elasticity Steifigkeit stiffness",
    "G": "Schubmodul shear modulus",
    "K": "Kompressionsmodul bulk modulus",
    "nu": "Poisson Poissonzahl Poisson ratio Querkontraktion Querdehnzahl nu ν",
    "Rp": "Streckgrenze Dehngrenze Rp0,2 Rp02 Fliessgrenze yield strength yield stress proof stress 0.2 offset sigma y",
    "Rm": "Zugfestigkeit Rm UTS ultimate tensile strength tensile strength Bruchfestigkeit",
    "A": "Bruchdehnung Dehnung Duktilität elongation ductility strain at break",
    "sigma_c": "Druckfestigkeit compressive strength",
    "sigma_f": "Biegefestigkeit flexural strength bending strength",
    "HV": "Härte Vickers hardness Vickershärte",
    "KIc": "Bruchzähigkeit K_Ic KIc fracture toughness Zähigkeit toughness",
    "m_W": "Weibull-Modul Weibull modulus",
    "Tm": "Schmelzpunkt Schmelztemperatur melting point melting temperature Tm",
    "Tg": "Glasübergang Glasübergangstemperatur glass transition Tg",
    "alpha": "Wärmeausdehnung Ausdehnungskoeffizient CTE thermal expansion coefficient of thermal expansion",
    "lambda": "Wärmeleitfähigkeit Wärmeleitung thermal conductivity conductivity lambda λ",
    "cp": "Wärmekapazität spezifische Wärme specific heat heat capacity cp",
    "rho_el": "Widerstand elektrischer Widerstand resistivity electrical resistivity",
    "Eg": "Bandlücke Bandgap band gap Energielücke",
    "a": "Gitterkonstante lattice parameter lattice constant",
    "c": "Gitterkonstante lattice parameter lattice constant",
    "E1": "E-Modul längs Faserrichtung longitudinal modulus", "E2": "E-Modul quer transverse modulus",
    "G12": "Schubmodul in der Ebene in-plane shear modulus", "nu12": "Querkontraktion ν12 major Poisson ratio",
    "Xt": "Zugfestigkeit längs Faser", "Xc": "Druckfestigkeit längs Faser", "Yt": "Zugfestigkeit quer",
    "Yc": "Druckfestigkeit quer", "S12": "Schubfestigkeit in-plane shear strength",
    "phi_f": "Faservolumengehalt Faservolumenanteil fibre volume fraction",
}


def norm(s: str) -> str:
    s = str(s or "").lower().replace("ß", "ss").replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")  # „Härte“ = „haerte“
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9.]+", " ", s).strip()


# Spelling variants of the same word (German/English or old/new spelling): a query in one spelling also finds the others.
# Each group lists the stems of one word; a query word that starts with one stem is also tried with the others
# ("zellulosefaser" finds "cellulose fibre"). Add a group when the data uses two spellings of one word.
SPELLING_VARIANTS = (
    ("zellulose", "cellulose"),
    ("aluminium", "aluminum"),
    ("zementit", "cementit"),
    ("karbid", "carbid"),
    ("kalzium", "calcium"),
    ("sulfur", "sulphur"),
    ("zirkon", "zircon"),
)
_VARIANTS = tuple(tuple(norm(s) for s in g) for g in SPELLING_VARIANTS)
_MAX_ALTERNATIVES = 8


def variants(tok: str) -> list[str]:
    """`tok` (normalised) and its spelling variants. A word typed so far (4 characters or more, the start of a stem) counts."""
    out = [tok]
    for g in _VARIANTS:
        for f in g:
            if tok.startswith(f):
                alts = [h + tok[len(f):] for h in g if h != f]
            elif len(tok) >= 4 and f.startswith(tok):
                alts = [h[:len(tok)] for h in g if h != f and h[:len(tok)] != tok]
            else:
                continue
            out += [a for a in alts if a not in out]
    return out


def alternatives(qn: str) -> list[str]:
    """The query and its spelling variants as normalised strings (the query itself first)."""
    opts = [variants(t) for t in qn.split()]
    out = [""]
    for o in opts:
        out = [(a + " " + b).strip() for a in out for b in o][:_MAX_ALTERNATIVES]
    return out


def _item(kind: str, iid: str, title: str, sub: str, terms, act: dict, body=(), alias=()) -> dict:
    """``terms``: Namen und Verfahren (zählen wie der Titel); ``body``: Fliesstext (zählt weniger);
    ``alias``: Schreibweisen, die als vollständiger Treffer gelten (Streckgrenze, Rp0,2)."""
    words = norm(" ".join([title, sub] + [t for t in terms if t]))
    return {"kind": kind, "id": iid, "title": title, "sub": sub, "act": act, "_t": norm(title), "_w": words,
            "_c": words.replace(" ", "").replace(".", ""), "_b": norm(" ".join(b for b in body if b)),
            "_a": {a for a in (norm(x) for x in alias) if a}}


def _entry_body(e: dict) -> list[str]:
    parts = [e.get("short", ""), e.get("note", ""), e.get("methods", "")]
    for s in e.get("facts") or []:
        parts += [s.get("label", ""), s["text"]]
    parts += [s["text"] for s in e.get("statements") or [] if "prop" not in s]
    return parts


@lru_cache(maxsize=4)
def _index(lang: str) -> tuple:
    from labcalc import materials as M
    from . import cryst as C
    from . import phasediag as PD
    from . import select as SL
    from . import struktur as SK
    de = lang != "en"
    out = []
    other = "en" if de else "de"
    for g in KP.groups(lang):
        for t in g["tools"]:
            out.append(_item("tool", "tool:" + t, KP.tool_name(t, lang), f"{g['label']} · {KP.tool_desc(t, lang)}",
                             [KP.tool_name(t, other), KP.tool_desc(t, other), t, KP.tool_terms(t)], {"tool": t}))
            spec = KP.data()["views"].get(t) or {}
            if t != "struktur":
                for vid, names in spec.items():
                    out.append(_item("tool", f"view:{t}:{vid}", f"{KP.tool_name(t, lang)} · {names[0 if de else 1]}", g["label"],
                                     [names[1 if de else 0], KP.tool_terms(t, vid)], {"tool": t, "view": vid}))
    for mode, de_, en_ in (("T", "Temperatur", "Temperature"), ("temper", "Wärmebehandlung", "Heat treatment")):
        out.append(_item("tool", "mode:struktur:" + mode, f"{KP.tool_name('struktur', lang)} · {de_ if de else en_}", KP.groups(lang)[1]["label"],
                         [en_ if de else de_, "Anlassen Härten Auslagern tempering quench ageing" if mode == "temper" else "Heizen heating"],
                         {"tool": "struktur", "mode": mode}))
    # Kennwerte: eine Grösse öffnet die Auswahl mit ihr auf der Achse
    for p, (kind, unit, lde, len_) in M.PROPS.items():
        if kind == "text":
            continue
        terms = PROP_TERMS.get(p, "")
        out.append(_item("prop", "prop:" + p, lde if de else len_, f"{unit.replace('*', '·').replace('^', '')} · " + (L_AXIS[0] if de else L_AXIS[1]),
                         [len_ if de else lde, terms, p], {"tool": "auswahl", "prop": p}, alias=[lde, len_, p, *terms.split()]))
    smat = {m["id"] for m in SK.materials(lang)}
    for r in M.materials():
        if r.get("_teil") == "materials_mp":
            continue
        s = M.summary(r, lang)
        terms = [r.get("name") or "", r.get("name_en") or "", r.get("id") or "", r.get("familie") or "", r.get("kategorie") or ""] + list(r.get("aliase") or [])
        out.append(_item("material", "mat:" + r["id"], s["name"], " · ".join(x for x in (SL.family_name(r.get("familie") or "", "de" if de else "en"), (M.CLASSES.get(r.get("klasse")) or ("", ""))[0 if de else 1]) if x),
                         terms, {"material": r["id"], "name": s["name"], "struktur": r["id"] in smat, "kp": "material:" + r["id"]}))
    oth = {e["id"]: e for e in KP.entries(other)}
    for e in KP.entries(lang):
        o = oth.get(e["id"]) or {}
        if e["kind"] == "material":                      # Kennwert-Aussagen: «Werkstoff · Grösse», Wert in der Zeile darunter
            out.append(_item("entry", e["id"], e["title"], e.get("group") or "", [KP.text_of({"title": e["title"], "terms": e.get("terms", "")})], {"entry": e["id"]}))
            for st in e.get("statements") or []:
                if "prop" not in st:
                    continue
                kind, unit, lde, len_ = M.PROPS[st["prop"]]
                out.append(_item("entry", st["id"], f"{e['title']} · {st['label']}", st["text"],
                                 [lde, len_, PROP_TERMS.get(st["prop"], ""), e.get("terms", "")], {"entry": e["id"], "statement": st["id"]}))
            continue
        out.append(_item("entry", e["id"], e["title"], e.get("group") or "", [o.get("title", ""), e.get("terms", ""), e.get("methods", "")],
                         {"entry": e["id"]}, body=_entry_body(e) + _entry_body(o)))
        for s in e.get("sections") or []:
            os_ = next((x for x in o.get("sections") or [] if x["id"] == s["id"]), {})
            out.append(_item("entry", s["id"], f"{e['title']} · {s['title']}", e.get("group") or "", [os_.get("title", ""), s.get("methods", "")],
                             {"entry": s["id"]}, body=[x["text"] for x in s.get("statements") or []] + [x["text"] for x in os_.get("statements") or []]))
    for s in PD.systems(lang):
        out.append(_item("system", "sys:" + s["id"], s["name"], s.get("group") or "", [s["id"].replace("-", " ")], {"tool": "phasen", "system": s["id"]}))
    for p in C.builtin_phases():
        nm = (p.get("name_en") if not de and p.get("name_en") else p.get("name")) or p["id"]
        out.append(_item("phase", "phase:" + p["id"], nm, p.get("formula", ""), [p.get("name", ""), p.get("name_en", ""), p["id"]],
                         {"tool": "kristall", "phase": p["id"]}))
    return tuple(out)


L_AXIS = ("Kennwert (Achse der Auswahl)", "Property (axis of Selection)")


def _hit(words: list[str], text: str, k: str, whole: bool) -> bool:
    if whole:                                            # ein Einzelbuchstabe („E“, „C“) gilt nur als ganzes Wort
        return k in words
    return any(x.startswith(k) for x in words) or (len(k) >= 3 and k in text)


def _score(it: dict, q: str, toks: list[str], qc: str) -> int:
    """Treffergüte: 100 Titel oder Schreibweise genau, 80 Titel beginnt mit der Anfrage (an Wortgrenze), 70 Wortanfang,
    60 jedes Wort beginnt ein Titelwort, 40 alle Wörter in Titel und Namen, 30 nur im Fliesstext, 20 zusammengezogen."""
    t, w = it["_t"], it["_w"]
    if t == q:
        return 100
    if q in it["_a"]:
        return 90
    whole = len(toks) > 1
    ww, bw = w.split(), (w + " " + it["_b"]).split()
    if all(_hit(ww, w, k, whole and len(k) == 1) for k in toks):
        if (t + " ").startswith(q + " "):
            return 80
        if t.startswith(q):
            return 70
        tw = t.split()
        return 60 if all(any(x.startswith(k) for x in tw) for k in toks) else 40
    if it["_b"] and all(_hit(bw, w + " " + it["_b"], k, whole and len(k) == 1) for k in toks):
        return 30
    return 20 if len(qc) >= 3 and qc in it["_c"] else 0


def search(q: str, lang: str = "de", limit: int = 8, kinds=None) -> dict:
    qn = norm(q)
    toks = qn.split()
    if not toks:
        return {"q": q, "groups": [], "n": 0}
    alts = [(a, a.split(), a.replace(" ", "").replace(".", "")) for a in alternatives(qn)]
    hits = []
    for it in _index(lang):
        if kinds and it["kind"] not in kinds:
            continue
        s = max(_score(it, a, ts, ac) for a, ts, ac in alts)
        if s:
            hits.append((s, it))
    hits.sort(key=lambda h: (-h[0], len(h[1]["title"])))
    de = lang != "en"
    groups = []
    for k in KINDS:
        items = [{x: v for x, v in it.items() if not x.startswith("_")} | {"score": s} for s, it in hits if it["kind"] == k]
        if items:
            groups.append({"kind": k, "label": LABEL[k][0 if de else 1], "items": items[:limit], "more": max(0, len(items) - limit)})
    groups.sort(key=lambda g: -g["items"][0]["score"])      # stabil: bei gleicher Güte gilt die Reihenfolge von KINDS
    return {"q": q, "groups": groups, "n": len(hits)}


def all_items(lang: str = "de") -> list[dict]:
    """Der ganze Suchindex ohne interne Felder (Tests)."""
    return [{x: v for x, v in it.items() if not x.startswith("_") } for it in _index(lang)]
