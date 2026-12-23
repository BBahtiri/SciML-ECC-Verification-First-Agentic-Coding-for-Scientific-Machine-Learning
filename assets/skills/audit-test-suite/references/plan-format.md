# Plan Format

The plan is a JSON file for `scripts/check_tests.py`. Paths in it are relative to `root`, and commands run there. The files to change must lie in this folder, and must not be links that lead out of it.

```json
{
  "root": ".",
  "targets": [{ "file": "src/solver.py", "functions": ["flux", "step"] }],
  "tests": ["python", "-m", "pytest", "-q", "-x", "tests/test_solver.py"],
  "probe": ["python", "tests/probe.py"],
  "matters": 0.01,
  "own": [
    {
      "name": "viscosity in the wrong unit",
      "file": "src/solver.py",
      "replace": "nu = config.viscosity",
      "with": "nu = config.viscosity / 1000"
    }
  ],
  "accepted": [
    {
      "id": "src/solver.py:step:term:t + dt -> t",
      "reason": "First order in time either way. The effect is 0.6%, a tenth of the discretisation error."
    }
  ]
}
```

| Field       | Meaning                                                                                                                                                                                          |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `root`      | Folder of the project, relative to the plan. Default: the folder of the plan. The whole folder is copied for each parallel run.                                                                  |
| `targets`   | Python files in which the script makes its own changes. `functions` limits them to functions, classes or methods, such as `Solver.advance`.                                                      |
| `tests`     | Command that runs the tests, as a list. It must end with exit code 0 when they pass. `python` stands for the Python that runs the script.                                                        |
| `probe`     | Command that runs the code and prints its results in the last line: a JSON object with a number or a list of numbers for each name.                                                              |
| `matters`   | Relative change of the results from which an unnoticed change counts as an issue. Default 0.01. Take the accuracy that you claim.                                                                |
| `own`       | Changes of your own, in any language. The text in `replace` must occur exactly once in the file.                                                                                                 |
| `accepted`  | Changes that no test has to notice, with the reason. The `id` is printed in the report.                                                                                                          |
| `timeout`   | Seconds for one run. By default the first runs may take 600 seconds and each later one 10 seconds plus five times a normal test run. Tests that do not end in this time have noticed the change. |
| `leave_out` | Name patterns that are not copied, such as `*.h5` or `results`. `.git`, virtual environments and caches are always left out.                                                                     |

`--jobs N` sets how many runs happen at the same time (default 4), `--sample N` tries only N of the automatic changes, chosen at random but always the same ones, and `--list` prints the changes without running anything.

A probe can be as short as this:

```python
import json

from solver import solve

print(json.dumps({"right": list(solve(cells=20, velocity=0.7)), "left": list(solve(cells=20, velocity=-0.7))}))
```

Do not import the probe's numbers into the tests, and do not import test code into the probe. The probe only measures how much a change matters.

## How the Results Are Compared

For each name, the change is the root of the summed squared differences, divided by the same measure for how much the original values vary around their mean. A constant offset such as 293 K therefore does not make a change look small. Single numbers and constant fields are divided by their size. The largest value over all names counts. A field with another number of values counts as changed.

## Changes in Python Code

| Kind         | Example                                               | Mistake it stands for                                                                   |
| ------------ | ----------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `sign`       | `a - b` becomes `a + b`, `-a` becomes `a`             | A term with the wrong sign, such as diffusion that sharpens                             |
| `term`       | `a + b` becomes `a`, then `b`                         | A missing source, a missing part of a flux                                              |
| `factor`     | `nu * a` becomes `a`, then `nu`; `a / dx` becomes `a` | A missing coefficient, a missing division by the cell size                              |
| `power`      | `dx**2` becomes `dx**1`                               | A wrong power                                                                           |
| `neighbour`  | `u[i + 1]` becomes `u[i]`, `u[-1]` becomes `u[-2]`    | A stencil that reads the wrong neighbour. The shift of `roll` is reversed               |
| `steps`      | `range(n)` becomes `range(n - 1)`                     | One step or cell too few                                                                |
| `boundary`   | `u[0] = left` is removed, or becomes `u[0] = u[1]`    | A boundary condition that is missing or of the wrong type. Swaps `dirichlet`, `neumann` |
| `time-level` | `u` becomes `u_new` or `u_old`, where both exist      | The state of the wrong time level                                                       |
| `function`   | `sin` becomes `cos`, `min` becomes `max`              | A wrong function. `mean` and `sum` are swapped too                                      |
| `branch`     | `c > 0` becomes `c < 0`                               | Downwind for upwind, tension for compression                                            |
| `transpose`  | `B.T` becomes `B`                                     | A missing transpose                                                                     |
| `gradient`   | `x.detach()` or `stop_gradient(x)` becomes `x`        | A gradient that flows where it was stopped                                              |
| `constant`   | `0.5` becomes `0.55`                                  | A constant that is off by 10%                                                           |

Assertions, error messages, printed text and the block under `if __name__ == "__main__"` are left alone. Conditions of `while` loops too, because another condition may run forever. NumPy, PyTorch and JAX code works without extra settings.

## Issues and Warnings

| Code                          | Kind    | When                                                                          | What to do                                                                                                                                               |
| ----------------------------- | ------- | ----------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `silent-error`                | issue   | A change alters the results by `matters` or more and all tests pass           | Add a test, or tighten a tolerance. `by_function` shows where most is missing.                                                                           |
| `tests-do-not-use-the-file`   | issue   | The tests pass although the file was replaced by nonsense                     | They import an installed copy, use a program that was not compiled again, or never call this file. Without this check every change would look unnoticed. |
| `probe-does-not-use-the-file` | issue   | The probe still works although the file was replaced by nonsense              | Call the code of this file in the probe.                                                                                                                 |
| `own-change-not-applied`      | issue   | The text in `replace` does not occur exactly once, or `with` is the same text | Copy the text from the file again, with more of its surroundings.                                                                                        |
| `tests-fail-unchanged`        | issue   | The tests fail, or need too long, on the unchanged code                       | Repair them. The message has the last line that they print. A file may be missing in the copy because of `leave_out`.                                    |
| `tests-are-flaky`             | issue   | Two runs of the tests on the unchanged code end differently                   | Fix the random seed, or a tolerance that is too close to the error.                                                                                      |
| `probe-not-repeatable`        | issue   | Two runs of the probe on the unchanged code differ                            | Fix the random seed, and use one thread if the sum depends on the order.                                                                                 |
| `no-probe`                    | warning | The plan has no probe                                                         | Every unnoticed change then counts as an issue, also harmless ones. Write a probe.                                                                       |
| `small-change-unnoticed`      | warning | A change alters the results by less than `matters`                            | Fine if you do not claim this accuracy.                                                                                                                  |
| `no-effect-on-the-probe`      | warning | A change alters neither the tests nor the probe                               | The line may be unused, the probe may miss it, or the change may be mathematically the same. Look at each one.                                           |
| `accepted-but-not-needed`     | warning | An accepted change is noticed, or does not exist any more                     | Remove the entry.                                                                                                                                        |

A change after which the probe crashes or prints a value that is not finite is counted as `crashed`. Everybody would notice it, so it says nothing about the tests.

## What to Add

| Unnoticed                                       | Test that notices it                                                                                                              |
| ----------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Signs, terms and coefficients of the equation   | An exact or manufactured solution in which no term vanishes and no coefficient is 0 or 1: `add-manufactured-solution-test`        |
| Neighbours, powers of the cell size, time level | The order of convergence, then the error itself, pinned to the value that the verified scheme has                                 |
| Boundary conditions                             | The same solution with data that are not zero, compared at the boundary in the maximum norm. One case for each type and each side |
| Branches                                        | One case for each side: flow in both directions, tension and compression, loading and unloading                                   |
| Factors in an energy, a force or another output | A value computed by hand, or a balance: work of the loads against stored energy plus losses                                       |
| Scaling and weights of a loss                   | One batch with values computed by hand, and the gradient against finite differences: `audit-autodiff-gradients`                   |
| Everything in one file                          | The file has no test at all, or its test compares the code with itself                                                            |

## How It Was Tested

- The reference case: 84 changes in a solver of 34 lines, of which 6 crash and 1 has no effect. Of the other 77, the suites notice 2 (only looks whether it runs), 22 (constant state), 36 (expected values from the code itself), 70 (error below 10%), 73 (one flow direction) and 75 (order and known error, both directions). With the limit of 10% the solver may take the wrong side for the upwind term, which changes the results by 31%.
- Four teaching examples of this library, all with passing tests. They noticed 47 of 79 changes. In the Kelvin-Voigt example nothing tested the stress, and two files of another example were never used by its tests. With seven short tests more, all 79 are noticed.
- The bar solver that ships with `generate-solver-data`. Its tests noticed 54 of 76 changes: nobody had checked the support force. One comparison with the exact solution was added, and all 76 are noticed.
- A loss for a physics-informed network in PyTorch, not shipped. The usual test, that the loss goes down in 60 steps, noticed none of 23 changes, among them a wrong sign of the diffusion and a missing initial condition. A test that the exact solution has no loss noticed 15. The other eight are the scaling of the terms and their weights.
- A leapfrog scheme in C, built in the test command, with five changes of our own. Four were noticed. The fifth had no effect, because the wave speed in the test was 1. When the test ran an old program instead, the script said so.

## Sources

- A few well-designed tests detect many faults in scientific code, and a tighter tolerance often helps more than additional tests: [Hook and Kelly 2009](https://doi.org/10.1109/MCSE.2009.200).
- The validation workflows of machine-learning research software detected 2 of 23 planted mistakes: [Shulepov 2026](https://arxiv.org/abs/2608.27100).
- 80% of the test changes written by coding agents check little or nothing explicitly: [Banik and others 2026](https://arxiv.org/abs/2606.18168).
- Changing symbols does not reach several classes of mistakes in scientific code, which need its meaning: [Li and others 2026](https://arxiv.org/abs/2605.17437). This is why the plan has `own` changes.
- 8 to 17% of the tests that language models generated for changes in SciPy, Qiskit and pandas demand faulty behaviour: [Charoosaei and others 2026](https://arxiv.org/abs/2610.11835).
