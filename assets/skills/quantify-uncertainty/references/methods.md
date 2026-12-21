# Uncertainty Methods

## Split Conformal Intervals

Hold out a calibration set the model never saw in training or model selection. With absolute residuals `r_i = |y_i - f(x_i)|` on `n` calibration points, take the `ceil((n + 1)(1 - alpha))`-th smallest residual as `q`. Then `f(x) +/- q` covers a new target with probability at least `1 - alpha`, provided the calibration and the new data are exchangeable. The rule needs no model of the noise, and works for any surrogate. When `n` is too small for the requested `alpha` (for `alpha = 0.1`, fewer than 9 points), the interval is infinite.

## Normalised Conformal Intervals

Divide each residual by a spread `s(x)`, such as the standard deviation of an ensemble, and calibrate the factor the same way. Bands then widen where the model is unsure. The guarantee is still marginal, and a poor spread estimate can make the bands worse in some regions, as the reference case shows.

## Ensembles

The spread of an ensemble of bootstrap or differently seeded models measures disagreement between models, mostly epistemic uncertainty. It does not include the noise in the data, so reading `mean +/- 1.645 std` as a 90% interval under-covers badly (45% in the reference case). Use the spread as the scale of a normalised conformal interval instead.

## What the Guarantee Does Not Cover

- **Conditional coverage.** 90% overall can hide 86% in the noisiest half and 97% in the quietest. Report coverage per regime: load level, geometry, material, time window.
- **Extrapolation.** Outside the training range the data are no longer exchangeable with the calibration set. In the reference case, coverage outside the range falls to 2.5%. Flag such inputs and do not report an interval for them.
- **Time series and rollouts.** Errors in one trajectory are correlated, and they grow along a rollout. Calibrate on whole held-out trajectories and report coverage per step or horizon.
- **Leakage.** Calibration points must not come from trajectories, meshes or parameter sets used in training. Use `design-path-dependent-splits` for history-dependent data.

## Out-of-Distribution Flags

An input is flagged when it leaves the box of the training inputs, or when its nearest training input is farther away than any training input is from its own nearest neighbour, times a margin (1.5 by default). Distances use the range of each input. The flag is cheap and conservative; it does not replace a physics audit on the flagged inputs.

## Reporting

Report the method, `alpha`, the calibration size, the marginal coverage on a separate test set, the coverage per regime, the share of inputs flagged as outside the training data, and the inputs where no interval is given.
