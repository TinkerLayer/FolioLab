/* Diagramme page, part 3: the data column. Tables by paste, file, dataset or from another module; derived columns; values
 * from other modules. Everything a file or table brings is shown as text. */
(function (g) {
  "use strict";
  const DG = g.DG, S = DG.S, UI = g.LabUI, { el, t } = DG;
  const D = (DG.Data = {});
  const opened = new Set();
  let root = null;

  // ------------------------------------------------------------------ small shared pieces
  const btn = (DG.btn = (label, fn, cls, title) => el("button" + (cls ? "." + cls.split(" ").join(".") : ""), { type: "button", title, onclick: fn }, label));
  /** A menu at a button. Items: {label, hint, run, icon, disabled}, "-" or null. */
  DG.menu = function (anchor, items) {
    const box = el("div.dgmenu", { role: "menu" }, items.filter(Boolean).map((it) => (it === "-" ? el("hr")
      : el("button", { type: "button", role: "menuitem", disabled: it.disabled, title: it.hint, onclick: () => { UI.closePop(); it.run(); } },
        it.icon ? DG.icon(it.icon, 15) : null, el("span", it.label)))));
    UI.popover(anchor, box);
  };
  DG.sel = function (options, value, onchange, attrs) {
    const n = el("select", { ...(attrs || {}), onchange: (e) => onchange && onchange(e.target.value) },
      options.map(([v, l]) => el("option", { value: v }, l)));
    n.value = value === undefined || value === null ? "" : String(value);
    return n;
  };
  DG.currentPanel = (d) => DG.panel(d, S.sel.panel) || d.panels[0];
  DG.underHub = () => !!g.Lab;
  const isErr = (j) => !j || j.error !== undefined;
  const say = (j) => DG.toast(DG.msg(j) || t("err.server"), true);
  /** Warnings of an answer as a short note. */
  const noteWarnings = (w) => (w && w.length ? el("div.warnbox", w.slice(0, 6).map((x) => el("div", DG.msg(x)))) : null);

  // ------------------------------------------------------------------ column
  D.mount = function (host) { root = host; D.render(); };
  D.render = function () {
    if (!root) return;
    const tabs = S.doc.tables;
    const add = btn("+ " + t("data.add"), (e) => addMenu(e.currentTarget), "primary sm");
    add.id = "dataAdd";
    root.replaceChildren(
      el("div.colhead", el("b", t("data.title")), add),
      tabs.length ? el("div.tablist", tabs.map(tableCard)) : el("p.hint", t("data.none")),
      valuesBlock(),
    );
  };

  function addMenu(anchor) {
    DG.menu(anchor, [
      { label: t("data.paste"), run: () => D.paste() },
      { label: t("data.file"), run: () => D.file() },
      g.LabImport && DG.OV && DG.OV.ok ? { label: t("data.dataset"), hint: t("data.dataset_h"), run: () => DG.OV.importDataset({}) } : null,
      DG.underHub() ? { label: t("data.module"), hint: t("data.module_h"), run: () => D.fromModule() } : null,
      "-",
      { label: t("data.example"), run: () => D.example() },
    ]);
  }

  // ------------------------------------------------------------------ table cards
  function sourceChip(x) {
    const src = (S.tables[x.id] && S.tables[x.id].source) || x.source || {};
    if (src.type === "dataset") {
      const v = src.version ? " v" + src.version : "";
      return el("span.tag" + (src.newer ? ".warn" : ""), { title: src.title || "" }, (src.mode === "pin" ? t("data.pinned") : t("data.live")) + v);
    }
    if (src.type === "module") return el("span.tag", { title: `${src.module} / ${src.env}` }, src.module);
    return null;
  }
  function tableCard(x) {
    const info = S.tables[x.id] || {};
    const cols = DG.columns(x.id);
    const rows = info.rows !== undefined ? info.rows : (x.columns[0] && x.columns[0].values ? x.columns[0].values.length : 0);
    const isOpen = opened.has(x.id) || S.doc.tables.length === 1 || S.pick.table === x.id;
    const src = info.source || x.source || {};
    const card = el("details.tbl", { open: isOpen, ontoggle: (e) => { if (e.target.open) opened.add(x.id); else opened.delete(x.id); } },
      el("summary", el("span.tname", { title: x.name }, x.name), sourceChip(x), el("span.dim", { "data-lab-plain": true }, `${rows} × ${cols.length}`),
        DG.btn("⋯", (e) => { e.preventDefault(); e.stopPropagation(); tableMenu(e.currentTarget, x); }, "ghost", t("data.more"))),
      src.type === "dataset" && src.newer ? el("div.newer", el("span", t("data.newer", { v: src.latest })), btn(t("data.update"), () => D.updateDataset(x.id), "sm")) : null,
      el("div.cols", cols.map((c) => colRow(x, c))),
      (DG.warningsFor(x.id).length ? noteWarnings(DG.warningsFor(x.id)) : null),
    );
    return card;
  }
  function colRow(x, c) {
    const picked = S.pick.table === x.id && S.pick.cols.includes(c.key);
    const box = el("input", { type: "checkbox", checked: picked, "aria-label": t("data.pick_col", { c: c.name }), onchange: (e) => togglePick(x.id, c.key, e.target.checked) });
    return el("div.colrow" + (picked ? ".on" : ""),
      el("label", box, el("span.cname", { title: c.name }, c.name), c.unit ? el("span.dim", c.unit) : null),
      el("span.ctype" + (c.derived ? ".der" : ""), { title: c.derived ? c.formula || "" : "" }, c.derived ? "ƒ" : c.dtype === "text" ? "Aa" : "#"),
      DG.btn("✎", () => (c.derived ? D.derived(x.id, c.key) : D.editColumn(x.id, c.key)), "ghost mini", t("data.edit_col")));
  }
  function togglePick(tid, key, on) {
    if (S.pick.table !== tid) S.pick = { table: tid, cols: [] };
    S.pick.cols = on ? [...S.pick.cols, key] : S.pick.cols.filter((k) => k !== key);
    opened.add(tid);
    D.render();
    DG.emit("pick");
  }
  function tableMenu(anchor, x) {
    const src = x.source || {};
    DG.menu(anchor, [
      { label: t("data.show"), run: () => DG.emit("show-table", x.id) },
      { label: t("data.derived"), run: () => D.derived(x.id) },
      { label: t("data.rename"), run: () => D.rename(x.id) },
      "-",
      src.type === "dataset" ? { label: src.mode === "pin" ? t("data.go_live") : t("data.go_pin"), run: () => D.toggleMode(x.id) } : null,
      src.type === "module" ? { label: t("data.update_mod"), run: () => D.updateModule(x.id) } : null,
      { label: t("data.publish"), hint: t("data.publish_h"), run: () => D.publish(x.id) },
      DG.underHub() ? { label: t("data.clean"), hint: t("data.clean_h"), run: () => { g.location.href = "/m/datenaufbereitung/"; } } : null,
      "-",
      { label: t("data.remove"), run: () => D.remove(x.id) },
    ]);
  }

  // ------------------------------------------------------------------ adding tables
  D.addTable = function (tbl) {
    const clean = { ...tbl };
    delete clean.sheets; delete clean.sheet;
    let id = "";
    DG.change((d) => { id = DG.newId("t", d); clean.id = id; d.tables.push(clean); }, { struct: true });
    S.pick = { table: id, cols: [] };
    opened.add(id);
    D.render();
    DG.emit("pick");
    return id;
  };

  /** Paste or file: preview with separator, decimal sign and sheet, then take over. */
  async function parseDialog(src) {
    let table = null, warns = [], seq = 0;
    const o = { sep: "", decimal: "", sheet: "" };
    const name = el("input", { type: "text", value: src.name ? src.name.replace(/\.[^.]+$/, "") : "", maxlength: 120 });
    const area = src.base64 === undefined ? el("textarea", { rows: 7, spellcheck: "false", placeholder: t("data.paste_ph"), oninput: () => later() }) : null;
    const prev = el("div.parseprev");
    const seps = [["", t("parse.auto")], ["tab", t("parse.tab")], ["semicolon", t("parse.semicolon")], ["comma", t("parse.comma")], ["space", t("parse.space")]];
    const decs = [["", t("parse.auto")], ["point", t("parse.point")], ["comma", t("parse.dcomma")]];
    const sheetBox = el("label", { hidden: true }, el("span", t("parse.sheet")));
    const sheetSel = el("select", { onchange: () => { o.sheet = sheetSel.value; run(); } });
    sheetBox.appendChild(sheetSel);
    const opts = el("details.fold", el("summary", t("parse.options")), el("div.grid2",
      el("label", el("span", t("parse.sep")), DG.sel(seps, "", (v) => { o.sep = v; run(); })),
      el("label", el("span", t("parse.decimal")), DG.sel(decs, "", (v) => { o.decimal = v; run(); })), sheetBox));
    const body = el("div.parse", area, el("label", el("span", t("data.name")), name), opts, prev);
    const later = DG.debounce(() => run(), 250);
    async function run() {
      const my = ++seq;
      const text = area ? area.value : "";
      if (area && !text.trim()) { table = null; prev.replaceChildren(el("p.hint", t("parse.waiting"))); return; }
      const q = area ? { text, name: name.value, sep: o.sep, decimal: o.decimal } : { base64: src.base64, name: src.name, sep: o.sep, decimal: o.decimal, ...(o.sheet ? { sheet: o.sheet } : {}) };
      const j = await DG.api("api/table/parse", q, { quiet: true });
      if (my !== seq) return;
      if (isErr(j) || !j.table) { table = null; prev.replaceChildren(el("div.errbox", DG.msg(j) || t("err.server"))); return; }
      table = j.table; warns = j.warnings || [];
      if (table.sheets && table.sheets.length > 1) {
        sheetBox.hidden = false; opts.open = true;
        if (sheetSel.options.length !== table.sheets.length) sheetSel.replaceChildren(...table.sheets.map((s) => el("option", { value: s }, s)));
        sheetSel.value = table.sheet || table.sheets[0];
      }
      if (!name.value && table.name) name.value = table.name;
      prev.replaceChildren(previewTable(table), noteWarnings(warns) || document.createTextNode(""));
    }
    const res = await g.LabDialog.open({
      title: area ? t("data.paste") : t("data.file"), body, wide: true, ok: t("data.take"),
      onOpen: () => { if (area) area.focus(); run(); },
      check: () => (table && table.columns.length ? table : { error: t("parse.nothing") }),
    });
    if (!res) return null;
    res.name = (name.value || res.name || t("data.table")).slice(0, 120);
    return D.addTable(res);
  }
  function previewTable(x) {
    const n = x.columns.length ? (x.columns[0].values || []).length : 0;
    const shown = x.columns.slice(0, 12);
    const fmtCell = (v) => (v === null || v === undefined ? "" : typeof v === "number" ? DG.fmt(v, 6) : String(v));
    return el("div.tablewrap", { "data-lab-plain": true }, el("div.dim", t("parse.size", { r: n, c: x.columns.length })),
      el("table.mini", el("thead", el("tr", shown.map((c) => el("th", c.name, c.unit ? ` [${c.unit}]` : "")))),
        el("tbody", Array.from({ length: Math.min(n, 6) }, (_, i) => el("tr", shown.map((c) => el("td", fmtCell(c.values[i]))))))));
  }
  D.paste = () => parseDialog({});
  D.file = async function () {
    const files = await g.LabFile.pick({ accept: ".csv,.txt,.tsv,.dat,.xlsx,.xlsm" });
    if (files && files[0]) D.openFile(files[0]);
  };
  D.openFile = async function (f) {
    const buf = await g.LabFile.readBuffer(f);
    return parseDialog({ base64: DG.b64(buf), name: f.name });
  };
  D.example = function () {
    const x = [], y = [], u = [];
    let seed = 7;
    const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 - 0.5; };
    for (let i = 0; i < 41; i++) { const v = i * 0.25; x.push(v); y.push(+(2.4 * Math.exp(-((v - 5) ** 2) / 3.2) + 0.3 + 0.12 * rnd()).toFixed(4)); u.push(0.05); }
    D.addTable({ name: t("data.example_name"), source: { type: "inline" }, derived: [], columns: [
      { key: "x", name: "x", unit: "mm", dtype: "number", values: x },
      { key: "y", name: "y", unit: "a.u.", dtype: "number", u: "s_y", values: y },
      { key: "s_y", name: "s_y", unit: "a.u.", dtype: "number", values: u },
    ] });
  };

  // ------------------------------------------------------------------ dataset tables
  /** Called by the import window. */
  D.takeDataset = function (pick) {
    const src = { type: "dataset", dataset: pick.id, mode: pick.mode === "pin" ? "pin" : "live" };
    if (pick.mode === "pin") src.version = pick.version;
    return D.addTable({ name: pick.title || pick.id, source: src, columns: [], derived: [] });
  };
  D.toggleMode = function (id) {
    const info = (S.tables[id] && S.tables[id].source) || {};
    DG.change((d) => {
      const x = DG.table(id, d);
      if (x.source.mode === "pin") { x.source.mode = "live"; delete x.source.version; } else { x.source.mode = "pin"; x.source.version = info.version; }
    }, { struct: true });
  };
  D.updateDataset = function (id) {
    const info = (S.tables[id] && S.tables[id].source) || {};
    DG.change((d) => {
      const x = DG.table(id, d);
      if (x.source.mode === "pin") x.source.version = info.latest;
    }, { struct: true });
    DG.toast(t("data.updated"), "ok");
  };

  // ------------------------------------------------------------------ edit, remove, publish
  D.rename = async function (id) {
    const x = DG.table(id);
    const v = await g.LabDialog.prompt(t("data.rename"), t("data.name"), x.name, {});
    if (v) DG.change((d) => { DG.table(id, d).name = v.slice(0, 120); }, { struct: true });
  };
  D.remove = async function (id) {
    const x = DG.table(id);
    const used = S.doc.panels.reduce((n, p) => n + p.layers.filter((l) => l.table === id).length, 0);
    const msg = used ? t("data.remove_used", { n: used, t: x.name }) : t("data.remove_q", { t: x.name });
    if (!(await g.LabDialog.confirm(msg, { danger: true, okLabel: t("data.remove") }))) return;
    DG.change((d) => {
      d.tables = d.tables.filter((c) => c.id !== id);
      for (const p of d.panels) {
        const gone = p.layers.filter((l) => l.table === id).map((l) => l.id);
        p.layers = p.layers.filter((l) => l.table !== id);
        p.fits = p.fits.filter((f) => !gone.includes(f.layer));
      }
    }, { struct: true });
    if (S.pick.table === id) S.pick = { table: "", cols: [] };
    DG.fixSelection();
    D.render();
    DG.emit("pick");
  };
  D.editColumn = async function (tid, key) {
    const x = DG.table(tid);
    const c = x.columns.find((q) => q.key === key);
    const locked = !c;                    // a dataset column: only the document's view of it is known
    if (locked) { DG.toast(t("data.locked"), "info"); return; }
    const name = el("input", { type: "text", value: c.name, maxlength: 120 });
    const unit = el("input", { type: "text", value: c.unit || "", maxlength: 40 });
    const type = DG.sel([["number", t("data.t_number")], ["text", t("data.t_text")]], c.dtype === "text" ? "text" : "number");
    const others = x.columns.filter((q) => q.key !== key && q.dtype !== "text");
    const u = DG.sel([["", t("data.no_u")], ...others.map((q) => [q.key, q.name])], c.u || "");
    const body = el("div.grid2", el("label", el("span", t("data.name")), name), el("label", el("span", t("data.unit")), unit),
      el("label", el("span", t("data.type")), type), el("label", el("span", t("data.u_col")), u));
    const ok = await g.LabDialog.open({ title: t("data.edit_col"), body, check: () => (name.value.trim() ? true : { error: t("data.need_name"), field: name }) });
    if (!ok) return;
    DG.change((d) => {
      const q = DG.table(tid, d).columns.find((v) => v.key === key);
      q.name = name.value.trim().slice(0, 120); q.unit = unit.value.trim().slice(0, 40); q.dtype = type.value;
      if (u.value) q.u = u.value; else delete q.u;
    }, { struct: true });
  };
  /** New or changed derived column, with a live check of the formula. */
  D.derived = async function (tid, key) {
    const x = DG.table(tid);
    const c = key ? x.derived.find((q) => q.key === key) : null;
    const name = el("input", { type: "text", value: c ? c.name : "", maxlength: 120 });
    const unit = el("input", { type: "text", value: c ? c.unit || "" : "", maxlength: 40 });
    const f = el("input", { type: "text", class: "mono", value: c ? c.formula : "", spellcheck: "false", placeholder: t("data.f_ph") });
    const state = el("div.check", { role: "status" });
    const known = DG.columns(tid).filter((q) => q.key !== key);
    let good = false, seq = 0;
    const run = DG.debounce(async () => {
      const my = ++seq, text = f.value.trim();
      if (!text) { good = false; state.className = "check"; state.textContent = ""; return; }
      const j = await DG.api("api/formula/check", { formula: text }, { quiet: true });
      if (my !== seq) return;
      if (isErr(j) && j && j.ok === undefined) { good = false; state.className = "check bad"; state.textContent = DG.msg(j); return; }
      if (!j.ok) { good = false; state.className = "check bad"; state.textContent = DG.msg(j); return; }
      const allowed = new Set(known.flatMap((q) => [q.key, q.name]));
      const unknown = (j.names || []).filter((n) => !allowed.has(n));
      good = !unknown.length;
      state.className = "check " + (good ? "good" : "bad");
      state.textContent = good ? t("data.f_ok") : t("data.f_unknown", { n: unknown.join(", ") });
    }, 180);
    f.addEventListener("input", run);
    const chips = el("div.chips", known.slice(0, 40).map((q) => btn(/^[A-Za-z_]\w*$/.test(q.name) ? q.name : q.key, (e) => {
      f.setRangeText(e.currentTarget.textContent, f.selectionStart, f.selectionEnd, "end"); f.focus(); run();
    }, "chipb")));
    const fn = el("details.fold", el("summary", t("data.functions")), el("div.mono.dim", (S.meta.formula_functions || []).join("  ")));
    const body = el("div", el("div.grid2", el("label", el("span", t("data.name")), name), el("label", el("span", t("data.unit")), unit)),
      el("label", el("span", t("data.formula")), f), state, chips, fn);
    const buttons = c ? [{ value: "del", label: t("data.remove"), danger: true, check: false }] : [];
    const res = await g.LabDialog.open({
      title: c ? t("data.derived_edit") : t("data.derived"), body, wide: true, buttons: buttons.length ? [...buttons, { value: "ok", label: t("ui.ok"), primary: true }, { value: null, label: t("ui.cancel"), cancel: true }] : undefined,
      onOpen: () => { (c ? f : name).focus(); run(); },
      check: (b, v) => {
        if (v === "del") return "del";
        if (!name.value.trim()) return { error: t("data.need_name"), field: name };
        if (!f.value.trim() || !good) return { error: state.textContent || t("data.f_bad"), field: f };
        return "ok";
      },
    });
    if (res === "del") {
      DG.change((d) => { const z = DG.table(tid, d); z.derived = z.derived.filter((q) => q.key !== key); }, { struct: true });
    } else if (res) {
      DG.change((d) => {
        const z = DG.table(tid, d);
        const v = { key: key || freeKey(z, name.value), name: name.value.trim().slice(0, 120), unit: unit.value.trim().slice(0, 40), formula: f.value.trim() };
        if (key) z.derived[z.derived.findIndex((q) => q.key === key)] = v; else z.derived.push(v);
      }, { struct: true });
    }
  };
  function freeKey(x, label) {
    const base = String(label).replace(/[^A-Za-z0-9_]/g, "_").replace(/^(\d)/, "_$1").slice(0, 30) || "d";
    const used = new Set([...x.columns, ...x.derived].map((c) => c.key));
    let k = base, i = 2;
    while (used.has(k)) k = base + "_" + i++;
    return k;
  }
  D.publish = async function (id) {
    const x = DG.table(id);
    // what this table published before gets a new version, so that everyone using it sees "newer version"
    const known = await DG.api("api/env/datasets", {}, { quiet: true });
    S.published = S.published || {};
    const mine = ((known && known.datasets) || []).filter((d) => d.id === S.published[id]);
    const title = el("input", { type: "text", value: mine.length ? mine[0].title : x.name, maxlength: 160 });
    const as = DG.sel([...mine.map((d) => [d.id, t("data.pub_version", { t: d.title, v: d.latest + 1 })]), ["", t("data.pub_new")]], mine.length ? mine[0].id : "", (v) => {
      const d = mine.find((q) => q.id === v);
      title.value = d ? d.title : x.name;
    });
    const body = el("div", el("p.hint", t("data.publish_h")), mine.length ? el("label", el("span", t("data.pub_as")), as) : null,
      el("label", el("span", t("data.pub_title")), title));
    const ok = await g.LabDialog.open({ title: t("data.publish"), body, ok: t("data.publish"), onOpen: () => title.focus(),
      check: () => (title.value.trim() ? true : { error: t("data.need_name"), field: title }) });
    if (!ok) return;
    const share = mine.length ? as.value : "";
    const j = await g.LabCore.withBusy(() => DG.api("api/publish", { doc: DG.serverDoc(), table: id, title: title.value.trim(), ...(share ? { share } : {}) }));
    if (isErr(j)) return say(j);
    S.published[id] = j.share;
    DG.emit("values");                    // saved with the environment
    DG.toast(t("data.published", { t: j.title, v: j.version, r: j.rows }), "ok");
    if (DG.OV && DG.OV.changed) DG.OV.changed();
  };

  // ------------------------------------------------------------------ from another module (only under the hub)
  const hub = (path) => DG.api(path, undefined, { quiet: true });
  /** "12.5 kN" or "3,4 ± 0,1 MPa" to a number and a unit; null if the text does not start with a number. */
  const NUM = /^\s*([-+−]?\d[\d']*(?:[.,]\d+)?(?:[eE][-+]?\d+)?)\s*(?:(?:±|\+\/-)\s*[-+\d.,eE]+\s*)?(.*)$/;
  D.parseValue = function (text) {
    const m = NUM.exec(String(text || ""));
    if (!m) return null;
    const num = Number(m[1].replace("−", "-").replace(/'/g, "").replace(",", "."));
    const unit = m[2].trim();
    if (!Number.isFinite(num) || /^[-–—\d.,]/.test(unit)) return null;   // "1,234.5" or "3-5" is not one number with a unit
    return { num, unit: unit.slice(0, 40) };
  };
  /** The hub's LaTeX-to-text function (this window exists only under the hub). */
  const readable = () => import("/js/editor/mathview.mjs").then((m) => m.plain, () => (s) => String(s ?? ""));
  async function fetchPiece(module, env, stage, piece) {
    const r = await fetch(`/api/folio/file?stage=${encodeURIComponent(stage)}&path=${encodeURIComponent(`data/${piece.id}.csv`)}`);
    if (!r.ok) throw new Error(t("mod.nofile"));
    const text = await r.text();
    const j = await DG.api("api/table/parse", { text, name: piece.title || piece.id, sep: "comma", decimal: "point" }, { quiet: true });
    if (isErr(j) || !j.table) throw new Error(DG.msg(j) || t("err.server"));
    const x = j.table;
    const plain = await readable();
    for (const c of x.columns) {              // the module's column label: "Kraft $F$ [N]" gives the name and the unit
      const label = plain((piece.labels || {})[c.name] || "");
      const m = /^(.*?)\s*\[([^\]]+)\]$/.exec(label);
      if (m) { c.name = m[1]; c.unit = m[2]; } else if (label) c.name = label;
    }
    x.source = { type: "module", module, env, piece: piece.key };
    delete x.sheets; delete x.sheet;
    return x;
  }
  D.fromModule = async function () {
    const list = await g.LabCore.withBusy(() => hub("/api/folio/modules"));
    if (isErr(list) || !list.modules) return say(list);
    const mods = list.modules.filter((m) => (m.envs || []).length);
    if (!mods.length) return DG.toast(t("mod.none"), "info");
    const name = (m) => (DG.lang() === "en" ? m.name_en || m.name : m.name);
    let pieces = null, stage = "", seq = 0;
    const box = el("div.pieces", el("p.hint", t("mod.pick")));
    const envSel = el("select", { onchange: () => load() });
    const modSel = DG.sel(mods.map((m) => [m.id, name(m)]), mods[0].id, () => { fillEnvs(); load(); });
    const fillEnvs = () => {
      const m = mods.find((x) => x.id === modSel.value);
      envSel.replaceChildren(...m.envs.map((e) => el("option", { value: e.id }, e.name || e.id)));
      const a = m.envs.find((e) => e.active);
      if (a) envSel.value = a.id;
    };
    async function load() {
      const my = ++seq;
      pieces = null;
      box.replaceChildren(el("p.hint", t("mod.loading")));
      const q = `module=${encodeURIComponent(modSel.value)}&env=${encodeURIComponent(envSel.value)}&lang=${DG.lang()}`;
      const j = await hub("/api/folio/env?" + q);
      if (my !== seq) return;
      if (isErr(j)) { box.replaceChildren(el("div.errbox", DG.msg(j) || t("err.server"))); return; }
      stage = j.stage;
      const data = (j.pieces || []).filter((p) => p.kind === "data");
      const vals = (j.pieces || []).filter((p) => p.kind === "value").map((p) => ({ p, v: D.parseValue(p.text) })).filter((x) => x.v);
      pieces = { data: data.map((p) => ({ p, on: false })), vals: vals.map((x) => ({ ...x, on: false })) };
      if (!data.length && !vals.length) { box.replaceChildren(el("p.hint", t("mod.empty"))); return; }
      const plain = await readable();
      if (my !== seq) return;
      for (const it of [...pieces.data, ...pieces.vals]) it.name = plain(it.p.title);
      const chk = (it, sub) => el("label.pc", el("input", { type: "checkbox", checked: it.on, onchange: (e) => { it.on = e.target.checked; } }), el("span", it.name), sub ? el("span.dim", sub) : null);
      const list = el("div");
      const opened = new Set();
      const draw = (query) => {               // a comparison can hold thousands of values: grouped, folded and searchable
        const q = query.trim().toLowerCase();
        const hits = pieces.vals.filter((it) => !q || `${it.name} ${it.p.group || ""} ${it.p.text}`.toLowerCase().includes(q));
        const groups = new Map();
        for (const it of hits) {
          const g_ = plain(it.p.group || "") || t("mod.values");
          if (!groups.has(g_)) groups.set(g_, []);
          groups.get(g_).push(it);
        }
        list.replaceChildren(...[...groups].map(([name, items]) => {
          const d = el("details", { open: !!q || groups.size === 1 || opened.has(name) }, el("summary", `${name} (${items.length})`));
          const fill = () => { if (d.children.length === 1) d.append(...items.map((it) => chk(it, it.p.text))); };
          d.addEventListener("toggle", () => { if (d.open) { opened.add(name); fill(); } else opened.delete(name); });
          if (d.open) fill();
          return d;
        }));
      };
      const search = el("input", { type: "search", placeholder: t("mod.search"), "aria-label": t("mod.search"), oninput: (e) => draw(e.target.value) });
      draw("");
      box.replaceChildren(
        data.length ? el("div", el("h4", t("mod.tables")), pieces.data.map((it) => chk(it, `${it.p.rows || 0} × ${(it.p.columns || []).length}`))) : document.createTextNode(""),
        vals.length ? el("div", el("h4", `${t("mod.values")} (${vals.length})`), search, list) : document.createTextNode(""),
      );
    }
    fillEnvs();
    const body = el("div", el("div.grid2", el("label", el("span", t("mod.module")), modSel), el("label", el("span", t("mod.env")), envSel)), box);
    const go = await g.LabDialog.open({
      title: t("data.module"), body, wide: true, ok: t("data.take"), dirty: false, onOpen: () => load(),
      check: () => (pieces && (pieces.data.some((x) => x.on) || pieces.vals.some((x) => x.on)) ? true : { error: t("mod.choose") }),
    });
    if (!go) return;
    const module = modSel.value, env = envSel.value;
    await g.LabCore.withBusy(async () => {
      for (const it of pieces.data.filter((x) => x.on)) {
        try { D.addTable(await fetchPiece(module, env, stage, it.p)); } catch (e) { DG.toast(`${it.p.title}: ${e.message}`, true); }
      }
    });
    const chosen = pieces.vals.filter((x) => x.on);
    for (const it of chosen) {
      const k = `${module}/${env}/${it.p.id}`;
      const rec = { key: k, id: it.p.id, title: it.name || it.p.title, num: it.v.num, unit: it.v.unit, text: it.p.text, module, env,
        ...(it.p.eq ? { eq: it.p.eq } : {}), ...(it.p.eqn ? { eqn: it.p.eqn } : {}) };
      const at = S.values.findIndex((v) => v.key === k);
      if (at >= 0) S.values[at] = rec; else S.values.push(rec);
    }
    if (chosen.length) { D.render(); DG.emit("values"); }
  };
  /** Read a module table again; columns keep their keys by name, so layers stay connected. */
  D.updateModule = async function (id) {
    const x = DG.table(id), src = x.source;
    const q = `module=${encodeURIComponent(src.module)}&env=${encodeURIComponent(src.env)}&lang=${DG.lang()}`;
    const j = await g.LabCore.withBusy(() => hub("/api/folio/env?" + q));
    if (isErr(j)) return say(j);
    const piece = (j.pieces || []).find((p) => p.key === src.piece);
    if (!piece) return DG.toast(t("mod.gone"), true);
    let fresh;
    try { fresh = await fetchPiece(src.module, src.env, j.stage, piece); } catch (e) { return DG.toast(e.message, true); }
    DG.change((d) => {
      const z = DG.table(id, d);
      const used = new Set();
      z.columns = fresh.columns.map((c) => {
        const old = z.columns.find((o) => o.name === c.name && !used.has(o.key));
        if (!old) return c;
        used.add(old.key);
        return { ...c, key: old.key, unit: old.unit || c.unit };
      });
    }, { struct: true });
    DG.toast(t("data.updated"), "ok");
  };
  D.updateValues = async function () {
    const groups = {};
    for (const v of S.values) (groups[`${v.module}\n${v.env}`] = groups[`${v.module}\n${v.env}`] || []).push(v);
    let n = 0, lost = 0;
    await g.LabCore.withBusy(async () => {
      for (const list of Object.values(groups)) {
        const q = `module=${encodeURIComponent(list[0].module)}&env=${encodeURIComponent(list[0].env)}&lang=${DG.lang()}`;
        const j = await hub("/api/folio/env?" + q);
        if (isErr(j)) { lost += list.length; continue; }
        for (const v of list) {
          const p = (j.pieces || []).find((x) => x.kind === "value" && x.id === v.id);
          const r = p && D.parseValue(p.text);
          if (!r) { lost++; continue; }
          if (r.num !== v.num) n++;
          v.num = r.num; v.unit = r.unit; v.text = p.text;
          if (p.eq) v.eq = p.eq; else delete v.eq;           // its equation follows the value, so it never explains an old number
          if (p.eqn) v.eqn = p.eqn; else delete v.eqn;
        }
      }
    });
    D.syncValueLinks();
    D.render();
    DG.emit("values");
    DG.toast(lost ? t("mod.upd_lost", { n, l: lost }) : t("mod.upd", { n }), lost ? "warn" : "ok");
  };

  // ------------------------------------------------------------------ values for reference lines and labels
  /** Every number the page can put into the figure from outside: module values and connected environments. */
  D.allValues = () => [
    ...S.values.map((v) => ({ ...v, from: v.module })),
    ...S.incoming.filter((r) => Number.isFinite(+r.value)).map((r) => ({ key: "in:" + r.key, title: r.label || r.key, num: +r.value, unit: r.unit || "", from: r.from_name || "" })),
  ];
  /** A line or label placed from a value stays connected to it: it follows when the value is updated. */
  function linkValue(key, kind, id) {
    S.valueLinks = S.valueLinks || {};
    (S.valueLinks[key] = S.valueLinks[key] || []).push({ kind, id });
    DG.emit("values");
  }
  const linkedObject = (d, k) => {
    for (const p of d.panels) {
      const o = (k.kind === "layer" ? p.layers : p.notes).find((x) => x.id === k.id);
      if (o) return o;
    }
    return null;
  };
  const linkedNumber = (o, k) => (k.kind === "layer" ? (o.opts || {}).value : o.value);
  D.syncValueLinks = function () {
    const links = S.valueLinks || {};
    const now = new Map(D.allValues().map((v) => [v.key, v]));
    const todo = [];
    for (const [key, list] of Object.entries(links)) {
      links[key] = list.filter((k) => linkedObject(S.doc, k));       // what was deleted is no longer connected
      if (!links[key].length) { delete links[key]; continue; }
      const v = now.get(key);
      if (!v || !Number.isFinite(v.num)) continue;
      for (const k of links[key]) if (linkedNumber(linkedObject(S.doc, k), k) !== v.num) todo.push([k, v]);
    }
    if (!todo.length) return 0;
    DG.change((d) => {
      for (const [k, v] of todo) {
        const o = linkedObject(d, k);
        if (k.kind === "layer") o.opts.value = v.num;
        else { o.value = v.num; o.unit = v.unit || ""; }
      }
    }, { struct: true });
    return todo.length;
  };
  D.valueLine = function (v, axis) {
    let id = "";
    DG.change((d) => {
      const p = DG.currentPanel(d);
      id = DG.newId("l", d);
      p.layers.push({ id, type: "refline", opts: { value: v.num, axis }, label: v.title.slice(0, 120), style: {}, ops: [], err: {} });
    }, { struct: true });
    linkValue(v.key, "layer", id);
  };
  D.valueNote = function (v) {
    let sel = null;
    DG.change((d) => {
      const p = DG.currentPanel(d);
      const id = DG.newId("n", d);
      p.notes.push({ id, kind: "value", coords: "axes", x: 0.05, y: 0.92, text: v.title.slice(0, 80), value: v.num, unit: v.unit || "", digits: 3, style: {} });
      sel = { kind: "note", panel: p.id, id };
    }, { struct: true });
    linkValue(v.key, "note", sel.id);
    DG.select(sel);
  };
  function valuesBlock() {
    const all = D.allValues();
    if (!all.length) return document.createTextNode("");
    const row = (v) => el("div.valrow",
      el("span.vt", { title: `${v.from || ""}: ${v.title}` }, v.title),
      el("span.vn", v.eq ? { "data-lab-label": v.title, "data-lab-eq": v.eq, "data-lab-eqn": v.eqn || undefined } : { "data-lab-plain": true },
        DG.fmt(v.num, 5) + (v.unit ? " " + v.unit : "")),
      DG.btn("⋯", (e) => DG.menu(e.currentTarget, [
        { label: t("val.hline"), run: () => D.valueLine(v, "y") },
        { label: t("val.vline"), run: () => D.valueLine(v, "x") },
        { label: t("val.note"), run: () => D.valueNote(v) },
        S.values.some((q) => q.key === v.key) ? "-" : null,
        S.values.some((q) => q.key === v.key) ? { label: t("val.remove"), run: () => { S.values = S.values.filter((q) => q.key !== v.key); D.render(); DG.emit("values"); } } : null,
      ]), "ghost mini", t("data.more")));
    return el("details.fold", { open: true, "data-fold": "values" }, el("summary", t("val.title"), el("span.dim", " " + all.length)),
      el("div.vallist", all.map(row)), S.values.length ? btn(t("val.update"), () => D.updateValues(), "sm") : null);
  }
})(window);
