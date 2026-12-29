"""Smoke tests for gmsh-based 2D mesh generation."""
import numpy as np
import pytest
import pyvista as pv

from opentcad.geometry.formats import Material, MeshField
from opentcad.geometry.structure import Structure


def test_single_layer_smoke():
    mf = Structure(1.0).add_substrate("body", 0.5, Material.SI).to_meshfield(0.05)
    assert isinstance(mf, MeshField)
    assert mf.n_cells > 0
    assert mf.n_points > 0
    assert np.all(mf.material_ids == int(Material.SI))
    xmin, xmax, ymin, ymax, _, _ = mf.bounds
    assert xmin == pytest.approx(0.0, abs=1e-6)
    assert xmax == pytest.approx(1.0, abs=1e-6)
    assert ymin == pytest.approx(0.0, abs=1e-6)
    assert ymax == pytest.approx(0.5, abs=1e-6)


def test_multilayer_assigns_correct_materials():
    mf = (Structure(1.0, name="stack")
          .add_substrate("body", 0.3, Material.SI, doping_Na=1e15)
          .add_layer("oxide", 0.05, Material.SIO2)
          .add_layer("poly", 0.1, Material.POLY_SI, doping_Nd=1e20)
          .to_meshfield(0.04))
    ids = set(int(m) for m in mf.material_ids)
    assert ids == {int(Material.SI), int(Material.SIO2), int(Material.POLY_SI)}
    # Triangles only
    assert all(ct == pv.CellType.TRIANGLE for ct in mf.grid.celltypes)
    # Doping propagated from layer specs
    assert mf.Na.max() == pytest.approx(1e15)
    assert mf.Nd.max() == pytest.approx(1e20)


def test_region_overrides_material():
    """add_region with a different material should change cell material_id
    inside the override rectangle (used for source/drain n+ in NMOS)."""
    mf = (Structure(2.0, name="sd_override")
          .add_substrate("body", 0.5, Material.SI, doping_Na=1e17)
          .add_layer("oxide", 0.05, Material.SIO2)
          .add_region("source", 0.0, 0.5, 0.4, 0.55, Material.SI, doping_Nd=1e20)
          .to_meshfield(0.04))

    pts   = mf.points
    cells = mf.grid.cells.reshape(-1, 4)[:, 1:]
    cx = pts[cells, 0].mean(axis=1)
    cy = pts[cells, 1].mean(axis=1)
    mids = mf.material_ids

    # Cells inside the override rectangle must all be SI (not SIO2).
    inside = (cx <= 0.5) & (cy >= 0.4) & (cy <= 0.55)
    assert inside.sum() > 0
    assert np.all(mids[inside] == int(Material.SI)), (
        "Region with Material.SI should override SiO2 cells")

    # Cells in the oxide layer outside the override stay SiO2.
    oxide_outside = (cx > 0.6) & (cy > 0.5)
    assert oxide_outside.sum() > 0
    assert np.all(mids[oxide_outside] == int(Material.SIO2))

    # Doping override is also active inside the rectangle.
    in_node = (pts[:, 0] <= 0.5) & (pts[:, 1] >= 0.4) & (pts[:, 1] <= 0.55)
    assert mf.Nd[in_node].max() == pytest.approx(1e20)


def test_interface_refinement_increases_density_near_interface():
    """Cells touching the interface should be smaller than bulk cells."""
    mf = (Structure(1.0)
          .add_substrate("body", 0.5, Material.SI)
          .add_layer("top", 0.5, Material.SIO2)
          .to_meshfield(0.1))
    pts = mf.points
    # Triangle cell size (edge-length proxy): distance from first two vertices
    # per cell. Cells near y=0.5 should on average be smaller than cells far
    # from the interface.
    cells = mf.grid.cells.reshape(-1, 4)   # [3, n0, n1, n2]
    centroids_y = pts[cells[:, 1:], 1].mean(axis=1)
    edge = np.linalg.norm(pts[cells[:, 1]] - pts[cells[:, 2]], axis=1)
    near = edge[np.abs(centroids_y - 0.5) < 0.05]
    far = edge[np.abs(centroids_y - 0.5) > 0.2]
    assert near.mean() < far.mean()


# ---- graded rows under an insulator (interface_size_um) ----------------------
def _mos(**kw):
    """A gate oxide with a silicon window through it, like a MOSFET's source."""
    return (Structure(0.3)
            .add_substrate("body", 0.2, Material.SI)
            .add_layer("ox", 0.004, Material.SIO2)
            .add_region("src", 0.0, 0.1, 0.2, 0.204, Material.SI, **kw))


def test_interface_rows_are_regular_and_graded():
    from opentcad.geometry.mesh import graded_rows_um
    mf = _mos().to_meshfield(0.01, interface_size_um=0.00025)
    rows = np.cumsum(graded_rows_um(0.00025, 0.005))
    assert rows[0] == pytest.approx(0.00025) and np.diff(rows).max() <= 0.005
    x, depth = mf.points[:, 0], 0.2 - mf.points[:, 1]
    for lo, hi in ((0.0, 0.1), (0.1, 0.3)):                 # both sides of the window's edge
        band = (x > lo) & (x < hi) & (depth > 1e-6) & (depth < rows[-1] + 1e-6)
        nearest = np.abs(depth[band][:, None] - rows).argmin(axis=1)
        assert depth[band] == pytest.approx(rows[nearest], abs=1e-6)
        assert len(set(np.bincount(nearest, minlength=len(rows)))) == 1   # full rows


def test_interface_rows_keep_the_geometry():
    plain, rows = _mos().to_meshfield(0.01), _mos().to_meshfield(0.01, interface_size_um=0.0005)
    for mf in (plain, rows):
        area = mf.grid.compute_cell_sizes(length=False, volume=False)["Area"]
        assert area[mf.material_ids == int(Material.SI)].sum() == pytest.approx(0.0604, rel=1e-6)
        assert area[mf.material_ids == int(Material.SIO2)].sum() == pytest.approx(0.0008, rel=1e-6)
    assert rows.n_cells < 2.5 * plain.n_cells


def test_interface_rows_sit_on_both_sides_of_a_buried_insulator():
    mf = (Structure(0.1).add_substrate("handle", 0.1, Material.SI)
          .add_layer("box", 0.02, Material.SIO2).add_layer("film", 0.1, Material.SI)
          .to_meshfield(0.01, interface_size_um=0.0005))
    y = mf.points[:, 1]
    assert np.any(np.isclose(y, 0.1 - 0.0005)) and np.any(np.isclose(y, 0.12 + 0.0005))


@pytest.mark.parametrize("structure, size, message", [
    (_mos(), 0.006, "at most half"),
    (Structure(0.1).add_substrate("b", 0.2, Material.SI), 0.001, "no semiconductor layer"),
    (_mos().add_region("shallow", 0.2, 0.3, 0.195, 0.2, Material.SI), 0.00025, "'shallow'"),
    (Structure(0.1).add_substrate("b", 0.01, Material.SI).add_layer("o", 0.01, Material.SIO2),
     0.00025, "'b'"),
])
def test_interface_rows_refuse_what_they_cannot_mesh(structure, size, message):
    with pytest.raises(ValueError, match=message):
        structure.to_meshfield(0.01, interface_size_um=size)
