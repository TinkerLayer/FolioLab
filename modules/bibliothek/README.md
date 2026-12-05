# Bibliothek (Library)

One window for everything you want to reuse: your own substances, materials, equations, constants, units, devices,
crystal phases, IR bands, specimen shapes and corrosion classes. Open it from the home page or with the **Library** button in any module.
It opens over the page, and what you save is available in that module immediately.

## What you can add

| Type | What the window helps with | Where it is used |
|---|---|---|
| Substance | Draw a structure, paste SMILES or a molfile, add links. Formula, composition and molar mass follow from the structure; molar volume, pKa and others follow from your values | Elementrechner |
| Material | E and ν give G and K (any two elastic constants give the others; ν = 0.5 is accepted for incompressible rubber), density gives specific values. "Kind of the values" says whether they are typical, minimum, maximum or mean values. The "Composite ply" section holds E₁, E₂, G₁₂, ν₁₂ and the ply strengths for the laminate tools | Zugversuch, Rechner, Werkstoffe |
| Equation | Checked and previewed while you type. Units can be declared for numerical-value equations such as `HV = 0.1891*F/d^2` with `d` in mm. "Applies in" lists only the modules that read equations | Rechner, Zugversuch, FTIR, TGA, Mikroskopie |
| Constant, unit | Checked against the unit system | All calculations |
| Device | Standard classes from cited standards, or your own with resolution, accuracy, calibration uncertainty, certificate, calibration date and interval | Uncertainty windows, device button, report methods |
| Crystal phase | Cell from the crystal system, volume and density. Atom sites allow calculated X-ray patterns | Werkstoffe (crystallography, XRD) |
| IR band | A wavenumber or a range, with assignment | FTIR band assignment |
| Specimen shape | Cross-section and gauge length | Zugversuch |
| Corrosion class | Signature windows of a metal class in one electrolyte (E_corr, i_pass, E_b, i_corr, Tafel slopes as "from … to", on any reference scale), passivity, breakdown and transients; a source is required. Entries with the same name form one class | Werkstoffe (Korrosion: classification) |

## How assistance works

- An entered value always wins. A calculated value is marked and names its formula and source.
- If two entered values contradict each other, the window reports it and changes nothing.
- An expired calibration is a warning, never a block.
- Names are checked against the built-in collections, so you see when something already exists.
- The window works entirely on your computer and does not contact any online database.

## Where the data lives

Everything is in one readable file, `bibliothek.json`, in the suite folder. Personal files from earlier versions
(`eigene_stoffe.json`, `messmittel.json` and similar) are read once and left untouched. **Export** (everything or one
type) and **Import** move entries between computers. Opening and saving an entry keeps everything the form does not show
(phase of a thermodynamic value, estimate flag and method, the source of a single value).

Importing a file recognises entries that are already there (same identifier, or the same name, symbol, CAS number or
serial number). Identical ones are skipped. For ones that differ you choose: keep yours, overwrite with the file's, or
keep both (two equations with the same symbol in the same scope are never kept both).

Before anything that can lose data (delete, overwrite, import with overwrite) the file is copied to
`bibliothek.backups/`. A burst of changes shares one copy; the newest ten copies and the newest of each of the last
fourteen days are kept. **Backups** in the window restores one; if `bibliothek.json` cannot be read, the page offers
the same list.

Reports keep their own copy of the equations, devices, crystal phases and tensile materials they use, so Refresh gives
the same result after an entry is edited or deleted. Own constants, units and other materials are read at Refresh: a
deleted one gives an error rather than a wrong number. A device's serial number is never written to a report.

## Limits

- A crystal phase appears in the X-ray tools only when it has atom sites.
- A single-wavenumber IR band is matched within ±10 cm⁻¹.
- An equation set to "all modules" is offered everywhere but is not switched on automatically in measuring modules.
