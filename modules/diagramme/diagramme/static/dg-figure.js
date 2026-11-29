/* Diagramme page, part 4: the figure. Drawing through /api/render (one request at a time, stale answers dropped, the old image
 * stays until the new one is there), the hit map (hover, select, zoom box, moving annotations, leaving fit points out), the
 * start card with the type picker, and the table view under the figure. */
(function (g) {
  "use strict";
  const DG = g.DG, S = DG.S, UI = g.LabUI, { el, t } = DG;
  const F = (DG.Figure = {});
  let stage, wrap, img, ov, ctx, readout, startBox, statusBox;
  let drag = null, hoverRow = null;

  // ------------------------------------------------------------------ render loop
  let inFlight = false, dirty = false;
  const kick = DG.debounce(() => draw(), 120);
  F.request = () => { dirty = true; kick(); };
  const hasLayers = () => S.doc.panels.some((p) => p.layers.length);

  function previewDpi() {
    const f = S.doc.figure || {};
    const wmm = f.width_mm || 160, hmm = f.height_mm || 100;
    const r = stage.getBoundingClientRect();
    const k = Math.min(r.width / (wmm / 25.4), r.height / (hmm / 25.4)) * (g.devicePixelRatio || 1);
    return Math.round(Math.max(60, Math.min(240, f.dpi || 300, k || 100)));
  }
  F.previewDpi = previewDpi;
  /** The picture a script run returned, until the next drawing brings it with its hit map. */
  F.showScriptImage = (b64) => { img.src = "data:image/png;base64," + b64; };
  async function draw() {
    if (inFlight) { dirty = true; return; }
    if (!S.doc) return;
    inFlight = true; dirty = false;
    statusBox.textContent = t("fig.drawing");
    const scriptOn = !S.scriptUi.gated && S.scriptUi.live !== false;
    const j = await DG.api("api/render", { doc: DG.serverDoc(), lang: DG.lang(), format: "png", dpi: previewDpi(), run_script: scriptOn }, { quiet: true });
    inFlight = false;
    statusBox.textContent = "";
    if (dirty) { kick(); return; }          // the document moved on: this picture is already old
    apply(j);
  }
  function apply(j) {
    if (!j || j.error !== undefined) {
      statusBox.textContent = DG.msg(j) || t("err.server");
      statusBox.className = "figstatus bad";
      return;
    }
    statusBox.className = "figstatus";
    S.hit = j.hitmap || null;
    S.fits = j.fits || {};
    S.tables = j.tables || {};
    S.warnings = j.warnings || [];
    S.script = j.script || null;
    S.hitOk = !(j.script && j.script.hitmap_valid === false);
    cache = {};
    if (j.image) img.src = "data:image/png;base64," + j.image;
    showStart();
    if (S.sel.kind === "fit") loadFitPoints(S.sel.id);
    DG.emit("rendered", j);
    paint();
  }

  // ------------------------------------------------------------------ mount
  F.mount = function (host) {
    stage = host;
    img = el("img", { id: "plotImg", alt: t("fig.alt"), draggable: "false" });
    ov = el("canvas", { id: "overlay", tabindex: "-1", "aria-label": t("fig.alt") });
    ctx = ov.getContext("2d");
    wrap = el("div", { id: "plotWrap" }, img, ov);
    startBox = el("div", { id: "start", "data-lab-plain": true });
    statusBox = el("div.figstatus", { role: "status" });
    readout = el("div", { id: "readout", "data-lab-plain": true });       // floats over the stage: a changing text never moves the picture
    stage.replaceChildren(wrap, startBox, statusBox, readout);
    img.addEventListener("load", fitImage);
    UI.onResize(stage, () => { fitImage(); });
    ov.addEventListener("pointerdown", down);
    ov.addEventListener("pointermove", move);
    ov.addEventListener("pointerup", up);
    ov.addEventListener("pointercancel", () => { drag = null; paint(); });
    ov.addEventListener("pointerleave", () => { if (readout) readout.textContent = ""; hoverRow = null; paint(); });
    ov.addEventListener("dblclick", (e) => { const p = panelAt(pointer(e).x, pointer(e).y); if (p) F.resetZoom(p.id); });
    buildTools();
    showStart();
    if (g.Lab && g.Lab.addResultSpots) g.Lab.addResultSpots(resultSpots);
  };
  /** The numbers of the fit result blocks drawn in the figure, in client coordinates (result disclosure). */
  function resultSpots() {
    if (!S.hit || !S.hitOk || !ov || !ov.clientWidth || document.querySelector("dialog[open]")) return [];
    const r = ov.getBoundingClientRect(), k = imgScale(), out = [];
    for (const p of S.hit.panels || []) for (const f of p.fits || []) for (const q of f.result || []) {
      out.push({ l: r.left + q.box[0] * k, t: r.top + q.box[1] * k, r: r.left + q.box[2] * k, b: r.top + q.box[3] * k, text: q.text,
        key: DG.fitKey(f.id, q.name) + (q.part === "u" ? "-u" : "") });
    }
    return out;
  }
  function fitImage() {
    if (!img.naturalWidth) return;
    const r = stage.getBoundingClientRect(), pad = 10;
    const W = Math.max(40, r.width - 2 * pad), H = Math.max(40, r.height - 2 * pad);
    const k = Math.min(W / img.naturalWidth, H / img.naturalHeight);
    const w = Math.max(1, Math.round(img.naturalWidth * k)), h = Math.max(1, Math.round(img.naturalHeight * k));
    const dpr = g.devicePixelRatio || 1;
    img.style.width = w + "px"; img.style.height = h + "px";
    wrap.style.width = w + "px"; wrap.style.height = h + "px";
    ov.width = Math.round(w * dpr); ov.height = Math.round(h * dpr);
    ov.style.width = w + "px"; ov.style.height = h + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    paint();
  }

  // ------------------------------------------------------------------ tools
  const TOOLS = [
    ["select", ["M5 3l14 8-6 2-2 6z"]], ["text", ["M5 6V4h14v2M12 4v16M9 20h6"]], ["value", ["M4 17l3-10 3 10M5 14h4", "M14 12h6M14 16h6"]],
    ["arrow", ["M5 19L19 5M19 5h-7M19 5v7"]], ["line", ["M5 19L19 5"]], ["rect", ["M4 6h16v12H4z"]], ["ellipse", [["c", 12, 12, 8]]], ["bracket", ["M6 5H4v14h2M18 5h2v14h-2"]],
  ];
  function buildTools() {
    const host = DG.$("#figTools");
    if (!host) return;
    host.replaceChildren(...TOOLS.map(([id, ic]) => el("button.tool", { type: "button", "data-tool": id, title: t("tool." + id), "aria-label": t("tool." + id), onclick: () => F.setTool(id) }, DG.icon(ic, 16))),
      el("span.sep"), el("button.tool", { type: "button", id: "zoomReset", title: t("fig.reset_zoom"), "aria-label": t("fig.reset_zoom"), onclick: () => F.resetZoom() }, DG.icon(["M4 12a8 8 0 1 0 3-6.200M4 4v4h4"], 16)));
    F.setTool(S.tool);
  }
  F.relabel = () => { buildTools(); showStart(); img.alt = t("fig.alt"); };
  F.setTool = function (id) {
    S.tool = id;
    DG.$$("#figTools [data-tool]").forEach((b) => { b.classList.toggle("on", b.dataset.tool === id); b.setAttribute("aria-pressed", b.dataset.tool === id ? "true" : "false"); });
    if (ov) ov.style.cursor = id === "select" ? "default" : "crosshair";
  };

  // ------------------------------------------------------------------ geometry
  const imgScale = () => (S.hit && S.hit.image && ov.clientWidth ? ov.clientWidth / S.hit.image.width : 1);
  function pointer(e) {
    const r = ov.getBoundingClientRect(), k = imgScale();
    return { x: (e.clientX - r.left) / k, y: (e.clientY - r.top) / k };
  }
  const inBox = (b, x, y, m) => !!b && x >= b[0] - (m || 0) && x <= b[2] + (m || 0) && y >= b[1] - (m || 0) && y <= b[3] + (m || 0);
  const parts = (p) => (p.segments && p.segments.length ? p.segments : [{ box: p.box, axes: p.axes }]);
  function panelAt(x, y) {
    if (!S.hit) return null;
    const list = S.hit.panels || [];
    for (let i = list.length - 1; i >= 0; i--) if (inBox(list[i].box, x, y)) return list[i];
    return null;
  }
  const regionAt = (p, x, y) => parts(p).find((s) => inBox(s.box, x, y)) || null;
  function fracToVal(ax, f) {
    if (!ax || !ax.lim) return null;
    const m = ax.map;
    if (m && m.length > 1) {
      let i = 1;
      while (i < m.length - 1 && f > m[i][0]) i++;
      const [f0, v0] = m[i - 1], [f1, v1] = m[i];
      return f1 === f0 ? v0 : v0 + ((f - f0) / (f1 - f0)) * (v1 - v0);
    }
    return ax.lim[0] + f * (ax.lim[1] - ax.lim[0]);
  }
  function valToFrac(ax, v) {
    if (!ax || !ax.lim || v === null || v === undefined) return null;
    const m = ax.map;
    if (m && m.length > 1) {
      for (let i = 1; i < m.length; i++) {
        const [f0, v0] = m[i - 1], [f1, v1] = m[i];
        if ((v >= v0 && v <= v1) || (v <= v0 && v >= v1)) return v1 === v0 ? f0 : f0 + ((v - v0) / (v1 - v0)) * (f1 - f0);
      }
      return null;
    }
    const d = ax.lim[1] - ax.lim[0];
    return d ? (v - ax.lim[0]) / d : null;
  }
  const axisKeys = (on) => ({ x: on === "x2" || on === "x2y2" ? "x2" : "x", y: on === "y2" || on === "x2y2" ? "y2" : "y" });
  function toPixel(p, on, vx, vy) {
    const k = axisKeys(on);
    for (const s of parts(p)) {
      const fx = valToFrac(s.axes[k.x] || s.axes.x, vx), fy = valToFrac(s.axes[k.y] || s.axes.y, vy);
      if (fx === null || fy === null || fx < -1e-6 || fx > 1 + 1e-6 || fy < -1e-6 || fy > 1 + 1e-6) continue;
      return { x: s.box[0] + fx * (s.box[2] - s.box[0]), y: s.box[3] - fy * (s.box[3] - s.box[1]) };
    }
    return null;
  }
  function fromPixel(p, on, x, y) {
    const s = regionAt(p, x, y) || parts(p)[0];
    const k = axisKeys(on);
    const fx = (x - s.box[0]) / (s.box[2] - s.box[0]), fy = (s.box[3] - y) / (s.box[3] - s.box[1]);
    return { x: fracToVal(s.axes[k.x] || s.axes.x, fx), y: fracToVal(s.axes[k.y] || s.axes.y, fy) };
  }
  const hasCoords = (p) => !!(p.axes && p.axes.x && p.axes.y && p.axes.x.lim && p.axes.y.lim);

  // ------------------------------------------------------------------ hit test
  const POINTS_ONLY = new Set(["scatter", "bubble", "cmap_scatter", "strip", "scatter3d", "polar_scatter", "ternary_scatter", "labels"]);
  function distSeg(px, py, a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy;
    const u = l ? Math.max(0, Math.min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / l)) : 0;
    return Math.hypot(px - a[0] - u * dx, py - a[1] - u * dy);
  }
  function nearPts(o, x, y, tol, pointsOnly) {
    const pts = o.pts;
    if (!pts || !pts.length) return false;
    if (pointsOnly || pts.length === 1) return pts.some((q) => Math.hypot(q[0] - x, q[1] - y) <= tol);
    for (let i = 1; i < pts.length; i++) if (distSeg(x, y, pts[i - 1], pts[i]) <= tol) return true;
    return false;
  }
  /** A line or arrow is hit on the line, so its large box does not cover the points below it. */
  function noteHit(hp, n, x, y, tol) {
    if (!inBox(n.box, x, y, tol)) return false;
    if (n.kind !== "arrow" && n.kind !== "line") return true;
    const dp = DG.panel(S.doc, hp.id);
    const q = dp && dp.notes.find((v) => v.id === n.id);
    if (!q || !isNum(q.x2) || !isNum(q.y2)) return true;
    const a = notePixel(hp, q, q.x, q.y), b = notePixel(hp, q, q.x2, q.y2);
    return !a || !b ? true : distSeg(x, y, [a.x, a.y], [b.x, b.y]) <= tol;
  }
  function hitTest(x, y) {
    if (!S.hit || !S.hitOk) return null;
    const tol = 6 / imgScale();
    const list = [...(S.hit.panels || [])].reverse();
    for (const p of list) for (const n of p.notes || []) if (noteHit(p, n, x, y, tol)) return { kind: "note", panel: p.id, id: n.id };
    for (const p of list) if (p.legend && inBox(p.legend.box, x, y)) return { kind: "legend", panel: p.id };
    for (const p of list) {
      if (!inBox(p.box, x, y, tol)) continue;
      for (const f of p.fits || []) if (nearPts(f, x, y, tol, false)) return { kind: "fit", panel: p.id, id: f.id };
      for (const l of p.layers || []) if (nearPts(l, x, y, tol, POINTS_ONLY.has(l.type))) return { kind: "layer", panel: p.id, id: l.id };
      for (const f of p.fits || []) if (!f.pts && inBox(f.box, x, y)) return { kind: "fit", panel: p.id, id: f.id };
      for (const l of p.layers || []) if (!l.pts && inBox(l.box, x, y)) return { kind: "layer", panel: p.id, id: l.id };
      return { kind: "panel", panel: p.id };
    }
    // next to a plot: the axis there
    for (const p of list) {
      if (p.kind !== "cartesian" || !inBox(p.box, x, y, 46 / Math.min(1, imgScale()))) continue;
      const b = p.box;
      if (y > b[3]) return { kind: "axis", panel: p.id, axis: "x" };
      if (x < b[0]) return { kind: "axis", panel: p.id, axis: "y" };
      if (x > b[2] && p.axes.y2) return { kind: "axis", panel: p.id, axis: "y2" };
      if (y < b[1] && p.axes.x2) return { kind: "axis", panel: p.id, axis: "x2" };
    }
    return null;
  }

  // ------------------------------------------------------------------ the points of a selected fit
  let cache = {};
  async function loadFitPoints(id) {
    const j = await DG.api("api/fit/points", { doc: DG.serverDoc(), fit: id }, { quiet: true });
    if (!j || j.error !== undefined) { delete S.fitPts[id]; paint(); return; }
    S.fitPts[id] = j;
    delete cache[id];
    if (S.sel.kind === "fit" && S.sel.id === id) paint();
  }
  F.loadFitPoints = loadFitPoints;
  function fitPixels(id) {
    if (cache[id]) return cache[id];
    const d = S.fitPts[id];
    const hp = S.hit && (S.hit.panels || []).find((p) => (p.fits || []).some((f) => f.id === id));
    if (!d || !hp) return [];
    const out = [];
    for (let i = 0; i < d.rows.length; i++) {
      const q = toPixel(hp, d.on, d.x[i], d.y[i]);
      if (q) out.push({ row: d.rows[i], x: q.x, y: q.y });
    }
    cache[id] = out;
    return out;
  }
  function nearestFitPoint(id, x, y) {
    const tol = 8 / imgScale();
    let best = null, bd = tol;
    for (const q of fitPixels(id)) { const h = Math.hypot(q.x - x, q.y - y); if (h <= bd) { bd = h; best = q; } }
    return best;
  }
  function toggleOmit(id, row) {
    DG.change((d) => {
      for (const p of d.panels) {
        const f = p.fits.find((x) => x.id === id);
        if (!f) continue;
        const o = new Set(f.omit || []);
        if (o.has(row)) o.delete(row); else o.add(row);
        f.omit = [...o].sort((a, b) => a - b);
      }
    }, { struct: true });
  }

  // ------------------------------------------------------------------ pointer
  function down(e) {
    if (e.button !== 0 || !S.hit) return;
    const pt = pointer(e);
    ov.setPointerCapture(e.pointerId);
    ov.focus({ preventScroll: true });
    if (S.tool !== "select") {
      const p = panelAt(pt.x, pt.y);
      if (!p) { DG.toast(t("fig.in_panel"), "info"); return; }
      drag = { mode: "place", tool: S.tool, panel: p, a: pt, b: pt };
      return;
    }
    const h = hitTest(pt.x, pt.y);
    if (h && h.kind === "note" && !(S.sel.kind === "fit")) {
      const hp = S.hit.panels.find((p) => p.id === h.panel);
      const n = hp.notes.find((q) => q.id === h.id);
      drag = { mode: "move", hit: h, panel: hp, box: n.box, a: pt, b: pt };
      return;
    }
    const p = panelAt(pt.x, pt.y);
    const docP = p && DG.panel(S.doc, p.id);
    drag = { mode: p && S.hitOk && docP && (docP.kind || "cartesian") === "cartesian" && hasCoords(p) ? "zoom" : "click", panel: p, a: pt, b: pt };
  }
  function move(e) {
    const pt = pointer(e);
    if (drag) { drag.b = pt; paint(); return; }
    const p = panelAt(pt.x, pt.y);
    let text = "";
    if (p && S.hitOk && hasCoords(p)) {
      const q = fromPixel(p, "y", pt.x, pt.y);
      text = `x = ${DG.fmt(q.x, 5)}   y = ${DG.fmt(q.y, 5)}`;
      if (p.axes.y2) text += `   y₂ = ${DG.fmt(fromPixel(p, "y2", pt.x, pt.y).y, 5)}`;
      if (p.axes.x2) text += `   x₂ = ${DG.fmt(fromPixel(p, "x2", pt.x, pt.y).x, 5)}`;
    }
    hoverRow = null;
    if (S.sel.kind === "fit" && S.tool === "select") {
      const q = nearestFitPoint(S.sel.id, pt.x, pt.y);
      if (q) {
        hoverRow = q;
        const f = DG.locate(S.doc, S.sel);
        text = t((f && (f.omit || []).includes(q.row)) ? "fit.point_in" : "fit.point_out", { n: q.row + 1 });
      }
    }
    if (readout) readout.textContent = text;
    if (S.tool === "select") ov.style.cursor = hoverRow ? "pointer" : hitTest(pt.x, pt.y) ? "pointer" : p ? "crosshair" : "default";
    paint();
  }
  function up(e) {
    if (!drag) return;
    const d = drag;
    drag = null;
    d.b = pointer(e);
    const moved = Math.hypot(d.b.x - d.a.x, d.b.y - d.a.y) * imgScale();
    if (d.mode === "place") place(d, moved > 5);
    else if (d.mode === "move") { if (moved > 3) moveNote(d); else DG.select(d.hit); }
    else if (d.mode === "zoom" && moved > 6) applyZoom(d.panel, d.a, d.b);
    else clickAt(d.a.x, d.a.y);
    paint();
  }
  function clickAt(x, y) {
    if (S.sel.kind === "fit") {
      const q = nearestFitPoint(S.sel.id, x, y);
      if (q) { toggleOmit(S.sel.id, q.row); return; }
    }
    DG.select(hitTest(x, y) || { kind: "figure" });
  }

  // ------------------------------------------------------------------ zoom
  function applyZoom(hp, a, b) {
    if (parts(hp).length > 1) { DG.toast(t("fig.no_zoom_break"), "info"); return; }
    const box = hp.box;
    const fx = [(Math.min(a.x, b.x) - box[0]) / (box[2] - box[0]), (Math.max(a.x, b.x) - box[0]) / (box[2] - box[0])].map((v) => Math.max(0, Math.min(1, v)));
    const fy = [(box[3] - Math.max(a.y, b.y)) / (box[3] - box[1]), (box[3] - Math.min(a.y, b.y)) / (box[3] - box[1])].map((v) => Math.max(0, Math.min(1, v)));
    const keys = ["x", "y", "x2", "y2"].filter((k) => hp.axes[k] && hp.axes[k].lim);
    DG.change((d) => {
      const p = DG.panel(d, hp.id);
      if (!S.zoomBase[hp.id]) S.zoomBase[hp.id] = Object.fromEntries(keys.map((k) => { const q = (p.axes && p.axes[k]) || {}; return [k, { min: q.min, max: q.max }]; }));
      for (const k of keys) {
        const f = k[0] === "x" ? fx : fy;
        const v0 = fracToVal(hp.axes[k], f[0]), v1 = fracToVal(hp.axes[k], f[1]);
        if (v0 === null || v1 === null || v0 === v1) continue;
        p.axes[k] = p.axes[k] || {};
        p.axes[k].min = Math.min(v0, v1);
        p.axes[k].max = Math.max(v0, v1);
      }
    }, { struct: true });
  }
  F.resetZoom = function (pid) {
    const ids = pid ? [pid] : Object.keys(S.zoomBase);
    const known = ids.filter((id) => S.zoomBase[id] && DG.panel(S.doc, id));
    if (!known.length) {
      const hasLimits = S.doc.panels.filter((p) => !pid || p.id === pid).some((p) => ["x", "y", "x2", "y2"].some((k) => p.axes[k] && (isNum(p.axes[k].min) || isNum(p.axes[k].max))));
      if (!hasLimits) return;
      DG.change((d) => {
        for (const p of d.panels) {
          if (pid && p.id !== pid) continue;
          for (const k of ["x", "y", "x2", "y2"]) if (p.axes[k]) { delete p.axes[k].min; delete p.axes[k].max; }
        }
      }, { struct: true });
      return;
    }
    DG.change((d) => {
      for (const id of known) {
        const p = DG.panel(d, id);
        for (const [k, v] of Object.entries(S.zoomBase[id])) {
          if (!p.axes[k]) continue;
          if (v.min === undefined || v.min === null) delete p.axes[k].min; else p.axes[k].min = v.min;
          if (v.max === undefined || v.max === null) delete p.axes[k].max; else p.axes[k].max = v.max;
        }
        delete S.zoomBase[id];
      }
    }, { struct: true });
  };
  const isNum = (v) => typeof v === "number" && Number.isFinite(v);

  // ------------------------------------------------------------------ annotations
  function notePoint(hp, n, q) {
    if (n.coords === "data" && hasCoords(hp)) return fromPixel(hp, n.on || "y", q.x, q.y);
    if (n.coords === "figure") return { x: q.x / S.hit.image.width, y: 1 - q.y / S.hit.image.height };
    const b = hp.box;
    return { x: (q.x - b[0]) / (b[2] - b[0]), y: (b[3] - q.y) / (b[3] - b[1]) };
  }
  function notePixel(hp, n, x, y) {
    if (n.coords === "data" && hasCoords(hp)) return toPixel(hp, n.on || "y", x, y);
    if (n.coords === "figure") return { x: x * S.hit.image.width, y: (1 - y) * S.hit.image.height };
    const b = hp.box;
    return { x: b[0] + x * (b[2] - b[0]), y: b[3] - y * (b[3] - b[1]) };
  }
  function moveNote(dr) {
    const dx = dr.b.x - dr.a.x, dy = dr.b.y - dr.a.y;
    DG.change((d) => {
      const n = DG.locate(d, dr.hit);
      if (!n) return false;
      const a = notePixel(dr.panel, n, n.x, n.y);
      if (!a) return false;
      const na = notePoint(dr.panel, n, { x: a.x + dx, y: a.y + dy });
      if (isNum(n.x2) && isNum(n.y2)) {
        const b = notePixel(dr.panel, n, n.x2, n.y2);
        if (b) { const nb = notePoint(dr.panel, n, { x: b.x + dx, y: b.y + dy }); n.x2 = nb.x; n.y2 = nb.y; }
      }
      n.x = na.x; n.y = na.y;
      return true;
    }, { struct: true });
    DG.select(dr.hit);
  }
  async function place(dr, dragged) {
    const tool = dr.tool, hp = dr.panel;
    const coords = hasCoords(hp) ? "data" : "axes";
    const proto = { coords };
    const a = notePoint(hp, proto, dr.a);
    const two = !["text", "value"].includes(tool);
    const off = 46 / imgScale();
    const b = two ? notePoint(hp, proto, dragged ? dr.b : { x: Math.min(dr.a.x + off, hp.box[2]), y: Math.max(dr.a.y - off, hp.box[1]) }) : null;
    let extra = {};
    if (tool === "value") {
      const v = await pickValue();
      if (!v) { F.setTool("select"); return; }
      extra = { text: v.title, value: v.num, unit: v.unit || "", digits: 3 };
    } else if (tool === "text") extra = { text: t("note.default") };
    else if (tool === "arrow") extra = { text: "" };
    let sel = null;
    DG.change((d) => {
      const p = DG.panel(d, hp.id);
      const id = DG.newId("n", d);
      p.notes.push({ id, kind: tool, coords, x: a.x, y: a.y, ...(b ? { x2: b.x, y2: b.y } : {}), style: {}, ...extra });
      sel = { kind: "note", panel: p.id, id };
    }, { struct: true });
    F.setTool("select");
    DG.select(sel, { focus: tool === "text" ? "text" : "" });
  }
  /** A number for a value label: a fit parameter, a module value, or typed in. */
  async function pickValue() {
    const list = [];
    for (const r of Object.values(S.fits || {})) for (const q of r.params || []) if (isNum(q.value)) list.push({ title: `${q.name} (${r.id})`, num: q.value, unit: "" });
    for (const r of Object.values(S.fits || {})) if (r.stats && isNum(r.stats.r2)) list.push({ title: `R² (${r.id})`, num: r.stats.r2, unit: "" });
    list.push(...DG.Data.allValues());
    const name = el("input", { type: "text", maxlength: 80, value: "" });
    const num = el("input", { type: "text" });
    const unit = el("input", { type: "text", maxlength: 40 });
    const pick = list.length ? DG.sel([["", t("note.pick_value")], ...list.map((v, i) => [String(i), `${v.title} = ${DG.fmt(v.num, 5)}${v.unit ? " " + v.unit : ""}`])], "", (i) => {
      if (i === "") return;
      const v = list[+i];
      name.value = v.title; num.value = DG.plain(v.num); unit.value = v.unit || "";
    }) : null;
    const body = el("div", pick ? el("label", el("span", t("note.source")), pick) : null,
      el("div.grid2", el("label", el("span", t("note.text")), name), el("label", el("span", t("note.value")), num)), el("label", el("span", t("note.unit")), unit));
    const res = await g.LabDialog.open({ title: t("tool.value"), body, onOpen: () => (pick || num).focus(), check: () => {
      const v = DG.parse(num.value);
      return v === null ? { error: t("note.need_number"), field: num } : { title: name.value, num: v, unit: unit.value };
    } });
    return res;
  }

  // ------------------------------------------------------------------ overlay
  function selectionBox() {
    if (!S.hit || !S.hitOk) return null;
    const sel = S.sel;
    if (!sel.panel) return null;
    const hp = (S.hit.panels || []).find((p) => p.id === sel.panel);
    if (!hp) return null;
    if (sel.kind === "panel") return hp.box;
    if (sel.kind === "legend") return hp.legend && hp.legend.box;
    if (sel.kind === "note") { const q = (hp.notes || []).find((n) => n.id === sel.id); return q && q.box; }
    if (sel.kind === "layer") { const q = (hp.layers || []).find((n) => n.id === sel.id); return q && q.box; }
    if (sel.kind === "fit") { const q = (hp.fits || []).find((n) => n.id === sel.id); return q && q.box; }
    return null;
  }
  function axisEdge() {
    const sel = S.sel;
    if (sel.kind !== "axis" || !S.hit || !S.hitOk) return null;
    const hp = (S.hit.panels || []).find((p) => p.id === sel.panel);
    if (!hp) return null;
    const b = hp.box;
    return { x: [b[0], b[3], b[2], b[3]], y: [b[0], b[1], b[0], b[3]], y2: [b[2], b[1], b[2], b[3]], x2: [b[0], b[1], b[2], b[1]] }[sel.axis] || null;
  }
  function paint() {
    if (!ctx) return;
    const W = ov.clientWidth, H = ov.clientHeight;
    ctx.clearRect(0, 0, W, H);
    if (!S.hit || !hasLayers()) return;
    const k = imgScale();
    const acc = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() || "#4338ca";
    ctx.lineWidth = 1.2;
    ctx.strokeStyle = acc;
    ctx.fillStyle = acc;
    const b = selectionBox();
    if (b) { ctx.setLineDash([4, 3]); ctx.strokeRect(b[0] * k - 1, b[1] * k - 1, (b[2] - b[0]) * k + 2, (b[3] - b[1]) * k + 2); ctx.setLineDash([]); }
    const e = axisEdge();
    if (e) { ctx.lineWidth = 2.5; ctx.beginPath(); ctx.moveTo(e[0] * k, e[1] * k); ctx.lineTo(e[2] * k, e[3] * k); ctx.stroke(); ctx.lineWidth = 1.2; }
    if (S.sel.kind === "fit") paintFitPoints(k, acc);
    if (drag && drag.mode === "zoom" && Math.hypot(drag.b.x - drag.a.x, drag.b.y - drag.a.y) * k > 6) {
      const x = Math.min(drag.a.x, drag.b.x) * k, y = Math.min(drag.a.y, drag.b.y) * k, w = Math.abs(drag.b.x - drag.a.x) * k, h = Math.abs(drag.b.y - drag.a.y) * k;
      ctx.globalAlpha = 0.12; ctx.fillRect(x, y, w, h); ctx.globalAlpha = 1; ctx.strokeRect(x, y, w, h);
    }
    if (drag && drag.mode === "move" && drag.box) {
      const dx = drag.b.x - drag.a.x, dy = drag.b.y - drag.a.y, q = drag.box;
      ctx.setLineDash([3, 3]); ctx.strokeRect((q[0] + dx) * k, (q[1] + dy) * k, (q[2] - q[0]) * k, (q[3] - q[1]) * k); ctx.setLineDash([]);
    }
    if (drag && drag.mode === "place" && !["text", "value"].includes(drag.tool)) {
      ctx.setLineDash([3, 3]);
      const a = drag.a, z = drag.b;
      if (drag.tool === "rect") ctx.strokeRect(a.x * k, a.y * k, (z.x - a.x) * k, (z.y - a.y) * k);
      else if (drag.tool === "ellipse") { ctx.beginPath(); ctx.ellipse((a.x + z.x) / 2 * k, (a.y + z.y) / 2 * k, Math.abs(z.x - a.x) / 2 * k, Math.abs(z.y - a.y) / 2 * k, 0, 0, 7); ctx.stroke(); }
      else { ctx.beginPath(); ctx.moveTo(a.x * k, a.y * k); ctx.lineTo(z.x * k, z.y * k); ctx.stroke(); }
      ctx.setLineDash([]);
    }
  }
  function paintFitPoints(k, acc) {
    const f = DG.locate(S.doc, S.sel);
    if (!f) return;
    const omit = new Set(f.omit || []);
    const pts = fitPixels(S.sel.id);
    const showAll = pts.length <= 1500;
    for (const q of pts) {
      const off = omit.has(q.row);
      if (!off && !showAll) continue;
      ctx.beginPath();
      ctx.arc(q.x * k, q.y * k, off ? 5 : 2.2, 0, 7);
      if (off) {
        ctx.strokeStyle = "#dc2626"; ctx.lineWidth = 1.6; ctx.stroke();
        ctx.beginPath(); ctx.moveTo(q.x * k - 3.4, q.y * k - 3.4); ctx.lineTo(q.x * k + 3.4, q.y * k + 3.4); ctx.moveTo(q.x * k + 3.4, q.y * k - 3.4); ctx.lineTo(q.x * k - 3.4, q.y * k + 3.4); ctx.stroke();
        ctx.strokeStyle = acc; ctx.lineWidth = 1.2;
      } else { ctx.globalAlpha = 0.55; ctx.fill(); ctx.globalAlpha = 1; }
    }
    if (hoverRow) { ctx.beginPath(); ctx.arc(hoverRow.x * k, hoverRow.y * k, 7, 0, 7); ctx.stroke(); }
  }
  F.paint = paint;

  // ------------------------------------------------------------------ type picker and adding plots
  function typeButton(id, onPick, off) {
    const ic = DG.ICONS[id] || DG.ICONS.line;
    return el("button.typeb" + (off ? ".off" : ""), { type: "button", "data-type": id, title: t("type." + id), onclick: () => onPick(id) }, DG.icon(ic, 20), el("span", t("type." + id)));
  }
  /** All layer types by family; what fits the chosen columns first, the rest folded. */
  F.typePicker = function (onPick) {
    const pc = DG.pickedColumns();
    const known = new Set(S.meta.layer_types);
    const fams = DG.FAMILIES.map(([f, ids]) => [f, ids.filter((x) => known.has(x))]);
    const listed = new Set(fams.flatMap(([, ids]) => ids));
    const rest = S.meta.layer_types.filter((x) => !listed.has(x));
    if (rest.length) fams.push(["other", rest]);
    const hasData = pc.num.length + pc.txt.length > 0;
    const fits = (x) => DG.typeFits(x, pc.num.length, pc.txt.length);
    const good = fams.map(([f, ids]) => [f, ids.filter(fits)]).filter(([, ids]) => ids.length);
    const other = fams.map(([f, ids]) => [f, ids.filter((x) => !fits(x))]).filter(([, ids]) => ids.length);
    const block = ([f, ids], off) => el("div.fam", el("h4", t("fam." + f)), el("div.types", ids.map((x) => typeButton(x, onPick, off))));
    return el("div.picker", good.map((x) => block(x, false)),
      other.length ? el("details.fold", el("summary", hasData ? t("pick.others", { n: other.reduce((a, [, i]) => a + i.length, 0) }) : t("pick.need_data")), other.map((x) => block(x, true))) : null);
  };
  const ERR_TYPES = new Set(["line", "scatter", "step", "bar"]);
  F.layerFrom = (spec, d) => ({ id: DG.newId("l", d), style: {}, ops: [], err: {}, opts: {}, ...spec });
  /** A new panel in the first free cell; the grid grows when there is none. An inset sits on its main panel and takes no cell. */
  F.newPanel = function (d, kind, o) {
    const f = d.figure;
    f.grid = f.grid || {};
    let rows = f.grid.rows || 1, cols = f.grid.cols || 1;
    const inset = !!(o && o.inset);
    const used = new Set();
    for (const p of d.panels) {
      if (p.inset) continue;
      const a = p.at || {};
      for (let r = a.row || 0; r < (a.row || 0) + (a.rowspan || 1); r++) for (let c = a.col || 0; c < (a.col || 0) + (a.colspan || 1); c++) used.add(r + ":" + c);
    }
    let cell = inset ? [0, 0] : null;
    for (let r = 0; r < rows && !cell; r++) for (let c = 0; c < cols && !cell; c++) if (!used.has(r + ":" + c)) cell = [r, c];
    if (!cell) {
      if (cols <= rows) { cell = [0, cols]; cols++; } else { cell = [rows, 0]; rows++; }
      f.grid.rows = rows; f.grid.cols = cols;
      f.grid.width_ratios = []; f.grid.height_ratios = [];
    }
    const p = { id: DG.newId("p", d), kind, at: { row: cell[0], col: cell[1], rowspan: 1, colspan: 1 }, title: "", axes: { x: {}, y: {} }, layers: [], fits: [], notes: [], legend: {}, share: {}, view: {}, aspect: "auto" };
    d.panels.push(p);
    return p;
  };
  F.addPlot = function (type) {
    const pc = DG.pickedColumns();
    const needs = (DG.ROLES[type] || []).length > 0;
    if (needs && !pc.num.length && !pc.txt.length) { DG.toast(t("pick.first_data"), "info"); return false; }
    if (needs && !DG.typeFits(type, pc.num.length, pc.txt.length)) { DG.toast(t("pick.no_fit", { t: t("type." + type) }), "info"); }
    const specs = DG.assign(type, pc).filter((x) => !needs || x.y || x.x || (x.ys && x.ys.length));
    if (!specs.length) { DG.toast(t("pick.no_fit", { t: t("type." + type) }), "info"); return false; }
    const kind = DG.typeKind(type);
    let sel = null;
    DG.change((d) => {
      let p = DG.currentPanel(d);
      const pk = p.kind || "cartesian";
      const fits = pk === kind || (type === "refline" && pk === "polar");
      if (!fits) { if (p.layers.length) p = F.newPanel(d, kind); else p.kind = kind; }
      let last = null;
      for (const s of specs) {
        last = F.layerFrom(s, d);
        // a column with its own uncertainty brings its error bars along
        const yc = s.y && ERR_TYPES.has(type) ? DG.columns(pc.table).find((c) => c.key === s.y) : null;
        if (yc && yc.u) last.err = { y: { kind: "u" } };
        p.layers.push(last);
      }
      sel = { kind: "layer", panel: p.id, id: last.id };
    }, { struct: true });
    S.pick.cols = [];
    DG.Data.render();
    DG.select(sel);
    return true;
  };

  // ------------------------------------------------------------------ presets and palettes
  F.styleControls = function () {
    const style = (S.doc.figure && S.doc.figure.style) || {};
    const preset = DG.sel(S.meta.presets.map((p) => [p.id, DG.name(p)]), style.preset || (S.meta.presets[0] && S.meta.presets[0].id), (v) => {
      DG.change((d) => { DG.setPath(d.figure, "style.preset", v); }, { key: "fig.preset" });
    }, { "aria-label": t("fig.preset") });
    const pals = el("div.palettes", S.meta.palettes.map((p) => el("button.pal" + ((style.palette || S.meta.palettes[0].id) === p.id ? ".on" : ""), {
      type: "button", title: DG.name(p), "aria-label": DG.name(p),
      onclick: (e) => {
        DG.change((d) => { DG.setPath(d.figure, "style.palette", p.id); }, { key: "fig.palette" });
        DG.$$(".pal", e.currentTarget.parentElement).forEach((b) => b.classList.remove("on"));
        e.currentTarget.classList.add("on");
      },
    }, (p.colors || []).slice(0, 6).map((c) => el("i", { style: `background:${/^#[0-9a-fA-F]{3,8}$/.test(c) ? c : "#888"}` })))));
    return el("div.stylectl", el("label", el("span", t("fig.preset")), preset), el("div", el("span.lab", t("fig.palette")), pals));
  };

  // ------------------------------------------------------------------ start card
  function showStart() {
    if (!startBox || !S.doc || !S.meta) return;
    const show = !hasLayers();
    wrap.style.visibility = show ? "hidden" : "";
    startBox.hidden = !show;
    if (!show) { startBox.replaceChildren(); return; }
    const hasTable = S.doc.tables.length > 0;
    const src = [
      [t("data.paste"), () => DG.Data.paste()],
      [t("data.file"), () => DG.Data.file()],
      g.LabImport && DG.OV && DG.OV.ok ? [t("data.dataset"), () => DG.OV.importDataset({})] : null,
      DG.underHub() ? [t("data.module"), () => DG.Data.fromModule()] : null,
      [t("data.example"), () => DG.Data.example()],
    ].filter(Boolean);
    startBox.replaceChildren(el("div.startcard",
      el("h2", t("start.title")),
      el("div.step" + (hasTable ? ".done" : ""), el("b", "1"), el("div", el("div.steph", hasTable ? t("start.data_ok", { n: S.doc.tables.length }) : t("start.data")),
        hasTable ? null : el("div.btnrow", src.map(([l, f]) => DG.btn(l, f))))),
      el("div.step", el("b", "2"), el("div", el("div.steph", t("start.type")), hasTable ? el("p.hint", pickHint()) : null, F.typePicker((x) => F.addPlot(x)))),
      el("details.fold", el("summary", t("start.look")), F.styleControls()),
    ));
  }
  function pickHint() {
    const pc = DG.pickedColumns();
    return pc.explicit ? t("start.picked", { n: pc.num.length + pc.txt.length }) : t("start.all_cols");
  }
  F.refreshStart = showStart;

  // ------------------------------------------------------------------ table view
  const VIEW = { rows: 200 };
  let lowerBody = null;
  F.mountLower = function (host) {
    lowerBody = host;
    F.renderLower();
  };
  F.renderLower = async function () {
    if (!lowerBody) return;
    const tabs = S.doc.tables;
    if (!tabs.length) { lowerBody.replaceChildren(el("p.hint", t("lower.none"))); return; }
    if (!tabs.some((x) => x.id === S.view.tableId)) { S.view.tableId = (S.pick.table && DG.table(S.pick.table) ? S.pick.table : tabs[0].id); S.view.r0 = 0; }
    const id = S.view.tableId;
    const r0 = S.view.r0 || 0;
    const j = await DG.api("api/table/preview", { doc: DG.serverDoc(), table: id, r0, r1: r0 + VIEW.rows }, { quiet: true });
    if (S.view.tableId !== id || !lowerBody) return;
    if (!j || j.error !== undefined) { lowerBody.replaceChildren(el("div.errbox", DG.msg(j) || t("err.server"))); return; }
    const excluded = new Set(j.excluded || []);
    const x = DG.table(id);
    const editable = x && x.source.type !== "dataset";
    const cols = j.columns || [];
    /** A cell of a formula column says how it was calculated (with the numbers of its row); any other cell is a reading. */
    const cellMark = (c, i) => {
      const src = c.formula || ((x && x.derived) || []).filter((d) => d.key === c.key).map((d) => d.formula)[0], v = (j.values[c.key] || [])[i];
      if (!src || typeof v !== "number") return { "data-lab-plain": true };
      const words = new Set(String(src).match(/[A-Za-z_][A-Za-z0-9_]*/g) || []);
      const inputs = cols.filter((q) => q.key !== c.key && (words.has(q.key) || words.has(q.name)) && typeof (j.values[q.key] || [])[i] === "number")
        .map((q) => `\\mathrm{${DG.texWords(words.has(q.key) ? q.key : q.name)}} = ${DG.tex(j.values[q.key][i])}`);
      const name = `\\mathrm{${DG.texWords(c.name)}}`, ex = `\\mathrm{${DG.texWords(src)}}`;
      return { "data-lab-label": c.name + (c.unit ? ` [${c.unit}]` : ""), "data-lab-eq": `${name} = ${ex}`,
        "data-lab-eqn": `${name} = ${ex}${inputs.length ? `\\;(${inputs.join(",\\;")})` : ""} = ${DG.tex(v)}` };
    };
    const head = el("tr", el("th.rown", "#"), cols.map((c) => el("th", { title: c.formula || "" }, c.name, c.unit ? el("span.dim", ` [${c.unit}]`) : null)));
    const n = Math.max(0, Math.min(j.rows, j.r1) - j.r0);
    const body = [];
    for (let i = 0; i < n; i++) {
      const row = j.r0 + i;
      body.push(el("tr" + (excluded.has(row) ? ".excl" : ""), el("td.rown", { "data-lab-plain": true }, row + 1), cols.map((c) => {
        const v = (j.values[c.key] || [])[i];
        const td = el("td" + (typeof v === "number" ? ".num" : ""), cellMark(c, i), v === null || v === undefined ? "" : typeof v === "number" ? DG.fmt(v, 8) : String(v));
        if (editable && !c.derived) { td.title = t("lower.edit"); td.addEventListener("dblclick", () => editCell(td, id, c, row, v)); }
        return td;
      })));
    }
    const bar = el("div.lowerbar",
      DG.sel(tabs.map((q) => [q.id, q.name]), id, (v) => { S.view.tableId = v; S.view.r0 = 0; F.renderLower(); }, { "aria-label": t("lower.table") }),
      el("span.dim", { "data-lab-plain": true }, t("lower.rows", { a: j.rows ? j.r0 + 1 : 0, b: Math.min(j.r1, j.rows), n: j.rows })),
      DG.btn("‹", () => { S.view.r0 = Math.max(0, r0 - VIEW.rows); F.renderLower(); }, "mini", t("lower.prev")),
      DG.btn("›", () => { if (r0 + VIEW.rows < j.rows) { S.view.r0 = r0 + VIEW.rows; F.renderLower(); } }, "mini", t("lower.next")),
      excluded.size ? el("span.tag.warn", { "data-lab-plain": true }, t("lower.excluded", { n: excluded.size })) : null);
    lowerBody.replaceChildren(bar, el("div.lowerscroll", el("table.grid", el("thead", head), el("tbody", body))));
  };
  /** A cell of an inline table. The values list is copied, so undo keeps the old one. */
  function editCell(td, tid, c, row, old) {
    const input = el("input.cell", { type: "text", value: typeof old === "number" ? DG.plain(old) : old === null || old === undefined ? "" : String(old) });
    td.replaceChildren(input);
    input.focus(); input.select();
    let done = false;
    const finish = (keep) => {
      if (done) return;
      done = true;
      if (!keep) { F.renderLower(); return; }
      const txt = input.value.trim();
      const v = c.dtype === "text" ? txt : txt === "" ? null : DG.parse(txt);
      if (c.dtype !== "text" && txt !== "" && v === null) { DG.toast(t("note.need_number"), true); F.renderLower(); return; }
      DG.change((d) => {
        const q = DG.table(tid, d).columns.find((z) => z.key === c.key);
        if (!q || !q.values) return false;
        const copy = q.values.slice();
        copy[row] = v;
        q.values = copy;
        return true;
      }, { struct: true });
    };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") finish(true); else if (e.key === "Escape") finish(false); });
    input.addEventListener("blur", () => finish(true));
  }
  DG.on("show-table", (id) => { S.view.tableId = id; S.view.r0 = 0; DG.emit("open-lower"); F.renderLower(); });
})(window);
