---
name: keep-claim-ledger
description: Tie every number in a report, README, paper draft or slide text to the runs, metrics and verification reports behind it, and find numbers that match no run, seeds left out, failed or edited runs, uncommitted code and swept settings that never reached the code. Use when writing or updating results in a document, before a release or submission, and when someone asks where a number comes from.
---

# Keep a Claim Ledger

Numbers drift. A run is repeated, a seed is dropped, a table is typed by hand, and the text still reads well. The ledger recomputes each printed number from the run records, so a wrong one fails like a broken test.

## Required Inputs

The document in Markdown or LaTeX, one folder per run with its configuration, seed and metrics, and the reports of the checks that were run.

## Procedure

1. Record every run when it ends, also the failed ones: `python scripts/record_run.py RUN_DIR --config CONFIG.json --metrics METRICS.json --seed 0`. It adds the commit and whether the code was changed since.
2. Never write a record by hand or from memory. If a run has no record, repeat it.
3. Mark each result in the text with its claim. Markdown: `1.8%<!-- claim: test-error -->`, which stays invisible. LaTeX: `\claim{test-error}{1.8}\%` with `\newcommand{\claim}[2]{#2}`.
4. Describe each claim in the ledger as in `references/ledger-format.md`: the metric, all runs with that configuration, how they are combined, and the verification report it rests on.
5. Give every left-out run a reason that you would say to a reviewer.
6. Run `python scripts/check_ledger.py LEDGER.json --lock` once. It stores the hashes of the records. Run it without `--lock` from then on, also in continuous integration.
7. Fix the text or the runs, not the ledger. To replace a stored hash you must delete it by hand and say why in the commit.
8. When a number changes, change it everywhere. The checker lists each place where a claim is printed.

`python scripts/reference_case.py` runs a small study with 21 runs, passes its honest report and catches eight planted mistakes, each of which leaves a report that reads well.

## Which Check Belongs to Which Claim

| Claim                          | Report under `checks`                                  |
| ------------------------------ | ------------------------------------------------------ |
| Test error of a model          | `design-path-dependent-splits` or `verify-solver-data` |
| Accuracy of a PINN             | `audit-residual-claim`                                 |
| Speedup                        | `audit-speedup-claim`                                  |
| Stable for so many steps       | `audit-rollout-stability`                              |
| A number from a simulation     | `verify-solver-run`                                    |
| Conservation, symmetry, bounds | `run-physics-audit`                                    |

## Required Evidence

The ledger with its hashes, the run records, the verification reports, and the checker's output with no issue.

## Stop Conditions

Stop when a number cannot be traced to a run. Remove it or repeat the run; do not mark it as "not a result". Stop when runs with different settings give identical results, because the whole sweep is then void.

## Limits

The ledger shows that a number follows from the records, not that the experiment was right. It cannot see runs that nobody recorded, numbers in words or in figures, or whole numbers without a unit. A verification report counts as passed when it says so.
