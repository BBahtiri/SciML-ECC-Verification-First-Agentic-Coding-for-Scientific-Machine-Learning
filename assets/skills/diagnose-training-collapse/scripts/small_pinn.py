"""A physics-informed network with one hidden layer, in pure Python.

It solves a2 u'' + a1 u' + g(u) = f on 0 <= x <= T with Adam and exact
derivatives, and records what triage.py needs. It exists for the reference
case, where the cause of every failure is known, and is far too slow for
real problems.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Callable

FRESH = 128  # evenly spaced points for the residual, never used for training
Function = Callable[[float], float]


@dataclass(frozen=True)
class Problem:
    exact: Function
    f: Function
    a2: float = 0.0
    a1: float = 0.0
    g: Function = lambda u: 0.0
    dg: Function = lambda u: 0.0
    end: float = 1.0
    start_value: float | None = None  # built into the network: u = start_value + x n(x)
    conditions: dict[str, tuple[float, float]] = field(default_factory=dict)  # in the loss: name -> (x, value)
    in_time: bool = False


@dataclass(frozen=True)
class Training:
    neurons: int = 14
    points: int = 32
    steps: int = 2000
    rate: float = 0.01
    condition_weight: float = 1.0
    frequency: float = 2.0  # spread of the input weights
    windows: int = 1  # more than one: march through time
    seed: int = 0


class Network:
    def __init__(self, problem: Problem, setup: Training, begin: float, length: float, start_value: float | None) -> None:
        rng = random.Random(setup.seed)
        n = setup.neurons
        self.w = [rng.gauss(0, setup.frequency) for _ in range(n)]
        self.b = [-w * rng.random() for w in self.w]
        self.a = [rng.gauss(0, 1 / math.sqrt(n)) for _ in range(n)]
        self.c = [0.0]
        self.problem, self.begin, self.length, self.start_value = problem, begin, length, start_value

    def value(self, x: float) -> float:
        n = self.c[0] + sum(a * math.tanh(w * x + b) for a, w, b in zip(self.a, self.w, self.b))
        return n if self.start_value is None else self.start_value + x * n

    def prepare(self, xs: list[float]) -> list[tuple[float, float, float, float]]:
        """The equation as c2 n'' + c1 n' + c0 n - f at every point, for the network's own output n."""
        p, h = self.problem, self.length
        if self.start_value is None:
            return [(p.a2 / h**2, p.a1 / h, 0.0, p.f(self.begin + x * h)) for x in xs]
        return [(p.a2 * x / h**2, p.a1 * x / h + 2 * p.a2 / h**2, p.a1 / h, p.f(self.begin + x * h)) for x in xs]

    def residual(self, xs: list[float], prepared: list[tuple[float, float, float, float]]) -> tuple[list[float], list[float], list[list[float]]]:
        second = self.problem.a2 != 0
        n, n1, n2 = [self.c[0]] * len(xs), [0.0] * len(xs), [0.0] * len(xs)
        states = []
        for w, b, a in zip(self.w, self.b, self.a):
            s = [math.tanh(w * x + b) for x in xs]
            states.append(s)
            aw = a * w
            n = [y + a * v for y, v in zip(n, s)]
            n1 = [y + aw * (1 - v * v) for y, v in zip(n1, s)]
            if second:
                aww = -2 * aw * w
                n2 = [y + aww * v * (1 - v * v) for y, v in zip(n2, s)]
        u = n if self.start_value is None else [self.start_value + x * y for x, y in zip(xs, n)]
        g = self.problem.g
        r = [c2 * y2 + c1 * y1 + c0 * y + g(v) - f for (c2, c1, c0, f), y, y1, y2, v in zip(prepared, n, n1, n2, u)]
        return r, u, states

    def equation_gradient(self, xs: list[float], prepared: list[tuple[float, float, float, float]]) -> tuple[float, list[list[float]]]:
        r, u, states = self.residual(xs, prepared)
        dg, count, second = self.problem.dg, len(xs), self.problem.a2 != 0
        q0 = [2 * e / count * (c[2] + dg(v) * (1.0 if self.start_value is None else x)) for e, c, v, x in zip(r, prepared, u, xs)]
        q1 = [2 * e / count * c[1] for e, c in zip(r, prepared)]
        q2 = [2 * e / count * c[0] for e, c in zip(r, prepared)]
        dw, db, da = [], [], []
        for w, a, s in zip(self.w, self.a, states):
            gw = gb = ga = 0.0
            if second:
                for x, v, p0, p1, p2 in zip(xs, s, q0, q1, q2):
                    d = 1 - v * v
                    d2 = -2 * v * d
                    inner = d * p0 + w * d2 * p1 + w * w * (4 * v * v - 2 * d) * d * p2
                    gb += inner
                    gw += x * inner + d * p1 + 2 * w * d2 * p2
                    ga += v * p0 + w * d * p1 + w * w * d2 * p2
            else:
                for x, v, p0, p1 in zip(xs, s, q0, q1):
                    d = 1 - v * v
                    inner = d * (p0 - 2 * w * v * p1)
                    gb += inner
                    gw += x * inner + d * p1
                    ga += v * p0 + w * d * p1
            dw.append(a * gw)
            db.append(a * gb)
            da.append(ga)
        return sum(e * e for e in r) / count, [dw, db, da, [sum(q0)]]

    def condition_gradient(self, x: float, value: float, share: float) -> tuple[float, list[list[float]]]:
        miss = self.value(x) - value
        s = [math.tanh(w * x + b) for w, b in zip(self.w, self.b)]
        scale = 2 * miss * share
        db = [scale * a * (1 - v * v) for a, v in zip(self.a, s)]
        return share * miss * miss, [[x * v for v in db], db, [scale * v for v in s], [scale]]


def norm(gradient: list[list[float]]) -> float:
    return math.sqrt(sum(v * v for part in gradient for v in part))


def train_window(problem: Problem, setup: Training, begin: float, length: float, start_value: float | None, steps: int, points: int) -> dict[str, Any]:
    network = Network(problem, setup, begin, length, start_value)
    xs = [(i + 0.5) / points for i in range(points)]
    fresh = [(i + 0.5) / FRESH for i in range(FRESH)]
    at_points, at_fresh = network.prepare(xs), network.prepare(fresh)
    start = network.residual(fresh, at_fresh)[0]
    parts = [network.w, network.b, network.a, network.c]
    mean, square = [[0.0] * len(p) for p in parts], [[0.0] * len(p) for p in parts]
    history: dict[str, Any] = {"step": [], "terms": {name: {"loss": [], "gradient_norm": []} for name in ("equation", *problem.conditions)}}
    every = max(1, steps // 20)
    for step in range(steps + 1):
        terms = {"equation": network.equation_gradient(xs, at_points)}
        for name, (x, value) in problem.conditions.items():
            terms[name] = network.condition_gradient(x, value, setup.condition_weight / len(problem.conditions))
        if step % every == 0:
            history["step"].append(step)
            for name, (loss, gradient) in terms.items():
                history["terms"][name]["loss"].append(loss)
                history["terms"][name]["gradient_norm"].append(norm(gradient))
        if step == steps:
            break
        rate = setup.rate * (1.0 if step < 0.6 * steps else 0.3 if step < 0.85 * steps else 0.1)
        fix_mean, fix_square = 1 - 0.9 ** (step + 1), 1 - 0.999 ** (step + 1)
        for k, part in enumerate(parts):
            for j in range(len(part)):
                g = sum(gradient[k][j] for _, gradient in terms.values())
                mean[k][j] = 0.9 * mean[k][j] + 0.1 * g
                square[k][j] = 0.999 * square[k][j] + 0.001 * g * g
                part[j] -= rate * mean[k][j] / fix_mean / (math.sqrt(square[k][j] / fix_square) + 1e-8)
    end = network.residual(fresh, at_fresh)[0]
    trained = network.residual(xs, at_points)[0]
    return {"history": history, "start": start, "end": end, "trained": trained, "x": [begin + x * length for x in fresh],
            "u": [network.value(x) for x in fresh], "last": network.value(1.0), "network": network}


def rms(values: list[float]) -> float:
    return math.sqrt(sum(v * v for v in values) / len(values))


def known_field_residual(problem: Problem, points: int = 50, step: float = 1e-4) -> float:
    """Largest residual of the exact solution, with central differences."""
    worst = 0.0
    for i in range(points):
        x, u = (i + 0.5) / points * problem.end, problem.exact
        first, second = (u(x + step) - u(x - step)) / (2 * step), (u(x + step) - 2 * u(x) + u(x - step)) / step**2
        worst = max(worst, abs(problem.a2 * second + problem.a1 * first + problem.g(u(x)) - problem.f(x)))
    return worst


def train(problem: Problem, setup: Training) -> tuple[dict[str, Any], float]:
    """Train and return the measurements for triage.py and the true relative error."""
    windows, value = [], problem.start_value
    for k in range(setup.windows):
        length = problem.end / setup.windows
        windows.append(train_window(problem, setup, k * length, length, value, setup.steps // setup.windows, max(8, setup.points // setup.windows)))
        value = windows[-1]["last"]
    joined = {key: [v for w in windows for v in w[key]] for key in ("start", "end", "trained", "x", "u")}
    exact = [problem.exact(x) for x in joined["x"]]
    error = rms([u - e for u, e in zip(joined["u"], exact)]) / rms(exact)
    count = len(joined["u"])
    spacing = problem.end / count
    slopes = [(joined["u"][min(i + 1, count - 1)] - joined["u"][max(i - 1, 0)]) / (spacing * (min(i + 1, count - 1) - max(i - 1, 0))) for i in range(count)]
    largest = max(rms([problem.f(x) for x in joined["x"]]), rms([problem.a1 * s for s in slopes]), rms([problem.g(u) for u in joined["u"]]))
    data: dict[str, Any] = {
        "equation_check": {"residual": known_field_residual(problem), "largest_term": max(abs(problem.f(x)) + abs(problem.g(problem.exact(x))) for x in joined["x"])},
        "history": windows[-1]["history"],
        "residual": {"largest_term": largest, "training_points": rms(joined["trained"]), "fresh_points": rms(joined["end"]),
                     "lines": [{"axis": "time" if problem.in_time else "x", "start": joined["start"], "end": joined["end"]}]},
    }
    if problem.in_time:
        slices, size = 20, count // 20
        data["residual"]["in_time"] = [rms(joined["end"][i * size : (i + 1) * size]) for i in range(slices)]
    if problem.conditions:
        scale = max(exact) - min(exact)
        network = windows[-1]["network"]
        data["conditions"] = {name: {"mismatch": abs(network.value(x) - v), "scale": scale} for name, (x, v) in problem.conditions.items()}
    return data, error
