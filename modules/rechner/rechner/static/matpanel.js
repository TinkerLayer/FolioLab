/* Matrixfenster: erkannte Eigenschaften, Zerlegungen, alle Operationen und das Bestimmen von Variablen.
   Alles Weiterführende bleibt eingeklappt; sichtbar sind nur die wichtigsten Eigenschaften der gewählten Matrix. */
(function (g) {
  "use strict";
  const CSS = `
  .mp-chips { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; margin: 8px 0 2px; }
  .mp-chip { padding: 2px 8px; border-radius: 12px; background: var(--accent-soft); color: var(--accent); font-size: 12px; white-space: nowrap; }
  .mp-inv { font-size: 12px; color: var(--muted); margin: 2px 0 4px; }
  .mp-inv b { font-weight: 600; color: var(--ink); }
  details.mp { margin: 6px 0; }
  details.mp > summary { cursor: pointer; font-size: 12px; color: var(--muted); padding: 2px 0; }
  details.mp > summary:hover { color: var(--accent); }
  .mp-body { padding: 6px 0 2px 2px; }
  .mp-group { margin: 8px 0 2px; font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
  .mp-row { display: grid; grid-template-columns: 16px minmax(0, 1fr); gap: 4px; font-size: 12.5px; padding: 1px 0; cursor: pointer; }
  .mp-row .y { color: var(--ok-ink); } .mp-row .n { color: var(--muted); } .mp-row .u { color: var(--warn-ink); }
  .mp-row.off { color: var(--muted); }
  .mp-def { grid-column: 2; font-size: 12px; color: var(--muted); padding: 1px 0 4px; }
  .mp-tools { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 4px; }
  .mp-tools input[type=search] { flex: 1 1 160px; }
  .mp-picks { display: flex; flex-wrap: wrap; gap: 4px; }
  .mp-pick { font-size: 12px; padding: 1px 7px; border-radius: 11px; border: 1px solid var(--line); background: var(--panel); color: var(--ink); cursor: pointer; }
  .mp-pick:hover { border-color: var(--accent); }
  .mp-pick.on { background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }
  .mp-sol { border-top: 1px solid var(--line); padding: 6px 0; font-size: 13px; }
  .mp-sol .c { font-size: 12px; color: var(--muted); }
  .mp-ops { display: flex; flex-wrap: wrap; gap: 4px; }
  .mp-ops button { font-size: 12px; padding: 2px 7px; }
  .mp-fac { margin: 6px 0; font-size: 12.5px; }
  .mp-fac table { border-collapse: collapse; font-variant-numeric: tabular-nums; }
  .mp-fac td { padding: 1px 7px; text-align: right; }
  `;
  const T = {
    de: { vars: "Variablen", none_true: "Keine besondere Eigenschaft erkannt.", all: "Alle Eigenschaften ({y} von {n} treffen zu)", show_no: "auch nicht zutreffende",
      search: "Eigenschaft suchen …", goal: "Variablen bestimmen", goal_hint: "Wählen Sie, welche Eigenschaften die Matrix haben soll.", real: "reelle Werte", cplx: "komplexe Werte",
      solve: "Lösen", solving: "rechnet …", chosen: "Gewählt:", no_goal: "Bitte mindestens eine Eigenschaft wählen.", s_always: "Gilt für alle Werte der Variablen.",
      s_solved: "Vollständig gelöst.", s_example: "Geprüfte Lösung gefunden.", s_impossible: "Unmöglich.", s_undetermined: "Nicht entschieden.", free: "frei wählbar:", cond: "Bedingung:",
      ex: "Beispiel:", take: "Als Matrix speichern", stored: "Gespeichert als {n}.", ops_all: "Alle Operationen ({n})", ops_search: "Operation suchen …", decomp: "Zerlegungen",
      nosympy: "Zum Lösen nach Variablen fehlt das Paket SymPy (pip install sympy).", inv: { rank: "Rang", nullity: "Defekt", det: "det", trace: "Spur", cond: "Kondition", index: "Index", inertia: "Trägheit" },
      alone: "Einzeln erreichbar:", name: "Name", none_found: "Nichts gefunden.", refs: "Quellen:", unchecked: "nicht am Original geprüft",
      stale: "Eingabe geändert: Das Ergebnis darunter ist veraltet. Bitte erneut lösen." },
    en: { vars: "Variables", none_true: "No special property detected.", all: "All properties ({y} of {n} apply)", show_no: "also those that do not apply",
      search: "Search properties …", goal: "Solve for variables", goal_hint: "Choose which properties the matrix should have.", real: "real values", cplx: "complex values",
      solve: "Solve", solving: "calculating …", chosen: "Selected:", no_goal: "Please choose at least one property.", s_always: "Holds for all values of the variables.",
      s_solved: "Completely solved.", s_example: "Verified solution found.", s_impossible: "Impossible.", s_undetermined: "Not decided.", free: "free to choose:", cond: "Condition:",
      ex: "Example:", take: "Store as matrix", stored: "Stored as {n}.", ops_all: "All operations ({n})", ops_search: "Search operations …", decomp: "Decompositions",
      nosympy: "Solving for variables needs the SymPy package (pip install sympy).", inv: { rank: "Rank", nullity: "Nullity", det: "det", trace: "Trace", cond: "Condition", index: "Index", inertia: "Inertia" },
      alone: "Reachable alone:", name: "Name", none_found: "Nothing found.", refs: "Sources:", unchecked: "not checked against the original",
      stale: "Input changed: the result below is out of date. Please solve again." },
  };

  function create(o) {
    const { api, esc, toast } = o;
    const lang = () => (g.LabUI && g.LabUI.lang && g.LabUI.lang() === "en" ? "en" : "de");
    const t = (k, v) => String(T[lang()][k] ?? k).replace(/\{(\w+)\}/g, (m, x) => (v && v[x] !== undefined ? v[x] : m));
    const loc = (x, k) => x[(k || "") + lang()] ?? x[(k || "") + "de"] ?? "";
    const norm = (s) => String(s).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
    const ui = { open: false, q: "", no: false, goals: {}, domain: "real", gq: "", res: {}, sig: {}, opQ: "", defs: {} };
    let cat = null, catP = null, seq = 0, last = null;

    if (!document.getElementById("mp-css")) {
      const st = document.createElement("style"); st.id = "mp-css"; st.textContent = CSS; document.head.appendChild(st);
    }
    const loadCat = () => (catP = catP || api("api/matrix/catalog", {}).then(r => { if (r && !r.error) cat = r; else catP = null; return cat; }));
    const propTab = () => { const m = {}; (cat ? cat.props : []).forEach(gr => gr.props.forEach(p => { m[p.id] = p; })); return m; };
    const fmt = (x) => (x === null || x === undefined ? "–" : typeof x === "number" ? o.num(x) : typeof x === "object" && "re" in x ? o.cell(x)
      : Array.isArray(x) ? x.join(", ") : String(x));

    // ------------------------------------------------------------ Eigenschaften
    function invHtml(inv) {
      const names = T[lang()].inv;
      return Object.keys(names).filter(k => inv && inv[k] !== undefined && inv[k] !== null)
        .map(k => `${esc(names[k])} <b>${esc(fmt(inv[k]))}</b>`).join(" · ");
    }
    function rowHtml(p, def) {
      const icon = p.state === "yes" ? `<span class="y">✓</span>` : p.state === "no" ? `<span class="n">✕</span>` : p.state === "na" ? `<span class="n">–</span>` : `<span class="u">?</span>`;
      const det = loc(p, "detail_");
      const open = ui.defs[p.id];
      return `<div class="mp-row${p.state === "yes" ? "" : " off"}" data-pdef="${esc(p.id)}" title="${esc(def ? loc(def, "def_") : "")}">${icon}<span>${esc(loc(p))}${det ? ` <span class="small">${esc(det)}</span>` : ""}</span>
        ${open && def ? `<div class="mp-def">${esc(loc(def, "def_"))}${refText(def.refs)}</div>` : ""}</div>`;
    }
    function refText(keys) {
      const rs = (keys || []).map(k => cat && cat.refs && cat.refs[k]).filter(Boolean);
      if (!rs.length) return "";
      return `<br>${esc(t("refs"))} ${rs.map(r => esc(r.short)).join("; ")}${rs.some(r => r.note) ? ` † ${esc(t("unchecked"))}` : ""}`;
    }
    function allHtml(a) {
      const tab = propTab(), q = norm(ui.q);
      let html = "";
      for (const gr of a.groups) {
        const rows = gr.props.filter(p => (ui.no || p.state === "yes" || p.state === "unknown") && (!q || norm(loc(p)).includes(q) || norm(p.id).includes(q)));
        if (rows.length) html += `<div class="mp-group">${esc(loc(gr))}</div>` + rows.map(p => rowHtml(p, tab[p.id])).join("");
      }
      return html || `<div class="small">${esc(t("none_found"))}</div>`;
    }
    function showAnalysis(box, a) {
      last = a;
      const by = {}; a.groups.forEach(gr => gr.props.forEach(p => { by[p.id] = p; }));
      const heads = (a.headline || []).filter(id => by[id]).map(id => `<span class="mp-chip" title="${esc(loc(by[id], "detail_"))}">${esc(loc(by[id]))}</span>`).join("");
      const all = a.groups.flatMap(gr => gr.props), yes = all.filter(p => p.state === "yes").length;
      box.innerHTML = `<div class="mp-chips">${heads || `<span class="small">${esc(t("none_true"))}</span>`}</div>
        <div class="mp-inv">${invHtml(a.invariants)}</div>
        <details class="mp" id="mpAll"${ui.open ? " open" : ""}><summary>${esc(t("all", { y: yes, n: all.length }))}</summary>
          <div class="mp-body"><div class="mp-tools"><input type="search" id="mpQ" placeholder="${esc(t("search"))}" value="${esc(ui.q)}">
            <label class="small"><input type="checkbox" id="mpNo"${ui.no ? " checked" : ""}> ${esc(t("show_no"))}</label></div>
            <div id="mpList">${ui.open ? allHtml(a) : ""}</div></div></details>`;
    }

    // ------------------------------------------------------------ Variablen bestimmen
    const goalsOf = (name) => (ui.goals[name] = ui.goals[name] || []);
    function pickHtml(name) {
      const q = norm(ui.gq), sel = goalsOf(name);
      let html = "";
      for (const gr of cat.props) {
        const ps = gr.props.filter(p => !q || norm(p.de).includes(q) || norm(p.en).includes(q) || norm(p.id).includes(q));
        if (ps.length) html += `<div class="mp-group">${esc(loc(gr))}</div><div class="mp-picks">` + ps.map(p =>
          `<button type="button" class="mp-pick${sel.includes(p.id) ? " on" : ""}" data-goal="${esc(p.id)}" title="${esc(loc(p, "def_"))}">${esc(loc(p))}</button>`).join("") + `</div>`;
      }
      return html || `<div class="small">${esc(t("none_found"))}</div>`;
    }
    // What a result belongs to: the matrix cells, the chosen properties, the domain and the angle mode. When any of them changes the result is stale.
    const sigOf = (name, form) => JSON.stringify([form, goalsOf(name), ui.domain, o.angle()]);
    const isStale = (name, form) => !!ui.res[name] && ui.sig[name] !== sigOf(name, form);
    function resHtml(name, form) {
      const r = ui.res[name];
      if (!r) return "";
      const stale = isStale(name, form);
      return (stale ? `<div class="note warn" id="mpStale" role="status">${esc(t("stale"))}</div>` : "") +
        `<div${stale ? ` style="opacity:.5" aria-disabled="true"` : ""}>${solHtml(r, name, stale)}</div>`;
    }
    function solHtml(r, name, stale) {
      const cls = { always: "ok", solved: "ok", example: "ok", impossible: "warn", undetermined: "warn" }[r.status] || "warn";
      let html = `<div class="note ${cls}"><b>${esc(t("s_" + r.status))}</b>${r.reason ? " " + esc(loc(r.reason)) : ""}</div>`;
      for (const n of r.notes || []) html += `<div class="small">${esc(loc(n))}</div>`;
      if (r.alone) {
        const tab = propTab();
        html += `<div class="small">${esc(t("alone"))} ${Object.entries(r.alone).filter(([, v]) => ["always", "solved", "example"].includes(v)).map(([k]) => esc(tab[k] ? loc(tab[k]) : k)).join(", ") || "–"}</div>`;
      }
      (r.solutions || []).forEach((s, i) => {
        const vals = Object.entries(s.values || {}).map(([k, v]) => `<i>${esc(k)}</i> = ${esc(v.text)}`).join(", ");
        const conds = (s.conditions || []).map(c => esc(c.text)).join("; ");
        const free = (s.free || []).map(esc).join(", ");
        const ex = s.example && (s.free || []).length ? Object.entries(s.example).map(([k, v]) => `${esc(k)} = ${esc(fmt(v))}`).join(", ") : "";
        html += `<div class="mp-sol"><div>${vals || (free ? "" : "–")}</div>
          ${free ? `<div class="c">${esc(t("free"))} ${free}</div>` : ""}${conds ? `<div class="c">${esc(t("cond"))} ${conds}</div>` : ""}
          ${ex ? `<div class="c">${esc(t("ex"))} ${ex}</div>` : ""}
          ${s.matrix && !stale ? `<button class="ghost" data-take="${i}">${esc(t("take"))}</button>` : ""}</div>`;
      });
      return html;
    }
    function showGoals(box, name, form) {
      const names = o.formVars(form);
      if (!cat) { box.innerHTML = ""; loadCat().then(() => { if (cat) showGoals(box, name, form); }); return; }
      const sel = goalsOf(name), tab = propTab();
      box.innerHTML = `<div class="mp-inv">${esc(t("vars"))}: <b>${names.map(esc).join(", ")}</b></div>
        <details class="mp" id="mpGoal" open><summary>${esc(t("goal"))}</summary><div class="mp-body">
          ${cat.sympy ? "" : `<div class="note warn">${esc(t("nosympy"))}</div>`}
          <div class="small" id="mpChosen">${sel.length ? `${esc(t("chosen"))} ${sel.map(id => esc(tab[id] ? loc(tab[id]) : id)).join(", ")}` : esc(t("goal_hint"))}</div>
          <div class="mp-tools" style="margin-top:6px"><input type="search" id="mpGq" placeholder="${esc(t("search"))}" value="${esc(ui.gq)}">
            <select id="mpDom"><option value="real"${ui.domain === "real" ? " selected" : ""}>${esc(t("real"))}</option><option value="complex"${ui.domain === "complex" ? " selected" : ""}>${esc(t("cplx"))}</option></select>
            <button class="primary" id="mpSolve"${cat.sympy ? "" : " disabled"}>${esc(t("solve"))}</button></div>
          <details class="mp" id="mpPicks"${ui.gq ? " open" : ""}><summary>${esc(cat.props.reduce((a, x) => a + x.props.length, 0))} ${esc(lang() === "en" ? "properties" : "Eigenschaften")}</summary><div id="mpPickList">${pickHtml(name)}</div></details>
          <div id="mpRes">${resHtml(name, form)}</div></div></details>`;
    }
    async function solve(name, form) {
      const sel = goalsOf(name);
      if (!sel.length) return toast(t("no_goal"), true);
      const box = document.getElementById("mpRes");
      if (box) box.innerHTML = `<div class="small">${esc(t("solving"))}</div>`;
      const r = await api("api/matrix/solve", { cells: form, goals: sel, domain: ui.domain, angle: o.angle() });
      if (r.error) { if (box) box.innerHTML = `<div class="note warn">${esc(r.error)}</div>`; return; }
      ui.res[name] = r;
      ui.sig[name] = sigOf(name, form);                  // the state the request was made for (the page may have changed meanwhile)
      const b2 = document.getElementById("mpRes");
      if (b2) b2.innerHTML = resHtml(name, o.formOf(name) || form);
    }

    // ------------------------------------------------------------ Operationen
    function opsHtml() {
      if (!cat) return "";
      const q = norm(ui.opQ);
      let html = "";
      for (const gr of cat.ops) {
        const it = gr.items.filter(x => !q || norm(x.name).includes(q) || norm(x.sig).includes(q) || norm(x.de).includes(q) || norm(x.en).includes(q));
        if (it.length) html += `<div class="mp-group">${esc(loc(gr))}</div><div class="mp-ops">` + it.map(x =>
          `<button type="button" data-opsig="${esc(x.sig)}" title="${esc(x.sig + " · " + loc(x))}">${esc(x.name)}</button>`).join("") + `</div>`;
      }
      return html || `<div class="small">${esc(t("none_found"))}</div>`;
    }
    function fillSig(sig) {
      const a = o.opA() || "A", b = o.opB() || a;
      const m = sig.match(/^([\w]+)\((.*)\)$/);
      if (!m) return sig;
      const args = m[2].split(",").map(s => s.trim()).filter(Boolean).map(x => {
        const n = x.replace(/[\[\]=].*$/, "");
        if (n === "A") return a;
        if (n === "B") return b;
        return "□";
      });
      return `${m[1]}(${args.join(", ")})`;
    }
    function mountOps() {
      const host = document.getElementById("mpOpsHost");
      if (!host || !cat) return;
      const n = cat.ops.reduce((x, gr) => x + gr.items.length, 0);
      const was = host.querySelector("details")?.open;
      host.innerHTML = `<details class="mp"${was ? " open" : ""}><summary>${esc(t("ops_all", { n }))}</summary><div class="mp-body">
        <div class="mp-tools"><input type="search" id="mpOpQ" placeholder="${esc(t("ops_search"))}" value="${esc(ui.opQ)}"></div><div id="mpOpList">${opsHtml()}</div></div></details>
        <details class="mp" id="mpDec"><summary>${esc(t("decomp"))}</summary><div class="mp-body"><div class="mp-ops">${cat.decomp.map(k => `<button type="button" data-dec="${esc(k)}">${esc(k)}</button>`).join("")}</div><div id="mpDecRes"></div></div></details>`;
    }
    const facTable = (v) => {
      const M = Array.isArray(v) ? (Array.isArray(v[0]) ? v : [v]) : [[v]];
      return `<table>${M.map(r => `<tr>${r.map(x => `<td>${esc(fmt(x))}</td>`).join("")}</tr>`).join("")}</table>`;
    };
    async function decompose(id) {
      const name = o.sel(), cells = o.numericCells(name);
      const box = document.getElementById("mpDecRes");
      if (!cells) { if (box) box.innerHTML = `<div class="note warn">${esc(lang() === "en" ? "Only for matrices without variables." : "Nur für Matrizen ohne Variablen.")}</div>`; return; }
      const r = await api("api/matrix/decompose", { cells, id });
      if (r.error) { box.innerHTML = `<div class="note warn">${esc(r.error)}</div>`; return; }
      box.innerHTML = Object.entries(r.factors).map(([k, v]) => `<div class="mp-fac"><b>${esc(k)}</b> ${Array.isArray(v) ? `<button class="ghost" data-facstore="${esc(k)}">${esc(t("take"))}</button>` : ""}${facTable(v)}</div>`).join("");
      box._factors = r.factors; box._id = id;
    }

    // ------------------------------------------------------------ Ereignisse
    function bind(root) {
      root.addEventListener("input", (e) => {
        const name = o.sel();
        if (e.target.id === "mpQ") { ui.q = e.target.value; const l = document.getElementById("mpList"); if (l && last) l.innerHTML = allHtml(last); }
        if (e.target.id === "mpGq") { ui.gq = e.target.value; const l = document.getElementById("mpPickList"); if (l) l.innerHTML = pickHtml(name); const d = document.getElementById("mpPicks"); if (d && ui.gq) d.open = true; }
        if (e.target.id === "mpOpQ") { ui.opQ = e.target.value; const l = document.getElementById("mpOpList"); if (l) l.innerHTML = opsHtml(); }
      });
      root.addEventListener("change", (e) => {
        if (e.target.id === "mpNo") { ui.no = e.target.checked; const l = document.getElementById("mpList"); if (l && last) l.innerHTML = allHtml(last); }
        if (e.target.id === "mpDom") { ui.domain = e.target.value; const nm = o.sel(), b = document.getElementById("mpRes"); if (b) b.innerHTML = resHtml(nm, o.formOf(nm)); }
      });
      root.addEventListener("toggle", (e) => {
        if (e.target.id === "mpAll") { ui.open = e.target.open; const l = document.getElementById("mpList"); if (ui.open && l && last) l.innerHTML = allHtml(last); }
      }, true);
      root.addEventListener("click", (e) => {
        const name = o.sel();
        const d = e.target.closest("[data-pdef]");
        if (d && last) { const k = d.dataset.pdef; ui.defs[k] = !ui.defs[k]; const l = document.getElementById("mpList"); if (l) l.innerHTML = allHtml(last); return; }
        const gb = e.target.closest("[data-goal]");
        if (gb) {
          const sel = goalsOf(name), k = gb.dataset.goal, at = sel.indexOf(k);
          if (at >= 0) sel.splice(at, 1); else sel.push(k);
          gb.classList.toggle("on", at < 0);
          const rb = document.getElementById("mpRes"); if (rb && ui.res[name]) rb.innerHTML = resHtml(name, o.formOf(name));
          const tab = propTab(), c = document.getElementById("mpChosen");
          if (c) c.textContent = sel.length ? `${t("chosen")} ${sel.map(id => (tab[id] ? loc(tab[id]) : id)).join(", ")}` : t("goal_hint");
          return;
        }
        if (e.target.id === "mpSolve") return solve(name, o.formOf(name));
        const take = e.target.closest("[data-take]");
        if (take) {
          const r = ui.res[name], s = r && r.solutions[+take.dataset.take];
          if (s && s.matrix) { const n = o.freshName(name); o.keep(n, s.matrix); toast(t("stored", { n })); }
          return;
        }
        const sig = e.target.closest("[data-opsig]");
        if (sig) {
          const expr = fillSig(sig.dataset.opsig);
          if (expr.includes("□")) { o.setExpr(expr); return; }
          return o.evalExpr(expr);
        }
        const dec = e.target.closest("[data-dec]");
        if (dec) return decompose(dec.dataset.dec);
        const fs = e.target.closest("[data-facstore]");
        if (fs) {
          const box = document.getElementById("mpDecRes"), n = o.freshName(`${name}_${fs.dataset.facstore}`);
          o.keep(n, box._factors[fs.dataset.facstore]); toast(t("stored", { n }));
        }
      });
    }

    // ------------------------------------------------------------ Aktualisieren
    async function refresh() {
      const box = document.getElementById("matInfo");
      if (!box) return;
      const my = ++seq, name = o.sel();
      if (!name) { box.innerHTML = ""; return; }
      await loadCat();
      if (my !== seq) return;
      mountOps();
      const form = o.formOf(name);
      if (form) return showGoals(box, name, form);
      const cells = o.numericCells(name);
      if (!cells) { box.innerHTML = ""; return; }
      const r = await api("api/matrix/analyze", { cells });
      if (my !== seq || !document.getElementById("matInfo")) return;
      if (r.error) { box.innerHTML = `<div class="small">${esc(r.error)}</div>`; return; }
      showAnalysis(box, r);
    }
    let timer = 0;
    const refreshSoon = () => { clearTimeout(timer); timer = setTimeout(refresh, 260); };
    bind(document.getElementById("p-mat"));
    return { refresh, refreshSoon };
  }
  g.MatPanel = { create };
})(window);
