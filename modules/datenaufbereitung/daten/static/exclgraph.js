/* Point exclusion on a graph: the pure parts (no DOM). The page turns a click or a box into rows; `change` turns rows into the
 * existing "exclude" cleaning step (rows are 0-based here, the step shows them 1-based and the server stores a content
 * fingerprint per row, so the decision survives re-sorting and reimport). Also loaded by Node for the tests. */
(function (g) {
  "use strict";
  const clone = (o) => JSON.parse(JSON.stringify(o));
  const asc = (a, b) => a - b;
  const same = (a, b) => String(a || "").trim() === String(b || "").trim();

  /** ops: the cleaning steps of the dialog in order. mode "exclude": add `rows` to the last step when that is an exclude step
   *  with the same reason, else append a new exclude step. mode "restore": take `rows` out of the last step when it is an
   *  exclude step (a row excluded by an earlier or rule-based step cannot be restored here and is returned as `skipped`).
   *  Returns {ops, done, skipped}; `ops` is a copy. */
  function change(ops, rows, reason, mode) {
    const out = clone(ops || []);
    const tail = out.length ? out[out.length - 1] : null;
    const isEx = !!tail && tail.op === "exclude";
    const want = [...new Set(rows || [])].filter((r) => Number.isInteger(r) && r >= 0).sort(asc);
    const done = [], skipped = [];
    if (mode === "restore") {
      const have = new Set(isEx ? tail.rows || [] : []);
      for (const r of want) (have.has(r) ? done : skipped).push(r);
      if (done.length) {
        tail.rows = (tail.rows || []).filter((r) => !done.includes(r));
        if (!tail.rows.length && !(tail.codes || []).length) out.pop();
      }
      return { ops: out, done, skipped };
    }
    const why = String(reason || "").trim();
    if (!why || !want.length) return { ops: out, done, skipped: want };
    if (isEx && same(tail.reason, why)) tail.rows = [...new Set([...(tail.rows || []), ...want])].sort(asc);
    else out.push({ op: "exclude", rows: want, codes: [], reason: why });
    return { ops: out, done: want, skipped };
  }

  /** pts: [{px, py} | null] screen positions (null = not drawn). Index of the nearest point within `rad` pixels, else -1. */
  function nearest(pts, px, py, rad) {
    let best = -1, bd = (rad || 8) * (rad || 8);
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i];
      if (!p) continue;
      const d = (p.px - px) * (p.px - px) + (p.py - py) * (p.py - py);
      if (d <= bd) { bd = d; best = i; }
    }
    return best;
  }
  /** Indices of the points inside the box (corners in any order). */
  function inBox(pts, x0, y0, x1, y1) {
    const l = Math.min(x0, x1), r = Math.max(x0, x1), t = Math.min(y0, y1), b = Math.max(y0, y1), out = [];
    for (let i = 0; i < pts.length; i++) { const p = pts[i]; if (p && p.px >= l && p.px <= r && p.py >= t && p.py <= b) out.push(i); }
    return out;
  }
  /** Rows (0-based, in the dataset) of the chosen point indices, split by what they are now. */
  function pick(series, idx, wantExcluded) {
    return idx.filter((i) => !!series.ex[i] === !!wantExcluded).map((i) => series.rows[i]);
  }

  const api = { change, nearest, inBox, pick };
  g.ExclLogic = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
