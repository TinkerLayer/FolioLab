// Project file tree: nested folders, selection, drag & drop (OS uploads and internal moves).
import { esc, icon, store } from '../ui.js';
import { L } from '../i18n.js';

export const IMAGE_RE = /\.(png|jpe?g|gif|bmp|webp|svg)$/i;
export const BINARY_RE = /\.(png|jpe?g|gif|bmp|webp|tiff?|ico|pdf|eps|ps|zip|gz|tgz|tar|7z|rar|ttf|otf|woff2?|pfb|afm|docx?|xlsx?|pptx?|odt|mp4|mov|mp3|wav|exe|dll|so|dylib|class|jar|pyc|synctex)$/i;

export function fileIcon(path) {
  if (/\.(tex|sty|cls|ltx|dtx)$/i.test(path)) return { name: 'file-text', cls: 'tex' };
  if (/\.(bib|bst|bbx|cbx)$/i.test(path)) return { name: 'book', cls: 'bib' };
  if (IMAGE_RE.test(path) || /\.(eps|tiff?)$/i.test(path)) return { name: 'image', cls: 'img' };
  if (/\.pdf$/i.test(path)) return { name: 'pdf', cls: 'pdf' };
  if (/\.(csv|tsv|dat|txt|json|xlsx?)$/i.test(path)) return { name: 'data', cls: 'data' };
  return { name: 'file', cls: '' };
}

export class FileTree {
  constructor(el, projectId, { onOpen, onContext, onMove, onUpload, onRename, onDelete }) {
    this.el = el;
    this.projectId = projectId;
    this.onOpen = onOpen;
    this.onContext = onContext;
    this.onMove = onMove;
    this.onUpload = onUpload;
    this.onRename = onRename;
    this.onDelete = onDelete;
    this.files = [];
    this.mainFile = null;
    this.selected = null;
    this.focusPath = null; // the item that takes the Tab stop and keyboard focus (roving tabindex)
    this.expanded = new Set(store(`tree.${projectId}`) || []);
    el.setAttribute('role', 'tree');
    el.setAttribute('aria-label', L('Dateien', 'Files'));
    el.addEventListener('keydown', (e) => this.onKey(e));
    this.bindRootDnD();
    el.addEventListener('contextmenu', (e) => {
      if (e.target === el) {
        e.preventDefault();
        this.onContext(null, 'dir', e.clientX, e.clientY);
      }
    });
  }

  setFiles(files, mainFile) {
    this.files = files;
    this.mainFile = mainFile;
    this.render();
  }

  select(path) {
    this.selected = path;
    // Make sure parents are expanded
    if (path) {
      const parts = path.split('/');
      for (let i = 1; i < parts.length; i++) this.expanded.add(parts.slice(0, i).join('/'));
      this.persist();
    }
    this.render();
    const el = this.el.querySelector(`[data-path="${CSS.escape(path || '')}"]`);
    el?.scrollIntoView({ block: 'nearest' });
  }

  /** Folder that new files should go into, based on the selection. */
  currentFolder() {
    const s = this.selected;
    if (!s) return '';
    const f = this.files.find((x) => x.path === s);
    if (f && f.type === 'dir') return s;
    return s.includes('/') ? s.slice(0, s.lastIndexOf('/')) : '';
  }

  persist() {
    store(`tree.${this.projectId}`, [...this.expanded]);
  }

  buildTree() {
    const root = { children: new Map() };
    for (const f of this.files) {
      const parts = f.path.split('/');
      let node = root;
      parts.forEach((part, i) => {
        const p = parts.slice(0, i + 1).join('/');
        if (!node.children.has(part)) node.children.set(part, { name: part, path: p, type: i === parts.length - 1 ? f.type : 'dir', children: new Map() });
        node = node.children.get(part);
      });
    }
    return root;
  }

  /** Keyboard: Up/Down/Home/End move, Right opens a folder (or steps into it), Left closes it (or goes to the parent),
   *  Enter opens, F2 renames, Delete deletes, the Menu key or Shift+F10 opens the context menu. */
  onKey(e) {
    const item = e.target.closest && e.target.closest('.tree-item');
    if (!item || e.target.closest('.more') && e.key === 'Enter') return;
    const items = [...this.el.querySelectorAll('.tree-item')];
    const i = items.indexOf(item);
    const path = item.dataset.path;
    const type = item.dataset.type;
    const go = (el) => {
      if (!el) return;
      this.focusPath = el.dataset.path;
      items.forEach((x) => x.tabIndex = x === el ? 0 : -1);
      el.focus();
    };
    const open = item.getAttribute('aria-expanded') === 'true';
    if (e.key === 'ArrowDown') go(items[i + 1]);
    else if (e.key === 'ArrowUp') go(items[i - 1]);
    else if (e.key === 'Home') go(items[0]);
    else if (e.key === 'End') go(items[items.length - 1]);
    else if (e.key === 'ArrowRight' && type === 'dir') {
      if (!open) this.toggle(path);
      else go(items[i + 1]);
    } else if (e.key === 'ArrowLeft') {
      if (type === 'dir' && open) this.toggle(path);
      else if (path.includes('/')) go(this.el.querySelector(`[data-path="${CSS.escape(path.slice(0, path.lastIndexOf('/')))}"]`));
    } else if (e.key === 'Enter' || e.key === ' ') {
      if (type === 'dir') this.toggle(path);
      else this.onOpen(path);
    } else if (e.key === 'F2' && this.onRename) this.onRename(path);
    else if (e.key === 'Delete' && this.onDelete) this.onDelete(path, type);
    else if (e.key === 'ContextMenu' || (e.shiftKey && e.key === 'F10')) {
      const r = item.getBoundingClientRect();
      this.selected = path;
      this.onContext(path, type, r.left + 24, r.bottom - 2);
    } else return;
    e.preventDefault();
  }

  /** Before `path` (a file or a folder) disappears from the list: the keyboard focus moves to the next item, else the previous
   *  one, so it is not lost (to the top of the list or to nowhere). Only when the focus was in the list or nowhere. */
  focusNear(path) {
    const a = document.activeElement;
    if (a && a !== document.body && !this.el.contains(a)) return;
    const items = [...this.el.querySelectorAll('.tree-item')].map((x) => x.dataset.path);
    const gone = (p) => p === path || p.startsWith(path + '/');
    const i = items.findIndex(gone);
    const next = items.slice(i + 1).find((p) => !gone(p)) || items.slice(0, Math.max(i, 0)).reverse().find((p) => !gone(p));
    if (!next) return;
    this.focusPath = next;
    this.selected = next;
    this.forceFocus = true;
  }

  toggle(path) {
    if (this.expanded.has(path)) this.expanded.delete(path);
    else this.expanded.add(path);
    this.persist();
    this.selected = path;
    this.focusPath = path;
    this.render();
  }

  render() {
    const hadFocus = this.el.contains(document.activeElement);
    const root = this.buildTree();
    const frag = document.createDocumentFragment();
    const walk = (node, depth) => {
      const kids = [...node.children.values()].sort((a, b) =>
        a.type !== b.type ? (a.type === 'dir' ? -1 : 1) : a.name.localeCompare(b.name, undefined, { sensitivity: 'base', numeric: true })
      );
      for (const k of kids) {
        frag.appendChild(this.renderItem(k, depth));
        if (k.type === 'dir' && this.expanded.has(k.path)) walk(k, depth + 1);
      }
    };
    walk(root, 0);
    this.el.replaceChildren(frag);
    if (!this.files.length) this.el.innerHTML = `<div class="outline-empty">${esc(L('Noch keine Dateien. Dateien hierher ziehen, um sie hochzuladen.', 'No files yet. Drop files here to upload.'))}</div>`;
    // exactly one item is in the Tab order: the one with focus, else the selection, else the first
    const items = [...this.el.querySelectorAll('.tree-item')];
    const stop = items.find((x) => x.dataset.path === this.focusPath) || items.find((x) => x.dataset.path === this.selected) || items[0];
    items.forEach((x) => (x.tabIndex = x === stop ? 0 : -1));
    if ((hadFocus || this.forceFocus) && stop) stop.focus({ preventScroll: true });
    this.forceFocus = false;
  }

  renderItem(node, depth) {
    const isDir = node.type === 'dir';
    const open = isDir && this.expanded.has(node.path);
    const fi = isDir ? { name: open ? 'folder-open' : 'folder', cls: 'folder' } : fileIcon(node.path);
    const el = document.createElement('div');
    el.className = `tree-item${open ? ' open' : ''}${this.selected === node.path ? ' selected' : ''}`;
    el.dataset.path = node.path;
    el.dataset.type = node.type;
    el.draggable = true;
    el.style.paddingLeft = 6 + depth * 14 + 'px';
    el.title = node.path;
    el.setAttribute('role', 'treeitem');
    el.setAttribute('aria-level', String(depth + 1));
    el.setAttribute('aria-selected', String(this.selected === node.path));
    if (isDir) el.setAttribute('aria-expanded', String(open));
    el.tabIndex = -1;
    el.addEventListener('focus', () => (this.focusPath = node.path));
    el.innerHTML = `<span class="chev">${isDir ? icon('chevron') : ''}</span><span class="ficon ${fi.cls}">${icon(fi.name)}</span>
      <span class="name">${esc(node.name)}</span>${node.path === this.mainFile ? `<span class="main-badge" title="${esc(L('Hauptdokument', 'Main document'))}">${L('HAUPT', 'MAIN')}</span>` : ''}
      <button class="btn ghost icon sm more" tabindex="-1" title="${esc(L('Mehr', 'More'))}" aria-label="${esc(L('Mehr', 'More'))}">${icon('more')}</button>`;
    el.onclick = (e) => {
      if (e.target.closest('.more')) {
        const r = e.target.closest('.more').getBoundingClientRect();
        this.selected = node.path;
        this.focusPath = node.path;
        this.render();
        this.onContext(node.path, node.type, r.left, r.bottom + 2);
        return;
      }
      this.focusPath = node.path;
      if (isDir) this.toggle(node.path);
      else this.onOpen(node.path);
    };
    el.oncontextmenu = (e) => {
      e.preventDefault();
      e.stopPropagation();
      this.selected = node.path;
      this.render();
      this.onContext(node.path, node.type, e.clientX, e.clientY);
    };
    el.ondragstart = (e) => {
      e.dataTransfer.setData('text/x-folio-path', node.path);
      e.dataTransfer.effectAllowed = 'move';
    };
    const folder = isDir ? node.path : node.path.includes('/') ? node.path.slice(0, node.path.lastIndexOf('/')) : '';
    el.ondragover = (e) => {
      e.preventDefault();
      e.stopPropagation();
      this.clearDropTargets();
      const target = isDir ? el : this.el.querySelector(`[data-path="${CSS.escape(folder)}"]`) || this.el;
      target.classList.add('drop-target');
    };
    el.ondragleave = () => el.classList.remove('drop-target');
    el.ondrop = (e) => this.handleDrop(e, folder);
    return el;
  }

  clearDropTargets() {
    this.el.querySelectorAll('.drop-target').forEach((x) => x.classList.remove('drop-target'));
    this.el.classList.remove('drop-target');
  }

  bindRootDnD() {
    this.el.addEventListener('dragover', (e) => {
      e.preventDefault();
      if (e.target === this.el) {
        this.clearDropTargets();
        this.el.classList.add('drop-target');
      }
    });
    this.el.addEventListener('dragleave', (e) => {
      if (!this.el.contains(e.relatedTarget)) this.clearDropTargets();
    });
    this.el.addEventListener('drop', (e) => this.handleDrop(e, ''));
  }

  async handleDrop(e, folder) {
    e.preventDefault();
    e.stopPropagation();
    this.clearDropTargets();
    const moved = e.dataTransfer.getData('text/x-folio-path');
    if (moved) {
      const name = moved.split('/').pop();
      const to = folder ? `${folder}/${name}` : name;
      if (to !== moved && !folder.startsWith(moved + '/') && folder !== moved) this.onMove(moved, to);
      return;
    }
    const items = [...(e.dataTransfer.items || [])];
    const entries = items.map((it) => it.webkitGetAsEntry && it.webkitGetAsEntry()).filter(Boolean);
    if (entries.length) {
      const files = [];
      await Promise.all(entries.map((en) => collectEntry(en, '', files)));
      this.onUpload(files, folder);
    } else if (e.dataTransfer.files.length) {
      this.onUpload([...e.dataTransfer.files].map((f) => ({ file: f, rel: f.name })), folder);
    }
  }
}

/** Recursively read a dropped file/folder entry into [{ file, rel }]. */
function collectEntry(entry, prefix, out) {
  return new Promise((resolve) => {
    if (entry.isFile) {
      entry.file(
        (f) => {
          out.push({ file: f, rel: prefix + f.name });
          resolve();
        },
        () => resolve()
      );
    } else if (entry.isDirectory) {
      const reader = entry.createReader();
      const all = [];
      const read = () =>
        reader.readEntries(async (batch) => {
          if (!batch.length) {
            await Promise.all(all.map((c) => collectEntry(c, prefix + entry.name + '/', out)));
            resolve();
          } else {
            all.push(...batch);
            read();
          }
        }, () => resolve());
      read();
    } else resolve();
  });
}
