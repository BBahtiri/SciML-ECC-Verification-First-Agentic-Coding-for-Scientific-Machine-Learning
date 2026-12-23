---
name: audit-residual-claim
description: Audit a PINN, VPINN or other solution whose quality rests on a small PDE residual or training loss. Reports equation, boundary and initial residuals separately, ranks models by independent error and never by residual, and checks error bounds. Use before choosing a checkpoint or architecture by loss, or calling a solution accurate because its loss is low.
---

# Audit Residual Claim

A small residual says the equation is nearly satisfied at the points you sampled. It does not say the solution is close. In the reference case the model with the lowest residual has twelve times the error of the best one, and ranking by residual reverses the whole order.

## Required Inputs

The trained candidates, their pointwise residual for every term of the loss, a tolerance for each boundary, initial and interface condition, and one independent source of error.

## Procedure

1. Evaluate every term on points that were not used for training. Keep the pointwise values; do not start from the averaged loss.
2. Split the residual into the equation and each condition, unweighted. Set the tolerance of each condition from the physics, before you look at the values.
3. Get an independent error for every candidate, in this order of preference: an exact or manufactured solution (`add-manufactured-solution-test`), a reference solver whose own discretisation error you know (`add-reference-comparison`), a measurement, or a bound with a derivation.
4. Write the file described in `references/candidate-format.md` and run `python scripts/check_residual.py CANDIDATES.json`.
5. Accept only candidates that hold every condition. Choose among them by error. Use the residual to find where a model is wrong, not to say how wrong it is.
6. When the report says a residual is concentrated, plot the residual and the error there.
7. If you must select on a residual because nothing else exists, say so in the report and claim no accuracy.
8. Run `python scripts/reference_case.py` when the reasoning is in doubt. It trains three small models in which the lowest residual has the largest error, and catches four planted mistakes.

## Required Evidence

- The checker's report: root mean square, maximum and its place for every term, and the error of every candidate with its source.
- The rule used to select the model, and the error of the selected one.
- For a bound, its constants and their derivation.

## Stop Conditions

Stop when a condition has no separate residual, when the reference is not at least three times more accurate than the error it judges, or when a bound is violated by a measured error. Never state an accuracy that comes from the loss alone.
