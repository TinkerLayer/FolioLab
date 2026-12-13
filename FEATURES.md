# Folio Lab – all features, all modules

One page for the whole suite: what is built, what its limits are, and what is still planned. Each module's guide
(`modules/<id>/README.md`) has the step-by-step use, and `docs/methods/<id>.md` the methods, defaults and validation.
The Elementrechner has its own `modules/elementrechner/FEATURES.md` with more detail.

Legend: **built** = in the app (module features are covered by each module's tests) · **partial** = usable, a named part is missing ·
**planned** = agreed, not started · **proposed** = suggested, order or scope not decided yet.

## At a glance

| Module | Version | What it is for | Test methods |
|---|---|---|---|
| Report editor (Folio) and hub | – | LaTeX reports, projects with trash, file history and save-conflict handling, search and replace, module launcher, results in reports with revisions, import from module environments, German and English | smoke test (compiles every template), `suite-test.js`, revisions, report-import and Folio-import tests, hub storage, HTTP, tools, routes and gaps tests |
| Shared SDK (`sdk/python`, `sdk/web`) | – | Calculation core, sources, environments, sharing, datasets, index, provenance, shared server, files, numerics and page parts, library, materials database | 1509 |
| Zugversuch (tensile test) | 1.10.4 | IMADA `.flps` force/stress curves, tests from datasets, material comparison, ISO 6892-1 values, series statistics, true curve, load peaks of progressive failure, graphs in N, MPa or both with a preferred legend unit, the data behind every figure, R_m and R_p0,2 to the project index, PDF report | 259 |
| Mikroskopie (microscopy) | 1.9.3 | Micrographs: processing, threshold, watershed, measuring, particle analysis, grain size, phase fractions (both to the project index), comparison with a dataset, the data behind every figure | 141 |
| Rechner (calculator) | 1.17.3 | Units, sheets, line variables, 365 sourced equations (incl. materials science), sourced materials database (`mat()`), equation and system solver, symbolic derivatives, graph with large datasets and fits, matrices, drawn equation templates, values with origin | 341 |
| FTIR | 1.12.0 | IR spectra: processing, bands, band fitting, groups, library search, mixtures, OPUS, replicates, spectra from datasets, the data behind every figure | 167 |
| TGA | 0.20.4 | Thermogravimetry: steps, composition (molar masses from the suite's atomic weights), library search, kinetics, DSC, TGA–FTIR, runs from datasets, the data behind every figure | 174 |
| Elementrechner (chemistry) | 0.28.0 | Equations, substances, thermochemistry, designer, redox, electrochemistry, pH, lab workflows, nuclear, kinetics (also from datasets), speciation with several metals and precipitation, content determination by titration and gravimetry; titration results to Rechner's `ch_titration`; the data behind every figure | 494 |
| Datenaufbereitung (Data Purification) | 0.9.2 | Excel/CSV/typed tables → marked, parsed, cleaned datasets with units, outlier flags, templates, exports, report; electrochemistry files and columns; used by Rechner, Elementrechner, TGA, FTIR, Diagramme | 197 + `tools/e2e_datasets.py` |
| Bibliothek (library) | 0.2.3 | The window of own substances, materials, equations, constants, units, devices, crystal phases, IR bands, specimen shapes and corrosion classes, with import plan and backups; see section 2 | 22 |
| Werkstoffe (materials) | 0.20.5 | Ashby selection with ranges and selection card, search over the whole module, compendium as a reference work (196 entries, citations at statement level, open statements marked), info board with report export, designation decoder, own values, material cards, crystallography, structure of every material at T and along a heat treatment, lattice model, XRD files, about 30 phase diagrams (schematic and computed), steel, laminates, fatigue, Weibull and fracture, hardness, corrosion (OCP, Tafel, passive range, breakdown, cyclic polarisation and E_prot, PREN, CPT, metal classification, galvanic couples, several samples in one figure, Pourbaix diagram, own classes and reference curves, NOVA files, mass-loss coupons, cathodic protection), creep; the data behind every figure; electrochemistry moved to its own module (old reports still refresh here) | 390 |
| Elektrochemie (electrochemistry) | 0.4.2 | Instrument files or datasets of CV, impedance, cycling, chronoamperometry, open-circuit potential and fuel-cell or electrolyser polarisation curves: peaks and Randles–Ševčík, rotating disk (Levich, Koutecký–Levich), circuit fit, capacity and fade, Cottrell, polarisation model, the data behind every figure, inputs from the project index; takes over earlier work from the Werkstoffe tool; see section 12 | 19 |
| Diagramme (graphs) | 0.1.1 | Open graphing for data that fits no other module: 39 plot types, four panel kinds, free layout, fits, data from every module, approved Python scripts; see section 11 | 271 |

Every module (except the Elementrechner, which has its own board) opens on the same **overview**: the project index,
shares addressed to it, its environments and its own shares; a click opens an environment. **⇄** next to a value
(or dataset) sends it to another environment of the same module, live or as a snapshot; **⇄ Verbindungen** in the
header lists and edits these links, and the overview draws them as arrows. An environment box shows small versions
of its graphs (spectra, TG/DTG, stress curves, the last Rechner graph, dataset curves, histograms, ΔrG(T) and
titration curves); a click enlarges them. The hub cards use the same icon as the module header. Inside, a few main tabs,
the rest under "Mehr ▾", and the less used settings folded away. Every page, dialog, message and server error switches
between German and English (DE|EN); free text that comes from a data file, a source title or a substance name stays as
written. Dialogs, toasts, tabs, menus, tables with sort, copy and CSV, file picking and drag and drop are the same in
every module. Side panels, charts, tables, lists, dialogs and floating windows can be resized by dragging an edge; the
sizes are kept in proportion to the window.

---

## 1. Suite and report editor

### Hub
- **built** Home page with the analysis modules as cards; a module starts in the background on first use.
- **built** Local only: the app and all modules accept connections from this computer (`127.0.0.1`) only.
- **built** One start file (`Start Folio Lab.bat`); first start installs portable Node.js and MiKTeX and the Python
  packages. Own port (4330), so it runs next to a plain Folio.
- **built** One command for the optional reference data on Windows, macOS and Linux: `python tools/install_data.py`
  (also `npm run data`, `Install Reference Data.bat`) checks Python and packages, shows the terms, asks once and
  installs every data set that may not be redistributed; `--dry-run`, `--yes`, `--refresh`; Materials Project with
  `MP_API_KEY` (0.9.0).
- **built** **Projects** above modules: a project selector and "New project …" next to "Analyses"; one default
  project; each older report is listed as a project of its own. Modules follow a project switch.
- **built** Each module card shows the environment it opens in for the active project ("+n" more, summary title).
- **built** **Safe storage:** project files and metadata are written atomically with a backup; a damaged project is
  listed with **Recover**; deleted files and projects go to a trash for 30 days with Undo; every save keeps a snapshot
  (up to 300 per file, 90 days), and **File history** compares and restores.
- **built** **Save conflicts:** a save carries the version it started from; if the file changed in the meantime a dialog
  offers Compare, Load theirs, Keep mine or Decide later. A failed save blocks the compile and names the file; a failed
  compile keeps the last good PDF and marks it as outdated.
- **built** **Project tools:** search and replace across the project with a preview (Ctrl+Shift+F), word count that
  follows `\input`, rename or move with updating of references, search in the PDF text, duplicate with or without
  history, project ZIP that carries name, main file, engine and template.
- **built** **German and English** hub and editor with a language switch; server messages follow it.
- **built** **Spell check** (German and English, off by default, switch in Settings): quiet markers, quick fix with
  suggestions, "Add to dictionary" (word list stored in the project, travels with the ZIP backup) and "Ignore in this
  file". LaTeX-aware (skips commands, maths, comments, code, identifiers). Dictionaries are the npm packages
  `dictionary-en` and `dictionary-de` read by nspell in a worker thread; German compounds with known parts are
  accepted, other compounds can still be flagged.
- **built** Settings and the context menu offer only real documents as main document, not earlier revisions, removed
  results or the bin under `lab/`.
- **not built** A per-project filter of the report list (all reports stay listed).

### From measurement to report (all modules)
- **built** **Send to report …** in every module: pick an existing or new report (*Lab report* template, German or
  English), the language of captions and text, what to include, one measurement or several as a comparison. The
  default result title and the language follow the chosen report and the language select until you type a title.
- **built** **Lab** button in the editor lists every result in the report:
  - figures (vector PDF, caption and label);
  - booktabs tables;
  - values as `\labval{<result>}{<key>}`, so the number in the text follows the analysis;
  - data as CSV, with **Plot** for a pgfplots chart;
  - references collected in `lab/references.bib`, with **Cite**;
  - text blocks (methods, results), inserted editable or linked;
  - **Insert results section** (`sections/<result>.tex`).
- **built** **Refresh** recomputes a result from the stored raw file and settings; **English/Deutsch** rebuilds it in
  the other language.
- **built** **Revisions:** Refresh keeps the previous revision (`lab/<slug>/history/<n>/`); compare, restore (as a new
  revision), mark issued. PDF download and ZIP export mark the current revisions issued.
- **built** **Status and history in the Lab dialog:** chips "Revision n of m", "issued"/"draft", "uses n shared
  input(s), n index value(s)"; "history ▾" shows result ID, module and version, measurement files with SHA-256 and,
  for shared inputs and index values, the chain back to the raw file.
- **built** ZIP export adds `lab/dependencies.json` (every result and kept revision: module version, file hashes,
  shared versions and index values used).
- **built** First insert adds `\input{lab/labdata}`, the packages and the bibliography to the main file if missing.
- **built** **Import from Folio:** the Import dialog opens on the modules of the active project; pick a module, then
  one of its environments, and its graphs (with previews), tables, text blocks and every single value appear on the
  right. Tick what you need and **Insert**: figures and tables go in at the cursor, values as `\labval` with unit, the
  methods text (equations, assumptions) as an optional paragraph; the references come along. The import is a result of
  the real module, linked to the environment (live/pinned/copy) with Refresh and Update; an environment changed in its
  module shows "source changed".
- **built** **Export of module results as a ZIP** with data, measurement files and sources (overview → Exportieren).
- **built** **Values panel (Ctrl+Shift+U):** all values of the report's results, grouped and searchable. A click inserts
  a live `\labval` at the cursor as often as needed, with a use count, autocomplete after `\labval{` and hover details.
  Each value can show its equation (ƒ) and insert it as a numbered equation, with numbers or inline, again as a live value.
- **built** **Values window in the modules:** every value a module calculates, grouped and searchable with its equation,
  can be ticked and sent to a report from inside the module.
- **built** **Calculated values:** percent decline or change between two values, difference, ratio, sum and mean, across
  results and modules, with their own equation. They follow their sources at every refresh, and a lost source leaves
  the last number marked †.
- **built** **Choose what is shown:** the whole result is kept in its folder; pieces not ticked stay in the Lab dialog
  under "Also in this result". The methods text is split into sentences: **Short** (default, at most three: what was
  measured, the standard followed, the software with version and citation), **Full** or own ticks, with or without
  the equations, at import and later via **Steps…**. Every sentence can be reworded; your wording survives Refresh
  and you are told when the module's sentence changed. **Edit as free text…** makes the selection your own text.
  A piece cites and describes only what it shows: a plain measurement curve gets one methods sentence and no comparison
  sources, and an element switched off at import or hidden in Customise (envelope, reference curve, field, fit, markers)
  loses its caption mention, methods sentence and citation unless another kept piece still needs them.
- **built** **Repeated methods refer back:** a sentence that is the same in print as in an earlier result is replaced
  in the PDF and the portable export by a reference to that figure or table. A changed value or source stays. Your
  files keep the full text; **Settings → Shorten repeated methods** or the import manager turns it off for a report.
- **built** **Import manager:** everything imported into a report in one window, with search, a "Not in the text"
  filter, sizes and what the text uses. Delete a whole result or one graph, table, data set, text, variant, value or
  reference. It leaves the text, the bibliography, old revisions and the lab folder, and stays gone after Refresh. The
  report still compiles, one Undo restores it, and sentences to read again are listed with links. It also shows what
  the module reported at the last import or refresh (for example a figure that could not be drawn).
- **built** **Build your own graph** in Customise: tick what a figure shows (curves, coloured phases or regions, fit
  lines, peaks, maxima, limits, key figures as legend rows), with presets and module options such as the x axis. A
  **second plot** of the same result goes beside or below as (a) and (b) with its own checkboxes and a joint caption.
  The legend can be dragged, placed beside the plot or below the x axis (the plot keeps its size, the legend wraps to
  the image width and the image grows) and set in columns; overlapping point numbers can be spread apart. Caption, sources and methods name only what is shown. Figures that a module cannot redraw (Rechner
  sheet lines, Werkstoffe 3D views) join a combination as 300 dpi images.
- **built** **Graph window in every module with graphs:** "Grafiken anpassen …" beside "Zum Bericht" (and in the send
  dialog) lists the module's figures and opens the same window before anything reaches a report. Choices are kept per
  measurement in this browser and go with the figure into the report.
- **built** **Customised graphs in the module's own view:** "Anpassen" on a plot shows the chosen look in the module
  itself, without a report, and it follows every change to the data. "Interaktiv" returns to the module's plot and tools.
  Plots that no report figure matches stay native.
- **built** **Leave points out of a fit:** click points on the preview. The line, its equation and R² are recalculated
  from the rest, left-out points stay visible as hollow marks, and the caption names them.
- **built** **Customise…** a figure, table or text block: in the Lab dialog, after an import (**Then edit**: Graphs by
  default, All pieces or Nothing), or
  from the editor's context menu on a lab figure or table. Figures are redrawn by their module (journal presets,
  size, font, palettes, series colour/style/name/visibility, axis labels, ranges, log scales, legend, title) with a
  preview; tables keep chosen columns and round decimals; text takes your wording; the caption can be changed. Saved
  as a variant beside the original, live (follows the original on Refresh) or snapshot; the context-menu path points
  the text at the variant and keeps your label. Every drawn element (lines, markers, areas, bars, texts) can be
  hidden, recoloured, restyled or renamed; frame colours; any installed font or Computer Modern; drag a box on the
  preview to zoom; crop by numbers or handles; place in the document (width, full width, position, alignment).
  **All of a kind** changes every axis label, tick label, legend entry, text in the plot, line, marker or area at
  once (single elements keep their own settings); **select several** elements with Ctrl or Shift in the list or by
  clicking them in the preview and change them together; **find and replace** across texts, legend names, axis
  labels and the title. Changes show at once in the preview; the module's exact drawing follows in a fraction of a
  second, and an earlier state comes back from a cache.
- **built** **Delete a result as a unit** (import manager, Lab dialog, file tree, citation picker): a confirmation lists
  every place in the text. Floats, `\input` lines and the results section go, values and references leave your
  sentences (or stay frozen and marked † if you choose, or where cutting them could break the document), and citation
  keys only it provided are dropped. One Undo restores result and text.
- **built** **Import** button in the editor, further sources below the modules: figures, tables, equations, sections, images, data files and values from
  other reports, whole analysis results, shared data and index values of the active project, or an uploaded ZIP of
  any LaTeX project. Each piece brings its files, `.bib` entries, macros, packages and values. Labels are prefixed and
  clashing cite keys renamed. The import becomes a result `lab/import-…/` and is inserted from the Lab dialog.
- **built** **Live links for imports:** live (default; "source changed" + Update, the old state stays a revision),
  pinned (update offered) or copy, switchable per result in the Lab dialog.
- **built** **Portable LaTeX ZIP** for unrelated LaTeX projects: prefixed folder with `body.tex`, `preamble.tex`
  (loads only what is missing), biblatex `.bib` and a BibTeX `.bib`, used files only. `main.tex` compiles it alone and
  `README.txt` gives the host lines. `folio-link.json` lets a re-import link back to the original report.

### Editor (from Folio)
- **built** pdfLaTeX, XeLaTeX, LuaLaTeX; missing packages download on first use.
- **built** BibTeX (natbib) and biblatex/Biber detected and run; makeindex, glossaries, nomencl run automatically.
- **built** Images by drag or paste; Figure, Table, Plot (pgfplots from a formula or CSV), Cite and `\ref` helpers.
- **built** Syntax highlighting, autocomplete (commands, labels, citation keys, files), citation hover, autosave,
  outline.
- **built** Error list with underlining; SyncTeX both ways.
- **built** Projects: templates, ZIP import/export, duplicate, rename, **Combine projects** from several authors.
- **built** Shortcuts: Ctrl+S / Ctrl+Enter compile, Ctrl+B bold, Ctrl+I italic.

## 2. Shared across modules

- **built** **Result disclosure:** hovering over or clicking a calculated number opens a floating window with its
  equation, as the general formula or with the individual values. A clicked window stays in place above everything until
  it is closed. Measurements, inputs, literature values and counts say what they are.
- **built** **Live customised graphs:** a customised figure stays a working surface in its module (zoom, pan, readout,
  selection), with a Default | Customised switch.
- **built** **Reference curves:** superimpose data from a file, a dataset or another module on a graph, with on/off
  toggle, clear colours and unit conversion. The report names and cites only the curves that are on.
- **built** **Library** (all modules): one window, opened over the page with the **Library** button, for own substances,
  materials, equations, constants, units, devices, crystal phases, IR bands, specimen shapes and corrosion classes. Stored once in
  `bibliothek.json` in the suite folder, with export and import. Earlier personal files are read once and left untouched.
  Import shows a plan (new, same, changed) with a choice per entry; automatic backups can be restored; a saved entry
  keeps fields the form does not know. A device chosen in Datenaufbereitung or Rechner is named in the methods.
- **built** **Assisted entry:** what follows from the input is calculated and marked with formula and source (for
  example G and K from E and ν, formula and molar mass from a structure, pKa from Ka, cell volume and X-ray density from
  a unit cell). An entered value is never overwritten, and contradictions are reported with a one-click correction.
- **built** **Structure entry:** draw with the bundled editor, paste SMILES or a molfile, add links.
- **built** **Devices:** standard classes from cited standards and personal devices with citation, certificate,
  calibration date and interval, and uncertainty parts. A **Device** button in the tensile test, FTIR, TGA, Mikroskopie
  and Werkstoffe names and cites the device in the methods; every uncertainty window offers the same devices. An expired
  calibration is a warning. Reports keep a copy without the serial number, so Refresh survives edits and deletion.
- **built** **Processing protocol** (Mikroskopie, FTIR, TGA): every step is recorded, always applied to the original,
  so screen, export and report match. Steps can be undone one by one, saved and loaded as JSON, applied to all open
  files.
- **built** **Own references** (FTIR, Zugversuch, TGA): add a reference that is not bundled to any comparison graph.
  One shared source form (`labref.js`): type, authors, title, journal/publisher, year, pages, DOI/URL, note, or pasted
  BibTeX. Nothing is saved without a source. In the report it becomes a full `@article`/`@book`/`@manual` entry and is
  cited by every figure and table that shows it.
- **built** **Own equations** (FTIR, Zugversuch, TGA): symbol, label, expression, unit, digits, optional source;
  evaluated on the measured values with units; later equations may use earlier ones; errors stay on their row. Sent
  to the report as `\labval` (`eq-<symbol>`), a table and display math with the source.
- **built** Own references and equations are plain JSON in `outputs/<module>/`, exportable, importable, editable by
  hand.
- **built** **Measurement uncertainty** (`labcalc/uncertainty.py`, `labunc.js`): a ± button next to an input takes
  its contributions: standard or expanded uncertainty, limits ±a (rectangular, triangular, U-shaped, normal),
  resolution, ± % of the value, a manufacturer's spec ±(% + digits), repeat readings (type A), s of n values, a
  confidence interval, or an instrument. The instrument library (`labcalc/data/instruments.json`) holds calipers,
  micrometers, balances, volumetric flasks, pipettes, burettes, piston pipettes, Pt100 and thermocouple classes, force
  and extensometer classes, each with the standard it follows; own instruments live in the suite (`messmittel.json`)
  and can be exported and imported. Methods: GUM linear (central-difference sensitivities, Welch–Satterthwaite, k from
  Student t, optional fixed k), Monte Carlo per GUM S1 (adaptive, fixed seed, symmetric and shortest interval,
  correlated inputs jointly normal), Gaussian propagation, worst case (all corners up to 10 inputs). Result: value ± U
  rounded per GUM 7.2.6, budget with sensitivity and share, notes, sources, comparison of the four methods; report
  values `<name>-pm`, `-U`, `-u`, a budget table and a methods sentence citing JCGM 100/101 or DIN 1319-4. Own
  equations propagate the uncertainty of their inputs, and shared values keep `u`. In every module: Rechner (± in
  lines, correlation kept along the sheet), Datenaufbereitung (± columns, repeat measurements, `u(name)` formula
  columns), Elementrechner (molar mass, preparation, dilution series, gas law, yields, pH), FTIR (noise into areas,
  heights and ratios with their correlation), TGA (steps, residue, characteristic temperatures, composition,
  replicates), Mikroskopie (scale calibration, sampling, counts), Zugversuch (S0, Fmax, Rm, yield, E, elongations,
  series) and Werkstoffe (fracture, hardness, steel); details on each module's methods page.
- **built** **Shared calculation core** (`sdk/python/labcalc`): units and quantity kinds, safe expression evaluator
  (no `eval`), LaTeX/HTML rendering, sourced constants (CODATA 2022, SI Brochure, IUPAC Green Book), chemistry
  (formulas, substances, acid–base, redox, reaction types, structure graph, naming).
- **built** **Units for lab and environment measurements**: pH, conductivity (µS/cm, mS/cm, S/m), redox
  potential, relative humidity (%RH), turbidity (NTU, FNU, FAU), absorbance (AU, mAU), water hardness (°dH, °fH,
  mmol/L), dissolved O₂, salinity, ppm/ppb, illuminance (lx), luminous flux (lm), sound level (dB), dose and dose rate
  (Gy, Sv, µSv/h), catalytic activity (kat), CFU/KBE counts, Torr, cP/cSt, sccm/slm, each with its own quantity kind.
  Scale units (pH, dB, NTU, FNU, FAU, AU) are never converted into each other or into %.
- **built** **Every number has a source:** measured, tabulated, calculated and estimated values are labelled apart;
  modelled reference libraries say so in the UI, figure tags, citations and methods text.
- **built** Result bundles (`folio-lab-bundle/1`) store search and mixture results with their curves, so Refresh does
  not depend on later library edits.
- **built** **Environments** (all six modules): named, persistent pieces of work per module and project
  (`projects/_suite/projects/<pid>/env/<module>/<id>/`: manifest, page state, raw files deduplicated by SHA-256,
  versioned results, trash instead of delete). Loaded files and settings survive a restart.
- **built** **Overview board** (`laboverview.js`, `labboard.js`): boxes for the project index, shares, environments and
  own shares, wires between them, keyboard and Back-button navigation, one column at phone width.
- **built** **Sharing** (`labshare.py`, envelope `suite.shared-result/1`): only selected numbers with unit and
  conditions leave a module, never the raw curve; immutable versions; the consumer binds pinned, live or as a copy,
  with status current / update available / stale / failed. Slices: TGA step table and FTIR peak table → Elementrechner;
  Elementrechner values → Rechner; values between Elementrechner environments.
- **built** **Links between environments in every module** (`laboverview.js`): ⇄ on a value sends it live or as a
  snapshot to another environment (kind `lab.envvalues`, one versioned share per source environment); "⇄
  Verbindungen" lists, changes and removes links; board wires with arrows. Incoming values become variables in own
  equations (TGA, FTIR, Zugversuch), Rechner variables with origin, or a "Übernommene Werte" box (Mikroskopie).
- **built** **Datasets** (`labdataset.py`, schema `suite.dataset/1`; share kind `data.table` with a `.npz` sidecar):
  equal-length columns with name, symbol, kind, unit and role, conditions, flags (never deleting rows; exclusion is a
  recorded decision with reason) and provenance back to file and cells. Versioned; consumers bind live or pinned.
- **built** **Import window** (`labimport.js`): "Datensatz importieren …" in every module, inside an environment or
  on the overview. It lists every dataset of the project ("für dieses Modul" first), with search, a preview (graph,
  columns with ranges, first rows), live or a pinned version, and a "Passt nicht: …" hint. From the overview you also
  choose the target environment or name a new one.
- **built** **Project index** (`labindex.py`): immutable entries with type, unit, conditions, source and provenance;
  alternatives never overwrite. "Projektindex …" in every module; sharing never writes to it.
- **built** **Provenance and retention** (`labprov.py`): "Herkunft" from a value back to the raw file with SHA-256
  check; versions and environments used by a report cannot be deleted; dependency export.
- **built** **Page parts** (`labui.js`): DE/EN strings and switch, folds with remembered state, popovers that stay on
  screen, task lists, status chips, light and dark theme. A page started by an older module server shows a "restart the
  module" bar and stops.
- **built** **Shared foundation** (`docs/MODULES.md` section 8): one module server (`labserve`), one atomic file layer
  with locks and quarantine of damaged files (`labfs`), one set of numerics (`labnum`), and for the pages `labcore.js`
  (helpers, API call, toasts, number format and parse), `labdialog.js` (dialogs that validate before they close and
  name the field at fault), `labtabs.js` (tabs, menu bars, hotkeys), `labtable.js` (sort, copy, CSV), `labfile.js`
  (pick and drop) and `labplot.js` (axes, zoom, PNG and SVG export). Server errors have English wording (`labmsg`).
- **built** **Library status:** every module page shows when the library could not be read (`meta.library_sync`), and own
  constants carry their uncertainty into the budgets.
- **built** **Resizable layout** (`labui.js` `LabUI.sizes`): drag the edge of a side panel, the bottom edge of a chart,
  table or list, or the edge or corner of a dialog or floating window. Sizes are remembered per module and browser as
  fractions of the window; double-click a handle to reset it, or use "Fenstergrössen zurücksetzen" in the view menu.
  The report editor's sidebar, PDF pane, Files/Outline split, dialogs and the result list in "Analysis results" work
  the same way.

## 3. Zugversuch (tensile test)

### Built
- **Reading:** IMADA Force Logger Ver2 `.flps` (MS-NRBF reader, standard library only); sign, fine time, sampling
  rate, active section detected. Several files overlaid.
- **Own tube shape:** a tube shape of the library fills outer diameter and wall thickness, and A0 = π·t0·(d0 − t0). A test
  with free geometry (no width, no diameter) has no specimen sketch in the report.
- **Specimen:** about 40 standard specimens (ISO 527-2/-3, ASTM D638/D882, ISO 37, DIN 53504, ASTM D412,
  ISO 6892-1, DIN 50125, ASTM E8, ISO 1924, ISO 13934) or manual geometry (rectangle, round, tube); specimen sketch
  with dimensions in the form and report.
- **Analysis:** slope and fit window, foot point (seating phase removed), yield onset per threshold, break, key values
  (Fmax, Rm, Rp, A, E, work to break, hold time …) and mandatory warnings. Strain comes from the measured extension
  channel, so noise of an extensometer no longer inflates it.
- **ISO 6892-1 values:** Rp by the offset method, Rt, ReH and ReL, Z, final gauge length Lu, strain-hardening exponent
  n, the true stress–strain curve up to Fmax, a machine-compliance correction, and the plastic strain ratio r
  (ISO 10113; the source is marked not checked). Values appear in the ISO CSV, the workbook and the report.
- **Series of specimens:** mean, standard deviation and interval over the specimens, Grubbs test for outliers,
  exclusion with a reason, a series panel and a series workbook (statistics, single values, curves, true curves).
- **Protocol:** trim, fit window and break point are recorded and can be undone; curves can also be read from CSV or
  text files.
- **Materials:** 88 reference materials in 15 categories (aluminium, steels, cast iron, copper, titanium, magnesium,
  nickel, plastics, reinforced plastics, films, elastomers, paper, wood, composites), each with source and basis, read
  from the materials database shared with the Rechner (`labcalc/data/materials.json`);
  measured vs nominal (Rm, Rp, A, E); comparison group; ranking with candidate / downgraded / unlikely / excluded
  (ordered by the distance of Rm; the hardening ratio downgrades only when a measured Rp0.2 exists);
  stress–strain field with numbered curves and key.
- **Own materials:** values plus structured source, optional own curve (e.g. digitised from a paper), stored in
  `eigene_werkstoffe.json`; extra materials can be added to the field regardless of group.
- **Load peaks (progressive failure):** peaks found by a load-drop threshold (default 5 % of Fmax), per-peak load,
  elongation, drop, ratio, reload stiffness and work; peak loads fitted with a line and an exponential, the better fit
  highlighted; on the page, in the PDF report, the workbook and the Folio bundle.
- **Elastic/plastic division:** automatic (not for curves with 2 or more load peaks), on or off. Without it the curve
  shows rise, load peaks and drop, and yield onset, ratio, Ag and A are left out. The yield onset is only searched
  before the maximum or the first load peak.
- **Movable chart legends:** drag a legend out of the way; remembered per chart, double-click resets.
- **Own equations** on the key values and the reference's nominal values.
- **⇄ values** (Rm or Fmax, E, equation results) to other Zugversuch environments, usable there in own equations.
- **Exports:** CSV (decimal comma), Excel workbook with formulas and a built-in formula checker, PNG, data-sheet and
  image-appendix PDF, graphical A4 report (key tiles, phases, deviation from the line, material field, values and
  warnings, source pages), comparison report for two or more measurements.
- **Command line** with batch processing (`flps.cli`).
- **Test from a dataset:** force + elongation or stress + strain from the Datenaufbereitung, evaluated like a `.flps`
  file. Units are converted. Without a time column, the time comes from the path and the test speed. A0 and L0 come from the
  dataset conditions. The report cites the dataset and version; Refresh follows a newer version.
- **Report:** every material in a figure is cited; field table with numbers as in the figure.
- **Page:** tabs Verlauf and Linearer Abschnitt, Werkstofffeld under "Mehr ▾"; reference and comparison, tester and
  remark, less used parameters, own equations, material comparison and device folded (titles show the current
  choice); "⋯" menu with environments, project index and "Kennwerte → Index" (Fmax, Rm).

### Limits
- Material values are standard minimums or typical values; check against your own source before relying on them.

## 4. Mikroskopie (microscopy)

### Built
- **Files:** TIFF (8/16/32-bit, stacks, RGB; calibration from resolution and ImageJ description), PNG, JPEG, BMP, GIF;
  stack slider and Z projection (max, mean, sum, SD, min, median).
- **Scale:** from file, from a line over a known length, or entered pixel size; transfer to other images; automatic
  scale for newly opened images; named presets per objective. **Scale bar** with length, corner, colour, thickness,
  font, label, backing; style to all images; save the image with the bar burned in.
- **Processing (27 steps):** greyscale / channel / 8-bit, invert, contrast, smooth, sharpen, Sobel edges, Gaussian,
  median, mean, minimum, maximum, unsharp mask, background subtraction, image math (add, multiply, log, sqrt, gamma,
  abs), crop, rotate, flip, Z projection; binary: threshold, erode, dilate, open, close, fill holes, outline,
  **watershed** (exact distance transform, h-maxima markers, separates touching particles; cited).
- **Task list** "Aufgaben" as the first tab: open, scale, improve, threshold, binary clean-up, particles, measure,
  results, report – each with a status chip for the current image; measurement and particle tables on demand.
- **Threshold:** 13 automatic methods (default, IsoData, Otsu, triangle, Li, Huang, max entropy, Yen, moments, mean,
  minimum, intermodes, percentile) or manual; compare all methods.
- **Selections and tools:** rectangle, ellipse, polygon, freehand, line (with width), points, magic wand; selection
  list; measure (Ctrl+M); line profile (Ctrl+K).
- **Measurements:** area, perimeter, circularity, ECD, Feret/MinFeret, ellipse axes and angle, aspect ratio,
  roundness, solidity, grey values (mean, SD, min, max, median, mode, integrated density); on a thresholded image the
  area fraction of a selection.
- **Grain size and phases** (tab "Korngrösse, Phasen"): line intercept (grid or circles) and planimetry on a binary
  image with the ASTM E112 grain size number (constants as in Werkstoffe, marked not checked); phase fractions by grey
  range and by point count with a regular grid; series tables with t·s/√n over several fields.
- **Particle analysis:** size and circularity filters, edge particles, holes, within a selection; count, area fraction,
  size distribution with number-weighted D10/D50/D90 and volume-weighted Dv10/Dv50/Dv90 (edge-corrected), contours and numbers in the image.
- **Export and report:** image with scale, mask, particle image, histogram, size distribution, CSV, protocol; figures,
  tables, values, data and methods text to the report. Several images in one report are converted to one unit; an
  image without scale next to calibrated ones is refused.
- **⇄ values** from the particle summary (n, area fraction, mean area, ECD, D50) to other environments.
- **Comparison distribution:** a length column of a dataset (e.g. laser diffraction) is drawn over the particle
  histogram on common bins. D10/D50/D90 of both and the D50 ratio are shown. "live" follows new dataset versions,
  "pin" keeps one. The report gets the figure, table, CSV and a citation of the dataset. A scale is needed.

### Limits and possible additions
- Background subtraction is a grey-scale opening (labelled as such), not a rolling ball.
- Threshold references checked by DOI (9 of 11); Tsai 1985 and Prewitt & Mendelsohn 1966 are marked unverified.
- Measurements do not go to the project index yet.

## 5. Rechner (calculator)

### Built
- **Variables** with value (or expression) and free unit; role recognised from name and unit, including typos and
  synonyms ("Geschweindigkeit" in m/s → v; "Spannung" in MPa → σ, in V → U); scope per sheet. Values taken from the
  Elementrechner or the project index keep their origin ("↳ aus Elementrechner · … · Freigabe s-… v n", "hier
  geändert" after an edit), also in the report. The variables panel folds to a narrow rail.
- **Sheets ("Blätter"):** coloured boxes, each a worksheet of calculation lines and equation cards; derive, collapse,
  duplicate. (Called "Umgebungen" before; suite environments now hold the whole worksheet.)
- **Circular references** between equation cards are found and marked on each card involved.
- **Calculation lines:** implicit multiplication, factorial, DEG/RAD, assignments and own functions, units with
  conversion (`->`), complex numbers, calculus (`integral`, `deriv`, `nsolve`, `sum`), statistics and polynomials
  (`mean`, `std`, `linreg`, `polyfit`, `roots`).
- **Units are checked:** a sum of unequal dimensions or a function such as `exp` or `log10` of a quantity with a unit
  is an error on its line (`3 m + 2 s`; `-log10(c)` needs `c/1 M`), never a number with the unit "?". `round` rounds
  half away from zero.
- **Antiderivatives:** an integral without limits, typed or drawn, returns the integrated equation with `+ C`, checked
  numerically against the integrand.
- **Names with an underscore:** the first part suggests the quantity, the rest only tells values apart (`v_0`, `v_f`).
- **Line variables:** `50/3 = u` or `u = 50/3` defines `u` (with the unit of the expression) for the following
  lines; ⇄ on the line makes it usable on the other sheets ("u ← Blatt 1") or sends it live or as a snapshot to
  another Rechner environment.
- **Lines in any order:** a sheet is calculated in dependency order (definitions first, circles reported); lines
  move with ▴/▾ or Alt+↑/↓; the report lists them in calculation order. A name not defined yet stays as a symbol in
  the result (*z = 5 + x*) and is carried into later lines.
- **Ranges, lists and sliders:** `t = 0..10 step 0.5`, `count n`, `t = [1; 2; 5]`, `t = 0..5 slider`. Dependent
  lines give lists with a small curve and a folded value table; slider-dependent lines show their curve over the
  slider range; *→ Grafik* plots a line as a live curve; the report gets a table, figure and CSV per line.
- **Solve a formula for any quantity:** a button per quantity on the card or *berechnen:* chips in the library; the
  card shows the rearranged formula and, while values are missing, the formula with the known values inserted.
- **Page values in cards:** lines such as `m = 2 kg` feed the matching quantity of a card on the sheet (shown as "from
  line", can be overridden). Card results and solved quantities are shared with their unit via ⇄.
- **Symbolic derivatives:** `f'(x)`, `f''(x)`, `diff(expr, x[, n])` with all elementary functions, simplification and
  units; numerical fallback with a note; plotted in the graph with the derived term in the legend.
- **Drawn equation templates:** integral, d/dx, sum, product, roots, fraction, power, absolute value and matrix with
  boxes, Tab navigation and nesting; the line keeps the text form.
- **Matrix results:** `adj`, `cof`; results are stored as named matrices or values (`D = adj(A)`, `A*B = C`).
- **Datasets:** "Tabelle aus Datensatz …" in the graph (live or pinned); "Datensatz als Variablen …" binds columns as
  list variables in SI with their unit; `linreg` shows k, d and R² with units; origin line and a Methodik block in the
  report. Large datasets stay on the server: the graph gets only the visible points, thinned to the screen (all
  points up to 4000, then per screen cell or min/max per section).
- **Fits** on dataset and table rows: line, through origin, polynomial 2/3, logarithm, exponential, power, Arrhenius,
  Michaelis–Menten. Each can be linearised (unweighted) or direct. Drag a range in the graph. You get parameters ± u
  (95 %) with units, R², and a linearised view with residuals. Results go → variables; the fit table and figure go to
  the report (e.g. Arrhenius gives Ea in kJ/mol).
- **Solving equations:** a line with `=` and one unknown is solved, e.g. `x^2 - 3 + x = 0` → x₁, x₂ = (−1 ∓ √13)/2.
  The form is exact up to degree 2 and for rational roots, numeric otherwise. The unit of the unknown and conditions
  (`, x > 0`) are handled. Several solutions are stored as `x_1`, `x_2` …; picking one sets `x`.
- **Equation systems:** "Gleichungssystem" on the matrix page, or `;` between equations in a line. Linear systems show
  A, b and rref, with a unique solution, a family with free parameters, or none with the least-squares answer.
  Nonlinear systems are solved by Newton from several starts. A, b and the solution can be saved as matrices.
- **Symbol picker (Σ):** sums, products, integrals, derivatives, roots, Greek letters, relations and units as
  templates, inserted at the cursor with the first gap selected. You don't need to type the code form.
- **Matrices:** matrix window; use in any line (`inv(A)*b`, `A^T`, `A^H`, `det(A)`); matrix chips insert at the cursor;
  autocompletion; **→ Matrix** stores a line's matrix result. 155 operations and 15 decompositions with search.
- **Matrix properties:** 145 properties detected automatically, each with definition and source.
- **Matrices with variables:** choose the properties a matrix should have. The solver returns the values, proves that
  the goal is impossible, or says it could not decide. Every solution is checked against the definition.
- **Names in card fields:** a formula card's field takes any name or expression from the sheet, with its unit.
- **Equation library, 365 equations:** mechanics, strength of materials (tensile, bending, torsion, buckling, fracture
  mechanics, hardness), geometry, heat, fluids, electrical, optics/microscopy, mathematics, chemistry (acids and
  bases incl. exact weak-acid pH, buffers, titration; solubility; thermodynamics; electrochemistry; colligative
  properties; kinetics; gases; radioactivity) and **materials science** (83 equations: crystallography and Bragg,
  vacancies and diffusion incl. erf profiles, lever rule and Avrami, Hall–Petch and hardening, creep and Larson–Miller,
  fatigue (Basquin, Goodman, Miner), fracture and Weibull, rule of mixtures and Halpin–Tsai, polymers (WLF, Fox, rubber
  elasticity), conductivity and semiconductors, corrosion rate and Pilling–Bedworth, carbon equivalent and Ms,
  performance indices).
- **Materials database** (shared with the Zugversuch): 136 materials in eight classes, every value with source and value
  kind. In lines: `mat("1.4301", "Rm")`, `E_mat("Cu")`, `Rp_mat("S235JR")`, `a_lat("Fe-rein")`,
  `D_diff("C", "γ-Fe", T)`. Library tab "Werkstoffe" with search, class chips and cards; a click inserts the
  function, names and properties autocomplete; the report cites each value's source. Optional: computed Materials
  Project data (`tools/fetch_optional_data.py mp`, own API key), marked as DFT values.
- **Sources:** every equation and constant names its source (textbook or standard; CODATA 2022, SI Brochure, Green
  Book), shown on the card and cited in the report.
- **Equation cards** fill in matching variables (symbol and kind must agree), solve for the one missing quantity
  (symbolically or numerically), **derive** further values over several steps, **Wanted …** lists the equations that
  give a quantity and what is missing.
- **Graph (Desmos-style):** functions, sliders with play, implicit curves, parametric and polar curves, points, tables
  pasted from Excel with regression and R², equation-card curves; roots, extrema and intersections on click.
- **Chemistry functions** shared with the Elementrechner (`M()`, `pKa()`, `dGr()`, `pH()` … see §8).
- **Report:** worked calculation per card, quantity table, values, charts as vector PDF plus CSV, marked lines,
  matrices.

## 6. FTIR

### Built
- **Files:** JCAMP-DX (AFFN, SQZ/DIF/DUP, multi-block), Thermo OMNIC `.spa`, GRAMS `.spc`, Agilent MicroLab `.fir`
  (tested with real files), Bruker OPUS binary (detected by its magic bytes; AB and single-channel spectra; other
  blocks listed, not guessed), text/CSV (any delimiter, decimal comma, several spectra, µm/nm converted);
  transmission/absorbance detected.
- **Peak table to the Elementrechner** ("Peaktabelle teilen …"): positions, strengths and group hypotheses, never the
  spectrum. Spectra handed over from TGA–FTIR open on start.
- **Signal quality:** noise, S/N, noisy regions (e.g. diamond ATR window hatched), weak-signal and saturation
  warnings.
- **Processing with live preview:** A ↔ T, Kubelka–Munk, baselines (rubber band, ALS, polynomial, hand-set points; on
  transmittance and reflectance the baseline is divided out, as Beer–Lambert requires),
  smoothing (Savitzky–Golay, mean), CO₂ bridging, ATR correction, normalisation (max, min-max, vector, area, band),
  cut, interpolate, shift, scale, 1st/2nd derivative.
- **Bands:** automatic picking (prominence, spacing, threshold, S/N), position, height, strength, FWHM, up to six
  assignments; manual add/delete; band areas and ratios (e.g. carbonyl index).
- **Band fitting:** up to eight overlapping bands as Gauss, Lorentz or pseudo-Voigt profiles on a linear baseline, with
  parameter uncertainties from the covariance; overlay in the plot, table, figure and report.
- **Replicates:** mean spectrum with s, and band areas, heights and ratios as mean with the uncertainty of the mean.
- **Functional groups:** about 30 classes rated likely / possible / unlikely with evidence, statements from empty key
  regions; searchable correlation table (85 group frequencies).
- **Library search:** five algorithms (correlation, Euclidean, 1st-derivative correlation/Euclidean, peak search),
  HQI 0–100, range and category filters, masked regions, same-substance grouping, provenance and licence per hit.
- **Mixture analysis:** 2–4 references, non-negative least squares, parsimony penalty, residual view.
- **Libraries:** measured Open Specy spectra (196 in the repository; 1682 of 1223 substances with
  `tools/fetch_optional_data.py openspecy`; read-only, licences noted), a model library of 58
  materials **calculated from literature band positions**, unlimited own libraries (add the current spectrum or import
  files, multi-block JCAMP export, structured sources); overlay a reference from a file.
- **Spectra:** overlay (normalised, stacked), difference spectrum with automatic factor, mean, sum.
- **Own equations** with `A(ν)` and `area(ν1, ν2)`.
- **Spectra from datasets** ("Spektrum aus Datensatz …"): x in 1/cm or a wavelength (converted), one spectrum per
  y column; the dataset ID and version are the spectrum's source. **⇄ values** (band areas, ratios, equation results)
  to other FTIR environments.
- **Export and report:** PNG, JCAMP, CSV, bands, groups, areas, hits, mixture, protocol; figures, tables, values,
  data, sources and text; hits and mixtures cite their references automatically.

### Limits
- OPUS, `.spa` and `.spc` are tested only with generated files, not yet with real ones.
- Peaks do not go to the project index yet.
- Group ratings are hints, not structure elucidation; sulfate/phosphate/silicate rules over-report in dense C–O
  regions. Mixture fractions are area shares (spectral contributions), not mass fractions.

## 7. TGA

### Built
- **Files:** generic text/CSV (header metadata: sample mass, heating rate, gas, crucible) and the text exports of
  NETZSCH Proteus, TA Universal Analysis, TA TRIOS (CSV/XLSX, several sheets), METTLER STARe, PerkinElmer Pyris,
  Shimadzu; column detection with a mapping dialog as fallback; segments (dynamic, isothermal, cooling, gas switch).
- **Processing protocol:** reference mass, cut, segments, temperature correction, blank/buoyancy subtraction,
  Savitzky–Golay, resampling, mg ↔ %.
- **Steps:** automatic from the DTG with a noise estimate (a noisy curve is flagged and does not fragment), limits
  draggable; onset and endset by tangent (ISO 11358-1), midpoint, DTG peak, maximum rate, loss in % and mg. A mass gain
  is a signed step ("Zunahme").
- **Characteristic values:** T at 1/2/5/10/50 % loss, residue at the end and at a chosen T, isothermal loss.
- **Composition:** ASTM E1131 and ASTM D7582 templates (moisture and volatiles read at the end of the isothermal
  hold; without a hold, on arrival with a warning), free limits; stoichiometry (CaCO₃, Mg(OH)₂, Al(OH)₃, gypsum,
  calcium oxalate, PVC → HCl …, from IUPAC atomic weights); calcium-oxalate check; two-point temperature calibration.
- **Library search** (identify the material from its decomposition, after Schindler et al. 2017): DTG curve match with
  shift, plus step comparison; atmosphere and heating-rate warnings.
- **Mixture:** DTG as a non-negative sum of 2–3 references; weights are mass fractions, the rest is "inert".
- **Library:** model library of 71 entries (102 steps, 67 literature sources) **calculated from published step values,
  not measured**; own libraries from a measured run or from step values typed from a paper.
- **Comparison:** overlay (TG/DTG, normalised), step table over runs, mean ± s for repeats.
- **Kinetics** (≥ 3 heating rates): Friedman, Ozawa–Flynn–Wall (ASTM E1641), KAS, Starink, Vyazovkin with Eₐ(α) and
  confidence range, Kissinger, Coats–Redfern, master plot, compensation effect, lifetime (ASTM E1877), ICTAC
  warnings. The heating rate is measured on the evaluated window and replaces a different header value with a
  warning; replicate runs at one rate are averaged.
- **Peak separation:** Fraser–Suzuki fit, biomass template (hemicellulose, cellulose, lignin).
- **Own references and own equations** (`m(T)`, `dtg(T)`, `loss(T1, T2)` and all step values).
- **DSC / heat flow** (when the file has it): peaks in chosen ranges with linear baseline, area and ΔH per initial
  mass, onset/endset; glass transition (ISO 11357-2 half step height, Δcp); report figure, tables and values.
- **TGA–FTIR coupling:** evolved-gas spectra series (CSV matrix or multi-block JCAMP-DX), Gram–Schmidt curve,
  chemigram for a band, spectrum at a chosen time with background subtracted; "In FTIR öffnen" hands it to the FTIR
  search.
- **Step table to the Elementrechner** ("Stufentabelle teilen …"): losses with onset/peak/endset and residue, never
  the curve; steps to the project index.
- **Runs from datasets** ("Lauf aus Datensatz …"): columns mapped to time, temperature, mass … and converted to
  min, °C, mg; stored as a raw file so environments and Refresh work as with measured files. **⇄ values** (step
  losses, T at x % loss, residue, equation results) to other TGA environments.
- **Export and report:** PNG, CSV, steps, protocol; figures, tables, values (`step1-loss`, `t5`, `residue` …), data,
  sources and text.

### Limits
- Readers are built from documented exports and tested with generated files only, not yet with a real measurement.
- NETZSCH `.ngb-ss3`/`.ngb-bs3`/`.ngb-ds3` are read via pyngb (installed 17 Nov 2026), tested with pyngb's own
  table format but not yet with a real file. TA `.tri` and METTLER binaries are not read; export as text.
- The search narrows down, it does not identify; model curves are not measurements.
- DSC: no temperature calibration step (the instrument's calibration is used, as the methods text says). The
  evolved-gas analysis is not in the report yet.

### Open
- The instrument readers were built from the documented export formats and tested on synthetic files. A reader may
  need adapting to a real export from your instrument; please report files that don't load.

## 8. Elementrechner (chemistry)

Detail: `modules/elementrechner/FEATURES.md`; methods and data sources: `docs/methods/elementrechner.md`.

### Built (phases 1–7, L, S, smaller items, sharing, board)
- **Input:** equations as on paper (charges, phases, hydrates, isotopes, nuclear particles, unknown `?`), German and
  English substance names, floating periodic table (F2), molecule window (F3), amounts table, worked-solution switch.
- **Balancing:** integer null space with exact fractions; impossible and non-unique cases explained; nuclear A and Z.
- **Formulas and stoichiometry:** molar mass with uncertainty (CIAAW 2024), composition, empirical formula from
  elemental analysis, limiting reagent, extent, yield, excess, atom economy.
- **Elements and isotopes:** element card (atomic weight, isotopes from AME2020/NUBASE2020/CIAAW; configuration,
  electronegativity, oxidation states, ionisation energy, electron affinity, radius, melting/boiling point, density
  from the PubChem periodic table).
- **Molecule collection:** 1822 substances with structure, names (1664 German), CAS, InChIKey.
- **Look-up values:** pKa of every step, pKb, Ksp, stability constants, physical properties – each with source,
  conditions and rating; Ksp from ΔfG° where missing (labelled).
- **Own substances** with sourced values and formation data; JSON and SDF exchange.
- **Thermochemistry at 298.15 K:** 12 263 formation-data entries (CODATA, NBS, Burcat/ATcT); ΔrH° (with uncertainty),
  ΔrS°, ΔrG° by two routes, K, Kc, T*, heat, heating value; labelled approximation at other temperatures; ΔG(T) chart.
- **Molecule designer (F4):** OpenChemLib editor; recognition in the collection; rule-based IUPAC names (labelled);
  PubChem on request (structure only); exact descriptors; labelled estimates (log P, log S, TPSA, Joback properties);
  save as own substance.
- **Reaction type** with reasons; **net ionic equation** (solubility threshold from Ksp).
- **Redox:** oxidation numbers (also in complexes of known ligands), half-reactions, balancing in acidic or basic solution, E° from ΔfG°, E°cell,
  ΔG° = −nFE°, Nernst, Faraday with current efficiency and electrolysis yield, warnings for ambiguous electrodes.
- **pH tab:** pH of any mixture from the proton balance at 0–100 °C (pKw(T) after Bandura & Lvov 2006), species
  fractions, titration curve with equivalence points and suggested indicators (titration error), indicator look-up
  (21 indicators, Harris 2016), buffer finder (common lab buffers first) with composition and buffer capacity.
- **Titration of an unknown sample:** from the known solution, sample volume, turning point, pH₀ and pH_f, or from an
  imported measured series. Gives the full curve, equivalents, fitted pKa and rated candidates from the substance
  collection, which can be drawn over the curve. Candidates are suggestions, and near-equal pKa values are flagged.
- **Ansetzen tab (lab workflows):** solution from solids (hydrate-aware, reference species, purity, balance and
  flask rounding, mixtures) and from stocks, reagents or certified standards (density with source required);
  dilution series and mixing with any one unknown; buffer recipe from the chemicals at hand (two forms, or one form
  plus titrant); reaction set-up with equivalents, scaling and observed masses; green metrics (E-factor, PMI, RME,
  atom economy) with a stated counting boundary and a side-by-side comparison; ideal-gas helpers. Every calculation
  has a printable worksheet and goes into the report when its section is open; the worksheet tables are part of German
  and English reports.
- **Kern tab (nuclear chemistry):** nuclear equations checked and classified (α, β⁻, β⁺, EC, IT, SF, reactions) with
  Q from AME2020 masses; binding energy; decay law and specific activity, Bq ↔ Ci; decay chains (Bateman) with N(t)
  chart and equilibrium type; dating (¹⁴C conventional age, K–Ar, Ar–Ar, U–Pb, Rb–Sr isochron) with assumptions;
  isotope patterns and enriched mixtures. No dose or radiation protection, no ¹⁴C calibration.
- **Elektrochemie tool (0.20.0):** a potential converted between any two of 15 reference electrodes (with temperature
  coefficients where sourced, RHE with pH); the Nernst equation for 47 couples with activities, pH and temperature;
  a cell from its diagram (`Zn|Zn2+(0.01)||Cu2+(1)|Cu`) with both half cells, cell voltage, n and Δ_rG; a lithium-ion
  cell on paper from two materials, or the theoretical capacity of an active material from its formula; electroplating
  mass, thickness and time with current efficiency. Every part names its sources; the report section carries every
  value with its worked equation.
- **Molecule card:** a drawn molecule goes into the report with its structure as vector graphics, the name and its
  origin, exact, derived and estimated properties.
- **Rechner functions:** `M`, `Ar`, `n`, `pKa`, `pKb`, `Ksp`, `pKsp`, `lgK`, `Tm`, `Tb`, `rho`, `dfH`, `dfG`, `Sm0`,
  `Cpm0`, `dHr`, `dSr`, `dGr`, `lgKr`, `E0r`, `ne`, `oxn`, `pH`, `m_prep`, `V_reag`, `m_buf`, `rho_gas`, `AE`,
  `Qval`, `Bnuc`, `Thalf`, `Aspec`, `Ma`; electrochemistry `Eref`, `Econv`, `E0c`, `Enernst`, `Ecell` (15 reference
  electrodes, 47 couples after Bratsch 1989 with dE°/dT), `Ecelln` (cell diagram with activities), batteries and
  plating `Qsp`, `dplate`, `tplate` (Faraday), `Qmat`, `Wcell` (24 Li-ion electrode materials after Nitta 2015,
  balanced cell on the active masses), corrosion `CRml` (ASTM G1), `icp`, `Mcp`
  (DNV-RP-B401), conductometry `L0` (Λ° from 26 ionic conductivities), `kKCl` (KCl calibration solutions) and the
  ISE slope `Snernst`; results sent to the Rechner as named quantities.
- **Temperature dependence and kinetics (phase 7):** Cp(T) from NASA-7 polynomials, ΔH/ΔS/ΔG/K(T), van 't Hoff,
  reaction quotient and equilibrium composition; Arrhenius/Eyring fits with standard errors and residuals, reaction
  order from data, rate-law simulation; adiabatic flame temperature (no dissociation, stated).
- **From datasets:** "Aus Datensatz …" fills Arrhenius/Eyring (T, k), reaction order (t, c or X) and the Rb–Sr
  isochron from a dataset, converting units (°C → K, min → s); result and report name the dataset ID and version.
- **Content determination (0.24.0):** titration (direct, indirect, back) and gravimetry from the reaction equations to mass,
  mass fraction or concentration; standardisation of a titrant; aliquot, titre, blank, replicates with Grubbs and Dixon,
  reference value, reagent excess and uncertainty budget. Since 0.25.0 a warning for widely scattering runs, named runs and a
  ± of its own for each weighing. Since 0.26.0 repeated pipettings as input (`2x20 ± 0.05`) and a ± for the reagents.
- **Molecule designer (0.27.0):** Lewis structure of the drawing with lone pairs, brackets and electron count, black or (0.28.0) in
  element colours, as a report figure, SVG, PNG or PDF; names for 91 common ions.
- **Speciation (S):** Davies / extended Debye–Hückel next to the ideal result, metal–ligand distribution vs pH with
  constants for a chosen ionic strength, several metals and ligands with precipitates (separation window, masking factor,
  pH from the charge balance), saturation index ("precipitation possible", no amount).
- **Smaller items:** bond enthalpies and lengths with a labelled ΔrH estimate, ionisation energies (NIST ASD) and
  Shannon radii, Antoine coefficients and K_f/K_b, import of own data tables with required sources.
- **Board and environments:** overview with environments, shares and the project index; tools imported per
  environment; reaction chains with overall equation and Hess sums; research window with "→ Umgebung"; values between
  environments (live or snapshot); TGA and FTIR comparisons from shared inputs.
- **Report:** equation with matrix solution, stoichiometry, composition, thermochemistry with Hess sums and ΔG(T),
  redox, ionic equation, pH, titration, lab set-ups, molecule card, nuclear chemistry, kinetics, speciation, equilibrium,
  reaction chains, copied values, TGA/FTIR comparisons; values and full citations. The send dialog lists what is
  included, the content does not depend on which folds are open, and a section that could not be calculated is listed
  under "Nicht berechnet". A tool removed from the board leaves the report too.
- **Names:** CIP descriptors R/S and E/Z in the rule-based naming, with the reason.

### Open
- Not planned: dose and radiation protection, ¹⁴C calibration, pKa(T). Long sentences that mix text and values are
  translated phrase by phrase; free text from data files stays as written.

## 9. Datenaufbereitung (Data Purification)

Detail: `modules/datenaufbereitung/README.md`; methods: `docs/methods/datenaufbereitung.md`.

### Built
- **Import options:** delimiter, decimal sign and encoding are shown as what was guessed and can be set, with a
  re-read; multi-line quoted cells, identifiers with leading zeros (`007`) and long numbers stay text.
- **Electrochemistry (EC-10):** EC-Lab `.mpt` and Gamry `.DTA` files open directly; potentiostat columns (E, I, t,
  f, Z_re, Z_im, Q) get symbol, quantity kind and unit in the first guess, the controlled quantity is x and the
  cycle number groups the rows.
- **Input:** xlsx/xlsm/xls/ods/csv/txt/json/parquet and pasted cells, kept as a sheet grid (virtual scrolling);
  **typed measurement tables** with cell editing and a sequential entry that takes many values in one line (space,
  `;`, newline, ", "; decimal comma kept; units attach) with a live preview and unit suggestions.
- **Marking:** first guess, data block, header and units lines (also a units line with one unit), roles, metadata
  cells as conditions, repeated blocks, wide → long, transpose; column step with symbol, kind and date/time →
  elapsed time.
- **Parsing:** decimal comma and thousands separators, `E`/`·10^`, `±` → uncertainty column, `<x`/`>x` (value at the
  limit, flagged), n.d./—/Excel errors → missing (flagged), numbers with their own unit converted within the
  dimension. Rows are kept; flags say why.
- **Datasets:** saved with automatic versions on change, shared to Rechner, Elementrechner, TGA, FTIR and other
  environments (⇄, live or snapshot); check chips per version.
- **Convert and clean → new dataset:** unit conversion per column or for the whole dataset, formula columns with
  constants, trim/filter/sort/drop empty, duplicate flags, replicate means (mean, s, n, SE), join on x (interpolated,
  labelled), Savitzky–Golay (labelled), outlier flags (Grubbs sequential or single pass, Dixon one- or two-sided,
  IQR with Hyndman–Fan type 7 quartiles, Hampel by position or x window, studentised fit residual as a rule of thumb),
  exclusion with a required reason, by row or by drawing a box or clicking points in a graph (a row carries a
  fingerprint, so a live-derived dataset refuses an exclusion that no longer fits after its parent changed); step log
  with counts; live or pinned to the source; flags travel with replicate
  means and every flag change makes a new version.
- **Templates and batches:** anchors and a block that refits to the file; problems named by cell; batch one dataset
  per file or one combined (union of columns, same quantity converted, differing conditions as columns).
- **Export and report:** CSV (with the columns "verwendet" and "Markierungen"), XLSX (with "Protokoll"), JSON,
  Parquet (optional, needs pyarrow), all reading back the same; report bundle with preview figure, tables, `\labval`
  values, data CSV for pgfplots, cited methods text with file hashes; Refresh pinned to the dataset version in the
  report (default) or live (newest version, noted in the report).
- **End-to-end test:** `tools/e2e_datasets.py` (Excel → mark → clean → Rechner, Elementrechner, TGA, FTIR → bundle →
  exports; 24 checks) in a temporary folder.

### Limits
- `.xls` is read via xlrd but has no unit test. Free text from the data (column titles, notes) stays as typed.
- Replicates group by exact equality; formulas have no row shift (differences to the previous row).

## 10. Werkstoffe (materials)

Detail: `modules/werkstoffe/README.md`; methods: `docs/methods/werkstoffe.md`.

### Built
- **Selection:** Ashby chart of any two properties of the shared materials database (log axes, every material as a
  dot in its class colour; materials known only by a typical range placed at its
  geometric mean and marked *nur Spanne*; overview with dots only, family outlines on request), performance index with lines of equal M (draggable), own index from
  exponents, limits, ranked list with the reason for every excluded material; own values with a free-text source,
  ranked when the index uses only the two axes and cited in the report; Materials Project points only with the
  toggle, labelled *berechnet (DFT)*. A click selects a material: its range as a pale box, a card with the main
  values, ranges, sources and decoded designation, and compare / copy / report / share for all or single values.
- **Cards:** 2–6 materials side by side with value kind and source.
- **Designation decoder:** EN AW / EN AC (EN 573, EN 515, EN 1706), steel names and numbers (EN 10027-1/-2), copper
  numbers (EN 1412), plastics codes (ISO 1043), UNS and AISI/SAE explained part by part, with nominal composition
  and equivalents; on the cards, the selection card, the structure view and the tensile test's reference material.
- **Crystallography:** 38 built-in phases (Wyckoff) and CIF import (symmetry operators, publication cited); d, plane
  and direction angles, X-ray density, structure factors from Cromer–Mann form factors, LP factor, computed powder
  pattern for Cu/Co/Mo/Fe/Cr/Ag tubes; rotatable unit cell with (hkl) plane and [uvw] direction.
- **Structure (Struktur):** every material of the shared database (136, including all tensile-test materials) at a
  temperature, with views that switch when T crosses a transition (slider with marks for Ac1/Ac3, solvus, Tg, Tm,
  decomposition). Metals: matrix lattice with the dissolved atoms, unit cells of precipitates and second phases
  (θ′/θ, β″/β, η′/η, S, γ′/γ″, Fe₃C, ε-carbide, Cr₂₃C₆, β-Mg₁₇Al₁₂, …) and a microstructure sketch; martensite with
  c/a from the carbon content. Polymers: chain (zigzag or helix from the fibre period), crystal cell, amorphous coil or
  cross-linked network, morphology. Ceramics and glasses: unit cells with coordination polyhedra, a Zachariasen glass
  network with modifiers. Composites, wood, paper, concrete, glass-ceramics: sketches with their constituents.
  *Wärmebehandlung*: steel quench and temper (Hollomon–Jaffe stages), Al/Mg/Ni ageing (precipitation sequence with
  Arrhenius-equivalent time), recrystallisation; presets or own steps, key frames plus in-between frames placed where
  the change happens (austenite above Ac1, martensite below Ms after Koistinen–Marburger), cross-faded playback at
  0.5–4×, T(t) inset. Wood and paper react to heat (water loss, hemicellulose, cellulose, char, ash in air, cited); a
  material with no transformation in the range says so. Steels, Al–Cu alloys and cold-worked metals open on their
  microstructure; optional etched-micrograph look. Unit cells come from the Crystallography Open Database or the
  literature; models and sketches are labelled as such in the page and the report.
- **Search:** one field (`Ctrl+K`) over tools, views, materials with aliases and designations, phase diagrams, crystal
  phases and the compendium, now also quantities by name (German and English, opening the selection with that axis),
  methods and equations per tool, and material property statements; tools grouped by task, last used first.
- **Compendium:** a reference work of 196 entries, 136 of them materials (designation, every property with range, unit,
  source and check status, linked phases, atlas entries and mechanisms). Every statement has a stable id and its own
  citation or is marked as open; every source shows whether it was checked against the original: † not checked, ◐
  partly, ✓ the statement was found in the original (the tooltip gives the locator), ○ the reference is confirmed but
  the content was not compared. A statement compared with a data sheet or an open article also shows its state (found,
  partly found, differs, absent from the document; 119 such records: 66 match, 41 part, 12 absent). The † mark
  stays on 1526 of 2021 statements (1087 rest only on unchecked sources, 439 mix checked and unchecked parts). It also holds the
  explanation of every view, 12 animated mechanisms (Bain strain as a
  3-D cell, pearlite, lath and plate martensite, upper and lower bainite, tempering, precipitation, recrystallisation,
  dendritic solidification, spheroidising), the atlas of 29 constituents with sketch and fact sheet, usage notes,
  example data and topics, each with full sources. Every tool view links to its entry.
- **Info board:** pick one material or a series, walk through the compendium and pin entries, sections, statements,
  values, figures and the current property chart to a free canvas. Arrange cards, collect them in named frames,
  annotate, compare materials, undo; several boards per project, saved with the project. A pin keeps a copy and shows
  when the compendium changed. The report follows the frame order and gives each statement its own citation; pins
  on unchecked sources raise a warning and, if kept, carry the † mark.
- **Lattice (Gitter):** a section of a base element's lattice at a temperature: phase and a(T); dissolved atoms on
  interstitial (H, B, C, N, O) or lattice sites in their true number; second phase above the solubility limit (lever
  rule, own limit with source); equilibrium vacancies (true count, optional labelled exaggeration), Debye vibration,
  distortion around solutes; schematic edge dislocation, stacking fault and tilt grain boundary; 3D view (rotate,
  zoom), unit cell highlighted and on its own, atomic layer (hkl) at true size; report section with the equations.
- **XRD:** xy/CSV/TXT, `.xrdml`, `.brml`, `.raw` (RAW1.01), `.uxd`, `.ras` with wavelength from the file; SNIP
  background, smoothing, Kα2 stripping, pseudo-Voigt Kα-doublet peak fit, cubic indexing, lattice parameter by least
  squares and Nelson–Riley, Scherrer, Williamson–Hall, phase search against built-in and CIF phases, stick overlays,
  semi-quantification from computed intensities.
- **Phases:** about 30 binary systems in family groups (steels and irons incl. stable Fe–C, Fe–Cr, Fe–Ni; Al with
  Cu, Si, Mg, Mn, Zn, Fe; Cu–Zn, Cu–Sn, Cu–Ni, Cu–Ag; Mg, Ti and Ni alloys; solders; teaching systems; ceramics) drawn
  as smooth boundary lines through cited key points (labelled *schematisch*, with a note on what is cited and what is
  simplified); every alloy in the module maps to its diagram; ideal and regular-solution diagrams computed by convex
  hull; click sets the point; lever rule (with the true composition of compounds beyond the axis), constituents,
  cooling path.
- **Steel:** CE (IIW), CET, Pcm, preheat (EN 1011-2), Ms, Ac1, Ac3, Hollomon–Jaffe, carburising profile and case
  depth.
- **Mechanics:** CLT laminate (ABD, engineering constants, ply stresses, max stress / Tsai–Hill / Tsai–Wu / Hashin,
  first-ply failure); S–N fit with run-outs, Haigh diagram, Marin factors, rainflow (E1049) and Miner; Weibull (LSQ,
  MLE, bootstrap, size effect); mean-stress models Goodman, Gerber and Soderberg credit no compressive mean stress
  (σar = σa, counted in the result), Morrow and Smith–Watson–Topper as before; K_Q for SE(B) and C(T) with the E399 checks, critical crack size; HV/HB/HK from
  indents, conversion only with the user's own table file (otherwise only the labelled rule Rm ≈ 3,3·HV), E112 grain
  size, Hall–Petch; Tafel and Butler–Volmer fit, Stern–Geary, G102 corrosion rate; Larson–Miller and
  Norton–Arrhenius.
- **Electrochemistry (0.10.0):** Autolab NOVA exports read by column name, overload and potential-not-held points
  excluded and marked; open-circuit potential from an OCP record (end value, drift against a limit, shape, difference
  to E_corr); passive range with i_pass, breakdown potential (transpassive above +1 V vs SCE), current transients;
  ranked consistency list against signature windows of twelve alloy classes (carbon steel, chromium stainless 430/409/420/17-4PH,
  martensitic 410/416, 304/304L/321, 316/316L/316Ti, high-alloy 2205/2507/254 SMO/904L/317L, titanium, nickel, aluminium, copper, zinc, magnesium) with a verdict per feature, potential windows
  scored only with a named reference electrode (SHE, SCE, Ag/AgCl, Hg/HgO, MSE, CSE). Windows are compiled from the
  cited sources and were compared with accessible sources on 2026-12-05 (the printed textbooks were not reached; log
  per row in the data file and in `docs/SOURCE_CHECKS.md`). Ticket list and the planned work (cyclic polarisation,
  galvanic series and couples, mass loss, Pourbaix, batteries, analytical methods) in `docs/ELECTROCHEMISTRY.md`.
  The engines of the coming `elektrochemie` module ship in the SDK first (suite 0.9.6): voltammetry
  (Randles–Ševčík, Cottrell, Levich, Koutecký–Levich, CV peaks), impedance circuits with a weighted fit and CPE
  capacitance, cycler capacities, efficiencies, fade and dQ/dV, and readers for the text exports of BioLogic, Gamry, CHI,
  PalmSens, Arbin, Neware and NOVA (0.9.7; `docs/methods/elektrochemie.md`).
- **Cyclic polarisation and pitting (0.11.0):** a scan with a reverse branch is split at the vertex; Tafel, passive
  range and breakdown use the forward branch; the reverse branch gives the hysteresis sign, the protection potential
  E_prot where the loop closes (compared with E_corr and E_b), the loop area and the second corrosion potential
  (ASTM G61). PREN from a typed composition (16 N, 30 N or W form) and the critical pitting temperature from a
  temperature-ramp table (ASTM G150, criterion and hold time settable) with its own view.
- **Galvanic couples (0.12.0):** galvanic series in seawater (26 materials, V vs SCE) with the couple's anode, ΔE and
  the verdict for a harsh, normal or controlled environment; a second measured curve with its own area coupled to
  the sample (Evans diagram: couple potential, galvanic current, current density on the anode). The classification
  takes feature weights, the hysteresis sign and a typed PREN, and says clear / unsure / weak.
- **Own classes and reference curves (0.14.0):** own classes for the classification (windows per electrolyte and a
  source, JSON import and export to share between labs) are ranked with the bundled ones and marked *; a stored
  polarisation curve as reference, evaluated alike, overlaid in the Tafel plot and compared by ΔE_corr, Δlg i_corr
  and ΔE_b. Since 0.19.2 own classes can also be saved in the Bibliothek (type "Korrosionsklassen", windows with
  units on any reference scale, source required) and are ranked from there. Since 0.19.3 the bundled classes
  include zirconium, and besides chloride there are window sets for 0.5 M sulphuric acid and physiological solution
  at 37 °C; the select offers them. Since 0.19.4 also concrete pore solution with chloride (carbon steel).
- **Pourbaix diagram (0.13.0):** potential–pH diagram of Fe, Cu, Zn, Ni or Al in water at 25 °C from ΔfG° (CODATA,
  NBS 1982), dissolved species at a chosen activity, water lines; the measured E_corr on the SHE scale at the typed pH
  with the reading immunity, corrosion or passivation possible. No chloride complexes.
- **Mass-loss coupons and cathodic protection (0.16.0):** in the Korrosion tool, the corrosion rate of weighed coupons
  after ASTM G1 (mm/a, mpy, g/(m²·d)) with mean and scatter of several coupons, the density from the chosen metal, the
  ratio to the rate from i_corr, and the repeated-cleaning curve with point B; cathodic protection after DNV-RP-B401
  (2010): current demand initial, mean and final with coating breakdown, net anode mass for Al or Zn anodes.
- **Elektrochemie tool (0.15.0):** a measurement file from BioLogic, Gamry, CHI, PalmSens, Arbin, Neware or NOVA
  (text export) is read with its technique and evaluated by mode: cyclic voltammetry (peaks, ΔE_p, E½, peak ratio,
  Randles–Ševčík plot of i_p against √v with the diffusion coefficient), impedance (Nyquist and Bode, equivalent
  circuit fitted with weights, R_ct, CPE capacitance, i_0), cycling (capacity per cycle, coulombic and energy
  efficiency, fade and end of life at a settable limit, dQ/dV with peaks) and chronoamperometry (Cottrell plot, D from
  the slope). Each mode with its figures, values with equation, report section and view sources. Moved to the module
  Elektrochemie in 0.19.0 (suite 0.9.15, section 12); an environment last left on the tool links there, and old reports
  with electrochemistry sections still refresh here.
- **Several samples in one figure (0.17.0):** in the Korrosion tool, up to eight further stored polarisation curves
  evaluated like the sample and drawn together; table per curve (E_corr, i_corr, β_a, β_c, E_b), mean ± s of E_corr,
  geometric mean and scatter factor of i_corr, mean ± s of E_b over the curves that break down.
- **Polarisation curve of a fuel cell or water electrolyser (0.16.0):** fifth mode of the Elektrochemie tool. Cell
  voltage against current density with the fitted model (fuel cell after Kim et al. 1995 with activation, ohmic and
  mass-transport terms; electrolyser with Tafel and ohmic terms), power density curve with its maximum, exchange
  current density, reversible and thermoneutral water voltages at the cell temperature (CODATA), voltage and
  efficiency at a reference current density.
- **Measurement uncertainty:** K_Q and the critical crack length (± on P, B, W, a, S, K_Ic, σ, Y), the hardness mean
  (indent scatter as type A, plus force and length measurement), CE, CET, Pcm, Ms, Ac1, Ac3 and the preheat
  temperature (± on every element and on thickness, hydrogen and heat input); a result that depends on no uncertain
  input is left out.
- **What each view shows:** a one-line explanation per view, the full explanation and the view's own sources in a
  fold; report figures cite the sources of their view. The structure tool's temperature slider spends its travel on
  the transition ranges (marked on the track) and compresses the quiet stretches.
- **Report and sharing:** every tool as a report section (figures, tables, `\labval` values, pgfplots data, methods
  text, a reference for every source and data file), Refresh from the stored request; environments, overview, datasets
  from the Datenaufbereitung, project index.

### Limits
- Compendium: many sources are not yet checked against the original; the counts are in `docs/VALIDATION.md`. Info
  board card previews stay in the language they were pinned in.
- Cromer–Mann coefficients were transcribed without the original at hand (checked by f(0) = Z and line orders);
  no real instrument files were available, so the readers are tested on synthetic files written to the published
  layouts. Bruker RAW4 is refused.
- Cubic indexing only; Cu–Ni from the ideal model deviates from the assessed diagram by up to about 25 K; the ideal
  critical diameter (Grossmann) is not built; Weibull MLE without the small-sample unbiasing factor.
- No ICDD data and no hardness conversion tables are included.
- Corrosion: the classification is a consistency statement over twelve alloy classes, not an identification; alloys
  outside the list (brass, bronze, tool steels, …) match the nearest class or none, and the ferritic and martensitic
  chromium steels are one class (the split is ticket EC-11). Only chloride and "other" as
  electrolyte classes; E_prot does not yet enter the classification (EC-14); passive range and breakdown follow fixed
  slope and current thresholds that the user can change but that are not from a standard.
- Lattice model: defect and precipitate geometry is schematic; no short-range order or segregation; a constant α away
  from tabulated points.
- Structure tool: phases follow simple rules per alloy family, not a thermodynamic calculation; heat-treatment frames
  are equilibrium-type states along the path (no kinetics of nucleation, no retained austenite amount); microstructure
  sketches are not to scale; heating and cooling times on the path are assumed.

## 11. Diagramme (graphs)

The open module for figures that no fixed workflow covers. A figure is one JSON document, drawn by matplotlib, so the
preview is the report figure.

- **Data:** tables typed in or pasted, files, derived columns from formulas, live datasets from the Datenaufbereitung,
  and the values and measured curves of any other module ("from another module", grouped and searchable).
- **39 plot types:** lines, scatter, steps, stems, areas, bands, bars, histograms, ECDF, KDE, box, violin, strip, Q–Q,
  bubble, colour-mapped scatter, hexbin, 2D histogram, heatmap, contours, vector and stream plots, waterfall, surface,
  wireframe, 3D scatter, polar, ternary, pie, functions, reference lines and bands, point labels.
- **Layout:** Cartesian, polar, ternary and 3D panels on a free grid, twin axes, seven axis scales, six tick formats,
  legends inside or outside the plot, annotations (text, arrows, lines, shapes, brackets, live values), palettes that are
  safe for colour-blind readers, and access to matplotlib's style settings.
- **Per-layer operations:** normalise, offset, scale, baseline, smooth, derivative, integral, sort, downsample, rolling
  statistics, grouping.
- **Fits:** eleven built-in models and own equations, by Levenberg–Marquardt, with parameter uncertainties, fit statistics,
  confidence and prediction bands, residuals and points left out by a click.
- **Python, with approval:** a script from a file never runs until you approve exactly that text. Refresh never runs an
  unapproved script. Scripts run in a separate process with a time limit.
- **Output:** PNG, PDF, SVG and EPS, the document as JSON, a template, a standalone Python script, and a report result with
  the figure, data, fit tables and every fit number as a live value with its equation. Refresh redraws it.

**Limits.** Points are left out by click only (no box or lasso), 3D views are set through angle fields, and the script
editor has no syntax highlighting. The Elementrechner holds no data tables, so its curves cannot be drawn here directly.

## 12. Elektrochemie (electrochemistry)

Module since suite 0.9.15 (ticket EC-10); the evaluation is the SDK package `labechem`, the same code the Werkstoffe
tool used, so a file gives the same numbers in both. Methods in `docs/methods/elektrochemie.md`.

### Built
- **Files:** BioLogic EC-Lab `.mpt`, Gamry `.DTA`, Autolab NOVA, CHI, PalmSens, Arbin and Neware text exports, or any
  table with potential, current and time; the technique is read on load and a file that cannot be read is refused
  with its reason.
- **Modes:** cyclic voltammetry (peaks, ΔE_p, E½, peak ratio, Randles–Ševčík with D; rotating disk since 0.2.0:
  Levich D from limiting currents, Koutecký–Levich kinetic current i_k and factor B), impedance (circuit fit, Nyquist
  and Bode, R_ct, CPE capacitance, i_0), cycling (capacity, coulombic and energy efficiency, fade, end of life, dQ/dV),
  chronoamperometry (Cottrell, D), fuel-cell and electrolyser polarisation (model fit, power maximum, apparent i_0,
  water voltages, efficiency), open-circuit potential since 0.4.0 (E_OCP, drift against a limit, shape of the record,
  reference electrode; the same evaluation and figure as the Werkstoffe corrosion tool).
- **Report:** sections with figures, values with equation and group, sources per view; the value keys are the same
  as in the former Werkstoffe tool (`elektrochemie-…`).
- **Takeover from Werkstoffe:** lists the Werkstoffe environments of the project that hold electrochemistry and copies
  the files, inputs and view into a new environment; Werkstoffe stays unchanged.
- Environments, overview, values window, project index, provenance and measurement uncertainty as in every module.

### Limits
- Binary formats (`.mpr`, Arbin `.res`, Neware `.nda`) are not read. Only NOVA has been checked against real files.
- Rotating disk from typed rows only: the limiting currents are not yet read from a series of LSV files. The fade and
  dQ/dV statements in the compendium are open.
- Corrosion evaluation of a polarisation scan (Tafel, E_corr, i_corr, rate) is in the Werkstoffe corrosion tool only
  (decision 2026-12-07, IN-15); a PDP file opens here as a CV.

## 13. Suite-wide plans

### Cross-module features – built
- Values from the project index go into the own equations of Zugversuch, Mikroskopie, FTIR and TGA, the constants of
  the Datenaufbereitung, and input fields of the Elementrechner and Werkstoffe, with unit conversion and a refusal
  for a different dimension. Werkstoffe takes the value without its uncertainty.
- TGA step loss vs the theoretical loss of a decomposition; FTIR peak table vs a drawn structure; Elementrechner values
  in the Rechner with origin; TGA–FTIR evolved-gas spectra into the FTIR search; datasets from the Datenaufbereitung
  in the Rechner, Elementrechner, TGA and FTIR; values between environments in every module.

### Suite architecture – built (`docs/ARCHITECTURE.md`)
Golden tests, report revisions and provenance, projects and persistent environments, typed results and shares, live
bindings and local dependencies, project index, provenance view and retention.

### User interface – built
Overview first, detail on demand, in every module: shared page parts, an overview board per module, a molecule
designer with grid, element palette and bond tool, hub cards and status in the Lab dialog.

### Possible next steps
- Per-project filter of the hub's report list.
- FTIR peaks and Mikroskopie measurements to the project index.
- TGA evolved-gas analysis in the report; DSC temperature calibration.
- Dataset variables inside Rechner graph expressions; replicate grouping with a tolerance; row shifts in formulas.

- An image editor module.
