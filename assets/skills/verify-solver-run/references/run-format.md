# Run File

```json
{
  "case": "heated plate, 40 x 40 cells",
  "answer": "steady",
  "results": { "peak temperature rise": 53.7 },
  "completion": { "exit_code": 0 },
  "inputs": {
    "requested": { "conductivity": 1.5, "scheme": "second order" },
    "used": { "conductivity": 1.5, "scheme": "second order" }
  },
  "solves": {
    "tolerance": 1e-8,
    "steps": [{ "at": "iteration 412", "residual": 7.9e-9 }]
  },
  "steady": {
    "peak temperature rise": {
      "tolerance": 0.001,
      "history": [
        0, 31, 45, 50.8, 52.9, 53.5, 53.7, 53.7, 53.7, 53.7, 53.7, 53.7
      ]
    }
  },
  "balances": {
    "heat": { "generated": 1200.0, "out": 1199.4, "tolerance": 0.005 }
  },
  "refinement": {
    "mesh": {
      "order": 2,
      "tolerance": 0.01,
      "levels": [
        { "size": 0.1, "values": { "peak temperature rise": 51.9 } },
        { "size": 0.05, "values": { "peak temperature rise": 53.34 } },
        { "size": 0.025, "values": { "peak temperature rise": 53.7 } }
      ]
    }
  },
  "bounds": {
    "temperature": { "lowest": 20.0, "highest": 73.7, "allowed": [20.0, 400.0] }
  },
  "reference": {
    "peak temperature rise": {
      "value": 53.8,
      "tolerance": 0.01,
      "source": "series solution, 50 terms"
    }
  }
}
```

All tolerances are relative, except the one in `solves`, which is in the units of the residual.

| Field        | Meaning                                                                                                                                                                                                  |
| ------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `answer`     | `steady` or `transient`: what the result is, not how the solver got there. A steady state reached by time stepping is `steady`.                                                                          |
| `results`    | The numbers you want to report. Give them relative to a physical zero, such as a temperature rise. An error of 5 degrees looks small next to 300 kelvin.                                                 |
| `completion` | `exit_code`, and for time stepping `end_time` and `reached_time`.                                                                                                                                        |
| `inputs`     | What you asked for, and what the solver's own output says it used.                                                                                                                                       |
| `solves`     | The final residual of every step, or of the last iteration for a steady solver, and the tolerance it had to reach.                                                                                       |
| `steady`     | For a steady answer: the history of each monitored quantity, at least ten values. The last fifth must be flat.                                                                                           |
| `balances`   | `in`, `generated`, `out` and `stored` of a conserved quantity, over the whole domain and the whole run. Leave out terms that are zero.                                                                   |
| `refinement` | A study for `mesh` and, for a transient answer, for `time step`. `size` is the cell size or step, `order` the formal order of the scheme (2 if left out). The reported result must be one of the levels. |
| `bounds`     | Extreme values of a field and the range that is physically possible.                                                                                                                                     |
| `reference`  | A value from outside the solver with its source. Give `scale` when the value is zero or close to it.                                                                                                     |
| `waived`     | A gate that cannot apply and the reason, such as `{ "solves": "explicit scheme, nothing is solved" }`. Completion cannot be waived.                                                                      |

## The Numerical Error

The checker takes the three finest levels, finds the observed order, extrapolates to size zero and multiplies the distance from your result by 1.25, as the grid convergence index does. An observed order above the formal one is not used, because it would make the estimate too kind.

With `--log`, words such as `nan`, `fatal error` or `floating point exception` in the solver's output count as an issue. Lines about failed convergence or cut time steps are a warning, because many solvers recover from them.

## Issues and Warnings

| Code                        | Kind    | What to do                                                                                                   |
| --------------------------- | ------- | ------------------------------------------------------------------------------------------------------------ |
| `gate-missing`              | issue   | Do the check. Waive it only when it cannot apply.                                                            |
| `run-did-not-finish`        | issue   | Look for a step, wall time or iteration limit. Restart from the last state or run again.                     |
| `not-finite`                | issue   | Find the first step with a value that is not a number.                                                       |
| `log-shows-failure`         | issue   | Read the lines. The solver reported a failure even if it ended normally.                                     |
| `input-not-used`            | issue   | A default, a unit or a misspelt name replaced your value. Fix the input file.                                |
| `input-not-echoed`          | issue   | Make the solver print the value, or read it back from its output.                                            |
| `solve-not-converged`       | issue   | Raise the iteration limit, cut the step or change the preconditioner. Do not raise the tolerance.            |
| `still-changing`            | issue   | Run longer.                                                                                                  |
| `balance-not-closed`        | issue   | Look at interfaces, sources moved between meshes, boundary fluxes, then the solver tolerance.                |
| `too-few-levels`            | issue   | Add a mesh or a time step.                                                                                   |
| `refinement-of-another-run` | issue   | Repeat the study with the settings of the run you report.                                                    |
| `not-converging`            | issue   | The mesh does not follow the geometry or the layers, the levels are too coarse, or the quantity is singular. |
| `not-refined-enough`        | issue   | Report the finer level, or refine further.                                                                   |
| `out-of-bounds`             | issue   | Look for overshoots, wrong signs and units.                                                                  |
| `misses-reference`          | issue   | Check boundary conditions, units and geometry before you doubt the reference.                                |
| `loose-tolerance`           | warning | A tolerance above 5% needs a reason.                                                                         |
| `log-complains`             | warning | Check that the solver recovered in each of these places.                                                     |
