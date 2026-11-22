// Language of the hub pages (dashboard, editor, suite selector). One switch, the same key and format as the analysis
// modules: localStorage "folio.lang" holds "de" or "en" (JSON string; a plain string is read too). German is the default.
//
//   L('Deutsch', 'English')     text in the active language
//   applyStatic()               fills [data-de], [data-de-title], [data-de-placeholder], [data-de-label] of the markup
//                               (the markup itself is English; German replaces it) and sets <html lang>
//   langSwitch()                a small "DE | EN" button; switching saves the key and reloads the page
const KEY = 'folio.lang';

export function lang() {
  try {
    const v = localStorage.getItem(KEY);
    if (!v) return 'de';
    let p = v;
    try {
      p = JSON.parse(v);
    } catch {
      /* plain string */
    }
    return p === 'en' ? 'en' : 'de';
  } catch {
    return 'de';
  }
}

export const L = (de, en) => (lang() === 'en' ? en : de);

/** Pick by count: plural(n, 'Datei', 'Dateien', 'file', 'files'). */
export const plural = (n, de1, deN, en1, enN) => (lang() === 'en' ? (n === 1 ? en1 : enN) : n === 1 ? de1 : deN);

/** BCP 47 tag for Date/Number formatting. */
export const locale = () => (lang() === 'en' ? 'en-GB' : 'de-CH');

export function setLang(l) {
  try {
    localStorage.setItem(KEY, JSON.stringify(l === 'en' ? 'en' : 'de'));
  } catch {
    /* storage unavailable */
  }
}

/** German texts of static markup. The English text stays in the element; in German it is replaced. */
export function applyStatic(root = document) {
  document.documentElement.lang = lang();
  if (lang() === 'en') return;
  root.querySelectorAll('[data-de]').forEach((el) => {
    el.textContent = el.dataset.de;
  });
  for (const attr of ['title', 'placeholder', 'label']) {
    root.querySelectorAll(`[data-de-${attr}]`).forEach((el) => {
      el.setAttribute(attr === 'label' ? 'aria-label' : attr, el.dataset['de' + attr[0].toUpperCase() + attr.slice(1)]);
    });
  }
}

/** The language switch. beforeSwitch (optional, may be async) runs first, e.g. to save open work. */
export function langSwitch({ beforeSwitch } = {}) {
  const b = document.createElement('button');
  b.className = 'btn ghost sm lang-switch';
  b.type = 'button';
  const other = lang() === 'en' ? 'de' : 'en';
  b.textContent = other.toUpperCase();
  b.title = L('Auf Englisch umstellen (English)', 'Switch to German (Deutsch)');
  b.setAttribute('aria-label', b.title);
  b.onclick = async () => {
    try {
      if (beforeSwitch) await beforeSwitch();
    } catch {
      /* the switch must not depend on it */
    }
    setLang(other);
    location.reload();
  };
  return b;
}
