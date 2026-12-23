---
name: diagnose-coupled-loss-scaling
description: Diagnose imbalance and incompatibility among coupled PDE, energy, boundary, data, and interface objectives.
---

# Diagnose Coupled Loss Scaling

## Procedure

1. Write each raw residual with units and characteristic scales.
2. Log unweighted values, weighted contributions, and parameter-gradient norms from step 0 on. Late in the training the norms may agree although a term was starved. A single equation: `diagnose-training-collapse`.
3. Test uncoupled limits and one-field manufactured solutions.
4. Inspect sampling counts and regions per objective.
5. Nondimensionalize before introducing adaptive weights.
6. Change one scale or weight at a time and predict the expected signal.
7. Validate every field and interface independently.

## Required Evidence

Report the scaling rationale, gradient statistics, field-specific errors, coupling sensitivity, and evidence that weighting did not hide a failed equation.
