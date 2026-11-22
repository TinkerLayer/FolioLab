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
  input[type=text], select { width: 100%; padding: 7px 9px; border: 1px solid var(--bd); border-radius: 7px; background: var(--bg); color: var(--fg); font-size: 14px; }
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
  @media (max-width: 520px) { .opts { grid-template-columns: 1fr; } .row { flex-direction: column; } }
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

  let dlgId = 0;
  async function sendToReport(opts) {
    opts = opts || {};
    if (typeof opts.build !== 'function') throw new Error('Lab.sendToReport needs a build() function');
    const sr = shadow();
    const ov = document.createElement('div');
    ov.className = 'ov';
    const scopes = opts.scopes || [];
    // A default title is a text, {de, en} or a function of the language; it follows the language chosen in the dialog.
    const titleFor = (t, lg) => (typeof t === 'function' ? t(lg) : t && typeof t === 'object' ? t[lg] || t.de || t.en : t) || '';
    const scopeTitle = (id, lg) => {
      const s = scopes.find((x) => x.id === id);
      return titleFor(s && s.title, lg) || titleFor(opts.title, lg);
    };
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
        <div class="ft"><button type="button" data-cancel>${esc(tx('cancel'))}</button><button type="submit" class="pri" data-go disabled>${esc(tx('send'))}</button></div>
      </form>`;
    sr.appendChild(ov);
    const $ = (s) => ov.querySelector(s);
    let working = false;
    const close = () => {
      ov.remove();
      if (prev && prev.isConnected && prev.focus) prev.focus();
    };
    $('[data-cancel]').onclick = close;
    ov.addEventListener('mousedown', (e) => e.target === ov && !working && close());
    ov.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        if (!working) close();
        return;
      }
      if (e.key !== 'Tab') return;                      // keep the focus inside the dialog
      const f = Array.from(ov.querySelectorAll('input,select,button')).filter((x) => !x.disabled && !x.hidden && x.offsetParent !== null);
      if (!f.length) return;
      const act = sr.activeElement;
      if (e.shiftKey && (act === f[0] || !ov.contains(act))) {
        e.preventDefault();
        f[f.length - 1].focus();
      } else if (!e.shiftKey && (act === f[f.length - 1] || !ov.contains(act))) {
        e.preventDefault();
        f[0].focus();
      }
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
    // The language of an existing report: its template tells (lab-report-en is English), else the spell-check language of
    // the project. Unknown: the choice stays as it is.
    const projectLang = (p) => {
      if (!p) return '';
      if (typeof p.template === 'string' && /-en$/.test(p.template)) return 'en';
      if (typeof p.template === 'string' && /^(lab-report|thesis-de)$/.test(p.template)) return 'de';
      const sl = p.spell && p.spell.lang;
      return sl === 'en' || sl === 'de' ? sl : '';
    };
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
        const bundle = await opts.build({ scope: scopeEl ? scopeEl.value : scopes[0] && scopes[0].id, lang: lng, include: inc, title });
        if (!bundle || bundle.error) throw new Error((bundle && bundle.error) || tx('nothing'));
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

  window.Lab = { version: 1, sendToReport, hub };
  if (document.body) backButton();
  else document.addEventListener('DOMContentLoaded', backButton);
})();