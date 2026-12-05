# Electrochemistry expansion – ticket list

Tickets for the electrochemistry expansion of Folio Lab. Each ticket is one shippable piece: SDK code with tests, a
surface, catalogue keys and report text (DE/EN), `docs/methods`, CHANGELOG and version bump (RULES.md). Status:
**open** · **in work** · **done** (version).

Order of delivery: EC-1 and EC-2 ship as **v0.9.0**; EC-3 … EC-8 follow as **v0.9.1** and later releases.

## v0.9.0 – polarisation measurements

| # | Ticket | Scope | Where | Status |
|---|---|---|---|---|
| EC-1 | **OCP evaluation from a measurement file** | Read an open-circuit record (Metrohm Autolab NOVA export: `Time (s); WE(1).Potential (V); …`, semicolon, decimal comma; any table with a time and a potential column). Final value as the mean over the last 60 s (settable), drift in mV/min from a straight line over the same window, stability flag against a limit (default 1 mV/min; ASTM G59 / ISO 17475 ask for a stable potential before the scan), shape (ennobling, activating, peak then decay), difference to the E_corr of the following scan. Figure E(t) with the window and the final value. Values with equation, report text DE/EN. | SDK `labcalc/polarisation.py` · Werkstoffe "Korrosion" tool (OCP file beside the polarisation file) · `charts.fig_ocp` · `valuecat` group "Ruhepotential" | done (0.9.0) |
| EC-2 | **PDP evaluation and metal identification** | On top of the existing Tafel fit: points flagged by the instrument (`Overload`) and points where the potentiostat did not hold the applied potential (\|E_appl − E_WE\| > 50 mV) are excluded from every fit and drawn as markers; passive range (plateau of lg\|j\| above E_corr + 0.1 V, slope < 0.5 dec/V, ≥ 0.2 V wide, below 1 mA/cm²) with i_pass; breakdown potential E_b at a current-density criterion (default 100 µA/cm², settable) with a transpassive note above +1.0 V vs SCE; number of current transients (metastable pitting); reference electrode and electrolyte as inputs; ranked consistency list against a signature library of eight metal classes (`labcalc/data/corrosion_signatures.json`, each row with source, marked "not yet checked against the printed table"); corrosion rate for the candidate metals. Figure parts, values with equation, report table, DE/EN. Tests with synthetic curves only. | SDK `labcalc/polarisation.py` + data · Werkstoffe "Korrosion" tool · `charts.fig_tafel` · `bundle.w_korrosion` · `valuecat` groups "Passivität", "Durchbruch", "Identifikation" | done (0.9.0) |

## v0.9.1 – potentials core and corrosion growth

| # | Ticket | Scope | Where | Status |
|---|---|---|---|---|
| EC-3 | **Reference electrodes and potential table** | Table of reference electrodes vs SHE (SHE, RHE at pH, SCE, Ag\|AgCl sat./3 M/0.1 M, Hg\|HgO, Hg\|Hg₂SO₄, Cu\|CuSO₄, Fc⁺/Fc) with temperature coefficients where sourced; converter between scales; E° table (NBS/CODATA via `thermo.json` plus curated couples from Bard & Faulkner / Bratsch with citation); full Nernst with typed activities, pH and T; cell from notation. | SDK `potentials.py`, `data/reference_electrodes.json`, `data/potentials.json` · Elementrechner tab "Elektrochemie" · Rechner formulas | open |
| EC-4 | **Cyclic polarisation** | Reverse scan: E_prot at the crossing, hysteresis area and sign, repassivation; PREN from composition; critical pitting temperature from a series (ASTM G61). | SDK `polarisation.py` · Werkstoffe "Korrosion" | open |
| EC-5 | **Galvanic series and couples** | Galvanic series in seawater (MIL-STD-889, public domain) as table and picture; couple: potential difference, anode, risk class; mixed-potential coupling of two measured curves (Evans overlay) with area ratio; measured curves of several samples in one figure. | SDK `galvanic.py`, `data/galvanic_series.json` · Werkstoffe "Korrosion" | open |
| EC-6 | **Mass-loss coupons and cathodic protection** | ASTM G1/G31 coupon rate (mm/a, mpy, g/(m²·d)), cleaning-cycle correction, replicates; CP current demand and anode mass (DNV-RP-B401 defaults with citation). | SDK `corrosion.py` · Werkstoffe "Korrosion" · Rechner formulas | open |
| EC-7 | **Pourbaix diagrams** | Computed from `thermo.json` (metal ions, oxides, hydroxides, soluble complexes), water lines, user-chosen activity and T; corrosion reading (immunity / passivity / active) and the measured E_corr/pH point; tests against the Pourbaix atlas within 0.03 V. | SDK `pourbaix.py` · Elementrechner tab · Werkstoffe "Korrosion" | open |

## Later – batteries, analytical, measurement module

| # | Ticket | Scope | Where | Status |
|---|---|---|---|---|
| EC-8 | **Batteries on paper** | OCV from thermodynamics, theoretical capacity and energy per mass and volume, materials table with per-row source, load voltage with DC-IR, Peukert, plating/electrolysis thickness and time. | SDK `battery.py`, `data/battery_materials.json` · Elementrechner tab | open |
| EC-9 | **Analytical electrochemistry** | Redox titration curve and end point (reuses the titration code), ion-selective electrodes (slope, standard addition, Gran), conductometry (cell constant, Kohlrausch, Ostwald, conductometric end point). | SDK `voltammetry.py`, `conductometry.py` · Elementrechner titration/pH tabs | open |
| EC-10 | **Measurement module `elektrochemie`** | Cycler data (capacity, efficiency, dQ/dV, fade), CV/CA/RDE (Randles–Ševčík, Cottrell, Levich), EIS with circuit fit, fuel-cell/electrolyser polarisation; readers for BioLogic `.mpt`, Gamry `.DTA`, PalmSens, CH Instruments, Arbin, Neware; electrochemistry column roles in the Datenaufbereitung. | new module · Datenaufbereitung readers | open |

## Open questions (decide before EC-3)

1. Electrode area, reference electrode, electrolyte and scan rate of the first real files (needed to check EC-2 against known samples).
2. Alloy classes the identification must cover beyond the eight of EC-2 (specific grades: 304 vs 316, Gr. 2 vs Ti-6Al-4V, brass, bronze, Ni alloys).
3. Other instruments whose exports should be read (cycler, conductometer).
4. Aqueous only, or Li-ion (non-aqueous, Fc⁺/Fc scale) from EC-8 on.
