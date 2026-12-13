# Development rules

These rules apply to every change from now on, in every module, the hub and the SDK. They exist because of two kinds of
failure:

- **Integration failure.** The modules calculated useful values for their graphs, such as the average drop between load
  peaks, but those values could not be reached from the module or sent to a report on their own. The app knew the
  number and the user could not use it.
- **Scope failure.** The calculator had a dedicated matrix interface, but no way to store a determinant or get an inverse.
  Those are obvious, essential abilities, and they were missing because nobody had asked for them by name.

A feature that breaks one of these rules is not finished.

## 1. Integration: one system, not nine tools

1. **Everything calculated is reachable.** If the app calculates, shows or draws a number, it is a value with a key,
   label, unit, group and, where one exists, an equation. It can be read in the module and sent on its own to a report.
   This includes numbers that appear only in a legend, a tooltip, a table or an intermediate step.
2. **One capability, one implementation.** Anything useful in more than one place lives in the SDK or the hub and is used
   by all. Never copy a helper. When a feature is added to one module, check every other module: add it there too, or
   record why it does not apply.
3. **Module and report are equal.** What can be seen, chosen or changed in the report can be seen, chosen or changed in
   the module, and the other way round.
4. **Every output can be an input.** Values, tables, curves, fits and matrices that one module produces can be used by
   the others through the shared channels (values, datasets, shares). There is no data only one module can read.
5. **Live by default.** A use is a link, not a copy. Changes flow through to every use. If a link cannot be followed, the
   last result stays and is visibly marked.
6. **One object, one identity.** A value, figure, dataset or source has one key and one home. Using it again references
   it, so repeated use never grows the library.
7. **Results explain themselves.** Equation, source, method and provenance travel with a result and cover exactly what it
   shows. Unchecked values stay marked.
8. **The same action looks the same everywhere.** Same word, same control, same place, in German and English.
9. **Saved work keeps working.** Older projects, reports, workspaces and bundles open and refresh. A number in a report
   changes only for a proven bug, and the changelog says which.
10. **A shared file is data.** Opening someone's file never runs code, whatever it contains.
11. **Result disclosure.** Every calculated number the user can see, in every module, tells how it was obtained. This is
    one of the program's universal constants:
    - Hovering over or clicking the number opens a small floating window with the equation.
    - The window shows the general formula by default and can be switched to the formula with the individual values.
    - Opened by hovering, it disappears when the cursor moves away.
    - Opened by clicking, it stays, superimposed over everything else. It moves nothing on the page, does not scroll with
      the page, and stays where it appeared until it is closed.
    - A number that is not calculated (a measurement, an input, a literature value) says what it is instead of showing a
      made-up equation. A new number is not finished until it has its disclosure.

## 2. Completeness: build the whole tool

1. **The request is the minimum.** A request names an example of a need. Build what a serious user of that field expects
   from the tool, whether or not it was named.
2. **Take inventory first.** Before building a capability, list what its field considers standard, from textbooks,
   standards and established software. Sort it into must have, should have and later. All must-haves ship in the first
   version.
3. **Every result gets the basic verbs.** It can be seen, named, stored, reused in the next calculation, compared, exported
   and inserted into a report. A matrix determinant that cannot be stored fails this rule.
4. **Build both directions.** Import and export, add and remove, apply and undo, forward and inverse.
5. **Handle the unhappy cases.** Empty input, a single point, missing values, wrong units, singular or impossible cases
   get a correct result or a clear message, never a crash or a silent wrong number.
6. **No dead ends for experts.** The guided path is for speed. A specialist can always reach the raw setting, the exact
   number and the underlying data.
7. **Name what is left out.** A deliberate omission is listed under "Known gaps" below and told to the user. Nothing is
   left out silently.

## 3. Before a feature is done

- [ ] What does it calculate, and is every number reachable as a value?
- [ ] Does every number it shows open its result disclosure, with the general formula and the individual values?
- [ ] Where else does this apply? Check all modules, the report editor, the import dialogs, the Values panel, the graph
      window and Datenaufbereitung.
- [ ] Can its result be used as the input of something else?
- [ ] Does it work the same in the module and in the report, and does Refresh keep it?
- [ ] What would an expert in this field expect that is still missing?
- [ ] Do its results have the basic verbs, and does it work in both directions?
- [ ] Do old saved files still open? Is it in German and English? Is it tested, and checked in the real app?
- [ ] Integration check (docs/INTEGRATION.md, section 3): compared against every other module, what it takes and gives
      is updated there, and every match, offer or missing piece is fixed or written down as an IN ticket.
- [ ] Completeness check (docs/COMPLETENESS.md, section 2): every checklist item of the feature's classes (graph,
      calculation, import, report section) is met; it can do whatever its siblings in other modules can; a correction
      that fits more than one feature is added to the checklists as an addendum; every miss is fixed or a CP ticket.

`sdk/python/tests/test_rules.py` checks the parts a machine can check, so a new module cannot silently skip the shared
connections. A rule that a test cannot check still applies.

## 4. Known gaps

Open items against these rules. Close them when working in that area, and remove them here when they are closed.

- Left-out fit points change the figure in most modules, but not the module's key values and tables (Zugversuch's peak
  table is the exception).
- Some plots have no matching report figure and cannot be customised: FTIR overlays, TGA kinetics, the Mikroskopie
  threshold view and the Werkstoffe laminate view.
- Not yet values: literature values in Zugversuch comparison tables, phase boundaries, FTIR group verdicts and scores.
- Also not yet values: Rechner statistics of thinned datasets, non-converged fits and non-numeric console results. The
  Elementrechner gives summaries of titration, simulation and speciation curves, not every point.
- Uncertainty values have groups but no equations, because the method varies per value. Table lookups have no equation
  either. Increment estimates (Elementrechner log P, log S, TPSA) show the general sum, not their terms, because
  OpenChemLib computes them in the browser.
- Result disclosure:
  - Numbers in toasts and in pages opened without the hub have no window.
  - Some values show only the result in the "Values" view, for example a mean over many points or a group-contribution sum.
  - The R² of a Zugversuch chart legend comes from the fit drawn in that figure, not from a stored value. Its window
    names the drawn peaks and the sums, without the single points.
  - The window that names two or more candidates is covered by tests but has not been seen in a real page, because no
    module currently shows such a pair.
- Diagramme excludes fit points by click only (no box or lasso), sets 3D views through angle fields (no drag), and its
  script editor has no syntax highlighting.
- The Elementrechner's results hold no data tables apart from imported titration series (runs and measurements), so
  its calculated curves cannot be drawn in Diagramme through "from another module". Its values can be used.
- Live customised graphs: a 3D Werkstoffe view does not pass its rotation to a customised figure. The customised Weibull
  figure (ln σ) zooms by itself without the native σ plot following. Datenaufbereitung shows the native plot while an
  unsaved draft differs from the customised figure. The Zugversuch `wahr` tab has no figure to customise.
- Titration of an unknown: mixtures of unknowns are not resolved. The turning point of a series is refined only when
  there is a single automatically found one.
- Speciation with several metals: no coupled redox reactions (e.g. Cu²⁺ reduced by iodide), no rate of precipitation, no
  co-precipitation, no complexes with two different ligands. The ionic strength is an input, not calculated from the
  solution, and constants are converted only up to 0.5 mol/L.
- Content determination: the end-point error, losses by solubility, co-precipitation and incomplete reactions are not
  calculated; the limit for the scatter (2 %) is a setting, not a standard; the ± of an instrument counts as common to all runs; the tabulated Dixon values are not checked against the
  publication.
- Titration runs: the turning point of a measurement against a calculated curve is the steepest point of its own curve, without the
  refinement the unknown-sample evaluation applies. Calculated comparison curves are drawn in the figure but, like the
  main calculated curve, are not module data tables (the report has them as the data item `titration-daten` since
  0.9.21).
- Lewis structures (molecule designer): the drawn resonance structure is counted, others are not searched for; no molecular
  geometry (VSEPR); d and f electrons at metals are named as not drawn. The names of the listed ions were not compared entry
  by entry with the Red Book.
- Long lists are capped as single values: Mikroskopie and Werkstoffe items at 30, Werkstoffe search hits at 8 and ranking
  places at 20. The full lists stay in their tables and data files.
