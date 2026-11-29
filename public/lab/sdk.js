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
 *   Lab.figureView({ host, report, figure, state, scope, live })   // the module's plot as Default or Customised, both live
 *     host:   the element around the plot (selector or element)
 *     report: the page's function that calls Lab.sendToReport
 *     figure: () => id of the report figure this plot corresponds to now ("" = none)
 *     state:  () => what the figure depends on (JSON); the figure is redrawn when it changes
 *     scope:  () => scope id (optional, default the first scope)
 *     live:   how the plot works, so that its tools go on working on the customised figure and references can be drawn on it:
 *       el                  the element that receives the plot's pointer, mouse and wheel events
 *       toClient(x, y, ax)  data -> [clientX, clientY]; ax is the figure's axes index (a twin axis)
 *       view()              the shown range {x0, x1, y0?, y1?} in data values (x0 > x1 for a reversed axis)
 *       rect()              the plot area in client coordinates {l, t, r, b}
 *       setView?(v)         take this range (so a zoom goes on from what the customised figure shows)
 *       auto?()             true while the plot shows its full range
 *       axis?               the figure's axes this plot is (default 0)
 *       units?(ax)          the plot's own units {xunit, yunit}, when they can differ from the figure's
 *       link?(a)            figure axes a -> {x, y}: figure value = plot value * k; null when it shows another quantity
 *       yfit?               the plot fits y to the visible x by itself
 *       band?()             true while a drag selects a box   mirror?()  true while a tool draws on the canvas
 *       canvas?()           that canvas, when `el` is another layer
 *       sources?()          curves of this module to offer as references: [{name, xunit, yunit, ax?, x, y}]
 *       localTool?(e)       "pan" or "box" when this press moves the figure itself instead of going to the plot
 *       localWheel?         the wheel zooms the figure itself     keepDblclick?()  a double click belongs to the tool now
 *       marks?()            tool shapes to show on the figure: [{x:[], y:[], close?, points?, color?}] in data units
 *     refs: false           no "+ Reference" on this plot (an image has no axes to compare on)
 *     Without `live` the figure has its own zoom (wheel, drag a box, Shift and drag, double click).
 *   build() receives `view`: spread it into the request, so that only this figure is drawn.
 *   Lab.viewsChanged() after anything the plot depends on has changed. figureView returns an object with remove(),
 *   for a plot that lives in a dialog.
 *   "+ Reference" on the plot superimposes another dataset (file, Datenaufbereitung, another module). The curves are kept
 *   per figure with the module's environment, switched on and off on the plot, and go into the report with their source.
 *
 *   Result disclosure (docs/RULES.md, rule 11, public/lab/disclose.mjs): every number on the page that matches a value of
 *   build() opens its equation on hover or click, without any code in the module. A page can be exact with data-lab-key,
 *   data-lab-eq, data-lab-eqn, data-lab-label, data-lab-kind and data-lab-plain, and registers numbers it draws on a canvas
 *   with Lab.addResultSpots(fn). Lab.disclosure.audit() lists the numbers on the page that are not explained yet.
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
      vEdit: 'Anpassen', vEditT: 'Diese Grafik anpassen: Inhalt, Einheiten, Legende, Achsen, Ausgleichspunkte', vStd: 'Standard', vStdT: 'Die Grafik, wie das Modul sie zeichnet. Bleibt bedienbar',
      vCustom: 'Angepasst', vCustomT: 'Die angepasste Grafik. Bleibt bedienbar: zoomen, verschieben, Werkzeuge', vReset: 'Zurücksetzen', vResetT: 'Anpassung dieser Grafik verwerfen',
      vZoom: 'Mausrad: zoomen, ziehen: Ausschnitt wählen, Umschalt und ziehen: verschieben, Doppelklick: ganze Grafik', vErr: 'Die Grafik konnte nicht gezeichnet werden: {e}',
      vRef: '+ Referenz', vRefT: 'Einen weiteren Datensatz als Referenz über diese Grafik legen', rfHide: 'Ausblenden', rfShow: 'Einblenden', rfMenu: 'Referenz bearbeiten',
      rfFit: 'Alle zeigen', rfFitT: 'Achsen so wählen, dass alle eingeblendeten Referenzen ganz zu sehen sind', rfName: 'Name', rfColor: 'Farbe', rfLine: 'Linie',
      rfDash: 'Gestrichelt', rfDashDot: 'Strichpunkt', rfDot: 'Gepunktet', rfSolid: 'Durchgezogen', rfAdjust: 'Verschieben und skalieren', rfXs: 'x +', rfYs: 'y +', rfYk: 'y ×',
      rfRemove: 'Entfernen', rfBad: 'Die Einheit {a} lässt sich nicht in die Achseneinheit {b} umrechnen. Die Kurve wird nicht gezeichnet.',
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
      vEdit: 'Customise', vEditT: 'Customise this graph: content, units, legend, axes, fit points', vStd: 'Default', vStdT: 'The graph as the module draws it. Stays interactive',
      vCustom: 'Customised', vCustomT: 'The customised graph. Stays interactive: zoom, pan, tools', vReset: 'Reset', vResetT: 'Discard the customisation of this graph',
      vZoom: 'Wheel: zoom, drag: select a range, Shift and drag: move, double click: whole graph', vErr: 'The graph could not be drawn: {e}',
      vRef: '+ Reference', vRefT: 'Superimpose another dataset on this graph as a reference', rfHide: 'Hide', rfShow: 'Show', rfMenu: 'Edit reference',
      rfFit: 'Show all', rfFitT: 'Set the axes so that every visible reference fits', rfName: 'Name', rfColor: 'Colour', rfLine: 'Line',
      rfDash: 'Dashed', rfDashDot: 'Dash-dot', rfDot: 'Dotted', rfSolid: 'Solid', rfAdjust: 'Shift and scale', rfXs: 'x +', rfYs: 'y +', rfYk: 'y ×',
      rfRemove: 'Remove', rfBad: 'The unit {a} cannot be converted to the axis unit {b}. The curve is not drawn.',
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
    const styles = { ...(allStyles(mod)[styleSet(opts, scope, bundle)] || {}) };
    const refs = await loadRefs();                      // reference curves go with their figure (those that are off stay switchable)
    const ids = new Set((bundle.items || []).filter((i) => i.kind === 'figure').map((i) => i.id));
    for (const [fig, curves] of Object.entries(refs)) {
      if (ids.has(fig) && curves.length) styles[fig] = { ...(styles[fig] || {}), overlays: curves };
    }
    if (!Object.keys(styles).length || !bundle.source || !bundle.source.request) return bundle;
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
      read: (key) => {                                  // the window sees a figure's references as part of its style
        const out = { ...(allStyles(mod)[key] || {}) };
        for (const [fig, curves] of Object.entries(refState.curves)) {
          if (curves.length) out[fig] = { ...(out[fig] || {}), overlays: curves };
        }
        return out;
      },
      ready: () => loadRefs(),
      write: (key, styles) => {
        const all = allStyles(mod), kept = {};
        for (const [fig, full] of Object.entries(styles)) {
          const { overlays, ...rest } = full;
          if (overlays && JSON.stringify(overlays) !== JSON.stringify(refState.curves[fig] || [])) {
            saveRefs(fig, overlays).catch(() => {});            // kept with the environment, not in this browser
          }
          if (Object.keys(rest).length) kept[fig] = rest;
        }
        if (Object.keys(kept).length) all[key] = kept;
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

  // ---- a module's graph as a working surface. The customised figure is drawn by the module from the current state and lies
  // over the module's own plot; the plot's tools go on working through it (see `live` in the header). Nothing is stored
  // here but the choice of Default or Customised.
  const VIEW_CSS = `
  :host { all: initial; }
  * { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  [hidden] { display: none !important; }
  .pic { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; overflow: hidden; background: #fff; pointer-events: auto; cursor: crosshair; touch-action: none; }
  .pic.grab { cursor: grabbing; } .pic.move { cursor: move; }
  img { display: block; max-width: 100%; max-height: 100%; user-select: none; -webkit-user-drag: none; pointer-events: none; }
  canvas { position: absolute; left: 0; top: 0; pointer-events: none; }
  .band { position: absolute; border: 1px solid #2563eb; background: rgba(37,99,235,.10); pointer-events: none; }
  .hx, .hy { position: absolute; background: rgba(55,65,81,.45); pointer-events: none; }
  .hx { width: 1px; } .hy { height: 1px; }
  .dot { position: absolute; width: 9px; height: 9px; margin: -4.5px 0 0 -4.5px; border-radius: 50%; border: 2px solid #fff; box-shadow: 0 0 0 1px rgba(0,0,0,.45); pointer-events: none; }
  .tip { position: absolute; z-index: 3; max-width: 260px; padding: 4px 7px; border-radius: 5px; background: rgba(17,24,39,.92); color: #fff; font-size: 11.5px; line-height: 1.35; white-space: nowrap; pointer-events: none; font-variant-numeric: tabular-nums; }
  .tip i { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; }
  .bar { position: absolute; z-index: 4; top: 6px; right: 6px; display: flex; align-items: center; gap: 4px; pointer-events: auto; opacity: .82; transition: opacity .15s; }
  .bar:hover, .bar:focus-within { opacity: 1; }
  button { padding: 3px 9px; border: 1px solid #d1d5db; border-radius: 6px; background: rgba(255,255,255,.95); color: #1f2937; font-size: 12px; font-weight: 600; cursor: pointer; }
  button:hover { background: #f3f4f6; }
  .seg { display: inline-flex; border: 1px solid #d1d5db; border-radius: 6px; overflow: hidden; background: rgba(255,255,255,.95); }
  .seg button { border: 0; border-radius: 0; background: transparent; font-weight: 500; color: #4b5563; }
  .seg button + button { border-left: 1px solid #d1d5db; }
  .seg button[aria-pressed="true"] { background: #2563eb; color: #fff; font-weight: 600; }
  .spin { width: 12px; height: 12px; border: 2px solid #2563eb; border-right-color: transparent; border-radius: 50%; animation: s .7s linear infinite; }
  @keyframes s { to { transform: rotate(360deg); } }
  .err { position: absolute; z-index: 4; left: 8px; right: 8px; bottom: 8px; padding: 5px 8px; border-radius: 6px; background: #fde8e8; color: #9b1c1c; font-size: 12px; pointer-events: auto; }
  .marks { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; overflow: hidden; }
  .chips { position: absolute; z-index: 4; right: 6px; top: 36px; max-width: 72%; display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 4px; pointer-events: auto; }
  .chip { display: inline-flex; align-items: stretch; max-width: 220px; border: 1px solid #d1d5db; border-radius: 6px; background: rgba(255,255,255,.95); overflow: hidden; }
  .chip button { border: 0; border-radius: 0; background: transparent; padding: 2px 6px; font-weight: 500; font-size: 11.5px; }
  .chip [data-tog] { display: inline-flex; align-items: center; gap: 5px; min-width: 0; }
  .chip [data-tog] span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .chip [data-more] { border-left: 1px solid #e5e7eb; color: #6b7280; padding: 2px 5px; }
  .chip.off [data-tog] { color: #9ca3af; } .chip.off [data-tog] span { text-decoration: line-through; } .chip.off svg { opacity: .35; }
  .chip.bad { border-color: #dc2626; }
  .menu { position: absolute; z-index: 6; width: 236px; padding: 9px; display: grid; gap: 7px; border: 1px solid #d1d5db; border-radius: 8px; background: #fff; color: #1f2937; font-size: 12px; box-shadow: 0 8px 26px rgba(0,0,0,.22); pointer-events: auto; }
  .menu label { display: grid; gap: 2px; color: #6b7280; font-weight: 600; font-size: 11px; }
  .menu input[type=text], .menu input[type=number], .menu select { width: 100%; padding: 3px 6px; border: 1px solid #d1d5db; border-radius: 5px; background: #fff; color: #111827; font-size: 12px; }
  .menu .sw { display: flex; flex-wrap: wrap; gap: 3px; align-items: center; }
  .menu .sw button { width: 19px; height: 19px; padding: 0; border-radius: 4px; border: 2px solid transparent; }
  .menu .sw button.on { border-color: #111827; }
  .menu .sw input { width: 24px; height: 21px; padding: 0; border: 0; background: none; }
  .menu .two { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 5px; }
  .menu summary { cursor: pointer; color: #6b7280; font-weight: 600; font-size: 11px; }
  .menu .warn { color: #b91c1c; font-size: 11.5px; }
  .menu .del { color: #b91c1c; justify-self: start; }`;
  const views = [];
  let capture = null;                                   // while set, Lab.sendToReport only hands over what it was given
  let viewTimer = 0;
  let viewClock = 0;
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

  // Reference curves of this module's environment, per figure id (sdk/python/laboverlay.py).
  const REF_COLORS = ['#D55E00', '#009E73', '#CC79A7', '#E69F00', '#56B4E9', '#7B3294', '#000000', '#A6761D'];
  const refState = { mod: '', curves: {}, ready: null };
  const overlayUrl = (mod, what) => `/api/modules/${encodeURIComponent(mod)}/overlay/${what}`;
  function loadRefs(force) {
    const mod = moduleOf({});
    if (!mod) return Promise.resolve({});
    if (!force && refState.ready && refState.mod === mod) return refState.ready;
    refState.mod = mod;
    refState.ready = hub('POST', overlayUrl(mod, 'load'), {}).then((j) => {
      refState.curves = j.curves || {};
      return refState.curves;
    }).catch(() => {                                    // the graph works without them
      refState.curves = {};
      return refState.curves;
    });
    return refState.ready;
  }
  const refsOf = (item) => (item && refState.curves[item]) || [];
  async function saveRefs(item, curves) {
    const mod = moduleOf({});
    if (curves.length) refState.curves[item] = curves;
    else delete refState.curves[item];
    viewsChanged(true);
    const j = await hub('POST', overlayUrl(mod, 'save'), { figure: item, curves });
    if (j.curves && j.curves.length) refState.curves[item] = j.curves;
    else delete refState.curves[item];
    return j.curves || [];
  }
  const factors = new Map();
  function factor(from, to) {
    const a = String(from || '').trim(), b = String(to || '').trim();
    if (!a || !b || a === b) return Promise.resolve({ scale: 1, offset: 0, ok: true });
    const k = `${a}|${b}`;
    if (!factors.has(k)) factors.set(k, hub('POST', overlayUrl(moduleOf({}), 'factor'), { from: a, to: b }).catch(() => ({ scale: 1, offset: 0, ok: false })));
    return factors.get(k);
  }

  // Input on the customised figure goes to the module's plot, at the same data position. Those events are not real
  // pointers, so a plot taking "capture" of one would throw and steal the real one.
  let forwarding = 0, captureWrapped = false;
  function wrapCapture() {
    if (captureWrapped) return;
    captureWrapped = true;
    const set = Element.prototype.setPointerCapture, rel = Element.prototype.releasePointerCapture;
    Element.prototype.setPointerCapture = function (id) { return forwarding > 0 ? undefined : set.call(this, id); };
    Element.prototype.releasePointerCapture = function (id) { return forwarding > 0 ? undefined : rel.call(this, id); };
  }
  const share = (lim, scale, x) => (scale === 'log'
    ? (Math.log(x) - Math.log(lim[0])) / (Math.log(lim[1]) - Math.log(lim[0]))
    : (x - lim[0]) / (lim[1] - lim[0]));
  const unshare = (lim, scale, s) => (scale === 'log'
    ? Math.exp(Math.log(lim[0]) + s * (Math.log(lim[1]) - Math.log(lim[0])))
    : lim[0] + s * (lim[1] - lim[0]));
  const axesOf = (v) => (v.geo && v.geo.axes) || [];
  /** The figure's axes that is the module's plot; -1 when the figure shows another quantity there (the figure then zooms by itself). */
  const mainAxis = (v) => {
    const L = v.cfg.live;
    if (!L) return -1;
    const i = L.axis || 0, a = axesOf(v)[i];
    return a && L.link && !L.link(a) ? -1 : i;
  };
  /** figure value = plot value * k, per axis (the same quantity in another unit, e.g. N and MPa). */
  const linkOf = (v) => {
    const L = v.cfg.live, a = axesOf(v)[mainAxis(v)];
    return (L && L.link && a && L.link(a)) || { x: 1, y: 1 };
  };
  /** The axes references are converted to: those of the customised figure, else those of the module's own plot. */
  function axesNow(v, info) {
    const L = v.cfg.live;
    if (v.styled && !v.plain.has(v.item) && axesOf(v).length) return axesOf(v);
    return (info || []).map((a, i) => (a ? { ...a, ...(L && L.units ? L.units(i) || {} : {}) } : a));
  }
  const sameBox = (a, b) => !!a && !!b && a.box.every((n, i) => Math.abs(n - b.box[i]) < 1e-3);
  /** Screen position -> data of axes i of the figure. */
  function toData(v, i, cx, cy) {
    const a = axesOf(v)[i], r = v.img.getBoundingClientRect();
    const fx = (cx - r.left) / r.width, fy = (cy - r.top) / r.height;
    return [unshare(a.xlim, a.xscale, (fx - a.box[0]) / (a.box[2] - a.box[0])), unshare(a.ylim, a.yscale, (a.box[3] - fy) / (a.box[3] - a.box[1]))];
  }
  /** Data of axes i -> screen position on the figure. */
  function toScreen(v, i, x, y) {
    const a = axesOf(v)[i], r = v.img.getBoundingClientRect();
    return [r.left + r.width * (a.box[0] + share(a.xlim, a.xscale, x) * (a.box[2] - a.box[0])),
      r.top + r.height * (a.box[3] - share(a.ylim, a.yscale, y) * (a.box[3] - a.box[1]))];
  }
  function axesAt(v, cx, cy) {
    const r = v.img.getBoundingClientRect(), fx = (cx - r.left) / r.width, fy = (cy - r.top) / r.height, list = axesOf(v);
    const hit = (a) => !!a && fx >= a.box[0] && fx <= a.box[2] && fy >= a.box[1] && fy <= a.box[3];
    const main = mainAxis(v);
    return main >= 0 && hit(list[main]) ? main : list.findIndex(hit);
  }
  function legendAtPoint(v, cx, cy) {
    const r = v.img.getBoundingClientRect(), fx = (cx - r.left) / r.width, fy = (cy - r.top) / r.height;
    for (const [k, b] of Object.entries((v.geo && v.geo.legends) || {})) {
      if (b && fx >= b[0] && fx <= b[2] && fy >= b[1] && fy <= b[3]) return k;
    }
    return null;
  }
  function forward(v, type, e, at) {
    const L = v.cfg.live, base = {
      bubbles: true, cancelable: true, composed: true, view: window, clientX: at[0], clientY: at[1], screenX: e.screenX, screenY: e.screenY,
      button: e.button, buttons: e.buttons, ctrlKey: e.ctrlKey, shiftKey: e.shiftKey, altKey: e.altKey, metaKey: e.metaKey,
    };
    const ev = type === 'wheel' ? new WheelEvent(type, { ...base, deltaX: e.deltaX, deltaY: e.deltaY, deltaZ: e.deltaZ, deltaMode: e.deltaMode })
      : type.startsWith('pointer') ? new PointerEvent(type, { ...base, pointerId: e.pointerId, pointerType: e.pointerType, isPrimary: e.isPrimary })
        : new MouseEvent(type, base);
    forwarding++;
    try {
      L.el.dispatchEvent(ev);
    } finally {
      forwarding--;
    }
  }
  /** Where the module's plot has the data under this screen position of the figure. */
  function nativePoint(v, cx, cy) {
    const L = v.cfg.live, i = mainAxis(v);
    const [x, y] = toData(v, i, cx, cy), k = linkOf(v);
    return L.toClient(x / k.x, y / k.y, i);
  }
  /** Before a gesture: the module's plot takes the range of the figure, so zooming goes on from what is seen. */
  function alignNative(v) {
    const L = v.cfg.live, a = axesOf(v)[mainAxis(v)];
    if (!L || !L.setView || !a) return;
    const now = L.view && L.view();
    const k = linkOf(v), want = { x0: a.xlim[0] / k.x, x1: a.xlim[1] / k.x, y0: a.ylim[0] / k.y, y1: a.ylim[1] / k.y };
    const near = (p, q, span) => Math.abs(p - q) <= Math.abs(span) * 0.004;
    const dx = want.x1 - want.x0, dy = want.y1 - want.y0;
    if (now && near(now.x0, want.x0, dx) && near(now.x1, want.x1, dx) && (L.yfit || (near(now.y0, want.y0, dy) && near(now.y1, want.y1, dy)))) return;
    L.setView(want);
    const after = L.view && L.view();
    v.nat = after ? JSON.stringify(after) : '';
  }
  /** y range of the drawn curves of axes j inside the x range (a plot whose y always fits what is visible). */
  function fitY(v, j, x0, x1) {
    const lo = Math.min(x0, x1), hi = Math.max(x0, x1);
    let min = Infinity, max = -Infinity;
    for (const s of (v.geo && v.geo.series) || []) {
      if (s.ax !== j) continue;
      for (let k = 0; k < s.x.length; k++) {
        if (s.x[k] < lo || s.x[k] > hi) continue;
        if (s.y[k] < min) min = s.y[k];
        if (s.y[k] > max) max = s.y[k];
      }
    }
    if (!(max > min)) return null;
    const pad = (max - min) * 0.05;
    return [min - pad, max + pad];
  }
  function zoomFromNative(v, now) {
    const L = v.cfg.live, i = mainAxis(v), k = linkOf(v), xlim = [now.x0 * k.x, now.x1 * k.x];
    if (!L.yfit) {
      v.zoom = { ...v.zoom, [i]: { xlim, ...(now.y0 !== undefined ? { ylim: [now.y0 * k.y, now.y1 * k.y] } : {}) } };
      return;
    }
    const list = axesOf(v), next = { ...v.zoom };
    list.forEach((a, j) => {
      if (j !== i && !sameBox(a, list[i])) return;
      const y = fitY(v, j, xlim[0], xlim[1]);
      next[j] = { xlim, ...(y ? { ylim: y } : {}) };
    });
    if (!list.length) next[i] = { xlim };
    v.zoom = next;
  }
  function styleWithView(v, style) {
    if (!Object.keys(v.zoom).length) return style;
    const axes = (style.axes || []).map((a) => ({ ...a }));
    for (const [k, w] of Object.entries(v.zoom)) {
      while (axes.length <= +k) axes.push({});
      if (w.xlim) axes[k].xlim = w.xlim;
      if (w.ylim) axes[k].ylim = w.ylim;
    }
    return { ...style, axes };
  }
  /** Canvas over the figure at device resolution, cleared. */
  function fxContext(v) {
    const dpr = window.devicePixelRatio || 1, w = v.pic.clientWidth, h = v.pic.clientHeight, c = v.fx;
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
      c.width = Math.round(w * dpr);
      c.height = Math.round(h * dpr);
      c.style.width = `${w}px`;
      c.style.height = `${h}px`;
    }
    const g = c.getContext('2d');
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    return g;
  }
  /** Until the real drawing is back: the part of the old picture that the new range shows, inside its axes. */
  function ghost(v) {
    if (!v.geo || !v.img.naturalWidth) return;
    const g = fxContext(v), r = v.img.getBoundingClientRect(), p = v.pic.getBoundingClientRect();
    const W = v.img.naturalWidth, H = v.img.naturalHeight;
    for (const [k, w] of Object.entries(v.zoom)) {
      const a = axesOf(v)[k];
      if (!a || a.xscale === 'log' || a.yscale === 'log') continue;
      const xl = w.xlim || a.xlim, yl = w.ylim || a.ylim;
      if (xl.every((n, i) => n === a.xlim[i]) && yl.every((n, i) => n === a.ylim[i])) continue;
      const bw = a.box[2] - a.box[0], bh = a.box[3] - a.box[1];
      const sx0 = (a.box[0] + share(a.xlim, 'linear', xl[0]) * bw) * W, sx1 = (a.box[0] + share(a.xlim, 'linear', xl[1]) * bw) * W;
      const sy0 = (a.box[3] - share(a.ylim, 'linear', yl[1]) * bh) * H, sy1 = (a.box[3] - share(a.ylim, 'linear', yl[0]) * bh) * H;
      const dx = r.left - p.left + a.box[0] * r.width, dy = r.top - p.top + a.box[1] * r.height, dw = bw * r.width, dh = bh * r.height;
      if (!(sx1 > sx0) || !(sy1 > sy0)) continue;
      g.save();
      g.beginPath();
      g.rect(dx, dy, dw, dh);
      g.clip();
      g.fillStyle = '#fff';
      g.fillRect(dx, dy, dw, dh);
      g.drawImage(v.img, sx0, sy0, sx1 - sx0, sy1 - sy0, dx, dy, dw, dh);
      g.restore();
    }
  }
  /** While a tool draws on the module's canvas (a selection, a region): that canvas, in the place of the axes. */
  function mirrorNative(v) {
    const L = v.cfg.live, src = L.canvas ? L.canvas() : L.el, a = axesOf(v)[mainAxis(v)];
    if (!a || !src || src.tagName !== 'CANVAS' || !src.width) return;
    const cr = src.getBoundingClientRect(), kx = src.width / cr.width, ky = src.height / cr.height;
    const q = linkOf(v), p0 = L.toClient(a.xlim[0] / q.x, a.ylim[1] / q.y, mainAxis(v)), p1 = L.toClient(a.xlim[1] / q.x, a.ylim[0] / q.y, mainAxis(v));
    const sx = (Math.min(p0[0], p1[0]) - cr.left) * kx, sy = (Math.min(p0[1], p1[1]) - cr.top) * ky;
    const sw = Math.abs(p1[0] - p0[0]) * kx, sh = Math.abs(p1[1] - p0[1]) * ky;
    if (!(sw > 0) || !(sh > 0)) return;
    const g = fxContext(v), r = v.img.getBoundingClientRect(), p = v.pic.getBoundingClientRect();
    const dx = r.left - p.left + a.box[0] * r.width, dy = r.top - p.top + a.box[1] * r.height;
    g.drawImage(src, sx, sy, sw, sh, dx, dy, (a.box[2] - a.box[0]) * r.width, (a.box[3] - a.box[1]) * r.height);
  }
  const clearFx = (v) => fxContext(v);
  function hideHover(v) {
    v.hx.hidden = v.hy.hidden = v.dot.hidden = v.tip.hidden = true;
  }
  const fmtNum = (n) => (Number.isFinite(n) ? Number(n).toLocaleString(uiLang() === 'en' ? 'en-GB' : 'de-CH', { maximumSignificantDigits: 5 }) : '–');
  function hover(v, e) {
    const now = performance.now();
    if (now - v.hoverAt < 28) return;
    v.hoverAt = now;
    const i = axesAt(v, e.clientX, e.clientY);
    if (i < 0) return hideHover(v);
    const list = axesOf(v), a = list[i], p = v.pic.getBoundingClientRect(), r = v.img.getBoundingClientRect();
    v.hx.style.cssText = `left:${e.clientX - p.left}px;top:${r.top - p.top + a.box[1] * r.height}px;height:${(a.box[3] - a.box[1]) * r.height}px`;
    v.hy.style.cssText = `top:${e.clientY - p.top}px;left:${r.left - p.left + a.box[0] * r.width}px;width:${(a.box[2] - a.box[0]) * r.width}px`;
    v.hx.hidden = v.hy.hidden = false;
    const [dx, dy] = toData(v, i, e.clientX, e.clientY);
    let best = null;
    for (const s of (v.geo && v.geo.series) || []) {
      if (!sameBox(list[s.ax], a)) continue;
      const ax = list[s.ax];
      const X0 = r.left + r.width * ax.box[0], XW = r.width * (ax.box[2] - ax.box[0]);
      const Y1 = r.top + r.height * ax.box[3], YH = r.height * (ax.box[3] - ax.box[1]);
      for (let k = 0; k < s.x.length; k++) {
        const px = X0 + share(ax.xlim, ax.xscale, s.x[k]) * XW, py = Y1 - share(ax.ylim, ax.yscale, s.y[k]) * YH;
        if (px < X0 || px > X0 + XW || py > Y1 || py < Y1 - YH) continue;
        const d = (px - e.clientX) ** 2 + (py - e.clientY) ** 2;
        if (!best || d < best.d) best = { d, s, k, px, py, ax };
      }
    }
    const near = best && best.d <= 28 * 28;
    if (near) {
      v.dot.style.cssText = `left:${best.px - p.left}px;top:${best.py - p.top}px;background:${best.s.color}`;
      v.dot.hidden = false;
    } else v.dot.hidden = true;
    const un = (u) => (u ? ` ${u}` : '');
    v.tip.innerHTML = near
      ? `<i style="background:${esc(best.s.color)}"></i>${best.s.label ? `${esc(best.s.label)}<br>` : ''}${esc(fmtNum(best.s.x[best.k]))}${esc(un(best.ax.xunit))} · <b>${esc(fmtNum(best.s.y[best.k]))}${esc(un(best.ax.yunit))}</b>`
      : `${esc(fmtNum(dx))}${esc(un(a.xunit))} · ${esc(fmtNum(dy))}${esc(un(a.yunit))}`;
    v.tip.hidden = false;
    const tw = v.tip.offsetWidth, th = v.tip.offsetHeight;
    let tx0 = e.clientX - p.left + 12, ty0 = e.clientY - p.top + 12;
    if (tx0 + tw > p.width - 2) tx0 = e.clientX - p.left - tw - 10;
    if (ty0 + th > p.height - 2) ty0 = e.clientY - p.top - th - 10;
    v.tip.style.left = `${Math.max(2, tx0)}px`;
    v.tip.style.top = `${Math.max(2, ty0)}px`;
  }
  const redrawSoon = (v) => {
    clearTimeout(v.redrawTimer);
    v.redrawTimer = setTimeout(() => paintView(v, true), 170);
  };
  /** A figure's range changed by the built-in zoom of a plot without a live adapter, or of a second panel. */
  function zoomLocal(v, i, cx, cy, k) {
    const a = axesOf(v)[i], cur = v.zoom[i] || {};
    const [px, py] = toData(v, i, cx, cy);
    const scale = (l, s, c) => (s === 'log'
      ? l.map((n) => Math.exp(Math.log(c) + (Math.log(n) - Math.log(c)) * k))
      : l.map((n) => c + (n - c) * k));
    v.zoom = { ...v.zoom, [i]: { xlim: scale(cur.xlim || a.xlim, a.xscale, px), ylim: scale(cur.ylim || a.ylim, a.yscale, py) } };
    ghost(v);
    redrawSoon(v);
  }
  /** The legend, dragged on the customised figure, is stored with the customisation. */
  function dropLegend(v, k, dx, dy) {
    const b = v.geo.legends[k], a = axesOf(v)[k], r = v.img.getBoundingClientRect();
    if (!b || !a) return;
    const sx = dx / r.width, sy = dy / r.height;
    const below = (b[1] + b[3]) / 2 + sy > a.box[3];
    const lim = (n) => Math.round(Math.min(2.5, Math.max(-1.5, n)) * 1000) / 1000;
    const at = below ? 'below' : [lim((b[0] + sx - a.box[0]) / (a.box[2] - a.box[0] || 1)), lim((a.box[3] - (b[1] + sy)) / (a.box[3] - a.box[1] || 1))];
    const mod = moduleOf({}), all = allStyles(mod);
    if (!v.key) return;
    const set = all[v.key] = all[v.key] || {}, st = set[v.item] = set[v.item] || {};
    st.legend = { ...(st.legend || {}), at: { ...((st.legend && st.legend.at) || {}), [k]: at } };
    store.set(stylesKey(mod), JSON.stringify(all));
    viewsChanged(true);
  }
  /** Pointer, wheel and keys on the customised figure. */
  function bindSurface(v) {
    const pic = v.pic;
    let g = null, toolUntil = 0;
    const isTool = () => (g && g.kind === 'tool') || performance.now() < toolUntil;
    pic.addEventListener('pointerdown', (e) => {
      closeRefMenu(v);
      if (!v.geo) return;
      const leg = e.button === 0 ? legendAtPoint(v, e.clientX, e.clientY) : null;
      const i = axesAt(v, e.clientX, e.clientY);
      if (leg !== null) g = { kind: 'legend', k: leg, x: e.clientX, y: e.clientY };
      else if (v.cfg.live && i === mainAxis(v) && !(v.cfg.live.localTool && v.cfg.live.localTool(e))) {
        wrapCapture();
        alignNative(v);
        g = { kind: 'tool', x: e.clientX, y: e.clientY, view: v.nat };
        hideHover(v);
        forward(v, 'pointerdown', e, nativePoint(v, e.clientX, e.clientY));
      } else if (i >= 0) {
        const own = v.cfg.live && v.cfg.live.localTool ? v.cfg.live.localTool(e) : false;
        g = { kind: e.button === 1 || e.shiftKey || own === 'pan' ? 'pan' : 'box', i, x: e.clientX, y: e.clientY, from: v.zoom[i] || { xlim: axesOf(v)[i].xlim, ylim: axesOf(v)[i].ylim } };
        hideHover(v);
      } else return;
      pic.classList.toggle('grab', g.kind === 'pan');
      pic.classList.toggle('move', g.kind === 'legend');
      try { pic.setPointerCapture(e.pointerId); } catch { /* already gone */ }
    });
    pic.addEventListener('pointermove', (e) => {
      if (!v.geo) return;
      if (!g) {
        const i = axesAt(v, e.clientX, e.clientY);
        pic.classList.toggle('move', legendAtPoint(v, e.clientX, e.clientY) !== null);
        hover(v, e);
        if (v.cfg.live && i === mainAxis(v)) {
          forward(v, 'pointermove', e, nativePoint(v, e.clientX, e.clientY));
          v.over = true;
          if (v.cfg.live.mirror && v.cfg.live.mirror()) {     // e.g. a polygon being clicked point by point
            mirrorNative(v);
            v.mirrored = true;
          } else if (v.mirrored) {
            v.mirrored = false;
            clearFx(v);
          }
        } else if (v.over) {
          v.over = false;
          v.cfg.live.el.dispatchEvent(new MouseEvent('mouseleave'));
        }
        return;
      }
      const p = pic.getBoundingClientRect();
      if (g.kind === 'tool') {
        forward(v, 'pointermove', e, nativePoint(v, e.clientX, e.clientY));
        const moved = Math.hypot(e.clientX - g.x, e.clientY - g.y) > 3, viewMoved = v.nat !== g.view;
        const L = v.cfg.live;
        if (moved && !viewMoved && L.mirror && L.mirror()) mirrorNative(v);
        if (moved && !viewMoved && L.band && L.band()) {
          v.band.style.cssText = `left:${Math.min(g.x, e.clientX) - p.left}px;top:${Math.min(g.y, e.clientY) - p.top}px;width:${Math.abs(e.clientX - g.x)}px;height:${Math.abs(e.clientY - g.y)}px`;
          v.band.hidden = false;
        } else v.band.hidden = true;
      } else if (g.kind === 'legend') {
        const b = v.geo.legends[g.k], r = v.img.getBoundingClientRect();
        if (b) {
          v.band.style.cssText = `left:${r.left - p.left + b[0] * r.width + e.clientX - g.x}px;top:${r.top - p.top + b[1] * r.height + e.clientY - g.y}px;width:${(b[2] - b[0]) * r.width}px;height:${(b[3] - b[1]) * r.height}px`;
          v.band.hidden = false;
        }
      } else if (g.kind === 'box') {
        v.band.style.cssText = `left:${Math.min(g.x, e.clientX) - p.left}px;top:${Math.min(g.y, e.clientY) - p.top}px;width:${Math.abs(e.clientX - g.x)}px;height:${Math.abs(e.clientY - g.y)}px`;
        v.band.hidden = false;
      } else if (g.kind === 'pan') {
        const a = axesOf(v)[g.i], r = v.img.getBoundingClientRect();
        const sx = (e.clientX - g.x) / (r.width * (a.box[2] - a.box[0])), sy = (e.clientY - g.y) / (r.height * (a.box[3] - a.box[1]));
        const move = (l, s, d) => (s === 'log'
          ? l.map((n) => Math.exp(Math.log(n) - d * (Math.log(l[1]) - Math.log(l[0]))))
          : l.map((n) => n - d * (l[1] - l[0])));
        v.zoom = { ...v.zoom, [g.i]: { xlim: move(g.from.xlim, a.xscale, sx), ylim: move(g.from.ylim, a.yscale, -sy) } };
        ghost(v);
        redrawSoon(v);
      }
    });
    const finish = (e, cancelled) => {
      if (!g) return;
      const was = g;
      g = null;
      pic.classList.remove('grab', 'move');
      v.band.hidden = true;
      if (was.kind === 'tool') {
        toolUntil = performance.now() + 450;
        forward(v, cancelled ? 'pointercancel' : 'pointerup', e, nativePoint(v, e.clientX, e.clientY));
        clearFx(v);
        setTimeout(() => viewsChanged(), 60);           // a tool may have changed what the figure shows
      } else if (!cancelled && was.kind === 'legend') {
        if (Math.hypot(e.clientX - was.x, e.clientY - was.y) > 3) dropLegend(v, was.k, e.clientX - was.x, e.clientY - was.y);
      } else if (!cancelled && was.kind === 'box' && Math.abs(e.clientX - was.x) > 4 && Math.abs(e.clientY - was.y) > 4) {
        const [ax, ay] = toData(v, was.i, was.x, was.y), [bx, by] = toData(v, was.i, e.clientX, e.clientY), a = axesOf(v)[was.i];
        const order = (p, q, l) => ((l[1] > l[0]) === (q > p) ? [p, q] : [q, p]);
        v.zoom = { ...v.zoom, [was.i]: { xlim: order(ax, bx, a.xlim), ylim: order(ay, by, a.ylim) } };
        ghost(v);
        redrawSoon(v);
      }
    };
    pic.addEventListener('pointerup', (e) => finish(e, false));
    pic.addEventListener('pointercancel', (e) => finish(e, true));
    pic.addEventListener('pointerleave', () => {
      if (!g) hideHover(v);
    });
    for (const t of ['mousedown', 'mousemove', 'mouseup', 'click', 'contextmenu']) {
      pic.addEventListener(t, (e) => {
        if (!v.geo || !v.cfg.live || (g && g.kind !== 'tool')) return;
        if (t === 'mousemove' ? axesAt(v, e.clientX, e.clientY) !== mainAxis(v) && !(g && g.kind === 'tool') : !isTool() && axesAt(v, e.clientX, e.clientY) !== mainAxis(v)) return;
        if (t === 'contextmenu') e.preventDefault();
        forward(v, t, e, nativePoint(v, e.clientX, e.clientY));
      });
    }
    pic.addEventListener('dblclick', (e) => {
      if (!v.geo) return;
      const i = axesAt(v, e.clientX, e.clientY);
      if (v.cfg.live && i === mainAxis(v)) {
        const before = v.nat, keep = v.cfg.live.keepDblclick && v.cfg.live.keepDblclick();   // the tool uses the double click itself
        forward(v, 'dblclick', e, nativePoint(v, e.clientX, e.clientY));
        pollView(v);
        if (v.nat === before && Object.keys(v.zoom).length && !keep) {
          v.zoom = {};                                  // the plot was at its full range: back to the customised one
          clearFx(v);
          paintView(v, true);
        }
        return;
      }
      if (Object.keys(v.zoom).length) {
        v.zoom = {};
        clearFx(v);
        paintView(v, true);
      }
    });
    pic.addEventListener('wheel', (e) => {
      e.preventDefault();
      if (!v.geo) return;
      const i = axesAt(v, e.clientX, e.clientY);
      if (i < 0) return;
      if (v.cfg.live && i === mainAxis(v) && !v.cfg.live.localWheel) {
        wrapCapture();
        alignNative(v);
        forward(v, 'wheel', e, nativePoint(v, e.clientX, e.clientY));
        pollView(v);
      } else zoomLocal(v, i, e.clientX, e.clientY, e.deltaY < 0 ? 1 / 1.2 : 1.2);
    }, { passive: false });
  }

  // ---- reference curves on the module's own plot, and their switches
  async function axesInfo(v) {
    const sig = JSON.stringify([v.item, v.cfg.state ? v.cfg.state() : 0]);
    if (v.info && v.infoSig === sig) return v.info;
    const opts = reportOpts(v);
    if (!opts) return [];
    const scope = v.cfg.scope ? v.cfg.scope() : opts.scopes && opts.scopes[0] && opts.scopes[0].id;
    const lang = uiLang(), item = v.item;
    const out = await opts.build({
      scope, lang, include: Object.fromEntries((opts.include || []).map((c) => [c.id, true])), title: titleOf(opts, scope, lang),
      view: { preview: { item, svg: false, dpi: 40, live: true } },
    });
    const it = out && (out.items || []).find((i) => i.kind === 'figure' && i.id === item);
    if (item !== v.item) return [];
    v.info = (it && it.live && it.live.axes) || [];
    v.infoSig = sig;
    return v.info;
  }
  /** Unit conversion of every curve to its axis. A curve that cannot be converted is not drawn, and its chip says why. */
  async function prepRefs(v) {
    const item = v.item, curves = refsOf(item);
    if (!curves.length) return;
    let info = [];
    try {
      info = await axesInfo(v);
    } catch {
      return;
    }
    const conv = new Map(), now = axesNow(v, info);
    await Promise.all(curves.map(async (c) => {
      const a = now[c.ax] || now[0] || {};
      const [x, y] = await Promise.all([factor(c.xunit, a.xunit), factor(c.yunit, a.yunit)]);
      conv.set(c.id, {
        x, y,
        bad: !x.ok ? tx('rfBad', { a: c.xunit, b: a.xunit }) : !y.ok ? tx('rfBad', { a: c.yunit, b: a.yunit }) : '',
      });
    }));
    if (item !== v.item) return;
    v.conv = conv;
    drawChips(v);
    drawRefs(v);
  }
  const DASH = { '-': [], '--': [6, 3.5], '-.': [7, 3, 1.6, 3], ':': [1.6, 2.6] };
  function drawRefs(v) {
    const c = v.refs, L = v.cfg.live, curves = refsOf(v.item).filter((r) => r.on !== false);
    if (!L || v.custom || !curves.length || !v.host.getClientRects().length) {
      c.hidden = true;
      return;
    }
    const box = v.host.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    if (c.width !== Math.round(box.width * dpr) || c.height !== Math.round(box.height * dpr)) {
      c.width = Math.round(box.width * dpr);
      c.height = Math.round(box.height * dpr);
      c.style.width = `${box.width}px`;
      c.style.height = `${box.height}px`;
    }
    c.hidden = false;
    const g = c.getContext('2d');
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, box.width, box.height);
    let r;
    try {
      r = L.rect();
    } catch {
      return;
    }
    if (!r) return;
    g.save();
    g.beginPath();
    g.rect(r.l - box.left, r.t - box.top, r.r - r.l, r.b - r.t);
    g.clip();
    for (const cv of curves) {
      const k = v.conv.get(cv.id);
      if (!k || k.bad) continue;
      g.strokeStyle = cv.color;
      g.lineWidth = Math.max(1, (cv.lw || 1.4) * 1.1);
      g.setLineDash(DASH[cv.ls] || []);
      g.beginPath();
      let pen = false;
      for (let n = 0; n < cv.x.length; n++) {
        if (cv.x[n] === null || cv.y[n] === null) {
          pen = false;
          continue;
        }
        const x = cv.x[n] * k.x.scale + k.x.offset + (cv.xshift || 0);
        const y = cv.y[n] * (cv.yscale ?? 1) * k.y.scale + k.y.offset + (cv.yshift || 0);
        const pt = L.toClient(x, y, cv.ax);
        if (!pt || !Number.isFinite(pt[0]) || !Number.isFinite(pt[1])) {
          pen = false;
          continue;
        }
        if (pen) g.lineTo(pt[0] - box.left, pt[1] - box.top);
        else g.moveTo(pt[0] - box.left, pt[1] - box.top);
        pen = true;
      }
      g.stroke();
    }
    g.restore();
  }
  function swatch(c, off) {
    const d = (DASH[c.ls] || []).join(' ');
    return `<svg width="22" height="8" viewBox="0 0 22 8" aria-hidden="true"${off ? ' opacity=".35"' : ''}><line x1="0" y1="4" x2="22" y2="4" stroke="${esc(c.color)}" stroke-width="2.4"${d ? ` stroke-dasharray="${d}"` : ''}/></svg>`;
  }
  function drawChips(v) {
    const curves = refsOf(v.item);
    v.chips.hidden = !v.item || !curves.length;
    if (v.chips.hidden) {
      v.chips.innerHTML = '';
      return;
    }
    const rows = curves.map((c) => {
      const on = c.on !== false, k = v.conv.get(c.id), bad = k && k.bad;
      return `<span class="chip ${on ? '' : 'off'} ${bad ? 'bad' : ''}" data-id="${esc(c.id)}"><button type="button" data-tog aria-pressed="${on}" title="${esc(bad || tx(on ? 'rfHide' : 'rfShow'))}">${swatch(c, !on)}<span>${esc(c.name)}</span></button><button type="button" data-more aria-haspopup="true" aria-label="${esc(tx('rfMenu'))}" title="${esc(tx('rfMenu'))}">⋯</button></span>`;
    }).join('');
    const fit = curves.some((c) => c.on !== false) ? `<button type="button" data-fit title="${esc(tx('rfFitT'))}">${esc(tx('rfFit'))}</button>` : '';
    v.chips.innerHTML = rows + fit;
  }
  function closeRefMenu(v) {
    if (v.menu) {
      v.menu.remove();
      v.menu = null;
    }
  }
  function changeRef(v, id, patch, save = true) {
    const list = refsOf(v.item).map((c) => (c.id === id ? { ...c, ...patch } : c));
    refState.curves[v.item] = list;
    drawChips(v);
    drawRefs(v);
    clearTimeout(v.refTimer);
    v.refTimer = setTimeout(() => (save ? saveRefs(v.item, list).catch((e) => showRefError(v, e)) : viewsChanged(true)), save ? 260 : 120);
  }
  function showRefError(v, e) {
    v.err.textContent = e.message || String(e);
    v.err.hidden = false;
  }
  function openRefMenu(v, id, anchor) {
    closeRefMenu(v);
    const c = refsOf(v.item).find((r) => r.id === id);
    if (!c) return;
    const k = v.conv.get(id);
    const m = document.createElement('div');
    m.className = 'menu';
    m.setAttribute('role', 'dialog');
    m.setAttribute('aria-label', tx('rfMenu'));
    const lineName = { '--': tx('rfDash'), '-.': tx('rfDashDot'), ':': tx('rfDot'), '-': tx('rfSolid') };
    m.innerHTML = `${k && k.bad ? `<div class="warn">${esc(k.bad)}</div>` : ''}
      <label>${esc(tx('rfName'))}<input type="text" data-f="name" maxlength="120" value="${esc(c.name)}"></label>
      <div><label>${esc(tx('rfColor'))}</label><div class="sw">${REF_COLORS.map((x) => `<button type="button" data-col="${x}" class="${x.toLowerCase() === c.color.toLowerCase() ? 'on' : ''}" style="background:${x}" aria-label="${x}"></button>`).join('')}<input type="color" data-f="color" value="${esc(c.color)}" aria-label="${esc(tx('rfColor'))}"></div></div>
      <label>${esc(tx('rfLine'))}<select data-f="ls">${Object.entries(lineName).map(([x, n]) => `<option value="${x}" ${x === c.ls ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select></label>
      <details><summary>${esc(tx('rfAdjust'))}</summary><div class="two" style="margin-top:5px">
        <label>${esc(tx('rfXs'))}<input type="number" step="any" data-f="xshift" value="${c.xshift ?? 0}"></label>
        <label>${esc(tx('rfYs'))}<input type="number" step="any" data-f="yshift" value="${c.yshift ?? 0}"></label>
        <label>${esc(tx('rfYk'))}<input type="number" step="any" data-f="yscale" value="${c.yscale ?? 1}"></label></div></details>
      ${c.source ? `<div style="color:#6b7280;font-size:11px">${esc(c.source)}</div>` : ''}
      <button type="button" class="del" data-del>${esc(tx('rfRemove'))}</button>`;
    v.sr.appendChild(m);
    const hb = v.host.getBoundingClientRect(), ab = anchor.getBoundingClientRect();
    m.style.left = `${Math.max(4, Math.min(ab.left - hb.left, hb.width - 244))}px`;
    m.style.top = `${ab.bottom - hb.top + 4}px`;
    v.menu = m;
    m.addEventListener('change', (e) => {
      const f = e.target.dataset && e.target.dataset.f;
      if (!f) return;
      let val = e.target.value;
      if (['xshift', 'yshift', 'yscale'].includes(f)) val = val === '' ? (f === 'yscale' ? 1 : 0) : Number(val);
      if (f === 'name') val = val.trim() || c.name;
      changeRef(v, id, { [f]: val });
      if (f === 'color') m.querySelectorAll('[data-col]').forEach((b) => b.classList.toggle('on', b.dataset.col.toLowerCase() === String(val).toLowerCase()));
    });
    m.addEventListener('click', (e) => {
      const col = e.target.dataset && e.target.dataset.col;
      if (col) {
        changeRef(v, id, { color: col });
        m.querySelector('[data-f=color]').value = col;
        m.querySelectorAll('[data-col]').forEach((b) => b.classList.toggle('on', b === e.target));
      }
      if (e.target.closest('[data-del]')) {
        closeRefMenu(v);
        saveRefs(v.item, refsOf(v.item).filter((r) => r.id !== id)).catch((err) => showRefError(v, err));
      }
    });
    m.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        closeRefMenu(v);
        anchor.focus();
      }
    });
    const first = m.querySelector('input');
    if (first) first.focus();
  }
  /** Fit the view to the module's own range plus every reference that is on. */
  function fitRefs(v) {
    const L = v.cfg.live, curves = refsOf(v.item).filter((c) => c.on !== false);
    const main = Math.max(0, mainAxis(v));
    const nv = !v.custom && L && L.view ? L.view() : null;
    const a = nv ? { xlim: [nv.x0, nv.x1], ylim: nv.y0 !== undefined ? [nv.y0, nv.y1] : null } : axesOf(v)[main];
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    if (a && a.xlim) {
      x0 = Math.min(...a.xlim);
      x1 = Math.max(...a.xlim);
    }
    if (a && a.ylim) {
      y0 = Math.min(...a.ylim);
      y1 = Math.max(...a.ylim);
    }
    for (const c of curves) {
      const k = v.conv.get(c.id);
      if (!k || k.bad || (c.ax || 0) !== main) continue;
      c.x.forEach((vx, n) => {
        if (vx === null || c.y[n] === null) return;
        const X = vx * k.x.scale + k.x.offset + (c.xshift || 0), Y = c.y[n] * (c.yscale ?? 1) * k.y.scale + k.y.offset + (c.yshift || 0);
        x0 = Math.min(x0, X);
        x1 = Math.max(x1, X);
        y0 = Math.min(y0, Y);
        y1 = Math.max(y1, Y);
      });
    }
    if (!(x1 > x0) || !(y1 > y0)) return;
    const px = (x1 - x0) * 0.03, py = (y1 - y0) * 0.05;
    const flip = a && a.xlim && a.xlim[0] > a.xlim[1];
    const xl = flip ? [x1 + px, x0 - px] : [x0 - px, x1 + px], yl = [y0 - py, y1 + py];
    if (L && L.setView && !v.custom) {
      L.setView({ x0: xl[0], x1: xl[1], y0: yl[0], y1: yl[1] });
      pollView(v);
    }
    if (v.custom || !L || !L.setView) {                 // the module's plot takes this range with the next gesture
      v.zoom = { ...v.zoom, [main]: { xlim: xl, ylim: yl } };
      ghost(v);
      redrawSoon(v);
    }
    drawRefs(v);
  }
  async function openRefAdd(v) {
    const item = v.item;
    if (!item || v.add.disabled) return;
    const label = v.add.textContent;
    v.add.disabled = true;                              // reading the axes can take a moment
    v.add.textContent = '…';
    try {
      const [{ openOverlayAdd }, info] = await Promise.all([import('/lab/overlay.mjs'), axesInfo(v)]);
      const L = v.cfg.live;
      openOverlayAdd({
        module: moduleOf({}), lang: uiLang(), used: refsOf(item), axes: axesNow(v, info), api: hub,
        own: L && L.sources ? L.sources() : [],
        onAdd: (curves) => saveRefs(item, [...refsOf(item), ...curves]).then(() => prepRefs(v)),
      });
    } catch (e) {
      showRefError(v, e);
    } finally {
      v.add.disabled = false;
      v.add.textContent = label;
    }
  }

  function showView(v, png, geo) {
    if (png !== undefined) {
      v.custom = !!png;
      if (!png) {
        v.geo = null;
        v.png = '';
        hideHover(v);
      } else if (png !== v.png) {
        v.png = png;
        v.nextGeo = geo || null;
        v.img.src = `data:image/png;base64,${png}`;
      } else {
        v.geo = geo || v.geo;
        ghost(v);
      }
    }
    const plain = v.plain.has(v.item);
    v.pic.hidden = !v.custom;
    v.bar.hidden = !v.item;
    v.seg.hidden = v.reset.hidden = !v.styled;
    v.std.setAttribute('aria-pressed', String(plain));
    v.cus.setAttribute('aria-pressed', String(!plain));
    v.std.textContent = tx('vStd');
    v.std.title = tx('vStdT');
    v.cus.textContent = tx('vCustom');
    v.cus.title = tx('vCustomT');
    v.edit.textContent = tx('vEdit');
    v.edit.title = tx('vEditT');
    v.reset.textContent = tx('vReset');
    v.reset.title = tx('vResetT');
    v.add.hidden = v.cfg.refs === false;
    v.add.textContent = tx('vRef');
    v.add.title = tx('vRefT');
    v.pic.title = v.cfg.live ? '' : tx('vZoom');
    drawChips(v);
    drawRefs(v);
  }
  async function paintView(v, force) {
    if (v.busy) {                                       // one drawing at a time; the newest state follows
      v.again = true;
      return;
    }
    const before = v.item;
    v.item = v.cfg.figure() || '';
    if (v.item !== before) {
      v.zoom = {};
      v.nat = null;
      v.info = null;
      v.conv = new Map();
      closeRefMenu(v);
      hideHover(v);
      if (v.pic.clientWidth) clearFx(v);
    }
    await loadRefs();
    const mod = moduleOf({}), all = allStyles(mod);
    const L = v.cfg.live;
    v.err.hidden = true;
    const mine = Object.entries(all).filter(([, set]) => set && set[v.item]).map(([key, set]) => [key, set[v.item]]);
    const curves = refsOf(v.item), refsOn = curves.some((c) => c.on !== false);
    v.styled = !!(v.item && mine.length);
    const useStyle = v.styled && !v.plain.has(v.item);
    if (v.item && curves.length) prepRefs(v);
    if (!v.item || !(useStyle || (refsOn && !L))) {     // the module's plot shows it, with the references drawn over it
      v.sig = '';
      v.run++;
      v.spin.hidden = true;
      return showView(v, null);
    }
    if (!v.host.getClientRects().length) {              // hidden now: drawn when it is next shown
      v.sig = '';
      return showView(v);
    }
    const sig = JSON.stringify([v.item, v.cfg.state ? v.cfg.state() : 0, uiLang(), useStyle ? mine : 0, curves, v.zoom]);
    if (!force && sig === v.sig) return showView(v);
    v.sig = sig;
    const run = ++v.run, item = v.item;
    const opts = reportOpts(v);
    if (!opts) return showView(v, null);
    const scope = v.cfg.scope ? v.cfg.scope() : opts.scopes && opts.scopes[0] && opts.scopes[0].id;
    const lang = uiLang();
    const include = Object.fromEntries((opts.include || []).map((c) => [c.id, true]));
    const draw = (style) => {
      const st = styleWithView(v, { ...(useStyle && style ? style : {}), ...(curves.length ? { overlays: curves } : {}) });
      return opts.build({
        scope, lang, include, title: titleOf(opts, scope, lang),
        view: { preview: { item, svg: false, dpi: 200, live: true }, ...(Object.keys(st).length ? { styles: { [item]: st } } : {}) },
      });
    };
    v.busy = true;
    v.spin.hidden = false;
    try {
      let out = await draw(v.key && all[v.key] ? all[v.key][item] : null);
      if (run !== v.run) return;
      if (!out || out.error) throw new Error((out && out.error) || tx('nothing'));
      const key = styleSet(opts, scope, out), style = (all[key] || {})[item];
      const known = v.key === key;
      v.key = key;
      if (useStyle && !style) {                         // customised for another measurement, not this one
        v.styled = false;
        if (!(refsOn && !L)) return showView(v, null);
      }
      if (!known && style && useStyle) {                // the first drawing could not know which measurement this is
        out = await draw(style);
        if (run !== v.run) return;
        if (!out || out.error) throw new Error((out && out.error) || tx('nothing'));
      }
      const it = (out.items || []).find((i) => i.kind === 'figure' && i.id === item);
      showView(v, (it && out.files && out.files[it.preview]) || null, it && it.live);
    } catch (e) {
      if (run !== v.run) return;
      v.sig = '';
      showView(v, null);
      v.err.textContent = tx('vErr', { e: e.message || String(e) });
      v.err.hidden = false;
    } finally {
      v.busy = false;
      if (run === v.run) v.spin.hidden = true;
      if (v.again) {
        v.again = false;
        paintView(v, true);
      }
    }
  }
  function viewsChanged(force) {
    if (window.Lab && window.Lab.disclosure) window.Lab.disclosure.changed();
    clearTimeout(viewTimer);
    viewTimer = setTimeout(() => views.forEach((v) => paintView(v, force === true)), force === true ? 0 : 220);
  }
  /** The plot's own range moved (by a tool, a button, new data): the figure and the references follow. */
  /** Marks of a tool in progress (a selection on an image), drawn over the customised figure at their data position. */
  function drawMarks(v) {
    const L = v.cfg.live;
    if (!L || !L.marks || !v.marks) return;
    let list = [];
    try {
      list = v.custom && v.geo ? L.marks() || [] : [];
    } catch {
      list = [];
    }
    const main = list.length ? mainAxis(v) : -1, a = main >= 0 ? axesOf(v)[main] : null;
    const r = v.img.getBoundingClientRect(), p = v.pic.getBoundingClientRect();
    const sig = JSON.stringify([list, a && a.xlim, a && a.ylim, r.left - p.left, r.top - p.top, r.width, r.height]);
    if (sig === v.markSig) return;
    v.markSig = sig;
    if (!a || !list.length) {
      v.marks.innerHTML = '';
      return;
    }
    const at = (x, y) => {
      const q = toScreen(v, main, x, y);
      return [q[0] - p.left, q[1] - p.top];
    };
    const n = (x) => x.toFixed(1);
    const bx = r.left - p.left + a.box[0] * r.width, by = r.top - p.top + a.box[1] * r.height;
    const bw = (a.box[2] - a.box[0]) * r.width, bh = (a.box[3] - a.box[1]) * r.height;
    const shapes = list.map((m) => {
      const pts = m.x.map((x, k) => at(x, m.y[k]));
      const col = esc(m.color || '#ffd54a');
      if (m.points) {
        return pts.map(([x, y]) => `<path d="M${n(x - 6)} ${n(y)}H${n(x + 6)}M${n(x)} ${n(y - 6)}V${n(y + 6)}" stroke="${col}" stroke-width="1.5" fill="none"/>`).join('');
      }
      const d = pts.map(([x, y], k) => `${k ? 'L' : 'M'}${n(x)} ${n(y)}`).join('') + (m.close ? 'Z' : '');
      return `<path d="${d}" stroke="${col}" stroke-width="1.6" fill="none"/>`;
    }).join('');
    v.marks.innerHTML = `<clipPath id="fvclip"><rect x="${n(bx)}" y="${n(by)}" width="${n(bw)}" height="${n(bh)}"/></clipPath><g clip-path="url(#fvclip)">${shapes}</g>`;
  }
  function pollView(v) {
    const L = v.cfg.live;
    drawMarks(v);
    if (!L || !L.view || !v.item) return;
    let now = null, rect = '';
    try {
      now = L.view();
      rect = L.rect ? JSON.stringify(L.rect()) : '';
    } catch {
      return;
    }
    if (rect !== v.rectSig) {
      v.rectSig = rect;
      drawRefs(v);
    }
    const s = now ? JSON.stringify(now) : '';
    if (s === v.nat) return;
    const first = v.nat === null;
    if (!first && now && L.link && !axesOf(v).length) return;   // the figure's axes are still loading: whether this zoom applies to them is decided once they are there
    v.nat = s;
    if (first || !now) return;
    drawRefs(v);
    if (L.auto && L.auto()) {                           // the plot is back at its full range: so is the figure
      if (!Object.keys(v.zoom).length) return;
      v.zoom = {};
    } else if (mainAxis(v) >= 0) zoomFromNative(v, now);
    if (v.custom) {
      ghost(v);
      redrawSoon(v);
    }
  }
  function figureView(cfg) {
    const host = typeof cfg.host === 'string' ? document.querySelector(cfg.host) : cfg.host;
    if (!host) return null;
    if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
    const el = document.createElement('div');
    el.className = 'lab-figview';
    el.style.cssText = 'position:absolute;inset:0;z-index:20;pointer-events:none';
    host.appendChild(el);
    // Input on the overlay's own controls and figure must not reach the plot directly: what it should get is forwarded,
    // at the matching data position. A plot taking the pointer on a press would also swallow a button's click.
    for (const t of ['pointerdown', 'pointerup', 'pointermove', 'mousedown', 'mouseup', 'mousemove', 'touchstart', 'click', 'dblclick', 'contextmenu', 'wheel']) {
      el.addEventListener(t, (e) => e.stopPropagation());
    }
    const sr = el.attachShadow({ mode: 'open' });
    sr.innerHTML = `<style>${VIEW_CSS}</style><canvas class="refs" hidden></canvas>
      <div class="pic" hidden><img alt=""><canvas class="fx"></canvas><svg class="marks" aria-hidden="true"></svg><div class="band" hidden></div><div class="hx" hidden></div><div class="hy" hidden></div><div class="dot" hidden></div><div class="tip" hidden></div></div>
      <div class="chips" hidden></div>
      <div class="bar" hidden><span class="spin" hidden></span><span class="seg" role="group" hidden><button type="button" data-std></button><button type="button" data-cus></button></span><button type="button" data-add></button><button type="button" data-edit></button><button type="button" data-reset hidden></button></div>
      <div class="err" role="alert" hidden></div>`;
    const $ = (s) => sr.querySelector(s);
    const v = {
      cfg, host, sr, pic: $('.pic'), img: $('img'), fx: $('.fx'), marks: $('.marks'), refs: $('.refs'), band: $('.band'), hx: $('.hx'), hy: $('.hy'), dot: $('.dot'), tip: $('.tip'),
      chips: $('.chips'), bar: $('.bar'), spin: $('.spin'), err: $('.err'), seg: $('.seg'), std: $('[data-std]'), cus: $('[data-cus]'),
      add: $('[data-add]'), edit: $('[data-edit]'), reset: $('[data-reset]'),
      item: '', key: '', sig: '', run: 0, custom: false, styled: false, png: '', plain: new Set(), geo: null, nextGeo: null, zoom: {}, nat: null,
      conv: new Map(), info: null, infoSig: '', menu: null, hoverAt: 0, rectSig: '', busy: false, again: false, over: false,
    };
    v.img.onload = () => {
      if (v.nextGeo) v.geo = v.nextGeo;
      v.nextGeo = null;
      ghost(v);
      if (refsOf(v.item).length) prepRefs(v);           // the units of this drawing
    };
    bindSurface(v);
    const pick = (plain) => {
      if (plain) v.plain.add(v.item);
      else v.plain.delete(v.item);
      viewsChanged(true);
    };
    v.std.onclick = () => pick(true);
    v.cus.onclick = () => pick(false);
    v.add.onclick = () => openRefAdd(v);
    v.edit.onclick = () => {
      const opts = reportOpts(v);
      if (!opts) return;
      v.plain.delete(v.item);
      openStudio(opts, v.cfg.scope ? v.cfg.scope() : undefined, v.item);
    };
    v.reset.onclick = () => {
      const mod = moduleOf({}), all = allStyles(mod);
      if (all[v.key]) {
        delete all[v.key][v.item];
        if (!Object.keys(all[v.key]).length) delete all[v.key];
        store.set(stylesKey(mod), JSON.stringify(all));
      }
      v.zoom = {};
      viewsChanged(true);
    };
    v.chips.addEventListener('click', (e) => {
      const chip = e.target.closest('.chip');
      if (e.target.closest('[data-fit]')) return fitRefs(v);
      if (!chip) return;
      const id = chip.dataset.id;
      if (e.target.closest('[data-more]')) {
        if (v.menu) closeRefMenu(v);
        else openRefMenu(v, id, chip);
        return;
      }
      if (e.target.closest('[data-tog]')) {
        const c = refsOf(v.item).find((r) => r.id === id);
        if (c) changeRef(v, id, { on: c.on === false });
      }
    });
    views.push(v);
    const seen = window.ResizeObserver ? new ResizeObserver(() => {   // an opened tab or fold shows the plot
      drawRefs(v);
      if (!v.sig && v.host.getClientRects().length) viewsChanged();
    }) : null;
    if (seen) seen.observe(host);
    v.remove = () => {                                  // for a plot that lives in a dialog
      v.run++;
      if (seen) seen.disconnect();
      closeRefMenu(v);
      el.remove();
      views.splice(views.indexOf(v), 1);
    };
    if (!viewClock) {
      viewClock = setInterval(() => views.forEach((x) => {
        if (x.host.getClientRects().length) pollView(x);
      }), 120);
      window.addEventListener('lab:env', () => loadRefs(true).then(() => viewsChanged(true)));   // references belong to the environment
    }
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
      if (tool === 'disclose') gotPageOpts(opts);
      else if (tool === 'values') openValues(opts);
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

  /** Bring a measured series into a tool through the same window as "+ Reference": a file, a dataset or another module's data.
   *  onPick receives {name, source, x, y} with x and y converted to xunit and yunit. */
  async function pickData({ title, add, xunit = '', yunit = '', guess = null, onPick }) {
    const { openOverlayAdd } = await import('/lab/overlay.mjs');
    openOverlayAdd({
      module: moduleOf({}), lang: uiLang(), axes: [{ xunit, yunit }], api: hub, one: true, title, addText: add, guess,
      onAdd: async ([c]) => {
        const kx = await factor(c.xunit, xunit), ky = await factor(c.yunit, yunit);
        const on = (k, v) => (v === null || v === undefined || v === '' ? null : Number(v) * k.scale + k.offset);
        onPick({ name: c.name, source: c.source, x: c.x.map((v) => on(kx, v)), y: c.y.map((v) => on(ky, v)) });
      },
    });
  }

  // ---- result disclosure (docs/RULES.md, rule 11): the values behind the numbers on the page, asked for when they are needed
  let gotPageOpts = () => {};
  function pageOpts() {
    for (const v of views) {
      const o = reportOpts(v);
      if (o) return Promise.resolve(o);
    }
    const main = document.getElementById('labBtn');
    if (!main || main.hidden || main.disabled || wanted) return Promise.resolve(null);
    return new Promise((done) => {
      const timer = setTimeout(() => { if (wanted === 'disclose') wanted = ''; done(null); }, 800);
      gotPageOpts = (o) => { clearTimeout(timer); done(o); };
      wanted = 'disclose';
      main.click();
    });
  }
  async function disclosureValues(i) {
    const opts = await pageOpts();
    if (!opts) return { values: [], more: false };
    const scopes = opts.scopes || [];
    const scope = scopes[i] ? scopes[i].id : undefined;
    if (i > 0 && !scopes[i]) return { values: [], more: false };
    const lang = uiLang();
    const include = Object.fromEntries((opts.include || []).map((c) => [c.id, true]));
    const out = await opts.build({ scope, lang, include, title: titleOf(opts, scope, lang), view: { preview: { item: '@values', svg: false, dpi: 72 } } });
    if (!out || out.error) return { values: [], more: i + 1 < scopes.length };
    return { values: valuesOf(out), more: i + 1 < scopes.length };
  }
  async function startDisclosure() {
    try {
      const [{ attach }, math] = await Promise.all([import('/lab/disclose.mjs'), loadMath()]);
      window.Lab.disclosure = attach({ lang: uiLang, source: disclosureValues, math, roots: () => [root, ...views.map((v) => v.sr)], spots: resultSpots });
    } catch (e) {
      console.warn('result disclosure is not available', e);
    }
  }
  /** Numbers inside graphs: the labels of a customised figure, and whatever a page's own canvas registers. */
  const spotSources = new Set();
  function resultSpots() {
    const out = [];
    for (const v of views) {
      const texts = v.custom && !v.pic.hidden && v.geo && v.geo.texts;
      if (!texts || !v.host.getClientRects().length) continue;
      const r = v.img.getBoundingClientRect();
      for (const x of texts) {
        out.push({ l: r.left + x.box[0] * r.width, t: r.top + x.box[1] * r.height, r: r.left + x.box[2] * r.width, b: r.top + x.box[3] * r.height, text: x.text,
          key: x.key, eq: x.eq, eqn: x.eqn, label: x.label, kind: x.kind });   // labstyle.explain: the chart names the value
      }
    }
    for (const fn of spotSources) out.push(...(fn() || []));
    return out;
  }
  /** A page that draws numbers on a canvas: fn() returns [{l, t, r, b, text, key?, eq?, eqn?, kind?, label?, words?}] in client coordinates. */
  function addResultSpots(fn) {
    spotSources.add(fn);
    return () => spotSources.delete(fn);
  }

  window.Lab = { version: 1, sendToReport, openFigures: openStudio, openValues, figureView, viewsChanged, hub, pickData, disclosure: null, addResultSpots };
  if (document.body) backButton();
  else document.addEventListener('DOMContentLoaded', backButton);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', moduleTools);
  else moduleTools();
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', startDisclosure);
  else startDisclosure();
})();