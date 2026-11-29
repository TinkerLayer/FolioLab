// Folio editor: wires together file tree, Monaco, PDF preview, compile pipeline and dialogs.
import { api, fileUrl, esc, h, icon, modal, prompt, confirmBox, toast, contextMenu, applyTheme, isDark, store, fmtSize, relTime, ENGINE_NAMES } from '../ui.js';
import { registerLatex, languageFor, outline } from './latex-lang.js';
import { PdfViewer } from './pdfviewer.js';
import { FileTree, IMAGE_RE, BINARY_RE } from './filetree.js';
import { initLab, openLab, customiseAtCursor, removeResult, texEsc } from './lab.js';
import { initValues, showValues, toggleValues, valueSuggestions, valueHover } from './values.js';
import { floatPlan, preambleInputs } from './labuses.mjs';
import { initImport, openImport } from './import.js';
import { initManager, openManager } from './manager.js';
import { initTools, openSearch, openHistory, initWordCount, scheduleWordCount, askRefs } from './tools.js';
import * as spell from './spell.js';
import { L, lang, setLang, applyStatic, plural } from '../i18n.js';

const $ = (s) => document.querySelector(s);
applyStatic();
const projectId = location.pathname.split('/')[2];
const LATEX_IMG_RE = /\.(png|jpe?g|pdf|eps)$/i;

let monaco;
let editor;
let project;
let files = [];
let symbols = { labels: [], cites: [], commands: [], files: [] };
const models = new Map(); // path -> { model, savedVersion, saving, timer, viewState }
let tabs = [];
let activePath = null;
let lastTexPath = null;
let lastResult = null;
let compiling = false;
let pendingCompile = false;
let logsOpen = false;
let logsTab = 'errors';
let texStatus = null;

const settings = {
  autoCompile: store('autoCompile') ?? false,
  fontSize: store('fontSize') ?? 14,
  wordWrap: store('wordWrap') ?? true,
  layout: store('layout') || 'split',
  sidebar: store('sidebar') ?? true,
};

// ---------------------------------------------------------------- static UI
document.querySelectorAll('[data-icon]').forEach((el) => {
  el.insertAdjacentHTML('afterbegin', icon(el.dataset.icon));
});
const labelled = { figure: L('Abbildung', 'Figure'), table: L('Tabelle', 'Table'), plot: L('Diagramm', 'Plot'), cite: L('Zitat', 'Cite'), lab: 'Lab', values: L('Werte', 'Values'), import: 'Import' };
document.querySelectorAll('[data-fmt]').forEach((b) => {
  if (labelled[b.dataset.fmt]) b.insertAdjacentHTML('beforeend', `<span>${labelled[b.dataset.fmt]}</span>`);
});
$('#btn-sync-fwd').insertAdjacentHTML('beforeend', '<span>PDF</span>');
$('#pdf-empty-hint').innerHTML = L('Drücke <kbd>Strg</kbd>+<kbd>S</kbd> oder klicke auf Neu kompilieren.', 'Press <kbd>Ctrl</kbd>+<kbd>S</kbd> or click Recompile.');

function themeIcon() {
  $('#btn-theme').innerHTML = icon(isDark() ? 'sun' : 'moon');
  if (monaco) monaco.editor.setTheme(isDark() ? 'folio-dark' : 'folio-light');
}
$('#btn-theme').onclick = () => {
  applyTheme(isDark() ? 'light' : 'dark');
  themeIcon();
};
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', themeIcon);
themeIcon();

// ---------------------------------------------------------------- layout
const mainEl = $('#main');
function applyLayout() {
  mainEl.classList.toggle('layout-editor', settings.layout === 'editor');
  mainEl.classList.toggle('layout-pdf', settings.layout === 'pdf');
  mainEl.classList.toggle('no-sidebar', !settings.sidebar);
  document.querySelectorAll('[data-layout]').forEach((b) => b.classList.toggle('active', b.dataset.layout === settings.layout));
  $('#btn-sidebar').classList.toggle('active', settings.sidebar);
  applySizes();
}
// Pane sizes are kept as fractions of the window (sidebar, PDF) or of the sidebar (outline), so a layout keeps its
// proportions on another screen. Older pixel values (sidebarW, pdfW) are converted once.
const W = () => window.innerWidth;
function paneFrac(key, legacy) {
  let f = store(key);
  if (typeof f !== 'number') {
    const px = store(legacy);
    if (typeof px === 'number' && px > 0) { f = px / W(); store(key, f); }
  }
  return typeof f === 'number' && f > 0 ? f : null;
}
function applySizes() {
  const sf = paneFrac('sidebarF', 'sidebarW');
  const pf = paneFrac('pdfF', 'pdfW');
  const of = store('outlineF');
  const set = (v, val) => (val === null ? mainEl.style.removeProperty(v) : mainEl.style.setProperty(v, val));
  set('--sidebar-w', sf ? Math.round(Math.max(150, Math.min(0.5 * W(), sf * W()))) + 'px' : null);
  set('--pdf-w', pf ? Math.round(Math.max(220, Math.min(W() - 300, pf * W()))) + 'px' : null);
  set('--outline-h', typeof of === 'number' && of > 0 ? Math.round(100 * Math.max(0.1, Math.min(0.9, of))) + '%' : null);
}
window.addEventListener('resize', applySizes);
document.querySelectorAll('[data-layout]').forEach((b) => {
  b.onclick = () => {
    settings.layout = b.dataset.layout;
    store('layout', settings.layout);
    applyLayout();
  };
});
$('#btn-sidebar').onclick = () => {
  settings.sidebar = !settings.sidebar;
  store('sidebar', settings.sidebar);
  applyLayout();
};
function bindGutter(gutter, onMove, onReset) {
  gutter.title = L('Ziehen zum Skalieren; Doppelklick setzt zurück', 'Drag to resize; double-click resets');
  if (onReset) gutter.addEventListener('dblclick', () => { onReset(); applySizes(); });
  gutter.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    gutter.setPointerCapture(e.pointerId);
    gutter.classList.add('dragging');
    document.body.classList.add('resizing');
    document.body.classList.toggle('rows', gutter.classList.contains('hgutter'));
    const move = (ev) => onMove(ev.clientX, ev.clientY);
    const up = () => {
      gutter.classList.remove('dragging');
      document.body.classList.remove('resizing', 'rows');
      gutter.removeEventListener('pointermove', move);
      gutter.removeEventListener('pointerup', up);
    };
    gutter.addEventListener('pointermove', move);
    gutter.addEventListener('pointerup', up);
  });
}
bindGutter($('#gutter-side'), (x) => {
  const w = Math.max(150, Math.min(0.5 * W(), x));
  mainEl.style.setProperty('--sidebar-w', w + 'px');
  store('sidebarF', w / W());
}, () => { store('sidebarF', null); store('sidebarW', null); });
bindGutter($('#gutter-pdf'), (x) => {
  const w = Math.max(220, Math.min(W() - 300, W() - x));
  mainEl.style.setProperty('--pdf-w', w + 'px');
  store('pdfF', w / W());
}, () => { store('pdfF', null); store('pdfW', null); });
// Files / Outline split in the sidebar
bindGutter($('#gutter-outline'), (x, y) => {
  const sb = $('.sidebar').getBoundingClientRect();
  const f = Math.max(0.1, Math.min(0.9, (sb.bottom - y) / sb.height));
  mainEl.style.setProperty('--outline-h', Math.round(100 * f) + '%');
  store('outlineF', f);
}, () => store('outlineF', null));
applyLayout();

$('#outline-toggle').onclick = () => {
  const s = $('#outline-section');
  s.classList.toggle('collapsed');
  $('#outline-toggle').setAttribute('aria-expanded', String(!s.classList.contains('collapsed')));
  store('outlineCollapsed', s.classList.contains('collapsed'));
};
if (store('outlineCollapsed')) $('#outline-section').classList.add('collapsed');

// ---------------------------------------------------------------- PDF viewer
const pdf = new PdfViewer($('#pdf-scroll'), {
  onDoubleClick: syncInverse,
  onChange: updatePdfToolbar,
});
function updatePdfToolbar() {
  const n = pdf.numPages;
  $('#page-label').textContent = n ? L(`Seite ${pdf.currentPage()} von ${n}`, `Page ${pdf.currentPage()} of ${n}`) : '';
  $('#zoom-label').textContent = n ? Math.round(pdf.currentZoom() * 100) + '%' : '';
  $('#zoom-fit').classList.toggle('active', pdf.mode === 'page-width');
}
$('#zoom-in').onclick = () => pdf.zoomIn();
$('#zoom-out').onclick = () => pdf.zoomOut();
$('#zoom-fit').onclick = () => pdf.setMode('page-width');
$('#zoom-label').onclick = (e) => {
  const r = e.target.getBoundingClientRect();
  contextMenu(r.left, r.bottom + 4, [
    { label: L('Breite anpassen', 'Fit width'), icon: 'fit-width', action: () => pdf.setMode('page-width') },
    { label: L('Seite einpassen', 'Fit page'), icon: 'eye', action: () => pdf.setMode('page-fit') },
    '-',
    ...[0.5, 0.75, 1, 1.25, 1.5, 2, 3].map((z) => ({ label: `${z * 100}%`, action: () => pdf.setZoom(z) })),
  ]);
};
$('#pdf-open').href = `/api/projects/${projectId}/output.pdf`;

// Search in the PDF: a button in the PDF toolbar and Ctrl+F while the focus is in the PDF pane (elsewhere Ctrl+F stays the editor's or the browser's)
const findBar = $('#pdf-find');
const findQ = $('#pdf-find-q');
pdf.onSearch = (n, i) => {
  $('#pdf-find-count').textContent = !findQ.value.trim() ? '' : n ? `${i + 1} / ${n}` : L('Nichts gefunden', 'No matches');
};
function openPdfFind() {
  findBar.classList.remove('hidden');
  $('#pdf-find-btn').setAttribute('aria-expanded', 'true');
  findQ.focus();
  findQ.select();
  if (findQ.value.trim() && !pdf.query) pdf.search(findQ.value);
}
function closePdfFind() {
  findBar.classList.add('hidden');
  $('#pdf-find-btn').setAttribute('aria-expanded', 'false');
  pdf.clearSearch();
  $('#pdf-scroll').focus();
}
$('#pdf-find-btn').onclick = () => (findBar.classList.contains('hidden') ? openPdfFind() : closePdfFind());
$('#pdf-find-close').onclick = closePdfFind;
$('#pdf-find-next').onclick = () => pdf.findStep(1);
$('#pdf-find-prev').onclick = () => pdf.findStep(-1);
let findTimer;
findQ.addEventListener('input', () => {
  clearTimeout(findTimer);
  findTimer = setTimeout(() => pdf.search(findQ.value), 200);
});
findQ.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    e.preventDefault();
    if (pdf.query === findQ.value) pdf.findStep(e.shiftKey ? -1 : 1);
    else pdf.search(findQ.value);
  } else if (e.key === 'Escape') {
    e.preventDefault();
    e.stopPropagation();
    closePdfFind();
  }
});
document.addEventListener(
  'keydown',
  (e) => {
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'f' && document.activeElement?.closest?.('.pdf-pane') && pdf.numPages) {
      e.preventDefault();
      openPdfFind();
    } else if (e.key === 'Escape' && !findBar.classList.contains('hidden') && document.activeElement?.closest?.('.pdf-pane') && !document.querySelector('.modal-backdrop')) {
      e.preventDefault();
      e.stopPropagation();
      closePdfFind();
    }
  },
  true
);

// ---------------------------------------------------------------- monaco
function loadMonaco() {
  return new Promise((resolve, reject) => {
    window.MonacoEnvironment = { getWorkerUrl: () => '/vendor/monaco/vs/base/worker/workerMain.js' };
    window.require.config({ paths: { vs: '/vendor/monaco/vs' } });
    window.require(['vs/editor/editor.main'], () => resolve(window.monaco), reject);
  });
}

function createEditor() {
  registerLatex(monaco, () => symbols, figureStaysNow, { suggest: valueSuggestions, hover: valueHover });
  monaco.editor.registerCommand('folio.loadFloat', () => ensurePackage('float'));
  editor = monaco.editor.create($('#monaco'), {
    model: null,
    theme: isDark() ? 'folio-dark' : 'folio-light',
    automaticLayout: true,
    fontSize: settings.fontSize,
    fontFamily: '"Cascadia Code", "Cascadia Mono", Consolas, "JetBrains Mono", monospace',
    fontLigatures: false,
    wordWrap: settings.wordWrap ? 'on' : 'off',
    minimap: { enabled: false },
    scrollBeyondLastLine: false,
    tabSize: 2,
    insertSpaces: true,
    quickSuggestions: false,
    wordBasedSuggestions: 'off',
    suggestOnTriggerCharacters: true,
    snippetSuggestions: 'inline',
    suggest: { showWords: false, preview: true },
    unicodeHighlight: { ambiguousCharacters: false, invisibleCharacters: false },
    renderLineHighlight: 'line',
    padding: { top: 8 },
    smoothScrolling: true,
    bracketPairColorization: { enabled: false },
    stickyScroll: { enabled: true },
    glyphMargin: false,
    folding: true,
    lineNumbersMinChars: 3,
  });
  const K = monaco.KeyMod;
  const C = monaco.KeyCode;
  editor.addCommand(K.CtrlCmd | C.KeyS, () => compile());
  editor.addCommand(K.CtrlCmd | C.Enter, () => compile());
  editor.addCommand(K.CtrlCmd | C.KeyB, () => wrap('\\textbf{', '}'));
  editor.addCommand(K.CtrlCmd | C.KeyI, () => wrap('\\textit{', '}'));
  editor.addCommand(K.CtrlCmd | K.Shift | C.KeyU, () => toggleValues());
  editor.addAction({
    id: 'folio.syncForward',
    label: L('Diese Zeile im PDF zeigen', 'Show this line in the PDF'),
    keybindings: [K.CtrlCmd | K.Alt | C.RightArrow],
    contextMenuGroupId: 'navigation',
    run: () => syncForward(),
  });
  editor.addAction({
    id: 'folio.customiseLab',
    label: L('Lab-Abbildung, -Tabelle oder -Text anpassen…', 'Customise lab figure, table or text…'),
    contextMenuGroupId: 'navigation',
    run: () => customiseAtCursor(),
  });
  editor.addAction({
    id: 'folio.compile',
    label: L('Dokument kompilieren', 'Compile document'),
    contextMenuGroupId: 'navigation',
    run: () => compile(),
  });
  editor.addAction({
    id: 'folio.searchProject',
    label: L('In Projekt suchen…', 'Search in project…'),
    keybindings: [K.CtrlCmd | K.Shift | C.KeyF],
    contextMenuGroupId: 'navigation',
    run: () => {
      const sel = editor.getSelection();
      const text = sel && !sel.isEmpty() && sel.startLineNumber === sel.endLineNumber ? editor.getModel().getValueInRange(sel) : '';
      openSearch({ q: text });
    },
  });
  editor.addAction({
    id: 'folio.fileHistory',
    label: L('Dateiverlauf…', 'File history…'),
    contextMenuGroupId: 'navigation',
    run: () => activePath && openHistory(activePath),
  });

  // Paste or drop images directly into the editor.
  const host = $('#monaco');
  host.addEventListener(
    'paste',
    async (e) => {
      const imgs = [...(e.clipboardData?.files || [])].filter((f) => f.type.startsWith('image/'));
      if (!imgs.length) return;
      e.preventDefault();
      e.stopPropagation();
      const f = imgs[0];
      const ext = (f.type.split('/')[1] || 'png').replace('jpeg', 'jpg');
      const stamp = new Date().toISOString().replace(/[-:T]/g, '').slice(0, 14);
      const path = `images/pasted-${stamp}.${ext}`;
      await putFile(path, f);
      await refreshFiles();
      insertFigure(path, '');
      toast(L(`Eingefügtes Bild als ${path} gespeichert`, `Saved pasted image as ${path}`));
    },
    true
  );
  host.addEventListener(
    'dragover',
    (e) => {
      if (e.dataTransfer.types.includes('Files')) e.preventDefault();
    },
    true
  );
  host.addEventListener(
    'drop',
    async (e) => {
      if (!e.dataTransfer.files.length) return;
      e.preventDefault();
      e.stopPropagation();
      const list = [...e.dataTransfer.files];
      const target = editor.getTargetAtClientPoint(e.clientX, e.clientY);
      if (target?.position) editor.setPosition(target.position);
      const uploaded = await uploadFiles(
        list.map((f) => ({ file: f, rel: f.name })),
        (f) => (IMAGE_RE.test(f.name) || /\.(pdf|eps)$/i.test(f.name) ? 'images' : '')
      );
      for (const p of uploaded) if (LATEX_IMG_RE.test(p)) insertFigure(p, '');
    },
    true
  );
}

// ---------------------------------------------------------------- project & files
async function loadProject() {
  project = await api('GET', `/api/projects/${projectId}`);
  files = project.files;
  document.title = `${project.name} — Folio Lab`;
  $('#proj-title').textContent = project.name;
  renderCompileButton();
}

async function refreshFiles() {
  files = await api('GET', `/api/projects/${projectId}/files`);
  tree.setFiles(files, project.mainFile);
  scheduleSymbols(0);
  window.dispatchEvent(new Event('folio:files'));         // the Values panel follows what was imported or deleted
}

let symTimer;
function scheduleSymbols(delay = 1200) {
  clearTimeout(symTimer);
  symTimer = setTimeout(async () => {
    try {
      symbols = await api('GET', `/api/projects/${projectId}/symbols`);
    } catch {
      /* ignore */
    }
  }, delay);
}

const tree = new FileTree($('#tree'), projectId, {
  onOpen: (p) => openFile(p),
  onContext: treeContext,
  onMove: (from, to) => renameFile(from, to),
  onUpload: (list, folder) => uploadFiles(list, () => folder),
  onRename: (p) => renamePrompt(p),
  onDelete: (p, type) => deleteFile(p, type === 'dir'),
});

function treeContext(path, type, x, y) {
  const isDir = type === 'dir';
  const folder = !path ? '' : isDir ? path : path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : '';
  const items = [
    { label: L('Neue Datei', 'New file'), icon: 'file-plus', action: () => newFile(folder) },
    { label: L('Neuer Ordner', 'New folder'), icon: 'folder-plus', action: () => newFolder(folder) },
    { label: L('Dateien hochladen…', 'Upload files…'), icon: 'upload', action: () => pickUpload(folder) },
  ];
  items.push({ label: L('Gelöschte Dateien…', 'Deleted files…'), icon: 'trash', action: openTrash });
  items.push({ label: L('In Projekt suchen…', 'Search in project…'), icon: 'search', action: () => openSearch() });
  if (path) {
    items.push('-');
    if (!isDir && /\.tex$/i.test(path) && path !== project.mainFile && !GENERATED_TEX.test(path))
      items.push({ label: L('Als Hauptdokument festlegen', 'Set as main document'), icon: 'star', action: () => setMainFile(path) });
    if (!isDir && LATEX_IMG_RE.test(path)) items.push({ label: L('Als Abbildung einfügen', 'Insert as figure'), icon: 'image', action: () => insertFigure(path, '') });
    items.push({ label: L('Umbenennen / verschieben…', 'Rename / move…'), icon: 'edit', action: () => renamePrompt(path) });
    if (!isDir && isText(path)) items.push({ label: L('Dateiverlauf…', 'File history…'), icon: 'refresh', action: () => openHistory(path) });
    if (!isDir) items.push({ label: L('Herunterladen', 'Download'), icon: 'download', action: () => (location.href = fileUrl(projectId, path, true)) });
    items.push('-', { label: L('Löschen', 'Delete'), icon: 'trash', danger: true, action: () => deleteFile(path, isDir) });
  }
  contextMenu(x, y, items);
}

/** Save a file. base: the version the editor last saw (the server answers 409 {conflict} when the file changed since);
 *  force: save anyway. Returns {path, size, version}. */
async function putFile(path, body, { base, force } = {}) {
  const headers = {};
  if (base) headers['X-Folio-Base'] = base;
  if (force) headers['X-Folio-Force'] = '1';
  return api('PUT', `/api/projects/${projectId}/file?path=${encodeURIComponent(path)}`, body, { headers });
}
/** Version string of a file as the server computes it (mtime + size), from the file list. */
const versionInList = (path) => {
  const f = files.find((x) => x.path === path && x.type === 'file');
  return f ? `${Math.round(f.mtime)}-${f.size}` : null;
};

async function newFile(folder = tree.currentFolder()) {
  const name = await prompt(L('Neue Datei', 'New file'), L('Dateiname (z. B. kapitel1.tex, literatur.bib, daten.csv)', 'File name (e.g. chapter1.tex, references.bib, data.csv)'), '', { okLabel: L('Anlegen', 'Create') });
  if (!name) return;
  const path = (folder ? folder + '/' : '') + name.replace(/^\/+/, '');
  if (files.some((f) => f.path === path)) return toast(L(`„${path}“ existiert bereits`, `"${path}" already exists`), 'error');
  try {
    let content = '';
    if (/\.tex$/i.test(path)) content = `\\section{${name.replace(/\.tex$/i, '').replace(/[_-]/g, ' ')}}\n\n`;
    await putFile(path, content);
    await refreshFiles();
    openFile(path);
    if (/\.tex$/i.test(path) && path !== project.mainFile)
      toast(L(`Füge \\input{${path.replace(/\.tex$/i, '')}} in ${project.mainFile} ein, um die Datei einzubinden`, `Add \\input{${path.replace(/\.tex$/i, '')}} to ${project.mainFile} to include it`), 'info', 5000);
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function newFolder(folder = tree.currentFolder()) {
  const name = await prompt(L('Neuer Ordner', 'New folder'), L('Ordnername', 'Folder name'), '', { okLabel: L('Anlegen', 'Create') });
  if (!name) return;
  try {
    const path = (folder ? folder + '/' : '') + name;
    await api('POST', `/api/projects/${projectId}/folder`, { path });
    tree.expanded.add(path);
    await refreshFiles();
  } catch (e) {
    toast(e.message, 'error');
  }
}

let uploadFolder = '';
function pickUpload(folder = tree.currentFolder()) {
  uploadFolder = folder;
  $('#upload-input').value = '';
  $('#upload-input').click();
}
$('#upload-input').onchange = (e) => {
  const list = [...e.target.files].map((f) => ({ file: f, rel: f.name }));
  if (list.length) uploadFiles(list, () => uploadFolder);
};

/** list: [{file, rel}], folderFor(file) -> target folder. Returns uploaded paths. */
async function uploadFiles(list, folderFor) {
  const done = [];
  let overwriteAll = false;
  for (const { file, rel } of list) {
    const folder = folderFor(file) || '';
    const path = (folder ? folder + '/' : '') + rel;
    if (!overwriteAll && files.some((f) => f.path === path)) {
      const ok = await confirmBox(L('Datei existiert', 'File exists'), L(`<b>${esc(path)}</b> existiert bereits. Ersetzen?`, `<b>${esc(path)}</b> already exists. Replace it?`), { okLabel: L('Ersetzen', 'Replace') });
      if (!ok) continue;
      overwriteAll = list.length > 1;
    }
    try {
      const put = await putFile(path, file);
      done.push(path);
      const m = models.get(path);
      if (m) {
        const text = await file.text();
        m.model.setValue(text);
        m.savedVersion = m.model.getVersionId();
        m.version = put.version || null;
      }
    } catch (e) {
      toast(L(`Hochladen von ${rel} fehlgeschlagen: `, `Upload of ${rel} failed: `) + e.message, 'error');
    }
  }
  if (done.length) {
    await refreshFiles();
    toast(done.length === 1 ? L(`${done[0]} hochgeladen`, `Uploaded ${done[0]}`) : L(`${done.length} Dateien hochgeladen`, `Uploaded ${done.length} files`));
    if (activePath && done.includes(activePath) && !models.has(activePath)) showPreview(activePath);
  }
  return done;
}

async function renamePrompt(path) {
  const to = await prompt(L('Umbenennen oder verschieben', 'Rename or move'), L('Neuer Pfad (mit / für Ordner)', 'New path (use / for folders)'), path, { okLabel: L('Umbenennen', 'Rename'), selectBase: true });
  if (to && to !== path) renameFile(path, to);
}

async function renameFile(from, to) {
  try {
    await saveAll();
    // which \input / \include / \includegraphics / bibliography paths in other files would break? ask before moving
    let updateRefs = false;
    const plan = await api('POST', `/api/projects/${projectId}/rename`, { from, to, dryRun: true }).catch(() => null);
    if (plan && plan.changes && plan.changes.length) {
      const choice = await askRefs(from, to, plan.changes);
      if (!choice) return;
      updateRefs = choice === 'update';
    }
    const res = await api('POST', `/api/projects/${projectId}/rename`, { from, to, updateRefs });
    const newPath = res.path;
    // Re-key open models and tabs under the new path(s).
    for (const [p, entry] of [...models]) {
      if (p === from || p.startsWith(from + '/')) {
        const np = newPath + p.slice(from.length);
        const text = entry.model.getValue();
        const wasActive = activePath === p;
        entry.model.dispose();
        models.delete(p);
        createModel(np, text);
        if (wasActive) activePath = np;
      }
    }
    tabs = tabs.map((t) => (t === from || t.startsWith(from + '/') ? newPath + t.slice(from.length) : t));
    if (activePath === from) activePath = newPath;
    project = { ...project, ...(await api('GET', `/api/projects/${projectId}`)) };
    await refreshFiles();
    for (const [p, e] of models) if (p === newPath || p.startsWith(newPath + '/')) e.version = versionInList(p);
    // files whose references the server rewrote: read their new text (they have no unsaved edits, everything was saved above)
    for (const u of res.updated || []) await reloadFromDisk(u.file);
    if (activePath) openFile(activePath);
    renderTabs();
    if (res.updated && res.updated.length) {
      const n = res.updated.reduce((s, u) => s + u.count, 0);
      toast(L(`${n} ${plural(n, 'Verweis', 'Verweise', 'reference', 'references')} in ${res.updated.length} ${plural(res.updated.length, 'Datei', 'Dateien', 'file', 'files')} angepasst`, `Updated ${n} ${plural(n, 'Verweis', 'Verweise', 'reference', 'references')} in ${res.updated.length} ${plural(res.updated.length, 'Datei', 'Dateien', 'file', 'files')}`));
    }
    if (res.skipped && res.skipped.length) toast(L(`Nicht angepasst (zwischenzeitlich geändert): ${res.skipped.map((s) => s.file).join(', ')}`, `Not updated (changed meanwhile): ${res.skipped.map((s) => s.file).join(', ')}`), 'error', 8000);
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function deleteFile(path, isDir) {
  // a Folio Lab result (lab/<result> or a file in it) leaves the report as a unit: its uses in the text go with it
  const res = /^lab\/([a-z0-9][a-z0-9-]{0,59})(\/|$)/.exec(path);
  if (res && (isDir || path.length > res[0].length) && files.some((f) => f.path === `lab/${res[1]}/bundle.json`)) {
    await removeResult(res[1], { file: path === `lab/${res[1]}` ? null : path }).catch((e) => toast(e.message, 'error', 8000));
    return;
  }
  const ok = await confirmBox(
    L('Löschen', 'Delete'),
    L(`<b>${esc(path)}</b>${isDir ? ' und alles darin' : ''} in den Papierkorb verschieben? Dort bleibt es 30 Tage und lässt sich wiederherstellen (Rechtsklick in der Dateiliste, „Gelöschte Dateien“).`, `Move <b>${esc(path)}</b>${isDir ? ' and everything in it' : ''} to the trash? It stays there for 30 days and can be restored (right-click in the file list, "Deleted files").`),
    { okLabel: L('In den Papierkorb', 'Move to trash'), danger: true }
  );
  if (!ok) return;
  try {
    await saveAll(); // unsaved edits of the file are written first, so the trash holds the latest text
    const r = await api('DELETE', `/api/projects/${projectId}/file?path=${encodeURIComponent(path)}`);
    tree.focusNear(path);
    forget(path);
    await refreshFiles();
    toast(L(`${path} in den Papierkorb verschoben`, `Moved ${path} to the trash`), 'info', 9000, { label: L('Rückgängig', 'Undo'), onClick: () => restoreFromTrash(r.trash) });
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function restoreFromTrash(entry) {
  try {
    const r = await api('POST', `/api/projects/${projectId}/trash/${encodeURIComponent(entry)}/restore`);
    await refreshFiles();
    toast(L(`${r.path} wiederhergestellt`, `Restored ${r.path}`));
  } catch (e) {
    toast(e.message, 'error');
  }
}

/** The deleted files of this report (kept 30 days) with Restore. */
async function openTrash() {
  let items = [];
  try {
    items = await api('GET', `/api/projects/${projectId}/trash`);
  } catch (e) {
    return toast(e.message, 'error');
  }
  const body = h(`<div>${items.length ? '' : `<p class="muted">${esc(L('In den letzten 30 Tagen wurde nichts gelöscht.', 'Nothing deleted in the last 30 days.'))}</p>`}</div>`);
  for (const it of items) {
    const row = h(`<div style="display:flex;align-items:center;gap:10px;padding:5px 0"><span style="flex:1">${icon(it.type === 'dir' ? 'folder' : 'file')} ${esc(it.path)} <span class="muted">· ${esc(relTime(it.at))}</span></span><button class="btn sm">${esc(L('Wiederherstellen', 'Restore'))}</button></div>`);
    row.querySelector('button').onclick = async () => {
      await restoreFromTrash(it.entry);
      row.remove();
      if (!body.querySelector('button')) body.innerHTML = `<p class="muted">${esc(L('In den letzten 30 Tagen wurde nichts gelöscht.', 'Nothing deleted in the last 30 days.'))}</p>`;
    };
    body.appendChild(row);
  }
  await modal({ title: L('Gelöschte Dateien', 'Deleted files'), body, buttons: [{ label: L('Schliessen', 'Close'), value: true, cls: 'primary' }] });
}

/** Close the tabs and drop the models of a removed file or folder. */
function forget(path) {
  for (const p of [...tabs]) if (p === path || p.startsWith(path + '/')) closeTab(p, true);
  for (const [p, e] of [...models]) {
    if (p === path || p.startsWith(path + '/')) {
      clearTimeout(e.timer);
      e.model.dispose();
      models.delete(p);
    }
  }
}

async function setMainFile(path) {
  try {
    project = { ...project, ...(await api('PATCH', `/api/projects/${projectId}`, { mainFile: path })) };
    tree.setFiles(files, project.mainFile);
    toast(L(`${path} ist jetzt das Hauptdokument`, `${path} is now the main document`));
  } catch (e) {
    toast(e.message, 'error');
  }
}

$('#btn-new-file').onclick = () => newFile();
$('#btn-new-folder').onclick = () => newFolder();
$('#btn-upload').onclick = () => pickUpload();

$('#proj-title').onclick = async () => {
  const name = await prompt(L('Projekt umbenennen', 'Rename project'), L('Projektname', 'Project name'), project.name, { okLabel: L('Umbenennen', 'Rename') });
  if (!name) return;
  try {
    project = { ...project, ...(await api('PATCH', `/api/projects/${projectId}`, { name })) };
    $('#proj-title').textContent = project.name;
    document.title = `${project.name} — Folio Lab`;
  } catch (e) {
    toast(e.message, 'error');
  }
};

// ---------------------------------------------------------------- models, tabs, saving
function isText(path) {
  return !BINARY_RE.test(path) && !/\.svg$/i.test(path);
}

function createModel(path, text, version = null) {
  const uri = monaco.Uri.from({ scheme: 'file', path: '/' + path });
  const existing = monaco.editor.getModel(uri);
  if (existing) existing.dispose();
  const model = monaco.editor.createModel(text, languageFor(path), uri);
  // version: what the server had when this text was read; sent back with each save so a stale tab is detected.
  // hold: saving is paused after a conflict until the user decides. failed: the last save did not go through.
  const entry = { model, savedVersion: model.getVersionId(), version, saving: null, timer: null, viewState: null, hold: false, failed: false };
  models.set(path, entry);
  model.onDidChangeContent(() => {
    scheduleSave(path);
    if (path === activePath) scheduleOutline();
  });
  applyMarkersTo(path);
  return entry;
}

async function getModel(path) {
  if (models.has(path)) return models.get(path);
  const r = await api('GET', fileUrl(projectId, path), undefined, { raw: true });
  return createModel(path, await r.text(), r.headers.get('X-Folio-Version'));
}

async function openFile(path, { line } = {}) {
  const f = files.find((x) => x.path === path);
  if (!f) return toast(L(`Datei nicht gefunden: ${path}`, `File not found: ${path}`), 'error');
  if (activePath && models.has(activePath)) models.get(activePath).viewState = editor.saveViewState();
  if (!tabs.includes(path)) tabs.push(path);
  activePath = path;
  store(`last.${projectId}`, path);
  renderTabs();
  tree.select(path);
  if (!isText(path) || f.size > 8 * 1024 * 1024) {
    showPreview(path);
    renderOutline();
    return;
  }
  $('#preview').classList.add('hidden');
  $('#monaco').classList.remove('hidden');
  $('#fmt-toolbar').classList.remove('hidden');
  try {
    const entry = await getModel(path);
    if (activePath !== path) return;
    editor.setModel(entry.model);
    if (entry.model.getLanguageId() === 'latex') lastTexPath = path;
    if (entry.viewState) editor.restoreViewState(entry.viewState);
    if (line) revealLine(line);
    editor.focus();
  } catch (e) {
    toast(L(`${path} konnte nicht geöffnet werden: `, `Could not open ${path}: `) + e.message, 'error');
  }
  renderOutline();
}

function revealLine(line) {
  const model = editor.getModel();
  if (!model) return;
  line = Math.min(Math.max(1, line), model.getLineCount());
  editor.revealLineInCenter(line);
  editor.setPosition({ lineNumber: line, column: 1 });
  const deco = editor.createDecorationsCollection([
    { range: new monaco.Range(line, 1, line, 1), options: { isWholeLine: true, className: 'line-flash' } },
  ]);
  setTimeout(() => deco.clear(), 1600);
}

function showPreview(path) {
  $('#monaco').classList.add('hidden');
  $('#fmt-toolbar').classList.add('hidden');
  const host = $('#preview');
  host.classList.remove('hidden');
  const f = files.find((x) => x.path === path) || { size: 0 };
  const url = fileUrl(projectId, path) + '&t=' + (f.mtime || Date.now());
  if (IMAGE_RE.test(path)) {
    host.innerHTML = `<div><div class="img-wrap"><img alt="${esc(path)}" src="${url}"></div>
      <div class="meta"><span id="img-dims">${esc(path)} · ${fmtSize(f.size)}</span>
      <div class="row">${LATEX_IMG_RE.test(path) ? `<button class="btn primary" id="pv-insert">${icon('image')}${esc(L('Als Abbildung einfügen', 'Insert as figure'))}</button>` : `<span class="hint">${esc(L('SVG-Dateien brauchen das svg-Paket und Inkscape; für LaTeX in PDF oder PNG umwandeln.', 'SVG files need the svg package plus Inkscape; convert to PDF or PNG for LaTeX.'))}</span>`}
      <a class="btn" href="${fileUrl(projectId, path, true)}">${icon('download')}${esc(L('Herunterladen', 'Download'))}</a></div></div></div>`;
    const img = host.querySelector('img');
    img.onload = () => ($('#img-dims').textContent = `${path} · ${img.naturalWidth}×${img.naturalHeight}px · ${fmtSize(f.size)}`);
  } else if (/\.pdf$/i.test(path)) {
    host.innerHTML = `<iframe src="${url}" title="${esc(path)}"></iframe>`;
    host.style.padding = '0';
    return;
  } else {
    host.innerHTML = `<div class="welcome">${icon('file', '')}<p><b>${esc(path)}</b><br>${fmtSize(f.size)} · ${esc(L('Binärdatei (hier nicht bearbeitbar)', 'binary file (not editable here)'))}</p>
      <a class="btn" href="${fileUrl(projectId, path, true)}">${icon('download')}${esc(L('Herunterladen', 'Download'))}</a></div>`;
  }
  host.style.padding = '';
  const ins = host.querySelector('#pv-insert');
  if (ins) ins.onclick = () => figureDialog(path);
}

function renderTabs() {
  const el = $('#tabs');
  el.replaceChildren(
    ...tabs.map((p) => {
      const entry = models.get(p);
      const dirty = entry && entry.model.getVersionId() !== entry.savedVersion;
      const t = h(`<div class="tab ${p === activePath ? 'active' : ''}" title="${esc(p)}" role="tab" tabindex="${p === activePath ? 0 : -1}" aria-selected="${p === activePath}">
        <span>${esc(p.split('/').pop())}</span>${dirty ? `<span class="dirty-dot" role="img" aria-label="${esc(L('nicht gespeichert', 'unsaved'))}"></span>` : ''}
        <button class="x" tabindex="-1" title="${esc(L('Schliessen', 'Close'))}" aria-label="${esc(L('Tab schliessen', 'Close tab'))}">${icon('x')}</button></div>`);
      t.onclick = (e) => {
        if (e.target.closest('.x')) closeTab(p);
        else openFile(p);
      };
      t.onkeydown = (e) => {
        // tabs are a roving-tabindex list: arrows move between them, Enter or Space opens, Delete closes
        const i = tabs.indexOf(p);
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          openFile(p);
        } else if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
          e.preventDefault();
          const n = tabs[(i + (e.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length];
          openFile(n).then(() => el.querySelector('.tab.active')?.focus());
        } else if (e.key === 'Delete') {
          e.preventDefault();
          closeTab(p);
        }
      };
      t.onauxclick = (e) => {
        if (e.button === 1) closeTab(p);
      };
      return t;
    })
  );
  el.querySelector('.active')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

function closeTab(p, silent = false) {
  const i = tabs.indexOf(p);
  if (i < 0) return;
  tabs.splice(i, 1);
  if (activePath === p) {
    activePath = null;
    const next = tabs[i] || tabs[i - 1];
    if (next) openFile(next);
    else {
      editor.setModel(null);
      $('#monaco').classList.add('hidden');
      $('#preview').classList.remove('hidden');
      $('#preview').innerHTML = `<div class="welcome">${esc(L('Wähle eine Datei im Dateibaum, um sie zu bearbeiten.', 'Select a file from the file tree to start editing.'))}</div>`;
      renderOutline();
    }
  }
  renderTabs();
}

function scheduleSave(path) {
  const e = models.get(path);
  if (!e) return;
  clearTimeout(e.timer);
  e.timer = setTimeout(() => save(path), 600);
  updateSaveState();
  renderTabsDebounced();
}
let tabTimer;
function renderTabsDebounced() {
  clearTimeout(tabTimer);
  tabTimer = setTimeout(renderTabs, 150);
}

/** Save one file. explicit: the user asked (Ctrl+S, compile, rename): a conflict that was put on hold is raised again. */
async function save(path, { explicit = false } = {}) {
  const e = models.get(path);
  if (!e) return;
  clearTimeout(e.timer);
  e.timer = null;
  while (e.saving) await e.saving;
  const v = e.model.getVersionId();
  if (v === e.savedVersion || e.model.isDisposed()) return;
  if (e.hold && !explicit) return; // a conflict is waiting for the user's decision; typing must not re-open it
  e.hold = false;
  e.saving = putFile(path, e.model.getValue(), { base: e.version })
    .then((r) => {
      e.savedVersion = v;
      e.failed = false;
      if (r && r.version) e.version = r.version;
    })
    .catch(async (err) => {
      if (err.status === 409 && err.body && err.body.conflict) await resolveConflict(path, e, err.body, v);
      else {
        e.failed = true;
        toast(L(`Speichern von ${path} fehlgeschlagen: `, `Saving ${path} failed: `) + err.message, 'error');
      }
    })
    .finally(() => {
      e.saving = null;
    });
  updateSaveState();
  await e.saving;
  updateSaveState();
  renderTabs();
  if (/\.(tex|bib|sty|cls)$/i.test(path)) scheduleSymbols();
  if (/\.tex$/i.test(path)) scheduleWordCount();
  if (settings.autoCompile && !e.failed && !e.hold) scheduleAutoCompile();
}

/** Save everything. Returns the paths that are still not saved (failed or waiting on a conflict). */
async function saveAll({ explicit = false } = {}) {
  await Promise.all([...models.keys()].map((p) => save(p, { explicit })));
  return [...models].filter(([, e]) => !e.model.isDisposed() && e.model.getVersionId() !== e.savedVersion).map(([p]) => p);
}

// ---- two tabs, one file: the server refuses a save whose base version is not the file's current one
let conflictOpen = null;
async function readServerFile(path) {
  const r = await api('GET', fileUrl(projectId, path), undefined, { raw: true });
  return { text: await r.text(), version: r.headers.get('X-Folio-Version') };
}

/** Side-by-side comparison of the file on the server (left) and this tab's text (right). */
async function showDiff(path, theirs, mine) {
  let ed = null;
  await modal({
    title: L(`${path} vergleichen`, `Compare ${path}`),
    wide: true,
    body: `<p class="muted" style="margin:0 0 8px">${esc(L('Links: die Datei, wie sie anderswo gespeichert wurde. Rechts: dein Text in diesem Tab.', 'Left: the file as saved elsewhere. Right: your text in this tab.'))}</p><div class="conflict-diff"></div>`,
    buttons: [{ label: L('Zurück', 'Back'), value: true, cls: 'primary' }],
    onOpen: (m) => {
      ed = monaco.editor.createDiffEditor(m.querySelector('.conflict-diff'), { readOnly: true, renderSideBySide: true, automaticLayout: true, originalEditable: false });
      ed.setModel({ original: monaco.editor.createModel(theirs, languageFor(path)), modified: monaco.editor.createModel(mine, languageFor(path)) });
    },
  });
  if (ed) {
    const m = ed.getModel();
    ed.dispose();
    if (m) {
      m.original.dispose();
      m.modified.dispose();
    }
  }
}

function resolveConflict(path, e, info, v) {
  if (conflictOpen) return conflictOpen.then(() => resolveConflict(path, e, info, v)); // one dialog at a time
  conflictOpen = (async () => {
    e.hold = true;
    for (;;) {
      const mine = e.model.getValue();
      const gone = !!info.deleted;
      const choice = await modal({
        title: gone ? L('Datei wurde anderswo gelöscht', 'File was deleted elsewhere') : L('Datei wurde anderswo geändert', 'File changed elsewhere'),
        body: gone
          ? `<p>${L(`<b>${esc(path)}</b> wurde in einem anderen Tab oder Fenster gelöscht oder verschoben, aber du hast sie hier geändert.`, `<b>${esc(path)}</b> was deleted or moved in another tab or window, but you changed it here.`)}</p>`
          : `<p>${L(`<b>${esc(path)}</b> wurde in einem anderen Tab oder Fenster gespeichert, nachdem du sie hier geöffnet hast.`, `<b>${esc(path)}</b> was saved in another tab or window after you opened it here.`)}</p>
             <p class="muted">${esc(L('Es wurde nichts überschrieben. Wähle, welche Fassung bleibt.', 'Nothing was overwritten. Choose which version to keep.'))}</p>`,
        buttons: [
          { label: L('Später entscheiden', 'Decide later'), value: 'later' },
          ...(gone ? [] : [{ label: L('Vergleichen…', 'Compare…'), value: 'compare' }]),
          { label: gone ? L('Datei schliessen', 'Close this file') : L('Andere Fassung laden', 'Load their version'), value: 'theirs' },
          { label: gone ? L('Meine erneut speichern', 'Save mine again') : L('Meine behalten', 'Keep mine'), value: 'mine', cls: 'primary' },
        ],
      });
      if (choice === 'compare') {
        try {
          await showDiff(path, (await readServerFile(path)).text, mine);
        } catch (err) {
          toast(err.message, 'error');
        }
        continue;
      }
      if (choice === 'mine') {
        try {
          const r = await putFile(path, mine, { base: info.version, force: true });
          e.savedVersion = v;
          e.version = r.version || null;
          e.hold = false;
          e.failed = false;
          toast(L(`Deine Fassung von ${path} bleibt`, `Kept your version of ${path}`));
          if (gone) await refreshFiles();
        } catch (err) {
          toast(L(`Speichern von ${path} fehlgeschlagen: `, `Saving ${path} failed: `) + err.message, 'error');
        }
      } else if (choice === 'theirs') {
        if (gone) {
          forget(path);
          await refreshFiles();
        } else {
          try {
            const s = await readServerFile(path);
            e.model.setValue(s.text);
            e.savedVersion = e.model.getVersionId();
            e.version = s.version;
            e.hold = false;
            toast(L(`Die anderswo gespeicherte Fassung von ${path} wurde geladen`, `Loaded the version of ${path} that was saved elsewhere`));
          } catch (err) {
            toast(err.message, 'error');
          }
        }
      } else {
        toast(L(`${path} ist nicht gespeichert: das Speichern ist angehalten, bis du entscheidest (Strg+S fragt erneut).`, `${path} is not saved: saving is paused for it until you decide (Ctrl+S asks again).`), 'error', 7000);
      }
      return;
    }
  })().finally(() => {
    conflictOpen = null;
    updateSaveState();
    renderTabs();
  });
  return conflictOpen;
}

function anyDirty() {
  for (const e of models.values()) if (e.saving || e.model.getVersionId() !== e.savedVersion) return true;
  return false;
}
function updateSaveState() {
  const el = $('#save-state');
  const bad = [...models].filter(([, e]) => !e.saving && !e.model.isDisposed() && e.model.getVersionId() !== e.savedVersion && (e.hold || e.failed));
  el.classList.toggle('unsaved', !!bad.length);
  el.title = bad.length ? L(`Nicht gespeichert: ${bad.map(([p]) => p).join(', ')}`, `Not saved: ${bad.map(([p]) => p).join(', ')}`) : '';
  el.textContent = bad.length ? L(`Nicht gespeichert (${bad.length})`, `Not saved (${bad.length})`) : anyDirty() ? L('Speichern…', 'Saving…') : L('Alles gespeichert', 'All saved');
}
window.addEventListener('beforeunload', (e) => {
  if (anyDirty()) {
    saveAll();
    e.preventDefault();
    e.returnValue = '';
  }
});

let autoTimer;
function scheduleAutoCompile() {
  clearTimeout(autoTimer);
  autoTimer = setTimeout(() => compile(), 1200);
}

// ---------------------------------------------------------------- outline
let outlineTimer;
function scheduleOutline() {
  clearTimeout(outlineTimer);
  outlineTimer = setTimeout(renderOutline, 400);
}
function renderOutline() {
  const el = $('#outline');
  const entry = activePath && models.get(activePath);
  if (!entry || entry.model.getLanguageId() !== 'latex') {
    el.innerHTML = `<div class="outline-empty">${esc(L('Öffne eine .tex-Datei, um ihre Gliederung zu sehen.', 'Open a .tex file to see its outline.'))}</div>`;
    return;
  }
  const items = outline(entry.model.getValue());
  if (!items.length) {
    el.innerHTML = `<div class="outline-empty">${esc(L('Keine Abschnitte in dieser Datei.', 'No sections in this file.'))}</div>`;
    return;
  }
  const min = Math.min(...items.map((i) => i.level));
  el.replaceChildren(
    ...items.map((it) => {
      const lvl = it.level - min;
      const b = h(`<button class="outline-item l${lvl}" style="padding-left:${10 + lvl * 12}px">${esc(it.title)}</button>`);
      b.onclick = () => {
        revealLine(it.line);
        editor.focus();
      };
      return b;
    })
  );
}

// ---------------------------------------------------------------- compile
function renderCompileButton() {
  const b = $('#btn-compile');
  b.innerHTML = compiling ? `${icon('loader', 'spin')}<span>${esc(L('Kompiliere…', 'Compiling…'))}</span>` : `${icon('refresh')}<span>${esc(L('Neu kompilieren', 'Recompile'))}</span>`;
  b.title = compiling ? L('Klicken zum Stoppen', 'Click to stop') : L('Kompilieren (Strg+S / Strg+Enter)', 'Compile (Ctrl+S / Ctrl+Enter)');
}
$('#btn-compile').onclick = () => (compiling ? stopCompile() : compile());
$('#btn-compile-menu').onclick = (e) => {
  const r = e.currentTarget.getBoundingClientRect();
  const eng = project?.engine;
  contextMenu(r.right - 220, r.bottom + 4, [
    { label: L('Von Grund auf neu kompilieren', 'Recompile from scratch'), icon: 'broom', action: () => compile({ clean: true }) },
    compiling ? { label: L('Kompilierung stoppen', 'Stop compilation'), icon: 'stop', action: stopCompile } : null,
    { label: L(`Automatisch kompilieren: ${settings.autoCompile ? 'an' : 'aus'}`, `Auto-compile: ${settings.autoCompile ? 'On' : 'Off'}`), icon: settings.autoCompile ? 'check' : 'x', action: () => setAutoCompile(!settings.autoCompile) },
    '-',
    ...Object.entries(ENGINE_NAMES).map(([k, v]) => ({ label: v, icon: k === eng ? 'check' : '', action: () => setEngine(k) })),
  ]);
};
function setAutoCompile(v) {
  settings.autoCompile = v;
  store('autoCompile', v);
  toast(v ? L('Automatisches Kompilieren eingeschaltet', 'Auto-compile enabled') : L('Automatisches Kompilieren ausgeschaltet', 'Auto-compile disabled'));
}
async function setEngine(engine) {
  project = { ...project, ...(await api('PATCH', `/api/projects/${projectId}`, { engine })) };
  toast(L(`Compiler auf ${ENGINE_NAMES[engine]} gestellt`, `Compiler set to ${ENGINE_NAMES[engine]}`));
  compile();
}

async function stopCompile() {
  await api('POST', `/api/projects/${projectId}/stop`).catch(() => {});
}

let overlayTimer;
function showCompileOverlay(on) {
  const el = $('#compile-overlay');
  clearInterval(overlayTimer);
  if (!on) {
    el.classList.add('hidden');
    return;
  }
  const t0 = Date.now();
  const tick = () => {
    const s = Math.floor((Date.now() - t0) / 1000);
    el.innerHTML = `${icon('loader', 'spin')}<span>${esc(L(`Kompiliere… ${s} s${s >= 8 ? ' — beim ersten Lauf werden fehlende LaTeX-Pakete geladen, das kann eine Minute dauern' : ''}`, `Compiling… ${s}s${s >= 8 ? ' — first runs download missing LaTeX packages, this can take a minute' : ''}`))}</span>`;
  };
  tick();
  el.classList.remove('hidden');
  overlayTimer = setInterval(tick, 1000);
}

async function compile(opts = {}) {
  if (compiling) {
    pendingCompile = true;
    return;
  }
  compiling = true;
  renderCompileButton();
  showCompileOverlay(true);
  try {
    // a file that could not be saved would make the PDF show old text without saying so: stop here instead
    const unsaved = await saveAll({ explicit: true });
    if (unsaved.length) {
      const what = unsaved.length === 1 ? unsaved[0] : L(`${unsaved.length} Dateien`, `${unsaved.length} files`);
      toast(L(`Nicht kompiliert: ${what} konnte nicht gespeichert werden, das PDF würde deinen neuesten Text nicht zeigen.`, `Not compiled: ${what} could not be saved, so the PDF would not show your latest text.`), 'error', 9000);
      return;
    }
    const r = await api('POST', `/api/projects/${projectId}/compile`, opts);
    await showCompileResult(r);
  } catch (e) {
    if (!/already running/.test(e.message)) toast(L('Kompilieren fehlgeschlagen: ', 'Compile failed: ') + e.message, 'error');
  } finally {
    compiling = false;
    renderCompileButton();
    showCompileOverlay(false);
    if (pendingCompile) {
      pendingCompile = false;
      compile();
    }
  }
}

/** Show what a compile produced: the PDF (or the stale one with its banner), markers in the text, the logs button. */
async function showCompileResult(r) {
  lastResult = r;
  if (r.pdf) {
    await pdf.load(`/api/projects/${projectId}/output.pdf?b=${r.buildId}`);
    $('#pdf-empty').classList.add('hidden');
    showStale(null);
  } else if (r.stalePdf) {
    // the PDF on disk is from an earlier compile: show it, but say so
    if (!pdf.numPages) await pdf.load(`/api/projects/${projectId}/output.pdf?b=${r.stalePdf.buildId || r.buildId}`).catch(() => {});
    if (pdf.numPages) $('#pdf-empty').classList.add('hidden');
    showStale(r.stalePdf);
  } else if (!pdf.numPages) {
    $('#pdf-empty').classList.remove('hidden');
    $('#pdf-empty').innerHTML = `<div><div class="big">${esc(L('Kompilierung fehlgeschlagen', 'Compilation failed'))}</div>${esc(L('Es wurde kein PDF erzeugt. Details stehen in den Protokollen.', 'No PDF was produced. Check the logs for details.'))}</div>`;
  }
  applyMarkers();
  updateLogsButton();
  if (r.status === 'failure' || r.status === 'timeout') {
    logsTab = 'errors';
    toggleLogs(true);
  } else if (logsOpen) renderLogs();
  if (r.status === 'cancelled') toast(L('Kompilierung gestoppt', 'Compilation stopped'));
  if (r.status === 'timeout') toast(L('Zeitüberschreitung beim Kompilieren', 'Compilation timed out'), 'error');
}

/** Banner over the PDF when the last compile failed and the PDF shown is from an earlier one. stale: {at} or null. */
function showStale(stale) {
  const el = $('#pdf-stale');
  if (!el) return;
  el.classList.toggle('hidden', !stale);
  if (!stale) return;
  el.textContent = L(`Dieses PDF ist ${stale.at ? 'von ' + relTime(stale.at) : 'von einem früheren Lauf'}: der letzte Lauf ist fehlgeschlagen, es zeigt deinen neuesten Text nicht. Siehe Protokolle.`, `This PDF is ${stale.at ? 'from ' + relTime(stale.at) : 'from an earlier compile'}: the last compile failed, so it does not show your latest text. See Logs.`);
  el.title = stale.at ? new Date(stale.at).toLocaleString() : '';
}

// ---------------------------------------------------------------- logs & markers
/** Project file a log path refers to. The path as printed first; a different folder only when exactly one file of
 *  that name exists (with two chapters/intro.tex and appendix/intro.tex a guess would mark the wrong file). */
function resolveLogFile(file) {
  if (!file) return null;
  if (files.some((f) => f.path === file)) return file;
  const base = file.split('/').pop();
  const hits = files.filter((f) => f.type === 'file' && f.path.split('/').pop() === base);
  return hits.length === 1 ? hits[0].path : null;
}

function applyMarkersTo(path) {
  if (!monaco || !lastResult) return;
  const e = models.get(path);
  if (!e) return;
  const sev = { error: monaco.MarkerSeverity.Error, warning: monaco.MarkerSeverity.Warning, typesetting: monaco.MarkerSeverity.Info };
  const lineCount = e.model.getLineCount();
  const markers = [...lastResult.errors, ...lastResult.warnings, ...lastResult.typesetting]
    .filter((x) => x.line && !x.external && resolveLogFile(x.file) === path)
    .map((x) => {
      const line = Math.min(x.line, lineCount);
      return {
        severity: sev[x.level] || monaco.MarkerSeverity.Info,
        message: x.message + (x.hint ? '\n\n' + x.hint : '') + (x.content ? '\n' + x.content : ''),
        startLineNumber: line,
        startColumn: 1,
        endLineNumber: line,
        endColumn: e.model.getLineMaxColumn(line),
        source: 'LaTeX',
      };
    });
  monaco.editor.setModelMarkers(e.model, 'latex', markers);
}
function applyMarkers() {
  for (const p of models.keys()) applyMarkersTo(p);
}

function updateLogsButton() {
  const b = $('#btn-logs');
  const r = lastResult;
  let badge = '';
  if (r?.errors.length) badge = `<span class="log-badge">${r.errors.length}</span>`;
  else if (r?.warnings.length) badge = `<span class="log-badge warn">${r.warnings.length}</span>`;
  b.innerHTML = `${icon('logs')}<span>${esc(L('Protokolle', 'Logs'))}</span>${badge}`;
  b.classList.toggle('active', logsOpen);
}
$('#btn-logs').onclick = () => toggleLogs();
function toggleLogs(force) {
  logsOpen = force ?? !logsOpen;
  $('#logs').classList.toggle('hidden', !logsOpen);
  if (logsOpen && settings.layout === 'editor') {
    settings.layout = 'split';
    applyLayout();
  }
  if (logsOpen) renderLogs();
  updateLogsButton();
}

function renderLogs() {
  const el = $('#logs');
  const r = lastResult;
  if (!r) {
    el.innerHTML = `<div class="log-ok muted">${esc(L('Kompiliere das Dokument, um Protokolle zu sehen.', 'Compile the document to see logs.'))}</div>`;
    return;
  }
  const groups = { errors: r.errors, warnings: r.warnings, typesetting: r.typesetting };
  if (logsTab === 'errors' && !r.errors.length && r.warnings.length) logsTab = 'warnings';
  const tabBtn = (key, label, n) =>
    `<button class="btn sm ${logsTab === key ? 'active' : 'ghost'}" data-tab="${key}">${label}${n !== undefined ? ` <span class="n">${n}</span>` : ''}</button>`;
  const runs = r.runs.map((x) => x.tool).join(' → ');
  const statusText = {
    success: L('Erfolgreich kompiliert', 'Compiled successfully'),
    error: L('Mit Fehlern kompiliert', 'Compiled with errors'),
    failure: L('Kompilierung fehlgeschlagen', 'Compilation failed'),
    timeout: L('Zeitüberschreitung', 'Timed out'),
    cancelled: L('Gestoppt', 'Stopped'),
  }[r.status];
  el.innerHTML = `<div class="log-tabs">
      ${tabBtn('errors', L('Fehler', 'Errors'), r.errors.length)}${tabBtn('warnings', L('Warnungen', 'Warnings'), r.warnings.length)}${tabBtn('typesetting', L('Satz', 'Typesetting'), r.typesetting.length)}
      ${tabBtn('raw', L('Rohprotokoll', 'Raw log'))}${r.bibLog ? tabBtn('bib', r.bibTool === 'biber' ? 'Biber' : 'BibTeX') : ''}
      <span style="flex:1"></span><button class="btn ghost icon sm" data-close title="${esc(L('Zurück zum PDF', 'Back to PDF'))}" aria-label="${esc(L('Zurück zum PDF', 'Back to PDF'))}">${icon('x')}</button></div>
    <div class="log-summary">${esc(statusText)} ${esc(L('mit', 'with'))} ${esc(ENGINE_NAMES[r.engine] || r.engine)} ${esc(L('in', 'in'))} ${(r.duration / 1000).toFixed(1)} s · ${esc(runs)}${r.dedupe ? ` · ${esc(L(`${r.dedupe.steps} wiederholte(r) Methodensatz durch Verweis ersetzt`, `${r.dedupe.steps} repeated methods sentence${r.dedupe.steps === 1 ? '' : 's'} replaced by a reference`))}` : ''}</div>
    <div class="log-body" style="flex:1;display:flex;flex-direction:column;min-height:0"></div>`;
  el.querySelectorAll('[data-tab]').forEach((b) => {
    b.onclick = () => {
      logsTab = b.dataset.tab;
      renderLogs();
    };
  });
  el.querySelector('[data-close]').onclick = () => toggleLogs(false);
  const body = el.querySelector('.log-body');
  if (logsTab === 'raw' || logsTab === 'bib') {
    const pre = h('<pre class="log-raw"></pre>');
    pre.textContent = logsTab === 'raw' ? r.log : r.bibLog;
    body.appendChild(pre);
    return;
  }
  const list = groups[logsTab] || [];
  const listEl = h('<div class="log-list"></div>');
  if (!list.length) {
    const none = { errors: L('Keine Fehler.', 'No errors.'), warnings: L('Keine Warnungen.', 'No warnings.'), typesetting: L('Keine Satzhinweise.', 'No typesetting issues.') }[logsTab];
    listEl.innerHTML = `<div class="log-ok">${icon('check')} ${esc(none)}</div>`;
  }
  for (const e of list) {
    const file = resolveLogFile(e.file);
    const ln = e.line ? L(`, Zeile ${e.line}`, `, line ${e.line}`) : '';
    const where = file ? `${file}${ln}` : e.file ? `${e.file}${ln}` : '';
    const item = h(`<div class="log-entry ${e.level}">
      <div class="msg">${esc(e.message)}</div>
      ${where ? `<button class="loc ${file ? '' : 'static'}">${esc(where)}</button>` : ''}
      ${e.hint ? `<div class="fix">${icon('alert')}<span>${esc(e.hint)}</span></div>` : ''}
      ${e.content ? `<pre>${esc(e.content)}</pre>` : ''}</div>`);
    const loc = item.querySelector('.loc');
    if (loc && file) loc.onclick = () => openFile(file, { line: e.line || 1 });
    listEl.appendChild(item);
  }
  body.appendChild(listEl);
}

// ---------------------------------------------------------------- SyncTeX
async function syncForward() {
  if (!activePath || !/\.tex$/i.test(activePath) || !editor.getModel()) return toast(L('Öffne zuerst eine .tex-Datei', 'Open a .tex file first'));
  if (!lastResult?.pdf && !pdf.numPages) return toast(L('Kompiliere zuerst das Dokument', 'Compile the document first'));
  const pos = editor.getPosition();
  try {
    const boxes = await api(
      'GET',
      `/api/projects/${projectId}/synctex/forward?file=${encodeURIComponent(activePath)}&line=${pos.lineNumber}&column=${pos.column}`
    );
    if (!boxes.length) return toast(L('Keine passende Stelle im PDF (versuche neu zu kompilieren)', 'No matching location in the PDF (try recompiling)'));
    if (logsOpen) toggleLogs(false);
    if (settings.layout === 'editor') {
      settings.layout = 'split';
      applyLayout();
    }
    pdf.highlight(boxes);
  } catch (e) {
    toast(e.message, 'error');
  }
}
$('#btn-sync-fwd').onclick = syncForward;

async function syncInverse(page, x, y) {
  try {
    const r = await api('GET', `/api/projects/${projectId}/synctex/inverse?page=${page}&x=${x.toFixed(2)}&y=${y.toFixed(2)}`);
    if (!r.file) return toast(L('Für diese Stelle wurde keine Quelle gefunden', 'No source location found for that spot'));
    const file = resolveLogFile(r.file);
    if (!file) return toast(L(`Die Quelle liegt ausserhalb des Projekts (${r.file})`, `Source is outside the project (${r.file})`));
    if (settings.layout === 'pdf') {
      settings.layout = 'split';
      applyLayout();
    }
    openFile(file, { line: r.line });
  } catch (e) {
    toast(e.message, 'error');
  }
}

// ---------------------------------------------------------------- inserting content
const snipEsc = (s) => String(s).replace(/[\\$}]/g, '\\$&');

function insertSnippet(text) {
  if (!editor.getModel() || editor.getModel().getLanguageId() !== 'latex') {
    toast(L('Öffne eine .tex-Datei, um Inhalt einzufügen', 'Open a .tex file to insert content'));
    return false;
  }
  editor.focus();
  editor.getContribution('snippetController2').insert(text);
  return true;
}

function wrap(before, after) {
  const model = editor.getModel();
  if (!model) return;
  const sel = editor.getSelection();
  const text = model.getValueInRange(sel);
  if (text) {
    editor.executeEdits('folio', [{ range: sel, text: before + text + after, forceMoveMarkers: true }]);
  } else {
    insertSnippet(snipEsc(before) + '$1' + snipEsc(after));
  }
  editor.focus();
}

/** Adds \usepackage{pkg} to the main file's preamble if it's missing. */
async function ensurePackage(pkg, extra = '') {
  try {
    const plan = pkg === 'float' ? await figurePlan() : null;   // before the text is read: it can open other files
    if (plan && !plan.load) return;
    const e = await getModel(project.mainFile);
    const text = e.model.getValue();
    const cls = /\\documentclass(\[[^\]]*\])?\{([^}]*)\}/.exec(text)?.[2];
    if (pkg === 'graphicx' && cls === 'beamer') return;
    if (pkg === 'graphicx' && /\\usepackage(\[[^\]]*\])?\{[^}]*\b(graphicx|pgfplots|tikz)\b/.test(text)) return;
    const re = new RegExp(`\\\\(usepackage|RequirePackage)(\\[[^\\]]*\\])?\\{[^}]*\\b${pkg}\\b[^}]*\\}`);
    if (re.test(text)) return;
    const idx = text.search(/^\s*\\begin\{document\}/m);
    if (idx < 0) return;
    const pos = e.model.getPositionAt(idx);
    const line = text.slice(idx).startsWith('\n') ? pos.lineNumber + 1 : pos.lineNumber;
    e.model.pushEditOperations([], [{ range: new monaco.Range(line, 1, line, 1), text: plan ? `${plan.load}\n` : `\\usepackage{${pkg}}\n${extra ? extra + '\n' : ''}` }], () => null);
    toast(L(`\\usepackage{${pkg}} zu ${project.mainFile} hinzugefügt`, `Added \\usepackage{${pkg}} to ${project.mainFile}`));
  } catch {
    /* main file missing; ignore */
  }
}

/** Whether new figures can stay under their heading ([H]) in this project, and what the main file needs for it. */
async function figurePlan() {
  try {
    const main = (await getModel(project.mainFile)).model.getValue();
    const has = (p) => files.some((f) => f.type === 'file' && f.path === p);
    const paths = preambleInputs(main).map((p) => (has(p) ? p : `${p}.tex`)).filter(has);
    paths.push(...files.filter((f) => /^lab\/[^/]+\/preamble\.tex$/.test(f.path)).map((f) => f.path));
    let inputs = '';
    for (const p of paths) inputs += `${(await getModel(p)).model.getValue()}\n`;
    return floatPlan(main, inputs);
  } catch {
    return floatPlan('');
  }
}

/** figurePlan for the autocomplete, which cannot wait: a preamble spread over other files keeps LaTeX's default. */
function figureStaysNow() {
  const m = project && models.get(project.mainFile);
  if (!m) return false;
  const main = m.model.getValue();
  if (preambleInputs(main).length || files.some((f) => /^lab\/[^/]+\/preamble\.tex$/.test(f.path))) return false;
  return floatPlan(main).keep;
}

function slug(s) {
  return String(s).toLowerCase().replace(/\.[^.]+$/, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'item';
}

/** If an image/binary preview is showing, switch back to the last LaTeX file so inserts land there. */
async function ensureTexEditor() {
  const m = activePath && models.get(activePath);
  if (m && m.model.getLanguageId() === 'latex' && !$('#monaco').classList.contains('hidden')) return;
  const target = (lastTexPath && files.some((f) => f.path === lastTexPath) && lastTexPath) || project.mainFile;
  await openFile(target);
}

async function insertFigure(path, caption, { width = '0.8', label } = {}) {
  await ensureTexEditor();
  const lbl = label || 'fig:' + slug(path.split('/').pop());
  const { keep } = await figurePlan();
  const ok = insertSnippet(
    `\\begin{figure}[${keep ? 'H' : 'htbp'}]\n\t\\centering\n\t\\includegraphics[width=${snipEsc(width)}\\linewidth]{${snipEsc(path)}}\n\t\\caption{\${1:${snipEsc(caption || L('Beschriftung', 'Caption'))}}}\n\t\\label{${snipEsc(lbl)}}\n\\end{figure}\n$0`
  );
  if (!ok) return;
  await ensurePackage('graphicx');
  if (keep) await ensurePackage('float');
}

async function figureDialog(preselect) {
  const images = files.filter((f) => f.type === 'file' && LATEX_IMG_RE.test(f.path));
  let selected = preselect || images[0]?.path || null;
  const body = h(`<div>
    <div class="row" style="margin-bottom:8px"><span class="grow" style="font-size:12.5px;font-weight:600;color:var(--text-muted)">${esc(L('Bild wählen', 'Choose an image'))}</span>
      <button class="btn sm" id="fd-upload">${icon('upload')}${esc(L('Bild hochladen…', 'Upload image…'))}</button></div>
    <div class="pick-grid" id="fd-grid"></div>
    <div class="grid2" style="margin-top:14px">
      <label class="field"><span>${esc(L('Beschriftung', 'Caption'))}</span><input class="input" id="fd-caption" placeholder="${esc(L('Abbildung beschreiben', 'Describe the figure'))}"></label>
      <label class="field"><span>Label</span><input class="input" id="fd-label"></label>
    </div>
    <label class="field"><span>${esc(L('Breite', 'Width'))}</span><select class="input" id="fd-width">
      ${['0.3', '0.4', '0.5', '0.6', '0.7', '0.8', '0.9', '1.0'].map((w) => `<option value="${w}" ${w === '0.8' ? 'selected' : ''}>${Math.round(w * 100)}${esc(L(' % der Zeilenbreite', '% of the line width'))}</option>`).join('')}
    </select></label>
    <input type="file" accept="image/*,.pdf,.eps" hidden id="fd-file"></div>`);
  const grid = body.querySelector('#fd-grid');
  const labelInput = body.querySelector('#fd-label');
  const renderGrid = (list) => {
    grid.innerHTML = list.length ? '' : `<div class="hint" style="grid-column:1/-1">${esc(L('Noch keine Bilder in diesem Projekt — lade eines hoch.', 'No images in this project yet — upload one.'))}</div>`;
    for (const f of list) {
      const it = h(`<div class="pick-item ${f.path === selected ? 'selected' : ''}" title="${esc(f.path)}">
        ${IMAGE_RE.test(f.path) ? `<img loading="lazy" src="${fileUrl(projectId, f.path)}&t=${f.mtime}">` : `<div class="noimg">${icon('pdf')}</div>`}
        <div class="fn">${esc(f.path.split('/').pop())}</div></div>`);
      it.onclick = () => {
        selected = f.path;
        labelInput.value = 'fig:' + slug(f.path.split('/').pop());
        grid.querySelectorAll('.pick-item').forEach((x) => x.classList.toggle('selected', x === it));
      };
      grid.appendChild(it);
    }
  };
  renderGrid(images);
  if (selected) labelInput.value = 'fig:' + slug(selected.split('/').pop());
  body.querySelector('#fd-upload').onclick = () => body.querySelector('#fd-file').click();
  body.querySelector('#fd-file').onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    const [p] = await uploadFiles([{ file: f, rel: f.name }], () => 'images');
    if (p) {
      selected = p;
      labelInput.value = 'fig:' + slug(p.split('/').pop());
      renderGrid(files.filter((x) => x.type === 'file' && LATEX_IMG_RE.test(x.path)));
    }
  };
  const res = await modal({
    title: L('Abbildung einfügen', 'Insert figure'),
    body,
    wide: true,
    buttons: [
      { label: L('Abbrechen', 'Cancel'), value: null },
      { label: L('Einfügen', 'Insert'), value: 'ok', cls: 'primary' },
    ],
    validate: () => {
      if (!selected) {
        toast(L('Wähle zuerst ein Bild oder lade eines hoch', 'Choose or upload an image first'));
        return false;
      }
    },
  });
  if (!res) return;
  await insertFigure(selected, body.querySelector('#fd-caption').value.trim(), {
    width: body.querySelector('#fd-width').value,
    label: labelInput.value.trim(),
  });
}

async function tableDialog() {
  const body = h(`<div>
    <div class="grid2">
      <label class="field"><span>${esc(L('Spalten', 'Columns'))}</span><input class="input" type="number" min="1" max="20" value="3" id="td-cols"></label>
      <label class="field"><span>${esc(L('Zeilen (ohne Kopf)', 'Rows (without header)'))}</span><input class="input" type="number" min="1" max="50" value="3" id="td-rows"></label>
      <label class="field"><span>${esc(L('Beschriftung', 'Caption'))}</span><input class="input" id="td-caption" placeholder="${esc(L('Tabellenbeschriftung', 'Table caption'))}"></label>
      <label class="field"><span>Label</span><input class="input" id="td-label" value="tab:my-table"></label>
    </div>
    <label class="check"><input type="checkbox" id="td-booktabs" checked><span>${esc(L('booktabs-Linien verwenden (empfohlen)', 'Use booktabs rules (recommended)'))}<div class="hint">${esc(L('Fügt bei Bedarf \\usepackage{booktabs} hinzu.', 'Adds \\usepackage{booktabs} if needed.'))}</div></span></label>
    <label class="check"><input type="checkbox" id="td-float" checked><span>${esc(L('In eine schwebende Tabellenumgebung mit Beschriftung setzen', 'Wrap in a floating table environment with caption'))}</span></label></div>`);
  const res = await modal({ title: L('Tabelle einfügen', 'Insert table'), body, buttons: [{ label: L('Abbrechen', 'Cancel'), value: null }, { label: L('Einfügen', 'Insert'), value: 'ok', cls: 'primary' }] });
  if (!res) return;
  const cols = Math.max(1, Math.min(20, +body.querySelector('#td-cols').value || 3));
  const rows = Math.max(1, Math.min(50, +body.querySelector('#td-rows').value || 3));
  const bt = body.querySelector('#td-booktabs').checked;
  const fl = body.querySelector('#td-float').checked;
  let n = 1;
  const cell = (d) => `\${${n++}:${d}}`;
  const ind = fl ? '\t\t' : '\t';
  const lines = [];
  lines.push(`${ind}${bt ? '\\\\toprule' : '\\\\hline'}`);
  lines.push(ind + Array.from({ length: cols }, (_, i) => cell(`${L('Kopf', 'Header')} ${i + 1}`)).join(' & ') + ' \\\\\\\\');
  lines.push(`${ind}${bt ? '\\\\midrule' : '\\\\hline'}`);
  for (let r = 0; r < rows; r++) lines.push(ind + Array.from({ length: cols }, () => cell(' ')).join(' & ') + ' \\\\\\\\');
  lines.push(`${ind}${bt ? '\\\\bottomrule' : '\\\\hline'}`);
  const spec = bt ? 'l' + 'c'.repeat(cols - 1) : '|' + Array(cols).fill('c').join('|') + '|';
  const tabular = `${fl ? '\t' : ''}\\\\begin{tabular}{${spec}}\n${lines.join('\n')}\n${fl ? '\t' : ''}\\\\end{tabular}`;
  const caption = snipEsc(body.querySelector('#td-caption').value.trim() || L('Beschriftung', 'Caption'));
  const label = snipEsc(body.querySelector('#td-label').value.trim());
  const snip = fl
    ? `\\\\begin{table}[htbp]\n\t\\\\centering\n\t\\\\caption{${caption}}\n\t\\\\label{${label}}\n${tabular}\n\\\\end{table}\n$0`
    : `${tabular}\n$0`;
  await ensureTexEditor();
  if (insertSnippet(snip) && bt) ensurePackage('booktabs');
}

/* The one pgfplots dialog of the editor: the toolbar opens it empty, a Lab data series ("Daten → Diagramm") opens it
   filled in (file, columns, axis labels, caption). Several y columns, the style, axis ranges and scales, size and legend
   can be chosen; a preview draws the data as they will appear. A semicolon file with decimal commas is read as such. */
const PD_COLORS = ['#1f4e9e', '#c0392b', '#2e8b57', '#8e44ad', '#d35400', '#0e7490'];
const PD_LEGEND = [['', L('automatisch', 'automatic')], ['north east', L('oben rechts', 'top right')], ['north west', L('oben links', 'top left')],
  ['south east', L('unten rechts', 'bottom right')], ['south west', L('unten links', 'bottom left')], ['outer north east', L('rechts daneben', 'outside right')]];
/** Columns and numbers of a delimited text file (first non-comment line = names). */
function pdParse(text) {
  const lines = String(text).split(/\r?\n/).filter((l) => l.trim() && !/^\s*[#%]/.test(l));
  const first = lines[0] || '';
  const sep = first.includes('\t') ? 'tab' : first.includes(';') ? 'semicolon' : first.includes(',') ? 'comma' : 'space';
  const split = (l) => l.split(sep === 'tab' ? '\t' : sep === 'semicolon' ? ';' : sep === 'comma' ? ',' : /\s+/).map((s) => s.trim());
  const cols = split(first).filter(Boolean);
  const rows = lines.slice(1).map(split);
  const comma = sep !== 'comma' && rows.some((r) => r.some((c) => /^[-+]?\d*,\d+(?:[eE][-+]?\d+)?$/.test(c)));
  const num = (c) => { const v = parseFloat(comma ? String(c).replace(',', '.') : c); return Number.isFinite(v) ? v : NaN; };
  const values = Object.fromEntries(cols.map((c, i) => [c, rows.map((r) => num(r[i]))]));
  return { cols, sep, comma, values, rows: rows.length };
}
/** A small SVG of the chosen series, with the same scales and limits as the chart. */
function pdPreview(data, o) {
  const W = 420, H = 230, Lm = 44, R = 10, T = 10, B = 28;
  if (!data || !o.ys.length || !data.values[o.x]) return `<div class="hint">${esc(L('Keine Daten zum Anzeigen.', 'No data to show.'))}</div>`;
  const tx = (v) => (o.logx ? (v > 0 ? Math.log10(v) : NaN) : v), ty = (v) => (o.logy ? (v > 0 ? Math.log10(v) : NaN) : v);
  const series = o.ys.map((y) => data.values[o.x].map((x, i) => [tx(x), ty((data.values[y] || [])[i])]).filter(([a, b]) => Number.isFinite(a) && Number.isFinite(b)));
  const all = series.flat();
  if (!all.length) return `<div class="hint">${esc(L('Diese Spalten enthalten keine Zahlen.', 'These columns hold no numbers.'))}</div>`;
  const lim = (k, lo, hi) => { const vs = all.map((p) => p[k]); let a = lo !== '' && Number.isFinite(+lo) ? (k ? ty(+lo) : tx(+lo)) : Math.min(...vs), b = hi !== '' && Number.isFinite(+hi) ? (k ? ty(+hi) : tx(+hi)) : Math.max(...vs); if (!(b > a)) { a -= 0.5; b += 0.5; } return [a, b]; };
  const [x0, x1] = lim(0, o.xmin, o.xmax), [y0, y1] = lim(1, o.ymin, o.ymax);
  const X = (v) => Lm + ((v - x0) / (x1 - x0)) * (W - Lm - R), Y = (v) => T + ((y1 - v) / (y1 - y0)) * (H - T - B);
  const f = (v) => v.toFixed(1), lab = (v, log) => { const n = log ? 10 ** v : v; return Math.abs(n) >= 1e4 || (Math.abs(n) < 1e-2 && n !== 0) ? n.toExponential(1) : String(+n.toPrecision(3)); };
  let g = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;background:#fff;border:1px solid var(--border, #e5e7eb);border-radius:6px" role="img" aria-label="${esc(L('Vorschau des Diagramms', 'Preview of the plot'))}"><defs><clipPath id="pdclip"><rect x="${Lm}" y="${T}" width="${W - Lm - R}" height="${H - T - B}"/></clipPath></defs>`;
  for (let k = 0; k <= 4; k++) {
    const yv = y0 + ((y1 - y0) * k) / 4, xv = x0 + ((x1 - x0) * k) / 4;
    if (o.grid) g += `<line x1="${Lm}" x2="${W - R}" y1="${f(Y(yv))}" y2="${f(Y(yv))}" stroke="#e5e7eb"/><line y1="${T}" y2="${H - B}" x1="${f(X(xv))}" x2="${f(X(xv))}" stroke="#e5e7eb"/>`;
    g += `<text x="${Lm - 4}" y="${f(Y(yv) + 3)}" text-anchor="end" font-size="9" fill="#6b7280">${esc(lab(yv, o.logy))}</text><text x="${f(X(xv))}" y="${H - B + 12}" text-anchor="middle" font-size="9" fill="#6b7280">${esc(lab(xv, o.logx))}</text>`;
  }
  g += `<g clip-path="url(#pdclip)">`;
  series.forEach((pts, i) => {
    const c = PD_COLORS[i % PD_COLORS.length];
    if (o.style !== 'marks' && pts.length > 1) g += `<path d="${pts.map((p, k) => `${k ? 'L' : 'M'}${f(X(p[0]))},${f(Y(p[1]))}`).join('')}" fill="none" stroke="${c}" stroke-width="1.6"/>`;
    if (o.style !== 'line') g += pts.map((p) => `<circle cx="${f(X(p[0]))}" cy="${f(Y(p[1]))}" r="1.8" fill="${c}"/>`).join('');
  });
  g += `</g><rect x="${Lm}" y="${T}" width="${W - Lm - R}" height="${H - T - B}" fill="none" stroke="#9ca3af"/>`;
  if (o.ys.length > 1 || o.legs.some(Boolean)) g += o.ys.map((y, i) => `<text x="${W - R - 4}" y="${T + 12 + i * 11}" text-anchor="end" font-size="9" fill="${PD_COLORS[i % PD_COLORS.length]}">${esc(o.legs[i] || y)}</text>`).join('');
  return g + '</svg>';
}
async function plotDialog(preset) {
  // old revisions and removed results are kept by Folio Lab, not data for a new chart (GENERATED_TEX names them)
  const dataFiles = files.filter((f) => f.type === 'file' && /\.(csv|dat|txt|tsv)$/i.test(f.path) && !GENERATED_TEX.test(f.path)).map((f) => f.path);
  if (preset && preset.file && !dataFiles.includes(preset.file)) dataFiles.unshift(preset.file);
  let mode = preset ? 'data' : 'function';
  const num = (id, ph = '') => `<input class="input" id="${id}" inputmode="decimal" placeholder="${esc(ph)}">`;
  const body = h(`<div>
    <div class="seg"${preset ? ' hidden' : ''}><button data-m="function" class="${mode === 'function' ? 'on' : ''}">${esc(L('Funktion', 'Function'))}</button><button data-m="data" class="${mode === 'data' ? 'on' : ''}">${esc(L('Datendatei (CSV)', 'Data file (CSV)'))}</button></div>
    <div id="pd-fn" class="${mode === 'function' ? '' : 'hidden'}">
      <label class="field"><span>${esc(L('Ausdruck in x', 'Expression in x'))}</span><input class="input mono" id="pd-expr" value="x^2"></label>
      <div class="hint" style="margin:-6px 0 12px">${L('pgfplots rechnet trigonometrische Funktionen in Grad: für Bogenmass <code>sin(deg(x))</code> schreiben.', 'pgfplots uses degrees for trig functions: write <code>sin(deg(x))</code> for radians.')}</div>
      <div class="grid2">
        <label class="field"><span>${esc(L('x von', 'x from'))}</span><input class="input" id="pd-from" value="-3"></label>
        <label class="field"><span>${esc(L('x bis', 'x to'))}</span><input class="input" id="pd-to" value="3"></label>
      </div>
    </div>
    <div id="pd-data" class="${mode === 'data' ? '' : 'hidden'}">
      ${dataFiles.length ? `<label class="field"><span>${esc(L('Datendatei', 'Data file'))}</span><select class="input" id="pd-file">${dataFiles.map((p) => `<option ${preset && p === preset.file ? 'selected' : ''}>${esc(p)}</option>`).join('')}</select></label>
      <div class="grid2"><label class="field"><span>${esc(L('x-Spalte', 'x column'))}</span><select class="input" id="pd-x"></select></label>
      <div class="field"><span>${esc(L('y-Spalten', 'y columns'))}</span><div id="pd-ys" class="pd-ys" style="display:flex;flex-wrap:wrap;gap:4px 12px"></div></div></div>
      <div id="pd-prev" style="margin:4px 0 10px"></div>` : `<p class="hint">${esc(L('Keine .csv/.dat-Dateien im Projekt. Lade zuerst eine hoch (erste Zeile = Spaltennamen).', 'No .csv/.dat files in the project. Upload one first (first row = column names).'))}</p>`}
    </div>
    <div class="grid2">
      <label class="field"><span>${esc(L('x-Achsenbeschriftung', 'x-axis label'))}</span><input class="input" id="pd-xl" value="$x$"></label>
      <label class="field"><span>${esc(L('y-Achsenbeschriftung', 'y-axis label'))}</span><input class="input" id="pd-yl" value="$y$"></label>
      <label class="field"><span>${esc(L('Beschriftung', 'Caption'))}</span><input class="input" id="pd-cap" placeholder="${esc(L('Optional — setzt das Diagramm in eine Abbildung', 'Optional — wraps the plot in a figure'))}"></label>
      <label class="field"><span>${esc(L('Darstellung', 'Style'))}</span><select class="input" id="pd-style"><option value="line">${esc(L('Linie', 'Line'))}</option><option value="marks">${esc(L('Punkte', 'Points'))}</option><option value="both">${esc(L('Linie mit Punkten', 'Line with points'))}</option></select></label>
    </div>
    <details class="pd-more"><summary>${esc(L('Mehr: Legende, Achsen, Grösse', 'More: legend, axes, size'))}</summary>
      <div id="pd-legs" class="grid2" style="margin-top:8px"></div>
      <div class="grid2">
        <label class="field"><span>${esc(L('Legende', 'Legend'))}</span><select class="input" id="pd-lpos">${PD_LEGEND.map(([v, t]) => `<option value="${v}">${esc(t)}</option>`).join('')}<option value="none">${esc(L('keine', 'none'))}</option></select></label>
        <label class="field"><span>${esc(L('Gitter', 'Grid'))}</span><select class="input" id="pd-grid"><option value="major">${esc(L('Hauptlinien', 'major'))}</option><option value="both">${esc(L('Haupt- und Nebenlinien', 'major and minor'))}</option><option value="none">${esc(L('kein', 'none'))}</option></select></label>
        <label class="field"><span>x min</span>${num('pd-xmin', L('auto', 'auto'))}</label><label class="field"><span>x max</span>${num('pd-xmax', L('auto', 'auto'))}</label>
        <label class="field"><span>y min</span>${num('pd-ymin', L('auto', 'auto'))}</label><label class="field"><span>y max</span>${num('pd-ymax', L('auto', 'auto'))}</label>
        <label class="field"><span>${esc(L('Breite (Anteil der Zeilenbreite)', 'Width (share of the line width)'))}</span>${num('pd-w', '0.85')}</label>
        <label class="field"><span>${esc(L('Höhe in cm', 'Height in cm'))}</span>${num('pd-h', '6.5')}</label>
      </div>
      <label class="check"><input type="checkbox" id="pd-logx"><span>${esc(L('x logarithmisch', 'log x'))}</span></label>
      <label class="check"><input type="checkbox" id="pd-logy"><span>${esc(L('y logarithmisch', 'log y'))}</span></label>
    </details></div>`);
  const $b = (s) => body.querySelector(s);
  const seg = body.querySelectorAll('.seg button');
  seg.forEach((b) => {
    b.onclick = () => {
      mode = b.dataset.m;
      seg.forEach((x) => x.classList.toggle('on', x === b));
      $b('#pd-fn').classList.toggle('hidden', mode !== 'function');
      $b('#pd-data').classList.toggle('hidden', mode !== 'data');
      if (mode === 'data' && $b('#pd-style').value === 'line') $b('#pd-style').value = 'marks';
      redraw();
    };
  });
  if (preset) {
    if (preset.xl) $b('#pd-xl').value = preset.xl;
    if (preset.yl) $b('#pd-yl').value = preset.yl;
    if (preset.caption) $b('#pd-cap').value = preset.caption;
    $b('#pd-style').value = preset.style || 'marks';
  }
  let data = null;
  const ysOn = () => [...body.querySelectorAll('#pd-ys input:checked')].map((i) => i.value);
  const opts = () => ({
    x: $b('#pd-x') ? $b('#pd-x').value : '', ys: ysOn(), style: $b('#pd-style').value, grid: $b('#pd-grid').value !== 'none',
    logx: $b('#pd-logx').checked, logy: $b('#pd-logy').checked, legs: ysOn().map((y) => ($b(`[data-leg="${CSS.escape(y)}"]`) || {}).value || ''),
    xmin: $b('#pd-xmin').value.trim().replace(',', '.'), xmax: $b('#pd-xmax').value.trim().replace(',', '.'),
    ymin: $b('#pd-ymin').value.trim().replace(',', '.'), ymax: $b('#pd-ymax').value.trim().replace(',', '.'),
  });
  const legFields = () => {
    const keep = Object.fromEntries([...body.querySelectorAll('[data-leg]')].map((i) => [i.dataset.leg, i.value]));
    const ys = mode === 'data' ? ysOn() : ['f'];
    $b('#pd-legs').innerHTML = ys.map((y) => `<label class="field"><span>${esc(L('Legendeneintrag', 'Legend entry'))}${ys.length > 1 ? ` ${esc(y)}` : ''}</span><input class="input" data-leg="${esc(y)}" placeholder="${esc(ys.length > 1 ? y : L('Optional', 'Optional'))}"></label>`).join('');
    for (const i of body.querySelectorAll('[data-leg]')) if (keep[i.dataset.leg] != null) i.value = keep[i.dataset.leg];
  };
  const redraw = () => { if ($b('#pd-prev')) $b('#pd-prev').innerHTML = mode === 'data' ? pdPreview(data, opts()) : ''; };
  const loadCols = async () => {
    const sel = $b('#pd-file');
    if (!sel) return;
    data = pdParse(await api('GET', fileUrl(projectId, sel.value)));
    const want = preset && sel.value === preset.file ? preset : null;
    $b('#pd-x').innerHTML = data.cols.map((c) => `<option ${want && c === want.x ? 'selected' : ''}>${esc(c)}</option>`).join('');
    const ys = want && want.ys && want.ys.length ? want.ys : data.cols.slice(1, 2);
    $b('#pd-ys').innerHTML = data.cols.map((c) => `<label class="check" style="margin:0"><input type="checkbox" value="${esc(c)}" ${ys.includes(c) ? 'checked' : ''}><span>${esc(c)}</span></label>`).join('');
    legFields();
    redraw();
  };
  $b('#pd-file')?.addEventListener('change', loadCols);
  body.addEventListener('change', (e) => { if (e.target.closest('#pd-ys')) legFields(); if (e.target.id !== 'pd-file') redraw(); });
  body.addEventListener('input', (e) => { if (e.target.matches('input')) redraw(); });
  legFields();
  loadCols().catch((e) => { if ($b('#pd-prev')) $b('#pd-prev').innerHTML = `<div class="hint">${esc(L('Datei nicht lesbar: ', 'File not readable: ') + e.message)}</div>`; });

  const res = await modal({ title: L('Diagramm einfügen', 'Insert plot'), body, wide: true, buttons: [{ label: L('Abbrechen', 'Cancel'), value: null }, { label: L('Einfügen', 'Insert'), value: 'ok', cls: 'primary' }] });
  if (!res) return null;
  const v = (id) => body.querySelector(id)?.value.trim() || '';
  const o = opts();
  const style = { line: 'thick, no markers', marks: 'only marks, mark size=1.2pt', both: 'thick, mark size=1.2pt' }[o.style];
  const plots = [];
  if (mode === 'data') {
    if (!v('#pd-file')) { toast(L('Keine Datendatei gewählt', 'No data file selected'), 'error'); return null; }
    if (!o.ys.length) { toast(L('Keine y-Spalte gewählt', 'No y column selected'), 'error'); return null; }
    const tab = [`col sep=${data ? data.sep : 'comma'}`, ...(data && data.comma ? ['/pgf/number format/read comma as period'] : [])].join(', ');
    o.ys.forEach((y, i) => plots.push([`\\addplot+[${style}] table[x=${o.x}, y=${y}, ${tab}] {${v('#pd-file')}};`, o.legs[i] || (o.ys.length > 1 ? texEsc(y.replace(/_/g, ' ')) : '')]));
  } else {
    plots.push([`\\addplot+[${style}, domain=${v('#pd-from') || -3}:${v('#pd-to') || 3}, samples=100] {${v('#pd-expr') || 'x^2'}};`, o.legs[0] || '']);
  }
  const n = (s) => s.replace(/[^0-9eE+\-.]/g, '');
  const ax = [`xlabel={${v('#pd-xl')}}`, `ylabel={${v('#pd-yl')}}`,
    ...(o.grid ? [`grid=${$b('#pd-grid').value === 'both' ? 'both' : 'major'}`] : []),
    `width=${n(v('#pd-w').replace(',', '.')) || '0.85'}\\linewidth`, `height=${n(v('#pd-h').replace(',', '.')) || '6.5'}cm`,
    ...(o.xmin ? [`xmin=${n(o.xmin)}`] : []), ...(o.xmax ? [`xmax=${n(o.xmax)}`] : []), ...(o.ymin ? [`ymin=${n(o.ymin)}`] : []), ...(o.ymax ? [`ymax=${n(o.ymax)}`] : []),
    ...(o.logx ? ['xmode=log'] : []), ...(o.logy ? ['ymode=log'] : []),
    ...($b('#pd-lpos').value && $b('#pd-lpos').value !== 'none' ? [`legend pos=${$b('#pd-lpos').value}`] : [])];
  const legOn = $b('#pd-lpos').value !== 'none';
  const lines = plots.map(([p, leg]) => `\t\t${p}${legOn && leg ? `\n\t\t\\addlegendentry{${leg}}` : ''}`).join('\n');
  const axis = `\\begin{tikzpicture}\n\t\\begin{axis}[${ax.join(', ')}]\n${lines}\n\t\\end{axis}\n\\end{tikzpicture}`;
  const cap = v('#pd-cap');
  if (preset) {        // a Lab data series: the Lab panel inserts it (floats, packages and the cursor as for its other pieces)
    return `\\begin{figure}[H]\n\t\\centering\n${axis.replace(/^/gm, '\t')}\n\t\\caption{${cap || 'Data'}}\n\t\\label{${preset.label}}\n\\end{figure}\n`;
  }
  const keep = !!cap && (await figurePlan()).keep;
  const raw = cap
    ? `\\begin{figure}[${keep ? 'H' : 'htbp'}]\n\t\\centering\n${axis.replace(/^/gm, '\t')}\n\t\\caption{${cap}}\n\t\\label{fig:${slug(cap)}}\n\\end{figure}\n`
    : axis + '\n';
  if (!insertSnippet(snipEsc(raw) + '$0')) return null;
  await ensurePackage('pgfplots', '\\pgfplotsset{compat=1.18}');
  if (keep) await ensurePackage('float');
  return raw;
}

async function citeDialog() {
  symbols = await api('GET', `/api/projects/${projectId}/symbols`).catch(() => symbols);
  // Folio Lab results bring their own references (lab/<slug>/refs.bib, merged into lab/references.bib): show them under
  // their result, once, with a way to take the whole result out of the report.
  const fromLab = (c) => /^lab\/([^/]+)\/refs\.bib$/i.exec(c.file)?.[1] || null;
  const labKeys = new Set(symbols.cites.filter(fromLab).map((c) => c.key));
  const seenKeys = new Set();
  let cites = symbols.cites.filter((c) => {
    if (/^lab\/references\.bib$/i.test(c.file) && labKeys.has(c.key)) return false;
    const id = `${fromLab(c) || ''}|${c.key}`;
    if (seenKeys.has(id)) return false;
    seenKeys.add(id);
    return true;
  });
  const results = new Map();
  if (labKeys.size) {
    const list = await api('GET', `/api/projects/${projectId}/lab`).catch(() => []);
    for (const b of Array.isArray(list) ? list : list.results || []) results.set(b.slug, b.title || b.slug);
  }
  const main = (await getModel(project.mainFile).catch(() => null))?.model.getValue() || '';
  const defCmd = /\{biblatex\}/.test(main) ? 'autocite' : /\{natbib\}/.test(main) ? 'citep' : 'cite';
  const chosen = new Set();
  const body = h(`<div>
    ${cites.length ? '' : `<p class="hint">${L('Keine Einträge in den .bib-Dateien dieses Projekts gefunden. Lege eine Datei <b>references.bib</b> an, füge Einträge hinzu und lade sie mit <code>\\addbibresource{references.bib}</code> (biblatex) oder <code>\\bibliography{references}</code> (BibTeX).', 'No entries found in this project\'s .bib files. Create a <b>references.bib</b> file and add entries, then load it with <code>\\addbibresource{references.bib}</code> (biblatex) or <code>\\bibliography{references}</code> (BibTeX).')}</p>`}
    <div class="row" style="margin-bottom:10px"><input class="input grow" id="cd-q" aria-label="${esc(L('Zitate suchen', 'Search citations'))}" placeholder="${esc(L('Nach Schlüssel, Titel oder Autor suchen', 'Search by key, title or author'))}"><select class="input" id="cd-cmd" style="width:140px">
      ${['cite', 'autocite', 'parencite', 'textcite', 'citep', 'citet', 'footcite'].map((c) => `<option ${c === defCmd ? 'selected' : ''}>${c}</option>`).join('')}</select></div>
    <div class="cite-list" id="cd-list"></div></div>`);
  const listEl = body.querySelector('#cd-list');
  const render = () => {
    const q = body.querySelector('#cd-q').value.toLowerCase();
    const shown = cites.filter((c) => !q || `${c.key} ${c.title} ${c.author} ${results.get(fromLab(c)) || ''}`.toLowerCase().includes(q));
    const row = (c) => {
      const el = h(`<label class="cite-row"><input type="checkbox" ${chosen.has(c.key) ? 'checked' : ''}><div>
        <div class="k">${esc(c.key)}</div><div class="t">${esc(c.title || L('(kein Titel)', '(no title)'))}</div>
        <div class="a">${esc([c.author, c.year].filter(Boolean).join(' · '))}</div></div></label>`);
      el.querySelector('input').onchange = (e) => (e.target.checked ? chosen.add(c.key) : chosen.delete(c.key));
      return el;
    };
    const own = shown.filter((c) => !fromLab(c));
    const groups = new Map();
    for (const c of shown.filter(fromLab)) {
      if (!groups.has(fromLab(c))) groups.set(fromLab(c), []);
      groups.get(fromLab(c)).push(c);
    }
    const out = own.map(row);
    for (const [s, list] of groups) {
      const head = h(`<div class="cite-group"><span><i>${esc(L('Folio-Lab-Ergebnis', 'Folio Lab result'))}</i> ${esc(results.get(s) || s)}</span>
        <button class="btn sm ghost" title="${esc(L('Dieses Ergebnis samt allen Stellen im Text, die es verwenden, aus dem Bericht nehmen', 'Take this result out of the report, with every place of the text that uses it'))}">${esc(L('Ergebnis entfernen…', 'Remove result…'))}</button></div>`);
      head.querySelector('button').onclick = async () => {
        try {
          if (!(await removeResult(s))) return;
          cites = cites.filter((c) => fromLab(c) !== s);
          for (const c of list) chosen.delete(c.key);
          render();
        } catch (e) {
          toast(e.message, 'error', 8000);
        }
      };
      out.push(head, ...list.map(row));
    }
    listEl.replaceChildren(...out);
  };
  body.querySelector('#cd-q').oninput = render;
  render();
  const res = await modal({ title: L('Zitat einfügen', 'Insert citation'), body, wide: true, buttons: [{ label: L('Abbrechen', 'Cancel'), value: null }, { label: L('Einfügen', 'Insert'), value: 'ok', cls: 'primary' }] });
  if (!res) return;
  const cmd = body.querySelector('#cd-cmd').value;
  await ensureTexEditor();
  if (!chosen.size) {
    if (insertSnippet(`\\\\${cmd}{$0}`)) editor.trigger('folio', 'editor.action.triggerSuggest', {});
    return;
  }
  insertSnippet(`\\\\${cmd}{${snipEsc([...chosen].join(','))}}$0`);
}

const FMT = {
  bold: () => wrap('\\textbf{', '}'),
  italic: () => wrap('\\textit{', '}'),
  section: () => insertSnippet(`\\\\section{\${1:${L('Titel', 'Title')}}}\n$0`),
  itemize: () => insertSnippet('\\\\begin{itemize}\n\t\\\\item $0\n\\\\end{itemize}'),
  enumerate: () => insertSnippet('\\\\begin{enumerate}\n\t\\\\item $0\n\\\\end{enumerate}'),
  math: (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    contextMenu(r.left, r.bottom + 4, [
      { label: L('Formel im Text  $…$', 'Inline math  $…$'), icon: 'sigma', action: () => wrap('$', '$') },
      { label: L('Nummerierte Gleichung', 'Numbered equation'), icon: 'sigma', action: () => insertSnippet('\\\\begin{equation}\n\t${1:E = mc^2}\n\t\\\\label{eq:${2:label}}\n\\\\end{equation}\n$0') },
      { label: L('Abgesetzte Formel ohne Nummer  \\[…\\]', 'Unnumbered display math  \\[…\\]'), icon: 'sigma', action: () => insertSnippet('\\\\[\n\t$1\n\\\\]\n$0') },
      { label: L('Ausgerichtete Gleichungen', 'Aligned equations'), icon: 'sigma', action: () => insertSnippet('\\\\begin{align}\n\t${1:a} &= ${2:b} \\\\\\\\\n\t${3:c} &= ${4:d}\n\\\\end{align}\n$0') },
    ]);
  },
  figure: () => figureDialog(),
  table: () => tableDialog(),
  plot: () => plotDialog(),
  cite: () => citeDialog(),
  ref: () => {
    if (insertSnippet('\\\\ref{$0}')) editor.trigger('folio', 'editor.action.triggerSuggest', {});
  },
  link: () => insertSnippet(`\\\\href{\${1:https://}}{\${2:${L('Linktext', 'link text')}}}$0`),
  lab: () => openLab(),
  values: () => toggleValues(),
  import: () => openImport(),
  manager: () => openManager().catch((e) => toast(e.message, 'error', 8000)),
};
document.querySelectorAll('[data-fmt]').forEach((b) => {
  b.onclick = (e) => FMT[b.dataset.fmt](e);
});

// ---------------------------------------------------------------- Folio Lab (analysis results, see lab.js)
/** Re-read open models under a path prefix after the server rewrote those files (unless they have unsaved edits). */
async function reloadFromDisk(prefix) {
  for (const [p, e] of models) {
    if (!p.startsWith(prefix) || e.model.isDisposed() || e.model.getVersionId() !== e.savedVersion) continue;
    try {
      const r = await api('GET', fileUrl(projectId, p), undefined, { raw: true });
      e.model.setValue(await r.text());
      e.savedVersion = e.model.getVersionId();
      e.version = r.headers.get('X-Folio-Version');
    } catch {
      /* file gone */
    }
  }
  updateSaveState();
}
/** After the file list was refreshed: open files that changed on disk (another tab, a result sent from a module) and
 *  have no unsaved edits here are read again. Files with unsaved edits are left; their next save asks. */
async function reloadChanged() {
  for (const [p, e] of models) {
    const now = versionInList(p);
    if (!now || !e.version || now === e.version || e.model.isDisposed() || e.saving || e.model.getVersionId() !== e.savedVersion) continue;
    try {
      const s = await readServerFile(p);
      e.model.setValue(s.text);
      e.savedVersion = e.model.getVersionId();
      e.version = s.version;
      toast(L(`${p} neu geladen: sie wurde anderswo geändert`, `Reloaded ${p}: it was changed elsewhere`));
    } catch {
      /* gone: the next save explains */
    }
  }
  updateSaveState();
}
const labContext = {
  projectId,
  project: () => project,
  monaco: () => monaco,
  editor: () => editor,
  insertSnippet,
  snipEsc,
  ensurePackage,
  figurePlan,
  plotDialog,
  ensureTexEditor,
  getModel,
  refreshFiles,
  reloadFromDisk,
  texFiles: () => files.filter((f) => f.type === 'file' && /\.tex$/i.test(f.path)).map((f) => f.path),
  openTexts: () => [...models].filter(([p, e]) => /\.tex$/i.test(p) && !e.model.isDisposed()).map(([p, e]) => [p, e.model.getValue()]),
  save,
  forget,
};
initLab(labContext);
initValues(labContext);
initManager({
  ...labContext,
  openFile,
  compile: () => compile(),
  patchProject: async (patch) => {
    project = { ...project, ...(await api('PATCH', `/api/projects/${projectId}`, patch)) };
    return project;
  },
});
initImport({ projectId, refreshFiles, openLab });
initTools({
  projectId,
  monaco: () => monaco,
  languageFor,
  openFile,
  refreshFiles,
  reloadFromDisk,
  saveAll: () => saveAll(),
  /** Current text of a file: the open model (with unsaved edits) or the saved file. */
  currentText: async (p) => (models.has(p) ? models.get(p).model.getValue() : (await readServerFile(p)).text),
});
initWordCount($('#wc-state'));
window.addEventListener('keydown', (e) => {
  // Ctrl+Shift+F outside the editor (inside it Monaco's own action handles the same keys)
  if ((e.ctrlKey || e.metaKey) && e.shiftKey && (e.key === 'F' || e.key === 'f') && !document.querySelector('.modal-backdrop')) {
    e.preventDefault();
    openSearch();
  }
});
$('#btn-search').onclick = () => openSearch();

// ---------------------------------------------------------------- settings
// Files the hub generates (earlier revisions of a result, removed results, the bin) are never a main document.
const GENERATED_TEX = /(^|\/)lab\/(_removed|_unreadable)\/|(^|\/)lab\/[^/]+\/history\/|(^|\/)(trash|file-history)\//;
$('#btn-settings').onclick = async () => {
  const texFiles = files.filter((f) => f.type === 'file' && /\.tex$/i.test(f.path) && (!GENERATED_TEX.test(f.path) || f.path === project.mainFile));
  const spellUi = spell.settingsBlock(await spell.loadStatus().catch(() => null), { path: /\.tex$/i.test(activePath || '') ? activePath : null });
  const theme = localStorage.getItem('folio.theme') || 'system';
  const body = h(`<div>
    <div class="grid2">
      <label class="field"><span>Compiler</span><select class="input" id="s-engine">
        ${Object.entries(ENGINE_NAMES).map(([k, v]) => `<option value="${k}" ${k === project.engine ? 'selected' : ''}>${v}</option>`).join('')}</select></label>
      <label class="field"><span>${esc(L('Hauptdokument', 'Main document'))}</span><select class="input" id="s-main">
        ${texFiles.map((f) => `<option ${f.path === project.mainFile ? 'selected' : ''}>${esc(f.path)}</option>`).join('')}</select></label>
    </div>
    <div class="hint" style="margin:-6px 0 12px">${esc(L('XeLaTeX oder LuaLaTeX für Systemschriften (fontspec) und volles Unicode verwenden.', 'Use XeLaTeX or LuaLaTeX for system fonts (fontspec) and full Unicode.'))}</div>
    <label class="check"><input type="checkbox" id="s-shell" ${project.shellEscape ? 'checked' : ''}><span>${esc(L('Shell-Escape aktivieren', 'Enable shell-escape'))}
      <div class="hint">${esc(L('Nötig für minted, gnuplot-Diagramme, das svg-Paket und ausgelagertes TikZ. Nur für Dokumente aktivieren, denen du vertraust: LaTeX darf dann Programme auf deinem Rechner starten.', 'Needed by minted, gnuplot plots, the svg package and externalised TikZ. Only enable for documents you trust: it lets LaTeX run programs on your computer.'))}</div></span></label>
    <label class="check"><input type="checkbox" id="s-dedupe" ${project.methodsDedupe !== false ? 'checked' : ''}><span>${esc(L('Wiederholte Methoden kürzen', 'Shorten repeated methods'))}
      <div class="hint">${esc(L('Sätze, die einem früheren Ergebnis gleichen, werden im PDF durch einen Verweis darauf ersetzt. Deine Dateien behalten den vollen Text.', 'Sentences that are identical to an earlier result are replaced by a reference to it in the PDF. Your files keep the full text.'))}</div></span></label>
    <label class="check"><input type="checkbox" id="s-auto" ${settings.autoCompile ? 'checked' : ''}><span>${esc(L('Nach Änderungen automatisch kompilieren', 'Auto-compile after edits'))}</span></label>
    <div class="grid2">
      <label class="field"><span>${esc(L('Schriftgrösse im Editor', 'Editor font size'))}</span><input class="input" type="number" min="10" max="28" id="s-font" value="${settings.fontSize}"></label>
      <label class="field"><span>${esc(L('Darstellung', 'Theme'))}</span><select class="input" id="s-theme">
        ${[['system', L('System', 'system')], ['light', L('hell', 'light')], ['dark', L('dunkel', 'dark')]].map(([t, n]) => `<option value="${t}" ${t === theme ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select></label>
    </div>
    <div class="grid2">
      <label class="field"><span>${esc(L('Sprache', 'Language'))}</span><select class="input" id="s-lang">
        <option value="de" ${lang() === 'de' ? 'selected' : ''}>Deutsch</option><option value="en" ${lang() === 'en' ? 'selected' : ''}>English</option></select></label>
    </div>
    <label class="check"><input type="checkbox" id="s-wrap" ${settings.wordWrap ? 'checked' : ''}><span>${esc(L('Lange Zeilen umbrechen', 'Wrap long lines'))}</span></label>
    <div class="row" style="margin-top:6px"><button class="btn" id="s-clean">${icon('broom')}${esc(L('Zwischengespeicherte Build-Dateien löschen', 'Clear cached build files'))}</button>
      <span class="hint">${texStatus?.found ? `TeX: ${esc(texStatus.distribution)}` : esc(L('Keine TeX-Distribution gefunden', 'No TeX distribution found'))}</span></div></div>`);
  body.insertBefore(spellUi.el, body.querySelector('#s-clean').parentElement);
  body.querySelector('#s-clean').onclick = async () => {
    await api('POST', `/api/projects/${projectId}/clean`);
    toast(L('Build-Cache geleert', 'Build cache cleared'));
  };
  const res = await modal({ title: L('Einstellungen', 'Settings'), body, buttons: [{ label: L('Abbrechen', 'Cancel'), value: null }, { label: L('Speichern', 'Save'), value: 'ok', cls: 'primary' }] });
  if (!res) return;
  const patch = {
    engine: body.querySelector('#s-engine').value,
    shellEscape: body.querySelector('#s-shell').checked,
    methodsDedupe: body.querySelector('#s-dedupe').checked,
  };
  const main = body.querySelector('#s-main').value;
  if (main) patch.mainFile = main;
  const changed = patch.engine !== project.engine || patch.shellEscape !== project.shellEscape || patch.mainFile !== project.mainFile
    || patch.methodsDedupe !== (project.methodsDedupe !== false);
  try {
    project = { ...project, ...(await api('PATCH', `/api/projects/${projectId}`, patch)) };
  } catch (e) {
    toast(e.message, 'error');
  }
  await spellUi.apply();
  settings.autoCompile = body.querySelector('#s-auto').checked;
  settings.fontSize = Math.max(10, Math.min(28, +body.querySelector('#s-font').value || 14));
  settings.wordWrap = body.querySelector('#s-wrap').checked;
  store('autoCompile', settings.autoCompile);
  store('fontSize', settings.fontSize);
  store('wordWrap', settings.wordWrap);
  editor.updateOptions({ fontSize: settings.fontSize, wordWrap: settings.wordWrap ? 'on' : 'off' });
  applyTheme(body.querySelector('#s-theme').value);
  themeIcon();
  tree.setFiles(files, project.mainFile);
  const newLang = body.querySelector('#s-lang').value;
  if (newLang !== lang()) {
    // the pages are built once in one language: save everything, then reload in the other
    await saveAll({ explicit: true });
    setLang(newLang);
    location.reload();
    return;
  }
  if (changed) compile();
};

// an export fixes the current revision of every result in the report (Q22 a); the download itself changes nothing
const issueExport = (how) => api('POST', `/api/projects/${projectId}/issue`, { how }).catch(() => {});
$('#btn-download').onclick = async () => {
  if (!lastResult?.pdf && !pdf.numPages) return toast(L('Kompiliere zuerst das Dokument', 'Compile the document first'));
  if (lastResult && !lastResult.pdf && lastResult.stalePdf && !(await confirmBox(L('Älteres PDF herunterladen', 'Download older PDF'), L('Der letzte Lauf ist fehlgeschlagen, dieses PDF zeigt deinen neuesten Text nicht. Trotzdem herunterladen?', 'The last compile failed, so this PDF does not show your latest text. Download it anyway?'), { okLabel: L('Herunterladen', 'Download') }))) return;
  await issueExport('pdf');
  location.href = `/api/projects/${projectId}/output.pdf?download=1`;
};
// two kinds of ZIP. The Folio project re-imports into Folio; the portable one works in any LaTeX project.
function portablePrefix(name) {
  let p = String(name || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'bericht';
  if (!/^[a-z]/.test(p)) p = 'r-' + p;
  if (p.length > 24) p = p.slice(0, 25).replace(/-[^-]*$/, '') || p.slice(0, 24);
  return p.slice(0, 24).replace(/-+$/, '') || 'bericht';
}
async function downloadPortable() {
  const prefix = await prompt(L('Portables LaTeX (.zip)', 'Portable LaTeX (.zip)'), L('Präfix für Ordner, Labels und Zitatschlüssel', 'Prefix for the folder, labels and citation keys'), portablePrefix(project.name), {
    okLabel: L('Herunterladen', 'Download'),
    hint: L('Das ZIP enthält einen Ordner mit dem Text, einem Vorspann, den Quellen (biblatex und BibTeX) und nur den Dateien, die der Text verwendet. README.txt nennt die Zeilen, die ein anderes LaTeX-Projekt braucht.', 'The ZIP holds one folder with the text, a preamble, the references (biblatex and BibTeX) and only the files the text uses. README.txt lists the lines another LaTeX project needs.'),
  });
  if (prefix == null) return;
  try {
    await issueExport('zip');
    const r = await fetch(`/api/projects/${projectId}/zip?portable=1&prefix=${encodeURIComponent(prefix)}`);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `Export failed (${r.status})`);
    const cd = r.headers.get('Content-Disposition') || '';
    const m = /filename\*=UTF-8''([^;]+)/.exec(cd);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(await r.blob());
    a.download = m ? decodeURIComponent(m[1]) : `${prefix}.zip`;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => (URL.revokeObjectURL(a.href), a.remove()), 1000);
  } catch (e) {
    toast(e.message, 'error');
  }
}
$('#btn-zip').onclick = (e) => {
  const r = e.currentTarget.getBoundingClientRect();
  contextMenu(r.left, r.bottom + 4, [
    { label: L('Folio-Projekt mit Einstellungen (.zip, Backup)', 'Folio project with settings (.zip, backup)'), icon: 'folder', action: async () => (await issueExport('zip'), (location.href = `/api/projects/${projectId}/zip`)) },
    { label: L('Portables LaTeX für andere Projekte (.zip) …', 'Portable LaTeX for other projects (.zip) …'), icon: 'download', action: downloadPortable },
  ]);
};

// Global shortcuts (when focus is outside Monaco)
document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && (e.key === 's' || e.key === 'Enter')) {
    e.preventDefault();
    compile();
  }
});

// ---------------------------------------------------------------- boot
(async function boot() {
  try {
    await loadProject();
  } catch (e) {
    document.body.innerHTML = `<div class="empty" style="margin:15vh auto;max-width:440px"><h3>${esc(L('Projekt nicht gefunden', 'Project not found'))}</h3><p>${esc(e.message)}</p><a class="btn primary" href="/">${esc(L('Zurück zu den Projekten', 'Back to projects'))}</a></div>`;
    return;
  }
  updateLogsButton();
  updateSaveState();
  tree.setFiles(files, project.mainFile);
  api('GET', '/api/status').then((s) => {
    texStatus = s.tex;
    if (!s.tex.found) toast(L('Keine TeX-Distribution gefunden — setup.ps1 ausführen und Folio neu starten.', 'No TeX distribution found — run setup.ps1, then restart Folio.'), 'error', 10000);
  });
  scheduleSymbols(0);

  monaco = await loadMonaco();
  createEditor();
  spell.initSpell({
    monaco,
    editor,
    projectId,
    activePath: () => activePath,
    setSpell: (sp) => (project = { ...project, spell: sp }),
    patchProject: async (patch) => (project = { ...project, ...(await api('PATCH', `/api/projects/${projectId}`, patch)) }),
  });
  themeIcon();

  const last = store(`last.${projectId}`);
  const first = files.some((f) => f.path === last) ? last : files.some((f) => f.path === project.mainFile) ? project.mainFile : files.find((f) => f.type === 'file')?.path;
  if (first) await openFile(first);
  else {
    $('#monaco').classList.add('hidden');
    $('#preview').classList.remove('hidden');
    $('#preview').innerHTML = `<div class="welcome">${esc(L('Dieses Projekt ist leer. Lege eine Datei an oder lade eine hoch.', 'This project is empty. Create or upload a file to start.'))}</div>`;
  }

  if (project.build?.pdf || project.build?.stalePdf) {
    try {
      await pdf.load(`/api/projects/${projectId}/output.pdf?b=${project.build.buildId}`);
      $('#pdf-empty').classList.add('hidden');
      showStale(project.build.pdf ? null : project.build.stalePdf);
    } catch {
      /* stale */
    }
  }
  if (!project.compiling) compile();

  // Results may arrive from an analysis tab at any time: pick up new files when this tab comes back.
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') refreshFiles().then(reloadChanged).catch(() => {});
  });
  // Opened from an analysis ("Open report"): show the results that were just sent.
  const opened = new URLSearchParams(location.search);
  const labSlug = opened.get('lab');
  const valueSlug = opened.get('values');
  if (labSlug || valueSlug) history.replaceState(null, '', location.pathname);
  if (labSlug) openLab(labSlug);
  else if (valueSlug) showValues(valueSlug);
})();
