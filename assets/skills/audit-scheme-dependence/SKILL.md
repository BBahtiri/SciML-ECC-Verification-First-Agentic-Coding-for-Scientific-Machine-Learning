---
name: audit-scheme-dependence
description: Find out whether a learned model reproduces the physics or the numerical error of the solver that made its training data. Compares the model with its training solver and with a converged reference, checks a second scheme, and repeats the run with a finer time step and grid. Use for neural operators, learned steppers, closures, neural ODEs and hybrid solvers trained on simulation data, before saying that a model solves the equation, generalizes, or is accurate to the error on its test set.
---

# Audit Scheme Dependence

A test set from the training solver contains the same numerical error as the training set. A model that learns this error looks perfect. In the reference case it agrees with its solver to eight digits and is 23% off the exact solution. It has learned the numerical diffusion of the upwind scheme, down to the coefficient.

## Required Inputs

The trained model, the solver and grid that made its training data, test cases, and a converged reference for these cases: an exact solution, or a solver run on finer grids until the answer settles.

## Procedure

1. Decide what you want to claim. "Solves the equation" needs all steps. "Reproduces solver X on this grid" needs steps 2 and 3, and is often enough for a surrogate. Write it into the file as `claim`.
2. Get the reference and its own error: `verify-solver-data` has the convergence check. The training solver on the next finer grid is not a reference. In the reference case that is still 14% off, and it makes a model with 23% error look like one with 9%.
3. Run the training solver on the same cases, at the resolution of the training data. Take all fields at the same points. If the solver stores cell averages, average the reference over the cells too.
4. Run the model with half the time step and, if it accepts one, on a finer grid. Change nothing else.
5. Write the file described in `references/comparison-format.md` and run `python scripts/check_scheme.py COMPARISON.json`.
6. If the model learned the scheme, change the data, not the network: compute on a finer grid or with a better scheme until the answer settles, then sample at the model's grid. The same model trained on such data has an error of 0.3% in the reference case.
7. Quote the error against the reference, together with the time step and the grids for which it was shown.

## What a Second Scheme Shows

Testing on data from another scheme is a popular shortcut. Alone, it misleads in both directions. In the reference case the second scheme is upwind with a better time integrator. The model with 23% error differs from it by 6%, the model with 0.3% error by 28%. A second scheme helps only if its own error is small, and unlike the one of the first. The script checks both when you add it as `other`.

## Required Evidence

- The checker's report and the statement it supports.
- The training solver with scheme, grid and time step, and its error against the reference.
- The refinement study of the reference, or the exact solution.

## Stop Conditions

Stop when there is no reference that is at least three times more accurate than the model, or when nobody knows which scheme and grid made the training data. Then claim agreement with the data and nothing about the equation.
