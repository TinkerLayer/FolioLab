/* Folio Lab SDK for analysis-module pages.
 *
 * A module page served by the hub under /m/<id>/ loads this with <script src="/lab/sdk.js">. It gives:
 *
 *   Lab.sendToReport({
 *     module: "zugversuch",                       // module id
 *     title: "Tensile test sample A",             // default result title: a text, {de, en}, or a function of the language ("de"/"en")
 *     scopes:  [{id, label, title?}],             // optional: what to send (e.g. this sample / all samples); `title` (same forms as above)
 *                                                 // is the result title that goes with this scope. The title field follows the scope
 *                                                 // and the language chosen in the dialog until the user types in it
 *     include: [{id, label}],                     // optional: content switches passed to build()
 *     note:    "text" | ["text", ...],            // optional: what is included / not calculated; shown whatever the scope count
 *     build: async ({scope, lang, include, title}) => bundle   // returns a folio-lab-bundle/1 object
 *   })
 *
 * The dialog picks (or creates) a report project, calls build() and stores the bundle in that project.
 * "Customise graphs" (beside the page's #labBtn and in this dialog) opens every figure of build() in the report editor's
 * window; the choices are kept per measurement and go with the figures when they are sent. No extra code in the module.
 * "Values" (in the same places) lists every value of build() by group, with its equation, and sends the ticked ones to a
 * report. A result already there with the same numbers is reused, so sending values does not grow the library.
 *
 *   Lab.figureView({ host, report, figure, state, scope })   // show a customised figure in the module's own plot
 *     host:   the element around the plot (selector or element)
 *     report: the page's function that calls Lab.sendToReport
 *     figure: () => id of the report figure this plot corresponds to now ("" = none)
 *     state:  () => what the figure depends on (JSON); the figure is redrawn when it changes
 *     scope:  () => scope id (optional, default the first scope)
 *   build() receives `view`: spread it into the request, so that only this figure is drawn.
 *   Lab.viewsChanged() after anything the plot depends on has changed. figureView returns an object with remove(),
 *   for a plot that lives in a dialog.
 *
 * Without the hub (module started on its own) this script is simply absent, so check `window.Lab`.
 * Also adds a small "Folio Lab" button to get back to the home page. See docs/MODULES.md.
 */
(function () {
  'use strict';
  if (window.Lab) return;

  const LS_PROJECT = 'folio-lab-last-project';
  const store = {
    get(k, d) {
      try {
        const v = localStorage.getItem(k);
        return v === null ? d : v;
      } catch {
        return d;
      }
    },
    set(k, v) {
      try {
        localStorage.setItem(k, v);
      } catch {
        /* private mode */
      }
    },
  };

  // Interface language: the same key the module pages use (LabUI writes folio.lang as JSON, the hub as a plain string).
  function uiLang() {
    try {
      const raw = localStorage.getItem('folio.lang');
      if (raw !== null) {
        let v = raw;
        try { v = JSON.parse(raw); } catch { /* plain string */ }
        return v === 'en' ? 'en' : 'de';
      }
    } catch {
      /* storage unavailable */
    }
    return String(document.documentElement.lang || '').toLowerCase().startsWith('en') ? 'en' : 'de';
  }
  const TXT = {
    de: {
      back: 'Zurück zu Folio Lab (Analysen und Berichte)', title: 'An den Bericht senden',
      sub: 'Abbildungen, Tabellen, Werte, Daten und Quellen kommen unter <code>lab/</code> in das Berichtsprojekt. Dort mit dem Knopf <b>Lab</b> einfügen.',
      resultTitle: 'Titel des Ergebnisses', what: 'Was soll gesendet werden?', report: 'Bericht', captionLang: 'Sprache von Beschriftungen und Text',
      loading: 'Lädt …', newDe: '+ Neuer Bericht (Deutsch)', newEn: '+ Neuer Bericht (English)', existing: 'Vorhandene Berichte', newName: 'Name des neuen Berichts',
      newDefault: 'Laborbericht', content: 'Inhalt', cancel: 'Abbrechen', send: 'Senden', close: 'Schliessen', open: 'Bericht öffnen',
      loadErr: 'Berichte konnten nicht geladen werden: {e}', exists: 'Ein Ergebnis namens <b>{s}</b> gibt es in diesem Bericht schon.', replace: 'Ersetzen', both: 'Beide behalten',
      preparing: 'Abbildungen, Tabellen und Werte werden vorbereitet …', creating: 'Bericht wird angelegt …', storing: 'Wird im Bericht abgelegt …',
      nothing: 'Das Modul hat nichts geliefert', stored: '<b>Abgelegt als „{t}“</b> in <code>lab/{s}/</code>:', fallbackResult: 'Ergebnis',
      figure: ['Abbildung', 'Abbildungen'], table: ['Tabelle', 'Tabellen'], values: ['Wert', 'Werte'], data: ['Datensatz', 'Datensätze'], citation: ['Quelle', 'Quellen'], text: ['Textblock', 'Textblöcke'],
      figs: 'Grafiken anpassen …', figsHint: 'Inhalt, Einheiten, Legende, Achsen und Ausgleichspunkte jeder Grafik wählen',
      vEdit: 'Anpassen', vEditT: 'Diese Grafik anpassen: Inhalt, Einheiten, Legende, Achsen, Ausgleichspunkte', vLive: 'Interaktiv', vLiveT: 'Zur interaktiven Ansicht des Moduls',
      vCustom: 'Angepasst', vCustomT: 'Zur angepassten Grafik', vReset: 'Zurücksetzen', vResetT: 'Anpassung dieser Grafik verwerfen',
      vZoom: 'Mausrad: zoomen, ziehen: verschieben, Doppelklick: ganze Grafik', vErr: 'Die angepasste Grafik konnte nicht gezeichnet werden: {e}',
      vals: 'Werte …', valsHint: 'Alle Werte dieser Auswertung sehen, mit Gleichung, und einzeln in einen Bericht geben', valTitle: 'Werte',
      valSearch: 'Wert suchen', valNone: 'Noch keine Werte. Sobald etwas ausgewertet ist, stehen sie hier.', valNoHit: 'Nichts passt.', valOther: 'Weitere',
      valEq: 'Gleichung zeigen', valSend: 'In den Bericht', valSendN: '{n} in den Bericht', valLoading: 'Werte werden berechnet …',
      valDone: '<b>{n} im Bericht bereit</b> unter „{t}“. Einfügen im Editor mit <b>Werte</b>, sie bleiben mit der Auswertung verbunden.',
      valDiff: 'Der Bericht enthält <b>{s}</b> schon, mit anderen Zahlen. Ersetzen ändert die Zahlen überall im Bericht.',
      valCopy: '\\labval kopieren', valCopied: 'Kopiert',
    },
    en: {
      back: 'Back to Folio Lab (analyses and reports)', title: 'Send to report',
      sub: 'Figures, tables, values, data and references go into the report project under <code>lab/</code>. Insert them there with the <b>Lab</b> button.',
      resultTitle: 'Result title', what: 'What to send', report: 'Report', captionLang: 'Language of captions and text',
      loading: 'Loading…', newDe: '+ New report (Deutsch)', newEn: '+ New report (English)', existing: 'Existing reports', newName: 'Name of the new report',
      newDefault: 'Lab report', content: 'Content', cancel: 'Cancel', send: 'Send', close: 'Close', open: 'Open report',
      loadErr: 'Could not load reports: {e}', exists: 'A result named <b>{s}</b> already exists in this report.', replace: 'Replace it', both: 'Keep both',
      preparing: 'Preparing figures, tables and values…', creating: 'Creating the report…', storing: 'Storing in the report…',
      nothing: 'The module returned nothing', stored: '<b>Stored as “{t}”</b> in <code>lab/{s}/</code>:', fallbackResult: 'Result',
      figure: ['figure', 'figures'], table: ['table', 'tables'], values: ['value', 'values'], data: ['data set', 'data sets'], citation: ['reference', 'references'], text: ['text block', 'text blocks'],
      figs: 'Customise graphs…', figsHint: 'Choose the content, units, legend, axes and fit points of each graph',
      vEdit: 'Customise', vEditT: 'Customise this graph: content, units, legend, axes, fit points', vLive: 'Interactive', vLiveT: 'Back to the module’s interactive view',
      vCustom: 'Customised', vCustomT: 'To the customised graph', vReset: 'Reset', vResetT: 'Discard the customisation of this graph',
      vZoom: 'Wheel: zoom, drag: move, double click: whole graph', vErr: 'The customised graph could not be drawn: {e}',
      vals: 'Values…', valsHint: 'See every value of this analysis with its equation, and send single values to a report', valTitle: 'Values',
      valSearch: 'Search values', valNone: 'No values yet. They appear here once something is analysed.', valNoHit: 'Nothing matches.', valOther: 'Other',
      valEq: 'Show the equation', valSend: 'Send to report', valSendN: 'Send {n} to report', valLoading: 'Calculating the values…',
      valDone: '<b>{n} ready in the report</b> under “{t}”. Insert them in the editor with <b>Values</b>; they stay linked to the analysis.',
      valDiff: 'The report already holds <b>{s}</b>, with other numbers. Replacing it changes the numbers throughout the report.',
      valCopy: 'Copy \\labval', valCopied: 'Copied',
    },
  };
  const tx = (k, v) => {
    const s = (TXT[uiLang()] || TXT.de)[k] ?? TXT.de[k] ?? k;
    return typeof s === 'string' && v ? s.replace(/\{(\w+)\}/g, (m, n) => (v[n] !== undefined ? v[n] : m)) : s;
  };
  async function hub(method, url, body) {
    const opt = { method, headers: { 'X-Folio': '1', 'X-Folio-Lang': uiLang() } };
    if (body !== undefined) {
      opt.headers['Content-Type'] = 'application/json';
      opt.body = JSON.stringify(body);
    }
    const r = await fetch(url, opt);
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw Object.assign(new Error(j.error || `HTTP ${r.status}`), { status: r.status, data: j });
    return j;
  }

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

  const CSS = `
  :host { all: initial; }
  * { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  [hidden] { display: none !important; }
  .back { position: fixed; left: 12px; bottom: 12px; z-index: 2147483000; display: flex; align-items: center; gap: 6px;
    padding: 6px 12px 6px 10px; border-radius: 999px; background: #1f2937; color: #fff; font-size: 12.5px; font-weight: 600;
    text-decoration: none; box-shadow: 0 4px 14px rgba(0,0,0,.25); opacity: .82; transition: opacity .15s; }
  .back:hover { opacity: 1; }
  .back svg { width: 14px; height: 14px; }
  .ov { position: fixed; inset: 0; z-index: 2147483001; background: rgba(15,23,42,.45); display: flex; align-items: center; justify-content: center; padding: 16px; }
  form.dlg { margin: 0; }
  .dlg { --bg: #fff; --fg: #111827; --mut: #6b7280; --bd: #e5e7eb; --acc: #2563eb; --soft: #f3f4f6;
    width: min(560px, 100%); max-height: calc(100vh - 32px); overflow: auto; background: var(--bg); color: var(--fg);
    border-radius: 12px; box-shadow: 0 20px 60px rgba(0,0,0,.3); font-size: 14px; }
  @media (prefers-color-scheme: dark) { .dlg { --bg: #1f2430; --fg: #e5e7eb; --mut: #9ca3af; --bd: #374151; --acc: #60a5fa; --soft: #2a3040; } }
  .hd { padding: 16px 20px 6px; font-size: 16px; font-weight: 650; }
  .sub { padding: 0 20px 10px; color: var(--mut); font-size: 12.5px; }
  .bd { padding: 6px 20px 12px; display: grid; gap: 12px; }
  label.f { display: grid; gap: 4px; font-size: 12.5px; color: var(--mut); font-weight: 600; }
  input[type=text], input[type=search], select { width: 100%; padding: 7px 9px; border: 1px solid var(--bd); border-radius: 7px; background: var(--bg); color: var(--fg); font-size: 14px; }
  fieldset { border: 1px solid var(--bd); border-radius: 8px; padding: 8px 10px 10px; margin: 0; }
  legend { font-size: 12.5px; color: var(--mut); font-weight: 600; padding: 0 4px; }
  .opts { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 12px; }
  .opts.one { grid-template-columns: 1fr; }
  .opts label { display: flex; gap: 7px; align-items: flex-start; font-size: 13px; line-height: 1.3; cursor: pointer; }
  .opts input { margin: 2px 0 0; }
  .row { display: flex; gap: 10px; }
  .row > * { flex: 1; }
  .ft { display: flex; gap: 8px; justify-content: flex-end; padding: 12px 20px 16px; border-top: 1px solid var(--bd); }
  button { padding: 7px 14px; border-radius: 7px; border: 1px solid var(--bd); background: var(--soft); color: var(--fg); font-size: 13.5px; font-weight: 600; cursor: pointer; }
  button.pri { background: var(--acc); border-color: var(--acc); color: #fff; }
  button:disabled { opacity: .55; cursor: default; }
  .note { font-size: 12.5px; color: var(--mut); border-left: 3px solid var(--bd); padding: 2px 0 2px 10px; white-space: pre-line; }
  .note ul { margin: 0; padding-left: 16px; }
  .msg { font-size: 13px; padding: 8px 10px; border-radius: 7px; background: var(--soft); }
  .msg.err { background: #fde8e8; color: #9b1c1c; }
  @media (prefers-color-scheme: dark) { .msg.err { background: #4c1d1d; color: #fecaca; } }
  .ok ul { margin: 6px 0 0; padding-left: 18px; }
  .spin { display: inline-block; width: 12px; height: 12px; border: 2px solid currentColor; border-right-color: transparent; border-radius: 50%; animation: s .7s linear infinite; vertical-align: -2px; margin-right: 6px; }
  @keyframes s { to { transform: rotate(360deg); } }
  .dlg.wide { width: min(640px, 100%); }
  .vl { max-height: min(52vh, 460px); overflow: auto; border: 1px solid var(--bd); border-radius: 8px; }
  .vl:empty { display: none; }
  .vg > summary { position: sticky; top: 0; z-index: 1; padding: 6px 10px; font-size: 12.5px; font-weight: 650; cursor: pointer; background: var(--soft); }
  .vg > summary i { float: right; font-style: normal; font-weight: 500; color: var(--mut); }
  .vr { display: flex; align-items: center; gap: 6px; padding: 1px 8px 1px 10px; border-top: 1px solid var(--bd); }
  .vr label { flex: 1; display: flex; align-items: center; gap: 7px; min-width: 0; padding: 3px 0; font-size: 13px; cursor: pointer; }
  .vr label span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .vr label b { font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .vf { padding: 0 7px; font-size: 13px; font-style: italic; font-family: Georgia, "Times New Roman", serif; }
  .vf.on { background: var(--acc); border-color: var(--acc); color: #fff; }
  .ve { padding: 6px 10px 8px 32px; overflow-x: auto; background: var(--soft); font-size: 15px; }
  .ve math { display: block; margin: 2px 0; }
  .ft.vals { align-items: center; }
  .ft.vals select { flex: 1; min-width: 0; }
  .ft.vals button { white-space: nowrap; }
  @media (max-width: 520px) { .opts { grid-template-columns: 1fr; } .row { flex-direction: column; } .ft.vals { flex-wrap: wrap; } }
  `;

  let root;
  function shadow() {
    if (root) return root;
    const host = document.createElement('div');
    host.id = 'folio-lab-sdk';
    document.body.appendChild(host);
    root = host.attachShadow({ mode: 'open' });
    const st = document.createElement('style');
    st.textContent = CSS;
    root.appendChild(st);
    return root;
  }

  function backButton() {
    if (!location.pathname.startsWith('/m/')) return;
    const a = document.createElement('a');
    a.className = 'back';
    a.href = '/';
    a.title = tx('back');
    a.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>Folio Lab';
    shadow().appendChild(a);
  }

  function countKinds(items) {
    const n = {};
    for (const it of items || []) n[it.kind] = (n[it.kind] || 0) + (it.kind === 'values' ? (it.values || []).length : 1);
    return Object.entries(n).map(([k, c]) => `${c} ${(tx(k) && Array.isArray(tx(k)) ? tx(k) : [k, k])[c === 1 ? 0 : 1]}`);
  }

  /** Optional `note` of sendToReport: a text or a list of texts (what is included, what was not calculated). Shown for any number of scopes. */
  function noteHtml(note) {
    const items = (Array.isArray(note) ? note : [note]).map((s) => String(s == null ? '' : s).trim()).filter(Boolean);
    if (!items.length) return '';
    return `<div class="note" role="note">${items.length === 1 ? esc(items[0]) : `<ul>${items.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>`}</div>`;
  }

  // A default title is a text, {de, en} or a function of the language; it follows the language chosen in the dialog.
  const titleFor = (t, lg) => (typeof t === 'function' ? t(lg) : t && typeof t === 'object' ? t[lg] || t.de || t.en : t) || '';
  const titleOf = (opts, id, lg) => {
    const s = (opts.scopes || []).find((x) => x.id === id);
    return titleFor(s && s.title, lg) || titleFor(opts.title, lg);
  };

  // ---- the graph window of a module: the report editor's window, before the figure is in a report
  const moduleOf = (opts) => (/^\/m\/([a-z0-9-]+)/.exec(location.pathname) || [])[1] || opts.module || '';
  const stylesKey = (mod) => `folio.figstyles.${mod}`;
  function allStyles(mod) {
    try {
      return JSON.parse(store.get(stylesKey(mod), '{}')) || {};
    } catch {
      return {};
    }
  }
  /** Styles belong to what was measured (its files, else the default title in one language) and what is sent (the scope), not to the session or a title typed for one report. */
  const styleSet = (opts, scope, bundle) => `${scope || ''}|${Object.keys((bundle.source && bundle.source.files) || {}).sort().join('|') || titleOf(opts, scope, 'de') || bundle.slug || ''}`;
  /** The bundle with the figures as chosen in the graph window. */
  async function withStyles(mod, opts, scope, bundle) {
    const styles = allStyles(mod)[styleSet(opts, scope, bundle)];
    if (!styles || !Object.keys(styles).length || !bundle.source || !bundle.source.request) return bundle;
    const fresh = await hub('POST', `/api/modules/${encodeURIComponent(mod)}/restyle`, { source: bundle.source, styles });
    return { ...fresh, slug: bundle.slug, title: bundle.title };
  }
  let wanted = '';                                      // the next Lab.sendToReport opens this tool instead of the send dialog
  function openStudio(opts, scope, item) {
    if (document.getElementById('folio-lab-studio')) return;
    const mod = moduleOf(opts);
    const frame = document.createElement('iframe');
    const shell = document.createElement('dialog');     // a modal: it has to lie above a dialog of the page that is open
    let closed = false;
    const close = () => {
      if (closed) return;
      closed = true;
      shell.remove();
      delete window.__labStudio;
      viewsChanged(true);                               // the module's own plots show what was chosen
    };
    window.__labStudio = {
      module: mod, opts, item: item || '', scope: scope !== undefined ? scope : opts.scopes && opts.scopes[0] && opts.scopes[0].id,
      lang: uiLang, title: (id, lg) => titleOf(opts, id, lg), key: (sc, b) => styleSet(opts, sc, b),
      read: (key) => allStyles(mod)[key] || {},
      write: (key, styles) => {
        const all = allStyles(mod);
        if (Object.keys(styles).length) all[key] = styles;
        else delete all[key];
        store.set(stylesKey(mod), JSON.stringify(all));
      },
      close,
      toReport: () => {
        close();
        sendToReport(opts);
      },
    };
    frame.id = 'folio-lab-studio';
    frame.title = tx('figs');
    frame.src = '/studio.html';
    frame.style.cssText = 'display:block;width:100%;height:100%;border:0;background:#fff';
    shell.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;max-width:none;max-height:none;margin:0;padding:0;border:0;background:#fff;overflow:hidden';
    shell.setAttribute('closedby', 'none');             // Escape belongs to the window inside, which may hold unsaved choices
    shell.addEventListener('cancel', (e) => e.preventDefault());
    shell.addEventListener('close', () => {             // browsers without closedby may close it anyway after a second Escape
      if (!closed && shell.isConnected) shell.showModal();
    });
    shell.appendChild(frame);
    document.body.appendChild(shell);
    shell.showModal();
    frame.focus();
  }
  /** A tool beside the module's report button: it asks the page for what it would send. */
  function toolButton(main, id, label, hint, tool) {
    if (document.getElementById(id)) return;
    const b = document.createElement('button');
    b.id = id;
    b.type = 'button';
    if (main.hasAttribute('data-lov-detail')) b.setAttribute('data-lov-detail', '');
    const mirror = () => {
      b.hidden = main.hidden;
      b.disabled = main.disabled;
      b.textContent = tx(label);
      b.title = tx(hint);
    };
    mirror();
    main.parentNode.insertBefore(b, main);
    new MutationObserver(mirror).observe(main, { attributes: true, attributeFilter: ['hidden', 'disabled'] });
    new MutationObserver(mirror).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
    b.onclick = () => {
      wanted = tool;
      main.click();
      setTimeout(() => (wanted = ''), 800);            // the page refused (nothing loaded): the next send is a send
    };
  }
  function moduleTools() {
    const main = document.getElementById('labBtn');
    if (!main) return;
    toolButton(main, 'labValBtn', 'vals', 'valsHint', 'values');
    toolButton(main, 'labFigBtn', 'figs', 'figsHint', 'figures');
  }

  /** Keeps Tab inside a dialog of the shadow root. */
  function trapTab(e, ov, sr) {
    if (e.key !== 'Tab') return;
    const f = Array.from(ov.querySelectorAll('input,select,button,summary')).filter((x) => !x.disabled && !x.hidden && x.offsetParent !== null);
    if (!f.length) return;
    const act = sr.activeElement;
    if (e.shiftKey && (act === f[0] || !ov.contains(act))) {
      e.preventDefault();
      f[f.length - 1].focus();
    } else if (!e.shiftKey && (act === f[f.length - 1] || !ov.contains(act))) {
      e.preventDefault();
      f[0].focus();
    }
  }
  /** The language of an existing report: its template tells (lab-report-en is English), else its spell-check language. */
  function reportLang(p) {
    if (!p) return '';
    if (typeof p.template === 'string' && /-en$/.test(p.template)) return 'en';
    if (typeof p.template === 'string' && /^(lab-report|thesis-de)$/.test(p.template)) return 'de';
    const sl = p.spell && p.spell.lang;
    return sl === 'en' || sl === 'de' ? sl : '';
  }

  // ---- the values of a module: all of them, with their equations, and any of them on its own into a report
  let mathLib = null;
  const loadMath = () => (mathLib = mathLib || import('/js/editor/mathview.mjs').catch(() => null));
  const valuesOf = (b) => ((b && b.items) || []).filter((i) => i.kind === 'values').flatMap((i) => i.values || []);

  async function openValues(opts, pickedScope) {
    const sr = shadow();
    const ov = document.createElement('div');
    ov.className = 'ov';
    const scopes = opts.scopes || [];
    const prev = document.activeElement;
    const tid = `folio-lab-dlg-${++dlgId}`;
    const everything = Object.fromEntries((opts.include || []).map((c) => [c.id, true]));
    let scope = pickedScope !== undefined ? pickedScope : scopes[0] && scopes[0].id;
    let values = [], query = '', working = false, run = 0, projects = [];
    const chosen = new Set(), openGroups = new Set(), openEq = new Set();
    const math = await loadMath();
    const show = math ? math.plain : (s) => String(s ?? '');
    ov.innerHTML = `
      <form class="dlg wide" role="dialog" aria-modal="true" aria-labelledby="${tid}">
        <div class="hd" id="${tid}">${esc(tx('valTitle'))} <span class="hint" data-n style="font-weight:500;color:var(--mut);font-size:13px"></span></div>
        <div class="bd">
          ${scopes.length > 1 ? `<label class="f">${esc(tx('what'))}<select name="scope">${scopes.map((s) => `<option value="${esc(s.id)}" ${s.id === scope ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}</select></label>` : ''}
          <input type="search" name="q" placeholder="${esc(tx('valSearch'))}" aria-label="${esc(tx('valSearch'))}">
          <div class="vl" data-list></div>
          <div class="msg" data-msg role="alert" hidden></div>
        </div>
        <div class="ft vals"><select name="project" aria-label="${esc(tx('report'))}"><option value="">${esc(tx('loading'))}</option></select><button type="button" data-cancel>${esc(tx('close'))}</button><button type="submit" class="pri" data-go disabled>${esc(tx('valSend'))}</button></div>
      </form>`;
    sr.appendChild(ov);
    const $ = (s) => ov.querySelector(s);
    const list = $('[data-list]'), sel = $('select[name=project]'), go = $('[data-go]');
    const close = () => {
      run++;
      ov.remove();
      if (prev && prev.isConnected && prev.focus) prev.focus();
    };
    const msg = (html, err) => {
      const m = $('[data-msg]');
      m.hidden = !html;
      m.className = 'msg' + (err ? ' err' : '');
      m.innerHTML = html || '';
    };
    const sync = () => {
      const n = [...chosen].filter((k) => values.some((v) => v.key === k)).length;
      go.textContent = n ? tx('valSendN', { n }) : tx('valSend');
      go.disabled = !n || working || !sel.value;
      $('[data-n]').textContent = values.length ? (n ? `${n} / ${values.length}` : String(values.length)) : '';
    };
    const rowHtml = (v) => `<div class="vr"><label><input type="checkbox" data-k="${esc(v.key)}" ${chosen.has(v.key) ? 'checked' : ''}><span title="${esc(show(v.label))}">${esc(show(v.label))}</span><b>${esc(show(v.text || v.latex))}</b></label>${v.eq ? `<button type="button" class="vf ${openEq.has(v.key) ? 'on' : ''}" data-eq="${esc(v.key)}" aria-expanded="${openEq.has(v.key)}" title="${esc(tx('valEq'))}" aria-label="${esc(tx('valEq'))}">ƒ</button>` : ''}</div>${v.eq && openEq.has(v.key) ? `<div class="ve" data-box="${esc(v.key)}"></div>` : ''}`;
    const draw = () => {
      const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
      const hits = values.filter((v) => {
        const hay = `${show(v.label)} ${v.key} ${v.text || ''} ${v.group || ''}`.toLowerCase();
        return words.every((w) => hay.includes(w));
      });
      const groups = new Map();
      for (const v of hits) {
        const g = v.group || '';
        if (!groups.has(g)) groups.set(g, []);
        groups.get(g).push(v);
      }
      const sorted = [...groups].sort((a, b) => (a[0] === '') - (b[0] === ''));
      const top = list.scrollTop;
      list.innerHTML = sorted.map(([g, vs]) => {
        const on = vs.filter((v) => chosen.has(v.key)).length;
        const open = words.length || openGroups.has(g) || sorted.length === 1;
        return `<details class="vg" data-g="${esc(g)}" ${open ? 'open' : ''}><summary>${esc(g || tx('valOther'))}<i>${on ? `${on} / ` : ''}${vs.length}</i></summary>${vs.map(rowHtml).join('')}</details>`;
      }).join('');
      list.scrollTop = top;
      list.querySelectorAll('[data-box]').forEach((box) => {
        const v = values.find((x) => x.key === box.dataset.box);
        box.innerHTML = math ? `${math.texToMathML(v.eq)}${v.eqn ? math.texToMathML(v.eqn) : ''}` : `<code>${esc(v.eq)}</code>`;
      });
      if (!values.length && !$('[data-msg]').textContent) msg(esc(tx('valNone')));
      else if (values.length && !hits.length) msg(esc(tx('valNoHit')));
      else if (values.length && !working && $('[data-msg]').textContent === tx('valNoHit')) msg('');
      sync();
    };
    const load = async () => {
      const me = ++run;
      values = [];
      list.innerHTML = '';
      msg(`<span class="spin"></span>${esc(tx('valLoading'))}`);
      sync();
      try {
        const lang = uiLang();
        const out = await opts.build({ scope, lang, include: everything, title: titleOf(opts, scope, lang), view: { preview: { item: '@values', svg: false, dpi: 72 } } });
        if (me !== run) return;
        if (!out || out.error) throw new Error((out && out.error) || tx('nothing'));
        values = valuesOf(out);
        msg('');
        draw();
      } catch (e) {
        if (me === run) msg(esc(e.message || String(e)), true);
      }
    };
    list.addEventListener('change', (e) => {
      const k = e.target.dataset && e.target.dataset.k;
      if (!k) return;
      if (e.target.checked) chosen.add(k);
      else chosen.delete(k);
      const d = e.target.closest('details'), i = d && d.querySelector('summary i');
      if (i) {
        const keys = [...d.querySelectorAll('[data-k]')].map((x) => x.dataset.k), on = keys.filter((x) => chosen.has(x)).length;
        i.textContent = `${on ? `${on} / ` : ''}${keys.length}`;
      }
      sync();
    });
    list.addEventListener('toggle', (e) => {
      const g = e.target.dataset && e.target.dataset.g;
      if (g === undefined) return;
      if (e.target.open) openGroups.add(g);
      else openGroups.delete(g);
    }, true);
    list.addEventListener('click', (e) => {
      const b = e.target.closest('[data-eq]');
      if (!b) return;
      e.preventDefault();
      const k = b.dataset.eq;
      if (openEq.has(k)) openEq.delete(k);
      else openEq.add(k);
      draw();
      const box = list.querySelector(`[data-box="${window.CSS.escape(k)}"]`);       // CSS is this file's style sheet
      if (box) box.scrollIntoView({ block: 'nearest' });
    });
    $('input[name=q]').addEventListener('input', (e) => {
      query = e.target.value;
      draw();
    });
    const scopeEl = $('select[name=scope]');
    if (scopeEl) scopeEl.onchange = () => {
      scope = scopeEl.value;
      load();
    };
    sel.onchange = sync;
    $('[data-cancel]').onclick = close;
    ov.addEventListener('mousedown', (e) => e.target === ov && !working && close());
    ov.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        if (!working) close();
        return;
      }
      trapTab(e, ov, sr);
    });

    /** Replace the stored result, keep both, or stop: asked only when the report holds other numbers for it. */
    const ask = (slug) => new Promise((resolve) => {
      msg(`${tx('valDiff', { s: esc(slug) })}<div style="margin-top:8px;display:flex;gap:8px"><button type="button" data-r>${esc(tx('replace'))}</button><button type="button" data-b>${esc(tx('both'))}</button><button type="button" data-x>${esc(tx('cancel'))}</button></div>`);
      $('[data-r]').onclick = () => resolve('replace');
      $('[data-b]').onclick = () => resolve('new');
      $('[data-x]').onclick = () => resolve('');
      $('[data-r]').focus();
    });
    $('form.dlg').addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const keys = [...chosen].filter((k) => values.some((v) => v.key === k));
      if (!keys.length || working || !sel.value) return;
      working = true;
      sync();
      try {
        msg(`<span class="spin"></span>${esc(tx('preparing'))}`);
        let pid = sel.value;
        const isNew = pid.startsWith('__new__');
        const lang = isNew ? (pid.endsWith('-en') ? 'en' : 'de') : reportLang(projects.find((p) => p.id === pid)) || uiLang();
        const title = titleOf(opts, scope, lang) || tx('fallbackResult');
        const built = await opts.build({ scope, lang, include: everything, title });
        if (!built || built.error) throw new Error((built && built.error) || tx('nothing'));
        const bundle = await withStyles(moduleOf(opts), opts, scope, built);
        if (isNew) {
          msg(`<span class="spin"></span>${esc(tx('creating'))}`);
          pid = (await hub('POST', '/api/projects', { name: title, template: pid.split(':')[1] })).id;
        }
        msg(`<span class="spin"></span>${esc(tx('storing'))}`);
        const stored = isNew ? [] : await hub('GET', `/api/projects/${pid}/lab`);
        const old = stored.find((r) => r.slug === bundle.slug && r.module === bundle.module && !r.fork);
        const now = new Map(valuesOf(bundle).map((v) => [v.key, v]));
        const had = new Map(valuesOf(old).map((v) => [v.key, v]));
        const same = old && old.lang === bundle.lang && keys.every((k) => had.has(k) && now.has(k) && had.get(k).latex === now.get(k).latex);
        let slug = bundle.slug, shownTitle = title;
        if (same) {                                     // already there with these numbers: nothing new in the library
          await hub('POST', `/api/projects/${pid}/lab/${encodeURIComponent(old.slug)}/pick`, { values: keys });
          slug = old.slug;
          shownTitle = old.title;
        } else {
          const mode = old ? await ask(old.slug) : 'first';
          if (!mode) {
            msg('');
            working = false;
            sync();
            return;
          }
          msg(`<span class="spin"></span>${esc(tx('storing'))}`);
          const man = await hub('POST', `/api/projects/${pid}/lab${mode === 'first' ? '' : `?mode=${mode}`}`, bundle);
          slug = man.slug;
          shownTitle = man.title;
          // Only the values are in use. A replaced result keeps what it showed; the figures and tables stay available.
          const shown = mode === 'replace' && old
            ? { items: old.pick ? old.pick.items ?? null : null, ...(old.pick && 'methods' in old.pick ? { methods: old.pick.methods } : {}) }
            : { items: [], methods: false };
          await hub('POST', `/api/projects/${pid}/lab/${encodeURIComponent(slug)}/pick`, { ...shown, values: keys });
        }
        store.set(LS_PROJECT, pid);
        msg(`<div class="ok">${tx('valDone', { n: `${keys.length} ${tx('values')[keys.length === 1 ? 0 : 1]}`, t: esc(shownTitle) })}</div>`);
        const ft = $('.ft');
        ft.innerHTML = `<button type="button" data-copy style="margin-right:auto">${esc(tx('valCopy'))}</button><button type="button" data-cancel>${esc(tx('close'))}</button><button type="button" class="pri" data-open>${esc(tx('open'))}</button>`;
        ft.querySelector('[data-cancel]').onclick = close;
        ft.querySelector('[data-copy]').onclick = async (e) => {
          const b = e.currentTarget;
          try {
            await navigator.clipboard.writeText(keys.map((k) => `\\labval{${slug}}{${k}}`).join(' '));
            b.textContent = tx('valCopied');
          } catch (err) {
            msg(esc(err.message || String(err)), true);
          }
        };
        ft.querySelector('[data-open]').onclick = () => {
          window.open(`/project/${pid}?values=${encodeURIComponent(slug)}`, `folio-project-${pid}`);
          close();
        };
        ft.querySelector('[data-open]').focus();
        working = false;
      } catch (e) {
        msg(esc(e.message || String(e)), true);
        working = false;
        sync();
      }
    });

    load();
    $('input[name=q]').focus();
    try {
      projects = await hub('GET', '/api/projects');
      const last = store.get(LS_PROJECT, '');
      sel.innerHTML = `<option value="__new__:lab-report">${esc(tx('newDe'))}</option><option value="__new__:lab-report-en">${esc(tx('newEn'))}</option>` +
        (projects.length ? `<optgroup label="${esc(tx('existing'))}">${projects.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('')}</optgroup>` : '');
      sel.value = projects.some((p) => p.id === last) ? last : projects.length ? projects[0].id : '__new__:lab-report';
      sync();
    } catch (e) {
      msg(esc(tx('loadErr', { e: e.message })), true);
    }
  }

  // ---- a customised graph in the module's own plot: drawn by the module from the current state, nothing is stored
  const VIEW_CSS = `
  :host { all: initial; }
  * { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  [hidden] { display: none !important; }
  .pic { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; overflow: hidden; background: #fff; pointer-events: auto; cursor: grab; }
  .pic.drag { cursor: grabbing; }
  img { display: block; max-width: 100%; max-height: 100%; user-select: none; -webkit-user-drag: none; }
  .bar { position: absolute; top: 6px; right: 6px; display: flex; align-items: center; gap: 4px; pointer-events: auto; opacity: .78; transition: opacity .15s; }
  .bar:hover, .bar:focus-within { opacity: 1; }
  button { padding: 3px 9px; border: 1px solid #d1d5db; border-radius: 6px; background: rgba(255,255,255,.95); color: #1f2937; font-size: 12px; font-weight: 600; cursor: pointer; }
  button:hover { background: #f3f4f6; }
  .spin { width: 12px; height: 12px; border: 2px solid #2563eb; border-right-color: transparent; border-radius: 50%; animation: s .7s linear infinite; }
  @keyframes s { to { transform: rotate(360deg); } }
  .err { position: absolute; left: 8px; right: 8px; bottom: 8px; padding: 5px 8px; border-radius: 6px; background: #fde8e8; color: #9b1c1c; font-size: 12px; pointer-events: auto; }`;
  const views = [];
  let capture = null;                                   // while set, Lab.sendToReport only hands over what it was given
  let viewTimer = 0;
  /** What the page would send right now, without opening anything. */
  function reportOpts(v) {
    capture = {};
    try {
      v.cfg.report();
      return capture.opts || null;
    } finally {
      capture = null;
    }
  }
  function zoomable(pic, img) {
    let s = 1, x = 0, y = 0, from = null;
    const put = () => (img.style.transform = s === 1 ? '' : `translate(${x}px,${y}px) scale(${s})`);
    pic.addEventListener('wheel', (e) => {
      e.preventDefault();
      const r = pic.getBoundingClientRect(), mx = e.clientX - r.left - r.width / 2, my = e.clientY - r.top - r.height / 2;
      const next = Math.min(12, Math.max(1, s * (e.deltaY < 0 ? 1.2 : 1 / 1.2))), k = next / s;
      x = next === 1 ? 0 : mx - (mx - x) * k;
      y = next === 1 ? 0 : my - (my - y) * k;
      s = next;
      put();
    }, { passive: false });
    pic.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 || s === 1) return;
      from = { px: e.clientX - x, py: e.clientY - y };
      pic.setPointerCapture(e.pointerId);
      pic.classList.add('drag');
    });
    pic.addEventListener('pointermove', (e) => {
      if (!from) return;
      x = e.clientX - from.px;
      y = e.clientY - from.py;
      put();
    });
    const stop = () => {
      from = null;
      pic.classList.remove('drag');
    };
    pic.addEventListener('pointerup', stop);
    pic.addEventListener('pointercancel', stop);
    const reset = () => {
      s = 1;
      x = y = 0;
      put();
    };
    pic.addEventListener('dblclick', reset);
    return reset;
  }
  function showView(v, png) {
    if (png !== undefined) {
      v.custom = !!png;
      if (png && png !== v.png) {
        v.png = png;
        v.img.src = `data:image/png;base64,${png}`;
      }
    }
    const on = v.custom && !v.live.has(v.item);
    v.pic.hidden = !on;
    v.bar.hidden = !v.item;
    v.flip.hidden = v.reset.hidden = !v.custom;
    v.flip.textContent = tx(on ? 'vLive' : 'vCustom');
    v.flip.title = tx(on ? 'vLiveT' : 'vCustomT');
    v.edit.textContent = tx('vEdit');
    v.edit.title = tx('vEditT');
    v.reset.textContent = tx('vReset');
    v.reset.title = tx('vResetT');
    v.pic.title = tx('vZoom');
  }
  async function paintView(v, force) {
    const before = v.item;
    v.item = v.cfg.figure() || '';
    if (v.item !== before) v.unzoom();
    const mod = moduleOf({}), all = allStyles(mod);
    v.err.hidden = true;
    const mine = Object.entries(all).filter(([, set]) => set && set[v.item]).map(([key, set]) => [key, set[v.item]]);
    if (!v.item || !mine.length) {                      // nothing chosen for this figure: the module draws it, no request
      v.sig = '';
      v.run++;
      v.spin.hidden = true;
      return showView(v, null);
    }
    if (!v.host.getClientRects().length) {              // hidden now: drawn when it is next shown
      v.sig = '';
      return showView(v);
    }
    const sig = JSON.stringify([v.item, v.cfg.state ? v.cfg.state() : 0, uiLang(), mine]);
    if (!force && sig === v.sig) return showView(v);
    v.sig = sig;
    const run = ++v.run, item = v.item;
    const opts = reportOpts(v);
    if (!opts) return showView(v, null);
    const scope = v.cfg.scope ? v.cfg.scope() : opts.scopes && opts.scopes[0] && opts.scopes[0].id;
    const lang = uiLang();
    const include = Object.fromEntries((opts.include || []).map((c) => [c.id, true]));
    const draw = (style) => opts.build({
      scope, lang, include, title: titleOf(opts, scope, lang),
      view: { preview: { item, svg: false, dpi: 200 }, ...(style ? { styles: { [item]: style } } : {}) },
    });
    v.spin.hidden = false;
    try {
      let out = await draw(v.key && all[v.key] ? all[v.key][item] : null);
      if (run !== v.run) return;
      if (!out || out.error) throw new Error((out && out.error) || tx('nothing'));
      const key = styleSet(opts, scope, out), style = (all[key] || {})[item];
      const known = v.key === key;
      v.key = key;
      if (!style) return showView(v, null);
      if (!known) {                                     // the first drawing could not know which measurement this is
        out = await draw(style);
        if (run !== v.run) return;
        if (!out || out.error) throw new Error((out && out.error) || tx('nothing'));
      }
      const it = (out.items || []).find((i) => i.kind === 'figure' && i.id === item);
      showView(v, (it && out.files && out.files[it.preview]) || null);
    } catch (e) {
      if (run !== v.run) return;
      v.sig = '';
      showView(v, null);
      v.err.textContent = tx('vErr', { e: e.message || String(e) });
      v.err.hidden = false;
    } finally {
      if (run === v.run) v.spin.hidden = true;
    }
  }
  function viewsChanged(force) {
    clearTimeout(viewTimer);
    viewTimer = setTimeout(() => views.forEach((v) => paintView(v, force === true)), force === true ? 0 : 220);
  }
  function figureView(cfg) {
    const host = typeof cfg.host === 'string' ? document.querySelector(cfg.host) : cfg.host;
    if (!host) return null;
    if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
    const el = document.createElement('div');
    el.className = 'lab-figview';
    el.style.cssText = 'position:absolute;inset:0;z-index:20;pointer-events:none';
    host.appendChild(el);
    // The overlay's own buttons and picture: the plot below must not see these. A plot that takes the pointer on a press
    // would also receive the release, and the button would never get its click.
    for (const t of ['pointerdown', 'pointerup', 'pointermove', 'mousedown', 'mouseup', 'mousemove', 'touchstart', 'click', 'dblclick', 'contextmenu', 'wheel']) {
      el.addEventListener(t, (e) => e.stopPropagation());
    }
    const sr = el.attachShadow({ mode: 'open' });
    sr.innerHTML = `<style>${VIEW_CSS}</style><div class="pic" hidden><img alt=""></div>
      <div class="bar" hidden><span class="spin" hidden></span><button type="button" data-flip hidden></button><button type="button" data-edit></button><button type="button" data-reset hidden></button></div>
      <div class="err" role="alert" hidden></div>`;
    const $ = (s) => sr.querySelector(s);
    const v = {
      cfg, host, pic: $('.pic'), img: $('img'), bar: $('.bar'), spin: $('.spin'), err: $('.err'),
      flip: $('[data-flip]'), edit: $('[data-edit]'), reset: $('[data-reset]'),
      item: '', key: '', sig: '', run: 0, custom: false, png: '', live: new Set(),
    };
    v.unzoom = zoomable(v.pic, v.img);
    v.flip.onclick = () => {
      if (v.live.has(v.item)) v.live.delete(v.item);
      else v.live.add(v.item);
      showView(v);
    };
    v.edit.onclick = () => {
      const opts = reportOpts(v);
      if (!opts) return;
      v.live.delete(v.item);
      openStudio(opts, v.cfg.scope ? v.cfg.scope() : undefined, v.item);
    };
    v.reset.onclick = () => {
      const mod = moduleOf({}), all = allStyles(mod);
      if (all[v.key]) {
        delete all[v.key][v.item];
        if (!Object.keys(all[v.key]).length) delete all[v.key];
        store.set(stylesKey(mod), JSON.stringify(all));
      }
      v.unzoom();
      viewsChanged(true);
    };
    views.push(v);
    const seen = window.ResizeObserver ? new ResizeObserver(() => {   // an opened tab or fold shows the plot
      if (!v.sig && v.host.getClientRects().length) viewsChanged();
    }) : null;
    if (seen) seen.observe(host);
    v.remove = () => {                                  // for a plot that lives in a dialog
      v.run++;
      if (seen) seen.disconnect();
      el.remove();
      views.splice(views.indexOf(v), 1);
    };
    viewsChanged(true);
    return v;
  }

  let dlgId = 0;
  async function sendToReport(opts) {
    opts = opts || {};
    if (typeof opts.build !== 'function') throw new Error('Lab.sendToReport needs a build() function');
    if (capture) {
      capture.opts = opts;
      return;
    }
    if (wanted) {
      const tool = wanted;
      wanted = '';
      if (tool === 'values') openValues(opts);
      else openStudio(opts);
      return;
    }
    const sr = shadow();
    const ov = document.createElement('div');
    ov.className = 'ov';
    const scopes = opts.scopes || [];
    const scopeTitle = (id, lg) => titleOf(opts, id, lg);
    const include = opts.include || [];
    const lang = uiLang();                              // captions default to the interface language
    const prev = document.activeElement;
    const tid = `folio-lab-dlg-${++dlgId}`;
    ov.innerHTML = `
      <form class="dlg" role="dialog" aria-modal="true" aria-labelledby="${tid}">
        <div class="hd" id="${tid}">${esc(tx('title'))}</div>
        <div class="sub">${tx('sub')}</div>
        <div class="bd">
          <label class="f">${esc(tx('resultTitle'))}<input type="text" name="title" value="${esc(scopeTitle(scopes[0] && scopes[0].id, lang))}"></label>
          ${scopes.length > 1 ? `<fieldset><legend>${esc(tx('what'))}</legend><div class="opts one">${scopes.map((s, i) => `<label><input type="radio" name="scope" value="${esc(s.id)}" ${i === 0 ? 'checked' : ''}>${esc(s.label)}</label>`).join('')}</div></fieldset>` : ''}
          ${noteHtml(opts.note)}
          <div class="row">
            <label class="f">${esc(tx('report'))}<select name="project"><option value="">${esc(tx('loading'))}</option></select></label>
            <label class="f">${esc(tx('captionLang'))}<select name="lang"><option value="de" ${lang === 'de' ? 'selected' : ''}>Deutsch</option><option value="en" ${lang === 'en' ? 'selected' : ''}>English</option></select></label>
          </div>
          <label class="f" data-newname hidden>${esc(tx('newName'))}<input type="text" name="newname" value="${esc(titleFor(opts.title, lang) || tx('newDefault'))}"></label>
          ${include.length ? `<fieldset><legend>${esc(tx('content'))}</legend><div class="opts">${include.map((c) => `<label><input type="checkbox" name="inc" value="${esc(c.id)}" checked>${esc(c.label)}</label>`).join('')}</div></fieldset>` : ''}
          <div class="msg" data-msg role="alert" hidden></div>
        </div>
        <div class="ft"><button type="button" data-figs title="${esc(tx('figsHint'))}">${esc(tx('figs'))}</button><button type="button" data-vals style="margin-right:auto" title="${esc(tx('valsHint'))}">${esc(tx('vals'))}</button><button type="button" data-cancel>${esc(tx('cancel'))}</button><button type="submit" class="pri" data-go disabled>${esc(tx('send'))}</button></div>
      </form>`;
    sr.appendChild(ov);
    const $ = (s) => ov.querySelector(s);
    let working = false;
    const close = () => {
      ov.remove();
      if (prev && prev.isConnected && prev.focus) prev.focus();
    };
    $('[data-cancel]').onclick = close;
    $('[data-figs]').onclick = () => {
      const picked = ov.querySelector('input[name=scope]:checked');
      close();
      openStudio(opts, picked ? picked.value : undefined);
    };
    $('[data-vals]').onclick = () => {
      const picked = ov.querySelector('input[name=scope]:checked');
      close();
      openValues(opts, picked ? picked.value : undefined);
    };
    ov.addEventListener('mousedown', (e) => e.target === ov && !working && close());
    ov.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        if (!working) close();
        return;
      }
      trapTab(e, ov, sr);
    });
    const msg = (html, err) => {
      const m = $('[data-msg]');
      m.hidden = !html;
      m.className = 'msg' + (err ? ' err' : '');
      m.innerHTML = html || '';
    };

    // The title field follows the chosen scope and the chosen language as long as the user has not typed in it.
    const titleEl = $('input[name=title]');
    const langEl = $('select[name=lang]');
    let shownTitle = titleEl.value;
    const refreshTitle = () => {
      if (titleEl.value !== shownTitle) return;
      const r = ov.querySelector('input[name=scope]:checked');
      shownTitle = scopeTitle(r ? r.value : scopes[0] && scopes[0].id, langEl.value);
      titleEl.value = shownTitle;
    };
    langEl.addEventListener('change', refreshTitle);
    ov.querySelectorAll('input[name=scope]').forEach((r) => r.addEventListener('change', () => r.checked && refreshTitle()));

    // projects
    let projectList = [];
    const sel = $('select[name=project]');
    try {
      const projects = await hub('GET', '/api/projects');
      projectList = projects;
      const last = store.get(LS_PROJECT, '');
      sel.innerHTML =
        `<option value="__new__:lab-report">${esc(tx('newDe'))}</option><option value="__new__:lab-report-en">${esc(tx('newEn'))}</option>` +
        (projects.length ? `<optgroup label="${esc(tx('existing'))}">${projects.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('')}</optgroup>` : '');
      sel.value = projects.some((p) => p.id === last) ? last : projects.length ? projects[0].id : '__new__:lab-report';
    } catch (e) {
      msg(esc(tx('loadErr', { e: e.message })), true);
    }
    const projectLang = reportLang;                     // unknown: the choice stays as it is
    const syncNew = () => {
      $('[data-newname]').hidden = !sel.value.startsWith('__new__');
      if (sel.value.startsWith('__new__')) $('select[name=lang]').value = sel.value.endsWith('-en') ? 'en' : 'de';
      else {
        const lg = projectLang(projectList.find((p) => p.id === sel.value));
        if (lg) $('select[name=lang]').value = lg;
      }
      refreshTitle();
    };
    sel.onchange = syncNew;
    syncNew();
    $('[data-go]').disabled = false;
    $('input[name=title]').focus();

    async function store_(projectId, bundle, mode) {
      try {
        return await hub('POST', `/api/projects/${projectId}/lab${mode ? `?mode=${mode}` : ''}`, bundle);
      } catch (e) {
        if (e.status !== 409) throw e;
        return new Promise((resolve, reject) => {
          msg(`${tx('exists', { s: esc(bundle.slug) })}
               <div style="margin-top:8px;display:flex;gap:8px"><button type="button" data-r>${esc(tx('replace'))}</button><button type="button" data-n>${esc(tx('both'))}</button></div>`);
          $('[data-r]').focus();
          $('[data-r]').onclick = () => store_(projectId, bundle, 'replace').then(resolve, reject);
          $('[data-n]').onclick = () => store_(projectId, bundle, 'new').then(resolve, reject);
        });
      }
    }

    $('form.dlg, .dlg').addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const go = $('[data-go]');
      if (go.disabled || working) return;
      go.disabled = true;
      working = true;
      const scopeEl = ov.querySelector('input[name=scope]:checked');
      const lng = $('select[name=lang]').value;
      const title = $('input[name=title]').value.trim() || scopeTitle(scopeEl ? scopeEl.value : '', lng) || tx('fallbackResult');
      const inc = {};
      ov.querySelectorAll('input[name=inc]').forEach((c) => (inc[c.value] = c.checked));
      try {
        msg(`<span class="spin"></span>${esc(tx('preparing'))}`);
        const scopeId = scopeEl ? scopeEl.value : scopes[0] && scopes[0].id;
        const built = await opts.build({ scope: scopeId, lang: lng, include: inc, title });
        if (!built || built.error) throw new Error((built && built.error) || tx('nothing'));
        const bundle = await withStyles(moduleOf(opts), opts, scopeId, built);   // the graphs as customised in the module
        let pid = sel.value;
        if (pid.startsWith('__new__')) {
          msg(`<span class="spin"></span>${esc(tx('creating'))}`);
          const p = await hub('POST', '/api/projects', { name: $('input[name=newname]').value.trim() || title, template: pid.split(':')[1] });
          pid = p.id;
        }
        msg(`<span class="spin"></span>${esc(tx('storing'))}`);
        const man = await store_(pid, bundle);
        store.set(LS_PROJECT, pid);
        const href = `/project/${pid}?lab=${encodeURIComponent(man.slug)}`;
        msg(`<div class="ok">${tx('stored', { t: esc(man.title), s: esc(man.slug) })}<ul>${countKinds(man.items).map((s) => `<li>${esc(s)}</li>`).join('')}</ul></div>`);
        const ft = ov.querySelector('.ft');
        ft.innerHTML = `<button type="button" data-cancel>${esc(tx('close'))}</button><button type="button" class="pri" data-open>${esc(tx('open'))}</button>`;
        ft.querySelector('[data-cancel]').onclick = close;
        ft.querySelector('[data-open]').onclick = () => {
          window.open(href, `folio-project-${pid}`);
          close();
        };
        ft.querySelector('[data-open]').focus();
        working = false;
        if (typeof opts.onSent === 'function') opts.onSent({ project: pid, manifest: man, href });
      } catch (e) {
        msg(esc(e.message || String(e)), true);
        go.disabled = false;
        working = false;
      }
    });
  }

  window.Lab = { version: 1, sendToReport, openFigures: openStudio, openValues, figureView, viewsChanged, hub };
  if (document.body) backButton();
  else document.addEventListener('DOMContentLoaded', backButton);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', moduleTools);
  else moduleTools();
})();