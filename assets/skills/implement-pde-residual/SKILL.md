---
name: implement-pde-residual
description: Implement or review a strong-form PDE residual with explicit symbols, tensor shapes, derivatives, and independent numerical checks.
---

# Implement PDE Residual

## Required Inputs

Governing equation, domain, coordinates, dependent fields, parameters, source terms, initial/boundary conditions, nondimensionalization, and framework.

## Procedure

1. Rewrite each equation as `R(x, u, derivatives, parameters) = 0`.
2. Create a table for every symbol: code name, physical meaning, shape, units, dtype, device, and valid range.
3. Declare coordinate ordering and output-channel ordering.
4. List derivatives by field, coordinate, order, and expected shape.
5. Implement the smallest pure residual function supported by the repository.
6. Avoid reductions inside the residual; return pointwise components so tests and losses can inspect them.
7. Make broadcasting intentional. Assert or test critical shapes at the boundary.
8. Preserve autodiff graphs for higher derivatives and avoid detached/recreated coordinate tensors.
9. Test an analytic or manufactured field with a derived source term.
10. Compare selected derivatives with central finite differences away from boundaries.
11. Check residual scaling, units, and sign conventions term by term.

## Verification Requirements

- A zero or known residual case.
- A perturbation test that makes the residual nonzero.
- Separate tests for multi-field/channel shapes.
- Boundary-independent interior points.
- Tolerances justified by derivative order and dtype.

## Escalate When

The PDE form, coordinate system, source sign, coefficient regularity, mixed derivative, interface condition, or nondimensionalization is ambiguous.

## Do Not

Do not tune loss weights until the raw residual is verified independently.
