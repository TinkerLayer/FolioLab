/* Ein Dialog für alle Modulseiten (LabDialog). Braucht labcore.js. Ersetzt dialog/dialogCheck/askText/ask/dlg der Module,
 * die <dialog id="dlg">-Gerüste und alle confirm()/prompt()/alert().
 *
 *   LabDialog.open({title, body, ok, cancel, buttons, check, onOpen, left, wide, size, danger, dirty, autofocus, id})
 *       → Promise<Ergebnis | null>
 *       body      HTML-Text oder Element
 *       ok/cancel Beschriftung (null = Knopf weglassen); Standard „OK“/„Abbrechen“
 *       check     async (body, wert) => Ergebnis | {error, field?} | false; läuft beim Bestätigen, BEVOR geschlossen wird.
 *                 Bei {error} bleibt der Dialog mit allen Eingaben offen, der Fehler steht im Dialog (role="alert").
 *                 field (Element, name oder Selektor) nennt das Feld, das den Fokus behält; ohne field bleibt der Fokus, wo er war.
 *       buttons   [{value, label, primary?, danger?, cancel?, check?: false}]: mehrere Aktionen; ohne check ist das Ergebnis value
 *       onOpen    (body, ctl) => …  ctl: {close(wert), error(text, feld?), dialog, body}
 *       dirty     false = Esc schliesst ohne Rückfrage; Funktion/true = eigene Regel. Standard: Rückfrage, sobald etwas eingegeben wurde
 *   LabDialog.confirm(message, {title, okLabel, cancelLabel, danger, html}) → Promise<boolean>
 *   LabDialog.prompt(title, label, value, {okLabel, hint, selectBase, validate, allowEmpty, multiline, placeholder}) → Promise<string | null>
 *   LabDialog.form(head, [{name, label, value, req, list, hint, placeholder, type}], {okLabel, check}) → Promise<string[] | null>
 *   LabDialog.alert(message, {title, okLabel}) → Promise<void>
 *   LabDialog.isOpen()   irgendein <dialog> ist offen (für Tastenkürzel)
 *
 * Verhalten: Enter bestätigt (nie „Abbrechen“; in Textfeldern löst es die Standardaktion aus, Strg+Enter auch im Textbereich), Esc fragt
 * bei Änderungen nach, der Fokus bleibt im Dialog (Tab läuft im Kreis) und kehrt danach zum auslösenden Element zurück,
 * Klick auf den Hintergrund zählt wie Esc. Native <dialog> für Modalität; Stil in @layer lab-base.
 */
(function (g) {
  "use strict";
  const C = g.LabCore;
  if (!C) { console.warn("labdialog.js braucht labcore.js (vorher einbinden)."); return; }
  const { esc, L } = C;

  const CSS = `
dialog.lab-dlg{border:1px solid var(--line,#ccc);border-radius:10px;background:var(--panel,#fff);color:var(--ink,inherit);padding:0;width:min(460px,calc(100vw - 32px));
  box-shadow:0 16px 48px rgba(0,0,0,.3);font:inherit}
dialog.lab-dlg.wide{width:min(780px,calc(100vw - 32px))}
dialog.lab-dlg::backdrop{background:rgba(8,12,14,.45)}
.lab-dlg form{margin:0}
.lab-dlg h3{margin:0;padding:12px 16px;border-bottom:1px solid var(--line,#ccc);font-size:15px}
.lab-dlg .body{padding:8px 16px 12px;max-height:70vh;overflow-y:auto}
.lab-dlg .foot{display:flex;justify-content:flex-end;gap:8px;padding:10px 16px;border-top:1px solid var(--line,#ccc);flex-wrap:wrap}
.lab-dlg .foot .left{margin-right:auto;display:flex;gap:8px;align-items:center}
.lab-dlg .lab-dlg-err{color:var(--err-ink,#9b1c1c);background:var(--err-bg,#fde4e4);border-radius:6px;padding:6px 10px;margin-top:8px;font-size:13px;white-space:pre-line}
.lab-dlg .lab-dlg-err[hidden]{display:none}
.lab-dlg .lab-dlg-msg{margin:6px 0;white-space:pre-line}
.lab-dlg .lab-dlg-hint{margin:2px 0 0;font-size:12px;color:var(--muted,#667)}
.lab-dlg label.lab-dlg-f{display:grid;gap:3px;margin:8px 0;font-size:12.5px;color:var(--muted,#667)}
.lab-dlg label.lab-dlg-f input,.lab-dlg label.lab-dlg-f textarea,.lab-dlg label.lab-dlg-f select{width:100%;box-sizing:border-box;font:inherit;font-size:14px;color:var(--ink,inherit);
  background:var(--panel,#fff);border:1px solid var(--line,#ccc);border-radius:6px;padding:5px 8px}
.lab-dlg button{font:inherit;border:1px solid var(--line,#ccc);background:var(--panel,#fff);color:var(--ink,inherit);border-radius:6px;padding:5px 12px;cursor:pointer}
.lab-dlg button.primary{background:var(--accent,#2a6fdb);color:var(--accent-ink,#fff);border-color:var(--accent,#2a6fdb)}
.lab-dlg button.danger{background:var(--err-ink,#b42318);color:#fff;border-color:var(--err-ink,#b42318)}
.lab-dlg button:disabled{opacity:.5;cursor:default}
.lab-dlg button:focus-visible,.lab-dlg input:focus-visible,.lab-dlg select:focus-visible,.lab-dlg textarea:focus-visible{outline:2px solid var(--accent,#2a6fdb);outline-offset:1px}`;

  let uid = 0;
  const FOCUSABLE = 'a[href],button:not(:disabled),input:not([type=hidden]):not(:disabled),select:not(:disabled),textarea:not(:disabled),[tabindex]:not([tabindex="-1"])';
  const visible = (el) => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);

  function open(o) {
    o = o || {};
    C.layerCss("lab-dialog-css", CSS);
    const prev = document.activeElement;
    const d = document.createElement("dialog");
    d.className = "lab-dlg" + (o.wide ? " wide" : "") + (o.className ? " " + o.className : "");
    if (o.id) d.id = o.id;
    if (o.size) d.dataset.sizeWin = o.size;
    const tid = "lab-dlg-t" + (++uid);
    d.lang = C.lang();
    if (o.title) d.setAttribute("aria-labelledby", tid); else d.setAttribute("aria-label", o.label || L("Dialog", "Dialog"));
    const form = document.createElement("form");
    form.autocomplete = "off";
    if (o.title) { const h = document.createElement("h3"); h.id = tid; h.textContent = o.title; form.appendChild(h); }
    const body = document.createElement("div");
    body.className = "body";
    if (o.body instanceof Node) body.appendChild(o.body); else body.innerHTML = String(o.body ?? "");
    const err = document.createElement("div");
    err.className = "dlgErr lab-dlg-err";
    err.setAttribute("role", "alert");
    err.hidden = true;
    body.appendChild(err);
    form.appendChild(body);

    const foot = document.createElement("div");
    foot.className = "foot";
    if (o.left) { const l = document.createElement("div"); l.className = "left"; l.innerHTML = o.left; foot.appendChild(l); }
    let defs = o.buttons;
    if (!defs) {
      defs = [];
      if (o.cancel !== null) defs.push({ value: null, label: o.cancel || L("Abbrechen", "Cancel"), cancel: true });
      if (o.ok !== null) defs.push({ value: true, label: o.ok || L("OK", "OK"), primary: true, danger: !!o.danger });
    }
    const btns = defs.map((b, i) => {
      const el = document.createElement("button");
      el.type = b.primary ? "submit" : "button";
      el.textContent = b.label;
      if (b.primary) el.classList.add(b.danger ? "danger" : "primary"); else if (b.danger) el.classList.add("danger");
      if (b.cancel) el.dataset.cancel = "1";
      el.dataset.btn = String(i);
      foot.appendChild(el);
      return { def: b, el };
    });
    // die Standardaktion ist der erste Knopf mit primary; die Eingabetaste löst nie „Abbrechen“ aus
    const primary = btns.find((b) => b.def.primary);
    form.appendChild(foot);
    d.appendChild(form);

    return new Promise((resolve) => {
      let done = false, running = false, asking = false, changed = false;
      const finish = (v) => {
        if (done) return;
        done = true;
        try { if (d.open) d.close(); } catch (e) { /* schon zu */ }
        d.remove();
        if (prev && prev.isConnected && prev.focus) { try { prev.focus({ preventScroll: true }); } catch (e) { /* weg */ } }
        resolve(v);
      };
      // the field a message is about: an element, an input name, or a CSS selector; null when there is none (or it is gone)
      const fieldEl = (field) => {
        if (!field) return null;
        if (field instanceof Node) return d.contains(field) ? field : null;
        const s = String(field);
        try { return body.querySelector(`[name="${s.replace(/"/g, "")}"]`) || body.querySelector(s); } catch (e) { return null; }
      };
      const focusEl = (el) => {
        if (!el || !el.focus || el.disabled || !el.isConnected) return false;
        try { el.focus({ preventScroll: false }); } catch (e) { return false; }
        if (el.select && /^(INPUT|TEXTAREA)$/.test(el.tagName)) { try { el.select(); } catch (e) { /* kein Textfeld */ } }
        return d.contains(document.activeElement);
      };
      let errField = null;
      const showErr = (msg, field) => {
        err.textContent = String(msg);
        err.hidden = false;
        errField = fieldEl(field);
        if (!running) focusEl(errField);          // while a check runs the buttons are disabled; press() puts the focus once they are back
      };
      const ctl = { dialog: d, body, close: finish, error: showErr };
      const setBusy = (on) => {
        running = on;
        form.setAttribute("aria-busy", String(on));
        btns.forEach((b) => { if (!b.def.cancel) b.el.disabled = on; });
      };
      async function press(b) {
        if (done || running) return;
        err.hidden = true; err.textContent = "";
        const needsValid = b.def.validate !== false && !b.def.cancel;
        clearOurs();
        if (needsValid && !form.checkValidity()) { form.reportValidity(); return; }
        const runCheck = o.check && b.def.check !== false;
        if (!runCheck) return finish(b.def.value);
        const before = document.activeElement;          // where the user was (a field after Enter, a button after a click)
        errField = null;
        setBusy(true);
        try {
          const r = await o.check(body, b.def.value);
          if (r === false) { /* offen lassen, Text hat die Prüfung selbst gesetzt */ }
          else if (r && r.error) showErr(r.error, r.field);
          else { finish(r === undefined ? (b.def.value === undefined ? true : b.def.value) : r); return; }
        } catch (e) {
          showErr((e && e.message) || String(e));
        }
        setBusy(false);
        if (done) return;
        // after a failed check the focus stays in the offending field; without a named field it goes back to where it was
        if (focusEl(errField)) return;
        if (before && before !== document.body && d.contains(before) && focusEl(before)) return;
        focusEl(b.el);
      }
      async function requestClose() {                       // Esc und Klick auf den Hintergrund
        if (done || running || asking) return;
        const dirty = typeof o.dirty === "function" ? o.dirty(body) : o.dirty === undefined ? changed : !!o.dirty;
        if (!dirty) return finish(null);
        asking = true;
        let drop = false;
        try {
          drop = await confirm(L("Die Eingaben in diesem Fenster gehen verloren.", "The entries in this window will be lost."), {
            title: L("Änderungen verwerfen?", "Discard changes?"), okLabel: L("Verwerfen", "Discard"), cancelLabel: L("Weiter bearbeiten", "Keep editing"), danger: true });
        } finally { asking = false; }
        if (drop) finish(null);
      }
      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        const b = (ev.submitter && btns.find((x) => x.el === ev.submitter)) || primary;
        if (b && !b.el.disabled) press(b);
      });
      btns.forEach((b) => {
        if (b.def.primary) return;                          // läuft über das Formular (Enter und Klick gleich)
        b.el.addEventListener("click", () => (b.def.cancel ? finish(b.def.value === undefined ? null : b.def.value) : press(b)));
      });
      // the browser words its own "required" bubble in the browser language; say it in the page language
      const ours = new Set();                              // fields carrying this message (a module's own custom validity is left alone)
      const clearOurs = () => { ours.forEach((t) => { try { t.setCustomValidity(""); } catch (e) { /* weg */ } }); ours.clear(); };
      d.addEventListener("invalid", (ev) => {
        const t = ev.target;
        if (t && t.validity && t.validity.valueMissing && !t.validity.customError) { t.setCustomValidity(L("Bitte dieses Feld ausfüllen.", "Please fill out this field.")); ours.add(t); }
      }, true);
      d.addEventListener("input", clearOurs, true);
      d.addEventListener("change", clearOurs, true);
      d.addEventListener("cancel", (ev) => { ev.preventDefault(); requestClose(); });
      d.addEventListener("close", () => finish(null));      // Rückfall, falls der Browser Esc ohne cancel-Ereignis schliesst
      let downOnBackdrop = false;
      d.addEventListener("mousedown", (ev) => { downOnBackdrop = ev.target === d; });
      d.addEventListener("click", (ev) => { if (ev.target === d && downOnBackdrop) requestClose(); });
      d.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey) && primary && !primary.el.disabled) { ev.preventDefault(); press(primary); return; }
        if (ev.key !== "Tab") return;
        const f = Array.from(d.querySelectorAll(FOCUSABLE)).filter(visible);
        if (!f.length) return;
        const first = f[0], last = f[f.length - 1], a = document.activeElement;
        if (ev.shiftKey && (a === first || !d.contains(a))) { ev.preventDefault(); last.focus(); }
        else if (!ev.shiftKey && (a === last || !d.contains(a))) { ev.preventDefault(); first.focus(); }
      });
      document.body.appendChild(d);
      if (g.LabRef && g.LabRef.wire && body.querySelector("[data-labref]")) g.LabRef.wire(body);
      if (o.onOpen) { try { o.onOpen(body, ctl); } catch (e) { console.warn(e); } }
      d.showModal();
      form.addEventListener("input", () => { changed = true; });
      form.addEventListener("change", () => { changed = true; });
      let f = null;
      if (o.autofocus) f = body.querySelector(o.autofocus);
      if (!f) f = Array.from(body.querySelectorAll("input:not([type=hidden]):not([type=checkbox]):not([type=radio]),select,textarea")).find((x) => !x.disabled && visible(x));
      if (!f && o.focusCancel) f = (btns.find((b) => b.def.cancel) || {}).el;
      if (!f && primary) f = primary.el;
      if (f && f.focus) f.focus();
      if (o.onShown) { try { o.onShown(body, ctl); } catch (e) { console.warn(e); } }
    });
  }

  function confirm(message, o) {
    o = o || {};
    return open({
      title: o.title === undefined ? L("Bitte bestätigen", "Please confirm") : o.title,
      body: `<p class="lab-dlg-msg">${o.html ? message : esc(message)}</p>`,
      ok: o.okLabel || (o.danger ? L("Löschen", "Delete") : L("OK", "OK")), cancel: o.cancelLabel, danger: !!o.danger,
      dirty: false, focusCancel: !!o.danger, wide: !!o.wide,
      onShown: o.danger ? (b) => { const x = b.closest("dialog").querySelector("[data-cancel]"); if (x) x.focus(); } : null,
    }).then((v) => v === true);
  }

  function alertBox(message, o) {
    o = o || {};
    return open({ title: o.title === undefined ? "" : o.title, label: L("Hinweis", "Notice"), body: `<p class="lab-dlg-msg">${o.html ? message : esc(message)}</p>`,
      ok: o.okLabel || L("OK", "OK"), cancel: null, dirty: false }).then(() => undefined);
  }

  function prompt(title, label, value, o) {
    o = o || {};
    const field = o.multiline
      ? `<textarea name="v" rows="${o.rows || 5}" spellcheck="false" placeholder="${esc(o.placeholder || "")}">${esc(value ?? "")}</textarea>`
      : `<input type="text" name="v" value="${esc(value ?? "")}" autocomplete="off" spellcheck="false" placeholder="${esc(o.placeholder || "")}"${o.maxlength ? ` maxlength="${+o.maxlength}"` : ""}>`;
    return open({
      title, wide: !!o.wide, dirty: false, ok: o.okLabel, cancel: o.cancelLabel,
      body: `<label class="lab-dlg-f"><span>${esc(label || "")}</span>${field}</label>${o.hint ? `<p class="lab-dlg-hint">${esc(o.hint)}</p>` : ""}`,
      onOpen: (b) => {
        if (!o.selectBase) return;
        const inp = b.querySelector("[name=v]");
        setTimeout(() => { const i = String(inp.value).lastIndexOf("."); try { inp.setSelectionRange(0, i > 0 ? i : inp.value.length); } catch (e) { /* kein Textfeld */ } }, 0);
      },
      check: async (b) => {
        let v = b.querySelector("[name=v]").value;
        if (o.trim !== false) v = v.trim();
        if (!v && !o.allowEmpty) return { error: L("Bitte etwas eingeben.", "Please enter a value."), field: "v" };
        const msg = o.validate ? await o.validate(v) : "";
        return msg ? { error: msg, field: "v" } : { v };
      },
    }).then((r) => (r ? r.v : null));
  }

  function form(head, fields, o) {
    o = o || {};
    const lists = [];
    const rows = (fields || []).map((f, i) => {
      const lid = f.list && f.list.length ? `lab-dl-${uid}-${i}` : "";
      if (lid) lists.push(`<datalist id="${lid}">${f.list.map((x) => `<option value="${esc(x)}">`).join("")}</datalist>`);
      return `<label class="lab-dlg-f"><span>${esc(f.label || "")}${f.req ? " *" : ""}</span><input type="${esc(f.type || "text")}" name="f${i}" value="${esc(f.value ?? "")}"` +
        `${f.req ? " required" : ""}${lid ? ` list="${lid}"` : ""} autocomplete="off" placeholder="${esc(f.placeholder || "")}"></label>${f.hint ? `<p class="lab-dlg-hint">${esc(f.hint)}</p>` : ""}`;
    });
    return open({
      title: head, wide: !!o.wide, ok: o.okLabel, cancel: o.cancelLabel, body: rows.join("") + lists.join(""), dirty: o.dirty,
      check: async (b) => {
        const vals = (fields || []).map((_, i) => b.querySelector(`[name=f${i}]`).value.trim());
        if (o.check) {
          const r = await o.check(vals, b);
          if (r && r.error) return typeof r.field === "number" ? { ...r, field: `f${r.field}` } : r;   // a field may be named by its index
        }
        return { vals };
      },
    }).then((r) => (r ? r.vals : null));
  }

  g.LabDialog = { open, confirm, prompt, form, alert: alertBox, isOpen: () => !!document.querySelector("dialog[open]") };
})(window);
