// The graph window of a module page: every figure the module would send to a report, each opened in the report editor's
// customise window. It runs in a frame over the module page (see Lab.openFigures in /lab/sdk.js), which holds the
// measurement; the choices are kept per measurement and go with the figures when they are sent to a report.
import { api, esc, icon, toast } from './ui.js';
import { L } from './i18n.js';
import { openCustomise } from './editor/customise.js';
import { plain } from './editor/mathview.mjs';

const root = document.getElementById('studio');
const ctx = window.parent !== window ? window.parent.__labStudio : null;

let scope = ctx && ctx.scope;
let bundle = null;
let key = '';
let thumbs = {};         // figure id -> PNG (base64) as customised

const figures = () => (bundle ? (bundle.items || []).filter((i) => i.kind === 'figure' && bundle.files && bundle.files[i.preview]) : []);
const url = () => `/api/modules/${encodeURIComponent(ctx.module)}`;
const draw = (item, style, opt, svg = true) => api('POST', `${url()}/figure`, { source: bundle.source, item, style, svg }, opt);
const image = (id) => `data:image/png;base64,${thumbs[id] || bundle.files[(figures().find((f) => f.id === id) || {}).preview]}`;
/** Customised beyond its reference curves (those have their own switch and stay on Reset). */
const styled = (style) => !!style && Object.keys(style).some((k) => k !== 'overlays');

function head() {
  const scopes = (ctx.opts.scopes || []);
  return `<header class="st-head"><h1>${esc(L('Grafiken anpassen', 'Customise graphs'))}</h1>
    ${scopes.length > 1 ? `<select class="input sm" data-scope aria-label="${esc(L('Was angezeigt wird', 'What is shown'))}">${scopes.map((s) => `<option value="${esc(s.id)}" ${s.id === scope ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}</select>` : ''}
    <span class="grow"></span>
    <button class="btn" data-report>${esc(L('Zum Bericht …', 'To the report…'))}</button>
    <button class="btn primary" data-done>${esc(L('Fertig', 'Done'))}</button></header>`;
}

function paint() {
  const saved = ctx.read(key);
  const list = figures();
  const grid = list.length
    ? `<div class="st-grid">${list.map((f) => `<article class="st-card" data-id="${esc(f.id)}">
        <button class="st-pic" data-edit title="${esc(L('Anpassen', 'Customise'))}"><img alt="${esc(plain(f.caption).slice(0, 120))}" src="${image(f.id)}"></button>
        <div class="st-foot"><div class="st-name">${esc(plain(f.title || f.caption).slice(0, 110))}${styled(saved[f.id]) ? `<span class="st-tag">${esc(L('angepasst', 'customised'))}</span>` : ''}${saved[f.id] && saved[f.id].overlays ? `<span class="st-tag">${esc(L('mit Referenz', 'with reference'))}</span>` : ''}</div>
          <button class="btn sm" data-edit>${esc(L('Anpassen', 'Customise'))}</button>
          <button class="btn sm ghost" data-file="pdf">PDF</button><button class="btn sm ghost" data-file="png">PNG</button><button class="btn sm ghost" data-file="svg">SVG</button>
          ${styled(saved[f.id]) ? `<button class="btn sm ghost" data-reset>${esc(L('Zurücksetzen', 'Reset'))}</button>` : ''}</div></article>`).join('')}</div>`
    : `<div class="st-msg">${esc(L('Diese Auswahl hat noch keine Grafiken.', 'This selection has no graphs yet.'))}</div>`;
  root.innerHTML = head() + grid;
  wire();
}

function wire() {
  root.querySelector('[data-done]').onclick = () => ctx.close();
  root.querySelector('[data-report]').onclick = () => ctx.toReport();
  const sc = root.querySelector('[data-scope]');
  if (sc) sc.onchange = () => {
    scope = sc.value;
    load();
  };
  root.querySelectorAll('.st-card').forEach((card) => {
    const id = card.dataset.id;
    card.querySelectorAll('[data-edit]').forEach((b) => (b.onclick = () => edit(id)));
    card.querySelectorAll('[data-file]').forEach((b) => (b.onclick = () => saveFile(id, b.dataset.file, b)));
    const reset = card.querySelector('[data-reset]');
    if (reset) reset.onclick = async () => {
      const { overlays } = ctx.read(key)[id] || {};
      store(id, overlays ? { overlays } : null);
      delete thumbs[id];
      if (overlays) thumbs[id] = (await draw(id, { overlays }, undefined, false)).png;
      paint();
    };
  });
}

function store(id, style) {
  const all = { ...ctx.read(key) };
  if (style && Object.keys(style).length) all[id] = style;
  else delete all[id];
  ctx.write(key, all);
}

async function edit(id) {
  const saved = await openCustomise({
    item: id,
    itemKind: 'figure',
    slug: bundle.slug,
    local: {
      man: { ...bundle, module: ctx.module },
      style: ctx.read(key)[id] || {},
      image,
      preview: (item, style, opt) => draw(item, style, opt),
      save: async (item, style) => {
        store(item, style);
        if (Object.keys(style).length) thumbs[item] = (await draw(item, style, undefined, false)).png;
        else delete thumbs[item];
      },
    },
  }).catch((e) => {
    toast(e.message, 'error', 8000);
    return null;
  });
  if (saved) paint();
}

async function saveFile(id, kind, btn) {
  const f = figures().find((x) => x.id === id);
  const style = ctx.read(key)[id];
  btn.disabled = true;
  try {
    let blob;
    if (kind === 'svg') {
      const r = await draw(id, style || {});
      if (!r.svg) throw new Error(L('Diese Grafik gibt es nicht als SVG.', 'This graph is not available as SVG.'));
      blob = new Blob([r.svg], { type: 'image/svg+xml' });
    } else {
      const b = style ? await api('POST', `${url()}/restyle`, { source: bundle.source, styles: { [id]: style } }) : bundle;
      const it = (b.items || []).find((x) => x.kind === 'figure' && x.id === id) || f;
      const data = b.files[kind === 'pdf' ? it.file : it.preview];
      if (!data) throw new Error(L('Diese Grafik gibt es nicht in diesem Format.', 'This graph is not available in this format.'));
      blob = new Blob([Uint8Array.from(atob(data), (c) => c.charCodeAt(0))], { type: kind === 'pdf' ? 'application/pdf' : 'image/png' });
    }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${bundle.slug || ctx.module}-${id}.${kind}`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  } catch (e) {
    toast(e.message, 'error', 8000);
  } finally {
    btn.disabled = false;
  }
}

async function load() {
  root.innerHTML = `${head()}<div class="st-msg">${icon('loader')} ${esc(L('Grafiken werden vorbereitet…', 'Preparing the graphs…'))}</div>`;
  root.querySelector('[data-done]').onclick = () => ctx.close();
  root.querySelector('[data-report]').onclick = () => ctx.toReport();
  try {
    const lang = ctx.lang();
    const include = Object.fromEntries((ctx.opts.include || []).map((c) => [c.id, true]));
    bundle = await ctx.opts.build({ scope, lang, include, title: ctx.title(scope, lang) });
    if (!bundle || bundle.error) throw new Error((bundle && bundle.error) || L('Das Modul hat nichts geliefert', 'The module returned nothing'));
    if (!bundle.source || !bundle.source.request) throw new Error(L('Dieses Ergebnis lässt sich nicht neu zeichnen.', 'This result cannot be redrawn.'));
    key = ctx.key(scope, bundle);
    thumbs = {};
    if (ctx.ready) await ctx.ready();                  // the figures' reference curves
    const saved = ctx.read(key);
    await Promise.all(figures().filter((f) => saved[f.id]).map(async (f) => {
      thumbs[f.id] = (await draw(f.id, saved[f.id], undefined, false)).png;
    }));
    paint();
    if (ctx.item && figures().some((f) => f.id === ctx.item)) {   // opened from one plot of the module: back there afterwards
      const only = ctx.item;
      ctx.item = '';
      await edit(only);
      ctx.close();
    }
  } catch (e) {
    root.innerHTML = `${head()}<div class="st-msg">${esc(e.message || String(e))}</div>`;
    root.querySelector('[data-done]').onclick = () => ctx.close();
    root.querySelector('[data-report]').onclick = () => ctx.toReport();
  }
}

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !document.querySelector('.modal-backdrop')) ctx && ctx.close();
});
if (ctx) load();
else root.innerHTML = `<div class="st-msg">${esc(L('Dieses Fenster öffnet sich aus einem Modul.', 'This window opens from a module.'))}</div>`;
