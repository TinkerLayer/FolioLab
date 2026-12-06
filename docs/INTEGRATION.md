# Module integration protocol

What each module is for, what it takes and what it gives, compared module against module. Every new feature,
change or module repeats the check in section 3 before it is done (RULES.md section 3). `sdk/python/tests/test_integration_doc.py`
fails when a module is missing here or its `accepts`/`produces` no longer match its `module.json`.

Last full check: 2026-12-06 (suite 0.9.19).

## 1. Protocol per module

`takes` = file types (`accepts` in module.json) plus what it reads from other modules; `gives` = report items
(`produces`) plus what other modules can read from it. "Reads from" lists modules whose results it uses today.

| Module | Purpose | Takes | Gives | Reads from | Read by |
|---|---|---|---|---|---|
| bibliothek | Own substances, materials, equations, constants, units, devices, crystal phases, IR bands, specimens, corrosion classes | `.json` | library entries (no report items) | – | all modules through `lablib` |
| datenaufbereitung | Large tables made usable: ranges, units, cleaning, shared datasets | `.xlsx .xlsm .xls .ods .csv .txt .tsv .dat .asc .prn .json .parquet` | figure, table, data, values, citation, text; shared datasets (`labdataset`/`labshare`) | other environments (`labprov`) | diagramme, elementrechner, mikroskopie, werkstoffe, zugversuch (`labdataset`) |
| diagramme | Any table into any scientific figure, fits, export | `.csv .txt .tsv .dat .xlsx .xlsm .json` | figure, table, data, values, text | datasets, other environments | – |
| elektrochemie | CV, EIS, cycling, chronoamperometry, rotating disk from potentiostat files | `.mpt .dta .txt .csv .tsv .dat` | figure, table, values, data, citation, text | werkstoffe (takes over old environments) | werkstoffe (old reports refresh through `labechem`) |
| elementrechner | Reactions, thermochemistry, equilibria, titration, nuclear | `.json` | table, values, text, citation (also figures and data) | datasets (`pickData`), tga, ftir, rechner | – |
| ftir | IR spectra: baseline, bands, assignments, library search | `.jdx .dx .jcamp .jcm .spa .spc .fir .csv .txt .dpt .0–.9` | figure, table, values, data, citation, text | bibliothek (IR bands) | elementrechner, tga |
| mikroskopie | Micrographs: threshold, particles, grain size, phase fractions | `.tif .tiff .png .jpg .jpeg .bmp .gif` | figure, table, values, data, citation, text | datasets | **nobody by name** |
| rechner | Calculator with units, 365 equations, plots | `.json` | figure, table, values, data, text | other environments' values (`labprov`) | elementrechner |
| tga | Thermogravimetry: DTG, steps, residue, composition, stoichiometry | `.txt .csv .tsv .asc .dat .xlsx` | figure, table, values, data, citation, text | bibliothek, ftir | elementrechner |
| werkstoffe | Material selection, crystallography, XRD, phases, hardness, fatigue, Weibull, corrosion | `.xy .xye .xrdml .brml .raw .uxd .ras .asc .dat .cif .csv .txt` | figure, table, values, data, citation, text | zugversuch, elektrochemie, datasets | zugversuch, elektrochemie |
| zugversuch | Tensile test (.flps): curve, linear range, yield, break, material comparison | `.flps .csv .tsv .txt` | figure, table, values, data, citation, text | werkstoffe (materials), datasets | werkstoffe |

Shared paths every module with a report has: `sendToReport`, `labprov` (provenance), `lablib` (Bibliothek), `labstyle` figures.
Missing shared paths (found 2026-12-06): `labdataset` in elektrochemie, ftir, tga, rechner; `labshare` and `labimport` in elektrochemie.

## 2. Comparison: matches, offers and needs

| From → to | What flows (or should) | State |
|---|---|---|
| mikroskopie → werkstoffe | grain size d → Hall-Petch; phase fractions → phase diagram / lever rule | not linked (IN-1) |
| zugversuch → werkstoffe | R_p0,2 / R_m of a specimen series → Weibull, Hall-Petch σ_y, hardness conversion check | partly (IN-2) |
| datenaufbereitung → elektrochemie, ftir, tga, rechner | cleaned datasets with units and column roles (`echem_files` roles already known) | not linked (IN-3) |
| elektrochemie → diagramme, report export | curves as shared data, data items behind every figure | missing: 11 figures, 0 data items (IN-4) |
| werkstoffe korrosion ↔ elektrochemie ↔ rechner | i_corr, E_corr, corrosion rate (ASTM G102), capacity; same `labcalc` functions | G102 rate only inside Werkstoffe (IN-5) |
| tga ↔ elementrechner | molar masses and stoichiometry | duplicate helper in tga (IN-6) |
| werkstoffe XRD ↔ mikroskopie | crystallite size (Scherrer) vs grain size | not cross-referenced (IN-7) |
| elementrechner titration → rechner | V_eq and c from titration results fill Rechner's equation `ch_titration` | no duplicate model (Rechner has only the 1:1 equation); values not offered (IN-8) |
| every module with `data` in `produces` | the points behind each figure as a data item (export, Diagramme) | werkstoffe korrosion since 464c8bf; tga 1 data item for 10 figures, zugversuch 1 for 12 (IN-9) |

## 3. The check (every change, addition and update)

1. Update the module's row in section 1 if what it takes or gives changes (the test enforces `accepts`/`produces`).
2. For the new or changed capability, ask against every other module:
   - Does another module **produce** what this one needs? Then read it from there (dataset, value, environment), not by hand.
   - Does this one **produce** something another module needs or covers? Then make it readable there.
   - Does a module that **owns this niche** lack something this change needs? Then that gap is a ticket here.
   - Does the same calculation exist elsewhere? Then one implementation in the SDK (RULES 1.2).
3. Every finding becomes a ticket in section 4 or is fixed in the same change. Nothing is left as a remark.

## 4. Tickets

| ID | Ticket | Modules |
|---|---|---|
| IN-1 | Hall-Petch takes grain sizes from Mikroskopie results (line intercept, planimetric) instead of typed rows; phase fractions from Mikroskopie can be compared with the lever rule in Werkstoffe phases. Mikroskopie is the only module no other module reads. | mikroskopie, werkstoffe |
| IN-2 | Weibull, Hall-Petch (σ_y) and the hardness-to-strength conversion take R_p0,2 / R_m directly from Zugversuch environments (one value per specimen), with provenance. | zugversuch, werkstoffe |
| IN-3 | Elektrochemie, FTIR, TGA and Rechner accept Datenaufbereitung datasets (`labdataset`) like the other measurement modules; Elektrochemie uses the `echem_files` column roles Datenaufbereitung already assigns. | datenaufbereitung, elektrochemie, ftir, tga, rechner |
| IN-4 | Elektrochemie gets `labshare`/`labimport` (curves open in Diagramme, results importable elsewhere) and a data item behind every figure: `labechem` draws 11 figures and writes no data item. Same pattern as Werkstoffe korrosion since 464c8bf. | elektrochemie, diagramme |
| IN-5 | The electrochemical corrosion rate (ASTM G102: K₁ = 3.27·10⁻³, equivalent weight, `corrosion_rate`, `equivalent_weight`) lives only in `modules/werkstoffe/werk/corrcreep.py`. Move it to `labcalc.corrosion` (which has only mass loss and CP design), use it from Werkstoffe, Elektrochemie and Rechner, and let Rechner's equations take measured i_corr, E_corr and capacity values from Werkstoffe and Elektrochemie. | rechner, werkstoffe, elektrochemie |
| IN-6 | TGA `composition.py` keeps its own `ATOMIC_WEIGHT` / `formula_mass`; use `labcalc.chem` so TGA stoichiometry and Elementrechner molar masses cannot differ (RULES 1.2). | tga, elementrechner |
| IN-7 | XRD crystallite size (Scherrer, Werkstoffe) and grain size (Mikroskopie) of the same sample can be shown side by side, with the note that they measure different things. | werkstoffe, mikroskopie |
| IN-8 | Rechner's titration equation (`ch_titration`, c_a·V_a = c_b·V_b) can be filled with V_eq and c from Elementrechner titration results. Checked: there is no second titration model (both use `labcalc.titration_*` / `potentiometry`). | elementrechner, rechner |
| IN-9 | Every module whose `produces` lists `data` writes the points behind each of its figures as data items, with a test per module. Found: TGA 1 data item for 10 figures, Zugversuch 1 for 12 (some figures may share data; list which do). The gap was found in Werkstoffe korrosion by the NOVA export. | all |
