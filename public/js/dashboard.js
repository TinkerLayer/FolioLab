import { api, esc, h, icon, modal, prompt, confirmBox, toast, contextMenu, relTime, applyTheme, isDark, ENGINE_NAMES } from './ui.js';
import { L, plural, locale, applyStatic, langSwitch } from './i18n.js';
import { openCombine } from './combine.js';

const $ = (s) => document.querySelector(s);
let projects = [];
let templates = [];

applyStatic();
$('#lang-slot').replaceWith(langSwitch());
$('#new-btn').innerHTML = `${icon('plus')}${esc(L('Neuer Bericht', 'New report'))}`;
$('#upload-btn').innerHTML = `${icon('upload')}${esc(L('.zip hochladen', 'Upload .zip'))}`;
$('#export-btn').innerHTML = `${icon('download')}${esc(L('Exportieren…', 'Export…'))}`;
$('#combine-btn').innerHTML = `${icon('merge')}${esc(L('Projekte zusammenführen', 'Combine projects'))}`;
$('#dash-tip').innerHTML = L(
  'Tipp: Ziehe ein <b>.zip</b> eines bestehenden LaTeX-Projekts (z. B. einen Overleaf-Download oder ein Folio-Backup) irgendwo auf diese Seite, um es zu importieren. Arbeitest du mit Co-Autoren? Mit <b>Projekte zusammenführen</b> fügst du deren .zip-Exporte zu einem Dokument zusammen.',
  'Tip: drop a <b>.zip</b> of an existing LaTeX project (for example an Overleaf download or a Folio backup) anywhere on this page to import it. Working with co-authors? Use <b>Combine projects</b> to merge their .zip exports into one document.'
);
$('#search').setAttribute('placeholder', L('Berichte suchen…', 'Search reports…'));
$('#combine-btn').onclick = async () => {
  const p = await openCombine({ projects });
  if (p) await load();
};
// While the Combine window is open, dropped files belong to it, not to the page-wide import.
const combineOpen = () => !!document.querySelector('.cmb-backdrop');

function themeIcon() {
  $('#theme-btn').innerHTML = icon(isDark() ? 'sun' : 'moon');
}
$('#theme-btn').onclick = () => {
  applyTheme(isDark() ? 'light' : 'dark');
  themeIcon();
};
themeIcon();

async function loadStatus() {
  const el = $('#tex-status');
  try {
    const s = await api('GET', '/api/status');
    if (s.tex.found) {
      el.className = 'pill ok';
      el.innerHTML = `<span class="dot"></span>${esc(s.tex.distribution)} ${esc(L('bereit', 'ready'))}`;
      el.title = s.tex.binDir;
    } else {
      el.className = 'pill err';
      el.innerHTML = `<span class="dot"></span>${esc(L('Kein TeX gefunden', 'No TeX found'))}`;
      const b = $('#tex-banner');
      b.classList.remove('hidden');
      b.innerHTML = L(
        '<b>Es wurde keine LaTeX-Distribution gefunden.</b> Führe <code>setup.ps1</code> im Folio-Ordner aus (es installiert eine portable MiKTeX) und starte Folio neu.',
        '<b>No LaTeX distribution was found.</b> Run <code>setup.ps1</code> in the Folio folder (it installs a portable MiKTeX), then restart Folio.'
      );
    }
  } catch (e) {
    el.innerHTML = '<span class="dot"></span>';
    toast(L('Der Folio-Server ist nicht erreichbar: ', 'Cannot reach the Folio server: ') + e.message, 'error');
  }
}

// ---------------------------------------------------------------- analysis modules
// UI-17: the card shows the module's own header icon (module.json "icon_svg", inner markup of a 24×24 stroke icon).
// Only plain shapes and geometry attributes are kept; anything else falls back to the generic icon named in "icon".
const SVG_TAGS = new Set(['path', 'circle', 'rect', 'line', 'polyline', 'polygon', 'ellipse', 'g']);
const SVG_ATTRS = new Set(['d', 'cx', 'cy', 'r', 'rx', 'ry', 'x', 'y', 'x1', 'y1', 'x2', 'y2', 'width', 'height', 'points', 'transform', 'fill', 'opacity', 'stroke-width']);
function modIcon(m) {
  const src = typeof m.icon_svg === 'string' ? m.icon_svg.trim() : '';
  if (src && src.length < 4000) {
    try {
      const doc = new DOMParser().parseFromString(`<svg xmlns="http://www.w3.org/2000/svg">${src}</svg>`, 'image/svg+xml');
      const root = doc.documentElement;
      const ok = (el) => SVG_TAGS.has(el.localName) && [...el.attributes].every((a) => SVG_ATTRS.has(a.name) && !/url\(|script:|[<>]/i.test(a.value)) && [...el.children].every(ok);
      if (root.localName === 'svg' && !doc.getElementsByTagName('parsererror').length && root.children.length && [...root.children].every(ok)) {
        const build = (el) => `<${el.localName}${[...el.attributes].map((a) => ` ${a.name}="${esc(a.value)}"`).join('')}>${[...el.children].map(build).join('')}</${el.localName}>`;
        return `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${[...root.children].map(build).join('')}</svg>`;
      }
    } catch { /* fall back */ }
  }
  return icon(m.icon || 'chart');
}
async function loadModules() {
  const host = $('#modules');
  let mods = [];
  try {
    mods = await api('GET', '/api/modules');
  } catch (e) {
    host.innerHTML = `<div class="empty">${esc(L('Die Analysemodule konnten nicht aufgelistet werden: ', 'Could not list analysis modules: '))}${esc(e.message)}</div>`;
    return;
  }
  host.innerHTML = '';
  const en = L(false, true);
  for (const m of mods) {
    const planned = m.status !== 'ready';
    const state = planned ? 'planned' : m.state;
    const badge = { planned: L('Geplant', 'Planned'), running: L('Läuft', 'Running'), starting: L('Startet', 'Starting'), error: L('Fehler', 'Error'), stopped: '' }[state] || '';
    // the module's own name is German; the English name is shown first only when the page is English
    const name = en && m.name_en && m.name_en !== m.name ? `${esc(m.name_en)} <span class="muted" style="font-weight:400">· ${esc(m.name)}</span>` : esc(m.name);
    const desc = en ? m.description_en || m.description || '' : m.description || m.description_en || '';
    const card = h(`<${planned ? 'div' : 'a'} class="mod-card ${planned ? 'planned' : ''}" ${planned ? '' : `href="${esc(m.url)}"`} style="--mod:${esc(m.color || '')}">
      <div class="mod-icon">${modIcon(m)}</div>
      <div class="mod-head"><b>${name}</b>${badge ? `<span class="mod-badge ${esc(state)}">${esc(badge)}</span>` : ''}</div>
      <div class="mod-desc">${esc(desc)}</div>
      <div class="mod-meta">${(m.accepts || []).map(esc).join(' ')}${m.error ? ` · <span style="color:var(--err)">${esc(m.error)}</span>` : ''}</div>
      ${planned ? '' : `<div class="mod-env" data-env="${esc(m.id)}" hidden></div>`}
    </${planned ? 'div' : 'a'}>`);
    if (planned) card.title = L('Dieses Modul ist geplant. Siehe docs/MODULES.md.', 'This module is planned. See docs/MODULES.md to build it.');
    host.appendChild(card);
  }
  host.appendChild(h(`<div class="mod-card add" title="${esc(L('Ein Ordner mit einer module.json unter modules/ fügt ein Modul hinzu', 'Add a folder with a module.json under modules/'))}">${L('Weitere Analysen können als Module eingebunden werden.<br>Siehe docs/MODULES.md', 'More analyses plug in as modules.<br>See docs/MODULES.md')}</div>`));
  loadEnvs();
}

// UI-09: which environment each module opens in the active project; switching happens on the module's overview
async function loadEnvs() {
  let s;
  try {
    s = await api('GET', '/api/suite/envs');
  } catch {
    return;
  }
  document.querySelectorAll('[data-env]').forEach((el) => {
    const e = s.modules[el.dataset.env];
    el.hidden = !(e && e.active);
    if (!e || !e.active) return;
    el.innerHTML = `${icon('layers')}<span class="me-n">${esc(e.active.name)}${e.count > 1 ? ` <span class="muted">+${e.count - 1}</span>` : ''}</span>${e.active.title ? `<span class="me-t muted">· ${esc(e.active.title)}</span>` : ''}`;
    el.title = `${e.active.name}${e.active.title ? ' · ' + e.active.title : ''}\n${L('Offene Umgebung in diesem Projekt', 'Open environment in this project')}${e.count > 1 ? L(` (${e.count} Umgebungen; Wechsel auf der Übersicht des Moduls)`, ` (${e.count} environments; switch on the module's overview)`) : ''}`;
  });
}
window.addEventListener('suite-changed', loadEnvs);

async function load() {
  projects = await api('GET', '/api/projects');
  render();
  loadTrash().catch(() => {});
}

// ---------------------------------------------------------------- trash: a deleted report stays restorable for 30 days
let trashFold = null;
async function loadTrash() {
  const items = await api('GET', '/api/trash');
  if (!trashFold) {
    trashFold = h('<details class="trash-fold" style="margin-top:18px"><summary class="muted" style="cursor:pointer;font-size:13px"></summary><div class="trash-body" style="margin-top:8px"></div></details>');
    $('#list').after(trashFold);
  }
  trashFold.hidden = !items.length;
  trashFold.querySelector('summary').textContent = L(`Papierkorb (${items.length}) · gelöschte Berichte bleiben 30 Tage erhalten`, `Trash (${items.length}) · deleted reports are kept 30 days`);
  const body = trashFold.querySelector('.trash-body');
  body.innerHTML = '';
  for (const it of items) {
    const row = h(`<div class="trash-row" style="display:flex;align-items:center;gap:10px;padding:5px 0">
      <span style="flex:1">${esc(it.name)} <span class="muted">· ${esc(L('gelöscht ', 'deleted '))}${esc(relTime(it.at))}${esc(L(', endgültig entfernt am ', ', removed for good '))}${esc(new Date(it.expires).toLocaleDateString(locale()))}</span></span>
      <button class="btn sm">${esc(L('Wiederherstellen', 'Restore'))}</button></div>`);
    row.querySelector('button').onclick = async () => {
      try {
        await api('POST', `/api/trash/${encodeURIComponent(it.entry)}/restore`);
        toast(L(`${it.name} wiederhergestellt`, `Restored ${it.name}`));
        await load();
      } catch (e) {
        toast(e.message, 'error');
      }
    };
    body.appendChild(row);
  }
}

function render() {
  const q = $('#search').value.trim().toLowerCase();
  const list = projects.filter((p) => !q || p.name.toLowerCase().includes(q));
  const host = $('#list');
  if (!projects.length) {
    host.innerHTML = `<div class="empty"><h3>${esc(L('Noch keine Berichte', 'No reports yet'))}</h3><p>${L('Lege einen Bericht aus einer Vorlage an (z. B. <b>Laborbericht</b>), lade ein .zip hoch oder sende Ergebnisse aus einer Analyse oben.', 'Create a report from a template (try <b>Lab report</b>), upload a .zip, or send results from an analysis above.')}</p>
      <button class="btn primary" id="empty-new">${icon('plus')}${esc(L('Neuer Bericht', 'New report'))}</button></div>`;
    $('#empty-new').onclick = newProject;
    return;
  }
  if (!list.length) {
    host.innerHTML = `<div class="empty">${esc(L('Kein Projekt passt zu', 'No projects match'))} “${esc(q)}”.</div>`;
    return;
  }
  host.innerHTML = `<table class="proj-table"><thead><tr><th>${esc(L('Name', 'Name'))}</th><th style="width:150px">${esc(L('Compiler', 'Compiler'))}</th><th style="width:160px">${esc(L('Zuletzt geändert', 'Last modified'))}</th><th style="width:200px"><span class="sr-only">${esc(L('Aktionen', 'Actions'))}</span></th></tr></thead><tbody></tbody></table>`;
  const tbody = host.querySelector('tbody');
  for (const p of list) {
    if (p.damaged) {
      // meta.json is unreadable: the files are still there; Recover rebuilds the project info from them
      const dr = h(`<tr>
        <td colspan="3"><div class="proj-name">${icon('file-text')}<span>${esc(L('Beschädigtes Projekt', 'Damaged project'))} ${esc(p.id)}</span> <span class="muted">· ${esc(L('die Projektinfo-Datei ist beschädigt; die Dateien sind unberührt', 'the project info file is damaged; the files are untouched'))}</span></div></td>
        <td><div class="proj-actions"><button class="btn sm" data-a="recover">${esc(L('Wiederherstellen', 'Recover'))}</button></div></td></tr>`);
      dr.querySelector('[data-a]').onclick = () => action('recover', p);
      tbody.appendChild(dr);
      continue;
    }
    const dlPdf = p.pdfStale ? L('PDF herunterladen (der letzte Lauf ist fehlgeschlagen: dieses PDF ist älter als der Text)', 'Download PDF (the last compile failed: this PDF is older than the text)') : L('PDF herunterladen', 'Download PDF');
    // the name is a real link (keyboard and middle click); the row and the buttons work as before
    const tr = h(`<tr>
      <td><div class="proj-name">${icon('file-text')}<a class="proj-link" href="/project/${esc(p.id)}">${esc(p.name)}</a></div></td>
      <td class="muted">${esc(ENGINE_NAMES[p.engine] || p.engine)}</td>
      <td class="muted" title="${esc(new Date(p.modified).toLocaleString(locale()))}">${esc(relTime(p.modified))}</td>
      <td><div class="proj-actions">
        <button class="btn ghost icon sm" data-a="pdf" title="${esc(dlPdf)}" aria-label="${esc(dlPdf)}" ${p.hasPdf ? '' : 'disabled'}>${icon('pdf')}</button>
        <button class="btn ghost icon sm" data-a="zip" title="${esc(L('Quelltext und Einstellungen herunterladen (.zip, Backup)', 'Download source and settings (.zip, backup)'))}" aria-label="${esc(L('Backup herunterladen (.zip)', 'Download backup (.zip)'))}">${icon('download')}</button>
        <button class="btn ghost icon sm" data-a="copy" title="${esc(L('Duplizieren', 'Duplicate'))}" aria-label="${esc(L('Duplizieren', 'Duplicate'))}">${icon('copy')}</button>
        <button class="btn ghost icon sm" data-a="rename" title="${esc(L('Umbenennen', 'Rename'))}" aria-label="${esc(L('Umbenennen', 'Rename'))}">${icon('edit')}</button>
        <button class="btn ghost icon sm danger" data-a="delete" title="${esc(L('Löschen', 'Delete'))}" aria-label="${esc(L('Löschen', 'Delete'))}">${icon('trash')}</button>
      </div></td></tr>`);
    tr.onclick = (e) => {
      if (e.target.closest('a')) return; // the link navigates itself
      const a = e.target.closest('[data-a]');
      if (a) {
        e.stopPropagation();
        action(a.dataset.a, p);
      } else location.href = `/project/${p.id}`;
    };
    tr.oncontextmenu = (e) => {
      e.preventDefault();
      rowMenu(e.clientX, e.clientY, p);
    };
    tr.onkeydown = (e) => {
      // Menu key or Shift+F10 opens the same menu as a right click
      if (e.key === 'ContextMenu' || (e.shiftKey && e.key === 'F10')) {
        e.preventDefault();
        const r = tr.getBoundingClientRect();
        rowMenu(r.left + 24, r.bottom - 4, p);
      }
    };
    tbody.appendChild(tr);
  }
}

function rowMenu(x, y, p) {
  contextMenu(x, y, [
    { label: L('Öffnen', 'Open'), icon: 'eye', action: () => (location.href = `/project/${p.id}`) },
    { label: L('Umbenennen', 'Rename'), icon: 'edit', action: () => action('rename', p) },
    { label: L('Duplizieren', 'Duplicate'), icon: 'copy', action: () => action('copy', p) },
    { label: L('Backup herunterladen (.zip)', 'Download backup (.zip)'), icon: 'download', action: () => action('zip', p) },
    { label: L('Portables LaTeX herunterladen (.zip)', 'Download portable LaTeX (.zip)'), icon: 'download', action: () => action('portable', p) },
    p.hasPdf ? { label: L('PDF herunterladen', 'Download PDF'), icon: 'pdf', action: () => action('pdf', p) } : null,
    '-',
    { label: L('Löschen', 'Delete'), icon: 'trash', danger: true, action: () => action('delete', p) },
  ]);
}

async function action(a, p) {
  try {
    // an export fixes the current revision of every result (the download itself changes nothing on the server)
    const issue = (how) => api('POST', `/api/projects/${p.id}/issue`, { how }).catch(() => {});
    if (a === 'pdf') {
      await issue('pdf');
      location.href = `/api/projects/${p.id}/output.pdf?download=1`;
    } else if (a === 'zip') {
      await issue('zip');
      location.href = `/api/projects/${p.id}/zip`;
    } else if (a === 'portable') {
      await issue('zip');
      location.href = `/api/projects/${p.id}/zip?portable=1`;
    } else if (a === 'recover') {
      await api('POST', `/api/projects/${p.id}/recover`);
      toast(L('Projekt wiederhergestellt', 'Project recovered'));
      await load();
    } else if (a === 'copy') {
      // the default is the smaller copy: current files only; file history and the file trash only when asked for
      let withHistory = false;
      const go = await modal({
        title: L('Projekt duplizieren', 'Duplicate project'),
        body: `<p style="margin:0 0 10px">${L(`<b>${esc(p.name)}</b> wird kopiert.`, `<b>${esc(p.name)}</b> will be copied.`)}</p>
          <label class="check"><input type="checkbox" id="dup-history"><span>${esc(L('Dateiverlauf und gelöschte Dateien mitkopieren', 'Include file history and deleted files'))}</span></label>
          <div class="hint">${esc(L('Ohne Haken enthält die Kopie nur die aktuellen Dateien und bleibt klein.', 'Without it the copy holds only the current files and stays small.'))}</div>`,
        buttons: [{ label: L('Abbrechen', 'Cancel'), value: null }, { label: L('Duplizieren', 'Duplicate'), value: 'ok', cls: 'primary' }],
        onOpen: (m) => { m.querySelector('#dup-history').addEventListener('change', (e) => { withHistory = e.target.checked; }); },
      });
      if (!go) return;
      await api('POST', `/api/projects/${p.id}/duplicate`, { history: withHistory });
      toast(L('Projekt dupliziert', 'Project duplicated'));
      await load();
    } else if (a === 'rename') {
      const name = await prompt(L('Projekt umbenennen', 'Rename project'), L('Projektname', 'Project name'), p.name, { okLabel: L('Umbenennen', 'Rename') });
      if (name) {
        await api('PATCH', `/api/projects/${p.id}`, { name });
        await load();
      }
    } else if (a === 'delete') {
      const ok = await confirmBox(
        L('Projekt löschen', 'Delete project'),
        L(`<b>${esc(p.name)}</b> und alle Dateien in den Papierkorb verschieben? Unter der Liste kannst du es 30 Tage lang wiederherstellen; danach wird es endgültig entfernt.`, `Move <b>${esc(p.name)}</b> and all its files to the trash? You can restore it from the trash below the list for 30 days; after that it is removed for good.`),
        { okLabel: L('In den Papierkorb', 'Move to trash'), danger: true }
      );
      if (ok) {
        await api('DELETE', `/api/projects/${p.id}`);
        toast(L('Projekt in den Papierkorb verschoben', 'Project moved to the trash'));
        await load();
      }
    }
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function newProject() {
  if (!templates.length) templates = await api('GET', '/api/templates');
  let selected = templates[0]?.id || 'blank';
  const body = h(`<div>
    <label class="field"><span>${esc(L('Projektname', 'Project name'))}</span><input class="input" id="np-name" placeholder="${esc(L('Mein Dokument', 'My document'))}"></label>
    <div style="font-size:12.5px;font-weight:600;color:var(--text-muted);margin:4px 0 8px">${esc(L('Vorlage', 'Template'))}</div>
    <div class="tpl-grid"></div></div>`);
  const grid = body.querySelector('.tpl-grid');
  const en = L(false, true);
  for (const t of templates) {
    // templates carry an English name and description; a German one (name_de, description_de) is used when present
    const tname = (!en && t.name_de) || t.name;
    const tdesc = (!en && t.description_de) || t.description || '';
    const c = h(`<button class="tpl-card ${t.id === selected ? 'selected' : ''}" data-id="${esc(t.id)}">
      <div class="tpl-icon">${icon(t.icon || 'file')}</div><b>${esc(tname)}</b><span>${esc(tdesc)}</span></button>`);
    c.onclick = () => {
      selected = t.id;
      grid.querySelectorAll('.tpl-card').forEach((x) => x.classList.toggle('selected', x === c));
    };
    c.ondblclick = () => body.closest('.modal').querySelector('.btn.primary').click();
    grid.appendChild(c);
  }
  const res = await modal({
    title: L('Neues Projekt', 'New project'),
    body,
    wide: true,
    buttons: [
      { label: L('Abbrechen', 'Cancel'), value: null },
      { label: L('Projekt anlegen', 'Create project'), value: 'ok', cls: 'primary' },
    ],
  });
  if (!res) return;
  try {
    const name = body.querySelector('#np-name').value.trim();
    const p = await api('POST', '/api/projects', { name, template: selected });
    location.href = `/project/${p.id}`;
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function importZip(file) {
  if (!/\.zip$/i.test(file.name)) return toast(L('Bitte wähle eine .zip-Datei', 'Please choose a .zip file'), 'error');
  toast(L(`${file.name} wird importiert…`, `Importing ${file.name}…`));
  try {
    const p = await api('POST', `/api/projects/import?name=${encodeURIComponent(file.name)}`, file);
    if (p.skipped && p.skipped.length) {
      // files the importer left out (unsafe path, encrypted, damaged, name clash): say so before opening the project
      const n = p.skipped.length;
      const rows = p.skipped.slice(0, 40).map((s) => `<li><code>${esc(s.name)}</code> · ${esc(s.reason)}</li>`).join('');
      await modal({
        title: L(`${n} ${plural(n, 'Datei wurde', 'Dateien wurden', 'file was', 'files were')} nicht importiert`, `${n} ${plural(n, 'Datei wurde', 'Dateien wurden', 'file was', 'files were')} not imported`),
        body: `<p>${esc(L('Das Projekt wurde angelegt, aber diese Einträge des ZIP-Archivs konnten nicht importiert werden:', 'The project was created, but these entries of the ZIP file could not be imported:'))}</p><ul style="max-height:240px;overflow:auto">${rows}</ul>${n > 40 ? `<p class="muted">${esc(L(`…und ${n - 40} weitere.`, `…and ${n - 40} more.`))}</p>` : ''}`,
        buttons: [{ label: L('Projekt öffnen', 'Open project'), value: true, cls: 'primary' }],
      });
    }
    if (p.shellEscapeWas) {
      // the backup had shell-escape on; it is never switched on from a file
      await modal({
        title: L('Shell-Escape ist aus', 'Shell-escape is off'),
        body: `<p>${esc(L('Das Backup hatte Shell-Escape eingeschaltet. Aus Sicherheitsgründen wird es beim Import nie automatisch eingeschaltet. Schalte es in den Einstellungen des Projekts wieder ein, wenn du dem Dokument vertraust und es brauchst (z. B. für minted).', 'The backup had shell-escape switched on. For safety it is never switched on by an import. Turn it on again in the project settings if you trust the document and need it (for example for minted).'))}</p>`,
        buttons: [{ label: L('Projekt öffnen', 'Open project'), value: true, cls: 'primary' }],
      });
    }
    location.href = `/project/${p.id}`;
  } catch (e) {
    toast(L('Import fehlgeschlagen: ', 'Import failed: ') + e.message, 'error');
  }
}

$('#new-btn').onclick = newProject;
$('#upload-btn').onclick = () => $('#zip-input').click();
$('#zip-input').onchange = (e) => e.target.files[0] && importZip(e.target.files[0]);
$('#search').oninput = render;

let dragDepth = 0;
let overlay = null;
window.addEventListener('dragenter', (e) => {
  if (!e.dataTransfer.types.includes('Files') || combineOpen()) return;
  dragDepth++;
  if (!overlay) {
    overlay = h(`<div class="drop-overlay">${esc(L('.zip ablegen, um es als Projekt zu importieren', 'Drop a .zip to import it as a project'))}</div>`);
    document.body.appendChild(overlay);
  }
});
window.addEventListener('dragleave', () => {
  if (--dragDepth <= 0 && overlay) {
    overlay.remove();
    overlay = null;
    dragDepth = 0;
  }
});
window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', (e) => {
  e.preventDefault();
  dragDepth = 0;
  overlay?.remove();
  overlay = null;
  if (combineOpen()) return;
  const f = e.dataTransfer.files[0];
  if (f) importZip(f);
});

loadStatus();
loadModules();
load().catch((e) => toast(e.message, 'error'));
