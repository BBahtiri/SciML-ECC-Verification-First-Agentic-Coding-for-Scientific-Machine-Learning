---
name: implement-vpinn-weak-form
description: Implement and verify VPINN weak forms, quadrature, test functions, integration by parts, and boundary terms.
---

# Implement VPINN Weak Form

## Procedure

1. State the strong form, trial space, test space, and regularity assumptions.
2. Derive the weak form term by term and record every boundary contribution.
3. Define element or subdomain mapping, Jacobian, quadrature rule, weights, and test-function derivatives.
4. Implement pointwise integrands separately from weighted reductions.
5. Test polynomial integrals with known exact values.
6. Compare weak residuals against direct numerical integration on a manufactured field.
7. Verify essential and natural boundary conditions independently.

## Required Evidence

- Symbolic-to-code traceability for every weak term.
- Quadrature exactness or convergence evidence.
- Sensitivity test for missing signs, Jacobians, and boundary terms.

## Stop Conditions

Stop when the integration-by-parts convention, normal direction, or test space is ambiguous.
