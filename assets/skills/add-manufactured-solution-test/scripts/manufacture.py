"""Derive the source terms and boundary data of a manufactured solution.

Usage:
    python manufacture.py PROBLEM.json [--out mms_case.py] [--module math|numpy]

PROBLEM.json gives the exact fields, the equations written as a list of
terms, and the boundary operators; references/problem-format.md describes
it. SymPy inserts the exact fields into every term. The report holds the
source of each equation (the sum of its terms), the boundary data, and
values at a few points to compare with an implementation in any language.
``--out`` writes the same functions as a Python module without SymPy.

A manufactured solution can hide the bug it should find, so the script also
checks the choice itself:

* term-not-exercised: a term vanishes, or stays below 0.1% of the largest
  term everywhere, so a bug in it would not show;
* terms-proportional (warning): two terms of one equation are multiples of
  each other, so errors in both can cancel;
* symmetric-solution (warning): swapping two coordinates changes nothing,
  so an implementation that mixes them up passes;
* zero-boundary-data (warning): the data of a boundary operator vanish, so
  code that ignores the data passes;
* polynomial-solution (warning): a scheme of high enough order reproduces
  the field exactly, and no order can be measured.

Prints a JSON report. Exits 0 when there are no issues, 1 otherwise, 2 when
the problem cannot be read. Needs SymPy.
"""

from __future__ import annotations

import argparse
import ast
import json
import keyword
import math
import sys
from itertools import combinations
from pathlib import Path
from typing import Any

import sympy as sp
from sympy.printing.numpy import NumPyPrinter
from sympy.printing.pycode import PythonCodePrinter

SMALL_TERM = 1e-3
SAMPLES = 25
FUNCTIONS = {name: getattr(sp, name) for name in ("sin", "cos", "tan", "exp", "log", "sqrt", "tanh", "sinh", "cosh")}
OPERATORS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
             ast.Div: lambda a, b: a / b, ast.Pow: lambda a, b: a**b}


class ProblemError(ValueError):
    """The problem file cannot be used."""


def expression(text: Any, names: dict[str, sp.Expr]) -> sp.Expr:
    """Build a SymPy expression from arithmetic, known names, functions and diff(f, x[, n]). Nothing is evaluated as code."""
    try:
        tree = ast.parse(str(text), mode="eval")
    except SyntaxError as error:
        raise ProblemError(f"cannot parse {text!r}") from error

    def build(node: ast.AST) -> sp.Expr:
        if isinstance(node, ast.Expression):
            return build(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return sp.Integer(node.value) if isinstance(node.value, int) else sp.Rational(repr(node.value))
        if isinstance(node, ast.Name):
            if node.id not in names:
                raise ProblemError(f"unknown name {node.id!r} in {text!r}")
            return names[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](build(node.left), build(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -build(node.operand) if isinstance(node.op, ast.USub) else build(node.operand)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            arguments = [build(a) for a in node.args]
            if node.func.id == "diff" and len(arguments) >= 2:
                return sp.diff(*arguments)
            if node.func.id in FUNCTIONS and len(arguments) == 1:
                return FUNCTIONS[node.func.id](arguments[0])
        raise ProblemError(f"unsupported syntax in {text!r}")

    return build(tree)


class Problem:
    def __init__(self, data: dict[str, Any]) -> None:
        self.domain: dict[str, list[float]] = data["domain"]
        self.coordinates = {name: sp.Symbol(name, real=True) for name in self.domain}
        self.parameters = {name: sp.Symbol(name, real=True) for name in data.get("parameters", {})}
        self.values = {self.parameters[name]: float(value) for name, value in data.get("parameters", {}).items()}
        reserved = set(FUNCTIONS) | {"diff", "pi"}
        for name in [*self.coordinates, *self.parameters, *data["fields"], *data.get("coefficients", {}), *data["equations"], *data.get("boundaries", {})]:
            if not name.isidentifier() or keyword.iskeyword(name) or name in reserved:
                raise ProblemError(f"{name!r} cannot be used as a name")
        names: dict[str, sp.Expr] = {"pi": sp.pi, **self.coordinates, **self.parameters}
        self.fields: dict[str, sp.Expr] = {}
        self.coefficients: dict[str, sp.Expr] = {}
        for group, target in (("coefficients", self.coefficients), ("fields", self.fields)):
            for name, text in data.get(group, {}).items():
                if name in names:
                    raise ProblemError(f"{name!r} is defined twice")
                names[name] = target[name] = expression(text, names)
        self.terms = {name: {t: expression(t, names) for t in terms} for name, terms in data["equations"].items()}
        self.boundaries = {
            name: expression(b["operator"], names).subs({self.coordinates[c]: sp.nsimplify(v) for c, v in b["at"].items()})
            for name, b in data.get("boundaries", {}).items()
        }
        self.sources = {name: sp.simplify(sum(terms.values())) for name, terms in self.terms.items()}

    def points(self, count: int) -> list[dict[sp.Symbol, float]]:
        """Deterministic points inside the domain, spread by a Halton sequence."""
        primes = [2, 3, 5, 7]
        if len(self.domain) > len(primes):
            raise ProblemError("at most four coordinates, including time")

        def halton(index: int, base: int) -> float:
            out, fraction = 0.0, 1.0
            while index:
                fraction /= base
                index, digit = divmod(index, base)
                out += fraction * digit
            return out

        return [{self.coordinates[c]: low + (high - low) * halton(i, primes[k]) for k, (c, (low, high)) in enumerate(self.domain.items())}
                for i in range(1, count + 1)]

    def evaluate(self, value: sp.Expr, point: dict[sp.Symbol, float]) -> float:
        result = sp.N(value.subs(self.values).subs(point))
        if not result.is_real or not math.isfinite(float(result)):
            raise ProblemError(f"{value} is not a finite real number at {({str(k): v for k, v in point.items()})}")
        return float(result)


def review(problem: Problem) -> tuple[list[dict[str, str]], list[dict[str, str]], dict[str, dict[str, float]]]:
    issues, warnings = [], []
    points = problem.points(SAMPLES)
    sizes: dict[str, dict[str, float]] = {}
    for name, terms in problem.terms.items():
        sampled = {t: [problem.evaluate(v, p) for p in points] for t, v in terms.items()}
        sizes[name] = {t: max(abs(v) for v in values) for t, values in sampled.items()}
        largest = max(sizes[name].values())
        for term, size in sizes[name].items():
            if size <= SMALL_TERM * largest:
                issues.append({"code": "term-not-exercised", "message": f"{name}: {term} is at most {size:.2g} where the largest term is {largest:.2g}; choose a field or parameters that exercise it"})
        for a, b in combinations([t for t, s in sizes[name].items() if s > SMALL_TERM * largest], 2):
            dot = sum(x * y for x, y in zip(sampled[a], sampled[b]))
            norms = math.sqrt(sum(x * x for x in sampled[a]) * sum(y * y for y in sampled[b]))
            if abs(dot) > (1 - 1e-10) * norms:
                warnings.append({"code": "terms-proportional", "message": f"{name}: {a} and {b} are proportional, so errors in both can cancel"})
    space = [c for c in problem.domain if c != "t"]
    for a, b in combinations(space, 2):
        swap = {problem.coordinates[a]: problem.coordinates[b], problem.coordinates[b]: problem.coordinates[a]}
        if all(sp.simplify(f - f.subs(swap, simultaneous=True)) == 0 for f in problem.fields.values()):
            warnings.append({"code": "symmetric-solution", "message": f"swapping {a} and {b} changes no field, so code that mixes them up passes"})
    for name, data in problem.boundaries.items():
        if sp.simplify(data) == 0:
            warnings.append({"code": "zero-boundary-data", "message": f"{name} has zero data, so code that ignores the data passes"})
    for name, field in problem.fields.items():
        if field.is_polynomial(*[problem.coordinates[c] for c in space]):
            warnings.append({"code": "polynomial-solution", "message": f"{name} is a polynomial in space; a scheme of that order is exact and shows no convergence"})
    return issues, warnings, sizes


def module_source(problem: Problem, module: str) -> str:
    """Functions of the coordinates, with the parameters as keyword defaults."""
    printer = NumPyPrinter({"fully_qualified_modules": True}) if module == "numpy" else PythonCodePrinter({"fully_qualified_modules": True})
    defaults = "".join(f", {symbol}={value!r}" for symbol, value in problem.values.items())
    lines = ['"""Manufactured solution, written by manufacture.py. Do not edit; change the problem file and run it again."""',
             "", f"import {module}", ""]

    def function(name: str, value: sp.Expr, note: str) -> None:
        lines.extend(["", f"def {name}({', '.join(problem.domain)}{defaults}):", f'    """{note}"""', f"    return {printer.doprint(value)}", ""])

    for name, field in problem.fields.items():
        function(f"exact_{name}", field, f"Exact {name}.")
        for coordinate, symbol in problem.coordinates.items():
            function(f"exact_{name}_{coordinate}", sp.diff(field, symbol), f"Derivative of the exact {name} in {coordinate}.")
    for name, value in problem.coefficients.items():
        function(f"coefficient_{name}", value, f"Coefficient {name}.")
    for name, value in problem.sources.items():
        function(f"source_{name}", value, f"Source of {name}: {' + '.join(problem.terms[name])}.")
    for name, value in problem.boundaries.items():
        function(f"boundary_{name}", value, f"Boundary data of {name}; the fixed coordinate is ignored.")
    return "\n".join(lines).rstrip() + "\n"


def report(problem: Problem) -> dict[str, Any]:
    issues, warnings, sizes = review(problem)
    samples = []
    for point in problem.points(3):
        samples.append({"at": {str(k): v for k, v in point.items()},
                        **{f"exact_{n}": problem.evaluate(f, point) for n, f in problem.fields.items()},
                        **{f"source_{n}": problem.evaluate(s, point) for n, s in problem.sources.items()}})
    return {
        "fields": {n: str(f) for n, f in problem.fields.items()},
        "sources": {n: str(s) for n, s in problem.sources.items()},
        "boundary_data": {n: str(b) for n, b in problem.boundaries.items()},
        "largest_value_per_term": sizes,
        "samples": samples,
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Derive the sources and boundary data of a manufactured solution")
    parser.add_argument("problem", type=Path)
    parser.add_argument("--out", type=Path, help="write the functions as a Python module")
    parser.add_argument("--module", choices=("math", "numpy"), default="math")
    args = parser.parse_args(argv)
    try:
        problem = Problem(json.loads(args.problem.read_text(encoding="utf-8")))
        result = report(problem)
        if args.out is not None:
            args.out.write_text(module_source(problem, args.module), encoding="utf-8")
    except KeyError as error:
        print(json.dumps({"error": f"missing field {error}"}))
        return 2
    except (OSError, ValueError, TypeError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
