"""
opentcad.materials.registry — the materials that data files define.

Every ``<Symbol>.yaml`` at the top level of a materials data folder (the
built-in one, and those added with ``opentcad.plugins.register_data_dir``)
is a material a region can be made of. The materials the code itself names
(``Material.SI`` … ``Material.SUBSTRATE``) are always available, with or
without a file.

The folders are read again on each lookup, so a file added during a session
is found straight away. A file that can't be used — not readable, a name that
clashes with another material, a symbol that differs from the file's name — is
left out, with a warning, and ``material_file_problems`` says why.
"""
from __future__ import annotations

import re
import warnings
import zlib
from dataclasses import dataclass
from pathlib import Path

import yaml

#: What a symbol (and so the file's name) may look like: "HfO2",
#: "In0.53Ga0.47As", "Al2O3_ALD".
SYMBOL_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_.\-]*")

#: Numbers below this are kept for the materials the code names.
FIRST_DATA_ID = 1000
_MAX_INT32 = 2**31 - 1


@dataclass(frozen=True)
class MaterialEntry:
    """One material defined by a file: its ``symbol`` (the file's name), the
    ``display_name`` (the file's ``material``), whether it ``is_insulator``,
    and the file's ``path`` (empty when it is known only from a saved mesh)."""
    symbol: str
    display_name: str
    is_insulator: bool
    path: str = ""


def normalize_name(name: str) -> str:
    """The form names are compared in: no case, spaces, "_" or "-"."""
    return re.sub(r"[\s_\-]", "", str(name)).lower()


def data_material_id(symbol: str) -> int:
    """The number a mesh stores for a material defined by a file. It depends
    only on the symbol, so it is the same in every session and process,
    whatever other files there are."""
    span = _MAX_INT32 - FIRST_DATA_ID
    return FIRST_DATA_ID + zlib.crc32(symbol.encode()) % span


_head_cache: dict[tuple, tuple] = {}     # (path, mtime, size) -> (entry, problem)
_warned: set[tuple[str, str]] = set()


def _read_head(path: Path) -> tuple[MaterialEntry | None, str]:
    """``(entry, "")`` or ``(None, what is wrong with the file)``."""
    try:
        raw = yaml.safe_load(path.read_text())
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return None, f"can't be read: {exc}"
    if not isinstance(raw, dict):
        return None, "isn't a material file (expected 'name: value' entries)"
    symbol = path.stem
    if not SYMBOL_PATTERN.fullmatch(symbol):
        return None, (f"has the name {symbol!r}: a material's symbol starts with a letter and "
                      "has only letters, digits, '.', '_' and '-'")
    given = raw.get("symbol", symbol)
    if given != symbol:
        return None, (f"gives the symbol {given!r}, but the file's name says {symbol!r}; "
                      "make them the same")
    insulator = raw.get("is_insulator", False)
    if not isinstance(insulator, bool):
        return None, f"has is_insulator: {insulator!r}; write true or false"
    display = str(raw.get("material") or symbol)
    return MaterialEntry(symbol, display, insulator, str(path)), ""


def _head(path: Path) -> tuple[MaterialEntry | None, str]:
    try:
        st = path.stat()
        key = (str(path), st.st_mtime_ns, st.st_size)
    except OSError as exc:
        return None, f"can't be read: {exc}"
    if key not in _head_cache:
        _head_cache[key] = _read_head(path)
    return _head_cache[key]


def _scan() -> tuple[dict[str, MaterialEntry], dict[str, str]]:
    from opentcad.geometry.formats import MATERIAL_SYMBOLS, builtin_aliases
    from opentcad.plugins import data_dirs

    built_in = set(MATERIAL_SYMBOLS.values())
    owner = {alias: f"the built-in material {MATERIAL_SYMBOLS[m]!r}"
             for alias, m in builtin_aliases().items()}
    ids = {}
    entries: dict[str, MaterialEntry] = {}
    problems: dict[str, str] = {}
    for folder in data_dirs("materials"):
        for path in sorted(folder.glob("*.yaml")):
            if path.stem in built_in:
                continue        # parameters for a material the code names
            entry, problem = _head(path)
            if entry is None:
                problems[str(path)] = problem
                continue
            names = {normalize_name(entry.symbol), normalize_name(entry.display_name)}
            clash = next((n for n in sorted(names) if n in owner), None)
            number = data_material_id(entry.symbol)
            if clash is not None:
                problems[str(path)] = (
                    f"is called {entry.symbol!r} ({entry.display_name!r}), a name already used "
                    f"by {owner[clash]}; rename the file, and its `symbol` and `material`")
            elif number in ids:
                problems[str(path)] = (f"gets the same number in meshes as {ids[number]!r}; "
                                       "change the symbol slightly")
            else:
                entries[entry.symbol] = entry
                ids[number] = entry.symbol
                owner.update({n: f"{entry.symbol!r} in {path}" for n in names})
    return entries, problems


def data_materials() -> dict[str, MaterialEntry]:
    """The materials that files define, by symbol, other than the ones the
    code names. A file that can't be used is left out with a warning, given
    once (see ``material_file_problems``)."""
    entries, problems = _scan()
    for path, problem in problems.items():
        if (path, problem) not in _warned:
            _warned.add((path, problem))
            warnings.warn(f"material file {path} {problem}. It is ignored.",
                          UserWarning, stacklevel=2)
    return dict(sorted(entries.items()))


def material_file_problems() -> dict[str, str]:
    """``{path: what is wrong}`` for each material file that can't be used
    as a region's material."""
    return _scan()[1]
