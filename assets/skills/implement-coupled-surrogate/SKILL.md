---
name: implement-coupled-surrogate
description: Implement a surrogate that predicts several coupled fields at once, with per-field scaling, dimensionless coupling terms in the loss, hard coupling where one field follows from another, and a reference case that shows each choice failing and working.
---

# Implement Coupled Surrogate

Use when one model predicts two or more physical fields that act on each other: temperature and displacement, pressure and displacement, damage and displacement, velocity and pressure.

## Procedure

1. Write the spec first with `formulate-physics-problem`: every field with its unit, the coupling terms, and the coupling direction (one-way or two-way).
2. Pick the coupling design. For one-way coupling, learn the driving field and compute the driven field with the known physics where it is cheap (hard coupling). For two-way coupling, predict all fields from one model with a shared latent space or one output head per field.
3. Scale each field before it enters the loss, the latent space or the normaliser. Use the spread of the training data and compare it with a characteristic value from the physics; a constrained response (a clamped bar, a confined layer) can be orders of magnitude below the naive scale. Report each field's share of the loss.
4. Write each coupling term in the loss (interface condition, coupled balance law) as a residual divided by its characteristic value, and give its weight a reason. Sweep the weight and report the trade-off between field errors and the coupled residual; never leave a residual in physical units.
5. Report the error of every field separately, in physical units, on held-out cases. A combined error hides the small field.
6. Audit the trained model with `audit-multiphysics-coupling`, and with `diagnose-coupled-loss-scaling` when one field stops improving.
7. Run `python scripts/reference_case.py` when a scaling or weighting choice is in doubt; it shows each failure on a thermo-elastic bilayer in seconds.

## Required Evidence

- The scale of every field, how it was chosen, and its share of the loss.
- Per-field held-out errors and the coupled residuals of the coupling contracts.
- The weight of every coupling term, its dimensionless form and the trade-off sweep behind it.

## Stop Conditions

Stop when a field's unit or characteristic value is unknown, when a coupling term cannot be written as a dimensionless residual, or when one field's share of the loss is below about 1% after scaling.
