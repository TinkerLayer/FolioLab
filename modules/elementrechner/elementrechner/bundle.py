"""Ergebnisse des Elementrechners für den Bericht (Format folio-lab-bundle/1).

Inhalt: ausgeglichene Gleichung (mit Rechenweg über die Stoffmatrix), Bilanz je Element, Stöchiometrie
(limitierender Stoff, theoretische Mengen, Ausbeute, Atomökonomie), molare Massen mit Zusammensetzung und
Werte für \\labval. Formeln werden im Mathemodus mit \\mathrm gesetzt, damit kein Zusatzpaket (mhchem) nötig ist.
Die Quelle ist der Arbeitsstand selbst; "Aktualisieren" rechnet alles neu.
"""
from __future__ import annotations

import hashlib
import math
import re
from fractions import Fraction

import labcite
import labcompose
import labmsg
import labstyle
from labbundle import Bundle, booktabs, slugify, tex_escape
from labcalc import chem as C

from . import analysis as AN
from . import catalogue as CT
from .refs import REFS


def _amp(s: str) -> str:
    """& for LaTeX (kept out of f-string expressions: a backslash there needs Python 3.12)."""
    return s.replace("&", "\\&")

T = {
    "de": {
        "module": "Elementrechner", "title": "Reaktionsgleichung", "eq": "Reaktionsgleichung",
        "balanced": "Die Gleichung wurde über die Erhaltung der Atome jedes Elements{charge} ausgeglichen.",
        "charge": " und der Ladung", "nuclear": "Die Kerngleichung erfüllt die Erhaltung von Massenzahl $A$ und Ordnungszahl $Z$.",
        "given_ok": "Die angegebenen Koeffizienten sind ausgeglichen.",
        "matrix": "Rechenweg: Jede Zeile der Stoffmatrix $\\mathbf{{A}}$ ist eine Erhaltungsgrösse ({rows}), jede Spalte ein Stoff "
                  "(Edukte negativ, Produkte positiv). Gesucht sind die kleinsten positiven ganzen Koeffizienten "
                  "$\\nu$ mit $\\mathbf{{A}}\\,\\nu = \\mathbf{{0}}$ (Nullraum der Matrix).",
        "solution": "Lösung", "problem": "Die Gleichung lässt sich nicht ausgleichen", "status": "Hinweis",
        "bal_cap": "Bilanz der ausgeglichenen Gleichung je Erhaltungsgrösse.", "h_row": "Grösse", "h_l": "Edukte",
        "h_r": "Produkte", "stoich": "Stöchiometrie", "st_cap": "Stoffmengen und Massen; molare Massen aus den Standard-Atomgewichten.",
        "h_sp": "Stoff", "h_nu": "$\\nu$", "h_M": "$M$ in g/mol", "h_n0": "$n_0$ in mol", "h_m0": "$m_0$ in g",
        "h_n": "$n$ umgesetzt/gebildet in mol", "h_m": "$m$ in g", "h_rest": "Rest in g", "h_y": "Ausbeute",
        "lim": "Limitierend ist {sp}; der Umsatz beträgt $\\xi = {xi}$\\,mol.",
        "st_steps": "Rechenweg: Für jedes gegebene Edukt ist $n = m/M$ (bzw. $n = c\\,V$ oder für Gase $n = pV/(RT)$); "
                    "der mögliche Umsatz ist $\\xi_i = n_i/\\nu_i$. Das kleinste $\\xi$ bestimmt den limitierenden Stoff; "
                    "gebildet werden $n_j = \\nu_j\\,\\xi$ und $m_j = n_j\\,M_j$.",
        "gas": "Gasvolumen bei $T = {T}$\\,K und $p = {p}$\\,Pa mit $R$ aus CODATA 2022.",
        "ae": "Atomökonomie nach Trost: Anteil der Masse eines Produkts an der Masse aller Edukte "
              "($\\mathrm{AE} = \\nu_P M_P / \\sum \\nu_E M_E$)",
        "yield": "Ausbeute = erhalten / theoretisch.",
        "mm": "Molare Masse", "mm_cap": "Zusammensetzung von {f}; Atomgewichte gekürzt nach IUPAC/CIAAW.",
        "h_el": "Element", "h_cnt": "Anzahl", "h_Ar": "$A_\\mathrm{r}$", "h_part": "$N \\cdot A_\\mathrm{r}$", "h_w": "Massenanteil",
        "mm_text": "$M = \\sum_i N_i\\,A_{\\mathrm{r},i} \\cdot M_\\mathrm{u}$ mit $M_\\mathrm{u} \\approx 1$\\,g/mol "
                   "(relative Abweichung unter $10^{-8}$). Die Unsicherheit ist aus den Unsicherheiten der gekürzten "
                   "Atomgewichte kombiniert (gleiche Elemente voll korreliert, verschiedene unabhängig).",
        "emp": "Elementaranalyse", "emp_text": "Aus den Massenanteilen folgt die Verhältnisformel {e}",
        "emp_mol": " und mit der molaren Masse die Molekülformel {m}", "nothing": "Noch nichts berechnet: bitte eine Gleichung oder einen Stoff eingeben.",
        "v_M": "Molare Masse von {f}", "v_xi": "Umsatz $\\xi$", "v_m": "Theoretische Masse {f}", "v_n": "Theoretische Stoffmenge {f}",
        "v_y": "Ausbeute {f}", "v_ae": "Atomökonomie {f}", "v_lim": "Limitierender Stoff", "v_eq": "Ausgeglichene Gleichung",
        "summary": "{n} Stoffe",
        "th": "Thermochemie", "th_cap": "Standardbildungsgrössen bei 298,15 K und 1 bar; * $\\Delta_\\mathrm{f}G^\\circ$ berechnet aus "
              "$\\Delta_\\mathrm{f}H^\\circ$ und $S^\\circ$.",
        "h_ph": "Phase", "h_H": "$\\Delta_\\mathrm{f}H^\\circ$ in kJ/mol", "h_G": "$\\Delta_\\mathrm{f}G^\\circ$ in kJ/mol",
        "h_S": "$S^\\circ$ in J/(mol\\,K)", "h_Cp": "$C_p^\\circ$ in J/(mol\\,K)", "h_src": "Quelle",
        "th_intro": "Die Reaktionsgrössen folgen aus den Standardbildungsgrössen der Stoffe bei $T^\\circ = 298{,}15$\\,K und "
                    "$p^\\circ = 1$\\,bar (Satz von Hess; $\\nu$ negativ für Edukte).",
        "th_gcalc": "Wo die Tabelle kein $\\Delta_\\mathrm{f}G^\\circ$ angibt, ist es aus $\\Delta_\\mathrm{f}G^\\circ = "
                    "\\Delta_\\mathrm{f}H^\\circ - T\\,\\Delta_\\mathrm{f}S^\\circ$ mit $\\Delta_\\mathrm{f}S^\\circ = S^\\circ - "
                    "\\sum S^\\circ_\\mathrm{Elemente}$ (Elemente im Referenzzustand) berechnet.",
        "exo": "Die Reaktion ist exotherm", "endo": "Die Reaktion ist endotherm",
        "only_exg": "Die Reaktion ist unter Standardbedingungen exergonisch.", "only_eng": "Die Reaktion ist unter Standardbedingungen endergonisch.",
        "exg": "und unter Standardbedingungen exergonisch", "eng": "und unter Standardbedingungen endergonisch",
        "rate": "$\\Delta_\\mathrm{r}G^\\circ < 0$ bedeutet nur, dass die Reaktion ablaufen kann; über ihre Geschwindigkeit sagt "
                "es nichts aus. Die Aktivierungsenergie folgt nicht aus der Gleichung und den Bildungsdaten, sondern aus "
                "kinetischen Messungen (Arrhenius-Auftragung).",
        "tstar": "Bei $T^* = \\Delta_\\mathrm{r}H^\\circ/\\Delta_\\mathrm{r}S^\\circ = {T}$\\,K wird $\\Delta_\\mathrm{r}G = 0$ "
                 "(Näherung mit temperaturunabhängigem $\\Delta_\\mathrm{r}H^\\circ$ und $\\Delta_\\mathrm{r}S^\\circ$).",
        "approx": "Bei $T = {T}$\\,K gilt genähert $\\Delta_\\mathrm{r}G \\approx \\Delta_\\mathrm{r}H^\\circ - T\\,\\Delta_\\mathrm{r}S^\\circ "
                  "= {G}$\\,kJ/mol und $\\lg K \\approx {lgK}$ (ohne Temperaturabhängigkeit von $C_p$).",
        "cpt": "Bei $T = {T}$\\,K ist mit {model} $\\Delta_\\mathrm{r}H(T) = {H}$\\,kJ/mol, "
               "$\\Delta_\\mathrm{r}S(T) = {S}$\\,J/(mol\\,K), $\\Delta_\\mathrm{r}G(T) = {G}$\\,kJ/mol und $\\lg K(T) = {lgK}$. "
               "Zum Vergleich ergibt die Näherung mit konstantem $\\Delta_\\mathrm{r}H^\\circ$ und $\\Delta_\\mathrm{r}S^\\circ$ "
               "$\\lg K \\approx {lgKc}$.",
        "m_cp": "$C_p(T)$ aus NASA-7-Polynomen",
        "m_cp298": "konstantem $C_p$ (Werte bei 298,15\\,K)",
        "teq": "Im $C_p$-Modell wird $\\Delta_\\mathrm{r}G(T) = 0$ bei $T = {T}$\\,K.",
        "fig_cp": "Freie Reaktionsenthalpie in Abhängigkeit von der Temperatur{parts}; unter der Nulllinie läuft die "
                  "Reaktion freiwillig.",
        "fig_cp_solid": "durchgezogen mit {model}",
        "fig_cp_dash": "gestrichelt Näherung mit konstantem $\\Delta_\\mathrm{r}H^\\circ$ und $\\Delta_\\mathrm{r}S^\\circ$",
        "lg_cp": "mit Cp(T)", "lg_c": "ΔrH°, ΔrS° konstant",
        "v_dGT": "Freie Reaktionsenthalpie bei $T$", "v_lgKT": "$\\lg K$ bei $T$",
        "kc": "Mit $\\Delta n_\\mathrm{Gas} = {dn}$ ist $K_c = K\\,(p^\\circ/(RT c^\\circ))^{\\Delta n} = {Kc}$ "
              "($c^\\circ = 1$\\,mol/L).",
        "heat": "Für den Umsatz $\\xi = {xi}$\\,mol beträgt die Reaktionswärme bei konstantem Druck "
                "$Q = \\xi\\,\\Delta_\\mathrm{r}H^\\circ = {Q}$\\,kJ.",
        "hs": "Brennwert $H_\\mathrm{s}$ (H$_2$O flüssig)", "hi": "Heizwert $H_\\mathrm{i}$ (H$_2$O gasförmig)",
        "hc": "Verbrennungsenthalpie", "hv": "{lab} von {f}: ${v}$\\,MJ/kg.",
        "fig": "Freie Reaktionsenthalpie in Abhängigkeit von der Temperatur, genähert mit konstantem $\\Delta_\\mathrm{r}H^\\circ$ "
               "und $\\Delta_\\mathrm{r}S^\\circ$; unterhalb der Nulllinie läuft die Reaktion freiwillig ab.",
        "ax_T": "$T$ in K", "ax_G": "$\\Delta_\\mathrm{r}G$ in kJ/mol",
        "v_dH": "Reaktionsenthalpie $\\Delta_\\mathrm{r}H^\\circ$", "v_dS": "Reaktionsentropie $\\Delta_\\mathrm{r}S^\\circ$",
        "v_dG": "Freie Reaktionsenthalpie $\\Delta_\\mathrm{r}G^\\circ$", "v_K": "Gleichgewichtskonstante $K$ (298,15 K)",
        "v_lgK": "$\\lg K$ (298,15 K)", "v_Ts": "Temperatur $T^*$ mit $\\Delta_\\mathrm{r}G = 0$", "v_Q": "Reaktionswärme $Q$",
        "v_hv": "Brennwert bzw. Heizwert", "missing": "Für die Thermochemie fehlen Bildungsdaten",
    },
    "en": {
        "module": "Element calculator", "title": "Reaction equation", "eq": "Reaction equation",
        "balanced": "The equation was balanced by conserving the atoms of every element{charge}.",
        "charge": " and the charge", "nuclear": "The nuclear equation conserves mass number $A$ and atomic number $Z$.",
        "given_ok": "The given coefficients are balanced.",
        "matrix": "Worked solution: every row of the species matrix $\\mathbf{{A}}$ is a conserved quantity ({rows}), every column a "
                  "species (reactants negative, products positive). The smallest positive integer coefficients "
                  "$\\nu$ with $\\mathbf{{A}}\\,\\nu = \\mathbf{{0}}$ are sought (null space of the matrix).",
        "solution": "Solution", "problem": "The equation cannot be balanced", "status": "Note",
        "bal_cap": "Balance of the balanced equation per conserved quantity.", "h_row": "Quantity", "h_l": "Reactants",
        "h_r": "Products", "stoich": "Stoichiometry", "st_cap": "Amounts and masses; molar masses from the standard atomic weights.",
        "h_sp": "Species", "h_nu": "$\\nu$", "h_M": "$M$ in g/mol", "h_n0": "$n_0$ in mol", "h_m0": "$m_0$ in g",
        "h_n": "$n$ reacted/formed in mol", "h_m": "$m$ in g", "h_rest": "Excess in g", "h_y": "Yield",
        "lim": "The limiting reagent is {sp}; the extent of reaction is $\\xi = {xi}$\\,mol.",
        "st_steps": "Worked solution: for every given reactant $n = m/M$ (or $n = c\\,V$, for gases $n = pV/(RT)$); "
                    "the possible extent is $\\xi_i = n_i/\\nu_i$. The smallest $\\xi$ identifies the limiting reagent; "
                    "formed are $n_j = \\nu_j\\,\\xi$ and $m_j = n_j\\,M_j$.",
        "gas": "Gas volume at $T = {T}$\\,K and $p = {p}$\\,Pa with $R$ from CODATA 2022.",
        "ae": "Atom economy after Trost: mass share of one product in the mass of all reactants "
              "($\\mathrm{AE} = \\nu_P M_P / \\sum \\nu_E M_E$)",
        "yield": "Yield = obtained / theoretical.",
        "mm": "Molar mass", "mm_cap": "Composition of {f}; abridged atomic weights after IUPAC/CIAAW.",
        "h_el": "Element", "h_cnt": "Count", "h_Ar": "$A_\\mathrm{r}$", "h_part": "$N \\cdot A_\\mathrm{r}$", "h_w": "Mass fraction",
        "mm_text": "$M = \\sum_i N_i\\,A_{\\mathrm{r},i} \\cdot M_\\mathrm{u}$ with $M_\\mathrm{u} \\approx 1$\\,g/mol "
                   "(relative deviation below $10^{-8}$). The uncertainty combines the uncertainties of the abridged atomic "
                   "weights (same element fully correlated, different elements independent).",
        "emp": "Elemental analysis", "emp_text": "The mass fractions give the empirical formula {e}",
        "emp_mol": " and, with the molar mass, the molecular formula {m}", "nothing": "Nothing calculated yet: enter an equation or a species.",
        "v_M": "Molar mass of {f}", "v_xi": "Extent $\\xi$", "v_m": "Theoretical mass {f}", "v_n": "Theoretical amount {f}",
        "v_y": "Yield {f}", "v_ae": "Atom economy {f}", "v_lim": "Limiting reagent", "v_eq": "Balanced equation",
        "summary": "{n} species",
        "th": "Thermochemistry", "th_cap": "Standard formation quantities at 298.15 K and 1 bar; * $\\Delta_\\mathrm{f}G^\\circ$ "
              "calculated from $\\Delta_\\mathrm{f}H^\\circ$ and $S^\\circ$.",
        "h_ph": "Phase", "h_H": "$\\Delta_\\mathrm{f}H^\\circ$ in kJ/mol", "h_G": "$\\Delta_\\mathrm{f}G^\\circ$ in kJ/mol",
        "h_S": "$S^\\circ$ in J/(mol\\,K)", "h_Cp": "$C_p^\\circ$ in J/(mol\\,K)", "h_src": "Source",
        "th_intro": "The reaction quantities follow from the standard formation quantities of the species at "
                    "$T^\\circ = 298.15$\\,K and $p^\\circ = 1$\\,bar (Hess's law; $\\nu$ negative for reactants).",
        "th_gcalc": "Where the table gives no $\\Delta_\\mathrm{f}G^\\circ$, it is calculated from $\\Delta_\\mathrm{f}G^\\circ = "
                    "\\Delta_\\mathrm{f}H^\\circ - T\\,\\Delta_\\mathrm{f}S^\\circ$ with $\\Delta_\\mathrm{f}S^\\circ = S^\\circ - "
                    "\\sum S^\\circ_\\mathrm{elements}$ (elements in their reference state).",
        "exo": "The reaction is exothermic", "endo": "The reaction is endothermic",
        "only_exg": "The reaction is exergonic under standard conditions.", "only_eng": "The reaction is endergonic under standard conditions.",
        "exg": "and exergonic under standard conditions", "eng": "and endergonic under standard conditions",
        "rate": "$\\Delta_\\mathrm{r}G^\\circ < 0$ only means that the reaction can proceed; it says nothing about its rate. "
                "The activation energy does not follow from the equation and the formation data but from kinetic "
                "measurements (Arrhenius plot).",
        "tstar": "At $T^* = \\Delta_\\mathrm{r}H^\\circ/\\Delta_\\mathrm{r}S^\\circ = {T}$\\,K, $\\Delta_\\mathrm{r}G = 0$ "
                 "(approximation with temperature-independent $\\Delta_\\mathrm{r}H^\\circ$ and $\\Delta_\\mathrm{r}S^\\circ$).",
        "approx": "At $T = {T}$\\,K, approximately $\\Delta_\\mathrm{r}G \\approx \\Delta_\\mathrm{r}H^\\circ - T\\,\\Delta_\\mathrm{r}S^\\circ "
                  "= {G}$\\,kJ/mol and $\\lg K \\approx {lgK}$ (neglecting the temperature dependence of $C_p$).",
        "cpt": "At $T = {T}$\\,K, with {model}, $\\Delta_\\mathrm{r}H(T) = {H}$\\,kJ/mol, "
               "$\\Delta_\\mathrm{r}S(T) = {S}$\\,J/(mol\\,K), $\\Delta_\\mathrm{r}G(T) = {G}$\\,kJ/mol and $\\lg K(T) = {lgK}$. "
               "For comparison, the approximation with constant $\\Delta_\\mathrm{r}H^\\circ$ and $\\Delta_\\mathrm{r}S^\\circ$ "
               "gives $\\lg K \\approx {lgKc}$.",
        "m_cp": "$C_p(T)$ from NASA-7 polynomials",
        "m_cp298": "constant $C_p$ (values at 298.15\\,K)",
        "teq": "In the $C_p$ model, $\\Delta_\\mathrm{r}G(T) = 0$ at $T = {T}$\\,K.",
        "fig_cp": "Gibbs energy of reaction versus temperature{parts}; below the zero line the reaction is spontaneous.",
        "fig_cp_solid": "solid with {model}",
        "fig_cp_dash": "dashed the approximation with constant $\\Delta_\\mathrm{r}H^\\circ$ and $\\Delta_\\mathrm{r}S^\\circ$",
        "lg_cp": "with Cp(T)", "lg_c": "ΔrH°, ΔrS° constant",
        "v_dGT": "Gibbs energy of reaction at $T$", "v_lgKT": "$\\lg K$ at $T$",
        "kc": "With $\\Delta n_\\mathrm{gas} = {dn}$, $K_c = K\\,(p^\\circ/(RT c^\\circ))^{\\Delta n} = {Kc}$ "
              "($c^\\circ = 1$\\,mol/L).",
        "heat": "For the extent $\\xi = {xi}$\\,mol the heat of reaction at constant pressure is "
                "$Q = \\xi\\,\\Delta_\\mathrm{r}H^\\circ = {Q}$\\,kJ.",
        "hs": "Higher heating value (H$_2$O liquid)", "hi": "Lower heating value (H$_2$O gaseous)",
        "hc": "Enthalpy of combustion", "hv": "{lab} of {f}: ${v}$\\,MJ/kg.",
        "fig": "Gibbs energy of reaction versus temperature, approximated with constant $\\Delta_\\mathrm{r}H^\\circ$ and "
               "$\\Delta_\\mathrm{r}S^\\circ$; below the zero line the reaction is spontaneous.",
        "ax_T": "$T$ in K", "ax_G": "$\\Delta_\\mathrm{r}G$ in kJ/mol",
        "v_dH": "Enthalpy of reaction $\\Delta_\\mathrm{r}H^\\circ$", "v_dS": "Entropy of reaction $\\Delta_\\mathrm{r}S^\\circ$",
        "v_dG": "Gibbs energy of reaction $\\Delta_\\mathrm{r}G^\\circ$", "v_K": "Equilibrium constant $K$ (298.15 K)",
        "v_lgK": "$\\lg K$ (298.15 K)", "v_Ts": "Temperature $T^*$ with $\\Delta_\\mathrm{r}G = 0$", "v_Q": "Heat of reaction $Q$",
        "v_hv": "Heating value", "missing": "Formation data are missing for the thermochemistry",
    },
}


# ----------------------------------------------------------------------------- Zahlen
def _sig(v: float, digits: int) -> str:
    if v == 0:
        return "0"
    d = max(0, digits - int(math.floor(math.log10(abs(v)))) - 1)
    return f"{v:.{min(d, 12)}f}"


def ntex(v, digits=4, lang="de") -> str:
    """Zahl für den Mathemodus (Dezimalkomma als {,})."""
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "-"
    if isinstance(v, int) and not isinstance(v, bool):
        return str(v)                                   # exakte Zählgrössen (Atome, Ladung, A, Z)
    v = float(v)
    a = abs(v)
    if a == 0 or 1e-3 <= a < 1e6:
        s = _sig(v, digits)
    else:
        e = int(math.floor(math.log10(a)))
        s = _sig(v / 10 ** e, digits) + f"\\cdot 10^{{{e}}}"
    return s.replace(".", "{,}") if lang == "de" else s


def _cite_end(s: str, key: str) -> str:
    """Zitat vor den Schlusspunkt setzen."""
    s = s.rstrip()
    if s.endswith("."):
        return s[:-1] + r"~\cite{%s}." % key
    return s + r"~\cite{%s}" % key


def nplain(v, digits=4, lang="de") -> str:
    if v is None:
        return "–"
    v = float(v)
    a = abs(v)
    if a == 0 or 1e-3 <= a < 1e6:
        s = _sig(v, digits)
    else:
        e = int(math.floor(math.log10(a)))
        s = _sig(v / 10 ** e, digits) + f"e{e}"
    return s.replace(".", ",") if lang == "de" else s


def _m(s: str) -> str:
    return f"${s}$"


# Messages of the equilibrium and thermochemistry code are translated in sdk/python/labmsg.py (`calc_en`). What is left here
# comes from the substance collection and the formula parser.
_SRV_EN = [
    (r"„(.+?)“ ist weder Formel noch Stoff der Sammlung", r"“\1” is neither a formula nor a substance of the collection"),
    (r"„(.+?)“ ist nicht in der Sammlung", r"“\1” is not in the collection"),
    (r"„(.+?)“: unbekanntes Element „(.+?)“", r"“\1”: unknown element “\2”"),
    (r"kein Ksp tabelliert", "no Ksp tabulated"),
    (r"Dichte fehlt", "density missing"),
]


def srv_en(s, lang: str) -> str:
    """The English wording of a known German message of the shared calculation code (other text is returned as is)."""
    s = str(s)
    if lang != "en":
        return s
    s = labmsg.calc_en(s)
    for pat, to in _SRV_EN:
        s = re.sub(pat, to, s)
    return s

def _with_u(M: float, u: float, lang: str) -> tuple[str, str]:
    """Wert mit Unsicherheit, gerundet auf zwei signifikante Stellen der Unsicherheit."""
    if not u:
        return ntex(M, 6, lang), nplain(M, 6, lang)
    e = int(math.floor(math.log10(u))) - 1
    nd = max(0, -e)
    mv = f"{M:.{nd}f}"
    uv = f"{u:.{nd}f}"
    if lang == "de":
        mv, uv = mv.replace(".", ","), uv.replace(".", ",")
    return f"{mv.replace(',', '{,}')} \\pm {uv.replace(',', '{,}')}", f"{mv} ± {uv}"


class _Used(set):
    """Vergebene Wert-Schlüssel; merkt sich je Basis die Schlüssel und Ergebnisse für den Wertekatalog (catalogue.py)."""

    def __init__(self):
        super().__init__()
        self.by_base, self.kept = {}, {}


def _key(s: str, used: set) -> str:
    k = slugify(s, 30)
    base, i = k, 2
    while k in used:
        k = f"{base}-{i}"
        i += 1
    used.add(k)
    if isinstance(used, _Used):
        used.by_base.setdefault(s, []).append(k)
    return k


def _frac_tex(c) -> str:
    c = Fraction(str(c))
    return str(c.numerator) if c.denominator == 1 else r"%d/%d" % (c.numerator, c.denominator)


# ----------------------------------------------------------------------------- Thermochemie
def _fill(s: str, **kw) -> str:
    """Platzhalter {name} ersetzen, ohne die geschweiften Klammern von LaTeX anzufassen."""
    for k, v in kw.items():
        s = s.replace("{" + k + "}", str(v))
    return s


def _fx(v: float, d: int, lang: str) -> str:
    """Feste Nachkommastellen, Minuszeichen und Dezimalkomma für den Mathemodus."""
    s = f"{v:.{d}f}"
    if s.lstrip("-").strip("0.") == "":
        s = s.lstrip("-")
    return s.replace(".", "{,}") if lang == "de" else s


def _fxp(v: float, d: int, lang: str) -> str:
    return _fx(v, d, lang).replace("{,}", ",")


def _ktex(lg: float, lang: str) -> tuple[str, str]:
    """K aus lg K (auch jenseits des Gleitkommabereichs): Mantisse·10^Exponent."""
    if abs(lg) < 4:
        v = 10 ** lg
        return ntex(v, 3, lang), nplain(v, 3, lang)
    e = math.floor(lg)
    m = 10 ** (lg - e)
    if m >= 9.995:
        m, e = 1.0, e + 1
    mt = f"{m:.2f}"
    if lang == "de":
        mt = mt.replace(".", ",")
    return mt.replace(",", "{,}") + r"\cdot 10^{%d}" % e, f"{mt}·10^{e}"


def _case_tex(dH: float, dS: float, lang: str) -> str:
    """Die vier Fälle nach den Vorzeichen von ΔrH° und ΔrS° als LaTeX-Satzteil."""
    h = r"$\Delta_\mathrm{r}H^\circ %s 0$" % ("<" if dH < 0 else ">")
    s = r"$\Delta_\mathrm{r}S^\circ %s 0$" % ("<" if dS < 0 else ">")
    de = lang != "en"
    if dH < 0 and dS >= 0:
        return f"{h}, {s}: " + ("freiwillig bei jeder Temperatur" if de else "spontaneous at every temperature")
    if dH < 0:
        return f"{h}, {s}: " + (r"enthalpiegetrieben, freiwillig unterhalb von $T^*$" if de else r"enthalpy-driven, spontaneous below $T^*$")
    if dS > 0:
        return f"{h}, {s}: " + (r"entropiegetrieben, freiwillig oberhalb von $T^*$" if de else r"entropy-driven, spontaneous above $T^*$")
    return f"{h}, {s}: " + ("bei keiner Temperatur freiwillig; die Rückreaktion läuft freiwillig ab" if de
                            else "not spontaneous at any temperature; the reverse reaction is")


_part = labstyle.mark      # marks artists as one part of the figure (the shared helper also handles nested lists)


# ----------------------------------------------------------------------------- Abbildungen zum Zusammenstellen
# Was jede Abbildung zeigen kann (docs/MODULES.md, "Composed figures"). Vorhandene Elemente werden immer gezeichnet und
# bleiben in ihrer Reihenfolge; neue Ebenen kommen nur dazu, solange sie gewählt sind, und stehen zuletzt.
CF = {
    "de": {
        "g_curves": "Kurven", "g_keys": "Kennzahlen in der Legende", "g_marks": "Marken und Linien",
        "g_eq": "Äquivalenzpunkte", "g_ind": "Indikator", "g_nuc": "Nuklide", "g_sp": "Spezies", "g_fit": "Anpassung",
        "g_ord": "Andere Reaktionsordnungen",
        "l_dH": "Reaktionsenthalpie", "k_dH": "$\\Delta_\\mathrm{r}H^\\circ$ = {v} kJ/mol",
        "l_dS": "Reaktionsentropie", "k_dS": "$\\Delta_\\mathrm{r}S^\\circ$ = {v} J/(mol·K)",
        "l_dG": "Freie Reaktionsenthalpie bei 298 K", "k_dG": "$\\Delta_\\mathrm{r}G^\\circ$ = {v} kJ/mol",
        "l_lgK": "lg K bei 298 K", "k_lgK": "lg $K$ = {v}",
        "l_Ts": "Temperatur T*", "k_Ts": "$T^*$ = {v} K",
        "l_dGT": "ΔrG bei der gewählten Temperatur", "k_dGT": "$\\Delta_\\mathrm{r}G$({T} K) = {v} kJ/mol",
        "l_teq": "Nullstelle im Cp-Modell", "k_teq": "$\\Delta_\\mathrm{r}G = 0$ bei {v} K",
        "h_teq": "Temperatur, bei der ΔrG mit Cp(T) null wird",
        "n_teq": "Gepunktet: $\\Delta_\\mathrm{r}G(T) = 0$ im $C_p$-Modell.",
        "l_eqv": "Werte an den Punkten", "h_eqv": "V und pH neben jedem Äquivalenzpunkt",
        "l_Veq": "Äquivalenzvolumen und pH", "k_Veq": "$V_\\mathrm{eq}${k} = {V} mL (pH {pH})",
        "l_ind": "Umschlagbereich", "h_ind": "Der am besten geeignete Indikator je Äquivalenzpunkt",
        "k_ind": "{name}: pH {lo}–{hi}", "l_err": "Titrierfehler", "k_err": "Titrierfehler {name}: {v} %",
        "n_ind": "Farbig hinterlegt: Umschlagbereich des am besten geeigneten Indikators.", "p_ind": "Indikatorwahl",
        "l_t12": "Halbwertszeiten als Linien", "n_t12": "Senkrecht gestrichelt: Halbwertszeiten in der Farbe des Nuklids.",
        "l_kt": "Halbwertszeiten", "k_t12": "$T_{1/2}$({n}) = {v}",
        "l_gg": "Art des Gleichgewichts", "k_gg": "{txt}, $T_{1/2}$-Verhältnis {r}",
        "l_pka": "pKa des Liganden als Linien", "k_pka": "p$K_\\mathrm{a}$ = {v}",
        "n_pka": "Gepunktet: p$K_\\mathrm{a}$-Werte des Liganden.",
        "l_beta": "Stabilitätskonstanten lg β", "k_beta": "lg $\\beta_{n}$ = {v}",
        "l_mhl": "lg K von MHL", "k_mhl": "lg $K$(MHL) = {v}",
        "l_conc": "Konzentrationen", "k_cM": "$c_\\mathrm{M}$ = {v} mol/L", "k_cL": "$c_\\mathrm{L}$ = {v} mol/L",
        "l_res": "Rest der Massenbilanz", "k_res": "Grösster Massenbilanz-Rest: {v}",
        "l_Ea": "Aktivierungsenergie", "k_Ea": "$E_\\mathrm{a}$ = ({v} ± {u}) kJ/mol",
        "l_A": "Präexponentieller Faktor", "k_A": "$A$ = {v}{unit}",
        "l_H": "Aktivierungsenthalpie", "k_H": "ΔH‡ = ({v} ± {u}) kJ/mol",
        "l_S": "Aktivierungsentropie", "k_S": "ΔS‡ = ({v} ± {u}) J/(mol·K)",
        "l_r2": "Bestimmtheitsmass R²", "k_r2": "R² = {v} (n = {n})", "k_r2l": "R² (linearisiert) = {v} (n = {n})",
        "l_k": "Geschwindigkeitskonstante", "k_k": "$k$ = ({v} ± {u}){unit}",
        "l_c0": "Anfangskonzentration", "k_c0": "$c_0$ = {v}",
        "l_th": "Halbwertszeit", "k_th": "$t_{1/2}$ = {v}",
        "l_rms": "Restabweichung", "k_rms": "Restabweichung in $c$: {v}",
        "l_thm": "Halbwertszeit markieren", "c_thm": "markierter Halbwertszeit",
        "n_thm": "Senkrecht gestrichelt: Halbwertszeit $t_{1/2}$.",
        "l_ord": "Ordnung {o}", "h_ord": "Mit k und c₀ aus der Anpassung dieser Ordnung",
        "c_ord": "gestricheltem Gesetz der Ordnung {o}", "k_ord": "Ordnung {o} (Restabw. {v})", "k_best": "Ordnung {o} (beste)",
        "p_cmp": "Modellvergleich", "pn_rms": "Restabweichung je Ordnung",
        "pc_rms": "Restabweichung in $c$ je Reaktionsordnung; die kleinste bestimmt die gewählte Ordnung.",
        "ax_ord": "Reaktionsordnung", "ax_rms": "Restabweichung in $c$",
        "l_tbm": "Maximum von B als Linie", "n_tbm": "Senkrecht gepunktet: Zeitpunkt des Maximums von B.",
        "l_tb": "Zeit des Maximums von B", "k_tb": "$t(\\mathrm{B}_\\mathrm{max})$ = {v}",
        "l_par": "Parameter", "l_K": "Gleichgewichtskonstante K", "k_K": "$K$ = {v}",
        "l_dev": "RK4-Kontrolle", "k_dev": "RK4-Kontrolle: grösste Abweichung {v}",
    },
    "en": {
        "g_curves": "Curves", "g_keys": "Key figures in the legend", "g_marks": "Marks and lines",
        "g_eq": "Equivalence points", "g_ind": "Indicator", "g_nuc": "Nuclides", "g_sp": "Species", "g_fit": "Fit",
        "g_ord": "Other reaction orders",
        "l_dH": "Enthalpy of reaction", "k_dH": "$\\Delta_\\mathrm{r}H^\\circ$ = {v} kJ/mol",
        "l_dS": "Entropy of reaction", "k_dS": "$\\Delta_\\mathrm{r}S^\\circ$ = {v} J/(mol·K)",
        "l_dG": "Gibbs energy of reaction at 298 K", "k_dG": "$\\Delta_\\mathrm{r}G^\\circ$ = {v} kJ/mol",
        "l_lgK": "lg K at 298 K", "k_lgK": "lg $K$ = {v}",
        "l_Ts": "Temperature T*", "k_Ts": "$T^*$ = {v} K",
        "l_dGT": "ΔrG at the chosen temperature", "k_dGT": "$\\Delta_\\mathrm{r}G$({T} K) = {v} kJ/mol",
        "l_teq": "Zero in the Cp model", "k_teq": "$\\Delta_\\mathrm{r}G = 0$ at {v} K",
        "h_teq": "Temperature at which ΔrG with Cp(T) becomes zero",
        "n_teq": "Dotted: $\\Delta_\\mathrm{r}G(T) = 0$ in the $C_p$ model.",
        "l_eqv": "Values at the points", "h_eqv": "V and pH next to each equivalence point",
        "l_Veq": "Equivalence volume and pH", "k_Veq": "$V_\\mathrm{eq}${k} = {V} mL (pH {pH})",
        "l_ind": "Transition range", "h_ind": "The best suited indicator for each equivalence point",
        "k_ind": "{name}: pH {lo}–{hi}", "l_err": "Titration error", "k_err": "Titration error {name}: {v} %",
        "n_ind": "Shaded: transition range of the best suited indicator.", "p_ind": "Choosing an indicator",
        "l_t12": "Half-lives as lines", "n_t12": "Vertical dashed lines: half-lives in the colour of the nuclide.",
        "l_kt": "Half-lives", "k_t12": "$T_{1/2}$({n}) = {v}",
        "l_gg": "Type of equilibrium", "k_gg": "{txt}, $T_{1/2}$ ratio {r}",
        "l_pka": "pKa of the ligand as lines", "k_pka": "p$K_\\mathrm{a}$ = {v}",
        "n_pka": "Dotted: p$K_\\mathrm{a}$ values of the ligand.",
        "l_beta": "Stability constants lg β", "k_beta": "lg $\\beta_{n}$ = {v}",
        "l_mhl": "lg K of MHL", "k_mhl": "lg $K$(MHL) = {v}",
        "l_conc": "Concentrations", "k_cM": "$c_\\mathrm{M}$ = {v} mol/L", "k_cL": "$c_\\mathrm{L}$ = {v} mol/L",
        "l_res": "Mass-balance residual", "k_res": "Largest mass-balance residual: {v}",
        "l_Ea": "Activation energy", "k_Ea": "$E_\\mathrm{a}$ = ({v} ± {u}) kJ/mol",
        "l_A": "Pre-exponential factor", "k_A": "$A$ = {v}{unit}",
        "l_H": "Enthalpy of activation", "k_H": "ΔH‡ = ({v} ± {u}) kJ/mol",
        "l_S": "Entropy of activation", "k_S": "ΔS‡ = ({v} ± {u}) J/(mol·K)",
        "l_r2": "Coefficient of determination R²", "k_r2": "R² = {v} (n = {n})", "k_r2l": "R² (linearised) = {v} (n = {n})",
        "l_k": "Rate constant", "k_k": "$k$ = ({v} ± {u}){unit}",
        "l_c0": "Initial concentration", "k_c0": "$c_0$ = {v}",
        "l_th": "Half-life", "k_th": "$t_{1/2}$ = {v}",
        "l_rms": "Residual", "k_rms": "Residual in $c$: {v}",
        "l_thm": "Mark the half-life", "c_thm": "the marked half-life",
        "n_thm": "Vertical dashed line: half-life $t_{1/2}$.",
        "l_ord": "Order {o}", "h_ord": "With k and c₀ from the fit of this order",
        "c_ord": "the dashed order-{o} law", "k_ord": "Order {o} (residual {v})", "k_best": "Order {o} (best)",
        "p_cmp": "Model comparison", "pn_rms": "Residual per order",
        "pc_rms": "Residual in $c$ per reaction order; the smallest decides the chosen order.",
        "ax_ord": "Reaction order", "ax_rms": "Residual in $c$",
        "l_tbm": "Maximum of B as a line", "n_tbm": "Vertical dotted line: time of the maximum of B.",
        "l_tb": "Time of the maximum of B", "k_tb": "$t(\\mathrm{B}_\\mathrm{max})$ = {v}",
        "l_par": "Parameters", "l_K": "Equilibrium constant K", "k_K": "$K$ = {v}",
        "l_dev": "RK4 check", "k_dev": "RK4 check: largest deviation {v}",
    },
}
_BANDS = ["#b45309", "#15803d", "#be123c", "#1d4ed8"]
_SUP_OUT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
_SUB_OUT = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def _on(show, pid: str) -> bool:
    """Eine Ebene, die erst auf Wunsch gezeichnet wird. Ohne Wahl (show=None) bleibt die Abbildung, wie sie war."""
    return show is not None and pid in show


def _num(s) -> str:
    """Zahl für eine Legendenzeile, mit echtem Minuszeichen."""
    return str(s).replace("-", "−")


def _nv(v, digits: int, lang: str) -> str:
    return _num(nplain(v, digits, lang))


def _rows_legend(ax, **kw) -> None:
    """Legende, sobald gewählte Zeilen dazukommen: mit halbdeckendem Grund, damit sie über den Kurven lesbar bleibt.
    Viele Zeilen stehen unter den Achsen (nicht bei zwei Achsen übereinander: dort liegen die Residuen)."""
    if len(ax.get_legend_handles_labels()[0]) > 6 and len(ax.figure.axes) == 1:
        from matplotlib.transforms import ScaledTranslation
        below = ax.transAxes + ScaledTranslation(0, -32 / 72, ax.figure.dpi_scale_trans)     # unter der Achsenbeschriftung
        kw = {**kw, "loc": "upper center", "bbox_to_anchor": (0.5, 0), "bbox_transform": below, "ncol": 2}
    ax.legend(fontsize=8, frameon=True, framealpha=0.88, edgecolor="none", **kw)


def _key_parts(rows, group: str) -> list:
    """Kennzahlen (id, Name, Legendentext) als Teile, die aus sind, bis man sie wählt; eine id kann mehrere Zeilen haben."""
    out, seen = [], set()
    for pid, label, _ in rows:
        if pid not in seen:
            seen.add(pid)
            out.append({"id": pid, "label": label, "group": group, "off": True})
    return out


def _key_rows(ax, rows, show) -> bool:
    """Die gewählten Kennzahlen als Zeilen der Legende, nach allem anderen gezeichnet. True, wenn eine dazukam."""
    drawn = False
    for pid, _, text in rows:
        if _on(show, pid):
            labstyle.layer(ax.plot([], [], " ", label=text), pid)
            drawn = True
    return drawn


# IN-11: die Punkte hinter jeder Abbildung als Datensatz "<Abbildung>-daten" (CSV-Export, Diagramme). Achsentitel und
# Beschreibung sind LaTeX; Textspalten stehen zuletzt und ohne Achsentitel.
def _dcell(v):
    """Eine Zahl für die CSV; fehlend oder nicht endlich bleibt die Zelle leer."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f + 0.0 if math.isfinite(f) else None              # + 0.0: no "-0" in the CSV


def _long(curves) -> list:
    """Kurven verschiedener Länge im Langformat: [(Name, [(x, y), ...])] -> Zeilen [x, y, Name]."""
    return [[_dcell(p[0]), _dcell(p[1]), str(name)] for name, pts in curves for p in pts or []]


def _fig_data(b, fid: str, lang: str, de: str, en: str, header, rows, labels, plot) -> None:
    b.add_data_csv(f"{fid}-daten", header, rows, en if lang == "en" else de, labels=labels, plot=plot)


def _col(s, i: int, used: set) -> str:
    """Spaltenname aus einem Stoff- oder Kernnamen (nur Buchstaben und Ziffern, eindeutig)."""
    c = re.sub(r"[^A-Za-z0-9]", "", str(s)) or str(i)
    if c in used:
        c = f"{c}_{i}"
    used.add(c)
    return c


def _dgt_data(b, lang, th) -> None:
    """Abbildung dg-t: ΔrG(T) mit konstanten ΔrH°, ΔrS° und, wenn gezeichnet, mit Cp(T); gemeinsame Temperaturspalte."""
    de = lang != "en"
    const = {round(float(t), 6): g for t, g in th["curve"]}
    cp = {round(float(t), 6): g for t, g in th.get("curve_cp") or []}
    head = ["T_K", "dG_kJ_mol"] + (["dG_cp_kJ_mol"] if cp else [])
    rows = [[t, _dcell(const.get(t))] + ([_dcell(cp.get(t))] if cp else []) for t in sorted(set(const) | set(cp))]
    labels = {"T_K": "$T$ [K]",
              "dG_kJ_mol": (r"$\Delta_\mathrm{r}G$, $\Delta_\mathrm{r}H^\circ$ und $\Delta_\mathrm{r}S^\circ$ konstant [kJ/mol]" if de else
                            r"$\Delta_\mathrm{r}G$, $\Delta_\mathrm{r}H^\circ$ and $\Delta_\mathrm{r}S^\circ$ constant [kJ/mol]")}
    if cp:
        labels["dG_cp_kJ_mol"] = r"$\Delta_\mathrm{r}G$ mit $C_p(T)$ [kJ/mol]" if de else r"$\Delta_\mathrm{r}G$ with $C_p(T)$ [kJ/mol]"
    _fig_data(b, "dg-t", lang,
              "Freie Reaktionsenthalpie über der Temperatur mit konstanten $\\Delta_\\mathrm{r}H^\\circ$ und $\\Delta_\\mathrm{r}S^\\circ$"
              + (" und mit $C_p(T)$ (leere Zelle: dort nicht berechnet)." if cp else "."),
              "Gibbs energy of reaction over temperature with constant $\\Delta_\\mathrm{r}H^\\circ$ and $\\Delta_\\mathrm{r}S^\\circ$"
              + (" and with $C_p(T)$ (empty cell: not calculated there)." if cp else "."),
              head, rows, labels, {"x": "T_K", "y": "dG_cp_kJ_mol" if cp else "dG_kJ_mol"})


def _dgt_rows(F, lang, th, ct) -> list:
    """Kennzahlen der Abbildung ΔrG(T): nur, was die Thermochemie berechnet hat."""
    rows = [("k.dH", F["l_dH"], _fill(F["k_dH"], v=_num(_fxp(th["dH"], 2, lang)))),
            ("k.dS", F["l_dS"], _fill(F["k_dS"], v=_num(_fxp(th["dS"], 2, lang))))]
    if th.get("dG") is not None:
        rows.append(("k.dG", F["l_dG"], _fill(F["k_dG"], v=_num(_fxp(th["dG"], 2, lang)))))
    if th.get("lgK") is not None:
        rows.append(("k.lgK", F["l_lgK"], _fill(F["k_lgK"], v=_num(_fxp(th["lgK"], 2, lang)))))
    if th.get("T_star") is not None:
        rows.append(("k.Ts", F["l_Ts"], _fill(F["k_Ts"], v=_num(_fxp(th["T_star"], 1, lang)))))
    if th.get("approx_T"):
        g = ct["dG_T"] if ct else th.get("dG_T")
        if g is not None:
            rows.append(("k.dGT", F["l_dGT"], _fill(F["k_dGT"], T=_fxp(th["T"], 1, lang), v=_num(_fxp(g, 2, lang)))))
    return rows


def _dgt_figure(L, F, lang, th, ct, rows, teq):
    """Abbildung ΔrG(T) als Funktion (labcompose)."""
    def draw(show=None, options=None):
        labstyle.use_agg()
        import matplotlib.pyplot as plt
        dH, dS = th["dH"], th["dS"]
        xs = [p[0] for p in th["curve"]]
        ys = [p[1] for p in th["curve"]]
        fig, ax = plt.subplots(figsize=(6.0, 3.2))
        cpc = th.get("curve_cp")
        if cpc:
            _part(ax.plot(xs, ys, color="#6d28d9", lw=1.4, ls="--", label=L["lg_c"]), "konstant")
            _part(ax.plot([p[0] for p in cpc], [p[1] for p in cpc], color="#0e7490", lw=1.8, label=L["lg_cp"]), "cp")
            ax.legend(fontsize=8, frameon=False)
        else:
            ax.plot(xs, ys, color="#6d28d9", lw=1.8)
        ax.axhline(0, color="0.2", lw=0.8)
        ax.plot([298.15], [dH - 298.15 * dS / 1000], "o", color="#6d28d9", ms=4)
        ax.annotate("298 K", (298.15, dH - 298.15 * dS / 1000), textcoords="offset points", xytext=(5, 5), fontsize=8)
        ts = th.get("T_star")
        if ts and xs[0] <= ts <= xs[-1]:
            ax.axvline(ts, color="#0e7490", ls="--", lw=1)
            ax.annotate(f"T* = {_fxp(ts, 1, lang)} K", (ts, ax.get_ylim()[1]), textcoords="offset points",
                        xytext=(4, -12), fontsize=8, color="#0e7490")
        if th.get("approx_T") and xs[0] <= th["T"] <= xs[-1]:
            ax.plot([th["T"]], [ct["dG_T"] if ct else th["dG_T"]], "s", color="#0e7490", ms=4)
        ax.set_xlabel(L["ax_T"])
        ax.set_ylabel(L["ax_G"])
        ax.grid(alpha=0.3)
        if lang == "de":
            ax.ticklabel_format(useLocale=False)
            from matplotlib.ticker import FuncFormatter
            ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",").replace("-", "−")))
            ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",")))
        extra = False
        if teq is not None and _on(show, "teq"):
            labstyle.layer(ax.axvline(teq, color="#b45309", ls=":", lw=1.2,
                                      label=_fill(F["k_teq"], v=_fxp(teq, 1, lang))), "teq")
            extra = True
        if _key_rows(ax, rows, show) or extra:
            _rows_legend(ax)
        fig.tight_layout()
        return fig
    return draw


def _thermo(b, L, lang, eqr, th, steps, tables, cite, vals):
    rows = [r for r in th["rows"] if "error" not in r]
    sp_tex = {r["i"]: C.parse_species(r["text"]).latex() for r in rows}
    coef = eqr["coefs"]

    def nu_tex(r, paren=False):
        s = _frac_tex(coef[r["i"]])
        if r["nu"] < 0:
            return f"(-{s})" if paren else f"-{s}"
        return s

    def cites_of(keys):
        return ",".join(cite(k) for k in keys if k in REFS)

    all_keys = list(dict.fromkeys(k for r in rows for k in r.get("refs") or []))
    parts = [_cite_end(L["th_intro"], cites_of(all_keys)) if all_keys else L["th_intro"]]
    if th.get("error"):
        miss = ", ".join(m["species"] for m in th.get("missing") or [])
        parts.append(tex_escape(f"{L['missing']}: {miss}."))
    if tables:
        trows = []
        for r in th["rows"]:
            if "error" in r:
                continue
            ph = r["ph"] + (f", {r['aqs']}" if r.get("aqs") else "")
            g = (_m(_fx(r["G"], 2, lang)) + (r"\,*" if r.get("Gcalc") else "")) if r.get("G") is not None else "--"
            trows.append([_m(sp_tex[r["i"]]), _m(nu_tex(r)), tex_escape(ph),
                          _m(_fx(r["H"], 2, lang)) if r.get("H") is not None else "--", g,
                          _m(_fx(r["S"], 2, lang)) if r.get("S") is not None else "--",
                          _m(_fx(r["Cp"], 2, lang)) if r.get("Cp") is not None else "--",
                          r"\cite{%s}" % cites_of(r.get("refs") or []) if r.get("refs") else tex_escape(r.get("src", ""))])
        b.add_table("thermochemie", booktabs([L["h_sp"], L["h_nu"], L["h_ph"], L["h_H"], L["h_G"], L["h_S"], L["h_Cp"], L["h_src"]],
                                             trows, "llcrrrrl", small=True, escape_header=False), L["th_cap"],
                    cites=[cites_of(all_keys)] if all_keys else None, steps=[])
    if th.get("error"):
        b.add_text("thermochemie", "\n\n".join(parts) + "\n", L["th"], steps=[])
        return
    dH, dS, dG = th.get("dH"), th.get("dS"), th.get("dG")
    if steps and dH is not None:
        terms = " + ".join(f"{nu_tex(r, True)} \\cdot ({_fx(r['H'], 2, lang)})" if r["H"] < 0 else
                           f"{nu_tex(r, True)} \\cdot {_fx(r['H'], 2, lang)}" for r in rows)
        parts.append(r"\[ \Delta_\mathrm{r}H^\circ = \sum_i \nu_i\,\Delta_\mathrm{f}H^\circ_i = %s = %s\ \mathrm{kJ\,mol^{-1}} \]"
                     % (terms, _fx(dH, 2, lang)))
    if steps and dS is not None:
        terms = " + ".join(f"{nu_tex(r, True)} \\cdot {_fx(r['S'], 2, lang)}" for r in rows)
        parts.append(r"\[ \Delta_\mathrm{r}S^\circ = \sum_i \nu_i\,S^\circ_i = %s = %s\ \mathrm{J\,mol^{-1}\,K^{-1}} \]"
                     % (terms, _fx(dS, 2, lang)))
    if dG is not None:
        if steps and th.get("dG_HS") is not None:
            parts.append(r"\[ \Delta_\mathrm{r}G^\circ = \Delta_\mathrm{r}H^\circ - T^\circ\,\Delta_\mathrm{r}S^\circ = %s - 298{,}15 \cdot (%s) = %s\ \mathrm{kJ\,mol^{-1}} \]"
                         .replace("{,}", "{,}" if lang == "de" else ".")
                         % (_fx(dH, 2, lang), _fx(dS / 1000, 5, lang), _fx(dG, 2, lang)))
        else:
            parts.append(r"\[ \Delta_\mathrm{r}G^\circ = %s\ \mathrm{kJ\,mol^{-1}} \]" % _fx(dG, 2, lang))
        kt, _ = _ktex(th["lgK"], lang)
        parts.append(r"\[ K = \exp\!\left(-\frac{\Delta_\mathrm{r}G^\circ}{R\,T^\circ}\right) = %s, \qquad \lg K = %s \]"
                     % (kt, _fx(th["lgK"], 2, lang)))
        if dH is not None and dS is not None:
            sent = (L["exo"] if dH < 0 else L["endo"]) + " " + (L["exg"] if dG < 0 else L["eng"]) + "; "
            sent += _case_tex(dH, dS, lang) + "."
        else:                                  # nur über Delta_f G bekannt: kein Satz zu Enthalpie und Entropie
            sent = L["only_exg"] if dG < 0 else L["only_eng"]
        parts.append(_cite_end(sent, cite("atkins")))
    if th.get("T_star") is not None:
        parts.append(_fill(L["tstar"], T=_fx(th["T_star"], 1, lang)))
    if th.get("lgKc") is not None:
        dn = th["dn_gas"]
        parts.append(_fill(L["kc"], dn=_fx(dn, 0 if float(dn).is_integer() else 2, lang), Kc=_ktex(th["lgKc"], lang)[0]))
    be = th.get("bond_estimate")
    if be and dH is not None:                                             # ER-X01
        s = (r"Schätzung aus mittleren Bindungsenthalpien (alle Stoffe gasförmig): $\Delta_\mathrm{r}H \approx %s$\,kJ/mol "
             r"gegenüber dem Tabellenwert $%s$\,kJ/mol" if lang != "en" else
             r"Estimate from mean bond enthalpies (all species gaseous): $\Delta_\mathrm{r}H \approx %s$\,kJ/mol "
             r"compared with the tabulated $%s$\,kJ/mol") % (_fx(be["dH_est"], 0, lang), _fx(dH, 2, lang))
        parts.append(_cite_end(s + ".", cites_of(be.get("refs") or [])))
    ct = th.get("cpT") if th.get("cpT") and not th["cpT"].get("error") else None
    if ct and ct.get("model") in ("cp", "cp298"):
        mod = L["m_" + ct["model"]]
        ck = [k for k in ct.get("refs") or [] if k in ("burcat2018", "mcbride2002")]
        parts.append(_cite_end(_fill(L["cpt"], T=_fx(ct["T"], 2, lang), model=mod, H=_fx(ct["dH_T"], 2, lang),
                                     S=_fx(ct["dS_T"], 2, lang), G=_fx(ct["dG_T"], 2, lang),
                                     lgK=_fx(ct["lgK_T"], 2, lang), lgKc=_fx(ct["const"]["lgK_T"], 2, lang)),
                               cites_of(ck)))
        if ct.get("T_eq") is not None:
            parts.append(_fill(L["teq"], T=_fx(ct["T_eq"], 1, lang)))
        for n_ in ct.get("notes") or []:
            if n_ not in (th.get("notes") or []):
                parts.append(r"\textit{%s}" % tex_escape(n_))
        vals.append(("dG-T", L["v_dGT"], _m(_fx(ct["dG_T"], 2, lang) + r"\,\mathrm{kJ\,mol^{-1}}"),
                     _fxp(ct["dG_T"], 2, lang) + " kJ/mol"))
        vals.append(("lgK-T", L["v_lgKT"], _m(_fx(ct["lgK_T"], 2, lang)), _fxp(ct["lgK_T"], 2, lang)))
    elif th.get("approx_T") and th.get("dG_T") is not None:
        parts.append(_fill(L["approx"], T=_fx(th["T"], 2, lang), G=_fx(th["dG_T"], 2, lang), lgK=_fx(th["lgK_T"], 2, lang)))
    parts.append(L["rate"])
    if any(r.get("Gcalc") for r in rows):
        parts.append(L["th_gcalc"])
    notes = [f"{r['species']}: {r['phase_note']}" for r in rows if r.get("phase_note")] + list(th.get("notes") or [])
    notes += [f"{r['species']}: {r['fix']}" for r in rows if r.get("fix")]
    for n_ in dict.fromkeys(srv_en(x, lang) for x in notes):
        parts.append(r"\textit{%s}" % tex_escape(n_))
    ht = th.get("heat") or {}
    if ht.get("Q_kJ") is not None and eqr.get("stoich"):
        parts.append(_fill(L["heat"], xi=ntex(eqr["stoich"]["extent"], 4, lang), Q=_fx(ht["Q_kJ"], 2, lang)))
        vals.append(("Q-r", L["v_Q"], _m(_fx(ht["Q_kJ"], 2, lang) + r"\,\mathrm{kJ}"), _fxp(ht["Q_kJ"], 2, lang) + " kJ"))
    if ht.get("combustion") and ht.get("per_reactant"):
        p = ht["per_reactant"][0]
        lab = L["hs"] if ht.get("water_phase") == "l" else L["hi"] if ht.get("water_phase") == "g" else L["hc"]
        parts.append(_fill(L["hv"], lab=lab, f=_m(sp_tex.get(p["i"], tex_escape(p["species"]))), v=_fx(-p["per_kg"] / 1000, 2, lang)))
        vals.append(("hv", L["v_hv"], _m(_fx(-p["per_kg"] / 1000, 2, lang) + r"\,\mathrm{MJ\,kg^{-1}}"),
                     _fxp(-p["per_kg"] / 1000, 2, lang) + " MJ/kg"))
    b.add_text("thermochemie", "\n\n".join(parts) + "\n", L["th"], steps=[])
    # Werte für \labval
    if dH is not None:
        vals.append(("dH-r", L["v_dH"], _m(_fx(dH, 2, lang) + r"\,\mathrm{kJ\,mol^{-1}}"), _fxp(dH, 2, lang) + " kJ/mol"))
    if dS is not None:
        vals.append(("dS-r", L["v_dS"], _m(_fx(dS, 2, lang) + r"\,\mathrm{J\,mol^{-1}\,K^{-1}}"), _fxp(dS, 2, lang) + " J/(mol·K)"))
    if dG is not None:
        vals.append(("dG-r", L["v_dG"], _m(_fx(dG, 2, lang) + r"\,\mathrm{kJ\,mol^{-1}}"), _fxp(dG, 2, lang) + " kJ/mol"))
        kt, kp = _ktex(th["lgK"], lang)
        vals.append(("K-298", L["v_K"], _m(kt), kp))
        vals.append(("lgK-298", L["v_lgK"], _m(_fx(th["lgK"], 2, lang)), _fxp(th["lgK"], 2, lang)))
    if th.get("T_star") is not None:
        vals.append(("T-star", L["v_Ts"], _m(_fx(th["T_star"], 1, lang) + r"\,\mathrm{K}"), _fxp(th["T_star"], 1, lang) + " K"))
    # Abbildung ΔrG(T)
    if th.get("curve") and dH is not None and dS is not None:
        F = CF["en" if lang == "en" else "de"]
        cpc = th.get("curve_cp")
        cmod = th.get("curve_cp_model")
        xs = [p[0] for p in th["curve"]]
        teq = ct.get("T_eq") if ct and ct.get("model") in ("cp", "cp298") else None
        if teq is not None and not xs[0] <= teq <= xs[-1]:
            teq = None                                  # liegt nicht im gezeichneten Bereich
        key_rows = _dgt_rows(F, lang, th, ct)
        extra = [{"id": "teq", "label": F["l_teq"], "group": F["g_marks"], "off": True, "hint": F["h_teq"],
                  "note": F["n_teq"]}] if teq is not None else []
        extra += _key_parts(key_rows, F["g_keys"])
        draw = _dgt_figure(L, F, lang, th, ct, key_rows, teq)
        if cpc and cmod in ("cp", "cp298"):             # die Cp-Kurve bringt ihre Quellen mit
            pk = ["burcat2018", "mcbride2002"] if cmod == "cp" else []
            b.add_figure(draw, "dg-t", L["fig_cp"], cites=[cites_of(all_keys)] if all_keys else None, parts_lead=":",
                         parts=[{"id": "cp", "label": L["lg_cp"], "group": F["g_curves"],
                                 "caption": _fill(L["fig_cp_solid"], model=L["m_" + cmod]),
                                 "cites": [cites_of([k for k in pk if k not in all_keys])] if pk else []},
                                {"id": "konstant", "label": L["lg_c"], "group": F["g_curves"],
                                 "caption": L["fig_cp_dash"]}, *extra], steps=[])
        else:
            b.add_figure(draw, "dg-t", L["fig"], cites=[cites_of(all_keys)] if all_keys else None, parts=extra, steps=[])
        _dgt_data(b, lang, th)


# ----------------------------------------------------------------------------- Redox, pH, Titration (Phase 5)
T["de"].update({
    "rx": "Redoxreaktion", "rx_ox": "Die Oxidationszahlen folgen der IUPAC-Definition (Bindungselektronen zum "
    "elektronegativeren Partner; Elektronegativität nach Pauling)",
    "rx_cap": "Oxidationszahlen der Stoffe; bei bekannter Struktur je Atom, sonst Mittelwert aus der Formel.",
    "h_ox": "Oxidationszahlen", "rx_chg": "Oxidiert wird {ox}, reduziert {red}; übertragen werden $n = {n}$ Elektronen je Formelumsatz.",
    "rx_none": "Die Oxidationszahlen ändern sich nicht: keine Redoxreaktion.",
    "ionic": "Ionengleichung (gelöste Salze, starke Säuren und Basen als Ionen, Zuschauerionen {sp} gekürzt):",
    "ionic0": "Ionengleichung (gelöste Salze, starke Säuren und Basen als Ionen):",
    "halves": "Halbreaktionen (Ausgleich mit Elektronen, H$^+$ bzw. OH$^-$ und Wasser):", "anode": "Oxidation (Anode)",
    "cathode": "Reduktion (Kathode)",
    "e0": "Die Standardpotenziale folgen aus den Freien Bildungsenthalpien, $E^\\circ = -\\Delta_\\mathrm{r}G^\\circ/(nF)$, "
          "gegen die Standardwasserstoffelektrode ($\\Delta_\\mathrm{f}G^\\circ(\\mathrm{H^+, aq}) = 0$, "
          "$\\Delta_\\mathrm{f}G^\\circ(\\mathrm{e^-}) = 0$)",
    "e0_dg": "Aus $\\Delta_\\mathrm{r}G^\\circ$ der Gleichung wie geschrieben (Phasen wie in der Thermochemie) folgt "
             "$E^\\circ = {E}$\\,V.",
    "spont": "Die Reaktion läuft unter Standardbedingungen freiwillig ab.", "nspont": "Die Reaktion läuft unter Standardbedingungen nicht freiwillig ab.",
    "nernst": "Nernst-Gleichung mit den eingegebenen Aktivitäten bei $T = {T}$\\,K:",
    "faraday": "Faraday-Gesetz (Stromausbeute $\\eta = {eta}$\\,\\%): $Q = {Q}$\\,C, $n(\\mathrm{e^-}) = Q/F = {ne}$\\,mol, "
               "$\\xi = \\eta\\, n(\\mathrm{e^-})/n = {xi}$\\,mol.",
    "fa_yield": "Ausbeute der Elektrolyse für {sp}: gemessen {m}\\,g, theoretisch (bei $\\eta = 100$\\,\\%) {m0}\\,g, "
                "also {y}\\,\\%.",
    "half_e": "Standardpotenzial des Redoxpaars {c} (als Reduktion):",
    "v_E0": "Standard-Zellspannung $E^\\circ$", "v_ne": "Übertragene Elektronen $n$", "v_E": "Zellspannung nach Nernst $E$",
    "v_Eh": "Standardpotenzial $E^\\circ$ {c}", "v_Yel": "Ausbeute der Elektrolyse",
    "ph": "pH-Wert", "ph_text": "Für die Lösung {mix} ergibt die Protonenbilanz (Ladungs- und Massenbilanz, Konzentrationen statt "
    "Aktivitäten) bei {tc}\\,\\textdegree C $\\mathrm{pH} = {val}$; $\\mathrm{p}K_\\mathrm{w} = {pkw}$, neutral wäre "
    "$\\mathrm{pH} = {neu}$",
    "ph_cap": "Speziesverteilung; A = vollständig deprotonierte Form; p$K_\\mathrm{a}$ bei 25\\,\\textdegree C.",
    "h_form": "Form", "h_alpha": "Anteil", "h_c": "$c$ in mol/L", "h_sys": "System", "v_pH": "pH der Lösung",
    "ti": "Titration", "ti_text": "Titration von {V0}\\,mL der Lösung {mix} mit {t} ($c = {c}$\\,mol/L) bei {tc}\\,\\textdegree C "
    "($\\mathrm{p}K_\\mathrm{w} = {pkw}$); Verdünnung "
    "berücksichtigt, ideal verdünnt.", "ti_eq": "Äquivalenzpunkt{pl} (grösste Steigung): {pts}.",
    "rx_half": "{kind}: {chg}; $n = {n}$ Elektronen.",
    "ti_fig": "Berechnete Titrationskurve{parts}.", "ti_lead": "; gestrichelt", "ti_eq_part": "die Äquivalenzpunkte", "ax_V": "$V$({t}) in mL",
    "v_Veq": "Äquivalenzvolumen {k}",
    "ind_eq": "Geeigneter Indikator am Äquivalenzpunkt{k}: {items}.",
    "ind_item": "{ind} (Umschlag {lo}--{hi}, {ca} nach {cb}; Titrierfehler ${err}$\\,\\%)",
    "ind_note": "Titrierfehler = Volumen bei der Mitte des Umschlagbereichs minus Äquivalenzvolumen, bezogen auf das "
                "Äquivalenzvolumen",
})
T["en"].update({
    "rx": "Redox reaction", "rx_ox": "Oxidation numbers follow the IUPAC definition (bonding electrons to the more "
    "electronegative partner; Pauling electronegativity)",
    "rx_cap": "Oxidation numbers of the species; per atom where the structure is known, otherwise mean from the formula.",
    "h_ox": "Oxidation numbers", "rx_chg": "{ox} is oxidised, {red} reduced; $n = {n}$ electrons are transferred per formula conversion.",
    "rx_none": "No oxidation number changes: not a redox reaction.",
    "ionic": "Net ionic equation (dissolved salts, strong acids and bases as ions, spectator ions {sp} cancelled):",
    "ionic0": "Net ionic equation (dissolved salts, strong acids and bases as ions):",
    "halves": "Half-reactions (balanced with electrons, H$^+$ or OH$^-$ and water):", "anode": "Oxidation (anode)",
    "cathode": "Reduction (cathode)",
    "e0": "Standard potentials follow from the Gibbs energies of formation, $E^\\circ = -\\Delta_\\mathrm{r}G^\\circ/(nF)$, "
          "versus the standard hydrogen electrode ($\\Delta_\\mathrm{f}G^\\circ(\\mathrm{H^+, aq}) = 0$, "
          "$\\Delta_\\mathrm{f}G^\\circ(\\mathrm{e^-}) = 0$)",
    "e0_dg": "From $\\Delta_\\mathrm{r}G^\\circ$ of the equation as written (phases as in the thermochemistry), "
             "$E^\\circ = {E}$\\,V.",
    "spont": "The reaction is spontaneous under standard conditions.", "nspont": "The reaction is not spontaneous under standard conditions.",
    "nernst": "Nernst equation with the given activities at $T = {T}$\\,K:",
    "faraday": "Faraday's law (current efficiency $\\eta = {eta}$\\,\\%): $Q = {Q}$\\,C, $n(\\mathrm{e^-}) = Q/F = {ne}$\\,mol, "
               "$\\xi = \\eta\\, n(\\mathrm{e^-})/n = {xi}$\\,mol.",
    "fa_yield": "Electrolysis yield for {sp}: measured {m}\\,g, theoretical (at $\\eta = 100$\\,\\%) {m0}\\,g, "
                "i.e. {y}\\,\\%.",
    "half_e": "Standard potential of the couple {c} (as reduction):",
    "v_E0": "Standard cell potential $E^\\circ$", "v_ne": "Electrons transferred $n$", "v_E": "Cell potential (Nernst) $E$",
    "v_Eh": "Standard potential $E^\\circ$ {c}", "v_Yel": "Electrolysis yield",
    "ph": "pH", "ph_text": "For the solution {mix} the proton balance (charge and mass balance, concentrations instead of "
    "activities) at {tc}\\,\\textdegree C gives $\\mathrm{pH} = {val}$; $\\mathrm{p}K_\\mathrm{w} = {pkw}$, neutral "
    "would be $\\mathrm{pH} = {neu}$",
    "ph_cap": "Species distribution; A = fully deprotonated form; p$K_\\mathrm{a}$ at 25\\,\\textdegree C.",
    "h_form": "Form", "h_alpha": "Fraction", "h_c": "$c$ in mol/L", "h_sys": "System", "v_pH": "pH of the solution",
    "ti": "Titration", "ti_text": "Titration of {V0}\\,mL of the solution {mix} with {t} ($c = {c}$\\,mol/L) at {tc}\\,\\textdegree C "
    "($\\mathrm{p}K_\\mathrm{w} = {pkw}$); dilution "
    "included, ideal dilute solution.", "ti_eq": "Equivalence point{pl} (steepest slope): {pts}.",
    "rx_half": "{kind}: {chg}; $n = {n}$ electrons.",
    "ti_fig": "Calculated titration curve{parts}.", "ti_lead": "; dashed:", "ti_eq_part": "equivalence points", "ax_V": "$V$({t}) in mL",
    "v_Veq": "Equivalence volume {k}",
    "ind_eq": "Suitable indicator at equivalence point{k}: {items}.",
    "ind_item": "{ind} (transition {lo}--{hi}, {ca} to {cb}; titration error ${err}$\\,\\%)",
    "ind_note": "Titration error = volume at the middle of the transition range minus the equivalence volume, relative "
                "to the equivalence volume",
})


def _eq_latex(text: str) -> str:
    return C.balance(C.parse_equation(text))["latex"]


def _ox_tex(ox: str) -> str:
    return ox.replace("−", "-")


_SUBC = {c: str(i) for i, c in enumerate("₀₁₂₃₄₅₆₇₈₉")}
_SUPC = {**{c: str(i) for i, c in enumerate("⁰¹²³⁴⁵⁶⁷⁸⁹")}, "⁺": "+", "⁻": "-"}


def _uni_tex(s: str) -> str:
    """Formel in Unicode (Zn²⁺/Zn, SO₄²⁻) -> Mathemodus-Text ohne Unicode: \\mathrm{Zn^{2+}/Zn}."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        for tab, op in ((_SUBC, "_"), (_SUPC, "^")):
            if c in tab:
                j = i
                while j < len(s) and s[j] in tab:
                    j += 1
                out.append(op + "{" + "".join(tab[x] for x in s[i:j]) + "}")
                i = j
                break
        else:
            out.append("\\ " if c == " " else "{,}" if c == "," else c if c.isalnum() or c in "/()+-." else tex_escape(c))
            i += 1
    return r"\mathrm{%s}" % "".join(out)


def _redox(b, L, lang, eqr, rx, steps, tables, cite, vals):
    cards = eqr.get("cards") or []
    sp_tex = {}
    for s in rx.get("species") or []:
        try:
            sp_tex[s["i"]] = C.parse_species(cards[s["i"]]["text"]).latex()
        except (C.ChemError, IndexError, KeyError):
            sp_tex[s["i"]] = _uni_tex(s["species"])
    ox_cite = ",".join(cite(k) for k in ("karen2016", "redbook2005", "pubchem_pt"))
    parts = [_cite_end(L["rx_ox"] + ".", ox_cite)]
    chg_els = {c["el"] for c in rx.get("changes") or []}
    if tables and rx.get("species"):
        rows = []
        for s in rx["species"]:
            if s.get("error"):
                rows.append([_m(sp_tex[s["i"]]), tex_escape(s["error"])])
                continue
            by = {}
            for a in s.get("atoms") or []:
                by.setdefault(a["el"], [])
                if a["ox"] not in by[a["el"]]:
                    by[a["el"]].append(a["ox"])
            cell = ", ".join((r"\textbf{%s}" if e in chg_els else "%s") % (f"{e}~${', '.join(_ox_tex(v) for v in vs)}$")
                             for e, vs in by.items())
            rows.append([_m(sp_tex[s["i"]]), cell])
        b.add_table("oxidationszahlen", booktabs([L["h_sp"], L["h_ox"]], rows, "ll", escape_header=False), L["rx_cap"],
                    cites=[ox_cite], steps=[])

    def chg(els):
        return ", ".join(f"{c['el']} (${_ox_tex(', '.join(c['from']))} \\rightarrow {_ox_tex(', '.join(c['to']))}$)"
                         for c in rx.get("changes") or [] if c["el"] in els)
    e_cite = ",".join(cite(k) for k in ("bard", "atkins"))
    if rx.get("redox") is False:
        parts.append(L["rx_none"])
    elif rx.get("half"):
        E = rx.get("E_half") or {}
        kind = rx.get("kind") or ""
        if lang == "en":
            kind = {"Oxidation": "Oxidation", "Reduktion": "Reduction"}.get(kind, kind)
        parts.append(_fill(L["rx_half"], kind=kind, chg=chg(chg_els), n=rx.get("n_frac")))
        if E.get("E0") is not None:
            parts.append(_cite_end(L["e0"] + ".", e_cite))
            parts.append(_fill(L["half_e"], c=_m(_uni_tex(rx.get("couple") or ""))))
            parts.append(r"\[ E^\circ = -\frac{\Delta_\mathrm{r}G^\circ}{nF} = -\frac{%s\ \mathrm{J\,mol^{-1}}}{%s \cdot 96\,485{,}33\ \mathrm{C\,mol^{-1}}} = %s\ \mathrm{V} \]"
                         .replace("{,}", "{,}" if lang == "de" else ".")
                         % (_fx(E["dG_red"] * 1000, 0, lang), _fx(E["n"], 0, lang), _fx(E["E0"], 3, lang)))
            vals.append(("E0-half", _fill(L["v_Eh"], c=_m(_uni_tex(rx.get("couple") or ""))),
                         _m(_fx(E["E0"], 3, lang) + r"\,\mathrm{V}"), _fxp(E["E0"], 3, lang) + " V"))
    elif rx.get("redox"):
        parts.append(_fill(L["rx_chg"], ox=chg(rx.get("oxidized") or []), red=chg(rx.get("reduced") or []),
                                        n=rx.get("n_frac")))
        ion = eqr.get("ionic") or {}
        if ion.get("text"):
            sp = ", ".join(ion.get("spectators") or [])
            sp = ", ".join(_m(_uni_tex(x)) for x in ion.get("spectators") or [])
            parts.append(_cite_end((_fill(L["ionic"], sp=sp) if sp else L["ionic0"]), cite("atkins")))
            parts.append(r"\[ %s \]" % _eq_latex(ion["text"]))
        hv = rx.get("halves") or {}
        hrows = [(L["anode"], hv.get("oxidation")), (L["cathode"], hv.get("reduction"))]
        if all(h and h.get("text") for _, h in hrows):
            parts.append(L["halves"])
            for lab, h in hrows:
                e = f",\\quad E^\\circ({_uni_tex(h['couple'])}) = {_fx(h['E0'], 3, lang)}\\ \\mathrm{{V}}" \
                    if h.get("E0") is not None else ""
                parts.append(r"%s: \[ %s%s \]" % (lab, _eq_latex(h["text"]), e))     # Vorlage ohne amsmath: kein \text
        pot = rx.get("potential") or {}
        E0 = pot.get("E0_cell", pot.get("E0"))
        if E0 is not None:
            parts.append(_cite_end(L["e0"] + ".", e_cite))
            if hv.get("E0_cell_halves") is not None:
                eo, er = hv["oxidation"]["E0"], hv["reduction"]["E0"]
                parts.append(r"\[ E^\circ = E^\circ_\mathrm{Kathode} - E^\circ_\mathrm{Anode} = %s - %s = %s\ \mathrm{V} \]"
                             .replace("Kathode", "Kathode" if lang == "de" else "cathode").replace("Anode", "Anode" if lang == "de" else "anode")
                             % (_fx(er, 3, lang), f"({_fx(eo, 3, lang)})" if eo < 0 else _fx(eo, 3, lang), _fx(E0, 3, lang)))
            dG = -float(rx["n"]) * C.FARADAY * E0 / 1000
            parts.append(r"\[ \Delta_\mathrm{r}G^\circ = -nFE^\circ = -%s \cdot %s\ \mathrm{C\,mol^{-1}} \cdot %s\ \mathrm{V} = %s\ \mathrm{kJ\,mol^{-1}} \]"
                         % (rx.get("n_frac"), "96\\,485{,}33" if lang == "de" else "96\\,485.33", _fx(E0, 3, lang), _fx(dG, 1, lang)))
            parts.append(_cite_end(L["spont"] if E0 > 0 else L["nspont"], cite("codata2022")))
            if pot.get("E0_src") == "halves" and pot.get("E0") is not None:
                parts.append(_fill(L["e0_dg"], E=_fx(pot["E0"], 3, lang)))
            vals.append(("E0-r", L["v_E0"], _m(_fx(E0, 3, lang) + r"\,\mathrm{V}"), _fxp(E0, 3, lang) + " V"))
        vals.append(("n-e", L["v_ne"], _m(str(rx.get("n_frac"))), str(rx.get("n_frac"))))
    ne = rx.get("nernst") or {}
    if ne.get("E") is not None and ne.get("lnQ"):
        E0n = ne["E"] + C.R_GAS * ne["T"] / (float(rx["n"]) * C.FARADAY) * ne["lnQ"]
        parts.append(_fill(L["nernst"], T=_fx(ne["T"], 2, lang)))
        parts.append(r"\[ E = E^\circ - \frac{RT}{nF}\ln Q = %s - \frac{R \cdot %s\ \mathrm{K}}{%s F}\cdot %s = %s\ \mathrm{V} \]"
                     % (_fx(E0n, 3, lang), _fx(ne["T"], 2, lang), rx.get("n_frac"), _fx(ne["lnQ"], 3, lang), _fx(ne["E"], 3, lang)))
        vals.append(("E-r", L["v_E"], _m(_fx(ne["E"], 3, lang) + r"\,\mathrm{V}"), _fxp(ne["E"], 3, lang) + " V"))
    fa = rx.get("faraday") or {}
    if fa.get("Q") is not None and not fa.get("error"):
        parts.append(_cite_end(_fill(L["faraday"], Q=ntex(fa["Q"], 5, lang), ne=ntex(fa["n_e"], 4, lang),
                                     xi=ntex(fa["xi"], 4, lang), eta=_fx(100 * (fa.get("eta") or 1), 3, lang)),
                               cite("codata2022")))
        for w in fa.get("rows") or []:
            if w.get("yield") is not None:
                parts.append(_fill(L["fa_yield"], sp=_uni_tex(w["species"]), m=_fx(w["m_actual_g"], 4, lang),
                                   m0=_fx(w["m0_g"], 4, lang), y=_fx(100 * w["yield"], 3, lang)))
                vals.append((f"Y-el{w['i']}", L["v_Yel"], _m(_fx(100 * w["yield"], 3, lang) + r"\,\%"),
                             _fxp(100 * w["yield"], 3, lang) + " %"))
    b.add_text("redox", "\n\n".join(parts) + "\n", L["rx"], steps=[])


def _ph_section(b, L, lang, state, ph, tables, cite, vals):
    mix = tex_escape((state.get("ph") or {}).get("mixture") or "")
    src_keys = [k for k in dict.fromkeys(x.get("source") for s in ph.get("species") or [] for x in (s.get("src") or {}).values())
                if k in REFS]
    keys = [cite(k) for k in ph.get("refs") or [] if k in REFS] + [cite(k) for k in src_keys]
    txt = _fill(L["ph_text"], mix=mix, val=_fx(ph["pH"], 2, lang), pkw=_fx(ph["pKw"], 3, lang),
                tc=f"{float(ph.get('T_C', 25)):g}".replace(".", "{,}" if lang == "de" else "."), neu=_fx(ph.get("pH_neutral", ph["pKw"] / 2), 2, lang))
    parts = [_cite_end(txt + ".", ",".join(keys))]
    act = ph.get("activity")
    if act:                                                               # ER-S01
        mod = {"de": {"davies": "Davies-Gleichung", "edh": "erweiterten Debye-Hückel-Gleichung"},
               "en": {"davies": "Davies equation", "edh": "extended Debye-Hückel equation"}}["en" if lang == "en" else "de"][act["model"]]
        s = (r"Mit Aktivitätskoeffizienten nach der {m} ($I = {I}$\,mol/L, $\gamma(\mathrm{{H^+}}) = {g}$) ist "
             r"$\mathrm{{pH}} = -\lg a(\mathrm{{H^+}}) = {p}$, also ${d}$ gegenüber dem idealen Wert") if lang != "en" else \
            (r"With activity coefficients from the {m} ($I = {I}$\,mol/L, $\gamma(\mathrm{{H^+}}) = {g}$), "
             r"$\mathrm{{pH}} = -\lg a(\mathrm{{H^+}}) = {p}$, i.e. ${d}$ relative to the ideal value")
        s = _fill(s.replace("{{", "{").replace("}}", "}"), m=mod, I=_fx(act["I"], 4, lang), g=_fx(act["gamma_H"], 3, lang),
                  p=_fx(act["pH"], 2, lang), d=("+" if act["dpH"] >= 0 else "") + _fx(act["dpH"], 2, lang))
        parts.append(_cite_end(s + ".", ",".join(cite(k) for k in act.get("refs") or [] if k in REFS)))
        vals.append(("pH-akt" if lang == "de" else "pH-act", "pH (Aktivität)" if lang == "de" else "pH (activity)",
                     _m(_fx(act["pH"], 2, lang)), _fxp(act["pH"], 2, lang)))
        for n_ in act.get("notes") or []:
            parts.append(r"\textit{%s}" % _ntx(n_))
    for n_ in ph.get("notes") or []:
        parts.append(r"\textit{%s}" % tex_escape(n_))
    b.add_text("ph", "\n\n".join(parts) + "\n", L["ph"], steps=[])
    if tables and ph.get("species"):
        rows, seen = [], set()
        for s in ph["species"]:
            k = (str(s["pKa"]), tuple(f["charge"] for f in s["forms"]))
            if k in seen:
                continue
            seen.add(k)
            same = [x for x in ph["species"] if (str(x["pKa"]), tuple(f["charge"] for f in x["forms"])) == k]
            N = max(int(j) for j in s["pKa"])
            pk = ", ".join(f"p$K_{{\\mathrm{{a}}{N - int(j) + 1 if N > 1 else ''}}} = {_fx(v, 2, lang)}$"
                           for j, v in sorted(s["pKa"].items(), key=lambda kv: -int(kv[0])))
            name = tex_escape(" / ".join(dict.fromkeys(x["component"] for x in same)))
            for f in sorted(s["forms"], key=lambda f: -f["j"]):
                c = sum(x["forms"][s["forms"].index(f)]["c"] for x in same)
                q = f["charge"]
                lab = ("H" + (f"_{{{f['j']}}}" if f["j"] > 1 else "") if f["j"] else "") + "A" + \
                      (f"^{{{abs(q) if abs(q) > 1 else ''}{'+' if q > 0 else '-'}}}" if q else "")
                rows.append([f"{name} ({pk})" if f is sorted(s["forms"], key=lambda f: -f["j"])[0] else "",
                             _m(r"\mathrm{%s}" % lab), _m(ntex(100 * f["alpha"], 3, lang)) + r"\,\%", _m(ntex(c, 3, lang))])
        b.add_table("speziesverteilung", booktabs([L["h_sys"], L["h_form"], L["h_alpha"], L["h_c"]], rows, "llrr",
                                                  small=True, escape_header=False), L["ph_cap"],
                    cites=[",".join(cite(k) for k in src_keys)] if src_keys else None, steps=[])
    vals.append(("ph", L["v_pH"], _m(_fx(ph["pH"], 2, lang)), _fxp(ph["pH"], 2, lang)))


def _indicator_text(L, lang, eqs) -> str:
    """Bester Indikator je Äquivalenzpunkt (Umschlagbereich nach Harris 2016, Titrierfehler aus der Kurve)."""
    from labcalc import acidbase as AB
    data = {i["key"]: i for i in AB.indicators()}
    out = []
    for k, e in enumerate(eqs, 1):
        good = [x for x in e.get("indicators") or [] if x["rating"] == "geeignet"][:2]
        if not good:
            continue
        items = []
        for x in good:
            r = next((r for r in data[x["key"]]["ranges"] if r["low"] == x["low"] and r["high"] == x["high"]), None)
            a, bcol = (r["acid"], r["base"]) if lang == "de" else (r["acid_en"], r["base_en"])
            name = x["name"] if lang == "de" else x["name_en"]
            err = _fx(x["error_pct"], 2, lang)
            items.append(_fill(L["ind_item"], ind=tex_escape(name), lo=_fx(x["low"], 1, lang), hi=_fx(x["high"], 1, lang),
                               ca=tex_escape(a), cb=tex_escape(bcol), err=err))
        out.append(_fill(L["ind_eq"], k=f" {k}" if len(eqs) > 1 else "", items="; ".join(items)))
    return " ".join(out) + (" " + L["ind_note"] + "." if out else "")


TU_TEXT = {
    "de": {"fit": "aus den Messwerten berechnet", "meas": "Messwerte", "g": "Unbekannte Probe", "cand": "Kandidat: {n}",
           "fig": "Aus den Messwerten berechnete Titrationskurve{parts}.",
           "text": "Titration von {V0}\\,mL einer unbekannten Probe mit {t} ($c = {c}$\\,mol/L). ",
           "text_s": "Titration von {V0}\\,mL der bekannten Lösung {t} ($c = {c}$\\,mol/L) mit einer unbekannten Lösung. ",
           "series": "Ausgewertet wurde die Messreihe {name} mit {n} Punkten; der steile Bereich um den Wendepunkt geht nicht in den Vergleich ein. ",
           "turn": "Wendepunkt{pl}: {pts}, als Äquivalenzpunkt{pl} gewertet. ",
           "n": "Daraus folgen {n}\\,mmol Äquivalente, also $c_\\mathrm{eq} = {ceq}$\\,mol/L in der unbekannten Lösung; bei $k$ Stufen je Formeleinheit ist $c = c_\\mathrm{eq}/k$. ",
           "pk": "Eine frei angepasste {what} mit {pk} beschreibt die Messwerte auf $\\pm{rms}$ pH-Einheiten. ",
           "acid": "Säure", "base": "Base",
           "cands": "Mit denselben Bilanzgleichungen und Literatur-p$K_\\mathrm{a}$-Werten passen am besten: {names}. Das sind Vorschläge, keine Identifikation: Stoffe mit ähnlichem p$K_\\mathrm{a}$ und alle starken Säuren bzw. Basen lassen sich aus pH-Werten nicht unterscheiden.",
           "none": "Kein Stoff der Sammlung passt zu diesen Messwerten.", "tab": "Stoffe, die zu den Messwerten der Titration passen (Vorschläge, keine Identifikation).",
           "h": ["Rang", "Stoff", "Formel", "p$K_\\mathrm{a}$", "$k$", "$c$ in mol/L", "Abw.\\ (pH)", "Bewertung"]},
    "en": {"fit": "calculated from the measured values", "meas": "Measured values", "g": "Unknown sample", "cand": "Candidate: {n}",
           "fig": "Titration curve calculated from the measured values{parts}.",
           "text": "Titration of {V0}\\,mL of an unknown sample with {t} ($c = {c}$\\,mol/L). ",
           "text_s": "Titration of {V0}\\,mL of the known solution {t} ($c = {c}$\\,mol/L) with an unknown solution. ",
           "series": "The measured series {name} with {n} points was evaluated; the steep region around the turning point is left out of the comparison. ",
           "turn": "Turning point{pl}: {pts}, taken as equivalence point{pl}. ",
           "n": "This gives {n}\\,mmol of equivalents, i.e.\\ $c_\\mathrm{eq} = {ceq}$\\,mol/L in the unknown solution; with $k$ steps per formula unit, $c = c_\\mathrm{eq}/k$. ",
           "pk": "A freely fitted {what} with {pk} describes the measured values to within $\\pm{rms}$ pH units. ",
           "acid": "acid", "base": "base",
           "cands": "With the same balance equations and literature p$K_\\mathrm{a}$ values, the closest are: {names}. These are suggestions, not an identification: substances with similar p$K_\\mathrm{a}$, and all strong acids or bases, cannot be told apart from pH values.",
           "none": "No substance in the collection fits these measured values.", "tab": "Substances that fit the measured values of the titration (suggestions, not an identification).",
           "h": ["Rank", "Substance", "Formula", "p$K_\\mathrm{a}$", "$k$", "$c$ in mol/L", "Dev.\\ (pH)", "Rating"]},
}


RUN_TEXT = {
    "de": {"g_runs": "Weitere Läufe", "g_cmp": "Vergleichskurven", "g_meas": "Messungen", "jump": "steiler Bereich (nicht verglichen)",
           "run1": "Lauf 1", "dev_fig": "Abweichung der Messungen von der berechneten Kurve ($\\Delta\\mathrm{pH} = \\mathrm{pH}_\\mathrm{mess} - \\mathrm{pH}_\\mathrm{ber}$); grau: steiler Bereich um den Äquivalenzpunkt, farbig hinterlegt: um den Wendepunkt einer Messung; beide nicht im Vergleich.",
           "main": "berechnet: {a}",
           "rep": "Ausgewertet wurden {n} Läufe derselben Probe, jeder wie der erste und mit den Wendepunkten seiner eigenen Kurve. "
                  "Als Ergebnis stehen Mittelwert, Standardabweichung $s$ und der 95-\\%-Vertrauensbereich des Mittelwerts $t\\,s/\\sqrt{n}$: {vals}.",
           "rep_one": "Von {n} Läufen ist nur einer auswertbar; für eine Streuung braucht es mindestens zwei.",
           "rep_bad": "Nicht ausgewertet: {names}.",
           "cmp": "Zum Vergleich ebenso berechnet: {items}.",
           "meas": "Mit der berechneten Kurve verglichen: {items}. Die steilen Bereiche ($\\pm{j}$\\,\\% um jeden berechneten Äquivalenzpunkt und um jeden Wendepunkt der Messung) bleiben aus dem pH-Vergleich, weil dort ein kleiner Volumenfehler einen grossen pH-Fehler gibt; der Wendepunkt einer Messung ist die grösste Steigung ihrer Kurve.",
           "meas_item": "{name} ({n} Punkte, mittlere Abweichung ${bias}$, RMS ${rms}$ pH{dv})", "dv": "; Wendepunkt ${dv}$\\,mL ({p}\\,\\%) neben dem berechneten",
           "t_rep": "Wiederholte Läufe der unbekannten Probe: Wendepunkte, Äquivalente, Konzentration und angepasster p$K_\\mathrm{a}$ je Lauf; darunter Mittelwert, Standardabweichung $s$, relative Standardabweichung $s_\\mathrm{r}$ und 95-\\%-Vertrauensbereich.",
           "t_cmp": "Berechnete Vergleichskurven und ihre Äquivalenzpunkte.",
           "t_meas": "Messungen gegen die berechnete Kurve: Abweichung des pH (ohne den steilen Bereich) und Lage der Wendepunkte.",
           "h_run": "Lauf", "h_mean": "Mittelwert", "h_ci": "VB 95\\,\\% ($\\pm$)", "h_curve": "Kurve", "h_an": "Analyt", "h_ti": "Titrant",
           "h_meas": "Messung", "h_n": "$n$", "h_bias": "$\\overline{\\Delta\\mathrm{pH}}$", "h_rms": "RMS", "h_max": "$\\Delta\\mathrm{pH}_{\\max}$",
           "h_dv": "$\\Delta V$ in mL", "h_dvp": "$\\Delta V$ in \\%", "data": "Messreihe {n}"},
    "en": {"g_runs": "Further runs", "g_cmp": "Comparison curves", "g_meas": "Measurements", "jump": "steep region (not compared)",
           "run1": "Run 1", "dev_fig": "Deviation of the measurements from the calculated curve ($\\Delta\\mathrm{pH} = \\mathrm{pH}_\\mathrm{meas} - \\mathrm{pH}_\\mathrm{calc}$); grey: steep region around the equivalence point, tinted: around the turning point of a measurement; neither is compared.",
           "main": "calculated: {a}",
           "rep": "{n} runs of the same sample were evaluated, each like the first one and with the turning points of its own curve. "
                  "The results are given as mean, standard deviation $s$ and the 95\\,\\% confidence interval of the mean $t\\,s/\\sqrt{n}$: {vals}.",
           "rep_one": "Of {n} runs only one can be evaluated; a spread needs at least two.",
           "rep_bad": "Not evaluated: {names}.",
           "cmp": "Calculated the same way for comparison: {items}.",
           "meas": "Compared with the calculated curve: {items}. The steep regions ($\\pm{j}$\\,\\% around each calculated equivalence point and around each turning point of the measurement) are left out of the pH comparison, because there a small volume error gives a large pH error; the turning point of a measurement is the steepest point of its curve.",
           "meas_item": "{name} ({n} points, mean deviation ${bias}$, RMS ${rms}$ pH{dv})", "dv": "; turning point ${dv}$\\,mL ({p}\\,\\%) from the calculated one",
           "t_rep": "Replicate runs of the unknown sample: turning points, equivalents, concentration and fitted p$K_\\mathrm{a}$ per run; below, mean, standard deviation $s$, relative standard deviation $s_\\mathrm{r}$ and 95\\,\\% confidence interval.",
           "t_cmp": "Calculated comparison curves and their equivalence points.",
           "t_meas": "Measurements against the calculated curve: pH deviation (without the steep region) and position of the turning points.",
           "h_run": "Run", "h_mean": "Mean", "h_ci": "CI 95\\,\\% ($\\pm$)", "h_curve": "Curve", "h_an": "Analyte", "h_ti": "Titrant",
           "h_meas": "Measurement", "h_n": "$n$", "h_bias": "$\\overline{\\Delta\\mathrm{pH}}$", "h_rms": "RMS", "h_max": "$\\Delta\\mathrm{pH}_{\\max}$",
           "h_dv": "$\\Delta V$ in mL", "h_dvp": "$\\Delta V$ in \\%", "data": "Measured series {n}"},
}
_RUN_COLORS = ("#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#882255")
_RUN_MARKS = ("o", "s", "^", "D")


class _Later:
    """Records add_table / add_figure / add_data_csv calls and makes them on the bundle later, so a section can word its
    text first and still put its tables after its figure."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a, **k: self.calls.append((name, a, k))

    def replay(self, b) -> None:
        for name, a, k in self.calls:
            getattr(b, name)(*a, **k)


def _mpl(s) -> str:
    """Text for a matplotlib label: a dollar sign would start math mode."""
    return str(s or "").replace("$", r"\$")


def _run_style(i: int) -> tuple[str, str]:
    return _RUN_COLORS[i % len(_RUN_COLORS)], _RUN_MARKS[(i // len(_RUN_COLORS)) % len(_RUN_MARKS)]


def _runs_draw(ax, ti) -> bool:
    """Further runs in the titration figure: replicate runs, calculated comparison curves, measured runs. True if any."""
    drawn = False
    rep = (ti.get("replicates") or {}) if ti.get("unknown") else {}
    for k, r in enumerate((rep.get("runs") or [])[1:], 2):
        if r.get("error") or not r.get("series"):
            continue
        col, mk = _run_style(k - 2)
        arts = ax.plot([p[0] for p in r["series"]], [p[1] for p in r["series"]], marker=mk, ls="-", lw=0.6, ms=2.4, color=col,
                       zorder=4, label=_mpl(r["name"]))
        arts += [ax.axvline(V, color=col, ls=":", lw=0.9) for V in r.get("V_turn") or [] if V is not None]
        _part(arts, f"lauf.{k}")
        drawn = True
    for i, r in enumerate(ti.get("compare") or [], 1):
        if r.get("error") or not r.get("points"):
            continue
        col, _mk = _run_style(i - 1)
        arts = ax.plot([p[0] for p in r["points"]], [p[1] for p in r["points"]], color=col, lw=1.4, ls=("--", "-.", ":")[(i - 1) % 3],
                       label=_mpl(r["label"]))
        arts += ax.plot([e["V"] for e in r.get("equivalence") or []], [e["pH"] for e in r.get("equivalence") or []], "o", color=col, ms=3.5)
        _part(arts, f"vergleich.{i}")
        drawn = True
    for i, r in enumerate((ti.get("measured") or {}).get("runs") or [], 1):
        if r.get("error") or not r.get("series"):
            continue
        col, mk = _run_style(i + 1)
        _part(ax.plot([p[0] for p in r["series"]], [p[1] for p in r["series"]], mk, color=col, ms=2.6, zorder=5, label=_mpl(r["name"])),
              f"messung.{i}")
        drawn = True
    return drawn


def _runs_parts(lang, ti) -> list:
    """Figure parts of the further runs: each one can be switched off on its own."""
    R = RUN_TEXT["en" if lang == "en" else "de"]
    out = []
    rep = (ti.get("replicates") or {}) if ti.get("unknown") else {}
    for k, r in enumerate((rep.get("runs") or [])[1:], 2):
        if not r.get("error") and r.get("series"):
            out.append({"id": f"lauf.{k}", "label": r["name"], "group": R["g_runs"]})
    for i, r in enumerate(ti.get("compare") or [], 1):
        if not r.get("error") and r.get("points"):
            out.append({"id": f"vergleich.{i}", "label": r["label"], "group": R["g_cmp"]})
    for i, r in enumerate((ti.get("measured") or {}).get("runs") or [], 1):
        if not r.get("error") and r.get("series"):
            out.append({"id": f"messung.{i}", "label": r["name"], "group": R["g_meas"]})
    return out


def _deviation_figure(L, lang, ti):
    """Measured minus calculated pH against the volume, one line per measured run; the steep region is shaded."""
    m = ti["measured"]
    R = RUN_TEXT["en" if lang == "en" else "de"]
    from labcalc.titration_runs import JUMP

    def draw(show=None, options=None):
        labstyle.use_agg()
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(5.6, 2.8))
        ax.axhline(0, color="#6d28d9", lw=1.2)
        spans = [ax.axvspan(E * (1 - JUMP), E * (1 + JUMP), color="#94a3b8", alpha=0.28, lw=0, label=R["jump"] if j == 0 else None)
                 for j, E in enumerate(m.get("eqV") or [])]
        if spans:
            _part(spans, "sprung")
        top = 0.1
        for i, r in enumerate(m.get("runs") or [], 1):
            if r.get("error") or not r.get("dev"):
                continue
            col, mk = _run_style(i + 1)
            arts = ax.plot([p[0] for p in r["dev"]], [p[1] for p in r["dev"]], marker=mk, ls="-", lw=0.6, ms=2.4, color=col,
                           label=_mpl(r["name"]))
            # this run's own steep part (around its turning points), also left out of its statistics
            arts += [ax.axvspan(W * (1 - JUMP), W * (1 + JUMP), color=col, alpha=0.10, lw=0)
                     for W in (r.get("steep") or [])[len(m.get("eqV") or []):]]
            _part(arts, f"messung.{i}")
            if r.get("max") is not None:
                top = max(top, abs(r["max"]))
        ax.set_ylim(-1.3 * top, 1.3 * top)             # the steep region would hide the rest; it lies outside the view
        ax.set_xlabel(_fill(L["ax_V"], t=tex_escape(ti.get("titrant") or "")))
        ax.set_ylabel(r"$\Delta$pH")
        ax.grid(alpha=0.3)
        if lang == "de":
            from matplotlib.ticker import FuncFormatter
            fmt = FuncFormatter(lambda v, _: f"{v:g}".replace(".", ","))
            ax.xaxis.set_major_formatter(fmt)
            ax.yaxis.set_major_formatter(fmt)
        _rows_legend(ax)
        fig.tight_layout()
        return fig
    return draw


def _runs_section(b, L, lang, ti, cite) -> list:
    """Tables, extra figure and data of the further runs; returns the sentences for the methods text."""
    R = RUN_TEXT["en" if lang == "en" else "de"]
    out = []
    hc = cite("harris")
    rep = ti.get("replicates") if ti.get("unknown") else None
    if rep and rep.get("runs"):
        rows, steps = rep["runs"], rep.get("steps") or 0
        ok = [r for r in rows if not r.get("error")]
        npk = max([len(r.get("pKa_fit") or []) for r in ok if r.get("matched")] or [0])
        head = [R["h_run"]] + [f"$V_{{\\mathrm{{eq}},{j}}}$ in mL" if steps > 1 else "$V_\\mathrm{eq}$ in mL" for j in range(1, steps + 1)] + \
            ["$n_\\mathrm{eq}$ in mmol", "$c_\\mathrm{eq}$ in mol/L"] + \
            [f"p$K_{{\\mathrm{{a}},{j}}}$" if npk > 1 else "p$K_\\mathrm{a}$" for j in range(1, npk + 1)]

        def cell(v, d):
            return _m(_fx(v, d, lang)) if v is not None else "--"
        body = []
        for r in ok:
            whole = r.get("matched")
            body.append([tex_escape(r["name"])] + [cell(V, 3) for V in (r.get("V_turn") or [])[:steps]] +
                        [cell(r.get("n_eq") if whole else None, 4), cell(r.get("c_eq") if whole else None, 4)] +
                        [cell((r.get("pKa_fit") or [None] * npk)[j] if whole and j < len(r.get("pKa_fit") or []) else None, 2) for j in range(npk)])
        st = rep.get("stats") or {}
        cols = list(st.get("V") or []) + [st.get("n_eq"), st.get("c_eq")] + list(st.get("pKa") or [])[:npk]
        digs = [3] * steps + [4, 4] + [2] * npk
        if len(ok) >= 2:
            for lab, key, d_ in ((R["h_mean"], "mean", None), ("$s$", "s", None), ("$s_\\mathrm{r}$ in \\%", "rsd", 2), (R["h_ci"], "ci", None)):
                row = [(r"\midrule " if key == "mean" else "") + lab]
                for x, d in zip(cols, digs):
                    v = (x or {}).get(key)
                    row.append(cell(v, d_ if d_ is not None else (d if key == "mean" else d + 1)))
                body.append(row)
        b.add_table("titration-laeufe", booktabs(head, body, "l" + "r" * (len(head) - 1), small=True, escape_header=False), R["t_rep"],
                    cites=[hc], steps=[])
        if len(ok) >= 2:
            parts = []
            for j, x in enumerate(st.get("V") or [], 1):
                if x and x.get("ci") is not None:
                    parts.append(f"$V_{{\\mathrm{{eq}}{',' + str(j) if steps > 1 else ''}}} = ({_fx(x['mean'], 3, lang)} \\pm {_fx(x['ci'], 3, lang)})$\\,mL "
                                 f"($s = {_fx(x['s'], 3, lang)}$\\,mL, $s_\\mathrm{{r}} = {_fx(x['rsd'], 2, lang)}$\\,\\%)")
            x = st.get("c_eq")
            if x and x.get("ci") is not None:
                parts.append(f"$c_\\mathrm{{eq}} = ({_fx(x['mean'], 4, lang)} \\pm {_fx(x['ci'], 4, lang)})$\\,mol/L "
                             f"($s_\\mathrm{{r}} = {_fx(x['rsd'], 2, lang)}$\\,\\%)")
            out.append(_cite_end(_fill(R["rep"], n=len(ok), vals="; ".join(parts) or "--"), hc))
        else:
            out.append(_fill(R["rep_one"], n=len(rows)))
        bad = [r["name"] for r in rows if r.get("error")]
        if bad:
            out.append(_fill(R["rep_bad"], names=", ".join(tex_escape(x) for x in bad)))
        for k, r in enumerate(rows[1:], 2):
            if r.get("series"):
                b.add_data_csv(f"titration-lauf{k}", ["V_mL", "pH"], r["series"], _fill(R["data"], n=tex_escape(r["name"])), nd=4,
                               labels={"V_mL": "$V$ [mL]", "pH": "pH"}, plot={"x": "V_mL", "y": "pH", "style": "marks"})
    cmp_ = [r for r in ti.get("compare") or [] if not r.get("error") and r.get("points")]
    if cmp_:
        neq = max(len(r.get("equivalence") or []) for r in cmp_)
        head = [R["h_curve"], R["h_an"], R["h_ti"], "$c$ in mol/L", "$V_0$ in mL"] + \
            [f"$V_{{\\mathrm{{eq}},{k}}}$ in mL" if neq > 1 else "$V_\\mathrm{eq}$ in mL" for k in range(1, neq + 1)]
        body = [[tex_escape(r["label"]), tex_escape(r["analyte"]), tex_escape(r["titrant"]), _m(_fx(r["c_t"], 3, lang)), _m(_fx(r["V0"], 1, lang))] +
                [_m(_fx(e["V"], 2, lang)) for e in r.get("equivalence") or []] + ["--"] * (neq - len(r.get("equivalence") or []))
                for r in cmp_]
        b.add_table("titration-vergleich", booktabs(head, body, "lll" + "r" * (len(head) - 3), small=True, escape_header=False), R["t_cmp"], steps=[])
        items = "; ".join(tex_escape(r["label"]) + " (" + (", ".join(f"$V_\\mathrm{{eq}} = {_fx(e['V'], 2, lang)}$\\,mL" for e in r["equivalence"]) or "--") + ")"
                          for r in cmp_)
        out.append(_fill(R["cmp"], items=items))
    m = ti.get("measured")
    if m and m.get("runs"):
        from labcalc.titration_runs import JUMP
        ok = [r for r in m["runs"] if not r.get("error")]
        neq = len(m.get("eqV") or [])
        head = [R["h_meas"], R["h_n"], R["h_bias"], R["h_rms"], R["h_max"]] + \
            sum(([f"$V_{{\\mathrm{{w}},{k}}}$ in mL" if neq > 1 else "$V_\\mathrm{w}$ in mL", R["h_dv"], R["h_dvp"]] for k in range(1, neq + 1)), [])

        def c2(v, d):
            return _m(_fx(v, d, lang)) if v is not None else "--"
        body = []
        for r in ok:
            row = [tex_escape(r["name"]), str(r.get("n") or 0), c2(r.get("bias"), 3), c2(r.get("rms"), 3), c2(r.get("max"), 3)]
            for t in r.get("turns") or []:
                row += [c2(t.get("V_meas"), 2), c2(t.get("dV"), 2), c2(t.get("dV_pct"), 1)]
            row += ["--"] * (len(head) - len(row))
            body.append(row)
        if ok:
            b.add_table("titration-messung", booktabs(head, body, "l" + "r" * (len(head) - 1), small=True, escape_header=False), R["t_meas"], steps=[])
            items = []
            for r in ok:
                t = next((t for t in r.get("turns") or [] if t.get("dV") is not None), None)
                dv = _fill(R["dv"], dv=_fx(t["dV"], 2, lang), p=_fx(t["dV_pct"], 1, lang)) if t else ""
                items.append(_fill(R["meas_item"], name=tex_escape(r["name"]), n=r.get("n") or 0,
                                   bias="--" if r.get("bias") is None else _fx(r["bias"], 3, lang),
                                   rms="--" if r.get("rms") is None else _fx(r["rms"], 3, lang), dv=dv))
            out.append(_fill(R["meas"], items="; ".join(items), j=_fx(100 * JUMP, 0, lang)))
            dev_parts = ([{"id": "sprung", "label": R["jump"], "group": R["g_meas"]}] if m.get("eqV") else []) + \
                [{"id": f"messung.{i}", "label": r["name"], "group": R["g_meas"]} for i, r in enumerate(m["runs"], 1) if not r.get("error") and r.get("dev")]
            b.add_figure(_deviation_figure(L, lang, ti), "titration-abweichung", R["dev_fig"], parts=dev_parts, steps=[])
            _fig_data(b, "titration-abweichung", lang,
                      "Abweichung $\\Delta\\mathrm{pH} = \\mathrm{pH}_\\mathrm{mess} - \\mathrm{pH}_\\mathrm{ber}$ je Messung im Langformat; "
                      "die Spalte run nennt die Messung.",
                      "Deviation $\\Delta\\mathrm{pH} = \\mathrm{pH}_\\mathrm{meas} - \\mathrm{pH}_\\mathrm{calc}$ per measurement in long "
                      "format; the column run names the measurement.",
                      ["V_mL", "dpH", "run"], _long((r["name"], r["dev"]) for r in m["runs"] if not r.get("error") and r.get("dev")),
                      {"V_mL": "$V$ [mL]", "dpH": r"$\Delta$pH"}, {"x": "V_mL", "y": "dpH", "style": "marks"})
        for i, r in enumerate(m["runs"], 1):
            if r.get("series"):
                b.add_data_csv(f"titration-messung{i}", ["V_mL", "pH"], r["series"], _fill(R["data"], n=tex_escape(r["name"])), nd=4,
                               labels={"V_mL": "$V$ [mL]", "pH": "pH"}, plot={"x": "V_mL", "y": "pH", "style": "marks"})
        bad = [r["name"] for r in m["runs"] if r.get("error")]
        if bad:
            out.append(_fill(R["rep_bad"], names=", ".join(tex_escape(x) for x in bad)))
    return out


def _tu_shown(u: dict) -> list:
    """The candidates whose curves are drawn: those chosen in the module, otherwise the best one that fits."""
    rows = [r for r in u.get("candidates") or [] if r.get("curve")]
    want = u.get("show") or []
    if want:                                             # ["-"]: every candidate curve was switched off
        return [r for r in rows if r["id"] in want]
    return [r for r in rows[:1] if r["rating"] != "weak"]


def _titration_figure(L, F, lang, ti, eqs, bands, rows, main_label=""):
    """Titrationskurve als Funktion (labcompose). bands: [(pH von, pH bis, Legendentext)] der Indikatoren.
    main_label: legend text of the calculated curve when further curves or runs stand beside it."""
    u = ti.get("unknown")
    T = TU_TEXT["en" if lang == "en" else "de"]
    more = bool(_runs_parts(lang, ti))
    rep = (ti.get("replicates") or {}) if u else {}
    meas_label = _mpl((rep.get("runs") or [{}])[0].get("name") or T["meas"]) if rep.get("runs") else T["meas"]

    def draw(show=None, options=None):
        labstyle.use_agg()
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(5.6, 3.4))
        kn = ti.get("known")
        ax.plot([p[0] for p in ti["points"]], [p[1] for p in ti["points"]], color="#6d28d9", lw=1.8,
                label=T["fit"] if u or kn else (_mpl(main_label) if more and main_label else None))
        if kn:                                            # known substance: measured curve and/or indicator end points
            if kn.get("series"):
                _part(ax.plot([p[0] for p in kn["series"]], [p[1] for p in kn["series"]], "o", color="#D55E00", ms=2.6, zorder=5,
                              label=_mpl(kn.get("series_name") or T["meas"])), "messwerte")
            if kn.get("ends"):
                e_ = kn["ends"]
                _part(ax.plot(e_["V"], [e_["pH_end"]] * len(e_["V"]), "s", color="#D55E00", ms=5, zorder=5, label=T["meas"]), "messwerte")
        for e in eqs:
            _part(ax.axvline(e["V"], color="#0e7490", ls="--", lw=1), "aequivalenz")
            _part(ax.plot([e["V"]], [e["pH"]], "o", color="#0e7490", ms=4), "aequivalenz")
        if u:
            if u.get("series"):
                mx, my = [p[0] for p in u["series"]], [p[1] for p in u["series"]]
            else:
                mx = ([0.0] if u.get("pH0") is not None else []) + [e["V"] for e in eqs if e.get("measured") is not None]
                my = ([u["pH0"]] if u.get("pH0") is not None else []) + [e["measured"] for e in eqs if e.get("measured") is not None]
                if u.get("pHf") is not None and u.get("Vf") is not None and not u.get("Vf_derived"):
                    mx.append(u["Vf"])
                    my.append(u["pHf"])
            if mx:
                _part(ax.plot(mx, my, "o" if u.get("series") else "s", color="#D55E00", ms=2.6 if u.get("series") else 5, zorder=5,
                              label=meas_label), "messwerte")
            for i, r in enumerate(_tu_shown(u)):
                _part(ax.plot([p[0] for p in r["curve"]], [p[1] for p in r["curve"]], color=("#009E73", "#CC79A7", "#E69F00", "#56B4E9")[i % 4],
                              ls="--", lw=1.3, label=_mpl(_fill(T["cand"], n=r["name"]))), f"kandidat.{i}")
        _runs_draw(ax, ti)
        ax.set_ylim(0, 14)
        ax.set_xlabel(_fill(L["ax_V"], t=tex_escape(ti.get("titrant") or "")))
        ax.set_ylabel("pH")
        ax.grid(alpha=0.3)
        if lang == "de":
            from matplotlib.ticker import FuncFormatter
            ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",")))
        extra = False
        if _on(show, "indikator"):
            for i, (lo, hi, text) in enumerate(bands):
                labstyle.layer(ax.axhspan(lo, hi, color=_BANDS[i % len(_BANDS)], alpha=0.16, lw=0, label=text), "indikator")
                extra = True
        if _on(show, "aequivalenz.werte"):
            for e in eqs:
                labstyle.layer(ax.annotate(f"{_fxp(e['V'], 2, lang)} mL\npH {_fxp(e['pH'], 2, lang)}", (e["V"], e["pH"]),
                                           textcoords="offset points", xytext=(6, -16), fontsize=7.5, color="#0e7490"),
                               "aequivalenz.werte")
        if _key_rows(ax, rows, show) or extra or u or more or kn:
            _rows_legend(ax)
        fig.tight_layout()
        return fig
    return draw


def _titration_data(b, lang, ti, eqs, main_label) -> None:
    """Abbildung titration: jede gezeichnete Kurve und jeder Punkt im Langformat (V, pH, Name der Kurve), in der
    Reihenfolge der Zeichnung. Die einzelnen Messreihen stehen ausserdem in ihren eigenen Datensätzen."""
    en = lang == "en"
    T = TU_TEXT["en" if en else "de"]
    u, kn = ti.get("unknown"), ti.get("known")
    rep = (ti.get("replicates") or {}) if u else {}
    eq_name = "equivalence points" if en else "Äquivalenzpunkte"
    curves = [(T["fit"] if u or kn else (main_label or ("calculated" if en else "berechnet")), ti.get("points"))]
    if kn:
        if kn.get("series"):
            curves.append((kn.get("series_name") or T["meas"], kn["series"]))
        if kn.get("ends"):
            e_ = kn["ends"]
            curves.append((("end points" if en else "Endpunkte") + f" ({T['meas']})", [(V, e_["pH_end"]) for V in e_["V"]]))
    curves.append((eq_name, [(e["V"], e["pH"]) for e in eqs]))
    if u:
        if u.get("series"):
            pts = u["series"]
        else:                                              # the key values drawn as points (see _titration_figure)
            pts = ([(0.0, u["pH0"])] if u.get("pH0") is not None else []) + \
                [(e["V"], e["measured"]) for e in eqs if e.get("measured") is not None]
            if u.get("pHf") is not None and u.get("Vf") is not None and not u.get("Vf_derived"):
                pts.append((u["Vf"], u["pHf"]))
        curves.append(((rep.get("runs") or [{}])[0].get("name") or T["meas"] if rep.get("runs") else T["meas"], pts))
        curves += [(_fill(T["cand"], n=r["name"]), r["curve"]) for r in _tu_shown(u)]
    curves += [(r["name"], r["series"]) for r in (rep.get("runs") or [])[1:] if not r.get("error") and r.get("series")]
    for r in ti.get("compare") or []:
        if not r.get("error") and r.get("points"):
            curves.append((r["label"], r["points"]))
            curves.append((f"{r['label']}: {eq_name}", [(e["V"], e["pH"]) for e in r.get("equivalence") or []]))
    curves += [(r["name"], r["series"]) for r in (ti.get("measured") or {}).get("runs") or [] if not r.get("error") and r.get("series")]
    _fig_data(b, "titration", lang,
              "Titrationskurve: alle gezeichneten Kurven und Punkte im Langformat; die Spalte curve nennt die Kurve.",
              "Titration curve: every curve and point drawn, in long format; the column curve names the curve.",
              ["V_mL", "pH", "curve"], _long(curves), {"V_mL": "$V$ [mL]", "pH": "pH"},
              {"x": "V_mL", "y": "pH", "style": "marks"})


def _tu_parts(lang, ti) -> list:
    """Parts of the figure of an unknown sample: the measured points and each candidate curve can be switched."""
    u = ti.get("unknown")
    if not u:
        return []
    T = TU_TEXT["en" if lang == "en" else "de"]
    out = [{"id": "messwerte", "label": T["meas"], "group": T["g"]}]
    for i, r in enumerate(_tu_shown(u)):
        out.append({"id": f"kandidat.{i}", "label": _fill(T["cand"], n=r["name"]), "group": T["g"]})
    return out


def _titration_parts(L, F, lang, ti, eqs, cite):
    """Teile der Titrationskurve, Bänder der Indikatoren, Legendenzeilen und Voreinstellungen."""
    if not eqs:
        return [], [], [], []
    many = len(eqs) > 1
    rows = [("k.Veq", F["l_Veq"], _fill(F["k_Veq"], k=f" {k}" if many else "", V=_fxp(e["V"], 2, lang), pH=_fxp(e["pH"], 2, lang)))
            for k, e in enumerate(eqs, 1)]
    bands, err, seen = [], [], set()
    for k, e in enumerate(eqs, 1):
        good = [x for x in e.get("indicators") or [] if x["rating"] == "geeignet"]     # wie im Text zum Indikator
        if not good:
            continue
        x = good[0]
        name = x["name"] if lang == "de" else x["name_en"]
        if (x["key"], x["low"], x["high"]) not in seen:
            seen.add((x["key"], x["low"], x["high"]))
            bands.append((x["low"], x["high"], _fill(F["k_ind"], name=name, lo=_fxp(x["low"], 1, lang), hi=_fxp(x["high"], 1, lang))))
        err.append(("indikator.fehler", F["l_err"],
                    _fill(F["k_err"], name=name + (f" ({k})" if many else ""), v=_num(_fxp(x["error_pct"], 2, lang)))))
    parts = [{"id": "aequivalenz", "label": L["ti_eq_part"], "group": F["g_eq"], "caption": L["ti_eq_part"]},
             {"id": "aequivalenz.werte", "label": F["l_eqv"], "group": F["g_eq"], "parent": "aequivalenz", "off": True,
              "hint": F["h_eqv"]}]
    presets = []
    if bands:
        parts += [{"id": "indikator", "label": F["l_ind"], "group": F["g_ind"], "off": True, "hint": F["h_ind"],
                   "note": F["n_ind"], "cites": [] if "harris" in (ti.get("refs") or []) else [cite("harris")]},
                  {"id": "indikator.fehler", "label": F["l_err"], "group": F["g_ind"], "parent": "indikator", "off": True}]
        presets.append({"id": "indikator", "label": F["p_ind"],
                        "on": ["aequivalenz", "aequivalenz.werte", "indikator", "indikator.fehler"]})
    return _tu_parts(lang, ti) + _runs_parts(lang, ti) + parts + _key_parts(rows, F["g_keys"]), bands, rows + err, presets


def _tu_text(lang: str, ti: dict, cite) -> str:
    """Methods text of a titration of an unknown sample: what was given, what follows, what fits."""
    u = ti["unknown"]
    T = TU_TEXT["en" if lang == "en" else "de"]
    eqs = ti.get("equivalence") or []
    many = len(eqs) > 1
    pl = ("e" if lang == "de" else "s") if many else ""
    pts = "; ".join(f"$V = {_fx(e['V'], 2, lang)}$\\,mL" + (f" (pH ${_fx(e['measured'], 2, lang)}$)" if e.get("measured") is not None else "") for e in eqs)
    s = _fill(T["text_s" if u["role"] == "sample" else "text"], V0=_fx(float(ti["V0"]), 1, lang), t=tex_escape(u["known"]),
              c=_fx(float(u["c_known"]), 3, lang))
    if u.get("series_n"):
        s += _fill(T["series"], name=tex_escape(u.get("series_name") or "").strip(), n=u["series_n"]).replace("  ", " ")
    s += _fill(T["turn"], pl=pl, pts=pts) + _fill(T["n"], n=_fx(u["n_eq"], 3, lang), ceq=_fx(u["c_eq"], 4, lang))
    if u.get("fit_rms") is not None:
        pk = ", ".join(f"$\\mathrm{{p}}K_\\mathrm{{a}} = {_fx(x, 2, lang)}$" for x in u["pKa_fit"])
        s += _fill(T["pk"], what=T["acid" if u["unknown_type"] == "acid" else "base"], pk=pk, rms=_fx(u["fit_rms"], 2, lang))
    good = [r for r in u.get("candidates") or [] if r["rating"] != "weak"][:5]
    if good:
        keys = [k for k in dict.fromkeys(x for r in good for x in r.get("src") or []) if k in REFS]
        names = ", ".join(tex_escape(r["name"]) + (f" ({tex_escape(r['form'])})" if r.get("form") else "") for r in good)
        s += _fill(T["cands"], names=names)
        if keys:
            s = _cite_end(s, ",".join(cite(k) for k in keys))
    elif u.get("fit_rms") is not None:
        s += T["none"]
    return s


def _tu_table(b, lang: str, ti: dict, cite) -> None:
    rows = (ti.get("unknown") or {}).get("candidates") or []
    if not rows:
        return
    T = TU_TEXT["en" if lang == "en" else "de"]
    # Long names and several pKa values wrap inside their columns, so the table stays within the text width.
    body = [[str(r["rank"]), r"\raggedright " + tex_escape(r["name"]) + (f" ({tex_escape(r['form'])})" if r.get("form") else ""), tex_escape(r["formula"]),
             r"\raggedright " + "; ".join(_m(_fx(x, 2, lang)) for x in r["pKa"]) if r["pKa"] else "--", str(r["k"]), _m(_fx(r["c"], 4, lang)),
             _m(_fx(r["rms"], 2, lang)), tex_escape(r["rating_text"])] for r in rows]
    keys = [k for k in dict.fromkeys(x for r in rows for x in r.get("src") or []) if k in REFS]
    b.add_table("titration-kandidaten", booktabs(T["h"], body, "rp{3.5cm}lp{1.6cm}rrrl", small=True, escape_header=False), T["tab"],
                cites=[",".join(cite(k) for k in keys)] if keys else None, steps=[])


def _tk_text(lang, ti) -> str:
    """Known substance, unknown concentration: method and result in one paragraph."""
    k, de = ti["known"], lang != "en"
    def f(x, n=4):                                                          # n significant digits
        x = float(x or 0)
        return _fx(x, max(0, n - 1 - int(math.floor(math.log10(abs(x))))) if x else 0, lang)
    sm, tt = tex_escape(k.get("sample") or ""), tex_escape(k.get("titrant") or "")
    if k.get("unknown"):
        return _tk_unknown_text(lang, k, f)
    pk = "; ".join(_fx(x, 2, lang) for x in k.get("pKa") or [])
    out = [(f"Titration von {sm} ($V_0 = {f(k['V0'], 4)}$\\,mL) mit {tt} ($c_{{\\mathrm{{t}}}} = {f(k['c_t'])}$\\,mol/L); "
            f"gerechnet mit der Ladungsbilanz und den pK$_\\mathrm{{a}}$-Werten {pk}. Weil die Bilanz in den Konzentrationen linear ist, "
            f"folgt für jeden pH das Volumen $V(\\mathrm{{pH}}) = V_0\\,(c\\,g_\\mathrm{{s}} - D)/(D - c_\\mathrm{{t}}\\,g_\\mathrm{{t}})$ mit "
            f"$D = [\\mathrm{{H^+}}] - [\\mathrm{{OH^-}}]$.") if de else
           (f"Titration of {sm} ($V_0 = {f(k['V0'], 4)}$\\,mL) with {tt} ($c_{{\\mathrm{{t}}}} = {f(k['c_t'])}$\\,mol/L), "
            f"calculated with the charge balance and the pK$_\\mathrm{{a}}$ values {pk}. As the balance is linear in the concentrations, "
            f"each pH gives the volume $V(\\mathrm{{pH}}) = V_0\\,(c\\,g_\\mathrm{{s}} - D)/(D - c_\\mathrm{{t}}\\,g_\\mathrm{{t}})$ with "
            f"$D = [\\mathrm{{H^+}}] - [\\mathrm{{OH^-}}]$.")]
    if k.get("fit"):
        ft = k["fit"]
        out.append((f"Die gewichtete Anpassung an {ft['n']} Messpunkte ergibt $c = {f(ft['c'])} \\pm {f(ft['u_c'], 2)}$\\,mol/L "
                    f"(mittlere Abweichung {_fx(ft['rms_pH'] or 0, 2, lang)} pH).") if de else
                   (f"The weighted fit to {ft['n']} measured points gives $c = {f(ft['c'])} \\pm {f(ft['u_c'], 2)}$\\,mol/L "
                    f"(mean deviation {_fx(ft['rms_pH'] or 0, 2, lang)} pH)."))
        for t in k.get("turns") or []:
            out.append((f"Wendepunkt bei {f(t['V'], 3)}\\,mL (pH {_fx(t['pH'], 2, lang)}, Schritt {_fx(t.get('step') or 0, 2, lang)}\\,mL) als Äquivalenzpunkt {t['k']}: $c = {f(t['c'])}$\\,mol/L.") if de else
                       (f"Turning point at {f(t['V'], 3)}\\,mL (pH {_fx(t['pH'], 2, lang)}, step {_fx(t.get('step') or 0, 2, lang)}\\,mL) as equivalence point {t['k']}: $c = {f(t['c'])}$\\,mol/L."))
        if k.get("method") == "turn" or any(r.get("method") == "turn" for r in k.get("runs") or []):
            out.append((f"Wo die berechnete Kurve um mehr als {_fx(0.15, 2, lang)} pH abweicht, gilt der Wendepunkt am ersten gemessenen Äquivalenzpunkt: "
                        "das Äquivalenzvolumen hängt nicht von Kalibrierung und Ansprechen der pH-Elektrode ab, die Kurvenform schon. "
                        "Seine Unsicherheit folgt aus der Schrittweite am Wendepunkt (Schritt$/\\sqrt{12}$) und dem Ablesefehler 0,03\\,mL.") if de else
                       (f"Where the calculated curve deviates by more than {_fx(0.15, 2, lang)} pH, the turning point at the first measured equivalence point counts: "
                        "the equivalence volume does not depend on the calibration and response of the pH electrode, the shape of the curve does. "
                        "Its uncertainty follows from the step at the turning point (step$/\\sqrt{12}$) and the reading error 0.03\\,mL."))
            if not k.get("runs") and k.get("u_c"):
                out.append((f"Ergebnis: $c = {f(k['c'])} \\pm {f(k['u_c'], 2)}$\\,mol/L.") if de else (f"Result: $c = {f(k['c'])} \\pm {f(k['u_c'], 2)}$\\,mol/L."))
    if k.get("runs_stats") and k["runs_stats"].get("s") is not None:
        s = k["runs_stats"]
        per = "; ".join(f"{tex_escape(r['name'])}: {f(r['c'])}" + ((f" (ÄP {r['k_use']})" if de else f" (EP {r['k_use']})") if r.get("method") == "turn" else "")
                        for r in k.get("runs") or [] if "c" in r)
        if per:
            out.append((f"Je Reihe in mol/L: {per}.") if de else (f"Per run in mol/L: {per}."))
        out.append((f"Über {s['n']} Messreihen: $\\bar c = {f(s['mean'])}$\\,mol/L, $s = {f(s['s'], 2)}$\\,mol/L, "
                    f"95-\\%-Vertrauensbereich $\\pm {f(s['ci95'], 2)}$\\,mol/L.") if de else
                   (f"Over {s['n']} runs: $\\bar c = {f(s['mean'])}$\\,mol/L, $s = {f(s['s'], 2)}$\\,mol/L, "
                    f"95\\,\\% confidence interval $\\pm {f(s['ci95'], 2)}$\\,mol/L."))
    pk_rows = []
    for r in (k.get("runs") or [{"name": k.get("series_name") or "", "pka": k.get("pka_meas")}]):
        for p in r.get("pka") or []:
            if p.get("pKa") is not None:
                nm = tex_escape(r.get("name") or "")
                pk_rows.append((f"{nm + ' ' if nm else ''}pK$_{{\\mathrm{{a}}{p['step']}}}$ = {_fx(p['pKa'], 2, lang)}"
                                + (f" ($s = {_fx(p['s'], 2, lang)}$, $n = {p['n']}$)" if p.get("s") is not None else "")
                                + (f", pK$_\\mathrm{{b}}$ = {_fx(p['pKb'], 2, lang)}" if p.get("pKb") is not None else "")
                                + (f", {'pH bei halber Äquivalenz' if de else 'pH at half equivalence'} {_fx(p['pH_half'], 2, lang)}" if p.get("pH_half") is not None else "")
                                + f" ({'Literatur' if de else 'literature'} {_fx(p['lit'], 2, lang)})"))
    if pk_rows:
        out.append(("Aus dem Pufferbereich jeder Stufe (15–85 \\% ihres Volumens) wird für jeden Messpunkt der pK$_\\mathrm{a}$ dieser Stufe so gelöst, "
                    "dass die Ladungsbilanz mit dem gefundenen $c$ durch den Punkt geht (Median, Konzentrationskonstanten): " if de else
                    "From the buffer region of each step (15–85 \\% of its volume), the step's pK$_\\mathrm{a}$ is solved for every measured point so that "
                    "the charge balance with the $c$ found passes through it (median, concentration constants): ") + "; ".join(pk_rows) + ".")
        for p in k.get("pka_stats") or []:
            if p.get("n", 0) > 1:
                out.append((f"Mittel Stufe {p['step']}: pK$_\\mathrm{{a}}$ = {_fx(p['mean'], 2, lang)}, $s = {_fx(p['s'], 2, lang)}$ ($n = {p['n']}$).") if de else
                           (f"Mean of step {p['step']}: pK$_\\mathrm{{a}}$ = {_fx(p['mean'], 2, lang)}, $s = {_fx(p['s'], 2, lang)}$ ($n = {p['n']}$)."))
    if k.get("ends"):
        e, s = k["ends"], k["ends"]["stats"]
        ind = tex_escape(e.get("indicator_name") or e.get("indicator") or "")
        out.append((f"Indikator-Endpunkte{(' (' + ind + ')') if ind else ''} bei pH {_fx(e['pH_end'], 2, lang)}: "
                    + ", ".join(f"{f(v, 3)}" for v in e["V"]) + f"\\,mL. Jedes Endvolumen gibt $c$ direkt am End-pH (Titrierfehler korrigiert): "
                    f"$\\bar c = {f(s['mean'])}$\\,mol/L" + (f", $s = {f(s['s'], 2)}$\\,mol/L, 95-\\%-Vertrauensbereich $\\pm {f(s['ci95'], 2)}$\\,mol/L" if s.get("s") is not None else "")
                    + (f"; gleichgesetzt mit Äquivalenzpunkt {e['k']} wären es {f(e['c_naive_mean'])}\\,mol/L." if e.get("c_naive_mean") else ".")) if de else
                   (f"Indicator end points{(' (' + ind + ')') if ind else ''} at pH {_fx(e['pH_end'], 2, lang)}: "
                    + ", ".join(f"{f(v, 3)}" for v in e["V"]) + f"\\,mL. Each end volume gives $c$ directly at the end pH (titration error corrected): "
                    f"$\\bar c = {f(s['mean'])}$\\,mol/L" + (f", $s = {f(s['s'], 2)}$\\,mol/L, 95\\,\\% confidence interval $\\pm {f(s['ci95'], 2)}$\\,mol/L" if s.get("s") is not None else "")
                    + (f"; taken as equivalence point {e['k']} it would be {f(e['c_naive_mean'])}\\,mol/L." if e.get("c_naive_mean") else ".")))
    if k.get("c_orig") is not None:
        out.append((f"Vor der Verdünnung ({f(k['Va'], 4)}\\,mL Probe auf {f(k['V0'], 4)}\\,mL): $c = {f(k['c_orig'])}$\\,mol/L.") if de else
                   (f"Before dilution ({f(k['Va'], 4)}\\,mL sample made up to {f(k['V0'], 4)}\\,mL): $c = {f(k['c_orig'])}$\\,mol/L."))
    for c in k.get("checks") or []:
        out.append(tex_escape(c["text"]))
    return " ".join(out)


def _tk_unknown_text(lang, k, f) -> str:
    """Unknown sample titrated to an indicator end point: equivalents per run and the substances that fit."""
    de, e = lang != "en", k["ends"]
    s, sn = e["stats"], e["n_stats"]
    tt, ind = tex_escape(k.get("titrant") or ""), tex_escape(e.get("indicator_name") or e.get("indicator") or "")
    vs = ", ".join(f(v, 3) for v in e["V"])
    ns = ", ".join(f(n * 1000, 3) for n in e["n"])
    spread = (f", $s = {f(sn['s'] * 1000, 2)}$\\,$\\mu$mol, 95-\\%-Vertrauensbereich $\\pm {f(sn['ci95'] * 1000, 2)}$\\,$\\mu$mol" if de else
              f", $s = {f(sn['s'] * 1000, 2)}$\\,$\\mu$mol, 95\\,\\% confidence interval $\\pm {f(sn['ci95'] * 1000, 2)}$\\,$\\mu$mol") if sn.get("s") is not None else ""
    out = [(f"Unbekannte Probe ($V_0 = {f(k['V0'], 4)}$\\,mL), titriert mit {tt} ($c_{{\\mathrm{{t}}}} = {f(k['c_t'])}$\\,mol/L) bis zum Umschlag"
            f"{(' von ' + ind) if ind else ''} bei pH {_fx(e['pH_end'], 2, lang)}. Endvolumen {vs}\\,mL. Die Stoffmenge der Äquivalente "
            f"$n = c_\\mathrm{{t}}\\,V$ braucht keine Annahme über die Probe: {ns}\\,$\\mu$mol, $\\bar n = {f(sn['mean'] * 1000)}$\\,$\\mu$mol{spread}. "
            f"Daraus $c_\\mathrm{{eq}} = \\bar n/V_0 = {f(s['mean'])}$\\,mol/L; für einen Stoff, der bis zum Endpunkt $k$ Protonen aufnimmt (abgibt), ist $c = c_\\mathrm{{eq}}/k$.") if de else
           (f"Unknown sample ($V_0 = {f(k['V0'], 4)}$\\,mL) titrated with {tt} ($c_{{\\mathrm{{t}}}} = {f(k['c_t'])}$\\,mol/L) to the colour change"
            f"{(' of ' + ind) if ind else ''} at pH {_fx(e['pH_end'], 2, lang)}. End volumes {vs}\\,mL. The amount of equivalents "
            f"$n = c_\\mathrm{{t}}\\,V$ needs no assumption about the sample: {ns}\\,$\\mu$mol, $\\bar n = {f(sn['mean'] * 1000)}$\\,$\\mu$mol{spread}. "
            f"Hence $c_\\mathrm{{eq}} = \\bar n/V_0 = {f(s['mean'])}$\\,mol/L; for a substance taking up (giving off) $k$ protons up to the end point, $c = c_\\mathrm{{eq}}/k$.")]
    cands = k.get("candidates") or []
    if cands:
        items = []
        for c in cands[:5]:
            nm = tex_escape(f"{c['name']} ({c['formula']}{', ' + c['form'] if c['form'] else ''})")
            if c.get("pKb"):
                nm += ", pK$_\\mathrm{b}$ " + "; ".join(_fx(x, 2, lang) for x in c["pKb"])
            more = len(c.get("alike") or [])
            items.append(nm + ((f" und {more} gleich verlaufende" if de else f" and {more} alike") if more else ""))
        out.append(("Stoffe, deren berechnete Kurve den End-pH beim gemessenen Volumen scharf erreicht: " if de else
                     "Substances whose calculated curve reaches the end pH sharply at the measured volume: ") + "; ".join(items) + ". "
                   + tex_escape(k.get("caveat") or ""))
    if k.get("c_orig") is not None:
        out.append((f"Vor der Verdünnung ({f(k['Va'], 4)}\\,mL Probe auf {f(k['V0'], 4)}\\,mL): $c_\\mathrm{{eq}} = {f(k['c_orig'])}$\\,mol/L.") if de else
                   (f"Before dilution ({f(k['Va'], 4)}\\,mL sample made up to {f(k['V0'], 4)}\\,mL): $c_\\mathrm{{eq}} = {f(k['c_orig'])}$\\,mol/L."))
    for c in k.get("checks") or []:
        out.append(tex_escape(c["text"]))
    return " ".join(out)


def _outlier_text(ot, lang, what="") -> str:
    """Grubbs' and Dixon's test of a series (labcalc.stats.outliers) in one or two sentences."""
    en, n = lang == "en", lambda v, d: ntex(v, d, lang)
    crit = "critical" if en else "kritisch"
    s = ("Outlier test" if en else "Ausreissertest") + (f" ({what})" if what else "") + f": Grubbs $G = {n(ot['grubbs']['G'], 3)}$ ({crit} ${n(ot['grubbs']['crit'], 4)}$)"
    if ot.get("dixon"):
        s += f", Dixon $Q = {n(ot['dixon']['Q'], 3)}$ ({crit} ${n(ot['dixon']['crit'], 3)}$)"
    s += f", $\\alpha = {_fx(0.05, 2, lang)}$."
    if ot.get("dixon"):
        s += (" The tabulated critical values of the Dixon test are not checked against the publication." if en else
              " Die tabellierten kritischen Werte des Dixon-Tests sind nicht gegen die Veröffentlichung geprüft.")
    return s


def _outlier_refs(ot) -> list[str]:
    return ["grubbs1969"] + (["dean1951", "rorabacher1991"] if ot.get("dixon") else [])


def _titration_section(b, L, lang, state, ti, cite, vals):
    st = state.get("titration") or {}
    eqs = ti.get("equivalence") or []
    u = ti.get("unknown")
    if ti.get("known"):
        parts = [_cite_end(_tk_text(lang, ti), ",".join(cite(k) for k in ti.get("refs") or [] if k in REFS))]
    elif u:
        parts = [_cite_end(_tu_text(lang, ti, cite), ",".join(cite(k) for k in ti.get("refs") or [] if k in REFS and k not in ("srd46", "iupac_pka", "hsdb"))).replace("}~\\cite{", ",")]
    else:
        pts = "; ".join(f"$V = {_fx(e['V'], 2, lang)}$\\,mL (pH ${_fx(e['pH'], 2, lang)}$)" for e in eqs) or "--"
        v0 = ti.get("V0") if ti.get("V0") is not None else st.get("V0")     # the start volume the curve was computed with
        txt = _fill(L["ti_text"], V0=_fx(float(v0 or 25), 1, lang), mix=tex_escape(st.get("analyte") or ""),
                    t=tex_escape(ti.get("titrant") or ""), c=_fx(float(ti.get("c_t") or 0.1), 3, lang),
                    tc=f"{float(ti.get('T_C') or 25):g}".replace(".", "{,}" if lang == "de" else "."),
                    pkw=_fx(float(ti.get("pKw") or 14.0), 3, lang))
        parts = [_cite_end(txt, ",".join(cite(k) for k in ti.get("refs") or [] if k in REFS)),
                 _fill(L["ti_eq"], pl="e" if len(eqs) > 1 and lang == "de" else "s" if len(eqs) > 1 else "", pts=pts)]
    if (ti.get("known") or u) and ti.get("pKw") is not None:         # C-9: the conditions the fit was computed at
        tc = f"{float(ti.get('T_C') or 25):g}".replace(".", "{,}" if lang == "de" else ".")
        parts.append((f"Gerechnet bei {tc}\\,\\textdegree C mit $\\mathrm{{p}}K_\\mathrm{{w}} = {_fx(float(ti['pKw']), 3, lang)}$."
                      if lang == "de" else
                      f"Computed at {tc}\\,\\textdegree C with $\\mathrm{{p}}K_\\mathrm{{w}} = {_fx(float(ti['pKw']), 3, lang)}$."))
    kn, rep = ti.get("known") or {}, ti.get("replicates") or {}
    ends = kn.get("ends") or {}
    for st_, de_, en_ in (((rep.get("stats") or {}) if u else {}, "Äquivalentkonzentration der Läufe", "equivalent concentration of the runs"),
                          (kn.get("runs_stats") or {}, "$c$ der Messreihen", "$c$ of the runs"),
                          ((ends.get("n_stats") if kn.get("unknown") else ends.get("stats")) or {}, "Endvolumen", "end volumes")):
        if (st_.get("outliers") or {}).get("grubbs"):
            parts.append(_cite_end(_outlier_text(st_["outliers"], lang, en_ if lang == "en" else de_), ",".join(cite(x) for x in _outlier_refs(st_["outliers"]))))
    ind_txt = _indicator_text(L, lang, eqs)
    if ind_txt:
        parts.append(_cite_end(ind_txt, cite("harris")))
    later = _Later()                                      # tables and data of the further runs go after the figure
    parts += _runs_section(later, L, lang, ti, cite)
    b.add_text("titration", "\n\n".join(parts) + "\n", L["ti"], steps=[])
    F = CF["en" if lang == "en" else "de"]
    fig_parts, bands, rows, presets = _titration_parts(L, F, lang, ti, eqs, cite)
    main_label = "" if u or ti.get("known") else _fill(RUN_TEXT["en" if lang == "en" else "de"]["main"], a=f"{st.get('analyte') or ''} / {ti.get('titrant') or ''}")
    b.add_figure(_titration_figure(L, F, lang, ti, eqs, bands, rows, main_label), "titration",
                 TU_TEXT["en" if lang == "en" else "de"]["fig"] if u else L["ti_fig"],
                 cites=[",".join(cite(k) for k in ti.get("refs") or [] if k in REFS)],
                 parts_lead=L["ti_lead"], parts=fig_parts, presets=presets, spread=True, steps=[])
    _titration_data(b, lang, ti, eqs, main_label)
    kn = ti.get("known")
    if kn and kn.get("series"):
        b.add_data_csv("titration-messreihe", ["V_mL", "pH"], kn["series"], TU_TEXT["en" if lang == "en" else "de"]["meas"], nd=4,
                       labels={"V_mL": "$V$ [mL]", "pH": "pH"}, plot={"x": "V_mL", "y": "pH", "style": "marks"})
    if u:
        _tu_table(b, lang, ti, cite)
        if u.get("series"):
            b.add_data_csv("titration-messreihe", ["V_mL", "pH"], u["series"], TU_TEXT["en" if lang == "en" else "de"]["meas"], nd=4,
                           labels={"V_mL": "$V$ [mL]", "pH": "pH"}, plot={"x": "V_mL", "y": "pH", "style": "marks"})
    later.replay(b)
    for k, e in enumerate(eqs, 1):
        vals.append((f"V-eq{k}", _fill(L["v_Veq"], k=k), _m(_fx(e["V"], 2, lang) + r"\,\mathrm{mL}"), _fxp(e["V"], 2, lang) + " mL"))


# ----------------------------------------------------------------------------- Ansetzen (ER-L09)
PT = {
    "de": {
        "sec": "Ansetzen", "ws": "Arbeitsblatt", "h_step": "Schritt", "h_calc": "Rechnung", "h_res": "Ergebnis",
        "ws_cap": "Arbeitsblatt: {what}.",
        "solid": "Für {tg} {basis} in {V}\\,mL werden {m}\\,g {form} eingewogen, gelöst und auf das Endvolumen aufgefüllt.",
        "solid_act": " Mit der Waagenauflösung gerundet ergibt das {act} {unit}.",
        "mix_head": "Mehrkomponentige Lösung ({V}\\,mL): ", "mix_item": "{m}\\,g {form} für {tg} {basis}",
        "mix_end": "; alle Bestandteile lösen und gemeinsam auf das Endvolumen auffüllen.",
        "stock": "Aus der Stammlösung von {form} ({cs}\\,mol/L {basis}) werden {Vs}\\,mL entnommen und auf {V}\\,mL "
                 "aufgefüllt (Verdünnung 1\\,:\\,{dil}).",
        "stock_m": " Alternativ werden {ms}\\,g Stammlösung gewogen.",
        "series": "Verdünnungsreihe 1\\,:\\,{f} über {n} Stufen ab {c0}\\,{unit}; je Stufe bleiben {keep}\\,mL. Aus der "
                  "Ausgangslösung werden {need}\\,mL gebraucht. Jede Stufe wird auf das Gesamtvolumen aufgefüllt.",
        "series_cap": "Verdünnungsreihe 1\\,:\\,{f}: Übertrag aus der vorherigen Stufe und Gesamtvolumen.",
        "h_lvl": "Stufe", "h_c": "$c$ in {unit}", "h_tr": "Übertrag in mL", "h_fill": "auffüllen auf mL",
        "mixs": "Mischungsrechnung mit der Stoffbilanz $\\sum_i c_i V_i = c\\,V$: {parts}; aufgefüllt auf {Vf}\\,mL mit "
                "$c = {cf}$. Gesucht war {what}.",
        "mixs_c": "die Konzentration von Anteil {i}", "mixs_V": "das Volumen von Anteil {i}",
        "mixs_cf": "die Endkonzentration", "mixs_Vf": "das Endvolumen",
        "buf": "Puffer pH {pH} ({c}\\,mol/L, {V}\\,mL): {items}{tit}. Kontrolle mit der Protonenbilanz bei {T}\\,\\textdegree{}C: "
               "pH {chk}, Ionenstärke {I}\\,mol/L. Gerechnet mit Konzentrationen statt Aktivitäten; der pH wird mit dem "
               "pH-Meter nachgestellt.",
        "buf_tit": " und {Vt} {t}",
        "gas_id": "Ideales Gasgesetz $pV = nRT$: {solved} aus den übrigen Grössen ({vals}).",
        "gas_rho": "Gasdichte $\\rho = pM/(RT)$ von {f} bei {T}\\,K und {p}\\,kPa: {rho}\\,g/L.",
        "gas_mix": "Partialdrücke nach Dalton bei {pt}\\,{pu}: {items}.",
        "gas_note": "Ideales Verhalten angenommen; bei hohem Druck oder tiefer Temperatur weichen reale Gase ab.",
        "rx": "Reaktionsansatz", "rx_text": "Ansatz für {eq}; Bezug {ref}. Limitierend ist {lim}.",
        "rx_cap": "Reaktionsansatz: Stoffmengen, Massen und Volumina; Lösungsmittel und Zusätze gehen nicht in die "
                  "Stöchiometrie ein.",
        "h_sp": "Stoff", "h_role": "Rolle", "h_nu": "$\\nu$", "h_eq": "Äq.", "h_n": "$n$ in mmol", "h_m": "$m$ in g",
        "h_V": "$V$ in mL",
        "role": {"reactant": "Edukt", "reagent": "Reagenz", "product": "Produkt (theor.)", "solvent": "Lösungsmittel",
                 "catalyst": "Katalysator", "additive": "Zusatz"},
        "cond": "Bedingungen: {c}.",
        "obs": "Isoliert: {items}.", "obs_item": "{m}\\,g {sp} (Ausbeute {y}\\,\\%)",
        "met": "Kennzahlen für {p} (Produktmasse {basis}, {mp}\\,g): E-Faktor {E}, PMI {PMI}, RME {RME}\\,\\%, "
               "Lösungsmittelanteil {S}\\,\\%{ae}. Zählgrenze: {bd}.",
        "met_ae": ", Atomökonomie {ae}\\,\\%",
        "met_note": "PMI = E-Faktor + 1 gilt bei gleicher Zählgrenze.",
        "cmp": "Vergleich der Ansätze", "cmp_text": "Die Ansätze werden mit ihrer jeweils angegebenen Zählgrenze "
                                                   "verglichen; Werte sind nur bei gleicher Zählgrenze direkt vergleichbar.",
        "cmp_cap": "Grüne Kennzahlen der gemerkten Ansätze.",
        "r_prod": "Produktmasse in g", "r_basis": "Grundlage", "r_in": "Einsatz in g", "r_E": "E-Faktor", "r_PMI": "PMI",
        "r_RME": "RME in \\%", "r_S": "Lösungsmittelanteil in \\%", "r_AE": "Atomökonomie in \\%", "r_bd": "Zählgrenze",
        "v_m": "Einwaage {f}", "v_Vs": "Volumen Stammlösung {f}", "v_E": "E-Faktor", "v_PMI": "Prozessmassenintensität PMI",
        "v_RME": "Reaktionsmasseneffizienz RME", "v_buf": "Einwaage {f} (Puffer)",
        "basis_iso": "isoliert", "basis_th": "theoretisch",
    },
    "en": {
        "sec": "Preparation", "ws": "Worksheet", "h_step": "Step", "h_calc": "Calculation", "h_res": "Result",
        "ws_cap": "Worksheet: {what}.",
        "solid": "For {tg} {basis} in {V}\\,mL, {m}\\,g {form} are weighed, dissolved and made up to volume.",
        "solid_act": " Rounded to the balance resolution this gives {act} {unit}.",
        "mix_head": "Multi-component solution ({V}\\,mL): ", "mix_item": "{m}\\,g {form} for {tg} {basis}",
        "mix_end": "; dissolve all components and make up to volume together.",
        "stock": "From the stock solution of {form} ({cs}\\,mol/L {basis}), {Vs}\\,mL are taken and made up to {V}\\,mL "
                 "(dilution 1\\,:\\,{dil}).",
        "stock_m": " Alternatively, {ms}\\,g of stock solution are weighed.",
        "series": "Dilution series 1\\,:\\,{f} over {n} steps from {c0}\\,{unit}; {keep}\\,mL remain at each step. "
                  "{need}\\,mL of the starting solution are needed. Each step is made up to its total volume.",
        "series_cap": "Dilution series 1\\,:\\,{f}: transfer from the previous step and total volume.",
        "h_lvl": "Step", "h_c": "$c$ in {unit}", "h_tr": "Transfer in mL", "h_fill": "Make up to mL",
        "mixs": "Mixing calculation from the mass balance $\\sum_i c_i V_i = c\\,V$: {parts}; made up to {Vf}\\,mL with "
                "$c = {cf}$. Solved for {what}.",
        "mixs_c": "the concentration of part {i}", "mixs_V": "the volume of part {i}",
        "mixs_cf": "the final concentration", "mixs_Vf": "the final volume",
        "buf": "Buffer pH {pH} ({c}\\,mol/L, {V}\\,mL): {items}{tit}. Check with the proton balance at {T}\\,\\textdegree{}C: "
               "pH {chk}, ionic strength {I}\\,mol/L. Calculated with concentrations instead of activities; the pH is "
               "adjusted with a pH meter.",
        "buf_tit": " and {Vt} {t}",
        "gas_id": "Ideal gas law $pV = nRT$: {solved} from the other quantities ({vals}).",
        "gas_rho": "Gas density $\\rho = pM/(RT)$ of {f} at {T}\\,K and {p}\\,kPa: {rho}\\,g/L.",
        "gas_mix": "Dalton partial pressures at {pt}\\,{pu}: {items}.",
        "gas_note": "Ideal behaviour assumed; real gases deviate at high pressure or low temperature.",
        "rx": "Reaction set-up", "rx_text": "Set-up for {eq}; reference {ref}. The limiting reactant is {lim}.",
        "rx_cap": "Reaction set-up: amounts, masses and volumes; solvents and additives are not part of the stoichiometry.",
        "h_sp": "Substance", "h_role": "Role", "h_nu": "$\\nu$", "h_eq": "Equiv.", "h_n": "$n$ in mmol", "h_m": "$m$ in g",
        "h_V": "$V$ in mL",
        "role": {"reactant": "reactant", "reagent": "reagent", "product": "product (theor.)", "solvent": "solvent",
                 "catalyst": "catalyst", "additive": "additive"},
        "cond": "Conditions: {c}.",
        "obs": "Isolated: {items}.", "obs_item": "{m}\\,g {sp} (yield {y}\\,\\%)",
        "met": "Metrics for {p} (product mass {basis}, {mp}\\,g): E-factor {E}, PMI {PMI}, RME {RME}\\,\\%, solvent share "
               "{S}\\,\\%{ae}. Counting boundary: {bd}.",
        "met_ae": ", atom economy {ae}\\,\\%",
        "met_note": "PMI = E-factor + 1 holds for the same counting boundary.",
        "cmp": "Comparison of set-ups", "cmp_text": "The set-ups are compared with their own stated counting boundary; "
                                                   "values are directly comparable only for the same boundary.",
        "cmp_cap": "Green metrics of the saved set-ups.",
        "r_prod": "Product mass in g", "r_basis": "Basis", "r_in": "Input in g", "r_E": "E-factor", "r_PMI": "PMI",
        "r_RME": "RME in \\%", "r_S": "Solvent share in \\%", "r_AE": "Atom economy in \\%", "r_bd": "Counting boundary",
        "v_m": "Mass {f}", "v_Vs": "Volume of stock {f}", "v_E": "E-factor", "v_PMI": "Process mass intensity PMI",
        "v_RME": "Reaction mass efficiency RME", "v_buf": "Mass {f} (buffer)",
        "basis_iso": "isolated", "basis_th": "theoretical",
    },
}
_BD_EN = {"reagents": "reactants and reagents", "solvents": "solvents", "catalyst": "catalyst", "additives": "additives",
          "workup": "work-up and purification"}
_PX = {"ξ": r"$\xi$", "η": r"$\eta$", "ω": r"$\omega$", "κ": r"$\kappa$", "χ": r"$\chi$", "Σ": r"$\Sigma$",
       "ᵢ": r"$_i$", "₊": r"$_+$", "₋": r"$_-$", " ": r"\,", " ": r"\,", " ": "~", "≙": r"$\widehat{=}$"}


def _ptx(s) -> str:
    """Text aus labcalc (Unicode: Indizes, griechische Buchstaben) -> LaTeX-Text, nur Latin-1."""
    s = "".join(_PX.get(ch, ch) if ch in _PX else ch for ch in str(s))
    parts = re.split(r"(\$[^$]*\$|\\,)", s)
    out = "".join(p if (p.startswith("$") and p.endswith("$") and len(p) > 1) or p == r"\," else tex_escape(p)
                  for p in parts)
    return "".join(ch if ord(ch) < 256 else "?" for ch in out).replace("$$", "")


def _fu(s: str) -> str:
    """Unicode-Formel mit Hydratpunkt (CuSO₄·5H₂O) -> Mathemodus ohne verschachteltes $."""
    return r"\cdot ".join(_uni_tex(p) for p in str(s).replace("*", "·").split("·"))


def _sp_tex(s: str) -> str:
    """Formel als Mathemodus-Text; Namen (z. B. Tris) als Text."""
    try:
        return _m(C.parse_species(str(s).strip()).latex())
    except Exception:  # noqa: BLE001
        return _ptx(s)


# English wording of the worksheet steps. The steps come from labcalc.prep in German; the report translates the fixed
# templates here (numbers keep their decimal points, which are the English ones).
_WS_EN = [
    (r"^Molare Masse (.+)$", r"Molar mass \1"),
    (r"^(.+) je Formeleinheit (.+)$", r"\1 per formula unit \2"),
    (r"^Stoffmenge (.+)$", r"Amount of substance \1"),
    (r"^Masse (.+) \(rein\)$", r"Mass of \1 (pure)"),
    (r"^Masse (.+) im Endvolumen$", r"Mass of \1 in the final volume"),
    (r"^Masse der Lösung$", "Mass of the solution"),
    (r"^Masse Lösungsmittel$", "Mass of solvent"),
    (r"^Masse Stammlösung \(alternativ wägen\)$", "Mass of stock solution (alternatively weigh)"),
    (r"^Masse (.+)$", r"Mass of \1"),
    (r"^Einwaage mit Reinheit$", "Weighed portion corrected for purity"),
    (r"^Einwaage gerundet auf die Waage$", "Weighed portion rounded to the balance"),
    (r"^Tatsächliche Konzentration$", "Actual concentration"),
    (r"^c\((.+)\) der Stammlösung$", r"c(\1) of the stock solution"),
    (r"^Volumen Stammlösung$", "Volume of stock solution"),
    (r"^Volumen (.+)-Lösung$", r"Volume of \1 solution"),
    (r"^Ansetzen: lösen(, Titrant zugeben)?, pH mit pH-Meter prüfen, auf (.+) mL auffüllen$",
     lambda m: "Preparation: dissolve" + (", add titrant" if m.group(1) else "") + ", check the pH with a pH meter, make up to "
     + m.group(2) + " mL"),
    (r"^Ansetzen: (.+) mL Stammlösung in einen Messkolben geben und auf (.+) mL auffüllen$",
     r"Preparation: put \1 mL of stock solution into a volumetric flask and make up to \2 mL"),
    (r"^Ansetzen: (.+) g (.+) lösen und im Messkolben auf (.+) mL auffüllen$",
     r"Preparation: dissolve \1 g \2 and make up to \3 mL in a volumetric flask"),
    (r"^M aus Standardatomgewichten$", "M from standard atomic weights"),
    (r"^aus der Formel$", "from the formula"),
    (r"^angegeben$", "as stated"),
    (r"^Ablesbarkeit (.+) g$", r"readability \1 g"),
    (r"^Ziel · m\(gerundet\)/m$", "target · m(rounded)/m"),
]
_WS_EN_WORDS = [(r"\bm\(rein\)", "m(pure)"), (r"/Reinheit\b", "/purity"), (r"= m\(pure\)/Reinheit", "= m(pure)/purity"),
                (r"\bm\(Lsg\)", "m(sol)"), (r"\bm\(LM\)", "m(solvent)"), (r"\bn\(Form\)", "n(form)")]


def _ws_en(s: str) -> str:
    s = str(s or "")
    for pat, rep in _WS_EN:
        out, n = re.subn(pat, rep, s)
        if n:
            return out
    for pat, rep in _WS_EN_WORDS:
        s = re.sub(pat, rep, s)
    return s


def _worksheet(b, P, lang, r, tid, what, cite):
    """Arbeitsblatt (Schritte aus labcalc.prep) als Tabelle; Quellen als \\cite."""
    rows = []
    for s in r.get("steps") or []:
        if lang == "en":
            s = dict(s, text=_ws_en(s.get("text")), formula=_ws_en(s.get("formula")))
        src = s.get("source") or ""
        if src in REFS:
            src_t = r"~\cite{%s}" % cite(src)
        elif src:
            src_t = " (" + _ptx(src) + ")"
        else:
            src_t = ""
        if s.get("value") is None:
            txt = re.sub(r"(\d)\.(\d)", r"\1,\2", s["text"]) if lang == "de" else s["text"]   # the closing "Ansetzen: 6.242 g ..." line
            rows.append([r"\textit{%s}" % _ptx(txt), "", ""])
            continue
        v = s["value"]
        val = _m(ntex(v, 5, lang)) if isinstance(v, (int, float)) else _ptx(v)
        frm = _ptx(s.get("formula") or "")
        if lang == "de":
            frm = re.sub(r"(\d)\.(\d)", r"\1,\2", frm)
        rows.append([_ptx(s["text"]), frm + src_t, val + (r"\," + _ptx(s.get("unit")) if s.get("unit") else "")])
    if rows:
        b.add_table(tid, booktabs([P["h_step"], P["h_calc"], P["h_res"]], rows, "p{4.2cm}p{6.2cm}r", small=True,
                                  escape_header=False), _fill(P["ws_cap"], what=what), steps=[])


def _prep_section(b, lang, res, steps, tables, cite, vals, used):
    P = PT["en" if lang == "en" else "de"]
    paras: list[str] = []
    keys: list[str] = []

    def refs_of(r):
        return [k for k in r.get("refs") or [] if k in REFS]

    def unit_t(u):
        return _ptx(u)

    for k, it in enumerate(res.get("prep") or [], 1):
        kind, r = it["kind"], it["result"]
        txt = ""
        if kind == "solid":
            comps = r.get("components") or [r]
            items = []
            for c in comps:
                tg = _m(ntex(c["target"]["value"], 4, lang)) + r"\," + unit_t(c["target"]["unit"])
                m_ = c.get("mass_rounded_g") or c["mass_g"]
                items.append(_fill(P["mix_item"] if len(comps) > 1 else P["solid"], tg=tg, basis=_m(_fu(c["basis"]["formula"])),
                                   V=_m(ntex(c["V_L"] * 1000, 4, lang)), m=_m(ntex(m_, 4, lang)),
                                   form=_m(_fu(c["form"]["formula"]))))
                if len(comps) == 1 and c.get("actual_value") is not None:
                    items[-1] += _fill(P["solid_act"], act=_m(ntex(c["actual_value"], 4, lang)), unit=unit_t(c["target"]["unit"]))
                vals.append((_key("einwaage-" + c["form"]["formula"], used), _fill(P["v_m"], f=_m(_fu(c["form"]["formula"]))),
                             _m(ntex(m_, 4, lang) + r"\,\mathrm{g}"), nplain(m_, 4, lang) + " g"))
            txt = (P["mix_head"].replace("{V}", _m(ntex(r["V_L"] * 1000, 4, lang))) + "; ".join(items) + P["mix_end"]) \
                if len(comps) > 1 else items[0]
            if steps:
                for j, c in enumerate(comps, 1):
                    _worksheet(b, P, lang, c, f"arbeitsblatt-{k}-{j}", _m(_fu(c["form"]["formula"])), cite)
        elif kind == "stock":
            txt = _fill(P["stock"], form=_m(_fu(r["form"]["formula"])), cs=_m(ntex(r["c_stock"], 4, lang)),
                        basis=_m(_fu(r["basis"]["formula"])), Vs=_m(ntex(r["V_stock_mL"], 4, lang)),
                        V=_m(ntex(r["V_L"] * 1000, 4, lang)), dil=_m(ntex(r["dilution"], 4, lang)))
            if r.get("m_stock_g") is not None:
                txt += _fill(P["stock_m"], ms=_m(ntex(r["m_stock_g"], 4, lang)))
            vals.append((_key("stamm-" + r["form"]["formula"], used), _fill(P["v_Vs"], f=_m(_fu(r["form"]["formula"]))),
                         _m(ntex(r["V_stock_mL"], 4, lang) + r"\,\mathrm{mL}"), nplain(r["V_stock_mL"], 4, lang) + " mL"))
            if steps:
                _worksheet(b, P, lang, r, f"arbeitsblatt-{k}", _m(_fu(r["form"]["formula"])), cite)
        elif kind == "series":
            rows = r["rows"]
            txt = _fill(P["series"], f=_m(ntex(r["factor"], 4, lang)), n=len(rows), c0=_m(ntex(r["c0"], 4, lang)),
                        unit=unit_t(r["unit"]), keep=_m(ntex(rows[0]["keep_mL"], 4, lang)),
                        need=_m(ntex(r["stock_needed_mL"], 4, lang)))
            if tables:
                trs = [[str(x["step"]), _m(ntex(x["c"], 4, lang)), _m(ntex(x["transfer_mL"], 4, lang)),
                        _m(ntex(x["fill_to_mL"], 4, lang))] for x in rows]
                b.add_table(f"verduennungsreihe-{k}", booktabs([P["h_lvl"], _fill(P["h_c"], unit=unit_t(r["unit"])),
                                                               P["h_tr"], P["h_fill"]], trs, "rrrr", escape_header=False),
                            _fill(P["series_cap"], f=_m(ntex(r["factor"], 4, lang))), steps=[])
        elif kind == "mixsolve":
            sv = r["solved"]
            what = {"c": P["mixs_c"], "V": P["mixs_V"], "cf": P["mixs_cf"], "Vf": P["mixs_Vf"]}[sv["what"]]
            what = what.replace("{i}", str((sv["index"] or 0) + 1))
            parts = ", ".join(f"$c_{{{j}}} = {ntex(p['c'], 4, lang)}$, $V_{{{j}}} = {ntex(p['V'], 4, lang)}$\\,mL"
                              for j, p in enumerate(r["parts"], 1))
            txt = _fill(P["mixs"], parts=parts, Vf=_m(ntex(r["V_final"], 4, lang)), cf=ntex(r["c_final"], 4, lang), what=what)
        elif kind == "buffer":
            items = ", ".join(f"{_m(ntex(p['mass_g'], 4, lang))}\\,g {_m(_fu(p['substance']))}" for p in r["parts"])
            tit = ""
            t = r.get("titrant")
            if t:
                amt = (_m(ntex(t["V_mL"], 4, lang)) + r"\,mL " + _fill(r"({c}\,mol/L)", c=_m(ntex(float((it["req"].get("stock") or {}).get("value") or 0), 3, lang)))
                       if t.get("V_mL") is not None else _m(ntex(t["n_mol"] * 1000, 4, lang)) + r"\,mmol")
                tit = _fill(P["buf_tit"], Vt=amt, t=_sp_tex(t["substance"]))
            txt = _fill(P["buf"], pH=_m(_fx(r["pH"], 2, lang)), c=_m(ntex(r["c_total"], 4, lang)),
                        V=_m(ntex(r["V_L"] * 1000, 4, lang)), items=items, tit=tit,
                        T=_m(f"{r['T_C']:g}".replace(".", "{,}" if lang == "de" else ".")),
                        chk=_m(_fx(r["check"]["pH"], 3, lang)), I=_m(ntex(r["check"]["I"], 3, lang)))
            for p in r["parts"]:
                vals.append((_key("puffer-" + p["substance"], used), _fill(P["v_buf"], f=_m(_fu(p["substance"]))),
                             _m(ntex(p["mass_g"], 4, lang) + r"\,\mathrm{g}"), nplain(p["mass_g"], 4, lang) + " g"))
            if steps:
                _worksheet(b, P, lang, r, f"arbeitsblatt-{k}", ("Buffer pH " if lang == "en" else "Puffer pH ") + _m(_fx(r["pH"], 2, lang)), cite)
        elif kind == "gas":
            gp = []
            gi = r.get("ideal")
            if gi:
                names = {"p": "$p$", "V": "$V$", "n": "$n$", "T": "$T$"}
                u = gi["units"]
                sv = gi["solved"]
                others = ", ".join(f"{names[q]} = {_m(ntex(gi['values'][q], 5, lang))}\\,{unit_t(u[q])}"
                                   for q in ("p", "V", "n", "T") if q != sv)
                gp.append(_fill(P["gas_id"], solved=f"{names[sv]} = {_m(ntex(gi['value'], 5, lang))}\\,{unit_t(u[sv])}",
                                vals=others))
            gd = r.get("density")
            if gd:
                gp.append(_fill(P["gas_rho"], f=_sp_tex(it["req"].get("formula") or ""),
                                T=_m(ntex(gd["T_K"], 5, lang)), p=_m(ntex(gd["p_Pa"] / 1000, 5, lang)),
                                rho=_m(ntex(gd["rho_g_L"], 4, lang))))
            gm = r.get("mixture")
            if gm:
                its = "; ".join(f"{_sp_tex(name)} {_m(ntex(c['p'], 4, lang))}\\,{unit_t(gm['p_unit'])}"
                                for name, c in gm["components"].items())
                gp.append(_fill(P["gas_mix"], pt=_m(ntex(gm["p_total"], 5, lang)), pu=unit_t(gm["p_unit"]), items=its))
            if gp:
                txt = " ".join(gp) + " " + P["gas_note"]
        elif kind == "reaction":
            _reaction_block(b, P, lang, it, r, k, tables, cite, vals, used, paras)
            keys += refs_of(r["plan"]) + (refs_of(r["metrics"]) if r.get("metrics") else [])
            continue
        if txt:
            ks = refs_of(r) if kind != "solid" else refs_of(r.get("components", [r])[0]) or refs_of(r)
            keys += ks
            paras.append(_cite_end(txt, ",".join(cite(x) for x in dict.fromkeys(ks))) if ks else txt)
    plans = [p for p in res.get("plans") or [] if p["result"].get("metrics")]
    if plans:
        paras.append(r"\paragraph{%s} %s" % (P["cmp"], P["cmp_text"]))
        cols = [_ptx(p["label"] or f"#{i}") for i, p in enumerate(plans, 1)]
        ms = [p["result"]["metrics"] for p in plans]
        bd_t = [_ptx(m["boundary_text"]) if lang == "de" else
                _ptx(", ".join(_BD_EN[k] for k, v in m["boundary"].items() if v)) for m in ms]
        rows = [[P["r_prod"]] + [_m(ntex(m["m_product_g"], 4, lang)) for m in ms],
                [P["r_basis"]] + [P["basis_iso"] if m["product_basis"] == "isoliert" else P["basis_th"] for m in ms],
                [P["r_in"]] + [_m(ntex(m["m_in_g"], 4, lang)) for m in ms],
                [P["r_E"]] + [_m(ntex(m["E_factor"], 3, lang)) for m in ms],
                [P["r_PMI"]] + [_m(ntex(m["PMI"], 3, lang)) for m in ms],
                [P["r_RME"]] + [_m(ntex(100 * m["RME"], 3, lang)) for m in ms],
                [P["r_S"]] + [_m(ntex(100 * m["solvent_share"], 3, lang)) for m in ms],
                [P["r_AE"]] + [_m(ntex(100 * m["atom_economy"], 3, lang)) if m.get("atom_economy") else "--" for m in ms],
                [P["r_bd"]] + bd_t]
        mk = [x for x in plans[0]["result"]["metrics"]["refs"] if x in REFS]
        b.add_table("ansatzvergleich", booktabs([""] + cols, rows, "l" + "p{3.2cm}" * len(cols), small=True,
                                                escape_header=False), P["cmp_cap"],
                    cites=[",".join(cite(x) for x in mk)] if mk else None, steps=[])
    if paras:
        b.add_text("ansetzen", "\n\n".join(paras) + "\n", P["sec"], steps=[])


def _reaction_block(b, P, lang, it, r, k, tables, cite, vals, used, paras):
    p = r["plan"]
    sp = {t["i"]: t["species"] for t in r["terms"]}
    eq = _eq_latex(p["equation"])
    ref = _m(_fu(sp[p["reference"]])) if p.get("reference") is not None else "--"
    txt = _fill(P["rx_text"], eq=_m(eq), ref=ref, lim=_m(_fu(sp[p["limiting"]])))
    cond = {kk: v for kk, v in (p.get("conditions") or {}).items() if str(v).strip()}
    if cond:
        txt += " " + _fill(P["cond"], c=", ".join(f"{_ptx(kk)} {_ptx(v)}" for kk, v in cond.items()))
    obs = p.get("observed") or {}
    oi = []
    for i, o in obs.items():
        if o.get("kind") == "product":
            oi.append(_fill(P["obs_item"], m=_m(ntex(o["m_g"], 4, lang)), sp=_m(_fu(sp[int(i)])),
                            y=_m(ntex(100 * o["yield"], 3, lang))))
    if oi:
        txt += " " + _fill(P["obs"], items="; ".join(oi))
    pk = [x for x in p.get("refs") or [] if x in REFS]
    paras.append(r"\paragraph{%s} " % P["rx"] + (_cite_end(txt, ",".join(cite(x) for x in pk)) if pk else txt))
    if tables:
        rows = []
        for x in p["reactants"]:
            rows.append([_m(_fu(x["species"])) + (r"\textsuperscript{*}" if x.get("limiting") else ""),
                         P["role"][x["role"]], _m(_frac_tex(x["nu"])), _m(ntex(x["equiv"], 3, lang)),
                         _m(ntex(x["n_mol"] * 1000, 4, lang)), _m(ntex(x["m_g"], 4, lang)) if x.get("m_g") is not None else "--",
                         _m(ntex(x["V_mL"], 4, lang)) if x.get("V_mL") is not None else ""])
        for e in p["extras"]:
            rows.append([_ptx(e["name"]), P["role"][e["role"]], "", (_m(ntex(e["value"], 3, lang)) + r"\,mol\,\%") if e["unit"] == "mol%" else "",
                         _m(ntex(e["n_mol"] * 1000, 4, lang)) if e.get("n_mol") is not None else "",
                         _m(ntex(e["m_g"], 4, lang)) if e.get("m_g") is not None else "",
                         _m(ntex(e["V_mL"], 4, lang)) if e.get("V_mL") is not None else ""])
        for x in p["products"]:
            rows.append([_m(_fu(x["species"])), P["role"]["product"], _m(_frac_tex(x["nu"])), "",
                         _m(ntex(x["n_theor_mol"] * 1000, 4, lang)),
                         _m(ntex(x["m_theor_g"], 4, lang)) if x.get("m_theor_g") is not None else "--", ""])
        lim_note = r"\textsuperscript{*}\," + ("limitierend" if lang == "de" else "limiting")
        b.add_table(f"reaktionsansatz-{k}", booktabs([P["h_sp"], P["h_role"], P["h_nu"], P["h_eq"], P["h_n"], P["h_m"], P["h_V"]],
                                                     rows, "llrrrrr", small=True, escape_header=False),
                    P["rx_cap"], notes=lim_note, cites=[",".join(cite(x) for x in ["ciaaw2024", "ciaaw2021"] if x in REFS)], steps=[])
    m = r.get("metrics")
    if m:
        bd = m["boundary_text"] if lang == "de" else \
            "counted: " + ", ".join(_BD_EN[kk] for kk, v in m["boundary"].items() if v) + \
            ("; not counted: " + ", ".join(_BD_EN[kk] for kk, v in m["boundary"].items() if not v)
             if not all(m["boundary"].values()) else "")
        mt = _fill(P["met"], p=_m(_fu(m["product"])),
                   basis=P["basis_iso"] if m["product_basis"] == "isoliert" else P["basis_th"],
                   mp=_m(ntex(m["m_product_g"], 4, lang)), E=_m(ntex(m["E_factor"], 3, lang)), PMI=_m(ntex(m["PMI"], 3, lang)),
                   RME=_m(ntex(100 * m["RME"], 3, lang)), S=_m(ntex(100 * m["solvent_share"], 3, lang)),
                   ae=_fill(P["met_ae"], ae=_m(ntex(100 * m["atom_economy"], 3, lang))) if m.get("atom_economy") else "",
                   bd=_ptx(bd))
        mk = [x for x in m.get("refs") or [] if x in REFS]
        paras.append(_cite_end(mt, ",".join(cite(x) for x in mk)) + " " + P["met_note"] if mk else mt + " " + P["met_note"])
        for key, lab, v in (("e-faktor", P["v_E"], m["E_factor"]), ("pmi", P["v_PMI"], m["PMI"])):
            vals.append((_key(key, used), lab, _m(ntex(v, 3, lang)), nplain(v, 3, lang)))
        vals.append((_key("rme", used), P["v_RME"], _m(ntex(100 * m["RME"], 3, lang)) + r"\,\%", nplain(100 * m["RME"], 3, lang) + " %"))
    elif r.get("metrics_error"):
        paras.append(r"\textit{%s}" % _ptx(r["metrics_error"]))


# ----------------------------------------------------------------------------- Molekülkarte (ER-401/402)
DT = {
    "de": {"sec": "Molekül", "fig": "Struktur von {n} (gezeichnet im Moleküleditor).",
           "text": "{n} hat die Summenformel {f} und die molare Masse {M}\\,g/mol{cite_aw}. Herkunft des Namens: {src}.",
           "src_coll": "Sammlung des Elementrechners", "src_own": "eigener Stoff", "src_rule": "nach Regeln erzeugt",
           "src_pub": "PubChem, CID {cid}", "src_user": "selbst vergeben", "noname": "Die gezeichnete Struktur",
           "groups": "Erkannte funktionelle Gruppen: {g}.",
           "est": "Geschätzte Werte sind keine Messwerte; sie stammen aus Inkrement- und Gruppenbeitragsverfahren und "
                  "sind in der Tabelle als Schätzung gekennzeichnet.",
           "cap": "Kennwerte der Struktur. Art: exakt (aus der Struktur), abgeleitet (aus anderen Werten), Schätzung "
                  "(Verfahren in der letzten Spalte).",
           "h_q": "Grösse", "h_v": "Wert", "h_k": "Art", "h_s": "Methode / Quelle",
           "exact": "exakt", "calc": "abgeleitet", "est_k": "Schätzung",
           "r_f": "Summenformel (Hill)", "r_M": "Molare Masse", "r_mono": "Monoisotopische Masse", "r_dbe": "Doppelbindungsäquivalente",
           "r_q": "Ladung", "r_hb": "H-Brücken-Donoren / -Akzeptoren", "r_rot": "Drehbare Bindungen", "r_st": "Stereozentren",
           "r_logP": "$\\log P$ (Octanol/Wasser)", "r_logS": "$\\log S$ (Wasser, mol/L)", "r_tpsa": "Polare Oberfläche TPSA",
           "r_Tb": "Siedepunkt (1 atm)", "r_Tm": "Schmelzpunkt", "r_Tc": "Kritische Temperatur", "r_Pc": "Kritischer Druck",
           "r_Vc": "Kritisches Volumen", "r_dfH": "$\\Delta_\\mathrm{f}H^\\circ$(g, 298 K)",
           "r_dfG": "$\\Delta_\\mathrm{f}G^\\circ$(g, 298 K)", "r_S": "$S^\\circ$(g, 298 K)", "r_Cp": "$C_p^\\circ$(g, 298 K)",
           "r_Hvap": "Verdampfungsenthalpie bei $T_\\mathrm{b}$", "r_Hfus": "Schmelzenthalpie",
           "m_hill": "Hill-Schreibweise", "m_dbe": "C $-$ H/2 + N/2 + 1", "m_mono": "häufigstes Isotop je Element",
           "m_count": "Zählregel", "m_inc": "Inkrementverfahren", "m_job": "Gruppenbeiträge (Joback)",
           "m_ben": "Benson-Gruppenadditivität (Vorrang vor Joback)",
           "m_S": "aus $\\Delta_\\mathrm{f}H^\\circ$ und $\\Delta_\\mathrm{f}G^\\circ$ (Joback), $S^\\circ$ der Elemente",
           "ocl": "berechnet im Browser mit OpenChemLib", "v_M": "Molare Masse {f}",
           "src_ion": "Liste gebräuchlicher Ionen des Elementrechners",
           "lw_fig": "Lewis-Formel von {n}{{parts}}.", "lw_lead": "mit", "lw_part": "Freie Elektronen",
           "lw_part_c": "freien Elektronenpaaren", "lw_part_u": "freien und ungepaarten Elektronen", "lw_name": "Lewis-Formel",
           "lw_o": {"elektronen": ("Freie Elektronen als", {"dots": "Punkte", "bars": "Striche"}),
                    "ladung": ("Ladung", {"bracket": "eckige Klammer", "atoms": "an den Atomen", "both": "beides"}),
                    "wasserstoff": ("H-Atome", {"atoms": "einzeln", "symbol": "am Symbol"}),
                    "farbe": ("Farbe", {"black": "schwarz", "element": "nach Element"})},
           "lw_N": "Die Lewis-Formel verteilt {N} Valenzelektronen auf {B} Bindungspaare und {L} freie Elektronenpaare{u}.",
           "lw_0": "Die Lewis-Formel zeigt {B} Bindungspaare und {L} freie Elektronenpaare{u}; d- und f-Elektronen des Metalls "
                   "sind nicht gezeichnet.",
           "lw_u": " sowie {u} ungepaarte(s) Elektron(en)", "lw_over": " Mehr als ein Oktett: {a}.",
           "lw_under": " Weniger als ein Oktett: {a}.", "lw_el": "Elektronen"},
    "en": {"sec": "Molecule", "fig": "Structure of {n} (drawn in the molecule editor).",
           "text": "{n} has the molecular formula {f} and the molar mass {M}\\,g/mol{cite_aw}. Origin of the name: {src}.",
           "src_coll": "Elementrechner collection", "src_own": "own substance", "src_rule": "generated by rules",
           "src_pub": "PubChem, CID {cid}", "src_user": "chosen by the user", "noname": "The drawn structure",
           "groups": "Functional groups recognised: {g}.",
           "est": "Estimated values are not measurements; they come from increment and group-contribution methods and "
                  "are marked as estimates in the table.",
           "cap": "Properties of the structure. Kind: exact (from the structure), derived (from other values), estimate "
                  "(method in the last column).",
           "h_q": "Quantity", "h_v": "Value", "h_k": "Kind", "h_s": "Method / source",
           "exact": "exact", "calc": "derived", "est_k": "estimate",
           "r_f": "Molecular formula (Hill)", "r_M": "Molar mass", "r_mono": "Monoisotopic mass", "r_dbe": "Double-bond equivalents",
           "r_q": "Charge", "r_hb": "H-bond donors / acceptors", "r_rot": "Rotatable bonds", "r_st": "Stereocentres",
           "r_logP": "$\\log P$ (octanol/water)", "r_logS": "$\\log S$ (water, mol/L)", "r_tpsa": "Polar surface area TPSA",
           "r_Tb": "Boiling point (1 atm)", "r_Tm": "Melting point", "r_Tc": "Critical temperature", "r_Pc": "Critical pressure",
           "r_Vc": "Critical volume", "r_dfH": "$\\Delta_\\mathrm{f}H^\\circ$(g, 298 K)",
           "r_dfG": "$\\Delta_\\mathrm{f}G^\\circ$(g, 298 K)", "r_S": "$S^\\circ$(g, 298 K)", "r_Cp": "$C_p^\\circ$(g, 298 K)",
           "r_Hvap": "Enthalpy of vaporisation at $T_\\mathrm{b}$", "r_Hfus": "Enthalpy of fusion",
           "m_hill": "Hill notation", "m_dbe": "C $-$ H/2 + N/2 + 1", "m_mono": "most abundant isotope of each element",
           "m_count": "counting rule", "m_inc": "increment method", "m_job": "group contributions (Joback)",
           "m_ben": "Benson group additivity (preferred over Joback)",
           "m_S": "from $\\Delta_\\mathrm{f}H^\\circ$ and $\\Delta_\\mathrm{f}G^\\circ$ (Joback), $S^\\circ$ of the elements",
           "ocl": "calculated in the browser with OpenChemLib", "v_M": "Molar mass {f}",
           "src_ion": "list of common ions of the Elementrechner",
           "lw_fig": "Lewis structure of {n}{{parts}}.", "lw_lead": "with", "lw_part": "Lone electrons",
           "lw_part_c": "lone pairs", "lw_part_u": "lone pairs and unpaired electrons", "lw_name": "Lewis structure",
           "lw_o": {"elektronen": ("Lone electrons as", {"dots": "dots", "bars": "bars"}),
                    "ladung": ("Charge", {"bracket": "square brackets", "atoms": "at the atoms", "both": "both"}),
                    "wasserstoff": ("H atoms", {"atoms": "drawn singly", "symbol": "at the symbol"}),
                    "farbe": ("Colour", {"black": "black", "element": "by element"})},
           "lw_N": "The Lewis structure places {N} valence electrons in {B} bonding pairs and {L} lone pairs{u}.",
           "lw_0": "The Lewis structure shows {B} bonding pairs and {L} lone pairs{u}; d and f electrons of the metal are "
                   "not drawn.",
           "lw_u": " and {u} unpaired electron(s)", "lw_over": " More than an octet: {a}.",
           "lw_under": " Less than an octet: {a}.", "lw_el": "electrons"},
}


def _lewis_count(d) -> dict | None:
    """Elektronenzählung, wenn der Designer die Lewis-Formel in den Bericht gibt; ohne Zählung (z. B. zu viele Bindungen) None."""
    from . import structure as ST
    lw = d.get("lewis")
    if not isinstance(lw, dict) or not d.get("molfile"):
        return None
    try:
        return ST.lewis_info(ST.lewis_count(str(d["molfile"]), lw.get("h")))
    except ValueError:                                          # MolfileError und LewisError
        return None


def _lewis_figure(b, D, d, lw, name_t):
    from . import structure as ST
    base = ST.lewis_options(d["lewis"].get("options"))
    ids = {"elektronen": "pairs", "ladung": "charge", "wasserstoff": "h", "farbe": "color"}
    has = {"elektronen": lw["lone_pairs"] > 0 and base["pairs"] != "none", "ladung": True, "wasserstoff": True, "farbe": True}
    opts = [{"id": k, "label": lab, "default": base[ids[k]], "choices": list(ch.items())} for k, (lab, ch) in D["lw_o"].items() if has[k]]
    parts = [{"id": "freie-paare", "label": D["lw_part"], "caption": D["lw_part_u"] if lw["unpaired"] else D["lw_part_c"],
              "off": base["pairs"] == "none"}] if lw["lone_pairs"] or lw["unpaired"] else []

    def draw(show=None, options=None):
        o = {**base, **{ids[k]: v for k, v in (options or {}).items() if k in ids}}
        if show is not None and "freie-paare" in show and o["pairs"] == "none":
            o["pairs"] = "dots"                                 # im Bericht eingeschaltet, im Designer aus
        elif show is None and base["pairs"] == "none":
            o["pairs"] = "none"
        return ST.draw_lewis(d["molfile"], d["lewis"].get("h"), o, show=show)
    b.add_figure(draw, "lewis-formel", _fill(D["lw_fig"], n=name_t).replace("{{parts}}", "{parts}"), width="0.5", parts=parts,
                 parts_lead=D["lw_lead"], options=opts, name=D["lw_name"], steps=[], spread=False)


def _design_section(b, lang, d, tables, cite, cite_aw, vals, used):
    from . import design as DZ
    D = DT["en" if lang == "en" else "de"]
    r = DZ.analyze(str(d.get("smiles") or ""))
    if isinstance(used, _Used):
        used.kept["design"] = (r, d.get("ocl") or {})
    names = d.get("names") or {}
    nm = (names.get("en") if lang == "en" else names.get("de")) or names.get("de") or names.get("en") or ""
    src_raw = names.get("src") or ""
    pub = d.get("pub") or {}
    keys_name = []
    if "PubChem" in src_raw and pub.get("cid"):
        src = _fill(D["src_pub"], cid=str(int(pub["cid"])))
        keys_name.append("pubchem2025")
    elif "Regeln" in src_raw or "rules" in src_raw:
        src = D["src_rule"]
        keys_name.append("favre2014")
    elif src_raw == "Sammlung":
        src = D["src_coll"]
    elif src_raw == "eigener Stoff":
        src = D["src_own"]
    elif src_raw == "Ionenliste":
        src = D["src_ion"]
    else:
        src = D["src_user"] if nm else "--"
    if keys_name:
        src += r"~\cite{%s}" % ",".join(cite(k) for k in keys_name)
    try:
        ftex = _m(C.parse_species(r["hill"]).latex()) if r.get("hill") else "--"
    except C.ChemError:
        ftex = tex_escape(r.get("hill") or "--")
    name_t = tex_escape(nm) if nm else D["noname"]
    parts = [_fill(D["text"], n=name_t, f=ftex, M=_m(ntex(r["M"], 6, lang)) if r.get("M") else "--",
                   cite_aw=r"~\cite{%s}" % cite_aw(), src=src)]
    if r.get("groups"):
        parts.append(_fill(D["groups"], g=", ".join(tex_escape(g["de"] if lang == "de" else g.get("en") or g["de"])
                                                    + (f" ($\\times {g['n']}$)" if g.get("n", 1) > 1 else "")
                                                    for g in r["groups"])))
    o = d.get("ocl") or {}
    jb = r.get("joback") or {}
    J = jb.get("values") or {}
    if o.get("logP") is not None or J:
        parts.append(D["est"])
    lw = _lewis_count(d)
    if lw:
        r["lewis"] = lw
        u = _fill(D["lw_u"], u=str(lw["unpaired"])) if lw["unpaired"] else ""
        full = lw["valence"] is not None and not lw["undrawn"]
        s = _fill(D["lw_N"] if full else D["lw_0"], N=str(lw["valence"]), B=str(lw["bonding_pairs"]), L=str(lw["lone_pairs"]), u=u)
        for k in ("over", "under"):
            at = sorted({(x["el"], x["n"]) for x in lw[k]})
            if at:
                s += _fill(D["lw_" + k], a=", ".join(f"{el} ({n} {D['lw_el']})" for el, n in at))
        parts.append(s)
    b.add_text("molekuel", "\n\n".join(parts) + "\n", D["sec"] + (": " + nm if nm else ""), steps=[])
    if d.get("molfile"):
        from . import structure as ST
        molfile = d["molfile"]
        try:
            ST.parse_molfile(molfile)                   # ein unlesbares Molfile gibt keine Abbildung
        except ST.MolfileError:
            pass
        else:
            b.add_figure(lambda show=None, options=None: ST.draw(molfile), "struktur", _fill(D["fig"], n=name_t),
                         width="0.45", cites=[cite("openchemlib")], steps=[])
            if lw:
                _lewis_figure(b, D, d, lw, name_t)
    if tables:
        rows = []

        def row(q, v, kind, srcs="", keys=()):
            s = srcs + (r"~\cite{%s}" % ",".join(cite(k) for k in keys) if keys else "")
            rows.append([q, v, {"x": D["exact"], "calc": D["calc"], "est": r"\textit{%s}" % D["est_k"]}[kind], s])
        row(D["r_f"], ftex, "x", D["m_hill"])
        if r.get("M"):
            row(D["r_M"], _m(ntex(r["M"], 6, lang)) + r"\,g/mol", "x", "", ("ciaaw2024",))
        if r.get("mono") is not None:
            row(D["r_mono"], _m(_fx(r["mono"], 5, lang)) + r"\,u", "x", D["m_mono"], ("ame2020",))
        if r.get("dbe") is not None:
            row(D["r_dbe"], _m(ntex(r["dbe"], 3, lang)), "x", D["m_dbe"])
        if r.get("charge"):
            row(D["r_q"], _m(str(r["charge"])), "x")
        if o.get("hbd") is not None:
            row(D["r_hb"], f"{int(o['hbd'])} / {int(o.get('hba') or 0)}", "x", D["m_count"] + ", " + D["ocl"], ("openchemlib",))
        if o.get("rot") is not None:
            row(D["r_rot"], str(int(o["rot"])), "x", D["ocl"], ("openchemlib",))
        if o.get("stereo"):
            row(D["r_st"], str(int(o["stereo"])), "x", D["ocl"], ("openchemlib",))
        if o.get("logP") is not None:
            row(D["r_logP"], _m(_fx(float(o["logP"]), 2, lang)), "est", D["m_inc"] + ", " + D["ocl"], ("sander2015", "openchemlib"))
        if o.get("logS") is not None:
            row(D["r_logS"], _m(_fx(float(o["logS"]), 2, lang)), "est", D["ocl"], ("sander2015", "openchemlib"))
        if o.get("tpsa") is not None:
            row(D["r_tpsa"], _m(_fx(float(o["tpsa"]), 1, lang)) + r"\,\AA$^2$", "est", D["ocl"], ("ertl2000", "openchemlib"))
        BV = (r.get("benson") or {}).get("values") or {}
        for k, lab in (("dfH_g", "r_dfH"), ("S_g", "r_S"), ("Cp_g", "r_Cp")):
            x = BV.get(k) or {}
            if x.get("v") is not None:
                row(D[lab], _m(_fx(x["v"], 1, lang)) + r"\," + tex_escape(x.get("u") or ""), "est", D["m_ben"],
                    ("domalski1993", "benson1969"))
        jk = ("joback1987", "joback_wiki")
        for k, lab in (("Tb", "r_Tb"), ("Tm", "r_Tm"), ("Tc", "r_Tc")):
            v = (J.get(k) or {}).get("v")
            if v is not None:
                row(D[lab], _m(_fx(v, 1, lang)) + r"\,K", "est", D["m_job"], jk)
        for k, lab in (("Pc", "r_Pc"), ("Vc", "r_Vc"), ("dfH_g", "r_dfH"), ("dfG_g", "r_dfG"), ("S_g", "r_S"),
                       ("Cp_g", "r_Cp"), ("Hvap", "r_Hvap"), ("Hfus", "r_Hfus")):
            x = J.get(k) or {}
            if x.get("v") is None:
                continue
            u = tex_escape(x.get("u") or "")
            if k == "S_g":
                row(D[lab], _m(_fx(x["v"], 1, lang)) + r"\," + u, "calc", D["m_S"], ("cox1989",))
            else:
                row(D[lab], _m(_fx(x["v"], 1, lang)) + r"\," + u, "est", D["m_job"], jk)
        b.add_table("molekuel-kennwerte", booktabs([D["h_q"], D["h_v"], D["h_k"], D["h_s"]], rows, "llll", small=True,
                                                  escape_header=False), D["cap"], steps=[])
    if r.get("M"):
        vals.append((_key("molmasse-struktur", used), _fill(D["v_M"], f=ftex), _m(ntex(r["M"], 6, lang) + r"\ \mathrm{g\,mol^{-1}}"),
                     nplain(r["M"], 6, lang) + " g/mol"))


# ----------------------------------------------------------------------------- Kernchemie (ER-606)
NT = {
    "de": {"sec": "Kernchemie",
           "q": "Q-Wert des {mode}-Zerfalls von {P} zu {D} aus den Atommassen: $Q = [{f}]\\,c^2 = {Q}$\\,MeV ($\\pm {u}$\\,keV){imp}.",
           "imp": "; der Zerfall ist energetisch nicht möglich",
           "eqn": "Kerngleichung {e}: Art {mt}; Kernladungs- und Massenzahl sind erhalten ($Z = {Z}$, $A = {A}$).",
           "eqn_q": " Aus den Atommassen folgt $Q = {Q}$\\,MeV ($\\pm {u}$\\,keV).",
           "eqn_it": "Q entspricht der Anregungsenergie des Isomers und folgt nicht aus Grundzustandsmassen.",
           "rx": "Kernreaktion", "sf": "Spontanspaltung",
           "b": "Bindungsenergie von {N}: $B = {B}$\\,MeV, je Nukleon ${BA}$\\,MeV (Massendefekt ${dm}$\\,u).",
           "d": "Zerfallsgesetz {nuc}mit $T_{1/2} = {T}$: $\\lambda = {lam}\\,\\mathrm{s^{-1}}$, nach $t = {t}$ verbleiben "
                "${f}\\,\\%$; Aktivität ${A0}$\\,Bq $\\rightarrow$ ${A}$\\,Bq.",
           "spec": " Spezifische Aktivität $a = \\lambda N_\\mathrm{A}/M = {a}\\,\\mathrm{Bq/g}$.",
           "c": "Zerfallskette ab {P} (Bateman-Lösung, Hauptzweige): {m}.",
           "eq": " {txt} (Verhältnis der Halbwertszeiten ${r}$).",
           "c_fig": "Anzahl der Kerne der Kette ab {P} über der Zeit (Bateman-Lösung).", "ax_t": "t in {u}", "ax_N": "N",
           "c14": "Konventionelles $^{14}$C-Alter aus F$^{14}$C = ${F}$: ${t}$\\,a BP (Libby-Halbwertszeit 5568\\,a); mit "
                  "5730\\,a ${tc}$\\,a. Ein Kalenderalter erfordert eine Kalibrierung (IntCal20).",
           "kar": "K--Ar-Alter aus $^{40}$Ar$^*$/$^{40}$K = ${R}$: ${t}$\\,Mio.\\,a.",
           "arar": "Ar--Ar-Alter mit $J = {J}$ und $R = {R}$: ${t}$\\,Mio.\\,a.",
           "upb": "U--Pb-Alter: {items}.", "u206": "$^{206}$Pb/$^{238}$U ${t}$\\,Mio.\\,a",
           "u207": "$^{207}$Pb/$^{235}$U ${t}$\\,Mio.\\,a",
           "rbsr": "Rb--Sr-Isochrone ({n} Proben): Steigung ${m}$, ($^{87}$Sr/$^{86}$Sr)$_0 = {b}$, Alter ${t} \\pm {u}$\\,Mio.\\,a.",
           "pat": "Isotopenmuster von {f}.", "pat_cap": "Isotopenmuster von {f} (grösster Peak = 100).",
           "h_A": "Nominalmasse", "h_m": "exakte Masse in u", "h_rel": "rel. Intensität",
           "enr": "Mittlere Atommasse des Gemischs ({c}): ${M}$\\,u.",
           "v_Q": "Q-Wert {P} ({mode})", "v_BA": "Bindungsenergie je Nukleon {N}", "v_a": "Spezifische Aktivität {N}",
           "v_age": "Alter ({m})"},
    "en": {"sec": "Nuclear chemistry",
           "q": "Q-value of the {mode} decay of {P} to {D} from atomic masses: $Q = [{f}]\\,c^2 = {Q}$\\,MeV ($\\pm {u}$\\,keV){imp}.",
           "imp": "; the decay is energetically forbidden",
           "eqn": "Nuclear equation {e}: type {mt}; charge and mass numbers are conserved ($Z = {Z}$, $A = {A}$).",
           "eqn_q": " The atomic masses give $Q = {Q}$\\,MeV ($\\pm {u}$\\,keV).",
           "eqn_it": "Q equals the excitation energy of the isomer and does not follow from ground-state masses.",
           "rx": "nuclear reaction", "sf": "spontaneous fission",
           "b": "Binding energy of {N}: $B = {B}$\\,MeV, per nucleon ${BA}$\\,MeV (mass defect ${dm}$\\,u).",
           "d": "Decay law {nuc}with $T_{1/2} = {T}$: $\\lambda = {lam}\\,\\mathrm{s^{-1}}$; after $t = {t}$, ${f}\\,\\%$ remain; "
                "activity ${A0}$\\,Bq $\\rightarrow$ ${A}$\\,Bq.",
           "spec": " Specific activity $a = \\lambda N_\\mathrm{A}/M = {a}\\,\\mathrm{Bq/g}$.",
           "c": "Decay chain from {P} (Bateman solution, main branches): {m}.",
           "eq": " {txt} (ratio of half-lives ${r}$).",
           "c_fig": "Number of nuclei in the chain from {P} over time (Bateman solution).", "ax_t": "t in {u}", "ax_N": "N",
           "c14": "Conventional $^{14}$C age from F$^{14}$C = ${F}$: ${t}$\\,a BP (Libby half-life 5568\\,a); with 5730\\,a "
                  "${tc}$\\,a. A calendar age requires calibration (IntCal20).",
           "kar": "K--Ar age from $^{40}$Ar$^*$/$^{40}$K = ${R}$: ${t}$\\,Ma.",
           "arar": "Ar--Ar age with $J = {J}$ and $R = {R}$: ${t}$\\,Ma.",
           "upb": "U--Pb ages: {items}.", "u206": "$^{206}$Pb/$^{238}$U ${t}$\\,Ma", "u207": "$^{207}$Pb/$^{235}$U ${t}$\\,Ma",
           "rbsr": "Rb--Sr isochron ({n} samples): slope ${m}$, ($^{87}$Sr/$^{86}$Sr)$_0 = {b}$, age ${t} \\pm {u}$\\,Ma.",
           "pat": "Isotope pattern of {f}.", "pat_cap": "Isotope pattern of {f} (largest peak = 100).",
           "h_A": "Nominal mass", "h_m": "Exact mass in u", "h_rel": "Rel. intensity",
           "enr": "Mean atomic mass of the mixture ({c}): ${M}$\\,u.",
           "v_Q": "Q-value {P} ({mode})", "v_BA": "Binding energy per nucleon {N}", "v_a": "Specific activity {N}",
           "v_age": "Age ({m})"},
}
_EQ_EN = {"secular": "Secular equilibrium", "transient": "Transient equilibrium", "none": "No equilibrium"}
_EQ_DE = {"secular": "Säkulares Gleichgewicht", "transient": "Transientes Gleichgewicht", "none": "Kein Gleichgewicht"}
_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
_NX = {"–": "--", "−": "-", "→": r"$\rightarrow$", "≈": r"$\approx$", "≤": r"$\le$", "λ": r"$\lambda$", "α": r"$\alpha$",
       "β": r"$\beta$", "⁻": r"$^-$", "⁺": r"$^+$"}


def _ntx(s) -> str:
    """Hinweistexte aus labcalc.nuclear (²⁰⁶Pb, ⁴⁰Ar, –, →) -> Latin-1-LaTeX."""
    s = re.sub(r"([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "$^{%s}$" % m.group(1).translate(_SUP), str(s))
    return _ptx("".join(_NX.get(ch, ch) for ch in s))
_MODE_TEX = {"A": r"$\alpha$", "B-": r"$\beta^-$", "B+": r"$\beta^+$", "EC": "EC", "n": "n", "p": "p"}


def _nuc_tex(k: str) -> str:
    m = re.fullmatch(r"(\d+)([A-Za-z]+)", k)
    return r"$^{%s}\mathrm{%s}$" % (m.group(1), m.group(2)) if m else tex_escape(k)


_PT_TEX = {"α": r"$\alpha$", "alpha": r"$\alpha$", "β-": r"$\beta^-$", "β⁻": r"$\beta^-$", "beta-": r"$\beta^-$",
           "β": r"$\beta^-$", "e-": r"$e^-$", "e⁻": r"$e^-$", "e": r"$e^-$", "β+": r"$\beta^+$", "β⁺": r"$\beta^+$",
           "beta+": r"$\beta^+$", "e+": r"$e^+$", "e⁺": r"$e^+$", "ν": r"$\nu$", "nu": r"$\nu$", "v": r"$\nu$",
           "ν̄": r"$\bar{\nu}$", "antinu": r"$\bar{\nu}$", "anti-nu": r"$\bar{\nu}$", "γ": r"$\gamma$",
           "gamma": r"$\gamma$", "n": "n", "p": "p"}


def _nuc_eq_tex(eq: str) -> str:
    """Kerngleichung als LaTeX-Text: Nuklide mit Massenzahl hochgestellt, Teilchen griechisch."""
    from labcalc import nuclear as N

    def term(t):
        t = t.strip()
        m = re.fullmatch(r"(\d+)\s*(\S+)", t)
        pre = ""
        if m and (m.group(2) in _PT_TEX):
            pre, t = m.group(1) + r"\,", m.group(2)
        if t in _PT_TEX or t.lower() in _PT_TEX:
            return pre + (_PT_TEX.get(t) or _PT_TEX[t.lower()])
        k = N.key(t)
        iso = bool(re.fullmatch(r"[A-Za-z]{1,2}-?\d+m\d?", t))
        s = _nuc_tex(k)
        return pre + (s.replace("}", r"\mathrm{m}}", 1) if iso else s)
    sides = re.split(r"\s*(?:->|→|=>|=)\s*", eq.strip())
    return r" $\rightarrow$ ".join(" + ".join(term(x) for x in re.split(r"\s+\+\s+", s) if x.strip()) for s in sides)


def _nuc_part(key: str) -> str:
    return "n." + re.sub(r"[^A-Za-z0-9]", "", key)


def _nuc_plain(key: str) -> str:
    """'90Sr' -> '⁹⁰Sr' (Name in der Liste und in Legendenzeilen, ohne LaTeX)."""
    m = re.match(r"(\d+)(.*)", key)
    return m.group(1).translate(_SUP_OUT) + m.group(2) if m else key


def _hl_plain(s, lang: str) -> str:
    """NUBASE-Text '28.91 y (0.03)' -> '28,91 a'."""
    v, _, u = str(s).partition(" ")
    u = u.split(" ")[0]
    return ((v.replace(".", ",") if lang == "de" else v) + " " + {"y": "a"}.get(u, u)).strip()


def _chain_parts(F, lang, r, mem, fac):
    """Teile der Abbildung einer Zerfallskette, Legendenzeilen und die Halbwertszeiten im gezeichneten Zeitbereich."""
    tmax = max(r["times_s"]) / fac
    unstable = [m for m in mem if m.get("half_life") and not m.get("stable")]
    half = [(m["key"], m["T_half_s"] / fac) for m in unstable if m.get("T_half_s") and m["T_half_s"] / fac <= tmax]
    rows = [("k.t12", F["l_kt"], _fill(F["k_t12"], n=_nuc_plain(m["key"]), v=_hl_plain(m["half_life"], lang))) for m in unstable]
    e = r.get("equilibrium")
    if e:
        txt = (_EQ_DE if lang == "de" else _EQ_EN)[e["kind"]]
        ratio = e.get("ratio")
        rows.append(("k.gg", F["l_gg"], _fill(F["k_gg"], txt=txt, r=nplain(ratio, 3, lang)) if ratio and math.isfinite(ratio) else txt))
    parts = [{"id": _nuc_part(m["key"]), "label": _nuc_plain(m["key"]), "group": F["g_nuc"]} for m in mem]
    if half:
        parts.append({"id": "t12", "label": F["l_t12"], "group": F["g_marks"], "off": True, "note": F["n_t12"]})
    return parts + _key_parts(rows, F["g_keys"]), rows, half


def _chain_figure(P, lang, r, mem, u, fac, rows, half):
    """Kerne der Kette über der Zeit als Funktion (labcompose)."""
    def draw(show=None, options=None):
        labstyle.use_agg()
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(5.6, 3.2))
        colour = {}
        for j, m in enumerate(mem):
            line = ax.plot([t / fac for t in r["times_s"]], [row[j] for row in r["N"]], lw=1.6,
                           label="$^{%s}$%s" % (re.match(r"\d+", m["key"]).group(), re.sub(r"^\d+", "", m["key"])))
            _part(line, _nuc_part(m["key"]))
            colour[m["key"]] = line[0].get_color()
        ax.set_xlabel(_fill(P["ax_t"], u=u))
        ax.set_ylabel(P["ax_N"])
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)
        if _on(show, "t12"):
            for key, t in half:
                if _nuc_part(key) in show:
                    labstyle.layer(ax.axvline(t, color=colour[key], ls="--", lw=0.9), "t12")
        if _key_rows(ax, rows, show):
            _rows_legend(ax)
        fig.tight_layout()
        return fig
    return draw


def _nuclear_section(b, lang, res, tables, cite, vals, used):
    P = NT["en" if lang == "en" else "de"]
    paras, keys, extra, dsx = [], [], "", ""
    YR = 365.2422 * 86400
    for k, it in enumerate(res.get("nuclear") or [], 1):
        kind, r = it["kind"], it["result"]
        if kind == "q":
            f = r["formula"].replace("−", "-").replace("ₑ", "_e").replace("ₙ", "_n")
            f = re.sub(r"M\((\d+)([A-Za-z]+)\)", lambda m: r"M(^{%s}\mathrm{%s})" % (m.group(1), m.group(2)), f)
            f = f.replace("M(⁴He)", r"M(^{4}\mathrm{He})").replace("M(¹H)", r"M(^{1}\mathrm{H})").replace("2m_e", "2m_\\mathrm{e}")
            paras.append(_fill(P["q"], mode=_MODE_TEX.get(r["mode"], r["mode"]), P=_nuc_tex(r["parent"]),
                               D=_nuc_tex(r["daughter"]), f=f, Q=ntex(r["Q_MeV"], 6, lang), u=ntex(r["u_MeV"] * 1000, 2, lang),
                               imp="" if r["possible"] else P["imp"]))
            keys += ["ame2020", "codata2022", "krane"]
            vals.append((_key(f"q-{r['parent']}-{r['mode']}", used), _fill(P["v_Q"], P=_nuc_tex(r["parent"]), mode=_MODE_TEX.get(r["mode"], r["mode"])),
                         _m(ntex(r["Q_MeV"], 6, lang) + r"\,\mathrm{MeV}"), nplain(r["Q_MeV"], 6, lang) + " MeV"))
        elif kind == "equation":
            mt = {"reaction": P["rx"], "IT": "IT", "SF": P["sf"], "2B-": r"$2\beta^-$"}.get(r["mode"]) or \
                _MODE_TEX.get(r["mode"], r["mode"])
            txt = _fill(P["eqn"], e=_nuc_eq_tex(r["equation"]), mt=mt, Z=r["Z"], A=r["A"])
            if r.get("Q_MeV") is not None:
                txt += _fill(P["eqn_q"], Q=ntex(r["Q_MeV"], 6, lang), u=ntex(r["u_MeV"] * 1000, 2, lang))
            else:
                txt += " " + P["eqn_it"]
            paras.append(txt)
            keys += ["ame2020", "codata2022", "krane"]
        elif kind == "binding":
            paras.append(_fill(P["b"], N=_nuc_tex(r["key"]), B=ntex(r["B_MeV"], 6, lang), BA=ntex(r["B_per_A_MeV"], 5, lang),
                               dm=ntex(r["mass_defect_u"], 6, lang)))
            keys += ["ame2020", "codata2022"]
            vals.append((_key(f"ba-{r['key']}", used), _fill(P["v_BA"], N=_nuc_tex(r["key"])),
                         _m(ntex(r["B_per_A_MeV"], 5, lang) + r"\,\mathrm{MeV}"), nplain(r["B_per_A_MeV"], 5, lang) + " MeV"))
        elif kind == "decay":
            u = r.get("t_unit") or "a"
            fac = {"s": 1, "min": 60, "h": 3600, "d": 86400, "a": YR}[u]
            nuc = (it["req"].get("nuclide") or "").strip()
            sp = r.get("specific")
            txt = _fill(P["d"], nuc=(_nuc_tex(sp["key"]) + " ") if sp else "",
                        T=ntex(r["T_half_s"] / fac, 5, lang) + r"\,\mathrm{%s}" % u, lam=ntex(r["lambda_s"], 4, lang),
                        t=ntex(r["t_s"] / fac, 4, lang) + r"\,\mathrm{%s}" % u, f=ntex(100 * r["fraction"], 4, lang),
                        A0=ntex(r["A0_Bq"], 4, lang), A=ntex(r["A_Bq"], 4, lang))
            if sp:
                txt += _fill(P["spec"], a=ntex(sp["a_Bq_g"], 4, lang))
                vals.append((_key(f"a-{sp['key']}", used), _fill(P["v_a"], N=_nuc_tex(sp["key"])),
                             _m(ntex(sp["a_Bq_g"], 4, lang) + r"\,\mathrm{Bq/g}"), nplain(sp["a_Bq_g"], 4, lang) + " Bq/g"))
            paras.append(txt)
            keys += ["nubase2020", "krane"] + (["ame2020"] if nuc else [])
        elif kind == "chain":
            mem = r["members"]
            def _hl(s):          # NUBASE-Text "28.91 y (0.03)" -> "28,91 a"
                v, _, u = str(s).partition(" ")
                u = {"y": "a"}.get(u.split(" ")[0], u.split(" ")[0])
                return (v.replace(".", ",") if lang == "de" else v) + r"\," + tex_escape(u)
            ms = r" $\rightarrow$ ".join(_nuc_tex(m["key"]) + (" (%s)" % _hl(m["half_life"]) if m.get("half_life") and
                                                               not m.get("stable") else "") for m in mem)
            txt = _fill(P["c"], P=_nuc_tex(mem[0]["key"]), m=ms)
            e = r.get("equilibrium")
            if e:
                eqt = (_EQ_DE if lang == "de" else _EQ_EN)[e["kind"]]
                txt += _fill(P["eq"], txt=eqt, r=ntex(e["ratio"], 3, lang)) if e.get("ratio") else " " + eqt + "."
            paras.append(txt)
            keys += ["nubase2020", "bateman1910", "krane"]
            u = r.get("t_unit") or "d"
            fac = {"s": 1, "min": 60, "h": 3600, "d": 86400, "a": YR}[u]
            F = CF["en" if lang == "en" else "de"]
            fig_parts, rows, half = _chain_parts(F, lang, r, mem, fac)
            b.add_figure(_chain_figure(P, lang, r, mem, u, fac, rows, half), f"kette-{k}",
                         _fill(P["c_fig"], P=_nuc_tex(mem[0]["key"])),
                         cites=[",".join(cite(x) for x in ("nubase2020", "bateman1910"))], parts=fig_parts, steps=[])
            used_c: set = set()
            cols = [f"N_{_col(m['key'], j, used_c)}" for j, m in enumerate(mem, 1)]
            _fig_data(b, f"kette-{k}", lang,
                      f"Anzahl der Kerne der Kette ab {_nuc_tex(mem[0]['key'])} über der Zeit (Bateman-Lösung), je Nuklid eine Spalte.",
                      f"Number of nuclei in the chain from {_nuc_tex(mem[0]['key'])} over time (Bateman solution), one column per nuclide.",
                      [f"t_{u}"] + cols,
                      [[_dcell(t / fac)] + [_dcell(row[j]) for j in range(len(mem))] for t, row in zip(r["times_s"], r["N"])],
                      {f"t_{u}": f"$t$ [{u}]", **{c: f"$N$({_nuc_tex(m['key'])})" for c, m in zip(cols, mem)}},
                      {"x": f"t_{u}", "y": cols[0]})
        elif kind == "dating":
            m = r["method"]
            if m == "c14":
                paras.append(_fill(P["c14"], F=ntex(r["F14C"], 4, lang), t=ntex(round(r["age_BP"]), 6, lang),
                                   tc=ntex(round(r["age_cambridge_a"]), 6, lang)))
                age = r["age_BP"]
            elif m in ("kar", "arar"):
                paras.append(_fill(P[m], R=ntex(r["R"], 4, lang), J=ntex(r.get("J") or 0, 4, lang), t=ntex(r["age_a"] / 1e6, 4, lang)))
                age = r["age_a"]
            elif m == "upb":
                items = []
                if r.get("age_206_a") is not None:
                    items.append(_fill(P["u206"], t=ntex(r["age_206_a"] / 1e6, 4, lang)))
                if r.get("age_207_a") is not None:
                    items.append(_fill(P["u207"], t=ntex(r["age_207_a"] / 1e6, 4, lang)))
                paras.append(_fill(P["upb"], items="; ".join(items)))
                age = r.get("age_206_a") or r.get("age_207_a")
            else:
                paras.append(_fill(P["rbsr"], n=len(r["residuals"]), m=ntex(r["slope"], 5, lang), b=ntex(r["intercept"], 6, lang),
                                   t=ntex(r["age_a"] / 1e6, 4, lang), u=ntex(r["u_age_a"] / 1e6, 2, lang)))
                age = r["age_a"]
                dsx = _ds_note(r, lang)                     # DP-12: Isochronen-Punkte aus einem Datensatz
            if lang == "de":
                extra = " " + " ".join(r"\textit{%s}" % _ntx(n) for n in r.get("notes") or [])
            keys += [x for x in r.get("refs") or []]
            vals.append((_key(f"alter-{m}", used), _fill(P["v_age"], m=m.upper()), _m(ntex(age, 5, lang) + r"\,\mathrm{a}"),
                         nplain(age, 5, lang) + " a"))
        elif kind == "pattern":
            ftx = _sp_tex(str(r["formula"]).translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")))
            paras.append(_fill(P["pat"], f=ftx))
            keys += ["nubase2020", "ame2020"]
            if tables:
                rows = [[str(p["A"]), _m(ntex(p["mass_u"], 7, lang)), _m(ntex(p["rel"], 4, lang))] for p in r["peaks"]]
                b.add_table(f"isotopenmuster-{k}", booktabs([P["h_A"], P["h_m"], P["h_rel"]], rows, "rrr", escape_header=False),
                            _fill(P["pat_cap"], f=ftx), cites=[",".join(cite(x) for x in ("nubase2020", "ame2020"))], steps=[])
        elif kind == "enriched":
            c = ", ".join(f"{_nuc_tex(kk)} {nplain(100 * v, 4, lang)}\\,\\%" for kk, v in r["fractions"].items())
            paras.append(_fill(P["enr"], c=c, M=ntex(r["M"], 7, lang)))
            keys += ["ame2020"]
        ks = [x for x in dict.fromkeys(keys) if x in REFS]
        if paras and ks:
            paras[-1] = _cite_end(paras[-1], ",".join(cite(x) for x in ks))
        if paras and extra.strip():
            paras[-1] += extra
        if paras and dsx:
            paras[-1] += dsx
        keys, extra, dsx = [], "", ""
    if paras:
        b.add_text("kernchemie", "\n\n".join(paras) + "\n", P["sec"], steps=[])


# ----------------------------------------------------------------------------- Elektrochemie (EC-3, EC-8)
def _ctex(s: str) -> str:
    """Redoxpaar oder Formel als Mathe: Cu2+/Cu -> Cu^{2+}/Cu, Zn(OH)2 -> Zn(OH)_{2}."""
    t = re.sub(r"(\d*[+\-])(?=/|$|,|\))", lambda m: "^{%s}" % m.group(1), str(s))
    t = re.sub(r"(?<=[A-Za-z)])(\d+)(?![\d+\-])", r"_{\1}", t)
    return r"$\mathrm{" + t + "}$"


def _echem_section(b, lang, res, cite):
    from labcalc import potentials as P
    en = lang == "en"
    names = P.electrodes()
    bar = lambda s: tex_escape(str(s)).replace("|", r"\textbar{}").replace("‖", r"\textbar{}\textbar{}")   # noqa: E731
    el = lambda k: bar(names.get(k, {}).get("en" if en else "de", k.upper()))   # noqa: E731
    paras = []
    for it in res.get("echem") or []:
        kind, r = it["kind"], it["result"]
        T = ntex(r.get("T", 298.15) - 273.15 if kind != "convert" else r["from"]["T"] - 273.15, 3, lang)
        if kind == "convert":
            fr, to = r["from"], r["to"]
            s = (f"Potential conversion: {_m(ntex(r['E_in'], 4, lang))}\\,V against {el(fr['ref'])} "
                 f"($E = {ntex(fr['E'], 4, lang)}$\\,V vs SHE) is {_m(ntex(r['E'], 4, lang))}\\,V against {el(to['ref'])} "
                 f"($E = {ntex(to['E'], 4, lang)}$\\,V vs SHE) at {T}\\,\\textdegree C." if en else
                 f"Umrechnung des Potentials: {_m(ntex(r['E_in'], 4, lang))}\\,V gegen {el(fr['ref'])} "
                 f"($E = {ntex(fr['E'], 4, lang)}$\\,V gegen SHE) sind {_m(ntex(r['E'], 4, lang))}\\,V gegen {el(to['ref'])} "
                 f"($E = {ntex(to['E'], 4, lang)}$\\,V gegen SHE) bei {T}\\,\\textdegree C.")
            if not r.get("T_corrected"):
                s += (" For one of the electrodes no temperature coefficient is on record; its 25\\,\\textdegree C value is used." if en else
                      " Für eine der Elektroden ist kein Temperaturkoeffizient hinterlegt; ihr Wert bei 25\\,\\textdegree C wird verwendet.")
        elif kind == "nernst":
            ph = r.get("pH")
            s = (f"Nernst equation for {_ctex(r['couple'])} ($E^\\circ = {ntex(r['E0'], 4, lang)}$\\,V, $n = {r['n']}$) at {T}\\,\\textdegree C "
                 f"with $a_\\mathrm{{Ox}} = {ntex(r['a_ox'], 4, lang)}$, $a_\\mathrm{{Red}} = {ntex(r['a_red'], 4, lang)}$"
                 + (f" and pH {ntex(ph, 3, lang)}" if ph is not None else "") + f": $E = {ntex(r['E'], 4, lang)}$\\,V vs SHE." if en else
                 f"Nernst-Gleichung für {_ctex(r['couple'])} ($E^\\circ = {ntex(r['E0'], 4, lang)}$\\,V, $n = {r['n']}$) bei {T}\\,\\textdegree C "
                 f"mit $a_\\mathrm{{Ox}} = {ntex(r['a_ox'], 4, lang)}$, $a_\\mathrm{{Red}} = {ntex(r['a_red'], 4, lang)}$"
                 + (f" und pH {ntex(ph, 3, lang)}" if ph is not None else "") + f": $E = {ntex(r['E'], 4, lang)}$\\,V gegen SHE.")
            if r.get("nu_ox", 1) != 1 or r.get("nu_red", 1) != 1:
                s += (f" The activities enter with their stoichiometric numbers, $\\nu_\\mathrm{{Ox}} = {r['nu_ox']}$ and $\\nu_\\mathrm{{Red}} = {r['nu_red']}$." if en else
                      f" Die Aktivitäten gehen mit ihren Stöchiometriezahlen ein, $\\nu_\\mathrm{{Ox}} = {r['nu_ox']}$ und $\\nu_\\mathrm{{Red}} = {r['nu_red']}$.")
            if r.get("estimate"):
                s += " $E^\\circ$ is an estimate in the source." if en else " $E^\\circ$ ist in der Quelle ein Schätzwert."
        elif kind == "cell":
            sp = r["E"] > 0
            s = (f"Cell {bar(r['notation'])} at {T}\\,\\textdegree C: left (anode) {_ctex(r['left']['couple'])} "
                 f"$E_\\mathrm{{L}} = {ntex(r['left']['E'], 4, lang)}$\\,V, right (cathode) {_ctex(r['right']['couple'])} "
                 f"$E_\\mathrm{{R}} = {ntex(r['right']['E'], 4, lang)}$\\,V; $E_\\mathrm{{cell}} = {ntex(r['E'], 4, lang)}$\\,V, "
                 f"$n = {r['n']}$, $\\Delta_r G = {ntex(r['dG_kJ'], 4, lang)}$\\,kJ/mol "
                 + ("(runs spontaneously as written)." if sp else "(does not run spontaneously as written).") if en else
                 f"Zelle {bar(r['notation'])} bei {T}\\,\\textdegree C: links (Anode) {_ctex(r['left']['couple'])} "
                 f"$E_\\mathrm{{L}} = {ntex(r['left']['E'], 4, lang)}$\\,V, rechts (Kathode) {_ctex(r['right']['couple'])} "
                 f"$E_\\mathrm{{R}} = {ntex(r['right']['E'], 4, lang)}$\\,V; $E_\\mathrm{{Zelle}} = {ntex(r['E'], 4, lang)}$\\,V, "
                 f"$n = {r['n']}$, $\\Delta_r G = {ntex(r['dG_kJ'], 4, lang)}$\\,kJ/mol "
                 + ("(läuft wie geschrieben freiwillig ab)." if sp else "(läuft wie geschrieben nicht freiwillig ab)."))
        elif kind == "battery" and r.get("mode") == "cell":
            c, a = r["rows"]
            nm = lambda m: tex_escape(m["en" if en else "de"])   # noqa: E731
            basis = {"practical": ("practical", "praktischen"), "theoretical": ("theoretical", "theoretischen")}[r["basis"]][0 if en else 1]
            s = (f"Lithium-ion cell on paper: cathode {nm(c)} ({ntex(c['E'], 3, lang)}\\,V vs Li/Li$^+$), anode {nm(a)} "
                 f"({ntex(a['E'], 3, lang)}\\,V); $U = {ntex(r['U'], 3, lang)}$\\,V, with the {basis} capacities "
                 f"$Q = {ntex(r['Q'], 4, lang)}$\\,mAh/g of both active materials (balanced, mass ratio anode/cathode "
                 f"{ntex(r['m_ratio'], 3, lang)}) and $W = {ntex(r['Wh_kg'], 4, lang)}$\\,Wh/kg. A real cell with electrolyte, "
                 "separator, current collectors and housing reaches roughly a third to a half of this." if en else
                 f"Lithium-Ionen-Zelle auf dem Papier: Kathode {nm(c)} ({ntex(c['E'], 3, lang)}\\,V gegen Li/Li$^+$), Anode {nm(a)} "
                 f"({ntex(a['E'], 3, lang)}\\,V); $U = {ntex(r['U'], 3, lang)}$\\,V, mit den {basis} Kapazitäten "
                 f"$Q = {ntex(r['Q'], 4, lang)}$\\,mAh/g beider Aktivmaterialien (ausgeglichen, Massenverhältnis Anode/Kathode "
                 f"{ntex(r['m_ratio'], 3, lang)}) und $W = {ntex(r['Wh_kg'], 4, lang)}$\\,Wh/kg. Eine reale Zelle mit Elektrolyt, "
                 "Separator, Stromableitern und Gehäuse erreicht etwa ein Drittel bis die Hälfte davon.")
        elif kind == "battery":
            s = (f"Theoretical specific capacity of {_ctex(r['formula'])} ($M = {ntex(r['M'], 5, lang)}$\\,g/mol, "
                 f"$n = {ntex(r['n'], 3, lang)}$): $Q = nF/(3{{.}}6\\,M) = {ntex(r['mAh_g'], 4, lang)}$\\,mAh/g" if en else
                 f"Theoretische spezifische Kapazität von {_ctex(r['formula'])} ($M = {ntex(r['M'], 5, lang)}$\\,g/mol, "
                 f"$n = {ntex(r['n'], 3, lang)}$): $Q = nF/(3{{,}}6\\,M) = {ntex(r['mAh_g'], 4, lang)}$\\,mAh/g")
            if r.get("U") is not None:
                s += (f"; at {ntex(r['U'], 3, lang)}\\,V $W = {ntex(r['Wh_kg'], 4, lang)}$\\,Wh/kg" if en else
                      f"; bei {ntex(r['U'], 3, lang)}\\,V $W = {ntex(r['Wh_kg'], 4, lang)}$\\,Wh/kg")
            s += "."
        elif kind == "plating":
            s = (f"Electroplating of {_ctex(r['formula'])} after Faraday ($n = {ntex(r['n'], 3, lang)}$, $I = {ntex(r['I'], 4, lang)}$\\,A, "
                 f"$A = {ntex(r['A'], 4, lang)}$\\,cm$^2$, $\\rho = {ntex(r['rho'], 4, lang)}$\\,g/cm$^3$, current efficiency "
                 f"{ntex(100 * r['eta'], 3, lang)}\\,\\%)" if en else
                 f"Galvanische Abscheidung von {_ctex(r['formula'])} nach Faraday ($n = {ntex(r['n'], 3, lang)}$, $I = {ntex(r['I'], 4, lang)}$\\,A, "
                 f"$A = {ntex(r['A'], 4, lang)}$\\,cm$^2$, $\\rho = {ntex(r['rho'], 4, lang)}$\\,g/cm$^3$, Stromausbeute "
                 f"{ntex(100 * r['eta'], 3, lang)}\\,\\%)")
            bits = []
            if r.get("t") is not None:
                bits.append((f"after {ntex(r['t'] / 60, 4, lang)}\\,min $m = {ntex(r['m'] * 1000, 4, lang)}$\\,g and $d = {ntex(r['d'] * 1e6, 4, lang)}$\\,$\\mu$m" if en else
                             f"nach {ntex(r['t'] / 60, 4, lang)}\\,min $m = {ntex(r['m'] * 1000, 4, lang)}$\\,g und $d = {ntex(r['d'] * 1e6, 4, lang)}$\\,$\\mu$m"))
            if r.get("t_for_d") is not None:
                bits.append((f"{ntex(r['t_for_d'] / 60, 4, lang)}\\,min for the target thickness" if en else
                             f"{ntex(r['t_for_d'] / 60, 4, lang)}\\,min für die Zielschichtdicke"))
            s += ": " + "; ".join(bits) + "." + (" Uniform thickness assumed." if en else " Gleichmässige Schichtdicke angenommen.")
        else:
            continue
        ks = [x for x in dict.fromkeys(list(r.get("refs") or []) + list(r.get("src") or [])) if x in REFS]
        paras.append(_cite_end(s, ",".join(cite(x) for x in ks)) if ks else s)
    if paras:
        b.add_text("elektrochemie", "\n\n".join(paras) + "\n", "Electrochemistry" if en else "Elektrochemie", steps=[])


# ----------------------------------------------------------------------------- Kinetik (ER-703/704)
KT = {
    "de": {"sec": "Kinetik", "conv": "Die Geschwindigkeitskonstante ist über $-\\mathrm{d}[\\mathrm{A}]/\\mathrm{d}t = k\\,[\\mathrm{A}]^n$ definiert.",
           "arr": "Arrhenius-Auswertung von {n} Messpunkten ({T1}--{T2}\\,K): lineare Regression von $\\ln k$ gegen $1/T$ "
                  "ergibt $E_\\mathrm{a} = ({Ea} \\pm {uEa})$\\,kJ/mol und $\\ln A = {lnA} \\pm {ulnA}$ ($A = {A}${unit}), "
                  "$R^2 = {r2}$; Unsicherheiten als Standardfehler (1\\,$\\sigma$).",
           "ey": "Eyring-Auswertung von {n} Messpunkten ({T1}--{T2}\\,K, $\\kappa = 1$): $\\Delta H^\\ddagger = ({H} \\pm {uH})$\\,kJ/mol, "
                 "$\\Delta S^\\ddagger = ({S} \\pm {uS})$\\,J/(mol\\,K), $R^2 = {r2}$.",
           "ord": "Reaktionsordnung aus {n} Konzentrations-Zeit-Werten: am besten passt Ordnung {o} mit $k = {k} \\pm {uk}${unit} "
                  "und $c_0 = {c0}$; Auswahl nach der kleinsten Restabweichung in $c$ (Ordnung 0/1/2: {rms}).",
           "sim": "Simulation {lab} mit {par}; analytische Lösung, Kontrolle mit Runge-Kutta 4. Ordnung "
                  "(grösste Abweichung {dev}).",
           "th": " Halbwertszeit $t_{1/2} = {t}$.", "tb": " Maximum von B bei $t = {t}$.",
           "src": " Quelle von $E_\\mathrm{a}$: {s}.",
           "f_arr": "Arrhenius-Auftragung{parts}.", "f_ey": "Eyring-Auftragung{parts}.", "f_line": "Regressionsgerade", "f_res_ln": "Residuen von $\\ln k$ (unten)",
           "f_ord": "Konzentration gegen Zeit{parts}.", "f_law": "angepasstem Gesetz der Ordnung {o}", "f_res": "Residuen (unten)",
           "f_sim": "Simulierter Konzentrationsverlauf: {lab}.",
           "t_cap": "Kinetische Kenngrössen mit Standardfehler (1\\,$\\sigma$).",
           "h_q": "Grösse", "h_v": "Wert", "h_u": "Standardfehler",
           "v_Ea": "Aktivierungsenergie $E_\\mathrm{a}$", "v_A": "Präexponentieller Faktor $A$",
           "v_H": "Aktivierungsenthalpie $\\Delta H^\\ddagger$", "v_S": "Aktivierungsentropie $\\Delta S^\\ddagger$",
           "v_k": "Geschwindigkeitskonstante $k$", "v_n": "Reaktionsordnung", "v_t": "Halbwertszeit",
           "ax_c": "$c$", "ax_t": "$t$", "ax_res": "Residuum",
           "p_lab": "Punkte im Ausgleich", "p_txt": " Nicht im Ausgleich: Nr. {list}.",
           "p_hint": "Gilt für diese Abbildung. Tabellen und Kennwerte im Bericht bleiben beim Ausgleich über alle Punkte.",
           "p_none": "Mit diesen Punkten ist kein Ausgleich möglich"},
    "en": {"sec": "Kinetics", "conv": "The rate constant is defined by $-\\mathrm{d}[\\mathrm{A}]/\\mathrm{d}t = k\\,[\\mathrm{A}]^n$.",
           "arr": "Arrhenius analysis of {n} data points ({T1}--{T2}\\,K): linear regression of $\\ln k$ on $1/T$ gives "
                  "$E_\\mathrm{a} = ({Ea} \\pm {uEa})$\\,kJ/mol and $\\ln A = {lnA} \\pm {ulnA}$ ($A = {A}${unit}), "
                  "$R^2 = {r2}$; uncertainties are standard errors (1\\,$\\sigma$).",
           "ey": "Eyring analysis of {n} data points ({T1}--{T2}\\,K, $\\kappa = 1$): $\\Delta H^\\ddagger = ({H} \\pm {uH})$\\,kJ/mol, "
                 "$\\Delta S^\\ddagger = ({S} \\pm {uS})$\\,J/(mol\\,K), $R^2 = {r2}$.",
           "ord": "Reaction order from {n} concentration-time values: order {o} fits best with $k = {k} \\pm {uk}${unit} "
                  "and $c_0 = {c0}$; chosen by the smallest residual in $c$ (order 0/1/2: {rms}).",
           "sim": "Simulation {lab} with {par}; analytic solution, checked with fourth-order Runge-Kutta "
                  "(largest deviation {dev}).",
           "th": " Half-life $t_{1/2} = {t}$.", "tb": " B peaks at $t = {t}$.", "src": " Source of $E_\\mathrm{a}$: {s}.",
           "f_arr": "Arrhenius plot{parts}.", "f_ey": "Eyring plot{parts}.", "f_line": "regression line", "f_res_ln": "residuals of $\\ln k$ (below)",
           "f_ord": "Concentration versus time{parts}.", "f_law": "the fitted order-{o} law", "f_res": "residuals (below)",
           "f_sim": "Simulated concentration course: {lab}.",
           "t_cap": "Kinetic parameters with standard errors (1\\,$\\sigma$).",
           "h_q": "Quantity", "h_v": "Value", "h_u": "Standard error",
           "v_Ea": "Activation energy $E_\\mathrm{a}$", "v_A": "Pre-exponential factor $A$",
           "v_H": "Enthalpy of activation $\\Delta H^\\ddagger$", "v_S": "Entropy of activation $\\Delta S^\\ddagger$",
           "v_k": "Rate constant $k$", "v_n": "Reaction order", "v_t": "Half-life",
           "ax_c": "$c$", "ax_t": "$t$", "ax_res": "Residual",
           "p_lab": "Points in the fit", "p_txt": " Not in the fit: no. {list}.",
           "p_hint": "Applies to this figure. Tables and values in the report keep the fit through all points.",
           "p_none": "No fit is possible with these points"},
}
_SIM_EN = {"0": "A → P, zeroth order", "1": "A → P, first order", "2": "A → P, second order",
           "2AB": "A + B → P, second order", "consec": "A → B → C, consecutive first order",
           "rev": "A ⇌ B, reversible first order"}


_SUPX = str.maketrans("⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹", "-+0123456789")


def _unit_tex(u: str) -> str:
    """Einheit wie 's⁻¹' oder 'L mol⁻¹ s⁻¹' -> Latin-1-LaTeX."""
    s = re.sub(r"([⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "\x00%s\x01" % m.group(1).translate(_SUPX), str(u))
    s = tex_escape(s).replace("\x00", "$^{").replace("\x01", "}$")
    return s.replace("·", r"$\cdot$")


_DS_T = {"de": (" Messwerte aus dem Datensatz ,,{t}`` (Freigabe {id}, Version {v}, {m}): {cols}; umgerechnet in die "
                "Einheiten der Auswertung{drop}.", "live", "gepinnt", "; {n} Zeile(n) ausgelassen (ausgeschlossen oder leer)"),
         "en": (" Data from the dataset ``{t}'' (share {id}, version {v}, {m}): {cols}; converted to the units of the "
                "analysis{drop}.", "live", "pinned", "; {n} row(s) left out (excluded or empty)")}


def _ds_note(r: dict, lang: str) -> str:
    """DP-12: Satz zur Herkunft einer Messreihe aus einem Datensatz (Freigabe-ID, Version, live/gepinnt, Spalten)."""
    o = r.get("dataset")
    if not isinstance(o, dict) or not o.get("id"):
        return ""
    txt, live, pin, drop = _DS_T["en" if lang == "en" else "de"]
    names, units = o.get("names") or {}, o.get("units") or {}
    cols = ", ".join(f"{_ntx(names.get(k) or k)} ({_unit_tex(units[k]) if units.get(k) else '1'})" for k in (o.get("cols") or {}))
    return _fill(txt, t=_ntx(o.get("title") or ""), id=tex_escape(o["id"]), v=int(o.get("version") or 0),
                 m=pin if o.get("mode") == "pin" else live, cols=cols or "--",
                 drop=_fill(drop, n=int(o["dropped"])) if o.get("dropped") else "")


def _kin_fig(lang):
    labstyle.use_agg()
    import matplotlib.pyplot as plt
    fig, (ax, ar) = plt.subplots(2, 1, figsize=(6.0, 3.8), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    if lang == "de":
        from matplotlib.ticker import FuncFormatter
        fm = FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",").replace("-", "−"))
        for a in (ax, ar):
            a.yaxis.set_major_formatter(fm)
            a.xaxis.set_major_formatter(fm)
    return plt, fig, ax, ar


FL_T = {
    "de": {"sec": "Adiabate Flammentemperatur", "ox": {"air": "Luft (21\\,\\% O$_2$, 79\\,\\% N$_2$)", "O2": "reinem O$_2$"},
           "txt": "Für {f} mit {ox} bei $\\varphi = {phi}$ und $T_0 = {T0}$\\,K folgt aus der Energiebilanz bei konstantem Druck "
                  "$\\sum_\\mathrm{E} n_i\\,H_i(T_0) = \\sum_\\mathrm{P} n_i\\,H_i(T_\\mathrm{ad})$ mit $C_p(T)$ aus NASA-7-Polynomen "
                  "die adiabate Flammentemperatur $T_\\mathrm{ad} = {T}$\\,K. Angenommen ist vollständige Verbrennung zu "
                  "CO$_2$ und H$_2$O(g) ohne Dissoziation und ohne Wärmeverluste; oberhalb von etwa 2000\\,K liegt der Wert "
                  "deshalb zu hoch (bei Methan/Luft rund 100\\,K über dem Gleichgewichtswert).",
           "cap": "Produkte der vollständigen Verbrennung je mol Brennstoff.", "h_p": "Produkt", "h_n": "$n$ in mol",
           "h_x": "Stoffmengenanteil", "v": "Adiabate Flammentemperatur"},
    "en": {"sec": "Adiabatic flame temperature", "ox": {"air": "air (21\\,\\% O$_2$, 79\\,\\% N$_2$)", "O2": "pure O$_2$"},
           "txt": "For {f} with {ox} at $\\varphi = {phi}$ and $T_0 = {T0}$\\,K, the constant-pressure energy balance "
                  "$\\sum_\\mathrm{R} n_i\\,H_i(T_0) = \\sum_\\mathrm{P} n_i\\,H_i(T_\\mathrm{ad})$ with $C_p(T)$ from NASA-7 polynomials "
                  "gives the adiabatic flame temperature $T_\\mathrm{ad} = {T}$\\,K. Complete combustion to CO$_2$ and H$_2$O(g) is "
                  "assumed, without dissociation or heat loss; above about 2000\\,K the value is therefore too high (about "
                  "100\\,K above the equilibrium value for methane/air).",
           "cap": "Products of complete combustion per mol of fuel.", "h_p": "Product", "h_n": "$n$ in mol",
           "h_x": "Mole fraction", "v": "Adiabatic flame temperature"},
}


def _flame_text(b, lang, r, tables, cite, vals, used, j):
    P = FL_T["en" if lang == "en" else "de"]
    ks = [x for x in r.get("refs") or [] if x in REFS]
    cs = ",".join(cite(x) for x in ks)
    f = _m(C.parse_species(r["fuel"]).latex())
    txt = _fill(P["txt"], f=f, ox=P["ox"][r["oxidant"]], phi=_fx(r["phi"], 2, lang), T0=_fx(r["T0"], 2, lang),
                T=_fx(r["T_ad"], 0, lang))
    b.add_text(f"flammentemperatur-{j}", _cite_end(txt, cs) + "\n", P["sec"], steps=[])
    if tables:
        rows = [[_m(C.parse_species(p["species"]).latex()), _m(ntex(p["n"], 4, lang)), _m(ntex(p["x"], 4, lang))]
                for p in r["products"]]
        b.add_table(f"flammentemperatur-{j}", booktabs([P["h_p"], P["h_n"], P["h_x"]], rows, "lrr", escape_header=False),
                    P["cap"], cites=[cs] if cs else None, steps=[])
    vals.append((_key(f"Tad-{j}", used), P["v"], _m(_fx(r["T_ad"], 0, lang) + r"\,\mathrm{K}"), _fxp(r["T_ad"], 0, lang) + " K"))


def _ion_tex(s: str) -> str:
    """'Ca2+', 'CO3^2-', 'Fe³⁺' -> $\\mathrm{CO_{3}}^{2-}$."""
    from labcalc import speciation as SP
    t = s.strip().translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-"))
    z = SP._charge(t)
    base = re.sub(r"\^?\d*[+-]\d*$", "", t) if z else t
    base = re.sub(r"(\d+)", r"_{\1}", base)
    sup = "" if not z else "^{%s%s}" % (abs(z) if abs(z) > 1 else "", "+" if z > 0 else "-")
    return r"$\mathrm{%s}%s$" % (base, sup)


def _spz_I_text(r, lang) -> str:
    """Satzende zur Ionenstärke der Konstanten: ohne Vorgabe wie tabelliert, sonst gemessen, umgerechnet oder übernommen."""
    en = lang == "en"
    if r.get("I") is None:
        return "constants at their ionic strength." if en else "Konstanten bei ihrer Ionenstärke."
    src = list((r.get("src") or {}).values()) + list((r.get("lig_src") or {}).values()) + ([r["src_MHL"]] if r.get("src_MHL") else [])
    modes = [s.get("I_mode") for s in src]
    I = f"$I = {ntex(r['I'], 3, lang)}$\\,mol/L"
    words = (("measured", "measured at this ionic strength", "bei dieser Ionenstärke gemessen"),
             ("converted", "converted with the Davies equation", "mit der Davies-Gleichung umgerechnet"),
             ("nearest", "taken unchanged from the nearest ionic strength", "unverändert von der nächsten Ionenstärke übernommen"))
    part = ", ".join(f"{modes.count(m)} " + (e if en else d) for m, e, d in words if modes.count(m))
    return (f"constants for {I}: {part}." if en else f"Konstanten für {I}: {part}.")


def _speciation_section(b, lang, r, cite, vals, used, tables=True):
    if r.get("mode") == "multi":
        return _equilibria_section(b, lang, r, cite, tables)
    en = lang == "en"
    ks = [x for x in r.get("refs") or [] if x in REFS]
    cs = ",".join(cite(x) for x in ks)
    mt = _ion_tex(r["metal"])
    lt = _ion_tex(r["ligand"]) if re.search(r"[-+⁺⁻]$", r["ligand"].strip()) or re.fullmatch(r"[A-Z][A-Za-z0-9]*", r["ligand"].strip()) \
        else _ntx(r["ligand"])
    bet = ", ".join(r"$\lg\beta_{%s} = %s$" % (n, _fx(v, 2, lang)) for n, v in r["betas"].items())
    if en:
        txt = (f"Species distribution of {mt} with {lt} ($c_\\mathrm{{M}} = {ntex(r['c_M'], 3, lang)}$\\,mol/L"
               + (f", $c_\\mathrm{{L}} = {ntex(r['c_L'], 3, lang)}$\\,mol/L" if r.get("c_L") else "")
               + f") from the stability constants {bet} and the ligand protonation constants; the pH is set (buffered). "
               f"Largest relative mass-balance residual {_m(ntex(r['max_residual'], 2, lang))}; the charge balance is closed by "
               "buffer and counter-ions. Mononuclear complexes only; " + _spz_I_text(r, lang))
    else:
        txt = (f"Speziesverteilung von {mt} mit {lt} ($c_\\mathrm{{M}} = {ntex(r['c_M'], 3, lang)}$\\,mol/L"
               + (f", $c_\\mathrm{{L}} = {ntex(r['c_L'], 3, lang)}$\\,mol/L" if r.get("c_L") else "")
               + f") aus den Stabilitätskonstanten {bet} und den Protonierungskonstanten des Liganden; der pH ist "
               f"vorgegeben (gepuffert). Grösster relativer Rest der Massenbilanzen {_m(ntex(r['max_residual'], 2, lang))}; "
               "die Ladungsbilanz gleichen Puffer und Gegenionen aus. Nur einkernige Komplexe; " + _spz_I_text(r, lang))
    b.add_text("speziation", _cite_end(txt, cs) + "\n", "Speciation" if en else "Speziation", steps=[])
    F = CF["en" if en else "de"]
    fig_parts, rows, pkas = _speciation_parts(F, lang, r)
    cap = (f"Species distribution of {mt} with {lt} versus pH." if en else f"Speziesverteilung von {mt} mit {lt} über dem pH.")
    b.add_figure(_speciation_figure(F, lang, r, rows, pkas), "speziation", cap, cites=[cs] if cs else None,
                 parts=fig_parts, steps=[])
    ns = [r0["n"] for r0 in r["points"][0]["rows"]]
    names = ["M" if n == 0 else ("MHL" if n == "MHL" else ("ML" if n == 1 else f"ML{n}")) for n in ns]
    texs = ["M" if n == 0 else ("MHL" if n == "MHL" else ("ML" if n == 1 else f"ML$_{{{n}}}$")) for n in ns]
    _fig_data(b, "speziation", lang,
              f"Speziesverteilung von {mt} mit {lt}: Anteil jeder Spezies am Metall über dem pH.",
              f"Species distribution of {mt} with {lt}: fraction of the metal in each species versus pH.",
              ["pH"] + [f"x_{s}" for s in names],
              [[_dcell(p["pH"])] + [_dcell(p["rows"][i]["frac"]) for i in range(len(ns))] for p in r["points"]],
              {"pH": "pH", **{f"x_{s}": ("Fraction of metal: " if en else "Anteil am Metall: ") + t for s, t in zip(names, texs)}},
              {"x": "pH", "y": f"x_{names[0]}"})


_EQ_T = {
    "de": {"sec": "Gleichgewichte mit Fällung", "cols": ["Spezies", r"$\lg\beta$", "Definition", "Tabellenwert", "$I$ [mol/L]"],
           "solids": {"fresh": "frisch gefällte (löslichste tabellierte) Formen", "stable": "stabilste tabellierte Formen", "none": "keine Niederschläge"},
           "c_M": "Konstanten der Spezies von {m}: $\\lg\\beta$ für $p\\,\\mathrm{M} + q\\,\\mathrm{L} + h\\,\\mathrm{H^+}$; (s): Niederschlag. Die Tabellenwerte sind mit den übrigen Zeilen auf $\\mathrm{M}$, $\\mathrm{L}$ und $\\mathrm{H^+}$ zurückgeführt.",
           "c_L": "Wasser und Protonierung der Liganden: $\\lg\\beta$ für $q\\,\\mathrm{L} + h\\,\\mathrm{H^+}$; (s): Niederschlag.",
           "rows": ["Metallion", "$c$ [mol/L]", "gelöst [mol/L]", "gelöst [\\%]", "an Liganden [\\%]", "gefällt [\\%]", "Fällung ab pH", "ohne Liganden ab pH", "Maskierungsfaktor"],
           "c_R": "Zusammensetzung bei pH {pH} und Beginn der Fällung.", "y": "Anteil an {m}", "yp": "Anteil gefällt",
           "f_m": "Verteilung von {m} auf die Spezies über dem pH.", "f_p": "Gefällter Anteil jedes Metallions über dem pH.",
           "d_m": "Anteil jeder Spezies an {m} über dem pH; alle Spezies, (s) ist ein Niederschlag.",
           "d_p": "Gefällter Anteil jedes Metallions über dem pH, mit und ohne Liganden.", "part": "Anteil an {m}: ", "pp": "Gefällt: ", "pb": "Gefällt ohne Liganden: ",
           "l_at": "pH der Auswertung", "l_on": "Beginn der Fällung", "k_on": "Fällung ab pH {v}", "l_win": "Trennfenster", "k_win": "{a} gefällt, {b} gelöst: pH {v}",
           "l_bare": "ohne Liganden", "minor": "Nicht gezeichnet (unter 1 \\%): {n} Spezies; sie stehen in den Daten.", "input": "eigene Eingabe", "star": "* Mit der Davies-Gleichung auf die gewählte Ionenstärke umgerechnet."},
    "en": {"sec": "Equilibria with precipitation", "cols": ["Species", r"$\lg\beta$", "Definition", "Table value", "$I$ [mol/L]"],
           "solids": {"fresh": "freshly precipitated (most soluble tabulated) forms", "stable": "most stable tabulated forms", "none": "no precipitates"},
           "c_M": "Constants of the species of {m}: $\\lg\\beta$ for $p\\,\\mathrm{M} + q\\,\\mathrm{L} + h\\,\\mathrm{H^+}$; (s): precipitate. The table values are brought to $\\mathrm{M}$, $\\mathrm{L}$ and $\\mathrm{H^+}$ with the other rows.",
           "c_L": "Water and protonation of the ligands: $\\lg\\beta$ for $q\\,\\mathrm{L} + h\\,\\mathrm{H^+}$; (s): precipitate.",
           "rows": ["Metal ion", "$c$ [mol/L]", "dissolved [mol/L]", "dissolved [\\%]", "bound to ligands [\\%]", "precipitated [\\%]", "precipitates from pH", "without ligands from pH", "masking factor"],
           "c_R": "Composition at pH {pH} and onset of precipitation.", "y": "Fraction of {m}", "yp": "Fraction precipitated",
           "f_m": "Distribution of {m} over its species versus pH.", "f_p": "Precipitated fraction of each metal ion versus pH.",
           "d_m": "Fraction of {m} in each species versus pH; all species, (s) is a precipitate.",
           "d_p": "Precipitated fraction of each metal ion versus pH, with and without ligands.", "part": "Fraction of {m}: ", "pp": "Precipitated: ", "pb": "Precipitated without ligands: ",
           "l_at": "pH of the evaluation", "l_on": "Onset of precipitation", "k_on": "precipitates from pH {v}", "l_win": "Separation window", "k_win": "{a} precipitated, {b} dissolved: pH {v}",
           "l_bare": "without ligands", "minor": "Not drawn (below 1 \\%): {n} species; they are in the data.", "input": "own input", "star": "* Converted to the chosen ionic strength with the Davies equation."},
}
_DEF_SUB = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def _def_tex(s) -> str:
    """A definition of NIST SRD 46 ([M₂(H-₁L)L][H]/[M]²[L]) as LaTeX math."""
    s = str(s or "").replace(".", "").replace("^", "")
    s = re.sub(r"(-?)([₀-₉]+)", lambda m: "_{" + m.group(1) + m.group(2).translate(_DEF_SUB) + "}", s)
    s = re.sub(r"([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "^{" + m.group(1).translate(_SUP) + "}", s)
    s = re.sub(r"[%&#$\\]", "", s)
    return r"$\mathrm{" + s.encode("latin-1", "ignore").decode("latin-1") + "}$"


def _eq_src(P, lang, e) -> list:
    """Definition, table value and ionic strength of a constant (three cells; * = converted): the definition that adds this
    species. The constants of the other species in that definition stand in their own rows."""
    x = e["src"][0]
    if x.get("I_mode") == "input":
        return [P["input"], "", ""]
    return [_def_tex(x["def"]), _m(_fx(x["value_src"], 2, lang)),
            _m(ntex(x["I"], 2, lang) + ("^{*}" if x.get("I_mode") == "converted" else "")) if x.get("I") is not None else "--"]


def _eq_lab(s) -> str:
    return "$" + CT.sp_math(s["name"]) + "$" + ("(s)" if "form" in s else "")


def _eq_series(r, i) -> list:
    """[(Spezies oder Niederschlag, Anteile am Metall i je pH)]."""
    M, n = r["metals"][i], len(r["species"])
    out = []
    for k, s in enumerate(r["species"] + r["solids"]):
        if s["metal"] == i:
            out.append((s, [s["p"] * (p["c"][k] if k < n else p["solids"][k - n]) / M["c"] for p in r["points"]]))
    return out


def _ph_range(e, lang) -> str:
    return f"{'≤ ' if e[2] else ''}{_fxp(e[0], 2, lang)}–{'≥ ' if e[3] else ''}{_fxp(e[1], 2, lang)}"


def _and(xs, en) -> str:
    return xs[0] if len(xs) < 2 else ", ".join(xs[:-1]) + (" and " if en else " und ") + xs[-1]


def _onset_text(rs, lang, en) -> str:
    """Beginn der Fällung: pH, „<“ am Rand des Bereichs, Strich ohne Fällung."""
    return "; ".join((r"$\le$ " if e[2] else "") + f"${_fx(e[0], 2, lang)}$" for e in rs) or "--"


# ----------------------------------------------------------------------------- Gehaltsbestimmung (labcalc.assay)
def assay_formulas(it, lang) -> list[str]:
    """Die Formeln der Bestimmung, nur mit den Grössen, die eingegeben sind."""
    f = r"f\,c" if it.get("f", 1) != 1 else "c"
    dv = r"\left(V - V_{\mathrm{b}}\right)" if it.get("blank") else "V"
    al = r"\,\frac{V_{\mathrm{s}}}{V_{\mathrm{a}}}" if it.get("V_s") else ""
    if it["kind"] == "standard":
        pur = r"\,P" if it.get("P", 100) != 100 else ""
        nS = (r"\frac{m%s}{M}" % pur if it["by"] == "m" else r"c_{\mathrm{S}}\,V_{\mathrm{S}}%s" % pur) + (r"\,\frac{V_{\mathrm{a}}}{V_{\mathrm{s}}}" if it.get("V_s") else "")
        return [r"n_{\mathrm{S}} = " + nS, r"c = \frac{n_{\mathrm{S}}}{r\,%s}" % dv] + ([r"f = \frac{c}{c_{\mathrm{nom}}}"] if it.get("titer") else [])
    if it["kind"] == "gravimetry":
        dm = r"\left(m_{\mathrm{F}} - m_{\mathrm{b}}\right)" if it.get("blank") else r"m_{\mathrm{F}}"
        out = [r"m = F\,%s%s" % (dm, al), r"F = r\,\frac{M}{M_{\mathrm{F}}}"]
        return out + ([r"w = \frac{m}{m_{\mathrm{P}}}"] if it["quantity"] == "w" else [r"c = \frac{m}{M\,V_{\mathrm{P}}}"] if it["quantity"] == "c" else [r"n = \frac{m}{M}"])
    if it["back"]:
        n = (r"n = r\,r_{\mathrm{R}}\,%s\left(V_{\mathrm{b}} - V\right)%s" % (f + r"\," if f else "", al)) if it.get("blank_given") else \
            r"n = r\left(c_{\mathrm{R}}\,V_{\mathrm{R}} - r_{\mathrm{R}}\,%s\,V\right)%s" % (f, al)
    else:
        n = r"n = r\,%s\,%s%s" % (f, dv, al)
    return [n] + ([r"w = \frac{n\,M}{m_{\mathrm{P}}}"] if it["quantity"] == "w" else [r"c = \frac{n}{V_{\mathrm{P}}}"] if it["quantity"] == "c" else [])


def _assay_section(b, lang, r, tables, cite):
    """Je Bestimmung Verfahren, Gleichungen, Formel, Ergebnis mit Statistik und die Tabelle der Einzelwerte; am Schluss die Summe."""
    en = lang == "en"
    tr = lambda de, e: e if en else de                                                       # noqa: E731
    items = [x for x in r["items"] if not x.get("error")]
    n4 = lambda v, d=4: ntex(v, d, lang)                                                     # noqa: E731
    for it, key in ((x, x["key"]) for x in items):
        dg = lambda k, d=4, it=it: n4(it[k], (it.get("digits") or {}).get(k, d))             # an input with the digits typed      # noqa: E731
        A, kind = f"${it['analyte_tex']}$", it["kind"]
        T = f"${it.get('form_tex') or it.get('titrant_tex')}$"
        u = {"%": r"\,\%", "mol/L": r"\,mol/L", "mmol": r"\,mmol"}[it["unit"]]
        s = []
        al = (tr(f" Je Bestimmung ${dg('V_a')}$\\,mL aus ${dg('V_s')}$\\,mL Probelösung.", f" Each run took ${dg('V_a')}$\\,mL of ${dg('V_s')}$\\,mL sample solution.")
              if it.get("V_s") else "")
        ms = {x["m_s"] for x in it["runs"] if x.get("m_s") is not None}
        if len(ms) == 1:                                                    # different masses stand in the table
            m = f"${'m' if kind == 'standard' else 'm_\\mathrm{P}'} = {n4(ms.pop(), ((it['runs'][0].get('digits') or {}).get('m_s') or (5,))[0])}$\\,g."
            al = tr(" Einwaage ", " Mass of the standard " if kind == "standard" else " Sample mass ") + m + al
        if it.get("V_P") is not None:
            al = tr(" Probevolumen ", " Sample volume ") + f"$V_\\mathrm{{P}} = {dg('V_P')}$\\,mL." + al
        if it.get("by") == "cV":
            al = (tr(f" Urtiterlösung: ${dg('V_S')}$\\,mL mit $c_\\mathrm{{S}} = {dg('c_S', 5)}$\\,mol/L.",
                     f" Standard solution: ${dg('V_S')}$\\,mL with $c_\\mathrm{{S}} = {dg('c_S', 5)}$\\,mol/L.")) + al
        if kind == "standard":
            s.append(tr(f"Die Konzentration von {T} wurde gegen den Urtiter {A} bestimmt", f"The concentration of {T} was determined against the primary standard {A}")
                     + (tr(f" (Reinheit ${dg('P', 5)}$\\,\\%)", f" (purity ${dg('P', 5)}$\\,\\%)") if it["P"] != 100 else "") + "." + al)
        elif kind == "gravimetry":
            s.append(tr(f"{A} wurde gravimetrisch als {T} bestimmt.", f"{A} was determined gravimetrically as {T}.") + al)
        elif it["back"]:
            R = f"${it['excess_tex']}$"
            s.append(tr(f"{A} wurde durch Rücktitration bestimmt: {R} im Überschuss", f"{A} was determined by back titration: {R} in excess")
                     + (f" (${dg('V_R')}$\\,mL, ${dg('c_R')}$\\,mol/L)" if it.get("V_R") and it.get("c_R") else "")
                     + tr(f", der Rest titriert mit {T} ($c = {dg('c_T')}$\\,mol/L).", f", the rest titrated with {T} ($c = {dg('c_T')}$\\,mol/L).") + al)
            if it.get("blank_given"):
                s.append(tr(f"Die Menge des Reagenzes folgt aus dem Blindversuch ohne Probe ($V_\\mathrm{{b}} = {dg('blank')}$\\,mL).",
                            f"The amount of reagent follows from the blank run without a sample ($V_\\mathrm{{b}} = {dg('blank')}$\\,mL)."))
        else:
            s.append(tr(f"{A} wurde mit {T} ($c = {dg('c_T')}$\\,mol/L) titriert.", f"{A} was titrated with {T} ($c = {dg('c_T')}$\\,mol/L).") + al)
        if it.get("f", 1) != 1 and kind != "standard":
            s.append(tr(f"Titer $f = {dg('f', 5)}$.", f"Titre $f = {dg('f', 5)}$."))
        if it.get("blank") and not it["back"]:
            s.append(tr("Blindwert ", "Blank ") + (f"$m_\\mathrm{{b}} = {n4(1000 * it['blank'], (it.get('digits') or {}).get('blank', 4))}$\\,mg." if kind == "gravimetry" else f"$V_\\mathrm{{b}} = {dg('blank')}$\\,mL."))
        body = [" ".join(s)]
        for q, rt, (x, y) in ((it["ratio"], "r", (A, f"${it['excess_tex']}$" if it["back"] else T)),
                              (it.get("ratio_back"), r"r_{\mathrm{R}}", (f"${it.get('excess_tex')}$", T))):
            if not q:
                continue
            for st in q["steps"]:
                body.append(r"\[ %s \]" % st["latex"])
            lk = ", ".join(q["links"])
            lk = " " + tr(f"({_uni_text(lk)} verbindet die Gleichungen)", f"({_uni_text(lk)} links the equations)") if lk else ""
            why = {"equations": tr("Aus den Gleichungen", "From the equations") if len(q["steps"]) > 1 else tr("Aus der Gleichung", "From the equation"),
                   "formula": tr("Aus den Formeln", "From the formulas"), "manual": tr("Vorgegeben ist", "Given is")}[q["how"]]
            body.append(f"{why}{lk}" + tr(" folgt " if q["how"] != "manual" else " ", " it follows that " if q["how"] != "manual" else " ")
                        + f"${rt} = n({x[1:-1]})/n({y[1:-1]}) = {_frac_tex(q['text'])}$.")
        body.append(tr("Auswertung:", "Evaluation:") + "".join(r"\[ %s \]" % f for f in assay_formulas(it, lang)))
        st, q = it["stats"], {"w": "w", "c": "c", "n": "n", "c_T": "c"}[it["quantity"]]
        what = {"w": tr(f"Massenanteil {A}", f"mass fraction of {A}"), "c": tr(f"Konzentration {A}", f"concentration of {A}"),
                "n": tr(f"Stoffmenge {A}", f"amount of {A}"), "c_T": tr(f"Konzentration {T}", f"concentration of {T}")}[it["quantity"]]
        line = tr("Ergebnis: ", "Result: ") + what + f" $\\bar{{{q}}} = {n4(st['mean'], 5)}${u}"
        if st["s"] is not None:
            line += tr(f" aus $n = {st['n']}$ Bestimmungen, $s = {n4(st['s'], 2)}${u} ($s_\\mathrm{{r}} = {n4(st['rsd'], 2)}$\\,\\%), 95-\\%-Vertrauensbereich $\\pm {n4(st['ci'], 2)}${u}",
                       f" from $n = {st['n']}$ runs, $s = {n4(st['s'], 2)}${u} ($s_\\mathrm{{r}} = {n4(st['rsd'], 2)}$\\,\\%), 95\\,\\% confidence interval $\\pm {n4(st['ci'], 2)}${u}")
        end = [line + "."]
        if it.get("titer"):
            end.append(tr(f"Titer $f = {n4(it['titer'], 5)}$ gegen die Nennkonzentration ${dg('c_T')}$\\,mol/L.",
                          f"Titre $f = {n4(it['titer'], 5)}$ against the nominal concentration ${dg('c_T')}$\\,mol/L."))
        if it.get("beta") is not None or it.get("mean_beta") is not None:
            end.append(tr("Massenkonzentration ", "Mass concentration ") + f"$\\beta = {n4(it['mean_beta'], 5)}$\\,g/L.")
        ot, oc = it["outliers"], []
        if ot.get("grubbs"):
            end.append(_outlier_text(ot, lang))
            oc = _outlier_refs(ot)
        d = it.get("reference")
        if d:
            z = f"${n4(d['value'], (it.get('digits') or {}).get('reference', 5))}${u}"
            txt = tr(f"Gegen den Sollwert {z}: Wiederfindung ${n4(d['recovery'], 4)}$\\,\\%, Abweichung ${n4(d['diff'], 3)}${u}",
                     f"Against the reference value {z}: recovery ${n4(d['recovery'], 4)}$\\,\\%, deviation ${n4(d['diff'], 3)}${u}")
            if d["t"] is not None:
                txt += f", $t = {n4(d['t'], 3)}$" + tr(" (kritisch ", " (critical ") + f"${n4(d['t_crit'], 4)}$); " + (
                    tr(f"der Unterschied ist nicht signifikant. Bei $n = {st['n']}$ und dieser Streuung wäre erst eine Abweichung ab ${n4(st['ci'], 2)}${u} erkennbar",
                       f"the difference is not significant. With $n = {st['n']}$ and this scatter only a deviation of ${n4(st['ci'], 2)}${u} or more would be detected") if d["agrees"] else tr("der Unterschied ist signifikant", "the difference is significant"))
            end.append(txt + ".")
        for x in it.get("reagents") or []:
            end.append(tr(f"Zugegeben wurden ${n4(x['n'])}$\\,mmol ${x['tex']}$, gebraucht werden höchstens ${n4(x['need'])}$\\,mmol (Faktor ${n4(x['factor'], 3)}$).",
                          f"${n4(x['n'])}$\\,mmol ${x['tex']}$ were added, at most ${n4(x['need'])}$\\,mmol are needed (factor ${n4(x['factor'], 3)}$)."))
            if x.get("m_can") is not None:
                end.append(tr(f"Damit können höchstens ${n4(x['m_can'])}$\\,g {T} entstehen.", f"This can form at most ${n4(x['m_can'])}$\\,g of {T}."))
            if x.get("need_ref") is not None:
                end.append(tr(f"Für den Sollwert braucht es ${n4(x['need_ref'])}$\\,mmol (Faktor ${n4(x['factor_ref'], 3)}$).",
                              f"The reference value needs ${n4(x['need_ref'])}$\\,mmol (factor ${n4(x['factor_ref'], 3)}$)."))
        end += [tex_escape(c["text"]) + ("" if c["text"].endswith(".") else ".") for c in it["checks"]]
        end += [tex_escape(x) for x in it["notes"] if tables is False or not x.startswith(("Von Hand", "Excluded"))]
        body.append(_cite_end(" ".join(end), ",".join(cite(x) for x in ["harris"] + oc)))
        name = it["name"] if it["name"] != it["analyte"] else ""
        b.add_text(key, "\n\n".join(body) + "\n", tr("Gehaltsbestimmung", "Content determination") + ": " + (tex_escape(name) if name else A), steps=[])
        if tables:
            many_m = len({x["m_s"] for x in it["runs"]}) > 1
            off = any(x["off"] for x in it["runs"])
            named = any(x["name"] != str(x["i"]) for x in it["runs"])
            dec = lambda x, k, d: ((x.get("digits") or {}).get(k) or (None, d))[1]           # decimals as typed      # noqa: E731
            head, col = [tr("Bestimmung", "Run") if named else tr("Nr.", "No.")], [lambda x: tex_escape(x["name"]) + ("$^{*}$" if x["off"] else "")]
            if kind == "gravimetry":
                if any(x["tare"] for x in it["runs"]):
                    head += [tr("leer [g]", "empty [g]"), tr("mit Niederschlag [g]", "with precipitate [g]")]
                    col += [lambda x: _m(_fx(x["tare"], dec(x, "tare", 4), lang)), lambda x: _m(_fx(x["gross"], dec(x, "gross", 4), lang))]
                head.append(r"$m_\mathrm{F}$ [g]")
                col.append(lambda x: _m(_fx(x["x"], dec(x, "x", 4), lang)))
            else:
                head.append("$V$ [mL]")
                col.append(lambda x: _m(_fx(x["x"], dec(x, "x", 2), lang)))
            if many_m or (kind == "standard" and it["by"] == "m"):
                head.append("$m$ [g]" if kind == "standard" else r"$m_\mathrm{P}$ [g]")
                col.append(lambda x: _m(_fx(x["m_s"], dec(x, "m_s", 4), lang)))
            if kind == "standard":
                head.append(r"$n_\mathrm{S}$ [mmol]")
                col.append(lambda x: _m(n4(x["n_S"])))
            else:
                if it["quantity"] != "n":
                    head.append("$n$ [mmol]")
                    col.append(lambda x: _m(n4(x["n"])))
                head.append("$m$ [g]")
                col.append(lambda x: _m(n4(x["m"])))
            head.append(f"${q}$ [" + {"%": r"\%", "mol/L": "mol/L", "mmol": "mmol"}[it["unit"]] + "]")
            col.append(lambda x: _m(n4(x["y"], 5)))
            b.add_table(key + "-messwerte", booktabs(head, [[c(x) for c in col] for x in it["runs"]], "l" + "r" * (len(head) - 1), escape_header=False),
                        tr(f"Einzelwerte der Bestimmung von {A}.", f"Single values of the determination of {A}.")
                        + (tr(" $^{*}$ von Hand ausgeschlossen.", " $^{*}$ excluded by hand.") if off else ""), steps=[])
    t = r.get("total")
    if t:
        b.add_text("gehalt-summe", tr(f"Summe der Massenanteile von {_uni_text(', '.join(t['names']))}: ${_fx(t['sum'], 2, lang)}$\\,\\%, Rest zu 100\\,\\%: ${_fx(t['rest'], 2, lang)}$\\,\\%.",
                                      f"Sum of the mass fractions of {_uni_text(', '.join(t['names']))}: ${_fx(t['sum'], 2, lang)}$\\,\\%, remainder to 100\\,\\%: ${_fx(t['rest'], 2, lang)}$\\,\\%.") + "\n",
                   tr("Summe der Gehalte", "Sum of the contents"), steps=[])


def _uni_text(s) -> str:
    """Species names written with Unicode digits, each in math mode."""
    return ", ".join(f"${_uni_tex(x)}$" for x in str(s).split(", "))


def _equilibria_section(b, lang, r, cite, tables):
    """Mehrere Metallionen und Liganden mit Niederschlägen (labcalc.equilibria): Text, Tabellen, je Metall eine Abbildung, Fällung."""
    en = lang == "en"
    P = _EQ_T["en" if en else "de"]
    ks = [x for x in r.get("refs") or [] if x in REFS]
    cs = ",".join(cite(x) for x in ks)
    cites = [cs] if cs else None
    at = r["at"]
    mts = ["$" + CT.sp_math(M["name"]) + "$" for M in r["metals"]]
    conc = lambda n, c: f"{n} (${ntex(c, 3, lang)}$\\,mol/L)"                       # noqa: E731
    met = ", ".join(conc(m, M["c"]) for m, M in zip(mts, r["metals"]))
    lig = ", ".join(conc(_ion_tex(L["name"]) if re.search(r"[-+⁺⁻]$|^[A-Z][A-Za-z0-9]*$", L["name"]) else _ntx(L["name"]), L["c"]) for L in r["ligands"])
    k = r["constants"]
    pH = _fx(at["pH"], 2, lang)
    s = []
    if en:
        s.append(f"Equilibrium composition of {met}" + (f" with {lig}" if lig else "") + " from the constants of NIST SRD 46: mononuclear, polynuclear, protonated and "
                 f"hydroxo species, and {P['solids'][r['solid_mode']]}. Mass balances and the solubility products of all precipitates are solved together at each pH "
                 f"(largest relative residual {_m(ntex(r['max_residual'], 2, lang))}).")
        if r.get("I") is not None:
            s.append(f"Constants for $I = {ntex(r['I'], 3, lang)}$\\,mol/L: {k['measured']} measured at this ionic strength, {k['converted']} converted with the Davies "
                     f"equation, {k['nearest']} taken unchanged from the nearest ionic strength.")
        else:
            s.append("Constants at their own ionic strength, not converted.")
        s.append(f"The charge balance gives pH ${pH}$ (metals as salts of strong acids, ligands as {'salts of a strong base' if r['ligand_form'] == 'salt' else 'neutral acids'}"
                 + (f", ${ntex(r['c_acid'], 3, lang)}$\\,mol/L strong acid" if r["c_acid"] else "") + (f", ${ntex(r['c_base'], 3, lang)}$\\,mol/L strong base" if r["c_base"] else "")
                 + "). At this pH" if at["mode"] == "charge" else f"At pH ${pH}$ (set)")
        s[-1] += " " + _and([f"${_fx(100 * x['f_dissolved'], 2, lang)}$\\,\\% of {m}" for m, x in zip(mts, at["metals"])], en) + " is dissolved."
    else:
        s.append(f"Gleichgewichtszusammensetzung von {met}" + (f" mit {lig}" if lig else "") + " aus den Konstanten von NIST SRD 46: ein- und mehrkernige, protonierte und "
                 f"Hydroxospezies sowie {P['solids'][r['solid_mode']]}. Massenbilanzen und Löslichkeitsprodukte aller Niederschläge werden bei jedem pH gemeinsam gelöst "
                 f"(grösster relativer Rest {_m(ntex(r['max_residual'], 2, lang))}).")
        if r.get("I") is not None:
            s.append(f"Konstanten für $I = {ntex(r['I'], 3, lang)}$\\,mol/L: {k['measured']} bei dieser Ionenstärke gemessen, {k['converted']} mit der Davies-Gleichung "
                     f"umgerechnet, {k['nearest']} unverändert von der nächsten Ionenstärke übernommen.")
        else:
            s.append("Konstanten bei ihrer eigenen Ionenstärke, nicht umgerechnet.")
        s.append(f"Die Ladungsbilanz ergibt pH ${pH}$ (Metalle als Salze starker Säuren, Liganden als {'Salze einer starken Base' if r['ligand_form'] == 'salt' else 'neutrale Säuren'}"
                 + (f", ${ntex(r['c_acid'], 3, lang)}$\\,mol/L starke Säure" if r["c_acid"] else "") + (f", ${ntex(r['c_base'], 3, lang)}$\\,mol/L starke Base" if r["c_base"] else "")
                 + "). Dabei sind" if at["mode"] == "charge" else f"Bei pH ${pH}$ (vorgegeben) sind")
        s[-1] += " " + _and([f"${_fx(100 * x['f_dissolved'], 2, lang)}$\\,\\% {m}" for m, x in zip(mts, at["metals"])], en) + " gelöst."
    for w in r["windows"]:
        if w["ranges"]:
            a_, b_ = ("$" + CT.sp_math(w[x]) + "$" for x in ("precipitate", "dissolved"))
            edge = " (end of the calculated range)" if en else " (Ende des gerechneten Bereichs)"
            rg = _and([f"${_fx(e[0], 2, lang)}${edge if e[2] else ''} {'to' if en else 'bis'} ${_fx(e[1], 2, lang)}${edge if e[3] else ''}" for e in w["ranges"]], en)
            q = r["targets"]
            f1, f2 = (_fx(100 * q[x], 2, lang) for x in ("precipitated", "dissolved"))
            s.append(f"From pH {rg}, at least ${f1}$\\,\\% of {a_} is precipitated and at least ${f2}$\\,\\% of {b_} stays dissolved." if en else
                     f"Von pH {rg} sind mindestens ${f1}$\\,\\% {a_} gefällt und mindestens ${f2}$\\,\\% {b_} gelöst.")
    s.append("Redox reactions, the rate of precipitation, co-precipitation and complexes with two different ligands are not in the model." if en else
             "Redoxreaktionen, die Geschwindigkeit der Fällung, Mitfällung und Komplexe mit zwei verschiedenen Liganden sind nicht im Modell.")
    b.add_text("speziation", _cite_end(" ".join(s), cs) + "\n", P["sec"], steps=[])
    if tables:
        rows = []
        for m, M, x, z in zip(mts, r["metals"], at["metals"], r["summary"]):
            rows.append([m, _m(ntex(M["c"], 3, lang)), _m(ntex(x["dissolved"], 3, lang)), _m(_fx(100 * x["f_dissolved"], 2, lang)),
                         _m(_fx(100 * x["complexed"] / M["c"], 2, lang)), _m(_fx(100 * x["f_precipitated"], 2, lang)), _onset_text(z["onset"], lang, en)]
                        + ([_onset_text(z.get("onset_bare") or [], lang, en), _m(ntex(z["masking"], 3, lang)) if z.get("masking") else "--"] if r.get("bare") else []))
        # Metalle als Spalten: mit acht Grössen nebeneinander wäre die Tabelle breiter als die Seite
        turned = [list(c) for c in zip(P["rows"], *rows)]
        star = lambda rs: " " + P["star"] if any("^{*}" in c for q in rs for c in q) else ""                     # noqa: E731
        b.add_table("speziation-ergebnis", booktabs(turned[0], turned[1:], "l" + "r" * len(rows), escape_header=False), _fill(P["c_R"], pH=f"${pH}$"), cites=cites, steps=[])
        for i, (m, M) in enumerate(zip(mts, r["metals"])):
            rows = [[_eq_lab(e), _m(_fx(e["lgb"], 2, lang)), *_eq_src(P, lang, e)] for e in r["species"] + r["solids"] if e["metal"] == i and e["src"]]
            if rows:
                b.add_table(f"speziation-konstanten-{CT.slug_n(M['name']).lower()}", booktabs(P["cols"], rows, "@{}lrlrl@{}", escape_header=False), _fill(P["c_M"], m=m) + star(rows), cites=cites, steps=[])
        kw = {"name": "OH⁻", "lgb": -r["pKw"], "src": [r["src_pKw"]]}
        rows = [["$\\mathrm{OH^{-}}$", _m(_fx(kw["lgb"], 2, lang)), *_eq_src(P, lang, kw)]]
        rows += [[_eq_lab(e), _m(_fx(e["lgb"], 2, lang)), *_eq_src(P, lang, e)] for e in r["species"] + r["solids"] if e["metal"] is None and e["src"]]
        if rows:
            b.add_table("speziation-konstanten-liganden", booktabs(P["cols"], rows, "@{}lrlrl@{}", escape_header=False), P["c_L"] + star(rows), cites=cites, steps=[])
    F = CF["en" if en else "de"]
    for i, (m, M) in enumerate(zip(mts, r["metals"])):
        fid = f"speziation-{CT.slug_n(M['name']).lower()}"
        ser = _eq_series(r, i)
        big = [(e, ys) for e, ys in ser if max(ys) >= 0.01]
        cap = _fill(P["f_m"], m=m) + (" " + _fill(P["minor"], n=len(ser) - len(big)) if len(big) < len(ser) else "")
        parts = [{"id": _eq_part(e), "label": e["name"] + ("(s)" if "form" in e else ""), "group": F["g_sp"]} for e, _ in big]
        parts.append({"id": "ph", "label": P["l_at"], "group": F["g_marks"], "off": True})
        b.add_figure(_eq_metal_figure(P, lang, r, i, big, m), fid, cap, cites=cites, parts=parts, steps=[])
        cols, seen = [], set()
        for e, _ in ser:
            cols.append("x_" + _col(CT.sp_key(e["name"]) + ("s" if "form" in e else ""), len(cols), seen))
        _fig_data(b, fid, lang, _fill(_EQ_T["de"]["d_m"], m=m), _fill(_EQ_T["en"]["d_m"], m=m), ["pH"] + cols,
                  [[_dcell(p["pH"])] + [_dcell(ys[j]) for _, ys in ser] for j, p in enumerate(r["points"])],
                  {"pH": "pH", **{c: _fill(P["part"], m=m) + _eq_lab(e) for c, (e, _) in zip(cols, ser)}}, {"x": "pH", "y": cols[0]})
    if any(e["metal"] is not None for e in r["solids"]):
        parts = [{"id": f"m.{CT.slug_n(M['name'])}", "label": M["name"], "group": F["g_sp"]} for M in r["metals"]]
        if r.get("bare"):
            parts.append({"id": "ohne", "label": P["l_bare"], "group": F["g_marks"]})
        if any(w["ranges"] for w in r["windows"]):
            parts.append({"id": "fenster", "label": P["l_win"], "group": F["g_marks"]})
        parts += [{"id": "beginn", "label": P["l_on"], "group": F["g_marks"], "off": True}, {"id": "ph", "label": P["l_at"], "group": F["g_marks"], "off": True}]
        b.add_figure(_eq_solid_figure(P, lang, r, mts), "speziation-faellung", P["f_p"], cites=cites, parts=parts, steps=[])
        names = [CT.slug_n(M["name"]) for M in r["metals"]]
        head = ["pH"] + [f"f_{x}" for x in names] + ([f"f0_{x}" for x in names] if r.get("bare") else [])
        _fig_data(b, "speziation-faellung", lang, _EQ_T["de"]["d_p"], _EQ_T["en"]["d_p"], head,
                  [[_dcell(p["pH"])] + [_dcell(x["f_precipitated"]) for x in p["metals"]] + ([_dcell(v) for v in r["bare"][j]] if r.get("bare") else [])
                   for j, p in enumerate(r["points"])],
                  {"pH": "pH", **{f"f_{x}": P["pp"] + m for x, m in zip(names, mts)}, **({f"f0_{x}": P["pb"] + m for x, m in zip(names, mts)} if r.get("bare") else {})},
                  {"x": "pH", "y": head[1]})


def _eq_part(e) -> str:
    return "sp." + CT.sp_key(e["name"]) + (".s" if "form" in e else "")


_EQ_COLS = ["#6d28d9", "#0e7490", "#b45309", "#15803d", "#be123c", "#1d4ed8", "#a16207", "#475569", "#db2777", "#0f766e"]


def _eq_axes(P, lang, r, ylabel):
    labstyle.use_agg()
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.0, 3.2))
    if lang != "en":
        from matplotlib.ticker import FuncFormatter
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",").replace("-", "−")))
    ax.set_xlabel("pH")
    ax.set_ylabel(ylabel)
    ax.set_xlim(r["points"][0]["pH"], r["points"][-1]["pH"])
    ax.set_ylim(-0.02, 1.02)
    ax.grid(alpha=0.3)
    return fig, ax


def _eq_at_line(ax, P, lang, r, show):
    if _on(show, "ph"):
        labstyle.layer(ax.axvline(r["at"]["pH"], color="0.35", ls="-.", lw=1.0, label=f"{P['l_at']}: {_fxp(r['at']['pH'], 2, lang)}"), "ph")


def _eq_metal_figure(P, lang, r, i, big, m):
    def draw(show=None, options=None):
        fig, ax = _eq_axes(P, lang, r, _fill(P["y"], m=m))
        xs = [p["pH"] for p in r["points"]]
        for j, (e, ys) in enumerate(big):
            solid = "form" in e
            _part(ax.plot(xs, ys, color=_EQ_COLS[j % len(_EQ_COLS)], lw=2.0 if solid else 1.5, ls="--" if solid else ("-" if j < len(_EQ_COLS) else ":"), label=_eq_lab(e)), _eq_part(e))
        _eq_at_line(ax, P, lang, r, show)
        _rows_legend(ax, ncol=2)
        fig.tight_layout()
        return fig
    return draw


def _eq_solid_figure(P, lang, r, mts):
    def draw(show=None, options=None):
        fig, ax = _eq_axes(P, lang, r, P["yp"])
        xs = [p["pH"] for p in r["points"]]
        for i, m in enumerate(mts):
            col, pid = _EQ_COLS[i % len(_EQ_COLS)], f"m.{CT.slug_n(r['metals'][i]['name'])}"
            _part(ax.plot(xs, [p["metals"][i]["f_precipitated"] for p in r["points"]], color=col, lw=1.8, label=m), pid)
            if r.get("bare"):
                _part(ax.plot(xs, [p[i] for p in r["bare"]], color=col, lw=1.2, ls=":", label=f"{m}, {P['l_bare']}"), "ohne")
            if _on(show, "beginn"):
                for e in r["summary"][i]["onset"]:
                    if not e[2]:
                        labstyle.layer(ax.axvline(e[0], color=col, ls="--", lw=0.9, label=f"{m}: " + _fill(P["k_on"], v=_fxp(e[0], 2, lang))), "beginn")
        k = 0
        for w in r["windows"]:
            for e in w["ranges"]:
                lab = _fill(P["k_win"], a="$" + CT.sp_math(w["precipitate"]) + "$", b="$" + CT.sp_math(w["dissolved"]) + "$", v=_ph_range(e, lang))
                _part(ax.axvspan(e[0], e[1], color=_BANDS[k % len(_BANDS)], alpha=0.13, lw=0, label=lab), "fenster")
                k += 1
        _eq_at_line(ax, P, lang, r, show)
        _rows_legend(ax, ncol=2)
        fig.tight_layout()
        return fig
    return draw


def _sp_part(n) -> str:
    return "sp.MHL" if n == "MHL" else ("sp.M" if n == 0 else f"sp.ML{n}")


def _speciation_parts(F, lang, r):
    """Teile der Speziesverteilung, Legendenzeilen und die pKa-Werte des Liganden im gezeichneten pH-Bereich."""
    xs = [p["pH"] for p in r["points"]]
    pkas = sorted(v for v in (r.get("lig_steps") or {}).values() if xs[0] <= v <= xs[-1])
    rows = [("k.beta", F["l_beta"], _fill(F["k_beta"], n=n, v=_num(_fxp(v, 2, lang)))) for n, v in r["betas"].items()]
    if r.get("K_MHL") is not None:
        rows.append(("k.mhl", F["l_mhl"], _fill(F["k_mhl"], v=_num(_fxp(r["K_MHL"], 2, lang)))))
    conc = _fill(F["k_cM"], v=_nv(r["c_M"], 3, lang))
    if r.get("c_L"):
        conc += ", " + _fill(F["k_cL"], v=_nv(r["c_L"], 3, lang))
    rows.append(("k.conc", F["l_conc"], conc))
    rows.append(("k.res", F["l_res"], _fill(F["k_res"], v=_nv(r["max_residual"], 2, lang))))
    parts = []
    for r0 in r["points"][0]["rows"]:
        n = r0["n"]
        parts.append({"id": _sp_part(n), "group": F["g_sp"],
                      "label": "M" if n == 0 else ("MHL" if n == "MHL" else ("ML" if n == 1 else "ML" + str(n).translate(_SUB_OUT)))})
    if pkas:
        parts.append({"id": "pka", "label": F["l_pka"], "group": F["g_marks"], "off": True, "note": F["n_pka"]})
    return parts + _key_parts(rows, F["g_keys"]), rows, pkas


def _speciation_figure(F, lang, r, rows, pkas):
    """Speziesverteilung über dem pH als Funktion (labcompose)."""
    en = lang == "en"

    def draw(show=None, options=None):
        labstyle.use_agg()
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(6.0, 3.2))
        xs = [p["pH"] for p in r["points"]]
        cols = ["#6d28d9", "#0e7490", "#b45309", "#15803d", "#be123c", "#1d4ed8", "#a16207", "#7c3aed"]
        for i, r0 in enumerate(r["points"][0]["rows"]):
            n = r0["n"]
            lab = "M" if n == 0 else ("MHL" if n == "MHL" else ("ML" if n == 1 else f"ML$_{n}$"))
            _part(ax.plot(xs, [p["rows"][i]["frac"] for p in r["points"]], color=cols[i % len(cols)], lw=1.6, label=lab),
                  _sp_part(n))
        ax.set_xlabel("pH")
        ax.set_ylabel("Anteil am Metall" if not en else "Fraction of metal")
        ax.set_ylim(-0.02, 1.02)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8, frameon=False, ncol=3)
        extra = False
        if _on(show, "pka"):
            for v in pkas:
                labstyle.layer(ax.axvline(v, color="0.45", ls=":", lw=1.0, label=_fill(F["k_pka"], v=_fxp(v, 2, lang))), "pka")
                extra = True
        if _key_rows(ax, rows, show) or extra:
            _rows_legend(ax, ncol=2)
        fig.tight_layout()
        return fig
    return draw


def _arrhenius_rows(F, lang, r, kind) -> list:
    """Kennzahlen einer Arrhenius- oder Eyring-Auswertung."""
    if kind == "arrhenius":
        unit = " " + r["unit_k"] if r.get("unit_k") else ""
        rows = [("k.Ea", F["l_Ea"], _fill(F["k_Ea"], v=_nv(r["Ea_kJ"], 4, lang), u=_nv(r["u_Ea_kJ"], 2, lang))),
                ("k.A", F["l_A"], _fill(F["k_A"], v=_nv(r["A"], 3, lang), unit=unit))]
    else:
        rows = [("k.H", F["l_H"], _fill(F["k_H"], v=_nv(r["dH_kJ"], 4, lang), u=_nv(r["u_dH_kJ"], 2, lang))),
                ("k.S", F["l_S"], _fill(F["k_S"], v=_nv(r["dS_J"], 3, lang), u=_nv(r["u_dS_J"], 2, lang)))]
    rows.append(("k.r2", F["l_r2"], _fill(F["k_r2"], v=_fxp(r["r2"], 4, lang), n=r["n"])))
    return rows


_FIT_MIN = 3      # labcalc.kinetics.linfit: zwei Parameter, mindestens drei Punkte


def _leave_out(P, n: int, of: str, needs: str = "") -> list:
    """Einzelne Messpunkte für diese Abbildung aus dem Ausgleich nehmen (Nummern in der Reihenfolge der Eingabe)."""
    if n <= _FIT_MIN:
        return []
    return [labcompose.points_option(range(1, n + 1), P["p_lab"], P["p_txt"], min_left=_FIT_MIN, needs=needs,
                                     hint=P["p_hint"], of=of)]


def _points_of(name: str, xs, ys) -> str:
    """Kennung einer Messreihe: zwei Felder mit denselben Punkten lassen dieselben aus."""
    text = ";".join(f"{float(x)!r},{float(y)!r}" for x, y in zip(xs, ys))
    return name + "-" + hashlib.sha256(text.encode("ascii")).hexdigest()[:12]


def _left_out(options, show, n: int) -> set:
    """Die ausgelassenen Nummern; ohne gezeigte Anpassung hat die Wahl keine Wirkung (show=None: Feld ohne diesen Teil)."""
    if show is not None and "anpassung" not in show:
        return set()
    want = str((options or {}).get("ohne") or "").split(",")
    return {int(v) for v in want if v.strip().isdecimal() and 1 <= int(v) <= n}


def _part_words(b, fid: str, captions: dict, labels=None) -> None:
    """Satzteile und Namen der Teile für das, was gerade gezeichnet ist. Die Bildunterschrift entsteht nach dem Zeichnen
    aus den Teilen; labbundle hat dafür keinen öffentlichen Weg."""
    for p in (b._capdef.get(fid) or {}).get("parts") or []:
        if p["id"] in captions:
            p["caption"] = captions[p["id"]]
        if labels and p["id"] in labels:
            p["label"] = labels[p["id"]]


def _hollow(ax, xs, ys, ms, part: str = "") -> None:
    """Punkte, die nicht im Ausgleich sind: hohl und zuletzt gezeichnet, die Schlüssel der Linien davor bleiben."""
    if xs:
        _part(ax.plot(xs, ys, "o", ms=ms, mfc="none", mec="#6d28d9", zorder=5), part)


def _no_fit(ax, P) -> None:
    ax.text(0.5, 0.94, P["p_none"], transform=ax.transAxes, ha="center", va="top", fontsize=8, color="#be123c")


def _arrhenius_refit(r, kind, out):
    """Derselbe Ausgleich über die verbliebenen Punkte; None, wenn sie keinen zulassen (z. B. alle bei einer Temperatur)."""
    from labcalc import kinetics as KN
    keep = [p for i, p in enumerate(r["points"], 1) if i not in out]
    try:
        fit = (KN.arrhenius if kind == "arrhenius" else KN.eyring)([p["T"] for p in keep], [p["k"] for p in keep])
    except (KN.KineticsError, ArithmeticError):
        return None
    return {**fit, "unit_k": r.get("unit_k") or ""}


def _arrhenius_line(fit, kind):
    """Die Ausgleichsgerade y(1/T) aus den Kennwerten des Ausgleichs."""
    from labcalc import kinetics as KN
    if kind == "arrhenius":
        a, s = fit["lnA"], -fit["Ea_kJ"] * 1000 / KN.R
    else:
        a, s = fit["dS_J"] / KN.R + math.log(KN.KB / KN.H), -fit["dH_kJ"] * 1000 / KN.R
    return lambda x: a + s * x


def _arrhenius_figure(b, fid, P, F, lang, r, kind, rows, words, pick):
    """Arrhenius- oder Eyring-Auftragung mit Residuen als Funktion (labcompose). Ohne einzelne Punkte folgen Gerade,
    Residuen und Kennzahlen dem neuen Ausgleich; Tabellen und Werte im Bericht bleiben beim Ausgleich über alle."""
    def draw(show=None, options=None):
        plt, fig, ax, ar = _kin_fig(lang)
        xs = [p["x"] * 1000 for p in r["points"]]
        ys = [p["y"] for p in r["points"]]
        out = _left_out(options, show, len(xs))
        now = _arrhenius_refit(r, kind, out) if out else r
        in_fit = [i for i in range(len(xs)) if i + 1 not in out]
        res = []
        if now is r:
            res = [p["res"] for p in r["points"]]
        elif now is not None:
            at = _arrhenius_line(now, kind)
            res = [p["y"] - at(p["x"]) for p in r["points"]]
        ax.plot([xs[i] for i in in_fit], [ys[i] for i in in_fit], "o", color="#6d28d9", ms=4)
        if res:
            fy = [y - e for y, e in zip(ys, res)]
            _part(ax.plot(xs, fy, "-", color="#0e7490", lw=1.4), "anpassung")
        _part(ar.axhline(0, color="0.3", lw=0.8), "residuen")
        if res:
            _part(ar.plot([xs[i] for i in in_fit], [res[i] for i in in_fit], "o", color="#6d28d9", ms=3), "residuen")
        ax.set_ylabel(r"$\ln k$" if kind == "arrhenius" else r"$\ln(k/T)$")
        ar.set_xlabel(r"$1000/T$ in K$^{-1}$")
        ar.set_ylabel(P["ax_res"])
        for a in (ax, ar):
            a.grid(alpha=0.3)
        rows_now = rows if now is r else [] if now is None else _arrhenius_rows(F, lang, now, kind)
        if _key_rows(ax, rows_now, show):
            _rows_legend(ax)
        gone = sorted(i - 1 for i in out)
        _hollow(ax, [xs[i] for i in gone], [ys[i] for i in gone], 4)
        if res:
            _hollow(ar, [xs[i] for i in gone], [res[i] for i in gone], 3, "residuen")
        if now is None:
            _no_fit(ax, P)
        _part_words(b, fid, words if now is not None else dict.fromkeys(words, ""))
        fig.tight_layout()
        if pick and (show is None or "anpassung" in show):      # in der Vorschau anklickbar
            ax._lab_points = {"option": "ohne", "points": [(i + 1, xs[i], ys[i]) for i in range(len(xs))]}
        return fig
    return draw


def _order_rows(F, lang, r, best) -> list:
    """Kennzahlen der besten Ordnung einer Auswertung."""
    unit = " " + r["unit_k"] if r.get("unit_k") else ""
    rows = [("k.k", F["l_k"], _fill(F["k_k"], v=_nv(best["k"], 4, lang), u=_nv(best["u_k"], 2, lang), unit=unit)),
            ("k.c0", F["l_c0"], _fill(F["k_c0"], v=_nv(best["c0"], 4, lang)))]
    if best.get("t_half"):
        rows.append(("k.th", F["l_th"], _fill(F["k_th"], v=_nv(best["t_half"], 4, lang))))
    rows.append(("k.r2", F["l_r2"], _fill(F["k_r2l"], v=_fxp(best["r2"], 4, lang), n=len(r["t"]))))
    rows.append(("k.rms", F["l_rms"], _fill(F["k_rms"], v=_nv(best["rms_c"], 2, lang))))
    return rows


def _order_refit(r, out):
    """Die Ordnung neu über die verbliebenen Punkte (aus den Konzentrationen, auch bei Umsatzdaten); None, wenn keine
    passt. Wechselt die beste Ordnung, hat k eine andere Dimension: eine aus dem Datensatz abgeleitete Einheit folgt, eine
    eingetippte gilt nicht mehr."""
    from labcalc import kinetics as KN
    from .datasets import order_unit
    keep = [i for i in range(len(r["t"])) if i + 1 not in out]
    try:
        fit = KN.order_fit([r["t"][i] for i in keep], [r["c"][i] for i in keep])
    except (KN.KineticsError, ArithmeticError):
        return None
    unit = r.get("unit_k") or ""
    if fit["best"] != r["best"]:
        derived = bool(r.get("dataset")) and unit == order_unit(r["best"], r.get("kind"))
        unit = order_unit(fit["best"], r.get("kind")) if derived else ""
    return {**fit, "unit_k": unit}


def _order_slots(others, r, now) -> list:
    """[(Ordnung des Teils, Anpassung, die er zeigt)]. Der Teil der neuen besten Ordnung zeigt die bisher beste, damit der
    Vergleich vollständig bleibt; None: diese Ordnung passt zu den verbliebenen Punkten nicht."""
    if now is r:
        return [(f["order"], f) for f in others]
    if now is None:
        return [(f["order"], None) for f in others]
    fits = {f["order"]: f for f in now["fits"] if f.get("valid")}
    return [(f["order"], fits.get(r["best"] if f["order"] == now["best"] else f["order"])) for f in others]


def _order_parts(P, F, lang, r, best):
    """Teile der Auswertung der Reaktionsordnung: die anderen gültigen Ordnungen, Halbwertszeit und Kennzahlen."""
    rows = _order_rows(F, lang, r, best)
    others = [f for f in r["fits"] if f.get("valid") and f["order"] != r["best"]]
    t_mark = best.get("t_half") if best.get("t_half") and best["t_half"] <= max(r["t"]) else None
    law = _fill(P["f_law"], o=r["best"])
    parts = [{"id": "anpassung", "label": law, "group": F["g_fit"], "caption": law},
             {"id": "residuen", "label": P["ax_res"], "group": F["g_fit"], "caption": P["f_res"]}]
    if t_mark is not None:
        parts.append({"id": "thalb", "label": F["l_thm"], "group": F["g_marks"], "off": True, "caption": F["c_thm"]})
    for f in others:
        parts.append({"id": f"ord.{f['order']}", "label": _fill(F["l_ord"], o=f["order"]), "group": F["g_ord"], "off": True,
                      "hint": F["h_ord"], "caption": _fill(F["c_ord"], o=f["order"])})
    presets = []
    if others:
        presets.append({"id": "vergleich", "label": F["p_cmp"],
                        "on": ["anpassung", "residuen", *[f"ord.{f['order']}" for f in others]]})
    return parts + _key_parts(rows, F["g_keys"]), rows, others, t_mark, presets


def _order_figure(b, fid, P, F, lang, r, best, rows, others, t_mark, pick):
    """Konzentration gegen Zeit mit der besten Ordnung und Residuen als Funktion (labcompose). Ohne einzelne Punkte folgen
    Ordnung, Kurven, Residuen, Marke, Kennzahlen und die Worte der Bildunterschrift dem neuen Ausgleich."""
    def draw(show=None, options=None):
        from labcalc import kinetics as KN
        plt, fig, ax, ar = _kin_fig(lang)
        ts, cs = r["t"], r["c"]
        out = _left_out(options, show, len(ts))
        now = _order_refit(r, out) if out else r
        in_fit = [i for i in range(len(ts)) if i + 1 not in out]
        ax.plot([ts[i] for i in in_fit], [cs[i] for i in in_fit], "o", color="#6d28d9", ms=4)
        t1 = max(ts)
        tt = [t1 * i / 100 for i in range(101)]
        fit, res, order = None, [], None
        if now is r:
            fit, res, order = best, best["residuals_c"], r["best"]
        elif now is not None:
            order = now["best"]
            fit = next(f for f in now["fits"] if f.get("valid") and f["order"] == order)
            res = [c - KN._c_pred(order, fit["k"], fit["c0"], t) for t, c in zip(ts, cs)]
        if fit is not None:
            _part(ax.plot(tt, [KN._c_pred(order, fit["k"], fit["c0"], t) for t in tt], "-", color="#0e7490", lw=1.4), "anpassung")
        _part(ar.axhline(0, color="0.3", lw=0.8), "residuen")
        if fit is not None:
            _part(ar.plot([ts[i] for i in in_fit], [res[i] for i in in_fit], "o", color="#6d28d9", ms=3), "residuen")
        ax.set_ylabel(P["ax_c"])
        ar.set_xlabel(P["ax_t"])
        ar.set_ylabel(P["ax_res"])
        for a in (ax, ar):
            a.grid(alpha=0.3)
        if now is r:
            rows_now, mark = rows, t_mark
        elif now is None:
            rows_now, mark = [], None
        else:
            rows_now = _order_rows(F, lang, now, fit)
            mark = fit["t_half"] if fit.get("t_half") and fit["t_half"] <= t1 else None
        slots = _order_slots(others, r, now)
        extra = False
        chosen = [(o, f) for o, f in slots if f is not None and _on(show, f"ord.{o}")]
        if chosen and "anpassung" in show:              # die Legende nennt dann auch die beste Ordnung
            labstyle.layer(ax.plot([], [], "-", color="#0e7490", lw=1.4, label=_fill(F["k_best"], o=order)), "anpassung")
        for o, f in chosen:
            colour = {0: "#b45309", 1: "#15803d", 2: "#be123c"}[f["order"]]
            labstyle.layer(ax.plot(tt, [KN._c_pred(f["order"], f["k"], f["c0"], t) for t in tt], "--", color=colour, lw=1.1,
                                   label=_fill(F["k_ord"], o=f["order"], v=_nv(f["rms_c"], 2, lang))), f"ord.{o}")
            extra = True
        if mark is not None and _on(show, "thalb"):
            labstyle.layer(ax.axvline(mark, color="#b45309", ls="--", lw=1), "thalb")
            labstyle.layer(ax.plot([mark], [KN._c_pred(order, fit["k"], fit["c0"], mark)], "s", color="#b45309", ms=4),
                           "thalb")
        if _key_rows(ax, rows_now, show) or extra:
            _rows_legend(ax)
        gone = sorted(i - 1 for i in out)
        _hollow(ax, [ts[i] for i in gone], [cs[i] for i in gone], 4)
        if fit is not None:
            _hollow(ar, [ts[i] for i in gone], [res[i] for i in gone], 3, "residuen")
        if now is None:
            _no_fit(ax, P)
        law = _fill(P["f_law"], o=order) if fit is not None else ""
        words = {"anpassung": law, "residuen": P["f_res"] if fit is not None else "",
                 "thalb": F["c_thm"] if mark is not None else ""}
        words.update({f"ord.{o}": _fill(F["c_ord"], o=f["order"]) if f is not None else "" for o, f in slots})
        names = {f"ord.{o}": _fill(F["l_ord"], o=f["order"]) for o, f in slots if f is not None}
        if fit is not None:
            names["anpassung"] = law
        _part_words(b, fid, words, names)
        fig.tight_layout()
        if pick and (show is None or "anpassung" in show):      # in der Vorschau anklickbar
            ax._lab_points = {"option": "ohne", "points": [(i + 1, ts[i], cs[i]) for i in range(len(ts))]}
        return fig
    return draw


def _order_rms_panel(P, F, lang, r):
    """Zweites Feld zur Auswertung der Ordnung: die Restabweichung, nach der die Ordnung gewählt wurde."""
    def draw(show=None, options=None):
        labstyle.use_agg()
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(4.6, 3.2))
        out = _left_out(options, None, len(r["t"]))        # das Feld hat keinen Teil „anpassung“
        now = _order_refit(r, out) if out else r
        valid = [f for f in now["fits"] if f.get("valid")] if now is not None else []
        xs = [f["order"] for f in valid]
        ys = [f["rms_c"] for f in valid]
        if valid:
            ax.bar(xs, ys, width=0.6, color=["#0e7490" if f["order"] == now["best"] else "#9aa0a6" for f in valid])
        else:
            _no_fit(ax, P)
        for x, y in zip(xs, ys):
            ax.annotate(_nv(y, 2, lang), (x, y), textcoords="offset points", xytext=(0, 2), ha="center", fontsize=7.5)
        ax.set_xticks(xs)
        ax.set_xlabel(F["ax_ord"])
        ax.set_ylabel(F["ax_rms"])
        ax.set_ylim(0, max(ys) * 1.18 if ys and max(ys) > 0 else 1)
        ax.grid(axis="y", alpha=0.3)
        if lang == "de":
            from matplotlib.ticker import FuncFormatter
            ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",").replace("-", "−")))
        fig.tight_layout()
        return fig
    return draw


def _sim_parts(F, lang, r):
    """Teile der Simulation: die Stoffe, Marken für t½ und das Maximum von B, Kennzahlen."""
    names = [s for s in r["rows"][0] if s != "t"][:3]
    rows = [("k.par", F["l_par"], ", ".join(f"{k_} = {_nv(v, 4, lang)}" for k_, v in r["params"].items()))]
    if r.get("t_half"):
        rows.append(("k.th", F["l_th"], _fill(F["k_th"], v=_nv(r["t_half"], 4, lang))))
    if r.get("t_Bmax"):
        rows.append(("k.tb", F["l_tb"], _fill(F["k_tb"], v=_nv(r["t_Bmax"], 4, lang))))
    if r.get("K") is not None and math.isfinite(r["K"]):
        rows.append(("k.K", F["l_K"], _fill(F["k_K"], v=_nv(r["K"], 4, lang))))
    rows.append(("k.dev", F["l_dev"], _fill(F["k_dev"], v=_nv(r["check"]["max_dev"], 2, lang))))
    t_half = r["t_half"] if r.get("t_half") and r["t_half"] <= r["t_end"] else None
    t_bmax = r["t_Bmax"] if r.get("t_Bmax") and r["t_Bmax"] <= r["t_end"] else None
    parts = [{"id": "sp." + s, "label": s, "group": F["g_curves"]} for s in names]
    if t_half is not None:
        parts.append({"id": "thalb", "label": F["l_thm"], "group": F["g_marks"], "off": True, "note": F["n_thm"]})
    if t_bmax is not None:
        parts.append({"id": "tbmax", "label": F["l_tbm"], "group": F["g_marks"], "off": True, "note": F["n_tbm"]})
    return parts + _key_parts(rows, F["g_keys"]), rows, t_half, t_bmax


def _sim_figure(P, r, rows, t_half, t_bmax):
    """Simulierter Konzentrationsverlauf als Funktion (labcompose)."""
    def draw(show=None, options=None):
        labstyle.use_agg()
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(6.0, 3.0))
        for s, col in zip([k_ for k_ in r["rows"][0] if k_ != "t"], ["#6d28d9", "#0e7490", "#b45309"]):
            _part(ax.plot([x["t"] for x in r["rows"]], [x[s] for x in r["rows"]], color=col, lw=1.6, label=s), "sp." + s)
        ax.legend(fontsize=8, frameon=False)
        ax.set_xlabel(P["ax_t"])
        ax.set_ylabel(P["ax_c"])
        ax.grid(alpha=0.3)
        if t_half is not None and _on(show, "thalb"):
            labstyle.layer(ax.axvline(t_half, color="0.35", ls="--", lw=1), "thalb")
        if t_bmax is not None and _on(show, "tbmax"):
            labstyle.layer(ax.axvline(t_bmax, color="0.35", ls=":", lw=1.2), "tbmax")
        if _key_rows(ax, rows, show):
            _rows_legend(ax)
        fig.tight_layout()
        return fig
    return draw


def _arrhenius_data(b, fid, P, lang, r, kind) -> None:
    """Arrhenius- oder Eyring-Auftragung: je Messpunkt Nummer, 1000/T, ln k bzw. ln(k/T), Ausgleichsgerade, Residuum, T, k
    (Ausgleich über alle Punkte, wie Tabelle und Werte)."""
    de = lang != "en"
    ln = r"$\ln k$" if kind == "arrhenius" else r"$\ln(k/T)$"
    y = "ln_k" if kind == "arrhenius" else "ln_k_T"
    unit = _unit_tex(r["unit_k"]) if r.get("unit_k") else ""
    rows = [[i, _dcell(p["x"] * 1000), _dcell(p["y"]), _dcell(p["y"] - p["res"]), _dcell(p["res"]), _dcell(p["T"]), _dcell(p["k"])]
            for i, p in enumerate(r["points"], 1)]
    what = ("Arrhenius" if kind == "arrhenius" else "Eyring")
    _fig_data(b, fid, lang,
              f"{what}-Auftragung: je Messpunkt {ln} über $1000/T$, die Ausgleichsgerade an derselben Stelle und das Residuum.",
              f"{what} plot: {ln} over $1000/T$ per measured point, the fitted line at the same point and the residual.",
              ["no", "invT_1000_K", y, "fit", "residual", "T_K", "k"], rows,
              {"no": "Nr." if de else "No.", "invT_1000_K": r"$1000/T$ [K$^{-1}$]", y: ln,
               "fit": ("Ausgleichsgerade " if de else "Fitted line ") + ln, "residual": P["ax_res"], "T_K": "$T$ [K]",
               "k": f"$k$ [{unit}]" if unit else "$k$"},
              {"x": "invT_1000_K", "y": y, "style": "marks"})


def _order_data(b, fid, P, lang, r, best, others) -> None:
    """Reaktionsordnung: Messwerte mit Residuum, die angepasste Kurve und die anderen gültigen Ordnungen (Langformat)."""
    from labcalc import kinetics as KN
    de = lang != "en"
    ts, cs = r["t"], r["c"]
    tt = [max(ts) * i / 100 for i in range(101)]
    rows = [[_dcell(t), _dcell(c), _dcell(e), "Messwerte" if de else "measured"] for t, c, e in zip(ts, cs, best["residuals_c"])]
    for f, name in [(best, ("Ausgleich, Ordnung {o}" if de else "fit, order {o}"))] + [(f, "Ordnung {o}" if de else "order {o}") for f in others]:
        rows += [[_dcell(t), _dcell(KN._c_pred(f["order"], f["k"], f["c0"], t)), None, name.format(o=f["order"])] for t in tt]
    _fig_data(b, fid, lang,
              "Reaktionsordnung: Messwerte mit Residuum der besten Ordnung, die angepasste Kurve und die anderen Ordnungen "
              "im Langformat; die Spalte curve nennt die Kurve.",
              "Reaction order: measured values with the residual of the best order, the fitted curve and the other orders in "
              "long format; the column curve names the curve.",
              ["t", "c", "residual", "curve"], rows,
              {"t": P["ax_t"], "c": P["ax_c"], "residual": P["ax_res"]}, {"x": "t", "y": "c", "style": "marks"})


def _sim_data(b, fid, P, lang, r, lab) -> None:
    """Simulierter Konzentrationsverlauf: Zeit und je gezeichnetem Stoff eine Spalte."""
    names = [s for s in r["rows"][0] if s != "t"][:3]          # _sim_figure zeichnet höchstens drei
    used: set = set()
    cols = [f"c_{_col(s, i, used)}" for i, s in enumerate(names, 1)]
    _fig_data(b, fid, lang, f"Simulierter Konzentrationsverlauf ({lab}), je Stoff eine Spalte.",
              f"Simulated concentrations ({lab}), one column per species.",
              ["t"] + cols, [[_dcell(x["t"])] + [_dcell(x[s]) for s in names] for x in r["rows"]],
              {"t": P["ax_t"], **{c: f"$c$({tex_escape(s)})" for c, s in zip(cols, names)}}, {"x": "t", "y": cols[0]})


def _kinetics_section(b, lang, res, tables, cite, vals, used):
    P = KT["en" if lang == "en" else "de"]
    F = CF["en" if lang == "en" else "de"]
    paras, cites_all = [P["conv"]], []
    for j, item in enumerate(res["kinetics"], 1):
        kind, r = item["kind"], item["result"]
        if kind == "flame":
            _flame_text(b, lang, r, tables, cite, vals, used, j)
            continue
        unit = (r"\," + _unit_tex(r["unit_k"])) if r.get("unit_k") else ""
        ks = [x for x in r.get("refs") or [] if x in REFS]
        cites_all += ks
        cs = ",".join(cite(x) for x in ks)
        if kind in ("arrhenius", "eyring"):
            T1, T2 = r["T_range"]
            if kind == "arrhenius":
                txt = _fill(P["arr"], n=r["n"], T1=_fx(T1, 1, lang), T2=_fx(T2, 1, lang), Ea=ntex(r["Ea_kJ"], 4, lang),
                            uEa=ntex(r["u_Ea_kJ"], 2, lang), lnA=ntex(r["lnA"], 4, lang), ulnA=ntex(r["u_lnA"], 2, lang),
                            A=ntex(r["A"], 3, lang), unit=unit, r2=_fx(r["r2"], 4, lang))
                vals.append((_key(f"Ea-{j}", used), P["v_Ea"], _m(ntex(r["Ea_kJ"], 4, lang) + r"\,\mathrm{kJ\,mol^{-1}}"),
                             nplain(r["Ea_kJ"], 4, lang) + " kJ/mol"))
                vals.append((_key(f"A-{j}", used), P["v_A"], _m(ntex(r["A"], 3, lang)) + unit, nplain(r["A"], 3, lang)))
                trows = [[P["v_Ea"] + " (kJ/mol)", _m(ntex(r["Ea_kJ"], 4, lang)), _m(ntex(r["u_Ea_kJ"], 2, lang))],
                         [r"$\ln A$", _m(ntex(r["lnA"], 4, lang)), _m(ntex(r["u_lnA"], 2, lang))]]
            else:
                txt = _fill(P["ey"], n=r["n"], T1=_fx(T1, 1, lang), T2=_fx(T2, 1, lang), H=ntex(r["dH_kJ"], 4, lang),
                            uH=ntex(r["u_dH_kJ"], 2, lang), S=ntex(r["dS_J"], 3, lang), uS=ntex(r["u_dS_J"], 2, lang),
                            r2=_fx(r["r2"], 4, lang))
                vals.append((_key(f"dHact-{j}", used), P["v_H"], _m(ntex(r["dH_kJ"], 4, lang) + r"\,\mathrm{kJ\,mol^{-1}}"),
                             nplain(r["dH_kJ"], 4, lang) + " kJ/mol"))
                vals.append((_key(f"dSact-{j}", used), P["v_S"], _m(ntex(r["dS_J"], 3, lang) + r"\,\mathrm{J\,mol^{-1}\,K^{-1}}"),
                             nplain(r["dS_J"], 3, lang) + " J/(mol·K)"))
                trows = [[P["v_H"] + " (kJ/mol)", _m(ntex(r["dH_kJ"], 4, lang)), _m(ntex(r["u_dH_kJ"], 2, lang))],
                         [P["v_S"] + " (J/(mol\\,K))", _m(ntex(r["dS_J"], 3, lang)), _m(ntex(r["u_dS_J"], 2, lang))]]
            paras.append(_cite_end(txt, cs) + _ds_note(r, lang))
            if tables:
                b.add_table(f"kinetik-{j}", booktabs([P["h_q"], P["h_v"], P["h_u"]], trows, "lrr", escape_header=False),
                            P["t_cap"], cites=[cs] if cs else None, steps=[])
            res_cap = P["f_res_ln"] if kind == "arrhenius" else P["f_res_ln"].replace("\\ln k", "\\ln(k/T)")
            rows = _arrhenius_rows(F, lang, r, kind)
            fid = f"kinetik-{j}"
            opts = _leave_out(P, len(r["points"]), _points_of("Tk", [p["T"] for p in r["points"]], [p["k"] for p in r["points"]]),
                              "anpassung")
            words = {"anpassung": P["f_line"], "residuen": res_cap}
            b.add_figure(_arrhenius_figure(b, fid, P, F, lang, r, kind, rows, words, bool(opts)), fid,
                         P["f_arr" if kind == "arrhenius" else "f_ey"] + ("{?anpassung|{opt:ohne}}" if opts else ""),
                         cites=[cs] if cs else None,
                         parts=[{"id": "anpassung", "label": P["f_line"], "group": F["g_fit"], "caption": P["f_line"]},
                                {"id": "residuen", "label": P["ax_res"], "group": F["g_fit"], "caption": res_cap},
                                *_key_parts(rows, F["g_keys"])], steps=[], options=opts)
            _arrhenius_data(b, fid, P, lang, r, kind)
        elif kind == "order":
            best = next(f for f in r["fits"] if f.get("valid") and f["order"] == r["best"])
            rms = "/".join(_m(ntex(f["rms_c"], 2, lang)) if f.get("valid") else "--" for f in r["fits"])
            paras.append(_cite_end(_fill(P["ord"], n=len(r["t"]), o=r["best"], k=ntex(best["k"], 4, lang),
                                         uk=ntex(best["u_k"], 2, lang), unit=unit, c0=ntex(best["c0"], 4, lang), rms=rms)
                                   + (_fill(P["th"], t=ntex(best["t_half"], 4, lang)) if best.get("t_half") else ""), cs)
                         + _ds_note(r, lang))
            vals.append((_key(f"ordnung-{j}" if lang == "de" else f"order-{j}", used), P["v_n"], _m(str(r["best"])), str(r["best"])))
            vals.append((_key(f"k-{j}", used), P["v_k"], _m(ntex(best["k"], 4, lang)) + unit, nplain(best["k"], 4, lang)))
            fig_parts, rows, others, t_mark, presets = _order_parts(P, F, lang, r, best)
            fid = f"kinetik-{j}"
            of = _points_of("tc", r["t"], r["c"])
            opts = _leave_out(P, len(r["t"]), of, "anpassung")
            b.add_figure(_order_figure(b, fid, P, F, lang, r, best, rows, others, t_mark, bool(opts)), fid,
                         P["f_ord"] + ("{?anpassung|{opt:ohne}}" if opts else ""),
                         cites=[cs] if cs else None, parts=fig_parts, presets=presets, steps=[], options=opts)
            _order_data(b, fid, P, lang, r, best, others)
            if others:                                  # mindestens zwei Ordnungen zum Vergleichen
                b.add_panel(_order_rms_panel(P, F, lang, r), f"kinetik-{j}-rms", F["pn_rms"],
                            F["pc_rms"] + ("{opt:ohne}" if opts else ""), parts=[], steps=[],
                            options=_leave_out(P, len(r["t"]), of))
        elif kind == "sim":
            lab = _ntx((_SIM_EN[r["model"]] if lang == "en" else r["label"]).replace("⇌", "<=>"))
            lab = lab.replace("<=>", r"$\rightleftharpoons$")
            par =", ".join(f"{k_} = {_m(ntex(v, 4, lang))}" for k_, v in r["params"].items())
            txt = _fill(P["sim"], lab=lab, par=par, dev=_m(ntex(r["check"]["max_dev"], 2, lang)))
            if r.get("t_half"):
                txt += _fill(P["th"], t=ntex(r["t_half"], 4, lang))
            if r.get("t_Bmax"):
                txt += _fill(P["tb"], t=ntex(r["t_Bmax"], 4, lang))
            if r.get("source"):
                txt += _fill(P["src"], s=_ntx(r["source"]))
            paras.append(_cite_end(txt, cs))
            if r.get("t_half"):
                vals.append((_key(f"thalb-{j}" if lang == "de" else f"thalf-{j}", used), P["v_t"],
                             _m(ntex(r["t_half"], 4, lang)), nplain(r["t_half"], 4, lang)))
            fig_parts, rows, t_half, t_bmax = _sim_parts(F, lang, r)
            b.add_figure(_sim_figure(P, r, rows, t_half, t_bmax), f"kinetik-{j}", _fill(P["f_sim"], lab=lab),
                         cites=[cs] if cs else None, parts=fig_parts, steps=[])
            _sim_data(b, f"kinetik-{j}", P, lang, r, lab)
    if len(paras) > 1:
        b.add_text("kinetik", "\n\n".join(paras) + "\n", P["sec"], steps=[])


# ----------------------------------------------------------------------------- Aufbau
def _shared_section(b, lang, sh, tables, vals, used):
    """A3/A5: Vergleich geteilter TGA-Stufen mit der Theorie. Der Umschlag liegt im Request (gepinnte Version), damit
    „Aktualisieren“ dieselbe Version benutzt; genannt werden Freigabe-ID, Version und erzeugende Umgebung."""
    from . import shared as SH
    de = lang != "en"
    env = sh["envelope"]
    rows_in = sh.get("rows") or []
    res = SH.compare(env, rows_in)
    if isinstance(used, _Used):
        used.kept["shared"] = res
    p = env.get("producer") or {}
    who = tex_escape(f"{env.get('id')} v{env.get('version')}, TGA-Lauf {p.get('item_name') or p.get('item') or '?'}"
                     f" ({p.get('env_name') or p.get('env') or '?'})" if de else
                     f"{env.get('id')} v{env.get('version')}, TGA run {p.get('item_name') or p.get('item') or '?'}"
                     f" ({p.get('env_name') or p.get('env') or '?'})")
    rows = []
    for r in res:
        if r.get("error"):
            rows.append([tex_escape(r["label"]), f"{r['measured']:.2f}".replace(".", "," if de else "."), tex_escape(r["error"]), "", ""])
            continue
        f = (lambda x: f"{x:.2f}".replace(".", "," if de else "."))
        rows.append([tex_escape(r["label"]), f(r["measured"]), "$%s$ (%s $%s$)" % (r["equation_tex"], "Basis" if de else "basis", r["basis_tex"]),
                     f(r["theory"]), ("$+$" if r["delta"] >= 0 else "$-$") + f(abs(r["delta"]))])
        k = "tga-" + r["key"]
        if k not in used:
            used.add(k)
            vals.append((k + "-theo", tex_escape(("Theoretischer Verlust " if de else "Theoretical loss ") + r["label"]),
                         "$" + f(r["theory"]) + r"\,\%$", f(r["theory"]) + " %"))
    if not rows or not tables:
        return
    head = ["Stufe", r"gemessen / \%", "Zersetzung", r"theoretisch / \%", r"$\Delta$ / \%"] if de else \
           ["Step", r"measured / \%", "Decomposition", r"theoretical / \%", r"$\Delta$ / \%"]
    cap = ((r"Gemessener und theoretischer Massenverlust; geteilte Eingabe " if de else
            r"Measured and theoretical mass loss; shared input ") + who + ". " +
           (r"Theoretisch: $\sum \nu_g M_g / (\nu_E M_{Basis})$, molare Massen aus den Standard-Atomgewichten (CIAAW)."
            if de else r"Theoretical: $\sum \nu_g M_g / (\nu_E M_{basis})$, molar masses from standard atomic weights (CIAAW)."))
    b.add_table("tga-vergleich", booktabs(head, rows, "lrp{6cm}rr", small=True, escape_header=False), cap, steps=[])


def _ir_section(b, lang, ir, cite):
    """A6: Struktur gegen geteilte FTIR-Banden; nennt Freigabe und Version (gepinnt im Request)."""
    from . import shared as SH
    de = lang != "en"
    c = SH.compare_ir(ir["envelope"], ir["smiles"])
    st_en = {"bestätigt": "confirmed", "teilweise": "partial", "fehlt": "missing", "ohne IR-Bande": "no reliable band"}
    rows = []
    for x in c["rows"]:
        exp = ", ".join(f"{bd['range'][0]}--{bd['range'][1]}" for bd in x["bands"]) or "--"
        got = ", ".join(f"{bd['at']:.0f}" if bd["at"] is not None else "--" for bd in x["bands"]) or "--"
        rows.append([tex_escape(x["name"] + (f" (x{x['n']})" if x["n"] > 1 else "")), exp, got,
                     tex_escape(x["ftir_verdict"] or "--"), tex_escape(x["status"] if de else st_en.get(x["status"], x["status"]))])
    if not rows:
        return
    who = tex_escape(f"{c['share']} v{c['version']}, " + ("Spektrum " if de else "spectrum ") + f"{c['spectrum'] or '?'} ({c['env_name'] or '?'})")
    extra = ""
    if c["extra"]:
        extra = tex_escape((" Im Spektrum wahrscheinlich, nicht in der Struktur: " if de else " Likely in the spectrum but not in the structure: ")
                           + ", ".join(e["name"] for e in c["extra"]) + ".")
    head = (["Gruppe", r"erwartet / cm$^{-1}$", r"gefunden / cm$^{-1}$", "FTIR-Auswertung", "Ergebnis"] if de else
            ["Group", r"expected / cm$^{-1}$", r"found / cm$^{-1}$", "FTIR evaluation", "Result"])
    cap = (("Funktionelle Gruppen der Struktur gegen die geteilten FTIR-Banden " if de else
            "Functional groups of the structure against shared FTIR bands ") + who + ". " +
           ("Erwartete Bereiche nach Socrates; ein Hinweis, keine Identifizierung." if de else
            "Expected ranges after Socrates; an indication, not an identification.") + extra +
           r" \cite{%s}" % cite("socrates2001"))
    b.add_table("ftir-vergleich", booktabs(head, rows, "lllll", small=True, escape_header=False), cap, steps=[])


def _chain_section(b, lang, ch, tables, cite, vals, used):
    """UI-12: Reaktionskette – Schritte, Gesamtgleichung, Hess, Mengen und grüne Kennzahlen (wie auf der Seite)."""
    from . import chain as CH
    de = lang != "en"
    r = CH.analyse(ch.get("steps") or [], ch.get("feeds") or {}, ch.get("target") or None)
    ok = [s for s in r["steps"] if s.get("ok")]
    if len(ok) < 2:
        return False
    if isinstance(used, _Used):
        used.kept["chain"] = r
    f = (lambda v, d=4: ntex(v, d, lang))
    parts = [("Die Umgebung enthält eine Reaktionskette aus %d Schritten:" if de else "The environment contains a reaction chain of %d steps:") % len(ok)]
    for s in ok:
        src = [l for l in s.get("links") or [] if l.get("from_n")]
        link = ("; " + ", ".join(r"$%s$ aus Schritt %d" % (C.parse_species(l["species"]).latex(), l["from_n"]) if de else
                                 r"$%s$ from step %d" % (C.parse_species(l["species"]).latex(), l["from_n"]) for l in src)) if src else ""
        parts.append(r"\[ \mathrm{(%d)}\quad %s \]" % (s["n"], s["latex"]))
        parts.append(tex_escape(("Schritt %d: Ausbeute " if de else "Step %d: yield ") % s["n"]) + "$" + f(s["yield"], 3) + r"\,\%$" + link + ".")
    o = r.get("overall")
    if o:
        mult = ", ".join(o["multipliers"].get(s["id"], "0") for s in ok)
        parts.append(("Gesamtgleichung (Schrittfaktoren %s; Zwischenstoffe heben sich auf):" if de else
                      "Overall equation (step factors %s; intermediates cancel):") % tex_escape(mult))
        parts.append(r"\[ %s \]" % o["latex"])
        vals.append(("kette-gesamt", tex_escape("Gesamtgleichung der Kette" if de else "Overall equation of the chain"), _m(o["latex"]), o["text"]))
    h = r.get("hess")
    keys = []
    if h:
        for s in ok:
            keys += [k for k in ((s.get("thermo") or {}).get("refs") or []) if k in REFS]
        cites = ",".join(dict.fromkeys(cite(k) for k in keys))
        if h.get("dH") is not None:
            s = ((r"Nach dem Satz von Hess (Summe der Schrittwerte mal Schrittfaktor, 298{,}15~K): "
                  if de else r"By Hess's law (sum of step values times step factor, 298.15~K): ")
                 + r"$\Delta_\mathrm{r}H^\circ = %s\,\mathrm{kJ\,mol^{-1}}$" % f(h["dH"], 5))
            if h.get("dG") is not None:
                s += r", $\Delta_\mathrm{r}G^\circ = %s\,\mathrm{kJ\,mol^{-1}}$" % f(h["dG"], 5)
            if h.get("lgK") is not None:
                s += r", $\lg K = %s$" % _fx(h["lgK"], 2, lang)
            parts.append(_cite_end(s + ".", cites) if cites else s + ".")
            used.add("kette-dh")
            vals.append(("kette-dh", r"$\Delta_\mathrm{r}H^\circ$ " + tex_escape("der Kette" if de else "of the chain"),
                         r"$%s\,\mathrm{kJ\,mol^{-1}}$" % f(h["dH"], 5), nplain(h["dH"], 5, lang) + " kJ/mol"))
        elif h.get("missing"):
            parts.append(tex_escape(("Hess: Für Schritt %s fehlen Bildungsdaten." if de else "Hess: formation data missing for step %s.")
                                    % ", ".join(str(n) for n in h["missing"])))
    a = r.get("amounts") or {}
    p = a.get("product") or {}
    main = a.get("main")
    if main and p.get("n_actual") is not None:
        sp = C.parse_species(main["species"]).latex()
        if a.get("mode") == "target":
            s = (r"Zielmenge $%s\,\mathrm{mol}$ $%s$" if de else r"Target amount $%s\,\mathrm{mol}$ of $%s$") % (f(p["n_actual"]), sp)
        else:
            s = (r"Aus den Einsatzmengen entstehen $%s\,\mathrm{mol}$ $%s$" if de else r"The feeds give $%s\,\mathrm{mol}$ of $%s$") % (f(p["n_actual"]), sp)
        if p.get("m_actual") is not None:
            s += r" ($%s\,\mathrm{g}$)" % f(p["m_actual"])
        if a.get("yield_overall") is not None:
            s += (r"; Gesamtausbeute $%s\,\%%$" if de else r"; overall yield $%s\,\%%$") % f(a["yield_overall"], 3)
            vals.append(("kette-ausbeute", tex_escape("Gesamtausbeute der Kette" if de else "Overall yield of the chain"),
                         r"$%s\,\%%$" % f(a["yield_overall"], 3), nplain(a["yield_overall"], 3, lang) + " %"))
        parts.append(s + ".")
    g = r.get("green") or {}
    gs = []
    if g.get("AE") is not None:
        gs.append((r"Atomökonomie $%s\,\%%$" if de else r"atom economy $%s\,\%%$") % f(g["AE"], 3))
    if g.get("E") is not None:
        gs.append((r"E-Faktor $%s$, PMI $%s$" if de else r"E-factor $%s$, PMI $%s$") % (f(g["E"], 3), f(g["PMI"], 3)))
    if gs:
        parts.append((("Grüne Kennzahlen über die Kette: " if de else "Green metrics over the chain: ") + ", ".join(gs) + ". "
                      + tex_escape("Nur Reagenzien; Lösungsmittel und Aufarbeitung nicht enthalten." if de else
                                   "Reagents only; solvents and work-up not included.")))
    for n in r.get("notes") or []:
        parts.append(r"\textit{%s}" % tex_escape(n))
    b.add_text("reaktionskette", "\n\n".join(parts) + "\n", "Reaktionskette" if de else "Reaction chain", steps=[])
    if tables and h:
        rows = []
        for s in ok:
            hr = next((x for x in h["rows"] if x["id"] == s["id"]), {})
            rows.append([str(s["n"]), _m(s["latex"]), _m(f(s["yield"], 3)), _m(_frac_tex(s["mult"] or 0)),
                         _m(f(hr.get("dH"), 5)) if hr.get("dH") is not None else "--",
                         _m(f(hr.get("dG"), 5)) if hr.get("dG") is not None else "--"])
        if h.get("dH") is not None:
            rows.append([r"$\Sigma$", "", "", "", _m(f(h["dH"], 5)), _m(f(h["dG"], 5)) if h.get("dG") is not None else "--"])
        head = (["Schritt", "Gleichung", r"Ausbeute / \%", "Faktor", r"$\Delta_\mathrm{r}H^\circ$ / kJ\,mol$^{-1}$", r"$\Delta_\mathrm{r}G^\circ$ / kJ\,mol$^{-1}$"]
                if de else ["Step", "Equation", r"Yield / \%", "Factor", r"$\Delta_\mathrm{r}H^\circ$ / kJ\,mol$^{-1}$", r"$\Delta_\mathrm{r}G^\circ$ / kJ\,mol$^{-1}$"])
        cap = ("Schritte der Reaktionskette; Summe nach dem Satz von Hess (298,15 K)." if de else
               "Steps of the reaction chain; sum by Hess's law (298.15 K).")
        b.add_table("kette-schritte", booktabs(head, rows, "llrrrr", small=True, escape_header=False), tex_escape(cap), steps=[])
    if tables and a.get("feeds"):
        rows = [[_m(C.parse_species(x["species"]).latex()), str(x["n_step"]),
                 _m(f(x["n"])) if x.get("n") is not None else "--", _m(f(x["m"])) if x.get("m") is not None else "--"] for x in a["feeds"]]
        head = ["Einsatzstoff", "Schritt", r"$n$ / mol", r"$m$ / g"] if de else ["Feed", "Step", r"$n$ / mol", r"$m$ / g"]
        cap = (("Benötigte Einsatzstoffe für die Zielmenge." if a.get("mode") == "target" else "Eingesetzte Mengen der Einsatzstoffe.")
               if de else ("Feeds needed for the target amount." if a.get("mode") == "target" else "Amounts of the feeds charged."))
        b.add_table("kette-einsatz", booktabs(head, rows, "lrrr", small=True, escape_header=False), tex_escape(cap), steps=[])
    return True


_GREEK = {"Δ": r"\Delta", "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta", "ε": r"\varepsilon", "η": r"\eta",
          "θ": r"\theta", "κ": r"\kappa", "λ": r"\lambda", "ν": r"\nu", "π": r"\pi", "ρ": r"\rho", "σ": r"\sigma", "τ": r"\tau",
          "φ": r"\varphi", "χ": r"\chi", "ψ": r"\psi", "ω": r"\omega", "Ω": r"\Omega", "‡": r"\ddagger"}


def _latin_text(s: str) -> str:
    """Freitext (Bezeichnung, Quelle) für LaTeX: Latin-1 bleibt, Indizes und griechische Buchstaben werden Mathemodus."""
    out = []
    for c in str(s):
        if c in _SUBC:
            out.append("$_{%s}$" % _SUBC[c])
        elif c in _SUPC:
            out.append("$^{%s}$" % _SUPC[c])
        elif c in _GREEK:
            out.append("$%s$" % _GREEK[c])
        elif c in "−–—":
            out.append("-" if c == "−" else "--")
        elif c in "„“”":
            out.append('"')
        else:
            try:
                c.encode("latin-1")
                out.append(tex_escape(c))
            except UnicodeEncodeError:
                out.append("?")
    return "".join(out)


def _values_section(b, lang, values, tables):
    """UI-13: aus dem Nachschlagefenster übernommene Werte mit Quelle und Übernahmezeitpunkt (Herkunft)."""
    de = lang != "en"
    rows = []
    for v in values[:200]:
        if not isinstance(v, dict) or v.get("value") in (None, ""):
            continue
        src = v.get("source") or {}
        ref = src.get("text") or src.get("short") or ""
        if not de:
            ref = re.sub(r"^Projektindex\b", "Project index", ref)
        used = []
        for u in (v.get("used") or [])[:50]:
            w = str((u or {}).get("where") or "").strip() if isinstance(u, dict) else ""
            if w and w not in used:
                used.append(w)
        used_txt = ", ".join(used[:3]) + (" …" if len(used) > 3 else "")
        rows.append([_latin_text(str(v.get("sym") or "")[:40]), _latin_text(str(v.get("label") or "")[:160]),
                     _latin_text(f"{v.get('value')} {v.get('unit') or ''}".strip()[:60]), _latin_text(ref[:300]),
                     _latin_text(str(v.get("copied") or "")[:16].replace("T", " ")), _latin_text(used_txt[:120]) or "--"])
    if not rows or not tables:
        return False
    head = (["Symbol", "Grösse", "Wert", "Quelle", "übernommen", "eingesetzt in"] if de else
            ["Symbol", "Quantity", "Value", "Source", "copied", "used in"])
    cap = ("Aus dem Nachschlagefenster übernommene Werte dieser Umgebung, mit Quelle, Zeitpunkt der Übernahme und den Feldern, "
           "in die sie eingesetzt wurden." if de else
           "Values copied from the research window into this environment, with source, time of copying and the fields they "
           "were inserted into.")
    b.add_table("uebernommene-werte", booktabs(head, rows, "llrp{4.5cm}lp{2.5cm}", small=True, escape_header=False), tex_escape(cap), steps=[])
    return True


def _unc_section(b, lang, res, tables, kept=None) -> bool:
    """Runde U: Messunsicherheit aller Ergebnisse mit ±-Angaben (labcalc.uncertainty.to_report): Werte <name>-pm,
    -u, -U, Budgettabellen, Methodensatz; zitiert das Verfahren, die Messmittel und Possolo et al. 2018."""
    from labcalc import uncertainty as UN

    from . import uncert as UC
    results = UC.report_results(res)
    if not results:
        return False
    if kept is not None:
        kept["unc"] = results
    en = lang == "en"
    at = b.added_mark()
    out = UN.to_report(b, results, lang, prefix="unc-")
    b.needs_since(at, [])                                    # kein Methodentext: die Stücke erklären sich selbst
    parts = [("Every input with a stated uncertainty ($\\pm$ in the Elemental Calculator) was propagated through the model of its "
              "result. Standard atomic weights given as intervals count as rectangular distributions over the interval "
              "(Possolo et al. 2018); elements are independent, and an element occurring n times enters as "
              "n\\,$A_\\mathrm{r}$.") if en else
             ("Jede Eingangsgrösse mit Unsicherheitsangabe ($\\pm$ im Elementrechner) wurde durch das Modell ihres Ergebnisses "
              "fortgepflanzt. Standardatomgewichte in Intervallform gelten als Rechteckverteilung über das Intervall "
              "(Possolo et al. 2018); Elemente sind unabhängig, ein Element, das n-mal vorkommt, geht als "
              "n\\,$A_\\mathrm{r}$ ein."), out["latex"]]
    notes = list(dict.fromkeys(n for r in results for n in (r.get("note_texts") or [])))
    if notes:
        parts.append(" ".join(tex_escape(n) + ("" if n.endswith(".") else ".") for n in notes))
    for it in res.get("prep") or []:                         # Verdünnungsreihe: Korrelation der Stufen
        cr = ((it.get("result") or {}).get("unc") or {}).get("corr")
        if tables and cr and cr.get("r") and len(cr["r"]) > 1:
            n = len(cr["r"])
            rows = [[str(i + 1)] + [f"${ntex(x, 3, lang)}$" for x in row] for i, row in enumerate(cr["r"])]
            b.add_table("unc-reihe-korrelation", booktabs([("Step" if en else "Stufe")] + [str(i + 1) for i in range(n)], rows,
                                                         "l" + "r" * n, escape_header=False),
                        ("Correlation coefficients of the dilution steps (GUM linear): they share the stock and the "
                         "earlier transfers." if en else
                         "Korrelationskoeffizienten der Verdünnungsstufen (GUM linear): sie teilen die Ausgangslösung und "
                         "die früheren Überträge."), steps=[])
            break
    b.add_text("messunsicherheit", "\n\n".join(p for p in parts if p) + "\n",
               "Measurement uncertainty" if en else "Messunsicherheit", steps=[])
    return True



# ----------------------------------------------------------------------------- Gleichgewichtslage, nicht berechnete Teile
def _equilibrium_section(b, lang, r, tables, cite, vals, used):
    """Gleichgewichtszusammensetzung (ideales Gas bzw. ideale Lösung) aus Anfangsmengen, T und p (bzw. V)."""
    en = lang == "en"
    ks = [x for x in r.get("refs") or [] if x in REFS]
    K_t, K_p = _ktex(r["lgK"], lang)
    where = (f"$T = {_fx(r['T'], 2, lang)}$\\,K" + (f" and $p = {_fx(r['p_bar'], 4, lang)}$\\,bar" if en else
                                                    f" und $p = {_fx(r['p_bar'], 4, lang)}$\\,bar"))
    if r.get("V_L") is not None:
        where += (f", $V = {_fx(r['V_L'], 4, lang)}$\\,L")
    parts = []
    if en:
        parts.append(f"Equilibrium composition from the initial amounts at {where} (ideal gas, ideal solution): with "
                     f"$K(T) = {K_t}$ ($\\lg K = {_fx(r['lgK'], 3, lang)}$) the extent of reaction is "
                     f"$\\xi = {ntex(r['xi'], 5, lang)}$\\,mol"
                     + (f", a conversion of ${ntex(100 * r['conversion'], 4, lang)}$\\,\\%" if r.get("conversion") is not None else "") + ".")
    else:
        parts.append(f"Gleichgewichtszusammensetzung aus den Anfangsmengen bei {where} (ideales Gas, ideale Lösung): mit "
                     f"$K(T) = {K_t}$ ($\\lg K = {_fx(r['lgK'], 3, lang)}$) ergibt sich der Umsatz "
                     f"$\\xi = {ntex(r['xi'], 5, lang)}$\\,mol"
                     + (f", das entspricht einem Umsatzgrad von ${ntex(100 * r['conversion'], 4, lang)}$\\,\\%" if r.get("conversion") is not None else "") + ".")
    if r.get("direction"):
        parts.append(("Starting state: " if en else "Anfangszustand: ") + tex_escape(srv_en(r["direction"], lang)) + ".")
    d = r.get("diagnostics") or {}
    if d.get("limit"):
        lim = srv_en(d["limit"], lang)
        parts.append(tex_escape(lim[:1].upper() + lim[1:] + "."))                 # the German text ends with a full stop as well
    parts.extend(tex_escape(srv_en(n, lang)) for n in (r.get("notes") or []))
    for n in r.get("thermo_notes") or []:
        parts.append(tex_escape(srv_en(n, lang)))
    b.add_text("gleichgewicht", _cite_end("\n\n".join(parts), ",".join(cite(x) for x in ks)) + "\n",
               "Equilibrium composition" if en else "Gleichgewichtszusammensetzung", steps=[])
    if tables and r.get("rows"):
        rows = []
        for x in r["rows"]:
            frac = (_m(ntex(x["x"], 4, lang)) if x.get("x") is not None else
                    (_m(ntex(x["c"], 4, lang)) + r"\,mol/L" if x.get("c") is not None else "--"))
            rows.append([_m(x["tex"]) if x.get("tex") else tex_escape(x["name"]), _m(ntex(x["n0"], 4, lang)),
                         _m(ntex(x["n"], 5, lang)), frac,
                         _m(ntex(x["p_bar"], 4, lang)) if x.get("p_bar") is not None else "--"])
        heads = (["Species", "$n_0$ in mol", "$n$ in mol", "$x$ or $c$", "$p_i$ in bar"] if en else
                 ["Stoff", "$n_0$ in mol", "$n$ in mol", "$x$ bzw. $c$", "$p_i$ in bar"])
        b.add_table("gleichgewicht", booktabs(heads, rows, "lrrrr", escape_header=False),
                    "Initial and equilibrium amounts; $x$ mole fraction (gas), $c$ concentration (solution)." if en else
                    "Anfangs- und Gleichgewichtsmengen; $x$ Stoffmengenanteil (Gas), $c$ Konzentration (Lösung).", steps=[])
    vals.append((_key("gleichgewicht-xi", used), "Extent at equilibrium $\\xi$" if en else "Umsatz im Gleichgewicht $\\xi$",
                 _m(ntex(r["xi"], 5, lang) + r"\,\mathrm{mol}"), nplain(r["xi"], 5, lang) + " mol"))
    vals.append((_key("gleichgewicht-lgk", used), "$\\lg K$ at $T$ (equilibrium)" if en else "$\\lg K$ bei $T$ (Gleichgewicht)",
                 _m(_fx(r["lgK"], 3, lang)), _fxp(r["lgK"], 3, lang)))


_WHERE = {
    "equation": ("Gleichung", "equation"), "equilibrium": ("Gleichgewichtslage", "equilibrium composition"),
    "ph": ("pH-Wert", "pH"), "titration": ("Titration", "titration"), "plans": ("Reaktionspläne", "reaction plans"),
    "vapor": ("Dampfdruck", "vapour pressure"), "saturation": ("Sättigungsindex", "saturation index"),
    "speciation": ("Speziation", "speciation"), "empirical": ("Elementaranalyse", "elemental analysis"),
    "chain": ("Reaktionskette", "reaction chain"), "species": ("Einzelstoff", "single species"),
    "prep": ("Ansetzen", "preparation"), "nuclear": ("Kernchemie", "nuclear chemistry"), "kinetics": ("Kinetik", "kinetics"),
    "echem": ("Elektrochemie", "electrochemistry"), "assay": ("Gehaltsbestimmung", "content determination"),
}


def failed_parts(res: dict, state: dict, extra=None) -> list[tuple[str, str]]:
    """Sections that were asked for but could not be calculated: (label, message). The server's own errors, the ones
    the page saw while the user worked (state["failed"]) and `extra`; one entry per section."""
    seen, out = set(), []
    items = list(res.get("errors") or []) + [x for x in state.get("failed") or [] if isinstance(x, dict)] + list(extra or [])
    for e in items:
        where = str(e.get("where") or "")
        base, _, sub = where.partition(":")
        key = (where, str(e.get("label") or ""))
        if key in seen or not e.get("error"):
            continue
        seen.add(key)
        out.append((where, e.get("label") or "", str(e["error"])))
    return [(w + "|" + lab, msg) for w, lab, msg in out]


def _failed_section(b, lang, fails) -> None:
    en = lang == "en"
    rows = []
    for key, msg in fails:
        where, _, lab = key.partition("|")
        base, _, sub = where.partition(":")
        name = _WHERE.get(base, (base, base))[1 if en else 0] + (f" ({sub})" if sub else "")
        msg = srv_en(msg, lang)
        rows.append(tex_escape((lab + ": " if lab else "") + name + " - " + msg))
        b.warn(f"{name}: {msg}", where="not calculated")
    head = ("Not calculated: the following parts of this worksheet could not be calculated and are therefore missing "
            "from this report:" if en else
            "Nicht berechnet: die folgenden Teile dieses Arbeitsblatts liessen sich nicht berechnen und fehlen deshalb "
            "in diesem Bericht:")
    body = head + "\n\\begin{itemize}\n" + "\n".join(r"\item " + r for r in rows) + "\n\\end{itemize}\n"
    b.add_text("nicht-berechnet", body, "Not calculated" if en else "Nicht berechnet", steps=[])


# sections that belong to a tool of the environment; a state that lists its tools and lacks the tool leaves them out
TOOL_SECTIONS = {"ansetzen": ("prep", "plans"), "kern": ("nuclear",), "kinetik": ("kinetics",), "echem": ("echem",),
                 "ph": ("titration", "speciation", "saturation"), "thermo": ("equilibrium",), "gehalt": ("assay",)}


def tool_filter(state: dict) -> dict:
    """A removed tool must not appear in the report: with state["tools"] given, drop what its tool owns."""
    tools = state.get("tools")
    if not isinstance(tools, list):
        return state
    out = dict(state)
    for tool, keys in TOOL_SECTIONS.items():
        if tool not in tools:
            for k in keys:
                out.pop(k, None)
    return out


def build(request: dict, lang: str = "de", include=None, title=None) -> dict:
    L = T["en" if lang == "en" else "de"]
    state = tool_filter(dict(request.get("state") or {}))
    inc = {"steps": True, "tables": True}
    inc.update(request.get("include") or include or {})
    steps = bool(inc.get("steps"))
    tables = bool(inc.get("tables"))
    title = title or request.get("title") or L["title"]
    res = AN.run({**state, "lang": lang})                    # lang: Beschriftung der Unsicherheitsergebnisse

    eqr = res.get("equation")
    n_species = len(eqr.get("species") or []) if eqr else 0
    n_species += len([c for c in res.get("species") or [] if not c.get("error")])
    b = Bundle(module="elementrechner", module_name=L["module"], title=title, lang=lang, slug=request.get("slug"),
               summary=(eqr or {}).get("text") or L["summary"].format(n=n_species))
    b.use_device(request.get("device"), cite=True)             # the measuring device chosen in the header (shared device button)
    if not inc.get("data", True):                             # include "data" off: no data items (CSV) at all, also the
        b.add_data_csv = lambda *a, **k: None                 # ones recorded by _Later and replayed on this bundle

    cited: dict[str, str] = {}

    def cite(key: str) -> str:
        if key not in cited:
            cited[key] = labcite.to_bib(b, "er-" + key, REFS[key])
        return cited[key]

    def cite_aw() -> str:
        """Atomgewichte: Tabelle CIAAW 2024 und die Methode/Werte des Berichts 2021."""
        return ",".join([cite("ciaaw2024"), cite("ciaaw2021")])

    vals, used = [], _Used()
    any_content = False
    chain_err = []

    # ---- Gleichung
    if eqr:
        ok = eqr.get("status") in ("ok", "given_ok")
        parts = []
        if ok:
            parts.append(r"\[ %s \]" % eqr["latex"])
            if eqr.get("nuclear"):
                parts.append(L["nuclear"])
            elif eqr.get("status") == "given_ok":
                parts.append(L["given_ok"])
            else:
                parts.append(L["balanced"].format(charge=L["charge"] if any(r == "Ladung" for r in eqr.get("rows") or []) else ""))
            if eqr.get("identified"):
                parts.append(tex_escape(eqr["identified"]) + ".")
            if steps and eqr.get("matrix") and not eqr.get("nuclear"):
                rows = eqr.get("rows") or []
                rn = [("Ladung" if lang == "de" else "charge") if r == "Ladung" else r for r in rows]
                parts.append(L["matrix"].format(rows=", ".join(tex_escape(r) for r in rn)))
                ncol = len(eqr["matrix"][0]) if eqr["matrix"] else 0
                cols = [C.parse_species(sp["text"], bool(eqr.get("nuclear"))).latex() if sp.get("kind") != "unknown" else "?"
                        for sp in eqr.get("species") or []]
                head = " & " + " & ".join(cols)
                body = [r"\mathrm{%s} & " % (r if r in C.Z_OF else ("Q" if r == "Ladung" else tex_escape(r)))
                        + " & ".join(_frac_tex(x) for x in row) for row, r in zip(eqr["matrix"], rows)]
                parts.append(r"\[ \mathbf{A} = \begin{array}{r|%s} %s \\ \hline %s \end{array} \]"
                             % ("r" * ncol, head, r" \\ ".join(body)))
                parts.append(r"\[ \nu = (%s) \]" % ",\\ ".join(_frac_tex(c) for c in eqr["coefs"]))
            vals.append(("gleichung" if lang == "de" else "equation", L["v_eq"], _m(eqr["latex"]), eqr["text"]))
        else:
            parts.append(r"\[ %s \]" % C.format_equation(C.parse_equation(eqr["input"]),
                                                        [Fraction(1)] * len(eqr.get("species") or []), "latex")
                         if eqr.get("species") else "")
            parts.append(r"\textbf{%s.} %s" % (L["problem"], tex_escape(eqr.get("reason") or "")))
            if eqr.get("suggestion_text"):
                parts.append(tex_escape(("Vorschlag: " if lang == "de" else "Suggestion: ") + eqr["suggestion_text"]))
        hints = [h for h in eqr.get("hints") or [] if h]
        if hints:
            parts.append(r"\textit{%s:} %s" % (L["status"], tex_escape(" ".join(dict.fromkeys(hints)))))
        b.add_text("gleichung", "\n\n".join(p for p in parts if p is not None) + "\n", L["eq"], steps=[])
        any_content = True

        if ok and tables and eqr.get("balance"):
            brows = []
            for r in eqr["balance"]:
                name = r["row"]
                lab = (("Ladung" if lang == "de" else "Charge") if name == "Ladung" else name)
                brows.append([tex_escape(lab), _m(ntex(r["left"], 6, lang)), _m(ntex(r["right"], 6, lang))])
            b.add_table("bilanz", booktabs([L["h_row"], L["h_l"], L["h_r"]], brows, "lrr", escape_header=False), L["bal_cap"], steps=[])

        # ---- Stöchiometrie
        st = eqr.get("stoich")
        if ok and st:
            sp_tex = [C.parse_species(s["text"], bool(eqr.get("nuclear"))).latex() for s in eqr["species"]]
            rows = []
            for r in st["rows"]:
                i = r["i"]
                y = r.get("yield_pct")
                if r["side"] < 0:
                    n_, m_ = r.get("n_used"), r.get("m_used")
                    rest = r.get("m_left")
                else:
                    n_, m_ = r.get("n_theor"), r.get("m_theor")
                    rest = None
                rows.append([_m(sp_tex[i]) + (r" \textsuperscript{*}" if r.get("limiting") else ""),
                             _m(_frac_tex(r["nu"])), _m(ntex(r.get("M"), 6, lang)) if r.get("M") else "--",
                             _m(ntex(r.get("n_start"), 4, lang)) if r.get("n_start") is not None else "",
                             _m(ntex(r.get("m_start"), 4, lang)) if r.get("m_start") is not None else "",
                             _m(ntex(n_, 4, lang)), _m(ntex(m_, 4, lang)) if m_ is not None else "--",
                             _m(ntex(rest, 4, lang)) if rest is not None else "",
                             (_m(ntex(y, 3, lang)) + r"\,\%") if y is not None else ""])
            keep = [c for c in range(9) if any(row[c] for row in rows)]
            heads = [L["h_sp"], L["h_nu"], L["h_M"], L["h_n0"], L["h_m0"], L["h_n"], L["h_m"], L["h_rest"], L["h_y"]]
            if tables:
                lim_note = r"\textsuperscript{*}\," + ("limitierend" if lang == "de" else "limiting")
                b.add_table("stoechiometrie", booktabs([heads[c] for c in keep], [[row[c] for c in keep] for row in rows],
                                                       "l" + "r" * (len(keep) - 1), small=len(keep) > 6, escape_header=False),
                            L["st_cap"], notes=lim_note, cites=[cite_aw()], steps=[])
            lim = st["limiting"]
            txt = [L["lim"].format(sp=_m(sp_tex[lim]), xi=ntex(st["extent"], 4, lang))]
            gas = []
            for k, a in (state.get("amounts") or {}).items():
                if a.get("V_L") is not None and a.get("c_molL") is None:
                    gas.append(a)
            if steps:
                txt.append(L["st_steps"])
            if gas:
                g = gas[0]
                txt.append(_cite_end(L["gas"].format(T=ntex(float(g.get("T_K") or 273.15), 5, lang),
                                                     p=ntex(float(g.get("p_Pa") or 101325), 6, lang)), cite("codata2022")))
            if any(r.get("yield_pct") is not None for r in st["rows"]):
                txt.append(L["yield"])
            if st.get("atom_economy"):
                aes = ", ".join(f"{_m(sp_tex[a['i']])}: {_m(ntex(a['pct'], 3, lang))}\\,\\%" for a in st["atom_economy"])
                txt.append(L["ae"] + r"~\cite{%s}: " % cite("trost1991") + aes + ".")
            b.add_text("stoechiometrie", "\n\n".join(txt) + "\n", L["stoich"], steps=[])
            vals.append(("umsatz" if lang == "de" else "extent", L["v_xi"], _m(ntex(st["extent"], 4, lang) + r"\,\mathrm{mol}"),
                         nplain(st["extent"], 4, lang) + " mol"))
            vals.append(("limitierend" if lang == "de" else "limiting", L["v_lim"], _m(sp_tex[lim]), eqr["species"][lim]["unicode"]))
            for r in st["rows"]:
                if r["side"] > 0:
                    u = eqr["species"][r["i"]]["unicode"]
                    f = eqr["species"][r["i"]]["formula"]
                    if r.get("m_theor") is not None:
                        vals.append((_key("masse-" + f, used), L["v_m"].format(f=_m(sp_tex[r["i"]])),
                                     _m(ntex(r["m_theor"], 4, lang) + r"\,\mathrm{g}"), nplain(r["m_theor"], 4, lang) + " g"))
                    vals.append((_key("stoffmenge-" + f, used), L["v_n"].format(f=_m(sp_tex[r["i"]])),
                                 _m(ntex(r["n_theor"], 4, lang) + r"\,\mathrm{mol}"), nplain(r["n_theor"], 4, lang) + " mol"))
                    if r.get("yield_pct") is not None:
                        vals.append((_key("ausbeute-" + f, used), L["v_y"].format(f=_m(sp_tex[r["i"]])),
                                     _m(ntex(r["yield_pct"], 3, lang)) + r"\,\%", nplain(r["yield_pct"], 3, lang) + " %"))
            for a in st.get("atom_economy") or []:
                f = eqr["species"][a["i"]]["formula"]
                vals.append((_key("ae-" + f, used), L["v_ae"].format(f=_m(sp_tex[a["i"]])),
                             _m(ntex(a["pct"], 3, lang)) + r"\,\%", nplain(a["pct"], 3, lang) + " %"))

        # ---- Thermochemie
        th = eqr.get("thermo")
        if ok and th and th.get("rows"):
            _thermo(b, L, lang, eqr, th, steps, tables, cite, vals)

        # ---- Redox (Oxidationszahlen, Halbreaktionen, E°, Nernst, Faraday)
        rx = eqr.get("redox")
        if ok and rx and not rx.get("skip") and (rx.get("redox") or rx.get("half")):
            _redox(b, L, lang, eqr, rx, steps, tables, cite, vals)

    # ---- Gleichgewichtslage
    if res.get("equilibrium"):
        _equilibrium_section(b, lang, res["equilibrium"], tables, cite, vals, used)
        any_content = True

    # ---- pH und Titration
    if res.get("ph"):
        _ph_section(b, L, lang, state, res["ph"], tables, cite, vals)
        any_content = True
    if res.get("titration"):
        _titration_section(b, L, lang, state, res["titration"], cite, vals)
        any_content = True

    # ---- Einzelne Stoffe: molare Masse und Zusammensetzung
    for k, card in enumerate(res.get("species") or [], 1):
        mm = card.get("molar_mass")
        if card.get("error") or not mm:
            continue
        sp = C.parse_species(card["text"])
        ftex = sp.latex()
        mt, mp = _with_u(mm["M"], mm.get("u") or 0.0, lang)
        parts = [r"\[ M(%s) = %s\ \mathrm{g\,mol^{-1}} \]" % (ftex, mt)]
        if steps:
            terms = " + ".join(f"{_frac_tex(r['n'])} \\cdot {ntex(r['Ar'], 6, lang)}" for r in mm["rows"])
            parts.append(r"\[ M = %s = %s\ \mathrm{g\,mol^{-1}} \]" % (terms, ntex(mm["M"], 6, lang)))
            parts.append(L["mm_text"])
        for n_ in mm.get("notes") or []:
            parts.append(tex_escape(n_))
        keys = cite_aw() + ("," + cite("ame2020") if any(r.get("isotope") for r in mm["rows"]) else "")
        parts[-1] = _cite_end(parts[-1], keys)
        b.add_text(f"molmasse-{k}", "\n\n".join(parts) + "\n", f"{L['mm']} {sp.unicode()}", steps=[])
        if tables:
            rows = [[tex_escape(r["el"]), _m(_frac_tex(r["n"])), _m(ntex(r["Ar"], 6, lang)), _m(ntex(r["mass"], 6, lang)),
                     _m(ntex(100 * r["frac"], 4, lang)) + r"\,\%"] for r in mm["rows"]]
            b.add_table(f"zusammensetzung-{k}", booktabs([L["h_el"], L["h_cnt"], L["h_Ar"], L["h_part"], L["h_w"]], rows,
                                                         "lrrrr", escape_header=False),
                        L["mm_cap"].format(f=_m(ftex)), cites=[cite_aw()], steps=[])
        vals.append((_key("molmasse-" + sp.formula, used), L["v_M"].format(f=_m(ftex)),
                     _m(mt + r"\ \mathrm{g\,mol^{-1}}"), mp + " g/mol"))
        any_content = True

    # ---- Elementaranalyse
    emp = res.get("empirical")
    if emp:
        e = C.parse_species(emp["empirical"]).latex()
        s = L["emp_text"].format(e=_m(e))
        if emp.get("molecular"):
            s += L["emp_mol"].format(m=_m(C.parse_species(emp["molecular"]).latex()))
        s += r"~\cite{%s}." % cite_aw()
        for n_ in emp.get("notes") or []:
            s += "\n\n" + tex_escape(n_)
        b.add_text("elementaranalyse", s + "\n", L["emp"], steps=[])
        any_content = True

    # ---- Kernchemie
    if res.get("nuclear"):
        _nuclear_section(b, lang, res, tables, cite, vals, used)
        any_content = True

    # ---- Elektrochemie (EC-3, EC-8)
    if res.get("echem"):
        _echem_section(b, lang, res, cite)
        any_content = True

    # ---- Sättigungsindex (ER-S03)
    if res.get("saturation"):
        r = res["saturation"]
        en = lang == "en"
        ks = [x for x in r.get("refs") or [] if x in REFS]
        st = {"übersättigt: Fällung möglich": ("supersaturated: precipitation possible", "übersättigt: Fällung möglich"),
              "untersättigt: keine Fällung": ("undersaturated: no precipitation", "untersättigt: keine Fällung"),
              "nahe Sättigung": ("close to saturation", "nahe Sättigung")}[r["state"]][0 if en else 1]
        ion = _ion_tex
        txt = ((f"Saturation index of {_m(C.parse_species(r['salt']).latex())}: with $c$({ion(r['cation'])}) = "
                f"{_m(ntex(r['c'][0], 3, lang))}\\,mol/L and $c$({ion(r['anion'])}) = {_m(ntex(r['c'][1], 3, lang))}\\,mol/L, "
                f"$\\lg \\mathrm{{IAP}} = {_fx(r['lg_IAP'], 2, lang)}$ and $\\lg K_\\mathrm{{sp}} = {_fx(r['lgKsp'], 2, lang)}$, so "
                f"$\\mathrm{{SI}} = {_fx(r['SI'], 2, lang)}$ ({st}). "
                + ("Activities from the " + ("Davies" if r["model"] == "davies" else "extended Debye-Hückel") + " equation. " if r["model"] else "")
                + "SI $>$ 0 only means that precipitation is possible; no amount is predicted.") if en else
               (f"Sättigungsindex von {_m(C.parse_species(r['salt']).latex())}: mit $c$({ion(r['cation'])}) = "
                f"{_m(ntex(r['c'][0], 3, lang))}\\,mol/L und $c$({ion(r['anion'])}) = {_m(ntex(r['c'][1], 3, lang))}\\,mol/L ist "
                f"$\\lg \\mathrm{{IAP}} = {_fx(r['lg_IAP'], 2, lang)}$ und $\\lg K_\\mathrm{{sp}} = {_fx(r['lgKsp'], 2, lang)}$, also "
                f"$\\mathrm{{SI}} = {_fx(r['SI'], 2, lang)}$ ({st}). "
                + ("Aktivitäten nach der " + ("Davies-Gleichung" if r["model"] == "davies" else "erweiterten Debye-Hückel-Gleichung") + ". " if r["model"] else "")
                + "SI $>$ 0 heisst nur, dass Fällung möglich ist; eine Menge wird nicht vorhergesagt."))
        b.add_text("saettigung", _cite_end(txt, ",".join(cite(x) for x in ks)) + "\n",
                   "Saturation index" if en else "Sättigungsindex", steps=[])
        vals.append(("SI", "SI", _m(_fx(r["SI"], 2, lang)), _fxp(r["SI"], 2, lang)))
        any_content = True

    # ---- Dampfdruck und kolligative Eigenschaften (ER-X03)
    _SOLV_EN = {"Wasser": "water", "Benzol": "benzene", "Aceton": "acetone", "Toluol": "toluene", "n-Hexan": "n-hexane",
                "Essigsäure": "acetic acid", "Tetrachlormethan": "tetrachloromethane", "Schwefelkohlenstoff": "carbon disulfide",
                "Naphthalin": "naphthalene", "Campher": "camphor"}
    _solv = lambda n, en: _SOLV_EN.get(n, n.lower()) if en else n   # noqa: E731
    if res.get("vapor"):
        r = res["vapor"]
        en = lang == "en"
        parts = []
        if r.get("pvap"):
            v = r["pvap"]
            parts.append((f"The vapour pressure of {_solv(v['name'], en)} at $T = {_fx(v['T'], 2, lang)}$\\,K from the Antoine "
                          f"equation $\\lg(p/\\mathrm{{bar}}) = A - B/(T/\\mathrm{{K}} + C)$ with $A = {_fx(v['A'], 5, lang)}$, "
                          f"$B = {_fx(v['B'], 3, lang)}$, $C = {_fx(v['C'], 3, lang)}$ ({_amp(v['orig'])}, valid "
                          f"{_fx(v['range'][0], 1, lang)}--{_fx(v['range'][1], 1, lang)}\\,K) is "
                          f"$p = {ntex(v['p_kPa'], 4, lang)}$\\,kPa.") if en else
                         (f"Der Dampfdruck von {_solv(v['name'], en)} bei $T = {_fx(v['T'], 2, lang)}$\\,K nach der Antoine-Gleichung "
                          f"$\\lg(p/\\mathrm{{bar}}) = A - B/(T/\\mathrm{{K}} + C)$ mit $A = {_fx(v['A'], 5, lang)}$, "
                          f"$B = {_fx(v['B'], 3, lang)}$, $C = {_fx(v['C'], 3, lang)}$ ({_amp(v['orig'])}, gültig "
                          f"{_fx(v['range'][0], 1, lang)}--{_fx(v['range'][1], 1, lang)}\\,K) beträgt "
                          f"$p = {ntex(v['p_kPa'], 4, lang)}$\\,kPa."))
            if v["out_of_range"]:
                parts.append("The temperature is outside the validity range; the value is an extrapolation." if en else
                             "Die Temperatur liegt ausserhalb des Gültigkeitsbereichs; der Wert ist extrapoliert.")
            vals.append(("pdampf", "p (Antoine)", _m(ntex(v["p_kPa"], 4, lang)) + "\\,kPa", nplain(v["p_kPa"], 4, lang) + " kPa"))
        if r.get("bp"):
            v = r["bp"]
            parts.append((f"The boiling temperature at $p = {_fx(v['p_bar'], 4, lang)}$\\,bar is $T = {_fx(v['T'], 1, lang)}$\\,K."
                          if en else
                          f"Die Siedetemperatur bei $p = {_fx(v['p_bar'], 4, lang)}$\\,bar beträgt $T = {_fx(v['T'], 1, lang)}$\\,K.")
                         + ((" (outside the validity range)" if en else " (ausserhalb des Gültigkeitsbereichs)") if v["out_of_range"] else ""))
            vals.append(("tsiede", "T_b(p)", _m(_fx(v["T"], 1, lang)) + "\\,K", _fxp(v["T"], 1, lang) + " K"))
        if r.get("collig"):
            v = r["collig"]
            s = []
            if v.get("dTf") is not None:
                s.append(f"$\\Delta T_\\mathrm{{f}} = i K_\\mathrm{{f}} b = {_fx(v['dTf'], 3, lang)}$\\,K "
                         f"($K_\\mathrm{{f}} = {_fx(v['Kf'], 2, lang)}$\\,K\\,kg/mol)")
                vals.append(("dtf", "dT_f", _m(_fx(v["dTf"], 3, lang)) + "\\,K", _fxp(v["dTf"], 3, lang) + " K"))
            if v.get("dTb") is not None:
                s.append(f"$\\Delta T_\\mathrm{{b}} = i K_\\mathrm{{b}} b = {_fx(v['dTb'], 3, lang)}$\\,K "
                         f"($K_\\mathrm{{b}} = {_fx(v['Kb'], 2, lang)}$\\,K\\,kg/mol)")
                vals.append(("dtb", "dT_b", _m(_fx(v["dTb"], 3, lang)) + "\\,K", _fxp(v["dTb"], 3, lang) + " K"))
            parts.append((f"For $b = {_fx(v['b'], 4, lang)}$\\,mol/kg in {_solv(v['name'], en)} with $i = {_fx(v['i'], 2, lang)}$: "
                          + " and ".join(s) + " (ideal dilute solution).") if en else
                         (f"Für $b = {_fx(v['b'], 4, lang)}$\\,mol/kg in {_solv(v['name'], en)} mit $i = {_fx(v['i'], 2, lang)}$: "
                          + " und ".join(s) + " (ideal verdünnte Lösung)."))
        ks = [x for x in r.get("refs") or [] if x in REFS]
        b.add_text("dampfdruck", _cite_end(" ".join(parts), ",".join(cite(x) for x in ks)) + "\n",
                   "Vapour pressure and colligative properties" if en else "Dampfdruck und kolligative Eigenschaften", steps=[])
        any_content = True

    # ---- Speziation (ER-S02)
    if res.get("speciation"):
        _speciation_section(b, lang, res["speciation"], cite, vals, used, tables)
        any_content = True

    # ---- Gehaltsbestimmung
    if res.get("assay"):
        _assay_section(b, lang, res["assay"], tables, cite)
        any_content = True

    # ---- Kinetik
    if res.get("kinetics"):
        _kinetics_section(b, lang, res, tables, cite, vals, used)
        any_content = True

    # ---- Molekülkarte aus dem Designer
    if (state.get("design") or {}).get("smiles"):
        _design_section(b, lang, state["design"], tables, cite, cite_aw, vals, used)
        any_content = True

    # ---- Ansetzen (Lösungen, Reihen, Puffer, Gase, Reaktionsansatz, Vergleich)
    if res.get("prep") or res.get("plans"):
        _prep_section(b, lang, res, steps, tables, cite, vals, used)
        any_content = True

    if any_content:                                           # Runde U: Messunsicherheit (Angaben im Request)
        _unc_section(b, lang, res, tables, used.kept)

    sh = state.get("shared")
    if isinstance(sh, dict) and isinstance(sh.get("envelope"), dict):
        _shared_section(b, lang, sh, tables, vals, used)
        any_content = True
    ir = state.get("ir_shared")
    if isinstance(ir, dict) and isinstance(ir.get("envelope"), dict) and ir.get("smiles") and tables:
        _ir_section(b, lang, ir, cite)
        any_content = True
    ch = state.get("chain")                                   # UI-12
    if isinstance(ch, dict) and isinstance(ch.get("steps"), list) and len(ch["steps"]) > 1:
        try:
            if _chain_section(b, lang, ch, tables, cite, vals, used):
                any_content = True
        except C.ChemError as e:
            chain_err = [{"where": "chain", "error": str(e)}]
    if isinstance(state.get("values"), list) and _values_section(b, lang, state["values"], tables):   # UI-13
        any_content = True

    card_err = [{"where": "species", "label": c.get("text") or "", "error": c["error"]} for c in res.get("species") or [] if c.get("error")]
    fails = failed_parts(res, state, chain_err + card_err)
    if not any_content:
        errs = "; ".join(m for _, m in fails)
        raise ValueError(L["nothing"] + (f" ({errs})" if errs else ""))
    if fails:
        _failed_section(b, lang, fails)
    if b.device:                                              # a chosen device is named in a methods paragraph of its own
        b.add_methods([], "Methodik" if lang == "de" else "Methods")
    if vals:
        b.add_values(vals)
    CT.add_catalogue(b, lang, res, state, used, ntex, nplain, _unit_tex)
    b.set_source({"state": state, "slug": b.slug, "lang": lang, "include": inc, "title": title,
                  **({"device": b.device} if b.device else {}),
                  **{k: request[k] for k in ("styles", "describe_figures", "preview") if request.get(k)}}, {})
    return b.to_dict()
