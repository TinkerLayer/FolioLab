// Import manager: everything imported into this report in one window. Deleting a result or any piece of it also takes
// it out of the .tex files, the bibliography and the lab folder (server/labmanager.js), with one Undo.
import { api, fileUrl, esc, h, icon, modal, confirmBox, toast, fmtSize } from '../ui.js';
import { findUses, plainTex } from './labuses.mjs';
import { L } from '../i18n.js';

let ctx; // lab context plus { openFile, compile, patchProject }

export function initManager(c) {
  ctx = c;
}

const base = () => `/api/projects/${ctx.projectId}/lab-manager`;
const KIND = {
  get figure() { return L('Abbildung', 'Figure'); },
  get table() { return L('Tabelle', 'Table'); },
  get text() { return L('Text', 'Text'); },
  get data() { return L('Daten', 'Data'); },
};
// [German singular, German plural, English singular, English plural]
const WORDS = {
  piece: ['Teil', 'Teile', 'piece', 'pieces'], value: ['Wert', 'Werte', 'value', 'values'], reference: ['Literaturangabe', 'Literaturangaben', 'reference', 'references'],
  'methods sentence': ['Methodensatz', 'Methodensätze', 'methods sentence', 'methods sentences'], sentence: ['Satz', 'Sätze', 'sentence', 'sentences'],
  place: ['Stelle', 'Stellen', 'place', 'places'], file: ['Datei', 'Dateien', 'file', 'files'], result: ['Ergebnis', 'Ergebnisse', 'result', 'results'],
  variant: ['Variante', 'Varianten', 'variant', 'variants'],
};
const plural = (n, word) => {
  const w = WORDS[word];
  const en = L(0, 1) === 1;
  return `${n} ${en ? (n === 1 ? w[2] : w[3]) : n === 1 ? w[0] : w[1]}`;
};
const ACTION = {
  get remove() { return L('entfernen', 'remove'); },
  get freeze() { return L('einfrieren', 'freeze'); },
  get delete() { return L('löschen', 'delete'); },
  get keep() { return L('behalten', 'keep'); },
};
const lineOf = (t, i) => {
  let n = 1;
  for (let k = t.indexOf('\n'); k >= 0 && k < i; k = t.indexOf('\n', k + 1)) n++;
  return n;
};
const isCommented = (t, i) => /(^|[^\\])(\\\\)*%/.test(t.slice(t.lastIndexOf('\n', i - 1) + 1, i));

// ---------------------------------------------------------------- the text
async function readTexts(skip = new Set()) {
  await ctx.refreshFiles().catch(() => {});
  const files = {};
  for (const p of ctx.texFiles()) {
    if (p.startsWith('lab/') || skip.has(p)) continue;
    files[p] = (await ctx.getModel(p)).model.getValue();
  }
  return files;
}

/** Apply `uses` of one file; the positions in `checks` follow the edits. */
function applyTracked(file, text, uses, checks) {
  let out = text;
  for (const u of [...uses].sort((a, b) => b.start - a.start)) {
    const delta = u.replace.length - (u.end - u.start);
    for (const c of checks) {
      if (c.file !== file) continue;
      if (c.pos >= u.end) c.pos += delta;
      else if (c.pos > u.start) c.pos = u.start;
    }
    out = out.slice(0, u.start) + u.replace + out.slice(u.end);
  }
  return out;
}

/** The text after the deletion, group by group on one copy, and the sentences to read again. */
function planText(plan, files, keepNumbers) {
  const texts = { ...files };
  const uses = [];
  const checks = [];
  const applyFound = (found) => {
    const byFile = new Map();
    for (const u of found) {
      if (!byFile.has(u.file)) byFile.set(u.file, []);
      byFile.get(u.file).push(u);
    }
    for (const [f, list] of byFile) {
      for (const u of list) if (u.check) checks.push({ file: f, pos: u.start, what: u.action === 'freeze' ? L('mit † behalten', 'kept with †') : L('Wert oder Verweis entfernt', 'value or reference removed') });
      texts[f] = applyTracked(f, texts[f], list, checks);
    }
    uses.push(...found);
  };
  for (const g of plan.groups) {
    const shared = new Set(g.info.shared_labels || []);
    applyFound(findUses(texts, { ...g.info, labels: (g.info.labels || []).filter((l) => !shared.has(l)), removeOwn: !keepNumbers }));
    // a label another result also carries: its references go only if no float with that label is left
    const orphans = [...shared].filter((l) => !Object.values(texts).some((t) => t.includes(`\\label{${l}}`)));
    if (orphans.length) {
      applyFound(findUses(texts, { slug: g.slug, lang: g.info.lang, labels: orphans, keys: [], values: {}, numbers: g.info.numbers, section: null, only: { paths: [], values: [] }, removeOwn: !keepNumbers }));
    }
  }
  // anything that still names a deleted file (a command the search does not know)
  const gonePaths = plan.groups.flatMap((g) => (g.whole ? [`lab/${g.slug}/`] : (g.info.only && g.info.only.paths) || []));
  for (const [f, t] of Object.entries(texts)) {
    for (const n of gonePaths) {
      for (let i = t.indexOf(n); i >= 0; i = t.indexOf(n, i + n.length)) {
        if (!n.endsWith('/') && /[A-Za-z0-9_-]/.test(t[i + n.length] || '')) continue;
        if (!isCommented(t, i)) checks.push({ file: f, pos: i, what: L('nennt noch eine gelöschte Datei', 'still names a deleted file') });
      }
    }
  }
  const located = checks.map((c) => {
    const t = texts[c.file];
    const a = t.lastIndexOf('\n', c.pos - 1) + 1;
    const z = t.indexOf('\n', c.pos);
    return { file: c.file, line: lineOf(t, c.pos), what: c.what, text: t.slice(a, z < 0 ? t.length : z).trim().slice(0, 110) };
  });
  const changed = Object.fromEntries(Object.entries(texts).filter(([p, t]) => t !== files[p]));
  return { uses, checks: located, changed };
}

async function writeTexts(changed) {
  const before = {};
  for (const [p, text] of Object.entries(changed)) {
    const { model } = await ctx.getModel(p);
    before[p] = model.getValue();
    model.pushStackElement();
    model.pushEditOperations([], [{ range: model.getFullModelRange(), text }], () => null);
    model.pushStackElement();
  }
  await Promise.all(Object.keys(before).map((p) => ctx.save(p)));
  return before;
}

async function putBack(before) {
  for (const [p, text] of Object.entries(before)) {
    const { model } = await ctx.getModel(p);
    model.pushEditOperations([], [{ range: model.getFullModelRange(), text }], () => null);
  }
  await Promise.all(Object.keys(before).map((p) => ctx.save(p)));
}

// ---------------------------------------------------------------- confirmation
function goneLine(g) {
  if (g.whole) {
    const extra = g.promoted ? L(' (nichts Weiteres davon wird gezeigt)', ' (nothing else of it is shown)') : g.fork ? L(' (Variante)', ' (variant)') : '';
    return `<li><b>${esc(plainTex(g.title))}</b>: ${L('ganzes Ergebnis', 'whole result')}${extra}, ${fmtSize(g.bytes)}</li>`;
  }
  const bits = [
    g.gone.items.length ? plural(g.gone.items.length, 'piece') : '',
    g.gone.values.length ? plural(g.gone.values.length, 'value') : '',
    g.gone.citations.length ? plural(g.gone.citations.length, 'reference') : '',
    g.gone.steps.length ? plural(g.gone.steps.length, 'methods sentence') : '',
    g.gone.sentences ? `${plural(g.gone.sentences, 'sentence')} ${L('seines erzeugten Textes', 'of its generated text')}` : '',
  ].filter(Boolean);
  return `<li><b>${esc(plainTex(g.title))}</b>: ${bits.join(', ') || L('nichts', 'nothing')}${g.bytes ? `, ${fmtSize(g.bytes)}` : ''}</li>`;
}

/** The `what` of a use (built in labuses.mjs, English) in the page language. */
function W(u) {
  let w = String(u.what);
  if (L(0, 1) === 0) {
    if (u.kind === 'float') w = w.replace(/^table/, 'Tabelle').replace(/^figure/, 'Abbildung');
    else if (u.kind === 'section') w = w.replace(/^results section /, 'Ergebnisabschnitt ');
    else if (u.action === 'drop') w = w.replace(/ from \\/, ' aus \\');
  }
  return w;
}

function usesHtml(result) {
  const byFile = new Map();
  for (const u of result.uses) {
    if (!byFile.has(u.file)) byFile.set(u.file, []);
    byFile.get(u.file).push(u);
  }
  if (!byFile.size) return `<p class="hint">${L('Keine Stelle in deinem Text verwendet es.', 'No place in your text uses it.')}</p>`;
  const row = (u) => {
    const what = u.kind === 'cite' ? `${L('Zitat', 'citation')} <code>${esc(W(u))}</code>` : u.kind === 'value' || u.kind === 'ref' ? `<code>${esc(W(u))}</code>${u.action === 'freeze' ? ` → ${esc(plainTex(u.value ?? '??'))}†` : ''}` : esc(W(u));
    return `<li><span class="uses-act ${u.action}">${ACTION[u.action] || u.action}</span> ${L('Zeile', 'line')} ${u.line}: ${what}</li>`;
  };
  const files = [...byFile].map(([f, list]) => `<details class="uses-file"><summary>${esc(f)} · ${plural(list.length, 'place')}</summary><ul>${list.map(row).join('')}</ul></details>`).join('');
  return `<p>${L(`${plural(result.uses.length, 'place')} in ${plural(byFile.size, 'file')} deines Textes ${result.uses.length === 1 ? 'wird' : 'werden'} geändert, damit der Bericht weiterhin kompiliert.`, `${plural(result.uses.length, 'place')} in ${plural(byFile.size, 'file')} of your text ${result.uses.length === 1 ? 'changes' : 'change'}, so the report still compiles.`)}</p>${files}`;
}

/** Resolves {uses, checks, changed} to go ahead, or null. */
async function confirmDelete(plan, files, opts) {
  const shown = plan.groups.filter((g) => !g.follower);
  const issued = shown.filter((g) => g.issued);
  const hasOwn = plan.groups.some((g) => findUses(files, { ...g.info, removeOwn: true }).some((u) => u.check));
  const body = h(`<div class="uses-list">
    ${opts.file ? `<p><code>${esc(opts.file)}</code> ${L('gehört zu diesem Ergebnis; sie zu löschen löscht das ganze Ergebnis.', 'belongs to this result; deleting it deletes the whole result.')}</p>` : ''}
    <ul class="mgr-gone">${shown.map(goneLine).join('')}</ul>
    <div class="mgr-uses"></div>
    ${hasOwn ? `<label class="check"><input type="checkbox" class="mgr-keep"><span>${L('Gedruckte Zahlen in meinen eigenen Sätzen behalten, mit † markiert', 'Keep the printed numbers in my own sentences, marked †')}</span></label>` : ''}
    ${issued.length ? `<p class="hint">${L(issued.length === 1 ? 'Dieses Ergebnis war' : `${issued.length} davon waren`, issued.length === 1 ? 'This result was' : `${issued.length} of these were`)} ${L('Teil eines exportierten PDF oder ZIP. Im Lab-Ordner bleibt keine Kopie.', 'part of an exported PDF or ZIP. No copy stays in the lab folder.')}</p>` : ''}
    <p class="hint">${L('Wird aus dem Lab-Ordner gelöscht. Eine Kopie für «Rückgängig» bleibt ausserhalb bis zur nächsten Löschung, höchstens 14 Tage.', 'Deleted from the lab folder. One Undo copy stays outside it until your next deletion, for 14 days at most.')}</p>
  </div>`);
  let result = planText(plan, files, false);
  const usesEl = body.querySelector('.mgr-uses');
  usesEl.innerHTML = usesHtml(result);
  const keep = body.querySelector('.mgr-keep');
  if (keep) {
    keep.onchange = () => {
      result = planText(plan, files, keep.checked);
      usesEl.innerHTML = usesHtml(result);
    };
  }
  const name = shown.length === 1 ? `«${plainTex(shown[0].title)}»` : plural(shown.length, 'result');
  const ok = await modal({
    title: shown.length === 1 && !shown[0].whole ? L(`Aus ${name} löschen`, `Delete from ${name}`) : L(`${name} löschen`, `Delete ${name}`),
    body, wide: result.uses.length > 4,
    buttons: [{ label: L('Abbrechen', 'Cancel'), value: false }, { label: L('Endgültig löschen', 'Delete permanently'), value: true, cls: 'danger solid' }],
  });
  return ok === true ? result : null;
}

function checksEl(checks, onGo) {
  const el = h(`<div class="mgr-check"><b>${icon('alert')} ${L(`${plural(checks.length, 'sentence')} nochmals lesen`, `Read ${plural(checks.length, 'sentence')} again`)}</b>
    <div class="hint">${L('Ein Wert oder Verweis wurde aus diesen Sätzen entfernt.', 'A value or reference left these sentences.')}</div><ul></ul></div>`);
  const ul = el.querySelector('ul');
  for (const c of checks) {
    const li = h(`<li><button class="btn ghost sm"><code>${esc(c.file)}:${c.line}</code></button> <span class="hint">${esc(c.what)}</span><div class="mgr-line">${esc(c.text)}</div></li>`);
    li.querySelector('button').onclick = async () => {
      if (onGo) onGo();
      await ctx.openFile(c.file, { line: c.line });
    };
    ul.appendChild(li);
  }
  return el;
}

function showChecks(checks) {
  let closeIt = null;
  modal({
    title: L('Text prüfen', 'Check your text'),
    body: checksEl(checks, () => closeIt && closeIt(null)),
    wide: true,
    buttons: [{ label: L('Fertig', 'Done'), value: null, cls: 'primary' }],
    onOpen: (m, close) => {
      closeIt = close;
    },
  });
}

// ---------------------------------------------------------------- deleting
/**
 * Delete targets [{slug, item? | value? | citation?}] from the report: confirm, change the text, delete from the lab
 * folder, offer one Undo, compile. opts: file (the file-tree path that was deleted), onUndo, onChecks(checks) (default:
 * a small window). Resolves true when deleted.
 */
export async function deleteTargets(targets, opts = {}) {
  const plan = await api('POST', `${base()}/plan`, { targets });
  const sections = new Set(plan.groups.filter((g) => g.whole && g.info.section).map((g) => g.info.section));
  const files = await readTexts(sections);
  const res = await confirmDelete(plan, files, opts);
  if (!res) return false;
  const before = await writeTexts(res.changed);
  let r;
  try {
    r = await api('POST', `${base()}/delete`, { targets });
  } catch (e) {
    await putBack(before);
    throw e;
  }
  for (const s of r.whole) ctx.forget(`lab/${s}`);
  for (const s of r.sections) ctx.forget(s);
  for (const f of r.files) ctx.forget(f);
  await ctx.reloadFromDisk('lab/');
  await ctx.refreshFiles();
  const n = res.uses.length;
  const shown = plan.groups.filter((g) => !g.follower);
  const label = shown.length === 1 ? `«${plainTex(shown[0].title)}»` : plural(shown.length, 'result');
  toast(L(`${label} ${shown.every((g) => g.whole) ? 'gelöscht' : 'teilweise gelöscht'}${n ? `; ${plural(n, 'place')} im Text geändert` : ''}`, `${shown.every((g) => g.whole) ? 'Deleted' : 'Deleted from'} ${label}${n ? `; ${plural(n, 'place')} in the text changed` : ''}`), 'ok', 12000, {
    label: L('Rückgängig', 'Undo'),
    onClick: async () => {
      try {
        await api('POST', `${base()}/undo`, { undo: r.undo });
        await putBack(before);
        await ctx.reloadFromDisk('lab/');
        await ctx.refreshFiles();
        toast(L('Alles ist wieder da', 'Everything is back'), 'ok');
        if (opts.onUndo) await opts.onUndo();
        ctx.compile();
      } catch (e) {
        toast(e.message, 'error', 8000);
      }
    },
  });
  if (res.checks.length) (opts.onChecks || showChecks)(res.checks);
  ctx.compile();
  return true;
}

// ---------------------------------------------------------------- the window
function families(results) {
  const slugs = new Set(results.map((r) => r.slug));
  const variants = (s) => results.filter((v) => v.fork && v.fork.of === s);
  return results.filter((r) => !r.fork || !slugs.has(r.fork.of)).map((r) => ({ ...r, variants: variants(r.slug) }));
}

function countIn(texts, needle, skip) {
  let n = 0;
  for (const [f, t] of Object.entries(texts)) {
    if (f === skip) continue;
    for (let i = t.indexOf(needle); i >= 0; i = t.indexOf(needle, i + needle.length)) {
      if (!/[A-Za-z0-9_-]/.test(needle.endsWith('/') || needle.endsWith('}') ? '' : t[i + needle.length] || '') && !isCommented(t, i)) n++;
    }
  }
  return n;
}

function citeCount(texts, key) {
  let n = 0;
  for (const t of Object.values(texts)) {
    for (const m of t.matchAll(/\\[a-zA-Z]*[cC]ite[a-zA-Z]*\*?(?:\s*\[[^\]]*\]){0,2}\s*\{([^{}]*)\}/g)) {
      if (!isCommented(t, m.index) && m[1].split(',').some((k) => k.trim() === key)) n++;
    }
  }
  return n;
}

const uses = (texts, r) => {
  const own = `sections/${r.slug}.tex`;
  return countIn(texts, `lab/${r.slug}/`, own) + countIn(texts, `\\labval{${r.slug}}`, own) + countIn(texts, `sections/${r.slug}}`, own);
};
const familyUses = (texts, r) => uses(texts, r) + r.variants.reduce((n, v) => n + uses(texts, v), 0);
const pieceUses = (texts, slug, p) => countIn(texts, `lab/${slug}/${String(p.shown_file || p.file || '').replace(/\.[^./]+$/, '')}`);

function thumbOf(r) {
  for (const x of [...r.variants, r]) {
    const p = (x.pieces || []).find((q) => q.kind === 'figure' && q.preview && (!q.hidden || x.fork));
    if (p) return `lab/${x.slug}/${p.preview}`;
  }
  const any = (r.pieces || []).find((q) => q.kind === 'figure' && q.preview);
  return any ? `lab/${r.slug}/${any.preview}` : null;
}

const matches = (r, q) => {
  if (!q) return true;
  const hay = [r.title, r.module_name, ...r.variants.map((v) => v.title), ...r.pieces.map((p) => p.title),
    ...r.values.flatMap((v) => [v.key, v.label]), ...r.citations.flatMap((c) => [c.key, c.title])].join(' ').toLowerCase();
  return q.split(/\s+/).every((w) => hay.includes(w));
};

/** What the module reported at the last import or refresh (failed figures, missing citations): one quiet line; the list opens on
 *  demand when there is more than one. Results from older versions carry none. */
function notesHtml(r) {
  const n = Array.isArray(r.notes) ? r.notes : [];
  if (!n.length) return '';
  const line = (w) => `${esc(w.msg)}${w.where ? ` <span class="hint">(${esc(w.where)})</span>` : ''}`;
  const label = L(`Hinweis des Moduls beim letzten Aktualisieren`, `Module note from the last update`);
  if (n.length === 1) return `<div class="mgr-notes" role="note"><span class="pill warn">${esc(label)}</span> ${line(n[0])}</div>`;
  return `<details class="mgr-notes"><summary>${esc(label)} · ${n.length}</summary><ul>${n.map((w) => `<li>${line(w)}</li>`).join('')}</ul></details>`;
}

/** The import manager window. */
export async function openManager() {
  let data;
  let texts;
  const selected = new Map();    // JSON of a target -> target
  const opened = new Set();
  const groupsOpen = new Set();
  let checks = [];
  let closeModal = () => {};
  const body = h(`<div class="mgr">
    <div class="mgr-top">
      <input class="input mgr-q" type="search" placeholder="${esc(L('Diagramme, Werte, Literatur suchen', 'Search graphs, values, references'))}" aria-label="${esc(L('Suchen', 'Search'))}">
      <select class="input mgr-filter" aria-label="${esc(L('Anzeigen', 'Show'))}"><option value="all">${L('Alle', 'All')}</option><option value="unused">${L('Nicht im Text', 'Not in the text')}</option></select>
      <span class="hint mgr-total"></span>
      <label class="check mgr-dedupe" title="${esc(L('Sätze, die einem früheren Ergebnis gleichen, werden im PDF zu einem Verweis darauf. deine Dateien behalten den vollen Text.', 'Sentences identical to an earlier result become a reference to it in the PDF. Your files keep the full text.'))}"><input type="checkbox"><span>${L('Wiederholte Methoden kürzen', 'Shorten repeated methods')}</span></label>
    </div>
    <div class="mgr-checks"></div>
    <div class="mgr-list"></div>
    <div class="mgr-keptbox"></div>
  </div>`);
  const listEl = body.querySelector('.mgr-list');
  const q = body.querySelector('.mgr-q');
  const filter = body.querySelector('.mgr-filter');
  const dedupe = body.querySelector('.mgr-dedupe input');
  let delBtn = null;

  const updateBtn = () => {
    if (!delBtn) return;
    delBtn.disabled = !selected.size;
    delBtn.textContent = selected.size ? L(`Auswahl löschen (${selected.size})`, `Delete selected (${selected.size})`) : L('Auswahl löschen', 'Delete selected');
  };
  const tAttr = (t) => esc(JSON.stringify(t));
  const box = (t) => `<input type="checkbox" class="mgr-sel" data-t="${tAttr(t)}" ${selected.has(JSON.stringify(t)) ? 'checked' : ''} aria-label="${esc(L('Auswählen', 'Select'))}">`;
  const trash = (t, what) => `<button class="btn ghost icon sm mgr-del" data-t="${tAttr(t)}" title="${esc(L('Löschen: ', 'Delete '))}${esc(what)}" aria-label="${esc(L('Löschen: ', 'Delete '))}${esc(what)}">${icon('trash')}</button>`;
  const inText = (n) => (n ? `<span class="pill ok">${L('im Text', 'in text')}: ${n}</span>` : `<span class="pill warn">${L('nicht verwendet', 'not used')}</span>`);

  const subRow = (t, kind, name, extra, what) => `<div class="mgr-sub">${box(t)}<span class="mgr-kind">${esc(kind)}</span>
    <span class="mgr-name" title="${esc(name)}">${esc(name)}</span>${extra || ''}${trash(t, what)}</div>`;
  const group = (id, title, n, rows) => (n ? `<details class="mgr-group" data-g="${esc(id)}" ${groupsOpen.has(id) ? 'open' : ''}><summary>${esc(title)} · ${n}</summary>${rows}</details>` : '');

  const detail = (r) => {
    const pieces = r.pieces.filter((p) => !p.hidden || !r.fork);
    const pieceRows = pieces.map((p) => subRow({ slug: r.slug, item: p.id, kind: p.kind }, p.methods ? L('Methoden', 'Methods') : KIND[p.kind] || p.kind, plainTex(p.title) || p.id,
      p.hidden ? `<span class="hint">${L('nicht gezeigt', 'not shown')}</span>` : inText(pieceUses(texts, r.slug, p)), p.methods ? L('den Methodentext', 'the methods text') : ({ figure: L('diese Abbildung', 'this figure'), table: L('diese Tabelle', 'this table'), text: L('diesen Text', 'this text'), data: L('diese Daten', 'this data') }[p.kind] || p.kind))).join('');
    const variantRows = r.variants.map((v) => subRow({ slug: v.slug }, v.fork.mode === 'live' ? L('Variante', 'Variant') : L('Momentaufnahme', 'Snapshot'), plainTex(v.title), `${inText(uses(texts, v))}<span class="hint">${fmtSize(v.bytes)}</span>`, L('diese Variante', 'this variant'))).join('');
    const valueRows = r.values.map((v) => subRow({ slug: r.slug, value: v.key }, L('Wert', 'Value'), `${plainTex(v.label)}: ${plainTex(v.text)}`, inText(countIn(texts, `\\labval{${r.slug}}{${v.key}}`)), L('diesen Wert', 'this value'))).join('');
    const citeRows = r.citations.map((c) => subRow({ slug: r.slug, citation: c.key }, L('Quelle', 'Source'), plainTex(c.title) || c.key, inText(citeCount(texts, c.key)), L('diese Literaturangabe', 'this reference'))).join('');
    return `<div class="mgr-detail">
      ${group(`${r.slug}:p`, L('Teile', 'Pieces'), pieces.length, pieceRows)}
      ${group(`${r.slug}:f`, L('Varianten', 'Variants'), r.variants.length, variantRows)}
      ${group(`${r.slug}:v`, L('Werte', 'Values'), r.values.length, valueRows)}
      ${group(`${r.slug}:c`, L('Literatur', 'References'), r.citations.length, citeRows)}
    </div>`;
  };

  const render = () => {
    const all = families(data.results);
    const needle = q.value.trim().toLowerCase();
    const rows = all.filter((r) => matches(r, needle) && (filter.value !== 'unused' || !familyUses(texts, r)));
    body.querySelector('.mgr-total').textContent = `${plural(all.length, 'result')} · ${fmtSize(data.bytes)}`;
    dedupe.checked = data.dedupe;
    if (!all.length) listEl.innerHTML = `<div class="mgr-empty">${L('Noch nichts importiert.', 'Nothing imported yet.')}</div>`;
    else if (!rows.length) listEl.innerHTML = `<div class="mgr-empty">${L('Nichts passt.', 'Nothing matches.')}</div>`;
    else {
      listEl.innerHTML = rows.map((r) => {
        const thumb = thumbOf(r);
        const open = opened.has(r.slug);
        const bytes = r.bytes + r.variants.reduce((n, v) => n + v.bytes, 0);
        const sub = [r.module_name, r.variants.length ? plural(r.variants.length, 'variant') : '', r.issued ? L('exportiert', 'exported') : ''].filter(Boolean).join(' · ');
        return `<div class="mgr-row ${open ? 'open' : ''}" data-slug="${esc(r.slug)}">
          <div class="mgr-head">${box({ slug: r.slug })}
            <span class="mgr-thumb">${thumb ? `<img loading="lazy" alt="" src="${esc(fileUrl(ctx.projectId, thumb))}">` : icon('layers')}</span>
            <button class="mgr-title" aria-expanded="${open}"><span class="mgr-name">${esc(plainTex(r.title))}</span><span class="hint">${esc(sub)}</span></button>
            ${inText(familyUses(texts, r))}<span class="hint mgr-size">${fmtSize(bytes)}</span>
            ${trash({ slug: r.slug }, L('dieses Ergebnis', 'this result'))}
            <button class="btn ghost icon sm mgr-open" title="${open ? L('Details ausblenden', 'Hide details') : L('Details anzeigen', 'Show details')}" aria-label="${open ? L('Details ausblenden', 'Hide details') : L('Details anzeigen', 'Show details')}" aria-expanded="${open}">${icon('chevron')}</button>
          </div>${notesHtml(r)}${open ? detail(r) : ''}</div>`;
      }).join('');
    }
    const keptBox = body.querySelector('.mgr-keptbox');
    if (data.kept.length) {
      const wasOpen = keptBox.querySelector('details')?.open;
      keptBox.innerHTML = `<details class="mgr-group" ${wasOpen ? 'open' : ''}><summary>${L('Aufbewahrte Kopien entfernter Ergebnisse', 'Kept copies of removed results')} · ${data.kept.length}</summary>
        ${data.kept.map((k) => `<div class="mgr-sub"><span class="mgr-name" title="${esc(k.name)}">${esc(plainTex(k.title))}</span><span class="hint">${fmtSize(k.bytes)}</span>
        <button class="btn ghost icon sm mgr-delkept" data-name="${esc(k.name)}" title="${esc(L('Diese Kopie löschen', 'Delete this copy'))}" aria-label="${esc(L('Diese Kopie löschen', 'Delete this copy'))}">${icon('trash')}</button></div>`).join('')}</details>`;
    } else keptBox.innerHTML = '';
    const checksBox = body.querySelector('.mgr-checks');
    checksBox.replaceChildren(...(checks.length ? [checksEl(checks, () => closeModal(null))] : []));
    updateBtn();
  };

  const reload = async () => {
    [data, texts] = await Promise.all([api('GET', base()), readTexts()]);
    for (const [k, t] of [...selected]) if (!data.results.some((r) => r.slug === t.slug)) selected.delete(k);
    // sentences to read again stay listed across deletions, at their current line, until they are changed
    const seen = new Set();
    checks = checks.flatMap((c) => {
      const i = texts[c.file] == null ? -1 : texts[c.file].split('\n').findIndex((l) => l.trim().slice(0, 110) === c.text);
      const key = `${c.file}\n${c.text}`;
      if (i < 0 || seen.has(key)) return [];
      seen.add(key);
      return [{ ...c, line: i + 1 }];
    });
    render();
  };

  const remove = async (targets) => {
    try {
      const done = await deleteTargets(targets, {
        onChecks: (c) => {
          checks = [...checks, ...c];
        },
        onUndo: async () => {
          checks = [];
          if (body.isConnected) await reload();
        },
      });
      if (!done) return;
      selected.clear();
      await reload();
    } catch (e) {
      toast(e.message, 'error', 8000);
    }
  };

  body.addEventListener('change', (e) => {
    const c = e.target.closest('.mgr-sel');
    if (!c) return;
    const t = JSON.parse(c.dataset.t);
    const k = JSON.stringify(t);
    if (c.checked) selected.set(k, t);
    else selected.delete(k);
    updateBtn();
  });
  body.addEventListener('toggle', (e) => {
    const d = e.target;
    if (!d.dataset || !d.dataset.g) return;
    if (d.open) groupsOpen.add(d.dataset.g);
    else groupsOpen.delete(d.dataset.g);
  }, true);
  body.addEventListener('click', async (e) => {
    const del = e.target.closest('.mgr-del');
    if (del) {
      await remove([JSON.parse(del.dataset.t)]);
      return;
    }
    const kept = e.target.closest('.mgr-delkept');
    if (kept) {
      if (!(await confirmBox(L('Aufbewahrte Kopie löschen', 'Delete kept copy'), L('Diese Kopie eines entfernten Ergebnisses verlässt den Lab-Ordner endgültig. Das lässt sich nicht rückgängig machen.', 'This copy of a removed result leaves the lab folder for good. This cannot be undone.'), { okLabel: L('Löschen', 'Delete'), danger: true }))) return;
      try {
        await api('DELETE', `${base()}/kept/${encodeURIComponent(kept.dataset.name)}`);
        await reload();
      } catch (err) {
        toast(err.message, 'error', 8000);
      }
      return;
    }
    if (e.target.closest('.mgr-title, .mgr-open')) {
      const slug = e.target.closest('.mgr-row').dataset.slug;
      if (opened.has(slug)) opened.delete(slug);
      else opened.add(slug);
      render();
    }
  });
  q.oninput = render;
  filter.onchange = render;
  dedupe.onchange = async () => {
    const on = dedupe.checked;
    dedupe.disabled = true;
    try {
      await ctx.patchProject({ methodsDedupe: on });
      data.dedupe = on;
      toast(on ? L('Wiederholte Methoden werden gekürzt', 'Repeated methods are shortened') : L('Methoden werden vollständig gedruckt', 'Methods are printed in full'), 'ok');
      ctx.compile();
    } catch (err) {
      dedupe.checked = !on;
      toast(err.message, 'error', 8000);
    } finally {
      dedupe.disabled = false;
    }
  };

  await reload();
  await modal({
    title: L('Import-Manager', 'Import manager'),
    body,
    wide: true,
    buttons: [{ label: L('Schliessen', 'Close'), value: null }],
    onOpen: (m, close) => {
      closeModal = close;
      m.classList.add('lab-modal');
      delBtn = h(`<button class="btn danger mgr-delsel" disabled>${L('Auswahl löschen', 'Delete selected')}</button>`);
      delBtn.onclick = () => remove([...selected.values()]);
      m.querySelector('footer').prepend(delBtn);
      updateBtn();
    },
  });
}
