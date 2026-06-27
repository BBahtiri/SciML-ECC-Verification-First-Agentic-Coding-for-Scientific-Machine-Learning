---
name: verify-thermodynamic-consistency
description: Verify free energy, conjugate forces, internal variables, dissipation, objectivity, and admissibility of learned constitutive models.
---

# Verify Thermodynamic Consistency

## Procedure

1. State the thermodynamic potential, state variables, internal variables, and sign convention.
2. Derive conjugate quantities and dissipation independently from code.
3. Check frame invariance and material symmetries on transformed states.
4. Evaluate dissipation on elastic, monotonic, cyclic, unloading, and held-load paths.
5. Report minimum dissipation and every violating state, not only averages.
6. Test behavior near admissibility boundaries and outside the training envelope.

## Required Evidence

Provide path definitions, units, inequality tolerance, transformation tests, and the response to a deliberately inconsistent model.
