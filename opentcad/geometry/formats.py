"""
opentcad/geometry/formats.py — Central MeshField data format.
Units: spatial=um, concentration=cm^-3, temperature=K, energy=eV
"""
from __future__ import annotations
import json
from dataclasses import dataclass, field
from enum import EnumMeta, IntEnum
from pathlib import Path
from typing import Optional
import numpy as np
import pyvista as pv


class _MaterialMeta(EnumMeta):
    """Lets ``Material["HfO2"]`` find materials defined by files too."""
    def __getitem__(cls, name):
        try:
            return super().__getitem__(name)
        except KeyError:
            from opentcad.materials.registry import data_materials
            entry = data_materials().get(name)
            if entry is None:
                raise
            return cls._from_entry(entry)


class Material(IntEnum, metaclass=_MaterialMeta):
    """What a region is made of. The integer value is what a MeshField stores
    as ``material_id``.

    The members listed here are the ones the code names. Every other
    ``<Symbol>.yaml`` in a materials data folder is a material too: get it
    with ``Material["HfO2"]``, or ``find_material`` to ignore case. Iterating
    over ``Material`` gives only the listed members; ``all_materials()`` gives
    both. The device solver needs a parameter file for any material it meets."""
    VACUUM=0; SI=1; SIO2=2; SI3N4=3; POLY_SI=4; AL=5
    PHOTORESIST=6; SIGE=7; GAN=8; SIC=9; SUBSTRATE=10

    @classmethod
    def _missing_(cls, value):
        """A number that isn't a listed member: a material from a file."""
        from opentcad.materials.registry import data_material_id, data_materials
        if value in _data_members:
            return _data_members[value]
        if isinstance(value, (int, np.integer)):
            for entry in data_materials().values():
                if data_material_id(entry.symbol) == value:
                    return cls._from_entry(entry)
        return None

    @classmethod
    def _from_entry(cls, entry):
        """The one member for ``entry``'s symbol, brought up to date with it."""
        from opentcad.materials.registry import data_material_id
        number = data_material_id(entry.symbol)
        member = _data_members.get(number)
        if member is None:
            member = int.__new__(cls, number)
            member._name_ = entry.symbol
            member._value_ = number
            _data_members[number] = member
        member._entry = entry
        return member

    @property
    def is_builtin(self) -> bool:
        """True for the members the code names, False for one from a file."""
        return self._value_ in _BUILTIN_IDS

    @property
    def symbol(self) -> str:
        """The name used in simulation files, and of the parameter file."""
        return MATERIAL_SYMBOLS[self] if self.is_builtin else self._name_

    @property
    def display_name(self) -> str:
        """The name shown to people, and the solver's key for parameters."""
        return MATERIAL_NAMES.get(self, self._name_) if self.is_builtin else self._entry.display_name

    @property
    def is_semiconductor(self) -> bool:
        """Whether carriers are solved in it (a file without ``is_insulator: true``)."""
        return self in _SEMICONDUCTORS if self.is_builtin else not self._entry.is_insulator

    @property
    def is_insulator(self) -> bool:
        """Whether it is a dielectric (a file with ``is_insulator: true``)."""
        return self in _INSULATORS if self.is_builtin else self._entry.is_insulator


#: Members made from files (``Material._from_entry``), by number.
_data_members: dict[int, Material] = {}
_BUILTIN_IDS = frozenset(int(m) for m in Material)
_SEMICONDUCTORS = frozenset({Material.SI, Material.POLY_SI, Material.SIGE, Material.GAN,
                             Material.SIC, Material.SUBSTRATE})
_INSULATORS = frozenset({Material.SIO2, Material.SI3N4, Material.PHOTORESIST, Material.VACUUM})

#: Display names of the members the code names; ``Material.display_name``
#: covers every material.
MATERIAL_NAMES = {
    Material.SI:"Silicon", Material.SIO2:"SiO2", Material.SI3N4:"Si3N4",
    Material.POLY_SI:"PolySi", Material.AL:"Aluminum",
    Material.PHOTORESIST:"Photoresist", Material.SIGE:"SiGe",
    Material.GAN:"GaN", Material.SIC:"SiC", Material.SUBSTRATE:"Substrate",
}

#: Names in simulation files of the members the code names;
#: ``Material.symbol`` covers every material.
MATERIAL_SYMBOLS = {
    Material.VACUUM: "Vacuum", Material.SI: "Si", Material.SIO2: "SiO2",
    Material.SI3N4: "Si3N4", Material.POLY_SI: "PolySi", Material.AL: "Al",
    Material.PHOTORESIST: "Photoresist", Material.SIGE: "SiGe",
    Material.GAN: "GaN", Material.SIC: "SiC", Material.SUBSTRATE: "Substrate",
}


def builtin_aliases() -> dict[str, Material]:
    """Every accepted name of the members the code names, normalized."""
    from opentcad.materials.registry import normalize_name
    return {normalize_name(alias): m for m in Material
            for alias in (MATERIAL_SYMBOLS[m], m.name, MATERIAL_NAMES.get(m, m.name))}


def all_materials() -> list[Material]:
    """Every material there is: the ones the code names, then the ones that
    files define, by symbol."""
    from opentcad.materials.registry import data_materials
    return list(Material) + [Material._from_entry(e) for e in data_materials().values()]


def find_material(name: str) -> Material:
    """The material called ``name``: its symbol or display name, ignoring
    case, spaces, "_" and "-". Raises ValueError listing the materials there are."""
    from opentcad.materials.registry import (data_materials, material_file_problems,
                                             normalize_name)
    wanted = normalize_name(name)
    aliases = builtin_aliases()
    if wanted in aliases:
        return aliases[wanted]
    entries = data_materials()
    for entry in entries.values():
        if wanted in (normalize_name(entry.symbol), normalize_name(entry.display_name)):
            return Material._from_entry(entry)
    message = (f"unknown material {name!r}; use one of "
               f"{list(MATERIAL_SYMBOLS.values()) + list(entries)}")
    for path, problem in material_file_problems().items():
        if normalize_name(Path(path).stem) == wanted:
            message += f". The file {path} {problem}"
    raise ValueError(message)


@dataclass
class ContactTag:
    """A named electrical contact on a MeshField.

    ``boundary_nodes`` are the mesh node indices the contact covers.
    ``contact_type`` is ``"ohmic"`` or ``"schottky"`` (which needs
    ``work_function_eV``); a contact on an insulator acts as a metal gate,
    and ``flat_band_shift_V`` then offsets its potential (see below)."""
    name: str
    boundary_nodes: np.ndarray
    contact_type: str = "ohmic"
    work_function_eV: Optional[float] = None
    #: Metal-on-insulator flat-band shift [V] — used to encode fixed oxide
    #: charge Qf, midgap Dit-driven Vfb offset, and metal-semi work-function
    #: differences on a gate contact in one compact-model number:
    #:     Vfb_eff = -Qf/Cox - q*Dit*(Emidgap-Ef_ref)/Cox + phi_MS.
    #: When set, the metal-on-insulator BC is Potential = bias - flat_band_shift_V.
    flat_band_shift_V: float = 0.0

#: Newest version of the MeshField .json sidecar written by ``MeshField.save``.
#: 1 adds every ContactTag field (flat_band_shift_V was dropped before).
#: 2 adds ``materials``, naming the mesh's materials that files define. A mesh
#: without any is still written as 1, which older versions read.
MESHFIELD_FORMAT = 2


def _contact_to_json(c: "ContactTag") -> dict:
    from dataclasses import fields as _fields
    out = {}
    for f in _fields(c):
        v = getattr(c, f.name)
        out[f.name] = np.asarray(v).tolist() if f.name == "boundary_nodes" else v
    return out


def _contact_from_json(d: dict) -> "ContactTag":
    from dataclasses import fields as _fields
    known = {f.name for f in _fields(ContactTag)}
    unknown = set(d) - known
    if unknown:
        raise ValueError(f"contact {d.get('name')!r} has unknown fields {sorted(unknown)}")
    kw = {k: v for k, v in d.items() if k != "boundary_nodes"}
    return ContactTag(boundary_nodes=np.array(d["boundary_nodes"], dtype=int), **kw)


def _restore_materials(grid, saved: dict) -> None:
    """Make the materials a saved mesh names known here. The file, if there
    is one, wins over what the mesh says about the material."""
    from opentcad.materials.registry import MaterialEntry, data_materials
    if not saved:
        return
    entries = data_materials()
    ids = np.array(grid.cell_data["material_id"])
    out = ids.copy()
    for symbol, d in saved.items():
        entry = entries.get(symbol) or MaterialEntry(symbol, d["display_name"], d["is_insulator"])
        out[ids == d["id"]] = int(Material._from_entry(entry))
    grid.cell_data["material_id"] = out


@dataclass
class ProcessStep:
    """One entry of a MeshField's process history: what was done
    (``step_type``, e.g. ``"implant"``), to which dopant ``species`` if
    any, and the step's ``parameters``."""
    step_type: str
    species: Optional[str] = None
    parameters: dict = field(default_factory=dict)

#: point_data key prefix for per-species dopant concentrations [cm^-3].
SPECIES_PREFIX = "C_"


@dataclass
class MeshField:
    """Central interchange object. Wraps pyvista UnstructuredGrid + semiconductor fields.

    grid cell_data must have 'material_id' (int32, ``Material`` values).
    grid point_data may have 'Nd', 'Na' (float64, cm^-3).
    grid point_data may also have per-species dopant fields 'C_<species>'
    (float64, cm^-3, e.g. 'C_boron'). Nd / Na stay the totals the device
    solver reads; process steps that track a species keep
    Nd = untracked + sum(donor species) and likewise for Na. Doping set
    directly through Nd / Na (e.g. by the Structure DSL) is "untracked".
    """
    grid: pv.UnstructuredGrid
    contacts: list[ContactTag] = field(default_factory=list)
    process_history: list[ProcessStep] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        if "material_id" not in self.grid.cell_data:
            raise ValueError("MeshField grid must have 'material_id' cell data.")

    @property
    def n_points(self):
        """Number of mesh nodes."""
        return self.grid.n_points

    @property
    def n_cells(self):
        """Number of mesh cells (triangles)."""
        return self.grid.n_cells

    @property
    def points(self):
        """Node coordinates [um], shape (n_points, 3); z is 0."""
        return self.grid.points

    @property
    def bounds(self):
        """(x_min, x_max, y_min, y_max, z_min, z_max) [um]."""
        return self.grid.bounds

    @property
    def material_ids(self):
        """``Material`` value of each cell, shape (n_cells,)."""
        return self.grid.cell_data["material_id"]

    @property
    def materials(self) -> list[Material]:
        """The materials in the mesh, by number. Raises ValueError for a number
        that no listed member or material file has."""
        return [Material(int(i)) for i in np.unique(self.material_ids)]

    def get_cells_for_material(self, material: Material) -> np.ndarray:
        """Indices of the cells made of ``material``."""
        return np.where(self.material_ids == int(material))[0]

    @property
    def has_doping(self):
        """True if both ``Nd`` and ``Na`` fields are present."""
        return "Nd" in self.grid.point_data and "Na" in self.grid.point_data

    @property
    def Nd(self) -> np.ndarray:
        """Donor concentration [cm^-3], shape (n_points,)."""
        return self.grid.point_data.get("Nd", np.zeros(self.n_points))

    @Nd.setter
    def Nd(self, values: np.ndarray):
        assert values.shape == (self.n_points,), f"Shape mismatch: {values.shape} vs ({self.n_points},)"
        assert np.all(values >= 0), "Donor concentration must be non-negative"
        self.grid.point_data["Nd"] = values.astype(np.float64)

    @property
    def Na(self) -> np.ndarray:
        """Acceptor concentration [cm^-3], shape (n_points,)."""
        return self.grid.point_data.get("Na", np.zeros(self.n_points))

    @Na.setter
    def Na(self, values: np.ndarray):
        assert values.shape == (self.n_points,), f"Shape mismatch: {values.shape} vs ({self.n_points},)"
        assert np.all(values >= 0), "Acceptor concentration must be non-negative"
        self.grid.point_data["Na"] = values.astype(np.float64)

    @property
    def net_doping(self):
        """Nd − Na [cm^-3] at each node: positive where n-type."""
        return self.Nd - self.Na

    def species_names(self) -> list[str]:
        """Dopant species with a tracked 'C_<species>' field, sorted."""
        n = len(SPECIES_PREFIX)
        return sorted(k[n:] for k in self.grid.point_data.keys()
                      if k.startswith(SPECIES_PREFIX))

    def get_species(self, name: str) -> np.ndarray:
        """Concentration of one tracked species [cm^-3]; zeros if untracked."""
        return self.grid.point_data.get(SPECIES_PREFIX + name, np.zeros(self.n_points))

    def set_species(self, name: str, values: np.ndarray):
        """Write one species field. Does NOT touch Nd / Na — callers own that sum."""
        values = np.asarray(values)
        assert values.shape == (self.n_points,), f"Shape mismatch: {values.shape} vs ({self.n_points},)"
        assert np.all(values >= 0), f"Concentration of {name} must be non-negative"
        self.grid.point_data[SPECIES_PREFIX + name] = values.astype(np.float64)

    def get_contact(self, name: str) -> ContactTag:
        """The contact called ``name``. Raises KeyError, listing the
        contacts that exist, if there is none."""
        for c in self.contacts:
            if c.name == name: return c
        raise KeyError(f"Contact '{name}' not found. Available: {[c.name for c in self.contacts]}")

    def add_contact(self, contact: ContactTag):
        """Add ``contact``, replacing any existing contact of the same name."""
        self.contacts = [c for c in self.contacts if c.name != contact.name]
        self.contacts.append(contact)

    def save(self, path: str | Path):
        """Write the mesh to ``<path>.vtu`` and everything else (contacts,
        process history, metadata, ``meshfield_format``) to ``<path>.json``.
        Parent folders are created. ``load`` reads both back unchanged."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.grid.save(str(path.with_suffix(".vtu")))
        # Every ContactTag field is written, so a field added later can't be
        # dropped silently (flat_band_shift_V once was).
        from_files = [_data_members[i] for i in np.unique(self.material_ids).tolist()
                      if i in _data_members]
        meta = {
            "meshfield_format": 2 if from_files else 1,
            "contacts": [_contact_to_json(c) for c in self.contacts],
            "process_history": [{"step_type": s.step_type, "species": s.species,
                                  "parameters": s.parameters} for s in self.process_history],
            "metadata": self.metadata,
        }
        if from_files:
            meta["materials"] = {m.symbol: {"id": int(m), "display_name": m.display_name,
                                            "is_insulator": m.is_insulator} for m in from_files}
        path.with_suffix(".json").write_text(json.dumps(meta, indent=2))

    @classmethod
    def load(cls, path: str | Path) -> "MeshField":
        """Read a MeshField written by ``save`` (the ``.vtu`` and ``.json``
        pair). Files from before ``meshfield_format`` existed still load;
        a newer format than this version understands raises ValueError.

        A mesh made with a material from a file loads without that file, and can be
        plotted; simulating on it again needs the file."""
        path = Path(path)
        grid = pv.read(str(path.with_suffix(".vtu")))
        meta = json.loads(path.with_suffix(".json").read_text())
        version = meta.get("meshfield_format", 0)       # 0: files written before versioning
        if version > MESHFIELD_FORMAT:
            raise ValueError(f"{path.with_suffix('.json')} uses MeshField format {version}; "
                             f"this OpenTCAD reads up to {MESHFIELD_FORMAT}")
        _restore_materials(grid, meta.get("materials", {}))
        contacts = [_contact_from_json(c) for c in meta["contacts"]]
        history = [ProcessStep(step_type=s["step_type"], species=s.get("species"),
                               parameters=s.get("parameters", {})) for s in meta["process_history"]]
        return cls(grid=grid, contacts=contacts, process_history=history,
                   metadata=meta.get("metadata", {}))

    def summary(self) -> str:
        """A short text description: size, bounds, cells per material,
        peak Nd / Na (and per tracked species) and contact names."""
        lines = [f"MeshField: {self.n_points} points, {self.n_cells} cells",
                 f"  Bounds [um]: x=[{self.bounds[0]:.3f},{self.bounds[1]:.3f}] "
                 f"y=[{self.bounds[2]:.3f},{self.bounds[3]:.3f}]"]
        mat_counts = {}
        for mid in self.material_ids:
            mat_counts[mid] = mat_counts.get(mid, 0) + 1
        lines.append("  Materials:")
        for mid, count in sorted(mat_counts.items()):
            try: name = Material(mid).display_name
            except ValueError: name = f"UNKNOWN({mid})"
            lines.append(f"    {name}: {count} cells")
        if self.has_doping:
            lines.append(f"  Doping: Nd_max={self.Nd.max():.2e}, Na_max={self.Na.max():.2e} [cm^-3]")
        for s in self.species_names():
            lines.append(f"    {s}: max={self.get_species(s).max():.2e} [cm^-3]")
        if self.contacts:
            lines.append(f"  Contacts: {[c.name for c in self.contacts]}")
        return "\n".join(lines)

    def __repr__(self):
        return f"MeshField(n_points={self.n_points}, n_cells={self.n_cells}, contacts={[c.name for c in self.contacts]})"
