# Checks

Each probe names one check and its arguments. Expressions may use the spec parameters, `x`, `y`, `z`, `t`, `pi`, `e` and `sin`, `cos`, `tan`, `exp`, `log`, `sqrt`, `abs`, `tanh`, `min`, `max`. Quantities on one-dimensional fields may also use `<field>_x` and `<field>_xx` (second-order finite differences of the prediction; set `step` and `stencil`). Points are a list of coordinate lists, `{"linspace": [start, stop, count]}` or `{"geomspace": [start, stop, count]}`.

Coupled quantities name several fields with `fields: ["u", "p"]` instead of `field`, and may mix them, as in `Kv*u_x - alpha*p`. When the model takes the time as the parameter `t`, `<field>_t` and `<field>_xt` are differences in `t` with step `time_step` (default `1e-3*t`) and `time_stencil` (`central`, `backward` or `forward`).

A probe may hold some parameters fixed with `"fix": {"t": "20*H**2/cv"}`: the values (numbers or expressions in the nominal parameters) replace the sampled ones and are never searched. Use it for limits (a very short or very long time, a coupling coefficient at zero, a reversed load).

A model output with NaN or infinity fails the contract with an infinite violation; it is never skipped.

Every check returns an absolute violation and a scale. With `"relative": true` in the contract tolerance, the violation is divided by the scale. Every check accepts `scale`, an expression that replaces the automatic scale. Use it whenever the automatic scale can be zero, such as for a zero prescribed value.

| Check                    | Kinds                                     | Arguments                                                                                                                             | Violation                                                          | Automatic scale                  |
| ------------------------ | ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | -------------------------------- |
| `boundary-value`         | boundary-condition                        | `field`, `points`, `value` (default 0), `quantity` (default the field), `step`, `stencil`                                             | max of the quantity minus the prescribed value                     | max prescribed value             |
| `residual-1d`            | governing-equation                        | `field`, `operator`, `source`, `points`, `step`, `stencil`                                                                            | max of operator minus source                                       | max source                       |
| `flux-balance-1d`        | conservation, governing-equation          | `field`, `flux`, `source`, `intervals` (with optional `flux_from`, `flux_to`), `step`, `stencil: inside`                              | max of flux(b) - flux(a) + integral of source                      | largest term                     |
| `superposition`          | superposition                             | `field`, `loads`, `points`, `factor` (number or list, default 2), `additivity` (default true)                                         | max of the additivity and homogeneity gaps                         | max response                     |
| `zero-input`             | zero-input                                | `field`, `loads`, `points`; transient: `times`, `histories`                                                                           | max response with the loads at zero                                | max nominal response (steady)    |
| `mirror-symmetry`        | symmetry                                  | `field`, `points`, `map` (one expression per coordinate), `parameters`, `sign`                                                        | max of u(points) - sign u(mapped points)                           | max response                     |
| `frame-invariance`       | frame-invariance                          | `path`, `rotations` (list of `[axis, degrees]`)                                                                                       | max of sigma(R eps R^T) - R sigma(eps) R^T                         | max stress                       |
| `causality`              | causality                                 | field: `field`, `points`, `times`, `history`, `perturb`, `split`; material: `model: material`, `path`                                 | max change before the split time when the input changes after it   | max response                     |
| `cyclic-dissipation`     | thermodynamic-admissibility               | `amplitudes`, `path` (`direction`, `steps`, `cycles`)                                                                                 | negative net work over closed cycles, or negative step dissipation | gross work per cycle             |
| `bounds`                 | physical-bound                            | field: `field`, `points`, optional `times` and `history`; material: `model: material`, `output`, `path`; `lower`, `upper`, `monotone` | largest excursion beyond a bound or against the monotone direction | `upper - lower`                  |
| `unit-scaling`           | unit-consistency                          | `field`, `points`, `scales`, `dimensions` (every parameter), `coordinates`, `output`                                                  | max of u(converted inputs) - factor u                              | max converted response           |
| `uncoupled-limit`        | coupling-consistency                      | `field`, `points`, `set` (coupling off), `driver`, `values`, optional `expect`                                                        | change of the field with the driver, or distance from `expect`     | max coupled response             |
| `limit-value`            | coupling-consistency, physical-bound      | as `boundary-value`, usually with `fix`                                                                                               | max of the quantity minus the known limit value                    | max limit value                  |
| `interface-continuity`   | coupling-consistency, boundary-condition  | `fields`, `at` (interface points), `left`, `right` (or `quantity`), `step`, `gap`                                                     | max jump of the quantity across the interface, one-sided stencils  | max of both sides                |
| `energy-balance`         | conservation, thermodynamic-admissibility | `fields`, `domain`, `cells`, `times`, `stored`, `dissipation` (rate), `power` (`points`, `quantity`, `stencil`), `step`, `time_step`  | max of work minus change of stored energy minus dissipation        | largest of the three terms       |
| `resolution-convergence` | resolution-convergence                    | `field`, `points`, `resolutions` (three or more)                                                                                      | largest ratio of successive differences; use `relative: false`     | none: the tolerance is the ratio |
| `adapter-residual`       | governing-equation, conservation          | `points`                                                                                                                              | max of the adapter's own residual                                  | the `scale` the adapter returns  |

## Strain Paths

Material checks build their strain histories from `path`:

- `rotating` (default): a non-coaxial path whose principal directions turn, for frame invariance and causality;
- `cycle`: closed sinusoidal cycles along `direction`, for dissipation;
- `ramp`: monotonic loading along `direction`;
- `load-unload`: up, partly down, then beyond the first peak, for irreversibility.

`direction` is `uniaxial`, `shear` or `mixed`; `amplitude`, `duration` and `steps` set the size and the time grid.

## Search

After the nominal parameters, the audit spends half of `--budget` on uniform samples over the parameter ranges of the spec and half on a coordinate search around the worst point. Set `"search": false` in a probe to skip it, or `"vary": [...]` to search only some parameters. The report gives the worst parameters found, so a failure can be reproduced.

## Limits

- Derivatives are built in for one-dimensional fields only. For two and three dimensions, use `adapter-residual` with the person's own operator.
- Pointwise derivative checks (`residual-1d`, `boundary-value` with a flux quantity) measure whatever the model returns between grid points. On a solver that returns a piecewise-linear interpolant they measure the interpolant, not the solver: check the solver against an exact or manufactured solution and with `resolution-convergence`, and pass its discrete residual through `adapter-residual`.
- `energy-balance` needs time steps fine enough for the trapezoidal rule; put kinks of a load path between time points, not on them.
- Fields are scalar: pass vector and tensor components as separate fields.
- A pass means no violation was found at the points, paths and samples tried. It is evidence, not proof over the whole input space.
