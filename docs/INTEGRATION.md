# Module integration protocol

What each module is for, what it takes and what it gives, compared module against module. Every new feature,
change or module repeats the check in section 3 before it is done (RULES.md section 3). `sdk/python/tests/test_integration_doc.py`
fails when a module is missing here or its `accepts`/`produces` no longer match its `module.json`.

Last full check: 2026-12-06 (suite 0.9.19); IN-1 to IN-9 done in 0.9.20.

## 1. Protocol per module

`takes` = file types (`accepts` in module.json) plus what it reads from other modules; `gives` = report items
(`produces`) plus what other modules can read from it. "Reads from" lists modules whose results it uses today.

| Module | Purpose | Takes | Gives | Reads from | Read by |
|---|---|---|---|---|---|
| bibliothek | Own substances, materials, equations, constants, units, devices, crystal phases, IR bands, specimens, corrosion classes | `.json` | library entries (no report items) | – | all modules through `lablib` |
| datenaufbereitung | Large tables made usable: ranges, units, cleaning, shared datasets | `.xlsx .xlsm .xls .ods .csv .txt .tsv .dat .asc .prn .json .parquet` | figure, table, data, values, citation, text; shared datasets (`labdataset`/`labshare`) | other environments (`labprov`) | diagramme, elementrechner, mikroskopie, werkstoffe, zugversuch (`labdataset`) |
| diagramme | Any table into any scientific figure, fits, export | `.csv .txt .tsv .dat .xlsx .xlsm .json` | figure, table, data, values, text | datasets, other environments | – |
| elektrochemie | CV, EIS, cycling, chronoamperometry, rotating disk, open-circuit potential from potentiostat files | `.mpt .dta .txt .csv .tsv .dat` | figure, table, values, data (the points behind every figure), citation, text; index entries (E½, D, R_ct, Q_dis, E_OCP, …) | werkstoffe (takes over old environments), datasets (`/api/dataset`, column roles E, I, t, cycle, f, Z', Z'', Q), project index (A, c, n, T, v) | werkstoffe (old reports refresh through `labechem`), diagramme (data items), rechner (index) |
| elementrechner | Reactions, thermochemistry, equilibria, titration, nuclear | `.json` | figure, table, values, data (behind every figure, IN-11), text, citation; titration c_a, V_a, c_b, V_b to Rechner and the index; pKa, lg K and Ksp at an ionic strength as Rechner functions (`labcalc.srd46`, same lookup); speciation with several metals and precipitates (`labcalc.equilibria`; the single-metal speciation uses the same solver); contents and titres (`labcalc.assay`) to the index and Rechner, `gravfactor` and `eqratio` as Rechner functions; Lewis structure as figure and values (`labcalc.lewis`), names of ions (`labcalc.ions`); Grubbs and Dixon from `labcalc.stats`, shared with datenaufbereitung and zugversuch | datasets (`pickData`), tga, ftir, rechner | rechner (`ch_titration`), elektrochemie (c through the index) |
| ftir | IR spectra: baseline, bands, assignments, library search | `.jdx .dx .jcamp .jcm .spa .spc .fir .csv .txt .dpt .0–.9` | figure, table, values, data, citation, text | bibliothek (IR bands) | elementrechner, tga |
| mikroskopie | Micrographs: threshold, particles, grain size, phase fractions | `.tif .tiff .png .jpg .jpeg .bmp .gif` | figure, table, values, data, citation, text; index entries l̄, G, phase area fractions | datasets | werkstoffe (Hall-Petch d, XRD comparison, through the index) |
| rechner | Calculator with units, 365 equations, plots | `.json` | figure, table, values, data, text | other environments' values (`labprov`) | elementrechner |
| tga | Thermogravimetry: DTG, steps, residue, composition, stoichiometry | `.txt .csv .tsv .asc .dat .xlsx` | figure, table, values, data, citation, text | bibliothek, ftir, datasets, `labcalc.chem` (molar masses) | elementrechner |
| werkstoffe | Material selection, crystallography, XRD, phases, hardness, fatigue, Weibull, corrosion | `.xy .xye .xrdml .brml .raw .uxd .ras .asc .dat .cif .csv .txt` | figure, table, values, data, citation, text; index entries (i_corr, E_corr, D, …) | zugversuch, elektrochemie, mikroskopie, datasets, project index (any number field or grid cell), `labcalc.corrosion` (G102) | zugversuch, elektrochemie, rechner (index) |
| zugversuch | Tensile test (.flps): curve, linear range, yield, break, material comparison | `.flps .csv .tsv .txt` | figure, table, values, data, citation, text; index entries F_max, R_m, R_p0,2 | werkstoffe (materials), datasets | werkstoffe (Weibull, Hall-Petch σ through the index) |

Shared paths every module with a report has: `sendToReport`, `labprov` (provenance), `lablib` (Bibliothek), `labstyle` figures.
Shared paths checked again on 2026-12-06 while doing IN-3: FTIR, TGA and Rechner already took datasets (DP-13, DP-M6, their
own `/api/dataset` routes and `labimport` on the page); the first audit had missed them. Only Elektrochemie lacked the
dataset import, and has it now. The check also found that Werkstoffe' `/api/dataset/columns` read the dataset columns as
attributes and answered 500 for every real dataset (its test used only an unknown id); fixed, with a test on a real dataset.

## 2. Comparison: matches, offers and needs

| From → to | What flows (or should) | State |
|---|---|---|
| mikroskopie → werkstoffe | grain size d → Hall-Petch; phase fractions → phase diagram / lever rule | linked through the project index (IN-1) |
| zugversuch → werkstoffe | R_p0,2 / R_m of a specimen series → Weibull, Hall-Petch σ_y, hardness conversion check | linked through the project index (IN-2) |
| datenaufbereitung → elektrochemie, ftir, tga, rechner | cleaned datasets with units and column roles | linked; ftir, tga, rechner already were (IN-3) |
| elektrochemie → diagramme, report export | curves as shared data, data items behind every figure | linked: one data item per figure, Nyquist and Bode share one (IN-4) |
| werkstoffe korrosion ↔ elektrochemie ↔ rechner | i_corr, E_corr, corrosion rate (ASTM G102), capacity; same `labcalc` functions | one implementation in `labcalc.corrosion`; values through the index (IN-5) |
| tga ↔ elementrechner | molar masses and stoichiometry | one implementation, `labcalc.chem` (IN-6) |
| werkstoffe XRD ↔ mikroskopie | crystallite size (Scherrer) vs grain size | shown side by side on the XRD page (IN-7) |
| elementrechner titration → rechner | V_eq and c from titration results fill Rechner's equation `ch_titration` | offered in the value drawer under the equation's symbols (IN-8) |
| every module with `data` in `produces` | the points behind each figure as a data item (export, Diagramme) | every module: elektrochemie, tga, zugversuch, werkstoffe korrosion (IN-9); ftir, mikroskopie, elementrechner, all other werkstoffe tools (IN-11); rechner and diagramme already wrote theirs. Drawings without plotted points (micrographs, unit cells, sketches) have none, each listed in its module's `test_figure_data.py` |

## 3. The check (every change, addition and update)

1. Update the module's row in section 1 if what it takes or gives changes (the test enforces `accepts`/`produces`).
2. For the new or changed capability, ask against every other module:
   - Does another module **produce** what this one needs? Then read it from there (dataset, value, environment), not by hand.
   - Does this one **produce** something another module needs or covers? Then make it readable there.
   - Does a module that **owns this niche** lack something this change needs? Then that gap is a ticket here.
   - Does the same calculation exist elsewhere? Then one implementation in the SDK (RULES 1.2).
3. Every finding becomes a ticket in section 4 or is fixed in the same change. Nothing is left as a remark.
4. Then run the feature completeness check in `docs/COMPLETENESS.md` (checklists per kind of feature, sibling
   comparison, addenda).

## 4. Tickets

State 2026-12-07: IN-1 to IN-13 done as described under "Done" (section 5); IN-14 and IN-16 open; IN-15 closed by decision
(2026-12-07). New findings go below as IN-17 and up.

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
| IN-10 | The TGA `tg` data item labels hold a raw ° (`T [°C]`, `DTG [\%/°C]`), against the LaTeX rule; the labels are pinned in `tests/golden/tga_*.json`, so the fix changes them to `\textdegree{}` and regenerates the golden files (`FOLIO_GOLDEN_UPDATE=1`). Found while doing IN-9. | tga |
| IN-11 | IN-9 for the remaining modules. Static count of figure calls against data-item calls (2026-12-06; some figures may share data): FTIR 5 / 2, Elementrechner 10 / 4, Mikroskopie 4 / 3, Werkstoffe tools other than korrosion 33 / 16. Check figure by figure, add the missing items and a test like `modules/tga/tests/test_figure_data.py`. | ftir, elementrechner, mikroskopie, werkstoffe |
| IN-12 | `labbundle.tex_escape` left `\|` raw, which pdfLaTeX sets as a dash in OT1: the reference electrode in the Werkstoffe korrosion axis labels (`E vs. Ag\|AgCl`) reached the LaTeX like that. Found while doing IN-11. | sdk, werkstoffe, elektrochemie |
| IN-13 | The Elementrechner golden files (`tests/golden/elementrechner_*.json`) lack the IN-11 data items `dg-t-daten` and `titration-daten`: `test_golden` is skipped without the optional data (pKa, SRD 46, ASD, Burcat), and regenerating without it would write wrong numbers. With the data installed, regenerate (`FOLIO_GOLDEN_UPDATE=1`) and check that only these two items are added. | elementrechner |
| IN-14 | The open-circuit potential is evaluated by one function (`labcalc.polarisation.ocp_summary`) and drawn by one figure (`labechem.figures.fig_ocp`, 0.9.24), but its report text and values are written twice: Werkstoffe korrosion (`werk/bundle.py`, `werk/valuecat.py`) and `labechem.report._ec_ocp` / `labechem.values._ec_ocp`. The source records `astmg59` and `iso17475` also exist twice (`werk/refs.py`, `labcalc/sources.py`). One writer and one record each in the SDK. Found with the Elektrochemie OCP fix. | werkstoffe, elektrochemie |
| IN-15 | A potentiodynamic polarisation file (LSV/PDP, e.g. a NOVA PDP export) opens in Elektrochemie as a CV with peaks; the Tafel fit, E_corr, i_corr, R_p, passive range and the corrosion rate are only in Werkstoffe korrosion. Decided 2026-12-07: the corrosion tool stays in Werkstoffe only (moving its about 2,000 lines into the SDK would cost more than it brings); instead its tab is no longer hidden behind "Mehr" (0.9.25). Closed without a move. Found with the Elektrochemie OCP fix. | elektrochemie, werkstoffe |
| IN-16 | Corrosion sources left open by the check of 2026-12-07 (`docs/SOURCE_CHECKS.md`): (a) Revie & Uhlig (2008) keeps †: CSE 0.316 V (`corrosion_signatures.json` references; accessible tables give 0.314 to 0.318 V) and the OCP film-growth statement (`kompendium_text.json` korrosion/ocp `form`) were not found; (b) ISO 15156-3 keeps †: the 2015 edition is withdrawn (current 2020) and the PREW form Cr + 3.3 (Mo + 0.5 W) + 16 N was not found in an accessible copy; (c) the class windows that cite ASTM G82 for i_pass, E_b and i_corr (`corrosion_signatures.json`, carbon steel, copper, zinc classes) need a source for those values, G82 gives seawater potentials only; (d) Ag\|AgCl 1 M KCl 0.235 V (`reference_electrodes.json` `agcl_1m`) cites Vanýsek, whose Table 1 does not contain it; (e) Fc⁺\|Fc in MeCN 0.624 V vs SHE (`fc_mecn`, Pavlishchuk & Addison) does not equal 0.380 V vs SCE + 0.2412 V = 0.621 V used elsewhere. Found with the corrosion source check. | sdk, werkstoffe, elektrochemie |

## 5. Done (2026-12-06)

| ID | What changed | Test |
|---|---|---|
| IN-1 | Mikroskopie puts l̄, G (line intercept, planimetric) and phase area fractions into the project index (File ▸ "Korngrösse und Phasen in den Projektindex"). Werkstoffe takes any index value into the number field or grid cell clicked last (`takeIndex`, with unit conversion), so Hall-Petch d comes from there. | page code only, syntax-checked; not yet tried in the browser |
| IN-2 | Zugversuch also indexes R_p0,2 (only a real one: extensometer on the specimen, not apparent). Weibull and Hall-Petch σ take R_m / R_p0,2 cell by cell through the index. | page code only, syntax-checked |
| IN-3 | Elektrochemie: `/api/dataset/columns` and `/api/dataset/file` (columns to the roles E, I, t, cycle, f, Z', Z'', Q, converted with the dataset's units to s, V, A, Hz, Ω, C, then read like a data file); page: `labimport`, `imports:`, File ▸ "Messreihe aus Datensatz". FTIR, TGA, Rechner already had it. Werkstoffe' dataset route fixed (500 on every real dataset). | `test_dataset_becomes_a_data_file` (mV/mA dataset gives the same E_pa as the .mpt), `test_dataset_columns_and_table`; browser |
| IN-4 | `labsection.Sec.curve` (one helper for the points behind a figure); `labechem.report` writes a data item next to every figure (cv, rs, levich, kl, eis for Nyquist and Bode, zyklen, dQ/dU per branch, cottrell, polar, leistung). Elektrochemie takes A, c, n, T, v from the project index and indexes the first-cycle discharge capacity. | `test_every_figure_has_its_points_as_data`; browser |
| IN-5 | `labcalc.corrosion.g102_rate`, `equivalent_weight`, `G102_K1`, `VALENCE`; Werkstoffe `corrcreep` uses them; Werkstoffe indexes E_corr next to i_corr. | `sdk/python/tests/test_corrosion_g102.py` (agrees with Rechner's Faraday equation `wk_corr_rate` within 0.2 %) |
| IN-6 | TGA `formula_mass` uses `labcalc.chem.molar_mass`; its own atomic weights are gone. | TGA suite (same numbers for every formula it uses) |
| IN-7 | Werkstoffe XRD: a length taken from the index can be shown as "grain size for comparison" next to the Williamson–Hall crystallite size, with the ratio and the note that they measure different things. | page code only, syntax-checked |
| IN-8 | Elementrechner value drawer offers c_b (titrant), V_a (V₀), V_b (first turning point) and c_a (sample, mean of the series with CI) under the symbols of Rechner's `ch_titration`; to Rechner or the index. | browser: a synthetic acetic acid curve (75 mL, NaOH 0.1 mol/L) gives c_a·V_a = 0.3746 and c_b·V_b = 0.3750 mmol |
| IN-9 | TGA: data behind suche, mischung, zusammensetzung, trennung, dsc, kinetik (conversion and E_a), vergleich. Zugversuch: linear, abweichung, feld (long format, one `kurve` column), kandidaten, lastspitzen (also the values panel), lastspitzen-ausgleich, verlauf and dehnung of a series (long format), kennwerte; the single-run curve keeps `messdaten`, the specimen sketch has none (a drawing). Golden files regenerated: only the added items differ. | `modules/tga/tests/test_figure_data.py`, `modules/zugversuch/tests/test_figure_data.py` |
| IN-10 | TGA writes `\textdegree{}` instead of a raw ° everywhere in its LaTeX: `tg` data labels, table headers and cells, values and texts. Golden files regenerated: only these characters differ. | `test_latex_files_have_no_raw_unicode` (every `.tex` of the bundle) |
| IN-11 | FTIR: suche, anpassung, mischung, vergleich. Mikroskopie: histogramm, groessen, vergleichsverteilung, vergleich (the micrographs and outlines have none; `form` shares `partikel`). Elementrechner: ΔG(T), titration (long format, every curve and point drawn), deviation, decay chain, speciation, Arrhenius/Eyring, reaction order, simulation; a "Daten" switch in the report dialog; `module.json` now lists figure and data. Werkstoffe: kristall-linien, xrd reflexe/wh/nr/reference lines, phase diagram lines and cooling, laminate stresses, Haigh, rainflow, damage, crack length, Hall-Petch, LMP, Norton, structure path, info board charts. Older items whose id equals their figure (`spektrum`, `profil{i}`, `ermuedung-woehler`) keep it, reports refer to them. | `test_figure_data.py` in ftir, mikroskopie, elementrechner, werkstoffe (a new figure fails until it is mapped to data or listed as a drawing); FTIR and Mikroskopie golden files: additions only |
| IN-12 | `tex_escape` writes `\textbar{}` for `\|`. No golden file changed. | `test_labbundle.test_specials`; Werkstoffe `test_labels_are_latex` now also checks korrosion and elektrochemie |
| IN-13 | Optional data installed (`tools/fetch_optional_data.py pka srd46 asd burcat`), Elementrechner golden files regenerated: 56 lines added per language (`dg-t-daten`, `titration-daten`), nothing changed or removed. | `test_golden`; Elementrechner suite with the data: 435 tests, 3 skipped (43 without it) |
