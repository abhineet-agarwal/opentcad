# OpenTCAD

**Open-source process and device simulation for semiconductors, in Python.**

OpenTCAD takes a device from how it is made (layers, deposition, etching,
oxidation, ion implantation and annealing) to how it behaves: I–V, C–V,
transient and small-signal response, and maps of potential, carriers and electric
field. It works with 2-D cross-sections, joining [Gmsh](https://gmsh.info),
[ViennaLS](https://viennatools.github.io/), [DEVSIM](https://devsim.org) and
[PyVista](https://pyvista.org) through a shared mesh and field representation.

## Quick start

Requires Python 3.10 or newer on Linux or macOS. Install from source:

```bash
git clone https://github.com/abhineet-agarwal/opentcad.git
cd opentcad
python -m venv .venv
source .venv/bin/activate
pip install -e .

opentcad check examples/decks/pn_diode.yaml
opentcad run examples/decks/pn_diode.yaml
```

The diode example writes an I–V curve to `examples/decks/pn_diode.results.json`
and equilibrium fields to a `.vtu` file for ParaView or PyVista. To inspect the
parameters and sources recorded for the run:

```bash
opentcad sources examples/decks/pn_diode.results.json
opentcad sources examples/decks/pn_diode.results.json --missing
```

Optional extras are `topography` for ViennaLS process steps, `gui` for the browser
interface and interactive plots, and `dev` for tests and linters. For example,
`pip install -e ".[topography,gui]"` installs both topography and GUI support.
See [Installation](docs/installation.md) for details and the
[Quickstart](docs/getting_started.md) to run the same diode from Python or the GUI.

## What it does

- **Process:** conformal deposition, masked isotropic and directional etching,
  per-material selectivity, Deal–Grove oxidation and LOCOS; Pearson-profile ion
  implants with tilt and mask edges; intrinsic and Fair diffusion.
- **Device:** Poisson and drift–diffusion with mobility, recombination,
  bandgap narrowing and Fermi–Dirac models, Schottky contacts and fixed oxide
  charge. Analyses include I–V, C–V, transient, small-signal AC and field snapshots.
- **Workflow:** checked YAML or JSON simulation files, parameter sweeps and a
  bounded design search over existing input fields. Plugins can add process
  steps, analyses, models, metrics and data. The GUI includes a drafting assistant
  using a local open-weights model; a private process catalog stores process data.

Runs record the parameter values read from data files and code, their cited
sources, model references, file hashes and code version. Values without a source
are reported, and OpenTCAD's own nominal values are labelled. The
[provenance guide](docs/provenance.md) explains what the record covers.

## How it fits together

```text
Structure ──┐
            ├── run_recipe ──► MeshField ──► DeviceSolver ──► curves and fields
Recipe ─────┘
```

`Structure` describes the starting cross-section; `Recipe` lists the process
steps. `run_recipe` applies those steps and produces a `MeshField`: a triangle
mesh with materials, doping, named contacts and process history. `DeviceSolver`
passes it to DEVSIM for the electrical solve. A simulation file records the
structure, recipe, mesh settings, physics and analyses together.

Lengths use µm and concentrations use cm⁻³. Electrical results are per unit
width out of the plane (A/cm and F/cm). See [Concepts](docs/concepts.md) for the
data model and units, and [Architecture](docs/architecture.md) for extension points.

## Status and validation

OpenTCAD is pre-release (`0.1.0.dev0`). Tests compare process and device models
with analytic results and published references; the
[validation record](docs/validation.md) gives the checks and their limits.

PDK calibration is in progress. The SKY130 comparison uses a 1 µm NMOS at 300 K
and a compact model as its reference. Its fitted mobility parameters are
effective values; it is not a calibration against measured silicon. Topography
models have not been checked against measured profiles, and avalanche breakdown
is qualitative. See the [roadmap](PHASES.md) for ongoing work.

## Documentation

The [manual](docs/README.md) is maintained in `docs/` for GitBook.

- [Tutorials](docs/tutorials/README.md), [examples](docs/tutorials/examples.md)
  and [how a transistor works](docs/explained/README.md).
- [Simulation files](docs/simulation_files.md), [device design](docs/design.md),
  [process simulation](docs/process.md) and [device physics](docs/device_physics.md).
- [API reference](docs/api/README.md), [plugins](docs/plugins.md),
  [assistant](docs/assistant.md) and [process catalog](docs/catalog.md).

## Applications

The [microrobot controller study](examples/microrobot/README.md) combines
conceptual TCAD photovoltaics, paper-derived terminal fits, SKY130 circuit blocks
and actuator models. Its [executed notebook](submission.ipynb) and
[scope and limitations](examples/microrobot/SUBMISSION_STATUS.md) document the
evidence, including unresolved transistor-coupled startup. Application designs
and evidence live under `examples/microrobot`; reusable physics stays in
`opentcad`.

## Contributing

Contributions can include materials with citations, models with validation,
process steps, analyses, examples, documentation and calibration data. The
[contributing guide](docs/contributing.md) covers development setup, conventions
and extension points.

## License and citation

OpenTCAD is [Apache-2.0 licensed](LICENSE). Dependencies have their own licenses.
ViennaLS is optional; its 5.8.3 and 5.9.0 wheels ship a GPL v3 license file. See
[Installation](docs/installation.md#optional-extras) before distributing an
environment that includes it.

If you use OpenTCAD in academic work, cite this repository and the upstream tools
used in your work, including DEVSIM, Gmsh and ViennaLS where applicable.
