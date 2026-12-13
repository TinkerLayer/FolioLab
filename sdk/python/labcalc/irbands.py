"""IR-Gruppenfrequenzen (Korrelationstabelle), gemeinsam für FTIR und Elementrechner (A6).

Bereiche nach den gängigen Tabellenwerken: G. Socrates, Infrared and Raman Characteristic Group Frequencies, 3. Aufl.,
Wiley 2001; R. M. Silverstein, F. X. Webster, D. J. Kiemle, D. L. Bryce, Spectrometric Identification of Organic
Compounds, 8. Aufl., Wiley 2014. Die Bereiche wurden nicht Zeile für Zeile gegen diese Ausgaben geprüft.
Vorher in modules/ftir/ftir/groups.py; dort unverändert weiter verwendet.
"""
from __future__ import annotations

# (id, von, bis, Stärke s/m/w/v, Form br/sh/"", deutsch, englisch, Gruppe)
TABLE = [
    ("oh_free", 3650, 3590, "m", "sh", "O–H frei (Alkohol, Phenol)", "O–H free (alcohol, phenol)", "Alkohol"),
    ("oh_clay", 3700, 3600, "m", "sh", "O–H in Mineralen (Kaolinit, Talk, Hydroxide)", "O–H in minerals", "Mineral"),
    ("oh_hb", 3550, 3200, "s", "br", "O–H, wasserstoffverbrückt (Alkohol, Phenol, Wasser)", "O–H, hydrogen-bonded", "Alkohol"),
    ("oh_acid", 3300, 2500, "m", "br", "O–H Carbonsäure (sehr breit)", "O–H carboxylic acid (very broad)", "Säure"),
    ("nh_amine", 3500, 3300, "m", "", "N–H Amin (primär: zwei Banden)", "N–H amine", "Amin"),
    ("nh_amide", 3350, 3180, "m", "br", "N–H Amid, Urethan", "N–H amide, urethane", "Amid"),
    ("ch_alkyne", 3330, 3270, "s", "sh", "≡C–H Alkin", "≡C–H alkyne", "Alkin"),
    ("ch_arom", 3100, 3000, "w", "sh", "=C–H aromatisch", "=C–H aromatic", "Aromat"),
    ("ch_alkene", 3100, 3010, "m", "sh", "=C–H Alken", "=C–H alkene", "Alken"),
    ("ch3_as", 2975, 2950, "s", "sh", "C–H CH₃ asymmetrisch", "C–H CH₃ asymmetric", "Alkyl"),
    ("ch2_as", 2935, 2915, "s", "sh", "C–H CH₂ asymmetrisch", "C–H CH₂ asymmetric", "Alkyl"),
    ("ch3_s", 2885, 2865, "m", "sh", "C–H CH₃ symmetrisch", "C–H CH₃ symmetric", "Alkyl"),
    ("ch2_s", 2860, 2840, "m", "sh", "C–H CH₂ symmetrisch", "C–H CH₂ symmetric", "Alkyl"),
    ("och3", 2835, 2815, "m", "sh", "C–H in O–CH₃ (Methylether/-ester)", "C–H in O–CH₃", "Ether"),
    ("cho", 2850, 2700, "w", "", "C–H Aldehyd (Fermi-Dublett 2820/2720)", "C–H aldehyde (Fermi doublet)", "Aldehyd"),
    ("sh", 2600, 2550, "w", "sh", "S–H Thiol", "S–H thiol", "Thiol"),
    ("co2", 2380, 2290, "m", "sh", "CO₂ (Luft im Strahlengang, kein Probenbestandteil)", "CO₂ (atmosphere, artefact)", "Artefakt"),
    ("nco", 2280, 2240, "s", "sh", "N=C=O Isocyanat", "N=C=O isocyanate", "Isocyanat"),
    ("cn", 2260, 2210, "m", "sh", "C≡N Nitril", "C≡N nitrile", "Nitril"),
    ("sih", 2250, 2100, "s", "sh", "Si–H Silan", "Si–H silane", "Silan"),
    ("cc_tri", 2260, 2100, "w", "sh", "C≡C Alkin", "C≡C alkyne", "Alkin"),
    ("n3", 2170, 2080, "s", "sh", "N₃ Azid / N=C=N Carbodiimid", "N₃ azide / carbodiimide", "Azid"),
    ("anh_1", 1860, 1800, "s", "sh", "C=O Anhydrid (obere Bande)", "C=O anhydride (upper)", "Anhydrid"),
    ("anh_2", 1800, 1740, "s", "sh", "C=O Anhydrid (untere Bande)", "C=O anhydride (lower)", "Anhydrid"),
    ("cocl", 1815, 1770, "s", "sh", "C=O Säurechlorid", "C=O acid chloride", "Säurechlorid"),
    ("carbonate_org", 1790, 1740, "s", "sh", "C=O organisches Carbonat (z. B. Polycarbonat)", "C=O organic carbonate", "Carbonat"),
    ("ester", 1750, 1730, "s", "sh", "C=O Ester (gesättigt)", "C=O ester (saturated)", "Ester"),
    ("aldehyde", 1740, 1720, "s", "sh", "C=O Aldehyd", "C=O aldehyde", "Aldehyd"),
    ("urethane_co", 1740, 1690, "s", "sh", "C=O Urethan", "C=O urethane", "Urethan"),
    ("ester_conj", 1730, 1710, "s", "sh", "C=O Ester, konjugiert (aromatisch)", "C=O ester, conjugated", "Ester"),
    ("ketone", 1725, 1705, "s", "sh", "C=O Keton", "C=O ketone", "Keton"),
    ("acid_co", 1725, 1695, "s", "sh", "C=O Carbonsäure (Dimer)", "C=O carboxylic acid (dimer)", "Säure"),
    ("ketone_conj", 1700, 1660, "s", "sh", "C=O Keton/Aldehyd, konjugiert", "C=O ketone/aldehyde, conjugated", "Keton"),
    ("amide1", 1690, 1630, "s", "", "C=O Amid I", "C=O amide I", "Amid"),
    ("urea", 1680, 1630, "s", "", "C=O Harnstoff", "C=O urea", "Harnstoff"),
    ("cn_imine", 1690, 1640, "m", "", "C=N Imin, Oxim", "C=N imine, oxime", "Imin"),
    ("cc_alkene", 1680, 1620, "w", "sh", "C=C Alken", "C=C alkene", "Alken"),
    ("water_bend", 1660, 1620, "m", "br", "H–O–H Deformation (Wasser, Hydrate)", "H–O–H bending (water)", "Wasser"),
    ("nh_bend", 1650, 1580, "m", "", "N–H Deformation (primäres Amin)", "N–H bending (primary amine)", "Amin"),
    ("arom_1600", 1615, 1580, "m", "sh", "C=C aromatischer Ring (~1600)", "C=C aromatic ring (~1600)", "Aromat"),
    ("coo_as", 1610, 1540, "s", "br", "COO⁻ Carboxylat asymmetrisch", "COO⁻ carboxylate asymmetric", "Carboxylat"),
    ("amide2", 1570, 1515, "s", "", "N–H/C–N Amid II", "N–H/C–N amide II", "Amid"),
    ("no2_as", 1560, 1515, "s", "sh", "NO₂ Nitro asymmetrisch", "NO₂ nitro asymmetric", "Nitro"),
    ("arom_1500", 1520, 1480, "m", "sh", "C=C aromatischer Ring (~1500)", "C=C aromatic ring (~1500)", "Aromat"),
    ("ch2_sciss", 1475, 1445, "m", "sh", "CH₂ Deformation (Schere)", "CH₂ scissoring", "Alkyl"),
    ("ch3_as_def", 1465, 1440, "m", "sh", "CH₃ Deformation asymmetrisch", "CH₃ asymmetric bending", "Alkyl"),
    ("carbonate", 1500, 1400, "s", "br", "CO₃²⁻ Carbonat (Calcit, Dolomit)", "CO₃²⁻ carbonate (calcite)", "Carbonat anorg."),
    ("coo_s", 1440, 1360, "m", "", "COO⁻ Carboxylat symmetrisch", "COO⁻ carboxylate symmetric", "Carboxylat"),
    ("nh4", 1440, 1390, "s", "", "NH₄⁺ Ammonium", "NH₄⁺ ammonium", "Ammonium"),
    ("ch3_umb", 1385, 1365, "m", "sh", "CH₃ Deformation symmetrisch", "CH₃ symmetric bending", "Alkyl"),
    ("no2_s", 1385, 1345, "s", "sh", "NO₂ Nitro symmetrisch / NO₃⁻ Nitrat", "NO₂ symmetric / nitrate", "Nitro"),
    ("so2_as", 1350, 1300, "s", "sh", "S=O Sulfon/Sulfonat asymmetrisch", "S=O sulfone asymmetric", "Sulfon"),
    ("acid_co_stretch", 1320, 1210, "s", "", "C–O Carbonsäure", "C–O carboxylic acid", "Säure"),
    ("po", 1300, 1240, "s", "", "P=O Phosphat-Ester, Phosphonat", "P=O phosphate ester", "Phosphor"),
    ("ester_co_as", 1300, 1160, "s", "", "C–O–C Ester (asymmetrisch)", "C–O–C ester (asymmetric)", "Ester"),
    ("aryl_ether", 1270, 1200, "s", "", "C–O Arylether, Phenol", "C–O aryl ether, phenol", "Ether"),
    ("sich3", 1265, 1255, "s", "sh", "Si–CH₃ (Silikon)", "Si–CH₃ (silicone)", "Siloxan"),
    ("epoxide", 1260, 1240, "m", "", "Epoxidring (Atmung) / C–O", "epoxide ring breathing", "Epoxid"),
    ("cn_amine", 1250, 1020, "m", "", "C–N Amin", "C–N amine", "Amin"),
    ("cf", 1400, 1000, "s", "br", "C–F (Fluorpolymere, sehr stark)", "C–F (fluoropolymers)", "Fluor"),
    ("so2_s", 1160, 1120, "s", "sh", "S=O Sulfon symmetrisch", "S=O sulfone symmetric", "Sulfon"),
    ("sulfate", 1150, 1080, "s", "br", "SO₄²⁻ Sulfat", "SO₄²⁻ sulfate", "Sulfat"),
    ("ether", 1150, 1070, "s", "", "C–O–C aliphatischer Ether", "C–O–C aliphatic ether", "Ether"),
    ("alc_co", 1150, 1000, "s", "", "C–O Alkohol (prim. ~1050, sek. ~1100, tert. ~1150)", "C–O alcohol", "Alkohol"),
    ("ester_co_s", 1150, 1000, "s", "", "C–O–C Ester (symmetrisch)", "C–O–C ester (symmetric)", "Ester"),
    ("siosi", 1130, 1000, "s", "br", "Si–O–Si (Siloxan, Silikat, Silica)", "Si–O–Si (siloxane, silicate, silica)", "Silikat"),
    ("phosphate", 1100, 1000, "s", "br", "PO₄³⁻ Phosphat", "PO₄³⁻ phosphate", "Phosphat"),
    ("pocx", 1050, 970, "s", "", "P–O–C", "P–O–C", "Phosphor"),
    ("so_sulfoxide", 1070, 1030, "s", "sh", "S=O Sulfoxid", "S=O sulfoxide", "Sulfoxid"),
    ("vinyl", 995, 905, "s", "sh", "=C–H Vinyl, Deformation (990/910)", "=C–H vinyl, out of plane", "Alken"),
    ("trans", 980, 960, "s", "sh", "=C–H trans-Alken (z. B. Butadien in ABS, NBR)", "=C–H trans alkene", "Alken"),
    ("acid_oop", 960, 900, "m", "br", "O–H Carbonsäure, Deformation", "O–H acid, out of plane", "Säure"),
    ("epoxide_ring", 930, 860, "m", "sh", "Epoxid (unvernetzt ~915)", "epoxide (uncured ~915)", "Epoxid"),
    ("vinylidene", 895, 885, "s", "sh", "=CH₂ Vinyliden", "=CH₂ vinylidene", "Alken"),
    ("carbonate_oop", 885, 860, "m", "sh", "CO₃²⁻ Carbonat (Deformation)", "CO₃²⁻ carbonate (out of plane)", "Carbonat anorg."),
    ("arom_para", 860, 800, "s", "sh", "Aromat, para-substituiert", "aromatic, para-substituted", "Aromat"),
    ("sich3_rock", 820, 780, "s", "sh", "Si–CH₃ / Si–C (Silikon)", "Si–CH₃ rocking (silicone)", "Siloxan"),
    ("arom_mono1", 770, 730, "s", "sh", "Aromat, monosubstituiert (750)", "aromatic, monosubstituted (750)", "Aromat"),
    ("ch2_rock", 735, 715, "m", "sh", "CH₂ Pendelschwingung (≥ 4 CH₂ in Kette, Doppelbande bei Kristallinität)", "CH₂ rocking (≥ 4 CH₂)", "Alkyl"),
    ("carbonate_ip", 715, 705, "w", "sh", "CO₃²⁻ Calcit (712)", "CO₃²⁻ calcite (712)", "Carbonat anorg."),
    ("arom_mono2", 710, 690, "s", "sh", "Aromat, monosubstituiert (700)", "aromatic, monosubstituted (700)", "Aromat"),
    ("ccl", 850, 550, "s", "", "C–Cl", "C–Cl", "Chlor"),
    ("sulfate_bend", 680, 590, "m", "sh", "SO₄²⁻ Sulfat (Deformation)", "SO₄²⁻ sulfate bending", "Sulfat"),
    ("cbr", 690, 515, "s", "", "C–Br", "C–Br", "Brom"),
    ("phosphate_bend", 610, 550, "m", "sh", "PO₄³⁻ Phosphat (Deformation)", "PO₄³⁻ phosphate bending", "Phosphat"),
]

_ID = {t[0]: t for t in TABLE}
_BUILTIN = list(TABLE)


def set_own(rows):
    """Eigene Banden aus der Bibliothek anhängen. TABLE und _ID bleiben dieselben Objekte, alle Importe sehen die Änderung."""
    rows = [r for r in rows if r]
    TABLE[:] = _BUILTIN + rows
    for k in [k for k in _ID if str(k).startswith("own:")]:
        del _ID[k]
    _ID.update({r[0]: r for r in rows})

# A6: funktionelle Gruppe des Elementrechners (labcalc.molgraph.GROUP_NAMES) -> erwartete Banden (Tabellen-ids; ein
# Tupel = eine davon genügt) und die passende Stoffklasse der FTIR-Gruppenauswertung (ftir.groups.CLASSES), falls es
# eine gibt. Die erste Bande ist die Leitbande.
GROUP_BANDS = {
    "acid": ([("acid_co",), ("oh_acid",), ("acid_co_stretch",)], "acid"),
    "ester": ([("ester", "ester_conj"), ("ester_co_as",)], "ester"),
    "lactone": ([("ester", "ester_conj"), ("ester_co_as",)], "ester"),
    "anhydride": ([("anh_1",), ("anh_2",)], "anhydride"),
    "acyl_halide": ([("cocl",)], None),
    "amide": ([("amide1",), ("amide2", "nh_amide")], "amide"),
    "nitrile": ([("cn",)], "nitrile"),
    "aldehyde": ([("aldehyde",), ("cho",)], "aldehyde"),
    "ketone": ([("ketone", "ketone_conj")], "ketone"),
    "alcohol": ([("oh_hb", "oh_free"), ("alc_co",)], "alcohol"),
    "phenol": ([("oh_hb", "oh_free"), ("arom_1600", "arom_1500")], "alcohol"),
    "amine1": ([("nh_amine",), ("nh_bend",)], "amine"),
    "amine2": ([("nh_amine",)], "amine"),
    "amine3": ([("cn_amine",)], None),
    "arylamine": ([("nh_amine",), ("arom_1600", "arom_1500")], "amine"),
    "imine": ([("cn_imine",)], None),
    "isocyanate": ([("nco",)], None),
    "nitro": ([("no2_as",), ("no2_s",)], "nitro"),
    "ether": ([("ether", "aryl_ether")], "ether"),
    "epoxide": ([("epoxide", "epoxide_ring")], None),
    "halide": ([("ccl", "cbr", "cf")], None),
    "arylhalide": ([("ccl", "cbr", "cf"), ("arom_1600", "arom_1500")], None),
    "alkene": ([("cc_alkene",), ("ch_alkene",)], "alkene"),
    "alkyne": ([("cc_tri",), ("ch_alkyne",)], None),
    "arene": ([("arom_1600", "arom_1500"), ("ch_arom",)], "aromatic"),
    "heteroarene": ([("arom_1600", "arom_1500")], "aromatic"),
    "thiol": ([("sh",)], None),
    "sulfonic": ([("so2_as",), ("so2_s",)], None),
    "carbonate": ([("carbonate_org",), ("ester_co_as",)], "carbonate_org"),
    "urea": ([("urea",), ("nh_amide",)], None),
    "carbamate": ([("urethane_co",), ("nh_amide",)], "urethane"),
    "phosphate": ([("po",), ("pocx",)], None),
}


def expected(group: str) -> list[dict]:
    """Erwartete Banden einer Gruppe: [{ids, lo, hi, name}] – Bereich = Vereinigung der Alternativen."""
    out = []
    for alts in GROUP_BANDS.get(group, ([], None))[0]:
        ts = [_ID[i] for i in alts]
        out.append({"ids": list(alts), "lo": min(min(t[1], t[2]) for t in ts), "hi": max(max(t[1], t[2]) for t in ts),
                    "name": " / ".join(t[5] for t in ts), "name_en": " / ".join(t[6] for t in ts),
                    "strength": ts[0][3]})
    return out
