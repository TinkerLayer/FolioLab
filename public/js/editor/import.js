// "Import from Folio" in the editor. First the Folio modules of the active project: module → environment → any figure,
// table, value or text block of that environment's report, imported with the references, values and methods text it
// needs and inserted at the cursor (server/folio.js). Below them the older sources: other reports, analysis results,
// shared results / index values and uploaded ZIP or LaTeX projects (server/importer.js). Every import is stored as an
// analysis result lab/<slug>/; the Lab dialog shows whether its source has changed since (live link).
import { api, fileUrl, esc, h, icon, modal, toast, store } from '../ui.js';
import { insertImported, customiseImported } from './lab.js';
import { equationHtml, groupName, groupValues } from './valueview.js';
import { plain } from './mathview.mjs';
import { L, plural, locale, lang } from '../i18n.js';

let ctx; // { projectId, refreshFiles(), openLab(slug) }
export function initImport(c) {
  ctx = c;
}

const KIND_NAMES = {
  figure: ['Abbildungen', 'Figures'], table: ['Tabellen', 'Tables'], equation: ['Gleichungen', 'Equations'], section: ['Abschnitte', 'Sections'],
  image: ['Bilder', 'Images'], value: ['Werte', 'Values'], text: ['Text', 'Text'], data: ['Daten', 'Data'], values: ['Werte', 'Values'], result: ['Ergebnisse', 'Results'],
};
const KINDS = Object.keys(KIND_NAMES).map((k) => [k, { toString: () => L(...KIND_NAMES[k]) }]);
const KIND_ICON = { figure: 'image', table: 'table', equation: 'sigma', section: 'heading', image: 'image', data: 'data', values: 'calc', value: 'calc', text: 'edit', result: 'flask' };
const MODE_HINT = {
  get live() { return L('Live: folgt der Quelle; wird als veraltet markiert, wenn sich die Quelle ändert, ein Klick aktualisiert.', 'Live: follows the source; marked out of date when the source changes, one click updates it.'); },
  get pin() { return L('Fixiert: bleibt wie importiert; bei Änderungen der Quelle wird eine Aktualisierung angeboten.', 'Pinned: stays as imported; an update is offered when the source changes.'); },
  get copy() { return L('Kopie: keine Verbindung zur Quelle; sie ändert sich nie.', 'Copy: no link to the source; it never changes.'); },
};
const staged = []; // ZIPs uploaded in this editor session: {stage, name}
let lastModule = null; // the module opened last in this editor session

/** LaTeX caption -> readable text. */
const when = (iso) => {
  const d = iso ? new Date(iso) : null;
  return d && !isNaN(d) ? d.toLocaleDateString(locale(), { day: '2-digit', month: '2-digit', year: '2-digit' }) : '';
};

export async function openImport() {
  let srcs;
  let folio = { project: null, modules: [] };
  try {
    [srcs, folio] = await Promise.all([
      api('GET', `/api/import/sources?target=${encodeURIComponent(ctx.projectId)}`),
      api('GET', '/api/folio/modules').catch(() => ({ project: null, modules: [] })),
    ]);
  } catch (e) {
    toast(e.message, 'error');
    return;
  }
  let current = null; // {id, type, project?, stage?, module?, env?, title}
  let loaded = null; // {source, pieces, problems} or, for an environment, the pieces of server/folio.js
  let filter = '';
  let query = '';
  let openMod = folio.modules.some((m) => m.id === lastModule) ? lastModule : null;
  // methods text: Short = the steps the module marks as essential, Full = all, Steps = own ticks, None
  let methods = { mode: 'short', steps: null, eq: false };
  const chosen = new Set();
  const partsOff = {}; // figure id -> Set of part ids switched off before inserting (inserted as a live variant)
  const withEq = new Set();         // values whose equation goes in with them
  const openValGroups = new Set();  // the value groups unfolded in this dialog
  let eqShown = null;               // the value whose equation is open
  let closeDialog = () => {};

  const body = h(`<div class="lab-dlg imp-dlg">
    <aside class="lab-list imp-sources"></aside>
    <section class="lab-detail imp-detail"></section>
  </div>`);
  const listEl = body.querySelector('.imp-sources');
  const detailEl = body.querySelector('.imp-detail');
  const fileInput = h('<input type="file" accept=".zip,application/zip" hidden>');
  body.appendChild(fileInput);

  const envSub = (e) => {
    if (e.empty) return L('leer', 'empty');
    const bits = [];
    if (e.files) bits.push(`${e.files} ${plural(e.files, 'Datei', 'Dateien', 'file', 'files')}`);
    if (e.title && !e.files) bits.push(e.title);
    if (e.modified) bits.push(when(e.modified));
    return bits.join(' · ') || L('gespeicherter Stand', 'saved state');
  };

  const otherSources = () => [
    ...(srcs.reports.length ? [{ group: L('Andere Berichte', 'Other reports') }] : []),
    ...srcs.reports.map((r) => ({ id: `r:${r.id}`, type: 'report', project: r.id, title: r.name, sub: L('Abbildungen, Tabellen, Gleichungen, Abschnitte, Werte, Dateien', 'figures, tables, equations, sections, values, files') })),
    { group: L('Analyseergebnisse', 'Analysis results') },
    { id: 'results', type: 'results', title: L('Alle Analyseergebnisse', 'All analysis results'), sub: L(`${srcs.results.length} in anderen Berichten`, `${srcs.results.length} in other reports`) },
    { group: L('Gemeinsame Daten und Indexwerte', 'Shared data and index values') },
    { id: 'suite', type: 'suite', title: srcs.suite.name || L('Aktives Projekt', 'Active project'), sub: L(`${srcs.suite.shares.length} gemeinsam, ${srcs.suite.index.length} Indexwerte`, `${srcs.suite.shares.length} shared, ${srcs.suite.index.length} index values`) },
    { group: L('ZIP- oder LaTeX-Projekt', 'ZIP or LaTeX project') },
    ...staged.map((z) => ({ id: `z:${z.stage}`, type: 'zip', stage: z.stage, title: z.name, sub: L('hochgeladenes ZIP', 'uploaded ZIP') })),
    { id: 'upload', type: 'upload', title: L('ZIP hochladen…', 'Upload ZIP…'), sub: L('beliebiges LaTeX-Projekt, auch ein portabler Export', 'any LaTeX project, also a portable export') },
  ];

  function renderSources() {
    const mods = folio.modules.map((m) => {
      const open = openMod === m.id;
      const n = m.envs.filter((e) => !e.empty).length;
      const dot = `<i class="imp-dot" style="background:${esc(m.color || 'var(--accent)')}"></i>`;
      return `<button class="lab-item imp-mod ${open ? 'open' : ''}" data-mod="${esc(m.id)}" aria-expanded="${open}">
          <b>${dot}${esc(m.name)}<span class="imp-caret">${open ? '▾' : '▸'}</span></b><span>${n ? L(`${n} ${n === 1 ? 'Umgebung' : 'Umgebungen'} mit Inhalt`, `${n} environment${n === 1 ? '' : 's'} with content`) : L('noch keine gespeicherte Arbeit', 'no saved work yet')}</span></button>
        ${open ? `<div class="imp-envs">${m.envs.map((e) => `<button class="lab-item imp-env ${current && current.id === `e:${m.id}/${e.id}` ? 'on' : ''}" data-env="${esc(m.id)}/${esc(e.id)}" ${e.empty ? 'disabled' : ''}>
            <b>${esc(e.name)}${e.active ? ` <em class="hint">${L('im Modul offen', 'open in module')}</em>` : ''}</b><span>${esc(envSub(e))}</span></button>`).join('') || `<div class="hint">${L('Keine Umgebungen', 'No environments')}</div>`}</div>` : ''}`;
    }).join('');
    listEl.innerHTML = `${folio.modules.length ? `<div class="imp-group">${L('Folio-Module', 'Folio modules')}${folio.project ? ` · ${esc(folio.project.name)}` : ''}</div>${mods}` : ''}
      <details class="imp-more-src" ${current && current.type !== 'env' ? 'open' : ''}><summary class="imp-group">${L('Andere Quellen', 'Other sources')}</summary>
      ${otherSources().map((s) => (s.group ? `<div class="imp-group sub">${esc(s.group)}</div>`
        : `<button class="lab-item ${current && current.id === s.id ? 'on' : ''}" data-src="${esc(s.id)}">
            <b>${s.type === 'upload' ? icon('upload') : ''}${esc(s.title)}</b><span>${esc(s.sub || '')}</span></button>`)).join('')}</details>`;
    listEl.querySelectorAll('[data-mod]').forEach((el) => {
      el.onclick = () => {
        openMod = openMod === el.dataset.mod ? null : el.dataset.mod;
        lastModule = openMod || lastModule;
        renderSources();
      };
    });
    listEl.querySelectorAll('[data-env]').forEach((el) => {
      el.onclick = () => {
        const [module, env] = el.dataset.env.split('/');
        const m = folio.modules.find((x) => x.id === module);
        const e = m.envs.find((x) => x.id === env);
        select({ id: `e:${module}/${env}`, type: 'env', module, env, title: e.name, moduleName: m.name });
      };
    });
    listEl.querySelectorAll('[data-src]').forEach((el) => {
      el.onclick = () => {
        const s = otherSources().find((x) => x.id === el.dataset.src);
        if (s.type === 'upload') return fileInput.click();
        select(s);
      };
    });
  }

  fileInput.onchange = async () => {
    const file = fileInput.files[0];
    fileInput.value = '';
    if (!file) return;
    detailEl.innerHTML = `<div class="hint">${icon('loader')} ${L('Lese', 'Reading')} ${esc(file.name)}…</div>`;
    try {
      const r = await fetch(`/api/import/stage?name=${encodeURIComponent(file.name)}`, { method: 'POST', headers: { 'X-Folio': '1', 'X-Folio-Lang': lang() }, body: file });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error || r.statusText);
      staged.unshift({ stage: d.stage, name: d.name || file.name });
      await select({ id: `z:${d.stage}`, type: 'zip', stage: d.stage, title: d.name || file.name });
    } catch (e) {
      detailEl.innerHTML = `<div class="hint">${esc(e.message)}</div>`;
    }
  };

  async function select(s) {
    current = s;
    chosen.clear();
    for (const k of Object.keys(partsOff)) delete partsOff[k];
    withEq.clear();
    openValGroups.clear();
    eqShown = null;
    methods.steps = null;
    filter = '';
    query = '';
    renderSources();
    detailEl.innerHTML = s.type === 'env'
      ? `<div class="hint">${icon('loader')} ${L(`${esc(s.moduleName)} erstellt den Bericht von «${esc(s.title)}»… (beim ersten Mal einige Sekunden)`, `${esc(s.moduleName)} is building the report of “${esc(s.title)}”… (a few seconds the first time)`)}</div>`
      : `<div class="hint">${icon('loader')} ${L('Lädt…', 'Loading…')}</div>`;
    try {
      if (s.type === 'env') {
        const d = await api('GET', `/api/folio/env?module=${encodeURIComponent(s.module)}&env=${encodeURIComponent(s.env)}&target=${encodeURIComponent(ctx.projectId)}`);
        if (current !== s) return;
        // the methods text comes with the pieces (switch below), so it is not a piece of its own
        loaded = { ...d, source: { title: s.title }, pieces: d.pieces.filter((p) => !(p.kind === 'text' && p.methods)) };
      } else if (s.type === 'results') {
        loaded = {
          source: { type: 'results', title: s.title },
          pieces: srcs.results.map((r) => ({ key: `${r.project}|result:${r.slug}`, kind: 'result', title: r.title, detail: `${r.projectName} · ${r.module_name} · ${L('Revision', 'revision')} ${r.revision}`, preview: r.preview, project: r.project })),
        };
      } else {
        const q = s.type === 'report' ? `type=report&project=${s.project}` : s.type === 'zip' ? `type=zip&stage=${s.stage}` : 'type=suite';
        loaded = await api('GET', `/api/import/pieces?${q}`);
      }
      if (current === s) renderDetail();
    } catch (e) {
      if (current === s) detailEl.innerHTML = `<div class="hint">${esc(e.message)}</div>`;
    }
  }

  const previewUrl = (p) => {
    if (!p.preview || !/\.(png|jpe?g|gif|svg)$/i.test(p.preview)) return null;
    if (current.type === 'env') return `/api/folio/file?stage=${encodeURIComponent(loaded.stage)}&path=${encodeURIComponent(p.preview)}`;
    if (current.type === 'zip') return `/api/import/file?type=zip&stage=${current.stage}&path=${encodeURIComponent(p.preview)}`;
    const project = p.project || current.project;
    return project ? fileUrl(project, p.preview) : null;
  };

  function needsText(p) {
    if (current.type === 'env') {
      if (p.kind === 'value') return p.text || plain(p.latex);
      if (p.kind === 'data') return L(`${(p.columns || []).length} Spalten${p.rows ? ` · ${p.rows} Zeilen` : ''} · im Lab-Dialog als Diagramm darstellen`, `${(p.columns || []).length} columns${p.rows ? ` · ${p.rows} rows` : ''} · plot it from the Lab dialog`);
      const n = (p.cites || []).length;
      return n ? L(`zitiert ${n} ${n === 1 ? 'Quelle' : 'Quellen'}`, `cites ${n} source${n === 1 ? '' : 's'}`) : '';
    }
    const n = p.needs;
    if (!n) return p.detail || '';
    const parts = [];
    if (n.files) parts.push(`${n.files} ${plural(n.files, 'Datei', 'Dateien', 'file', 'files')}`);
    if (n.cites) parts.push(`${n.cites} ${plural(n.cites, 'Literaturangabe', 'Literaturangaben', 'reference', 'references')}`);
    if (n.values) parts.push(`${n.values} ${plural(n.values, 'Wert', 'Werte', 'value', 'values')}`);
    if (n.macros.length) parts.push(`${L('Makros', 'macros')} ${n.macros.map((m) => '\\' + m).join(' ')}`);
    if (n.packages.length) parts.push(`${L('Pakete', 'packages')} ${n.packages.join(', ')}`);
    return parts.join(' · ');
  }

  /** The methods steps of the environment (first methods text with steps), or []. */
  const methSteps = () => ((loaded && loaded.methods) || []).flatMap((m) => m.steps || []).filter((s) => !s.eq);
  const hasEq = () => ((loaded && loaded.methods) || []).some((m) => (m.steps || []).some((s) => s.eq));
  /** Which steps the chosen pieces need, as the hub decides it (server/lab.js stepScope): a declared piece needs its
   *  steps and those of its parts that stay on, an undeclared one every step; steps no piece names are general.
   *  reduced: no evaluation shown, so Short is the module's one sentence. */
  function scope() {
    const pcs = (loaded && loaded.pieces) || [];
    const named = new Set();
    const active = new Set();
    let everything = !pcs.some((p) => chosen.has(p.key));
    const partSteps = (p, onlyOn) => (p.parts || []).filter((x) => !onlyOn || (!x.off && !(partsOff[p.id] || new Set()).has(x.id))).flatMap((x) => x.steps || []);
    for (const p of pcs) {
      [...((p.needs || {}).steps || []), ...partSteps(p, false)].forEach((s) => named.add(s));
      if (!chosen.has(p.key)) continue;
      if (p.kind === 'value') ((p.needs || {}).steps || []).forEach((s) => active.add(s));
      else if (['figure', 'table', 'text'].includes(p.kind)) {
        if (!p.needs) everything = true;
        else [...(p.needs.steps || []), ...partSteps(p, true)].forEach((s) => active.add(s));
      }
    }
    const sid = (s) => s.of || s.id;
    const ok = (s) => everything || !named.has(sid(s)) || active.has(sid(s));
    const plainSt = methSteps().filter((s) => !s.brief && !s.eq);
    const reduced = !everything && plainSt.some((s) => named.has(sid(s))) && !plainSt.some((s) => named.has(sid(s)) && active.has(sid(s)));
    return { ok, reduced };
  }
  /** Ids of the steps the current choice shows (for the tick list). */
  function stepIds() {
    const st = methSteps();
    const sc = scope();
    if (methods.mode === 'custom' && methods.steps) return new Set(methods.steps.filter((id) => sc.ok(st.find((s) => s.id === id) || { id })));
    if (methods.mode === 'none') return new Set();
    const brief = st.find((s) => s.brief);
    if (methods.mode === 'short' && sc.reduced && brief) return new Set([brief.id]);
    return new Set(st.filter((s) => !s.brief && (methods.mode === 'full' || s.short) && sc.ok(s)).map((s) => s.id));
  }
  /** One sentence of the tick list: tick, title, pencil; the edit field opens under it. */
  const stepRow = (s, on, ed, off) => `<div class="imp-steprow" data-row="${esc(s.id)}"><label class="imp-step ${on ? 'on' : ''}" title="${esc(off ? L('Nur für Teile nötig, die du nicht gewählt hast', 'Only needed for pieces or parts you did not choose') : s.text || s.title)}"><input type="checkbox" data-step="${esc(s.id)}" ${on ? 'checked' : ''} ${off ? 'disabled' : ''}><span>${esc(ed ? plain(ed.text) : s.title)}</span>${s.brief ? `<i class="hint">${L('allein, wenn nichts ausgewertet wird', 'alone, when nothing is evaluated')}</i>` : s.short ? `<i class="hint">${L('kurz', 'short')}</i>` : ''}${off ? `<i class="hint">${L('nicht gezeigt', 'not shown')}</i>` : ''}${ed ? `<i class="hint">${L('bearbeitet', 'edited')}</i>` : ''}</label>
    ${s.text !== undefined ? `<button class="btn xs ghost" data-stepedit="${esc(s.id)}" title="${esc(L('Diesen Satz umformulieren', 'Reword this sentence'))}">${icon('edit')}</button>` : ''}
    <div class="imp-stepedit" hidden><textarea class="input mono" rows="3">${esc(ed ? ed.text : s.text || '')}</textarea>
      <div class="row"><button class="btn xs" data-stepok>${L('Übernehmen', 'Use')}</button><button class="btn xs ghost" data-stepundo ${ed ? '' : 'hidden'}>${L('Formulierung des Moduls', 'Module\'s wording')}</button></div></div></div>`;
  /** Tick list of the methods steps: shown for "Steps…", folded otherwise. */
  function stepList() {
    const st = methSteps();
    if (!st.length) return '';
    const on = stepIds();
    const sc = scope();
    const n = st.filter((s) => on.has(s.id)).length;
    return `<details class="imp-steps" ${methods.mode === 'custom' ? 'open' : ''}><summary>${L(`Methodentext: ${n} von ${st.filter((s) => !s.brief).length} Sätzen${methods.eq && hasEq() ? ' + Gleichungen' : ''}`, `Methods text: ${n} of ${st.filter((s) => !s.brief).length} sentences${methods.eq && hasEq() ? ' + equations' : ''}`)}</summary>
      <div class="hint">${L('Kurz behält höchstens drei Sätze: was gemessen wurde, die Norm und die Software; ein Teil ohne Auswertung erhält einen Satz. Sätze zu Teilen, die du nicht gewählt hast (eine Hüllkurve, ein Referenzvergleich), entfallen mit ihren Quellen. Kreuze beliebige Sätze an, um eine eigene Auswahl zu treffen, oder formuliere mit dem Stift einen um; der volle Text bleibt im Ordner des Ergebnisses.', 'Short keeps at most three sentences: what was measured, the standard and the software; a piece that shows no evaluation gets one sentence. Sentences about parts you did not choose (an envelope, a reference comparison) are left out with their sources. Tick any sentence to make your own selection, or use the pencil to reword one; the full text stays in the result\'s folder.')}</div>
      <div class="imp-steplist">${st.map((s) => stepRow(s, on.has(s.id), (methods.edits || {})[s.id], !s.brief && !sc.ok(s))).join('')}</div>
      ${hasEq() ? `<label class="imp-step"><input type="checkbox" data-eq ${methods.eq ? 'checked' : ''}> ${L('mit dem Gleichungsblock', 'with the equations block')}</label>` : ''}</details>`;
  }

  /** Parts of the chosen figures (envelope, reference curves, field …) that can be left out before inserting: such a
   *  figure goes in as a live variant without them, and their caption words, sources and methods sentences stay out. */
  function partsBlock() {
    if (!loaded.redraw || (modeSel && modeSel.value === 'copy')) return '';
    const figs = (loaded.pieces || []).filter((p) => p.kind === 'figure' && chosen.has(p.key) && (p.parts || []).length);
    if (!figs.length) return '';
    const off = figs.reduce((n, p) => n + (partsOff[p.id] ? partsOff[p.id].size : 0), 0);
    return `<details class="imp-steps imp-parts"><summary>${L('Was die gewählten Abbildungen zeigen', 'What the chosen figures show')}: ${off ? L(`${off} ${off === 1 ? 'Teil' : 'Teile'} weggelassen`, `${off} part${off === 1 ? '' : 's'} left out`) : L('alles', 'everything')}</summary>
      ${figs.map((p) => `<div class="hint">${esc(plain(p.title).slice(0, 90))}</div><div class="imp-steplist">${p.parts.filter((x) => !x.off && !x.parent).map((x) => {
        const on = !(partsOff[p.id] && partsOff[p.id].has(x.id));
        const n = (x.cites || []).length;
        return `<label class="imp-step ${on ? 'on' : ''}" title="${esc(n ? `${L('Zitiert', 'Cites')} ${x.cites.map((c) => plain(c.title)).join('; ')}` : L('Keine eigenen Quellen', 'No own sources'))}"><input type="checkbox" data-part="${esc(p.id)}|${esc(x.id)}" ${on ? 'checked' : ''}><span>${esc(x.label)}</span>${n ? `<i class="hint">${n} ${plural(n, 'Quelle', 'Quellen', 'source', 'sources')}</i>` : ''}</label>`;
      }).join('')}</div>`).join('')}
      <div class="hint">${L('Aus: die Abbildung wird als Live-Variante ohne diesen Teil eingefügt (spätere Änderungen unter «Anpassen»); die Legende nennt ihn nicht mehr, seine Quellen und Methodensätze entfallen.', 'Off: the figure goes in as a live variant without that part (later changes in Customise); the caption no longer names it and its sources and methods sentences stay out.')}</div></details>`;
  }

  /** What an environment import brings along, shown folded under the pieces. */
  function comesWith() {
    const refs = loaded.references || [];
    const meth = loaded.methods || [];
    const bits = [`${refs.length} ${plural(refs.length, 'Literaturangabe', 'Literaturangaben', 'reference', 'references')}`];
    if (meth.length) bits.push(methods.mode === 'none' ? L('kein Methodentext', 'no methods text') : `${L('Methodentext', 'methods text')} (${methods.mode === 'custom' ? L('eigene Auswahl', 'own selection') : methods.mode === 'short' ? L('kurz', 'short') : methods.mode === 'full' ? L('vollständig', 'full') : methods.mode})`);
    bits.push(L('alle Werte des Ergebnisses', 'all values of the result'));
    return `<details class="imp-with"><summary>${L('Wird mitgeliefert', 'Comes with')}: ${esc(bits.join(' · '))}</summary>
      <div class="hint">${L('Die Literatur geht nach', 'The references go to')} <code>lab/references.bib</code> ${L('und wird dort gedruckt, wo die eingefügten Teile sie zitieren.', 'and are printed where the inserted pieces cite them.')}
      ${meth.length ? L('Der Methodentext enthält die Gleichungen und Annahmen der Auswertung, mit eigenen Zitaten.', 'The methods text holds the equations and assumptions of the evaluation, with its own citations.') : ''}
      ${L('Das Ergebnis behält seine Verbindung zur Umgebung und kann aktualisiert werden, wenn sich die Umgebung ändert.', 'The result keeps its link to the environment, so it can be updated when the environment changes.')}</div>
      ${refs.length ? `<ol class="imp-refs">${refs.map((r) => `<li><code>${esc(r.key)}</code> ${esc(plain(r.title))}</li>`).join('')}</ol>` : ''}</details>`;
  }

  function pieceRow(p) {
    const url = previewUrl(p);
    return `<div class="imp-piece ${chosen.has(p.key) ? 'on' : ''}" data-key="${esc(p.key)}">
      <label class="imp-pick"><input type="checkbox" ${chosen.has(p.key) ? 'checked' : ''}></label>
      ${url ? `<img loading="lazy" src="${esc(url)}" alt="">` : `<span class="imp-ic">${icon(KIND_ICON[p.kind] || 'file')}</span>`}
      <button class="imp-title" title="${esc(L('Details anzeigen', 'Show details'))}"><b>${esc(current.type === 'env' ? plain(p.title) : p.title)}</b><span>${esc(needsText(p))}</span></button>
      <div class="imp-more" hidden></div>
    </div>`;
  }

  function renderDetail() {
    if (!current) {
      detailEl.innerHTML = `<div class="lab-empty">${icon('download')}<h3>${L('Aus Folio importieren', 'Import from Folio')}</h3>
        <p>${folio.modules.length ? L('Öffne links ein Modul und wähle eine seiner Umgebungen. Seine Diagramme, Tabellen und Werte erscheinen hier; kreuze an, was du brauchst, und es wird am Cursor eingefügt, mit Literatur, Werten und Methodentext.', 'Open a module on the left and choose one of its environments. Its graphs, tables and values appear here; tick what you need and it goes in at the cursor, with its references, values and methods text.')
          : L('Noch kein Modul des aktiven Projekts hat gespeicherte Arbeit.', 'No module of the active project has saved work yet.')}</p>
        <p class="hint">${L('Andere Berichte, Analyseergebnisse, gemeinsame Daten und ZIP-Uploads findest du unter «Andere Quellen».', 'Other reports, analysis results, shared data and ZIP uploads are under “Other sources”.')}</p></div>`;
      return;
    }
    const env = current.type === 'env';
    const all = loaded.pieces || [];
    const kinds = KINDS.filter(([k]) => all.some((p) => p.kind === k));
    const q = query.trim().toLowerCase();
    const shown = all.filter((p) => (!filter || p.kind === filter) && (!q || `${plain(p.title)} ${p.detail || ''} ${p.text || ''} ${p.label || ''} ${p.key}`.toLowerCase().includes(q)));
    const link = loaded.source && loaded.source.link;
    const figs = env ? shown.filter((p) => p.kind === 'figure') : [];
    const vals = env ? shown.filter((p) => p.kind === 'value') : [];
    const rows = env ? shown.filter((p) => p.kind !== 'figure' && p.kind !== 'value') : shown;
    detailEl.innerHTML = `
      <div class="imp-head">
        <div class="grow"><h3>${esc(env ? current.title : loaded.source.title || current.title)}</h3>
          ${env ? `<div class="hint">${esc(current.moduleName)}${loaded.summary ? ` · ${esc(plain(loaded.summary).slice(0, 160))}` : ''}</div>` : ''}
          ${link ? `<div class="hint">${link.reconnects ? L(`Exportiert aus dem Bericht <b>${esc(link.project.name)}</b>, der hier vorhanden ist: Importe verknüpfen mit diesem Bericht.`, `Exported from the report <b>${esc(link.project.name)}</b>, which is here: imports link to that report.`) : L(`Portabler Export von <b>${esc(link.project.name)}</b> (dieser Bericht ist nicht in diesem Folio).`, `Portable export of <b>${esc(link.project.name)}</b> (that report is not in this Folio).`)}</div>` : ''}
          ${(loaded.problems || []).length ? `<div class="hint">${esc(loaded.problems.join(' '))}</div>` : ''}</div>
        ${all.length > 8 ? `<input class="input sm imp-search" type="search" aria-label="${esc(L('Suchen', 'Search'))}" placeholder="${esc(L('Suchen', 'Search'))}" value="${esc(query)}">` : ''}
      </div>
      ${kinds.length > 1 ? `<div class="imp-kinds"><button class="chip ${filter ? '' : 'on'}" data-kind="">${L('Alle', 'All')} ${all.length}</button>${kinds.map(([k, l]) => `<button class="chip ${filter === k ? 'on' : ''}" data-kind="${k}">${l} ${all.filter((p) => p.kind === k).length}</button>`).join('')}</div>` : ''}
      ${figs.length ? `<div class="imp-tiles">${figs.map((p) => {
        const url = previewUrl(p);
        return `<button class="imp-tile ${chosen.has(p.key) ? 'on' : ''}" data-key="${esc(p.key)}" title="${esc(plain(p.title))}">
          ${url ? `<img loading="lazy" src="${esc(url)}" alt="">` : `<span class="imp-ic">${icon('image')}</span>`}
          <span class="cap">${esc(plain(p.title))}</span>${(p.cites || []).length ? `<span class="hint">${L('zitiert', 'cites')} ${p.cites.length}</span>` : ''}<i class="imp-check">${icon('check')}</i></button>`;
      }).join('')}</div>` : ''}
      ${rows.length ? `<div class="imp-pieces">${rows.map(pieceRow).join('')}</div>` : ''}
      ${vals.length ? groupValues(vals).map(([g, gv], i, groups) => {
        const grid = `<div class="imp-valgrid">${gv.map((p) => `<span class="val-tile"><button class="lab-val imp-val ${chosen.has(p.key) ? 'on' : ''}" data-key="${esc(p.key)}" title="\\labval{…}{${esc(p.id)}}"><span>${esc(plain(p.title))}</span><b>${esc(p.text || plain(p.latex))}</b></button>${p.eq ? `<button class="val-f ${withEq.has(p.id) ? 'on' : ''}" data-eqfor="${esc(p.id)}" aria-expanded="${eqShown === p.id}" title="${esc(L('Gleichung zeigen', 'Show the equation'))}">ƒ</button>` : ''}</span>`).join('')}</div>`;
        return groups.length === 1 ? grid : `<details class="val-group" data-vg="${esc(g)}" ${q || openValGroups.has(g) || (!openValGroups.size && i === 0) ? 'open' : ''}><summary>${esc(groupName(g))} <i>${gv.length}</i></summary>${grid}</details>`;
      }).join('') : ''}
      ${eqShown && vals.some((p) => p.id === eqShown && p.eq) ? (() => {
        const p = vals.find((x) => x.id === eqShown);
        return `<div class="val-eqbox"><b>${esc(plain(p.title))}</b>${equationHtml(p)}<label class="imp-step"><input type="checkbox" data-eqon="${esc(p.id)}" ${withEq.has(p.id) ? 'checked' : ''}> ${L('Gleichung mit einfügen', 'Insert the equation too')}</label></div>`;
      })() : ''}
      ${!shown.length ? `<div class="hint">${all.length ? L('Nichts passt.', 'Nothing matches.') : L('Diese Quelle enthält nichts zum Importieren.', 'This source has nothing to import.')}</div>` : ''}
      ${env ? partsBlock() + stepList() + comesWith() : ''}`;
    detailEl.querySelectorAll('[data-part]').forEach((el) => (el.onchange = () => {
      const [fid, pid] = el.dataset.part.split('|');
      const set = (partsOff[fid] ||= new Set());
      if (el.checked) set.delete(pid);
      else set.add(pid);
      const d = el.closest('details');
      syncMethods();
      const again = detailEl.querySelector('.imp-parts');
      if (again && d && d.open) again.open = true;
    }));
    detailEl.querySelectorAll('[data-step]').forEach((el) => (el.onchange = () => {
      const on = stepIds();
      if (el.checked) on.add(el.dataset.step);
      else on.delete(el.dataset.step);
      methods = { ...methods, mode: 'custom', steps: methSteps().map((s) => s.id).filter((id) => on.has(id)) };
      syncMethods();
    }));
    detailEl.querySelectorAll('[data-stepedit]').forEach((b) => {
      const row = b.closest('.imp-steprow');
      const box = row.querySelector('.imp-stepedit');
      const sid = b.dataset.stepedit;
      const s = methSteps().find((x) => x.id === sid);
      b.onclick = () => {
        box.hidden = !box.hidden;
        if (!box.hidden) box.querySelector('textarea').focus();
      };
      box.querySelector('[data-stepok]').onclick = () => {
        const t = box.querySelector('textarea').value.trim();
        const edits = { ...(methods.edits || {}) };
        if (!t || t === String(s.text || '').trim()) delete edits[sid];
        else edits[sid] = { text: t, orig: s.text || '' };
        // an edited sentence is shown: tick it
        const on = stepIds();
        if (edits[sid] && !on.has(sid)) {
          on.add(sid);
          methods = { ...methods, mode: 'custom', steps: methSteps().map((x) => x.id).filter((id) => on.has(id)) };
        }
        methods = { ...methods, edits };
        syncMethods();
      };
      box.querySelector('[data-stepundo]').onclick = () => {
        const edits = { ...(methods.edits || {}) };
        delete edits[sid];
        methods = { ...methods, edits };
        syncMethods();
      };
    });
    const eqBox = detailEl.querySelector('[data-eq]');
    if (eqBox) eqBox.onchange = () => {
      methods = { ...methods, eq: eqBox.checked };
      syncMethods();
    };
    const search = detailEl.querySelector('.imp-search');
    if (search) {
      search.oninput = () => {
        query = search.value;
        const pos = search.selectionStart;
        renderDetail();
        const s2 = detailEl.querySelector('.imp-search');
        s2.focus();
        s2.setSelectionRange(pos, pos);
      };
    }
    detailEl.querySelectorAll('[data-kind]').forEach((el) => (el.onclick = () => {
      filter = el.dataset.kind;
      renderDetail();
    }));
    const toggle = (key, el) => {
      if (chosen.has(key)) chosen.delete(key);
      else chosen.add(key);
      el.classList.toggle('on', chosen.has(key));
      updateButton();
      if (env) syncMethods();       // the methods text and the parts follow the chosen pieces
    };
    detailEl.querySelectorAll('.imp-tile, .imp-val').forEach((el) => (el.onclick = () => toggle(el.dataset.key, el)));
    detailEl.querySelectorAll('[data-vg]').forEach((d) => (d.ontoggle = () => {
      if (d.open) openValGroups.add(d.dataset.vg);
      else openValGroups.delete(d.dataset.vg);
    }));
    detailEl.querySelectorAll('[data-eqfor]').forEach((el) => (el.onclick = () => {
      eqShown = eqShown === el.dataset.eqfor ? null : el.dataset.eqfor;
      syncMethods();
    }));
    const eqOn = detailEl.querySelector('[data-eqon]');
    if (eqOn) eqOn.onchange = () => {
      if (eqOn.checked) {
        withEq.add(eqOn.dataset.eqon);
        chosen.add(`value:${eqOn.dataset.eqon}`);       // an equation comes with its value
      } else withEq.delete(eqOn.dataset.eqon);
      syncMethods();
    };
    detailEl.querySelectorAll('.imp-piece').forEach((row) => {
      const key = row.dataset.key;
      const p = all.find((x) => x.key === key);
      row.querySelector('input').onchange = (e) => {
        if (e.target.checked) chosen.add(key);
        else chosen.delete(key);
        row.classList.toggle('on', e.target.checked);
        updateButton();
        if (env) syncMethods();
      };
      row.querySelector('.imp-title').onclick = () => {
        const more = row.querySelector('.imp-more');
        more.hidden = !more.hidden;
        if (more.hidden || more.dataset.done) return;
        more.dataset.done = '1';
        const url = previewUrl(p);
        const n = p.needs || {};
        more.innerHTML = `${url ? `<img class="imp-big" src="${esc(url)}" alt="">` : ''}
          ${p.snippet ? `<pre class="imp-snip">${esc(p.snippet)}</pre>` : ''}
          ${p.notes ? `<div class="hint">${esc(plain(p.notes))}</div>` : ''}
          ${p.values ? `<div class="imp-vals">${p.values.map((v) => `<span><i>${esc(v.label || v.key)}</i> ${esc(v.text || '')}</span>`).join('')}</div>` : ''}
          ${(p.cites || []).length && env ? `<div class="hint">${L('Zitiert', 'Cites')} ${esc(p.cites.map((c) => plain(c.title)).join('; '))}</div>` : ''}
          ${(n.missing || []).length ? `<div class="hint">${L('In der Quelle nicht gefunden', 'Not found in the source')}: ${esc(n.missing.join(', '))}</div>` : ''}
          ${(n.missingKeys || []).length ? `<div class="hint">${L('Zitiert ohne .bib-Eintrag', 'Cited without a .bib entry')}: ${esc(n.missingKeys.join(', '))}</div>` : ''}
          ${p.detail && p.needs ? `<div class="hint">${esc(p.detail)}</div>` : ''}
          ${p.unit ? `<div class="hint">${L('In', 'In')} <code>${esc(p.unit)}</code></div>` : ''}`;
      };
    });
    updateButton();
  }

  let importBtn = null;
  let modeSel = null;
  let methodsBox = null;
  let methodsSel = null;
  let customiseSel = null;
  let customiseWrap = null;
  /** Re-show the methods choice (footer select, tick list) after a change, keeping the scroll position. */
  function syncMethods() {
    if (methodsSel) methodsSel.value = methods.mode;
    const top = detailEl.scrollTop;
    renderDetail();
    detailEl.scrollTop = top;
  }
  function updateButton() {
    if (methodsBox) methodsBox.hidden = !(current && current.type === 'env' && (loaded.methods || []).length);
    if (methodsSel) {
      const steps = current && current.type === 'env' && methSteps().length;
      methodsSel.querySelector('[value=short]').disabled = !steps;
      methodsSel.querySelector('[value=custom]').disabled = !steps;
      if (!steps && (methods.mode === 'short' || methods.mode === 'custom')) methods = { ...methods, mode: 'full', eq: true };
      methodsSel.value = methods.mode;
    }
    if (!importBtn) return;
    importBtn.disabled = !chosen.size;
    const env = current && current.type === 'env';
    if (customiseWrap) customiseWrap.hidden = !(env && ((loaded && loaded.pieces) || []).some((p) => chosen.has(p.key) && ['figure', 'table', 'text'].includes(p.kind)));
    importBtn.innerHTML = `${icon('download')}${env ? L('Einfügen', 'Insert') : L('Importieren', 'Import')}${chosen.size ? ` ${chosen.size}` : ''}`;
  }

  async function doEnvImport(mode) {
    const order = loaded.pieces.map((p) => p.key);
    const keys = [...chosen].sort((a, b) => order.indexOf(a) - order.indexOf(b));
    const r = await api('POST', `/api/projects/${ctx.projectId}/import`, { source: { type: 'env', stage: loaded.stage }, keys, mode, methods });
    let man = r.results[0];
    // figures with parts switched off go in as live variants without them (the hub then drops their sentences)
    const variants = {};
    if (mode !== 'copy' && loaded.redraw) {
      for (const [fid, off] of Object.entries(partsOff)) {
        if (!off.size || !keys.includes(`item:${fid}`)) continue;
        try {
          variants[fid] = await api('POST', `/api/projects/${ctx.projectId}/lab/${man.slug}/fork`, { item: fid, mode: 'live', style: { parts: Object.fromEntries([...off].map((p) => [p, { hidden: true }])) } });
        } catch (e) {
          toast(`${e.message} – ${L('die Abbildung wird mit allen Teilen eingefügt', 'the figure goes in with every part')}`, 'error', 8000);
        }
      }
      if (Object.keys(variants).length) man = (await api('GET', `/api/projects/${ctx.projectId}/lab`)).find((b) => b.slug === man.slug) || man;
    }
    await ctx.refreshFiles();
    closeDialog();
    // values of a result that is already here: its methods text is in the report already
    const res = await insertImported(man, keys, { methods: !r.reused && methods.mode !== 'none' && (loaded.methods || []).length > 0, variants, equations: [...withEq].filter((k) => keys.includes(`value:${k}`)) });
    const nref = (loaded.references || []).length;
    toast(L(`${keys.length} ${keys.length === 1 ? 'Teil' : 'Teile'} aus «${current.title}» ${res.inserted ? 'eingefügt' : 'importiert'}${nref ? ` mit ${nref} ${nref === 1 ? 'Literaturangabe' : 'Literaturangaben'}` : ''} · im Lab-Dialog als «${plain(man.title)}»`, `${res.inserted ? 'Inserted' : 'Imported'} ${keys.length} piece${keys.length === 1 ? '' : 's'} from “${current.title}”${nref ? ` with ${nref} reference${nref === 1 ? '' : 's'}` : ''} · in the Lab dialog as “${plain(man.title)}”`), 'ok', 5000);
    if (res.data) toast(L('Datenreihen liegen im Lab-Dialog: wähle dort die Achsen und füge ein Diagramm ein.', 'Data series are in the Lab dialog: choose the axes there and insert a plot.'), 'info', 7000);
    if ((r.warnings || []).length) toast(r.warnings.slice(0, 4).join(' · '), 'info', 12000);
    const edit = customiseSel ? customiseSel.value : 'none';
    if (edit !== 'none' && res.inserted) await customiseImported(man, keys, variants, edit === 'figure' ? ['figure'] : undefined);
    return true;
  }

  async function doImport() {
    if (!chosen.size) return false;
    const mode = modeSel.value;
    importBtn.disabled = true;
    importBtn.innerHTML = `${icon('loader')}${L('Importiere…', 'Importing…')}`;
    try {
      if (current.type === 'env') return await doEnvImport(mode);
      const groups = new Map(); // source JSON -> keys
      for (const key of chosen) {
        let source;
        let k = key;
        if (current.type === 'results') {
          const [project, rest] = key.split('|');
          source = { type: 'report', project };
          k = rest;
        } else source = current.type === 'report' ? { type: 'report', project: current.project } : current.type === 'zip' ? { type: 'zip', stage: current.stage } : { type: 'suite' };
        const sk = JSON.stringify(source);
        if (!groups.has(sk)) groups.set(sk, []);
        groups.get(sk).push(k);
      }
      let last = null;
      const warnings = [];
      for (const [sk, keys] of groups) {
        const r = await api('POST', `/api/projects/${ctx.projectId}/import`, { source: JSON.parse(sk), keys, mode });
        last = r.results[r.results.length - 1] || last;
        warnings.push(...(r.warnings || []));
      }
      await ctx.refreshFiles();
      toast(L(`${chosen.size} ${chosen.size === 1 ? 'Teil' : 'Teile'} importiert${warnings.length ? ' – siehe die Hinweise im nächsten Dialog' : ''}`, `Imported ${chosen.size} piece${chosen.size === 1 ? '' : 's'}${warnings.length ? ' – see the notes in the next dialog' : ''}`), 'ok', 4000);
      if (warnings.length) toast(warnings.slice(0, 4).join(' · '), 'info', 12000);
      closeDialog();
      if (last) ctx.openLab(last.slug);
      return true;
    } catch (e) {
      toast(e.message, 'error', 8000);
      updateButton();
      return false;
    }
  }

  renderSources();
  renderDetail();
  await modal({
    title: L('Aus Folio importieren', 'Import from Folio'),
    body,
    wide: true,
    buttons: [{ label: L('Abbrechen', 'Cancel'), value: null }, { label: L('Importieren', 'Import'), value: 'go', cls: 'primary' }],
    validate: async () => {
      await doImport();
      return false; // doImport closes the dialog itself
    },
    onOpen: (m, close) => {
      m.classList.add('lab-modal');
      closeDialog = () => close(null);
      const footer = m.querySelector('footer');
      importBtn = footer.querySelector('.btn.primary');
      const wrap = h(`<div class="imp-foot">
        <label class="imp-mode" title="${esc(MODE_HINT.live)}">${L('Verknüpfung', 'Link')}
          <select class="input sm"><option value="live">Live</option><option value="pin">${L('Fixiert', 'Pinned')}</option><option value="copy">${L('Kopie', 'Copy')}</option></select></label>
        <label class="imp-methods" title="${esc(L('Methodentext nach den Teilen (Gleichungen und Annahmen der Auswertung). Kurz: die wesentlichen Sätze; Vollständig: alle; Sätze…: unten Sätze ankreuzen. Der volle Text bleibt immer im Ordner des Ergebnisses.', 'Methods text after the pieces (equations and assumptions of the evaluation). Short: the essential sentences; Full: all; Steps: tick sentences below. The full text always stays in the result\'s folder.'))}" hidden>${L('Methodentext', 'Methods')}
          <select class="input sm"><option value="short">${L('Kurz', 'Short')}</option><option value="full">${L('Vollständig', 'Full')}</option><option value="custom">${L('Sätze…', 'Steps…')}</option><option value="none">${L('Keiner', 'None')}</option></select></label>
        <label class="imp-cus" title="${esc(L('Nach dem Einfügen das Bearbeitungsfenster öffnen: Zeitschriften-Layout, Farben, Achsen, Spalten, Legende. Wird als Variante gespeichert; das Original bleibt.', 'After inserting, open the editing window: journal layout, colours, axes, columns, caption. Saved as a variant; the original stays.'))}" hidden>${L('Danach bearbeiten', 'Then edit')}
          <select class="input sm"><option value="figure">${L('Diagramme', 'Graphs')}</option><option value="all">${L('Alle Teile', 'All pieces')}</option><option value="none">${L('Nichts', 'Nothing')}</option></select></label></div>`);
      customiseWrap = wrap.querySelector('.imp-cus');
      customiseSel = customiseWrap.querySelector('select');
      const savedEdit = store('importEdit');
      if (['figure', 'all', 'none'].includes(savedEdit)) customiseSel.value = savedEdit;
      customiseSel.onchange = () => store('importEdit', customiseSel.value);
      modeSel = wrap.querySelector('select');
      modeSel.onchange = () => {
        wrap.querySelector('.imp-mode').title = MODE_HINT[modeSel.value];
        if (current && current.type === 'env') syncMethods();   // a copy cannot leave parts out (no redraw)
      };
      methodsBox = wrap.querySelector('.imp-methods');
      methodsSel = methodsBox.querySelector('select');
      methodsSel.onchange = () => {
        const v = methodsSel.value;
        methods = { mode: v, steps: v === 'custom' ? [...stepIds()] : null, eq: v === 'full' ? true : v === 'custom' ? methods.eq : false, ...(methods.edits ? { edits: methods.edits } : {}) };
        syncMethods();
      };
      footer.insertBefore(wrap, footer.firstChild);
      updateButton();
    },
  });
}
