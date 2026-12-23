# Verification Scripts

This example runs the scripts of six verification skills, as an agent runs them after installing a profile.

- `add-manufactured-solution-test`: derives the source term and boundary data of a chosen solution and measures the order of convergence. A second-order transport solver passes. Five planted bugs lower the order, and a sixth stays hidden until the chosen problem itself is checked.
- `design-path-dependent-splits`: finds leakage between training and test trajectories. An honest split by specimen and one in time pass, and five planted mistakes are caught. One test measures false alarms and misses on 12 generated data sets.
- `verify-solver-run`: decides whether a finished run is a result. A correct run of a heated wall passes eight gates. Seven planted mistakes also end with exit code 0, and each fails a gate.
- `keep-claim-ledger`: recomputes the numbers of a report from its run records. An honest report on 21 small runs passes in Markdown and LaTeX, and eight planted mistakes are caught.
- `diagnose-training-collapse`: names the cause of a failed PINN training. Seven small networks fail for known reasons, and each is diagnosed from its measurements alone. The logging code for PyTorch and JAX is tested when they are installed.
- `audit-test-suite`: puts one mistake at a time into a correct solver and runs its tests. Six test suites pass on the correct code, and they notice between 2 and 75 of 77 wrong versions. The tests of two other examples in this folder are audited as well.

Every planted mistake has a mutation case under `evals/cases`.

`manufacture.py` and its reference case need SymPy, everything else only the standard library. The tests need `pytest`.

```bash
python -m pip install pytest sympy
python -m pytest
```
