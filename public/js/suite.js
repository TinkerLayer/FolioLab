// A2: project selector on the hub page. Modules keep their environments per project and pick up a change when
// their tab gets focus again. Existing reports appear as projects of their own and are never changed.
import { api, toast, prompt } from './ui.js';
import { L, plural } from './i18n.js';

const sel = document.getElementById('suite-project');
const btn = document.getElementById('suite-new');

async function load() {
  try {
    const s = await api('GET', '/api/suite');
    sel.innerHTML = '';
    for (const p of s.projects) {
      const o = document.createElement('option');
      o.value = p.id;
      const n = p.reports.length;
      o.textContent = p.name + (p.legacy ? L(' (Bericht)', ' (report)') : n ? ` (${n} ${plural(n, 'Bericht', 'Berichte', 'report', 'reports')})` : '');
      o.selected = p.id === s.active;
      sel.appendChild(o);
    }
    window.dispatchEvent(new Event('suite-changed')); // UI-09: module cards show the project's open environments
  } catch (e) {
    sel.parentElement.hidden = true;
    btn.hidden = true;
  }
}

sel.addEventListener('change', async () => {
  try {
    await api('POST', '/api/suite/active', { id: sel.value });
  } catch (e) {
    toast(e.message, 'error');
  }
  load();
});
btn.addEventListener('click', async () => {
  const name = await prompt(L('Neues Projekt', 'New project'), L('Name des neuen Projekts', 'Name of the new project'), '', { okLabel: L('Anlegen', 'Create') });
  if (!name) return;
  try {
    const p = await api('POST', '/api/suite/projects', { name });
    await api('POST', '/api/suite/active', { id: p.id });
  } catch (e) {
    toast(e.message, 'error');
  }
  load();
});
load();
