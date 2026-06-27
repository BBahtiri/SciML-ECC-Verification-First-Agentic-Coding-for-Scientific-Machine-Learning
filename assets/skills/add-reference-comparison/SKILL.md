---
name: add-reference-comparison
description: Add a reproducible comparison against an analytical, experimental, FEM, FDM, FVM, or trusted simulation reference.
---

# Add Reference Comparison

## Procedure

1. Record the reference source, version, assumptions, mesh/grid, units, and uncertainty.
2. Define coordinate, field, tensor, and sign mappings before comparison.
3. Choose interpolation that does not hide discontinuities or violate conservation.
4. Report absolute, relative, maximum, and problem-specific errors.
5. Separate boundary, interior, interface, and extrapolation regions.
6. Add plots of fields and errors with units and identical scales.
7. Automate a representative tolerance check.

## Required Evidence

The reference must be independent from the tested implementation, and limitations must state discretization and interpolation error.
