"""Find out which mistakes in the physics a test suite would notice.

Usage:
    python check_tests.py PLAN.json [--list] [--jobs N] [--sample N]

PLAN.json follows references/plan-format.md. It names the files to change,
the command that runs the tests, and a probe: a command that runs the code
and prints its results as JSON numbers.

The script works on copies of the project and never on the project itself.
It makes one small change at a time, such as a wrong sign or a missing
source term, runs the probe to see how much the results change, and runs the
tests to see whether they fail. A change that alters the results while all
tests pass is a mistake that nobody would notice.

Prints a JSON report whose issues and warnings each carry a code. Exits 0
when the tests notice every change that matters, 1 otherwise, 2 on usage
errors.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import queue
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mutants import Mutant, make  # noqa: E402

LEFT_OUT = (".git", ".hg", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox")
SAME = 1e-12  # relative change of the results that counts as none
BROKEN = "this file was broken on purpose ("  # not valid in any language


class Copy:
    """A private copy of the project in which one file at a time is changed."""

    def __init__(self, plan: dict[str, Any], base: Path, home: Path) -> None:
        self.root = home / "project"
        shutil.copytree(base, self.root, symlinks=True, ignore=shutil.ignore_patterns(*LEFT_OUT, *plan.get("leave_out", [])))
        paths = [str(self.root), str(self.root / "src"), os.environ.get("PYTHONPATH", "")]
        self.env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": os.pathsep.join(p for p in paths if p)}

    def find(self, file: str) -> Path:
        path = (self.root / file).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError(f"{file} lies outside the project or is a link that leads out of it, so the original would be changed")
        return path

    def run(self, command: list[str], timeout: float, change: tuple[str, str] | None = None) -> tuple[int | None, str]:
        """Exit code and output. The code is None when the time is up."""
        file = self.find(change[0]) if change else None
        original = file.read_bytes() if file else b""
        if file and change:
            file.write_bytes(change[1].encode())
        try:
            words = [sys.executable, *command[1:]] if command[0] in ("python", "python3") else command
            with subprocess.Popen(words, cwd=self.root, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace", start_new_session=True) as process:
                try:
                    out, err = process.communicate(timeout=timeout)
                    return process.returncode, out if out.strip() else err
                except subprocess.TimeoutExpired:
                    if hasattr(os, "killpg"):
                        os.killpg(process.pid, signal.SIGKILL)  # with everything the command has started
                    process.kill()
                    return None, ""
        finally:
            if file:
                file.write_bytes(original)


def numbers(output: str) -> dict[str, list[float]] | None:
    """The results in the last line of the output, or None if they are missing or not finite."""
    try:
        data = json.loads(output.strip().splitlines()[-1])
        named = data if isinstance(data, dict) else {"results": data}
        out = {name: [float(v) for v in (value if isinstance(value, list) else [value])] for name, value in named.items()}
    except (IndexError, ValueError, TypeError):
        return None
    return out if out and all(math.isfinite(v) for values in out.values() for v in values) else None


def count(entries: list[Any]) -> str:
    return f"{len(entries)} change{'' if len(entries) == 1 else 's'}"


def change_of(results: dict[str, list[float]], original: dict[str, list[float]]) -> float:
    """Largest relative change of any result. Fields are measured by how much they vary, single numbers by their size."""
    largest = 0.0
    for name, before in original.items():
        after = results.get(name, [])
        if len(after) != len(before):
            return math.inf
        mean = math.fsum(before) / len(before)
        varies = math.sqrt(math.fsum((v - mean) ** 2 for v in before))
        size = math.sqrt(math.fsum(v * v for v in before))
        scale = varies if varies > 1e-9 * size else size
        difference = math.sqrt(math.fsum((a - b) ** 2 for a, b in zip(after, before)))
        largest = max(largest, difference / scale if scale > 0 else difference)
    return largest


def own_mutants(plan: dict[str, Any], base: Path) -> tuple[list[Mutant], list[str]]:
    """Changes that the plan spells out as text, in any language, and the names of those that do not fit."""
    out, wrong = [], []
    for entry in plan.get("own", []):
        text = (base / entry["file"]).read_text(encoding="utf-8")
        found = text.count(entry["replace"])
        if found != 1 or entry["replace"] == entry["with"]:
            wrong.append(f"{entry['name']} (text found {found} times)")
            continue
        line = text[: text.index(entry["replace"])].count("\n") + 1
        out.append(Mutant(entry["name"], entry["file"], line, "own", entry["replace"], entry["with"], text.replace(entry["replace"], entry["with"])))
    return out, wrong


def check(plan: dict[str, Any], base: Path, jobs: int = 4, sample: int | None = None) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    def issue(code: str, message: str) -> None:
        issues.append({"code": code, "message": message})

    def warn(code: str, message: str) -> None:
        warnings.append({"code": code, "message": message})

    tests, probe, matters = plan["tests"], plan.get("probe"), float(plan.get("matters", 0.01))
    accepted = {entry["id"]: entry["reason"] for entry in plan.get("accepted", [])}
    mutants = [m for target in plan.get("targets", []) for m in make((base / target["file"]).read_text(encoding="utf-8"), target["file"], target.get("functions"))]
    own, wrong = own_mutants(plan, base)
    if wrong:
        issue("own-change-not-applied", f"the text to replace has to occur exactly once: {'; '.join(wrong)}")
    possible = len(mutants)
    if sample is not None and sample < possible:
        mutants = [mutants[i] for i in sorted(random.Random(0).sample(range(possible), sample))]
    mutants = own + mutants
    if not mutants:
        raise ValueError("nothing to change: name targets with calculations in them, or own changes")

    with tempfile.TemporaryDirectory() as home:
        first = Copy(plan, base, Path(home) / "0")
        limit = float(plan.get("timeout", 600))
        begin = time.monotonic()
        runs = [first.run(tests, limit) for _ in range(2)]
        codes = [code for code, _ in runs]
        seconds = (time.monotonic() - begin) / 2
        report: dict[str, Any] = {"seconds_per_test_run": round(seconds, 2), "changes_possible": possible + len(own), "changes_tried": len(mutants)}

        def stop() -> dict[str, Any]:
            return report | {"issues": issues, "warnings": warnings, "supported_statement": "None. Resolve the issues first.", "passed": False}

        if codes != [0, 0]:
            if 0 in codes:
                issue("tests-are-flaky", "the tests pass and fail on the same code; fix random seeds and tolerances first")
            else:
                last = (runs[0][1].strip().splitlines() or ["no output"])[-1]
                issue("tests-fail-unchanged", f"the tests need more than {limit:g} seconds" if None in codes else f"the tests fail on the unchanged code; the last line they print is: {last[:200]}")
            return stop()
        original = None
        if probe:
            outputs = [numbers(first.run(probe, limit)[1]) for _ in range(2)]
            original = outputs[0]
            if original is None or outputs[1] is None:
                raise ValueError("the probe has to print finite numbers as JSON in its last line")
            if change_of(outputs[1], original) > SAME:
                issue("probe-not-repeatable", "two runs of the probe differ, so the effect of a change cannot be measured; fix the random seed")
        else:
            warn("no-probe", "without a probe nobody knows how much an unnoticed change matters")
        # Tests that import an installed copy, or a program that is not compiled again, would pass whatever we change.
        unused = []
        for file in dict.fromkeys(m.file for m in mutants):
            if first.run(tests, limit, (file, BROKEN))[0] == 0:
                issue("tests-do-not-use-the-file", f"the tests pass even when {file} is broken; they use another copy, do not compile it, or never call it")
                unused.append(file)
            elif original is not None and numbers(first.run(probe, limit, (file, BROKEN))[1]) is not None:
                issue("probe-does-not-use-the-file", f"the probe works even when {file} is broken")
                unused.append(file)
        mutants = [m for m in mutants if m.file not in unused]
        if not mutants or any(i["code"] == "probe-not-repeatable" for i in issues):
            return stop()

        copies: queue.Queue[Copy] = queue.Queue()
        copies.put(first)
        for i in range(1, min(jobs, len(mutants))):
            copies.put(Copy(plan, base, Path(home) / str(i)))
        patience = float(plan.get("timeout", 10 + 5 * seconds))

        def judge(mutant: Mutant) -> dict[str, Any]:
            copy = copies.get()
            try:
                effect = None
                if original is not None:
                    results = numbers(copy.run(probe, patience, (mutant.file, mutant.text))[1])
                    if results is None:
                        return {**mutant.summary(), "file": mutant.file, "result": "crash"}
                    effect = change_of(results, original)
                code, _ = copy.run(tests, patience, (mutant.file, mutant.text))
                return {**mutant.summary(), "file": mutant.file, "effect": effect if effect is None or math.isfinite(effect) else "another shape", "result": "noticed" if code != 0 else "unnoticed"}
            finally:
                copies.put(copy)

        with ThreadPoolExecutor(max(1, jobs)) as pool:
            judged = list(pool.map(judge, mutants))

    def size(entry: dict[str, Any]) -> float:
        return math.inf if entry["effect"] in (None, "another shape") else entry["effect"]

    missed = sorted((e for e in judged if e["result"] == "unnoticed" and e["id"] not in accepted), key=size, reverse=True)
    silent = [e for e in missed if size(e) >= matters and size(e) > SAME]
    small = [e for e in missed if SAME < size(e) < matters]
    idle = [e for e in missed if size(e) <= SAME]
    noticed = [e for e in judged if e["result"] == "noticed"]
    quiet = len(noticed) + len(silent) + len(small)
    describe = lambda e: f"{e['file']} line {e['line']}: {e['before']} -> {e['after']}" + (f" changes the results by {e['effect']:.2g}" if isinstance(e["effect"], float) else "")  # noqa: E731
    if silent:
        issue("silent-error", f"no test fails after {count(silent)} that would alter the results. The largest: {describe(silent[0])}")
    if small:
        warn("small-change-unnoticed", f"no test fails after {count(small)} that would alter the results by less than {matters:g}")
    if idle:
        warn("no-effect-on-the-probe", f"neither the tests nor the probe react to {count(idle)}; look whether the line is used at all")
    known = {e["id"]: e["result"] for e in judged}
    if stale := [name for name in accepted if known.get(name, "noticed" if sample is None else "") == "noticed"]:
        warn("accepted-but-not-needed", f"remove from accepted: {'; '.join(stale)}")
    places: dict[str, list[int]] = {}
    for entry in judged:
        if entry["result"] != "crash" and entry not in idle:
            row = places.setdefault(entry["file"] + ":" + (entry["id"].split(":")[1] if entry["kind"] != "own" else "own changes"), [0, 0])
            row[0] += entry["result"] == "noticed"
            row[1] += 1
    report |= {"noticed": len(noticed), "unnoticed": len(silent) + len(small), "no_effect": len(idle), "crashed": sum(e["result"] == "crash" for e in judged),
               "accepted": [{"id": name, "reason": reason} for name, reason in accepted.items() if known.get(name) == "unnoticed"],
               "by_function": {name: f"{a} of {b} noticed" for name, (a, b) in places.items()}, "silent": silent, "small": small, "idle": idle}
    statement = "None. Resolve the issues first."
    if not issues:
        statement = f"The tests notice {len(noticed)} of {quiet} wrong versions of the code that still run" + (f"; the others change the results by less than {matters:g}." if small else ".")
        if len(mutants) < possible + len(own):
            statement += f" This is a random sample of {len(mutants)} out of {possible + len(own)} changes."
    return report | {"issues": issues, "warnings": warnings, "supported_statement": statement, "passed": not issues}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find out which mistakes in the physics a test suite would notice")
    parser.add_argument("plan", type=Path)
    parser.add_argument("--list", action="store_true", help="print the changes without running anything")
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1), help="runs at the same time, default 4")
    parser.add_argument("--sample", type=int, help="try only this many of the automatic changes, chosen at random")
    args = parser.parse_args(argv)
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        base = (args.plan.parent / plan.get("root", ".")).resolve()
        if args.list:
            found = own_mutants(plan, base)[0] + [m for t in plan.get("targets", []) for m in make((base / t["file"]).read_text(encoding="utf-8"), t["file"], t.get("functions"))]
            print(json.dumps([{"file": m.file, **m.summary()} for m in found], indent=2, ensure_ascii=False))
            return 0
        report = check(plan, base, args.jobs, args.sample)
    except KeyError as error:
        print(json.dumps({"error": f"missing field {error}"}))
        return 2
    except (OSError, SyntaxError, ValueError, TypeError, AttributeError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
