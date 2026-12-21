"""Four coupled reference problems with exact solutions, solvers and broken models.

Pure Python. Each model exposes ``predict(case)`` in the adapter format of
run-physics-audit (``references/adapter.md`` there):

* ``ThermoelasticBilayer``: one-way thermo-mechanics. A bar of two materials,
  heated by a uniform source with both ends held at the reference
  temperature and clamped. Steady, exact.
* ``Consolidation``: two-way poro-mechanics. Terzaghi's one-dimensional
  consolidation under a load ``q`` on a drained top (x = 0) over an
  impermeable, fixed base (x = H), with compressible constituents (Biot
  modulus ``M``, Biot coefficient ``alpha``). Exact series solution; load
  histories are superposed step by step.
* ``ConsolidationFD``: the same problem by finite differences and backward
  Euler, monolithic or with a drained split.
* ``PhaseFieldBar``: two-way phase-field fracture (AT2, history field,
  tension-compression split) of a bar pulled at x = L along the path
  ``ubar(t) = lam * eps_c * L * max(min(t, 2 - t), 2 t - 2.5)``: loading,
  partial unloading, reloading past the first peak, with
  ``eps_c = sqrt(Gc / (3 E l))`` the strain at the strength of the bar and
  ``lam`` at most 2/3, so the bar stays below its strength, where the
  homogeneous solution is stable. Past the strength a long bar snaps back and
  localises, and the quasi-static energy balance then holds only as an
  inequality. Solved by finite elements with a staggered scheme iterated to
  convergence; ``exact_homogeneous`` gives the closed-form answer it must
  match.
* ``AcousticElasticBar``: two-way fluid-structure interaction. An elastic bar
  on ``0 <= x <= a`` (free at x = 0) touches an acoustic fluid column on
  ``a <= x <= L``; a pressure pulse ``P sin^2(pi t / tp)`` enters at x = L.
  The interface carries the traction (``sigma = -p``) and the motion
  (``rho_f v_t = -p_x``). Exact, by tracing the transmitted and reflected
  waves.
* ``AcousticElasticFE``: the same problem by monolithic finite elements and
  Newmark's average acceleration, with a fixed number of elements per pulse
  length in each medium.

Transient models take the time either as the parameter ``t`` (one snapshot)
or as ``case["times"]`` with optional load histories in ``case["loads"]``
(``q`` or ``ubar``), and then return one row of values per time.
"""

from __future__ import annotations

import math
from typing import Any

Params = dict[str, float]


# --------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------


def thomas(lower: list[float], diag: list[float], upper: list[float], rhs: list[float]) -> list[float]:
    """Solve a tridiagonal system; lower[0] and upper[-1] are ignored."""
    n = len(diag)
    c, d = [0.0] * n, [0.0] * n
    c[0], d[0] = upper[0] / diag[0], rhs[0] / diag[0]
    for i in range(1, n):
        m = diag[i] - lower[i] * c[i - 1]
        c[i] = upper[i] / m if i < n - 1 else 0.0
        d[i] = (rhs[i] - lower[i] * d[i - 1]) / m
    x = [0.0] * n
    x[-1] = d[-1]
    for i in range(n - 2, -1, -1):
        x[i] = d[i] - c[i] * x[i + 1]
    return x


def interpolate(nodes: list[float], values: list[float], x: float) -> float:
    if x <= nodes[0]:
        i = 0
    elif x >= nodes[-1]:
        i = len(nodes) - 2
    else:
        i = min(int((x - nodes[0]) / (nodes[1] - nodes[0])), len(nodes) - 2)
    s = (x - nodes[i]) / (nodes[i + 1] - nodes[i])
    return values[i] + s * (values[i + 1] - values[i])


def transient_predict(model: Any, case: dict[str, Any]) -> dict[str, list[Any]]:
    """Dispatch a case to snapshot(params, xs) or history(params, xs, times, loads)."""
    params = case["parameters"]
    xs = [point[0] for point in case["points"]]
    if "times" in case:
        return model.history(params, xs, case["times"], case.get("loads", {}))
    return model.snapshot(params, xs)


# --------------------------------------------------------------------------
# 1. Thermoelastic bilayer: one-way coupling, steady
# --------------------------------------------------------------------------

BILAYER: Params = {
    "L": 1.0,
    "a": 0.4,
    "k1": 50.0,
    "k2": 5.0,
    "E1": 2.0e11,
    "E2": 7.0e10,
    "alpha1": 1.2e-5,
    "alpha2": 2.3e-5,
    "s": 1.0e5,
}


class ThermoelasticBilayer:
    """-(k T')' = s, T(0) = T(L) = 0; sigma' = 0, sigma = E (u' - alpha T), u(0) = u(L) = 0."""

    def conductivity(self, p: Params, layer: int) -> float:
        return p["k1"] if layer == 1 else p["k2"]

    def flux_constant(self, p: Params) -> float:
        a, L, s = p["a"], p["L"], p["s"]
        k1, k2 = self.conductivity(p, 1), self.conductivity(p, 2)
        inverse = a / k1 + (L - a) / k2
        first_moment = a * a / (2 * k1) + (L * L - a * a) / (2 * k2)
        return s * first_moment / inverse

    def temperature(self, p: Params, x: float) -> float:
        a, s, C = p["a"], p["s"], self.flux_constant(p)
        k1, k2 = self.conductivity(p, 1), self.conductivity(p, 2)
        if x <= a:
            return (C * x - s * x * x / 2) / k1
        Ta = (C * a - s * a * a / 2) / k1
        return Ta + (C * (x - a) - s * (x * x - a * a) / 2) / k2

    def temperature_integral(self, p: Params, x: float) -> float:
        a, s, C = p["a"], p["s"], self.flux_constant(p)
        k1, k2 = self.conductivity(p, 1), self.conductivity(p, 2)
        if x <= a:
            return (C * x * x / 2 - s * x**3 / 6) / k1
        Ia = (C * a * a / 2 - s * a**3 / 6) / k1
        Ta = self.temperature(p, a)
        dx = x - a
        return Ia + Ta * dx + (C * dx * dx / 2 - s * ((x**3 - a**3) / 3 - a * a * dx) / 2) / k2

    def stress(self, p: Params) -> float:
        a, L = p["a"], p["L"]
        thermal = p["alpha1"] * self.temperature_integral(p, a) + p["alpha2"] * (
            self.temperature_integral(p, L) - self.temperature_integral(p, a)
        )
        compliance = a / p["E1"] + (L - a) / p["E2"]
        return -thermal / compliance

    def displacement(self, p: Params, x: float, sigma: float) -> float:
        a = p["a"]
        if x <= a:
            return sigma * x / p["E1"] + p["alpha1"] * self.temperature_integral(p, x)
        return (
            sigma * (a / p["E1"] + (x - a) / p["E2"])
            + p["alpha1"] * self.temperature_integral(p, a)
            + p["alpha2"] * (self.temperature_integral(p, x) - self.temperature_integral(p, a))
        )

    def predict(self, case: dict[str, Any]) -> dict[str, list[float]]:
        p = case["parameters"]
        xs = [point[0] for point in case["points"]]
        sigma = self.stress(p)
        return {
            "T": [self.temperature(p, x) for x in xs],
            "u": [self.displacement(p, x, sigma) for x in xs],
            "sigma": [sigma for _ in xs],
        }


class SmearedInterface(ThermoelasticBilayer):
    """A surrogate whose temperature is smooth across the interface: one averaged conductivity."""

    def conductivity(self, p: Params, layer: int) -> float:
        a, L = p["a"], p["L"]
        return L / (a / p["k1"] + (L - a) / p["k2"])


class ThermalStrainSign(ThermoelasticBilayer):
    """Subtracts the thermal strain in the displacement while the stress uses it with the right sign."""

    def displacement(self, p: Params, x: float, sigma: float) -> float:
        flipped = {**p, "alpha1": -p["alpha1"], "alpha2": -p["alpha2"]}
        return super().displacement(flipped, x, -sigma)


class MechanicsLeak(ThermoelasticBilayer):
    """Lets the stiffness of the first layer leak into the temperature, breaking one-way coupling."""

    def temperature(self, p: Params, x: float) -> float:
        return super().temperature(p, x) * (1 + 0.02 * math.log(p["E1"] / BILAYER["E1"]))


class InterfaceSlip(ThermoelasticBilayer):
    """Lets the layers slide: the second layer's displacement jumps at the interface."""

    def displacement(self, p: Params, x: float, sigma: float) -> float:
        u = super().displacement(p, x, sigma)
        if x > p["a"]:
            u += 0.05 * p["alpha2"] * self.temperature(p, p["a"]) * (p["L"] - x)
        return u


# --------------------------------------------------------------------------
# 2. Terzaghi consolidation with compressible constituents: two-way coupling
# --------------------------------------------------------------------------

CONSOLIDATION: Params = {
    "H": 1.0,
    "Kv": 1.0e7,
    "M": 5.0e7,
    "alpha": 1.0,
    "kappa": 1.0e-9,
    "q": 1.0e5,
    "t": 30.0,
}


def undrained_pressure(p: Params) -> float:
    """Pressure per unit load right after loading: alpha M / (Kv + alpha^2 M)."""
    return p["alpha"] * p["M"] / (p["Kv"] + p["alpha"] ** 2 * p["M"])


def consolidation_coefficient(p: Params) -> float:
    """c_v = kappa M Kv / (Kv + alpha^2 M)."""
    return p["kappa"] * p["M"] * p["Kv"] / (p["Kv"] + p["alpha"] ** 2 * p["M"])


class Consolidation:
    """Exact solution. Pressure p and displacement u (positive downward); settlement is u(0)."""

    drainage = "top"

    def step(self, p: Params, x: float, elapsed: float) -> tuple[float, float]:
        """p and u for a unit load applied ``elapsed`` seconds ago."""
        H, Kv, alpha = p["H"], p["Kv"], p["alpha"]
        if elapsed < 0:
            return 0.0, 0.0
        p0 = self.initial_pressure(p)
        if elapsed == 0:
            pressure = p0 if x > 0 else 0.0
            return pressure, (1 - alpha * pressure) * (H - x) / Kv if x > 0 else (1 - alpha * p0) * H / Kv
        cv = self.diffusivity(p)
        pressure, integral = 0.0, 0.0
        for m in range(200000):
            lam = (2 * m + 1) * math.pi / (2 * self.drainage_length(p))
            decay = math.exp(-lam * lam * cv * elapsed)
            if decay < 1e-18:
                break
            amplitude = 4 * p0 / ((2 * m + 1) * math.pi) * decay
            pressure += amplitude * math.sin(lam * x)
            integral += amplitude * self.pressure_tail(lam, x, H)
        return pressure, ((H - x) - alpha * integral) / Kv

    def initial_pressure(self, p: Params) -> float:
        return undrained_pressure(p)

    def diffusivity(self, p: Params) -> float:
        return consolidation_coefficient(p)

    def drainage_length(self, p: Params) -> float:
        return p["H"]

    def pressure_tail(self, lam: float, x: float, H: float) -> float:
        """Integral of sin(lam xi) from x to H."""
        return (math.cos(lam * x) - math.cos(lam * H)) / lam

    def fields_at(self, p: Params, xs: list[float], increments: list[tuple[float, float]], t: float) -> tuple[list[float], list[float]]:
        pressures, displacements = [0.0] * len(xs), [0.0] * len(xs)
        for start, size in increments:
            if size == 0.0 or t < start:
                continue
            for i, x in enumerate(xs):
                dp, du = self.step(p, x, t - start)
                pressures[i] += size * dp
                displacements[i] += size * du
        return pressures, self.mechanics(p, xs, pressures, displacements)

    def mechanics(self, p: Params, xs: list[float], pressures: list[float], displacements: list[float]) -> list[float]:
        return displacements

    def snapshot(self, p: Params, xs: list[float]) -> dict[str, list[float]]:
        pressures, displacements = self.fields_at(p, xs, [(0.0, p["q"])], p["t"])
        return {"p": pressures, "u": displacements}

    def history(self, p: Params, xs: list[float], times: list[float], loads: dict[str, list[float]]) -> dict[str, list[Any]]:
        """Without a "q" history the load q is applied at t = 0 and held."""
        increments, previous = [(0.0, p["q"])], 0.0
        if "q" in loads:
            increments = []
            for t, value in zip(times, loads["q"]):
                increments.append((t, value - previous))
                previous = value
        rows_p, rows_u = [], []
        for t in times:
            pressures, displacements = self.fields_at(p, xs, increments, t)
            rows_p.append(pressures)
            rows_u.append(displacements)
        return {"p": rows_p, "u": rows_u}

    def predict(self, case: dict[str, Any]) -> dict[str, list[Any]]:
        return transient_predict(self, case)


class IncompressibleConstituents(Consolidation):
    """Classical Terzaghi formulas (rigid grains and fluid) used where the constituents are compressible."""

    def initial_pressure(self, p: Params) -> float:
        return 1.0 / p["alpha"] if p["alpha"] else 0.0

    def diffusivity(self, p: Params) -> float:
        return p["kappa"] * p["Kv"] / max(p["alpha"], 1e-12) ** 2


class DoubleDrainage(Consolidation):
    """Drains through the base as well: the half-thickness solution mirrored about the mid-plane."""

    def drainage_length(self, p: Params) -> float:
        return p["H"] / 2

    def pressure_tail(self, lam: float, x: float, H: float) -> float:
        return (math.cos(lam * x) - math.cos(lam * H)) / lam


class BiotSignError(Consolidation):
    """Adds the pore pressure to the effective stress instead of subtracting it."""

    def mechanics(self, p: Params, xs: list[float], pressures: list[float], displacements: list[float]) -> list[float]:
        # correct: u = [q (H - x) - alpha * integral of p] / Kv; flipped: [q (H - x) + alpha * integral of p] / Kv
        return [2 * p["q"] * (p["H"] - x) / p["Kv"] - d for d, x in zip(displacements, xs)]


class ConsolidationFD:
    """Finite differences in space, backward Euler in time.

    ``scheme = "monolithic"`` solves pressure and strain together; with
    ``"drained-split"`` the mechanics uses the previous pressure and the flow
    the new strain, once per step, which is unstable when the coupling
    strength alpha^2 M / Kv exceeds one.
    """

    def __init__(self, cells: int = 100, steps: int = 200, scheme: str = "monolithic") -> None:
        self.cells, self.steps, self.scheme = cells, steps, scheme

    def run(self, p: Params, times: list[float], loads: list[float], cells: int) -> list[list[float]]:
        """Nodal pressures at each time; loads[n] is the load at times[n]."""
        H, Kv, M, alpha, kappa = p["H"], p["Kv"], p["M"], p["alpha"], p["kappa"]
        n = cells
        dx = H / n
        storage = 1 / M + alpha * alpha / Kv
        pressure = [0.0] * (n + 1)
        strain = [0.0] * (n + 1)
        previous_time, previous_load = 0.0, 0.0
        rows = []
        for t, load in zip(times, loads):
            dt = t - previous_time
            if self.scheme == "monolithic" or dt == 0.0:
                pressure = self.monolithic_step(pressure, dt, load - previous_load, storage, kappa, alpha, Kv, dx)
                strain = [(alpha * pi - load) / Kv for pi in pressure]
            else:
                strain_new = [(alpha * pi - load) / Kv for pi in pressure]
                rhs_source = [-alpha * (a - b) for a, b in zip(strain_new, strain)]
                pressure = self.diffusion_step(pressure, dt, rhs_source, 1 / M, kappa, dx)
                strain = strain_new
            rows.append(list(pressure))
            previous_time, previous_load = t, load
        return rows

    def monolithic_step(self, pressure, dt, load_increment, storage, kappa, alpha, Kv, dx):
        jump = alpha * load_increment / (Kv * storage)
        if dt == 0.0:
            return [0.0] + [pi + jump for pi in pressure[1:]]
        source = [jump * storage for _ in pressure]
        return self.diffusion_step(pressure, dt, source, storage, kappa, dx)

    def diffusion_step(self, pressure, dt, source, storage, kappa, dx):
        """storage (p_new - p_old) = dt kappa p_xx(p_new) + source, p(0) = 0, p_x(H) = 0."""
        n = len(pressure) - 1
        r = dt * kappa / (dx * dx)
        lower = [0.0] + [-r] * (n - 1)
        diag = [storage + 2 * r] * n
        upper = [-r] * (n - 1) + [0.0]
        lower[-1] = -2 * r  # ghost node mirrors the base: zero flux
        rhs = [storage * pressure[i] + source[i] for i in range(1, n + 1)]
        return [0.0] + thomas(lower, diag, upper, rhs)

    def fields(self, p: Params, xs: list[float], nodal: list[float], load: float, cells: int) -> tuple[list[float], list[float]]:
        H, Kv, alpha = p["H"], p["Kv"], p["alpha"]
        nodes = [H * i / cells for i in range(cells + 1)]
        # u(x) = integral from x to H of (load - alpha p) / Kv, exact for linear p in each cell.
        tail = [0.0] * (cells + 1)
        for i in range(cells - 1, -1, -1):
            dx = nodes[i + 1] - nodes[i]
            tail[i] = tail[i + 1] + dx * (load - alpha * 0.5 * (nodal[i] + nodal[i + 1])) / Kv
        pressures, displacements = [], []
        for x in xs:
            xc = min(max(x, 0.0), H)
            i = min(int(xc / (H / cells)), cells - 1)
            s = (xc - nodes[i]) / (nodes[i + 1] - nodes[i])
            pi = nodal[i] + s * (nodal[i + 1] - nodal[i])
            # integral over [x, x_{i+1}] of the linear pressure
            mean = 0.5 * (pi + nodal[i + 1])
            u = tail[i + 1] + (nodes[i + 1] - xc) * (load - alpha * mean) / Kv
            pressures.append(pi)
            displacements.append(u + (xc - x) * (load - alpha * pi) / Kv)
        return pressures, displacements

    def snapshot(self, p: Params, xs: list[float], cells: int | None = None) -> dict[str, list[float]]:
        cells = cells or self.cells
        t = p["t"]
        if t < 0:
            return {"p": [0.0] * len(xs), "u": [0.0] * len(xs)}
        times = [0.0] + [t * (k / self.steps) ** 2 for k in range(1, self.steps + 1)]
        rows = self.run(p, times, [p["q"]] * len(times), cells)
        pressures, displacements = self.fields(p, xs, rows[-1], p["q"], cells)
        return {"p": pressures, "u": displacements}

    def history(self, p: Params, xs: list[float], times: list[float], loads: dict[str, list[float]]) -> dict[str, list[Any]]:
        """Without a "q" history the load q is applied at t = 0 and held."""
        if "q" in loads:
            values = list(loads["q"])
            rows = self.run(p, list(times), values, self.cells)
        else:
            values = [p["q"]] * len(times)
            rows = self.run(p, [0.0, *times], [p["q"], *values], self.cells)[1:]
        out_p, out_u = [], []
        for nodal, load in zip(rows, values):
            pressures, displacements = self.fields(p, xs, nodal, load, self.cells)
            out_p.append(pressures)
            out_u.append(displacements)
        return {"p": out_p, "u": out_u}

    def predict(self, case: dict[str, Any]) -> dict[str, list[Any]]:
        if "resolution" in case and "times" not in case:
            xs = [point[0] for point in case["points"]]
            return self.snapshot(case["parameters"], xs, int(case["resolution"]))
        return transient_predict(self, case)


# --------------------------------------------------------------------------
# 3. Phase-field fracture of a bar: AT2, history field, staggered
# --------------------------------------------------------------------------

PHASE_FIELD: Params = {
    "L": 1.0,
    "E": 2.1e5,
    "Gc": 2.7,
    "l": 0.05,
    "lam": 0.6,
    "t": 1.0,
}


def load_path(t: float) -> float:
    """0 to 1, back to 0.5, then to 1.5 over pseudo-time 0 to 2."""
    return max(min(t, 2 - t), 2 * t - 2.5)


def critical_strain(p: Params) -> float:
    """Strain at the strength of the homogeneous AT2 bar: sqrt(Gc / (3 E l))."""
    return math.sqrt(p["Gc"] / (3 * p["E"] * p["l"]))


def peak_displacement(p: Params) -> float:
    return p["lam"] * critical_strain(p) * p["L"]


def exact_homogeneous(p: Params, strains: list[float]) -> tuple[list[float], list[float]]:
    """Damage and stress of a homogeneous AT2 bar along a strain history."""
    history, damage, stress = 0.0, [], []
    for eps in strains:
        history = max(history, 0.5 * p["E"] * max(eps, 0.0) ** 2)
        d = 2 * history / (2 * history + p["Gc"] / p["l"])
        damage.append(d)
        stress.append(((1 - d) ** 2 if eps > 0 else 1.0) * p["E"] * eps)
    return damage, stress


def peak_stress(p: Params) -> float:
    """Strength of the homogeneous AT2 bar: (9/16) sqrt(E Gc / (3 l))."""
    return 9 / 16 * math.sqrt(p["E"] * p["Gc"] / (3 * p["l"]))


class PhaseFieldBar:
    """Finite elements, linear in u and d, with alternate minimisation per load step."""

    def __init__(self, elements: int = 20, dt: float = 0.0025, tolerance: float = 1e-10, max_iterations: int = 200) -> None:
        self.elements, self.dt, self.tolerance, self.max_iterations = elements, dt, tolerance, max_iterations
        self.cache: dict[tuple, tuple[list[float], list[list[float]], list[list[float]]]] = {}

    # material response, overridden by broken models
    def positive_energy(self, p: Params, eps: float) -> float:
        return 0.5 * p["E"] * max(eps, 0.0) ** 2

    def degradation(self, p: Params, d: float, eps: float) -> float:
        return (1 - d) ** 2 if eps > 0 else 1.0

    def update_history(self, old: float, current: float) -> float:
        return max(old, current)

    def solve(self, p: Params, ubars: list[float]) -> tuple[list[list[float]], list[list[float]]]:
        n, L = self.elements, p["L"]
        h = L / n
        d = [0.0] * (n + 1)
        u = [0.0] * (n + 1)
        history = [0.0] * n
        us, ds = [], []
        for ubar in ubars:
            for _ in range(self.max_iterations):
                u = self.mechanics(p, d, ubar, h)
                trial = [self.update_history(history[e], self.positive_energy(p, (u[e + 1] - u[e]) / h)) for e in range(n)]
                d_new = self.damage(p, trial, h)
                change = max(abs(a - b) for a, b in zip(d_new, d))
                d = d_new
                if change < self.tolerance:
                    break
            u = self.mechanics(p, d, ubar, h)
            history = [self.update_history(history[e], self.positive_energy(p, (u[e + 1] - u[e]) / h)) for e in range(n)]
            us.append(list(u))
            ds.append(list(d))
        return us, ds

    def mechanics(self, p: Params, d: list[float], ubar: float, h: float) -> list[float]:
        n = self.elements
        eps_guess = ubar / p["L"]
        stiffness = [self.degradation(p, 0.5 * (d[e] + d[e + 1]), eps_guess) * p["E"] / h for e in range(n)]
        if n == 1:
            return [0.0, ubar]
        lower = [0.0] + [-stiffness[i] for i in range(1, n - 1)]
        diag = [stiffness[i - 1] + stiffness[i] for i in range(1, n)]
        upper = [-stiffness[i] for i in range(1, n - 1)] + [0.0]
        rhs = [0.0] * (n - 1)
        rhs[-1] += stiffness[n - 1] * ubar
        return [0.0] + thomas(lower, diag, upper, rhs) + [ubar]

    def damage(self, p: Params, history: list[float], h: float) -> list[float]:
        """(Gc/l + 2H) d - Gc l d'' = 2H with natural ends, lumped reaction term."""
        n, Gc, l = self.elements, p["Gc"], p["l"]
        diag, lower, upper, rhs = [0.0] * (n + 1), [0.0] * (n + 1), [0.0] * (n + 1), [0.0] * (n + 1)
        for e in range(n):
            reaction = (Gc / l + 2 * history[e]) * h / 2
            diffusion = Gc * l / h
            for a in (e, e + 1):
                diag[a] += reaction + diffusion
                rhs[a] += 2 * history[e] * h / 2
            upper[e] -= diffusion
            lower[e + 1] -= diffusion
        return thomas(lower, diag, upper, rhs)

    def trajectory(self, p: Params) -> tuple[list[float], list[list[float]], list[list[float]]]:
        key = tuple(sorted((k, v) for k, v in p.items() if k != "t"))
        if key not in self.cache:
            steps = int(round(2.0 / self.dt))
            times = [self.dt * k for k in range(steps + 1)]
            us, ds = self.solve(p, [peak_displacement(p) * load_path(t) for t in times])
            self.cache[key] = (times, us, ds)
        return self.cache[key]

    def nodal_to_points(self, p: Params, u: list[float], d: list[float], xs: list[float]) -> dict[str, list[float]]:
        nodes = [p["L"] * i / self.elements for i in range(self.elements + 1)]
        uu = [interpolate(nodes, u, x) for x in xs]
        dd = [interpolate(nodes, d, x) for x in xs]
        h = p["L"] / self.elements
        sig = []
        for x in xs:
            e = min(max(int(x / h), 0), self.elements - 1)
            eps = (u[e + 1] - u[e]) / h
            sig.append(self.degradation(p, 0.5 * (d[e] + d[e + 1]), eps) * p["E"] * eps)
        return {"u": uu, "d": dd, "sigma": sig}

    def snapshot(self, p: Params, xs: list[float]) -> dict[str, list[float]]:
        t = p["t"]
        if t <= 0:
            return {"u": [0.0] * len(xs), "d": [0.0] * len(xs), "sigma": [0.0] * len(xs)}
        times, us, ds = self.trajectory(p)
        t = min(t, times[-1])
        k = min(int(t / self.dt), len(times) - 2)
        s = (t - times[k]) / self.dt
        u = [a + s * (b - a) for a, b in zip(us[k], us[k + 1])]
        d = [a + s * (b - a) for a, b in zip(ds[k], ds[k + 1])]
        return self.nodal_to_points(p, u, d, xs)

    def history(self, p: Params, xs: list[float], times: list[float], loads: dict[str, list[float]]) -> dict[str, list[Any]]:
        if "ubar" in loads:
            ubars = list(loads["ubar"])
        else:
            ubars = [peak_displacement(p) * load_path(t) for t in times]
        us, ds = self.solve(p, ubars)
        rows: dict[str, list[Any]] = {"u": [], "d": [], "sigma": []}
        for u, d in zip(us, ds):
            point_values = self.nodal_to_points(p, u, d, xs)
            for key in rows:
                rows[key].append(point_values[key])
        return rows

    def predict(self, case: dict[str, Any]) -> dict[str, list[Any]]:
        return transient_predict(self, case)


class DamageHealing(PhaseFieldBar):
    """Drives damage with the current strain energy instead of its history maximum."""

    def update_history(self, old: float, current: float) -> float:
        return current


class DamageInCompression(PhaseFieldBar):
    """Degrades and drives damage with the full strain energy, tension or compression."""

    def positive_energy(self, p: Params, eps: float) -> float:
        return 0.5 * p["E"] * eps * eps

    def degradation(self, p: Params, d: float, eps: float) -> float:
        return (1 - d) ** 2


class UndegradedStress(PhaseFieldBar):
    """Computes damage but never feeds it back into the stiffness: one-way coupling."""

    def degradation(self, p: Params, d: float, eps: float) -> float:
        return 1.0


# --------------------------------------------------------------------------
# 4. Fluid-structure: a pressure pulse from an acoustic fluid into an elastic bar
# --------------------------------------------------------------------------

ACOUSTIC_ELASTIC: Params = {
    "a": 1.0,
    "L": 3.0,
    "rho_s": 4000.0,
    "E_s": 1.875e9,
    "nu_s": 0.25,
    "rho_f": 1000.0,
    "c_f": 1500.0,
    "P": 1.0e5,
    "tp": 4.0e-4,
    "t": 2.0e-3,
}


def p_wave_modulus(p: Params) -> float:
    """Modulus of the laterally confined bar, E (1 - nu) / ((1 + nu)(1 - 2 nu))."""
    E, nu = p["E_s"], p["nu_s"]
    return E * (1 - nu) / ((1 + nu) * (1 - 2 * nu))


def inlet_pressure(p: Params, t: float) -> float:
    """The driving pulse: P sin^2(pi t / tp) for 0 < t < tp, zero otherwise."""
    if t <= 0.0 or t >= p["tp"]:
        return 0.0
    return p["P"] * math.sin(math.pi * t / p["tp"]) ** 2


def inlet_impulse(p: Params, t: float) -> float:
    """The integral of the inlet pressure from 0 to t."""
    tp = p["tp"]
    tau = min(max(t, 0.0), tp)
    return p["P"] * (tau / 2 - tp / (4 * math.pi) * math.sin(2 * math.pi * tau / tp))


def acoustic_horizon(p: Params, modulus: float) -> float:
    """Long enough for two passes through both media and back."""
    return 2.0 * ((p["L"] - p["a"]) / p["c_f"] + p["a"] / math.sqrt(modulus / p["rho_s"])) + p["tp"]


class AcousticElasticBar:
    """Exact solution by tracing every wave and its reflections.

    The bar 0 <= x <= a is elastic (density rho_s, laterally confined modulus
    M = p_wave_modulus), free at x = 0; the fluid a <= x <= L is acoustic
    (density rho_f, sound speed c_f), driven by the pressure pulse at x = L.
    In both media rho v_t = s_x and s_t = M v_x with the normal stress
    s = sigma in the bar and s = -p in the fluid, so a wave of stress s moves
    with speed c and velocity v = -s / Z (rightward) or s / Z (leftward),
    Z = rho c. At x = a the bar's stress equals ``kappa`` times the fluid's and
    its velocity ``mu`` times the fluid's (both 1 for a perfect interface); the
    reflection and transmission coefficients follow from those two conditions.
    The bar's fields (u, v, sigma) and the fluid's (p) are each defined on
    their own medium; outside it a model returns the value at the interface.
    """

    kappa = 1.0
    mu = 1.0
    one_way = False

    def __init__(self) -> None:
        self.cache: dict[tuple, tuple[float, list[list[tuple[float, float, float, float]]], list[tuple[float, float]]]] = {}

    def solid_modulus(self, p: Params) -> float:
        return p_wave_modulus(p)

    def media(self, p: Params) -> list[tuple[float, float]]:
        """(speed, impedance) of the bar and of the fluid."""
        M = self.solid_modulus(p)
        return [(math.sqrt(M / p["rho_s"]), math.sqrt(M * p["rho_s"])), (p["c_f"], p["rho_f"] * p["c_f"])]

    def scatter(self, medium: int, direction: int, amplitude: float, Z1: float, Z2: float) -> list[tuple[int, int, float]]:
        """The waves (medium, direction, amplitude) a wave starts when it reaches the end of its medium."""
        if medium == 0 and direction < 0:  # free end: s = 0
            return [(0, 1, -amplitude)]
        if medium == 1 and direction > 0:  # prescribed pressure: the outgoing wave is inverted
            return [(1, -1, -amplitude)]
        k, m = self.kappa, self.mu
        if medium == 1:  # a fluid wave reaches the bar
            if self.one_way:
                return [(1, 1, amplitude), (0, -1, 2.0 * amplitude)]
            return [(1, 1, (m * Z1 - k * Z2) / (m * Z1 + k * Z2) * amplitude),
                    (0, -1, 2.0 * k * m * Z1 / (m * Z1 + k * Z2) * amplitude)]
        if self.one_way:  # a bar wave reaches the interface
            return [(0, -1, -amplitude)]
        return [(0, -1, (k * Z2 - m * Z1) / (k * Z2 + m * Z1) * amplitude),
                (1, 1, 2.0 * Z2 / (k * Z2 + m * Z1) * amplitude)]

    def waves(self, p: Params, until: float) -> tuple[list[list[tuple[float, float, float, float]]], list[tuple[float, float]]]:
        """Per medium, the waves (direction, amplitude, origin, start) that start before ``until``."""
        key = tuple(sorted((k, v) for k, v in p.items() if k != "t"))
        if key in self.cache and self.cache[key][0] >= until:
            return self.cache[key][1], self.cache[key][2]
        media = self.media(p)
        horizon = max(until, acoustic_horizon(p, self.solid_modulus(p)))
        a, L = p["a"], p["L"]
        (c1, Z1), (c2, Z2) = media
        ends = {(0, -1): 0.0, (0, 1): a, (1, -1): a, (1, 1): L}
        found: list[list[tuple[float, float, float, float]]] = [[], []]
        pending = [(1, -1, 1.0, L, 0.0)]  # the source: s = -p_in(t - (L - x) / c_f)
        while pending:
            medium, direction, amplitude, origin, start = pending.pop()
            found[medium].append((float(direction), amplitude, origin, start))
            end = ends[(medium, direction)]
            hit = start + abs(end - origin) / (c1 if medium == 0 else c2)
            if hit > horizon:
                continue
            for child, sense, size in self.scatter(medium, direction, amplitude, Z1, Z2):
                if abs(size) > 1e-12:
                    pending.append((child, sense, size, end, hit))
        self.cache[key] = (horizon, found, media)
        return found, media

    def medium_state(self, p: Params, medium: int, x: float, t: float) -> tuple[float, float, float]:
        """Stress s, velocity v and displacement u in one medium at (x, t)."""
        found, media = self.waves(p, t)
        c, Z = media[medium]
        tp = p["tp"]
        s = v = u = 0.0
        for direction, amplitude, origin, start in found[medium]:
            tau = t - start - abs(x - origin) / c
            if tau <= 0.0:
                continue
            if tau < tp:
                stress = -amplitude * inlet_pressure(p, tau)
                s += stress
                v -= direction * stress / Z
            u += direction * amplitude * inlet_impulse(p, tau) / Z
        return s, v, u

    def snapshot(self, p: Params, xs: list[float]) -> dict[str, list[float]]:
        a, L, t = p["a"], p["L"], p["t"]
        out: dict[str, list[float]] = {"p": [], "u": [], "v": [], "sigma": []}
        for x in xs:
            s_fluid, _, _ = self.medium_state(p, 1, min(max(x, a), L), t)
            s, v, u = self.medium_state(p, 0, min(max(x, 0.0), a), t)
            out["p"].append(-s_fluid)
            out["sigma"].append(s)
            out["v"].append(v)
            out["u"].append(u)
        return out

    def history(self, p: Params, xs: list[float], times: list[float], loads: dict[str, list[float]]) -> dict[str, list[Any]]:
        if loads:
            raise ValueError("the acoustic-elastic bar is driven by its pulse only; load histories are not supported")
        rows: dict[str, list[Any]] = {"p": [], "u": [], "v": [], "sigma": []}
        for t in times:
            values = self.snapshot({**p, "t": t}, xs)
            for name in rows:
                rows[name].append(values[name])
        return rows

    def predict(self, case: dict[str, Any]) -> dict[str, list[Any]]:
        return transient_predict(self, case)


class AcousticElasticFE(AcousticElasticBar):
    """Linear finite elements, monolithic: displacement in the bar, pressure in the fluid.

    Bar: int rho_s u_tt w + int M u_x w_x + p(a) w(a) = 0. Fluid:
    int p_tt q / c_f^2 + int p_x q_x - rho_f u_tt(a) q(a) = 0 with p = p_in at
    x = L. Consistent mass, Newmark's average acceleration (beta 1/4, gamma 1/2),
    time step ``courant`` times the smaller element transit time. Each medium
    gets ``per_pulse`` elements over the length its wave covers during the
    pulse, c tp, unless a case sets that number as its ``resolution``.
    """

    def __init__(self, per_pulse: int = 40, courant: float = 0.5) -> None:
        super().__init__()
        self.per_pulse, self.courant = per_pulse, courant
        self.runs: dict[tuple, dict[str, Any]] = {}

    def coefficients(self, dt: float) -> tuple[float, float, float]:
        """Newmark with beta = 1/4: X_new solves (c0 M + K) X_new = F + M (c0 X + c1 V + c2 A)."""
        beta = 0.25
        return 1.0 / (beta * dt * dt), 1.0 / (beta * dt), 1.0 / (2 * beta) - 1.0

    def velocity(self, v: float, acc: float, acc_new: float, dt: float) -> float:
        return v + dt * 0.5 * (acc + acc_new)

    def run(self, p: Params, per_pulse: int, until: float) -> dict[str, Any]:
        key = (per_pulse, *sorted((k, v) for k, v in p.items() if k != "t"))
        if key in self.runs and self.runs[key]["times"][-1] >= until:
            return self.runs[key]
        a, L, rho_f, c_f = p["a"], p["L"], p["rho_f"], p["c_f"]
        M, rho_s = self.solid_modulus(p), p["rho_s"]
        c_s = math.sqrt(M / rho_s)
        ns = max(2, math.ceil(a * per_pulse / (c_s * p["tp"])))
        nf = max(2, math.ceil((L - a) * per_pulse / (c_f * p["tp"])))
        hs, hf = a / ns, (L - a) / nf
        dt = self.courant * min(hs / c_s, hf / c_f)
        horizon = max(until, acoustic_horizon(p, M))
        steps = int(math.ceil(horizon / dt))
        n = ns + nf + 2
        m_lo, m_di, m_up = [0.0] * n, [0.0] * n, [0.0] * n
        k_lo, k_di, k_up = [0.0] * n, [0.0] * n, [0.0] * n
        for e in range(ns + nf):
            solid = e < ns
            i = e if solid else e + 1  # the fluid's first node is node ns + 1
            mass = rho_s * hs / 6 if solid else hf / (6 * c_f * c_f)
            stiff = M / hs if solid else 1.0 / hf
            m_di[i] += 2 * mass
            m_di[i + 1] += 2 * mass
            m_up[i] += mass
            m_lo[i + 1] += mass
            k_di[i] += stiff
            k_di[i + 1] += stiff
            k_up[i] -= stiff
            k_lo[i + 1] -= stiff
        k_up[ns] += 1.0  # the fluid pressure loads the bar's end
        m_lo[ns + 1] -= rho_f  # the bar's acceleration drives the fluid's pressure gradient
        c0, c1, c2 = self.coefficients(dt)
        lo = [c0 * x + y for x, y in zip(m_lo, k_lo)]
        di = [c0 * x + y for x, y in zip(m_di, k_di)]
        up = [c0 * x + y for x, y in zip(m_up, k_up)]
        last = n - 1
        coupling = up[last - 1]
        up[last - 1], lo[last], di[last] = 0.0, 0.0, 1.0
        X, V, A = [0.0] * n, [0.0] * n, [0.0] * n
        times, states, rates = [0.0], [list(X)], [list(V)]
        for step in range(1, steps + 1):
            t = step * dt
            Y = [c0 * x + c1 * v + c2 * acc for x, v, acc in zip(X, V, A)]
            rhs = [m_di[i] * Y[i] + (m_lo[i] * Y[i - 1] if i > 0 else 0.0) + (m_up[i] * Y[i + 1] if i < last else 0.0)
                   for i in range(n)]
            pin = inlet_pressure(p, t)
            rhs[last] = pin
            rhs[last - 1] -= coupling * pin
            X_new = thomas(lo, di, up, rhs)
            A_new = [c0 * (xn - x) - c1 * v - c2 * acc for xn, x, v, acc in zip(X_new, X, V, A)]
            V = [self.velocity(v, acc, an, dt) for v, acc, an in zip(V, A, A_new)]
            X, A = X_new, A_new
            times.append(t)
            states.append(list(X))
            rates.append(list(V))
        result = {"times": times, "states": states, "rates": rates, "ns": ns, "nf": nf, "hs": hs, "hf": hf, "M": M}
        self.runs[key] = result
        return result

    def snapshot(self, p: Params, xs: list[float], per_pulse: int | None = None) -> dict[str, list[float]]:
        a, L, t = p["a"], p["L"], p["t"]
        run = self.run(p, per_pulse or self.per_pulse, t)
        times, ns, nf, hs, hf, M = run["times"], run["ns"], run["nf"], run["hs"], run["hf"], run["M"]
        k = min(max(int(t / times[1]), 0), len(times) - 2) if t > 0 else 0
        w = 0.0 if t <= 0 else (t - times[k]) / (times[k + 1] - times[k])
        X = [(1 - w) * x0 + w * x1 for x0, x1 in zip(run["states"][k], run["states"][k + 1])]
        V = [(1 - w) * x0 + w * x1 for x0, x1 in zip(run["rates"][k], run["rates"][k + 1])]
        solid_nodes = [i * hs for i in range(ns + 1)]
        fluid_nodes = [a + j * hf for j in range(nf + 1)]
        u, v, pressure = X[: ns + 1], V[: ns + 1], X[ns + 1 :]
        element = [M * (u[i + 1] - u[i]) / hs for i in range(ns)]
        sigma = [element[0]] + [0.5 * (element[i - 1] + element[i]) for i in range(1, ns)] + [element[-1]]
        out: dict[str, list[float]] = {"p": [], "u": [], "v": [], "sigma": []}
        for x in xs:
            xs_ = min(max(x, 0.0), a)
            out["p"].append(interpolate(fluid_nodes, pressure, min(max(x, a), L)))
            out["u"].append(interpolate(solid_nodes, u, xs_))
            out["v"].append(interpolate(solid_nodes, v, xs_))
            out["sigma"].append(interpolate(solid_nodes, sigma, xs_))
        return out

    def predict(self, case: dict[str, Any]) -> dict[str, list[Any]]:
        if "times" in case:
            return transient_predict(self, case)
        xs = [point[0] for point in case["points"]]
        return self.snapshot(case["parameters"], xs, int(case["resolution"]) if "resolution" in case else None)


class RigidWallFluid(AcousticElasticBar):
    """One-way coupling: the fluid reflects off the bar as off a rigid wall, and the
    bar is loaded by that wall pressure but never pushes back."""

    one_way = True


class TractionSignError(AcousticElasticBar):
    """The fluid pressure pulls the bar instead of pushing it: sigma = +p at the interface."""

    kappa = -1.0


class DensityInKinematics(AcousticElasticBar):
    """The kinematic condition p_x = -rho u_tt uses the bar's density instead of the fluid's."""

    def media(self, p: Params) -> list[tuple[float, float]]:
        self.mu = p["rho_f"] / p["rho_s"]
        return super().media(p)


class YoungModulusWaves(AcousticElasticBar):
    """Uses Young's modulus where the laterally confined bar needs E (1 - nu) / ((1 + nu)(1 - 2 nu))."""

    def solid_modulus(self, p: Params) -> float:
        return p["E_s"]


class BackwardEulerFE(AcousticElasticFE):
    """First-order implicit Euler in time instead of Newmark: numerical damping."""

    def coefficients(self, dt: float) -> tuple[float, float, float]:
        return 1.0 / (dt * dt), 1.0 / dt, 0.0

    def velocity(self, v: float, acc: float, acc_new: float, dt: float) -> float:
        return v + dt * acc_new


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------

PROBLEMS = {
    "thermoelastic-bilayer": {"nominal": BILAYER, "reference": ThermoelasticBilayer},
    "terzaghi-consolidation": {"nominal": CONSOLIDATION, "reference": Consolidation},
    "phase-field-bar": {"nominal": PHASE_FIELD, "reference": PhaseFieldBar},
    "acoustic-elastic-bar": {"nominal": ACOUSTIC_ELASTIC, "reference": AcousticElasticBar},
}
