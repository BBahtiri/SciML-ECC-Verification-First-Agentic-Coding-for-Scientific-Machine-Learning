---
name: verify-solver-data
description: Verify solver-generated training data before any model sees it, covering mesh convergence with observed order and GCI, split leakage, tampering, mixed solver settings and extrapolation labels.
---

# Verify Solver Data

Use after `generate-solver-data` and before training, and on any dataset whose origin or splits are unclear.

## Procedure

1. Check the solver first: run `add-manufactured-solution-test`, or the backend's manufactured mode, at three or more mesh sizes.
2. Check the mesh of the sweep: `python scripts/check_convergence.py --backend NAME --parameters '{...}' --elements N1 N2 N3 --quantity Q --expected-order P`, or `--data SERIES.json` for results from another solver. Use a representative and a hardest case, and put both through `verify-solver-run`. A model trained on data that has not converged learns the error of the solver along with the physics: `audit-scheme-dependence`.
3. Check the dataset: `python scripts/check_dataset.py --dataset DATASET_DIR --extrapolation PARAM` (declare every parameter the test set is meant to extrapolate in). When cases are histories cut into windows or split in time, also run the checker of `design-path-dependent-splits`.
4. Fix every issue at its source: regenerate rather than edit data, and re-split by group rather than drop cases.
5. Label the warnings: test cases outside the training range of an undeclared parameter are reported as extrapolation, not mixed into the interpolation error.
6. Run `python scripts/reference_case.py` when the checks themselves are in doubt; it shows a clean dataset passing and eight seeded defects caught.

Work through `references/checklist.md` and attach it to the dataset.

## Required Evidence

- The convergence report: observed order, extrapolated value and fine-grid GCI.
- The dataset report with no issues, and the labelled warnings.
- The provenance hash that ties the report to the data.

## Stop Conditions

Stop when the observed order is far from the theoretical one, when the differences between meshes oscillate, or when any group or parameter set crosses splits.
