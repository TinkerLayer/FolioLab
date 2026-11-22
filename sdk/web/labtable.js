/* Ergebnistabellen: Sortieren, Kopieren, CSV (LabTable). Braucht labcore.js; das Menü „⋯“ nutzt LabUI.popover.
 *
 *   const T = LabTable.enhance(table, {sort: true, tool: true, csv: "peaks.csv", name?})   → {toTsv(), toCsv(), refresh(), rows()}
 *       Kopfzelle anklicken (oder Enter) sortiert: aufsteigend, absteigend, Ursprungsreihenfolge. Zahlen werden als Zahlen
 *       verglichen (Dezimalkomma, −, Exponent); leere Zellen und „–“ stehen immer am Ende. Texte: natürliche Reihenfolge.
 *       Rechts über der Tabelle steht ein kleines „⋯“ mit „Tabelle kopieren“ (TSV, für Excel) und „Als CSV speichern“.
 *       Aufruf nach jedem Neuzeichnen ist erlaubt (idempotent); Zeilen, die neu gezeichnet werden, werden wieder einsortiert.
 *       Zelle: data-sort-key="…" setzt den Sortierwert, data-csv="…" den Wert für Kopieren/CSV (sonst der angezeigte Text).
 *       Kopf-/Spalten: data-nosort (Spalte nicht sortierbar), data-noexport (Spalte nicht kopieren).
 *       Tabellen mit Gruppenzeilen (colspan über mehrere Spalten) werden nicht sortiert, nur exportiert.
 *   LabTable.cmp / colKind / isMissing                  reine Hilfsfunktionen (getestet)
 */
(function (g) {
  "use strict";
  const C = g.LabCore;
  if (!C) { console.warn("labtable.js braucht labcore.js (vorher einbinden)."); return; }
  const { L } = C;

  const CSS = `
.lab-sortable{cursor:pointer;user-select:none}
.lab-sortable:focus-visible{outline:2px solid var(--accent,#2a6fdb);outline-offset:-2px}
.lab-sortable[aria-sort=ascending]::after{content:" ▲";font-size:.75em}
.lab-sortable[aria-sort=descending]::after{content:" ▼";font-size:.75em}
.lab-tbar{display:flex;justify-content:flex-end;margin:2px 0}.lab-tbar[hidden]{display:none}
.lab-tbtn{font:inherit;font-size:14px;line-height:1;border:1px solid transparent;background:transparent;color:var(--muted,#667);border-radius:6px;padding:1px 8px;cursor:pointer}
.lab-tbtn:hover,.lab-tbtn:focus-visible{border-color:var(--line,#ccc);color:var(--ink,inherit)}
.lab-tmenu{display:flex;flex-direction:column;gap:2px;min-width:170px}
.lab-tmenu button{display:block;width:100%;text-align:left;border:0;background:transparent;color:inherit;font:inherit;padding:5px 8px;border-radius:6px;cursor:pointer}
.lab-tmenu button:hover,.lab-tmenu button:focus-visible{background:var(--soft,#eee)}`;

  const MISSING = new Set(["", "–", "-", "—", "n/a", "n.a.", "nan", "∞?"]);
  const isMissing = (s) => MISSING.has(String(s ?? "").trim().toLowerCase());
  /** "num", wenn alle nicht leeren Werte Zahlen sind (und es mindestens einen gibt), sonst "text" */
  function colKind(values) {
    let n = 0;
    for (const v of values) {
      if (isMissing(v)) continue;
      if (C.num.parse(v) === null) return "text";
      n++;
    }
    return n ? "num" : "text";
  }
  /** Vergleich zweier Werte einer Spalte; fehlende Werte zuletzt, unabhängig von der Richtung (dir = 1 | -1) */
  function cmp(a, b, kind, dir, lang) {
    const ma = isMissing(a), mb = isMissing(b);
    if (ma || mb) return ma && mb ? 0 : ma ? 1 : -1;
    const d = dir || 1;
    if (kind === "num") return (C.num.parse(a) - C.num.parse(b)) * d;
    return String(a).localeCompare(String(b), lang === "en" ? "en" : "de", { numeric: true, sensitivity: "base" }) * d;
  }

  const clean = (s) => String(s ?? "").replace(/\s+/g, " ").trim();
  function csvCell(text, dec) {
    const t = text.replace(/−/g, "-");
    return /^[+-]?\d+([.,]\d+)?([eE][+-]?\d+)?$/.test(t) ? t.replace(/[.,]/, dec) : text;
  }

  function enhance(table, o) {
    o = o || {};
    if (!table) return null;
    C.layerCss("lab-table-css", CSS);
    if (table._labTable) { Object.assign(table._labTable.opts, o); table._labTable.refresh(); return table._labTable; }
    const opts = { sort: true, tool: true, ...o };
    let col = -1, dir = 1, seq = 0, timer = 0;

    const headRow = () => (table.tHead && table.tHead.rows[table.tHead.rows.length - 1]) || Array.from(table.rows).find((r) => r.querySelector("th")) || null;
    const bodyRows = (tb) => Array.from(tb.rows).filter((r) => !r.querySelector("th") || r.cells.length > 1 && r.querySelector("td"));
    const bodies = () => (table.tBodies.length ? Array.from(table.tBodies) : []);
    const grouped = () => bodies().some((tb) => bodyRows(tb).some((r) => r.cells.length === 1 && (r.cells[0].colSpan || 1) > 1));
    const sortable = () => opts.sort !== false && !grouped();

    function mark() {                                    // Köpfe auszeichnen (idempotent; nach jedem Neuzeichnen)
      const hr = headRow();
      if (!hr) return;
      Array.from(hr.cells).forEach((th, i) => {
        const ok = sortable() && th.tagName === "TH" && !("nosort" in th.dataset) && !th.querySelector("input,select");
        th.classList.toggle("lab-sortable", ok);
        if (ok) { th.tabIndex = 0; if (!th.title) th.title = L("Klicken zum Sortieren", "Click to sort"); th.setAttribute("aria-sort", i === col ? (dir === 1 ? "ascending" : "descending") : "none"); }
        else { th.removeAttribute("aria-sort"); if (th.tabIndex === 0 && th._labTab) th.removeAttribute("tabindex"); }
        th._labTab = ok;
      });
    }
    function apply() {
      if (col < 0 || !sortable()) return;
      try {
        for (const tb of bodies()) {
          const rows = bodyRows(tb);
          rows.forEach((r) => { if (r._labI === undefined) r._labI = ++seq + 1e6; });
          const val = (r) => { const c = r.cells[col]; return c ? (c.dataset.sortKey !== undefined ? c.dataset.sortKey : clean(c.textContent)) : ""; };
          const vals = new Map(rows.map((r) => [r, val(r)]));
          const kind = colKind(vals.values());
          const lang = C.lang();
          rows.sort((a, b) => cmp(vals.get(a), vals.get(b), kind, dir, lang) || a._labI - b._labI);
          rows.forEach((r) => tb.appendChild(r));
        }
      } finally { obs.takeRecords(); }
    }
    function original() {
      try { for (const tb of bodies()) { const rows = bodyRows(tb); rows.sort((a, b) => (a._labI ?? 1e9) - (b._labI ?? 1e9)); rows.forEach((r) => tb.appendChild(r)); } } finally { obs.takeRecords(); }
    }
    function sortBy(i) {
      if (!sortable()) return;
      for (const tb of bodies()) bodyRows(tb).forEach((r, k) => { if (r._labI === undefined) r._labI = k + 1; });
      if (i === col) { if (dir === 1) dir = -1; else { col = -1; dir = 1; } } else { col = i; dir = 1; }
      if (col < 0) original(); else apply();
      mark();
    }

    // ---- Werkzeugzeile
    const anchor = () => table.closest(".tw") || table;
    let bar = null;
    function toolbar() {
      if (opts.tool === false) return;
      const a = anchor();
      if (!a.parentNode) return;
      if (!bar) {
        const prev = a.previousElementSibling;
        bar = prev && prev.classList.contains("lab-tbar") ? prev : null;
        if (!bar) {
          bar = document.createElement("div");
          bar.className = "lab-tbar";
          bar.innerHTML = `<button type="button" class="lab-tbtn" aria-haspopup="menu">⋯</button>`;
          a.parentNode.insertBefore(bar, a);
        }
        bar._labTbl = handle;
        const b = bar.querySelector("button");
        b.title = L("Tabelle kopieren oder als CSV speichern", "Copy the table or save it as CSV");
        b.setAttribute("aria-label", b.title);
        if (!bar._labBound) {
          bar._labBound = true;
          b.addEventListener("click", (e) => { e.stopPropagation(); const T = bar._labTbl; if (T) T.menu(b); });
        }
      }
      bar.hidden = !bodies().some((tb) => bodyRows(tb).length);
    }
    function menu(anchorEl) {
      const box = document.createElement("div");
      box.className = "lab-tmenu";
      box.setAttribute("role", "menu");
      const add = (label, fn) => {
        const b = document.createElement("button");
        b.type = "button"; b.setAttribute("role", "menuitem"); b.textContent = label;
        b.addEventListener("click", () => { if (g.LabUI) g.LabUI.closePop(); fn(); });
        box.appendChild(b);
      };
      add(L("Tabelle kopieren", "Copy table"), () => C.copy(toTsv(), { okText: L("Tabelle kopiert.", "Table copied.") }));
      add(L("Als CSV speichern", "Save as CSV"), () => C.download(csvName(), toCsv()));
      if (g.LabUI) g.LabUI.popover(anchorEl, box, { focus: true });
    }
    const csvName = () => (typeof opts.csv === "string" && opts.csv) || table.dataset.csv || (opts.name ? opts.name + ".csv" : "tabelle.csv");

    // ---- Export
    function rows() {
      const hr = headRow();
      const skip = new Set();
      const out = [];
      if (hr) {
        const head = [];
        Array.from(hr.cells).forEach((th, i) => { if ("noexport" in th.dataset) skip.add(i); else head.push(th.dataset.csv ?? clean(th.textContent)); });
        out.push(head);
      }
      const trs = bodies().length ? bodies().flatMap(bodyRows) : Array.from(table.rows).filter((r) => r !== hr);
      for (const r of trs) {
        if (r.hidden || r.style.display === "none") continue;
        const row = [];
        Array.from(r.cells).forEach((c, i) => { if (!skip.has(i)) row.push(c.dataset.csv !== undefined ? c.dataset.csv : clean(c.textContent)); });
        out.push(row);
      }
      return out;
    }
    const toTsv = () => rows().map((r) => r.map((c) => c.replace(/[\t\r\n]+/g, " ")).join("\t")).join("\n") + "\n";
    function toCsv() {
      const en = C.lang() === "en";
      const sep = (opts.csvOptions && opts.csvOptions.sep) || (en ? "," : ";"), dec = (opts.csvOptions && opts.csvOptions.dec) || (en ? "." : ",");
      return C.csv(rows().map((r) => r.map((c) => csvCell(c, dec))), { sep, dec });
    }

    function refresh() { mark(); apply(); toolbar(); }
    const soon = () => { clearTimeout(timer); timer = setTimeout(() => { if (!table.isConnected) { obs.disconnect(); return; } refresh(); }, 0); };
    const obs = new MutationObserver(() => soon());
    obs.observe(table, { childList: true, subtree: true });
    table.addEventListener("click", (e) => {
      const th = e.target.closest("th.lab-sortable");
      if (!th || !table.contains(th) || e.target.closest("button,a,input,select")) return;
      sortBy(th.cellIndex);
    });
    table.addEventListener("keydown", (e) => {
      const th = e.target.closest && e.target.closest("th.lab-sortable");
      if (th && e.target === th && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); sortBy(th.cellIndex); }
    });
    const handle = { opts, toTsv, toCsv, rows, refresh, menu, sortBy, state: () => ({ col, dir }), disconnect: () => obs.disconnect() };
    table._labTable = handle;
    refresh();
    return handle;
  }

  g.LabTable = { enhance, cmp, colKind, isMissing };
})(window);
