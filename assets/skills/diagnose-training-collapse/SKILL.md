---
name: diagnose-training-collapse
description: Find out why a PINN or other physics-informed training fails before changing anything. Measures the equation, fresh collocation points, gradient norms per loss term, residual in time and residual per frequency, names the first cause and the one change that removes it. Use when the loss plateaus, a boundary or initial condition is missed, the solution collapses to zero or a constant, fine detail is missing, the loss is NaN or oscillates, or the loss is low and the solution wrong.
---

# Diagnose Training Collapse

Most changes do nothing for most failures. In the reference case seven networks fail for seven known reasons. Four times as many collocation points rescue one of them, and four times as many steps rescue three. The change that fits the cause rescues all seven. So measure first, and change one thing.

## Required Inputs

The failing configuration with a fixed seed, the residual and condition functions, the sampler, and a field that solves the equation, exact or manufactured.

## Procedure

1. Reproduce the failure with a fixed seed in the smallest run that still shows it.
2. Check the basics that no residual shows: units and scaling of coordinates and fields, points inside the domain, one dtype and device, no detached tensors.
3. Put the known field into the residual code. If a residual remains, the equation is wrong, and no training can help. Correct it, throw away the earlier runs and stop here.
4. Log what `references/measurements.md` lists, from step 0 on. It has the code for PyTorch and JAX. The gradient norms have to come from early in the training. Later the terms may balance each other, however wrong the solution is: in the reference case a boundary value is missed by 389% of the solution's range while the two gradient norms differ by a factor of 2.
5. Run `python scripts/triage.py MEASUREMENTS.json`. It lists what it finds in the order in which causes have to be removed.
6. Make the one change under `next`, with the same seed and everything else unchanged. Write down the expected signal before you start the run.
7. If the signal appears, measure again: a second cause can hide behind the first. If it does not, undo the change and go to the next finding.
8. Compare the final solution with something other than the loss: `audit-residual-claim`.

## Causes and Changes

| Finding                    | What it looks like                                                            | First change                                                              |
| -------------------------- | ----------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `equation-wrong`           | A field that solves the equation leaves a residual                            | Correct the code: `add-manufactured-solution-test`                        |
| `not-finite`               | A logged value is NaN or infinite                                             | Find the first step and term, then halve the learning rate                |
| `too-few-points`           | The residual between the training points is far larger than on them           | New random points every few steps, or several times as many               |
| `high-frequencies-missing` | The slow part of the residual is gone, the fast part untouched                | Fourier features or larger input weights; then a wider network            |
| `condition-starved`        | A condition is missed, and early on its gradient was over ten times too small | Build the condition into the network, or weight it by the ratio at step 0 |
| `early-times-unsolved`     | Over half of the squared residual lies in the first tenth of the time         | March through time in windows, or weight early times first                |
| `still-learning`           | The loss was still falling at the end                                         | Train longer                                                              |
| `unexplained`              | The residual or a condition is far off, and none of the above shows           | A wider network, then a quasi-Newton optimizer                            |

The thresholds are in `scripts/triage.py`, and `references/measurements.md` says how they were tested and where they fail.

## Other Networks

For a neural operator or a surrogate trained on data, steps 1, 2 and 6 to 8 apply unchanged. Check gradients with `audit-autodiff-gradients`, several fields with `diagnose-coupled-loss-scaling`, and long rollouts with `audit-rollout-stability`.

## Required Evidence

The measurement file before and after each change, the finding, the change, the expected and the observed signal, and an error that is independent of the loss. List causes you could not exclude.

## Do Not

- Do not start a sweep, a longer run or adaptive weights before step 3 has passed.
- Do not change two things at once, or change the seed together with the setup.
- Do not take an empty list of findings for a correct solution. A small residual can go with a large error.
