# Candidate File

```json
{
  "condition_tolerances": { "boundary": 0.001, "initial": 0.001 },
  "candidates": [
    {
      "name": "seed 3, step 40000",
      "equation": {
        "points": [
          [0.1, 0.2],
          [0.4, 0.7]
        ],
        "values": [0.002, -0.001]
      },
      "conditions": {
        "boundary": { "points": [[0.0, 0.2]], "values": [0.0004] },
        "initial": { "values": [0.0002, -0.0001] }
      },
      "error": {
        "source": "reference-solver",
        "reference_error": 0.0005,
        "values": [0.004, -0.006],
        "scale": 1.3
      }
    }
  ],
  "selected": "seed 3, step 40000",
  "claimed_error": 0.005
}
```

## Fields

| Field                    | Meaning                                                                                                                                                  |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `condition_tolerances`   | Largest accepted violation of each boundary, initial or interface condition, after scaling. Every candidate must report every condition listed here.     |
| `equation`, `conditions` | Pointwise residuals before any loss weight. `points` is optional and gives the place of the maximum. `weights` are quadrature weights, equal by default. |
| `scale`                  | Divides the values of its block: use the size of the source term for a residual and of the solution for an error. Default 1.                             |
| `error.source`           | `analytical`, `manufactured`, `reference-solver` or `measurement`.                                                                                       |
| `error.reference_error`  | The reference solver's own error in the same norm, from a refinement study.                                                                              |
| `bound`                  | Optional: `residual_constant` C, `condition_constant` D and a `derivation`. See below.                                                                   |
| `selected`               | The candidate you chose. A single candidate counts as selected.                                                                                          |
| `claimed_error`          | The accuracy you want to state, root mean square after scaling (maximum when only a bound exists).                                                       |

## When a Residual Does Bound the Error

For a linear problem `L u = f` the error `e` satisfies `L e = r`, so its size is the residual times the size of the inverse of `L`. The residual says something about the error only when that inverse is known.

- `-eps u'' + u = f` with given end values: `max |e| <= max |r| + max |boundary error|` by the maximum principle. So C = D = 1.
- `-u'' = f` on an interval of length `L` with given end values: C = `L^2 / 8`, D = 1.
- `-u'' - k^2 u = f` close to a resonance: C grows without limit as `k^2` approaches an eigenvalue. In the reference case a residual of 0.01 goes with an error of 0.1.

Nonlinear and time-dependent problems need their own stability estimate, whose constant often grows exponentially in time. Without one, leave `bound` out and measure the error.

The checker takes the maxima over your sample points, so sample densely where the residual varies.

## Issue Codes

| Code                                              | Fix                                                                            |
| ------------------------------------------------- | ------------------------------------------------------------------------------ |
| `condition-not-reported`                          | Evaluate that condition separately for this candidate.                         |
| `condition-violated`                              | Build the condition in, raise its weight, or choose another candidate.         |
| `wrong-candidate-selected`                        | Choose the accepted candidate with the smallest error.                         |
| `selected-without-error`                          | Get an error or a bound for every candidate.                                   |
| `accuracy-from-residual`                          | Remove the accuracy claim or measure the error.                                |
| `claim-too-low`                                   | State the error the evidence gives.                                            |
| `reference-error-missing`, `reference-too-coarse` | Refine the reference and record its own error.                                 |
| `bound-violated`, `bound-not-derived`             | The constants do not belong to this problem; derive them or measure the error. |
