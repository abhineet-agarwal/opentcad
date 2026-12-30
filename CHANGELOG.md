# Changelog

## Unreleased

### Added

- **Materials defined by files.** Any `<Symbol>.yaml` in a materials data folder is now a
  material a layer, region or deposit can use, with no change to the code. Simulation files, the
  schema, the GUI and `opentcad.agent.capabilities()` list it. In Python it is
  `Material["HfO2"]`, or `find_material("hfo2")`. `opentcad plugins` lists the files found, and
  why any of them can't be used.
- **`opentcad check`** reports a required value missing from such a file, and two different
  semiconductor layers in contact.

### Changed

- **Two different semiconductors in contact are refused.** The solver joins only the potential
  across such an interface, so it blocked the current and ignored the band offset without
  saying so.
- **An implant into a semiconductor other than silicon is refused.** The range tables are for
  silicon only. An insulator defined by a file gives a warning when a device containing it is
  implanted, because it is crossed with silicon's stopping power.
- **Saved meshes** that use a material from a file name it, and have `meshfield_format: 2`. They
  load without that file. Other meshes are saved as before, and all older ones still load.

## 0.1.1 (2026-12-30)

### Added

- **`interface_size_um`** (`Structure.to_meshfield`, `run_recipe`, and `mesh` in simulation
  files): thin, regular rows of elements in a semiconductor under an insulator, growing 1.3
  times per row. Surface mobility needs about 0.25 nm there. Off by default, so existing
  meshes don't change. Not available with topography steps.
- **Measured SKY130 mobility** (`validation/sky130/measured.py`): the surface mobility
  against SkyWater's measured long transistors. The literature coefficients are 2 to 14 % low
  at zero body bias, and up to 22 % low at −1.8 V.

### Fixed

- **The GUI could crash on the second or third run.** Gmsh crashes the whole process when it is
  used from one short-lived thread after another, and the GUI runs each click in a new
  thread. Meshing outside the main thread now happens on one permanent thread. Scripts and the
  command line weren't affected.

### Changed

- **The SKY130 calibration is redone.** The one in 0.1.0 and earlier was wrong: its mesh was
  too coarse at the oxide, and its source and drain contacts sat on silicon where the arsenic
  was nearly cancelled by boron. The fit hid both by raising `C_e` to 24 times its literature
  value. With both fixed, the coefficients move by at most 16 % and the linear current's rms
  error is 1.7 % (it was 9.1 %). Ion is now 7.7 % high (it was 3.6 % low). If you copied
  `validation/sky130/materials/sky130/Si.yaml` from 0.1.0, replace it.

## 0.1.0 (2026-12-29)

### Package name

The package is named `opentcad-hub` for PyPI, because another author published `opentcad`
there. The import and the command are still `opentcad`. To install from GitHub, use
`pip install "opentcad-hub[mcp] @ git+…"`; pip rejects the old name. In an existing
checkout, run `pip uninstall opentcad` before `pip install -e .`.

### Behaviour changes that can alter results

- **Topography → device.** `run_recipe` now carries the structure's doping,
  contacts and metadata onto the processed mesh. Neighbouring materials there
  share their interface nodes, so the solver couples them.
  - Before, a mesh from topography steps was undoped and had no contacts.
  - Before, its materials were meshed separately: a deposited MOS capacitor
    gave C = 0. It now matches the layered device within 10 %.
- **Material files.** A missing required field raises `MaterialFileError`
  instead of taking silicon's value. Omitted model blocks are listed in
  `MaterialParams.defaulted`, and models that need them refuse to run on that
  material.
- **Process variants.** `load_material(symbol, process="x")` raises
  `FileNotFoundError` when `x/<symbol>.yaml` doesn't exist. Before, it fell back
  silently to the base file.
- **MeshField files.** `save` writes every contact field (`flat_band_shift_V`
  used to be dropped) and a `meshfield_format` version. Older files still load.
- **Implants** are checked when the step is created: an unknown species or an
  energy outside its table is an error immediately.
- **Anneals keep dopant in the silicon.** Both anneal models used to diffuse
  over the mesh's whole bounding box, so dopant crossed into the gate oxide
  (with silicon's diffusivity) and into empty space such as an etched
  trench, and that dose was lost from the silicon. Now silicon is the only
  material dopants move in, and every other material is a no-flux wall. On
  meshes that aren't all silicon, the anneal runs on the silicon triangles
  with linear finite elements, so the wall sits exactly on the interface and
  the dose is conserved to rounding. Results change for every annealed
  structure that isn't all silicon. In the SKY130 NMOS the boron at the Si
  surface goes from 3.5×10¹⁷ to 4.8×10¹⁷ cm⁻³ (the 1-D design value is
  5.0×10¹⁷), and the threshold from 0.679 to 0.697 V (max-gm) and from
  0.588 to 0.599 V (constant current). All-silicon meshes are unchanged.
- **Lombardi coefficients** are read from the material file's
  `mobility_lombardi` block instead of being built into the model. Si.yaml
  carries the same values, so silicon results don't change; a material file
  without the block is refused by `Lombardi`.
- **Canali velocity saturation** is driven by the gradient of the carrier's
  quasi-Fermi potential by default (`driving_force="quasi_fermi"`), instead
  of the electric field along each mesh edge (`driving_force="efield"`, still
  available). On meshes whose edges aren't aligned with the current, oblique
  edges in a MOSFET channel picked up the vertical gate field. In the SKY130
  NMOS, Ion goes from 86.7 to 134.5 µA/µm (SkyWater: 139.6). Where carrier
  densities are far below `density_ref_cm3` (default 10¹⁵ cm⁻³) the force
  tends to the field, so minority diffusion at ohmic contacts isn't
  throttled. Results change for every simulation that uses Canali. Uniform
  regions (a resistor) are unchanged. Convergence is slower (about 3× on the
  example NMOS) because the force's density dependence is left out of the
  Jacobian.
- **Bias steps that don't converge are retried in smaller ones.** The DC solver halves
  a failed step up to five times, starting again from the last solution. Steps that
  converged before are unchanged. With DEVSIM 2.13 this lets the MOS C–V example
  through strong inversion, where it stopped with "Convergence failure!".
- **Slotboom bandgap narrowing** uses E_ref = 9 meV, Slotboom & de Graaff's own
  value for N_ref = 1e17 cm⁻³, instead of 6.92 meV, which belongs to a different
  N_ref. At 10²⁰ cm⁻³ the narrowing goes from 96 to 125 meV and n_i² rises
  about 3×. Only simulations that use `Slotboom` change.
- **Simulation files with a device section** must use layer and region
  materials that have a parameter file; `opentcad check` now says so instead
  of the run failing. Duplicate layer names name both layers.
- **Chained analyses.** Each analysis on a solver starts from zero bias, so a
  second sweep on the same solver converges and gives the same answer as the
  first.
- **Canali with bandgap narrowing.** The quasi-Fermi driving force read
  `n_i_eff` at both edge ends without creating that edge model, so Canali
  with Slotboom stopped with "n_i_eff@n0 not available". It now runs, within
  2 % of the field-driven force on a diode.
- **Material file citations are checked.** A `cite` entry for a value the
  file doesn't have, or naming a missing source, stops the file loading.

### Added

- **Agent interface.** OpenTCAD can be driven by AI agents and other programs.
  - `opentcad mcp` serves it over the Model Context Protocol (extra: `mcp`, MCP
    Python SDK 2). Its tools cover the reference, schema and capabilities, the
    examples, `check`, background `run` and `sweep` jobs, `results`, `metric`,
    `sources` and `plot`.
  - `check`, `run`, `sweep`, `sources`, `plugins` and `plot` take `--json`.
    `opentcad schema` prints the simulation-file JSON Schema, or with `--text`
    a reference sheet. The new `opentcad plot` draws a results file's curves.
  - `opentcad.agent` holds the same functions for Python. A failed run reports
    the analysis it failed in, with a hint for known errors such as a solver
    convergence failure.
  - Results files now record each analysis's type (`analysis_types`).
  - `deck_json_schema` and `reference_sheet` moved to `opentcad.io.schema`
    (`opentcad.assist.prompt` re-exports them).
  - `docs/agents.md` and `llms.txt` describe it for agents.
- **Provenance** (`opentcad.provenance`). Every run records each value it
  read from data files and code, with the source the file or code cites.
  That covers material parameters, implant moments, diffusivities, oxidation
  rates, model constants and physical constants. The record also lists the
  models and their papers, the files read with SHA-256, the simulation's
  hash, and the code and package versions. It goes in the results file
  (`provenance` block), each sweep point's and design candidate's JSON, and
  the GUI (a Sources tab). `opentcad sources RESULTS.json [--missing]` lists
  it.
  - Data files cite values in `sources` and `cite` sections. The citations in
    the shipped files' comments were moved there as written; DOIs, authors
    and titles were checked against Crossref.
  - Silicon's n_i (9.65e9 cm⁻³) now cites Altermatt et al. (2003), whose
    abstract gives that value; the file cited Green (1990), whose abstract
    gives 1.08e10.
  - Silicon's electron saturation velocity (1.02e7 cm/s) now cites Quay et
    al. (2000), whose Table 1 gives it; the file cited Canali et al. (1975).
  - Eleven more values were cited to sources where the number was found:
    silicon's Nc, Varshni coefficients, constant mobilities, high-field
    exponents and hole saturation velocity; SiO₂'s electron affinity;
    Slotboom's N_ref; and the oxidation Si-consumption ratio.
  - The silicon SRH lifetimes, the mid-gap trap level and the implant
    lateral straggle are marked as OpenTCAD's own values (`default`), counted
    in every run's summary and listed by `--missing`.
  - One shipped value (silicon's radiative coefficient) has no recorded source
    yet; runs list it (docs/provenance.md).
  - Silicon's Auger coefficients were checked against Dziewior & Schmid's
    abstract. The Klaassen and Lombardi coefficients equal DEVSIM 2.10.0's
    `Klaassen.py`, and the avalanche coefficients the values Allpix Squared
    takes from Van Overstraeten & de Man's abstract; neither was checked on
    the paper. The source notes say so.
  - Fitted variants cite the fit, and `apply_overrides` marks what it sets.
- **Continuous integration.** GitHub runs the tests on Linux and macOS for every push and
  pull request, and can publish a tagged release to PyPI (docs/releasing.md).
- **Surface-mobility check** (`validation/mobility/`). Electron mobility under a gate
  against the measured universal curve: within 5 % from 0.2 to 1.05 MV/cm with
  the literature coefficients, on a 0.25 nm interface mesh. Coarse meshes
  overestimate it.
- **Simulation files and CLI.** YAML/JSON simulation files, checked before they
  run (`opentcad check | run`). Parameter sweeps with extracted metrics
  (`opentcad sweep`).
- **Plugins.** Registries for process steps, analyses, physics models, metrics
  and data folders, with entry-point discovery (`opentcad.plugins`).
- **Field snapshots.** The potential and carrier densities at any bias, as a
  MeshField (`DeviceSolver.snapshot`, the `fields` analysis).
- **Extraction.** Threshold-voltage extraction (`opentcad.device.extract`).
- **SKY130 check.** The Phase 2 threshold check against SKY130 `nfet_01v8`
  (`validation/sky130/`).
- **Calibration.** `opentcad.calibrate`: bounded least-squares fits of model
  parameters with parallel device simulations, and calibrated material files
  (process variants with a `calibration` block). The first use is the SKY130
  calibration (`validation/sky130/calibrate.py`): the stand-in channel implant
  from SkyWater's body effect, then the Lombardi surface mobility. Vth, SS
  and Ion end within 10 % of SkyWater's model card (Ion −3.6 % with Canali's
  quasi-Fermi driving force). The fitted
  mobility values are effective, not physical. The SKY130 reference now also
  has Id–Vgs curves and a body-effect table.
- **Assistant conversation.** The GUI assistant is a chat about one
  simulation file. Each reply is written from the checked file: what changed,
  problems left, values the model chose, and its questions. You answer in the
  next message, and run results come back into the chat. `draft_deck(...,
  history=...)` passes the conversation so far as context; a value from any
  earlier user message isn't flagged as assumed. The model is told which
  materials have parameter files and that RRAM, phase change, ferroelectrics,
  tunnelling and metal layers are out of scope.
- **Device design.** `opentcad design check | run | draft` (`opentcad.design`):
  a plan names existing numeric geometry, doping or recipe fields of one
  simulation file, with bounds, and targets on its IV/CV analyses.
  `run` is a bounded adaptive coordinate search with real simulations; the
  file's physics, mesh and analyses stay fixed. Every candidate, failed ones
  included, is kept as evidence. `draft` asks a configured model for a plan
  in a schema narrowed to the file. The plan is checked but never run, and the
  model's questions block a run until resolved. Example:
  `examples/design/pn_current.yaml`; guide: docs/design.md.
- **Figures and GUI.**
  - Figures computed exactly on the mesh (`opentcad.viz`).
  - Interactive Plotly figures.
  - A GUI assistant page that drafts simulation files with a local open-weights
    model and flags every value you didn't state.
- **Process catalog.** A private process catalog: records, import, checks,
  pinned exports, runsheets.
- **Packaging.** The wheel and sdist build and install cleanly without optional
  extras.
- **Documentation.** Rewritten as a GitBook manual: installation, quickstart,
  five tutorials, user guide, an API reference generated from the docstrings
  (`tools/gen_api_docs.py`), and contributor docs. `tests/docs` checks:
  - links and anchors;
  - that every page is in the sidebar;
  - that the tutorial code runs;
  - that the API pages match the code.
- **How it works.** A documentation section that explains how a transistor works
  with the simulated SKY130 `nfet_01v8`'s own numbers: carriers and doping, the
  process steps, accumulation/depletion/inversion with the gate's C–V and energy
  bands, threshold and on-current against SkyWater's model, and what the
  calibration changed, with a glossary. `tools/gen_explained.py` computes every
  number and figure from simulations and result files, and `tests/docs` checks
  the pages match them.

### Numerical behavior change: electron/hole continuity

The device solver now uses opposite electron and hole recombination/generation
source signs and a positive hole time-charge sign. The earlier shared source
sign could violate terminal-current conservation when recombination was active.
This correction can change previously generated dark as well as illuminated
results. Re-run affected drift-diffusion studies; do not combine old and new
results as if they used the same equations. Optical charge-conservation and
analytical regressions cover the corrected convention. Historical results have
not all been recalculated or retrospectively validated.

### Photovoltaic and microrobot experiments

Add prescribed Beer-Lambert generation, explicit 2D current conversion and a
reusable ideal-diode terminal model/fit/SPICE exporter. A separate microrobot
application demonstrates conceptual device physics, paper-derived terminal
fitting, circuit blocks and physical verification of a bias macro. The TCAD
structure is uncalibrated; the complete autonomous controller remains unfinished.
