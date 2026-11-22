/* Reiter, Menüleiste und Tastenkürzel der Modulseiten (LabTabs, LabMenu, LabKeys). Braucht labcore.js und labui.js.
 * Ersetzt switchTab/renderTabs/openTabMenu/tabShown (5 Module), buildMenus/openMenu/closeMenus (4 Module) und die
 * einzelnen keydown-Blöcke.
 *
 *   const T = LabTabs.create(nav, {tabs, main, visible, active, onSwitch, more})
 *       nav      Element der Reiter; vorhandene <button data-tab="id"> werden übernommen (sonst aus tabs erzeugt)
 *       tabs     [{id, label: () => text, hint: () => text}]   für das Menü „Mehr“ (ohne Angabe: Text des Knopfes)
 *       main     ids, die immer sichtbar sind; der Rest steht unter „Mehr“ (ohne Angabe: alle sichtbar)
 *       visible  (id) => true: weiterer Reiter vorübergehend sichtbar (z. B. „Spektren“ erst bei mehr als einem Spektrum)
 *       more     Knopf „Mehr“ (Element oder Selektor; Standard #tabMore oder .more, sonst neu)
 *       selClass Klasse des gewählten Reiters (Standard "sel"; zusätzlich aria-selected)
 *     → {set(id, {silent}), get(), render(), ids, more}   role=tablist/tab, aria-selected, Pfeiltasten, Pos1/Ende
 *
 *   const M = LabMenu.bar(nav, defs, {label})
 *       defs  [{label: () => text | "Text", items: [ {label | key, hotkey: "Strg+O", enabled, check, act, danger} | "-" ] | () => [...]}]
 *       → {close(), rebuild()}   Leiste wird bei Sprachwechsel neu aufgebaut; Pfeiltasten, Esc, Klick daneben schliesst
 *
 *   const off = LabKeys.bind({"mod+o": fn, "mod+z": fn, "mod+shift+z": fn, "mod+y": fn, "f3": fn, "0": fn, "escape": fn}, {guard})
 *       Tasten in Eingabefeldern und bei offenem Dialog werden übersprungen (mod+z/y/a/c/v/x dort ohnehin Sache des Feldes);
 *       Eintrag als {run, inputs: true, dialog: true, prevent: false} überschreibt das je Taste.
 */
(function (g) {
  "use strict";
  const C = g.LabCore;
  if (!C) { console.warn("labtabs.js braucht labcore.js (vorher einbinden)."); return; }
  const { esc, L } = C;
  const text = (x) => (typeof x === "function" ? x() : x == null ? "" : String(x));

  const CSS = `
[role=tablist]{display:flex;flex-wrap:wrap;gap:2px}
[role=tablist]>[role=tab]{font:inherit;border:0;border-bottom:2px solid transparent;border-radius:0;background:transparent;color:var(--muted,#667);padding:6px 8px;cursor:pointer}
[role=tablist]>[role=tab][aria-selected=true]{color:var(--ink,inherit);border-bottom-color:var(--accent,#2a6fdb);font-weight:600}
[role=tablist]>[hidden]{display:none}
.lab-tabmenu{display:flex;flex-direction:column;gap:2px;min-width:200px}
.lab-tabmenu button{display:block;width:100%;text-align:left;border:0;background:transparent;color:inherit;font:inherit;padding:5px 8px;border-radius:6px;cursor:pointer}
.lab-tabmenu button:hover,.lab-tabmenu button:focus-visible{background:var(--soft,#eee)}
.lab-tabmenu small{display:block;opacity:.7}
[role=menubar]{display:flex;gap:2px;align-items:center}
[role=menubar] .m{position:relative}
[role=menubar] .dd{position:absolute;top:100%;left:0;z-index:70;min-width:240px;background:var(--panel,#fff);color:var(--ink,inherit);border:1px solid var(--line,#ccc);border-radius:8px;
  box-shadow:0 8px 24px rgba(0,0,0,.18);padding:4px}
[role=menubar] .dd button{display:flex;width:100%;justify-content:space-between;gap:18px;border:0;background:transparent;color:inherit;font:inherit;text-align:left;padding:5px 10px;border-radius:5px;cursor:pointer}
[role=menubar] .dd button:hover:not(:disabled),[role=menubar] .dd button:focus-visible{background:var(--accent-soft,#e3edfc)}
[role=menubar] .dd button:disabled{opacity:.45;cursor:default}
[role=menubar] .dd button .k{color:var(--muted,#667);font-size:12px}
[role=menubar] .dd button[aria-checked=true]::before{content:"✓";margin-right:-12px;color:var(--accent,#2a6fdb)}
[role=menubar] .dd button.danger{color:var(--err-ink,#b42318)}
[role=menubar] .dd hr{border:0;border-top:1px solid var(--line,#ccc);margin:4px 6px}`;

  // ------------------------------------------------------------------ Reiter
  function create(nav, o) {
    o = o || {};
    C.layerCss("lab-tabs-css", CSS);
    const selClass = o.selClass || "sel";
    const defs = o.tabs || [];
    nav.setAttribute("role", "tablist");
    // vorhandene Knöpfe übernehmen, fehlende aus defs erzeugen
    for (const d of defs) {
      if (nav.querySelector(`[data-tab="${d.id}"]`)) continue;
      const b = document.createElement("button");
      b.type = "button"; b.dataset.tab = d.id; b.textContent = text(d.label);
      nav.insertBefore(b, nav.querySelector("[data-lab-more]") || null);
    }
    let more = typeof o.more === "string" ? document.querySelector(o.more) : o.more || nav.querySelector("#tabMore, .more, [data-lab-more]");
    if (!more) {
      more = document.createElement("button");
      more.type = "button"; more.className = "more"; more.textContent = "…";
      nav.appendChild(more);
    }
    more.dataset.labMore = "1";
    more.setAttribute("aria-haspopup", "menu");
    more.setAttribute("aria-expanded", "false");
    more.title = more.title || L("Weitere Reiter", "More tabs");
    const tabBtns = () => Array.from(nav.querySelectorAll("button[data-tab]"));
    const ids = () => tabBtns().map((b) => b.dataset.tab);
    let active = o.active || (tabBtns().find((b) => b.classList.contains(selClass)) || {}).dataset?.tab || ids()[0];
    const shown = (id) => !o.main || o.main.includes(id) || id === active || !!(o.visible && o.visible(id));

    function render() {
      for (const b of tabBtns()) {
        const id = b.dataset.tab, sel = id === active;
        b.setAttribute("role", "tab");
        b.setAttribute("aria-selected", String(sel));
        b.tabIndex = sel ? 0 : -1;
        b.classList.toggle(selClass, sel);
        b.hidden = !shown(id);
      }
      more.hidden = ids().every(shown);
    }
    function set(id, opt) {
      if (!ids().includes(id)) return false;
      const changed = id !== active;
      active = id;
      render();
      if (!(opt && opt.silent) && o.onSwitch) o.onSwitch(id, changed);
      return true;
    }
    nav.addEventListener("click", (e) => { const b = e.target.closest("button[data-tab]"); if (b && nav.contains(b)) set(b.dataset.tab); });
    nav.addEventListener("keydown", (e) => {
      const b = e.target.closest && e.target.closest("button[data-tab]");
      if (!b || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      const vis = tabBtns().filter((x) => !x.hidden), i = vis.indexOf(b);
      if (i < 0) return;
      const n = e.key === "Home" ? vis[0] : e.key === "End" ? vis[vis.length - 1] : vis[(i + (e.key === "ArrowRight" ? 1 : -1) + vis.length) % vis.length];
      e.preventDefault();
      set(n.dataset.tab);
      const again = tabBtns().find((x) => x.dataset.tab === n.dataset.tab);
      if (again) again.focus();
    });
    function openMore() {
      if (!g.LabUI) return;
      const rest = ids().filter((id) => !shown(id));
      const info = (id) => defs.find((d) => d.id === id) || {};
      const label = (id) => text(info(id).label) || (nav.querySelector(`[data-tab="${id}"]`) || {}).textContent || id;
      const html = `<div class="lab-tabmenu" role="menu">${rest.map((id) => `<button type="button" role="menuitem" data-go="${esc(id)}"><b>${esc(label(id))}</b>${text(info(id).hint) ? `<small>${esc(text(info(id).hint))}</small>` : ""}</button>`).join("")}</div>`;
      more.setAttribute("aria-expanded", "true");
      const p = g.LabUI.popover(more, html, { focus: true, onClose: () => { more.setAttribute("aria-expanded", "false"); } });
      p.addEventListener("click", (e) => { const b = e.target.closest("[data-go]"); if (b) { g.LabUI.closePop(); set(b.dataset.go); const t = nav.querySelector(`[data-tab="${b.dataset.go}"]`); if (t) t.focus(); } });
      p.addEventListener("keydown", (e) => {
        if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
        const items = Array.from(p.querySelectorAll("button")), i = items.indexOf(document.activeElement);
        e.preventDefault();
        items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
      });
    }
    more.addEventListener("click", (e) => { e.stopPropagation(); if (more.getAttribute("aria-expanded") === "true") g.LabUI.closePop(); else openMore(); });
    if (g.LabUI && g.LabUI.onLang) g.LabUI.onLang(() => { more.title = L("Weitere Reiter", "More tabs"); });
    render();
    return { set, get: () => active, render, refresh: render, ids, more };
  }

  // ------------------------------------------------------------------ Menüleiste
  function bar(nav, defs, o) {
    o = o || {};
    C.layerCss("lab-tabs-css", CSS);
    nav.setAttribute("role", "menubar");
    if (o.label) nav.setAttribute("aria-label", text(o.label));
    let openIdx = -1, bound = false;
    const tops = () => Array.from(nav.querySelectorAll(":scope > .m > button"));
    const labelOf = (it) => (it.key && g.LabUI ? g.LabUI.t(it.key) : text(it.label));
    const itemsOf = (m) => (typeof m.items === "function" ? m.items() : m.items) || [];

    function close(focusTop) {
      const was = openIdx;
      nav.querySelectorAll(".dd").forEach((d) => d.remove());
      tops().forEach((b) => { b.classList.remove("open"); b.setAttribute("aria-expanded", "false"); });
      openIdx = -1;
      if (focusTop && was >= 0 && tops()[was]) tops()[was].focus();
    }
    function enabledBtns(dd) { return Array.from(dd.querySelectorAll("button:not(:disabled)")); }
    function openMenu(mi, focusFirst) {
      close();
      const w = nav.querySelectorAll(":scope > .m")[mi], b = tops()[mi];
      if (!w || !b) return;
      openIdx = mi;
      b.classList.add("open");
      b.setAttribute("aria-expanded", "true");
      const dd = document.createElement("div");
      dd.className = "dd";
      dd.setAttribute("role", "menu");
      for (const it of itemsOf(defs[mi])) {
        if (it === "-") { dd.appendChild(document.createElement("hr")); continue; }
        const x = document.createElement("button");
        x.type = "button";
        const checked = it.check ? !!(typeof it.check === "function" ? it.check() : it.check) : null;
        x.setAttribute("role", checked === null ? "menuitem" : "menuitemcheckbox");
        if (checked !== null) x.setAttribute("aria-checked", String(checked));
        x.disabled = it.enabled !== undefined && !(typeof it.enabled === "function" ? it.enabled() : it.enabled);
        if (it.danger) x.className = "danger";
        x.innerHTML = `<span>${esc(labelOf(it))}</span>${it.hotkey ? `<span class="k">${esc(it.hotkey)}</span>` : ""}`;
        x.addEventListener("click", async (e) => {
          e.stopPropagation();
          close(true);
          try { if (it.act) await it.act(); } catch (err) { C.toast((err && err.message) || String(err), "err"); }
        });
        dd.appendChild(x);
      }
      w.appendChild(dd);
      const r = dd.getBoundingClientRect();
      if (r.right > document.documentElement.clientWidth - 4) { dd.style.left = "auto"; dd.style.right = "0"; }
      if (focusFirst) { const f = enabledBtns(dd)[0]; if (f) f.focus(); }
    }
    function build() {
      close();
      nav.innerHTML = "";
      defs.forEach((m, mi) => {
        const w = document.createElement("div");
        w.className = "m";
        const b = document.createElement("button");
        b.type = "button";
        b.setAttribute("role", "menuitem");
        b.setAttribute("aria-haspopup", "menu");
        b.setAttribute("aria-expanded", "false");
        b.textContent = m.key && g.LabUI ? g.LabUI.t(m.key) : text(m.label);
        b.addEventListener("click", (e) => { e.stopPropagation(); const was = openIdx === mi; close(); if (!was) openMenu(mi); });
        b.addEventListener("mouseenter", () => { if (openIdx >= 0 && openIdx !== mi) openMenu(mi); });
        w.appendChild(b);
        nav.appendChild(w);
      });
      if (!bound) {
        bound = true;
        document.addEventListener("click", () => close());
        nav.addEventListener("keydown", (e) => {
          const top = e.target.closest && e.target.closest(":scope > .m > button"), item = e.target.closest && e.target.closest(".dd button");
          const ts = tops();
          if (top) {
            const i = ts.indexOf(top);
            if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") { e.preventDefault(); openMenu(i, true); }
            else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
              e.preventDefault();
              const n = (i + (e.key === "ArrowRight" ? 1 : -1) + ts.length) % ts.length;
              if (openIdx >= 0) openMenu(n, true); else ts[n].focus();
            } else if (e.key === "Home") { e.preventDefault(); ts[0].focus(); }
            else if (e.key === "End") { e.preventDefault(); ts[ts.length - 1].focus(); }
            else if (e.key === "Escape") close(true);
          } else if (item) {
            const dd = item.closest(".dd"), list = enabledBtns(dd), i = list.indexOf(item);
            if (e.key === "ArrowDown") { e.preventDefault(); list[(i + 1) % list.length].focus(); }
            else if (e.key === "ArrowUp") { e.preventDefault(); list[(i - 1 + list.length) % list.length].focus(); }
            else if (e.key === "Home") { e.preventDefault(); list[0].focus(); }
            else if (e.key === "End") { e.preventDefault(); list[list.length - 1].focus(); }
            else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); }
            else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
              e.preventDefault();
              const n = (openIdx + (e.key === "ArrowRight" ? 1 : -1) + ts.length) % ts.length;
              openMenu(n, true);
            } else if (e.key === "Tab") close();
          }
        });
        if (g.LabUI && g.LabUI.onLang) g.LabUI.onLang(() => build());
      }
    }
    build();
    return { close, rebuild: build };
  }

  // ------------------------------------------------------------------ Tastenkürzel
  const EDIT_KEYS = new Set(["mod+z", "mod+y", "mod+shift+z", "mod+a", "mod+c", "mod+v", "mod+x"]);
  function norm(mods, key) {
    const k = key === " " ? "space" : key.length === 1 ? key.toLowerCase() : key.toLowerCase();
    const parts = [];
    if (mods.mod) parts.push("mod");
    if (mods.alt) parts.push("alt");
    if (mods.shift && (mods.mod || mods.alt || k.length > 1)) parts.push("shift");
    parts.push(k);
    return parts.join("+");
  }
  function parseSpec(spec) {
    let s = String(spec).toLowerCase();
    const mods = { mod: false, alt: false, shift: false };
    for (;;) {
      const m = /^(mod|ctrl|alt|shift)\+(.+)$/.exec(s);
      if (!m) break;
      mods[m[1] === "ctrl" ? "mod" : m[1]] = true;
      s = m[2];
    }
    return norm(mods, s);
  }
  const fromEvent = (e) => norm({ mod: e.ctrlKey || e.metaKey, alt: e.altKey, shift: e.shiftKey }, e.key || "");
  const inField = (t) => !!(t && t.closest && t.closest("input,textarea,select,[contenteditable=''],[contenteditable='true']"));

  function bind(map, o) {
    o = o || {};
    const table = new Map();
    for (const [spec, v] of Object.entries(map || {})) table.set(parseSpec(spec), typeof v === "function" ? { run: v } : v);
    const target = o.target || document;
    const onKey = (e) => {
      if (e.defaultPrevented || e.isComposing || !e.key) return;
      const c = fromEvent(e), b = table.get(c);
      if (!b) return;
      if (o.guard && o.guard(e) === false) return;
      if (!b.dialog && document.querySelector("dialog[open]")) return;
      if (!b.inputs && inField(e.target) && (!/^mod\+/.test(c) || EDIT_KEYS.has(c))) return;
      if (b.prevent !== false) e.preventDefault();
      try { b.run(e); } catch (err) { console.warn(err); }
    };
    target.addEventListener("keydown", onKey);
    return () => target.removeEventListener("keydown", onKey);
  }

  g.LabTabs = { create };
  g.LabMenu = { bar };
  g.LabKeys = { bind, parse: parseSpec, fromEvent };
})(window);
