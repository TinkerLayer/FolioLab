// How one value is shown wherever values are listed (Values panel, Lab dialog, Import dialog): its group, its equation,
// and the LaTeX that puts the equation in the text. The equation is itself a value (<key>-eq), so it stays live.
import { esc } from '../ui.js';
import { L } from '../i18n.js';
import { texToMathML } from './mathview.mjs';

/** Values by their group, in the order they come: [[group, values]]. Values without a group go under "other". */
export function groupValues(values) {
  const out = new Map();
  for (const v of values) {
    const g = v.group || '';
    if (!out.has(g)) out.set(g, []);
    out.get(g).push(v);
  }
  return [...out].sort((a, b) => (a[0] === '') - (b[0] === ''));
}
export const groupName = (g) => g || L('Weitere', 'Other');

/** The drawn equation of a value, with the numbers when it has them. */
export function equationHtml(v) {
  if (!v.eq) return '';
  return `<div class="val-math">${texToMathML(v.eq)}</div>${v.eqn ? `<div class="val-math val-math-n">${texToMathML(v.eqn)}</div>` : ''}`;
}

/** LaTeX for an equation at the cursor. form: 'block' (numbered), 'numbers' (numbered, with the result), 'inline'. */
export function equationTex(slug, v, form = 'block') {
  const eq = `\\labval{${slug}}{${v.key}-eq}`;
  if (form === 'inline') return `$${eq}$`;
  const body = form === 'numbers' ? (v.eqn ? `\\labval{${slug}}{${v.key}-eqn}` : `${eq} = \\text{\\labval{${slug}}{${v.key}}}`) : eq;
  return `\\begin{equation}\n\t${body}\n\\end{equation}\n`;
}
