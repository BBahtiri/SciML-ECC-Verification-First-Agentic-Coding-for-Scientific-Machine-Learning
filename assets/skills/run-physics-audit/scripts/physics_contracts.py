"""Executable physics contracts for black-box models, in pure Python.

A contract in a problem spec can carry a ``probe``: the name of one check in
``CHECKS`` and its arguments. Each check measures how far a model is from
satisfying the contract, using only the model's own predictions, so no
reference solution is needed. ``audit_contract`` runs one probe at the
nominal parameters and then searches the parameter ranges of the spec for the
inputs that violate it most.

Models are reached through an adapter module (see ``references/adapter.md``):

* ``predict(case) -> {field: values}`` for field models. ``case`` holds
  ``parameters``, ``points`` (a list of coordinate lists) and, for transient
  models, ``times`` and ``loads`` (one value per time per load). Steady fields
  return one value per point; transient fields return one list per time.
* ``respond(path) -> {"stress": [...], ...}`` for material models. ``path``
  holds ``parameters``, ``strain`` (3x3 tensors) and ``times``. ``energy``
  (free energy per step) and ``damage`` are optional outputs.
* ``residual(case) -> {"residual": [...], "scale": float}``, optional, for
  operators the built-in one-dimensional checks cannot express.

Expressions in probe arguments may use the spec parameters, the coordinates
``x``, ``y``, ``z``, the time ``t``, ``pi``, ``e`` and ``sin``, ``cos``,
``tan``, ``exp``, ``log``, ``sqrt``, ``abs``, ``tanh``, ``min``, ``max``.
Quantities on one-dimensional fields may also use ``<field>_x`` and
``<field>_xx``, computed by finite differences of the prediction, and, when
the model takes the time as a parameter ``t``, ``<field>_t`` and
``<field>_xt``. A probe with ``fields`` (a list) may combine several fields in
one expression, for coupled problems. A probe may also ``fix`` parameters, as
expressions in the others, before the check runs.
"""

from __future__ import annotations

import ast
import math
import operator
import random
from dataclasses import dataclass, field
from typing import Any, Callable

Params = dict[str, float]
Tensor = list[list[float]]
TINY = 1e-300


class ContractError(ValueError):
    """A probe whose arguments or model outputs cannot be evaluated."""


class NonFiniteOutput(ArithmeticError):
    """A model returned NaN or infinity: the contract fails with an infinite violation."""


def all_finite(values: Any) -> bool:
    """True when every number in a (nested) list of outputs is finite."""
    if isinstance(values, (int, float)):
        return math.isfinite(values)
    if isinstance(values, (str, bytes, dict)) or not hasattr(values, "__iter__"):
        return True
    return all(all_finite(value) for value in values)


# --------------------------------------------------------------------------
# Expressions
# --------------------------------------------------------------------------

FUNCTIONS: dict[str, Callable[..., float]] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "exp": math.exp,
    "log": math.log,
    "sqrt": math.sqrt,
    "abs": abs,
    "tanh": math.tanh,
    "min": min,
    "max": max,
}
CONSTANTS = {"pi": math.pi, "e": math.e}
BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}

Expression = Callable[[dict[str, float]], float]


def compile_expression(text: Any) -> Expression:
    """Compile an arithmetic expression; anything but arithmetic is refused."""
    if isinstance(text, bool):
        raise ContractError(f"expected a number or expression, got {text!r}")
    if isinstance(text, (int, float)):
        value = float(text)
        return lambda env: value
    source = str(text)
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as error:
        raise ContractError(f"cannot parse expression {source!r}") from error

    def build(node: ast.AST) -> Expression:
        if isinstance(node, ast.Expression):
            return build(node.body)
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)
        ):
            constant = float(node.value)
            return lambda env: constant
        if isinstance(node, ast.Name):
            name = node.id
            if name in CONSTANTS:
                constant = CONSTANTS[name]
                return lambda env: constant

            def lookup(env: dict[str, float]) -> float:
                try:
                    return env[name]
                except KeyError:
                    raise ContractError(f"unknown name {name!r} in {source!r}") from None

            return lookup
        if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
            left, right, apply = build(node.left), build(node.right), BINARY[type(node.op)]
            return lambda env: apply(left(env), right(env))
        if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
            operand, apply_unary = build(node.operand), UNARY[type(node.op)]
            return lambda env: apply_unary(operand(env))
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in FUNCTIONS
            and not node.keywords
        ):
            function = FUNCTIONS[node.func.id]
            arguments = [build(argument) for argument in node.args]
            return lambda env: function(*(argument(env) for argument in arguments))
        raise ContractError(f"unsupported syntax in expression {source!r}")

    return build(tree)


def evaluate(text: Any, env: dict[str, float]) -> float:
    return compile_expression(text)(env)


def names_in(text: Any) -> set[str]:
    if not isinstance(text, str):
        return set()
    return {node.id for node in ast.walk(ast.parse(text, mode="eval")) if isinstance(node, ast.Name)}


# --------------------------------------------------------------------------
# Models, points and measurements
# --------------------------------------------------------------------------


@dataclass
class Model:
    """The callables an adapter module exposes."""

    predict: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    respond: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    residual: Callable[[dict[str, Any]], dict[str, Any]] | None = None

    def field(
        self,
        name: str,
        params: Params,
        points: list[list[float]],
        times: list[float] | None = None,
        loads: dict[str, list[float]] | None = None,
        resolution: int | None = None,
    ) -> list[Any]:
        return self.fields([name], params, points, times, loads, resolution)[name]

    def fields(
        self,
        names: list[str],
        params: Params,
        points: list[list[float]],
        times: list[float] | None = None,
        loads: dict[str, list[float]] | None = None,
        resolution: int | None = None,
    ) -> dict[str, list[Any]]:
        if self.predict is None:
            raise ContractError("this check needs a field model: the adapter defines no predict(case)")
        case: dict[str, Any] = {"parameters": dict(params), "points": [list(p) for p in points]}
        if times is not None:
            case["times"] = list(times)
        if loads is not None:
            case["loads"] = {key: list(values) for key, values in loads.items()}
        if resolution is not None:
            case["resolution"] = resolution
        output = self.predict(case)
        expected = len(times) if times is not None else len(points)
        result = {}
        for name in names:
            if name not in output:
                raise ContractError(f"model output has no field {name!r}")
            values = list(output[name])
            if len(values) != expected:
                raise ContractError(f"field {name!r} has {len(values)} entries, expected {expected}")
            if not all_finite(values):
                raise NonFiniteOutput(f"field {name!r} has non-finite values")
            result[name] = values
        return result

    def material(self, params: Params, strain: list[Tensor], times: list[float]) -> dict[str, Any]:
        if self.respond is None:
            raise ContractError("this check needs a material model: the adapter defines no respond(path)")
        output = self.respond({"parameters": dict(params), "strain": strain, "times": list(times)})
        if "stress" not in output or len(output["stress"]) != len(strain):
            raise ContractError("respond(path) must return one stress tensor per strain step")
        if not all_finite(output["stress"]):
            raise NonFiniteOutput("stress has non-finite values")
        return output


@dataclass
class Measurement:
    """How far a model is from a contract, before tolerances are applied."""

    absolute: float
    scale: float
    detail: dict[str, Any] = field(default_factory=dict)

    def violation(self, relative: bool) -> float:
        if not relative:
            return self.absolute
        if self.scale > TINY:
            return self.absolute / self.scale
        return 0.0 if self.absolute <= TINY else math.inf


def coordinates(point: list[float]) -> dict[str, float]:
    return dict(zip(("x", "y", "z"), point))


def resolve_points(spec: Any, params: Params) -> list[list[float]]:
    """Points as a list of coordinate lists, {"linspace": [start, stop, count]} or
    {"geomspace": [start, stop, count]} (both ends positive)."""
    if isinstance(spec, dict) and "linspace" in spec:
        start, stop, count = spec["linspace"]
        a, b, n = evaluate(start, params), evaluate(stop, params), int(count)
        if n < 2:
            raise ContractError("linspace needs at least two points")
        return [[a + (b - a) * i / (n - 1)] for i in range(n)]
    if isinstance(spec, dict) and "geomspace" in spec:
        start, stop, count = spec["geomspace"]
        a, b, n = evaluate(start, params), evaluate(stop, params), int(count)
        if n < 2 or a <= 0 or b <= 0:
            raise ContractError("geomspace needs at least two points and positive ends")
        return [[a * (b / a) ** (i / (n - 1))] for i in range(n)]
    if not isinstance(spec, list) or not spec:
        raise ContractError("points must be a non-empty list or a linspace")
    return [[evaluate(coordinate, params) for coordinate in point] for point in spec]


def resolve_times(spec: Any, params: Params) -> list[float]:
    return [point[0] for point in resolve_points(spec, params)]


def max_abs(values: list[float]) -> float:
    return max((abs(v) for v in values), default=0.0)


def scale_or(args: dict[str, Any], params: Params, default: float) -> float:
    return abs(evaluate(args["scale"], params)) if "scale" in args else default


def quantity_values(
    model: Model,
    args: dict[str, Any],
    params: Params,
    points: list[list[float]],
    expression: Any,
) -> list[float]:
    """Evaluate an expression in the fields, their derivatives and the coordinates.

    The fields are ``args["fields"]`` or ``[args["field"]]``. Space derivatives
    use the stencil in ``args["stencil"]`` with step ``args["step"]``; time
    derivatives (``_t``, and ``_xt``) use differences in the parameter ``t``
    with the stencil ``args["time_stencil"]`` (central, backward or forward) and
    step ``args["time_step"]`` (default 1e-3 t).
    """
    names = list(args.get("fields") or [args["field"]])
    compiled = compile_expression(expression)
    used = names_in(expression)
    space = any(f"{n}_x" in used or f"{n}_xx" in used or f"{n}_xt" in used for n in names)
    timed = any(f"{n}_t" in used or f"{n}_xt" in used for n in names)
    if space and any(len(p) != 1 for p in points):
        raise ContractError("derivatives are built in for one-dimensional fields only")

    if space:
        span = max(p[0] for p in points) - min(p[0] for p in points)
        h = evaluate(args["step"], params) if "step" in args else 1e-3 * (span or 1.0)
        side = args.get("stencil", "central")
        if side not in STENCILS:
            raise ContractError(f"stencil must be one of {sorted(STENCILS)}")
        offsets, first, second = STENCILS[side]
        stencil = [[p[0] + k * h] for p in points for k in offsets]
        width = len(offsets)

    def snapshot(at: Params) -> list[dict[str, float]]:
        if not space:
            values = model.fields(names, at, points)
            return [{n: values[n][i] for n in names} for i in range(len(points))]
        values = model.fields(names, at, stencil)
        rows = []
        for i in range(len(points)):
            row = {}
            for n in names:
                local = values[n][width * i : width * (i + 1)]
                row[n] = local[offsets.index(0)]
                row[f"{n}_x"] = sum(c * v for c, v in zip(first, local)) / h
                row[f"{n}_xx"] = sum(c * v for c, v in zip(second, local)) / (h * h)
            rows.append(row)
        return rows

    rows = snapshot(params)
    if timed:
        if "t" not in params:
            raise ContractError("time derivatives need the time as a parameter t")
        t = params["t"]
        dt = evaluate(args["time_step"], params) if "time_step" in args else 1e-3 * (abs(t) or 1.0)
        side = args.get("time_stencil", "central")
        if side not in TIME_STENCILS:
            raise ContractError(f"time_stencil must be one of {sorted(TIME_STENCILS)}")
        shifted = {k: (rows if k == 0 else snapshot({**params, "t": t + k * dt})) for k, _ in TIME_STENCILS[side]}
        keys = [n for n in names] + ([f"{n}_x" for n in names] if space else [])
        for i, row in enumerate(rows):
            rates = {key: sum(w * shifted[k][i][key] for k, w in TIME_STENCILS[side]) / dt for key in keys}
            for n in names:
                row[f"{n}_t"] = rates[n]
                if space:
                    row[f"{n}_xt"] = rates[f"{n}_x"]
    return [compiled({**params, **coordinates(p), **row}) for p, row in zip(points, rows)]


# Second-order first derivatives in time: (offset in steps, weight). One-sided
# stencils let a check differentiate at the ends of a model's time range.
TIME_STENCILS: dict[str, tuple[tuple[int, float], ...]] = {
    "central": ((1, 0.5), (-1, -0.5)),
    "backward": ((0, 1.5), (-1, -2.0), (-2, 0.5)),
    "forward": ((0, -1.5), (1, 2.0), (2, -0.5)),
}

# Second-order finite differences: offsets in steps of h, then the weights of
# the first and the second derivative. One-sided stencils stay inside the
# domain at a boundary point ("backward" at the right end, "forward" at the left).
STENCILS: dict[str, tuple[tuple[int, ...], tuple[float, ...], tuple[float, ...]]] = {
    "central": ((-1, 0, 1), (-0.5, 0.0, 0.5), (1.0, -2.0, 1.0)),
    "backward": ((-3, -2, -1, 0), (0.0, 0.5, -2.0, 1.5), (-1.0, 4.0, -5.0, 2.0)),
    "forward": ((0, 1, 2, 3), (-1.5, 2.0, -0.5, 0.0), (2.0, -5.0, 4.0, -1.0)),
}


def with_values(params: Params, updates: dict[str, Any]) -> Params:
    changed = dict(params)
    for key, value in updates.items():
        changed[key] = evaluate(value, params)
    return changed


# --------------------------------------------------------------------------
# Tensors and strain paths for material models
# --------------------------------------------------------------------------


def matmul(a: Tensor, b: Tensor) -> Tensor:
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def transpose(a: Tensor) -> Tensor:
    return [[a[j][i] for j in range(3)] for i in range(3)]


def contract(a: Tensor, b: Tensor) -> float:
    return sum(a[i][j] * b[i][j] for i in range(3) for j in range(3))


def frobenius(a: Tensor) -> float:
    return math.sqrt(contract(a, a))


def subtract(a: Tensor, b: Tensor) -> Tensor:
    return [[a[i][j] - b[i][j] for j in range(3)] for i in range(3)]


def rotation(axis: list[float], degrees: float) -> Tensor:
    norm = math.sqrt(sum(c * c for c in axis))
    if norm == 0.0:
        raise ContractError("rotation axis must not be zero")
    x, y, z = (c / norm for c in axis)
    angle = math.radians(degrees)
    c, s, one_c = math.cos(angle), math.sin(angle), 1.0 - math.cos(angle)
    return [
        [c + x * x * one_c, x * y * one_c - z * s, x * z * one_c + y * s],
        [y * x * one_c + z * s, c + y * y * one_c, y * z * one_c - x * s],
        [z * x * one_c - y * s, z * y * one_c + x * s, c + z * z * one_c],
    ]


DIRECTIONS: dict[str, Tensor] = {
    "uniaxial": [[1.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]],
    "shear": [[0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 0.0]],
    "mixed": [[1.0, 0.4, 0.0], [0.4, -0.3, 0.2], [0.0, 0.2, 0.1]],
}


def strain_path(spec: dict[str, Any], params: Params) -> tuple[list[Tensor], list[float]]:
    """Strain histories for material checks.

    kinds: "rotating" (a non-coaxial path, the default), "cycle" (closed
    sinusoidal cycles), "ramp" (monotonic) and "load-unload" (up, partly down,
    then higher). ``direction`` picks a fixed tensor for the last three.
    """
    kind = spec.get("kind", "rotating")
    amplitude = evaluate(spec.get("amplitude", 1e-3), params)
    duration = evaluate(spec.get("duration", 1.0), params)
    steps = int(spec.get("steps", 40))
    times = [duration * n / steps for n in range(steps + 1)]
    direction = DIRECTIONS[spec.get("direction", "mixed")]

    def scaled(factor: float) -> Tensor:
        return [[amplitude * factor * direction[i][j] for j in range(3)] for i in range(3)]

    if kind == "rotating":
        path = []
        for n in range(steps + 1):
            s = n / steps
            path.append(
                [
                    [amplitude * s, amplitude * 0.3 * s * s, 0.0],
                    [amplitude * 0.3 * s * s, -amplitude * 0.2 * s, amplitude * 0.1 * math.sin(3 * s)],
                    [0.0, amplitude * 0.1 * math.sin(3 * s), amplitude * 0.05 * s],
                ]
            )
        return path, times
    if kind == "cycle":
        cycles = int(spec.get("cycles", 2))
        return [scaled(math.sin(2.0 * math.pi * cycles * t / duration)) for t in times], times
    if kind == "ramp":
        return [scaled(t / duration) for t in times], times
    if kind == "load-unload":
        knots = [(0.0, 0.0), (0.3, 1.0), (0.5, 0.3), (1.0, 1.5)]

        def profile(s: float) -> float:
            for (s0, g0), (s1, g1) in zip(knots, knots[1:]):
                if s <= s1:
                    return g0 + (g1 - g0) * (s - s0) / (s1 - s0)
            return knots[-1][1]

        return [scaled(profile(t / duration)) for t in times], times
    raise ContractError(f"unknown strain path kind {kind!r}")


# --------------------------------------------------------------------------
# Checks, one per contract kind
# --------------------------------------------------------------------------


def boundary_value(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """A prescribed value or flux (``quantity``) at boundary points."""
    points = resolve_points(args["points"], params)
    default = (args.get("fields") or [args.get("field")])[0]
    values = quantity_values(model, args, params, points, args.get("quantity", default))
    target = compile_expression(args.get("value", 0.0))
    targets = [target({**params, **coordinates(p)}) for p in points]
    errors = [abs(v - t) for v, t in zip(values, targets)]
    return Measurement(max(errors), scale_or(args, params, max_abs(targets)), {"values": values})


def residual_1d(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """``operator - source`` at interior points, with central differences."""
    points = resolve_points(args["points"], params)
    operator_values = quantity_values(model, args, params, points, args["operator"])
    source = compile_expression(args.get("source", 0.0))
    sources = [source({**params, **coordinates(p)}) for p in points]
    residuals = [a - b for a, b in zip(operator_values, sources)]
    default_scale = max_abs(sources) or max_abs(operator_values)
    return Measurement(max_abs(residuals), scale_or(args, params, default_scale), {"residual": residuals})


GAUSS_5 = (
    (-0.9061798459386640, 0.2369268850561891),
    (-0.5384693101056831, 0.4786286704993665),
    (0.0, 0.5688888888888889),
    (0.5384693101056831, 0.4786286704993665),
    (0.9061798459386640, 0.2369268850561891),
)


def flux_balance_1d(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """For -(flux)' = source: flux(b) - flux(a) + integral of source = 0 on each interval.

    An interval is ``[a, b]`` or ``{"from": a, "to": b, "flux_from": ..., "flux_to": ...}``,
    where a prescribed end flux (an applied load, say) replaces the model's.
    With ``"stencil": "inside"`` the end fluxes use one-sided differences that
    stay inside the interval.
    """
    imbalances, scales = [], []
    inside = args.get("stencil") == "inside"
    for interval in args["intervals"]:
        if isinstance(interval, dict):
            start, stop = interval["from"], interval["to"]
            prescribed = {"from": interval.get("flux_from"), "to": interval.get("flux_to")}
        else:
            start, stop = interval
            prescribed = {"from": None, "to": None}
        a, b = evaluate(start, params), evaluate(stop, params)
        ends = []
        for end, x, side in (("from", a, "forward"), ("to", b, "backward")):
            if prescribed[end] is not None:
                ends.append(evaluate(prescribed[end], {**params, "x": x}))
            else:
                end_args = {**args, "stencil": side} if inside else args
                ends.append(quantity_values(model, end_args, params, [[x]], args["flux"])[0])
        nodes = [[0.5 * (a + b) + 0.5 * (b - a) * xi] for xi, _ in GAUSS_5]
        source_args = {key: value for key, value in args.items() if key != "stencil"}
        sources = quantity_values(model, source_args, params, nodes, args.get("source", 0.0))
        integral = 0.5 * (b - a) * sum(w * value for (_, w), value in zip(GAUSS_5, sources))
        imbalances.append(ends[1] - ends[0] + integral)
        scales.append(max(abs(ends[0]), abs(ends[1]), abs(integral)))
    return Measurement(max_abs(imbalances), scale_or(args, params, max(scales)), {"imbalance": imbalances})


def superposition(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """Additivity over the listed loads and homogeneity under common factors.

    ``factor`` is a number or a list; ``"additivity": false`` tests homogeneity only.
    """
    name, loads = args["field"], args["loads"]
    points = resolve_points(args["points"], params)
    factors = args.get("factor", 2.0)
    factors = [float(f) for f in (factors if isinstance(factors, list) else [factors])]
    total = model.field(name, params, points)
    additivity = 0.0
    if args.get("additivity", True):
        parts = [
            model.field(name, {**params, **{other: 0.0 for other in loads if other != load}}, points)
            for load in loads
        ]
        additivity = max(abs(t - sum(p[i] for p in parts)) for i, t in enumerate(total))
    homogeneity = 0.0
    for factor in factors:
        scaled = model.field(name, {**params, **{load: factor * params[load] for load in loads}}, points)
        homogeneity = max(homogeneity, max(abs(s - factor * t) for s, t in zip(scaled, total)) / abs(factor))
    detail = {"additivity": additivity, "homogeneity": homogeneity}
    return Measurement(max(additivity, homogeneity), scale_or(args, params, max_abs(total)), detail)


def zero_input(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """No load, no source and no prescribed motion give no response."""
    name = args["field"]
    points = resolve_points(args["points"], params)
    zeroed = {**params, **{load: 0.0 for load in args.get("loads", [])}}
    if "times" in args:
        times = resolve_times(args["times"], params)
        histories = {load: [0.0] * len(times) for load in args.get("histories", [])}
        response = [v for row in model.field(name, zeroed, points, times, histories) for v in row]
        reference = args.get("scale")
        scale = abs(evaluate(reference, params)) if reference is not None else 0.0
        return Measurement(max_abs(response), scale)
    response = model.field(name, zeroed, points)
    nominal = model.field(name, params, points)
    return Measurement(max_abs(response), scale_or(args, params, max_abs(nominal)))


def mirror_symmetry(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """u(points) = sign * u'(mapped points), with mapped parameters if given."""
    name = args["field"]
    points = resolve_points(args["points"], params)
    mapping = [compile_expression(m) for m in args["map"]]
    mapped_points = [[m({**params, **coordinates(p)}) for m in mapping] for p in points]
    mapped_params = with_values(params, args.get("parameters", {}))
    sign = float(args.get("sign", 1.0))
    original = model.field(name, params, points)
    mirrored = model.field(name, mapped_params, mapped_points)
    errors = [abs(a - sign * b) for a, b in zip(original, mirrored)]
    return Measurement(max(errors), scale_or(args, params, max_abs(original)))


DEFAULT_ROTATIONS = ([[0, 0, 1], 90.0], [[1, 1, 0], 37.0], [[1, -2, 3], 121.0])


def frame_invariance(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """sigma(R eps R^T) = R sigma(eps) R^T for every rotation R and step."""
    strain, times = strain_path(args.get("path", {}), params)
    stress = model.material(params, strain, times)["stress"]
    worst, scale = 0.0, max(frobenius(s) for s in stress)
    for axis, degrees in args.get("rotations", DEFAULT_ROTATIONS):
        r = rotation(axis, degrees)
        rotated_strain = [matmul(matmul(r, e), transpose(r)) for e in strain]
        rotated_stress = model.material(params, rotated_strain, times)["stress"]
        for s, s_rot in zip(stress, rotated_stress):
            expected = matmul(matmul(r, s), transpose(r))
            worst = max(worst, frobenius(subtract(s_rot, expected)))
    return Measurement(worst, scale_or(args, params, scale))


def causality(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """Changing the input after a split time leaves the earlier response unchanged."""
    split = float(args.get("split", 0.5))
    if args.get("model", "field") == "material":
        strain, times = strain_path(args.get("path", {}), params)
        k = int(split * (len(times) - 1))
        amplitude = evaluate(args.get("perturbation", 0.5), params) * max(frobenius(e) for e in strain)
        changed = []
        for n, e in enumerate(strain):
            extra = amplitude * max(0, n - k) / len(times)
            changed.append([[e[i][j] + (extra if i == j == 0 else 0.0) for j in range(3)] for i in range(3)])
        first = model.material(params, strain, times)["stress"]
        second = model.material(params, changed, times)["stress"]
        worst = max(frobenius(subtract(a, b)) for a, b in zip(first[: k + 1], second[: k + 1]))
        return Measurement(worst, scale_or(args, params, max(frobenius(s) for s in first)), {"split_index": k})
    name = args["field"]
    points = resolve_points(args["points"], params)
    times = resolve_times(args["times"], params)
    k = int(split * (len(times) - 1))
    histories = {
        load: [evaluate(expr, {**params, "t": t}) for t in times] for load, expr in args["history"].items()
    }
    perturbed = {
        load: [
            value + (evaluate(args["perturb"][load], {**params, "t": t}) if n > k and load in args["perturb"] else 0.0)
            for n, (t, value) in enumerate(zip(times, values))
        ]
        for load, values in histories.items()
    }
    first = model.field(name, params, points, times, histories)
    second = model.field(name, params, points, times, perturbed)
    worst = max(abs(a - b) for row_a, row_b in zip(first[: k + 1], second[: k + 1]) for a, b in zip(row_a, row_b))
    scale = max(abs(v) for row in first for v in row)
    return Measurement(worst, scale_or(args, params, scale), {"split_index": k})


def cyclic_dissipation(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """Net work over closed strain cycles, and step dissipation when energy is given, is non-negative."""
    worst, gross_total = 0.0, 0.0
    detail: dict[str, Any] = {"net_work": []}
    for amplitude in args.get("amplitudes", [1e-3]):
        path_spec = {**args.get("path", {}), "kind": "cycle", "amplitude": amplitude}
        strain, times = strain_path(path_spec, params)
        output = model.material(params, strain, times)
        stress = output["stress"]
        increments = [
            0.5 * contract([[stress[n][i][j] + stress[n + 1][i][j] for j in range(3)] for i in range(3)], subtract(strain[n + 1], strain[n]))
            for n in range(len(strain) - 1)
        ]
        net, gross = sum(increments), sum(abs(w) for w in increments)
        detail["net_work"].append(net)
        worst = max(worst, -net)
        gross_total = max(gross_total, gross)
        if "energy" in output:
            energy = output["energy"]
            steps = [w - (energy[n + 1] - energy[n]) for n, w in enumerate(increments)]
            worst = max(worst, -min(steps))
    return Measurement(max(worst, 0.0), scale_or(args, params, gross_total), detail)


def bounds(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """Values stay inside [lower, upper] and, if asked, never decrease or increase."""
    if args.get("model", "field") == "material":
        strain, times = strain_path(args.get("path", {"kind": "load-unload"}), params)
        output = model.material(params, strain, times)
        key = args.get("output", "damage")
        if key == "von_mises":
            values = [von_mises(s) for s in output["stress"]]
        elif key in output:
            values = list(output[key])
        else:
            raise ContractError(f"material output has no {key!r}")
        series = [values]
    else:
        name = args["field"]
        points = resolve_points(args["points"], params)
        if "times" in args:
            times = resolve_times(args["times"], params)
            histories = {
                load: [evaluate(expr, {**params, "t": t}) for t in times]
                for load, expr in args.get("history", {}).items()
            }
            rows = model.field(name, params, points, times, histories)
            series = [[row[i] for row in rows] for i in range(len(points))]
        else:
            series = [model.field(name, params, points)]
    lower = evaluate(args["lower"], params) if "lower" in args else -math.inf
    upper = evaluate(args["upper"], params) if "upper" in args else math.inf
    worst = 0.0
    for values in series:
        for v in values:
            worst = max(worst, lower - v, v - upper)
        monotone = args.get("monotone")
        if monotone == "nondecreasing":
            worst = max([worst] + [a - b for a, b in zip(values, values[1:])])
        elif monotone == "nonincreasing":
            worst = max([worst] + [b - a for a, b in zip(values, values[1:])])
    finite = [abs(b) for b in (lower, upper) if math.isfinite(b)]
    default_scale = (upper - lower) if len(finite) == 2 else (max(finite) if finite and max(finite) > 0 else 1.0)
    return Measurement(max(worst, 0.0), scale_or(args, params, default_scale))


def von_mises(s: Tensor) -> float:
    mean = (s[0][0] + s[1][1] + s[2][2]) / 3.0
    deviator = [[s[i][j] - (mean if i == j else 0.0) for j in range(3)] for i in range(3)]
    return math.sqrt(1.5 * contract(deviator, deviator))


def unit_factor(dimensions: dict[str, float], scales: dict[str, float]) -> float:
    factor = 1.0
    for dimension, exponent in dimensions.items():
        if dimension not in scales:
            raise ContractError(f"no scale given for dimension {dimension!r}")
        factor *= scales[dimension] ** exponent
    return factor


def unit_scaling(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """A consistent change of units rescales the output as dimensional analysis predicts.

    Every parameter must be listed in ``dimensions``; an empty mapping marks a
    dimensionless parameter.
    """
    name = args["field"]
    scales = {key: float(value) for key, value in args["scales"].items()}
    dimensions = args["dimensions"]
    missing = sorted(set(params) - set(dimensions))
    if missing:
        raise ContractError(f"unit-scaling needs dimensions for every parameter; missing {missing}")
    points = resolve_points(args["points"], params)
    scaled_params = {key: value * unit_factor(dimensions[key], scales) for key, value in params.items()}
    coordinate_factor = unit_factor(args.get("coordinates", {"length": 1}), scales)
    output_factor = unit_factor(args["output"], scales)
    scaled_points = [[c * coordinate_factor for c in p] for p in points]
    original = model.field(name, params, points)
    rescaled = model.field(name, scaled_params, scaled_points)
    errors = [abs(r - output_factor * o) for r, o in zip(rescaled, original)]
    return Measurement(max(errors), scale_or(args, params, output_factor * max_abs(original)))


def uncoupled_limit(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """With the coupling switched off, the field ignores the other physics' driver.

    With ``expect``, the field must also equal that expression in the limit.
    """
    name = args["field"]
    points = resolve_points(args["points"], params)
    uncoupled = with_values(params, args["set"])
    driver = args["driver"]
    responses = [
        model.field(name, {**uncoupled, driver: evaluate(value, params)}, points) for value in args["values"]
    ]
    if "expect" in args:
        expected = compile_expression(args["expect"])
        worst = max(
            abs(v - expected({**uncoupled, **coordinates(p)})) for response in responses for p, v in zip(points, response)
        )
    else:
        worst = max(abs(a - b) for response in responses[1:] for a, b in zip(response, responses[0]))
    coupled = model.field(name, params, points)
    return Measurement(worst, scale_or(args, params, max_abs(coupled)))


def resolution_convergence(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """Differences between successive resolutions shrink by at least the tolerance ratio.

    The measurement is the largest ratio d_(i+1) / d_i, so the tolerance is
    that ratio (0.25 for second order and halved spacing). Use it with
    ``relative: false``.
    """
    name = args["field"]
    points = resolve_points(args["points"], params)
    resolutions = [int(n) for n in args["resolutions"]]
    if len(resolutions) < 3:
        raise ContractError("resolution-convergence needs at least three resolutions")
    fields = [model.field(name, params, points, resolution=n) for n in resolutions]
    floor = 1e-12 * max(max_abs(f) for f in fields)
    differences = [max(abs(a - b) for a, b in zip(f1, f0)) for f0, f1 in zip(fields, fields[1:])]
    ratios = []
    for coarse, fine in zip(differences, differences[1:]):
        if coarse <= floor:
            ratios.append(0.0 if fine <= floor else math.inf)
        else:
            ratios.append(fine / coarse)
    return Measurement(max(ratios), 1.0, {"differences": differences, "ratios": ratios})


def adapter_residual(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """The adapter's own residual(case), for operators the built-in checks cannot express."""
    if model.residual is None:
        raise ContractError("the adapter defines no residual(case)")
    points = resolve_points(args["points"], params)
    output = model.residual({"parameters": dict(params), "points": points})
    values = list(output["residual"])
    if not all_finite(values):
        raise NonFiniteOutput("residual has non-finite values")
    scale = float(output.get("scale", 1.0))
    return Measurement(max_abs(values), scale_or(args, params, scale))


def interface_continuity(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """A quantity matches across an interface: ``left`` just before each point of
    ``at``, ``right`` just after it, with one-sided stencils that stay on their side.

    ``left`` and ``right`` default to ``quantity`` and then to the field; use
    them when the material changes across the interface (``k1*T_x`` against
    ``k2*T_x``, say). ``gap`` is the distance from the interface (default
    1e-9 of the step).
    """
    default = args.get("quantity", (args.get("fields") or [args.get("field")])[0])
    left_expr, right_expr = args.get("left", default), args.get("right", default)
    jumps, scales = [], []
    for at in args["at"]:
        x = evaluate(at, params)
        h = evaluate(args["step"], params) if "step" in args else 1e-3 * (abs(x) or 1.0)
        gap = evaluate(args["gap"], params) if "gap" in args else 1e-9 * h
        step_args = {**args, "step": h}
        left = quantity_values(model, {**step_args, "stencil": "backward"}, params, [[x - gap]], left_expr)[0]
        right = quantity_values(model, {**step_args, "stencil": "forward"}, params, [[x + gap]], right_expr)[0]
        jumps.append(left - right)
        scales.append(max(abs(left), abs(right)))
    return Measurement(max_abs(jumps), scale_or(args, params, max(scales)), {"jump": jumps})


def energy_balance(model: Model, args: dict[str, Any], params: Params) -> Measurement:
    """Work done on the body equals the change of stored energy plus the energy dissipated.

    The model takes the time as the parameter ``t``. ``stored`` and
    ``dissipation`` (a rate, default 0) are densities integrated over
    ``domain`` with five Gauss points in each of ``cells`` cells; ``power`` is
    ``{"points": ..., "quantity": ...}``, summed over its points, such as the
    load times the boundary velocity. Work and dissipation are integrated over
    ``times`` by the trapezoidal rule; time derivatives are one-sided at the
    first and last time, so the model is never asked outside the time range.
    The violation is the largest ``work - (stored - stored at the first time)
    - dissipated``.
    """
    names = list(args.get("fields") or [args["field"]])
    a, b = (evaluate(v, params) for v in args["domain"])
    cells = int(args.get("cells", 20))
    width = (b - a) / cells
    nodes = [[a + width * (c + 0.5 + 0.5 * xi)] for c in range(cells) for xi, _ in GAUSS_5]
    weights = [0.5 * width * w for _ in range(cells) for _, w in GAUSS_5]
    times = resolve_times(args["times"], params)
    power_spec = args["power"]
    base = {key: value for key, value in args.items() if key in ("step", "time_step")}
    base["fields"] = names
    power_args = {**base, "stencil": power_spec.get("stencil", "central")}
    if "step" in power_spec:
        power_args["step"] = power_spec["step"]
    stored, dissipation, power = [], [], []
    for n, t in enumerate(times):
        at = {**params, "t": t}
        side = "forward" if n == 0 else ("backward" if n == len(times) - 1 else "central")
        base["time_stencil"] = power_args["time_stencil"] = side
        stored.append(sum(w * v for w, v in zip(weights, quantity_values(model, base, at, nodes, args["stored"]))))
        rate = args.get("dissipation", 0.0)
        dissipation.append(
            sum(w * v for w, v in zip(weights, quantity_values(model, base, at, nodes, rate))) if rate != 0.0 else 0.0
        )
        points = resolve_points(power_spec["points"], at)
        power.append(sum(quantity_values(model, power_args, at, points, power_spec["quantity"])))
    work, dissipated, imbalance = 0.0, 0.0, [0.0]
    for n in range(1, len(times)):
        dt = times[n] - times[n - 1]
        work += 0.5 * dt * (power[n] + power[n - 1])
        dissipated += 0.5 * dt * (dissipation[n] + dissipation[n - 1])
        imbalance.append(work - (stored[n] - stored[0]) - dissipated)
    scale = max(max(abs(v - stored[0]) for v in stored), abs(work), abs(dissipated))
    detail = {"work": work, "stored_change": stored[-1] - stored[0], "dissipated": dissipated}
    return Measurement(max_abs(imbalance), scale_or(args, params, scale), detail)


@dataclass(frozen=True)
class Check:
    kinds: tuple[str, ...]
    run: Callable[[Model, dict[str, Any], Params], Measurement]


CHECKS: dict[str, Check] = {
    "boundary-value": Check(("boundary-condition",), boundary_value),
    "residual-1d": Check(("governing-equation",), residual_1d),
    "flux-balance-1d": Check(("conservation", "governing-equation"), flux_balance_1d),
    "superposition": Check(("superposition",), superposition),
    "zero-input": Check(("zero-input",), zero_input),
    "mirror-symmetry": Check(("symmetry",), mirror_symmetry),
    "frame-invariance": Check(("frame-invariance",), frame_invariance),
    "causality": Check(("causality",), causality),
    "cyclic-dissipation": Check(("thermodynamic-admissibility",), cyclic_dissipation),
    "bounds": Check(("physical-bound",), bounds),
    "unit-scaling": Check(("unit-consistency",), unit_scaling),
    "uncoupled-limit": Check(("coupling-consistency",), uncoupled_limit),
    "limit-value": Check(("coupling-consistency", "physical-bound"), boundary_value),
    "interface-continuity": Check(("coupling-consistency", "boundary-condition"), interface_continuity),
    "energy-balance": Check(("conservation", "thermodynamic-admissibility"), energy_balance),
    "resolution-convergence": Check(("resolution-convergence",), resolution_convergence),
    "adapter-residual": Check(("governing-equation", "conservation"), adapter_residual),
}


# --------------------------------------------------------------------------
# Auditing one contract, with a search for violating inputs
# --------------------------------------------------------------------------


def audit_contract(
    model: Model,
    contract: dict[str, Any],
    nominal: Params,
    ranges: dict[str, tuple[float, float]],
    budget: int = 32,
    seed: int = 0,
) -> dict[str, Any]:
    """Run a contract's probe at the nominal parameters, then search the ranges.

    The search spends half the budget on uniform samples and half on a
    coordinate search around the worst point found, and reports that point.
    """
    result: dict[str, Any] = {"id": contract["id"], "kind": contract["kind"]}
    probe = contract.get("probe")
    if probe is None:
        reason = "needs a reference solution" if contract.get("requiresReference") else "has no probe"
        return {**result, "status": "skipped", "reason": reason}
    check = CHECKS.get(probe.get("check", ""))
    if check is None:
        return {**result, "status": "error", "reason": f"unknown check {probe.get('check')!r}"}
    if contract["kind"] not in check.kinds:
        return {**result, "status": "error", "reason": f"check {probe['check']} does not test {contract['kind']}"}
    tolerance = contract["check"]["tolerance"]
    relative = bool(tolerance["relative"])
    args = probe.get("args", {})
    fixed = probe.get("fix", {})

    def score(params: Params) -> tuple[float, Measurement]:
        try:
            measurement = check.run(model, args, with_values(params, fixed) if fixed else params)
        except NonFiniteOutput as error:
            return math.inf, Measurement(math.inf, 1.0, {"non_finite": str(error)})
        value = measurement.violation(relative)
        return (math.inf if math.isnan(value) else value), measurement

    try:
        nominal_value, measurement = score(nominal)
        worst_value, worst_params, worst_measurement = nominal_value, dict(nominal), measurement
        searched = 0
        vary = [name for name in probe.get("vary", sorted(ranges)) if name in ranges and name not in fixed]
        if probe.get("search", True) and budget > 0 and vary:
            rng = random.Random(seed)
            for _ in range(budget // 2):
                candidate = {**nominal, **{name: rng.uniform(*ranges[name]) for name in vary}}
                value, m = score(candidate)
                searched += 1
                if value > worst_value:
                    worst_value, worst_params, worst_measurement = value, candidate, m
            step = 0.25
            while searched < budget:
                improved = False
                for name in vary:
                    low, high = ranges[name]
                    for direction in (-1.0, 1.0):
                        if searched >= budget:
                            break
                        moved = min(high, max(low, worst_params[name] + direction * step * (high - low)))
                        candidate = {**worst_params, name: moved}
                        value, m = score(candidate)
                        searched += 1
                        if value > worst_value:
                            worst_value, worst_params, worst_measurement, improved = value, candidate, m, True
                if not improved:
                    step /= 2.0
                    if step < 1e-3:
                        break
    except ContractError as error:
        return {**result, "status": "error", "reason": str(error)}
    except Exception as error:  # noqa: BLE001 - a crashing model is a failed audit, not a crashed auditor
        return {**result, "status": "error", "reason": f"model raised {type(error).__name__}: {error}"}

    passed = worst_value <= float(tolerance["value"])
    return {
        **result,
        "status": "passed" if passed else "failed",
        "check": probe["check"],
        "tolerance": tolerance,
        "nominal_violation": nominal_value,
        "worst_violation": worst_value,
        "worst_parameters": worst_params,
        "searched": searched,
        "detail": {key: value for key, value in worst_measurement.detail.items() if not isinstance(value, list) or len(value) <= 12},
    }


def nominal_and_ranges(spec: dict[str, Any]) -> tuple[Params, dict[str, tuple[float, float]]]:
    nominal = {p["name"]: float(p["value"]) for p in spec.get("parameters", [])}
    ranges = {
        p["name"]: (float(min(p["range"])), float(max(p["range"])))
        for p in spec.get("parameters", [])
        if "range" in p
    }
    return nominal, ranges


def audit_spec(model: Model, spec: dict[str, Any], budget: int = 32, seed: int = 0, only: list[str] | None = None) -> dict[str, Any]:
    nominal, ranges = nominal_and_ranges(spec)
    contracts = [c for c in spec.get("contracts", []) if not only or c["id"] in only]
    results = [audit_contract(model, c, nominal, ranges, budget, seed) for c in contracts]
    counts = {status: sum(r["status"] == status for r in results) for status in ("passed", "failed", "skipped", "error")}
    return {
        "spec": spec.get("id"),
        "contracts": results,
        "summary": counts,
        "passed": counts["failed"] == 0 and counts["error"] == 0 and counts["passed"] > 0,
    }
