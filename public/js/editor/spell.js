// Spell check of the LaTeX editor. Off by default (a per-browser switch in Settings). The text is checked by the hub on
// this computer (POST /api/projects/:id/spell/check, a worker thread with nspell and the dictionary packages); the
// answer is a list of unknown words, shown as quiet Monaco markers. A quick fix (Ctrl+. or the light bulb) offers
// suggestions, "Add to dictionary" (project word list, stored in the project) and "Ignore in this file".
//
//   initSpell({ monaco, editor, projectId, getProject, setSpell, patchProject, activePath })   once, after the editor exists
//   settingsBlock(status, { path }) -> { el, apply() }   the Settings dialog part (switch, language, own words)
//   loadStatus()                    -> what the hub says (packages, language, word list)
import { api, toast, h, esc, store } from '../ui.js';
import { L } from '../i18n.js';

const OWNER = 'folio-spell';
const SOURCE = 'Folio spell';
const DEBOUNCE_MS = 1100;

let ctx = null;
let enabled = false;
let configVersion = 0; // bumped when the word list or the language changes: every model is checked again
const states = new Map(); // model uri -> { timer, busy, again, lastText, cfg, issues: Map(range key -> word) }
const suggestions = new Map(); // word -> [suggestions] (cleared when the language changes)
const told = new Set(); // messages shown once

const base = () => `/api/projects/${ctx.projectId}`;
const langName = (c) => ({ de: L('Deutsch', 'German'), en: L('Englisch', 'English') }[c] || c);
const sourceName = (s) => ({ babel: 'babel', polyglossia: 'polyglossia', documentclass: L('Dokumentklasse', 'document class'), text: L('Text', 'text'), default: L('Standard', 'default') }[s] || s);
const once = (key, msg, kind = 'info') => {
  if (told.has(key)) return;
  told.add(key);
  toast(msg, kind, 9000);
};
const keyOf = (a, b, c) => `${a}:${b}:${c}`;
const stateOf = (model) => {
  const k = model.uri.toString();
  if (!states.has(k)) states.set(k, { timer: null, busy: false, again: false, lastText: null, cfg: -1, issues: new Map() });
  return states.get(k);
};
const pathOf = (model) => model.uri.path.replace(/^\//, '');
const isLatex = (model) => model && !model.isDisposed() && model.getLanguageId() === 'latex';

function clearMarkers(model) {
  if (model && !model.isDisposed()) ctx.monaco.editor.setModelMarkers(model, OWNER, []);
  const s = model && states.get(model.uri.toString());
  if (s) {
    s.issues = new Map();
    s.lastText = null;
  }
}

function problem(e) {
  const code = e.body && e.body.code;
  if (code === 'spell-missing') {
    const list = (e.body.missing || []).join(', ');
    once('missing:' + list, L(`Rechtschreibprüfung nicht verfügbar: es fehlt ${list}. Führe „npm install“ im Folio-Ordner aus und starte Folio neu.`, `Spell check unavailable: ${list} is missing. Run “npm install” in the Folio folder and restart Folio.`), 'error');
  } else if (code === 'spell-too-large') once('large', L('Diese Datei ist zu gross für die Rechtschreibprüfung.', 'This file is too large for the spell check.'));
  else if (code === 'spell-timeout') once('timeout', L('Die Rechtschreibprüfung hat zu lange gebraucht und wurde neu gestartet.', 'The spell check took too long and was restarted.'));
  // busy or stopped: the next edit tries again
}

async function run(model) {
  if (!enabled || !isLatex(model)) return;
  const s = stateOf(model);
  const text = model.getValue();
  if (s.lastText === text && s.cfg === configVersion) return; // nothing changed since the last answer
  if (s.busy) {
    s.again = true;
    return;
  }
  s.busy = true;
  const version = model.getVersionId();
  const cfg = configVersion;
  try {
    const r = await api('POST', `${base()}/spell/check`, { text, path: pathOf(model) });
    if (!enabled || model.isDisposed()) return;
    if (!r.supported) {
      clearMarkers(model);
      once('lang:' + r.lang, L(`Rechtschreibprüfung: die Sprache „${r.lang}“ wird nicht unterstützt (nur Deutsch und Englisch). Stelle sie in den Einstellungen ein.`, `Spell check: the language “${r.lang}” is not supported (German and English only). Choose one in Settings.`));
      return;
    }
    if (model.getVersionId() !== version || cfg !== configVersion) {
      s.again = true; // typed meanwhile: these offsets are stale
      return;
    }
    const m = ctx.monaco;
    const markers = r.issues.map((i) => {
      const a = model.getPositionAt(i.from);
      const b = model.getPositionAt(i.to);
      return {
        severity: m.MarkerSeverity.Info,
        source: SOURCE,
        message: L(`„${i.word}“ ist vielleicht falsch geschrieben`, `“${i.word}” may be misspelled`),
        startLineNumber: a.lineNumber,
        startColumn: a.column,
        endLineNumber: b.lineNumber,
        endColumn: b.column,
      };
    });
    m.editor.setModelMarkers(model, OWNER, markers);
    s.issues = new Map(markers.map((mk, k) => [keyOf(mk.startLineNumber, mk.startColumn, mk.endColumn), r.issues[k].word]));
    s.lastText = text;
    s.cfg = cfg;
    if (r.truncated) once('truncated', L('Rechtschreibprüfung: nur ein Teil der Wörter wurde geprüft (sehr langer Text).', 'Spell check: only part of the words were checked (very long text).'));
  } catch (e) {
    problem(e);
  } finally {
    s.busy = false;
    if (s.again) {
      s.again = false;
      schedule(model, 50);
    }
  }
}

function schedule(model, ms = DEBOUNCE_MS) {
  if (!enabled || !isLatex(model) || model !== ctx.editor.getModel()) return;
  const s = stateOf(model);
  clearTimeout(s.timer);
  s.timer = setTimeout(() => run(model), ms);
}

export function setEnabled(on) {
  enabled = !!on;
  store('spell', enabled);
  if (enabled) schedule(ctx.editor.getModel(), 200);
  else for (const m of ctx.monaco.editor.getModels()) clearMarkers(m);
}
export const isEnabled = () => enabled;

/** The word list or the language changed: check the visible model again, the others when they are opened. */
export function recheckAll() {
  configVersion++;
  suggestions.clear();
  if (enabled) schedule(ctx.editor.getModel(), 100);
}

async function suggestFor(word) {
  if (suggestions.has(word)) return suggestions.get(word);
  try {
    const r = await api('POST', `${base()}/spell/suggest`, { words: [word] });
    const list = (r.suggestions && r.suggestions[word]) || [];
    if (!r.truncated) suggestions.set(word, list);
    return list;
  } catch (e) {
    problem(e);
    return [];
  }
}

async function addWord(word) {
  try {
    const r = await api('POST', `${base()}/spell/words`, { add: [word] });
    ctx.setSpell(r.spell);
    toast(L(`„${word}“ zum Wörterbuch dieses Projekts hinzugefügt`, `Added “${word}” to this project's dictionary`));
    recheckAll();
  } catch (e) {
    toast(e.message, 'error');
  }
}
async function ignoreWord(word, path) {
  try {
    const r = await api('POST', `${base()}/spell/words`, { ignore: { path, add: [word] } });
    ctx.setSpell(r.spell);
    toast(L(`„${word}“ wird in ${path} ignoriert`, `Ignoring “${word}” in ${path}`));
    recheckAll();
  } catch (e) {
    toast(e.message, 'error');
  }
}

export function initSpell(c) {
  ctx = c;
  const { monaco, editor } = c;
  enabled = store('spell') === true;
  monaco.editor.registerCommand('folio.spell.add', (_acc, word) => addWord(word));
  monaco.editor.registerCommand('folio.spell.ignore', (_acc, word, path) => ignoreWord(word, path));

  monaco.editor.onDidCreateModel((model) => {
    model.onDidChangeContent(() => schedule(model));
  });
  for (const m of monaco.editor.getModels()) m.onDidChangeContent(() => schedule(m));
  editor.onDidChangeModel(() => schedule(editor.getModel(), 150));

  monaco.languages.registerCodeActionProvider('latex', {
    provideCodeActions: async (model, range, context) => {
      const none = { actions: [], dispose() {} };
      if (!enabled) return none;
      const s = states.get(model.uri.toString());
      if (!s) return none;
      const hits = monaco.editor
        .getModelMarkers({ owner: OWNER, resource: model.uri })
        .filter((mk) => monaco.Range.areIntersectingOrTouching(range, new monaco.Range(mk.startLineNumber, mk.startColumn, mk.endLineNumber, mk.endColumn)))
        .slice(0, 2);
      const actions = [];
      for (const mk of hits) {
        const word = s.issues.get(keyOf(mk.startLineNumber, mk.startColumn, mk.endColumn));
        if (!word) continue;
        const r = new monaco.Range(mk.startLineNumber, mk.startColumn, mk.endLineNumber, mk.endColumn);
        // suggestions cost a request (German is slow): only when the menu is opened, not for the light bulb alone
        const list = suggestions.has(word) || context.trigger === 1 ? await suggestFor(word) : [];
        list.forEach((sug, k) =>
          actions.push({
            title: sug,
            kind: 'quickfix',
            diagnostics: [mk],
            isPreferred: k === 0,
            edit: { edits: [{ resource: model.uri, versionId: model.getVersionId(), textEdit: { range: r, text: sug } }] },
          }),
        );
        actions.push({
          title: L(`„${word}“ zum Wörterbuch hinzufügen`, `Add “${word}” to dictionary`),
          kind: 'quickfix',
          diagnostics: [mk],
          command: { id: 'folio.spell.add', title: '', arguments: [word] },
        });
        actions.push({
          title: L(`„${word}“ in dieser Datei ignorieren`, `Ignore “${word}” in this file`),
          kind: 'quickfix',
          diagnostics: [mk],
          command: { id: 'folio.spell.ignore', title: '', arguments: [word, pathOf(model)] },
        });
      }
      return { actions, dispose() {} };
    },
  });
  if (enabled) schedule(editor.getModel(), 300);
}

export const loadStatus = () => api('GET', `${base()}/spell`);

/** The part of the Settings dialog. status comes from loadStatus (null when the hub could not say). apply() saves. */
export function settingsBlock(status, { path } = {}) {
  const st = status || { available: { de: { ok: false, missing: [] }, en: { ok: false, missing: [] } }, lang: 'auto', effective: { lang: 'en', supported: true }, words: [], ignore: {} };
  const eff = st.effective || { lang: 'en', supported: true };
  const miss = [...new Set(Object.values(st.available).flatMap((a) => a.missing))];
  const need = (st.available[eff.lang] && st.available[eff.lang].missing) || [];
  const unavailable = !status || need.length > 0;
  const hint = !status
    ? L('Die Rechtschreibprüfung konnte nicht abgefragt werden.', 'The spell check could not be queried.')
    : need.length
      ? L(`Nicht verfügbar: es fehlt ${need.join(', ')}. Führe „npm install“ im Folio-Ordner aus und starte Folio neu.`, `Not available: ${need.join(', ')} is missing. Run “npm install” in the Folio folder and restart Folio.`)
      : L('Unbekannte Wörter werden dezent markiert. Der Text bleibt auf diesem Computer. Korrekturen mit Strg+.', 'Unknown words are marked quietly. The text stays on this computer. Fix with Ctrl+.') +
        (miss.length ? ' ' + L(`(Für die andere Sprache fehlt ${miss.join(', ')}.)`, `(For the other language ${miss.join(', ')} is missing.)`) : '');
  const ignoreHere = path && st.ignore && st.ignore[path] ? st.ignore[path] : [];
  const det = st.detected || eff;       // what automatic would pick; with a manual choice set, eff is that choice
  const autoLabel = `${L('Automatisch (aus dem Dokument)', 'Automatic (from the document)')}: ${langName(det.lang)}${det.supported ? ` · ${sourceName(det.source)}` : L(' · nicht unterstützt', ' · not supported')}`;
  const el = h(`<div class="spell-set" style="margin:6px 0 4px">
    <label class="check"><input type="checkbox" id="sp-on" ${enabled && !unavailable ? 'checked' : ''} ${unavailable ? 'disabled' : ''}><span>${esc(L('Rechtschreibprüfung', 'Spell check'))}
      <div class="hint">${esc(hint)}</div></span></label>
    <details style="margin:0 0 8px 24px"><summary class="hint" style="cursor:pointer">${esc(L('Sprache und eigene Wörter', 'Language and own words'))}</summary>
      <label class="field" style="margin-top:8px"><span>${esc(L('Sprache der Prüfung (dieses Projekt)', 'Spell check language (this project)'))}</span><select class="input" id="sp-lang">
        <option value="auto" ${st.lang === 'auto' ? 'selected' : ''}>${esc(autoLabel)}</option>
        <option value="de" ${st.lang === 'de' ? 'selected' : ''}>${esc(L('Deutsch', 'German'))}</option>
        <option value="en" ${st.lang === 'en' ? 'selected' : ''}>${esc(L('Englisch', 'English'))}</option></select></label>
      <label class="field"><span>${esc(L('Eigene Wörter dieses Projekts (eines pro Zeile)', 'Own words of this project (one per line)'))}</span>
        <textarea class="input" id="sp-words" rows="4" spellcheck="false">${esc((st.words || []).join('\n'))}</textarea></label>
      ${path ? `<label class="field"><span>${esc(L(`Ignorierte Wörter in ${path} (eines pro Zeile)`, `Ignored words in ${path} (one per line)`))}</span>
        <textarea class="input" id="sp-ignore" rows="3" spellcheck="false">${esc(ignoreHere.join('\n'))}</textarea></label>` : ''}
    </details></div>`);
  const lines = (id) => (el.querySelector(id) ? el.querySelector(id).value.split(/\r?\n/).map((x) => x.trim()).filter(Boolean) : null);
  return {
    el,
    async apply() {
      let changed = false;
      const on = el.querySelector('#sp-on').checked;
      if (!unavailable && on !== enabled) {
        setEnabled(on);
      } else if (unavailable && enabled) setEnabled(false);
      try {
        const lang = el.querySelector('#sp-lang').value;
        if (status && lang !== st.lang) {
          await ctx.patchProject({ spell: { lang } });
          changed = true;
        }
        const words = lines('#sp-words');
        const ignore = lines('#sp-ignore');
        const body = {};
        if (words && words.join('\n') !== (st.words || []).join('\n')) body.set = words;
        if (ignore && path && ignore.join('\n') !== ignoreHere.join('\n')) body.ignore = { path, set: ignore };
        if (status && (body.set || body.ignore)) {
          const r = await api('POST', `${base()}/spell/words`, body);
          ctx.setSpell(r.spell);
          changed = true;
        }
      } catch (e) {
        toast(e.message, 'error');
      }
      if (changed) recheckAll();
    },
  };
}
