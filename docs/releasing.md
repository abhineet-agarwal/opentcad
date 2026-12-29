# Releasing to PyPI

OpenTCAD builds as a standard wheel and source package. Publishing is a
maintainer step that needs your PyPI account.

{% hint style="info" %}
**The package is `opentcad-hub` on PyPI.** Since 2026-12-24, [`opentcad` there](https://pypi.org/project/opentcad/) is
another author's project, and PyPI doesn't transfer names between active projects. Only
the PyPI name differs: users run `pip install opentcad-hub`, then `import opentcad` and the
`opentcad` command.
{% endhint %}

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
- These checks ran under the old package name, `opentcad`.

## Before an upload

- Set the version (`project.version` in `pyproject.toml` and `__version__` in
  `opentcad/__init__.py`; PEP 440). A final version such as `0.1.0` is what
  `pip install opentcad-hub` picks; pre-releases (`0.2.0a1`, `.dev0`) need `--pre`.
- Build from a clean clone: untracked files in `docs/` would otherwise go into
  the sdist.

## Automatic releases

`.github/workflows/release.yml` publishes when a version tag is pushed, without a stored
token. Version 0.1.0 went out this way on 2026-12-29. The setup, done once:

1. On PyPI, open *Your projects → Publishing* and add a pending trusted publisher: the
   project name `opentcad-hub`, owner `abhineet-agarwal`, repository `opentcad`, workflow
   `release.yml`, environment `pypi`.
2. On GitHub, open *Settings → Environments*, create `pypi`, and add yourself as a
   required reviewer. Each release then waits for your approval.

To release, set the version, date the changelog, and check the README: it becomes the
PyPI page and can't be changed for that version. Commit, push a tag that matches the version,
and approve the run on GitHub. A version can't be uploaded twice.

```bash
git tag v0.1.0 && git push origin v0.1.0
```

If it fails, use the manual steps.

## Steps by hand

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
