---
name: verify-consistent-tangent
description: Verify constitutive Jacobians or algorithmic tangents used by Newton and finite-element solvers.
---

# Verify Consistent Tangent

## Procedure

1. Define stress, strain, state, time-integration, and tensor-basis conventions.
2. Hold the intended prior state fixed while perturbing the current increment.
3. Compare the provided tangent with autodiff or centered finite differences over a step-size study.
4. Test elastic, inelastic, loading, unloading, and near-transition states.
5. Check major/minor symmetries only when the formulation requires them.
6. Run a one-element Newton convergence test.

## Required Evidence

Report componentwise and norm errors, perturbation sizes, state points, solver iterations, and unsupported nondifferentiable regions.
