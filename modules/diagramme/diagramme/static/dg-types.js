/* Diagramme page, part 2: what the page knows about plot types: families, icons, column roles, settings per type, and how
 * chosen columns become layers. */
(function (g) {
  "use strict";
  const DG = g.DG;
  const dot = (x, y, r) => ["c", x, y, r || 1.4, 1];

  DG.FAMILIES = [
    ["lines", ["line", "scatter", "step", "stem", "bubble", "cmap_scatter", "waterfall", "labels", "function"]],
    ["areas", ["area", "band", "area_stacked"]],
    ["bars", ["bar", "barh", "bar_stacked", "pie"]],
    ["dist", ["hist", "ecdf", "kde", "box", "violin", "strip", "qq"]],
    ["fields", ["heatmap", "contour", "contourf", "hexbin", "hist2d", "quiver", "stream"]],
    ["three", ["surface", "wireframe", "scatter3d"]],
    ["round", ["polar_line", "polar_scatter", "ternary_line", "ternary_scatter"]],
    ["refs", ["refline", "refband"]],
  ];

  DG.ICONS = {
    line: ["M3 18l5-7 4 3 9-10"],
    scatter: [dot(5, 17), dot(9, 11), dot(13, 14), dot(17, 7), dot(20, 10)],
    step: ["M3 18h5v-5h5v-4h4v-4h4"],
    stem: ["M5 20v-7M10 20V8M15 20v-10M20 20V5", dot(5, 12), dot(10, 7), dot(15, 9), dot(20, 4)],
    bubble: [["c", 7, 16, 3], ["c", 15, 9, 5], ["c", 19, 18, 1.8]],
    cmap_scatter: [dot(5, 17, 1.8), dot(10, 12, 1.8), ["c", 15, 9, 1.8], ["c", 20, 5, 1.8]],
    waterfall: ["M3 20c3-6 5 0 8-3s4 2 10-3", "M3 15c3-6 5 0 8-3s4 2 10-3", "M3 10c3-6 5 0 8-3s4 2 10-3"],
    labels: ["M4 19h7M7.5 19V9M4 9h7", dot(17, 8), "M14 15h6"],
    function: ["M4 20c5 0 3-16 8-16s3 16 8 16", "M3 12h18"],
    area: ["M3 20V15l5-5 4 3 9-8v15z"],
    band: ["M3 13l6-6 6 3 6-5", "M3 19l6-3 6 2 6-4"],
    area_stacked: ["M3 20v-5l6-3 6 2 6-4v10z", "M3 15V9l6-3 6 2 6-4v6"],
    bar: ["M5 20v-7h3v7M11 20V6h3v14M17 20v-10h3v10", "M3 20h18"],
    barh: ["M4 5h9v3H4M4 11h15v3H4M4 17h6v3H4", "M4 3v18"],
    bar_stacked: ["M5 20v-7h4v7M5 13V9h4v4M14 20v-9h4v9M14 11V5h4v6"],
    pie: [["c", 12, 12, 8], "M12 12V4M12 12l7 3"],
    hist: ["M3 20v-4h4v4M7 20V10h4v10M11 20V5h4v15M15 20v-9h4v9"],
    ecdf: ["M3 19h4v-3h3v-4h3V8h4V5h4"],
    kde: ["M3 19c4 0 5-13 9-13s5 13 9 13"],
    box: ["M12 3v5M12 16v5M8 3h8M8 21h8", "M6 8h12v8H6zM6 12h12"],
    violin: ["M12 3c-1 4-6 5-6 9s5 5 6 9c1-4 6-5 6-9s-5-5-6-9z"],
    strip: [dot(7, 6), dot(6, 11), dot(8, 16), dot(16, 8), dot(17, 13), dot(15, 18)],
    qq: ["M4 20L20 4", dot(6, 17), dot(10, 13), dot(14, 11), dot(18, 5)],
    heatmap: ["M4 4h16v16H4zM4 9.3h16M4 14.6h16M9.3 4v16M14.6 4v16"],
    contour: ["M12 4c5 0 8 3 8 8s-3 8-8 8-8-3-8-8 3-8 8-8z", "M12 8c2.5 0 4 1.500 4 4s-1.500 4-4 4-4-1.500-4-4 1.500-4 4-4z"],
    contourf: [["c", 12, 12, 8], ["c", 12, 12, 4, 1]],
    hexbin: ["M8 3l4 2.300v4.700l-4 2.300-4-2.300V5.300zM16 9l4 2.300V16l-4 2.300-4-2.300v-4.700z"],
    hist2d: ["M4 4h5v5H4zM9 9h5v5H9zM14 14h5v5h-5zM14 4h5v5h-5z"],
    quiver: ["M4 18l6-6M10 12H6.500M10 12v3.500", "M13 10l6-6M19 4h-3.500M19 4v3.500", "M13 20l6-4M19 16h-3M19 16l-1.500 2.500"],
    stream: ["M3 8c6-5 10 3 18-2", "M3 14c6-5 10 3 18-2", "M3 20c6-5 10 3 18-2"],
    surface: ["M3 15l9-5 9 5-9 5zM7.500 12.500l9 5M16.500 12.500l-9 5", "M12 3v7"],
    wireframe: ["M3 9l9-5 9 5-9 5zM3 9v6l9 5 9-5V9M12 14v6"],
    scatter3d: ["M4 20V8M4 20l16-3M4 20l8-8", dot(10, 9), dot(15, 12), dot(18, 7)],
    polar_line: [["c", 12, 12, 9], "M12 12l6-5M5 15c4 1 6-6 13-8"],
    polar_scatter: [["c", 12, 12, 9], dot(9, 9), dot(15, 8), dot(14, 15), dot(8, 14)],
    ternary_line: ["M12 4l9 16H3z", "M7 16c3-1 5-3 6-7"],
    ternary_scatter: ["M12 4l9 16H3z", dot(12, 11), dot(9, 16), dot(15, 15)],
    refline: ["M3 12h18", "M3 19l6-4 5 2 7-8"],
    refband: ["M3 9h18M3 15h18"],
  };

  // ------------------------------------------------------------------ columns of a type
  DG.ROLES = {
    line: ["x", "y"], scatter: ["x", "y"], step: ["x", "y"], stem: ["x", "y"], area: ["x", "y"], band: ["x", "y", "y2"],
    bar: ["x", "y"], barh: ["x", "y"], bar_stacked: ["x", "ys"], area_stacked: ["x", "ys"], waterfall: ["x", "ys"],
    bubble: ["x", "y", "size_by"], cmap_scatter: ["x", "y", "color_by"], hist: ["y"], ecdf: ["y"], qq: ["y"], kde: ["y"],
    box: ["x", "y"], violin: ["x", "y"], strip: ["x", "y"], hexbin: ["x", "y"], hist2d: ["x", "y"], heatmap: ["x", "y", "z"],
    contour: ["x", "y", "z"], contourf: ["x", "y", "z"], quiver: ["x", "y", "u", "v"], stream: ["x", "y", "u", "v"],
    surface: ["x", "y", "z"], wireframe: ["x", "y", "z"], scatter3d: ["x", "y", "z"], polar_line: ["x", "y"], polar_scatter: ["x", "y"],
    ternary_line: ["x", "y", "z"], ternary_scatter: ["x", "y", "z"], pie: ["y", "labels"], function: [], refline: [], refband: [],
    labels: ["x", "y", "labels"],
  };
  // how many number columns a type needs, and whether a text column is needed
  const NEED = {
    band: 3, bubble: 3, cmap_scatter: 3, bar_stacked: 3, area_stacked: 3, waterfall: 3, heatmap: 3, contour: 3, contourf: 3,
    quiver: 4, stream: 4, surface: 3, wireframe: 3, scatter3d: 3, ternary_line: 3, ternary_scatter: 3, labels: 2,
    polar_line: 2, polar_scatter: 2, hexbin: 2, hist2d: 2, function: 0, refline: 0, refband: 0,
  };
  DG.typeKind = (t) => (["surface", "wireframe", "scatter3d"].includes(t) ? "3d" : t.startsWith("polar_") ? "polar" : t.startsWith("ternary_") ? "ternary" : "cartesian");
  /** Does this type fit the chosen columns? */
  DG.typeFits = function (type, nNum, nTxt) {
    const need = NEED[type] === undefined ? 1 : NEED[type];
    if (type === "labels" && !nTxt) return false;
    return nNum >= need;
  };

  /** The chosen columns (or, with none chosen, all columns) as number and text keys. */
  DG.pickedColumns = function () {
    const S = DG.S, tid = S.pick.table || (S.doc.tables[0] && S.doc.tables[0].id) || "";
    const cols = DG.columns(tid);
    // with nothing ticked, a column that only holds the uncertainty of another column is not a series of its own
    const errorCols = new Set(cols.map((c) => c.u).filter(Boolean));
    const chosen = S.pick.table === tid && S.pick.cols.length ? S.pick.cols.map((k) => cols.find((c) => c.key === k)).filter(Boolean) : cols.filter((c) => !errorCols.has(c.key));
    return { table: tid, num: chosen.filter((c) => c.dtype !== "text").map((c) => c.key), txt: chosen.filter((c) => c.dtype === "text").map((c) => c.key), explicit: !!(S.pick.table === tid && S.pick.cols.length) };
  };

  /** Layers for a type from chosen columns: one layer per y column where that makes sense. */
  DG.assign = function (type, pc) {
    const { table, num, txt } = pc;
    const base = { type, table };
    const xs = (x, ys) => ys.map((y) => ({ ...base, x: x || "", y }));
    switch (type) {
      case "function": return [{ type, formula: "sin(x)", opts: {} }];
      case "refline": return [{ type, opts: { value: 0, axis: "y" } }];
      case "refband": return [{ type, opts: { from: 0, to: 1, axis: "y" } }];
      case "hist": case "ecdf": case "kde": case "qq": return num.slice(0, 8).map((y) => ({ ...base, y }));
      case "box": case "violin": case "strip": return txt.length ? xs(txt[0], num.slice(0, 6)) : (num.length > 1 ? xs(num[0], num.slice(1, 6)) : xs("", num.slice(0, 1)));
      case "band": return [{ ...base, x: num[0], y: num[1], y2: num[2] || "" }];
      case "bubble": return [{ ...base, x: num[0], y: num[1], size_by: num[2] || "" }];
      case "cmap_scatter": return [{ ...base, x: num[0], y: num[1], color_by: num[2] || "" }];
      case "bar_stacked": case "area_stacked": case "waterfall": return [{ ...base, x: num[0], ys: num.slice(1, 12) }];
      case "heatmap": case "contour": case "contourf": case "surface": case "wireframe": case "scatter3d": case "ternary_line": case "ternary_scatter":
        return [{ ...base, x: num[0], y: num[1], z: num[2] || "" }];
      case "quiver": case "stream": return [{ ...base, x: num[0], y: num[1], u: num[2] || "", v: num[3] || "" }];
      case "pie": return [{ ...base, y: num[0], labels: txt[0] || "" }];
      case "labels": return [{ ...base, x: num[0], y: num[1], labels: txt[0] || "" }];
      case "hexbin": case "hist2d": return [{ ...base, x: num[0], y: num[1] }];
      default:
        if (num.length === 1) return [{ ...base, y: num[0] }];
        return xs(num[0], num.slice(1, 12));
    }
  };

  // ------------------------------------------------------------------ settings of a type (`opts`)
  const n = (k, o) => ({ t: "num", k, l: "opt." + k, ...o });
  const b = (k, def) => ({ t: "check", k, l: "opt." + k, def });
  const s = (k, list) => ({ t: "select", k, l: "opt." + k, options: list.map((v) => [v, "optv." + v]) });
  DG.OPTS = {
    step: [s("where", ["pre", "mid", "post"])], stem: [n("base")], area: [n("base")], band: [],
    bar: [n("width")], barh: [n("width")], bar_stacked: [n("width")], area_stacked: [], waterfall: [n("width"), n("offset"), n("dx")],
    bubble: [n("size_min"), n("size_max")], cmap_scatter: [b("colorbar", true)],
    hist: [{ t: "text", k: "bins", l: "opt.bins", hint: "opt.bins_h", number: true }, b("density"), b("cumulative"), s("histtype", ["bar", "step", "stepfilled"]), b("horizontal")],
    ecdf: [], qq: [], kde: [n("bw"), n("n"), n("pad"), b("fill", true)],
    box: [n("width"), b("fliers", true), b("means"), b("horizontal")], violin: [n("width"), n("bw"), b("horizontal")],
    strip: [n("jitter"), b("horizontal")], hexbin: [n("gridsize"), b("colorbar", true)], hist2d: [n("bins"), b("colorbar", true)],
    heatmap: [n("x0"), n("x1"), n("nx"), n("ny"), b("colorbar", true)],
    contour: [n("levels"), b("clabel"), b("colorbar", true)], contourf: [n("levels"), b("clabel"), b("colorbar", true)],
    quiver: [n("scale")], stream: [n("density", { l: "opt.density_s" })], surface: [b("colorbar", true)], wireframe: [n("lines")], scatter3d: [],
    polar_line: [b("degrees")], polar_scatter: [b("degrees")], ternary_line: [], ternary_scatter: [],
    pie: [n("start"), { t: "text", k: "autopct", l: "opt.autopct", hint: "opt.autopct_h" }], function: [n("xmin"), n("xmax"), n("n")],
    refline: [n("value"), s("axis", ["y", "x"])], refband: [n("from"), n("to"), s("axis", ["y", "x"])],
    labels: [n("dx"), n("dy"), s("ha", ["left", "center", "right"]), s("va", ["top", "center", "bottom"])],
    line: [], scatter: [],
  };

  // ------------------------------------------------------------------ per-layer operations
  DG.OPDEF = {
    normalise: [s("mode", ["max", "minmax", "area", "first", "value"]), n("value")],
    offset: [n("x"), n("y")], scale: [n("x"), n("y")],
    baseline: [s("mode", ["min", "first", "mean", "linear"]), n("x0"), n("x1"), n("share")],
    smooth: [n("window"), n("order")], derivative: [n("n")], integral: [],
    sort: [s("by", ["x", "y"]), b("reverse")], downsample: [n("n"), s("mode", ["minmax", "every"])], rolling: [n("window")],
    group: [{ t: "column", k: "by", l: "opt.by" }, s("stat", ["mean", "median"]), s("spread", ["sd", "se", "minmax", "none"])],
  };
  DG.OPDEFAULT = {
    normalise: { mode: "max" }, offset: { y: 0 }, scale: { y: 1 }, baseline: { mode: "min" }, smooth: { window: 7, order: 2 }, derivative: { n: 1 },
    integral: {}, sort: { by: "x" }, downsample: { n: 2000, mode: "minmax" }, rolling: { window: 5 }, group: { by: "x", stat: "mean", spread: "sd" },
  };
  DG.CMAPS = ["viridis", "plasma", "inferno", "magma", "cividis", "turbo", "coolwarm", "RdBu_r", "RdYlBu_r", "Spectral_r", "PuOr_r", "BrBG", "Greys", "Blues", "Reds", "Greens", "Oranges", "YlOrRd", "YlGnBu", "terrain", "twilight", "hsv"];
})(window);
