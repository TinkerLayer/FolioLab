# Validation

This page says how Folio Lab's results are checked, what the checks cover and what they do not. If you use Folio Lab
in a publication, read it together with the methods page of each module you used ([docs/methods/](methods/README.md)).

## Status

Folio Lab is research software at version 0.x. Its computations are covered by automated tests (below), but they
have **not been validated independently**, by an inter-laboratory comparison or by a certified reference material.
Treat a result like the output of any new evaluation procedure:

- check it against a known case in your own laboratory;
- report the Folio Lab and module versions (recorded in every result, see [Citing](#citing-a-result));
- state the settings that differ from the defaults.

Every methods page ends with a list of **known limitations**. These are part of the validation statement.

## Running the tests

The tests need only the packages in `requirements.txt`; `scipy` is used by some tests for independent reference
values (`pip install scipy`).

```bash
cd sdk/python
python -m unittest discover -s tests
```

For one module (Windows PowerShell; on Linux/macOS use `:` instead of `;` in PYTHONPATH):

```bash
cd modules/tga
$env:PYTHONPATH = "..\..\sdk\python;."
python -m unittest discover -s tests
```

These end-to-end checks run outside the unit tests:

```bash
python tools/e2e_datasets.py
node tools/test_lab_revisions.js
node tools/test_report_import.js
node tools/test_folio_import.js
node tools/test_export.js
node tools/test_lab_forks.js
node tools/test_report_parts.js
node tools/test_lab_uses.js
node tools/test_cus_edit.js
node tools/test_methods_dedupe.js
node tools/test_import_manager.js
node tools/test_hub_storage.js
node tools/test_hub_http.js
node tools/test_hub_tools.js
node tools/test_hub_routes.js
node tools/test_hub_gaps.js
node tools/test_hub_i18n.js
node tools/test_lab_bib.js
node tools/test_lab_core.js
node tools/test_lab_web.js
node tools/test_lab_kept.js
node tools/test_install_data.js
```

- `tools/test_install_data.js`: the one-stop command for the optional reference data (`scripts/install-data.js` →
  `tools/install_data.py`): a dry run lists every keyless part with its terms and downloads nothing, `--list` shows
  terms and citations, and without a terminal the terms are never accepted silently.
- `tools/e2e_datasets.py`: an Excel file goes through the data preparation, is shared as a dataset, used by Rechner,
  Elementrechner, TGA and FTIR, and ends in a report bundle. Every step is checked.
- `tools/test_lab_revisions.js`: report revisions and provenance (`server/lab.js`).
- `tools/test_lab_kept.js` (3 checks): a new revision keeps the files of the old one that a `.tex` file of the report
  still names (a chart from *Daten → Diagramm* reading `lab/<slug>/<file>.csv`, a figure named without its extension);
  a file the new result brings itself replaces the old one; a file nothing names goes with the old revision.
- `tools/test_report_import.js` (9 checks): the piece extractor; importing figures, equations, sections, values,
  whole results, shared values, a shared data table and index values with their files, references and macros; live,
  pinned and copied links (stale after a source change, Update); a clashing cite key; the portable ZIP and its
  re-import. The last check compiles with LaTeX (pdfLaTeX, Biber, BibTeX): the report with imports, the portable ZIP
  alone, inside a foreign natbib/BibTeX document and inside a biblatex document with cleveref. It is skipped when no
  LaTeX is found.
- `tools/test_folio_import.js` (7 checks): *Import from Folio* on the hub side: the whole bundle is kept and the
  pieces not chosen are marked hidden; Short, Full and own choices of the methods sentences give the expected running
  text (same composition as `labbundle.compose_methods`); the "source changed" hash follows the environment's files
  and report request but not its view state.
- `tools/test_export.js`: export ZIP from synthetic environments: file layout DE/EN, selection by piece, unchanged
  measurement files and SHA-256 in manifest.json, values CSV quoting and decimal comma, table CSV from LaTeX, \labval
  resolved in plain texts, sources de-duplicated across environments, route with the environment's raw store.
- `tools/test_report_parts.js` (7 checks): report pieces cite and describe only what they show, on the hub side with a
  stand-in module: a plain curve has no reference source and one methods sentence; Full drops steps of pieces not
  shown; a hidden envelope loses its sentence and citation and gets them back when the variant is removed; a hidden
  reference keeps its source only while another kept piece cites it; Refresh keeps edited sentences. The captions and
  citations of the real modules are checked in their own suites and in `sdk/python/tests/test_parts.py`.
- `tools/test_methods_dedupe.js` (13 checks): repeated methods text in a report. Sentences are compared by printed
  content (values and bibliography entries, not keys); a changed value or source stays; a referenced label stays; the
  back-reference names the entry that holds the text; only the build copy changes and switching off restores it.
- `tools/test_import_manager.js` (17 checks): deleting from a report. A whole result leaves the lab folder with its
  variants, also when it was issued, and Undo brings it back. One piece takes its files, the methods sentences and
  references only it needed, its variants and its copies in old revisions, and stays gone after Refresh. A figure and
  a data set with the same id stay separate. A deleted value takes the sentence that prints it; in a table row it
  prints a dash. In the user's text only that piece goes, and values in math or in command arguments are frozen, so
  the document still compiles.
- `tools/test_lab_forks.js` (8 checks): table variants (hidden columns, decimals with point or comma, units kept,
  refusal for spanning cells or rules); a table, text and caption variant is its own result with its own label and
  leaves the original unchanged; editing a variant again updates it in place; a figure without a stored source cannot
  be restyled; changing the methods selection afterwards. That a style in the request redraws the named figure is
  checked in `sdk/python/tests/test_labstyle.py` and, through a real module, in Werkstoffe's tests. Preview, saving a
  styled figure and a table variant from the Lab dialog and the editor's context menu, a live variant following a
  Refresh of its original, and compiling the report were checked on a scratch hub during development. The SDK side (`bundle_of` for a
  stored, not active environment) is in `sdk/python/tests/test_labproject.py`. Importing a figure and values from a
  Zugversuch environment, compiling, link state, Refresh and Update were checked end to end on a scratch hub during
  development (not part of the automated tests). The Werkstoffe compendium and info board (chart selection, pins,
  frames, undo, reload, report export in German and English, leaving out a flagged pin, Refresh) and the transfer of
  project index values into each module were also clicked through on a scratch hub.
- `tools/test_lab_uses.js` (10 checks): the text helpers for results in `.tex` files, such as the placement of figure
  floats.
- `tools/test_cus_edit.js` (8 checks): the helpers of the figure editing window: style groups, what an element looks
  like with its group, range selection, find and replace across labels.

- `tools/test_hub_storage.js`: the hub's storage: atomic writes and backups, damaged metadata kept aside, version check
  on save (409), file history and trash with retention, project trash, ZIP limits and CRC, module process reclaim,
  compile slot, deadline and stale PDF, staged save and restore of the lab folder.
- `tools/test_hub_http.js`: a throwaway hub started by the script (port 4393, `HUBTEST_PORT` changes it) with data in a
  temporary folder: `Sec-Fetch-Site` and `Origin` checks, bad URLs, nosniff and the sandbox policy for user SVG and
  HTML, 409 on a stale save, trash, that a GET export no longer issues a revision, compile slot and stale PDF, Biber for
  biblatex, and one module process for parallel first requests.
- `tools/test_hub_tools.js`: project search and replace (preview, per-file version, history snapshot), word count that
  follows `\input`, rename with updating of references, project ZIP metadata.
- `tools/test_hub_routes.js`: the writing-tool routes on a throwaway hub (search, replace, word count, rename, history
  restore, ZIP with settings). `tools/test_hub_gaps.js`: stored bundle warnings, the portable export's bibliography,
  duplicating a project with and without history, the mathematics of the PDF text search.
- `tools/test_hub_i18n.js`: the German wording of server messages.
- `tools/test_lab_bib.js`: the bibliography entries the hub writes (protected title capitals, sort key for entries
  without an author). Whether BibTeX and biblatex then compile without warnings was checked by hand with the bundled
  MiKTeX, not by this script.
- `tools/test_lab_core.js`, `tools/test_lab_web.js`: the pure logic of the browser scripts without a browser: number
  parsing and formatting, CSV, escaping, tick values, plot mathematics, hotkey parsing, table comparison, file type
  matching. Dialogs, tabs, menus and drawing are not run by any automated test. The send dialog was last run by a script in
  a headless browser against a throwaway hub (title follows scope and language, a typed title is kept, send stores the
  result); that script is not part of the suite.

All of them use temporary folders or no files at all and never touch your projects.

GitHub Actions runs all suites on Windows with Python 3.10 and 3.12 on every push
([.github/workflows/tests.yml](../.github/workflows/tests.yml)). Once a week, and on demand, a second job downloads
the [optional reference data](../THIRD_PARTY_NOTICES.md#optional-data-not-in-the-repository) and runs the
Elementrechner and FTIR suites with it.

## What the tests cover

| Suite | Tests | Skipped in the public repository | Methods page |
|---|---|---|---|
| SDK (`sdk/python/tests`) | 1509 | 20: eighteen tests of the stability constants need the optional NIST SRD 46 data, the ionisation-energy unit test the optional NIST ASD data; the check of the page script needs the local Node in `tools/node` | [provenance](methods/provenance.md), [rechner](methods/rechner.md), [uncertainty](methods/uncertainty.md) |
| Datenaufbereitung (data preparation) | 197 | 5: four page checks need the local Node in `tools/node`; writing `.xls` needs a writer that is not installed; reading `.xls` is tested via xlrd. Without pyarrow the Parquet tests are skipped too | [datenaufbereitung](methods/datenaufbereitung.md) |
| Diagramme (graphs) | 271 | 0 | [diagramme](../modules/diagramme/README.md) |
| Elektrochemie (electrochemistry) | 19 | 0 | [elektrochemie](methods/elektrochemie.md) |
| Elementrechner | 494 | 54: need optional data (stability constants, Burcat, NIST ASD, IUPAC pKa) | [elementrechner](methods/elementrechner.md) |
| FTIR | 167 | 4: need the optional Open Specy spectra | [ftir](methods/ftir.md) |
| Mikroskopie (microscopy) | 141 | 0 | [mikroskopie](methods/mikroskopie.md) |
| Rechner (calculator) | 341 | 1: the check of the page script needs the local Node in `tools/node` | [rechner](methods/rechner.md) |
| TGA | 174 | 1 or 2: one checks the hint shown when `pyngb` is missing (skipped when it is installed), one reads a table with the real `pyngb` (skipped when it is missing) | [tga](methods/tga.md) |
| Werkstoffe (materials) | 390 | 2: the info board page checks need the local Node in `tools/node` | [werkstoffe](methods/werkstoffe.md) |
| Zugversuch (tensile test) | 259 | 0 | [zugversuch](methods/zugversuch.md) |
| Bibliothek (library) | 22 | 0 | [library](../modules/bibliothek/README.md) |
| **Total** | 3984 | 87 | |
| Hub scripts (`tools/test_*.js`), 23 scripts | all pass | those that need LaTeX are skipped when it is missing | – |

Run of 13.12.2026 (suite version 0.9.34): 3949 Python tests and all 23 hub scripts, every suite in the full working folder; SDK and
Elementrechner also in the public repository layout. No failures after a correction of one FTIR test
(`BundledLibraryTest::test_measured_references_found_and_collapsed`): it had filled the range in which a reference was not measured with zeros.
The FTIR suite was run again for 0.9.36 with 6 new tests (167); the other suites were not affected. For 0.9.37 the SDK (1509) and
Elementrechner (492) suites were run again. Nine SDK tests in `test_antideriv.py` hit their 12 s time limit on the busy machine and
passed when that file was run alone. For 0.9.38 the Elementrechner suite was run again with 2 new tests (494).

The counts come from one run of every suite on one machine (Windows 11, Python 3.12); the
run date and the suite version are stated with them. With the optional data installed
(`python tools/install_data.py`), all Elementrechner and FTIR tests run.
A skipped test always names its reason and, for optional data, the command that adds it.

### Kinds of test

1. **Known-answer tests.** Synthetic input with an analytically known result. Examples:
   - a tensile curve with E = 70 GPa and a known Rm;
   - TGA runs of calcium oxalate monohydrate with the theoretical losses of 12.33 / 19.17 / 30.12 %;
   - multi-rate TGA data generated with a set activation energy;
   - images with discs and rectangles of known area;
   - fits of noise-free functions with known parameters;
   - balanced equations with a unique solution.

   These are the strongest checks of an algorithm. Since 0.2.0 each module also has a file of known-answer tests
   for its corrected methods (`tests/test_science.py` or `tests/test_known_answers.py`), for example:
   - TGA: Friedman, Ozawa–Flynn–Wall (ASTM E1641 iteration), KAS, Starink and Vyazovkin recover Eₐ = 150 kJ/mol within
     0.5 % on data generated independently with scipy; Student t quantiles against `scipy.stats.t.ppf`;
   - Mikroskopie: TIFF resolution units, non-square pixels, the Miles–Lantuéjoul edge correction exact on average over
     all translations of a periodic field, perimeter against the contourpy level-½ contour;
   - Rechner: integrals, derivatives and fits against analytic values and scipy (`integrate.quad`,
     `optimize.curve_fit`, `special.sici`);
   - FTIR: band areas and widths of T/R spectra against the analytic Gaussian, ALS against a sparse solver, NNLS
     against `scipy.optimize.nnls`;
   - Zugversuch: At/A and Agt/Ag on a synthetic curve with E = 70 GPa, work to fracture against the closed form,
     the Ramberg–Osgood reference curve; load peaks on synthetic sawtooth curves (exact line and exponential envelopes,
     peak counts at 2 / 5 / 10 % thresholds, drop, ratio, reload stiffness and segment work against closed forms, the fit
     window from the first loading; the elastic/plastic division off for curves with 2 load peaks, and no yield
     onset after the maximum or the first load peak);
   - Datenaufbereitung: Dixon r10 critical values against the null distribution (within 0.003, except n = 4,
     α = 0.01: table 0.926, computed 0.921, flagged), UTC and DST handling;
   - Werkstoffe: Cu, Si, NaCl, corundum and rutile line positions and extinctions, Williamson–Hall recovering a set
     size and strain, the ASTM E1049 rainflow example, the E399 SE(B) factors, E112 grain sizes, Tafel and Norton
     parameters recovered from generated data, the ideal Cu–Ni solution against its closed form; in the lattice
     model the Arrhenius vacancy fraction, the classical high-temperature limit of the Debye ⟨u²⟩, the lever-rule
     cementite fraction, carbon on octahedral sites of austenite, and the in-plane coordination of (111), (100), (110)
     and (0001) layers; in the structure tool a structure record for every material of the database, all of them built
     at 20 °C with known references, bond lengths and non-bonded contacts of all 28 polymer chains, the fibre periods
     of PE (Bunn 1939), PP, PTFE and POM helices, views that change across Ac3, the Al solvus and Tm, and the steel
     and Al heat-treatment paths (martensite after quenching, 3rd tempering stage at 400 °C, supersaturated solid
     solution and peak ageing for T6). The phase diagrams: every system closes its regions, and the lever rule
     inside every two-phase region gives fractions that sum to 1. The heat treatment places martensite in-between
     frames only below Ms, in rising order, and austenite only above Ac1. The microstructure library: every sketch
     stays inside its view and its size budget, transformed fractions never fall as progress rises, the Bain c/a runs
     from √2 to the Roberts value, and every source resolves.
   - Measurement uncertainty (SDK, `test_uncertainty.py`): the worked examples of JCGM 101 (GUM Supplement 1). §9.2,
     the additive model with four normal inputs, gives u = 2 and the interval ±3.92; with rectangular inputs Monte Carlo
     gives ±3.88 against the GUM ±3.92. §9.3, the mass calibration, gives the GUM u = 0.0539 mg and the Monte Carlo
     u ≈ 0.075 mg with the interval [1.087; 1.383] mg. Also checked: Welch–Satterthwaite degrees of freedom and
     k from Student t, correlated inputs (a − b with r = 1 gives u = 0; a + b with r = 0.5 gives √3, by GUM and by Monte
     Carlo), the worst case at the corners of the limits,
     the warning for a strongly non-linear model, rounding per GUM 7.2.6, and correlation kept through chains of own
     equations. Werkstoffe checks the K_Q budget, type A from repeated hardness indents and the comparison of all four
     methods.
2. **Independent reference values.** Results compared with numbers that do not come from Folio Lab's own code, such
   as values computed with scipy, tabulated values from NIST-JANAF, NIST ASD or textbooks, and worked examples from
   standards or papers. The expected value and its source are written next to each assertion.
3. **Golden (regression) tests.** A complete report bundle (figures, tables, values, methods text, citations) for a
   fixed input is compared with a stored reference in `tests/golden/`. They detect *unintended changes*. They do not
   prove that the stored result is right, which is what kinds 1 and 2 are for. To regenerate after an intended change,
   run with `FOLIO_GOLDEN_UPDATE=1` and explain the change in the commit. Time stamps, local paths, ids and the
   module version in the Folio Lab software sentence and its citation are masked, so a release alone does not change
   a golden file; every other version number (for example of a cited database) is compared. The tensile module's
   golden test runs on the synthetic curve, because real measurements are not published.
4. **Format tests.** Readers and writers, tested on synthetic files in each documented format. Where no real file
   from an instrument was available, the methods page says so.
5. **Server and workflow tests.** The local HTTP interface of each module, the report bundle, *Refresh* and
   revisions.
6. **Regression tests for corrected results.** Every wrong result that was found and fixed has a test against an
   independent reference value: a value computed by hand or in closed form, a quantity built into synthetic data, or
   scipy. Examples: a band of known absorbance on a sloping baseline for the FTIR baseline on transmittance; moisture
   lost during a hold for the TGA composition; activation energies built into generated runs for the kinetics heating
   rate; two images of one object at two scales for the Mikroskopie units; extensometer noise of known size for the
   tensile strain; `round(2.5)`, `round(-2.5)`, the ionic strength of 0.1 M NaOH and `-log10(c/1 M)` for the Rechner;
   the equivalent amplitude of a compressive mean stress for Goodman and Soderberg; the annulus area π·t0·(d0 − t0) of a
   tube (20 mm outer diameter, 2 mm wall: 36π mm²); the hypotenuse of the two uncertainty parts of s = g·t²/2 with an
   own constant g that has a `u`. The old value is named in the test or its comment.
7. **Message coverage tests.** In FTIR, TGA, Mikroskopie and Zugversuch a test (`tests/test_messages.py`, or a scan of
   the source) fails when an error or warning that the package can raise has no English wording, so a page in English
   does not show a German message. The Elementrechner checks its naming and stereochemistry reasons against its English
   glossary. Free text from data files is not translated and not covered, and the other modules have no such test yet.
8. **Foundation tests.** The shared Python (`labserve`, `labfs`, `labnum`, `labtaken`, `labmeta`, `labroutes`, `labmsg`,
   readers, bundles, library) and the hub's storage and HTTP layers have their own suites. The TGA suite also checks that
   its page loads the shared scripts in the right order and that its server serves every one of them.
9. **Library sync tests.** Each module has a test that its `/api/meta` answer carries `library_sync` and that an
   unreadable library file is reported there.
10. **Duplicate ids.** The Python suites run with `FOLIO_STRICT_IDS=1`, so a bundle that uses a figure, table, data or
    value id twice fails its test. For a user the same case is a warning in the bundle and never blocks a report.

Each methods page lists, per computed quantity, the tests that check it and their expected values.

## The source check

Every cited source has a check record in `sdk/python/labcalc/data/source_checks.json` (read by
`labcalc/source_checks.py`; the table is generated into [SOURCE_CHECKS.md](SOURCE_CHECKS.md) by
`tools/build_source_table.py`). A check compares a value, an equation or a statement with the original and records what
was compared, where and when. Nothing is marked as checked without such a record.

**Four levels per source:** values compared (value, unit and conditions of everything the source carries), partly compared
(per property: matches, value matches but conditions not shown, differs, absent), catalogue only (title, authors, edition
confirmed in a catalogue; this does not show that the source contains the value) and not reached (a paid standard, a book,
or a PDF that was not opened).

**Single statements (`seen`).** A source keeps its level even when one statement of it was found in the original. That
statement is recorded under the source with a state and a locator:

- `match`: exactly this statement stands at the locator (page, section, table or abstract). Only then does the statement
  lose its † mark.
- `part`: only part of the statement stands there. The † mark stays and the note says what is missing.
- `differs`: the original says something else. The † mark stays, and the value is left unchanged until someone decides.
- `absent`: the document was opened and does not contain the statement at all. The † mark stays; the record says so, which is
  different from a source that could not be fetched.

**Marks in the Werkstoffe compendium and the info board:**

| Mark | Meaning |
|---|---|
| ✓ | the statement was found in the original (a tooltip gives the locator), or every value of its source was compared |
| ◐ | the source was partly compared |
| ○ | the reference is confirmed in a catalogue, the content was not compared; shown next to the other mark |
| † | not checked against the original, or the original differs, or the statement is open (no traceable source) |

The tests (`modules/werkstoffe/tests/test_kompendium_kb.py`) require that a statement counted as checked has either a
`seen` record with a locator or a value-level source record. They cannot tell whether the original says what the record
claims; that is the part of the check that a person did.

**What the second round of the check found.** 421 source records; the open pages and the Crossref catalogue were
read, no ASTM page was requested. Values compared: 12 (two more than before: the CODATA key values for thermodynamics and
the NIST ionisation energies). Statements found in the original: 3 (two more). Of 120 DOIs compared with Crossref, 99 agree,
15 differ in harmless ways and 6 were registered with DataCite; two catalogue records were completed from Crossref. One
attribution of a hardness factor to a textbook was removed because the textbook was not seen. Matching a DOI in a catalogue removed no †
mark.

**What the third round found (data sheets and open articles).** 27 manufacturer data sheets and 2 open articles were
opened and compared statement by statement; five sources could not be fetched (a certificate error, a bot check, a server
error, two pages that are not documents), and the record says that this is a fetch failure, not a finding. No ASTM page was
requested. The source check now holds 119 `seen` entries: 66 match, 41 part and 12 are absent from the document.
A match counts only when value, unit and condition stand in the document; a yield stress used as Rm, a bound, or a bending
value used as a tensile one counts as a part. The † mark stayed on 1526
statements (1087 rest only on unchecked sources, 439 mix checked and unchecked parts), because every statement that was
found in a document still has a second, unchecked source.

**Eight values settled by a second source.** PEEK 450G now follows the Victrex data sheet of March 2026: E = 4.0 GPa and
A = 25 % (the July 2014 revision gave 45 %, and the product page still shows it). Kapton HN E is now 2.76 GPa as in DuPont
EI-10206 (5/21); the 12/16 edition gave 2.5 GPa. Its 69 MPa is labelled as DuPont's yield point at 3 % strain, not a 0.2 %
proof stress. EN AW-5083 keeps E = 70 GPa and now cites a sheet that states it; suppliers range from 70 to 72 GPa.
Nickel 200 E is now 205 GPa, as in its cited bulletin. EN AW-5052-H32 keeps
Rp0.2 = 130 MPa, the EN 485-2 minimum, and now cites a document that states it; the 160 MPa of the earlier sheet is the
ASTM B209M minimum. EN AW-6061-T6 keeps E = 68.9 GPa (10,000 ksi) and A = 12 %, which applies to 1/16 in sheet; the 17 %
of the Kaiser sheet is for a 0.5 in round specimen, and that sheet prints 68.3 GPa beside 10.0 × 10³ ksi, which do not
agree. EN 485-2 and the Aluminum Association tables themselves were not read.

**Honest limits of the check.**

- The † mark stays on anything that was not seen in the original. This is the default, and most statements are in
  that state: of 2021 compendium statements, 1087 rest only on unchecked sources and 1526 carry † at least in part.
- A catalogue match (○) is not a value check. A DOI that resolves shows that the paper exists, not that it contains the
  number.
- The data sheets and open articles were opened in the third round (see above), but a match in one document does not remove
  the † mark while another source of the same statement is unchecked. Five sources could not be fetched; their statements
  keep their marks.
- Most sources of the compendium (81 sources, counted before the eight values above were settled) are paid standards and handbooks that were
  not available. Only one of them is open access.
- Constants of the ASTM E112 grain-size equations are not verified against the standard: the code uses −6.6457 lg ℓ̄ − 3.298;
  open secondary sources give −6.643856 and −3.288. The grain size numbers differ by at most 0.009. Both modules that use
  them cite the standard, and no value check against the standard is on record.
- The check is a comparison at one date. A web page can change; the record names the date.

## What the tests do not cover

- **Real instrument files.** Most readers are tested on files written to the documented format, not on exports from
  every instrument and software version. Check the first import of your own files against the instrument software.
- **Literature values that were transcribed by hand** and are not yet checked against the original:
  - ionic radii (Shannon 1976, `labcalc/radii.py`);
  - acid–base indicators (Harris 2016, `labcalc/data/indicators.json`);
  - mean bond enthalpies and cryoscopic constants (Atkins, `labcalc/bonds.py`, `labcalc/vapor.py`);
  - Joback group values (`labcalc/joback.py`): all 615 table cells match the Wikipedia reproduction they were taken
    from, but Joback & Reid 1987 itself was not read;
  - the property values added to the shared materials database in 0.3.x (`labcalc/data/materials.json`, marked
    `nicht_geprueft` per entry; shown as ⚠ in the Rechner picker). The Rechner tests check units, lookups and
    citations, and a few values against textbook worked examples (Cu density from its lattice parameter, Bragg angle
    of α-Fe), not every tabulated number;
  - the Cromer–Mann form-factor coefficients (`modules/werkstoffe/werk/formfactors.py`, transcribed without the
    original at hand; checked by f(0) = Z and computed line orders) and the phase-diagram key points
    (`werk/data/diagrams.json`);
  - the corrosion signature windows (`labcalc/data/corrosion_signatures.json`: E_corr, i_pass and E_b windows of
    twelve alloy classes, reference-electrode potentials), compiled from textbooks and standards named per row and
    compared with accessible sources on 2026-12-05 (the printed textbooks themselves were not reached; `check` record
    per row); the classification they feed is a consistency statement and says so on the page and in the report;
  - in 0.9.1 (EC-3, EC-4, EC-6): the CRC values among the standard potentials (six couples, compared with a copy, not
    the printed volume), the reference potentials taken from Sawyer et al. and the Fc⁺|Fc value (not read), the 30 N
    and W forms of PREN and the CPT defaults of ASTM G150 (secondary sources only). Bratsch 1989, the Metrohm and
    HORIBA tables, ASTM G1-90 and DNV-RP-B401 (2010) were compared value by value;
  - in 0.9.2 (EC-5, EC-14): the galvanic series (a web transcription of Calder 1995, itself after LaQue / ASTM G82;
    neither original read), the compatibility limits (Eun 2020 via a secondary page) and the PREN windows of the
    signature classes (computed from EN 10088-1 composition limits taken from producer data sheets);
  - in 0.9.3 (EC-7, EC-9): the 26 limiting ionic conductivities (CRC table) and the KCl calibration values (ASTM
    D1125), both as commonly quoted; Pourbaix's atlas was not seen, its Cu and Zn lines are compared with textbook
    quotations. The Pourbaix diagrams themselves are computed from `thermo.json`, whose CODATA and NBS values are
    checked as before;
  - in 0.9.5 (EC-8): the battery materials table (potentials, practical capacities, anode densities as commonly
    quoted from Nitta et al. 2015; the article's tables were not opened). The theoretical capacities are checked
    against n·F/M.

  The data file or code records this. For ionic radii and colligative constants, the result in the Elementrechner also
  shows it. See [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
- **What the source check covered.** [SOURCE_CHECKS.md](SOURCE_CHECKS.md) lists all 440 source records. Values, units
  and conditions were compared with the original for 19 sources and in part for 12. For 253 sources only the catalogue
  details were confirmed, which leaves the † mark in place. The other 156 were not reached, mostly paid standards and
  books, or PDF data sheets that were not opened. The catalogue status of ASTM standards is not listed in this edition. Compared in full: CODATA 2022 constants, CODATA key values for
  thermodynamics, CIAAW atomic weights and isotopic compositions, NIST ionisation energies, and 40 PubChem element
  values. All 12 Antoine sets match the NIST WebBook.
- **Citations and tables not yet verified against the original publication or standard.** For example: the Dixon
  critical values (checked numerically against the null distribution, not against Rorabacher 1991), the procedures of
  ASTM E1641, E1877 and D7582 in the TGA module, the hardness–tensile-strength factor in the Rechner, edition years of
  several standards, and some material sources in the tensile module. Each methods page names these and the program
  marks them.
- **The Werkstoffe compendium as a reference.** Of its 254 sources (counted at the first check date), 6 were compared
  with the original, 10 in part, 99 are marked as not checked and 139 have no value check on record. For 191 of the 254 at
  least the catalogue details are confirmed. Of its 2021 statements, 1087 rest only on unchecked sources, 439 mix checked
  and unchecked parts, and 318 have no traceable source yet and are marked as open. Only 3 statements are fully checked
  (found one by one in the original, and no other unchecked source); the 66 statements found in a data sheet or article
  keep †, because each has a second source that is unchecked. No value is left that differs from its cited original
  without a decision. The tests check that each statement carries its citation
  and status, not that the cited work says what the statement says.
- **Behaviour on other operating systems.** Linux is checked on every push by the CI job `linux` on a fresh Ubuntu
  24.04: the README's Linux steps, every module started through the hub, every template compiled, and all test
  suites. Other distributions and macOS are not tested.

## Citing a result

Every result sent to a report stores a `bundle.json` in the project with a `provenance` block:

- the Folio Lab version (`suite_version`);
- the module and its version (`module_id`, `module_version`);
- the SHA-256 of each measurement file kept with the result (`source_sha256`);
- the methods used.

The full request is stored as well, so *Refresh* can recompute the result and keep the previous revision. A report
exported as ZIP contains `dependencies.json` with the same information for every result. To cite the software itself,
use [CITATION.cff](../CITATION.cff) and give the version.

## Reporting a wrong result

Please open an issue with:

- the input (or a synthetic file that shows the problem);
- the settings;
- the value Folio Lab gave;
- the value you expected and where it comes from.

See [CONTRIBUTING.md](../CONTRIBUTING.md).
