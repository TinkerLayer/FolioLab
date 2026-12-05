/* Gemeinsame Grundfunktionen der Modulseiten (LabCore). Ohne Abhängigkeiten, ohne Hub; lädt vor allen anderen lab*.js.
 * Ersetzt die je Modul kopierten Hilfen $ $$ esc api busy toast download csvNum fmt pnum debounce store insertAtCaret.
 *
 *   LabCore.$(sel, root?)  LabCore.$$(sel, root?)       Element bzw. Array
 *   LabCore.esc(s)                                     maskiert & < > " '
 *   LabCore.h(html)                                    erstes Element aus einem HTML-Text
 *   LabCore.lang()  LabCore.L(de, en)                  aktive Sprache ("de" | "en") und Text-Wahl
 *   LabCore.debounce(fn, ms)                           mit .flush() und .cancel()
 *   LabCore.store(prefix)                              {get(k, d), set(k, v), del(k)} im localStorage, Schlüssel = prefix + k
 *   LabCore.api(path, body?, {raw, quiet, signal})     wirft nie; {…, error?, _status}; zählt die Anzeige #busy
 *   LabCore.busy(d)  LabCore.withBusy(fn)
 *   LabCore.toast(msg, kind, {ms, action, folder, html})   kind: "info" | "ok" | "err" (true = "err")
 *   LabCore.num.parse / fmt / csv / nice / niceStep    Zahlen lesen, anzeigen, für CSV, Achsenteilung
 *   LabCore.csv(rows, {sep, dec})  LabCore.csvParse(text, {sep})
 *   LabCore.download(name, data, {type, bom})          bom nur bei CSV/TSV, wenn nicht anders verlangt
 *   LabCore.copy(text, {toast})                        Zwischenablage mit Rückfall und Meldung
 *   LabCore.caret.insert(input, text)
 *   LabCore.layerCss(id, css)                          Stil einmal einfügen, in @layer lab-base (Modulstile gewinnen immer)
 */
(function (g) {
  "use strict";
  const hasDoc = typeof document !== "undefined";

  // ------------------------------------------------------------------ Kleinkram
  const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  function h(html) {
    const t = document.createElement("template");
    t.innerHTML = String(html).trim();
    return t.content.firstElementChild;
  }
  const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
  const stem = (n) => String(n).replace(/\.[^.]+$/, "");

  function lang() {
    if (g.LabUI && g.LabUI.lang) return g.LabUI.lang() === "en" ? "en" : "de";
    try { return JSON.parse(localStorage.getItem("folio.lang")) === "en" ? "en" : "de"; } catch (e) { return "de"; }
  }
  const L = (de, en) => (lang() === "en" ? en : de);

  function debounce(fn, ms) {
    let t = 0, last = null;
    const run = () => { t = 0; const a = last; last = null; return fn.apply(null, a || []); };
    const d = function (...a) { last = a; clearTimeout(t); t = setTimeout(run, ms); };
    d.flush = () => { if (!t) return undefined; clearTimeout(t); return run(); };
    d.cancel = () => { clearTimeout(t); t = 0; last = null; };
    return d;
  }

  function store(prefix) {
    const p = prefix || "";
    return {
      get(k, d) { try { const v = localStorage.getItem(p + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
      set(k, v) { try { localStorage.setItem(p + k, JSON.stringify(v)); return true; } catch (e) { return false; } },
      del(k) { try { localStorage.removeItem(p + k); } catch (e) { /* gesperrt */ } },
    };
  }

  const _css = new Set();
  function layerCss(id, css) {
    if (!hasDoc || _css.has(id) || document.getElementById(id)) return;
    _css.add(id);
    const s = document.createElement("style");
    s.id = id;
    s.textContent = `@layer lab-base{${css}}`;
    document.head.appendChild(s);
  }

  // ------------------------------------------------------------------ Zahlen
  const SUP = { "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹", "-": "⁻", "+": "" };
  const num = {};

  /** Text → Zahl oder null. Nimmt "," oder "." als Dezimaltrenner, − (U+2212), Leerzeichen, ' als Tausendertrenner
   *  und Exponenten (1,5e-3). Nie NaN, keine Reste ("12abc" → null). "1.234" gilt als 1,234 (Dezimalpunkt). */
  num.parse = function (s) {
    if (typeof s === "number") return Number.isFinite(s) ? s : null;
    if (s === null || s === undefined) return null;
    let t = String(s).trim().replace(/[−‒–—]/g, "-").replace(/[\s   ']/g, "").replace(/’/g, "");
    if (!t || t === "-" || t === "+") return null;
    const m = /^([+-]?)([\d.,]*)([eE][+-]?\d+)?$/.exec(t);
    if (!m) return null;
    let body = m[2];
    if (!/\d/.test(body)) return null;
    const lc = body.lastIndexOf(","), lp = body.lastIndexOf(".");
    const nc = (body.match(/,/g) || []).length, np = (body.match(/\./g) || []).length;
    if (nc && np) {                                   // beide: der letzte ist der Dezimaltrenner, der andere trennt Tausender
      const dec = lc > lp ? "," : ".", th = dec === "," ? "." : ",";
      const cut = body.lastIndexOf(dec), ip = body.slice(0, cut), fp = body.slice(cut + 1);
      const ok = (dec === "," ? nc : np) === 1 && /^\d*$/.test(fp) && (th === "." ? /^\d{1,3}(\.\d{3})+$/ : /^\d{1,3}(,\d{3})+$/).test(ip);
      if (!ok) return null;
      body = ip.split(th).join("") + "." + fp;
    } else if (nc) {
      if (nc > 1 && !/^\d{1,3}(,\d{3})+$/.test(m[2])) return null;
      body = nc > 1 ? body.split(",").join("") : body.replace(",", ".");
    } else if (np > 1) {
      if (!/^\d{1,3}(\.\d{3})+$/.test(m[2])) return null;
      body = body.split(".").join("");
    }
    if (!/^(\d+\.?\d*|\.\d+)$/.test(body)) return null;
    const v = Number(m[1] + body + (m[3] || ""));
    return Number.isFinite(v) ? v : null;
  };

  function toExp(v, sig) {                           // Mantisse und Exponent einer Zahl mit sig Stellen
    const s = v.toExponential(Math.max(0, sig - 1));
    const [mant, e] = s.split("e");
    return { mant, exp: parseInt(e, 10) };
  }
  const trimZeros = (s) => (s.indexOf(".") < 0 ? s : s.replace(/0+$/, "").replace(/\.$/, ""));

  /** Zahl → Text. opts: {dec: feste Nachkommastellen, sig: gültige Stellen (Standard 6), trim (Nullen am Ende weg, nur bei sig),
   *  exp: "auto" | "never" | "always", expStyle: "unicode" (1,5·10⁻⁵) | "e" (1,5e-5) | "caret" (1,5·10^-5) | "sup" (HTML),
   *  minus: true für U+2212, lang: "de" | "en", nan: Text für leer/∞ (Standard "–")} */
  num.fmt = function (v, o) {
    o = o || {};
    const lg = o.lang || lang();
    const nan = o.nan !== undefined ? o.nan : "–";
    if (v === null || v === undefined || v === "" || (typeof v === "number" && Number.isNaN(v))) return nan;
    v = Number(v);
    if (Number.isNaN(v)) return nan;
    if (!Number.isFinite(v)) return v > 0 ? "∞" : (o.minus ? "−∞" : "-∞");
    let s;
    const a = Math.abs(v);
    if (o.dec !== undefined && o.dec !== null) {
      s = v.toFixed(clamp(o.dec, 0, 100));
      if (/^-0(\.0*)?$/.test(s)) s = s.slice(1);      // „-0,00“ vermeiden
    } else {
      const sig = clamp(o.sig || 6, 1, 21);
      const mode = o.exp || "auto";
      const big = a !== 0 && (a >= 1e6 || a < 1e-4);
      if (mode === "always" || (mode === "auto" && big)) {
        const { mant, exp } = toExp(v, sig);
        const m = o.trim === false ? mant : trimZeros(mant);
        const style = o.expStyle || "unicode";
        if (style === "e") s = `${m}e${exp}`;
        else if (style === "caret") s = `${m}·10^${exp}`;
        else if (style === "sup") s = `${m}·10<sup>${exp}</sup>`;
        else s = `${m}·10${String(exp).split("").map((c) => SUP[c] ?? c).join("")}`;
      } else {
        s = v.toPrecision(sig);
        if (/e/i.test(s)) s = String(Number(s));      // toPrecision wechselt bei grossen Exponenten selbst
        if (o.trim !== false) s = trimZeros(s);
        if (/^-0$/.test(s)) s = "0";
      }
    }
    if (lg !== "en") s = s.replace(".", ",");
    if (o.minus) s = s.replace(/-/g, "−");
    return s;
  };

  /** Zahl für CSV: ohne Rundung auf Anzeigestellen (7 gültige), Dezimalzeichen dec (Standard ","); null/NaN → "" */
  num.csv = function (v, dec) {
    if (v === null || v === undefined || v === "" || (typeof v === "number" && !Number.isFinite(v))) return "";
    const s = String(+Number(v).toPrecision(7));
    return (dec === undefined ? "," : dec) === "," ? s.replace(".", ",") : s;
  };

  /** Schrittweite 1, 2 oder 5 mal 10^k, die für n Teilungen auf der Spanne passt */
  num.niceStep = function (span, n) {
    if (!(span > 0) || !Number.isFinite(span)) return 0;
    const s0 = span / Math.max(1, n || 6), mag = 10 ** Math.floor(Math.log10(s0)), f = s0 / mag;
    return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * mag;
  };
  /** Teilstriche zwischen a und b (einschliesslich der Ränder, wenn sie auf ein Vielfaches fallen); höchstens ~n+2 Werte */
  num.nice = function (a, b, n) {
    a = Number(a); b = Number(b);
    if (!Number.isFinite(a) || !Number.isFinite(b)) return [];
    if (a > b) { const t = a; a = b; b = t; }
    const st = num.niceStep(b - a, n);
    if (!st) return [a];
    const out = [];
    for (let k = Math.ceil(a / st - 1e-9); k * st <= b + st * 1e-9; k++) out.push(+(k * st).toPrecision(12) || 0);
    return out;
  };
  /** Nachkommastellen, die zu einer Schrittweite passen (für Achsenbeschriftung mit gleich vielen Stellen) */
  num.stepDecimals = function (step) {
    if (!(step > 0)) return 0;
    return clamp(-Math.floor(Math.log10(step) + 1e-9), 0, 12) || 0;
  };
  // ------------------------------------------------------------------ CSV
  /** rows: Array von Arrays (Zahlen werden mit dec formatiert, null → leer). Zeilenende CRLF wie Excel. */
  function csv(rows, o) {
    o = o || {};
    const sep = o.sep || ";", dec = o.dec === undefined ? "," : o.dec;
    const cell = (v) => {
      if (v === null || v === undefined) return "";
      let s = typeof v === "number" ? num.csv(v, dec) : String(v);
      if (o.safe && typeof v === "string" && /^[=+@\t\r]/.test(s)) s = "'" + s;   // Tabellenkalkulation führt sonst Formeln aus
      return s.includes(sep) || /["\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    return rows.map((r) => r.map(cell).join(sep)).join("\r\n") + (rows.length ? "\r\n" : "");
  }
  /** CSV-Text → Array von Arrays (Zeichenketten). sep wird erkannt (; , Tab), wenn nicht angegeben. */
  function csvParse(text, o) {
    text = String(text ?? "").replace(/^﻿/, "");
    let sep = o && o.sep;
    if (!sep) {
      const first = text.split(/\r?\n/, 1)[0] || "";
      const n = (c) => first.split(c).length - 1;
      sep = n("\t") >= n(";") && n("\t") >= n(",") && n("\t") > 0 ? "\t" : n(";") >= n(",") && n(";") > 0 ? ";" : ",";
    }
    const rows = [];
    let row = [], cell = "", q = false, any = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c;
      } else if (c === '"' && cell === "") { q = true; any = true; }
      else if (c === sep) { row.push(cell); cell = ""; any = true; }
      else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i++;
        row.push(cell); cell = "";
        if (any || row.length > 1 || row[0] !== "") rows.push(row);
        row = []; any = false;
      } else { cell += c; any = true; }
    }
    if (cell !== "" || row.length || any) { row.push(cell); rows.push(row); }
    return rows;
  }

  // ------------------------------------------------------------------ Server
  let busyN = 0;
  const busyEl = () => (hasDoc ? document.getElementById("busy") : null);
  function busy(d) {
    busyN = Math.max(0, busyN + d);
    const el = busyEl();
    if (el) el.hidden = busyN <= 0;
  }
  async function withBusy(fn) { busy(1); try { return await fn(); } finally { busy(-1); } }

  /** GET ohne body, sonst POST (JSON; mit raw: Bytes als octet-stream). Liefert immer ein Objekt; bei Fehlern {error, _status}. */
  async function api(path, body, o) {
    if (o === true) o = { raw: true };                // alte Aufrufe: api(path, body, raw)
    o = o || {};
    const opt = { method: body === undefined ? "GET" : "POST" };
    if (body !== undefined) {
      opt.body = o.raw ? body : JSON.stringify(body);
      opt.headers = { "Content-Type": o.raw ? "application/octet-stream" : "application/json" };
    }
    if (o.signal) opt.signal = o.signal;
    if (!o.quiet) busy(1);
    try {
      let r = await fetch(path, opt);
      let j = await r.json().catch(() => null);
      // Der Modulserver wurde neu gestartet (Absturz, Codeänderung) und hat seine geladenen Dateien verloren: die der
      // Umgebung neu laden lassen und die Anfrage einmal wiederholen, statt bis zum Neuladen der Seite Fehler zu zeigen.
      if (r.status === 404 && j && /(nicht geladen|not loaded)$/.test(String(j.error || "")) && !/^(\.\/)?api\/env\//.test(path) && !o.noReload && typeof body !== "undefined") {
        const re = await fetch("api/env/open", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).then((x) => x.json()).catch(() => null);
        if (re && !re.error) { r = await fetch(path, opt); j = await r.json().catch(() => null); }
      }
      if (j === null || typeof j !== "object") j = { error: j === null ? L("Antwort nicht lesbar", "Response not readable") : String(j) };
      if (!r.ok && !Array.isArray(j) && !j.error) j.error = "HTTP " + r.status;
      j._status = r.status;
      return j;
    } catch (e) {
      if (e && e.name === "AbortError") return { error: "abort", aborted: true, _status: 0 };
      return { error: L("Keine Verbindung zum Modul", "No connection to the module") + " (" + (e && e.message) + ")", _status: 0 };
    } finally {
      if (!o.quiet) busy(-1);
    }
  }

  // ------------------------------------------------------------------ Meldungen
  const TOAST_CSS = `
#toasts.lab-toasts{position:fixed;right:14px;bottom:34px;display:flex;flex-direction:column;gap:8px;z-index:9500;max-width:min(460px,calc(100vw - 28px))}
.lab-toast{padding:9px 12px;border-radius:8px;background:var(--ok-bg,#e3f4e6);color:var(--ok-ink,#1d6b2c);border:1px solid var(--line,#ccc);
  box-shadow:0 6px 18px rgba(0,0,0,.15);font-size:12.5px;white-space:pre-line;display:flex;gap:10px;align-items:baseline}
.lab-toast.err{background:var(--err-bg,#fde4e4);color:var(--err-ink,#9b1c1c)}
.lab-toast.info{background:var(--panel,#fff);color:var(--ink,inherit)}
.lab-toast a,.lab-toast button{color:inherit;font-weight:600;cursor:pointer}
.lab-toast button{font:inherit;font-weight:600;border:1px solid currentColor;background:transparent;border-radius:6px;padding:0 8px}
.lab-toast .x{margin-left:auto;border:0;padding:0 4px;opacity:.7}`;
  function toastHost() {
    let host = document.getElementById("toasts");
    if (!host) {
      host = document.createElement("div");
      host.id = "toasts";
      document.body.appendChild(host);
    }
    host.classList.add("lab-toasts");
    host.setAttribute("aria-live", "polite");
    return host;
  }
  /** Meldung unten rechts. Nur Text (textContent); {html: true} auf eigene Verantwortung.
   *  opts: {ms, action: {label, onClick}, folder: Pfad → Link "Ordner öffnen" über api/open, html} */
  function toast(msg, kind, opts) {
    if (!hasDoc) return null;
    if (kind && typeof kind === "object") { opts = kind; kind = undefined; }
    kind = kind === true ? "err" : kind === false || !kind ? "info" : kind;
    opts = opts || {};
    layerCss("lab-core-css", TOAST_CSS);
    const host = toastHost();
    const t = document.createElement("div");
    t.className = "toast lab-toast " + (kind === "err" ? "err" : kind === "ok" ? "ok" : "info");
    t.setAttribute("role", kind === "err" ? "alert" : "status");
    const text = document.createElement("span");
    if (opts.html) text.innerHTML = String(msg); else text.textContent = String(msg ?? "");
    t.appendChild(text);
    const kill = () => { clearTimeout(timer); t.remove(); };
    if (opts.folder) {
      const a = document.createElement("a");
      a.href = "#"; a.textContent = L("Ordner öffnen", "Open folder");
      a.addEventListener("click", (e) => { e.preventDefault(); api("api/open", { folder: opts.folder }); });
      t.appendChild(a);
    }
    if (opts.action && opts.action.label) {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = opts.action.label;
      b.addEventListener("click", () => { kill(); try { opts.action.onClick && opts.action.onClick(); } catch (e) { console.warn(e); } });
      t.appendChild(b);
    }
    if (kind === "err") {                             // Fehler bleiben, bis man sie schliesst oder 9 s vergangen sind
      const x = document.createElement("button");
      x.type = "button"; x.className = "x"; x.textContent = "×"; x.setAttribute("aria-label", L("Schliessen", "Close"));
      x.addEventListener("click", kill);
      t.appendChild(x);
    }
    host.appendChild(t);
    const timer = setTimeout(kill, opts.ms || (kind === "err" ? 9000 : 6000));
    return t;
  }

  // ------------------------------------------------------------------ Dateien, Zwischenablage, Eingabefelder
  /** Datei speichern. data: String, Blob oder ArrayBuffer. BOM (für deutsches Excel) nur bei CSV/TSV, ausser bom: true/false. */
  function download(name, data, o) {
    o = o || {};
    const isTable = /\.(csv|tsv)$/i.test(name) || /^text\/(csv|tab-separated)/.test(o.type || "");
    const type = o.type || (/\.csv$/i.test(name) ? "text/csv;charset=utf-8" : /\.json$/i.test(name) ? "application/json" : /\.svg$/i.test(name) ? "image/svg+xml" : /\.tsv$/i.test(name) ? "text/tab-separated-values;charset=utf-8" : "application/octet-stream");
    let blob;
    if (typeof Blob !== "undefined" && data instanceof Blob) blob = data;
    else if (typeof data === "string") blob = new Blob([(o.bom === undefined ? isTable : o.bom) ? "﻿" + data : data], { type });
    else blob = new Blob([data], { type });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  async function copy(text, o) {
    o = o || {};
    let ok = false;
    try { if (navigator.clipboard && navigator.clipboard.writeText) { await navigator.clipboard.writeText(text); ok = true; } } catch (e) { ok = false; }
    if (!ok) {                                        // http oder alte Webansicht: verdeckte Textfläche
      try {
        const ta = document.createElement("textarea");
        ta.value = text; ta.setAttribute("readonly", ""); ta.style.cssText = "position:fixed;left:-9999px;top:0";
        document.body.appendChild(ta); ta.select();
        ok = document.execCommand("copy");
        ta.remove();
      } catch (e) { ok = false; }
    }
    if (o.toast !== false) toast(ok ? (o.okText || L("In die Zwischenablage kopiert.", "Copied to the clipboard.")) : L("Kopieren nicht möglich; bitte von Hand markieren.", "Copy not possible; please select by hand."), ok ? "ok" : "err");
    return ok;
  }

  const caret = {
    /** Text an der Einfügemarke (oder statt der Auswahl) einsetzen; die Marke steht danach hinter dem Text */
    insert(el, text) {
      const a = el.selectionStart ?? el.value.length, b = el.selectionEnd ?? a;
      el.value = el.value.slice(0, a) + text + el.value.slice(b);
      const p = a + text.length;
      try { el.setSelectionRange(p, p); } catch (e) { /* Typ ohne Auswahl */ }
      el.focus();
      el.dispatchEvent(new Event("input", { bubbles: true }));
      return p;
    },
  };

  /** Library sync note, pure part (used by LabUI.syncNote and the Bibliothek list). `src` is a module's /api/meta (reads
   *  `library_sync`, then the older flat texts `library_error` and `sync_error`) or a sync_status dict itself ({items, de, en}).
   *  `scope` "here" (a module page) or "modules" (the Bibliothek). Returns null when nothing is wrong, else
   *  {n, items:[{name,de,en}], flat:{de,en}, head:{de,en}, body:{de,en}}. */
  function syncModel(src, scope) {
    const m = src || {};
    const old = m.library_error || m.sync_error;
    // A module's /api/meta has library_sync (null when fine) and its loaded files in `items`: never read those as the
    // sync report. Only a bare sync_status dict (no library_sync key) is taken as it is.
    const bare = !("library_sync" in m) && Array.isArray(m.items) ? m : null;
    const s = m.library_sync || bare || (old ? { items: [], de: String(old), en: String(old) } : null);
    if (!s) return null;
    const items = (Array.isArray(s.items) ? s.items : []).map((i) => ({ name: String((i && i.name) || ""), de: String((i && i.de) ?? ""), en: String((i && (i.en ?? i.de)) ?? "") }));
    const flat = { de: String(s.de ?? ""), en: String(s.en ?? s.de ?? "") };
    const n = items.length, one = n === 1, where = scope === "modules";
    if (!n && !flat.de && !flat.en) return null;
    const head = n
      ? { de: `${n} ${one ? "Eintrag wird" : "Einträge werden"} ${where ? "in den Modulen" : "hier"} nicht verwendet`,
          en: `${n} ${one ? "entry is" : "entries are"} not used ${where ? "in the modules" : "here"}` }
      : { de: "Bibliothek nicht vollständig geladen", en: "Library not fully loaded" };
    const body = n
      ? { de: "Die Bibliothek ist lesbar, aber diese eigenen Einheiten oder Konstanten konnten nicht geladen werden. Bitte den Eintrag korrigieren.",
          en: "The library is readable, but these own units or constants could not be loaded. Please correct the entry." }
      : { de: "", en: "" };
    return { n, items, flat, head, body };
  }

  g.LabCore = { $, $$, esc, h, clamp, stem, lang, L, debounce, store, layerCss, num, csv, csvParse, api, busy, withBusy, toast, download, copy, caret, syncModel };
})(typeof window !== "undefined" ? window : globalThis);
