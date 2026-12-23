# Verification Scripts

This example runs the scripts of two verification skills, as an agent runs them after installing a profile.

- `add-manufactured-solution-test`: derives the source term and boundary data of a chosen solution and measures the order of convergence. A second-order transport solver passes. Five planted bugs lower the order, and a sixth stays hidden until the chosen problem itself is checked.
- `design-path-dependent-splits`: finds leakage between training and test trajectories. An honest split by specimen and one in time pass, and five planted mistakes are caught. One test measures false alarms and misses on 12 generated data sets.

Every planted mistake has a mutation case under `evals/cases`.

`manufacture.py` and its reference case need SymPy, everything else only the standard library. The tests need `pytest`.

```bash
python -m pip install pytest sympy
python -m pytest
```
