/* Projekt-Index (A7) für Modulseiten. Der Modulserver stellt /api/index/list|add|get bereit (labindex.route).
 *
 *   LabIndex.add(api, toast, {key, label, quantity: {value, unit, u?}, type, conditions?, source?, provenance?})
 *     – fragt Grösse, Art und Notiz nach und legt einen neuen, unveränderlichen Eintrag an.
 *   LabIndex.browse(api, toast, onTake?)
 *     – zeigt alle Einträge des aktiven Projekts nach Grösse (Alternativen untereinander); onTake(entry) übernimmt.
 *   LabIndex.taker({api, toast, get, set, names, vars, refresh, save, el, reveal?})
 *     – Indexwerte als benannte Variablen eigener Gleichungen: .take(entry), .render(), .defs(), .ext(), .own(rows).
 *
 * Alle Texte stehen in Deutsch und Englisch. Die Fenster laufen über LabDialog (labdialog.js, wenn eingebunden: Eingaben prüfen
 * vor dem Schliessen, Fehler im Fenster, Esc fragt nach); ohne labdialog.js greift ein kleiner Ersatz mit gleichem Verhalten.
 */
(function (g) {
  "use strict";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const L = (de, en) => (g.LabUI && g.LabUI.lang && g.LabUI.lang() === "en" ? en : de);
  const TYPE_NAMES = { measured: ["gemessen", "measured"], calculated: ["berechnet", "calculated"], tabulated: ["Tabellenwert", "tabulated value"], estimated: ["Schätzung", "estimate"] };
  const typeName = (k) => (TYPE_NAMES[k] ? L(TYPE_NAMES[k][0], TYPE_NAMES[k][1]) : k);
  const typeOptions = (sel) => Object.keys(TYPE_NAMES).map((k) => `<option value="${k}" ${k === sel ? "selected" : ""}>${esc(typeName(k))}</option>`).join("");
  const numTxt = (v) => (g.LabCore ? g.LabCore.num.fmt(v, { sig: 6, exp: "never" }) : String(+Number(v).toPrecision(6)));
  const fmt = (q) => `${numTxt(q.value)}${q.u != null ? ` ± ${numTxt(q.u)}` : ""} ${q.unit || ""}`.trim();
  const ERR = "var(--err-ink,#b00)";
  const fail = (j) => (j && j.error) || L("Fehler", "Error");

  // Ersatz für LabDialog.open, falls die Seite labdialog.js (noch) nicht lädt: gleiche Aufrufform, kleiner Umfang
  function miniOpen(o) {
    return new Promise((resolve) => {
      const d = document.createElement("dialog");
      d.className = "labindex";
      d.style.cssText = `max-width:${o.wide ? 760 : 460}px;width:94vw;border:1px solid var(--line,#bbb);border-radius:8px;padding:16px;font:inherit;background:var(--panel,#fff);color:var(--ink,inherit)`;
      d.innerHTML = `<form style="display:flex;flex-direction:column;gap:8px"><b style="font-size:1.05em">${esc(o.title)}</b><div data-body>${o.body}</div>
        <div data-err role="alert" style="color:${ERR}" hidden></div><div style="display:flex;gap:6px;justify-content:flex-end">
        <button type="button" data-cancel>${esc(o.cancel || L("Abbrechen", "Cancel"))}</button>${o.ok === null ? "" : `<button type="submit" class="primary">${esc(o.ok || "OK")}</button>`}</div></form>`;
      document.body.appendChild(d);
      const f = d.querySelector("form"), err = d.querySelector("[data-err]"), body = d.querySelector("[data-body]");
      let done = false;
      const end = (v) => { if (done) return; done = true; if (d.open) d.close(); d.remove(); resolve(v); };
      d.querySelector("[data-cancel]").addEventListener("click", () => end(null));
      d.addEventListener("close", () => end(null));
      f.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        err.hidden = true;
        try {
          const r = o.check ? await o.check(body) : true;
          if (r && r.error) { err.textContent = r.error; err.hidden = false; return; }
          end(r === undefined ? true : r);
        } catch (e) { err.textContent = e.message; err.hidden = false; }
      });
      if (o.onOpen) o.onOpen(body, { close: end, dialog: d });
      d.showModal();
    });
  }
  const open = (o) => (g.LabDialog ? g.LabDialog.open(o) : miniOpen(o));
  const small = (s) => `<div class="small" style="opacity:.8;margin-bottom:6px">${s}</div>`;

  async function add(api, toast, e) {
    const r = await open({
      title: L("In den Projektindex", "Into the project index"), ok: L("Eintragen", "Enter"),
      body: `${small(esc(L("Ein Indexeintrag ist projektweit aus jedem Modul lesbar und wird nie überschrieben. Ein anderer Wert für dieselbe Grösse wird als Alternative daneben abgelegt.",
        "An index entry can be read from every module of the project and is never overwritten. A different value for the same quantity is stored next to it as an alternative.")))}
        <div style="margin-bottom:6px"><b>${esc(fmt(e.quantity))}</b> – ${esc(e.label || "")}</div>
        <label style="display:block">${esc(L("Grösse (Schlüssel, fasst Alternativen zusammen)", "Quantity (key, groups alternatives)"))} <input name="key" maxlength="80" style="width:100%" value="${esc(e.key || e.label || "")}" required></label>
        <label style="display:block;margin-top:6px">${esc(L("Art", "Kind"))} <select name="type">${typeOptions(e.type)}</select></label>
        <label style="display:block;margin-top:6px">${esc(L("Notiz", "Note"))} <input name="note" maxlength="300" style="width:100%"></label>`,
      check: async (b) => {
        const j = await api("api/index/add", { ...e, key: b.querySelector("[name=key]").value.trim(), type: b.querySelector("[name=type]").value, note: b.querySelector("[name=note]").value.trim() });
        return !j || j.error ? { error: fail(j) } : { j };
      },
    });
    if (!r) return null;
    const j = r.j, alt = (j.alternative_to || []).length;
    toast(L(`Im Projektindex als ${j.id}${alt ? ` (Alternative zu ${alt} vorhandenen Werten)` : ""}.`,
      `Stored in the project index as ${j.id}${alt ? ` (alternative to ${alt} existing values)` : ""}.`));
    return j;
  }

  // mehrere Ergebnisse auf einmal (z. B. alle Stufen eines TGA-Laufs): ein Dialog mit Häkchen und Schlüssel je Zeile
  async function addMany(api, toast, entries, title) {
    const rows = entries.map((e, i) => `<tr><td><input type="checkbox" name="on${i}" checked aria-label="${esc(L("Eintragen", "Enter"))}"></td>
      <td><input name="key${i}" maxlength="80" style="width:100%" value="${esc(e.key || e.label || "")}" aria-label="${esc(L("Schlüssel", "Key"))}"></td>
      <td style="text-align:right;white-space:nowrap">${esc(fmt(e.quantity))}</td></tr>`).join("");
    const r = await open({
      title: title || L("In den Projektindex", "Into the project index"), ok: L("Eintragen", "Enter"), wide: true,
      body: `${small(esc(L("Jede Zeile wird ein eigener, unveränderlicher Eintrag; vorhandene Werte derselben Grösse bleiben als Alternativen bestehen.",
        "Each row becomes its own immutable entry; existing values of the same quantity stay as alternatives.")))}
        <table style="width:100%">${rows}</table>
        <label style="display:block;margin-top:6px">${esc(L("Art", "Kind"))} <select name="type">${typeOptions((entries[0] || {}).type)}</select></label>`,
      check: async (b) => {
        const out = [];
        for (let i = 0; i < entries.length; i++) {
          if (!b.querySelector(`[name=on${i}]`).checked) continue;
          const j = await api("api/index/add", { ...entries[i], key: b.querySelector(`[name=key${i}]`).value.trim(), type: b.querySelector("[name=type]").value });
          if (!j || j.error) return { error: (out.length ? L(`${out.length} Einträge sind schon angelegt. `, `${out.length} entries were already stored. `) : "") + fail(j) };
          out.push(j);
        }
        return { out };
      },
    });
    const out = r ? r.out : [];
    if (out.length) toast(L(`${out.length} Einträge im Projektindex (${out.map((x) => x.id).join(", ")}).`, `${out.length} entries in the project index (${out.map((x) => x.id).join(", ")}).`));
    return out;
  }

  async function browse(api, toast, onTake) {
    const j = await api("api/index/list", {});
    if (!j || j.error) return toast(fail(j), true);
    const rows = j.groups.map((gp) => gp.entries.map((e, i) => {
      const p = e.provenance || {};
      return `<tr${i ? ' style="opacity:.92"' : ""}><td>${i ? "" : `<b>${esc(gp.key)}</b>${gp.entries.length > 1 ? ` <small>(${esc(L(`${gp.entries.length} Werte`, `${gp.entries.length} values`))})</small>` : ""}`}</td>
        <td style="text-align:right;white-space:nowrap">${esc(fmt(e.quantity))}</td><td>${esc(typeName(e.type))}</td>
        <td><small>${esc(e.id)} · ${esc([p.module, p.env_name || p.env, p.item_name].filter(Boolean).join(" · "))}${p.share ? ` · ${esc(p.share)} v${esc(p.version)}` : ""}${e.source && e.source.title ? ` · ${esc(e.source.title)}` : ""}${e.note ? ` · ${esc(e.note)}` : ""}</small></td>
        <td style="white-space:nowrap"><button type="button" data-hist="${esc(e.id)}" title="${esc(L("Herkunft bis zur Rohdatei", "Provenance down to the raw file"))}">${esc(L("Herkunft", "Provenance"))}</button>${onTake ? ` <button type="button" data-take="${esc(e.id)}">${esc(L("Übernehmen", "Use"))}</button>` : ""}</td></tr>`;
    }).join("")).join("");
    const all = Object.fromEntries(j.groups.flatMap((gp) => gp.entries).map((e) => [e.id, e]));
    open({                                              // nicht abwarten: wie bisher kehrt browse() sofort zurück
      title: L("Projektindex", "Project index"), ok: null, cancel: L("Schliessen", "Close"), wide: true, dirty: false,
      body: `${small(esc(L("Kuratierte Werte dieses Projekts. Mehrere Werte unter einer Grösse sind Alternativen mit eigener ID.", "Curated values of this project. Several values under one quantity are alternatives with their own ID.")))}
        ${rows ? `<div style="max-height:60vh;overflow:auto"><table style="width:100%;border-collapse:collapse">${rows}</table></div>` : `<p>${esc(L("Noch leer. Ergebnisse lassen sich in den Modulen über „In den Projektindex …“ eintragen.", "Still empty. Results can be entered from the modules with “Into the project index …”."))}</p>`}
        <div style="margin-top:8px"><button type="button" data-deps title="${esc(L("Freigabe-Versionen, Indexeinträge und Rohdateien, die Berichte dieses Projekts benutzen", "Share versions, index entries and raw files used by reports of this project"))}">${esc(L("Abhängigkeiten exportieren", "Export dependencies"))}</button></div>`,
      onOpen: (b, ctl) => {
        b.querySelectorAll("[data-take]").forEach((x) => x.addEventListener("click", () => { ctl.close(null); onTake(all[x.dataset.take]); }));
        b.querySelectorAll("[data-hist]").forEach((x) => x.addEventListener("click", () => history(api, toast, { index: x.dataset.hist })));
        b.querySelector("[data-deps]").addEventListener("click", () => exportDeps(api, toast));
      },
    });
  }

  // A8: Herkunft auf Anfrage – ref = {index} | {share, version} | {module, env, item}
  async function history(api, toast, ref) {
    const j = await api("api/prov/chain", { ref });
    if (!j || j.error) return toast(fail(j), true);
    const icon = { index: "▣", share: "⇄", env: "▤", raw: "◆", end: "●" };
    const steps = j.steps.map((s) => `<li style="margin:4px 0"><b>${icon[s.level] || "•"} ${esc(s.title)}</b>${s.ok === false ? ` <span style="color:${ERR}">(${esc(L("fehlt", "missing"))})</span>` : ""}
      <div style="opacity:.85">${esc(s.detail || "")}</div>
      ${s.path ? `<div><small>${esc(L("Pfad", "Path"))}: <code style="word-break:break-all">${esc(s.path)}</code></small></div>` : ""}
      ${s.sha256 ? `<div><small>SHA-256: <code>${esc(s.sha256)}</code>${s.sha_matches_id ? " ✓ " + esc(L("stimmt mit der gespeicherten ID überein", "matches the stored ID")) : ""}</small></div>` : ""}
      ${s.protocol && s.protocol.length ? `<div><small>${esc(L("Bearbeitung", "Processing"))}: ${s.protocol.map(esc).join(" → ")}</small></div>` : ""}</li>`).join("");
    return open({ title: L("Herkunft", "Provenance"), ok: null, cancel: L("Schliessen", "Close"), wide: true, dirty: false, body: `<ol style="padding-left:1.2em;margin:0">${steps}</ol>` });
  }

  async function exportDeps(api, toast) {
    const j = await api("api/prov/deps", {});
    if (!j || j.error) return toast(fail(j), true);
    const name = `abhaengigkeiten-${j.project}.json`, text = JSON.stringify(j, null, 2);
    if (g.LabCore) g.LabCore.download(name, text, { type: "application/json" });
    else {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([text], { type: "application/json" }));
      a.download = name;
      document.body.appendChild(a); a.click(); a.remove();
    }
    toast(L(`${j.shares.length} Versionen, ${j.index.length} Indexeinträge, ${j.raw_files.length} Rohdateien aufgelistet.`,
      `${j.shares.length} versions, ${j.index.length} index entries, ${j.raw_files.length} raw files listed.`));
  }

  // ---- Indexwerte als Variablen eigener Gleichungen (labcalc.formulas, Kanal ext_values) ----
  // Der Wert bleibt in seiner Einheit, mit u und Herkunft. Je Wert eine Berichtszeile <name>_idx = <name>; so steht er mit
  // Einheit, ± und Quelle in der Gleichungstabelle. Einheiten prüft der Server (taken.py des Moduls).
  const NAME_RE = /^[A-Za-z][A-Za-z0-9_]{0,23}$/;
  const originOf = (e) => { const p = e.provenance || {}; return [p.module, p.env_name || p.env, p.item_name].filter(Boolean).join(" · "); };
  function symFor(e) {
    const s = String(e.key || "x").normalize("NFKD").replace(/[^A-Za-z0-9_]+/g, "_").replace(/^_+|_+$/g, "").replace(/^(\d)/, "x$1").slice(0, 20);
    return NAME_RE.test(s) ? s : "x";
  }
  function sigDigits(v) {
    const n = String(Math.abs(+v)).replace(/e.*$/, "").replace(".", "").replace(/^0+/, "").length;
    return Math.max(4, Math.min(10, n));
  }
  function takenItem(e, name) {
    const q = e.quantity || {}, o = originOf(e), s = e.source;
    return { key: name, label: String(e.label || e.key || name).slice(0, 80), value: +q.value, unit: q.unit || "", ...(+q.u > 0 ? { u: +q.u } : {}),
      from: "index", from_name: `Projektindex ${e.id}${o ? " · " + o : ""}`, mode: "index", index: e.id, type: e.type || "",
      row: `${name.slice(0, 20)}_idx`, source: s && (s.title || s.doi || s.url) ? s : null };
  }
  const takenDefs = (list) => (list || []).map((t) => ({ sym: t.row, label: `${t.label.slice(0, 50)} · ${t.from_name}`.slice(0, 120), expr: t.key,
    unit: t.unit, digits: sigDigits(t.value), source: t.source || null }));
  const ownRows = (list, rows) => (rows || []).filter((r) => !(list || []).some((t) => t.row === r.sym));

  async function askName(e, used) {
    let name = symFor(e);
    for (let i = 1; used.has(name) || used.has(`${name.slice(0, 20)}_idx`); i++) name = `${symFor(e).slice(0, 18)}_i${i > 1 ? i : ""}`;
    const r = await open({
      title: L("In die eigenen Gleichungen", "Into the own equations"), ok: L("Übernehmen", "Use"), dirty: false,
      body: `<div style="margin-bottom:4px"><b>${esc(fmt(e.quantity))}</b> – ${esc(e.label || e.key || "")}</div>
        <div class="small" style="opacity:.8">${esc(e.id)}${originOf(e) ? " · " + esc(originOf(e)) : ""}</div>
        <label style="display:block;margin-top:6px">${esc(L("Name in den Gleichungen", "Name in the equations"))} <input name="sym" maxlength="24" style="width:100%" spellcheck="false" value="${esc(name)}"></label>
        <div class="small" style="opacity:.8;margin-top:4px">${esc(L("Gleichungen rechnen mit dem Zahlenwert in dieser Einheit. Neben einer Grösse gleicher Art in anderer Einheit wird die Gleichung abgelehnt.",
          "Equations use the number in this unit. Next to a quantity of the same kind in another unit the equation is refused."))}</div>`,
      check: (b) => {
        const s = b.querySelector("[name=sym]").value.trim();
        const msg = !NAME_RE.test(s) ? L("Name: Buchstabe am Anfang, dann Buchstaben, Ziffern oder _ (höchstens 24 Zeichen).", "Name: a letter first, then letters, digits or _ (at most 24 characters).")
          : used.has(s) || used.has(`${s.slice(0, 20)}_idx`) ? L(`„${s}“ ist hier schon vergeben.`, `“${s}” is already used here.`) : "";
        return msg ? { error: msg, field: "sym" } : { name: s };
      },
    });
    return r ? r.name : null;
  }

  function taker(o) {
    const list = () => o.get() || [];
    async function verify() {                          // reservierte Namen (pi, R …) benennt der Server um: dann nicht still weiter
      const vars = o.vars() || [];
      if (!vars.length) return;
      const bad = list().filter((t) => !vars.some((v) => v.name === t.key && v.ext));
      if (!bad.length) return;
      o.set(list().filter((t) => !bad.includes(t)));
      o.toast(L(`„${bad[0].key}“ ist ein reservierter Name; Wert nicht übernommen.`, `“${bad[0].key}” is a reserved name; value not taken.`), true);
      await o.refresh();
    }
    function render() {
      const el = o.el && o.el();
      if (!el) return;
      const L_ = list();
      el.hidden = !L_.length;
      el.innerHTML = L_.length ? `<div class="small" style="margin:6px 0 2px"><b>${esc(L("Aus dem Projektindex", "From the project index"))}</b></div>` + L_.map((t, i) =>
        `<div style="display:flex;gap:6px;align-items:baseline;flex-wrap:wrap"><code>${esc(t.key)}</code><span>= ${esc(fmt(t))}</span><span class="small" style="opacity:.8;flex:1 1 120px">${esc(t.label)} · ${esc(t.from_name)}</span>
          <button type="button" data-t-h="${i}">${esc(L("Herkunft", "Provenance"))}</button><button type="button" data-t-x="${i}" aria-label="${esc(L("Entfernen", "Remove"))}" title="${esc(L("Entfernen", "Remove"))}">×</button></div>`).join("") : "";
      el.onclick = async (ev) => {
        const h = ev.target.closest("[data-t-h]"), x = ev.target.closest("[data-t-x]");
        if (h) return history(o.api, o.toast, { index: list()[+h.dataset.tH].index });
        if (!x) return;
        o.set(list().filter((_, i) => i !== +x.dataset.tX));
        await o.refresh(); render(); o.save();
      };
    }
    async function take(e) {
      const q = e && e.quantity;
      if (!q || !Number.isFinite(+q.value)) return o.toast(L("Dieser Eintrag hat keinen Zahlenwert.", "This entry has no number."), true);
      const had = list().find((t) => t.index === e.id);
      if (had) return o.toast(L(`Schon übernommen als ${had.key}.`, `Already taken as ${had.key}.`));
      const used = new Set([...(o.names() || []), ...list().flatMap((t) => [t.key, t.row])]);
      const name = await askName(e, used);
      if (!name) return;
      const it = takenItem(e, name);
      o.set([...list(), it]);
      await o.refresh();
      await verify();
      render(); o.save();
      if (o.reveal) o.reveal();
      if (list().includes(it)) o.toast(L(`${name} aus dem Projektindex (${e.id}) übernommen.`, `${name} taken from the project index (${e.id}).`));
    }
    return { take, render, verify, defs: () => takenDefs(list()), own: (rows) => ownRows(list(), rows), ext: (rest) => [...list(), ...(rest || [])] };
  }

  g.LabIndex = { add, addMany, browse, history, exportDeps, taker, takenItem, takenDefs, ownRows, symFor, originOf };
})(window);
