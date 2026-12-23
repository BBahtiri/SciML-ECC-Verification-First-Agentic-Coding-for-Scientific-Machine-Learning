"""Make wrong versions of Python code that computes physics, one small change at a time.

Usage:
    python mutants.py FILE.py [--functions NAME ...]

Prints a JSON list of the wrong versions without running anything. Every
version stands for a mistake that people and agents make in solvers and
losses: a wrong sign, a missing term, a boundary condition of the wrong
type, the old state instead of the new one. check_tests.py uses this module
to find out which of them a test suite notices.
"""

from __future__ import annotations

import argparse
import ast
import copy
import json
import sys
from dataclasses import dataclass
from pathlib import Path

MEANING = {
    "sign": "a term with the wrong sign",
    "term": "a missing term",
    "factor": "a missing coefficient",
    "power": "a wrong power",
    "neighbour": "a stencil that reads the wrong neighbour",
    "steps": "one step or cell too few",
    "boundary": "a boundary condition that is missing or of the wrong type",
    "time-level": "the state of the wrong time level",
    "function": "a wrong function, such as cosine for sine or the mean for the sum",
    "branch": "the wrong branch, such as downwind for upwind",
    "transpose": "a missing transpose",
    "gradient": "a gradient that flows where it was stopped",
    "constant": "a constant that is off by 10%",
}
FUNCTIONS = {"sin": "cos", "cos": "sin", "min": "max", "max": "min", "minimum": "maximum", "maximum": "minimum", "sum": "mean", "mean": "sum"}
LEVELS = ("_new", "_old", "_next", "_prev", "_previous")
TYPES = {"dirichlet": "neumann", "neumann": "dirichlet"}
NO_PHYSICS = {"print", "debug", "info", "warning", "error", "add_argument", "isinstance", "len", "getattr", "open"}
OPPOSITE = {ast.Lt: ast.Gt, ast.LtE: ast.GtE, ast.Gt: ast.Lt, ast.GtE: ast.LtE}


@dataclass(frozen=True)
class Mutant:
    id: str
    file: str
    line: int
    kind: str
    before: str
    after: str
    text: str  # the whole file with the change

    def summary(self) -> dict[str, object]:
        return {"id": self.id, "line": self.line, "kind": self.kind, "meaning": MEANING.get(self.kind, self.kind), "before": self.before, "after": self.after}


def is_text(node: ast.AST) -> bool:
    return isinstance(node, (ast.JoinedStr, ast.List, ast.Tuple)) or isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes))


def whole(node: ast.AST) -> int | None:
    """The value of an integer such as 2 or -1."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = whole(node.operand)
        return None if inner is None else -inner
    return node.value if isinstance(node, ast.Constant) and type(node.value) is int else None


def number(value: int) -> ast.expr:
    return ast.Constant(value) if value >= 0 else ast.UnaryOp(ast.USub(), ast.Constant(-value))


def called(node: ast.Call) -> str:
    return node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""


class Finder(ast.NodeVisitor):
    def __init__(self) -> None:
        self.found: list[tuple[ast.AST, ast.AST, str, str]] = []  # node, replacement, kind, function
        self.path: list[str] = []
        self.names: set[str] = set()
        self.in_index = 0

    def add(self, node: ast.AST, new: ast.AST, kind: str) -> None:
        self.found.append((node, new, kind, ".".join(self.path)))

    def changed(self, node: ast.AST, kind: str, **fields: object) -> None:
        new = copy.copy(node)
        for name, value in fields.items():
            setattr(new, name, value)
        self.add(node, new, kind)

    # What contains no physics

    def skip(self, node: ast.AST) -> None:
        pass

    visit_Assert = visit_Raise = visit_Import = visit_ImportFrom = visit_JoinedStr = visit_Global = visit_Nonlocal = skip

    def visit_Expr(self, node: ast.Expr) -> None:
        if not isinstance(node.value, ast.Constant):  # a docstring
            self.generic_visit(node)

    def visit_If(self, node: ast.If) -> None:
        if not (isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Name) and node.test.left.id == "__name__"):
            self.generic_visit(node)

    # Names of the places

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        names, self.names = self.names, {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | {n.arg for n in ast.walk(node) if isinstance(n, ast.arg)}
        self.path.append(node.name)
        for part in (*node.args.defaults, *(d for d in node.args.kw_defaults if d), *node.body):
            self.visit(part)
        self.path.pop()
        self.names = names

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.path.append(node.name)
        for part in node.body:
            self.visit(part)
        self.path.pop()

    # Terms, coefficients and powers

    def visit_BinOp(self, node: ast.BinOp) -> None:
        left, right = node.left, node.right
        if not self.in_index and not is_text(left) and not is_text(right):
            first = not (isinstance(left, ast.BinOp) and isinstance(left.op, (ast.Add, ast.Sub)))
            if isinstance(node.op, (ast.Add, ast.Sub)):
                plus = isinstance(node.op, ast.Add)
                self.changed(node, "sign", op=ast.Sub() if plus else ast.Add())
                self.add(node, left, "term")
                if first:
                    self.add(node, right if plus else ast.UnaryOp(ast.USub(), right), "term")
            elif isinstance(node.op, (ast.Mult, ast.Div)):
                self.add(node, left, "factor")
                if isinstance(node.op, ast.Mult) and not (isinstance(left, ast.BinOp) and isinstance(left.op, (ast.Mult, ast.Div))):
                    self.add(node, right, "factor")
            elif isinstance(node.op, ast.Pow) and (power := whole(right)) is not None and abs(power) > 1:
                self.changed(node, "power", right=number(power - 1 if power > 0 else power + 1))
        self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
        if isinstance(node.op, ast.USub) and not self.in_index:
            self.add(node, node.operand, "sign")
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        if isinstance(node.op, (ast.Add, ast.Sub)) and not is_text(node.value):
            self.changed(node, "sign", op=ast.Sub() if isinstance(node.op, ast.Add) else ast.Add())
            self.add(node, ast.Pass(), "term")
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, float) and node.value and not self.in_index:
            self.add(node, ast.Constant(float(f"{1.1 * node.value:.12g}")), "constant")
        elif isinstance(node.value, str) and node.value.lower() in TYPES:
            other = TYPES[node.value.lower()]
            self.add(node, ast.Constant(other.capitalize() if node.value[0].isupper() else other), "boundary")

    # Stencils, steps and boundaries

    def visit_Subscript(self, node: ast.Subscript) -> None:
        self.visit(node.value)
        places = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        shape = isinstance(node.value, ast.Attribute) and node.value.attr == "shape"
        for place in places if isinstance(node.ctx, ast.Load) and not shape else []:
            if isinstance(place, ast.BinOp) and isinstance(place.op, (ast.Add, ast.Sub)) and whole(place.right) is not None:
                self.add(place, place.left, "neighbour")
            elif whole(place) in (0, -1):
                self.add(place, number(1 if whole(place) == 0 else -2), "neighbour")
        self.in_index += 1
        self.visit(node.slice)
        self.in_index -= 1

    def visit_For(self, node: ast.For) -> None:
        self.shorten(node.iter)
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:
        self.shorten(node.iter)
        self.generic_visit(node)

    def shorten(self, node: ast.expr) -> None:
        if isinstance(node, ast.Call) and called(node) == "range" and node.args:
            last = 0 if len(node.args) == 1 else 1
            args = list(node.args)
            args[last] = ast.BinOp(args[last], ast.Sub(), ast.Constant(1))
            self.changed(node, "steps", args=args)

    def visit_Assign(self, node: ast.Assign) -> None:
        target = node.targets[0]
        if len(node.targets) == 1 and isinstance(target, ast.Subscript):
            places = target.slice.elts if isinstance(target.slice, ast.Tuple) else [target.slice]
            edges = [i for i, place in enumerate(places) if whole(place) in (0, -1)]
            others = all(i in edges or isinstance(place, ast.Slice) for i, place in enumerate(places))
            if len(edges) == 1 and others:
                self.add(node, ast.Pass(), "boundary")
                inward = list(places)
                inward[edges[0]] = number(1 if whole(places[edges[0]]) == 0 else -2)
                inside = ast.Subscript(target.value, ast.Tuple(inward, ast.Load()) if isinstance(target.slice, ast.Tuple) else inward[0], ast.Load())
                name = ast.dump(target.value).replace("Store()", "Load()")
                reads_itself = any(isinstance(n, ast.Subscript) and ast.dump(n.value) == name for n in ast.walk(node.value))
                self.changed(node, "boundary", value=ast.Constant(0.0) if reads_itself else inside)
        for part in node.targets:
            self.visit(part)
        self.visit(node.value)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value:
            self.visit(node.value)

    # Names, functions and branches

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            bases = [node.id[: -len(level)] for level in LEVELS if node.id.endswith(level)] or [node.id]
            for other in sorted(self.names):
                if other != node.id and other in {bases[0], *(bases[0] + level for level in LEVELS)}:
                    self.add(node, ast.Name(other, ast.Load()), "time-level")

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if node.attr == "T":
            self.add(node, node.value, "transpose")
        self.visit(node.value)

    def visit_Call(self, node: ast.Call) -> None:
        name = called(node)
        if name in NO_PHYSICS:
            return
        method = isinstance(node.func, ast.Attribute)
        if name in FUNCTIONS and (method or name in ("min", "max", "sin", "cos")):
            other = FUNCTIONS[name]
            self.changed(node, "function", func=ast.Attribute(node.func.value, other, ast.Load()) if isinstance(node.func, ast.Attribute) else ast.Name(other, ast.Load()))
        if name == "detach" and isinstance(node.func, ast.Attribute):
            self.add(node, node.func.value, "gradient")
        elif name == "stop_gradient" and node.args:
            self.add(node, node.args[0], "gradient")
        elif name == "roll" and len(node.args) > 1 and (shift := whole(node.args[1])):
            self.changed(node, "neighbour", args=[node.args[0], number(-shift), *node.args[2:]])
        if isinstance(node.func, ast.Attribute):
            self.visit(node.func.value)
        for part in (*node.args, *(k.value for k in node.keywords)):
            if not (name == "range" or name == "roll" and part is node.args[1]):
                self.visit(part)

    def visit_Compare(self, node: ast.Compare) -> None:
        if len(node.ops) == 1 and type(node.ops[0]) in OPPOSITE:
            self.changed(node, "branch", ops=[OPPOSITE[type(node.ops[0])]()])
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        for part in node.body:  # another condition would run forever
            self.visit(part)


def make(source: str, file: str, functions: list[str] | None = None) -> list[Mutant]:
    """All different wrong versions of one file, in the order of the lines."""
    finder = Finder()
    tree = ast.parse(source)
    finder.visit(tree)
    data = source.encode()
    starts = [0]
    for line in data.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    seen, count, out = {ast.dump(tree)}, {}, []
    for node, new, kind, place in sorted(finder.found, key=lambda f: (f[0].lineno, f[0].col_offset)):
        if functions and not any(place == name or place.startswith(name + ".") for name in functions):
            continue
        begin, end = starts[node.lineno - 1] + node.col_offset, starts[node.end_lineno - 1] + node.end_col_offset
        after = ast.unparse(ast.fix_missing_locations(copy.deepcopy(new)))
        text = (data[:begin] + (after if isinstance(new, ast.stmt) else f"({after})").encode() + data[end:]).decode()
        shape = ast.dump(ast.parse(text))
        if shape in seen:
            continue
        seen.add(shape)
        before = ast.unparse(node)
        name = f"{file}:{place or 'module'}:{kind}:{before} -> {after}"
        count[name] = count.get(name, 0) + 1
        out.append(Mutant(name + (f" #{count[name]}" if count[name] > 1 else ""), file, node.lineno, kind, before, after, text))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List wrong versions of Python code that computes physics")
    parser.add_argument("file", type=Path)
    parser.add_argument("--functions", nargs="+", help="only these functions or classes, such as step or Solver.advance")
    args = parser.parse_args(argv)
    try:
        found = make(args.file.read_text(encoding="utf-8"), args.file.name, args.functions)
    except (OSError, SyntaxError, ValueError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps([mutant.summary() for mutant in found], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
