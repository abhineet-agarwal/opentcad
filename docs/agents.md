# Agents and MCP

OpenTCAD can be driven by AI agents and other programs as well as by people.
An agent writes a simulation file, checks it, runs it and reads the results,
through the command line or as tools over the Model Context Protocol (MCP).

There are three layers, each built on the one before:

1. **Files an agent can write and check.** A whole simulation is one YAML or
   JSON file ([Simulation files](simulation_files.md)). `opentcad schema`
   prints its JSON Schema, and `opentcad schema --text` a compact reference:
   units, materials, process steps, implant species, models and analyses. Both
   are built from the live registries, so they always match what the checker
   accepts.
2. **JSON output.** `check`, `run`, `sweep`, `sources`, `plugins` and `plot`
   take `--json` and print one JSON object on stdout; progress goes to stderr.
   The exit status is 0 on success, 1 if the file has problems and 2 if the run
   failed.
3. **An MCP server.** `opentcad mcp` offers the same as tools, so agents such
   as Claude Code, Cursor or Claude Desktop can call OpenTCAD directly.

## Which way to use

| You have | Use | What happens |
|---|---|---|
| An agent with MCP: Claude Code, Cursor, Claude Desktop | [the MCP server](#connect-an-agent) | The agent reads the format, writes, checks, runs and reads simulations itself |
| An agent that only runs shell commands | `opentcad … --json` and [`llms.txt`](https://github.com/abhineet-agarwal/opentcad/blob/main/llms.txt) | The same loop, through the command line |
| A chat model with no tools | paste `llms.txt` and the output of `opentcad schema --text` | The model writes the file; you run `opentcad check` and `opentcad run` and paste back any errors |
| Your own program or LLM app | [`opentcad.agent`](#from-python) | Plain functions to expose as tools to any model |
| No internet | the GUI's [assistant](assistant.md) | A local open-weights model drafts files in the browser |

## What to expect

With the MCP server connected, asking an agent to "simulate a p-n diode with
1e17 doping on both sides and plot its I-V" works: the server's instructions
give it the workflow, and `check` tells it how to fix each mistake. Things to
know:

- **It fills in what you don't say.** Dimensions, doping and biases you leave
  out are the agent's choices. The server tells it to list them; check them.
- **The scope is OpenTCAD's.** 2-D cross-sections, Poisson and drift-diffusion.
  Ask for tunnelling, ferroelectrics or a 3-D effect and a careful agent will
  say OpenTCAD can't do it; a careless one may simulate something else.
- **Runs can fail to converge.** The failed job says where, and gives a hint the
  agent can act on.
- **Results are per cm of device width**, as everywhere in OpenTCAD.
- **It can use OpenTCAD, not add to it.** There are no tools yet for adding a material,
  a model or measured data. An agent that can edit files can write a
  [material file](contributing.md#a-material) or a [plugin](plugins.md) for you; check
  every value against its source. Adding by conversation is the project's
  [next step](vision.md).

Without any of the above, telling a model to "use OpenTCAD" doesn't work by
itself. OpenTCAD is new, so a model is unlikely to know its file format, and it
isn't on PyPI yet (it will be `opentcad-hub`). Worse, `pip install opentcad` installs [a different
project](https://pypi.org/project/opentcad/) with the same name, so the model may end up running another
simulator. Give the model the repository link or `llms.txt`, or connect the MCP server.

## Connect an agent

Install OpenTCAD with its `mcp` extra (the MCP Python SDK, version 2). OpenTCAD
isn't on PyPI yet, so install it from GitHub, or from a checkout:

```bash
pip install "opentcad-hub[mcp] @ git+https://github.com/abhineet-agarwal/opentcad.git"
# or, in a checkout of the repository:
pip install -e ".[mcp]"
```

**Claude Code**, from your project folder:

```bash
claude mcp add opentcad -- opentcad mcp
```

**Cursor, Claude Desktop and other clients** take a configuration like this:

```json
{
  "mcpServers": {
    "opentcad": {"command": "opentcad", "args": ["mcp"]}
  }
}
```

If `opentcad` isn't on the client's `PATH`, give the full path of the
environment's Python as the command, with `["-m", "opentcad", "mcp"]` as the
arguments. The server resolves relative paths from the folder it starts in.

## The tools

| Tool | What it does |
|---|---|
| `reference` | The text reference: units, materials (and which can be device layers), every process step with its fields, implant species and energies, models, analyses |
| `schema` | JSON Schema of a simulation file |
| `capabilities` | The same as structured data, plus what each analysis returns and each metric's options |
| `list_examples`, `get_example` | The example files that ship with OpenTCAD, such as `pn_diode.yaml` and `nmos_implanted.yaml` |
| `check` | Check a file, given as a path or as text, without running it |
| `run` | Check, then run a simulation file as a background job; waits up to `wait_s` seconds |
| `sweep` | The same for a sweep file |
| `job_status`, `cancel_job`, `list_jobs` | Follow and stop jobs |
| `results` | Each analysis in a results file: its type, points and the range of each quantity, with units; `include_data` adds the arrays |
| `metric` | A metric of one analysis: `vth_max_gm`, `vth_constant_current`, `value_at`, `max_abs` |
| `sources` | Each value a run used, with its source; `missing_only` lists those without a published one |
| `plot` | A results file's curves as a PNG image |

The reference and the schema are also resources, at `opentcad://reference` and
`opentcad://schema`. The server's instructions give agents the workflow below.

## How a session goes

Asked to "make the NMOS gate oxide 4 nm and tell me its threshold voltage", an
agent would typically:

1. read `reference`, then `get_example` for `nmos_implanted.yaml`;
2. write a file with the oxide layer's `thickness_um` set to `0.004`;
3. `check` it;
4. `run` it, then poll `job_status` until it has finished;
5. call `metric` with `vth_max_gm` and `{"vds": 0.05}` on the `idvg` analysis;
6. call `sources` with `missing_only` before quoting any material value.

When a file has problems, `check` names each field and what it accepts:

```json
{
  "kind": "simulation",
  "ok": false,
  "problems": [
    {
      "path": "structure.layers[0].material",
      "message": "unknown material 'Silcon'; use one of ['Vacuum', 'Si', 'SiO2', ...]"
    }
  ]
}
```

When a run fails, `job_status` says which analysis failed and, for known
errors, what to try:

```json
{
  "state": "failed",
  "error": "run failed: error: Convergence failure!",
  "failed_in": "cv (cv)",
  "hint": "The solver's Newton iterations did not converge at some bias. Try, in order: a smaller v_step; ..."
}
```

## Jobs

Each run or sweep is a separate process. That keeps DEVSIM's global state and
its solver output away from the agent's connection, and lets long runs go on in
the background. A 2-D transistor takes a few seconds per bias point.

- `run` returns as soon as the job finishes or `wait_s` passes, whichever is
  first. When the job succeeds, its status includes the results summary.
- Results go next to the simulation file (`NAME.results.json`), as with
  `opentcad run`. Job logs go to `$OPENTCAD_JOBS_DIR`, or by default to an
  `opentcad-jobs` folder in the temp directory.
- Job ids last as long as the server process. The results files stay on disk.

## From Python

The same functions are in `opentcad.agent`. Each returns plain JSON-friendly
data and prints nothing:

```python
from opentcad import agent

print(agent.check("examples/decks/pn_diode.yaml")["ok"])
job = agent.start_run("examples/decks/pn_diode.yaml", wait_s=120)
if job["state"] == "succeeded":
    res = job["results_file"]
    print(agent.results(res)["analyses"]["forward"])
    print(agent.metric(res, "forward", "value_at", x=0.6)["value"])   # A/cm at 0.6 V
    print(agent.plot(res)["png"])
```

## Units

Inputs use µm, cm⁻³, keV, cm⁻², °C, s, K and V. Results are per cm of device
width, out of the 2-D plane: currents in A/cm, capacitances in F/cm,
admittances in S/cm. Multiply A/cm by 10⁻⁴ for A/µm.

## Limits

- Jobs aren't kept across server restarts, only their results files.
- Progress is the end of the job's log; there is no live stream.
- `fields` results are maps saved as `.vtu` files; `plot` draws curves only.
- `opentcad schema` describes simulation files. Sweep files are checked by
  `check` but have no schema of their own yet.
- The server runs simulations on the machine it runs on and writes results next
  to the input files. It doesn't sandbox anything beyond running each job in its
  own process.
