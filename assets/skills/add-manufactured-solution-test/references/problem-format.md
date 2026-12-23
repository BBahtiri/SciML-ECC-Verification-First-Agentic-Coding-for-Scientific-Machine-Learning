# Problem File

`references/example-transport.json` describes `u_t - (k u_x)_x + a u_x + c u = f` with a given value on the left and a given flux on the right.

| Field          | Meaning                                                                                                                                                          |
| -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `domain`       | Range of every coordinate. Time must be called `t`. At most four coordinates in all.                                                                             |
| `parameters`   | Named numbers. They become keyword arguments of the generated functions.                                                                                         |
| `coefficients` | Named expressions in the coordinates and parameters, such as a conductivity.                                                                                     |
| `fields`       | The exact solution you chose, one expression per field. A later field may use an earlier one.                                                                    |
| `equations`    | For each equation the list of its terms. Their sum is the source. Write each term exactly as the equation has it, sign included.                                 |
| `boundaries`   | For each boundary the fixed coordinates in `at` and the `operator` whose value is prescribed: `u`, a flux `-k*diff(u, x)`, or a Robin form `h*u + k*diff(u, x)`. |

Expressions may use the names above, numbers, `pi`, `+ - * / **`, `sin`, `cos`, `tan`, `exp`, `log`, `sqrt`, `tanh`, `sinh`, `cosh` and `diff(f, x)` or `diff(f, x, 2)`. Anything else is refused. Terms may be nonlinear, as in `u*diff(u, x)`, and may couple several fields.

## Generated Module

For a field `u`, an equation `transport`, a coefficient `k` and a boundary `right_flux`, the module holds `exact_u`, its first derivatives `exact_u_x` and `exact_u_t`, `coefficient_k`, `source_transport` and `boundary_right_flux`. All take the coordinates in the order of `domain`.

The boundary data have the sign of the operator you wrote. Check it against your code's convention for the outward normal.

## Issues and Warnings

| Code                  | Kind    | What to do                                                                                                                        |
| --------------------- | ------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `term-not-exercised`  | issue   | Choose a field, coefficient or parameter that makes the term at least 0.1% of the largest one. Otherwise a bug in it cannot show. |
| `terms-proportional`  | warning | Two terms are multiples of each other, so two errors can cancel. Add a second mode to the field or vary the coefficient.          |
| `symmetric-solution`  | warning | Use different wavenumbers per axis, or swapped axes go unnoticed.                                                                 |
| `zero-boundary-data`  | warning | Shift the field, or code that ignores the boundary data passes.                                                                   |
| `polynomial-solution` | warning | A scheme of that order is exact, so no order can be measured. Useful as a patch test only.                                        |

## Errors File

```json
{
  "expected_order": { "u_l2": 2, "u_max": 2 },
  "levels": [
    { "h": 0.1, "errors": { "u_l2": 0.0062, "u_max": 0.0089 } },
    { "h": 0.05, "errors": { "u_l2": 0.0015, "u_max": 0.0022 } },
    { "h": 0.025, "errors": { "u_l2": 0.00038, "u_max": 0.00055 } }
  ]
}
```

`h` is what you refined: mesh size, time step, or both together. When a scheme has order `p` in space and `q` in time, refine with `dt` proportional to `h^(p/q)` and expect order `p` in `h`.

| Code                  | Kind    | Usual cause                                                                                                        |
| --------------------- | ------- | ------------------------------------------------------------------------------------------------------------------ |
| `order-too-low`       | issue   | Order one less: a first-order stencil at a boundary, in advection or in time. Order zero: a wrong or missing term. |
| `too-few-levels`      | issue   | Two levels cannot show whether the order has settled.                                                              |
| `no-order-measurable` | issue   | The scheme reproduces the field exactly, or an error is infinite.                                                  |
| `order-too-high`      | warning | The levels are too coarse, or the leading error term vanishes for this field.                                      |
| `at-round-off`        | warning | Use coarser levels.                                                                                                |
