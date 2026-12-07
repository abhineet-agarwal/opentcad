# How it works

These pages explain how a transistor works, and how OpenTCAD simulates one, with
the numbers of one real device. They are for a reader who knows basic circuits
and some chemistry, and has not studied semiconductor physics. Each page says
what it assumes you have read.

The device is a SkyWater SKY130 `nfet_01v8` transistor, {{ L }} long: the device
OpenTCAD calibrates against SkyWater's model
([Validation](../validation.md#sky130-calibration-phase-3)). Every number and every
figure on these pages comes from an OpenTCAD simulation or a committed result
file. [`tools/gen_explained.py`](https://github.com/abhineet-agarwal/opentcad/blob/main/tools/gen_explained.py)
regenerates them, so they change when the simulation does.

## The basics

- [Silicon, doping and carriers](silicon-and-carriers.md): what electrons, holes
  and dopants are, and how many of each this transistor has.

## The device

- [How the process builds the transistor](building-the-transistor.md): the
  implants and anneals that make the source, the drain and the channel, and
  the doping they leave.
- [The gate: accumulation, depletion and inversion](mos-capacitor.md): what
  gathers under the gate as its voltage changes, its capacitance, and its
  energy bands.
- [The transistor turns on](the-transistor.md): threshold voltage,
  subthreshold swing, mobility and on-current, against SkyWater's model.

## The calibration

- [What the SKY130 calibration changed](calibration.md): what was fitted to
  SkyWater's model, why in that order, and what the fit can't fix.

The [glossary](glossary.md) defines every term these pages use.

## Books these pages cite

- **Sze & Ng:** S. M. Sze, K. K. Ng, *Physics of Semiconductor Devices*, 3rd ed.
  (Wiley, 2007). Chapter 1 covers carriers in semiconductors, chapter 2 p–n
  junctions, chapter 4 the MOS capacitor and chapter 6 the MOSFET.
- **Taur & Ning:** Y. Taur, T. H. Ning, *Fundamentals of Modern VLSI Devices*,
  2nd ed. (Cambridge University Press, 2009). Chapter 2 covers basic device
  physics and chapter 3 the MOSFET.
- **Plummer:** J. D. Plummer, M. D. Deal, P. B. Griffin, *Silicon VLSI
  Technology* (Prentice Hall, 2000). Chapter 7 covers dopant diffusion and
  chapter 8 ion implantation.

Values in OpenTCAD's material files cite their own papers; [Sources and
provenance](../provenance.md) explains how to list them.
