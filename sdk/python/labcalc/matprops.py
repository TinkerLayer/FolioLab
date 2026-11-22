"""Matrixeigenschaften erkennen: Katalog, Einzelprüfung und Gesamtanalyse für den Rechner.

``check(A, id)`` entscheidet eine Eigenschaft, ``analyze(A)`` alle. Zustände: ``yes``, ``no``, ``na`` (für diese
Form nicht definiert) und ``unknown`` (nicht entscheidbar, etwa über einer Grössengrenze). Es wird nie geraten.

Exaktheit: Ganzzahlige und rationale Eingaben (auch Gauss-rationale) werden mit exakter Arithmetik entschieden.
Gleitkommazahlen mit ganzzahligem Wert (|x| < 2^53) gelten als ganzzahlig. Alle übrigen Gleitkommaeingaben werden mit
der Toleranz ``tol`` entschieden (Vorgabe ``max(m, n) * eps * ||A||_2``) und tragen ``exact: false``. Der Rang nutzt
``tol`` direkt. Vergleiche von Einträgen nutzen bei der Vorgabe 16·tol, Produktidentitäten (A² = A usw.) zusätzlich die
eintragsweise Rundungsschranke k·eps·|A||A|; ein ausdrücklich übergebenes ``tol`` ersetzt die Vorgabe. Bei exakter
Eingabe spielt ``tol`` keine Rolle.

Abhängigkeiten: nur numpy. Die exakte Algebra (Bareiss, Faddeev-LeVerrier, Sturm, Hurwitz) ist hier eigenständig
implementiert, mit Zeitbudget; läuft es ab, fällt die Prüfung auf Gleitkomma zurück und meldet ``exact: false``.
"""
from __future__ import annotations

import itertools
import math
import numbers
import time
from fractions import Fraction

import numpy as np

__all__ = ["CATALOG", "MATRIX_PROP_REFS", "check", "analyze"]

_NOTE = "Angaben nicht am Original geprüft"

MATRIX_PROP_REFS: dict = {
    "hornjohnson2013": {
        "type": "book", "authors": "Horn, R. A.; Johnson, C. R.", "title": "Matrix Analysis",
        "container": "Cambridge University Press", "year": "2013", "edition": "2. Auflage", "note": _NOTE},
    "hornjohnson1991": {
        "type": "book", "authors": "Horn, R. A.; Johnson, C. R.", "title": "Topics in Matrix Analysis",
        "container": "Cambridge University Press", "year": "1991", "note": _NOTE},
    "golubvanloan2013": {
        "type": "book", "authors": "Golub, G. H.; Van Loan, C. F.", "title": "Matrix Computations",
        "container": "Johns Hopkins University Press", "year": "2013", "edition": "4. Auflage", "note": _NOTE},
    "bermanplemmons1994": {
        "type": "book", "authors": "Berman, A.; Plemmons, R. J.",
        "title": "Nonnegative Matrices in the Mathematical Sciences",
        "container": "SIAM", "year": "1994", "note": _NOTE},
    "schrijver1986": {
        "type": "book", "authors": "Schrijver, A.", "title": "Theory of Linear and Integer Programming",
        "container": "Wiley", "year": "1986", "note": _NOTE},
    "fallatjohnson2011": {
        "type": "book", "authors": "Fallat, S. M.; Johnson, C. R.", "title": "Totally Nonnegative Matrices",
        "container": "Princeton University Press", "year": "2011", "note": _NOTE},
    "vanlintwilson2001": {
        "type": "book", "authors": "van Lint, J. H.; Wilson, R. M.", "title": "A Course in Combinatorics",
        "container": "Cambridge University Press", "year": "2001", "edition": "2. Auflage", "note": _NOTE},
    "godsilroyle2001": {
        "type": "book", "authors": "Godsil, C.; Royle, G.", "title": "Algebraic Graph Theory",
        "container": "Springer", "year": "2001", "note": _NOTE},
    "schoenberg1935": {
        "type": "article", "authors": "Schoenberg, I. J.",
        "title": "Remarks to Maurice Fréchet's article \"Sur la définition axiomatique d'une classe d'espace distanciés "
                 "vectoriellement applicable sur l'espace de Hilbert\"",
        "container": "Annals of Mathematics", "year": "1935", "volume": "36", "note": _NOTE},
    "burkard1996": {
        "type": "article", "authors": "Burkard, R. E.; Klinz, B.; Rudolf, R.",
        "title": "Perspectives of Monge properties in optimization",
        "container": "Discrete Applied Mathematics", "year": "1996", "volume": "70", "note": _NOTE},
    "hiriarturruty2010": {
        "type": "article", "authors": "Hiriart-Urruty, J.-B.; Seeger, A.",
        "title": "A variational approach to copositive matrices",
        "container": "SIAM Review", "year": "2010", "volume": "52", "note": _NOTE},
}

_HJ = ("hornjohnson2013",)
_HT = ("hornjohnson1991",)
_GV = ("golubvanloan2013",)
_BP = ("bermanplemmons1994",)
_SC = ("schrijver1986",)
_FJ = ("fallatjohnson2011",)
_LW = ("vanlintwilson2001",)
_GR = ("godsilroyle2001",)


def _p(pid, de, en, def_de, def_en, needs="square", refs=_HJ):
    return {"id": pid, "de": de, "en": en, "def_de": def_de, "def_en": def_en, "needs": needs, "refs": list(refs)}


_DEF_HERM_DE = "Definitheit ist nach Horn und Johnson nur für hermitesche Matrizen erklärt; eine nicht hermitesche Matrix ergibt «nein». "
_DEF_HERM_EN = "Following Horn and Johnson, definiteness is defined for Hermitian matrices only, so a non-Hermitian matrix gives no. "

CATALOG: list = [
    {"id": "shape", "de": "Form", "en": "Shape", "props": [
        _p("square", "quadratisch", "square", "Zeilenzahl gleich Spaltenzahl, m = n.", "Equal number of rows and columns, m = n.", "any"),
        _p("rectangular", "rechteckig", "rectangular", "Nicht quadratisch, m ≠ n.", "Not square, m != n.", "any"),
        _p("row_vector", "Zeilenvektor", "row vector", "Genau eine Zeile, m = 1 (1×1 zählt mit).", "Exactly one row, m = 1 (1x1 included).", "any"),
        _p("column_vector", "Spaltenvektor", "column vector", "Genau eine Spalte, n = 1 (1×1 zählt mit).", "Exactly one column, n = 1 (1x1 included).", "any"),
        _p("one_by_one", "1×1-Matrix", "1x1 matrix", "Genau ein Eintrag, m = n = 1.", "Exactly one entry, m = n = 1.", "any"),
    ]},
    {"id": "pattern", "de": "Besetzungsmuster", "en": "Pattern", "props": [
        _p("zero", "Nullmatrix", "zero matrix", "Alle Einträge sind null.", "All entries vanish.", "any"),
        _p("identity", "Einheitsmatrix", "identity matrix", "A = I.", "A = I."),
        _p("scalar", "Skalarmatrix", "scalar matrix", "A = c·I für ein c (auch c = 0).", "A = c I for some c (c = 0 included)."),
        _p("diagonal", "Diagonalmatrix", "diagonal matrix", "a_ij = 0 für i ≠ j (auch rechteckig).", "a_ij = 0 for i != j (rectangular allowed).", "any", _GV),
        _p("upper_triangular", "obere Dreiecksmatrix", "upper triangular", "a_ij = 0 für i > j.", "a_ij = 0 for i > j."),
        _p("lower_triangular", "untere Dreiecksmatrix", "lower triangular", "a_ij = 0 für i < j.", "a_ij = 0 for i < j."),
        _p("strictly_upper", "strikt obere Dreiecksmatrix", "strictly upper triangular", "a_ij = 0 für i ≥ j.", "a_ij = 0 for i >= j."),
        _p("strictly_lower", "strikt untere Dreiecksmatrix", "strictly lower triangular", "a_ij = 0 für i ≤ j.", "a_ij = 0 for i <= j."),
        _p("unit_upper", "normierte obere Dreiecksmatrix", "unit upper triangular", "Obere Dreiecksmatrix mit a_ii = 1.", "Upper triangular with a_ii = 1."),
        _p("unit_lower", "normierte untere Dreiecksmatrix", "unit lower triangular", "Untere Dreiecksmatrix mit a_ii = 1.", "Lower triangular with a_ii = 1."),
        _p("upper_trapezoidal", "obere Trapezmatrix", "upper trapezoidal", "a_ij = 0 für i > j, beliebige Form m×n.", "a_ij = 0 for i > j, any shape m x n.", "any", _GV),
        _p("lower_trapezoidal", "untere Trapezmatrix", "lower trapezoidal", "a_ij = 0 für i < j, beliebige Form m×n.", "a_ij = 0 for i < j, any shape m x n.", "any", _GV),
        _p("bidiagonal_upper", "obere Bidiagonalmatrix", "upper bidiagonal", "Einträge nur auf der Haupt- und der ersten oberen Nebendiagonale.", "Entries only on the main and first superdiagonal.", "any", _GV),
        _p("bidiagonal_lower", "untere Bidiagonalmatrix", "lower bidiagonal", "Einträge nur auf der Haupt- und der ersten unteren Nebendiagonale.", "Entries only on the main and first subdiagonal.", "any", _GV),
        _p("tridiagonal", "tridiagonal", "tridiagonal", "a_ij = 0 für |i − j| > 1.", "a_ij = 0 for |i - j| > 1.", "any", _GV),
        _p("pentadiagonal", "pentadiagonal", "pentadiagonal", "a_ij = 0 für |i − j| > 2.", "a_ij = 0 for |i - j| > 2.", "any", _GV),
        _p("banded", "Bandmatrix", "band matrix", "Untere und obere Bandbreite p, q liegen unter dem Maximum (p ≤ max(1, m−2), q ≤ max(1, n−2)), die äussersten Ecken sind also leer.", "Lower and upper bandwidths p, q lie below the maximum (p <= max(1, m-2), q <= max(1, n-2)), so the outermost corners are empty.", "any", _GV),
        _p("upper_hessenberg", "obere Hessenbergmatrix", "upper Hessenberg", "a_ij = 0 für i > j + 1.", "a_ij = 0 for i > j + 1.", "square", _GV),
        _p("lower_hessenberg", "untere Hessenbergmatrix", "lower Hessenberg", "a_ij = 0 für j > i + 1.", "a_ij = 0 for j > i + 1.", "square", _GV),
        _p("antidiagonal", "Antidiagonalmatrix", "antidiagonal", "Einträge nur auf der Gegendiagonale, i + j = n + 1.", "Entries only on the antidiagonal, i + j = n + 1."),
        _p("hollow", "hohl (Nulldiagonale)", "hollow", "Alle Diagonaleinträge sind null.", "All diagonal entries vanish."),
        _p("block_diagonal", "Blockdiagonalmatrix", "block diagonal", "A = diag(A1, …, Ak) mit k ≥ 2 zusammenhängenden quadratischen Blöcken (ohne Umordnen).", "A = diag(A1, ..., Ak) with k >= 2 contiguous square blocks (no reordering)."),
        _p("arrowhead", "Pfeilmatrix", "arrowhead", "Einträge nur auf der Diagonale und in einer Randzeile mit gleicher Randspalte (erste oder letzte).", "Entries only on the diagonal and in one border row with the matching border column (first or last)."),
        _p("row_echelon", "Zeilenstufenform", "row echelon form", "Nullzeilen stehen unten, und jedes Pivot liegt rechts vom Pivot der Zeile darüber.", "Zero rows are at the bottom and each pivot lies to the right of the pivot above.", "any", _GV),
        _p("reduced_row_echelon", "reduzierte Zeilenstufenform", "reduced row echelon form", "Zeilenstufenform, alle Pivots sind 1 und die einzigen von null verschiedenen Einträge ihrer Spalte.", "Row echelon form whose pivots are 1 and are the only nonzero entries in their columns.", "any", _GV),
        _p("jordan_block", "Jordan-Block", "Jordan block", "λ auf der Diagonale, 1 auf der ersten oberen Nebendiagonale, sonst 0.", "lambda on the diagonal, 1 on the first superdiagonal, 0 elsewhere."),
        _p("jordan_form", "Jordan-Normalform", "Jordan normal form", "Direkte Summe von Jordan-Blöcken: obere Bidiagonale mit Nebendiagonale in {0, 1}, und eine 1 nur zwischen gleichen Diagonaleinträgen.", "Direct sum of Jordan blocks: upper bidiagonal with superdiagonal in {0, 1}, a 1 only between equal diagonal entries."),
    ]},
    {"id": "symmetry", "de": "Symmetrie", "en": "Symmetry", "props": [
        _p("symmetric", "symmetrisch", "symmetric", "A = Aᵀ (auch für komplexe Einträge).", "A = A^T (also for complex entries)."),
        _p("skew_symmetric", "schiefsymmetrisch", "skew-symmetric", "A = −Aᵀ.", "A = -A^T."),
        _p("hermitian", "hermitesch", "Hermitian", "A = Aᴴ.", "A = A^H."),
        _p("skew_hermitian", "schiefhermitesch", "skew-Hermitian", "A = −Aᴴ.", "A = -A^H."),
        _p("persymmetric", "persymmetrisch", "persymmetric", "Symmetrisch zur Gegendiagonale, a_ij = a_(n+1−j, n+1−i).", "Symmetric about the antidiagonal, a_ij = a_(n+1-j, n+1-i).", "square", _GV),
        _p("centrosymmetric", "zentralsymmetrisch", "centrosymmetric", "a_ij = a_(n+1−i, n+1−j), also A = JAJ mit der Umkehrmatrix J.", "a_ij = a_(n+1-i, n+1-j), i.e. A = JAJ with the reversal matrix J."),
        _p("skew_centrosymmetric", "schief-zentralsymmetrisch", "skew-centrosymmetric", "a_ij = −a_(n+1−i, n+1−j), also A = −JAJ.", "a_ij = -a_(n+1-i, n+1-j), i.e. A = -JAJ."),
        _p("bisymmetric", "bisymmetrisch", "bisymmetric", "Symmetrisch und persymmetrisch zugleich.", "Both symmetric and persymmetric."),
    ]},
    {"id": "structured", "de": "Strukturierte Matrizen", "en": "Structured matrices", "props": [
        _p("toeplitz", "Toeplitz", "Toeplitz", "Konstant auf jeder Diagonale, a_ij = t_(i−j).", "Constant along each diagonal, a_ij = t_(i-j).", "any", _GV),
        _p("hankel", "Hankel", "Hankel", "Konstant auf jeder Gegendiagonale, a_ij = h_(i+j).", "Constant along each antidiagonal, a_ij = h_(i+j).", "any", _GV),
        _p("circulant", "zirkulant", "circulant", "Jede Zeile ist die zyklische Rechtsverschiebung der vorigen.", "Each row is the cyclic right shift of the previous one."),
        _p("skew_circulant", "schief-zirkulant", "skew-circulant", "Zyklische Rechtsverschiebung, wobei der umlaufende Eintrag das Vorzeichen wechselt.", "Cyclic right shift in which the wrapped entry changes sign.", "square", _GV),
        _p("anticirculant", "antizirkulant", "anticirculant", "Jede Zeile ist die zyklische Linksverschiebung der vorigen, a_ij = c_((i+j) mod n).", "Each row is the cyclic left shift of the previous one, a_ij = c_((i+j) mod n)."),
        _p("vandermonde", "Vandermonde", "Vandermonde", "Zeilen oder Spalten sind aufeinanderfolgende Potenzen 1, x, x², … eines Knotens (auf- oder absteigend, mindestens zwei Potenzen).", "Rows or columns are consecutive powers 1, x, x^2, ... of a node (ascending or descending, at least two powers).", "any"),
        _p("cauchy", "Cauchy", "Cauchy", "a_ij = 1/(x_i − y_j) mit paarweise verschiedenen x_i, paarweise verschiedenen y_j und x_i ≠ y_j.", "a_ij = 1/(x_i - y_j) with distinct x_i, distinct y_j and x_i != y_j.", "any"),
        _p("hilbert", "Hilbert", "Hilbert", "a_ij = 1/(i + j − 1) mit Indizes ab 1.", "a_ij = 1/(i + j - 1) with indices from 1."),
        _p("companion", "Begleitmatrix", "companion matrix", "Frobenius-Begleitmatrix in einer der vier üblichen Lagen (Einsen auf einer Nebendiagonale, eine freie Randzeile oder Randspalte).", "Frobenius companion matrix in one of the four common layouts (ones on a subdiagonal or superdiagonal, one free border row or column)."),
        _p("householder", "Householder-Matrix", "Householder matrix", "H = I − 2vvᴴ/(vᴴv) mit v ≠ 0; Spiegelung an einer Hyperebene.", "H = I - 2 v v^H / (v^H v) with v != 0, a reflection in a hyperplane.", "square", _GV),
        _p("givens", "Givens-Rotation", "Givens rotation", "Einheitsmatrix bis auf einen Block [c s; −s̄ c] in einer Koordinatenebene, c reell, c² + |s|² = 1, ungleich der Einheitsmatrix.", "Identity except for a block [c s; -conj(s) c] in one coordinate plane, c real, c^2 + |s|^2 = 1, not the identity.", "square", _GV),
        _p("permutation", "Permutationsmatrix", "permutation matrix", "Genau eine 1 je Zeile und Spalte, sonst 0.", "Exactly one 1 per row and column, 0 elsewhere."),
        _p("signature", "Signaturmatrix", "signature matrix", "Diagonalmatrix mit Einträgen ±1.", "Diagonal matrix with entries +1 or -1."),
        _p("monomial", "monomial", "monomial", "Genau ein von null verschiedener Eintrag je Zeile und Spalte (verallgemeinerte Permutationsmatrix).", "Exactly one nonzero entry per row and column (generalized permutation matrix)."),
        _p("elementary", "Elementarmatrix", "elementary matrix", "Aus I durch genau eine echte Zeilenoperation (Vertauschen, Skalieren mit c ≠ 0, 1 oder Addieren eines Vielfachen); I selbst zählt nicht.", "Obtained from I by one genuine row operation (swap, scaling by c != 0, 1, or adding a multiple); I itself does not count."),
        _p("hadamard", "Hadamard", "Hadamard", "Reelle Einträge ±1 mit HHᵀ = nI.", "Real entries +1 or -1 with H H^T = n I.", "square", _LW),
        _p("conference", "Konferenzmatrix", "conference matrix", "Nulldiagonale, sonst ±1, CᵀC = (n−1)I, n ≥ 2.", "Zero diagonal, +1 or -1 elsewhere, C^T C = (n-1) I, n >= 2.", "square", _LW),
        _p("monge", "Monge", "Monge", "Reell, m, n ≥ 2, a_ij + a_(i+1,j+1) ≤ a_(i,j+1) + a_(i+1,j) für alle benachbarten Paare.", "Real, m, n >= 2, a_ij + a_(i+1,j+1) <= a_(i,j+1) + a_(i+1,j) for all adjacent pairs.", "any", ("burkard1996",)),
    ]},
    {"id": "entries", "de": "Einträge", "en": "Entries", "props": [
        _p("real", "reell", "real", "Alle Einträge sind reell.", "All entries are real.", "any"),
        _p("nonreal", "nicht reell", "nonreal", "Mindestens ein Eintrag hat einen von null verschiedenen Imaginärteil.", "At least one entry has a nonzero imaginary part.", "any"),
        _p("integer", "ganzzahlig", "integer", "Alle Einträge sind ganze Zahlen.", "All entries are integers.", "any", _SC),
        _p("gaussian_integer", "Gauss-ganzzahlig", "Gaussian integer", "Real- und Imaginärteil aller Einträge sind ganz.", "Real and imaginary part of every entry are integers.", "any"),
        _p("binary", "binär", "binary", "Alle Einträge sind 0 oder 1.", "All entries are 0 or 1.", "any", _SC),
        _p("nonnegative", "nichtnegativ", "nonnegative", "Reell mit a_ij ≥ 0.", "Real with a_ij >= 0.", "any", _BP),
        _p("positive", "positiv", "positive", "Reell mit a_ij > 0.", "Real with a_ij > 0.", "any", _BP),
        _p("row_stochastic", "zeilenstochastisch", "row stochastic", "Nichtnegativ mit Zeilensummen 1.", "Nonnegative with row sums 1.", "square", _BP),
        _p("col_stochastic", "spaltenstochastisch", "column stochastic", "Nichtnegativ mit Spaltensummen 1.", "Nonnegative with column sums 1.", "square", _BP),
        _p("doubly_stochastic", "doppelt stochastisch", "doubly stochastic", "Nichtnegativ mit Zeilen- und Spaltensummen 1.", "Nonnegative with row and column sums 1.", "square", _BP),
        _p("substochastic", "substochastisch", "substochastic", "Nichtnegativ mit Zeilensummen ≤ 1 (zeilenweise Konvention).", "Nonnegative with row sums <= 1 (row convention).", "square", _BP),
        _p("z_matrix", "Z-Matrix", "Z-matrix", "Reell mit a_ij ≤ 0 für i ≠ j.", "Real with a_ij <= 0 for i != j.", "square", _BP),
        _p("metzler", "Metzler-Matrix", "Metzler matrix", "Reell mit a_ij ≥ 0 für i ≠ j.", "Real with a_ij >= 0 for i != j.", "square", _BP),
        _p("graph_laplacian", "Graph-Laplace-Matrix", "graph Laplacian", "L = D − W eines ungerichteten gewichteten Graphen: symmetrisch, Nebeneinträge ≤ 0, Zeilensummen 0.", "L = D - W of an undirected weighted graph: symmetric, off-diagonal <= 0, row sums 0.", "square", _GR),
        _p("adjacency", "Adjazenzmatrix", "adjacency matrix", "Einfacher ungerichteter Graph: binär, symmetrisch, Nulldiagonale.", "Simple undirected graph: binary, symmetric, zero diagonal.", "square", _GR),
        _p("distance_matrix", "Distanzmatrix (Metrik)", "distance matrix (metric)", "Symmetrisch, Nulldiagonale, positive Nebeneinträge und Dreiecksungleichung d_ik ≤ d_ij + d_jk.", "Symmetric, zero diagonal, positive off-diagonal and the triangle inequality d_ik <= d_ij + d_jk.", "square", _GR),
        _p("euclidean_distance", "euklidische Distanzmatrix", "Euclidean distance matrix", "Einträge sind quadrierte Abstände ‖x_i − x_j‖² von Punkten; nach Schoenberg: hohl, symmetrisch, −½JDJ positiv semidefinit, J = I − 11ᵀ/n.", "Entries are squared distances ||x_i - x_j||^2 of points; by Schoenberg: hollow, symmetric and -1/2 J D J positive semidefinite, J = I - 1 1^T / n.", "square", ("schoenberg1935",)),
    ]},
    {"id": "rank", "de": "Rang und Regularität", "en": "Rank and regularity", "props": [
        _p("regular", "regulär (invertierbar)", "regular (invertible)", "det A ≠ 0.", "det A != 0."),
        _p("singular", "singulär", "singular", "det A = 0.", "det A = 0."),
        _p("full_rank", "voller Rang", "full rank", "rang A = min(m, n).", "rank A = min(m, n).", "any"),
        _p("full_row_rank", "voller Zeilenrang", "full row rank", "rang A = m.", "rank A = m.", "any"),
        _p("full_col_rank", "voller Spaltenrang", "full column rank", "rang A = n.", "rank A = n.", "any"),
        _p("rank_deficient", "rangdefizient", "rank deficient", "rang A < min(m, n).", "rank A < min(m, n).", "any"),
        _p("rank_one", "Rang 1", "rank one", "rang A = 1, also A = uvᴴ mit u, v ≠ 0.", "rank A = 1, i.e. A = u v^H with u, v != 0.", "any"),
        _p("unimodular", "unimodular", "unimodular", "Ganzzahlig mit det A = ±1.", "Integer with det A = +1 or -1.", "square", _SC),
        _p("ill_conditioned", "schlecht konditioniert", "ill-conditioned", "κ₂(A) = σ_max/σ_min ≥ 1/√eps ≈ 6,7·10⁷ (rangdefizient: κ₂ = ∞).", "kappa_2(A) = sigma_max / sigma_min >= 1/sqrt(eps), about 6.7e7 (rank deficient: kappa_2 = infinity).", "any", _GV),
    ]},
    {"id": "algebraic", "de": "Algebraische Eigenschaften", "en": "Algebraic properties", "props": [
        _p("idempotent", "idempotent", "idempotent", "A² = A.", "A^2 = A."),
        _p("involutory", "involutorisch", "involutory", "A² = I.", "A^2 = I."),
        _p("skew_involutory", "schief-involutorisch", "skew-involutory", "A² = −I (komplexe Struktur).", "A^2 = -I (complex structure)."),
        _p("nilpotent", "nilpotent", "nilpotent", "A^k = 0 für ein k ≥ 1; das kleinste k ist der Nilpotenzindex.", "A^k = 0 for some k >= 1; the smallest k is the nilpotency index."),
        _p("unipotent", "unipotent", "unipotent", "A − I ist nilpotent.", "A - I is nilpotent."),
        _p("tripotent", "tripotent", "tripotent", "A³ = A.", "A^3 = A."),
        _p("periodic", "periodisch", "periodic", "A^(p+1) = A für ein p ≥ 1; das kleinste p ist die Periode (idempotent heisst p = 1).", "A^(p+1) = A for some p >= 1; the smallest p is the period (idempotent means p = 1)."),
        _p("orthogonal_projector", "orthogonaler Projektor", "orthogonal projector", "A² = A = Aᴴ.", "A^2 = A = A^H.", "square", _GV),
        _p("oblique_projector", "schiefer Projektor", "oblique projector", "A² = A, aber A ≠ Aᴴ.", "A^2 = A but A != A^H.", "square", _GV),
        _p("normal", "normal", "normal", "AAᴴ = AᴴA.", "A A^H = A^H A."),
        _p("ep_matrix", "EP-Matrix", "EP matrix", "Bild(A) = Bild(Aᴴ), gleichwertig AA⁺ = A⁺A.", "range(A) = range(A^H), equivalently A A^+ = A^+ A.", "square", _HT),
        _p("partial_isometry", "partielle Isometrie", "partial isometry", "AAᴴA = A.", "A A^H A = A.", "any", _HT),
        _p("orthogonal", "orthogonal", "orthogonal", "Reell mit AᵀA = I; für nicht reelle Matrizen «nein» (dafür «unitär»).", "Real with A^T A = I; no for nonreal matrices (use unitary)."),
        _p("unitary", "unitär", "unitary", "AᴴA = I (reell oder komplex).", "A^H A = I (real or complex)."),
        _p("semi_orthogonal", "semi-orthogonal", "semi-orthogonal", "Reell, und die Zeilen oder Spalten sind orthonormal (AAᵀ = I oder AᵀA = I).", "Real with orthonormal rows or columns (A A^T = I or A^T A = I).", "any", _GV),
        _p("semi_unitary", "semi-unitär", "semi-unitary", "Zeilen oder Spalten sind orthonormal (AAᴴ = I oder AᴴA = I).", "Orthonormal rows or columns (A A^H = I or A^H A = I).", "any", _GV),
        _p("rotation", "Drehmatrix", "rotation matrix", "Reell orthogonal mit det A = +1, also in SO(n).", "Real orthogonal with det A = +1, i.e. in SO(n)."),
        _p("reflection", "uneigentlich orthogonal (Spiegelung)", "improper orthogonal (reflection)", "Reell orthogonal mit det A = −1; die Spiegelung an einer Hyperebene ist der Sonderfall «Householder».", "Real orthogonal with det A = -1; the reflection in a hyperplane is the special case householder."),
        _p("symplectic", "symplektisch", "symplectic", "n gerade, AᵀJA = J mit J = [0 I; −I 0] (Transponierte, auch im Komplexen).", "n even, A^T J A = J with J = [0 I; -I 0] (transpose, also for complex A).", "square", _GV),
        _p("hamiltonian", "hamiltonsch", "Hamiltonian", "n gerade, JA ist symmetrisch.", "n even, JA is symmetric.", "square", _GV),
        _p("skew_hamiltonian", "schief-hamiltonsch", "skew-Hamiltonian", "n gerade, JA ist schiefsymmetrisch.", "n even, JA is skew-symmetric.", "square", _GV),
        _p("pseudo_orthogonal", "pseudo-orthogonal", "pseudo-orthogonal", "Reell mit AᵀGA = G für ein G = diag(I_p, −I_q), p, q ≥ 1.", "Real with A^T G A = G for some G = diag(I_p, -I_q), p, q >= 1.", "square", _GV),
        _p("coninvolutory", "koninvolutorisch", "coninvolutory", "A·Ā = I.", "A conj(A) = I.", "square", _HT),
    ]},
    {"id": "definiteness", "de": "Definitheit", "en": "Definiteness", "props": [
        _p("positive_definite", "positiv definit", "positive definite", _DEF_HERM_DE + "Hermitesch mit allen Eigenwerten > 0.", _DEF_HERM_EN + "Hermitian with all eigenvalues > 0."),
        _p("positive_semidefinite", "positiv semidefinit", "positive semidefinite", _DEF_HERM_DE + "Hermitesch mit allen Eigenwerten ≥ 0.", _DEF_HERM_EN + "Hermitian with all eigenvalues >= 0."),
        _p("negative_definite", "negativ definit", "negative definite", _DEF_HERM_DE + "Hermitesch mit allen Eigenwerten < 0.", _DEF_HERM_EN + "Hermitian with all eigenvalues < 0."),
        _p("negative_semidefinite", "negativ semidefinit", "negative semidefinite", _DEF_HERM_DE + "Hermitesch mit allen Eigenwerten ≤ 0.", _DEF_HERM_EN + "Hermitian with all eigenvalues <= 0."),
        _p("indefinite", "indefinit", "indefinite", _DEF_HERM_DE + "Hermitesch mit positiven und negativen Eigenwerten.", _DEF_HERM_EN + "Hermitian with both positive and negative eigenvalues."),
        _p("p_matrix", "P-Matrix", "P-matrix", "Reell, alle Hauptminoren > 0.", "Real with all principal minors > 0.", "square", _BP),
        _p("p0_matrix", "P₀-Matrix", "P0-matrix", "Reell, alle Hauptminoren ≥ 0.", "Real with all principal minors >= 0.", "square", _BP),
        _p("copositive", "kopositiv", "copositive", "Reell, xᵀAx ≥ 0 für alle x ≥ 0 (entschieden am symmetrischen Teil (A + Aᵀ)/2).", "Real, x^T A x >= 0 for all x >= 0 (decided on the symmetric part (A + A^T)/2).", "square", ("hiriarturruty2010",)),
        _p("strictly_copositive", "strikt kopositiv", "strictly copositive", "Reell, xᵀAx > 0 für alle x ≥ 0, x ≠ 0 (am symmetrischen Teil entschieden).", "Real, x^T A x > 0 for all x >= 0, x != 0 (decided on the symmetric part).", "square", ("hiriarturruty2010",)),
    ]},
    {"id": "spectral", "de": "Spektrum", "en": "Spectrum", "props": [
        _p("diagonalizable", "diagonalisierbar", "diagonalizable", "Über ℂ ähnlich zu einer Diagonalmatrix; gleichwertig: Minimalpolynom quadratfrei.", "Similar over C to a diagonal matrix; equivalently the minimal polynomial is squarefree."),
        _p("real_diagonalizable", "reell diagonalisierbar", "real diagonalizable", "Reell und über ℝ diagonalisierbar (diagonalisierbar mit reellem Spektrum).", "Real and diagonalizable over R (diagonalizable with real spectrum)."),
        _p("unitarily_diagonalizable", "unitär diagonalisierbar", "unitarily diagonalizable", "A = UDUᴴ mit U unitär; nach dem Spektralsatz gleichbedeutend mit normal.", "A = U D U^H with U unitary; by the spectral theorem the same as normal."),
        _p("defective", "defektiv", "defective", "Nicht diagonalisierbar: eine geometrische Vielfachheit ist kleiner als die algebraische.", "Not diagonalizable: some geometric multiplicity is below the algebraic one."),
        _p("derogatory", "derogatorisch", "derogatory", "Ein Eigenwert hat geometrische Vielfachheit ≥ 2; gleichwertig: Grad des Minimalpolynoms < n.", "Some eigenvalue has geometric multiplicity >= 2; equivalently the minimal polynomial has degree < n."),
        _p("nonderogatory", "nichtderogatorisch", "nonderogatory", "Minimalpolynom gleich charakteristischem Polynom.", "Minimal polynomial equals characteristic polynomial."),
        _p("simple_spectrum", "einfaches Spektrum", "simple spectrum", "n paarweise verschiedene Eigenwerte.", "n distinct eigenvalues."),
        _p("real_spectrum", "reelles Spektrum", "real spectrum", "Alle Eigenwerte sind reell.", "All eigenvalues are real."),
        _p("hurwitz_stable", "Hurwitz-stabil", "Hurwitz stable", "Alle Eigenwerte haben Re λ < 0.", "All eigenvalues have Re(lambda) < 0."),
        _p("positive_stable", "positiv stabil", "positive stable", "Alle Eigenwerte haben Re λ > 0.", "All eigenvalues have Re(lambda) > 0.", "square", _HT),
        _p("schur_stable", "Schur-stabil", "Schur stable", "Spektralradius ρ(A) < 1.", "Spectral radius rho(A) < 1."),
        _p("marginally_stable", "grenzstabil (zeitkontinuierlich)", "marginally stable (continuous)", "Re λ ≤ 0, mindestens ein Eigenwert auf der imaginären Achse, und diese sind halbeinfach.", "Re(lambda) <= 0, at least one eigenvalue on the imaginary axis, and those are semisimple."),
        _p("marginally_schur_stable", "grenzstabil (zeitdiskret)", "marginally stable (discrete)", "|λ| ≤ 1, mindestens ein Eigenwert auf dem Einheitskreis, und diese sind halbeinfach.", "|lambda| <= 1, at least one eigenvalue on the unit circle, and those are semisimple."),
    ]},
    {"id": "dominance", "de": "Diagonaldominanz", "en": "Diagonal dominance", "props": [
        _p("sdd_row", "strikt zeilendiagonaldominant", "strictly row diagonally dominant", "|a_ii| > Σ_(j≠i) |a_ij| für alle Zeilen.", "|a_ii| > sum over j != i of |a_ij| for all rows."),
        _p("sdd_col", "strikt spaltendiagonaldominant", "strictly column diagonally dominant", "|a_jj| > Σ_(i≠j) |a_ij| für alle Spalten.", "|a_jj| > sum over i != j of |a_ij| for all columns."),
        _p("wdd_row", "schwach zeilendiagonaldominant", "weakly row diagonally dominant", "|a_ii| ≥ Σ_(j≠i) |a_ij| für alle Zeilen.", "|a_ii| >= sum over j != i of |a_ij| for all rows."),
        _p("wdd_col", "schwach spaltendiagonaldominant", "weakly column diagonally dominant", "|a_jj| ≥ Σ_(i≠j) |a_ij| für alle Spalten.", "|a_jj| >= sum over i != j of |a_ij| for all columns."),
        _p("irreducibly_dd", "irreduzibel diagonaldominant", "irreducibly diagonally dominant", "Irreduzibel, schwach zeilendominant und in mindestens einer Zeile strikt.", "Irreducible, weakly row dominant and strict in at least one row."),
    ]},
    {"id": "nonneg_theory", "de": "Nichtnegative Matrizen", "en": "Nonnegative matrix theory", "props": [
        _p("irreducible", "irreduzibel", "irreducible", "Der gerichtete Graph von A ist stark zusammenhängend; 1×1: A ≠ 0.", "The directed graph of A is strongly connected; 1x1: A != 0.", "square", _BP),
        _p("reducible", "reduzibel", "reducible", "Nicht irreduzibel; 1×1: A = 0.", "Not irreducible; 1x1: A = 0.", "square", _BP),
        _p("primitive", "primitiv", "primitive", "Nichtnegativ, und A^k > 0 für ein k (irreduzibel mit Imprimitivitätsindex 1).", "Nonnegative with A^k > 0 for some k (irreducible with index of imprimitivity 1).", "square", _BP),
        _p("m_matrix", "M-Matrix (regulär)", "M-matrix (nonsingular)", "Z-Matrix A = sI − B mit B ≥ 0 und s > ρ(B).", "Z-matrix A = s I - B with B >= 0 and s > rho(B).", "square", _BP),
        _p("singular_m_matrix", "singuläre M-Matrix", "singular M-matrix", "Z-Matrix A = sI − B mit B ≥ 0 und s = ρ(B).", "Z-matrix A = s I - B with B >= 0 and s = rho(B).", "square", _BP),
        _p("stieltjes", "Stieltjes-Matrix", "Stieltjes matrix", "Reell symmetrisch, positiv definit, Nebeneinträge ≤ 0.", "Real symmetric positive definite with off-diagonal <= 0.", "square", _BP),
        _p("h_matrix", "H-Matrix", "H-matrix", "Die Vergleichsmatrix (|a_ii| auf, −|a_ij| neben der Diagonale) ist eine reguläre M-Matrix.", "The comparison matrix (|a_ii| on, -|a_ij| off the diagonal) is a nonsingular M-matrix.", "square", _BP),
        _p("inverse_positive", "inverspositiv (monoton)", "inverse-positive (monotone)", "A regulär mit A⁻¹ ≥ 0 eintragsweise.", "A regular with A^-1 >= 0 entrywise.", "square", _BP),
        _p("totally_positive", "total positiv", "totally positive", "Alle Minoren > 0.", "All minors > 0.", "any", _FJ),
        _p("totally_nonnegative", "total nichtnegativ", "totally nonnegative", "Alle Minoren ≥ 0.", "All minors >= 0.", "any", _FJ),
        _p("totally_unimodular", "total unimodular", "totally unimodular", "Jeder quadratische Minor ist −1, 0 oder 1.", "Every square minor is -1, 0 or 1.", "any", _SC),
    ]},
]

_META = {p["id"]: p for g in CATALOG for p in g["props"]}

# ---------------------------------------------------------------------------------------------- Grenzen
_EPS = float(np.finfo(float).eps)
EXACT_MAX_DIM = 32          # grössere Eingaben laufen in Gleitkomma
CHARPOLY_MAX_N = 24         # exaktes charakteristisches Polynom und Minimalpolynom
SVD_MAX_DIM = 1500          # darüber: Rang und Kondition «unknown»
SPECTRAL_MAX_N = 400        # darüber: Eigenwertprüfungen «unknown»
TIME_BUDGET = 1.0           # Sekunden exakte Rechnung je check/analyze
P_MAX_N = 16                # P-/P0-Matrix: 2^n Hauptminoren
COPOS_MAX_N = 16            # Kopositivität: 2^n Trägermengen
MINOR_ENUM_MAX = 60000      # total nichtnegativ/unimodular: C(m+n, n) Minoren (9×9 = 48620)
PERIOD_SEARCH_MAX = 256     # Periodensuche in Gleitkomma


class _OutOfBudget(Exception):
    """Das Zeitbudget der exakten Rechnung ist aufgebraucht."""


class _TooLarge(Exception):
    """Die Matrix liegt über einer Grössengrenze."""


# ---------------------------------------------------------------------------------------------- Gauss-rationale Zahlen
class _GQ:
    """Element von Q(i); der Imaginärteil ist nie null (siehe ``_gq``)."""
    __slots__ = ("re", "im")

    def __init__(self, re, im):
        self.re, self.im = re, im

    def __add__(self, o):
        if isinstance(o, _GQ):
            return _gq(self.re + o.re, self.im + o.im)
        return _gq(self.re + o, self.im)
    __radd__ = __add__

    def __neg__(self):
        return _GQ(-self.re, -self.im)

    def __pos__(self):
        return self

    def __sub__(self, o):
        return self + (-o)

    def __rsub__(self, o):
        return (-self) + o

    def __mul__(self, o):
        if isinstance(o, _GQ):
            return _gq(self.re * o.re - self.im * o.im, self.re * o.im + self.im * o.re)
        return _gq(self.re * o, self.im * o)
    __rmul__ = __mul__

    def __truediv__(self, o):
        if isinstance(o, _GQ):
            d = o.re * o.re + o.im * o.im
            t = self * o.conjugate()
            if isinstance(t, _GQ):
                return _gq(Fraction(t.re) / d, Fraction(t.im) / d)
            return Fraction(t) / d
        return _gq(Fraction(self.re) / o, Fraction(self.im) / o)

    def __rtruediv__(self, o):
        d = self.re * self.re + self.im * self.im
        return _gq(Fraction(o) * self.re / d, -Fraction(o) * self.im / d)

    def conjugate(self):
        return _GQ(self.re, -self.im)

    def __eq__(self, o):
        if isinstance(o, _GQ):
            return self.re == o.re and self.im == o.im
        return False

    def __ne__(self, o):
        return not self == o

    def __hash__(self):
        return hash((self.re, self.im))

    def __abs__(self):
        return math.hypot(float(self.re), float(self.im))

    def __complex__(self):
        return complex(float(self.re), float(self.im))


def _gq(re, im):
    return re if im == 0 else _GQ(re, im)


def _F(x):
    return Fraction(x) if isinstance(x, int) else x


def _xdiv(a, b):
    if type(a) is int and type(b) is int:
        return a // b
    return a / b


def _quo(a, b):
    if isinstance(a, _GQ):
        return a / b
    q = Fraction(a, b)
    return q.numerator if q.denominator == 1 else q


# ---------------------------------------------------------------------------------------------- Eingabe
def _fl(v):
    try:
        return float(v)
    except OverflowError:
        raise ValueError("Eintrag ist zu gross für die Rechnung") from None


def _real_cell(x):
    """(exakter Wert oder None, Gleitkommawert)."""
    if isinstance(x, (bool, np.bool_)):
        return int(x), float(int(x))
    if isinstance(x, numbers.Integral):
        v = int(x)
        return v, _fl(v)
    if isinstance(x, numbers.Rational):
        v = Fraction(int(x.numerator), int(x.denominator))
        v = v.numerator if v.denominator == 1 else v
        return v, _fl(v)
    if isinstance(x, numbers.Real):
        f = float(x)
        if not math.isfinite(f):
            raise ValueError("Matrix enthält NaN oder Unendlich")
        if f.is_integer() and abs(f) < 2.0 ** 53:
            return int(f), f
        return None, f
    raise ValueError("Eintrag ist keine Zahl: %r" % (x,))


def _cell(x):
    if isinstance(x, dict):
        rx, rf = _real_cell(x.get("re", 0))
        ix, jf = _real_cell(x.get("im", 0))
    elif isinstance(x, numbers.Complex) and not isinstance(x, numbers.Real):
        rx, rf = _real_cell(float(x.real))
        ix, jf = _real_cell(float(x.imag))
    else:
        rx, rf = _real_cell(x)
        ix, jf = 0, 0.0
    return (None if rx is None or ix is None else _gq(rx, ix)), complex(rf, jf)


def _parse(A):
    """Liefert (Gleitkommamatrix, exakte Objektmatrix oder None). 1-D-Eingaben sind Spaltenvektoren."""
    fast = None
    if isinstance(A, np.ndarray) and A.dtype != object:
        if A.dtype.kind not in "biufc":
            raise ValueError("Matrix muss aus Zahlen bestehen")
        arr = A.reshape(-1, 1) if A.ndim == 1 else A
        if arr.ndim != 2 or arr.size == 0:
            raise ValueError("Matrix muss 1- oder 2-dimensional und nicht leer sein")
        fast = arr.astype(complex if A.dtype.kind == "c" else float)
        if not np.isfinite(fast).all():
            raise ValueError("Matrix enthält NaN oder Unendlich")
        if fast.dtype.kind == "c" and not fast.imag.any():
            fast = fast.real
        if max(arr.shape) > EXACT_MAX_DIM:
            return fast, None
        rows = arr.tolist()
    else:
        rows = A.tolist() if isinstance(A, np.ndarray) else A
        if not isinstance(rows, (list, tuple)) or not rows:
            raise ValueError("Matrix muss eine nicht leere Liste sein")
        if not any(isinstance(r, (list, tuple, np.ndarray)) for r in rows):
            rows = [[x] for x in rows]
        else:
            rows = [list(r) if isinstance(r, (list, tuple, np.ndarray)) else None for r in rows]
            if any(r is None for r in rows):
                raise ValueError("Zeilen und Zahlen gemischt")
        n = len(rows[0])
        if n == 0 or any(len(r) != n for r in rows):
            raise ValueError("Alle Zeilen müssen gleich lang und nicht leer sein")
    m, n = len(rows), len(rows[0])
    X = np.empty((m, n), dtype=object)
    F = np.empty((m, n), dtype=complex)
    exact = max(m, n) <= EXACT_MAX_DIM
    for i, r in enumerate(rows):
        for j, x in enumerate(r):
            ex, f = _cell(x)
            F[i, j] = f
            if ex is None:
                exact = False
            elif exact:
                X[i, j] = ex
    if fast is None:
        fast = F.real if not F.imag.any() else F
    return fast, (X if exact else None)


# ---------------------------------------------------------------------------------------------- Exakte lineare Algebra
def _bareiss(rows, c=None):
    """Bruchfreie Elimination: (Rang, Determinante oder None bei nicht quadratischer Matrix)."""
    M = [list(r) for r in rows]
    m, n = len(M), len(M[0])
    prev, r, sign = 1, 0, 1
    for col in range(n):
        if r == m:
            break
        if c is not None:
            c.tick()
        piv = next((i for i in range(r, m) if M[i][col] != 0), None)
        if piv is None:
            continue
        if piv != r:
            M[r], M[piv] = M[piv], M[r]
            sign = -sign
        top = M[r]
        a = top[col]
        for i in range(r + 1, m):
            row = M[i]
            b = row[col]
            for j in range(col + 1, n):
                row[j] = _xdiv(row[j] * a - b * top[j], prev)
            row[col] = 0
        prev, r = a, r + 1
    det = None
    if m == n:
        det = sign * prev if r == n else 0
    return r, det


def _leading_pos(rows, c=None):
    """True, wenn alle führenden Hauptminoren positiv sind (Bareiss ohne Zeilentausch)."""
    M = [list(r) for r in rows]
    n, prev = len(M), 1
    for k in range(n):
        if c is not None:
            c.tick()
        a = M[k][k]
        if a <= 0:
            return False
        for i in range(k + 1, n):
            row, top, b = M[i], M[k], M[i][k]
            for j in range(k + 1, n):
                row[j] = _xdiv(row[j] * a - b * top[j], prev)
        prev = a
    return True


def _solve_exact(rows, rhs):
    """Löst Mx = rhs in Q; None bei singulärem M."""
    n = len(rows)
    M = [[_F(x) for x in r] + [_F(b)] for r, b in zip(rows, rhs)]
    for k in range(n):
        p = next((i for i in range(k, n) if M[i][k] != 0), None)
        if p is None:
            return None
        M[k], M[p] = M[p], M[k]
        piv = M[k][k]
        M[k] = [x / piv for x in M[k]]
        for i in range(n):
            if i != k and M[i][k] != 0:
                f = M[i][k]
                M[i] = [x - f * y for x, y in zip(M[i], M[k])]
    return [r[n] for r in M]


def _inverse_exact(rows, c):
    n = len(rows)
    M = [[_F(x) for x in r] + [Fraction(int(i == j)) for j in range(n)] for i, r in enumerate(rows)]
    for k in range(n):
        c.tick()
        p = next((i for i in range(k, n) if M[i][k] != 0), None)
        if p is None:
            return None
        M[k], M[p] = M[p], M[k]
        piv = M[k][k]
        M[k] = [x / piv for x in M[k]]
        for i in range(n):
            if i != k and M[i][k] != 0:
                f = M[i][k]
                M[i] = [x - f * y for x, y in zip(M[i], M[k])]
    return [r[n:] for r in M]


def _obj_eye(n):
    E = np.empty((n, n), dtype=object)
    for i in range(n):
        for j in range(n):
            E[i, j] = int(i == j)
    return E


def _fl_charpoly(Z, c):
    """Faddeev-LeVerrier auf ganzzahliger (oder Gauss-ganzzahliger) Matrix; Koeffizienten absteigend."""
    n = Z.shape[0]
    Id = _obj_eye(n)
    coeffs = [1]
    BM = Z.copy()
    for k in range(1, n + 1):
        c.tick()
        tr = 0
        for i in range(n):
            tr = tr + BM[i, i]
        ck = _xdiv(-tr, k)
        coeffs.append(ck)
        if k < n:
            BM = Z @ (BM + Id * ck)
    return coeffs


def _krylov_minpoly(Z, L, c):
    """Minimalpolynom aus der ersten linearen Abhängigkeit von I, Z, Z², … (exakt, absteigend, normiert)."""
    n = Z.shape[0]
    P = _obj_eye(n)
    basis = []
    for k in range(n + 1):
        c.tick()
        v = [_F(x) for x in P.flat]
        combo = [Fraction(0)] * (k + 1)
        combo[k] = Fraction(1)
        for piv, bv, bc in basis:
            f = v[piv]
            if f != 0:
                v = [a - f * b if b != 0 else a for a, b in zip(v, bv)]
                for t, b in enumerate(bc):
                    if b != 0:
                        combo[t] = combo[t] - f * b
        piv = next((i for i, a in enumerate(v) if a != 0), None)
        if piv is None:
            return _pmonic([combo[j] * (L ** j) for j in range(k, -1, -1)])
        lead = v[piv]
        basis.append((piv, [a / lead for a in v], [a / lead for a in combo]))
        if k < n:
            P = P @ Z
    raise RuntimeError("Cayley-Hamilton verletzt")


# ---------------------------------------------------------------------------------------------- Polynome (absteigend)
def _ptrim(p):
    i = 0
    while i < len(p) - 1 and p[i] == 0:
        i += 1
    return list(p[i:])


def _pzero(p):
    return len(p) == 1 and p[0] == 0


def _pmonic(p):
    p = _ptrim(p)
    lead = p[0]
    if lead == 0 or lead == 1:
        return [_F(x) for x in p]
    return [_F(x) / lead for x in p]


def _pdivmod(a, b):
    a = [_F(x) for x in a]
    b = _ptrim(b)
    db = len(b) - 1
    if len(a) - 1 < db:
        return [Fraction(0)], _ptrim(a)
    q, lead = [], b[0]
    for i in range(len(a) - db):
        f = a[i] / lead
        q.append(f)
        if f != 0:
            for j in range(1, db + 1):
                a[i + j] = a[i + j] - f * b[j]
    r = a[len(a) - db:] if db > 0 else [Fraction(0)]
    return q, _ptrim(r)


def _pgcd(a, b):
    a, b = _ptrim(a), _ptrim(b)
    while not _pzero(b):
        _, r = _pdivmod(a, b)
        a, b = b, (r if _pzero(r) else _pmonic(r))
    return _pmonic(a)


def _pderiv(p):
    d = len(p) - 1
    if d == 0:
        return [Fraction(0)]
    return [p[i] * (d - i) for i in range(d)]


def _pmul(a, b):
    out = [Fraction(0)] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x != 0:
            for j, y in enumerate(b):
                out[i + j] = out[i + j] + x * y
    return out


def _peval(p, x):
    v = Fraction(0)
    for a in p:
        v = v * x + a
    return v


def _pconj(p):
    return [x.conjugate() if isinstance(x, _GQ) else x for x in p]


def _preal(p):
    return not any(isinstance(x, _GQ) for x in p)


def _psqfree(p):
    g = _pgcd(p, _pderiv(p))
    q, _ = _pdivmod(p, g)
    return _pmonic(q)


def _pneg(p):
    """p(−x)."""
    d = len(p) - 1
    return [x if (d - i) % 2 == 0 else -x for i, x in enumerate(p)]


def _sign_changes(seq):
    last, ch = 0, 0
    for x in seq:
        s = (x > 0) - (x < 0)
        if s:
            if last and s != last:
                ch += 1
            last = s
    return ch


def _sturm_chain(p):
    p = _ptrim(p)
    chain = [p]
    d = _pderiv(p)
    if _pzero(d):
        return chain
    chain.append(d)
    while True:
        _, r = _pdivmod(chain[-2], chain[-1])
        if _pzero(r):
            return chain
        lead = abs(r[0])
        chain.append([-x / lead for x in r])


def _count_real(p, a=None, b=None):
    """Anzahl verschiedener reeller Nullstellen in (a, b]; None steht für ∓∞."""
    chain = _sturm_chain(p)

    def var(x, sgn):
        if x is None:
            return _sign_changes([q[0] * (sgn if (len(q) - 1) % 2 else 1) for q in chain])
        return _sign_changes([_peval(q, x) for q in chain])
    return var(a, -1) - var(b, 1)


def _hurwitz_poly(p):
    """Exakter Hurwitz-Test für ein reelles normiertes Polynom."""
    d = len(p) - 1
    if d == 0:
        return True
    if any(x <= 0 for x in p):
        return False
    H = [[(p[2 * j - i] if 0 <= 2 * j - i <= d else Fraction(0)) for j in range(1, d + 1)] for i in range(1, d + 1)]
    return _leading_pos(H)


def _hp_split(p):
    """Lage der Nullstellen eines reellen quadratfreien Polynoms zur imaginären Achse.

    Liefert ``("left", None)``, ``("marginal", g)`` mit g = Faktor der Achsennullstellen, oder ``("right", None)``.
    """
    p = _pmonic(p)
    if len(p) == 1:
        return "left", None
    g = _pgcd(p, _pneg(p))
    h, _ = _pdivmod(p, g)
    h = _pmonic(h)
    if len(h) > 1 and not _hurwitz_poly(h):
        return "right", None
    if len(g) == 1:
        return "left", None
    # g(x) = x^e · G(x²): alle Nullstellen von g liegen genau dann auf der Achse, wenn G nur negative Nullstellen hat
    core = g[:-1] if g[-1] == 0 else g
    G = core[0::2]
    if len(G) > 1 and _count_real(G, None, Fraction(0)) != len(G) - 1:
        return "right", None
    return "marginal", g


def _mobius(p):
    """q(s) = (1−s)^d · p((1+s)/(1−s)); bildet |x| < 1 auf Re s < 0 ab."""
    d = len(p) - 1
    up, down = [[Fraction(1)]], [[Fraction(1)]]
    for _ in range(d):
        up.append(_pmul(up[-1], [Fraction(1), Fraction(1)]))
        down.append(_pmul(down[-1], [Fraction(-1), Fraction(1)]))
    q = [Fraction(0)] * (d + 1)
    for k, a in enumerate(p):
        term = _pmul(up[d - k], down[k])
        for i, t in enumerate(term):
            q[i] = q[i] + a * t
    return _ptrim(q)


def _phi_table(limit):
    phi = list(range(limit + 1))
    for i in range(2, limit + 1):
        if phi[i] == i:
            for j in range(i, limit + 1, i):
                phi[j] -= phi[j] // i
    return phi


def _cyclotomic(d, memo):
    if d not in memo:
        p = [Fraction(1)] + [Fraction(0)] * (d - 1) + [Fraction(-1)]
        for e in range(1, d):
            if d % e == 0:
                p, _ = _pdivmod(p, _cyclotomic(e, memo))
        memo[d] = p
    return memo[d]


def _period_from_minpoly(mu):
    """Periode p (A^(p+1) = A) aus einem reellen Minimalpolynom, sonst None."""
    r = _pmonic(mu)
    if len(_pgcd(r, _pderiv(r))) > 1:
        return None
    if r[-1] == 0:
        r = r[:-1]
    if len(r) == 1:
        return 1
    if any(Fraction(x).denominator != 1 for x in r) or abs(r[-1]) != 1:
        return None
    limit = 2 * (len(r) - 1) ** 2 + 6
    phi = _phi_table(limit)
    memo, period = {}, 1
    for d in range(1, limit + 1):
        if len(r) == 1:
            break
        if phi[d] > len(r) - 1:
            continue
        q, rem = _pdivmod(r, _cyclotomic(d, memo))
        if _pzero(rem):
            r = _pmonic(q)
            period = period * d // math.gcd(period, d)
    return period if len(r) == 1 else None


# ---------------------------------------------------------------------------------------------- Prüfkontext
class _Ctx:
    """Eingabe mit Zwischenergebnissen; alle Prüfungen einer Analyse teilen sich einen Kontext."""

    def __init__(self, A, tol=None, budget=TIME_BUDGET):
        self.A, self.X = _parse(A)
        self.m, self.n = self.A.shape
        self.exact = self.X is not None
        self.W = self.X if self.exact else self.A
        self.is_real = not np.iscomplexobj(self.A)
        self.square = self.m == self.n
        self.tainted = False
        self.deadline = time.perf_counter() + budget
        self._memo = {}
        self.sv = None
        if min(self.m, self.n) <= SVD_MAX_DIM:
            try:
                self.sv = np.linalg.svd(self.A, compute_uv=False)
            except np.linalg.LinAlgError:
                self.sv = None
        nrm = float(self.sv[0]) if self.sv is not None else float(np.linalg.norm(self.A))
        if not math.isfinite(nrm):
            nrm = float(np.abs(self.A).max())
        self.norm2 = nrm
        self.xtol = 0.0                    # ausdrücklich übergebene Toleranz
        if tol is not None:
            tol = float(tol)
            if not math.isfinite(tol) or tol < 0:
                raise ValueError("tol muss endlich und nicht negativ sein")
            self.tol, self.etol, self.xtol = tol, tol, tol
        else:
            self.tol = max(self.m, self.n) * _EPS * nrm
            self.etol = 16.0 * self.tol
        self.ps = max(1.0, nrm)
        self.snapped = False
        if not self.exact and not self.is_real and float(np.abs(self.A.imag).max()) <= self.etol:
            self.A = self.A.real           # Imaginärteile im Rundungsrauschen: die Matrix gilt als reell
            self.W = self.A
            self.is_real = self.snapped = True
        self.I_, self.J_ = np.indices((self.m, self.n))
        if self.exact:
            self.nz = np.array(self.X != 0, dtype=bool)
        else:
            self.nz = np.abs(self.A) > self.etol

    # Zeit und Exaktheit
    def tick(self):
        if time.perf_counter() > self.deadline:
            raise _OutOfBudget()

    def taint(self):
        self.tainted = True

    # Vergleiche
    def is0(self, B, scale=1.0):
        if B.size == 0:
            return True
        if B.dtype == object:
            return bool(np.all(B == 0))
        return float(np.abs(B).max()) <= self.etol * scale

    def eq(self, B, C, scale=1.0):
        return self.is0(B - C, scale)

    def peq(self, factors, C=None, other=None):
        """Produkt(factors) = C oder = Produkt(other).

        In Gleitkomma gilt die eintragsweise Rundungsschranke |fl(AB) − AB| ≤ k·eps·|A||B|: So bleibt die Prüfung
        auch bei grosser Norm scharf (eine Schranke über ‖A‖² würde dort fast alles als gleich durchwinken).
        """
        def prod(fs):
            P = fs[0]
            for f in fs[1:]:
                P = P @ f
            return P
        P = prod(factors)
        Q = prod(other) if other is not None else C
        if self.exact:
            return bool(np.all(P == Q))
        E = prod([np.abs(f) for f in factors])
        if other is not None:
            E = E + prod([np.abs(f) for f in other])
        return bool(np.all(np.abs(P - Q) <= self.etol + 16.0 * max(self.m, self.n) * _EPS * E))

    def rel_eq(self, u, v):
        """Eintragsweise Gleichheit relativ zur Grösse der Einträge."""
        if self.exact:
            return bool(np.all(u == v))
        k = 16.0 * max(self.m, self.n) * _EPS
        return bool(np.all(np.abs(u - v) <= k * (np.abs(u) + np.abs(v)) + self.xtol))

    def sc(self, x, y, scale=1.0):
        if self.exact:
            return x == y
        return abs(x - y) <= self.etol * scale

    def gt(self, x, y=0):
        return x > y if self.exact else x - y > self.etol

    def ge(self, x, y=0):
        return x >= y if self.exact else x - y >= -self.etol

    @property
    def Id(self):
        if "I" not in self._memo:
            self._memo["I"] = _obj_eye(self.n) if self.exact else np.eye(self.n)
        return self._memo["I"]

    @property
    def H(self):
        if "H" not in self._memo:
            self._memo["H"] = np.conj(self.W).T
        return self._memo["H"]

    @property
    def T(self):
        return self.W.T

    @property
    def pos(self):
        if "pos" not in self._memo:
            self._memo["pos"] = np.array(self.X > 0, dtype=bool) if self.exact else self.A > self.etol
        return self._memo["pos"]

    @property
    def neg(self):
        if "neg" not in self._memo:
            self._memo["neg"] = np.array(self.X < 0, dtype=bool) if self.exact else self.A < -self.etol
        return self._memo["neg"]

    def pw(self, k):
        """W^k (k ≥ 1), zwischengespeichert."""
        key = ("pw", k)
        if key not in self._memo:
            self._memo[key] = self.W if k == 1 else self.pw(k - 1) @ self.W
        return self._memo[key]

    def bw(self):
        """Untere und obere Bandbreite (p, q)."""
        if "bw" not in self._memo:
            if self.nz.any():
                d = (self.I_ - self.J_)[self.nz]
                self._memo["bw"] = (max(0, int(d.max())), max(0, int(-d.min())))
            else:
                self._memo["bw"] = (0, 0)
        return self._memo["bw"]

    def scaled(self):
        """Ganzzahlige Matrix Z = L·A mit dem kgV L aller Nenner."""
        if "Z" not in self._memo:
            L = 1
            for x in self.X.flat:
                for v in ((x.re, x.im) if isinstance(x, _GQ) else (x,)):
                    if isinstance(v, Fraction):
                        L = L * v.denominator // math.gcd(L, v.denominator)
            Z = np.empty(self.X.shape, dtype=object)
            for idx, x in np.ndenumerate(self.X):
                Z[idx] = _gq(int(x.re * L), int(x.im * L)) if isinstance(x, _GQ) else int(x * L)
            self._memo["Z"] = (Z, L)
        return self._memo["Z"]

    # Rang und Determinante
    def _rank_det(self):
        if "rd" not in self._memo:
            r, d, ok = None, None, False
            if self.exact:
                Z, L = self.scaled()
                try:
                    r, dz = _bareiss(Z.tolist(), self)
                    ok = True
                    if self.square:
                        d = _quo(dz, L ** self.n)
                except _OutOfBudget:
                    r = None
            if not ok and self.sv is not None:
                r = int((self.sv > self.tol).sum())
            self._memo["rd"] = (r, d, ok)
        return self._memo["rd"]

    def rank(self):
        r, _, ok = self._rank_det()
        if self.exact and not ok:
            self.taint()
        if r is None:
            raise _TooLarge()
        return r

    def det_exact(self):
        """Exakte Determinante oder None."""
        if not self.square or not self.exact:
            return None
        _, d, ok = self._rank_det()
        return d if ok else None

    def det_value(self):
        """Determinante: exakt, sonst Gleitkomma (kann unendlich sein)."""
        d = self.det_exact()
        if d is not None:
            return d
        if self.exact:
            self.taint()
        if self.n > SVD_MAX_DIM:
            raise _TooLarge()
        v = np.linalg.det(self.A)
        return complex(v) if np.iscomplexobj(v) else float(v)

    def rank_of(self, B):
        """Rang einer abgeleiteten Matrix im selben Zahlmodus."""
        if B.dtype == object:
            try:
                Lx = 1
                for x in B.flat:
                    for v in ((x.re, x.im) if isinstance(x, _GQ) else (x,)):
                        if isinstance(v, Fraction):
                            Lx = Lx * v.denominator // math.gcd(Lx, v.denominator)
                rows = [[(_gq(int(x.re * Lx), int(x.im * Lx)) if isinstance(x, _GQ) else int(x * Lx)) for x in r]
                        for r in B.tolist()]
                return _bareiss(rows, self)[0]
            except _OutOfBudget:
                self.taint()
                B = np.array([[complex(x) for x in r] for r in B.tolist()])
                if not B.imag.any():
                    B = B.real
        if min(B.shape) > SVD_MAX_DIM:
            raise _TooLarge()
        s = np.linalg.svd(B, compute_uv=False)
        return int((s > max(max(B.shape) * _EPS * float(s[0]), self.tol)).sum()) if s[0] > 0 else 0

    # Exakte Polynome
    def chi(self):
        if "chi" not in self._memo:
            p = None
            if self.exact and self.square and self.n <= CHARPOLY_MAX_N:
                try:
                    Z, L = self.scaled()
                    cs = _fl_charpoly(Z, self)
                    p = [_F(_quo(x, L ** k)) for k, x in enumerate(cs)]
                except _OutOfBudget:
                    p = None
            self._memo["chi"] = p
        p = self._memo["chi"]
        if p is None and self.exact:
            self.taint()
        return p

    def mu(self):
        if "mu" not in self._memo:
            p = None
            if self.exact and self.square and self.n <= CHARPOLY_MAX_N:
                try:
                    Z, L = self.scaled()
                    p = _krylov_minpoly(Z, L, self)
                except _OutOfBudget:
                    p = None
            self._memo["mu"] = p
        p = self._memo["mu"]
        if p is None and self.exact:
            self.taint()
        return p

    def real_polys(self):
        """(χ, μ) mit reellen Koeffizienten; komplexe A werden über A ⊕ conj(A) eingebettet."""
        chi, mu = self.chi(), self.mu()
        if chi is None or mu is None:
            return None, None
        if _preal(chi) and _preal(mu):
            return chi, mu
        key = "rp"
        if key not in self._memo:
            cc, mc = _pconj(chi), _pconj(mu)
            rchi = _pmul(chi, cc)
            g = _pgcd(mu, mc)
            rmu, _ = _pdivmod(_pmul(mu, mc), g)
            self._memo[key] = (_pmonic(rchi), _pmonic(rmu))
        return self._memo[key]

    def exact_stab(self):
        """Exakte Lage des Spektrums zu Achse und Einheitskreis (dict) oder None."""
        if "stab" not in self._memo:
            out = None
            try:
                chi, mu = self.real_polys()
                if chi is not None:
                    self.tick()
                    out = self._stab_from(chi, mu)
            except _OutOfBudget:
                out = None
            self._memo["stab"] = out
        if self._memo["stab"] is None and self.exact:
            self.taint()
        return self._memo["stab"]

    @staticmethod
    def _semisimple(mu, g):
        q, r = _pdivmod(mu, g)
        return _pzero(r) and len(_pgcd(q, g)) == 1

    def _stab_from(self, chi, mu):
        s = _psqfree(chi)
        self.tick()
        kind, g = _hp_split(s)
        pos_kind, _ = _hp_split(_pmonic(_pneg(s)))
        marginal = kind == "marginal" and self._semisimple(mu, g)
        self.tick()
        m1 = _peval(s, Fraction(-1)) == 0
        s2 = _pdivmod(s, [Fraction(1), Fraction(1)])[0] if m1 else s
        if len(s2) == 1:
            kind2, g2 = "left", None
        else:
            kind2, g2 = _hp_split(_pmonic(_mobius(s2)))
        ok = True
        if m1:
            mu2, _ = _pdivmod(mu, [Fraction(1), Fraction(1)])
            ok = _peval(mu2, Fraction(-1)) != 0
        else:
            mu2 = mu
        if kind2 == "marginal":
            ok = ok and self._semisimple(_pmonic(_mobius(_pmonic(mu2))), g2)
        on_circle = m1 or kind2 == "marginal"
        return {"hurwitz": kind == "left", "positive": pos_kind == "left", "marginal": marginal,
                "schur": kind2 == "left" and not m1,
                "marginal_schur": kind2 in ("left", "marginal") and on_circle and ok}

    # Numerisches Spektrum
    def eigs(self):
        return self.spec()[0]

    def spec(self):
        """(Eigenwerte, defektiv?, Bandbreite für Vergleiche)."""
        if "spec" not in self._memo:
            if self.n > SPECTRAL_MAX_N:
                raise _TooLarge()
            n, nrm = self.n, self.norm2
            floor = max(100.0 * self.tol, 100.0 * n * _EPS * nrm)
            if nrm == 0:
                self._memo["spec"] = (np.zeros(n, dtype=complex), False, 0.0)
            else:
                w, V = np.linalg.eig(self.A)
                w = np.asarray(w, dtype=complex)
                normal = float(np.abs(self.A @ self.A.conj().T - self.A.conj().T @ self.A).max()) <= floor * nrm
                defective, band = False, floor
                if n >= 2 and not normal:
                    cv = float(np.linalg.cond(V))
                    if not math.isfinite(cv) or cv > 1e7:
                        puiseux = (n * _EPS) ** (1.0 / n) * nrm
                        d = np.abs(w[:, None] - w[None, :]) + np.eye(n) * (2 * puiseux + 1)
                        if float(d.min()) < puiseux:
                            defective, band = True, max(floor, puiseux)
                self._memo["spec"] = (w, defective, band)
        return self._memo["spec"]

    def gm(self, lam):
        """Geometrische Vielfachheit von lam (numerisch)."""
        B = self.A - lam * np.eye(self.n)
        s = np.linalg.svd(B, compute_uv=False)
        return int((s <= max(100.0 * self.tol, 1000.0 * self.n * _EPS * self.norm2)).sum())

    def num_semisimple(self, on):
        """Sind alle Eigenwerte in der Maske ``on`` halbeinfach?"""
        w, _, band = self.spec()
        if int(np.count_nonzero(on)) > 64:
            raise _TooLarge()
        for i in np.flatnonzero(on):
            alg = int((np.abs(w - w[i]) <= max(band, 1e-300)).sum())
            if self.gm(w[i]) < alg:
                return False
        return True

    def real_part(self):
        return self.A.real if np.iscomplexobj(self.A) else self.A


# ---------------------------------------------------------------------------------------------- Texthilfen
def _fmt(x):
    if isinstance(x, str):
        return x
    if isinstance(x, (bool, np.bool_)):
        return str(bool(x))
    if isinstance(x, _GQ):
        return "%s%s%si" % (_fmt(x.re), "+" if x.im > 0 else "−", _fmt(abs(x.im)))
    if isinstance(x, Fraction):
        if x.denominator == 1:
            return _fmt(x.numerator)
        s = "%d/%d" % (x.numerator, x.denominator)
        return s if len(s) <= 21 else "%.6g" % float(x)
    if isinstance(x, (int, np.integer)):
        s = str(int(x))
        return s if len(s) <= 16 else "%.6g" % float(x)
    if isinstance(x, (complex, np.complexfloating)):
        x = complex(x)
        if x.imag == 0:
            return _fmt(x.real)
        return "%.6g%s%.6gi" % (x.real, "+" if x.imag > 0 else "−", abs(x.imag))
    return "%.6g" % float(x)


def _D(de, en, *args):
    a = [_fmt(x) for x in args]
    b = [s.replace(".", ",") for s in a]
    return de.format(*b), en.format(*a)


def _R(state, de="", en="", *args):
    d, e = _D(de, en, *args) if args else (de, en)
    return state, d, e


_CHECKS: dict = {}


def _reg(*ids):
    def deco(fn):
        for i in ids:
            _CHECKS[i] = fn
        return fn
    return deco


def _out(state, de="", en="", exact=True):
    return {"state": state, "detail_de": de, "detail_en": en, "exact": bool(exact)}


def _run(c, pid):
    meta = _META[pid]
    if meta["needs"] == "square" and not c.square:
        return _out("na", "nur für quadratische Matrizen definiert", "defined for square matrices only")
    c.tainted = False
    try:
        r = _CHECKS[pid](c)
    except _TooLarge:
        return _out("unknown", "über der Grössengrenze dieser Prüfung", "above the size limit of this check", False)
    except _OutOfBudget:
        return _out("unknown", "Zeitbudget der exakten Rechnung aufgebraucht", "exact computation budget used up", False)
    except (np.linalg.LinAlgError, OverflowError, FloatingPointError, ZeroDivisionError):
        return _out("unknown", "numerisch nicht entscheidbar", "not decidable numerically", False)
    if isinstance(r, (bool, np.bool_)):
        r = (bool(r), "", "")
    state, de, en = r[0], r[1], r[2]
    if isinstance(state, (bool, np.bool_)):
        state = "yes" if state else "no"
    if state == "na":
        return _out("na", de, en, True)
    if state == "unknown":
        return _out("unknown", de, en, False)
    exact = r[3] if len(r) > 3 else (c.exact and not c.tainted)
    return _out(state, de, en, exact)


def _get(c, pid):
    key = ("r", pid)
    if key not in c._memo:
        saved = c.tainted
        c._memo[key] = _run(c, pid)
        c.tainted = saved
    res = c._memo[key]
    if not res["exact"]:
        c.taint()
    return res


def _yes(c, pid):
    st = _get(c, pid)["state"]
    if st == "unknown":
        raise _TooLarge()
    return st == "yes"


# ---------------------------------------------------------------------------------------------- Form
_CHECKS["square"] = lambda c: (c.m == c.n, *_D("{}×{}", "{}x{}", c.m, c.n), True)
_CHECKS["rectangular"] = lambda c: (c.m != c.n, *_D("{}×{}", "{}x{}", c.m, c.n), True)
_CHECKS["row_vector"] = lambda c: (c.m == 1, "", "", True)
_CHECKS["column_vector"] = lambda c: (c.n == 1, "", "", True)
_CHECKS["one_by_one"] = lambda c: (c.m == 1 and c.n == 1, "", "", True)


# ---------------------------------------------------------------------------------------------- Muster
def _offdiag0(c):
    return not (c.nz & (c.I_ != c.J_)).any()


def _diag_all(c, v):
    return all(c.sc(x, v) for x in np.diag(c.W))


def _band_ok(c, p, q):
    lo, up = c.bw()
    return lo <= p and up <= q


def _bw_detail(c):
    return _D("Bandbreiten p = {}, q = {}", "bandwidths p = {}, q = {}", *c.bw())


_CHECKS["zero"] = lambda c: not c.nz.any()
_CHECKS["identity"] = lambda c: c.eq(c.W, c.Id)
_CHECKS["diagonal"] = lambda c: _offdiag0(c)
_CHECKS["upper_triangular"] = lambda c: c.bw()[0] == 0
_CHECKS["lower_triangular"] = lambda c: c.bw()[1] == 0
_CHECKS["upper_trapezoidal"] = lambda c: c.bw()[0] == 0
_CHECKS["lower_trapezoidal"] = lambda c: c.bw()[1] == 0
_CHECKS["strictly_upper"] = lambda c: not (c.nz & (c.I_ >= c.J_)).any()
_CHECKS["strictly_lower"] = lambda c: not (c.nz & (c.I_ <= c.J_)).any()
_CHECKS["unit_upper"] = lambda c: c.bw()[0] == 0 and _diag_all(c, 1)
_CHECKS["unit_lower"] = lambda c: c.bw()[1] == 0 and _diag_all(c, 1)
_CHECKS["bidiagonal_upper"] = lambda c: _band_ok(c, 0, 1)
_CHECKS["bidiagonal_lower"] = lambda c: _band_ok(c, 1, 0)
_CHECKS["upper_hessenberg"] = lambda c: c.bw()[0] <= 1
_CHECKS["lower_hessenberg"] = lambda c: c.bw()[1] <= 1
_CHECKS["antidiagonal"] = lambda c: not (c.nz & (c.I_ + c.J_ != c.n - 1)).any()
_CHECKS["hollow"] = lambda c: _diag_all(c, 0)


@_reg("scalar")
def _c_scalar(c):
    if not _offdiag0(c):
        return False
    d = np.diag(c.W)
    if all(c.sc(x, d[0]) for x in d):
        return _R(True, "c = {}", "c = {}", d[0])
    return False


@_reg("tridiagonal")
def _c_tri(c):
    return (_band_ok(c, 1, 1), *_bw_detail(c))


@_reg("pentadiagonal")
def _c_penta(c):
    return (_band_ok(c, 2, 2), *_bw_detail(c))


@_reg("banded")
def _c_banded(c):
    p, q = c.bw()
    return (p <= max(1, c.m - 2) and q <= max(1, c.n - 2), *_bw_detail(c))


@_reg("block_diagonal")
def _c_blocks(c):
    sizes, start = [], 0
    for k in range(1, c.n):
        if not c.nz[:k, k:].any() and not c.nz[k:, :k].any():
            sizes.append(k - start)
            start = k
    sizes.append(c.n - start)
    if len(sizes) < 2:
        return False
    t = ", ".join(str(s) for s in sizes)
    return _R(True, "Blockgrössen {}", "block sizes {}", t)


@_reg("arrowhead")
def _c_arrow(c):
    n = c.n
    off = c.nz & (c.I_ != c.J_)
    if not (off & ~((c.I_ == n - 1) | (c.J_ == n - 1))).any():
        return _R(True, "Rand unten rechts", "border at bottom right")
    if not (off & ~((c.I_ == 0) | (c.J_ == 0))).any():
        return _R(True, "Rand oben links", "border at top left")
    return False


def _pivots(c):
    return [(int(np.flatnonzero(r)[0]) if r.any() else None) for r in c.nz]


@_reg("row_echelon")
def _c_ref(c):
    last, seen_zero = -1, False
    for p in _pivots(c):
        if p is None:
            seen_zero = True
        elif seen_zero or p <= last:
            return False
        else:
            last = p
    return True


@_reg("reduced_row_echelon")
def _c_rref(c):
    if not _yes(c, "row_echelon"):
        return False
    for i, p in enumerate(_pivots(c)):
        if p is None:
            continue
        if not c.sc(c.W[i, p], 1) or int(c.nz[:, p].sum()) != 1:
            return False
    return True


@_reg("jordan_block")
def _c_jblock(c):
    if not _band_ok(c, 0, 1):
        return False
    d = np.diag(c.W)
    if not all(c.sc(x, d[0]) for x in d):
        return False
    if c.n > 1 and not all(c.sc(x, 1) for x in np.diag(c.W, 1)):
        return False
    return _R(True, "λ = {}, Grösse {}", "lambda = {}, size {}", d[0], c.n)


@_reg("jordan_form")
def _c_jform(c):
    if not _band_ok(c, 0, 1):
        return False
    d, sup = np.diag(c.W), np.diag(c.W, 1)
    sizes, cur = [], 1
    for i, s in enumerate(sup):
        if c.sc(s, 1):
            if not c.sc(d[i], d[i + 1]):
                return False
            cur += 1
        elif c.sc(s, 0):
            sizes.append(cur)
            cur = 1
        else:
            return False
    sizes.append(cur)
    t = ", ".join(str(s) for s in sizes)
    return _R(True, "Blockgrössen {}", "block sizes {}", t)


# ---------------------------------------------------------------------------------------------- Symmetrie
_CHECKS["symmetric"] = lambda c: c.eq(c.W, c.T)
_CHECKS["skew_symmetric"] = lambda c: c.eq(c.W, -c.T)
_CHECKS["hermitian"] = lambda c: c.eq(c.W, c.H)
_CHECKS["skew_hermitian"] = lambda c: c.eq(c.W, -c.H)
_CHECKS["persymmetric"] = lambda c: c.eq(c.W, c.T[::-1, ::-1])
_CHECKS["centrosymmetric"] = lambda c: c.eq(c.W, c.W[::-1, ::-1])
_CHECKS["skew_centrosymmetric"] = lambda c: c.eq(c.W, -c.W[::-1, ::-1])
_CHECKS["bisymmetric"] = lambda c: _yes(c, "symmetric") and _yes(c, "persymmetric")


# ---------------------------------------------------------------------------------------------- Strukturiert
_CHECKS["toeplitz"] = lambda c: c.eq(c.W[1:, 1:], c.W[:-1, :-1])
_CHECKS["hankel"] = lambda c: c.eq(c.W[1:, :-1], c.W[:-1, 1:])
_CHECKS["circulant"] = lambda c: c.eq(c.W, c.W[0, (c.J_ - c.I_) % c.n])
_CHECKS["anticirculant"] = lambda c: c.eq(c.W, c.W[0, (c.I_ + c.J_) % c.n])


@_reg("skew_circulant")
def _c_skewcirc(c):
    sign = np.where(c.J_ >= c.I_, 1, -1).astype(object)     # Python-Ints, damit Fraction exakt bleibt
    return c.eq(c.W, c.W[0, (c.J_ - c.I_) % c.n] * sign)


def _vand_rows(c, M):
    if M.shape[1] < 2 or not all(c.sc(v, 1) for v in M[:, 0]):
        return None
    x = M[:, 1]
    for k in range(2, M.shape[1]):
        if not c.rel_eq(M[:, k], M[:, k - 1] * x):
            return None
    return x


@_reg("vandermonde")
def _c_vander(c):
    forms = [(c.W, "Zeilen, aufsteigend", "rows, ascending"), (c.W[:, ::-1], "Zeilen, absteigend", "rows, descending"),
             (c.W.T, "Spalten, aufsteigend", "columns, ascending"),
             (c.W.T[:, ::-1], "Spalten, absteigend", "columns, descending")]
    for M, de, en in forms:
        x = _vand_rows(c, M)
        if x is not None:
            nodes = ", ".join(_fmt(v) for v in list(x)[:8]) + (" …" if len(x) > 8 else "")
            return True, "%s; Knoten %s" % (de, nodes.replace(".", ",")), "%s; nodes %s" % (en, nodes)
    return False


@_reg("cauchy")
def _c_cauchy(c):
    if not c.nz.all():
        return False
    if c.exact:
        b = np.empty(c.X.shape, dtype=object)
        for idx, x in np.ndenumerate(c.X):
            b[idx] = Fraction(1) / x
        res = b - b[:, 0][:, None] - b[0, :][None, :] + b[0, 0]
        if not bool(np.all(res == 0)):
            return False
        xs, ys = list(b[:, 0]), list(b[0, :])
        return all(xs[i] != xs[j] for i in range(len(xs)) for j in range(i)) and \
            all(ys[i] != ys[j] for i in range(len(ys)) for j in range(i))
    b = 1.0 / c.A
    t = 1000.0 * _EPS * max(c.m, c.n) * float(np.abs(b).max())
    res = b - b[:, 0][:, None] - b[0, :][None, :] + b[0, 0]
    if float(np.abs(res).max()) > t:
        return False
    xs, ys = b[:, 0], b[0, :]
    dx = np.abs(xs[:, None] - xs[None, :]) + np.eye(len(xs)) * (2 * t + 1)
    dy = np.abs(ys[:, None] - ys[None, :]) + np.eye(len(ys)) * (2 * t + 1)
    return float(dx.min()) > t and float(dy.min()) > t


@_reg("hilbert")
def _c_hilbert(c):
    n = c.n
    if c.exact:
        return all(c.X[i, j] == Fraction(1, i + j + 1) for i in range(n) for j in range(n))
    return c.is0(c.A - 1.0 / (c.I_ + c.J_ + 1))


@_reg("companion")
def _c_companion(c):
    n = c.n
    if n == 1:
        return _R(True, "1×1", "1x1")
    sub, sup = c.I_ == c.J_ + 1, c.J_ == c.I_ + 1
    forms = [(sub, c.J_ == n - 1, "Einsen unter der Diagonale, letzte Spalte frei", "ones below the diagonal, last column free"),
             (sup, c.I_ == n - 1, "Einsen über der Diagonale, letzte Zeile frei", "ones above the diagonal, last row free"),
             (sub, c.I_ == 0, "Einsen unter der Diagonale, erste Zeile frei", "ones below the diagonal, first row free"),
             (sup, c.J_ == 0, "Einsen über der Diagonale, erste Spalte frei", "ones above the diagonal, first column free")]
    for line, free, de, en in forms:
        if (c.nz & ~(line | free)).any():
            continue
        if all(c.sc(v, 1) for v in c.W[line]):
            return _R(True, de, en)
    return False


def _trace(c):
    t = 0
    for x in np.diag(c.W):
        t = t + x
    return t


@_reg("householder")
def _c_householder(c):
    if not c.eq(c.W, c.H) or not c.peq([c.W, c.W], c.Id):
        return False
    return bool(c.sc(_trace(c), c.n - 2))


@_reg("givens")
def _c_givens(c):
    if c.n < 2:
        return False
    D = c.W - c.Id
    mask = np.array(D != 0, dtype=bool) if c.exact else np.abs(D) > c.etol
    idx = np.flatnonzero(mask.any(axis=0) | mask.any(axis=1))
    if idx.size != 2:
        return False
    i, k = int(idx[0]), int(idx[1])
    a, b, g, d = c.W[i, i], c.W[i, k], c.W[k, i], c.W[k, k]
    if isinstance(a, _GQ) or isinstance(d, _GQ):
        return False
    if not c.exact and (abs(np.imag(a)) > c.etol or abs(np.imag(d)) > c.etol):
        return False
    cb = b.conjugate()
    if not c.sc(a, d) or not c.sc(g, -cb) or not c.sc(a * a + b * cb, 1):
        return False
    th = math.degrees(math.atan2(abs(complex(b)), float(np.real(complex(a)))))
    return _R(True, "Ebene ({}, {}), Winkel {}°", "plane ({}, {}), angle {} deg", i + 1, k + 1, th)


def _is_binary(c):
    if c.exact:
        return all(x == 0 or x == 1 for x in c.X.flat)
    return bool(np.all((np.abs(c.A) <= c.etol) | (np.abs(c.A - 1) <= c.etol)))


@_reg("permutation")
def _c_perm(c):
    if not _is_binary(c) or not (c.nz.sum(axis=0) == 1).all() or not (c.nz.sum(axis=1) == 1).all():
        return False
    target = [int(np.flatnonzero(r)[0]) for r in c.nz]
    seen, cycles = [False] * c.n, []
    for s in range(c.n):
        if not seen[s]:
            ln, t = 0, s
            while not seen[t]:
                seen[t] = True
                t = target[t]
                ln += 1
            cycles.append(ln)
    sgn = -1 if sum(x - 1 for x in cycles) % 2 else 1
    t = ", ".join(str(x) for x in sorted(cycles, reverse=True))
    return _R(True, "Zykeltyp ({}), Signum {}", "cycle type ({}), sign {}", t, sgn)


@_reg("signature")
def _c_signature(c):
    if not _offdiag0(c):
        return False
    return all(c.sc(x, 1) or c.sc(x, -1) for x in np.diag(c.W))


_CHECKS["monomial"] = lambda c: bool((c.nz.sum(axis=0) == 1).all() and (c.nz.sum(axis=1) == 1).all())


@_reg("elementary")
def _c_elementary(c):
    D = c.W - c.Id
    mask = np.array(D != 0, dtype=bool) if c.exact else np.abs(D) > c.etol
    pos = np.argwhere(mask)
    if len(pos) == 1:
        i, j = int(pos[0][0]), int(pos[0][1])
        if i != j:
            return _R(True, "Addition: Zeile {} + c·Zeile {}", "addition: row {} + c row {}", i + 1, j + 1)
        if c.nz[i, i]:
            return _R(True, "Skalierung von Zeile {}", "scaling of row {}", i + 1)
        return False
    if len(pos) == 4:
        rows = sorted({int(p[0]) for p in pos})
        if len(rows) == 2:
            i, k = rows
            if {(int(p[0]), int(p[1])) for p in pos} == {(i, i), (k, k), (i, k), (k, i)} and \
                    c.sc(c.W[i, i], 0) and c.sc(c.W[k, k], 0) and c.sc(c.W[i, k], 1) and c.sc(c.W[k, i], 1):
                return _R(True, "Vertauschung der Zeilen {} und {}", "swap of rows {} and {}", i + 1, k + 1)
    return False


def _plus_minus(c):
    if not c.is_real:
        return False
    if c.exact:
        return all(x == 1 or x == -1 for x in c.X.flat)
    return bool(np.all(np.abs(np.abs(c.A) - 1) <= c.etol))


@_reg("hadamard")
def _c_hadamard(c):
    if not _plus_minus(c):
        return False
    return c.peq([c.W, c.T], c.Id * c.n)


@_reg("conference")
def _c_conference(c):
    n = c.n
    if n < 2 or not c.is_real or not _diag_all(c, 0):
        return False
    off = c.W[c.I_ != c.J_]
    if c.exact:
        if not all(x == 1 or x == -1 for x in off):
            return False
    elif not np.all(np.abs(np.abs(off) - 1) <= c.etol):
        return False
    return c.peq([c.T, c.W], c.Id * (n - 1))


@_reg("monge")
def _c_monge(c):
    if c.m < 2 or c.n < 2:
        return _R("na", "erst ab 2 Zeilen und 2 Spalten definiert", "requires at least 2 rows and 2 columns")
    if not c.is_real:
        return _R(False, "nur für reelle Matrizen", "real matrices only")
    W = c.W
    D = W[:-1, :-1] + W[1:, 1:] - W[:-1, 1:] - W[1:, :-1]
    if c.exact:
        return bool(np.all(D <= 0))
    return float(D.max()) <= c.etol


# ---------------------------------------------------------------------------------------------- Einträge
@_reg("real")
def _c_real(c):
    return c.is_real, "", "", not c.snapped


@_reg("nonreal")
def _c_nonreal(c):
    return not c.is_real, "", "", not c.snapped


def _int_cell(x):
    return isinstance(x, int) or (isinstance(x, Fraction) and x.denominator == 1)


@_reg("integer")
def _c_integer(c):
    if not c.is_real:
        return False
    if c.exact:
        return all(_int_cell(x) for x in c.X.flat)
    return bool(np.all(np.abs(c.A - np.round(c.A)) <= c.etol))


@_reg("gaussian_integer")
def _c_gaussint(c):
    if c.exact:
        return all((_int_cell(x.re) and _int_cell(x.im)) if isinstance(x, _GQ) else _int_cell(x) for x in c.X.flat)
    return bool(np.all(np.abs(c.A - (np.round(c.A.real) + 1j * np.round(np.imag(c.A)))) <= c.etol))


_CHECKS["binary"] = lambda c: _is_binary(c)


def _nonneg(c):
    return c.is_real and not c.neg.any()


_CHECKS["nonnegative"] = lambda c: _nonneg(c)
_CHECKS["positive"] = lambda c: c.is_real and bool(c.pos.all())


def _sums1(c, axis):
    return all(c.sc(s, 1, max(1, c.n) ** 0.5) for s in c.W.sum(axis=axis))


_CHECKS["row_stochastic"] = lambda c: _nonneg(c) and _sums1(c, 1)
_CHECKS["col_stochastic"] = lambda c: _nonneg(c) and _sums1(c, 0)
_CHECKS["doubly_stochastic"] = lambda c: _nonneg(c) and _sums1(c, 1) and _sums1(c, 0)


@_reg("substochastic")
def _c_substoch(c):
    if not _nonneg(c):
        return False
    return all(c.ge(1, s) for s in c.W.sum(axis=1))


_CHECKS["z_matrix"] = lambda c: c.is_real and not (c.pos & (c.I_ != c.J_)).any()
_CHECKS["metzler"] = lambda c: c.is_real and not (c.neg & (c.I_ != c.J_)).any()


def _components(nz):
    """Zusammenhangskomponenten des ungerichteten Graphen von nz."""
    n = nz.shape[0]
    sym = nz | nz.T
    seen = np.zeros(n, dtype=bool)
    count = 0
    for s in range(n):
        if seen[s]:
            continue
        count += 1
        stack = [s]
        seen[s] = True
        while stack:
            u = stack.pop()
            for v in np.flatnonzero(sym[u] & ~seen):
                seen[v] = True
                stack.append(int(v))
    return count


@_reg("graph_laplacian")
def _c_laplacian(c):
    if not c.is_real or not _yes(c, "symmetric") or not _yes(c, "z_matrix"):
        return False
    if not all(c.sc(s, 0, max(1, c.n) ** 0.5) for s in c.W.sum(axis=1)):
        return False
    return _R(True, "{} Zusammenhangskomponente(n)", "{} connected component(s)", _components(c.nz))


_CHECKS["adjacency"] = lambda c: _is_binary(c) and _yes(c, "symmetric") and _diag_all(c, 0)


@_reg("distance_matrix")
def _c_distance(c):
    if not c.is_real or not _yes(c, "symmetric") or not _diag_all(c, 0):
        return False
    if not (c.pos | (c.I_ == c.J_)).all():
        return False
    if c.n > SPECTRAL_MAX_N:
        raise _TooLarge()
    W = c.W
    for j in range(c.n):
        S = W[:, j][:, None] + W[j, :][None, :]
        if c.exact:
            if np.any(W > S):
                return False
        elif float((W - S).max()) > c.etol:
            return False
    return True


def _inertia_from_poly(p):
    """(positiv, negativ, null) eines reellwurzeligen normierten Polynoms (Descartes ist hier exakt)."""
    z = 0
    q = list(p)
    while len(q) > 1 and q[-1] == 0:
        q.pop()
        z += 1
    return _sign_changes(q), _sign_changes(_pneg(q)), z


@_reg("euclidean_distance")
def _c_edm(c):
    if not c.is_real or not _yes(c, "symmetric") or not _diag_all(c, 0) or c.neg.any():
        return False
    n = c.n
    pos, neg = None, None
    if c.exact and n <= CHARPOLY_MAX_N:
        Z, _ = c.scaled()
        J = _obj_eye(n) * n
        for i in range(n):
            for j in range(n):
                J[i, j] = J[i, j] - 1
        M = -(J @ Z @ J)
        try:
            pos, neg, _ = _inertia_from_poly([_F(x) for x in _fl_charpoly(M, c)])
        except _OutOfBudget:
            pos = None
    if pos is None:
        if c.exact:
            c.taint()
        if n > SPECTRAL_MAX_N:
            raise _TooLarge()
        J = np.eye(n) - np.ones((n, n)) / n
        ev = np.linalg.eigvalsh(-0.5 * (J @ c.A @ J))
        thr = max(c.etol, n * _EPS * float(np.abs(ev).max()))
        pos, neg = int((ev > thr).sum()), int((ev < -thr).sum())
    if neg:
        return False
    return _R(True, "Einbettungsdimension {}", "embedding dimension {}", pos)


# ---------------------------------------------------------------------------------------------- Rang
def _rank_txt(c):
    r = c.rank()
    return _D("Rang {}", "rank {}", r)


@_reg("regular")
def _c_regular(c):
    r = c.rank()
    if r != c.n:
        return (False, *_D("Rang {} < {}", "rank {} < {}", r, c.n))
    d = c.det_exact()
    if d is not None:
        return _R(True, "det = {}", "det = {}", d)
    return True


@_reg("singular")
def _c_singular(c):
    r = c.rank()
    if r == c.n:
        return False
    if c.exact and not c.tainted:
        return (True, *_D("Rang {} < {}, det = 0", "rank {} < {}, det = 0", r, c.n))
    s = float(c.sv[-1]) if c.sv is not None else float("nan")
    return (True, *_D("numerisch singulär: σ_min = {} ≤ tol = {}, nicht exakt entschieden",
                      "numerically singular: sigma_min = {} <= tol = {}, not decided exactly", s, c.tol))


_CHECKS["full_rank"] = lambda c: (c.rank() == min(c.m, c.n), *_rank_txt(c))
_CHECKS["full_row_rank"] = lambda c: (c.rank() == c.m, *_rank_txt(c))
_CHECKS["full_col_rank"] = lambda c: (c.rank() == c.n, *_rank_txt(c))
_CHECKS["rank_deficient"] = lambda c: (c.rank() < min(c.m, c.n), *_rank_txt(c))
_CHECKS["rank_one"] = lambda c: (c.rank() == 1, *_rank_txt(c))


@_reg("unimodular")
def _c_unimodular(c):
    if not _yes(c, "integer"):
        return False
    d = c.det_value()
    if c.exact and not isinstance(d, float):
        return (d == 1 or d == -1, *_D("det = {}", "det = {}", d))
    return bool(abs(abs(d) - 1) <= c.etol * c.ps)


_ILL = 1.0 / math.sqrt(_EPS)


def _cond(c):
    if c.sv is None:
        raise _TooLarge()
    s0, s1 = float(c.sv[0]), float(c.sv[-1])
    if s1 <= 0 or s0 <= 0:
        return math.inf
    return s0 / s1


@_reg("ill_conditioned")
def _c_illcond(c):
    if c.exact and c.rank() < min(c.m, c.n):
        return _R(True, "rangdefizient, κ₂ = ∞", "rank deficient, kappa_2 = infinity")
    k = _cond(c)
    c.taint()
    if not math.isfinite(k):
        return _R(True, "κ₂ = ∞", "kappa_2 = infinity")
    return (k >= _ILL, *_D("κ₂ ≈ {}", "kappa_2 approx. {}", k))


# ---------------------------------------------------------------------------------------------- Algebra
def _projector_txt(c):
    kind = ("orthogonal", "orthogonal") if _yes(c, "hermitian") else ("schief", "oblique")
    return _D("%s, Projektion auf einen Unterraum der Dimension {}" % kind[0],
              "%s, projects onto a subspace of dimension {}" % kind[1], c.rank())


@_reg("idempotent")
def _c_idempotent(c):
    if not c.peq([c.W, c.W], c.W):
        return False
    return (True, *_projector_txt(c))


@_reg("orthogonal_projector")
def _c_orthproj(c):
    if not (_yes(c, "idempotent") and _yes(c, "hermitian")):
        return False
    return (True, *_projector_txt(c))


@_reg("oblique_projector")
def _c_obliqueproj(c):
    if not _yes(c, "idempotent") or _yes(c, "hermitian"):
        return False
    return (True, *_projector_txt(c))


_CHECKS["involutory"] = lambda c: c.peq([c.W, c.W], c.Id)
_CHECKS["skew_involutory"] = lambda c: c.peq([c.W, c.W], -c.Id)
_CHECKS["tripotent"] = lambda c: c.peq([c.W, c.W, c.W], c.W)
_CHECKS["normal"] = lambda c: c.peq([c.W, c.H], other=[c.H, c.W])
_CHECKS["coninvolutory"] = lambda c: c.peq([c.W, np.conj(c.W)], c.Id)


def _nil_index(c, B):
    """Kleinstes k mit B^k = 0, sonst None.

    In Gleitkomma läuft die Prüfung auf B/‖B‖ über die Rangfolge: Bleibt der Rang einer Potenz stehen, ohne null zu
    sein, ist B nicht nilpotent. Eine reine Normschranke für B^n würde stark nichtnormale Matrizen falsch einordnen.
    """
    if c.exact:
        P = B
        for k in range(1, c.n + 1):
            c.tick()
            if c.is0(P):
                return k
            if k < c.n:
                P = P @ B
        return None
    if c.n > SPECTRAL_MAX_N:
        raise _TooLarge()
    s = float(np.linalg.norm(B, 2))
    if s <= c.etol:
        return 1
    Bn = B / s
    tau = max(c.etol / s, 16.0 * c.n * _EPS)
    P, prev = Bn, None
    for k in range(1, c.n + 1):
        if float(np.abs(P).max()) <= tau * k:
            return k
        sv = np.linalg.svd(P, compute_uv=False)
        r = int((sv > max(c.n * _EPS, tau) * float(sv[0])).sum())
        if prev is not None and r >= prev:
            return None
        prev = r
        if k < c.n:
            P = P @ Bn
    return None


def _chi_hint(c):
    """χ nur als Abkürzung: fehlt es, bleibt die folgende Rechnung trotzdem exakt."""
    saved = c.tainted
    p = c.chi()
    c.tainted = saved
    return p


@_reg("nilpotent")
def _c_nilpotent(c):
    if c.exact:
        chi = _chi_hint(c)
        if chi is not None and any(x != 0 for x in chi[1:]):
            return False
    k = _nil_index(c, c.W)
    if k is None:
        return False
    return _R(True, "Nilpotenzindex {}", "nilpotency index {}", k)


@_reg("unipotent")
def _c_unipotent(c):
    if c.exact:
        chi = _chi_hint(c)
        if chi is not None and _peval(chi, Fraction(1)) != 0:
            return False
    k = _nil_index(c, c.W - c.Id)
    if k is None:
        return False
    return _R(True, "(A − I) hat Nilpotenzindex {}", "(A - I) has nilpotency index {}", k)


@_reg("periodic")
def _c_periodic(c):
    if c.exact:
        _, mu = c.real_polys()
        if mu is not None:
            p = _period_from_minpoly(mu)
            if p is None:
                return False
            return _R(True, "Periode {}", "period {}", p)
    w, _, band = c.spec()
    r = np.abs(w)
    if np.any((r > band) & (np.abs(r - 1) > band)) or not _is_diag(c):   # periodisch heisst halbeinfach
        return False
    P, E, Ab = c.A, np.abs(c.A), np.abs(c.A)
    k = 16.0 * c.n * _EPS
    for p in range(1, PERIOD_SEARCH_MAX + 1):
        P, E = P @ c.A, E @ Ab
        if not np.isfinite(E).all():
            break
        if bool(np.all(np.abs(P - c.A) <= c.etol + k * p * E)):
            return _R(True, "Periode {}", "period {}", p)
    return _R("unknown", "keine Periode bis {} gefunden", "no period up to {} found", PERIOD_SEARCH_MAX)


@_reg("ep_matrix")
def _c_ep(c):
    return c.rank_of(np.hstack([c.W, c.H])) == c.rank()


_CHECKS["partial_isometry"] = lambda c: c.peq([c.W, c.H, c.W], c.W)
_CHECKS["unitary"] = lambda c: c.peq([c.H, c.W], c.Id)


@_reg("orthogonal")
def _c_orthogonal(c):
    if not c.is_real:
        return _R(False, "nicht reell; siehe unitär", "not real; see unitary")
    return c.peq([c.T, c.W], c.Id)


def _semi(c, H):
    k = min(c.m, c.n)
    Ik = _obj_eye(k) if c.exact else np.eye(k)
    return c.peq([H, c.W] if c.m >= c.n else [c.W, H], Ik)


_CHECKS["semi_orthogonal"] = lambda c: c.is_real and _semi(c, c.T)
_CHECKS["semi_unitary"] = lambda c: _semi(c, c.H)


def _det_sign(c):
    d = c.det_exact()
    if d is None:
        if c.exact:
            c.taint()
        d = float(np.real(np.linalg.det(c.A)))
    return (d > 0) - (d < 0)


@_reg("rotation")
def _c_rotation(c):
    if not _yes(c, "orthogonal") or _det_sign(c) <= 0:
        return False
    A = c.A
    if c.n == 2:
        return _R(True, "Drehwinkel {}°", "rotation angle {} deg", math.degrees(math.atan2(float(A[1, 0]), float(A[0, 0]))))
    if c.n == 3:
        v = max(-1.0, min(1.0, (float(np.trace(A)) - 1.0) / 2.0))
        return _R(True, "Drehwinkel {}°", "rotation angle {} deg", math.degrees(math.acos(v)))
    if c.n <= SPECTRAL_MAX_N:
        w = np.linalg.eigvals(A)
        ang = sorted(math.degrees(math.atan2(float(z.imag), float(z.real))) for z in w if z.imag > 1e-9)
        if ang:
            t = ", ".join(_fmt(a) for a in ang)
            return True, "Drehwinkel %s°" % t.replace(".", ","), "rotation angles %s deg" % t
    return True


_CHECKS["reflection"] = lambda c: _yes(c, "orthogonal") and _det_sign(c) < 0


def _sympl_J(c):
    k = c.n // 2
    J = np.empty((c.n, c.n), dtype=object) if c.exact else np.zeros((c.n, c.n))
    if c.exact:
        J.fill(0)
    for i in range(k):
        J[i, k + i] = 1
        J[k + i, i] = -1
    return J


def _even(c):
    return c.n % 2 == 0


_ODD = ("na", "nur für gerades n definiert", "defined for even n only")


@_reg("symplectic")
def _c_symplectic(c):
    if not _even(c):
        return _ODD
    J = _sympl_J(c)
    return c.peq([c.T, J, c.W], J)


@_reg("hamiltonian")
def _c_hamiltonian(c):
    if not _even(c):
        return _ODD
    B = _sympl_J(c) @ c.W
    return c.eq(B, B.T)


@_reg("skew_hamiltonian")
def _c_skewham(c):
    if not _even(c):
        return _ODD
    B = _sympl_J(c) @ c.W
    return c.eq(B, -B.T)


@_reg("pseudo_orthogonal")
def _c_pseudo(c):
    if not c.is_real or c.n < 2:
        return False
    n = c.n
    W = c.W
    # S_p = Aᵀ diag(I_p, −I_(n−p)) A entsteht aus S_(p+1) durch eine Rang-1-Änderung: O(n²) je Signatur
    S = W.T @ W
    E = np.abs(c.A).T @ np.abs(c.A)
    bound = c.etol + 16.0 * n * _EPS * E
    for p in range(n - 1, 0, -1):
        row = W[p:p + 1, :]
        S = S - (row.T @ row) * 2
        if c.exact:
            ok = all(S[i, j] == (0 if i != j else (1 if i < p else -1)) for i in range(n) for j in range(n))
        else:
            ok = bool(np.all(np.abs(S - np.diag([1.0] * p + [-1.0] * (n - p))) <= bound))
        if ok:
            return _R(True, "Signatur ({}, {})", "signature ({}, {})", p, n - p)
    return False


# ---------------------------------------------------------------------------------------------- Definitheit
def _inertia(c):
    """(n₊, n₋, n₀) einer hermiteschen Matrix."""
    if "inertia" not in c._memo:
        res = None
        if c.exact:
            chi = c.chi()
            if chi is not None:
                res = _inertia_from_poly(chi)
        if res is None:
            if c.n > SPECTRAL_MAX_N:
                raise _TooLarge()
            ev = np.linalg.eigvalsh(c.A)
            thr = max(c.tol, c.n * _EPS * c.norm2)
            p, q = int((ev > thr).sum()), int((ev < -thr).sum())
            res = (p, q, c.n - p - q)
            if c.exact:
                c._memo["inertia_num"] = True
        c._memo["inertia"] = res
    if c._memo.get("inertia_num"):
        c.taint()
    return c._memo["inertia"]


def _definite(c, test):
    if not _yes(c, "hermitian"):
        return _R(False, "nicht hermitesch", "not Hermitian")
    p, q, z = _inertia(c)
    return (test(p, q, z), *_D("Trägheit (n₊, n₋, n₀) = ({}, {}, {})", "inertia (n+, n-, n0) = ({}, {}, {})", p, q, z))


_CHECKS["positive_definite"] = lambda c: _definite(c, lambda p, q, z: p == c.n)
_CHECKS["positive_semidefinite"] = lambda c: _definite(c, lambda p, q, z: q == 0)
_CHECKS["negative_definite"] = lambda c: _definite(c, lambda p, q, z: q == c.n)
_CHECKS["negative_semidefinite"] = lambda c: _definite(c, lambda p, q, z: p == 0)
_CHECKS["indefinite"] = lambda c: _definite(c, lambda p, q, z: p > 0 and q > 0)


def _principal(c):
    """Vorzeichenlage aller Hauptminoren: 'pos', 'nonneg' oder 'neg'."""
    if "pm" not in c._memo:
        n, A, best, numeric = c.n, c.A, "pos", False
        Z = c.scaled()[0] if c.exact else None
        for k in range(1, n + 1):
            idx = np.array(list(itertools.combinations(range(n), k)))
            subs = A[idx[:, :, None], idx[:, None, :]]
            dets = np.linalg.det(subs)
            if c.exact:
                size = np.prod(np.linalg.norm(subs, axis=2), axis=1)
                thr = k * k * 2.0 ** -42 * size
                for t in np.flatnonzero(np.abs(dets) <= thr):
                    try:
                        c.tick()
                        v = _bareiss([[Z[a, b] for b in idx[t]] for a in idx[t]], c)[1]
                        dets[t] = 1.0 if v > 0 else (-1.0 if v < 0 else 0.0)
                    except _OutOfBudget:
                        numeric = True
                        if abs(dets[t]) <= 16.0 * k * _EPS * size[t]:
                            dets[t] = 0.0
            else:
                tolk = 16.0 * k * _EPS * np.prod(np.linalg.norm(subs, axis=2), axis=1) + c.xtol
                dets = np.where(np.abs(dets) <= tolk, 0.0, dets)
            if (dets < 0).any():
                best = "neg"
                break
            if (dets == 0).any():
                best = "nonneg"
        c._memo["pm"] = (best, numeric)
    best, numeric = c._memo["pm"]
    if numeric:
        c.taint()
    return best


@_reg("p_matrix")
def _c_p(c):
    if not c.is_real:
        return _R(False, "nur für reelle Matrizen", "real matrices only")
    if any(not c.gt(x) for x in np.diag(c.W)):
        return False
    if c.n > P_MAX_N:
        if _yes(c, "positive_definite") or _yes(c, "m_matrix") or c.bw()[0] == 0 or c.bw()[1] == 0:
            return _R(True, "aus Struktur gefolgert", "inferred from structure")
        return _R("unknown", "2^n Hauptminoren: n > {}", "2^n principal minors: n > {}", P_MAX_N)
    return _principal(c) == "pos"


@_reg("p0_matrix")
def _c_p0(c):
    if not c.is_real:
        return _R(False, "nur für reelle Matrizen", "real matrices only")
    if any(not c.ge(x) for x in np.diag(c.W)):
        return False
    if c.n > P_MAX_N:
        if _yes(c, "positive_semidefinite") or _yes(c, "m_matrix") or _yes(c, "singular_m_matrix") or \
                c.bw()[0] == 0 or c.bw()[1] == 0:
            return _R(True, "aus Struktur gefolgert", "inferred from structure")
        return _R("unknown", "2^n Hauptminoren: n > {}", "2^n principal minors: n > {}", P_MAX_N)
    return _principal(c) in ("pos", "nonneg")


def _copos(c):
    """(kopositiv, strikt kopositiv); None heisst über der Grenze nicht entschieden.

    Das Minimum von xᵀSx auf dem Simplex liegt in einem Punkt minimalen Trägers; dort ist das geränderte System
    [S_T 1; 1ᵀ 0](x, ν) = (0, 1) regulär mit x > 0 und Wert −ν. Es genügt also, alle Träger T durchzugehen.
    """
    if "cop" in c._memo:
        cop, strict, numeric = c._memo["cop"]
        if numeric:
            c.taint()
        return cop, strict
    n = c.n
    S = c.W + c.W.T
    d = np.diag(S)
    cop, strict, numeric = None, None, False
    if any(not c.ge(x) for x in d):
        cop, strict = False, False
    elif c.exact and any(S[i, j] < 0 and S[i, j] * S[i, j] > d[i] * d[j] for i in range(n) for j in range(i)):
        cop, strict = False, False
    elif not c.exact and any(S[i, j] < -c.etol and S[i, j] ** 2 > d[i] * d[j] + c.etol * c.ps
                             for i in range(n) for j in range(i)):
        cop, strict = False, False
    elif all(c.ge(x) for x in S.flat):
        cop, strict = True, all(c.gt(x) for x in d)
    elif n > COPOS_MAX_N:
        if n <= SPECTRAL_MAX_N:
            F = c.A + c.A.T
            ev = np.linalg.eigvalsh(F)
            thr = max(c.etol, n * _EPS * float(np.abs(ev).max()))
            if float(ev[0]) > thr:
                cop, strict = True, True
            elif float(ev[0]) >= -thr:
                cop = True
            if c.exact:
                numeric = True
    else:
        cop, strict, numeric = _copos_enum(c, S)
    c._memo["cop"] = (cop, strict, numeric)
    if numeric:
        c.taint()
    return cop, strict


def _copos_enum(c, S):
    n = c.n
    Sf = np.array(S.tolist(), dtype=float)
    scale = max(1.0, float(np.abs(Sf).max()))
    strict, numeric = True, False
    gate = 1e-9
    for k in range(1, n + 1):
        idx = np.array(list(itertools.combinations(range(n), k)))
        N = len(idx)
        K = np.zeros((N, k + 1, k + 1))
        K[:, :k, :k] = Sf[idx[:, :, None], idx[:, None, :]]
        K[:, k, :k] = 1.0
        K[:, :k, k] = 1.0
        dets = np.linalg.det(K)
        size = np.prod(np.maximum(np.linalg.norm(K, axis=2), 1e-300), axis=1)
        good = np.abs(dets) > 1e-10 * size
        x = np.full((N, k), np.nan)
        mu = np.full(N, np.nan)
        if good.any():
            rhs = np.zeros((int(good.sum()), k + 1, 1))
            rhs[:, k, 0] = 1.0
            sol = np.linalg.solve(K[good], rhs)
            x[good] = sol[:, :k, 0]
            mu[good] = -sol[:, k, 0]
        if c.exact:
            clear_in = good & np.all(x > gate, axis=1)
            clear_out = good & np.any(x < -gate, axis=1)
            sure = clear_in & (np.abs(mu) > gate * scale)
            for t in np.flatnonzero(sure & (mu < 0)):
                res = _copos_exact_one(S, idx[t], k)      # jeder Gegenzeuge wird exakt bestätigt
                if res is not None and res[0] and res[1] < 0:
                    return False, False, numeric
            for t in np.flatnonzero(~(sure | clear_out)):
                try:
                    c.tick()
                except _OutOfBudget:
                    numeric = True
                    if good[t] and np.all(x[t] > 0):
                        if mu[t] < -c.tol:
                            return False, False, True
                        if mu[t] <= c.tol:
                            strict = False
                    continue
                res = _copos_exact_one(S, idx[t], k)
                if res is None or not res[0]:
                    continue
                if res[1] < 0:
                    return False, False, numeric
                if res[1] == 0:
                    strict = False
        else:
            tx, tm = 1e3 * _EPS, c.etol * c.ps
            feas = good & np.all(x > tx, axis=1)
            if np.any(feas & (mu < -tm)):
                return False, False, False
            if np.any(feas & (mu <= tm)):
                strict = False
    return True, strict, numeric


def _copos_exact_one(S, idx, k):
    """Exakte Lösung des geränderten Systems: (x > 0?, Wert μ) oder None bei singulärem System."""
    rows = [[S[int(a), int(b)] for b in idx] + [1] for a in idx] + [[1] * k + [0]]
    sol = _solve_exact(rows, [0] * k + [1])
    if sol is None:
        return None
    return all(v > 0 for v in sol[:k]), -sol[k]


def _copos_state(c, which):
    if not c.is_real:
        return _R(False, "nur für reelle Matrizen", "real matrices only")
    cop, strict = _copos(c)
    v = cop if which == 0 else strict
    if v is None:
        return _R("unknown", "2^n Trägermengen: n > {}", "2^n supports: n > {}", COPOS_MAX_N)
    return bool(v)


_CHECKS["copositive"] = lambda c: _copos_state(c, 0)
_CHECKS["strictly_copositive"] = lambda c: _copos_state(c, 1)


# ---------------------------------------------------------------------------------------------- Spektrum
def _is_diag(c):
    if c.n == 1:
        return True
    if c.exact:
        mu = c.mu()
        if mu is not None:
            return len(_pgcd(mu, _pderiv(mu))) == 1
    return not c.spec()[1]


_CHECKS["diagonalizable"] = lambda c: _is_diag(c)
_CHECKS["defective"] = lambda c: not _is_diag(c)
_CHECKS["unitarily_diagonalizable"] = lambda c: _yes(c, "normal")
_CHECKS["real_diagonalizable"] = lambda c: c.is_real and _is_diag(c) and _yes(c, "real_spectrum")


def _derogatory(c):
    if c.exact:
        mu = c.mu()
        if mu is not None:
            return len(mu) - 1 < c.n
    w, _, band = c.spec()
    # Nur Eigenwerte mit nahem Nachbarn können geometrisch mehrfach sein
    d = np.abs(w[:, None] - w[None, :]) + np.eye(c.n) * (2 * band + 2 * c.norm2 + 1)
    close = np.flatnonzero(d.min(axis=1) <= max(band, 1e-6 * c.norm2))
    if close.size > 64:
        raise _TooLarge()
    return any(c.gm(w[i]) >= 2 for i in close)


def _mu_txt(c):
    if c.exact and "mu" in c._memo and c._memo["mu"] is not None:
        return _D("Grad des Minimalpolynoms {}", "minimal polynomial has degree {}", len(c._memo["mu"]) - 1)
    return "", ""


_CHECKS["derogatory"] = lambda c: (_derogatory(c), *_mu_txt(c))
_CHECKS["nonderogatory"] = lambda c: (not _derogatory(c), *_mu_txt(c))


@_reg("simple_spectrum")
def _c_simple(c):
    if c.exact:
        chi = c.chi()
        if chi is not None:
            return len(_pgcd(chi, _pderiv(chi))) == 1
    w, defective, band = c.spec()
    if defective or c.n == 1:
        return not defective
    d = np.abs(w[:, None] - w[None, :]) + np.eye(c.n) * (2 * band + 1)
    return float(d.min()) > band


@_reg("real_spectrum")
def _c_realspec(c):
    if c.exact:
        chi = c.chi()
        if chi is not None:
            if not _preal(chi):
                return False
            s = _psqfree(chi)
            return _count_real(s) == len(s) - 1
    if _yes(c, "hermitian"):
        return True
    w, _, band = c.spec()
    return bool(np.abs(w.imag).max() <= band)


def _stab(c, key, num):
    if c.exact:
        st = c.exact_stab()
        if st is not None:
            return st[key]
    return num()


def _num_hurwitz(c):
    w, _, band = c.spec()
    return float(w.real.max()) < -band


def _num_positive(c):
    w, _, band = c.spec()
    return float(w.real.min()) > band


def _num_schur(c):
    w, _, band = c.spec()
    return float(np.abs(w).max()) < 1.0 - band


def _num_marginal(c):
    w, _, band = c.spec()
    if float(w.real.max()) > band:
        return False
    on = np.abs(w.real) <= band
    return bool(on.any()) and c.num_semisimple(on)


def _num_marginal_schur(c):
    w, _, band = c.spec()
    r = np.abs(w)
    if float(r.max()) > 1.0 + band:
        return False
    on = np.abs(r - 1.0) <= band
    return bool(on.any()) and c.num_semisimple(on)


_CHECKS["hurwitz_stable"] = lambda c: _stab(c, "hurwitz", lambda: _num_hurwitz(c))
_CHECKS["positive_stable"] = lambda c: _stab(c, "positive", lambda: _num_positive(c))
_CHECKS["schur_stable"] = lambda c: _stab(c, "schur", lambda: _num_schur(c))
_CHECKS["marginally_stable"] = lambda c: _stab(c, "marginal", lambda: _num_marginal(c))
_CHECKS["marginally_schur_stable"] = lambda c: _stab(c, "marginal_schur", lambda: _num_marginal_schur(c))


# ---------------------------------------------------------------------------------------------- Diagonaldominanz
def _isqrt_frac(v):
    """Exakte Wurzel einer nichtnegativen rationalen Zahl, sonst None."""
    v = Fraction(v)
    p, q = math.isqrt(v.numerator), math.isqrt(v.denominator)
    if p * p == v.numerator and q * q == v.denominator:
        return Fraction(p, q)
    return None


def _abs_cell(x):
    """|x| exakt, wenn rational; sonst als float (nur bei Gauss-rationalen Einträgen)."""
    if isinstance(x, _GQ):
        r = _isqrt_frac(Fraction(x.re) ** 2 + Fraction(x.im) ** 2)
        return r if r is not None else abs(x)
    return abs(x)


def _abs_matrix(c):
    """Beträge; im exakten Modus Objektmatrix aus rationalen Werten und, wo irrational, floats."""
    if "abs" not in c._memo:
        if c.exact:
            Ab = np.empty(c.X.shape, dtype=object)
            for idx, x in np.ndenumerate(c.X):
                Ab[idx] = _abs_cell(x)
        else:
            Ab = np.abs(c.A)
        c._memo["abs"] = Ab
    return c._memo["abs"]


def _dom(c):
    """(|a_ii|, Zeilenreste, Spaltenreste)."""
    if "dom" not in c._memo:
        Ab = _abs_matrix(c)
        d = np.diag(Ab)
        off = Ab.copy()
        for i in range(c.n):
            off[i, i] = 0
        c._memo["dom"] = (d, off.sum(axis=1), off.sum(axis=0))
    return c._memo["dom"]


def _cmp(c, x, y):
    """Vorzeichen von x − y. Exakt, solange beide rational sind oder klar auseinanderliegen."""
    if c.exact:
        if not isinstance(x, float) and not isinstance(y, float):
            return (x > y) - (x < y)
        fx, fy = float(x), float(y)
        if abs(fx - fy) > 1e-9 * max(abs(fx), abs(fy), 1.0):
            return (fx > fy) - (fx < fy)
        c.taint()                       # Summen von Wurzeln fast gleich: nur mit Toleranz entscheidbar
        return 0 if abs(fx - fy) <= c.etol else ((fx > fy) - (fx < fy))
    d = float(x) - float(y)
    return 0 if abs(d) <= c.etol else (1 if d > 0 else -1)


def _strict(c, d, o):
    return all(_cmp(c, x, y) > 0 for x, y in zip(d, o))


def _weak(c, d, o):
    return all(_cmp(c, x, y) >= 0 for x, y in zip(d, o))


_CHECKS["sdd_row"] = lambda c: _strict(c, _dom(c)[0], _dom(c)[1])
_CHECKS["sdd_col"] = lambda c: _strict(c, _dom(c)[0], _dom(c)[2])
_CHECKS["wdd_row"] = lambda c: _weak(c, _dom(c)[0], _dom(c)[1])
_CHECKS["wdd_col"] = lambda c: _weak(c, _dom(c)[0], _dom(c)[2])


@_reg("irreducibly_dd")
def _c_irrdd(c):
    if not _yes(c, "irreducible") or not _yes(c, "wdd_row"):
        return False
    d, r, _ = _dom(c)
    return any(_cmp(c, x, y) > 0 for x, y in zip(d, r))


# ---------------------------------------------------------------------------------------------- Nichtnegative Theorie
def _reach(nz, start):
    seen = np.zeros(nz.shape[0], dtype=bool)
    seen[start] = True
    stack = [start]
    while stack:
        u = stack.pop()
        for v in np.flatnonzero(nz[u] & ~seen):
            seen[v] = True
            stack.append(int(v))
    return seen


def _irreducible(c):
    if c.n == 1:
        return bool(c.nz[0, 0])
    return bool(_reach(c.nz, 0).all() and _reach(c.nz.T, 0).all())


def _scc_count(nz):
    n = nz.shape[0]
    R = np.array([_reach(nz, i) for i in range(n)])
    S = R & R.T
    seen, count = np.zeros(n, dtype=bool), 0
    for i in range(n):
        if not seen[i]:
            count += 1
            seen |= S[i]
    return count


@_reg("irreducible")
def _c_irreducible(c):
    return (_irreducible(c), "", "", c.exact and not c.tainted)


@_reg("reducible")
def _c_reducible(c):
    if _irreducible(c):
        return False
    if c.n <= 64:
        return _R(True, "{} starke Zusammenhangskomponente(n)", "{} strongly connected component(s)", _scc_count(c.nz))
    return True


def _imprimitivity(nz):
    n = nz.shape[0]
    lvl = [-1] * n
    lvl[0] = 0
    queue, g = [0], 0
    for u in queue:
        for v in np.flatnonzero(nz[u]):
            v = int(v)
            if lvl[v] < 0:
                lvl[v] = lvl[u] + 1
                queue.append(v)
            else:
                g = math.gcd(g, lvl[u] + 1 - lvl[v])
    return g


@_reg("primitive")
def _c_primitive(c):
    if not _nonneg(c) or not _irreducible(c):
        return False
    h = _imprimitivity(c.nz)
    if h != 1:
        return _R(False, "Imprimitivitätsindex {}", "index of imprimitivity {}", h)
    n = c.n
    if n > 128:
        return True
    # Kleinstes k mit A^k > 0: Ist A^k positiv, dann auch A^(k+1); also Verdoppeln und binär zurück
    B = c.nz.astype(np.int64)
    pows = [B]
    while not pows[-1].all():
        pows.append((pows[-1] @ pows[-1] > 0).astype(np.int64))
    cur, k = None, 0
    for t in range(len(pows) - 2, -1, -1):
        cand = pows[t] if cur is None else (cur @ pows[t] > 0).astype(np.int64)
        if not cand.all():
            cur, k = cand, k + 2 ** t
    return _R(True, "Primitivitätsexponent {}", "primitivity exponent {}", k + 1)


@_reg("m_matrix")
def _c_m(c):
    if not c.is_real or not _yes(c, "z_matrix"):
        return False
    if c.exact:
        try:
            return _leading_pos(c.scaled()[0].tolist(), c)
        except _OutOfBudget:
            c.taint()
    w, _, band = c.spec()
    return float(w.real.min()) > band


@_reg("singular_m_matrix")
def _c_singm(c):
    if not c.is_real or not _yes(c, "z_matrix"):
        return False
    if c.exact:
        chi = c.chi()
        if chi is not None:
            if chi[-1] != 0:
                return False
            return _count_real(_psqfree(chi), None, Fraction(0)) == 1
    w, _, band = c.spec()
    return float(np.abs(w).min()) <= band and float(w.real.min()) >= -band


_CHECKS["stieltjes"] = lambda c: c.is_real and _yes(c, "symmetric") and _yes(c, "z_matrix") and \
    _yes(c, "positive_definite")


@_reg("h_matrix")
def _c_h(c):
    if c.exact:
        Ab = _abs_matrix(c)
        if not any(isinstance(x, float) for x in Ab.flat):
            M = -Ab
            for i in range(c.n):
                M[i, i] = Ab[i, i]
            try:
                return _leading_pos([[_F(x) for x in r] for r in M.tolist()], c)
            except _OutOfBudget:
                pass
        c.taint()
    if c.n > SPECTRAL_MAX_N:
        raise _TooLarge()
    M = -np.abs(c.A)
    M[np.diag_indices(c.n)] = np.abs(np.diag(c.A))
    w = np.linalg.eigvals(M)
    return float(w.real.min()) > max(100.0 * c.tol, 100.0 * c.n * _EPS * c.norm2)


@_reg("inverse_positive")
def _c_invpos(c):
    if not c.is_real or not _yes(c, "regular"):
        return False
    if c.exact:
        try:
            inv = _inverse_exact(c.X.tolist(), c)
            return inv is not None and all(x >= 0 for r in inv for x in r)
        except _OutOfBudget:
            c.taint()
    inv = np.linalg.inv(c.A)
    return float(inv.min()) >= -1e-9 * float(np.abs(inv).max())


@_reg("totally_positive")
def _c_tp(c):
    """Kriterium von Gasca und Peña: A ist genau dann TP, wenn alle m·n Anfangsminoren positiv sind."""
    if not c.is_real or not c.pos.all():
        return False
    m, n = c.m, c.n
    cells = sorted(((i, j) for i in range(m) for j in range(n)), key=lambda t: min(t))
    Z = c.scaled()[0] if c.exact else None
    for i, j in cells:
        k = min(i, j) + 1
        if k == 1:
            continue
        ri, cj = range(i - k + 1, i + 1), range(j - k + 1, j + 1)
        if c.exact:
            d = _bareiss([[Z[a, b] for b in cj] for a in ri], c)[1]
            if d <= 0:
                return False
        else:
            sub = c.A[np.ix_(list(ri), list(cj))]
            d = float(np.linalg.det(sub))
            if d <= 16.0 * k * _EPS * float(np.prod(np.linalg.norm(sub, axis=1))) + c.xtol:
                return _R(False, "ein Anfangsminor ist innerhalb der Toleranz null oder negativ",
                          "an initial minor is zero within tolerance or negative")
    return True


def _minors(vals, m, n, test, c, kmax):
    """Geht alle Minoren bis Grösse kmax durch (Laplace-Entwicklung mit Speicher); False, sobald ``test`` scheitert."""
    prev = {(0, 0): 1}
    for k in range(1, kmax + 1):
        cur = {}
        for R in itertools.combinations(range(m), k):
            c.tick()
            r = R[-1]
            Rm = 0
            for t in R[:-1]:
                Rm |= 1 << t
            full = Rm | (1 << r)
            row = vals[r]
            for C in itertools.combinations(range(n), k):
                Cm = 0
                for t in C:
                    Cm |= 1 << t
                d = 0
                for t, col in enumerate(C):
                    sub = prev.get((Rm, Cm & ~(1 << col)))
                    if sub:
                        a = row[col]
                        if a:
                            d = d + a * sub if (k - 1 + t) % 2 == 0 else d - a * sub
                if not test(d, k):
                    return False
                cur[(full, Cm)] = d
        prev = cur
    return True


def _quick_k(m, n):
    """Grösste Minorengrösse, die auch bei grossen Matrizen billig bleibt."""
    if math.comb(m, 2) * math.comb(n, 2) <= 200000:
        return min(2, m, n)
    return 1


@_reg("totally_nonnegative")
def _c_tn(c):
    if not c.is_real or c.neg.any():
        return False
    m, n = c.m, c.n
    if c.exact:
        vals = c.scaled()[0].tolist()
        test = lambda d, k: d >= 0
    else:
        vals = c.A.tolist()
        big = max(1.0, float(np.abs(c.A).max()))
        tols = [0.0] + [16.0 * k * _EPS * big ** k * math.factorial(k) ** 0.5 + c.xtol for k in range(1, min(m, n) + 1)]
        test = lambda d, k: d >= -tols[k]
    full = min(m, n)
    if math.comb(m + n, n) > MINOR_ENUM_MAX:
        if not _minors(vals, m, n, test, c, _quick_k(m, n)):
            return False
        lo, up = c.bw()
        if lo == 0 and up <= 1 or up == 0 and lo <= 1:
            return _R(True, "nichtnegativ und bidiagonal", "nonnegative and bidiagonal")
        if c.rank() <= 1:
            return _R(True, "nichtnegativ mit Rang ≤ 1", "nonnegative with rank <= 1")
        st = _get(c, "totally_positive")["state"]
        if st == "yes":
            return _R(True, "aus total positiv gefolgert", "inferred from totally positive")
        return _R("unknown", "C(m+n, n) Minoren über {}", "C(m+n, n) minors above {}", MINOR_ENUM_MAX)
    return _minors(vals, m, n, test, c, full)


def _interval_matrix(vals, m, n):
    """Binär mit zusammenhängenden Einsen in jeder Spalte oder in jeder Zeile (Intervallmatrix, also TU)."""
    if any(x not in (0, 1) for r in vals for x in r):
        return False

    def runs(line):
        idx = [i for i, x in enumerate(line) if x]
        return not idx or idx[-1] - idx[0] + 1 == len(idx)
    return all(runs(r) for r in vals) or all(runs([vals[i][j] for i in range(m)]) for j in range(n))


@_reg("totally_unimodular")
def _c_tu(c):
    if not c.is_real:
        return False
    m, n = c.m, c.n
    if c.exact:
        if any(not (x == 0 or x == 1 or x == -1) for x in c.X.flat):
            return False
        vals = [[int(x) for x in r] for r in c.X.tolist()]
    else:
        rd = np.round(c.A)
        if float(np.abs(c.A - rd).max()) > c.etol or float(np.abs(rd).max()) > 1:
            return False
        vals = rd.astype(int).tolist()
    test = lambda d, k: d == 0 or d == 1 or d == -1
    if math.comb(m + n, n) > MINOR_ENUM_MAX:
        if not _minors(vals, m, n, test, c, _quick_k(m, n)):
            return False
        if bool((c.nz.sum(axis=0) <= 1).all() and (c.nz.sum(axis=1) <= 1).all()):
            return _R(True, "höchstens ein Eintrag ±1 je Zeile und Spalte", "at most one entry +-1 per row and column")
        if _interval_matrix(vals, m, n):
            return _R(True, "Intervallmatrix", "interval matrix")
        return _R("unknown", "C(m+n, n) Minoren über {}", "C(m+n, n) minors above {}", MINOR_ENUM_MAX)
    return _minors(vals, m, n, test, c, min(m, n))


# ---------------------------------------------------------------------------------------------- Kenngrössen
def _json_num(x):
    """JSON-taugliche Zahl: int, float, {"re", "im"} oder None (nie NaN oder unendlich)."""
    if x is None:
        return None
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, _GQ):
        return {"re": _json_num(x.re), "im": _json_num(x.im)}
    if isinstance(x, (int, np.integer)):
        v = int(x)
        if abs(v) < 2 ** 53:
            return v
        try:
            return float(v)
        except OverflowError:
            return None
    if isinstance(x, Fraction):
        if x.denominator == 1:
            return _json_num(x.numerator)
        try:
            return float(x)
        except OverflowError:
            return None
    if isinstance(x, (complex, np.complexfloating)):
        x = complex(x)
        if x.imag == 0:
            return _json_num(x.real)
        re, im = _json_num(x.real), _json_num(x.imag)
        return None if re is None or im is None else {"re": re, "im": im}
    v = float(x)
    return v if math.isfinite(v) else None


def _exact_str(x):
    if x is None:
        return None
    if isinstance(x, _GQ):
        return "%s%s%si" % (_exact_str(x.re), "+" if x.im > 0 else "-", _exact_str(abs(x.im)))
    if isinstance(x, Fraction):
        return str(x.numerator) if x.denominator == 1 else "%d/%d" % (x.numerator, x.denominator)
    return str(int(x))


def _drazin_index(c):
    """Kleinstes k ≥ 0 mit rang(A^k) = rang(A^(k+1))."""
    prev = c.n
    for k in range(1, c.n + 1):
        r = c.rank() if k == 1 else c.rank_of(c.pw(k))
        if r == prev:
            return k - 1
        prev = r
    return c.n


def _invariants(c):
    m, n = c.m, c.n
    inv = {"rank": None, "nullity": None, "det": None, "det_exact": None, "trace": None, "trace_exact": None,
           "cond": None, "index": None, "inertia": None, "spectral_radius": None, "norm_2": None,
           "norm_fro": _json_num(float(np.linalg.norm(c.A))),
           "norm_1": _json_num(float(np.abs(c.A).sum(axis=0).max())),
           "norm_inf": _json_num(float(np.abs(c.A).sum(axis=1).max())),
           "bandwidths": list(c.bw()), "min_poly_degree": None, "char_poly": None, "min_poly": None,
           "eigenvalues": None}
    if c.sv is not None:
        inv["norm_2"] = _json_num(c.norm2)
    try:
        r = c.rank()
        inv["rank"], inv["nullity"] = r, n - r
    except _TooLarge:
        r = None
    if c.sv is not None:
        if c.exact and r is not None and r < min(m, n):
            inv["cond"] = None
        else:
            inv["cond"] = _json_num(_cond(c))
    if not c.square:
        return inv
    try:
        d = c.det_value()
        inv["det"] = _json_num(d)
        inv["det_exact"] = _exact_str(c.det_exact())
    except (_TooLarge, np.linalg.LinAlgError):
        pass
    t = _trace(c)
    inv["trace"] = _json_num(t)
    if c.exact:
        inv["trace_exact"] = _exact_str(t)
    try:
        if r is not None:
            inv["index"] = _drazin_index(c)
    except (_TooLarge, np.linalg.LinAlgError):
        pass
    if _get(c, "hermitian")["state"] == "yes":
        try:
            inv["inertia"] = list(_inertia(c))
        except (_TooLarge, np.linalg.LinAlgError):
            pass
    try:
        w = c.eigs()
        inv["spectral_radius"] = _json_num(float(np.abs(w).max()))
        if n <= 64:
            ordered = sorted((complex(x) for x in w), key=lambda z: (-round(z.real, 12), -round(z.imag, 12)))
            small = max(c.tol, n * _EPS * c.norm2)
            inv["eigenvalues"] = [_json_num(z.real if abs(z.imag) <= small else z) for z in ordered]
    except (_TooLarge, np.linalg.LinAlgError):
        pass
    if c.exact:
        chi, mu = c.chi(), c.mu()
        if chi is not None:
            inv["char_poly"] = [_exact_str(x) for x in chi]
        if mu is not None:
            inv["min_poly"] = [_exact_str(x) for x in mu]
            inv["min_poly_degree"] = len(mu) - 1
    return inv


# ---------------------------------------------------------------------------------------------- Kurzfassung
_GENERIC = {"symmetric", "hermitian", "normal", "persymmetric", "centrosymmetric", "bisymmetric", "diagonal",
            "tridiagonal", "pentadiagonal", "banded", "bidiagonal_upper", "bidiagonal_lower", "upper_triangular",
            "lower_triangular", "upper_hessenberg", "lower_hessenberg", "toeplitz", "hankel", "circulant",
            "block_diagonal"}
_ORTHO = {"orthogonal", "unitary", "normal", "rotation", "reflection", "periodic"}
_DEFINITE = {"positive_definite", "positive_semidefinite", "negative_definite", "negative_semidefinite", "indefinite"}

_HEADLINE = ["zero", "identity", "hilbert", "hadamard", "conference", "permutation", "signature", "givens",
             "householder", "rotation", "reflection", "orthogonal", "unitary", "scalar", "diagonal", "jordan_block",
             "jordan_form", "companion", "vandermonde", "cauchy", "circulant", "graph_laplacian", "adjacency",
             "euclidean_distance", "distance_matrix", "doubly_stochastic", "row_stochastic", "col_stochastic",
             "stieltjes", "m_matrix", "singular_m_matrix", "orthogonal_projector", "oblique_projector",
             "positive_definite", "negative_definite", "positive_semidefinite", "negative_semidefinite", "indefinite",
             "involutory", "nilpotent", "unipotent", "idempotent", "tripotent", "periodic", "skew_symmetric",
             "skew_hermitian", "tridiagonal", "bidiagonal_upper", "bidiagonal_lower", "upper_triangular",
             "lower_triangular", "upper_hessenberg", "lower_hessenberg", "toeplitz", "hankel", "symmetric", "hermitian",
             "normal", "defective"]
_HEADLINE_LAST = ["regular", "singular", "full_rank", "rank_deficient"]
# Für höchstens 2 Zeilen oder Spalten sind diese Eigenschaften (fast) immer wahr und sagen nichts aus
_TRIVIAL_SMALL = {"conference", "givens", "companion", "vandermonde", "cauchy", "tridiagonal", "upper_hessenberg",
                  "lower_hessenberg", "toeplitz", "hankel"}

_SUPPRESS = {
    "hilbert": _GENERIC | _DEFINITE | {"cauchy"},
    "hadamard": _ORTHO,
    "conference": {"hollow", "symmetric", "skew_symmetric"},
    "permutation": _ORTHO | {"doubly_stochastic", "row_stochastic", "col_stochastic", "involutory", "symmetric",
                             "hermitian", "circulant", "companion", "toeplitz"},
    "signature": _GENERIC | _ORTHO | _DEFINITE | {"involutory", "tripotent", "scalar", "jordan_form"},
    "givens": _ORTHO,
    "householder": _ORTHO | {"involutory", "symmetric", "hermitian", "indefinite"},
    "rotation": {"orthogonal", "unitary", "normal", "periodic"},
    "reflection": {"orthogonal", "unitary", "normal", "periodic"},
    "orthogonal": {"unitary", "normal"},
    "unitary": {"normal"},
    "scalar": _GENERIC | _DEFINITE | {"jordan_form"},
    "jordan_block": _GENERIC | {"jordan_form", "companion", "defective", "nilpotent", "unipotent"},
    "jordan_form": _GENERIC,
    "circulant": {"normal", "toeplitz"},
    "graph_laplacian": {"symmetric", "hermitian", "normal", "positive_semidefinite", "singular_m_matrix"},
    "adjacency": {"symmetric", "hermitian", "normal", "indefinite"},
    "euclidean_distance": {"symmetric", "hermitian", "normal", "indefinite", "distance_matrix"},
    "distance_matrix": {"symmetric", "hermitian", "normal", "indefinite"},
    "doubly_stochastic": {"row_stochastic", "col_stochastic"},
    "stieltjes": {"m_matrix", "positive_definite", "positive_semidefinite", "symmetric", "hermitian", "normal"},
    "orthogonal_projector": {"idempotent", "positive_semidefinite", "symmetric", "hermitian", "normal", "tripotent",
                             "periodic"},
    "oblique_projector": {"idempotent", "tripotent", "periodic"},
    "positive_definite": {"positive_semidefinite", "symmetric", "hermitian", "normal"},
    "negative_definite": {"negative_semidefinite", "symmetric", "hermitian", "normal"},
    "positive_semidefinite": {"symmetric", "hermitian", "normal"},
    "negative_semidefinite": {"symmetric", "hermitian", "normal"},
    "indefinite": {"symmetric", "hermitian", "normal"},
    "involutory": {"tripotent", "periodic"},
    "nilpotent": {"defective"},
    "idempotent": {"tripotent", "periodic"},
    "tripotent": {"periodic"},
    "skew_symmetric": {"normal"},
    "skew_hermitian": {"normal"},
    "diagonal": _GENERIC | {"jordan_block", "jordan_form", "companion", "stieltjes", "m_matrix", "singular_m_matrix"},
    "tridiagonal": {"pentadiagonal", "banded", "upper_hessenberg", "lower_hessenberg"},
    "bidiagonal_upper": {"upper_triangular", "tridiagonal", "pentadiagonal", "banded", "upper_hessenberg"},
    "bidiagonal_lower": {"lower_triangular", "tridiagonal", "pentadiagonal", "banded", "lower_hessenberg"},
    "upper_triangular": {"upper_hessenberg"},
    "lower_triangular": {"lower_hessenberg"},
    "symmetric": {"hermitian", "normal"},
    "hermitian": {"normal"},
}


def _headline(states, m, n):
    out, blocked = [], set(_TRIVIAL_SMALL) if min(m, n) <= 2 else set()
    for pid in _HEADLINE:
        if pid in blocked or states.get(pid) != "yes":
            continue
        out.append(pid)
        if pid in ("zero", "identity") or len(out) == 4:
            break
        blocked |= _SUPPRESS.get(pid, set())
    if not out:
        for pid in _HEADLINE_LAST:
            if states.get(pid) == "yes":
                out.append(pid)
                break
    return out


# ---------------------------------------------------------------------------------------------- Öffentliche Funktionen
def check(A, prop_id, tol=None) -> dict:
    """Entscheidet eine Eigenschaft: {"state", "detail_de", "detail_en", "exact"}."""
    if prop_id not in _META:
        raise ValueError("unbekannte Eigenschaft: %s" % (prop_id,))
    return dict(_get(_Ctx(A, tol), prop_id))


def analyze(A, tol=None) -> dict:
    """Prüft alle Eigenschaften des Katalogs und liefert Kenngrössen, Gruppen und Kurzfassung (JSON-tauglich)."""
    c = _Ctx(A, tol)
    groups, states = [], {}
    all_exact = c.exact
    for g in CATALOG:
        props = []
        for p in g["props"]:
            r = _get(c, p["id"])
            states[p["id"]] = r["state"]
            if r["state"] in ("yes", "no") and not r["exact"] and p["id"] != "ill_conditioned":
                all_exact = False
            props.append({"id": p["id"], "de": p["de"], "en": p["en"], "state": r["state"],
                          "detail_de": r["detail_de"], "detail_en": r["detail_en"], "exact": r["exact"]})
        groups.append({"id": g["id"], "de": g["de"], "en": g["en"], "props": props})
    c.tainted = False
    return {"shape": [c.m, c.n], "tol": _json_num(c.tol), "exact": bool(all_exact), "invariants": _invariants(c),
            "groups": groups, "headline": _headline(states, c.m, c.n)}
