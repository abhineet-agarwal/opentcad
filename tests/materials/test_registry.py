"""
Materials defined by files: a <Symbol>.yaml in a data folder is a material a
region can be made of, with no change to the code. The materials here are made
up ("Testium", "TestOx"), with values chosen so the answers are known.
"""
import copy
import json
import pickle
import subprocess
import sys
import warnings

import numpy as np
import pytest
import yaml

from opentcad import plugins
from opentcad.geometry import formats
from opentcad.geometry.formats import (Material, MeshField, all_materials, find_material)
from opentcad.geometry.structure import Structure
from opentcad.io.deck import DeckError, load_deck, run_deck
from opentcad.materials import registry
from opentcad.materials.database import PARAMS_DIR, load_material

BUILT_IN = ["VACUUM", "SI", "SIO2", "SI3N4", "POLY_SI", "AL", "PHOTORESIST", "SIGE", "GAN",
            "SIC", "SUBSTRATE"]


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr(plugins, "_iter_entry_points", lambda: [])
    monkeypatch.setattr(registry, "_warned", set())
    plugins._reset_for_tests()
    formats._data_members.clear()
    yield
    plugins._reset_for_tests()
    formats._data_members.clear()


def _write(folder, symbol, text):
    (folder / f"{symbol}.yaml").write_text(text)


@pytest.fixture
def folder(tmp_path):
    """TestOx: an insulator with twice SiO2's permittivity. Testium: silicon
    under another name."""
    d = tmp_path / "library"
    d.mkdir()
    _write(d, "TestOx", "material: Test oxide\nsymbol: TestOx\nis_insulator: true\n"
                        "permittivity_relative: 7.8\n")
    raw = yaml.safe_load((PARAMS_DIR / "Si.yaml").read_text())
    raw.update(material="Testium", symbol="Tt")
    _write(d, "Tt", yaml.safe_dump(raw))
    plugins.register_data_dir("materials", d)
    return d


# ---- the code's own materials don't change ------------------------------------
def test_built_in_numbers_and_names_are_fixed():
    # Saved meshes hold these numbers.
    assert [m.name for m in Material] == BUILT_IN
    assert [int(m) for m in Material] == list(range(11))
    assert Material(2) is Material.SIO2 and Material["SIO2"] is Material.SIO2
    assert Material.SI.symbol == "Si" and Material.SI.display_name == "Silicon"
    assert Material.SI.is_semiconductor and not Material.SI.is_insulator
    assert Material.SIO2.is_insulator and not Material.SIO2.is_semiconductor
    assert not (Material.AL.is_insulator or Material.AL.is_semiconductor)


def test_unknown_materials_are_still_errors():
    with pytest.raises(KeyError):
        Material["Unobtainium"]
    with pytest.raises(ValueError):
        Material(999)
    with pytest.raises(ValueError, match="unknown material 'Unobtainium'.*'Si'"):
        find_material("Unobtainium")


# ---- finding them ----------------------------------------------------------------
def test_a_file_is_a_material(folder):
    m = Material["TestOx"]
    assert isinstance(m, Material) and m is Material(int(m)) is find_material("test oxide")
    assert (m.name, m.symbol, m.display_name) == ("TestOx", "TestOx", "Test oxide")
    assert m.is_insulator and not m.is_semiconductor and not m.is_builtin
    assert Material["Tt"].is_semiconductor
    assert [x.symbol for x in all_materials()[11:]] == ["TestOx", "Tt"]
    assert len({m, Material["TestOx"], Material.SI}) == 2
    assert copy.deepcopy(m) is m and pickle.loads(pickle.dumps(m)) is m


def test_a_file_added_or_changed_later_is_noticed(folder):
    _write(folder, "Later", "is_insulator: true\npermittivity_relative: 5\n")
    m = Material["Later"]
    assert m.is_insulator and m.display_name == "Later"
    _write(folder, "Later", "is_insulator: true\nmaterial: Renamed\npermittivity_relative: 5\n")
    assert Material["Later"].display_name == "Renamed" == m.display_name


def test_a_number_depends_only_on_the_symbol(folder):
    here = int(Material["TestOx"])
    code = "from opentcad.materials.registry import data_material_id as f; print(f('TestOx'))"
    there = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert here == int(there.stdout) and here >= registry.FIRST_DATA_ID
    assert np.int32(here) == here


@pytest.mark.parametrize("name, text, problem", [
    ("Silicon", "permittivity_relative: 1", "already used by the built-in material 'Si'"),
    ("Thermal", "material: SiO2\npermittivity_relative: 1", "already used by the built-in"),
    ("Test-Ox", "permittivity_relative: 1", "already used by 'Test"),
    ("Odd", "symbol: Even\npermittivity_relative: 1", "make them the same"),
    ("Yes", "is_insulator: 'yes'\npermittivity_relative: 1", "write true or false"),
    ("2D", "permittivity_relative: 1", "starts with a letter"),
    ("Broken", "a: [1", "can't be read"),
    ("Text", "just words", "isn't a material file"),
])
def test_a_bad_file_is_ignored_with_the_reason(folder, name, text, problem):
    _write(folder, name, text)
    with pytest.warns(UserWarning, match=problem):
        symbols = [m.symbol for m in all_materials()]
    assert len(symbols) == 13                       # the others still work
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        all_materials()                             # said once
    (path, why), = registry.material_file_problems().items()
    assert problem in why
    if name not in ("Silicon", "Test-Ox"):          # those two names belong to others
        with pytest.raises(ValueError, match="unknown material"):
            find_material(name)


# ---- simulating with them ---------------------------------------------------------
def _mos(oxide, t_ox_um):
    return {"version": 1, "name": "cap",
            "structure": {"width_um": 0.5,
                          "layers": [{"name": "body", "thickness_um": 0.5, "material": "Si",
                                      "doping_Na": 1e17},
                                     {"name": "ox", "thickness_um": t_ox_um, "material": oxide}],
                          "contacts": [{"name": "body", "x_um": [0, 0.5], "layer": "body",
                                        "surface": "bottom"},
                                       {"name": "gate", "x_um": [0, 0.5], "layer": "ox",
                                        "surface": "top"}]},
            "mesh": {"size_um": 0.05}, "device": {},
            "analyses": [{"name": "cv", "type": "cv", "terminal": "gate", "reference": "body",
                          "v_start": -2.0, "v_end": 1.0, "v_step": 0.5}]}


def test_a_capacitor_with_a_dielectric_from_a_file(folder):
    # Twice the permittivity at twice the thickness: the same capacitor.
    v, c = run_deck(load_deck(_mos("testox", 0.010))).analyses["cv"]
    v0, c0 = run_deck(load_deck(_mos("SiO2", 0.005))).analyses["cv"]
    np.testing.assert_allclose(c, c0, rtol=2e-3)
    assert np.ptp(c0) > 0.2 * np.max(np.abs(c0))    # it does vary with bias


def _diode(p="Tt", n="Tt", **top):
    return {"version": 1, "name": "d",
            "structure": {"width_um": 0.5,
                          "layers": [{"name": "p", "thickness_um": 0.5, "material": p,
                                      "doping_Na": 1e17},
                                     {"name": "n", "thickness_um": 0.5, "material": n,
                                      "doping_Nd": 1e17}],
                          "contacts": [{"name": "a", "x_um": [0, 0.5], "layer": "p",
                                        "surface": "bottom"},
                                       {"name": "c", "x_um": [0, 0.5], "layer": "n",
                                        "surface": "top"}]},
            "mesh": {"size_um": 0.1}, "device": {},
            "analyses": [{"name": "iv", "type": "iv", "anode_contact": "a", "cathode_contact": "c",
                          "v_start": 0, "v_end": 0.6, "v_step": 0.2}], **top}


def test_a_diode_in_a_semiconductor_from_a_file(folder):
    result = run_deck(load_deck(_diode()))
    _, i = result.analyses["iv"]
    _, i0 = run_deck(load_deck(_diode("Si", "Si"))).analyses["iv"]
    np.testing.assert_allclose(i, i0, rtol=1e-6)
    assert i0[-1] != 0
    assert any("Testium" in str(g) for g in json.dumps(result.provenance, default=str).split('"'))


def test_topography_and_doping_steps_know_them(folder):
    pytest.importorskip("viennals")
    from opentcad.process import run_recipe
    from opentcad.process.topography import Recipe
    s = (Structure(width_um=0.5, name="s")
         .add_substrate("body", 0.3, Material.SI, doping_Na=1e16)
         .add_contact("top", 0.0, 0.5, "body", surface="top"))
    with pytest.warns(UserWarning, match="Test oxide.*insulator"):   # now a gate
        mf = run_recipe(s, Recipe().deposit(Material["TestOx"], 0.03), mesh_size_um=0.05,
                        grid_delta_um=0.01).meshfield
    assert mf.materials == [Material.SI, Material["TestOx"]]
    from opentcad.process.doping import apply_implant
    with pytest.warns(UserWarning, match="Test oxide is crossed with silicon's stopping"):
        apply_implant(mf, "B", 30, 1e13)


# ---- what the physics can't do is refused ---------------------------------------
def test_two_semiconductors_in_contact_are_refused(folder):
    with pytest.raises(DeckError, match="Tt on Si.*no model of a junction"):
        load_deck(_diode("Si", "Tt"))
    from opentcad.device.solver import DeviceSolver
    mf = (Structure(width_um=0.5, name="h")
          .add_substrate("p", 0.5, Material.SI, doping_Na=1e17)
          .add_layer("n", 0.5, Material["Tt"], doping_Nd=1e17)
          .add_contact("a", 0.0, 0.5, "p", surface="bottom")
          .add_contact("c", 0.0, 0.5, "n", surface="top")).to_meshfield(mesh_size_um=0.1)
    with pytest.raises(NotImplementedError, match="Silicon touches Testium"):
        DeviceSolver(mf, {"Silicon": load_material("Si"),
                          "Testium": load_material("Tt")}).solve_equilibrium()


def test_implanting_another_semiconductor_is_refused(folder):
    from opentcad.process.doping import apply_implant
    mf = (Structure(width_um=0.5, name="g").add_substrate("b", 0.5, Material["Tt"], doping_Na=1e15)
          ).to_meshfield(mesh_size_um=0.1)
    with pytest.raises(ValueError, match="Testium.*silicon only"):
        apply_implant(mf, "B", 30, 1e13)
    assert mf.species_names() == []


def test_check_reports_a_file_with_a_missing_value(folder):
    raw = yaml.safe_load((folder / "Tt.yaml").read_text())
    del raw["ni_cm3_300K"], raw["cite"]
    _write(folder, "Tt", yaml.safe_dump(raw))
    with pytest.raises(DeckError, match="missing required field.*ni_cm3_300K"):
        load_deck(_diode())


# ---- saved meshes --------------------------------------------------------------------
def _mesh(oxide):
    return (Structure(width_um=0.5, name="m").add_substrate("b", 0.2, Material.SI, doping_Na=1e16)
            .add_layer("ox", 0.1, oxide)).to_meshfield(mesh_size_um=0.1)


def test_a_mesh_of_built_in_materials_is_saved_as_before(tmp_path):
    _mesh(Material.SIO2).save(tmp_path / "m")
    meta = json.loads((tmp_path / "m.json").read_text())
    assert meta["meshfield_format"] == 1 and "materials" not in meta


def test_a_mesh_loads_without_the_material_file(folder, tmp_path):
    mf = _mesh(Material["TestOx"])
    mf.save(tmp_path / "m")
    assert json.loads((tmp_path / "m.json").read_text())["meshfield_format"] == 2
    plugins._reset_for_tests()                       # a session without the folder
    formats._data_members.clear()
    with pytest.raises(ValueError):
        Material(int(mf.material_ids.max()))
    back = MeshField.load(tmp_path / "m")
    np.testing.assert_array_equal(back.material_ids, mf.material_ids)
    ox = back.materials[1]
    assert ox.display_name == "Test oxide" and ox.is_insulator and "Test oxide" in back.summary()
    with pytest.raises(ValueError, match="unknown material"):
        find_material("TestOx")                      # known to the mesh, not to new files


def test_a_saved_mesh_with_other_numbers_is_renumbered(folder, tmp_path):
    mf = _mesh(Material["TestOx"])
    mf.save(tmp_path / "m")
    here = int(Material["TestOx"])
    import pyvista as pv
    grid = pv.read(str(tmp_path / "m.vtu"))
    ids = np.array(grid.cell_data["material_id"])
    grid.cell_data["material_id"] = np.where(ids == here, 4242, ids).astype(np.int32)
    grid.save(str(tmp_path / "m.vtu"))
    meta = json.loads((tmp_path / "m.json").read_text())
    meta["materials"]["TestOx"]["id"] = 4242
    (tmp_path / "m.json").write_text(json.dumps(meta))
    np.testing.assert_array_equal(MeshField.load(tmp_path / "m").material_ids, mf.material_ids)


# ---- what an LLM sees -------------------------------------------------------------------
def test_agents_and_the_schema_see_them(folder):
    from opentcad.agent import capabilities
    from opentcad.io.schema import deck_json_schema, reference_sheet
    _write(folder, "Odd", "symbol: Even\npermittivity_relative: 1")
    with pytest.warns(UserWarning, match="make them the same"):
        found = capabilities()["materials"]
    assert "TestOx" in found["all"] and "TestOx" in found["device_layers"]
    assert found["from_files"]["TestOx"]["is_insulator"] is True
    assert found["from_files"]["Tt"]["name"] == "Testium"
    (path, why), = found["unusable_files"].items()
    assert path.endswith("Odd.yaml") and "make them the same" in why
    assert '"TestOx"' in json.dumps(deck_json_schema()) and "TestOx" in reference_sheet()


def test_figures_show_them(folder):
    pytest.importorskip("plotly")
    from opentcad.viz import fields, interactive
    mf = _mesh(Material["TestOx"])
    interactive.doping_map(mf, nx=60)
    net = fields.sample_on_grid(mf, fields.net_doping(mf), nx=20, materials="semiconductors")
    assert np.isnan(net.z[-1]).all() and np.isfinite(net.z[0]).all()
