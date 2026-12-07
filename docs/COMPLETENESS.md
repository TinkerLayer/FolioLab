# Feature completeness

Features have shipped unfinished: a graph without the parts, labels or data its siblings have, a calculation that
another module already did better. This check stops that. It runs together with the integration check
(`docs/INTEGRATION.md`, section 3) and extends `docs/RULES.md` section 2 ("build the whole tool") with checklists per
kind of feature that grow with every correction.

`sdk/python/tests/test_completeness_doc.py` checks the structure of this file and the items a machine can check.

## 1. When

Every new feature, addition or change of a feature, in every module, the hub and the SDK, every time. A correction
from the user is a change too, and may add to the checklists (section 4).

## 2. The check

1. **Classes.** Name every class in section 3 the feature belongs to. A new figure that shows a fitted value is in G
   (graph), C (calculation) and R (report section).
2. **Checklist.** Go through every item of those classes. Each item is met, fixed in the same change, written down as a
   CP ticket (section 5), or does not apply, with the reason in the commit message.
3. **Siblings.** List the existing features of the same class in every module, for example every figure with the same
   kind of plot (polarisation curves in Werkstoffe korrosion and Elektrochemie), every fit, every importer. Whatever a
   sibling can do, the new feature can do too, unless it does not apply.
4. **New capabilities.** If the new feature brings something its siblings lack, add it to them in the same change or
   write a CP ticket. If it is general, it also becomes a checklist item (section 4).
5. **Record.** The commit message gets one line: `Completeness: classes; siblings compared; CP tickets`.

## 3. Checklists

### G: graphs (report figures and page plots)

| ID | Requirement | Origin | How it is checked |
|---|---|---|---|
| G-1 | Every piece of information the graph can show is a switchable part with its own caption fragment. The default is minimal (curve and fit) and unfolds into detail; presets for common sets. | user, graph rules (2026-12-05) | review: open "Anpassen", every part on and off |
| G-2 | Key values are written at their lines or points (E_b at the line, pH at the equivalence point, i_pass at the band). | user (2026-12-05) | review: render with all parts on |
| G-3 | Legends never cover data. With many entries the legend goes below the x axis and the image grows. | user, OCP/PDP figures (2026-12-05) | measured: `tools/layout_check.py` (`labstyle.layout_faults`, fault `legend-over-data`); every report figure goes through `labstyle.clear_legends` and `legends_below` (`test_layout_faults`); page plots by review |
| G-4 | No text overshoots its boundaries: tick labels, annotations, legends and named y ticks fit. | user (2026-12-05) | measured: `tools/layout_check.py` (faults `text-over-text`, `text-over-frame`, `text-cut`); every report figure goes through `labstyle.fit_texts` (`test_layout_faults`); review with all parts on, long names, both languages |
| G-5 | Separate graphs instead of fused ones; reference items have labels so they can be cited; sources per view. | user (2026-12-05) | review |
| G-6 | Options for what changes the drawing (axis orientation, units, potential scale, time unit). The axis label names the reference, e.g. "E vs. Ag\|AgCl [V]". | user (2026-12-05) | review; RULES 2.6 |
| G-7 | A customised report figure stays live on the page: "Anpassen" opens the same parts. | user (2026-12-05) | review; RULES 1.3 |
| G-8 | The points the graph draws are a data item next to it (`<figure>-daten`, numeric columns first, text columns last without a label, a default plot). | NOVA export (2026-12-06), IN-9, IN-11 | `tests/test_figure_data.py` of the module (this file's test requires it for every module that produces figures) |
| G-9 | Labels, captions and descriptions are LaTeX-clean: no raw °, ², ³, µ or \|, every % escaped. | IN-10, IN-12 | `test_figure_data.py` of the module; `tex_escape` |
| G-10 | Every number in a legend, annotation or table beside the graph is a value with its disclosure (RULES 1.1, 1.11). | RULES 1.1 | review; `disclosure_gaps` |
| G-11 | German and English, including parts, captions and axis labels. | RULES 1.8 | golden files in both languages |
| G-12 | Page plot and report figure match: what the page shows, the report can show, and the other way round. | RULES 1.3 | review; RULES section 4 lists the known exceptions |
| G-13 | Left-out fit points change the key values and tables, not only the drawing. | RULES section 4 | review |
| G-14 | Reference curves, literature points and library spectra drawn in the graph are cited. | RULES 1.7 | `cites` of the figure |
| G-15 | Every sibling graph of the same kind has the same options (axis scales, units, reference lines, overlays). | user (2026-12-06), this file | sibling comparison, section 2 step 3 |

### C: calculations

| ID | Requirement | Origin | How it is checked |
|---|---|---|---|
| C-1 | One implementation in the SDK (`labcalc`), used by every module that needs it; no second copy. | RULES 1.2, IN-5, IN-6 | grep for the formula's constants and names across modules |
| C-2 | Every result is a value with key, label, unit and group, and an equation with its numbers (`eq`, `eqn`) or a kind (measured, input, literature, count, script). | RULES 1.1, 1.11 | `disclosure_gaps` empty in the module's disclosure test |
| C-3 | Units go through `labcalc.units`; dataset columns are converted with their unit (`in_unit`), never read raw. | IN-3 | a test with non-SI input (e.g. mV and mA) |
| C-4 | Unhappy cases: empty input, one point, missing values, wrong units, singular or impossible cases give a correct result or a clear message. | RULES 2.5 | tests per case |
| C-5 | Series of runs give mean, spread and confidence interval, as the titration runs and Zugversuch series do. | titration runs, Zugversuch series | sibling comparison |
| C-6 | Checked against an independent route: another implementation, a hand calculation or literature (e.g. G102 against Rechner's Faraday equation). | IN-5 | a test; literature data in `docs/VALIDATION.md`, marked "not yet checked" until checked |
| C-7 | Inputs can come from datasets, the project index or other modules instead of typing. | IN-1, IN-2, IN-3, IN-8 | review; `docs/INTEGRATION.md` |
| C-8 | Both directions where they exist (forward and inverse, e.g. concentration from volume and volume from concentration). | RULES 2.4 | review |
| C-9 | The assumptions and inputs a result depends on (start volume, temperature, model) are shown with the result and in the report. | user question on the 75 mL runs (2026-12-06) | review |

### I: imports (files, datasets, values from other modules)

| ID | Requirement | Origin | How it is checked |
|---|---|---|---|
| I-1 | Instrument files and Datenaufbereitung datasets both work, with column roles guessed and confirmable. | IN-3 | a dataset test next to the file test |
| I-2 | Wrong format, missing column and non-finite rows give a message, not a crash or a silent wrong number. | RULES 2.5 | tests |
| I-3 | Tests use synthetic data only; the user's measurement files never enter the repository. | user | review |
| I-4 | Values taken from the project index keep their unit (converted) and their provenance. | IN-1, IN-2 | review; `takeIndex` |
| I-5 | Older saved inputs still open and refresh. | RULES 1.9 | a test with an old state |

### R: report sections

| ID | Requirement | Origin | How it is checked |
|---|---|---|---|
| R-1 | German and English. | RULES 1.8 | golden files in both languages |
| R-2 | LaTeX-clean: text through `tex_escape`/`tx`, no raw °, ², ³, µ or \|, every % escaped. | IN-10, IN-12 | a test over every `.tex` file of the bundle (as TGA `test_latex_files_have_no_raw_unicode`) |
| R-3 | Every value has an equation with its numbers or a kind. | RULES 1.11 | `disclosure_gaps` |
| R-4 | Refresh rebuilds the same section; value keys do not change. | RULES 1.9 | rebuild test |
| R-5 | Every include switch the module offers (figures, tables, values, data) works, and data can be switched off. | IN-11 (Elementrechner had no data switch) | test with the switch off |
| R-6 | Golden files are regenerated only with a diff that shows the intended changes alone. | IN-9 to IN-13 | the diff, in the commit message |
| R-7 | Figures and tables declare their sources and methods steps. | RULES 1.7 | `cites`, `steps` |

## 4. Addenda: corrections that apply to more than one feature

When a correction fits more than one feature (more than one graph, more than one calculation), it becomes a checklist
item in section 3, with its date and origin, and every existing feature of that class is checked against it in the same
change. Features that fail are fixed or get a CP ticket. The same holds for calculation principles: a correction to one
fit, unit rule or statistic that fits others becomes a C item.

| Date | Correction | Origin | Item | Existing features checked |
|---|---|---|---|---|
| 2026-12-05 | Parts, values at lines, legend below, no clipped text, separate graphs, reference in the axis label, live customised figures | user, OCP/PDP and earlier figures | G-1 to G-7 | all modules, CP-1 (2026-12-07, `docs/completeness/CP-1.md`); misses CP-4 to CP-11 |
| 2026-12-06 | The data behind every figure | NOVA export | G-8 | all modules (IN-9, IN-11); Rechner, Diagramme and Datenaufbereitung without a test: CP-2 |
| 2026-12-06 | No raw LaTeX characters | IN-10, IN-12 | G-9, R-2 | TGA, `tex_escape`, data labels of every module (IN-11 tests); every `.tex` file of the other modules: CP-3 |
| 2026-12-06 | Inputs of a result are visible with it | 75 mL titration runs | C-9 | all modules, CP-1; misses CP-9 |
| 2026-12-06 | Same options for every sibling graph | user | G-15 | all modules, CP-1; misses CP-6 |

## 5. Tickets

| ID | Ticket | Modules |
|---|---|---|
| CP-1 | First full run of the checklists over every figure and calculation of every module: a table figure × G-1 to G-7, G-12, G-15 and calculation × C-9, kept in this file; every miss fixed or a ticket. | all |
| CP-2 | Rechner, Diagramme and Datenaufbereitung write data items next to their figures (Datenaufbereitung: the dataset `daten` next to `vorschau`), but no `tests/test_figure_data.py` proves that every figure has the points it draws (G-8). | rechner, diagramme, datenaufbereitung |
| CP-3 | R-2 across modules: many module tests read their `.tex` files, but which of them test every file for raw °, ², ³, µ, \| and unescaped % is not yet checked. TGA's `test_latex_files_have_no_raw_unicode` is the model; every module that writes a report gets such a test. | all |
| CP-4 | G-2, values at their lines, from CP-1: Werkstoffe korrosion E_prot, E_OCP, CPT, E_c/I_g, mean E_corr, Pourbaix point (only in the legend; the page writes them at the lines); labechem EOL limit, E_rev/E_tn; Zugversuch verlauf Rp0,2, ReH, Agt marks, linear R², series marks; TGA onset values and Ea means off by default; Mikroskopie D10/D50/D90 and shape values only in the legend; Elementrechner pKa / pH at half equivalence, pKa and t½ lines, kinetics values, deviation bias/RMS; Rechner regression parameters and slider point; Datenaufbereitung mean/min/max lines. Add a `.wert` part per line, as `durchbruch.wert` does. | werkstoffe, elektrochemie, zugversuch, tga, mikroskopie, elementrechner, rechner, datenaufbereitung |
| CP-5 | G-1/G-7, parts and presets, from CP-1: no parts on Zugversuch linear, abweichung, kandidaten and the series figures, Rechner zeile, the pinned Ashby copy of the Werkstoffe infoboard; no presets on the `labechem` figures and on several Werkstoffe tool figures; Tafel and zyklen start with every part on (not minimal); Diagramme fit band, residuals and equation are one part. | zugversuch, rechner, werkstoffe, elektrochemie, diagramme |
| CP-6 | G-6/G-15, options of sibling figures, from CP-1: Werkstoffe cpt, kopplung and vergleich lack the scale, unit and axis options of tafel; `labechem` has no reference-electrode input outside OCP (CV axis "E [V]", KL key row), no Ω·cm² option, Bode has no options; Zugversuch series and linear lack the x option, abweichung and kennwerte the unit option; TGA dsc lacks x T/t, vergleich lacks y %/mg; FTIR spektrum has no options and vergleich no normalised view; Mikroskopie size plots lack log x and Q3; Elementrechner has no dpH/dV figure, no K/°C or log options, kinetics axes without units; Rechner diagramm lacks log scale, residuals and bands; Diagramme ignores the editor's scale options in the report; Datenaufbereitung has no log scale. | werkstoffe, elektrochemie, zugversuch, tga, ftir, mikroskopie, elementrechner, rechner, diagramme, datenaufbereitung |
| CP-7 | G-12, page and report differ, from CP-1: Werkstoffe page Tafel (options, fit windows), OCP (min axis, wedge, extreme), hardness indents (no report figure), laminate stresses (one figure against separate views); Elektrochemie and Werkstoffe pages draw Bode phase only and no CE/EE panel, KL without the 1/i_k marker; Zugversuch page overlays other runs, has a true stress-strain tab without a report figure, shows candidates as a table only, linear legend richer on the page; TGA page y in % only, mixture TG curve only on the page; FTIR page stack normalised, report not; Mikroskopie has no size, shape or cumulative page plots; Elementrechner page draws further titration runs, lacks pKa lines, t½ marks, other orders; Datenaufbereitung page has one y column and row index, the report up to four y with error bars. Fix, or list the difference in RULES section 4. | werkstoffe, elektrochemie, zugversuch, tga, ftir, mikroskopie, elementrechner, datenaufbereitung |
| CP-8 | G-13, left-out points, from CP-1: in Elementrechner kinetics and Rechner fits, leaving out points changes the drawing only, while the text, table and values keep the fit over all points; `labechem` Randles–Ševčík, Levich, KL and Cottrell fits have no "points in the fit" option as Werkstoffe wh/hp/nr have. | elementrechner, rechner, elektrochemie |
| CP-9 | C-9, inputs shown with the result, from CP-1: Werkstoffe korrosion scan rate is no input (G5/G59/G61), CPT text lacks area and hold potential, Evans electrode areas only as a key row; the Elektrochemie page does not repeat c, A, n, T next to D, i0 and η; Zugversuch series table lacks L0, v and threshold per run; TGA comparison table lacks heating rate and atmosphere. | werkstoffe, elektrochemie, zugversuch, tga |
| CP-10 | G-5, from CP-1: the reference-curve part of the Werkstoffe Tafel figure (`figparts.py`) cites nothing, though the methods text cites the curve file. | werkstoffe |
| CP-11 | G-3/G-4 on page plots: CP-1 measured report figures and exports only. The page plots (canvas and SVG in the module pages) need the same check, with long names and both languages. Left from CP-1's measurement: the Zugversuch graphic PDF report page (a fixed page, so the field legend cannot go below; at the best free spot it still covers data and curve numbers) and a Diagramme text layer the user placed at the plot edge. | all |

## 6. Done

| ID | What changed | Test |
|---|---|---|
