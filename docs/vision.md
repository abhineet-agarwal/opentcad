# Vision

**OpenTCAD should become the one place anyone goes to simulate semiconductors
and materials, and it should get better each time someone adds to it.**

Anyone should be able to add a material, a physics model, a process step, a piece
of equipment or a set of measurements by describing it to an LLM. What they add is
checked, keeps its source, and stays in the software for the next simulation.

This page says what that means, how much of it exists, and the rules it has to
follow. The [roadmap](https://github.com/abhineet-agarwal/opentcad/blob/main/PHASES.md)
has the milestones, and [Open materials platform](open_materials_platform.md) the
detailed design.

{% hint style="info" %}
**Not built yet.** Today an LLM can *use* OpenTCAD: write, check and run
simulations ([Agents and MCP](agents.md)). It has no tools for *adding* to
OpenTCAD. That is [Phase 5](https://github.com/abhineet-agarwal/opentcad/blob/main/PHASES.md#phase-5--add-anything-by-conversation)
of the roadmap.
{% endhint %}

## Why

Much of what a simulation needs is scattered: a permittivity in one paper, a mobility
fit in another, an etch rate in a lab notebook, a calibration on someone's laptop.
Each person who needs a value finds it again, and what they learn is lost when
they finish.

If adding knowledge is as easy as describing it, and each addition keeps its
source, that work only has to be done once.

## How adding something should work

1. **Describe it.** "Add HfO₂ as a gate dielectric", "here is my measured C–V
   curve", or "use the mobility equation from this paper". You can give the source,
   or ask the LLM to find one.
2. **See a draft.** It shows each value with its unit, its source and the passage
   it came from. What you said, what the source says and what the LLM assumed are
   kept apart. Missing details become questions.
3. **OpenTCAD checks it.** Units, required fields, name clashes and a small test
   simulation. These checks are ordinary code; the LLM doesn't mark its own work.
4. **You accept it.** Nothing is saved to the library until you do.
5. **It stays.** It becomes a revision in your library that every later simulation
   can use. Each run that uses it lists it, with its source and how well tested it is.
6. **You can share it.** If you choose to, you propose it to the shared library,
   where someone reviews it before everyone gets it.

Any LLM that can call tools should be able to do this. The same steps should also
work from the command line and Python, with no LLM at all.

## Where each kind of addition stands

| You want to add | Today | What's missing |
|---|---|---|
| A material | Write a cited YAML file ([how](contributing.md#a-material)); any layer or region can then use it | Adding it by conversation |
| A dopant | Write two YAML tables ([how](contributing.md#a-dopant-species)) | Adding it by conversation |
| A physics model | Write a Python class ([Plugins](plugins.md#physics-models)) | Models written as an equation and cited parameters, with no Python |
| A process step, analysis or metric | Write Python ([Plugins](plugins.md)) | A safe way to accept code from others |
| Equipment, products, lots, process flows | Import a file into the [private catalog](catalog.md), or have a local model draft the records for you to review | Simulating a flow from the catalog |
| Measurements and calibration | Write a fitting script ([Calibration](calibration.md)) | Adding a measured curve and refitting from a conversation |

Two gaps affect every row:

- **Additions don't stay by themselves.** A data folder registered from Python lasts
  for that session, unless it is packaged as a plugin. There is no library that
  loads by itself each time.
- **There is no shared library.** An addition reaches other people only as a plugin
  they install or a change to this repository.

## The rules

An easy way to add things is also an easy way to add wrong things, and one bad
value affects every simulation that uses it. So:

- **Every value keeps its source.** If no source is known, OpenTCAD says so; it never
  invents one. This already works ([Sources and provenance](provenance.md)).
- **How well tested something is stays visible.** An addition starts as a draft and
  can later be labelled as checked, calibrated or independently validated. Each
  label comes with its evidence and the conditions it holds for.
- **Nothing is overwritten.** A change is a new revision, so old results can still
  be reproduced. Conflicting values from two papers can both be kept.
- **Private unless you share.** OpenTCAD itself uploads nothing, and sharing is a separate
  step that you take. A hosted LLM does see what you tell it; for confidential
  process data, use a [local model](assistant.md).
- **Data before code.** Additions should be data wherever possible, because data can
  be checked without running it. Code from other people runs only if you install it.
- **It says no when it can't.** If OpenTCAD doesn't have the physics for a request, it
  says what is missing. It doesn't quietly simulate something simpler.

## What "anything" means

A new material file gives OpenTCAD new numbers, not new physics. Today it solves
Poisson and drift–diffusion on 2-D cross-sections. A new gate dielectric needs
only data. A GaN transistor also needs polarization and heterojunctions, and a
resistive memory needs filament physics. No amount of data adds those.

So OpenTCAD grows in two ways: the library grows with each addition, and its physics
grows as people add models and connect other solvers. Each solver should state what
it can and can't do, so that a request goes to one that fits or is refused with a
reason.

## Helping

The first piece is adding a material by conversation, from start to finish. The
[roadmap](https://github.com/abhineet-agarwal/opentcad/blob/main/PHASES.md#phase-5--add-anything-by-conversation)
splits it into steps, and [Contributing](contributing.md) covers how to
work on the code. Adding cited materials by hand already helps, because those files
will be the start of the library.
