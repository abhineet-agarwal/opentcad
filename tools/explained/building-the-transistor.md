# How the process builds the transistor

How does a wafer of lightly doped silicon become a transistor with a source, a
drain and a channel? This page answers that for the simulated SKY130
`nfet_01v8`, for a reader who has read [Silicon, doping and
carriers](silicon-and-carriers.md). It covers the doping steps and the doping
they leave. It leaves out how the gate then controls the channel; [The
gate](mos-capacitor.md) covers that.

## The parts of the transistor

The simulated transistor is a {{ width }} wide cross-section through the device
(Figure 1):

- **The body:** p-type silicon, {{ body_depth }} deep in the simulation.
- **The source and the drain:** two n-type regions at the surface, {{ W_sd }} wide
  each. Current flows between them.
- **The channel:** the {{ L }} of p-type surface between them, under the gate.
- **The gate oxide:** {{ tox }} of silicon dioxide on the channel.
- **The gate:** n-type poly-silicon on the oxide. OpenTCAD treats it as an ideal
  conductor with the poly's work function.
- **The contacts:** gate, source, drain, and the bottom of the body.

## The process steps

The table lists every step, in order, and where each number comes from. SkyWater
publishes the oxide thickness, the well profile and the junction depth. It doesn't
publish the implants that make them, so OpenTCAD uses stand-ins.

| Step | What it does | Numbers | Where they come from |
|---|---|---|---|
| Starting wafer | p-type body | boron {{ bg_na }} | SkyWater's design criteria (NWBCONC) |
| Gate oxide | insulates the gate | {{ tox }} | SkyWater's model card (`toxe`) |
| Threshold implant | boron near the surface sets the threshold | {{ vt_energy }}, {{ vt_dose }} | fitted ([calibration](calibration.md)) |
| Drive-in | spreads that boron deeper | {{ vt_drive_s }} at {{ vt_drive_C }} | fitted |
| Source/drain implant | arsenic through two windows | {{ sd_energy }}, {{ sd_dose }} | dose: a stand-in; energy: chosen to put the junction at SkyWater's depth |
| Anneal | repairs the crystal and moves the dopants | {{ anneal_s }} at {{ anneal_C }} | a stand-in |
| p-well | the boron well the transistor sits in | peak {{ pwell_peak }} at {{ pwell_depth }} | SkyWater's design criteria (PWPCONC, PWPCOORD, PWYCHAR) |

The p-well is written onto the mesh as SkyWater's published profile, not
simulated, after the other steps. In a real process the well is made first
([SKY130 inputs](https://github.com/abhineet-agarwal/opentcad/blob/main/validation/sky130/README.md#inputs)).

## Implants put dopants at a chosen depth

An **ion implanter** accelerates dopant ions and fires them into the wafer. Each
ion loses its energy in collisions and stops. The stopping depths of many ions
form a peak: its depth is the **projected range** and its width the
**straggle**. Both grow with the energy (Plummer, ch. 8). The **dose** is the
number of ions per square centimetre of wafer.

OpenTCAD draws each implant's depth profile from tables of its moments
(range, straggle, skewness, kurtosis), as a Pearson distribution
([Process simulation](../process.md#implant)). The arsenic implant at
{{ sd_energy }} lands its peak near the surface: the source reaches
{{ nd_sd_peak }}.

## Anneals move the dopants

Implanted ions sit between the silicon atoms and have damaged the crystal. Heat
lets the crystal repair and the dopants move onto lattice sites, where they act as
donors or acceptors. At the same temperatures the dopants also **diffuse**: they
spread from high concentration to low (Plummer, ch. 7). The longer and hotter the
anneal, the further they spread.

OpenTCAD solves the diffusion equation on the silicon of the mesh, with each
dopant's diffusivity at the anneal temperature ([Process
simulation](../process.md#anneal)). The threshold implant's drive-in of
{{ vt_drive_s }} at {{ vt_drive_C }} is what spreads its boron below the surface.

## The doping the process leaves

{% figure doping-map | Map of net doping in the silicon cross-section. Two red n-type regions at the top left and top right are the source and the drain; the rest is blue p-type, darkest in a band at the surface and in a deeper band, the p-well. A black line marks the junction around each red region. A bar above the middle marks the gate. | Figure 1. Net doping of the simulated SKY130 nfet_01v8 after every process step: red is n-type, blue p-type, gray near zero. The black line is the p–n junction. The implants, anneals and p-well are those of the table above, on a mesh with {{ mesh }} bulk elements. %}

Figure 2 cuts down through the middle of the gate and through the source.

{% figure doping-cuts | Two plots of concentration against depth on a log axis. Left, under the gate: boron high at the surface, falling to a dip, then rising again to the deeper p-well peak. Right, through the source: arsenic high at the surface, falling steeply to cross the boron at a dashed line marked junction. | Figure 2. Acceptors and donors with depth, under the middle of the gate (left) and through the source (right), from the simulation of Figure 1. The dashed line is the source junction. %}

- **Under the gate** the boron is {{ na_surface }} at the surface, from the
  threshold implant. Deeper, the p-well peaks near {{ pwell_depth }}.
- **Through the source** the arsenic outnumbers the boron down to the
  **junction**, where the two are equal. Below it the silicon is p-type again.

The junction sits {{ xj }} below the surface. SkyWater's design criteria give
{{ xj_target }} (JCTD), so the simulation is {{ xj_err }} off. That is by design:
the arsenic energy was chosen to land there.

## Where a p–n junction stops conducting

Where the n-type source meets the p-type body, electrons spread into the p side
and holes into the n side, and meet and cancel. That leaves a thin layer on each
side with almost no free carriers, only the fixed charge of the ionized dopants:
the **depletion region**. Its charge sets up a field that stops further spreading
(Sze & Ng, ch. 2). With the source and the drain at the same voltage as the body,
no current crosses either junction. The channel has to be turned on by the gate.

## The mesh

The simulation solves its equations on a mesh of {{ n_nodes }} nodes, with
{{ mesh }} elements in the bulk. Under the gate oxide there are thin rows of elements,
starting at {{ mesh_interface }}, because the electrons sit within a few nanometres of the
interface. The doping and the solution are known at the nodes.

## Where OpenTCAD's results differ

- **Stand-in implants.** SkyWater doesn't publish its implants. The threshold
  implant and its drive-in are fitted so the threshold and body effect match
  SkyWater's model ([calibration](calibration.md)). They reproduce those, not
  SkyWater's real profile.
- **Parts left out.** The real transistor has pocket implants, lightly doped
  source/drain extensions, trench isolation and silicide. The simulation has
  none of them, which is why it is compared at {{ L }}, where they matter least.
- **Doped contacts.** The silicon right under the source and drain contacts is given
  extra donors, in place of the silicided contact. The implanted arsenic alone peaks too deep
  for a good contact.
- **The oxide is drawn, not grown.** It is a {{ tox }} layer from the start, so
  the oxidation step's effect on the dopants is left out.
- **Intrinsic diffusion.** The anneals use intrinsic diffusivities. Where the
  doping is above n_i at the anneal temperature, as in the source and the drain,
  diffusion is faster in reality (Plummer, ch. 7). OpenTCAD's `fair` model
  covers that; the SKY130 recipe doesn't use it.
- **The p-well is written, not simulated.** It is SkyWater's published profile,
  added after the recipe.
