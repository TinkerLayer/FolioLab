# Elektrochemie (electrochemistry measurements): methods

Ticket EC-10 of [ELECTROCHEMISTRY.md](../ELECTROCHEMISTRY.md). Since suite 0.9.15 the measurement module
`elektrochemie` exists (section 7). This page describes the SDK engines it uses (suite 0.9.6 onwards), the evaluation
it shares with the former Werkstoffe tool "Elektrochemie" (sections 5 and 6) and the module itself. Data sources, units
and tests are listed per engine.

## 1 Voltammetry and chronoamperometry (`labcalc/voltammetry.py`)

Units: electrode area A in cm², diffusion coefficient D in cm²/s, concentration C in mol/L (converted to mol/cm³),
scan rate v in V/s, time t in s, rotation rate ω in rad/s (`rpm_to_omega`: ω = 2π·rpm/60), kinematic viscosity ν
in cm²/s (default 0.01, water at about 20 °C), currents in A. R = 8.314462618 J/(mol·K), F from `chem.FARADAY`.
Formulas after Bard & Faulkner (2001).

| Function | Formula | Inverse |
|---|---|---|
| `randles_sevcik(n, A, D, C, v, T)` | i_p = 0.4463·n·F·A·C·√(n·F·v·D/(R·T)) (reversible couple) | `diffusion_from_scan_rates`: slope s of i_p against √v, D = (s/(0.4463·n·F·A·C))²·R·T/(n·F) |
| `cottrell(n, A, D, C, t)` | i = n·F·A·C·√(D/(π·t)) | `diffusion_from_cottrell`: slope s of i against t^(−1/2), D = π·(s/(n·F·A·C))² |
| `levich(n, A, D, C, ω, ν)` | i_L = 0.620·n·F·A·D^(2/3)·ω^(1/2)·ν^(−1/6)·C | `diffusion_from_levich`: slope s of i_L against ω^(1/2), D = (s/(0.620·n·F·A·ν^(−1/6)·C))^(3/2) |
| `koutecky_levich(ω, i)` | 1/i = 1/i_k + (1/B)·ω^(−1/2) | intercept → i_k, slope → B; an intercept ≤ 0 is refused (no kinetic part) |

The straight lines go through the origin by default (`origin=True`); with `origin=False` they have an intercept,
which then shows a background current. Each fit returns slope, intercept, R² and the standard error of the slope.

**Cyclic voltammogram (`cv_peaks`).** One cycle. The vertex is the extreme potential. The vertex point counts with
the forward sweep. The anodic peak is searched on the branch towards positive potentials, the cathodic on the other.
Each branch gets a straight baseline through its first 15 % (`foot`). The peak is the largest distance from that
baseline. Results: E_pa, E_pc, ΔE_p, E_1/2 = (E_pa + E_pc)/2, i_pa and i_pc above the baselines, |i_pc/i_pa|, and
ΔE_p,rev = 2.218·R·T/(n·F) (57 mV/n at 25 °C). "Reversible" means ΔE_p ≤ 1.25·ΔE_p,rev and a ratio between 0.8 and
1.25. The baseline is a straight extrapolation of each branch's foot. Nicholson's correction of the reverse peak is
not applied, so the ratio is an estimate.

## 2 Impedance (`labcalc/eis.py`)

**Circuits.** A circuit is written as a string. The elements are R, C, L, Q (constant-phase element, parameters Q
and α) and W (semi-infinite Warburg, σ), each followed by a number. `-` joins elements in series, `p(a, b, …)` in
parallel, and both can be nested. Examples: `R0-p(R1,C1)` (simplified Randles cell), `R0-p(R1-W1,Q1)` (with
diffusion). Element impedances, after Orazem & Tribollet (2008): Z_R = R, Z_C = 1/(jωC), Z_L = jωL,
Z_Q = 1/(Q·(jω)^α), Z_W = σ·ω^(−1/2)·(1 − j). Frequencies are given in Hz.

**Fit.** Complex non-linear least squares. The residuals (Z_model − Z)/|Z| of the real and imaginary parts are
stacked (modulus weighting). Q, R, C, L and σ are fitted as logarithms, so they stay positive; α is fitted through
a logistic map onto (0, 1). The minimiser is the Levenberg–Marquardt of `labcalc.fitting`. Standard errors come
from the Jacobian, converted back by the delta method. If no start values are given, they are read from the
spectrum: the high-frequency real part for the first R, the low-frequency real part minus it for the others, and
the frequency of the largest −Z'' for C and Q (α 0.9). Parameters can be held fixed. The result gives the
parameters, standard errors, χ², reduced χ², convergence, the fitted spectrum and the largest relative residual.

**Derived.** `cpe_capacitance(Q, α, R)`: effective capacitance of a CPE in parallel with R,
C = Q^(1/α)·R^((1−α)/α) (Hsu & Mansfeld 2001). `exchange_current(R_ct, A, n, T)`: i_0 = R·T/(n·F·R_ct),
j_0 = i_0/A (Bard & Faulkner).

Not yet included: a Kramers–Kronig check, finite-length Warburg elements, fitting several spectra together.

## 3 Cycler data (`labcalc/cycler.py`)

Units in: t in s, I in A, U in V. Units out: mAh, Wh, mAh/V.

- **Segments:** charge, discharge and rest come from the sign of the current. `charge_positive` sets the sign
  convention. |I| below 1 % of the largest |I| counts as rest.
- **Cycles:** a cycle column is used if given. Otherwise a new cycle begins with every charge that follows a
  discharge (`first="discharge"` turns this around).
- **Capacity and energy:** Q = ∫|I|dt and E = ∫|U·I|dt by the trapezoid rule. The last value of a run is held until
  the next sample, which is exact for step-sampled constant currents.
- **Efficiencies:** CE = Q_dis/Q_ch, EE = E_dis/E_ch, and the mean discharge voltage E_dis/Q_dis.
- **Fade (`fade`):** retention Q_dis,k/Q_dis,1, and a straight line through Q_dis over the cycle number (loss per
  cycle in % of the first cycle). It also gives the first cycle below the limit (default 80 %); if no cycle is below
  it, the cycle is extrapolated along the line and marked as extrapolated.
- **dQ/dV (`dqdv`):** for one half-cycle, Q is averaged at equal voltages, interpolated onto an even voltage grid
  (`dU`, default 5 mV) and differentiated by central differences. A moving average over `smooth` points (default
  5) can follow. A discharge is turned positive. Peaks are local maxima above 10 % of the largest value.

## 4 Instrument files (`labcalc/echem_files.py`, 0.9.7)

`read(text, name)` recognises the text exports of:

- **BioLogic EC-Lab (`.mpt`):** "Nb header lines", tab-separated, decimal comma allowed;
- **Gamry (`.DTA`):** `TAG`, `CURVE`/`ZCURVE` tables with a name and a unit line. Several CURVE tables become
  cycles, and the `LABEL`/`QUANT` lines go into `meta`;
- **CH Instruments (`.txt`):** header line `Potential/V, Current/A`, `Time/sec, …` or `Freq/Hz, …`;
- **PalmSens PSTrace (`.csv`):** the column names are bare units, such as `V,µA`;
- **Arbin and Neware (`.csv`):** `Test_Time(s)`, `Cycle_Index`; `Cycle ID`, `Total Time` as h:mm:ss;
- **Metrohm Autolab NOVA (`.txt`):** `WE(1).Potential`, `WE(1).Current`;
- **any delimited table** whose header row stands above rows of numbers.

**Roles.** Column names are matched to the roles t, E, I, cycle, f, Zre, Zim and Q. The role columns are converted
to s, V, A, Hz, Ω and mAh. A column `-Im(Z)` is turned back into Z''. The measured potential wins over the applied
one, and the total time over a step time.

**Technique guess (`kind`).** The reader guesses the technique from the roles:

- eis: f, Z' and Z'';
- cycler: a cycle column, both current signs and more than 30 min per cycle;
- cv: the potential turns back at least once (sustained for three steps);
- ca: the potential stays within 5 mV;
- ocp: time and potential, no current;
- lsv: potential and current otherwise.

**Limits.** The parsers follow the published layouts of the exports. They are tested with synthetic files written in
those layouts. Only NOVA has been checked against real files (the polarisation and OCP files of the corrosion
course). BioLogic binary `.mpr`, Gamry binary formats and native Arbin `.res` and Neware `.nda` files are not read.

## 5 Evaluation modes (Werkstoffe tool 0.15.0, suite 0.9.8; module since 0.9.15)

First built as an interim tool in Werkstoffe; since suite 0.9.14 the code is the SDK package `labechem` and since 0.9.15
the module `elektrochemie` (section 7) uses the same code. A file opened in the tool is read with section 4. The mode
follows the detected technique and can be set by hand:

- **CV:** peaks of the chosen cycle (section 1) with ΔE_p, E½ and |i_pc/i_pa|; the peak baseline is the straight
  line through the first part of the sweep (fraction settable, default 15 %) and can be drawn. With a table of
  scan rates and peak currents the Randles–Ševčík plot gives D (area, n, T and C typed).
- **EIS:** the circuit (default `R0-p(R1,Q1)`) is fitted with modulus weights in a settable frequency window
  (section 2). Nyquist plot at equal axis scale with the apex marked, Bode plot of |Z| and phase; R_ct, the CPE
  capacitance (Hsu–Mansfeld) and i_0 from R_ct at the typed T and n.
- **Cycling:** capacities per cycle (section 3), per gram when the active mass is typed; coulombic and energy
  efficiency, fade per cycle and the cycle at the limit (default 80 %); dQ/dV of a chosen cycle with smoothing and
  voltage step, discharge drawn negative.
- **Rotating disk** (module 0.2.0, suite 0.9.16; part of the CV/LSV mode): a table of rotation rates (min⁻¹, ω = 2π·rate/60)
  with the limiting current i_L and/or the current i at one potential in the mixed region (µA), and the kinematic
  viscosity ν (default 0.01 cm²/s, water at about 20 °C). **Levich:** line i_L against ω^½ (through the origin unless
  "free intercept"), D = (s/(0.620·n·F·A·ν^(−1/6)·c))^(3/2); needs c. **Koutecký–Levich:** line 1/i against ω^(−½)
  from at least three rows, i_k = 1/intercept, B = 1/slope (section 1). When 1/i_k is below 2 % of 1/i at the largest
  current, the currents count as diffusion limited and i_k is not given: a rule of this tool, not from a standard,
  because such an intercept cannot be told apart from scatter. Views `levich` and `kl` appear only with their rows.
  Each rotation rate may occur once.
- **Chronoamperometry:** i against t^-½ in a settable time window, D from the Cottrell slope.
- **Polarisation curve** (Werkstoffe 0.16.0, suite 0.9.10): see section 6.
- **Open-circuit potential** (module 0.4.0, suite 0.9.24): a record with time and potential and no current (kind
  `ocp`, e.g. a NOVA OCP export) is evaluated with the same function as in the Werkstoffe corrosion tool
  (`labcalc.polarisation.ocp_summary`, `docs/methods/werkstoffe.md` section 11.1): E_OCP = mean of the last window
  (default 60 s), drift = slope of a straight line through that window in mV/min, stable when |drift| ≤ the limit
  (default 1 mV/min, in the spirit of ASTM G59 and ISO 17475), and the shape of the record. The reference electrode
  can be chosen; the axis, the values and the report then name it. Before 0.9.24 such a file was read correctly but
  refused by the tool with "Technik nicht erkannt". View `ocp`: record, averaging window, drift line and E_OCP.

Each mode adds its values to the value catalogue (with equation), its figures to the report and its view sources to
the bibliography. The tool does not judge whether a measurement is good; it reports what the file gives.

## 6 Fuel-cell and electrolyser polarisation (`labcalc/polcurve.py`, 0.9.10)

**Water voltages.** For H₂ + ½ O₂ → H₂O(l) the reversible voltage is E_rev = −Δ_rG/(2F) and the thermoneutral voltage
E_tn = −Δ_rH/(2F), from the CODATA key values (Cox et al. 1989) in `thermo.json`: 1.2289 V and 1.4812 V at 25 °C.
Away from 25 °C, Δ_rH and Δ_rS are held at their 25 °C values (Δ_rG = Δ_rH − TΔ_rS). This is an approximation for
liquid water; temperatures outside 0–100 °C are refused.

**Fuel cell.** The curve is fitted with the empirical equation of Kim et al. (1995),
U = E₀ − b·lg i − R·i − m·e^(n·i), i in A/cm². For a fixed n the model is linear in E₀, b, R and m, so the fit is a
variable projection: linear least squares at each n, n first on a logarithmic grid, then refined by golden-section
search. b, R and m must not be negative; a term that would come out negative is set to zero and the rest refitted.
When m·e^(n·i_max) stays below 10⁻⁹ V the mass-transport term is dropped and the fit repeated without it.

**Electrolyser.** U = E₀ + b·lg i + R·i (activation and ohmic losses), linear least squares; a negative b or R is
refused.

**Derived values.**
- Power density P = U·i and its maximum on the measured points (fuel cell only). The page warns when the maximum is
  the last point.
- Apparent exchange current density from the fitted intercept: lg i₀ = (E₀ − E_rev)/b (fuel cell) or
  (E_rev − E₀)/b (electrolyser). This is a property of the electrode only if the Tafel term describes the activation
  loss. With crossover, a large mass-transport term or a curve without a low-current region it is just a fit
  parameter; the page and the report call it "apparent".
- Voltage and efficiency at a reference current density. The voltage comes from linear interpolation on the measured
  points; a reference outside the measured range is refused. Default reference: the power maximum (fuel cell),
  otherwise 1 A/cm² if measured, otherwise the largest measured current density. Efficiency of a fuel cell U/E_tn
  (HHV basis) and U/E_rev; of an electrolyser E_tn/U and E_rev/U.

**Werkstoffe tool.** The mode "Polarisationskurve" takes column E as the cell voltage and |I| divided by the typed
active area as the current density. Rows with i ≤ 0 (open circuit) are left out of the fit. Inputs: device,
area (cm²), cell temperature and an optional reference current density. Views: `polar` (points, model curve,
reference point, E_rev and E_tn lines, fitted b and R, efficiency) and `leistung` (power curve with its maximum;
fuel cell only). Report: paragraph with model, fit quality (RMSE, R²), water voltages and the values at the
reference point. Every value comes with its equation (group `ec-polar`), and the report cites Kim et al. or
Larminie & Dicks and Cox et al.

## 7 The module `elektrochemie` (0.1.0, suite 0.9.15; datasets and figure data since 0.3.0)

**Code.** `modules/elektrochemie/echem`: `server.py` (local page and API, port 8781 when started alone), `tools.py`
(runs `labechem.tool`), `bundle.py` (report through `labsection.build_bundle` with the writers of `labechem.report`
and the values of `labechem.values`), `takeover.py`. There is no evaluation code in the module: Werkstoffe and this
module compute with the same SDK functions, so a file gives the same numbers in both.

**Files.** `.mpt`, `.DTA`, `.txt`, `.csv`, `.tsv`, `.dat`, read with section 4 when the file is loaded. A file that
section 4 cannot read is refused at once with its reason, not later in the tool.

**Report.** Sections `{tool: "elektrochemie", req}`, the same section name as in Werkstoffe. The value keys are
therefore the same (`elektrochemie-Epa`, `elektrochemie2-Rct-R1`, …), and a text that cites a value keeps working
when the measurement moves from Werkstoffe to this module. Refreshing a report rebuilds it from its own source
files in the module that wrote it: old Werkstoffe reports with electrochemistry sections keep refreshing in
Werkstoffe, which keeps the tool on its server for that purpose.

**Taking over from Werkstoffe.** "Aus Werkstoffe übernehmen" lists the Werkstoffe environments of the active project
that hold electrochemistry: the file named in the tool's inputs, or files ending in `.mpt` / `.DTA`. Taking one over
creates a new environment of this module with copies of those raw files (same entry IDs, so the inputs still point
at them), the tool's inputs and view, and a note of where they came from. The Werkstoffe folders are only read:
nothing is moved, renamed, repaired or deleted there.

**Datasets** (0.3.0, suite 0.9.20, ticket IN-3). `/api/dataset/columns` lists the columns of a Datenaufbereitung
dataset; `/api/dataset/file` takes `roles` {E, I, t, cycle, f, Zre, Zim, Q: column}, converts each column with the
dataset's own unit to V, A, s, Hz, Ω or C (`labdataset.in_unit`; a column without unit is taken as it is), drops rows
with an empty cell, and writes a tab-separated table with the headers of section 4 (`Ewe/V`, `I/A`, `Time/s`,
`Freq/Hz`, `Zre/Ohm`, `Zim/Ohm`, `Q/C`, `cycle`) plus a comment line naming the dataset and version. That table is
loaded like a file, so the technique, the evaluation and the report are those of a file. At least E and I, t and I, or
f, Z' and Z'' must be given. Z'' keeps the sign of the dataset.

**Values in and out** (0.3.0). Each figure has a data item with its points (`labsection.Sec.curve`; IN-4): `cv-daten`,
`rs-daten`, `levich-daten`, `kl-daten`, `eis-daten` (Nyquist and Bode), `zyklen-daten`, `dqdv-charge` and
`dqdv-discharge`, `cottrell-daten`, `polar-daten`, `leistung-daten`, `ocp-daten` (0.4.0). The project index gives area, concentration, n, T
and scan rate (the unit decides which fields are offered, the user picks one); results go to the index as before, now
with the first-cycle discharge capacity.

## Tests

The tests use synthetic data. `sdk/python/tests/test_echem_files.py` covers each export layout above: format,
technique, roles, unit conversion, sign of Z'', h:mm:ss times, and refused files. The engine tests are in
`sdk/python/tests/test_electroanalysis.py`:

- **Voltammetry:**
  - Randles–Ševčík against the closed form and against the 2.69·10⁵ form;
  - D recovered from i_p(v) with and without intercept, from a Cottrell transient and from Levich currents;
  - i_k and B recovered from a Koutecký–Levich set, and the purely diffusion-limited case refused;
  - CV peaks on a triangle sweep with a sloping capacitive background, including its point mirror (cathodic sweep
    first).
- **Impedance:**
  - parser and the limits at very high and very low frequency;
  - CPE with α = 1 equals a capacitor; the Warburg value at ω = 1;
  - exact recovery of a Randles cell from automatic start values;
  - recovery of R0-p(R1-W1,Q1) from 0.2 % noise within 3 %, starting from values that are 60 % off;
  - fixed parameters;
  - the Hsu–Mansfeld formula and i_0.
- **Cycler:**
  - three synthetic cycles with 1 % fade per cycle: exact capacities, CE, mean voltage and energy, also with the
    opposite sign convention and with a cycle column;
  - fade rate and the 80 % cycle, measured and extrapolated;
  - the dQ/dV peak of a tanh plateau, on charge and on discharge.
- **Module** (`modules/elektrochemie/tests/test_elektrochemie.py`, synthetic files from `labechem.synth`):
  - technique read on load, modes (with a rotating-disk case), view sources, readable errors, unreadable file refused;
  - report values with the Werkstoffe keys, each with a kind or equation and a group, sources cited, English figures;
  - parity: the same keys and numbers as the Werkstoffe tool for all five synthetic files and the rotating-disk case;
- **Rotating disk** (`sdk/python/tests/test_labechem.py` `RotatingDiskTest`): rows written from the Levich equation
  and from Koutecký–Levich with i_k = 50 µA (`labechem.synth.rde_rows`) give back D = 10⁻⁵ cm²/s, i_k and B to six
  digits; views only with rows; Levich alone, too few currents for KL, purely limiting currents (no i_k), one row,
  a repeated rate, a negative rate and a missing c; report figures and values (each with an equation or kind, group
  "Rotating disk electrode") in German and English, no raw µ in the LaTeX text.
  - server: meta, page, load, tool, bundle and refresh from the bundle's source;
  - takeover from a synthetic Werkstoffe environment: files and inputs copied, the XRD file left behind, the
    Werkstoffe folder byte-for-byte unchanged, bad IDs and environments without electrochemistry refused.
- **Open-circuit potential** (`modules/elektrochemie/tests/test_ocp.py`, `labechem.synth.ocp_item`: a NOVA-layout record
  E = −0.25 − 0.08·e^(−t/120 s) V over 15 min): read as kind `ocp` and evaluated from the file, E_OCP and drift equal
  to a hand calculation over the last 60 s, stable, shape rising; window, limit and reference electrode used, an
  unknown electrode dropped; error messages in the page language; report figure with parts, data item, values with
  kind or equation, sources, the electrode named in the text, no raw characters in the LaTeX in German and English.
- **Werkstoffe:** `ServerTest.test_old_mixed_report_with_electrochemistry_still_refreshes` (a report with korrosion
  and elektrochemie sections refreshes with the same value keys).

## Sources

Polarisation (section 6): Kim, Lee, Srinivasan & Chamberlin, J. Electrochem. Soc. 142 (1995) 2670–2674
(doi 10.1149/1.2050072); Larminie & Dicks, *Fuel Cell Systems Explained*, 2nd ed. (2003); Cox, Wagman & Medvedev,
*CODATA Key Values for Thermodynamics* (1989). The Kim et al. article was not opened; the equation is the form
quoted in the fuel-cell literature. The water voltages are computed from the CODATA values in the repository.

Bard & Faulkner, *Electrochemical Methods* (2001). Orazem & Tribollet, *Electrochemical Impedance Spectroscopy*
(2008). Hsu & Mansfeld, Corrosion 57 (2001) 747–748. None of the three was opened for this release; the formulas are
the standard textbook forms. [SOURCE_CHECKS.md](../SOURCE_CHECKS.md) records this.

Open-circuit potential (section 5): ASTM G59 and ISO 17475, the same records as in the Werkstoffe corrosion tool; the
stability criterion is a rule of the tool in their spirit, not a figure quoted from them (not opened for this release).
