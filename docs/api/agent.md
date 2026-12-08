# Agent interface

JSON-only functions for programs and AI agents, and the MCP server built on them.

For an introduction, see the [user guide](../agents.md). This page is generated from the docstrings by `tools/gen_api_docs.py`.

Import from `opentcad.agent`: `capabilities`, `examples`, `example`, `check`, `start_run`, `start_sweep`, `job_status`, `cancel_job`, `list_jobs`, `results`, `metric`, `sources`, `plot`, `is_sweep_file`, `jobs_dir`.

## capabilities

```python
opentcad.agent.capabilities() -> dict
```

Everything a simulation file may use, from the live registries:
units, materials (and which can be device layers), process steps with
their fields, implant species and energy ranges, analyses with their
arguments, physics models by category, and metrics with their options.

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L95)

## examples

```python
opentcad.agent.examples() -> list[dict]
```

The example simulation and sweep files that ship with OpenTCAD.

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L153)

## example

```python
opentcad.agent.example(name: str) -> str
```

The text of one example file (``examples()`` lists them).

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L170)

## check

```python
opentcad.agent.check(path=None, text: Optional[str] = None) -> dict
```

Check a simulation or sweep file, given as a path or as YAML/JSON text.

Returns ``{"ok": True, "kind", "summary"}`` or ``{"ok": False, "kind",
"problems": [{"path", "message"}, ...]}``. Each problem names the field
(e.g. ``recipe[1].energy_keV``) and, where it can, the values allowed.
A sweep given as text resolves its ``base`` from the current folder.

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L206)

## start_run

```python
opentcad.agent.start_run(path, results_file=None, *, wait_s: float = 0.0) -> dict
```

Check ``path`` and, if it is clean, run it in a separate process.

Returns the check's problems if there are any; otherwise the job's status
(``job_status``) after waiting up to ``wait_s`` seconds. Results go to
``results_file`` (default: next to the file, ``NAME.results.json``).

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L297)

## start_sweep

```python
opentcad.agent.start_sweep(
    path,
    out_dir=None,
    *,
    jobs: int = 1,
    wait_s: float = 0.0,
) -> dict
```

Check a sweep file and run it in a separate process. Output (default:
the file's name without ``.yaml``) holds ``table.csv``, ``sweep.json``
and each point's file and results.

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L315)

## job_status

```python
opentcad.agent.job_status(job_id: str, *, wait_s: float = 0.0) -> dict
```

A job's state — ``running``, ``succeeded``, ``failed`` or
``cancelled`` — after waiting up to ``wait_s`` seconds for it to finish,
with the last lines of its log. A finished run includes its results
summary; a failed one the error the run reported.

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L339)

## cancel_job

```python
opentcad.agent.cancel_job(job_id: str) -> dict
```

Stop a running job.

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L392)

## list_jobs

```python
opentcad.agent.list_jobs() -> list[dict]
```

Every job this process started, newest first (without results).

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L407)

## results

```python
opentcad.agent.results(path, *, include_data: bool = False) -> dict
```

What a results file (``opentcad run`` or a sweep point) holds: each
analysis with its type, number of points and the range of every
quantity, with units. ``include_data`` adds the full arrays.

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L482)

## metric

```python
opentcad.agent.metric(path, analysis: str, name: str, **options) -> dict
```

A registered metric of one analysis in a results file, e.g.
``metric(f, "idvg", "vth_max_gm", vds=0.05)`` or ``metric(f, "forward",
"value_at", x=0.7)``. ``capabilities()["metrics"]`` lists the metrics
and their options.

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L515)

## sources

```python
opentcad.agent.sources(path, *, missing_only: bool = False) -> dict
```

Each value a run used, with the sources its data file or code cites.
``missing_only`` keeps only the values with no published source (none
recorded, or OpenTCAD's own choice).

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L528)

## plot

```python
opentcad.agent.plot(path, analysis: Optional[str] = None, out=None) -> dict
```

Draw the analyses of a results file (all that are curves, or just
``analysis``) as a PNG. I–V is drawn on a log scale of |I|; C–V, AC and
transient curves linearly. Returns ``{"png": path, "analyses": [...]}``.

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L551)

## is_sweep_file

```python
opentcad.agent.is_sweep_file(path) -> bool
```

True if ``path`` is a sweep file (it has a ``vary`` section).

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L183)

## jobs_dir

```python
opentcad.agent.jobs_dir() -> Path
```

Where job logs go: ``$OPENTCAD_JOBS_DIR``, else a folder in the temp dir.

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/agent.py#L279)

Import from `opentcad.mcp_server`: `build_server`, `main`.

## build_server

```python
opentcad.mcp_server.build_server()
```

The MCP server with OpenTCAD's tools. Raises ImportError (with the
install command) if the MCP SDK 2 isn't installed.

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/mcp_server.py#L45)

## main

```python
opentcad.mcp_server.main() -> None
```

Serve over stdio (what ``opentcad mcp`` runs).

[source](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/mcp_server.py#L180)
