# Analysis modules

How modules work today. The planned move to projects, environments, Shareboxes and provenance is in
`docs/ARCHITECTURE.md`; new module code should already follow its §3 rules.

An analysis module is a small local web app that evaluates one kind of measurement, for example
tensile tests (`modules/zugversuch`) or FTIR spectra (`modules/ftir`). Folio Lab starts it on demand,
shows it at `/m/<id>/`, and stores its results in report projects. The report editor then inserts figures, tables,
values, data plots, references and text from those results.

```
 browser ── /            hub (Node, server/index.js) ── projects/<id>/files/lab/<slug>/...
         ── /m/<id>/...  ─ proxy ─▶ module (Python, own port on 127.0.0.1)
         ── /lab/sdk.js  "send to report" dialog for module pages
```

## 1. Add a module

Create `modules/<id>/module.json`:

```json
{
  "id": "ftir",
  "name": "FTIR",
  "name_en": "FTIR",
  "description": "German description (shown in the module's own language)",
  "description_en": "English description for the home page",
  "icon": "layers",
  "color": "#007b83",
  "status": "ready",
  "order": 20,
  "accepts": [".spa", ".csv"],
  "runtime": {
    "type": "python",
    "args": ["-m", "ftir.server", "--port", "{port}", "--out", "{outputs}"],
    "health": "/api/meta"
  },
  "bundle": { "build": "/api/bundle", "rebuild": "/api/bundle/rebuild" }
}
```

| Field | Meaning |
|---|---|
| `id` | Folder name, lowercase letters, digits and `-`. Becomes the URL `/m/<id>/`. |
| `status` | `ready`, or `planned` to show a "Planned" card without starting anything. |
| `icon` | An icon name from `public/js/ui.js` (`chart`, `layers`, `data`, `flask`, ...). Used when `icon_svg` is missing. |
| `icon_svg` | Optional: the inner markup of a 24×24 stroke icon, the same as the `class="brand"` SVG in the page header, so the hub card and the module show one picture. Only `path`, `circle`, `rect`, `line`, `polyline`, `polygon`, `ellipse`, `g` and plain geometry attributes are drawn; anything else falls back to `icon`. `sdk/python/tests/test_icons.py` checks that it matches the page. |
| `runtime.type` | `python` (the hub finds Python 3.10+) or `command` with `runtime.command`. |
| `runtime.args` | `{port}` is a free port the module must listen on (127.0.0.1 only), `{outputs}` is `outputs/<id>/` for files the module writes, `{module}` is the module folder. |
| `runtime.health` | A GET path that answers once the module is ready. The hub waits up to 45 s. |
| `bundle.rebuild` | Endpoint the hub calls for **Refresh** (default `/api/bundle/rebuild`). |

Put the Python packages in `modules/<id>/requirements.txt`; `setup.ps1` installs them. The module folder and
`sdk/python` are on `PYTHONPATH`, so `import labbundle` works. Environment: `FOLIO_LAB=1`, `PYTHONIOENCODING=utf-8`.
Output of the module process appears in the Folio Lab console window prefixed with `[<id>]`.

Rules for the module's web page:

- Use **relative** URLs (`fetch("api/x")`, not `"/api/x"`), because the page lives under `/m/<id>/`.
- Load the SDK with `<script src="/lab/sdk.js"></script>`. It is only there when the page runs inside Folio Lab,
  so show the "send to report" button only if `window.Lab` exists. The module keeps working on its own.
- Reject POSTs whose `Origin` header is not localhost (the hub checks too; `labserve.ModuleHandler` does it for you).
- Build the server on `labserve`, the files on `labfs` and the page on `labcore.js`, `labdialog.js` and the other shared
  scripts (section 8) instead of copying their helpers.

## 2. Send results to a report

In the module page:

```js
Lab.sendToReport({
  module: "ftir",
  title: "FTIR sample A",
  scopes: [{ id: "sel", label: "Selected spectrum" }, { id: "all", label: "All spectra (overlay)" }],
  include: [{ id: "figures", label: "Figures" }, { id: "tables", label: "Peak table" }],
  build: ({ scope, lang, include, title }) =>
    fetch("api/bundle", { method: "POST", body: JSON.stringify({ scope, lang, include, title }) }).then(r => r.json()),
});
```

The dialog lets the user pick or create a report (template **Lab report**), the language (`de`/`en`) and the content,
calls `build()` and stores the returned bundle. If a result with the same name exists, the user chooses *Replace*
or *Keep both*. `include` is a map `{id: true|false}` of the switches you offered.

`title` (and the `title` of a scope) is the default result title. Give it as a text, as `{de: "…", en: "…"}` or as a
function of the language, `(lang) => "…"`: the title field follows the scope and the language chosen in the dialog
until the user types in it, and `build()` receives the title that stands in the field. A plain text is shown as it is in
both languages. The language select follows the chosen report (an English template or an English spell-check language
selects English).

### Import from any environment

The editor's **Import from Folio** dialog lists the environments of every module and imports single pieces of their
reports. For that a module must be able to build the report of a stored environment without switching to it:

- **Page:** pass `report: () => body` to `LabEnv.create({...})`, where `body` is exactly what *Send to report* would
  POST to `api/bundle` now (sections/scope, `lang`, `include`, `title`), or `null` if there is nothing to report. It is
  saved with the environment as `client.report`; errors in it never block saving.
- **Server:** set `ModuleEnvs.env_bundle = fn(stored, report, lang) -> bundle`. `stored` has the same shape as
  `stored()`, but for the requested environment; build the bundle from those files and the request, as the
  stateless rebuild (`/api/bundle/rebuild`) does. Optionally set `env_default_report = fn(stored, client, eid)` to
  derive a request for environments saved before `client.report` existed (Zugversuch, Rechner and
  Datenaufbereitung do). The SDK serves
  `POST /api/env/bundle {env, lang}` and adds `origin` (module, project, environment, name, modified). Raise
  `EnvError` (or `ValueError`/`KeyError`) with a German message when nothing can be built; the dialog shows it.
- **Hub:** `GET /api/folio/modules`, `GET /api/folio/env?module&env&lang&target` (pieces: figures with PNG preview,
  tables, text, data, every `\labval` value; references; methods text; cached by content hash), `GET /api/folio/file`
  (previews). `POST /api/projects/:id/import` with `{source: {type: "env", stage}, keys, mode, methods}` saves the
  chosen pieces as a result of the real module with `pick` and `link: {type: "env", …}`; the link is "changed" when
  the hash of the environment's files and report request differs.

## 3. The bundle (`folio-lab-bundle/1`)

Build it in Python with `sdk/python/labbundle.py`:

```python
from labbundle import Bundle, booktabs, num, tex_escape

b = Bundle(module="ftir", module_name="FTIR", title=title, lang=lang, slug=request.get("slug"))
b.add_figure(fig, "spectrum", caption="Absorbance spectrum of sample A.")            # matplotlib figure
b.add_figure(fig2, "search", caption="Best library hits.", cites=["openspecy2025"])  # caption gets ~\cite{...}
b.add_table("peaks", booktabs(["Peak", r"$\tilde\nu$ [cm$^{-1}$]"], rows, escape_header=False),
            caption="Assigned peaks.")
b.add_values([("Amax", "Maximum absorbance", num(0.82, 2, lang), "0.82")])          # \labval{slug}{Amax}
b.add_data_csv("spectrum", ["wn_cm1", "A"], rows, "Spectrum of sample A",
               labels={"wn_cm1": r"Wavenumber [cm$^{-1}$]", "A": "Absorbance"}, plot={"x": "wn_cm1", "y": "A"})
b.add_citation("example-std", "misc", title="Standard used: ...", year="2021")
b.add_text("methods", r"Spectra were recorded ... \cite{example-std}.", title="Methods")
b.set_source(request, {"sampleA.spa": raw_bytes})                                   # enables Refresh
return b.to_dict()
```

JSON shape (all `files` are base64):

```json
{
  "format": "folio-lab-bundle/1", "module": "ftir", "module_name": "FTIR",
  "title": "FTIR sample A", "slug": "ftir-sample-a", "lang": "en", "summary": "one line for the list",
  "items": [
    {"kind": "figure",   "id": "spectrum", "file": "fig/spectrum.pdf", "preview": "fig/spectrum.png", "caption": "...", "label": "fig:ftir-sample-a-spectrum", "width": "0.9"},
    {"kind": "table",    "id": "peaks", "file": "peaks.tex", "caption": "...", "label": "tab:ftir-sample-a-peaks", "notes": ""},
    {"kind": "values",   "file": "values.tex", "values": [{"key": "Amax", "label": "...", "latex": "0.82", "text": "0.82"}]},
    {"kind": "data",     "id": "spectrum", "file": "data/spectrum.csv", "columns": ["wn_cm1", "A"], "labels": {}, "plot": {}, "description": "...", "rows": 1800},
    {"kind": "citation", "key": "example-std", "title": "..."},
    {"kind": "text",     "id": "methods", "file": "text-methods.tex", "title": "Methods"}
  ],
  "files": {"fig/spectrum.pdf": "...", "values.tex": "...", "refs.bib": "..."},
  "source": {"request": {"...": "whatever the module needs to rebuild"}, "files": {"sampleA.spa": "..."}}
}
```

Conventions:

- `caption`, `label` (`fig:`/`tab:` + slug + id), value `latex`, table and text files are **LaTeX source**. Escape
  plain text with `tex_escape()`; `num()` writes numbers with the decimal mark of the language and a thin space before the unit.
- Figures: vector PDF for LaTeX plus a PNG preview for the editor (`add_figure` does both, when `to_dict()` runs).
  `add_figure` also takes a function without arguments that returns the figure; it is called only when the figure
  is written, so the editing window's preview of one figure does not draw the others (Zugversuch does this).
- CSV: point decimals, comma separator, header row (what pgfplots expects). Text columns last, without a label.
  `plot` may carry `"style": "marks"` for scatter data (e.g. one row per particle); the editor's **Plot** then
  draws points instead of a line.
- Value keys: letters, digits and `-`. Citation keys: unique per source (prefix them, e.g. `data-<slug>`).
- **Sources travel with the figure.** A figure or table that shows third-party data (reference spectra, material
  values, standards) passes their keys as `cites=[...]` to `add_figure`/`add_table`. The SDK appends `~\cite{...}` to
  the caption and records `"cites"` on the item, so inserting only that figure or table still puts its sources in the
  bibliography (the editor wires up `lab/references.bib` when a caption cites). The editor shows "cites n sources
  automatically" next to such items. Label the plotted references in the figure itself as well (names, or numbers
  with a key), so the picture can be read without the caption.
- `source.request` must be enough to rebuild the same bundle; the hub adds the stored `slug` to it.
  Rebuild endpoint body: `{"source": {"request": {...}, "files": {name: base64}}, "lang"?: "de"|"en"}`.
  Pass the request on to `set_source` as received (extra keys included): the hub adds `styles`,
  `describe_figures` and `preview` to it for styled figures (below).
- **Methods text in steps.** Write the methods text with
  `b.add_methods(paragraphs, title, id="methodik", sep="\n\n", eq=equations_tex)` instead of `add_text`. The full text
  is still `text-<id>.tex`; in addition every sentence becomes a step (`methods/<step>.tex`, listed on the item as
  `steps: [{id, title, short, own_short, par, file, eq?}]`). *Short* is three sentences at most: the first sentence
  (what was measured), the first later sentence that names a standard (ISO, DIN, EN, ASTM, VDI or a cited standard) and
  the software sentence. A module can choose its own short steps by passing steps as dicts `{id, title, text,
  short: True}` (`own_short`); those are cut to three. The software sentence ("The analysis used Folio Lab, <module> module, version
  <x>", cited as `folio-lab-<module>`, name and version from `module.json`) is added as the last step unless the text
  already names Folio Lab; pass `software=False` to leave it out. The equations block is one step with `eq: true`. Sentences are not split inside `$…$`, inside braces,
  after common abbreviations or after single letters. The import dialog and the Lab dialog offer Short / Full / own
  ticks; the hub sets the chosen steps as running text in `text-<id>-auswahl.tex` and records it on the item
  (`shown_file`, `shown_steps`). Same paragraph: joined with a space; otherwise a blank line.
- **Pieces cite and describe only what they show.** Declare per figure what it is made of, so that a reduced piece
  brings neither sources nor methods sentences for anything it does not show:
  - `add_figure(fig, id, "Curve{parts}.", cites=[always], steps=[always], parts=[...], parts_lead="with")`. A part is
    `{id, label, cites, steps, caption, note, list, match}`: `caption` is an inline fragment set at `{parts}`, `note` a
    sentence after the caption, parts with the same `list` share one sentence ("<list> A, B and C."). Mark its artists
    with `labstyle.mark(artists, part_id)` or give `match` globs over element keys.
  - A part is off when the style spec says `"parts": {id: {"hidden": true}}` or when all its artists are hidden in
    Customise. The SDK then rebuilds caption and `cites` from the visible parts; `caption_full` keeps the whole caption.
  - `add_table(..., steps=[...])`, `add_values(values, needs={key: [steps]})`, `add_text(..., steps=[...])` name the
    steps those pieces need. For tables and values added by a helper use `mark = b.added_mark()` and
    `b.needs_since(mark, steps)`.
  - Sentence ids stay running (`s1`, `s2`, ...), so saved picks and edits survive. Name the evaluation step with a dict
    step `{"of": name, "text": sentence}` or with `step_tag("name")` inside a plain string (runs until the next mark;
    `step_tag("")` = no step). Add new steps at the end.
  - `add_methods(..., brief=b.brief_from(text))` gives the one-sentence text (measurement, standard, software) used
    under *Short* when no shown piece needs an evaluation step. It is stored as step `kurz` and is not in the full text.
  - The hub (`stepScope` in `server/lab.js`) keeps a step when a shown piece, part or value names it, or when no piece
    names it. An undeclared figure, table or text counts as needing everything, so old bundles behave as before. A
    live variant stands in for its piece, and the text follows when a variant is saved or removed. Edited sentences
    stay stored, also while their step is not shown.
  - At compile time `server/methodsdedupe.js` replaces steps an earlier result already printed with a back-reference.
    It compares resolved `\labval` values and bibliography entries, and writes only to the build folder and the portable
    export. Keep each step a complete sentence, so that it can stand or go on its own.
- **Figure styles.** `add_figure` keeps the matplotlib figure until `to_dict()`. When `source.request.styles` is
  `{figure id: spec}` (or `b.styles` is set), the SDK applies the spec with `sdk/python/labstyle.py` and redraws that
  figure's PDF and PNG; the item gets `style` (the spec used, preset values filled in). With
  `source.request.describe_figures` every figure gets `describe` (size, axes with labels, limits and scales, the named
  series with colours, title) as the module drew it, plus `describe.now` (size after the style). Spec keys: `preset`
  (journal column widths and fonts, see `labstyle.PRESETS`), `width_mm`, `aspect`, `font`, `font_size`, `line_width`,
  `palette` (name or colour list), `series {legend label: {color, lw, ls, hidden, label}}`, `legend {show, loc,
  frame}`, `title`, `axes [{xlabel, ylabel, xlim, ylim, xscale, yscale, grid, xticks, yticks}]`,
  `elements {key: {hidden, color, lw, ls, alpha, size, bold, text, label}}` for any drawn line, marker, area, bar or
  text, `groups {kind: {...}}` for every element of a kind at once (`axis_labels`, `tick_labels`, `series_names`,
  `annotations`, `lines`, `markers`, `areas`; the props each takes are in `labstyle.GROUPS`; an element's own entry
  wins, `hidden: false` shows it although its kind is hidden), `colors {background, plot, axes, ticks, grid, text}` and
  `crop [left, top, right, bottom]` (share of the figure cut off). `font` is serif, sans, cm (Computer Modern) or any
  font installed where the module runs (missing ones fall back with a note). Element keys come from
  `describe.elements` (each with its `group` and, for texts and named elements, the full `raw` text):
  `<axes>.<kind><n>` in drawing order, or `<axes>.<kind>:<legend label>` for named elements (numbers in the label
  become `#`, so they survive new data); `f.text<n>` for figure texts. `describe.groups` counts the elements per kind.
  `describe.now` adds the axes boxes in the saved image, so the editor can turn a box dragged on the preview into axis
  limits. Values are checked and clipped; unknown keys are ignored. A module needs nothing beyond `add_figure` and
  passing the request on.
- **Preview of the editing window.** With `source.request.preview = {item, svg}` the SDK draws only figure `item`, no
  PDF: an SVG with texts kept as text and element ids (`describe.now.gids`, element key → SVG ids, `@xlabel<i>` and
  `@ylabel<i>` for axis labels), or a PNG when `svg` is false. The window changes colours, visibility, widths, line
  styles, sizes and plain texts in that SVG at once and asks the module for the exact drawing after a short pause; the
  hub keeps the last 40 previews in memory, so going back to an earlier state costs nothing.

### Values with a group and an equation

```python
b.add_value("mean_drop", "Mittlerer Abfall", 17.89, 1, "%", group="Lastspitzen")     # False if there is no finite number
b.describe_values({"mean_drop": {"sym": r"\bar{\Delta}", "eq": r"\bar{\Delta} = \frac{1}{n}\sum_i \Delta_i",
                                 "eqn": r"\bar{\Delta} = \frac{89.4}{5}"}})
```

- `add_value(key, label, value, nd=1, unit="", needs=None, **info)` prints the number for the report's language and keeps
  the exact number. `describe_values({key: info})` adds `group`, `sym`, `unit`, `eq`, `eqn`, `num` to values made by any
  helper; keys that do not exist are skipped.
- `eq` and `eqn` (with numbers) are LaTeX math without `$`, on one line, with balanced braces and an escaped `%`.
  Anything else is left out with a warning.
- An equation is a value of its own, `\labval{slug}{<key>-eq}` and `<key>-eqn`, so it is live, and it follows rename, fork,
  delete and import. It is not listed in the `values` array, and a real value with that key is never overwritten.
- `num` and `unit` are read from the printed text when not given, or from the LaTeX when a value has no text. A value that
  is not a single number (`3.2 ± 0.1 N`) has no `num`, and it cannot be used in a calculation.
- **Values window:** a page with `id="labBtn"` gets a Values button from `/lab/sdk.js`, which calls
  `Lab.openValues(opts)` with the same `opts` as `Lab.sendToReport`. A page without that button calls `Lab.openValues`
  itself. It builds the whole bundle, so every value in it is reachable from the module, and it reuses an unchanged result
  in the report instead of adding a second one.
- **Calculated values** live in one ordinary result (`module: "derived"`, default slug `berechnete-werte`, definitions in
  `derived.json`). `server/labvalues.js` recalculates them at every rebuild of the references. Operations: `drop`, `change`,
  `diff`, `ratio`, `sum`, `mean`. A value can use only values made before it.

### Result disclosure

Every calculated number on a page opens a floating window with its equation (`docs/RULES.md`, rule 11). `/lab/sdk.js`
starts it on every module page, and `public/lab/disclose.mjs` holds the window and the matching. A page does not wrap its
numbers: the number under the cursor is matched to the module's values by number, unit and the words around it.

- **What a value needs:** `eq` and `eqn`. A value that is not calculated gets `kind`: `measured`, `input`, `literature`,
  `count` or `script` (the result of an approved user script). `labbundle.disclosure_gaps(values)` lists what is missing, and each module's `tests/test_disclosure.py` asserts
  that it is empty.
- **When a number has no safe match, nothing opens.** A wrong equation is worse than none. Short numbers need a name
  nearby. A distinctive number with a unit that fits up to five values opens a window that names them, and the user picks.
- **A page can be exact** with attributes on the element:

  | Attribute | Meaning |
  |---|---|
  | `data-lab-key` | This element shows that value |
  | `data-lab-eq`, `data-lab-eqn` | Its equation, general and with numbers (LaTeX) |
  | `data-lab-label` | What it is |
  | `data-lab-kind` | `measured`, `input`, `literature` or `count` |
  | `data-lab-unit` | Unit of a form field that shows a calculated value |
  | `data-lab-plain` | Nothing in here is a result |

- **Form fields** take part only with one of these attributes. A click into an editable field stays a click for typing.
  A number on a button opens on hover; the click stays the button's.
- **Text, not results:** worked solutions ("Rechenweg"), source lists, server notes on conditions and limits, help texts
  and names carry `data-lab-plain`. A bound element inside such a container still counts. Labels, headings and table
  headers are never read. The engine also leaves alone dates, clock times, formula indices (H2O), locants of chemical names
  (2,4-Dinitrophenol), designations (Fm-3m, Ti-6Al-4V), Miller indices ((1 1 1)), standard numbers (EN 1011-2) and the year
  of a citation (Andrews 1965).
- **Graphs:** labels of a customised figure come from `labstyle.value_texts`. When a module draws a label whose value is
  not in its catalogue, or two values could print the same text, it names the value with
  `labstyle.explain(ax, text, key=… | eq=…, eqn=…, label=…, kind=…)`. A multi-line label becomes one box per line. A page's own canvas registers its labels
  with `Lab.addResultSpots(fn)`, where `fn` returns `[{l, t, r, b, text, key?, eq?, eqn?, kind?, label?, words?}]` in
  client coordinates.
- **Checking a page:** `await Lab.disclosure.audit()` in the browser console lists every visible number without an
  explanation.

### Composed figures

A figure can declare everything it is able to show. The report's Customise window then lists it as checkboxes, so a
user builds the view they need, and can put a second figure of the same result beside or below it.

```python
def draw(show=None, options=None):              # show: set of part ids that are on; options: {id: value}
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ...
    return fig

b.add_figure(draw, "curve", "Force over {opt:x}{?phases| by phase}{parts}.",
             parts=[{"id": "phases", "label": "Phases in colour", "group": "Curve"},
                    {"id": "peaks", "label": "Load peaks", "group": "Peaks", "caption": "the load peaks", "steps": ["peaks"]},
                    {"id": "peaks.nr", "label": "Numbers", "group": "Peaks", "parent": "peaks"},
                    {"id": "mean", "label": "Mean drop", "group": "Key figures", "off": True, "hint": "Shown in the legend"}],
             options=[{"id": "x", "label": "x axis", "default": "t", "choices": [["t", "time"], ["e", "strain"]]}],
             presets=[{"id": "plain", "label": "Curve only", "on": ["phases"]}],
             spread=True, name="Force curve")
b.add_panel(draw_values, "per-peak", "Value per peak", "{opt:v} per load peak{parts}.", parts=[...], options=[...])
```

- **Pass a function, not a drawn figure.** Only a function can be redrawn with other choices and joined to a second
  panel as vector graphics. A figure handed over already drawn joins a combination as a 300 dpi image.
- **Part fields:** `off` (available, not drawn until chosen), `group` (heading), `parent` (needs that part, listed under
  it), `hint` (one line). `caption`, `cites`, `steps` work as for every part: what is off leaves the caption, the
  sources and the methods text.
- **Caption words:** `{parts}` lists the shown parts, `{?id|words}` keeps the words only while that part is on,
  `{opt:id}` is the chosen option's label (`"words": {value: form}` gives another form inside a compound word).
- **Option fields:** `note` keeps an option with a single choice and shows it greyed with that reason. `scale`
  (`{value: factor}`) marks a unit: the window multiplies a y range typed by hand, so it stays on the same part of the
  curve. `remember` makes the option a preference: the window starts new variants with the user's last choice.
- **Leaving points out of a fit:** `labcompose.points_option(points, label, text, min_left=3, of="")` is an option whose
  value is a comma list of left-out point names. Refit from the points that stay, draw the others hollow, and set
  `ax._lab_points = {"option": id, "points": [(name, x, y), ...]}` after the last change to the y scale (a list of such
  dicts for several fits in one plot). The window then makes the points clickable. `{opt:id}` in the caption becomes
  `text` with `{list}`, or nothing while all points are in. It applies to this figure: tables and key values keep the
  module's own fit unless the module says otherwise.
- **Legend below the plot:** `legend.loc = "below"` (or a legend dropped there, `legend.at = {"<axes>": "below"}`) keeps
  the plot's size. `labstyle.legends_below` wraps the legend to the panel width, and the saved region grows.
- **Renaming a value key:** `add_value_alias(old, key, warning="")` keeps the old key working in existing reports without
  listing it. A warning appears in the LaTeX log wherever the text uses the old key.
- **`add_panel`** adds a drawing that is not a figure of its own and can only be chosen as the second panel.
- **`spread=True`** moves overlapping number labels off each other, their points, the lines and the legend.
- **Keep saved work valid.** With nothing chosen, a figure must look as it did. A new layer that may be off is added to
  the axes only while on and marked with `labstyle.layer(artists, part)`, so it keeps its style key whatever else is
  drawn. Artists that existed before keep their order.
- **Show only what was computed.** A part draws a value the module already has; a value that is missing for this
  measurement means no part, not an empty one.

The user's choice is stored in the style spec (`parts`, `options`, `spread`, `legend.at`, `legend.ncol`, `combine`), so
variants, Refresh and bundles carry it. `sdk/python/labcompose.py` holds the mechanism.

**In the module.** A module with `bundle.rebuild` gets the same window on its own page without extra code. `/lab/sdk.js`
adds "Customise graphs" beside `#labBtn` and in the send dialog (`Lab.openFigures(opts)` opens it from code). The window
lists the figures of `build()`. Previews go through `POST /api/modules/<id>/figure {source, item, style}`, and on sending
`POST /api/modules/<id>/restyle {source, styles}` redraws them, so the report figure and its `source.request.styles`
carry the choice. Choices are kept in the browser per module, scope and source files (without files, the default title).

**In the module's own plot.** `Lab.figureView({host, report, figure, state, scope, live, refs})` lays the customised
figure over a plot and adds a Default | Customised switch, "+ Reference", Customise and Reset. The customised figure stays
a working surface: zoom, pan, readout and selection go on working on it.

- `live`: the adapter that keeps it live. `el`, `toClient(x, y, ax)`, `view()`, `rect()`, and optionally `setView(v)`,
  `auto()`, `axis`, `units(ax)`, `link(a)`, `yfit`, `band()`, `mirror()`, `canvas()`, `sources()`, `keepDblclick()`,
  `localTool(e)`, `localWheel` and `marks()`. `link(a)` maps the figure's axes to the plot (figure value = plot value × k).
  It returns `null` when the figure shows another quantity, and the figure then zooms by itself.
- `refs`: `false` hides "+ Reference".
- `host`: the element around the plot.
- `report`: the page's function that calls `Lab.sendToReport`. It is called in capture mode, so nothing opens.
- `figure()`: the id of the report figure that shows the same as the plot right now, or `""`. Return `""` whenever the
  two differ (another overlay, a zoomed sub-view), and the plot stays native.
- `state()`: a small value that changes when the figure would change. Call `Lab.viewsChanged()` after a change.
- `scope()`: optional, the scope to draw.

`build()` then receives `view = {preview: {item, svg: false, dpi: 200}, styles?}`, which the module spreads last into its
`api/bundle` body, and must keep quiet (no toast, no busy state). Only the named figure is drawn, and the response holds
the source file names without their contents. A view exists only for a figure with a saved choice, so a module without
one makes no extra requests. `figureView` returns an object with `remove()` for plots in dialogs. A points option stores
`"<id>:of"` beside its value, so a choice made on one series is ignored on another (set `of` in `points_option`).

**Reference curves.** `sdk/python/laboverlay.py` holds them. A curve is plain data in the figure's style
(`"overlays": [...]`), so it travels into reports, Refresh and variants, and `labstyle.apply` draws it in the units of the
axis. A curve whose unit cannot be converted is not drawn. The curves of an environment are stored per figure in its
`overlays.json` and served by `POST /api/modules/<id>/overlay/{load,save,parse,datasets,dataset,factor}`. The caption names
and cites the curves that are on, and their data becomes a piece of the result. A curve that is off leaves no trace in
the report.

## 4. What the hub does with it

`POST /api/projects/<id>/lab[?mode=replace|new]` stores the bundle in the report project:

| Path in the project | Content |
|---|---|
| `lab/<slug>/` | the bundle files, `bundle.json` (manifest without base64) and `source/` (raw measurement files) |
| `lab/references.bib` | all bundles' `refs.bib`, de-duplicated by key (regenerated) |
| `lab/labdata.tex` | `\labset`/`\labval` and an `\input` of every bundle's `values.tex` (regenerated) |

Other endpoints: `GET /api/projects/<id>/lab` (list; each entry has `refs` = shares and index values it uses),
`POST .../lab/<slug>/refresh` (body `{lang?}`), `DELETE .../lab/<slug>[?section=1]`, `GET /api/modules`,
`POST /api/modules/<id>/start|stop`. All non-GET `/api` calls need the header `X-Folio: 1`.

Revisions and provenance: every replace or Refresh moves the previous revision to
`lab/<slug>/history/<n>/`; the manifest carries `result_id`, `revision`, `provenance` (Folio Lab version from `package.json`,
module ID and version from `module.json`, SHA-256 of every source file, action) and `issued`. Endpoints `.../lab/<slug>/revisions`, `compare`,
`restore`, `issue` and `GET .../lab/<slug>/history` (result info, source hashes, and for shared inputs and index values
the chain from the producing module's `/api/prov/report`; `chains_error` when that module cannot answer). The ZIP
export adds `lab/dependencies.json` (`folio-lab-dependencies/1`) and marks current revisions issued.

Suite: `GET /api/suite`, `POST /api/suite/projects`, `PATCH /api/suite/projects/<pid>` (e.g.
`{addReport}`) and `POST /api/suite/active` for projects;
`GET /api/suite/envs` returns the active environment per module for the start-page cards. Modules are started with
`FOLIO_SUITE_DIR` and read the same `projects/_suite/` folder.

The hub never edits the user's own `.tex` files. The editor's **Lab** button adds, the first time something is
inserted, `\input{lab/labdata}`, the needed packages (`graphicx`, `booktabs`, `pgfplots`) and the bibliography hookup
(`\addbibresource{lab/references.bib}` or `lab/references` in `\bibliography{...}`) to the main file.

**Refresh** recomputes a result from its stored source files with the current module version (or in the other
language). Figures, tables, `\labval` values and *linked* text (`\input{lab/<slug>/text-...}`) update; captions and
*editable* text that were pasted into the user's files stay as the user left them. **Insert results section** writes
`sections/<slug>.tex` once; that file belongs to the user afterwards.

**Choosing what is shown, and variants.** An import keeps the whole bundle in `lab/<slug>/`; the manifest field
`pick {items, values, methods}` says what was chosen, and pieces not chosen carry `hidden: true` (the Lab dialog lists
them under "Also in this result"). `POST .../lab/<slug>/pick` `{items?, values?, methods?}` changes the choice without
recomputing (`methods`: `{mode: full|short|custom|none, steps, eq, edits {step: {text, orig}}}`). An edited sentence
replaces the module's wording in every mode where that step is shown (the item gets `edited_steps`); when a later
Refresh changes the module's sentence (`orig` no longer matches), the item gets `edited_changed` and a warning, and the
user's wording is kept. A **variant** (fork) is a styled or edited copy of
one figure, table or text, stored as its own result:

- `POST .../lab/<slug>/preview` `{item, style}` returns `{png, describe, style, caption}`: the module redraws the
  figure; nothing is saved.
- `POST .../lab/<slug>/fork` `{item, style?, caption?, text?, table? {hide: [column index], digits}, mode:
  live|snapshot, title?, target?}` saves the variant (manifest field `fork {of, item, kind, mode, style, caption, text,
  table, created}`, own label `fig:`/`tab:` + its slug). With `target` (or when `<slug>` is itself a variant) it
  updates that variant in place as a new revision. Table variants hide columns and round numbers with decimals
  (integers stay); tables with `\multicolumn` or rules in the column layout cannot lose columns.
- `GET .../lab/<slug>/forks` lists the variants of a result. A **live** variant is rebuilt from its original's
  current source on every Refresh of the original; a **snapshot** keeps its own stored source and is refreshed only on
  its own. A figure can be restyled only if its result has a stored source (not for copies from other reports).
- A figure variant can carry `place {width: 0.1..1|"full", pos: htbp|h|t|b|p|H, align: center|left|right}` (where it
  sits in the document). The editor applies it to every float in the user's `.tex` files that shows that figure
  (`figure*` for full width); `lab/labdata.tex` loads `float` when a variant uses `H`.
- New figures are inserted with `[H]`, so they stay under their heading, and the editor adds `float` to the main file.
  Where that cannot work (beamer, `floatrow`, `memoir` without `float`, a main file without a preamble, `figure*`)
  they use `[htbp]`. Figures already in a document are never changed. Tables keep `[htbp]`.

**Removing a result as a unit.** `GET .../lab/<slug>/uses-info` returns what the editor needs to find the result in
the user's text: `labels`, `keys` (citation keys no other result and no own `.bib` file provides), `shared_keys`,
`values`, `numbers {label: {num, page}}` from the `.aux` files of the last compile, `section` and `variants`. The
editor (`public/js/editor/labuses.mjs`, `findUses`) lists every place: floats and `\input` lines of the result and its
results-section `\input` are removed, `\labval` values and references to its labels are frozen as
`\labstale[<slug>]{<printed text>}` (prints the text with a dagger; `??` if never compiled), and its citation keys are
dropped from `\cite` lists. `DELETE .../lab/<slug>?section=1` moves the result (and `sections/<slug>.tex`) into the
project's bin `lab-bin/<slug>-<time>/` and returns `{kept, undo}`. An issued result is also kept in `lab/_removed/`.
`POST .../lab-undo {undo}` brings it back. This route stays for API clients; the editor uses the import manager.

**Import manager** (`server/labmanager.js`, `server/labstrip.js`, `public/js/editor/manager.js`).
`GET .../lab-manager` lists results, pieces, variants, values, references, sizes and the kept copies in
`lab/_removed/`. `POST .../lab-manager/plan` and `.../delete` take `{targets: [{slug} | {slug, item, kind} | {slug,
value} | {slug, citation}]}`. A whole result takes its variants, a piece takes the variants of that piece, and a
result left with nothing to show goes as a whole. The plan changes nothing and gives the editor one `findUses` info per
result, limited by `only {paths, values}` for a single piece. With `removeOwn`, values and references leave the user's
sentences, except in math or a command argument, where they are frozen so the document still compiles.
What was deleted is stored as `deleted {items, values, citations}` in the manifest. `labstrip.applyDeleted` runs on the
folder, `history/<n>/` and the variants, and again in `lab.save`, so Refresh and Update cannot bring it back. Methods
sentences only the deleted pieces named go, a reference goes when nothing left cites it, and a deleted value takes the
sentence of the result's own text that prints it. One Undo snapshot (`lab-bin/del-<time>/`, outside `lab/`) stays until
the next deletion, for 14 days at most: `POST .../lab-manager/undo {undo}`. `DELETE .../lab-manager/kept/<name>` deletes
a kept copy. The Lab dialog, the file tree and the citation picker use this flow too.

**Import into a report** (no module involved): `GET /api/import/sources?target=<id>`,
`GET /api/import/pieces?type=report|zip|suite&project=|stage=`, `POST /api/import/stage?name=` (raw ZIP),
`POST /api/projects/<id>/import` `{source: {type, project|stage}, keys, mode: live|pin|copy}`,
`GET .../import/links`, `POST .../import/<slug>/update` and `.../import/<slug>/mode`. The hub writes an ordinary
bundle with module `import` (items figure/text/values/data/citation, `refs.bib`, `values.tex`, and `preamble.tex` for
the macros and packages the pieces need, which `lab/labdata.tex` inputs) and a manifest field `link`. A whole analysis
result is copied with its own module, so its Refresh still goes to that module. Refresh of an `import` bundle is the
same as Update. `GET /api/projects/<id>/zip?portable=1[&prefix=]` writes the portable LaTeX ZIP (see
`docs/methods/provenance.md`, section 6).

**Export from the modules** (overview → *Exportieren*, page `/export`, `server/exporter.js`): the same module →
environment → pieces list as the import (`GET /api/folio/modules`, `GET /api/folio/env`), across any number of
environments. `POST /api/export/zip` `{lang, envs: [{module, env, keys: null | ['item:<id>', 'value:<key>'], raw}]}`
returns one ZIP: per environment `<module>/<environment>/` with figures (PDF, PNG, SVG if written), tables (`.tex` and a
CSV read from the tabular), data sets (CSV), values (CSV with equation, unit and sources; JSON; `values.tex`), texts
(`.tex` and plain text with the values filled in), the measurement files from the environment's `raw/` store (only
those the page still uses; `raw: false` leaves them out), the whole `refs.bib`, `bundle.json` (manifest without file
contents, with the module's request and version) and `INHALT.md`/`CONTENTS.md`; at the top `LIESMICH.md`/`README.md`,
all sources once (`quellen/literatur.bib`, `quellen.md` with where each is used) and `manifest.json`
(`folio-lab-export/1`: every file with size, SHA-256 and origin). `keys: null` exports everything the environment has
when the ZIP is built. Limits: 60 environments, 1.5 GB. Tests: `node tools/test_export.js`.

## 5. Own references, own equations, sources

Every module that compares a measurement with reference data lets the user add references that are not bundled, and
every module with measured values lets the user add equations. FTIR, Zugversuch and TGA follow the same conventions;
a new module should too.

**Source record (`sdk/python/labcite.py`).** A source is a dict, never a free-text string:
`{type, authors, title, container, year, volume, issue, pages, doi, url, accessed, note, licence}` with `type` one of
`article`, `book`, `chapter`, `standard`, `datasheet`, `web`, `thesis`, `report`, `dataset`, `misc`.

```python
import labcite
labcite.errors(rec)                      # [] = ok; title, DOI or URL required, DOI/URL/date syntax checked
rec = labcite.clean(rec)                 # trims, normalises the DOI, drops unknown fields
key = labcite.to_bib(b, "ref-" + slug, rec)   # adds @article/@book/@manual/@online/... to the bundle, returns the key
labcite.short(rec)                       # "Müller u. a. 2021" for figure labels
labcite.text(rec)                        # full reference as one line (export files, tooltips)
labcite.from_legacy("Some free text")    # wraps old string sources so existing data keeps working
```

**Source form in the page (`sdk/web/labref.js`).** Serve it from the module at the relative path `labref.js`
(`labcite.web_asset("labref.js")`) and load it with `<script src="labref.js">`, so it works standalone and under
`/m/<id>/`. `LabRef.form(rec)` returns the HTML for the module's own dialog (type, authors, title, journal/publisher,
year, pages, DOI/URL, note, and "BibTeX einfügen", which fills the fields from a pasted entry); `LabRef.read(root)`
reads it back, `LabRef.errors(rec)` validates it. Check on the server again before saving.

**Persistence (`sdk/python/labuser.py`).** User data lives as readable JSON in the module's outputs folder, so it is
open, versionable and editable by hand:

```python
from labuser import JsonStore
eqs = JsonStore(out_root / "eigene_gleichungen.json", kind="folio-gleichungen/1")
eqs.items(); eqs.put(item); eqs.delete(id); eqs.export(); eqs.import_(data, replace=False)
```

Own references go to a `JsonStore` file (Zugversuch: `eigene_werkstoffe.json`, endpoints `/api/own/*`) or, where
the module has library folders, to a library "Eigene Referenzen" under `outputs/<id>/bibliotheken/` (FTIR, TGA). Offer *Export* and *Import* (JSON) so sets can
be shared.

**Own equations (`sdk/python/labcalc/formulas.py`).** An equation is `{sym, label, expr, unit, digits, source?}`.
The module exposes its measured values as variables (`{name: {value, unit, label}}`) and optionally functions (FTIR
`A(nu)`, `area(nu1, nu2)`; TGA `m(T)`, `dtg(T)`, `loss(T1, T2)`):

```python
from labcalc import formulas as F
results = F.evaluate(defs, variables, functions)   # in order, later equations may use earlier ones; units checked;
                                                    # an error stays on its row and never stops the analysis
out = F.to_report(b, results, lang)                 # \labval eq-<sym>, a table, display math; cites each source
methods_tex += out["latex"]
```

Endpoints, same in every module: `GET /api/equations/list`, `POST /api/equations/save|delete|export|import`.
The expression language, units and LaTeX rendering are the Rechner's (`labcalc.expr`, `labcalc.units`,
`labcalc.render`); `modules/rechner/rechner/{expr,units,render}.py` are shims onto them.

**Sources of constants and textbook equations (`sdk/python/labcalc/sources.py`).** `REFS` holds the structured
records (CODATA 2022, SI Brochure, IUPAC Green Book, standard textbooks, ISO standards); `CONSTANT_SOURCES` names the
source of every constant in `labcalc.units`, and `units.constants_list()` returns it with each constant. Cite them with
`labcite.to_bib(b, "rf-" + key, sources.REFS[key])`. A new constant or library equation without a source fails the
Rechner tests.

**Materials database (`sdk/python/labcalc/materials.py`, `labcalc/data/materials.json`).** One sourced list of material
properties for every module (the Rechner, the Zugversuch and the Werkstoffe module). Use
`materials.value(name, prop)` (SI value, value kind, range, source key or record, "not checked" note),
`materials.get(name, prop)` (SI float), `materials.search(q, klasse, prop)` and `materials.card(name, lang)`; cite a
value with its `key` from `sources.REFS` or, when `key` is `None`, with `labcite.to_bib` on its `source` record (the
Rechner uses `labcite.key_for("mw", source)`). Never copy values into a module's own file; add or correct them in the
database (`materials.validate()` must stay empty, `sdk/python/tests/test_materials.py`). Optional parts
(`data/optional/materials_*.json`, e.g. the Materials Project part) are appended without replacing curated entries.

**Report rules.**

- A figure or table that draws a user reference passes its key in `cites=[...]`, and the reference is labelled in the
  figure with `labcite.short(rec)`, like bundled references.
- `source.request` stores the **full records** that were used (reference values and curve, equation definitions,
  source records), not just their ids. *Refresh* then rebuilds the same report even after the user edits or deletes
  the reference or equation.
- Modelled reference data (FTIR and TGA model libraries) is labelled "modelled, not measured" in the UI, in the figure
  label, in its citation and in the methods text.

### Measurement uncertainty

Every module lets the user attach an uncertainty to a measured or entered value and carries it into results, shared
values, the project index and the report. The calculations live in `sdk/python/labcalc/uncertainty.py`; the server
routes and the suite's own instruments in `sdk/python/labunc.py`; the page parts in `sdk/web/labunc.js`.

**Inputs.** An uncertain input is `{"name", "value", "unit", "label", "parts": [...]}`. Each part is one contribution,
and the parts add in quadrature:

| `kind` | Fields | Standard uncertainty |
|---|---|---|
| `u` | `u`, optional `dof` | as given |
| `U` | `U`, `k` (default 2) | U/k |
| `limits` | `a`, `dist` (`rect`, `tri`, `arcsine`, `normal` = 3σ) | a/√3, a/√6, a/√2, a/3 |
| `doses` | `n`, `a`, `dist`, `dev` (`same` = one device, `each` = independent), optional `label` | n·a/√3 or √n·a/√3 (or the factor of `dist`) |
| `resolution` | `d` | d/(2√3) |
| `rel` | `pct`, `dist` | pct % of the value, then as `limits` |
| `spec` | `pct`, `digits`, `d` | (pct % · \|x\| + digits · d)/√3 |
| `repeats` | `values` | s/√n, n − 1 degrees of freedom (type A) |
| `sd` | `sd`, `n` | s/√n (type A) |
| `ci` | `half`, `level`, `n` | half / t |
| `instrument` | `id`, optional `params` | from `labcalc/data/instruments.json` or the suite's `messmittel.json` |

A value without parts is exact. Every built-in instrument names its source (a standard in `labcalc/sources.py`).

**Methods.** `UN.evaluate(model, inputs, method, corr=None, p=0.95, k=None, unit=, label=, name=)` with `method` one
of `gum`, `mc`, `gauss`, `worst`. `UN.compare(...)` runs all four. The model is a Python function of a dict of values
that should accept numpy arrays (Monte Carlo is then vectorised), or `{"expr": "F/(pi*d^2/4)"}`. A scalar-only model
still works, but Monte Carlo then stops at 4000 trials and says so. Correlations are optional:
`[{"a": "x1", "b": "x2", "r": 0.5}]`. The result is JSON with `value`, `u`, `U`, `k`, `lo`, `hi`, `budget`,
`notes`, `note_texts`, `text`, `refs`, `refs_full`.

**In a module.**

1. Server: add `"/labunc.js"` to the served SDK files, and route
   `if p.startswith("/api/unc/"): return self._json(labunc.route(STATE.envs, p.rsplit("/", 1)[1], self._req()))`.
   Call `labunc.load_own(envs)` before evaluating if an input may name an own instrument.
2. Page: `<script src="labunc.js">`. Use `LabUnc.attach(input, {key, label, unit})` next to every numeric input that
   holds a measured or entered value. Keep `LabUnc.all()` in the saved state and the request, and restore it with
   `LabUnc.load(state.unc)`. In a text field the user can then type `2x20 ± 0.05`; `attach` puts the total into the field before
   the page's own `change` listeners run, so a page that calculates on `input` ignores the unfinished text (`LabUnc.doses`
   recognises it). A part may carry a `note`; it reaches `r.input_notes`, the budget and the report. Offer `LabUnc.methodPicker` once per module (the method is part of the state), and show
   results with `LabUnc.result(el, res, {compare})`.
3. Results: every result that depends on an uncertain input gets an uncertainty from the chosen method. Show it as
   "value ± U" with the budget in a fold. A result whose model is a whole curve evaluation (a fit, a peak search)
   gets a model the module writes down explicitly (e.g. `Rm = Fmax/S0`). Otherwise it gets the fit's own parameter
   uncertainty, labelled as such.
4. Carrying: the value catalogue sends `u` (standard uncertainty) and `unc` (method name) with each value.
   `labcalc.formulas.evaluate` propagates `u`/`unc` of variables into own equations. `merge_ext` keeps `u` of incoming
   values. Project-index entries take `quantity.u`.
5. Report: `UN.to_report(b, results, lang, prefix)` writes `\labval{slug}{<name>-pm}` (value ± U), `-u`, `-U`, a
   budget table `<name>-budget` and a methods sentence. It cites the method (JCGM 100/101, DIN 1319-4, Taylor) and
   every instrument's source. Keep the inputs' specs in `source.request`, so Refresh reproduces the same numbers. Monte
   Carlo uses a fixed seed.

### Own library and devices

All personal, reusable entries live in one file, `<suite>/bibliothek.json` (`sdk/python/lablib.py`). Module code never
writes it directly:

1. **Read a type:** `lablib.view(out_root, "equation", "<module>", legacy_file, kind)` gives a `View` with `items()`,
   `put()`, `merge()`, `delete()`, `export()`, `import_()`. A legacy file is read once and left untouched.
2. **Save from a module form with `View.merge`,** so fields only the Library knows (description, links) survive.
3. **Stay current:** register `lablib.on_sync(fn)` for anything cached from the library and call `lablib.sync(out_root)`
   at the start of a request. Without a change this costs one file comparison.
4. **Equations scoped to all modules** carry `anywhere: true`. They are not active by default, and
   `labcalc.formulas.evaluate` skips them quietly where their quantities are missing.
5. **In the page:** `LabUI.library({type, isNew, name, id, onChange})` opens the window over the page, and
   `LabUI.onLibrary(fn)` reports changes. Check `LabUI.hasLibrary()` first, because a module also runs without the hub.
6. **Devices:** call `LabUI.deviceSlot({category})` and send `...LabUI.deviceBody()` with the bundle request. Keep
   `device` in `source.request` and call `b.use_device(request.get("device"))`. `add_methods` then adds the sentence and
   the citation. A module whose text already names the instrument sets `b.device_named = True` and uses
   `b.device_phrase()`. The copy never contains the serial number.
7. **Reports keep copies** of what they use (`source.request`), so Refresh does not depend on the library.

Assisted values come from `labassist.assist(type, values, text)` and validated entries from `labentry.clean(type, raw)`.

## 6. Checklist for a new module (e.g. FTIR)

1. `modules/ftir/module.json` with `"status": "ready"` and a runtime.
2. A server with `GET /` (page), a health path, the module's own API, `POST /api/bundle` and `POST /api/bundle/rebuild`.
3. `requirements.txt`, then run `setup.ps1`.
4. In the page: relative URLs, `<script src="/lab/sdk.js">`, a button calling `Lab.sendToReport`.
5. Tests next to the module (`modules/ftir/tests`). Two reference implementations:
   - `modules/zugversuch`: `flps/bundle.py` (bundle), `flps/ui/server.py` (endpoints), `flps/ui/static/index.html` (button).
   - `modules/mikroskopie`: an image module whose `source.request` is a recorded processing protocol plus the
     selections and particle settings (`mikro/analysis.py` replays it for the UI, export and bundle alike);
     `mikro/bundle.py`, `mikro/server.py`, `mikro/static/index.html`. It also shows binary pixel transfer to the page
     (`/api/pixels`) and a multi-image comparison bundle.
   - `modules/rechner`: a module without input files. The page holds the whole working state and sends it with every
     request (stateless server); `source.request` is that state and `source.files` is empty. `rechner/bundle.py` shows
     text blocks with display math (`\[ … \]`, no amsmath) and values built from user-defined quantities.

## 7. Shared page parts and project features (`sdk/web`, `sdk/python`)

Every module server serves these files from `sdk/web` at its own root (`labcite.web_asset(name)`), so they work
standalone and under `/m/<id>/`.

| File | What it gives a page | Server side |
|---|---|---|
| `labui.js` | `LabUI.strings/t/apply/langSwitch` (German, English switch, `data-i18n`, `data-i18n-title`, `-placeholder`, `-label`); `LabUI.folds(prefix)` remembers `<details class="lab-fold" data-fold>`; `LabUI.popover(anchor, html)` (fixed in the viewport: below, or above when there is more room; height capped with inner scrolling; closes on outside scroll, Esc, a click outside or a width change); `LabUI.tasks(el, [{id,label,hint,act}])` task entry list; `LabUI.chip(kind, text)` with kinds ok/warn/err/info/live; `LabUI.actions({source, method, history})` small Quelle/Methode/Herkunft buttons opening popovers | none |
| `labenv.js` | `LabEnv.create({...})`: environments dialog, autosave of the page state, restore after restart; optional `summary()` for the board; `refresh/switchTo/createNew/rename` without the dialog. A page that reloads in `done` must return `"reload"` so the old state is not saved into the new environment | `labproject.ModuleEnvs.route` at `/api/env/*` |
| `labindex.js` | `LabIndex.add/addMany/browse` (project index, alternatives), `LabIndex.history(ref)` (chain to the raw file), `LabIndex.exportDeps` | `labindex.route` at `/api/index/*`, `labprov.route` at `/api/prov/*` |
| `labref.js` | source record form | – |
| `labboard.js` | `LabBoard.create(el, {boxes, pos, links, onOpen, onLink, onUnlink, onMove, wireLabel, wireHint})`: overview board with draggable boxes (columns 0 shared inputs / index, 1 environments, 2 own results), click or Enter opens a box, wires drawn from an output port onto a box with an input; below 700 px a plain list (links then only via the drop-downs). Only dragged boxes keep a position (`onMove` gets just those); `float: true` boxes are never stored and stay last in their column | `ModuleEnvs.route("board")` at `/api/env/board`: `{pos, links}` per module and project in `env/<module>/_board.json` |
| `laboverview.js` | `LabOverview.create({api, toast, module, envs, detail, crumbs, word, envHtml, incoming, index, onView})` → `{start, showBoard, showDetail, sync}`: start view with the project index, shares addressed to the module (popover: kind, producer, version, read-only note, optional module action from `incoming[kind]`, "Herkunft …"), the environments (box content from `LabEnv` `summary`) with "+ Umgebung", and own shares wired to their environment. `detail` elements and anything marked `data-lov-detail` are hidden on the board; "◂ Übersicht" crumb and the Back button return (`#uebersicht`/`#umgebung`). Needs `labui.js`, `labboard.js`, `labenv.js`; returns `null` without them | `ModuleEnvs.route("shares")` at `/api/env/shares` (heads only: incoming and own) and `route("share")` at `/api/env/share` (one envelope, only if addressed to or produced by the module) |

**Board model.** The overview of a module shows its environments as boxes, the share boxes it reads
(read-only: only the owner module changes a share) and the shares it produces. A wire from a share to an environment
*is* the binding (mode pin/live/copy, as in "Geteilte Eingabe …"); a wire from an environment to a share means
"produced by". The drop-down and the wire write the same link, so either view can be used. Each environment stores a
short `summary` (≤ 48 KB) in its client state; the server copies it into the manifest so the overview can show all
environments without loading them. Tools are imported into an environment on demand (none on by default) and appear
in its detail view as titled cards.

**Graphs in the box.** A summary may carry `plots: [{title, xlab, ylab, xrev?, view?: [x0, x1, y0, y1],
series: [{name, x, y, bar?, pts?}]}]`. The box shows small graphs; a click opens an enlarged graph with axes,
legend and ‹ › paging. Pass the plots through `LabBoard.packPlots(plots, n)` (≤ 4 plots, ≤ 4 series, ≤ n points per
series by min/max decimation, `null` keeps a gap, 4 significant digits). `LabEnv` calls `fitSummary` on every
snapshot and thins or drops plots until the summary fits. The Elementrechner draws its own board and passes `plots`
to `LabBoard` itself. `LabBoard.plotsHtml(plots)` and `LabBoard.showPlot(plots, i, anchor)` are exported for other
places.

**Environment → environment (Elementrechner).** A wire between two environment boxes (kind `env.values`,
fields `mode` live|copy, `keys`, `share`, `version` for copy) passes chosen values. The source publishes one share
per environment (`chem.envvalues`, new version only on change); the summary carries a value catalogue
(`values: [{sym, label, value, unit, kind}]`) so values can be picked without opening the source. The same link is
made with ⇄ next to a result, on the board or in the header drop-down "Verbindungen".

**Environment → environment in every module (`laboverview.js`).** The same model for all modules that use the
shared overview. `LabOverview.create` takes two more options:

- `values: {catalogue(), apply(rows), version}` – the values channel. `catalogue()` returns the open environment's
  numeric values `[{sym, label, value, unit, kind}]`; `apply(rows)` receives the incoming values
  `[{key, label, value, unit, kind, from, from_name, share, version, mode}]`. The overview publishes through
  `/api/env/envvalues` (`ModuleEnvs.publish_env_values`, kind `lab.envvalues`, recipient = the module, new version only
  on change) and fetches the bound versions for `apply`.
- `channels: [{kind, label(n), offers(env), link(...), apply(links), baseKey, keyLabel}]` – further channels, e.g.
  the Datenaufbereitung's `env.datasets` (key = share ID for live, `ID@version` for a copy).

The returned object adds `share(anchor, key, kind)` (popover: target environment, live or snapshot),
`shareButton(key, kind)` (the ⇄ button HTML; empty when there is no second environment), `connMenu(anchor)` (the
"⇄ Verbindungen" menu), `changed()` (republish 1,5 s after a recalculation) and `links()`. Helpers:
`LabOverview.summaryValues(list)` (≤ 80 values, ≤ 24 KB, for `LabEnv` summaries), `runsCatalogue(runs)` (values of
modules with several runs: run 1 keeps the name, later runs get `_2`, `_3`; incoming values are not passed on) and
`extValues(prev, rows)` (incoming rows as the server list `ext_values`; `changed` says whether to recompute). Modules
with own equations merge incoming values with `labcalc.formulas.merge_ext(variables, ext_values, reserved)`: an
incoming key never overwrites an own variable, a taken name becomes `<key>_ext`.

**Datasets (`labdataset.py`, share kind `data.table`).** A dataset (`suite.dataset/1`) is a table of equal-length
columns (`key`, `name`, `symbol`, `kind`, `unit`, `dtype`, `role`, `u` → uncertainty column, `note`) with
`conditions`, `flags` (`row`, `col`, `code`, `reason`, `excluded`; flags never remove rows) and `provenance` (files
with SHA-256 and ranges, recipe, cleaning steps with counts, parent dataset). `Sharebox.publish_dataset` stores the
header in the envelope and the values in a `.npz` sidecar; `labshare.dataset_of(envelope, folder)` reads it back.
Useful methods: `used_mask()` (rows not excluded), `si(key)` and `in_unit(key, unit)` (converted columns, optionally
`used_only`), `page(r0, r1)`.
Producers are the Datenaufbereitung (recipients: Rechner, Elementrechner, TGA, FTIR, Datenaufbereitung); a consumer
lists `Sharebox.list(recipient=<module>, kind="data.table")`, binds `{id, mode: live|pin, version}` and resolves it on
use, never storing the values in its own state. Rules every consumer follows: convert with `labcalc.units` into the
unit it needs and refuse a wrong dimension; drop excluded rows (and incomplete rows across the chosen columns); name
the dataset ID and version in the result, the methods text and the bundle's `source.request` (retention).
`tools/e2e_datasets.py` runs the whole flow across the modules in a temporary folder.

**Import window (`sdk/web/labimport.js`).** Every module may read every `data.table` share of the project; the
recipients only sort "für dieses Modul" first. `/api/env/datasets` lists them (`for_me`, columns, rows, latest
version) and `/api/env/dataset {id, version?}` gives the preview (versions, column ranges, first rows, thumbnail).
A module wires it through `LabOverview.create({..., imports: {actions, check, run}})`:
- `actions`: buttons in the window, e.g. Rechner `graph` / `vars`, Zugversuch `test`, Mikroskopie `cmp`;
- `check(dataset)` returns "" or a short reason; the dataset stays selectable and shows "Passt nicht: …";
- `run(pick)` does the import. `pick` = `{id, title, latest, mode: live|pin, version, rows, columns, producer, for_me,
  action, env}`.
`OV.importDataset({select?})` opens it from the page; the overview's import button adds a target environment (an
existing one or a new one by name), switches or creates it, shows the environment and then calls `run`. Without a hub
(`OV.ok` false) a module keeps its old dataset list.

Python side: `labshare.Sharebox` (typed, versioned shares; `publish`, `list`, `get`, `resolve` pin/copy/live,
`delete` guarded), `labdeps` (order, cycles, stale), `labindex.ProjectIndex`, `labprov` (chain, report references,
retention guards, dependency list).

Rules for module pages:
- View settings (language, open sections) may live in `localStorage`; work never does (use `LabEnv`).
- New sections start folded; long explanations go into a popover, not into the page.
- Status words are chips (`LabUI.chip`), not coloured free text.
- Every user-visible string goes through `LabUI.t` with a German and an English entry; German is the default.
- A value that came from elsewhere shows where from (origin line or `LabUI.actions({history})`).
- Every region the user looks at can be resized by dragging an edge. Call `LabUI.sizes("<prefix>")` once the page is
  built (it may be called again after inserting new elements; wired elements are skipped). Mark the regions:
  - side columns: `data-size-col="<name>"` on a panel inside a grid/flex container, and use `var(--lab-<name>, <px>)`
    for that column in the CSS (the helper sets the variable on the container; the handle sits on the panel's inner
    edge, or on `data-size-edge="left|right"`);
  - heights: `data-size-h="<name>"` on charts, tables, lists and previews (`data-size-mode="max"` sets `max-height`
    for scrolling tables and lists, so short content stays short);
  - `<dialog>` elements are resizable at their right edge, bottom edge or corner without markup; other floating windows
    get `data-size-win="<name>"`.

  Sizes are stored per page as fractions of the window or the surrounding area, so a layout keeps its proportions on
  another screen. Double-click or Home on a handle resets it, arrow keys move a focused handle, and
  `LabUI.resetSizes(prefix)` clears all of them. Charts that draw at their box size redraw through `LabUI.onResize(el, fn)`.
- First user: the Elementrechner (language switch in the header, chips in "Geteilte Eingabe …").

## 8. The shared foundation: what a module uses instead of its own copy

Everything below is in `sdk/python` or `sdk/web`, has tests in `sdk/python/tests` or `tools/test_lab_core.js` and
`tools/test_lab_web.js`, and is used by all modules. A new module starts from these. Every module server serves new
`sdk/web/lab*.js` files without a change (`labcite.is_web_asset`). A page that loads none of the new scripts keeps
working, and each new script prints a console warning and does nothing when `labcore.js` is missing.

### Python

| Module | What it gives a module |
|---|---|
| `labserve` | The HTTP server. Subclass `labserve.ModuleHandler`, set `module_id`, `static_dir`, `errors` (your exceptions with a status), and implement `get(path, query)` and `post(path, query)`: return a JSON-able object, `labserve.Raw(body, ctype)` for a download or an image, `True` after sending yourself, or `None` for "not mine" (static files and 404 follow). Optional `before(method, path, query)` hook. `self.json()` and `self.body()` read the request with size limits (`max_json`, `max_upload`; 413 beyond). `raise labserve.HttpError(409, text)` answers any status; `ValueError` is 400, `PermissionError` 403, `LookupError` 404. The Host and a POST Origin must be local. `POST /api/open` is answered for you. `labserve.clean_json` and `dumps` turn NaN and infinity into `null` and handle numpy and `Path`. `labserve.add_cli` and `serve` give `--port`, `--out`, `--no-browser`. |
| `labfs` | Files that survive a crash. `atomic_write_json/text/bytes`, `read_json(path, default, on_corrupt="quarantine")` (a damaged file is moved to `<name>.corrupt-<time>`, never overwritten), `file_lock(path)` (re-entrant, stale locks expire), `safe_name(text)` for folder and file names made from user text. Export files use `encoding="utf-8-sig"`. |
| `labnum` | `savgol(y, window, order, deriv, dx, edge=…)` with the edge rule each module already used (`"mirror"` for FTIR and TGA, `"interp"` for Datenaufbereitung, `"shrink"` for XRD), `moving_mean`, `nnls_small`, `trapezoid`. The interior of the three savgol copies was bit-identical; do not change a module's edge rule, because its first and last smoothed points would change. |
| `labtaken` | `guard(rows, variables, functions, lang)`: the names of own equations that are already taken by a variable, function or unit, with the message for the user. `MARK` ("Projektindex ") is the stored start of the origin of a value taken from the project index; it stays German in files. Where an English report prints such an origin, `labcalc.uncertainty.report_label(text, "en")` writes "Project index". |
| `labmeta` | `version(id)`, `name(id, lang)` and `info(id)` read `module.json`, so the version in the provenance, the report text and `/api/meta` cannot disagree. Use `__version__ = labmeta.version("tga")`. |
| `labroutes` | The own-equation routes in one call: `labroutes.equations(view, action, req, reserved=…, error=…)` for list, save, delete, export and import, `equation_check(item)` and `own_import(view, req, validate=…)`. Saving and importing use the same checks, so an import cannot bring in what saving refuses. Import accepts `on_conflict` ("skip", "update", "both") and per-row `choices`. |
| `labsection` | The report-section framework that Werkstoffe built and Elektrochemie shares (0.9.14). `Sec(b, lang, inc, pid, ctx)` collects methods (`s.m`), results (`s.r`), figures (`s.fig` with labcompose parts, decimal ticks of the language), tables, values (`s.val` gives `\labval`) and data of one section; a subclass sets `refs_cite` to its own sources (default: `ref_cite` over `labcite.SHARED` and `labcalc.sources`). `Cat(s)` writes values with group, symbol, `eq` and `eqn` (`c.f("x = # + #", a, b)` fills the numbers, a missing number gives no `eqn`); a subclass sets `groups` and `tool_names`. `Parts(lang, step)` lists the parts of a figure. Also `ToolError`, `field(v, name, lo, hi, default)`, `thin`, `tx`, `uni`, `sci`, `draw`, `file_cite`, `r2n`, `fit_eqn`, `unc_values`. Since 0.9.15 also the module side of a report: `build_bundle(request, ctx, files, module=, module_name=, title_prefix=, names=, writers=, run=, extend=, name_section=, sec=)` runs every section through the module's tool and writer, names it, adds its values and returns the bundle; `call_tool(fn, name, req, ctx, errors, log)` runs a tool with readable errors (DE/EN) and `check_request` refuses non-finite numbers; `name_section` gives each section its title and unique id. |
| `labechem` | Electrochemistry (EC-10) for every module: `tool.elektrochemie(req, ctx)` (modes cv, eis, zyklen, ca, polar; in cv also the rotating disk from `rde_rows`, 0.9.16; `ctx.get(item, "table")` gives the loaded file), `report.w_elektrochemie(s, res, req)`, `values._elektrochemie(c, res, req)` with `values.GROUPS`, `figures`, `parts`, `views` (sources per view, `EC_VIEWS` per mode; `views.annotate(out, lang)` adds `views_info` and the view sources to a result, `views.shown(vid, out)` says whether a view applies to it). `synth.items()` and `synth.CASES` are synthetic files and inputs for tests (no measurement data). The value keys are `<pid>-<key>` as before, so reports written by Werkstoffe keep their keys; the module `elektrochemie` (0.9.15) uses the same section name. |
| `labmsg` | English wording of the German server messages. A module builds `Rules(own_rules, fallback=labmsg.shared_en)`, answers every error with `error` (German) and `error_en`, and a test checks that each message the package can raise has an English rule (`tests/test_messages.py`). `shared_en` covers the equation editor, the source check and the chemistry and thermochemistry messages (`calc_en`). |

Changed behaviour in existing shared modules that a module author notices:

- `labbundle`: `b.warn(msg, where)` and `b.try_figure(id, draw, caption)` record what was left out or failed in
  `bundle["warnings"]` (and on stderr). A failure must never be invisible: no `except: pass` around a figure or a
  citation. A duplicate id or key is a warning for users and never blocks a report. `b.strict_ids = True` makes it an
  error for one bundle, and the environment variable `FOLIO_STRICT_IDS=1` does so process-wide (`labbundle.STRICT_IDS`);
  the test runner sets it, so a duplicate id in any module fails its suite. `tx()` escapes LaTeX without losing ν̃, ł or ø; `fmt_pm()` prints a
  value with its uncertainty by the GUM 7.2.6 rule; `num()` prints `0,00` for a small negative that rounds to zero and
  `--` for infinity; `add_data_csv` quotes cells with a comma or quote. `booktabs(header, rows, align)` takes a wrapping column
  (`align="p{4.2cm}p{6.2cm}r"`) for long labels; a table with free text in a cell should not use `l` there, because the text of the Lab report template is 16 cm wide.
- `labstyle` (0.9.14): the figure helpers of Werkstoffe are shared: `fixed(v, lang, nd)` and `sig(v, lang, nd)` for numbers
  in legends, `axes(ax, xlabel, ylabel)`, `part_on`/`part_extra(show, part)`, `put(artists, part, show, parent)`,
  `key_rows(ax, show, rows)` and `legend(ax, below=…)` (a long legend goes below the axis); `INK`, `MUTED`, `GRID`, `COLORS`.
- `labcite.cite_record(b, key)` cites a shared record once under one key and writes an alias entry for the key an older
  report used, so a saved report still resolves `\cite{…}` on Refresh. Add an alias pair to `labcite.ALIASES` whenever a
  key changes.
- `labtable`: the decimal sign is decided over head, middle and tail, grouped numbers count as numbers, and
  `LT.read_numeric_table(text, sep, decimal, keep_codes)` takes the delimiter and decimal sign from the page.
- `labproject`: a damaged `suite.json`, `state.json` or `manifest.json` is moved aside and the work carries on.
  `ModuleEnvs.reload(loader)` returns `(items, errors)`; show the errors.
- `labcalc.stats.t_ppf` and `t_crit` return NaN where they used to return ±1000, and are exact in the tails.

### Library status: `meta.library_sync`

A module whose cached values come from the library calls `lablib.sync_quiet(out_root)` at the start of a request and
puts `lablib.sync_status(out_root)` into its `/api/meta` answer as `library_sync`. The result is `None` when everything
was read, otherwise `{items: [{name, de, en}], de, en}`. The page shows `meta.library_sync.de|en` in a folded note, so a
library file that cannot be read never fails silently. `lablib.View.plan_import` and `import_(…, on_conflict,
choices)` implement the import plan (new, same, changed); `lablib` keeps rolling backups (`View.backups`, `restore`).
`labunc.own_constant_inputs` and `labcalc.uncertainty.evaluate` pass the uncertainty `u` of an own constant into the
budget.

### Reports: `bundle["warnings"]` and `bundle_warnings`

Anything `b.warn` or `b.try_figure` records goes into `bundle["warnings"]` (a string or `{msg, where}`; at most 50,
each at most 400 characters; absent when empty). The hub stores them in the result's manifest as `bundle_warnings` and
the import manager lists them for the result, replaced at every refresh. Older results have none.

### The report dialog's `note`

`Lab.sendToReport({…, note: "text" | ["text", …]})` shows a note in the send dialog whatever the number of scopes: what
is included and what is not calculated. The Elementrechner lists the parts the report will hold and the sections that could not be calculated.

### Web

Script order, before the module script: `labcore.js`, `labui.js`, `labdialog.js`, `labtabs.js`, then `labtable.js`,
`labfile.js`, `labplot.js` as needed, then `labenv.js`, `labindex.js`, `labboard.js`, and so on. Every string is German
and English (`LabCore.L(de, en)`), the decimal comma follows the language, and base CSS sits in `@layer lab-base`, so a
module's own CSS always wins.

| Script | What it gives a page |
|---|---|
| `labcore.js` (`LabCore`) | `$`, `$$`, `esc`, `L`, `lang`, `debounce`, `store(prefix)`, `api(path, body, {raw, quiet, signal})` (never throws; the result has `_status`; errors come in the page language), `busy`, `withBusy`, `toast(msg, kind, {action})`, `num.parse` (comma or point, never NaN), `num.fmt`, `num.nice`, `csv`, `csvParse`, `download` (BOM only for csv and tsv), `copy`, `caret.insert`, `clamp`, `stem`. |
| `labdialog.js` (`LabDialog`) | `open`, `confirm`, `prompt`, `form`, `alert`, `isOpen`. Replaces the page's own `<dialog>` and every native `confirm`, `prompt` and `alert`. Focus is trapped and restored, Enter confirms, Esc asks before discarding typed input (`dirty: false` to skip). **Validators name a field:** the `check(body, value)` callback runs before the dialog closes and returns the result, or `{error, field}`: the dialog stays open with all entries, shows the message inside as an alert and puts the focus in the field named by `field` (an input name or a selector). `false` stays open silently. |
| `labtabs.js` (`LabTabs`, `LabMenu`, `LabKeys`) | Tabs with the main ones visible and the rest under "Mehr"; menu bars with keyboard use and per-language labels; `LabKeys.bind({"mod+o": open, …}, {guard})` that skips inputs and open dialogs. |
| `labtable.js` (`LabTable`) | `LabTable.enhance(table, {csv: "name.csv"})`: sortable columns (numbers as numbers, missing values last), a small menu "Tabelle kopieren" and "Als CSV speichern". Call it after each render; it is idempotent. `data-sort-key` and `data-csv` give a cell its sort and export value. |
| `labfile.js` (`LabFile`) | `pick({accept, multiple})` replaces hidden file inputs; `drop(el, {accept, onFiles})` handles drag and drop, with a bilingual message for a wrong type; `readText`, `readJson`, `readBuffer`. |
| `labplot.js` (`LabPlot`) | `dpr(canvas)`, `drawAxes`, `view(stage, {…})` (zoom, pan, reset, pinch), `exportPng`, `exportSvg`, `exportSvgAsPng`, `onTheme`, `palette`; the plain maths (`mapper`, `zoomAt`, `panBy`, `boxView`, `fit`) is exported for tests. |

Also changed: `LabUI` has `baseCss`, `theme`, `themeToggle`, `saveChip`, `staleBanner` (replaces each page's own stub for
an older server; call it when `LabCore` is missing); `LabEnv` retries a failed autosave once and shows it
(`ENVS.onState`, `ENVS.retry`); `LabEnv.apply` shows `errors` that an `/api/env/*` answer carries; `LabIndex`,
`LabBoard`, `LabOverview` and `LabUnc` use `LabDialog` when it is loaded. `LabPlot.view` is optional: a module with its own
zoom keeps it.

### Rules for a module author

- Do not copy a helper that this section lists; import it.
- Every user-visible string and every server error has both languages.
- New panels start collapsed (`<details class="lab-fold">`).
- A number in a report changes only for a proven bug; say which in the changelog.
- Python 3.10, no scipy at run time, no new package.
