"""
opentcad.cli — command-line interface.

    opentcad check FILE                 check a simulation or sweep file, list every problem
    opentcad run FILE [-o OUT.json]     run it; write analysis results as JSON
                      [--vtu MESH.vtu]  also save the final MeshField
                      [--verbose]       show DEVSIM's solver output
    opentcad sweep FILE [-o DIR] [-j N] run a sweep; table.csv + per-point results
    opentcad sources RESULTS.json       list every value a run used and its source
                      [--missing]       only the values with no published source
    opentcad plugins                    list registered steps, analyses, models,
                                        metrics, data folders and plugins
    opentcad schema [--text]            the simulation-file format: JSON Schema, or a
                                        text reference (units, steps, models, analyses)
    opentcad plot RESULTS.json [-o PNG] draw a results file's curves
    opentcad mcp                        serve OpenTCAD to AI agents over MCP (stdio)

check, run, sweep, sources, plugins and plot take --json: one JSON object on
stdout, for programs and agents (opentcad.agent). Progress goes to stderr.

Exit status: 0 success, 1 the file has problems, 2 the run (or a sweep
point) failed.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time
from pathlib import Path


@contextlib.contextmanager
def _quiet_stdout(enabled: bool):
    """Silence C-level stdout (DEVSIM prints every Newton iteration).
    Python-level messages go to stderr, so they still show."""
    if not enabled:
        yield
        return
    sys.stdout.flush()
    saved = os.dup(1)
    devnull = os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(devnull, 1)
        yield
    finally:
        sys.stdout.flush()
        os.dup2(saved, 1)
        os.close(devnull)
        os.close(saved)


def _err(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _json_out(obj) -> None:
    """One JSON object on stdout: the --json result."""
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=str), flush=True)


def _report(file, exc, as_json: bool = False) -> int:
    if as_json:
        _json_out({"file": str(file), "ok": False,
                   "problems": [{"path": p, "message": m} for p, m in exc.problems]})
        return 1
    _err(f"{file}: {len(exc.problems)} problem(s)")
    for path, msg in exc.problems:
        _err(f"  {path}: {msg}" if path else f"  {msg}")
    return 1


def _is_sweep_file(path) -> bool:
    from opentcad.agent import is_sweep_file
    return is_sweep_file(path)


def _cmd_check(args) -> int:
    from opentcad.io.deck import DeckError, load_deck
    from opentcad.io.sweep import load_sweep
    if args.json:
        from opentcad.agent import check
        with _quiet_stdout(True):
            res = check(args.file)
        _json_out(res)
        return 0 if res["ok"] else 1
    try:
        if _is_sweep_file(args.file):
            sweep = load_sweep(args.file)
            print(f"{args.file}: OK — sweep {sweep.name}: {len(sweep.points)} "
                  f"point(s) ({sweep.mode} of {len(sweep.vary)} parameter(s)), "
                  f"{len(sweep.metrics)} metric(s)")
            return 0
        deck = load_deck(args.file)
    except DeckError as exc:
        return _report(args.file, exc)
    print(f"{args.file}: OK — {deck.name}: {len(deck.structure.layers)} layer(s), "
          f"{len(deck.recipe)} recipe step(s), {len(deck.analyses)} analysis/es")
    return 0


def _cmd_sweep(args) -> int:
    from opentcad.io.deck import DeckError
    from opentcad.io.sweep import load_sweep, run_sweep
    try:
        sweep = load_sweep(args.file)
    except DeckError as exc:
        return _report(args.file, exc, args.json)
    outdir = Path(args.out) if args.out else Path(args.file).with_suffix("")
    t0 = time.time()
    _err(f"sweep {sweep.name}: {len(sweep.points)} point(s), jobs={args.jobs} "
         f"→ {outdir}")
    with _quiet_stdout(not args.verbose):
        result = run_sweep(sweep, outdir, jobs=args.jobs,
                           log=lambda m: _err(f"[{time.time()-t0:6.1f} s] {m}"))
    failed = [r for r in result.rows if r["status"] != "ok"]
    _err(f"table → {outdir / 'table.csv'}  ({len(result.rows) - len(failed)} ok, "
         f"{len(failed)} failed)")
    if args.json:
        _json_out({"file": str(args.file), "ok": not failed, "output_dir": str(outdir),
                   "table": str(outdir / "table.csv"),
                   "points": {"ok": len(result.rows) - len(failed), "failed": len(failed)},
                   "rows": result.rows})
    return 2 if failed else 0


def _cmd_run(args) -> int:
    from opentcad.io.deck import DeckError, load_deck, run_deck
    try:
        deck = load_deck(args.file)
    except DeckError as exc:
        return _report(args.file, exc, args.json)
    out_path = Path(args.out) if args.out else Path(args.file).with_suffix(".results.json")
    t0 = time.time()
    try:
        with _quiet_stdout(not args.verbose):
            result = run_deck(deck, log=lambda m: _err(f"[{time.time()-t0:6.1f} s] {m}"))
    except Exception as exc:          # report, don't dump a traceback at users
        _err(f"run failed: {type(exc).__name__}: {exc}")
        if args.json:
            _json_out({"file": str(args.file), "ok": False,
                       "error": f"{type(exc).__name__}: {exc}"})
        if args.verbose:
            raise
        return 2
    from opentcad.provenance import display_path, file_sha256, summarize
    mf = result.meshfield
    result.provenance.add_input("simulation file", path=display_path(args.file),
                                sha256=file_sha256(args.file))
    prov = result.provenance.to_dict()
    payload = {
        "deck": deck.name,
        "source": str(args.file),
        "elapsed_s": round(time.time() - t0, 2),
        "mesh": {"cells": int(mf.n_cells), "nodes": int(mf.n_points)},
        "analysis_types": {a.name: a.type for a in deck.analyses},
        "analyses": result.analyses_to_dict(),
        "provenance": prov,
    }
    out_path.write_text(json.dumps(payload, indent=2) + "\n")
    _err(f"results → {out_path}")
    _err(f"sources: {summarize(prov)}. List them with: opentcad sources {out_path}")
    from opentcad.geometry.formats import MeshField
    for name, res in result.analyses.items():
        if isinstance(res, MeshField):            # "fields" snapshots
            vtu = out_path.with_name(f"{out_path.name.split('.')[0]}.{name}.vtu")
            res.save(vtu)
            _err(f"fields {name} → {vtu}")
    if args.vtu:
        saved = mf.save(args.vtu)
        _err(f"mesh → {saved if saved else args.vtu}")
    if args.json:
        from opentcad.agent import results
        _json_out({"ok": True, **results(out_path)})
    return 0


def _cmd_sources(args) -> int:
    from opentcad.provenance import format_table
    try:
        data = json.loads(Path(args.file).read_text())
    except (OSError, ValueError) as exc:
        _err(f"{args.file}: can't read it as JSON ({exc})")
        return 1
    prov = data.get("provenance") if isinstance(data, dict) else None
    if not prov:
        _err(f"{args.file}: no provenance block. Results written by OpenTCAD "
             f"before provenance was recorded don't have one; run the file again.")
        return 1
    if args.json:
        from opentcad.agent import sources
        _json_out(sources(args.file, missing_only=args.missing))
        return 0
    print(format_table(prov, only_missing=args.missing))
    return 0


def _cmd_schema(args) -> int:
    with _quiet_stdout(True):
        from opentcad.io.schema import deck_json_schema, reference_sheet
        text = reference_sheet() if args.text else json.dumps(deck_json_schema(), indent=2)
    print(text)
    return 0


def _cmd_plot(args) -> int:
    from opentcad.agent import plot
    try:
        res = plot(args.file, args.analysis, args.out)
    except (OSError, ValueError, KeyError) as exc:
        if args.json:
            _json_out({"file": str(args.file), "ok": False, "error": str(exc)})
        else:
            _err(f"{args.file}: {exc}")
        return 1
    if args.json:
        _json_out({"ok": True, **res})
    else:
        _err(f"plot → {res['png']}")
    return 0


def _cmd_mcp(args) -> int:
    try:
        from opentcad.mcp_server import main as serve
    except ImportError as exc:
        _err(str(exc))
        return 1
    serve()
    return 0


def _cmd_plugins(args) -> int:
    from opentcad import plugins
    if args.json:
        from opentcad.agent import capabilities
        with _quiet_stdout(True):
            caps = capabilities()
        _json_out(caps)
        return 0
    print("Process steps:")
    for h in plugins.registered_steps().values():
        print(f"  {h.name:<18} {h.stage:<11} {h.step_type.__name__} ({h.source})")
    print("Analyses:")
    for name in plugins.available_analyses():
        print(f"  {name:<18} ({plugins._analyses[name][1]})")
    print("Physics models:")
    for cat in plugins.MODEL_CATEGORIES:
        print(f"  {cat:<14} {', '.join(plugins.available_models(cat))}")
    print("Metrics:")
    print(f"  {', '.join(plugins.available_metrics())}")
    from opentcad.materials.registry import data_materials, material_file_problems
    from opentcad.io.schema import _device_materials
    print("Materials a device can use:")
    print(f"  {', '.join(_device_materials())}")
    for e in data_materials().values():
        print(f"  {e.symbol:<18} {e.display_name}, "
              f"{'insulator' if e.is_insulator else 'semiconductor'} ({e.path})")
    for path, problem in material_file_problems().items():
        print(f"  not usable: {path} {problem}")
    print("Data folders:")
    for kind in plugins.DATA_KINDS:
        for d in plugins.data_dirs(kind):
            print(f"  {kind:<10} {d}")
    status = plugins.plugin_status()
    print("Entry-point plugins:" + ("" if status else " none"))
    for name, st in status.items():
        print(f"  {name}: {st}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="opentcad",
                                description="OpenTCAD command-line interface")
    sub = p.add_subparsers(dest="command", required=True)
    json_help = "print one JSON object on stdout (for programs and agents)"
    c = sub.add_parser("check", help="check a simulation file")
    c.add_argument("file")
    c.add_argument("--json", action="store_true", help=json_help)
    c.set_defaults(func=_cmd_check)
    r = sub.add_parser("run", help="run a simulation file")
    r.add_argument("file")
    r.add_argument("-o", "--out", help="results JSON (default: FILE.results.json)")
    r.add_argument("--vtu", help="also save the final MeshField to this .vtu path")
    r.add_argument("--verbose", action="store_true",
                   help="show solver output and full tracebacks")
    r.add_argument("--json", action="store_true", help=json_help)
    r.set_defaults(func=_cmd_run)
    sw = sub.add_parser("sweep", help="run a parameter sweep file")
    sw.add_argument("file")
    sw.add_argument("-o", "--out", help="output folder (default: FILE without .yaml)")
    sw.add_argument("-j", "--jobs", type=int, default=1,
                    help="points to run in parallel (separate processes)")
    sw.add_argument("--verbose", action="store_true", help="show solver output")
    sw.add_argument("--json", action="store_true", help=json_help)
    sw.set_defaults(func=_cmd_sweep)
    so = sub.add_parser("sources", help="list the values a run used and their sources")
    so.add_argument("file", help="a results JSON written by opentcad run (or a sweep "
                                 "point's JSON)")
    so.add_argument("--missing", action="store_true",
                    help="only the values with no published source (none recorded, or OpenTCAD's own)")
    so.add_argument("--json", action="store_true", help=json_help)
    so.set_defaults(func=_cmd_sources)
    pl = sub.add_parser("plugins", help="list registered extensions")
    pl.add_argument("--json", action="store_true",
                    help="everything a simulation file may use, as JSON")
    pl.set_defaults(func=_cmd_plugins)
    sc = sub.add_parser("schema", help="print the simulation-file format")
    sc.add_argument("--text", action="store_true",
                    help="a text reference (units, steps, models, analyses) instead of "
                         "JSON Schema")
    sc.set_defaults(func=_cmd_schema)
    pt = sub.add_parser("plot", help="draw a results file's curves as a PNG")
    pt.add_argument("file", help="a results JSON written by opentcad run")
    pt.add_argument("--analysis", help="only this analysis")
    pt.add_argument("-o", "--out", help="PNG path (default: next to the results file)")
    pt.add_argument("--json", action="store_true", help=json_help)
    pt.set_defaults(func=_cmd_plot)
    mc = sub.add_parser("mcp", help="serve OpenTCAD to AI agents over MCP (stdio); "
                                    "needs the MCP SDK: pip install 'mcp>=2'")
    mc.set_defaults(func=_cmd_mcp)
    from opentcad.catalog_cli import add_catalog_parser
    add_catalog_parser(sub)
    from opentcad.design_cli import add_design_parser
    add_design_parser(sub)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
