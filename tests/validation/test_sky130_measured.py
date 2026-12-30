"""Unfitted surface mobility against measured SKY130 transistors."""
import json

import numpy as np
import pytest

from validation.sky130 import measured as m
from validation.sky130 import vth_check as v

DATA = json.loads(m.MEASURED_JSON.read_text())


def test_measured_data_says_where_it_came_from():
    src = DATA["source"]
    assert src["license"] == "Apache-2.0" and len(src["commit"]) == 40
    assert [(d["W_um"], d["L_um"]) for d in DATA["devices"]] == [(25, 25), (7, 8), (7, 8)]
    assert all(len(d["sha256"]) == 64 for d in DATA["devices"])


def test_two_dies_agree():
    a, b = (np.array([c["Id_A"] for c in d["curves"]]) for d in DATA["devices"][1:])
    on = a > 1e-7
    assert np.max(np.abs(b[on] / a[on] - 1)) < 0.10
    assert np.max(np.abs(b[:, -1] / a[:, -1] - 1)) < 0.01


def test_extraction_recovers_a_known_mobility():
    vg = np.arange(0, 1.81, 0.05)
    c_ox = v._eps_ox_F_cm() / (v.TOX_UM * v.UM_TO_CM)
    i = 300.0 * c_ox * np.clip(vg - 0.5 - 0.05, 0, None) * 0.1      # Vt = 0.5 V, W = L
    rows = m.measured_mobility({"W_um": 1, "L_um": 1, "curves": [{"Vbs_V": 0.0, "Id_A": i}]}, vg, 0.1)
    assert rows and [r["mu_cm2_Vs"] for r in rows] == pytest.approx([300.0] * len(rows), rel=1e-6)


@pytest.mark.requires_devsim
def test_literature_mobility_is_close_to_silicon():
    """Nothing is fitted. The model reads low, more so under body bias."""
    model = m.model_curve()
    for device in DATA["devices"]:
        rows = m.errors(device, DATA, model)
        zero = [r["rel_error"] for r in rows if r["Vbs_V"] == 0]
        assert len(zero) > 10 and max(map(abs, zero)) < 0.15
        assert max(abs(r["rel_error"]) for r in rows) < 0.23


@pytest.mark.requires_devsim
def test_the_fit_to_the_model_card_is_closer_to_silicon_too():
    """The measurements weren't used in the fit, so this is an independent check."""
    def rms(model, device, vbs):
        return np.sqrt(np.mean([r["rel_error"] ** 2 for r in m.errors(device, DATA, model)
                                if r["Vbs_V"] == vbs]))
    literature, fitted = m.model_curve(), m.model_curve(fitted=True)
    for device in DATA["devices"]:
        for vbs in [c["Vbs_V"] for c in device["curves"]]:
            assert rms(fitted, device, vbs) < rms(literature, device, vbs)
