"""Quellen des Werkstoffe-Moduls.

Gemeinsame Quellen stehen in ``labcalc.sources.REFS``; hier nur die, die nur dieses Modul braucht. Beide werden über
``rec(key)`` gelesen und mit ``cite(b, keys)`` in einen Bericht geschrieben. Angaben, die in dieser Runde nicht am
Original geprüft wurden, tragen den Hinweis in ``note``.
"""
from __future__ import annotations

from labcalc import sources as S

NG = "Angaben nicht am Original geprüft"
CHK = "Katalogangaben am 2026-12-07 geprüft"

REFS: dict[str, dict] = {
    # ------------------------------------------------------------------ Röntgenbeugung
    "scherrer1918": {
        "type": "article", "authors": "Scherrer, P.",
        "title": "Bestimmung der Grösse und der inneren Struktur von Kolloidteilchen mittels Röntgenstrahlen",
        "container": "Nachrichten von der Gesellschaft der Wissenschaften zu Göttingen, Mathematisch-Physikalische Klasse",
        "year": "1918", "pages": "98-100"},
    "langford1978": {
        "type": "article", "authors": "Langford, J. I.; Wilson, A. J. C.",
        "title": "Scherrer after sixty years: a survey and some new results in the determination of crystallite size",
        "container": "Journal of Applied Crystallography", "year": "1978", "volume": "11", "pages": "102-113",
        "doi": "10.1107/S0021889878012844"},
    "williamson1953": {
        "type": "article", "authors": "Williamson, G. K.; Hall, W. H.",
        "title": "X-ray line broadening from filed aluminium and wolfram", "container": "Acta Metallurgica",
        "year": "1953", "volume": "1", "pages": "22-31", "doi": "10.1016/0001-6160(53)90006-6"},
    "nelson1945": {
        "type": "article", "authors": "Nelson, J. B.; Riley, D. P.",
        "title": "An experimental investigation of extrapolation methods in the derivation of accurate unit-cell "
                 "dimensions of crystals",
        "container": "Proceedings of the Physical Society", "year": "1945", "volume": "57", "pages": "160-177",
        "doi": "10.1088/0959-5309/57/3/302"},
    "rachinger1948": {
        "type": "article", "authors": "Rachinger, W. A.",
        "title": "A correction for the alpha1 alpha2 doublet in the measurement of widths of X-ray diffraction lines",
        "container": "Journal of Scientific Instruments", "year": "1948", "volume": "25", "pages": "254-255",
        "doi": "10.1088/0950-7671/25/7/125"},
    "ryan1988": {
        "type": "article", "authors": "Ryan, C. G.; Clayton, E.; Griffin, W. L.; Sie, S. H.; Cousens, D. R.",
        "title": "SNIP, a statistics-sensitive background treatment for the quantitative analysis of PIXE spectra in "
                 "geoscience applications",
        "container": "Nuclear Instruments and Methods in Physics Research B", "year": "1988", "volume": "34",
        "pages": "396-402", "doi": "10.1016/0168-583X(88)90063-8"},
    "morhac1997": {
        "type": "article", "authors": "Morháč, M.; Kliman, J.; Matoušek, V.; Veselský, M.; Turzo, I.",
        "title": "Background elimination methods for multidimensional coincidence gamma-ray spectra",
        "container": "Nuclear Instruments and Methods in Physics Research A", "year": "1997", "volume": "401",
        "pages": "113-132", "doi": "10.1016/S0168-9002(97)01023-1"},
    "itc_c": {
        "type": "book", "authors": "Brown, P. J.; Fox, A. G.; Maslen, E. N.; O'Keefe, M. A.; Willis, B. T. M.",
        "title": "Intensity of diffracted intensities (Table 6.1.1.4: Cromer-Mann coefficients of the atomic "
                 "scattering factors)",
        "container": "International Tables for Crystallography, Vol. C (Hrsg. E. Prince), IUCr", "year": "2006",
        "pages": "554-595", "doi": "10.1107/97809553602060000600",
        "note": "Koeffizienten aus dem Gedächtnis übertragen, geprüft nur über f(0) = Z; " + NG},
    "bearden1967": {
        "type": "article", "authors": "Bearden, J. A.", "title": "X-ray wavelengths",
        "container": "Reviews of Modern Physics", "year": "1967", "volume": "39", "pages": "78-124",
        "doi": "10.1103/RevModPhys.39.78",
        "note": "Wellenlängen der Röhren als übliche Standardwerte der Gerätesoftware; " + NG},
    "wyckoff1963": {
        "type": "book", "authors": "Wyckoff, R. W. G.", "title": "Crystal Structures, Vol. 1",
        "container": "Interscience, New York", "year": "1963", "edition": "2",
        "note": "Strukturtypen und Gitterparameter der eingebauten Phasen; " + NG},
    "hall1991": {
        "type": "article", "authors": "Hall, S. R.; Allen, F. H.; Brown, I. D.",
        "title": "The crystallographic information file (CIF): a new standard archive file for crystallography",
        "container": "Acta Crystallographica A", "year": "1991", "volume": "47", "pages": "655-685",
        "doi": "10.1107/S010876739101067X"},
    "grazulis2012": {
        "type": "article", "authors": "Gražulis, S.; Daškevič, A.; Merkys, A.; Chateigner, D.; Lutterotti, L.; "
                                      "Quirós, M.; Serebryanaya, N. R.; Moeck, P.; Downs, R. T.; Le Bail, A.",
        "title": "Crystallography Open Database (COD): an open-access collection of crystal structures and platform "
                 "for world-wide collaboration",
        "container": "Nucleic Acids Research", "year": "2012", "volume": "40", "pages": "D420-D427",
        "doi": "10.1093/nar/gkr900"},
    "chung1974": {
        "type": "article", "authors": "Chung, F. H.",
        "title": "Quantitative interpretation of X-ray diffraction patterns of mixtures. I. Matrix-flushing method "
                 "for quantitative multicomponent analysis",
        "container": "Journal of Applied Crystallography", "year": "1974", "volume": "7", "pages": "519-525",
        "doi": "10.1107/S0021889874010375"},
    "hubbard1988": {
        "type": "article", "authors": "Hubbard, C. R.; Snyder, R. L.", "title": "RIR - measurement and use in "
        "quantitative XRD", "container": "Powder Diffraction", "year": "1988", "volume": "3", "pages": "74-77",
        "doi": "10.1017/S0885715600013257"},
    "thompson1987": {
        "type": "article", "authors": "Thompson, P.; Cox, D. E.; Hastings, J. B.",
        "title": "Rietveld refinement of Debye-Scherrer synchrotron X-ray data from Al2O3",
        "container": "Journal of Applied Crystallography", "year": "1987", "volume": "20", "pages": "79-83",
        "doi": "10.1107/S0021889887087090"},
    # ------------------------------------------------------------------ Phasendiagramme
    "massalski1990": {
        "type": "book", "authors": "Massalski, T. B. (Hrsg.)", "title": "Binary Alloy Phase Diagrams",
        "container": "ASM International, Materials Park (OH)", "year": "1990", "edition": "2",
        "note": "invariante Punkte, wie in Callister wiedergegeben; " + NG},
    "murray1984": {
        "type": "article", "authors": "Murray, J. L.; McAlister, A. J.", "title": "The Al-Si (aluminum-silicon) system",
        "container": "Bulletin of Alloy Phase Diagrams", "year": "1984", "volume": "5", "pages": "74-84",
        "doi": "10.1007/BF02868729", "note": NG},
    "subramanian1993": {
        "type": "article", "authors": "Subramanian, P. R.; Perepezko, J. H.", "title": "The Ag-Cu (silver-copper) system",
        "container": "Journal of Phase Equilibria", "year": "1993", "volume": "14", "pages": "62-75",
        "doi": "10.1007/BF02652162", "note": NG},
    # ------------------------------------------------------------------ Gitterbetrachter (KG)
    "basinski1955": {
        "type": "article", "authors": "Basinski, Z. S.; Hume-Rothery, W.; Sutton, A. L.",
        "title": "The lattice expansion of iron", "container": "Proceedings of the Royal Society of London A",
        "year": "1955", "volume": "229", "pages": "459-467", "doi": "10.1098/rspa.1955.0102", "note": NG},
    "ehrhart1991": {
        "type": "chapter", "authors": "Ehrhart, P.",
        "title": "Properties and interactions of atomic defects in metals and alloys",
        "container": "Landolt-Börnstein, New Series III/25, Springer, Berlin", "year": "1991",
        "note": "Bildungsenthalpien der Leerstellen; " + NG},
    "cordero2008": {
        "type": "article", "authors": "Cordero, B.; Gómez, V.; Platero-Prats, A. E.; Revés, M.; Echeverría, J.; "
        "Cremades, E.; Barragán, F.; Alvarez, S.", "title": "Covalent radii revisited",
        "container": "Dalton Transactions", "year": "2008", "pages": "2832-2838", "doi": "10.1039/b801115j", "note": NG},
    "hirth1980": {
        "type": "article", "authors": "Hirth, J. P.", "title": "Effects of hydrogen on the properties of iron and steel",
        "container": "Metallurgical Transactions A", "year": "1980", "volume": "11", "pages": "861-890",
        "doi": "10.1007/BF02654700", "note": NG},
    "hirth1982": {
        "type": "book", "authors": "Hirth, J. P.; Lothe, J.", "title": "Theory of Dislocations",
        "container": "Wiley, New York", "year": "1982", "edition": "2",
        "note": "Verschiebungsfeld der Stufenversetzung (isotrop, Volterra), Stapelfehler, Kleinwinkelkorngrenzen"},
    "willis1975": {
        "type": "book", "authors": "Willis, B. T. M.; Pryor, A. W.", "title": "Thermal Vibrations in Crystallography",
        "container": "Cambridge University Press", "year": "1975",
        "note": "mittleres Verschiebungsquadrat im Debye-Modell"},
    "eshelby1956": {
        "type": "chapter", "authors": "Eshelby, J. D.", "title": "The continuum theory of lattice defects",
        "container": "Solid State Physics 3, Academic Press, New York", "year": "1956", "pages": "79-144",
        "doi": "10.1016/S0081-1947(08)60132-0", "note": "Verschiebung um einen Fremdatom-Einschluss proportional zu 1/r²; " + NG},
    # ------------------------------------------------------------------ Stahl
    "ito1968": {
        "type": "misc", "authors": "Ito, Y.; Bessyo, K.",
        "title": "Weldability formula of high strength steels related to heat-affected zone cracking",
        "container": "International Institute of Welding, Doc. IX-576-68", "year": "1968", "note": NG},
    # ------------------------------------------------------------------ Verbunde
    "tsai1971": {
        "type": "article", "authors": "Tsai, S. W.; Wu, E. M.", "title": "A general theory of strength for anisotropic "
        "materials", "container": "Journal of Composite Materials", "year": "1971", "volume": "5", "pages": "58-80",
        "doi": "10.1177/002199837100500106"},
    "azzi1965": {
        "type": "article", "authors": "Azzi, V. D.; Tsai, S. W.", "title": "Anisotropic strength of composites",
        "container": "Experimental Mechanics", "year": "1965", "volume": "5", "pages": "283-288",
        "doi": "10.1007/BF02326292"},
    "hashin1980": {
        "type": "article", "authors": "Hashin, Z.", "title": "Failure criteria for unidirectional fiber composites",
        "container": "Journal of Applied Mechanics", "year": "1980", "volume": "47", "pages": "329-334",
        "doi": "10.1115/1.3153664"},
    "jones1999": {
        "type": "book", "authors": "Jones, R. M.", "title": "Mechanics of Composite Materials",
        "container": "Taylor & Francis, Philadelphia", "year": "1999", "edition": "2"},
    # ------------------------------------------------------------------ Ermüdung
    "astme739": {
        "type": "standard", "authors": "ASTM International",
        "title": "ASTM E739-10 (2015) Standard Practice for Statistical Analysis of Linear or Linearized "
                 "Stress-Life (S-N) and Strain-Life (e-N) Fatigue Data", "container": "ASTM International",
        "year": "2015", "note": NG},
    "astme1049": {
        "type": "standard", "authors": "ASTM International",
        "title": "ASTM E1049-85 (2017) Standard Practices for Cycle Counting in Fatigue Analysis",
        "container": "ASTM International", "year": "2017", "note": NG},
    "nelson1990": {
        "type": "book", "authors": "Nelson, W.",
        "title": "Accelerated Testing: Statistical Models, Test Plans, and Data Analyses",
        "container": "Wiley, New York", "year": "1990", "note": "Maximum-Likelihood-Schätzung mit zensierten Daten"},
    "swt1970": {
        "type": "article", "authors": "Smith, K. N.; Watson, P.; Topper, T. H.",
        "title": "A stress-strain function for the fatigue of metals", "container": "Journal of Materials",
        "year": "1970", "volume": "5", "pages": "767-778"},
    "shigley": {
        "type": "book", "authors": "Budynas, R. G.; Nisbett, J. K.", "title": "Shigley's Mechanical Engineering Design",
        "container": "McGraw-Hill, New York", "year": "2015", "edition": "10",
        "note": "Marin-Faktoren (Oberfläche, Grösse, Belastung, Temperatur, Zuverlässigkeit); " + NG},
    # ------------------------------------------------------------------ Weibull, Bruch
    "bernard1953": {
        "type": "article", "authors": "Benard, A.; Bos-Levenbach, E. C.",
        "title": "Het uitzetten van waarnemingen op waarschijnlijkheids-papier (The plotting of observations on "
                 "probability paper)", "container": "Statistica Neerlandica", "year": "1953", "volume": "7",
        "pages": "163-173", "doi": "10.1111/j.1467-9574.1953.tb00821.x", "note": NG},
    "efron1993": {
        "type": "book", "authors": "Efron, B.; Tibshirani, R. J.", "title": "An Introduction to the Bootstrap",
        "container": "Chapman & Hall, New York", "year": "1993"},
    "astmc1239": {
        "type": "standard", "authors": "ASTM International",
        "title": "ASTM C1239-13 (2018) Standard Practice for Reporting Uniaxial Strength Data and Estimating Weibull "
                 "Distribution Parameters for Advanced Ceramics", "container": "ASTM International", "year": "2018",
        "note": NG},
    "quinn2003": {
        "type": "article", "authors": "Quinn, G. D.",
        "title": "Weibull strength scaling for standardized rectangular flexure specimens",
        "container": "Journal of the American Ceramic Society", "year": "2003", "volume": "86", "pages": "508-510",
        "doi": "10.1111/j.1151-2916.2003.tb03329.x", "note": NG},
    "astme399": {
        "type": "standard", "authors": "ASTM International",
        "title": "ASTM E399-22 Standard Test Method for Linear-Elastic Plane-Strain Fracture Toughness of Metallic "
                 "Materials", "container": "ASTM International", "year": "2022", "note": NG},
    # ------------------------------------------------------------------ Härte, Gefüge
    "iso4545": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "title": "ISO 4545-1:2017 Metallic materials - Knoop hardness test - Part 1: Test method", "year": "2017",
        "note": NG},
    "astme112": {
        "type": "standard", "authors": "ASTM International",
        "title": "ASTM E112-13 (2021) Standard Test Methods for Determining Average Grain Size",
        "container": "ASTM International", "year": "2021", "note": NG},
    "hall1951": {
        "type": "article", "authors": "Hall, E. O.", "title": "The deformation and ageing of mild steel: III "
        "Discussion of results", "container": "Proceedings of the Physical Society B", "year": "1951",
        "volume": "64", "pages": "747-753", "doi": "10.1088/0370-1301/64/9/303"},
    "petch1953": {
        "type": "article", "authors": "Petch, N. J.", "title": "The cleavage strength of polycrystals",
        "container": "Journal of the Iron and Steel Institute", "year": "1953", "volume": "174", "pages": "25-28"},
    # ------------------------------------------------------------------ Korrosion, Kriechen
    "stern1957": {
        "type": "article", "authors": "Stern, M.; Geary, A. L.",
        "title": "Electrochemical polarization I. A theoretical analysis of the shape of polarization curves",
        "container": "Journal of the Electrochemical Society", "year": "1957", "volume": "104", "issue": "1", "pages": "56-63",
        "doi": "10.1149/1.2428496"},
    "astmg59": {
        "type": "standard", "authors": "ASTM International",
        "title": "ASTM G59-97 (2020) Standard Test Method for Conducting Potentiodynamic Polarization Resistance "
                 "Measurements", "container": "ASTM International", "year": "2020", "note": "Katalog am 2026-12-07 geprüft (ASTM-Katalog), gültige Ausgabe G59-23; R_p als Steigung bei i = 0, Abtastung ±30 mV um E_corr mit 0,6 V/h und Ruhepotential nach 5 und 55 min an frei zugänglichen Wiedergaben verglichen"},
    "astmg5": {
        "type": "standard", "authors": "ASTM International",
        "title": "ASTM G5-14 (2021) Standard Reference Test Method for Making Potentiodynamic Anodic Polarization "
                 "Measurements", "container": "ASTM International", "year": "2021",
        "note": f"{CHK} (ASTM-Katalog, gültige Ausgabe); Referenzkurve mit Streuband nach dem Anwendungsbereich"},
    "astmg61": {
        "type": "standard", "authors": "ASTM International",
        "title": "ASTM G61-86 (2018) Standard Test Method for Conducting Cyclic Potentiodynamic Polarization Measurements "
                 "for Localized Corrosion Susceptibility of Iron-, Nickel-, or Cobalt-Based Alloys",
        "container": "ASTM International", "year": "2018",
        "note": f"{CHK} (ASTM-Katalog); gültige Ausgabe G61-86 (2024); Schutzpotential nach dem Anwendungsbereich"},
    "calder1995": {
        "type": "article", "authors": "Calder, N.", "title": "Corrosion in sea water", "container": "Professional BoatBuilder",
        "year": "1995", "note": "Galvanische Reihe in Meerwasser (Spannen in V, nach LaQue / ASTM G82); an einer Abschrift im Netz gelesen, Heft nicht eingesehen"},
    "eun2020": {
        "type": "book", "authors": "Eun, J.-C. (T.)", "title": "Handbook of Engineering Practice of Materials and Corrosion",
        "container": "Springer Nature Switzerland, Cham", "year": "2020", "isbn": "978-3-030-36429-8",
        "doi": "10.1007/978-3-030-36430-4", "note": "Grenzen 0,15 / 0,30 / 0,50 V je Umgebung, über eine Sekundärquelle gelesen"},
    "wagner1938": {
        "type": "article", "authors": "Wagner, C.; Traud, W.",
        "title": "Über die Deutung von Korrosionsvorgängen durch Überlagerung von elektrochemischen Teilvorgängen und über die Potentialbildung an Mischelektroden",
        "container": "Zeitschrift für Elektrochemie 44, 391–402", "year": "1938", "doi": "10.1002/bbpc.19380440702"},
    "en10088_1": {
        "type": "standard", "authors": "CEN", "container": "Beuth / CEN",
        "title": "EN 10088-1 Nichtrostende Stähle – Teil 1: Verzeichnis der nichtrostenden Stähle", "year": "2014",
        "note": "PREN-Bereiche der Signaturklassen aus den Analysengrenzen (Cr, Mo, N) der genannten Sorten berechnet; Norm nicht eingesehen, Grenzen aus Werkstoffdatenblättern; Ausgabe 2014 zurückgezogen, ersetzt durch EN 10088-1:2023"},
    "astmg150": {
        "type": "standard", "authors": "ASTM International",
        "title": "ASTM G150-18 Standard Test Method for Electrochemical Critical Pitting Temperature Testing of Stainless "
                 "Steels and Related Alloys", "container": "ASTM International", "year": "2018", "note": "Katalog am 2026-12-07 geprüft (ASTM-Katalog), gültige Ausgabe G150-18 (2024); Kriterium 100 µA/cm² über 60 s und Heizrate 1 °C/min an frei zugänglichen Wiedergaben verglichen"},
    "norsokm001": {
        "type": "standard", "authors": "Standards Norway", "title": "NORSOK M-001 Materials selection, Rev. 4",
        "container": "Standards Norway, Lysaker", "year": "2004",
        "note": "PRE = Cr + 3,3 Mo + 16 N geprüft an Entwurf 1 zu Rev. 4 (Jan. 2004), Abschnitt 3.1.16; Rev. 4 zurückgezogen, gültig ist M-001:2025 (nicht eingesehen)"},
    "iso15156_3": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization", "year": "2015",
        "title": "ISO 15156-3:2015 Petroleum and natural gas industries – Materials for use in H2S-containing environments in oil and gas "
                 "production – Part 3: Cracking-resistant CRAs (corrosion-resistant alloys) and other alloys",
        "note": "Form Cr + 3,3 (Mo + 0,5 W) + 16 N (Abschnitt 6.3) nur aus Sekundärquelle; Ausgabe 2015 zurückgezogen, "
                "ersetzt durch ISO 15156-3:2020; " + NG},
    "cramer2005": {
        "type": "incollection", "authors": "Grubb, J. F.; DeBold, T.; Fritz, J. D.", "title": "Corrosion of wrought stainless steels",
        "container": "ASM Handbook, Vol. 13B: Corrosion: Materials, S. D. Cramer, B. S. Covino Jr. (Hrsg.), ASM International, "
                     "Materials Park", "year": "2005", "pages": "54-77", "doi": "10.31399/asm.hb.v13b.a0003812",
        "isbn": "0-87170-707-1",
        "note": f"N-Faktor 16 bis 30 (S. 58), über eine Sekundärquelle mit Seitenangabe gelesen; {CHK} (Crossref)"},
    "astmg82": {
        "type": "standard", "authors": "ASTM International",
        "title": "ASTM G82-98 (2014) Standard Guide for Development and Use of a Galvanic Series for Predicting Galvanic "
                 "Corrosion Performance", "container": "ASTM International", "year": "2014",
        "note": f"{CHK} (ASTM-Katalog); gültige Ausgabe G82-98 (2021)e1; Reihe nach LaQue über ihre Wiedergabe im AWS "
                "Welding Handbook verglichen"},
    "iso17475": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization", "year": "2005",
        "title": "ISO 17475:2005 Corrosion of metals and alloys – Electrochemical test methods – Guidelines for conducting "
                 "potentiostatic and potentiodynamic polarization measurements", "note": "Katalog am 2026-12-07 geprüft (ISO-Katalog, bestätigt 2025, Korrektur 1:2006); Begriff Durchbruchpotential (Abschnitt 3.2) an der Leseprobe gesehen"},
    "revie2008": {
        "type": "book", "authors": "Revie, R. W.; Uhlig, H. H.", "title": "Corrosion and Corrosion Control: An Introduction "
        "to Corrosion Science and Engineering", "container": "Wiley-Interscience, Hoboken, 4th ed.", "year": "2008",
        "doi": "10.1002/9780470277270", "isbn": "978-0-471-73279-2", "note": NG},
    "sedriks1996": {
        "type": "book", "authors": "Sedriks, A. J.", "title": "Corrosion of Stainless Steels",
        "container": "Wiley, New York, 2nd ed. (Corrosion Monograph Series)", "year": "1996", "isbn": "0-471-00792-7",
        "note": f"{CHK} (Library of Congress); Fenster der Signaturklassen an frei zugänglichen Quellen verglichen, Buch nicht eingesehen"},
    "szklarska1986": {
        "type": "book", "authors": "Szklarska-Smialowska, Z.", "title": "Pitting Corrosion of Metals",
        "container": "National Association of Corrosion Engineers (NACE), Houston", "year": "1986", "isbn": "0-915567-19-9",
        "note": f"{CHK} (Library of Congress); Stromtransienten metastabiler Löcher an frei zugänglichen Quellen bestätigt, Buch nicht eingesehen"},
    "schutz2005": {
        "type": "incollection", "authors": "Schutz, R. W.", "title": "Corrosion of titanium and titanium alloys",
        "container": "ASM Handbook Vol. 13B: Corrosion: Materials, ASM International, Materials Park", "year": "2005",
        "pages": "252-299", "doi": "10.31399/asm.hb.v13b.a0003822",
        "note": f"{CHK} (Crossref); Fenster der Titan-Klasse an frei zugänglichen Quellen verglichen, Kapitel nicht eingesehen"},
    "song1999": {
        "type": "article", "authors": "Song, G. L.; Atrens, A.", "title": "Corrosion mechanisms of magnesium alloys",
        "container": "Advanced Engineering Materials", "year": "1999", "volume": "1", "issue": "1", "pages": "11-33",
        "doi": "10.1002/(SICI)1527-2648(199909)1:1<11::AID-ADEM11>3.0.CO;2-N",
        "note": f"{CHK} (Crossref); Fenster der Magnesium-Klasse an frei zugänglichen Quellen verglichen, Volltext nicht eingesehen"},
    "jaworska2021": {
        "type": "article", "authors": "Jaworska, L.; Skrzekut, T.; Stępień, M.; Pałka, P.; Boczkal, G.; Zwoliński, A.; Noga, P.; Podsiadło, M.; Wnuk, R.; Ostachowski, P.",
        "title": "The pressure compaction of Zr-Nb powder mixtures and selected properties of sintered and KOBO-extruded Zr-xNb materials",
        "container": "Materials", "year": "2021", "volume": "14", "issue": "12", "pages": "3172", "doi": "10.3390/ma14123172",
        "note": "Table 7, Zr reference: E_corr, i_corr, i_p und E_br in 3,5 % NaCl gegen Ag|AgCl (3 M KCl), aus dem Volltext (PMC8227923) übernommen"},
    "sawyer1995": {
        "type": "book", "authors": "Sawyer, D. T.; Sobkowiak, A.; Roberts, J. L., Jr.", "title": "Electrochemistry for Chemists",
        "container": "Wiley, New York, 2nd ed.", "year": "1995", "pages": "192", "isbn": "0-471-59468-7",
        "note": f"{CHK} (Library of Congress); Potentiale der Bezugselektroden an frei zugänglichen Tabellen verglichen, Buch nicht eingesehen"},
    "kawashima2023": {
        "type": "article", "authors": "Kawashima, K.; Márquez, R. A.; Son, Y. J.; Guo, C.; Vaidyula, R. R.; Smith, L. A.; Chukwuneke, C. E.; Mullins, C. B.",
        "title": "Accurate potentials of Hg/HgO electrodes: practical parameters for reporting alkaline water electrolysis overpotentials",
        "container": "ACS Catalysis", "year": "2023", "volume": "13", "issue": "3", "pages": "1893-1898", "doi": "10.1021/acscatal.2c05655",
        "note": "Wert E(Hg|HgO, 1 M NaOH) = 0,108 V vs SHE aus dem Volltext (NSF PAR 10477916); Angaben an Crossref geprüft"},
    "norton1929": {
        "type": "book", "authors": "Norton, F. H.", "title": "The Creep of Steel at High Temperatures",
        "container": "McGraw-Hill, New York", "year": "1929"},
    # ------------------------------------------------------------------ Struktur bei T (werk/struktur.py)
    "roberts1953": {
        "type": "article", "authors": "Roberts, C. S.",
        "title": "Effect of carbon on the volume fractions and lattice parameters of retained austenite and martensite",
        "container": "Transactions of the AIME (Journal of Metals)", "year": "1953", "volume": "197", "pages": "203-204",
        "doi": "10.1007/BF03397477", "note": NG},
    "speich1972": {
        "type": "article", "authors": "Speich, G. R.; Leslie, W. C.", "title": "Tempering of steel",
        "container": "Metallurgical Transactions", "year": "1972", "volume": "3", "pages": "1043-1054",
        "doi": "10.1007/BF02642436", "note": NG},
    "krauss2015": {
        "type": "book", "authors": "Krauss, G.", "title": "Steels: Processing, Structure, and Performance",
        "container": "ASM International, Materials Park, 2nd ed.", "year": "2015", "note": NG},
    "polmear2017": {
        "type": "book", "authors": "Polmear, I.; StJohn, D.; Nie, J.-F.; Qian, M.",
        "title": "Light Alloys: Metallurgy of the Light Metals", "container": "Butterworth-Heinemann, Oxford, 5th ed.",
        "year": "2017", "note": NG},
    "asm1990v1": {
        "type": "book",
        "title": "ASM Handbook, Vol. 1: Properties and Selection: Irons, Steels, and High-Performance Alloys",
        "container": "ASM International", "year": "1990", "note": NG},
    "asm1990v2": {
        "type": "book",
        "title": "ASM Handbook, Vol. 2: Properties and Selection: Nonferrous Alloys and Special-Purpose Materials",
        "container": "ASM International", "year": "1990", "note": NG},
    "lutjering2007": {
        "type": "book", "authors": "Lütjering, G.; Williams, J. C.", "title": "Titanium",
        "container": "Springer, Berlin, 2nd ed.", "year": "2007", "doi": "10.1007/978-3-540-73036-1", "note": NG},
    "nayebhashemi1988": {
        "type": "book", "authors": "Nayeb-Hashemi, A. A.; Clark, J. B. (Hrsg.)", "title": "Phase Diagrams of Binary Magnesium Alloys",
        "container": "ASM International, Metals Park", "year": "1988", "note": NG},
    "reed2006": {
        "type": "book", "authors": "Reed, R. C.", "title": "The Superalloys: Fundamentals and Applications",
        "container": "Cambridge University Press", "year": "2006", "doi": "10.1017/CBO9780511541285", "note": NG},
    "strobl2007": {
        "type": "book", "authors": "Strobl, G.", "title": "The Physics of Polymers",
        "container": "Springer, Berlin, 3rd ed.", "year": "2007", "doi": "10.1007/978-3-540-68411-4", "note": NG},
    "zachariasen1932": {
        "type": "article", "authors": "Zachariasen, W. H.", "title": "The atomic arrangement in glass",
        "container": "Journal of the American Chemical Society", "year": "1932", "volume": "54", "pages": "3841-3851",
        "doi": "10.1021/ja01349a006", "note": NG},
    "oberlin1984": {
        "type": "article", "authors": "Oberlin, A.", "title": "Carbonization and graphitization", "container": "Carbon",
        "year": "1984", "volume": "22", "pages": "521-541", "doi": "10.1016/0008-6223(84)90086-1", "note": NG},
    "yang2007": {
        "type": "article", "authors": "Yang, H.; Yan, R.; Chen, H.; Lee, D. H.; Zheng, C.",
        "title": "Characteristics of hemicellulose, cellulose and lignin pyrolysis", "container": "Fuel", "year": "2007",
        "volume": "86", "issue": "12-13", "pages": "1781-1788", "doi": "10.1016/j.fuel.2006.12.013",
        "note": "Bereiche 220–315 °C (Hemicellulose) und 315–400 °C (Cellulose) nur in einem Suchauszug gesehen; " + NG},
    # ------------------------------------------------------------------ Cellulose beim Erwärmen (Runde V)
    "lin2009": {
        "type": "article", "authors": "Lin, Y.-C.; Cho, J.; Tompsett, G. A.; Westmoreland, P. R.; Huber, G. W.",
        "title": "Kinetics and mechanism of cellulose pyrolysis", "container": "The Journal of Physical Chemistry C",
        "year": "2009", "volume": "113", "pages": "20097-20107", "doi": "10.1021/jp906702p",
        "note": "An Textauszügen des Artikels geprüft: Depolymerisation zu Levoglucosan als erster Schritt, Kohle aus der Polymerisation der Produkte"},
    "shafizadeh1982": {
        "type": "article", "authors": "Shafizadeh, F.", "title": "Introduction to pyrolysis of biomass",
        "container": "Journal of Analytical and Applied Pyrolysis", "year": "1982", "volume": "3", "pages": "283-305",
        "doi": "10.1016/0165-2370(82)80017-X", "note": NG},
    "fpl2010": {
        "type": "report", "authors": "Forest Products Laboratory",
        "title": "Wood Handbook: Wood as an Engineering Material (General Technical Report FPL-GTR-190)",
        "container": "U.S. Department of Agriculture, Forest Service, Madison", "year": "2010",
        "note": "Kap. 4 (Holzfeuchte, Ausgleichsfeuchte) und Kap. 3 (Asche); " + NG},
    "iso1762": {
        "type": "standard", "authors": "ISO",
        "title": "ISO 1762:2019 Paper, board, pulps and cellulose nanomaterials – Determination of residue (ash content) on "
                 "ignition at 525 °C", "container": "International Organization for Standardization, Genf", "year": "2019",
        "url": "https://www.iso.org/standard/73414.html",
        "note": "Titel und Glühtemperatur aus der Normangabe, Verhalten der Füllstoffe aus einer Zusammenfassung; Normtext nicht eingesehen; " + NG},
}


def _extra() -> dict:
    """Quellen der Strukturdaten (COD-Veröffentlichungen, Literaturzellen, Normen der Werkstoffzustände)."""
    from . import gefuege, phasediag, struktur
    return {**gefuege.sources(), **phasediag.sources(), **struktur.sources_registry()}


def rec(key: str) -> dict:
    """Quellendatensatz aus diesem Modul, aus den gemeinsamen Quellen (labcite.SHARED), aus labcalc.sources oder aus den
    Strukturdaten."""
    import labcite
    if key in REFS:
        return dict(REFS[key])
    if key in labcite.SHARED:
        return dict(labcite.SHARED[key])
    if key in S.REFS:
        return S.ref(key)
    if key in _extra():
        return dict(_extra()[key])
    raise KeyError(f"Quelle {key} unbekannt")


def known(key: str) -> bool:
    import labcite
    return key in REFS or key in labcite.SHARED or key in S.REFS or key in _extra()


def cite(b, keys) -> list[str]:
    """Quellen in die Literatur des Bundles schreiben; gibt die Schlüssel zurück (unbekannte werden ausgelassen)."""
    import labcite
    out = []
    for k in [keys] if isinstance(keys, str) else (keys or []):
        if k and known(k) and k not in out:
            labcite.to_bib(b, k, rec(k))
            out.append(k)
    return out


def short(key: str, lang: str = "de") -> str:
    import labcite
    return labcite.short(rec(key), lang)


def listing(keys, lang: str = "de") -> list[dict]:
    """Für die Seite: Schlüssel, Kurzform und ausgeschriebene Angabe."""
    import labcite
    out = []
    for k in keys or []:
        if known(k):
            r = rec(k)
            out.append({"key": k, "short": labcite.short(r, lang), "text": labcite.text(r, lang),
                        "unchecked": NG in (r.get("note") or "")})
    return out
