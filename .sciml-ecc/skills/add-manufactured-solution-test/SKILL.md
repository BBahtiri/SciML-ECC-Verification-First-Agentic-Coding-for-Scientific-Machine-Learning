---
name: add-manufactured-solution-test
description: Add an independent method-of-manufactured-solutions test for differential operators, residuals, and boundary conditions.
---

# Add Manufactured Solution Test

## Required Inputs

PDE/residual form, domain, coefficients, boundary operators, implementation framework, and desired test cost.

## Procedure

1. Choose a smooth exact field whose derivatives exercise every implemented term. Avoid symmetries that accidentally cancel terms.
2. Symbolically or independently derive the forcing/source term obtained by substituting the field into the governing equation.
3. Derive boundary and initial data from the same exact field.
4. Document domain, parameter values, units/scaling, and excluded singular points.
5. Implement the exact field and forcing independently from the production residual when practical.
6. Evaluate pointwise residual, boundary error, and each equation component on deterministic test points.
7. Compute documented norms, including a maximum norm so localized failures are visible.
8. Add a perturbation or sign-error sensitivity test.
9. Set tolerances based on dtype, derivative order, point scale, and observed numerical precision—not after arbitrary rounding.
10. For discretized solvers, add a small refinement check and expected convergence behavior.

## Output Contract

Include exact solution, derived forcing, boundary data, test domain, point set, norms, thresholds, and limitations.

## Failure Checks

Reject tests that call the same helper to generate both expected and actual derivatives, use only boundary points, or pass because the manufactured field nullifies a missing PDE term.
