---
name: design-path-dependent-splits
description: Design and check training, validation and test splits for trajectories, load paths, time series, molecular dynamics snapshots and other data where neighbouring samples resemble each other. Finds groups and windows that cross splits, forecast splits without a gap, scalers fitted on test data and copied trajectories. Use before training on such data, and when a test score looks too good.
---

# Design Path-Dependent Splits

Snapshots of one trajectory are not independent samples. In the reference case the same model scores an R² of 0.78 on random snapshots and 0.55 on specimens it has not seen. Only the second number says how it does on a new specimen.

## Required Inputs

Every sample with its parent trajectory, its time and its model input, the fitted scaler, and one sentence on what is new when the model is used: a new specimen, a new load path, or the future of a system already seen.

## Procedure

1. Define the independent unit before you cut windows: the specimen, simulation, molecule or load path. Trace it from the raw files, not from the array you were given.
2. Choose the strategy from the use. New units: split by group. The future of known units: split each one in time, with a gap longer than its memory.
3. Keep every window, increment and augmented version of a unit in the unit's split. Augment after splitting.
4. Hold out separate test sets for interpolation, extrapolation, rates, multiaxial paths and environments, and report each one alone.
5. Fit scalers, reduced bases and feature selection on the training samples only.
6. Write the file described in `references/splits-format.md` and run `python scripts/check_splits.py SPLITS.json`. Fix every issue. For each warning, say why it is harmless or fix it.
7. Store `membership_sha256` with the results, and pass it as `--expect-hash` whenever the split is used again.
8. With fewer than about thirty groups, use grouped folds so that every group is tested once, and report the spread. In the reference case one fold of six specimens scores 0.35 and another 0.70.
9. Run `python scripts/reference_case.py` when a check is in doubt. It passes an honest split by specimen and one in time, and catches five planted mistakes.

For a sweep made with `generate-solver-data`, `verify-solver-data` checks groups, duplicates and edits in the sweep's own format. Use this skill for time blocks, windows and scalers.

## Required Evidence

- The split rule, the group identifiers and the number of groups, not only of samples, in each split.
- The checker's report, its warnings with an answer to each, and the membership hash.
- Parameter ranges per split, and metrics per group and per regime.

## Stop Conditions

Stop when a sample cannot be traced to its unit, or when a published score came from a split that fails. Repair the split, retrain and report the new score: choosing a model on leaked data cannot be undone by testing it again.

## Limits

The checker sees inputs and labels only. It cannot find leakage through a feature that encodes the answer, through hyperparameters tuned on the test set, or through windows of one trajectory that do not touch each other and carry different labels.
