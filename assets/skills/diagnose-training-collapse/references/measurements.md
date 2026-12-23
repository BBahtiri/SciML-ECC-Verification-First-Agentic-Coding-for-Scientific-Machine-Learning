# Measurements

`python scripts/reference_case.py --example boundary-loss-outweighed` prints a complete file. In short:

```jsonc
{
  "equation_check": { "residual": 0.0001, "largest_term": 355 },
  "history": {
    "step": [0, 100, 200, 400, 800, 1400, 2000],
    "terms": {
      "equation": {
        "loss": [63400, 60200, 36200, 998, 448, 200, 139],
        "gradient_norm": [583, 1100, 5770, 593, 188, 166, 139],
      },
      "left": {
        "loss": [2.53, 34, 237, 244, 122, 72, 47],
        "gradient_norm": [6.35, 30, 120, 97, 97, 86, 68],
      },
    },
  },
  "conditions": { "left": { "mismatch": 9.7, "scale": 2.5 } },
  "residual": {
    "largest_term": 251,
    "training_points": 11.8,
    "fresh_points": 13.1,
    "lines": [
      {
        "axis": "x",
        "start": ["32 or more values"],
        "end": ["at the same points"],
      },
    ],
    "in_time": ["10 or more values, only for a problem in time"],
  },
}
```

| Field             | Meaning                                                                                                                                                                                                                                          |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `equation_check`  | Put a field that solves the equation into your residual code: an exact or a manufactured solution, never the network. `residual` is the largest value that remains, `largest_term` the size of the largest single term of the equation.          |
| `history`         | At step 0 and at 20 or so even intervals: every loss term as it enters the total, with its weight, and the norm of the gradient of that term alone with respect to the network's parameters. One term is called `equation`.                      |
| `conditions`      | For every boundary, initial or interface condition that is in the loss: the root mean square mismatch without its weight, and the range of the solution. Leave out conditions that are built into the network.                                   |
| `largest_term`    | Root mean square of the largest single term of the equation, for the trained network. It is what a residual is measured against.                                                                                                                 |
| `training_points` | Root mean square residual on the points of the last training step.                                                                                                                                                                               |
| `fresh_points`    | The same on evenly spaced points that were never used for training, several times as many.                                                                                                                                                       |
| `lines`           | The residual at evenly spaced points on a line through the domain, one line per axis, at step 0 and at the end. `axis` is `time` for the time axis. Take at least four points per wave of the finest feature you expect, 128 if you do not know. |
| `in_time`         | Root mean square residual at the end in ten or more equal slices of time, over all of space.                                                                                                                                                     |

If the network marches through time windows, log the history of the last window and the residual over all of them.

## Logging in PyTorch

```python
import torch


def gradient_norms(terms, model):
    """terms: name -> loss as it enters the total. Call it before the total's backward pass."""
    parameters = [p for p in model.parameters() if p.requires_grad]
    norms = {}
    for name, loss in terms.items():
        gradients = torch.autograd.grad(loss, parameters, retain_graph=True, allow_unused=True)
        norms[name] = sum(float((g**2).sum()) for g in gradients if g is not None) ** 0.5
    return norms


def along_line(residual, first, last, count=128):
    """residual: points of shape (count, dimensions) -> values. first and last: ends of the line."""
    share = (torch.arange(count) + 0.5)[:, None] / count
    points = (first + share * (last - first)).requires_grad_(True)
    return residual(points).detach().flatten().tolist()
```

## Logging in JAX

```python
import jax
import jax.numpy as jnp


def gradient_norms(terms, params):
    """terms: name -> function of the parameters that returns the loss as it enters the total."""
    gradients = {name: jax.tree.leaves(jax.grad(loss)(params)) for name, loss in terms.items()}
    return {name: float(jnp.sqrt(sum(jnp.sum(g**2) for g in leaves))) for name, leaves in gradients.items()}


def along_line(residual, first, last, count=128):
    """residual: points of shape (count, dimensions) -> values. first and last: ends of the line."""
    share = (jnp.arange(count) + 0.5)[:, None] / count
    return residual(first + share * (last - first)).ravel().tolist()
```

## Issues and Warnings

| Code                       | Kind    | When                                                                                                                                                                       | What to do                                                                                                                     |
| -------------------------- | ------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `equation-wrong`           | issue   | The known field leaves more than 0.1% of the largest term                                                                                                                  | Correct the residual or its derivatives, and discard every earlier run.                                                        |
| `not-finite`               | issue   | A value in the file is NaN or infinite                                                                                                                                     | Find the first step and term. Look at divisions, roots and logarithms, then halve the learning rate.                           |
| `too-few-points`           | issue   | The residual is over 3 times larger on fresh points than on training points                                                                                                | Draw new random points every few steps, or use several times as many.                                                          |
| `high-frequencies-missing` | issue   | Over 80% of the residual is left in a frequency band, and under 20% in a slower one                                                                                        | Add Fourier features or widen the input weights. If they reach the highest frequency already, double the width of the network. |
| `condition-starved`        | issue   | The condition missed most is off by over 2% of the solution's range, and its gradient was over 10 times smaller than the equation's at step 0 and again in the first third | Build the condition into the network. If that is impossible, multiply its weight by the ratio at step 0.                       |
| `early-times-unsolved`     | issue   | Over half of the squared residual lies in the first tenth of the time                                                                                                      | March through time in windows that each start from the end of the last, or weight early times first.                           |
| `still-learning`           | issue   | The median loss fell by over 5% from the fourth to the last fifth of the steps                                                                                             | Train longer.                                                                                                                  |
| `unexplained`              | issue   | The residual or a condition is off, and nothing else was found                                                                                                             | Double the width of the network. If that does not help, undo it and try a quasi-Newton optimizer such as L-BFGS after Adam.    |
| `not-measured`             | warning | `equation_check` or `in_time` is missing                                                                                                                                   | Measure it. A wrong equation looks like any other failure.                                                                     |
| `start-not-logged`         | warning | A condition is missed and the first gradient norms come from later than 1% of the steps                                                                                    | Log step 0. Without it a starved condition cannot be told.                                                                     |

Findings on the residual count only when it is over 10% of the largest term, or 5% for a loss that still falls. Several findings can come from one cause, so make the first change and measure again.

## How It Was Tested

`python scripts/reference_case.py --table 8` trains the seven failing networks of the reference case with eight random starts that were not used to set the thresholds. It takes about 90 seconds. Relative errors are medians.

| Failure                    | Named first | Error | After the proposed change | With 4 times the points | With 4 times the steps |
| -------------------------- | ----------- | ----- | ------------------------- | ----------------------- | ---------------------- |
| Wrong sign in the equation | 8 of 8      | 0.76  | 0.001                     | 0.76                    | 0.76                   |
| Too few points             | 8 of 8      | 0.17  | 0.009                     | 0.009                   | 0.17                   |
| Boundary loss outweighed   | 8 of 8      | 3.3   | 0.011                     | 2.6                     | 0.061                  |
| Unstable steady state      | 8 of 8      | 0.99  | 0.003                     | 0.99                    | 0.99                   |
| High frequencies missing   | 8 of 8      | 0.29  | 0.014                     | 0.28                    | 0.009                  |
| Stopped early              | 8 of 8      | 0.19  | 0.003                     | 0.19                    | 0.003                  |
| Network too small          | 8 of 8      | 0.28  | 0.014                     | 0.28                    | 0.29                   |

For the last row, both `unexplained` and `high-frequencies-missing` count as found, because the measurements cannot tell a network that is too small from one that lacks high frequencies.

The script was then tried on two-dimensional problems in PyTorch, with four layers of 50 neurons, Adam and 6000 steps. A first round showed that the rule for starved conditions was too simple, and it was corrected. The table is a second round with three new random starts. These runs are not shipped.

| Problem                                          | Finding, 3 of 3            | Error        | Change                                       | Error after it                        |
| ------------------------------------------------ | -------------------------- | ------------ | -------------------------------------------- | ------------------------------------- |
| Poisson equation, boundary weight 1              | `condition-starved`        | 0.21 to 0.24 | Boundary weight 200                          | 0.007 to 0.009                        |
| Convection with speed 30                         | `still-learning`           | 0.62 to 0.74 | 24000 steps                                  | 0.011 to 0.024                        |
| Reaction with rate 6                             | `early-times-unsolved`     | 0.99 to 1.00 | Time interval that grows during the training | 0.13 to 0.15                          |
| Waves 1 and 4, Fourier features, 36 fixed points | `too-few-points`           | 0.94 to 1.00 | 576 new random points at every step          | 0.006 to 0.008                        |
| Waves 1 and 20                                   | `high-frequencies-missing` | 0.20 to 0.29 | Fourier features                             | 0.25 to 0.34, now `condition-starved` |
| The same with Fourier features                   | `condition-starved`        | 0.25 to 0.34 | Weight 100 on both conditions                | 0.07 to 0.10                          |

Six runs on two easy problems had no finding and errors of 0.5% or less. The rule for bands and the order of the findings were corrected on the problem with waves 1 and 20, so that row is no independent test.

What the script cannot do:

- After the change, the reaction problem has no finding left and an error of 13 to 15%. The solution grows exponentially at first, and so does a small early error. Compare with an independent solution.
- Early gradient norms mislead when they are read alone. In the convection problem the gradient of the condition that is missed most is 5 to 63 times too small at step 0, catches up within a few hundred steps, and more weight does not help. That is why the ratio has to be large twice.
- All tests are on smooth solutions of one unknown with tanh networks. For shocks, several fields or other architectures, treat the thresholds as a first guess.

## Sources

- Gradients of the loss terms out of balance: [Wang, Teng and Perdikaris 2020](https://arxiv.org/abs/2001.04536). They balance the gradients during the training; a check at the end can miss the imbalance.
- Early times first: [Wang, Sankaran and Perdikaris 2022](https://arxiv.org/abs/2203.07404). Unstable steady states as traps: [Rohrhofer and others 2022](https://arxiv.org/abs/2203.13648).
- High frequencies and Fourier features: [Wang, Wang and Perdikaris 2020](https://arxiv.org/abs/2012.10047).
- Convection and reaction as failing test problems: [Krishnapriyan and others 2021](https://arxiv.org/abs/2109.01050).
