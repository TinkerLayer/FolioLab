"""What the electrochemistry figures can show (labcompose parts), lifted from Werkstoffe (werk/figparts.py) in 0.9.14."""
from __future__ import annotations

from labsection import Parts as _Parts


def cv(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    pk = res.get("peaks") or {}
    p.add("kurve", "Messkurve", "Measured curve", "d", calc=False)
    if pk.get("anodic") or pk.get("cathodic"):
        p.add("peaks", "Peaks mit Lage und Höhe", "Peaks with position and height", "m")
        p.add("basis", "Grundlinien der Peakströme", "Baselines of the peak currents", "m", off=True,
              caption=p.t(" mit den Grundlinien der Peakströme", " with the baselines of the peak currents"))
    p.key("k.dEp", "Peakabstand ΔE_p", "Peak separation ΔE_p", pk.get("dEp") is not None)
    p.key("k.Ehalf", "Halbstufenpotential E½", "Half-wave potential E½", pk.get("E_half") is not None)
    p.key("k.ratio", "Verhältnis der Peakströme", "Ratio of the peak currents", pk.get("ratio") is not None)
    p.key("k.v", "Vorschubgeschwindigkeit", "Scan rate", bool(res.get("v")))
    return p.spec(name=p.t("Zyklovoltammogramm", "Cyclic voltammogram"))


def rs(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Peakströme", "Peak currents", "d", calc=False)
    p.add("gerade", "Ausgleichsgerade mit D", "Fit line with D", "f")
    p.key("k.r2", "Bestimmtheitsmass R²", "R²", res["rs"].get("r2") is not None)
    p.key("k.s", "Steigung", "Slope")
    return p.spec(name="Randles–Ševčík")


def levich(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Grenzströme", "Limiting currents", "d", calc=False)
    p.add("gerade", "Ausgleichsgerade mit D", "Fit line with D", "f")
    p.key("k.r2", "Bestimmtheitsmass R²", "R²", res["rde"]["levich"].get("r2") is not None)
    p.key("k.s", "Steigung", "Slope")
    p.key("k.nu", "Kinematische Viskosität ν", "Kinematic viscosity ν")
    return p.spec(name="Levich")


def kl(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Kehrwerte der Ströme", "Reciprocal currents", "d", calc=False)
    p.add("gerade", "Ausgleichsgerade mit i_k", "Fit line with i_k", "f")
    p.add("ik", "Achsenabschnitt 1/i_k", "Intercept 1/i_k", "m")
    p.key("k.r2", "Bestimmtheitsmass R²", "R²", res["rde"]["kl"].get("r2") is not None)
    p.key("k.B", "Levich-Faktor B", "Levich factor B")
    p.key("k.E", "Potential", "Potential", res["rde"].get("E_kl") is not None)
    return p.spec(name="Koutecký–Levich")


def eis(res: dict, lang: str, step: str, bode: bool = False) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Messpunkte", "Measured points", "d", calc=False)
    p.add("modell", "Angepasstes Ersatzschaltbild", "Fitted equivalent circuit", "f")
    if res.get("derived"):
        p.add("scheitel", "Scheitelfrequenz je RC-Glied", "Apex frequency of each RC element", "m")
    if not bode:
        for n in res["names"]:
            p.key(f"k.{n}", f"Parameter {n}", f"Parameter {n}")
        p.key("k.chi", "χ² je Freiheitsgrad", "χ² per degree of freedom", res.get("chi2_red") is not None)
    return p.spec(name="Bode" if bode else "Nyquist")


def zyklen(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("entladen", "Entladekapazität", "Discharge capacity", "d")
    p.add("laden", "Ladekapazität", "Charge capacity", "d")
    if res.get("fade"):
        p.add("gerade", "Ausgleichsgerade des Kapazitätsverlusts", "Fit line of the capacity loss", "f")
        p.add("grenze", "Grenze des Lebensendes", "End-of-life limit", "m")
    p.add("ce", "Coulomb-Effizienz", "Coulombic efficiency", "d")
    if any(r.get("EE") for r in res["cycles"]):
        p.add("ee", "Energieeffizienz", "Energy efficiency", "d")
    return p.spec(name=p.t("Kapazität je Zyklus", "Capacity per cycle"))


def dqdv(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("kurven", "dQ/dU beim Laden und Entladen", "dQ/dU on charge and discharge", "d")
    if any((res["dqdv"].get(k) or {}).get("peaks") for k in ("charge", "discharge")):
        p.add("peaks", "Peaks mit Spannung", "Peaks with voltage", "m")
    return p.spec(name="dQ/dV")


def cottrell(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Strom im Zeitfenster", "Current in the time window", "d", calc=False)
    if res.get("cottrell"):
        p.add("gerade", "Ausgleichsgerade mit D", "Fit line with D", "f")
        p.key("k.r2", "Bestimmtheitsmass R²", "R²", res["cottrell"].get("r2") is not None)
    return p.spec(name="Cottrell")


def polar(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Messpunkte", "Measured points", "d", calc=False)
    p.add("modell", "Angepasste Kurve", "Fitted curve", "f")
    p.add("bezug", "Spannung bei der Bezugsstromdichte", "Voltage at the reference current density", "m")
    p.key("k.rev", "Reversible Zellspannung", "Reversible cell voltage", True)
    p.key("k.tn", "Thermoneutrale Spannung", "Thermoneutral voltage", True)
    p.key("k.b", "Tafel-Steigung b", "Tafel slope b", True)
    p.key("k.R", "Flächenwiderstand R", "Area-specific resistance R", True)
    p.key("k.eff", "Spannungswirkungsgrad", "Voltage efficiency", True)
    return p.spec(name=p.t("Polarisationskurve", "Polarisation curve"))


def power(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("kurve", "Leistungsdichte", "Power density", "d")
    p.add("pmax", "Maximum", "Maximum", "m")
    p.key("k.u", "Spannung beim Maximum", "Voltage at the maximum", True)
    return p.spec(name=p.t("Leistungsdichte", "Power density"))
