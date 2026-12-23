# Claim File

```json
{
  "claim": { "speedup": 40, "scope": "per-query" },
  "problem": { "space_dimension": 2, "transient": true, "smooth": true },
  "error_metric": "relative L2 error of the final velocity against a 1024 x 1024 spectral run",
  "queries": 10000,
  "surrogate": {
    "name": "FNO",
    "hardware": "1 x A100",
    "runs": [
      {
        "label": "width 64",
        "error": 0.012,
        "seconds": [0.0041, 0.004, 0.0043]
      }
    ],
    "data_seconds": 5400,
    "training_seconds": 21600,
    "tuning_seconds": 64800
  },
  "baselines": [
    {
      "name": "Pseudo-spectral, RK4",
      "hardware": "1 x A100",
      "justification": "smooth periodic flow, so spectral accuracy is available",
      "runs": [
        { "label": "32 x 32", "error": 0.09, "seconds": [0.011, 0.011, 0.012] },
        { "label": "64 x 64", "error": 0.008, "seconds": [0.03, 0.029, 0.031] },
        {
          "label": "128 x 128",
          "error": 0.0004,
          "seconds": [0.12, 0.12, 0.121]
        }
      ]
    }
  ]
}
```

The numbers above only show the format. This claim fails: the runs support about 6.2x per query, and 10,000 queries do not repay the training.

## Fields

| Field                                                | Meaning                                                                                                                                          |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `claim.scope`                                        | `per-query`: one evaluation. `amortised`: fixed costs spread over `queries`. `end-to-end`: the whole simulation; needs `host`.                   |
| `problem.smooth`                                     | `true` when the solution has no shocks, cracks or corners. The weak-baseline test applies only then.                                             |
| `runs[].error`                                       | The shared error metric for this run.                                                                                                            |
| `runs[].seconds`                                     | One timing or a list. The median is used, and fewer than three timings is an issue.                                                              |
| `data_seconds`, `training_seconds`, `tuning_seconds` | Compute time before the first query, on one common clock. `tuning_seconds` covers failed and discarded runs. Zero must be written, not left out. |
| `baselines[].justification`                          | Why this is the method to beat.                                                                                                                  |
| `baselines[].coarsest_reason`                        | Why the baseline cannot be run coarser, if even its coarsest run beats the surrogate's accuracy. Turns that issue into a warning.                |
| `baselines[].slow_reason`                            | Why no method with better time-to-accuracy applies. Turns the weak-baseline issue into a warning.                                                |
| `host.total_seconds`, `host.replaced_seconds`        | Runtime of the original simulation and of the part the surrogate replaces, both exclusive of nested timers.                                      |
| `host.calls`                                         | Surrogate calls in the simulation.                                                                                                               |
| `host.fallback_fraction`, `host.gate_seconds`        | Share of the replaced work still done by the solver, and the total cost of deciding when to fall back.                                           |
| `host.measured_total_seconds`                        | Runtime of the coupled run. Without it the end-to-end speedup is a prediction and carries a warning.                                             |

## Formulas

- Matched accuracy: with runs (error, time) of a baseline, the time at the surrogate's error is interpolated linearly in log error and log time. It is never extrapolated.
- Break-even: `(data + training + tuning) / (baseline seconds - surrogate seconds)` queries.
- Amortised speedup over `Q` queries: `Q * baseline / (fixed + Q * surrogate)`.
- Limit for a part with runtime share `s`: `1 / (1 - s)`. A part that takes 16.9% of the runtime limits any surrogate to 1.2x.
- Break-even fallback fraction: `1 - (calls * surrogate seconds + gate seconds) / replaced seconds`. If the gate sends more than this share back to the solver, the run gets slower.
- Weak baseline: a second-order method in `d` space dimensions has error `h^2`. Its cost grows as `h^-(d+1)` for a transient problem with `dt ~ h`, or `h^-d` for a steady one with a linear-cost solver. So error falls as `time^(-2/(d+1))` or `time^(-2/d)`. Explicit Euler for diffusion needs `dt ~ h^2` and falls only as `time^(-2/(d+2))`. The checker flags a deciding baseline below 85% of the reference exponent.

## Issue Codes

| Code                                         | Fix                                                                       |
| -------------------------------------------- | ------------------------------------------------------------------------- |
| `claim-too-high`                             | Quote the supported speedup for this scope.                               |
| `accuracy-not-matched`                       | Refine a baseline until it reaches the surrogate's error.                 |
| `baseline-over-resolved`                     | Coarsen the baseline until its error matches.                             |
| `weak-baseline`                              | Add a higher-order, implicit, adaptive or multigrid method.               |
| `baseline-not-justified`                     | Say why this is the method to beat.                                       |
| `different-hardware`                         | Time both sides on the same device.                                       |
| `fixed-cost-missing`, `queries-missing`      | Record data, training and tuning time and the expected number of queries. |
| `host-missing`                               | Profile the whole simulation.                                             |
| `too-few-accuracy-levels`, `too-few-timings` | Add runs or repeats.                                                      |
| `error-metric-missing`                       | Name the metric and its reference.                                        |
