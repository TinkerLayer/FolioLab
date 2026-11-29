// "+ Reference": bring another dataset onto a graph. One window for every module and for the report's graph window:
// a file, a dataset from Datenaufbereitung, data of another module, or a curve of this module. The server reads and
// checks everything (sdk/python/laboverlay.py); this window only asks what to plot against what.

const WORDS = {
  de: {
    title: 'Referenz überlagern', file: 'Datei', dataset: 'Datensatz', module: 'Anderes Modul', own: 'Dieses Modul',
    pickFile: 'CSV, TXT, TSV, DAT oder Excel wählen', drop: 'oder hierher ziehen', loading: 'Lädt …', noData: 'Im Projekt gibt es noch keine Datensätze. Sie entstehen in der Datenaufbereitung.',
    noModule: 'Noch kein Modul hat Daten in diesem Projekt.', noPieces: 'Diese Umgebung hat keine Datentabellen.', noOwn: 'Dieses Modul hat hier keine weiteren Kurven.',
    which: 'Quelle', env: 'Umgebung', table: 'Tabelle', sheet: 'Blatt', x: 'x-Spalte', y: 'y-Spalte(n)', unit: 'Einheit', axis: 'Achse', name: 'Name', more: 'Quelle und Darstellung',
    source: 'Quelle für den Bericht', sourceHint: 'Wird zitiert, wenn die Referenz in den Bericht kommt, z. B. Autor, Jahr, Titel', line: 'Linie', cancel: 'Abbrechen', add: 'Überlagern', addN: '{n} Kurven überlagern',
    convert: 'wird von {a} in {b} umgerechnet', noConvert: '{a} lässt sich nicht in die Achseneinheit {b} umrechnen', full: 'Eine Grafik trägt höchstens 8 Referenzen.', follow: 'Bleibt mit dem Datensatz verbunden und folgt seiner neuesten Version.',
    solid: 'Durchgezogen', dash: 'Gestrichelt', dashdot: 'Strichpunkt', dot: 'Gepunktet', rows: '{n} Zeilen', left: 'links', right: 'rechts',
  },
  en: {
    title: 'Superimpose a reference', file: 'File', dataset: 'Dataset', module: 'Other module', own: 'This module',
    pickFile: 'Choose a CSV, TXT, TSV, DAT or Excel file', drop: 'or drop it here', loading: 'Loading…', noData: 'This project has no datasets yet. They are made in Datenaufbereitung.',
    noModule: 'No module has data in this project yet.', noPieces: 'This environment has no data tables.', noOwn: 'This module has no other curves here.',
    which: 'Source', env: 'Environment', table: 'Table', sheet: 'Sheet', x: 'x column', y: 'y column(s)', unit: 'Unit', axis: 'Axis', name: 'Name', more: 'Source and appearance',
    source: 'Source for the report', sourceHint: 'Cited when the reference goes into a report, e.g. author, year, title', line: 'Line', cancel: 'Cancel', add: 'Superimpose', addN: 'Superimpose {n} curves',
    convert: 'converted from {a} to {b}', noConvert: '{a} cannot be converted to the axis unit {b}', full: 'A graph holds at most 8 references.', follow: 'Stays linked to the dataset and follows its newest version.',
    solid: 'Solid', dash: 'Dashed', dashdot: 'Dash-dot', dot: 'Dotted', rows: '{n} rows', left: 'left', right: 'right',
  },
};
const COLORS = ['#D55E00', '#009E73', '#CC79A7', '#E69F00', '#56B4E9', '#7B3294', '#000000', '#A6761D'];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const CSS = `
:host { all: initial; }
* { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
[hidden] { display: none !important; }
dialog { --bg:#fff; --fg:#111827; --mut:#6b7280; --bd:#e5e7eb; --acc:#2563eb; --soft:#f3f4f6; width:min(560px,calc(100vw - 32px)); max-height:calc(100vh - 32px); padding:0; border:0; border-radius:12px; background:var(--bg); color:var(--fg); box-shadow:0 20px 60px rgba(0,0,0,.3); font-size:13.5px; overflow:auto; }
@media (prefers-color-scheme: dark) { dialog { --bg:#1f2430; --fg:#e5e7eb; --mut:#9ca3af; --bd:#374151; --acc:#60a5fa; --soft:#2a3040; } }
dialog::backdrop { background:rgba(15,23,42,.45); }
.hd { padding:15px 18px 8px; font-size:16px; font-weight:650; }
.bd { padding:4px 18px 12px; display:grid; gap:11px; }
.tabs { display:flex; border:1px solid var(--bd); border-radius:7px; overflow:hidden; }
.tabs button { flex:1; padding:6px 4px; border:0; border-radius:0; background:transparent; color:var(--mut); font-weight:500; }
.tabs button + button { border-left:1px solid var(--bd); }
.tabs button[aria-pressed=true] { background:var(--acc); color:#fff; font-weight:600; }
.drop { display:grid; place-items:center; gap:2px; padding:18px; border:1.5px dashed var(--bd); border-radius:8px; color:var(--mut); cursor:pointer; text-align:center; }
.drop.over, .drop:hover { border-color:var(--acc); color:var(--fg); }
.drop b { color:var(--fg); font-weight:600; }
label.f { display:grid; gap:3px; font-size:12px; font-weight:600; color:var(--mut); min-width:0; }
input[type=text], select { width:100%; padding:6px 8px; border:1px solid var(--bd); border-radius:6px; background:var(--bg); color:var(--fg); font-size:13px; }
.row { display:grid; grid-template-columns:1fr 110px; gap:8px; }
.row3 { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
.ys { max-height:150px; overflow:auto; border:1px solid var(--bd); border-radius:6px; padding:3px 0; }
.ys label { display:grid; grid-template-columns:auto 12px 1fr 92px; gap:6px; align-items:center; padding:2px 8px; font-size:13px; color:var(--fg); font-weight:400; }
.ys input[type=text] { padding:2px 5px; font-size:12px; }
.ys i { width:12px; height:3px; border-radius:2px; }
.hint { font-size:12px; color:var(--mut); }
.warn { font-size:12.5px; color:#b91c1c; }
details summary { cursor:pointer; font-size:12px; font-weight:600; color:var(--mut); }
details > div { display:grid; gap:8px; margin-top:7px; }
.msg { font-size:13px; padding:7px 9px; border-radius:6px; background:var(--soft); }
.msg.err { background:#fde8e8; color:#9b1c1c; }
.ft { display:flex; justify-content:flex-end; gap:8px; padding:11px 18px 15px; border-top:1px solid var(--bd); }
button { padding:6px 13px; border:1px solid var(--bd); border-radius:7px; background:var(--soft); color:var(--fg); font-size:13px; font-weight:600; cursor:pointer; }
button.pri { background:var(--acc); border-color:var(--acc); color:#fff; }
button:disabled { opacity:.55; cursor:default; }
@media (max-width:520px) { .row, .row3 { grid-template-columns:1fr; } }`;

/** "Kraft $F$ [N]" -> {name, unit} */
function split(label, plain) {
  const s = plain(label || '');
  const m = /^(.*?)\s*\[([^\]]+)\]$/.exec(s);
  return m ? { name: m[1], unit: m[2] } : { name: s, unit: '' };
}
const randomId = () => `r${Math.random().toString(36).slice(2, 10)}`;
/** The file as base64, for any size the browser can hold. */
function asBase64(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(',')[1] || '');
    r.onerror = () => reject(r.error || new Error('read'));
    r.readAsDataURL(file);
  });
}

/** one: pick a single y column (a measured series for a tool, not a curve on a graph); title, addText: its wording;
 *  guess: {x, y} regular expressions for the columns to preselect. */
export function openOverlayAdd({ module, lang, used = [], axes = [], api, own = [], onAdd, one = false, title = '', addText = '', guess = null }) {
  const W = { ...WORDS[lang === 'en' ? 'en' : 'de'], ...(title ? { title } : {}), ...(addText ? { add: addText } : {}) };
  const t = (k, v) => (v ? W[k].replace(/\{(\w+)\}/g, (m, n) => (v[n] !== undefined ? v[n] : m)) : W[k]);
  const url = (what) => `/api/modules/${encodeURIComponent(module)}/overlay/${what}`;
  const host = document.createElement('div');
  host.id = 'folio-lab-overlay-add';
  const sr = host.attachShadow({ mode: 'open' });
  const shown = axes.map((a, i) => ({ a, i })).filter(({ a }) => a);
  const twin = shown.length > 1;
  sr.innerHTML = `<style>${CSS}</style><dialog aria-labelledby="ov-t"><form method="dialog">
    <div class="hd" id="ov-t">${esc(t('title'))}</div>
    <div class="bd">
      <div class="tabs" role="group" aria-label="${esc(t('which'))}">
        <button type="button" data-tab="file">${esc(t('file'))}</button><button type="button" data-tab="dataset">${esc(t('dataset'))}</button><button type="button" data-tab="module">${esc(t('module'))}</button>${own.length ? `<button type="button" data-tab="own">${esc(t('own'))}</button>` : ''}
      </div>
      <div data-src></div>
      <div class="msg" data-msg role="alert" hidden></div>
      <div data-cols hidden style="display:grid;gap:10px"></div>
    </div>
    <div class="ft"><button type="button" data-cancel>${esc(t('cancel'))}</button><button type="submit" class="pri" data-go disabled>${esc(t('add'))}</button></div>
  </form></dialog>`;
  document.body.appendChild(host);
  const dlg = sr.querySelector('dialog');
  const $ = (s) => sr.querySelector(s);
  const src = $('[data-src]'), box = $('[data-cols]'), go = $('[data-go]');
  let data = null, tab = '', run = 0, busy = false;
  const close = () => {
    run++;
    dlg.close();
    host.remove();
  };
  dlg.addEventListener('cancel', (e) => {
    e.preventDefault();
    close();
  });
  $('[data-cancel]').onclick = close;
  const msg = (text, err) => {
    const m = $('[data-msg]');
    m.hidden = !text;
    m.className = `msg${err ? ' err' : ''}`;
    m.textContent = text || '';
  };
  const room = () => Math.max(0, 8 - used.length);

  // ---- columns: what is plotted against what
  function pickDefaults() {
    const cols = data.columns;
    const a = (shown[0] && shown[0].a) || {};
    const byUnit = (u) => (u ? cols.findIndex((c) => c.unit === u) : -1);
    const named = (re) => (re ? cols.findIndex((c) => re.test(`${c.name} ${c.unit}`)) : -1);
    let xi = named(guess && guess.x);
    if (xi < 0) xi = byUnit(a.xunit);
    if (xi < 0) xi = 0;
    let yi = guess && guess.y ? cols.findIndex((c, i) => i !== xi && guess.y.test(`${c.name} ${c.unit}`)) : -1;
    if (yi < 0) yi = cols.findIndex((c, i) => i !== xi && c.unit && c.unit === a.yunit);
    if (yi < 0) yi = cols.findIndex((c, i) => i !== xi);
    return { x: cols[xi].key, y: new Set(yi >= 0 ? [cols[yi].key] : []) };
  }
  let pick = { x: '', y: new Set(), ax: shown.length ? shown[0].i : 0, units: {} };
  const unitOf = (key) => {
    const c = data.columns.find((k) => k.key === key);
    return pick.units[key] ?? (c ? c.unit : '');
  };
  const colorFor = (n) => {
    const taken = new Set(used.map((c) => String(c.color).toLowerCase()));
    const free = COLORS.filter((c) => !taken.has(c.toLowerCase()));
    return (free.length ? free : COLORS)[n % (free.length || COLORS.length)];
  };
  function showCols() {
    if (!data || !data.columns.length) {
      box.hidden = true;
      go.disabled = true;
      return;
    }
    const d = pickDefaults();
    pick = { x: d.x, y: d.y, ax: pick.ax, units: {} };
    const cols = data.columns;
    const opts = cols.map((c) => `<option value="${esc(c.key)}">${esc(c.name)}${c.unit ? ` [${esc(c.unit)}]` : ''}</option>`).join('');
    box.innerHTML = `
      ${data.sheets && data.sheets.length > 1 ? `<label class="f">${esc(t('sheet'))}<select data-sheet>${data.sheets.map((s) => `<option ${s === data.sheet ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select></label>` : ''}
      <div class="row"><label class="f">${esc(t('x'))}<select data-x>${opts}</select></label><label class="f">${esc(t('unit'))}<input type="text" data-xu maxlength="40"></label></div>
      <div class="f" style="display:grid;gap:3px;font-size:12px;font-weight:600;color:var(--mut)">${esc(t('y'))}<div class="ys">${cols.map((c) => `<label><input type="checkbox" data-y="${esc(c.key)}"><i></i><span>${esc(c.name)}</span><input type="text" data-yu="${esc(c.key)}" maxlength="40" value="${esc(c.unit)}" placeholder="${esc(t('unit'))}" aria-label="${esc(t('unit'))}: ${esc(c.name)}"></label>`).join('')}</div></div>
      ${twin ? `<label class="f">${esc(t('axis'))}<select data-ax>${shown.map(({ a, i }) => `<option value="${i}" ${i === pick.ax ? 'selected' : ''}>${esc(a.ylabel || `${i + 1}`)}</option>`).join('')}</select></label>` : ''}
      <label class="f" data-namerow>${esc(t('name'))}<input type="text" data-name maxlength="120" value="${esc(data.name || '')}"></label>
      <div class="hint" data-unitmsg></div>
      ${data.link && !one ? `<div class="hint">${esc(t('follow'))}</div>` : ''}
      ${one ? '' : `<details><summary>${esc(t('more'))}</summary><div>
        <label class="f">${esc(t('source'))}<input type="text" data-cite maxlength="400" placeholder="${esc(t('sourceHint'))}" value="${esc(data.cite || '')}"></label>
        <label class="f">${esc(t('line'))}<select data-ls><option value="--">${esc(t('dash'))}</option><option value="-.">${esc(t('dashdot'))}</option><option value=":">${esc(t('dot'))}</option><option value="-">${esc(t('solid'))}</option></select></label>
      </div></details>`}`;
    box.hidden = false;
    box.style.display = 'grid';
    $('[data-x]').value = pick.x;
    $('[data-xu]').value = unitOf(pick.x);
    sr.querySelectorAll('[data-y]').forEach((el) => (el.checked = pick.y.has(el.dataset.y)));
    $('[data-x]').onchange = (e) => {
      pick.x = e.target.value;
      $('[data-xu]').value = unitOf(pick.x);
      paintY();
    };
    $('[data-xu]').oninput = (e) => {
      pick.units[pick.x] = e.target.value.trim();
      checkUnits();
    };
    sr.querySelectorAll('[data-y]').forEach((el) => (el.onchange = () => {
      if (one && el.checked) {
        pick.y = new Set();
        sr.querySelectorAll('[data-y]').forEach((o) => (o.checked = o === el));
      }
      if (el.checked) pick.y.add(el.dataset.y);
      else pick.y.delete(el.dataset.y);
      paintY();
    }));
    sr.querySelectorAll('[data-yu]').forEach((el) => (el.oninput = () => {
      pick.units[el.dataset.yu] = el.value.trim();
      checkUnits();
    }));
    if ($('[data-ax]')) $('[data-ax]').onchange = (e) => {
      pick.ax = +e.target.value;
      checkUnits();
    };
    if ($('[data-sheet]')) $('[data-sheet]').onchange = (e) => data.reload(e.target.value);
    paintY();
  }
  function paintY() {
    let n = 0;
    sr.querySelectorAll('.ys label').forEach((row) => {
      const key = row.querySelector('[data-y]').dataset.y, on = pick.y.has(key);
      row.querySelector('i').style.background = on ? colorFor(n++) : 'transparent';
    });
    $('[data-namerow]').hidden = pick.y.size > 1;
    checkUnits();
  }
  let unitRun = 0;
  async function checkUnits() {
    const me = ++unitRun;
    const a = axes[pick.ax] || {};
    const pairs = [[unitOf(pick.x), a.xunit || ''], ...[...pick.y].map((k) => [unitOf(k), a.yunit || ''])];
    const out = [];
    let bad = false;
    for (const [from, to] of pairs) {
      if (!from || !to || from === to) continue;
      let ok = false;
      try {
        ok = (await api('POST', url('factor'), { from, to })).ok;
      } catch { /* treated as impossible */ }
      if (me !== unitRun) return;
      if (ok) out.push(t('convert', { a: from, b: to }));
      else {
        bad = true;
        out.push(t('noConvert', { a: from, b: to }));
      }
    }
    const el = $('[data-unitmsg]');
    if (!el) return;
    el.textContent = [...new Set(out)].join(' · ');
    el.className = bad ? 'warn' : 'hint';
    const n = pick.y.size;
    go.textContent = n > 1 ? t('addN', { n }) : t('add');
    go.disabled = bad || !n || busy || n > room() || [...pick.y].every((k) => k === pick.x);
    if (n > room()) {
      el.textContent = t('full');
      el.className = 'warn';
    }
  }

  // ---- where the data comes from
  async function parseFile(file, sheet) {
    const me = ++run;
    msg(t('loading'));
    box.hidden = true;
    go.disabled = true;
    try {
      const j = await api('POST', url('parse'), { name: file.name, base64: await asBase64(file), sheet });
      if (me !== run) return;
      data = { ...j, source: file.name, reload: (s) => parseFile(file, s) };
      msg('');
      showCols();
    } catch (e) {
      if (me === run) msg(e.message || String(e), true);
    }
  }
  const SOURCE = {
    file() {
      src.innerHTML = `<label class="drop" tabindex="0"><input type="file" hidden accept=".csv,.txt,.tsv,.dat,.asc,.xlsx,.xlsm"><b>${esc(t('pickFile'))}</b><span>${esc(t('drop'))}</span></label>`;
      const drop = src.querySelector('.drop'), input = src.querySelector('input');
      input.onchange = () => input.files[0] && parseFile(input.files[0]);
      drop.onkeydown = (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          input.click();
        }
      };
      for (const n of ['dragenter', 'dragover']) {
        drop.addEventListener(n, (e) => {
          e.preventDefault();
          drop.classList.add('over');
        });
      }
      drop.addEventListener('dragleave', () => drop.classList.remove('over'));
      drop.addEventListener('drop', (e) => {
        e.preventDefault();
        drop.classList.remove('over');
        if (e.dataTransfer.files[0]) parseFile(e.dataTransfer.files[0]);
      });
    },
    async dataset() {
      const me = run;
      src.innerHTML = `<div class="hint">${esc(t('loading'))}</div>`;
      const j = await api('POST', url('datasets'), {});
      if (me !== run) return;
      const list = j.datasets || [];
      if (!list.length) {
        src.innerHTML = `<div class="hint">${esc(t('noData'))}</div>`;
        return;
      }
      src.innerHTML = `<label class="f">${esc(t('dataset'))}<select data-d>${list.map((d) => `<option value="${esc(d.id)}">${esc(d.title || d.id)} · ${esc(t('rows', { n: d.rows ?? '?' }))}</option>`).join('')}</select></label>`;
      const sel = src.querySelector('select');
      const load = async () => {
        const mine = ++run;
        msg(t('loading'));
        box.hidden = true;
        try {
          const d = await api('POST', url('dataset'), { id: sel.value });
          if (mine !== run) return;
          data = { name: d.name, columns: d.columns, source: d.name, link: { kind: 'dataset', id: d.id } };
          msg('');
          showCols();
        } catch (e) {
          if (mine === run) msg(e.message || String(e), true);
        }
      };
      sel.onchange = load;
      load();
    },
    async module() {
      const me = run;
      src.innerHTML = `<div class="hint">${esc(t('loading'))}</div>`;
      const j = await api('GET', '/api/folio/modules');
      if (me !== run) return;
      const mods = (j.modules || []).filter((m) => (m.envs || []).length);
      if (!mods.length) {
        src.innerHTML = `<div class="hint">${esc(t('noModule'))}</div>`;
        return;
      }
      const nameOf = (m) => (lang === 'en' ? m.name_en || m.name : m.name);
      src.innerHTML = `<div class="row3"><label class="f">${esc(t('module'))}<select data-m>${mods.map((m) => `<option value="${esc(m.id)}">${esc(nameOf(m))}</option>`).join('')}</select></label><label class="f">${esc(t('env'))}<select data-e></select></label></div><label class="f" style="margin-top:8px">${esc(t('table'))}<select data-p></select></label>`;
      const mSel = src.querySelector('[data-m]'), eSel = src.querySelector('[data-e]'), pSel = src.querySelector('[data-p]');
      let pieces = [], stage = '';
      const fill = () => {
        const m = mods.find((x) => x.id === mSel.value);
        eSel.innerHTML = m.envs.map((e) => `<option value="${esc(e.id)}" ${e.active ? 'selected' : ''}>${esc(e.name || e.id)}</option>`).join('');
      };
      const loadPiece = async () => {
        const mine = ++run, piece = pieces.find((p) => p.id === pSel.value);
        if (!piece) return;
        msg(t('loading'));
        box.hidden = true;
        try {
          const r = await fetch(`/api/folio/file?stage=${encodeURIComponent(stage)}&path=${encodeURIComponent(`data/${piece.id}.csv`)}`);
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          const text = await r.text();
          const parsed = await api('POST', url('parse'), { name: `${piece.title || piece.id}.csv`, text, sep: ',', decimal: '.' });
          const { plain } = await import('/js/editor/mathview.mjs');
          const heads = text.split(/\r?\n/, 1)[0].split(',').map((s) => s.trim().replace(/^"|"$/g, ''));
          for (const c of parsed.columns) {
            const raw = heads[+c.key.slice(1)];
            const lab = piece.labels && piece.labels[raw];
            if (lab) Object.assign(c, split(lab, plain));
          }
          if (mine !== run) return;
          const modName = nameOf(mods.find((x) => x.id === mSel.value));
          data = { ...parsed, name: plain(piece.title || piece.id), source: `${modName}: ${plain(piece.title || piece.id)}` };
          msg('');
          showCols();
        } catch (e) {
          if (mine === run) msg(e.message || String(e), true);
        }
      };
      const loadEnv = async () => {
        const mine = ++run;
        pSel.innerHTML = '';
        box.hidden = true;
        msg(t('loading'));
        try {
          const e = await api('GET', `/api/folio/env?module=${encodeURIComponent(mSel.value)}&env=${encodeURIComponent(eSel.value)}&lang=${lang}`);
          if (mine !== run) return;
          stage = e.stage || '';
          pieces = (e.pieces || []).filter((p) => p.kind === 'data');
          if (!pieces.length) {
            msg(t('noPieces'));
            return;
          }
          msg('');
          const { plain } = await import('/js/editor/mathview.mjs');
          pSel.innerHTML = pieces.map((p) => `<option value="${esc(p.id)}">${esc(plain(p.title || p.id))}</option>`).join('');
          loadPiece();
        } catch (err) {
          if (mine === run) msg(err.message || String(err), true);
        }
      };
      mSel.onchange = () => {
        fill();
        loadEnv();
      };
      eSel.onchange = loadEnv;
      pSel.onchange = loadPiece;
      fill();
      loadEnv();
    },
    own() {
      if (!own.length) {
        src.innerHTML = `<div class="hint">${esc(t('noOwn'))}</div>`;
        return;
      }
      src.innerHTML = `<label class="f">${esc(t('which'))}<select>${own.map((o, i) => `<option value="${i}">${esc(o.name)}</option>`).join('')}</select></label>`;
      const sel = src.querySelector('select');
      const load = () => {
        const o = own[+sel.value];
        data = {
          name: o.name, source: o.name, cite: o.cite || '',
          columns: [{ key: 'x', name: 'x', unit: o.xunit || '', values: o.x }, { key: 'y', name: 'y', unit: o.yunit || '', values: o.y }],
        };
        if (Number.isInteger(o.ax)) pick.ax = o.ax;
        msg('');
        showCols();
      };
      sel.onchange = load;
      load();
    },
  };
  async function openTab(name) {
    run++;
    tab = name;
    data = null;
    box.hidden = true;
    go.disabled = true;
    msg('');
    sr.querySelectorAll('[data-tab]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.tab === tab)));
    try {
      await SOURCE[name]();
    } catch (e) {
      msg(e.message || String(e), true);
    }
  }
  sr.querySelectorAll('[data-tab]').forEach((b) => (b.onclick = () => openTab(b.dataset.tab)));

  $('form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!data || busy) return;
    const xc = data.columns.find((c) => c.key === pick.x);
    const ys = data.columns.filter((c) => pick.y.has(c.key) && c.key !== pick.x);
    if (!xc || !ys.length) return;
    const typed = ($('[data-name]') && $('[data-name]').value.trim()) || data.name || '';
    const cite = ($('[data-cite]') && $('[data-cite]').value.trim()) || '';
    const ls = ($('[data-ls]') && $('[data-ls]').value) || '--';
    const curves = ys.map((c, n) => ({
      id: randomId(), name: ys.length > 1 ? `${data.name ? `${data.name}: ` : ''}${c.name}` : typed, on: true, color: colorFor(n), ls, lw: 1.4, ax: pick.ax,
      x: xc.values, y: c.values, xunit: unitOf(xc.key), yunit: unitOf(c.key), source: data.source || '', ...(cite ? { cite } : {}),
      ...(data.link ? { link: { ...data.link, x: xc.key, y: c.key } } : {}),
    }));
    busy = true;
    go.disabled = true;
    msg(t('loading'));
    try {
      await onAdd(curves);
      close();
    } catch (err) {
      busy = false;
      go.disabled = false;
      msg(err.message || String(err), true);
    }
  });
  dlg.showModal();
  openTab('file');
}
