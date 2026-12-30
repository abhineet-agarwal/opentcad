# SKY130 nfet_01v8 Vth check (Phase 2 exit criterion)

A 1 µm NMOS is built from a process recipe and simulated with DEVSIM. Its
threshold voltage is then compared with SkyWater's own `nfet_01v8` model
card, using the same extraction on both curves. Pass: within 20 %.

```
python -m validation.sky130.vth_check            # runs the check, writes vth_check.png
python -m validation.sky130.extract_reference    # regenerates the reference (needs ngspice + PDK)
pytest tests/validation -v                       # design tests + the slow end-to-end check
```

## Reference

`nfet_01v8_tt_reference.json` comes from `extract_reference.py`. That script
runs the SKY130 typical-corner BSIM4 model card in ngspice 44.2 at
W = 10 µm and 26.85 °C (300 K, the device solver's temperature), with body
and source grounded. The PDK is open_pdks `b01f6d28` with sky130_fd_pr
`1232782c`. The BSIM `vth0` parameter is a per-bin fit constant
(−3.2 … 5.0 V across bins), not a physical threshold, so the reference is
extracted from simulated curves instead.

| L | Vth, max-gm (V) | Vth, 100 nA·W/L (V) | DIBL (mV/V) | SS (mV/dec) |
|---|---|---|---|---|
| 0.15 µm | 0.711 | 0.659 | 49 | 77 |
| 0.5 µm | 0.627 | 0.580 | 15 | 86 |
| **1 µm** | **0.592** | **0.547** | 10 | 85 |
| 20 µm | 0.543 | 0.500 | 7 | 85 |

Vth rises at short L because SKY130 uses pocket implants, which this check
leaves out. The comparison is therefore made at L = 1 µm, where short-channel
effects are small.

## Inputs

**From SkyWater:**

- Gate oxide 4.148 nm: `toxe` of the tt model card, the same in all 180 bins.
- P-well N(y) = 4×10¹⁷·exp(−((y − 0.42 µm)/0.13 µm)²) cm⁻³ on an
  8×10¹⁴ cm⁻³ background. These are the SKY130 design criteria in
  skywater-pdk `docs/rules/assumptions.rst`, Table 3a (PWPCONC, PWPCOORD,
  PWYCHAR, NWBCONC). Read this way, the well falls back to the background at
  0.75 µm, the p-well depth in Table 3b (PWVDIM). That agreement checks the
  reading. The profile is placed as the final well, after the recipe.
- S/D junction depth 0.1 µm (Table 3b, JCTD). The S/D implant energy is
  chosen to land there.

**Stand-ins (SkyWater doesn't publish these):**

- Threshold-adjust implant: boron at 10 keV. Its dose is sized once with the
  1-D depletion-approximation formula in `vth_check.long_channel_vth`, so that
  the design Vth equals the 0.592 V reference. The 2-D simulation then runs
  untuned.
- S/D: arsenic at 2×10¹⁵ cm⁻². Anneal: 1000 °C for 10 s (intrinsic model).
- n+ poly gate, taken as degenerate (φ_m = χ_Si). Poly depletion and quantum
  confinement are not modelled.
- Device physics: Lombardi surface mobility over Klaassen, SRH, Boltzmann
  statistics, no bandgap narrowing; 300 K.

## Sources

The SkyWater data was read from local copies at these commits:

- **Model cards** (reference curves, `toxe`): sky130_fd_pr
  [`1232782c`](https://github.com/google/skywater-pdk-libs-sky130_fd_pr/commit/1232782c1b9fab3aacda74d67ce7c92bf7da8105)
  (2025-01-23); the nfet_01v8 tt card is
  [`cells/nfet_01v8/sky130_fd_pr__nfet_01v8__tt.pm3.spice`](https://github.com/google/skywater-pdk-libs-sky130_fd_pr/blob/1232782c1b9fab3aacda74d67ce7c92bf7da8105/cells/nfet_01v8/sky130_fd_pr__nfet_01v8__tt.pm3.spice).
- **PDK build** that ngspice loads the cards through (`sky130.lib.spice`):
  open_pdks
  [`b01f6d28`](https://github.com/fossi-foundation/open-pdks/commit/b01f6d281922e2185acf13fb855b338bb97ff460)
  (2025-07-31).
- **Design criteria** (p-well profile, well depth, junction depth; Tables 3a
  and 3b): skywater-pdk
  [`docs/rules/assumptions.rst` at `7198cf64`](https://github.com/google/skywater-pdk/blob/7198cf647113f56041e02abf3eb623692820c5e1/docs/rules/assumptions.rst)
  ([rendered](https://skywater-pdk.readthedocs.io/en/main/rules/assumptions.html),
  which follows `main`).
- **Simulator:** [ngspice](https://ngspice.sourceforge.io/) 44.2.

`nfet_01v8_tt_reference.json` records the open_pdks and sky130_fd_pr commits,
the corner and the ngspice version of each extraction.

## What passing means

The process-to-device chain (Pearson implants, anneal, 2-D drift-diffusion,
Vth extraction) agrees with first-order design and lands in SkyWater's range.
It does not show that OpenTCAD predicts SkyWater's actual, unpublished
process: the threshold implant was sized to the target.

## Result

**Pass.** At L = 1 µm and Vds = 50 mV:

| | OpenTCAD | SKY130 | Difference |
|---|---|---|---|
| Vth, max-gm | 0.697 V | 0.592 V | +17.7 % |
| Vth, 100 nA·W/L | 0.599 V | 0.547 V | +9.6 % |
| S/D junction depth | 99.9 nm | 100 nm | −0.1 % |

These numbers changed when anneals stopped carrying boron into the gate
oxide (see CHANGELOG). Before, the surface boron was 3.5×10¹⁷ cm⁻³ instead of
the design's 5.0×10¹⁷ (now 4.8×10¹⁷), and the thresholds were 0.679 V and
0.588 V.

![Vth check](vth_check.png)

Design: n+ poly flat-band shift −0.564 V. Threshold implant boron at
10 keV, 7.78×10¹² cm⁻². S/D arsenic at 25.7 keV, 2×10¹⁵ cm⁻². The design
Vth is 0.592 V by construction.

**Mesh refinement.** The bulk element size is given; DSL meshing halves it at
the Si/SiO₂ interface.

| Mesh | Vth, max-gm | Vth, 100 nA·W/L | Junction depth |
|---|---|---|---|
| 20 nm | — (gm still rising at 1.8 V) | 0.575 V | 99.8 nm |
| **10 nm (default)** | **0.697 V** | **0.599 V** | **99.9 nm** |
| 7 nm | 0.687 V | 0.601 V | 100.2 nm |

**Caveat on max-gm.** The simulated gm rises to a flat plateau instead of
peaking: at 10 nm its maximum is at 1.64 V, against SkyWater's 0.82 V. So the
max-gm number is less robust than the constant-current one. Most of that is the
mesh. This check has 5 nm elements at the oxide, where surface mobility needs
about 0.25 nm. With that and the contact doping used below, the same design peaks at 0.98 V, and its thresholds are
0.688 V (max-gm) and 0.637 V (100 nA·W/L).

## Calibration (Phase 3)

`calibrate.py` calibrates the same 1 µm device against SkyWater's model card in
two stages: electrostatics first, then surface mobility. Results go to
`calibration.json`; the fitted mobility goes to a material file,
`materials/sky130/Si.yaml`.

```
python -m validation.sky130.calibrate electrostatics   # stand-in implant from the body effect
python -m validation.sky130.calibrate sensitivity      # which mobility coefficients act differently
python -m validation.sky130.calibrate mobility         # least squares, from the literature values
python -m validation.sky130.calibrate report           # every metric, before and after
python -m validation.sky130.measured                   # the mobility against measured silicon
pytest tests/validation/test_sky130_calibration.py
```

`extract_reference.py` also writes the targets: the Id–Vgs curves
(`nfet_01v8_tt_curves.json`), and the constant-current threshold at five body
biases (the `body_effect` table in `nfet_01v8_tt_reference.json`).

The optional `scan` stage tries a coarse grid far from the literature values; if it
has been run, `mobility` starts from its best point. The recorded fit didn't use it.

**Mesh and contacts.** The calibration has rows of elements from 0.25 nm at the
oxide (`interface_size_um`) on a 10 nm mesh. The 4 nm windows under the source and
drain contacts are doped 10²⁰ cm⁻³ n-type, for the silicided contact. The first
version of this calibration (up to release 0.1.0) had neither. Its mesh made the
mobility too high at high field. Its arsenic peaks 17 nm down, so at the contacts
the threshold boron nearly cancelled it: about half of the contact nodes were
p-type. The fit hid both errors by raising `C_e` to 24 times its literature value.

### Stage 1: electrostatics

The Phase 2 stand-in matches the zero-bias threshold by construction, but its
body effect is twice SkyWater's (a rise of 0.644 V at −1.8 V against 0.306 V). Its boron peaks at 2×10¹⁸ cm⁻³ 30 nm down,
just inside the depletion region, so reverse body bias uncovers a lot of
charge. The body effect depends on the depletion charge and not on mobility,
so it pins the channel profile before any mobility is fitted.

Fitted: the dose of the stand-in boron implant (still 10 keV, the shallowest
the tables cover) and a drive-in at 1000 °C before the S/D implants. The fit
uses the 1-D depletion approximation, then is checked in 2-D. The two agree
within 7 mV once a constant 33 mV offset is taken out. The dose and drive-in are correlated (0.96) but separable.

| Vbs | 0 | −0.45 V | −0.9 V | −1.35 V | −1.8 V |
|---|---|---|---|---|---|
| SkyWater, Vth (100 nA·W/L) | 0.547 | 0.645 | 0.725 | 0.793 | 0.853 |
| Phase 2 stand-in | 0.637 | 0.838 | 1.008 | 1.155 | 1.282 |
| Calibrated | 0.516 | 0.639 | 0.735 | 0.806 | 0.850 |

The calibrated implant is boron at 10 keV, 4.73×10¹² cm⁻², driven in for
240 s at 1000 °C. It gives a channel at about 7.8×10¹⁷ cm⁻³ at the surface and
7×10¹⁷ at 30 nm, falling to 1.6×10¹⁷ by 80 nm. The S/D arsenic energy is
re-designed for the 0.1 µm junction (32.8 keV). The rms error over the five biases
drops from 297 mV to 16 mV. Two parameters can't follow SkyWater's curvature
exactly: the zero-bias threshold ends up 31 mV (5.6 %) low, and the body effect at
−1.8 V 9 % high (0.333 V against 0.306 V).

This doesn't recover SkyWater's real implant. It is one profile, of the
stand-in's form, that reproduces SkyWater's threshold and body effect.

### Stage 2: surface mobility

The Lombardi electron coefficients are fitted to SkyWater's linear Id–Vgs
(Vds = 50 mV). The residuals are relative current differences at equal gate
overdrive, 0.10 to 1.10 V above each curve's own constant-current threshold,
so the leftover threshold difference doesn't leak into the mobility.

- **Literature values.** With nothing fitted, the rms difference is already 4.1 %:
  the current is about 5 % low from 0.3 V overdrive up.
- **Sensitivity.** `B_e`, `C_e` and `tau_e` move the curve in the same shape
  (cosine similarity 0.997 or more), and so do `delta_e` and `A_e` (0.999). So the
  curve can fix about two combinations of them, not five coefficients.
- **Fit.** Least squares over `C_e`, `delta_e` and `A_e` converges to 1.7 % in
  21 simulations.

| | Literature | Fitted | Change |
|---|---|---|---|
| `C_e` | 1.70×10⁴ | 1.85×10⁴ | +9 % |
| `delta_e` | 3.58×10¹⁸ | 4.13×10¹⁸ | +15 % |
| `A_e` | 2.58 | 2.591 | +0.4 % |

**What the fit means.** The published coefficients describe this transistor well,
and the fit is a small correction: about 5 % more mobility. `delta_e` and `A_e`
trade off against each other completely (correlation 1.0), so their separate values
mean little. What is left is the first point, +6 % at 0.1 V overdrive, where the
current depends on the threshold's shape as much as on mobility.

**An independent check.** `measured.py` compares the same mobility with SkyWater's
measured long transistors, which the fit never saw. The fit is closer than the
literature values on all three devices at all three body biases. At zero body bias
the rms error goes from 8–11 % to 4–7 %; at −1.8 V, from 15–18 % to 12–15 %. Both sets
still fall too fast at high field and under body bias
([validation record](../../docs/validation.md#measured-sky130-transistors)).

### Result

L = 1 µm, against SkyWater's tt model card. "Electrostatics" is the device
after stage 1 with literature mobility; "calibrated" adds the fitted mobility.
Ion is at Vgs = Vds = 1.8 V with Canali velocity saturation driven by the
quasi-Fermi gradient (Canali's default).

| | Phase 2 stand-in | Electrostatics | Calibrated | SkyWater |
|---|---|---|---|---|
| Vth, max-gm (50 mV) | 0.688 V (+16.2 %) | 0.564 V (−4.7 %) | 0.565 V (−4.6 %) | 0.592 V |
| Vth, 100 nA·W/L (50 mV) | 0.637 V (+16.5 %) | 0.515 V (−5.8 %) | 0.514 V (−6.0 %) | 0.547 V |
| Subthreshold swing | 90.4 (+6.7 %) | 80.6 (−4.9 %) | 80.6 (−4.9 %) | 84.7 mV/dec |
| Peak gm (50 mV) | 11.8 (−13.4 %) | 13.1 (−4.2 %) | 13.7 (+0.3 %) | 13.7 µS/µm |
| Vgs at peak gm | 0.98 V | 0.86 V | 0.86 V | 0.82 V |
| Ion | 93.4 (−33.1 %) | 145.0 (+3.9 %) | 150.4 (+7.7 %) | 139.6 µA/µm |
| Linear Id–Vgs, rms vs SkyWater | 0.140 | 0.042 | 0.013 | — |

Against the Phase 3 exit criterion (Vth, Ion and SS within 10 %), all three
pass, for the calibrated device and also for the literature mobility. The
saturation threshold at 100 nA·W/L is 0.505 V against 0.529 V (−4.6 %). The fit
improves the linear curve and makes Ion worse (+3.9 to +7.7 %), because it raises
the mobility and Ion was already high.

**Ion and Canali's driving force.** Canali's velocity saturation is driven by the
quasi-Fermi-potential gradient by default. Driving it with the electric field along
each mesh edge gives nearly the same Ion here (151.1 against 150.4 µA/µm), because
the rows of elements at the oxide line up with the current. Without velocity
saturation Ion is 162.6 µA/µm. On the first calibration's irregular mesh the two
driving forces were far apart (86.7 against 134.5 µA/µm): oblique edges in the
channel also saw the vertical gate field, so velocity saturation clamped their
mobility. The quasi-Fermi level is flat across an inversion layer, so the default
is the safe choice on any mesh.

Where carrier densities are far below a reference density (`density_ref_cm3`,
default 10¹⁵ cm⁻³) the force tends to the electric field. Without that offset,
minority carriers that fall by orders of magnitude over the last mesh edge
before an ohmic contact see a large quasi-Fermi step, and a forward p-n diode's
current halves. The reference is a numerical choice, and Ion doesn't depend on it:
10¹⁴ and 10¹⁶ give the same 150.4 µA/µm.

**Mesh.** Halving the first row to 0.125 nm lowers the linear current by up to
3 % (the rms against SkyWater goes from 1.7 % to 2.2 %). A 7 nm bulk mesh changes it by up
to 3 % and the 100 nA·W/L threshold by 15 mV. So the mesh error is about as large as the
correction the fit makes.
