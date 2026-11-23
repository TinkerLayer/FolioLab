"""The browser page: read as text, because the rules it must keep are visible in its source."""
import json
import re
import unittest
from pathlib import Path

from diagramme import doc as D

STATIC = Path(__file__).resolve().parents[1] / "diagramme" / "static"
JS = ("dg-core.js", "dg-types.js", "dg-data.js", "dg-figure.js", "dg-inspector.js", "dg-script.js", "dg-main.js")


def source(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def strings() -> dict:
    text = source("dg-strings.js")
    head = "\nwindow.DG_STR = "
    body = text[text.index(head) + len(head):].rstrip().rstrip(";")
    return json.loads(body)


def code(name: str) -> str:
    """A script without its comments: what it says about itself does not count."""
    text = re.sub(r"/\*.*?\*/", "", source(name), flags=re.S)
    return re.sub(r"(^|\s)//\s.*$", "", text, flags=re.M)


def function_body(text: str, head: str) -> str:
    """The text of one function, by counting braces from its head."""
    start = text.index(head)
    i = text.index("{", start)
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[i:j + 1]
    raise AssertionError(head)


class Languages(unittest.TestCase):
    def test_every_key_has_both_languages(self):
        for key, pair in strings().items():
            self.assertIsInstance(pair, list, key)
            self.assertEqual(len(pair), 2, key)
            self.assertTrue(pair[0].strip(), f"{key}: no German")
            self.assertTrue(pair[1].strip(), f"{key}: no English")

    def test_placeholders_match(self):
        for key, (de, en) in strings().items():
            self.assertEqual(sorted(re.findall(r"\{(\w+)\}", de)), sorted(re.findall(r"\{(\w+)\}", en)), key)

    def test_every_used_key_exists(self):
        known = strings()
        used = set()
        for name in JS:
            used |= set(re.findall(r"""(?<![\w.])t\(\s*"([A-Za-z0-9_. -]+)"\s*[,)]""", source(name)))
        html = source("index.html")
        used |= set(re.findall(r'data-i18n(?:-title|-label|-placeholder)?="([^"]+)"', html))
        used |= set(re.findall(r't\("(rep\.[a-z]+)"', html))
        missing = sorted(k for k in used if k not in known)
        self.assertEqual(missing, [])

    def test_generated_keys_exist(self):
        known = strings()
        groups = {"type.": D.LAYER_TYPES, "model.": D.FIT_MODELS, "op.": D.OPS, "scale.": D.SCALES, "tfmt.": D.TICK_FORMATS,
                  "loc.": D.LEGEND_LOCS, "coord.": D.NOTE_COORDS, "kind.": D.PANEL_KINDS, "tool.": D.NOTE_KINDS,
                  "script.mode_": D.SCRIPT_MODES}
        for prefix, ids in groups.items():
            for x in ids:
                self.assertIn(prefix + x, known)
        for x in ("figures", "tables", "values", "data", "text"):
            self.assertIn("rep." + x, known)

    def test_option_labels_exist(self):
        known = strings()
        types = source("dg-types.js")
        for k in re.findall(r"""\b[nb]\("([a-z_0-9]+)\"""", types):
            self.assertIn("opt." + k, known)
        for block in re.findall(r"""\bs\("([a-z_]+)", \[([^\]]*)\]\)""", types):
            self.assertIn("opt." + block[0], known)
            for v in re.findall(r'"([a-z]+)"', block[1]):
                self.assertIn("optv." + v, known)

    def test_language_goes_to_the_server(self):
        self.assertRegex(source("dg-figure.js"), r'api/render", \{[^}]*lang: DG\.lang\(\)')
        self.assertRegex(source("dg-main.js"), r'api/export", \{[^}]*lang: DG\.lang\(\)')


class Offered(unittest.TestCase):
    def test_every_layer_type_has_family_icon_and_roles(self):
        text = source("dg-types.js")
        fam = text[text.index("DG.FAMILIES"):text.index("DG.ICONS")]
        icons = text[text.index("DG.ICONS"):text.index("DG.ROLES")]
        roles = text[text.index("DG.ROLES"):text.index("const NEED")]
        for x in D.LAYER_TYPES:
            self.assertIn(f'"{x}"', fam, x)
            self.assertRegex(icons, rf"\b{x}:", x)
            self.assertRegex(roles, rf"\b{x}:", x)

    def test_layer_options_are_reachable(self):
        text = source("dg-types.js")
        opts = text[text.index("DG.OPTS"):text.index("DG.OPDEF")]
        for x in D.LAYER_TYPES:
            self.assertRegex(opts, rf"\b{x}:", x)
        for k in ("bins", "density", "cumulative", "histtype", "horizontal", "bw", "fliers", "means", "jitter", "gridsize", "levels", "clabel",
                  "colorbar", "degrees", "autopct", "xmin", "xmax", "dx", "dy", "size_min", "size_max", "offset"):
            self.assertIn(f'"{k}"', opts, k)

    def test_every_operation_is_offered(self):
        text = source("dg-types.js")
        block = text[text.index("DG.OPDEF"):]
        for x in D.OPS:
            self.assertRegex(block, rf"\b{x}:", x)

    def test_fit_models_come_from_the_server_and_have_names(self):
        self.assertIn("S.meta.fit_models.map", source("dg-inspector.js"))
        known = strings()
        for m in D.FIT_MODELS:
            self.assertIn("model." + m, known)

    def test_fit_settings_are_reachable(self):
        text = source("dg-inspector.js")
        for k in ('"degree"', "bounds", '"start"', '"fixed"', '"range"', '"omit"', '"weight"', '"sigma"', '"band.conf"', '"band.pred"', '"band.level"',
                  '"residuals"', '"show_eq"', '"n_curve"', '"formula"'):
            self.assertIn(k, text, k)

    def test_axis_settings_are_reachable(self):
        text = source("dg-inspector.js")
        for k in ("scale_opts.base", "scale_opts.linthresh", "scale_opts.forward", "scale_opts.inverse", "ticks.step", "ticks.count", "ticks.minor",
                  "ticks.format", "ticks.decimals", "ticks.pattern", "ticks.values", "ticks.labels", "ticks.rotation", "ticks.direction", "grid.major",
                  "grid.minor", "grid.color", "grid.lw", "grid.ls", "grid.alpha", "spine.visible", "spine.position", "break.from", "break.to",
                  "break.ratio", "secondary.forward", "secondary.inverse"):
            self.assertIn(f'"{k}"', text, k)

    def test_style_fields_are_reachable(self):
        text = source("dg-inspector.js")
        for k in ("lw", "ms", "alpha", "zorder", "capsize", "elw", "mew", "size", "vmin", "vmax", "color", "facecolor", "edgecolor", "ecolor",
                  "marker", "ls", "cmap", "hatch", "bold", "italic", "fill"):
            self.assertIn(f'"style.{k}"', text, k)

    def test_raw_settings_show_their_warnings(self):
        text = source("dg-inspector.js")
        self.assertIn('kvEditor(fb, "style.rc", "rc"', text)
        self.assertIn('kvEditor(b, "extra", "extra"', text)

    def test_every_export_format(self):
        text = source("dg-main.js")
        for f in ("pdf", "svg", "png", "eps", "json", "template", "py"):
            self.assertIn(f'["{f}"', text, f)


class ScriptSafety(unittest.TestCase):
    def test_approve_true_is_only_in_the_run_click(self):
        all_js = {n: code(n) for n in JS}
        all_js["index.html"] = source("index.html")
        hits = {n: len(re.findall(r"approve\s*[:=]\s*true|\.approve\s*=", s)) for n, s in all_js.items()}
        self.assertEqual(hits.pop("dg-script.js"), 1)
        self.assertEqual(sum(hits.values()), 0, hits)
        body = function_body(source("dg-script.js"), "async function runPressed()")
        self.assertIn("body.approve = true", body)
        self.assertIn("needsReview()", body.split("body.approve")[0])

    def test_run_and_approve_only_from_clicks(self):
        text = code("dg-script.js")
        for fn in ("runPressed", "approvePressed"):
            self.assertEqual(len(re.findall(rf"\b{fn}\b", text)), 2, fn)     # the definition and the button
            self.assertRegex(text, rf'DG\.btn\(t\("script\.[a-z]+"\), {fn},')
        for name in JS:
            if name != "dg-script.js":
                self.assertNotIn("api/script/run", source(name))
                self.assertNotIn("api/script/approve", source(name))

    def test_approval_asks_and_needs_the_shown_text(self):
        body = function_body(source("dg-script.js"), "async function approvePressed()")
        self.assertIn("LabDialog.confirm", body)
        self.assertIn("editor.value !== text", body)

    def test_a_script_from_a_file_is_gated(self):
        text = source("dg-script.js")
        load = function_body(text, "P.beforeLoad = function")
        self.assertIn('ui.origin = has ? "foreign" : "typed"', load)
        self.assertIn("ui.gated = has && !!(o && o.file)", load)
        from_file = function_body(text, "async function fromFile()")
        self.assertIn("ui.gated = true", from_file)
        self.assertIn('ui.origin = "foreign"', from_file)
        self.assertIn("DG.Script.beforeLoad(j.doc, { file: true })", source("dg-main.js"))

    def test_the_server_gets_a_waiting_script_switched_off(self):
        body = function_body(source("dg-core.js"), "DG.serverDoc = function")
        self.assertIn("S.scriptUi.gated", body)
        self.assertIn('mode: "off"', body)
        fig = source("dg-figure.js")
        self.assertIn("doc: DG.serverDoc()", function_body(fig, "async function draw()"))
        self.assertIn("!S.scriptUi.gated", function_body(fig, "async function draw()"))

    def test_an_edit_needs_a_new_approval(self):
        body = function_body(source("dg-script.js"), "function edited()")
        self.assertIn("ui.approved = false", body)

    def test_page_says_not_sandboxed(self):
        known = strings()
        self.assertIn("Sandbox", known["script.warn_h"][0])
        self.assertIn("sandboxed", known["script.warn_h"][1])
        self.assertIn('t("script.warn")', source("dg-script.js"))


class ReportConnection(unittest.TestCase):
    def test_required_parts(self):
        html = source("index.html")
        self.assertIn('src="/lab/sdk.js"', html)
        self.assertLess(html.index("/lab/sdk.js"), html.index("labcore.js"))
        self.assertIn('id="labBtn"', html)
        self.assertRegex(html, r"build:\s*\(\{[^}]*\bview\b")
        self.assertIn("...view", html)
        self.assertIn('module: "diagramme"', html)

    def test_import_window_loads_before_the_overview(self):
        html = source("index.html")
        self.assertLess(html.index("labimport.js"), html.index("laboverview.js"))

    def test_no_external_address(self):
        for name in (*JS, "index.html", "dg.css"):
            self.assertNotRegex(source(name), r"https?://(?!www\.w3\.org)", name)


class Escaping(unittest.TestCase):
    def test_no_html_from_strings(self):
        for name in JS:
            text = source(name)
            self.assertNotIn("innerHTML", text, name)
            self.assertNotIn("insertAdjacentHTML", text, name)
            self.assertNotIn("document.write", text, name)
            self.assertNotRegex(text, r"\beval\(|new Function", name)


if __name__ == "__main__":
    unittest.main()
