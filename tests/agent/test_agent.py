"""
The agent interface: opentcad.agent, the CLI's --json output and the MCP
server. Runs use the p-n diode example, which takes a few seconds.
"""
import asyncio
import json
import shutil
from pathlib import Path

import pytest

from opentcad import agent
from opentcad.cli import main
from opentcad.io.deck import example_decks_dir

EXAMPLES = example_decks_dir()
BAD = "structure: {width_um: 1, layers: [{name: a, thickness_um: 0.5, material: Silcon}]}"

MOSCAP_THAT_FAILS = """\
version: 1
name: moscap_fail
structure:
  width_um: 0.2
  layers:
    - {name: body, thickness_um: 0.3, material: Si, doping_Na: 8.28e17}
    - {name: oxide, thickness_um: 0.004148, material: SiO2}
  contacts:
    - {name: body, x_um: [0.0, 0.2], layer: body, surface: bottom}
    - {name: gate, x_um: [0.0, 0.2], layer: oxide, surface: top, flat_band_shift_V: -0.564}
mesh: {size_um: 0.01}
device: {}
analyses:
  - {name: cv, type: cv, terminal: gate, reference: body, v_start: 0.0, v_end: 1.5, v_step: 0.05}
"""


def test_capabilities_list_what_a_file_may_use():
    caps = agent.capabilities()
    assert "Si" in caps["materials"]["device_layers"]
    assert caps["process_steps"]["implant"]["fields"]["dose_cm2"]["required"]
    assert caps["analyses"]["iv"]["returns"] == ["voltage [V]", "current [A/cm]"]
    assert "anode_contact" in caps["analyses"]["iv"]["arguments"]
    assert "vds" in caps["metrics"]["vth_max_gm"]["options"]
    assert "klaassen" in caps["physics_models"]["mobility"]
    json.dumps(caps)                                   # all of it is JSON


def test_check_names_the_field_and_the_allowed_values():
    res = agent.check(text=BAD)
    assert not res["ok"]
    (problem,) = res["problems"]
    assert problem["path"] == "structure.layers[0].material"
    assert "Silcon" in problem["message"] and "'Si'" in problem["message"]


def test_a_bad_substrate_does_not_fail_the_layers_above_it():
    two = ("structure: {width_um: 1, layers: [{name: a, thickness_um: 0.5, material: Silcon},"
           " {name: b, thickness_um: 0.1, material: SiO2}]}")
    (problem,) = agent.check(text=two)["problems"]
    assert problem["path"] == "structure.layers[0].material"


def test_check_summarizes_simulation_and_sweep_files():
    sim = agent.check(EXAMPLES / "nmos_implanted.yaml")
    assert sim["ok"] and sim["kind"] == "simulation"
    assert {"name": "idvg", "type": "iv"} in sim["summary"]["analyses"]
    sweep = agent.check(EXAMPLES / "nmos_tox_sweep.yaml")
    assert sweep["ok"] and sweep["kind"] == "sweep" and sweep["summary"]["points"] > 1
    with pytest.raises(ValueError):
        agent.check()


def test_examples_are_listed_and_readable():
    names = {e["name"]: e for e in agent.examples()}
    assert names["nmos_tox_sweep.yaml"]["kind"] == "sweep"
    assert "structure:" in agent.example("pn_diode.yaml")
    with pytest.raises(FileNotFoundError):
        agent.example("nope.yaml")


def test_cli_json_output(tmp_path, capfd):
    bad = tmp_path / "bad.yaml"
    bad.write_text(BAD)
    assert main(["check", str(bad), "--json"]) == 1
    out = json.loads(capfd.readouterr().out)
    assert out["problems"][0]["path"] == "structure.layers[0].material"

    assert main(["schema"]) == 0
    schema = json.loads(capfd.readouterr().out)
    assert set(schema["required"]) == {"version", "name", "structure"}

    assert main(["schema", "--text"]) == 0
    assert capfd.readouterr().out.startswith("UNITS:")

    assert main(["plugins", "--json"]) == 0
    assert "metrics" in json.loads(capfd.readouterr().out)


@pytest.fixture
def pn_results(tmp_path):
    """The p-n diode example, run as a job."""
    deck = tmp_path / "pn_diode.yaml"
    shutil.copy(EXAMPLES / "pn_diode.yaml", deck)
    status = agent.start_run(deck, wait_s=240)
    assert status["state"] == "succeeded", status
    return status


@pytest.mark.requires_devsim
def test_run_job_then_results_metric_sources_and_plot(pn_results):
    path = Path(pn_results["results_file"])
    forward = pn_results["results"]["analyses"]["forward"]
    assert forward["type"] == "iv" and forward["points"] > 3
    assert forward["current"]["unit"] == "A/cm"

    full = agent.results(path, include_data=True)
    v, i = full["analyses"]["forward"]["data"].values()
    m = agent.metric(path, "forward", "value_at", x=v[-1])
    assert m["value"] == pytest.approx(i[-1])

    missing = agent.sources(path, missing_only=True)
    assert {x["name"] for x in missing["values"]} == {"recombination.tau_n_s",
                                                      "recombination.tau_p_s"}
    png = Path(agent.plot(path)["png"])
    assert png.is_file() and png.read_bytes()[:4] == b"\x89PNG"

    # Older results files have no analysis_types; the types are inferred.
    data = json.loads(path.read_text())
    data.pop("analysis_types")
    old = path.with_name("old.results.json")
    old.write_text(json.dumps(data))
    assert agent.results(old)["analyses"]["forward"]["points"] == forward["points"]

    assert pn_results["job_id"] in {j["job_id"] for j in agent.list_jobs()}


@pytest.mark.requires_devsim
def test_a_failed_run_says_where_and_what_to_try(tmp_path):
    deck = tmp_path / "moscap.yaml"
    deck.write_text(MOSCAP_THAT_FAILS)
    status = agent.start_run(deck, wait_s=240)
    assert status["state"] == "failed" and status["exit_status"] == 2
    assert "Convergence failure" in status["error"]
    assert status["failed_in"].startswith("cv")
    assert "v_step" in status["hint"]


def test_a_file_with_problems_is_not_started(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text(BAD)
    res = agent.start_run(bad)
    assert res["started"] is False and res["problems"]
    with pytest.raises(KeyError):
        agent.job_status("no-such-job")


def test_mcp_server_exposes_the_tools():
    pytest.importorskip("mcp.server.mcpserver")
    from opentcad.mcp_server import build_server
    server = build_server()

    async def go():
        names = {t.name for t in await server.list_tools()}
        res = await server.call_tool("check", {"text": BAD})
        uris = {str(r.uri) for r in await server.list_resources()}
        return names, res, uris

    names, res, uris = asyncio.run(go())
    assert {"reference", "schema", "capabilities", "check", "run", "job_status",
            "results", "metric", "sources", "plot"} <= names
    assert "structure.layers[0].material" in res.content[0].text
    assert uris == {"opentcad://reference", "opentcad://schema"}
