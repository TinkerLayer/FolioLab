/* Umgebungen (A2) für Modulseiten: geladene Dateien und Arbeitsstand bleiben über Neustarts erhalten.
 * Der Modulserver stellt /api/env/open|info|client|switch|create|rename|delete bereit (labproject.ModuleEnvs).
 *
 *   const ENVS = LabEnv.create({
 *     api, toast,                       // Funktionen der Seite
 *     keep: ["name", "pipeline", …],    // Felder je Eintrag, die gespeichert werden
 *     list: () => S.runs,               // aktuelle Einträge (Objekte mit .id)
 *     sel: () => S.sel,
 *     reset: () => { S.runs = []; S.sel = -1; },
 *     add: async (d, saved) => { … },   // Eintrag aus Serverbeschreibung d anlegen, gespeicherte Felder übernehmen
 *     done: (sel, extra) => { … },      // danach auswählen und neu zeichnen
 *     extra: () => ({…}),               // optional: Zustand der Seite ausserhalb der Einträge
 *     label: document.querySelector("#envName"),
 *   });
 *   await ENVS.open();  ENVS.save() nach Änderungen;  ENVS.dialog() aus dem Menü.
 *   ENVS.onState(fn)  fn("saving" | "saved" | "failed"): Zustand des Speicherns (zu LabUI.saveChip); ENVS.retry() speichert erneut.
 *   Ein fehlgeschlagenes Speichern wird einmal wiederholt und dann gemeldet (Meldung und Zustand "failed"), nie still verschluckt.
 */
(function (g) {
  "use strict";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const L = (de, en) => (g.LabUI && g.LabUI.lang && g.LabUI.lang() === "en" ? en : de);
  // Die Zusammenfassung muss unter die Grenze des Servers passen (labproject.MAX_SUMMARY, 48 KB); sonst bliebe die alte
  // stehen. UI-18: Grafiken (plots) zuerst ausdünnen, dann weniger Grafiken, zuletzt den Wertekatalog kürzen.
  const MAX_SUMMARY = 46000;
  const size = (x) => JSON.stringify(x).length;
  function fitSummary(s) {
    if (!s || typeof s !== "object") return s;
    const pack = (p, n) => (g.LabBoard && g.LabBoard.packPlots ? g.LabBoard.packPlots(p, n) : []);
    s = { ...s };
    if (Array.isArray(s.plots)) {
      s.plots = pack(s.plots, 120);
      for (const n of [60, 30]) if (size(s) > MAX_SUMMARY) s.plots = pack(s.plots, n);
      while (s.plots.length > 1 && size(s) > MAX_SUMMARY) s.plots = s.plots.slice(0, -1);
      if (!s.plots.length) delete s.plots;
    }
    if (Array.isArray(s.values) && size(s) > MAX_SUMMARY) { s.values = [...s.values]; while (s.values.length && size(s) > MAX_SUMMARY) s.values.pop(); }
    if (size(s) > MAX_SUMMARY) delete s.plots;
    return s;
  }

  function create(o) {
    let info = null, timer = 0, ready = false, state = "", failedShown = false, saving = null, again = false;
    const stateFns = [];
    const setState = (s) => { state = s; stateFns.forEach((fn) => { try { fn(s); } catch (e) { console.warn(e); } }); };
    const snapshot = () => ({
      sel: o.sel(),
      items: Object.fromEntries(o.list().map((x) => [x.id, Object.fromEntries(o.keep.map((k) => [k, x[k]]))])),
      extra: o.extra ? o.extra() : null,
      ...(g.LabUI && g.LabUI.device && g.LabUI.device() ? { device: g.LabUI.device() } : {}),   // gewähltes Messgerät (Kopie)
      ...(o.summary ? { summary: fitSummary(o.summary()) } : {}),      // UI-10: kurze Zusammenfassung für die Übersicht
      ...(o.report ? { report: reportOf() } : {}),                     // Berichtsauftrag für „Import“ im Bericht
    });
    // Der Körper, den „Zum Bericht“ jetzt an /api/bundle schicken würde; damit baut der Hub den Bericht dieser
    // Umgebung, ohne dass sie offen sein muss. Fehler im Seitencode dürfen das Speichern nicht verhindern.
    const reportOf = () => {
      try {
        const r = o.report();
        if (!r || typeof r !== "object") return null;
        return g.LabUI && g.LabUI.deviceBody ? { ...r, ...g.LabUI.deviceBody() } : r;
      } catch (e) { return null; }
    };
    if (g.LabUI && g.LabUI.onDevice) g.LabUI.onDevice(() => save());
    const title = () => {
      if (!info || !o.label) return;
      const e = info.envs.find((x) => x.id === info.active);
      o.label.textContent = `${info.project.name} · ${e ? e.name : info.active}`;
      o.label.hidden = false;
    };
    async function apply(j) {
      if (!j || j.error) { if (j) o.toast(L("Umgebung: ", "Environment: ") + j.error, true); return; }
      info = { project: j.project, envs: j.envs, active: j.active };
      ready = false;
      o.reset();
      if (g.LabUI && g.LabUI.setDevice) g.LabUI.setDevice((j.client && j.client.device) || null, true);
      const saved = (j.client && j.client.items) || {};
      for (const d of j.items || []) {
        const s = saved[d.id] || {};
        const keep = Object.fromEntries(o.keep.filter((k) => s[k] !== undefined && s[k] !== null).map((k) => [k, s[k]]));
        try { await o.add(d, keep); } catch (e) { o.toast(`${d.name || d.id}: ${e.message}`, true); }
      }
      const n = o.list().length;
      const sel = j.client && Number.isInteger(j.client.sel) ? j.client.sel : 0;
      // "reload": die Seite lädt sich neu. Bis dahin nichts mehr speichern – sonst schriebe das pagehide-Speichern den
      // alten Seitenzustand in die eben geöffnete Umgebung.
      if (o.done(n ? Math.min(Math.max(sel, 0), n - 1) : -1, j.client ? j.client.extra : null) === "reload") { clearTimeout(timer); return; }
      ready = true;
      title();
      showErrors(j.errors);
      try { g.dispatchEvent(new CustomEvent("lab:env", { detail: { env: j.active } })); } catch (e) { /* no listener needed */ }
    }
    // The server lists entries it could not restore (`errors`: lines "name: reason", also {error} objects) next to the items.
    // They are said once per load, in the shared message style (LabCore.toast "err"), never dropped silently.
    function showErrors(list) {
      const lines = (Array.isArray(list) ? list : []).map((e) => (e && typeof e === "object" ? e.error || e.message || JSON.stringify(e) : String(e ?? ""))).filter(Boolean);
      if (!lines.length) return;
      const shown = lines.slice(0, 5).join(" · "), more = lines.length > 5 ? L(` · … und ${lines.length - 5} weitere`, ` · … and ${lines.length - 5} more`) : "";
      const msg = L(`${lines.length} ${lines.length === 1 ? "Eintrag" : "Einträge"} der Umgebung konnten nicht wiederhergestellt werden: `,
        `${lines.length} ${lines.length === 1 ? "entry" : "entries"} of the environment could not be restored: `) + shown + more;
      if (g.LabCore && g.LabCore.toast) g.LabCore.toast(msg, "err"); else o.toast(msg, true);
    }
    // Speichern mit Ergebnis: ein Fehlschlag wird einmal wiederholt, dann gemeldet (Meldung nur beim ersten Mal, Zustand "failed").
    // Läuft schon ein Speichern, wird danach genau einmal mit dem neuesten Stand wiederholt.
    async function persist() {
      if (saving) { again = true; return saving; }
      saving = (async () => {
        setState("saving");
        let j;
        for (let n = 0; n < 2; n++) {
          try { j = await o.api("api/env/client", { client: snapshot() }); } catch (e) { j = { error: (e && e.message) || String(e) }; }
          if (j && !j.error) { failedShown = false; setState("saved"); return true; }
          if (n === 0) await new Promise((r) => setTimeout(r, 1500));
        }
        setState("failed");
        if (!failedShown) {
          failedShown = true;
          o.toast(L("Der Arbeitsstand konnte nicht gespeichert werden: ", "The work state could not be saved: ") + ((j && j.error) || "?"), true);
        }
        return false;
      })();
      const ok = await saving;
      saving = null;
      if (again) { again = false; return persist(); }
      return ok;
    }
    function save() {
      if (!ready) return;
      clearTimeout(timer);
      timer = setTimeout(persist, 800);
    }
    function flush(keepalive = false) {
      if (!ready) return Promise.resolve();
      clearTimeout(timer);
      if (keepalive) {
        try {
          fetch("api/env/client", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ client: snapshot() }) });
        } catch (e) { /* Seite schliesst */ }
        return Promise.resolve();
      }
      return persist();
    }
    async function open() {
      await apply(await o.api("api/env/open", {}));
      g.addEventListener("pagehide", () => flush(true));
      g.addEventListener("focus", check);
    }
    async function check() {
      if (!ready) return;
      const j = await o.api("api/env/open", { check: 1 });
      if (j && j.changed) await apply(j);
    }
    const STD = () => L("Die Standardumgebung bleibt immer erhalten.", "The default environment is always kept.");
    const labels = () => ({ title: L("Umgebungen", "Environments"), close: L("Schliessen", "Close"), del: L("Löschen", "Delete"), ren: L("Umbenennen", "Rename"),
      add: L("Neu anlegen", "Create new"), go: L("Öffnen", "Open") });
    const askBody = (i) => `<div class="small" style="margin-bottom:6px">${esc(L("Projekt", "Project"))}: <b>${esc(i.project.name)}</b>. ${esc(L("Eine Umgebung behält ihre Dateien und den Arbeitsstand, auch nach einem Neustart.", "An environment keeps its files and work state, also across restarts."))}</div>
      <select name="id" size="6" style="width:100%" aria-label="${esc(labels().title)}">${i.envs.map((e) => `<option value="${esc(e.id)}" ${e.id === i.active ? "selected" : ""}>${esc(e.name)}${e.id === i.active ? " (" + esc(L("offen", "open")) + ")" : ""}</option>`).join("")}</select>
      <label style="display:block;margin-top:8px">${esc(L("Name (für Neu anlegen oder Umbenennen)", "Name (for create or rename)"))} <input name="name" maxlength="80" style="width:100%"></label>`;
    // Auswahl: {act: "go" | "new" | "ren" | "del" | "cancel", id, name}. Fehler (kein Name, Standardumgebung) bleiben im Dialog.
    function ask(i) {
      const T = labels();
      const read = (root, act) => ({ act, id: root.querySelector("[name=id]").value, name: root.querySelector("[name=name]").value.trim() });
      if (g.LabDialog) {
        return g.LabDialog.open({
          title: T.title, size: "labenv", dirty: false,
          body: askBody(i),
          buttons: [{ value: "cancel", label: T.close, cancel: true }, { value: "del", label: T.del }, { value: "ren", label: T.ren }, { value: "new", label: T.add },
            { value: "go", label: T.go, primary: true }],
          check: (root, act) => {
            const r = read(root, act);
            if (act === "ren" && !r.name) return { error: L("Bitte einen neuen Namen eingeben.", "Please enter a new name."), field: "name" };
            if (act === "ren" && !r.id) return { error: L("Bitte eine Umgebung wählen.", "Please select an environment."), field: "id" };
            if (act === "del" && r.id === "standard") return { error: STD(), field: "id" };
            if (act === "del" && !r.id) return { error: L("Bitte eine Umgebung wählen.", "Please select an environment."), field: "id" };
            return r;
          },
          onOpen: (root, ctl) => { const s = root.querySelector("select"); s.addEventListener("dblclick", () => ctl.dialog.querySelector("button[type=submit]").click()); },
        }).then((r) => (r && typeof r === "object" ? r : { act: "cancel" }));
      }
      return new Promise((res) => {                          // Rückfall ohne LabDialog (ältere Seite)
        const d = document.createElement("dialog");
        d.className = "labenv";
        d.style.cssText = "max-width:440px;width:92vw;border:1px solid var(--line,#bbb);border-radius:8px;padding:16px;font:inherit;background:var(--panel,#fff);color:var(--ink,inherit)";
        d.innerHTML = `<form method="dialog" style="display:flex;flex-direction:column;gap:8px"><b style="font-size:1.05em">${esc(T.title)}</b>${askBody(i)}
          <div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end"><button type="button" data-v="cancel">${esc(T.close)}</button><button type="button" data-v="del">${esc(T.del)}</button>
          <button type="button" data-v="ren">${esc(T.ren)}</button><button type="button" data-v="new">${esc(T.add)}</button><button value="go" class="primary">${esc(T.go)}</button></div></form>`;
        document.body.appendChild(d);
        let act = "cancel";
        d.querySelectorAll("[data-v]").forEach((b) => b.addEventListener("click", () => { act = b.dataset.v; d.close(); }));
        d.addEventListener("close", () => { res(act === "cancel" && d.returnValue === "go" ? read(d, "go") : read(d, act)); d.remove(); });
        d.showModal();
      });
    }
    const sure = (msg, o2) => (g.LabDialog ? g.LabDialog.confirm(msg, o2) : Promise.resolve(window.confirm(msg)));
    async function dialog() {
      const i = await o.api("api/env/info", {});
      if (i.error) return o.toast(i.error, true);
      info = { ...info, project: i.project, envs: i.envs, active: i.active };
      const r = await ask(i);
      if (r.act === "cancel") return;
      if (r.act === "ren" && !r.name) return o.toast(L("Bitte einen neuen Namen eingeben.", "Please enter a new name."), true);
      if (r.act === "del") {
        if (r.id === "standard") return o.toast(STD(), true);
        const yes = await sure(L("Umgebung in den Papierkorb verschieben? Die Dateien bleiben im Projektordner unter _papierkorb.",
          "Move the environment to the trash? The files stay in the project folder under _papierkorb."), { title: L("Umgebung löschen", "Delete environment"), okLabel: L("In den Papierkorb", "Move to trash"), danger: true });
        if (!yes) return;
      }
      await flush();
      if (r.act === "go" && r.id && r.id !== i.active) await apply(await o.api("api/env/switch", { id: r.id }));
      else if (r.act === "new") await apply(await o.api("api/env/create", { name: r.name }));
      else if (r.act === "ren") {
        const j = await o.api("api/env/rename", { id: r.id, name: r.name });
        if (j.error) return o.toast(j.error, true);
        info.envs = j.envs; title();
      } else if (r.act === "del") await apply(await o.api("api/env/delete", { id: r.id }));
    }    // UI-10: Steuerung aus der Übersicht (ohne Dialog)
    async function refresh() {
      const i = await o.api("api/env/info", {});
      if (i && !i.error) { info = { ...info, project: i.project, envs: i.envs, active: i.active }; title(); }
      return info;
    }
    async function switchTo(id) { await flush(); if (info && id === info.active) return; await apply(await o.api("api/env/switch", { id })); }
    async function createNew(name) { await flush(); await apply(await o.api("api/env/create", { name: name || L("Neue Umgebung", "New environment") })); }
    async function rename(id, name) {
      const j = await o.api("api/env/rename", { id, name });
      if (j.error) { o.toast(j.error, true); return; }
      info.envs = j.envs; title();
    }
    // In den Papierkorb (_papierkorb) verschieben; die Standardumgebung bleibt. true, wenn gelöscht.
    async function remove(id) {
      if (id === "standard") { o.toast(STD(), true); return false; }
      await flush();
      const j = await o.api("api/env/delete", { id });
      if (!j || j.error) { o.toast(L("Umgebung: ", "Environment: ") + ((j && j.error) || L("Löschen fehlgeschlagen", "Delete failed")), true); return false; }
      await apply(j);
      return true;
    }
    return { open, save, flush, check, dialog, refresh, switchTo, createNew, rename, remove,
      onState: (fn) => { stateFns.push(fn); if (state) fn(state); }, retry: () => persist(), get state() { return state; },
      get ready() { return ready; }, get info() { return info; } };
  }

  g.LabEnv = { create };
})(window);
