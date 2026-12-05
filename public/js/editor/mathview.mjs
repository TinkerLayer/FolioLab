// A value's equation as the browser can draw it: the LaTeX subset the modules write, turned into MathML (no library).
// Display only. What goes into the report is always the LaTeX itself. Anything unknown stays readable as text.
const GREEK = { alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ϵ', varepsilon: 'ε', zeta: 'ζ', eta: 'η', theta: 'θ', vartheta: 'ϑ', iota: 'ι', kappa: 'κ', lambda: 'λ', mu: 'μ', nu: 'ν', xi: 'ξ', pi: 'π', rho: 'ρ', varrho: 'ϱ', sigma: 'σ', tau: 'τ', upsilon: 'υ', phi: 'ϕ', varphi: 'φ', chi: 'χ', psi: 'ψ', omega: 'ω', Gamma: 'Γ', Delta: 'Δ', Theta: 'Θ', Lambda: 'Λ', Xi: 'Ξ', Pi: 'Π', Sigma: 'Σ', Upsilon: 'Υ', Phi: 'Φ', Psi: 'Ψ', Omega: 'Ω', ell: 'ℓ', hbar: 'ℏ' };
const SYMBOLS = { cdot: '·', times: '×', div: '÷', pm: '±', mp: '∓', leq: '≤', le: '≤', geq: '≥', ge: '≥', neq: '≠', ne: '≠', approx: '≈', sim: '∼', simeq: '≃', equiv: '≡', propto: '∝', to: '→', rightarrow: '→', leftarrow: '←', Rightarrow: '⇒', leftrightarrow: '↔', rightleftharpoons: '⇌', infty: '∞', partial: '∂', nabla: '∇', ll: '≪', gg: '≫', in: '∈', notin: '∉', subset: '⊂', cup: '∪', cap: '∩', circ: '∘', ast: '∗', dots: '…', ldots: '…', cdots: '⋯', degree: '°', prime: '′', forall: '∀', exists: '∃', '%': '%', '#': '#', '&': '&', _: '_', $: '$', '{': '{', '}': '}', lbrace: '{', rbrace: '}', langle: '⟨', rangle: '⟩', lvert: '|', rvert: '|', vert: '|', '|': '‖' };
const BIG = { sum: '∑', prod: '∏', int: '∫', oint: '∮', bigcup: '⋃', bigcap: '⋂' };
const FUNCS = new Set(['ln', 'lg', 'log', 'exp', 'sin', 'cos', 'tan', 'cot', 'sinh', 'cosh', 'tanh', 'arcsin', 'arccos', 'arctan', 'det', 'dim', 'ker', 'deg', 'arg', 'gcd', 'mod']);
const LIMITS = new Set(['max', 'min', 'lim', 'sup', 'inf', 'argmax', 'argmin']);
const SPACES = { ',': '0.167em', ':': '0.222em', '>': '0.222em', ';': '0.278em', '!': '-0.167em', ' ': '0.333em', quad: '1em', qquad: '2em' };
const ACCENTS = { bar: '¯', overline: '¯', hat: '^', widehat: '^', tilde: '~', widetilde: '~', dot: '˙', ddot: '¨', vec: '→', overrightarrow: '→' };
const STRETCH = new Set(['overline', 'widehat', 'widetilde', 'overrightarrow']);
const FENCES = { pmatrix: ['(', ')'], bmatrix: ['[', ']'], Bmatrix: ['{', '}'], vmatrix: ['|', '|'], Vmatrix: ['‖', '‖'], cases: ['{', ''] };
const FONTS = { mathrm: 'normal', textrm: 'normal', operatorname: 'normal', mathsf: 'normal', mathbf: 'bold', textbf: 'bold', boldsymbol: 'bold', mathit: 'italic', textit: 'italic' };

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const mo = (s, attrs = '') => `<mo${attrs}>${esc(s)}</mo>`;
const mtext = (s, style = '') => `<mtext${style}>${esc(String(s).replace(/ /g, ' '))}</mtext>`;

class Parser {
  constructor(s) {
    this.s = s;
    this.i = 0;
  }

  ws() {
    while (this.i < this.s.length && /\s/.test(this.s[this.i])) this.i++;
  }

  name() {
    const m = /^\\([a-zA-Z]+\*?|[^])/.exec(this.s.slice(this.i, this.i + 40));
    return m ? m[1] : '';
  }

  /** The text of a {...} group, unparsed. */
  raw() {
    this.ws();
    if (this.s[this.i] !== '{') {
      const c = this.s[this.i] === '\\' ? `\\${this.name()}` : this.s[this.i] || '';
      this.i += c.length;
      return c;
    }
    let depth = 0;
    const start = this.i + 1;
    for (; this.i < this.s.length; this.i++) {
      const c = this.s[this.i];
      if (c === '\\') this.i++;
      else if (c === '{') depth++;
      else if (c === '}' && --depth === 0) return this.s.slice(start, this.i++);
    }
    throw new Error('unbalanced');
  }

  group() {
    this.ws();
    if (this.s[this.i] === '{') {
      this.i++;
      const r = this.row();
      if (this.s[this.i] !== '}') throw new Error('unbalanced');
      this.i++;
      return `<mrow>${r}</mrow>`;
    }
    return this.atom().ml;
  }

  row() {
    let out = '';
    for (;;) {
      this.ws();
      const c = this.s[this.i];
      if (c === undefined || c === '}' || (c === '\\' && this.name() === 'right')) return out;
      if (this.table && (c === '&' || (c === '\\' && (this.name() === '\\' || this.name() === 'end')))) return out;
      out += this.scripted();
    }
  }

  scripted() {
    const base = this.atom();
    let sub = null;
    let sup = null;
    for (;;) {
      this.ws();
      const c = this.s[this.i];
      if (c === '_' && sub === null) {
        this.i++;
        sub = this.group();
      } else if (c === '^' && sup === null) {
        this.i++;
        sup = this.group();
      } else if (c === "'" && sup === null) {
        this.i++;
        sup = mo('′');
      } else break;
    }
    if (sub === null && sup === null) return base.ml;
    const [both, under, over] = base.limits ? ['munderover', 'munder', 'mover'] : ['msubsup', 'msub', 'msup'];
    if (sub !== null && sup !== null) return `<${both}>${base.ml}${sub}${sup}</${both}>`;
    return sub !== null ? `<${under}>${base.ml}${sub}</${under}>` : `<${over}>${base.ml}${sup}</${over}>`;
  }

  delimiter() {
    this.ws();
    if (this.s[this.i] === '\\') {
      const n = this.name();
      this.i += n.length + 1;
      return SYMBOLS[n] || (n === '.' ? '' : n);
    }
    const c = this.s[this.i++] || '';
    return c === '.' ? '' : c;
  }

  /** Text with $…$ inside it, as in \text{a $x_1$ b}. */
  textual(raw, style = '') {
    const parts = String(raw).split(/(?<!\\)\$/);
    const words = (t) => t.replace(/\\[,;:! ]/g, ' ').replace(/~/g, ' ').replace(/\\([%&#_$])/g, '$1').replace(/\\text[a-z]*\{([^{}]*)\}/g, '$1').replace(/\\[a-zA-Z]+\s*/g, '').replace(/[{}]/g, '');
    const out = parts.map((p, i) => {
      if (i % 2) return new Parser(p).row();
      return words(p) ? mtext(words(p), style) : '';
    }).join('');
    return `<mrow>${out}</mrow>`;
  }

  command() {
    const n = this.name();
    this.i += n.length + 1;
    if (n in SPACES) return { ml: `<mspace width="${SPACES[n]}"/>` };
    if (GREEK[n]) return { ml: `<mi>${GREEK[n]}</mi>` };
    if (BIG[n]) return { ml: mo(BIG[n], ' largeop="true"'), limits: n !== 'int' && n !== 'oint' };
    if (n === 'frac' || n === 'dfrac' || n === 'tfrac') {
      const a = this.group();
      const b = this.group();
      return { ml: `<mfrac>${a}${b}</mfrac>` };
    }
    if (n === 'sqrt') {
      this.ws();
      if (this.s[this.i] === '[') {
        const e = this.s.indexOf(']', this.i);
        const idx = new Parser(this.s.slice(this.i + 1, e)).row();
        this.i = e + 1;
        return { ml: `<mroot>${this.group()}<mrow>${idx}</mrow></mroot>` };
      }
      return { ml: `<msqrt>${this.group()}</msqrt>` };
    }
    if (ACCENTS[n]) return { ml: `<mover accent="true">${this.group()}${mo(ACCENTS[n], STRETCH.has(n) ? ' stretchy="true"' : ' stretchy="false"')}</mover>` };
    if (n === 'text' || n === 'mbox' || n === 'textnormal') return { ml: this.textual(this.raw()) };
    if (FONTS[n]) {
      const f = FONTS[n];
      return { ml: this.textual(this.raw(), f === 'normal' ? '' : f === 'bold' ? ' style="font-weight:bold"' : ' style="font-style:italic"'), limits: n === 'operatorname' };
    }
    if (n === 'left') {
      const open = this.delimiter();
      const body = this.row();
      let close = '';
      if (this.s[this.i] === '\\' && this.name() === 'right') {
        this.i += 'right'.length + 1;
        close = this.delimiter();
      }
      return { ml: `<mrow>${open ? mo(open) : ''}${body}${close ? mo(close) : ''}</mrow>` };
    }
    if (n === 'begin') return { ml: this.environment() };
    if (n === 'hline') return { ml: '' };
    if (FUNCS.has(n)) return { ml: `<mi>${n}</mi><mo>&#x2061;</mo>` };
    if (LIMITS.has(n)) return { ml: `<mo movablelimits="false">${n}</mo>`, limits: true };
    if (n in SYMBOLS) return { ml: mo(SYMBOLS[n]) };
    if (n === 'textsuperscript') return { ml: `<msup><mrow/>${this.textual(this.raw())}</msup>` };
    if (n === 'displaystyle' || n === 'textstyle' || n === 'limits' || n === 'nolimits' || n === 'big' || n === 'Big' || n === 'bigg' || n === 'Bigg' || n === 'bigl' || n === 'bigr' || n === 'Bigl' || n === 'Bigr') return { ml: '' };
    return { ml: mtext(`\\${n}`) };
  }

  /** \begin{pmatrix} a & b \\ c & d \end{pmatrix} and its relatives. */
  environment() {
    const env = this.raw();
    if (env === 'array') this.raw();                 // the column format
    const outer = this.table;
    this.table = true;
    const rows = [];
    let cells = [];
    for (;;) {
      cells.push(`<mtd>${this.row()}</mtd>`);
      const c = this.s[this.i];
      if (c === '&') {
        this.i++;
        continue;
      }
      rows.push(`<mtr>${cells.join('')}</mtr>`);
      cells = [];
      if (c !== '\\' || this.name() !== '\\') break;
      this.i += 2;
      this.ws();
      if (this.s.startsWith('\\end', this.i)) break;  // a last \\ before \end is no empty row
    }
    this.table = outer;
    if (!this.s.startsWith('\\end', this.i)) throw new Error('unbalanced');
    this.i += 4;
    this.raw();
    const [open, close] = FENCES[env] || ['', ''];
    return `<mrow>${open ? mo(open) : ''}<mtable>${rows.join('')}</mtable>${close ? mo(close) : ''}</mrow>`;
  }

  atom() {
    this.ws();
    const c = this.s[this.i];
    if (c === undefined) return { ml: '<mrow/>' };
    if (c === '\\') return this.command();
    if (c === '{') return { ml: this.group() };
    if (c === '~') {
      this.i++;
      return { ml: '<mspace width="0.333em"/>' };
    }
    const num = /^\d+(?:[.,]\d+)?|^\.\d+/.exec(this.s.slice(this.i, this.i + 40));
    if (num) {
      this.i += num[0].length;
      return { ml: `<mn>${esc(num[0])}</mn>` };
    }
    this.i++;
    if (/\p{L}/u.test(c)) return { ml: `<mi>${esc(c)}</mi>` };
    if (c === '-') return { ml: mo('−') };
    return { ml: mo(c) };
  }
}

/** MathML of a LaTeX equation; a piece it cannot parse is shown as its source text. */
const SUPERSCRIPT = { 0: '⁰', 1: '¹', 2: '²', 3: '³', 4: '⁴', 5: '⁵', 6: '⁶', 7: '⁷', 8: '⁸', 9: '⁹', '-': '⁻', '−': '⁻' };

const PLAIN_SYM = { cdot: '·', times: '×', pm: '±', mu: 'µ', alpha: 'α', beta: 'β', gamma: 'γ', eta: 'η', rho: 'ρ', tau: 'τ', Omega: 'Ω', approx: '≈', le: '≤', leq: '≤', ge: '≥', geq: '≥', to: '→', infty: '∞' };

/** LaTeX snippet text -> readable plain text for lists and previews (display only: the stored text is never changed). */
export function plain(s) {
  return String(s ?? '')
    .replace(/~?\\cite\{[^}]*\}/g, '')
    .replace(/\\([a-zA-Z]+)(?![a-zA-Z])(\{\})?/g, (m, n) => PLAIN_SYM[n] || m)
    .replace(/\\_/g, '\u0001')                      // an escaped underscore is a character, not a subscript
    .replace(/\{,\}/g, ',')
    .replace(/\\[,;:!]|\\ |~/g, ' ')
    .replace(/\\([%&#$])/g, '$1')
    .replace(/\\textdegree(\{\})?/g, '°')
    .replace(/\$\\sigma\$/g, 'σ')
    .replace(/\$\\varepsilon\$/g, 'ε')
    .replace(/\$\\Delta\$/g, 'Δ')
    .replace(/\$-\$/g, '−')
    .replace(/\^\{?([-−]?\d+)\}?/g, (_, n) => [...n].map((c) => SUPERSCRIPT[c]).join(''))
    .replace(/\\[a-zA-Z]+\{([^}]*)\}/g, '$1')
    .replace(/[_^]\{([^}]*)\}/g, '$1')
    .replace(/_([A-Za-z0-9])/g, '$1')
    .replace(/[{}$\\]/g, '')
    .replace(/\u0001/g, '_')
    .replace(/\s+/g, ' ')
    .trim();
}

export function texToMathML(tex, display = true) {
  const s = String(tex ?? '');
  let body;
  try {
    const p = new Parser(s);
    body = '';
    while (p.i < s.length) {       // a stray closing brace does not stop the rest from showing
      body += p.row();
      if (p.s[p.i] === '}' || (p.s[p.i] === '\\' && p.name() === 'right')) p.i += p.s[p.i] === '}' ? 1 : 6;
    }
  } catch {
    body = mtext(s);
  }
  return `<math xmlns="http://www.w3.org/1998/Math/MathML"${display ? ' display="block"' : ''}><mrow>${body}</mrow></math>`;
}
