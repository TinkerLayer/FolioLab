# Diagramme (Graphs): engine and HTTP API

The open graphing module of Folio Lab: any table into any scientific figure, with no fixed workflow. This file describes
what the server does and how a page talks to it. Python 3.10+, numpy, matplotlib (3.7 or newer), openpyxl. No scipy, no
network.

```
python -m diagramme.server --port 8791 --out <folder> --no-browser
python -m unittest discover -s tests        # from modules/diagramme, with sdk/python and this folder on PYTHONPATH
```

| File | Holds |
|---|---|
| `doc.py` | schema, limits, `normalise`, filters for `rc`, `extra`, printf |
| `formula.py` | safe formulas on `labcalc.expr` |
| `tables.py`, `ops.py` | tables, derived columns, layer frames, per-layer operations |
| `layers.py` | one `d_<type>` per layer type |
| `axes.py`, `tickfmt.py` | scales, ticks, grid, spines, limits |
| `figure.py` | layout, panels, legends, annotations, hit map, render |
| `fits.py` | Levenberg-Marquardt, statistics, bands |
| `script.py`, `runner.py` | approval store, separate script process |
| `record.py`, `export.py` | standalone Python script, file exports |
| `datasets.py` | dataset binding, snapshots, publish |
| `bundle.py` | report bundle and Refresh |
| `server.py` | HTTP routes |

## 1. Conventions of the API

- Every route answers JSON unless stated. Requests are JSON with `Content-Type: application/json`.
- **Errors:** status 400 with `{"error": "<Deutsch>", "error_en": "<English>"}`; 404 for an unknown route; 403 for a
  foreign `Origin`.
- **Warnings:** most answers carry `warnings: [{"de", "en", "where"?}]`. `where` is an object id or a topic (`rc`, `extra`,
  `table`, `ops`, `script`, ...). A warning never stops a drawing; show it next to the object named by `where`.
- `lang` is `"de"` (default) or `"en"`. It sets number format (decimal comma) and generated text in the figure.
- `doc` may be partial or old. The server normalises it on each call and never trusts it. Use `/api/doc/normalise` or
  `return_doc: true` to get the complete form.
- Numbers that are not finite come back as `null`.

## 2. Routes

### `GET /api/meta`

Everything a page needs to build its menus.

```
{version, schema, out_root, limits, panel_kinds, layer_types, layers_3d, layers_polar, layers_ternary, ops, scales,
 tick_formats, note_kinds, note_coords, legend_locs, script_modes, fit_models, markers, linestyles, formula_functions,
 export_formats, palettes: [{id, colors, label, label_en}], presets: [{id, label, label_en}],
 fit_params: {<model>: {params, equation, tex}}, library_sync}
```

`fit_params` lists built-in models (`poly` shown for degree 2). Colour-blind safe palettes come first.

### `POST /api/doc/normalise`

Request `{doc}`. Answer `{doc, warnings}`: the complete, clean document.

### `POST /api/render`

The main route: the figure plus its hit map.

Request:

| Key | Meaning |
|---|---|
| `doc` | the document |
| `lang` | `de` or `en` |
| `format` | `png` (default) or `svg` |
| `dpi` | default: `min(figure.dpi, 150)`; capped by the pixel limit |
| `run_script` | `false` skips an approved script (faster preview). Default: an approved script runs |
| `return_doc` | `true` returns the normalised document |

Answer:

```
{format, image: <base64>, hitmap: {...}, fits: {<id>: <fit result>},
 tables: {<id>: {id, name, rows, columns: [...], excluded, source}},
 doc: <document or null>,
 script: null | {state: "refused"|"ran"|"failed", sha256, values, stdout, stderr, error, traceback, timed_out, seconds,
                 hitmap_valid},
 warnings}
```

- `script.state = "refused"`: the script is not approved and did not run. Offer the approval; `image` is the figure without it.
- `script.state = "failed"`: `image` is the figure without it; show `error` and `traceback`.
- `script.hitmap_valid = false`: the script moved axes, changed limits or added axes, so do not use the hit map for this image.

### `POST /api/fit`

Request `{doc, fit?: <id>, n?: <curve points, 20..4000>}`. Without `fit`, the first fit of the document.

```
{fit: {id, layer, model, equation, tex,
       params: [{name, symbol, value, u, fixed, at_bound}],
       stats: {n, k, dof, sse, r2, r2_adj, rmse, s, chi2, chi2_red, aic, weighted},
       cov, converged, iterations, level, warnings,
       curve: {x, y, conf: [lo, hi]|null, pred: [lo, hi]|null},
       residuals: {row, x, r}, notes},
 warnings}
```

`u` is `null` for a fixed parameter or with no degrees of freedom. `chi2`, `chi2_red` are `null` without weights.

### `POST /api/fit/points`

Request `{doc, fit: <id>}`. The data points of the fit's layer after its filter and operations, for clicking a point to leave it out:

```
{fit, layer, panel, on, rows: [...], x: [...], y: [...], omitted: [bool, ...], total, thinned, warnings}
```

At most 20 000 points; rows the fit leaves out are always in the list.

### `POST /api/formula/check`

Request `{formula}`. Answer `{ok: true, names: [...]}` or `{ok: false, error, error_en}` (status 200 in both cases, so a
page can check while the user types).

### `POST /api/table/parse`

Turns pasted text or a file into an inline table; nothing is stored. Three forms:

- JSON `{text, name?, sep?, decimal?}` for a paste
- JSON `{base64, name, sheet?, sep?, decimal?}` for a file; `.xlsx`/`.xlsm` by the file name
- raw body with query `?name=&sheet=&sep=&decimal=`

`sep`: `tab`, `semicolon`, `comma`, `space` or empty (guess). `decimal`: `comma`, `point` or empty (guess).

Answer `{table: {id, name, source, columns: [{key, name, unit, dtype, u, formula, values}], derived, sheets?, sheet?}, warnings}`.
Add `table` to `doc.tables`. Text columns get `dtype: "text"`. Lines of the form `1,5` without a header are ambiguous: they are
read as two columns with a warning; send `decimal: "comma"` for one column.

### `POST /api/table/preview`

Request `{doc, table: <id>, r0?, r1?}` (default rows 0..200). Answer
`{id, name, rows, r0, r1, columns, values: {<key>: [...]}, excluded: [...], source, warnings}`. Includes derived columns.

### `POST /api/tables/resolve`

Request `{doc}`. Answer `{tables: {<id>: {id, name, rows, columns, excluded, source}}, warnings}`. `source` tells the bound
version and whether a newer one exists (`version`, `newer`).

### Scripts

All take `{code}` or `{doc}` (then `doc.script.code`).

| Route | Effect | Answer |
|---|---|---|
| `POST /api/script/check` | parses only, runs nothing | `{sha256, approved, chars, lines, syntax: {ok, line?, error?}}` |
| `POST /api/script/approve` | approves this exact text | the same, `approved: true` |
| `POST /api/script/revoke` | withdraws the approval | the same, `approved: false` |

`POST /api/script/run`: request `{doc, code?, mode?: "after"|"only", approve?: true, dpi?, timeout?, lang?}`.
`approve: true` is the Run button: pressing it approves exactly this text. **Never send it for a script that came from a file
or document until the user has read and approved it.**

```
approved: {ok, approved: true, sha256, values, stdout, stderr, error, traceback, timed_out, seconds, image: <base64 PNG|null>, warnings}
refused:  {ok: false, approved: false, sha256, values: {}, error, error_en, warnings}
```

### `POST /api/export`

Request `{doc, format: "pdf"|"svg"|"png"|"eps"|"json"|"template"|"py", lang?, dpi?, inline?}`.

Without `inline` the answer is the file with `Content-Disposition: attachment`. With `inline: true`:
`{name, mime, base64, warnings}`. `template` is the document without table values and without the script. `py` is a script that
reproduces the figure with numpy and matplotlib alone; an unapproved script is left out of it and named in a comment.

### `POST /api/publish`

Publishes a table with its derived columns as a new `data.table` dataset (excluded rows stay excluded).

Request `{doc, table: <id>, title?, columns?: [keys], share?: <id for a new version>}`.
Answer `{share, version, title, rows, columns, warnings}`.

### `POST /api/bundle`, `POST /api/bundle/rebuild`

Report bundle (`docs/MODULES.md`, section 5).

- Build: `{doc, lang?, title?, slug?, caption?, styles?, ...}`.
- Rebuild: `{source: {request, files}, lang?, styles?, describe_figures?, preview?}` (sent by the hub on Refresh).

An unapproved script never runs here. If the bundle holds a figure drawn by a script, Refresh keeps it and adds a warning.

Both accept the live view of `/lab/sdk.js`: `styles`, `describe_figures` and `preview: {item, svg, dpi}`. With
`preview: {item: "@values"}` the answer holds every value and nothing is drawn; an approved script runs for its values only.

### SDK routes

| Route | Request | Answer |
|---|---|---|
| `/api/env/open` | `{check?}` | `{changed, ...info, items: [], client}` |
| `/api/env/client` | `{client}` | `{ok}` (store the page state) |
| `/api/env/info` | `{}` | environment info |
| `/api/env/switch`, `create`, `delete` | `{id}`, `{name}`, `{id}` | `{changed, ...info, items, client}` |
| `/api/env/rename` | `{id, name}` | info |
| `/api/env/bundle` | `{env, lang?}` | bundle of a stored environment |
| `/api/env/datasets` | `{}` | datasets of the project (import window) |
| `/api/env/dataset` | `{id, version?}` | preview of a dataset |
| `/api/env/board`, `shares`, `share`, `envvalues` | see `labproject.ModuleEnvs.route` | overview board |
| `/api/index/list`, `get`, `add` | see `labindex.route` | project value index |
| `/api/prov/chain`, `report`, `deps` | see `labprov.route` | provenance |

**Page state:** keep the document in the environment with `/api/env/client`:
`{client: {doc: <document>, report: {doc: <document>, ...}}}`. `report` is what `/api/env/bundle` sends to the bundle; without it,
`doc` is used.

## 3. The hit map

Pixels count from the **top left** of the image, at the image's own resolution. If the image is shown at another size, scale by
`shown_width / image.width`.

```
{image: {width, height, dpi},
 panels: [{id, kind, box: [x0, y0, x1, y1],
           axes: {x: {lim: [a, b], scale, map?}, y: {...}, y2?: {...}, x2?: {...}},
           segments: [{box, axes}],           // broken axis: one per part, top or left first
           residuals?: {box, axes},
           layers: [{id, type, on, box?, pts?}],
           fits:   [{id, layer, box?, pts?}],
           notes:  [{id, kind, box?}],
           legend: {box} | null}]}
```

- **Reading a coordinate.** With `f = (px - x0) / (x1 - x0)` and `g = (y1 - py) / (y1 - y0)`:
  on a linear axis `value = lim[0] + f * (lim[1] - lim[0])`. A non-linear axis has `map`: pairs `[fraction, value]`; interpolate
  linearly between neighbours. A reversed axis simply has `lim[0] > lim[1]`.
- **Broken axes:** find the segment containing the pixel and use its `box` and `axes`.
- **Polar panels** have `axes: {theta, r}`, **3D and ternary** `{}`: they can be selected, but do not read coordinates there.
- **Selecting:** test `notes`, then `fits`, then `layers`, by `pts` (polyline in pixels, thinned) when present, else `box`.
- A `hidden` layer is not in the map.

## 4. The document

Plain JSON, saved in the environment and carried in `source.request`. Unknown keys are ignored and missing keys take
defaults, so later versions keep opening older documents. `normalise` fills everything else. Limits are in `/api/meta`.

```json
{
  "schema": "diagramme/1",
  "tables": [{
    "id": "t1", "name": "Run A",
    "source": {"type": "inline|dataset|module", "dataset": "s-…", "mode": "live|pin", "version": 3,
               "module": "tga", "env": "…", "piece": "…"},
    "columns": [{"key": "c1", "name": "Force", "unit": "N", "u": "c2", "formula": null}],
    "derived": [{"key": "d1", "name": "Stress", "unit": "MPa", "formula": "c1 / 3.2"}]
  }],
  "figure": {
    "width_mm": 160, "height_mm": 100, "dpi": 300,
    "grid": {"rows": 1, "cols": 1, "width_ratios": [1], "height_ratios": [1], "wspace": null, "hspace": null},
    "letters": false,
    "style": {"preset": "report", "font": "serif", "font_pt": 9, "palette": "folio", "rc": {}}
  },
  "panels": [{
    "id": "p1", "kind": "cartesian|polar|ternary|3d",
    "at": {"row": 0, "col": 0, "rowspan": 1, "colspan": 1},
    "inset": null,
    "title": "",
    "axes": {"x": {}, "y": {}, "x2": null, "y2": null, "z": null},
    "layers": [{"id": "l1", "type": "line", "table": "t1", "x": "c1", "y": "c2", "on": "y",
                "where": "", "ops": [], "err": {}, "style": {}, "label": "", "hidden": false, "extra": {}}],
    "fits": [],
    "notes": [],
    "legend": {"show": true, "loc": "best", "ncol": 1, "extra": {}}
  }],
  "script": {"mode": "off|after|only", "code": ""}
}
```

**Tables.** `source.type`: `inline` (values in the columns), `dataset` (`dataset`, `mode: live|pin`, `version`; values are never
stored in the document), `module` (`module`, `env`, `piece`; the page fetches the piece through the hub's `/api/folio/*` and keeps
the values in `columns`). `derived: [{key, name, unit, formula}]`. In a formula, a column is its key, or its name if that is a valid
identifier.

**Layer fields.** `id, type, table, x, y, y2, z, u, v, ys, labels, color_by, size_by, on (y|y2|x2|x2y2), where, formula, ops, err, style,
opts, label, hidden, extra`.

| Types | Columns | `opts` |
|---|---|---|
| `line`, `scatter` | x, y | |
| `step` | x, y | `where` |
| `stem`, `area` | x, y | `base` |
| `band` | x, y, y2 | |
| `bar`, `barh` | x, y | `width` |
| `bar_stacked`, `area_stacked`, `waterfall` | x, ys | `width`; waterfall `offset`, `dx` |
| `bubble` | x, y, size_by | `size_min`, `size_max` |
| `cmap_scatter` | x, y, color_by | `colorbar` |
| `hist` | y | `bins`, `density`, `cumulative`, `histtype`, `horizontal` |
| `ecdf`, `qq` | y | |
| `kde` | y | `bw`, `n`, `pad`, `fill` |
| `box` | x (groups), y | `width`, `fliers`, `means`, `horizontal` |
| `violin` | x (groups), y | `width`, `bw`, `horizontal` |
| `strip` | x (groups), y | `jitter`, `horizontal` |
| `hexbin` / `hist2d` | x, y | `gridsize` / `bins`, `colorbar` |
| `heatmap` | x, y, z (long) or z with `nx`, `ny` | `x0`, `x1`, `nx`, `ny`, `colorbar` |
| `contour`, `contourf` | x, y, z | `levels`, `clabel`, `colorbar` |
| `quiver`, `stream` | x, y, u, v | `scale` / `density` |
| `surface`, `wireframe`, `scatter3d` | x, y, z (panel kind `3d`) | wireframe `lines` |
| `polar_line`, `polar_scatter` | x (angle), y (panel kind `polar`) | `degrees` |
| `ternary_line`, `ternary_scatter` | x, y, z (panel kind `ternary`) | |
| `pie` | y, labels | `start`, `autopct` |
| `function` | `formula` in x | `xmin`, `xmax`, `n` |
| `refline` | none | `value`, `axis` |
| `refband` | none | `from`, `to`, `axis` |
| `labels` | x, y, labels | `dx`, `dy`, `ha`, `va` |

**`err`:** `{x: {...}, y: {...}}` with `kind`: `none`; `const` (`value`, `relative`); `col` (`col`); `asym` (`minus`, `plus`); `u` (the column's
own uncertainty column).

**`style`:** `lw, ms, alpha, zorder, capsize, elw, mew, size, vmin, vmax, color, facecolor, edgecolor, ecolor, marker, ls, cmap, hatch, bold,
italic, fill`.

**`ops`** (in order):

| `op` | Settings |
|---|---|
| `normalise` | `mode`: `max`, `minmax`, `area`, `first`, `value` (`value`) |
| `offset`, `scale` | `x`, `y` |
| `baseline` | `mode`: `min`, `first`, `mean` (`x0`, `x1`), or linear with `share` |
| `smooth` | `window`, `order` (Savitzky-Golay) |
| `derivative` | `n` (1 or 2) |
| `integral` | |
| `sort` | `by`, `reverse` |
| `downsample` | `n`, `mode`: `minmax` (keeps peaks), `every` |
| `rolling` | `window` |
| `group` | `by`, `stat`: `mean`, `median`; `spread`: `sd`, `se`, `minmax`, `none` |

**Axis:** `label, unit, auto_label, min, max, reverse, scale, scale_opts {base, linthresh, forward, inverse}, ticks {step, count, minor, format,
decimals, pattern, values, labels, rotation, direction}, grid {major, minor, color, lw, ls, alpha}, spine {visible, position}, break {from, to, ratio},
secondary {forward, inverse}, visible`. The label of a secondary axis comes from `x2`/`y2`.

**Panel:** `id, kind, at {row, col, rowspan, colspan}, inset {of, x, y, w, h}, title, axes, layers, fits, notes, legend, share {x, y}, view {elev, azim},
aspect`. **Legend:** `show, loc, ncol, title, frame, size, extra`; `loc: "below"` puts it under the x axis inside the exact figure size.

**Fit:** `id, layer, model, degree, formula, params, start, fixed, bounds {name: [lo, hi]}, range [x0, x1], omit [rows], weight (auto|none|y),
sigma (absolute|relative), band {conf, pred, level}, residuals, style, label, hidden, show_eq, n_curve`.

| Model | Parameters |
|---|---|
| `linear` | `a + b x` |
| `poly` | `c0 ... cd` |
| `exp` | `A exp(k x) + c` |
| `power` | `A x^n` |
| `log` | `a + b ln x` |
| `gauss` | `A, xc, w, y0` (`w` = σ) |
| `lorentz` | `A, xc, w, y0` (`w` = half width at half maximum) |
| `pvoigt` | `A, xc, w, eta, y0` |
| `logistic` | `y0, A, k, x0` |
| `arrhenius` | `A, Ea` (J/mol; x in K) |
| `michaelis` | `Vmax, Km` |
| `custom` | `formula` in `x`, `params`, `start` |

`sigma: "absolute"` takes the uncertainties as known; `"relative"` scales the covariance by reduced χ².

**Annotation:** `id, kind, coords (data|axes|figure), x, y, x2, y2, text, value, unit, digits, style, ha, va, rotation, hidden, on, extra`. `arrow`,
`line`, `rect`, `ellipse`, `bracket` need `x2`, `y2`. `value` prints `text value unit` with the language's number format.

**Part ids** (bundle and hit map): `layer:<id>`, `fit:<id>`, `note:<id>`.

**Values in the report:** `fit-<id>-<param>`, `fit-<id>-<param>-u`, `fit-<id>-r2`, `-r2-adj`, `-rmse`, `-chi2-red`, `-aic`, `-stat-sse`, `-stat-s`,
`-stat-chi2`, `-stat-n`, `-stat-k`, `-stat-dof`, `-corr-<a>-<b>` (first 8 free parameters), `script-<key>`. Tables `fit-<id>`, `data-<table id>`.

## 5. Scripts

A script is **not sandboxed**: once approved it can do what any program of the user can do, and the page must say so.

- It runs only if the SHA-256 of its exact text is in `approved_scripts.json` in the module's outputs folder, which is not part of a
  project. A document cannot bring its own approval. Changing a character needs a new approval.
- It runs in a separate Python process with a time limit (default 30 s, at most 300 s), in an empty temporary folder, and returns JSON and
  image files only.

Namespace: `fig`, `axes` (panel id to matplotlib Axes), `tables` (`{table id: {key: array}}`), `results` (a dict; numbers, texts, lists and
dicts come back in `values`, and numbers become report values), `np`, `plt`, `matplotlib`, `doc`.

Mode `after` receives the drawn figure. Mode `only` receives an empty figure of the document's size. Assigning a new figure to `fig` saves that one.

## 6. Safety summary

- Formulas go only through `labcalc.expr`; no `eval`, attribute access, indexing or lambdas.
- `rc` and `extra` pass a filter, and refused keys are named in `warnings`.
- Tick patterns are a checked printf with one number placeholder.
- Cells, grid points, panels, layers, figure size and dpi are capped (`limits` in `/api/meta`).
- Opening, rendering, exporting, bundling or refreshing a document never runs an unapproved script.
