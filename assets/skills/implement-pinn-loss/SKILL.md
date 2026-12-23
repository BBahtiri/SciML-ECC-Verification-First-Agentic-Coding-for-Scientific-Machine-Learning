---
name: implement-pinn-loss
description: Implement a transparent PINN objective with separate physical terms, scaling, logging, and validation metrics.
---

# Implement PINN Loss

## Required Inputs

Residual functions, boundary/initial/data constraints, samplers, weighting policy, reduction convention, and training loop.

## Procedure

1. Enumerate objectives: PDE components, boundary segments, initial conditions, observations, interfaces, regularizers, and conservation terms.
2. Return a named loss dictionary before forming the scalar total.
3. Define each term's pointwise error, reduction, units, and sample count.
4. Normalize residuals using documented physical or numerical scales; never rely on unexplained constants.
5. Apply weights once, at the total-loss boundary.
6. Log raw loss, weighted contribution, validation error, and parameter-gradient norm for every term, from step 0 on. `diagnose-training-collapse` needs them if the training fails.
7. Ensure empty samples, wrong channels, and incompatible shapes fail clearly.
8. Keep validation points independent from optimization collocation points.
9. Test that each term responds to a controlled violation of its constraint.
10. Compare total loss against the explicit weighted sum in a unit test.
11. Choose checkpoints and architectures by error, not by loss: see `audit-residual-claim`.

## Verification Requirements

- Zero on a field satisfying the relevant constraint.
- Nonzero under targeted perturbation.
- Stable scale under equivalent changes in sample count.
- No detached terms before backward propagation.
- Reported total matches optimization total.

## Escalate When

Objectives conflict, weights carry incompatible physical units without nondimensionalization, or adaptive weighting changes the optimization problem in an undocumented way.
