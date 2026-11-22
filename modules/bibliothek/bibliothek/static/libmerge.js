/* Library form: put what the user typed back into the stored rows without losing what the form does not show.
 *
 * A stored value row is {v, u, T?, txt?, phase?, est?, method?, src?, date?, source?, value_type?}. The form shows v and u
 * (and T, a note and a phase for extra measurements). Saving used to rebuild every row from those fields, so the phase of a
 * formation enthalpy, the "estimate" flag and method of a designer value and the source of a single row disappeared, and an
 * estimate was presented as measured afterwards. Here every row starts from the stored row; only what the user changed
 * is replaced. Pure functions, no DOM: run by tests/test_libmerge.js.
 *
 * fmt(v) is the form's number display. A typed text that equals fmt(stored v) is "not changed": the stored number is kept
 * exactly (the form shows 6 digits, so re-reading the text would round a stored 0.123456789).
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.LibMerge = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  const PROVENANCE = ["est", "method", "src", "source"];   // describe the old number; wrong for a number the user typed

  const clean = (s) => (s == null ? "" : String(s).trim());

  /** v and u unchanged compared with the stored row? */
  function sameValue(base, v, u, fmt) {
    if (!base || base.v == null) return false;
    const shown = typeof base.v === "string" ? clean(base.v) : fmt(base.v);
    return clean(v) === shown && clean(u) === clean(base.u);
  }

  /** The main row of a quantity. edit = {v, u}. T, note, phase, estimate flag and source of the stored row stay. */
  function mergePrimary(base, edit, fmt) {
    if (base && sameValue(base, edit.v, edit.u, fmt)) return { ...base };
    const row = { ...(base || {}), v: clean(edit.v), u: clean(edit.u) };
    if (base) PROVENANCE.forEach((k) => delete row[k]);
    return row;
  }

  /** An extra measurement. edit = {v, u, T, txt, phase}; base = the stored row it came from, or null (new row, or the
   *  quantity was changed in the row's select). Empty T, note and phase mean "cleared". */
  function mergeExtra(base, edit, fmt) {
    const row = { ...(base || {}) };
    if (!(base && sameValue(base, edit.v, edit.u, fmt))) {
      row.v = clean(edit.v);
      row.u = clean(edit.u);
      if (base) PROVENANCE.forEach((k) => delete row[k]);
    }
    for (const [k, v] of [["T", edit.T], ["txt", edit.txt], ["phase", edit.phase]]) {
      if (v === undefined) continue;                          // the form has no such column for this type
      const t = clean(v);
      const same = base && base[k] != null && clean(base[k]) === t;
      if (same) continue;                                     // keep the stored (number) form
      if (t) row[k] = t; else delete row[k];
    }
    return row;
  }

  /**
   * stored: the entry's values {key: [row, ...]}.
   * o.editable: keys the form can edit; stored keys outside it are copied unchanged.
   * o.primary: {key: {v, u}} typed main values (empty ones left out by the caller).
   * o.extras: [{k, k0, i, v, u, T, txt, phase}] rows of the measurement table; k0/i = key and index the row came from.
   * o.keepExtras: the form has no measurement table for this type: stored rows after the first are kept as they are.
   */
  function mergeValues(stored, o) {
    stored = stored || {};
    const fmt = o.fmt, out = {};
    const editable = new Set(o.editable || []);
    for (const [k, rows] of Object.entries(stored)) if (!editable.has(k)) out[k] = rows;
    for (const [k, e] of Object.entries(o.primary || {})) {
      const rows = stored[k] || [];
      out[k] = [mergePrimary(rows[0], e, fmt)];
      if (o.keepExtras) out[k].push(...rows.slice(1));
    }
    for (const e of o.extras || []) {
      if (!clean(e.v)) continue;
      const rows = stored[e.k0] || [];
      const base = e.k0 === e.k && e.i != null && e.i >= 1 ? rows[e.i] || null : null;
      (out[e.k] = out[e.k] || []).push(mergeExtra(base, e, fmt));
    }
    for (const k of Object.keys(out)) if (!out[k].length) delete out[k];
    return out;
  }

  return { sameValue, mergePrimary, mergeExtra, mergeValues };
});
