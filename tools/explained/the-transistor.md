# The transistor turns on

How does the gate switch current between the source and the drain, and how close
does OpenTCAD come to SkyWater's model? This page answers that for the simulated
SKY130 `nfet_01v8`, for a reader who has read [The gate](mos-capacitor.md). It
covers threshold voltage, subthreshold swing, mobility and on-current. It leaves
out how the device was fitted; [What the calibration
changed](calibration.md) covers that.

## The comparison

The source and the body are at 0 V. The drain is at {{ vds_lin }} (the **linear**
region, a small drain voltage) or {{ vds_sat }} (**saturation**, the supply
voltage). The gate steps from 0 to 1.8 V, and the drain current is recorded per µm
of transistor width.

The reference is SkyWater's typical-corner model card for the same transistor, run
in ngspice {{ ngspice }} at {{ w_ref }} width and {{ T }}
([SKY130 reference](https://github.com/abhineet-agarwal/opentcad/blob/main/validation/sky130/README.md#reference)).
A model card is an equation SkyWater fitted to its own measurements, so this
compares OpenTCAD with SkyWater's model, not with silicon.

{% figure idvg | Two plots of drain current against gate voltage. Left, on a log axis at the small drain voltage: both curves rise steeply over several decades, then bend over; the dashed OpenTCAD curve lies close to the solid SkyWater curve. Right, on a linear axis at the supply drain voltage: both rise from near zero, and the dashed curve ends slightly below the solid one. | Figure 1. Drain current per µm of width against gate voltage, at the linear (left) and saturation (right) drain voltages. Solid: SkyWater's typical-corner model card in ngspice. Dashed: OpenTCAD, after the calibration. %}

## Below threshold: the subthreshold swing

At a low gate voltage the channel surface is depleted and holds few electrons
([The gate](mos-capacitor.md#the-energy-bands)). A small current still flows, by
diffusion of those electrons from source to drain. Their number grows
exponentially with the surface potential, so the current does too: a straight line
on the log plot of Figure 1 (Taur & Ning, ch. 3).

The **subthreshold swing** is the gate voltage needed to raise that current
tenfold. Its ideal limit is V_t · ln 10 = {{ ss_ideal }} at {{ T }}. The real swing
is larger, because the depletion capacitance takes part of each gate volt
(Taur & Ning, ch. 3):

- SkyWater's model: {{ sky_ss }}
- OpenTCAD: {{ calibrated_ss }}, {{ calibrated_ss_err }} from SkyWater's

## The threshold voltage

The **threshold voltage** is where the channel turns on. There is no single
point: the current rises smoothly. So it is defined by an extraction rule, and two
rules give two numbers:

| Rule | OpenTCAD | SkyWater | Difference |
|---|---|---|---|
| Extrapolate the linear current from its steepest point (max-gm) | {{ calibrated_vth_elr }} | {{ sky_vth_elr }} | {{ calibrated_vth_elr_err }} |
| The gate voltage where the current reaches 100 nA × W/L ({{ i_crit }} of width here) | {{ calibrated_vth_cc }} | {{ sky_vth_cc }} | {{ calibrated_vth_cc_err }} |

Both rules run on both curves, the same way
([calibrate.py](https://github.com/abhineet-agarwal/opentcad/blob/main/validation/sky130/calibrate.py)).
The max-gm rule looks at strong inversion; the constant-current rule at the
subthreshold region. That they don't agree equally well says the curves differ in
shape, not just in position.

## Above threshold: mobility

Once the surface is inverted, the electrons drift from source to drain in the
field along the channel. The current is roughly the inversion charge times the
**mobility**: how fast electrons move per unit of field (Taur & Ning, ch. 3).

In the channel the mobility is lower than in bulk silicon. The electrons are
squeezed against the oxide, where they scatter off lattice vibrations and off the
roughness of the interface, more so as the gate field grows. OpenTCAD models that
with Lombardi's surface terms on top of Klaassen's bulk mobility
([Device physics](../device_physics.md)).

The slope of the linear current, the **transconductance** gm, shows the mobility
at work:

| | OpenTCAD | SkyWater |
|---|---|---|
| Peak gm at {{ vds_lin }} | {{ calibrated_gm }} | {{ sky_gm }} |
| Gate voltage at the peak | {{ calibrated_vgm }} | {{ sky_vgm }} |

The peaks are close in height ({{ calibrated_gm_err }}) but not in position.
OpenTCAD's mobility falls off with gate field later than SkyWater's model does.

## At the supply voltage: velocity saturation

At {{ vds_sat }} on the drain the field along the channel is high. Electrons then
stop speeding up with the field: their velocity saturates near
{{ vsat_e }} in silicon (Quay et al. 2000, in `Si.yaml`). OpenTCAD's Canali model
applies that limit, driven by the gradient of the electrons' quasi-Fermi level
along the channel ([Device physics](../device_physics.md)).

The **on-current**, at {{ vds_sat }} on both gate and drain:

- SkyWater's model: {{ sky_ion }}
- OpenTCAD: {{ calibrated_ion }}, {{ calibrated_ion_err }} from SkyWater's

Driving velocity saturation by the electric field instead overstates it on a
triangular mesh, and costs most of that agreement
([SKY130 calibration](https://github.com/abhineet-agarwal/opentcad/blob/main/validation/sky130/README.md#calibration-phase-3)).

## Where OpenTCAD's results differ

- **A model, not silicon.** The reference is SkyWater's model card at its typical
  corner. How well that card matches real SKY130 wafers is outside this
  comparison.
- **Fitted mobility.** The mobility coefficients were fitted to these curves, and
  one of them ended far from its published value. They are effective values
  ([What the calibration changed](calibration.md#stage-2-surface-mobility)).
- **The gm peak sits too high**, at {{ calibrated_vgm }} against {{ sky_vgm }}:
  the fitted mobility still doesn't fall off with the gate field the way
  SkyWater's model does.
- **One transistor.** Only {{ L }} at {{ T }} is compared. Short transistors need
  the pocket implants the simulation leaves out
  ([How the process builds the transistor](building-the-transistor.md#where-opentcads-results-differ)).
