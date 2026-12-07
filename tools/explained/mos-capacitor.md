# The gate: accumulation, depletion and inversion

What happens under the gate as its voltage changes? This page answers that for the
simulated SKY130 `nfet_01v8`, for a reader who has read [Silicon, doping and
carriers](silicon-and-carriers.md) and [How the process builds the
transistor](building-the-transistor.md). It covers the gate's capacitance and the
energy bands under it. It leaves out the current between source and drain;
[The transistor turns on](the-transistor.md) covers that.

## The gate is a capacitor

The gate, the oxide and the silicon under it form a **MOS** stack: metal (here
n-type poly-silicon), oxide and semiconductor (Sze & Ng, ch. 4). The gate and the
silicon are the two plates of a capacitor, with the oxide between them.

The most charge the stack can hold per volt is the **oxide capacitance**:

> C_ox = ε_ox · ε₀ / t_ox

With the oxide's relative permittivity of {{ eps_ox }} and SkyWater's {{ tox }},
C_ox = {{ cox }}. The silicon only lowers that, because its charge sits some
distance below the oxide.

## The C–V curve

OpenTCAD holds the source, the drain and the body at 0 V and steps the gate
voltage. At each step it solves for the charge on the gate. The **gate
capacitance** is the change of that charge per volt. Divided by the gate's
{{ L }} length, it is per µm² of gate. Its curve against the gate voltage is the
**C–V curve** (Figure 1).

{% figure cv | Gate capacitance against gate voltage. The curve is high at the left, falls to a deep minimum a little above zero volts, and climbs back to near the dashed line marking the oxide capacitance at the right. Three shaded bands mark accumulation on the left, depletion in the middle and inversion on the right. | Figure 1. Gate capacitance of the simulated SKY130 nfet_01v8, per µm² of gate, with the source, drain and body at 0 V. Each point is quasi-static: the solution settles fully at every gate voltage. The dashed line is C_ox from SkyWater's oxide thickness. The shading changes at the flat-band voltage estimated below and at OpenTCAD's threshold voltage. %}

The curve is high at both ends and dips between them:

| Gate voltage | Gate capacitance | Fraction of C_ox |
|---|---|---|
| {{ cv_acc_V }} | {{ cv_acc }} | {{ cv_acc_frac }} |
| {{ cv_min_V }} (minimum) | {{ cv_min }} | {{ cv_min_frac }} |
| {{ cv_inv_V }} | {{ cv_inv }} | {{ cv_inv_frac }} |

## Accumulation, depletion and inversion

The channel is p-type: its free carriers are holes. Which carriers gather at its
surface depends on the gate voltage (Sze & Ng, ch. 4; Taur & Ning, ch. 2):

- **Accumulation** (below about {{ v_fb }}): a negative gate draws extra holes to
  the surface. They sit right under the oxide, so the capacitance
  approaches C_ox.
- **Flat band:** at one gate voltage the surface holds no extra charge and the
  bands are flat.
- **Depletion:** above flat band, the gate pushes the holes away. That leaves a
  layer with no free carriers, holding the fixed negative charge of the boron
  acceptors. The gate's charge now reaches across the oxide and this layer, two
  capacitors in series, so the capacitance falls.
- **Inversion:** further up, the gate draws electrons to the surface. There they
  outnumber the holes, and the surface turns n-type. At first they are few
  (**weak inversion**). Above the threshold voltage, {{ calibrated_vth_elr }}, they
  form a conducting layer right under the oxide (**strong inversion**), and the
  capacitance climbs back.

In the transistor the electrons come from the source and the drain, so they
follow the gate at once. That is why the curve recovers in inversion.

## Flat band and the gate's work function

Even with no voltage applied, the bands under the gate aren't flat. The gate's and
the channel's Fermi levels must line up, and they start in different places:

- In the n+ poly gate the Fermi level sits at the conduction band, {{ ec_minus_ei }}
  above the intrinsic level.
- At the channel surface it sits φ_F = {{ phi_f }} below it
  ([Silicon](silicon-and-carriers.md#the-fermi-level-says-how-strongly-doped-silicon-is)).

Lining them up takes the difference, so the bands are flat at a gate voltage of
about {{ v_fb }} (Taur & Ning, ch. 2). That is the **flat-band voltage**. It
assumes the channel's surface doping all the way down, and no charge in the
oxide. OpenTCAD's gate contact carries the poly's part as a flat-band shift of
{{ vfb }} ([Device physics](../device_physics.md#contacts)).

So at 0 V the surface is already well past flat band, with its holes pushed
away. Figure 1's minimum sits at {{ cv_min_V }}.

## The energy bands

A **band diagram** shows the energies an electron can have against the depth into
the silicon (Sze & Ng, ch. 1). Electrons fill the **valence band** E_v and are free
in the **conduction band** E_c; the gap between them is {{ Eg }} wide. The
intrinsic level E_i sits near the middle. The Fermi level E_F stays flat, because
no current flows through the oxide.

Figure 2 takes the simulation's potential down through the middle of the gate at
four gate voltages.

{% figure bands | Four band diagrams against depth from 0 to 60 nanometres. In accumulation the bands bend up slightly at the surface. In depletion they bend down near the surface. At threshold they bend down further, and in inversion further still, with the conduction band near the dashed Fermi level at the surface. | Figure 2. Energy bands under the middle of the gate of the simulated SKY130 nfet_01v8, from the simulated potential, with the Fermi level at 0. E_c and E_v are E_i plus and minus half the band gap, shifted by the small difference between N_c and N_v. The threshold panel is at OpenTCAD's extracted threshold voltage. %}

The table gives the band bending at the surface and the carriers there. The
bending is how far E_i drops from 100 nm down to the surface: positive when the
bands bend down, negative when they bend up.

| Region | Gate voltage | Band bending | Electrons at the surface | Holes at the surface |
|---|---|---|---|---|
| Accumulation | {{ band_accumulation_V }} | {{ band_accumulation_bend }} | {{ band_accumulation_n }} | {{ band_accumulation_p }} |
| Depletion | {{ band_depletion_V }} | {{ band_depletion_bend }} | {{ band_depletion_n }} | {{ band_depletion_p }} |
| Threshold | {{ band_threshold_V }} | {{ band_threshold_bend }} | {{ band_threshold_n }} | {{ band_threshold_p }} |
| Inversion | {{ band_inversion_V }} | {{ band_inversion_bend }} | {{ band_inversion_n }} | {{ band_inversion_p }} |

The textbook start of strong inversion is a bending of 2φ_F = {{ two_phi_f }}: the
surface is then as n-type as the body is p-type (Taur & Ning, ch. 2). Past it, the
bending hardly grows. Each extra volt on the gate goes into more electrons and
across the oxide, which is why the capacitance returns to near C_ox.

## Where OpenTCAD's results differ

- **An ideal gate.** Real poly-silicon depletes slightly at its oxide interface,
  and the inversion electrons sit a little below the surface (a quantum effect).
  Both lower the capacitance below C_ox in inversion. OpenTCAD models neither, so
  its inversion capacitance is higher than a real device's (Taur & Ning, ch. 2).
- **No oxide or interface charge.** Charge trapped in the oxide or at its
  interface shifts the flat-band voltage. The simulation has none.
- **Quasi-static only.** Each point settles fully. A C–V meter measures at a
  frequency; OpenTCAD's small-signal analysis covers that
  ([Device physics](../device_physics.md)), and this page doesn't use it.
- **Not yet compared with SkyWater.** This C–V curve hasn't been compared with
  the capacitance of SkyWater's model. Only the current has
  ([The transistor turns on](the-transistor.md)).
- **The gate's edges.** The simulation is a 2-D cross-section, so the
  capacitance includes some field from the gate's edges to the source and the
  drain.
