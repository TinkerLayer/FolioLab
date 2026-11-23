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
- [ ] Where else does this apply? Check all modules, the report editor, the import dialogs, the Values panel, the graph
      window and Datenaufbereitung.
- [ ] Can its result be used as the input of something else?
- [ ] Does it work the same in the module and in the report, and does Refresh keep it?
- [ ] What would an expert in this field expect that is still missing?
- [ ] Do its results have the basic verbs, and does it work in both directions?
- [ ] Do old saved files still open? Is it in German and English? Is it tested, and checked in the real app?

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
- Uncertainty values have groups but no equations, because the method varies per value. Table lookups and
  group-contribution estimates have no equation either.
- Diagramme excludes fit points by click only (no box or lasso), sets 3D views through angle fields (no drag), and its
  script editor has no syntax highlighting.
- The Elementrechner's results hold no data tables, so its curves cannot be drawn in Diagramme through "from another
  module". Its values can be used.
- Long lists are capped as single values: Mikroskopie and Werkstoffe items at 30, Werkstoffe search hits at 8 and ranking
  places at 20. The full lists stay in their tables and data files.
