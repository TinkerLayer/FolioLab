/* Diagramme page, part 1: state, document helpers, undo and the safe DOM builder. Everything from a table or a file goes
 * into the page as text (`el` uses text nodes), never as HTML. */
(function (g) {
  "use strict";
  const C = g.LabCore, UI = g.LabUI;
  const DG = (g.DG = g.DG || {});

  // ------------------------------------------------------------------ language
  const table = { de: {}, en: {} };
  for (const [k, v] of Object.entries(g.DG_STR || {})) { table.de[k] = v[0]; table.en[k] = v[1]; }
  UI.strings(table);
  const t = (DG.t = (k, v) => UI.t(k, v));
  DG.lang = () => (UI.lang() === "en" ? "en" : "de");
  /** A server message in the page language: {de, en} or {error, error_en}. */
  DG.msg = (m) => {
    if (!m) return "";
    if (typeof m === "string") return m;
    if (m.de !== undefined) return DG.lang() === "en" ? m.en || m.de : m.de;
    return DG.lang() === "en" ? m.error_en || m.error || "" : m.error || "";
  };
  DG.name = (o) => (DG.lang() === "en" ? o.label_en || o.label : o.label);

  // ------------------------------------------------------------------ DOM
  /** el("div.a.b", {title, onclick, "data-x": 1}, child, "text", ...): builds elements; strings are text nodes. */
  DG.el = function (spec, attrs, ...kids) {
    const [tag, ...cls] = String(spec).split(".");
    const n = document.createElement(tag || "div");
    if (cls.length) n.className = cls.join(" ");
    if (attrs instanceof Node || typeof attrs === "string" || typeof attrs === "number" || Array.isArray(attrs)) { kids.unshift(attrs); attrs = null; }
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k.startsWith("on") && typeof v === "function") n.addEventListener(k.slice(2), v);
      else if (k === "value") n.value = v;
      else if (k === "checked" || k === "disabled" || k === "open" || k === "selected" || k === "hidden") n[k] = !!v;
      else if (k === "class") n.className = v;
      else n.setAttribute(k, v === true ? "" : String(v));
    }
    const add = (x) => {
      if (x === null || x === undefined || x === false) return;
      if (Array.isArray(x)) x.forEach(add);
      else n.appendChild(x instanceof Node ? x : document.createTextNode(String(x)));
    };
    kids.forEach(add);
    return n;
  };
  DG.$ = (s, r) => (r || document).querySelector(s);
  DG.$$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  /** An inline icon from trusted path data of this page. */
  DG.icon = function (paths, size) {
    const n = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    n.setAttribute("viewBox", "0 0 24 24");
    n.setAttribute("width", size || 18);
    n.setAttribute("height", size || 18);
    n.setAttribute("aria-hidden", "true");
    n.setAttribute("fill", "none");
    n.setAttribute("stroke", "currentColor");
    n.setAttribute("stroke-width", "1.7");
    n.setAttribute("stroke-linecap", "round");
    n.setAttribute("stroke-linejoin", "round");
    for (const d of paths) {
      const p = document.createElementNS("http://www.w3.org/2000/svg", d[0] === "c" ? "circle" : "path");
      if (d[0] === "c") { p.setAttribute("cx", d[1]); p.setAttribute("cy", d[2]); p.setAttribute("r", d[3]); if (d[4]) p.setAttribute("fill", "currentColor"); }
      else p.setAttribute("d", d);
      n.appendChild(p);
    }
    return n;
  };

  // ------------------------------------------------------------------ numbers
  DG.parse = (s) => C.num.parse(s);
  DG.fmt = (v, sig) => C.num.fmt(v, { sig: sig || 6 });
  /** A number that goes back into a text field: exact, in the page's decimal sign. */
  DG.plain = (v) => {
    if (v === null || v === undefined || v === "") return "";
    if (typeof v !== "number") return String(v);
    const s = String(v);
    return DG.lang() === "en" ? s : s.replace(".", ",");
  };

  // ------------------------------------------------------------------ result disclosure (docs/RULES.md, rule 11)
  /** The value key of a fit result, as `bundle._add_fit` writes it. */
  DG.slug = (s) => String(s).replace(/[^A-Za-z0-9-]+/g, "-").replace(/^-+|-+$/g, "") || "x";
  DG.fitKey = (id, name) => `fit-${DG.slug(id)}-${DG.slug(name)}`;
  const SUPS = "⁰¹²³⁴⁵⁶⁷⁸⁹";
  /** A number for an equation with the numbers put in, printed as the page prints it. */
  DG.tex = (v, sig) => String(DG.fmt(v, sig || 5)).replace(/−/g, "-")
    .replace(/·10([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)/, (m, e) => `\\cdot 10^{${[...e].map((x) => (x === "⁻" ? "-" : SUPS.indexOf(x))).join("")}}`).replace(/,/g, "{,}");
  /** Words or a formula as text inside \mathrm: nothing LaTeX would read as a command. */
  DG.texWords = (s) => String(s).replace(/[\\{}$~\s]+/g, " ").trim().replace(/\^+$/, "").replace(/([%&#_])/g, "\\$1");

  // ------------------------------------------------------------------ state
  const S = (DG.S = {
    meta: null, doc: null, sel: { kind: "figure" }, undo: [], redo: [], undoKey: "", undoT: 0,
    hit: null, fits: {}, tables: {}, warnings: [], script: null, hitOk: true,
    pick: { table: "", cols: [] }, fitPts: {}, zoomBase: {}, tool: "select",
    values: [],                 // numeric values taken from other modules: {key, title, num, unit, module, env, uses}
    incoming: [],               // values wired from other environments
    scriptUi: { origin: "typed", approved: false, gated: false, sha: "", check: null, last: null },
    view: { lower: "", tableId: "", r0: 0 },
  });
  const MAX_UNDO = 200;

  DG.emptyDoc = () => ({ schema: "diagramme/1", title: "", tables: [], figure: {}, panels: [{ id: "p1" }], script: { mode: "off", code: "" } });

  // ------------------------------------------------------------------ events
  const hooks = {};
  DG.on = (n, f) => { (hooks[n] = hooks[n] || []).push(f); };
  DG.emit = (n, ...a) => (hooks[n] || []).forEach((f) => { try { f(...a); } catch (e) { console.error(e); } });

  // ------------------------------------------------------------------ undo: table values are shared, never changed in place
  const clone = (DG.clone = function (o) {
    if (Array.isArray(o)) return o.map(clone);
    if (o && typeof o === "object") {
      const r = {};
      for (const k of Object.keys(o)) r[k] = k === "values" && Array.isArray(o[k]) ? o[k] : clone(o[k]);
      return r;
    }
    return o;
  });
  /** Every change of the document goes through here. o: {key: typing in one field is one undo step, struct: rebuild lists}. */
  DG.change = function (fn, o) {
    o = o || {};
    const before = clone(S.doc);
    if (fn(S.doc) === false) return false;
    const now = Date.now();
    if (!(o.key && o.key === S.undoKey && now - S.undoT < 1500)) {
      S.undo.push(before);
      if (S.undo.length > MAX_UNDO) S.undo.shift();
    }
    S.undoKey = o.key || "";
    S.undoT = now;
    S.redo = [];
    DG.emit("doc", o);
    return true;
  };
  DG.undo = function () {
    if (!S.undo.length) return;
    S.redo.push(clone(S.doc));
    S.doc = S.undo.pop();
    S.undoKey = "";
    DG.fixSelection();
    DG.emit("doc", { struct: true, undo: true });
  };
  DG.redo = function () {
    if (!S.redo.length) return;
    S.undo.push(clone(S.doc));
    S.doc = S.redo.pop();
    S.undoKey = "";
    DG.fixSelection();
    DG.emit("doc", { struct: true, undo: true });
  };
  /** A whole new document (environment, file): undo starts empty unless `keepUndo`. */
  DG.setDoc = function (doc, o) {
    o = o || {};
    if (o.keepUndo) { S.undo.push(clone(S.doc)); S.redo = []; } else { S.undo = []; S.redo = []; }
    S.doc = doc;
    S.undoKey = "";
    S.fitPts = {};
    S.zoomBase = {};
    DG.fixSelection();
    DG.emit("doc", { struct: true, fresh: true, quiet: o.quiet });
  };

  // ------------------------------------------------------------------ finding objects
  DG.panel = (d, id) => (d || S.doc).panels.find((p) => p.id === id) || null;
  DG.table = (id, d) => (d || S.doc).tables.find((x) => x.id === id) || null;
  /** The object a selection points at, inside document d. */
  DG.locate = function (d, sel) {
    sel = sel || S.sel;
    if (sel.kind === "figure") return d.figure;
    if (sel.kind === "table") return DG.table(sel.id, d);
    const p = DG.panel(d, sel.panel);
    if (!p) return null;
    if (sel.kind === "panel") return p;
    if (sel.kind === "legend") return p.legend;
    if (sel.kind === "axis") return p.axes[sel.axis] || null;
    if (sel.kind === "layer") return p.layers.find((x) => x.id === sel.id) || null;
    if (sel.kind === "fit") return p.fits.find((x) => x.id === sel.id) || null;
    if (sel.kind === "note") return p.notes.find((x) => x.id === sel.id) || null;
    return null;
  };
  DG.fixSelection = function () {
    if (!DG.locate(S.doc, S.sel)) S.sel = S.doc.panels.length && S.sel.panel && DG.panel(S.doc, S.sel.panel)
      ? { kind: "panel", panel: S.sel.panel } : { kind: "figure" };
  };
  DG.select = function (sel, o) {
    S.sel = sel;
    DG.emit("select", o || {});
  };
  DG.findLayer = function (id, d) {
    for (const p of (d || S.doc).panels) { const l = p.layers.find((x) => x.id === id); if (l) return { panel: p, layer: l }; }
    return null;
  };
  /** A free id such as "l3" among everything of that kind in the document. */
  DG.newId = function (prefix, d) {
    d = d || S.doc;
    const used = new Set();
    if (prefix === "t") d.tables.forEach((x) => used.add(x.id));
    for (const p of d.panels) {
      used.add(p.id);
      for (const x of [...p.layers, ...p.fits, ...p.notes]) used.add(x.id);
    }
    let i = 1;
    while (used.has(prefix + i)) i++;
    return prefix + i;
  };
  /** Columns of a table as the server knows them (with derived ones); before the first answer, from the document. */
  DG.columns = function (tid) {
    const info = S.tables[tid];
    if (info && info.columns && info.columns.length) return info.columns;
    const x = DG.table(tid);
    if (!x) return [];
    return [...x.columns, ...x.derived.map((c) => ({ ...c, dtype: "number", derived: true }))];
  };
  DG.colLabel = (c) => (c ? c.name + (c.unit ? ` [${c.unit}]` : "") : "");
  DG.getPath = (o, path) => path.split(".").reduce((a, k) => (a === null || a === undefined ? undefined : a[k]), o);
  DG.setPath = function (o, path, v) {
    const keys = path.split(".");
    let a = o;
    for (const k of keys.slice(0, -1)) {
      if (a[k] === null || typeof a[k] !== "object") a[k] = {};
      a = a[k];
    }
    const last = keys[keys.length - 1];
    if (v === undefined) delete a[last]; else a[last] = v;
  };

  /** The document the server may run: while a script from a file still waits for its review it is sent switched off. */
  DG.serverDoc = function () {
    const sc = S.doc.script;
    if (!S.scriptUi.gated || !sc || !sc.code) return S.doc;
    return { ...S.doc, script: { mode: "off", code: sc.code } };
  };
  DG.api = (p, b, o) => C.api(p, b, o);
  DG.debounce = C.debounce;
  DG.toast = (m, kind) => C.toast(m, kind === true ? "err" : kind);
  /** Warnings that belong to an object id or topic. */
  DG.warningsFor = (...where) => S.warnings.filter((w) => where.includes(w.where));

  DG.b64 = function (buf) {
    const u = new Uint8Array(buf);
    let s = "";
    for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000));
    return btoa(s);
  };
  DG.unb64 = function (b) {
    const s = atob(b), u = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i);
    return u;
  };
})(window);
