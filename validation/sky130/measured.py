"""
Surface mobility in measured SKY130 transistors, against the model.

SkyWater's raw data has Id-Vgs curves of real nfet_01v8 devices. The longest
and widest ones (25 x 25 um, and two 7 x 8 um from different dies) have
negligible contact resistance and edge effects, so their linear current gives
the surface mobility:

    mu_eff = (L / W) Id / (Vds Q_inv),   Q_inv = C_ox (Vgs - Vt - Vds/2)
    E_eff  = (Q_dep + Q_inv / 2) / eps_si,   Q_dep = C_ox (Vt - V_FB - 2 phi_F)

Vt is the linear extrapolation at peak gm (Vgs intercept minus Vds/2). The model
column is Lombardi(base=Klaassen()) on the column of ``validation.mobility.universal``
at the channel's doping, with Si.yaml's literature coefficients and with the ones
calibrate.py fits to SkyWater's model card. Nothing is fitted to these measurements.

The extraction is approximate: C_ox comes from the model card's electrical oxide
thickness, and the channel doping from the body-effect calibration; an error in
either moves the result by a similar percentage.

    python -m validation.sky130.measured
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from validation.mobility.universal import compare
from validation.sky130 import vth_check as v
from validation.sky130.calibrate import RESULT_JSON

MEASURED_JSON = Path(__file__).resolve().parent / "nfet_01v8_measured.json"
CHANNEL_NA_CM3 = 8e17                    # the calibrated profile's flat top (README.md)
OVERDRIVE_MIN_V = 0.4                    # charge-sheet formula: strong inversion only


def measured_mobility(device: dict, vgs, vds: float) -> list[dict]:
    """``{Vbs_V, Vgs_V, E_eff_MV_cm, mu_cm2_Vs}`` in strong inversion."""
    vgs = np.asarray(vgs, float)
    c_ox = v._eps_ox_F_cm() / (v.TOX_UM * v.UM_TO_CM)
    eps_si = v._si().permittivity_relative * v.EPS0_F_CM
    # n_poly_flat_band_shift_V is V_FB + phi_F (potentials here are measured from the
    # intrinsic level), so V_FB + 2 phi_F = shift + phi_F, as in calibrate.vth_1d.
    phi_f = v._thermal_voltage() * np.log(CHANNEL_NA_CM3 / v._si().ni_cm3_300K)
    out = []
    for curve in device["curves"]:
        i = np.asarray(curve["Id_A"], float) * device["L_um"] / device["W_um"]
        gm = np.gradient(i, vgs)
        k = int(gm.argmax())
        vt = vgs[k] - i[k] / gm[k] - vds / 2
        q_dep = c_ox * (vt - v.n_poly_flat_band_shift_V() - phi_f)
        for vg, current in zip(vgs, i):
            if vg - vt < OVERDRIVE_MIN_V:
                continue
            q_inv = c_ox * (vg - vt - vds / 2)
            out.append({"Vbs_V": curve["Vbs_V"], "Vgs_V": float(vg),
                        "E_eff_MV_cm": float((q_dep + q_inv / 2) / eps_si / 1e6),
                        "mu_cm2_Vs": float(current / (vds * q_inv))})
    return out


def model_curve(fitted: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """The model's ``(E_eff [MV/cm], mu_eff [cm2/Vs])`` at the channel's doping, with
    the literature coefficients or those ``fitted`` to the model card."""
    from opentcad.calibrate import apply_overrides
    from opentcad.device.models import Klaassen, Lombardi
    from opentcad.materials.database import load_material
    values = {}
    if fitted:
        fit = json.loads(RESULT_JSON.read_text())["mobility"]["fit"]
        values = {p["name"]: p["fitted"] for p in fit["parameters"]}
    rows = compare(apply_overrides(load_material("Si"), values), Lombardi(base=Klaassen()), na_cm3=CHANNEL_NA_CM3,
                   mesh_um=0.004, interface_um=0.00025,
                   vgate=(1.5, 1.8, 2.1, 2.4, 2.8, 3.2))
    return (np.array([r["E_eff_MV_cm"] for r in rows]), np.array([r["mu_cm2_Vs"] for r in rows]))


def errors(device: dict, data: dict, model) -> list[dict]:
    """``measured_mobility`` rows with the model's relative error, where the
    model curve covers the field."""
    e_model, mu_model = model
    rows = []
    for r in measured_mobility(device, data["Vgs_V"], data["Vds_V"]):
        if e_model[0] <= r["E_eff_MV_cm"] <= e_model[-1]:
            mu = float(np.interp(r["E_eff_MV_cm"], e_model, mu_model))
            rows.append({**r, "model_cm2_Vs": mu, "rel_error": mu / r["mu_cm2_Vs"] - 1})
    return rows


def main() -> None:
    data = json.loads(MEASURED_JSON.read_text())
    models = {"literature": model_curve(), "fitted": model_curve(fitted=True)}
    for name, model in models.items():
        print(f"{name}: " + "  ".join(f"{e:.2f} MV/cm {m:.0f}" for e, m in zip(*model)))
    for device in data["devices"]:
        for name, model in models.items():
            rows = errors(device, data, model)
            for vbs in sorted({r["Vbs_V"] for r in rows}, reverse=True):
                err = [100 * r["rel_error"] for r in rows if r["Vbs_V"] == vbs]
                print(f"W/L {device['W_um']:g}/{device['L_um']:g} um, Vbs {vbs:g} V, {name}: "
                      f"{max(err):+.1f} to {min(err):+.1f} %, rms "
                      f"{np.sqrt(np.mean(np.square(err))):.1f} %")


if __name__ == "__main__":
    main()
