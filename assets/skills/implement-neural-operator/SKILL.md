---
name: implement-neural-operator
description: Implement operator-learning models with explicit function-space contracts, discretization handling, splits, and generalization tests.
---

# Implement Neural Operator

## Procedure

1. Define input functions, coordinates, parameters, output functions, and units.
2. Document grid or mesh representation, boundary encoding, normalization, and channel order.
3. Split by independent functions or parameter fields before derived snapshots.
4. Implement architecture-specific modes, padding, lifting, projection, or branch/trunk contracts.
5. Test shape behavior on supported discretizations.
6. Evaluate unseen parameters and resolutions separately.
7. Compare with a simple interpolation or reduced-order baseline.
8. If the model feeds its own output back, audit the long rollout with `audit-rollout-stability`.
9. If the training data come from a solver, find out with `audit-scheme-dependence` whether the model learned the equation or the error of that solver.
10. If you start from a pretrained model, run `audit-fine-tuning` before you train: it shows what the pretraining data do not cover and which small model to beat.

## Required Evidence

Include inverse-normalized physical metrics, split identity, parameter count, runtime, resolution transfer, and failure cases.
