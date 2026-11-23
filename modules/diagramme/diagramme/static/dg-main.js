/* Diagramme page, part 7: start-up, environments, overview, export, opening files, undo buttons and keys. */
(function (g) {
  "use strict";
  const DG = g.DG, S = DG.S, UI = g.LabUI, C = g.LabCore, { el, t, $ } = DG;
  const MAX_INLINE_DOC = 2_000_000, MAX_CLIENT = 4_900_000;
  let lastClient = null, sizeWarned = false, tableSig = "", loading = null, loadRun = 0;

  // ------------------------------------------------------------------ what happens after a change
  function onDoc(o) {
    DG.Figure.request();
    if (o.struct) {
      DG.Data.render();
      DG.Inspector.render();
      DG.Figure.refreshStart();
      if (lowerOpen()) DG.Figure.renderLower();
    }
    undoButtons();
    DG.Script.sync();
    if (!o.quiet && g.ENVS) g.ENVS.save();
    if (DG.OV && DG.OV.changed && !o.quiet) changedLater();
  }
  const changedLater = DG.debounce(() => { if (DG.OV && DG.OV.changed) DG.OV.changed(); }, 1500);
  function undoButtons() {
    $("#btnUndo").disabled = !S.undo.length;
    $("#btnRedo").disabled = !S.redo.length;
  }
  function onRendered() {
    DG.Inspector.refresh();
    const sig = JSON.stringify(Object.values(S.tables).map((x) => [x.id, x.rows, (x.columns || []).map((c) => c.key + c.name + (c.unit || "")), x.source && x.source.newer, x.source && x.source.version]));
    if (sig !== tableSig) { tableSig = sig; DG.Data.render(); DG.Figure.refreshStart(); if (lowerOpen()) DG.Figure.renderLower(); }
    const n = S.warnings.length;
    const w = $("#warnCount");
    w.hidden = !n;
    w.textContent = t("ui.warnings", { n });
    const off = !S.hitOk;
    $("#hitNote").hidden = !off;
  }
  function warningsPopover(anchor) {
    UI.popover(anchor, el("div.warnpop", S.warnings.map((w) => el("div.warn", w.where ? el("code", w.where + ": ") : null, DG.msg(w)))));
  }

  // ------------------------------------------------------------------ tabs and lower area
  const lowerOpen = () => !$("#lower").hidden;
  function setMid(tab) {
    const script = tab === "script";
    $("#figPane").hidden = script;
    $("#scriptPane").hidden = !script;
    $("#figTools").hidden = script;
    $("#tabFig").classList.toggle("on", !script);
    $("#tabScript").classList.toggle("on", script);
    $("#tabFig").setAttribute("aria-selected", String(!script));
    $("#tabScript").setAttribute("aria-selected", String(script));
    if (!script) setTimeout(() => g.dispatchEvent(new Event("resize")), 0);
  }
  function setLower(open) {
    $("#lower").hidden = !open;
    $("#btnLower").classList.toggle("on", open);
    $("#btnLower").setAttribute("aria-expanded", String(open));
    store.set("lower", open);
    if (open) DG.Figure.renderLower();
  }
  const store = C.store("folio.diagramme.");

  // ------------------------------------------------------------------ export and files
  const FORMATS = [["pdf", "PDF"], ["svg", "SVG"], ["png", "PNG"], ["eps", "EPS"], ["json", "exp.json"], ["template", "exp.template"], ["py", "exp.py"]];
  function exportMenu(anchor) {
    DG.menu(anchor, [
      ...FORMATS.filter(([f]) => S.meta.export_formats.includes(f)).map(([f, l]) => ({ label: /^exp\./.test(l) ? t(l) : l, run: () => doExport(f) })),
    ]);
  }
  async function doExport(format) {
    // the JSON file is the document as it stands, also with a script still waiting for its review
    const doc = format === "json" ? S.doc : DG.serverDoc();
    const j = await C.withBusy(() => DG.api("api/export", { doc, format, lang: DG.lang(), inline: true }, { quiet: true }));
    if (!j || j.error !== undefined) { DG.toast(DG.msg(j) || t("err.server"), true); return; }
    C.download(j.name, DG.unb64(j.base64), { type: j.mime });
    for (const w of (j.warnings || []).slice(0, 3)) DG.toast(DG.msg(w), "info");
  }
  async function openDocFile(file) {
    let raw;
    try { raw = JSON.parse(await g.LabFile.readText(file)); } catch (e) { DG.toast(t("file.bad_json"), true); return; }
    await loadForeign(raw);
  }
  /** A document from a file: normalised by the server; its script waits for a review. */
  async function loadForeign(raw) {
    const j = await C.withBusy(() => DG.api("api/doc/normalise", { doc: raw }, { quiet: true }));
    if (!j || j.error !== undefined || !j.doc) { DG.toast(DG.msg(j) || t("err.server"), true); return; }
    DG.Script.beforeLoad(j.doc, { file: true });
    DG.setDoc(j.doc, { keepUndo: true });
    S.sel = { kind: "figure" };
    S.pick = { table: "", cols: [] };
    await DG.Script.adopt();
    DG.Inspector.render();
    for (const w of (j.warnings || []).slice(0, 3)) DG.toast(DG.msg(w), "info");
    if (S.scriptUi.gated) { setMid("script"); DG.toast(t("script.opened_foreign"), "info"); }
  }
  async function pickFile() {
    const files = await g.LabFile.pick({ accept: ".json" });
    if (files && files[0]) openDocFile(files[0]);
  }
  function onDrop(files) {
    const f = files && files[0];
    if (!f) return;
    if (/\.json$/i.test(f.name)) openDocFile(f); else DG.Data.openFile(f);
  }
  async function newDoc() {
    const busy = S.doc.tables.length || S.doc.panels.some((p) => p.layers.length);
    if (busy && !(await g.LabDialog.confirm(t("file.new_q"), { okLabel: t("file.new") }))) return;
    const j = await DG.api("api/doc/normalise", { doc: DG.emptyDoc() }, { quiet: true });
    if (!j || !j.doc) return;
    DG.Script.beforeLoad(j.doc, {});
    DG.setDoc(j.doc, { keepUndo: true });
    S.sel = { kind: "figure" };
    S.pick = { table: "", cols: [] };
    await DG.Script.adopt();
    DG.Inspector.render();
  }
  function fileMenu(anchor) {
    DG.menu(anchor, [
      { label: t("file.new"), run: newDoc },
      { label: t("file.open"), hint: t("file.open_h"), run: pickFile },
      "-",
      ...(g.ENVS && !g.ENVS.stub && !DG.OV ? [{ label: t("file.envs"), run: () => g.ENVS.dialog() }] : []),
      g.LabIndex && !g.LabIndex.stub ? { label: t("file.index"), run: () => g.LabIndex.browse(C.api, C.toast) } : null,
    ]);
  }

  // ------------------------------------------------------------------ environments
  /** The saved state: {client: {doc, report: {doc}}}. A large document is kept once, in report.doc. */
  async function envApi(path, body, o) {
    if (path === "api/env/client" && body && body.client) {
      if (loading) body = { client: { ...body.client, ...loading } };
      else {
        const size = JSON.stringify(S.doc).length;
        if (size <= MAX_INLINE_DOC) body = { client: { ...body.client, doc: S.doc } };
        if (size > MAX_CLIENT && !sizeWarned) { sizeWarned = true; DG.toast(t("env.too_big"), true); }
        if (size <= MAX_CLIENT) sizeWarned = false;
      }
    }
    const j = await C.api(path, body, o);
    if (j && j.client !== undefined) lastClient = j.client;
    return j;
  }
  /** Opening is asynchronous. Until the new document is in place, a save writes the opened state back, never the old page. */
  async function envLoaded(extra) {
    const c = lastClient || {};
    const run = ++loadRun;
    loading = c;
    const raw = (c.report && c.report.doc) || c.doc || (extra && extra.doc) || null;
    const best = c.doc || raw;
    let doc = null;
    if (best) {
      const j = await DG.api("api/doc/normalise", { doc: best }, { quiet: true });
      if (run !== loadRun) return;
      if (j && j.doc) doc = j.doc;
      else DG.toast(DG.msg(j) || t("err.server"), true);
      // a stored document that cannot be read stays stored: nothing is saved over it
      if (!doc) return;
    } else {
      const j = await DG.api("api/doc/normalise", { doc: DG.emptyDoc() }, { quiet: true });
      if (run !== loadRun) return;
      if (!j || !j.doc) { DG.toast(DG.msg(j) || t("err.server"), true); return; }
      doc = j.doc;
    }
    // the report copy of a waiting script has mode "off"; the mode the file asked for comes back with the review
    if (extra && extra.scriptGated && extra.scriptMode && doc.script && !c.doc) doc.script.mode = extra.scriptMode;
    S.values = extra && Array.isArray(extra.values) ? extra.values : [];
    S.valueLinks = extra && extra.valueLinks && typeof extra.valueLinks === "object" && !Array.isArray(extra.valueLinks) ? extra.valueLinks : {};
    S.published = extra && extra.published && typeof extra.published === "object" && !Array.isArray(extra.published) ? extra.published : {};
    // a script from a file that is still waiting for its review keeps waiting after a reload
    DG.Script.beforeLoad(doc, { file: !!(extra && extra.scriptGated) });
    S.sel = { kind: "figure" };
    S.pick = { table: "", cols: [] };
    tableSig = "";
    S.tables = {};
    DG.setDoc(doc, { quiet: true });
    loading = null;
    await DG.Script.adopt();
    if (run !== loadRun) return;
    DG.Data.render();
    DG.Inspector.render();
    if (DG.OV) setTimeout(() => DG.OV.sync && DG.OV.sync(), 0);
  }
  const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
  /** Every fit result as shareable values, for the overview and for other environments. */
  function catalogue() {
    const out = [];
    for (const p of S.doc.panels) for (const f of p.fits) {
      const r = S.fits[f.id];
      if (!r || !r.params) continue;
      for (const q of r.params) if (num(q.value) !== null) out.push({ sym: `fit_${f.id}_${q.name}`, label: `${q.name} (${t("model." + f.model)})`, value: q.value, unit: "", kind: "", ...(num(q.u) ? { u: q.u, unc: "fit" } : {}) });
      if (r.stats && num(r.stats.r2) !== null) out.push({ sym: `fit_${f.id}_r2`, label: `R² (${t("model." + f.model)})`, value: r.stats.r2, unit: "", kind: "" });
    }
    return out;
  }
  function thumbs() {
    const plots = [];
    for (const p of S.doc.panels) {
      if (plots.length >= 2 || p.kind !== "cartesian") continue;
      const series = [];
      for (const l of p.layers) {
        if (series.length >= 3 || !["line", "scatter", "step", "area"].includes(l.type)) continue;
        const x = DG.table(l.table);
        if (!x) continue;
        const cx = x.columns.find((c) => c.key === l.x), cy = x.columns.find((c) => c.key === l.y);
        if (!cy || !cy.values) continue;
        series.push({ name: l.label || cy.name, x: cx && cx.values ? cx.values : cy.values.map((_, i) => i), y: cy.values });
      }
      if (series.length) plots.push({ title: p.title || "", series });
    }
    return plots;
  }
  function summary() {
    const nL = S.doc.panels.reduce((a, p) => a + p.layers.length, 0);
    const nF = S.doc.panels.reduce((a, p) => a + p.fits.length, 0);
    const title = S.doc.title || (nL ? t("env.sum", { l: nL, f: nF }) : t("env.empty"));
    const tags = S.doc.tables.slice(0, 6).map((x) => x.name);
    const values = g.LabOverview && g.LabOverview.summaryValues ? g.LabOverview.summaryValues(catalogue()) : undefined;
    return { title, tags, plots: thumbs(), ...(values ? { values } : {}) };
  }

  // ------------------------------------------------------------------ language
  function relabel() {
    DG.Figure.relabel();
    DG.Data.render();
    DG.Inspector.render();
    DG.Script.relabel();
    onRendered();
    DG.Figure.request();         // numbers and generated text in the figure follow the language
    if (lowerOpen()) DG.Figure.renderLower();
  }

  // ------------------------------------------------------------------ start
  async function init() {
    if (UI.theme) UI.theme();
    UI.apply();
    S.meta = await DG.api("api/meta");
    if (UI.syncNote) UI.syncNote(S.meta);
    if (!S.meta || S.meta.error !== undefined) { DG.toast(t("err.module") + " " + DG.msg(S.meta), true); return; }
    const first = await DG.api("api/doc/normalise", { doc: DG.emptyDoc() }, { quiet: true });
    S.doc = first.doc;

    UI.langSwitch($("#langSw"));
    UI.apply();
    DG.Figure.mount($("#stage"));
    DG.Data.mount($("#dataCol"));
    DG.Inspector.mount($("#tree"), $("#form"));
    DG.Script.mount($("#scriptPane"));
    DG.Figure.mountLower($("#lowerBody"));
    UI.sizes("diagramme");
    UI.folds("diagramme");
    UI.onLang(relabel);

    DG.on("doc", onDoc);
    DG.on("select", (o) => {
      if (o.focus) S.focusField = o.focus;
      DG.Inspector.render();
      DG.Figure.paint();
      if (S.sel.kind === "fit") DG.Figure.loadFitPoints(S.sel.id);
    });
    DG.on("rendered", onRendered);
    DG.on("pick", () => DG.Figure.refreshStart());
    DG.on("values", () => { if (g.ENVS) g.ENVS.save(); });
    DG.on("open-lower", () => setLower(true));
    DG.on("show-script", () => setMid("script"));

    $("#btnUndo").addEventListener("click", DG.undo);
    $("#btnRedo").addEventListener("click", DG.redo);
    $("#btnFile").addEventListener("click", (e) => fileMenu(e.currentTarget));
    $("#btnExport").addEventListener("click", (e) => exportMenu(e.currentTarget));
    $("#btnLower").addEventListener("click", () => setLower(!lowerOpen()));
    $("#tabFig").addEventListener("click", () => setMid("fig"));
    $("#tabScript").addEventListener("click", () => setMid("script"));
    $("#warnCount").addEventListener("click", (e) => warningsPopover(e.currentTarget));
    g.LabKeys.bind({
      "mod+z": DG.undo, "mod+y": DG.redo, "mod+shift+z": DG.redo,
      escape: () => { if (S.tool !== "select") DG.Figure.setTool("select"); },
      delete: () => DG.Inspector.removeSelected(),
    });
    g.LabFile.drop($("#stage"), { onFiles: onDrop, accept: ".csv,.txt,.tsv,.dat,.xlsx,.xlsm,.json" });
    if (g.Lab) { $("#labBtn").hidden = false; $("#labBtn").addEventListener("click", g.DG_report); }

    g.ENVS = g.LabEnv.create({
      api: envApi, toast: C.toast, label: $("#envName"), keep: [], list: () => [], sel: () => 0,
      reset: () => {}, add: async () => {},
      done: (sel, extra) => { envLoaded(extra).catch((e) => DG.toast((e && e.message) || t("err.server"), true)); },
      extra: () => (loading ? loading.extra || null : {
        values: S.values, valueLinks: S.valueLinks || {}, published: S.published || {}, scriptGated: !!S.scriptUi.gated,
        ...(S.scriptUi.gated && S.doc.script ? { scriptMode: S.doc.script.mode } : {}),
      }),
      summary: () => (loading ? loading.summary || null : summary()),
      report: () => (loading
        ? loading.report || (loading.doc ? { doc: loading.doc, title: loading.doc.title || "" } : null)
        : { doc: DG.serverDoc(), title: S.doc.title || "" }),
    });
    await C.withBusy(() => g.ENVS.open());
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden" && g.ENVS.flush) g.ENVS.flush(true); });

    if (g.LabOverview) {
      DG.OV = g.LabOverview.create({
        api: (p, b) => C.api(p, b), toast: C.toast, module: "diagramme", envs: () => g.ENVS,
        detail: [$("main")], crumbs: $("#crumbs"),
        word: { de: ["Diagramm", "Diagramme"], en: ["Graph", "Graphs"] },
        index: () => g.LabIndex.browse(C.api, C.toast),
        values: { catalogue, version: S.meta.version, apply: async (rows) => { S.incoming = Array.isArray(rows) ? rows : []; DG.Data.syncValueLinks(); DG.Data.render(); } },
        imports: {
          actions: [{ id: "table", label: t("data.take_table"), hint: t("data.dataset_h") }],
          run: async (pick) => { DG.Data.takeDataset(pick); },
        },
        onView: (v) => { if (v === "detail") setTimeout(() => { g.dispatchEvent(new Event("resize")); DG.Figure.request(); }, 0); },
      });
      if (DG.OV) { DG.OV.start(); if (DG.OV.ok) $("#envName").remove(); }
    }
    setLower(!!store.get("lower", false));
    setMid("fig");
    undoButtons();
    DG.Data.render();
    DG.Figure.refreshStart();
    DG.Figure.request();
  }
  init().catch((e) => { console.error(e); C.toast(String((e && e.message) || e), "err"); });
})(window);
