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
formula, aiming at SkyWater's threshold: 7.78 × 10¹² cm⁻² of boron at
10 keV, with no drive-in. In the 2-D simulation its threshold came out
at 0.637 V against SkyWater's 0.547 V (constant-current
rule). Its **body effect** was much further off.

The body effect is how much the threshold rises when the body is biased below the
source. Reverse body bias widens the depleted layer under the gate. The extra
acceptor charge it uncovers has to be balanced by the gate, so the threshold
rises (Taur & Ning, ch. 3). How much depends on the doping below the surface, and
not on the mobility. So it pins the channel's doping.

From 0 to −1.8 V on the body, the threshold rises by:

- SkyWater: 0.306 V
- the first guess: 0.644 V

The first guess's boron peaked at 2.1 × 10¹⁸ cm⁻³, 30 nm down:
just inside the depleted layer, where reverse bias uncovers a lot of it.

## Stage 1: the channel doping

The fit adjusts two numbers, the threshold implant's dose and a drive-in anneal
after it, until the threshold matches SkyWater's at five body voltages.

<figure><picture><source srcset="images/body-effect-dark.png" media="(prefers-color-scheme: dark)"><img src="images/body-effect-light.png" alt="Two plots. Left: threshold voltage against body voltage from 0 to minus 1.8 volts. The SkyWater points rise gently; the first guess rises much more steeply; the calibrated points follow SkyWater closely. Right: acceptor concentration against depth under the gate. The first guess has a tall narrow peak below the surface; the calibrated profile is flatter near the surface and lower beneath it."></picture><figcaption><p>Figure 1. Left: threshold voltage (constant-current rule, linear region) against body voltage, for SkyWater's model, the first guess and the calibrated device. Right: acceptors under the gate in the first guess and after the fit, from the one-dimensional design calculation the fit uses.</p></figcaption></figure>

| | First guess | Calibrated |
|---|---|---|
| Threshold implant | 7.78 × 10¹² cm⁻² | 4.73 × 10¹² cm⁻² |
| Drive-in at 1000 °C | none | 240 s |
| rms threshold error over the five biases | 297 mV | 16 mV |

The drive-in spreads the boron, so the channel is flat near the surface instead of
peaked below it. This doesn't recover SkyWater's real implant. It finds one
profile, of the stand-in's shape, that gives SkyWater's threshold and body effect.
Two numbers can't follow SkyWater's curve exactly: at zero bias the calibrated
threshold is 0.516 V against 0.547 V.

## Stage 2: surface mobility

With the doping fixed, the fit adjusts three of Lombardi's electron coefficients
until the linear current matches SkyWater's. It compares the currents at the
same gate voltage above each curve's own threshold, from 0.10 V to
1.10 V. That way the small threshold difference left from stage 1 doesn't
leak into the mobility.

<figure><picture><source srcset="images/mobility-dark.png" media="(prefers-color-scheme: dark)"><img src="images/mobility-light.png" alt="Relative difference between OpenTCAD's and SkyWater's current against gate voltage above threshold. With the literature coefficients the curve starts above zero, then sits a few per cent below it across the range. With the fitted coefficients it starts above zero and then stays close to zero."></picture><figcaption><p>Figure 2. OpenTCAD's linear current relative to SkyWater's, at equal gate voltage above threshold, with Lombardi's published electron coefficients and with the fitted ones.</p></figcaption></figure>

| Coefficient | What it scales | Published | Fitted | Ratio |
|---|---|---|---|---|
| `C_e` | scattering off lattice vibrations (smaller is stronger) | 1.70 × 10⁴ | 1.85 × 10⁴ | 1.09 |
| `delta_e` | scattering off interface roughness (smaller is stronger) | 3.58 × 10¹⁸ | 4.13 × 10¹⁸ | 1.15 |
| `A_e` | how fast roughness scattering grows with the gate field | 2.58 | 2.591 | 1.00 |

The rms current error falls from 0.041 to 0.017, after
21 simulations.

**What the fit means.** The published coefficients describe this transistor well, and
the fit is a small correction. `delta_e` and `A_e` trade off against each other almost
exactly, so their separate values mean little. The error left over runs from
−2 % to +6 %, with the largest at the lowest gate voltage,
where the threshold's shape matters as much as mobility (Figure 2).

An earlier version of this fit ended with `C_e` at 24 times its published value. That
was a warning, not a discovery. The mesh was too coarse at the oxide, and the source
and drain contacts sat on silicon where boron nearly cancelled the arsenic. The fit
bent the mobility to hide both.

## Before and after

| | First guess | After stage 1 | After stage 2 | SkyWater |
|---|---|---|---|---|
| Threshold, max-gm | 0.688 V (+16.2 %) | 0.564 V (−4.7 %) | 0.565 V (−4.6 %) | 0.592 V |
| Threshold, constant current | 0.637 V (+16.5 %) | 0.515 V (−5.8 %) | 0.514 V (−6.0 %) | 0.547 V |
| Subthreshold swing | 90.4 mV/dec (+6.7 %) | 80.6 mV/dec (−4.9 %) | 80.6 mV/dec (−4.9 %) | 84.7 mV/dec |
| Peak gm | 11.8 µS/µm (−13.4 %) | 13.1 µS/µm (−4.2 %) | 13.7 µS/µm (+0.3 %) | 13.7 µS/µm |
| On-current | 93.4 µA/µm (−33.1 %) | 145.0 µA/µm (+3.9 %) | 150.4 µA/µm (+7.7 %) | 139.6 µA/µm |
| rms error of the linear curve | 0.140 | 0.042 | 0.013 | |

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
- **One length, one temperature.** The fit and the check are both at 1 µm and
  300 K. A stronger test would fit at some lengths and check at others it never
  saw.
- **Effective mobility.** The fitted coefficients absorb what the simulation leaves
  out, such as the poly depletion and quantum
  effects of [The gate](mos-capacitor.md#where-opentcads-results-differ). They
  shouldn't be used for other devices.

<!-- Generated by tools/gen_explained.py from tools/explained/calibration.md. Edit the template, not this file. -->
