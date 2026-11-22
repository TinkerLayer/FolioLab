# Rechner

Scientific calculator for Folio Lab: variables with units, **sheets** (boxes with calculation lines and formula
cards; formerly called "environments"), a Desmos-style graph and matrices. **To report …** (*Zum Bericht …*) sends
results to a Folio Lab report (worked calculation, table of quantities, `\labval`, plots, calculation lines,
matrices). Everything runs locally. The whole working state belongs to an **environment** of the project (see below)
and survives a restart; saving as a JSON file still works (**⋯ ▸ Save as file** (*Als Datei speichern*) / **Load
from file …** (*Aus Datei laden …*), Ctrl+S). Older working states (one worksheet) are moved into a sheet when
loaded.

What each computation does, its limits, references and the tests that check it are described in
[Rechner: methods and validation](../../docs/methods/rechner.md).

The app starts in German. Labels are given as **English label** (*German label*). Parts of the page exist only in
German (see below); their labels are given in German with a translation in quotation marks.

## Overview, environments and origin

* The Rechner opens on the **Overview** (*Übersicht*): project index, values that the Elemental Calculator module
  has sent to the Rechner, the Rechner's environments (**+ Environment** (*+ Umgebung*)) and its own shares. A click
  opens an environment; **◂ Overview** (*◂ Übersicht*) or the browser's back button leads back. An environment holds
  the whole working state with all sheets.
* **Take as variables** (*Als Variablen übernehmen*, in a values box on the overview) and *In den Rechner
  übernehmen* ("send to the Rechner") in the Elemental Calculator create variables with an **origin**:
  "↳ aus Elementrechner · Umgebung · Freigabe s-… v n" ("from Elemental Calculator · environment · share s-… v n");
  after a change of value or unit it reads "hier geändert" ("changed here"). **Project index …** (*Projektindex …*,
  header) takes over an index value with the origin "↳ Projektindex g-…". The table of quantities in the report names
  the origin. *Herkunft* ("origin") shows the chain back to the measurement file.
* Header: tabs, DEG/RAD, **complex** (*komplex*), project index, **⋯** (manage environments, save/load file), DE|EN,
  To report. The variables fold into a narrow bar **Variables (n) ▸** (*Variablen (n) ▸*); the library is closed at
  the start. Header, bar and overview are available in German and English; the rest of the page is still German.
* Formula cards that need each other (also through derived values) are marked as a **circular reference**
  (*Zirkelbezug*).

## Layout: variables and sheets

* **Variables** (*Variablen*, left panel): name, value and unit. The name is free (`v`, `Geschwindigkeit`,
  `Dicke Blech`, umlauts allowed; spaces become `_`), the value may be an expression (`2*3`, `1e-3`), the unit is
  typed freely (`km/h`, `N/mm^2`, `kg/m` …).
* **Recognition:** while you type, the Rechner suggests the **role** in the formulas from name and unit, also for
  typos and synonyms: "Geschweindigkeit" in m/s, "Tempo" or "Geschw" become *v* (velocity), "Gewicht" ("weight") in
  kg becomes *m*, "Strecke" ("distance") becomes *s*. For ambiguous words the unit decides ("Spannung" in MPa → *σ*
  (stress), in V → *U* (voltage)); without a unit the candidates are offered for selection (*Meinten Sie …*, "Did you
  mean …"). A recognised variable "stands for" *v*: formulas, derive and search for missing values treat it like *v*;
  in calculation lines both names work (`Geschwindigkeit/t` and `v/t`). If *v* is already taken on the same sheet,
  the role stays free and *v1*, *v2* … are offered. *ändern* ("change") shows all suggestions, *keine Rolle* ("no
  role") and the kind of quantity by hand.
* **Names with an underscore:** the part before the underscore suggests the quantity, the part after it only tells
  values apart. `v_0` and `v_f` are two separate velocities. Only a whole name from the library takes that symbol's
  role (`v_0` for *v0*, `E_a`). Capital `V_F` without a unit suggests volume, because *V* is the library's symbol for
  volume. Velocity is offered in the list, and with `m/s` it is chosen automatically.
* If a name matches nothing, the unit determines the kind of quantity (`x1` in mm → length). For units without a
  predefined kind (e.g. kg/m) a kind "quantity in kg/m" is created: the variable calculates with its unit in
  calculation lines but is not inserted into formulas automatically.
* Measurement units from the lab and environmental analysis have a kind as well: `pH` (scale, not picohenry),
  µS/cm (conductivity), %RH, NTU/FNU, AU, °dH, lx, dB, Gy/Sv, kat, CFU/mL and others. A pH value is inserted into
  formulas as a number (e.g. c(H⁺) from pH). Scales (pH, dB, NTU, FNU, FAU, AU) cannot be converted into each other
  or into %.
* Under *gilt in* ("applies in") you see where the variable is inserted: *alle* ("all", including future sheets) or
  individual sheets. Clicking a sheet while "all" applies restricts the variable to that sheet; after that, every
  click switches a sheet on or off.
* **Sheets** (*Blätter*, centre): coloured boxes, each a worksheet of its own. The head shows the variables that apply
  there (a click removes one, ＋ adds one), plus *ableiten* ("derive"), fold, duplicate, remove. This way, for example,
  two variants with different masses can be calculated side by side.
* **Library** (*Bibliothek*, right): formula collection (a click creates a card on the selected sheet) and
  functions/constants (a click inserts into the last used input line).

## Calculation lines

At the bottom of each sheet, *Rechnung eingeben* ("enter a calculation"); Enter creates the line. Lines can be
edited directly (Enter: new line, Backspace in an empty line: delete, arrow keys: move). Each line knows the
variables of the sheet, the results of the formula cards, the derived values and the assignments of the lines above:

| Input | Meaning |
|---|---|
| `2(3+4)^2`, `5!`, `2pi`, `3e-4` | implicit multiplication, power, factorial, power of ten |
| `sin(30)` | angle according to the **DEG/RAD** setting (top) |
| `k = 2*v`, `f(x) = x^2 - 2` | assignment and user function (valid in the following lines) |
| `m = 2 kg`, `a = 9,81 m/s^2` | number with a unit. A compound unit stays a unit even if the page defines `m`. A single name the page defines stays the variable (`m = 3`, then `y = 2 m` is 6) and the line says so; `L = 3 [m]` always means the unit. If every name of a compound is a page name or a usual algebra letter (`s = 0.5 a t^2`), it is read as algebra, also with a note |
| `3 m + 20 cm`, `2 kW*3 h`, `5 m/s + 2 km/h`, `2 bar + 3 psi`, `100 °C`, `sin(30 deg)` | **units inside an expression**: a number followed by a known unit is one quantity (`6 m/3 s` is (6 m)/(3 s), `3 m^2` is 3 m²). A word is read as a unit only if the sheet has no variable of that name (`3 m` stays 3·`m` when the page defines `m`; `3 [m]` always means the unit), a single letter needs a space after the number (`2m` stays 2·m), and `a`, `d`, `t`, `u` never count as units without brackets. The result is in SI; `-> kWh` converts. `°C`/`°F` are absolute temperatures, so `10 °C - 5 °C` is 5 K. `deg`/`rad` give the number in the current angle mode. Equations (`3 m * x = 6 m^2`) are not read this way |
| `3 m + 2 s`, `exp(3 m)`, `ln(c)` with `c` in mol/L | a real unit mismatch is an **error on the line** ("Einheiten passen nicht"), also for functions that need a plain number (`exp`, `sin`, `ln`, `log10`: write `ln(c/(1 mol/L))`). Temperature ± a plain number (`T - 273.15`) stays allowed and has an unknown unit |
| `round(2.5)`, `round(-2.5)`, `round(2.675, 2)` | **half away from zero**: 3, −3, 2.68 (applied to the shortest decimal text of the number, so 2.675 rounds to 2.68 as written). Only the `round` function; the display rounding of results is unchanged |
| `0.1*3 == 0.3`, `sqrt(2)^2 == 2` | `==` and `!=` compare with a relative tolerance of 1e-12 (`|a − b| ≤ 1e-12·max(|a|, |b|)`); a comparison with 0 stays exact |
| `limit(sin(x)/x, x, 0)`, `limit(1/x, x, 0, "+")`, `taylor(exp(x), x, 0, 4)`, `simplify(…)`, `expand((x+1)^3)`, `factor(x^2-5x+6)`, `solve(a*x^2 + b*x + c = 0, x)`, `solve(x + y = 3, x - y = 1, x, y)` | exact results with SymPy (optional; runs in radians, refuses degree mode; names with a unit are refused; names that are plain numbers on the sheet are inserted). The call stands alone in the line or after `name =`; a number comes out as a normal result, a term as an exact result that later lines can use. `taylor(f, x, x0, n)` is the polynomial up to degree n; `series` is the same. A call that takes longer than 10 s is abandoned |
| `f'(x)`, `f''(x)`, `f'(3)` | symbolic derivative of a function: with `f(x) = x^2`, `f'(x)` gives 2x, `f''(x)` gives 2, `f'(3)` gives 6 |
| `diff(sin(x^2), x)`, `diff(x^3, x, 2)`, `d/dx(x^3)`, `d²/dx²(x^4)` | symbolic derivative of an expression; with a value for x the line shows the number, the unit is divided by the unit of x. `d/dx` is a quotient only if the page defines `d` or `dx` |
| `inv(A)*b`, `A'`, `A^T`, `A^H`, `A[2,1]`, `det(A)*2`, `A^2+E` | matrices from the Matrices tab (valid on every sheet). Vectors are columns: `v^T*w` is the scalar product |
| `inv(A) = Q`, `adj(A) = Q`, `eig(A) = Q`, `rref(A) = Q` | the result is assigned to the free name on the right |
| `AB = C` | with matrices `A`, `B` and no name `AB` on the page: read as `A*B = C`, with a note. A defined `AB` always wins |
| `A*X = B`, `X*A = B` | solves for the free matrix `X`; singular and contradictory systems are reported as such |
| `integral(f(x), x, 0, 2)`, `deriv(x^3, x, 2)`, `nsolve(x^2 == 2, x, 1)`, `sum(k^2, k, 1, 10)` | calculus |
| `integral(x^2, x)`, `integral(x^2)` | antiderivative with `+ C`; later calculations use C = 0 |
| `mean(L)`, `std(L)`, `linreg(x, y)`, `polyfit(x, y, 2)`, `roots([1,0,-4])` | statistics, polynomials |
| `v/t`, `E_kin -> kJ` | calculates in SI with units; `->` converts |
| `T2 - T1 -> °F`, `dT -> Δ°C` | a temperature difference is converted without offset (shown as Δ°F); `Δ` forces a difference |
| `sqrt(-4)` with **complex** on | complex results, `2 + 3i` |
| `L = eig(R)` with complex eigenvalues | stays complex in later lines (`L*2`); functions for real numbers (`max`, `floor`, `dot`, integrals, …) refuse it with a message. The Matrices tab stores complex results too and shows them read-only |

With `v` = 72 km/h and `t` = 8 s, `v/t` gives **2.5 m/s²**. ★ marks a line for the report (default: on).

**Own variables in calculation lines:** `50/3 = u` (name on the right) and `u = 50/3` (name on the left) create `u`;
the unit comes from the expression (`v*t = s_w` has m). `u` applies in the following lines of the same sheet. The
**⇄** button on such a line offers:

* **Use it on the other sheets too** (*Auch auf den anderen Blättern verwenden*) – the other sheets see `u` as a
  button "u ← Blatt 1". If two sheets pass on the same name, the first sheet's applies; the line shows a warning.
* **To another environment …** (*An eine andere Umgebung …*) – choose an environment and **live** or **snapshot**
  (*Momentaufnahme*). There `u` appears as a variable with the origin "↳ aus Umgebung …" ("from environment …");
  with "live" it changes along as soon as `u` is recalculated here, the snapshot keeps the current state.
  **⇄ Connections** (*⇄ Verbindungen*) in the header lists all connections (change, disconnect); on the overview they
  appear as arrows between the environments and can be drawn there as well.

The same **⇄** sits on solved equations and on the result of a formula card. Solved quantities and card results go to
other sheets and environments with their unit. **To the project index …** (*In den Projektindex …*) in the same menu is
the route to other modules: every module can read the index, and the Rechner takes values from it as variables. Line
values also carry their uncertainty u; card results and solved quantities are calculated without one.

**Inserting matrices:** above the calculation lines of each sheet, the matrices from the Matrices tab are shown as
buttons (name and size); a click inserts the name at the cursor of the last used line. While you type, an
**autocomplete** suggests matrices, variables, values of the sheet, constants and functions (↑/↓ choose, Tab or
Enter accept, Esc closes). If the result of a line is a matrix or a vector, *→ Matrix* stores it under a name in the
Matrices tab, so that it can be used there and on all sheets. A number calculated from a matrix (`det(A)`, `rank(A)`)
has **→ Value** (*→ Wert*) in the same place.

**Storing matrix results:** in the expression field of the Matrices tab, `D = adj(A)` and `A*B = C` store the result
under the new name at once. If the name already exists it stays unchanged and **Store** (*Speichern*) overwrites it
after asking. A calculation line behaves like any assignment: `A*B = C` gives `C` a new value on that sheet from that
line on, also when `C` was defined before. Complex results are stored the same way, listed as *complex* and shown
read-only, because the number grid cannot edit complex cells; they can be used in lines and operations and stay in
saved workspaces and reports.

**Matrix properties:** the Matrices tab recognises 145 properties (unit, singular, orthogonal, positive definite,
nilpotent and so on) and shows those that apply, with the rank, trace and condition number. *All properties* lists
each one with its definition and source. *All operations* holds 155 functions and 15 decompositions with a search.

**Matrices with variables:** type a name into a cell, for example `a`. Pick the properties the matrix should have and
choose **Solve**. The result is the values of the variables, a proof that the goal is impossible, or a note that it
could not be decided. A solution can be stored as a matrix.

**Names in card fields:** a field of a formula card takes any name from the sheet, even if it differs from the
equation's symbol, or an expression such as `2*F_max`. The value and its unit come from the sheet. A mistyped name
gets a message with a suggestion and nothing is calculated.

If two lines on a page would both determine the same unknown (`x^2 = k` and `x + y = k; x - y = 2`), both lines say so
and name each other instead of reporting a circular reference.

**Any order:** lines may stand in any order; the Rechner works out which line needs which and calculates definitions
first. Write the result first and define its inputs below it:

```
z = y + x
y = 5
x = f(t) = t^5 - 3
t = 3          → z = 245
```

A dot after the line number means the line is calculated at another position (the tooltip says which). On hover,
▴/▾ beside the number move a line; in a line, Alt+↑/↓ does the same. Lines that need each other in a circle get an
error. In the report the lines appear in calculation order, so every name is defined before it is used.

**Names not defined yet:** a line that uses a name nothing defines shows what it can: `z = y + x` with `y = 5` gives
*z = 5 + x* ("x noch nicht definiert"), and `w = 2*z` then gives *w = 2·(5 + x)*. Define x anywhere on the sheet and
the numbers appear.

**Ranges, lists and sliders** turn a value into many:

| Line | Gives |
|---|---|
| `t = 0..10 step 0.5` or `t = 0..1 count 5` | evenly spaced values |
| `t = [1; 2; 5; 7.5]` | these values |
| `t = eps` (a dataset column), `t = linspace(0, 1, 50)` | the values of the list |
| `t = 0..5 slider` | one value, set with a slider under the line |

Every line that uses `t` then gives a list: the line shows *n Werte*, a small curve and, folded, the value table.
With a slider, the dependent lines show their value at the slider position and a small curve over the whole slider
range. *→ Grafik* puts the line into the graph as a curve that follows the line when it changes. In the report each
such line gets a value table, a figure and a CSV.

## Measurement uncertainty

A value line can carry its uncertainty after `±` (or `+/-`); the unit stands at the end:

| Line | Meaning |
|---|---|
| `x = 5,0 ± 0,1 mm` | standard uncertainty u = 0.1 mm |
| `y = 2,0 ± 0,2 (k=2) s` | expanded uncertainty U = 0.2 s with coverage factor k = 2 (u = U/k) |
| `T = 20 ± 0,5 rect °C`, `a = 1 ± 0,3 tri` | limits ±a of a rectangular or triangular distribution (u = a/√3, a/√6) |

Lines without `±` behave exactly as before. The small **±** button on a value line (and on a variable) opens the
shared uncertainty editor: several components, repeated measurements (mean, s, s/√n), instrument classes from the
shared library. Every line that depends on such inputs shows **value ± U**; a click on it folds out the budget and
**Compare methods** (*Verfahren vergleichen*: GUM, Monte Carlo, Gauss, worst case side by side).

* The uncertainty is propagated through the whole chain of lines (any order, `->` conversions included). Each input
  enters once, so a value that appears twice (`s = x + x`, or `w = v·y − x` with `v = x/y`) keeps its correlation.
* **Uncertainty** (*Messunsicherheit*, folded under each sheet): method (default GUM, k = 2), coverage probability,
  correlations between inputs (r), own instruments.
* Values passed on to other sheets or environments carry their standard uncertainty; across sheets the correlation
  with the original inputs is not kept.
* Results of formula cards and derived values are taken as exact (the line says so); range and list lines get no
  uncertainty.
* In the report: `value ± U` values, a budget table per result, the method in the methods text with JCGM 100 as
  source; the ± inputs travel with the report so that **Refresh** recomputes them.

## Dataset as variables

At the bottom of the variable bar, **Dataset as variables …** (*Datensatz als Variablen …*) opens the datasets that
Data Purification (*Datenaufbereitung*) has shared with the Rechner. After choosing a dataset, tick numeric columns
and choose **follows (newest version)** (*folgt (neueste Version)*) or **pinned (this version)** (*fest (diese
Version)*). Each chosen column becomes a list that applies on all sheets:

* Name = column key (`sigma`, `eps`, `F`); reserved names get `_ds` appended (`e` → `e_ds`).
* Values in SI units, the column's unit is kept: `mean(sigma)` gives Pa, so does `sigma/eps`, `max(F)` gives N,
  `mean(sigma) -> MPa` converts. Also `std`, `var`, `sum`, `len`, `trapz`, elements (`sigma[2]`).
* Excluded rows (marked "excluded") and rows with a gap in one of the chosen columns are dropped from **all** chosen
  columns, so that the lists match pairwise.
* `linreg(eps, sigma)` shows k, d and R², each with its unit (k in unit of y/x, d in unit of y);
  `linreg(eps, sigma)[1]`, or `fit = linreg(eps, sigma)` followed by `fit[1]`, keep the unit of the slope.
* A variable or matrix of the same name takes precedence; the bar reports the hidden column.

Below the column buttons (a click inserts the name into the last used line) the **Origin** (*Herkunft*) is shown:
title, share ID, version, follows/pinned and how many rows are used. A pinned binding offers **update to vN**
(*auf vN aktualisieren*) as soon as a newer version exists; a following binding calculates with the newest version on
every calculation (and when you return to the page). The binding is stored in the environment's working state, the
values are not – they come from the share each time. In the report, the *Methods* section names dataset, share ID and
version as soon as a calculation line uses such a variable; the version used is stored in the report's source (so it
is protected from deletion). **Refresh** in the editor takes the newest version for "follows" and the remembered one
for "pinned".

**Import a dataset …** (*Datensatz importieren …*; graph, variable bar or overview) opens the shared import window.
It lists all datasets of the project, those shared with the Rechner first, with search, preview and the choice between
"follows" and a fixed version. After that the dataset goes **Into the graph** (*In die Grafik*) or is bound **As
variables** (*Als Variablen*). From the overview, the target environment is chosen as well, or a new one is created.

## Solving equations and systems of equations

* A calculation line with `=` and exactly one unknown quantity is solved for it: `x^2 - 3 + x = 0` gives
  x₁ = (−1 − √13)/2 and x₂ = (−1 + √13)/2.
  - Polynomials up to degree 2 and rational roots are solved exactly, everything else numerically.
  - The unit of the unknown follows from the other quantities (`0.5*m*v^2 = Ek` gives v in m/s).
  - Conditions restrict the solutions: `…, x > 0`.
* Several solutions are stored as `x_1`, `x_2` …. `x` itself applies if there is exactly one solution or one is
  chosen. A numerical search shows at most 12 solutions (polynomials show all their real roots). Periodic functions
  get a note.
* **Solve a system of equations** (*Gleichungssystem lösen*) on the Matrices page, or `;` between equations in one
  line (`2x + 3y = 1; x - y = 2`):
  - Linear systems show A, b and the row echelon form. The result is a unique solution, a family of solutions with
    free parameters, or "no solution" with the least-squares solution.
  - Nonlinear systems are solved with Newton's method from several starting points.
  - A, b and the solution can be stored as matrices `A`, `b`, `xsol`.
* The **∫Σπ symbol picker** (tooltip *Symbols and templates* / *Symbole und Vorlagen*) at the inputs opens **drawn
  templates**: integral with limits, d/dx, d²/dx², derivative at a point, sum, product, square, cube and n-th root,
  fraction, power, absolute value, exponential, logarithm with base, case distinction, numeric solve, vector, matrix,
  determinant, inverse, adjugate, norm, cross and dot product, equation, system of equations (a brace with one equation
  per row and a button for another row), condition on the solutions (a button switches between >, ≥, < and ≤), own
  function, and the plain function keys (sin, cos, tan, ln, lg, mean, std, identity matrix). Equations, systems and
  function definitions also reopen drawn; a plain assignment such as `y = 2` stays text. The template is drawn in the
  input line itself. Click a box and fill it in; Tab and Shift+Tab move between
  boxes, Enter applies, Esc restores the line, Backspace removes an empty template. Choosing another template while a
  box is active nests it there. A line that contains a template opens drawn again when you click it. The saved form
  stays the text form (`integral(x^2, x, 0, 1)`), which is also what the calculation reads.

## Formula cards, derive, search for missing values

* *Werkstoffe* ("materials", third library tab): search 136 materials (metals, polymers, ceramics, glasses,
  composites, fibres, semiconductors, natural materials) and open a card with each value, its value kind (typical,
  minimum, middle of range) and source; ⚠ marks values not yet checked against the source. A click on a value inserts
  `mat("…", "…")` into the last used line. In a line, `mat("1.4301", "Rm")`, `E_mat("Cu")`, `Rp_mat("S235JR")`,
  `rho_mat("PE-HD")`, `a_lat("Fe-rein")` or `D_diff("C", "γ-Fe", T)` give the value in SI with its unit; names and
  properties autocomplete after `mat("`. The report cites the source of every value used. Computed Materials Project
  values can be added with `python tools/fetch_optional_data.py mp` (own free API key in `MP_API_KEY`); they appear as
  separate entries "… (berechnet, mp-…)".
* *Formeln* ("formulas", 365, sorted by field and searchable): mechanics, strength of materials (tensile test,
  bending, torsion, buckling, fracture mechanics with K_I, hardness), geometry, heat, fluid mechanics, electrical
  engineering, optics/microscopy, mathematics, **materials science** (crystallography, diffusion, phase
  transformations, strengthening, creep, fatigue, fracture and Weibull, composites, polymers, semiconductors,
  corrosion, steels, performance indices) and **chemistry**:
  - *Acids and bases:* pKa/pKb, ion product, pH of strong acids/bases, **weak acids and bases** (approximation and
    exact quadratic solution, e.g. 0.1 M acetic acid with pKa 4.76: pH 2.88), degree of dissociation, Ostwald's
    dilution law, Henderson–Hasselbalch, buffer capacity, ampholyte, diprotic acid, equivalence point of weak acids,
    titration.
  - *Solubility and equilibrium:* solubility product (AB and AₓBᵧ), pKsp, Kc ↔ Kp.
  - *Thermodynamics:* ΔG = ΔH − TΔS, crossover temperature, ΔG° = −RT ln K, ΔG = ΔG° + RT ln Q, van 't Hoff,
    Clausius–Clapeyron, heat of reaction, Kirchhoff.
  - *Electrochemistry:* Nernst, ΔG = −zFE, K from E°, cell potential.
  - *Colligative properties:* molality, mole fraction, Raoult, boiling-point elevation, freezing-point depression,
    osmotic pressure.
  - *Kinetics:* zero, first and second order with half-lives, Arrhenius (two temperatures), Eyring.
  - *Gases:* molar volume, Dalton, van der Waals.
  - *Radioactivity:* decay law, half-life, mean lifetime, activity (also time-dependent and from the mass), remaining
    fraction, specific activity, mass defect. Units Bq, Ci (with prefixes), Da.
* **Sources:** every formula names its source (textbook with keyword, or standard), every constant its own (CODATA
  2022, SI Brochure, IUPAC Green Book). The formula card shows "Quelle: …" ("source: …") and the origin of the
  constants used, and so does the tooltip in the library. In the report every worked calculation cites its formula
  and its constants (`\cite`); the calculation lines cite the constants used. The constants are the CODATA 2022
  values.
* In the card, the sheet's variables are inserted, but only if symbol **and** kind of quantity match (the `a` of the
  crack length is not the `a` of the acceleration). If there is exactly one variable of a kind and exactly one
  quantity of that kind in the formula, it is taken as well. Via *Quelle* ("source") each quantity can be assigned
  explicitly (variable, line of the page, derived value, result of another card on the same sheet) or left free.
* **Values from the page:** a calculation line such as `m = 2 kg` feeds the quantity `m` of a card on the same sheet if
  the dimension fits; a number without a unit counts in the SI unit of the quantity. The card shows *from line: m*
  (*aus Zeile: m*). A value typed into the card overrides it, and a variable of the sheet goes before a line. Values
  passed on from other sheets are used the same way.
* If exactly one quantity is missing, it is calculated. **Click a quantity's button** in the card's list to calculate
  that one: the others become the inputs. A second click returns to automatic. The rearranged formula, the inserted values and the result (unit selectable) are shown. Formulas that cannot be
  rearranged in closed form are solved numerically (also double roots without a sign change); several solutions are
  offered for selection. If all quantities are given, the card checks the formula; the tolerance follows from the
  number of digits typed for the inputs.
* **Solve for any quantity:** click its button in the card, or hover a formula in the library and click one of
  its quantities under *berechnen:* to insert it already solved for that quantity. The card header then shows the
  rearranged formula (the original form is in its tooltip). While values are missing, the card shows the rearranged
  formula with the known values inserted, e.g. *m = E_kin / (4,5 J/kg)* for v = 3 m/s, and what is still missing.
* *ableiten* ("derive"): general laws (marked *auto* in the collection) calculate further values from the variables,
  also over several stages (from `v` and `t` follows `a`, with `m` further `F`). ⇣ takes a derived value over as a
  variable of this sheet.
* *Gesucht …* ("wanted …") lists all formulas that yield a quantity, sorted by the number of missing values, with
  hints on how a missing value could be obtained. ＋ creates the missing value as a variable of this sheet.

## Graph

As in Desmos: a list of expressions on the left, the canvas on the right. Drawing happens while you type.

| Expression | gives |
|---|---|
| `y = x^2 - 2`, `f(x) = sin(x)/x` | function of x |
| `f'(x)`, `y = f''(x)`, `diff(sin(x^2), x)`, `d/dx(x^3)` | derivative as a curve; the row and the report legend show the derived term (`f'(x) = 3·x^2`), also a constant one (`f''(x) = 2`) |
| `y'`, `y''`, `diff(y, x)` | derivative of the curve `y = …` nearest above this row (otherwise the first one on the page) |
| `a = 1.5` | slider (▶ plays; limits left/right clickable) |
| `y = a x^2 + b` | missing names offer *Schieberegler anlegen* ("create slider"); `ax` counts as a·x, `sinx` as sin(x) |
| `x^2 + y^2 = 9`, `x = y^2` | equations in x and y |
| `(cos(t), sin(t))`, `r = 1 + cos(θ)` | parametric and polar curves (range below the line) |
| `(2, f(2))` | point |
| `integral(f(x), x, 0, 2)` | value |
| table (＋ → *Tabelle*), `y1 ~ m x1 + b` | measured values (paste from Excel) and regression with parameters ± standard uncertainty (95 % interval in the tooltip), R² and a warning if the fit did not converge |
| formula curve (＋ → *Formelkurve*) | result of a formula card over one of its quantities |

The coloured circle shows/hides, right-click chooses the colour. Dragging pans, the mouse wheel zooms (Shift only x,
Alt only y). A click on a curve marks roots, extrema and intersections (a click on a point shows the coordinates),
press and hold traces the curve. ⚙ contains grid, view window, equal scaling, the choice of which sheet the variables
come from, and the labelling for the report. The camera remembers the view for the report.

**Large datasets:** the values stay on the server, the page receives only the visible points. Up to 4000 points all
are sent to the page. Above that, one point per screen cell is shown, for lines minimum and maximum per segment, so
that no peak is lost. Zooming reloads. The server draws the report figure, thinned in the same way to the figure's
resolution.

**Fit …** (*Anpassen …*) on a dataset or table row:
* Models: straight line, line through origin, polynomial of degree 2/3, logarithm, exponential, power, Arrhenius,
  Michaelis–Menten.
* Each model can be fitted **linearised** (*linearisiert*; unweighted straight line through the transformed values)
  or **direct** (*direkt*; least squares in y, default for new fits; uses every point at which the model is defined).
  The range is set by dragging in the graph. Linearised Michaelis–Menten is labelled Lineweaver–Burk with a note on its
  bias.
* Result: parameters ± standard uncertainty with units (the 95 % confidence interval is in the tooltip), R², the
  linearised plot with residuals and the curve in the graph. Arrhenius gives Eₐ in kJ/mol and converts °C to K.
* **→ Variables** (*→ Variablen*) takes over the parameters. In the report, table and figure appear with dataset and
  version.

## Report

**To report …** (only visible inside Folio Lab) produces:

* *Worked calculation*: for each formula card the rearranged formula and the inserted values (`\[ … \]`, without
  amsmath), with several sheets one section per sheet,
* *Table of quantities* (booktabs): symbol, name, value, origin (sheet, or Elemental Calculator share or project index
  with version),
* *Values* for `\labval{<report>}{<key>}`; card values are called `k1-m` etc., with several sheets `u2-k1-m`,
* *Plots* as vector PDF plus CSV of the curve points, regressions with parameters and R²,
* the *calculation lines* marked with ★ and the *matrices*.

**Refresh** in the editor recalculates everything from the stored working state, **English/Deutsch** switches the
language.

## Export

**Results as CSV** (menu ⋯ in the header): every calculation line with its value and unit plus the quantities of each
sheet; lists and matrices give one row per entry (`Index` column). UTF-8 with byte-order mark, German: `;` and a decimal
comma, English: `,` and a decimal point. **Graph as image (PNG)** saves the plot as drawn on the Graph tab (white ground).

## Technical notes

**One sheet context.** Everything that evaluates an expression for a sheet (graph rows, the plot of a report, the matrix
window, the equation-system box, matrix cells, the curve of a formula card) gets the whole working state and the sheet
it is about, and the server builds the context with `workspace.sheet_context` (quantities, variables of the lines,
imports, dataset columns, user functions, units). `k = 5` in a line is therefore usable in `y = k*x`, in `A*k` in the
matrix window and in the plot of the report. Never send a reduced copy (`S.vars`) to an evaluating route; use
`sheetBody()` on the page. The context is cached per working state, so panning a graph does not recompute the sheet.


Calculation core in the SDK, shared with FTIR, Tensile test and TGA: `sdk/python/labcalc/units.py` (units, kinds of
quantity, constants), `expr.py` (parsing and evaluation, only permitted expressions, no `eval`), `deriv.py` (symbolic
derivatives and simplification), `render.py` (LaTeX/HTML, rearranging), `sources.py` (sources for formulas and constants); `rechner/{units,expr,render}.py` only
forward to them. In the module: `library.py` (formula collection), `solver.py` (worksheet, derive, search),
`recognize.py` (recognise variables from name and unit, synonyms), `workspace.py` (sheets and scopes; internally still
`envs`), `graph.py` (expression list of the graph: classification, sliders, implicit curves, regression, special
points), `console.py`, `plots.py`, `bundle.py`, `server.py`, `dsvars.py` (resolve dataset bindings: columns as lists
with units). The server is stateless: the page sends the working state with every request (`/api/workspace`,
`/api/graph`).

New formulas: in `library.py` one line `EQ(id, field, topic, "lhs = rhs", Name, name, {symbol: "kind|label|label"}, auto=…)`.
Variables without an entry take the default from `SYMBOLS`. The source comes from `SECTION_SRC` (per field/topic) or
`SRC_OVERRIDE` (per formula), keys from `labcalc/sources.py`. The tests check every formula for unit consistency,
that every variable can be solved back, and that every formula and every constant has a source.

Start without Folio Lab: `python -m rechner.server` (port 8767). Tests: `python -m unittest discover -s tests`.
