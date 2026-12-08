# Releasing to PyPI

OpenTCAD builds as a standard wheel and source package. Publishing is a
maintainer step that needs your PyPI account; nothing in the repo uploads
automatically.

## Checked on 2026-12-08 (version 0.1.0)

- `python -m build` in a clean clone produces `opentcad-0.1.0-py3-none-any.whl`
  (91 files) and `opentcad-0.1.0.tar.gz`. Both pass `twine check`.
- **Wheel contents:** the package, its data tables (materials,
  implant/diffusion) and the example simulation files under
  `opentcad/_examples/decks/`, which are also the assistant's templates
  (see `opentcad.io.deck.example_decks_dir`). It also provides the
  `opentcad` command.
- **Dependencies:** numpy, scipy, pyvista, pydantic, gmsh, devsim,
  matplotlib, pyyaml. The extras are `topography` (ViennaLS, whose current
  wheels are GPL v3, so it's kept optional), `gui` (streamlit, plotly), `mcp`
  (the MCP Python SDK 2, for `opentcad mcp`) and `dev`.
- **The project page:** the README's links are absolute GitHub URLs, so they
  work on PyPI.
- **Clean install check:** a fresh Python 3.14 venv with only the wheel and its
  `mcp` extra, so no ViennaLS.
  - `opentcad check` works on the packaged NMOS example, and
    `opentcad run --json` on the diode, whose current matches the source tree.
  - `opentcad schema --text` prints the reference.
  - An MCP session over stdio against the installed `opentcad mcp` lists 15
    tools, checks and runs the diode, computes a metric, returns a plot and
    lists the values without a published source.
- **The source tree's tests:** 700 passed, 1 skipped.
- The name `opentcad` had no distribution on PyPI.

## Before an upload

- Set the version (`project.version` in `pyproject.toml` and `__version__` in
  `opentcad/__init__.py`; PEP 440). A final version such as `0.1.0` is what
  `pip install opentcad` picks; pre-releases (`0.2.0a1`, `.dev0`) need `--pre`.
- Build from a clean clone: untracked files in `docs/` would otherwise go into
  the sdist.

## Steps

```bash
git clone https://github.com/abhineet-agarwal/opentcad.git && cd opentcad
# (a clean clone: untracked files in docs/ would otherwise go into the sdist)
python -m pip install build twine
python -m build
python -m twine check dist/*

# smoke test in a fresh environment
python -m venv /tmp/otc && /tmp/otc/bin/pip install dist/*.whl
EX=$(/tmp/otc/bin/python -c "from opentcad.io.deck import example_decks_dir; print(example_decks_dir())")
/tmp/otc/bin/opentcad check "$EX/nmos_implanted.yaml"
/tmp/otc/bin/opentcad run "$EX/pn_diode.yaml" -o /tmp/diode.json

# upload (your API token): TestPyPI first, then PyPI
python -m twine upload --repository testpypi dist/*
python -m twine upload dist/*
```
