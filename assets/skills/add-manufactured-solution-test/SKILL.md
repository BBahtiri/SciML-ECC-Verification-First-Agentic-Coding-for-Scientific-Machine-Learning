---
name: add-manufactured-solution-test
description: Add an independent method-of-manufactured-solutions test for a solver, PDE residual, PINN or boundary condition. Derives the source term and boundary data symbolically, rejects solutions that would hide a bug, and measures the observed order of convergence. Use when a discretisation, residual or boundary implementation is new, changed or suspected wrong.
---

# Add Manufactured Solution Test

Pick the solution, derive the source that makes it exact, run the code, and check that the error falls at the order the scheme promises. Code that drops to first order still runs and still plots well: in the reference case three such bugs leave an error of 1 to 3% on the finest grid.

## Required Inputs

PDE or residual form, domain, coefficients, boundary operators, implementation framework, formal order of the scheme, and desired test cost.

## Procedure

1. Choose a smooth exact field with no symmetry, and coefficients that vary. `sin(pi*x)*sin(pi*y)` with a constant coefficient is a poor choice: its data vanish on the boundary, its two second derivatives are equal, and swapped axes go unnoticed.
2. Write the problem as in `references/problem-format.md`, one entry per term of the equation. Expand products: `-(k u_x)_x` is two terms. `references/example-transport.json` is a complete example.
3. Run `python scripts/manufacture.py PROBLEM.json --out mms_case.py`, with `--module numpy` for arrays. Fix every issue and read every warning before you use the result. For other languages, compare your source with the printed `samples`.
4. Feed the source, boundary data and initial state from that module to the implementation. Never let the code under test compute them.
5. For a pointwise residual (PINN, strong form), evaluate it on the exact field. It must vanish to within the precision of the derivatives, in a maximum norm, term by term and at the boundary.
6. For a discretisation, run at least three levels, each refined by a constant factor. Refine space and time together so that both errors fall at the same rate, or one at a time with the other held far finer.
7. Record at least the mean square and the maximum error, then run `python scripts/check_order.py ERRORS.json`. The maximum norm finds errors at a boundary that an average hides.
8. Prove that the test bites: plant one sign error and one lower-order stencil, and see it fail. `audit-test-suite` does this for every term, neighbour and boundary value, and lists what goes unnoticed.
9. Set tolerances from dtype, derivative order and point scale, not from the result. Add the coarsest levels to the automated tests.
10. Run `python scripts/reference_case.py` when the method is in doubt. It shows a second-order solver passing, five bugs caught by the order, and a sixth that a constant coefficient hides.

`scripts/manufacture.py` and the reference case need SymPy. `scripts/check_order.py` and the generated module do not.

## Output Contract

Include exact solution, derived forcing, boundary data, test domain, levels or point set, norms, observed against expected order, thresholds, and limitations.

## Failure Checks

Reject tests that call the same helper to generate both expected and actual derivatives, use only boundary points, or pass because the manufactured field nullifies a missing PDE term. An observed order that is too high also needs an explanation.

## Limits

This verifies the code, not the model: a manufactured solution says nothing about whether the equation describes the physics. It needs a smooth solution, so shocks, cracks and contact need their own tests. A trained network has no formal order; use step 5 for its residual and `audit-residual-claim` for its accuracy.
