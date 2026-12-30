"""
opentcad.agent — OpenTCAD for programs and AI agents.

Every function returns plain JSON-friendly data and prints nothing. Long
simulations run as background jobs in their own process, so a caller can
start one, check on it and fetch the results. The CLI's ``--json`` flags
and the MCP server (``opentcad mcp``) are thin wrappers around these.

    capabilities()                       units, materials, process steps, implant species,
                                         analyses, physics models, metrics
    examples() / example(name)           the example simulation files that ship with OpenTCAD
    check(path=None, text=None)          every problem in a simulation or sweep file
    start_run(path) / start_sweep(path)  run in another process → a job
    job_status(id) / cancel_job(id) / list_jobs()
    results(path, include_data=False)    what a results file holds, analysis by analysis
    metric(path, analysis, name, ...)    a registered metric (vth_max_gm, value_at...)
    sources(path, missing_only=False)    each value a run used and its source
    plot(path, analysis=None, out=None)  draw a results file as a PNG

A typical loop: read ``capabilities()`` or ``opentcad.io.reference_sheet()``,
write a simulation file, ``check`` it until it is clean, ``start_run``, wait
with ``job_status``, then read ``results``, ``metric`` and ``sources``.

Jobs are held in memory by the process that started them; results files
stay on disk.
"""
from __future__ import annotations

import dataclasses
import inspect
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import typing
import uuid
from pathlib import Path
from typing import Any, Optional

__all__ = ["capabilities", "examples", "example", "check", "start_run", "start_sweep",
           "job_status", "cancel_job", "list_jobs", "results", "metric", "sources", "plot",
           "is_sweep_file", "jobs_dir"]

#: What each analysis type returns, in the order it returns it.
ANALYSIS_OUTPUTS = {
    "iv": [("voltage", "V"), ("current", "A/cm")],
    "cv": [("voltage", "V"), ("capacitance", "F/cm")],
    "transient": [("time", "s"), ("current", "A/cm")],
    "ac": [("frequency", "Hz"), ("admittance", "S/cm")],
}
_PER_CM = ("Currents, capacitances and admittances are per cm of device width "
           "(out of the 2-D plane): multiply A/cm by 1e-4 for A/µm.")
_NOISE = ("Searching DEVSIM_MATH_LIBS", "Loading \"", "Skipping ", "loading UMFPACK")

#: What to try when a run fails with a known error (matched in the error text).
FAILURE_HINTS = [
    ("Convergence failure",
     "The solver's Newton iterations did not converge at some bias. Try, in order: a "
     "smaller v_step; a sweep that stops short of where it failed (failed_in names "
     "the analysis); a different mesh size (mesh.size_um), since very fine "
     "elements in thin oxides can stall the solve. A MOS capacitor with no source or "
     "drain has no supply of minority carriers, so deep inversion is hard to "
     "converge: stop the sweep earlier, or add n+/p+ source and drain regions so the "
     "structure is a transistor."),
    ("is not registered", "A name in the file is not registered; capabilities() lists "
     "what is."),
]


def _plain(v):
    """JSON-friendly copy of a default value or result."""
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else str(v)
    if isinstance(v, complex):
        return [v.real, v.imag]
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if hasattr(v, "tolist"):
        return _plain(v.tolist())
    if hasattr(v, "value"):                       # enums (Material)
        return _plain(v.value)
    return repr(v)


# =============================================================================
# What OpenTCAD can do
# =============================================================================
def capabilities() -> dict:
    """Everything a simulation file may use, from the live registries:
    units, materials (and which can be device layers), process steps with
    their fields, implant species and energy ranges, analyses with their
    arguments, physics models by category, and metrics with their options."""
    from opentcad import plugins
    from opentcad.io import schema as s
    from opentcad.materials.registry import data_materials, material_file_problems

    steps = {}
    for h in plugins.registered_steps().values():
        fields = {}
        if dataclasses.is_dataclass(h.step_type):
            hints = typing.get_type_hints(h.step_type)
            for f in dataclasses.fields(h.step_type):
                if not f.init:
                    continue
                info: dict[str, Any] = {"type": s._text_for(hints.get(f.name, Any))}
                enum = s._FIELD_ENUMS.get((h.name, f.name))
                if enum:
                    info["one_of"] = list(enum)
                if f.default is not dataclasses.MISSING:
                    info["default"] = _plain(f.default)
                elif f.default_factory is dataclasses.MISSING:
                    info["required"] = True
                fields[f.name] = info
        steps[h.name] = {"stage": h.stage, "fields": fields}

    def args_of(fn, skip=1):
        out = {}
        for p in list(inspect.signature(fn).parameters.values())[skip:]:
            if p.kind in (p.VAR_KEYWORD, p.VAR_POSITIONAL):
                continue
            out[p.name] = ({"required": True} if p.default is inspect.Parameter.empty
                           else {"default": _plain(p.default)})
        return out

    analyses = {}
    for name in plugins.available_analyses():
        analyses[name] = {"arguments": args_of(plugins.get_analysis(name))}
        if name in ANALYSIS_OUTPUTS:
            analyses[name]["returns"] = [f"{q} [{u}]" for q, u in ANALYSIS_OUTPUTS[name]]
        elif name == "fields":
            analyses[name]["returns"] = ["a map of Potential, Electrons and Holes (.vtu)"]
    return {
        "units": {"length": "µm", "doping": "cm^-3", "implant_energy": "keV",
                  "implant_dose": "cm^-2", "process_temperature": "°C", "time": "s",
                  "device_temperature": "K", "voltage": "V", "note": _PER_CM},
        "materials": {"all": s._materials(), "device_layers": s._device_materials(),
                      "from_files": {e.symbol: {"name": e.display_name,
                                                "is_insulator": e.is_insulator,
                                                "file": e.path}
                                     for e in data_materials().values()},
                      "unusable_files": material_file_problems()},
        "process_steps": steps,
        "implant_species": {name: {"symbol": sym, "energy_keV": [lo, hi]}
                            for name, (sym, lo, hi) in s._species_ranges().items()},
        "analyses": analyses,
        "physics_models": {c: plugins.available_models(c) for c in plugins.MODEL_CATEGORIES},
        "metrics": {name: {"options": args_of(plugins.get_metric(name))}
                    for name in plugins.available_metrics()},
    }


def examples() -> list[dict]:
    """The example simulation and sweep files that ship with OpenTCAD."""
    import yaml

    from opentcad.io.deck import _Loader, example_decks_dir
    out = []
    for f in sorted(example_decks_dir().glob("*.yaml")):
        try:
            data = yaml.load(f.read_text(), Loader=_Loader) or {}
        except Exception:
            data = {}
        out.append({"name": f.name, "kind": "sweep" if "vary" in data else "simulation",
                    "description": str(data.get("description", "")).strip(),
                    "path": str(f)})
    return out


def example(name: str) -> str:
    """The text of one example file (``examples()`` lists them)."""
    from opentcad.io.deck import example_decks_dir
    path = example_decks_dir() / Path(name).name
    if not path.is_file():
        raise FileNotFoundError(f"no example {name!r}; available: "
                                f"{[e['name'] for e in examples()]}")
    return path.read_text()


# =============================================================================
# Checking files
# =============================================================================
def is_sweep_file(path) -> bool:
    """True if ``path`` is a sweep file (it has a ``vary`` section)."""
    import yaml

    from opentcad.io.deck import _Loader
    try:
        data = yaml.load(Path(path).read_text(), Loader=_Loader)
    except Exception:
        return False
    return isinstance(data, dict) and "vary" in data


def _deck_summary(deck) -> dict:
    s = deck.structure
    return {"name": deck.name, "width_um": s.width_um,
            "layers": [{"name": layer.name, "thickness_um": layer.thickness_um,
                        "material": _plain(layer.material)} for layer in s.layers],
            "regions": [r.name for r in s.regions],
            "contacts": [c.name for c in s.contacts],
            "recipe": [type(step).__name__.lower() for step in deck.recipe],
            "analyses": [{"name": a.name, "type": a.type} for a in deck.analyses]}


def check(path=None, text: Optional[str] = None) -> dict:
    """Check a simulation or sweep file, given as a path or as YAML/JSON text.

    Returns ``{"ok": True, "kind", "summary"}`` or ``{"ok": False, "kind",
    "problems": [{"path", "message"}, ...]}``. Each problem names the field
    (e.g. ``recipe[1].energy_keV``) and, where it can, the values allowed.
    A sweep given as text resolves its ``base`` from the current folder."""
    from opentcad.io.deck import DeckError, load_deck
    from opentcad.io.sweep import load_sweep
    if (path is None) == (text is None):
        raise ValueError("give either path or text")
    tmp = None
    if text is not None:
        tmp = tempfile.NamedTemporaryFile("w", suffix=".yaml", dir=os.getcwd()
                                          if _is_sweep_text(text) else None, delete=False)
        tmp.write(text)
        tmp.close()
        path = tmp.name
    path = Path(path)
    out: dict[str, Any] = {"file": None if tmp else str(path)}
    try:
        if not path.is_file():
            return {**out, "ok": False, "kind": None,
                    "problems": [{"path": "", "message": f"no such file: {path}"}]}
        sweep = is_sweep_file(path)
        out["kind"] = "sweep" if sweep else "simulation"
        try:
            if sweep:
                sw = load_sweep(path)
                out["summary"] = {"name": sw.name, "points": len(sw.points), "mode": sw.mode,
                                  "vary": [p for p, _ in sw.vary],
                                  "metrics": [m.name for m in sw.metrics]}
            else:
                out["summary"] = _deck_summary(load_deck(path))
        except DeckError as exc:
            return {**out, "ok": False,
                    "problems": [{"path": p, "message": m} for p, m in exc.problems]}
        return {**out, "ok": True}
    finally:
        if tmp:
            Path(tmp.name).unlink(missing_ok=True)


def _is_sweep_text(text: str) -> bool:
    import yaml

    from opentcad.io.deck import _Loader
    try:
        data = yaml.load(text, Loader=_Loader)
    except Exception:
        return False
    return isinstance(data, dict) and "vary" in data


# =============================================================================
# Jobs
# =============================================================================
@dataclasses.dataclass
class _Job:
    id: str
    kind: str                     # "run" or "sweep"
    file: str
    output: str                   # results JSON, or the sweep's output folder
    log: str
    proc: subprocess.Popen
    started: float
    ended: Optional[float] = None
    cancelled: bool = False


_JOBS: dict[str, _Job] = {}


def jobs_dir() -> Path:
    """Where job logs go: ``$OPENTCAD_JOBS_DIR``, else a folder in the temp dir."""
    d = Path(os.environ.get("OPENTCAD_JOBS_DIR") or Path(tempfile.gettempdir()) / "opentcad-jobs")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _start(kind: str, file, output: str, extra: list[str], wait_s: float) -> dict:
    job_id = uuid.uuid4().hex[:10]
    log = jobs_dir() / f"{job_id}.log"
    cmd = [sys.executable, "-m", "opentcad.cli", kind, str(file), "-o", output, *extra]
    with open(log, "wb") as fh:
        proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, start_new_session=True)
    _JOBS[job_id] = _Job(job_id, kind, str(file), output, str(log), proc, time.time())
    return job_status(job_id, wait_s=wait_s)


def start_run(path, results_file=None, *, wait_s: float = 0.0) -> dict:
    """Check ``path`` and, if it is clean, run it in a separate process.

    Returns the check's problems if there are any; otherwise the job's status
    (``job_status``) after waiting up to ``wait_s`` seconds. Results go to
    ``results_file`` (default: next to the file, ``NAME.results.json``)."""
    c = check(path)
    if not c["ok"]:
        return {**c, "started": False}
    if c["kind"] != "simulation":
        return {**c, "ok": False, "started": False,
                "problems": [{"path": "", "message": "this is a sweep file; use start_sweep"}]}
    path = Path(path).resolve()
    out = str(Path(results_file).resolve()) if results_file else \
        str(path.with_suffix(".results.json"))
    return _start("run", path, out, [], wait_s)


def start_sweep(path, out_dir=None, *, jobs: int = 1, wait_s: float = 0.0) -> dict:
    """Check a sweep file and run it in a separate process. Output (default:
    the file's name without ``.yaml``) holds ``table.csv``, ``sweep.json``
    and each point's file and results."""
    c = check(path)
    if not c["ok"]:
        return {**c, "started": False}
    if c["kind"] != "sweep":
        return {**c, "ok": False, "started": False,
                "problems": [{"path": "", "message": "not a sweep file; use start_run"}]}
    path = Path(path).resolve()
    out = str(Path(out_dir).resolve()) if out_dir else str(path.with_suffix(""))
    return _start("sweep", path, out, ["-j", str(int(jobs))], wait_s)


def _log_lines(job: _Job) -> list[str]:
    try:
        text = Path(job.log).read_text(errors="replace")
    except OSError:
        return []
    return [line for line in text.splitlines() if line.strip()
            and not line.startswith(_NOISE)]


def job_status(job_id: str, *, wait_s: float = 0.0) -> dict:
    """A job's state — ``running``, ``succeeded``, ``failed`` or
    ``cancelled`` — after waiting up to ``wait_s`` seconds for it to finish,
    with the last lines of its log. A finished run includes its results
    summary; a failed one the error the run reported."""
    job = _JOBS.get(job_id)
    if job is None:
        raise KeyError(f"no job {job_id!r} in this process; jobs: {sorted(_JOBS)}")
    if wait_s > 0 and job.proc.poll() is None:
        try:
            job.proc.wait(timeout=wait_s)
        except subprocess.TimeoutExpired:
            pass
    code = job.proc.poll()
    if code is not None and job.ended is None:
        job.ended = time.time()
    state = ("running" if code is None else "cancelled" if job.cancelled
             else "succeeded" if code == 0 else "failed")
    lines = _log_lines(job)
    out: dict[str, Any] = {
        "job_id": job.id, "kind": job.kind, "file": job.file, "state": state,
        "elapsed_s": round((job.ended or time.time()) - job.started, 1),
        "log_file": job.log, "log_tail": lines[-12:]}
    if job.kind == "run":
        out["results_file"] = job.output
    else:
        out["output_dir"] = job.output
        out["table"] = str(Path(job.output) / "table.csv")
    if state == "succeeded" and job.kind == "run" and Path(job.output).is_file():
        out["results"] = results(job.output)
    if state == "succeeded" and job.kind == "sweep":
        table = Path(job.output) / "sweep.json"
        if table.is_file():
            try:
                rows = json.loads(table.read_text()).get("rows", [])
                out["points"] = {"ok": sum(r.get("status") == "ok" for r in rows),
                                 "failed": sum(r.get("status") != "ok" for r in rows)}
            except (OSError, ValueError):
                pass
    if state == "failed":
        errs = [ln for ln in lines if ln.startswith(("run failed:", "  "))
                or "problem" in ln or "failed" in ln]
        out["error"] = "\n".join(errs[-6:]) or (lines[-1] if lines else f"exit status {code}")
        out["exit_status"] = code
        analyses = [ln.split("analysis ", 1)[1] for ln in lines if "] analysis " in ln]
        if analyses:
            out["failed_in"] = analyses[-1]
        hints = [h for key, h in FAILURE_HINTS if key in out["error"]]
        if hints:
            out["hint"] = " ".join(hints)
    return out


def cancel_job(job_id: str) -> dict:
    """Stop a running job."""
    job = _JOBS.get(job_id)
    if job is None:
        raise KeyError(f"no job {job_id!r} in this process; jobs: {sorted(_JOBS)}")
    if job.proc.poll() is None:
        job.cancelled = True
        job.proc.terminate()
        try:
            job.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            job.proc.kill()
    return job_status(job_id)


def list_jobs() -> list[dict]:
    """Every job this process started, newest first (without results)."""
    out = []
    for job in sorted(_JOBS.values(), key=lambda j: j.started, reverse=True):
        st = job_status(job.id)
        st.pop("results", None)
        out.append(st)
    return out


# =============================================================================
# Reading results
# =============================================================================
def _load_results(path) -> dict:
    data = json.loads(Path(path).read_text())
    if not isinstance(data, dict) or "analyses" not in data:
        raise ValueError(f"{path}: not an OpenTCAD results file (no 'analyses')")
    return data


def _guess_type(value) -> Optional[str]:
    if isinstance(value, dict) and "meshfield" in value:
        return "fields"
    if isinstance(value, list) and len(value) == 2 and isinstance(value[0], list):
        second = value[1]
        if isinstance(second, dict):
            return "transient"
        if second and isinstance(second[0], list):
            return "ac"
    return None


def _span(values) -> dict:
    finite = [v for v in values if isinstance(v, (int, float)) and math.isfinite(v)]
    return {"min": min(finite), "max": max(finite)} if finite else {}


def _describe(name: str, kind: Optional[str], value, include_data: bool, base: Path) -> dict:
    entry: dict[str, Any] = {"type": kind}
    if kind == "fields":
        entry.update(value["meshfield"])
        vtu = base.with_name(f"{base.name.split('.')[0]}.{name}.vtu")
        if vtu.is_file():
            entry["vtu"] = str(vtu)
        return entry
    if kind in ("iv", "cv") or (kind is None and isinstance(value, list) and len(value) == 2
                                and all(isinstance(v, list) for v in value)):
        (xq, xu), (yq, yu) = ANALYSIS_OUTPUTS.get(kind or "iv", ANALYSIS_OUTPUTS["iv"])
        if kind is None:
            xq, xu, yq, yu = "x", "", "y", ""
        x, y = value
        entry.update({"points": len(x), xq: {"unit": xu, **_span(x)},
                      yq: {"unit": yu, **_span(y)}})
        if include_data:
            entry["data"] = {f"{xq}_{xu}".rstrip("_").replace("/", "_per_"): x,
                             f"{yq}_{yu}".rstrip("_").replace("/", "_per_"): y}
        return entry
    if kind == "transient":
        t, currents = value
        entry.update({"points": len(t), "time": {"unit": "s", **_span(t)},
                      "contacts": {c: {"unit": "A/cm", **_span(i)} for c, i in currents.items()}})
        if include_data:
            entry["data"] = {"time_s": t, "current_A_per_cm": currents}
        return entry
    if kind == "ac":
        f, y = value
        entry.update({"points": len(f), "frequency": {"unit": "Hz", **_span(f)},
                      "admittance": {"unit": "S/cm, [real, imag]"}})
        if include_data:
            entry["data"] = {"frequency_Hz": f, "admittance_S_per_cm": y}
        return entry
    entry["value"] = value if include_data else "(set include_data to see it)"
    return entry


def results(path, *, include_data: bool = False) -> dict:
    """What a results file (``opentcad run`` or a sweep point) holds: each
    analysis with its type, number of points and the range of every
    quantity, with units. ``include_data`` adds the full arrays."""
    from opentcad.provenance import summarize
    path = Path(path)
    data = _load_results(path)
    types = data.get("analysis_types") or {}
    out: dict[str, Any] = {"file": str(path), "deck": data.get("deck"),
                           "elapsed_s": data.get("elapsed_s"), "mesh": data.get("mesh"),
                           "analyses": {}, "note": _PER_CM}
    for name, value in data["analyses"].items():
        kind = types.get(name) or _guess_type(value)
        out["analyses"][name] = _describe(name, kind, value, include_data, path)
    prov = data.get("provenance")
    if prov:
        out["sources"] = {"summary": summarize(prov),
                          "values_without_source": prov.get("without_source"),
                          "opentcad_own_values": prov.get("opentcad_defaults")}
    return out


def _analysis_value(data: dict, analysis: str):
    try:
        value = data["analyses"][analysis]
    except KeyError:
        raise KeyError(f"no analysis {analysis!r}; the file has "
                       f"{sorted(data['analyses'])}") from None
    if isinstance(value, list):
        return tuple(value)
    return value


def metric(path, analysis: str, name: str, **options) -> dict:
    """A registered metric of one analysis in a results file, e.g.
    ``metric(f, "idvg", "vth_max_gm", vds=0.05)`` or ``metric(f, "forward",
    "value_at", x=0.7)``. ``capabilities()["metrics"]`` lists the metrics
    and their options."""
    from opentcad import plugins
    data = _load_results(path)
    fn = plugins.get_metric(name)
    value = fn(_analysis_value(data, analysis), **options)
    return {"file": str(path), "analysis": analysis, "metric": name,
            "options": _plain(options), "value": _plain(value)}


def sources(path, *, missing_only: bool = False) -> dict:
    """Each value a run used, with the sources its data file or code cites.
    ``missing_only`` keeps only the values with no published source (none
    recorded, or OpenTCAD's own choice)."""
    from opentcad.provenance import summarize, unpublished
    data = _load_results(path)
    prov = data.get("provenance")
    if not prov:
        raise ValueError(f"{path}: no provenance block; run the file again")
    table = prov.get("sources", {})
    values = [v for v in prov.get("values", [])
              if not missing_only or unpublished(v, table)]
    used = {s for v in values for s in v.get("sources", [])}
    return {"file": str(path), "summary": summarize(prov),
            "values": [{"group": v["group"], "name": v["name"], "value": _plain(v["value"]),
                        "sources": v.get("sources", [])} for v in values],
            "sources": {k: table[k] for k in sorted(used) if k in table},
            "models": prov.get("models", [])}


# =============================================================================
# Plotting
# =============================================================================
def plot(path, analysis: Optional[str] = None, out=None) -> dict:
    """Draw the analyses of a results file (all that are curves, or just
    ``analysis``) as a PNG. I–V is drawn on a log scale of |I|; C–V, AC and
    transient curves linearly. Returns ``{"png": path, "analyses": [...]}``."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path = Path(path)
    data = _load_results(path)
    types = data.get("analysis_types") or {}
    names = [analysis] if analysis else list(data["analyses"])
    curves = []
    for name in names:
        value = data["analyses"].get(name)
        if value is None:
            raise KeyError(f"no analysis {name!r}; the file has {sorted(data['analyses'])}")
        kind = types.get(name) or _guess_type(value) or "xy"
        if kind != "fields":
            curves.append((name, kind, value))
    if not curves:
        raise ValueError("nothing to plot: 'fields' results are maps; open their .vtu file")
    fig, axes = plt.subplots(1, len(curves), figsize=(4.2 * len(curves), 3.4), squeeze=False)
    for ax, (name, kind, value) in zip(axes[0], curves):
        if kind == "transient":
            t, currents = value
            for c, i in currents.items():
                ax.plot(t, i, label=c)
            ax.set_xlabel("time [s]")
            ax.set_ylabel("current [A/cm]")
            ax.legend()
        elif kind == "ac":
            f, y = value
            c = [yy[1] / (2 * math.pi * ff) if ff else float("nan") for ff, yy in zip(f, y)]
            ax.semilogx(f, c)
            ax.set_xlabel("frequency [Hz]")
            ax.set_ylabel("capacitance Im(Y)/2πf [F/cm]")
        else:
            x, y = value
            if kind == "iv":
                ax.semilogy(x, [abs(v) for v in y])
                ax.set_ylabel("|current| [A/cm]")
                ax.set_xlabel("voltage [V]")
            else:
                ax.plot(x, y)
                (xq, xu), (yq, yu) = ANALYSIS_OUTPUTS.get(kind, [("x", ""), ("y", "")])
                ax.set_xlabel(f"{xq} [{xu}]" if xu else xq)
                ax.set_ylabel(f"{yq} [{yu}]" if yu else yq)
        ax.set_title(f"{name} ({kind})")
        ax.grid(True, alpha=0.3)
    fig.tight_layout()
    png = Path(out) if out else path.with_suffix("").with_suffix(".png") \
        if path.name.endswith(".results.json") else path.with_suffix(".png")
    fig.savefig(png, dpi=120)
    plt.close(fig)
    return {"png": str(png), "analyses": [c[0] for c in curves]}
