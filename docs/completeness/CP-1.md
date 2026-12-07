# CP-1: first full completeness run (2026-12-07)

Every report figure and every calculation of every module, checked against `docs/COMPLETENESS.md` section 3:
G-1 to G-7, G-12 and G-15 per figure, C-9 per calculation. Suite 0.9.26.

How it was checked:

- **G-3 and G-4 measured.** `tools/layout_check.py` runs each module's test suite and measures every figure the suite
  saves with `labstyle.layout_faults`. It finds a legend over drawn data points, two texts over each other (labels,
  tick labels, axis labels, titles, legends), a label inside a plot that runs over the plot frame, and text cut off by
  its clip box. Section 1 gives the result after the fixes of this change.
- **The other items reviewed.** The code of every report figure and calculation was read (no rendering). Sections 2
  and 3 give the result. "ok" means met; a CP number means not met and ticketed; "n.c." means not checked in this run.

## 1. G-3 and G-4, measured

| Module | Figure kinds measured | Clean | Remaining |
|---|---|---|---|
| Datenaufbereitung | 1 | 1 | |
| Diagramme | 2 | 1 | a text layer the user placed at the plot edge is cut (`test_layers`); user-placed, left as placed (CP-11) |
| Elektrochemie | 3 | 3 | |
| Elementrechner | 8 | 8 | |
| FTIR | 10 | 10 | |
| Mikroskopie | 10 | 10 | |
| Rechner | 3 | 3 | |
| TGA | 11 | 11 | |
| Werkstoffe | 58 | 58 | |
| Zugversuch | 15 | 14 | graphic PDF report page: the field legend at the best free spot still covers data and the curve numbers (CP-11) |
| **All** | **121** | **119** | |

A figure kind is one figure-making function; the suites save it many times with different data. Before the fixes,
TGA had 3 of 11 clean and Zugversuch 7 of 15; most modules had legends over data.

What was fixed for this table:

- `labstyle.clear_legends`: a legend inside a plot that lies over drawn data goes below the x axis, for every report
  figure (`labbundle`, unless the user placed the legend). Before, `legends_below` moved only legends drawn with
  `labstyle.legend(below=…)`; most modules draw plain `ax.legend`, so their legends stayed over the data.
- `labstyle.fit_texts`: a label inside a plot that runs over the plot frame comes back inside (a label wider than the
  plot gets a smaller font first); value labels that overlap each other are moved apart with `spread_labels`. Runs on
  every report figure unless the user switched spreading off.
- Zugversuch exports (PNG files, image appendix, graphic PDF report) get the same through `charts.tidy`; report pages
  have a fixed size, so a legend over data there takes the best free spot instead of going below.
- TGA composition bar: legend below through `labstyle.legend` instead of a fixed anchor that ran over the tick labels.
- `layout_faults` measures slanted tick labels by their distance across the text direction (their upright boxes
  overlap even when the text does not), and judges an annotation by the point it labels.

## 2. Figures

G-3 and G-4 are in section 1. Static review by module.

### Werkstoffe korrosion and the shared electrochemistry figures (`labechem`)

| Figure | G-1 | G-2 | G-5 | G-6 | G-7 | G-12 | G-15 |
|---|---|---|---|---|---|---|---|
| tafel | default not minimal (CP-5) | E_prot, E_OCP only in the legend (CP-4) | reference-curve part not cited (CP-10) | ok | ok | page lacks scale, unit, axis options and the Tafel/R_p windows (CP-7) | ok |
| ocp | ok | ok | ok | ok | ok | page lacks the min axis, drift wedge, extreme (CP-7) | ok |
| cpt | ok | CPT and level only in the legend (CP-4) | ok | no current-unit option (CP-6) | ok | page writes values at the lines, report does not (CP-4) | CP-6 |
| kopplung | ok | E_c, I_g only in the legend (CP-4) | ok | no scale option (CP-6) | ok | as cpt (CP-4) | CP-6 |
| vergleich | ok | mean E_corr only in the legend (CP-4) | ok | no scale or unit option (CP-6) | ok | ok | CP-6 |
| reihe, signatur | ok | ok | ok | ok | ok | ok | ok |
| pourbaix | ok | point value only in the legend (CP-4) | ok | ok | ok | page labels the point (CP-4) | ok |
| cv | no presets (CP-5) | ok | ok | axis "E [V]" names no reference; no `ref` input in `labechem` (CP-6) | ok | ok | CP-6 |
| rs, levich, cottrell | no presets (CP-5) | ok | ok | n.c. | ok | ok | no "points in the fit" option (CP-8) |
| kl | no presets (CP-5) | ok | ok | key row "E = x V" names no reference (CP-6) | ok | page has no 1/i_k marker (CP-7) | CP-8 |
| nyquist, dqdv, leistung | no presets (CP-5) | ok | ok | nyquist: no Ω·cm² option (CP-6) | ok | ok | n.c. |
| bode | no presets (CP-5) | ok | ok | no options (CP-6) | ok | both pages draw phase only (CP-7) | n.c. |
| zyklen | all six parts on (CP-5) | EOL limit only in the legend (CP-4) | ok | n.c. | ok | pages lack the CE/EE panel (CP-7) | n.c. |
| polar | no presets (CP-5) | E_rev, E_tn as legend lines (CP-4) | ok (cited, 0.9.24) | ok | ok | ok | n.c. |

### Werkstoffe, other tools

| Figure | G-1 | G-2 | G-5 | G-6 | G-7 | G-12 | G-15 |
|---|---|---|---|---|---|---|---|
| auswahl diagramm (Ashby) | presets only with ranks | n.c. | n.c. | n.c. | ok | n.c. | pinned infoboard copy has no parts (CP-5) |
| kristall linien; phasen diagramm; stahl aufkohlung; bruch risslaenge; ermuedung haigh, rainflow; kriechen lmp, norton; xrd nr | no presets (CP-5) | n.c. | n.c. | rainflow: x option ok; others n.c. | ok | ok | ok |
| xrd diagramm, wh; ermuedung woehler; weibull; haerte hallpetch | ok | n.c. | n.c. | xrd: y lin/log ok | ok | hardness indents plot on the page has no report figure (CP-7) | ok |
| laminat spannungen | no presets (CP-5) | n.c. | three stresses in one figure, the page has separate views (CP-7) | n.c. | ok | CP-7 | n.c. |
| sketches and 3-D (zelle, mech, atlas, gitter, schnitt, gefuege-punkt) | finished images without parts | n.c. | n.c. | n.a. | no parts | n.c. | n.c. |

### Zugversuch

| Figure | G-1 | G-2 | G-5 | G-6 | G-7 | G-12 | G-15 |
|---|---|---|---|---|---|---|---|
| verlauf | ok | Rp0,2, ReH, Agt not marked (CP-4) | ok | ok | ok | page overlays other runs, report does not (CP-7) | ok |
| linear | no parts (CP-5) | no R² at the line (CP-4) | ok | unit only (CP-6) | options only | page legend has R², t0, max. deviation (CP-7) | lacks the x option of verlauf (CP-6) |
| abweichung | no parts (CP-5) | ok | ok | no unit option (CP-6) | no parts | no page plot (CP-7) | CP-6 |
| feld | ok, no presets | Rm only | ok | ok | ok | ok | ok |
| kandidaten | no parts (CP-5) | ok | ok | ok | no parts | page shows a table only (CP-7) | ok |
| lastspitzen, lastspitzen-ausgleich, probe | ok | ok | ok | ok | ok | n.c. | ok |
| series verlauf, dehnung, kennwerte | no parts per run (CP-5) | Fmax only; dehnung no marks (CP-4) | ok | no x option, no unit option (CP-6) | options only | ok | CP-6 |
| (page "wahr", true stress-strain) | no report figure (CP-7) | | | | | | |

### TGA, FTIR, Mikroskopie

| Figure | G-1 | G-2 | G-5 | G-6 | G-7 | G-12 | G-15 |
|---|---|---|---|---|---|---|---|
| TGA tg | ok | onset values off by default (CP-4) | ok | ok | ok | page y in % only (CP-7) | ok |
| TGA suche, zusammensetzung, trennung | ok | ok | ok | trennung: none | ok | n.c. | ok |
| TGA mischung | ok | ok | ok | none | ok | page draws the mixture TG curve, report DTG only (CP-7) | ok |
| TGA dsc | ok | ok | ok | no x T/t option (CP-6) | ok | n.c. | CP-6 |
| TGA kinetik | ok | Ea means off by default (CP-4) | ok | ok | ok | n.c. | ok |
| TGA vergleich | ok | ok | ok | x only, no y %/mg (CP-6) | ok | ok | CP-6 |
| FTIR spektrum | ok | ok | ok | no options (CP-6) | ok | n.c. | ok |
| FTIR suche, anpassung, mischung | ok | anpassung: centre labels opt-in | ok | label option only | ok | n.c. | ok |
| FTIR vergleich | ok | strongest band opt-in | ok | no normalised view (CP-6) | ok | page stack is normalised, report is not (CP-7) | CP-6 |
| Mikro bild, partikel, histogramm, vergleich | ok | ok | ok | ok | ok | ok | ok |
| Mikro groessen, vergleichsverteilung | ok | D50/D10/D90 only in the legend (CP-4) | ok | no log x, no Q3 on the overlay (CP-6) | ok | no size plot on the page (CP-7) | CP-6 |
| Mikro form, profil | ok | values in the legend only (CP-4) | ok | ok | ok | form: no page plot (CP-7) | ok |

### Elementrechner, Rechner, Diagramme, Datenaufbereitung

| Figure | G-1 | G-2 | G-5 | G-6 | G-7 | G-12 | G-15 |
|---|---|---|---|---|---|---|---|
| ER titration | ok | no pKa / pH at half equivalence (CP-4) | ok | no options (CP-6) | ok | page draws further runs, report does not (CP-7) | no dpH/dV figure (CP-6) |
| ER titration-abweichung | ok | bias/RMS in the table only (CP-4) | ok | ok | ok | no page plot (CP-7) | ok |
| ER dg-t | ok | ok | ok | no K/°C option (CP-6) | ok | ok | ok |
| ER speziation, kette | ok | pKa and t½ not at their lines (CP-4) | ok | no log option (CP-6) | ok | page lacks pKa lines / t½ marks (CP-7) | ok |
| ER kinetik (Arrhenius, order, sim) | ok | values as legend rows only (CP-4) | ok | order and sim axes without units (CP-6) | ok | page lacks leave-out, other orders, t½ (CP-7) | ok |
| Rechner diagramm | ok | regression parameters in the legend only (CP-4) | ok | no log scale (CP-6) | ok | n.c. | no residuals or bands, as Diagramme has (CP-6) |
| Rechner zeile | no parts (CP-5) | slider point unlabelled (CP-4) | ok | no options | no parts | n.c. | CP-5 |
| Diagramme | no presets; band, residuals and equation one part (CP-5) | equation box off by default | ok | report ignores the editor's scale options (CP-6) | n.c. | ok | no x-column or leave-out option in the report (CP-6) |
| Datenaufbereitung vorschau | ok | mean/min/max lines without values (CP-4) | ok | x only, no log (CP-6) | ok | page: one y column and row index; report: up to four y, error bars (CP-7) | CP-6 |

## 3. Calculations (C-9)

| Module | Calculation | C-9 |
|---|---|---|
| Elementrechner | titration, calculated curve and known substance | fixed: start volume from the result, temperature and pK_w in the text |
| Elementrechner | titration, unknown sample; thermo; speciation; kinetics | ok (T stated in thermo and kinetics) |
| Rechner | fits | fixed: "unweighted" stated; model, range, n and t were already stated |
| Rechner | formulas | ok (inputs table with sources) |
| Diagramme | fits | fixed: x range and left-out rows stated |
| Datenaufbereitung | cleaning, statistics | ok |
| Werkstoffe korrosion | Tafel | fixed in 0.9.25: electrode area and reference electrode in the methods text, area stored with the result; scan rate is no input (CP-9) |
| Werkstoffe korrosion | R_p, G102 rate, OCP, cyclic, PREN, coupons, CP, Pourbaix, series, overlay, identification | ok |
| Werkstoffe korrosion | CPT | area and hold potential not stated (CP-9) |
| Werkstoffe korrosion | Evans couple | electrode areas only as a key row (CP-9) |
| labechem | Levich, Randles–Ševčík, EIS i0/j0, CV | fixed in 0.9.24: c, A, n, T named in the text; the page does not repeat them next to the results (CP-9); no reference-electrode input outside OCP (CP-6) |
| Zugversuch | single run | ok |
| Zugversuch | series table | A0 only per run; L0, v and threshold missing (CP-9) |
| TGA | steps, onset, residue, kinetics, DSC | ok |
| TGA | multi-run comparison table | no heating-rate or atmosphere column (CP-9) |
| FTIR, Mikroskopie | report | ok; page beside the results n.c. |
| Mikroskopie | multi-image comparison | n.c. |

Left-out fit points change only the drawing, not text and values, in Elementrechner kinetics and Rechner fits (G-13,
CP-8).
