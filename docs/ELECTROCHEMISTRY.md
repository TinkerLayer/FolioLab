# Electrochemistry expansion – ticket list

Tickets for the electrochemistry expansion of Folio Lab. Each ticket is one shippable piece: SDK code with tests, a
surface, catalogue keys and report text (DE/EN), `docs/methods`, CHANGELOG and version bump (RULES.md). Status:
**open** · **in work** · **done** (version).

Order of delivery: EC-1 and EC-2 ship as **v0.9.0**; EC-3 … EC-8 follow as **v0.9.1** and later releases.

## v0.9.0 – polarisation measurements

| # | Ticket | Scope | Where | Status |
|---|---|---|---|---|
| EC-1 | **OCP evaluation from a measurement file** | Read an open-circuit record (Metrohm Autolab NOVA export: `Time (s); WE(1).Potential (V); …`, semicolon, decimal comma; any table with a time and a potential column). Final value as the mean over the last 60 s (settable), drift in mV/min from a straight line over the same window, stability flag against a limit (default 1 mV/min; ASTM G59 / ISO 17475 ask for a stable potential before the scan), shape (ennobling, activating, peak then decay), difference to the E_corr of the following scan. Figure E(t) with the window and the final value. Values with equation, report text DE/EN. | SDK `labcalc/polarisation.py` · Werkstoffe "Korrosion" tool (OCP file beside the polarisation file) · `charts.fig_ocp` · `valuecat` group "Ruhepotential" | done (0.9.0) |
| EC-2 | **PDP evaluation and metal identification** | On top of the existing Tafel fit: points flagged by the instrument (`Overload`) and points where the potentiostat did not hold the applied potential (\|E_appl − E_WE\| > 50 mV) are excluded from every fit and drawn as markers; passive range (plateau of lg\|j\| above E_corr + 0.1 V, slope < 0.5 dec/V, ≥ 0.2 V wide, below 1 mA/cm²) with i_pass; breakdown potential E_b at a current-density criterion (default 100 µA/cm², settable) with a transpassive note above +1.0 V vs SCE; number of current transients (metastable pitting); reference electrode and electrolyte as inputs; ranked consistency list against a signature library of eleven metal classes (`labcalc/data/corrosion_signatures.json`, each row with source; windows compared with accessible sources on 2026-12-05, log in `docs/SOURCE_CHECKS.md`); corrosion rate for the candidate metals. Figure parts, values with equation, report table, DE/EN. Tests with synthetic curves only. | SDK `labcalc/polarisation.py` + data · Werkstoffe "Korrosion" tool · `charts.fig_tafel` · `bundle.w_korrosion` · `valuecat` groups "Passivität", "Durchbruch", "Identifikation" | done (0.9.0) |

## v0.9.1 – potentials core and corrosion growth

| # | Ticket | Scope | Where | Status |
|---|---|---|---|---|
| EC-3 | **Reference electrodes and potential table** | Table of reference electrodes vs SHE (SHE, RHE at pH, SCE, Ag\|AgCl sat./3 M/0.1 M, Hg\|HgO, Hg\|Hg₂SO₄, Cu\|CuSO₄, Fc⁺/Fc) with temperature coefficients where sourced; converter between scales; E° table (NBS/CODATA via `thermo.json` plus curated couples from Bard & Faulkner / Bratsch with citation); full Nernst with typed activities, pH and T; cell from notation. | SDK `potentials.py`, `data/reference_electrodes.json`, `data/potentials.json` · Elementrechner tab "Elektrochemie" · Rechner formulas | open |
| EC-4 | **Cyclic polarisation** | Reverse scan: E_prot at the crossing, hysteresis area and sign, repassivation; PREN from composition; critical pitting temperature from a series (ASTM G61). | SDK `polarisation.py` · Werkstoffe "Korrosion" | open |
| EC-5 | **Galvanic series and couples** | Galvanic series in seawater (MIL-STD-889, public domain) as table and picture; couple: potential difference, anode, risk class; mixed-potential coupling of two measured curves (Evans overlay) with area ratio; measured curves of several samples in one figure. | SDK `galvanic.py`, `data/galvanic_series.json` · Werkstoffe "Korrosion" | open |
| EC-6 | **Mass-loss coupons and cathodic protection** | ASTM G1/G31 coupon rate (mm/a, mpy, g/(m²·d)), cleaning-cycle correction, replicates; CP current demand and anode mass (DNV-RP-B401 defaults with citation). | SDK `corrosion.py` · Werkstoffe "Korrosion" · Rechner formulas | open |
| EC-7 | **Pourbaix diagrams** | Computed from `thermo.json` (metal ions, oxides, hydroxides, soluble complexes), water lines, user-chosen activity and T; corrosion reading (immunity / passivity / active) and the measured E_corr/pH point; tests against the Pourbaix atlas within 0.03 V. | SDK `pourbaix.py` · Elementrechner tab · Werkstoffe "Korrosion" | open |

## v0.9.1 – signature data bank (classification stays usable for experts)

The classification of EC-2 is only as good as its windows. The goal of these tickets is variety and thoroughness:
every class with the conditions it was measured under, every window with its source and a check mark, and a way
for a user to add their own classes and reference curves. Each ticket ships with the windows checked against the
printed source (`docs/SOURCE_CHECKS.md`) before they count.

| # | Ticket | Scope | Where | Status |
|---|---|---|---|---|
| EC-11 | **More alloy classes in chloride** | Split and extend the eleven classes of 0.9.0: carbon steel vs cast iron vs weathering steel; 304 vs 304L/321; 316 vs 316L/317L; ferritic 430/444 vs martensitic 410/420 vs 17-4PH (0.9.0 has them as one chromium-steel class); 904L / 254 SMO / super-duplex 2507 vs 2205; Ni 200 vs Monel 400 vs Inconel 625 vs Hastelloy C-276; Ti grade 2 vs grade 5 vs grade 7/12; Al 1xxx/5xxx/6xxx vs 2xxx/7xxx vs cast Al-Si; Cu vs brass (CuZn) vs bronze (CuSn) vs Cu-Ni 90/10 and 70/30; Zn vs hot-dip galvanised vs Zn-Al; Mg pure vs AZ31/AZ91; plus Zr, Co-Cr, Sn, Pb, Ag, Au. Each row: E_corr, passivity, i_pass, E_b, transients, i_corr with scan rate, surface finish, aeration, NaCl content and temperature of the source. | `labcalc/data/corrosion_signatures.json` (`classes`, new `conditions` per row) · `identify` unchanged | open |
| EC-12 | **Other electrolytes and conditions** | Window sets for 0.1 M and 0.5 M NaCl, artificial seawater (ASTM D1141), deaerated chloride, 0.5 M H₂SO₄, 1 M NaOH, phosphate buffer pH 7, simulated body fluid, concrete pore solution; temperature bands (RT, 40 °C, 60 °C) for the stainless pitting potentials; scan-rate note per window. The electrolyte select on the page grows with the data; a set without a window for a feature scores it "not scored", never "outside". | `corrosion_signatures.json` (`electrolytes`) · page select · methods doc | open |
| EC-13 | **User-defined classes and own reference curves** | A class the user adds in the Bibliothek (name, metal, windows per electrolyte, source text) joins the ranking with its own flag; a stored polarisation measurement can be declared a reference curve and superimposed on new scans (shape comparison: E_corr, i_corr, E_b distance; overlay figure part). Export/import of the class table as JSON so labs can share their banks. | Bibliothek entry type `korrosionsklasse` · `identify` reads user rows after the bundled ones · `charts.fig_tafel` part "Referenzkurve" | open |
| EC-14 | **Better discriminators** | Tafel slopes β_a/β_c per class (where the literature gives them), passive-range width, i_pass at a fixed potential (e.g. +0.2 V vs SCE), repassivation potential from EC-4, PREN-estimated E_b for stainless grades from a typed composition; weights per feature settable; an "unsure" verdict when two classes stay within 0.15 after all features. | `identify` (weights, new features) · value catalogue · report text | open |
| EC-15 | **Source verification of every window** | Keep `checked=true` only for windows compared with the printed source; a verification log per window (date, locator, agrees/adjusted) in `source_checks.json`; a test that fails when a window has no source or no check entry. | `source_checks.json` · `tools/build_source_table.py` · SDK test | open |

## Later – batteries, analytical, measurement module

| # | Ticket | Scope | Where | Status |
|---|---|---|---|---|
| EC-8 | **Batteries on paper** | OCV from thermodynamics, theoretical capacity and energy per mass and volume, materials table with per-row source, load voltage with DC-IR, Peukert, plating/electrolysis thickness and time. | SDK `battery.py`, `data/battery_materials.json` · Elementrechner tab | open |
| EC-9 | **Analytical electrochemistry** | Redox titration curve and end point (reuses the titration code), ion-selective electrodes (slope, standard addition, Gran), conductometry (cell constant, Kohlrausch, Ostwald, conductometric end point). | SDK `voltammetry.py`, `conductometry.py` · Elementrechner titration/pH tabs | open |
| EC-10 | **Measurement module `elektrochemie`** | Cycler data (capacity, efficiency, dQ/dV, fade), CV/CA/RDE (Randles–Ševčík, Cottrell, Levich), EIS with circuit fit, fuel-cell/electrolyser polarisation; readers for BioLogic `.mpt`, Gamry `.DTA`, PalmSens, CH Instruments, Arbin, Neware; electrochemistry column roles in the Datenaufbereitung. | new module · Datenaufbereitung readers | open |

## Open questions (decide before EC-3)

1. Electrode area, reference electrode, electrolyte and scan rate of the first real files (needed to check EC-2 against known samples).
2. Alloy classes the identification must cover beyond the eleven of 0.9.0 (now the list in EC-11; which of them first).
3. Other instruments whose exports should be read (cycler, conductometer).
4. Aqueous only, or Li-ion (non-aqueous, Fc⁺/Fc scale) from EC-8 on.
