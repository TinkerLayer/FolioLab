"""CIP descriptors (R/S for tetrahedral centres, E/Z for double bonds) read from the stereo marks of a SMILES string.

Scope, stated plainly: priorities follow sequence rule 1a only (atomic number, hierarchical digraph with duplicate
atoms for multiple bonds and ring closures, Prelog and Helmchen, Pure Appl. Chem. 2013, 85, 1; IUPAC 2013
recommendations P-92). Where two branches are not separated by atomic numbers (they need rules 1b, 2 to 5, e.g.
isotopes or like/unlike pairs) the stereo unit is reported as not assigned, never guessed. Not handled and reported as
such: allenes, square-planar and other non-tetrahedral marks, centres with a lone pair (sulfoxides, phosphines),
double bonds in rings of fewer than eight atoms, aromatic rings with heteroatoms in the digraph.

SMILES meaning (OpenSMILES 1.0): for an atom with ``@`` the neighbours in written order are seen from the first one as
counter-clockwise; an implicit hydrogen of a bracket atom follows the atom it is written after; ``A/B`` puts B above A.
"""
from __future__ import annotations

from functools import cmp_to_key

from labcalc import chem as C

ORGANIC = {"B": (3,), "C": (4,), "N": (3, 5), "O": (2,), "P": (3, 5), "S": (2, 4, 6), "F": (1,), "Cl": (1,), "Br": (1,),
           "I": (1,)}
MAX_NODES = 40000
SKIP = "skip"


class Unresolved(Exception):
    """A stereo unit that cannot be assigned with rule 1a (the reason is the message)."""


class _Atom:
    __slots__ = ("el", "aro", "q", "iso", "h", "bracket", "chir", "ev", "z")

    def __init__(self, el, aro, q=0, iso=None, h=None, bracket=False, chir=None):
        self.el, self.aro, self.q, self.iso, self.h, self.bracket, self.chir = el, aro, q, iso, h, bracket, chir
        self.ev: list = []               # neighbour events in written order: ("a", j) | ("h",) | ("r", digit)
        self.z = C.Z_OF.get(el, 0) if el not in ("D", "T") else 1


class _Mol:
    def __init__(self):
        self.atoms: list[_Atom] = []
        self.bond: dict[tuple[int, int], float] = {}
        self.dirs: list[tuple[int, int, int]] = []        # (written first atom, second atom, +1 "/" | -1 "\\")

    def order(self, i, j):
        return self.bond.get((min(i, j), max(i, j)), 0)

    def nbrs(self, i):
        return [(b if a == i else a) for (a, b) in self.bond if i in (a, b)]


def _parse(smi: str) -> _Mol:
    m = _Mol()
    prev, stack, ring, pend_bond, pend_dir = None, [], {}, None, 0
    i, n = 0, len(smi)

    def add_atom(at):
        nonlocal prev, pend_bond, pend_dir
        j = len(m.atoms)
        m.atoms.append(at)
        if prev is not None:
            o = pend_bond
            if o is None:
                o = 1.5 if (at.aro and m.atoms[prev].aro) else 1
            m.bond[(prev, j)] = o
            at.ev.append(("a", prev))
            m.atoms[prev].ev.append(("a", j))
            if pend_dir:
                m.dirs.append((prev, j, pend_dir))
        if at.bracket and at.h:
            at.ev.append(("h",))
        prev, pend_bond, pend_dir = j, None, 0
        return j

    while i < n:
        c = smi[i]
        if c == "[":
            k = smi.index("]", i)
            body = smi[i + 1:k]
            i = k + 1
            p = 0
            iso = ""
            while p < len(body) and body[p].isdigit():
                iso += body[p]
                p += 1
            el = body[p:p + 1]
            p += 1
            if p < len(body) and body[p].islower() and el.isupper() and (el + body[p]) in C.Z_OF:
                el += body[p]
                p += 1
            aro = el.islower()
            el = el.capitalize()
            chir = None
            if body[p:p + 2] == "@@":
                chir, p = "@@", p + 2
            elif body[p:p + 1] == "@":
                chir, p = "@", p + 1
                if body[p:p + 2] in ("TH", "AL", "SP", "TB", "OH"):
                    raise Unresolved("Stereomarke ausser tetraedrisch (allenartig, quadratisch-planar …)")
            h = 0
            if body[p:p + 1] == "H":
                p += 1
                d = ""
                while p < len(body) and body[p].isdigit():
                    d += body[p]
                    p += 1
                h = int(d or 1)
            q = 0
            while p < len(body) and body[p] in "+-":
                sgn = 1 if body[p] == "+" else -1
                p += 1
                d = ""
                while p < len(body) and body[p].isdigit():
                    d += body[p]
                    p += 1
                q += sgn * int(d) if d else sgn
            add_atom(_Atom(el, aro, q, int(iso) if iso else None, h, True, chir))
            continue
        if c in "BCNOPSFI":
            el = c
            if c == "C" and smi[i + 1:i + 2] == "l":
                el, i = "Cl", i + 1
            elif c == "B" and smi[i + 1:i + 2] == "r":
                el, i = "Br", i + 1
            i += 1
            add_atom(_Atom(el, False))
            continue
        if c in "bcnops":
            i += 1
            add_atom(_Atom(c.upper(), True))
            continue
        if c == "(":
            stack.append((prev, pend_bond, pend_dir))
            i += 1
            continue
        if c == ")":
            prev = stack.pop()[0]
            pend_bond, pend_dir = None, 0
            i += 1
            continue
        if c == ".":
            prev, pend_bond, pend_dir = None, None, 0
            i += 1
            continue
        if c in "-=#:":
            pend_bond = {"-": 1, "=": 2, "#": 3, ":": 1.5}[c]
            i += 1
            continue
        if c in "/\\":
            pend_dir = 1 if c == "/" else -1
            i += 1
            continue
        if c.isdigit() or c == "%":
            if c == "%":
                d, i = smi[i + 1:i + 3], i + 3
            else:
                d, i = c, i + 1
            if prev is None:
                raise Unresolved("Ringschluss ohne Atom")
            if d in ring:
                j, o, pd = ring.pop(d)
                bo = pend_bond if pend_bond is not None else o
                if bo is None:
                    bo = 1.5 if (m.atoms[prev].aro and m.atoms[j].aro) else 1
                m.bond[(min(prev, j), max(prev, j))] = bo
                for k2, ev in enumerate(m.atoms[j].ev):
                    if ev == ("r", d):
                        m.atoms[j].ev[k2] = ("a", prev)
                m.atoms[prev].ev.append(("a", j))
                dd = pend_dir or (-pd if pd else 0)
                if dd:
                    m.dirs.append((prev, j, dd))
                pend_bond, pend_dir = None, 0
            else:
                ring[d] = (prev, pend_bond, pend_dir)
                m.atoms[prev].ev.append(("r", d))
                pend_bond, pend_dir = None, 0
            continue
        raise Unresolved(f"Zeichen „{c}“ in der SMILES-Schreibweise nicht unterstützt")
    if ring:
        raise Unresolved("offener Ringschluss")
    _hydrogens(m)
    return m


def _hydrogens(m: _Mol) -> None:
    for i, a in enumerate(m.atoms):
        if a.bracket:
            continue
        deg = sum(m.order(i, j) for j in m.nbrs(i))
        if a.aro:
            a.h = max(0, 3 - len(m.nbrs(i))) if a.el == "C" else 0
            continue
        for v in ORGANIC.get(a.el, (0,)):
            if deg <= v:
                a.h = int(v - deg)
                break
        else:
            a.h = 0


# ------------------------------------------------------------------------------------------------ CIP digraph
class _Node:
    __slots__ = ("z", "atom", "kids", "dup")

    def __init__(self, z, atom=None, dup=False):
        self.z, self.atom, self.dup, self.kids = z, atom, dup, None


def _children(m: _Mol, node: _Node, parent: int | None, path: frozenset, budget: list) -> list[_Node]:
    """Children of a real node (parent excluded): neighbours, hydrogens, duplicates for multiple bonds and ring ends."""
    i = node.atom
    a = m.atoms[i]
    out = []
    for j in m.nbrs(i):
        if j == parent:
            continue
        budget[0] -= 1
        if budget[0] < 0:
            raise Unresolved("Struktur zu gross für die Rangbestimmung")
        out.append(_Node(m.atoms[j].z, j, dup=j in path))
    out += [_Node(1) for _ in range(a.h or 0)]
    for j in m.nbrs(i):
        o = m.order(i, j)
        if o == 2:
            out.append(_Node(m.atoms[j].z, dup=True))
        elif o == 3:
            out += [_Node(m.atoms[j].z, dup=True), _Node(m.atoms[j].z, dup=True)]
    if a.aro:
        ar = [j for j in m.nbrs(i) if m.order(i, j) == 1.5]
        if any(m.atoms[j].el != "C" for j in ar) or a.el != "C":
            raise Unresolved("aromatische Ringe mit Heteroatomen sind nur mit Kekulé-Regeln unterscheidbar")
        out.append(_Node(6, dup=True))
    return out


def _expand(m, node, parent, path, budget):
    if node.dup:
        node.kids = []
        return
    node.kids = _children(m, node, parent, path | {node.atom}, budget)
    for ch in node.kids:
        if ch.atom is not None and not ch.dup:
            _expand(m, ch, node.atom, path | {node.atom}, budget)
        else:
            ch.kids = []


def _key(node, depth):
    if depth <= 0 or not node.kids:
        return (node.z,)
    return (node.z, tuple(sorted((_key(k, depth - 1) for k in node.kids), reverse=True)))


def _ordered(kids):
    return sorted(kids, key=lambda k: _key(k, 6), reverse=True)


def _spheres(root: _Node):
    """Per sphere the descending Z tuples of every parent in rank order (rule 1a, hierarchical)."""
    out, level = [[(root.z,)]], [root]
    while True:
        groups, nxt = [], []
        for nd in level:
            ks = _ordered(nd.kids or [])
            groups.append(tuple(k.z for k in ks))
            nxt.extend(ks)
        if not nxt:
            break
        out.append(groups)
        level = nxt
    return out


def _cmp_spheres(a, b):
    for k in range(max(len(a), len(b))):
        ga = a[k] if k < len(a) else []
        gb = b[k] if k < len(b) else []
        for x in range(max(len(ga), len(gb))):
            ta = ga[x] if x < len(ga) else ()
            tb = gb[x] if x < len(gb) else ()
            w = max(len(ta), len(tb), 1)
            ta, tb = ta + (0,) * (w - len(ta)), tb + (0,) * (w - len(tb))
            if ta != tb:
                return 1 if ta > tb else -1
    return 0


def _rank(m, centre: int, subs: list[tuple]) -> list[int]:
    """Ranks (0 = highest) of the substituents of `centre`; subs are ("a", j) or ("h",). Raises Unresolved on a tie."""
    budget = [MAX_NODES]
    nodes = []
    for s in subs:
        if s[0] == "h":
            nd = _Node(1)
            nd.kids = []
        else:
            j = s[1]
            nd = _Node(m.atoms[j].z, j, dup=False)
            _expand(m, nd, centre, frozenset({centre}), budget)
        nodes.append(nd)
    sp = [_spheres(nd) for nd in nodes]
    order = sorted(range(len(subs)), key=cmp_to_key(lambda x, y: -_cmp_spheres(sp[x], sp[y])))
    for p, q in zip(order, order[1:]):
        if _cmp_spheres(sp[p], sp[q]) == 0:
            raise Unresolved("zwei Substituenten sind nach Regel 1a nicht zu unterscheiden (Regeln 1b bis 5 nötig)")
    rk = [0] * len(subs)
    for r, idx in enumerate(order):
        rk[idx] = r
    return rk


# ------------------------------------------------------------------------------------------------ descriptors
def _perm_parity(seq: list[int]) -> int:
    seq, par = list(seq), 0
    for i in range(len(seq)):
        while seq[i] != i:
            j = seq[i]
            seq[i], seq[j] = seq[j], seq[i]
            par ^= 1
    return par


def _centre(m: _Mol, i: int) -> str:
    a = m.atoms[i]
    ev = list(a.ev)
    if (a.h or 0) > 1:
        raise Unresolved("Atom mit zwei Wasserstoffen ist kein Stereozentrum")
    if len(ev) != 4:
        raise Unresolved("nur Zentren mit vier Substituenten werden bewertet (Elektronenpaar, Allen, Metallkomplex …)")
    rk = _rank(m, i, ev)
    # permutation taking the written order to [lowest, 1st, 2nd, 3rd] (rank 3 first)
    seq = [rk[k] for k in range(4)]
    target = [3, 0, 1, 2]
    perm = [seq.index(t) for t in target]
    par = _perm_parity(perm)
    ccw = (a.chir == "@") ^ bool(par)        # still counter-clockwise from the lowest-priority neighbour after the move
    return "R" if ccw else "S"               # counter-clockwise seen from the lowest priority = clockwise from the far side


def _side(m: _Mol, d_atom: int, s: int) -> int | None:
    """+1 / -1: written side of substituent s relative to the double bond at d_atom (from the "/" "\\" marks)."""
    for a, b, dr in m.dirs:
        if a == s and b == d_atom:
            return -dr
        if a == d_atom and b == s:
            return dr
    return None


def _bond(m: _Mol, i: int, j: int) -> str:
    sub = {}
    for d in (i, j):
        other = j if d == i else i
        ev = [e for e in m.atoms[d].ev if e[0] == "a" and e[1] != other]
        hs = m.atoms[d].h or 0
        subs = list(ev) + [("h",)] * hs
        if len(subs) > 2 or not subs:
            raise Unresolved("Doppelbindung an einem Atom mit mehr als zwei Substituenten")
        if len(subs) == 2:
            rk = _rank(m, d, subs)
            hi, lo = (subs[0], subs[1]) if rk[0] < rk[1] else (subs[1], subs[0])
        else:
            hi, lo = subs[0], None
        side = None
        for s, flip in ((hi, 1), (lo, -1)):
            if s is not None and s[0] == "a":
                v = _side(m, d, s[1])
                if v is not None:
                    side = v * flip
                    break
        if side is None:
            raise Unresolved("keine Richtungsmarke (/ oder \\) an dieser Doppelbindung")
        sub[d] = side
    return "Z" if sub[i] == sub[j] else "E"


def _ring_sizes(m: _Mol) -> dict[tuple[int, int], int]:
    """Size of the smallest ring through each bond (0 = acyclic)."""
    out = {}
    for (a, b) in m.bond:
        seen, queue = {a: None}, [a]
        found = 0
        depth = {a: 0}
        while queue and not found:
            x = queue.pop(0)
            for y in m.nbrs(x):
                if (min(x, y), max(x, y)) == (a, b):
                    continue
                if y == b:
                    found = depth[x] + 2
                    break
                if y not in seen:
                    seen[y] = x
                    depth[y] = depth[x] + 1
                    queue.append(y)
        out[(a, b)] = found
    return out


def describe(smiles: str) -> dict | None:
    """Stereo descriptors of a SMILES string, or None when it has no stereo marks.

    {"centers": [{"atom": n, "el": "C", "cip": "R"}], "bonds": [{"a": n, "b": n, "cip": "E"}],
     "skipped": [{"atom": n, "reason": text}]} with n the 1-based position of the atom in the written string."""
    smi = (smiles or "").strip()
    if not any(c in smi for c in "@/\\"):
        return None
    try:
        m = _parse(smi)
    except (Unresolved, ValueError, IndexError) as e:
        return {"centers": [], "bonds": [], "skipped": [{"atom": 0, "reason": str(e)}]}
    out = {"centers": [], "bonds": [], "skipped": []}
    for i, a in enumerate(m.atoms):
        if a.chir:
            try:
                out["centers"].append({"atom": i + 1, "el": a.el, "cip": _centre(m, i)})
            except Unresolved as e:
                out["skipped"].append({"atom": i + 1, "reason": str(e)})
    rings = _ring_sizes(m)
    for (i, j), o in sorted(m.bond.items()):
        if o != 2 or not all(m.atoms[x].el in ("C", "N") for x in (i, j)):
            continue
        if not any(a in (i, j) or b in (i, j) for a, b, _ in m.dirs):
            continue
        r = rings.get((i, j), 0)
        if 0 < r < 8:
            continue
        try:
            out["bonds"].append({"a": i + 1, "b": j + 1, "cip": _bond(m, i, j)})
        except Unresolved as e:
            out["skipped"].append({"atom": i + 1, "reason": str(e)})
    return out


def prefix(desc: dict | None) -> str:
    """"(R)-" style prefix when there is exactly one stereo unit and nothing was skipped; otherwise ""."""
    if not desc or desc["skipped"]:
        return ""
    units = [x["cip"] for x in desc["centers"]] + [x["cip"] for x in desc["bonds"]]
    return f"({units[0]})-" if len(units) == 1 else ""


def describe_text(desc: dict | None, lang: str = "de") -> list[str]:
    """Plain-language notes on the descriptors (and on what could not be assigned)."""
    if not desc:
        return []
    en = lang == "en"
    out = []
    parts = [f"{x['el']}{x['atom']}: {x['cip']}" for x in desc["centers"]] + \
            [f"{x['a']}={x['b']}: {x['cip']}" for x in desc["bonds"]]
    if len(parts) > 1 or (parts and not prefix(desc)):
        out.append(("CIP descriptors by atom position in the SMILES (locants of the name not assigned): "
                    if en else "CIP-Deskriptoren nach Atomposition im SMILES (Lokanten des Namens nicht zugeordnet): ")
                   + "; ".join(parts))
    for s in desc["skipped"]:
        out.append(("not assigned" if en else "nicht vergeben") + (f" (atom {s['atom']})" if s["atom"] else "") + ": " + s["reason"])
    return out
