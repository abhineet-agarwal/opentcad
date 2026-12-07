# Glossary

The terms the [How it works](README.md) pages use, in alphabetical order.

## Acceptor

A dopant atom with one outer electron fewer than silicon, such as boron. It takes
an electron from the crystal and leaves a hole. Silicon with acceptors is p-type.
See [Silicon, doping and carriers](silicon-and-carriers.md).

## Accumulation

The state of the gate stack when the gate draws extra majority carriers to the
surface. For the n-type transistor: holes, at a negative gate voltage. See
[The gate](mos-capacitor.md).

## Anneal

Heating the wafer to repair implant damage and let dopants move onto lattice sites.
Dopants also diffuse during it. A **drive-in** is an anneal meant to spread a
dopant deeper. See [How the process builds the transistor](building-the-transistor.md).

## Band gap

The range of energies an electron in a perfect crystal can't have, between the
valence band and the conduction band. For silicon, 1.124 eV in OpenTCAD.

## Body effect

The rise of the threshold voltage when the body is biased below the source. It
depends on the doping under the gate. See [What the calibration
changed](calibration.md).

## Carrier

A free electron or hole: something that can carry current through the crystal.

## C–V curve

The gate capacitance against the gate voltage. See [The gate](mos-capacitor.md).

## Conduction band

The band of energies in which electrons are free to move. Its bottom edge is E_c.

## Depletion

The state of a region that has lost its free carriers, leaving only the fixed
charge of ionized dopants. It forms under the gate above the flat-band voltage,
and on both sides of every p–n junction.

## Donor

A dopant atom with one outer electron more than silicon, such as arsenic or
phosphorus. It gives that electron to the crystal. Silicon with donors is n-type.

## Dopant

An atom of another element placed in the silicon on purpose, to set how many
electrons or holes it has.

## Electron

The negative carrier. A free electron is one in the conduction band.

## Fermi level

The energy at which a state is filled half of the time. In equilibrium it is the
same everywhere in a device. See [Silicon, doping and
carriers](silicon-and-carriers.md#the-fermi-level-says-how-strongly-doped-silicon-is).

## Flat band

The gate voltage at which the silicon surface holds no extra charge and the bands
are flat. See [The gate](mos-capacitor.md#flat-band-and-the-gates-work-function).

## Gate oxide

The thin layer of silicon dioxide between the gate and the channel:
4.148 nm in the SKY130 transistor.

## Hole

The positive carrier: a missing electron in a bond, which neighbouring electrons
can move into.

## Implant

Firing accelerated dopant ions into the wafer. The energy sets the depth and the
dose the number per cm². See [How the process builds the
transistor](building-the-transistor.md#implants-put-dopants-at-a-chosen-depth).

## Intrinsic density

n_i, the density of electrons (and of holes) in pure silicon:
9.65 × 10⁹ cm⁻³ at 300 K in OpenTCAD.

## Inversion

The state of the gate stack when the gate draws enough minority carriers to the
surface that they outnumber the majority carriers there. For the n-type
transistor: electrons, at a positive gate voltage. The inverted layer is the
channel that carries current.

## Junction

Where n-type and p-type silicon meet: the depth at which the donor and acceptor
concentrations are equal.

## Majority and minority carriers

In n-type silicon electrons are the majority carriers and holes the minority; in
p-type silicon the reverse.

## Mobility

How fast a carrier drifts per unit of electric field, in cm²/(V·s). In a
transistor's channel it is lower than in bulk silicon. See [The transistor turns
on](the-transistor.md#above-threshold-mobility).

## Model card

The parameters of a compact transistor model (here BSIM4) that a foundry fits to
its measurements, for circuit simulators such as ngspice. SkyWater's model card is
OpenTCAD's SKY130 reference.

## Oxide capacitance

C_ox, the capacitance per area of the gate oxide alone: 8.32 fF/µm² for the SKY130
transistor.

## Quasi-Fermi level

The Fermi level of electrons or of holes alone, when current flows and the device
is out of equilibrium. Its slope along the channel drives the current.

## Subthreshold swing

The gate voltage needed to raise the current tenfold below threshold, in mV per
decade. Its ideal limit is 59.5 mV/dec at 300 K.

## Thermal voltage

V_t = kT/q, 25.9 mV at 300 K.

## Threshold voltage

The gate voltage at which the transistor turns on, defined by an extraction rule.
See [The transistor turns on](the-transistor.md#the-threshold-voltage).

## Transconductance

gm, the change of drain current per volt of gate voltage.

## Valence band

The band of energies filled by the electrons that hold the crystal's bonds. Its
top edge is E_v.

## Velocity saturation

At high fields a carrier's velocity stops growing with the field and levels off
near 1.02 × 10⁷ cm/s for electrons in silicon. See [The transistor turns
on](the-transistor.md#at-the-supply-voltage-velocity-saturation).

<!-- Generated by tools/gen_explained.py from tools/explained/glossary.md. Edit the template, not this file. -->
