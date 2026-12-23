# Ledger Format

Paths are relative to the ledger file.

```json
{
  "documents": ["report.md"],
  "runs": "runs",
  "claims": {
    "test-error": {
      "metric": "test.relative_l2",
      "runs": ["fno-seed0", "fno-seed1", "fno-seed2"],
      "reduce": "mean",
      "scale": 100,
      "checks": ["checks/splits.json"],
      "left_out": { "fno-seed3": "node failure after 40 of 200 epochs" }
    },
    "baseline-error": {
      "metric": "test.relative_l2",
      "runs": ["unet-seed0", "unet-seed1", "unet-seed2"],
      "reduce": "mean",
      "scale": 100,
      "checks": ["checks/splits.json"]
    },
    "improvement": { "ratio": ["baseline-error", "test-error"] },
    "speedup": { "file": "checks/speedup.json", "field": "supported.per-query" }
  },
  "not_config": ["output_dir"],
  "not_results": { "95%": "confidence level, chosen and not measured" }
}
```

The text for this ledger:

```markdown
The test error is 1.8%<!-- claim: test-error -->, 2.5 times<!-- claim: improvement --> lower than the
U-Net's 4.5%<!-- claim: baseline-error -->. One query is 2.2 times<!-- claim: speedup --> faster.
```

## Claims

| Field      | Meaning                                                                                                               |
| ---------- | --------------------------------------------------------------------------------------------------------------------- |
| `metric`   | Path of the metric in the run records, with dots between levels.                                                      |
| `runs`     | Every run that counts. The checker looks for others with the same configuration.                                      |
| `reduce`   | `mean`, `median`, `std` (divided by n - 1), `min`, `max` or `count`. Needed for more than one run.                    |
| `scale`    | Factor between the record and the text, such as 100 for percent.                                                      |
| `checks`   | Verification reports with `"passed": true`. At least one.                                                             |
| `left_out` | Runs with the same configuration that do not count, each with a reason.                                               |
| `file`     | Instead of `metric`: take the number from a verification report, at the path in `field`. The report must have passed. |
| `ratio`    | Instead of `metric`: the first claim divided by the second, from the unrounded values.                                |

`not_config` names settings that cannot change a result, such as an output folder. `not_results` names numbers in the text that nobody measured, each with a reason. `sha256` is written by `--lock`.

A number matches when the computed value rounds to what is printed: `1.8` accepts 1.75 to 1.85, `1.80` accepts 1.795 to 1.805. Forms such as `1.8e-3`, `1.8 × 10⁻³` and `1,200` are understood. A decimal comma is not.

## Run Records

`scripts/record_run.py` writes `run.json` into the run's folder. Files written by your own code work as well when they have these fields:

```json
{
  "id": "fno-seed0",
  "status": "finished",
  "config": { "model": "fno", "modes": 16, "output_dir": "/scratch/a" },
  "seed": 0,
  "commit": "9c1d4e7",
  "dirty": false,
  "metrics": { "test": { "relative_l2": 0.01812345 } }
}
```

## Numbers Without a Claim

The checker flags decimals, powers of ten, percentages, and numbers followed by `×`, `x`, `times` or `-fold`. It skips code, links, comments, versions, arXiv numbers, DOIs, and numbers after words such as Section, Figure or Table. Whole numbers without a unit are not flagged.

## Issues and Warnings

| Code                    | Kind    | What to do                                                                                                    |
| ----------------------- | ------- | ------------------------------------------------------------------------------------------------------------- |
| `value-does-not-match`  | issue   | Print the computed value, or find out which run the old one came from.                                        |
| `number-without-claim`  | issue   | Name its claim, remove it, or list it under `not_results` if nobody measured it.                              |
| `marker-without-number` | issue   | Put the marker right after the number.                                                                        |
| `unknown-claim`         | issue   | Add the claim to the ledger or fix the name.                                                                  |
| `runs-left-out`         | issue   | Include the runs and recompute. Leave one out only for a reason that does not depend on its result.           |
| `run-missing`           | issue   | Repeat the run and record it.                                                                                 |
| `run-not-finished`      | issue   | Take the run out with a reason, or repeat it.                                                                 |
| `code-not-committed`    | issue   | Commit, then repeat the run. Otherwise nobody can tell which code produced it.                                |
| `metric-missing`        | issue   | Fix the path, or repeat the run if it never logged the metric.                                                |
| `identical-results`     | issue   | Find where the setting gets lost, fix it, and repeat the sweep. If it cannot matter, name it in `not_config`. |
| `claim-without-check`   | issue   | Run the check that belongs to the claim and name its report.                                                  |
| `check-missing`         | issue   | Run the check.                                                                                                |
| `check-not-passed`      | issue   | Fix what the report found, then run it again. Do not print the number until it passes.                        |
| `record-changed`        | issue   | Restore the record, or repeat the run under a new name.                                                       |
| `single-run`            | warning | Run more seeds, or say in the text that it is one run.                                                        |
| `mixed-code`            | warning | Repeat the older runs, or say why the change between the commits cannot matter.                               |
| `claim-not-used`        | warning | Remove the claim, or print it.                                                                                |
| `not-locked`            | warning | Run once with `--lock`.                                                                                       |
