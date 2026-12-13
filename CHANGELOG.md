# Changelog

All notable changes to Folio Lab are listed here. The suite version (this file, `package.json`, `CITATION.cff`)
follows [Semantic Versioning](https://semver.org/). Each analysis module also has its own version in
`modules/<id>/module.json`. A module's version changes whenever its results or its report output can change, so
**quote both the suite version and the module version** when you report a result.

Versions below 1.0.0 mean that the methods are tested by the project's own test suites (see `docs/VALIDATION.md`)
but have not yet been validated independently.

## [0.9.38] – 2026-12-13

Elementrechner 0.28.0. All other modules are unchanged.

**New:**

- Lewis structure: choice of **black or element colours**, on the page, in the saved files and as an option of the report figure.
  Symbol, lone electrons and formal charge of an atom have its colour; bonds and brackets stay black. Black is the default.

**Changed:**

- Iodine is purple in the structure figure of the report, as in the drawing area (before: black).

**Fixed:**

- Molecule designer: the palette and the electron count kept the former language after a language switch.

## [0.9.37] – 2026-12-13

Elementrechner 0.27.0. All other modules are unchanged.

**New (molecule designer):**

- **Lewis structure** of the drawn molecule or ion: every atom with its symbol, lone pairs as dots or bars, unpaired electrons as
  single dots, ions in square brackets with their charge, or formal charges at the atoms. The same drawing goes into the report and
  can be saved as SVG, PNG (600 dpi) or PDF. It shows the numbers of valence electrons, bonding pairs, lone pairs and unpaired
  electrons with their calculation, and names atoms above or below the octet.
- **Names for common ions.** 91 inorganic and small organic ions (e.g. thiosulfate, tetrathionate, triiodide) and the ions of single
  atoms get a German and an English name, in the designer, on the substance cards of an equation and in the report. They can be loaded by name or formula.
- Another resonance structure of a collection substance or of a listed ion is recognised as the same substance.

**Fixed:**

- Functional groups: a disulfide, peroxide, azo group and anhydride counted twice ("Disulfid ×2" for CH₃SSCH₃). Inorganic ions and
  molecules no longer get organic groups (CO₂ was a ketone, SCN⁻ an imine). Isocyanate, isothiocyanate, polysulfide, sulfate ester and
  nitrate ester are groups of their own.
- The group names follow the language of the page.
- The drawing area no longer moves down when a bond tool is chosen.
- The report and "Customise graphs" stopped with an error for equations where ΔrG° is known but ΔrH° or ΔrS° is not, e.g.
  I₂ + 2 S₂O₃²⁻ → 2 I⁻ + S₄O₆²⁻.

## [0.9.36] – 2026-12-13

FTIR 1.12.0. All other modules are unchanged.

**Fixed:**

- **Library search and mixture analysis count a spectrum once** when it is in two of the chosen bundled libraries. This happens
  where the complete Open Specy library and its separately fetched part are both installed; 1325 spectra were then listed twice.
  Installations from the public package have no such overlap. Your own references are never skipped.
- "Merge identical substances" now gives one hit per substance across the bundled libraries. Before, a substance could appear once
  per library. This also applies to the candidates of the mixture analysis, so hits, "(+n)" and combinations can differ from 1.11.3.
  The HQI of a reference is unchanged.

**New:**

- **Notes on doubtful references.** A bundled spectrum can carry a note that its label is in doubt. It stays in the search, and the
  note appears at the hit, in the mixture, in the opened spectrum, in the export and in the report. The list is
  `modules/ftir/ftir/data/reference_notes.json`. First entry: the PET spectrum of Chabuka 2020 (optional data), whose strongest
  bands are those of PTFE.

## [0.9.35] – 2026-12-13

Export ZIP only. All modules are unchanged.

**Fixed:** the plain-text and CSV files of the export lost characters. The LaTeX files, the numbers and `werte.json` were correct.

- Names with a per cent sign were cut off there: "Vertrauensbereich 95 % (±)" became "Vertrauensbereich 95".
- √, ≡, |, ^, $, \\, ł and ø were left out. In the methods text of an uncertainty, "s/√n" read "s/n".
- The arrow of reaction equations was missing, as were † and ‡.
- The bar over a mean was lost, so a mean looked like a single value. It is now x̄, also for hats, tildes and dots over one letter.
- Charges are superscripts: Ag⁺ and SO₄²⁻ instead of Ag+ and SO₄2-.

## [0.9.34] – 2026-12-13

Elementrechner 0.26.0, FTIR 1.11.3, Mikroskopie 1.9.3, Rechner 1.17.3, TGA 0.20.4, Werkstoffe 0.20.5, Zugversuch 1.10.4.

**New:**

- **Repeated pipettings.** A volume taken in several doses can be typed into the field as it was done: `2x20 ± 0.05` or
  `5+20 ± 0.2`. The field then shows the total, and the uncertainty is behind its ± button. Doses with the same device are
  off in the same direction, so their deviations add up (2 × 0.05 = 0.1). For independent doses choose "independent" in the
  ± window; they then add in quadrature. The entry "Several doses" is available in every ± window of the suite. Typing it
  into the field works in text fields; number fields (part of TGA, FTIR and Mikroskopie) need the window.
- **± for the reagents of a content determination**, for the amount and the concentration. The result gives the excess k with its
  uncertainty and budget. If a run holds more than the reagent can convert, the message says whether this also holds with the
  uncertainty. If it does not, the message becomes a warning.
- Gravimetry states the heaviest precipitate that the added reagent can form.

**Fixed:**

- The note next to a ± (e.g. "assumption" or a calibration certificate) was saved but appeared in no result and no report. It is
  now below the uncertainty budget and in the methods text of the report.

## [0.9.33] – 2026-12-12

Elementrechner 0.25.0.

Corrections of the content determination after a test with a real gravimetric analysis. Contents, means and intervals are unchanged.

**Fixed:**

- **The reagent check drew the wrong conclusion.** When a run gave more analyte than the added reagent can convert, the result
  and the report said that the content is too low. It is too high: the precipitate holds something else (moisture, salts,
  co-precipitation), or a weighing or the amount of reagent is wrong. The message now says so and names the runs. A real
  shortage is now recognised by an excess below 1.05, or by too little reagent for the reference value.
- Excluded runs no longer count in the reagent check.
- The report printed inputs with more digits than were entered (2.5 g as 2.5000 g). It now prints them as typed, in the text,
  the table, the values and the equations.

**New:**

- Warning when the replicates scatter widely, with two runs as well, where no outlier test exists. The limit of the relative
  standard deviation is an input; the default of 2 % is a setting of Folio Lab and not taken from a standard. Replicate
  titrations in the titration tool get the same warning.
- t test against the reference value: when the difference is not significant, the result says which deviation would have been
  detected.
- The weighings empty and with precipitate each have their own ±. An entry from 0.24.0 applies to both.
- Runs can be named; messages, table and values use the name.

## [0.9.32] – 2026-12-12

Elementrechner 0.24.0, Rechner 1.17.2, Datenaufbereitung 0.9.2, Zugversuch 1.10.3, Mikroskopie 1.9.2, FTIR 1.11.2, TGA 0.20.3,
Werkstoffe 0.20.4.

**New: content determination.** The tool "Gehaltsbestimmung" in the Elementrechner goes from the titrant volume or the weighed
precipitate to the mass fraction or concentration.

- The reaction equations give the amount ratio. Several steps are linked through their intermediates, e.g. Cu²⁺ → I₂ →
  thiosulfate.
- Direct, indirect and back titration, gravimetry, and the standardisation of a titrant.
- Sample solution and aliquot, titre, blank, repeated weighings to constant mass.
- Replicates with mean, standard deviation, confidence interval and the outlier tests of Grubbs and Dixon. The tests only mark a
  run; you exclude it yourself.
- Recovery and t test against a reference value, excess of added reagents, sum of the mass fractions.
- Uncertainty budget, report section with a table of the runs, and every number as a value of its own.
- Volumes can come from the titration tool or a dataset, and a titre goes into the other titrations with one click.
- Rechner functions `gravfactor` and `eqratio`.

**New: outlier tests for replicate titrations.** End volumes and replicate runs in the titration tool are now tested with Grubbs
and Dixon. The critical values of the Dixon table are not checked against the publication, and the result says so.

**Changed results:**

- The 95 % confidence interval of replicate titrations with a known substance uses the exact t quantile instead of a rounded
  table value. Up to 31 values the interval changes by at most 0.03 %. With 32 or more values it was calculated with 1.96 and was
  up to 4 % too narrow.

**Fixed:**

- Uncertainty section of the reports: the degrees of freedom were written with a raw "ν", which pdfLaTeX rejects, so the letter
  was missing in the PDF. The budget table was up to 4 cm too wide for the page; it now fits.
- Values of a titration with a known substance (concentration, mean, standard deviation, interval) now show their equations.

## [0.9.31] – 2026-12-12

Elementrechner 0.23.0.

**New: several metal ions and ligands in one solution, with precipitation.** In the pH tab, fold "Metall–Ligand-Speziation",
model "Mehrere Metalle und Liganden". Up to now the speciation knew one metal, one ligand and no precipitate.

- All species in NIST SRD 46 for the entered ions: polynuclear, protonated and hydroxo complexes, hydroxides and other
  precipitates. The metal ions compete for the ligands.
- For each metal ion the dissolved, complexed and precipitated share over the pH, and the pH where precipitation starts.
- **Separation window:** the pH range where one metal ion is precipitated and the other stays dissolved, with limits you
  can set.
- **Masking factor:** how much more stays dissolved because of the ligands.
- The pH is set, or follows from the charge balance with added strong acid or base.
- Freshly precipitated or most stable solids, or none. Own constants can be added or replace table values.
- Report section with results, constants, one figure per metal ion and one for the precipitates, each with its data.

Not in the model, and said in the result: redox reactions, the rate of precipitation, co-precipitation and complexes with
two different ligands.

The speciation of one metal and one ligand now uses the same solver. Its results do not change (differences below 10⁻¹²).

## [0.9.30] – 2026-12-12

Elementrechner 0.22.0.

**Changed results. Check values you have already reported:**

- **Nernst equation in the tab "Elektrochemie" (also cells from a diagram).** The activities now enter with their
  stoichiometric numbers. Up to now every couple was calculated with exponent 1. Affected, when an activity differs
  from 1: H⁺/H₂ with the activity entered instead of the pH, O₂/OH⁻, O₂/H₂O, H₂O₂/H₂O, Cl₂/Cl⁻, Br₂/Br⁻, I₂/I⁻, F₂/F⁻,
  Cr₂O₇²⁻/Cr³⁺ and Hg₂²⁺/Hg. Example: Cl₂/Cl⁻ at a(Cl⁻) = 0.1 is 1.420 V, not 1.390 V. Metal/metal-ion couples and
  values at activity 1 do not change.
- **Reactions with NO₂ and other radicals (NO, ClO₂).** The oxidation numbers were read from one resonance structure and
  gave N +3 in NO₂. Cu with nitric acid to NO₂ then had 4 transferred electrons instead of 2, and half the cell
  voltage. It now gives n = 2 and E° = 0.44 V.
- **pKa of 2-propanol, DL-alanine, isobutyric acid, thioacetic acid and succinic acid.** Their lists held constants of
  other ligands whose names end in the substance name, such as "…iminodi(2-propanol)". Those are gone.
- **Speciation with sulfate:** the charge of the free ligand is −2, not −1. This changes the reported charge rest only.

**New:**

- **Oxidation numbers in complexes and salts of known ligands:** [Cu(S₂O₃)₃]⁵⁻, Ni(C₄H₇N₂O₂)₂, K₄[Fe(CN)₆], 42 ions and
  ligands with charges after the IUPAC Red Book. Precipitations with such ligands are no longer taken for redox
  reactions.
- **Half-reactions with a precipitate or complex:** Cu²⁺ + I⁻ + e⁻ → CuI (0.86 V), AgCl + e⁻ → Ag + Cl⁻ (0.222 V).
- **Ten more standard potentials** (Bratsch 1989): seven nitrogen couples from nitrate to ammonium, tetrathionate/thiosulfate,
  triiodide/iodide and iodate/iodine.
- **Masking ligands in speciation:** tartrate, thiosulfate, halides and other ligands were not found or were refused.
  About 50 common names now lead to the ligand in NIST SRD 46.
- **Ionic strength in speciation:** the constants measured at that ionic strength are used, otherwise the nearest ones,
  converted with the Davies equation up to 0.5 mol/L. The page, the report and the values name the table value and its
  ionic strength. The calculator functions `pKa`, `lgK`, `Ksp` and `pKsp` take the ionic strength as a last argument.
- Solubility of sparingly soluble acids themselves, such as dimethylglyoxime.
- The shared function for redox titration curves counts particles: 2 thiosulfate per triiodide, 6 Fe²⁺ per dichromate.

## [0.9.29] – 2026-12-09

Zugversuch 1.10.2.

- **Zugversuch: a flat fit line is flat on every system.** For constant load values the straight-line fit returned
  a slope of about 1e-17 instead of 0 on Linux. Rounding decides the sign, depending on the maths library. The
  analysis then took it as a rising line and put the foot point at t0 = −q/k ≈ 10¹⁷ s, where Windows gave the first
  measured point and note 4.3. A slope whose rise over the fit window is below 10⁻⁹ of the values is now zero.
  Results of real curves do not change.
- Hub tests: the spell and routes tests stop their test hub with SIGTERM outside Windows, where `taskkill` does not
  exist. The spell test had crashed on Linux on hub output arriving after the stop.
- The Linux CI job passed every other suite on Ubuntu 24.04: the SDK and 10 of 11 module suites, plus 22 of 23 hub
  tests. These two fixes cover the rest.

## [0.9.28] – 2026-12-09

No module version changes; no result changes.

- **Linux setup in the README, as tested.** The CI job ran the README's Linux steps on a fresh Ubuntu 24.04. All
  modules started and all templates compiled, but `python3 -m pip install -r requirements.txt` was refused
  ("externally-managed-environment", as on Debian 12 and Ubuntu 23.04 or newer). The README now installs the Python
  packages into a virtual environment and gives the `apt install` line for Node.js, Python and the TeX Live packages
  the templates need (including `lmodern`, which is a separate package). It also explains the `pdfjs-dist` engine
  warning with Node.js 18, which is harmless. The CI job follows the README word for word.
- **No font warnings on Linux.** Report figures asked for DejaVu with Arial or Times New Roman behind it. DejaVu ships
  with matplotlib and is always used, but matplotlib logged "Font family … not found" for every missing font on
  every drawing. The unused names are gone, and the figures are unchanged.
- CI: the Linux test log shows each suite's last lines and every failing test in full, and the job summary names
  the failing suites.

## [0.9.27] – 2026-12-09

No module version changes; no result changes.

- **Linux checked in CI.** A new job runs the README's Linux steps word for word on a fresh Ubuntu 24.04 (Node.js and
  Python from apt, TeX Live), then starts every module through the hub, compiles every template and runs all test
  suites. Until it has passed, the README keeps "not tested yet".
- **`scripts/module-check.js`**: starts every analysis module through the running hub and checks that each answers
  (`node scripts/module-check.js`, exit code 1 when one does not).
- **Hub start on Linux and macOS**: `--open` on a system without `xdg-open` now says to open the address by hand
  instead of printing an error trace; when TeX is missing, the start message names TeX Live / MacTeX and
  `FOLIO_TEX_BIN` instead of `setup.ps1`.
- `docs/VALIDATION.md`: the counts of sources with confirmed catalogue details (253) and of sources not reached (156)
  are now computed from the public source records; 0.9.25 had written 251 and 158.

## [0.9.26] – 2026-12-07

Every analysis module gets a patch version, because legends and labels in its report figures can move: Datenaufbereitung
0.9.1, Diagramme 0.1.1, Elektrochemie 0.4.2, Elementrechner 0.21.1, FTIR 1.11.1, Mikroskopie 1.9.1, Rechner 1.17.1,
TGA 0.20.2, Werkstoffe 0.20.3, Zugversuch 1.10.1. No calculated value changes.

- **CP-1, the first full completeness run** (`docs/completeness/CP-1.md`): every report figure of every module checked
  against G-1 to G-7, G-12 and G-15, every calculation against C-9. Misses not fixed here are tickets CP-4 to CP-11 in
  `docs/COMPLETENESS.md`.
- **Legends never cover data** (G-3). A legend inside a plot that lies over drawn data now goes below the x axis in
  every report figure (`labstyle.clear_legends`), unless the user placed it. Before, only legends drawn with
  `labstyle.legend(below=…)` moved, so most modules kept their legends over the curves.
- **No label runs over the plot or over another label** (G-4). In every report figure a label inside the plot that runs
  over its frame comes back inside (a label wider than the plot gets a smaller font first), and value labels that lie
  on each other are moved apart or stacked (`labstyle.fit_texts`), unless the user switched spreading off or the module
  declared the figure with `spread=False` (`add_figure`/`add_panel` now default to `spread=None`: only overlapping
  labels move; `True` still spreads every label). Zugversuch's
  own exports (PNG files, image appendix, graphic PDF report) do the same; TGA's composition bar legend goes below the
  axis instead of over the tick labels.
- **Measured, not reviewed.** `labstyle.layout_faults` finds these faults in a drawn figure, and `tools/layout_check.py`
  runs it over every figure a module's test suite saves. Result after this change: 119 of 121 figure kinds clean; the
  rest are listed in CP-11.
- **Inputs named with the result** (C-9): Elementrechner titration text gives the start volume of the result (it took
  the page's value), the temperature and pK_w; Diagramme fit text gives the x range and the left-out rows; Rechner
  fit text says "unweighted".
- The Elementrechner golden files are regenerated: the titration sentence above, and the publisher of Cox et al. (1989),
  "Hemisphere Publishing Corp., New York", changed in 0.9.25 without regenerating them (Elementrechner's golden test
  failed on 0.9.25).
- Tests: `sdk/python/tests/test_layout_faults.py`.

## [0.9.25] – 2026-12-07

Werkstoffe 0.20.2 (two galvanic-series rows and one PREN window corrected, so galvanic couples with AISI 316 active or
copper and the classification of alloys with PREN 27 to 28 can change), Elektrochemie 0.4.1 (OCP methods text).

- **Werkstoffe: no "Mehr" menu.** The Testing group shows all its tools as tabs (XRD, Härte, Ermüdung, Weibull,
  Bruch, Korrosion, Kriechen), so the corrosion tool is no longer hidden; the Structure group shows Stahl the same way.
  The corrosion tool stays in Werkstoffe only (decision 2026-12-07, IN-15 closed without a move).
- **Werkstoffe and Elektrochemie: the right-hand panel is no longer cut off** (fix). The page grid had no column
  width, so long file names in the header widened the page past the window and pushed the panel off screen; the
  identification and comparison tables of the corrosion view were also wider than the panel. The page now keeps one
  column no wider than the window, and those two tables wrap their headers and names.
- **Corrosion sources checked** against the publisher's catalogue and, where the original is not open, against
  accessible sources that reproduce it (application notes, papers, tables). New check level `accessible` in
  `labcalc.source_checks`, shown as "Catalogue and accessible reproductions" in `docs/SOURCE_CHECKS.md`; it removes
  the † mark and counts as partly checked in the compendium. The † mark is removed from ASTM G59, G150, ISO 17475 and
  from the identification note; it stays for Revie & Uhlig (2008) and ISO 15156-3 (IN-16).
  - Corrected values: galvanic series, AISI 316 active −0.46 to −0.33 V vs SCE (was −0.54 to −0.43 V, the Ni-Resist
    row) and copper −0.37 to −0.30 V (was −0.57 to −0.30 V); PREN window of the high-alloy class from 27 (was 28;
    1.4438 starts at 27.4); the zirconium E_b note gives SCE and Ag|AgCl values; the 1.4016 modulus note no longer
    quotes the austenitic 193 GPa.
  - Corrected records: Eun (2020), Grubb, DeBold & Fritz in ASM Handbook 13B (was cited as the handbook editors),
    Wagner & Traud (DOI), Stern & Geary (issue), ASTM G1 and G102 (designations), NORSOK M-001 and EN 10088-1
    (withdrawn, current editions named), Sawyer (1995), Revie & Uhlig (2008), Pourbaix (1974), Vanýsek (CRC 81st ed.),
    Pavlishchuk & Addison, Kawashima (2023), Jaworska (2021).
  - Corrected texts: R_p is the slope at i = 0 (ASTM G59), fitted here within ±10 mV; the Stern–Geary constant cites
    Stern & Geary; the OCP waiting time is cited to ASTM G59 (5 and 55 min) and the drift limit is named a rule of the
    tool (no accessible copy of ISO 17475 gives a waiting time); the passive-range limits, the 100 µA/cm² breakdown
    default, the +1 V limit, the factor-two transient rule and the area-weighted coupling are named rules of the tool.
    SCE 0.2412 V cites Bard only; the copper and zinc PREN rows no longer cite ASTM G82.
- Tests: `test_galvanic` (corrected rows), `test_kompendium_kb` (new level), `test_ocp` (OCP sources).

## [0.9.24] – 2026-12-07

Elektrochemie 0.4.0, Werkstoffe 0.20.1 (its electrochemistry sections get the same report text changes; the OCP figure
code moved to the SDK, its output is unchanged).

- **Elektrochemie: open-circuit potential files are evaluated** (fix). A record with time and potential and no current,
  such as an Autolab NOVA OCP export, was read correctly as an OCP record but then refused with "Technik nicht erkannt"
  (in German on the English page too), because the tool had no OCP mode. The new mode "Ruhepotential (OCP)" gives
  E_OCP over a settable averaging window, the drift against a settable limit (ASTM G59, ISO 17475), the shape of the
  record and a chosen reference electrode, which the axis, the values and the report name. It uses the same
  evaluation as the Werkstoffe corrosion tool; the OCP figure and its parts moved from Werkstoffe into the SDK package
  `labechem`, so both modules draw the same figure. Report: figure with parts, data item `ocp-daten`, values with
  equation or kind (group "Open-circuit potential"), methods text with window, limit, sources and electrode. E_OCP and
  the drift go to the project index. Error messages of the tool now follow the page language.
- **Elektrochemie report texts:** the Levich, Randles–Ševčík and exchange-current results name the inputs they were
  computed with (c, A, n, T, ν); the capacitance unit is written `$\mu$F/cm$^2$` instead of a raw µ. The
  thermoneutral and reversible voltage marks of the polarisation figure cite Cox et al. (1989).
- Tests: `modules/elektrochemie/tests/test_ocp.py` (synthetic NOVA-layout record, `labechem.synth.ocp_item`).

## [0.9.23] – 2026-12-06

Process only, no module output changed (module versions as in 0.9.21).

- **Feature completeness check** (`docs/COMPLETENESS.md`), run with the integration check on every change: checklists
  for graphs (G), calculations (C), imports (I) and report sections (R), a comparison with sibling features in every
  module, and addenda that turn a correction fitting several features into a checklist item checked everywhere.
  `test_completeness_doc` keeps the file sound and requires proof of the figure data (G-8) per module. Open: CP-1 (first
  full run over every figure and calculation), CP-2 (figure-data tests for Rechner, Diagramme, Datenaufbereitung),
  CP-3 (raw-character tests over every module's `.tex` files).

## [0.9.22] – 2026-12-06

Tests only, no module output changed (module versions as in 0.9.21). IN-13: the Elementrechner golden files now hold
the two data items of IN-11 (`dg-t-daten`, `titration-daten`); they were regenerated with the optional reference data
installed and differ from 0.9.21 only by these additions.

## [0.9.21] – 2026-12-06

Integration tickets IN-10 to IN-12 (`docs/INTEGRATION.md`); IN-13 stays open.

- **Data behind every figure in every module** (IN-11). FTIR: library search, band fit (data, fit, each band,
  baseline, residual), mixture, comparison. Mikroskopie: grey histogram, size distribution with Q0/Q3, comparison
  distribution, image comparison. Elementrechner: ΔG(T), titration (every curve and point drawn), deviation, decay chain,
  speciation, Arrhenius/Eyring, reaction order, simulation, and a "Daten" switch in the report dialog. Werkstoffe:
  crystal lines, XRD peaks, Williamson–Hall, Nelson–Riley and reference lines, phase diagram lines and cooling, laminate
  stresses, Haigh, rainflow, damage, critical crack length, Hall-Petch, Larson–Miller, Norton, structure path and the
  info board charts. Drawings without plotted points (micrographs, unit cells, sketches) have none; each module's
  `test_figure_data.py` fails on a new figure until it is given data or listed as a drawing.
- **LaTeX characters** (IN-10, IN-12). TGA writes `\textdegree{}` instead of a raw ° in its tables, values, texts and data
  labels. `tex_escape` writes `\textbar{}` for `|`, which pdfLaTeX otherwise sets as a dash (`E vs. Ag|AgCl` in the
  korrosion axis labels).
- Elementrechner `module.json` lists the figures and data it has written for a while.
- Open (IN-13): the Elementrechner golden files lack the two new data items, because the optional reference data
  needed to regenerate them is not installed on the build machine.

| Component | Version |
|---|---|
| TGA | 0.20.1 |
| FTIR | 1.11.0 |
| Mikroskopie | 1.9.0 |
| Elementrechner | 0.21.0 |
| Werkstoffe | 0.20.0 |
| Elektrochemie | 0.3.1 |

## [0.9.20] – 2026-12-06

Cross-module integration tickets IN-1 to IN-9 (`docs/INTEGRATION.md`, sections 4 and 5).

- **Data behind every figure** (IN-4, IN-9). New `labsection.Sec.curve`. Elektrochemie writes a data item per figure
  (CV, Randles–Ševčík, Levich, Koutecký–Levich, impedance for Nyquist and Bode, cycles, dQ/dU per branch, Cottrell,
  polarisation, power density). TGA adds them for library search, mixture, composition, DTG separation, DSC,
  kinetics (conversion and E_a) and the overlay; Zugversuch for the linear fit, deviation, comparison field,
  candidates, load peaks and their fit, the series overlays and the key values. The CSVs reach the export and Diagramme.
- **Datasets in Elektrochemie** (IN-3): File ▸ "Messreihe aus Datensatz" and the overview import. The columns of a
  Datenaufbereitung dataset are given the roles E, I, t, cycle, f, Z', Z'', Q, converted with the dataset's units and
  read like a data file. FTIR, TGA and Rechner already took datasets (the first audit had missed it).
- **Fix: Werkstoffe dataset import** answered 500 for every real dataset (`/api/dataset/columns` read the columns as
  attributes); its only test used an unknown id.
- **One corrosion rate for the suite** (IN-5): `labcalc.corrosion.g102_rate` and `equivalent_weight` (ASTM G102), used
  by Werkstoffe; it agrees with Rechner's Faraday equation `wk_corr_rate` within 0.2 %. Werkstoffe also indexes E_corr,
  Elektrochemie the first-cycle discharge capacity.
- **One set of atomic weights** (IN-6): TGA stoichiometry uses `labcalc.chem.molar_mass` (the same numbers as the
  Elementrechner) instead of its own table; results are unchanged for every formula it uses.
- **Values between modules through the project index** (IN-1, IN-2, IN-7, IN-8): Mikroskopie indexes the mean intercept
  length, G and phase area fractions; Zugversuch also R_p0,2 (only from an extensometer on the specimen). Werkstoffe
  takes them into Hall-Petch and Weibull cells, and shows an indexed grain size next to the XRD crystallite size with
  the note that the two measure different things. Elektrochemie takes area, concentration, n, T and scan rate from the
  index. The Elementrechner value drawer offers titration results as c_a, V_a, c_b, V_b, the symbols of Rechner's
  `ch_titration`.

| Component | Version |
|---|---|
| Elektrochemie | 0.3.0 |
| Werkstoffe | 0.19.5 |
| TGA | 0.20.0 |
| Zugversuch | 1.10.0 |
| Mikroskopie | 1.8.1 |
| Elementrechner | 0.20.1 |

Tests: SDK 1399 (+5 `test_corrosion_g102`), Elektrochemie 14 (+2), TGA 173 (+5 `test_figure_data`), Zugversuch 236
(new `test_figure_data`; golden files gained the new items only), Werkstoffe 379 (+1 `test_dataset_columns_and_table`).
Open from the same check: IN-10 (raw ° in two TGA data labels), IN-11 (figure data in FTIR, Elementrechner, Mikroskopie
and the other Werkstoffe tools).

## [0.9.19] – 2026-12-06

- **Werkstoffe 0.19.4: concrete pore solution with chloride** (ticket EC-12). New window set "Betonporenlösung mit
  Chlorid (pH 12,5-13, etwa 0,6 M Chlorid)" with a carbon-steel block (E_corr −0.62 to −0.41 V vs SCE, i_corr 0.4
  to 15 µA/cm²) from the uninhibited samples of three open-access studies (Materials 15 (2022) 7644, Molecules 27
  (2022) 8776, Materials 15 (2022) 7429; table values, check record in the block). Passive range and breakdown are
  not scored there (the scans cover only ±0.2-0.25 V around the open-circuit potential).
- The chloride set now documents, in its note, what it covers: natural and artificial seawater (two carbon-steel blanks
  checked, inside the window, one i_corr at its edge), 0.1 M NaCl (pitting potentials about 30-80 mV higher, derived
  from the chloride slope, not measured) and deaerated chloride (i_corr at the lower edge; no separate set).
- Report text: the Tafel methods sentence writes $E$ over $\lg|i|$ in math mode (a raw | printed as a dash in some
  LaTeX font encodings), and a signature table with one class says "1 Klasse" / "1 class".
- Tests: `test_polarisation.test_concrete_pore_solution_with_chloride` (+1),
  `CorrCreepTest.test_concrete_pore_solution_report_text` (+1).
- Searched without an accessible table (EC-12, 2026-12-06, Europe PMC open-access full texts): 1 M NaOH, phosphate
  buffer pH 7 at room temperature, chloride-free pore solution (one study only), deaerated E_corr, temperature bands
  for stainless pitting potentials.
- EC-12 is closed with this release (decision 2026-12-06). These items get no set from the literature, nor do Ni and
  Ti in acid or Co-Cr-Mo and NiTi in physiological solution. They are added when a lab supplies its own measurements,
  as own classes in the Bibliothek (EC-13).

## [0.9.18] – 2026-12-05

- **Werkstoffe 0.19.3: two more electrolytes and zirconium in the corrosion classification** (tickets EC-11, EC-12).
  New window sets "Schwefelsäure 0,5 M (1 N)" (carbon steel, 304, 316, copper) and "Physiologische Lösung (Hank,
  PBS), 37 °C" (316, titanium), each block with its own `check` record of the open-access studies it was compared
  with (table values converted to SCE). New class zirconium (chloride: E_corr, i_pass, E_b, i_corr from Jaworska et
  al., Materials 14 (2021) 3172, Table 7). The i_corr window of zinc in chloride now starts at 0.3 instead of
  5 µA/cm² (Guo et al., Materials 17 (2024) 1512). The select on the page offers the new electrolytes; the ranking
  takes only the classes that have a block for the chosen electrolyte.
- `identify`: a window the data leave empty (`null`) is now "not scored" for passivity and transients as it already
  was for the other features, never "outside". No source in the new sets reports transient counts.
- Results can change for zinc in chloride (wider i_corr window) and in chloride rankings (one more class). Other
  electrolytes now rank classes instead of returning none.
- Sources: `jaworska2021` in `source_checks.json` (level "values", match) and in the Werkstoffe bibliography;
  `docs/SOURCE_CHECKS.md` regenerated. Tests: `test_polarisation` (+2).
- Not added (EC-11): the alloy splits that the accessible studies cannot tell apart within the tolerances (cast
  iron and weathering steel, Ti grades, Al 2xxx/7xxx and cast Al-Si, Mg AZ31/AZ91, Zn coatings), and Co-Cr, Sn, Pb,
  Ag, Au without accessible data in 3.5 % NaCl. Not added (EC-12): nickel and titanium in acid, Co-Cr-Mo and NiTi
  in physiological solution (values not verified against a table).

## [0.9.17] – 2026-12-05

- **Bibliothek 0.2.3: corrosion classes** (closes ticket EC-13). New entry type "Korrosionsklassen": one class in one
  electrolyte with metal, passivity, breakdown, transients and the windows E_corr, i_pass, E_b, i_corr, β_a, β_c as
  "from … to" values with units, on the scale of any reference electrode in the table. A source is required; a half
  or reversed window and unknown options are refused on saving. Entries with the same name form one class with one
  block per electrolyte.
- **Werkstoffe 0.19.2:** the Korrosion tool ranks the library classes with the classes of the page (converted to
  SCE, marked with * and their source in the ranking and report text). `lib_classes: false` in a request leaves them
  out. Without library classes the results are unchanged. A report refresh reads the library as it is then, as for
  own crystal phases.
- SDK: `labentry.corrclass_block`/`corrclass_rows`, `labassist.FIELDS["corrclass"]`, `lablib` type and match key,
  `polarisation.set_library_classes`/`library_classes`. Tests: `test_library_corrclass` (+5) and
  `CorrCreepTest.test_own_classes_from_the_library` (+1).
- Ticket EC-14 marked done as far as the accessible data allow (no code change).

## [0.9.16] – 2026-12-05

- **Elektrochemie 0.2.0: rotating disk electrode** (closes ticket EC-10). In the CV/LSV mode, a table of rotation
  rates with the limiting current i_L and/or the current i at one potential, and the kinematic viscosity ν.
  **Levich:** D from the line i_L against ω^½ (needs c). **Koutecký–Levich:** i_k and B from 1/i against ω^−½
  (at least three rows); when 1/i_k is below 2 % of 1/i the currents count as diffusion limited and no i_k is given
  (a rule of this tool, stated on the methods page). Views "Levich" and "Koutecký–Levich" with values bound to their
  keys, report figures, methods and results text, and every value with its equation (group "Rotating disk
  electrode"). The views and values appear only with rows, so existing results and reports are unchanged.
- SDK `labechem`: `tool._rde`, `figures.fig_levich`/`fig_kl`, `parts.levich`/`kl`, `values._rde`,
  `synth.rde_rows`/`synth.RDE`. Tests: `test_labechem.RotatingDiskTest` (+4: D, i_k and B recovered to six digits,
  partial rows and refused input, report values in German and English); module tests and the Werkstoffe parity
  check include the RDE case.
- **Werkstoffe 0.19.1:** the compendium explains the two new views (Levich and Koutecký–Levich equations with their
  source, and the 2 % rule as program behaviour), so every view of the shared electrochemistry code keeps its entry.
- Hub tests (`tools/test_*.js`, 23 files) run and pass, including the `syncModel` cases added in 0.9.15.

## [0.9.15] – 2026-12-05

- **New module Elektrochemie 0.1.0** (ticket EC-10). CV with Randles–Ševčík, impedance with circuit fit, cycling with
  fade and dQ/dV, chronoamperometry (Cottrell) and fuel-cell or electrolyser polarisation curves, from EC-Lab, Gamry,
  NOVA, CHI, PalmSens, Arbin and Neware text exports. It computes with the same SDK code as the former Werkstoffe tool
  (`labechem`), so a file gives the same numbers in both (parity test over all five synthetic files). Report sections
  keep the section name `elektrochemie`, so value keys such as `elektrochemie-Epa` stay the same. Unreadable files are
  refused on load with their reason. Page with environments, overview, values window, report sending and figure view;
  legends move to a free corner or below the axis, labels stay inside the plot.
- **Taking over work from Werkstoffe:** "Aus Werkstoffe übernehmen" lists the Werkstoffe environments of the project
  that hold electrochemistry. It copies the files, inputs and view of the chosen one into a new environment of the
  module. The Werkstoffe folders are only read (test: byte-for-byte unchanged).
- **Werkstoffe 0.19.0:** the tool "Elektrochemie" leaves the rail, tabs and menu. An environment last left on it, or
  an `.mpt`/`.DTA` file opened in Werkstoffe, shows a notice with a link to the module. Saved inputs stay, and the
  server keeps the tool, so old reports with electrochemistry sections still refresh with the same value keys (new
  test with a mixed corrosion and electrochemistry report). Results are unchanged: the report bundles of every
  Werkstoffe test case are identical before and after (figure PDFs vary between runs of the same code).
- **SDK:** `labsection` gains the module side of a report (`build_bundle`, `call_tool`, `check_request`,
  `name_section`), so a module that hands its sections to the SDK needs no copy of the Werkstoffe loop. `labechem`
  gains `views.annotate`/`views.shown` and `synth` (synthetic test files shared by both modules). `test_rules` now
  also reads the shared section code a module imports. The overview and import windows name the module.
- **Fix, all modules:** the library sync note took a module's whole `/api/meta` for the sync report whenever files
  were loaded (`items`), and could show "N entries are not used here" listing measurement files (`labcore.syncModel`).
  New case in `tools/test_lab_web.js`; not run here (no Node on this machine).
- Open in EC-10: a rotating-disk mode (Levich, Koutecký–Levich) in the module.

## [0.9.14] – 2026-12-05

- **Report framework and electrochemistry in the SDK** (ticket EC-10, first of two steps towards the module
  Elektrochemie). New `sdk/python/labsection.py`: the section (`Sec`), value catalogue (`Cat`), figure parts (`Parts`),
  `ToolError`/`field`/`thin` and the text helpers that Werkstoffe had on its own. New package `sdk/python/labechem`:
  the electrochemistry tool, report section, values, figures, parts and views, moved from Werkstoffe without a change
  of logic. `labstyle` gains the figure helpers `fixed`, `sig`, `axes`, `part_on`, `part_extra`, `put`, `key_rows`,
  `legend`. Werkstoffe imports all of it under the old names; its interim tool "Elektrochemie" works as before.
  Proof: the report bundles of every Werkstoffe test case (German and English, 193 items each) are identical before and
  after the move (values, LaTeX texts, figure parts, captions).
- **Corrosion classes for Cu and Ni alloys** (EC-11): not added. Accessible papers (aerated 3.5 % NaCl, room
  temperature) give E_corr and i_corr from single studies only and no passive current, breakdown potential or
  transients for brass, Cu-Ni 90/10 and 70/30, nickel-aluminium bronze, C-276, 625 and Monel 400 (decision
  2026-12-05). Own classes (EC-13) can carry the lab's own reference curves.
- **Report figures: legends below the axis are no longer cropped** (8876150). The default figure path of `labbundle`
  calls `labstyle.legends_below` before saving; before, a legend set under the axis was cut out of every report PNG/PDF
  of every module (test `test_bundle_legend_below`).
- **Corrosion report fixes from a full export of real NOVA data** (8876150): electrolyte and reference names are
  escaped (a raw % from "3,5 %" cut the methods text); the overlay table head is plain text (it was double-escaped);
  the overlay and coupling axes name the reference electrode ("E vs. Ag|AgCl [V]"); shorter class names in
  `corrosion_signatures.json`.
- **Werkstoffe Korrosion exports the curve data behind every figure as CSV** (464c8bf): polarisation curve, OCP,
  reference curve, compared curves, coupled electrodes, CPT ramp; the potential column names the reference electrode.
- **Export** (8876150): report ids with spaces are exported (before, only one of three reports made it); German
  plain-text values use the localised LaTeX form; `\cdot`, `\beta`, `\mu` and similar render as symbols in the
  plain-text view of an equation.

| Component | Version |
|---|---|
| Werkstoffe | 0.18.1 |

All other modules are unchanged from 0.9.13. Tests: SDK 1379 (+9: `test_labsection`, `test_labechem`; +1: `test_bundle_legend_below`),
Werkstoffe 375 (unchanged).

## [0.9.13] – 2026-12-05

- **Corrosion classification: passive-range width** (ticket EC-14). Without a reference electrode the potential
  windows could not be scored at all; now the width E_b − E_corr, which does not depend on the scale, is scored against
  the window that follows from each class's E_corr and E_b windows. With a known reference it is not scored (E_corr
  and E_b count themselves). New column "Breite" / "width", weight field, report sentence.
- **Corrosion classification: Tafel slopes** (EC-14). β_a and β_c of the Tafel fit are scored against `ba`/`bc`
  windows of a class (edge factor 1.5). The bundled classes carry no such windows: accessible papers (aerated 3.5 %
  NaCl, room temperature) scatter more within a class than between classes (carbon steel β_a 22–259 mV/dec, copper
  β_c 15–544 mV/dec, no usable zinc value); the evidence is listed in the Werkstoffe methods page. Own classes may
  carry slope windows from the lab's own reference curves. i_pass at a fixed potential was not added (same reason).
- **2507 / high-alloy class:** the transpassive limit stays at 1.0 V vs SCE (decision 2026-12-05), although 2507 can
  break down transpassively from about +0.90 V.

| Component | Version |
|---|---|
| Werkstoffe | 0.18.0 |

All other modules are unchanged from 0.9.12 (SDK `labcalc.polarisation` changed). Tests: Werkstoffe 375 (+1), SDK 1369 (+4; two of them came with
the EC-11 commit dd5ca18 and had not been counted).

## [0.9.12] – 2026-12-05

- **Datenaufbereitung: electrochemistry files and columns** (ticket EC-10). BioLogic EC-Lab (`.mpt`) and Gamry
  (`.DTA`) exports open directly (through `labcalc.echem_files`; potential, current, time, frequency, impedance and
  charge in V, A, s, Hz, Ω and mAh, several Gamry curves numbered in a `cycle` column). In these files and in any
  table whose column names say so (NOVA `WE(1).Potential (V)`, `Ewe/V`, `<I>/mA`, `Freq/Hz`, `Z'/ohm`, …) the first
  guess gives each such column its symbol (E, I, t, f, Z_re, Z_im, Q), quantity kind and unit, takes the
  controlled quantity as x (E for a sweep, t for an open-circuit record, a transient or a cycler, f for impedance)
  and groups by the cycle number. The page says what it recognised. A table is taken as electrochemistry only
  with potential and current, with frequency and both impedance parts, or with a name only potentiostat software
  writes; "U" over "t" stays an ordinary table. The dataset schema is unchanged (roles x/y/group, symbol, kind).

| Component | Version |
|---|---|
| Datenaufbereitung | 0.9.0 |

All other modules are unchanged from 0.9.11. Tests: Datenaufbereitung 197 (+9; the count in
VALIDATION had lagged by 3).

## [0.9.11] – 2026-12-05

- **Export from the modules** (added): overview → Exportieren opens `/export`, laid out like the report import
  (module → environment → figures, tables, data sets, values, texts, across any number of environments). One ZIP per
  export: per environment figures (PDF + PNG), tables (LaTeX + CSV read from the tabular), data (CSV), values
  (CSV/JSON/`values.tex` with equation, unit, sources), texts (LaTeX + plain text with the values filled in), the
  original measurement files with SHA-256, `refs.bib`, `bundle.json` and `INHALT.md`; at the top `LIESMICH.md`, all
  sources once (`quellen/literatur.bib`, `quellen.md` with where each is used) and `manifest.json`
  (`folio-lab-export/1`, size + SHA-256 of every file). `server/exporter.js`, `POST /api/export/zip`.
- **Import from Folio** (fixed): values that carry their own kind (input, count …) were listed as plain rows instead
  of with the values (`server/folio.js` describe kept the value kind in the piece kind; now `vkind`).
- **Corrosion classes (EC-11, stainless part):** the stainless steels are split where the published data separate them:
  304/304L/321 (one class: same-lab data show no difference a polarisation curve resolves), 316/316L/316Ti, the
  chromium steels 430/409/420/17-4PH, martensitic 410/416 as a class of its own (pitting breakdown below −0.1 V vs SCE),
  and one high-alloy class for 2205, 2507, 254 SMO, 904L and 317L (no pitting below the transpassive range at room
  temperature; a typed composition (PREN) separates them further). Twelve classes instead of eleven. Windows adjusted
  from accessible papers, listed per class under check: 316 E_b up to 0.60 V, chromium-steel E_b from −0.10 V,
  high-alloy i_pass up to 10 µA/cm². The chloride note now gives about 10–25 mV lower pitting potentials in 1 M NaCl;
  this is interpolated from same-lab chloride series, not measured. 444 and 904L have no accessible room-temperature
  data. (SDK data `corrosion_signatures.json`, `source_checks.json`.)
- **Werkstoffe: several samples in one figure** (ticket EC-5, its last open part). The Korrosion tool has a new block
  "Mehrere Proben in einem Bild": up to eight further stored polarisation curves, each with its own area, are
  evaluated exactly like the sample (forward branch, the same Tafel windows and the same breakdown criterion) and drawn
  together with E_corr of each curve marked. The page and the report list E_corr, i_corr, β_a, β_c and E_b per curve
  and give the mean and standard deviation of E_corr, the geometric mean of i_corr with its scatter factor (mean and
  standard deviation of lg i_corr) and the mean and standard deviation of E_b over the curves that break down. Equal
  file names are numbered. View "Mehrere Proben" with its compendium entry; report values carry their equations.
- **Werkstoffe:** the reference-curve comparison (EC-13) now uses the same per-curve evaluation as the overlay; its
  results are unchanged.

| Component | Version |
|---|---|
| Werkstoffe | 0.17.0 |

All other modules are unchanged from 0.9.10 (the export is part of the hub). Tests: Werkstoffe 374 (+7); hub scripts 23 (new: `tools/test_export.js`; the count in VALIDATION had lagged by one).

## [0.9.10] – 2026-12-05

- **Werkstoffe: mass-loss coupons and cathodic protection on the page** (ticket EC-6). The Korrosion tool has two new
  optional blocks. "Massenverlust (Coupons, ASTM G1)": the mass loss of one or more coupons with area, exposure time
  and density (own field or the metal chosen above) gives the corrosion rate in mm/a and mpy and the mass loss rate in
  g/(m²·d), with mean, standard deviation and relative standard deviation of several coupons; with a rate from i_corr
  the page shows the ratio and warns beyond a factor of 3. A repeated-cleaning curve (G1 §7.1.2) gives point B, which
  is used as the mass loss when no coupon values are typed. "Kathodischer Schutz (DNV-RP-B401)": protected area,
  design life, climate, depth, coating category and anode give the current demand (initial, mean, final) and the net
  anode mass. Both blocks write report paragraphs with their standard and values with equations; inputs and table
  values are marked as such.
- **Werkstoffe: polarisation curve of a fuel cell or water electrolyser** (ticket EC-10). The tool "Elektrochemie"
  has a fifth mode, "Polarisationskurve": a file with cell voltage and current (or current density) and the active
  area gives the curve in A/cm² with the fitted model, the power density curve with its maximum (fuel cell), the
  exchange current density from the fitted E₀ and the reversible voltage, and the voltage and efficiency (against the thermoneutral
  voltage, HHV basis, and against the reversible voltage) at a reference current density. The fuel cell is fitted with the model of Kim et al. (1995)
  U = E₀ − b·lg i − R·i − m·e^(n·i), the electrolyser with U = E₀ + b·lg i + R·i; the reversible and thermoneutral
  water voltages at the cell temperature come from the CODATA key values. Report values carry their equations; the
  report cites the model and the thermodynamic data.
- **SDK `labcalc.polcurve`:** `water_voltages(T)`, `fit_fuelcell` (variable projection over the exponent n; the linear
  parameters are kept non-negative, a term that would turn negative is set to zero and the rest refitted, and the
  mass-transport term is left out when it is negligible), `fit_electrolyser`, `exchange_current`, `power`, `at_current`; sources `kim1995`, `larminie2003`.

| Component | Version |
|---|---|
| Werkstoffe | 0.16.0 |

All other modules are unchanged from 0.9.9. Tests: Werkstoffe 367 (+19), SDK 1365 (+7).

## [0.9.9] – 2026-12-05

- **Elementrechner: tool "Elektrochemie"** (tickets EC-3 and EC-8, the Elementrechner tab). A new tool under
  "Reaktion und Kern" with five parts: **reference electrodes** (a potential converted between any two of the 15
  electrodes, with temperature coefficients where sourced and the pH for RHE), the **Nernst equation** for any of the
  47 couples with typed activities, pH and temperature, a **cell from its diagram** (`Zn|Zn2+(0.01)||Cu2+(1)|Cu`:
  both half cells by Nernst, cell voltage, n and Δ_rG), a **battery on paper** (a balanced lithium-ion cell from two
  rows of the materials table, or the theoretical capacity of an active material from its formula, with the specific
  energy at a typed voltage) and **electroplating** (mass and thickness after a time, or the time for a target
  thickness, with current efficiency). Each part shows its sources; the report has the section "Elektrochemie" with
  a cited paragraph per part and every value with its worked equation. Removing the tool takes its section out of
  the report.

| Component | Version |
|---|---|
| Elementrechner | 0.20.0 |

All other modules are unchanged from 0.9.8. Tests: Elementrechner 429.

## [0.9.8] – 2026-12-05

- **Werkstoffe: Elektrochemie tool** (ticket EC-10, third part). A new tool under "Prüfen & Auswerten" opens an
  instrument file (EC-Lab `.mpt`, Gamry `.DTA`, CHI, PalmSens, Arbin, Neware, NOVA or a table), recognises the
  technique and evaluates it with the SDK engines of 0.9.6: **cyclic voltammetry** (peaks of the chosen cycle, ΔE_p,
  E_1/2, peak ratio, reversibility check, scan rate from the file, D from the anodic peak current, and D from peak
  currents at several scan rates after Randles–Ševčík), **impedance** (equivalent circuit as text, fit with standard
  errors, χ², R_ct, CPE capacitance after Hsu & Mansfeld, apex frequency, i_0 and j_0), **cycling** (capacities,
  coulombic and energy efficiency per cycle, specific capacity from the active mass, fade with the end-of-life cycle,
  dQ/dV of one cycle with peaks) and **chronoamperometry** (Cottrell line and D in a time window). Views CV,
  Randles–Ševčík, Nyquist, Bode, capacity per cycle, dQ/dV and Cottrell, each with its compendium section and
  sources; report figures with the key values at their points and legends below the plot, method text, tables and
  values with equations. `.mpt` and `.DTA` files, and any file opened while the tool is shown, go to this tool.
  The tool lives in Werkstoffe until the separate `elektrochemie` module exists. Tested with synthetic files only.
- **SDK `cycler.dqdv`:** the moving average pads the edges instead of pulling them towards zero, and a peak must fall
  by at least 5 % of the largest value on both sides within ±50 mV, so a step or a flat stretch is no longer listed
  as a peak.
- **SDK `echem_files`:** a file with only time and current (no potential column) is recognised as
  chronoamperometry.

| Component | Version |
|---|---|
| Werkstoffe | 0.15.0 |

All other modules are unchanged from 0.9.7. Tests: Werkstoffe 348 (+6), SDK 1358.

## [0.9.7] – 2026-12-05

- **Electrochemistry instrument files** (ticket EC-10, second part). `labcalc.echem_files.read` recognises the text
  exports of BioLogic EC-Lab (`.mpt`), Gamry (`.DTA`, several CURVE tables as cycles, ZCURVE for impedance),
  CH Instruments, PalmSens PSTrace, Arbin and Neware (h:mm:ss times) and Metrohm Autolab NOVA, plus any delimited
  table with a header row. It maps the columns to the roles t, E, I, cycle, f, Z', Z'' and Q, converts them to s, V, A,
  Hz, Ω and mAh, turns −Im(Z) back into Z'', and guesses the technique (eis, cycler, cv, ca, ocp, lsv). Tested with
  synthetic files in each layout; only the NOVA files have been seen from a real instrument.

No module version changes.

## [0.9.6] – 2026-12-05

- **Electrochemistry engines in the SDK** (ticket EC-10, first part; the `elektrochemie` module follows).
  `labcalc.voltammetry`: Randles–Ševčík peak current and D from i_p against √v, Cottrell current and D from a
  chronoamperogram, Levich limiting current and D from rotation rates, Koutecký–Levich kinetic current, peaks of a
  cyclic voltammogram above straight baselines (E_pa, E_pc, ΔE_p, E_1/2, peak currents and their ratio, a reversibility
  check against 2.218·RT/nF). `labcalc.eis`: equivalent circuits as strings (R, C, L, CPE, Warburg, series and
  nested parallel), impedance, a modulus-weighted complex fit with standard errors and automatic start values, CPE
  capacitance after Hsu & Mansfeld, exchange current from R_ct. `labcalc.cycler`: charge, discharge and rest
  segments, per-cycle capacities, energies, coulombic and energy efficiency, fade with the 80 % cycle (measured or
  extrapolated), dQ/dV with peaks. All tested on synthetic data; methods in `docs/methods/elektrochemie.md`.

No module version changes.

## [0.9.5] – 2026-12-05

- **Battery materials table** (ticket EC-8). `battery_materials.json` lists 24 lithium-ion electrode materials
  (14 cathodes from LiTiS₂ and LCO to LFP and LiVPO₄F, 10 anodes from Li metal and graphite to Si, Sn and LTO) with
  host formula, electrons per formula unit, average potential vs Li/Li⁺, theoretical and practical capacity and the
  anode densities, after the tables of Nitta et al. 2015 (values as commonly quoted, marked "not checked against the
  article"; every theoretical capacity is recomputed from n·F/M and agrees within 1.5 %). `labcalc.battery.cell`
  builds a balanced cell from two rows: U = E_c − E_a, Q = Q_c·Q_a/(Q_c + Q_a) on the active masses, W = U·Q, and the
  anode-to-cathode mass ratio. Rechner functions `Qmat("NCA")` and `Wcell("LFP", "graphite")`.

| Component | Version |
|---|---|
| Rechner | 1.17.0 |

All other modules are unchanged from 0.9.4.

## [0.9.4] – 2026-12-05

- **Werkstoffe, Korrosion: own classes and reference curves** (ticket EC-13). `labcalc.polarisation` checks own
  classes in the format of the bundled signature table (`validate_class`: name, source text, per electrolyte the
  windows E_corr, passive, i_pass, E_b, transients, i_corr; potentials vs SCE) and reads and writes them as JSON
  (`import_classes`, `export_classes`, format `foliolab-korrosionsklassen`), so labs can share their banks.
  `identify` ranks them after the same rules as the bundled classes; they carry a flag and their source. A stored
  polarisation table can be chosen as reference curve: it is evaluated like the sample (forward branch, Tafel
  windows, breakdown criterion) and compared by ΔE_corr, Δlg i_corr and ΔE_b (`compare_reference`, "similar" at
  50 mV, half a decade and 100 mV). On the page a fold "Eigene Klassen und Referenzkurve" (JSON field, load and
  export buttons, table and area of the reference); the Tafel view and the report figure overlay the reference
  curve (figure part "Referenzkurve"); the report gives the comparison with equations and marks own classes with *.
  The classes live in the page state and in JSON files, not yet as a Bibliothek entry type.

| Component | Version |
|---|---|
| Werkstoffe | 0.14.0 |

All other modules are unchanged from 0.9.3.

## [0.9.3] – 2026-12-05

- **Werkstoffe, Korrosion: Pourbaix diagrams** (ticket EC-7). `labcalc.pourbaix` computes the potential–pH diagram of
  Fe, Cu, Zn, Ni and Al in water at 25 °C from ΔfG° in `thermo.json` (CODATA key values, otherwise NBS 1982): per
  metal atom each species' Gibbs energy is linear in pH and E, each field is the exact convex polygon where it is
  lowest, dissolved species at a chosen activity (default 10⁻⁶), with the two water lines. The Cu and Zn lines agree
  with Pourbaix's atlas within 0.03 V; Fe differs by up to 0.07 V because the NBS ΔfG°(Fe²⁺) gives E° = −0.41 V.
  On the page a fold "Potential-pH-Diagramm" (metal, pH, activity) puts the measured E_corr, converted to the SHE
  scale with the chosen reference electrode, into the diagram and reads immunity, corrosion or passivation
  possible. New view "Pourbaix" without a legend over the fields (names inside the fields that fit, narrow fields
  listed below the report figure), report text, figure with parts, values with equations. Chloride complexes are
  not in the diagram; the report says so.
- **Analytical electrochemistry** (EC-9). `labcalc.conductometry`: cell constant from KCl standards, molar
  conductivity, Λ° of a salt or acid from 26 ionic conductivities (Kohlrausch's law of independent migration),
  Kohlrausch fit Λ = Λ° − K√c, Ostwald's dilution law with or without Λ° (K_a from the straight line
  1/Λ = 1/Λ° + cΛ/(K_aΛ°²)), conductometric end point from two straight branches with dilution correction.
  `labcalc.potentiometry`: ideal ISE slope, calibration line with % of the Nernst slope, single standard addition,
  Gran plots for multiple additions and for titrations, redox titration curve from two couples of the potential
  table (electron balance solved at each volume, E_eq = (n_a E_a + n_t E_t)/(n_a + n_t)), end point at the largest
  |dE/dV|. Rechner functions `L0`, `kKCl`, `Snernst`. The ionic conductivities and KCl values are the commonly
  quoted CRC and ASTM D1125 numbers and are marked "not checked against the printed source".

| Component | Version |
|---|---|
| Werkstoffe | 0.13.0 |
| Rechner | 1.16.0 |

All other modules are unchanged from 0.9.2.

## [0.9.2] – 2026-12-05

- **Werkstoffe, Korrosion: galvanic series and couples** (ticket EC-5). `labcalc.galvanic` with the galvanic series
  in flowing seawater (26 rows, V vs SCE, LaQue / ASTM G82 as transcribed in Calder 1995; the transcription was read
  on the web and is marked "not checked against the original"). A couple of two materials gives the anode, ΔE
  centre to centre and the worst and best case from the ranges, and the verdict against 0.15 / 0.30 / 0.50 V for a
  harsh, normal or controlled environment (Eun 2020); a cathode/anode area ratio above 1 is flagged. A second
  measured polarisation curve with its own area is coupled to the sample by mixed-potential theory (Evans diagram,
  Wagner & Traud 1938): couple potential, galvanic current, current density on the anode. New views "Kopplung" and
  "Galvanische Reihe", report text, two figures with parts, values with equations.
- **Classification: better discriminators** (EC-14, first part). Feature weights (0 leaves a feature out), the sign of
  the hysteresis from a cyclic scan (positive expected for classes with a pitting window, negative without
  breakdown) and the PREN of a typed composition against ranges computed from the EN 10088-1 composition limits of
  the grades in each class (pure-metal classes: no Cr, Mo, N). The result carries a verdict clear / unsure / weak;
  unsure when two classes stay within 0.15. The table on the page and in the report shows the new columns only
  when they were scored.
- **Cell potential from the cell diagram** (EC-3, second part): `potentials.cell_from_notation("Zn|Zn2+(0.01)‖Cu2+|Cu")`
  with activities in brackets, inert electrodes skipped, state labels ignored; Rechner function `Ecelln`.
- **Batteries and plating on paper** (EC-8, first part): `labcalc.battery` with theoretical specific capacity n·F/M,
  capacity per reactant mass, specific energy, open-circuit voltage from two couples, load voltage with the internal
  resistance, Peukert run time and electroplated thickness and time (Faraday). Rechner functions `Qsp`, `dplate`,
  `tplate`.

| Component | Version |
|---|---|
| Werkstoffe | 0.12.0 |
| Rechner | 1.15.0 |

All other modules are unchanged from 0.9.1.

## [0.9.1] – 2026-12-05

- **Werkstoffe, Korrosion: cyclic polarisation** (ticket EC-4, ASTM G61). A scan that rises to a vertex and falls
  back is split there: Tafel, passive range, breakdown and transients come from the forward branch only (before, the
  reverse points entered the sorted curve). The reverse branch is compared with the forward branch at equal
  potential in lg|j|: sign of the hysteresis, protection potential E_prot where the loop closes, E_prot − E_corr
  (pits repassivate at the free corrosion potential when E_prot lies above E_corr), E_b − E_prot, loop area in
  decade·V and µA·V/cm², and the second corrosion potential on the way down. The page draws the reverse branch and
  E_prot in the polarisation view; the report has the text, the values with equations and two new figure parts.
- **Pitting indices:** PREN from a typed composition (Cr + 3,3 Mo + 16 N after NORSOK M-001; the 30 N form and the
  W form are selectable and cited to their secondary sources), and the critical pitting temperature from a
  potentiostatic temperature ramp (ASTM G150: first temperature where |i| exceeds 100 µA/cm² for 60 s, both
  settable; shorter spikes are ignored) with its own view "Temperaturrampe" and report figure.
- **Electrode potentials in the SDK and the Rechner** (EC-3). `labcalc.potentials` with a table of 15 reference
  electrodes (SHE, RHE, SCE, NCE, Ag|AgCl in four fillings, Hg|HgO in three electrolytes, two MSE, CSE, Fc⁺|Fc in
  acetonitrile) and 47 standard potentials with isothermal temperature coefficients (Bratsch 1989; CRC only for
  couples Bratsch does not list; Bratsch's estimates flagged). Rechner functions `Eref("sce")`,
  `Econv("agcl_sat", "sce", E)`, `E0c("Cu2+/Cu")`, `Enernst("Fe3+/Fe2+", a_ox, a_red, pH, T)` and
  `Ecell("Cu2+/Cu", "Zn2+/Zn")`; the Rechner report cites the source of each electrode and couple used in a line. A
  test keeps the reference potentials of the Korrosion tool and of the Rechner identical.
- **Mass-loss coupons and cathodic protection** (EC-6). `labcalc.corrosion`: ASTM G1 corrosion rate in all units
  of §8.1.2 (mm/y, mpy, µm/y, g/(m²·h), mdd, …; g/(m²·d) derived), point B of the repeated-cleaning plot, replicate
  statistics; DNV-RP-B401 (2010) current demand and net anode mass with the default current densities, coating
  breakdown factors, anode capacities and utilisation factors. Rechner functions `CRml`, `icp`, `Mcp`.
- **Source verification** (EC-15): a test fails when a signature window or reference electrode has no source, when
  a source has no entry in `source_checks.json`, or when it is missing from the Werkstoffe bibliography. Check
  records for the eleven new sources (Bratsch, CRC, Metrohm, HORIBA, ASTM G1, DNV-RP-B401, NORSOK M-001, ASTM G150,
  ISO 15156-3, ASM Handbook 13B, Pavlishchuk & Addison) in `docs/SOURCE_CHECKS.md`, with what was and was not read.
- Fixes: the electrolyte "Neutrale Chloridlösung" names 0,5–1 M NaCl (the windows hold for 1 M NaCl within the edge
  tolerance); the legend symbol for "Potential nicht gehalten" is now the hollow square drawn in the plot.

| Component | Version |
|---|---|
| Werkstoffe | 0.11.0 |
| Rechner | 1.14.0 |

All other modules are unchanged from 0.9.0.

## [0.9.0] – 2026-12-05

- **Werkstoffe, Korrosion: open-circuit potential and potentiodynamic polarisation** (tickets EC-1 and EC-2 in
  `docs/ELECTROCHEMISTRY.md`). Metrohm Autolab NOVA exports (semicolon, decimal comma, columns `WE(1).Potential`,
  `WE(1).Current`, `Potential applied`, `Current range`, `Overload`) are recognised by column name; points the
  instrument flagged as overload, and points where the applied potential was not held (|E_appl − E_WE| > 50 mV),
  are excluded from every fit and drawn as hollow markers. An OCP record beside the polarisation file gives the
  open-circuit potential (mean of the last 60 s), its drift in mV/min against a limit (default 1 mV/min), the shape of
  the record (rising, falling, maximum, flat) and the difference to E_corr. The polarisation curve is searched for a
  passive range (|lg j| slope below 0,5 decade/V over at least 0,2 V, i_pass as the median), the breakdown potential
  (|i| above a threshold, default 100 µA/cm², interpolated in lg j; above +1 V vs SCE counted as transpassive, not as
  pitting) and current transients between E_corr and E_b. New view "Ruhepotential"; the Tafel view shows the passive
  band, E_b and the excluded points.
- **Metal classification:** the observed features (E_corr, passivity, i_pass, E_b, transients, i_corr) are compared
  with signature windows of eleven alloy classes (carbon steel, chromium stainless steel (ferritic 430/409 and
  martensitic 410/420, 17-4PH as one class), 304, 316, duplex, titanium, nickel, aluminium, copper, zinc, magnesium)
  in chloride and in other electrolytes; the page and the report show a ranked consistency list with a verdict per
  feature. Potential windows are scored only when the reference electrode is named (SHE, SCE, Ag/AgCl in three
  fillings, Hg/HgO, MSE, CSE; converted to SCE). A tie is reported as ambiguous. The corrosion rate is given for every
  candidate whose valence is known.
- **Signature windows checked:** every window and reference-electrode potential in
  `sdk/python/labcalc/data/corrosion_signatures.json` was compared on 2026-12-05 with accessible sources (open-access
  polarisation studies in 3.5 % NaCl, the LaQue galvanic series, manufacturer application notes); each row carries a
  `check` record with the sources, the previous window where one was adjusted, and a note. Adjusted: Hg|HgO in 1 M
  NaOH from 0,140 to 0,108 V vs SHE (Kawashima et al. 2023); E_corr of 304, 316, duplex, titanium, nickel, aluminium
  and copper; E_b of aluminium; i_pass of 304; i_corr of duplex, nickel, zinc and magnesium. The printed textbooks
  named per row were not reached, so the file says `checked: "accessible"`, and the page, the report and
  `THIRD_PARTY_NOTICES.md` say so. Follow-up tickets EC-11 … EC-15 in `docs/ELECTROCHEMISTRY.md` (more alloy classes,
  other electrolytes, user-defined classes, better discriminators, verification against the printed sources) for
  0.9.1.
- **One command for the optional reference data:** `python tools/install_data.py` (also `npm run data`, and
  `Install Reference Data.bat` on Windows) installs every data set that may not be redistributed (IUPAC pKa, NIST
  SRD 46 and ASD, Burcat, restricted Open Specy spectra) on Windows, macOS and Linux: it checks Python and the
  module packages, prints the terms, asks once (`--yes` for scripts, `--dry-run` to look first), downloads from the
  original publishers, builds the files and ends with a table of what is installed and what each part enables. The
  Materials Project part is added when `MP_API_KEY` is set. Hub script `tools/test_install_data.js`.
- SDK: `labcalc.polarisation` (`ocp_summary`, `control_check`, `passive_region`, `breakdown`, `transients`,
  `identify`, `nova_roles`, reference-electrode table) with 13 tests on synthetic curves; the Werkstoffe module adds a
  synthetic NOVA pair to its tests. Ticket list for the further electrochemistry work (cyclic polarisation, galvanic
  series, mass loss, Pourbaix, batteries, analytical methods) in `docs/ELECTROCHEMISTRY.md`, planned for 0.9.1.

| Component | Version |
|---|---|
| Werkstoffe | 0.10.0 |

All other modules are unchanged from 0.8.5.

## [0.8.5] – 2026-12-03

- **Elementrechner, pKa (and pKb) from a measured titration curve** (task "Known substance: determine the
  concentration", measured pH curve): for each titrated step, every measured point in the middle of its buffer region
  (15–85 % of the step) is solved for the pKa that makes the charge balance, with the concentration found, pass
  through it. The median is the step's pKa; the spread shows how well the curve follows one pKa. The pH at half
  equivalence is shown beside it: it equals the pKa only in concentrated solution and for weak steps (for dilute
  phosphoric acid it is far above pKa₁). Replicate series give the mean per step. For a base titrated with an acid,
  pKb = pKw − pKa is given too, and the candidates of an unknown base (end points only) show their pKb. Steps too
  close to the end of the pH scale (pKa₃ of phosphoric acid) are left out; measured pKa values more than 0.5 away from
  the literature are flagged as pointing to the pH measurement. Page table, report text and values are included.
- Typed pKa values with an acid in the burette now describe a base (B, BH⁺, …), so a base can be evaluated without
  the optional pKa data. A sample written as an acid (H3PO4, HCl …) stays an acid.

| Component | Version |
|---|---|
| Elementrechner | 0.19.0 |

All other modules are unchanged from 0.8.4.

## [0.8.4] – 2026-12-02

Found with titrations recorded on a lab sheet: pH curves of phosphoric acid with sodium hydroxide, and phenolphthalein
end points of an unknown salt with hydrochloric acid.

- **Datenaufbereitung, several tables on one sheet:** a sheet can now hold several tables, each with its own reading
  recipe and its own dataset. Select an area (for example a block further down, with its title and units row) and choose
  "Read selection as its own table" (side pane or right-click menu): only that area is read, the rows above are not used.
  The tables of a sheet show as chips above the preview; × removes one (a dataset already saved is kept).
  "Read only the selection (guess)" reads the selection into the table that is open.
- **Datenaufbereitung, units rows such as "mL | pH":** a row whose cells are all readable units is now taken as the units
  row (before, "pH" was not counted as a unit, so the row became the column names). A single cell above it ("Trial 1J")
  is the title of the table and is offered as the dataset title; the columns are named after the quantity of their unit
  (mL → V, pH → pH). Single letters such as "t | T" stay column names.
- **Elementrechner, known substance of unknown concentration** (new task under "Titration curve"): sample (e.g. H3PO4),
  titrant and its concentration, volume in the flask and, if the sample was diluted, the pipetted volume.
  - *Measured pH curve:* c is fitted to the whole curve. The pH model's charge balance is linear in the concentrations,
    so for each pH the titrant volume follows in closed form and c is a weighted least-squares fit (reading errors
    0.03 mL and 0.03 pH). Each turning point is assigned to the equivalence point with the nearest calculated pH and gives
    c on its own as a check; turning points that are not in the ratio 1 : 2 : … are flagged with possible reasons.
    Where the calculated curve does not describe the measurement (mean deviation above 0.15 pH, e.g. a jump broadened
    by a slowly responding electrode), the turning point at the first measured equivalence point gives c, as the
    equivalence volume does not depend on the electrode's calibration or response; its uncertainty follows from the
    step at the turning point (step/√12) and the reading error. This also fits runs that stop shortly after the first
    equivalence point. Further series of the same sample give mean, s and 95 % confidence interval.
  - *End points with an indicator only* (titration stopped at the colour change): each end volume gives c directly at
    the end pH (phenolphthalein: pH 8.0 by default, or typed), which corrects the indicator's titration error; the
    uncorrected value (end volume taken as the equivalence volume) is shown beside it, with mean, s, s_r and 95 %
    confidence interval of the replicates. For a one-colour indicator (phenolphthalein, thymolphthalein) the end pH is the
    low end of its range in both directions, as the colour appears or disappears there.
  - *Unknown sample, end points only:* leave the sample empty. Each end volume gives the amount of equivalents
    n = c·V of the titrant, which needs no assumption about the sample, with mean, s, s_r, 95 % confidence interval and
    c_eq = n/V₀. The substances of the collection whose calculated curve reaches the end pH sharply at the measured
    volume are listed; substances whose curves coincide near the end pH are grouped in one row ("alike"), as one end pH
    cannot tell them apart.
  - pKa values can be typed when the substance collection has none for the sample (the public repository ships
    without the optional pKa data sets). Report text, figure, measured data and values are included.
- **Elementrechner, language switch with a titration of an unknown sample:** switching DE/EN did not recalculate the
  evaluation, so its server texts stayed in the old language and were half translated word by word. It is now
  recalculated in the new language.

| Component | Version |
|---|---|
| Datenaufbereitung | 0.8.0 |
| Elementrechner | 0.18.0 |

All other modules are unchanged from 0.8.3.

## [0.8.3] – 2026-12-02

- **Elementrechner, deleting environments from the overview:** the environment boxes on the Elementrechner's overview had
  no × (the module draws its own board, which never offered it). They now have the same × and warning as the other
  modules: the environment moves to the project's trash (folder `_papierkorb`), its connections on the board are removed
  and the page opens on the overview again. If the hub refuses (for example because a report uses a version of the
  environment), the connections stay as they were. The standard environment keeps no ×, as in every module.

| Component | Version |
|---|---|
| Elementrechner | 0.17.2 |

All other modules are unchanged from 0.8.2.

## [0.8.2] – 2026-12-02

Fixes found with measured titration curves from a lab sheet.

- **Elementrechner, titration of an unknown sample: turning points of measured curves.** A jump in the measured pH
  counted only if its slope was at least three times the median slope of the series. With coarse additions (0.5 mL
  steps) or with additions made densely around the end point, the median is high, and real jumps were refused with
  "no turning point". A tall jump (at least half the tallest) now needs less. The test that the slope falls to half on
  both sides still applies, so noise on a plateau stays out.
- **Importing a series from an Excel sheet (titration measurements and "+ Reference" in every module):** a sheet with
  several tables is now read table by table: tables one below the other (separated by empty rows) and side by side
  (each under its own title, such as "Trial 1" over the columns mL and pH). A column is named by its title and its
  heading, a heading that is only a unit ("mL") becomes the unit, and x and y from different tables are never paired.
  Rows that only hold statistics (=AVERAGE, =STDEV, ...) are left out. Before, the tables were merged column by column,
  so end-point readings and their mean ended up in a titration curve. Sheets with one table read as before.

| Component | Version |
|---|---|
| Elementrechner | 0.17.1 |

All other modules are unchanged from 0.8.1. The Excel import is shared code (`sdk/python/laboverlay.py`).

## [0.8.1] – 2026-12-02

Hotfix for the failing test run of 0.8.0.

- **Zugversuch, largest deviation in the fit window:** the worked equation names the point with the largest deviation.
  If several points deviate by the same amount within rounding noise (on an exactly straight section every deviation
  is about 10⁻¹⁴), the first of them is now named. Before, the point depended on the numerical library of the
  computer, so the same data could name a different point on another machine. The value of the deviation itself does
  not change.
- **Tests:** the Werkstoffe page test closes the file it reads (no more ResourceWarning).

| Component | Version |
|---|---|
| Zugversuch | 1.9.1 |

All other modules are unchanged from 0.8.0.

## [0.8.0] – 2026-11-28

### Result disclosure

- **Every calculated number explains itself.** Hovering over a number opens a small floating window with its equation.
  It starts on the general formula and can be switched to the individual values.
- **Hover or pin:** a hover window goes when the cursor leaves. A click pins it above everything else. It moves nothing,
  does not scroll with the page and stays until it is closed.
- **Numbers that are not calculated** say what they are: a measurement, an input, a literature value or a count.
- **Inside graphs too:** labels on customised figures and on the modules' own plots open the same window.
- **Library:** calculated fields of the entry form, contradictions and mass fractions show their equation as well.
- **Werkstoffe, structure at T:** Ac1, Ac3 and Ms after Andrews, the equivalent tempering temperature after
  Hollomon–Jaffe and the tempering stage are now values with their equations. Before, they were only text.
- **Zugversuch charts:** the R² in a chart legend and the marked points (Rm, maximum, break, their times and strains)
  open the window. The R² names the peaks drawn in that chart.
- **Datenaufbereitung:** a new column from a formula is written with its own name in the window (σ = F / A0), not y.
- **Text stays text:** worked solutions, source lists, notes on conditions, names of materials, standard numbers, citation
  years and Miller indices never open a window.

### Live customised graphs and reference curves

- **Customised graphs stay live in the module.** Zoom, pan, readout and selection work on the customised figure. The
  switch above a plot is now Default | Customised.
- **Superimpose other data:** "+ Reference" adds a curve from a file, a project dataset or another module. Each curve has
  its own colour and line style, an on/off toggle, and is converted to the units of the axis.
- **In the report:** the caption names and cites the references that are on, and their data is included. A reference
  that is off is not mentioned.

### Titration of an unknown sample (Elementrechner)

- **From minimal inputs:** known solution and concentration, sample volume, turning point, pH₀ and pH_f give the full
  curve, the equivalents and a ranked list of matching substances.
- **From a measured series:** import a dataset, name the known solution, and the turning points, equivalents and matches
  are found from the measurement.
- **Candidates stay suggestions:** each has a rating and can be drawn over the curve, and substances with nearly equal
  pKa are named as indistinguishable. The report gets the text, figure, candidate table, measured data and citations.

### Several titration runs in one graph (Elementrechner)

- **Replicate runs of an unknown sample:** import further runs of the same sample. Each is evaluated like the first one,
  with the turning points of its own curve. A table gives the turning points, equivalents, concentration and pKa of each
  run, with mean, s, relative s and the 95 % confidence interval of the mean (t·s/√n). A run whose turning points do not
  match those of the first run is named and left out of the concentration statistics.
- **Comparison curves:** for a known solution, up to six further calculated curves (another solution, concentration or
  titrant) are drawn in the same graph, with their equivalence points.
- **Measured vs calculated:** imported measurements are drawn over the calculated curve. For each one: the mean, RMS and
  largest pH deviation, and the shift of its turning point from the calculated equivalence point. The steep regions
  (±4 % around each calculated equivalence point and around the measurement's own turning point) are left out of the pH
  comparison. A second figure shows the deviation against the volume.
- **In the report:** each run and curve is a part of the figure that can be switched off. The tables, the methods text
  and every new number come with their equation, and the data of each run can be used in Daten → Diagramm.

### Report editor: Daten → Diagramm

- **Customisation options:** the chart dialog opened from Daten → Diagramm now offers the same choices as the toolbar's
  pgfplots dialog: series, line or marks, legend, grid, axis limits, size and log axes, with a live preview.
- **The chart no longer goes empty after a refresh:** a new revision of a result keeps every file that a `.tex` file of
  the report still names, for example the CSV of such a chart. The import manager lists these kept files.
- **Several figures at once:** module servers draw one mathtext label at a time. This guards against a parser error that
  was seen once when two figures were drawn together. It is a precaution: the error could not be reproduced.

| Component | Version |
|---|---|
| Zugversuch | 1.9.0 |
| Mikroskopie | 1.8.0 |
| Rechner | 1.13.0 |
| FTIR | 1.10.0 |
| TGA | 0.19.0 |
| Elementrechner | 0.17.0 |
| Datenaufbereitung | 0.7.0 |
| Werkstoffe | 0.9.0 |
| Bibliothek | 0.2.2 |
| Diagramme | 0.1.0 |

## [0.7.0] – 2026-11-23

### New module: Diagramme (graphs)

An open graphing module for data that fits no other module, with no fixed workflow.

- **39 plot types** on Cartesian, polar, ternary and 3D panels, a free layout, axis scales, annotations and matplotlib's
  style settings.
- **Connected:** live datasets from the Datenaufbereitung, and the values and measured curves of the other modules. A
  figure goes to a report with its data, fit tables and values, and Refresh redraws it.
- **Fits:** eleven built-in models and own equations, with uncertainties, statistics, bands, residuals and points left out
  by a click.
- **Python with approval:** a script from a file runs only after you approve exactly that text. Refresh never runs an
  unapproved script.
- **Measured curves of comparisons:** Zugversuch and Mikroskopie comparisons now also carry the data of each measurement
  or image, so other modules can use them.

### Values and equations in the report

- **Values panel in the editor:** a button in the toolbar (Ctrl+Shift+U) lists every value of the report's results,
  grouped and searchable. A click puts a value at the cursor as `\labval`, as often as you like, so one import is enough
  and every use stays live. The panel shows how often each value is used, and "Used in the text" collects them.
- **Autocomplete and hover:** typing `\labval{` suggests the values, those already used first. Hovering over one shows
  its number, its result, its use count and its equation.
- **Far more values:** the modules now offer their key figures, statistics and fit results as values with a group, in the
  import dialogs as well.
- **Equations:** a value can show the equation behind it (ƒ). Insert it as a numbered equation, with the numbers filled
  in, or within the line. It is a live value of its own, so it follows the analysis too.
- **Calculate a value:** percent decline or change between two values, difference, ratio, sum and mean, across results
  and modules, with a live preview and its own equation. Calculated values are recalculated with every refresh. If a
  source disappears, the last number stays and is marked † in the PDF.
- **Importing a value again** from an unchanged environment reuses the result that is already there, so the library does
  not grow.
- **Values window in every module:** a "Werte" button next to the report button lists everything the module has
  calculated, grouped and searchable, with the equation of each value. Tick the ones you need and send them to a report.
- **Comparisons offer everything:** an environment with several measurements, spectra, runs, images or materials now
  offers each one's full list of values under its own name, in the module and in the report's import dialog.

### Development rules

[docs/RULES.md](docs/RULES.md) sets the rules for integration and feature completeness, with a checklist and the list of
known gaps. A test checks that every module keeps the shared connections.

### Fixes

- **Customise button in the modules:** the button on a module's plot did nothing, because the plot captured the click.
- **Rechner:** two regressions with a parameter of the same name were both drawn with the second one's value.
- **Elementrechner:** the caption of the Eyring plot called it an Arrhenius plot.
- **Import dialog:** values showed a stray comma (`4,MPa`), and values printed only in LaTeX could not be used in
  calculations.
- **Import after an update:** the dialog could keep showing an environment's old pieces until the environment changed.

### Build your own graphs

The **Customise** window of a report figure now starts with what the figure shows. Tick what you want in it: curves,
coloured phases or regions, fit lines, peaks, maxima, limits, and key figures such as the mean drop from peak to valley
as rows in the legend. Quick presets, a choice of x axis and other module options sit above the checkboxes.

- **Second plot:** put another graph of the same result beside or below the first, with its own checkboxes. It is one
  figure with (a) and (b), a joint caption, and vector graphics wherever the module can redraw the graph.
- **Legend:** drag it anywhere on the preview, put it below or beside the plot, and choose the number of columns.
  Overlapping point numbers can be spread apart.
- **Legend below the x axis:** the plot keeps its full size, the legend wraps into as many columns as fit the image width,
  and the image grows downward by the legend's height. Dropping a legend under the x axis snaps it there. In a stacked
  figure the lower plot moves down to make room.
- **Caption, sources and methods follow the choice.** What is off is not named, cited or described.
- All modules with graphs take part. Saved variants keep working, and a figure you do not change looks as before, with
  one exception: the legend of the Zugversuch peak-load fit now sits below the plot, and its numbers no longer collide.
- **Zugversuch, N or MPa:** a graph can be shown in N, in MPa or in both. The y axis, the curves, the fit equations, the
  caption and the values at the points (yield onset, maximum, break, load peaks, key figures) follow. With both, MPa is on
  the left and N on the right. MPa needs the specimen's cross-section.
- **Zugversuch, preferred unit in the legend:** the legend can use MPa or N on its own, which keeps its entries short while
  the axes and points show both. The window remembers the choice for new variants on this computer.
- **The graph window in the modules:** every module with graphs has "Grafiken anpassen …" beside "Zum Bericht" and in the
  send dialog. It lists the module's figures and opens the same window as the report, with PDF, PNG and SVG downloads.
  Choices are kept per measurement in this browser and go with the figure into the report, where Refresh keeps them.
- **Customised graphs in the module's own view:** a plot that matches a report figure has "Anpassen" on it. What you choose
  (parts, legend, units, left-out points and so on) then shows in the module's plot without a report and follows every
  change to the data. "Interaktiv" returns to the module's own plot and tools, "Zurücksetzen" removes the choice. Plots
  without a matching figure stay as they are.
- **Customise with a shared number:** in the Elementrechner a kinetics figure and its table have the same id, and Customise
  opened the table. The window and its variants now keep figure and table apart.
- **Leave points out of a fit:** click a point on the preview and the line, its equation and R² are recalculated from
  the rest. The point stays visible as a hollow mark and the caption names it. This applies to that figure. In Zugversuch,
  the checkboxes in the peak table change the fit for the tables and key values as well.
- **TGA:** a step with a mass gain is labelled "+1,5 %" instead of "−-1,5 %".
- **Werkstoffe, phase fractions:** both phases of a two-phase field shared one value key when their names differed only
  in Greek letters, primes or a long ending (31 fields in 13 diagrams), so `\labval` printed the second phase's fraction
  for both. Each phase now has its own key, such as `phasen-frac-alpha`. An older key still compiles and prints what it
  did, and LaTeX warns where a report uses one that stood for two phases.

| Component | Version |
|---|---|
| Zugversuch | 1.8.0 |
| Mikroskopie | 1.7.0 |
| Rechner | 1.12.0 |
| FTIR | 1.9.0 |
| TGA | 0.18.0 |
| Elementrechner | 0.15.0 |
| Datenaufbereitung | 0.6.0 |
| Werkstoffe | 0.8.0 |
| Diagramme | 0.1.0 (new) |

## [0.6.0] – 2026-11-22

Changes since 0.5.0:
- a review of the whole application: proven calculation errors corrected, one shared implementation where each module
  had its own copy, and German and English in every module, the hub and the editor;
- a library window for own substances, materials, equations, constants, units, devices, crystal phases, IR bands and
  specimen shapes, used by all modules;
- standard and personal devices with citation, certificate, calibration date and uncertainty;
- an import manager that deletes a result with everything that refers to it, and an optional shortening of repeated
  methods;
- file history, trash, save-conflict handling, project-wide search and replace and an optional spell check in the
  editor;
- a Rechner with antiderivatives, matrix transposes, 155 matrix operations, 145 detected matrix properties and a solver
  for matrices with variables;
- a check of all 421 source records, with the result per source in [docs/SOURCE_CHECKS.md](docs/SOURCE_CHECKS.md).

Numbers change in the cases listed under *Numbers in reports that change* and *Changed results*. A report keeps its old
numbers until you press **Refresh**. Every module gets a new version because its results or its report output can
change.

| Component | Version | Since 0.5.0 |
|---|---|---|
| Report editor and hub | 0.6.0 | import manager, file history and trash, save conflicts, search and replace, spell check, shortened repeated methods |
| Zugversuch (tensile test) | 1.7.1 | was 1.5.0: strain from the extension channel (below), ISO 6892-1 values, series of specimens, true curve, devices |
| Mikroskopie (microscopy) | 1.6.1 | was 1.4.0: units across several images (below), grain size, phase fractions, faster watershed |
| Rechner (calculator) | 1.11.1 | was 1.8.0: dimension errors and `round()` (below), antiderivatives, matrix operations, properties and solver |
| FTIR | 1.8.1 | was 1.6.0: baseline on transmittance and reflectance (below), band fitting, replicates |
| TGA | 0.17.1 | was 0.14.0: reading points of D7582 and E1131, reference mass, blank, heating rate, noisy steps (below) |
| Elementrechner (chemistry) | 0.14.1 | was 0.12.0: ionic strength of strong bases (below), equilibrium section, CIP descriptors, English worksheets |
| Datenaufbereitung (data purification) | 0.5.1 | was 0.4.0: import options, identifiers with leading zeros (below), graphical exclusion |
| Werkstoffe (materials) | 0.7.1 | was 0.5.0: corrected reference values (below), search over the whole module, source states in the compendium |
| Bibliothek (library) | 0.2.1 | new: the window for own entries, with import plan and backups |

### Full sweep of the application

A review of the whole application: wrong results fixed first, then lost data, broken features, code that every module
had copied and now shares, and gaps that a regular user meets. Saved projects, reports, bundles, libraries and
environments of earlier versions still open and refresh. Routes that the hub or saved reports use are unchanged,
except for three unused Rechner routes (see Rechner). The numbers that change are listed in the next section; nothing
else in a result changes unless it is named there.

### Numbers in reports that change

Each item was a proven bug and has a test against an independent reference value. A report keeps the old numbers
until you press **Refresh** (or send the result again); then the new numbers appear and the previous revision stays
for comparison.

- **FTIR, baseline on transmittance and reflectance (1.8.1).** The baseline of a T or R spectrum was subtracted in
  percent, but Beer–Lambert needs a division (a subtraction in absorbance). Heights, areas and ratios taken from a
  baseline-corrected T or R spectrum were too small, more so with a sloping baseline or a strong band. Test case: a band
  of A = 0.600 on a baseline rising from 0.05 to 0.12 read 0.446 from the corrected transmittance and 0.603 from the same
  spectrum in absorbance; both now agree. The baseline curve is shown in T, and the corrected baseline lies at 100 %.
  Absorbance spectra are unchanged.
- **TGA, ASTM D7582 and E1131 (0.17.1).** Moisture and volatile matter were read at the first arrival at the
  temperature (about 107 °C and about 950 °C), not at the end of the isothermal hold the standard prescribes. Test case:
  3 % moisture lost during the hold gave moisture 0.0 % and volatiles 23.0 %; it now gives 3.0 % and 20.0 %, and fixed
  carbon follows. Without an isothermal hold in the file the value is still read on arrival, and the composition says so
  in a warning. The methods text names the reading point.
- **TGA, reference mass.** After a "reference mass" step, the residue in mg, the buoyancy correction in % and the
  temperatures T at x % loss used the sample mass instead of the reference mass. Residue (mg) and T at 5 % loss etc.
  now refer to 100 % = reference mass, as the percentages already did. The shift is small for sharp steps and up to a
  few kelvin for a gradual loss.
- **TGA, blank in percent.** A blank run in % was subtracted from a sample run in % as if both referred to the same
  mass. The blank is now converted through its mass in mg to the sample's reference mass first, and the origin text names
  that. A blank subtraction also keeps the gas, segment, programme-temperature and heat-flow columns, so the E1131 switch
  from nitrogen to air and the DSC evaluation survive. The methods text states that a blank was subtracted and which.
- **TGA, kinetics heating rate.** The heating rate came from the first "K/min" in the file header, which can be a
  pre-ramp. The rate is now measured on the evaluated window; when it differs from the header by more than about 3 %
  the measured rate is used and a warning says so. Test case: runs at 5, 10 and 20 K/min with wrong header rates of 5,
  20 and 40 gave Ozawa–Flynn–Wall Eₐ = 231.7 kJ/mol; they now give the true 180 kJ/mol of the generated data within 6.
  Replicate runs at one heating rate are averaged per rate instead of stopping with an error. Friedman, which does not use
  the rate, is unchanged.
- **TGA, noisy steps.** On a noisy mass signal (0.02 % of the sample mass) the step detection split one step into 6 to 12
  pieces. It now estimates the noise of the signal, requires a peak to stand out of it and warns when the curve is too
  noisy. A mass gain (oxidation, carbonation) is now a signed step ("Zunahme") instead of being invisible. Clean curves
  keep their steps.
- **Mikroskopie, several images in one report (1.6.1).** The comparison table, figure and D50 values of a report with
  several images were printed in the unit of the first image. Test case: two copies of one image calibrated 0.5 µm/px and
  500 nm/px printed 10.0 and 10045 under "ECD [µm]"; both now give 10.0 µm. An image without scale next to calibrated ones
  is refused with a message instead of being mixed. Two images with the same file name no longer overwrite each other's
  value keys in the text.
- **Mikroskopie, Mode of float images.** The grey-value Mode of a 16/32-bit or floating-point image was taken after
  rounding to integers, so an image with values between 0 and 1 always showed 0 or 1. Mode is now the centre of the most
  frequent class of a 256-class histogram (as in ImageJ). Integer images are unchanged.
- **Zugversuch, strain from the extension channel (1.7.1).** Strain and elongation were derived from the sum of the
  absolute steps of the extension signal, so noise of an extensometer added up with every sample and inflated Agt, At, A
  and the modulus E. Test case: steel, L₀ = 50 mm, 20 000 samples with 1 µm noise gave At = 49.6 % for a true 25.0 %. The
  strain now comes from the measured channel itself; the running maximum of the channel is used only as the time axis.
  Noise-free monotone curves, and curves without an extension channel, are unchanged.
- **Zugversuch, material ranking.** The ratio of a threshold stress to Rm decided the status of a material as if it were
  Rp0.2, so the correct material was downgraded. Test case: a curve that follows EN AW-6082-T6 was ranked third behind two
  worse fits. The hardening ratio now affects the status only when a measured Rp0.2 exists, and the order within a status
  is the distance |Rm − Rm of the material| / Rm of the material. The ranking sentence in the report states this rule.
- **Rechner, `round()` (1.11.1).** `round` rounded half to even (`round(2.5)` was 2, `round(-2.5)` was −2). It now rounds
  half away from zero as in every textbook and spreadsheet: 3 and −3. The digit form follows the printed decimal
  (`round(2.675, 2)` is 2.68).
- **Rechner and Elementrechner, ionic strength of strong bases.** The free hydroxide was counted twice, so `0.1 M NaOH`
  gave I = 0.150 mol/L (correct 0.100), `0.05 M Ba(OH)₂` gave 0.200 (correct 0.150) and a neutralised `0.1 M NaOH +
  0.1 M HCl` 0.150 (correct 0.100). The ionic-strength note changes, and so does the activity-corrected pH of strong
  bases (by about 0.02 pH). Acids were right and are unchanged.
- **Rechner, dimension mismatches are errors.** A sum of unequal dimensions or a transcendental function of a quantity
  with a unit gave a number with the unit "?" that flowed on into later lines and the report. `3 m + 2 s`, `x + 2` with
  `x = 3 m` and `exp(3 m)` are now errors on their line instead of a number. Typical case: `-log10(c)` with
  `c = 0.01 mol/L` gave −1 (the logarithm of the SI value 10 mol/m³) instead of 2. It is now an error whose message names
  the fix: write `-log10(c/1 M)` or `-log10(c/(1 mol/L))`, both give 2, as the pH equations of the library do.
- **Werkstoffe and Zugversuch, Nickel 200.** E was 204 GPa, but the cited Special Metals bulletin gives 205 GPa at 26 °C.
  Anything that uses this reference value changes by about 0.5 %. In the same check, EN AW-5052-H32 keeps Rp0.2 = 130 MPa
  but now names it as the EN 485-2 minimum (ASTM B209M: 160 MPa), and EN AW-6061-T6 keeps A = 12 % but now names the
  specimen (1/16 in sheet). Their numbers do not change; their citations in a report do.
- **Werkstoffe and Zugversuch, PEEK 450G and Kapton HN.** PEEK now follows the Victrex data sheet of March 2026: E is
  4.0 GPa (was 3.7) and A is 25 % (was 45 %, the value of the July 2014 revision). Kapton HN E is 2.76 GPa (was 2.5), as in
  DuPont EI-10206 (5/21), and its 69 MPa is labelled as a yield point at 3 % strain. Reference curves and deviations against
  these two materials change. EN AW-5083 keeps E = 70 GPa and now cites a sheet that states it.
- **Werkstoffe, Goodman and Soderberg with a compressive mean stress.** Goodman and Soderberg credited a compressive mean
  stress with a lower equivalent amplitude (Goodman at σm = −100 MPa: 171 MPa for σa = 200 MPa). They now give σar = σa
  for σm < 0, as Gerber already did. The S–N fit, the Haigh evaluation and the report use this; the tool and the methods
  text name how many tests or cycles were treated so ("not credited, σar = σa"). Morrow is unchanged.
- **Zugversuch and Bibliothek, own tube specimens (1.7.1, 0.2.1).** The cross-section S0 derived for a tube shape of
  your own library used π/4·d0² and ignored the wall. It is now π·t0·(d0 − t0). Test case: d0 = 20 mm, t0 = 2 mm gives
  113.10 mm² (was 314.16 mm²). An own tube shape now also fills outer diameter and wall thickness in the tensile test, and
  the A0 computed there equals the value stored in the library. Rectangular, round and standard shapes are unchanged.
- **Rechner, uncertainty of a line with an own constant (1.11.1).** An own constant of the library that carries a
  standard uncertainty `u` now enters the uncertainty of the lines that use it; it was treated as exact. Test case:
  s = g·t²/2 with g = 9.81 m/s² (u = 0.05) and t = 2.0 s ± 0.02 s gives u(s) = 0.405 m (was 0.392 m). The methods text
  names the constant. Lines without such a constant are unchanged.

Also corrected, with visible effect only for the inputs named:

- **Decimal comma read as thousands (all readers).** A file that starts with hundreds of integer rows and then contains
  `0,123` was read as 123. The decimal sign is now decided over head, middle and tail of the file, and `1.234,5`,
  `1 234,5` and `1'234.5` count as numbers, so a tab-separated file with such numbers is split at the tab. Applies to
  the readers that use the shared table reader (Datenaufbereitung, TGA, FTIR).
- **Datenaufbereitung, identifiers with leading zeros.** `007` stayed text only in some paths; it now stays text on
  import, in CSV, in XLSX and when a dataset is reopened. A live-derived dataset whose parent changed excluded the wrong
  row; exclusions and trims now carry a fingerprint of the row and refuse a step that no longer fits.
- **Zugversuch, series of specimens.** Specimens whose file names share their first 20 characters (for example
  `…_T6_01`, `…_T6_02`) had the same value keys, so one specimen's Rm was printed for the other. Keys are now unique; the
  first keeps today's key.
- **FTIR and TGA comparisons.** The methods text of a comparison described the processing of the first spectrum or run
  only. It now says that all were processed alike, or describes each. The TGA comparison adds "mean ± s" only for runs
  marked as replicates.
- **Figures in German reports** of FTIR, TGA and Mikroskopie now print a decimal comma on the tick labels (Zugversuch and
  Rechner already did). The shared helper is available to the other modules.
- **Wide tables fit the page.** The FTIR band table, the group, hit and mixture tables of FTIR and TGA, the TGA
  composition, stoichiometry and separation tables and the table of own equations (every module that prints it) wrap
  long labels in a fixed-width column instead of running past the margin. Numeric columns are unchanged.
- **English reports.** The origin of a value taken from the project index reads "Project index g-1" (it printed the
  German word). The Elementrechner worksheet tables (solid, stock solution, buffer) are now part of English reports too,
  with English step texts and decimal points; before, only German reports had them. A Zugversuch with free geometry
  (no width, no diameter) no longer prints a sketch that reads "b = ?"; the methods text and the references do not
  mention it. A decimal comma in the closing "Ansetzen" line of the German Elementrechner worksheet, and in the caption
  of the Werkstoffe wavelength, now follows the language.
- **Smaller report fixes.** The fit line of the Zugversuch no longer prints a double minus ("σ = 333.204·t − −0.03"). The
  FTIR quality line prints no signal-to-noise ratio for a curve without noise (it printed 3·10¹⁷). The Gibbs plot of the
  Elementrechner no longer extrapolates the NASA polynomials outside their range (it drew −4.5·10⁵ kJ/mol). Werkstoffe
  axes use the decimal sign of the report language, and an own crystal cell without a name no longer prints "()". The
  same DOI cited by two modules in one report is one bibliography entry.
- **Send dialog.** The default result title ("Werkstoffe: Auswahl …") follows the language chosen in the dialog, and the
  language follows the chosen report (an English template or an English spell-check language selects English). A title
  you typed is kept. `Lab.sendToReport` accepts a title as text, as `{de, en}` or as a function of the language.
- **Editor.** The main-document list in Settings and the context menu no longer offer generated files (earlier revisions
  of a result under `lab/<result>/history/`, removed results, the bin). A result list in the Lab dialog shows captions
  without the LaTeX escapes.
- **Tests.** The Python suites run with `FOLIO_STRICT_IDS=1`: a duplicate figure, table, data or value id in any
  module fails the suite. For users it stays a warning that never blocks a report (`labbundle.STRICT_IDS` is off unless
  the variable is set).
- **Shared pages and server.** One note shows when the library could not be read (the same pill in all modules,
  built from one shared model). Datenaufbereitung exports CSV with English headers and flag texts in an English session, and a re-import
  reads them back. Error messages of the Bibliothek and Rechner engine, and the Rechner sub-category names, are English
  in an English session. A Werkstoffe result is marked as outdated (dimmed, no "store" button) as soon as its inputs
  change. The Bibliothek import report and the specimen card use plain wording.
- **Spell check.** The language of a file is detected for the automatic setting and named in Settings. The dictionaries
  gained the missing twins of common verbs, the Swiss ß-free spelling, technical vocabulary and compound stems, so fewer
  correct words are underlined.
- **Source check against data sheets and open articles.** 27 manufacturer data sheets and 2 open articles were opened and
  compared statement by statement (see `docs/VALIDATION.md`). A statement the document does not contain is recorded as
  "absent". No † mark was removed, because every statement found in the document still has another unchecked source.

### Hub and report editor

- **New figures stay under their heading.** Inserted figures use `[H]` and the editor adds the `float` package to the
  main file. Documents that cannot use it (beamer, `floatrow`, `memoir` without `float`) and full-width figures keep
  `[htbp]`. Figures already in a report and all tables are unchanged.
- **Nothing is lost silently.** Files and project metadata are written atomically with a backup; a damaged project is
  listed with **Recover**. Deleting a file or a project moves it to a trash (30 days) with Undo. Every save keeps a
  snapshot (at most 300 per file, 90 days, the newest 20 always); **File history** compares and restores.
- **Save conflicts.** A save carries the version it started from. If the file changed meanwhile (another tab, a Lab
  refresh), a dialog offers Compare, Load theirs, Keep mine or Decide later. A failed save blocks compiling and says which
  file. A failed compile keeps the last good PDF and marks it as outdated.
- **Safer import and export.** ZIP import has limits (20 000 entries, 256 MB per entry, 1 GB in total), checks the CRC and
  lists skipped entries (encrypted, unsupported). The project ZIP carries its name, main file, engine and template and
  restores them on import; shell escape is never switched on by an import.
- **Compile.** A total deadline of 20 minutes, errors when BibTeX, Biber or a tool is missing, one compile at a time per
  project, and Clean refuses while one runs. The lab folder is saved and restored in stages with a rollback.
- **Tools in the editor.** Project-wide search and replace with a preview and per-file version check (Ctrl+Shift+F),
  word count that follows `\input`, rename or move with updating of references, search in the PDF text, a duplicate
  dialog (with or without history).
- **German and English** in the hub and the editor, with a language switch (Swiss spelling, du-form); server messages
  follow the page language; new German thesis template. Dialogs trap focus and restore it, the file tree and the editor
  tabs work with the keyboard, toasts are announced, menus open from the Menu key.
- **Process safety.** Module processes that outlive a hub are reclaimed on the next start, a module restarts when its own
  or the shared SDK files changed, requests are checked with `Sec-Fetch-Site` and `Origin`, user SVG and HTML files are
  served with a sandboxing policy, and merely listing revisions no longer marks them issued (PDF and ZIP export do, by an
  explicit request).
- **Import manager.** Shows what a module reported at the last import or refresh (for example a figure that could not be
  drawn). The bibliography protects capital letters in titles and gives entries without an author a sort key, so
  BibTeX styles no longer lower-case titles or warn; the portable export does the same. The Send-to-report dialog shows an
  optional note on what is included and what was not calculated.
- **Spell check in the editor (off by default).** A switch in Settings underlines unknown words quietly; Ctrl+. offers
  suggestions, "Add to dictionary" and "Ignore in this file". It checks only prose: commands and their file, label and
  citation arguments, comments, maths, verbatim and code environments, numbers, units, identifiers, acronyms and
  addresses are skipped, while the text of `\section`, `\caption`, `\footnote`, `\emph` and similar is checked. German
  and English, chosen from babel, polyglossia or the class options, or by hand per project. German compounds are
  accepted when their parts are known words; nspell does not handle every compound. The check runs on the hub in a worker
  thread (the dictionary loads on first use, German takes about one second and some 50 MB; the worker ends after ten idle
  minutes), and the text never leaves the computer. Your own words and the per-file ignore lists are stored in the
  project (`meta.json`), so they travel with the ZIP backup, a duplicate and a restore. New npm packages: `nspell`,
  `dictionary-en`, `dictionary-de` (a separate GPL-licensed data package, see THIRD_PARTY_NOTICES.md). Without them the
  hub runs as before and the switch says what is missing.

### Shared foundation (`sdk/python`, `sdk/web`)

Every module now uses one implementation where each had a copy. See `docs/MODULES.md` section 8.

- **Python:** `labserve` (module server), `labfs` (atomic files, locks, safe names), `labnum` (Savitzky–Golay, moving
  mean, NNLS, trapezoid), `labtaken` (names taken by variables and functions), `labmeta` (version from `module.json`),
  `labroutes` (own equations and import), `labmsg` (English wording of server messages), more in `labbundle`, `labcite`,
  `labstyle`, `labtable`, `labproject`, `lablib`, `labunc`, `labshare`. Corrupt `suite.json`, `state.json`, `manifest.json`
  files are moved aside as `*.corrupt-<time>` and the work carries on.
- **Web:** `labcore.js`, `labdialog.js`, `labtabs.js`, `labtable.js`, `labfile.js`, `labplot.js`. The modules use the
  same dialogs, toasts, tabs, menus, sortable tables with copy and CSV, file picking and drag and drop, and PNG or SVG
  export. Pages are German and English throughout; free text from data files and sources stays as written.
- **Library:** all modules report a failed library read in the page (`meta.library_sync`). Own constants carry their
  uncertainty into the budgets. Import has a plan (new, same, changed) with a choice per entry; the library keeps
  automatic backups with restore; entries saved from a form keep fields the form does not know.
- **Reports:** a bundle's `warnings` (a figure that could not be drawn, a duplicate key) are recorded and shown; a
  duplicate id is a warning for users and an error in the test suites (`FOLIO_STRICT_IDS=1`). Mikroskopie and Zugversuch
  make their keys unique.
- **Tables:** the shared table helper takes a wrapping `p{…}` column for long labels (`booktabs(..., align="p{5cm}rr")`).
- **Project-index label:** `labcalc.uncertainty.report_label(text, lang)` translates the stored German marker
  `labtaken.MARK` where a label is printed in an English report; the stored marker is unchanged.

### Zugversuch (1.7.1)

- Rp (offset method), Rt, ReH and ReL after ISO 6892-1, Z, Lu and n, the true stress–strain curve, machine-compliance
  correction, plastic strain ratio r (ISO 10113, source not yet checked against the original), CSV and text import of
  curves, protocol with trim, fit window and break point with undo.
- Series of specimens: mean, s, interval and Grubbs outlier test, exclusion, a series workbook (statistics, single
  values, curves, true curves) and a series panel.
- Exports: true curve as CSV and sheet, ISO values in the CSV and workbook, series workbook.
- English throughout, including server warnings and errors; unreadable stored files are reported on reload.
- An own tube shape of the library fills outer diameter and wall thickness; round and tube shapes clear a stale direct A0.
  A comparison with a single candidate says "the single material" instead of "the 1 materials". A test with free geometry
  has no specimen sketch in the report.

### FTIR (1.8.1)

- Band fitting: overlapping bands as a sum of Gauss, Lorentz or pseudo-Voigt profiles with parameter uncertainties,
  in the page, the figure, the table and the report.
- Replicates: mean spectrum with s, band areas with the uncertainty of means. Reading notes (guessed units, columns) reach
  the report. UTF-16 text and ν̃ in report text. Mixture fit notes (weak fit, unexplained residual), JCAMP NTUPLES pages.
- The quality line gives no signal-to-noise ratio for a curve without noise; the band table wraps long assignments.

### TGA (0.17.1)

- Items under the numbers above; read notes for a guessed sample mass (no longer printed as a weighed value), a backwards
  time column and a guessed temperature unit; the methods sentence of the composition templates; citations for ICTAC and
  Doyle that the text names; a richer export folder (characteristic values, composition).

### Mikroskopie (1.6.1)

- Grain size by line intercept and by planimetry with the ASTM E112 number G (constants marked not checked), phase
  fractions by grey range and by point count, series tables with t·s/√n, an area fraction on binary images, a robust
  threshold range for 16 and 32 bit, PNG pixel sizes, a note when frames of a stack are dropped, scale provenance in the
  methods text. The watershed is about 12 times faster and gives the same result; the processing pipeline is cached.
- The equation dialog puts the focus into the DOI, URL or year field named by an error.

### Rechner (1.11.1)

- Unit errors on the line, units kept through uncertainty for unit literals, equations of every scope from the library,
  graph popup in folds. The routes `/api/fit`, `/api/plot` and `/api/analyze` were removed: no page, report or saved
  state called them.
- Engine errors, kind and variable names and the sub-categories are English in an English session; a line with an own
  constant that has a `u` carries it into its uncertainty (see the numbers above).

### Elementrechner (0.14.1)

- Reports no longer depend on which folds are open; a section that could not be calculated is listed under "Nicht
  berechnet"; the equilibrium section; CIP descriptors R/S and E/Z in naming; removing a tool from the board also removes
  its report request; a device slot and an English glossary of about 870 phrases.
- The worksheet tables of the preparation tools are part of the English report, with English step texts. The Gibbs plot
  drops temperatures outside the range of the NASA polynomials. The messages of the thermochemistry and equilibrium
  routines have English wording.

### Werkstoffe (0.7.1)

- Search finds quantities by name (German and English), methods and equations per tool, and material property
  statements. A figure that could not be drawn is reported instead of dropped. The compendium shows ✓ for a statement
  found in the original (with the locator), ○ for a source whose reference was confirmed but whose content was not
  compared, and keeps † otherwise.
- The search knows spelling variants of the same word (Zellulose and Cellulose, Aluminium and Aluminum, Sulfur and Sulphur,
  and a few more) and finds both. A result is marked outdated as soon as its inputs change. A statement compared with a
  data sheet or an article shows its state: found, partly found, differs, or not in the document (absent).

### Datenaufbereitung (0.5.1)

- Import options (delimiter, decimal sign, encoding) with a re-read, multi-line CSV cells, graphical exclusion of points
  in the derive dialog, English step texts, faster outlier flags (Hampel) and XLSX writing, thinned data in the report.
- CSV export with English headers and flag texts in an English session; a re-import ignores the trailing columns for
  "used" and flags.

### Bibliothek (0.2.1)

- Import dialog with a plan, backups with restore, a value kind per entry, the specimen shape with wall thickness,
  trigonal axes and ν = 0.5, ply fields.
- A tube shape derives S0 = π·t0·(d0 − t0) (see the numbers above). The error for an unknown unit is English in an
  English session; the import report and the specimen card use plain wording.

### Added

- **Library module:** one window, opened over any module, for own substances, materials, equations, constants, units,
  devices, crystal phases, IR bands and specimen shapes. Values that follow from the input are calculated with formula
  and source, entered values are never overwritten and contradictions are reported. All modules read the same file,
  `bibliothek.json`, in the suite folder. Earlier personal files are read once and left untouched.
- **Substances:** draw, paste or link a structure. Formula, composition and molar mass follow from it.
- **Devices:** standard classes from cited standards and personal devices with citation, certificate, calibration date
  and uncertainty. The tensile test, FTIR, TGA, Mikroskopie and Werkstoffe XRD name and cite the chosen device in the
  methods. Reports keep a copy without the serial number, so Refresh survives edits and deletion.
- **Rechner:** an integral with blank limits returns the integrated expression. A variable's first letter suggests its
  quantity and anything after an underscore is a specification, so `v_0` and `v_f` are separate velocities.
- **Repeated methods in a report:** when a later result says exactly what an earlier one said, the PDF replaces those
  sentences with a reference to the earlier figure or table. Values and sources are compared as printed, so anything
  that differs stays. Your files keep the full text, and Settings has a switch to turn it off per report.
- **Import manager:** a new toolbar window lists every imported result with its graphs, tables, data, texts, variants,
  values and references, shows what the text uses and how much space it takes. Deleting a result or any piece of it
  also removes it from the text, the bibliography, its old revisions and the lab folder, so the report still compiles.
  Refresh does not bring it back, one Undo restores it, and sentences that lost a value or reference are listed with a
  link to the line. The switch for repeated methods is also here.

### Fixed

- **Rechner:** "In der Grafik zeigen" failed for a formula card whose value came from a calculation line or another
  sheet. The curve now uses the same values as the card.
- **Rechner:** "Gesucht" listed values as missing when they came from a calculation line, another sheet or a card fed
  by a line. It now counts them, and points to a value of the same kind that has another name.
- **Variants:** a new variant could get the same LaTeX label as its original, so references could point to the wrong
  figure. New variants get their own label; existing ones keep theirs.

### Changed

- **Deleting a result** from the Lab dialog, the file tree or the citation dialog now works like the import manager:
  the result leaves the lab folder, also when it was exported before. No copy stays in `lab/_removed/`.

- **Import from Folio:** the editing window now opens for the inserted graphs by default. The new "Then edit" choice
  (Graphs, All pieces, Nothing) is remembered.
- The citation form follows the interface language. English reports name data sheets, standards and licences in
  English in the bibliography.
- **Tensile test:** a chosen device replaces the instrument from the file in the methods, the raw-data citation, the
  data sheet, the PDF report and the workbook. Without a choice, the instrument named in the file is reported as before.

Source check of all 421 source records. The result per source is in [docs/SOURCE_CHECKS.md](docs/SOURCE_CHECKS.md). A
catalogue match confirms the citation only and leaves the † mark in place. The mark goes only when value, unit and
conditions were compared with the original.

### Changed results

- **Ethanol vapour pressure (Elementrechner):** the Antoine set is now cited as Kretschmer & Wiebe 1949 with its valid
  range 273–351.70 K (was Ambrose & Sprake 1970, 292.77–366.63 K). Computed pressures are unchanged. The out-of-range
  warning now appears below 273 K and above 351.70 K.
- **Antoine original sources:** water is now Bridgeman & Aldrich 1964; benzene, toluene and n-hexane are Willingham,
  Taylor, Pignocco & Rossini 1945. No coefficient changed.
- **Compendium status:** the source check found four values that differ from their original (PEEK E and elongation,
  Kapton HN E, EN AW-5083 E). A second-source check settled them; see "Numbers in reports that change".
- **Corrected citations:** natta1956 (title, DOI), tadokoro1960, dawson1980 and dehaseth1977 (DOI), preston1938 and
  roberts1953 (title, DOI), bernard1953 (now Benard & Bos-Levenbach, also in the chart label; the key is unchanged),
  reed2020 (author, title), crc97 (editors, and the 97th edition no longer names Rumble), domininghaus2012 and
  bunsell2018 (editors), din-1623-1 (title). DOIs or pages were added to nine further records. Reports that cite these
  sources print the corrected entry on Refresh, and info-board pins citing them show as changed.
- **Rechner 1.9.0, named value in a card field:** a sheet value typed into a field of a formula card is no longer
  converted a second time with the field's unit.
- **Rechner 1.9.0, matrices:**
  - `norm(A, 2)` of a matrix is now the spectral norm (it returned the Frobenius norm). `norm(A)` stays Frobenius.
  - `det` of an integer matrix is now exact.
  - `rref` uses a tolerance relative to the matrix instead of a fixed 10⁻¹², so badly scaled matrices get the right rank.
  - `eig` keeps small imaginary parts that are real information.
  - `transpose(v)` and `v'` of a vector now give a row (1×n), so `v'*w` is the scalar product and `v*w'` the outer one.
- **Rechner 1.9.0, names with an underscore:** the part before the underscore suggests the quantity and the part after
  it only tells values apart. `v_0` and `v_f` are now two separate velocities. A subscripted name no longer takes the
  role of the bare symbol unless the whole name is a library symbol (`v_0` for `v0`, `E_a`), so it no longer feeds
  automatic derivation by itself. A formula card field fills from a sheet value of the same kind only when there is
  exactly one. With several, the field offers them as buttons.

### Added

- **Rechner, integrals without limits:** `integral(f, x)`, `integral(f)` and a drawn integral with blank limits return
  the antiderivative with `+ C`. Later calculations use C = 0. Every result is checked numerically against the
  integrand. Integrands without an elementary antiderivative are refused with a message.
- A check record per source, shown in the Werkstoffe source list as ✓ with what was compared.
- **Rechner, names in card fields:** a field of a formula card accepts any name from the sheet, also when it differs
  from the equation's symbol, and an expression of such names. The value comes from the sheet with its unit. A mistyped
  name gets a message with a suggestion and is never calculated.
- **Rechner, matrices:**
  - `A^T` and `A^H` (conjugate transpose), also chained.
  - 155 matrix operations and 15 decompositions, searchable in the Matrices tab. Their names stay free for your own
    variables and functions.
  - Automatic detection of 145 properties with definition and source.
  - For a matrix with variables: choose the properties it should have. The solver returns the values, a proof that
    the goal is impossible, or says that it could not decide. Every solution is checked against the definition.
- **New dependency:** SymPy (BSD), used by the matrix solver and for antiderivatives.

### Fixed

- **Rechner:** exponents no longer touch the italic letter before them. A long result moves to its own wrapped row
  instead of squeezing the line into two scroll bars. The tabs of the symbol panel no longer close the panel. The role
  text of a variable and the messages of card fields follow the page language.

## [0.5.0] – 2026-11-21

Changes since 0.4.0:
- measurement uncertainty in every module, with budgets in the report;
- the Werkstoffe compendium as a reference work with citations at statement level, and an info board that collects its
  content and exports it to a report with the individual sources;
- report pieces that cite and describe only what they show, and figures, tables and texts that can be customised;
- a Rechner with drawn equations, symbolic derivatives, stored matrix results and lines in any order;
- values from the project index usable in every module.

Numbers change in the cases listed under *Changed results*. Every module gets a new version because its report output
changes.

| Component | Version | Since 0.4.0 |
|---|---|---|
| Report editor and hub | 0.5.0 | choose what an import shows, Customise, remove a result as a unit, source triage |
| Zugversuch (tensile test) | 1.5.0 | was 1.4.0: uncertainty, fit on coarse display resolution (below), index values in own equations |
| Mikroskopie (microscopy) | 1.4.0 | was 1.3.0: uncertainty, index values in own equations |
| Rechner (calculator) | 1.8.0 | was 1.5.0: lines in any order, ranges, uncertainty, derivatives, drawn equations, matrix results, complex eigenvalues (below) |
| FTIR | 1.6.0 | was 1.5.0: uncertainty, index values in own equations |
| TGA | 0.14.0 | was 0.13.1: uncertainty, index values in own equations |
| Elementrechner (chemistry) | 0.12.0 | was 0.11.0: uncertainty, index values in input fields |
| Datenaufbereitung (data purification) | 0.4.0 | was 0.3.0: uncertainty columns, index values as constants |
| Werkstoffe (materials) | 0.5.0 | was 0.1.0: structure tool, microstructure atlas, compendium, info board, uncertainty, reworked selection |

### Changed results
- **Rechner, complex eigenvalues:** `L = eig(R)` showed the right complex values, but the stored `L` held zeros, so
  every later line using `L` calculated with 0. Results that used a stored complex eigenvalue or eigenvector were wrong
  and change.
- **Zugversuch, coarse display resolution:** on curves such as a thin wire (0.1 N per step on 0.0088 mm², i.e. 11.3 MPa
  per step) the linear-section fit grew along a run of equal readings and came out flat. The foot point t₀ = −q/k then
  lay near 10¹⁶ s, so the apparent modulus was about 0, every strain about −10¹² %, and the load-peak strains and their
  envelope fits were meaningless. The fit tolerance is now at least two display steps (note 4.2 says when it is raised),
  and a fit line that does not rise gives no foot point (note 4.3). Results change only for curves whose tolerance was
  below two display steps.

### Added
- **Werkstoffe, info board:** select one material or a series, walk through the compendium and pin entries, sections,
  single values, statements, figures and the current property chart to a free canvas. Cards can be arranged, collected
  in named frames, annotated and compared, with undo and several boards per project. The export follows the frame
  order, gives each statement its own citation, warns about pins on unchecked sources and keeps those it is told to
  keep with the † mark.
- **Werkstoffe, compendium as a reference work:** 195 entries, 136 of them materials, with values, ranges, designation,
  linked mechanisms and microstructures. Every statement shows its own source or is marked as open, and every source
  shows whether it was checked against the original.
- **Values across modules:** Zugversuch, FTIR, TGA, Mikroskopie, Datenaufbereitung, Elementrechner and Werkstoffe can
  take a value from the project index into their equations or fields, with unit conversion and a refusal for the wrong
  dimension. Where the target can use it, the uncertainty and origin come along.
- **Report pieces cite and describe only what they show:** a plain measurement curve brings no comparison or reference
  sources and a one-sentence methods text (measurement, standard, software). Methods steps follow the imported pieces.
  An envelope, reference curve, field, fit, marker group or other element switched off at import or hidden in Customise
  loses its caption mention, methods sentence and citation, unless another kept piece still needs them. Edited
  sentences survive Refresh. When a hidden part was the only reason for an axis range, the axis closes in on what is
  still shown. Figures follow this in all modules with optional figure elements, and the pieces of Elementrechner,
  Zugversuch, TGA, FTIR and Mikroskopie declare which steps they need.
- **Rechner, matrices and input:** `AB = C`, `inv(A) = Q`, `adj(A) = Q`, `eig(A) = Q`, `rref(A) = Q`, `A*X = B` and
  `X*A = B` store into a free name. All symbol keys are drawn with boxes, including systems with a brace, conditions
  and `d/dx(...)`. The graph accepts `y'` and `diff(y, x)`.
- **Rechner 1.8.0, equations and derivatives:**
  - **Drawn templates:** the ∫Σπ button opens integral, d/dx, sum, product, roots, fraction, power, absolute value and
    matrix as boxes to fill in, drawn in the input line, with Tab between boxes and nesting. Enter applies, Esc restores.
    The line keeps the text form.
  - **Results to other modules:** ⇄ also puts a value into the project index, with its unit and uncertainty. Every
    module can read it there; the Rechner can use it as a variable.
  - **Symbolic derivatives:** `f'(x)`, `f''(x)`, `diff(expr, x)` and `diff(expr, x, n)` with sum, product, quotient and
    chain rule, simplified results and units. Where no rule exists, a numerical value with a visible note. The graph
    plots them with the derived term in the legend.
  - **Formula cards:** the list of quantities became buttons; the clicked one is calculated. The drop-down is gone.
  - **Page values:** lines such as `m = 2 kg` feed the cards of the sheet and can be overridden in the card.
  - **Sharing:** card results and solved quantities go to other sheets, environments and modules with their unit.
  - **Matrices:** `adj`, `cof`; results are stored as named matrices or values, `D = adj(A)` and `A*B = C` store directly.
- **Werkstoffe 0.5.0, tools reworked:**
  - **Property chart:** the overview shows dots only and a selected material shows its range. *Show families* draws
    family outlines; a family's points appear after a click on the family.
  - **Heating:** wood and paper now react to temperature: water loss at 100 °C, no melting, hemicellulose 220–315 °C,
    cellulose 315–400 °C (levoglucosan, char), ash at 525 °C in air, each with its source. Glasses and the glass-ceramic
    show Tg. A material with no transformation in the range says so in one line.
  - **Search:** one field (`Ctrl+K`) over tools, views, materials with aliases and designations, phase diagrams,
    crystal phases and the compendium. Tools are grouped by task, last used first.
  - **Compendium:** view explanations, mechanism animations, the microstructure atlas, usage notes, example data and
    decoder explanations moved into one searchable window with full sources. The tools show results first, with one
    link into the matching entry. Report figures keep their citations.
- **Werkstoffe 0.3.0, materials:**
  - **Ashby charts:** a click on a material no longer copies it straight away. It selects the material: its range
    is outlined in green over its family's outline, and a card shows the main values with range and source. From
    the card you can compare, copy, add to the report or share all values or a single one. Every material is drawn
    as a pale ellipse over its range; typical ranges from handbooks fill in materials that had no value
    (*nur Spanne*).
  - **Designation decoder:** EN AW-1050A H14, 42CrMo4+QT, X5CrNi18-10, 1.4301, CW614N, PA6-GF30, UNS and AISI/SAE
    are explained part by part, with nominal composition and equivalents. It appears on the cards, the selection
    card, the structure view and the tensile test's reference material.
  - **Phase diagrams:** about 30 binary systems in family groups, drawn as smooth boundary lines: steels and irons,
    Al, Cu, Mg, Ti and Ni alloys, solders, teaching systems and ceramics. Every alloy of the module now has a
    diagram. A note per diagram says what is cited and what is simplified. A clicked point shows the
    microstructure there.
  - **Microstructure:** a library of 29 constituents (*Gefügeatlas*, with fact sheets) and 12 animated
    mechanisms. The mechanisms include the Bain strain as a 3-D cell, pearlite, bainite, martensite, tempering,
    precipitation and recrystallisation. Heat treatments get in-between frames placed where the change happens,
    with cross-faded playback. Steels, Al–Cu alloys and cold-worked metals open on their microstructure. An
    optional etched-micrograph look is available.
  - **Martensite cells:** tetragonal cells for 0.45 and 1 % C show the split (101)/(110) and (002)/(200) peaks.
- **Werkstoffe 0.2.0, structure tool (*Struktur*):** every material of the shared database, including all tensile-test
  materials, at a temperature you choose. The views change when T crosses a transition: matrix lattice with solutes,
  unit cells of precipitates and second phases, martensite, polymer chains and crystal cells, amorphous coils and
  networks, ceramic cells with coordination polyhedra, glass networks, and microstructure sketches. A heat-treatment
  mode steps through steel quench and temper, Al/Mg/Ni ageing and recrystallisation along a T(t) path. 25 phase
  structures come from the Crystallography Open Database (public domain), 23 more cells from the literature. Report
  section with all views, a phase table and, for a heat treatment, the path, the frames and the steps. In the hub,
  the tensile test's reference material has a link *Struktur ansehen* that opens this view for it.
- **Choose what an import shows:** importing pieces of a module keeps the whole result in its folder; what you did not
  pick stays available in the Lab dialog under *Also in this result*. The methods text comes in sentences: *Short*
  (the essential sentences, the default), *Full*, or your own ticks, with or without the equations, in the import
  dialog and later in the Lab dialog (*Steps…*). All modules with a methods text write it this way.
- **Customise figures, tables and text (*Customise…*):** in the Lab dialog, after an import (*then customise*), or
  from the editor's context menu on a lab figure or table. For a figure the module redraws it with a journal layout
  (Elsevier, Springer, IEEE, ACS, Nature, thesis, slides), size, font, colour-blind safe palettes, per-series colour,
  line style, name and visibility, axis labels, ranges and log scales, legend and title, with a live preview. Tables:
  columns to keep and decimals. Text: your own wording. Each is saved as a variant beside the original, *live*
  (follows the original on Refresh) or a *snapshot*; from the context menu the text then points at the variant.
- **Customise every part of a figure:** every drawn line, marker, area, bar and text can be hidden, recoloured,
  restyled or renamed (*Lines, labels and areas*); frame colours (background, plot area, axes, ticks, grid, text);
  any installed font or Computer Modern; drag a box on the preview to zoom into a data range (*Reset zoom* undoes it);
  crop the figure with numbers or handles on the preview; and its place in the document: width, full text width
  (`figure*`), position (here, top, bottom, own page, exactly here) and alignment, applied to every place the figure
  is used.
- **Edit many parts of a figure at once:** *All of a kind* sets colour, size, weight, width, line style, opacity or
  visibility for every axis label, tick label, legend entry, text in the plot, line, marker or area together; single
  elements keep their own settings. Select several elements with Ctrl or Shift in the list, or click them in the
  preview, and change them together. *Find and replace in labels* searches texts, legend names, axis labels and the
  title and replaces all matches (with Undo).
- **Faster figure editing:** the preview changes at once while you edit (colour, visibility, width, line style,
  size, plain texts); the module's exact drawing follows after a short pause. A redraw now draws only the edited
  figure, without PDFs (Zugversuch: about 0.25 s instead of 4–5 s), an earlier state comes back from a cache, and an
  outdated redraw is cancelled.
- **Shorter, editable methods text:** *Short* is now at most three sentences: what was measured, the standard
  followed and the software used. Every module's methods text ends with a sentence naming Folio Lab, the module and
  its version, with a citation. Any sentence can be reworded (pencil next to the step) in the import dialog and in
  *Steps…*; your wording is kept on Refresh, and you are told when the module's own sentence changed. *Edit as free
  text…* turns the whole selection into your own text.
- **Remove a result as a unit:** removing a result (Lab dialog *Remove*, deleting its `lab/` folder in the file tree,
  or *Remove result…* in the citation picker, where a result's references are grouped under it) lists every place
  of your text that uses it. Its figures, tables, `\input` lines and results section go; values and references to it
  keep the text they print, marked with † and highlighted in the editor; citation keys only it provided are dropped.
  One *Undo* brings back the result and the text. Removed results stay in the project's bin for 14 days.
- **Rechner 1.6.0, calculation lines in any order:** a sheet is evaluated in dependency order, so a result can stand
  above the lines that define its inputs (`z = y + x`, `y = 5`, `x = f(t) = t^5 - 3`, `t = 3` gives 245); circular
  definitions are reported; ▴/▾ and Alt+↑/↓ move lines; the report lists the lines with every name defined before
  it is used. A name that nothing defines yet stays as a symbol (*z = 5 + x*) instead of an error.
- **Rechner 1.6.0, ranges, lists and sliders:** `t = 0..10 step 0.5`, `t = 0..1 count 5`, `t = [1; 2; 5; 7.5]` and
  `t = 0..5 slider`. Lines that use them give a list with a small curve and a folded value table; with a slider, the
  value at the slider position and a curve over its range. *→ Grafik* draws such a line in the graph and keeps it
  connected. In the report each gets a value table, a figure and a CSV.
- **Rechner 1.6.0, solve a formula for any quantity:** pick the quantity on the card or click it under the formula in
  the library; the card shows the formula rearranged for it, and while values are missing, the rearranged formula
  with the known values inserted.
- **Measurement uncertainty, across the suite:** a small **±** button next to an input sets its uncertainty: a
  standard or expanded uncertainty (calibration certificate), limits ±a with a distribution, a resolution, ± % of the
  value, a manufacturer's spec ±(% + digits), repeat readings (type A), a standard deviation of n values, a confidence
  interval, or an instrument from the library. Several contributions add in quadrature. The library has calipers,
  micrometers, balances, volumetric glassware, pipettes, burettes, Pt100 and thermocouple classes, and force and
  extensometer classes, each with its standard; your own instruments are kept for the whole suite and can be shared
  as a file. Pick the method once: **GUM linear** (sensitivities, Welch–Satterthwaite, k from Student t), **Monte
  Carlo** after GUM Supplement 1 (adaptive, fixed seed), **Gaussian propagation** or **worst case**. Each result shows
  value ± U rounded per GUM 7.2.6, a folded budget (contribution of every input), notes such as a strongly non-linear
  model, the sources, and a comparison of all four methods. Inputs can be correlated. Own equations carry the
  uncertainty of their inputs along. Values shared with other modules and the project index keep their standard
  uncertainty. In the report: *value ± U*, a budget table per result and a methods sentence citing JCGM 100/101 or
  DIN 1319-4.
- **Werkstoffe 0.4.0:**
  - **Uncertainty** for K_Q and the critical crack length, for the hardness mean (indent scatter as type A plus force
    and length measurement) and for CE, CET, Pcm, Ms, Ac1, Ac3 and the preheat temperature.
  - **What a view shows and its sources:** every view of every tool has one line saying what it shows, a fold *What
    happens here?* with the explanation, and the sources of that view first. Figures in the report cite the sources
    of the view they show.
  - **Temperature slider of the structure tool:** the slider only spends travel where something happens. Stretches
    without a transition are compressed to a short step and the transition ranges are marked on the track. The arrow
    keys still move by exactly 1 °C (10 °C with Shift), and the marks under the track jump to a transition.
- **Uncertainty in the other modules:**
  - **Rechner 1.7.0:** `x = 5,0 ± 0,1 mm`, `± 0,2 (k=2)` and `± a rect` in a line; the uncertainty follows every line
    that uses it, with correlation kept (x + x gives 2u, a difference of a value with itself gives 0); method per sheet
    with optional correlations; ± buttons on value lines; results with budget and method comparison.
  - **Datenaufbereitung 0.4.0:** ± columns (U and k, s, standard error, confidence interval) used as standard
    uncertainties; *Wiederholmessung …* gives mean, s, u = s/√n and ν = n − 1; formula columns get a `u(name)` column;
    instrument and other type B uncertainty per column in *Convert and clean*; report table and ±u error bars.
  - **Elementrechner 0.12.0:** molar masses with the CIAAW intervals; preparation from a solid or a stock, dilution
    series (with the correlation between the steps), gas law, reaction set-up and yields, and pH with ±.
  - **FTIR 1.6.0:** noise per point (automatic, from a band-free region, or stated) carried exactly into areas,
    heights and A(ν), with the correlation between bands, so ratios and own indices are right; wavenumber accuracy and
    limit placement as type B.
  - **TGA 0.14.0:** budgets for step losses, residue, onset, endset, DTG peak, T at x % loss, composition and
    stoichiometric content; replicates as type A; kinetics with the regression confidence interval.
  - **Mikroskopie 1.4.0:** scale calibration (stage micrometer, edge reading or pixel size) carried into sizes,
    D10/D50/D90 and areas; sampling by bootstrap with a fixed seed, counts by √N, several images by mean ± t·s/√n
    (ASTM E562); own equations.
  - **Zugversuch 1.5.0:** budgets for S0, Fmax, Rm, yield force or stress, E (slope scatter, force and extensometer
    class, L0, S0, test speed), Agt/At and Ag/A; a series as mean ± type A; ± line in the PDF and a sheet in the
    workbook.

### Fixed
- **Werkstoffe, own crystal cell:** the fields b, c, α, β and γ were shown for every crystal system, although most
  systems ignore some of them. Only the free parameters of the chosen system are now shown and sent.
- **Werkstoffe, invalid input:** an empty field, text, NaN or a value outside a formula's domain ended in an internal
  error, and some XRD and Weibull settings could hang. Each now gives a clear input error.
- **Servers:** a refused request from a foreign origin could abort the connection before its answer arrived.
- **Values with a unit in text:** results of own equations and uncertainty values printed with `\labval` inside a
  sentence no longer stop LaTeX (they were written as bare math). `MPa√m` is now set as MPa·m^½ instead of "MPam^½".

## [0.4.0] – 2026-11-19

Changes since 0.3.0:
- materials science in the calculator, on a shared, sourced materials database;
- a new Werkstoffe (materials) module, including a lattice viewer;
- "Import from Folio": graphs, tables and values of any module environment go into a report at the cursor, with their
  references.

No module computes different numbers than in 0.3.0, except for one TGA fix (below). The Rechner's report output
changes (new equations and citations), so it gets a new version, and TGA gets a patch version for the fix. The other
modules only gained the environment import, so their versions stay the same.

| Component | Version | Since 0.3.0 |
|---|---|---|
| Report editor and hub | 0.4.0 | Import from Folio (module → environment → pieces) |
| Zugversuch (tensile test) | 1.4.0 | unchanged results; comparison materials from the shared database; environment import |
| Mikroskopie (microscopy) | 1.3.0 | unchanged (environment import) |
| Rechner (calculator) | 1.5.0 | was 1.4.0: materials science equations and functions, `mat()`, `erf`; report cites material sources |
| FTIR | 1.5.0 | unchanged (environment import) |
| TGA | 0.13.1 | was 0.13.0: report of a later run in a file with several runs (fix below); environment import |
| Elementrechner (chemistry) | 0.11.0 | unchanged (environment import) |
| Datenaufbereitung (data purification) | 0.3.0 | unchanged (environment import) |
| Werkstoffe (materials) | 0.1.0 | new |

### Added

**Shared materials database** (`sdk/python/labcalc/data/materials.json`, `labcalc/materials.py`)
- 136 materials in eight classes: metals and alloys, polymers, ceramics, glasses, composites (UD plies), fibres,
  semiconductors, natural materials. They include 18 pure elements, steels in several heat-treatment states, technical
  ceramics and glasses.
- Properties: density, E, G, ν, Rp, Rm, A, compressive and flexural strength, hardness, K_Ic, Weibull modulus,
  Tm/Tg, α, λ, c_p, electrical resistivity, band gap, lattice parameters, crystal structure, and the ply values of UD
  composites. Each value has a source, a value kind (typical, minimum, maximum, mid-range, unclear) and, where given, a
  range.
- Values that were not checked against their original source in this round are marked as such, in the picker and in
  the report.
- Diffusion data D₀ and Q for ten species/host pairs.

**Rechner**
- New area "Werkstoffkunde" with 83 equations in 13 sections, each with a source. The sections run from
  crystallography, defects and diffusion through deformation, creep, fatigue, fracture and Weibull, composites,
  polymers, electrical and thermal properties, corrosion, and steel and heat treatment, to materials selection.
  The library now has 365 equations.
- New functions in calculation lines (group "Werkstoffe"):
  - `mat("1.4301", "Rm")`
  - the shortcuts `E_mat`, `Rp_mat`, `rho_mat`, `Tm_mat`, `alpha_mat`, `a_lat` and others
  - `D_diff("C", "γ-Fe", T)`, `Q_diff`, `D0_diff`

  Names work in German or English and as designations (EN AW-6061-T6, 1.4301, AISI 304). The report cites the source
  of every material value used.
- New basic functions `erf` and `erfc`.
- New quantity kinds: energy density, diffusion flux, corrosion rate, mobility, current density, Lorenz number.
- Library tab "Werkstoffe": search, class chips, a card per material with value, value kind and source. Clicking a
  value inserts `mat("…", "…")`. Material names and properties autocomplete inside `mat("` and the `_mat("`
  functions.

**Optional data:** `python tools/fetch_optional_data.py mp` adds computed Materials Project data. It needs your own free
API key in `MP_API_KEY`. The data covers density, bulk and shear modulus, isotropic E and ν, band gap and space group
of the stable phase of 38 elements and compounds. The entries are kept apart from the measured ones as
"… (berechnet, mp-…)" and are marked as DFT values. They are left out of the public repository like the other optional
parts.

**Werkstoffe module 0.1.0** (`modules/werkstoffe`, new): materials science in one page.
- Selection: Ashby chart of any two properties from the shared database, performance index lines, limits, ranked list
  with reasons, your own values with their source; Materials Project points only with the toggle, labelled
  *berechnet (DFT)*. Material cards for 2–6 materials.
- Crystallography and XRD: 38 built-in phases and CIF import, computed powder patterns, rotatable unit cell; readers
  for xy/CSV/TXT, `.xrdml`, `.brml`, `.raw` (RAW1.01), `.uxd`, `.ras`; background, peak fit, cubic indexing,
  Nelson–Riley, Scherrer, Williamson–Hall, phase search, semi-quantification.
- Phases and steel: five diagrams drawn schematically from cited key points and labelled so, computed
  ideal/regular-solution diagrams, lever rule and cooling path; carbon equivalents, preheat, Ms, Ac1/Ac3,
  Hollomon–Jaffe, carburising.
- Mechanics and lab data: laminate theory with four failure criteria, fatigue (S–N with run-outs, Haigh, Marin,
  rainflow, Miner), Weibull with bootstrap, E399 fracture toughness, hardness from indents (conversion only from your
  own table file), E112 grain size, Hall–Petch, Tafel/Butler–Volmer corrosion, Larson–Miller and Norton creep.
- Every tool goes to the report with figures, tables, values, data and cited methods text; synthetic example data in
  every tool, labelled as such. Methods: `docs/methods/werkstoffe.md`.
- Lattice tool *Gitter* (Kristall area): lattice section of a base element at a temperature with phase and a(T),
  dissolved atoms on interstitial or lattice sites in their true number, second phase above the solubility limit,
  equilibrium vacancies, Debye vibration and distortion, schematic edge dislocation, stacking fault and tilt grain
  boundary; 3D, unit-cell and slice views; exaggeration of vacancies and vibration only with a visible factor. Report
  section with 3D, cell and slice figures, table, values, atom positions as data, and the equations in the methods text.

**Import from Folio** (editor, hub, all modules)
- The Import dialog starts with the modules of the active project: module → environment → its graphs, tables, text
  blocks and single values on the right, with previews and "comes with: n references · methods text". The chosen
  pieces go in at the cursor with their references; the methods text is optional. Other reports, shared values and ZIP
  upload stay below as further sources.
- Every module builds a report for any stored environment without switching to it (`/api/env/bundle`, SDK
  `ModuleEnvs.peek`/`bundle_of`). The page keeps its current report request in the saved environment, so an
  environment can be imported after it has been opened once in this version (Zugversuch, Rechner and
  Datenaufbereitung also derive it from older environments where their saved state allows).
- The import is saved as a result of the real module (only the chosen pieces), linked to the environment
  (live/pinned/copy). "Source changed" when the environment's files or report request change; Update rebuilds from
  the environment, Refresh keeps the choice.

### Changed
- The Zugversuch reads its 88 comparison materials from the shared database. `modules/zugversuch/data/alloys.json` was
  removed; its rows are in the database unchanged. `--legierungen` still accepts a file in the old format. Results,
  reports and goldens are identical.
- Shared report text (`labbundle.tex_escape`): a run of superscript or subscript characters becomes one LaTeX group
  (10⁻⁶ → `$^{-6}$` instead of one group per character), and ₄–₉, ⁰, ⁴–⁹, ⁺, ⇌, <, > are now converted. Report text of
  other modules changes only where these characters occur; the output looks the same.
- The overview's module names include "Werkstoffe".

### Fixed
- TGA: when a file holds several runs, the report of the second or a later run used the data of the first run. The
  report now uses the chosen run, and Refresh keeps it. Reports of files with a single run are unchanged.

## [0.3.0] – 2026-11-18

Changes since 0.2.0:
- report import from anywhere in Folio Lab, and a portable LaTeX ZIP for other projects;
- environments can be deleted from the overview;
- resizable layouts on every page;
- in the Zugversuch, load peaks for materials that fail progressively, and a switch for the elastic/plastic division.

**Zugversuch results change** for curves with two or more load peaks, and for curves whose yield onset lay after the
maximum (see "Changed results"). All other modules compute the same numbers as in 0.2.0. Their pages changed only in
layout, so their versions stay the same.

| Component | Version | Since 0.2.0 |
|---|---|---|
| Report editor and hub | 0.3.0 | import, portable ZIP, resizable panels |
| Zugversuch (tensile test) | 1.4.0 | was 1.3.0: load peaks, elastic/plastic switch, movable legends; results change |
| Mikroskopie (microscopy) | 1.3.0 | unchanged (layout only) |
| Rechner (calculator) | 1.4.0 | unchanged (layout only) |
| FTIR | 1.5.0 | unchanged (layout only) |
| TGA | 0.13.0 | unchanged (layout only) |
| Elementrechner (chemistry) | 0.11.0 | unchanged (layout only) |
| Datenaufbereitung (data purification) | 0.3.0 | unchanged (layout only) |

### Added

**Report editor: Import**
- New "Import" button next to Lab. It takes figures, tables, equations (numbered or not), whole sections, images, data
  files and values from these sources:
  - other reports;
  - whole analysis results;
  - the shared data and index values of the active project;
  - an uploaded ZIP of any LaTeX project.

  Search, a kind filter and a preview (picture or LaTeX) help find the piece.
- Every piece brings what it needs: its files, its `.bib` entries, the macros it uses, the packages they need and its
  `\labval` values. Labels get a prefix, so nothing clashes with the report. A cite key that the report already has
  with a different entry is renamed, with a note.
- An import becomes an analysis result of the report (`lab/import-…/`). It is inserted from the Analysis results
  dialog like any other result.
- Imports are *live* by default. When the source changes, the dialog says "source changed", and *Update* fetches the
  new state; the old state stays as a revision. *Pinned* only offers the update. *Copy* has no link.
- Shared data tables are imported as CSV, ready for the Plot button. Shared values and index values become `\labval`
  values with their unit and uncertainty.

**Report export: portable LaTeX ZIP**
- The download menu in the editor (and on the start page) has "Portable LaTeX for other projects (.zip)". The ZIP holds
  a folder `<prefix>/` with:
  - `body.tex` and `preamble.tex`;
  - `<prefix>.bib` (biblatex) and `<prefix>-bibtex.bib` (BibTeX);
  - the figures, tables and data the report uses.
- Labels and cite keys get the prefix, so the folder can sit next to other content. `preamble.tex` loads only packages
  the host has not loaded and defines nothing twice.
- A `main.tex` at the top compiles the folder on its own. `README.txt` gives the lines a host document needs, for
  biblatex and for BibTeX. Measurement sources, history and removed results are left out.
- `folio-link.json` records where each result came from. If the original report is in Folio, importing the ZIP back
  links the pieces to that report again.

**All module pages and the report editor**
- **Delete environments from the overview.**
  - Hover over an environment box (or focus it) and click the small × at the top right, or press Delete.
  - A warning names the environment first.
  - Once confirmed, the environment moves to the project's trash (`_papierkorb`) and its connections are removed. An
    open environment is replaced by the standard one.
  - The standard environment has no ×.
- **Resizable layouts.**
  - Drag the edge of a side panel, the bottom edge of a chart, table or list, or the edge or corner of a dialog or
    floating window.
  - Sizes are remembered per module and browser as fractions of the window, so a layout keeps its proportions on
    another screen.
  - Double-click a handle to reset it; "Fenstergrössen zurücksetzen" in the view menu resets all of them.
  - Keyboard: focus a handle and use the arrow keys.
- In the report editor, the Files/Outline split, dialogs and the result list in "Analysis results" are resizable. The
  sidebar and PDF pane widths now stay in proportion to the window.

**Zugversuch 1.4.0: load peaks for progressive failure** (ropes, fibre bundles, composites; methods section 3.8)
- **Detection.** Peaks are found by a hysteresis rule: a peak counts when the load then drops by at least
  Δ = max(5 % of Fmax, 3 × display resolution). The fraction can be set per test, and single peaks can be left out of
  the fit.
- **Values per peak:**
  - time and elongation (strain with v and L₀, crosshead travel with v only, otherwise time);
  - load, the valley after it, and the drop in N and % with its duration;
  - ratio to the previous peak;
  - reload stiffness (20–80 % of the rise);
  - work per segment and cumulative work.
- **Fits.** The peak loads are fitted against the elongation at the peak, with a line and with an exponential.
  - Both fits report parameters ± u, a 95 % CI, R² and SSE.
  - The fit with the smaller residual sum of squares is highlighted.
  - No fit is made with fewer than 3 peaks.
- **Output:**
  - the page ("Lastspitzen");
  - the PDF report;
  - an Excel sheet with a self-check;
  - the Folio bundle (figure, table, values, methods text).

  Equation variables `npk`, `Fpk1`…`Fpk20` and the fit parameters are available. An info note (4.9) explains that
  Fmax is the highest peak.

**Zugversuch 1.4.0: elastic/plastic switch**
- "Elastisch/plastisch einteilen" (divide into elastic and plastic) can be *Automatisch* (default), *Ein* or *Aus*.
- *Automatisch* does not divide curves with two or more load peaks. In ropes, fibre bundles and composites the parts
  fail one after another, so a limit on the force curve does not describe a state of the material.
- Without the division:
  - the curve is coloured as rise, load peaks and drop;
  - the yield slider is hidden;
  - yield onset, ratio, Ag and A are left out;
  - note 7.4 and the report's methods text say why (methods section 3.3).
- New phases "Anstieg" (rise) and "Lastspitzen" (load peaks, from the first to the last peak) appear in the page, the
  CSV, the workbook, the PDF report and the bundle.

**Zugversuch 1.4.0: movable legends**
- Chart legends on the page can be dragged out of the way. The place is remembered per chart; double-click resets it.
- In the PDF charts the curve legend is placed where it covers the least data.

### Changed results

**Zugversuch 1.4.0** (compared with 1.3.0)
- **Fit window.** On curves with two or more load peaks, the largest slope for the stiffness fit window is searched
  only up to the first peak, and the window ends at the first peak at the latest. E, the fit line and t₀ therefore
  come from the first loading, not from a steeper reload after a drop. Curves with a single peak are unchanged.
- **Yield onset before the maximum.** The yield onset is now searched only before the maximum (with two or more load
  peaks, before the first peak). In 1.3.0 a curve that stays linear up to its maximum could get a yield onset on the
  falling flank after the maximum. Such curves now have none, and therefore no ratio, plastic phase or detent value
  there.
- **No division for two or more load peaks.** By default these curves now have no yield onset, ratio, Ag and A. Set
  *Ein* to get them back; they are then searched before the first peak.
- **Phases.** On curves with two or more load peaks, the sawtooth from the first to the last peak is "Lastspitzen" and
  the drop starts at the last peak. In 1.3.0 the curve was plastic up to the maximum, with the drop after it. No value
  depends on the phases.

## [0.2.0] – 2026-11-18

Scientific corrections after a review of every methods page against the code and the cited sources. **Several
results change.** Results made with 0.1.0 stay reproducible with 0.1.0; the module versions in a report's provenance
tell which version produced a number.

| Component | Version |
|---|---|
| Report editor and hub | 0.2.0 |
| Zugversuch (tensile test) | 1.3.0 |
| Mikroskopie (microscopy) | 1.3.0 |
| Rechner (calculator) | 1.4.0 |
| FTIR | 1.5.0 |
| TGA | 0.13.0 |
| Elementrechner (chemistry) | 0.11.0 |
| Datenaufbereitung (data purification) | 0.3.0 |

### Changed results

**Zugversuch 1.3.0**
- `A` and `Ag` now follow ISO 6892-1 (plastic elongation): A = At − σ_break/E and Ag = Agt − Rm/E, with E the slope
  of the linear section. The former values (total strain under load) are now `At` and `Agt`. **Own equations that use
  `A` or `Ag` give new results.**
- Hold time is the contiguous time above the threshold around the maximum; a dip ends it.
- The plateau mean is taken over the last 20 % of the time from the force rise t₀ to the maximum (was: from the first
  point).
- Reference ranking: ΔRm relative to the material's Rm, sorted by status, then |ΔRm|; the hardening ratio only lowers
  the status.
- Idealised material curves start with slope E (Ramberg–Osgood 1943) instead of Rp/ε_y.
- Wbreak uses the measured elongation when the dataset has one.
- Data: titanium Grade 1 Rp0.2 170 → 138 MPa (ASTM B265 minimum); ISO 527-2 type 1A L₀ 50 → 75 mm
  (ISO 527-2:2012).

**Mikroskopie 1.3.0**
- The particle area fraction includes particles touching the border (it was biased low; sample image 4.10 → 4.50 %).
- With edge exclusion, the remaining particles get Miles–Lantuéjoul weights; means, SDs, D-values and histograms are
  weighted, and an edge-corrected count is reported.
- D10/D50/D90 are labelled number-weighted (Q0) and use the midpoint quantile rule (Hyndman–Fan definition 5) instead
  of linear interpolation (definition 7). New volume-weighted Dv10/Dv50/Dv90 (Q3, from ECD³). The dataset comparison
  computes both sides the same way.
- The particle perimeter is the outer boundary (holes filled) by default; circularity rises for particles with holes.
  "Lochränder zum Umfang zählen" restores the total perimeter.
- TIFF files without an ImageJ description are calibrated from XResolution/YResolution and ResolutionUnit (inch, cm),
  except common print resolutions (72, 96, 300 dpi …), which stay uncalibrated.
- With a selected region, edge exclusion uses the region border.

**Rechner 1.4.0**
- Integrals: adaptive Gauss–Kronrod 7/15 with an error estimate. Integrals that do not converge are refused
  (∫₁^∞ sin x/x dx gave 2.293; the true value is 0.6247). Endpoint singularities are much more accurate
  (∫₀¹ x^(−1/2) dx: 1.9946 → 2.0000000).
- Derivatives: relative step with error control, one-sided at domain boundaries (d/dx √x at 10⁻⁴ = 50;
  d/dx sin(1000x) at 0.001: 539.21 → 540.30), with a note at kinks.
- `->` to °C or °F converts a temperature difference without the offset (shown as Δ°C); new syntax `-> Δ°C`.
- Units are carried through integral, derivative, nsolve, sum/product, lists, matrices and linear algebra; a unit that
  cannot be determined is shown as "?".
- Exact derived constants (ħ, R, F, σ, Wien b) at full double precision.
- °fH = 10 mg CaCO₃/L = 0.09991 mmol/L (was 0.1); °dH from M(CaO) (0.178326 mmol/L).
- `IE()` returns an energy (J; write `-> eV`); `IE_eV()` keeps the plain number in eV.
- Fits: R² through the origin uses the uncentred total sum of squares; direct fits use every point valid for the model
  (not only those valid for the linearisation); new fit rows default to direct.
- Formula-card check: tolerance from the rounding of the inputs (was a fixed 10⁻³).
- Report: values with 6 significant digits; value ± u rounded to the uncertainty.

**FTIR 1.5.0**
- First band assignment considers band shape and the functional-group rating (PET: 2969, 1579, 1242, 1095,
  1018 cm⁻¹ now correct).
- S/N: signal = maximum of the smoothed, baseline-corrected spectrum instead of the 99.5th percentile; σ₀ is a robust
  SD of the quiet points (it was 9–24 % low). S/N values are not comparable with 1.4 (PET example 333 → 353).
- CO₂ bridging defaults to the CO₂ bands only, 2390–2280 and 680–655 cm⁻¹ (was 2400–2250 / 720–630, which erased
  polystyrene 698, calcite 712 and isocyanate bands); "wide" stays selectable; a notice when a sample band overlaps.
- ALS baseline λ refers to 1 cm⁻¹ point spacing, so the same λ works at any resolution (per-point λ selectable).
- Band areas and FWHM of transmittance/reflectance spectra are computed on absorbance / log(1/R) (were on −%T).
- Peak-search HQI: library bands use the same S/N criterion as the sample.

**TGA 0.13.0**
- Ozawa–Flynn–Wall Eₐ is refined iteratively as in ASTM E1641 (exact b(E/RT)) instead of Doyle's constant 1.052:
  about −1 % at E/RT ≈ 30 (example 182.6 → 180.5 kJ/mol). Option `ofw="doyle"` keeps the uncorrected value.
- 95 % confidence intervals of activation energies use exact Student t quantiles; before, 2.0 was used for 11–30
  degrees of freedom and 1.96 above.
- Lifetime (ASTM E1877) uses the model-free Toop relation with the OFW Eₐ at the failure conversion by default; the
  model-based Arrhenius extrapolation stays as an option. Not checked against the text of the standard.
- Extrapolated onset and endset use the inflection point and the local slope dm/dT on the temperature axis; results
  change only when the heating rate varies within a step.
- ASTM D7582 proximate analysis on the as-determined basis (rescaled to the mass at start), plus the dry basis.
- PerkinElmer files use the corrected weight instead of "Unsubtracted Weight"; unitless Kelvin temperature columns are
  detected; TRIOS multi-sheet times are made continuous.

**Datenaufbereitung 0.3.0**
- Dixon's Q test refuses an untabulated α (the 0.05 column was used silently); two-sided tests flag only the end with
  the larger Q; one-sided tests use the 2α column.
- Times with a UTC offset are converted to UTC (the offset was dropped); a DST jump inside a series gives a warning.
- Replicate means carry the flags of their member rows (they were cleared).
- Signed quantities (Δ…, Änderung, Differenz, Verlust …) are no longer flagged as impossible when negative.
- A change to flags alone creates a new dataset version; live child datasets are recomputed.
- CSV export: two new final columns, "verwendet" and "Markierungen".

**Elementrechner 0.11.0**
- R and F are exact (N_A·k, N_A·e) at full precision everywhere; displayed results are unchanged.

### Fixed

- **Report editor and hub:** the module version in provenance is taken from the module that computed the result; an
  issued result is moved to `lab/_removed/` instead of being deleted; shared dataset version numbers are never reused;
  the provenance chain of a derived dataset reaches the raw file; the Refresh mode (pin or live) is stored and stated.
- **Zugversuch:** the fit-window text describes the greedy search and states the tolerance; the hold text uses the
  configured threshold; a yield onset compared with Rp0.2 is labelled "not like with like"; idealised curves are
  labelled "for orientation only"; each material shows its value type (minimum, typical …), unverified sources are
  marked and wood E values are labelled bending moduli; imported materials are checked for source and numbers;
  standards without a confirmed edition say "check edition".
- **Mikroskopie:** non-square pixels are handled throughout; TIFF ResolutionUnit is honoured; the Minimum/Intermodes
  and Moments thresholds handle edge cases; "Hintergrund abziehen" is renamed "(Graustufen-Öffnung)" / "(grey-scale
  opening)", because it is not a rolling ball; citation key `soille2004`.
- **Rechner:** the report no longer crashes on "nicht definiert"; Levenberg–Marquardt reports convergence; graph
  regression rows give parameter uncertainties; Lineweaver–Burk is named and its bias noted; double roots are found in
  formula cards; rational roots with large denominators are found exactly; `ch_pOH` states pKw = 14 at 25 °C (new card
  with pKw); `hard_Rm` is marked as a rule of thumb; ISO titles in English; Trost 1991 and Numerical Recipes cited
  completely; 282 formulas.
- **FTIR:** band normalisation refused for T/R spectra; ASTM E1252 no longer cited (it is not implemented);
  Savitzky–Golay cited only where used; Harrick 1967 (ATR correction), Lieber 2003 (polynomial baseline),
  Silverstein 2014 and Cowger 2021 added; Open Specy sources completed or marked "not verified"; mixture fractions
  labelled area shares (not mass fractions); guessed units shown and selectable ("Einheiten …"); SPC x types honoured;
  OPUS extensions `.0`–`.9` accepted; the band-area table header in reports.
- **TGA:** Senum–Yang approximation coefficient (88x → 86x; Vyazovkin Eₐ changes by less than 0.05 kJ/mol); the
  Vyazovkin method cites the 1997 paper it implements; replicate mean ± s from unrounded values; the search weight is
  passed and adjustable; ASTM E1582 cited with the temperature calibration; ASTM editions marked "to be filled in".
- **Datenaufbereitung:** ODS files with long empty runs no longer shift columns; reading caps raised and every
  truncation reported; the type of a stated uncertainty (u, U with k, SD, SE, CI) can be recorded; Parquet gives a clear
  message when pyarrow is missing; the residual rule is described as a rule of thumb, the IQR fences as Hyndman–Fan
  type 7 quantiles, Grubbs as the sequential procedure; Hampel window optionally in x units.
- **Tests and CI:** golden comparisons tolerate floating-point noise near zero and figure-size differences between
  matplotlib releases (both failed on Python 3.10 only); pyarrow is installed in CI.

## [0.1.0] – 2026-11-18

First public release.

| Component | Version |
|---|---|
| Report editor and hub | 0.1.0 |
| Zugversuch (tensile test) | 1.2.0 |
| Mikroskopie (microscopy) | 1.2.0 |
| Rechner (calculator) | 1.3.0 |
| FTIR | 1.4.0 |
| TGA | 0.12.0 |
| Elementrechner (chemistry) | 0.10.0 |
| Datenaufbereitung (data purification) | 0.2.0 |

Highlights:

- **Report editor:** a LaTeX editor with projects, templates, a bibliography, SyncTeX, and results from the
  analysis modules (figures, tables, values, data, citations, text blocks) kept in step with the analysis by
  **Refresh**, plus revisions and provenance (Folio Lab version, module version and SHA-256 of every source file).
- **Analysis modules:** tensile tests from IMADA `.flps` files or datasets; micrograph processing and particle
  analysis; FTIR processing, band analysis and library search; TGA steps, composition, kinetics and library search;
  data purification into typed datasets with units; a calculator with units, 281 sourced equations, an equation and
  system solver, fits and large-dataset graphs; a chemistry calculator.
- **Shared data:** versioned datasets and values that can be shared between modules, either live or pinned to a version.
- **Documentation for citing:** one methods-and-validation page per module (`docs/methods/`), a validation overview
  (`docs/VALIDATION.md`) and a licence record for every data source (`THIRD_PARTY_NOTICES.md`).
- **Reference data:** only data that may be redistributed is included. Five sets that may not be redistributed are
  added on your computer by `python tools/fetch_optional_data.py all`:
  - the IUPAC pKa dataset;
  - NIST SRD 46 and the NIST ASD ionisation energies;
  - the Burcat thermochemical database;
  - 1,486 Open Specy spectra with restricted licences.

  Every module works without them. The tests that need them are skipped and say so.
- **Tests:** 645 automated tests; the tensile module is tested on a synthetic curve with a known answer, because real
  measurements are not published.
