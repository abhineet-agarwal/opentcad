"""
opentcad/device/solver.py — DEVSIM device simulation wrapper.

Phase 0: 2D drift-diffusion with constant mobility and SRH recombination.
Takes a MeshField (triangular mesh, cell material_id, point Nd/Na, ContactTag
list) and exposes iv_sweep() for ohmic-contact IV curves.

Units: MeshField is um. DEVSIM coordinates are converted to cm on entry.
Doping stays in cm^-3 throughout.

Equations follow the edge-based Scharfetter-Gummel formulation from DEVSIM's
diode_2d reference example (devsim_data/testing/dio2_element_2d.py); the
element-based flux detour is not needed for Phase 0.
"""
from __future__ import annotations
import warnings
import numpy as np
from scipy.spatial import cKDTree
from ..geometry.formats import Material, MeshField
from ..materials.database import MaterialParams
from .physics import PhysicsConfig

Q_C = 1.602176634e-19   # elementary charge [C]
KB_J = 1.380649e-23     # Boltzmann [J/K]
EPS0_F_CM = 8.8541878128e-14   # vacuum permittivity [F/cm]
T_K_DEFAULT = 300.0


class DeviceSolver:
    """DEVSIM drift-diffusion solver wrapping a MeshField.

    Args:
        meshfield: 2D triangle MeshField with material_id cell data, Nd/Na
                   point data, and ContactTag boundary nodes.
        material_params: Mapping from material display name (e.g. "Silicon")
                         or enum short name (e.g. "SI") to MaterialParams.
        temperature_K: Lattice temperature [K].

    Example:
        solver = DeviceSolver(mf, {"Silicon": load_material("Si")})
        V, I = solver.iv_sweep("anode", "cathode", 0.0, 0.7, 0.05)
    """

    _instance_counter = 0

    def __init__(self, meshfield: MeshField,
                 material_params: dict[str, MaterialParams],
                 temperature_K: float = T_K_DEFAULT,
                 physics: PhysicsConfig | None = None,
                 interface_Qf_C_per_cm2: dict | None = None,
                 interface_Qf_width_um: float = 0.005,
                 ac_terminals: list[str] | None = None):
        """Create a DEVSIM drift-diffusion solver for a MeshField.

        Args:
            meshfield: 2D triangle MeshField.
            material_params: Material display name -> MaterialParams.
            temperature_K: Lattice temperature [K].
            physics: Composable PhysicsConfig (mobility, recombination,
                BGN, statistics). Defaults to Boltzmann + constant
                mobility + SRH, no BGN.
            interface_Qf_C_per_cm2: Optional dict keyed by
                semiconductor REGION name (e.g. ``"SI"``) giving a
                ``(Qf [C/cm²], y_interface [µm])`` tuple that installs
                a fixed sheet charge as a Gaussian-smeared volumetric
                charge in that region. The sheet sits at
                ``y_interface_um`` with the σ configured below. This
                is the PHYSICAL Qf path — complements the compact
                ``flat_band_shift_V`` applied at a gate contact. Signs:
                positive Qf means net-positive ions at the interface,
                which shifts Vfb NEGATIVE (easier to invert for n-MOS).
                Example: ``{"SI": (1e-8, 0.5)}`` installs a sheet of
                1e-8 C/cm² at y = 0.5 µm. Omit or set empty/None to
                disable.
            interface_Qf_width_um: Smearing width σ [um] of the
                Gaussian used to represent the sheet charge as a
                volumetric density. Default 5 nm matches the typical
                mesh resolution; the integrated charge equals Qf
                regardless of σ as long as σ is resolvable by the
                mesh. Narrower σ places all the charge on the
                immediate interface plane; wider σ smears it a few
                nm into the Si side — a realistic physical model for
                process-induced Qf whose actual location sits a few
                lattice spacings from the strict interface anyway.
            ac_terminals: optional list of metal-on-insulator contact
                names to pre-wire for small-signal AC analysis via
                ``ac_sweep``. DEVSIM blocks new circuit nodes once any
                DC solve has run, so AC terminals MUST be declared at
                construction time. Each named contact gets a dedicated
                circuit source whose DC value tracks the normal contact
                bias API; ``ac_sweep`` only bumps its AC amplitude.
                Ohmic/Schottky contacts are rejected here to keep the
                contract honest — see ac_sweep's NotImplementedError
                message for the follow-up.
        """
        self.mf = meshfield
        self.mat_params = material_params
        self.T = float(temperature_K)
        self.physics = physics if physics is not None else PhysicsConfig()
        self.interface_Qf = dict(interface_Qf_C_per_cm2 or {})
        self.interface_Qf_width_um = float(interface_Qf_width_um)
        self.ac_terminals: list[str] = list(ac_terminals or [])
        base = meshfield.metadata.get("structure_name", "device")
        # DEVSIM keeps global mesh/device state — disambiguate per instance.
        DeviceSolver._instance_counter += 1
        suffix = DeviceSolver._instance_counter
        self._device_name = f"{base}_{suffix}"
        self._mesh_name = f"{base}_{suffix}_mesh"
        self._initialized = False
        self._equilibrated_once = False
        self._contact_bias: dict[str, float] = {}      # last bias set per contact [V]
        self._solved_bias: dict[str, float] = {}       # biases of the last DC solution [V]
        self._contact_regions: dict[str, str] = {}     # contact name -> region name
        self._region_materials: dict[str, Material] = {}   # region name -> Material
        self._region_is_insulator: dict[str, bool] = {}    # region name -> insulator?
        self._interfaces: list[tuple[str, str, str]] = []  # (if_name, r0, r1)
        # AC wiring state (populated in initialize(), consumed by ac_sweep
        # and _set_contact_voltage): contact → (circuit_node, src_name).
        self._ac_wiring: dict[str, tuple[str, str]] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def initialize(self) -> None:
        """Build the DEVSIM device + equations. Idempotent per instance."""
        if self._initialized:
            return
        try:
            import devsim as ds
        except ImportError as e:
            raise ImportError(
                "DEVSIM is not installed. Install with: pip install devsim"
            ) from e
        self._ds = ds
        self._convert_meshfield()
        self._setup_equations()
        # AC circuit nodes MUST be added before any DC solve runs —
        # DEVSIM locks out add_circuit_node once an analysis has
        # happened (process-global gate). Wire them here, after the
        # equations are built but before solve_equilibrium.
        for terminal in self.ac_terminals:
            self._wire_ac_source_init(terminal)
        self._initialized = True

    def solve_equilibrium(self) -> None:
        """Warm-start with Poisson-only then switch to coupled DD solve.

        With a prescribed optical generation field this returns an illuminated
        steady state at the current contact biases, NOT thermal equilibrium.
        """
        if not self._initialized:
            self.initialize()
        ds = self._ds
        # Initialise Electrons/Holes from the intrinsic guess (populated by
        # the Poisson-only solve below) before switching to the coupled system.
        # First: solve Poisson only. The IntrinsicCharge node_model is the
        # residual; PotentialEquation in "potential-only" mode uses it.
        # Insulator regions already have a Poisson-only equation set in
        # _build_insulator_potential — leave them alone.
        for region in self._region_materials:
            if self._region_is_insulator.get(region, False):
                continue
            ds.equation(device=self._device_name, region=region,
                        name="PotentialEquation", variable_name="Potential",
                        node_model="PotentialIntrinsicNodeCharge",
                        edge_model="PotentialEdgeFlux",
                        variable_update="log_damp")
        ds.solve(type="dc", absolute_error=1.0, relative_error=1e-12,
                 maximum_iterations=30)

        # Seed carrier densities from the equilibrium potential, then rebuild
        # PotentialEquation with the full DD node charge and couple in the
        # continuity equations. Insulator regions stay Poisson-only.
        for region in self._region_materials:
            if self._region_is_insulator.get(region, False):
                continue
            ds.set_node_values(device=self._device_name, region=region,
                               name="Electrons", init_from="IntrinsicElectrons")
            ds.set_node_values(device=self._device_name, region=region,
                               name="Holes", init_from="IntrinsicHoles")
        # Attach mobility AFTER carriers are seeded — Klaassen needs sane
        # Electrons/Holes values when its node models are first evaluated.
        self._attach_mobility_models()
        for region in self._region_materials:
            if self._region_is_insulator.get(region, False):
                continue
            ds.equation(device=self._device_name, region=region,
                        name="PotentialEquation", variable_name="Potential",
                        node_model="PotentialNodeCharge",
                        edge_model="PotentialEdgeFlux",
                        variable_update="log_damp")
            self._build_continuity_equations(region)
        for contact in self._contact_regions:
            r = self._contact_regions[contact]
            if self._region_is_insulator.get(r, False):
                continue
            self._build_contact_dd_equations(contact)

        # Unstructured triangle meshes can't reach 1e-10 relative; UMFPACK
        # precision saturates around 1e-9. 1e-7 gives 7-digit residual which
        # is far below any current magnitude of physical interest.
        ds.solve(type="dc", absolute_error=1e10, relative_error=1e-7,
                 maximum_iterations=50)
        # Later analyses on this solver skip the staged Poisson→DD setup
        # and just ramp the biases back to 0 V (_start_from_zero_bias).
        self._equilibrated_once = True
        self._solved_bias = dict(self._contact_bias)

    def _start_from_zero_bias(self) -> None:
        """Bring every contact to 0 V before an analysis.

        The first call runs the staged ``solve_equilibrium``. Later calls
        ramp each biased contact back to 0 V in ≤ 50 mV steps from the
        previous operating point, so analyses can be chained on one solver
        (re-running the Poisson-only stage from a biased state does not
        converge).
        """
        if not self._equilibrated_once:
            self.solve_equilibrium()
            return
        biased = {c: v for c, v in self._contact_bias.items() if v != 0.0}
        if not biased:
            return
        n = max(1, int(np.ceil(max(abs(v) for v in biased.values()) / 0.05)))
        for k in range(n - 1, -1, -1):
            for c, v in biased.items():
                self._set_contact_voltage(c, v * k / n)
            self._solve_dc()

    def cv_sweep(self, terminal: str, reference: str,
                 v_start: float, v_end: float, v_step: float
                 ) -> tuple[list[float], list[float]]:
        """Quasi-static CV sweep on `terminal` vs `reference` (held at 0V).

        For each Vg in [v_start, v_end], solve DC and query the total
        charge stored at `terminal` via DEVSIM's get_contact_charge.
        Capacitance C(V) is then dQ/dV computed by central differences:
            C(V_i) = (Q(V_{i+1}) - Q(V_{i-1})) / (V_{i+1} - V_{i-1}).

        Returns (voltages, C_values). Units of C follow DEVSIM's 2-D
        integration: F/cm of out-of-plane depth.

        Notes:
        - Requires `terminal` to be a metal-on-insulator (gate) contact,
          on which we register PotentialEdgeFlux as the edge_charge_model.
        - The result is quasi-static (the DC-diff limit) — equivalent to
          measured LF CV. For HF CV where minority carriers can't follow,
          use ``ac_sweep`` (small-signal, requires declaring the gate in
          ``ac_terminals=[...]`` at solver construction).
        """
        if not self._initialized:
            self.initialize()
        self._start_from_zero_bias()
        self._set_contact_voltage(reference, 0.0)

        voltages = np.arange(v_start, v_end + v_step / 2, v_step)

        # Ramp from equilibrium (V=0) to voltages[0] in small steps so
        # Newton doesn't have to swallow a large first jump (crucial in
        # MOS-cap accumulation/inversion where a sudden 1-2V step blows
        # convergence). 50 mV steps are conservative but robust.
        ramp_step = min(0.05, abs(v_step))
        if abs(voltages[0]) > 1e-9:
            pre_ramp = np.sign(voltages[0]) * np.arange(
                ramp_step, abs(voltages[0]) + ramp_step / 2, ramp_step)
            for v in pre_ramp:
                self._set_contact_voltage(terminal, float(v))
                self._solve_dc()

        charges: list[float] = []
        for v in voltages:
            self._set_contact_voltage(terminal, float(v))
            self._solve_dc()
            charges.append(self._integrated_semiconductor_charge())

        # Q_gate = -Q_semi (charge conservation on the isolated device).
        Q = -np.asarray(charges)
        C = np.gradient(Q, voltages)     # central diff, edge-safe
        return voltages.tolist(), C.tolist()

    def _integrated_semiconductor_charge(self) -> float:
        """Return sum over every semi region of q * integral((p - n +
        N_d - N_a) dV). By charge conservation on an isolated device
        this equals -Q_stored_on_the_biasing_contacts."""
        ds = self._ds
        Q_total = 0.0
        for region, is_ins in self._region_is_insulator.items():
            if is_ins:
                continue
            vol = np.asarray(ds.get_node_model_values(
                device=self._device_name, region=region, name="NodeVolume"))
            n  = np.asarray(ds.get_node_model_values(
                device=self._device_name, region=region, name="Electrons"))
            p  = np.asarray(ds.get_node_model_values(
                device=self._device_name, region=region, name="Holes"))
            Nd = np.asarray(ds.get_node_model_values(
                device=self._device_name, region=region, name="Donors"))
            Na = np.asarray(ds.get_node_model_values(
                device=self._device_name, region=region, name="Acceptors"))
            rho = p - n + Nd - Na
            Q_total += Q_C * float((rho * vol).sum())
        return Q_total

    def iv_sweep(self, anode_contact: str, cathode_contact: str,
                 v_start: float, v_end: float, v_step: float,
                 hold_contacts: dict[str, float] | None = None,
                 measure_contact: str | None = None,
                 ) -> tuple[list[float], list[float]]:
        """Ramp `anode_contact` from v_start to v_end, holding cathode at 0V.

        Returns (voltages, currents). Current is total (electron+hole) at
        `measure_contact` in A/cm of out-of-plane length. Use
        ``opentcad.device.optical.current_from_2d`` for physical Amps.

        Args:
            anode_contact: contact whose voltage is ramped.
            cathode_contact: reference contact, held at 0 V.
            hold_contacts: {name: voltage} of other contacts to hold at a
                nonzero DC bias — e.g. `{"drain": 0.05}` for a MOSFET
                Id-Vgs sweep at Vds = 50 mV. Each is ramped from 0 up to
                its target in ~50 mV steps before the main sweep begins.
            measure_contact: contact to read current from. Defaults to
                `anode_contact` (the classic diode / two-terminal case).
                For an NMOS Id-Vgs sweep, set to the drain.
        """
        if not self._initialized:
            self.initialize()
        self._start_from_zero_bias()
        self._set_contact_voltage(cathode_contact, 0.0)

        # Ramp any pre-held contacts to their target bias smoothly so
        # Newton doesn't get a step change on top of equilibrium.
        holds = dict(hold_contacts or {})
        for name, target in holds.items():
            if target == 0.0:
                self._set_contact_voltage(name, 0.0)
                continue
            n_steps = max(1, int(abs(target) / 0.05))
            for step_v in np.linspace(0.0, float(target), n_steps + 1)[1:]:
                self._set_contact_voltage(name, float(step_v))
                self._solve_dc()

        measure = measure_contact or anode_contact
        voltages = np.arange(v_start, v_end + v_step / 2, v_step)
        currents: list[float] = []
        for v in voltages:
            self._set_contact_voltage(anode_contact, float(v))
            self._solve_dc()
            currents.append(self._get_contact_current(measure))
        return voltages.tolist(), currents

    def transient_sweep(self,
                         bias_schedule,
                         times,
                         *,
                         measure_contacts=None,
                         integrator: str = "bdf1",
                         charge_error: float = 0.5,
                         ) -> "tuple[list[float], dict[str, list[float]]]":
        """Transient DC sweep. Step through *times* applying *bias_schedule*.

        Returns ``(times_list, {contact: current_history_A_per_cm})``.

        Args:
            bias_schedule: mapping ``{contact_name: f(t)}`` or
                ``{contact_name: array-like}`` giving the contact voltage
                at each sample time. Callables are evaluated at every
                step; arrays must have the same length as ``times``.
                Contacts not in the dict stay at their current bias.
            times: 1D array of absolute time points (s). The first entry
                is treated as the initial condition (no transient solve
                taken; biases are applied + DC-resolved as a settled
                starting state). Each subsequent entry drives one
                transient solve with ``tdelta = t[i] - t[i-1]``.
            measure_contacts: list of contacts whose currents to record;
                defaults to every contact on the MeshField.
            integrator: DEVSIM transient type — one of
                ``"bdf1"`` (first-order implicit, default; damped),
                ``"bdf2"`` (second-order, better accuracy, less damped),
                ``"tr"``   (trapezoidal, second-order, undamped).
            charge_error: tolerance on the relative difference between
                BDF projected charge and the Newton-solved charge at
                each step. **Convergence** knob, not accuracy — DEVSIM
                refuses to label a step converged while this ratio is
                above the threshold. Default 0.5 (50 %) survives
                turn-on ramps where each dt adds a factor of e to the
                current; tighten (0.05 or 0.01) for small-signal /
                near-steady runs where Newton converges tightly from
                the BDF projection.

        Step-response example:
            # Gate steps from 0 -> 1 V at t = 0, settle for 10 ns.
            import numpy as np
            times = np.linspace(0, 10e-9, 101)
            V_gate = np.where(times > 0, 1.0, 0.0)
            t, I = solver.transient_sweep({"gate": V_gate}, times,
                                           measure_contacts=["drain"])

        Caveats:
          * The initial condition at ``times[0]`` is a DC solve at the
            prescribed biases, not an arbitrary user-provided state.
          * BDF1 adds numerical damping; BDF2/TR are preferred for
            ringing-sensitive measurements. Try BDF2 first if a result
            looks over-damped.
          * Junction capacitance from carrier-storage is represented
            (NCharge, PCharge time terms exist). External wiring
            parasitics are not — add them via DEVSIM's circuit layer.
        """
        if not self._initialized:
            self.initialize()

        valid = {"bdf1", "bdf2", "tr"}
        if integrator not in valid:
            raise ValueError(
                f"integrator must be one of {sorted(valid)} (got "
                f"{integrator!r})")

        times = np.asarray(times, dtype=float)
        if times.ndim != 1 or len(times) < 2:
            raise ValueError("times must be 1D with at least 2 points")
        if np.any(np.diff(times) <= 0):
            raise ValueError("times must be strictly increasing")

        # Resolve the bias schedule — a dict of contact → array(len=N).
        resolved: dict[str, np.ndarray] = {}
        for contact, f in (bias_schedule or {}).items():
            if callable(f):
                vals = np.array([float(f(t)) for t in times], dtype=float)
            else:
                vals = np.asarray(f, dtype=float)
                if vals.shape != times.shape:
                    raise ValueError(
                        f"bias_schedule[{contact!r}] has shape {vals.shape}, "
                        f"expected {times.shape}")
            resolved[contact] = vals

        # Initial condition: equilibrium, then settle at the prescribed
        # t[0] biases via DC solve. Follow with one `transient_dc` to
        # initialise DEVSIM's time-data machinery; without this, the
        # first BDF1/2/TR step raises "missing time data".
        self._start_from_zero_bias()
        for contact, vals in resolved.items():
            self._set_contact_voltage(contact, float(vals[0]))
        self._solve_dc()
        self._ds.solve(type="transient_dc", absolute_error=1e10,
                       relative_error=1e-5, maximum_iterations=50)

        measure = list(measure_contacts or
                        [c.name for c in self.mf.contacts])
        currents: dict[str, list[float]] = {c: [] for c in measure}
        for c in measure:
            currents[c].append(self._get_contact_current(c))

        # Transient loop — BDF1/2/TR step at each tdelta.
        # charge_error must be > 0 or DEVSIM reports "converged: False"
        # regardless of equation residuals (default charge_error = 0
        # means "the check never passes"). The 0.5 default survives
        # exponential turn-on where current gains ~e per step; tighten
        # for small-signal work.
        tname = f"transient_{integrator}"
        for i in range(1, len(times)):
            dt = float(times[i] - times[i - 1])
            for contact, vals in resolved.items():
                self._set_contact_voltage(contact, float(vals[i]))
            self._ds.solve(type=tname, absolute_error=1e10,
                           relative_error=1e-5,
                           charge_error=float(charge_error),
                           maximum_iterations=50, tdelta=dt)
            self._solved_bias = dict(self._contact_bias)
            for c in measure:
                currents[c].append(self._get_contact_current(c))

        return times.tolist(), currents

    # ------------------------------------------------------------------
    # Small-signal AC
    # ------------------------------------------------------------------
    def ac_sweep(self,
                 terminal: str,
                 reference: str,
                 frequencies,
                 *,
                 dc_bias: float = 0.0,
                 ) -> "tuple[list[float], list[complex]]":
        """Small-signal AC analysis — complex admittance Y(f) at *terminal*.

        ``terminal`` must have been named in ``ac_terminals=[...]`` at
        ``DeviceSolver`` construction time — DEVSIM blocks adding circuit
        nodes once any DC analysis has run (process-global gate), so the
        AC scaffold is built in ``initialize``, before the first solve.

        Procedure:
          1. Equilibrium → ramp ``reference`` to 0 V and ``terminal`` to
             ``dc_bias`` in ≤ 50 mV steps (``circuit_alter`` on the pre-
             wired V source carries the DC through to the KCL).
          2. For every frequency f: ``ds.solve(type="ac", frequency=f)``.
             Read the real & imag branch currents of the V source from
             circuit node ``V_<terminal>_src__<device>.I`` (DEVSIM
             auto-creates the ``.I`` node for voltage sources).
             Admittance:

                Y(f) = -I_V1(f) / V_ac     with V_ac = 1 V

             so ``Y_real = -V1.I_real`` and ``Y_imag = -V1.I_imag``.
             Convert to capacitance / conductance by
             ``C(f) = Im(Y(f)) / (2πf)`` and ``G(f) = Re(Y(f))``.

        Returns:
            ``(freqs, Y)`` where ``freqs`` is a ``list[float]`` and ``Y`` a
            ``list[complex]`` in Siemens per cm of out-of-plane depth
            (matching the 2-D integration convention used elsewhere).

        Scope:
            Supports metal-on-insulator (MOS gate) terminals — the
            HF-CV case this method was built for. Ohmic/Schottky
            semiconductor terminals need the Electron/HoleContinuity
            flux also routed into the same circuit node; that
            extension raises NotImplementedError explicitly.

        Caveats:
          * The acreal=1 V AC amplitude is the DEVSIM small-signal
            convention — the returned Y(f) is independent of it.
          * ``_set_contact_voltage`` on an AC-wired contact routes
            through ``circuit_alter`` on the pre-wired source; any
            subsequent iv_/cv_/transient sweep that drives this contact
            still works, driven through the same path.
        """
        if not self._initialized:
            self.initialize()

        freqs = np.asarray(frequencies, dtype=float)
        if freqs.ndim != 1 or len(freqs) < 1:
            raise ValueError("frequencies must be a 1D array with ≥ 1 point")
        if np.any(freqs <= 0):
            raise ValueError("frequencies must all be > 0 Hz")

        if terminal not in self._contact_regions:
            raise KeyError(f"Unknown terminal contact: {terminal!r}")
        if reference not in self._contact_regions:
            raise KeyError(f"Unknown reference contact: {reference!r}")

        region = self._contact_regions[terminal]
        if not self._region_is_insulator.get(region, False):
            raise NotImplementedError(
                f"ac_sweep currently supports only metal-on-insulator "
                f"(MOS gate) terminals; '{terminal}' sits on semiconductor "
                f"region '{region}'. An ohmic/Schottky AC path requires "
                f"routing the Electron/HoleContinuityEquation currents "
                f"into the circuit node as well — follow-up work.")

        if terminal not in self._ac_wiring:
            raise RuntimeError(
                f"'{terminal}' was not declared in ac_terminals at "
                f"DeviceSolver construction. DEVSIM forbids adding "
                f"circuit nodes once an analysis has run; recreate the "
                f"solver with ac_terminals=['{terminal}', ...].")

        # Start from 0 V on every contact, so a second ac_sweep (or any
        # earlier analysis) on the same solver doesn't leak its operating
        # point into this one.
        self._start_from_zero_bias()

        # Ramp DC: reference to 0, terminal to dc_bias in 50 mV steps.
        self._set_contact_voltage(reference, 0.0)
        ramp_step = 0.05
        if abs(dc_bias) > 1e-9:
            pre = np.sign(dc_bias) * np.arange(
                ramp_step, abs(dc_bias) + ramp_step / 2, ramp_step)
            for v in pre:
                self._set_contact_voltage(terminal, float(v))
                self._solve_dc()
        self._set_contact_voltage(terminal, float(dc_bias))
        self._solve_dc()

        ds = self._ds
        _, src_name = self._ac_wiring[terminal]
        src_i_node = f"{src_name}.I"

        Y: list[complex] = []
        for f in freqs:
            ds.solve(type="ac", frequency=float(f))
            i_re = ds.get_circuit_node_value(solution="ssac_real",
                                             node=src_i_node)
            i_im = ds.get_circuit_node_value(solution="ssac_imag",
                                             node=src_i_node)
            # V_ac = 1 V (acreal=1); current flowing INTO the source
            # is V1.I, so current OUT to the device = -V1.I.
            # Y = I_device / V_ac = -V1.I.
            Y.append(complex(-i_re, -i_im))

        return freqs.tolist(), Y

    def _wire_ac_source_init(self, terminal: str) -> None:
        """Pre-wire a circuit AC source at *terminal*. Called by
        ``initialize`` BEFORE any solve. Adds a circuit node + a
        ``V_<terminal>_src__<device>`` voltage source (acreal=1) and
        rewrites the contact's PotentialEquation with ``circuit_node=``
        so DEVSIM integrates the contact's displacement flux into the
        new KCL.

        After this runs, ``_set_contact_voltage`` on this contact routes
        through ``ds.circuit_alter(name=src_name, value=V)`` instead of
        setting the parameter — the KCL at the circuit node drives the
        gate.
        """
        ds = self._ds
        if terminal not in self._contact_regions:
            raise KeyError(
                f"ac_terminals entry {terminal!r} is not a contact on this "
                f"device. Available: {sorted(self._contact_regions)}")
        region = self._contact_regions[terminal]
        if not self._region_is_insulator.get(region, False):
            raise NotImplementedError(
                f"ac_terminals entry '{terminal}' sits on semiconductor "
                f"region '{region}'. AC on ohmic/Schottky contacts needs "
                f"the continuity-equation currents routed into the circuit "
                f"node as well — not yet wired.")

        # Circuit nodes are DEVSIM-global: include the per-instance device
        # suffix so concurrent solvers don't collide on the node name.
        ckt_node = f"V_{terminal}__{self._device_name}"
        src_name = f"V_{terminal}_src__{self._device_name}"

        ds.add_circuit_node(name=ckt_node)
        ds.circuit_element(name=src_name, n1=ckt_node, n2=0,
                           value=0.0, acreal=1.0, acimag=0.0)

        tag = self._contact_tag(terminal)
        vfb = 0.0 if tag is None else float(tag.flat_band_shift_V)
        vfb_name = f"{terminal}_vfb"
        ds.set_parameter(device=self._device_name, region=region,
                         name=vfb_name, value=vfb)

        pot_name = f"{terminal}nodemodel_ac"
        ds.contact_node_model(device=self._device_name, contact=terminal,
                              name=pot_name,
                              equation=f"Potential - {ckt_node} + {vfb_name}")
        ds.contact_node_model(device=self._device_name, contact=terminal,
                              name=f"{pot_name}:Potential", equation="1")
        # DEVSIM needs the explicit Jacobian entry w.r.t. the circuit node
        # — without it the AC coupling is zero and SSAC returns Y = 0.
        ds.contact_node_model(device=self._device_name, contact=terminal,
                              name=f"{pot_name}:{ckt_node}", equation="-1")
        # edge_charge_model routes the integral of Permittivity*EField
        # along contact edges — the displacement charge on the gate side
        # of the oxide — into the circuit node as a charge term. Under
        # AC this becomes jω·Q, the displacement current the source
        # supplies. Without it, Y comes back identically 0.
        ds.contact_equation(device=self._device_name, contact=terminal,
                            name="PotentialEquation",
                            circuit_node=ckt_node, node_model=pot_name,
                            edge_charge_model="PotentialEdgeFlux")

        self._ac_wiring[terminal] = (ckt_node, src_name)

    def contact_current_A_per_cm(self, contact: str) -> float:
        """Read conventional current entering a contact at the last DD solution.

        Requires a successful ``solve_equilibrium`` or ``iv_sweep`` first.
        Photovoltaic power delivery has negative current at its positive terminal.
        """
        if not self._initialized:
            raise RuntimeError("Solve the device before reading contact current")
        if contact not in self._contact_regions:
            raise KeyError(f"Unknown contact: {contact}")
        return self._get_contact_current(contact)

    # ------------------------------------------------------------------
    # Building blocks for analyses (built-in or plugin)
    # ------------------------------------------------------------------
    def set_contact_voltage(self, contact: str, voltage: float) -> None:
        """Set a contact's bias [V]; it takes effect at the next
        ``solve_dc()``. Requires ``solve_equilibrium()`` first."""
        if not self._initialized:
            raise RuntimeError("Call solve_equilibrium() before setting biases")
        if contact not in self._contact_regions:
            raise KeyError(f"Unknown contact: {contact}")
        self._set_contact_voltage(contact, voltage)

    def solve_dc(self) -> None:
        """Newton DC solve at the current contact biases."""
        if not self._initialized:
            raise RuntimeError("Call solve_equilibrium() before solve_dc()")
        self._solve_dc()

    #: Node solutions ``snapshot`` can copy out, and their units.
    SOLUTION_FIELDS = {"Potential": "V", "Electrons": "cm^-3", "Holes": "cm^-3"}

    def snapshot(self, fields=("Potential", "Electrons", "Holes")) -> MeshField:
        """A copy of the MeshField carrying the current solution as point
        data: ``Potential`` [V, relative to the intrinsic level, Fermi
        level at 0 V], ``Electrons`` and ``Holes`` [cm⁻³]. Carrier
        densities are 0 in insulators; on a semiconductor/insulator
        interface node the semiconductor's value is used. The contact
        biases go in ``metadata["solution_bias_V"]``."""
        if not self._initialized:
            raise RuntimeError("Solve the device before taking a snapshot")
        unknown = [f for f in fields if f not in self.SOLUTION_FIELDS]
        if unknown:
            raise ValueError(f"unknown solution field(s) {unknown}; "
                             f"available: {list(self.SOLUTION_FIELDS)}")
        ds = self._ds
        mf = self.mf
        tree = cKDTree(np.asarray(mf.points, dtype=float)[:, :2])
        out = {f: np.zeros(mf.n_points) for f in fields}
        # Insulators first, so semiconductor values win on shared nodes.
        regions = sorted(self._region_materials,
                         key=lambda r: not self._region_is_insulator.get(r, False))
        for region in regions:
            insulator = self._region_is_insulator.get(region, False)
            x = np.asarray(ds.get_node_model_values(
                device=self._device_name, region=region, name="x"))
            y = np.asarray(ds.get_node_model_values(
                device=self._device_name, region=region, name="y"))
            _, idx = tree.query(np.column_stack([x, y]) * 1e4)
            for f in fields:
                if insulator and f != "Potential":
                    continue
                out[f][idx] = np.asarray(ds.get_node_model_values(
                    device=self._device_name, region=region, name=f))
        grid = mf.grid.copy(deep=True)
        for f, vals in out.items():
            grid.point_data[f] = vals
        meta = dict(mf.metadata)
        meta["solution_bias_V"] = dict(self._contact_bias)
        meta["solution_fields"] = {f: self.SOLUTION_FIELDS[f] for f in fields}
        return MeshField(grid=grid, contacts=list(mf.contacts),
                         process_history=list(mf.process_history), metadata=meta)

    def field_snapshot(self, biases: dict[str, float] | None = None,
                       fields=("Potential", "Electrons", "Holes")) -> MeshField:
        """Solve at ``biases`` ({contact: V}; unnamed contacts at 0 V) and
        return ``snapshot(fields)``. Biases are ramped from 0 V in ≤ 50 mV
        steps. Registered as the ``fields`` analysis."""
        biases = dict(biases or {})
        names = {t.name for t in self.mf.contacts}
        for c in biases:
            if c not in names:
                raise KeyError(f"Unknown contact: {c}; contacts: {sorted(names)}")
        if not self._initialized:
            self.initialize()
        self._start_from_zero_bias()
        if biases:
            n = max(1, int(np.ceil(max(abs(v) for v in biases.values()) / 0.05)))
            for k in range(1, n + 1):
                for c, v in biases.items():
                    self._set_contact_voltage(c, v * k / n)
                self._solve_dc()
        return self.snapshot(fields)

    def close(self) -> None:
        """Delete this solver's DEVSIM device (DEVSIM keeps devices in
        global state; every ds.solve acts on all live devices). The solver
        can't be used afterwards."""
        if self._initialized and self._device_name in self._ds.get_device_list():
            self._ds.delete_device(device=self._device_name)
        self._initialized = False

    def run(self, analysis: str, **kwargs):
        """Run a registered analysis by name and return its result.

        Built-ins: ``"iv"``, ``"cv"``, ``"transient"`` and ``"ac"`` (the
        ``*_sweep`` methods, same keyword arguments). Plugins add more with
        ``opentcad.plugins.register_analysis``; ``run(name, **kw)`` calls
        ``fn(self, **kw)``.
        """
        from opentcad.plugins import get_analysis
        return get_analysis(analysis)(self, **kwargs)

    # ------------------------------------------------------------------
    # Mesh conversion
    # ------------------------------------------------------------------
    def _convert_meshfield(self) -> None:
        ds = self._ds
        mf = self.mf
        from .optical import GENERATION_FIELD
        generation = np.asarray(mf.grid.point_data.get(
            GENERATION_FIELD, np.zeros(mf.n_points)), dtype=float)
        if (generation.shape != (mf.n_points,) or np.any(~np.isfinite(generation))
                or np.any(generation < 0)):
            raise ValueError(f"{GENERATION_FIELD} must be finite, non-negative and nodal")

        import pyvista as pv
        if not np.all(np.asarray(mf.grid.celltypes) == pv.CellType.TRIANGLE):
            raise NotImplementedError(
                "DeviceSolver currently supports only 2D triangle meshes. "
                f"Found cell types: {set(mf.grid.celltypes.tolist())}"
            )

        pts_cm = np.asarray(mf.points, dtype=float) * 1e-4
        coords_flat = pts_cm.flatten().tolist()

        cells = mf.grid.cells.reshape(-1, 4)[:, 1:].astype(int)   # (n_cells, 3)
        mat_ids = np.asarray(mf.material_ids, dtype=np.int32)
        unique_mats = sorted({int(m) for m in mat_ids})

        region_names = {m: Material(m).name for m in unique_mats}
        contact_names = [c.name for c in mf.contacts]

        # Identify edges shared by two cells of *different* materials —
        # these are interior interfaces (Si/SiO2, SiO2/PolySi, ...).
        # Boundary edges (count == 1) are candidates for contacts.
        edge_count: dict[tuple[int, int], int] = {}
        edge_region: dict[tuple[int, int], int] = {}
        edge_other_region: dict[tuple[int, int], int] = {}
        for tri, mid in zip(cells, mat_ids):
            t0, t1, t2 = int(tri[0]), int(tri[1]), int(tri[2])
            mid_i = int(mid)
            for a, b in ((t0, t1), (t1, t2), (t2, t0)):
                e = (a, b) if a < b else (b, a)
                edge_count[e] = edge_count.get(e, 0) + 1
                if e not in edge_region:
                    edge_region[e] = mid_i
                elif edge_region[e] != mid_i:
                    edge_other_region[e] = mid_i
        boundary_edges = {e for e, c in edge_count.items() if c == 1}
        interface_edges_by_pair: dict[tuple[int, int], list] = {}
        for e in edge_other_region:
            a_mat, b_mat = sorted((edge_region[e], edge_other_region[e]))
            interface_edges_by_pair.setdefault((a_mat, b_mat), []).append(e)

        for pair in interface_edges_by_pair:
            self._refuse_heterojunction(Material(pair[0]), Material(pair[1]))
        interface_phys_names = {
            pair: f"if_{Material(pair[0]).name}_{Material(pair[1]).name}"
            for pair in interface_edges_by_pair
        }

        # In-memory create_gmsh_mesh expects alphabetically-sorted physical
        # names (pythonmesh.read_gmsh_file sorts by name before indexing).
        physical_names = sorted(list(region_names.values()) + contact_names
                                + list(interface_phys_names.values()))
        name_to_idx = {n: i for i, n in enumerate(physical_names)}

        elements: list[int] = []
        for tri, mid in zip(cells, mat_ids):
            pn = name_to_idx[Material(int(mid)).name]
            elements.extend([2, pn, int(tri[0]), int(tri[1]), int(tri[2])])

        # Emit interface line elements. Each interface edge appears in two
        # triangles (different materials); emit it once under its interface
        # physical name. The "owning" region for the line element is one of
        # the two — pythonmesh sorts physical names so either is fine; pick
        # the alphabetically-lower material name to be deterministic.
        for pair, edges in interface_edges_by_pair.items():
            pn = name_to_idx[interface_phys_names[pair]]
            for e in edges:
                elements.extend([1, pn, e[0], e[1]])

        contact_region: dict[str, str] = {}
        for contact in mf.contacts:
            node_set = {int(n) for n in contact.boundary_nodes}
            pn = name_to_idx[contact.name]
            matched = 0
            for e in boundary_edges:
                if e[0] in node_set and e[1] in node_set:
                    elements.extend([1, pn, e[0], e[1]])
                    contact_region.setdefault(
                        contact.name, Material(edge_region[e]).name)
                    matched += 1
            if matched == 0:
                warnings.warn(
                    f"Contact '{contact.name}': no mesh boundary edges span "
                    f"its {len(node_set)} node(s); contact will be skipped.")

        ds.create_gmsh_mesh(mesh=self._mesh_name,
                            coordinates=coords_flat,
                            physical_names=physical_names,
                            elements=elements)
        for m in unique_mats:
            rname = Material(m).name
            ds.add_gmsh_region(mesh=self._mesh_name, gmsh_name=rname,
                               region=rname, material=Material(m).display_name)
            self._region_materials[rname] = Material(m)
            try:
                p = self._params_for_region(Material(m))
                self._region_is_insulator[rname] = p.is_insulator
            except KeyError:
                self._region_is_insulator[rname] = False
        for cname, rname in contact_region.items():
            ds.add_gmsh_contact(mesh=self._mesh_name, gmsh_name=cname,
                                region=rname, name=cname, material="metal")
            self._contact_regions[cname] = rname
        for pair, _ in interface_edges_by_pair.items():
            if_name = interface_phys_names[pair]
            r0, r1 = Material(pair[0]).name, Material(pair[1]).name
            ds.add_gmsh_interface(mesh=self._mesh_name, gmsh_name=if_name,
                                  region0=r0, region1=r1, name=if_name)
            self._interfaces.append((if_name, r0, r1))

        ds.finalize_mesh(mesh=self._mesh_name)
        ds.create_device(mesh=self._mesh_name, device=self._device_name)

        # Populate Nd/Na/NetDoping per region. DEVSIM may re-order nodes per
        # region, so match region coordinates to MeshField nodes via KD-tree.
        # Insulator regions still get NetDoping (= 0) so Poisson can reference
        # it without a missing-model error.
        mf_pts_um = np.asarray(mf.points, dtype=float)[:, :2]
        tree = cKDTree(mf_pts_um)
        for region in self._region_materials:
            x_cm = np.asarray(
                ds.get_node_model_values(device=self._device_name,
                                         region=region, name="x"))
            y_cm = np.asarray(
                ds.get_node_model_values(device=self._device_name,
                                         region=region, name="y"))
            pts_um = np.column_stack([x_cm, y_cm]) * 1e4
            _, idx = tree.query(pts_um)
            if self._region_is_insulator.get(region, False):
                nd = np.zeros(len(idx))
                na = np.zeros(len(idx))
            else:
                nd = mf.Nd[idx]
                na = mf.Na[idx]
            for name, vals in (("Donors", nd), ("Acceptors", na),
                               ("NetDoping", nd - na),
                               ("OpticalGeneration", np.zeros(len(idx))
                                if self._region_is_insulator.get(region, False)
                                else generation[idx])):
                ds.node_solution(device=self._device_name, region=region,
                                 name=name)
                ds.set_node_values(device=self._device_name, region=region,
                                   name=name,
                                   values=np.asarray(vals, dtype=float).tolist())

    # ------------------------------------------------------------------
    # Equation setup
    # ------------------------------------------------------------------
    def _check_material_params(self, region: str, params: MaterialParams) -> None:
        """Refuse to run a model on parameters its material file didn't
        give (the loader filled them with silicon's defaults)."""
        models = [self.physics.mobility, *self.physics.recombination,
                  self.physics.bgn, self.physics.statistics]
        defaulted = getattr(params, "defaulted", []) or []
        problems = []
        for m in models:
            for need in m.required_params():
                if any(d == need or d.startswith(need + ".") or need.startswith(d + ".")
                       for d in defaulted):
                    problems.append(f"{type(m).__name__} needs {need}")
        if problems:
            where = f" ({params.source})" if getattr(params, "source", "") else ""
            raise ValueError(
                f"region {region}: the material file for {params.symbol}{where} "
                f"doesn't give what the chosen models need — "
                f"{'; '.join(problems)}. Without it they would run on "
                f"silicon's default values. Add those fields to the file, or "
                f"choose models that don't need them.")

    def _setup_equations(self) -> None:
        from opentcad.provenance import CODATA_2018, note_value
        self.physics.note_provenance()
        for name, value in (("q [C]", Q_C), ("k_B [J/K]", KB_J),
                            ("eps0 [F/cm]", EPS0_F_CM)):
            note_value("Physical constants", name, value, (CODATA_2018,))
        for region, mat in self._region_materials.items():
            params = self._params_for_region(mat)
            if not self._region_is_insulator.get(region, False):
                self._check_material_params(region, params)
            self._set_region_parameters(region, params)
            if self._region_is_insulator.get(region, False):
                self._build_insulator_potential(region)
            else:
                # BGN and statistics both need to be attached before
                # _build_potential_only: BGN so IntrinsicElectrons/Holes
                # / PotentialIntrinsicNodeCharge can refer to n_i_eff;
                # statistics so those same expressions can reference
                # N_c/N_v (Blakemore/FD) as needed. Their defaults
                # (NoBGN, Boltzmann) are no-ops.
                self.physics.bgn.attach(
                    self._ds, self._device_name, region, params, self.T)
                self.physics.statistics.attach(
                    self._ds, self._device_name, region, params, self.T)
                self._build_potential_only(region, params)
        self._install_interface_Qf()
        for contact in self._contact_regions:
            self._build_contact_potential_equation(contact)
        for if_name, r0, r1 in self._interfaces:
            self._build_interface_continuity(if_name, "Potential")

    def _install_interface_Qf(self) -> None:
        """For each semiconductor region in ``self.interface_Qf``, augment
        PotentialNodeCharge with a Gaussian-smeared sheet charge sitting
        at the interface y-coordinate. The Gaussian is normalised so its
        integral over y is exactly ``Qf`` [C/cm²] — adding a sheet
        rather than a smear of equivalent average density.
        """
        if not self.interface_Qf:
            return
        ds = self._ds
        um_to_cm = 1e-4
        sigma_cm = float(self.interface_Qf_width_um) * um_to_cm
        # Gaussian normalisation so ∫ Qf·g(y) dy = Qf exactly:
        #   g(y) = exp(-(y-y0)²/(2σ²)) / (σ·√(2π))
        norm = 1.0 / (sigma_cm * (2.0 * np.pi) ** 0.5)

        for region, spec in self.interface_Qf.items():
            if region not in self._region_materials:
                raise KeyError(
                    f"interface_Qf_C_per_cm2 names region {region!r} which "
                    f"doesn't exist; known: {list(self._region_materials)}")
            if self._region_is_insulator.get(region, False):
                raise ValueError(
                    f"interface_Qf for region {region!r} refuses an "
                    f"insulator region — Qf installs as charge in the "
                    f"semiconductor side of the interface.")
            if not (isinstance(spec, (tuple, list)) and len(spec) == 2):
                raise ValueError(
                    f"interface_Qf[{region!r}] must be a "
                    f"(Qf_C_per_cm2, y_interface_um) tuple; got {spec!r}")
            qf_val = float(spec[0])
            y_if_cm = float(spec[1]) * um_to_cm

            # DEVSIM's `y` node model is in cm (we convert on mesh load).
            # Register Qf parameters and the Gaussian-smeared charge.
            ds.set_parameter(device=self._device_name, region=region,
                             name="Qf_sheet", value=qf_val)
            ds.set_parameter(device=self._device_name, region=region,
                             name="Qf_sigma_cm", value=sigma_cm)
            ds.set_parameter(device=self._device_name, region=region,
                             name="Qf_y_if_cm", value=y_if_cm)
            ds.set_parameter(device=self._device_name, region=region,
                             name="Qf_gaussian_norm", value=norm)
            ds.node_model(
                device=self._device_name, region=region,
                name="InterfaceQfSmear",
                equation=("Qf_sheet * Qf_gaussian_norm * "
                          "exp(-((y - Qf_y_if_cm)*(y - Qf_y_if_cm)) / "
                          "(2*Qf_sigma_cm*Qf_sigma_cm))"))
            # PotentialNodeCharge has already been registered by
            # _build_potential_only. Replace it with the augmented form
            # (DEVSIM warns but accepts the replacement).
            ds.node_model(
                device=self._device_name, region=region,
                name="PotentialNodeCharge",
                equation=("-ElectronCharge*(Holes - Electrons + NetDoping)"
                          " - InterfaceQfSmear"))
            # Carrier-derivative entries don't change — they are the same
            # as the base PotentialNodeCharge (Qf doesn't depend on n or p).
            # Same for PotentialIntrinsicNodeCharge used during the
            # equilibrium-only solve: include the Qf there too.
            ds.node_model(
                device=self._device_name, region=region,
                name="PotentialIntrinsicNodeCharge",
                equation="-ElectronCharge*IntrinsicCharge - InterfaceQfSmear")

    def _attach_mobility_models(self) -> None:
        """Register the configured mobility model on every semiconductor
        region. Called after the equilibrium Poisson-only solve so the
        Klaassen-style models (which reference Electrons/Holes seeded from
        the equilibrium) see sane values."""
        for region, mat in self._region_materials.items():
            if self._region_is_insulator.get(region, False):
                continue
            params = self._params_for_region(mat)
            self.physics.mobility.attach(
                self._ds, self._device_name, region, params, self.T)

    def _attach_recombination_models(self, region: str,
                                     params: MaterialParams) -> str:
        """Attach every configured recombination model on `region` and
        return the symbolic sum of their term_names (so the continuity
        equation can use it as its node_model). Empty list ⇒ '0'."""
        n_i_expr = self.physics.bgn.n_i_expr()
        for model in self.physics.recombination:
            model.attach(self._ds, self._device_name, region, params, self.T,
                         n_i_expr=n_i_expr)
        names = [m.term_name for m in self.physics.recombination]
        return " + ".join(names) if names else "0"

    def _refuse_heterojunction(self, a: Material, b: Material) -> None:
        """Only the potential is joined across an interface between regions, so
        two different semiconductors in contact would block all current between
        them, and their band offset would be ignored."""
        try:
            insulators = [self._params_for_region(m).is_insulator for m in (a, b)]
        except KeyError:
            return              # no parameters: reported with the names that exist
        if not any(insulators):
            raise NotImplementedError(
                f"{a.display_name} touches {b.display_name}: the device solver has no model of a "
                "junction between two different semiconductors (band offsets, and current "
                "across it). Use one semiconductor, or put an insulator between them.")

    def _params_for_region(self, mat: Material) -> MaterialParams:
        display = mat.display_name
        for key in (display, mat.name):
            if key in self.mat_params:
                return self.mat_params[key]
        raise KeyError(
            f"No MaterialParams provided for {mat.name} / {display}. "
            f"Available keys: {list(self.mat_params)}")

    def _set_region_parameters(self, region: str, p: MaterialParams) -> None:
        ds = self._ds
        V_t = KB_J * self.T / Q_C
        pairs = {
            "Permittivity": p.band_structure.permittivity_relative * EPS0_F_CM,
            "ElectronCharge": Q_C,
            "n_i": p.band_structure.ni_cm3_300K,
            "V_t": V_t,
        }
        for name, value in pairs.items():
            ds.set_parameter(device=self._device_name, region=region,
                             name=name, value=float(value))

    def _build_potential_only(self, region: str,
                              params: MaterialParams) -> None:
        """Create Potential solution + Poisson equation (intrinsic charge).

        After solve_equilibrium() switches to DD, PotentialEquation is rebuilt
        against PotentialNodeCharge (which uses Electrons/Holes as unknowns).
        """
        ds = self._ds
        device = self._device_name

        ds.node_solution(device=device, region=region, name="Potential")
        ds.edge_from_node_model(device=device, region=region,
                                node_model="Potential")

        for name, eq in (
            ("EField", "(Potential@n0 - Potential@n1)*EdgeInverseLength"),
            ("EField:Potential@n0", "EdgeInverseLength"),
            ("EField:Potential@n1", "-EdgeInverseLength"),
            ("PotentialEdgeFlux", "Permittivity*EField"),
            ("PotentialEdgeFlux:Potential@n0",
             "Permittivity*EdgeInverseLength"),
            ("PotentialEdgeFlux:Potential@n1",
             "-Permittivity*EdgeInverseLength"),
        ):
            ds.edge_model(device=device, region=region, name=name, equation=eq)

        # Intrinsic carrier node models (used as initial guess + Poisson source).
        # Use DEVSIM's symbolic diff() to avoid hand-derivative bugs.
        # `ni` is either "n_i" (parameter, no BGN) or "n_i_eff" (node
        # model registered by the BGN model, doping-dependent).
        # The statistics model wraps the Boltzmann-form n_boltz / p_boltz
        # with FD corrections when active — a no-op for Boltzmann.
        ni = self.physics.bgn.n_i_expr()
        stats = self.physics.statistics
        n_boltz = f"{ni}*exp(Potential/V_t)"
        p_boltz = f"({ni})^2/IntrinsicElectrons"
        n_expr = stats.wrap_electron_density(n_boltz, params)
        p_expr = stats.wrap_hole_density(p_boltz, params)
        for name, eq in (
            ("IntrinsicElectrons", n_expr),
            ("IntrinsicElectrons:Potential",
             f"simplify(diff({n_expr}, Potential))"),
            ("IntrinsicHoles", p_expr),
            ("IntrinsicHoles:Potential",
             f"simplify(diff({p_expr}, Potential))"),
            ("IntrinsicCharge",
             "IntrinsicHoles - IntrinsicElectrons + NetDoping"),
            ("IntrinsicCharge:Potential",
             "diff(IntrinsicHoles - IntrinsicElectrons, Potential)"),
            ("PotentialIntrinsicNodeCharge",
             "-ElectronCharge*IntrinsicCharge"),
            ("PotentialIntrinsicNodeCharge:Potential",
             "diff(-ElectronCharge*IntrinsicCharge, Potential)"),
        ):
            ds.node_model(device=device, region=region, name=name, equation=eq)

        # DD-mode node charge (active once Electrons/Holes are solutions)
        ds.node_solution(device=device, region=region, name="Electrons")
        ds.edge_from_node_model(device=device, region=region,
                                node_model="Electrons")
        ds.node_solution(device=device, region=region, name="Holes")
        ds.edge_from_node_model(device=device, region=region,
                                node_model="Holes")
        for name, eq in (
            ("PotentialNodeCharge",
             "-ElectronCharge*(Holes - Electrons + NetDoping)"),
            ("PotentialNodeCharge:Electrons", "ElectronCharge"),
            ("PotentialNodeCharge:Holes", "-ElectronCharge"),
        ):
            ds.node_model(device=device, region=region, name=name, equation=eq)

        # Poisson only (replaced later)
        ds.equation(device=device, region=region, name="PotentialEquation",
                    variable_name="Potential",
                    node_model="PotentialIntrinsicNodeCharge",
                    edge_model="PotentialEdgeFlux",
                    variable_update="log_damp")

    def _build_insulator_potential(self, region: str) -> None:
        """Poisson-only region (SiO2, Si3N4). No carriers — fixed-charge
        equation uses NetDoping (typically 0 in oxide)."""
        ds = self._ds
        device = self._device_name

        ds.node_solution(device=device, region=region, name="Potential")
        ds.edge_from_node_model(device=device, region=region,
                                node_model="Potential")

        for name, eq in (
            ("EField", "(Potential@n0 - Potential@n1)*EdgeInverseLength"),
            ("EField:Potential@n0", "EdgeInverseLength"),
            ("EField:Potential@n1", "-EdgeInverseLength"),
            ("PotentialEdgeFlux", "Permittivity*EField"),
            ("PotentialEdgeFlux:Potential@n0",
             "Permittivity*EdgeInverseLength"),
            ("PotentialEdgeFlux:Potential@n1",
             "-Permittivity*EdgeInverseLength"),
        ):
            ds.edge_model(device=device, region=region, name=name, equation=eq)

        for name, eq in (
            ("PotentialNodeCharge", "-ElectronCharge*NetDoping"),
        ):
            ds.node_model(device=device, region=region, name=name, equation=eq)

        ds.equation(device=device, region=region, name="PotentialEquation",
                    variable_name="Potential",
                    node_model="PotentialNodeCharge",
                    edge_model="PotentialEdgeFlux",
                    variable_update="log_damp")

    def _build_interface_continuity(self, if_name: str, variable: str) -> None:
        """Enforce `variable@r0 == variable@r1` across the interface."""
        ds = self._ds
        device = self._device_name
        mname = f"continuous{variable}"
        ds.interface_model(device=device, interface=if_name, name=mname,
                           equation=f"{variable}@r0 - {variable}@r1")
        ds.interface_model(device=device, interface=if_name,
                           name=f"{mname}:{variable}@r0", equation="1")
        ds.interface_model(device=device, interface=if_name,
                           name=f"{mname}:{variable}@r1", equation="-1")
        # Map "PotentialEquation" → "PotentialEquation", etc.
        eq_name = f"{variable}Equation" if variable == "Potential" \
            else f"{variable}ContinuityEquation"
        ds.interface_equation(device=device, interface=if_name, name=eq_name,
                              interface_model=mname, type="continuous")

    def _build_continuity_equations(self, region: str) -> None:
        ds = self._ds
        device = self._device_name

        # Scharfetter-Gummel current densities on edges.
        for name, eq in (
            ("vdiff", "(Potential@n0 - Potential@n1)/V_t"),
            ("vdiff:Potential@n0", "1/V_t"),
            ("vdiff:Potential@n1", "-1/V_t"),
            ("Bern01", "B(vdiff)"),
            ("Bern01:Potential@n0", "dBdx(vdiff)*vdiff:Potential@n0"),
            ("Bern01:Potential@n1", "dBdx(vdiff)*vdiff:Potential@n1"),
            ("Bern10", "Bern01 + vdiff"),
            ("Bern10:Potential@n0",
             "Bern01:Potential@n0 + vdiff:Potential@n0"),
            ("Bern10:Potential@n1",
             "Bern01:Potential@n1 + vdiff:Potential@n1"),
        ):
            ds.edge_model(device=device, region=region, name=name, equation=eq)

        # Mobility expressions come from self.physics.mobility — inlined
        # into the current density (rather than wrapped in an edge_model)
        # so the constant case reduces to the original solver expression
        # exactly. Carrier-dependent models (Klaassen) need cross
        # derivatives (J_n vs Holes, J_p vs Electrons); the constant case
        # doesn't, and adding 0-valued cross terms perturbs the Jacobian.
        mu_n_e = self.physics.mobility.mu_n_expr()
        mu_p_e = self.physics.mobility.mu_p_expr()
        coupled = self.physics.mobility.requires_carriers

        Jn = (f"ElectronCharge*{mu_n_e}*EdgeInverseLength*V_t*"
              "(Electrons@n1*Bern10 - Electrons@n0*Bern01)")
        jn_models = [
            ("ElectronCurrent", Jn),
            ("ElectronCurrent:Electrons@n0",
             f"simplify(diff({Jn}, Electrons@n0))"),
            ("ElectronCurrent:Electrons@n1",
             f"simplify(diff({Jn}, Electrons@n1))"),
            ("ElectronCurrent:Potential@n0",
             f"simplify(diff({Jn}, Potential@n0))"),
            ("ElectronCurrent:Potential@n1",
             f"simplify(diff({Jn}, Potential@n1))"),
        ]
        if coupled:
            jn_models += [
                ("ElectronCurrent:Holes@n0",
                 f"simplify(diff({Jn}, Holes@n0))"),
                ("ElectronCurrent:Holes@n1",
                 f"simplify(diff({Jn}, Holes@n1))"),
            ]
        for name, eq in jn_models:
            ds.edge_model(device=device, region=region, name=name, equation=eq)

        Jp = (f"-ElectronCharge*{mu_p_e}*EdgeInverseLength*V_t*"
              "(Holes@n1*Bern01 - Holes@n0*Bern10)")
        jp_models = [
            ("HoleCurrent", Jp),
            ("HoleCurrent:Holes@n0", f"simplify(diff({Jp}, Holes@n0))"),
            ("HoleCurrent:Holes@n1", f"simplify(diff({Jp}, Holes@n1))"),
            ("HoleCurrent:Potential@n0", f"simplify(diff({Jp}, Potential@n0))"),
            ("HoleCurrent:Potential@n1", f"simplify(diff({Jp}, Potential@n1))"),
        ]
        if coupled:
            jp_models += [
                ("HoleCurrent:Electrons@n0",
                 f"simplify(diff({Jp}, Electrons@n0))"),
                ("HoleCurrent:Electrons@n1",
                 f"simplify(diff({Jp}, Electrons@n1))"),
            ]
        for name, eq in jp_models:
            ds.edge_model(device=device, region=region, name=name, equation=eq)

        # Time-node models (zero for DC, but equation() requires them)
        for name, eq in (
            ("NCharge", "-ElectronCharge*Electrons"),
            ("NCharge:Electrons", "-ElectronCharge"),
            ("PCharge", "ElectronCharge*Holes"),
            ("PCharge:Holes", "ElectronCharge"),
        ):
            ds.node_model(device=device, region=region, name=name, equation=eq)

        # Recombination — sum every model registered in
        # self.physics.recombination. Each model's term_name node_model
        # holds its contribution (with carrier derivatives). The composite
        # `URec` node_model is what the continuity equation actually sees.
        params = self._params_for_region(self._region_materials[region])
        rec_sum = self._attach_recombination_models(region, params)
        for name, eq in (
            ("URec", rec_sum),
            ("URec:Electrons",
             " + ".join(f"{m.term_name}:Electrons"
                        for m in self.physics.recombination) or "0"),
            ("URec:Holes",
             " + ".join(f"{m.term_name}:Holes"
                        for m in self.physics.recombination) or "0"),
        ):
            ds.node_model(device=device, region=region, name=name, equation=eq)

        # URec is -qR by the RecombinationModel contract. Electron and
        # hole sources MUST have opposite signs so pair creation/destruction
        # conserves charge. G is prescribed and has no carrier derivatives.
        for name, eq in (
            ("ElectronSource", "URec + ElectronCharge*OpticalGeneration"),
            ("HoleSource", "-URec - ElectronCharge*OpticalGeneration"),
            ("ElectronSource:Electrons", "URec:Electrons"),
            ("ElectronSource:Holes", "URec:Holes"),
            ("HoleSource:Electrons", "-URec:Electrons"),
            ("HoleSource:Holes", "-URec:Holes"),
        ):
            ds.node_model(device=device, region=region, name=name, equation=eq)

        ds.equation(device=device, region=region,
                    name="ElectronContinuityEquation",
                    variable_name="Electrons", edge_model="ElectronCurrent",
                    variable_update="positive",
                    time_node_model="NCharge", node_model="ElectronSource")
        ds.equation(device=device, region=region,
                    name="HoleContinuityEquation",
                    variable_name="Holes", edge_model="HoleCurrent",
                    variable_update="positive",
                    time_node_model="PCharge", node_model="HoleSource")

    # ------------------------------------------------------------------
    # Contact BCs
    # ------------------------------------------------------------------
    def _contact_tag(self, contact_name: str):
        """Look up the ContactTag object by name so we can read
        contact_type and work_function_eV."""
        for c in self.mf.contacts:
            if c.name == contact_name:
                return c
        return None

    def _build_contact_potential_equation(self, contact: str) -> None:
        ds = self._ds
        device = self._device_name
        region = self._contact_regions[contact]
        biasname = f"{contact}bias"
        ds.set_parameter(device=device, region=region, name=biasname,
                         value=0.0)

        pot_name = f"{contact}nodemodel"
        if self._region_is_insulator.get(region, False):
            # Metal-on-insulator: Potential pinned to bias, minus a
            # flat-band shift that encodes fixed oxide charge Qf, midgap
            # Dit-driven Vfb offset, and phi_MS in one compact-model
            # number.
            #
            # Why compact and not a physical interface surface charge?
            # DEVSIM's `interface_equation` permits ONE type per variable
            # per interface (verified: `type="fluxterm"` replaces the
            # existing `type="continuous"` rather than augmenting it).
            # A sheet charge Qf [C/cm²] at the Si/SiO2 interface wants
            # BOTH: potential continuity (continuous) and a displacement
            # jump of magnitude Qf (fluxterm source). The compact Vfb
            # shift reproduces the same gate-threshold effect for a
            # uniform oxide — exactly equivalent to Qf/Cox for the
            # planar case. Follow-up for non-planar / spatially-varying
            # Qf: install a thin volumetric charge at Si nodes touching
            # the interface via get_interface_node_list + node_model
            # augmentation of PotentialNodeCharge.
            tag = self._contact_tag(contact)
            vfb = 0.0 if tag is None else float(tag.flat_band_shift_V)
            vfb_name = f"{contact}_vfb"
            ds.set_parameter(device=device, region=region,
                             name=vfb_name, value=vfb)
            ds.contact_node_model(device=device, contact=contact,
                                  name=pot_name,
                                  equation=f"Potential-{biasname}+{vfb_name}")
            ds.contact_node_model(device=device, contact=contact,
                                  name=f"{pot_name}:Potential", equation="1")
            ds.contact_equation(device=device, contact=contact,
                                name="PotentialEquation",
                                node_model=pot_name)
            return

        tag = self._contact_tag(contact)
        if tag is not None and tag.contact_type == "schottky":
            self._build_schottky_potential(contact, region, biasname,
                                           pot_name, tag)
            return

        cemod = f"celec_{contact}"
        chmod = f"chole_{contact}"
        # Equilibrium carrier densities at the contact (ohmic assumption).
        # `ni` is n_i (parameter) or n_i_eff (BGN node model on the region).
        # The built-in potential offset V_t*log(n/n_i) is statistics-aware
        # (Boltzmann is a pass-through; FermiDirac adds the Blakemore
        # correction so the equilibrium Vbi is consistent with the
        # wrapped IntrinsicElectrons/Holes in the bulk).
        ni = self.physics.bgn.n_i_expr()
        stats = self.physics.statistics
        params = self._params_for_region(self._region_materials[region])
        ds.contact_node_model(
            device=device, contact=contact, name=cemod,
            equation=f"1e-10 + 0.5*(NetDoping + (NetDoping^2 + 4*({ni})^2)^(0.5))")
        ds.contact_node_model(
            device=device, contact=contact, name=chmod,
            equation=f"1e-10 + 0.5*(-NetDoping + (NetDoping^2 + 4*({ni})^2)^(0.5))")

        n_offset = stats.electron_potential_offset(cemod, ni, params)
        p_offset = stats.hole_potential_offset(chmod, ni, params)
        ds.contact_node_model(
            device=device, contact=contact, name=pot_name,
            equation=(f"ifelse(NetDoping > 0,"
                      f" Potential-{biasname}-({n_offset}),"
                      f" Potential-{biasname}+({p_offset}))"))
        ds.contact_node_model(device=device, contact=contact,
                              name=f"{pot_name}:Potential", equation="1")

        ds.contact_equation(device=device, contact=contact,
                            name="PotentialEquation",
                            node_model=pot_name)

    def _build_schottky_potential(self, contact: str, region: str,
                                  biasname: str, pot_name: str, tag) -> None:
        """Schottky metal-semiconductor barrier.

        Barrier for electrons: phi_Bn = phi_M - chi
        Pinned electron density: n_sc = Nc * exp(-phi_Bn / V_t)
        Pinned hole density: p_sc = n_i^2 / n_sc  (mass-action, consistent
            because phi_Bn + phi_Bp = Eg and Nc*Nv*exp(-Eg/V_t) = n_i^2)

        Potential BC: Potential = V_applied - V_t*log(n_sc / n_i) — same
        form as ohmic n-side but with n_sc replacing the equilibrium
        electron density from doping.
        """
        ds = self._ds
        device = self._device_name

        if tag.work_function_eV is None:
            raise ValueError(
                f"Schottky contact '{contact}' needs work_function_eV set.")

        mat = self._region_materials[region]
        params = self._params_for_region(mat)
        chi = params.band_structure.electron_affinity_eV
        Nc = params.band_structure.Nc_cm3_300K
        phi_Bn = tag.work_function_eV - chi
        if phi_Bn <= 0:
            warnings.warn(
                f"Schottky contact '{contact}': phi_Bn = {phi_Bn:.3f} eV <= 0. "
                f"phi_M ({tag.work_function_eV} eV) - chi ({chi} eV) gives "
                f"no barrier; behaves as ohmic.")

        # Register as contact-scoped parameters so we can inspect them.
        ds.set_parameter(device=device, region=region,
                         name=f"{contact}_phiBn", value=float(phi_Bn))
        ds.set_parameter(device=device, region=region,
                         name=f"{contact}_Nc", value=float(Nc))

        ni = self.physics.bgn.n_i_expr()
        n_sc_expr = f"{contact}_Nc * exp(-{contact}_phiBn/V_t)"

        ds.contact_node_model(
            device=device, contact=contact,
            name=f"n_schottky_{contact}", equation=n_sc_expr)
        ds.contact_node_model(
            device=device, contact=contact,
            name=f"p_schottky_{contact}",
            equation=f"({ni})^2 / n_schottky_{contact}")

        ds.contact_node_model(
            device=device, contact=contact, name=pot_name,
            equation=(f"Potential-{biasname}"
                      f" - V_t*log(n_schottky_{contact}/({ni}))"))
        ds.contact_node_model(device=device, contact=contact,
                              name=f"{pot_name}:Potential", equation="1")

        ds.contact_equation(device=device, contact=contact,
                            name="PotentialEquation",
                            node_model=pot_name)

    def _build_contact_dd_equations(self, contact: str) -> None:
        ds = self._ds
        device = self._device_name
        ni = self.physics.bgn.n_i_expr()

        tag = self._contact_tag(contact)
        e_name = f"{contact}nodeelectrons"
        h_name = f"{contact}nodeholes"

        if tag is not None and tag.contact_type == "schottky":
            # Carriers pinned to the barrier-set concentrations, independent
            # of doping (metal is the reservoir).
            ds.contact_node_model(
                device=device, contact=contact, name=e_name,
                equation=f"Electrons - n_schottky_{contact}")
            ds.contact_node_model(
                device=device, contact=contact, name=h_name,
                equation=f"Holes - p_schottky_{contact}")
        else:
            cemod = f"celec_{contact}"
            chmod = f"chole_{contact}"
            ds.contact_node_model(
                device=device, contact=contact, name=e_name,
                equation=(f"ifelse(NetDoping > 0,"
                          f" Electrons - {cemod},"
                          f" Electrons - ({ni})^2/{chmod})"))
            ds.contact_node_model(
                device=device, contact=contact, name=h_name,
                equation=(f"ifelse(NetDoping < 0,"
                          f" Holes - {chmod},"
                          f" Holes - ({ni})^2/{cemod})"))

        ds.contact_node_model(device=device, contact=contact,
                              name=f"{e_name}:Electrons", equation="1.0")
        ds.contact_node_model(device=device, contact=contact,
                              name=f"{h_name}:Holes", equation="1.0")

        ds.contact_equation(device=device, contact=contact,
                            name="ElectronContinuityEquation",
                            node_model=e_name,
                            edge_current_model="ElectronCurrent")
        ds.contact_equation(device=device, contact=contact,
                            name="HoleContinuityEquation",
                            node_model=h_name,
                            edge_current_model="HoleCurrent")

    # ------------------------------------------------------------------
    # Solve helpers
    # ------------------------------------------------------------------
    def _set_contact_voltage(self, contact: str, voltage: float) -> None:
        self._contact_bias[contact] = float(voltage)
        # AC-wired contacts are driven by a circuit voltage source
        # (DEVSIM's circuit_node binding replaces the parameter-driven
        # Dirichlet BC with a KCL at the circuit node). Change the DC
        # value via circuit_alter — the parameter `<contact>bias` is
        # inert for these contacts.
        if contact in self._ac_wiring:
            _, src_name = self._ac_wiring[contact]
            self._ds.circuit_alter(name=src_name, param="value",
                                   value=float(voltage))
            return
        region = self._contact_regions[contact]
        self._ds.set_parameter(device=self._device_name, region=region,
                               name=f"{contact}bias", value=float(voltage))

    #: How often a bias step that doesn't converge is halved before giving up.
    MAX_STEP_HALVINGS = 5

    def _solve_dc(self) -> None:
        """Solve at the biases set now.

        If Newton doesn't converge, go there from the last solution in smaller
        bias steps. DEVSIM restores that solution after a failed solve, so each
        retry starts from it. Raises DEVSIM's error when the smallest step fails.
        """
        def solve():
            self._ds.solve(type="dc", absolute_error=1e10, relative_error=1e-7,
                           maximum_iterations=50)

        start, target = dict(self._solved_bias), dict(self._contact_bias)
        moved = [c for c, v in target.items() if v != start.get(c, 0.0)]
        try:
            solve()
        except self._ds.error as failure:
            if not moved:
                raise
            done, step, smallest = 0.0, 0.5, 0.5 ** self.MAX_STEP_HALVINGS
            while done < 1.0:
                at = min(1.0, done + step)
                for c in moved:
                    v0 = start.get(c, 0.0)
                    self._set_contact_voltage(
                        c, target[c] if at == 1.0 else v0 + (target[c] - v0) * at)
                try:
                    solve()
                except self._ds.error:
                    step /= 2
                    if step < smallest:
                        for c in moved:
                            self._set_contact_voltage(c, target[c])
                        raise failure
                    continue
                done = at
                self._solved_bias = dict(self._contact_bias)
        self._solved_bias = target

    def _get_contact_current(self, contact: str) -> float:
        ecurr = self._ds.get_contact_current(
            contact=contact, equation="ElectronContinuityEquation",
            device=self._device_name)
        hcurr = self._ds.get_contact_current(
            contact=contact, equation="HoleContinuityEquation",
            device=self._device_name)
        return float(ecurr + hcurr)
