# What the SKY130 calibration changed

What did OpenTCAD fit to SkyWater's model, why in that order, and what can't the
fit fix? This page answers that for a reader who has read [The transistor turns
on](the-transistor.md). The procedure and its commands are in the user guide's
[Calibration](../calibration.md) page; this page explains what the numbers mean.

## What is fitted, and to what

SkyWater publishes its model card, not its process. So the simulation starts from
public data (the oxide thickness, the well profile, the junction depth) and
stand-ins for the rest ([How the process builds the
transistor](building-the-transistor.md#the-process-steps)). The calibration then
adjusts a few stand-ins until the simulated transistor behaves like SkyWater's
model.

It runs in two stages, and the order matters. Electrostatics (how the doping
holds charge) is fitted first, because it doesn't depend on mobility. Mobility is
fitted second, on curves where the electrostatics is already right.

## The first guess

The first guess sized the threshold implant with a textbook one-dimensional
formula, aiming at SkyWater's threshold: {{ vt_dose_phase2 }} of boron at
{{ vt_energy }}, with no drive-in. In the 2-D simulation its threshold came out
at {{ phase2_vth_cc }} against SkyWater's {{ sky_vth_cc }} (constant-current
rule). Its **body effect** was much further off.

The body effect is how much the threshold rises when the body is biased below the
source. Reverse body bias widens the depleted layer under the gate. The extra
acceptor charge it uncovers has to be balanced by the gate, so the threshold
rises (Taur & Ning, ch. 3). How much depends on the doping below the surface, and
not on the mobility. So it pins the channel's doping.

From 0 to {{ be_vbs_max }} on the body, the threshold rises by:

- SkyWater: {{ be_shift_sky }}
- the first guess: {{ be_shift_phase2 }}

The first guess's boron peaked at {{ phase2_peak }}, {{ phase2_peak_depth }} down:
just inside the depleted layer, where reverse bias uncovers a lot of it.

## Stage 1: the channel doping

The fit adjusts two numbers, the threshold implant's dose and a drive-in anneal
after it, until the threshold matches SkyWater's at five body voltages.

{% figure body-effect | Two plots. Left: threshold voltage against body voltage from 0 to minus 1.8 volts. The SkyWater points rise gently; the first guess rises much more steeply; the calibrated points follow SkyWater closely. Right: acceptor concentration against depth under the gate. The first guess has a tall narrow peak below the surface; the calibrated profile is flatter near the surface and lower beneath it. | Figure 1. Left: threshold voltage (constant-current rule, linear region) against body voltage, for SkyWater's model, the first guess and the calibrated device. Right: acceptors under the gate in the first guess and after the fit, from the one-dimensional design calculation the fit uses. %}

| | First guess | Calibrated |
|---|---|---|
| Threshold implant | {{ vt_dose_phase2 }} | {{ vt_dose }} |
| Drive-in at {{ vt_drive_C }} | none | {{ vt_drive_s }} |
| rms threshold error over the five biases | {{ be_rms_phase2 }} | {{ be_rms_cal }} |

The drive-in spreads the boron, so the channel is flat near the surface instead of
peaked below it. This doesn't recover SkyWater's real implant. It finds one
profile, of the stand-in's shape, that gives SkyWater's threshold and body effect.
Two numbers can't follow SkyWater's curve exactly: at zero bias the calibrated
threshold is {{ be_v0_cal }} against {{ be_v0_sky }}.

## Stage 2: surface mobility

With the doping fixed, the fit adjusts three of Lombardi's electron coefficients
until the linear current matches SkyWater's. It compares the currents at the
same gate voltage above each curve's own threshold, from {{ ov_low }} to
{{ ov_high }}. That way the small threshold difference left from stage 1 doesn't
leak into the mobility.

{% figure mobility | Relative difference between OpenTCAD's and SkyWater's current against gate voltage above threshold. With the literature coefficients the curve starts above zero, then sits a few per cent below it across the range. With the fitted coefficients it starts above zero and then stays close to zero. | Figure 2. OpenTCAD's linear current relative to SkyWater's, at equal gate voltage above threshold, with Lombardi's published electron coefficients and with the fitted ones. %}

| Coefficient | What it scales | Published | Fitted | Ratio |
|---|---|---|---|---|
| `C_e` | scattering off lattice vibrations (smaller is stronger) | {{ mob_C_e_lit }} | {{ mob_C_e_fit }} | {{ mob_C_e_ratio }} |
| `delta_e` | scattering off interface roughness (smaller is stronger) | {{ mob_delta_e_lit }} | {{ mob_delta_e_fit }} | {{ mob_delta_e_ratio }} |
| `A_e` | how fast roughness scattering grows with the gate field | {{ mob_A_e_lit }} | {{ mob_A_e_fit }} | {{ mob_A_e_ratio }} |

The rms current error falls from {{ mob_rms_lit }} to {{ mob_rms_fit }}, after
{{ mob_evals }} simulations.

**What the fit means.** The published coefficients describe this transistor well, and
the fit is a small correction. `delta_e` and `A_e` trade off against each other almost
exactly, so their separate values mean little. The error left over runs from
{{ mob_res_low }} to {{ mob_res_high }}, with the largest at the lowest gate voltage,
where the threshold's shape matters as much as mobility (Figure 2).

An earlier version of this fit ended with `C_e` at 24 times its published value. That
was a warning, not a discovery. The mesh was too coarse at the oxide, and the source
and drain contacts sat on silicon where boron nearly cancelled the arsenic. The fit
bent the mobility to hide both.

## Before and after

| | First guess | After stage 1 | After stage 2 | SkyWater |
|---|---|---|---|---|
| Threshold, max-gm | {{ phase2_vth_elr }} ({{ phase2_vth_elr_err }}) | {{ electrostatics_vth_elr }} ({{ electrostatics_vth_elr_err }}) | {{ calibrated_vth_elr }} ({{ calibrated_vth_elr_err }}) | {{ sky_vth_elr }} |
| Threshold, constant current | {{ phase2_vth_cc }} ({{ phase2_vth_cc_err }}) | {{ electrostatics_vth_cc }} ({{ electrostatics_vth_cc_err }}) | {{ calibrated_vth_cc }} ({{ calibrated_vth_cc_err }}) | {{ sky_vth_cc }} |
| Subthreshold swing | {{ phase2_ss }} ({{ phase2_ss_err }}) | {{ electrostatics_ss }} ({{ electrostatics_ss_err }}) | {{ calibrated_ss }} ({{ calibrated_ss_err }}) | {{ sky_ss }} |
| Peak gm | {{ phase2_gm }} ({{ phase2_gm_err }}) | {{ electrostatics_gm }} ({{ electrostatics_gm_err }}) | {{ calibrated_gm }} ({{ calibrated_gm_err }}) | {{ sky_gm }} |
| On-current | {{ phase2_ion }} ({{ phase2_ion_err }}) | {{ electrostatics_ion }} ({{ electrostatics_ion_err }}) | {{ calibrated_ion }} ({{ calibrated_ion_err }}) | {{ sky_ion }} |
| rms error of the linear curve | {{ phase2_rms }} | {{ electrostatics_rms }} | {{ calibrated_rms }} | |

The published coefficients already do well, and the fit has a price. It raises the
mobility, which fixes the linear current and pushes the on-current further above
SkyWater's.

Phase 3 of the [roadmap](https://github.com/abhineet-agarwal/opentcad/blob/main/PHASES.md)
asks for the threshold, the subthreshold swing and the on-current within 10 % of
SkyWater's. After stage 2 all three are.

The numbers come from
[`calibration.json`](https://github.com/abhineet-agarwal/opentcad/blob/main/validation/sky130/calibration.json);
the fitted coefficients are in the calibrated material file,
[`materials/sky130/Si.yaml`](https://github.com/abhineet-agarwal/opentcad/blob/main/validation/sky130/materials/sky130/Si.yaml).

## Where OpenTCAD's results differ

- **Fitted to a model.** Everything here is fitted to SkyWater's model card at its
  typical corner, which is itself a fit to SkyWater's measurements. Only the mobility
  is also compared with measured transistors, and there it still falls too fast at high
  gate field ([Validation](../validation.md#measured-sky130-transistors)).
- **One length, one temperature.** The fit and the check are both at {{ L }} and
  {{ T }}. A stronger test would fit at some lengths and check at others it never
  saw.
- **Effective mobility.** The fitted coefficients absorb what the simulation leaves
  out, such as the poly depletion and quantum
  effects of [The gate](mos-capacitor.md#where-opentcads-results-differ). They
  shouldn't be used for other devices.
