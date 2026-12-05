# Elektrochemie

Evaluation of electrochemical measurements in Folio Lab: cyclic voltammetry, impedance, battery cycling,
chronoamperometry and fuel-cell or electrolyser polarisation curves, from the text exports of common instruments.
Runs locally and needs only numpy and matplotlib.

**Methods and validation:** every computation, its formulas, defaults, references and the tests that check it are
described in [`docs/methods/elektrochemie.md`](../../docs/methods/elektrochemie.md). Read it before reporting a number
from this module.

The app starts in German; **DE | EN** in the header switches to English.

## Files

| Instrument / software | Export |
|---|---|
| BioLogic EC-Lab | `.mpt` (text) |
| Gamry | `.DTA` |
| Metrohm Autolab NOVA | `.txt` (ASCII export) |
| CH Instruments | `.txt` |
| PalmSens PSTrace | `.csv` |
| Arbin, Neware | `.csv` |
| any instrument | a table with potential, current and time columns (`.csv`, `.tsv`, `.txt`, `.dat`) |

The technique (CV, impedance, cycling, chronoamperometry) is read from the file and sets the mode; it can be changed
by hand. Binary formats (`.mpr`, Arbin `.res`, Neware `.nda`) are not read: export them as text first.

## Modes

- **CV:** peaks of a chosen cycle with ΔE_p, E½ and |i_pc/i_pa|; with a table of scan rates and peak currents the
  Randles–Ševčík plot gives the diffusion coefficient. **Rotating disk:** a table of rotation rates with limiting
  currents (Levich, diffusion coefficient) and/or currents at one potential (Koutecký–Levich, kinetic current i_k).
- **Impedance:** circuit fit (default `R0-p(R1,Q1)`), Nyquist and Bode plots, R_ct, CPE capacitance and i₀.
- **Cycling:** capacity and efficiency per cycle, fade and the cycle at a limit, dQ/dV of one cycle.
- **Chronoamperometry:** Cottrell plot and diffusion coefficient.
- **Polarisation curve:** fuel cell or electrolyser fit, power maximum, apparent i₀, efficiency.

Every number can show how it was calculated; the values go to the values window (**Werte**) and, with their figures,
equations and sources, into a report.

## Work from the Werkstoffe tool

Until suite 0.9.14 electrochemistry was a tool inside Werkstoffe. **Aus Werkstoffe übernehmen** (take over from
Materials) lists the Werkstoffe environments of the active project that hold electrochemistry and copies the files
and inputs of the chosen one into a new environment here. Werkstoffe is not changed. Reports written in Werkstoffe
keep refreshing there; new reports from this module use the same value names, so cross-references in a text keep
working.

## Start alone

```powershell
cd modules\elektrochemie
$env:PYTHONPATH = ".;..\..\sdk\python"
python -m echem.server --port 8781
```

Tests: `python -m unittest discover -s tests` in `modules/elektrochemie`.
