# Elektrochemie (electrochemistry measurements): methods

Ticket EC-10 of [ELECTROCHEMISTRY.md](../ELECTROCHEMISTRY.md). The measurement module `elektrochemie` does not exist
yet. This page describes the SDK engines it will use, which ship first (suite 0.9.6). They can already be called
from Python. Data sources, units and tests are listed per engine.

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

## Tests

All tests are in `sdk/python/tests/test_electroanalysis.py` and use synthetic data:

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

## Sources

Bard & Faulkner, *Electrochemical Methods* (2001). Orazem & Tribollet, *Electrochemical Impedance Spectroscopy*
(2008). Hsu & Mansfeld, Corrosion 57 (2001) 747–748. None of the three was opened for this release; the formulas are
the standard textbook forms. [SOURCE_CHECKS.md](../SOURCE_CHECKS.md) records this.
