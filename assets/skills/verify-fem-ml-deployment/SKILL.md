---
name: verify-fem-ml-deployment
description: Verify a learned component inside a finite-element host from material-point behavior through structural response.
---

# Verify FEM-ML Deployment

## Procedure

1. Specify the solver/model contract for units, tensor order, state, dtype, and error status.
2. Reproduce offline inference inside the host interface.
3. Test state initialization, commit, rollback, restart, and checkpoint loading.
4. Compare stress and tangent on canonical material-point paths.
5. Run single-element tests before structural benchmarks.
6. Compare force-displacement, fields, convergence, runtime, and failure behavior against the reference model.

## Required Evidence

Include host version, element type, integration scheme, load path, tolerances, extrapolation policy, and rollback result.
