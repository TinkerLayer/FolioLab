/* Diagramme page, part 5: the inspector. A tree of the figure on top; below it the settings of the selected object only, with
 * everything rare folded. Every field of the document can be reached here. */
(function (g) {
  "use strict";
  const DG = g.DG, S = DG.S, UI = g.LabUI, { el, t } = DG;
  const I = (DG.Inspector = {});
  let treeHost, formHost, resHost = null, warnHost = null;

  I.mount = function (tree, form) { treeHost = tree; formHost = form; I.render(); };
  I.render = function () { renderTree(); renderForm(); };
  /** After a drawing: new results and warnings, without touching the field being typed in. */
  I.refresh = function () {
    renderTree();
    if (warnHost) fillWarnings();
    if (resHost && S.sel.kind === "fit") fillFitResult();
    if (compareHost) fillCompare();
  };

  // ------------------------------------------------------------------ binding a form to the selected object
  function binder(sel) {
    const tag = `${sel.kind}:${sel.panel || ""}:${sel.id || sel.axis || ""}:`;
    return {
      sel,
      get: (k) => { const o = DG.locate(S.doc, sel); return o ? DG.getPath(o, k) : undefined; },
      set: (k, v, o) => DG.change((d) => { const x = DG.locate(d, sel); if (!x) return false; DG.setPath(x, k, v); return true; }, { key: tag + k, ...(o || {}) }),
      columns: () => {
        const o = DG.locate(S.doc, sel);
        return o && o.table ? DG.columns(o.table) : [];
      },
    };
  }

  // ------------------------------------------------------------------ fields
  const label = (text, ctl, hint) => el("label.f", { title: hint || undefined }, el("span", text), ctl);
  const txt = (d) => (d.l ? t(d.l) : d.k);
  function field(def, b, prefix) {
    const k = (prefix || "") + def.k;
    const v = b.get(k);
    const hint = def.hint ? t(def.hint) : undefined;
    switch (def.t) {
      case "num": {
        const n = el("input", { type: "text", inputmode: "decimal", value: DG.plain(v), placeholder: def.ph || "", "aria-label": txt(def) });
        n.addEventListener("input", () => {
          const s = n.value.trim();
          if (!s) { n.classList.remove("bad"); b.set(k, def.empty === undefined ? undefined : def.empty); return; }
          const x = DG.parse(s);
          n.classList.toggle("bad", x === null);
          if (x !== null) b.set(k, def.int ? Math.round(x) : x);
        });
        return label(txt(def), n, hint);
      }
      case "text": {
        const n = el("input", { type: "text", value: v === null || v === undefined ? "" : String(v), placeholder: def.ph || "", spellcheck: "false", class: def.mono ? "mono" : undefined, "aria-label": txt(def), "data-field": def.k });
        n.addEventListener("input", () => {
          const s = n.value;
          if (def.number) { const x = DG.parse(s); b.set(k, s.trim() === "" ? undefined : x !== null ? x : s.trim()); } else b.set(k, s);
        });
        return label(txt(def), n, hint);
      }
      case "area": {
        const n = el("textarea", { rows: def.rows || 2, spellcheck: "false", "aria-label": txt(def), value: v === null || v === undefined ? "" : String(v), "data-field": def.k });
        n.addEventListener("input", () => b.set(k, n.value));
        return label(txt(def), n, hint);
      }
      case "select": {
        const opts = (def.raw || def.options.map(([x, l]) => [x, t(l)]));
        const list = def.auto ? [["", t("ui.auto")], ...opts] : opts;
        const n = DG.sel(list, v === undefined || v === null ? (def.dflt !== undefined ? def.dflt : "") : v, (x) => {
          b.set(k, x === "" && def.auto ? undefined : x, { struct: !!def.struct });
          if (def.struct) I.render();
        }, { "aria-label": txt(def) });
        return label(txt(def), n, hint);
      }
      case "check": {
        const on = v === undefined || v === null ? !!def.def : !!v;
        const n = el("input", { type: "checkbox", checked: on, onchange: (e) => { b.set(k, e.target.checked, { struct: !!def.struct }); if (def.struct) I.render(); } });
        return el("label.fc", { title: hint || undefined }, n, el("span", txt(def)));
      }
      case "color": return colorField(def, b, k);
      case "column": {
        const cols = b.columns();
        const list = [["", t("ui.none")], ...cols.map((c) => [c.key, DG.colLabel(c)])];
        if (v && !cols.some((c) => c.key === v)) list.push([v, `${v} (${t("ui.missing")})`]);
        const n = DG.sel(list, v || "", (x) => b.set(k, x || undefined, { struct: !!def.struct }), { "aria-label": txt(def) });
        return label(txt(def), n, hint);
      }
      case "columns": {
        const cols = b.columns();
        const cur = Array.isArray(v) ? v : [];
        return el("div.f", el("span", txt(def)), el("div.checks", cols.filter((c) => c.dtype !== "text").map((c) => el("label.fc", el("input", {
          type: "checkbox", checked: cur.includes(c.key),
          onchange: (e) => {
            const now = Array.isArray(b.get(k)) ? b.get(k) : [];
            b.set(k, e.target.checked ? [...now, c.key] : now.filter((q) => q !== c.key));
          },
        }), el("span", c.name)))));
      }
      case "nums": {
        const n = el("input", { type: "text", value: Array.isArray(v) ? v.map(DG.plain).join("; ") : "", placeholder: "0; 1; 2", "aria-label": txt(def) });
        n.addEventListener("input", () => {
          const parts = n.value.split(";").map((s) => s.trim()).filter(Boolean);
          const list = parts.map((s) => DG.parse(s));
          const bad = list.some((x) => x === null);
          n.classList.toggle("bad", bad);
          if (!bad) b.set(k, list);
        });
        return label(txt(def), n, hint);
      }
      case "texts": {
        const n = el("input", { type: "text", value: Array.isArray(v) ? v.join("; ") : "", placeholder: "a; b; c", "aria-label": txt(def) });
        n.addEventListener("input", () => b.set(k, n.value.split(";").map((s) => s.trim())));
        return label(txt(def), n, hint);
      }
      default: return document.createTextNode("");
    }
  }
  function colorField(def, b, k) {
    const v = b.get(k);
    const hex = (s) => (/^#[0-9a-fA-F]{6}$/.test(s || "") ? s : "#000000");
    const pick = el("input", { type: "color", value: hex(v), "aria-label": txt(def) });
    const text = el("input", { type: "text", value: v || "", placeholder: t("ui.auto"), spellcheck: "false", "aria-label": txt(def) });
    pick.addEventListener("input", () => { text.value = pick.value; b.set(k, pick.value); });
    text.addEventListener("input", () => { const s = text.value.trim(); if (/^#[0-9a-fA-F]{6}$/.test(s)) pick.value = s; b.set(k, s || undefined); });
    return label(txt(def), el("span.colorf", pick, text));
  }
  const fields = (defs, b, prefix) => el("div.fields", defs.map((d) => field(d, b, prefix)));
  const fold = (titleKey, id, ...kids) => el("details.fold", { "data-fold": "insp." + id }, el("summary", t(titleKey)), kids);

  // A compact way to write field lists
  const N = (k, l, o) => ({ t: "num", k, l, ...(o || {}) });
  const T = (k, l, o) => ({ t: "text", k, l, ...(o || {}) });
  const C = (k, l, o) => ({ t: "check", k, l, ...(o || {}) });
  const SEL = (k, l, raw, o) => ({ t: "select", k, l, raw, ...(o || {}) });
  const COL = (k, l, o) => ({ t: "color", k, l, ...(o || {}) });
  const COLM = (k, l, o) => ({ t: "column", k, l, ...(o || {}) });
  const tr = (prefix, list) => list.map((v) => [v, t(prefix + v)]);

  // ------------------------------------------------------------------ key/value editors for rc and extra
  function parseLoose(s) {
    const x = s.trim();
    if (x === "true") return true;
    if (x === "false") return false;
    const n = DG.parse(x);
    if (n !== null) return n;
    if (x.startsWith("[")) { try { return JSON.parse(x); } catch (e) { /* stays text */ } }
    return x;
  }
  const showLoose = (v) => (typeof v === "string" ? v : typeof v === "number" ? DG.plain(v) : JSON.stringify(v));
  /** Raw settings. What the server refuses is named in the warnings right here. */
  function kvEditor(b, key, topic, ph) {
    const cur = () => b.get(key) || {};
    const list = el("div.kv");
    const box = el("div");
    const redraw = () => {
      const now = cur();
      list.replaceChildren(...Object.keys(now).map((k) => el("div.kvrow", el("code", k),
        (() => {
          const n = el("input", { type: "text", value: showLoose(now[k]), "aria-label": k, spellcheck: "false" });
          n.addEventListener("input", () => { const c = { ...cur() }; c[k] = parseLoose(n.value); b.set(key, c); });
          return n;
        })(),
        DG.btn("×", () => { const c = { ...cur() }; delete c[k]; b.set(key, c); redraw(); }, "ghost mini", t("ui.remove")))));
    };
    const nk = el("input", { type: "text", placeholder: ph, spellcheck: "false", "aria-label": t("kv.key") });
    const nv = el("input", { type: "text", placeholder: t("kv.value"), spellcheck: "false", "aria-label": t("kv.value") });
    const add = () => {
      const k = nk.value.trim();
      if (!k) return;
      const c = { ...cur() };
      c[k] = parseLoose(nv.value);
      b.set(key, c);
      nk.value = ""; nv.value = "";
      redraw();
      nk.focus();
    };
    nv.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); add(); } });
    redraw();
    box.append(list, el("div.kvrow", nk, nv, DG.btn("+", add, "mini", t("ui.add"))), warnSlot(topic));
    return box;
  }
  const slots = [];
  function warnSlot(topic) {
    const n = el("div.warnslot");
    slots.push({ n, topic });
    fillSlot(n, topic);
    return n;
  }
  function fillSlot(n, topic) {
    const w = DG.warningsFor(topic);
    n.replaceChildren(...w.map((x) => el("div.warn", DG.msg(x))));
  }

  // ------------------------------------------------------------------ tree
  const EYE = ["M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7z", ["c", 12, 12, 3]];
  const EYE_OFF = ["M3 3l18 18", "M10 5.200A9 9 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3 3.800M6.500 6.600C3.700 8.400 2 12 2 12s4 7 10 7a9 9 0 0 0 4.500-1.200"];
  function treeRow(depth, label2, sel, o) {
    o = o || {};
    const active = same(S.sel, sel);
    const warn = o.warn ? DG.warningsFor(o.warn).length : 0;
    const row = el("div.tr" + (active ? ".on" : ""), { style: `padding-left:${4 + depth * 12}px` },
      el("button.tn", { type: "button", onclick: () => DG.select(sel), "aria-current": active ? "true" : undefined, title: label2 }, o.icon ? DG.icon(o.icon, 13) : null, el("span", label2), warn ? el("i.dot", { title: t("ui.warnings", { n: warn }) }) : null),
      o.eye !== undefined ? DG.btn(DG.icon(o.eye ? EYE_OFF : EYE, 13), () => toggleHidden(sel), "ghost mini eye" + (o.eye ? " off" : ""), o.eye ? t("ui.show") : t("ui.hide")) : null);
    return row;
  }
  const same = (a, b) => a.kind === b.kind && (a.panel || "") === (b.panel || "") && (a.id || "") === (b.id || "") && (a.axis || "") === (b.axis || "");
  function toggleHidden(sel) {
    DG.change((d) => { const x = DG.locate(d, sel); if (!x) return false; x.hidden = !x.hidden; return true; }, { struct: true });
  }
  const layerName = (l) => {
    if (l.label) return l.label;
    const tb = l.table ? DG.columns(l.table) : [];
    const nm = (k) => (tb.find((c) => c.key === k) || {}).name || k;
    const y = l.y || (l.ys && l.ys.length ? l.ys.map(nm).join(", ") : "") || l.formula || "";
    return t("type." + l.type) + (y ? " · " + (l.y ? nm(l.y) : y) : "");
  };
  const fitName = (f) => f.label || `${t("model." + f.model)} (${f.layer})`;
  const noteName = (n) => (n.text ? n.text.slice(0, 24) : t("tool." + n.kind));
  function renderTree() {
    if (!treeHost || !S.doc) return;
    const rows = [treeRow(0, t("tree.figure"), { kind: "figure" }, { warn: "rc" })];
    const many = S.doc.panels.length > 1;
    for (const p of S.doc.panels) {
      const isCur = !many || S.sel.panel === p.id;
      rows.push(treeRow(0, (p.title || t("tree.panel")) + (many ? ` (${p.id})` : ""), { kind: "panel", panel: p.id }, { warn: p.id }));
      if (!isCur) continue;
      for (const a of ["x", "y", "y2", "x2", "z"]) {
        if (!p.axes[a]) continue;
        rows.push(treeRow(1, t("tree.axis", { a: a.replace("2", "₂") }), { kind: "axis", panel: p.id, axis: a }));
      }
      for (const l of p.layers) rows.push(treeRow(1, layerName(l), { kind: "layer", panel: p.id, id: l.id }, { icon: DG.ICONS[l.type], eye: !!l.hidden, warn: l.id }));
      for (const f of p.fits) rows.push(treeRow(1, fitName(f), { kind: "fit", panel: p.id, id: f.id }, { icon: ["M3 18c5 0 5-12 9-12s4 12 9 12"], eye: !!f.hidden, warn: f.id }));
      for (const n of p.notes) rows.push(treeRow(1, noteName(n), { kind: "note", panel: p.id, id: n.id }, { eye: !!n.hidden }));
      if (p.layers.length) rows.push(treeRow(1, t("tree.legend"), { kind: "legend", panel: p.id }));
    }
    const addB = DG.btn("+ " + t("tree.add"), (e) => addMenu(e.currentTarget), "sm");
    addB.id = "treeAdd";
    treeHost.replaceChildren(el("div.colhead", el("b", t("insp.title")), addB), el("div.tree", rows));
  }
  function addMenu(anchor) {
    const p = DG.currentPanel(S.doc);
    DG.menu(anchor, [
      { label: t("add.layer"), run: () => pickType() },
      { label: t("add.fit"), disabled: !p.layers.length, run: () => I.addFit() },
      "-",
      { label: t("add.panel"), run: () => { let id = ""; DG.change((d) => { id = DG.Figure.newPanel(d, "cartesian").id; }, { struct: true }); DG.select({ kind: "panel", panel: id }); } },
      { label: t("add.inset"), run: () => addInset() },
    ]);
  }
  function addInset() {
    const cur = DG.currentPanel(S.doc);
    const base = (cur.inset && S.doc.panels.find((x) => x.id === cur.inset.of)) || cur;   // an inset of an inset sits on the main panel
    let id = "";
    DG.change((d) => {
      const p = DG.Figure.newPanel(d, "cartesian", { inset: true });
      p.inset ={ of: base.id, x: 0.58, y: 0.58, w: 0.36, h: 0.36 };
      p.at = { ...base.at };
      id = p.id;
    }, { struct: true });
    DG.select({ kind: "panel", panel: id });
  }
  function pickType() {
    const body = el("div");
    let close = null;
    body.append(DG.Figure.typePicker((x) => { if (DG.Figure.addPlot(x) && close) close(true); }));
    g.LabDialog.open({ title: t("add.layer"), body, ok: null, cancel: t("ui.close"), wide: true, dirty: false, onOpen: (b, ctl) => { close = ctl.close; } });
  }
  const MODEL_FOR = { hist: "gauss", kde: "gauss" };
  I.addFit = function (layerId) {
    const p0 = DG.currentPanel(S.doc);
    const lid = layerId || (S.sel.kind === "layer" ? S.sel.id : (p0.layers.find((l) => !["refline", "refband", "function"].includes(l.type)) || p0.layers[0] || {}).id);
    if (!lid) { DG.toast(t("fit.need_layer"), "info"); return; }
    const hit = DG.findLayer(lid);
    let sel = null;
    DG.change((d) => {
      const p = DG.panel(d, hit.panel.id);
      const id = DG.newId("f", d);
      p.fits.push({ id, layer: lid, model: MODEL_FOR[hit.layer.type] || "linear", degree: 2, start: {}, fixed: {}, bounds: {}, range: [null, null], omit: [], weight: "auto", sigma: "absolute", band: { conf: true, pred: false, level: 0.95 }, style: {} });
      sel = { kind: "fit", panel: p.id, id };
    }, { struct: true });
    DG.select(sel);
  };

  // ------------------------------------------------------------------ form
  let compareHost = null;
  function renderForm() {
    if (!formHost || !S.doc) return;
    slots.length = 0;
    resHost = null; warnHost = null; compareHost = null;
    const sel = S.sel;
    const o = DG.locate(S.doc, sel);
    if (!o) { formHost.replaceChildren(); return; }
    const b = binder(sel);
    warnHost = el("div.warnbox2");
    const body = sel.kind === "figure" ? figureForm(b) : sel.kind === "panel" ? panelForm(b, o) : sel.kind === "axis" ? axisForm(b, o)
      : sel.kind === "layer" ? layerForm(b, o) : sel.kind === "fit" ? fitForm(b, o) : sel.kind === "note" ? noteForm(b, o)
        : sel.kind === "legend" ? legendForm(b) : el("div");
    formHost.replaceChildren(el("div.formhead", el("b", formTitle(sel, o)), headActions(sel, o)), warnHost, body);
    fillWarnings();
    if (compareHost) fillCompare();
    UI.folds("diagramme", formHost);
    if (S.focusField) {
      const n = DG.$(`[data-field="${S.focusField}"]`, formHost);
      S.focusField = "";
      if (n) { n.focus(); if (n.select) n.select(); }
    }
  }
  I.focusField = function (k) {
    if (!formHost) return;
    const n = DG.$(`[data-field="${k}"]`, formHost);
    if (n) { n.focus(); if (n.select) n.select(); }
  };
  function fillWarnings() {
    const sel = S.sel;
    const ids = [sel.id, sel.kind === "panel" ? sel.panel : null].filter(Boolean);
    if (sel.kind === "figure") {
      const known = new Set(["rc", "extra"]);
      for (const p of S.doc.panels) { known.add(p.id); for (const x of [...p.layers, ...p.fits, ...p.notes]) known.add(x.id); }
      for (const x of S.doc.tables) known.add(x.id);
      const list = S.warnings.filter((w) => !w.where || !known.has(w.where) || w.where === "schema");
      warnHost.replaceChildren(...list.map((w) => el("div.warn", DG.msg(w))));
    } else {
      warnHost.replaceChildren(...DG.warningsFor(...ids).map((w) => el("div.warn", DG.msg(w))));
    }
    for (const s of slots) fillSlot(s.n, s.topic);
  }
  function formTitle(sel, o) {
    if (sel.kind === "figure") return t("tree.figure");
    if (sel.kind === "panel") return o.title || t("tree.panel");
    if (sel.kind === "axis") return t("tree.axis", { a: sel.axis.replace("2", "₂") });
    if (sel.kind === "layer") return layerName(o);
    if (sel.kind === "fit") return fitName(o);
    if (sel.kind === "note") return t("tool." + o.kind);
    if (sel.kind === "legend") return t("tree.legend");
    return "";
  }
  function headActions(sel, o) {
    const out = [];
    if (sel.kind === "layer") {
      out.push(DG.btn("↑", () => moveItem("layers", sel, -1), "ghost mini", t("ui.up")), DG.btn("↓", () => moveItem("layers", sel, 1), "ghost mini", t("ui.down")),
        DG.btn("⧉", () => duplicate(sel), "ghost mini", t("ui.duplicate")));
    }
    if (["layer", "fit", "note"].includes(sel.kind)) out.push(DG.btn("🗑︎", () => removeSel(sel), "ghost mini", t("ui.remove")));
    if (sel.kind === "panel" && S.doc.panels.length > 1) out.push(DG.btn("🗑︎", () => removePanel(sel.panel), "ghost mini", t("ui.remove")));
    if (sel.kind === "axis" && ["x2", "y2", "z"].includes(sel.axis)) out.push(DG.btn("🗑︎", () => removeAxis(sel), "ghost mini", t("ui.remove")));
    return el("span.acts", out);
  }
  function moveItem(list, sel, dir) {
    DG.change((d) => {
      const p = DG.panel(d, sel.panel);
      const i = p[list].findIndex((x) => x.id === sel.id), j = i + dir;
      if (i < 0 || j < 0 || j >= p[list].length) return false;
      [p[list][i], p[list][j]] = [p[list][j], p[list][i]];
      return true;
    }, { struct: true });
  }
  function duplicate(sel) {
    let next = null;
    DG.change((d) => {
      const p = DG.panel(d, sel.panel);
      const src = p.layers.find((x) => x.id === sel.id);
      const c = DG.clone(src);
      c.id = DG.newId("l", d);
      p.layers.splice(p.layers.indexOf(src) + 1, 0, c);
      next = { kind: "layer", panel: p.id, id: c.id };
    }, { struct: true });
    DG.select(next);
  }
  function removeSel(sel) {
    DG.change((d) => {
      const p = DG.panel(d, sel.panel);
      if (sel.kind === "layer") { p.layers = p.layers.filter((x) => x.id !== sel.id); p.fits = p.fits.filter((f) => f.layer !== sel.id); }
      if (sel.kind === "fit") p.fits = p.fits.filter((x) => x.id !== sel.id);
      if (sel.kind === "note") p.notes = p.notes.filter((x) => x.id !== sel.id);
    }, { struct: true });
    DG.select({ kind: "panel", panel: sel.panel });
  }
  I.removeSelected = function () { if (["layer", "fit", "note"].includes(S.sel.kind)) removeSel(S.sel); };
  async function removePanel(id) {
    const p = DG.panel(S.doc, id);
    if (p.layers.length && !(await g.LabDialog.confirm(t("panel.remove_q", { n: p.layers.length }), { danger: true, okLabel: t("ui.remove") }))) return;
    DG.change((d) => {
      d.panels = d.panels.filter((x) => x.id !== id);
      for (const x of d.panels) if (x.inset && x.inset.of === id) x.inset = null;
    }, { struct: true });
    DG.select({ kind: "figure" });
  }
  function removeAxis(sel) {
    DG.change((d) => {
      const p = DG.panel(d, sel.panel);
      p.axes[sel.axis] = null;
      const back = (o) => { if (sel.axis === "y2") o.on = o.on === "x2y2" ? "x2" : o.on === "y2" ? "y" : o.on; if (sel.axis === "x2") o.on = o.on === "x2y2" ? "y2" : o.on === "x2" ? "y" : o.on; };
      p.layers.forEach(back);
      p.notes.forEach(back);
    }, { struct: true });
    DG.select({ kind: "panel", panel: sel.panel });
  }

  // ------------------------------------------------------------------ figure
  const SIZES = [["fig.s1", 85, 60], ["fig.s2", 120, 80], ["fig.s3", 160, 100], ["fig.s4", 175, 120], ["fig.s5", 254, 143]];
  function figureForm(b) {
    const title = el("input", { type: "text", value: S.doc.title || "", maxlength: 160, "aria-label": t("fig.title") });
    title.addEventListener("input", () => DG.change((d) => { d.title = title.value; }, { key: "doc.title" }));
    const fb = binder({ kind: "figure" });
    const sizeBtns = el("div.btnrow", SIZES.map(([l, w, h]) => DG.btn(t(l), () => {
      DG.change((d) => { d.figure.width_mm = w; d.figure.height_mm = h; }, { struct: true });
      I.render();
    }, "sm", `${w} × ${h} mm`)));
    compareHost = el("div");
    return el("div",
      label(t("fig.title"), title),
      el("div.grid2", field(N("width_mm", "fig.width"), fb), field(N("height_mm", "fig.height"), fb)),
      sizeBtns,
      DG.Figure.styleControls(),
      el("div.grid2", field(T("style.font", "fig.font", { hint: "fig.font_h" }), fb), field(N("style.font_pt", "fig.font_pt"), fb)),
      fold("fold.export", "fig-export", field(N("dpi", "fig.dpi", { int: true }), fb)),
      fold("fold.grid", "fig-grid", el("div.grid2",
        field(N("grid.rows", "grid.rows", { int: true }), fb), field(N("grid.cols", "grid.cols", { int: true }), fb),
        field(N("grid.wspace", "grid.wspace"), fb), field(N("grid.hspace", "grid.hspace"), fb)),
      field({ t: "nums", k: "grid.width_ratios", l: "grid.wr" }, fb), field({ t: "nums", k: "grid.height_ratios", l: "grid.hr" }, fb),
      field(C("letters", "fig.letters"), fb)),
      fold("fold.compare", "fig-compare", compareHost),
      fold("fold.rc", "fig-rc", el("p.hint", t("kv.rc_h")), kvEditor(fb, "style.rc", "rc", "axes.linewidth")),
    );
  }
  /** All fits side by side: which model describes the same data best. */
  function fillCompare() {
    const list = [];
    for (const p of S.doc.panels) for (const f of p.fits) { const r = S.fits[f.id]; if (r && r.stats) list.push({ f, r }); }
    if (!list.length) { compareHost.replaceChildren(el("p.hint", t("fit.compare_none"))); return; }
    const best = {};
    for (const { f, r } of list) if (r.stats.aic !== null && (best[f.layer] === undefined || r.stats.aic < best[f.layer])) best[f.layer] = r.stats.aic;
    compareHost.replaceChildren(el("div.tablewrap", el("table.mini",
      el("thead", el("tr", ["fit.c_fit", "fit.c_layer", "R²", "R²adj", "RMSE", "AIC", "ΔAIC"].map((h) => el("th", h.startsWith("fit.") ? t(h) : h)))),
      el("tbody", list.map(({ f, r }) => el("tr", el("td", el("button.linkb", { type: "button", onclick: () => DG.select({ kind: "fit", panel: S.doc.panels.find((p) => p.fits.includes(f)).id, id: f.id }) }, fitName(f))),
        el("td", { "data-lab-plain": true }, f.layer), el("td.num", { "data-lab-key": DG.fitKey(f.id, "r2") }, DG.fmt(r.stats.r2, 5)), el("td.num", { "data-lab-key": DG.fitKey(f.id, "r2_adj") }, DG.fmt(r.stats.r2_adj, 5)), el("td.num", { "data-lab-key": DG.fitKey(f.id, "rmse") }, DG.fmt(r.stats.rmse, 4)),
        el("td.num", { "data-lab-key": DG.fitKey(f.id, "aic") }, DG.fmt(r.stats.aic, 5)), el("td.num", r.stats.aic === null ? {} : {
          "data-lab-label": "ΔAIC", "data-lab-eq": "\\Delta\\mathrm{AIC} = \\mathrm{AIC} - \\mathrm{AIC}_{\\min}",
          "data-lab-eqn": `\\Delta\\mathrm{AIC} = ${DG.tex(r.stats.aic)} - ${best[f.layer] < 0 ? `(${DG.tex(best[f.layer])})` : DG.tex(best[f.layer])} = ${DG.tex(r.stats.aic - best[f.layer], 3)}`,
        }, r.stats.aic === null ? "" : DG.fmt(r.stats.aic - best[f.layer], 3))))))));
  }

  // ------------------------------------------------------------------ panel
  function panelForm(b, p) {
    const others = S.doc.panels.filter((x) => x.id !== p.id).map((x) => [x.id, x.title || x.id]);
    const kids = [
      field(T("title", "panel.title"), b),
      el("div.grid2", field(SEL("kind", "panel.kind", tr("kind.", S.meta.panel_kinds), { struct: true }), b), field(SEL("aspect", "panel.aspect", tr("aspect.", ["auto", "equal"])), b)),
    ];
    if (p.kind === "3d") kids.push(el("div.grid2", field(N("view.elev", "panel.elev"), b), field(N("view.azim", "panel.azim"), b)));
    kids.push(el("div.btnrow",
      DG.btn("+ " + t("add.layer"), () => pickType(), "sm"),
      p.layers.length ? DG.btn("+ " + t("add.fit"), () => I.addFit(), "sm") : null,
      p.kind === "cartesian" && !p.axes.y2 ? DG.btn("+ y₂", () => addAxis(p.id, "y2"), "sm", t("axis.add_y2")) : null,
      p.kind === "cartesian" && !p.axes.x2 ? DG.btn("+ x₂", () => addAxis(p.id, "x2"), "sm", t("axis.add_x2")) : null));
    kids.push(fold("fold.layout", "panel-layout", el("div.grid2",
      field(N("at.row", "panel.row", { int: true }), b), field(N("at.col", "panel.col", { int: true }), b),
      field(N("at.rowspan", "panel.rowspan", { int: true }), b), field(N("at.colspan", "panel.colspan", { int: true }), b)),
    others.length ? el("div.grid2", field(SEL("share.x", "panel.sharex", others, { auto: true }), b), field(SEL("share.y", "panel.sharey", others, { auto: true }), b)) : null));
    if (p.inset) {
      kids.push(fold("fold.inset", "panel-inset", field(SEL("inset.of", "panel.inset_of", others), b), el("div.grid2",
        field(N("inset.x", "panel.ix"), b), field(N("inset.y", "panel.iy"), b), field(N("inset.w", "panel.iw"), b), field(N("inset.h", "panel.ih"), b))));
    }
    return el("div", kids);
  }
  function addAxis(pid, a) {
    DG.change((d) => { DG.panel(d, pid).axes[a] = {}; }, { struct: true });
    DG.select({ kind: "axis", panel: pid, axis: a });
  }

  // ------------------------------------------------------------------ axis
  const LS = () => (S.meta.linestyles || []).filter(Boolean).map((v) => [v, v]);
  function axisForm(b, a) {
    const sc = a.scale || "linear";
    const pos = (a.spine && a.spine.position) || null;
    const posKind = pos === "zero" || pos === "center" ? pos : pos && typeof pos === "object" ? Object.keys(pos)[0] || "" : "";
    const posVal = pos && typeof pos === "object" ? Object.values(pos)[0] : undefined;
    const posNum = el("input", { type: "text", value: DG.plain(posVal), hidden: !["data", "axes", "outward"].includes(posKind), "aria-label": t("axis.spine_at") });
    const setPos = (kind, s) => {
      if (kind === "zero" || kind === "center") b.set("spine.position", kind);
      else if (!kind) b.set("spine.position", null);
      else { const v = DG.parse(s === undefined ? posNum.value : s); b.set("spine.position", { [kind]: v === null ? 0 : v }); }
    };
    const posSel = DG.sel([["", t("ui.auto")], ...tr("spos.", ["zero", "center", "data", "axes", "outward"])], posKind, (k) => { posNum.hidden = !["data", "axes", "outward"].includes(k); setPos(k); });
    posNum.addEventListener("input", () => setPos(posSel.value, posNum.value));
    const needBase = ["log", "symlog"].includes(sc);
    return el("div",
      el("div.grid2", field(T("label", "axis.label"), b), field(T("unit", "axis.unit"), b)),
      el("div.grid2", field(N("min", "axis.min", { ph: t("ui.auto") }), b), field(N("max", "axis.max", { ph: t("ui.auto") }), b)),
      el("div.grid2", field(SEL("scale", "axis.scale", tr("scale.", S.meta.scales), { struct: true }), b), field(C("reverse", "axis.reverse"), b)),
      needBase ? el("div.grid2", field(N("scale_opts.base", "axis.base"), b), sc === "symlog" ? field(N("scale_opts.linthresh", "axis.linthresh"), b) : null) : null,
      sc === "custom" ? el("div", el("p.hint", t("axis.custom_h")), field(T("scale_opts.forward", "axis.forward", { mono: true, ph: "sqrt(x)" }), b), field(T("scale_opts.inverse", "axis.inverse", { mono: true, ph: "x**2" }), b)) : null,
      fold("fold.ticks", "axis-ticks",
        el("div.grid2", field(N("ticks.step", "ticks.step", { ph: t("ui.auto") }), b), field(N("ticks.count", "ticks.count", { int: true }), b),
          field(N("ticks.minor", "ticks.minor", { int: true }), b), field(SEL("ticks.direction", "ticks.direction", tr("tdir.", ["in", "out", "inout"]), { auto: true }), b)),
        el("div.grid2", field(SEL("ticks.format", "ticks.format", tr("tfmt.", S.meta.tick_formats), { struct: true }), b), field(N("ticks.decimals", "ticks.decimals", { int: true }), b)),
        a.ticks && a.ticks.format === "printf" ? field(T("ticks.pattern", "ticks.pattern", { mono: true, ph: "%.2f", hint: "ticks.pattern_h" }), b) : null,
        field(N("ticks.rotation", "ticks.rotation"), b),
        field({ t: "nums", k: "ticks.values", l: "ticks.values" }, b), field({ t: "texts", k: "ticks.labels", l: "ticks.labels" }, b)),
      fold("fold.grid_lines", "axis-grid",
        el("div.grid2", field(C("grid.major", "grid.major"), b), field(C("grid.minor", "grid.minor"), b)),
        field(COL("grid.color", "style.color"), b),
        el("div.grid2", field(N("grid.lw", "style.lw"), b), field(SEL("grid.ls", "style.ls", LS(), { auto: true }), b)), field(N("grid.alpha", "style.alpha"), b)),
      fold("fold.spine", "axis-spine", field(C("visible", "axis.visible", { def: true }), b), field(C("spine.visible", "axis.spine", { def: true }), b),
        el("div.grid2", label(t("axis.spine_pos"), posSel), label(t("axis.spine_at"), posNum))),
      fold("fold.break", "axis-break", el("p.hint", t("axis.break_h")),
        el("div.grid2", field(N("break.from", "axis.break_from"), b), field(N("break.to", "axis.break_to"), b)), field(N("break.ratio", "axis.break_ratio"), b)),
      ["x", "y"].includes(b.sel.axis) ? fold("fold.secondary", "axis-sec", el("p.hint", t("axis.sec_h")),
        field(T("secondary.forward", "axis.forward", { mono: true, ph: "1/x" }), b), field(T("secondary.inverse", "axis.inverse", { mono: true, ph: "1/x" }), b)) : null,
    );
  }

  // ------------------------------------------------------------------ layer
  const STYLE_MAIN = () => [COL("style.color", "style.color"), N("style.lw", "style.lw"), SEL("style.ls", "style.ls", LS(), { auto: true }),
    SEL("style.marker", "style.marker", (S.meta.markers || []).filter(Boolean).map((v) => [v, v]), { auto: true }), N("style.ms", "style.ms"), N("style.alpha", "style.alpha")];
  const STYLE_MORE = () => [COL("style.facecolor", "style.facecolor"), COL("style.edgecolor", "style.edgecolor"), COL("style.ecolor", "style.ecolor"),
    N("style.mew", "style.mew"), N("style.elw", "style.elw"), N("style.capsize", "style.capsize"), N("style.zorder", "style.zorder"), N("style.size", "style.size"),
    SEL("style.cmap", "style.cmap", DG.CMAPS.map((v) => [v, v]), { auto: true }), N("style.vmin", "style.vmin"), N("style.vmax", "style.vmax"),
    T("style.hatch", "style.hatch", { ph: "/// xx ..", hint: "style.hatch_h" }), C("style.bold", "style.bold"), C("style.italic", "style.italic"), C("style.fill", "style.fill")];
  const ROLE_LABEL = { x: "role.x", y: "role.y", y2: "role.y2", z: "role.z", u: "role.u", v: "role.v", labels: "role.labels", color_by: "role.color_by", size_by: "role.size_by", ys: "role.ys" };
  function layerForm(b, l) {
    const roles = DG.ROLES[l.type] || [];
    const tabs = S.doc.tables.map((x) => [x.id, x.name]);
    const kids = [];
    kids.push(el("div.grid2",
      field(SEL("type", "layer.type", S.meta.layer_types.map((x) => [x, t("type." + x)]), { struct: true }), b),
      roles.length ? field(SEL("table", "layer.table", tabs, { struct: true }), b) : null));
    if (l.type === "function") kids.push(formulaField(b, "formula", "layer.formula", ["x"]));
    if (roles.length) {
      kids.push(el("div.grid2", roles.filter((r) => r !== "ys").map((r) => field(COLM(r, ROLE_LABEL[r]), b))));
      if (roles.includes("ys")) kids.push(field({ t: "columns", k: "ys", l: "role.ys" }, b));
    }
    const optDefs = DG.OPTS[l.type] || [];
    if (optDefs.length) kids.push(el("div.grid2", optDefs.map((d) => field(d, b, "opts."))));
    const onOpts = [["y", t("on.y")]];
    const hp = DG.panel(S.doc, b.sel.panel);
    if (hp.axes.y2) onOpts.push(["y2", t("on.y2")]);
    if (hp.axes.x2) onOpts.push(["x2", t("on.x2")]);
    if (hp.axes.x2 && hp.axes.y2) onOpts.push(["x2y2", t("on.x2y2")]);
    kids.push(el("div.grid2", field(T("label", "layer.label"), b), onOpts.length > 1 ? field(SEL("on", "layer.on", onOpts), b) : null));
    kids.push(fold("fold.style", "layer-style", el("div.grid2", STYLE_MAIN().map((d) => field(d, b))),
      el("details.fold.sub", { "data-fold": "insp.layer-style2" }, el("summary", t("fold.more")), el("div.grid2", STYLE_MORE().map((d) => field(d, b))))));
    if (roles.length) kids.push(fold("fold.err", "layer-err", errBlock(b, "x"), errBlock(b, "y")));
    if (roles.length) kids.push(fold("fold.ops", "layer-ops", opsEditor(b, l)));
    if (roles.length) kids.push(fold("fold.filter", "layer-filter", el("p.hint", t("layer.where_h")), formulaField(b, "where", "layer.where", null)));
    kids.push(fold("fold.extra", "layer-extra", el("p.hint", t("kv.extra_h")), kvEditor(b, "extra", "extra", "linewidth")));
    if (roles.length) kids.push(el("div.btnrow", DG.btn("+ " + t("add.fit"), () => I.addFit(l.id), "sm")));
    return el("div", kids);
  }
  /** A formula field with a live check. allowed: names that may be used besides the columns; null = columns only. */
  function formulaField(b, key, labelKey, allowed) {
    const n = el("input", { type: "text", class: "mono", spellcheck: "false", value: b.get(key) || "", "aria-label": t(labelKey) });
    const state = el("div.check", { role: "status" });
    let seq = 0;
    const run = DG.debounce(async () => {
      const text = n.value.trim(), my = ++seq;
      if (!text) { state.className = "check"; state.textContent = ""; return; }
      const j = await DG.api("api/formula/check", { formula: text }, { quiet: true });
      if (my !== seq || !j) return;
      if (!j.ok) { state.className = "check bad"; state.textContent = DG.msg(j); return; }
      const cols = b.columns();
      const ok = new Set([...(allowed || []), ...cols.flatMap((c) => [c.key, c.name])]);
      const unknown = (j.names || []).filter((x) => !ok.has(x));
      state.className = "check " + (unknown.length ? "bad" : "good");
      state.textContent = unknown.length ? t("data.f_unknown", { n: unknown.join(", ") }) : t("data.f_ok");
    }, 180);
    n.addEventListener("input", () => { b.set(key, n.value); run(); });
    if (n.value) run();
    return el("div", label(t(labelKey), n), state);
  }
  function errBlock(b, axis) {
    const kind = b.get(`err.${axis}.kind`) || "none";
    const host = el("div");
    const draw = () => {
      const k = b.get(`err.${axis}.kind`) || "none";
      const kids = [];
      if (k === "const") kids.push(el("div.grid2", field(N(`err.${axis}.value`, "err.value"), b), field(C(`err.${axis}.relative`, "err.relative"), b)));
      if (k === "col") kids.push(field(COLM(`err.${axis}.col`, "err.col"), b));
      if (k === "asym") kids.push(el("div.grid2", field(COLM(`err.${axis}.minus`, "err.minus"), b), field(COLM(`err.${axis}.plus`, "err.plus"), b)));
      host.replaceChildren(...kids);
    };
    const s = DG.sel(tr("errk.", ["none", "const", "col", "asym", "u"]), kind, (v) => { b.set(`err.${axis}.kind`, v); draw(); });
    draw();
    return el("div", label(t("err." + axis), s), host);
  }
  function opsEditor(b, l) {
    const host = el("div.ops");
    const draw = () => {
      const ops = b.get("ops") || [];
      host.replaceChildren(...ops.map((o, i) => {
        const defs = DG.OPDEF[o.op] || [];
        const ob = { ...b, columns: b.columns, get: (k) => b.get(`ops.${i}.${k}`), set: (k, v, q) => b.set(`ops.${i}.${k}`, v, q) };
        return el("div.opcard", el("div.ophead", el("b", `${i + 1}. ${t("op." + o.op)}`), el("span.acts",
          DG.btn("↑", () => shift(i, -1), "ghost mini", t("ui.up")), DG.btn("↓", () => shift(i, 1), "ghost mini", t("ui.down")),
          DG.btn("×", () => { b.set("ops", ops.filter((_, q) => q !== i), { key: "" }); draw(); }, "ghost mini", t("ui.remove")))),
        defs.length ? el("div.grid2", defs.map((d) => field(d, ob))) : null);
      }));
    };
    const shift = (i, dir) => {
      const ops = (b.get("ops") || []).slice(), j = i + dir;
      if (j < 0 || j >= ops.length) return;
      [ops[i], ops[j]] = [ops[j], ops[i]];
      b.set("ops", ops, { key: "" });
      draw();
    };
    const add = DG.sel([["", t("op.add")], ...S.meta.ops.map((x) => [x, t("op." + x)])], "", (v) => {
      if (!v) return;
      b.set("ops", [...(b.get("ops") || []), { op: v, ...(DG.OPDEFAULT[v] || {}) }], { key: "" });
      add.value = "";
      draw();
    }, { "aria-label": t("op.add") });
    draw();
    return el("div", el("p.hint", t("op.hint")), host, add);
  }

  // ------------------------------------------------------------------ fit
  function paramNames(f) {
    const r = S.fits[f.id];
    if (f.model === "custom") return f.params || [];
    if (f.model === "poly") return Array.from({ length: (f.degree === undefined ? 2 : f.degree) + 1 }, (_, i) => "c" + i);
    if (r && r.model === f.model && r.params && r.params.length) return r.params.map((p) => p.name);
    const m = S.meta.fit_params[f.model];
    return m ? m.params : [];
  }
  function fitForm(b, f) {
    const hp = DG.panel(S.doc, b.sel.panel);
    const layers = hp.layers.map((l) => [l.id, layerName(l)]);
    resHost = el("div.fitres");
    const kids = [
      el("div.grid2", field(SEL("model", "fit.model", S.meta.fit_models.map((x) => [x, t("model." + x)]), { struct: true }), b),
        field(SEL("layer", "fit.layer", layers, { struct: true }), b)),
    ];
    if (f.model === "poly") kids.push(field(N("degree", "fit.degree", { int: true }), b));
    if (f.model === "custom") kids.push(customFormula(b, f));
    kids.push(resHost);
    kids.push(el("div.grid2", field(C("show_eq", "fit.show_eq"), b), field(C("residuals", "fit.residuals"), b)));
    kids.push(fold("fold.params", "fit-params", el("p.hint", t("fit.params_h")), paramsTable(b, f)));
    kids.push(fold("fold.points", "fit-points", rangeBlock(b, f)));
    kids.push(fold("fold.weights", "fit-weights", el("div.grid2",
      field(SEL("weight", "fit.weight", tr("weight.", ["auto", "none", "y"])), b),
      field(SEL("sigma", "fit.sigma", tr("sigma.", ["absolute", "relative"])), b)), el("p.hint", t("fit.sigma_h"))));
    kids.push(fold("fold.bands", "fit-bands", el("div.grid2", field(C("band.conf", "fit.conf", { def: true }), b), field(C("band.pred", "fit.pred"), b)), field(N("band.level", "fit.level"), b)));
    kids.push(fold("fold.style", "fit-style", field(T("label", "layer.label"), b), el("div.grid2", STYLE_MAIN().map((d) => field(d, b))), field(N("n_curve", "fit.n_curve", { int: true }), b)));
    setTimeout(fillFitResult, 0);
    return el("div", kids);
  }
  function customFormula(b, f) {
    const n = el("input", { type: "text", class: "mono", spellcheck: "false", value: f.formula || "", placeholder: "A*exp(-x/tau)+c", "aria-label": t("fit.formula") });
    const state = el("div.check", { role: "status" });
    let seq = 0;
    const run = DG.debounce(async () => {
      const text = n.value.trim(), my = ++seq;
      if (!text) { state.className = "check"; state.textContent = ""; return; }
      const j = await DG.api("api/formula/check", { formula: text }, { quiet: true });
      if (my !== seq || !j) return;
      if (!j.ok) { state.className = "check bad"; state.textContent = DG.msg(j); return; }
      const names = (j.names || []).filter((x) => x !== "x");
      if (!names.length) { state.className = "check bad"; state.textContent = t("fit.need_params"); return; }
      state.className = "check good";
      state.textContent = t("fit.custom_ok", { p: names.join(", ") });
      if (JSON.stringify(names) !== JSON.stringify(b.get("params") || [])) { b.set("params", names, { struct: true }); I.render(); }
    }, 220);
    n.addEventListener("input", () => { b.set("formula", n.value); run(); });
    if (n.value) run();
    return el("div", label(t("fit.formula"), n), state);
  }
  function paramsTable(b, f) {
    const names = paramNames(f);
    if (!names.length) return el("p.hint", t("fit.no_params"));
    const num = (key, val, onset) => {
      const n = el("input", { type: "text", value: DG.plain(val), "aria-label": key });
      n.addEventListener("input", () => {
        const s = n.value.trim();
        const x = s ? DG.parse(s) : null;
        n.classList.toggle("bad", !!s && x === null);
        if (!s || x !== null) onset(s ? x : undefined);
      });
      return n;
    };
    const setBound = (name, i, x) => {
      const cur = { ...(b.get("bounds") || {}) };
      const pair = [...(cur[name] || [null, null])];
      pair[i] = x === undefined ? null : x;
      if (pair[0] === null && pair[1] === null) delete cur[name]; else cur[name] = pair;
      b.set("bounds", cur);
    };
    const setIn = (key, name, x) => { const cur = { ...(b.get(key) || {}) }; if (x === undefined) delete cur[name]; else cur[name] = x; b.set(key, cur); };
    return el("div.tablewrap", el("table.mini.params",
      el("thead", el("tr", ["fit.p_name", "fit.p_start", "fit.p_fixed", "fit.p_lo", "fit.p_hi"].map((h) => el("th", t(h))))),
      el("tbody", names.map((name) => {
        const bd = (f.bounds || {})[name] || [null, null];
        return el("tr", el("td", el("code", name)),
          el("td", num("start " + name, (f.start || {})[name], (x) => setIn("start", name, x))),
          el("td", num("fixed " + name, (f.fixed || {})[name], (x) => setIn("fixed", name, x))),
          el("td", num("lo " + name, bd[0], (x) => setBound(name, 0, x))),
          el("td", num("hi " + name, bd[1], (x) => setBound(name, 1, x))));
      }))));
  }
  function rangeBlock(b, f) {
    const rng = f.range || [null, null];
    const mk = (i, key) => {
      const n = el("input", { type: "text", value: DG.plain(rng[i]), placeholder: t("ui.auto"), "aria-label": t(key) });
      n.addEventListener("input", () => {
        const s = n.value.trim(), x = s ? DG.parse(s) : null;
        n.classList.toggle("bad", !!s && x === null);
        if (s && x === null) return;
        const r = [...(b.get("range") || [null, null])];
        r[i] = s ? x : null;
        b.set("range", r);
      });
      return label(t(key), n);
    };
    const omit = f.omit || [];
    return el("div", el("div.grid2", mk(0, "fit.from"), mk(1, "fit.to")),
      el("p.hint", t("fit.omit_h")),
      omit.length ? el("div.omits", el("span", { "data-lab-plain": true }, t("fit.omitted", { n: omit.length })), el("code", omit.slice(0, 30).map((r) => r + 1).join(", ") + (omit.length > 30 ? " …" : "")),
        DG.btn(t("fit.omit_clear"), () => { b.set("omit", [], { struct: true, key: "" }); I.render(); }, "sm")) : null);
  }
  function fillFitResult() {
    if (!resHost || S.sel.kind !== "fit") return;
    const f = DG.locate(S.doc, S.sel);
    if (!f) return;
    const r = S.fits[f.id];
    if (!r) { resHost.replaceChildren(el("p.hint", t("fit.waiting"))); return; }
    if (r.error) { resHost.replaceChildren(el("div.errbox", DG.msg(r.error) || DG.msg(r))); return; }
    const sg = 5;
    const stats = r.stats || {};
    const params = el("table.mini.resp", el("tbody", (r.params || []).map((p) => el("tr",
      el("td", el("code", p.name)),
      el("td.num", { "data-lab-key": DG.fitKey(f.id, p.name) }, DG.fmt(p.value, sg)),
      el("td.num.dim", { "data-lab-key": p.u === null || p.u === undefined ? undefined : DG.fitKey(f.id, p.name) + "-u" }, p.u === null || p.u === undefined ? (p.fixed ? t("fit.fixed") : "") : "± " + DG.fmt(p.u, 3)),
      el("td", p.at_bound ? el("span.tag.warn", t("fit.at_bound")) : null)))));
    const statCell = (l, v, key) => el("div.st", el("span", l), el("b", { "data-lab-key": DG.fitKey(f.id, key) }, v === null || v === undefined ? "–" : DG.fmt(v, 5)));
    const grid = el("div.stats", statCell("R²", stats.r2, "r2"), statCell("R²adj", stats.r2_adj, "r2_adj"), statCell("RMSE", stats.rmse, "rmse"), statCell("n", stats.n, "stat-n"));
    const more = el("details.fold.sub", { "data-fold": "insp.fit-stats" }, el("summary", t("fit.more_stats")),
      el("div.stats", statCell("k", stats.k, "stat-k"), statCell("dof", stats.dof, "stat-dof"), statCell("SSE", stats.sse, "stat-sse"), statCell("s", stats.s, "stat-s"), statCell("χ²", stats.chi2, "stat-chi2"), statCell("χ²red", stats.chi2_red, "chi2_red"), statCell("AIC", stats.aic, "aic")),
      corrTable(r, f.id),
      el("div.btnrow", DG.btn(t("fit.copy"), () => g.LabCore.copy(JSON.stringify(r, null, 1)), "sm"), g.LabIndex && !g.LabIndex.stub ? DG.btn(t("fit.to_index"), () => toIndex(f, r), "sm") : null));
    resHost.replaceChildren(...[
      el("div.eq", { title: r.equation || "" }, r.equation || ""),
      r.converged === false ? el("div.warn", t("fit.no_conv")) : null,
      ...(r.warnings || []).map((w) => el("div.warn", DG.msg(w))),
      params, grid, more].filter(Boolean));
    UI.folds("diagramme", resHost);
  }
  function corrTable(r, fid) {
    const c = r.cov;
    if (!c || !c.params || c.params.length < 2 || !c.matrix) return document.createTextNode("");
    const n = Math.min(c.params.length, 8);
    const cell = (i, j) => {
      const d = Math.sqrt(c.matrix[i][i] * c.matrix[j][j]);
      return d > 0 && Number.isFinite(c.matrix[i][j]) ? c.matrix[i][j] / d : null;
    };
    return el("div.tablewrap", el("div.dim", t("fit.corr")), el("table.mini", el("thead", el("tr", el("th"), c.params.slice(0, n).map((p) => el("th", p)))),
      el("tbody", c.params.slice(0, n).map((p, i) => el("tr", el("th", p), c.params.slice(0, n).map((_, j) => {
        const v = cell(i, j);
        const mark = i === j ? { "data-lab-plain": true } : { "data-lab-key": DG.fitKey(fid, `corr-${DG.slug(c.params[Math.min(i, j)])}-${DG.slug(c.params[Math.max(i, j)])}`) };
        return el("td.num" + (i !== j && v !== null && Math.abs(v) > 0.95 ? ".hot" : ""), mark, v === null ? "" : DG.fmt(v, 3));
      }))))));
  }
  function toIndex(f, r) {
    const entries = (r.params || []).map((p) => ({
      key: `fit-${f.id}-${p.name}`, label: `${p.name} (${t("model." + f.model)})`,
      quantity: { value: p.value, unit: "", ...(p.u !== null && p.u !== undefined ? { u: p.u } : {}) }, type: "fit",
      conditions: {}, source: { module: "diagramme", fit: f.id }, provenance: { model: f.model, r2: r.stats ? r.stats.r2 : null },
    }));
    g.LabIndex.addMany(DG.api, DG.toast, entries, fitName(f));
  }

  // ------------------------------------------------------------------ annotation
  function noteForm(b, n) {
    const two = ["arrow", "line", "rect", "ellipse", "bracket"].includes(n.kind);
    const hp = DG.panel(S.doc, b.sel.panel);
    const onOpts = [["y", t("on.y")]];
    if (hp.axes.y2) onOpts.push(["y2", t("on.y2")]);
    if (hp.axes.x2) onOpts.push(["x2", t("on.x2")]);
    if (hp.axes.x2 && hp.axes.y2) onOpts.push(["x2y2", t("on.x2y2")]);
    const place = [SEL("coords", "note.coords", tr("coord.", S.meta.note_coords)), N("x", "note.x"), N("y", "note.y")];
    if (two) place.push(N("x2", "note.x2"), N("y2", "note.y2"));
    const kids = [];
    if (n.kind !== "rect" && n.kind !== "ellipse" && n.kind !== "line") kids.push(field({ t: "area", k: "text", l: "note.text", rows: 2 }, b));
    if (n.kind === "value") kids.push(el("div.grid3", field(N("value", "note.value"), b), field(T("unit", "note.unit"), b), field(N("digits", "note.digits", { int: true }), b)));
    kids.push(el("div.grid2", field(COL("style.color", "style.color"), b), field(N("style.size", "style.size"), b)));
    kids.push(fold("fold.place", "note-place", el("div.grid2", place.map((d) => field(d, b))), onOpts.length > 1 ? field(SEL("on", "layer.on", onOpts), b) : null));
    kids.push(fold("fold.text", "note-text", el("div.grid2",
      field(SEL("ha", "note.ha", tr("optv.", ["left", "center", "right"])), b), field(SEL("va", "note.va", [...tr("optv.", ["top", "center", "bottom"]), ["baseline", t("optv.baseline")]]), b),
      field(N("rotation", "note.rotation"), b)), el("div.grid2", field(C("style.bold", "style.bold"), b), field(C("style.italic", "style.italic"), b))));
    kids.push(fold("fold.style", "note-style", el("div.grid2", field(N("style.lw", "style.lw"), b), field(SEL("style.ls", "style.ls", LS(), { auto: true }), b),
      field(COL("style.facecolor", "style.facecolor"), b), field(COL("style.edgecolor", "style.edgecolor"), b), field(N("style.alpha", "style.alpha"), b), field(N("style.zorder", "style.zorder"), b))));
    kids.push(fold("fold.extra", "note-extra", el("p.hint", t("kv.extra_h")), kvEditor(b, "extra", "extra", "fontfamily")));
    return el("div", kids);
  }

  // ------------------------------------------------------------------ legend
  function legendForm(b) {
    return el("div",
      field(C("show", "legend.show", { def: true }), b),
      el("div.grid2", field(SEL("loc", "legend.loc", tr("loc.", S.meta.legend_locs).map(([v, l]) => [v, l])), b), field(N("ncol", "legend.ncol", { int: true }), b)),
      field(T("title", "legend.title"), b),
      el("div.grid2", field(C("frame", "legend.frame"), b), field(N("size", "legend.size"), b)),
      fold("fold.extra", "legend-extra", el("p.hint", t("kv.extra_h")), kvEditor(b, "extra", "extra", "labelspacing")));
  }
})(window);
