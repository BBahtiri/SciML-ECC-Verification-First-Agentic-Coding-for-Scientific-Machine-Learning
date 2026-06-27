---
name: implement-boundary-conditions
description: Implement and verify Dirichlet, Neumann, Robin, periodic, initial, interface, or hard-constrained boundary conditions.
---

# Implement Boundary Conditions

## Required Inputs

Boundary segmentation, outward-normal convention, condition type and value on each segment, initial conditions, coordinate mapping, and enforcement strategy.

## Procedure

1. Build a boundary table with segment name, geometric predicate, condition, target field/channel, units, and sampling method.
2. Decide hard versus soft enforcement per condition. State why the chosen representation preserves the intended solution space.
3. Keep boundary sampling separate from interior sampling.
4. For Dirichlet conditions, compare the correct output channel to the target value.
5. For Neumann/Robin conditions:
   - compute gradients with respect to physical coordinates;
   - define outward unit normals explicitly;
   - evaluate `n · flux` with checked shapes and signs.
6. For periodic conditions, pair corresponding points and compare both values and required derivatives.
7. For interface conditions, test field continuity and flux/jump conditions separately.
8. Test corners and intersections deliberately; do not let overlapping masks double count silently.
9. Report unweighted physical errors separately from training loss.

## Verification Requirements

- Every segment receives samples.
- Geometric predicates exclude interior points within tolerance.
- Exact boundary fields give near-zero error.
- Sign-reversed normals fail a flux test.
- Validation uses boundary points not reused for optimization.

## Escalate When

Boundary segments overlap inconsistently, normals are undefined, geometry tolerances are scale-dependent, or the mathematical problem is over/under-constrained.
