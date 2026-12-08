"""
opentcad.assist.prompt — what the model is told, built from the live
registries so it always matches what the simulation-file checker accepts.

    reference_sheet()   text: fields, units, steps, species, models, analyses
    deck_json_schema()  JSON Schema of a simulation file (for constrained decoding)
    response_schema()   the reply: {deck, assumptions, questions}
    system_prompt()     instructions + reference sheet + example files

The first two live in ``opentcad.io.schema`` and are re-exported here.
"""
from __future__ import annotations

import json

from opentcad.io.deck import example_decks_dir, load_deck
from opentcad.io.schema import _STRING, _record
from opentcad.io.schema import deck_json_schema, reference_sheet  # noqa: F401

_EXAMPLES = example_decks_dir()


def response_schema(deck_schema: dict | None = None) -> dict:
    """The model's reply: the file, the values it chose, and questions."""
    return _record({
        "deck": deck_schema or {"type": "object"},
        "assumptions": {"type": "array", "items": _record(
            {"path": _STRING, "value": {}, "reason": _STRING}, ["path", "reason"])},
        "questions": {"type": "array", "items": _STRING},
    }, ["deck", "assumptions", "questions"])



_INSTRUCTIONS = """\
You write OpenTCAD simulation files: JSON descriptions of a 2-D semiconductor
device cross-section, its process steps, and the simulations to run.

Reply with ONE JSON object: {"deck": <simulation file>, "assumptions": [...],
"questions": [...]}.

Rules:
1. Use the values the user gives, converted to OpenTCAD units.
2. Any value the user did not give is your assumption. List EVERY such value in
   "assumptions" as {"path": "<path in the file>", "value": <value>,
   "reason": "<why this value>"}. Paths look like structure.layers[1].thickness_um
   or recipe[0].dose_cm2. Choose typical textbook values. Never present a guess
   as the user's value.
3. If the request is too vague, still return your best file and ask what you
   need in "questions".
4. Use only the fields, step names, models and analysis arguments in the
   reference below. Unknown keys are rejected.
5. Geometry: x runs left to right from 0 to width_um; y runs bottom to top.
   Layers are listed bottom first; the first is the substrate. A layer's y
   range is the sum of the thicknesses below it. Regions are rectangles that
   replace the material AND doping under them.
6. MOSFET pattern: p-type body layer, thin SiO2 gate-oxide layer on top, a
   gate contact on the oxide's top surface over the channel, and silicon
   source/drain windows (regions through the oxide, material Si, repeating the
   body doping) with source/drain contacts on top. n+ source/drain come from
   arsenic or phosphorus implants into the windows (window_x_um) followed by an
   anneal. Id-Vg: an iv analysis with anode_contact gate, cathode_contact
   source, hold_contacts {"drain": Vds}, measure_contact drain.
7. When editing an existing file, change only what the user asks for and keep
   everything else identical.
8. OpenTCAD solves Poisson and drift-diffusion in semiconductors, with
   insulators as dielectrics. It has no resistive switching (RRAM, filaments),
   phase change, ferroelectrics, magnetism, tunnelling through insulators or
   metal layers (a metal electrode is a contact on a surface). If the request
   needs any of these, the first entry of "questions" must say which part
   OpenTCAD can't simulate, and the file must not pretend to model it.
9. Layer, region, contact and analysis names must each be unique.
"""


def _example(name: str) -> str:
    d = load_deck(_EXAMPLES / name).to_dict()
    return json.dumps(d, separators=(",", ":"))


def system_prompt() -> str:
    parts = [_INSTRUCTIONS, "REFERENCE\n" + reference_sheet()]
    for name in ("pn_diode.yaml", "nmos_implanted.yaml"):
        path = _EXAMPLES / name
        if path.exists():
            parts.append(f"EXAMPLE FILE ({name}):\n{_example(name)}")
    return "\n\n".join(parts)
