---
name: verify-solver-run
description: Decide whether a finished FEM, CFD, FVM, molecular dynamics or other solver run may be reported as a result. Checks completion, inputs actually used, solver convergence, steady state, global balances, mesh and time step error, physical bounds and agreement with an outside reference. Use whenever a simulation has ended, before quoting a number from it, plotting it as a finding or using it as reference data.
---

# Verify Solver Run

"The simulation ran" is not a result. In the reference case seven broken runs end with exit code 0 and a smooth temperature field, and the peak temperature rise is off by 4 to 30%.

## Required Inputs

The solver's log and output, the inputs you asked for, the quantities of interest, two more runs on other meshes, and one value from outside the solver: a hand calculation, an exact solution, a measurement or an independent code.

## Procedure

1. Fix the quantities of interest and their tolerances before you look at the results.
2. Fill in the file described in `references/run-format.md` from the log and the output files. Copy the values the solver echoes, never the ones from your input file.
3. Repeat the run on at least three meshes with everything else unchanged. For a transient answer, do the same with the time step. Two levels are not enough: in the reference case two meshes agree to 0.1% and are both 3% wrong.
4. Add up the balance of mass, momentum, energy or charge over the whole domain and the whole run.
5. Get the reference value from outside the solver. A wrong boundary condition converges, balances and refines perfectly; in the reference case only the hand calculation finds it.
6. Run `python scripts/check_run.py RUN.json --log SOLVER.log`.
7. Fix the cause of each issue and run again. Do not loosen a tolerance to pass. Waive a gate only when it cannot apply, with the reason in the file.
8. Report the `supported_statement` with the numbers, not more than it says.

`python scripts/reference_case.py` shows a correct run passing all eight gates and each planted mistake failing one.

## Where It Fits

- The solver code itself is new or changed: `add-manufactured-solution-test` first.
- Many runs for training data: `generate-solver-data` and `verify-solver-data`, and this skill for a representative and a hardest case.
- MOOSE: `run-moose-solver` writes and reads the runs.
- A learned part inside the solver: `verify-fem-ml-deployment` as well.

## Required Evidence

The run file, the checker's report with all gates, the solver's log, and the source of the reference value.

## Stop Conditions

Stop when the log does not show which inputs were used, when the quantity does not settle under refinement, or when the result misses the reference and you cannot say why. Do not report the number with a caveat instead.
