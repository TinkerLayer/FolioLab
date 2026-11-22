/* Gemeinsame Bausteine für Diagramme (LabPlot). Braucht labcore.js. Alle Teile sind einzeln verwendbar: ein Modul mit eigenem
 * Zeichnen übernimmt zuerst dpr(), dann ticks/drawAxes(), dann view() für Zoom und Verschieben, dann den Export.
 *
 *   LabPlot.dpr(canvas, {w, h, scale: true}) → {w, h, ratio, ctx}      Zeichenfläche auf Anzeigegrösse × devicePixelRatio, ctx skaliert
 *   LabPlot.mapper(area, view, {invertX, invertY}) → {x, y, ix, iy}    Daten ↔ Pixel (area {l,t,r,b} in CSS-Pixeln); rein
 *   LabPlot.zoomAt(view, ax, ay, factor, axes) / panBy / boxView / fit  Ansichtsrechnung (view {x0, x1, y0, y1}); rein
 *   const V = LabPlot.view(el, {                                        Zoomen, Verschieben, Fadenkreuz-Anzeige
 *       plotArea: () => ({l, t, r, b}),        Zeichenfläche innerhalb von el (Pixel); Standard: ganzes Element
 *       get: () => view, set: (v) => {…},      aktuelle Ansicht lesen / neue Ansicht setzen und neu zeichnen
 *       bounds: () => view,                    volle Ausdehnung (Zurücksetzen, Grenze beim Herauszoomen)
 *       tools: ["zoom", "pan", "cursor"], tool: "zoom",   Ziehen = Rahmen aufziehen bzw. verschieben; Umschalt = das andere
 *       axes: "xy" | "x" | "y", wheel: "xy",   Rahmen-/Radzoom nur in x? (Rad: Umschalt = nur x, Alt = nur y)
 *       invertX: false | () => bool,           x-Achse läuft von hoch nach niedrig (Wellenzahl)
 *       onCursor: (pt | null, ev) => {…},      pt {x, y, px, py} in Daten- und Pixelkoordinaten
 *       onClick: (pt, ev) => {…},              Klick ohne Ziehen
 *       readout: element, fmt: (pt) => text    optionale fertige Anzeige der Zeigerposition })
 *       → {reset(), zoom(factor), setTool(t), tool, destroy()}   Doppelklick setzt zurück; Taste „0“ über LabKeys auf V.reset
 *   LabPlot.ticks(a, b, n)                                               = LabCore.num.nice
 *   LabPlot.drawAxes(ctx, {area, view, invertX, xLabel, yLabel, grid, nx, ny, theme})   Gitter, Teilstriche, Zahlen, Achsentitel
 *   LabPlot.exportPng(canvas, name, {background})                        Zeichenfläche als PNG (Hintergrund wie das Farbschema)
 *   LabPlot.exportSvg(svgEl, name, {background, inlineStyles})           SVG mit aufgelösten Farben und Schrift (kein BOM)
 *   LabPlot.exportSvgAsPng(svgEl, name, {scale, background})             SVG-Diagramm als PNG
 *   LabPlot.theme() → {ink, muted, line, bg, soft, accent, dark}        liest die CSS-Variablen der Seite; LabPlot.onTheme(fn) → off()
 *   LabPlot.palette(n) → n Farben (zyklisch)
 */
(function (g) {
  "use strict";
  const C = g.LabCore;
  if (!C) { console.warn("labplot.js braucht labcore.js (vorher einbinden)."); return; }
  const { L, num, clamp } = C;

  // ------------------------------------------------------------------ Rechnen (rein)
  /** Daten ↔ Pixel. view {x0,x1,y0,y1}, area {l,t,r,b}; y läuft nach oben (invertY dreht), x nach rechts (invertX dreht). */
  function mapper(area, view, o) {
    o = o || {};
    const w = area.r - area.l, h = area.b - area.t;
    const sx = view.x1 - view.x0 || 1, sy = view.y1 - view.y0 || 1;
    return {
      x: (v) => { const f = (v - view.x0) / sx; return area.l + (o.invertX ? 1 - f : f) * w; },
      y: (v) => { const f = (v - view.y0) / sy; return o.invertY ? area.t + f * h : area.b - f * h; },
      ix: (p) => { const f = (p - area.l) / (w || 1); return view.x0 + (o.invertX ? 1 - f : f) * sx; },
      iy: (p) => { const f = (p - area.t) / (h || 1); return o.invertY ? view.y0 + f * sy : view.y1 - f * sy; },
    };
  }
  const axesOf = (a) => ({ x: a !== "y", y: a !== "x" });
  /** Um den Punkt (ax, ay) vergrössern (factor > 1) oder verkleinern; der Punkt bleibt an seiner Stelle. */
  function zoomAt(v, ax, ay, factor, axes) {
    const A = typeof axes === "object" && axes ? axes : axesOf(axes || "xy");
    const f = factor > 0 && Number.isFinite(factor) ? factor : 1;
    const o = { ...v };
    if (A.x) { o.x0 = ax - (ax - v.x0) / f; o.x1 = ax + (v.x1 - ax) / f; }
    if (A.y) { o.y0 = ay - (ay - v.y0) / f; o.y1 = ay + (v.y1 - ay) / f; }
    return o;
  }
  const panBy = (v, dx, dy) => ({ x0: v.x0 + dx, x1: v.x1 + dx, y0: v.y0 + dy, y1: v.y1 + dy });
  /** Ansicht aus zwei Eckpunkten in Datenkoordinaten; bei axes "x"/"y" bleibt die andere Achse */
  function boxView(v, p0, p1, axes) {
    const A = axesOf(axes || "xy");
    return {
      x0: A.x ? Math.min(p0.x, p1.x) : v.x0, x1: A.x ? Math.max(p0.x, p1.x) : v.x1,
      y0: A.y ? Math.min(p0.y, p1.y) : v.y0, y1: A.y ? Math.max(p0.y, p1.y) : v.y1,
    };
  }
  /** Ansicht in die Grenzen b einpassen: nie grösser als b, nie darüber hinaus verschoben, nie kleiner als minFrac der Breite */
  function fit(v, b, minFrac) {
    if (!b) return v;
    const mf = minFrac === undefined ? 1e-6 : minFrac;
    const one = (lo, hi, blo, bhi) => {
      const bs = bhi - blo;
      let s = hi - lo;
      if (!(s > 0) || !Number.isFinite(s)) return [blo, bhi];
      if (s >= bs) return [blo, bhi];
      if (s < bs * mf) { const c = (lo + hi) / 2; s = bs * mf; lo = c - s / 2; hi = c + s / 2; }
      if (lo < blo) { hi += blo - lo; lo = blo; }
      if (hi > bhi) { lo -= hi - bhi; hi = bhi; }
      return [lo, hi];
    };
    const x = one(v.x0, v.x1, b.x0, b.x1), y = one(v.y0, v.y1, b.y0, b.y1);
    return { x0: x[0], x1: x[1], y0: y[0], y1: y[1] };
  }

  // ------------------------------------------------------------------ Zeichenfläche, Farben
  function dpr(canvas, o) {
    o = o || {};
    const r = canvas.getBoundingClientRect();
    const w = Math.max(1, o.w !== undefined ? o.w : r.width), h = Math.max(1, o.h !== undefined ? o.h : r.height);
    const ratio = o.ratio || window.devicePixelRatio || 1;
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    const ctx = canvas.getContext("2d");
    if (o.scale !== false) ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    return { w, h, ratio, ctx };
  }
  const COLORS = ["#007b83", "#c2410c", "#4338ca", "#15803d", "#a21caf", "#b45309", "#0369a1", "#be123c", "#4d7c0f", "#7c3aed"];
  const palette = (n) => Array.from({ length: n === undefined ? COLORS.length : n }, (_, i) => COLORS[i % COLORS.length]);

  function theme() {
    const cs = getComputedStyle(document.documentElement);
    const v = (name, d) => (cs.getPropertyValue(name) || "").trim() || d;
    const dark = g.LabUI && g.LabUI.isDark ? g.LabUI.isDark() : !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
    return { ink: v("--ink", dark ? "#e6e9ec" : "#1b2024"), muted: v("--muted", dark ? "#9aa4ad" : "#5d6770"), line: v("--line", dark ? "#343b42" : "#d6dbe0"),
      bg: v("--plot-bg", v("--panel", dark ? "#1d2126" : "#ffffff")), soft: v("--soft", dark ? "#272c32" : "#eef1f3"), accent: v("--accent", "#2a6fdb"), dark };
  }
  const themeFns = [];
  let themeBound = false;
  function onTheme(fn) {
    themeFns.push(fn);
    if (!themeBound) {
      themeBound = true;
      let q = 0;
      const fire = () => { clearTimeout(q); q = setTimeout(() => themeFns.slice().forEach((f) => { try { f(theme()); } catch (e) { console.warn(e); } }), 0); };
      try { window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", fire); } catch (e) { /* alter Browser */ }
      window.addEventListener("folio-theme", fire);
      window.addEventListener("storage", (e) => { if (e.key === "folio.theme") fire(); });
      try { new MutationObserver(fire).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] }); } catch (e) { /* ohne */ }
      if (g.LabUI && g.LabUI.onTheme) g.LabUI.onTheme(fire);
    }
    return () => { const i = themeFns.indexOf(fn); if (i >= 0) themeFns.splice(i, 1); };
  }

  // ------------------------------------------------------------------ Achsen
  function tickLabel(v, step) {
    const a = Math.abs(v);
    if (a >= 1e6 || (a !== 0 && a < 1e-4)) return num.fmt(v, { sig: 3, minus: true });
    return num.fmt(v, { dec: Math.min(8, num.stepDecimals(step)), minus: true });
  }
  function drawAxes(ctx, o) {
    const th = o.theme || theme(), a = o.area, v = o.view;
    const m = mapper(a, v, { invertX: o.invertX, invertY: o.invertY });
    const xt = num.nice(v.x0, v.x1, o.nx || 6), yt = num.nice(v.y0, v.y1, o.ny || 5);
    const font = o.font || "11px system-ui, sans-serif";
    ctx.save();
    ctx.font = font;
    ctx.lineWidth = 1;
    ctx.fillStyle = th.muted;
    ctx.strokeStyle = th.line;
    const sx = xt.length > 1 ? xt[1] - xt[0] : 1, sy = yt.length > 1 ? yt[1] - yt[0] : 1;
    ctx.textAlign = "center"; ctx.textBaseline = "top";
    for (const t of xt) {
      const px = Math.round(m.x(t)) + 0.5;
      if (o.grid !== false) { ctx.beginPath(); ctx.moveTo(px, a.t); ctx.lineTo(px, a.b); ctx.stroke(); }
      ctx.fillText(o.fmtX ? o.fmtX(t) : tickLabel(t, sx), px, a.b + 5);
    }
    ctx.textAlign = "right"; ctx.textBaseline = "middle";
    for (const t of yt) {
      const py = Math.round(m.y(t)) + 0.5;
      if (o.grid !== false) { ctx.beginPath(); ctx.moveTo(a.l, py); ctx.lineTo(a.r, py); ctx.stroke(); }
      ctx.fillText(o.fmtY ? o.fmtY(t) : tickLabel(t, sy), a.l - 6, py);
    }
    ctx.strokeStyle = th.muted;
    ctx.strokeRect(Math.round(a.l) + 0.5, Math.round(a.t) + 0.5, Math.round(a.r - a.l), Math.round(a.b - a.t));
    ctx.fillStyle = th.ink;
    if (o.xLabel) { ctx.textAlign = "center"; ctx.textBaseline = "bottom"; ctx.fillText(o.xLabel, (a.l + a.r) / 2, a.b + (o.xLabelDy || 34)); }
    if (o.yLabel) { ctx.save(); ctx.translate(a.l - (o.yLabelDx || 46), (a.t + a.b) / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = "center"; ctx.textBaseline = "bottom"; ctx.fillText(o.yLabel, 0, 0); ctx.restore(); }
    ctx.restore();
    return { xt, yt };
  }

  // ------------------------------------------------------------------ Zoomen, Verschieben, Anzeige
  const BOX_CSS = `.lab-zoombox{position:absolute;pointer-events:none;border:1px dashed var(--accent,#2a6fdb);background:color-mix(in srgb,var(--accent,#2a6fdb) 14%,transparent);z-index:5}`;
  function view(el, o) {
    o = o || {};
    C.layerCss("lab-plot-css", BOX_CSS);
    const tools = new Set(o.tools || ["zoom", "pan", "cursor"]);
    let tool = o.tool && tools.has(o.tool) ? o.tool : tools.has("zoom") ? "zoom" : tools.has("pan") ? "pan" : null;
    const inv = () => (typeof o.invertX === "function" ? !!o.invertX() : !!o.invertX);
    const area = () => (o.plotArea ? o.plotArea() : { l: 0, t: 0, r: el.clientWidth, b: el.clientHeight });
    const bounds = () => (o.bounds ? o.bounds() : null);
    const map = (v) => mapper(area(), v || o.get(), { invertX: inv() });
    const apply = (v) => { if (v) o.set(fit(v, bounds())); };
    const local = (e) => { const r = el.getBoundingClientRect(); return { px: e.clientX - r.left, py: e.clientY - r.top }; };
    const inside = (p) => { const a = area(); return p.px >= a.l && p.px <= a.r && p.py >= a.t && p.py <= a.b; };
    const point = (p) => { const m = map(); return { x: m.ix(p.px), y: m.iy(p.py), px: p.px, py: p.py }; };
    if (getComputedStyle(el).position === "static") el.style.position = "relative";
    el.style.touchAction = "none";
    const oldCursor = el.style.cursor;
    const setCursor = () => { el.style.cursor = tool === "pan" ? "grab" : tool === "zoom" ? "crosshair" : oldCursor; };
    setCursor();

    const ptrs = new Map();
    let drag = null, box = null, pinch = null;
    const showBox = (x0, y0, x1, y1) => {
      if (!box) { box = document.createElement("div"); box.className = "lab-zoombox"; el.appendChild(box); }
      const a = area(), axes = o.axes || "xy";
      const l = axes === "y" ? a.l : Math.max(a.l, Math.min(x0, x1)), r = axes === "y" ? a.r : Math.min(a.r, Math.max(x0, x1));
      const t = axes === "x" ? a.t : Math.max(a.t, Math.min(y0, y1)), b = axes === "x" ? a.b : Math.min(a.b, Math.max(y0, y1));
      Object.assign(box.style, { left: l + "px", top: t + "px", width: Math.max(0, r - l) + "px", height: Math.max(0, b - t) + "px" });
    };
    const hideBox = () => { if (box) { box.remove(); box = null; } };
    const readout = (pt) => {
      if (!o.readout) return;
      o.readout.textContent = pt ? (o.fmt ? o.fmt(pt) : `x = ${num.fmt(pt.x, { sig: 5 })} · y = ${num.fmt(pt.y, { sig: 5 })}`) : "";
    };

    const down = (e) => {
      if (e.button !== 0 && e.button !== 1) return;
      const p = local(e);
      if (!inside(p)) return;
      ptrs.set(e.pointerId, p);
      try { el.setPointerCapture(e.pointerId); } catch (x) { /* nicht möglich */ }
      if (ptrs.size === 2 && tools.has("zoom")) {            // zwei Finger: Zusammenziehen zoomt um die Mitte
        const [a, b] = Array.from(ptrs.values());
        pinch = { d0: Math.hypot(a.px - b.px, a.py - b.py) || 1, v0: o.get(), mid: { px: (a.px + b.px) / 2, py: (a.py + b.py) / 2 } };
        drag = null; hideBox();
        return;
      }
      let mode = e.button === 1 || e.shiftKey ? (tool === "zoom" ? "pan" : "zoom") : tool;
      if (!tools.has(mode)) mode = null;
      if (!mode) return;
      e.preventDefault();
      drag = { mode, p0: p, v0: o.get(), moved: false };
      if (mode === "pan") el.style.cursor = "grabbing";
    };
    const move = (e) => {
      const p = local(e);
      if (ptrs.has(e.pointerId)) ptrs.set(e.pointerId, p);
      if (pinch && ptrs.size >= 2) {
        const [a, b] = Array.from(ptrs.values()), d = Math.hypot(a.px - b.px, a.py - b.py) || 1;
        const m0 = mapper(area(), pinch.v0, { invertX: inv() });
        apply(zoomAt(pinch.v0, m0.ix(pinch.mid.px), m0.iy(pinch.mid.py), d / pinch.d0, o.axes || "xy"));
        return;
      }
      if (drag) {
        const dx = p.px - drag.p0.px, dy = p.py - drag.p0.py;
        if (!drag.moved && Math.hypot(dx, dy) < 4) return;
        drag.moved = true;
        if (drag.mode === "pan") {
          const m0 = mapper(area(), drag.v0, { invertX: inv() }), axes = axesOf(o.axes || "xy");
          apply(panBy(drag.v0, axes.x ? m0.ix(drag.p0.px) - m0.ix(p.px) : 0, axes.y ? m0.iy(drag.p0.py) - m0.iy(p.py) : 0));
        } else showBox(drag.p0.px, drag.p0.py, p.px, p.py);
        return;
      }
      if (tools.has("cursor")) {
        const pt = inside(p) ? point(p) : null;
        readout(pt);
        if (o.onCursor) o.onCursor(pt, e);
      }
    };
    const up = (e) => {
      const p = local(e);
      ptrs.delete(e.pointerId);
      if (pinch) { if (ptrs.size < 2) pinch = null; return; }
      if (!drag) return;
      const d = drag;
      drag = null;
      hideBox();
      setCursor();
      if (!d.moved) { if (o.onClick && e.type === "pointerup") o.onClick(point(p), e); return; }
      if (d.mode === "zoom" && e.type === "pointerup") {
        const m0 = mapper(area(), d.v0, { invertX: inv() });
        const a = { x: m0.ix(d.p0.px), y: m0.iy(d.p0.py) }, b = { x: m0.ix(p.px), y: m0.iy(p.py) };
        if (Math.abs(p.px - d.p0.px) >= 6 || Math.abs(p.py - d.p0.py) >= 6) apply(boxView(d.v0, a, b, o.axes || "xy"));
      }
    };
    const leave = () => { if (!drag && tools.has("cursor")) { readout(null); if (o.onCursor) o.onCursor(null, null); } };
    const wheel = (e) => {
      if (!tools.has("zoom")) return;
      const p = local(e);
      if (!inside(p)) return;
      e.preventDefault();
      const dy = e.deltaMode === 1 ? e.deltaY * 33 : e.deltaY;
      const f = clamp(Math.exp(-dy * 0.0015), 0.5, 2);
      const axes = e.shiftKey ? "x" : e.altKey ? "y" : o.wheel || o.axes || "xy";
      const v = o.get(), m = map(v);
      apply(zoomAt(v, m.ix(p.px), m.iy(p.py), f, axes));
    };
    const reset = () => { const b = bounds(); if (b) o.set({ ...b }); };
    const dbl = (e) => { if (inside(local(e)) && bounds()) { e.preventDefault(); reset(); } };
    el.addEventListener("pointerdown", down);
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerup", up);
    el.addEventListener("pointercancel", up);
    el.addEventListener("pointerleave", leave);
    el.addEventListener("wheel", wheel, { passive: false });
    el.addEventListener("dblclick", dbl);
    return {
      reset,
      zoom: (factor) => { const v = o.get(), a = area(), m = map(v); apply(zoomAt(v, m.ix((a.l + a.r) / 2), m.iy((a.t + a.b) / 2), factor, o.axes || "xy")); },
      setTool(t) { if (tools.has(t)) { tool = t; setCursor(); } },
      get tool() { return tool; },
      destroy() {
        for (const [ev, fn] of [["pointerdown", down], ["pointermove", move], ["pointerup", up], ["pointercancel", up], ["pointerleave", leave], ["wheel", wheel], ["dblclick", dbl]]) el.removeEventListener(ev, fn);
        hideBox(); el.style.cursor = oldCursor;
      },
    };
  }

  // ------------------------------------------------------------------ Export
  const withExt = (name, ext) => (new RegExp("\\." + ext + "$", "i").test(name) ? name : name.replace(/\.[A-Za-z0-9]+$/, "") + "." + ext);
  const blobOf = (canvas, type) => new Promise((res) => canvas.toBlob(res, type));
  async function exportPng(canvas, name, o) {
    o = o || {};
    const c2 = document.createElement("canvas");
    c2.width = canvas.width; c2.height = canvas.height;
    const x = c2.getContext("2d");
    const bg = o.background === undefined ? theme().bg : o.background;
    if (bg) { x.fillStyle = bg; x.fillRect(0, 0, c2.width, c2.height); }
    x.drawImage(canvas, 0, 0);
    const blob = await blobOf(c2, "image/png");
    if (!blob) { C.toast(L("Bild konnte nicht erzeugt werden.", "The image could not be created."), "err"); return false; }
    C.download(withExt(name || "diagramm", "png"), blob);
    return true;
  }

  const SVG_PROPS = ["fill", "fill-opacity", "stroke", "stroke-width", "stroke-opacity", "stroke-dasharray", "stroke-linecap", "stroke-linejoin", "opacity",
    "font-family", "font-size", "font-weight", "font-style", "text-anchor", "dominant-baseline", "visibility", "display"];
  function svgBox(svg) {
    const vb = svg.viewBox && svg.viewBox.baseVal;
    if (vb && vb.width) return { x: vb.x, y: vb.y, w: vb.width, h: vb.height };
    const r = svg.getBoundingClientRect();
    return { x: 0, y: 0, w: r.width || 600, h: r.height || 400 };
  }
  /** SVG-Text mit festen Farben und Schrift (CSS-Variablen und Klassen werden aufgelöst), damit er ausserhalb der Seite gleich aussieht */
  function svgMarkup(svg, o) {
    o = o || {};
    const clone = svg.cloneNode(true), b = svgBox(svg);
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    clone.setAttribute("xmlns:xlink", "http://www.w3.org/1999/xlink");
    if (!clone.getAttribute("viewBox")) clone.setAttribute("viewBox", `${b.x} ${b.y} ${b.w} ${b.h}`);
    clone.setAttribute("width", String(Math.round(b.w)));
    clone.setAttribute("height", String(Math.round(b.h)));
    if (o.inlineStyles !== false) {
      const src = [svg, ...svg.querySelectorAll("*")], dst = [clone, ...clone.querySelectorAll("*")];
      for (let i = 0; i < src.length && i < dst.length; i++) {
        const cs = getComputedStyle(src[i]);
        for (const p of SVG_PROPS) { const val = cs.getPropertyValue(p); if (val) dst[i].style.setProperty(p, val); }
      }
    }
    const bg = o.background === undefined ? theme().bg : o.background;
    if (bg) {
      const r = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      r.setAttribute("x", String(b.x)); r.setAttribute("y", String(b.y)); r.setAttribute("width", String(b.w)); r.setAttribute("height", String(b.h)); r.setAttribute("fill", bg);
      clone.insertBefore(r, clone.firstChild);
    }
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + new XMLSerializer().serializeToString(clone);
  }
  function exportSvg(svg, name, o) {
    C.download(withExt(name || "diagramm", "svg"), svgMarkup(svg, o), { type: "image/svg+xml", bom: false });
    return true;
  }
  function exportSvgAsPng(svg, name, o) {
    o = o || {};
    const b = svgBox(svg), scale = o.scale || 2;
    const url = URL.createObjectURL(new Blob([svgMarkup(svg, o)], { type: "image/svg+xml;charset=utf-8" }));
    return new Promise((resolve) => {
      const img = new Image();
      img.onload = async () => {
        const c = document.createElement("canvas");
        c.width = Math.round(b.w * scale); c.height = Math.round(b.h * scale);
        const x = c.getContext("2d");
        x.drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        const blob = await blobOf(c, "image/png");
        if (blob) { C.download(withExt(name || "diagramm", "png"), blob); resolve(true); } else resolve(false);
      };
      img.onerror = () => { URL.revokeObjectURL(url); C.toast(L("Bild konnte nicht erzeugt werden.", "The image could not be created."), "err"); resolve(false); };
      img.src = url;
    });
  }

  g.LabPlot = { dpr, mapper, zoomAt, panBy, boxView, fit, view, ticks: num.nice, drawAxes, exportPng, exportSvg, exportSvgAsPng, svgMarkup, theme, onTheme, palette };
})(window);
