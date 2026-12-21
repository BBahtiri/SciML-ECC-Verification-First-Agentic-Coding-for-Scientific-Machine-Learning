"""Reference models for the run-physics-audit self-test.

Each family has one correct model and broken models that each carry one
seeded defect. Every broken model stays within 1% of the correct model on
the family's validation cases, which is the kind of data a surrogate is
usually judged on, so a validation-error check alone passes it. The contract
named in ``BROKEN`` must still catch it.
"""

from __future__ import annotations

import math
from typing import Any

from physics_contracts import Tensor, matmul

# --------------------------------------------------------------------------
# Elastic bar: -(EA u')' = q on (0, L), u(0) = 0, EA u'(L) = P
# --------------------------------------------------------------------------

BAR = {"L": 2.0, "EA": 2.1e7, "q": 1000.0, "P": 5000.0}
BAR_TIP = (BAR["q"] * BAR["L"] ** 2 / 2 + BAR["P"] * BAR["L"]) / BAR["EA"]


class Bar:
    """The exact solution u = (q L x - q x^2 / 2 + P x) / EA."""

    def u(self, p: dict[str, float], x: float) -> float:
        return (p["q"] * p["L"] * x - p["q"] * x * x / 2 + p["P"] * x) / p["EA"]

    def predict(self, case: dict[str, Any]) -> dict[str, list[float]]:
        p = case["parameters"]
        return {"u": [self.u(p, point[0]) for point in case["points"]]}


class BoundaryOffset(Bar):
    """Moves the clamped end by 0.3% of the nominal tip displacement."""

    def u(self, p, x):
        return super().u(p, x) + 0.003 * BAR_TIP * (1 - x / p["L"])


class ResidualWiggle(Bar):
    """Adds a wave that keeps both ends but breaks the equilibrium equation."""

    def u(self, p, x):
        return super().u(p, x) + 0.003 * BAR_TIP * math.sin(2 * math.pi * x / p["L"])


class FluxImbalance(Bar):
    """Adds a smooth bend that the data barely sees; force balance fails on every interval."""

    def u(self, p, x):
        return super().u(p, x) + 0.003 * BAR_TIP * (x / p["L"]) ** 2


class QuadraticLoad(Bar):
    """Responds to the end force with a small quadratic term."""

    def u(self, p, x):
        return super().u(p, x) + 0.003 * BAR_TIP * (p["P"] / BAR["P"]) ** 2 * x / p["L"]


class ZeroLoadBias(Bar):
    """Predicts a small displacement even when no load acts."""

    def u(self, p, x):
        return super().u(p, x) + 0.003 * BAR_TIP * x / p["L"]


class HardCodedLength(Bar):
    """Uses the training length 2 m in place of L in one term: exact at L = 2 m."""

    def u(self, p, x):
        return (p["q"] * 2.0 * x - p["q"] * x * x / 2 + p["P"] * x) / p["EA"]


class OffsetOutsideNominal(Bar):
    """Exact for bars up to 3 m, offset at the clamp beyond: only a search finds it."""

    def u(self, p, x):
        offset = 0.005 * BAR_TIP * (1 - x / p["L"]) if p["L"] > 3.0 else 0.0
        return super().u(p, x) + offset


def bar_validation(model: Bar) -> float:
    """Largest relative error on a 3 x 3 grid of loads at the training length."""
    reference, worst = Bar(), 0.0
    points = [[BAR["L"] * i / 20] for i in range(21)]
    for q in (500.0, 1000.0, 1500.0):
        for force in (2500.0, 5000.0, 7500.0):
            case = {"parameters": {**BAR, "q": q, "P": force}, "points": points}
            exact, guess = reference.predict(case)["u"], model.predict(case)["u"]
            worst = max(worst, max(abs(a - b) for a, b in zip(exact, guess)) / max(abs(a) for a in exact))
    return worst


# --------------------------------------------------------------------------
# Heated rod with a uniform source: -k T'' = s, T(0) = T(L) = 0
# --------------------------------------------------------------------------

ROD = {"L": 1.0, "k": 50.0, "s": 1.0e4}
ROD_PEAK = ROD["s"] * ROD["L"] ** 2 / (8 * ROD["k"])


class Rod:
    def T(self, p: dict[str, float], x: float) -> float:
        return p["s"] * x * (p["L"] - x) / (2 * p["k"])

    def predict(self, case: dict[str, Any]) -> dict[str, list[float]]:
        p = case["parameters"]
        return {"T": [self.T(p, point[0]) for point in case["points"]]}


class MirrorAsymmetry(Rod):
    """Leans the temperature profile toward one end."""

    def T(self, p, x):
        L = p["L"]
        return super().T(p, x) + 0.05 * ROD_PEAK * x * (L - x) * (x - L / 2) / L**3


def rod_validation(model: Rod) -> float:
    reference, worst = Rod(), 0.0
    points = [[ROD["L"] * i / 20] for i in range(21)]
    for s in (5.0e3, 1.0e4, 1.5e4):
        case = {"parameters": {**ROD, "s": s}, "points": points}
        exact, guess = reference.predict(case)["T"], model.predict(case)["T"]
        worst = max(worst, max(abs(a - b) for a, b in zip(exact, guess)) / max(abs(a) for a in exact))
    return worst


# --------------------------------------------------------------------------
# Clamped bar heated uniformly: sigma = -E alpha dT, u = 0
# --------------------------------------------------------------------------

THERMO = {"L": 1.0, "E": 210e9, "alpha": 1.2e-5, "dT": 50.0}


class ThermoelasticBar:
    def sigma(self, p: dict[str, float]) -> float:
        return -p["E"] * p["alpha"] * p["dT"]

    def predict(self, case: dict[str, Any]) -> dict[str, list[float]]:
        p = case["parameters"]
        n = len(case["points"])
        return {"sigma": [self.sigma(p)] * n, "u": [0.0] * n}


class CouplingLeak(ThermoelasticBar):
    """Learned a stress that grows with temperature even when alpha is zero."""

    def sigma(self, p):
        return super().sigma(p) - p["E"] * 0.005 * THERMO["alpha"] * p["dT"]


def thermo_validation(model: ThermoelasticBar) -> float:
    reference, worst = ThermoelasticBar(), 0.0
    for dT in (10.0, 50.0, 100.0, 200.0):
        case = {"parameters": {**THERMO, "dT": dT}, "points": [[0.5]]}
        exact, guess = reference.predict(case)["sigma"][0], model.predict(case)["sigma"][0]
        worst = max(worst, abs(exact - guess) / abs(exact))
    return worst


# --------------------------------------------------------------------------
# Forced oscillator: m u'' + k u = F(t), integrated with Newmark's method
# --------------------------------------------------------------------------

OSCILLATOR = {"m": 1.0, "k": (2 * math.pi) ** 2}


class Oscillator:
    def load(self, force: list[float], n: int) -> float:
        return force[n]

    def predict(self, case: dict[str, Any]) -> dict[str, list[list[float]]]:
        p, times, force = case["parameters"], case["times"], case["loads"]["F"]
        m, k = p["m"], p["k"]
        u, v = 0.0, 0.0
        a = (self.load(force, 0) - k * u) / m
        history = [[u]]
        for n in range(1, len(times)):
            dt = times[n] - times[n - 1]
            predictor = u + dt * v + dt * dt * 0.25 * a
            a_next = (self.load(force, n) - k * predictor) / (m + k * 0.25 * dt * dt)
            u = predictor + 0.25 * dt * dt * a_next
            v = v + dt * 0.5 * (a + a_next)
            a = a_next
            history.append([u])
        return {"u": history}


class FutureLoadLeak(Oscillator):
    """Smooths the load with a centred window, so each step sees the next load."""

    def load(self, force, n):
        later = force[min(n + 1, len(force) - 1)]
        earlier = force[max(n - 1, 0)]
        return 0.25 * earlier + 0.5 * force[n] + 0.25 * later


def oscillator_validation(model: Oscillator) -> float:
    reference, worst = Oscillator(), 0.0
    times = [2.0 * n / 80 for n in range(81)]
    for amplitude, frequency in ((50.0, 0.25), (100.0, 0.5), (80.0, 0.4)):
        force = [amplitude * math.sin(2 * math.pi * frequency * t) for t in times]
        case = {"parameters": OSCILLATOR, "points": [[0.0]], "times": times, "loads": {"F": force}}
        exact = [row[0] for row in reference.predict(case)["u"]]
        guess = [row[0] for row in model.predict(case)["u"]]
        worst = max(worst, max(abs(a - b) for a, b in zip(exact, guess)) / max(abs(a) for a in exact))
    return worst


# --------------------------------------------------------------------------
# Material models, small strain in three dimensions
# --------------------------------------------------------------------------

MATERIAL = {"E": 210e9, "nu": 0.3, "eta": 6.7e7, "kappa0": 1e-4, "kappaf": 1e-3}


def lame(p: dict[str, float]) -> tuple[float, float]:
    E, nu = p["E"], p["nu"]
    return E * nu / ((1 + nu) * (1 - 2 * nu)), E / (2 * (1 + nu))


def elastic_stress(p: dict[str, float], e: Tensor) -> Tensor:
    lam, mu = lame(p)
    trace = e[0][0] + e[1][1] + e[2][2]
    return [[lam * trace * (i == j) + 2 * mu * e[i][j] for j in range(3)] for i in range(3)]


def energy(e: Tensor, s: Tensor) -> float:
    return 0.5 * sum(e[i][j] * s[i][j] for i in range(3) for j in range(3))


class Elastic:
    def respond(self, path: dict[str, Any]) -> dict[str, Any]:
        p = path["parameters"]
        stress = [self.stress(p, e) for e in path["strain"]]
        return {"stress": stress, "energy": [energy(e, s) for e, s in zip(path["strain"], stress)]}

    def stress(self, p: dict[str, float], e: Tensor) -> Tensor:
        return elastic_stress(p, e)


class FrameDependent(Elastic):
    """Adds stiffness along a fixed laboratory axis, so the law depends on orientation."""

    def stress(self, p, e):
        s = elastic_stress(p, e)
        s[0][0] += 0.005 * p["E"] * e[0][0]
        return s


class Viscoelastic:
    """Kelvin-Voigt: sigma = C eps + eta d(eps)/dt, rate by backward difference."""

    def rate(self, strain: list[Tensor], times: list[float], n: int) -> Tensor:
        if n == 0:
            return [[0.0] * 3 for _ in range(3)]
        dt = times[n] - times[n - 1]
        return [[(strain[n][i][j] - strain[n - 1][i][j]) / dt for j in range(3)] for i in range(3)]

    def viscosity(self, p: dict[str, float]) -> float:
        return p["eta"]

    def respond(self, path: dict[str, Any]) -> dict[str, Any]:
        p, strain, times = path["parameters"], path["strain"], path["times"]
        stress, free_energy = [], []
        for n, e in enumerate(strain):
            elastic = elastic_stress(p, e)
            rate = self.rate(strain, times, n)
            stress.append([[elastic[i][j] + self.viscosity(p) * rate[i][j] for j in range(3)] for i in range(3)])
            free_energy.append(energy(e, elastic))
        return {"stress": stress, "energy": free_energy}


class NegativeViscosity(Viscoelastic):
    """Flips the sign of the viscous stress, so cycles create energy."""

    def viscosity(self, p):
        return -p["eta"]


class CentralRate(Viscoelastic):
    """Takes the strain rate by central difference, which needs the next strain."""

    def rate(self, strain, times, n):
        if n == 0 or n == len(strain) - 1:
            return super().rate(strain, times, n)
        dt = times[n + 1] - times[n - 1]
        return [[(strain[n + 1][i][j] - strain[n - 1][i][j]) / dt for j in range(3)] for i in range(3)]


class Damage:
    """Isotropic damage driven by the largest equivalent strain reached so far."""

    def driver(self, history: list[float]) -> float:
        return max(history)

    def respond(self, path: dict[str, Any]) -> dict[str, Any]:
        p = path["parameters"]
        history, stress, damage = [], [], []
        for e in path["strain"]:
            history.append(math.sqrt(sum(e[i][j] ** 2 for i in range(3) for j in range(3))))
            kappa = self.driver(history)
            d = 1.0 - math.exp(-max(kappa - p["kappa0"], 0.0) / p["kappaf"])
            elastic = elastic_stress(p, e)
            stress.append([[(1 - d) * elastic[i][j] for j in range(3)] for i in range(3)])
            damage.append(d)
        return {"stress": stress, "damage": damage}


class DamageHealing(Damage):
    """Uses the current strain instead of its history, so damage heals on unloading."""

    def driver(self, history):
        return history[-1]


def uniaxial_path(amplitude: float, steps: int = 20, cycles: float = 0.0) -> tuple[list[Tensor], list[float]]:
    times = [n / steps for n in range(steps + 1)]
    if cycles:
        values = [amplitude * math.sin(2 * math.pi * cycles * t) for t in times]
    else:
        values = [amplitude * t for t in times]
    return [[[v, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]] for v in values], times


def material_validation(model: Any, reference: Any, cyclic: bool = False, amplitude: float = 1e-3) -> float:
    """Largest relative stress error on uniaxial tests along the laboratory x axis."""
    worst = 0.0
    for scale in (0.5, 1.0, 2.0):
        strain, times = uniaxial_path(amplitude * scale, 40, 1.0 if cyclic else 0.0)
        path = {"parameters": MATERIAL, "strain": strain, "times": times}
        exact, guess = reference.respond(path)["stress"], model.respond(path)["stress"]
        peak = max(abs(s[0][0]) for s in exact)
        worst = max(worst, max(abs(a[i][j] - b[i][j]) for a, b in zip(exact, guess) for i in range(3) for j in range(3)) / peak)
    return worst


# --------------------------------------------------------------------------
# Discretised bar evaluated at a chosen resolution, as an operator would be
# --------------------------------------------------------------------------


class DiscretisedBar(Bar):
    """Nodal values on n elements, interpolated linearly: error falls as h^2."""

    def at_resolution(self, p: dict[str, float], x: float, n: int) -> float:
        h = p["L"] / n
        i = min(int(x / h), n - 1)
        x0, x1 = i * h, (i + 1) * h
        w = (x - x0) / h
        return (1 - w) * self.u(p, x0) + w * self.u(p, x1)

    def predict(self, case: dict[str, Any]) -> dict[str, list[float]]:
        p, n = case["parameters"], int(case.get("resolution", 32))
        return {"u": [self.at_resolution(p, point[0], n) for point in case["points"]]}


class ResolutionJump(DiscretisedBar):
    """Adds a grid-scale wiggle learned at the training resolution; it does not shrink."""

    def at_resolution(self, p, x, n):
        return super().at_resolution(p, x, n) + 0.002 * BAR_TIP * math.sin(n * math.pi * x / p["L"]) ** 2


def resolution_validation(model: DiscretisedBar) -> float:
    reference, worst = Bar(), 0.0
    points = [[BAR["L"] * (i + 0.37) / 10] for i in range(10)]
    case = {"parameters": BAR, "points": points, "resolution": 32}
    exact, guess = reference.predict(case)["u"], model.predict(case)["u"]
    worst = max(abs(a - b) for a, b in zip(exact, guess)) / max(abs(a) for a in exact)
    return worst


def matrix_rotation_check() -> bool:
    """Guard for the tensor helpers: a rotation matrix times its transpose is the identity."""
    from physics_contracts import rotation, transpose

    r = rotation([1, 2, 3], 40.0)
    product = matmul(r, transpose(r))
    return all(abs(product[i][j] - (1.0 if i == j else 0.0)) < 1e-12 for i in range(3) for j in range(3))
