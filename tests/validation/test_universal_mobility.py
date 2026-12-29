"""Surface mobility against the measured universal curve (validation/mobility)."""
import numpy as np
import pytest

from validation.mobility import universal as u


def test_reference_curve_values():
    assert u.universal_electron(0.0) == pytest.approx(540)
    assert u.universal_electron(0.9e6) == pytest.approx(270)      # half, by construction
    assert np.all(np.diff(u.universal_electron(np.linspace(1e5, 1.5e6, 20))) < 0)


def _errors(mesh_um, vgate=u.VGATE):
    from opentcad.device.models import Klaassen, Lombardi
    from opentcad.materials.database import load_material
    rows = u.compare(load_material("Si"), Lombardi(base=Klaassen()), mesh_um=mesh_um, vgate=vgate)
    return np.array([r["E_eff_MV_cm"] for r in rows]), np.array([r["rel_error"] for r in rows])


@pytest.mark.requires_devsim
def test_electron_mobility_matches_the_measured_curve():
    """Literature coefficients, nothing fitted, 0.25 nm mesh at the interface."""
    field, err = _errors(0.0005)
    assert field[0] < 0.25 and field[-1] > 1.0                    # the range covered
    assert np.max(np.abs(err)) < 0.08


@pytest.mark.requires_devsim
def test_a_coarse_interface_mesh_overestimates_mobility_at_high_field():
    """Why the check needs a fine mesh. If the discretisation stops doing this,
    update the mesh advice in docs/device_physics.md."""
    _, coarse = _errors(0.010, vgate=(2.8,))
    _, fine = _errors(0.001, vgate=(2.8,))
    assert coarse[0] > 0.4 > fine[0]


@pytest.mark.requires_devsim
def test_graded_rows_match_the_uniformly_fine_mesh():
    """interface_size_um on a 4 nm mesh, against 0.5 nm elements everywhere."""
    from opentcad.device.models import Klaassen, Lombardi
    from opentcad.materials.database import load_material
    kw = dict(silicon=load_material("Si"), mobility=Lombardi(base=Klaassen()), vgate=(1.2, 2.8))
    rows = u.compare(mesh_um=0.004, interface_um=0.00025, **kw)
    fine = u.compare(mesh_um=0.0005, **kw)
    for r, f in zip(rows, fine):
        assert r["rel_error"] == pytest.approx(f["rel_error"], abs=0.02)
