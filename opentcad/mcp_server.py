"""
opentcad.mcp_server — OpenTCAD as an MCP server, so AI agents (Claude Code,
Cursor, Claude Desktop...) can check, run and read simulations as tools.

    opentcad mcp                       serve over stdio

Needs the MCP Python SDK 2: the ``mcp`` extra, or ``pip install 'mcp>=2'``.
Each tool wraps a function of ``opentcad.agent``. Simulations run as
background jobs in their own process: ``run`` returns at once (or after
``wait_s``) with a job id, and ``job_status`` reports progress and, when
done, the results. Relative paths are resolved from the folder the server
was started in.
"""
from typing import Any, Optional

from opentcad import agent

INSTRUCTIONS = """\
OpenTCAD simulates semiconductor devices in 2-D: a structure (layers,
regions, contacts), a process recipe (deposit, etch, oxidize, implant,
anneal), physics models and analyses (iv, cv, transient, ac, fields).
A whole simulation is one YAML file.

Workflow:
1. Read `reference` (units, materials, steps, models, analyses) and, for an
   example, `list_examples` / `get_example` (pn_diode.yaml, nmos_implanted.yaml).
2. Write a simulation file. Units: lengths µm, doping cm^-3, implant keV and
   cm^-2, process °C and s, device K, voltages V. Every value the user didn't
   give is your assumption: tell the user each one you chose and why.
3. `check` it. Each problem names the field and the allowed values; fix and
   check again until it is clean.
4. `run` it. Short runs finish within wait_s; otherwise poll `job_status`.
   A 2-D transistor takes seconds per bias point.
5. Read `results`, compute numbers with `metric` (vth_max_gm, value_at...),
   look at curves with `plot`.
6. Before quoting a material value, check `sources` (missing_only=true lists
   values with no published source).

Currents and capacitances are per cm of device width (A/cm, F/cm).
OpenTCAD solves Poisson and drift-diffusion; it has no tunnelling through
insulators, ferroelectrics, phase change or magnetism.
"""


def build_server():
    """The MCP server with OpenTCAD's tools. Raises ImportError (with the
    install command) if the MCP SDK 2 isn't installed."""
    try:
        from mcp.server.mcpserver import Image, MCPServer
    except ImportError as exc:
        raise ImportError("opentcad mcp needs the MCP Python SDK 2: pip install 'mcp>=2' "
                          "(or install OpenTCAD with its mcp extra)") from exc
    from opentcad import __version__

    server = MCPServer(name="opentcad", title="OpenTCAD", instructions=INSTRUCTIONS,
                       version=str(__version__),
                       website_url="https://github.com/abhineet-agarwal/opentcad")

    @server.tool()
    def reference() -> str:
        """The simulation-file reference: units, materials (and which can be
        device layers), contacts, every process step with its fields and
        defaults, implant species and energy ranges, physics models, and
        analyses with their arguments. Read this before writing a file."""
        from opentcad.io.schema import reference_sheet
        return reference_sheet()

    @server.tool()
    def schema() -> dict[str, Any]:
        """JSON Schema of a simulation file, built from the live registries."""
        from opentcad.io.schema import deck_json_schema
        return deck_json_schema()

    @server.tool()
    def capabilities() -> dict[str, Any]:
        """Everything a simulation file may use, as structured data: units,
        materials, process steps and fields, implant species, analyses and
        what they return, physics models, and metrics with their options."""
        return agent.capabilities()

    @server.tool()
    def list_examples() -> list[dict[str, Any]]:
        """The example simulation and sweep files that ship with OpenTCAD."""
        return agent.examples()

    @server.tool()
    def get_example(name: str) -> str:
        """The YAML text of an example file, e.g. 'nmos_implanted.yaml'."""
        return agent.example(name)

    @server.tool()
    def check(file: Optional[str] = None, text: Optional[str] = None) -> dict[str, Any]:
        """Check a simulation or sweep file without running it. Give a path
        (`file`) or the YAML/JSON itself (`text`). Returns ok, a summary, or
        every problem with the field it is in and the values allowed."""
        return agent.check(file, text)

    @server.tool()
    def run(file: str, results_file: Optional[str] = None,
            wait_s: float = 30.0) -> dict[str, Any]:
        """Check, then run a simulation file in a background process.
        Waits up to `wait_s` seconds; if it isn't done, returns a job id for
        `job_status`. When it finishes, the status includes a results
        summary. Results go to NAME.results.json next to the file unless
        `results_file` is given."""
        return agent.start_run(file, results_file, wait_s=wait_s)

    @server.tool()
    def sweep(file: str, out_dir: Optional[str] = None, jobs: int = 1,
              wait_s: float = 0.0) -> dict[str, Any]:
        """Check, then run a sweep file (a base simulation file plus the
        values to vary and the metrics to extract) in a background process.
        `jobs` points run in parallel. Output: table.csv, sweep.json and
        every point's file and results."""
        return agent.start_sweep(file, out_dir, jobs=jobs, wait_s=wait_s)

    @server.tool()
    def job_status(job_id: str, wait_s: float = 0.0) -> dict[str, Any]:
        """A job's state (running, succeeded, failed, cancelled) after
        waiting up to `wait_s` seconds, with the end of its log, the error if
        it failed, and the results summary if it succeeded."""
        return agent.job_status(job_id, wait_s=wait_s)

    @server.tool()
    def cancel_job(job_id: str) -> dict[str, Any]:
        """Stop a running job."""
        return agent.cancel_job(job_id)

    @server.tool()
    def list_jobs() -> list[dict[str, Any]]:
        """Every job this server started, newest first."""
        return agent.list_jobs()

    @server.tool()
    def results(results_file: str, include_data: bool = False) -> dict[str, Any]:
        """What a results file holds: each analysis with its type, number of
        points and the range of each quantity, with units. Set
        `include_data` for the full arrays."""
        return agent.results(results_file, include_data=include_data)

    @server.tool()
    def metric(results_file: str, analysis: str, metric: str,
               options: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Compute a metric of one analysis, e.g. metric='vth_max_gm' with
        options {'vds': 0.05} on an Id-Vg analysis, or 'value_at' with
        {'x': 1.5}. `capabilities` lists the metrics and their options."""
        return agent.metric(results_file, analysis, metric, **(options or {}))

    @server.tool()
    def sources(results_file: str, missing_only: bool = False) -> dict[str, Any]:
        """Each value a run used (material parameters, constants, implant
        moments, model constants) with the papers its data file or code
        cites. `missing_only` keeps the values with no published source."""
        return agent.sources(results_file, missing_only=missing_only)

    @server.tool()
    def plot(results_file: str, analysis: Optional[str] = None) -> Image:
        """Draw a results file's curves (or one analysis) as a PNG image:
        I-V on a log scale of |I|, C-V, AC and transient linearly."""
        res = agent.plot(results_file, analysis)
        return Image(path=res["png"])

    @server.resource("opentcad://reference", name="reference", mime_type="text/plain",
                     description="The simulation-file reference sheet")
    def reference_resource() -> str:
        from opentcad.io.schema import reference_sheet
        return reference_sheet()

    @server.resource("opentcad://schema", name="schema", mime_type="application/json",
                     description="JSON Schema of a simulation file")
    def schema_resource() -> str:
        import json

        from opentcad.io.schema import deck_json_schema
        return json.dumps(deck_json_schema(), indent=2)

    return server


def main() -> None:
    """Serve over stdio (what ``opentcad mcp`` runs)."""
    build_server().run("stdio")


if __name__ == "__main__":
    main()
