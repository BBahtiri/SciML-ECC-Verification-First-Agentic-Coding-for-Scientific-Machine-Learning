---
name: design-path-dependent-splits
description: Design leakage-resistant training, validation, and test splits for histories, trajectories, load paths, and stateful systems.
---

# Design Path-Dependent Splits

## Procedure

1. Define the independent experimental or simulated unit before windowing.
2. Group all windows, increments, and augmentations from one trajectory into one split.
3. Separate interpolation, extrapolation, multiaxial, rate, and environment tests.
4. Fit normalization using training trajectories only.
5. Hash and persist split membership.
6. Test that no parent trajectory or near-duplicate crosses splits.

## Required Evidence

Publish split rules, group identifiers, parameter ranges, leakage checks, and per-regime metrics.
