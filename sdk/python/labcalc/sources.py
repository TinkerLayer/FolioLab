"""Quellen für Formelsammlung und Konstanten (Rechner, eigene Gleichungen, Elementrechner).

Jeder Eintrag ist ein Quellendatensatz im Format von ``labcite`` (type, authors, title, container, year, …), damit
Oberfläche und Bericht ihn gleich behandeln: kurz im Tooltip, ausgeschrieben im Literaturverzeichnis.

Konstanten: CODATA 2022 (NIST), definierte SI-Konstanten nach der SI-Broschüre (9. Ausgabe, 2019).
Formeln: Lehrbücher und Normen je Sachgebiet; ``note`` nennt das Thema, unter dem die Formel dort steht.
Seitenzahlen werden nur genannt, wo sie geprüft sind.
"""
from __future__ import annotations

REFS: dict[str, dict] = {
    # ------------------------------------------------------------------ Konstanten
    "codata2022": {
        "type": "article", "authors": "Mohr, P. J.; Newell, D. B.; Taylor, B. N.; Tiesinga, E.",
        "title": "CODATA recommended values of the fundamental physical constants: 2022",
        "container": "Reviews of Modern Physics", "year": "2025", "volume": "97", "pages": "025002",
        "doi": "10.1103/RevModPhys.97.025002", "url": "https://physics.nist.gov/cuu/Constants/",
        "note": "Werte wie in der NIST-Tabelle (2022 CODATA adjustment)"},
    "si2019": {
        "type": "standard", "authors": "{BIPM}",                     # Körperschaft; Kurzform „BIPM 2019“
        "title": "The International System of Units (SI)", "container": "Bureau International des Poids et Mesures", "year": "2019", "edition": "9. Ausgabe",
        "url": "https://www.bipm.org/en/publications/si-brochure",
        "note": "definierende Konstanten (Tab. 1) und Celsius-Temperatur"},
    "greenbook": {
        "type": "book", "authors": "Cohen, E. R.; Cvitaš, T.; Frey, J. G.; Holmström, B.; Kuchitsu, K.; Marquardt, R.; "
                                   "Mills, I.; Pavese, F.; Quack, M.; Stohner, J.; Strauss, H. L.; Takami, M.; Thor, A. J.",
        "title": "Quantities, Units and Symbols in Physical Chemistry (IUPAC Green Book)",
        "container": "RSC Publishing", "year": "2007", "edition": "3. Auflage", "doi": "10.1039/9781847557889",
        "note": "Hrsg.; Standardzustand und Standardkonzentration"},
    # ------------------------------------------------------------------ Messunsicherheit (labcalc.uncertainty)
    "jcgm100": {
        "type": "standard", "authors": "{JCGM}", "container": "Joint Committee for Guides in Metrology (BIPM)", "year": "2008",
        "title": "JCGM 100:2008 Evaluation of measurement data – Guide to the expression of uncertainty in measurement (GUM)",
        "url": "https://www.bipm.org/en/committees/jc/jcgm/publications",
        "note": "Fortpflanzungsgesetz (5.1, 5.2), Typ A/B (4.2, 4.3), Welch–Satterthwaite (G.4), Rundung (7.2.6)"},
    "jcgm101": {
        "type": "standard", "authors": "{JCGM}", "container": "Joint Committee for Guides in Metrology (BIPM)", "year": "2008",
        "title": "JCGM 101:2008 Evaluation of measurement data – Supplement 1 to the GUM – Propagation of distributions "
                 "using a Monte Carlo method",
        "url": "https://www.bipm.org/en/committees/jc/jcgm/publications",
        "note": "Verteilungen (6.4), Überdeckungsintervalle (7.7), adaptives Verfahren (7.9)"},
    "jcgm200": {
        "type": "standard", "authors": "{JCGM}", "container": "Joint Committee for Guides in Metrology (BIPM)", "year": "2012",
        "title": "JCGM 200:2012 International vocabulary of metrology – Basic and general concepts and associated terms (VIM)",
        "url": "https://www.bipm.org/en/committees/jc/jcgm/publications", "edition": "3. Ausgabe"},
    "din1319-4": {
        "type": "standard", "authors": "DIN", "container": "Deutsches Institut für Normung", "year": "1999",
        "title": "DIN 1319-4:1999-02 Grundlagen der Messtechnik – Teil 4: Auswerten von Messungen; Messunsicherheit",
        "note": "Angaben nicht am Original geprüft"},
    "taylor1997": {
        "type": "book", "authors": "Taylor, J. R.", "title": "An Introduction to Error Analysis: The Study of Uncertainties "
        "in Physical Measurements", "container": "University Science Books", "year": "1997", "edition": "2. Auflage",
        "note": "Kap. 3 (Fortpflanzung unabhängiger Unsicherheiten)"},
    "quam2012": {
        "type": "book", "authors": "Ellison, S. L. R.; Williams, A.", "year": "2012", "edition": "3. Auflage",
        "title": "EURACHEM/CITAC Guide CG 4: Quantifying Uncertainty in Analytical Measurement", "container": "Eurachem",
        "url": "https://www.eurachem.org/index.php/publications/guides/quam",
        "note": "Hrsg.; Rechteck- und Dreieckverteilung für Herstellerangaben und Glasgeräte (Anhang E, G)"},
    "iec60751": {
        "type": "standard", "authors": "IEC", "container": "International Electrotechnical Commission", "year": "2022",
        "title": "IEC 60751:2022 Industrial platinum resistance thermometers and platinum temperature sensors",
        "note": "Toleranzklassen AA, A, B, C; Angaben nicht am Original geprüft"},
    "iec60584-1": {
        "type": "standard", "authors": "IEC", "container": "International Electrotechnical Commission", "year": "2013",
        "title": "IEC 60584-1:2013 Thermocouples – Part 1: EMF specifications and tolerances",
        "note": "Grenzabweichungen Klasse 1 und 2; Angaben nicht am Original geprüft"},
    "iso7500-1": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization", "year": "2018",
        "title": "ISO 7500-1:2018 Metallic materials – Calibration and verification of static uniaxial testing machines – "
                 "Part 1: Tension/compression testing machines – Calibration and verification of the force-measuring system",
        "note": "Klassen 0,5/1/2/3, relative Messabweichung q; Angaben nicht am Original geprüft"},
    "iso9513": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization", "year": "2012",
        "title": "ISO 9513:2012 Metallic materials – Calibration of extensometer systems used in uniaxial testing",
        "note": "Klassen 0,2/0,5/1/2 (relative oder absolute Abweichung, der grössere Wert); Angaben nicht am Original geprüft"},
    "iso1042": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization", "year": "1998",
        "title": "ISO 1042:1998 Laboratory glassware – One-mark volumetric flasks",
        "note": "Fehlergrenzen Klasse A; Klasse B doppelt; Angaben nicht am Original geprüft"},
    "iso648": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization", "year": "2008",
        "title": "ISO 648:2008 Laboratory glassware – Single-volume pipettes",
        "note": "Fehlergrenzen Klasse A; Klasse B doppelt; Angaben nicht am Original geprüft"},
    "iso385": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization", "year": "2005",
        "title": "ISO 385:2005 Laboratory glassware – Burettes",
        "note": "Fehlergrenzen Klasse A; Angaben nicht am Original geprüft"},
    "iso8655-2": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization", "year": "2022",
        "title": "ISO 8655-2:2022 Piston-operated volumetric apparatus – Part 2: Pipettes",
        "note": "Höchstzulässige systematische Messabweichung bei Nennvolumen; Angaben nicht am Original geprüft"},
    "bronstein": {
        "type": "book", "authors": "Bronshtein, I. N.; Semendyayev, K. A.; Musiol, G.; Mühlig, H.",
        "title": "Handbook of Mathematics", "container": "Springer", "year": "2015", "edition": "6. Auflage"},
    # ------------------------------------------------------------------ Physik, Technik
    "halliday": {
        "type": "book", "authors": "Halliday, D.; Resnick, R.; Walker, J.", "title": "Fundamentals of Physics",
        "container": "Wiley", "year": "2014", "edition": "10. Auflage"},
    "gross2": {
        "type": "book", "authors": "Gross, D.; Hauger, W.; Schröder, J.; Wall, W. A.",
        "title": "Technische Mechanik 2: Elastostatik", "container": "Springer Vieweg", "year": "2017",
        "edition": "13. Auflage"},
    "callister": {
        "type": "book", "authors": "Callister, W. D.; Rethwisch, D. G.",
        "title": "Materials Science and Engineering: An Introduction", "container": "Wiley", "year": "2018",
        "edition": "10. Auflage"},
    "iso6892": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "title": "ISO 6892-1:2019 Metallic materials – Tensile testing – Part 1: Method of test at room temperature",
        "year": "2019", "note": "deutsch: Metallische Werkstoffe – Zugversuch – Teil 1: Prüfverfahren bei Raumtemperatur"},
    "iso178": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "title": "ISO 178:2019 Plastics – Determination of flexural properties", "year": "2019",
        "note": "deutsch: Kunststoffe – Bestimmung der Biegeeigenschaften"},
    "anderson": {
        "type": "book", "authors": "Anderson, T. L.", "title": "Fracture Mechanics: Fundamentals and Applications",
        "container": "CRC Press", "year": "2017", "edition": "4. Auflage"},
    "iso6507": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "title": "ISO 6507-1:2018 Metallic materials – Vickers hardness test – Part 1: Test method",
        "year": "2018", "note": "deutsch: Metallische Werkstoffe – Härteprüfung nach Vickers – Teil 1: Prüfverfahren"},
    "iso6506": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "title": "ISO 6506-1:2014 Metallic materials – Brinell hardness test – Part 1: Test method",
        "year": "2014", "note": "deutsch: Metallische Werkstoffe – Härteprüfung nach Brinell – Teil 1: Prüfverfahren"},
    "iso18265": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "title": "ISO 18265:2013 Metallic materials – Conversion of hardness values", "year": "2013",
        "note": "deutsch: Metallische Werkstoffe – Umwertung von Härtewerten; Faktor 3,3 im Rechner ist ein Faustwert, nicht gegen die Tabellen der Norm geprüft; belastbare Umwertung nur mit den Tabellen der Norm"},
    "bergman": {
        "type": "book", "authors": "Bergman, T. L.; Lavine, A. S.; Incropera, F. P.; DeWitt, D. P.",
        "title": "Fundamentals of Heat and Mass Transfer", "container": "Wiley", "year": "2011", "edition": "7. Auflage"},
    "white": {
        "type": "book", "authors": "White, F. M.", "title": "Fluid Mechanics", "container": "McGraw-Hill",
        "year": "2011", "edition": "7. Auflage"},
    "hecht": {
        "type": "book", "authors": "Hecht, E.", "title": "Optics", "container": "Pearson", "year": "2017",
        "edition": "5. Auflage"},
    "murphy": {
        "type": "book", "authors": "Murphy, D. B.; Davidson, M. W.",
        "title": "Fundamentals of Light Microscopy and Electronic Imaging", "container": "Wiley-Blackwell",
        "year": "2012", "edition": "2. Auflage"},
    "krane": {
        "type": "book", "authors": "Krane, K. S.", "title": "Introductory Nuclear Physics", "container": "Wiley",
        "year": "1988"},
    "bateman1910": {
        "type": "article", "authors": "Bateman, H.",
        "title": "The solution of a system of differential equations occurring in the theory of radioactive "
                 "transformations", "container": "Proceedings of the Cambridge Philosophical Society", "year": "1910",
        "volume": "15", "pages": "423-427"},
    "stuiver1977": {
        "type": "article", "authors": "Stuiver, M.; Polach, H. A.", "title": "Discussion: Reporting of 14C data",
        "container": "Radiocarbon", "year": "1977", "volume": "19", "issue": "3", "pages": "355-363",
        "doi": "10.1017/S0033822200003672"},
    "godwin1962": {
        "type": "article", "authors": "Godwin, H.", "title": "Half-life of radiocarbon", "container": "Nature",
        "year": "1962", "volume": "195", "pages": "984", "doi": "10.1038/195984a0"},
    "steiger1977": {
        "type": "article", "authors": "Steiger, R. H.; Jaeger, E.",
        "title": "Subcommission on geochronology: convention on the use of decay constants in geo- and "
                 "cosmochronology", "container": "Earth and Planetary Science Letters", "year": "1977",
        "volume": "36", "issue": "3", "pages": "359-362", "doi": "10.1016/0012-821X(77)90060-7"},
    "jaffey1971": {
        "type": "article", "authors": "Jaffey, A. H.; Flynn, K. F.; Glendenin, L. E.; Bentley, W. C.; Essling, A. M.",
        "title": "Precision measurement of half-lives and specific activities of 235U and 238U",
        "container": "Physical Review C", "year": "1971", "volume": "4", "issue": "5", "pages": "1889-1906",
        "doi": "10.1103/PhysRevC.4.1889"},
    "villa2015": {
        "type": "article", "authors": "Villa, I. M.; De Bievre, P.; Holden, N. E.; Renne, P. R.",
        "title": "IUPAC-IUGS recommendation on the half life of 87Rb",
        "container": "Geochimica et Cosmochimica Acta", "year": "2015", "volume": "164", "pages": "382-385",
        "doi": "10.1016/j.gca.2015.05.025"},
    # ------------------------------------------------------------------ Werkstoffkunde (Formeln und Werkstoffdaten)
    "crc97": {
        "type": "book", "authors": "Haynes, W. M.; Lide, D. R.; Bruno, T. J.", "title": "CRC Handbook of Chemistry and Physics",
        "container": "CRC Press", "year": "2016", "edition": "97. Auflage",
        "note": "Hrsg.; Eigenschaften der Elemente (elastische Konstanten, Wärmeleitfähigkeit, Ausdehnung, spez. Widerstand)"},
    "kittel": {
        "type": "book", "authors": "Kittel, C.", "title": "Introduction to Solid State Physics", "container": "Wiley",
        "year": "2005", "edition": "8. Auflage", "note": "Kristallstrukturen und Gitterkonstanten der Elemente"},
    "mark2007": {
        "type": "book", "authors": "Mark, J. E.", "title": "Physical Properties of Polymers Handbook",
        "container": "Springer", "year": "2007", "edition": "2. Auflage", "doi": "10.1007/978-0-387-69002-5",
        "note": "Hrsg.; Glasübergangs- und Schmelztemperaturen"},
    "sze2007": {
        "type": "book", "authors": "Sze, S. M.; Ng, K. K.", "title": "Physics of Semiconductor Devices",
        "container": "Wiley", "year": "2007", "edition": "3. Auflage", "doi": "10.1002/0470068329",
        "note": "Bandlücken bei 300 K"},
    "hopcroft2010": {
        "type": "article", "authors": "Hopcroft, M. A.; Nix, W. D.; Kenny, T. W.",
        "title": "What is the Young's modulus of silicon?", "container": "Journal of Microelectromechanical Systems",
        "year": "2010", "volume": "19", "issue": "2", "pages": "229-238", "doi": "10.1109/JMEMS.2009.2039697"},
    "jain2013": {
        "type": "article", "authors": "Jain, A.; Ong, S. P.; Hautier, G.; Chen, W.; Richards, W. D.; Dacek, S.; Cholia, S.; "
                                      "Gunter, D.; Skinner, D.; Ceder, G.; Persson, K. A.",
        "title": "Commentary: The Materials Project: A materials genome approach to accelerating materials innovation",
        "container": "APL Materials", "year": "2013", "volume": "1", "pages": "011002", "doi": "10.1063/1.4812323",
        "note": "Materials Project; berechnete Daten (DFT), Lizenz CC BY 4.0"},
    "dejong2015": {
        "type": "article", "authors": "de Jong, M.; Chen, W.; Angsten, T.; Jain, A.; Notestine, R.; Gamst, A.; Sluiter, M.; "
                                      "Ande, C. K.; van der Zwaag, S.; Plata, J. J.; Toher, C.; Curtarolo, S.; Ceder, G.; "
                                      "Persson, K. A.; Asta, M.",
        "title": "Charting the complete elastic properties of inorganic crystalline compounds",
        "container": "Scientific Data", "year": "2015", "volume": "2", "pages": "150009", "doi": "10.1038/sdata.2015.9",
        "note": "elastische Konstanten der Materials Project Datenbank (Voigt-Reuss-Hill-Mittel)"},
    "daniel2006": {
        "type": "book", "authors": "Daniel, I. M.; Ishai, O.", "title": "Engineering Mechanics of Composite Materials",
        "container": "Oxford University Press", "year": "2006", "edition": "2. Auflage",
        "note": "Kennwerte unidirektionaler Schichten; Laminattheorie, Versagenskriterien"},
    "ashby": {
        "type": "book", "authors": "Ashby, M. F.", "title": "Materials Selection in Mechanical Design",
        "container": "Butterworth-Heinemann", "year": "2017", "edition": "5. Auflage",
        "note": "Werkstoffkennzahlen (Leistungsindizes)"},
    "dowling": {
        "type": "book", "authors": "Dowling, N. E.", "title": "Mechanical Behavior of Materials", "container": "Pearson",
        "year": "2013", "edition": "4. Auflage", "note": "Ermüdung, Kriechen, Verformungsgesetze"},
    "cullity": {
        "type": "book", "authors": "Cullity, B. D.; Stock, S. R.", "title": "Elements of X-Ray Diffraction",
        "container": "Pearson", "year": "2014", "edition": "3. Auflage", "note": "Kristallitgrösse (Scherrer)"},
    "treloar1975": {
        "type": "book", "authors": "Treloar, L. R. G.", "title": "The Physics of Rubber Elasticity",
        "container": "Oxford University Press", "year": "1975", "edition": "3. Auflage"},
    "avrami1939": {
        "type": "article", "authors": "Avrami, M.", "title": "Kinetics of phase change. I. General theory",
        "container": "The Journal of Chemical Physics", "year": "1939", "volume": "7", "issue": "12",
        "pages": "1103-1112", "doi": "10.1063/1.1750380"},
    "larsonmiller1952": {
        "type": "article", "authors": "Larson, F. R.; Miller, J.",
        "title": "A time-temperature relationship for rupture and creep stresses", "container": "Transactions of the ASME",
        "year": "1952", "volume": "74", "pages": "765-771", "doi": "10.1115/1.4015909"},
    "basquin1910": {
        "type": "article", "authors": "Basquin, O. H.", "title": "The exponential law of endurance tests",
        "container": "Proceedings of the American Society for Testing and Materials", "year": "1910", "volume": "10"},
    "miner1945": {
        "type": "article", "authors": "Miner, M. A.", "title": "Cumulative damage in fatigue",
        "container": "Journal of Applied Mechanics", "year": "1945", "volume": "12", "issue": "3",
        "pages": "A159-A164", "doi": "10.1115/1.4009458"},
    "weibull1951": {
        "type": "article", "authors": "Weibull, W.", "title": "A statistical distribution function of wide applicability",
        "container": "Journal of Applied Mechanics", "year": "1951", "volume": "18", "issue": "3",
        "pages": "293-297", "doi": "10.1115/1.4010337"},
    "wlf1955": {
        "type": "article", "authors": "Williams, M. L.; Landel, R. F.; Ferry, J. D.",
        "title": "The temperature dependence of relaxation mechanisms in amorphous polymers and other glass-forming "
                 "liquids", "container": "Journal of the American Chemical Society", "year": "1955", "volume": "77",
        "issue": "14", "pages": "3701-3707", "doi": "10.1021/ja01619a008"},
    "fox1956": {
        "type": "article", "authors": "Fox, T. G.",
        "title": "Influence of diluent and of copolymer composition on the glass temperature of a polymer system",
        "container": "Bulletin of the American Physical Society", "year": "1956", "volume": "1"},
    "halpin1976": {
        "type": "article", "authors": "Halpin, J. C.; Kardos, J. L.", "title": "The Halpin-Tsai equations: a review",
        "container": "Polymer Engineering and Science", "year": "1976", "volume": "16", "issue": "5",
        "pages": "344-352", "doi": "10.1002/pen.760160512"},
    "pilling1923": {
        "type": "article", "authors": "Pilling, N. B.; Bedworth, R. E.", "title": "The oxidation of metals at high temperatures",
        "container": "Journal of the Institute of Metals", "year": "1923", "volume": "29"},
    "hollomon1945": {
        "type": "article", "authors": "Hollomon, J. H.", "title": "Tensile deformation",
        "container": "Transactions of the American Institute of Mining and Metallurgical Engineers", "year": "1945",
        "volume": "162"},
    "hollomonjaffe1945": {
        "type": "article", "authors": "Hollomon, J. H.; Jaffe, L. D.", "title": "Time-temperature relations in tempering steel",
        "container": "Transactions of the American Institute of Mining and Metallurgical Engineers", "year": "1945",
        "volume": "162"},
    "andrews1965": {
        "type": "article", "authors": "Andrews, K. W.",
        "title": "Empirical formulae for the calculation of some transformation temperatures",
        "container": "Journal of the Iron and Steel Institute", "year": "1965", "volume": "203"},
    "kingery1955": {
        "type": "article", "authors": "Kingery, W. D.", "title": "Factors affecting thermal stress resistance of ceramic materials",
        "container": "Journal of the American Ceramic Society", "year": "1955", "volume": "38", "issue": "1",
        "pages": "3-15", "doi": "10.1111/j.1151-2916.1955.tb14545.x"},
    "en1011_2": {
        "type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung",
        "title": "EN 1011-2:2001 Schweissen – Empfehlungen zum Schweissen metallischer Werkstoffe – Teil 2: "
                 "Lichtbogenschweissen von ferritischen Stählen", "year": "2001",
        "note": "Kohlenstoffäquivalent CE (IIW)"},
    "astmg102": {
        "type": "standard", "authors": "ASTM International", "container": "ASTM International",
        "title": "ASTM G102-89 (2015)e1 Standard Practice for Calculation of Corrosion Rates and Related Information from "
                 "Electrochemical Measurements", "year": "2015",
        "note": "G102-89, bestätigt 2015, e1; Katalog am 2026-12-07 geprüft; gültige Ausgabe G102-23"},
    # ------------------------------------------------------------------ Chemie
    "atkins": {
        "type": "book", "authors": "Atkins, P.; de Paula, J.; Keeler, J.", "title": "Atkins' Physical Chemistry",
        "container": "Oxford University Press", "year": "2018", "edition": "11. Auflage"},
    # outlier tests (labcalc.stats)
    "grubbs1969": {
        "type": "article", "authors": "Grubbs, Frank E.", "year": "1969", "title": "Procedures for Detecting Outlying Observations in Samples",
        "container": "Technometrics", "volume": "11", "pages": "1-21", "doi": "10.1080/00401706.1969.10490657"},
    "rorabacher1991": {
        "type": "article", "authors": "Rorabacher, David B.", "year": "1991",
        "title": "Statistical Treatment for Rejection of Deviant Values: Critical Values of Dixon's Q Parameter and Related Subrange Ratios "
                 "at the 95% Confidence Level",
        "container": "Analytical Chemistry", "volume": "63", "pages": "139-146", "doi": "10.1021/ac00002a010"},
    "dean1951": {
        "type": "article", "authors": "Dean, R. B.; Dixon, W. J.", "year": "1951", "title": "Simplified Statistics for Small Numbers of Observations",
        "container": "Analytical Chemistry", "volume": "23", "pages": "636-638", "doi": "10.1021/ac60052a025"},
    "harris": {
        "type": "book", "authors": "Harris, D. C.", "title": "Quantitative Chemical Analysis",
        "container": "W. H. Freeman", "year": "2016", "edition": "9. Auflage"},
    "bard": {
        "type": "book", "authors": "Bard, A. J.; Faulkner, L. R.",
        "title": "Electrochemical Methods: Fundamentals and Applications", "container": "Wiley", "year": "2001",
        "edition": "2. Auflage"},
    "porter": {
        "type": "book", "authors": "Porter, D. A.; Easterling, K. E.; Sherif, M. Y.",
        "title": "Phase Transformations in Metals and Alloys", "container": "CRC Press", "year": "2009",
        "edition": "3. Auflage"},
    # ------------------------------------------------------------------ Stoffdaten (Sammlung und Nachschlagewerte)
    "pubchem2025": {
        "type": "article", "authors": "Kim, Sunghwan; Chen, Jie; Cheng, Tiejun; Gindulyte, Asta; He, Jia; He, Siqian; "
        "Li, Qingliang; Shoemaker, Benjamin A.; Thiessen, Paul A.; Yu, Bo; Zaslavsky, Leonid; Zhang, Jian; Bolton, Evan E.",
        "title": "PubChem 2025 update", "container": "Nucleic Acids Research", "year": "2025", "volume": "53",
        "issue": "D1", "pages": "D1516-D1525", "doi": "10.1093/nar/gkae1059",
        "note": "Strukturen, Namen, CAS-Nummern; Abruf über PUG REST am 17.11.2026"},
    "pubchem_pt": {
        "type": "article", "authors": "Kim, Sunghwan; Gindulyte, Asta; Zhang, Jian; Thiessen, Paul A.; Bolton, Evan E.",
        "title": "PubChem Periodic Table and Element pages: improving access to information on chemical elements from "
        "authoritative sources", "container": "Chemistry Teacher International", "year": "2021", "volume": "3",
        "issue": "1", "pages": "57-65", "doi": "10.1515/cti-2020-0006"},
    "wikidata": {
        "type": "article", "authors": "Vrandečić, Denny; Krötzsch, Markus", "title": "Wikidata: a free collaborative "
        "knowledgebase", "container": "Communications of the ACM", "year": "2014", "volume": "57", "issue": "10",
        "pages": "78-85", "doi": "10.1145/2629489",
        "note": "deutsche Stoffnamen (CC0), Abfrage über query.wikidata.org am 17.11.2026"},
    "iupac_pka": {"short": "IUPAC pKa-Datensatz", 
        "type": "misc", "authors": "Zheng, Jonathan W.; Lafontant-Joseph, Olivier",
        "title": "IUPAC Digitized pKa Dataset (IUPAC/Dissociation-Constants v2.4)", "container": "Zenodo",
        "year": "2026", "doi": "10.5281/zenodo.7236452", "licence": "CC BY-NC 4.0",
        "note": "Reproduced by permission of International Union of Pure and Applied Chemistry"},
    "zheng2026": {
        "type": "article", "authors": "Zheng, Jonathan W.; Lafontant-Joseph, Olivier; Green, William H.",
        "title": "Digitized dataset of aqueous acid dissociation constants", "container": "RSC Advances",
        "year": "2026", "volume": "16", "issue": "23", "pages": "21397-21412", "doi": "10.1039/D6RA02418A"},
    "perrin1965": {
        "type": "book", "authors": "Perrin, D. D.", "title": "Dissociation Constants of Organic Bases in Aqueous "
        "Solution", "container": "Butterworths (IUPAC)", "year": "1965", "note": "Supplement 1972"},
    "serjeant1979": {
        "type": "book", "authors": "Serjeant, E. P.; Dempsey, B.", "title": "Ionisation Constants of Organic Acids in "
        "Aqueous Solution", "container": "Pergamon Press (IUPAC Chemical Data Series 23)", "year": "1979"},
    "srd46": {"short": "NIST SRD 46", 
        "type": "misc", "authors": "Burgess, Donald R.", "title": "NIST SRD 46. Critically Selected Stability "
        "Constants of Metal Complexes, Version 8.0", "container": "National Institute of Standards and Technology",
        "year": "2004", "doi": "10.18434/M32154",
        "note": "nach Martell, A. E.; Smith, R. M.: Critical Stability Constants; Abruf 2026"},
    "hsdb": {"short": "HSDB 2026", 
        "type": "web", "authors": "National Library of Medicine", "title": "Hazardous Substances Data Bank (HSDB)",
        "container": "über PubChem", "year": "2026", "url": "https://pubchem.ncbi.nlm.nih.gov/source/hsdb",
        "accessed": "2026-11-17", "note": "U.S. Government Work; Primärquelle je Wert angegeben"},
    "icsc": {"short": "ICSC 2026", 
        "type": "web", "authors": "ILO; WHO", "title": "International Chemical Safety Cards (ICSC)",
        "container": "über PubChem", "year": "2026", "url": "https://www.ilo.org/dyn/icsc/showcard.home",
        "accessed": "2026-11-17", "licence": "CC BY 4.0"},
    "niosh": {"short": "NIOSH 2026", 
        "type": "web", "authors": "NIOSH", "title": "NIOSH Pocket Guide to Chemical Hazards", "container": "über PubChem",
        "year": "2026", "url": "https://www.cdc.gov/niosh/npg/", "accessed": "2026-11-17"},
    "osha": {"short": "OSHA 2026", 
        "type": "web", "authors": "OSHA", "title": "OSHA Occupational Chemical Database", "container": "über PubChem",
        "year": "2026", "url": "https://www.osha.gov/chemicaldata/", "accessed": "2026-11-17"},
    "doepac": {"short": "DOE PAC 2026", 
        "type": "web", "authors": "U.S. Department of Energy", "title": "PAC (Protective Action Criteria) Chemical "
        "Database", "container": "über PubChem", "year": "2026", "url": "https://pubchem.ncbi.nlm.nih.gov/source/"
        "PAC%20Chemical%20Database", "accessed": "2026-11-17"},
    "purplebook": {
        "type": "book", "authors": "Jones, R. G.; Kahovec, J.; Stepto, R.; Wilks, E. S.; Hess, M.; Kitayama, T.; "
        "Metanomski, W. V. (Hrsg.)", "title": "Compendium of Polymer Terminology and Nomenclature: IUPAC "
        "Recommendations 2008", "container": "RSC Publishing", "year": "2009", "isbn": "978-0-85404-491-7",
        "note": "Wiederholeinheiten der Polymere"},
    # ------------------------------------------------------------------ Thermochemie (Bildungsgrössen bei 298,15 K)
    "cox1989": {"short": "CODATA Key Values",
        "type": "book", "authors": "Cox, J. D.; Wagman, D. D.; Medvedev, V. A.",
        "title": "CODATA Key Values for Thermodynamics", "container": "Hemisphere Publishing Corp., New York", "year": "1989",
        "url": "https://www.codata.info/resources/databases/key1.html",
        "note": "ΔfH°, S°, H°(298)−H°(0) bei 298,15 K und 1 bar; Tabellenabruf 2026"},
    "wagman1982": {"short": "NBS-Tabellen 1982",
        "type": "article", "authors": "Wagman, D. D.; Evans, W. H.; Parker, V. B.; Schumm, R. H.; Halow, I.; "
        "Bailey, S. M.; Churney, K. L.; Nuttall, R. L.",
        "title": "The NBS tables of chemical thermodynamic properties. Selected values for inorganic and C1 and C2 "
        "organic substances in SI units", "container": "Journal of Physical and Chemical Reference Data",
        "year": "1982", "volume": "11", "issue": "Suppl. 2",
        "note": "Erratum: J. Phys. Chem. Ref. Data 18 (1989) 1807, doi:10.1063/1.555845"},
    "reed2020": {"short": "NBS-Tabellen (NIST digital)",
        "type": "misc", "authors": "Reed, Janiel J.",
        "title": "The NBS Tables of Chemical Thermodynamic Properties: Selected Values for Inorganic and C1 and C2 "
                 "Organic Substances in SI Units", "container": "National Institute of "
        "Standards and Technology", "year": "2020", "doi": "10.18434/M32124",
        "note": "digitalisierte Fassung von Wagman et al. 1982; offensichtliche Digitalisierungsfehler (Kommastelle, "
                "Grossschreibung der Elementsymbole) werden beim Einlesen mit der Beziehung ΔfG° = ΔfH° − TΔfS° "
                "erkannt, korrigiert und beim Wert vermerkt"},
    "burcat2005": {"short": "Burcat & Ruscic 2005",
        "type": "report", "authors": "Burcat, Alexander; Ruscic, Branko",
        "title": "Third Millennium Ideal Gas and Condensed Phase Thermochemical Database for Combustion with Updates "
        "from Active Thermochemical Tables", "container": "Argonne National Laboratory", "year": "2005",
        "doi": "10.2172/925269", "note": "Bericht ANL-05/20, TAE 960"},
    "burcat2018": {"short": "Burcat-Datenbank",
        "type": "web", "authors": "Goos, Elke; Burcat, Alexander; Ruscic, Branko",
        "title": "Extended Third Millennium Ideal Gas and Condensed Phase Thermochemical Database for Combustion with "
        "Updates from Active Thermochemical Tables", "container": "Technion / DLR", "year": "2018",
        "url": "https://burcat.technion.ac.il/", "accessed": "2026-11-17",
        "note": "NASA-7-Polynome; frei verwendbar mit Quellenangabe, kein Weiterverkauf"},
    "arrhenius1889": {"type": "article", "authors": "Arrhenius, S.",
                      "title": "Über die Reaktionsgeschwindigkeit bei der Inversion von Rohrzucker durch Säuren",
                      "container": "Zeitschrift für Physikalische Chemie", "year": "1889", "volume": "4",
                      "pages": "226-248", "doi": "10.1515/zpch-1889-0416"},
    "nistasd": {"type": "web", "authors": "Kramida, A.; Ralchenko, Yu.; Reader, J.; NIST ASD Team",
                "title": "NIST Atomic Spectra Database, Ionization Energies", "container": "National Institute of Standards and Technology",
                "year": "2024", "doi": "10.18434/T4W30F", "url": "https://physics.nist.gov/PhysRefData/ASD/ionEnergy.html",
                "accessed": "2026-11-17", "licence": "NIST data (US government work), citation requested"},
    "nistwebbook": {"type": "web", "authors": "Linstrom, P. J.; Mallard, W. G. (Hrsg.)",
                    "title": "NIST Chemistry WebBook, NIST Standard Reference Database Number 69",
                    "container": "National Institute of Standards and Technology", "year": "2025", "doi": "10.18434/T4D303",
                    "url": "https://webbook.nist.gov/chemistry/", "accessed": "2026-11-17",
                    "note": "Antoine-Parameter (Phasenumwandlungsdaten) mit den dort genannten Originalquellen"},
    "shannon1976": {"type": "article", "authors": "Shannon, R. D.",
                    "title": "Revised effective ionic radii and systematic studies of interatomic distances in halides and chalcogenides",
                    "container": "Acta Crystallographica Section A", "year": "1976", "volume": "32", "issue": "5",
                    "pages": "751-767", "doi": "10.1107/S0567739476001551"},
    "baes1976": {"type": "book", "authors": "Baes, C. F.; Mesmer, R. E.", "title": "The Hydrolysis of Cations",
                 "container": "Wiley", "year": "1976"},
    "davies1962": {"type": "book", "authors": "Davies, C. W.", "title": "Ion Association", "container": "Butterworths",
                   "year": "1962"},
    "kielland1937": {"type": "article", "authors": "Kielland, J.",
                     "title": "Individual Activity Coefficients of Ions in Aqueous Solutions",
                     "container": "Journal of the American Chemical Society", "year": "1937", "volume": "59",
                     "pages": "1675-1678", "doi": "10.1021/ja01288a032"},
    "malmberg1956": {"type": "article", "authors": "Malmberg, C. G.; Maryott, A. A.",
                     "title": "Dielectric Constant of Water from 0 to 100 C",
                     "container": "Journal of Research of the National Bureau of Standards", "year": "1956",
                     "volume": "56", "pages": "1-8", "doi": "10.6028/jres.056.001"},
    "turns2012": {"type": "book", "authors": "Turns, S. R.",
                  "title": "An Introduction to Combustion: Concepts and Applications", "container": "McGraw-Hill",
                  "year": "2012", "edition": "3. Auflage"},
    "eyring1935": {"type": "article", "authors": "Eyring, H.", "title": "The Activated Complex in Chemical Reactions",
                   "container": "The Journal of Chemical Physics", "year": "1935", "volume": "3", "pages": "107-115",
                   "doi": "10.1063/1.1749604"},
    "chase1998": {"short": "NIST-JANAF (Chase 1998)",
        "type": "book", "authors": "Chase, Malcolm W., Jr.",
        "title": "NIST-JANAF Thermochemical Tables, Fourth Edition",
        "container": "Journal of Physical and Chemical Reference Data, Monograph 9", "year": "1998",
        "doi": "10.18434/T42S31", "url": "https://janaf.nist.gov/",
        "note": "einzelne Tabellenwerte als Vergleich in den Tests (log Kf, ΔfG°(T)); die Tabellen selbst sind nicht enthalten"},
    "mcbride2002": {"short": "McBride et al. 2002",
        "type": "report", "authors": "McBride, Bonnie J.; Zehe, Michael J.; Gordon, Sanford",
        "title": "NASA Glenn Coefficients for Calculating Thermodynamic Properties of Individual Species",
        "container": "NASA Glenn Research Center, NASA/TP-2002-211556", "year": "2002",
        "url": "https://ntrs.nasa.gov/citations/20020085330",
        "note": "Form der NASA-7-Polynome: Cp/R, H/RT, S/R"},
    "atct2004": {"short": "Ruscic et al. 2004 (ATcT)",
        "type": "article", "authors": "Ruscic, Branko; Pinzon, Reinhardt E.; Morton, Melita L.; von Laszevski, Gregor; "
        "Bittner, Sandra J.; Nijsure, Sandeep G.; Amin, Kaizar A.; Minkoff, Michael; Wagner, Albert F.",
        "title": "Introduction to Active Thermochemical Tables: Several \"Key\" Enthalpies of Formation Revisited",
        "container": "The Journal of Physical Chemistry A", "year": "2004", "volume": "108", "issue": "45",
        "pages": "9979-9997", "doi": "10.1021/jp047912y"},
    "bandura2006": {
        "type": "article", "authors": "Bandura, Andrei V.; Lvov, Serguei N.", "title": "The Ionization Constant of Water "
        "over Wide Ranges of Temperature and Density", "container": "Journal of Physical and Chemical Reference Data",
        "year": "2006", "volume": "35", "issue": "1", "pages": "15-30", "doi": "10.1063/1.1928231",
        "note": "pKw = 13,995 bei 25 °C und 0,1 MPa"},
    "good1966": {
        "type": "article", "authors": "Good, Norman E.; Winget, G. Douglas; Winter, Wilhelmina; Connolly, Thomas N.; "
        "Izawa, Seikichi; Singh, Raizada M. M.", "title": "Hydrogen Ion Buffers for Biological Research",
        "container": "Biochemistry", "year": "1966", "volume": "5", "issue": "2", "pages": "467-477",
        "doi": "10.1021/bi00866a011", "note": "Good-Puffer (MES, PIPES, HEPES, Tricin, Bicin u. a.)"},
    "trost1991": {
        "type": "article", "authors": "Trost, Barry M.", "title": "The atom economy – a search for synthetic efficiency",
        "container": "Science", "year": "1991", "volume": "254", "issue": "5037", "pages": "1471-1477",
        "doi": "10.1126/science.1962206", "note": "Atomökonomie"},
    "press2007": {
        "type": "book", "authors": "Press, W. H.; Teukolsky, S. A.; Vetterling, W. T.; Flannery, B. P.",
        "title": "Numerical Recipes: The Art of Scientific Computing", "container": "Cambridge University Press",
        "year": "2007", "edition": "3. Auflage",
        "note": "Kettenbruch der unvollständigen Betafunktion (Student-t-Quantile); numerisches Differenzieren"},
    "sheldon2007": {
        "type": "article", "authors": "Sheldon, Roger A.", "title": "The E Factor: fifteen years on",
        "container": "Green Chemistry", "year": "2007", "volume": "9", "issue": "12", "pages": "1273-1283",
        "doi": "10.1039/b713736m", "note": "E-Faktor = Abfallmasse / Produktmasse"},
    "constable2002": {
        "type": "article", "authors": "Constable, David J. C.; Curzons, Alan D.; Cunningham, Virginia L.",
        "title": "Metrics to 'green' chemistry -- which are the best?", "container": "Green Chemistry", "year": "2002",
        "volume": "4", "issue": "6", "pages": "521-527", "doi": "10.1039/b206169b",
        "note": "Reaktionsmasseneffizienz RME"},
    "jimenez2011": {
        "type": "article", "authors": "Jimenez-Gonzalez, Concepción; Ponder, Celia S.; Broxterman, Quirinus B.; "
        "Manley, Julie B.", "title": "Using the Right Green Yardstick: Why Process Mass Intensity Is Used in the "
        "Pharmaceutical Industry To Drive More Sustainable Processes", "container": "Organic Process Research & "
        "Development", "year": "2011", "volume": "15", "issue": "4", "pages": "912-917", "doi": "10.1021/op200097d",
        "note": "Prozessmassenintensität PMI"},
    "kell1975": {
        "type": "article", "authors": "Kell, George S.", "title": "Density, Thermal Expansivity, and Compressibility of "
        "Liquid Water from 0° to 150 °C: Correlations and Tables for Atmospheric Pressure and Saturation Reviewed and "
        "Expressed on 1968 Temperature Scale", "container": "Journal of Chemical and Engineering Data", "year": "1975",
        "volume": "20", "issue": "1", "pages": "97-105", "doi": "10.1021/je60064a005",
        "note": "Dichte von Wasser bei 1 atm (für pKw(T) nach Bandura & Lvov)"},
    # ------------------------------------------------------------------ Moleküldesigner (Namen und Schätzungen)
    "favre2014": {"short": "IUPAC 2013 (Favre & Powell)",
        "type": "book", "authors": "Favre, Henri A.; Powell, Warren H.",
        "title": "Nomenclature of Organic Chemistry: IUPAC Recommendations and Preferred Names 2013",
        "container": "Royal Society of Chemistry", "year": "2014", "doi": "10.1039/9781849733069",
        "note": "Substitutionsnomenklatur, Wahl der Stammverbindung P-44, Bezifferung P-31.1.4, Lokanten P-14"},
    "joback1987": {"short": "Joback & Reid 1987",
        "type": "article", "authors": "Joback, K. G.; Reid, R. C.",
        "title": "Estimation of pure-component properties from group-contributions",
        "container": "Chemical Engineering Communications", "year": "1987", "volume": "57", "issue": "1-6",
        "pages": "233-243", "doi": "10.1080/00986448708960487"},
    "joback_wiki": {"short": "Joback-Tabelle (Wikipedia)",
        "type": "web", "authors": "Wikipedia contributors", "title": "Joback method",
        "container": "Wikipedia, The Free Encyclopedia", "year": "2026",
        "url": "https://en.wikipedia.org/wiki/Joback_method", "accessed": "2026-11-17", "licence": "CC BY-SA 4.0",
        "note": "Gruppenbeiträge nach Joback & Reid 1987 in tabellarischer Wiedergabe; geprüft am Beispiel Aceton"},
    "domalski1993": {"short": "Domalski & Hearing 1993",
        "type": "article", "authors": "Domalski, Eugene S.; Hearing, Elizabeth D.",
        "title": "Estimation of the Thermodynamic Properties of C-H-N-O-S-Halogen Compounds at 298.15 K",
        "container": "Journal of Physical and Chemical Reference Data", "year": "1993", "volume": "22", "issue": "4",
        "pages": "805-1159", "doi": "10.1063/1.555927", "url": "https://srd.nist.gov/jpcrdreprint/1.555927.pdf",
        "accessed": "2026-11-17",
        "note": "Benson-Gruppenwerte Gasphase (Table 2, S. 816-819), je Gruppe an einer Beispielverbindung der "
                "Tables 4-21 nachgerechnet"},
    "benson1969": {"short": "Benson et al. 1969",
        "type": "article", "authors": "Benson, Sidney W.; Cruickshank, F. R.; Golden, D. M.; Haugen, Gilbert R.; "
        "O'Neal, H. E.; Rodgers, A. S.; Shaw, Robert; Walsh, R.",
        "title": "Additivity rules for the estimation of thermochemical properties", "container": "Chemical Reviews",
        "year": "1969", "volume": "69", "issue": "3", "pages": "279-324", "doi": "10.1021/cr60259a002",
        "note": "Gruppenadditivitätsverfahren (Begründung); Zahlenwerte stammen aus Domalski & Hearing 1993"},
    "ertl2000": {"short": "Ertl et al. 2000 (TPSA)",
        "type": "article", "authors": "Ertl, Peter; Rohde, Bernhard; Selzer, Paul",
        "title": "Fast calculation of molecular polar surface area as a sum of fragment-based contributions and its "
        "application to the prediction of drug transport properties", "container": "Journal of Medicinal Chemistry",
        "year": "2000", "volume": "43", "issue": "20", "pages": "3714-3717", "doi": "10.1021/jm000942e"},
    "sander2015": {"short": "Sander et al. 2015 (DataWarrior)",
        "type": "article", "authors": "Sander, Thomas; Freyss, Joel; von Korff, Modest; Rufener, Christian",
        "title": "DataWarrior: An Open-Source Program For Chemistry Aware Data Visualization And Analysis",
        "container": "Journal of Chemical Information and Modeling", "year": "2015", "volume": "55", "issue": "2",
        "pages": "460-473", "doi": "10.1021/ci500588j",
        "note": "Inkrementverfahren für clogP und logS, wie in OpenChemLib umgesetzt"},
    "clayden2012": {
        "type": "book", "authors": "Clayden, J.; Greeves, N.; Warren, S.", "title": "Organic Chemistry",
        "container": "Oxford University Press", "year": "2012", "edition": "2. Auflage"},
    # ------------------------------------------------------------------ Redox, Säure–Base (Phase 5)
    "karen2016": {"short": "Karen et al. 2016 (IUPAC)",
        "type": "article", "authors": "Karen, Pavel; McArdle, Patrick; Takats, Josef",
        "title": "Comprehensive definition of oxidation state (IUPAC Recommendations 2016)",
        "container": "Pure and Applied Chemistry", "year": "2016", "volume": "88", "issue": "8", "pages": "831-839",
        "doi": "10.1515/pac-2015-1204",
        "note": "Ionenzerlegung: Bindungselektronen gehen an den elektronegativeren Partner"},
    "redbook2005": {"short": "IUPAC Red Book 2005",
        "type": "book", "authors": "Connelly, N. G.; Damhus, T.; Hartshorn, R. M.; Hutton, A. T.",
        "title": "Nomenclature of Inorganic Chemistry – IUPAC Recommendations 2005", "container": "RSC Publishing",
        "year": "2005", "note": "Hrsg.; Oxidationszahl"},
    # ------------------------------------------------------------------ Werkstoffbezeichnungen (designation.py)
    "en-573-1": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2004",
        "title": "EN 573-1:2004 Aluminium und Aluminiumlegierungen – Chemische Zusammensetzung und Form von Halbzeug – "
                 "Teil 1: Numerisches Bezeichnungssystem", "note": "Angaben nicht am Original geprüft"},
    "en-573-2": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "1994",
        "title": "EN 573-2:1994 Aluminium und Aluminiumlegierungen – Chemische Zusammensetzung und Form von Halbzeug – "
                 "Teil 2: Bezeichnungssystem mit chemischen Symbolen", "note": "Angaben nicht am Original geprüft"},
    "en-573-3": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2019",
        "title": "EN 573-3:2019 Aluminium und Aluminiumlegierungen – Chemische Zusammensetzung und Form von Halbzeug – "
                 "Teil 3: Chemische Zusammensetzung und Erzeugnisformen", "note": "Angaben nicht am Original geprüft"},
    "en-515": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2017",
        "title": "EN 515:2017 Aluminium und Aluminiumlegierungen – Halbzeug – Bezeichnungen der Werkstoffzustände",
        "note": "Angaben nicht am Original geprüft"},
    "en-1780-1": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2002",
        "title": "EN 1780-1:2002 Aluminium und Aluminiumlegierungen – Bezeichnung von legiertem Aluminium in Masseln, "
                 "Vorlegierungen und Gussstücken – Teil 1: Numerisches Bezeichnungssystem",
        "note": "Angaben nicht am Original geprüft"},
    "en-10027-1": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2016",
        "title": "EN 10027-1:2016 Bezeichnungssysteme für Stähle – Teil 1: Kurznamen", "note": "Angaben nicht am Original geprüft"},
    "en-10027-2": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2015",
        "title": "EN 10027-2:2015 Bezeichnungssysteme für Stähle – Teil 2: Nummernsystem", "note": "Angaben nicht am Original geprüft"},
    "en-10025-2": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2019",
        "title": "EN 10025-2:2019 Warmgewalzte Erzeugnisse aus Baustählen – Teil 2: Technische Lieferbedingungen für "
                 "unlegierte Baustähle", "note": "Angaben nicht am Original geprüft"},
    "en-10130": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2006",
        "title": "EN 10130:2006 Kaltgewalzte Flacherzeugnisse aus weichen Stählen zum Kaltumformen – Technische "
                 "Lieferbedingungen", "note": "Angaben nicht am Original geprüft"},
    "en-10083-2": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2006",
        "title": "EN 10083-2:2006 Vergütungsstähle – Teil 2: Technische Lieferbedingungen für unlegierte Stähle",
        "note": "Angaben nicht am Original geprüft"},
    "en-10083-3": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2006",
        "title": "EN 10083-3:2006 Vergütungsstähle – Teil 3: Technische Lieferbedingungen für legierte Stähle",
        "note": "Angaben nicht am Original geprüft"},
    "en-10088-1": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2014",
        "title": "EN 10088-1:2014 Nichtrostende Stähle – Teil 1: Verzeichnis der nichtrostenden Stähle",
        "note": "Angaben nicht am Original geprüft"},
    "en-1560": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2011",
        "title": "EN 1560:2011 Gießereiwesen – Bezeichnungssystem für Gusseisen – Werkstoffkurzzeichen und Werkstoffnummern",
        "note": "Angaben nicht am Original geprüft"},
    "iso-1190-1": {"type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "year": "1982", "title": "ISO 1190-1:1982 Copper and copper alloys – Code of designation – Part 1: Designation of materials",
        "note": "Angaben nicht am Original geprüft"},
    "en-1412": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2016",
        "title": "EN 1412:2016 Kupfer und Kupferlegierungen – Europäisches Werkstoffnummernsystem",
        "note": "Angaben nicht am Original geprüft"},
    "en-1173": {"type": "standard", "authors": "CEN", "container": "Europäisches Komitee für Normung", "year": "2008",
        "title": "EN 1173:2008 Kupfer und Kupferlegierungen – Zustandsbezeichnungen", "note": "Angaben nicht am Original geprüft"},
    "astm-b265": {"type": "standard", "authors": "ASTM", "container": "ASTM International", "year": "2020",
        "title": "ASTM B265 Standard Specification for Titanium and Titanium Alloy Strip, Sheet, and Plate",
        "note": "Angaben nicht am Original geprüft"},
    "astm-b348": {"type": "standard", "authors": "ASTM", "container": "ASTM International", "year": "2021",
        "title": "ASTM B348 Standard Specification for Titanium and Titanium Alloy Bars and Billets",
        "note": "Angaben nicht am Original geprüft"},
    "astm-b275": {"type": "standard", "authors": "ASTM", "container": "ASTM International", "year": "2021",
        "title": "ASTM B275 Standard Practice for Codification of Certain Nonferrous Metals and Alloys, Cast and Wrought",
        "note": "Angaben nicht am Original geprüft"},
    "astm-b296": {"type": "standard", "authors": "ASTM", "container": "ASTM International", "year": "2020",
        "title": "ASTM B296 Standard Practice for Temper Designations of Magnesium Alloys, Cast and Wrought",
        "note": "Angaben nicht am Original geprüft"},
    "astm-b90": {"type": "standard", "authors": "ASTM", "container": "ASTM International", "year": "2021",
        "title": "ASTM B90/B90M Standard Specification for Magnesium-Alloy Sheet and Plate",
        "note": "Angaben nicht am Original geprüft"},
    "astm-e527": {"type": "standard", "authors": "ASTM", "container": "ASTM International", "year": "2016",
        "title": "ASTM E527 Standard Practice for Numbering Metals and Alloys in the Unified Numbering System (UNS)",
        "note": "Angaben nicht am Original geprüft"},
    "astm-b162": {"type": "standard", "authors": "ASTM", "container": "ASTM International", "year": "2019",
        "title": "ASTM B162 Standard Specification for Nickel Plate, Sheet, and Strip", "note": "Angaben nicht am Original geprüft"},
    "astm-b443": {"type": "standard", "authors": "ASTM", "container": "ASTM International", "year": "2019",
        "title": "ASTM B443 Standard Specification for Nickel-Chromium-Molybdenum-Columbium Alloy (UNS N06625) and "
                 "Nickel-Chromium-Molybdenum-Silicon Alloy (UNS N06219) Plate, Sheet, and Strip",
        "note": "Angaben nicht am Original geprüft"},
    "astm-b637": {"type": "standard", "authors": "ASTM", "container": "ASTM International", "year": "2018",
        "title": "ASTM B637 Standard Specification for Precipitation-Hardening and Cold Worked Nickel Alloy Bars, Forgings, "
                 "and Forging Stock for Moderate or High Temperature Service", "note": "Angaben nicht am Original geprüft"},
    "sae-j403": {"type": "standard", "authors": "SAE", "container": "SAE International", "year": "2014",
        "title": "SAE J403 Chemical Compositions of SAE Carbon Steels", "note": "Angaben nicht am Original geprüft"},
    "sae-j404": {"type": "standard", "authors": "SAE", "container": "SAE International", "year": "2009",
        "title": "SAE J404 Chemical Compositions of SAE Alloy Steels", "note": "Angaben nicht am Original geprüft"},
    "sae-j405": {"type": "standard", "authors": "SAE", "container": "SAE International", "year": "2018",
        "title": "SAE J405 Chemical Compositions of SAE Wrought Stainless Steels", "note": "Angaben nicht am Original geprüft"},
    "iso-1043-1": {"type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "year": "2011", "title": "ISO 1043-1:2011 Plastics – Symbols and abbreviated terms – Part 1: Basic polymers and "
                                 "their special characteristics", "note": "Angaben nicht am Original geprüft"},
    "iso-1043-2": {"type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "year": "2011", "title": "ISO 1043-2:2011 Plastics – Symbols and abbreviated terms – Part 2: Fillers and "
                                 "reinforcing materials", "note": "Angaben nicht am Original geprüft"},
    "iso-1629": {"type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "year": "2013", "title": "ISO 1629:2013 Rubber and latices – Nomenclature", "note": "Angaben nicht am Original geprüft"},
    "iso-18064": {"type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "year": "2014", "title": "ISO 18064:2014 Thermoplastic elastomers – Nomenclature and abbreviated terms",
        "note": "Angaben nicht am Original geprüft"},
    "iso-868": {"type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "year": "2003", "title": "ISO 868:2003 Plastics and ebonite – Determination of indentation hardness by means of a "
                                 "durometer (Shore hardness)", "note": "Angaben nicht am Original geprüft"},
    "iso-291": {"type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "year": "2008", "title": "ISO 291:2008 Plastics – Standard atmospheres for conditioning and testing",
        "note": "Angaben nicht am Original geprüft"},
    "iso-1110": {"type": "standard", "authors": "ISO", "container": "International Organization for Standardization",
        "year": "2019", "title": "ISO 1110:2019 Plastics – Polyamides – Accelerated conditioning of test specimens",
        "note": "Angaben nicht am Original geprüft"},
    "din-17007-4": {"type": "standard", "authors": "DIN", "container": "Deutsches Institut für Normung", "year": "2012",
        "title": "DIN 17007-4:2012 Werkstoffnummern – Teil 4: Systematik der Hauptgruppen 2 und 3: Nichteisenmetalle",
        "note": "Angaben nicht am Original geprüft"},
    "din-17740": {"type": "standard", "authors": "DIN", "container": "Deutsches Institut für Normung", "year": "2002",
        "title": "DIN 17740:2002 Nickel in Halbzeug – Zusammensetzung", "note": "Angaben nicht am Original geprüft"},
    "din-17742": {"type": "standard", "authors": "DIN", "container": "Deutsches Institut für Normung", "year": "2002",
        "title": "DIN 17742:2002 Nickel-Knetlegierungen mit Chrom – Zusammensetzung", "note": "Angaben nicht am Original geprüft"},
    "din-17100": {"type": "standard", "authors": "DIN", "container": "Deutsches Institut für Normung", "year": "1980",
        "title": "DIN 17100:1980 Allgemeine Baustähle – Gütenorm (zurückgezogen)", "note": "Angaben nicht am Original geprüft"},
    "din-1623-1": {"type": "standard", "authors": "DIN", "container": "Deutsches Institut für Normung", "year": "1983",
        "title": "DIN 1623-1:1983 Flacherzeugnisse aus Stahl; Kaltgewalztes Band und Blech; Technische Lieferbedingungen; "
                 "Weiche unlegierte Stähle zum Kaltumformen (zurückgezogen)", "note": "Angaben nicht am Original geprüft"},
    "din-17200": {"type": "standard", "authors": "DIN", "container": "Deutsches Institut für Normung", "year": "1987",
        "title": "DIN 17200:1987 Vergütungsstähle – Technische Lieferbedingungen (zurückgezogen)",
        "note": "Angaben nicht am Original geprüft"},
    "din-1691": {"type": "standard", "authors": "DIN", "container": "Deutsches Institut für Normung", "year": "1985",
        "title": "DIN 1691:1985 Gusseisen mit Lamellengraphit (Grauguss) – Eigenschaften (zurückgezogen)",
        "note": "Angaben nicht am Original geprüft"},
    "din-1693-1": {"type": "standard", "authors": "DIN", "container": "Deutsches Institut für Normung", "year": "1973",
        "title": "DIN 1693-1:1973 Gusseisen mit Kugelgraphit – Werkstoffsorten, unlegiert und niedriglegiert (zurückgezogen)",
        "note": "Angaben nicht am Original geprüft"},
    "din-17660": {"type": "standard", "authors": "DIN", "container": "Deutsches Institut für Normung", "year": "1983",
        "title": "DIN 17660:1983 Kupfer-Knetlegierungen – Kupfer-Zink-Legierungen (Messing, Sondermessing) – Zusammensetzung "
                 "(zurückgezogen)", "note": "Angaben nicht am Original geprüft"},
    # ------------------------------------------------------------------ Elektrochemie (EC-3, EC-6)
    "bratsch1989": {
        "type": "article", "authors": "Bratsch, S. G.",
        "title": "Standard electrode potentials and temperature coefficients in water at 298.15 K",
        "container": "Journal of Physical and Chemical Reference Data", "year": "1989", "volume": "18", "issue": "1",
        "pages": "1-21", "doi": "10.1063/1.555839", "note": "Tabelle 1, E° und isotherme dE°/dT; am NIST-Nachdruck geprüft"},
    "vanysek_crc": {
        "type": "book", "authors": "Vanýsek, P.", "title": "Electrochemical Series",
        "container": "CRC Handbook of Chemistry and Physics, 81. Auflage, D. R. Lide (Hrsg.), CRC Press, Boca Raton",
        "year": "2000", "note": "Tabelle 1; nur für Paare ohne Eintrag bei Bratsch; an einer Abschrift geprüft, nicht am gedruckten Band"},
    "kawashima2023": {
        "type": "article", "authors": "Kawashima, K.; Márquez, R. A.; Son, Y. J.; Guo, C.; Vaidyula, R. R.; Smith, L. A.; "
        "Chukwuneke, C. E.; Mullins, C. B.", "title": "Accurate potentials of Hg/HgO electrodes: practical parameters "
        "for reporting alkaline water electrolysis overpotentials", "container": "ACS Catalysis", "year": "2023", "volume": "13",
        "issue": "3", "pages": "1893-1898", "doi": "10.1021/acscatal.2c05655",
        "note": "Tabelle 1 und Gl. 1, 6; Angaben an Crossref geprüft"},
    "metrohm_anec002": {
        "type": "misc", "authors": "Metrohm Autolab", "title": "Application Note AN-EC-002: Reference electrodes and their usage",
        "container": "Metrohm AG, Herisau", "year": "2018", "url": "https://www.metrohm.com/content/dam/metrohm/shared/documents/application-notes/an-e/AN-EC-002.pdf"},
    "sawyer1995": {
        "type": "book", "authors": "Sawyer, D. T.; Sobkowiak, A.; Roberts, J. L., Jr.", "title": "Electrochemistry for Chemists",
        "container": "Wiley, New York", "year": "1995", "edition": "2. Auflage", "isbn": "0-471-59468-7",
        "note": "S. 192; Katalog am 2026-12-07 geprüft (Library of Congress); Potentiale an frei zugänglichen Tabellen verglichen, "
                "Buch nicht eingesehen"},
    "horiba_ref": {
        "type": "misc", "authors": "HORIBA", "title": "Electrical potential of Reference Electrode (Tabelle 10-40 °C)",
        "container": "HORIBA Ltd.", "year": "2024",
        "url": "https://www.horiba.com/aut/water-quality/support/electrochemistry/the-basis-of-ph/electrical-potential-of-reference-electrode/",
        "note": "Temperaturgang der Ag|AgCl- und Kalomelelektroden"},
    "pavlishchuk2000": {
        "type": "article", "authors": "Pavlishchuk, V. V.; Addison, A. W.",
        "title": "Conversion constants for redox potentials measured versus different reference electrodes in acetonitrile "
                 "solutions at 25 °C", "container": "Inorganica Chimica Acta", "year": "2000", "volume": "298", "issue": "1",
        "pages": "97-102", "doi": "10.1016/S0020-1693(99)00407-7",
        "note": "nicht eingesehen; Wert über Sekundärquelle; Berichtigung Inorg. Chim. Acta 578 (2025) 122468 betrifft nur den Leitelektrolyten"},
    "peukert1897": {
        "type": "article", "authors": "Peukert, W.",
        "title": "Über die Abhängigkeit der Kapazität von der Entladestromstärke bei Bleiakkumulatoren",
        "container": "Elektrotechnische Zeitschrift 18, 287–288", "year": "1897"},
    "crc_ionic": {
        "type": "book", "authors": "Vanýsek, P.", "title": "Ionic Conductivity and Diffusion at Infinite Dilution",
        "container": "CRC Handbook of Chemistry and Physics, CRC Press", "year": "2000",
        "note": "Grenzleitfähigkeiten λ° der Ionen bei 25 °C (je Äquivalent); Werte wie verbreitet zitiert, am gedruckten Band nicht geprüft"},
    # the same records as Werkstoffe (werk/refs.py): the OCP mode of Elektrochemie cites them through labechem (0.9.24)
    "astmg59": {
        "type": "standard", "authors": "ASTM International",
        "title": "ASTM G59-97 (2020) Standard Test Method for Conducting Potentiodynamic Polarization Resistance "
                 "Measurements", "container": "ASTM International", "year": "2020", "note": "Katalog am 2026-12-07 geprüft (ASTM-Katalog), gültige Ausgabe G59-23; R_p als Steigung bei i = 0, Abtastung ±30 mV um E_corr mit 0,6 V/h und Ruhepotential nach 5 und 55 min an frei zugänglichen Wiedergaben verglichen"},
    "iso17475": {
        "type": "standard", "authors": "ISO", "container": "International Organization for Standardization", "year": "2005",
        "title": "ISO 17475:2005 Corrosion of metals and alloys – Electrochemical test methods – Guidelines for conducting "
                 "potentiostatic and potentiodynamic polarization measurements", "note": "Katalog am 2026-12-07 geprüft (ISO-Katalog, bestätigt 2025, Korrektur 1:2006); Begriff Durchbruchpotential (Abschnitt 3.2) an der Leseprobe gesehen"},
    "orazem2008": {
        "type": "book", "authors": "Orazem, M. E.; Tribollet, B.", "title": "Electrochemical Impedance Spectroscopy",
        "container": "Wiley", "year": "2008", "note": "Impedanz der Elemente R, C, L, CPE und Warburg; Anpassung mit Gewichtung"},
    "hsu2001": {
        "type": "article", "authors": "Hsu, C. H.; Mansfeld, F.",
        "title": "Technical Note: Concerning the Conversion of the Constant Phase Element Parameter Y0 into a Capacitance",
        "container": "Corrosion", "year": "2001", "volume": "57", "pages": "747-748",
        "note": "C = Q^(1/α)·R^((1−α)/α) für ein CPE parallel zu R"},
    "nitta2015": {
        "type": "article", "authors": "Nitta, N.; Wu, F.; Lee, J. T.; Yushin, G.",
        "title": "Li-ion battery materials: present and future", "container": "Materials Today", "year": "2015",
        "volume": "18", "pages": "252-264", "doi": "10.1016/j.mattod.2014.10.040",
        "note": "Elektrodenmaterialien: Potential gegen Li/Li⁺, theoretische und praktische Kapazität, Dichte der Anoden; Werte wie verbreitet zitiert, an der Tabelle des Artikels nicht geprüft"},
    "astmd1125": {
        "type": "standard", "authors": "ASTM", "container": "ASTM International",
        "title": "ASTM D1125 Standard Test Methods for Electrical Conductivity and Resistivity of Water", "year": "2014",
        "note": "Leitfähigkeit der KCl-Kalibrierlösungen bei 25 °C; Werte wie verbreitet zitiert, Norm nicht eingesehen"},
    "buck1994": {
        "type": "article", "authors": "Buck, R. P.; Lindner, E.",
        "title": "Recommendations for nomenclature of ion-selective electrodes (IUPAC Recommendations 1994)",
        "container": "Pure and Applied Chemistry", "year": "1994", "volume": "66", "pages": "2527-2536",
        "doi": "10.1351/pac199466122527", "note": "Steilheit, Nachweisgrenze, Standardaddition; nur Begriffe und Formeln"},
    "gran1952": {
        "type": "article", "authors": "Gran, G.",
        "title": "Determination of the equivalence point in potentiometric titrations. Part II",
        "container": "The Analyst", "year": "1952", "volume": "77", "pages": "661-671", "doi": "10.1039/AN9527700661",
        "note": "Gran-Funktion (V₀ + V)·10^(E/S); nur das Verfahren"},
    "pourbaix1974": {
        "type": "book", "authors": "Pourbaix, M.",
        "title": "Atlas of Electrochemical Equilibria in Aqueous Solutions", "container": "NACE, Houston; CEBELCOR, Brüssel",
        "year": "1974", "edition": "2. engl. Auflage, übers. J. A. Franklin", "pages": "644", "isbn": "0-915567-98-9 (Nachdruck)",
        "note": "Verfahren und Spezieswahl der Potential-pH-Diagramme; Konvention 10⁻⁶ mol/L für Korrosion; die Zahlen "
                "rechnet FolioLab aus ΔfG° (CODATA, NBS 1982) selbst"},
    "astmg1": {
        "type": "standard", "authors": "ASTM International", "container": "ASTM International",
        "title": "ASTM G1-90 (1999)e1 Standard Practice for Preparing, Cleaning, and Evaluating Corrosion Test Specimens",
        "year": "1999",
        "note": "Abschnitte 7.1.2 und 8.1 an einer Abschrift geprüft; Katalog am 2026-12-07 geprüft, gültige Ausgabe G1-25 nicht eingesehen"},
    "dnvrpb401": {
        "type": "standard", "authors": "DNV", "container": "Det Norske Veritas, Høvik",
        "title": "DNV-RP-B401 Cathodic Protection Design", "year": "2010",
        "url": "https://rules.dnv.com/docs/pdf/dnvpm/codes/docs/2010-10/Rp-B401.pdf",
        "note": "Ausgabe Oktober 2010, Tabellen 10-1, 10-2, 10-4, 10-6, 10-8, Gl. 1 und 2; Ausgabe 2021 nummeriert die Tabellen neu"},
    "kim1995": {
        "type": "article", "authors": "Kim, J.; Lee, S.-M.; Srinivasan, S.; Chamberlin, C. E.",
        "title": "Modeling of proton exchange membrane fuel cell performance with an empirical equation",
        "container": "Journal of the Electrochemical Society 142, 2670–2674", "year": "1995", "doi": "10.1149/1.2050072",
        "note": "Gleichung E = E0 − b log i − R i − m exp(n i); Angaben nicht am Original geprüft"},
    "larminie2003": {
        "type": "book", "authors": "Larminie, J.; Dicks, A.", "title": "Fuel Cell Systems Explained",
        "container": "Wiley, Chichester", "year": "2003", "edition": "2. Auflage",
        "note": "Verlustarten der Polarisationskurve, Spannungswirkungsgrad gegen den Brennwert; Angaben nicht am Original geprüft"},
}


def ref(key: str, note: str = "") -> dict:
    """Kopie eines Quellendatensatzes; ``note`` (z. B. Kapitelthema) wird angehängt."""
    r = dict(REFS[key])
    if note:
        r["note"] = (r["note"] + "; " if r.get("note") else "") + note
    return r


# Herkunft jeder Konstante in units.CONSTANTS: (Quelle, exakt?, Hinweis)
CONSTANT_SOURCES: dict[str, tuple[str, bool, str]] = {
    "pi": ("bronstein", True, "mathematische Konstante"),
    "e": ("bronstein", True, "mathematische Konstante"),
    "g0": ("codata2022", True, "Normfallbeschleunigung, festgelegter Wert (3. CGPM 1901)"),
    "c0": ("si2019", True, "definierende Konstante"),
    "hP": ("si2019", True, "definierende Konstante"),
    "hbar": ("codata2022", True, "ħ = h/(2π), exakt; in voller Doppelgenauigkeit berechnet"),
    "kB": ("si2019", True, "definierende Konstante"),
    "NA": ("si2019", True, "definierende Konstante"),
    "Rgas": ("codata2022", True, "R = N_A·k, exakt; in voller Doppelgenauigkeit berechnet"),
    "G_grav": ("codata2022", False, "relative Standardunsicherheit 2,2·10⁻⁵"),
    "eps0": ("codata2022", False, "Messwert, Unsicherheit 0,0000000014·10⁻¹²"),
    "mu0": ("codata2022", False, "Messwert, Unsicherheit 0,00000000020·10⁻⁶"),
    "q_e": ("si2019", True, "definierende Konstante"),
    "m_e": ("codata2022", False, "Unsicherheit 0,0000000028·10⁻³¹ kg"),
    "m_p": ("codata2022", False, "Unsicherheit 0,00000000052·10⁻²⁷ kg"),
    "m_n": ("codata2022", False, "Unsicherheit 0,00000000085·10⁻²⁷ kg"),
    "m_u": ("codata2022", False, "atomare Masseneinheit, Unsicherheit 0,00000000052·10⁻²⁷ kg"),
    "sigma_SB": ("codata2022", True, "σ = 2π⁵k⁴/(15h³c²), exakt; in voller Doppelgenauigkeit berechnet"),
    "F_c": ("codata2022", True, "F = N_A·e, exakt; in voller Doppelgenauigkeit berechnet"),
    "T0": ("si2019", True, "Celsius-Temperatur t = T − 273,15 K"),
    "p_n": ("codata2022", True, "Standardatmosphäre, festgelegter Wert"),
    "p_std": ("greenbook", True, "Standarddruck p° = 1 bar (IUPAC)"),
    "c_std": ("greenbook", True, "Standardkonzentration c° = 1 mol/dm³"),
    "b_std": ("greenbook", True, "Standardmolalität b° = 1 mol/kg"),
    "MPa1": ("si2019", True, "1 MPa = 1 N/mm², Einheitenumrechnung"),
    "b_wien": ("codata2022", True, "Wiensche Verschiebungskonstante b = hc/(k·x), x = 5(1 − e⁻ˣ); in voller Doppelgenauigkeit berechnet"),
}
