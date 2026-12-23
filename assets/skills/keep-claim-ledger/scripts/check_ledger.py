"""Check every number in a report against the runs it claims to come from.

Usage:
    python check_ledger.py LEDGER.json [--lock]

A number in the report carries the name of its claim, and the ledger says
which runs, which metric and which verification reports stand behind it;
references/ledger-format.md describes both. The script

* recomputes every claimed number from the run records and compares it with
  the text, to the digits that are printed;
* finds numbers that look like results but name no claim;
* finds runs with the same configuration that a claim leaves out, runs that
  failed, and runs whose code was not committed;
* finds runs with different settings and exactly the same result, which
  means that a setting never reached the code;
* checks that every claim names a verification report and that it passed;
* compares run records and reports with the hashes stored by --lock.

--lock stores the hashes of files the ledger does not know yet. It never
replaces a stored hash.

Prints a JSON report whose issues each carry a code. Exits 0 when there are
no issues, 1 otherwise, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Callable

SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
POWER = r"\s*(?:×|·|\\times|\\cdot)\s*10(?:\^\{?[-−+]?\d+\}?|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)"
NUMBER = rf"(?<![\w.,])[-+−]?(?:\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+|{POWER})?(?![\d])"
MARKER = re.compile(r"<!--\s*claim:\s*([\w.-]+)\s*-->")
LATEX_CLAIM = re.compile(rf"\\claim\{{([\w.-]+)\}}\{{\$?({NUMBER})")
RESULT = re.compile(rf"({NUMBER})(\s*(?:%|×(?!\s*\d)|[x-]?(?:\s?times\b|fold\b(?!\s+cross))|x\b(?!\s*\d)))?")
NOT_A_RESULT = re.compile(r"(?:\b(?:sections?|sec|figures?|figs?|tables?|eqs?|equations?|chapters?|appendix|versions?|python|step|v)\.?[\s~]*|§\s*)$", re.I)
ARXIV = re.compile(r"^\d{4}\.\d{4,5}$")

REDUCTIONS: dict[str, Callable[[list[float]], float]] = {
    "mean": statistics.fmean,
    "median": statistics.median,
    "std": lambda values: statistics.stdev(values) if len(values) > 1 else math.nan,
    "min": min,
    "max": max,
    "count": lambda values: float(len(values)),
}


def parse(text: str) -> tuple[float, float]:
    """The value of a printed number and the size of its last digit."""
    clean = text.replace("−", "-").replace(",", "")
    exponent = 0
    if power := re.search(POWER, clean):
        exponent = int(re.sub(r"[^\d+-]", "", power.group(0).translate(SUPERSCRIPTS).split("10", 1)[1]))
        clean = clean[: power.start()]
    elif scientific := re.search(r"[eE]([-+]?\d+)$", clean):
        exponent = int(scientific.group(1))
        clean = clean[: scientific.start()]
    digits = len(clean.split(".")[1]) if "." in clean else 0
    return float(clean) * 10.0**exponent, 10.0 ** (exponent - digits)


def field(data: Any, path: str) -> Any:
    """Follow a dotted path. A key that contains dots itself is tried first."""
    if isinstance(data, dict) and path in data:
        return data[path]
    head, _, rest = path.partition(".")
    if isinstance(data, list) and head.isdigit() and int(head) < len(data):
        inner = data[int(head)]
    elif isinstance(data, dict) and head in data:
        inner = data[head]
    else:
        return None
    return field(inner, rest) if rest else inner


def number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def blank(pattern: str, text: str, flags: int = 0) -> str:
    """Remove matches but keep line numbers."""
    return re.sub(pattern, lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=flags)


def readable(text: str, latex: bool) -> str:
    """The text without code, links and comments; claim markers stay."""
    if latex:
        text = blank(r"(?<!\\)%[^\n]*", text).replace("\\%", " %")
        text = blank(r"\\begin\{(verbatim|lstlisting|thebibliography)\}.*?\\end\{\1\}", text, re.S)
        return blank(r"\\(?:cite\w*|ref|eqref|label|url|href|includegraphics|vspace|hspace|setlength|input|usepackage|documentclass)\*?(?:\[[^\]]*\])?\{[^}]*\}", text)
    text = blank(r"^(```|~~~).*?^\1", text, re.S | re.M)
    text = blank(r"`[^`\n]*`", text)
    text = blank(r"<!--(?!\s*claim:).*?-->", text, re.S)
    text = blank(r"\]\([^)\n]*\)", text)
    return blank(r"https?://\S+", text)


def marked_numbers(text: str, latex: bool) -> tuple[list[tuple[int, str, str]], list[tuple[int, str]]]:
    """Position, printed number and claim of every marker, and the markers without a number."""
    if latex:
        found = [(m.start(2), m.group(2), m.group(1)) for m in LATEX_CLAIM.finditer(text)]
        starts = {m.start() for m in LATEX_CLAIM.finditer(text)}
        return found, [(m.start(), m.group(1)) for m in re.finditer(r"\\claim\{([\w.-]+)\}", text) if m.start() not in starts]
    found, empty, previous = [], [], 0
    for marker in MARKER.finditer(text):
        line = max(previous, text.rfind("\n", 0, marker.start()) + 1)
        before = list(re.finditer(NUMBER, text[line : marker.start()]))
        previous = marker.end()
        if before and marker.start() - line - before[-1].end() <= 24:
            found.append((line + before[-1].start(), before[-1].group(0), marker.group(1)))
        else:
            empty.append((marker.start(), marker.group(1)))
    return found, empty


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(ledger: dict[str, Any], root: Path) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    def issue(code: str, message: str) -> None:
        issues.append({"code": code, "message": message})

    def warn(code: str, message: str) -> None:
        warnings.append({"code": code, "message": message})

    claims, folder = ledger["claims"], root / ledger["runs"]
    ignored = set(ledger.get("not_config", []))  # settings that cannot change a result, such as an output folder
    not_results = {str(k): str(v) for k, v in ledger.get("not_results", {}).items()}
    if any(len(reason.strip()) < 5 for reason in not_results.values()):
        raise ValueError("every entry of not_results needs a reason")
    records = {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*/run.json"))}
    if not records:
        raise ValueError(f"no run records in {folder}")

    def settings(run: str) -> str:
        return json.dumps({k: v for k, v in records[run]["config"].items() if k not in ignored}, sort_keys=True)

    used_files: set[Path] = set()

    def reports_pass(name: str, claim: dict[str, Any]) -> None:
        files = list(claim.get("checks", [])) + ([claim["file"]] if "file" in claim else [])
        if not files:
            issue("claim-without-check", f"{name} names no verification report")
        for file in files:
            path = root / file
            if not path.is_file():
                issue("check-missing", f"{name} rests on {file}, which does not exist")
                continue
            used_files.add(path)
            if json.loads(path.read_text(encoding="utf-8")).get("passed") is not True:
                issue("check-not-passed", f"{name} rests on {file}, which did not pass")

    # The value of every claim.
    values: dict[str, float | None] = {}
    metrics: set[str] = set()
    for name, claim in claims.items():
        values[name] = None
        kinds = [k for k in ("metric", "file", "ratio") if k in claim]
        if len(kinds) != 1:
            raise ValueError(f"{name} needs exactly one of metric, file and ratio")
        if kinds == ["ratio"]:
            continue
        reports_pass(name, claim)
        scale = float(claim.get("scale", 1))
        if kinds == ["file"]:
            path = root / claim["file"]
            found = number(field(json.loads(path.read_text(encoding="utf-8")), claim["field"])) if path.is_file() else None
            if path.is_file() and found is None:
                issue("metric-missing", f"{claim['file']} has no number at {claim['field']}")
            values[name] = found * scale if found is not None else None
            continue

        metric, runs, left_out = claim["metric"], claim["runs"], claim.get("left_out", {})
        metrics.add(metric)
        if not runs:
            raise ValueError(f"{name} names no runs")
        if any(len(str(reason).strip()) < 5 for reason in left_out.values()):
            raise ValueError(f"{name} leaves out a run without a reason")
        missing = [r for r in runs if r not in records]
        if missing:
            issue("run-missing", f"{name} uses {', '.join(missing)}, which has no record in {ledger['runs']}")
        known = [r for r in runs if r in records]
        used_files.update(folder / r / "run.json" for r in known)
        unfinished = [r for r in known if records[r]["status"] != "finished"]
        if unfinished:
            issue("run-not-finished", f"{name} counts {', '.join(unfinished)}, whose status is {records[unfinished[0]]['status']}")
        loose = [r for r in known if not records[r].get("commit") or records[r].get("dirty", True)]
        if loose:
            issue("code-not-committed", f"{name} rests on {', '.join(loose)}, whose code is not a commit")
        if len({records[r].get("commit") for r in known}) > 1:
            warn("mixed-code", f"the runs of {name} come from different commits")
        same = {settings(r) for r in known}
        hidden = [r for r in records if settings(r) in same and r not in runs and r not in left_out]
        if hidden:
            issue("runs-left-out", f"{name} leaves out {', '.join(hidden)}, which has the same configuration; include it or give the reason under left_out")
        numbers = [number(field(records[r]["metrics"], metric)) for r in known]
        if None in numbers:
            issue("metric-missing", f"{known[numbers.index(None)]} has no number at {metric}")
        elif numbers and not missing:
            if len(numbers) > 1 and "reduce" not in claim:
                raise ValueError(f"{name} needs reduce, one of {', '.join(REDUCTIONS)}")
            if "reduce" in claim and claim["reduce"] not in REDUCTIONS:
                raise ValueError(f"{name}: reduce must be one of {', '.join(REDUCTIONS)}")
            if len(numbers) == 1:
                warn("single-run", f"{name} rests on one run, so nothing is known about its spread")
            values[name] = REDUCTIONS[claim.get("reduce", "mean")]([n for n in numbers if n is not None]) * scale
    for name, claim in claims.items():
        if "ratio" in claim:
            above, below = claim["ratio"]
            if above not in values or below not in values or "ratio" in claims[above] or "ratio" in claims[below]:
                raise ValueError(f"{name} must be the ratio of two other claims that are not ratios")
            top, bottom = values[above], values[below]
            values[name] = top / bottom * float(claim.get("scale", 1)) if top is not None and bottom else None

    # A setting that changes nothing, down to the last digit, never reached the code.
    for metric in sorted(metrics):
        seen: dict[float, str] = {}
        for run, data in records.items():
            value = number(field(data["metrics"], metric))
            if value is None or len(repr(value).split("e")[0].strip("-0.").replace(".", "")) < 8:
                continue
            other = seen.setdefault(value, run)
            if other == run:
                continue
            a, b = ({**{k: v for k, v in records[r]["config"].items() if k not in ignored}, "seed": records[r].get("seed")} for r in (other, run))
            changed = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
            if changed:
                issue("identical-results", f"{other} and {run} differ in {', '.join(changed)} but have the same {metric} to the last digit")

    # The documents.
    table: dict[str, dict[str, Any]] = {name: {"value": value, "stated": []} for name, value in values.items()}
    for document in ledger["documents"]:
        text = readable((root / document).read_text(encoding="utf-8"), latex=document.endswith(".tex"))
        found, empty = marked_numbers(text, latex=document.endswith(".tex"))
        for start, name in empty:
            issue("marker-without-number", f"{document}:{text.count(chr(10), 0, start) + 1}: no number stands before the marker {name}")
        covered = set()
        for start, printed, name in found:
            where = f"{document}:{text.count(chr(10), 0, start) + 1}"
            covered.add(start)
            if name not in claims:
                issue("unknown-claim", f"{where}: {printed} names {name}, which is not in the ledger")
                continue
            table[name]["stated"].append(f"{where}: {printed}")
            value, (stated, last_digit) = values[name], parse(printed)
            if value is not None and abs(value - stated) > 0.5 * last_digit * (1 + 1e-6) + 1e-12 * abs(value):
                issue("value-does-not-match", f"{where}: {name} is printed as {printed}, the runs give {value:.6g}")
        for match in RESULT.finditer(text):
            printed, unit = match.group(1), (match.group(2) or "").strip()
            looks = unit or "." in printed or re.search(r"[eE×·\\]", printed)
            if not looks or match.start(1) in covered or ARXIV.match(printed) or NOT_A_RESULT.search(text[: match.start()][-20:]):
                continue
            if re.match(r"\.\d|/\w", text[match.end(1) :]):  # a version such as 0.3.0, or a DOI
                continue
            if printed in not_results or f"{printed}{unit}" in not_results or f"{printed} {unit}" in not_results:
                continue
            issue("number-without-claim", f"{document}:{text.count(chr(10), 0, match.start()) + 1}: {printed}{unit} names no claim")
    for name, row in table.items():
        if not row["stated"]:
            warn("claim-not-used", f"{name} is in the ledger but in no document")

    # Stored hashes.
    stored = ledger.get("sha256", {})
    for path in sorted(used_files):
        key = path.relative_to(root).as_posix()
        if key not in stored:
            warn("not-locked", f"{key} has no stored hash; run with --lock")
        elif stored[key] != digest(path):
            issue("record-changed", f"{key} changed after its hash was stored")
    return {
        "claims": table,
        "runs": len(records),
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
        "_files": sorted(p.relative_to(root).as_posix() for p in used_files),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check every number in a report against its runs")
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--lock", action="store_true", help="store the hashes of files the ledger does not know yet")
    args = parser.parse_args(argv)
    root = args.ledger.resolve().parent
    try:
        ledger = json.loads(args.ledger.read_text(encoding="utf-8"))
        report = check(ledger, root)
        if args.lock:
            stored = ledger.setdefault("sha256", {})
            for key in report["_files"]:
                stored.setdefault(key, digest(root / key))
            args.ledger.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            report = check(ledger, root)
    except KeyError as error:
        print(json.dumps({"error": f"missing field {error}"}))
        return 2
    except (OSError, ValueError, TypeError, AttributeError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    del report["_files"]
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
