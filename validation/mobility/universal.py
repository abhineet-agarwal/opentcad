"""
Electron mobility under a gate, against the measured "universal" curve.

In a long transistor at a very small drain bias, the current is set by the
inversion layer's effective mobility: the mobility at each depth, weighted by
the electrons there. So one gate stack (oxide on uniformly doped p-Si) is
enough. It is solved with DeviceSolver at several gate voltages, and the
mobility is read from the solver's own edge models, weighted as the
Scharfetter-Gummel discretisation weights a lateral current.

The reference is the fit to measured NMOS transistors in C. Hu, Modern
Semiconductor Devices for Integrated Circuits (Pearson, 2010), eq. 6.3.7
(data of K. Chen et al., IEEE Electron Device Lett. 17, 202 (1996)):

    mu = 540 / (1 + (E_eff / 0.9 MV/cm)^1.85)   [cm²/Vs], room temperature

with E_eff = (Q_dep + Q_inv/2) / eps_Si. Hu writes E_eff as
(Vgs + Vt + 0.2 V)/(6 Toxe), for an n+ poly gate; here it is computed from the
charges. Near threshold in heavily doped channels, real mobility falls below
the curve (dopant scattering), so the comparison is for moderate doping.

Run: python -m validation.mobility.universal
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
RESULT_JSON = HERE / "universal.json"
Q_C, EPS0_F_CM = 1.602176634e-19, 8.8541878128e-14
TOX_UM, WIDTH_UM, DEPTH_UM = 0.005, 0.008, 0.5
VGATE = (0.8, 1.2, 1.6, 2.2, 2.8, 3.4)


def universal_electron(e_eff_V_cm):
    """Measured effective electron mobility [cm²/Vs] at ``e_eff_V_cm``."""
    return 540.0 / (1.0 + (np.asarray(e_eff_V_cm, float) / 0.9e6) ** 1.85)


def _edge(ds, dev, reg, node_model):
    ds.edge_from_node_model(device=dev, region=reg, node_model=node_model)
    return [np.array(ds.get_edge_model_values(device=dev, region=reg, name=f"{node_model}@n{k}"))
            for k in (0, 1)]


def effective_mobility(silicon, mobility, na_cm3=1e17, vgate=VGATE, mesh_um=0.002,
                       depth_um=DEPTH_UM, interface_um=None):
    """``[(E_eff [V/cm], mu_eff [cm²/Vs], N_inv [cm⁻²]), ...]``, one per gate voltage."""
    import devsim as ds
    from opentcad.device.physics import PhysicsConfig
    from opentcad.device.solver import DeviceSolver
    from opentcad.geometry.formats import Material
    from opentcad.geometry.structure import Structure
    from opentcad.materials.database import load_material

    stack = (Structure(width_um=WIDTH_UM, name="mobility_column")
             .add_substrate("si", depth_um, Material.SI, doping_Na=na_cm3)
             .add_layer("ox", TOX_UM, Material.SIO2)
             .add_contact("body", 0.0, WIDTH_UM, "si", surface="bottom")
             .add_contact("gate", 0.0, WIDTH_UM, "ox", surface="top"))
    out, at = [], 0.0
    with contextlib.redirect_stdout(io.StringIO()):
        solver = DeviceSolver(stack.to_meshfield(mesh_size_um=mesh_um,
                                                 interface_size_um=interface_um),
                              {"Silicon": silicon, "SiO2": load_material("SiO2")},
                              physics=PhysicsConfig(mobility=mobility))
        try:
            # No current flows, so Poisson's equation with n, p = n_i exp(+-psi/V_t) is
            # the whole problem. This is the first half of solve_equilibrium; the second
            # half (continuity) is ill-posed here, with no source to supply electrons.
            solver.initialize()
            dev = solver._device_name
            reg = next(r for r in solver._region_materials
                       if not solver._region_is_insulator.get(r, False))
            ds.equation(device=dev, region=reg, name="PotentialEquation",
                        variable_name="Potential", node_model="PotentialIntrinsicNodeCharge",
                        edge_model="PotentialEdgeFlux", variable_update="log_damp")
            attached = False
            for goal in vgate:
                for vg in np.linspace(at, goal, int(np.ceil((goal - at) / 0.1)) + 1)[1:]:
                    solver.set_contact_voltage("gate", float(vg))
                    ds.solve(type="dc", absolute_error=1.0, relative_error=1e-9,
                             maximum_iterations=60)
                at = goal
                for carrier in ("Electrons", "Holes"):
                    ds.set_node_values(device=dev, region=reg, name=carrier,
                                       init_from=f"Intrinsic{carrier}")
                if not attached:
                    solver._attach_mobility_models()
                    attached = True
                out.append(_read(ds, dev, reg, mobility.mu_n_expr(), na_cm3,
                                 silicon.band_structure.permittivity_relative))
        finally:
            solver.close()
    return out


def _read(ds, dev, reg, mu_name, na_cm3, eps_r):
    def node(m):
        return np.array(ds.get_node_model_values(device=dev, region=reg, name=m))

    def edge(m):
        return np.array(ds.get_edge_model_values(device=dev, region=reg, name=m))

    w_cm = WIDTH_UM * 1e-4
    vol, n, p = node("NodeVolume"), node("Electrons"), node("Holes")
    q_inv = float(np.sum(vol * n)) / w_cm                        # [cm^-2]
    q_dep = float(np.sum(vol * (na_cm3 - p))) / w_cm
    e_eff = Q_C * (q_dep + q_inv / 2) / (eps_r * EPS0_F_CM)
    x0, x1 = _edge(ds, dev, reg, "x")
    n0, n1 = _edge(ds, dev, reg, "Electrons")
    r = np.log(n1 / n0)
    small = np.abs(r) < 1e-6
    # Scharfetter-Gummel's carrier density for a small quasi-Fermi difference.
    n_sg = np.where(small, 0.5 * (n0 + n1), n0 * n1 * r / np.where(small, 1.0, n1 - n0))
    weight = edge("EdgeCouple") / edge("EdgeLength") * (x1 - x0) ** 2 * n_sg
    ds.edge_model(device=dev, region=reg, name="mobility_check", equation=mu_name)
    return e_eff, float(np.sum(weight * edge("mobility_check")) / np.sum(weight)), q_inv


def compare(silicon, mobility, **kwargs):
    """Rows of ``{E_eff_MV_cm, mu_cm2_Vs, measured_cm2_Vs, rel_error}``."""
    return [{"E_eff_MV_cm": round(e / 1e6, 3), "mu_cm2_Vs": round(mu, 1),
             "measured_cm2_Vs": round(float(universal_electron(e)), 1),
             "rel_error": round(mu / float(universal_electron(e)) - 1, 4)}
            for e, mu, _ in effective_mobility(silicon, mobility, **kwargs)]


MESHES_UM = (0.010, 0.005, 0.002, 0.001, 0.0005)


def main() -> None:
    from opentcad.device.models import Klaassen, Lombardi
    from opentcad.materials.database import load_material
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true", help=f"update {RESULT_JSON.name}")
    args = ap.parse_args()
    si, na = load_material("Si"), 1e17
    result = {"mobility": "Lombardi(base=Klaassen()), Si.yaml", "Na_cm3": na,
              "tox_um": TOX_UM, "T_K": 300, "by_interface_mesh_nm": {}}
    for mesh in MESHES_UM:                       # the mesher halves the size at interfaces
        rows = compare(si, Lombardi(base=Klaassen()), na_cm3=na, mesh_um=mesh)
        result["by_interface_mesh_nm"][f"{mesh * 500:g}"] = rows
        print(f"{mesh * 500:5.2f} nm at the interface: " + "  ".join(
            f"{r['E_eff_MV_cm']:.2f} MV/cm {r['mu_cm2_Vs']:.0f} ({100 * r['rel_error']:+.0f} %)"
            for r in rows), flush=True)
    if args.write:
        RESULT_JSON.write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
