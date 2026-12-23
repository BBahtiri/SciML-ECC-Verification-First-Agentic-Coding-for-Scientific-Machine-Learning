# Claim Audits

This example runs the scripts that ship with the `claim-audit` profile, as an agent runs them after installing it.

- `audit-speedup-claim`: a surrogate that looks 827 times faster than a fine explicit Euler run, counted in arithmetic operations, is 2.2 times faster than Crank-Nicolson at the same error. Five planted mistakes are caught.
- `audit-residual-claim`: the model with the lowest residual has twelve times the error of the best one. Four planted mistakes are caught.
- `audit-rollout-stability`: a stepper with a tiny one-step error blows up after 176 steps. Six planted mistakes are caught.
- `audit-scheme-dependence`: a model that agrees with its training solver to eight digits is 23% off the exact solution. Five planted mistakes are caught.
- `audit-fine-tuning`: a pretrained network beats a small model on average, 0.46% against 2.8%, and loses on the cases with walls, 7.4% against 1.7%. Seven planted mistakes are caught.

Every planted mistake has a mutation case under `evals/cases`. The tests also run each checker on small claim files and on the examples in the format documents.

The scripts use the standard library only; the tests need `pytest`.

```bash
python -m pip install pytest
python -m pytest
```
