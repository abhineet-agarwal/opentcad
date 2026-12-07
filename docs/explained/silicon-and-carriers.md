# Silicon, doping and carriers

What carries current in silicon, and how does doping change it? This page answers
that for a reader who knows basic circuits and some chemistry. It uses the doping
of the SKY130 transistor that the [How it works](README.md) pages follow. It leaves
out how the doping gets there; [How the process builds the
transistor](building-the-transistor.md) covers that.

## Pure silicon holds almost no free carriers

Each silicon atom shares its four outer electrons with four neighbours. Those
bonds hold the electrons in place, so a perfect crystal at absolute zero carries no
current (Sze & Ng, ch. 1).

Heat breaks a few bonds. Each broken bond frees an **electron**, which can move
through the crystal. It also leaves a **hole**: a missing electron, which a
neighbouring bond's electron can step into. A hole moves like a positive charge.
Electrons and holes are the two kinds of **carrier**.

At 300 K, pure silicon's density of free electrons is 9.65 × 10⁹ cm⁻³, and its density
of holes the same. That number is the **intrinsic density**, n_i. Silicon's own
atom density is about 5.0 × 10²² cm⁻³, so only a tiny fraction of the bonds are
broken. OpenTCAD's n_i comes from silicon's material file,
which cites Altermatt et al. (2003) for it
([`Si.yaml`](https://github.com/abhineet-agarwal/opentcad/blob/main/opentcad/materials/params/Si.yaml)).

## Dopants set how many carriers there are

A **dopant** is an atom of another element put into the crystal on purpose
(Sze & Ng, ch. 1).

- **Donors** (arsenic, phosphorus) have five outer electrons. Four go into bonds;
  the fifth is free. Silicon full of donors is **n-type**: its carriers are mostly
  electrons.
- **Acceptors** (boron) have three. They take an electron from a neighbouring
  bond, which leaves a hole. Silicon full of acceptors is **p-type**: its carriers
  are mostly holes.

The carrier that the dopants supply is the **majority carrier**. Its density is
about the dopant concentration N. The other kind is the **minority carrier**.

In equilibrium, electrons and holes keep meeting and cancelling, and heat keeps
making new pairs. The two balance when the product of the densities is n_i²
(Sze & Ng, ch. 1):

> n · p = n_i²

So adding acceptors to make more holes leaves fewer electrons. Figure 1 shows the
two densities against N.

<figure><picture><source srcset="images/carriers-dark.png" media="(prefers-color-scheme: dark)"><img src="images/carriers-light.png" alt="Log-log plot of carrier density against dopant concentration from 10^14 to 10^21 per cubic centimetre. The majority-carrier line rises with slope one; the minority-carrier line falls with slope minus one; a dashed horizontal line marks the intrinsic density near 10^10. Dotted markers stand at the body deep below the transistor, the channel surface and the peak of the source."></picture><figcaption><p>Figure 1. Majority and minority carrier densities in silicon at 300 K, from n · p = n_i² with n_i from Si.yaml. The markers are three places in the simulated SKY130 transistor: its body deep below the channel, its channel surface and the peak of its source.</p></figcaption></figure>

The transistor's doping covers a wide range:

| Where | Dopant | Concentration | Majority | Minority |
|---|---|---|---|---|
| Channel surface, under the gate | boron | 8.1 × 10¹⁷ cm⁻³ | holes, about the same | 1.1 × 10² cm⁻³ electrons |
| Source, at its peak | arsenic | 9.5 × 10²⁰ cm⁻³ | electrons, about the same | 9.8 × 10⁻² cm⁻³ holes |

So the channel surface's electron density is only 1.1 × 10² cm⁻³. Yet a
positive gate voltage fills that same surface with electrons
([The gate](mos-capacitor.md)). That swing is how a transistor switches.

## The Fermi level says how strongly doped silicon is

The **Fermi level** is the energy at which a state is filled half of the time
(Sze & Ng, ch. 1). In pure silicon it sits at the middle of the band gap, the
**intrinsic level**. Acceptors pull it down toward the valence band; donors push it
up toward the conduction band. [The gate](mos-capacitor.md#the-energy-bands)
draws the bands.

The distance between the two levels, expressed as a voltage, is

> φ_F = V_t · ln(N / n_i)

where V_t = kT/q = 25.9 mV at 300 K is the **thermal voltage**. At the channel
surface φ_F = 0.472 V. That number returns in the threshold voltage. The
surface turns n-type once the gate bends the bands down by φ_F, and it conducts
well (strong inversion) at about 2φ_F (Taur & Ning, ch. 2).

## What OpenTCAD uses

| Quantity | Value | Where it comes from |
|---|---|---|
| Intrinsic density n_i | 9.65 × 10⁹ cm⁻³ | Altermatt et al. (2003), in `Si.yaml` |
| Conduction-band density of states N_c | 2.86 × 10¹⁹ cm⁻³ | Palankovski (2000), in `Si.yaml` |
| Valence-band density of states N_v | 3.10 × 10¹⁹ cm⁻³ | Green (1990), in `Si.yaml` |
| Band gap | 1.124 eV | Green (1990), in `Si.yaml` |
| Relative permittivity | 11.7 | Sze & Ng (2007), in `Si.yaml` |

`opentcad sources` lists every value a run used, with its source
([Sources and provenance](../provenance.md)).

## Where OpenTCAD's results differ

- **Boltzmann statistics.** The formulas on this page, and the SKY130 runs, count
  carriers with Boltzmann statistics. At the source's 9.5 × 10²⁰ cm⁻³ silicon is
  degenerate: the Fermi level reaches the conduction band, where Boltzmann
  statistics misplace it and n · p = n_i² no longer holds (Sze & Ng, ch. 1). OpenTCAD has Fermi–Dirac statistics as an option
  ([Device physics](../device_physics.md)); the SKY130 runs don't use it.
- **Every dopant counts as ionized.** OpenTCAD has no model of dopants that keep
  their extra electron or hole. In real silicon a fraction of them stays neutral,
  depending on the dopant and its concentration (Sze & Ng, ch. 1).
- **No band-gap narrowing.** Heavy doping shrinks the band gap and raises n_i
  there. OpenTCAD has a model for it; the SKY130 runs leave it off.
- **One temperature.** n_i rises steeply with temperature. These pages are at
  300 K only.

<!-- Generated by tools/gen_explained.py from tools/explained/silicon-and-carriers.md. Edit the template, not this file. -->
