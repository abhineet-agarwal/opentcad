# OpenTCAD

**Open-source process and device simulation for semiconductors, in Python.**

OpenTCAD takes a device from how it is made (layers, deposition, etching,
oxidation, ion implantation and annealing) to how it behaves: I–V, C–V,
transient and small-signal response, and maps of potential, carriers and electric
field. It works with 2-D cross-sections, joining [Gmsh](https://gmsh.info),
[ViennaLS](https://viennatools.github.io/), [DEVSIM](https://devsim.org) and
[PyVista](https://pyvista.org) through a shared mesh and field representation.

## Vision

OpenTCAD aims to be the one place anyone can simulate semiconductors and
materials. Anyone should be able to add a material, physics model, process step,
equipment or calibration data by describing it to an LLM. What they add is checked,
keeps its source and stays in the software, so OpenTCAD gets better as people add to it.

**What works today:** an LLM can write, check and run simulations; new materials,
models and steps are added as files or Python plugins; and every run lists the
values it used and their sources. **What comes next:** adding to OpenTCAD by
conversation, starting with materials, then a library people can share. See the
[vision](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/vision.md) and the
[roadmap](https://github.com/abhineet-agarwal/opentcad/blob/main/PHASES.md).

## Quick start

Requires Python 3.10 or newer on Linux or macOS. The package is called
`opentcad-hub`; the import and the command are `opentcad`. (The
[`opentcad` package on PyPI](https://pypi.org/project/opentcad/) is a different project; don't
install both.)

```bash
python -m venv .venv
source .venv/bin/activate
pip install opentcad-hub

curl -O https://raw.githubusercontent.com/abhineet-agarwal/opentcad/main/examples/decks/pn_diode.yaml
opentcad check pn_diode.yaml
opentcad run pn_diode.yaml
```

The diode example writes an I–V curve to `pn_diode.results.json`
and equilibrium fields to a `.vtu` file for ParaView or PyVista. To inspect the
parameters and sources recorded for the run:

```bash
opentcad sources pn_diode.results.json
opentcad sources pn_diode.results.json --missing
```

To work on the code, or to get all the examples, install from source:

```bash
git clone https://github.com/abhineet-agarwal/opentcad.git
cd opentcad
pip install -e .
```

### Use it from an AI agent

OpenTCAD can be driven by AI agents such as Claude Code, Cursor or Claude
Desktop. Install the `mcp` extra and register the server:

```bash
pip install "opentcad-hub[mcp]"
claude mcp add opentcad -- opentcad mcp      # Claude Code; other clients: see the guide
```

The agent then gets tools to read the file format, check a simulation, run it
as a background job, and read the results, metrics, sources and plots. Without
MCP, the same is available on the command line: `opentcad schema` prints the
file format, and `check`, `run`, `sweep`, `sources`, `plugins` and `plot` print
JSON with `--json`. See [Agents and MCP](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/agents.md) and
[`llms.txt`](https://github.com/abhineet-agarwal/opentcad/blob/main/llms.txt).

Optional extras are `topography` for ViennaLS process steps, `gui` for the browser
interface and interactive plots, `mcp` for the agent server, and `dev` for tests
and linters. For example, `pip install "opentcad-hub[topography,gui]"` installs both
topography and GUI support.
See [Installation](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/installation.md) for details and the
[Quickstart](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/getting_started.md) to run the same diode from Python or the GUI.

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
- **Agents:** the command line prints JSON (`--json`), `opentcad schema` gives
  the file format, and `opentcad mcp` serves OpenTCAD as MCP tools, so AI agents
  can write, check, run and read simulations
  ([agents and MCP](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/agents.md), [`llms.txt`](https://github.com/abhineet-agarwal/opentcad/blob/main/llms.txt)).

Runs record the parameter values read from data files and code, their cited
sources, model references, file hashes and code version. Values without a source
are reported, and OpenTCAD's own nominal values are labelled. The
[provenance guide](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/provenance.md) explains what the record covers.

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
width out of the plane (A/cm and F/cm). See [Concepts](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/concepts.md) for the
data model and units, and [Architecture](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/architecture.md) for extension points.

## Status and validation

OpenTCAD is at version 0.1.0, its first. Tests compare process and device models
with analytic results and published references; the
[validation record](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/validation.md) gives the checks and their limits.

PDK calibration is in progress. The SKY130 comparison uses a 1 µm NMOS at 300 K
and a compact model as its reference; threshold, swing and on-current are within 10 %.
The fitted mobility stays close to published values, and is up to 19 % below measured
SKY130 silicon at high field and body bias. Topography
models have not been checked against measured profiles, and avalanche breakdown
is qualitative. Adding materials or models by conversation, and a shared library,
are planned but not built. See the [roadmap](https://github.com/abhineet-agarwal/opentcad/blob/main/PHASES.md).

## Documentation

The [manual](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/README.md) is maintained in `docs/` for GitBook.

- [Tutorials](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/tutorials/README.md), [examples](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/tutorials/examples.md)
  and [how a transistor works](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/explained/README.md).
- [Simulation files](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/simulation_files.md), [agents and MCP](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/agents.md),
  [device design](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/design.md), [process simulation](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/process.md) and
  [device physics](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/device_physics.md).
- [API reference](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/api/README.md), [plugins](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/plugins.md),
  [assistant](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/assistant.md) and [process catalog](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/catalog.md).

## Applications

The [microrobot controller study](https://github.com/abhineet-agarwal/opentcad/blob/main/examples/microrobot/README.md) combines
conceptual TCAD photovoltaics, paper-derived terminal fits, SKY130 circuit blocks
and actuator models. Its [executed notebook](https://github.com/abhineet-agarwal/opentcad/blob/main/submission.ipynb) and
[scope and limitations](https://github.com/abhineet-agarwal/opentcad/blob/main/examples/microrobot/SUBMISSION_STATUS.md) document the
evidence, including unresolved transistor-coupled startup. Application designs
and evidence live under `examples/microrobot`; reusable physics stays in
`opentcad`.

## Contributing

Contributions can include materials with citations, models with validation,
process steps, analyses, examples, documentation and calibration data. The biggest
open piece is the one the vision depends on: adding a material by conversation. The
[contributing guide](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/contributing.md) covers development setup, conventions
and extension points.

## License and citation

OpenTCAD is [Apache-2.0 licensed](https://github.com/abhineet-agarwal/opentcad/blob/main/LICENSE). Dependencies have their own licenses.
ViennaLS is optional; its 5.8.3 and 5.9.0 wheels ship a GPL v3 license file. See
[Installation](https://github.com/abhineet-agarwal/opentcad/blob/main/docs/installation.md#optional-extras) before distributing an
environment that includes it.

If you use OpenTCAD in academic work, cite this repository and the upstream tools
used in your work, including DEVSIM, Gmsh and ViennaLS where applicable.
