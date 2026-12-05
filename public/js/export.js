// Export page (overview → Export): the counterpart of "Import from Folio" in the report editor. Module → environment →
// its figures, tables, data sets, values and texts; tick what you need in as many environments as you like and download
// one ZIP with them, the original measurement files and every source (server/exporter.js). The pieces come from
// /api/folio/env, the same report bundle the import dialog shows.
import { api, esc, icon, toast, applyTheme, isDark } from './ui.js';
import { L, plural, lang, applyStatic, langSwitch } from './i18n.js';
import { plain } from './editor/mathview.mjs';
import { groupValues, groupName } from './editor/valueview.js';

const $ = (s) => document.querySelector(s);
const listEl = $('#exp-list');
const detailEl = $('#exp-detail');
const sumEl = $('#exp-sum');
const goBtn = $('#exp-go');
const langSel = $('#exp-lang');

applyStatic();
$('#lang-slot').replaceWith(langSwitch());
$('#exp-back').innerHTML = `${icon('arrow-left')}${esc(L('Übersicht', 'Overview'))}`;
$('#exp-intro').textContent = L(
  'Wähle Umgebungen und darin Abbildungen, Tabellen, Daten, Werte und Texte. Die ZIP-Datei enthält sie mit den Messdateien, allen Quellen und einer Inhaltsübersicht.',
  'Choose environments and in them figures, tables, data, values and texts. The ZIP holds them with the measurement files, every source and a table of contents.'
);
const themeIcon = () => ($('#theme-btn').innerHTML = icon(isDark() ? 'sun' : 'moon'));
$('#theme-btn').onclick = () => {
  applyTheme(isDark() ? 'light' : 'dark');
  themeIcon();
};
themeIcon();

// [kind, label (n: count for the summary line; without it the heading of a chip), icon]
const KINDS = [
  ['figure', (n) => (n === undefined ? L('Abbildungen', 'Figures') : plural(n, 'Abbildung', 'Abbildungen', 'figure', 'figures')), 'image'],
  ['table', (n) => (n === undefined ? L('Tabellen', 'Tables') : plural(n, 'Tabelle', 'Tabellen', 'table', 'tables')), 'table'],
  ['data', (n) => (n === undefined ? L('Daten', 'Data') : plural(n, 'Datensatz', 'Datensätze', 'data set', 'data sets')), 'data'],
  ['value', (n) => (n === undefined ? L('Werte', 'Values') : plural(n, 'Wert', 'Werte', 'value', 'values')), 'calc'],
  ['text', (n) => (n === undefined ? L('Texte', 'Texts') : plural(n, 'Text', 'Texte', 'text', 'texts')), 'edit'],
];
const KIND_ICON = Object.fromEntries(KINDS.map(([k, , i]) => [k, i]));

let folio = { project: null, modules: [] };
let outLang = lang();
let current = null;          // 'module/env' shown on the right
let filter = '';
const sel = new Map();       // 'module/env' -> { keys: Set | null (everything), raw: bool }
const cache = new Map();     // 'module/env|lang' -> pieces of server/folio.js, or a Promise while loading
const failed = new Map();    // 'module/env|lang' -> message
const openGroups = new Set();

langSel.value = outLang;
langSel.onchange = () => {
  outLang = langSel.value;
  renderList();
  renderDetail();
  for (const k of sel.keys()) load(k);
  summary();
};

const envOf = (k) => {
  const [m, e] = k.split('/');
  const mod = folio.modules.find((x) => x.id === m);
  return { mod, env: mod && mod.envs.find((x) => x.id === e), module: m, id: e };
};
const ck = (k) => `${k}|${outLang}`;
const loaded = (k) => {
  const d = cache.get(ck(k));
  return d && !(d instanceof Promise) ? d : null;
};
const exportable = (d) => (d ? d.pieces.filter((p) => KIND_ICON[p.kind]) : []);

/** The pieces of an environment (the module builds its report the first time; a few seconds). */
function load(k) {
  const key = ck(k);
  if (cache.has(key)) return Promise.resolve(cache.get(key));
  const { module, id } = envOf(k);
  const p = api('GET', `/api/folio/env?module=${encodeURIComponent(module)}&env=${encodeURIComponent(id)}&lang=${outLang}`)
    .then((d) => {
      cache.set(key, d);
      failed.delete(key);
      return d;
    })
    .catch((e) => {
      cache.delete(key);
      failed.set(key, e.message || String(e));
      return null;
    })
    .finally(() => {
      renderList();
      if (current === k) renderDetail();
      summary();
    });
  cache.set(key, p);
  return p;
}

/** 'all' | 'some' | 'none' for an environment. */
function state(k) {
  const s = sel.get(k);
  if (!s) return 'none';
  if (!s.keys) return 'all';
  const d = loaded(k);
  if (!s.keys.size) return s.raw ? 'some' : 'none';
  return d && exportable(d).every((p) => s.keys.has(p.key)) ? 'all' : 'some';
}

function setEnv(k, on) {
  if (on) sel.set(k, { keys: null, raw: sel.has(k) ? sel.get(k).raw : true });
  else sel.delete(k);
  if (on) load(k);
}

function togglePiece(k, key, on) {
  const d = loaded(k);
  if (!d) return;
  let s = sel.get(k);
  if (!s) {
    s = { keys: new Set(), raw: true };
    sel.set(k, s);
  }
  if (!s.keys) s.keys = new Set(exportable(d).map((p) => p.key));
  if (on) s.keys.add(key);
  else s.keys.delete(key);
  if (exportable(d).every((p) => s.keys.has(p.key))) s.keys = null;
  else if (!s.keys.size && !s.raw) sel.delete(k);
}
const isOn = (k, key) => {
  const s = sel.get(k);
  return !!s && (!s.keys || s.keys.has(key));
};

// ---------------------------------------------------------------- left: modules and environments
function envSub(e, k) {
  if (e.empty) return L('leer', 'empty');
  const bits = [];
  if (e.files) bits.push(`${e.files} ${plural(e.files, 'Messdatei', 'Messdateien', 'measurement file', 'measurement files')}`);
  if (e.title && !e.files) bits.push(e.title);
  const d = loaded(k);
  if (d) bits.push(`${exportable(d).length} ${plural(exportable(d).length, 'Teil', 'Teile', 'piece', 'pieces')}`);
  else if (cache.get(ck(k)) instanceof Promise) bits.push(L('lädt…', 'loading…'));
  if (failed.has(ck(k))) bits.push(L('Fehler', 'error'));
  return bits.join(' · ') || L('gespeicherter Stand', 'saved state');
}

function renderList() {
  const usable = (m) => m.envs.filter((e) => !e.empty);
  const allKeys = folio.modules.flatMap((m) => usable(m).map((e) => `${m.id}/${e.id}`));
  listEl.innerHTML = `${allKeys.length ? `<div class="exp-tools"><button class="btn xs" data-all>${esc(L('Alles auswählen', 'Select everything'))}</button><button class="btn xs ghost" data-none>${esc(L('Nichts', 'Nothing'))}</button></div>` : ''}
    <div class="imp-group">${esc(L('Folio-Module', 'Folio modules'))}${folio.project ? ` · ${esc(folio.project.name)}` : ''}</div>
    ${folio.modules.map((m) => {
      const keys = usable(m).map((e) => `${m.id}/${e.id}`);
      const n = keys.filter((k) => state(k) !== 'none').length;
      const dot = `<i class="imp-dot" style="background:${esc(m.color || 'var(--accent)')}"></i>`;
      const name = L(m.name, m.name_en || m.name);
      return `<div class="exp-mod"><input type="checkbox" data-mod="${esc(m.id)}" aria-label="${esc(L(`${name}: alle Umgebungen`, `${name}: all environments`))}" ${keys.length ? '' : 'disabled'} ${n && n === keys.length ? 'checked' : ''}>
        <div class="lab-item imp-mod open" style="cursor:default"><b>${dot}${esc(name)}</b><span>${keys.length ? L(`${keys.length} ${keys.length === 1 ? 'Umgebung' : 'Umgebungen'} mit Inhalt`, `${keys.length} environment${keys.length === 1 ? '' : 's'} with content`) : L('noch keine gespeicherte Arbeit', 'no saved work yet')}</span></div></div>
        ${m.envs.length ? `<div class="imp-envs">${m.envs.map((e) => {
          const k = `${m.id}/${e.id}`;
          const st = state(k);
          return `<div class="exp-env"><input type="checkbox" data-env="${esc(k)}" ${e.empty ? 'disabled' : ''} ${st !== 'none' ? 'checked' : ''} aria-label="${esc(L(`${e.name} exportieren`, `Export ${e.name}`))}">
            <button class="lab-item imp-env ${current === k ? 'on' : ''}" data-show="${esc(k)}" ${e.empty ? 'disabled' : ''}><b>${esc(e.name)}${st === 'some' ? `<span class="exp-tag">${esc(L('Auswahl', 'selection'))}</span>` : ''}${e.active ? ` <em class="hint">${esc(L('im Modul offen', 'open in module'))}</em>` : ''}</b><span>${esc(envSub(e, k))}</span></button></div>`;
        }).join('')}</div>` : ''}`;
    }).join('') || `<div class="hint">${esc(L('Keine Module, die Berichte schreiben können.', 'No modules that can write reports.'))}</div>`}`;
  listEl.querySelectorAll('[data-env]').forEach((el) => {
    el.indeterminate = state(el.dataset.env) === 'some';
    el.onchange = () => {
      setEnv(el.dataset.env, el.checked);
      if (el.checked && !current) current = el.dataset.env;
      update();
    };
  });
  listEl.querySelectorAll('[data-mod]').forEach((el) => {
    const m = folio.modules.find((x) => x.id === el.dataset.mod);
    const keys = usable(m).map((e) => `${m.id}/${e.id}`);
    const n = keys.filter((k) => state(k) !== 'none').length;
    el.indeterminate = n > 0 && (n < keys.length || keys.some((k) => state(k) === 'some'));
    el.onchange = () => {
      keys.forEach((k) => setEnv(k, el.checked));
      update();
    };
  });
  listEl.querySelectorAll('[data-show]').forEach((el) => (el.onclick = () => {
    current = el.dataset.show;
    filter = '';
    load(current);
    update();
  }));
  const all = listEl.querySelector('[data-all]');
  if (all) all.onclick = () => {
    allKeys.forEach((k) => setEnv(k, true));
    update();
  };
  const none = listEl.querySelector('[data-none]');
  if (none) none.onclick = () => {
    sel.clear();
    update();
  };
}

// ---------------------------------------------------------------- right: the pieces of one environment
const preview = (d, p) => (p.preview && /\.(png|jpe?g|gif|svg)$/i.test(p.preview) ? `/api/folio/file?stage=${encodeURIComponent(d.stage)}&path=${encodeURIComponent(p.preview)}` : null);

function detailText(p) {
  if (p.kind === 'data') return L(`${(p.columns || []).length} Spalten${p.rows ? ` · ${p.rows} Zeilen` : ''} · CSV`, `${(p.columns || []).length} columns${p.rows ? ` · ${p.rows} rows` : ''} · CSV`);
  if (p.kind === 'table') return L('LaTeX und CSV', 'LaTeX and CSV');
  if (p.kind === 'text') return p.methods ? L('Methodentext · LaTeX und Klartext', 'methods text · LaTeX and plain text') : L('LaTeX und Klartext', 'LaTeX and plain text');
  return '';
}

function renderDetail() {
  if (!current) {
    detailEl.innerHTML = `<div class="lab-empty">${icon('download')}<h3>${esc(L('Aus Folio exportieren', 'Export from Folio'))}</h3>
      <p>${folio.modules.some((m) => m.envs.some((e) => !e.empty))
        ? esc(L('Kreuze links Umgebungen an, um sie ganz zu exportieren, oder öffne eine, um einzelne Abbildungen, Tabellen, Daten, Werte und Texte zu wählen.', 'Tick environments on the left to export them whole, or open one to choose single figures, tables, data, values and texts.'))
        : esc(L('Noch kein Modul des aktiven Projekts hat gespeicherte Arbeit. Werte zuerst in einem Modul etwas aus.', 'No module of the active project has saved work yet. Evaluate something in a module first.'))}</p></div>`;
    return;
  }
  const k = current;
  const { mod, env } = envOf(k);
  if (!mod || !env) {
    current = null;
    return renderDetail();
  }
  const head = `<div class="imp-head"><div class="grow"><h3>${esc(env.name)}</h3><div class="hint">${esc(L(mod.name, mod.name_en || mod.name))}${loaded(k) && loaded(k).summary ? ` · ${esc(plain(loaded(k).summary).slice(0, 160))}` : ''}</div></div>
    <div class="lab-actions"><button class="btn sm" data-envall>${esc(L('Alles', 'All'))}</button><button class="btn sm ghost" data-envnone>${esc(L('Nichts', 'None'))}</button></div></div>`;
  const d = loaded(k);
  if (!d) {
    const err = failed.get(ck(k));
    detailEl.innerHTML = head + (err ? `<div class="hint">${esc(err)}</div><button class="btn sm" data-retry>${esc(L('Nochmals versuchen', 'Try again'))}</button>`
      : `<div class="hint">${icon('loader')} ${esc(L(`${mod.name} erstellt den Bericht von «${env.name}»… (beim ersten Mal einige Sekunden)`, `${mod.name_en || mod.name} is building the report of “${env.name}”… (a few seconds the first time)`))}</div>`);
    wireHead(k);
    const r = detailEl.querySelector('[data-retry]');
    if (r) r.onclick = () => {
      failed.delete(ck(k));
      load(k);
      renderDetail();
    };
    return;
  }
  const all = exportable(d);
  const kinds = KINDS.filter(([kd]) => all.some((p) => p.kind === kd));
  const shown = all.filter((p) => !filter || p.kind === filter);
  const figs = shown.filter((p) => p.kind === 'figure');
  const vals = shown.filter((p) => p.kind === 'value');
  const rows = shown.filter((p) => p.kind !== 'figure' && p.kind !== 'value');
  const s = sel.get(k);
  const rawOn = !!s && s.raw;
  const refs = d.references || [];
  detailEl.innerHTML = `${head}
    ${kinds.length > 1 ? `<div class="imp-kinds"><button class="chip ${filter ? '' : 'on'}" data-kind="">${esc(L('Alle', 'All'))} ${all.length}</button>${kinds.map(([kd, lb]) => `<button class="chip ${filter === kd ? 'on' : ''}" data-kind="${kd}">${esc(lb())} ${all.filter((p) => p.kind === kd).length}</button>`).join('')}</div>` : ''}
    ${figs.length ? `<div class="exp-sec">${esc(L('Abbildungen', 'Figures'))} <span class="hint">PDF + PNG</span></div><div class="imp-tiles">${figs.map((p) => {
      const url = preview(d, p);
      return `<button class="imp-tile ${isOn(k, p.key) ? 'on' : ''}" data-key="${esc(p.key)}" title="${esc(plain(p.title))}" aria-pressed="${isOn(k, p.key)}">
        ${url ? `<img loading="lazy" src="${esc(url)}" alt="">` : `<span class="imp-ic">${icon('image')}</span>`}
        <span class="cap">${esc(plain(p.title))}</span>${(p.cites || []).length ? `<span class="hint">${esc(L('zitiert', 'cites'))} ${p.cites.length}</span>` : ''}<i class="imp-check">${icon('check')}</i></button>`;
    }).join('')}</div>` : ''}
    ${rows.length ? `<div class="exp-sec">${esc(L('Tabellen, Daten und Texte', 'Tables, data and texts'))}</div><div class="imp-pieces">${rows.map((p) => `<label class="imp-piece ${isOn(k, p.key) ? 'on' : ''}" data-row="${esc(p.key)}">
        <span class="imp-pick"><input type="checkbox" ${isOn(k, p.key) ? 'checked' : ''}></span><span class="imp-ic">${icon(KIND_ICON[p.kind])}</span>
        <span class="imp-title"><b>${esc(plain(p.title))}</b><span>${esc(detailText(p))}</span></span></label>`).join('')}</div>` : ''}
    ${vals.length ? `<div class="exp-sec">${esc(L('Werte', 'Values'))} <span class="hint">${esc(L('mit Gleichung, Einheit und Quelle', 'with equation, unit and source'))}</span></div>${groupValues(vals).map(([g, gv], i, groups) => {
      const on = gv.filter((p) => isOn(k, p.key)).length;
      const grid = `<div class="imp-valgrid">${gv.map((p) => `<button class="lab-val imp-val ${isOn(k, p.key) ? 'on' : ''}" data-key="${esc(p.key)}" aria-pressed="${isOn(k, p.key)}"><span>${esc(plain(p.title))}</span><b>${esc(p.text || plain(p.latex))}</b></button>`).join('')}</div>`;
      if (groups.length === 1) return grid;
      return `<details class="exp-group" data-vg="${esc(g)}" ${openGroups.has(g) || (!openGroups.size && i === 0) ? 'open' : ''}><summary><input type="checkbox" data-group="${esc(g)}" ${on === gv.length ? 'checked' : ''} ${on && on < gv.length ? 'data-some' : ''} aria-label="${esc(groupName(g))}">${esc(groupName(g))} <i>${on}/${gv.length}</i></summary>${grid}</details>`;
    }).join('')}` : ''}
    ${!shown.length ? `<div class="hint">${esc(L('Diese Umgebung enthält nichts zum Exportieren.', 'This environment has nothing to export.'))}</div>` : ''}
    <div class="exp-sec">${esc(L('Messdaten', 'Measurements'))}</div>
    <label class="exp-raw ${rawOn ? 'on' : ''}"><input type="checkbox" data-raw ${rawOn ? 'checked' : ''} ${s ? '' : 'disabled'}><span>${esc(env.files
      ? L(`Die ${env.files} Originaldateien der Messung beilegen (unverändert, mit SHA-256-Prüfsumme)`, `Include the ${env.files} original measurement files (unchanged, with SHA-256 checksum)`)
      : L('Originaldateien der Messung beilegen, soweit die Umgebung welche gespeichert hat', 'Include the original measurement files, as far as the environment stored any'))}</span></label>
    <details class="exp-what"><summary>${esc(L('Kommt immer mit', 'Always included'))}: ${refs.length} ${esc(plural(refs.length, 'Quelle', 'Quellen', 'source', 'sources'))} · ${esc(L('Inhaltsübersicht', 'contents list'))} · bundle.json</summary>
      <ul><li>${esc(L('Alle Quellen der Auswertung als BibTeX, auch die des Methodentexts, und einmal gesammelt für den ganzen Export mit Angabe, wo sie verwendet werden.', 'Every source of the analysis as BibTeX, also those of the methods text, and once for the whole export with where each is used.'))}</li>
        <li>${esc(L('Eine Inhaltsübersicht je Umgebung mit Bildunterschriften, Werten, Spalten der Datensätze und Prüfsummen der Messdateien.', 'A contents list per environment with captions, values, the columns of the data sets and the checksums of the measurement files.'))}</li>
        <li>${esc(L('bundle.json: Beschriftungen, Labels, Anfrage und Version des Moduls, damit das Ergebnis nachvollziehbar bleibt; manifest.json listet jede Datei mit SHA-256.', 'bundle.json: captions, labels, the module\'s request and version, so the result can be traced; manifest.json lists every file with SHA-256.'))}</li></ul>
      ${refs.length ? `<ol class="imp-refs">${refs.map((r) => `<li><code>${esc(r.key)}</code> ${esc(plain(r.title))}</li>`).join('')}</ol>` : ''}</details>`;
  wireHead(k);
  detailEl.querySelectorAll('[data-kind]').forEach((el) => (el.onclick = () => {
    filter = el.dataset.kind;
    renderDetail();
  }));
  detailEl.querySelectorAll('.imp-tile, .imp-val').forEach((el) => (el.onclick = () => {
    togglePiece(k, el.dataset.key, !isOn(k, el.dataset.key));
    update(true);
  }));
  detailEl.querySelectorAll('[data-row] input').forEach((el) => (el.onchange = () => {
    togglePiece(k, el.closest('[data-row]').dataset.row, el.checked);
    update(true);
  }));
  detailEl.querySelectorAll('[data-group]').forEach((el) => {
    el.indeterminate = el.hasAttribute('data-some');
    el.onclick = (e) => e.stopPropagation();          // the tick does not fold the group
    el.onchange = () => {
      const g = el.dataset.group;
      vals.filter((p) => (p.group || '') === g).forEach((p) => togglePiece(k, p.key, el.checked));
      update(true);
    };
  });
  detailEl.querySelectorAll('[data-vg]').forEach((x) => (x.ontoggle = () => {
    if (x.open) openGroups.add(x.dataset.vg);
    else openGroups.delete(x.dataset.vg);
  }));
  const raw = detailEl.querySelector('[data-raw]');
  if (raw) raw.onchange = () => {
    const cur = sel.get(k);
    if (cur) cur.raw = raw.checked;
    update(true);
  };
}

function wireHead(k) {
  const a = detailEl.querySelector('[data-envall]');
  if (a) a.onclick = () => {
    setEnv(k, true);
    update(true);
  };
  const n = detailEl.querySelector('[data-envnone]');
  if (n) n.onclick = () => {
    setEnv(k, false);
    update(true);
  };
}

// ---------------------------------------------------------------- footer: what goes into the ZIP
function summary() {
  const envs = [...sel.keys()].filter((k) => state(k) !== 'none');
  const count = Object.fromEntries(KINDS.map(([kd]) => [kd, 0]));
  let pending = 0;
  let raw = 0;
  for (const k of envs) {
    const s = sel.get(k);
    const d = loaded(k);
    if (s.raw) raw += (envOf(k).env || {}).files || 0;
    if (!d) {
      pending++;
      continue;
    }
    for (const p of exportable(d)) if (!s.keys || s.keys.has(p.key)) count[p.kind]++;
  }
  if (!envs.length) {
    sumEl.innerHTML = `<span class="muted">${esc(L('Noch nichts ausgewählt.', 'Nothing chosen yet.'))}</span>`;
  } else {
    const bits = KINDS.filter(([kd]) => count[kd]).map(([kd, lb]) => `${count[kd]} ${lb(count[kd])}`);
    if (raw) bits.push(`${raw} ${plural(raw, 'Messdatei', 'Messdateien', 'measurement file', 'measurement files')}`);
    bits.push(L('alle Quellen', 'all sources'));
    sumEl.innerHTML = `<b>${envs.length} ${esc(plural(envs.length, 'Umgebung', 'Umgebungen', 'environment', 'environments'))}</b> · ${esc(bits.join(' · '))}${pending ? ` <span class="muted">· ${icon('loader')} ${esc(L(`${pending} lädt noch`, `${pending} still loading`))}</span>` : ''}`;
  }
  goBtn.disabled = !envs.length || busy;
  goBtn.innerHTML = busy ? `${icon('loader')}${esc(L('ZIP wird erstellt…', 'Building the ZIP…'))}` : `${icon('download')}${esc(L('ZIP herunterladen', 'Download ZIP'))}`;
}

function update(keepScroll = false) {
  const top = detailEl.scrollTop;
  renderList();
  renderDetail();
  if (keepScroll) detailEl.scrollTop = top;
  summary();
}

let busy = false;
goBtn.onclick = async () => {
  const envs = [...sel.entries()].filter(([k]) => state(k) !== 'none').map(([k, s]) => {
    const { module, id } = envOf(k);
    return { module, env: id, keys: s.keys ? [...s.keys] : null, raw: !!s.raw };
  });
  if (!envs.length) return;
  busy = true;
  summary();
  try {
    const r = await fetch('/api/export/zip', {
      method: 'POST',
      headers: { 'X-Folio': '1', 'X-Folio-Lang': lang(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ lang: outLang, envs }),
    });
    if (!r.ok) {
      const e = await r.json().catch(() => ({}));
      throw new Error(e.error || r.statusText);
    }
    const blob = await r.blob();
    const cd = r.headers.get('Content-Disposition') || '';
    const m = /filename\*=UTF-8''([^;]+)/i.exec(cd);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = m ? decodeURIComponent(m[1]) : 'FolioLab-Export.zip';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    toast(L(`Export heruntergeladen (${(blob.size / 1048576).toFixed(1)} MB)`, `Export downloaded (${(blob.size / 1048576).toFixed(1)} MB)`));
  } catch (e) {
    toast(L('Export fehlgeschlagen: ', 'Export failed: ') + e.message, 'error', 9000);
  } finally {
    busy = false;
    summary();
  }
};

async function start() {
  listEl.innerHTML = `<div class="hint">${icon('loader')} ${esc(L('Lädt…', 'Loading…'))}</div>`;
  try {
    folio = await api('GET', '/api/folio/modules');
  } catch (e) {
    listEl.innerHTML = '';
    detailEl.innerHTML = `<div class="hint">${esc(e.message)}</div>`;
    return;
  }
  const want = new URLSearchParams(location.search).get('module');
  if (want) {
    const m = folio.modules.find((x) => x.id === want);
    const e = m && (m.envs.find((x) => x.active && !x.empty) || m.envs.find((x) => !x.empty));
    if (e) {
      current = `${m.id}/${e.id}`;
      load(current);
    }
  }
  update();
}
start();
