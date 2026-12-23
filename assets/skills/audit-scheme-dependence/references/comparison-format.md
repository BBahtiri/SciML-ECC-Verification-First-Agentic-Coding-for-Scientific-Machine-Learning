# Comparison File

`python scripts/reference_case.py --example good` prints a complete file. In short:

```json
{
  "quantity": "velocity at t = 0.4",
  "claim": "equation",
  "claimed_error": 0.05,
  "own_solver": "central differences, 256 cells, sampled at 64",
  "reference_order": 2,
  "cases": [
    {
      "name": "test 1",
      "model": [0.71, 1.02, 1.29, 0.98],
      "own": [0.69, 1.01, 1.31, 0.99],
      "reference": [0.7, 1.0, 1.3, 1.0],
      "reference_coarser": [0.703, 1.003, 1.294, 1.0],
      "other": [0.695, 0.995, 1.31, 1.0]
    }
  ],
  "refined": [
    {
      "changed": "time step",
      "cases": [{ "name": "test 1", "model": [0.71, 1.02, 1.29, 0.98] }]
    }
  ]
}
```

One file holds one quantity. Every list belongs to the same points in the same order. For large fields a few thousand points per case are enough.

| Field               | Meaning                                                                                                                                                             |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `claim`             | `equation`: the model solves the equation. `solver`: the model reproduces its training solver at its resolution. Default `equation`.                                |
| `claimed_error`     | The relative error you want to state. Default: the difference from the training solver, because that is what a test set from this solver measures.                  |
| `own_solver`        | Scheme, grid and time step of the training data. For a model trained on converged data, this is the converged solver.                                               |
| `model`             | The model's answer.                                                                                                                                                 |
| `own`               | The training solver's answer to the same case, at the resolution of the training data.                                                                              |
| `reference`         | The exact or converged answer.                                                                                                                                      |
| `reference_coarser` | The reference on a grid twice as coarse. The script takes the error of the reference from the difference and from `reference_order`, the order of the scheme, or 1. |
| `reference_error`   | Instead of `reference_coarser`: the relative error of the reference if you know it, 0 for an exact solution.                                                        |
| `other`             | Optional: a second scheme.                                                                                                                                          |
| `refined`           | The model with a finer time step or grid, at the points of the reference. `changed` names what was refined.                                                         |

## What Is Computed

All errors are root mean squares divided by the variation of the reference about its mean in each case. An offset such as 293 kelvin does not make them look small.

The script compares two error fields point by point: the error of the training solver, `own - reference`, and the error of the model, `model - reference`. It reports two numbers:

- **Share:** how much of the solver's error is found in the model. 1 means all of it, 0 none.
- **Alignment:** the cosine between the two fields. It is close to 1 when the model has no other error, and close to 0 when the two errors have nothing in common.

This needs only the answers of the model, so it works for any network. For small models the weights or the eigenvalues of the Jacobian tell the same story, see the sources.

## Issues and Warnings

| Code                      | Kind    | When                                                                       | What to do                                                                                                                               |
| ------------------------- | ------- | -------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `reference-not-checked`   | issue   | Neither `reference_coarser` nor `reference_error` is given                 | Show that the reference has settled.                                                                                                     |
| `reference-not-converged` | issue   | The error of the reference is over 0.3 times the error it judges           | Refine the reference further, or use a scheme of higher order.                                                                           |
| `error-understated`       | issue   | The error is over 1.5 times the claimed one                                | State the error against the reference.                                                                                                   |
| `learned-the-scheme`      | issue   | Share over 0.5 and alignment over 0.7                                      | Train on converged data that is sampled at the model's grid, or claim `solver`.                                                          |
| `schemes-too-similar`     | issue   | The second scheme has the training solver's error, by the same two limits  | Remove it from the argument, or use a scheme with another kind of error.                                                                 |
| `resolution-baked-in`     | issue   | The error grows more than 3 times with the finer step or grid              | Train with a time integrator of higher order or smaller steps, and give the model the grid spacing. Until then, state the step and grid. |
| `second-scheme-is-wrong`  | warning | The model differs much more from the second scheme than from the reference | Do not blame the model. The second scheme is the inaccurate one.                                                                         |
| `not-refined`             | warning | `refined` is missing                                                       | Run it, or state that the result holds for the training resolution only.                                                                 |

With `claim` set to `solver`, only the reference, the second scheme and the claimed error are checked. The supported statement then names the solver and its error.

## How It Was Tested

- `python scripts/reference_case.py --table 40`: all five planted mistakes are found in 40 of 40 sets of random fields, and the model of the equation passes in 40 of 40. The limit for refinement was set on other sets.
- Neural networks in PyTorch, not shipped, on the same equation with three random starts each. A convolutional stepper trained on upwind data differs from its solver by 1.4 to 2.1% and from the exact solution by 19 to 21%. A hybrid of the known equation and a learned correction does so by 0.1 to 0.2% and 19 to 20%. The share is 1.00 or 1.01 in all six. Trained on converged data, their errors are 2.0 to 3.3% and 0.1 to 0.2%, and no issue is found.

All tests are on one equation in one dimension, where the numerical error is a smooth diffusion. With shocks, chaotic flows or statistics instead of fields, compare averages and spectra rather than points.

## Sources

- Neural networks inside PDE solvers learn the truncation error of their training data, and the eigenvalues of the model show it: [Mohan, Chattopadhyay and Miller 2024](https://arxiv.org/abs/2411.15101).
- A model of a continuous process must converge when the time step is refined: [Krishnapriyan and others 2022](https://arxiv.org/abs/2202.08494).
- Neural ODEs trained with coarse steps lose their accuracy with a better solver: [Ott and others 2020](https://arxiv.org/abs/2007.15386).
