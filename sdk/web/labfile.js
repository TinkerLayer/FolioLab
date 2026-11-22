/* Dateien öffnen und ablegen (LabFile). Braucht labcore.js (Meldungen).
 *
 *   const files = await LabFile.pick({accept: ".csv,.txt", multiple: true})   → File[] (leer bei Abbruch); nur im Klick aufrufen
 *   const off = LabFile.drop(el, {accept: ".flps", onFiles(files), multiple, window: false, cls: "drop", onReject(files)})
 *       Zähler statt dragenter/dragleave einzeln (kein Flackern über Kindelementen); reagiert nur auf Dateien, nicht auf Text;
 *       window: true hört im ganzen Fenster, el bekommt die Klasse (z. B. ein Überlagerungs-Element); nicht passende Dateien
 *       werden mit einer Meldung in der aktiven Sprache abgelehnt (onReject ersetzt die Meldung).
 *   LabFile.readText(file) / readJson(file) / readBuffer(file)      readJson wirft bei ungültigem JSON einen lesbaren Fehler
 *   LabFile.matches(file, accept)                                    reine Prüfung gegen ".ext,.ext,image/*,type/sub"
 */
(function (g) {
  "use strict";
  const C = g.LabCore;
  if (!C) { console.warn("labfile.js braucht labcore.js (vorher einbinden)."); return; }
  const { L } = C;

  /** accept wie im HTML-Attribut: ".csv,.txt", "image/*", "application/json" (Gross-/Kleinschreibung egal; leer = alles) */
  function matches(file, accept) {
    const list = String(accept || "").split(",").map((s) => s.trim().toLowerCase()).filter(Boolean);
    if (!list.length) return true;
    const name = String(file.name || "").toLowerCase(), type = String(file.type || "").toLowerCase();
    return list.some((a) => (a.startsWith(".") ? name.endsWith(a) : a.endsWith("/*") ? type.startsWith(a.slice(0, -1)) : type === a));
  }

  function pick(o) {
    o = o || {};
    return new Promise((resolve) => {
      const inp = document.createElement("input");
      inp.type = "file";
      if (o.accept) inp.accept = o.accept;
      if (o.multiple) inp.multiple = true;
      inp.hidden = true;
      inp.style.display = "none";
      document.body.appendChild(inp);
      let done = false;
      const end = (files) => { if (done) return; done = true; inp.remove(); resolve(files); };
      inp.addEventListener("change", () => end(Array.from(inp.files || [])));
      inp.addEventListener("cancel", () => end([]));
      inp.click();
    });
  }

  const hasFiles = (e) => !!(e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files"));

  function drop(el, o) {
    o = o || {};
    const cls = o.cls || "drop", host = o.window ? document : el;
    let depth = 0;
    const on = (v) => { el.classList.toggle(cls, v); if (o.onActive) o.onActive(v); };
    const enter = (e) => { if (!hasFiles(e)) return; e.preventDefault(); if (++depth === 1) on(true); };
    const over = (e) => { if (!hasFiles(e)) return; e.preventDefault(); if (e.dataTransfer) e.dataTransfer.dropEffect = "copy"; };
    const leave = (e) => { if (!hasFiles(e)) return; depth = Math.max(0, depth - 1); if (depth === 0) on(false); };
    const dropped = (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      depth = 0; on(false);
      let files = Array.from(e.dataTransfer.files || []);
      const ok = files.filter((f) => matches(f, o.accept)), bad = files.filter((f) => !matches(f, o.accept));
      if (bad.length) {
        if (o.onReject) o.onReject(bad);
        else C.toast(L(`Dateityp nicht unterstützt: ${bad.map((f) => f.name).join(", ")}${o.accept ? ` (erwartet: ${o.accept})` : ""}.`,
          `File type not supported: ${bad.map((f) => f.name).join(", ")}${o.accept ? ` (expected: ${o.accept})` : ""}.`), "err");
      }
      files = o.multiple ? ok : ok.slice(0, 1);
      if (files.length && o.onFiles) o.onFiles(files, e);
    };
    host.addEventListener("dragenter", enter);
    host.addEventListener("dragover", over);
    host.addEventListener("dragleave", leave);
    host.addEventListener("drop", dropped);
    return () => {
      host.removeEventListener("dragenter", enter); host.removeEventListener("dragover", over);
      host.removeEventListener("dragleave", leave); host.removeEventListener("drop", dropped);
      on(false);
    };
  }

  const readText = (f) => f.text();
  const readBuffer = (f) => f.arrayBuffer();
  async function readJson(f) {
    const t = (await f.text()).replace(/^﻿/, "");
    try { return JSON.parse(t); } catch (e) { throw new Error(L(`${f.name}: kein gültiges JSON (${e.message})`, `${f.name}: not valid JSON (${e.message})`)); }
  }

  g.LabFile = { pick, drop, matches, readText, readJson, readBuffer };
})(window);
